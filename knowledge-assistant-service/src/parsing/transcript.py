"""Single entry point for transcript uploads: pick a parser by file extension, then merge
consecutive turns from the same speaker.

Every parser returns turns shaped {index, speaker, content, start, end}, so nothing after
this point needs to know which format was uploaded.
"""

import re
from pathlib import Path

from .docx import _docx, parse_docx
from .txt import parse_txt
from .vtt import UNKNOWN, parse_vtt

# kept equal to chunk_turns' max_words, so one turn always fits in one chunk
MAX_TURN_WORDS = 250
# where a long turn may be cut: after a full stop, ! or ? that is followed by a space
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _split_long_turns(turns: list[dict], max_words: int = MAX_TURN_WORDS) -> list[dict]:
    """Cut a turn longer than max_words into several turns, at sentence ends.

    Otter and Teams .docx write a whole monologue under one speaker line (890 words in one
    real Teams export), which would be one oversized chunk and one very coarse citation.
    Sentences are packed greedily up to max_words. Only the first piece keeps the start
    time and only the last keeps the end time, because the times in between are unknown.
    A turn with no sentence breaks cannot be cut and is kept whole.
    """
    result = []
    for turn in turns:
        if len(turn["content"].split()) <= max_words:
            result.append(turn)
            continue

        pieces, current = [], ""
        for sentence in SENTENCE_END.split(turn["content"]):
            if current and len(current.split()) + len(sentence.split()) > max_words:
                pieces.append(current)
                current = sentence
            else:
                current = f"{current} {sentence}".strip()
        pieces.append(current)

        for i, piece in enumerate(pieces):
            result.append({
                **turn,
                "content": piece,
                "start": turn["start"] if i == 0 else None,
                "end": turn["end"] if i == len(pieces) - 1 else None,
            })
    return result


def _merge_speaker_runs(turns: list[dict], max_words: int = MAX_TURN_WORDS) -> list[dict]:
    """
    joins consecutive TURNS from the same speaker, but stops if before going 
    beyond MAX_TURN_WORDS.

    Renumbers turns.
    """
    merged = []
    for turn in turns:
        last = merged[-1] if merged else None
        if (last and last["speaker"] == turn["speaker"]
                and len(last["content"].split()) + len(turn["content"].split()) <= max_words):
            last["content"] += " " + turn["content"]
            if turn["end"] is not None:
                last["end"] = turn["end"]
        else:
            merged.append({**turn, "index": len(merged)})
    return merged


