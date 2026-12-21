"""Rendu Markdown minimal et sûr (HTML échappé) pour les synthèses, et utilitaires d'affichage."""
from __future__ import annotations

import html
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from markupsafe import Markup

from .config import settings

TZ = ZoneInfo(settings.timezone)


def fmt_dt(iso: str | None, with_time: bool = True) -> str:
    if not iso:
        return "non communiquée"
    try:
        d = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    if d.tzinfo is None:
        d = d.replace(tzinfo=ZoneInfo("UTC"))
    d = d.astimezone(TZ)
    return d.strftime("%d/%m/%Y %H:%M") if with_time else d.strftime("%d/%m/%Y")


def ago(iso: str | None) -> str:
    if not iso:
        return "jamais"
    d = datetime.fromisoformat(iso)
    if d.tzinfo is None:
        d = d.replace(tzinfo=ZoneInfo("UTC"))
    s = int((datetime.now(ZoneInfo("UTC")) - d).total_seconds())
    if s < 60:
        return f"il y a {s} s"
    if s < 3600:
        return f"il y a {s // 60} min"
    if s < 86400:
        return f"il y a {s // 3600} h"
    return f"il y a {s // 86400} j"


def _inline(s: str) -> str:
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])_(.+?)_(?![\w])", r"<em>\1</em>", s)
    s = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"\[#(\d+)\]", r'<a class="ref" href="/article/\1">[#\1]</a>', s)
    s = re.sub(r"(?<![\w/\[])#(\d{1,7})\b", r'<a class="ref" href="/article/\1">#\1</a>', s)
    return s


def markdown(md: str) -> Markup:
    out: list[str] = []
    lines = html.escape(md or "").splitlines()
    i, in_list = 0, False
    while i < len(lines):
        ln = lines[i].rstrip()
        if ln.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s\-|:]+\|$", lines[i + 1].strip()):
            if in_list:
                out.append("</ul>"); in_list = False
            head = [c.strip() for c in ln.strip("|").split("|")]
            out.append("<table class='tbl'><thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in head) + "</tr></thead><tbody>")
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in cells) + "</tr>")
                i += 1
            out.append("</tbody></table>")
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", ln)
        if m:
            if in_list:
                out.append("</ul>"); in_list = False
            lvl = min(4, len(m.group(1)) + 1)
            out.append(f"<h{lvl}>{_inline(m.group(2))}</h{lvl}>")
        elif re.match(r"^\s*[-*]\s+", ln):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{_inline(re.sub(r'^\s*[-*]\s+', '', ln))}</li>")
        elif not ln.strip():
            if in_list:
                out.append("</ul>"); in_list = False
        else:
            if in_list:
                out.append("</ul>"); in_list = False
            out.append(f"<p>{_inline(ln)}</p>")
        i += 1
    if in_list:
        out.append("</ul>")
    return Markup("\n".join(out))


def sparkline(values: list[int], w: int = 120, h: int = 28) -> Markup:
    if not values:
        return Markup("")
    mx = max(values) or 1
    step = w / max(1, len(values) - 1)
    pts = " ".join(f"{i * step:.1f},{h - 2 - (v / mx) * (h - 4):.1f}" for i, v in enumerate(values))
    return Markup(f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}" aria-hidden="true"><polyline points="{pts}" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>')
