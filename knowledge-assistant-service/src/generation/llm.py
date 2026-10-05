"""The language model behind the answers: Gemini, through Google's google-genai library.

Everything else only needs one thing from a model, generate(instructions, prompt) -> text,
so another provider can be added as another class with that method, and the tests use a
fake with the same method.

The key is read from GEMINI_API_KEY, in the environment or the repo-root .env file.
"""

import logging
import os
import threading

from ..retrieval.dense import ENV_PATH

logger = logging.getLogger(__name__)

# tried in order. On the free tier the newest model often answers "503 high demand"
# (5 of 13 calls on 2026-10-04) while older ones are fine, so the older ones are the
# fallback: it costs nothing and keeps a demo alive. Override with KAS_GEMINI_MODELS.
MODELS = (
    os.environ.get("KAS_GEMINI_MODELS") or "gemini-3.8-flash,gemini-3.6-flash,gemini-3.5-flash"
).split(",")
# per model call. The backend waits up to 300 s for this service, and the worst case is
# two calls (rewrite, then answer) to each of three models: 6 x 30 = 180 s.
TIMEOUT_SECONDS = 30
# how long the model reasons before it writes. Answering from excerpts it has been handed
# needs little: "low" took 3.7 s where the default took 14 s, with the same answer.
THINKING_LEVEL = "low"
# 429 = rate limit or quota, 5xx = Google's side is overloaded or broken: another model
# may still answer. Anything else (bad key, bad request) would fail the same way again.
MOVE_ON_CODES = {429, 500, 502, 503, 504}


class GenerationError(Exception):
    """No model could produce an answer (no key, quota used up, every model failed)."""


class GeminiGenerator:
    """Calls Gemini, falling back to the next model in MODELS when one is unavailable."""

    def __init__(self, models: list[str] | None = None, client=None) -> None:
        """Connect to Gemini. client is only passed by tests, to avoid the network."""
        self.models = models or MODELS
        if client is None:
            from dotenv import load_dotenv
            from google import genai
            from google.genai import types

            load_dotenv(ENV_PATH)
            if not (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")):
                raise GenerationError("GEMINI_API_KEY is not set")
            # the library counts its timeout in milliseconds
            client = genai.Client(http_options=types.HttpOptions(timeout=TIMEOUT_SECONDS * 1000))
        self._client = client

    def generate(self, instructions: str, prompt: str) -> str:
        """Make one model call and return its text.

        instructions is the system prompt, prompt the message. Each model is tried once,
        in order: a rate limit, a server error, a timeout or an empty reply moves on to
        the next one. There are no repeat attempts on the same model, so a failure shows
        up quickly instead of hiding behind retries. Raises GenerationError when no model
        answers.
        """
        # httpx is the HTTP library inside google-genai; timeouts surface as its errors
        import httpx
        from google.genai import errors, types

        config = types.GenerateContentConfig(
            system_instruction=instructions,
            # 0 = always pick the most likely next word: the same question gives the same answer
            temperature=0,
            thinking_config=types.ThinkingConfig(thinking_level=THINKING_LEVEL),
            # no tools are used; this also stops the library warning about them
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )

        failures = []
        for model in self.models:
            try:
                response = self._client.models.generate_content(
                    model=model, contents=prompt, config=config
                )
            except errors.APIError as error:
                if error.code not in MOVE_ON_CODES:
                    raise GenerationError(f"{model}: {error.code} {error.message}") from None
                failures.append(f"{model}: {error.code} {error.status}")
                continue
            except httpx.HTTPError as error:
                failures.append(f"{model}: {type(error).__name__}")
                continue

            text = (response.text or "").strip()
            if text:
                if failures:
                    # a fallback that nobody can see would hide a used-up quota for days
                    logger.warning("answered by %s after %s", model, "; ".join(failures))
                return text
            failures.append(f"{model}: empty reply")

        raise GenerationError("; ".join(failures))


class OpenAIGenerator:
    """Calls one OpenAI model. A comparison arm for the evaluation; the service uses Gemini.

    usage adds up the tokens of every call, so a run can report what it cost. The key is
    read from OPENAI_API_KEY, in the environment or the repo-root .env file.
    """

    def __init__(self, model: str, effort: str = "low", max_retries: int = 0, client=None) -> None:
        """effort is how long the model reasons before writing ("low" matches the Gemini
        setting). max_retries is 0 for one question at a time; a long evaluation run
        passes more, so one rate-limit reply does not lose the run. client is for tests."""
        self.model = model
        self.effort = effort
        self.usage = {"calls": 0, "input_tokens": 0, "output_tokens": 0}
        self._lock = threading.Lock()
        if client is None:
            from dotenv import load_dotenv
            from openai import OpenAI

            load_dotenv(ENV_PATH)
            if not os.environ.get("OPENAI_API_KEY"):
                raise GenerationError("OPENAI_API_KEY is not set")
            client = OpenAI(max_retries=max_retries, timeout=TIMEOUT_SECONDS * 4)
        self._client = client

    def generate(self, instructions: str, prompt: str) -> str:
        """Make one model call and return its text; GenerationError if it fails.

        These models do not accept a temperature, so the same prompt can give slightly
        different answers from one call to the next.
        """
        import openai

        try:
            response = self._client.responses.create(
                model=self.model, instructions=instructions, input=prompt,
                reasoning={"effort": self.effort},
            )
        except openai.APIError as error:
            status = getattr(error, "status_code", "")
            raise GenerationError(f"{self.model}: {type(error).__name__} {status}".strip()) from None

        # several evaluation threads share one generator, hence the lock
        with self._lock:
            self.usage["calls"] += 1
            self.usage["input_tokens"] += response.usage.input_tokens
            self.usage["output_tokens"] += response.usage.output_tokens

        text = (response.output_text or "").strip()
        if not text:
            raise GenerationError(f"{self.model}: empty reply")
        return text
