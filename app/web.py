"""Application web (FastAPI) : tableau de bord, fil de veille, recherche, alertes,
signaux faibles, synthèses, documents, administration."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import __version__, auth, db, signals
from .config import settings
from .logsetup import setup
from .render import ago, fmt_dt, markdown, sparkline
from .taxonomy import CRITICITY_KEYS, CRITICITY_LABELS, load

APP_DIR = Path(__file__).parent
setup("web")
db.init_db()


def _bootstrap_admin() -> None:
    """Création du premier administrateur depuis l'environnement (VEILLE_ADMIN_USER / VEILLE_ADMIN_PASSWORD)."""
    import os
    u, pw = os.environ.get("VEILLE_ADMIN_USER"), os.environ.get("VEILLE_ADMIN_PASSWORD")
    if u and pw and not db.q1("SELECT 1 FROM users"):
        if auth.password_problem(pw) is None:
            auth.create_user(u, pw, "admin")
            db.audit("systeme", "admin_initial_cree", {"username": u})


_bootstrap_admin()

app = FastAPI(title="Veille 2027", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
templates = Jinja2Templates(directory=APP_DIR / "templates")
templates.env.filters.update(dt=fmt_dt, ago=ago, md=markdown, jl=db.jloads)
templates.env.globals.update(CRIT=CRITICITY_LABELS, CRITK=CRITICITY_KEYS, ROLES=auth.ROLES, spark=sparkline, version=__version__)

COOKIE = "veille_session"
DOC_TYPES = {"article": "Article", "communique": "Communiqué", "publication_officielle": "Publication officielle", "rapport": "Rapport",
             "pdf": "Document PDF", "etude": "Étude / analyse", "academique": "Publication scientifique"}
CATEGORIES = {"institution": "Institutionnelle", "media": "Média", "specialise": "Spécialisée", "agregateur": "Agrégateur", "academique": "Académique"}
KINDS = {"menace": "Nouvelle menace", "sensible": "Publication sensible", "evolution": "Évolution d'un sujet", "pic": "Pic de publications",
         "signal_faible": "Signal faible", "regle": "Règle de surveillance", "collecte": "Interruption de collecte"}
templates.env.globals.update(DOC_TYPES=DOC_TYPES, CATEGORIES=CATEGORIES, KINDS=KINDS)
from . import photos as _photos  # noqa: E402
templates.env.globals.update(photos_for=_photos.photos_for, photo_credits=_photos.credits)


# ------------------------------------------------------------------ sécurité
@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    if settings.secure_cookies:
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp


class LoginRequired(Exception):
    pass


@app.exception_handler(LoginRequired)
async def _login_redirect(request: Request, exc: LoginRequired):
    if request.url.path.startswith("/api/"):
        return JSONResponse({"error": "authentification requise"}, status_code=401)
    return RedirectResponse(f"/login?next={request.url.path}", status_code=303)


STATIC = settings.static_mode
PUBLIC_USER = {"id": 0, "username": "public", "role": "reader", "csrf": "", "email": None}
ALL = 100000  # mode statique : tout sur une page (filtrage dans le navigateur)


def user_dep(request: Request):
    if STATIC:
        return PUBLIC_USER
    u = auth.session_user(request.cookies.get(COOKIE))
    if not u:
        raise LoginRequired()
    return u


def require(role: str):
    def dep(user=Depends(user_dep)):
        if auth.ROLE_RANK[user["role"]] < auth.ROLE_RANK[role]:
            raise HTTPException(403, "Droits insuffisants")
        return user
    return dep


def check_csrf(user, token: str) -> None:
    if not token or token != user["csrf"]:
        raise HTTPException(400, "Jeton de sécurité invalide, rechargez la page.")


def render(request: Request, name: str, user, **ctx: Any) -> HTMLResponse:
    tx = load()
    hb = db.kv_get("worker_heartbeat")
    worker_ok = bool(hb) and (datetime.now(timezone.utc) - datetime.fromisoformat(hb)).total_seconds() < settings.heartbeat_max_s
    open_alerts = db.q1("SELECT COUNT(*) n, MAX(level) m FROM alerts WHERE acknowledged_at IS NULL")
    return templates.TemplateResponse(request, name, {
        "user": user, "tx": tx, "worker_ok": worker_ok, "worker_hb": hb, "open_alerts": open_alerts,
        "ai_on": settings.ai_available, "retention": settings.retention_days, "path": request.url.path,
        "static": STATIC, "base": settings.static_base, "built_at": db.now_iso(), **ctx,
    })


# ------------------------------------------------------------------ connexion
@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str = "/"):
    return templates.TemplateResponse(request, "login.html", {"next": next, "error": None, "no_users": not db.q1("SELECT 1 FROM users")})


