"""Outils texte : normalisation, URL canoniques, empreintes, extraits, tokens."""
from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from bs4 import BeautifulSoup

TRACKING_PARAMS = re.compile(r"^(utm_|xtor|at_|fbclid|gclid|mc_|ref$|ref_|cmp|ito$|origin$|wt_|xts|ns_)", re.I)

STOPWORDS = set(
    """a au aux avec ce ces cet cette dans de des du elle en et eux il ils je la le les leur leurs lui ma mais me meme mes moi mon
    ne nos notre nous on ou par pas pour qu que qui sa se ses son sur ta te tes toi ton tu un une vos votre vous c d j l m n s t y
    ete etre avoir fait plus moins tres sans sous apres avant depuis entre contre selon vers chez comme si tout tous toute toutes
    est sont a ont sera seront etait etaient deja aussi encore alors donc ainsi ca cela ceci quand comment pourquoi quoi dont ou
    the of and to in for on with by from at as is are was were be been it its this that these those an or not but has have had will
    would can could about after over into new says said
    france francais francaise 2027 election elections presidentielle""".split()
)


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm(s: str) -> str:
    s = strip_accents(s or "").lower()
    s = s.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip()


def tokens(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9][a-z0-9\-]{1,}", norm(s)) if t not in STOPWORDS and not t.isdigit()]


def html_to_text(s: str | None, limit: int | None = None) -> str:
    if not s:
        return ""
    if "<" in s and ">" in s:
        s = BeautifulSoup(s, "html.parser").get_text(" ")
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    if limit and len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0] + "…"
    return s


def canonical_url(url: str) -> str:
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return url.strip()
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not TRACKING_PARAMS.match(k)]
    path = parts.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    host = (parts.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return urlunsplit((parts.scheme.lower() or "https", host, path, urlencode(query), ""))


def title_fingerprint(title: str) -> str:
    toks = sorted(set(tokens(title)))
    return hashlib.sha1(" ".join(toks).encode()).hexdigest()[:20]


def first_sentences(text: str, n: int = 3, max_chars: int = 600) -> str:
    sentences = re.split(r"(?<=[.!?…])\s+", text.strip())
    out = " ".join(sentences[:n]).strip()
    if len(out) > max_chars:
        out = out[:max_chars].rsplit(" ", 1)[0] + "…"
    return out


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def extract_capitalized(text: str, limit: int = 12) -> list[str]:
    """Heuristique d'extraction d'entités nommées (séquences de mots capitalisés)."""
    found: dict[str, int] = {}
    for m in re.finditer(r"\b([A-ZÉÈÀÂÎÔÛÇ][\w'’\-]+(?:\s+(?:de|du|des|la|le|d'|von|van)?\s*[A-ZÉÈÀÂÎÔÛÇ][\w'’\-]+){1,3})", text):
        name = m.group(1).strip()
        if len(name) < 5:
            continue
        found[name] = found.get(name, 0) + 1
    return [k for k, _ in sorted(found.items(), key=lambda kv: -kv[1])][:limit]
