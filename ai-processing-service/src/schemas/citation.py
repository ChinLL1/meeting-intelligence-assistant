from typing import Any, List

from pydantic import BaseModel, Field


class Citation(BaseModel):
    """An inclusive, zero-based range of transcript turns, the same shape the Knowledge
    Assistant Service returns for chat answers."""

    turn_start: int
    turn_end: int


class CitedItem(BaseModel):
    """Base for the items that point back at the transcript.

    turns is what the language model writes: raw and untrusted, so it accepts anything
    and is never sent on. citations is what the service works out from it.
    """

    turns: List[Any] = Field(default_factory=list, exclude=True)
    citations: List[Citation] = Field(
        default_factory=list,
        description="Transcript turns that support this item; empty when none were given.",
    )
