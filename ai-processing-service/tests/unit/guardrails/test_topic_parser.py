"""
Unit tests for the Topic response parser guardrail.

Run with:
    pytest tests/unit/guardrails/test_topic_parser.py -v
    
Purpose:
    This script tests whether the topic guardrail correctly cleans,
    parses, and validates responses returned by the LLM before the
    topics are returned through the Topic API.

The tests cover:

    1. Valid topics
    2. Extra whitespace around JSON
    3. Markdown code fences with "json"
    4. Markdown code fences without "json"
    5. Explanatory text before JSON
    6. Explanatory text after JSON
    7. Explanatory text before and after JSON
    8. Empty topic list
    9. Invalid JSON
    10. Missing topics field
    11. topics is not a list
    12. Topic is not a string
    13. Empty topic
    14. Whitespace-only topic
    15. Topics are stripped of surrounding whitespace
    16. JSON array instead of JSON object
    17. Null topics
    18. Empty response
    19. Realistic LLM response

These are unit tests for the topic guardrail.

They do NOT test Qwen3 itself or the FastAPI endpoint.
"""

import pytest

from src.services.topic_extractor import _parse_topics

# ============================================================
# 1. Valid JSON
# ============================================================

def test_valid_topics():
    response = '{"topics": ["Backend API", "Testing", "Database"]}'

    result = _parse_topics(response)

    assert result == [
        "Backend API",
        "Testing",
        "Database"
    ]


# ============================================================
# 2. Valid JSON with extra whitespace
# ============================================================

def test_topics_with_whitespace():
    response = """
    
    {
        "topics": ["Backend API", "Testing", "Database"]
    }
    
    """

    result = _parse_topics(response)

    assert result == [
        "Backend API",
        "Testing",
        "Database"
    ]


# ============================================================
# 3. JSON wrapped in Markdown code fences
# ============================================================

def test_topics_with_markdown_code_fence():
    response = """```json
{
    "topics": ["Backend API", "Testing", "Database"]
}
```"""

    result = _parse_topics(response)

    assert result == [
        "Backend API",
        "Testing",
        "Database"
    ]


# ============================================================
# 4. JSON wrapped in Markdown without "json"
# ============================================================

def test_topics_with_plain_code_fence():
    response = """```
{
    "topics": ["Backend API", "Testing"]
}
```"""

    result = _parse_topics(response)

    assert result == [
        "Backend API",
        "Testing"
    ]


# ============================================================
# 5. LLM adds explanatory text before JSON
# ============================================================

def test_topics_with_explanation_before_json():
    response = """Here are the main topics discussed in the meeting:

{
    "topics": ["Backend API", "Testing", "Database"]
}"""

    result = _parse_topics(response)

    assert result == [
        "Backend API",
        "Testing",
        "Database"
    ]


# ============================================================
# 6. LLM adds explanatory text after JSON
# ============================================================

def test_topics_with_explanation_after_json():
    response = """{
    "topics": ["Backend API", "Testing"]
}

These are the main topics identified from the meeting."""

    result = _parse_topics(response)

    assert result == [
        "Backend API",
        "Testing"
    ]


# ============================================================
# 7. LLM adds text before AND after JSON
# ============================================================

def test_topics_with_explanation_around_json():
    response = """Sure! Here are the topics:

{
    "topics": ["Backend API", "Testing"]
}

I hope this helps."""

    result = _parse_topics(response)

    assert result == [
        "Backend API",
        "Testing"
    ]


# ============================================================
# 8. Empty topics list should be allowed
# ============================================================

def test_empty_topics():
    response = '{"topics": []}'

    result = _parse_topics(response)

    assert result == []


# ============================================================
# 9. Invalid JSON
# ============================================================

def test_invalid_json():
    response = "This is not valid JSON."

    with pytest.raises(ValueError):
        _parse_topics(response)


# ============================================================
# 10. JSON object does not contain "topics"
# ============================================================

def test_missing_topics_field():
    response = '{"summary": "The meeting discussed the backend API."}'

    with pytest.raises(ValueError):
        _parse_topics(response)


# ============================================================
# 11. "topics" is not a list
# ============================================================

def test_topics_is_not_a_list():
    response = '{"topics": "Backend API"}'

    with pytest.raises(ValueError):
        _parse_topics(response)


# ============================================================
# 12. Topic is not a string
# ============================================================

def test_topic_is_not_a_string():
    response = '{"topics": ["Backend API", 123, "Testing"]}'

    with pytest.raises(ValueError):
        _parse_topics(response)


# ============================================================
# 13. Topic is an empty string
# ============================================================

def test_empty_topic():
    response = '{"topics": ["Backend API", "", "Testing"]}'

    with pytest.raises(ValueError):
        _parse_topics(response)


# ============================================================
# 14. Topic contains only whitespace
# ============================================================

def test_whitespace_topic():
    response = '{"topics": ["Backend API", "   ", "Testing"]}'

    with pytest.raises(ValueError):
        _parse_topics(response)


# ============================================================
# 15. Topics should be stripped
# ============================================================

def test_topics_are_stripped():
    response = '{"topics": ["  Backend API  ", " Testing ", "Database"]}'

    result = _parse_topics(response)

    assert result == [
        "Backend API",
        "Testing",
        "Database"
    ]


# ============================================================
# 16. JSON array instead of JSON object
# ============================================================

def test_json_array_instead_of_object():
    response = '["Backend API", "Testing"]'

    with pytest.raises(ValueError):
        _parse_topics(response)


# ============================================================
# 17. Null topics
# ============================================================

def test_null_topics():
    response = '{"topics": null}'

    with pytest.raises(ValueError):
        _parse_topics(response)


# ============================================================
# 18. Empty response
# ============================================================

def test_empty_response():
    response = ""

    with pytest.raises(ValueError):
        _parse_topics(response)


# ============================================================
# 19. Realistic LLM response
# ============================================================

def test_realistic_meeting_topics():
    response = """```json
{
    "topics": [
        "Backend API development",
        "Dashboard integration",
        "Meeting summarization",
        "Testing"
    ]
}
```"""

    result = _parse_topics(response)

    assert result == [
        "Backend API development",
        "Dashboard integration",
        "Meeting summarization",
        "Testing"
    ]


# ============================================================
# Run all tests
# ============================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v"])