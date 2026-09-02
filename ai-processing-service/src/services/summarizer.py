from .llm_service import generate_response

def generate_summary(transcript: str) -> str:

    prompt = f"""
You are a meeting intelligence assistant.

Analyze ONLY the information provided in the transcript.

Summarize the following meeting transcript.

Focus on:
- Main discussion points
- Important outcomes
- Key decisions
- Overall meeting conclusion
- Main topics discussed

Keep the summary concise and easy to understand.

Rules:
1. Do not invent or assume information.
2. Distinguish between discussion and decisions.
3. Only include decisions that are explicitly stated or clearly agreed upon.
4. Do not create action items unless they are explicitly stated in the transcript.
5. Do not assign a person or deadline unless they are explicitly mentioned.
6. Only identify topics that are actually discussed in the transcript.
7. If there are no decisions, return an empty list.
8. If there are no action items, return an empty list.
9. If no clear topics can be identified, return an empty list.
10. Return ONLY valid JSON.

Return the result using this structure:

{{
    "overview": "...",
    "key_discussion_points": [],
    "topics": [],
    "decisions": [],
    "action_items": []
}}

Meeting transcript:
{transcript}
"""

    return generate_response(prompt)
