"""Export a CARL chat as Markdown or as a branded PDF."""
from __future__ import annotations

import base64
import io
import json
import re
import textwrap
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

PLATFORM = "ConstellaSim"
TAGLINE = "Constellation Simulator \u00b7 CARL, Constellation AI Reasoning Layer"
SITE = "constellasim.com"
INDIGO = "#4f46e5"

# Same mark as the login page: indigo tile, orbit ring, tilted orbit, body.
LOGO_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 40 40">'
    f'<rect width="40" height="40" rx="10" fill="{INDIGO}"/>'
    '<g fill="none" stroke="#fff" stroke-width="1.8">'
    '<circle cx="20" cy="20" r="12" opacity=".45"/>'
    '<ellipse cx="20" cy="20" rx="14" ry="5.5" transform="rotate(-30 20 20)"/></g>'
    '<circle cx="20" cy="20" r="3.5" fill="#fff"/></svg>'
)


def export_filename(chat: dict, ext: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (chat.get("name") or "chat").lower()).strip("-")[:40]
    return f"carl-{slug or 'chat'}-{str(chat.get('id', ''))[:8]}.{ext}"


def _when(iso: str | None) -> str:
    try:
        return datetime.fromisoformat(iso).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except (TypeError, ValueError):
        return ""


def _messages(chat: dict) -> list[dict]:
    return [m for m in chat.get("messages", []) if m.get("role") in ("user", "assistant")]


def _tool_line(tool: dict) -> str:
    args = tool.get("arguments") or ""
    try:
        args = json.dumps(json.loads(args), ensure_ascii=False)
    except (ValueError, TypeError):
        pass
    return f"{tool.get('name', '?')} {args}".strip()


def chat_to_markdown(chat: dict, user: str) -> str:
    logo = base64.b64encode(LOGO_SVG.encode()).decode()
    out = [
        f"![{PLATFORM} logo](data:image/svg+xml;base64,{logo})", "",
        f"# {PLATFORM}", f"*{TAGLINE}*", "",
        f"**Chat:** {chat.get('name', 'Chat')}  ",
        f"**User:** {user}  ",
        f"**Started:** {_when(chat.get('created_at'))}  ",
        f"**Exported:** {_when(datetime.now(timezone.utc).isoformat())}", "",
    ]
    for m in _messages(chat):
        who = user if m["role"] == "user" else "CARL"
        stamp = _when(m.get("ts"))
        out += ["---", "", f"## {who}" + (f" \u2014 {stamp}" if stamp else ""), ""]
        for t in m.get("tools", []):
            out.append(f"> Tool: `{_tool_line(t)}`")
        if m.get("tools"):
            out.append("")
        out += [m.get("content") or "", ""]
    out += ["---", f"*{PLATFORM} \u00b7 {SITE}*", ""]
    return "\n".join(out)


# ── PDF ─────────────────────────────────────────────────────────────────────

