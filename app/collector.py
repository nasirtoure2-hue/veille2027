"""Collecte automatisée des sources.

Principes :
- flux RSS/Atom et API officielles en priorité ;
- requêtes conditionnelles (ETag / Last-Modified) pour limiter la charge ;
- pages HTML sans flux : surveillance de la page de liste, respect de robots.txt,
  fréquence raisonnable, aucun contournement de paywall ni d'authentification ;
- aucune publication n'est fabriquée : seuls les éléments réellement présents
  dans la source sont enregistrés, avec leur lien d'origine.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import logging
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import feedparser
import httpx
from bs4 import BeautifulSoup

from . import alerts, clustering, db
from .config import settings
from .taxonomy import classify, is_presidential
from .text import canonical_url, first_sentences, html_to_text, title_fingerprint

log = logging.getLogger("veille.collector")
# Les téléchargements sont parallèles, mais l'intégration en base est sérialisée
# pour que la déduplication inter-sources soit fiable.
_ingest_lock = threading.Lock()


@dataclass
class RawItem:
    url: str
    title: str
    published_at: str | None = None
    excerpt: str = ""
    publisher: str | None = None
    pdf_url: str | None = None
    lang: str | None = None
    extra: dict = field(default_factory=dict)


class FetchError(Exception):
    def __init__(self, msg: str, status: int | None = None):
        super().__init__(msg)
        self.status = status


def http_client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": settings.user_agent, "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.6"},
        timeout=settings.http_timeout,
        follow_redirects=True,
    )


# ---------------------------------------------------------------- robots.txt
_robots_cache: dict[str, tuple[float, RobotFileParser | None]] = {}


def robots_allowed(client: httpx.Client, url: str) -> bool:
    parts = urlsplit(url)
    base = f"{parts.scheme}://{parts.netloc}"
    cached = _robots_cache.get(base)
    if not cached or time.time() - cached[0] > 86400:
        rp: RobotFileParser | None = RobotFileParser()
        try:
            r = client.get(base + "/robots.txt")
            if r.status_code == 200:
                rp.parse(r.text.splitlines())
            elif r.status_code in (401, 403):
                rp.parse(["User-agent: *", "Disallow: /"])
            else:
                rp = None  # pas de robots.txt = pas de restriction
        except httpx.HTTPError:
            rp = None
        _robots_cache[base] = (time.time(), rp)
        cached = _robots_cache[base]
    rp = cached[1]
    return True if rp is None else rp.can_fetch(settings.user_agent, url)


# ---------------------------------------------------------------- dates
def _iso_from_struct(st) -> str | None:
    if not st:
        return None
    try:
        return datetime.fromtimestamp(calendar.timegm(st), tz=timezone.utc).isoformat()
    except (OverflowError, ValueError, TypeError):
        return None


def _iso_from_text(s: str | None) -> str | None:
    if not s:
        return None
    s = s.strip()
    for fmt in ("%Y%m%dT%H%M%SZ", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            d = datetime.strptime(s, fmt)
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return d.astimezone(timezone.utc).isoformat()
        except ValueError:
            continue
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).isoformat()
    except ValueError:
        return None


# ---------------------------------------------------------------- fetchers
def _conditional_get(client: httpx.Client, source, url: str | None = None, params: dict | None = None) -> httpx.Response | None:
    headers = {}
    if source["etag"]:
        headers["If-None-Match"] = source["etag"]
    if source["last_modified"]:
        headers["If-Modified-Since"] = source["last_modified"]
    r = client.get(url or source["url"], headers=headers, params=params)
    if r.status_code == 304:
        return None
    if r.status_code >= 400:
        raise FetchError(f"HTTP {r.status_code}", r.status_code)
    db.ex(
        "UPDATE sources SET etag=?, last_modified=? WHERE id=?",
        (r.headers.get("etag"), r.headers.get("last-modified"), source["id"]),
    )
    return r


def fetch_rss(client: httpx.Client, source, params: dict) -> list[RawItem]:
    r = _conditional_get(client, source)
    if r is None:
        return []
    feed = feedparser.parse(r.content)
    if feed.bozo and not feed.entries:
        raise FetchError(f"Flux illisible : {feed.bozo_exception}", r.status_code)
    is_agg = source["category"] == "agregateur"
    items = []
    for e in feed.entries[: params.get("max_items", 100)]:
        link = e.get("link")
        title = html_to_text(e.get("title"))
        if not link or not title:
            continue
        publisher = None
        if is_agg:
            src = e.get("source")
            if isinstance(src, dict):
                publisher = src.get("title")
            if publisher and title.endswith(" - " + publisher):
                title = title[: -len(publisher) - 3].strip()
        excerpt = html_to_text(e.get("summary") or e.get("description") or "", limit=1500)
        if is_agg and excerpt.startswith(title[:40]):
            excerpt = ""  # Google News répète le titre dans la description
        pdf = None
        for enc in e.get("enclosures", []) or []:
            if "pdf" in (enc.get("type") or "") or (enc.get("href") or "").lower().endswith(".pdf"):
                pdf = enc.get("href")
        for l in e.get("links", []) or []:
            if (l.get("type") == "application/pdf" or (l.get("href") or "").lower().endswith(".pdf")) and not pdf:
                pdf = l.get("href")
        if link.lower().endswith(".pdf"):
            pdf = link
        items.append(
            RawItem(
                url=link,
                title=title,
                published_at=_iso_from_struct(e.get("published_parsed") or e.get("updated_parsed")),
                excerpt=excerpt,
                publisher=publisher,
                pdf_url=pdf,
            )
        )
    return items


def _page_meta(client: httpx.Client, url: str) -> dict:
    """Métadonnées publiques d'une page (titre, date, description, texte)."""
    r = client.get(url)
    if r.status_code >= 400:
        return {}
    ctype = r.headers.get("content-type", "")
    if "pdf" in ctype:
        return {"pdf": True}
    soup = BeautifulSoup(r.text, "html.parser")

    def meta(*names):
        for n in names:
            tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
            if tag and tag.get("content"):
                return tag["content"].strip()
        return None

    date = meta("article:published_time", "og:published_time", "date", "DC.date", "dcterms.date")
    if not date:
        t = soup.find("time", attrs={"datetime": True})
        date = t["datetime"] if t else None
    paras = [p.get_text(" ", strip=True) for p in soup.select("article p, main p")] or [p.get_text(" ", strip=True) for p in soup.find_all("p")]
    text = " ".join(p for p in paras if len(p) > 40)
    pdf = None
    for a in soup.select("a[href$='.pdf'], a[href*='.pdf?']"):
        pdf = urljoin(url, a["href"])
        break
    return {
        "title": meta("og:title", "twitter:title") or (soup.title.get_text(strip=True) if soup.title else None),
        "date": _iso_from_text(date) if date else None,
        "description": meta("og:description", "description"),
        "text": text[:15000],
        "pdf": pdf,
    }


