"""Filtre « uniquement les publications liées à l'élection présidentielle »."""
import pytest

from app.taxonomy import is_presidential


@pytest.mark.parametrize("title,body", [
    ("Présidentielle 2027 : Teddy Riner annonce sa candidature", ""),
    ("Des sites de médias imités pour diffuser des intox sur les candidats à la présidentielle", ""),
    ("How Russia is impersonating French news outlets ahead of France's next presidential election", ""),
    ("Sondage 2027 : le RN en tête au premier tour", ""),
    ("Retailleau et Philippe en tandem ?", "Les deux hommes envisagent la course à l'Élysée."),
    ("Musk is a greater threat than Putin to France's 2027 election", ""),
])
def test_lie_a_la_presidentielle(title, body):
    assert is_presidential(title, body)


@pytest.mark.parametrize("title,body", [
    ("Budget 2027 : neuf recours constitutionnels déposés", "Le vote final a eu lieu après sept 49.3."),
    ("Retrait de la Finul : la France demeurera aux côtés du Liban", "Le chef de l'État s'est exprimé au palais présidentiel."),
    ("Rançongiciel : un hôpital paralysé", ""),
    ("EU priorities for 2027: competitiveness and resilience", ""),
])
def test_sans_lien(title, body):
    assert not is_presidential(title, body)


def test_collecte_ignore_hors_presidentielle(fresh_db, monkeypatch):
    from app import collector
    from app.collector import RawItem
    from app.config import settings
    from conftest import add_source

    monkeypatch.setattr(settings, "presidential_only", True)
    sid = add_source(fresh_db, keep_all=1)
    src = fresh_db.q1("SELECT * FROM sources WHERE id=?", (sid,))
    items = [RawItem(url="https://media.example.org/1", title="[TEST] Présidentielle 2027 : une campagne de désinformation vise un candidat", excerpt=""),
             RawItem(url="https://media.example.org/2", title="[TEST] Cyberattaque contre un hôpital", excerpt="Un rançongiciel a paralysé l'établissement.")]
    st = collector.ingest(src, items)
    assert st.new == 1 and st.off_topic == 1
    assert fresh_db.q1("SELECT title FROM articles")["title"].startswith("[TEST] Présidentielle")


def test_refilter_supprime_hors_sujet(fresh_db, monkeypatch):
    from app import retention
    from app.config import settings
    from conftest import add_source

    db = fresh_db
    sid = add_source(db)
    for i, t in enumerate(["[TEST] Présidentielle : la désinformation s'intensifie", "[TEST] Panne géante du réseau électrique"]):
        db.ex("INSERT INTO articles(source_id,url,canonical_url,title,title_hash,collected_at) VALUES (?,?,?,?,?,?)",
              (sid, f"https://media.example.org/{i}", f"https://media.example.org/{i}", t, f"h{i}", db.now_iso()))
    db.ex("INSERT INTO alerts(created_at,level,kind,title,article_id,dedup_key) VALUES (?,?,?,?,?,?)", (db.now_iso(), 2, "menace", "x", 2, "k2"))
    monkeypatch.setattr(settings, "presidential_only", True)
    assert retention.refilter() == {"articles": 1}
    assert db.q1("SELECT COUNT(*) n FROM articles")["n"] == 1
    assert db.q1("SELECT COUNT(*) n FROM alerts")["n"] == 0


@pytest.mark.parametrize("title,body", [
    ("Online disinformation in the 2020 U.S. Election: swing vs. safe states", "We study the presidential election."),
    ("An Analysis of Socialbots Activity in Japanese Social Media", "during the presidential election campaign"),
    ("Présidentielle américaine : Trump en campagne", ""),
    ("Présidentielle au Brésil : Lula réélu", ""),
    ("Présidentielle à Madagascar : candidat interpellé", ""),
])
def test_autres_pays_exclus(title, body):
    assert not is_presidential(title, body)