@app.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...), next: str = Form("/")):
    ip = request.client.host if request.client else "?"
    key = f"{ip}:{username.lower()}"
    if auth.throttled(key):
        return templates.TemplateResponse(request, "login.html", {"next": next, "error": "Trop de tentatives. Réessayez dans 15 minutes.", "no_users": False}, status_code=429)
    u = db.q1("SELECT * FROM users WHERE username=? AND active=1", (username.strip(),))
    if not u or not auth.verify_password(password, u["password_hash"]):
        auth.record_fail(key)
        db.audit(username, "login_echec", {"ip": ip})
        return templates.TemplateResponse(request, "login.html", {"next": next, "error": "Identifiant ou mot de passe incorrect.", "no_users": False}, status_code=401)
    auth.clear_fails(key)
    token = auth.create_session(u["id"])
    db.audit(u["username"], "login", {"ip": ip})
    target = next if next.startswith("/") and not next.startswith("//") else "/"
    resp = RedirectResponse(target, status_code=303)
    resp.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=settings.secure_cookies, max_age=settings.session_hours * 3600)
    return resp


@app.post("/logout")
def logout(request: Request, csrf: str = Form(""), user=Depends(user_dep)):
    check_csrf(user, csrf)
    auth.destroy_session(request.cookies.get(COOKIE))
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(COOKIE)
    return resp


# ------------------------------------------------------------------ requêtes publications
def fts_query(qs: str) -> str:
    parts = re.findall(r'"[^"]+"|\S+', qs)
    out = []
    for p in parts:
        if p.upper() in ("OR", "OU"):
            out.append("OR")
            continue
        neg = p.startswith("-")
        p = p.lstrip("-").strip('"').replace('"', "")
        if not p:
            continue
        term = f'"{p}"' + ("*" if " " not in p and len(p) > 3 else "")
        out.append(("NOT " if neg else "") + term)
    # FTS5 n'accepte ni OR ni NOT en tête, ni OR en fin
    while out and (out[0] == "OR" or out[0].startswith("NOT ")):
        out[0] = out[0][4:] if out[0].startswith("NOT ") else out.pop(0)
        if out and out[0] != "OR":
            break
    while out and out[-1] == "OR":
        out.pop()
    return " ".join(out)


def build_filters(p: dict) -> tuple[str, list]:
    where, args = [], []
    if p.get("q"):
        fq = fts_query(p["q"])
        if fq:
            where.append("a.id IN (SELECT rowid FROM articles_fts WHERE articles_fts MATCH ?)")
            args.append(fq)
    if p.get("theme"):
        where.append("a.themes LIKE ?"); args.append(f'%"{p["theme"]}"%')
    if p.get("risk"):
        where.append("a.risks LIKE ?"); args.append(f'%"{p["risk"]}"%')
    if p.get("source"):
        where.append("a.source_id = ?"); args.append(int(p["source"]))
    if p.get("category"):
        where.append("s.category = ?"); args.append(p["category"])
    if p.get("crit") not in (None, ""):
        where.append("a.criticity >= ?"); args.append(int(p["crit"]))
    if p.get("rel") not in (None, ""):
        where.append("a.relevance >= ?"); args.append(int(p["rel"]))
    if p.get("kw"):
        where.append("a.keywords LIKE ?"); args.append(f'%{p["kw"]}%')
    if p.get("actor"):
        where.append("a.actors LIKE ?"); args.append(f'%{p["actor"]}%')
    if p.get("doc_type"):
        where.append("a.doc_type = ?"); args.append(p["doc_type"])
    if p.get("weak"):
        where.append("a.weak_signal = 1")
    if p.get("cluster"):
        where.append("a.cluster_id = ?"); args.append(int(p["cluster"]))
    if p.get("docs"):
        where.append("(a.doc_type IN ('rapport','pdf','communique','publication_officielle','etude','academique') OR a.pdf_url IS NOT NULL)")
    for key, col, suffix in (("pub_from", "a.published_at", ""), ("pub_to", "a.published_at", "T23:59:59"),
                             ("col_from", "a.collected_at", ""), ("col_to", "a.collected_at", "T23:59:59")):
        if p.get(key):
            op = ">=" if key.endswith("from") else "<="
            where.append(f"{col} {op} ?"); args.append(p[key] + suffix)
    if p.get("since_id"):
        where.append("a.id > ?"); args.append(int(p["since_id"]))
    return (" WHERE " + " AND ".join(where)) if where else "", args


