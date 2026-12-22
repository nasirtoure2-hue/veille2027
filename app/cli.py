"""Commandes d'administration.

  python -m app.cli init                      crée la base
  python -m app.cli import-sources [fichier]  importe / met à jour les sources depuis config/sources.yaml
  python -m app.cli create-user NOM --role admin --email x@y
  python -m app.cli reset-password NOM
  python -m app.cli collect [--source CLE]    collecte immédiate (toutes les sources ou une seule)
  python -m app.cli analyze                   traite la file d'analyse IA
  python -m app.cli detect                    détection des signaux faibles
  python -m app.cli report daily|weekly       génère une synthèse
  python -m app.cli backup                    sauvegarde immédiate
  python -m app.cli check-sources             teste chaque source et affiche un rapport
  python -m app.cli purge [--days N]          supprime les publications hors période de rétention
  python -m app.cli run-once                  un passage complet (collecte, analyse, alertes…) pour tâche planifiée
"""
from __future__ import annotations

import argparse
import getpass
import json
import sys

import yaml

from . import analysis, auth, collector, db, retention, signals
from .backup import run_backup
from .config import settings


def import_sources(path: str | None = None, update: bool = True) -> tuple[int, int]:
    p = path or str(settings.config_dir / "sources.yaml")
    data = yaml.safe_load(open(p, encoding="utf-8"))
    added = updated = 0
    for s in data["sources"]:
        row = (
            s["name"], s.get("category", "media"), s.get("type", "rss"), s["url"], json.dumps(s.get("params", {}), ensure_ascii=False),
            int(s.get("interval", 600)), 1 if s.get("enabled", True) else 0, 1 if s.get("critical") else 0, 1 if s.get("keep_all") else 0,
            1 if s.get("allow_download") else 0, s.get("reliability", "B"), s.get("lang", "fr"), s.get("notes", ""),
        )
        existing = db.q1("SELECT id, url FROM sources WHERE key=?", (s["key"],))
        if existing:
            if update:
                if existing["url"] != s["url"]:  # nouvelle adresse : on repart de zéro (pas d'attente due aux échecs passés)
                    db.ex("UPDATE sources SET consecutive_failures=0, last_error=NULL, last_check_at=NULL, etag=NULL, last_modified=NULL WHERE key=?", (s["key"],))
                db.ex("""UPDATE sources SET name=?, category=?, type=?, url=?, params=?, interval_seconds=?, enabled=?, critical=?, keep_all=?,
                         allow_download=?, reliability=?, lang=?, notes=? WHERE key=?""", row + (s["key"],))
                updated += 1
        else:
            db.ex("""INSERT INTO sources(name, category, type, url, params, interval_seconds, enabled, critical, keep_all, allow_download,
                     reliability, lang, notes, key, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", row + (s["key"], db.now_iso()))
            added += 1
    return added, updated


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="veille")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    p = sub.add_parser("import-sources"); p.add_argument("file", nargs="?"); p.add_argument("--no-update", action="store_true")
    p = sub.add_parser("create-user"); p.add_argument("username"); p.add_argument("--role", default="reader", choices=list(auth.ROLES)); p.add_argument("--email"); p.add_argument("--password")
    p = sub.add_parser("reset-password"); p.add_argument("username"); p.add_argument("--password")
    p = sub.add_parser("collect"); p.add_argument("--source")
    sub.add_parser("analyze")
    sub.add_parser("detect")
    p = sub.add_parser("report"); p.add_argument("period", choices=["daily", "weekly"])
    sub.add_parser("backup")
    sub.add_parser("check-sources")
    p = sub.add_parser("purge"); p.add_argument("--days", type=int)
    sub.add_parser("run-once")
    sub.add_parser("refilter")
    a = ap.parse_args(argv)
    db.init_db()

    if a.cmd == "init":
        print(f"Base initialisée : {settings.db_path}")
    elif a.cmd == "import-sources":
        added, updated = import_sources(a.file, update=not a.no_update)
        print(f"Sources ajoutées : {added}, mises à jour : {updated}")
    elif a.cmd in ("create-user", "reset-password"):
        pw = a.password or getpass.getpass("Mot de passe : ")
        prob = auth.password_problem(pw)
        if prob:
            print(prob, file=sys.stderr)
            return 1
        if a.cmd == "create-user":
            auth.create_user(a.username, pw, a.role, a.email)
            print(f"Utilisateur {a.username} créé ({auth.ROLES[a.role]}).")
        else:
            n = db.ex("UPDATE users SET password_hash=? WHERE username=?", (auth.hash_password(pw), a.username)).rowcount
            db.ex("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE username=?)", (a.username,))
            print("Mot de passe réinitialisé." if n else "Utilisateur introuvable.")
    elif a.cmd in ("collect", "check-sources"):
        rows = db.q("SELECT id, key, name FROM sources WHERE enabled=1" + (" AND key=?" if getattr(a, "source", None) else ""),
                    (a.source,) if getattr(a, "source", None) else ())
        ok = ko = 0
        for r in rows:
            st = collector.collect_source(r["id"])
            s = db.q1("SELECT last_error FROM sources WHERE id=?", (r["id"],))
            if s["last_error"]:
                ko += 1
                print(f"ÉCHEC  {r['key']:28} {s['last_error']}")
            else:
                ok += 1
                print(f"OK     {r['key']:28} récupérés={st.fetched} nouveaux={st.new} hors-sujet={st.off_topic} doublons={st.duplicates}")
        print(f"\n{ok} source(s) OK, {ko} en échec.")
    elif a.cmd == "analyze":
        print(f"{analysis.process_queue()} publication(s) analysée(s).")
    elif a.cmd == "detect":
        print(signals.run_detection())
    elif a.cmd == "report":
        print(f"Synthèse créée : #{signals.build_report(a.period)}")
    elif a.cmd == "refilter":
        from . import retention as _r
        print(_r.refilter())
    elif a.cmd == "purge":
        if not (a.days or settings.retention_days):
            print("Rétention désactivée (VEILLE_RETENTION_DAYS=0) : rien à supprimer. Utilisez --days N pour forcer.")
        else:
            print(retention.purge(a.days))
    elif a.cmd == "run-once":
        from .worker import run_once
        from .logsetup import setup
        setup("worker")
        print(run_once())
    elif a.cmd == "backup":
        print(run_backup())
    return 0


if __name__ == "__main__":
    sys.exit(main())
