#!/usr/bin/env bash
# Instalador do LOTO INTELLIGENCE LAB em VPS (Ubuntu 22.04/24.04 ou Debian 12), como root.
#
#   curl -fsSL -H "Authorization: token SEU_TOKEN_GITHUB" \
#     https://raw.githubusercontent.com/jsagencia04-coder/loto-intelligence-lab/main/scripts/install_vps.sh -o install_vps.sh
#   sudo bash install_vps.sh
#
# O script pergunta: domínio, e-mail do admin, senha do admin, token do GitHub
# (repositório privado) e, opcionalmente, a chave da Anthropic. Ele gera os
# segredos sozinho, emite o certificado HTTPS, sobe os contêineres e roda a
# verificação de produção. Pode ser reexecutado com segurança.
set -euo pipefail

APP_DIR=/opt/loto
REPO=jsagencia04-coder/loto-intelligence-lab

[ "$(id -u)" = 0 ] || { echo "Execute como root (sudo bash install_vps.sh)"; exit 1; }
. /etc/os-release
case "$ID" in ubuntu|debian) ;; *) echo "Sistema $ID não suportado por este instalador"; exit 1;; esac

ask() { local v; read -r -p "$1: " v; echo "$v"; }
asks() { local v; read -r -s -p "$1: " v; echo >&2; echo "$v"; }

