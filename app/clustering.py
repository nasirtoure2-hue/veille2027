"""Rapprochement de publications (même sujet, sources différentes)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import db
from .text import jaccard, tokens

WINDOW_HOURS = 72
THRESHOLD = 0.34


def _sig(title: str, excerpt: str) -> set[str]:
    return set(tokens(title)) | set(tokens(excerpt)[:25])


def assign_cluster(article_id: int) -> int | None:
    a = db.q1("SELECT id, source_id, title, excerpt, theme, criticity, collected_at FROM articles WHERE id=?", (article_id,))
    if not a:
        return None
    sig = _sig(a["title"], a["excerpt"])
    title_sig = set(tokens(a["title"]))
    if len(title_sig) < 3:
        return None
    since = (datetime.now(timezone.utc) - timedelta(hours=WINDOW_HOURS)).isoformat()
    cands = db.q(
        "SELECT id, title, excerpt, cluster_id FROM articles WHERE collected_at >= ? AND id != ? ORDER BY id DESC LIMIT 1500",
        (since, article_id),
    )
    best, best_score = None, 0.0
    for c in cands:
        t2 = set(tokens(c["title"]))
        s = max(jaccard(title_sig, t2), jaccard(sig, _sig(c["title"], c["excerpt"])) * 0.9)
        if s > best_score:
            best, best_score = c, s
    if not best or best_score < THRESHOLD:
        return None
    now = db.now_iso()
    with db.tx() as conn:
        cid = best["cluster_id"]
        if cid is None:
            cur = conn.execute(
                "INSERT INTO clusters(label, theme, first_seen, last_seen, article_count, source_count, max_criticity) VALUES (?,?,?,?,0,0,0)",
                (best["title"], a["theme"], now, now),
            )
            cid = cur.lastrowid
            conn.execute("UPDATE articles SET cluster_id=? WHERE id=?", (cid, best["id"]))
        conn.execute("UPDATE articles SET cluster_id=? WHERE id=?", (cid, article_id))
        refresh_cluster(cid, conn)
    return cid


def refresh_cluster(cid: int, conn=None) -> None:
    conn = conn or db.get_conn()
    st = conn.execute(
        "SELECT COUNT(*) n, COUNT(DISTINCT COALESCE(publisher, source_id)) s, MAX(criticity) c, MIN(collected_at) f, MAX(collected_at) l FROM articles WHERE cluster_id=?",
        (cid,),
    ).fetchone()
    conn.execute(
        "UPDATE clusters SET article_count=?, source_count=?, max_criticity=?, first_seen=?, last_seen=? WHERE id=?",
        (st["n"], st["s"], st["c"] or 0, st["f"], st["l"], cid),
    )
