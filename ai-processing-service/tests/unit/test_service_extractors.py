"""Unit tests for extractor orchestration around the response parsers.

Run with:
    pytest tests/unit/test_service_extractors.py -v

These tests mock the LLM boundary and verify each extractor's normal result
and runtime fallback behavior. Response-shape edge cases belong in the
guardrail suite, and endpoint behavior belongs in integration tests.
"""

from src.services.actionItem_extractor import extract_actionItem
from src.services.decision_extractor import extract_decision
from src.services.summary_extractor import generate_summary
from src.services.topic_extractor import extract_topics


TRANSCRIPT = "Alice: We discussed the backend API."


def test_summary_extractor_returns_summary(monkeypatch):
    monkeypatch.setattr(
    "src.services.summary_extractor.generate_response",
        lambda prompt: '{"summary": "The team discussed the backend API."}',
    )

    assert generate_summary(TRANSCRIPT) == (
        "The team discussed the backend API."
    )


def test_summary_extractor_falls_back_for_invalid_response(monkeypatch):
    monkeypatch.setattr(
        "src.services.summary_extractor.generate_response",
        lambda prompt: '{"summary": ""}',
    )

    result = generate_summary(TRANSCRIPT)

    assert result == (
        "The transcript did not contain enough substantive discussion to summarize."
    )


def test_action_extractor_returns_action_items(monkeypatch):
    monkeypatch.setattr(
        "src.services.actionItem_extractor.generate_response",
        lambda prompt: '{"action_items": [{"task": "Review the API"}]}',
    )

    result = extract_actionItem(TRANSCRIPT)

    assert len(result) == 1
    assert result[0].task == "Review the API"


def test_action_extractor_returns_empty_list_for_invalid_response(monkeypatch):
    monkeypatch.setattr(
        "src.services.actionItem_extractor.generate_response",
        lambda prompt: "not valid JSON",
    )

    assert extract_actionItem(TRANSCRIPT) == []


def test_decision_extractor_returns_decisions(monkeypatch):
    monkeypatch.setattr(
        "src.services.decision_extractor.generate_response",
        lambda prompt: '{"decisions": [{"decision": "Use the backend API"}]}',
    )

    result = extract_decision(TRANSCRIPT)

    assert len(result) == 1
    assert result[0].decision == "Use the backend API"


def test_decision_extractor_returns_empty_list_for_invalid_response(monkeypatch):
    monkeypatch.setattr(
        "src.services.decision_extractor.generate_response",
        lambda prompt: "not valid JSON",
    )

    assert extract_decision(TRANSCRIPT) == []


def test_topic_extractor_returns_topics(monkeypatch):
    monkeypatch.setattr(
        "src.services.topic_extractor.generate_response",
        lambda prompt: '{"topics": ["Backend API"]}',
    )

    assert extract_topics(TRANSCRIPT) == ["Backend API"]


def test_topic_extractor_returns_empty_list_for_invalid_response(monkeypatch):
    monkeypatch.setattr(
        "src.services.topic_extractor.generate_response",
        lambda prompt: "not valid JSON",
    )

    assert extract_topics(TRANSCRIPT) == []
