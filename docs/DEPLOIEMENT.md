# Mise en ligne (fonctionnement 24 h/24, indépendant de votre ordinateur)

## 1. Prérequis

| Élément | Recommandation |
|---|---|
| Serveur | VPS Linux (Ubuntu 24.04 LTS), 2 vCPU, 4 Go RAM, 40 Go SSD. Hébergeur en France conseillé pour la souveraineté des données (ex. OVHcloud, Scaleway, Infomaniak…) — environ 6 à 15 € HT/mois |
| Nom de domaine | Un sous-domaine (ex. `veille.mondomaine.fr`) avec un enregistrement DNS **A** vers l'adresse IP du serveur |
| Clé API Anthropic | Facultative, pour l'analyse IA (https://platform.claude.com) |
| SMTP | Facultatif, pour les alertes e-mail (messagerie professionnelle ou service d'envoi) |

## 2. Installation

```bash
# Sur le serveur (connexion SSH)
sudo apt-get update && sudo apt-get install -y git
sudo git clone <URL_DU_DEPOT> /opt/veille2027     # ou copier l'archive du projet
cd /opt/veille2027
sudo cp .env.example .env && sudo nano .env        # DOMAIN, VEILLE_ADMIN_PASSWORD (12 car. min.), clés…
sudo bash deploy/install.sh
```

Le script installe Docker, ouvre uniquement les ports 22/80/443, construit l'application, importe les sources et démarre les trois services
(`web`, `worker`, `caddy`). Le certificat HTTPS est obtenu automatiquement en quelques secondes.

## 3. Vérifications après installation

```bash
docker compose ps                                        # 3 services « running (healthy) »
docker compose exec worker python -m app.cli check-sources   # état réel de chaque source
curl -s https://VOTRE_DOMAINE/api/health                 # {"status":"ok",...}
```

Puis, dans le navigateur : connexion avec le compte administrateur, **changement du mot de passe** (Mon compte), création des autres utilisateurs,
retrait de `VEILLE_ADMIN_PASSWORD` du fichier `.env`.

Corriger ou désactiver les sources en échec (page *Sources*) : certaines adresses de flux évoluent dans le temps.

## 4. Continuité de service

- `restart: unless-stopped` : les services redémarrent après un plantage ou un redémarrage du serveur.
- Sondes de santé : le collecteur est déclaré défaillant si son battement a plus de 3 minutes ; l'interface affiche alors un bandeau rouge.
- Supervision externe recommandée (gratuite) : un service de surveillance d'URL (type UptimeRobot, Uptime Kuma…) interrogeant `https://VOTRE_DOMAINE/api/health` toutes les 5 minutes, avec alerte e-mail/SMS. Ce point d'accès renvoie 503 si la collecte est interrompue.
- Sauvegardes : quotidiennes à 03:15 dans `data/backups` (14 conservées) ; copie hors serveur avec `deploy/backup-offsite.sh` (rclone vers un stockage objet).
- Mises à jour de sécurité du système : `sudo apt-get install unattended-upgrades`.

## 5. Alternative sans Docker (systemd)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
# /etc/systemd/system/veille-web.service : ExecStart=/opt/veille2027/.venv/bin/uvicorn app.web:app --host 127.0.0.1 --port 8000
# /etc/systemd/system/veille-worker.service : ExecStart=/opt/veille2027/.venv/bin/python -m app.worker
# (WorkingDirectory=/opt/veille2027, Restart=always, User=veille) + Caddy ou Nginx en frontal HTTPS
```
