from typing import List
from pydantic import BaseModel, Field

from .citation import CitedItem

class DecisionRequest(BaseModel):
    """Payload used to extract decisions from a meeting transcript"""

    transcript: str = Field(
        ...,
        min_length = 1,
        description = "The meeting transcript to analyze.",
        examples=[
            "Meeting Title: Weekly Project Sync\n"
            "Date: 3 September 2026\n"
            "Participants: Alice, Ben, Chloe\n\n"
            "Alice: The backend API is complete and ready for testing.\n"
            "Ben: I finished the dashboard design, but I need the API response "
            "format by tomorrow.\n"
            "Chloe: The summarization feature works for normal-length meeting "
            "transcripts.\n\n"
            "Alice: We need to decide the launch date.\n"
            "Ben: I propose Friday.\n"
            "Chloe: Agreed. We will launch on Friday.\n\n"
            "Ben: I will connect the dashboard to the API by Thursday.\n"
            "Chloe: I will prepare test transcripts and verify the summary "
            "output by Thursday."
        ],
    )

class DecisionItem(CitedItem):
    """A decision extracted from the meeting."""

    decision: str = Field(
        ...,
        description="Decision explicitly stated or agreed upon during the meeting."
    )
    # evidence: List[str] = Field(
    #     ...,
    #     min_length=1,
    #     description="One or two verbatim transcript lines that support the decision.",
    # )

class DecisionResponse(BaseModel):
    """Decisions extracted from the meeting transcript."""

    decisions: List[DecisionItem]
