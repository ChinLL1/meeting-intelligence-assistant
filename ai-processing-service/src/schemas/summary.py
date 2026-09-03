from pydantic import BaseModel, Field


class SummaryRequest(BaseModel):
    """Payload used to request a meeting-transcript summary."""

    transcript: str = Field(
        ...,
        min_length=1,
        description="The meeting transcript to summarize.",
        examples=[
            # "Alice reviewed the timeline. The team agreed to launch on Friday."
            # "Meeting Title: Weekly Project Sync\nDate: 3 September 2026\nParticipants: Alice, Ben, Chloe\n\nAlice: The backend API is complete and ready for testing.\nBen: I finished the dashboard design, but I need the API response format by tomorrow.\nChloe: The summarization feature works for normal-length meeting transcripts. We will add support for long transcripts later.\n\nAlice: Let’s launch the first prototype this Friday.\nBen: Agreed. I will connect the dashboard to the API by Thursday.\nChloe: I will prepare test transcripts and verify the summary output by Thursday.\n\nDecision: The team agreed to launch the first prototype on Friday.\nAction items: Ben will integrate the dashboard by Thursday. Chloe will prepare and test sample transcripts by Thursday."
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


class SummaryResponse(BaseModel):
    """Summary returned by the AI processing service."""

    summary: str = Field(..., description="Concise AI-generated meeting summary.")
