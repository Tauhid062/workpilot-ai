from apps.ai_assistant.schemas import STR, STRS, arr, obj

SEVERITY = {"type": "string", "enum": ["critical", "high", "medium", "low"]}

BUG_ASSIST = obj(
    title=STR,
    description=STR,
    steps_to_reproduce=STRS,
    expected_result=STR,
    actual_result=STR,
    severity=SEVERITY,
    severity_reason=STR,
    missing_information=STRS,
    test_cases=arr(obj(title=STR, steps=STRS, expected=STR)),
)

QA_SUMMARY = obj(
    headline=STR,
    summary=STR,
    risks=STRS,
    next_steps=STRS,
)
