"""The plan catalog. Limits are enforced on the server (see limits.py).

None means no limit. "members" counts team members, not client-portal users.
Prices are list prices in USD per month; in simulated mode no money moves."""
from decimal import Decimal

PLANS = {
    "free": {
        "name": "Free", "price": Decimal("0"), "self_serve": True,
        "limits": {"members": 3, "projects": 3, "active_workflows": 1, "ai_tokens": 50_000},
        "features": [],
        "blurb": "Try WorkPilot AI with a small team.",
    },
    "freelancer": {
        "name": "Freelancer", "price": Decimal("12"), "self_serve": True,
        "limits": {"members": 2, "projects": 15, "active_workflows": 5, "ai_tokens": 300_000},
        "features": ["analytics_export"],
        "blurb": "For one person running client work.",
    },
    "professional": {
        "name": "Professional", "price": Decimal("29"), "self_serve": True,
        "limits": {"members": 10, "projects": 50, "active_workflows": 20, "ai_tokens": 1_000_000},
        "features": ["analytics_export"],
        "blurb": "For small teams with several clients.",
    },
    "agency": {
        "name": "Agency", "price": Decimal("79"), "self_serve": True,
        "limits": {"members": 50, "projects": None, "active_workflows": 100, "ai_tokens": 5_000_000},
        "features": ["analytics_export"],
        "blurb": "For agencies with many projects at once.",
    },
    "enterprise": {
        "name": "Enterprise", "price": None, "self_serve": False,
        "limits": {"members": None, "projects": None, "active_workflows": None, "ai_tokens": None},
        "features": ["analytics_export"],
        "blurb": "Custom limits, set up by the WorkPilot AI team.",
    },
}

FEATURES = {"analytics_export": "Export analytics as CSV and PDF"}
LIMIT_LABELS = {
    "members": "team members", "projects": "open projects", "active_workflows": "active workflows",
    "ai_tokens": "AI tokens a month",
}
ORDER = list(PLANS)


def get(code):
    return PLANS.get(code) or PLANS["free"]


def catalog():
    return [
        {"code": c, "name": p["name"], "price": None if p["price"] is None else str(p["price"]), "currency": "USD",
         "self_serve": p["self_serve"], "limits": p["limits"], "features": p["features"], "blurb": p["blurb"]}
        for c, p in PLANS.items()
    ]
