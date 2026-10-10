"""Unit tests for the retry in generate_response. No real LLM is used.

Run with:
    pytest tests/unit/test_llm_retry.py -v
"""

from types import SimpleNamespace

import pytest
from google.genai import errors

from src.services import llm_service


def _api_error(code: int, status: str) -> errors.APIError:
    return errors.APIError(code, {"error": {"code": code, "message": f"{status} message", "status": status}})


def _fake_client(monkeypatch, outcomes: list) -> list[str]:
    """Replace the Gemini client with a fake that returns or raises `outcomes` in order;
    return the list of model names it was called with."""
    called = []

    def generate_content(model, contents, config):
        called.append(model)
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)

    monkeypatch.setattr(llm_service, "client", SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    monkeypatch.setattr(llm_service.time, "sleep", lambda seconds: None)   # no real waiting in tests
    monkeypatch.setenv("GEMINI_MODEL", "main-model")
    monkeypatch.delenv("GEMINI_FALLBACK_MODEL", raising=False)
    return called


def test_first_answer_is_returned_without_a_second_call(monkeypatch):
    called = _fake_client(monkeypatch, ['{"summary": "ok"}'])

    assert llm_service.generate_response("prompt") == '{"summary": "ok"}'
    assert called == ["main-model"]


@pytest.mark.parametrize("code, status", [(503, "UNAVAILABLE"), (429, "RESOURCE_EXHAUSTED")])
def test_busy_model_is_tried_once_more(monkeypatch, code, status):
    called = _fake_client(monkeypatch, [_api_error(code, status), '{"summary": "ok"}'])

    assert llm_service.generate_response("prompt") == '{"summary": "ok"}'
    assert called == ["main-model", "main-model"]


def test_second_try_uses_the_fallback_model_when_one_is_set(monkeypatch):
    called = _fake_client(monkeypatch, [_api_error(503, "UNAVAILABLE"), '{"summary": "ok"}'])
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "other-model")

    assert llm_service.generate_response("prompt") == '{"summary": "ok"}'
    assert called == ["main-model", "other-model"]


def test_busy_twice_raises_so_the_endpoint_can_answer_502(monkeypatch):
    called = _fake_client(monkeypatch, [_api_error(503, "UNAVAILABLE"), _api_error(503, "UNAVAILABLE")])

    with pytest.raises(errors.APIError):
        llm_service.generate_response("prompt")
    assert called == ["main-model", "main-model"]


def test_an_error_a_retry_cannot_fix_is_raised_at_once(monkeypatch):
    called = _fake_client(monkeypatch, [_api_error(400, "INVALID_ARGUMENT"), "unused"])

    with pytest.raises(errors.APIError):
        llm_service.generate_response("prompt")
    assert called == ["main-model"]
