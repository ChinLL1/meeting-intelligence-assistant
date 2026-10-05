"""Knowledge Assistant Service endpoints.

POST   /index                 upload a transcript file and make it searchable
POST   /ask                   answer a question about one meeting, with citations
DELETE /meetings/{meeting_id} remove a meeting and everything derived from it
GET    /health                service and database check, for Docker and the backend
"""

from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .answering import answer_question
from .db import get_session
from .generation.llm import GeminiGenerator, GenerationError
from .indexing import index_meeting
from .models import Meeting
from .retrieval.dense import BGEEmbedder

# letters, digits, - and _ only: covers UUIDs and numeric ids, and keeps every id
# usable in the DELETE /meetings/{meeting_id} path ("team/42" would not be)
MEETING_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


@lru_cache
def get_embedder() -> BGEEmbedder:
    """Load BGE-M3 once per process. Caching is off: the vectors live in pgvector."""
    return BGEEmbedder(cache_path=None)


@lru_cache
def get_generator() -> GeminiGenerator:
    """Connect to Gemini once per process, on the first question rather than at startup:
    uploads and health checks keep working on a machine with no API key."""
    return GeminiGenerator()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # load the model at startup so the first upload isn't slow; tests swap in a fake
    if get_embedder not in app.dependency_overrides:
        get_embedder()
    yield


app = FastAPI(
    title="Knowledge Assistant Service",
    description="Knowledge Assistant Service for the Meeting Intelligence Assistant",
    version="1.0.0",
    lifespan=lifespan,
)


class TurnOut(BaseModel):
    index: int
    speaker: str
    content: str
    start: float | None
    end: float | None


class IndexResponse(BaseModel):
    meeting_id: str
    format: str
    speakers_detected: bool
    chunks: int
    turns: list[TurnOut]


class HistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class AskRequest(BaseModel):
    meeting_id: str = Field(pattern=MEETING_ID_PATTERN)
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    # the conversation before this question, oldest first; empty for a first question
    history: list[HistoryMessage] = []


class Citation(BaseModel):
    # inclusive, zero-based turn range: the same numbering /index returned
    turn_start: int
    turn_end: int


class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    # the question that was searched and answered; differs from the one asked when a
    # follow-up was rewritten to stand on its own
    standalone_question: str
    # the chunks the model was given, best match first: what the answer could draw on,
    # as opposed to citations, which are what it actually pointed at
    retrieved: list[Citation]


@app.exception_handler(GenerationError)
def generation_unavailable(request: Request, error: GenerationError):
    """503 when no language model can be reached (no key, quota used up, all models down)."""
    return JSONResponse(status_code=503, content={"detail": f"answer generation unavailable: {error}"})


@app.get("/")
def root():
    return {
        "message": "Knowledge Assistant Service is running"
    }


@app.get("/health")
def health(session: Annotated[Session, Depends(get_session)]):
    """200 when the service can reach Postgres, 503 when it cannot."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="database unavailable") from None
    return {"status": "ok"}


@app.post("/index", response_model=IndexResponse)
def index(
    meeting_id: Annotated[str, Form(pattern=MEETING_ID_PATTERN)],
    file: Annotated[UploadFile, File()],
    session: Annotated[Session, Depends(get_session)],
    embedder: Annotated[BGEEmbedder, Depends(get_embedder)],
):
    """Index an uploaded transcript under the backend's meeting id.

    Re-uploading the same meeting id replaces the previous copy. Returns the numbered
    turns so the backend and frontend share the numbering that citations refer to.
    A file that cannot be parsed returns 422 with the parser's message.
    """
    try:
        return index_meeting(session, meeting_id, file.filename or "", file.file.read(), embedder)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None


@app.post("/ask", response_model=AskResponse)
def ask(
    payload: AskRequest,
    session: Annotated[Session, Depends(get_session)],
    embedder: Annotated[BGEEmbedder, Depends(get_embedder)],
    generator: Annotated[GeminiGenerator, Depends(get_generator)],
):
    """Answer a question from one indexed meeting, citing the turns that support it.

    Citations are turn ranges in the numbering /index returned, so the backend can quote
    the transcript. When the transcript does not hold the answer the reply says so and
    cites nothing. 404 if the meeting was never indexed; 503 if no model can be reached.
    """
    history = [message.model_dump() for message in payload.history]
    result = answer_question(session, payload.meeting_id, payload.question, history,
                             embedder, generator)
    if result is None:
        raise HTTPException(status_code=404, detail="meeting not found")
    return result


@app.delete("/meetings/{meeting_id}", status_code=204)
def delete_meeting(meeting_id: str, session: Annotated[Session, Depends(get_session)]):
    """Delete a meeting with its turns and chunks; 404 if it was never indexed."""
    result = session.execute(delete(Meeting).where(Meeting.id == meeting_id))
    session.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="meeting not found")
    return Response(status_code=204)
