"""JSON schemas for every structured AI result.

The same schema is sent to Claude as a structured-output format and used to
validate whatever comes back (also demo output), so the frontend only ever
sees shapes it knows. Strict-mode rules apply: every object lists all of its
properties as required and sets additionalProperties to false.
"""
from copy import deepcopy

import jsonschema

from apps.core.exceptions import ServiceError


def obj(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def arr(items):
    return {"type": "array", "items": items}


STR = {"type": "string"}
NUM = {"type": "number"}
INT = {"type": "integer"}
STRS = arr(STR)
PRIORITY = {"type": "string", "enum": ["low", "medium", "high", "urgent"]}
LEVEL = {"type": "string", "enum": ["low", "medium", "high"]}

# --- requirement analyzer -----------------------------------------------------
REQUIREMENT_SECTIONS = {
    "overview": obj(summary=STR, project_type=STR, target_users=STRS),
    "functional_requirements": arr(
        obj(title=STR, description=STR, priority={"type": "string", "enum": ["must", "should", "could"]})
    ),
    "non_functional_requirements": arr(obj(category=STR, requirement=STR)),
    "tech_stack": arr(obj(layer=STR, choice=STR, reason=STR)),
    "modules": arr(obj(name=STR, description=STR)),
    "phases": arr(obj(name=STR, goal=STR, duration_weeks_estimate=NUM)),
    "tasks": arr(obj(title=STR, module=STR, phase=STR, estimate_hours=NUM, priority=PRIORITY)),
    "milestones": arr(obj(title=STR, description=STR, phase=STR)),
    "risks": arr(obj(risk=STR, impact=LEVEL, mitigation=STR)),
    "missing_requirements": STRS,
    "client_questions": STRS,
}
REQUIREMENT_SECTION_LABELS = {
    "overview": "Project overview",
    "functional_requirements": "Functional requirements",
    "non_functional_requirements": "Non-functional requirements",
    "tech_stack": "Suggested technology stack",
    "modules": "Major modules",
    "phases": "Development phases",
    "tasks": "Task breakdown",
    "milestones": "Milestones",
    "risks": "Risk analysis",
    "missing_requirements": "Missing requirements",
    "client_questions": "Questions for the client",
}
# Sections whose items can be accepted or rejected one by one.
ITEM_SECTIONS = [k for k, v in REQUIREMENT_SECTIONS.items() if v["type"] == "array"]

REQUIREMENT_ANALYSIS = obj(**REQUIREMENT_SECTIONS)


def requirement_section_schema(section):
    return obj(**{section: REQUIREMENT_SECTIONS[section]})


# --- project planner ----------------------------------------------------------
PROJECT_PLAN = obj(
    summary=STR,
    assumptions=STRS,
    roadmap=arr(obj(phase=STR, goal=STR, start_week=INT, end_week=INT)),
    milestones=arr(obj(title=STR, phase=STR, week_estimate=INT)),
    tasks=arr(
        obj(
            key=STR,
            title=STR,
            phase=STR,
            role=STR,
            skills=STRS,
            estimate_days=NUM,
            depends_on=STRS,
            priority=PRIORITY,
        )
    ),
    roles=arr(obj(role=STR, count=INT, why=STR)),
    risks=arr(obj(risk=STR, likelihood=LEVEL, impact=LEVEL, mitigation=STR)),
    timeline_note=STR,
    budget_note=STR,
)

# --- communication ------------------------------------------------------------
COMMUNICATION = obj(subject=STR, body=STR, key_points=STRS)


def validate(data, schema, *, what="AI result"):
    """Raise a 502 ServiceError when a result doesn't match its schema."""
    try:
        jsonschema.validate(data, schema)
    except jsonschema.ValidationError as exc:
        where = "/".join(str(p) for p in exc.absolute_path) or "top level"
        raise ServiceError(
            f"The {what} didn't have the expected shape ({where}: {exc.message[:120]}). Try again.",
            code="ai_bad_output",
            status_code=502,
        ) from exc
    return data


def copy(schema):
    return deepcopy(schema)