echo "== LOTO INTELLIGENCE LAB — instalação =="
# HTTP_ONLY=1 -> modo provisório pelo IP, sem domínio/HTTPS
HTTP_ONLY=${HTTP_ONLY:-0}
if [ "$HTTP_ONLY" = 1 ]; then
  DOMAIN=${DOMAIN:-$(curl -fsS https://api.ipify.org)}; LE_EMAIL=""
else
  DOMAIN=${DOMAIN:-$(ask "Domínio (ex.: lab.seudominio.com.br)")}
  LE_EMAIL=${LE_EMAIL:-$(ask "E-mail para o certificado HTTPS (Let's Encrypt)")}
fi
ADMIN_EMAIL=${ADMIN_EMAIL:-$(ask "E-mail do administrador do laboratório")}
ADMIN_PASSWORD=${ADMIN_PASSWORD:-$(asks "Senha do administrador (mín. 12 caracteres)")}
[ ${#ADMIN_PASSWORD} -ge 12 ] || { echo "Senha muito curta"; exit 1; }
# SOURCE_TARBALL=/caminho/loto.tar.gz -> usa o pacote enviado em vez de clonar do GitHub
SOURCE_TARBALL=${SOURCE_TARBALL:-}
[ -n "$SOURCE_TARBALL" ] || GH_TOKEN=${GH_TOKEN:-$(asks "Token do GitHub com leitura do repositório privado")}
ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY:-$(asks "Chave Anthropic (Enter para deixar o assistente desligado)")}

if [ "$HTTP_ONLY" != 1 ]; then
echo "== Verificando DNS de $DOMAIN"
MYIP=$(curl -fsS https://api.ipify.org || true)
DNSIP=$(getent ahostsv4 "$DOMAIN" | awk 'NR==1{print $1}' || true)
echo "IP desta VPS: ${MYIP:-?} · DNS de $DOMAIN: ${DNSIP:-não resolve}"
if [ -z "$DNSIP" ] || [ "$DNSIP" != "$MYIP" ]; then
  echo "ATENÇÃO: o domínio ainda não aponta para esta VPS. Crie um registro A para $MYIP e rode novamente."; exit 1
fi
fi

echo "== Pacotes, Docker e firewall"
apt-get update -qq
apt-get install -y -qq ca-certificates curl git ufw openssl >/dev/null
command -v docker >/dev/null || curl -fsSL https://get.docker.com | sh
systemctl enable --now docker
# Em VPS de contêiner (LXC/OpenVZ) o ufw pode não funcionar: não interrompe a instalação.
SSH_PORT=$(ss -ltnp 2>/dev/null | awk '/sshd/{split($4,a,":"); print a[length(a)]; exit}')
{ ufw allow "${SSH_PORT:-22}/tcp" && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable; } >/dev/null 2>&1 \
  || echo "AVISO: firewall ufw indisponível neste servidor; use o firewall do painel do provedor (liberar 80/443 e SSH)."

echo "== Código"
if [ -n "$SOURCE_TARBALL" ]; then
  mkdir -p "$APP_DIR"
  tar -xzf "$SOURCE_TARBALL" -C "$APP_DIR"   # .env, certificados e evidências existentes são preservados
elif [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" -c "http.extraheader=Authorization: Basic $(printf 'x-access-token:%s' "$GH_TOKEN" | base64 -w0)" pull --ff-only
else
  git -c "http.extraheader=Authorization: Basic $(printf 'x-access-token:%s' "$GH_TOKEN" | base64 -w0)" clone "https://github.com/$REPO.git" "$APP_DIR"
fi
cd "$APP_DIR"   # o token não fica salvo na configuração do git

echo "== Configuração (.env)"
if [ ! -f .env ]; then
  rnd() { openssl rand -base64 48 | tr -d '/+=\n' | cut -c1-"$1"; }
  cp .env.example .env
  sed -i "s|^ENV=.*|ENV=production|; s|^DOMAIN=.*|DOMAIN=$DOMAIN|; s|^NEXT_PUBLIC_SITE_URL=.*|NEXT_PUBLIC_SITE_URL=https://$DOMAIN|; \
          s|^CORS_ORIGINS=.*|CORS_ORIGINS=https://$DOMAIN|; s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rnd 32)|; \
          s|^SECRET_KEY=.*|SECRET_KEY=$(rnd 64)|; s|^COOKIE_SECURE=.*|COOKIE_SECURE=true|; \
          s|^ADMIN_EMAIL=.*|ADMIN_EMAIL=$ADMIN_EMAIL|; s|^ANTHROPIC_API_KEY=.*|ANTHROPIC_API_KEY=$ANTHROPIC_API_KEY|" .env
  if [ "$HTTP_ONLY" = 1 ]; then
    sed -i "s|^NEXT_PUBLIC_SITE_URL=.*|NEXT_PUBLIC_SITE_URL=http://$DOMAIN|; s|^CORS_ORIGINS=.*|CORS_ORIGINS=http://$DOMAIN|; s|^COOKIE_SECURE=.*|COOKIE_SECURE=false|" .env
    echo "NGINX_CONF=nginx.http.conf" >> .env
  fi
  # senha do admin entre aspas simples (pode conter caracteres especiais)
  python3 - "$ADMIN_PASSWORD" <<'EOF'
import sys, re
p = open(".env").read()
pw = sys.argv[1].replace("'", "'\"'\"'")
open(".env", "w").write(re.sub(r"(?m)^ADMIN_PASSWORD=.*$", "ADMIN_PASSWORD='" + pw + "'", p))
EOF
  chmod 600 .env
else
  echo ".env já existe — mantido sem alterações"
fi

echo "== Certificado HTTPS"
mkdir -p infra/certbot/conf infra/certbot/www
if [ "$HTTP_ONLY" = 1 ]; then
  echo "Modo provisório HTTP pelo IP: certificado não emitido."
elif [ ! -f "infra/certbot/conf/live/$DOMAIN/fullchain.pem" ]; then
  docker compose --profile production stop nginx 2>/dev/null || true
  docker run --rm -p 80:80 -v "$PWD/infra/certbot/conf:/etc/letsencrypt" certbot/certbot \
    certonly --standalone -d "$DOMAIN" --agree-tos -m "$LE_EMAIL" --non-interactive
fi

echo "== Subindo contêineres (o primeiro build leva alguns minutos)"
docker compose --profile production up -d --build

echo "== Agendamentos (backup diário e renovação do certificado)"
cat > /etc/cron.d/loto <<EOF
0 3 * * * root cd $APP_DIR && bash scripts/backup.sh >> /var/log/loto-backup.log 2>&1
EOF
[ "$HTTP_ONLY" = 1 ] || cat >> /etc/cron.d/loto <<EOF
0 4 * * 1 root cd $APP_DIR && docker compose --profile production stop nginx && docker run --rm -p 80:80 -v $APP_DIR/infra/certbot/conf:/etc/letsencrypt certbot/certbot renew --quiet; docker compose --profile production start nginx
EOF

echo "== Verificação de produção (gera evidências)"
bash scripts/verify_production.sh || true
echo
SCHEME=https; [ "$HTTP_ONLY" = 1 ] && SCHEME=http
echo "Pronto. Acesse $SCHEME://$DOMAIN  ·  laboratório: $SCHEME://$DOMAIN/lab/entrar  ·  evidências: $APP_DIR/evidence/"
