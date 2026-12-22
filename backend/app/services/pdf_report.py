import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

TEAL = colors.HexColor("#087F69")
DEEP = colors.HexColor("#065C4B")
MINT = colors.HexColor("#EAF5EF")
LINE = colors.HexColor("#C9D6D0")
MUTED = colors.HexColor("#5D706A")


def _pct(value):
    return f"{value}%" if value is not None else "n/a"


def build_pdf(r):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm, title="Aushadhi medication summary",
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], textColor=TEAL, fontSize=20)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=DEEP, fontSize=13, spaceBefore=12)
    body = styles["BodyText"]
    small = ParagraphStyle("small", parent=body, fontSize=8, textColor=MUTED)

    def cell(text):
        return Paragraph(escape(str(text)), body)

    def table(rows, widths=None):
        t = Table(rows, colWidths=widths, repeatRows=1)
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), MINT),
                    ("TEXTCOLOR", (0, 0), (-1, 0), DEEP),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("GRID", (0, 0), (-1, -1), 0.25, LINE),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAF9")]),
                ]
            )
        )
        return t

    a = r["adherence"]
    story = [
        Paragraph("Aushadhi medication summary", h1),
        Paragraph(
            f"{escape(r['profile_name'])} - {r['period']} report, {r['from_date']} to {r['to_date']}",
            body,
        ),
        Paragraph(f"Generated {r['generated_at']:%d %b %Y %H:%M} UTC", small),
        Paragraph("Adherence", h2),
        table(
            [
                ["Due", "Taken", "Skipped", "Missed", "Adherence"],
                [a["due"], a["taken"], a["skipped"], a["missed"], _pct(a["adherence_percent"])],
            ]
        ),
        Paragraph("By medicine", h2),
    ]
    if r["by_medicine"]:
        rows = [["Medicine", "Due", "Taken", "Skipped", "Missed", "Adherence"]]
        for m in r["by_medicine"]:
            rows.append(
                [cell(m["name"]), m["due"], m["taken"], m["skipped"], m["missed"], _pct(m["adherence_percent"])]
            )
        story.append(table(rows, [62 * mm, 16 * mm, 18 * mm, 20 * mm, 18 * mm, 24 * mm]))
    else:
        story.append(Paragraph("No scheduled doses in this period.", body))

    counts = r["medicines"]
    story += [
        Paragraph("Medicine cabinet", h2),
        Paragraph(
            f"Active: {counts['active']} | Completed: {counts['completed']} | Archived: {counts['archived']}",
            body,
        ),
        Paragraph("Expiry and stock alerts", h2),
    ]
    if r["inventory"]:
        rows = [["Medicine", "Alert", "Expiry date", "Quantity"]]
        for i in r["inventory"]:
            qty = f"{i['quantity']} {i['unit']}" if i["quantity"] is not None else "-"
            rows.append([cell(i["name"]), i["kind"].replace("_", " "), i["expiry_date"] or "-", qty])
        story.append(table(rows, [66 * mm, 34 * mm, 32 * mm, 28 * mm]))
    else:
        story.append(Paragraph("No expiry or stock alerts.", body))

    story.append(Paragraph("Prescriptions in this period", h2))
    if r["prescriptions"]:
        rows = [["Uploaded", "Status", "Medicines", "Date on prescription"]]
        for p in r["prescriptions"]:
            rows.append(
                [f"{p['created_at']:%d %b %Y}", p["status"].replace("_", " "), p["medicine_count"],
                 p["prescription_date"] or "-"]
            )
        story.append(table(rows))
    else:
        story.append(Paragraph("No prescriptions uploaded in this period.", body))

    story.append(Spacer(1, 10))
    for note in r["notes"]:
        story.append(Paragraph(escape(note), small))
    doc.build(story)
    return buf.getvalue()
