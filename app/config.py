"""Configuration centralisée, lue depuis les variables d'environnement (fichier .env en production)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Chargement minimal d'un fichier .env (sans dépendance externe)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "oui", "on"}


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("VEILLE_DATA_DIR", BASE_DIR / "data")))
    config_dir: Path = field(default_factory=lambda: Path(os.environ.get("VEILLE_CONFIG_DIR", BASE_DIR / "config")))
    timezone: str = os.environ.get("VEILLE_TZ", "Europe/Paris")
    public_url: str = os.environ.get("VEILLE_PUBLIC_URL", "http://localhost:8000")
    secure_cookies: bool = _bool("VEILLE_SECURE_COOKIES", False)
    session_hours: int = int(os.environ.get("VEILLE_SESSION_HOURS", "12"))

    # Collecte
    user_agent: str = os.environ.get(
        "VEILLE_USER_AGENT", "Veille2027/1.0 (veille strategique; collecte RSS/API respectueuse)"
    )
    http_timeout: float = float(os.environ.get("VEILLE_HTTP_TIMEOUT", "20"))
    max_workers: int = int(os.environ.get("VEILLE_COLLECT_WORKERS", "8"))
    # Ne conserver que les publications liées à l'élection présidentielle (1 = oui)
    presidential_only: bool = _bool("VEILLE_PRESIDENTIAL_ONLY", True)
    # Fraîcheur : publications parues depuis moins de N heures (0 = pas de limite)
    max_age_hours: int = int(os.environ.get("VEILLE_MAX_AGE_HOURS", "24"))
    # Écarter les publications sans date de parution (fraîcheur invérifiable)
    require_date: bool = _bool("VEILLE_REQUIRE_DATE", True)
    # Ne retenir que les publications qui évoquent au moins un risque de la taxonomie (config/taxonomy.yaml).
    require_risk: bool = _bool("VEILLE_REQUIRE_RISK", True)
    min_relevance: int = int(os.environ.get("VEILLE_MIN_RELEVANCE", "20"))
    heartbeat_max_s: int = int(os.environ.get("VEILLE_HEARTBEAT_MAX_S", "180"))
    scheduler_tick: int = int(os.environ.get("VEILLE_TICK_SECONDS", "20"))
    max_pdf_mb: int = int(os.environ.get("VEILLE_MAX_PDF_MB", "25"))
    fetch_fulltext: bool = _bool("VEILLE_FETCH_FULLTEXT", True)

    # IA (API Claude d'Anthropic)
    ai_enabled: bool = _bool("VEILLE_AI_ENABLED", True)
    ai_model: str = os.environ.get("VEILLE_AI_MODEL", "claude-opus-5-5")
    ai_effort: str = os.environ.get("VEILLE_AI_EFFORT", "low")
    ai_min_relevance: int = int(os.environ.get("VEILLE_AI_MIN_RELEVANCE", "35"))
    ai_batch: int = int(os.environ.get("VEILLE_AI_BATCH", "10"))
    ai_daily_limit: int = int(os.environ.get("VEILLE_AI_DAILY_LIMIT", "1500"))

    # Alertes e-mail
    smtp_host: str = os.environ.get("SMTP_HOST", "")
    smtp_port: int = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user: str = os.environ.get("SMTP_USER", "")
    smtp_password: str = os.environ.get("SMTP_PASSWORD", "")
    smtp_from: str = os.environ.get("SMTP_FROM", "")
    smtp_starttls: bool = _bool("SMTP_STARTTLS", True)

    # Sauvegardes
    backup_keep: int = int(os.environ.get("VEILLE_BACKUP_KEEP", "14"))

    # Rétention : nombre de jours conservés (0 = tout conserver).
    # 2 = on garde aujourd'hui et hier ; chaque nuit, ce qui précède est supprimé.
    retention_days: int = int(os.environ.get("VEILLE_RETENTION_DAYS", "0"))
    # Mode « site statique » (publication sur GitHub Pages) : lecture seule, sans connexion
    static_mode: bool = _bool("VEILLE_STATIC", False)
    static_base: str = os.environ.get("VEILLE_STATIC_BASE", "").rstrip("/")
    download_pdf: bool = _bool("VEILLE_DOWNLOAD_PDF", True)
    log_max_mb: int = int(os.environ.get("VEILLE_LOG_MAX_MB", "10"))
    log_backups: int = int(os.environ.get("VEILLE_LOG_BACKUPS", "10"))

    @property
    def db_path(self) -> Path:
        return self.data_dir / "veille.db"

    @property
    def ai_available(self) -> bool:
        has_cred = bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
        if not (self.ai_enabled and has_cred):
            return False
        import importlib.util
        return importlib.util.find_spec("anthropic") is not None  # absent dans l'installation allégée

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    def ensure_dirs(self) -> None:
        for sub in ("", "logs", "backups", "documents"):
            (self.data_dir / sub).mkdir(parents=True, exist_ok=True)


settings = Settings()
