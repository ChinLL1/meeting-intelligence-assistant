"""Conversational question answering over one meeting.

GET  /api/meetings/{id}/chat  the conversation so far
POST /api/meetings/{id}/chat  ask a question; returns the assistant's answer with sources

The Knowledge Assistant Service retrieves and answers; the backend owns the conversation
history and turns each citation (a turn range) into a quoted excerpt of the transcript.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from .. import models
from ..clients import KnowledgeAssistantClient, UpstreamError, get_kas_client
from ..deps import DbSession, OwnedMeeting
from ..schemas import ChatMessageOut, ChatRequest, chat_message_out

router = APIRouter(prefix="/api/meetings/{meeting_id}/chat", tags=["Chat"])

# how many earlier messages are sent along, so follow-up questions ("who owns that?") work
HISTORY_MESSAGES = 10


def _valid_citations(raw, turn_count: int) -> list[dict]:
    """Keep citations that point at real turns; drop anything else the model made up."""
    citations = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        start, end = item.get("turn_start"), item.get("turn_end")
        # bool is an int in Python, so it is excluded explicitly
        if any(not isinstance(v, int) or isinstance(v, bool) for v in (start, end)):
            continue
        citation = {"turn_start": start, "turn_end": end}
        if 0 <= start <= end < turn_count and citation not in citations:
            citations.append(citation)
    return citations


@router.get("", response_model=list[ChatMessageOut])
def chat_history(meeting: OwnedMeeting):
    return [chat_message_out(m, meeting.turns) for m in meeting.chat_messages]


@router.post("", response_model=ChatMessageOut)
def send_message(
    payload: ChatRequest,
    meeting: OwnedMeeting,
    session: DbSession,
    kas: Annotated[KnowledgeAssistantClient, Depends(get_kas_client)],
):
    question = payload.message.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Message must not be blank")
    if meeting.status != models.READY:
        raise HTTPException(status_code=409, detail="This meeting is not ready for questions")

    history = [{"role": m.role, "content": m.content}
               for m in meeting.chat_messages[-HISTORY_MESSAGES:]]
    try:
        result = kas.ask(meeting.id, question, history)
    except UpstreamError as error:
        # nothing is saved, so a failed question does not sit unanswered in the history
        raise HTTPException(status_code=502, detail=str(error)) from None

    answer = models.ChatMessage(
        role="assistant",
        content=result["answer"].strip(),
        citations=_valid_citations(result.get("citations"), len(meeting.turns)),
    )
    meeting.chat_messages.extend([models.ChatMessage(role="user", content=question), answer])
    session.commit()
    return chat_message_out(answer, meeting.turns)
