"""Système d'alertes : création, règles de surveillance, envoi par e-mail."""
from __future__ import annotations

import logging
import re
import smtplib
import ssl
from email.message import EmailMessage

from . import db
from .config import settings
from .taxonomy import CRITICITY_LABELS, load
from .text import norm

log = logging.getLogger("veille.alerts")

KIND_LABELS = {
    "menace": "Nouvelle menace importante",
    "sensible": "Publication sensible",
    "evolution": "Évolution significative d'un sujet",
    "pic": "Multiplication inhabituelle des publications",
    "signal_faible": "Signal faible",
    "regle": "Règle de surveillance",
    "collecte": "Interruption de collecte",
}


def create(level: int, kind: str, title: str, description: str = "", article_id: int | None = None,
           cluster_id: int | None = None, theme: str | None = None, dedup_key: str | None = None) -> int | None:
    try:
        cur = db.ex(
            """INSERT INTO alerts(created_at, level, kind, title, description, article_id, cluster_id, theme, dedup_key, email_status)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (db.now_iso(), level, kind, title[:300], description[:4000], article_id, cluster_id, theme, dedup_key,
             "pending" if settings.smtp_configured else "smtp_non_configure"),
        )
        return cur.lastrowid
    except Exception as e:
        if "UNIQUE" in str(e):
            return None
        raise


# --------------------------------------------------------------- règles
def _rule_matches(query: str, text: str) -> bool:
    """Syntaxe : termes séparés par des espaces = ET ; « | » = OU ; "expression exacte" ; -terme = exclusion."""
    for alt in query.split("|"):
        terms = re.findall(r'-?"[^"]+"|\S+', alt)
        if not terms:
            continue
        ok = True
        for t in terms:
            neg = t.startswith("-")
            t = norm(t.lstrip("-").strip('"'))
            pat = r"(?<![a-z0-9])" + re.escape(t).replace(r"\ ", r"\s+")
            found = re.search(pat, text) is not None
            if found == neg:
                ok = False
                break
        if ok:
            return True
    return False


def on_new_article(article_id: int) -> None:
    a = db.q1(
        "SELECT a.*, s.critical s_critical, s.name s_name FROM articles a JOIN sources s ON s.id=a.source_id WHERE a.id=?",
        (article_id,),
    )
    if not a:
        return
    evaluate_article(a)


def evaluate_article(a, after_ai: bool = False) -> None:
    tx = load()
    theme_label = tx.theme_label(a["theme"])
    src = a["publisher"] or a["s_name"]
    # Toute publication retenue évoque désormais un risque : on n'alerte que sur les familles « critiques »
    # (ingérences, terrorisme, cyber) et sur les risques « élevés » fortement pertinents.
    if a["criticity"] >= 3 or (a["criticity"] == 2 and a["relevance"] >= 60):
        create(a["criticity"], "menace", a["title"],
               f"Criticité potentielle {CRITICITY_LABELS[a['criticity']].lower()} — {theme_label}. Source : {src}.",
               article_id=a["id"], theme=a["theme"], dedup_key=f"menace:{a['id']}")
    elif a["s_critical"] and a["criticity"] >= 1 and a["relevance"] >= 60:
        create(1, "sensible", a["title"], f"Publication pertinente d'une source prioritaire ({src}) — {theme_label}.",
               article_id=a["id"], theme=a["theme"], dedup_key=f"sensible:{a['id']}")
    if a["weak_signal"]:
        create(max(1, min(a["criticity"], 2)), "signal_faible", a["title"],
               a["weak_signal_reason"] or "Élément identifié comme signal faible par l'analyse.",
               article_id=a["id"], theme=a["theme"], dedup_key=f"sf:{a['id']}")
    if after_ai:
        return
    text = norm(f"{a['title']} {a['excerpt']} {a['summary']}")
    for r in db.q("SELECT * FROM watch_rules WHERE enabled=1"):
        if _rule_matches(r["query"], text):
            create(r["level"], "regle", a["title"], f"Correspond à la règle « {r['name']} » ({r['query']}). Source : {src}.",
                   article_id=a["id"], theme=a["theme"], dedup_key=f"regle:{r['id']}:{a['id']}")


def collection_interrupted(source, err: str, fails: int) -> None:
    day = db.now_iso()[:10]
    create(1 if not source["critical"] else 2, "collecte",
           f"Interruption de collecte : {source['name']}",
           f"{fails} échecs consécutifs. Dernière erreur : {err}. Les publications de cette source peuvent manquer "
           f"tant que l'incident n'est pas résolu (voir page Sources).",
           dedup_key=f"collecte:{source['id']}:{day}")


# --------------------------------------------------------------- e-mails
def dispatch_emails() -> int:
    """Envoie les alertes en attente aux utilisateurs abonnés (selon leur niveau minimal)."""
    if not settings.smtp_configured:
        return 0
    pending = db.q("SELECT * FROM alerts WHERE email_status='pending' ORDER BY id LIMIT 200")
    if not pending:
        return 0
    users = db.q("SELECT username, email, alert_email_level FROM users WHERE active=1 AND email IS NOT NULL AND email != '' AND alert_email_level <= 3")
    sent = 0
    try:
        ctx = ssl.create_default_context()
        if settings.smtp_port == 465:
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, context=ctx, timeout=30)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
            if settings.smtp_starttls:
                server.starttls(context=ctx)
        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password)
        with server:
            for u in users:
                mine = [al for al in pending if al["level"] >= u["alert_email_level"]]
                if not mine:
                    continue
                msg = EmailMessage()
                top = max(al["level"] for al in mine)
                msg["Subject"] = f"[Veille 2027] {len(mine)} alerte(s) — niveau max : {CRITICITY_LABELS[top]}"
                msg["From"] = settings.smtp_from
                msg["To"] = u["email"]
                lines = ["Nouvelles alertes de la plateforme de veille (appréciations automatiques à vérifier) :", ""]
                for al in mine:
                    lines.append(f"[{CRITICITY_LABELS[al['level']].upper()}] {KIND_LABELS.get(al['kind'], al['kind'])}")
                    lines.append(f"  {al['title']}")
                    if al["description"]:
                        lines.append(f"  {al['description']}")
                    if al["article_id"]:
                        lines.append(f"  {settings.public_url}/article/{al['article_id']}")
                    lines.append("")
                lines.append(f"Toutes les alertes : {settings.public_url}/alertes")
                msg.set_content("\n".join(lines))
                server.send_message(msg)
                sent += 1
        ids = [al["id"] for al in pending]
        db.ex(f"UPDATE alerts SET email_status='sent' WHERE id IN ({','.join('?' * len(ids))})", ids)
    except (smtplib.SMTPException, OSError) as e:
        log.error("Échec d'envoi des alertes par e-mail : %s", e)
        db.kv_set("smtp_last_error", f"{db.now_iso()} {e}")
    return sent
