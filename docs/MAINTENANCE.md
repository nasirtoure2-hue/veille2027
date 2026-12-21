# Procédures de maintenance

## Tâches régulières

| Fréquence | Action |
|---|---|
| Quotidienne | Consulter le tableau de bord (bandeau d'interruption, sources en échec) ; traiter les alertes |
| Hebdomadaire | *Sources* : corriger/désactiver les sources en échec ; *Journal & supervision* : taux d'échec, délai publication→collecte, erreurs IA/SMTP |
| Mensuelle | Vérifier qu'une sauvegarde hors site est restaurable (voir ci-dessous) ; `docker compose pull && docker compose up -d --build` ; revoir la taxonomie et les règles |
| Trimestrielle | Revue des comptes utilisateurs ; revue de la cartographie des sources (nouvelles sources, sources obsolètes) |

## Commandes d'exploitation

```bash
cd /opt/veille2027
docker compose ps                       # état
docker compose logs -f worker           # journal du collecteur en direct (aussi data/logs/worker.log)
docker compose restart worker           # relancer la collecte
docker compose exec web python -m app.cli backup     # sauvegarde immédiate
```

## Mise à jour de l'application

```bash
cd /opt/veille2027 && git pull           # ou remplacement des fichiers
docker compose up -d --build             # la base est conservée (volume data/)
```
Le schéma de base est créé/complété automatiquement au démarrage (`CREATE ... IF NOT EXISTS`).

## Sauvegarde et restauration

- Automatique : `data/backups/veille-AAAAMMJJ-HHMMSS.db.gz` (sauvegarde à chaud cohérente via l'API SQLite).
- Restauration :
```bash
docker compose stop web worker
gunzip -c data/backups/veille-XXXXXXXX-XXXXXX.db.gz > data/veille.db
rm -f data/veille.db-wal data/veille.db-shm
docker compose start web worker
```

## Résolution d'incidents

| Symptôme | Cause probable | Action |
|---|---|---|
| Bandeau rouge « Collecte interrompue » | Processus `worker` arrêté | `docker compose logs worker` puis `docker compose restart worker` |
| Une source « interrompue » | Flux déplacé, site en panne, blocage | Ouvrir l'URL dans un navigateur ; chercher le nouveau flux ; corriger dans *Sources* ou désactiver |
| Erreur `robots.txt` sur une source HTML | Le site interdit la collecte automatisée | Désactiver la source ; chercher un flux RSS officiel ou suivre la source via les agrégateurs |
| Analyses IA en échec | Clé invalide, crédit épuisé, plafond quotidien atteint | Vérifier `.env` et la console Anthropic ; *Journal & supervision* |
| Pas d'e-mails | SMTP mal configuré | Message d'erreur dans *Journal & supervision* ; vérifier `SMTP_*` |
| Disque plein | Archives PDF / journaux | `du -sh data/*` ; purger d'anciens PDF ; augmenter le disque |
| Certificat HTTPS absent | DNS non propagé, ports 80/443 fermés | `docker compose logs caddy` ; vérifier l'enregistrement A et le pare-feu |
| Mot de passe administrateur perdu | — | `docker compose exec web python -m app.cli reset-password admin` |
