# Cartographie des sources de veille

_Document généré depuis `config/sources.yaml` (`python tools_gen_docs.py`)._

**70 sources** référencées, dont 67 collectées automatiquement.

## Principes de sélection et de collecte

- **Priorité aux canaux officiels** : flux RSS/Atom publiés par les éditeurs, API ouvertes (GDELT, HAL, OpenAlex).
- **Pages sans flux** (sites institutionnels) : surveillance de la page de liste uniquement, respect de `robots.txt`, intervalle ≥ 5 min, aucune authentification ni contournement de paywall.
- **Fiabilité** : A = source officielle / primaire ; B = média ou organisme reconnu ; C = agrégateur, information à recouper avec la source d'origine.
- **Agences de presse (AFP, Reuters, AP)** : elles ne proposent pas de flux public gratuit ; un accès direct nécessite une licence (API AFP, Reuters Connect, AP Media API). Leurs dépêches reprises par les éditeurs sont captées via les médias suivis et les agrégateurs.
- **Vérification** : les URL n'ont pas pu être testées depuis l'environnement de développement. À la mise en service, lancer `python -m app.cli check-sources` ; la page « Sources » affiche ensuite l'état réel de chaque source en continu. Toute URL en échec doit être corrigée ou désactivée.
- **Google News (agrégateur)** : flux de recherche publics utilisables pour un usage interne de veille ; les liens redirigent vers l'article de l'éditeur. Vérifier que l'usage reste conforme aux conditions de Google.

## 1. Sources institutionnelles et officielles (20)

| Source | Type | Fréquence | Fiabilité | Prioritaire | Point d'accès |
|---|---|---|---|---|---|
| CERT-FR (ANSSI) — Alertes | Flux RSS/Atom | 3 min | A | oui | `https://www.cert.ssi.gouv.fr/alerte/feed/` |
| CERT-FR (ANSSI) — Menaces et incidents | Flux RSS/Atom | 5 min | A | oui | `https://www.cert.ssi.gouv.fr/cti/feed/` |
| CERT-FR (ANSSI) — Actualités | Flux RSS/Atom | 15 min | A |  | `https://www.cert.ssi.gouv.fr/actualite/feed/` |
| ANSSI — Actualités (cyber.gouv.fr) | Page HTML surveillée | 5 min | A | oui | `https://cyber.gouv.fr/actualites` |
| SGDSN / VIGINUM — Publications — _VIGINUM publie ses rapports techniques via le site du SGDSN._ | Page HTML surveillée | 5 min | A | oui | `https://www.sgdsn.gouv.fr/publications` |
| Ministère de l'Intérieur — Communiqués | Page HTML surveillée | 5 min | A | oui | `https://www.interieur.gouv.fr/actualites/communiques-de-presse` |
| Ministère de l'Intérieur — Élections | Page HTML surveillée | 5 min | A | oui | `https://www.interieur.gouv.fr/actualites/elections` |
| Gouvernement / SIG — info.gouv.fr | Page HTML surveillée | 10 min | A |  | `https://www.info.gouv.fr/actualite` |
| Élysée — Toutes les actualités | Page HTML surveillée | 10 min | A |  | `https://www.elysee.fr/toutes-les-actualites` |
| Vie-publique.fr (DILA) — Actualités | Flux RSS/Atom | 15 min | A |  | `https://www.vie-publique.fr/rss` |
| Assemblée nationale — Actualités | Page HTML surveillée | 15 min | A |  | `https://www.assemblee-nationale.fr/dyn/actualites-accueil-hub` |
| Sénat — Communiqués de presse | Flux RSS/Atom | 15 min | A |  | `https://www.senat.fr/rss/presse.rss` |
| Sénat — Rapports | Flux RSS/Atom | 60 min | A |  | `https://www.senat.fr/rss/rapports.rss` |
| Conseil constitutionnel — Actualités | Page HTML surveillée | 5 min | A | oui | `https://www.conseil-constitutionnel.fr/actualites` |
| CNCCFP — Actualités | Page HTML surveillée | 60 min | A |  | `https://www.cnccfp.fr/` |
| ARCOM — Espace presse | Page HTML surveillée | 30 min | A |  | `https://www.arcom.fr/presse` |
| Commission européenne — Salle de presse — _Flux RSS de la salle de presse ; filtre thématique appliqué par la plateforme._ | Flux RSS/Atom | 30 min | A |  | `https://ec.europa.eu/commission/presscorner/api/rss?language=fr` |
| Parlement européen — Communiqués | Flux RSS/Atom | 30 min | A |  | `https://www.europarl.europa.eu/rss/doc/press-releases/fr.xml` |
| OTAN — Actualités | Flux RSS/Atom | 30 min | A |  | `https://www.nato.int/cps/rss/en/natohq/rssFeed.xsl/rssFeed.xml` |
| EUvsDisinfo (SEAE East StratCom) | Flux RSS/Atom | 30 min | A |  | `https://euvsdisinfo.eu/feed/` |

