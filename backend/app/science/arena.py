"""SCIENTIFIC ARENA: comparação de métodos em ambiente de PESQUISA (nunca recomendação de aposta).

Cada modelo prevê, para o concurso t, a probabilidade de inclusão de cada dezena usando SOMENTE
os concursos anteriores a t (walk-forward; controle de vazamento temporal). As probabilidades
são normalizadas para somar 15 (o número de dezenas sorteadas).

Métricas por concurso: log-loss de Bernoulli média nas 25 dezenas, escore de Brier e acertos
das 15 dezenas mais prováveis. Sob o modelo nulo, o modelo uniforme (p = 0,6) é ótimo em
log-loss esperado; nenhum modelo pode superá-lo de forma sistemática se os sorteios forem
uniformes e independentes.

Protocolo:
- Validação: concursos [início, corte) — usada para escolher hiperparâmetros.
- Teste: concursos [corte, fim) — conjunto independente, avaliado uma vez com a configuração escolhida.
- Comparação com o uniforme: diferença pareada de log-loss; valor-p unilateral por inversão de sinais
  (permutação, seed registrada); correção de Holm entre modelos.
- Superioridade NUNCA é declarada com base retrospectiva: no máximo "sinal retrospectivo, exige
  validação prospectiva".
"""
from __future__ import annotations

import time

import numpy as np

from app.science.common import Dataset, indicator

EPS = 1e-6


def _normalize(p: np.ndarray, total: float = 15.0) -> np.ndarray:
    p = np.clip(p, EPS, 1 - EPS)
    for _ in range(20):  # projeção iterativa para soma = 15 mantendo 0 < p < 1
        p = np.clip(p * total / p.sum(), EPS, 1 - EPS)
        if abs(p.sum() - total) < 1e-9:
            break
    return p


# ---------------- modelos (recebem apenas o histórico anterior) ----------------

def m_uniform(hist: np.ndarray, **_) -> np.ndarray:
    return np.full(hist.shape[1], 0.6)


def m_theoretical(hist: np.ndarray, **_) -> np.ndarray:
    # hipergeométrica: P(i ∈ sorteio) = C(24,14)/C(25,15) = 15/25 — idêntico ao uniforme (verificação de sanidade)
    from math import comb

    return np.full(hist.shape[1], comb(24, 14) / comb(25, 15))


def m_frequency(hist: np.ndarray, k: float = 50.0, **_) -> np.ndarray:
    n = hist.shape[0]
    return _normalize((hist.sum(axis=0) + 0.6 * k) / (n + k))


def m_window(hist: np.ndarray, w: int = 100, k: float = 20.0, **_) -> np.ndarray:
    h = hist[-w:]
    return _normalize((h.sum(axis=0) + 0.6 * k) / (h.shape[0] + k))


def m_markov(hist: np.ndarray, k: float = 50.0, **_) -> np.ndarray:
    """Dependência de 1ª ordem: P(sair | estado no concurso anterior). H₀ (independência) ⇒ 0,6."""
    if hist.shape[0] < 2:
        return np.full(hist.shape[1], 0.6)
    a, b = hist[:-1].astype(bool), hist[1:].astype(bool)
    last = hist[-1].astype(bool)
    stay = ((a & b).sum(0) + 0.6 * k) / (a.sum(0) + k)
    enter = ((~a & b).sum(0) + 0.6 * k) / ((~a).sum(0) + k)
    return _normalize(np.where(last, stay, enter))


def _features(hist: np.ndarray) -> np.ndarray:
    """Atributos por dezena calculados só com o passado: presença no último, frequência em 10/50/todos, atraso."""
    n, N = hist.shape
    last = hist[-1] if n else np.zeros(N)
    f10 = hist[-10:].mean(0) if n else np.full(N, 0.6)
    f50 = hist[-50:].mean(0) if n else np.full(N, 0.6)
    fall = hist.mean(0) if n else np.full(N, 0.6)
    gap = np.zeros(N)
    for i in range(N):
        pos = np.nonzero(hist[:, i])[0]
        gap[i] = min(10, n - 1 - pos[-1]) if pos.size else 10
    return np.column_stack([last, f10 - 0.6, f50 - 0.6, fall - 0.6, gap / 10.0])


