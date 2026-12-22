"""Base de données SQLite (mode WAL) avec index plein texte FTS5.

SQLite suffit largement pour un volume de veille (plusieurs centaines de milliers
de publications) sur un seul serveur. Voir docs/ARCHITECTURE.md pour la migration
éventuelle vers PostgreSQL.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY,
    key TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'media',
    type TEXT NOT NULL DEFAULT 'rss',
    url TEXT NOT NULL,
    params TEXT NOT NULL DEFAULT '{}',
    interval_seconds INTEGER NOT NULL DEFAULT 600,
    enabled INTEGER NOT NULL DEFAULT 1,
    critical INTEGER NOT NULL DEFAULT 0,
    keep_all INTEGER NOT NULL DEFAULT 0,
    allow_download INTEGER NOT NULL DEFAULT 0,
    reliability TEXT NOT NULL DEFAULT 'B',
    lang TEXT NOT NULL DEFAULT 'fr',
    notes TEXT NOT NULL DEFAULT '',
    etag TEXT, last_modified TEXT,
    last_check_at TEXT, last_success_at TEXT, last_error TEXT,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    items_total INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clusters (
    id INTEGER PRIMARY KEY,
    label TEXT NOT NULL,
    theme TEXT,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    article_count INTEGER NOT NULL DEFAULT 1,
    source_count INTEGER NOT NULL DEFAULT 1,
    max_criticity INTEGER NOT NULL DEFAULT 0,
    analysis TEXT,
    analyzed_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    canonical_url TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    title_hash TEXT NOT NULL,
    publisher TEXT,
    published_at TEXT,
    collected_at TEXT NOT NULL,
    excerpt TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    summary_method TEXT NOT NULL DEFAULT 'extrait',
    lang TEXT,
    theme TEXT,
    themes TEXT NOT NULL DEFAULT '[]',
    risks TEXT NOT NULL DEFAULT '[]',
    keywords TEXT NOT NULL DEFAULT '[]',
    actors TEXT NOT NULL DEFAULT '[]',
    relevance INTEGER NOT NULL DEFAULT 0,
    criticity INTEGER NOT NULL DEFAULT 0,
    weak_signal INTEGER NOT NULL DEFAULT 0,
    weak_signal_reason TEXT,
    doc_type TEXT NOT NULL DEFAULT 'article',
    pdf_url TEXT,
    local_file TEXT,
    cluster_id INTEGER REFERENCES clusters(id),
    ai_status TEXT NOT NULL DEFAULT 'none',
    ai_data TEXT,
    ai_error TEXT
);
CREATE INDEX IF NOT EXISTS ix_articles_collected ON articles(collected_at DESC);
CREATE INDEX IF NOT EXISTS ix_articles_published ON articles(published_at DESC);
CREATE INDEX IF NOT EXISTS ix_articles_theme ON articles(theme);
CREATE INDEX IF NOT EXISTS ix_articles_source ON articles(source_id);
CREATE INDEX IF NOT EXISTS ix_articles_titlehash ON articles(title_hash);
CREATE INDEX IF NOT EXISTS ix_articles_ai ON articles(ai_status);
CREATE INDEX IF NOT EXISTS ix_articles_cluster ON articles(cluster_id);

CREATE VIRTUAL TABLE IF NOT EXISTS articles_fts USING fts5(
    title, summary, excerpt, keywords, actors,
    content='articles', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS articles_ai AFTER INSERT ON articles BEGIN
  INSERT INTO articles_fts(rowid, title, summary, excerpt, keywords, actors)
  VALUES (new.id, new.title, new.summary, new.excerpt, new.keywords, new.actors);
END;
CREATE TRIGGER IF NOT EXISTS articles_ad AFTER DELETE ON articles BEGIN
  INSERT INTO articles_fts(articles_fts, rowid, title, summary, excerpt, keywords, actors)
  VALUES ('delete', old.id, old.title, old.summary, old.excerpt, old.keywords, old.actors);
END;
CREATE TRIGGER IF NOT EXISTS articles_au AFTER UPDATE OF title, summary, excerpt, keywords, actors ON articles BEGIN
  INSERT INTO articles_fts(articles_fts, rowid, title, summary, excerpt, keywords, actors)
  VALUES ('delete', old.id, old.title, old.summary, old.excerpt, old.keywords, old.actors);
  INSERT INTO articles_fts(rowid, title, summary, excerpt, keywords, actors)
  VALUES (new.id, new.title, new.summary, new.excerpt, new.keywords, new.actors);
END;

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    level INTEGER NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    article_id INTEGER REFERENCES articles(id) ON DELETE SET NULL,
    cluster_id INTEGER REFERENCES clusters(id) ON DELETE SET NULL,
    theme TEXT,
    dedup_key TEXT UNIQUE,
    acknowledged_by TEXT, acknowledged_at TEXT,
    email_status TEXT NOT NULL DEFAULT 'pending'
);
CREATE INDEX IF NOT EXISTS ix_alerts_created ON alerts(created_at DESC);

CREATE TABLE IF NOT EXISTS watch_rules (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    query TEXT NOT NULL,
    level INTEGER NOT NULL DEFAULT 2,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_by TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    email TEXT,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'reader',
    alert_email_level INTEGER NOT NULL DEFAULT 3,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    last_login TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    csrf TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS collection_runs (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    started_at TEXT NOT NULL,
    duration_ms INTEGER,
    status TEXT NOT NULL,
    http_status INTEGER,
    fetched INTEGER NOT NULL DEFAULT 0,
    new_items INTEGER NOT NULL DEFAULT 0,
    off_topic INTEGER NOT NULL DEFAULT 0,
    duplicates INTEGER NOT NULL DEFAULT 0,
    error TEXT
);
CREATE INDEX IF NOT EXISTS ix_runs_started ON collection_runs(started_at DESC);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY,
    period TEXT NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    created_at TEXT NOT NULL,
    method TEXT NOT NULL,
    content_md TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY,
    ts TEXT NOT NULL,
    username TEXT,
    action TEXT NOT NULL,
    details TEXT
);

CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);

-- Adresses déjà intégrées (conservées 30 jours) : une publication supprimée par la rétention n'est pas recollectée
CREATE TABLE IF NOT EXISTS seen_urls (h TEXT PRIMARY KEY, seen_at TEXT NOT NULL);

-- Compteurs quotidiens conservés après la suppression des publications (graphiques, détection des pics)
CREATE TABLE IF NOT EXISTS daily_stats (
    day TEXT NOT NULL,
    theme TEXT NOT NULL,
    n INTEGER NOT NULL DEFAULT 0,
    high INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, theme)
);
"""

