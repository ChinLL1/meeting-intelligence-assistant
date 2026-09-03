from typing import List

from pydantic import BaseModel, Field


class TopicRequest(BaseModel):
    """Payload used to extract key discussion topics from a meeting transcript."""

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


class TopicResponse(BaseModel):
    """Key topics extracted from the meeting transcript."""

    topics: List[str] = Field(
        ...,
        description="Concise names of the key topics discussed during the meeting.",
    )
