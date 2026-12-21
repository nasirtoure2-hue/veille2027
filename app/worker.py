"""Processus de collecte et d'analyse en continu (24 h/24, 7 j/7).

Tâches planifiées :
- toutes les {tick} s : vérification des sources dont l'échéance est atteinte ;
- toutes les 30 s : file d'analyse IA ;
- toutes les 60 s : envoi des alertes par e-mail ;
- toutes les 10 min : détection des signaux faibles et des pics ; analyse des rapprochements ;
- chaque jour 06:30 : synthèse quotidienne ; lundi 06:45 : synthèse hebdomadaire ;
- chaque jour 03:15 : sauvegarde de la base ;
- chaque jour 00:05 : suppression des publications hors période de rétention (si VEILLE_RETENTION_DAYS > 0).
"""
from __future__ import annotations

import logging
import signal
import sys
from concurrent.futures import ThreadPoolExecutor

from apscheduler.schedulers.blocking import BlockingScheduler

from . import alerts, analysis, collector, db, retention, signals
from .backup import run_backup
from .config import settings
from .logsetup import setup

log = logging.getLogger("veille.worker")
_pool = ThreadPoolExecutor(max_workers=settings.max_workers, thread_name_prefix="collect")
_running: set[int] = set()


def heartbeat() -> None:
    db.kv_set("worker_heartbeat", db.now_iso())


def collect_tick() -> None:
    heartbeat()
    for sid in collector.due_sources():
        if sid in _running:
            continue
        _running.add(sid)

        def job(s=sid):
            try:
                collector.collect_source(s)
            finally:
                _running.discard(s)

        _pool.submit(job)


def safe(fn, *a):
    def run():
        try:
            fn(*a)
        except Exception:  # noqa: BLE001
            log.exception("Échec de la tâche %s", getattr(fn, "__name__", fn))
    run.__name__ = getattr(fn, "__name__", "job")
    return run


def main() -> None:
    setup("worker")
    db.init_db()
    log.info("Démarrage du collecteur — IA %s, SMTP %s",
             "active" if settings.ai_available else "INACTIVE (pas de clé API)",
             "configuré" if settings.smtp_configured else "non configuré")
    sched = BlockingScheduler(timezone=settings.timezone, job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 120})
    sched.add_job(safe(collect_tick), "interval", seconds=settings.scheduler_tick, id="collect")
    sched.add_job(safe(analysis.process_queue), "interval", seconds=30, id="ai")
    sched.add_job(safe(alerts.dispatch_emails), "interval", seconds=60, id="mail")
    sched.add_job(safe(signals.run_detection), "interval", minutes=10, id="signals")
    sched.add_job(safe(analysis.analyze_clusters), "interval", minutes=10, id="clusters")
    # Tâches quotidiennes (purge après 00:05, sauvegarde après 03:15, synthèse après 06:30) :
    # vérifiées toutes les 5 minutes, donc rattrapées au démarrage si la machine était éteinte.
    sched.add_job(safe(daily_duties), "interval", minutes=5, id="daily")

    def stop(*_):
        log.info("Arrêt demandé")
        sched.shutdown(wait=False)
        _pool.shutdown(wait=False, cancel_futures=True)
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    safe(collect_tick)()
    safe(daily_duties)()
    sched.start()


def run_once() -> dict:
    """Un passage complet, pour un hébergement sans processus permanent (tâche planifiée
    toutes les 5 minutes par exemple). Un verrou empêche deux passages simultanés."""
    from datetime import datetime as _dt

    settings.ensure_dirs()
    lock = open(settings.data_dir / "run_once.lock", "w")
    try:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except ImportError:  # Windows : pas de verrou (lancer un seul passage à la fois)
        pass
    except BlockingIOError:
        return {"skipped": "passage précédent encore en cours"}
    db.init_db()
    heartbeat()
    res: dict = {}
    sids = collector.due_sources()
    list(_pool.map(lambda s: collector.collect_source(s), sids))
    res["sources_collectees"] = len(sids)
    heartbeat()
    res["analyses_ia"] = analysis.process_queue()
    res["emails"] = alerts.dispatch_emails()
    last = db.kv_get("last_detect")
    if not last or (_dt.fromisoformat(last) - _dt.fromisoformat(db.now_iso())).total_seconds() < -540:
        res["detection"] = signals.run_detection()
        analysis.analyze_clusters()
        db.kv_set("last_detect", db.now_iso())
    res.update(daily_duties())
    heartbeat()
    return res


def daily_duties() -> dict:
    """Purge de rétention, sauvegarde et synthèses, une fois par jour local chacune.
    Une tâche manquée (machine éteinte) est exécutée au passage suivant."""
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo

    now = _dt.now(ZoneInfo(settings.timezone))
    today = now.date().isoformat()
    res: dict = {}
    if settings.retention_days > 0 and (now.hour, now.minute) >= (0, 5) and db.kv_get("purge_day") != today:
        res["purge"] = retention.purge()
        db.kv_set("purge_day", today)
    if (now.hour, now.minute) >= (3, 15) and db.kv_get("backup_day") != today:
        run_backup()
        db.kv_set("backup_day", today)
    if (now.hour, now.minute) >= (6, 30) and db.kv_get("report_daily_day") != today:
        signals.build_report("daily")
        db.kv_set("report_daily_day", today)
        res["synthese"] = "quotidienne"
        if now.weekday() == 0:
            signals.build_report("weekly")
    return res


if __name__ == "__main__":
    main()
