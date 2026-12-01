# Segurança em produção — Commercial Edition

## Implementado
- **Senhas**: bcrypt com custo 12, mínimo de 10 caracteres.
- **Força bruta**: `LOGIN_MAX_FAILURES` (5) tentativas → bloqueio de `LOGIN_LOCK_MINUTES` (15) + rate limit por IP; tudo registrado em `auth_events` (IP só como hash).
- **MFA (TOTP RFC 6238)** obrigatório para administradores (`ADMIN_MFA_REQUIRED=true`): sem MFA ativo a administração responde `403 mfa_setup_required`; com MFA, a sessão precisa ter sido aberta com código (`mfa` no JWT). Segredo cifrado em repouso (Fernet, chave derivada da `SECRET_KEY`).
- **Verificação de e-mail** obrigatória para contratar; tokens de uso único com hash SHA-256 e expiração (verificação 48 h, redefinição 1 h); "esqueci a senha" não revela se o e-mail existe.
- **Paywall no backend**: `require_feature` (402) e limites por período (429). O frontend só reflete.
- **Pagamentos**: webhooks autenticados, idempotentes e tolerantes a ordem; payloads saneados; nenhum dado de cartão.
- **Segredos** só no `.env` do servidor. A tela de configurações mostra apenas se cada credencial está presente.
- **Cookies** HttpOnly + SameSite=Strict; `COOKIE_SECURE=true` assim que houver HTTPS.
- **CSRF**: mutações por cookie aceitam apenas JSON/multipart.
- **Cabeçalhos**: nosniff, DENY de iframe, Referrer-Policy.
- **Auditoria administrativa** (`audit_logs`) para planos, cupons, reembolsos, configurações e documentos legais.
- **LGPD**: exportação completa (`/api/auth/export`), exclusão com anonimização do que tem obrigação de guarda, consentimento antes de GA4/Meta, aceite versionado de documentos.

## Pendências externas (bloqueiam a cobrança real)
1. **Domínio + HTTPS** (Let's Encrypt no nginx do projeto) → `PUBLIC_BASE_URL=https://…`, `COOKIE_SECURE=true`.
2. **Senha root da VPS** foi exposta em conversa: **trocar**. Preferir chave SSH; desativar login por senha só depois de combinar (servidor compartilhado).
3. Credenciais Asaas e SMTP inseridas diretamente no servidor.
4. Revisão jurídica dos documentos e preenchimento dos dados da empresa.
