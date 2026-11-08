"""Turn the turn numbers the model writes into citations the backend can show.

The answer prompt (prompt.py) tells the model to end each statement with the turns that
support it: "They chose the second firm [12]." or "[12-14]". This module reads those
markers back out of the answer:

    answer with markers  ->  clean answer  +  [{turn_start, turn_end}, ...]

A citation is kept only if it points at a turn the model was actually shown. A number the
model invented, or a turn from a part of the meeting it never saw, is dropped instead of
being passed on as a source.
"""

import re

# one marker: "[12]", "[12-14]", "[12, 15]" or "[12–14, 20]" (hyphen or en dash)
MARKER = re.compile(r"\[\s*(\d{1,6}(?:\s*[-–,]\s*\d{1,6})*)\s*\]")


def build_citations(answer: str, shown: set[int]) -> tuple[str, list[dict]]:
    """Read the markers out of the model's answer.

    shown is the set of turn numbers that were in the prompt. Returns the answer with the
    markers removed, and the cited turns as inclusive ranges in transcript order, with
    neighbouring turns joined: turns 12, 13, 14 and 20 become [{12..14}, {20..20}].
    """
    cited = set()
    for marker in MARKER.findall(answer):
        for part in marker.split(","):
            bounds = [int(number) for number in re.split(r"[-–]", part)]
            low, high = min(bounds), max(bounds)
            # looping over shown, not range(low, high), keeps a made-up "[0-999999]" cheap
            cited.update(turn for turn in shown if low <= turn <= high)

    citations = []
    for turn in sorted(cited):
        if citations and turn == citations[-1]["turn_end"] + 1:
            citations[-1]["turn_end"] = turn
        else:
            citations.append({"turn_start": turn, "turn_end": turn})

    # a marker is removed together with the spaces in front of it, so "firm [12]." becomes
    # "firm." and the rest of the sentence is left alone (".NET team [1]" stays ".NET team")
    text = re.sub(r"[ \t]*" + MARKER.pattern, "", answer)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    # "2 a.m.[5]." leaves two full stops once the marker has gone; an ellipsis is left alone
    text = re.sub(r"(?<!\.)\.\.(?!\.)", ".", text)
    return text.strip(), citations


def self_check() -> None:
    """local test of marker parsing, the shown-turns check and range merging."""
    shown = {10, 11, 12, 13, 14, 20, 21}

    # removing a marker after "a.m." must not leave two full stops; an ellipsis stays
    text, _ = build_citations("It moves at 2 a.m.[10]. Then... maybe [11].", shown)
    assert text == "It moves at 2 a.m. Then... maybe.", text

    # a single turn, and the marker and the space before the full stop are removed
    text, citations = build_citations("They chose the second firm [12].", shown)
    assert text == "They chose the second firm.", text
    assert citations == [{"turn_start": 12, "turn_end": 12}], citations

    # ranges, lists, an en dash, and neighbouring markers all end up as merged ranges
    text, citations = build_citations(
        "Bob will email them [13][14]. Budget is tight [10-11], see also [20, 21] and [12–13].", shown)
    assert text == "Bob will email them. Budget is tight, see also and.", text
    assert citations == [{"turn_start": 10, "turn_end": 14}, {"turn_start": 20, "turn_end": 21}], citations

    # turns the model was never shown are dropped: 99 is invented, and a range across a
    # gap keeps only its shown ends (15 to 19 were not in the prompt)
    _, citations = build_citations("Decided on Friday [99]. Confirmed later [14-20].", shown)
    assert citations == [{"turn_start": 14, "turn_end": 14}, {"turn_start": 20, "turn_end": 20}], citations

    # a backwards range still works, a huge one costs nothing, duplicates collapse
    _, citations = build_citations("A [12-10]. B [0-999999]. C [12].", {10, 11, 12})
    assert citations == [{"turn_start": 10, "turn_end": 12}], citations

    # brackets that are not turn markers stay in the text; line breaks in a list survive
    text, citations = build_citations("Two options [see slides]:\n- cheap one [10]\n- fast one [11]", shown)
    assert text == "Two options [see slides]:\n- cheap one\n- fast one", text
    assert citations == [{"turn_start": 10, "turn_end": 11}], citations

    # only the marker and the spaces before it go; a space that belongs to the sentence
    # stays (an earlier version turned "the .NET team" into "the.NET team")
    text, _ = build_citations("[10] The images move to the .NET team [11]. Done [12] !", shown)
    assert text == "The images move to the .NET team. Done !", text

    # no markers at all: the text is unchanged and there is nothing to cite
    assert build_citations("Nothing was decided.", shown) == ("Nothing was decided.", [])

    print("build_citations passed all checks")


if __name__ == "__main__":
    self_check()
