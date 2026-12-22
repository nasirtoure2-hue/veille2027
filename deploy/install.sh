#!/usr/bin/env bash
# Installation sur un serveur Ubuntu/Debian vierge (à lancer en root ou via sudo).
# Usage : sudo bash deploy/install.sh
set -euo pipefail
cd "$(dirname "$0")/.."
if ! command -v docker >/dev/null; then
  apt-get update && apt-get install -y ca-certificates curl
  curl -fsSL https://get.docker.com | sh
fi
[ -f .env ] || { cp "${VEILLE_ENV_TEMPLATE:-.env.example}" .env; echo ">> Complétez le fichier .env (VEILLE_ADMIN_PASSWORD au minimum ; DOMAIN si vous avez un nom de domaine) puis relancez ce script."; exit 1; }

# Sans nom de domaine : adresse gratuite <IP>.sslip.io (certificat HTTPS Let's Encrypt automatique).
DOMAIN_CUR=$(grep -E '^DOMAIN=' .env | cut -d= -f2- || true)
if [ -z "$DOMAIN_CUR" ] || [ "$DOMAIN_CUR" = "veille.example.fr" ] || [ "$DOMAIN_CUR" = "auto" ] || [ "${DOMAIN_CUR%.sslip.io}" != "$DOMAIN_CUR" ]; then
  IP=$(curl -fs -m 5 -H "Metadata-Flavor: Google" http://169.254.169.254/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip \
       || curl -fs -m 10 https://api.ipify.org || true)
  [ -n "$IP" ] || { echo ">> Adresse IP publique introuvable : renseignez DOMAIN dans .env."; exit 1; }
  DOM="$(echo "$IP" | tr . -).sslip.io"
  sed -i "/^DOMAIN=/d;/^VEILLE_PUBLIC_URL=/d" .env
  printf 'DOMAIN=%s\nVEILLE_PUBLIC_URL=https://%s\n' "$DOM" "$DOM" >> .env
  echo ">> Adresse du site : https://$DOM"
fi

# Petite machine (1 Go de RAM, ex. Google Cloud e2-micro) : ajout de 2 Go de mémoire d'échange.
if [ "$(awk '/MemTotal/ {print $2}' /proc/meminfo)" -lt 1600000 ] && ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q /swapfile /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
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
