"""HTTP clients for the two services the backend orchestrates.

AI Processing Service (:8001)       POST /processing/process   summary, actions, decisions, topics
Knowledge Assistant Service (:8002) POST /index                parse, chunk and embed a transcript
                                    DELETE /meetings/{id}      forget a meeting
                                    POST /ask                  question answering with citations

The browser never talks to these services; every call goes through here. Failures are
raised as UpstreamError (the service is down or misbehaving) or TranscriptRejected (the
service understood the request and refused the file), never as raw HTTP exceptions.
"""

import httpx2

from .config import settings


class UpstreamError(Exception):
    """A downstream service could not be reached or returned something unusable."""

    def __init__(self, service: str, message: str) -> None:
        super().__init__(f"{service}: {message}")
        self.service = service
        self.message = message


class TranscriptRejected(Exception):
    """The Knowledge Assistant Service could not parse the uploaded file (its 422)."""


def _detail(response: httpx2.Response) -> str:
    """Pull FastAPI's {"detail": ...} out of an error response, falling back to the status."""
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list) and detail and isinstance(detail[0], dict):
        return str(detail[0].get("msg", detail[0]))
    return f"HTTP {response.status_code}"


class _ServiceClient:
    name = "service"

    def __init__(self, base_url: str, timeout: float,
                 transport: httpx2.BaseTransport | None = None) -> None:
        self._http = httpx2.Client(base_url=base_url, timeout=timeout, transport=transport)

    def _request(self, method: str, path: str, **kwargs) -> httpx2.Response:
        try:
            return self._http.request(method, path, **kwargs)
        except httpx2.TimeoutException:
            raise UpstreamError(self.name, "timed out") from None
        except httpx2.HTTPError as error:
            raise UpstreamError(self.name, f"unreachable ({type(error).__name__})") from None

    def _json(self, response: httpx2.Response) -> dict:
        if response.is_error:
            raise UpstreamError(self.name, _detail(response))
        try:
            body = response.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise UpstreamError(self.name, "returned a response that is not a JSON object")
        return body

    def is_up(self, path: str = "/") -> bool:
        """True when the service answers its root (or health) endpoint with a 2xx."""
        try:
            return self._http.get(path, timeout=3).is_success
        except httpx2.HTTPError:
            return False


class AIProcessingClient(_ServiceClient):
    name = "AI Processing Service"

    def process(self, meeting_id: int, transcript: str) -> dict:
        """Analyse a transcript: {meeting_id, summary, action_items, decisions, topics}."""
        response = self._request(
            "POST", "/processing/process",
            json={"meeting_id": meeting_id, "transcript": transcript},
        )
        return self._json(response)


class KnowledgeAssistantClient(_ServiceClient):
    name = "Knowledge Assistant Service"

    def is_up(self, path: str = "/health") -> bool:
        return super().is_up(path)

    def index(self, meeting_id: int, filename: str, data: bytes) -> dict:
        """Make a transcript searchable: {meeting_id, format, speakers_detected, chunks, turns}.

        Raises TranscriptRejected with the parser's message when the file cannot be read.
        """
        response = self._request(
            "POST", "/index",
            data={"meeting_id": str(meeting_id)},
            files={"file": (filename, data, "application/octet-stream")},
        )
        if response.status_code == 422:
            raise TranscriptRejected(_detail(response))
        return self._json(response)

    def delete(self, meeting_id: int) -> None:
        """Remove a meeting's index; one that was never indexed (404) is already gone."""
        response = self._request("DELETE", f"/meetings/{meeting_id}")
        if response.is_error and response.status_code != 404:
            raise UpstreamError(self.name, _detail(response))

    def ask(self, meeting_id: int, question: str, history: list[dict]) -> dict:
        """Answer a question about one meeting: {answer, citations: [{turn_start, turn_end}]}.

        history is the earlier conversation, oldest first, as [{role, content}].
        """
        response = self._request(
            "POST", "/ask",
            json={"meeting_id": str(meeting_id), "question": question, "history": history},
        )
        if response.status_code == 404:
            # either the route does not exist yet or the meeting was never indexed
            raise UpstreamError(self.name, f"cannot answer questions ({_detail(response)})")
        body = self._json(response)
        if not isinstance(body.get("answer"), str) or not body["answer"].strip():
            raise UpstreamError(self.name, "returned no answer")
        return body


_ai_client: AIProcessingClient | None = None
_kas_client: KnowledgeAssistantClient | None = None


def get_ai_client() -> AIProcessingClient:
    """FastAPI dependency: one shared client (and connection pool) per process."""
    global _ai_client
    if _ai_client is None:
        _ai_client = AIProcessingClient(settings.ai_service_url, settings.ai_service_timeout)
    return _ai_client


def get_kas_client() -> KnowledgeAssistantClient:
    global _kas_client
    if _kas_client is None:
        _kas_client = KnowledgeAssistantClient(settings.kas_url, settings.kas_timeout)
    return _kas_client
