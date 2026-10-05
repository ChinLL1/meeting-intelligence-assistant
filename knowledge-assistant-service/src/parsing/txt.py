"""Parse transcripts that are plain lines of text into numbered turns: Otter .txt exports,
and the lines docx.py pulls out of Teams and Google Meet .docx downloads.

Two ways of naming the speaker are recognised, and a file is read as whichever one
labels more of its lines:

    header layout (Otter, Teams)          prefix layout (Google Meet, hand-typed)
        Sarah Hakim   0:59                    Tyler Wright: Welcome everybody.
        Alright, it is time to start.         Artur Troian: Hi everyone.
        So welcome everyone.

Title blocks and each tool's own boilerplate lines are dropped. A file with no speaker
labels at all still parses, as Unknown turns.
"""

import re

from .vtt import UNKNOWN, _speaker

# a speaker (optional), at least two spaces, then m:ss or h:mm:ss ending the line:
# "Sarah Hakim   0:59", "Unknown Speaker  1:16:14", or a bare "0:00" when names are off
HEADER = re.compile(r"^(?:(.*\S)\s{2,})?((?:\d{1,2}:)?\d{1,2}:\d{2})$")
# "Name: text". A time ("10:30") or a link ("https://") has no space after its colon
PREFIX = re.compile(r"^([^:]{1,60}):\s+(\S.*)$")
# a sentence can contain ": " too ("So the plan is this: we ship"); real names are short
MAX_NAME_WORDS = 6
# a line that is only a time: Google Meet prints one every five minutes
TIME_ONLY = re.compile(r"^(?:\d{1,2}:)?\d{1,2}:\d{2}$")
# lines the tools add themselves, never speech
BOILERPLATE = re.compile(
    r"^(?:.+ (?:started|stopped) transcription"             # Teams
    r"|Transcribed by https://otter\.ai"                    # Otter
    r"|Meeting ended after \d.*"                            # Google Meet
    r"|This editable transcript was computer generated.*"   # Google Meet
    r")$"
)
# "Date: 3 September" at the top of a hand-typed transcript is not somebody speaking
NOT_SPEAKERS = {"meeting title", "title", "date", "time", "participants", "attendees",
                "location", "agenda", "subject", "duration", "topic"}


def _seconds(stamp: str) -> float:
    """Convert "m:ss" or "h:mm:ss" to seconds."""
    total = 0
    for part in stamp.split(":"):
        total = total * 60 + int(part)
    return float(total)


def _prefix(line: str) -> tuple[str, str] | None:
    """Split "Name: text" into (name, text); None when the line does not start with a name."""
    match = PREFIX.match(line)
    if not match or len(match[1].split()) > MAX_NAME_WORDS:
        return None
    return match[1].strip(), match[2]


def _header_layout(lines: list[str]) -> list[dict]:
    """Otter and Teams: a "Name   time" line, then everything said until the next such line.

    Lines above the first header are the export's title block and are dropped. These
    exports give start times only, so a turn ends where the next one starts.
    """
    turns = []
    for line in lines:
        match = HEADER.match(line)
        if match:
            turns.append({"speaker": _speaker(match[1] or ""), "start": _seconds(match[2]),
                          "parts": []})
        elif turns:
            turns[-1]["parts"].append(line)

    spoken = [t for t in turns if t["parts"]]
    return [
        {
            "index": i,
            "speaker": turn["speaker"],
            "content": " ".join(" ".join(turn["parts"]).split()),
            "start": turn["start"],
            "end": spoken[i + 1]["start"] if i + 1 < len(spoken) else None,
        }
        for i, turn in enumerate(spoken)
    ]


def _prefix_layout(lines: list[str]) -> list[dict]:
    """Google Meet and hand-typed transcripts: every turn starts "Name: ".

    A line with no name continues the turn above it (a wrapped line). Lines above the first
    name are a title block and are dropped. If no line has a name, nothing is dropped and
    every line becomes an Unknown turn. This layout carries no per-turn times.
    """
    turns, unlabelled = [], []
    for line in lines:
        if TIME_ONLY.match(line):
            continue
        labelled = _prefix(line)
        if labelled is None:
            if turns:
                turns[-1]["content"] += " " + line
            else:
                unlabelled.append(line)
        elif labelled[0].lower() not in NOT_SPEAKERS:
            turns.append({"speaker": _speaker(labelled[0]), "content": labelled[1]})

    if not turns:
        turns = [{"speaker": UNKNOWN, "content": line} for line in unlabelled]
    return [
        {"index": i, "speaker": turn["speaker"], "content": " ".join(turn["content"].split()),
         "start": None, "end": None}
        for i, turn in enumerate(turns)
    ]


def parse_lines(lines: list[str]) -> list[dict]:
    """Turn the lines of a text transcript into turns shaped {index, speaker, content, start, end}.

    Blank lines and tool boilerplate are removed first, then the layout is chosen by
    counting which kind of speaker label appears on more lines.
    """
    lines = [line.strip() for line in lines]
    lines = [line for line in lines if line and not BOILERPLATE.match(line)]

    headers = sum(1 for line in lines if HEADER.match(line))
    prefixed = sum(1 for line in lines if _prefix(line))
    return _header_layout(lines) if headers > prefixed else _prefix_layout(lines)


