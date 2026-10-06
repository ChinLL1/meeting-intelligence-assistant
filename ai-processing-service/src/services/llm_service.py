import os
from pathlib import Path

from dotenv import load_dotenv
# from openai import OpenAI
from google.genai import types
from google import genai


load_dotenv(Path(__file__).resolve().parents[2] / ".env")

# client = OpenAI (
#     base_url =os.getenv("LLM_BASE_URL"), 
#     api_key = os.getenv("LLM_API_KEY")
# )
client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

def generate_response(prompt: str) -> str:
    model = os.getenv("GEMINI_MODEL")
    # model = os.getenv("LLM_MODEL")
    if model is None:
        raise ValueError("GEMINI_MODEL environment variable is not set")

    # response = client.chat.completions.create(
    #     model=model,
    #     messages=[
    #         {
    #             "role": "user",
    #             "content": prompt
    #         }
    #     ],
    #     temperature=0.2
    # )
    response = client.models.generate_content(
    model=model,
    contents=prompt,
    config=types.GenerateContentConfig(
        temperature=0.2,
        response_mime_type="application/json",   # forces pure JSON output
    ),
)

    # content = response.choices[0].message.content
    content = response.text

    if content is None:
        raise ValueError("LLM response did not contain content")

    return content