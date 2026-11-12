"""Upload, the processing workflow, ownership, reprocessing and deletion."""

import io
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import func, select, update

from src import models
from src.config import settings
from src.db import SessionLocal
from src.processing import fail_interrupted, transcript_text

from .conftest import VTT, UpstreamError, register, upload


def stored_files() -> list[Path]:
    return [p for p in Path(settings.storage_dir).rglob("*") if p.is_file()]


def count(model) -> int:
    with SessionLocal() as session:
        return session.scalar(select(func.count()).select_from(model))


def test_upload_returns_processing_then_becomes_ready(client, auth, kas, ai):
    response = upload(client, auth, title="  Weekly sync ")
    assert response.status_code == 202, response.text
    created = response.json()
    assert created["status"] == "processing"
    assert created["stage"] == "uploading"
    assert created["title"] == "Weekly sync"
    assert created["transcript"] == [] and created["summary"] == ""

    # TestClient runs the background workflow before returning, so it is finished here
    meeting = client.get(f"/api/meetings/{created['id']}", headers=auth).json()
    assert meeting["status"] == "ready"
    assert meeting["stage"] == "complete"
    assert meeting["failureReason"] is None
    assert meeting["fileName"] == "sync.vtt"
    assert meeting["summary"] == "The team picked a sensor supplier."
    assert meeting["topics"] == ["Sensor supplier"]
    assert meeting["actionItems"] == [
        {"person": "Bob", "task": "Email the second firm", "deadline": "Friday", "sources": []},
        {"person": None, "task": "Review the budget", "deadline": None, "sources": []},
    ]
    assert meeting["decisions"] == [{"decision": "Go with the second firm.", "sources": []}]
    assert [(t["index"], t["speaker"]) for t in meeting["transcript"]] == [(0, "Alice"), (1, "Bob")]
    assert (meeting["transcript"][1]["start"], meeting["transcript"][1]["end"]) == (3.0, 125.0)
    assert meeting["durationMinutes"] == 2
    assert meeting["participantCount"] == 2
    assert meeting["insightCounts"] == {"actionItems": 2, "decisions": 1}
    assert meeting["date"].endswith(("Z", "+00:00"))

    # the services were given the stored file and a speaker-labelled transcript
    assert kas.indexed == {int(created["id"]): VTT}
    assert ai.transcripts == [
        "Alice: We need to decide on the sensor supplier.\n"
        "Bob: Then we go with the second firm. I will email them by Friday."
    ]


def test_list_is_newest_first_and_has_no_heavy_fields(client, auth):
    first = upload(client, auth, title="First").json()["id"]
    second = upload(client, auth, title="Second").json()["id"]

    listing = client.get("/api/meetings", headers=auth).json()
    assert [m["id"] for m in listing] == [second, first]
    assert listing[0]["insightCounts"] == {"actionItems": 2, "decisions": 1}
    assert "transcript" not in listing[0] and "summary" not in listing[0]


def test_upload_validation(client, auth):
    assert upload(client, auth, filename="notes.pdf").status_code == 415
    assert upload(client, auth, filename="noextension").status_code == 415
    assert upload(client, auth, data=b"  \n").status_code == 422
    assert upload(client, auth, title="   ").status_code == 422
    too_big = b"WEBVTT" + b"x" * settings.max_upload_bytes
    assert upload(client, auth, data=too_big).status_code == 413
    assert count(models.Meeting) == 0
    assert stored_files() == []


def test_uploaded_filename_never_becomes_a_path(client, auth):
    response = upload(client, auth, filename="../../evil.vtt")
    assert response.status_code == 202
    assert response.json()["fileName"] == "evil.vtt"
    assert all(Path(settings.storage_dir).resolve() in p.resolve().parents for p in stored_files())


def test_unreadable_transcript_fails_with_the_parser_message(client, auth):
    meeting_id = upload(client, auth, data=b"not a vtt file").json()["id"]
    meeting = client.get(f"/api/meetings/{meeting_id}", headers=auth).json()
    assert meeting["status"] == "failed"
    assert meeting["stage"] == "indexing"
    assert meeting["failureReason"] == "The transcript could not be read: no speech found in transcript"
    assert meeting["insightCounts"] is None


def test_ai_failure_keeps_the_transcript_and_can_be_retried(client, auth, ai):
    ai.error = UpstreamError("AI Processing Service", "timed out")
    meeting_id = upload(client, auth).json()["id"]
    meeting = client.get(f"/api/meetings/{meeting_id}", headers=auth).json()
    assert meeting["status"] == "failed"
    assert meeting["stage"] == "analysing"
    assert meeting["failureReason"] == "AI Processing Service failed: timed out"
    assert len(meeting["transcript"]) == 2

    ai.error = None
    retried = client.post(f"/api/meetings/{meeting_id}/reprocess", headers=auth)
    assert retried.status_code == 202
    assert retried.json()["status"] == "processing"
    assert retried.json()["failureReason"] is None

    meeting = client.get(f"/api/meetings/{meeting_id}", headers=auth).json()
    assert meeting["status"] == "ready"
    assert len(meeting["transcript"]) == 2 and len(meeting["actionItems"]) == 2
    assert count(models.TranscriptTurn) == 2 and count(models.ActionItem) == 2


