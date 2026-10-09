"""
Unit tests for the Decision response parser guardrail.

Run with:
    pytest tests/unit/guardrails/test_decision_parser.py -v

Purpose:
    This script tests whether the decision guardrail correctly cleans,
    parses, and validates responses returned by the LLM before the
    decisions are returned through the Decision API.

The tests cover:
    1. Valid decisions
    2. Extra whitespace
    3. Markdown code fences
    4. Explanatory text before JSON
    5. Explanatory text after JSON
    6. Explanatory text around JSON
    7. Empty decision list
    8. Invalid JSON
    9. Missing decisions field
    10. decisions is not a list
    11. Missing required decision field
    12. Incorrect decision data type
    13. Realistic LLM response

These are unit tests for the decision guardrail.
They do NOT test Qwen3 itself or the FastAPI endpoint.
"""

import pytest

from src.services.decision_extractor import _parse_decisions

# ============================================================
# 1. VALID DECISIONS
# ============================================================

def test_valid_decisions():
    response = """
    {
        "decisions": [
            {
                "decision": "The team decided to use PostgreSQL."
            },
            {
                "decision": "The dashboard will be connected to the backend API."
            }
        ]
    }
    """

    result = _parse_decisions(response)

    assert len(result) == 2
    assert result[0].decision == "The team decided to use PostgreSQL."
    assert result[1].decision == (
        "The dashboard will be connected to the backend API."
    )


# ============================================================
# 2. EXTRA WHITESPACE
# ============================================================

def test_decisions_with_whitespace():
    response = """

    {
        "decisions": [
            {
                "decision": "The team decided to use PostgreSQL."
            }
        ]
    }

    """

    result = _parse_decisions(response)

    assert len(result) == 1


# ============================================================
# 3. MARKDOWN CODE FENCE
# ============================================================

def test_decisions_with_markdown():
    response = """```json
{
    "decisions": [
        {
            "decision": "The team decided to use PostgreSQL."
        }
    ]
}
```"""

    result = _parse_decisions(response)

    assert len(result) == 1


# ============================================================
# 4. EXPLANATION BEFORE JSON
# ============================================================

def test_decisions_with_explanation_before_json():
    response = """Here are the decisions identified from the meeting:

{
    "decisions": [
        {
            "decision": "The team decided to use PostgreSQL."
        }
    ]
}"""

    result = _parse_decisions(response)

    assert len(result) == 1


# ============================================================
# 5. EXPLANATION AFTER JSON
# ============================================================

def test_decisions_with_explanation_after_json():
    response = """{
    "decisions": [
        {
            "decision": "The team decided to use PostgreSQL."
        }
    ]
}

These are the identified decisions."""

    result = _parse_decisions(response)

    assert len(result) == 1


# ============================================================
# 6. EXPLANATION BEFORE AND AFTER JSON
# ============================================================

def test_decisions_with_explanation_around_json():
    response = """Sure! Here are the decisions:

{
    "decisions": [
        {
            "decision": "The team decided to use PostgreSQL."
        }
    ]
}

I hope this helps."""

    result = _parse_decisions(response)

    assert len(result) == 1


# ============================================================
# 7. EMPTY DECISIONS
# ============================================================

def test_empty_decisions():
    response = '{"decisions": []}'

    result = _parse_decisions(response)

    assert result == []


# ============================================================
# 8. INVALID JSON
# ============================================================

def test_decisions_invalid_json():
    response = "This is not valid JSON."

    with pytest.raises(ValueError):
        _parse_decisions(response)


# ============================================================
# 9. MISSING decisions FIELD
# ============================================================

def test_decisions_missing_field():
    response = """
    {
        "summary": "The meeting was productive."
    }
    """

    with pytest.raises(ValueError):
        _parse_decisions(response)


# ============================================================
# 10. decisions IS NOT A LIST
# ============================================================

def test_decisions_wrong_type():
    response = """
    {
        "decisions": "Use PostgreSQL"
    }
    """

    with pytest.raises(ValueError):
        _parse_decisions(response)


# ============================================================
# 11. MISSING REQUIRED decision FIELD
# ============================================================

def test_decision_missing_required_field():
    response = """
    {
        "decisions": [
            {
                "wrong_field": "Use PostgreSQL"
            }
        ]
    }
    """

    with pytest.raises(Exception):
        _parse_decisions(response)


# ============================================================
# 12. decision HAS WRONG TYPE
# ============================================================

def test_decision_wrong_field_type():
    response = """
    {
        "decisions": [
            {
                "decision": 123
            }
        ]
    }
    """

    with pytest.raises(Exception):
        _parse_decisions(response)


# ============================================================
# 13. REALISTIC LLM RESPONSE
# ============================================================

def test_realistic_meeting_decisions():
    response = """```json
{
    "decisions": [
        {
            "decision": "The team decided to use PostgreSQL for the project database."
        },
        {
            "decision": "The dashboard will be integrated with the backend API."
        }
    ]
}
```"""

    result = _parse_decisions(response)

    assert len(result) == 2
    assert "PostgreSQL" in result[0].decision
    assert "dashboard" in result[1].decision