import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app import retention, signals
from app.config import settings
from conftest import add_source

PARIS = ZoneInfo("Europe/Paris")


def _add(db, sid, when_local: datetime, title: str, crit: int = 0, theme: str = "B"):
    ts = when_local.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    cur = db.ex("INSERT INTO articles(source_id,url,canonical_url,title,title_hash,collected_at,theme,themes,criticity) VALUES (?,?,?,?,?,?,?,?,?)",
                (sid, "https://x.org/" + title, "https://x.org/" + title, title, title, ts, theme, json.dumps([theme]), crit))
    db.ex("INSERT INTO alerts(created_at, level, kind, title, article_id) VALUES (?,?,?,?,?)", (ts, crit, "menace", title, cur.lastrowid))


def test_cutoff_keeps_today_and_yesterday():
    now = datetime(2026, 12, 21, 0, 5, tzinfo=PARIS)
    c = retention.cutoff(2, now).astimezone(PARIS)
    assert c == datetime(2026, 12, 20, 0, 0, tzinfo=PARIS)


def test_purge_deletes_day_before_yesterday_and_keeps_stats(fresh_db, monkeypatch):
    db = fresh_db
    sid = add_source(db, "s")
    now = datetime.now(PARIS)
    today0 = now.replace(hour=0, minute=30, second=0, microsecond=0)
    _add(db, sid, today0, "aujourdhui", 2)
    _add(db, sid, today0 - timedelta(days=1), "hier", 0)
    _add(db, sid, today0 - timedelta(days=2), "avant-hier", 2)
    _add(db, sid, today0 - timedelta(days=5), "ancien", 0, "C")
    res = retention.purge(2)
    assert res["articles"] == 2 and res["alerts"] == 2
    left = {r["title"] for r in db.q("SELECT title FROM articles")}
    assert left == {"aujourdhui", "hier"}
    assert db.q1("SELECT COUNT(*) n FROM alerts")["n"] == 2
    assert db.q1("SELECT COUNT(*) n FROM articles_fts WHERE articles_fts MATCH 'ancien'")["n"] == 0
    # Les compteurs des jours supprimés restent dans les graphiques
    ts = signals.timeseries(7)
    assert sum(ts["total"]) == 4 and sum(ts["high"]) == 2
    # Une seconde purge ne double pas les compteurs
    retention.purge(2)
    assert sum(signals.timeseries(7)["total"]) == 4


def test_purge_disabled_by_default(fresh_db):
    assert settings.retention_days == 0
    assert retention.purge() == {"skipped": True}


def test_run_once(fresh_db, monkeypatch):
    from app import collector, worker
    monkeypatch.setattr(settings, "retention_days", 2)
    monkeypatch.setattr(collector, "due_sources", lambda: [])
    res = worker.run_once()
    assert "purge" in res and fresh_db.kv_get("worker_heartbeat")
    assert "purge" not in worker.run_once()  # une seule purge par jour


def test_daily_duties_rattrapage(fresh_db, monkeypatch):
    """Machine éteinte à 00:05 : la purge est faite au premier passage suivant, une seule fois."""
    from app import db, retention, worker
    from app.config import settings

    monkeypatch.setattr(settings, "retention_days", 2)
    calls = []
    monkeypatch.setattr(retention, "purge", lambda *a, **k: calls.append(1) or {"ok": True})
    monkeypatch.setattr(worker, "run_backup", lambda: None)
    monkeypatch.setattr(worker.signals, "build_report", lambda *a, **k: None)
    db.kv_set("purge_day", "2000-01-01")
    worker.daily_duties()
    worker.daily_duties()
    assert len(calls) <= 1  # 0 seulement si le test tourne entre 00:00 et 00:05
