from pathlib import Path

import httpx

from app import alerts, collector, signals
from app.taxonomy import classify
from app.text import canonical_url, title_fingerprint
from conftest import add_source

FIX = Path(__file__).parent / "fixtures"


def mock_client(mapping):
    def handler(req: httpx.Request):
        body = mapping.get(str(req.url).split("?")[0])
        if body is None:
            return httpx.Response(404)
        return httpx.Response(200, content=body, headers={"content-type": "application/rss+xml", "etag": '"v1"'})
    return lambda: httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)


def test_canonical_and_fingerprint():
    assert canonical_url("https://www.Exemple.fr/a/b/?utm_source=x&id=3#frag") == "https://exemple.fr/a/b?id=3"
    assert title_fingerprint("La VIGINUM, alerte !") == title_fingerprint("alerte : la viginum")


def test_classify_relevant_and_offtopic():
    c = classify("Ingérence russe : des deepfakes visent la présidentielle 2027", "Des faux comptes amplifient des vidéos truquées.")
    assert c.relevance >= 60 and c.theme == "A" and "D1" in c.risks and "A2" in c.risks and c.criticity == 3
    c2 = classify("Recette de la bûche de Noël", "Une recette gourmande.")
    assert c2.relevance < 20 and c2.theme is None


def test_collect_dedup_offtopic_and_cluster(fresh_db, monkeypatch):
    db = fresh_db
    s1 = add_source(db, "media", url="https://media.example.org/feed.xml")
    s2 = add_source(db, "agg", category="agregateur", url="https://agg.example.org/rss")
    monkeypatch.setattr(collector, "http_client", mock_client({
        "https://media.example.org/feed.xml": (FIX / "feed_media.xml").read_bytes(),
        "https://agg.example.org/rss": (FIX / "feed_agg.xml").read_bytes(),
    }))
    st = collector.collect_source(s1)
    assert st.fetched == 4 and st.new == 3 and st.off_topic == 1  # la recette est écartée
    st2 = collector.collect_source(s2)
    # Le 1er élément de l'agrégateur est le même titre que l'article du média -> doublon
    assert st2.duplicates == 1 and st2.new == 1
    agg_item = db.q1("SELECT * FROM articles WHERE source_id=?", (s2,))
    assert agg_item["publisher"] == "Troisième Quotidien" and not agg_item["title"].endswith("Quotidien")
    # Rapprochement entre l'article du média et celui de l'agrégateur
    assert agg_item["cluster_id"] is not None
    # Le document PDF est typé comme rapport
    assert db.q1("SELECT doc_type FROM articles WHERE url LIKE '%.pdf'")["doc_type"] == "rapport"
    # Une nouvelle collecte ne crée rien
    assert collector.collect_source(s1).new == 0
    # Historique et santé de la source
    src = db.q1("SELECT * FROM sources WHERE id=?", (s1,))
    assert src["consecutive_failures"] == 0 and src["items_total"] == 3 and src["etag"] == '"v1"'
    # Les menaces de criticité élevée génèrent des alertes
    assert db.q1("SELECT COUNT(*) n FROM alerts WHERE kind='menace'")["n"] >= 1
    # Recherche plein texte
    assert db.q1("SELECT COUNT(*) n FROM articles_fts WHERE articles_fts MATCH 'desinformation'")["n"] >= 1


def test_failures_raise_interruption_alert(fresh_db, monkeypatch):
    db = fresh_db
    sid = add_source(db, "ko", url="https://down.example.org/feed")
    monkeypatch.setattr(collector, "http_client", mock_client({}))
    for _ in range(3):
        collector.collect_source(sid)
    s = db.q1("SELECT * FROM sources WHERE id=?", (sid,))
    assert s["consecutive_failures"] == 3 and "404" in s["last_error"]
    assert db.q1("SELECT COUNT(*) n FROM alerts WHERE kind='collecte'")["n"] == 1
    assert db.q1("SELECT COUNT(*) n FROM collection_runs WHERE status='error'")["n"] == 3


def test_watch_rule_syntax():
    m = alerts._rule_matches
    assert m('deepfake candidat | "video truquee"', "une video truquee circule")
    assert m("deepfake candidat", "un deepfake d'un candidat")
    assert not m("deepfake -satire", "deepfake satire")
    assert not m("deepfake candidat", "deepfake uniquement")


def test_watch_rule_alert(fresh_db, monkeypatch):
    db = fresh_db
    db.ex("INSERT INTO watch_rules(name, query, level, created_at) VALUES ('NoName','noname057',3,?)", (db.now_iso(),))
    sid = add_source(db, "media")
    monkeypatch.setattr(collector, "http_client", mock_client({"https://media.example.org/feed.xml": (FIX / "feed_media.xml").read_bytes()}))
    collector.collect_source(sid)
    al = db.q1("SELECT * FROM alerts WHERE kind='regle'")
    assert al and al["level"] == 3


def test_signals_and_report_without_ai(fresh_db, monkeypatch):
    db = fresh_db
    sid = add_source(db, "media")
    monkeypatch.setattr(collector, "http_client", mock_client({"https://media.example.org/feed.xml": (FIX / "feed_media.xml").read_bytes()}))
    collector.collect_source(sid)
    ts = signals.timeseries(7)
    assert sum(ts["total"]) == 3 and len(ts["labels"]) == 7
    assert signals.volume_anomalies() == []  # pas assez d'historique : aucune détection prétendue
    rid = signals.build_report("daily")
    r = db.q1("SELECT * FROM reports WHERE id=?", (rid,))
    assert r["method"] == "statistique" and "[#" in r["content_md"]


def test_html_source_respects_robots(fresh_db, monkeypatch):
    db = fresh_db
    sid = add_source(db, "page", type_="html", url="https://inst.example.org/actualites")
    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /actualites")
        return httpx.Response(200, text="<a href='/actualites/x'>Une actualité importante sur les élections</a>")
    monkeypatch.setattr(collector, "http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    collector._robots_cache.clear()
    collector.collect_source(sid)
    assert "robots.txt" in db.q1("SELECT last_error FROM sources WHERE id=?", (sid,))["last_error"]
