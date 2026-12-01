"""Camada de IA independente de provedor.

Formato neutro de mensagens:
  {"role": "user", "text": str}
  {"role": "assistant", "text": str, "tool_calls": [{"id", "name", "args"}]}
  {"role": "tool", "results": [{"id", "content": str}]}

Cada provedor converte para o formato nativo. Para adicionar outro modelo,
implemente ``AIProvider`` e registre em ``get_provider``.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import httpx

from app.config import get_settings


class ProviderUnavailable(Exception):
    """Credencial ausente ou provedor fora do ar. Nunca simulamos respostas."""


@dataclass
class ProviderResponse:
    text: str
    tool_calls: list[dict] = field(default_factory=list)
    model: str = ""
    usage: dict = field(default_factory=dict)


class AIProvider(ABC):
    name: str

    @abstractmethod
    def complete(self, system: str, messages: list[dict], tools: list[dict]) -> ProviderResponse: ...


class AnthropicProvider(AIProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str, url: str, client: httpx.Client | None = None):
        self.api_key, self.model, self.url = api_key, model, url
        self.http = client or httpx.Client(timeout=90)

    @staticmethod
    def _convert(messages: list[dict]) -> list[dict]:
        out = []
        for m in messages:
            if m["role"] == "user":
                out.append({"role": "user", "content": m["text"]})
            elif m["role"] == "assistant":
                blocks = [{"type": "text", "text": m["text"]}] if m.get("text") else []
                blocks += [{"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["args"]} for c in m.get("tool_calls", [])]
                out.append({"role": "assistant", "content": blocks})
            elif m["role"] == "tool":
                out.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": r["id"], "content": r["content"], **({"is_error": True} if r.get("error") else {})}
                    for r in m["results"]]})
        return out

    def complete(self, system, messages, tools) -> ProviderResponse:
        body = {
            "model": self.model,
            "max_tokens": 2048,
            "system": system,
            "messages": self._convert(messages),
            "tools": [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools],
        }
        try:
            r = self.http.post(self.url, json=body, headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                                                             "content-type": "application/json"})
        except httpx.HTTPError as e:
            raise ProviderUnavailable(f"Falha de rede com o provedor de IA: {e}") from e
        if r.status_code >= 400:
            reason = {401: "chave de API inválida ou revogada", 403: "chave sem permissão para este recurso",
                      429: "limite de uso do provedor atingido; tente mais tarde", 529: "provedor sobrecarregado"}.get(
                r.status_code, "erro do provedor")
            # o corpo da resposta não é repassado ao usuário (pode conter detalhes internos)
            raise ProviderUnavailable(f"Provedor de IA indisponível ({r.status_code}: {reason}).")
        data = r.json()
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        calls = [{"id": b["id"], "name": b["name"], "args": b.get("input", {})} for b in data.get("content", []) if b.get("type") == "tool_use"]
        return ProviderResponse(text=text, tool_calls=calls, model=data.get("model", self.model), usage=data.get("usage", {}))


def get_provider() -> AIProvider:
    s = get_settings()
    if s.ai_provider == "anthropic":
        if not s.anthropic_api_key:
            raise ProviderUnavailable(
                "Integração com IA preparada, mas ANTHROPIC_API_KEY não está configurada no servidor."
            )
        return AnthropicProvider(s.anthropic_api_key, s.anthropic_model, s.anthropic_api_url)
    raise ProviderUnavailable(f"Provedor de IA não suportado: {s.ai_provider}")
