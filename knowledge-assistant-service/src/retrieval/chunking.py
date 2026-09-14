"""Converting turns in meeting transcript into chunks.

Rationale:  inidividual turns are too short for matching during search, 
            while the entire meeting is too broad to pinpoint an answer
"""


def _build_chunk(turns: list[dict]) -> dict:
    """helper function that converts a list of turns into a chunk.

    empty turns stay within range but excluded from content and speakers
    """
    spoken = [t for t in turns if t["content"].strip()]
    return {
        "turn_start": turns[0]["index"],
        "turn_end": turns[-1]["index"],
        "speakers": list(dict.fromkeys(t["speaker"] for t in spoken)),
        "content": "\n".join(f"{t['speaker']}: {t['content'].strip()}" for t in spoken),
    }


def chunk_turns(turns: list[dict], max_words: int = 250) -> list[dict]:
    """Convert turns into chunks with content size totalling <= max_words.

    If the content of a single turn alone somehow is longer than max_words, 
    that turn will be its own chunk

    Each chunk will record the turns it starts and end at, the speakers who spoke in 
    the chunk, and the content of these turns.
    """
    if max_words < 1:
        raise ValueError("max_words must be at least 1")

    chunks = []
    current = []
    current_words = 0
    previous_index = None

    for turn in turns:
        if previous_index is not None and turn["index"] != previous_index + 1:
            raise ValueError( # if current turn is not exactly previous turn index + 1, raise error
                f"turn {turn['index']} follows turn {previous_index}; "
                "indices must be consecutive"
            )
        previous_index = turn["index"]

        words = len(turn["content"].split())
        if current_words > 0 and current_words + words > max_words:
            chunks.append(_build_chunk(current))
            current = []
            current_words = 0

        current.append(turn)
        current_words += words

    if current:
        chunks.append(_build_chunk(current))

    return chunks


def retrieved_turns(chunks: list[dict]) -> set[int]:
    """convert chunks back into turn numbers for metrics.py to evaluate against answer key
    """
    return {
        turn
        for chunk in chunks
        for turn in range(chunk["turn_start"], chunk["turn_end"] + 1)
    }


def _make_turns(word_counts: list[int]) -> list[dict]:
    return [
        {"index": i, "speaker": f"S{i % 3}", "content": " ".join(["word"] * n)}
        for i, n in enumerate(word_counts)
    ]


def _assert_tiles(chunks: list[dict], turns: list[dict]) -> None:
    covered = []
    for chunk in chunks:
        assert chunk["turn_start"] <= chunk["turn_end"], (
            f"backwards chunk: {chunk['turn_start']} > {chunk['turn_end']}"
        )
        covered.extend(range(chunk["turn_start"], chunk["turn_end"] + 1))
    expected = [t["index"] for t in turns]
    assert covered == expected, (
        f"chunks cover {len(covered)} turns, expected {len(expected)} "
        "(a turn is missing, duplicated or out of order)"
    )


def self_check() -> None:
    """just for local testing on a mock meeting, nothign important
    """
    # 20 turns of 60 words, limit 250 -> chunks of 4 turns
    turns = _make_turns([60] * 20)
    chunks = chunk_turns(turns, max_words=250)
    _assert_tiles(chunks, turns)
    assert len(chunks) == 5, f"expected 5 chunks, got {len(chunks)}"
    for chunk in chunks:
        assert chunk["speakers"], "chunk has no speakers recorded"
        assert chunk["content"].strip(), "chunk has empty content"
        assert chunk["content"].startswith("S"), "content lines should start with the speaker"

    # empty meeting
    assert chunk_turns([]) == [], "empty input should give no chunks"

    # a turn exactly filling the limit stays with the previous one
    chunks = chunk_turns(_make_turns([125, 125]), max_words=250)
    assert len(chunks) == 1, "two turns summing exactly to the limit should share a chunk"

    # a single turn longer than the limit gets its own chunk instead of being dropped
    turns = _make_turns([10, 400, 10])
    chunks = chunk_turns(turns, max_words=250)
    _assert_tiles(chunks, turns)
    assert [(c["turn_start"], c["turn_end"]) for c in chunks] == [(0, 0), (1, 1), (2, 2)]

    # empty turns are covered by the range but left out of content and speakers
    turns = _make_turns([0, 0, 400])
    chunks = chunk_turns(turns, max_words=250)
    _assert_tiles(chunks, turns)
    assert len(chunks) == 1, "leading empty turns should join the next turn, not form a chunk"
    assert chunks[0]["speakers"] == ["S2"], f"got speakers {chunks[0]['speakers']}"
    assert chunks[0]["content"].count("\n") == 0, "empty turns should not add content lines"

    # turns that are not consecutive are rejected
    turns = _make_turns([10, 10, 10])
    turns[2]["index"] = 5
    try:
        chunk_turns(turns)
    except ValueError:
        pass
    else:
        raise AssertionError("non-consecutive indices should raise ValueError")

    # a non-positive limit is rejected
    try:
        chunk_turns(_make_turns([10]), max_words=0)
    except ValueError:
        pass
    else:
        raise AssertionError("max_words=0 should raise ValueError")

    print("chunk_turns passed all checks")


if __name__ == "__main__":
    self_check()
