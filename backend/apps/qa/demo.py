"""Demo-mode builders for the QA helpers: rule-based, deterministic and
labelled as demo output by the provider."""
import re

CRITICAL = r"\b(data loss|lost data|deleted|security|leak|exposed|payment|charged|crash(es|ed)?|down|500|outage)\b"
HIGH = r"\b(can'?t|cannot|unable|fails?|failed|broken|error|blank|freez(e|es)|stuck|login|log in|sign in|checkout)\b"
LOW = r"\b(typo|spelling|align(ed|ment)?|color|colour|font|spacing|padding|cosmetic|icon)\b"


def _lines(text):
    out = []
    for raw in re.split(r"\n+|(?<=[.!?])\s+(?=[A-Z])", (text or "").strip()):
        line = re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", raw).strip()
        if line:
            out.append(line[0].upper() + line[1:])
    return out


def _sentence(text):
    text = (text or "").strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text[-1] in ".!?" else text + "."


def demo_bug_assist(ctx):
    title = re.sub(r"\s+", " ", ctx.get("title", "")).strip()
    title = title[0].upper() + title[1:] if title else "Bug"
    blob = " ".join(str(ctx.get(k, "")) for k in ("title", "description", "actual"))
    if re.search(CRITICAL, blob, re.I):
        severity, reason = "critical", "The report mentions a crash, data, security or payment problem."
    elif re.search(LOW, blob, re.I) and not re.search(HIGH, blob, re.I):
        severity, reason = "low", "It reads as a visual or wording problem that doesn't block anyone."
    elif re.search(HIGH, blob, re.I):
        severity, reason = "high", "Someone can't complete an action the report describes."
    else:
        severity, reason = "medium", "Nothing in the report points to a blocker, so medium until triage says otherwise."

    steps = _lines(ctx.get("steps"))
    missing = []
    if not steps:
        steps = ["Open the page or screen where the problem happens.", "Repeat the action described in the report.",
                 "Watch what happens and compare it with what should happen."]
        missing.append("Exact steps to reproduce (the steps above are a starting guess).")
    if not (ctx.get("environment") or "").strip():
        missing.append("Browser or device and app version.")
    if not (ctx.get("expected") or "").strip():
        missing.append("What should have happened.")
    if not (ctx.get("actual") or "").strip():
        missing.append("What actually happened, with any error message shown.")

    desc_parts = [_sentence(s) for s in _lines(ctx.get("description"))]
    description = " ".join(desc_parts) or f"{title}. The reporter didn't add a description yet."
    expected = _sentence(ctx.get("expected")) or "Not stated yet."
    actual = _sentence(ctx.get("actual")) or "Not stated yet."
    subject = title.rstrip(".")
    test_cases = [
        {"title": f"Regression: {subject}", "steps": steps[:6],
         "expected": expected if expected != "Not stated yet." else "The action completes without the problem."},
        {"title": f"{subject}: repeat after a page reload", "steps": ["Reload the page.", *steps[:3]],
         "expected": "The same correct result after a reload."},
        {"title": f"{subject}: on a second browser or device", "steps": ["Use a different browser or device.", *steps[:3]],
         "expected": "The result is the same on every supported browser and device."},
    ]
    return {
        "title": title[:120], "description": description, "steps_to_reproduce": steps[:10],
        "expected_result": expected, "actual_result": actual, "severity": severity, "severity_reason": reason,
        "missing_information": missing, "test_cases": test_cases,
    }


def demo_qa_summary(facts):
    sev = facts["open_by_severity"]
    critical, high = sev.get("critical", 0), sev.get("high", 0)
    headline = (
        f"{facts['project']} has {facts['open']} open bug(s) out of {facts['total']} reported."
        if facts["total"] else f"No bugs have been reported on {facts['project']} yet."
    )
    summary = [headline]
    if critical or high:
        summary.append(f"{critical} critical and {high} high-severity bug(s) are still open.")
    if facts["awaiting_retest"]:
        summary.append(f"{facts['awaiting_retest']} fixed bug(s) are waiting for a retest.")
    if facts["avg_days_to_fix"] is not None:
        summary.append(f"Fixes have taken {facts['avg_days_to_fix']} day(s) on average.")
    risks, steps = [], []
    if critical:
        risks.append(f"{critical} critical bug(s) open.")
        steps.append("Fix or roll back the critical bugs before the next release.")
    if facts["unassigned_open"]:
        risks.append(f"{facts['unassigned_open']} open bug(s) have no one assigned.")
        steps.append("Assign the unassigned bugs in triage.")
    if facts["reopen_events"]:
        risks.append(f"Bugs were reopened {facts['reopen_events']} time(s), so some fixes didn't hold.")
        steps.append("Add the suggested test cases for reopened bugs to the regression suite.")
    if facts["awaiting_retest"]:
        steps.append("Retest the fixed bugs and close the ones that pass.")
    if not steps:
        steps.append("Keep reporting bugs with clear steps so the numbers stay useful.")
    return {"headline": headline, "summary": " ".join(summary), "risks": risks, "next_steps": steps[:4]}
