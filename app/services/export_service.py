"""
export_service.py — NLP AI Comic Book PDF, HTML, Markdown export.
FIXED: Windows-compatible absolute paths using os.path.abspath.
Signatures: export_to_pdf / export_to_html / export_to_markdown
"""

import os
import base64
import io
import re
from datetime import datetime

# ── Use absolute path so Windows doesn't mix slashes ──────────────────────────
EXPORT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "app", "exports"))
os.makedirs(EXPORT_DIR, exist_ok=True)


def _safe(s: str) -> str:
    """Safe filename from any string."""
    clean = re.sub(r'[\\/*?:"<>|]', '_', str(s))
    clean = "".join(c if c.isalnum() or c in "-_ " else "_" for c in clean)
    return clean[:38].strip("_").strip() or "story"


def _abspath(fname: str) -> str:
    """Return guaranteed absolute path for export file."""
    return os.path.abspath(os.path.join(EXPORT_DIR, fname))


# ═══════════════════════════════════════════════════════════════════════════════
#  PDF — NLP AI Comic Book, dark theme, one panel per page
# ═══════════════════════════════════════════════════════════════════════════════


def export_to_pdf(story: dict, filename: str | None = None) -> str | None:
    """
    Clean black-on-white PDF — readable in any viewer.
    Images stay full colour. Text and backgrounds are pure white/black/grey.
    Returns absolute file path or None on failure.
    """
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import cm, mm
        from reportlab.lib import colors
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY, TA_RIGHT
        from reportlab.platypus import (
            BaseDocTemplate, PageTemplate, Frame,
            Paragraph, Spacer, Image as RLImage,
            HRFlowable, KeepTogether, PageBreak, Table, TableStyle,
        )
    except ImportError:
        print("[PDF] ERROR: reportlab not installed. Run: pip install reportlab==4.2.2")
        return None

    try:
        # ── Story data ────────────────────────────────────────────────────────
        title   = story.get("title",       "Untitled Story")
        panels  = story.get("panels",      [])
        style   = story.get("style",       "").capitalize()
        tone    = story.get("tone",        "").capitalize()
        prompt  = story.get("user_prompt", "")
        n       = len(panels)

        # ── Output file ───────────────────────────────────────────────────────
        ts    = datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = filename or f"{_safe(title)}_{ts}.pdf"
        path  = _abspath(fname)
        print(f"[PDF] Writing to: {path}")

        # ── Clean B&W colour palette ──────────────────────────────────────────
        BLACK   = colors.HexColor("#111111")
        DARK    = colors.HexColor("#222222")
        MID     = colors.HexColor("#444444")
        GREY    = colors.HexColor("#666666")
        LTGREY  = colors.HexColor("#aaaaaa")
        RULE    = colors.HexColor("#cccccc")
        BGLIGHT = colors.HexColor("#f5f5f5")
        BGPANEL = colors.HexColor("#fafafa")
        WHITE   = colors.white

        # Mood accent colours — ONLY used for the thin left bar, kept subtle
        MOOD_HEX = {
            "epic":        "#5b21b6",
            "tense":       "#b91c1c",
            "somber":      "#475569",
            "joyful":      "#15803d",
            "mysterious":  "#0e7490",
            "romantic":    "#be185d",
            "terrifying":  "#991b1b",
            "hopeful":     "#b45309",
            "furious":     "#c2410c",
            "melancholic": "#6d28d9",
        }

        # ── Page dimensions ───────────────────────────────────────────────────
        W, H  = A4                    # 595.27 × 841.89 pt
        ML    = 2.0 * cm
        MR    = 1.8 * cm
        MT    = 1.6 * cm
        MB    = 1.4 * cm
        FH    = 10 * mm               # footer zone
        AW    = W - ML - MR           # usable width

        # ── Page backgrounds ──────────────────────────────────────────────────
        def _draw_cover(canv, doc):
            canv.saveState()
            # Pure white background
            canv.setFillColor(WHITE)
            canv.rect(0, 0, W, H, fill=1, stroke=0)
            # Top accent bar — solid black
            canv.setFillColor(BLACK)
            canv.rect(0, H - 10*mm, W, 10*mm, fill=1, stroke=0)
            # Bottom thin rule
            canv.setFillColor(RULE)
            canv.rect(0, 0, W, 1.5*mm, fill=1, stroke=0)
            # Left decorative column
            canv.setFillColor(BGLIGHT)
            canv.rect(0, 0, 8*mm, H - 10*mm, fill=1, stroke=0)
            canv.setFillColor(RULE)
            canv.rect(8*mm, 0, 0.5, H - 10*mm, fill=1, stroke=0)
            # NLP label inside top bar
            canv.setFillColor(WHITE)
            canv.setFont("Helvetica-Bold", 8)
            canv.drawString(ML, H - 6.5*mm, "NLP  ·  LLM  ·  GENERATIVE AI  ·  COMIC STORY")
            canv.restoreState()

        def _draw_panel_page(canv, doc):
            canv.saveState()
            # White background
            canv.setFillColor(WHITE)
            canv.rect(0, 0, W, H, fill=1, stroke=0)
            # Very light grey content area background
            canv.setFillColor(BGPANEL)
            canv.rect(ML - 4, MB + FH, AW + 8, H - MT - MB - FH, fill=1, stroke=0)
            # Top thin rule
            canv.setFillColor(BLACK)
            canv.rect(0, H - 1.5*mm, W, 1.5*mm, fill=1, stroke=0)
            # Footer rule + text
            canv.setStrokeColor(RULE)
            canv.setLineWidth(0.5)
            canv.line(ML, FH + 2*mm, W - MR, FH + 2*mm)
            canv.setFillColor(GREY)
            canv.setFont("Helvetica", 7)
            short = (title[:60] + "…") if len(title) > 60 else title
            canv.drawString(ML, 4*mm, short)
            canv.drawRightString(W - MR, 4*mm, f"Page {doc.page}  ·  {n} Panels  ·  NLP Comic AI")
            canv.restoreState()

        # ── Paragraph styles — all black on white ─────────────────────────────
        def S(name, **kw):
            base = dict(fontName="Helvetica", fontSize=11,
                        textColor=BLACK, leading=16, spaceAfter=3)
            base.update(kw)
            return ParagraphStyle(name, **base)

        sty = {
            # ── Cover styles ──────────────────────────────────────────────────
            "cov_top":    S("ctop", fontSize=9, textColor=WHITE,
                            fontName="Helvetica-Bold", alignment=TA_CENTER,
                            letterSpacing=2, leading=11),
            "cov_eyebrow":S("ceye", fontSize=10, textColor=MID,
                            fontName="Helvetica-Bold", alignment=TA_CENTER,
                            letterSpacing=3, leading=13),
            "cov_title":  S("cti",  fontSize=30, textColor=BLACK,
                            fontName="Helvetica-Bold", leading=36,
                            alignment=TA_CENTER, spaceAfter=6),
            "cov_sub":    S("csu",  fontSize=13, textColor=MID,
                            alignment=TA_CENTER, leading=18),
            "cov_meta":   S("cme",  fontSize=9,  textColor=GREY,
                            alignment=TA_CENTER, leading=13),
            "cov_prompt": S("cpr",  fontSize=11, textColor=DARK,
                            fontName="Helvetica-Oblique",
                            alignment=TA_CENTER, leading=18,
                            leftIndent=30, rightIndent=30),
            "cov_brand":  S("cbr",  fontSize=9,  textColor=GREY,
                            fontName="Helvetica-BoldOblique",
                            alignment=TA_CENTER, leading=13),

            # ── Panel page styles ─────────────────────────────────────────────
            "pnum":    S("pnu", fontSize=7.5, textColor=GREY,
                         fontName="Helvetica-Bold", leading=10, letterSpacing=2),
            "sfx":     S("sfx", fontSize=20, textColor=BLACK,
                         fontName="Helvetica-Bold", leading=22,
                         alignment=TA_RIGHT, spaceAfter=0),
            "cap":     S("cap", fontSize=10, textColor=MID,
                         fontName="Helvetica-Oblique", leading=14,
                         alignment=TA_CENTER, spaceAfter=2),
            "ptitle":  S("ptt", fontSize=20, textColor=BLACK,
                         fontName="Helvetica-Bold", leading=24, spaceAfter=3),
            "mood":    S("moo", fontSize=8, textColor=GREY,
                         fontName="Helvetica-Bold", leading=10,
                         letterSpacing=2, spaceAfter=5),
            "story":   S("sto", fontSize=11.5, textColor=DARK,
                         leading=19, alignment=TA_JUSTIFY,
                         spaceAfter=5, firstLineIndent=14),
            "dlg":     S("dlg", fontSize=11.5, textColor=BLACK,
                         fontName="Helvetica-BoldOblique", leading=18,
                         leftIndent=16, rightIndent=16, spaceAfter=3),
            "query":   S("qry", fontSize=7, textColor=LTGREY,
                         fontName="Helvetica-Oblique", leading=9,
                         alignment=TA_RIGHT),
        }

        # ── Frames ────────────────────────────────────────────────────────────
        cover_frame = Frame(0, 0, W, H,
                            leftPadding=0, rightPadding=0,
                            topPadding=0, bottomPadding=0)
        panel_frame = Frame(ML, MB + FH + 2*mm,
                            AW, H - MT - MB - FH - 4*mm,
                            leftPadding=0, rightPadding=0,
                            topPadding=0, bottomPadding=0)

        doc = BaseDocTemplate(
            path, pagesize=A4,
            leftMargin=ML, rightMargin=MR,
            topMargin=MT,  bottomMargin=MB,
        )
        doc.addPageTemplates([
            PageTemplate(id="cover", frames=[cover_frame], onPage=_draw_cover),
            PageTemplate(id="panel", frames=[panel_frame], onPage=_draw_panel_page),
        ])

        flow = []

        # ════════════════════════════════════════════════════
        #  COVER PAGE
        # ════════════════════════════════════════════════════
        flow.append(Spacer(1, H * 0.16))
        flow.append(Paragraph("AI  ·  NLP  ·  GRAPHIC NOVEL", sty["cov_eyebrow"]))
        flow.append(Spacer(1, 10 * mm))
        flow.append(Paragraph(title.upper(), sty["cov_title"]))
        flow.append(Spacer(1, 5 * mm))
        flow.append(HRFlowable(width="50%", thickness=1.5,
                               color=BLACK, hAlign="CENTER"))
        flow.append(Spacer(1, 5 * mm))
        flow.append(Paragraph(f"{style}  ·  {tone} Tone", sty["cov_sub"]))
        flow.append(Spacer(1, 3 * mm))
        flow.append(Paragraph(
            f"{n} Panels  ·  Groq LLaMA 3.3-70B  ·  NLP Story Generation  ·  {datetime.now():%B %d, %Y}",
            sty["cov_meta"],
        ))
        if prompt:
            flow.append(Spacer(1, 10 * mm))
            flow.append(HRFlowable(width="70%", thickness=0.5,
                                   color=RULE, hAlign="CENTER"))
            flow.append(Spacer(1, 5 * mm))
            short = (prompt[:280] + "…") if len(prompt) > 280 else prompt
            flow.append(Paragraph(f'"{short}"', sty["cov_prompt"]))
            flow.append(Spacer(1, 5 * mm))
            flow.append(HRFlowable(width="70%", thickness=0.5,
                                   color=RULE, hAlign="CENTER"))
        flow.append(Spacer(1, 12 * mm))
        flow.append(Paragraph(
            f"Generated by NLP Comic AI Studio  ·  Powered by Groq LLaMA 3.3-70B",
            sty["cov_brand"],
        ))
        flow.append(PageBreak())

        # ════════════════════════════════════════════════════
        #  ONE PAGE PER PANEL
        # ════════════════════════════════════════════════════
        for p in panels:
            pnum   = p.get("panel",              "?")
            ptitle = p.get("title",              f"Panel {pnum}")
            pstory = p.get("story",              "")
            pcap   = p.get("caption",            "")
            pdlg   = p.get("dialogue",           "")
            pmood  = p.get("mood",               "")
            psfx   = p.get("sound_effect",       "")
            ptype  = p.get("panel_type",         "wide")
            pquery = p.get("image_search_query", "")
            imgd   = p.get("image_url",          "")
            mood_c = colors.HexColor(MOOD_HEX.get(pmood, "#444444"))

            elems = []

            # ── Header row: panel number + SFX ───────────────
            sfx_cell = Paragraph(psfx, sty["sfx"]) if psfx else Spacer(1, 1)
            hdr_tbl  = Table(
                [[Paragraph(f"PANEL  {pnum}  ·  {style.upper()}  ·  {pmood.upper() if pmood else ''}", sty["pnum"]),
                  sfx_cell]],
                colWidths=[AW * 0.70, AW * 0.30],
            )
            hdr_tbl.setStyle(TableStyle([
                ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
                ("LEFTPADDING",   (0,0),(-1,-1), 0),
                ("RIGHTPADDING",  (0,0),(-1,-1), 0),
                ("TOPPADDING",    (0,0),(-1,-1), 0),
                ("BOTTOMPADDING", (0,0),(-1,-1), 2),
            ]))
            elems.append(hdr_tbl)

            # ── Mood colour accent rule (thin — the only colour on the page) ──
            elems.append(HRFlowable(width="100%", thickness=2.5,
                                    color=mood_c, hAlign="LEFT"))
            elems.append(Spacer(1, 4 * mm))

            # ── IMAGE — full colour, centred ──────────────────
            img_placed = False
            if imgd and imgd.startswith("data:image"):
                try:
                    raw = base64.b64decode(imgd.split(",", 1)[1])
                    buf = io.BytesIO(raw)
                    if ptype == "wide":
                        iw = AW * 0.94
                        ih = iw * 0.42
                    elif ptype == "portrait":
                        iw = AW * 0.55
                        ih = iw * 0.75
                    else:
                        iw = AW * 0.65
                        ih = iw * 0.65
                    ri = RLImage(buf, width=iw, height=ih)
                    ri.hAlign = "CENTER"
                    # Thin border around image
                    img_tbl = Table([[ri]], colWidths=[AW])
                    img_tbl.setStyle(TableStyle([
                        ("BOX",           (0,0),(0,0), 0.5, RULE),
                        ("TOPPADDING",    (0,0),(0,0), 0),
                        ("BOTTOMPADDING", (0,0),(0,0), 0),
                        ("LEFTPADDING",   (0,0),(0,0), 0),
                        ("RIGHTPADDING",  (0,0),(0,0), 0),
                    ]))
                    elems.append(img_tbl)
                    img_placed = True
                except Exception as e:
                    print(f"[PDF] img error panel {pnum}: {e}")

            if not img_placed:
                ph_tbl = Table(
                    [[Paragraph(f"Image not available  ·  {pquery}", S("ph",
                       fontSize=9, textColor=GREY, alignment=TA_CENTER, leading=13))]],
                    colWidths=[AW],
                )
                ph_tbl.setStyle(TableStyle([
                    ("BACKGROUND",    (0,0),(0,0), BGLIGHT),
                    ("BOX",           (0,0),(0,0), 0.5, RULE),
                    ("TOPPADDING",    (0,0),(0,0), 24),
                    ("BOTTOMPADDING", (0,0),(0,0), 24),
                ]))
                elems.append(ph_tbl)

            elems.append(Spacer(1, 5 * mm))

            # ── Caption (italic, centred, between thin rules) ─
            if pcap:
                elems.append(HRFlowable(width="90%", thickness=0.5,
                                        color=RULE, hAlign="CENTER"))
                elems.append(Spacer(1, 2 * mm))
                elems.append(Paragraph(f"{ pcap }", sty["cap"]))
                elems.append(Spacer(1, 2 * mm))
                elems.append(HRFlowable(width="90%", thickness=0.5,
                                        color=RULE, hAlign="CENTER"))
                elems.append(Spacer(1, 4 * mm))

            # ── Panel title ───────────────────────────────────
            elems.append(Paragraph(ptitle, sty["ptitle"]))

            # ── Mood label ────────────────────────────────────
            if pmood:
                elems.append(Paragraph(
                    f"▸  {pmood.upper()}",
                    ParagraphStyle("moodlbl", parent=sty["mood"], textColor=mood_c),
                ))
            elems.append(Spacer(1, 3 * mm))

            # ── Story text — 3 sentences per paragraph ────────
            if pstory:
                sents  = re.split(r'(?<=[.!?…])\s+', pstory.strip())
                sents  = [s.strip() for s in sents if s.strip()]
                buf2, chunks = [], []
                for s in sents:
                    buf2.append(s)
                    if len(buf2) == 3:
                        chunks.append(" ".join(buf2)); buf2 = []
                if buf2:
                    chunks.append(" ".join(buf2))
                for chunk in chunks:
                    elems.append(Paragraph(chunk, sty["story"]))

            # ── Dialogue ─────────────────────────────────────
            if pdlg:
                elems.append(Spacer(1, 4 * mm))
                # Light grey inset box for dialogue
                dlg_tbl = Table(
                    [[Paragraph(f'"{pdlg}"', sty["dlg"])]],
                    colWidths=[AW - 16],
                )
                dlg_tbl.setStyle(TableStyle([
                    ("BACKGROUND",    (0,0),(0,0), BGLIGHT),
                    ("LEFTPADDING",   (0,0),(0,0), 14),
                    ("RIGHTPADDING",  (0,0),(0,0), 14),
                    ("TOPPADDING",    (0,0),(0,0), 10),
                    ("BOTTOMPADDING", (0,0),(0,0), 10),
                    ("BOX",           (0,0),(0,0), 0.5, RULE),
                    ("LINEBEFORE",    (0,0),(0,0), 3,   mood_c),
                ]))
                elems.append(dlg_tbl)

            # ── Image search watermark ────────────────────────
            if pquery:
                elems.append(Spacer(1, 5 * mm))
                elems.append(HRFlowable(width="100%", thickness=0.3,
                                        color=RULE, hAlign="LEFT"))
                elems.append(Paragraph(f"Image query: {pquery}", sty["query"]))

            elems.append(Spacer(1, 3 * mm))

            # Keep header+image together, flow text normally
            flow.append(KeepTogether(elems[:6]))
            flow.extend(elems[6:])
            flow.append(PageBreak())

        doc.build(flow)
        print(f"[PDF] ✓ Written: {path}")
        return path

    except Exception as exc:
        import traceback
        print(f"[PDF ERROR] {exc}")
        traceback.print_exc()
        return None



