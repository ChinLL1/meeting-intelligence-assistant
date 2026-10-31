from concurrent.futures import ThreadPoolExecutor

from src.schemas import ProcessResponse

from .llm_service import generate_response
from .actionItem_extractor import ACTION_ITEM_JSON, ACTION_ITEM_RULES, _parse_actions, extract_actionItem
from .decision_extractor import DECISION_JSON, DECISION_RULES, _parse_decisions, extract_decision
from .summary_extractor import SUMMARY_JSON, SUMMARY_RULES, _parse_summary, generate_summary
from .topic_extractor import TOPIC_JSON, TOPIC_RULES, _parse_topics, extract_topics
from .turn_sources import number_lines, to_citations


# The combined call also asks where each action item and decision came from.
ACTION_ITEM_JSON_WITH_TURNS = ACTION_ITEM_JSON.replace(
    '"deadline": "..."', '"deadline": "...",\n            "turns": [12, 13]')
DECISION_JSON_WITH_TURNS = DECISION_JSON.replace(
    '"decision": "..."', '"decision": "...",\n            "turns": [40]')

TURN_RULES = """Every transcript line starts with its turn number in square brackets, for example [12].
For each action item and each decision, set "turns" to the numbers of the one to three lines that most directly state or agree it.
Use only numbers that appear in the transcript. Never write turn numbers inside any other field."""


def build_combined_prompt(transcript: str) -> str:
    """One prompt that asks for all four outputs, built from each extractor's own rules."""

    return f"""
You are a meeting intelligence assistant.

Read the meeting transcript once and complete the four tasks below.
Put all four results into a single JSON object.

### Task 1: "summary"
{SUMMARY_RULES}

### Task 2: "action_items"
{ACTION_ITEM_RULES}

### Task 3: "decisions"
{DECISION_RULES}

### Task 4: "topics"
{TOPIC_RULES}

### Source turns
{TURN_RULES}

Return JSON only—no Markdown, explanation, or code fence.
Return exactly this JSON shape:

{{
    {SUMMARY_JSON},
    {ACTION_ITEM_JSON_WITH_TURNS},
    {DECISION_JSON_WITH_TURNS},
    {TOPIC_JSON}
}}

Meeting transcript:
---
{number_lines(transcript)}
---
"""

# ACTIVE: used by /process (see `process_meeting = ...` at the bottom of this file).
# Chosen over the four-call version: 4x fewer LLM requests per meeting, and
# both versions passed the same integration tests.
def process_meeting_single_call(meeting_id: int, transcript: str) -> ProcessResponse:
    """Process a meeting with ONE LLM call.

    If one section is missing or invalid, only that section is retried
    with its own extractor.
    """

    # Build one prompt containing all four tasks (summary, action items,
    # decisions, topics) and send it to the LLM.
    # → calls generate_response → LLM Call (1)
    response = generate_response(build_combined_prompt(transcript))

    # For each section of the combined answer:
    #   - parse:    the guardrail that checks that section (no LLM call)
    #   - fallback: the single-task extractor, used only if that section is broken
    sections = {
        "summary": (_parse_summary, generate_summary),
        "action_items": (_parse_actions, extract_actionItem),
        "decisions": (_parse_decisions, extract_decision),
        "topics": (_parse_topics, extract_topics),
    }

    results = {}
    for name, (parse, fallback) in sections.items():
        try:
            # Every parser receives the SAME combined response and only reads
            # its own key (e.g. _parse_topics only looks at "topics").
            results[name] = parse(response)
        except ValueError as exc:
            # This section is missing or invalid (bad JSON, wrong type, etc.).
            # Retry only this section with its own extractor; the other
            # sections keep their results from the combined call.
            # → calls generate_response → extra LLM call (only when needed)
            print(f"Combined call: '{name}' invalid ({type(exc).__name__}: {exc}); retrying alone.")
            results[name] = fallback(transcript)

    # Check the turn numbers the model gave. A section that came from a single-task
    # fallback has none, so its items simply carry no citations.
    line_count = len(transcript.split("\n"))
    for item in [*results["action_items"], *results["decisions"]]:
        item.citations = to_citations(item.turns, line_count)

    # results has the keys summary, action_items, decisions, topics,
    # which are passed straight into ProcessResponse.
    return ProcessResponse(meeting_id=meeting_id, **results)


# NOT ACTIVE: kept for comparison and as a backup.
# To switch back, change the bottom of this file to:
#     process_meeting = process_meeting_four_calls
def process_meeting_four_calls(meeting_id: int, transcript: str) -> ProcessResponse:
    """4 LLM calls in parallel."""

    # Each extractor reads the same transcript and has no dependency on the
    # others, so they can run concurrently rather than waiting one-by-one.
    with ThreadPoolExecutor(max_workers=4) as executor:
        summary_task = executor.submit(generate_summary, transcript)            # → calls generate_response → LLM Call (1)
        action_items_task = executor.submit(extract_actionItem, transcript)     # → calls generate_response → LLM Call (2)
        decisions_task = executor.submit(extract_decision, transcript)          # → calls generate_response → LLM Call (3)
        topics_task = executor.submit(extract_topics, transcript)               # → calls generate_response → LLM Call (4)

        # .result() waits for each call to finish, then the four results
        # are combined into one response.
        return ProcessResponse(
            meeting_id=meeting_id,
            summary=summary_task.result(),
            action_items=action_items_task.result(),
            decisions=decisions_task.result(),
            topics=topics_task.result(),
        )


# /process uses this. Change to process_meeting_four_calls to switch back.
process_meeting = process_meeting_single_call
# process_meeting = process_meeting_four_calls