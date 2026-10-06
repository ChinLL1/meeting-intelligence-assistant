import json

from .llm_service import generate_response


def _parse_topics(response: str) -> list[str]:
    """Guardrail between the LLM response and the topics API response.

    Local models can return Markdown, explanatory text, malformed JSON, or
    fields that do not match the topics API contract. This function cleans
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

    # Keep the parser resilient if the model adds a short sentence before/after JSON.
    json_start = cleaned_response.find("{")
    json_end = cleaned_response.rfind("}")

    if json_start == -1 or json_end == -1 or json_end < json_start:
        # Do not let a non-JSON LLM response reach the API consumer.
        raise ValueError("The language model did not return a JSON object.")

    # Convert the extracted JSON string into Python data.
    # Invalid JSON raises an error instead of producing an unreliable API response.
    data = json.loads(cleaned_response[json_start:json_end + 1])

    raw_topics = data.get("topics")

    if not isinstance(raw_topics, list):
        # The endpoint contract requires a list, even when it is empty.
        raise ValueError("The language model response must contain a topics list.")

    # Validate every topic before returning it to the frontend.
    if not all(isinstance(topic, str) and topic.strip() for topic in raw_topics):
        raise ValueError(
            "Every topic returned by the language model must be a non-empty string."
        )

    return [topic.strip() for topic in raw_topics]


TOPIC_RULES = """Analyze ONLY the meeting transcript below. Extract the key topics that were
meaningfully discussed. A topic is a recurring theme, problem, plan, feature,
or area of work—not every individual sentence.

Rules:
1. Return between 0 and 8 distinct topics, depending on what the transcript contains.
2. Give each topic a concise, descriptive name of 2 to 8 words.
3. Merge repeated discussion of the same theme into one topic.
4. Include a decision or action item only when its underlying subject was discussed.
5. Exclude greetings, attendance, simple acknowledgements, and meeting closing remarks.
6. Do not invent topics.
7. Return JSON only—no Markdown, explanation, or code fence."""

TOPIC_JSON = """"topics": [
        "..."
    ]"""


def extract_topics(transcript: str) -> list[str]:
    """Extract the main discussion themes from a meeting transcript."""

    prompt = f"""
You are a meeting intelligence assistant.

{TOPIC_RULES}

Return exactly this JSON shape:

{{
    {TOPIC_JSON}
}}

Meeting transcript:
---
{transcript}
---
"""
    try:
        response = generate_response(prompt)
        return _parse_topics(response)
    except ValueError as exc:
        print(f"Topic extraction warning: {type(exc).__name__}: {exc}")
        return []
    except Exception as exc:
        print(f"Topic extraction error: {type(exc).__name__}: {exc}")
        raise