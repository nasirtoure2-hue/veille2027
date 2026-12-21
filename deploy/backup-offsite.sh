#!/usr/bin/env bash
# Copie hors serveur des sauvegardes quotidiennes (à planifier via cron, ex. 03:45).
# Nécessite rclone configuré vers un stockage objet (ex. OVHcloud / Scaleway Object Storage, région France).
#   45 3 * * * /opt/veille2027/deploy/backup-offsite.sh >> /var/log/veille-backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
REMOTE="${RCLONE_REMOTE:-veille-backup:veille2027}"
rclone copy data/backups "$REMOTE/backups" --max-age 48h
rclone copy data/documents "$REMOTE/documents"
echo "$(date -Is) sauvegarde hors site OK"
