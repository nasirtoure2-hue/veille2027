"""Génère docs/SOURCES.md et docs/TAXONOMIE.md à partir de config/*.yaml (python tools_gen_docs.py)."""
import yaml
from pathlib import Path

root = Path(__file__).parent
src = yaml.safe_load((root / "config/sources.yaml").read_text(encoding="utf-8"))["sources"]
tax = yaml.safe_load((root / "config/taxonomy.yaml").read_text(encoding="utf-8"))
CAT = {"institution": "1. Sources institutionnelles et officielles", "media": "2. Sources médiatiques", "agregateur": "3. Agrégateurs (détection large)",
       "specialise": "4. Sources spécialisées (think tanks, recherche, cybersécurité)", "academique": "5. Publications académiques"}
TYPE = {"rss": "Flux RSS/Atom", "html": "Page HTML surveillée", "gdelt": "API GDELT", "hal": "API HAL", "openalex": "API OpenAlex"}

out = ["# Cartographie des sources de veille", "",
       "_Document généré depuis `config/sources.yaml` (`python tools_gen_docs.py`)._", "",
       f"**{len(src)} sources** référencées, dont {sum(1 for s in src if s.get('enabled', True))} collectées automatiquement.", "",
       "## Principes de sélection et de collecte", "",
       "- **Priorité aux canaux officiels** : flux RSS/Atom publiés par les éditeurs, API ouvertes (GDELT, HAL, OpenAlex).",
       "- **Pages sans flux** (sites institutionnels) : surveillance de la page de liste uniquement, respect de `robots.txt`, intervalle ≥ 5 min, aucune authentification ni contournement de paywall.",
       "- **Fiabilité** : A = source officielle / primaire ; B = média ou organisme reconnu ; C = agrégateur, information à recouper avec la source d'origine.",
       "- **Agences de presse (AFP, Reuters, AP)** : elles ne proposent pas de flux public gratuit ; un accès direct nécessite une licence (API AFP, Reuters Connect, AP Media API). Leurs dépêches reprises par les éditeurs sont captées via les médias suivis et les agrégateurs.",
       "- **Vérification** : les URL n'ont pas pu être testées depuis l'environnement de développement. À la mise en service, lancer `python -m app.cli check-sources` ; la page « Sources » affiche ensuite l'état réel de chaque source en continu. Toute URL en échec doit être corrigée ou désactivée.",
       "- **Google News (agrégateur)** : flux de recherche publics utilisables pour un usage interne de veille ; les liens redirigent vers l'article de l'éditeur. Vérifier que l'usage reste conforme aux conditions de Google.",
       ""]
for cat, title in CAT.items():
    rows = [s for s in src if s.get("category") == cat]
    out += [f"## {title} ({len(rows)})", "", "| Source | Type | Fréquence | Fiabilité | Prioritaire | Point d'accès |", "|---|---|---|---|---|---|"]
    for s in rows:
        freq = f"{s.get('interval', 600) // 60} min" if s.get("enabled", True) else "désactivée"
        name = s["name"] + (f" — _{s['notes']}_" if s.get("notes") else "")
        out.append(f"| {name} | {TYPE.get(s.get('type','rss'))} | {freq} | {s.get('reliability','B')} | {'oui' if s.get('critical') else ''} | `{s['url']}` |")
    out.append("")
out += ["## Ajouter une source", "", "Depuis l'interface (administrateur) : **Sources → Ajouter une source**, ou dans `config/sources.yaml` puis `python -m app.cli import-sources`. Voir `docs/ADMINISTRATION.md`.", ""]
(root / "docs/SOURCES.md").write_text("\n".join(out), encoding="utf-8")

t = ["# Classification des risques et des thématiques", "", "_Document généré depuis `config/taxonomy.yaml` (`python tools_gen_docs.py`)._", "",
     "La classification combine (1) des **règles par mots-clés** toujours actives et (2) une **analyse IA** facultative qui affine thèmes, risques, criticité et signaux faibles. "
     "Les mots-clés sont modifiables dans `config/taxonomy.yaml` (redémarrer web et collecteur ensuite).", "",
     "## Niveaux de criticité (appréciation analytique, non une certitude)", "",
     "| Niveau | Signification |", "|---|---|",
     "| Faible | Information de contexte, sans risque identifié pour le scrutin |",
     "| Modéré | Risque à suivre ; élément potentiellement préoccupant |",
     "| Élevé | Menace sérieuse ou incident avéré significatif |",
     "| Critique | Menace grave ou imminente, incident majeur |", "",
     "## Score de pertinence (0-100)", "",
     "Combinaison de la présence de termes de risque (thèmes A-J, pondérés, titre compté double), du rattachement à l'échéance électorale (présidentielle, scrutin, candidats…) et du contexte français. "
     f"Les publications sous le seuil `VEILLE_MIN_RELEVANCE` (20 par défaut) sont écartées comme hors sujet, sauf pour les sources marquées « tout conserver ». L'analyse IA est réservée aux publications de pertinence ≥ `VEILLE_AI_MIN_RELEVANCE` (35).", ""]
for code, th in tax["themes"].items():
    t += [f"## {code}. {th['label']} — niveau estimé : {({3: 'critique', 2: 'élevé', 1: 'modéré'}).get(th.get('level'), 'non précisé')}", "", "| Code | Risque | Exemples de mots-clés |", "|---|---|---|"]
    for rc, r in th["risks"].items():
        kws = ", ".join(k.split("^")[0].rstrip("*") for k in r["keywords"][:8])
        t.append(f"| {rc} | {r['label']} | {kws} |")
    t.append("")
t += ["## Acteurs suivis (dictionnaire)", ""]
for cat, names in tax["actors"].items():
    t.append(f"- **{cat}** : {', '.join(names)}")
t += ["", "Les autres acteurs sont extraits automatiquement (heuristique sur les noms propres, ou analyse IA avec rôle de l'acteur).", ""]
(root / "docs/TAXONOMIE.md").write_text("\n".join(t), encoding="utf-8")
print("docs générées")
