"""
Unit tests for the Summary response parser guardrail.

Run with:
    pytest tests/unit/guardrails/test_summary_parser.py -v

Purpose:
    This script tests whether the summary guardrail correctly cleans,
    parses, and validates responses returned by the LLM before the
    summary is returned through the API.

The tests cover:
    1. Valid summary JSON
    2. Extra whitespace
    3. Markdown code fences
    4. Explanatory text before JSON
    5. Explanatory text after JSON
    6. Explanatory text around JSON
    7. Invalid JSON
    8. Missing summary field
    9. Empty summary
    10. Null summary
    11. Incorrect summary data type

These are unit tests for the summary guardrail.
They do NOT test Qwen3 itself or the FastAPI endpoint.
"""

import pytest

from src.services.summary_extractor import _parse_summary

# ============================================================
# 1. VALID SUMMARY
# ============================================================

def test_valid_summary():
    response = """
    {
        "summary": "The team discussed backend development and testing."
    }
    """

    result = _parse_summary(response)

    assert result == (
        "The team discussed backend development and testing."
    )


# ============================================================
# 2. EXTRA WHITESPACE
# ============================================================

def test_summary_with_whitespace():
    response = """

    {
        "summary": "The team discussed backend development and testing."
    }

    """

    result = _parse_summary(response)

    assert result == (
        "The team discussed backend development and testing."
    )


# ============================================================
# 3. MARKDOWN CODE FENCE
# ============================================================

def test_summary_with_markdown():
    response = """```json
{
    "summary": "The team discussed backend development and testing."
}
```"""

    result = _parse_summary(response)

    assert result == (
        "The team discussed backend development and testing."
    )


# ============================================================
# 4. EXPLANATION BEFORE JSON
# ============================================================

def test_summary_with_explanation_before_json():
    response = """Here is the meeting summary:

{
    "summary": "The team discussed backend development and testing."
}"""

    result = _parse_summary(response)

    assert result == (
        "The team discussed backend development and testing."
    )


# ============================================================
# 5. EXPLANATION AFTER JSON
# ============================================================

def test_summary_with_explanation_after_json():
    response = """{
    "summary": "The team discussed backend development and testing."
}

I hope this helps."""

    result = _parse_summary(response)

    assert result == (
        "The team discussed backend development and testing."
    )


# ============================================================
# 6. EXPLANATION BEFORE AND AFTER JSON
# ============================================================

def test_summary_with_explanation_around_json():
    response = """Sure! Here is the summary:

{
    "summary": "The team discussed backend development and testing."
}

This is the generated summary."""

    result = _parse_summary(response)

    assert result == (
        "The team discussed backend development and testing."
    )


# ============================================================
# 7. INVALID JSON
# ============================================================

def test_summary_invalid_json():
    response = "This is not valid JSON."

    with pytest.raises(ValueError):
        _parse_summary(response)


# ============================================================
# 8. MISSING SUMMARY FIELD
# ============================================================

def test_summary_missing_field():
    response = """
    {
        "topics": ["Backend API", "Testing"]
    }
    """

    with pytest.raises(ValueError):
        _parse_summary(response)


# ============================================================
# 9. EMPTY SUMMARY
# ============================================================

def test_summary_empty():
    response = '{"summary": ""}'

    with pytest.raises(ValueError):
        _parse_summary(response)


# ============================================================
# 10. NULL SUMMARY
# ============================================================

def test_summary_null():
    response = '{"summary": null}'

    with pytest.raises(ValueError):
        _parse_summary(response)


# ============================================================
# 11. SUMMARY IS NOT A STRING
# ============================================================

def test_summary_wrong_type():
    response = """
    {
        "summary": ["Backend", "Testing"]
    }
    """

    with pytest.raises(ValueError):
        _parse_summary(response)