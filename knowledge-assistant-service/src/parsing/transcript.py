"""Single entry point for transcript uploads: pick a parser by file extension, then merge
consecutive turns from the same speaker.

Every parser returns turns shaped {index, speaker, content, start, end}, so nothing after
this point needs to know which format was uploaded.
"""

from pathlib import Path

from .vtt import UNKNOWN, parse_vtt

# kept equal to chunk_turns' max_words, so one turn always fits in one chunk
MAX_TURN_WORDS = 250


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
}


def parse_transcript(filename: str, data: bytes) -> dict:
    """
    Get the right parser depending on the input FILE TYPE. (because different file 
    have different formats so different parsers are needed to clean them)

    Output format:
        {format, turns, speakers_detected}
    Consecutive turns from one speaker are merged first (see _merge_speaker_runs).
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
    turns = _merge_speaker_runs(turns)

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

    # unsupported type, non-UTF-8 bytes, and a transcript with no speech are rejected
    for filename, data, expected in [
        ("notes.pdf", b"%PDF", "unsupported file type .pdf"),
        ("noextension", b"", "unsupported file type (none)"),
        ("meeting.vtt", b"WEBVTT\n\n\xff\xfe", "not UTF-8"),
        ("meeting.vtt", b"WEBVTT\n\n", "no speech"),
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
