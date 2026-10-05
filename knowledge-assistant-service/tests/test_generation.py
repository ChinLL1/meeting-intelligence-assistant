"""Tests for the model clients: Gemini's fallback between models, and the OpenAI client
the evaluation uses. Fake clients stand in for both libraries, so nothing here touches the
network or needs an API key."""

from types import SimpleNamespace

import httpx
import httpx2
import openai
import pytest
from google.genai import errors

from src.generation.llm import GeminiGenerator, GenerationError, OpenAIGenerator


def api_error(code: int, status: str) -> errors.APIError:
    return errors.APIError(code, {"error": {"code": code, "message": f"{status} message", "status": status}})


class FakeClient:
    """outcomes maps a model name to the text it returns or the exception it raises."""

    def __init__(self, outcomes: dict):
        self.outcomes = outcomes
        self.called = []
        self.models = SimpleNamespace(generate_content=self._generate_content)

    def _generate_content(self, model, contents, config):
        self.called.append(model)
        outcome = self.outcomes[model]
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)


def generate(outcomes: dict) -> tuple[str, list[str]]:
    client = FakeClient(outcomes)
    text = GeminiGenerator(models=list(outcomes), client=client).generate("instructions", "prompt")
    return text, client.called


def test_first_model_answers_and_the_second_is_never_called():
    assert generate({"new": " The second firm [2]. \n", "old": "unused"}) == (
        "The second firm [2].", ["new"])


@pytest.mark.parametrize("failure", [
    api_error(503, "UNAVAILABLE"),         # "high demand", seen on the free tier
    api_error(429, "RESOURCE_EXHAUSTED"),  # rate limit or daily quota
    httpx.ReadTimeout("timed out"),
    "",                                    # a reply with no text
    None,
])
def test_an_unavailable_model_falls_back_to_the_next(failure):
    assert generate({"new": failure, "old": "answer"}) == ("answer", ["new", "old"])


def test_a_fallback_is_logged_with_the_reason(caplog):
    # the free tier allows 20 requests a day per model: a silent fallback would hide that
    with caplog.at_level("WARNING", logger="src.generation.llm"):
        generate({"new": api_error(429, "RESOURCE_EXHAUSTED"), "old": "answer"})
    assert caplog.messages == ["answered by old after new: 429 RESOURCE_EXHAUSTED"]

    caplog.clear()
    with caplog.at_level("WARNING", logger="src.generation.llm"):
        generate({"new": "answer", "old": "unused"})
    assert caplog.messages == [], "no log line when the first model answers"


def test_every_model_failing_reports_each_reason():
    with pytest.raises(GenerationError) as raised:
        generate({"new": api_error(503, "UNAVAILABLE"), "old": httpx.ConnectTimeout("slow")})
    assert str(raised.value) == "new: 503 UNAVAILABLE; old: ConnectTimeout"


def test_a_bad_key_stops_at_once_without_trying_other_models():
    client = FakeClient({"new": api_error(400, "INVALID_ARGUMENT"), "old": "unused"})
    with pytest.raises(GenerationError, match="new: 400 INVALID_ARGUMENT message"):
        GeminiGenerator(models=["new", "old"], client=client).generate("instructions", "prompt")
    assert client.called == ["new"]


class FakeOpenAI:
    """outcome is the text every call returns, or the exception every call raises."""

    def __init__(self, outcome):
        self.outcome = outcome
        self.requests = []
        self.responses = SimpleNamespace(create=self._create)

    def _create(self, **request):
        self.requests.append(request)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return SimpleNamespace(output_text=self.outcome,
                               usage=SimpleNamespace(input_tokens=100, output_tokens=7))


def test_openai_generator_returns_the_text_and_adds_up_the_tokens():
    client = FakeOpenAI(" The second firm [2]. \n")
    generator = OpenAIGenerator("gpt-test", client=client)

    assert generator.generate("instructions", "prompt") == "The second firm [2]."
    generator.generate("instructions", "prompt")
    assert generator.usage == {"calls": 2, "input_tokens": 200, "output_tokens": 14}
    # these models reject a temperature, so none is sent
    assert client.requests[0] == {"model": "gpt-test", "instructions": "instructions",
                                  "input": "prompt", "reasoning": {"effort": "low"}}


@pytest.mark.parametrize("outcome, message", [
    (openai.APIConnectionError(request=httpx2.Request("POST", "https://example.invalid")),
     "gpt-test: APIConnectionError"),
    ("   ", "gpt-test: empty reply"),
])
def test_openai_generator_failures_become_generation_errors(outcome, message):
    with pytest.raises(GenerationError, match=message):
        OpenAIGenerator("gpt-test", client=FakeOpenAI(outcome)).generate("instructions", "prompt")
