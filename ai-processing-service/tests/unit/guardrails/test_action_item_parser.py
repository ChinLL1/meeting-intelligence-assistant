"""
Unit tests for the Action Item response parser guardrail.

Run with:
    pytest tests/unit/guardrails/test_action_item_parser.py -v

Purpose:
    This script tests whether the action-item guardrail correctly cleans,
    parses, and validates responses returned by the LLM before the results
    are returned through the Action Item API.

The tests cover:
    - Valid action-item JSON
    - Extra whitespace
    - Markdown code fences
    - Explanatory text before JSON
    - Explanatory text after JSON
    - Explanatory text before and after JSON
    - Empty action-item lists
    - Missing action_items field
    - Invalid JSON
    - Incorrect action_items data type
    - Missing required task field
    - Optional person field
    - Optional deadline field
    - Invalid field types

These are unit tests for the action-item guardrail.
They do NOT test Qwen3 itself or the actual FastAPI endpoint.
"""

import pytest

from src.services.actionItem_extractor import _parse_actions

# ============================================================
# 1. VALID ACTION ITEMS
# ============================================================

def test_valid_action_items():
    response = """
    {
        "action_items": [
            {
                "person": "Ben",
                "task": "Connect the dashboard to the API",
                "deadline": "Thursday"
            },
            {
                "person": "Chloe",
                "task": "Prepare test transcripts",
                "deadline": "Thursday"
            }
        ]
    }
    """

    result = _parse_actions(response)

    assert len(result) == 2

    assert result[0].person == "Ben"
    assert result[0].task == "Connect the dashboard to the API"
    assert result[0].deadline == "Thursday"

    assert result[1].person == "Chloe"
    assert result[1].task == "Prepare test transcripts"
    assert result[1].deadline == "Thursday"


# ============================================================
# 2. EXTRA WHITESPACE
# ============================================================

def test_action_items_with_whitespace():
    response = """

    {
        "action_items": [
            {
                "person": "Ben",
                "task": "Connect the dashboard to the API",
                "deadline": "Thursday"
            }
        ]
    }

    """

    result = _parse_actions(response)

    assert len(result) == 1
    assert result[0].task == "Connect the dashboard to the API"


# ============================================================
# 3. MARKDOWN CODE FENCE
# ============================================================

def test_action_items_with_markdown():
    response = """```json
{
    "action_items": [
        {
            "person": "Ben",
            "task": "Connect the dashboard to the API",
            "deadline": "Thursday"
        }
    ]
}
```"""

    result = _parse_actions(response)

    assert len(result) == 1
    assert result[0].person == "Ben"
    assert result[0].task == "Connect the dashboard to the API"
    assert result[0].deadline == "Thursday"


# ============================================================
# 4. EXPLANATORY TEXT BEFORE JSON
# ============================================================

def test_action_items_with_explanation_before_json():
    response = """Here are the action items identified from the meeting:

{
    "action_items": [
        {
            "person": "Ben",
            "task": "Connect the dashboard to the API",
            "deadline": "Thursday"
        }
    ]
}"""

    result = _parse_actions(response)

    assert len(result) == 1
    assert result[0].task == "Connect the dashboard to the API"


# ============================================================
# 5. EXPLANATORY TEXT AFTER JSON
# ============================================================

def test_action_items_with_explanation_after_json():
    response = """{
    "action_items": [
        {
            "person": "Chloe",
            "task": "Prepare test transcripts",
            "deadline": "Thursday"
        }
    ]
}

These are the identified action items."""

    result = _parse_actions(response)

    assert len(result) == 1
    assert result[0].task == "Prepare test transcripts"


# ============================================================
# 6. EXPLANATORY TEXT BEFORE AND AFTER JSON
# ============================================================

def test_action_items_with_explanation_around_json():
    response = """Sure! Here are the action items:

{
    "action_items": [
        {
            "person": "Ben",
            "task": "Connect the dashboard to the API",
            "deadline": "Thursday"
        }
    ]
}

I hope this helps."""

    result = _parse_actions(response)

    assert len(result) == 1


# ============================================================
# 7. EMPTY ACTION ITEMS
# ============================================================

def test_empty_action_items():
    response = '{"action_items": []}'

    result = _parse_actions(response)

    assert result == []


# ============================================================
# 8. OPTIONAL PERSON
# ============================================================

def test_action_item_without_person():
    response = """
    {
        "action_items": [
            {
                "task": "Review the API documentation",
                "deadline": "Friday"
            }
        ]
    }
    """

    result = _parse_actions(response)

    assert len(result) == 1
    assert result[0].person is None
    assert result[0].task == "Review the API documentation"
    assert result[0].deadline == "Friday"