## 2. Sources médiatiques (24)

| Source | Type | Fréquence | Fiabilité | Prioritaire | Point d'accès |
|---|---|---|---|---|---|
| Le Monde — Politique | Flux RSS/Atom | 5 min | B | oui | `https://www.lemonde.fr/politique/rss_full.xml` |
| Le Monde — À la une | Flux RSS/Atom | 5 min | B |  | `https://www.lemonde.fr/rss/une.xml` |
| Le Monde — Pixels (numérique) | Flux RSS/Atom | 10 min | B |  | `https://www.lemonde.fr/pixels/rss_full.xml` |
| Le Monde — International | Flux RSS/Atom | 10 min | B |  | `https://www.lemonde.fr/international/rss_full.xml` |
| Le Figaro — Politique | Flux RSS/Atom | 5 min | B | oui | `https://www.lefigaro.fr/rss/figaro_politique.xml` |
| Le Figaro — Actualité France | Flux RSS/Atom | 10 min | B |  | `https://www.lefigaro.fr/rss/figaro_actualite-france.xml` |
| Libération — Politique | Flux RSS/Atom | 5 min | B |  | `https://www.liberation.fr/arc/outboundfeeds/rss-all/category/politique/?outputType=xml` |
| Les Échos — Politique & Société | Flux RSS/Atom | 10 min | B |  | `https://syndication.lesechos.fr/rss/rss_politique.xml` |
| Franceinfo — Politique | Flux RSS/Atom | 5 min | B | oui | `https://www.francetvinfo.fr/politique.rss` |
| Franceinfo — Les titres | Flux RSS/Atom | 5 min | B |  | `https://www.francetvinfo.fr/titres.rss` |
| France 24 — France | Flux RSS/Atom | 10 min | B |  | `https://www.france24.com/fr/france/rss` |
| France 24 — Europe | Flux RSS/Atom | 15 min | B |  | `https://www.france24.com/fr/europe/rss` |
| BFMTV — Politique | Flux RSS/Atom | 5 min | B |  | `https://www.bfmtv.com/rss/politique/` |
| BFMTV — Police-Justice | Flux RSS/Atom | 10 min | B |  | `https://www.bfmtv.com/rss/police-justice/` |
| TF1 Info / LCI — À la une | Flux RSS/Atom | 10 min | B |  | `https://www.tf1info.fr/feeds/rss-une.xml` |
| 20 Minutes — Politique | Flux RSS/Atom | 10 min | B |  | `https://www.20minutes.fr/feeds/rss-politique.xml` |
| Ouest-France — À la une (régional) | Flux RSS/Atom | 15 min | B |  | `https://www.ouest-france.fr/rss/une` |
| Politico Europe | Flux RSS/Atom | 10 min | B |  | `https://www.politico.eu/feed/` |
| Euractiv France | Flux RSS/Atom | 15 min | B |  | `https://www.euractiv.fr/feed/` |
| Euractiv (EN) | Flux RSS/Atom | 15 min | B |  | `https://www.euractiv.com/feed/` |
| AFP Factuel (fact-checking) | Flux RSS/Atom | 15 min | B |  | `https://factuel.afp.com/rss.xml` |
| AFP — Fil d'agence (API AFP) — _Pas de flux public. Accès direct via l'API AFP sous licence commerciale. En attendant, les dépêches reprises par les éditeurs sont captées via Google News / GDELT._ | Flux RSS/Atom | désactivée | A |  | `https://www.afp.com/fr/produits/api` |
| Reuters — Reuters Connect — _Flux RSS publics arrêtés par Reuters. Accès via Reuters Connect (licence). Couverture partielle via agrégateurs._ | Flux RSS/Atom | désactivée | A |  | `https://www.reutersconnect.com/` |
| Associated Press — AP Media API — _Pas de RSS officiel. Accès via AP Media API (licence). Couverture partielle via agrégateurs._ | Flux RSS/Atom | désactivée | A |  | `https://developer.ap.org/` |

## 3. Agrégateurs (détection large) (8)