SORTS = {"date_pub": "COALESCE(a.published_at, a.collected_at) DESC, a.id DESC", "date_col": "a.collected_at DESC, a.id DESC",
         "criticite": "a.criticity DESC, a.id DESC", "pertinence": "a.relevance DESC, a.id DESC"}

FILTER_KEYS = ("q", "theme", "risk", "source", "category", "crit", "rel", "kw", "actor", "doc_type", "weak", "cluster",
               "pub_from", "pub_to", "col_from", "col_to", "sort", "docs")


def search_articles(p: dict, limit: int = 50, offset: int = 0):
    where, args = build_filters(p)
    order = SORTS.get(p.get("sort") or "date_pub", SORTS["date_pub"])
    base = f"FROM articles a JOIN sources s ON s.id=a.source_id{where}"
    total = db.q1(f"SELECT COUNT(*) n {base}", args)["n"]
    rows = db.q(f"SELECT a.*, s.name s_name, s.category s_category, s.reliability s_rel {base} ORDER BY {order} LIMIT ? OFFSET ?", args + [limit, offset])
    return total, rows


def params_from(request: Request) -> dict:
    return {k: v for k, v in request.query_params.items() if k in FILTER_KEYS and v != ""}


# ------------------------------------------------------------------ pages
@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, user=Depends(user_dep)):
    now = datetime.now(timezone.utc)
    today = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()
    kpi = {
        "total": db.q1("SELECT COUNT(*) n FROM articles")["n"],
        "today": db.q1("SELECT COUNT(*) n FROM articles WHERE collected_at >= ?", (today,))["n"],
        "h24_high": db.q1("SELECT COUNT(*) n FROM articles WHERE collected_at >= ? AND criticity >= 2", (signals._utc(hours=24),))["n"],
        "weak": db.q1("SELECT COUNT(*) n FROM articles WHERE weak_signal=1 AND collected_at >= ?", (signals._utc(days=7),))["n"],
        "sources_on": db.q1("SELECT COUNT(*) n FROM sources WHERE enabled=1")["n"],
        "sources_ko": db.q1("SELECT COUNT(*) n FROM sources WHERE enabled=1 AND consecutive_failures >= 3")["n"],
        "sources_never": db.q1("SELECT COUNT(*) n FROM sources WHERE enabled=1 AND last_success_at IS NULL")["n"],
        "ai_pending": db.q1("SELECT COUNT(*) n FROM articles WHERE ai_status='pending'")["n"],
    }
    by_theme = db.q("SELECT theme, COUNT(*) n FROM articles WHERE collected_at >= ? GROUP BY theme ORDER BY n DESC", (signals._utc(days=30),))
    latest = db.q("SELECT a.*, s.name s_name FROM articles a JOIN sources s ON s.id=a.source_id ORDER BY COALESCE(a.published_at, a.collected_at) DESC, a.id DESC LIMIT 12")
    top_sources = db.q(
        "SELECT COALESCE(a.publisher, s.name) name, COUNT(*) n FROM articles a JOIN sources s ON s.id=a.source_id WHERE a.collected_at >= ? GROUP BY 1 ORDER BY n DESC LIMIT 8",
        (signals._utc(days=7),))
    recent_alerts = db.q("SELECT al.*, a.url art_url FROM alerts al LEFT JOIN articles a ON a.id=al.article_id WHERE al.acknowledged_at IS NULL ORDER BY al.level DESC, al.id DESC LIMIT 8")
    weak = db.q("SELECT a.*, s.name s_name FROM articles a JOIN sources s ON s.id=a.source_id WHERE weak_signal=1 ORDER BY a.id DESC LIMIT 5")
    risks = signals.risk_trends(weeks=8)[:8]
    emerging = signals.emerging_terms()[:8]
    # Carte des risques : les 10 familles, volume sur 24 h et dernière publication de chacune.
    tx = load()
    since = signals._utc(hours=24)
    families = []
    for code, th in tx.themes.items():
        like = f'%"{code}"%'
        n = db.q1("SELECT COUNT(*) n FROM articles WHERE (theme=? OR themes LIKE ?) AND COALESCE(published_at, collected_at) >= ?",
                  (code, like, since))["n"]
        items = db.q("SELECT a.id, a.title, a.url, a.published_at, a.criticity, COALESCE(a.publisher, s.name) pub "
                     "FROM articles a JOIN sources s ON s.id=a.source_id WHERE a.theme=? OR a.themes LIKE ? "
                     "ORDER BY COALESCE(a.published_at, a.collected_at) DESC LIMIT 3", (code, like))
        families.append({"code": code, "label": th["label"], "color": th.get("color", "#64748b"), "level": int(th.get("level", 0)),
                         "n": n, "last": items[0] if items else None, "items": items})
    fam_max = max([f["n"] for f in families] + [1])
    return render(request, "dashboard.html", user, kpi=kpi, by_theme=by_theme, latest=latest, top_sources=top_sources,
                  recent_alerts=recent_alerts, weak=weak, risks=risks, emerging=emerging, now=now,
                  families=families, fam_max=fam_max)