def fetch_html(client: httpx.Client, source, params: dict) -> list[RawItem]:
    url = source["url"]
    if not robots_allowed(client, url):
        raise FetchError("Collecte interdite par robots.txt — source à désactiver ou à remplacer par un flux officiel")
    r = client.get(url)
    if r.status_code >= 400:
        raise FetchError(f"HTTP {r.status_code}", r.status_code)
    soup = BeautifulSoup(r.text, "html.parser")
    sel = params.get("link_selector", "a[href]")
    include = re.compile(params["include"]) if params.get("include") else None
    seen, links = set(), []
    for a in soup.select(sel):
        href = urljoin(url, a.get("href", ""))
        text = re.sub(r"\s+", " ", a.get_text(" ", strip=True))
        if not href.startswith("http") or href in seen or len(text) < 12:
            continue
        if include and not include.search(href):
            continue
        if canonical_url(href) == canonical_url(url):
            continue
        seen.add(href)
        links.append((href, text))
    links = links[: params.get("max_items", 40)]
    # Ne visiter que les nouvelles pages (limite par passage pour rester raisonnable)
    known = {
        r["canonical_url"]
        for r in db.q(
            f"SELECT canonical_url FROM articles WHERE canonical_url IN ({','.join('?' * len(links))})",
            [canonical_url(h) for h, _ in links],
        )
    } if links else set()
    items, visits = [], 0
    for href, text in links:
        if canonical_url(href) in known:
            continue
        meta = {}
        if visits < params.get("max_visits", 10) and robots_allowed(client, href):
            visits += 1
            try:
                meta = _page_meta(client, href)
            except httpx.HTTPError:
                meta = {}
            time.sleep(0.5)
        items.append(
            RawItem(
                url=href,
                title=(meta.get("title") or text)[:400],
                published_at=meta.get("date"),
                excerpt=html_to_text(meta.get("description") or "", limit=1500),
                pdf_url=href if (meta.get("pdf") is True or href.lower().endswith(".pdf")) else meta.get("pdf"),
                extra={"fulltext": meta.get("text", "")},
            )
        )
    return items


