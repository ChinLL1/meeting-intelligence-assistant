from .llm_service import generate_response

def generate_summary(transcript: str) -> str:

    prompt = f"""
You are a meeting intelligence assistant.

Summarize the following meeting transcript.

Focus on:
- Main discussion points
- Important outcomes
- Key decisions
- Overall meeting conclusion

Keep the summary concise and easy to understand.

Meeting transcript:
{transcript}
"""

    return generate_response(prompt)
