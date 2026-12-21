#!/usr/bin/env bash
# Installation sur un serveur Ubuntu/Debian vierge (à lancer en root ou via sudo).
# Usage : sudo bash deploy/install.sh
set -euo pipefail
cd "$(dirname "$0")/.."
if ! command -v docker >/dev/null; then
  apt-get update && apt-get install -y ca-certificates curl
  curl -fsSL https://get.docker.com | sh
fi
[ -f .env ] || { cp .env.example .env; echo ">> Complétez le fichier .env (DOMAIN, VEILLE_ADMIN_PASSWORD, ANTHROPIC_API_KEY, SMTP_*) puis relancez ce script."; exit 1; }
mkdir -p data && chown -R 1000:1000 data
# Pare-feu : seuls SSH, HTTP et HTTPS sont ouverts.
# Les images Ubuntu d'Oracle Cloud filtrent déjà avec iptables (ufw y est déconseillé) : on y ouvre 80/443.
if command -v netfilter-persistent >/dev/null && iptables -S INPUT | grep -q "REJECT"; then
  for p in 80 443; do
    iptables -C INPUT -p tcp -m state --state NEW --dport $p -j ACCEPT 2>/dev/null || iptables -I INPUT 6 -p tcp -m state --state NEW --dport $p -j ACCEPT
  done
  netfilter-persistent save
elif command -v ufw >/dev/null; then
  ufw allow OpenSSH; ufw allow 80/tcp; ufw allow 443/tcp; ufw --force enable
fi
docker compose build
docker compose run --rm web python -m app.cli init
docker compose run --rm web python -m app.cli import-sources
docker compose up -d
echo ">> Plateforme démarrée. Ouvrez https://$(grep ^DOMAIN= .env | cut -d= -f2)"
echo ">> Vérification des sources : docker compose exec worker python -m app.cli check-sources"
