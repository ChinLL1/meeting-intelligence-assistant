"""Loader for the QMSum meeting benchmark.

Since we were not given meeting transcript data to work with, 
QMSum gives us human-annotated meeting transcripts. 

Source: https://github.com/Yale-LILY/QMSum (MIT licence). 
"""

import json
import re
import urllib.request
from pathlib import Path

# regex later used to remove tags like {vocalsound}, {disfmarker} etc
TAG_PATTERN = re.compile(r"\{[^}]+\}")

TREE_URL = "https://api.github.com/repos/Yale-LILY/QMSum/git/trees/main?recursive=1"
RAW_URL = "https://raw.githubusercontent.com/Yale-LILY/QMSum/main/{path}"
DATA_DIR = Path(__file__).parent / "data"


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


def download_split(split: str = "test", data_dir: Path = DATA_DIR) -> list[Path]:
    '''fetches files from internet to disk,  
    skips those requested folders that already exist on disk.
    '''
    out_dir = data_dir / split
    out_dir.mkdir(parents=True, exist_ok=True)

    with urllib.request.urlopen(TREE_URL) as response:
        tree = json.load(response)

    prefix = f"data/ALL/{split}/"
    remote_paths = [
        entry["path"]
        for entry in tree["tree"]
        if entry["type"] == "blob"
        and entry["path"].startswith(prefix)
        and entry["path"].endswith(".json")
    ]
    if not remote_paths:
        raise ValueError(f"No files found for split {split!r}")

    for remote_path in remote_paths:
        destination = out_dir / Path(remote_path).name
        if destination.exists():
            continue
        with urllib.request.urlopen(RAW_URL.format(path=remote_path)) as response:
            destination.write_bytes(response.read())

    return sorted(out_dir.glob("*.json"))


def load_split(split: str = "test", data_dir: Path = DATA_DIR) -> list[dict]:
    '''try to located requested folder, 
    if empty, call download_split() and load them into a list.
    '''
    paths = sorted((data_dir / split).glob("*.json"))
    if not paths:
        paths = download_split(split, data_dir)

    return [load_meeting(path) for path in paths]
