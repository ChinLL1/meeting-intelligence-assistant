"""Question answering: history, citations and failure handling."""

from sqlalchemy import update

from src import models
from src.db import SessionLocal

from .conftest import UpstreamError


def ask(client, auth, meeting_id, message="Which supplier did they choose?"):
    return client.post(f"/api/meetings/{meeting_id}/chat", headers=auth, json={"message": message})


def test_answer_comes_back_with_quoted_sources(client, auth, meeting_id, kas):
    assert client.get(f"/api/meetings/{meeting_id}/chat", headers=auth).json() == []

    response = ask(client, auth, meeting_id)
    assert response.status_code == 200, response.text
    answer = response.json()
    assert answer["role"] == "assistant"
    assert answer["content"] == "They chose the second firm."
    assert answer["sources"] == [{
        "id": answer["sources"][0]["id"],
        "meetingId": meeting_id,
        "turnStart": 1,
        "turnEnd": 1,
        "label": "Turn 2",
        "excerpt": "Bob: Then we go with the second firm. I will email them by Friday.",
    }]
    assert kas.questions == [(int(meeting_id), "Which supplier did they choose?", [])]

    history = client.get(f"/api/meetings/{meeting_id}/chat", headers=auth).json()
    assert [(m["role"], m["content"]) for m in history] == [
        ("user", "Which supplier did they choose?"), ("assistant", "They chose the second firm.")]
    assert history[0]["sources"] is None
    assert history[1] == answer


def test_follow_up_questions_carry_the_conversation(client, auth, meeting_id, kas):
    ask(client, auth, meeting_id)
    ask(client, auth, meeting_id, "Who will contact them?")
    assert kas.questions[1][2] == [
        {"role": "user", "content": "Which supplier did they choose?"},
        {"role": "assistant", "content": "They chose the second firm."},
    ]


def test_citations_outside_the_transcript_are_dropped(client, auth, meeting_id, kas):
    kas.answer = {"answer": "Both spoke.", "citations": [
        {"turn_start": 0, "turn_end": 1},
        {"turn_start": 0, "turn_end": 1},    # duplicate
        {"turn_start": 1, "turn_end": 7},    # past the end
        {"turn_start": 1, "turn_end": 0},    # backwards
        {"turn_start": "0", "turn_end": 0},  # wrong type
        "turn 1",
    ]}
    sources = ask(client, auth, meeting_id).json()["sources"]
    assert [(s["turnStart"], s["turnEnd"], s["label"]) for s in sources] == [(0, 1, "Turns 1–2")]
    assert sources[0]["excerpt"].startswith("Alice: We need to decide")

    kas.answer = {"answer": "I could not find that in the transcript."}
    assert ask(client, auth, meeting_id).json()["sources"] == []


def test_failed_question_is_not_saved(client, auth, meeting_id, kas):
    kas.error = UpstreamError("Knowledge Assistant Service", "timed out")
    response = ask(client, auth, meeting_id)
    assert response.status_code == 502
    assert response.json()["detail"] == "Knowledge Assistant Service: timed out"
    assert client.get(f"/api/meetings/{meeting_id}/chat", headers=auth).json() == []


def test_chat_needs_a_ready_meeting_and_a_real_question(client, auth, meeting_id):
    assert ask(client, auth, meeting_id, "   ").status_code == 422
    assert ask(client, auth, meeting_id, "").status_code == 422
    with SessionLocal() as session:
        session.execute(update(models.Meeting).values(status=models.FAILED))
        session.commit()
    assert ask(client, auth, meeting_id).status_code == 409
