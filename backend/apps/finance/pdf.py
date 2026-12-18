"""PDF documents for invoices and proposals, drawn with ReportLab. Text from
users is escaped before it goes into a Paragraph."""
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

INK = colors.HexColor("#1f2937")
MUTED = colors.HexColor("#6b7280")
LINE = colors.HexColor("#e5e7eb")
ACCENT = colors.HexColor("#4f46e5")


def _styles():
    ss = getSampleStyleSheet()
    return {
        "h1": ParagraphStyle("h1", parent=ss["Heading1"], fontSize=20, textColor=INK, spaceAfter=2),
        "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12, textColor=INK, spaceBefore=10, spaceAfter=4),
        "body": ParagraphStyle("body", parent=ss["BodyText"], fontSize=9.5, leading=13, textColor=INK),
        "muted": ParagraphStyle("muted", parent=ss["BodyText"], fontSize=8.5, leading=11, textColor=MUTED),
        "right": ParagraphStyle("right", parent=ss["BodyText"], fontSize=9.5, alignment=2, textColor=INK),
        "banner": ParagraphStyle("banner", parent=ss["BodyText"], fontSize=9, textColor=colors.HexColor("#92400e"),
                                 backColor=colors.HexColor("#fef3c7"), borderPadding=5),
    }


def _p(text, style):
    return Paragraph(escape(str(text or "")).replace("\n", "<br/>"), style)


def _money(currency, value):
    return f"{currency} {value:,.2f}"


def _doc(buf, title):
    return SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                             bottomMargin=16 * mm, title=title, author="WorkPilot AI")


