"""Version « site statique » publiée sur GitHub Pages."""
from app.static_site import rewrite


def test_rewrite_liens():
    html = '<a href="/">x</a><a href="/fil?kw=a">y</a><link href="/static/app.css?v=1"><a href="/article/3">z</a><a href="//ext.org/">e</a>'
    out = rewrite(html, "/veille2027")
    assert 'href="/veille2027/"' in out
    assert 'href="/veille2027/fil/?kw=a"' in out
    assert 'href="/veille2027/static/app.css?v=1"' in out
    assert 'href="/veille2027/article/3/"' in out
    assert 'href="//ext.org/"' in out


def test_build_site(fresh_db, tmp_path, monkeypatch):
    from app import static_site, web
    from app.config import settings
    from conftest import add_source

    db = fresh_db
    sid = add_source(db)
    db.ex("INSERT INTO articles(source_id,url,canonical_url,title,title_hash,collected_at,theme,themes,risks,keywords,actors,criticity,relevance)"
          " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (sid, "https://media.example.org/a", "https://media.example.org/a", "[TEST] Ingérence étrangère", "fp1", db.now_iso(),
           "E", '["E"]', '["E1"]', '["ingérence"]', '[]', 2, 70))
    monkeypatch.setattr(web, "STATIC", False)
    monkeypatch.setattr(settings, "static_mode", False)
    monkeypatch.setattr(settings, "static_base", "")
    out = tmp_path / "site"
    res = static_site.build(out, "/veille2027")
    assert res["pages"] >= 8
    for f in ("index.html", "fil/index.html", "article/1/index.html", "api/timeseries.json", "export.csv", "404.html", "static/app.js"):
        assert (out / f).exists(), f
    feed = (out / "fil" / "index.html").read_text()
    assert 'id="sfilter"' in feed and "[TEST] Ingérence étrangère" in feed
    assert "Se déconnecter" not in feed and "/admin/" not in feed
    assert 'href="/veille2027/article/1/"' in feed
