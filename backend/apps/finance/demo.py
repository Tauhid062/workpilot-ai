"""Demo-mode proposal writer: built from the analysis or brief, clearly a draft."""
import re

RATE = {"USD": 45, "EUR": 42, "GBP": 36, "BDT": 3500, "INR": 2500}


def _first_sentences(text, n=2):
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if p.strip()]
    return " ".join(parts[:n])


def demo_proposal(ctx):
    analysis = ctx.get("analysis") or {}
    currency = ctx.get("currency") or "USD"
    rate = RATE.get(currency, 45)
    overview = analysis.get("overview") or {}
    phases = analysis.get("phases") or []
    tasks = analysis.get("tasks") or []
    modules = analysis.get("modules") or []
    brief = ctx.get("brief") or ""
    what = overview.get("summary") or _first_sentences(brief) or "The work described in the brief."
    title = f"Proposal for {ctx.get('company') or ctx.get('client')}: {overview.get('project_type') or 'software project'}".strip()

    deliverables = [{"title": m.get("name", "Module"), "description": m.get("description", "")} for m in modules[:8]]
    if not deliverables:
        lines = [p.strip(" -•*") for p in re.split(r"\n+|(?<=[.!?])\s+", brief) if len(p.strip()) > 12]
        deliverables = [{"title": line[:60].rstrip(".,"), "description": line} for line in lines[:5]] or [
            {"title": "Working software", "description": "The features described in the brief, tested and deployed."}]

    if phases:
        timeline = [{"phase": p.get("name", "Phase"), "duration_weeks": float(p.get("duration_weeks_estimate") or 2),
                     "description": f"{p.get('goal', '')} Estimate only; dates are confirmed at kickoff.".strip()}
                    for p in phases[:6]]
    else:
        timeline = [
            {"phase": "Discovery and design", "duration_weeks": 2.0, "description": "Agree scope and screens. Estimate only; dates are confirmed at kickoff."},
            {"phase": "Build", "duration_weeks": 6.0, "description": "Build and test the features. Estimate only."},
            {"phase": "Launch and handover", "duration_weeks": 1.0, "description": "Deploy, train your team and hand over. Estimate only."},
        ]

    pricing = []
    if phases and tasks:
        for p in phases[:6]:
            hours = sum(float(t.get("estimate_hours") or 0) for t in tasks if t.get("phase") == p.get("name")) or 20.0
            pricing.append({"description": f"{p.get('name')} ({hours:g} hours)", "quantity": round(hours, 1), "unit_price": float(rate)})
    else:
        for t in timeline:
            pricing.append({"description": f"{t['phase']} ({t['duration_weeks'] * 30:g} hours)",
                            "quantity": t["duration_weeks"] * 30, "unit_price": float(rate)})
    total = sum(r["quantity"] * r["unit_price"] for r in pricing)
    budget = ctx.get("budget")
    note = ""
    if budget and total > budget:
        note = f" The estimate of {currency} {total:,.0f} is above the stated budget of {currency} {budget:,.0f}, so we suggest agreeing which parts to trim."
    summary = f"{ctx.get('sender') or 'We'} would like to deliver the following for {ctx.get('client')}. {what}{note}".strip()
    scope = "In scope: " + "; ".join(d["title"] for d in deliverables) + ". Anything not listed here is out of scope and handled as a change request."
    terms = ("40% is due at kickoff, 40% at the main milestone and 20% at handover. Invoices are due within 14 days. "
             "Changes to scope are quoted separately before work starts. This proposal is valid for 30 days.")
    return {"title": title[:200], "summary": summary, "scope": scope, "deliverables": deliverables,
            "timeline": timeline, "pricing": pricing, "terms": terms}
