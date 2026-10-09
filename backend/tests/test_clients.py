"""The HTTP clients against a mocked transport: request shapes and error mapping."""

import json

import httpx2
import pytest

from src.clients import AIProcessingClient, KnowledgeAssistantClient, TranscriptRejected, UpstreamError


def client_for(cls, handler):
    return cls("http://service", timeout=5, transport=httpx2.MockTransport(handler))


def test_ai_process_posts_the_documented_body():
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx2.Response(200, json={"meeting_id": 7, "summary": "s", "action_items": [],
                                          "decisions": [], "topics": []})

    result = client_for(AIProcessingClient, handler).process(7, "Alice: hi")
    assert seen == {"path": "/processing/process", "body": {"meeting_id": 7, "transcript": "Alice: hi"}}
    assert result["summary"] == "s"


def test_ai_errors_become_upstream_errors():
    bad_gateway = lambda request: httpx2.Response(502, json={"detail": "The language model failed."})
    with pytest.raises(UpstreamError) as raised:
        client_for(AIProcessingClient, bad_gateway).process(1, "x")
    assert str(raised.value) == "AI Processing Service: The language model failed."

    not_json = lambda request: httpx2.Response(200, text="<html>")
    with pytest.raises(UpstreamError, match="not a JSON object"):
        client_for(AIProcessingClient, not_json).process(1, "x")

    def refuse(request):
        raise httpx2.ConnectError("connection refused")
    with pytest.raises(UpstreamError, match="unreachable"):
        client_for(AIProcessingClient, refuse).process(1, "x")

    def slow(request):
        raise httpx2.ReadTimeout("too slow")
    with pytest.raises(UpstreamError, match="timed out"):
        client_for(AIProcessingClient, slow).process(1, "x")
    assert client_for(AIProcessingClient, refuse).is_up() is False


def test_kas_index_sends_a_multipart_upload_with_a_string_id():
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["path"] = request.url.path
        seen["body"] = request.content
        return httpx2.Response(200, json={"meeting_id": "12", "turns": []})

    client_for(KnowledgeAssistantClient, handler).index(12, "sync.vtt", b"WEBVTT data")
    assert seen["path"] == "/index"
    assert b'name="meeting_id"\r\n\r\n12\r\n' in seen["body"]
    assert b'filename="sync.vtt"' in seen["body"] and b"WEBVTT data" in seen["body"]


def test_kas_422_is_a_rejected_transcript_with_the_parser_message():
    handler = lambda request: httpx2.Response(422, json={"detail": "unsupported file type .pdf"})
    with pytest.raises(TranscriptRejected, match="unsupported file type .pdf"):
        client_for(KnowledgeAssistantClient, handler).index(1, "a.pdf", b"x")

    # FastAPI's own validation errors carry a list instead of a string
    handler = lambda request: httpx2.Response(422, json={"detail": [{"msg": "Field required"}]})
    with pytest.raises(TranscriptRejected, match="Field required"):
        client_for(KnowledgeAssistantClient, handler).index(1, "a.vtt", b"x")


def test_kas_delete_treats_missing_as_done():
    client_for(KnowledgeAssistantClient, lambda r: httpx2.Response(204)).delete(1)
    client_for(KnowledgeAssistantClient, lambda r: httpx2.Response(404, json={"detail": "x"})).delete(1)
    with pytest.raises(UpstreamError):
        client_for(KnowledgeAssistantClient, lambda r: httpx2.Response(500)).delete(1)


def test_kas_ask_request_and_failures():
    seen = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx2.Response(200, json={"answer": "Friday", "citations": []})

    history = [{"role": "user", "content": "hi"}]
    assert client_for(KnowledgeAssistantClient, handler).ask(3, "When?", history)["answer"] == "Friday"
    assert seen == {"path": "/ask",
                    "body": {"meeting_id": "3", "question": "When?", "history": history}}

    # today's Knowledge Assistant Service has no /ask route yet: FastAPI answers 404
    missing = lambda request: httpx2.Response(404, json={"detail": "Not Found"})
    with pytest.raises(UpstreamError, match="cannot answer questions"):
        client_for(KnowledgeAssistantClient, missing).ask(3, "When?", [])

    empty = lambda request: httpx2.Response(200, json={"answer": "  "})
    with pytest.raises(UpstreamError, match="returned no answer"):
        client_for(KnowledgeAssistantClient, empty).ask(3, "When?", [])
