"""Parse WebVTT (.vtt) transcripts exported by Zoom and Microsoft Teams into numbered turns.

Zoom writes the speaker into the caption text ("Name: text"); Teams uses voice tags
("<v Name>text</v>"). Cue identifiers, NOTE/STYLE/REGION blocks and formatting tags are
dropped. Spec: https://www.w3.org/TR/webvtt1/
"""

import html
import re

UNKNOWN = "Unknown"

TIMESTAMP = re.compile(r"(?:(\d+):)?(\d{2}):(\d{2})[.,](\d{3})")
VOICE_TAG = re.compile(r"<v(?:\.[^\s>]*)?(?:\s+([^>]*))?>")
TAG = re.compile(r"<[^>]*>")
SPEAKER_PREFIX = re.compile(r"^([^:<>]{1,60}):\s+(.*)$")
SKIPPED_BLOCKS = ("NOTE", "STYLE", "REGION")


def _seconds(stamp: str, line_no: int) -> float:
    """Convert a timestamp ("hh:mm:ss.ttt", or "mm:ss.ttt" with no hours) to seconds.

    Computed in whole milliseconds first, so 00:03.480 gives exactly 3.48.
    """
    match = TIMESTAMP.fullmatch(stamp)
    if not match:
        raise ValueError(f"line {line_no}: bad timestamp {stamp!r}")
    hours, minutes, seconds, millis = match.groups()
    whole = int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds)
    return (whole * 1000 + int(millis)) / 1000


def _parse_timing(line: str, line_no: int) -> tuple[float, float]:
    """Read start and end seconds from a "start --> end" line, ignoring cue settings after it."""
    start, _, rest = line.partition("-->")
    end = rest.split()[0] if rest.split() else ""
    return _seconds(start.strip(), line_no), _seconds(end, line_no)


def _clean(text: str) -> str:
    """Remove tags, decode HTML escapes like &amp; and collapse whitespace.

    Tags are removed before decoding, so an escaped "&lt;" in speech survives as "<".
    """
    return " ".join(html.unescape(TAG.sub("", text)).split())


def _speaker(name: str) -> str:
    """Tidy a speaker label; a blank label or Zoom's "Unknown Speaker" becomes UNKNOWN."""
    name = " ".join(html.unescape(name).split())
    if not name or name.lower() == "unknown speaker":
        return UNKNOWN
    return name


def _split_speakers(text: str) -> list[tuple[str, str]]:
    """Split one cue's text into (speaker, text) pairs.

    A cue may hold several Teams voice tags, so each <v> span becomes its own pair.
    Without voice tags, a Zoom "Name: " prefix names the speaker; with neither, UNKNOWN.
    Pairs left empty after cleaning are dropped.
    """
    if VOICE_TAG.search(text):
        parts = VOICE_TAG.split(text)
        pairs = [(UNKNOWN, parts[0])]
        pairs += [(_speaker(name or ""), said) for name, said in zip(parts[1::2], parts[2::2])]
    else:
        match = SPEAKER_PREFIX.match(text)
        pairs = [(_speaker(match[1]), match[2])] if match else [(UNKNOWN, text)]

    cleaned = [(speaker, _clean(said)) for speaker, said in pairs]
    return [(speaker, said) for speaker, said in cleaned if said]


def _blocks(lines: list[str]):
    """Yield (first line number, lines) for each run of non-blank lines.

    Line numbers start at 1 so error messages match what an editor shows.
    """
    block, start_no = [], 0
    for line_no, line in enumerate(lines, start=1):
        if line.strip():
            if not block:
                start_no = line_no
            block.append(line)
        elif block:
            yield start_no, block
            block = []
    if block:
        yield start_no, block


def parse_vtt(text: str) -> list[dict]:
    """
    Handles Zoom and Team's transcript format for speaker names. 
        Zoom uses Name: text
        Teams uses <v Name>
    Cleans up other odd formatting patterns too.
    Outputs in this format:
        {index, speaker, content, start, end}
    Raises ValueError if the first line is not WEBVTT or a timestamp is malformed.
    """
    lines = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines[0].startswith("WEBVTT"):
        raise ValueError("not a WebVTT file: first line must start with WEBVTT")

    cues = []
    for block_no, (start_no, block) in enumerate(_blocks(lines)):
        if block_no == 0:
            block, start_no = block[1:], start_no + 1
            if not any("-->" in line for line in block):
                continue
        elif block[0].split()[0] in SKIPPED_BLOCKS:
            continue

        # anything above the timing line is a cue id, never speech
        timing_at = next((i for i, line in enumerate(block) if "-->" in line), None)
        if timing_at is None:
            # Teams via Microsoft Graph puts a cue's text in its own block after the timing
            if cues and cues[-1]["text"] is None:
                cues[-1]["text"] = " ".join(block)
            else:
                cues.append({"start": None, "end": None, "text": " ".join(block)})
            continue

        start, end = _parse_timing(block[timing_at], start_no + timing_at)
        text_lines = block[timing_at + 1:]
        cues.append({"start": start, "end": end, "text": " ".join(text_lines) or None})

    turns = []
    for cue in cues:
        for speaker, said in _split_speakers(cue["text"] or ""):
            turns.append({
                "index": len(turns),
                "speaker": speaker,
                "content": said,
                "start": cue["start"],
                "end": cue["end"],
            })
    return turns