def _table(rows, widths, header=True):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("FONTSIZE", (0, 0), (-1, -1), 9), ("TEXTCOLOR", (0, 0), (-1, -1), INK),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    if header:
        style += [("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("TEXTCOLOR", (0, 0), (-1, 0), MUTED)]
    t.setStyle(TableStyle(style))
    return t


def invoice_pdf(inv) -> bytes:
    st = _styles()
    buf = BytesIO()
    org = inv.organization
    c = inv.client
    story = [
        _p(org.name, st["muted"]),
        _p(f"Invoice {inv.number}", st["h1"]),
        _p(f"Status: {inv.get_status_display()}", st["muted"]),
        Spacer(1, 6),
    ]
    if inv.payments.filter(is_simulated=True).exists():
        story += [_p("Test mode: some payments on this invoice are simulated. No money moved for them.", st["banner"]), Spacer(1, 6)]
    bill = "\n".join(x for x in [c.name, c.company, c.email, c.country] if x)
    meta = f"Issue date: {inv.issue_date:%d %b %Y}\nDue date: {inv.due_date:%d %b %Y}"
    if inv.project_id:
        meta += f"\nProject: {inv.project.name}"
    story.append(_table([[_p("Bill to", st["muted"]), _p("Details", st["muted"])],
                         [_p(bill, st["body"]), _p(meta, st["body"])]], [87 * mm, 87 * mm]))
    story.append(Spacer(1, 10))
    rows = [["Description", "Qty", "Unit price", "Amount"]]
    for it in inv.items.all():
        rows.append([_p(it.description, st["body"]), f"{it.quantity:g}", _money(inv.currency, it.unit_price),
                     _money(inv.currency, it.amount)])
    items = _table(rows, [92 * mm, 16 * mm, 33 * mm, 33 * mm])
    items.setStyle(TableStyle([("ALIGN", (1, 0), (-1, -1), "RIGHT")]))
    story.append(items)
    totals = [["Subtotal", _money(inv.currency, inv.subtotal)]]
    if inv.discount_total:
        label = f"Discount ({inv.discount_value:g}%)" if inv.discount_type == "percent" else "Discount"
        totals.append([label, f"-{_money(inv.currency, inv.discount_total)}"])
    if inv.tax_total or inv.tax_rate:
        totals.append([f"Tax ({inv.tax_rate:g}%)", _money(inv.currency, inv.tax_total)])
    totals += [["Total", _money(inv.currency, inv.total)], ["Paid", _money(inv.currency, inv.amount_paid)],
               ["Balance due", _money(inv.currency, inv.balance_due)]]
    tt = Table(totals, colWidths=[40 * mm, 35 * mm], hAlign="RIGHT")
    tt.setStyle(TableStyle([
        ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("TEXTCOLOR", (0, -1), (-1, -1), ACCENT),
        ("LINEABOVE", (0, -3), (-1, -3), 0.6, INK), ("TOPPADDING", (0, 0), (-1, -1), 3),
    ]))
    story += [Spacer(1, 6), tt]
    pays = list(inv.payments.all())
    if pays:
        story.append(_p("Payments", st["h2"]))
        prow = [["Date", "Method", "Reference", "Amount"]]
        for pay in pays:
            method = pay.get_method_display()
            prow.append([f"{pay.paid_at:%d %b %Y}", method, _p(pay.reference, st["body"]), _money(inv.currency, pay.amount)])
        story.append(_table(prow, [30 * mm, 48 * mm, 60 * mm, 36 * mm]))
    if inv.notes:
        story += [_p("Notes", st["h2"]), _p(inv.notes, st["body"])]
    if inv.terms:
        story += [_p("Terms", st["h2"]), _p(inv.terms, st["body"])]
    story += [Spacer(1, 14), _p("Made with WorkPilot AI. Card details are never stored by WorkPilot.", st["muted"])]
    _doc(buf, f"Invoice {inv.number}").build(story)
    return buf.getvalue()


def proposal_pdf(p) -> bytes:
    st = _styles()
    buf = BytesIO()
    story = [_p(p.organization.name, st["muted"]), _p(p.title, st["h1"]),
             _p(f"{p.number} · {p.get_status_display()} · for {p.client.name}", st["muted"]), Spacer(1, 8)]
    if p.is_demo:
        story += [_p("Written in demo mode from rules, not by a live AI model. Review every line before sending.", st["banner"]), Spacer(1, 6)]
    if p.summary:
        story += [_p("Summary", st["h2"]), _p(p.summary, st["body"])]
    if p.scope:
        story += [_p("Scope", st["h2"]), _p(p.scope, st["body"])]
    if p.deliverables:
        story.append(_p("Deliverables", st["h2"]))
        story.append(_table([["Deliverable", "Description"]] + [[_p(d.get("title"), st["body"]), _p(d.get("description"), st["body"])]
                                                                 for d in p.deliverables], [55 * mm, 119 * mm]))
    if p.timeline:
        story.append(_p("Timeline (estimate)", st["h2"]))
        story.append(_table([["Phase", "Weeks", "Notes"]] + [[_p(t.get("phase"), st["body"]), f"{float(t.get('duration_weeks') or 0):g}",
                                                             _p(t.get("description"), st["body"])] for t in p.timeline],
                            [55 * mm, 18 * mm, 101 * mm]))
    if p.pricing:
        story.append(_p("Pricing", st["h2"]))
        rows = [["Item", "Qty", "Unit price", "Amount"]] + [
            [_p(r["description"], st["body"]), f"{float(r['quantity']):g}", _money(p.currency, float(r["unit_price"])),
             _money(p.currency, float(r["amount"]))] for r in p.pricing]
        rows.append(["", "", "Total", _money(p.currency, p.total)])
        t = _table(rows, [92 * mm, 16 * mm, 33 * mm, 33 * mm])
        t.setStyle(TableStyle([("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")]))
        story.append(t)
    if p.terms:
        story += [_p("Terms", st["h2"]), _p(p.terms, st["body"])]
    if p.valid_until:
        story += [Spacer(1, 8), _p(f"Valid until {p.valid_until:%d %B %Y}.", st["muted"])]
    _doc(buf, p.title).build(story)
    return buf.getvalue()
