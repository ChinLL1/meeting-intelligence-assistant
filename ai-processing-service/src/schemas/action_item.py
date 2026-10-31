from pydantic import BaseModel, Field
from typing import List, Optional

from .citation import CitedItem

class ActionItemRequest(BaseModel):
    """Payload used to extract action items from a meeting transcript."""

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
            "Ben: I will connect the dashboard to the API by Thursday.\n"
            "Chloe: I will prepare test transcripts and verify the summary "
            "output by Thursday."
        ],
    )

class ActionItem(CitedItem):
    """A single action item extracted from the meeting."""

    person: Optional[str] = Field(
        None,   # person is optional
        description="Person responsible for the action item."
    )

    task: str = Field(
        ...,
        description="Task that the person needs to be completed."
    )

    deadline: Optional[str] = Field(
        None,   # deadline is optional
        description="Deadline explicitly stated in the transcript."
    )


class ActionItemResponse(BaseModel):
    """Action items extracted from the meeting transcript."""

    action_items: List[ActionItem]