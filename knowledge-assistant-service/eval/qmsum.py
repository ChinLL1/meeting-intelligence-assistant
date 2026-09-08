"""Loader for the QMSum meeting benchmark.

Since we were not given meeting transcript data to work with, 
QMSum gives us human-annotated meeting transcripts. Each specific query carries
`relevant_text_span` — the turn numbers that actually answer it. Those spans are our
retrieval ground truth: they let us measure a retriever instead of guessing at it.

Source: https://github.com/Yale-LILY/QMSum (MIT licence). 
"""

import json
import re

# regex later used to remove tags like {vocalsound}, {disfmarker} etc 
TAG_PATTERN = re.compile(r"\{[^}]+\}")


def clean_text(text: str) -> str:
    """Clean meeting transcript content, removing tags.

    Each tag removed will be replaced with one whitespace so the words beside will not 
    get glued together. if more than one tags consecutively, they will be condensed to 
    just one whitespace afterwards
    """
    return " ".join(TAG_PATTERN.sub(" ", text).split())


def parse_turns(meeting_transcripts: list[dict]) -> list[dict]:
    """Creates index based on position in the raw list
    and calls clean_text() on the content.

    Returns a list[dict].
    """
    return [
        {
            "index": i,
            "speaker": raw["speaker"],
            "content": clean_text(raw["content"]),
        }
        for i, raw in enumerate(meeting_transcripts)
    ]


def parse_queries(specific_query_list: list[dict]) -> list[dict]:
    """Rename keys to fit our context better, and converting span from string to int

    Error handling eg when start > end will be handled in parse_meeting()
    """
    return [
        {
            "question": raw["query"],
            "gold_answer": raw["answer"],
            "gold_spans": [
                (int(start), int(end)) for start, end in raw["relevant_text_span"]
            ],
        }
        for raw in specific_query_list
    ]


def gold_turns(query: dict) -> set[int]:
    """Convert [n, m] into {n, n + 1, ..., m - 1, m}
    """
    return {
        turn
        for start, end in query["gold_spans"]
        for turn in range(start, end + 1)
    }


def parse_meeting(meeting_id: str, raw: dict) -> dict:
    """Build one meeting from a parsed QMSum JSON file.
    """
    turns = parse_turns(raw["meeting_transcripts"])
    queries = parse_queries(raw["specific_query_list"])

    last = len(turns) - 1
    for query in queries:
        for start, end in query["gold_spans"]:
            assert 0 <= start <= end <= last, (
                f"{meeting_id}: span ({start}, {end}) outside 0..{last}"
            )

    return {"meeting_id": meeting_id, "turns": turns, "queries": queries}


def load_meeting(path) -> dict:
    """Read one QMSum file from disk.
    """
    with open(path, "r", encoding="utf-8") as f:
        return parse_meeting(path.stem, json.load(f))
