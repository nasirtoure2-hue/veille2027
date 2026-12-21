import re

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(fresh_db):
    from app import auth, web
    auth.create_user("admin", "Motdepasse-Solide-1", "admin", "a@example.org")
    auth.create_user("lecteur", "Motdepasse-Solide-2", "reader")
    auth._fails.clear()
    return TestClient(web.app)


def login(c, u="admin", p="Motdepasse-Solide-1"):
    r = c.post("/login", data={"username": u, "password": p, "next": "/"}, follow_redirects=False)
    assert r.status_code == 303
    return c


def csrf(c, path="/compte"):
    return re.search(r'name="csrf" value="([^"]+)"', c.get(path).text).group(1)


def test_auth_required(client):
    assert client.get("/", follow_redirects=False).status_code == 303
    assert client.get("/api/articles").status_code == 401
    assert client.get("/api/health").status_code == 503  # collecteur jamais démarré


def test_bad_password_and_throttle(client):
    for _ in range(5):
        assert client.post("/login", data={"username": "admin", "password": "x"}).status_code == 401
    assert client.post("/login", data={"username": "admin", "password": "Motdepasse-Solide-1"}).status_code == 429


def test_pages_render(client):
    login(client)
    for path in ["/", "/fil", "/fil?q=ingérence OR deepfake&crit=1", "/alertes", "/signaux", "/syntheses", "/documents",
                 "/sources", "/admin/utilisateurs", "/admin/regles", "/admin/journal", "/compte", "/api/timeseries", "/api/articles"]:
        r = client.get(path)
        assert r.status_code == 200, path
    assert "Content-Security-Policy" in client.get("/").headers


def test_roles_and_csrf(client):
    login(client, "lecteur", "Motdepasse-Solide-2")
    assert client.get("/admin/utilisateurs").status_code == 403
    login(client)
    r = client.post("/admin/regles", data={"action": "creer", "name": "x", "query": "y", "level": 2, "csrf": "faux"})
    assert r.status_code == 400
    tok = csrf(client)
    r = client.post("/admin/regles", data={"action": "creer", "name": "Deepfakes", "query": "deepfake", "level": 2, "csrf": tok}, follow_redirects=False)
    assert r.status_code == 303
    assert "Deepfakes" in client.get("/admin/regles").text


def test_add_source_and_export(client):
    login(client)
    tok = csrf(client)
    r = client.post("/sources/enregistrer", data={"key": "nouvelle", "name": "Nouvelle source", "category": "media", "type": "rss",
                    "url": "https://exemple.org/rss", "params": "{}", "interval_seconds": 300, "enabled": "1", "csrf": tok}, follow_redirects=False)
    assert r.status_code == 303 and "Nouvelle source" in client.get("/sources").text
    r = client.get("/export.csv")
    assert r.status_code == 200 and r.text.startswith("\ufeffid;titre")
