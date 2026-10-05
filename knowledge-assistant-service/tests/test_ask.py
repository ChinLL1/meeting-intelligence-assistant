"""Endpoint tests for POST /ask: retrieval, the prompt, citations, follow-ups and failures.

Needs the kas-db container running with migrations applied (alembic upgrade head).
BGE-M3 and Gemini are swapped for fakes, so no model download, GPU or API key is needed.
"""

import math
import uuid
import zlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from src.answering import NOT_FOUND
from src.db import SessionLocal
from src.generation.llm import GenerationError
from src.generation.prompt import ANSWER_INSTRUCTIONS, REWRITE_INSTRUCTIONS
from src.main import app, get_embedder, get_generator
from src.models import Chunk, Meeting
from src.retrieval.bm25 import tokenize
from src.retrieval.dense import BGE_DIMENSIONS, normalize
from src.retrieval.hybrid import HybridRetriever
from src.retrieval.search import DENSE_WEIGHT, search_chunks

# four speakers who never speak twice in a row, so the four cues stay four turns (0 to 3)
VTT = b"""WEBVTT

00:00:01.000 --> 00:00:03.000
Alice: We need to decide on the sensor supplier this week.

00:00:03.000 --> 00:00:05.000
Bob: The first firm is cheaper but slower to deliver.

00:00:05.000 --> 00:00:08.000
Carol: Then we go with the second firm.

00:00:08.000 --> 00:00:10.000
Dan: I will email the second firm by Friday.
"""

OTHER_VTT = b"""WEBVTT

00:00:01.000 --> 00:00:03.000
Erin: The marketing launch moves to next quarter.
"""


class FakeEmbedder:
    """Texts that share words get similar vectors: each word adds 1 at a position picked
    by hashing it. The constant in position 0 keeps every similarity above zero."""

    def __init__(self):
        self.queries = []

    def embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        if task_type == "RETRIEVAL_QUERY":
            self.queries.extend(texts)
        vectors = []
        for text in texts:
            vector = [0.01] + [0.0] * (BGE_DIMENSIONS - 1)
            for word in tokenize(text):
                vector[1 + zlib.crc32(word.encode()) % (BGE_DIMENSIONS - 1)] += 1.0
            vectors.append(vector)
        return vectors


class ScatterEmbedder:
    """Gives every text its own fixed direction, unrelated to its words, so no two
    similarities are ever equal. With FakeEmbedder, texts that share one word with a
    question tie exactly, and Postgres (32-bit numbers) breaks a tie differently from
    Python (64-bit); real embeddings do not tie, so the ranking test should not either."""

    def embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        return [
            [(zlib.crc32(f"{i}:{text}".encode()) % 2001 - 1000) / 1000 for i in range(32)]
            + [0.0] * (BGE_DIMENSIONS - 32)
            for text in texts
        ]


class FakeGenerator:
    """Stands in for Gemini: replies from a list, and records what it was asked."""

    def __init__(self):
        self.replies = []
        self.calls = []   # (instructions, prompt) per call
        self.error = None

    def generate(self, instructions: str, prompt: str) -> str:
        if self.error:
            raise self.error
        self.calls.append((instructions, prompt))
        return self.replies.pop(0)


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture
def generator():
    return FakeGenerator()


@pytest.fixture
def client(embedder, generator):
    app.dependency_overrides[get_embedder] = lambda: embedder
    app.dependency_overrides[get_generator] = lambda: generator
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def index(client, data: bytes = VTT) -> str:
    meeting_id = f"test-{uuid.uuid4().hex[:12]}"
    response = client.post("/index", data={"meeting_id": meeting_id},
                           files={"file": ("sync.vtt", data, "text/vtt")})
    assert response.status_code == 200, response.text
    return meeting_id


@pytest.fixture
def meeting_id(client):
    mid = index(client)
    yield mid
    client.delete(f"/meetings/{mid}")


def ask(client, meeting_id: str, question: str = "Which supplier did they choose?", history=None):
    return client.post("/ask", json={
        "meeting_id": meeting_id, "question": question, "history": history or []})


