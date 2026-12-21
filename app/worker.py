"""Processus de collecte et d'analyse en continu (24 h/24, 7 j/7).

Tâches planifiées :
- toutes les {tick} s : vérification des sources dont l'échéance est atteinte ;
- toutes les 30 s : file d'analyse IA ;
- toutes les 60 s : envoi des alertes par e-mail ;
- toutes les 10 min : détection des signaux faibles et des pics ; analyse des rapprochements ;
- chaque jour 06:30 : synthèse quotidienne ; lundi 06:45 : synthèse hebdomadaire ;
- chaque jour 03:15 : sauvegarde de la base.
"""
from __future__ import annotations

import logging
import signal
import sys
from concurrent.futures import ThreadPoolExecutor

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from . import alerts, analysis, collector, db, signals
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
    sched.add_job(safe(signals.build_report, "daily"), CronTrigger(hour=6, minute=30), id="daily")
    sched.add_job(safe(signals.build_report, "weekly"), CronTrigger(day_of_week="mon", hour=6, minute=45), id="weekly")
    sched.add_job(safe(run_backup), CronTrigger(hour=3, minute=15), id="backup")

    def stop(*_):
        log.info("Arrêt demandé")
        sched.shutdown(wait=False)
        _pool.shutdown(wait=False, cancel_futures=True)
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    safe(collect_tick)()
    sched.start()


if __name__ == "__main__":
    main()
