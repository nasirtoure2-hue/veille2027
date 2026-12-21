#!/usr/bin/env bash
# Installation sur alwaysdata (à lancer en SSH, depuis le dossier du projet : bash deploy/alwaysdata/install.sh)
set -euo pipefail
cd "$(dirname "$0")/../.."
ACCOUNT="${USER}"
if [ ! -f .env ]; then
  cp deploy/alwaysdata/env.alwaysdata .env
  sed -i "s/COMPTE/${ACCOUNT}/g" .env
  echo ">> Fichier .env créé. Ouvrez-le (nano .env), choisissez VEILLE_ADMIN_PASSWORD (12 caractères min.), puis relancez ce script."
  exit 1
fi
python3 -m venv .venv
.venv/bin/pip install --no-cache-dir -q --upgrade pip
.venv/bin/pip install --no-cache-dir -q -r requirements-light.txt
rm -rf "$HOME/.cache/pip" tests
.venv/bin/python -m app.cli init
.venv/bin/python -m app.cli import-sources
# Création du compte administrateur à partir du .env
ADMIN_USER="$(grep -E '^VEILLE_ADMIN_USER=' .env | cut -d= -f2- || true)"
ADMIN_PW="$(grep -E '^VEILLE_ADMIN_PASSWORD=' .env | cut -d= -f2- || true)"
if [ -n "$ADMIN_PW" ]; then
  if .venv/bin/python -c "import sqlite3,sys,os; from app.config import settings; c=sqlite3.connect(settings.db_path); sys.exit(0 if c.execute('select 1 from users limit 1').fetchone() else 1)"; then
    echo ">> Un compte existe déjà : administrateur non recréé."
  else
    .venv/bin/python -m app.cli create-user "${ADMIN_USER:-admin}" --role admin --password "$ADMIN_PW"
  fi
fi
echo
echo ">> Installation terminée. Espace utilisé :"; du -sh "$PWD"
echo ">> Étapes suivantes dans l'administration alwaysdata : voir deploy/alwaysdata/GUIDE.md (site + service ou tâche planifiée)."
echo "   Commande du site      : $PWD/.venv/bin/uvicorn app.web:app --host \$IP --port \$PORT --proxy-headers --forwarded-allow-ips \"*\""
echo "   Commande du collecteur : $PWD/.venv/bin/python -m app.worker"
echo "   Répertoire de travail  : $PWD"
