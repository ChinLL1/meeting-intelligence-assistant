"""Request and response bodies for the backend API.

Responses use camelCase and the field names of the frontend's domain types
(frontend/src/domain/meeting.ts and chat.ts), so the frontend's HTTP service can return
them unchanged. The nested ActionItem, Decision and TranscriptTurn shapes are the ones
the AI Processing Service and the Knowledge Assistant Service already produce.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from . import models
from .security import as_utc

# how much transcript text a source reference quotes before it is cut short
MAX_EXCERPT_CHARS = 600


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


# ---- auth

class RegisterRequest(ApiModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(ApiModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class UserOut(ApiModel):
    id: str
    email: str
    name: str


class AuthResponse(ApiModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    # seconds until the access token expires, so the frontend knows when to refresh
    expires_in: int
    user: UserOut


# ---- meetings

class SourceReference(ApiModel):
    id: str
    meeting_id: str
    # inclusive, zero-based turn range, matching TranscriptTurn.index
    turn_start: int
    turn_end: int
    label: str
    excerpt: str


class ActionItemOut(ApiModel):
    person: str | None
    task: str
    deadline: str | None
    sources: list[SourceReference] = []


class DecisionOut(ApiModel):
    decision: str
    sources: list[SourceReference] = []


class TranscriptTurnOut(ApiModel):
    index: int
    speaker: str
    content: str
    start: float | None
    end: float | None


class InsightCounts(ApiModel):
    action_items: int
    decisions: int


class MeetingListItem(ApiModel):
    id: str
    title: str
    date: datetime
    status: Literal["processing", "ready", "failed"]
    # uploading -> indexing -> analysing -> complete; where a failed meeting stopped
    stage: Literal["uploading", "indexing", "analysing", "complete"]
    duration_minutes: int | None
    participant_count: int | None
    failure_reason: str | None
    insight_counts: InsightCounts | None


class MeetingOut(MeetingListItem):
    file_name: str
    summary: str
    topics: list[str]
    action_items: list[ActionItemOut]
    decisions: list[DecisionOut]
    transcript: list[TranscriptTurnOut]


# ---- chat

class ChatRequest(ApiModel):
    message: str = Field(min_length=1, max_length=2000)


class ChatMessageOut(ApiModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    sources: list[SourceReference] | None


# ---- builders from database rows

def valid_citations(raw, turn_count: int) -> list[dict]:
    """Keep citations that point at real turns; drop anything else the model made up."""
    citations = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        start, end = item.get("turn_start"), item.get("turn_end")
        # bool is an int in Python, so it is excluded explicitly
        if any(not isinstance(v, int) or isinstance(v, bool) for v in (start, end)):
            continue
        citation = {"turn_start": start, "turn_end": end}
        if 0 <= start <= end < turn_count and citation not in citations:
            citations.append(citation)
    return citations


def user_out(user: models.User) -> UserOut:
    return UserOut(id=str(user.id), email=user.email, name=user.name)


def _list_fields(meeting: models.Meeting) -> dict:
    ready = meeting.status == models.READY
    return dict(
        id=str(meeting.id),
        title=meeting.title,
        date=as_utc(meeting.created_at),
        status=meeting.status,
        stage=meeting.stage,
        duration_minutes=meeting.duration_minutes,
        participant_count=meeting.participant_count,
        failure_reason=meeting.failure_reason,
        insight_counts=InsightCounts(
            action_items=len(meeting.action_items), decisions=len(meeting.decisions),
        ) if ready else None,
    )


def meeting_list_item(meeting: models.Meeting) -> MeetingListItem:
    return MeetingListItem(**_list_fields(meeting))


def meeting_out(meeting: models.Meeting) -> MeetingOut:
    analysis = meeting.analysis
    return MeetingOut(
        **_list_fields(meeting),
        file_name=meeting.filename,
        summary=analysis.summary if analysis else "",
        topics=analysis.topics if analysis else [],
        action_items=[ActionItemOut(person=a.person, task=a.task, deadline=a.deadline,
                                    sources=_sources(f"action-{a.id}", meeting.id, a.citations, meeting.turns))
                      for a in meeting.action_items],
        decisions=[DecisionOut(decision=d.decision,
                               sources=_sources(f"decision-{d.id}", meeting.id, d.citations, meeting.turns))
                   for d in meeting.decisions],
        transcript=[TranscriptTurnOut(index=t.turn_index, speaker=t.speaker, content=t.content,
                                      start=t.start_seconds, end=t.end_seconds)
                    for t in meeting.turns],
    )


def _source(source_id: str, meeting_id: int, citation: dict,
            turns: list[models.TranscriptTurn]) -> SourceReference:
    start, end = citation["turn_start"], citation["turn_end"]
    excerpt = " ".join(f"{t.speaker}: {t.content}" for t in turns[start:end + 1])
    if len(excerpt) > MAX_EXCERPT_CHARS:
        excerpt = excerpt[:MAX_EXCERPT_CHARS].rstrip() + "…"
    return SourceReference(
        id=source_id,
        meeting_id=str(meeting_id),
        turn_start=start,
        turn_end=end,
        # people count turns from 1; the indices stay zero-based
        label=f"Turn {start + 1}" if start == end else f"Turns {start + 1}–{end + 1}",
        excerpt=excerpt,
    )


def _sources(owner_id: str, meeting_id: int, citations: list[dict] | None,
             turns: list[models.TranscriptTurn]) -> list[SourceReference]:
    """Quote the transcript for each citation (a turn range) stored on a row."""
    return [_source(f"{owner_id}-{i}", meeting_id, c, turns) for i, c in enumerate(citations or [])]


def chat_message_out(message: models.ChatMessage,
                     turns: list[models.TranscriptTurn]) -> ChatMessageOut:
    """Attach the quoted transcript text to each stored citation (a turn range)."""
    sources = None
    if message.role == "assistant":
        sources = _sources(str(message.id), message.meeting_id, message.citations, turns)
    return ChatMessageOut(
        id=str(message.id),
        role=message.role,
        content=message.content,
        created_at=as_utc(message.created_at),
        sources=sources,
    )
