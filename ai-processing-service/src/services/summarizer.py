from .llm_service import generate_response

def generate_summary(transcript: str) -> str:
    prompt = f"""
You are a meeting intelligence assistant.

Analyze ONLY the information provided in the meeting transcript.

Your task is to generate a concise summary of the meeting.

The transcript may contain:
- Discussion points
- Topics
- Decisions
- Action items
- Deadlines
- Assigned participants
- Meeting outcomes

Use these details to understand the overall context of the meeting and produce an accurate summary.

Focus on:
- Main discussion points
- Important outcomes
- Overall meeting conclusion
- Key information that helps explain what happened during the meeting

Rules:
1. Do not invent or assume information.
2. Only include information supported by the transcript.
3. Preserve important decisions and outcomes when summarizing.
4. Preserve important action items or responsibilities when they are relevant to the meeting outcome.
5. Do not add information that is not explicitly stated or clearly supported.
6. Keep the summary concise and easy to understand.
7. Return ONLY valid JSON.

Return the result using this structure:

{{
    "overview": "...",
    "key_discussion_points": []
}}


Meeting transcript:
{transcript}
"""

    return generate_response(prompt)
