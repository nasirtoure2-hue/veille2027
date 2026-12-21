# Installation sur alwaysdata (offre gratuite)

> Les intitulés de l'interface alwaysdata ci-dessous n'ont pas pu être vérifiés au moment de la rédaction :
> ils peuvent légèrement différer. Les commandes, elles, ont été testées.

Version installée : allégée (≈ 20 Mo de bibliothèques), **sans IA**, **rétention de 2 jours**
(aujourd'hui + hier ; suppression automatique chaque nuit à 00:05), PDF non archivés (liens vers l'original).

## 1. Compte
Créer un compte gratuit sur alwaysdata.com. Votre site sera à l'adresse `https://COMPTE.alwaysdata.net`.

## 2. Envoyer et installer le projet (SSH)
Activer l'accès SSH dans l'administration (Accès distant → SSH), puis depuis votre ordinateur :
```bash
scp veille2027.tar.gz COMPTE@ssh-COMPTE.alwaysdata.net:~
ssh COMPTE@ssh-COMPTE.alwaysdata.net
tar xzf veille2027.tar.gz && cd veille2027
bash deploy/alwaysdata/install.sh     # crée .env et s'arrête
nano .env                             # choisir VEILLE_ADMIN_PASSWORD
bash deploy/alwaysdata/install.sh     # installe tout
```

## 3. Le site web
Administration → **Web → Sites → Ajouter un site** :
- Type : **Programme utilisateur** (User program)
- Commande : `/home/COMPTE/veille2027/.venv/bin/uvicorn app.web:app --host $IP --port $PORT --proxy-headers --forwarded-allow-ips "*"`
- Répertoire de travail : `/home/COMPTE/veille2027`
- Adresse : `COMPTE.alwaysdata.net`, HTTPS activé (forcer HTTPS)

## 4. Le collecteur 24 h/24
**Option A (recommandée) — Service** : Avancé → **Services → Ajouter** :
- Commande : `/home/COMPTE/veille2027/.venv/bin/python -m app.worker`
- Répertoire de travail : `/home/COMPTE/veille2027`

**Option B — si les services ne sont pas disponibles dans l'offre gratuite** : Avancé → **Tâches planifiées → Ajouter** :
- Commande : `cd /home/COMPTE/veille2027 && .venv/bin/python -m app.cli run-once`
- Fréquence : toutes les 5 minutes (`*/5 * * * *`)
- Puis dans `.env` : `VEILLE_HEARTBEAT_MAX_S=660`, et redémarrer le site.

Le passage unique fait la collecte, les alertes, la détection, la suppression quotidienne, la synthèse de 06:30 et la sauvegarde.

## 5. Vérifier
```bash
cd ~/veille2027 && .venv/bin/python -m app.cli check-sources   # état réel des sources
du -sh ~                                                        # espace utilisé (limite de l'offre gratuite)
```
Ouvrir `https://COMPTE.alwaysdata.net`, se connecter, changer le mot de passe (Mon compte), puis retirer `VEILLE_ADMIN_PASSWORD` du `.env`.

## Conséquences de la rétention de 2 jours
- Le fil, la recherche et les documents ne contiennent que les publications d'aujourd'hui et d'hier.
- Les graphiques gardent 30 jours d'historique (compteurs par jour conservés).
- La détection des pics de volume fonctionne après 3 jours ; les « sujets émergents » sont affichés mais ne déclenchent pas d'alerte (pas assez d'historique de comparaison).
- Les synthèses quotidiennes/hebdomadaires sont conservées.
- Modifier la durée : `VEILLE_RETENTION_DAYS` dans `.env` (0 = tout conserver), puis redémarrer site et collecteur.