def test_answer_cites_only_turns_the_model_was_shown(client, meeting_id, generator):
    # 99 is not a turn of this meeting: the model made it up, so it must not come back
    generator.replies = ["They chose the second firm [2]. Dan will email them by Friday [3][99]."]
    response = ask(client, meeting_id)
    assert response.status_code == 200, response.text

    assert response.json() == {
        "answer": "They chose the second firm. Dan will email them by Friday.",
        "citations": [{"turn_start": 2, "turn_end": 3}],
        "standalone_question": "Which supplier did they choose?",
        # the whole four-turn meeting is one chunk, and that chunk was given to the model
        "retrieved": [{"turn_start": 0, "turn_end": 3}],
    }


def test_prompt_holds_the_numbered_turns_and_the_grounding_rules(client, meeting_id, generator):
    generator.replies = ["The second firm [2]."]
    ask(client, meeting_id)

    assert len(generator.calls) == 1, "a first question needs no rewrite call"
    instructions, prompt = generator.calls[0]
    assert instructions == ANSWER_INSTRUCTIONS
    assert "[0] Alice: We need to decide on the sensor supplier this week." in prompt
    assert "[2] Carol: Then we go with the second firm." in prompt
    assert prompt.endswith("Question: Which supplier did they choose?")


def test_follow_up_is_rewritten_before_it_is_searched(client, meeting_id, generator, embedder):
    generator.replies = ["Who will email the second firm?", "Dan will, by Friday [3]."]
    history = [{"role": "user", "content": "Which supplier did they choose?"},
               {"role": "assistant", "content": "They chose the second firm."}]
    response = ask(client, meeting_id, "Who will email them?", history)
    assert response.status_code == 200, response.text

    (rewrite_instructions, rewrite_prompt), (answer_instructions, answer_prompt) = generator.calls
    assert rewrite_instructions == REWRITE_INSTRUCTIONS
    assert "User: Which supplier did they choose?\nAssistant: They chose the second firm." in rewrite_prompt
    assert rewrite_prompt.endswith("Latest question: Who will email them?")

    # the rewritten question, not the vague one, is what gets embedded, searched and answered
    assert embedder.queries == ["Who will email the second firm?"]
    assert answer_instructions == ANSWER_INSTRUCTIONS
    assert answer_prompt.endswith("Question: Who will email the second firm?")
    body = response.json()
    assert body["standalone_question"] == "Who will email the second firm?"
    assert body["citations"] == [{"turn_start": 3, "turn_end": 3}]


def test_no_answer_reply_becomes_a_plain_message_with_no_citations(client, meeting_id, generator):
    generator.replies = ["NO_ANSWER"]
    body = ask(client, meeting_id, "What is the marketing budget?").json()
    assert body["answer"] == NOT_FOUND
    assert body["citations"] == []


def test_answer_without_markers_has_no_citations(client, meeting_id, generator):
    # sources are never guessed: no marker from the model means nothing is cited
    generator.replies = ["They chose the second firm."]
    body = ask(client, meeting_id).json()
    assert body["answer"] == "They chose the second firm."
    assert body["citations"] == []


def test_search_stays_inside_the_asked_meeting(client, meeting_id, generator):
    other = index(client, OTHER_VTT)
    try:
        generator.replies = ["NO_ANSWER"]
        ask(client, meeting_id, "When is the marketing launch?")
        prompt = generator.calls[0][1]
        assert "sensor supplier" in prompt
        assert "marketing launch moves" not in prompt, "another meeting's transcript leaked in"
    finally:
        client.delete(f"/meetings/{other}")


def test_unknown_meeting_is_404_and_no_model_is_called(client, generator):
    response = ask(client, "never-indexed")
    assert response.status_code == 404
    assert response.json()["detail"] == "meeting not found"
    assert generator.calls == []


def test_model_failure_is_503(client, meeting_id, generator):
    generator.error = GenerationError("gemini-3.8-flash: 503 UNAVAILABLE")
    response = ask(client, meeting_id)
    assert response.status_code == 503
    assert response.json()["detail"] == (
        "answer generation unavailable: gemini-3.8-flash: 503 UNAVAILABLE")