def fetch_gdelt(client: httpx.Client, source, params: dict) -> list[RawItem]:
    p = {
        "query": params["query"],
        "mode": "artlist",
        "format": "json",
        "maxrecords": params.get("maxrecords", 75),
        "timespan": params.get("timespan", "1d"),
        "sort": "datedesc",
    }
    r = client.get(source["url"], params=p)
    if r.status_code >= 400:
        raise FetchError(f"HTTP {r.status_code}", r.status_code)
    try:
        data = r.json()
    except ValueError as e:
        raise FetchError(f"Réponse GDELT non JSON : {r.text[:120]}") from e
    items = []
    for a in data.get("articles", []):
        if not a.get("url") or not a.get("title"):
            continue
        items.append(
            RawItem(
                url=a["url"],
                title=html_to_text(a["title"]),
                published_at=_iso_from_text(a.get("seendate")),
                publisher=a.get("domain"),
                lang=(a.get("language") or "")[:2].lower() or None,
            )
        )
    return items


def fetch_hal(client: httpx.Client, source, params: dict) -> list[RawItem]:
    p = {
        "q": params["query"],
        "fl": "title_s,uri_s,producedDate_tdate,submittedDate_tdate,abstract_s,authFullName_s,fileMain_s,docType_s",
        "sort": "submittedDate_tdate desc",
        "rows": params.get("rows", 30),
        "wt": "json",
    }
    r = client.get(source["url"], params=p)
    if r.status_code >= 400:
        raise FetchError(f"HTTP {r.status_code}", r.status_code)
    items = []
    for d in r.json().get("response", {}).get("docs", []):
        title = (d.get("title_s") or [""])[0]
        if not title or not d.get("uri_s"):
            continue
        authors = ", ".join((d.get("authFullName_s") or [])[:4])
        abstract = (d.get("abstract_s") or [""])[0]
        items.append(
            RawItem(
                url=d["uri_s"],
                title=title,
                published_at=_iso_from_text(d.get("submittedDate_tdate") or d.get("producedDate_tdate")),
                excerpt=html_to_text((f"Auteurs : {authors}. " if authors else "") + abstract, limit=2000),
                publisher="HAL",
                pdf_url=d.get("fileMain_s"),
            )
        )
    return items


def fetch_openalex(client: httpx.Client, source, params: dict) -> list[RawItem]:
    since = (datetime.now(timezone.utc) - timedelta(days=int(params.get("from_days", 60)))).date().isoformat()
    p = {
        "search": params["search"],
        "filter": f"from_publication_date:{since}",
        "sort": "publication_date:desc",
        "per-page": params.get("per_page", 25),
    }
    r = client.get(source["url"], params=p)
    if r.status_code >= 400:
        raise FetchError(f"HTTP {r.status_code}", r.status_code)
    items = []
    for w in r.json().get("results", []):
        title = w.get("title") or w.get("display_name")
        loc = (w.get("primary_location") or {})
        url = loc.get("landing_page_url") or w.get("doi") or w.get("id")
        if not title or not url:
            continue
        inv = w.get("abstract_inverted_index") or {}
        abstract = ""
        if inv:
            pos = sorted((i, word) for word, idxs in inv.items() for i in idxs)
            abstract = " ".join(wd for _, wd in pos)
        venue = ((loc.get("source") or {}) or {}).get("display_name")
        items.append(
            RawItem(
                url=url,
                title=html_to_text(title),
                published_at=_iso_from_text(w.get("publication_date")),
                excerpt=html_to_text(abstract, limit=2000),
                publisher=venue or "OpenAlex",
                pdf_url=(w.get("open_access") or {}).get("oa_url") if str((w.get("open_access") or {}).get("oa_url", "")).endswith(".pdf") else None,
            )
        )
    return items