def _fonts() -> tuple[str, str, str]:
    """Register DejaVu (ships with matplotlib) so Greek/maths symbols render."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    try:
        import matplotlib
        base = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
        for name, file in (("DV", "DejaVuSans"), ("DV-B", "DejaVuSans-Bold"),
                           ("DV-I", "DejaVuSans-Oblique"), ("DV-BI", "DejaVuSans-BoldOblique"),
                           ("DVM", "DejaVuSansMono")):
            pdfmetrics.registerFont(TTFont(name, str(base / f"{file}.ttf")))
        pdfmetrics.registerFontFamily("DV", normal="DV", bold="DV-B", italic="DV-I", boldItalic="DV-BI")
        return "DV", "DV-B", "DVM"
    except Exception:
        return "Helvetica", "Helvetica-Bold", "Courier"


def _clean(text: str) -> str:
    # Emoji have no glyph in the embedded fonts; drop them instead of printing boxes.
    return re.sub("[\U00010000-\U0010ffff\ufe0f\u2705\u274c]", "", text)


def _inline(text: str, mono: str) -> str:
    codes: list[str] = []

    def stash(m: re.Match) -> str:
        codes.append(m.group(1))
        return f"\x00{len(codes) - 1}\x00"

    text = escape(re.sub(r"`([^`]+)`", stash, _clean(text)))
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?![*\w])", r"<i>\1</i>", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" color="#4f46e5">\1</a>', text)
    return re.sub("\x00(\\d+)\x00", lambda m: f'<font face="{mono}">{escape(codes[int(m[1])])}</font>', text)


def _markdown_flowables(text: str, st: dict, width: float) -> list:
    from reportlab.lib import colors
    from reportlab.platypus import HRFlowable, Paragraph, Preformatted, Spacer, Table, TableStyle

    mono = st["code"].fontName
    lines = (text or "").split("\n")
    flow: list = []
    i = 0

    def para(raw: str, style, **kw):
        try:
            return Paragraph(_inline(raw, mono), style, **kw)
        except ValueError:          # unbalanced markup: fall back to plain text
            return Paragraph(escape(_clean(raw)), style, **kw)

    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s.startswith("```"):
            block = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.extend(textwrap.wrap(_clean(lines[i]), 88, replace_whitespace=False,
                                           drop_whitespace=False) or [""])
                i += 1
            flow.append(Preformatted("\n".join(block), st["code"]))
        elif s.startswith("|") and s.endswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c or "-") for c in cells):
                    rows.append(cells)
                i += 1
            i -= 1
            if rows:
                ncol = max(len(r) for r in rows)
                data = [[para(c, st["cell"]) for c in r + [""] * (ncol - len(r))] for r in rows]
                table = Table(data, colWidths=[width / ncol] * ncol, repeatRows=1)
                table.setStyle(TableStyle([
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c7c9d9")),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8e7fb")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]))
                flow += [table, Spacer(1, 6)]
        elif re.match(r"#{1,6}\s", s):
            flow.append(para(s.lstrip("#").strip(), st["h"]))
        elif re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", s):
            flow.append(HRFlowable(width="100%", thickness=0.4, color=colors.HexColor("#d5d6e0")))
        elif m := re.match(r"(\s*)([-*+]|\d+[.)])\s+(.*)", line):
            bullet = m[2] if m[2][0].isdigit() else "\u2022"
            style = st["li2"] if len(m[1]) >= 2 else st["li"]
            flow.append(para(m[3], style, bulletText=bullet))
        elif s.startswith(">"):
            flow.append(para(s.lstrip("> "), st["quote"]))
        elif s:
            flow.append(para(s, st["body"]))
        else:
            flow.append(Spacer(1, 4))
        i += 1
    return flow


def _draw_logo(c, x: float, y: float, size: float) -> None:
    from reportlab.lib import colors
    k = size / 40.0
    c.saveState()
    c.translate(x, y)
    c.scale(k, k)
    c.setFillColor(colors.HexColor(INDIGO))
    c.roundRect(0, 0, 40, 40, 10, stroke=0, fill=1)
    c.setStrokeColor(colors.white)
    c.setLineWidth(1.8)
    c.circle(20, 20, 12, stroke=1, fill=0)
    c.translate(20, 20)
    c.rotate(30)
    c.ellipse(-14, -5.5, 14, 5.5, stroke=1, fill=0)
    c.setFillColor(colors.white)
    c.circle(0, 0, 3.5, stroke=0, fill=1)
    c.restoreState()


def chat_to_pdf(chat: dict, user: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    font, bold, mono = _fonts()
    body = ParagraphStyle("body", fontName=font, fontSize=9.5, leading=14, spaceAfter=3)
    st = {
        "body": body,
        "title": ParagraphStyle("title", parent=body, fontName=bold, fontSize=16, leading=21),
        "meta": ParagraphStyle("meta", parent=body, fontSize=8.5, textColor=colors.HexColor("#6b7280")),
        "who": ParagraphStyle("who", parent=body, fontName=bold, fontSize=10, spaceBefore=12,
                              spaceAfter=5, borderPadding=(4, 6, 4, 6), keepWithNext=1),
        "h": ParagraphStyle("h", parent=body, fontName=bold, fontSize=11, spaceBefore=7, keepWithNext=1),
        "li": ParagraphStyle("li", parent=body, leftIndent=14, bulletIndent=3, bulletFontName=font),
        "li2": ParagraphStyle("li2", parent=body, leftIndent=28, bulletIndent=17, bulletFontName=font),
        "quote": ParagraphStyle("quote", parent=body, leftIndent=12, textColor=colors.HexColor("#4b5563")),
        "code": ParagraphStyle("code", parent=body, fontName=mono, fontSize=8, leading=10.5,
                               backColor=colors.HexColor("#f3f4f6"), borderPadding=5,
                               spaceBefore=6, spaceAfter=9),
        "cell": ParagraphStyle("cell", parent=body, fontSize=8, leading=10.5, spaceAfter=0),
        "tool": ParagraphStyle("tool", parent=body, fontName=mono, fontSize=7.5, leading=10,
                               textColor=colors.HexColor("#6b7280")),
    }
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=30 * mm, bottomMargin=18 * mm,
                            title=f"{PLATFORM} - {chat.get('name', 'CARL chat')}", author=PLATFORM)

    def page(c, d) -> None:
        w, h = A4
        _draw_logo(c, 18 * mm, h - 21 * mm, 11 * mm)
        c.setFont(bold, 13)
        c.setFillColor(colors.HexColor("#111827"))
        c.drawString(32 * mm, h - 15 * mm, PLATFORM)
        c.setFont(font, 7.5)
        c.setFillColor(colors.HexColor("#6b7280"))
        c.drawString(32 * mm, h - 19.5 * mm, TAGLINE)
        c.setStrokeColor(colors.HexColor(INDIGO))
        c.setLineWidth(1.2)
        c.line(18 * mm, h - 24 * mm, w - 18 * mm, h - 24 * mm)
        c.setFont(font, 7.5)
        c.drawString(18 * mm, 10 * mm, SITE)
        c.drawRightString(w - 18 * mm, 10 * mm, f"Page {d.page}")

    story: list = [
        Paragraph(escape(_clean(chat.get("name") or "CARL chat")), st["title"]),
        Paragraph(escape(f"User: {user}  |  Started: {_when(chat.get('created_at'))}  |  "
                         f"Exported: {_when(datetime.now(timezone.utc).isoformat())}"), st["meta"]),
        Spacer(1, 6),
    ]
    for m in _messages(chat):
        mine = m["role"] == "user"
        who = user if mine else "CARL"
        stamp = _when(m.get("ts"))
        head = ParagraphStyle("who_x", parent=st["who"],
                              backColor=colors.HexColor("#e6f4ee" if mine else "#e8e7fb"))
        story.append(Paragraph(escape(who + (f"  -  {stamp}" if stamp else "")), head))
        for t in m.get("tools", []):
            story.append(Paragraph(escape("Tool: " + _clean(_tool_line(t))[:600]), st["tool"]))
        story += _markdown_flowables(m.get("content") or "", st, doc.width)

    doc.build(story, onFirstPage=page, onLaterPages=page)
    return buf.getvalue()