def test_malformed_ai_response_fails_cleanly(client, auth, ai):
    ai.process = lambda meeting_id, transcript: {"summary": "ok", "topics": []}
    meeting_id = upload(client, auth).json()["id"]
    meeting = client.get(f"/api/meetings/{meeting_id}", headers=auth).json()
    assert meeting["status"] == "failed"
    assert meeting["failureReason"] == "AI Processing Service failed: returned a malformed analysis"


def test_reprocess_is_refused_while_processing(client, auth, meeting_id):
    with SessionLocal() as session:
        session.execute(update(models.Meeting).values(status=models.PROCESSING))
        session.commit()
    assert client.post(f"/api/meetings/{meeting_id}/reprocess", headers=auth).status_code == 409
    assert client.delete(f"/api/meetings/{meeting_id}", headers=auth).status_code == 409


def test_interrupted_meetings_are_failed_on_startup(client, auth, meeting_id):
    with SessionLocal() as session:
        session.execute(update(models.Meeting).values(status=models.PROCESSING))
        session.commit()
        assert fail_interrupted(session) == 1
    meeting = client.get(f"/api/meetings/{meeting_id}", headers=auth).json()
    assert meeting["status"] == "failed"
    assert "interrupted" in meeting["failureReason"]


def test_other_users_cannot_see_or_touch_a_meeting(client, auth, meeting_id):
    client.cookies.clear()
    mallory = register(client, email="mallory@example.com", name="Mallory")

    assert client.get("/api/meetings", headers=mallory).json() == []
    for method, path in [("GET", ""), ("DELETE", ""), ("POST", "/reprocess"),
                         ("GET", "/file"), ("GET", "/chat")]:
        response = client.request(method, f"/api/meetings/{meeting_id}{path}", headers=mallory)
        assert response.status_code == 404, (method, path)
    response = client.post(f"/api/meetings/{meeting_id}/chat", headers=mallory, json={"message": "hi"})
    assert response.status_code == 404
    assert client.get(f"/api/meetings/{meeting_id}", headers=auth).status_code == 200


def test_download_returns_the_original_file(client, auth, meeting_id):
    response = client.get(f"/api/meetings/{meeting_id}/file", headers=auth)
    assert response.status_code == 200
    assert response.content == VTT
    assert response.headers["content-disposition"] == (
        "attachment; filename=\"sync.vtt\"; filename*=UTF-8''sync.vtt")


def test_download_keeps_a_filename_that_headers_cannot_hold(client, auth):
    # an en dash and Chinese characters are not Latin-1, which HTTP headers are limited to
    name = "Weekly sync – 会议.vtt"
    meeting_id = upload(client, auth, filename=name).json()["id"]
    response = client.get(f"/api/meetings/{meeting_id}/file", headers=auth)
    assert response.status_code == 200
    assert response.headers["content-disposition"] == (
        "attachment; filename=\"Weekly sync _ __.vtt\"; "
        "filename*=UTF-8''Weekly%20sync%20%E2%80%93%20%E4%BC%9A%E8%AE%AE.vtt")


def test_delete_removes_rows_file_and_index(client, auth, meeting_id, kas):
    client.post(f"/api/meetings/{meeting_id}/chat", headers=auth, json={"message": "Who won?"})
    assert kas.indexed and stored_files()

    assert client.delete(f"/api/meetings/{meeting_id}", headers=auth).status_code == 204
    assert client.get(f"/api/meetings/{meeting_id}", headers=auth).status_code == 404
    assert kas.indexed == {}
    assert stored_files() == []
    for model in (models.Meeting, models.TranscriptTurn, models.MeetingAnalysis,
                  models.ActionItem, models.Decision, models.ChatMessage):
        assert count(model) == 0, model


def test_delete_keeps_everything_when_the_index_cannot_be_removed(client, auth, meeting_id, kas):
    kas.error = UpstreamError("Knowledge Assistant Service", "unreachable (ConnectError)")
    response = client.delete(f"/api/meetings/{meeting_id}", headers=auth)
    assert response.status_code == 502
    assert "Knowledge Assistant Service" in response.json()["detail"]
    assert count(models.Meeting) == 1 and stored_files()


def test_health_reports_each_dependency(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "degraded",
        "services": {"database": "up", "ai_processing_service": "down",
                     "knowledge_assistant_service": "up"},
    }
    assert client.get("/").json() == {"message": "Backend is running"}