FETCHERS = {"rss": fetch_rss, "html": fetch_html, "gdelt": fetch_gdelt, "hal": fetch_hal, "openalex": fetch_openalex}


# ---------------------------------------------------------------- traitement
def _doc_type(source, item: RawItem) -> str:
    t = item.title.lower()
    if source["category"] == "academique":
        return "academique"
    if item.pdf_url and ("rapport" in t or "report" in t):
        return "rapport"
    if "rapport" in t or "report" in t:
        return "rapport"
    if item.pdf_url:
        return "pdf"
    if source["category"] == "institution":
        return "communique" if ("communiqué" in t or "communique" in t) else "publication_officielle"
    if source["category"] == "specialise":
        return "etude"
    return "article"


def download_pdf(client: httpx.Client, url: str) -> str | None:
    try:
        with client.stream("GET", url) as r:
            if r.status_code >= 400 or "pdf" not in r.headers.get("content-type", "pdf"):
                return None
            size_limit = settings.max_pdf_mb * 1024 * 1024
            data = bytearray()
            for chunk in r.iter_bytes():
                data.extend(chunk)
                if len(data) > size_limit:
                    return None
        if not data.startswith(b"%PDF"):
            return None
        name = hashlib.sha1(url.encode()).hexdigest() + ".pdf"
        (settings.data_dir / "documents" / name).write_bytes(bytes(data))
        return name
    except httpx.HTTPError:
        return None


@dataclass
class RunStats:
    fetched: int = 0
    new: int = 0
    off_topic: int = 0
    too_old: int = 0
    duplicates: int = 0
    new_ids: list[int] = field(default_factory=list)


def _too_old(published_at: str | None) -> bool:
    """Publication parue avant la fenêtre de veille (VEILLE_MAX_AGE_HOURS).
    Sans date : écartée si VEILLE_REQUIRE_DATE (fraîcheur invérifiable), acceptée sinon."""
    if settings.max_age_hours <= 0:
        return False
    if not published_at:
        return settings.require_date
    try:
        d = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d < datetime.now(timezone.utc) - timedelta(hours=settings.max_age_hours)


def _url_hash(canon: str) -> str:
    return hashlib.sha1(canon.encode("utf-8")).hexdigest()


