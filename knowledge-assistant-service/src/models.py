"""Database tables: a meeting, its numbered turns, and its embedded chunks.

Turns are stored so citations (inclusive turn ranges) can be resolved back to text.
Deleting a meeting deletes its turns and chunks (ON DELETE CASCADE).
"""

from datetime import datetime

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import ARRAY, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .retrieval.dense import BGE_DIMENSIONS


class Base(DeclarativeBase):
    pass


class Meeting(Base):
    __tablename__ = "meetings"

    # the backend's meeting id, so both services refer to the same meeting
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    format: Mapped[str] = mapped_column(String(10))
    speakers_detected: Mapped[bool]
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Turn(Base):
    __tablename__ = "turns"

    meeting_id: Mapped[str] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), primary_key=True
    )
    turn_index: Mapped[int] = mapped_column(primary_key=True)
    speaker: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    # "end" is a reserved word in SQL, hence the _seconds suffix
    start_seconds: Mapped[float | None]
    end_seconds: Mapped[float | None]


class Chunk(Base):
    __tablename__ = "chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[str] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), index=True
    )
    turn_start: Mapped[int]
    turn_end: Mapped[int]
    speakers: Mapped[list[str]] = mapped_column(ARRAY(Text))
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(VECTOR(BGE_DIMENSIONS))
