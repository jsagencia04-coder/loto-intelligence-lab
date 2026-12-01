# Implantação em VPS Linux

Testado como roteiro para Ubuntu 24.04 / Debian 12, 2 vCPU, 4 GB RAM (o otimizador CP-SAT e o universo de combinações usam ~300 MB por worker).

## Instalação automática (recomendada)

```bash
curl -fsSL -H "Authorization: token SEU_TOKEN_GITHUB" \
  https://raw.githubusercontent.com/jsagencia04-coder/loto-intelligence-lab/main/scripts/install_vps.sh -o install_vps.sh
sudo bash install_vps.sh
```

O instalador faz os passos 1 a 6 abaixo e termina rodando `verify_production.sh`. O roteiro manual continua valendo como referência.

### Servidor compartilhado (portas 80/443 já em uso por outro proxy, ex.: painel iContainer)

Não altere o proxy existente. No `.env`, defina:

```
NGINX_BIND=0.0.0.0:8480
NGINX_TLS_BIND=127.0.0.1:8443
NGINX_CONF=nginx.http.conf
PUBLIC_BASE_URL=http://IP_DA_VPS:8480
```

Para usar um domínio com HTTPS, crie o site no painel do provedor como proxy reverso para `http://127.0.0.1:8480` e emita o certificado pelo próprio painel; depois ajuste `NEXT_PUBLIC_SITE_URL`, `CORS_ORIGINS`, `COOKIE_SECURE=true` e `PUBLIC_BASE_URL` para `https://seu-dominio` e rode `docker compose --profile production up -d --build frontend backend`.

## 1. Preparar o servidor

```bash
sudo apt update && sudo apt install -y ca-certificates curl git ufw
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER   # sair e entrar novamente
sudo ufw allow OpenSSH && sudo ufw allow 80 && sudo ufw allow 443 && sudo ufw enable
```

Aponte o DNS do domínio (registro A) para o IP da VPS.

## 2. Código e configuração

```bash
sudo mkdir -p /opt/loto && sudo chown $USER /opt/loto
git clone <seu-repositorio> /opt/loto && cd /opt/loto
cp .env.example .env
nano .env    # DOMAIN, NEXT_PUBLIC_SITE_URL, POSTGRES_PASSWORD, SECRET_KEY, ADMIN_*, ANTHROPIC_API_KEY (opcional)
chmod 600 .env
```

## 3. Certificado TLS (Let's Encrypt)

```bash
mkdir -p infra/certbot/www infra/certbot/conf
docker run --rm -p 80:80 -v $PWD/infra/certbot/conf:/etc/letsencrypt certbot/certbot \
  certonly --standalone -d SEU_DOMINIO --agree-tos -m voce@exemplo.com --non-interactive
```

Renovação (crontab do host): `0 4 * * 1 cd /opt/loto && docker compose stop nginx && docker run --rm -p 80:80 -v $PWD/infra/certbot/conf:/etc/letsencrypt certbot/certbot renew && docker compose --profile production start nginx`

## 4. Subir

```bash
docker compose --profile production up -d --build
docker compose logs -f backend      # migrações + criação do admin
curl https://SEU_DOMINIO/api/health
```

## 4.1 Verificação com evidências (Fase 9)

```bash
bash scripts/verify_production.sh
```

O script executa build, subida, health checks, PostgreSQL, migrações, HTTPS, primeira sincronização com a CAIXA, teste de duplicidade, integridade, auditoria e backup, e grava a saída real de cada etapa em `evidence/producao-<data>/RESUMO.md`. Use essa pasta para fechar o relatório `docs/AUDITORIA_FASE9.md` e só depois crie a tag de versão.

## 5. Primeira carga de dados

1. Acesse `https://SEU_DOMINIO/lab/entrar` com o admin do `.env`.
2. Em **Integridade da base**, clique **Sincronizar agora** repetidamente (até 200 concursos por execução) até zerar as lacunas, ou importe um CSV oficial.
3. O serviço `scheduler` mantém a base atualizada (a cada 30 min entre 20h e 0h e às 9h, horário de Brasília). Registros de auditoria pendentes são avaliados automaticamente após cada importação.

## 6. Backups

```bash
crontab -e
0 3 * * * /opt/loto/scripts/backup.sh
```

Restaurar: `docker compose exec -T db pg_restore -U loto -d loto --clean < backups/arquivo.dump`. Copie a pasta `backups/` para fora da VPS (S3, rclone etc.).

> Atenção: `pg_restore --clean` recria as tabelas de auditoria. O gatilho `BEFORE TRUNCATE` bloqueia TRUNCATE, mas um superusuário pode removê-lo. A cadeia de hashes continua permitindo verificar se o conteúdo restaurado é íntegro (`/api/audit/verify`).

## 7. Atualizar versão

```bash
cd /opt/loto && git pull && docker compose --profile production up -d --build
```

## 8. Observabilidade

Logs em JSON no stdout (`docker compose logs backend | jq`). Cada resposta carrega `X-Request-ID`. Sugestão: enviar para Loki/Grafana ou um serviço equivalente.

## Checklist de produção

- [ ] `ENV=production`, `COOKIE_SECURE=true`, `SECRET_KEY` aleatória.
- [ ] Textos de privacidade/termos com razão social, CNPJ e DPO (`NEXT_PUBLIC_LEGAL_NAME`, `NEXT_PUBLIC_DPO_EMAIL`) e revisão jurídica.
- [ ] Confirmar preço e vigência da Lotofácil no portal da CAIXA (`app/lotteries/registry.py`).
- [ ] Primeira sincronização com a CAIXA bem-sucedida e integridade "ÍNTEGRA".
- [ ] Backups agendados e testados com uma restauração.
