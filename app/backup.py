"""Sauvegarde à chaud de la base SQLite (API de sauvegarde en ligne), compressée, avec rotation."""
from __future__ import annotations

import gzip
import logging
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from .config import settings

log = logging.getLogger("veille.backup")


def run_backup() -> Path:
    settings.ensure_dirs()
    bdir = settings.data_dir / "backups"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    tmp = bdir / f"veille-{stamp}.db"
    src = sqlite3.connect(settings.db_path)
    dst = sqlite3.connect(tmp)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    out = tmp.with_suffix(".db.gz")
    with open(tmp, "rb") as f, gzip.open(out, "wb") as g:
        shutil.copyfileobj(f, g)
    tmp.unlink()
    backups = sorted(bdir.glob("veille-*.db.gz"))
    for old in backups[: -settings.backup_keep]:
        old.unlink()
    log.info("Sauvegarde créée : %s", out)
    return out
