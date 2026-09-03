import json

from .llm_service import generate_response
from src.schemas import ActionItem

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

    response = generate_response(prompt)

    data = json.loads(response)

    # return ActionItemResponse(**data)
    return [ActionItem(**item)
            for item in data["action_items"]]
