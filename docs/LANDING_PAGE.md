# Landing page — estrutura e regras

Arquivo: `frontend/app/page.tsx`.

| # | Seção | Conteúdo |
|---|---|---|
| 01 | Hero | título (A/B preparado), proposta, CTAs "Conhecer os planos" / "Ver demonstração", constelação 3D |
| 02 | Base ao vivo | `LiveMetrics` → `/api/public/metrics` (concursos, cobertura, última atualização, análises, testes automatizados do `ci_report.json`) |
| 03 | Problema | quatro falhas dos geradores convencionais |
| 04 | Plataforma | módulos LOTO DATA, MATH, SCIENCE, AI |
| 05 | Como funciona | seis passos |
| 06 | Science Lab | índice de evidência, calibração, cautela com sinais, registro de fracassos |
| 07 | Demonstração | sorteios simulados no navegador (rotulados) + links públicos |
| 08 | Telas reais | `public/screens/*.webp`, geradas por `frontend/e2e/capture_screens.py` sobre a base real |
| 09 | Compromissos | sem previsões, sem números estáticos, sem depoimentos inventados, sem dados de cartão, cancelamento fácil, LGPD |
| 10–11 | Planos e comparativo | `Pricing` lê `/api/billing/plans` (preços versionados, alternância mensal/anual, tabela completa) |
| 12 | FAQ | inclui preço, cancelamento e dados de cartão; JSON-LD FAQPage |
| 13 | CTA final | cadastro / planos + captação de leads |

## 3D
`components/landing/Hero3D.tsx` (three + @react-three/fiber), carregado com `next/dynamic` (`ssr:false`) somente depois de `requestIdleCallback`, se houver WebGL e o usuário não tiver "economia de dados". Com `prefers-reduced-motion` a cena fica parada. Fallback SVG estático durante o carregamento e sem WebGL.

## Proibições respeitadas
Nenhum depoimento, logotipo de cliente, contador de usuários ou estatística de "acertos". Nenhuma promessa de ganho.

## Atualizar as capturas
`BASE=http://localhost:3100 python frontend/e2e/capture_screens.py` (cria um usuário de captura no sandbox e assina o Elite AI simulado).
