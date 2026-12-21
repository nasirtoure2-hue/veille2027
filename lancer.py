#!/usr/bin/env python3
"""Lanceur local de la plateforme Veille 2027 (Windows, macOS, Linux).

    python lancer.py            installe si besoin, puis démarre la collecte et le site
    python lancer.py --port 8080

Au premier lancement : création de l'environnement Python (.venv), installation des
dépendances, fichier .env local, base de données, import des sources et création du
compte administrateur. Ensuite : démarrage du collecteur (en arrière-plan) et du site
sur http://127.0.0.1:8000, puis ouverture du navigateur. Ctrl+C arrête les deux.

La collecte ne tourne que tant que cette fenêtre est ouverte et l'ordinateur allumé.
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
REQ = ROOT / "requirements.txt"
STAMP = VENV / ".requirements.sha1"
WIN = os.name == "nt"
VPY = VENV / ("Scripts/python.exe" if WIN else "bin/python")

ENV_LOCAL = """# Configuration locale (créée par lancer.py). Modifiable avec un éditeur de texte.
VEILLE_PUBLIC_URL=http://127.0.0.1:{port}
VEILLE_SECURE_COOKIES=0
VEILLE_TZ=Europe/Paris

# Rétention : 2 = on garde aujourd'hui et hier, le reste est supprimé chaque nuit à 00:05
# (si l'ordinateur est éteint à 00:05, la suppression a lieu au démarrage suivant). 0 = tout garder.
VEILLE_RETENTION_DAYS=2

# Analyse IA (API Claude, payante) : renseigner une clé pour l'activer. Vide = classification par règles.
ANTHROPIC_API_KEY=
VEILLE_AI_ENABLED=1
VEILLE_AI_MODEL=claude-opus-5-5
VEILLE_AI_DAILY_LIMIT=300

VEILLE_COLLECT_WORKERS=6
VEILLE_DOWNLOAD_PDF=0
VEILLE_BACKUP_KEEP=3
VEILLE_USER_AGENT="Veille2027/1.0 (veille strategique; usage local)"

# Alertes e-mail (facultatif)
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=
SMTP_STARTTLS=1
"""


def say(msg: str) -> None:
    print(f"\n>>> {msg}", flush=True)


def outer(argv: list[str]) -> int:
    """Étape 1, avec le Python du système : environnement virtuel et dépendances."""
    if sys.version_info < (3, 11):
        print(f"Python 3.11 ou plus récent est requis (version actuelle : {sys.version.split()[0]}).")
        print("Téléchargement : https://www.python.org/downloads/")
        return 1
    if not VPY.exists():
        say("Création de l'environnement Python (.venv)…")
        subprocess.check_call([sys.executable, "-m", "venv", str(VENV)])
    digest = hashlib.sha1(REQ.read_bytes()).hexdigest()
    if not STAMP.exists() or STAMP.read_text().strip() != digest:
        say("Installation des dépendances (quelques minutes la première fois)…")
        subprocess.check_call([str(VPY), "-m", "pip", "install", "--disable-pip-version-check", "-q", "--upgrade", "pip"])
        subprocess.check_call([str(VPY), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(REQ)])
        STAMP.write_text(digest)
    return subprocess.call([str(VPY), str(Path(__file__).resolve()), "--inner", *argv], cwd=ROOT)


def ask_password() -> str:
    from app import auth

    while True:
        pw = getpass.getpass("Mot de passe administrateur (12 caractères minimum, ne s'affiche pas) : ")
        prob = auth.password_problem(pw)
        if prob:
            print(prob)
            continue
        if getpass.getpass("Confirmez le mot de passe : ") != pw:
            print("Les deux saisies diffèrent.")
            continue
        return pw


def wait_http(url: str, proc: subprocess.Popen, timeout: float = 40) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            return False
        try:
            urllib.request.urlopen(url, timeout=2)
            return True
        except Exception:
            time.sleep(0.5)
    return False


def inner(args: argparse.Namespace) -> int:
    """Étape 2, dans le .venv : configuration, base, compte admin, démarrage."""
    env_file = ROOT / ".env"
    first = not env_file.exists()
    if first:
        env_file.write_text(ENV_LOCAL.format(port=args.port), encoding="utf-8")
        say("Fichier de configuration .env créé (rétention : aujourd'hui + hier).")

    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    from app import auth, db
    from app.config import settings

    settings.ensure_dirs()
    db.init_db()
    if db.q1("SELECT COUNT(*) AS n FROM sources")["n"] == 0:
        say("Import des sources (config/sources.yaml)…")
        subprocess.check_call([sys.executable, "-m", "app.cli", "import-sources"])
    if db.q1("SELECT COUNT(*) AS n FROM users")["n"] == 0:
        say("Création du compte administrateur.")
        name = input("Identifiant administrateur [admin] : ").strip() or "admin"
        auth.create_user(name, ask_password(), role="admin")
        print(f"Compte « {name} » créé.")

    url = f"http://127.0.0.1:{args.port}"
    say("Démarrage du collecteur et du site…")
    worker = subprocess.Popen([sys.executable, "-m", "app.worker"], cwd=ROOT)
    web = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.web:app", "--host", "127.0.0.1", "--port", str(args.port)], cwd=ROOT
    )
    procs = [worker, web]
    try:
        if not wait_http(url + "/login", web):
            print(f"Le site n'a pas démarré. Le port {args.port} est peut-être déjà utilisé : essayez  python lancer.py --port 8080")
            return 1
        print("\n" + "=" * 64)
        print(f"  Plateforme ouverte : {url}")
        print("  La collecte tourne tant que cette fenêtre reste ouverte.")
        print("  Pour arrêter : Ctrl+C")
        print("=" * 64 + "\n", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        while all(p.poll() is None for p in procs):
            time.sleep(1)
        print("Un des processus s'est arrêté : consultez data/logs/worker.log et data/logs/web.log.")
        return 1
    except KeyboardInterrupt:
        print("\nArrêt en cours…")
        return 0
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()


def main() -> int:
    ap = argparse.ArgumentParser(description="Lanceur local Veille 2027")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true", help="ne pas ouvrir le navigateur")
    ap.add_argument("--inner", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.inner:
        return inner(args)
    return outer([a for a in sys.argv[1:]])


if __name__ == "__main__":
    sys.exit(main())
