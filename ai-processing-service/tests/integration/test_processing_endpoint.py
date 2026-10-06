"""
Integration test script for different meeting transcript types and scenarios.

Run with:
    pytest tests/integration/test_processing_endpoint.py -v

Run an individual test with:
    pytest tests/integration/test_processing_endpoint.py::test_questions_only -v
(Replace `test_questions_only` with the name of any test case
to run that test individually.)

Purpose:
    This script tests the AI Processing Service using different types of
    meeting transcripts to check whether it produces reasonable results.

The tests cover:
    - Normal project meeting
    - Meeting with no decisions
    - Meeting with no action items
    - Meeting with multiple decisions
    - Short meeting transcript
    - Meeting with multiple topics
    - Empty transcript
    - Questions-only transcript

These are integration tests that test the actual FastAPI endpoint and
AI processing workflow.

They test the AI Processing Service with Qwen3/Gemini and do NOT test individual
guardrail functions in isolation.
"""

import requests

AI_PROCESSING_URL = "http://localhost:8001/processing/process"


# ============================================================
# TEST 1: NORMAL PROJECT MEETING
# ============================================================

def test_normal_project_meeting():
    transcript = """
    Alice: The backend API is almost complete.
    Ben: I finished the dashboard design.
    Chloe: The summarization feature is working.

    Alice: We decided to use PostgreSQL for the database.
    Ben: I will connect the dashboard to the API by Thursday.
    Chloe: I will prepare test transcripts by Friday.
    """

    response = requests.post(
        AI_PROCESSING_URL,
        json={
            "meeting_id": 1,
            "transcript": transcript
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert "summary" in result
    assert "action_items" in result
    assert "decisions" in result
    assert "topics" in result


# ============================================================
# TEST 2: MEETING WITH NO DECISIONS
# ============================================================

def test_meeting_with_no_decisions():
    transcript = """
    Alice: I finished the backend API.
    Ben: I am still working on the dashboard.
    Chloe: I will test the summarization feature tomorrow.
    """

    response = requests.post(
        AI_PROCESSING_URL,
        json={
            "meeting_id": 2,
            "transcript": transcript
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert "decisions" in result
    assert result["decisions"] == []


# ============================================================
# TEST 3: MEETING WITH NO ACTION ITEMS
# ============================================================

def test_meeting_with_no_action_items():
    transcript = """
    Alice: The project is progressing well.
    Ben: The backend API is working correctly.
    Chloe: The team discussed the current project progress.
    """

    response = requests.post(
        AI_PROCESSING_URL,
        json={
            "meeting_id": 3,
            "transcript": transcript
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert "action_items" in result
    assert result["action_items"] == []


# ============================================================
# TEST 4: MEETING WITH MULTIPLE DECISIONS
# ============================================================

def test_meeting_with_multiple_decisions():
    transcript = """
    Alice: Should we use PostgreSQL for the database?
    Ben: Yes, I agree.
    Chloe: Agreed.

    Alice: Should we use React for the frontend?
    Ben: Yes, React makes sense.
    Chloe: I agree.

    Alice: Then we will use PostgreSQL and React.
    """

    response = requests.post(
        AI_PROCESSING_URL,
        json={
            "meeting_id": 4,
            "transcript": transcript
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert len(result["decisions"]) >= 1

    decision_text = " ".join(
        item["decision"] for item in result["decisions"]
    ).lower()

    assert "postgresql" in decision_text
    assert "react" in decision_text


# ============================================================
# TEST 5: SHORT MEETING
# ============================================================

def test_short_meeting():
    transcript = """
    Alice: Good morning everyone.
    Ben: Good morning.
    """

    response = requests.post(
        AI_PROCESSING_URL,
        json={
            "meeting_id": 5,
            "transcript": transcript
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert "summary" in result
    assert "action_items" in result
    assert "decisions" in result
    assert "topics" in result


# ============================================================
# TEST 6: LONGER MEETING WITH MULTIPLE TOPICS
# ============================================================

def test_meeting_with_multiple_topics():
    transcript = """
    Alice: Let's start with the backend API.
    Ben: The authentication endpoint is almost complete.

    Chloe: We also need to discuss the database.
    Alice: PostgreSQL is currently our preferred option.

    Ben: Moving on to the frontend, the dashboard is being redesigned.
    Chloe: The dashboard should display meeting summaries and action items.

    Alice: We also need to discuss testing.
    Ben: I will prepare integration tests.
    Chloe: I will prepare sample meeting transcripts.

    Alice: We agreed that PostgreSQL will be used for the database.
    """

    response = requests.post(
        AI_PROCESSING_URL,
        json={
            "meeting_id": 6,
            "transcript": transcript
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert len(result["topics"]) >= 2
    assert len(result["action_items"]) >= 1
    assert len(result["decisions"]) >= 1


# ============================================================
# TEST 7: EMPTY TRANSCRIPT
# ============================================================

def test_empty_transcript():
    response = requests.post(
        AI_PROCESSING_URL,
        json={
            "meeting_id": 7,
            "transcript": ""
        }
    )

    assert response.status_code == 422


# ============================================================
# TEST 8: TRANSCRIPT WITH QUESTIONS ONLY
# ============================================================

def test_questions_only():
    transcript = """
    Alice: Should we use PostgreSQL?
    Ben: What database should we use?
    Chloe: Do we want React for the frontend?
    """

    response = requests.post(
        AI_PROCESSING_URL,
        json={
            "meeting_id": 8,
            "transcript": transcript
        }
    )

    assert response.status_code == 200

    result = response.json()

    # Questions alone should not automatically become decisions.
    assert result["decisions"] == []