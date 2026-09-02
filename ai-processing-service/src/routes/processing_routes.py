from fastapi import APIRouter, HTTPException, status

from src.schemas import SummaryRequest, SummaryResponse
from src.services import generate_response, generate_summary


router = APIRouter(
    prefix="/processing",
    tags=["AI Processing"],
)


@router.post("/test")
def test_llm():
    response = generate_response("Say hello and confirm that you are working.")

    return {"response": response}


@router.post(
    "/summarize",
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
