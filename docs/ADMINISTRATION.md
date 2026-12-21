# Guide d'administration

## Rôles

| Rôle | Droits |
|---|---|
| Lecteur | Consultation de tout le contenu, export CSV, préférences d'alerte e-mail |
| Analyste | + acquittement des alertes, règles de surveillance, synthèses à la demande, relance d'une analyse IA |
| Administrateur | + gestion des sources, des utilisateurs, journal et supervision |

## Utilisateurs

- Interface : **Administration → Utilisateurs** (création, rôle, désactivation, réinitialisation de mot de passe).
- Ligne de commande : `python -m app.cli create-user NOM --role analyst --email nom@exemple.fr` ; `python -m app.cli reset-password NOM`.
- En Docker : préfixer par `docker compose exec web`.
- Chaque utilisateur choisit dans **Mon compte** le niveau minimal des alertes reçues par e-mail.

## Sources

**Ajouter** : *Sources → Ajouter une source*. Champs :

| Champ | Rôle |
|---|---|
| Type `rss` | Flux RSS ou Atom (y compris requêtes Google News, API arXiv) |
| Type `html` | Page de liste sans flux. Paramètres JSON : `link_selector` (sélecteur CSS des liens), `include` (expression régulière filtrant les URL), `max_items`, `max_visits` |
| Type `gdelt` | Paramètres : `query` (syntaxe GDELT), `timespan` (ex. `1d`), `maxrecords` |
| Type `hal` | Paramètre `query` (syntaxe Solr HAL) |
| Type `openalex` | Paramètres `search`, `from_days` |
| Intervalle | En secondes, minimum 60. Recommandé : 120-300 s pour les sources critiques, 600-900 s pour les médias, 3600 s+ pour les think tanks |
| Prioritaire | Passe en tête de la file d'analyse IA ; publications pertinentes signalées en alerte « publication sensible » |
| Tout conserver | Désactive le filtre hors sujet (sources entièrement pertinentes : VIGINUM, CERT-FR…) |
| Archiver les PDF | À cocher uniquement si la diffusion des documents est libre (documents publics, Licence Ouverte) |

**Avant d'ajouter une page HTML**, vérifier l'absence de flux RSS (souvent `/feed`, `/rss`, ou balise `<link rel="alternate" type="application/rss+xml">` dans le code de la page) et les conditions d'utilisation du site.

**Désactiver plutôt que supprimer** : la suppression efface aussi l'historique des publications de la source.

**Import en masse** : éditer `config/sources.yaml` puis `python -m app.cli import-sources` (met à jour les sources existantes par leur `key`).

**Contrôle** : `python -m app.cli check-sources` teste toutes les sources et affiche un rapport OK/ÉCHEC.

## Règles de surveillance

*Analyse → Règles de surveillance*. Syntaxe : `deepfake candidat` (ET), `a | b` (OU), `"expression exacte"`, `-terme` (exclusion).
Exemples utiles :
- `deepfake candidat | "vidéo truquée" présidentielle` → Élevé
- `bureau de vote menace | urnes sabotage` → Critique
- `viginum | "storm-1516" | doppelganger` → Modéré
- `cyberattaque parti | piratage "équipe de campagne"` → Élevé

## Taxonomie

`config/taxonomy.yaml` : mots-clés par risque (`mot*` = préfixe, `^N` = poids), termes de criticité, dictionnaire d'acteurs.
Après modification : redémarrer (`docker compose restart web worker`), puis régénérer la documentation (`python tools_gen_docs.py`).

## Analyse IA

- Activer : renseigner `ANTHROPIC_API_KEY` dans `.env` (clé créée sur https://platform.claude.com), puis `docker compose up -d`.
- Réglages : `VEILLE_AI_MODEL` (défaut `claude-opus-5-5` ; `claude-sonnet-5-5` ou `claude-haiku-5-5` pour réduire le coût), `VEILLE_AI_MIN_RELEVANCE`, `VEILLE_AI_DAILY_LIMIT`, `VEILLE_AI_EFFORT`.
- Ordre de grandeur indicatif : quelques centaines d'analyses par jour. Le coût dépend du modèle et du volume ; surveiller la console Anthropic et le compteur « Analyses IA aujourd'hui » (Journal & supervision).
- Sans clé, la plateforme reste pleinement fonctionnelle (règles, résumés extractifs, détection statistique).

## Alertes e-mail

Renseigner `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`. Les alertes en attente sont regroupées et envoyées chaque minute.
Une erreur d'envoi apparaît dans *Journal & supervision*.

## Rétention (suppression automatique)

`VEILLE_RETENTION_DAYS` dans `.env` : `0` = tout conserver ; `2` = on garde aujourd'hui et hier, et chaque nuit à 00:05
tout ce qui a été collecté avant hier est supprimé (publications, alertes, sujets, PDF, journal de collecte).
Les compteurs quotidiens (graphiques), les synthèses et le journal d'audit sont conservés. Purge manuelle : `python -m app.cli purge`.

## Commandes utiles

| Commande | Effet |
|---|---|
| `python -m app.cli collect [--source CLE]` | Collecte immédiate |
| `python -m app.cli analyze` | Traite la file d'analyse IA |
| `python -m app.cli detect` | Lance la détection des signaux faibles |
| `python -m app.cli report daily\|weekly` | Génère une synthèse |
| `python -m app.cli backup` | Sauvegarde immédiate |