_local = threading.local()


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect() -> sqlite3.Connection:
    settings.ensure_dirs()
    conn = sqlite3.connect(settings.db_path, timeout=30, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def get_conn() -> sqlite3.Connection:
    """Connexion par thread (réutilisée)."""
    conn = getattr(_local, "conn", None)
    if conn is None or getattr(_local, "path", None) != settings.db_path:
        conn = connect()
        _local.conn = conn
        _local.path = settings.db_path
    return conn


@contextmanager
def tx() -> Iterator[sqlite3.Connection]:
    conn = get_conn()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def init_db() -> None:
    conn = get_conn()
    conn.executescript(SCHEMA)


def q(sql: str, params: Any = ()) -> list[sqlite3.Row]:
    return get_conn().execute(sql, params).fetchall()


def q1(sql: str, params: Any = ()) -> sqlite3.Row | None:
    return get_conn().execute(sql, params).fetchone()


def ex(sql: str, params: Any = ()) -> sqlite3.Cursor:
    return get_conn().execute(sql, params)


def kv_get(key: str, default: str | None = None) -> str | None:
    r = q1("SELECT value FROM kv WHERE key=?", (key,))
    return r["value"] if r else default


def kv_set(key: str, value: str) -> None:
    ex("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def audit(username: str | None, action: str, details: Any = None) -> None:
    ex(
        "INSERT INTO audit_log(ts, username, action, details) VALUES (?,?,?,?)",
        (now_iso(), username, action, json.dumps(details, ensure_ascii=False) if details is not None else None),
    )


def jloads(s: str | None, default: Any = None) -> Any:
    if not s:
        return default if default is not None else []
    try:
        return json.loads(s)
    except (ValueError, TypeError):
        return default if default is not None else []
