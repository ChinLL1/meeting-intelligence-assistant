"""Unit tests for the single-call /process logic. No real LLM is used.

Run with:
    pytest tests/unit/test_single_call_processor.py -v
"""

import json

from src.services import meeting_processor

TRANSCRIPT = "Alice: We agreed to launch on Friday. Ben: I will test the API by Thursday."

GOOD_COMBINED = json.dumps({
    "summary": "The team agreed to launch on Friday.",
    "action_items": [{"person": "Ben", "task": "Test the API", "deadline": "Thursday"}],
    "decisions": [{"decision": "Launch on Friday"}],
    "topics": ["Launch date"],
})


def _fake_llm(monkeypatch, response: str) -> list[str]:
    """Replace the LLM with a fake that always returns `response`; return the list of prompts sent."""
    prompts = []

    def fake(prompt):
        prompts.append(prompt)
        return response

    monkeypatch.setattr(meeting_processor, "generate_response", fake)
    return prompts


def test_valid_answer_uses_exactly_one_call(monkeypatch):
    prompts = _fake_llm(monkeypatch, GOOD_COMBINED)

    result = meeting_processor.process_meeting_single_call(7, TRANSCRIPT)

    assert len(prompts) == 1
    assert result.meeting_id == 7
    assert result.summary == "The team agreed to launch on Friday."
    assert result.action_items[0].person == "Ben"
    assert result.decisions[0].decision == "Launch on Friday"
    assert result.topics == ["Launch date"]


def test_combined_prompt_contains_all_four_tasks_and_transcript():
    prompt = meeting_processor.build_combined_prompt(TRANSCRIPT)

    for key in ('"summary"', '"action_items"', '"decisions"', '"topics"'):
        assert key in prompt
    assert TRANSCRIPT in prompt


def test_empty_lists_are_valid_and_not_retried(monkeypatch):
    prompts = _fake_llm(monkeypatch, json.dumps({
        "summary": "Brief check-in.", "action_items": [], "decisions": [], "topics": [],
    }))
    monkeypatch.setattr(meeting_processor, "extract_decision",
                        lambda t: (_ for _ in ()).throw(AssertionError("should not retry")))

    result = meeting_processor.process_meeting_single_call(1, TRANSCRIPT)

    assert len(prompts) == 1
    assert result.decisions == []


def test_only_the_broken_section_is_retried(monkeypatch):
    broken = json.loads(GOOD_COMBINED)
    del broken["topics"]
    _fake_llm(monkeypatch, json.dumps(broken))

    retried = []
    monkeypatch.setattr(meeting_processor, "extract_topics",
                        lambda t: retried.append("topics") or ["Retried topic"])

    result = meeting_processor.process_meeting_single_call(1, TRANSCRIPT)

    assert retried == ["topics"]
    assert result.topics == ["Retried topic"]
    assert result.summary == "The team agreed to launch on Friday."   # others kept


def test_non_json_answer_retries_every_section(monkeypatch):
    _fake_llm(monkeypatch, "Sorry, I cannot help with that.")
    monkeypatch.setattr(meeting_processor, "generate_summary", lambda t: "Fallback summary")
    monkeypatch.setattr(meeting_processor, "extract_actionItem", lambda t: [])
    monkeypatch.setattr(meeting_processor, "extract_decision", lambda t: [])
    monkeypatch.setattr(meeting_processor, "extract_topics", lambda t: ["Fallback"])

    result = meeting_processor.process_meeting_single_call(1, TRANSCRIPT)

    assert result.summary == "Fallback summary"
    assert result.topics == ["Fallback"]