def _decode(data: bytes) -> str:
    """Decode uploaded bytes as UTF-8, dropping a leading byte order mark if present."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("file is not UTF-8 text") from None


PARSERS = {
    ".vtt": lambda data: parse_vtt(_decode(data)),
    ".txt": lambda data: parse_txt(_decode(data)),
    # a .docx is a zip archive, not text, so its parser takes the raw bytes
    ".docx": parse_docx,
}


def parse_transcript(filename: str, data: bytes) -> dict:
    """
    Get the right parser depending on the input FILE TYPE. (because different file 
    have different formats so different parsers are needed to clean them)

    Output format:
        {format, turns, speakers_detected}
    Overlong turns are cut at sentence ends first (see _split_long_turns), then
    consecutive turns from one speaker are merged (see _merge_speaker_runs).
    Raises ValueError for an unsupported file type, non-UTF-8 text, or no speech.
    """
    suffix = Path(filename).suffix.lower()
    parser = PARSERS.get(suffix)
    if parser is None:
        supported = ", ".join(sorted(PARSERS))
        raise ValueError(f"unsupported file type {suffix or '(none)'}; supported: {supported}")

    turns = parser(data)
    if not turns:
        raise ValueError("no speech found in transcript")
    turns = _merge_speaker_runs(_split_long_turns(turns))

    return {
        "format": suffix[1:],
        "turns": turns,
        "speakers_detected": any(t["speaker"] != UNKNOWN for t in turns),
    }


def _vtt(*cues: tuple[str, str]) -> bytes:
    """Build a Zoom-style .vtt file with one second per (speaker, text) cue."""
    blocks = [f"{i}\n00:00:{i:02d}.000 --> 00:00:{i + 1:02d}.000\n{speaker}: {text}\n"
              for i, (speaker, text) in enumerate(cues)]
    return ("WEBVTT\n\n" + "\n".join(blocks)).encode()


def self_check() -> None:
    """local test of file-type dispatch, speaker merging and rejected uploads."""
    # file type comes from the extension, case-insensitively; BOM stripped on decode
    result = parse_transcript("Weekly Sync.VTT", "﻿WEBVTT\n\n00:01.000 --> 00:02.000\nA: hi\n".encode())
    assert result["format"] == "vtt", result
    assert result["speakers_detected"] is True, result
    assert [(t["speaker"], t["content"]) for t in result["turns"]] == [("A", "hi")], result

    # a file with no speaker labels still parses, but is flagged
    result = parse_transcript("captions.vtt", b"WEBVTT\n\n00:01.000 --> 00:02.000\nhello\n")
    assert result["speakers_detected"] is False, result

    # consecutive cues from one speaker merge into one turn spanning their times;
    # a speaker change starts a new turn, and indices stay consecutive
    result = parse_transcript("m.vtt", _vtt(("A", "one"), ("A", "two"), ("B", "three"), ("A", "four")))
    turns = result["turns"]
    assert [(t["index"], t["speaker"], t["content"]) for t in turns] == [
        (0, "A", "one two"), (1, "B", "three"), (2, "A", "four")], turns
    assert (turns[0]["start"], turns[0]["end"]) == (0.0, 2.0), turns[0]

    # a run stops merging once it would pass MAX_TURN_WORDS
    words = " ".join(["w"] * 100)
    turns = parse_transcript("m.vtt", _vtt(("A", words), ("A", words), ("A", words)))["turns"]
    assert [len(t["content"].split()) for t in turns] == [200, 100], turns

    # a single cue longer than the cap is kept whole, not dropped or cut
    turns = parse_transcript("m.vtt", _vtt(("A", "x"), ("A", " ".join(["w"] * 300))))["turns"]
    assert [len(t["content"].split()) for t in turns] == [1, 300], turns

    # .txt and .docx go to their own parsers and come back in the same shape
    result = parse_transcript("otter.txt", b"Alice  0:05\nHello there.\n\nBob  0:09\nHi.\n")
    assert result["format"] == "txt" and result["speakers_detected"] is True, result
    assert [(t["index"], t["speaker"], t["content"], t["start"], t["end"]) for t in result["turns"]] == [
        (0, "Alice", "Hello there.", 5.0, 9.0), (1, "Bob", "Hi.", 9.0, None)], result
    result = parse_transcript("Teams.DOCX", _docx("Alice   0:05\nHello there.", "Bob   0:09\nHi."))
    assert result["format"] == "docx", result
    assert [(t["speaker"], t["content"]) for t in result["turns"]] == [
        ("Alice", "Hello there."), ("Bob", "Hi.")], result

    # a monologue under one speaker line is cut at sentence ends so no turn passes the cap;
    # only the first piece keeps the start time and only the last keeps the end time
    sentence = " ".join(["word"] * 59) + " end."
    monologue = f"Alice  1:00\n{' '.join([sentence] * 10)}\n\nBob  9:00\nThanks.\n".encode()
    turns = parse_transcript("talk.txt", monologue)["turns"]
    assert [(t["speaker"], len(t["content"].split())) for t in turns] == [
        ("Alice", 240), ("Alice", 240), ("Alice", 120), ("Bob", 1)], turns
    assert [(t["start"], t["end"]) for t in turns] == [
        (60.0, None), (None, None), (None, 540.0), (540.0, None)], turns
    assert all(t["content"].endswith(".") for t in turns), "pieces should end at a sentence"
    assert [t["index"] for t in turns] == [0, 1, 2, 3], turns

    # unsupported type, non-UTF-8 bytes, and a transcript with no speech are rejected
    for filename, data, expected in [
        ("notes.pdf", b"%PDF", "unsupported file type .pdf"),
        ("noextension", b"", "unsupported file type (none)"),
        ("meeting.vtt", b"WEBVTT\n\n\xff\xfe", "not UTF-8"),
        ("meeting.vtt", b"WEBVTT\n\n", "no speech"),
        ("meeting.txt", b"\xff\xfe", "not UTF-8"),
        ("meeting.txt", b"Transcribed by https://otter.ai\n", "no speech"),
        ("meeting.docx", b"this is not a zip archive", "not a valid .docx"),
        ("meeting.docx", _docx("", "   "), "no speech"),
    ]:
        try:
            parse_transcript(filename, data)
        except ValueError as error:
            assert expected in str(error), error
        else:
            raise AssertionError(f"{filename} should raise ValueError")

    print("parse_transcript passed all checks")


if __name__ == "__main__":
    self_check()