@app.get("/fil", response_class=HTMLResponse)
def feed(request: Request, page: int = 1, user=Depends(user_dep)):
    p = params_from(request)
    per = ALL if STATIC else 40
    total, rows = search_articles(p, per, (max(1, page) - 1) * per)
    sources = db.q("SELECT id, name FROM sources ORDER BY name")
    max_id = db.q1("SELECT MAX(id) m FROM articles")["m"] or 0
    qs = "&".join(f"{k}={v}" for k, v in p.items())
    return render(request, "feed.html", user, rows=rows, total=total, page=page, pages=max(1, (total + per - 1) // per), p=p,
                  sources=sources, max_id=max_id, qs=qs)


@app.get("/export.csv")
def export_csv(request: Request, user=Depends(user_dep)):
    p = params_from(request)
    _, rows = search_articles(p, 5000, 0)
    tx = load()
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["id", "titre", "source", "editeur", "publie_le", "collecte_le", "url", "theme", "risques", "criticite", "pertinence", "signal_faible", "resume", "methode_resume"])
    for r in rows:
        w.writerow([r["id"], r["title"], r["s_name"], r["publisher"] or "", r["published_at"] or "", r["collected_at"], r["url"], tx.theme_label(r["theme"]),
                    ",".join(db.jloads(r["risks"])), CRITICITY_LABELS[r["criticity"]], r["relevance"], r["weak_signal"], r["summary"], r["summary_method"]])
    if not STATIC:
        db.audit(user["username"], "export_csv", p)
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=veille2027-{datetime.now():%Y%m%d-%H%M}.csv"})


@app.get("/article/{aid}", response_class=HTMLResponse)
def article(request: Request, aid: int, user=Depends(user_dep)):
    a = db.q1("SELECT a.*, s.name s_name, s.category s_category, s.reliability s_rel, s.url s_url FROM articles a JOIN sources s ON s.id=a.source_id WHERE a.id=?", (aid,))
    if not a:
        raise HTTPException(404, "Publication introuvable")
    ai = db.jloads(a["ai_data"], {}) if a["ai_status"] == "done" else {}
    if isinstance(ai, dict):
        ai.pop("fulltext", None)
    related, cluster = [], None
    if a["cluster_id"]:
        cluster = db.q1("SELECT * FROM clusters WHERE id=?", (a["cluster_id"],))
        related = db.q("SELECT a.*, s.name s_name FROM articles a JOIN sources s ON s.id=a.source_id WHERE cluster_id=? AND a.id != ? ORDER BY COALESCE(published_at, collected_at)", (a["cluster_id"], aid))
    alerts_ = db.q("SELECT * FROM alerts WHERE article_id=? ORDER BY id DESC", (aid,))
    return render(request, "article.html", user, a=a, ai=ai, related=related, cluster=cluster,
                  cluster_ai=db.jloads(cluster["analysis"], {}) if cluster and cluster["analysis"] else {}, alerts=alerts_)


@app.post("/article/{aid}/reanalyser")
def reanalyze(aid: int, csrf: str = Form(""), user=Depends(require("analyst"))):
    check_csrf(user, csrf)
    db.ex("UPDATE articles SET ai_status='pending', ai_error=NULL WHERE id=?", (aid,))
    db.audit(user["username"], "reanalyse", {"article": aid})
    return RedirectResponse(f"/article/{aid}", status_code=303)


@app.get("/sujet/{cid}", response_class=HTMLResponse)
def cluster_page(request: Request, cid: int, user=Depends(user_dep)):
    c = db.q1("SELECT * FROM clusters WHERE id=?", (cid,))
    if not c:
        raise HTTPException(404)
    arts = db.q("SELECT a.*, s.name s_name FROM articles a JOIN sources s ON s.id=a.source_id WHERE cluster_id=? ORDER BY COALESCE(published_at, collected_at)", (cid,))
    return render(request, "cluster.html", user, c=c, arts=arts, ai=db.jloads(c["analysis"], {}) if c["analysis"] else {})