def parse_txt(text: str) -> list[dict]:
    """Parse the text of a .txt transcript (Otter export, or plain "Name: text" lines)."""
    return parse_lines(text.splitlines())


OTTER_SAMPLE = """Vivica  0:00
Welcome back to the show. My name is Vivica.

Unknown Speaker  0:18
And I'm here too. The budget is the first item: we are over by 10%.

Vivica  1:04:05
Don't worry, though.

There's a happy ending.

Transcribed by https://otter.ai
"""

TEAMS_SAMPLE = """Weekly Sync-20250417_162900-Meeting Transcript
April 17, 2025, 4:29PM
25m 7s

Sydney Smith (She/Her) started transcription

Sarah Hakim   0:59
Alright, it is time to start.
So welcome everyone.

Sydney Smith (She/Her)   1:43
Hello, my name is Sydney.

Sarah Hakim   2:10

Sydney Smith (She/Her) stopped transcription
"""

MEET_SAMPLE = """Chain sync (2023-09-05 09:00 GMT-7) - Transcript
Attendees
Artur Troian, Tyler Wright
Transcript
00:00:00
Tyler Wright: Welcome everybody to the monthly meeting.
Artur Troian: Hi everyone. That was a success: no issues at all.
00:05:00
Tyler Wright: Thanks. Docs are at https://example.com/docs now.
Meeting ended after 00:07:49 👋
This editable transcript was computer generated and might contain errors. People can also change the text after it was created.
"""


def self_check() -> None:
    """local test of both layouts, on samples shaped like real Otter, Teams and Meet exports."""
    # Otter: two spaces before the time, hours optional, trailing spaces tolerated,
    # "Unknown Speaker" becomes Unknown, a colon inside the speech stays speech,
    # a paragraph with no header belongs to the speaker above, the footer is dropped
    turns = parse_txt(OTTER_SAMPLE)
    assert [(t["index"], t["speaker"]) for t in turns] == [(0, "Vivica"), (1, UNKNOWN), (2, "Vivica")], turns
    assert turns[1]["content"] == "And I'm here too. The budget is the first item: we are over by 10%.", turns[1]
    assert turns[2]["content"] == "Don't worry, though. There's a happy ending.", turns[2]
    assert [(t["start"], t["end"]) for t in turns] == [(0.0, 18.0), (18.0, 3845.0), (3845.0, None)], turns

    # Teams: the title block and started/stopped lines are dropped, the lines under a
    # header join into one turn, and a header with nothing said under it leaves no turn
    turns = parse_txt(TEAMS_SAMPLE)
    assert [(t["speaker"], t["content"]) for t in turns] == [
        ("Sarah Hakim", "Alright, it is time to start. So welcome everyone."),
        ("Sydney Smith (She/Her)", "Hello, my name is Sydney."),
    ], turns
    assert [(t["start"], t["end"]) for t in turns] == [(59.0, 103.0), (103.0, None)], turns

    # Otter with speaker names switched off: a bare time is a header with no name
    turns = parse_txt("0:00  \nHi, my name is Hannah.\n\n0:42\nThanks for listening.\n")
    assert [(t["speaker"], t["start"]) for t in turns] == [(UNKNOWN, 0.0), (UNKNOWN, 42.0)], turns

    # Google Meet: title, attendee list, five-minute markers and the footer are dropped;
    # a colon later in the sentence and the colon in a link are not speaker labels
    turns = parse_txt(MEET_SAMPLE)
    assert [(t["index"], t["speaker"]) for t in turns] == [
        (0, "Tyler Wright"), (1, "Artur Troian"), (2, "Tyler Wright")], turns
    assert turns[1]["content"] == "Hi everyone. That was a success: no issues at all.", turns[1]
    assert turns[2]["content"] == "Thanks. Docs are at https://example.com/docs now.", turns[2]
    assert all(t["start"] is None and t["end"] is None for t in turns), turns

    # hand-typed: metadata lines are not speakers, a wrapped line continues the speaker,
    # and a long sentence that happens to contain ": " does not become a name
    typed = ("Meeting Title: Weekly Project Sync\nDate: 3 September 2026\n"
             "Participants: Alice, Ben\n\n"
             "Alice: The backend API is complete\nand ready for testing.\n"
             "Ben: What I would say to everyone here today is this: ship it.\n")
    turns = parse_txt(typed)
    assert [(t["speaker"], t["content"]) for t in turns] == [
        ("Alice", "The backend API is complete and ready for testing."),
        ("Ben", "What I would say to everyone here today is this: ship it."),
    ], turns

    # no speaker labels anywhere: nothing is dropped, one Unknown turn per line
    turns = parse_txt("We met to talk about the budget.\n\nIt is over by 10%.\n")
    assert [(t["speaker"], t["content"]) for t in turns] == [
        (UNKNOWN, "We met to talk about the budget."), (UNKNOWN, "It is over by 10%.")], turns

    # windows line endings; an empty file and a boilerplate-only file give no turns
    assert [t["content"] for t in parse_txt("A: hi\r\nB: yo\r\n")] == ["hi", "yo"]
    assert parse_txt("") == []
    assert parse_txt("Transcribed by https://otter.ai\n") == []

    print("parse_txt passed all checks")


if __name__ == "__main__":
    self_check()
