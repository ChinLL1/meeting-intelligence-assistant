"""Endpoint tests for POST /index, DELETE /meetings/{id} and GET /health.

Needs the kas-db container running with migrations applied (alembic upgrade head).
BGE-M3 is swapped for a fake embedder, so no model download or GPU is needed.
"""

import math
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from src.db import SessionLocal
from src.main import app, get_embedder
from src.models import Chunk, Meeting, Turn
from src.parsing.docx import _docx
from src.retrieval.dense import BGE_DIMENSIONS

VTT = b"""WEBVTT

1
00:00:01.000 --> 00:00:03.000
Alice: We need to decide on the sensor supplier.

2
00:00:03.000 --> 00:00:05.000
Alice: The budget is tight this quarter.

3
00:00:05.000 --> 00:00:08.000
Bob: Then we go with the second firm.
"""


class FakeEmbedder:
    def embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        return [[float(len(t))] + [1.0] * (BGE_DIMENSIONS - 1) for t in texts]


@pytest.fixture
def client():
    app.dependency_overrides[get_embedder] = FakeEmbedder
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def meeting_id(client):
    mid = f"test-{uuid.uuid4().hex[:12]}"
    yield mid
    client.delete(f"/meetings/{mid}")


def upload(client, meeting_id: str, data: bytes = VTT, filename: str = "sync.vtt"):
    return client.post(
        "/index",
        data={"meeting_id": meeting_id},
        files={"file": (filename, data, "text/vtt")},
    )


def count(model, meeting_id: str) -> int:
    with SessionLocal() as session:
        column = model.id if model is Meeting else model.meeting_id
        return session.scalar(select(func.count()).where(column == meeting_id))


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_index_returns_merged_turns_and_stores_everything(client, meeting_id):
    response = upload(client, meeting_id)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["format"] == "vtt"
    assert body["speakers_detected"] is True
    assert body["chunks"] == 1
    assert [(t["index"], t["speaker"]) for t in body["turns"]] == [(0, "Alice"), (1, "Bob")]
    assert body["turns"][0]["content"] == (
        "We need to decide on the sensor supplier. The budget is tight this quarter."
    )
    assert (body["turns"][0]["start"], body["turns"][0]["end"]) == (1.0, 5.0)

    assert count(Meeting, meeting_id) == 1
    assert count(Turn, meeting_id) == 2
    with SessionLocal() as session:
        chunk = session.scalars(select(Chunk).where(Chunk.meeting_id == meeting_id)).one()
    assert (chunk.turn_start, chunk.turn_end) == (0, 1)
    assert chunk.speakers == ["Alice", "Bob"]
    assert len(chunk.embedding) == BGE_DIMENSIONS
    assert math.isclose(math.sqrt(sum(float(x) ** 2 for x in chunk.embedding)), 1.0, rel_tol=1e-5)


def test_reupload_replaces_previous_copy(client, meeting_id):
    assert upload(client, meeting_id).status_code == 200
    short = b"WEBVTT\n\n00:01.000 --> 00:02.000\nCarol: Just one line.\n"
    assert upload(client, meeting_id, data=short).status_code == 200

    assert count(Meeting, meeting_id) == 1
    assert count(Turn, meeting_id) == 1
    assert count(Chunk, meeting_id) == 1


def test_rejected_upload_keeps_previous_copy(client, meeting_id):
    assert upload(client, meeting_id).status_code == 200

    response = upload(client, meeting_id, data=b"%PDF-1.7", filename="notes.pdf")
    assert response.status_code == 422
    assert "unsupported file type .pdf" in response.json()["detail"]
    assert count(Turn, meeting_id) == 2


def test_missing_meeting_id_is_rejected(client):
    response = client.post("/index", files={"file": ("sync.vtt", VTT, "text/vtt")})
    assert response.status_code == 422


@pytest.mark.parametrize("bad_id", ["team/42", "", "a" * 65, "has space", "ünïcode"])
def test_meeting_id_outside_the_allowed_characters_is_rejected(client, bad_id):
    # "team/42" used to index fine and then 404 on DELETE, leaving an orphan meeting
    assert upload(client, bad_id).status_code == 422
    assert count(Meeting, bad_id) == 0


def test_delete_removes_turns_and_chunks(client, meeting_id):
    assert upload(client, meeting_id).status_code == 200

    assert client.delete(f"/meetings/{meeting_id}").status_code == 204
    assert count(Meeting, meeting_id) == 0
    assert count(Turn, meeting_id) == 0
    assert count(Chunk, meeting_id) == 0
    assert client.delete(f"/meetings/{meeting_id}").status_code == 404


@pytest.mark.parametrize("filename, data", [
    ("otter.txt", b"Alice  0:05\nWe need a supplier.\n\nBob  0:09\nThe second firm.\n"),
    ("teams.docx", _docx("Alice   0:05\nWe need a supplier.", "Bob   0:09\nThe second firm.")),
])
def test_txt_and_docx_uploads_are_indexed_like_vtt(client, meeting_id, filename, data):
    response = upload(client, meeting_id, data=data, filename=filename)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["format"] == filename.rsplit(".", 1)[1]
    assert body["speakers_detected"] is True
    assert [(t["index"], t["speaker"], t["content"], t["start"]) for t in body["turns"]] == [
        (0, "Alice", "We need a supplier.", 5.0), (1, "Bob", "The second firm.", 9.0)]
    assert count(Turn, meeting_id) == 2
    assert count(Chunk, meeting_id) == 1


def test_file_named_docx_that_is_not_a_word_document_is_rejected(client, meeting_id):
    response = upload(client, meeting_id, data=b"**Meeting transcript**", filename="meeting.docx")
    assert response.status_code == 422
    assert response.json()["detail"] == "not a valid .docx file"
    assert count(Meeting, meeting_id) == 0
