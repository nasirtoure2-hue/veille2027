"""Classification par règles (toujours active, même sans IA).

Calcule pour chaque publication : thèmes, sous-risques, mots-clés trouvés,
acteurs connus, score de pertinence (0-100) et criticité indicative (0-3).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from .config import settings
from .text import extract_capitalized, norm

CRITICITY_LABELS = {0: "Faible", 1: "Modéré", 2: "Élevé", 3: "Critique"}
CRITICITY_KEYS = {0: "faible", 1: "modere", 2: "eleve", 3: "critique"}
CRITICITY_FROM_KEY = {v: k for k, v in CRITICITY_KEYS.items()}


@dataclass
class Term:
    raw: str
    pattern: re.Pattern
    weight: int


def _compile(term: str) -> Term:
    weight = 1
    if "^" in term:
        term, w = term.rsplit("^", 1)
        weight = int(w)
    t = norm(term)
    prefix = t.endswith("*")
    t = t.rstrip("*")
    # espace ou trait d'union interchangeables ; « * » au milieu d'une expression = fin de mot libre
    parts = re.split(r"([\s\-]+|\*)", t)
    body = "".join(r"[\s\-]+" if p.strip(" -") == "" and p else r"[a-z0-9\-]*" if p == "*" else re.escape(p) for p in parts)
    pat = r"(?<![a-z0-9])" + body + (r"[a-z0-9\-]*" if prefix else r"(?![a-z0-9])")
    return Term(raw=term.rstrip("*"), pattern=re.compile(pat), weight=weight)


@dataclass
class Taxonomy:
    themes: dict = field(default_factory=dict)
    risk_terms: dict[str, list[Term]] = field(default_factory=dict)
    risk_theme: dict[str, str] = field(default_factory=dict)
    election_strong: list[Term] = field(default_factory=list)
    france: list[Term] = field(default_factory=list)
    critical: dict[int, list[Term]] = field(default_factory=dict)
    actors: dict[str, list[tuple[str, re.Pattern]]] = field(default_factory=dict)
    levels: dict[str, int] = field(default_factory=dict)

    def theme_label(self, code: str | None) -> str:
        if not code:
            return "Non classé"
        if code in self.themes:
            return self.themes[code]["label"]
        th = self.risk_theme.get(code)
        if th:
            return self.themes[th]["risks"][code]["label"]
        return code

    def risk_label(self, code: str) -> str:
        th = self.risk_theme.get(code)
        return self.themes[th]["risks"][code]["label"] if th else code


@lru_cache(maxsize=1)
def load(path: str | None = None) -> Taxonomy:
    p = Path(path) if path else settings.config_dir / "taxonomy.yaml"
    data = yaml.safe_load(p.read_text(encoding="utf-8"))
    tx = Taxonomy(themes=data["themes"])
    for code, th in data["themes"].items():
        for rcode, risk in th["risks"].items():
            tx.risk_terms[rcode] = [_compile(k) for k in risk["keywords"]]
            tx.risk_theme[rcode] = code
    tx.levels = {code: int(th.get("level", 0)) for code, th in data["themes"].items()}
    tx.election_strong = [_compile(k) for k in data["election_context"]["strong"]]
    tx.france = [_compile(k) for k in data["election_context"]["france"]]
    tx.critical = {int(lvl): [_compile(k if k.endswith("*") else k + "*") for k in terms] for lvl, terms in data["critical_terms"].items()}
    for cat, names in (data.get("actors") or {}).items():
        lst = []
        for n in names:
            flags = 0 if len(n) <= 4 else re.I
            lst.append((n, re.compile(r"(?<![\w])" + re.escape(n) + r"(?![\w])", flags)))
        tx.actors[cat] = lst
    return tx


@dataclass
class Classification:
    theme: str | None
    themes: list[str]
    risks: list[str]
    keywords: list[str]
    actors: list[dict]
    relevance: int
    criticity: int
    election_score: int


def _hits(terms: list[Term], text: str) -> tuple[int, list[str]]:
    score, found = 0, []
    for t in terms:
        n = len(t.pattern.findall(text))
        if n:
            score += t.weight * min(n, 3)
            found.append(t.raw)
    return score, found


# ---- Lien avec l'élection présidentielle française (filtre strict de collecte) ----
_PRES_FR = re.compile(r"\bpresidentielles?\b|\b(course|candidat\w*|candidature|briguer|conquete) (a |pour |de )?l'? ?elysee\b")
_PRES_EN = re.compile(r"\bpresidential (election|race|campaign|candidate|bid|vote|ballot|poll|run)s?\b")
_Y2027 = re.compile(r"\b2027\b")
_ELEC = re.compile(r"\b(elections?|electora\w*|candidat\w*|campagne|scrutin|primaires?|sondages?|premier tour|second tour|elysee)\b")
_FRANCE = re.compile(
    r"\b(france|francais\w*|french|elysee|hexagone|rn|ps|ump|matignon|beauvau|viginum|arcom|cnccfp|insoumis\w*|lfi|rassemblement national|"
    r"renaissance|republicains|ecologistes|parti socialiste|reconquete|horizons|macron|le pen|bardella|melenchon|retailleau|"
    r"edouard philippe|attal|glucksmann|lisnard|tondelier|ruffin|roussel|zemmour|wauquiez|knafo|darmanin|villepin|nunez)\b")
_FOREIGN = re.compile(
    r"\b(americaine?s?|etats-unis|u\.s\.|united states|american|trump|biden|harris|bresil\w*|brazil\w*|roumani\w*|romania\w*|"
    r"pologne|poland|polish|portugal\w*|portugaise|colombi\w*|chili\w*|argentin\w*|coree|korea\w*|taiwan\w*|mexi\w*|perou|peru|"
    r"senegal\w*|ivoirien\w*|cameroun\w*|gabon\w*|tunisi\w*|algeri\w*|venezuel\w*|japan\w*|japon\w*|philippin\w*|indonesi\w*|"
    r"nigeria\w*|kenya\w*|ghana\w*|turquie|turkey|turkish|iran\w*|ukrain\w*|moldav\w*|georgi\w*|serbi\w*|croati\w*|slovaqu\w*|"
    r"tcheque|czech|autrich\w*|austria\w*|finland\w*|irland\w*|ireland|islande|iceland|egypt\w*|benin|togo\w*|guinee|mali|niger|"
    r"bolivi\w*|ecuador|equateur|uruguay|paraguay|costa rica|dominicain\w*|haiti\w*|madagas\w*|malgache\w*|comor\w*|congo\w*|rdc|"
    r"tchad\w*|burkina\w*|centrafri\w*|rwanda\w*|burundi\w*|ouganda|uganda|zimbabwe\w*|mozambi\w*|angola\w*|liberia\w*|"
    r"mauritani\w*|djibouti\w*|somali\w*|ethiopi\w*|soudan\w*|sudan\w*|libye|libya\w*|maroc\w*|morocc\w*|liban\w*|syri\w*|"
    r"israel\w*|irak\w*|iraq\w*|afghan\w*|pakistan\w*|inde|india\w*|sri lanka\w*|bangladesh\w*|chine|china|chinese|chinois\w*|"
    r"kazakh\w*|belarus\w*|bielorus\w*|lituani\w*|letton\w*|eston\w*|bulgar\w*|hongr\w*|hungar\w*|sloven\w*|grece|greece|greek|"
    r"chypr\w*|cyprus|nicaragua\w*|honduras|guatemal\w*|salvador\w*|panama\w*|cuba\w*)\b")


# Pages automatiques sans contenu (ex. « Nuku-Hiva : résultats de l'élection présidentielle 2027 »,
# une page par commune, vide avant le scrutin) : écartées.
_NOISE = re.compile(r"^[^:]{1,80}:\s*resultats (de l.?|des )?elections? presidentielles?\b")


def is_presidential(title: str, body: str = "") -> bool:
    """Vrai si la publication porte sur l'élection présidentielle FRANÇAISE (et seulement la France).

    1. Il faut un lien explicite avec la présidentielle : « présidentielle », course à l'Élysée,
       « presidential election », ou « 2027 » avec un terme électoral.
    2. Le titre décide d'abord : un titre qui nomme un autre pays sans nommer la France est écarté ;
       un titre qui nomme la France (ou ses acteurs) est retenu.
    3. Titre neutre : le texte doit parler de la France et d'aucun autre pays."""
    t, b = norm(title), norm(body)
    if _NOISE.search(t):
        return False
    text = f"{t} {b}"
    fr_pres = bool(_PRES_FR.search(text))
    en_pres = bool(_PRES_EN.search(text))
    y2027 = bool(_Y2027.search(text) and _ELEC.search(text))
    if not (fr_pres or en_pres or y2027):
        return False
    t_france, t_foreign = bool(_FRANCE.search(t)), bool(_FOREIGN.search(t))
    if t_foreign and not t_france:
        return False
    if t_france:
        return True
    if _FOREIGN.search(b):
        return False
    if _FRANCE.search(b) or _PRES_FR.search(t):
        return True
    # Français, sans autre pays : « présidentielle » ou « 2027 » + terme électoral
    return fr_pres or (y2027 and not en_pres and bool(re.search(r"\b(le|la|les|des|du|une)\b", text)))


