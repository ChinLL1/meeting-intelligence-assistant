"""Database tables: users and their login sessions, meetings, and everything generated
from a meeting (transcript turns, analysis, chat).

Everything below a meeting is deleted with it, and everything below a user is deleted
with the user (ON DELETE CASCADE, mirrored by the ORM relationships).
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# meeting.status: the three states the frontend shows
PROCESSING, READY, FAILED = "processing", "ready", "failed"
# meeting.stage: how far the processing workflow has got
UPLOADING, INDEXING, ANALYSING, COMPLETE = "uploading", "indexing", "analysing", "complete"


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # stored lowercased, so uniqueness is case-insensitive
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    sessions: Mapped[list["Session"]] = relationship(cascade="all, delete-orphan")
    meetings: Mapped[list["Meeting"]] = relationship(cascade="all, delete-orphan")


class Session(Base):
    """One login. Holds the hash of the current refresh token, never the token itself."""

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # set on logout; a revoked session rejects its access tokens too
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Meeting(Base):
    __tablename__ = "meetings"

    # an integer because the AI Processing Service takes meeting_id as a positive int;
    # the Knowledge Assistant Service gets the same number as a string
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    # the name the user uploaded, for display only; storage_key is where the bytes live
    filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), default=PROCESSING)
    stage: Mapped[str] = mapped_column(String(20), default=UPLOADING)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    duration_minutes: Mapped[int | None]
    participant_count: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    turns: Mapped[list["TranscriptTurn"]] = relationship(
        cascade="all, delete-orphan", order_by="TranscriptTurn.turn_index")
    analysis: Mapped["MeetingAnalysis | None"] = relationship(cascade="all, delete-orphan")
    action_items: Mapped[list["ActionItem"]] = relationship(
        cascade="all, delete-orphan", order_by="ActionItem.position")
    decisions: Mapped[list["Decision"]] = relationship(
        cascade="all, delete-orphan", order_by="Decision.position")
    chat_messages: Mapped[list["ChatMessage"]] = relationship(
        cascade="all, delete-orphan", order_by="ChatMessage.id")


class TranscriptTurn(Base):
    """A numbered turn as returned by the Knowledge Assistant Service's POST /index.

    The backend keeps its own copy so it can show the transcript, build the text sent to
    the AI Processing Service, and resolve citations (turn ranges) back to an excerpt.
    """

    __tablename__ = "transcript_turns"

    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True)
    turn_index: Mapped[int] = mapped_column(primary_key=True)
    speaker: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    start_seconds: Mapped[float | None]
    end_seconds: Mapped[float | None]


class MeetingAnalysis(Base):
    __tablename__ = "meeting_analyses"

    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True)
    summary: Mapped[str] = mapped_column(Text)
    topics: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ActionItem(Base):
    __tablename__ = "action_items"
    __table_args__ = (UniqueConstraint("meeting_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True)
    # order in which the AI Processing Service returned it
    position: Mapped[int]
    person: Mapped[str | None] = mapped_column(Text)
    task: Mapped[str] = mapped_column(Text)
    deadline: Mapped[str | None] = mapped_column(Text)
    # [{"turn_start": int, "turn_end": int}, ...], as on an assistant chat message
    citations: Mapped[list[dict] | None] = mapped_column(JSON)


class Decision(Base):
    __tablename__ = "decisions"
    __table_args__ = (UniqueConstraint("meeting_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True)
    position: Mapped[int]
    decision: Mapped[str] = mapped_column(Text)
    citations: Mapped[list[dict] | None] = mapped_column(JSON)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(10))  # "user" or "assistant"
    content: Mapped[str] = mapped_column(Text)
    # assistant messages only: [{"turn_start": int, "turn_end": int}, ...]
    citations: Mapped[list[dict] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
