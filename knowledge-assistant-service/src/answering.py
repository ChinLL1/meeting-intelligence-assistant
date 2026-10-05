"""Answer one question about one meeting: rewrite -> retrieve -> prompt -> generate -> cite.

    1. rewrite   a follow-up ("who owns that?") is rewritten to stand on its own, using the
                 conversation so far. Skipped when there is no conversation.
    2. retrieve  the question is embedded and the meeting's best chunks are found
                 (retrieval/search.py)
    3. prompt    the turns inside those chunks go into a prompt that tells the model to use
                 only them, and to say NO_ANSWER if they do not hold the answer
                 (generation/prompt.py)
    4. generate  one model call (generation/llm.py)
    5. cite      the model's [turn] markers become citations, checked against the turns it
                 was shown (generation/citations.py)

The model never sees the whole meeting, only the retrieved turns, so an answer can only
be as good as step 2.
"""

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .generation.citations import build_citations
from .generation.prompt import (
    ANSWER_INSTRUCTIONS,
    NO_ANSWER,
    REWRITE_INSTRUCTIONS,
    build_prompt,
    build_rewrite_prompt,
)
from .models import Meeting, Turn
from .retrieval.dense import normalize
from .retrieval.search import search_chunks

NOT_FOUND = "I couldn't find that in this meeting's transcript."


def answer_from_turns(question: str, turns: list[dict], generator) -> tuple[str, list[dict]]:
    """Steps 3 to 5: prompt, generate, cite. Returns (answer, citations).

    turns are {index, speaker, content}, in transcript order: everything the model is
    allowed to see. The evaluation calls this directly with turns it retrieved in memory,
    so it measures the same prompt and the same citation rules the service uses.
    """
    reply = generator.generate(ANSWER_INSTRUCTIONS, build_prompt(question, turns))
    if NO_ANSWER in reply:
        return NOT_FOUND, []
    return build_citations(reply, shown={turn["index"] for turn in turns})


def answer_question(session: Session, meeting_id: str, question: str, history: list[dict],
                    embedder, generator) -> dict | None:
    """Answer a question from one meeting's transcript; None if the meeting is not indexed.

    history is the earlier conversation, [{role, content}], oldest first. Returns
    {answer, citations, standalone_question, retrieved}: citations are inclusive turn
    ranges, standalone_question is the question that was actually searched and answered,
    and retrieved lists the turn ranges given to the model (the evaluation uses it).
    Raises GenerationError when no model can be reached.
    """
    if session.get(Meeting, meeting_id) is None:
        return None

    if history:
        question = generator.generate(REWRITE_INSTRUCTIONS, build_rewrite_prompt(question, history))

    vector = normalize(embedder.embed([question], task_type="RETRIEVAL_QUERY")[0])
    chunks = search_chunks(session, meeting_id, question, vector)

    # chunks say which turns to show; the turns table has them one by one with their numbers
    in_a_chunk = or_(*(Turn.turn_index.between(c["turn_start"], c["turn_end"]) for c in chunks))
    turns = session.scalars(
        select(Turn).where(Turn.meeting_id == meeting_id, in_a_chunk).order_by(Turn.turn_index)
    ).all()

    answer, citations = answer_from_turns(question, [
        {"index": t.turn_index, "speaker": t.speaker, "content": t.content} for t in turns
    ], generator)

    return {
        "answer": answer,
        "citations": citations,
        "standalone_question": question,
        "retrieved": [{"turn_start": c["turn_start"], "turn_end": c["turn_end"]} for c in chunks],
    }
