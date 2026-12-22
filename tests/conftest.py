import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.pop("ANTHROPIC_API_KEY", None)
os.environ["VEILLE_AI_ENABLED"] = "0"
os.environ["VEILLE_PRESIDENTIAL_ONLY"] = "0"  # les tests historiques couvrent le filtre général ; voir test_presidential.py
os.environ["VEILLE_MAX_AGE_HOURS"] = "0"  # fixtures datées : voir test_fraicheur dans test_presidential.py
os.environ["VEILLE_REQUIRE_RISK"] = "0"  # filtre « au moins un risque » : voir test_risques.py


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    from app import db
    from app.config import settings
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    db._local.__dict__.clear()
    db.init_db()
    yield db
    db._local.__dict__.clear()


def add_source(db, key="test", category="media", type_="rss", url="https://media.example.org/feed.xml", **kw):
    cols = {"key": key, "name": kw.get("name", key), "category": category, "type": type_, "url": url,
            "keep_all": kw.get("keep_all", 0), "critical": kw.get("critical", 0), "created_at": db.now_iso()}
    db.ex(f"INSERT INTO sources({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", list(cols.values()))
    return db.q1("SELECT id FROM sources WHERE key=?", (key,))["id"]
