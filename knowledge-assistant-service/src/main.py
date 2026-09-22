"""Knowledge Assistant Service endpoints.

POST   /index                 upload a transcript file and make it searchable
DELETE /meetings/{meeting_id} remove a meeting and everything derived from it
GET    /health                service and database check, for Docker and the backend
"""

from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import delete, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .db import get_session
from .indexing import index_meeting
from .models import Meeting
from .retrieval.dense import BGEEmbedder


@lru_cache
def get_embedder() -> BGEEmbedder:
    """Load BGE-M3 once per process. Caching is off: the vectors live in pgvector."""
    return BGEEmbedder(cache_path=None)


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
    # letters, digits, - and _ only: covers UUIDs and numeric ids, and keeps every id
    # usable in the DELETE /meetings/{meeting_id} path ("team/42" would not be)
    meeting_id: Annotated[str, Form(pattern=r"^[A-Za-z0-9_-]{1,64}$")],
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


@app.delete("/meetings/{meeting_id}", status_code=204)
def delete_meeting(meeting_id: str, session: Annotated[Session, Depends(get_session)]):
    """Delete a meeting with its turns and chunks; 404 if it was never indexed."""
    result = session.execute(delete(Meeting).where(Meeting.id == meeting_id))
    session.commit()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="meeting not found")
    return Response(status_code=204)