def export_to_markdown(story: dict, filename: str | None = None) -> str:
    title  = story.get("title",   "Story")
    panels = story.get("panels",  [])
    ts     = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname  = filename or f"{_safe(title)}_{ts}.md"
    path   = _abspath(fname)

    lines = [
        f"# {title}", "",
        f"**Style:** {story.get('style','')}  |  **Tone:** {story.get('tone','')}",
        "", "---", "",
    ]
    for p in panels:
        lines += [
            f"## Panel {p.get('panel','?')}: {p.get('title','')}",
            "",
            f"> *{p['caption']}*" if p.get("caption") else "",
            f"**Mood:** {p.get('mood','').upper()}" if p.get("mood") else "",
            "",
            p.get("story", ""),
            "",
            f"**{p['dialogue']}**" if p.get("dialogue") else "",
            f"*SFX: {p['sound_effect']}*" if p.get("sound_effect") else "",
            "",
            f"*Search: {p.get('image_search_query','')}*",
            "", "---", "",
        ]
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return path


# ═══════════════════════════════════════════════════════════════════════════════
#  HTML
# ═══════════════════════════════════════════════════════════════════════════════

def export_to_html(story: dict, filename: str | None = None) -> str:
    title  = story.get("title",  "Story")
    panels = story.get("panels", [])
    style  = story.get("style",  "")
    tone   = story.get("tone",   "")
    ts     = datetime.now().strftime("%Y%m%d_%H%M%S")
    fname  = filename or f"{_safe(title)}_{ts}.html"
    path   = _abspath(fname)

    MOOD_C = {
        "epic":"#7c3aed","tense":"#ef4444","somber":"#64748b",
        "joyful":"#22c55e","mysterious":"#06b6d4","romantic":"#ec4899",
        "terrifying":"#dc2626","hopeful":"#f59e0b","furious":"#f97316",
        "melancholic":"#8b5cf6",
    }
    ph = ""
    for p in panels:
        mc  = MOOD_C.get(p.get("mood",""), "#7c3aed")
        img = (f'<img src="{p["image_url"]}" class="pi" onclick="lb(this.src)" alt="">'
               if p.get("image_url") else '<div class="pi-ph">📷 Image unavailable</div>')
        cap = f'<div class="cap">[ {p["caption"]} ]</div>' if p.get("caption") else ""
        dlg = f'<div class="dlg">{p["dialogue"]}</div>'    if p.get("dialogue") else ""
        sfx = f'<span class="sfx">{p["sound_effect"]}</span>' if p.get("sound_effect") else ""
        ph += f"""
<article class="panel {p.get('panel_type','wide')}" style="--mc:{mc}">
  <div class="img-box">
    {img}
    <span class="pnum">PANEL {p.get('panel','?')}</span>{sfx}
    <div class="img-cap">{cap}</div>
  </div>
  <div class="body">
    <div class="ptitle">{p.get('title','')}</div>
    <div class="mood">{p.get('mood','').upper()}</div>
    <div class="story">{p.get('story','')}</div>
    {dlg}
    <div class="qtag">🔍 {p.get('image_search_query','')}</div>
  </div>
</article>"""

    html = f"""<!DOCTYPE html>
<html lang="en"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#08080e;color:#e2e8f0;font-family:'Segoe UI',system-ui,sans-serif}}
.hdr{{background:#0d0d1a;border-bottom:3px solid #7c3aed;padding:28px 20px;text-align:center}}
h1{{font-size:clamp(1.8rem,5vw,3rem);font-weight:900;
   background:linear-gradient(135deg,#a78bfa,#f59e0b);
   -webkit-background-clip:text;-webkit-text-fill-color:transparent;margin-bottom:10px}}
.meta{{color:#64748b;font-size:.88rem}}
.badge{{display:inline-block;background:#1a1a2c;border:1px solid #2e2e4a;
        color:#a78bfa;font-size:.73rem;font-weight:700;
        padding:3px 12px;border-radius:99px;margin:2px}}
.wrap{{max-width:920px;margin:0 auto;padding:20px 16px}}
.panel{{background:#12121e;border:1px solid #22223a;border-radius:14px;
        overflow:hidden;margin:0 auto 28px;
        border-left:4px solid var(--mc,#7c3aed);box-shadow:0 6px 32px #0006}}
.img-box{{position:relative;overflow:hidden}}
.panel.wide    .pi{{width:100%;height:clamp(140px,22vw,260px);object-fit:cover;display:block;cursor:zoom-in;transition:transform .3s}}
.panel.portrait .pi{{width:55%;height:clamp(160px,24vw,280px);object-fit:cover;display:block;margin:0 auto;cursor:zoom-in;transition:transform .3s}}
.panel.square   .pi{{width:65%;height:clamp(150px,22vw,260px);object-fit:cover;display:block;margin:0 auto;cursor:zoom-in;transition:transform .3s}}
.pi:hover{{transform:scale(1.04)}}
.pi-ph{{height:100px;display:flex;align-items:center;justify-content:center;color:#475569;background:#111118}}
.pnum{{position:absolute;top:10px;left:12px;background:#7c3aed;color:#fff;
       font-size:.66rem;font-weight:900;padding:3px 11px;border-radius:99px}}
.sfx{{position:absolute;top:10px;right:14px;font-size:1.5rem;font-weight:900;
      color:#fbbf24;text-shadow:0 2px 10px #0009}}
.img-cap{{position:absolute;bottom:0;left:0;right:0;
          background:linear-gradient(to top,#000b,#0000);padding:26px 14px 8px}}
.cap{{font-style:italic;color:#f59e0b;font-size:.82rem;font-weight:500;line-height:1.4}}
.body{{padding:20px 24px}}
.ptitle{{font-size:1.3rem;font-weight:900;color:#f1f5f9;margin-bottom:5px;letter-spacing:-.3px}}
.mood{{font-size:.68rem;font-weight:800;letter-spacing:1.5px;
       color:var(--mc,#7c3aed);text-transform:uppercase;margin-bottom:12px}}
.story{{font-size:1rem;line-height:1.95;color:#c8d5e8;margin-bottom:14px;text-align:justify}}
.dlg{{border-left:3px solid var(--mc,#7c3aed);padding:11px 16px;
      background:#1a1a2c;font-style:italic;color:#a78bfa;
      font-size:1rem;border-radius:0 8px 8px 0;margin-bottom:12px;line-height:1.6}}
.qtag{{font-size:.72rem;color:#3f4a5a;font-style:italic;text-align:right}}
#lb{{display:none;position:fixed;inset:0;background:#000e;z-index:999;
     align-items:center;justify-content:center;cursor:zoom-out}}
#lb.on{{display:flex}}
#lb img{{max-width:95vw;max-height:92vh;object-fit:contain;border-radius:8px}}
#lb-x{{position:fixed;top:14px;right:18px;background:#111;border:1px solid #333;
        color:#fff;border-radius:50%;width:36px;height:36px;
        display:flex;align-items:center;justify-content:center;cursor:pointer}}
</style></head>
<body>
<div class="hdr">
  <h1>{title}</h1>
  <div class="meta">
    <span class="badge">✦ {style}</span>
    <span class="badge">{tone} Tone</span>
    <span class="badge">{len(panels)} Panels</span>
    <span class="badge">NLP · AI Generated</span>
    <span class="badge">{datetime.now():%Y-%m-%d}</span>
  </div>
</div>
<div class="wrap">{ph}</div>
<div id="lb" onclick="closeLB()">
  <div id="lb-x" onclick="closeLB()">✕</div>
  <img id="lb-img" src="" alt="">
</div>
<script>
function lb(s){{document.getElementById('lb-img').src=s;document.getElementById('lb').classList.add('on');document.body.style.overflow='hidden'}}
function closeLB(){{document.getElementById('lb').classList.remove('on');document.body.style.overflow=''}}
document.addEventListener('keydown',e=>{{if(e.key==='Escape')closeLB()}})
</script>
</body></html>"""

    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path