import json

from .llm_service import generate_response


def _parse_topics(response: str) -> list[str]:
    """Guardrail between the LLM response and the topics API response."""

    cleaned_response = response.strip()

    # Remove Markdown code fences if a local model adds them around its JSON.
    if cleaned_response.startswith("```"):
        cleaned_response = cleaned_response.split("\n", maxsplit=1)[-1]
        if cleaned_response.endswith("```"):
            cleaned_response = cleaned_response[:-3]
        cleaned_response = cleaned_response.strip()

    # Extract the JSON object if the model adds explanatory text around it.
    json_start = cleaned_response.find("{")
    json_end = cleaned_response.rfind("}")
    if json_start == -1 or json_end == -1 or json_end < json_start:
        raise ValueError("The language model did not return a JSON object.")

    data = json.loads(cleaned_response[json_start : json_end + 1])
    raw_topics = data.get("topics")

    if not isinstance(raw_topics, list):
        raise ValueError("The language model response must contain a topics list.")

    if not all(isinstance(topic, str) and topic.strip() for topic in raw_topics):
        raise ValueError("Every topic returned by the language model must be a non-empty string.")

    return [topic.strip() for topic in raw_topics]


def extract_topics(transcript: str) -> list[str]:
    """Extract the main discussion themes from a meeting transcript."""

    prompt = f"""
You are a meeting intelligence assistant.

Analyze ONLY the meeting transcript below. Extract the key topics that were
meaningfully discussed. A topic is a recurring theme, problem, plan, feature,
or area of work—not every individual sentence.

Rules:
1. Return between 0 and 8 distinct topics, depending on what the transcript contains.
2. Give each topic a concise, descriptive name of 2 to 8 words.
3. Merge repeated discussion of the same theme into one topic.
4. Include a decision or action item only when its underlying subject was discussed.
5. Exclude greetings, attendance, simple acknowledgements, and meeting closing remarks.
6. Do not invent topics.
7. Return JSON only—no Markdown, explanation, or code fence.

Return exactly this JSON shape:

{{
    "topics": [
        "..."
    ]
}}

Meeting transcript:
---
{transcript}
---
"""

    response = generate_response(prompt)
    return _parse_topics(response)
