# Architecture technique

## Vue d'ensemble

```
                 Internet (sources : RSS, API, pages officielles)
                                   │  HTTPS sortant (requêtes conditionnelles, robots.txt)
┌──────────────────────────────────┼─────────────────────────────────────────────┐
│ Serveur (VPS, Docker Compose)    ▼                                             │
│  ┌──────────────────────────────────────────┐      ┌────────────────────────┐  │
│  │ worker (python -m app.worker)            │      │ API Claude (Anthropic) │  │
│  │  • planificateur (APScheduler)           │─────▶│ analyse facultative    │  │
│  │  • collecte parallèle (8 fils)           │      └────────────────────────┘  │
│  │  • classification / dédoublonnage        │                                  │
│  │  • rapprochements, signaux, alertes      │──▶ SMTP (alertes e-mail)         │
│  │  • synthèses, sauvegardes                │                                  │
│  └───────────────┬──────────────────────────┘                                  │
│                  ▼                                                             │
│  ┌──────────────────────────────────────────┐  /data (volume persistant)       │
│  │ SQLite (WAL) + index plein texte FTS5    │  veille.db, backups/, documents/, │
│  └───────────────▲──────────────────────────┘  logs/                           │
│                  │                                                             │
│  ┌───────────────┴──────────────────────────┐   ┌──────────────────────────┐   │
│  │ web (FastAPI + Jinja2, uvicorn)          │◀──│ Caddy : HTTPS automatique │◀── Navigateurs
│  │  • pages, API JSON, flux SSE temps réel  │   │ (Let's Encrypt), :443     │   (PC, tablette,
│  └──────────────────────────────────────────┘   └──────────────────────────┘    smartphone)
└────────────────────────────────────────────────────────────────────────────────┘
```

## Composants et choix technologiques

| Composant | Choix | Justification |
|---|---|---|
| Langage | Python 3.13 | Écosystème de référence pour la collecte (feedparser, BeautifulSoup, httpx) et l'IA |
| Interface web | FastAPI + gabarits Jinja2 rendus côté serveur, JavaScript minimal | Robuste, rapide, sans chaîne de compilation front ; fonctionne sur tous les navigateurs |
| Temps réel | Server-Sent Events (`/api/stream`) | Notification des nouvelles publications/alertes sans rechargement manuel ; plus simple et fiable que WebSocket derrière un proxy |
| Base de données | SQLite en mode WAL + FTS5 | Zéro administration, sauvegarde à chaud, recherche plein texte insensible aux accents ; supporte sans difficulté plusieurs centaines de milliers de publications |
| Planification | APScheduler (processus `worker` séparé) | Collecte indépendante de l'interface : un redémarrage du web n'interrompt pas la veille |
| Collecte | httpx (HTTP/1.1, redirections, délais), feedparser, BeautifulSoup | Couvre RSS/Atom, API JSON, pages HTML |
| IA | API Claude (Anthropic), sorties JSON structurées validées par schéma | Qualité d'analyse en français, structuration fiable, distinction fait/allégation ; repli serveur automatique en cas de refus |
| Graphiques | Chart.js (servi localement) | Aucun appel à un CDN tiers |
| HTTPS / proxy | Caddy | Certificats automatiques, renouvellement sans intervention |
| Déploiement | Docker Compose, `restart: unless-stopped`, sondes de santé | Redémarrage automatique après panne ou reboot du serveur |

## Flux de traitement d'une publication

1. **Échéance** : toutes les 20 s, le collecteur sélectionne les sources dont l'intervalle est écoulé (intervalle doublé à chaque échec, plafonné à 1 h).
2. **Récupération** : requête conditionnelle (`ETag`, `If-Modified-Since`) — un flux inchangé ne coûte presque rien. Pages HTML : contrôle `robots.txt`, visite limitée aux nouvelles pages.
3. **Dédoublonnage** : URL canonique (paramètres de suivi retirés) puis empreinte du titre sur 7 jours, toutes sources confondues. L'intégration en base est sérialisée pour garantir ce contrôle.
4. **Classification par règles** : thèmes A-J, sous-risques, mots-clés, acteurs, pertinence 0-100, criticité 0-3. Sous le seuil de pertinence : écartée (comptabilisée « hors sujet » dans le journal).
5. **Enregistrement** : métadonnées + extrait fourni par la source + lien d'origine ; PDF archivé si autorisé.
6. **Rapprochement** : similarité de titre/extrait avec les publications des 72 dernières heures → sujet (« cluster ») multi-sources.
7. **Alertes immédiates** : criticité ≥ élevée, source prioritaire, règles de surveillance.
8. **Analyse IA** (file d'attente, toutes les 30 s, sources prioritaires d'abord) : résumé, faits/allégations/hypothèses/interprétations, acteurs et rôles, risques, criticité révisée, signal faible. Les alertes sont réévaluées.
9. **Analyses périodiques** (10 min) : termes émergents, pics de volume, sujets en développement, contradictions entre sources (IA).
10. **Synthèses** : quotidienne et hebdomadaire, références [#id] vers les publications.

## Modèle de données (tables principales)

`sources` (configuration + santé de collecte), `articles` (publications + classification + analyse IA), `articles_fts` (index plein texte),
`clusters` (sujets rapprochés + analyse croisée), `alerts`, `watch_rules`, `reports`, `users`, `sessions`, `collection_runs` (journal de chaque collecte),
`audit_log` (actions des utilisateurs), `kv` (battement du collecteur, compteurs).

## Sécurité

- Authentification par identifiant / mot de passe (scrypt, 12 caractères min.), sessions serveur (jeton stocké sous forme d'empreinte), expiration 12 h.
- Rôles : lecteur, analyste, administrateur. Jeton CSRF sur tous les formulaires. Limitation à 5 essais de connexion / 15 min.
- En-têtes : CSP stricte (aucun script tiers), HSTS, X-Frame-Options, Referrer-Policy. Cookies `HttpOnly`, `SameSite=Lax`, `Secure` en production.
- Contenus collectés traités comme des données : échappement HTML systématique ; consigne explicite à l'IA d'ignorer toute instruction contenue dans les publications.
- Secrets dans `.env` (hors dépôt). Pare-feu : 22/80/443 uniquement. Journal d'audit des actions sensibles.

## Évolutivité

- **Volume** : SQLite convient jusqu'à plusieurs millions de lignes sur un serveur. Au-delà, ou pour plusieurs serveurs web, migrer vers PostgreSQL (le SQL est standard ; remplacer FTS5 par `tsvector`).
- **Sources** : ajout sans code (interface ou YAML) ; nouveaux types (API spécifique) = une fonction `fetch_xxx` dans `app/collector.py`.
- **Taxonomie** : entièrement paramétrable (`config/taxonomy.yaml`).
- **Coût IA** : seuil de pertinence, plafond quotidien, choix du modèle (`VEILLE_AI_MODEL`).
