"""Shared fixtures. The tests need no Postgres, no other services and no API key:
the database is a throwaway SQLite file and both downstream services are fakes.
"""

import os
import shutil
import tempfile
from pathlib import Path

# must be set before src is imported: settings are read once at import time
_tmp = Path(tempfile.mkdtemp(prefix="backend-tests-"))
os.environ["BACKEND_DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["BACKEND_STORAGE_DIR"] = str(_tmp / "storage")
os.environ["BACKEND_JWT_SECRET"] = "test-secret-that-is-long-enough-for-hs256"

import pytest
from fastapi.testclient import TestClient

from src.clients import TranscriptRejected, UpstreamError, get_ai_client, get_kas_client
from src.db import engine
from src.main import app
from src.models import Base

VTT = b"""WEBVTT

1
00:00:01.000 --> 00:00:03.000
Alice: We need to decide on the sensor supplier.

2
00:00:03.000 --> 00:02:05.000
Bob: Then we go with the second firm. I will email them by Friday.
"""

TURNS = [
    {"index": 0, "speaker": "Alice", "content": "We need to decide on the sensor supplier.",
     "start": 1.0, "end": 3.0},
    {"index": 1, "speaker": "Bob",
     "content": "Then we go with the second firm. I will email them by Friday.",
     "start": 3.0, "end": 125.0},
]


class FakeKas:
    """Stands in for the Knowledge Assistant Service; set `error` to make a call fail."""

    def __init__(self):
        self.indexed: dict[int, bytes] = {}
        self.questions: list[tuple[int, str, list[dict]]] = []
        self.error: Exception | None = None
        self.answer = {"answer": "They chose the second firm.",
                       "citations": [{"turn_start": 1, "turn_end": 1}]}

    def _maybe_fail(self):
        if self.error:
            raise self.error

    def is_up(self):
        return True

    def index(self, meeting_id, filename, data):
        self._maybe_fail()
        # like the real parser, a .vtt must start with its header; .txt and .docx have none
        if filename.endswith(".vtt") and not data.startswith(b"WEBVTT"):
            raise TranscriptRejected("no speech found in transcript")
        self.indexed[meeting_id] = data
        return {"meeting_id": str(meeting_id), "format": "vtt", "speakers_detected": True,
                "chunks": 1, "turns": TURNS}

    def delete(self, meeting_id):
        self._maybe_fail()
        self.indexed.pop(meeting_id, None)

    def ask(self, meeting_id, question, history):
        self._maybe_fail()
        self.questions.append((meeting_id, question, history))
        return self.answer


class FakeAi:
    """Stands in for the AI Processing Service."""

    def __init__(self):
        self.transcripts: list[str] = []
        self.error: Exception | None = None
        self.result: dict | None = None   # a test can set what the service answers

    def is_up(self):
        return False

    def process(self, meeting_id, transcript):
        if self.error:
            raise self.error
        self.transcripts.append(transcript)
        if self.result:
            return self.result
        return {
            "meeting_id": meeting_id,
            "summary": "The team picked a sensor supplier.",
            "action_items": [{"person": "Bob", "task": "Email the second firm", "deadline": "Friday"},
                             {"person": None, "task": "Review the budget", "deadline": None}],
            "decisions": [{"decision": "Go with the second firm."}],
            "topics": ["Sensor supplier"],
        }


@pytest.fixture
def kas():
    return FakeKas()


@pytest.fixture
def ai():
    return FakeAi()


@pytest.fixture
def client(kas, ai):
    """An unauthenticated client on an empty database and empty file storage."""
    shutil.rmtree(_tmp / "storage", ignore_errors=True)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    app.dependency_overrides[get_kas_client] = lambda: kas
    app.dependency_overrides[get_ai_client] = lambda: ai
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def register(client, email="alice@example.com", password="correct horse", name="Alice"):
    response = client.post("/api/auth/register",
                           json={"email": email, "password": password, "name": name})
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['accessToken']}"}


@pytest.fixture
def auth(client):
    """Authorization headers for a freshly registered user."""
    return register(client)


def upload(client, headers, data: bytes = VTT, filename="sync.vtt", title="Weekly sync"):
    return client.post("/api/meetings", headers=headers, data={"title": title},
                       files={"file": (filename, data, "text/vtt")})


@pytest.fixture
def meeting_id(client, auth):
    """A meeting that has been uploaded and fully processed."""
    response = upload(client, auth)
    assert response.status_code == 202, response.text
    return response.json()["id"]


__all__ = ["UpstreamError", "VTT", "register", "upload"]
