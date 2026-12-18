from apps.ai_assistant.schemas import NUM, STR, arr, obj

PROPOSAL = obj(
    title=STR,
    summary=STR,
    scope=STR,
    deliverables=arr(obj(title=STR, description=STR)),
    timeline=arr(obj(phase=STR, duration_weeks=NUM, description=STR)),
    pricing=arr(obj(description=STR, quantity=NUM, unit_price=NUM)),
    terms=STR,
)
