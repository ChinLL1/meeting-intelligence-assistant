"""Unit tests for linking action items and decisions to transcript turns. No real LLM is used.

Run with:
    pytest tests/unit/test_turn_sources.py -v
"""

import json

from src.schemas import Citation, ProcessResponse
from src.services import meeting_processor
from src.services.turn_sources import number_lines, to_citations

TRANSCRIPT = "Alice: We agreed to launch on Friday.\nBen: I will test the API by Thursday."


def _combined(action_turns, decision_turns) -> str:
    return json.dumps({
        "summary": "The team agreed to launch on Friday.",
        "action_items": [{"person": "Ben", "task": "Test the API", "deadline": "Thursday", "turns": action_turns}],
        "decisions": [{"decision": "Launch on Friday", "turns": decision_turns}],
        "topics": ["Launch date"],
    })


def _process(monkeypatch, response: str) -> ProcessResponse:
    monkeypatch.setattr(meeting_processor, "generate_response", lambda prompt: response)
    return meeting_processor.process_meeting_single_call(1, TRANSCRIPT)


def test_lines_are_numbered_from_zero():
    assert number_lines("a\nb") == "[0] a\n[1] b"


def test_prompt_shows_numbered_lines_and_asks_for_turns():
    prompt = meeting_processor.build_combined_prompt(TRANSCRIPT)
    assert "[0] Alice: We agreed" in prompt and "[1] Ben: I will test" in prompt
    assert '"turns"' in prompt


def test_neighbouring_turns_merge_and_invalid_ones_are_dropped():
    # 99 and -1 do not exist; "3" and True are not numbers; 5 is repeated
    assert to_citations([7, 5, 5, 6, 2, 99, -1, "3", True, None], 10) == [
        Citation(turn_start=2, turn_end=2), Citation(turn_start=5, turn_end=7)]
    assert to_citations([], 10) == []


def test_response_carries_citations_and_not_the_raw_numbers(monkeypatch):
    result = _process(monkeypatch, _combined([1], [0, 1]))
    body = result.model_dump()

    assert body["action_items"][0]["citations"] == [{"turn_start": 1, "turn_end": 1}]
    assert body["decisions"][0]["citations"] == [{"turn_start": 0, "turn_end": 1}]
    assert "turns" not in body["action_items"][0] and "turns" not in body["decisions"][0]


def test_a_made_up_turn_number_leaves_the_item_without_a_source(monkeypatch):
    result = _process(monkeypatch, _combined([500], []))
    assert result.action_items[0].citations == []
    assert result.action_items[0].task == "Test the API"


def test_an_answer_with_no_turns_still_works(monkeypatch):
    response = json.dumps({"summary": "s", "topics": [],
                           "action_items": [{"person": None, "task": "t", "deadline": None}],
                           "decisions": [{"decision": "d"}]})
    result = _process(monkeypatch, response)
    assert result.action_items[0].citations == [] and result.decisions[0].citations == []