def test_missing_api_key_is_503_while_uploads_keep_working(client, meeting_id, monkeypatch, tmp_path):
    # the real get_generator this time, on a machine with no key and no .env file
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr("src.generation.llm.ENV_PATH", tmp_path / "missing.env")
    del app.dependency_overrides[get_generator]
    get_generator.cache_clear()

    response = ask(client, meeting_id)
    assert response.status_code == 503
    assert "GEMINI_API_KEY is not set" in response.json()["detail"]
    assert client.get("/health").status_code == 200
    assert client.get("/").status_code == 200


@pytest.mark.parametrize("payload", [
    {"meeting_id": "m1", "question": "   "},
    {"meeting_id": "m1"},
    {"question": "Which supplier?"},
    {"meeting_id": "team/42", "question": "Which supplier?"},
    {"meeting_id": "m1", "question": "x" * 2001},
    {"meeting_id": "m1", "question": "Who?", "history": [{"role": "system", "content": "hi"}]},
])
def test_bad_requests_are_rejected(client, generator, payload):
    assert client.post("/ask", json=payload).status_code == 422
    assert generator.calls == []


def test_service_retriever_ranks_like_the_evaluated_one():
    """search_chunks (vectors compared by pgvector) must agree with HybridRetriever
    (vectors compared in Python), the retriever the findings numbers were measured with."""
    contents = [
        "Alice: Welcome everyone, let us start the weekly sync.",
        "Bob: The sensor supplier quoted a higher price than last year for the same parts.",
        "Carol: Marketing wants the launch moved to next quarter because of the trade show.",
        "Dan: The budget review is on Thursday and the supplier contract is the first item.",
        "Erin: Our test coverage dropped after the refactor, so I am adding regression tests.",
        "Alice: The second supplier can deliver the sensor in two weeks at a lower price.",
        "Bob: I will draft the contract for the second supplier and send it to legal today.",
        "Carol: The trade show booth is booked and the brochures are being printed.",
        "Dan: Travel costs are over budget, mostly flights.",
        "Erin: The login bug is fixed and deployed.",
        "Alice: Any other business before we close?",
        "Bob: Only that the supplier decision needs sign-off from finance before Friday.",
    ]
    embedder = ScatterEmbedder()
    chunks = [{"turn_start": i, "turn_end": i, "content": c} for i, c in enumerate(contents)]
    vectors = [normalize(v) for v in embedder.embed(contents, task_type="RETRIEVAL_DOCUMENT")]

    meeting_id = f"test-{uuid.uuid4().hex[:12]}"
    with SessionLocal() as session:
        session.add(Meeting(id=meeting_id, filename="m.vtt", format="vtt", speakers_detected=True))
        session.flush()
        session.add_all(
            Chunk(meeting_id=meeting_id, turn_start=c["turn_start"], turn_end=c["turn_end"],
                  speakers=[], content=c["content"], embedding=vector)
            for c, vector in zip(chunks, vectors)
        )
        session.commit()
        try:
            evaluated = HybridRetriever(chunks, embedder, fusion="rrf", dense_weight=DENSE_WEIGHT)
            for question in ["Which sensor supplier did they pick and at what price?",
                             "What happened with the budget?",
                             "Who is drafting the contract?"]:
                vector = normalize(embedder.embed([question], task_type="RETRIEVAL_QUERY")[0])
                got = search_chunks(session, meeting_id, question, vector, k=5)
                want = evaluated.search(question, k=5)
                assert [c["turn_start"] for c in got] == [c["turn_start"] for c in want], question

                # the similarity Postgres computed is the cosine similarity Python computes
                for chunk in got:
                    in_python = sum(a * b for a, b in zip(vector, vectors[chunk["turn_start"]]))
                    assert math.isclose(chunk["similarity"], in_python, abs_tol=1e-5), chunk
        finally:
            session.execute(delete(Meeting).where(Meeting.id == meeting_id))
            session.commit()
