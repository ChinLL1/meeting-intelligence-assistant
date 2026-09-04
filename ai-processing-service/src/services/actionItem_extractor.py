import json

from .llm_service import generate_response
from src.schemas import ActionItem

def _parse_actions(response: str) -> list[ActionItem]:
    """Guardrail between the LLM response and the action-items API response.

    Local models can return Markdown, explanatory text, malformed JSON, or
    fields that do not match the action-items API contract. This function
    cleans and validates that output before it reaches the frontend.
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

    raw_action_items = data.get("action_items")

    if not isinstance(raw_action_items, list):
        # The endpoint contract requires an action_items list,
        # even when there are no action items.
        raise ValueError(
            "The language model response must contain an action_items list."
        )

    # Pydantic validates every action item against the ActionItem schema.
    #
    # Required:
    #   - task: string
    #
    # Optional:
    #   - person: string | None
    #   - deadline: string | None
    return [
        ActionItem.model_validate(item)
        for item in raw_action_items
    ]

def extract_actionItem(transcript: str) -> list[ActionItem]:
    prompt = f"""
    You are a meeting intelligence assistant.

    Extract ONLY the action items explicitly stated or clearly agreed upon
    in the meeting transcript.

    Rules:
    1. Do not invent action items.
    2. Only include tasks that someone agreed to perform.
    3. Only identify a person if the transcript explicitly identifies them.
    4. Only identify a deadline if the transcript explicitly provides one.
    5. Do not confuse general discussion with an action item.
    6. Return an empty list if there are no action items.
    7. Return ONLY valid JSON.

    Return:

    {{
        "action_items": [
            {{
                "person": "...",
                "task": "...",
                "deadline": "..."
            }}
        ]
    }}

    Meeting transcript:
    {transcript}
    """

    try:
        response = generate_response(prompt)
        return _parse_actions(response)
    except ValueError as exc:
        print(f"Action extraction warning: {type(exc).__name__}: {exc}")
        return []
    except Exception as exc:
        print(f"Action extraction error: {type(exc).__name__}: {exc}")
        raise
    # data = json.loads(response)

    # return [ActionItem(**item)
    #         for item in data["action_items"]]
