# Veille 2027 — Plateforme de veille stratégique sur les risques liés à l'élection présidentielle française

Application web complète (et non une maquette) qui collecte en continu, 24 h/24, les publications de presse,
documents officiels, rapports et études liés aux risques entourant l'élection présidentielle de 2027,
les classe, les analyse (IA facultative), détecte les signaux faibles et émet des alertes.

## Ce que fait la plateforme

| Besoin | Réalisation |
|---|---|
| Collecte automatisée et permanente | Processus `worker` dédié ; chaque source a son intervalle (2 à 5 min pour les prioritaires) ; requêtes conditionnelles ; recul automatique en cas d'erreur |
| Sources | 70 sources cartographiées (institutions, médias, agrégateurs, think tanks, cyber, académique) — `docs/SOURCES.md` ; ajout/suppression depuis l'interface |
| Doublons / hors sujet | URL canoniques + empreinte de titre (inter-sources, 7 jours) ; score de pertinence avec seuil |
| Tableau de bord | Volumes, aujourd'hui, répartition par thème, évolution 30 j, principaux risques, dernières publications, sources actives, alertes, signaux faibles |
| Fil de veille | Titre, source, dates de publication et de collecte, lien d'origine, résumé, thème, mots-clés, pertinence, criticité ; mise à jour en direct (SSE) |
| Recherche / filtres | Plein texte (FTS5, insensible aux accents), dates de publication et de collecte, source, thème, risque, criticité, mot-clé, acteur, type de document ; export CSV |
| Analyse IA | API Claude : résumé, points clés, acteurs, risques, criticité, signal faible, **distinction fait / allégation / hypothèse / interprétation**, rapprochements et contradictions entre sources ; traçable (modèle, date, lien source) |
| Signaux faibles | Termes émergents (48 h vs 30 j, ≥ 3 sources), pics de volume (écart-type), sujets multi-sources en développement, tendances hebdomadaires par risque |
| Alertes | 4 niveaux (faible, modéré, élevé, critique) ; menaces, publications sensibles, évolutions, pics, signaux faibles, règles personnalisées, interruptions de collecte ; affichage + e-mail |
| Documents | Rapports, communiqués, PDF, études, publications scientifiques ; archivage local des PDF quand la diffusion le permet |
| Synthèses | Quotidienne (06:30) et hebdomadaire (lundi 06:45), à la demande ; IA ou statistique |
| Sécurité | Comptes et rôles (lecteur, analyste, administrateur), mots de passe scrypt, CSRF, anti-force brute, en-têtes de sécurité, HTTPS, journal d'audit |
| Exploitation | Sauvegardes quotidiennes avec rotation, journaux, page de supervision, sonde `/api/health`, conteneurs redémarrés automatiquement |

## Utilisation sur votre ordinateur

Prérequis : Python 3.11 ou plus récent (https://www.python.org/downloads/ ; sous Windows, cocher « Add python.exe to PATH »).

- **Windows** : double-cliquer sur `lancer.bat`.
- **macOS / Linux** : dans un terminal, `./lancer.sh`.

Au premier lancement, le script installe tout (quelques minutes), crée le fichier `.env`, importe les sources
et demande l'identifiant et le mot de passe administrateur. Le navigateur s'ouvre ensuite sur
http://127.0.0.1:8000. Les lancements suivants démarrent directement. **Ctrl+C** (ou fermer la fenêtre) arrête tout.

- La collecte ne fonctionne que tant que la fenêtre est ouverte et l'ordinateur allumé (ni veille ni arrêt).
- Rétention par défaut : aujourd'hui + hier (`VEILLE_RETENTION_DAYS=2` dans `.env`). La purge nocturne, la
  sauvegarde et la synthèse quotidienne manquées pendant que l'ordinateur était éteint sont faites au démarrage suivant.
- Le site n'écoute que sur 127.0.0.1 : il n'est pas accessible depuis d'autres appareils du réseau.
- Port occupé : `python lancer.py --port 8080`.

## Mise en production (accessible 24 h/24, ordinateur personnel éteint)

Voir **`docs/DEPLOIEMENT.md`** : un petit serveur (VPS) + `sudo bash deploy/install.sh`.
Hébergement gratuit alwaysdata (version allégée, rétention 2 jours) : **`deploy/alwaysdata/GUIDE.md`**.

## Version publique gratuite (GitHub Actions + GitHub Pages)

Sans serveur ni carte bancaire : le fichier `.github/workflows/veille.yml` exécute la collecte toutes les
15 minutes sur les serveurs de GitHub, conserve la base dans la branche `data` (aujourd'hui + hier) et publie
une version **en lecture seule et publique** du site sur `https://COMPTE.github.io/DEPOT/`.

- Mise en route : dépôt **public**, puis Settings → Pages → Source : **GitHub Actions** ; lancer une première
  fois le workflow (onglet Actions → « Collecte et publication » → Run workflow).
- Pas de connexion ni de gestion des utilisateurs, pas de réglages depuis le site : les sources se modifient
  dans `config/sources.yaml` (chaque modification déclenche une publication).
- Le filtrage du fil se fait dans le navigateur. Si la page n'a pas été mise à jour depuis plus de 90 minutes,
  un bandeau rouge le signale (collecte peut-être interrompue).
- GitHub peut retarder les exécutions planifiées, et les désactive après 60 jours sans activité sur le dépôt.
- Génération locale : `python -m app.static_site --out _site --base /DEPOT`.

## Documentation

| Document | Contenu |
|---|---|
| `docs/ARCHITECTURE.md` | Architecture technique, choix technologiques, flux de données |
| `docs/SOURCES.md` | Cartographie des sources |
| `docs/TAXONOMIE.md` | Classification des risques et thématiques, criticité, pertinence |
| `docs/ADMINISTRATION.md` | Utilisateurs, sources, règles d'alerte, IA, commandes |
| `docs/DEPLOIEMENT.md` | Mise en ligne pas à pas |
| `docs/MAINTENANCE.md` | Procédures d'exploitation, sauvegarde/restauration, incidents |
| `docs/LIMITES.md` | Limites techniques, conformité juridique, bonnes pratiques |

## Tests

```bash
pip install pytest && python -m pytest -q
```
