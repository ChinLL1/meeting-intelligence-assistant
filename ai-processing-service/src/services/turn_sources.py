"""Link action items and decisions back to transcript turns.

The backend sends one line per turn, in order, so line 0 is turn 0. Numbering the lines lets
the language model name its sources, and the numbers it gives are checked here: it cannot
cite a line that does not exist.
"""

from src.schemas import Citation


def number_lines(transcript: str) -> str:
    """Put each line's number in front of it: "[12] Alice: We go with the second firm."""
    return "\n".join(f"[{index}] {line}" for index, line in enumerate(transcript.split("\n")))


def to_citations(turns: list, line_count: int) -> list[Citation]:
    """Turn the model's list of line numbers into merged ranges, dropping invalid numbers."""
    # bool is an int in Python, so it is excluded explicitly
    valid = sorted({t for t in turns
                    if isinstance(t, int) and not isinstance(t, bool) and 0 <= t < line_count})
    citations: list[Citation] = []
    for turn in valid:
        if citations and citations[-1].turn_end == turn - 1:
            citations[-1].turn_end = turn
        else:
            citations.append(Citation(turn_start=turn, turn_end=turn))
    return citations
