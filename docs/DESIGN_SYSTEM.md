# Design System 1.0

## Paleta
| Token | Hex | Uso |
|---|---|---|
| `ink-950` | #070B14 | fundo da aplicação |
| `ink-800` | #0D1525 | superfícies, cards |
| `emerald-500` (mint) | #00E5A0 | ação primária, sucesso, dados |
| `sky-brand` | #38BDF8 | ciência, links secundários, gráficos |
| `violet-brand` | #795CFF | IA, destaques do Science Lab |
| `gold` | #D4AF37 | premium, plano em destaque, avisos de sandbox |
| texto | #F8FAFC | texto principal |
| texto secundário | #94A3B8 (`slate-400`) | apoio, legendas |

Os tokens antigos (`navy-*`, `emerald-*`) foram remapeados em `frontend/app/globals.css`, então todo o laboratório herdou a nova paleta sem reescrita de páginas.

## Tipografia
- **Manrope** (variable): títulos `h1–h3` e `.font-display` (pesos 700–800, tracking −0,02em).
- **Inter** (variable): texto corrido e interface.
- **JetBrains Mono**: números de seção, fórmulas, hashes.
Fontes auto-hospedadas via `@fontsource` (sem requisição a terceiros, compatível com LGPD).

## Componentes base (CSS)
`.card`, `.glass`, `.btn-primary`, `.btn-ghost`, `.input`, `.text-gradient`, `.ring-premium`, `.sandbox-stripe`, `.tnum` (números tabulares), `.fade-up`, `.float-slow` (animações só com `prefers-reduced-motion: no-preference`).
React: `PageTitle`, `Card`, `Kpi`, `Badge`, `ErrorBox` (trata 401, 402 `plan_required`, 429 `usage_limit`, MFA), `NeedPlan`, `NeedMfa`, `SandboxBadge`, `Pricing`, `Comparison`, `LiveMetrics`.

## Princípios
1. Nenhum número estático de marketing: métricas vêm da API no momento da visita.
2. Conteúdo simulado é sempre rotulado ("DADOS SIMULADOS", "SANDBOX").
3. Nenhuma dezena é destacada visualmente como "mais provável" (o 3D usa 25 nós de mesmo tamanho).
4. Acessibilidade: foco visível em menta, contraste AA no texto, `role`/`aria-*` em abas e grupos de rádio, link "Pular para o conteúdo".