class LogisticModel:
    """Regressão logística L2 (numpy), uma única função para as 25 dezenas.
    Hipótese científica que a justifica: 'a inclusão de uma dezena depende do histórico recente'.
    Sob H₀ ela deve convergir para p ≈ 0,6 e não superar o uniforme fora da amostra."""

    def __init__(self, l2: float = 1.0, iters: int = 300, lr: float = 0.5):
        self.l2, self.iters, self.lr = l2, iters, lr
        self.w = None

    def fit(self, hist: np.ndarray, start: int = 50, stride: int = 1) -> "LogisticModel":
        Xs, ys = [], []
        for t in range(start, hist.shape[0], stride):
            Xs.append(_features(hist[:t]))
            ys.append(hist[t])
        X = np.vstack(Xs)
        y = np.concatenate(ys).astype(float)
        X = np.column_stack([np.ones(len(X)), X])
        w = np.zeros(X.shape[1])
        w[0] = np.log(0.6 / 0.4)
        for _ in range(self.iters):
            p = 1 / (1 + np.exp(-X @ w))
            g = X.T @ (p - y) / len(y) + self.l2 * np.r_[0, w[1:]] / len(y)
            w -= self.lr * g
        self.w = w
        self.train_rows = len(y)
        p = 1 / (1 + np.exp(-X @ w))
        self.train_logloss = float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())
        return self

    def predict(self, hist: np.ndarray) -> np.ndarray:
        X = np.column_stack([np.ones(hist.shape[1]), _features(hist)])
        return _normalize(1 / (1 + np.exp(-X @ self.w)))


MODELS = {
    "uniforme": {"label": "Modelo aleatório uniforme", "fn": m_uniform, "grid": [{}],
                 "hypothesis": "Referência: sorteios uniformes e independentes (p = 0,6 para cada dezena)."},
    "teorico": {"label": "Modelo probabilístico teórico (hipergeométrico)", "fn": m_theoretical, "grid": [{}],
                "hypothesis": "P(i) = C(24,14)/C(25,15); deve coincidir com o uniforme (verificação de sanidade)."},
    "frequencia": {"label": "Frequência histórica acumulada", "fn": m_frequency, "grid": [{"k": 50.0}, {"k": 500.0}],
                   "hypothesis": "Dezenas mais frequentes no passado teriam maior probabilidade."},
    "janela": {"label": "Janela temporal recente", "fn": m_window, "grid": [{"w": 50}, {"w": 100}, {"w": 300}],
               "hypothesis": "A frequência recente conteria informação sobre o próximo concurso."},
    "markov": {"label": "Dependência entre concursos (Markov de 1ª ordem)", "fn": m_markov, "grid": [{"k": 50.0}],
               "hypothesis": "Sair (ou não) no concurso anterior alteraria a probabilidade (H₀: independência)."},
    "logistica": {"label": "Experimental: regressão logística (aprendizado de máquina)", "fn": None,
                  "grid": [{"l2": 1.0}, {"l2": 50.0}],
                  "hypothesis": "A inclusão dependeria de atributos do histórico recente (presença, frequências, atraso)."},
}


def _scores(p: np.ndarray, y: np.ndarray) -> tuple[float, float, int]:
    ll = float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())
    br = float(((p - y) ** 2).mean())
    top = np.argsort(-p, kind="stable")[:15]
    return ll, br, int(y[top].sum())


def walk_forward(ds: Dataset, *, start: int = 300, test_frac: float = 0.2, retrain_every: int = 250, seed: int = 2026,
                 reps: int = 2000, models: list[str] | None = None, max_seconds: float = 600.0,
                 checkpoint: dict | None = None, on_checkpoint=None) -> dict:
    t0 = time.monotonic()
    Y = indicator(ds.draws, ds.rules.universe).astype(np.int8)
    T = Y.shape[0]
    if T < start + 100:
        raise ValueError("Amostra insuficiente para a arena (mínimo de %d concursos)" % (start + 100))
    split = start + int((T - start) * (1 - test_frac))
    names = models or list(MODELS)
    ck = checkpoint or {}
    losses: dict[str, dict] = ck.get("losses", {})
    for name in names:
        spec = MODELS[name]
        for gi, prm in enumerate(spec["grid"]):
            key = f"{name}#{gi}"
            if key in losses and losses[key].get("done"):
                continue
            ll, br, hits = [], [], []
            fitted = None
            last_fit = -10 ** 9
            meta = {}
            for t in range(start, T):
                hist = Y[:t]  # SOMENTE o passado (sem vazamento)
                if name == "logistica":
                    if t - last_fit >= retrain_every:
                        fitted = LogisticModel(**prm).fit(hist, stride=2)
                        last_fit = t
                        meta = {"train_rows": fitted.train_rows, "train_logloss_last": fitted.train_logloss,
                                "weights": fitted.w.round(4).tolist()}
                    p = fitted.predict(hist)
                else:
                    p = spec["fn"](hist, **prm)
                a, b, c = _scores(p, Y[t])
                ll.append(a)
                br.append(b)
                hits.append(c)
                if time.monotonic() - t0 > max_seconds:
                    raise TimeoutError("Tempo máximo da arena excedido; retomável pelo checkpoint")
            losses[key] = {"model": name, "params": prm, "logloss": ll, "brier": br, "hits": hits, "meta": meta, "done": True}
            if on_checkpoint:
                on_checkpoint({"losses": losses})
    return _summarize(ds, losses, names, start, split, T, seed, reps)


def _signflip_p(d: np.ndarray, reps: int, rng: np.random.Generator) -> float:
    """H₁: o modelo tem log-loss MENOR que o uniforme (d = loss_modelo − loss_uniforme < 0)."""
    obs = d.mean()
    signs = rng.choice([-1.0, 1.0], size=(reps, d.size))
    null = (signs * d).mean(axis=1)
    return float((1 + (null <= obs).sum()) / (reps + 1))


