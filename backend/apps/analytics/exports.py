"""CSV and PDF versions of the analytics overview."""
import csv
import io

SECTIONS = ("summary", "monthly", "workload", "clients")


def _cell(v):
    # Spreadsheet apps run cells that start with these as formulas.
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def _money(items):
    return "; ".join(f"{i['currency']} {i['amount']}" for i in items) or "0"


def _by_currency(d):
    return "; ".join(f"{k} {v}" for k, v in sorted(d.items())) or "0"


def summary_rows(data):
    r, p, t, b = data["revenue"], data["projects"], data["tasks"], data["bugs"]
    return [
        ("Revenue received (real payments)", _money(r["received"])),
        ("Simulated test payments (not revenue)", _money(r["simulated_received"])),
        ("Invoiced", _money(r["invoiced"])),
        ("Invoices issued", r["invoices_issued"]),
        ("Outstanding", _money(r["outstanding"])),
        ("Overdue", _money(r["overdue"])),
        ("Overdue invoices", r["overdue_count"]),
        ("Projects started", p["started"]),
        ("Projects completed", p["completed"]),
        ("Projects completed on time (%)", p["on_time_rate"]),
        ("Open projects past due", p["past_due_and_open"]),
        ("Tasks created", t["created"]),
        ("Tasks completed", t["completed"]),
        ("Task completion rate (%)", t["completion_rate"]),
        ("Tasks completed late", t["completed_late"]),
        ("Average days late", t["average_days_late"]),
        ("Tasks overdue now", t["overdue_now"]),
        ("Bugs reported", b["reported"]),
        ("Bugs fixed", b["fixed"]),
    ]


def to_csv(data, section):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([_cell(f"WorkPilot AI analytics {data['from']} to {data['to']}")])
    if section == "summary":
        w.writerow(["Metric", "Value"])
        rows = summary_rows(data)
    elif section == "monthly":
        w.writerow(["Month", "Real payments received"])
        rows = [(m["month"], _by_currency(m["by_currency"])) for m in data["revenue"]["monthly"]]
    elif section == "workload":
        w.writerow(["Person", "Role", "Open tasks", "Overdue tasks", "Completed in range", "Open estimate (hours)"])
        rows = [(x["name"], x["role"], x["open_tasks"], x["overdue_tasks"], x["completed"], x["open_estimate_hours"]) for x in data["workload"]]
    else:
        w.writerow(["Client", "Projects", "Active projects", "Paid in range", "Outstanding"])
        rows = [(c["name"], c["projects"], c["active_projects"], _by_currency(c["paid_in_range"]), _by_currency(c["outstanding"]))
                for c in data["clients"]]
    for row in rows:
        w.writerow([_cell(v) for v in row])
    return buf.getvalue()


def to_pdf(data, org_name):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title="Analytics report")
    st = getSampleStyleSheet()
    P = lambda t, s="BodyText": Paragraph(escape(str(t)), st[s])  # noqa: E731
    style = TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                        ("FONTSIZE", (0, 0), (-1, -1), 8), ("VALIGN", (0, 0), (-1, -1), "TOP")])

    def table(head, rows, widths=None):
        t = Table([[P(h) for h in head]] + [[P("" if v is None else v) for v in r] for r in rows], colWidths=widths, repeatRows=1)
        t.setStyle(style)
        return t

    out = [P(f"{org_name}: analytics", "Title"), P(f"{data['from']} to {data['to']}"),
           P("Every figure comes from records saved in WorkPilot AI. Simulated test payments are listed apart and not counted as revenue."),
           Spacer(1, 10), table(["Metric", "Value"], summary_rows(data), [300, 200]), Spacer(1, 14)]
    if data["revenue"]["monthly"]:
        out += [P("Real payments by month", "Heading3"),
                table(["Month", "Received"], [(m["month"], _by_currency(m["by_currency"])) for m in data["revenue"]["monthly"]]), Spacer(1, 14)]
    if data["workload"]:
        out += [P("Workload", "Heading3"),
                table(["Person", "Role", "Open", "Overdue", "Done", "Est. hours"],
                      [(x["name"], x["role"], x["open_tasks"], x["overdue_tasks"], x["completed"], x["open_estimate_hours"]) for x in data["workload"]]),
                Spacer(1, 14)]
    if data["clients"]:
        out += [P("Clients", "Heading3"),
                table(["Client", "Projects", "Active", "Paid in range", "Outstanding"],
                      [(c["name"], c["projects"], c["active_projects"], _by_currency(c["paid_in_range"]), _by_currency(c["outstanding"]))
                       for c in data["clients"]])]
    doc.build(out)
    return buf.getvalue()
