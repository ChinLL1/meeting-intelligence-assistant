from fastapi import APIRouter, HTTPException, status

# from src.schemas import SummaryRequest, SummaryResponse
from src.schemas import *
# from src.services import generate_response, generate_summary, extract_actionItem
from src.services import *

from src.controllers import process_meeting

router = APIRouter(
    prefix="/processing",
    tags=["AI Processing"],
)


@router.post("/test")
def test_llm():
    response = generate_response("Say hello and confirm that you are working.")

    return {"response": response}


@router.post("/summarize",
    response_model=SummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Summarize a meeting transcript",
)
def summarize_transcript(payload: SummaryRequest) -> SummaryResponse:
    """Generate a concise summary from a meeting transcript."""

    transcript = payload.transcript.strip()

    if not transcript:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Transcript must contain non-whitespace characters.",
        )

    try:
        summary = generate_summary(transcript)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The language model could not generate a summary.",
        ) from exc

    return SummaryResponse(summary=summary)

@router.post ("/action-items", 
              response_model= ActionItemResponse,
              status_code=status.HTTP_200_OK)
def extract_meeting_action_items(payload: ActionItemRequest) -> ActionItemResponse:
    """Extract action items from a meeting transcript."""

    transcript = payload.transcript.strip()
    
    if not transcript:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Transcript must contain non-whitespace characters.",
        )

    try:
        action_items = extract_actionItem(transcript)

    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The language model could not extract action items.",
        ) from exc

    return ActionItemResponse(action_items=action_items)

@router.post("/decisions",
             response_model=DecisionResponse,
             status_code=status.HTTP_200_OK)
def extract_meeting_decision(payload: DecisionRequest) -> DecisionResponse:
    """Extract decisions from a meeting transcript."""

    transcript = payload.transcript.strip()

    if not transcript:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Transcript must contain non-whitespace characters.",
        )

    try:
        decisions = extract_decision(transcript)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The language model could not extract decisions.",
        ) from exc

    return DecisionResponse(
        decisions=decisions
    )


@router.post(
    "/topics",
    response_model=TopicResponse,
    status_code=status.HTTP_200_OK,
    summary="Extract key discussion topics",
)
def extract_meeting_topics(payload: TopicRequest) -> TopicResponse:
    """Extract the key discussion topics from a meeting transcript."""

    transcript = payload.transcript.strip()

    if not transcript:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Transcript must contain non-whitespace characters.",
        )

    try:
        topics = extract_topics(transcript)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The language model could not extract discussion topics.",
        ) from exc

    return TopicResponse(topics=topics)


@router.post(
    "/process",
    response_model=ProcessResponse,
    status_code=status.HTTP_200_OK,
    summary="Process a meeting transcript",
)
def process_meeting_transcript(payload: ProcessRequest) -> ProcessResponse:
    """Return the combined summary, actions, decisions, and topics for a meeting."""

    transcript = payload.transcript.strip()

    if not transcript:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Transcript must contain non-whitespace characters.",
        )

    try:
        return process_meeting(payload.meeting_id, transcript)
    except Exception as exc:
        print(f"Processing error: {type(exc).__name__}: {exc}")     # FOR TESTING PURPOSES: Print the actual error to the console for debugging.
        
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The language model could not fully process the meeting transcript.",
        ) from exc
