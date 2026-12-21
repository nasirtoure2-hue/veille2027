import json
from pathlib import Path

from app import analysis, collector
from app.config import settings
from conftest import add_source
from test_core import mock_client

FIX = Path(__file__).parent / "fixtures"


def test_ai_enrichment_pipeline(fresh_db, monkeypatch):
    db = fresh_db
    monkeypatch.setattr(type(settings), "ai_available", property(lambda self: True))
    sid = add_source(db, "media", critical=1)
    monkeypatch.setattr(collector, "http_client", mock_client({"https://media.example.org/feed.xml": (FIX / "feed_media.xml").read_bytes()}))
    collector.collect_source(sid)
    calls = []

    def fake_call(system, user, schema, max_tokens=8000):
        calls.append((system, user))
        assert "<publication>" in user and "donnée" in system.lower()
        return json.dumps({
            "summary": "Résumé de test.", "key_points": ["Point 1"], "themes": ["B"], "risks": ["B2", "ZZ9"],
            "actors": [{"name": "VIGINUM", "type": "institution", "role": "détection"}],
            "statements": [{"type": "fait", "text": "Des faux sites ont été détectés.", "attributed_to": "VIGINUM"},
                           {"type": "allegation", "text": "Lien avec Storm-1516.", "attributed_to": "rapport cité"}],
            "criticity": "critique", "relevance": 95, "weak_signal": True, "weak_signal_reason": "Nouveau mode opératoire.",
            "election_link": "Vise directement la campagne.",
        }), "claude-test"

    monkeypatch.setattr(analysis, "_call", fake_call)
    n = analysis.process_queue()
    assert n >= 1 and calls
    a = db.q1("SELECT * FROM articles WHERE ai_status='done' ORDER BY id LIMIT 1")
    assert a["summary_method"] == "ia" and a["criticity"] == 3 and a["weak_signal"] == 1
    assert json.loads(a["risks"]) == ["B2"]  # codes inconnus écartés
    data = json.loads(a["ai_data"])
    assert data["model"] == "claude-test" and data["statements"][1]["type"] == "allegation"
    assert db.q1("SELECT COUNT(*) n FROM alerts WHERE kind='signal_faible'")["n"] >= 1


def test_ai_errors_are_recorded(fresh_db, monkeypatch):
    db = fresh_db
    monkeypatch.setattr(type(settings), "ai_available", property(lambda self: True))
    sid = add_source(db, "media")
    monkeypatch.setattr(collector, "http_client", mock_client({"https://media.example.org/feed.xml": (FIX / "feed_media.xml").read_bytes()}))
    collector.collect_source(sid)
    def boom(*a, **k):
        raise RuntimeError("Analyse refusée par le modèle (catégorie : None)")
    monkeypatch.setattr(analysis, "_call", boom)
    analysis.process_queue()
    assert db.q1("SELECT COUNT(*) n FROM articles WHERE ai_status='error'")["n"] >= 1
