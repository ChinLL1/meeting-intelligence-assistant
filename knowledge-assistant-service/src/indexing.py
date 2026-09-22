"""Index one uploaded transcript: parse -> chunk -> embed -> store in Postgres.

Parsing and embedding finish before the database is touched, and the old copy of the
meeting is replaced inside one transaction, so a failed upload never leaves a meeting
half-indexed and re-uploading the same meeting id replaces it cleanly.
"""

from sqlalchemy import delete
from sqlalchemy.orm import Session

from .models import Chunk, Meeting, Turn
from .parsing.transcript import MAX_TURN_WORDS, parse_transcript
from .retrieval.chunking import chunk_turns
from .retrieval.dense import normalize


def index_meeting(session: Session, meeting_id: str, filename: str, data: bytes,
                  embedder) -> dict:
    """Parse, chunk, embed and store one meeting; return what the backend needs to keep.

    Raises ValueError (from the parser) for a file that cannot be indexed.
    """
    parsed = parse_transcript(filename, data)
    turns = parsed["turns"]
    chunks = chunk_turns(turns, max_words=MAX_TURN_WORDS)
    vectors = embedder.embed([c["content"] for c in chunks], task_type="RETRIEVAL_DOCUMENT")

    session.execute(delete(Meeting).where(Meeting.id == meeting_id))
    session.add(Meeting(
        id=meeting_id,
        filename=filename,
        format=parsed["format"],
        speakers_detected=parsed["speakers_detected"],
    ))
    # no relationship() is declared, so insert the meeting before rows that reference it
    session.flush()
    session.add_all(
        Turn(
            meeting_id=meeting_id,
            turn_index=t["index"],
            speaker=t["speaker"],
            content=t["content"],
            start_seconds=t["start"],
            end_seconds=t["end"],
        )
        for t in turns
    )
    session.add_all(
        Chunk(
            meeting_id=meeting_id,
            turn_start=c["turn_start"],
            turn_end=c["turn_end"],
            speakers=c["speakers"],
            content=c["content"],
            embedding=normalize(vector),
        )
        for c, vector in zip(chunks, vectors)
    )
    session.commit()

    return {
        "meeting_id": meeting_id,
        "format": parsed["format"],
        "speakers_detected": parsed["speakers_detected"],
        "chunks": len(chunks),
        "turns": turns,
    }