@app.get("/alertes", response_class=HTMLResponse)
def alerts_page(request: Request, level: str = "", kind: str = "", etat: str = "ouvertes", page: int = 1, user=Depends(user_dep)):
    where, args = [], []
    if STATIC:
        etat = "toutes"
    if level != "":
        where.append("level >= ?"); args.append(int(level))
    if kind:
        where.append("kind = ?"); args.append(kind)
    if etat == "ouvertes":
        where.append("acknowledged_at IS NULL")
    elif etat == "traitees":
        where.append("acknowledged_at IS NOT NULL")
    w = (" WHERE " + " AND ".join(where)) if where else ""
    per = ALL if STATIC else 50
    total = db.q1(f"SELECT COUNT(*) n FROM alerts{w}", args)["n"]
    rows = db.q(f"SELECT al.*, a.url art_url FROM alerts al LEFT JOIN articles a ON a.id=al.article_id{w.replace('level', 'al.level').replace('kind', 'al.kind').replace('acknowledged_at', 'al.acknowledged_at')} ORDER BY al.id DESC LIMIT ? OFFSET ?", args + [per, (max(1, page) - 1) * per])
    return render(request, "alerts.html", user, rows=rows, total=total, page=page, pages=max(1, (total + per - 1) // per),
                  level=level, kind=kind, etat=etat)


@app.post("/alertes/acquitter")
def ack(ids: str = Form(""), csrf: str = Form(""), user=Depends(require("analyst"))):
    check_csrf(user, csrf)
    id_list = [int(x) for x in ids.split(",") if x.strip().isdigit()]
    if id_list:
        db.ex(f"UPDATE alerts SET acknowledged_by=?, acknowledged_at=? WHERE id IN ({','.join('?' * len(id_list))}) AND acknowledged_at IS NULL",
              [user["username"], db.now_iso()] + id_list)
        db.audit(user["username"], "acquittement_alertes", id_list)
    return RedirectResponse("/alertes", status_code=303)


@app.get("/signaux", response_class=HTMLResponse)
def signals_page(request: Request, user=Depends(user_dep)):
    tx = load()
    clusters = db.q("SELECT * FROM clusters WHERE source_count >= 2 ORDER BY last_seen DESC LIMIT 25")
    weak = db.q("SELECT a.*, s.name s_name FROM articles a JOIN sources s ON s.id=a.source_id WHERE weak_signal=1 ORDER BY a.id DESC LIMIT 30")
    contradictions = []
    for c in db.q("SELECT id, label, analysis FROM clusters WHERE analysis IS NOT NULL ORDER BY last_seen DESC LIMIT 60"):
        an = db.jloads(c["analysis"], {})
        for ct in an.get("contradictions", []) if isinstance(an, dict) else []:
            contradictions.append({"cluster": c, "desc": ct.get("description"), "ids": ct.get("article_ids", [])})
    return render(request, "signals.html", user, spikes=signals.volume_anomalies(), emerging=signals.emerging_terms(),
                  clusters=clusters, weak=weak, risks=signals.risk_trends(weeks=12), contradictions=contradictions[:20])


@app.get("/syntheses", response_class=HTMLResponse)
def reports(request: Request, user=Depends(user_dep)):
    rows = db.q("SELECT id, period, period_start, period_end, created_at, method FROM reports ORDER BY id DESC LIMIT 100")
    return render(request, "reports.html", user, rows=rows)


@app.get("/syntheses/{rid}", response_class=HTMLResponse)
def report(request: Request, rid: int, user=Depends(user_dep)):
    r = db.q1("SELECT * FROM reports WHERE id=?", (rid,))
    if not r:
        raise HTTPException(404)
    return render(request, "report.html", user, r=r)


@app.post("/syntheses/generer")
def report_generate(period: str = Form("daily"), csrf: str = Form(""), user=Depends(require("analyst"))):
    check_csrf(user, csrf)
    rid = signals.build_report("weekly" if period == "weekly" else "daily")
    db.audit(user["username"], "synthese_generee", {"id": rid})
    return RedirectResponse(f"/syntheses/{rid}", status_code=303)


@app.get("/documents", response_class=HTMLResponse)
def documents(request: Request, page: int = 1, user=Depends(user_dep)):
    p = params_from(request)
    p["docs"] = "1"
    per = ALL if STATIC else 40
    total, rows = search_articles(p, per, (max(1, page) - 1) * per)
    return render(request, "documents.html", user, rows=rows, total=total, page=page, pages=max(1, (total + per - 1) // per), p=p,
                  qs="&".join(f"{k}={v}" for k, v in p.items() if k != "docs"))


@app.get("/documents/{aid}/fichier")
def document_file(aid: int, user=Depends(user_dep)):
    a = db.q1("SELECT local_file, title FROM articles WHERE id=?", (aid,))
    if not a or not a["local_file"]:
        raise HTTPException(404)
    path = (settings.data_dir / "documents" / a["local_file"]).resolve()
    if not str(path).startswith(str((settings.data_dir / "documents").resolve())) or not path.exists():
        raise HTTPException(404)
    safe_name = re.sub(r"[^\w\- ]", "", a["title"])[:80].strip() or "document"
    return FileResponse(path, media_type="application/pdf", filename=f"{safe_name}.pdf")


# ------------------------------------------------------------------ sources
@app.get("/sources", response_class=HTMLResponse)
def sources_page(request: Request, user=Depends(user_dep)):
    rows = db.q("SELECT s.*, (SELECT COUNT(*) FROM articles a WHERE a.source_id=s.id) n_articles FROM sources s ORDER BY s.category, s.name")
    return render(request, "sources.html", user, rows=rows, edit=None)


@app.get("/sources/{sid}/modifier", response_class=HTMLResponse)
def source_edit(request: Request, sid: int, user=Depends(require("admin"))):
    s = db.q1("SELECT * FROM sources WHERE id=?", (sid,))
    if not s:
        raise HTTPException(404)
    runs = db.q("SELECT * FROM collection_runs WHERE source_id=? ORDER BY id DESC LIMIT 20", (sid,))
    return render(request, "source_form.html", user, s=s, runs=runs)


@app.get("/sources/nouvelle", response_class=HTMLResponse)
def source_new(request: Request, user=Depends(require("admin"))):
    return render(request, "source_form.html", user, s=None, runs=[])


@app.post("/sources/enregistrer")
def source_save(
    sid: str = Form(""), key: str = Form(...), name: str = Form(...), category: str = Form("media"), type: str = Form("rss"),
    url: str = Form(...), params: str = Form("{}"), interval_seconds: int = Form(600), reliability: str = Form("B"), lang: str = Form("fr"),
    notes: str = Form(""), enabled: str = Form(""), critical: str = Form(""), keep_all: str = Form(""), allow_download: str = Form(""),
    csrf: str = Form(""), user=Depends(require("admin")),
):
    check_csrf(user, csrf)
    try:
        json.loads(params or "{}")
    except ValueError:
        raise HTTPException(400, "Paramètres JSON invalides")
    if not re.match(r"^https?://", url):
        raise HTTPException(400, "URL invalide")
    interval_seconds = max(60, interval_seconds)
    vals = (key.strip(), name.strip(), category, type, url.strip(), params or "{}", interval_seconds, 1 if enabled else 0, 1 if critical else 0,
            1 if keep_all else 0, 1 if allow_download else 0, reliability, lang, notes)
    if sid:
        db.ex("""UPDATE sources SET key=?, name=?, category=?, type=?, url=?, params=?, interval_seconds=?, enabled=?, critical=?, keep_all=?,
                 allow_download=?, reliability=?, lang=?, notes=?, etag=NULL, last_modified=NULL WHERE id=?""", vals + (int(sid),))
        db.audit(user["username"], "source_modifiee", {"id": sid, "key": key})
    else:
        db.ex("""INSERT INTO sources(key, name, category, type, url, params, interval_seconds, enabled, critical, keep_all, allow_download,
                 reliability, lang, notes, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", vals + (db.now_iso(),))
        db.audit(user["username"], "source_ajoutee", {"key": key, "url": url})
    return RedirectResponse("/sources", status_code=303)


@app.post("/sources/{sid}/action")
def source_action(sid: int, action: str = Form(...), csrf: str = Form(""), user=Depends(require("admin"))):
    check_csrf(user, csrf)
    if action == "collecter":
        db.ex("UPDATE sources SET last_check_at=NULL, etag=NULL, last_modified=NULL WHERE id=?", (sid,))
    elif action == "activer":
        db.ex("UPDATE sources SET enabled=1, consecutive_failures=0 WHERE id=?", (sid,))
    elif action == "desactiver":
        db.ex("UPDATE sources SET enabled=0 WHERE id=?", (sid,))
    elif action == "supprimer":
        db.ex("DELETE FROM sources WHERE id=?", (sid,))
    db.audit(user["username"], f"source_{action}", {"id": sid})
    return RedirectResponse("/sources", status_code=303)


# ------------------------------------------------------------------ administration
@app.get("/admin/utilisateurs", response_class=HTMLResponse)
def users_page(request: Request, msg: str = "", user=Depends(require("admin"))):
    return render(request, "users.html", user, rows=db.q("SELECT * FROM users ORDER BY username"), msg=msg)


@app.post("/admin/utilisateurs")
def users_action(action: str = Form(...), uid: str = Form(""), username: str = Form(""), email: str = Form(""), role: str = Form("reader"),
                 password: str = Form(""), csrf: str = Form(""), user=Depends(require("admin"))):
    check_csrf(user, csrf)
    if role not in auth.ROLES:
        raise HTTPException(400)
    if action == "creer":
        prob = auth.password_problem(password)
        if prob:
            return RedirectResponse(f"/admin/utilisateurs?msg={prob}", status_code=303)
        if db.q1("SELECT 1 FROM users WHERE username=?", (username.strip(),)):
            return RedirectResponse("/admin/utilisateurs?msg=Identifiant déjà utilisé.", status_code=303)
        auth.create_user(username, password, role, email)
    elif action == "role" and uid:
        if int(uid) == user["id"] and role != "admin":
            return RedirectResponse("/admin/utilisateurs?msg=Vous ne pouvez pas retirer vos propres droits d'administration.", status_code=303)
        db.ex("UPDATE users SET role=? WHERE id=?", (role, int(uid)))
    elif action in ("desactiver", "activer") and uid:
        if int(uid) == user["id"]:
            return RedirectResponse("/admin/utilisateurs?msg=Action impossible sur votre propre compte.", status_code=303)
        db.ex("UPDATE users SET active=? WHERE id=?", (1 if action == "activer" else 0, int(uid)))
        if action == "desactiver":
            db.ex("DELETE FROM sessions WHERE user_id=?", (int(uid),))
    elif action == "motdepasse" and uid:
        prob = auth.password_problem(password)
        if prob:
            return RedirectResponse(f"/admin/utilisateurs?msg={prob}", status_code=303)
        db.ex("UPDATE users SET password_hash=? WHERE id=?", (auth.hash_password(password), int(uid)))
        db.ex("DELETE FROM sessions WHERE user_id=?", (int(uid),))
    db.audit(user["username"], f"utilisateur_{action}", {"uid": uid, "username": username, "role": role})
    return RedirectResponse("/admin/utilisateurs?msg=Modification enregistrée.", status_code=303)


@app.get("/admin/regles", response_class=HTMLResponse)
def rules_page(request: Request, user=Depends(require("analyst"))):
    return render(request, "rules.html", user, rows=db.q("SELECT * FROM watch_rules ORDER BY id DESC"))


@app.post("/admin/regles")
def rules_action(action: str = Form(...), rid: str = Form(""), name: str = Form(""), query: str = Form(""), level: int = Form(2),
                 csrf: str = Form(""), user=Depends(require("analyst"))):
    check_csrf(user, csrf)
    if action == "creer" and name.strip() and query.strip():
        db.ex("INSERT INTO watch_rules(name, query, level, created_by, created_at) VALUES (?,?,?,?,?)",
              (name.strip(), query.strip(), max(0, min(3, level)), user["username"], db.now_iso()))
    elif action == "supprimer" and rid:
        db.ex("DELETE FROM watch_rules WHERE id=?", (int(rid),))
    elif action == "basculer" and rid:
        db.ex("UPDATE watch_rules SET enabled = 1 - enabled WHERE id=?", (int(rid),))
    db.audit(user["username"], f"regle_{action}", {"name": name, "query": query})
    return RedirectResponse("/admin/regles", status_code=303)


@app.get("/admin/journal", response_class=HTMLResponse)
def journal(request: Request, user=Depends(require("admin"))):
    runs = db.q("SELECT r.*, s.name s_name FROM collection_runs r JOIN sources s ON s.id=r.source_id ORDER BY r.id DESC LIMIT 200")
    audit_rows = db.q("SELECT * FROM audit_log ORDER BY id DESC LIMIT 200")
    day = datetime.now(timezone.utc).date().isoformat()
    stats = {
        "runs_24h": db.q1("SELECT COUNT(*) n, SUM(status='error') e, AVG(duration_ms) d FROM collection_runs WHERE started_at >= ?", (signals._utc(hours=24),)),
        "ai_today": db.kv_get(f"ai_calls:{day}", "0"),
        "ai_errors": db.q1("SELECT COUNT(*) n FROM articles WHERE ai_status='error'")["n"],
        "smtp_error": db.kv_get("smtp_last_error"),
        "db_size": round(settings.db_path.stat().st_size / 1e6, 1) if settings.db_path.exists() else 0,
        "backups": sorted((p.name for p in (settings.data_dir / "backups").glob("*.gz")), reverse=True)[:5],
        "latency": db.q1("""SELECT AVG((julianday(collected_at) - julianday(published_at)) * 1440) m FROM articles
                            WHERE published_at IS NOT NULL AND collected_at >= ? AND published_at <= collected_at""", (signals._utc(days=1),))["m"],
    }
    return render(request, "journal.html", user, runs=runs, audit=audit_rows, stats=stats)


@app.get("/compte", response_class=HTMLResponse)
def account(request: Request, msg: str = "", user=Depends(user_dep)):
    return render(request, "account.html", user, msg=msg, smtp=settings.smtp_configured)


@app.post("/compte")
def account_save(action: str = Form(...), email: str = Form(""), alert_email_level: int = Form(3), current: str = Form(""),
                 new: str = Form(""), csrf: str = Form(""), user=Depends(user_dep)):
    check_csrf(user, csrf)
    if action == "preferences":
        db.ex("UPDATE users SET email=?, alert_email_level=? WHERE id=?", (email.strip() or None, max(0, min(4, alert_email_level)), user["id"]))
        return RedirectResponse("/compte?msg=Préférences enregistrées.", status_code=303)
    if not auth.verify_password(current, user["password_hash"]):
        return RedirectResponse("/compte?msg=Mot de passe actuel incorrect.", status_code=303)
    prob = auth.password_problem(new)
    if prob:
        return RedirectResponse(f"/compte?msg={prob}", status_code=303)
    db.ex("UPDATE users SET password_hash=? WHERE id=?", (auth.hash_password(new), user["id"]))
    db.audit(user["username"], "mot_de_passe_modifie")
    return RedirectResponse("/compte?msg=Mot de passe modifié.", status_code=303)


# ------------------------------------------------------------------ API
@app.get("/api/health")
def health():
    hb = db.kv_get("worker_heartbeat")
    age = int((datetime.now(timezone.utc) - datetime.fromisoformat(hb)).total_seconds()) if hb else None
    ok = age is not None and age < settings.heartbeat_max_s
    return JSONResponse({"status": "ok" if ok else "degraded", "worker_heartbeat_age_s": age}, status_code=200 if ok else 503)


@app.get("/api/timeseries")
def api_timeseries(days: int = 30, user=Depends(user_dep)):
    return signals.timeseries(max(7, min(365, days)))


@app.get("/api/articles")
def api_articles(request: Request, limit: int = 50, offset: int = 0, user=Depends(user_dep)):
    p = params_from(request)
    if request.query_params.get("since_id"):
        p["since_id"] = request.query_params["since_id"]
    total, rows = search_articles(p, max(1, min(200, limit)), max(0, offset))
    tx = load()
    return {"total": total, "items": [{
        "id": r["id"], "title": r["title"], "url": r["url"], "source": r["s_name"], "publisher": r["publisher"],
        "published_at": r["published_at"], "collected_at": r["collected_at"], "summary": r["summary"], "summary_method": r["summary_method"],
        "theme": r["theme"], "theme_label": tx.theme_label(r["theme"]), "risks": db.jloads(r["risks"]), "keywords": db.jloads(r["keywords"]),
        "relevance": r["relevance"], "criticity": r["criticity"], "criticity_label": CRITICITY_LABELS[r["criticity"]], "weak_signal": bool(r["weak_signal"]),
    } for r in rows]}


@app.get("/api/stream")
async def stream(request: Request, user=Depends(user_dep)):
    """Server-Sent Events : notifie l'interface des nouvelles publications et alertes."""
    async def gen():
        last_a = db.q1("SELECT MAX(id) m FROM articles")["m"] or 0
        last_al = db.q1("SELECT MAX(id) m FROM alerts")["m"] or 0
        yield "retry: 5000\n\n"
        ticks = 0
        while True:
            if await request.is_disconnected():
                break
            await asyncio.sleep(5)
            ticks += 1
            a = db.q1("SELECT MAX(id) m FROM articles")["m"] or 0
            al = db.q1("SELECT MAX(id) m FROM alerts")["m"] or 0
            if a > last_a or al > last_al:
                new_alerts = db.q("SELECT id, level, kind, title FROM alerts WHERE id > ? ORDER BY id", (last_al,))
                payload = {"new_articles": a - last_a, "max_article_id": a, "alerts": [dict(x) for x in new_alerts][-5:]}
                last_a, last_al = a, al
                yield f"event: update\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            elif ticks % 6 == 0:
                yield ": keepalive\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
