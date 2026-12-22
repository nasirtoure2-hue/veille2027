"""Génération de la version « site statique » (lecture seule, publique) à partir de la base.

    python -m app.static_site --out _site --base /veille2027

Chaque page de l'application est rendue telle quelle (mêmes gabarits), puis les liens internes
sont réécrits pour un hébergement de fichiers (GitHub Pages) servi sous le préfixe --base.
Le filtrage du fil se fait dans le navigateur. Aucune donnée de compte n'est exportée.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

LINK = re.compile(r'(href|src|action)="(/(?!/)[^"]*)"')


def rewrite(html: str, base: str) -> str:
    def fix(m: re.Match) -> str:
        url = m.group(2)
        path, sep, query = url.partition("?")
        last = path.rsplit("/", 1)[-1]
        if path != "/" and "." not in last and not path.endswith("/"):
            path += "/"
        return f'{m.group(1)}="{base}{path}{sep}{query}"'
    return LINK.sub(fix, html)


NOT_FOUND = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Page introuvable — Veille 2027</title><link rel="stylesheet" href="{base}/static/app.css"></head>
<body><main class="main" style="max-width:640px;margin:40px auto"><h1>Page introuvable</h1>
<p>Cette publication n'est plus conservée : la plateforme ne garde que les publications d'aujourd'hui et d'hier.</p>
<p><a class="btn" href="{base}/">Tableau de bord</a> <a class="btn sec" href="{base}/fil/">Fil de veille</a></p></main></body></html>"""


def build(out: Path, base: str) -> dict:
    from fastapi.testclient import TestClient

    from . import db, web
    from .config import settings

    settings.static_mode, settings.static_base, web.STATIC = True, base, True
    client = TestClient(web.app)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    routes = ["/", "/fil", "/alertes", "/signaux", "/syntheses", "/documents", "/sources"]
    routes += [f"/article/{r['id']}" for r in db.q("SELECT id FROM articles ORDER BY id")]
    routes += [f"/sujet/{r['c']}" for r in db.q("SELECT DISTINCT cluster_id c FROM articles WHERE cluster_id IS NOT NULL")]
    routes += [f"/syntheses/{r['id']}" for r in db.q("SELECT id FROM reports")]
    for route in routes:
        resp = client.get(route)
        if resp.status_code != 200:
            raise RuntimeError(f"{route} : HTTP {resp.status_code}")
        target = out / route.strip("/") / "index.html" if route != "/" else out / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rewrite(resp.text, base), encoding="utf-8")

    shutil.copytree(Path(web.APP_DIR) / "static", out / "static")
    (out / "api").mkdir()
    (out / "api" / "timeseries.json").write_text(json.dumps(client.get("/api/timeseries?days=30").json()), encoding="utf-8")
    (out / "export.csv").write_bytes(client.get("/export.csv").content)
    (out / "404.html").write_text(NOT_FOUND.format(base=base), encoding="utf-8")
    (out / ".nojekyll").write_text("")
    return {"pages": len(routes)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="_site")
    ap.add_argument("--base", default="", help="préfixe d'URL, ex. /veille2027 pour https://compte.github.io/veille2027/")
    a = ap.parse_args()
    base = ("/" + a.base.strip("/")) if a.base.strip("/") else ""
    res = build(Path(a.out), base)
    print(f"Site statique généré dans {a.out} : {res['pages']} pages (préfixe « {base or '/'} »)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