ZOOM_SAMPLE = """WEBVTT

1
00:00:03.480 --> 00:00:05.910
Tan Wei Ming: Okay, let's get started.

2
00:00:06.120 --> 00:00:09.300
Sarah O'Neill: Sure. First item is the budget: we're over by 10%.

3
00:00:09.500 --> 00:00:11.000
Unknown Speaker: Can everyone hear me?
"""

TEAMS_SAMPLE = """WEBVTT

NOTE exported from Microsoft Teams

50622ea5-f75e-4a9e-9d05-7b5298c9672f/9-0
00:00:01.000 --> 00:00:04.000 align:start position:10%
<v Sarah O&#39;Neill>We ship on Friday &amp; not before.</v>

50622ea5-f75e-4a9e-9d05-7b5298c9672f/10-0
00:05.000 --> 00:07.500
<v Tan Wei Ming>Agreed.
Let's lock it.
"""


def self_check() -> None:
    """
    local test on mock transcript.
    """
    # Zoom: speaker is a "Name: " prefix, numeric cue ids are not speech,
    # a colon later in the sentence stays content, "Unknown Speaker" becomes Unknown
    turns = parse_vtt(ZOOM_SAMPLE)
    assert [t["speaker"] for t in turns] == ["Tan Wei Ming", "Sarah O'Neill", UNKNOWN], turns
    assert turns[1]["content"] == "Sure. First item is the budget: we're over by 10%.", turns[1]
    assert [t["index"] for t in turns] == [0, 1, 2]
    assert (turns[0]["start"], turns[0]["end"]) == (3.48, 5.91), turns[0]

    # Teams: uuid cue ids are not speech, NOTE blocks skipped, cue settings ignored,
    # html escapes decoded, missing </v> tolerated, hour-less timestamps, wrapped lines joined
    turns = parse_vtt(TEAMS_SAMPLE)
    assert len(turns) == 2, turns
    assert turns[0]["speaker"] == "Sarah O'Neill", turns[0]
    assert turns[0]["content"] == "We ship on Friday & not before.", turns[0]
    assert turns[1]["content"] == "Agreed. Let's lock it.", turns[1]
    assert (turns[1]["start"], turns[1]["end"]) == (5.0, 7.5), turns[1]
    assert all("50622ea5" not in t["content"] for t in turns), "cue id leaked into content"

    # Teams via Graph: timing and text arrive as separate blocks
    split = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000\n\n<v Alice>Hi.</v>\n\n" \
            "00:00:03.000 --> 00:00:05.000\n\n<v Bob>Hello.</v>\n"
    turns = parse_vtt(split)
    assert [(t["speaker"], t["content"], t["start"]) for t in turns] == [
        ("Alice", "Hi.", 1.0), ("Bob", "Hello.", 3.0)], turns

    # two voices in one cue become two turns, one per speaker
    turns = parse_vtt("WEBVTT\n\n00:01.000 --> 00:02.000\n<v A>Yes.</v> <v B>No.</v>\n")
    assert [(t["speaker"], t["content"]) for t in turns] == [("A", "Yes."), ("B", "No.")], turns

    # no speaker label at all: one Unknown turn per cue; a time in the text is not a label
    turns = parse_vtt("WEBVTT\n\n00:01.000 --> 00:02.000\nmeet at 10:30 then\n")
    assert [(t["speaker"], t["content"]) for t in turns] == [(UNKNOWN, "meet at 10:30 then")]

    # windows line endings, byte order mark, and empty cues produce no turns
    crlf = "﻿WEBVTT\r\n\r\n00:01.000 --> 00:02.000\r\nA: hi\r\n\r\n" \
           "00:02.000 --> 00:03.000\r\n<v B></v>\r\n"
    turns = parse_vtt(crlf)
    assert [(t["speaker"], t["content"]) for t in turns] == [("A", "hi")], turns

    # a cue straight after the header, with no blank line, is still read
    turns = parse_vtt("WEBVTT\n00:01.000 --> 00:02.000\nA: hi\n")
    assert [(t["speaker"], t["content"]) for t in turns] == [("A", "hi")], turns

    # not a vtt file, and a malformed timestamp, are rejected with a clear message
    for bad, expected in [("A: hi", "WEBVTT"), ("WEBVTT\n\n1:2 --> 00:03.000\nhi", "line 3")]:
        try:
            parse_vtt(bad)
        except ValueError as error:
            assert expected in str(error), error
        else:
            raise AssertionError(f"{bad!r} should raise ValueError")

    print("parse_vtt passed all checks")


if __name__ == "__main__":
    self_check()
