"""PDF report for one analysis (FR-018, TBD-06: reportlab)."""
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models import AnalysisRequest
from app.schemas.analysis import AnalysisResult

VERDICT_TEXT = {"REAL": "Likely credible", "FAKE": "Likely misleading", "UNCERTAIN": "Not enough signal"}
DISCLAIMER = (
    "This report is an automated, probabilistic estimate. It is not a fact-check, a legal opinion "
    "or an editorial judgement. Always check important claims against trusted sources."
)


def _pct(v: float | None) -> str:
    return "not available" if v is None else f"{round(v * 100)}%"


def _token_markup(tokens) -> str:
    parts = []
    for t in tokens:
        word = escape(t.token)
        if t.weight < -0.15:  # pushes toward misleading
            shade = int(255 - min(1, abs(t.weight)) * 110)
            parts.append(f'<font backColor="#ff{shade:02x}{shade:02x}"><u>{word}</u></font>')
        elif t.weight > 0.15:  # pushes toward credible
            shade = int(255 - min(1, abs(t.weight)) * 110)
            parts.append(f'<font backColor="#{shade:02x}ff{shade:02x}"><b>{word}</b></font>')
        else:
            parts.append(word)
    return " ".join(parts)


def build_report(row: AnalysisRequest) -> bytes:
    result = AnalysisResult.model_validate(row.result.result_json)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], alignment=0, fontSize=20, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], spaceBefore=12, spaceAfter=4)
    body = ParagraphStyle("body", parent=styles["BodyText"], leading=15)
    small = ParagraphStyle("small", parent=body, fontSize=8.5, textColor=colors.HexColor("#55646f"))

    story = [Paragraph("Credibility report", h1)]
    stamp = f"Analysed on {row.created_at:%d %B %Y, %H:%M} UTC | model {escape(result.model_version)}"
    story.append(Paragraph(stamp, small))
    story.append(Spacer(1, 8))
    headline = f"<b>{VERDICT_TEXT[result.verdict.value]}</b> - score {result.score:.1f} out of 100"
    story.append(Paragraph(headline, styles["Heading2"]))
    if result.verified_by_fact_checker:
        original = result.original_verdict.value if result.original_verdict else "n/a"
        story.append(Paragraph(f"Verified by a Fact-Checker. The model originally said: {original}.", body))

    source = row.url or "Pasted " + row.input_type
    title = result.scraped.title if result.scraped and result.scraped.title else None
    story.append(Paragraph("Input", h2))
    if title:
        story.append(Paragraph(f"<b>{escape(title)}</b>", body))
    story.append(Paragraph(escape(source[:300]), body))
    if row.input_type != "url":
        story.append(Paragraph(escape(row.content[:600]) + ("..." if len(row.content) > 600 else ""), body))

    story.append(Paragraph("Signals", h2))
    ind, comp, dom = result.indicators, result.components, result.domain
    rows = [
        ["Language model", _pct(comp.roberta)],
        ["Writing style", _pct(comp.stylometric)],
        ["Website trust", _pct(comp.domain)],
        ["Sensationalism", _pct(ind.sensationalism)],
        ["Clickbait headline", "n/a" if ind.clickbait is None else ("Yes" if ind.clickbait else "No")],
        ["Tone", f"{ind.sentiment} ({_pct(ind.sentiment_intensity)} intensity)"],
    ]
    if dom.domain:
        age = f"{dom.age_days} days" if dom.age_days is not None else "could not be checked"
        rows.append(["Website", f"{dom.domain}; domain age {age}; list: {dom.list_type or 'none'}"])
    table = Table(rows, colWidths=[45 * mm, 120 * mm])
    table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9.5), ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#55646f")),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#d3dce2")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))  # fmt: skip
    story.append(table)

    story.append(Paragraph("Why this result", h2))
    story.append(Paragraph("Red underlined words pushed toward misleading. Green bold words pushed toward credible.", small))
    story.append(Spacer(1, 4))
    story.append(Paragraph(_token_markup(result.shap_tokens) if result.shap_tokens
                           else "Word-level explanation was not available.", body))  # fmt: skip
    story.append(Spacer(1, 14))
    story.append(Paragraph(DISCLAIMER, small))

    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                      bottomMargin=18 * mm, title="Credibility report").build(story)  # fmt: skip
    return buf.getvalue()
