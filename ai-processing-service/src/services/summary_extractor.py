import json

from .llm_service import generate_response

def _parse_summary(response: str) -> str:
    """Guardrail between the LLM response and the summary API response.

    Local models can return Markdown, explanatory text, malformed JSON, or
    fields that do not match the summary API contract. This function cleans
    and validates that output before it reaches the frontend.
    """

    # Remove surrounding whitespace that is not part of the JSON payload.
    cleaned_response = response.strip()

    # Guard against Markdown code fences despite the prompt requesting JSON only.
    if cleaned_response.startswith("```"):
        cleaned_response = cleaned_response.split("\n", maxsplit=1)[-1]

        if cleaned_response.endswith("```"):
            cleaned_response = cleaned_response[:-3]

        cleaned_response = cleaned_response.strip()

    # Keep the parser resilient if the model adds a short sentence
    # before or after the JSON object.
    json_start = cleaned_response.find("{")
    json_end = cleaned_response.rfind("}")

    if json_start == -1 or json_end == -1 or json_end < json_start:
        raise ValueError(
            "The language model did not return a JSON object."
        )

    # Convert the extracted JSON string into Python data.
    # Invalid JSON raises an error instead of producing an unreliable response.
    data = json.loads(
        cleaned_response[json_start:json_end + 1]
    )

    raw_summary = data.get("summary")

    # The summary API requires a non-empty string.
    if not isinstance(raw_summary, str) or not raw_summary.strip():
        raise ValueError(
            "The language model response must contain a non-empty summary."
        )

    return raw_summary.strip()

SUMMARY_RULES = """Write one concise, factual paragraph that helps someone understand the meeting
without reading the full transcript.

Include only the most important information:
- the meeting's main purpose or context, when stated;
- the key discussion points;
- explicitly agreed outcomes or decisions; and
- explicitly assigned work or deadlines, only when essential to the outcome.

Rules:
1. Use only facts explicitly present in the transcript.
2. Do not infer status or sentiment. For example, do not say a project is "on track", "successful", or "ready" unless the transcript says so.
3. Do not invent facts, people, dates, owners, deadlines, or outcomes.
4. Mention a proposal only if the transcript shows that it was accepted.
5. Do not use headings, Markdown, or bullet points, and do not add separate lists of decisions, action items, or topics inside the summary.
6. For a short transcript with substantive discussion, write 2 to 4 sentences and aim for 50 to 80 words. If there is no substantive discussion, return a brief factual sentence instead of an empty summary.
   For a long transcript, stay concise and include only the highest-priority points.
7. Return JSON only—no Markdown, explanation, or code fence."""

SUMMARY_JSON = '"summary": "..."'


def generate_summary(transcript: str) -> str:
    """Generate a concise, factual narrative meeting summary."""

    prompt = f"""
You are a meeting intelligence assistant.

{SUMMARY_RULES}

Return exactly this JSON shape:

{{
    {SUMMARY_JSON}
}}

Meeting transcript:
---
{transcript}
---
"""

    try:
        response = generate_response(prompt)
        return _parse_summary(response)
    except ValueError as exc:
        print(f"Summary extraction warning: {type(exc).__name__}: {exc}")
        return "The transcript did not contain enough substantive discussion to summarize."
    except Exception as exc:
        print(f"Summary extraction error: {type(exc).__name__}: {exc}")
        raise