"""Rétention : suppression quotidienne des publications anciennes.

Avec VEILLE_RETENTION_DAYS=2, la plateforme conserve les publications collectées
aujourd'hui et hier (heure de Paris) ; chaque nuit, tout ce qui a été collecté
avant hier minuit est supprimé (publications, PDF archivés, alertes, sujets,
journal de collecte). Avant suppression, des compteurs par jour et par thème
sont enregistrés pour que les graphiques gardent leur historique.
Les synthèses quotidiennes/hebdomadaires et le journal d'audit sont conservés.
"""
from __future__ import annotations

import logging
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from . import db
from .config import settings

log = logging.getLogger("veille.retention")


def cutoff(days: int | None = None, now: datetime | None = None) -> datetime:
    """Début (UTC) de la période conservée : minuit local il y a (days-1) jours."""
    days = settings.retention_days if days is None else days
    tz = ZoneInfo(settings.timezone)
    local_now = (now or datetime.now(timezone.utc)).astimezone(tz)
    start_local = datetime.combine(local_now.date() - timedelta(days=days - 1), time(0), tzinfo=tz)
    return start_local.astimezone(timezone.utc)


def snapshot_daily_stats(before_iso: str) -> None:
    """Enregistre les compteurs par jour (heure locale) et par thème des publications qui vont être supprimées."""
    tz = ZoneInfo(settings.timezone)
    agg: dict[tuple[str, str], list[int]] = {}
    for r in db.q("SELECT collected_at, COALESCE(theme, '-') theme, criticity FROM articles WHERE collected_at < ?", (before_iso,)):
        day = datetime.fromisoformat(r["collected_at"]).astimezone(tz).date().isoformat()
        v = agg.setdefault((day, r["theme"]), [0, 0])
        v[0] += 1
        v[1] += 1 if r["criticity"] >= 2 else 0
    for (day, theme), (n, high) in agg.items():
        db.ex("INSERT INTO daily_stats(day, theme, n, high) VALUES (?,?,?,?) "
              "ON CONFLICT(day, theme) DO UPDATE SET n=n+excluded.n, high=high+excluded.high", (day, theme, n, high))


def purge(days: int | None = None, now: datetime | None = None) -> dict:
    days = settings.retention_days if days is None else days
    if days <= 0:
        return {"skipped": True}
    limit = cutoff(days, now).isoformat()
    files = [r["local_file"] for r in db.q("SELECT local_file FROM articles WHERE collected_at < ? AND local_file IS NOT NULL", (limit,))]
    with db.tx() as conn:
        snapshot_daily_stats(limit)
        n_alerts = conn.execute("DELETE FROM alerts WHERE created_at < ? OR article_id IN (SELECT id FROM articles WHERE collected_at < ?)", (limit, limit)).rowcount
        n_art = conn.execute("DELETE FROM articles WHERE collected_at < ?", (limit,)).rowcount
        conn.execute("DELETE FROM alerts WHERE cluster_id IS NOT NULL AND cluster_id NOT IN (SELECT DISTINCT cluster_id FROM articles WHERE cluster_id IS NOT NULL)")
        n_cl = conn.execute("DELETE FROM clusters WHERE id NOT IN (SELECT DISTINCT cluster_id FROM articles WHERE cluster_id IS NOT NULL)").rowcount
        conn.execute("DELETE FROM collection_runs WHERE started_at < ?", (limit,))
        conn.execute("DELETE FROM kv WHERE key LIKE 'ai_calls:%' AND key < ?", ("ai_calls:" + limit[:10],))
        seen_limit = ((now or datetime.now(timezone.utc)).astimezone(timezone.utc) - timedelta(days=30)).isoformat()
        conn.execute("DELETE FROM seen_urls WHERE seen_at < ?", (seen_limit,))
    for f in files:
        try:
            (settings.data_dir / "documents" / f).unlink(missing_ok=True)
        except OSError:
            pass
    db.ex("INSERT INTO articles_fts(articles_fts) VALUES ('optimize')")
    db.ex("VACUUM")  # rend l'espace disque libéré
    res = {"cutoff": limit, "articles": n_art, "alerts": n_alerts, "clusters": n_cl, "pdf": len(files)}
    db.audit("systeme", "purge_quotidienne", res)
    db.kv_set("last_purge", db.now_iso())
    log.info("Purge : %s", res)
    return res


def refilter() -> dict:
    """Supprime les publications déjà collectées qui ne se rattachent pas à l'élection présidentielle
    (après activation du filtre VEILLE_PRESIDENTIAL_ONLY), avec leurs alertes et les sujets devenus vides."""
    import json

    from .taxonomy import classify, is_presidential

    if not settings.presidential_only:
        return {"skipped": True}
    def stale(r) -> bool:  # déjà ancienne au moment de sa collecte (fenêtre VEILLE_MAX_AGE_HOURS)
        if settings.max_age_hours <= 0:
            return False
        if not r["published_at"]:
            return settings.require_date
        try:
            pub = datetime.fromisoformat(r["published_at"].replace("Z", "+00:00"))
            col = datetime.fromisoformat(r["collected_at"])
        except ValueError:
            return False
        pub = pub if pub.tzinfo else pub.replace(tzinfo=timezone.utc)
        return pub < col - timedelta(hours=settings.max_age_hours)

    rows = db.q("SELECT a.id, a.title, a.excerpt, a.published_at, a.collected_at, s.category FROM articles a "
                "LEFT JOIN sources s ON s.id=a.source_id")
    ids, updates = [], []
    for r in rows:
        if stale(r) or not is_presidential(r["title"], r["excerpt"] or ""):
            ids.append(r["id"]); continue
        # Reclassement avec la taxonomie en vigueur ; sans risque identifié, la publication sort de la veille.
        c = classify(r["title"], r["excerpt"] or "", r["category"] or "media")
        if settings.require_risk and not c.risks:
            ids.append(r["id"]); continue
        updates.append((c.theme, json.dumps(c.themes), json.dumps(c.risks), json.dumps(c.keywords, ensure_ascii=False),
                        c.relevance, c.criticity, r["id"]))
    if updates:
        with db.tx() as conn:
            conn.executemany("UPDATE articles SET theme=?, themes=?, risks=?, keywords=?, relevance=?, criticity=? "
                             "WHERE id=? AND (ai_status IS NULL OR ai_status!='done')", updates)
    if not ids:
        return {"articles": 0, "reclassees": len(updates)}
    with db.tx() as conn:
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            marks = ",".join("?" * len(chunk))
            conn.execute(f"DELETE FROM alerts WHERE article_id IN ({marks})", chunk)
            conn.execute(f"DELETE FROM articles WHERE id IN ({marks})", chunk)
        conn.execute("DELETE FROM alerts WHERE cluster_id IS NOT NULL AND cluster_id NOT IN (SELECT DISTINCT cluster_id FROM articles WHERE cluster_id IS NOT NULL)")
        conn.execute("DELETE FROM clusters WHERE id NOT IN (SELECT DISTINCT cluster_id FROM articles WHERE cluster_id IS NOT NULL)")
    log.info("Refiltrage présidentielle : %s publication(s) supprimée(s)", len(ids))
    return {"articles": len(ids), "reclassees": len(updates)}
