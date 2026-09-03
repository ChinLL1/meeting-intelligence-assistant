from typing import List

from pydantic import BaseModel, Field

from .action_item import ActionItem
from .decision import DecisionItem


class ProcessRequest(BaseModel):
    """Payload used to run all meeting-analysis extractors."""

    meeting_id: int = Field(..., gt=0, description="Identifier of the meeting being processed.")
    transcript: str = Field(
        ...,
        min_length=1,
        description="The meeting transcript to analyze.",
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


class ProcessResponse(BaseModel):
    """Combined output from the meeting-analysis extractors."""

    meeting_id: int
    summary: str
    action_items: List[ActionItem]
    decisions: List[DecisionItem]
    topics: List[str]