def ingest(source, items: list[RawItem], client: httpx.Client | None = None) -> RunStats:
    st = RunStats(fetched=len(items))
    week_ago = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    for it in items:
        canon = canonical_url(it.url)
        if db.q1("SELECT 1 FROM articles WHERE canonical_url=?", (canon,)) or db.q1("SELECT 1 FROM seen_urls WHERE h=?", (_url_hash(canon),)):
            st.duplicates += 1
            continue
        if _too_old(it.published_at):
            st.too_old += 1
            continue
        th = title_fingerprint(it.title)
        if db.q1("SELECT 1 FROM articles WHERE title_hash=? AND collected_at>=?", (th, week_ago)):
            st.duplicates += 1
            continue
        fulltext = it.extra.get("fulltext", "")
        body = " ".join(x for x in (it.excerpt, fulltext[:4000]) if x)
        c = classify(it.title, body, source["category"])
        if settings.presidential_only and not is_presidential(it.title, body):
            st.off_topic += 1
            continue
        if settings.require_risk and not c.risks:
            st.off_topic += 1
            continue
        if not source["keep_all"] and c.relevance < settings.min_relevance:
            st.off_topic += 1
            continue
        summary = first_sentences(it.excerpt or fulltext, n=3) if (it.excerpt or fulltext) else ""
        doc_type = _doc_type(source, it)
        local_file = None
        if it.pdf_url and source["allow_download"] and settings.download_pdf and client is not None:
            local_file = download_pdf(client, it.pdf_url)
        ai_status = "pending" if c.relevance >= settings.ai_min_relevance else "skipped"
        now = db.now_iso()
        db.ex("INSERT OR IGNORE INTO seen_urls(h, seen_at) VALUES (?, ?)", (_url_hash(canon), now))
        try:
            cur = db.ex(
                """INSERT INTO articles(source_id,url,canonical_url,title,title_hash,publisher,published_at,collected_at,
                   excerpt,summary,summary_method,lang,theme,themes,risks,keywords,actors,relevance,criticity,doc_type,
                   pdf_url,local_file,ai_status,ai_data)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    source["id"], it.url, canon, it.title[:500], th, it.publisher, it.published_at, now,
                    (it.excerpt or fulltext[:1500])[:3000], summary, "extrait" if summary else "aucun",
                    it.lang or source["lang"], c.theme, json.dumps(c.themes), json.dumps(c.risks),
                    json.dumps(c.keywords, ensure_ascii=False), json.dumps(c.actors, ensure_ascii=False),
                    c.relevance, c.criticity, doc_type, it.pdf_url, local_file, ai_status,
                    json.dumps({"fulltext": fulltext[:12000]}, ensure_ascii=False) if fulltext else None,
                ),
            )
        except Exception as e:  # contrainte d'unicité en cas de course entre deux collectes
            if "UNIQUE" in str(e):
                st.duplicates += 1
                continue
            raise
        aid = cur.lastrowid
        st.new += 1
        st.new_ids.append(aid)
        try:
            clustering.assign_cluster(aid)
        except Exception:  # le rapprochement ne doit jamais bloquer la collecte
            log.exception("Erreur de rapprochement pour l'article %s", aid)
        alerts.on_new_article(aid)
    return st


def collect_source(source_id: int) -> RunStats | None:
    source = db.q1("SELECT * FROM sources WHERE id=?", (source_id,))
    if not source:
        return None
    params = db.jloads(source["params"], {})
    started = time.time()
    started_iso = db.now_iso()
    status, http_status, err = "ok", None, None
    st = RunStats()
    fetcher = FETCHERS.get(source["type"])
    try:
        if not fetcher:
            raise FetchError(f"Type de source inconnu : {source['type']}")
        with http_client() as client:
            items = fetcher(client, source, params)
            with _ingest_lock:
                st = ingest(source, items, client)
    except FetchError as e:
        status, err, http_status = "error", str(e), e.status
    except httpx.HTTPError as e:
        status, err = "error", f"{type(e).__name__}: {e}"
    except Exception as e:  # noqa: BLE001
        log.exception("Erreur inattendue sur la source %s", source["key"])
        status, err = "error", f"{type(e).__name__}: {e}"
    dur = int((time.time() - started) * 1000)
    now = db.now_iso()
    db.ex(
        """INSERT INTO collection_runs(source_id, started_at, duration_ms, status, http_status, fetched, new_items, off_topic, duplicates, error)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (source_id, started_iso, dur, status, http_status, st.fetched, st.new, st.off_topic, st.duplicates, err),
    )
    if status == "ok":
        db.ex(
            "UPDATE sources SET last_check_at=?, last_success_at=?, last_error=NULL, consecutive_failures=0, items_total=items_total+? WHERE id=?",
            (now, now, st.new, source_id),
        )
    else:
        db.ex(
            "UPDATE sources SET last_check_at=?, last_error=?, consecutive_failures=consecutive_failures+1 WHERE id=?",
            (now, (err or "")[:500], source_id),
        )
        fails = source["consecutive_failures"] + 1
        if fails >= 3:
            alerts.collection_interrupted(source, err or "erreur", fails)
    log.info("source=%s status=%s fetched=%s new=%s off_topic=%s too_old=%s dup=%s %sms %s",
             source["key"], status, st.fetched, st.new, st.off_topic, st.too_old, st.duplicates, dur, err or "")
    return st


def due_sources() -> list[int]:
    """Sources dont la prochaine vérification est due (avec recul exponentiel en cas d'échec)."""
    rows = db.q("SELECT id, interval_seconds, last_check_at, consecutive_failures FROM sources WHERE enabled=1")
    now = datetime.now(timezone.utc)
    due = []
    for r in rows:
        if not r["last_check_at"]:
            due.append(r["id"])
            continue
        interval = r["interval_seconds"] * (2 ** min(r["consecutive_failures"], 5))
        interval = min(interval, max(3600, r["interval_seconds"]))
        last = datetime.fromisoformat(r["last_check_at"])
        if (now - last).total_seconds() >= interval:
            due.append(r["id"])
    return due