# ============================================================
# 9. OPTIONAL DEADLINE
# ============================================================

def test_action_item_without_deadline():
    response = """
    {
        "action_items": [
            {
                "person": "Alice",
                "task": "Review the backend API"
            }
        ]
    }
    """

    result = _parse_actions(response)

    assert len(result) == 1
    assert result[0].person == "Alice"
    assert result[0].task == "Review the backend API"
    assert result[0].deadline is None


# ============================================================
# 10. PERSON AND DEADLINE BOTH OPTIONAL
# ============================================================

def test_action_item_with_only_task():
    response = """
    {
        "action_items": [
            {
                "task": "Review the meeting transcript"
            }
        ]
    }
    """

    result = _parse_actions(response)

    assert len(result) == 1
    assert result[0].person is None
    assert result[0].task == "Review the meeting transcript"
    assert result[0].deadline is None


# ============================================================
# 11. INVALID JSON
# ============================================================

def test_action_items_invalid_json():
    response = "This is not valid JSON."

    with pytest.raises(ValueError):
        _parse_actions(response)


# ============================================================
# 12. MISSING action_items FIELD
# ============================================================

def test_action_items_missing_field():
    response = """
    {
        "actions": [
            {
                "person": "Ben",
                "task": "Connect the dashboard to the API"
            }
        ]
    }
    """

    with pytest.raises(ValueError):
        _parse_actions(response)


# ============================================================
# 13. action_items IS NOT A LIST
# ============================================================

def test_action_items_wrong_type():
    response = """
    {
        "action_items": "Connect the dashboard to the API"
    }
    """

    with pytest.raises(ValueError):
        _parse_actions(response)


# ============================================================
# 14. MISSING REQUIRED task FIELD
# ============================================================

def test_action_item_missing_task():
    response = """
    {
        "action_items": [
            {
                "person": "Ben",
                "deadline": "Thursday"
            }
        ]
    }
    """

    with pytest.raises(Exception):
        _parse_actions(response)


# ============================================================
# 15. task IS NOT A STRING
# ============================================================

def test_action_item_task_wrong_type():
    response = """
    {
        "action_items": [
            {
                "person": "Ben",
                "task": 123,
                "deadline": "Thursday"
            }
        ]
    }
    """

    with pytest.raises(Exception):
        _parse_actions(response)


# ============================================================
# 16. person IS NOT A STRING
# ============================================================

def test_action_item_person_wrong_type():
    response = """
    {
        "action_items": [
            {
                "person": 123,
                "task": "Connect the dashboard to the API",
                "deadline": "Thursday"
            }
        ]
    }
    """

    with pytest.raises(Exception):
        _parse_actions(response)


# ============================================================
# 17. deadline IS NOT A STRING
# ============================================================

def test_action_item_deadline_wrong_type():
    response = """
    {
        "action_items": [
            {
                "person": "Ben",
                "task": "Connect the dashboard to the API",
                "deadline": 123
            }
        ]
    }
    """

    with pytest.raises(Exception):
        _parse_actions(response)


# ============================================================
# 18. NULL OPTIONAL FIELDS
# ============================================================

def test_action_item_optional_fields_can_be_null():
    response = """
    {
        "action_items": [
            {
                "person": null,
                "task": "Review the API",
                "deadline": null
            }
        ]
    }
    """

    result = _parse_actions(response)

    assert len(result) == 1
    assert result[0].person is None
    assert result[0].task == "Review the API"
    assert result[0].deadline is None


# ============================================================
# 19. REALISTIC LLM RESPONSE
# ============================================================

def test_realistic_meeting_action_items():
    response = """```json
{
    "action_items": [
        {
            "person": "Ben",
            "task": "Connect the dashboard to the API",
            "deadline": "Thursday"
        },
        {
            "person": "Chloe",
            "task": "Prepare test transcripts and verify the summary output",
            "deadline": "Thursday"
        }
    ]
}
```"""

    result = _parse_actions(response)

    assert len(result) == 2

    assert result[0].person == "Ben"
    assert result[0].task == "Connect the dashboard to the API"
    assert result[0].deadline == "Thursday"

    assert result[1].person == "Chloe"
    assert result[1].task == (
        "Prepare test transcripts and verify the summary output"
    )
    assert result[1].deadline == "Thursday"


# ============================================================
# RUN TESTS 
# ============================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v"])