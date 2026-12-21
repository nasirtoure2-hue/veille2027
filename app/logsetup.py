import logging
import logging.handlers
import sys

from .config import settings


def setup(name: str) -> None:
    settings.ensure_dirs()
    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    fh = logging.handlers.RotatingFileHandler(settings.data_dir / "logs" / f"{name}.log", maxBytes=settings.log_max_mb * 1_000_000, backupCount=settings.log_backups, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    root.handlers = [fh, sh]
    for noisy in ("httpx", "httpcore", "apscheduler.executors.default", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
