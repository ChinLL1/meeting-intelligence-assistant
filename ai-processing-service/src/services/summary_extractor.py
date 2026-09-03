from .llm_service import generate_response


def generate_summary(transcript: str) -> str:
    """Generate a concise, factual narrative meeting summary."""

    prompt = f"""
You are a meeting intelligence assistant.

Write one concise, factual paragraph that helps someone understand the meeting
without reading the full transcript.

Include only the most important information:
- the meeting's main purpose or context, when stated;
- the key discussion points;
- explicitly agreed outcomes or decisions; and
- explicitly assigned work or deadlines, only when essential to the outcome.

Rules:
1. Use only facts explicitly present in the transcript.
2. Do not infer status or sentiment. For example, do not say a project is
   "on track", "successful", or "ready" unless the transcript says so.
3. Do not invent facts, people, dates, owners, deadlines, or outcomes.
4. Mention a proposal only if the transcript shows that it was accepted.
5. Do not return headings, Markdown, bullet points, or separate lists for
   decisions, action items, or topics; those are extracted by other endpoints.
6. For a short transcript, write 2 to 4 sentences and aim for 50 to 80 words.
   For a long transcript, stay concise and include only the highest-priority points.
7. Return only the summary paragraph.

Meeting transcript:
---
{transcript}
---
"""

    return generate_response(prompt)