def classify(title: str, body: str, source_category: str = "media", tx: Taxonomy | None = None) -> Classification:
    tx = tx or load()
    # Le titre compte double.
    t_title, t_body = norm(title), norm(body)
    text = f"{t_title} {t_title} {t_body}"

    risk_scores: dict[str, int] = {}
    kw: list[str] = []
    for rcode, terms in tx.risk_terms.items():
        s, found = _hits(terms, text)
        # Un risque n'est retenu qu'avec un signal suffisant (score ≥ 2) : un mot faible isolé
        # dans le corps du texte (« défiance », « manifestation »…) ne suffit pas.
        if s >= 2:
            risk_scores[rcode] = s
            kw.extend(found)
    theme_scores: dict[str, int] = {}
    for rcode, s in risk_scores.items():
        th = tx.risk_theme[rcode]
        theme_scores[th] = theme_scores.get(th, 0) + s

    elec, ekw = _hits(tx.election_strong, text)
    fr, _ = _hits(tx.france, text)
    kw.extend(ekw)

    risk_total = sum(risk_scores.values())
    # Pertinence : combinaison d'un signal "risque" et d'un signal "contexte électoral / France".
    rel = min(55, risk_total * 4) + min(30, elec * 3) + min(15, fr * 3)
    if risk_total and (elec or fr):
        rel += 10
    if source_category in {"institution", "specialise"}:
        rel += 5
    relevance = max(0, min(100, rel))

    crit = 0
    for lvl in (3, 2, 1):
        s, _ = _hits(tx.critical.get(lvl, []), text)
        if s:
            crit = lvl
            break
    # Niveau de la famille de risque (critique / élevé / modéré, estimé par l'utilisateur).
    crit = max([crit] + [tx.levels.get(th, 0) for th in theme_scores])
    # Une criticité élevée n'a de sens que si la publication est pertinente.
    if relevance < 30:
        crit = min(crit, 1)
    elif relevance < 50:
        crit = min(crit, 2)

    themes_sorted = [k for k, _ in sorted(theme_scores.items(), key=lambda kv: -kv[1])]
    risks_sorted = [k for k, _ in sorted(risk_scores.items(), key=lambda kv: -kv[1])]

    actors = extract_actors(f"{title}. {body}", tx)
    seen, uniq_kw = set(), []
    for k in kw:
        if k not in seen:
            seen.add(k)
            uniq_kw.append(k)
    return Classification(
        theme=themes_sorted[0] if themes_sorted else None,
        themes=themes_sorted,
        risks=risks_sorted[:6],
        keywords=uniq_kw[:15],
        actors=actors,
        relevance=relevance,
        criticity=crit,
        election_score=elec,
    )


def extract_actors(text: str, tx: Taxonomy | None = None) -> list[dict]:
    tx = tx or load()
    out: list[dict] = []
    seen: set[str] = set()
    for cat, lst in tx.actors.items():
        for name, pat in lst:
            if pat.search(text) and name.lower() not in seen:
                seen.add(name.lower())
                out.append({"name": name, "type": cat, "method": "dictionnaire"})
    for name in extract_capitalized(text, limit=8):
        if name.lower() not in seen and not any(name.lower() in s for s in seen):
            seen.add(name.lower())
            out.append({"name": name, "type": "entite", "method": "heuristique"})
    return out[:15]
