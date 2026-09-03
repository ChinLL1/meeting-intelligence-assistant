import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

client = OpenAI (
    base_url =os.getenv("LLM_BASE_URL"), 
    api_key = os.getenv("LLM_API_KEY")
)

def generate_response(prompt: str) -> str:
    model = os.getenv("LLM_MODEL")
    if model is None:
        raise ValueError("LLM_MODEL environment variable is not set")

    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ],
        temperature=0.2
    )

    content = response.choices[0].message.content
    if content is None:
        raise ValueError("LLM response did not contain content")

    return content