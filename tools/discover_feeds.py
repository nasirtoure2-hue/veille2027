"""Découverte des flux RSS/Atom des sites listés dans config/sources_utilisateur.csv.

Pour chaque site : lecture de la page d'accueil (liens <link rel="alternate">), essai des adresses
usuelles (/feed, /rss…), validation de chaque flux (entrées, date la plus récente).
Pour les sites sans flux exploitable : test de la couverture par Google Actualités (site:domaine).
Résultat : JSON sur la sortie standard. Usage : python tools/discover_feeds.py > decouverte.json
"""
from __future__ import annotations

import csv
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import feedparser
import httpx
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (compatible; Veille2027/1.0; veille strategique; +https://github.com/nasirtoure2-hue/veille2027)"
COMMON = ["/feed/", "/feed", "/rss", "/rss.xml", "/rss/", "/feeds/all.rss", "/atom.xml", "/index.xml", "/fr/rss", "/fr/feed", "/actualites/rss", "/rss/une.xml"]
ROOT = Path(__file__).resolve().parent.parent


def newest(fp) -> str | None:
    best = None
    for e in fp.entries:
        st = e.get("published_parsed") or e.get("updated_parsed")
        try:
            d = datetime(*st[:6], tzinfo=timezone.utc) if st else None
        except (TypeError, ValueError):
            d = None
        if d:
            best = d if best is None or d > best else best
    return best.isoformat() if best else None


def check_feed(client: httpx.Client, url: str) -> dict | None:
    try:
        r = client.get(url)
    except Exception:
        return None
    if r.status_code != 200 or not r.content:
        return None
    try:
        fp = feedparser.parse(r.content)
    except Exception:
        return None
    if not fp.entries or not fp.version:
        return None
    dated = sum(1 for e in fp.entries if e.get("published_parsed") or e.get("updated_parsed"))
    return {"url": str(r.url), "title": (fp.feed.get("title") or "")[:120], "entries": len(fp.entries), "dated": dated, "newest": newest(fp)}


def discover(row: dict) -> dict:
    try:
        return _discover(row)
    except Exception as e:  # un site ne doit pas interrompre les autres
        return {**row, "feeds": [], "home_status": None, "error": f"{type(e).__name__}: {str(e)[:120]}"}


def _discover(row: dict) -> dict:
    site = row["site"]
    out = {**row, "feeds": [], "home_status": None, "error": None}
    with httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": UA, "Accept-Language": "fr,en;q=0.8"}) as c:
        cands: list[str] = []
        try:
            r = c.get(site)
            out["home_status"] = r.status_code
            if r.status_code == 200 and "html" in r.headers.get("content-type", ""):
                soup = BeautifulSoup(r.text, "html.parser")
                for l in soup.find_all("link", rel=lambda v: v and "alternate" in v):
                    t = (l.get("type") or "").lower()
                    if ("rss" in t or "atom" in t or "xml" in t) and l.get("href"):
                        cands.append(urljoin(str(r.url), l["href"]))
                for a in soup.find_all("a", href=True):
                    h = a["href"]
                    if any(k in h.lower() for k in ("rss", "/feed", "atom.xml")) and len(cands) < 40:
                        cands.append(urljoin(str(r.url), h))
        except Exception as e:
            out["error"] = f"{type(e).__name__}: {str(e)[:120]}"
        base = f"{urlsplit(site).scheme}://{urlsplit(site).netloc}"
        path = urlsplit(site).path.rstrip("/")
        for p in COMMON:
            cands.append(base + path + p)
            if path:
                cands.append(base + p)
        seen = set()
        for u in cands:
            if u in seen or len(out["feeds"]) >= 12:
                continue
            seen.add(u)
            f = check_feed(c, u)
            if f and f["url"] not in {x["url"] for x in out["feeds"]}:
                out["feeds"].append(f)
    return out


def gnews(client: httpx.Client, domain: str) -> dict:
    url = f"https://news.google.com/rss/search?q={quote('site:' + domain)}+when:2d&hl=fr&gl=FR&ceid=FR:fr"
    try:
        r = client.get(url)
        fp = feedparser.parse(r.content)
        return {"status": r.status_code, "entries": len(fp.entries), "newest": newest(fp)}
    except Exception as e:
        return {"status": None, "entries": 0, "error": type(e).__name__}


def main() -> int:
    rows = list(csv.DictReader(open(ROOT / "config" / "sources_utilisateur.csv", encoding="utf-8"), delimiter=";"))
    with ThreadPoolExecutor(16) as pool:
        res = list(pool.map(discover, rows))
    with httpx.Client(timeout=15, follow_redirects=True, headers={"User-Agent": UA}) as c:
        for r in res:
            dom = urlsplit(r["site"]).netloc.removeprefix("www.") + urlsplit(r["site"]).path.rstrip("/")
            r["gnews"] = gnews(c, dom)
            time.sleep(1.2)
    json.dump(res, sys.stdout, ensure_ascii=False, indent=1)
    ok = sum(1 for r in res if r["feeds"])
    print(f"\n{ok}/{len(res)} sites avec au moins un flux valide", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
