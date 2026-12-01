"""Documentos jurídicos VERSIONADOS. Os textos iniciais são RASCUNHOS técnicos: não substituem revisão jurídica
e não podem ser tratados como aprovados. Dados empresariais vêm da configuração do administrador (nunca inventados)."""
from __future__ import annotations

import hashlib

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import LegalDocument
from app.ops import state

DRAFT_BANNER = ("**RASCUNHO — pendente de revisão jurídica.** Este texto foi preparado como base técnica e ainda não foi "
                "aprovado por advogado. Os dados da empresa são preenchidos pelo administrador.")

COMPANY_FIELDS = {"legal_name": "Razão social", "trade_name": "Nome fantasia", "cnpj": "CNPJ", "address": "Endereço",
                  "contact_email": "E-mail de contato", "support_email": "E-mail de suporte", "dpo_name": "Encarregado (DPO)",
                  "dpo_email": "E-mail do encarregado", "phone": "Telefone"}

DOCS = {
    "termos": ("Termos de uso", """{banner}

## 1. O que é o serviço
O LOTO INTELLIGENCE LAB é um **software de análise estatística** de resultados históricos de loterias. O produto
comercializado é o **acesso ao software e às suas ferramentas analíticas**. A plataforma **não recebe apostas, não vende
bilhetes, não distribui prêmios e não custodia valores de apostas**.

## 2. Ausência de previsão ou garantia
Sorteios são aleatórios. Nenhuma funcionalidade prevê resultados, aumenta a probabilidade de acerto ou garante
premiações. Resultados históricos, padrões e índices são descritivos.

## 3. Elegibilidade
Uso exclusivo para **maiores de 18 anos**.

## 4. Fontes de dados
Os resultados podem vir de fonte oficial (CAIXA) ou de fonte independente; cada concurso exibe sua classificação.
A plataforma é **independente** e não possui vínculo institucional com a CAIXA.

## 5. Assinaturas
Planos mensais ou anuais com **renovação automática** até o cancelamento. Preços, limites e funcionalidades de cada plano
são exibidos antes da contratação. Ver Política de cancelamento e Política de reembolso.

## 6. Responsabilidades e uso adequado
É vedado o uso para fins ilícitos, a tentativa de acesso não autorizado e a revenda do acesso.

## 7. Identificação do fornecedor
{company}
"""),
    "privacidade": ("Política de privacidade", """{banner}

## 1. Controlador
{company}

## 2. Dados tratados
Cadastro (nome, e-mail, senha protegida por hash bcrypt), CPF/CNPJ quando exigido para cobrança, dados de assinatura e
pagamento informados pelo intermediador (nunca armazenamos dados completos de cartão), registros de acesso (com IP
reduzido a hash), registros que você cria (jogos, hipóteses) e, somente com consentimento, métricas de uso.

## 3. Finalidades e bases legais (LGPD)
Execução do contrato (conta e assinatura), obrigação legal (registros fiscais e de acesso), legítimo interesse
(segurança e prevenção a fraudes) e consentimento (métricas e comunicações promocionais).

## 4. Compartilhamento
Intermediador de pagamentos, provedor de e-mail e de infraestrutura, estritamente para a prestação do serviço.
Não vendemos dados pessoais. Plataformas de publicidade, quando ativadas com consentimento, não recebem dados
sensíveis, dados de cartão nem as combinações registradas por você.

## 5. Direitos do titular
Acesso, correção, portabilidade (exportação em Minha conta), eliminação, revogação de consentimento e informação sobre
compartilhamento. Contato do encarregado: ver identificação acima.

## 6. Retenção
Dados de conta enquanto a conta existir; dados financeiros e fiscais pelo prazo legal; registros de acesso conforme a
legislação aplicável; inadimplência não implica exclusão imediata dos dados.
"""),
    "cancelamento": ("Política de cancelamento", """{banner}

- O cancelamento é feito **online, a qualquer momento**, em *Minha assinatura*, sem exigir atendimento humano.
- Após o cancelamento, **nenhuma nova cobrança** é realizada. O acesso continua até o fim do período já pago.
- É possível **reativar** antes do fim do período.
- **Direito de arrependimento:** contratações online podem ser canceladas em até {withdrawal_days} dias da contratação,
  com reembolso integral (art. 49 do Código de Defesa do Consumidor).
"""),
    "reembolso": ("Política de reembolso", """{banner}

- Dentro do prazo de arrependimento ({withdrawal_days} dias): reembolso integral do valor pago.
- Fora desse prazo: não há reembolso proporcional automático; casos específicos são analisados pelo suporte.
- Cobranças indevidas ou em duplicidade são estornadas integralmente.
- O prazo de crédito depende do meio de pagamento e do intermediador.
"""),
    "cookies": ("Política de cookies", """{banner}

- **Essenciais:** sessão autenticada (cookie httpOnly) e preferências de consentimento. Não podem ser desativados.
- **Métricas (opcional):** somente após consentimento, para medir o uso e o funil de conversão de forma agregada.
- **Publicidade (opcional):** só são carregados se ativados pelo administrador e consentidos por você.
- Você pode alterar o consentimento a qualquer momento.
"""),
}


def company() -> dict:
    return {k: "" for k in COMPANY_FIELDS}


def company_block(db: Session) -> str:
    c = {**company(), **(state.get(db, "company", {}) or {})}
    lines = [f"- {label}: {c.get(k) or '*a configurar pelo administrador*'}" for k, label in COMPANY_FIELDS.items()]
    return "\n".join(lines)


def render(db: Session, body: str) -> str:
    from app.config import get_settings

    # substituição explícita (não usa str.format: textos editados pelo administrador podem conter chaves)
    return (body.replace("{banner}", DRAFT_BANNER).replace("{company}", company_block(db))
            .replace("{withdrawal_days}", str(get_settings().withdrawal_days)))


def seed(db: Session) -> int:
    n = 0
    for slug, (title, body) in DOCS.items():
        if db.scalar(select(LegalDocument.id).where(LegalDocument.slug == slug).limit(1)):
            continue
        db.add(LegalDocument(slug=slug, version=1, title=title, body_md=body, status="rascunho",
                             content_hash=hashlib.sha256(body.encode()).hexdigest()))
        n += 1
    db.commit()
    return n


def latest(db: Session, slug: str) -> LegalDocument | None:
    return db.scalar(select(LegalDocument).where(LegalDocument.slug == slug).order_by(LegalDocument.version.desc()).limit(1))


def publish(db: Session, slug: str, title: str, body: str, status: str, approved_by: str | None) -> LegalDocument:
    v = (db.scalar(select(func.max(LegalDocument.version)).where(LegalDocument.slug == slug)) or 0) + 1
    d = LegalDocument(slug=slug, version=v, title=title, body_md=body, status=status, approved_by=approved_by,
                      content_hash=hashlib.sha256(body.encode()).hexdigest())
    db.add(d)
    db.commit()
    return d
