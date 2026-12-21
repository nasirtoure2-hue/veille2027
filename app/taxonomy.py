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
    body = re.escape(t).replace(r"\ ", r"\s+")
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


def classify(title: str, body: str, source_category: str = "media", tx: Taxonomy | None = None) -> Classification:
    tx = tx or load()
    # Le titre compte double.
    t_title, t_body = norm(title), norm(body)
    text = f"{t_title} {t_title} {t_body}"

    risk_scores: dict[str, int] = {}
    kw: list[str] = []
    for rcode, terms in tx.risk_terms.items():
        s, found = _hits(terms, text)
        if s:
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