def wait_ready(client, auth, meeting_id):
    return client.get(f"/api/meetings/{meeting_id}", headers=auth).json()


def test_action_items_and_decisions_quote_the_turns_they_came_from(client, auth, ai):
    ai.result = {
        "summary": "s", "topics": [],
        "action_items": [{"person": "Bob", "task": "t", "deadline": None,
                          "citations": [{"turn_start": 1, "turn_end": 1}]}],
        # 99 is not a turn of this meeting, so only the first range survives
        "decisions": [{"decision": "d", "citations": [{"turn_start": 0, "turn_end": 1},
                                                      {"turn_start": 99, "turn_end": 99}]}],
    }
    meeting = upload(client, auth).json()
    body = wait_ready(client, auth, meeting["id"])

    action_source = body["actionItems"][0]["sources"][0]
    assert (action_source["turnStart"], action_source["turnEnd"], action_source["label"]) == (1, 1, "Turn 2")
    assert action_source["excerpt"] == f"{body['transcript'][1]['speaker']}: {body['transcript'][1]['content']}"
    assert action_source["meetingId"] == meeting["id"]

    sources = body["decisions"][0]["sources"]
    assert [(s["turnStart"], s["turnEnd"]) for s in sources] == [(0, 1)]
    assert sources[0]["label"] == "Turns 1–2"


def test_items_without_citations_have_no_sources(client, auth):
    meeting = upload(client, auth).json()
    body = wait_ready(client, auth, meeting["id"])
    assert all(item["sources"] == [] for item in body["actionItems"] + body["decisions"])


def test_each_turn_is_one_line_for_the_ai_service(client, auth, ai):
    # the AI service cites a turn by its line number, so a line break inside a turn would
    # shift every citation after it
    meeting = upload(client, auth).json()
    body = wait_ready(client, auth, meeting["id"])
    assert len(ai.transcripts[0].split("\n")) == len(body["transcript"])


def test_transcript_text_keeps_a_turn_with_a_line_break_on_one_line():
    turns = [models.TranscriptTurn(turn_index=0, speaker="Ann", content="one\ntwo"),
             models.TranscriptTurn(turn_index=1, speaker="Unknown", content="three")]
    assert transcript_text(turns) == "Ann: one two\nthree"


def docx(*paragraphs: str, document: bool = True) -> bytes:
    """A minimal .docx: a zip with one <w:p> per paragraph in word/document.xml."""
    body = "".join(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in paragraphs)
    xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f"<w:body>{body}</w:body></w:document>")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml" if document else "word/other.xml", xml)
    return buffer.getvalue()


TXT = b"Alice: We need to decide on the sensor supplier.\nBob: Then we go with the second firm.\n"


@pytest.mark.parametrize("filename, data", [
    ("notes.txt", TXT),
    ("notes.txt", b"\xef\xbb\xbf" + TXT),  # UTF-8 with a byte order mark, as Notepad saves it
    ("teams.docx", docx("Alice: We need to decide.", "Bob: The second firm.")),
])
def test_txt_and_docx_uploads_are_processed(client, auth, kas, filename, data):
    response = upload(client, auth, data=data, filename=filename)
    assert response.status_code == 202, response.text
    meeting_id = response.json()["id"]
    assert client.get(f"/api/meetings/{meeting_id}", headers=auth).json()["status"] == "ready"
    assert kas.indexed[int(meeting_id)] == data


@pytest.mark.parametrize("filename, data, detail", [
    ("teams.docx", b"this is not a zip archive", "File is not a valid .docx document"),
    ("teams.docx", docx("hello", document=False), "File is not a valid .docx document"),
    ("notes.txt", "Alice: hello".encode("utf-16"), "File is not UTF-8 text"),
    ("sync.vtt", "WEBVTT\n\nCafé".encode("latin-1"), "File is not UTF-8 text"),
])
def test_unreadable_files_are_rejected_at_upload(client, auth, filename, data, detail):
    response = upload(client, auth, data=data, filename=filename)
    assert response.status_code == 422
    assert response.json()["detail"] == detail
    assert count(models.Meeting) == 0
    assert stored_files() == []


@pytest.mark.parametrize("filename, data, media_type", [
    ("sync.vtt", VTT, "text/vtt; charset=utf-8"),
    ("notes.txt", TXT, "text/plain; charset=utf-8"),
    ("teams.docx", docx("Alice: hi"),
     "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
])
def test_download_is_served_as_its_own_file_type(client, auth, filename, data, media_type):
    meeting_id = upload(client, auth, data=data, filename=filename).json()["id"]
    response = client.get(f"/api/meetings/{meeting_id}/file", headers=auth)
    assert response.status_code == 200
    assert response.headers["content-type"] == media_type
    assert response.content == data