def _bootstrap_ci(d: np.ndarray, rng: np.random.Generator, reps: int = 1000, block: int = 20) -> list[float]:
    n = d.size
    nb = int(np.ceil(n / block))
    means = []
    for _ in range(reps):
        idx = (rng.integers(0, n - block + 1, nb)[:, None] + np.arange(block)).ravel()[:n]
        means.append(d[idx].mean())
    return [float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))]


def _holm(p: list[float]) -> list[float]:
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m)
    run = 0.0
    for r, i in enumerate(order):
        run = max(run, (m - r) * p[i])
        adj[i] = min(1.0, run)
    return adj.tolist()


def _summarize(ds: Dataset, losses: dict, names: list[str], start: int, split: int, T: int, seed: int, reps: int) -> dict:
    rng = np.random.default_rng(seed)
    v = slice(0, split - start)
    te = slice(split - start, T - start)
    base = np.array(losses["uniforme#0"]["logloss"])
    chosen, rows = {}, []
    for name in names:
        cands = [k for k in losses if losses[k]["model"] == name]
        # escolha de hiperparâmetros SÓ na validação
        best = min(cands, key=lambda k: np.mean(np.array(losses[k]["logloss"])[v]))
        chosen[name] = best
    tested = [n for n in names if n not in ("uniforme",)]
    pvals = []
    for name in names:
        L = losses[chosen[name]]
        ll = np.array(L["logloss"])
        d_val = ll[v] - base[v]
        d_te = ll[te] - base[te]
        p_te = _signflip_p(d_te, reps, rng) if name != "uniforme" else None
        if name != "uniforme":
            pvals.append(p_te)
        hits = np.array(L["hits"])
        row = {"model": name, "label": MODELS[name]["label"], "hypothesis": MODELS[name]["hypothesis"],
               "chosen_params": L["params"], "grid": MODELS[name]["grid"],
               "validation": {"logloss": float(ll[v].mean()), "delta_vs_uniform": float(d_val.mean())},
               "test": {"logloss": float(ll[te].mean()), "brier": float(np.mean(np.array(L["brier"])[te])),
                        "delta_vs_uniform": float(d_te.mean()),
                        "delta_ci95": _bootstrap_ci(d_te, rng) if name != "uniforme" else [0.0, 0.0],
                        "mean_hits_top15": float(hits[te].mean()), "expected_hits_top15": 9.0, "p_value_better": p_te},
               "meta": L.get("meta") or {}}
        if name == "logistica" and L.get("meta"):
            row["overfitting"] = {"train_logloss_last": L["meta"].get("train_logloss_last"), "test_logloss": float(ll[te].mean()),
                                  "gap": float(ll[te].mean() - L["meta"].get("train_logloss_last", ll[te].mean()))}
        rows.append(row)
    adj = _holm(pvals)
    k = 0
    for row in rows:
        if row["model"] == "uniforme":
            row["test"]["p_holm"] = None
            row["verdict"] = "referência"
            continue
        row["test"]["p_holm"] = adj[k]
        k += 1
        better = row["test"]["delta_vs_uniform"] < 0 and adj[k - 1] < 0.05
        row["verdict"] = ("sinal retrospectivo de melhora — NÃO é superioridade; exige validação prospectiva pré-registrada"
                          if better else "sem evidência de superioridade sobre o modelo uniforme")
    curve = {n: np.cumsum(np.array(losses[chosen[n]]["logloss"]) - base).round(4)[::10].tolist() for n in names}
    return {
        "protocol": {"start_index": start, "split_index": split, "end_index": T,
                     "validation_contests": [int(ds.contests[start]), int(ds.contests[split - 1])],
                     "test_contests": [int(ds.contests[split]), int(ds.contests[T - 1])],
                     "validation_draws": split - start, "test_draws": T - split, "seed": seed, "permutation_reps": reps,
                     "leakage_control": "previsão para t usa Y[:t]; hiperparâmetros escolhidos só na validação",
                     "correction": "Holm entre %d modelos comparados ao uniforme" % len(pvals)},
        "models": rows, "cumulative_delta_curve_step10": curve,
        "sanity_check": {"teorico_equals_uniforme": bool(np.allclose(np.array(losses["teorico#0"]["logloss"]), base))}
        if "teorico" in names else None,
        "conclusion": ("Nenhum modelo superou o uniforme no conjunto de teste após correção."
                       if all("sem evidência" in r["verdict"] for r in rows if r["model"] != "uniforme")
                       else "Há sinal retrospectivo em algum modelo; isso não demonstra capacidade preditiva e exige validação prospectiva."),
        "disclaimer": "Ambiente de simulação e pesquisa. Resultados retrospectivos não são recomendação de aposta e não "
                      "demonstram capacidade de previsão.",
    }
