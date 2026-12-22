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
    assert retention.refilter()["articles"] == 1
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


def test_fraicheur_et_tri(fresh_db, monkeypatch):
    """Seules les publications parues depuis moins de 24 h sont collectées ; une adresse déjà vue n'est pas réintégrée."""
    from datetime import datetime, timedelta, timezone

    from app import collector
    from app.collector import RawItem
    from app.config import settings
    from conftest import add_source

    monkeypatch.setattr(settings, "presidential_only", True)
    monkeypatch.setattr(settings, "max_age_hours", 24)
    now = datetime.now(timezone.utc)
    src = fresh_db.q1("SELECT * FROM sources WHERE id=?", (add_source(fresh_db, keep_all=1),))
    t = "[TEST] Présidentielle 2027 : {}"
    items = [RawItem(url="https://media.example.org/recent", title=t.format("il y a 10 minutes"), published_at=(now - timedelta(minutes=10)).isoformat()),
             RawItem(url="https://media.example.org/vieux", title=t.format("novembre"), published_at=(now - timedelta(days=30)).isoformat()),
             RawItem(url="https://media.example.org/sansdate", title=t.format("sans date"))]
    monkeypatch.setattr(settings, "require_date", False)
    st = collector.ingest(src, items)
    assert (st.new, st.too_old) == (2, 1)
    monkeypatch.setattr(settings, "require_date", True)
    sans_date = RawItem(url="https://media.example.org/sansdate2", title=t.format("autre sans date"))
    assert collector.ingest(src, [sans_date]).too_old == 1
    fresh_db.ex("DELETE FROM articles")  # comme après la purge de rétention
    assert collector.ingest(src, items[:1]).duplicates == 1


def test_pages_resultats_automatiques_ecartees():
    from app.taxonomy import is_presidential
    assert not is_presidential("Nuku-Hiva : résultats de l’élection présidentielle 2027 - RTL")
    assert is_presidential("Présidentielle 2027 : Bruno Le Maire renonce à sa candidature")


def test_risques_utilisateur(fresh_db, monkeypatch):
    """Familles de risques de l'utilisateur : classement, niveau, et rejet des publications sans risque."""
    from app.taxonomy import classify
    cas = {
        "Présidentielle 2027 : Viginum détecte une opération Storm-1516": ("A", 3),
        "Présidentielle : un projet d'attentat contre le siège du parti déjoué": ("B", 3),
        "Le site de LFI victime d'une attaque DDoS avant la présidentielle": ("C", 3),
        "Présidentielle : un deepfake de Bardella circule": ("D", 2),
        "Présidentielle : des drones au-dessus d'une centrale, crainte de sabotage": ("G", 2),
        "Présidentielle 2027 : le RN essuie un refus des banques": ("H", 1),
        "Présidentielle : la pénurie d'assesseurs inquiète les maires": ("I", 1),
        "Présidentielle : la décision sur l'inéligibilité de Marine Le Pen": ("J", 2),
    }
    for titre, (theme, crit) in cas.items():
        c = classify(titre, "")
        assert c.theme == theme and c.criticity >= crit, (titre, c.theme, c.criticity)
    assert not classify("Présidentielle 2027 : Bruno Le Maire renonce à sa candidature", "").risks

    from app import collector
    from app.collector import RawItem
    from app.config import settings
    from conftest import add_source
    monkeypatch.setattr(settings, "presidential_only", True)
    monkeypatch.setattr(settings, "require_risk", True)
    sid = add_source(fresh_db, keep_all=1)
    src = fresh_db.q1("SELECT * FROM sources WHERE id=?", (sid,))
    items = [RawItem(title="Présidentielle 2027 : Bruno Le Maire renonce", url="https://m.example.org/1", excerpt="Il se retire."),
             RawItem(title="Présidentielle 2027 : un deepfake vise Bardella", url="https://m.example.org/2", excerpt="Vidéo truquée.")]
    collector.ingest(src, items)
    titres = [r["title"] for r in fresh_db.q("SELECT title FROM articles")]
    assert titres == ["Présidentielle 2027 : un deepfake vise Bardella"]