| Source | Type | Fréquence | Fiabilité | Prioritaire | Point d'accès |
|---|---|---|---|---|---|
| Google News — ingérence / élection | Flux RSS/Atom | 5 min | C | oui | `https://news.google.com/rss/search?q=ing%C3%A9rence+%C3%A9lection+pr%C3%A9sidentielle+when:7d&hl=fr&gl=FR&ceid=FR:fr` |
| Google News — désinformation présidentielle | Flux RSS/Atom | 5 min | C | oui | `https://news.google.com/rss/search?q=(d%C3%A9sinformation+OR+deepfake+OR+VIGINUM)+pr%C3%A9sidentielle&hl=fr&gl=FR&ceid=FR:fr` |
| Google News — menaces candidats / élus | Flux RSS/Atom | 10 min | C |  | `https://news.google.com/rss/search?q=(menaces+OR+agression)+(candidat+OR+%C3%A9lu)+pr%C3%A9sidentielle+2027&hl=fr&gl=FR&ceid=FR:fr` |
| Google News — cyberattaque France institutions | Flux RSS/Atom | 10 min | C |  | `https://news.google.com/rss/search?q=cyberattaque+(minist%C3%A8re+OR+institution+OR+parti)+France+when:7d&hl=fr&gl=FR&ceid=FR:fr` |
| Google News — dépêches AFP présidentielle 2027 | Flux RSS/Atom | 5 min | C |  | `https://news.google.com/rss/search?q=AFP+pr%C3%A9sidentielle+2027&hl=fr&gl=FR&ceid=FR:fr` |
| Google News (EN) — France 2027 election interference | Flux RSS/Atom | 15 min | C |  | `https://news.google.com/rss/search?q=France+2027+election+(interference+OR+disinformation+OR+threat)&hl=en-US&gl=US&ceid=US:en` |
| GDELT — Couverture mondiale élection France | API GDELT | 15 min | C |  | `https://api.gdeltproject.org/api/v2/doc/doc` |
| GDELT — Opérations d'influence visant la France | API GDELT | 30 min | C |  | `https://api.gdeltproject.org/api/v2/doc/doc` |

## 4. Sources spécialisées (think tanks, recherche, cybersécurité) (15)

| Source | Type | Fréquence | Fiabilité | Prioritaire | Point d'accès |
|---|---|---|---|---|---|
| IRIS — Institut de relations internationales et stratégiques | Flux RSS/Atom | 60 min | B |  | `https://www.iris-france.org/feed/` |
| IFRI — Institut français des relations internationales | Flux RSS/Atom | 60 min | B |  | `https://www.ifri.org/fr/rss.xml` |
| Fondation Jean-Jaurès | Flux RSS/Atom | 60 min | B |  | `https://www.jean-jaures.org/feed/` |
| Fondapol | Flux RSS/Atom | 60 min | B |  | `https://www.fondapol.org/feed/` |
| Institut Montaigne | Flux RSS/Atom | 60 min | B |  | `https://www.institutmontaigne.org/rss.xml` |
| Conspiracy Watch | Flux RSS/Atom | 30 min | B |  | `https://www.conspiracywatch.info/feed` |
| EU DisinfoLab | Flux RSS/Atom | 30 min | B |  | `https://www.disinfo.eu/feed/` |
| DFRLab (Atlantic Council) | Flux RSS/Atom | 30 min | B |  | `https://dfrlab.org/feed/` |
| Institute for Strategic Dialogue (ISD) | Flux RSS/Atom | 30 min | B |  | `https://www.isdglobal.org/feed/` |
| Microsoft Security Blog (Threat Intelligence / MTAC) | Flux RSS/Atom | 30 min | B |  | `https://www.microsoft.com/en-us/security/blog/feed/` |
| Google Threat Analysis Group | Flux RSS/Atom | 60 min | B |  | `https://blog.google/threat-analysis-group/rss/` |
| The Record (Recorded Future News) | Flux RSS/Atom | 15 min | B |  | `https://therecord.media/feed` |
| BleepingComputer | Flux RSS/Atom | 15 min | B |  | `https://www.bleepingcomputer.com/feed/` |
| ZATAZ (cybersécurité FR) | Flux RSS/Atom | 30 min | B |  | `https://www.zataz.com/feed/` |
| Next (ex-Next INpact) | Flux RSS/Atom | 30 min | B |  | `https://next.ink/feed/` |

## 5. Publications académiques (3)

| Source | Type | Fréquence | Fiabilité | Prioritaire | Point d'accès |
|---|---|---|---|---|---|
| HAL — Archives ouvertes (ingérence, désinformation, élections) | API HAL | 360 min | B |  | `https://api.archives-ouvertes.fr/search/` |
| OpenAlex — Recherche (désinformation électorale, France) | API OpenAlex | 360 min | B |  | `https://api.openalex.org/works` |
| arXiv — Désinformation & élections | Flux RSS/Atom | 360 min | B |  | `https://export.arxiv.org/api/query?search_query=abs:(disinformation+AND+election)&sortBy=submittedDate&sortOrder=descending&max_results=25` |

## Ajouter une source

Depuis l'interface (administrateur) : **Sources → Ajouter une source**, ou dans `config/sources.yaml` puis `python -m app.cli import-sources`. Voir `docs/ADMINISTRATION.md`.
