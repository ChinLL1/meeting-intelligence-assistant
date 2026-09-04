import json

from .llm_service import generate_response
from src.schemas import DecisionItem


def _parse_decisions(response: str) -> list[DecisionItem]:
    """Guardrail between the LLM response and the API response.

    Local models can return Markdown, explanatory text, malformed JSON, or
    fields that do not match the decisions API contract. This function cleans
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

    # Convert the extracted JSON string into Python data. Invalid JSON raises
    # an error here instead of producing an unreliable API response.
    data = json.loads(cleaned_response[json_start : json_end + 1])
    raw_decisions = data.get("decisions")

    if not isinstance(raw_decisions, list):
        # The endpoint contract requires a list, even when it is empty.
        raise ValueError("The language model response must contain a decisions list.")

    # Pydantic verifies every decision has the required fields and types,
    # including non-empty evidence, before it is returned to the frontend.
    return [DecisionItem.model_validate(item) for item in raw_decisions]


def extract_decision(transcript: str) -> list[DecisionItem]:
    prompt = f"""
You are a meeting intelligence assistant.

Analyze ONLY the information provided in the meeting transcript.

Extract decisions expressed in formal, informal, and conversational transcripts.

A decision is present only when the transcript shows a concluded choice,
approval, or agreement. Recognize these patterns:
- A labelled decision, resolution, or conclusion (for example, "Decision:").
- Clear decision language: "we decided", "the team agreed", "approved",
  "selected", "chose", "confirmed", "finalized", or "resolved".
- A proposal followed by acceptance or consensus (for example, "Let's use A";
  later, "Agreed, we will use A").
- A meeting lead closing a choice with unambiguous final language (for example,
  "Okay, we will proceed with option A").

Do NOT extract:
- Questions, proposals, or possibilities without a later acceptance.
- Individual intentions or assignments (for example, "Ben will send the report").
- Progress updates, facts, or discussion topics.
- Aspirational wording such as "we should" or "let's aim" unless the transcript
  also clearly confirms that it was accepted as the plan.

Rules:
1. Use only facts from the transcript; never invent a decision, owner, or date.
2. Write each decision as one concise, standalone statement.
3. For every decision, include one or two evidence lines copied verbatim from
   the transcript. Evidence must directly show the decision or the agreement;
   do not paraphrase it and do not add text that is absent from the transcript.
4. Merge duplicate mentions of the same decision into one item.
5. Return an empty list when no decision is clearly supported.
6. Return JSON only—no Markdown, explanation, or code fence.

Return exactly this JSON shape:

{{
    "decisions": [
        {{
            "decision": "...",
            
        }}
    ]
}}

Meeting transcript:
---
{transcript}
---
"""

    # data = json.loads(response)

    # return [
    #     DecisionItem.model_validate(item)
    #     for item in data["decisions"]
    # ]

    try:
        response = generate_response(prompt)
        return _parse_decisions(response)
    except ValueError as exc:
        print(f"Decision extraction warning: {type(exc).__name__}: {exc}")
        return []
    except Exception as exc:
        print(f"Decision extraction error: {type(exc).__name__}: {exc}")
        raise


# "evidence": [
#                 "Speaker: exact supporting line from the transcript"
#             ]
