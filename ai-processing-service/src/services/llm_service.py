import os
import time
from pathlib import Path

from dotenv import load_dotenv
# from openai import OpenAI
from google.genai import errors, types
from google import genai


load_dotenv(Path(__file__).resolve().parents[2] / ".env")   # ai-processing-service/.env
load_dotenv(Path(__file__).resolve().parents[3] / ".env")   # root SC3099_Group5/.envdocker compose up -d --build ai

# client = OpenAI (
#     base_url =os.getenv("LLM_BASE_URL"),
#     api_key = os.getenv("LLM_API_KEY")
# )
client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)

# Gemini answers with one of these codes when it is busy or briefly unavailable.
# They are worth one more try; any other error (bad key, bad request) is not.
RETRY_CODES = {429, 500, 502, 503, 504}
RETRY_WAIT_SECONDS = 2

def generate_response(prompt: str) -> str:
    model = os.getenv("GEMINI_MODEL")
    # model = os.getenv("LLM_MODEL")
    if model is None:
        raise ValueError("GEMINI_MODEL environment variable is not set")

    # The second try goes to GEMINI_FALLBACK_MODEL if it is set, otherwise to the same model again.
    models = [model, os.getenv("GEMINI_FALLBACK_MODEL") or model]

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
    for attempt, name in enumerate(models, start=1):
        try:
            response = client.models.generate_content(
                model=name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.2,
                    response_mime_type="application/json",   # forces pure JSON output
                ),
            )
            break
        except errors.APIError as exc:
            # Last try, or an error that a retry cannot fix: let the caller see it.
            if exc.code not in RETRY_CODES or attempt == len(models):
                raise
            print(f"LLM warning: {name} answered {exc.code}; trying once more.")
            time.sleep(RETRY_WAIT_SECONDS)

    # content = response.choices[0].message.content
    content = response.text

    if content is None:
        raise ValueError("LLM response did not contain content")

    return content
