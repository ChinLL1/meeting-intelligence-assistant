# AI Processing Service

AI Processing Service for the SC3099 Meeting Intelligence Assistant.\
This service receives a meeting transcript from the backend and uses the
Gemini API to analyse it.

## Features

The service currently supports:

- **Meeting summarization**
- **Action item extraction**
- **Decision extraction**
- **Topic identification**
- **Combined meeting processing**

The AI Processing Service does **not** access the database directly. The
backend is responsible for storing meeting data and communicating with
this service.

## Project Structure

```text
ai-processing-service/
├── routes/
│   ├── __init__.py
│   └── processing_routes.py
├── src/
│   ├── __init__.py
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── summary.py
│   │   ├── action_item.py
│   │   ├── decision.py
│   │   ├── topic.py
│   │   └── processing.py
│   └── services/
│       ├── __init__.py
│       ├── llm_service.py
│       ├── summarizer.py
│       ├── action_item.py
│       ├── decision.py
│       ├── topic.py
│       └── processing_service.py
├── .env
├── .env.example
├── main.py
└── README.md
```

## 1. Set Up the Gemini API Key

The service uses Google's Gemini API.

Create a `.env` file in the **root folder** of the project:

```text
ai-processing-service/
├── .env
├── main.py
├── routes/
└── src/
```

Add the following:

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.1-flash-lite
```

Replace `your_gemini_api_key` with your actual Gemini API key.

## 2. Run the Project

From the project root directory, run:

```bash
uvicorn src.main:app --port 8001 --reload
```

If everything is set up correctly, FastAPI should start on:

```text
http://127.0.0.1:8001
```

The `--reload` option automatically restarts the server when Python
files are changed during development.

## 3. Open the API Documentation

FastAPI automatically provides interactive API documentation.

Open:

```text
http://127.0.0.1:8001/docs
```

You can use Swagger UI to test the API endpoints without needing the
frontend or backend.

Alternative documentation:

```text
http://127.0.0.1:8001/redoc
```

## API Usage

### Process a Complete Meeting

The combined endpoint processes the transcript for:

- Summary
- Action items
- Decisions
- Topics

Endpoint:

```http
POST /process
```

Example request:

```json
{
  "meeting_id": 1,
  "transcript": "Alice: The backend API is complete and ready for testing. Ben: I will connect the dashboard to the API by Thursday. Alice: Let's launch the first prototype this Friday. Ben: Agreed."
}
```

Example response:

```json
{
  "meeting_id": 1,
  "summary": "The team discussed the backend API, dashboard integration, and the prototype launch.",
  "action_items": [
    {
      "person": "Ben",
      "task": "Connect the dashboard to the API",
      "deadline": "Thursday"
    }
  ],
  "decisions": [
    {
      "decision": "The team agreed to launch the first prototype on Friday."
    }
  ],
  "topics": ["Backend API", "Dashboard integration", "Prototype launch"]
}
```

## How the Service Works

The backend sends the original meeting transcript to the AI Processing
Service.

```text
Frontend
   │
   ▼
Backend
   │
   │  meeting_id + transcript
   ▼
AI Processing Service
   │
   ├──► Summary
   ├──► Action Items
   ├──► Decisions
   └──► Topics
   │
   ▼
Backend
   │
   ▼
Database
```

The AI Processing Service uses the **original transcript** for each
analysis feature rather than passing the generated summary from one
module to another.

The `meeting_id` is used as a correlation ID so the backend can match
the AI results to the correct meeting.

## Gemini Configuration

The Gemini model is configured through `.env`:

```env
GEMINI_MODEL=gemini-3.1-flash-lite
```

This means the model can be changed without modifying the Python source
code.

For example:

```env
GEMINI_MODEL=<another-supported-gemini-model>
```

The API key is loaded from:

```env
GEMINI_API_KEY=...
```

The application creates the Gemini client using this key and sends
prompts through the Gemini API.

## Testing Individual Features

The project contains separate services for each analysis feature:

```text
src/services/
├── summarizer.py
├── action_item.py
├── decision.py
└── topic.py
```

Each feature can be tested through its corresponding FastAPI endpoint if
exposed by the routes.

For development, Swagger UI at:

```text
http://127.0.0.1:8001/docs
```

is the easiest way to test the endpoints.

## Error Handling

The API validates incoming transcripts before processing.

For example, an empty or whitespace-only transcript is rejected.

If the Gemini API fails while processing a request, the service returns
an HTTP `502 Bad Gateway` response instead of returning an invalid AI
result.

AI-generated JSON is also validated before it is returned to the
backend. This helps prevent malformed LLM output from reaching the
frontend.

## API Rate Limits

Gemini API usage is subject to the limits of the Google Cloud / AI
Studio project being used.

A single request to the combined `/process` endpoint currently runs four
AI operations:

```text
1 request → Summary
1 request → Action items
1 request → Decisions
1 request → Topics
--------------------------------
4 Gemini API requests per /process call
```

Therefore, repeated testing can consume the project's request quota
relatively quickly.

For development, avoid repeatedly sending the same transcript
unnecessarily.

## Troubleshooting

### `GEMINI_API_KEY environment variable is not set`

Check that:

1.  `.env` exists in the project root.
2.  The variable is named exactly:

```env
GEMINI_API_KEY=...
```

3.  The API key is valid.

### `GEMINI_MODEL environment variable is not set`

Make sure `.env` contains:

```env
GEMINI_MODEL=gemini-3.1-flash-lite
```

### Gemini API returns a rate-limit error

This usually means the project has reached one of its Gemini API limits.

Check the active limits for the Gemini project and wait for the relevant
limit to reset before testing again.

### `ModuleNotFoundError`

Make sure the virtual environment is activated and dependencies are
installed:

```bash
pip install -r requirements.txt
```

### Port 8001 is already in use

Run the application on another port:

```bash
uvicorn main:app --reload --port 8002
```

Then open:

```text
http://127.0.0.1:8002/docs
```

## Development Notes

- Keep database logic in the backend service.
- Keep Gemini/LLM logic inside `src/services/`.
- Keep API request/response models inside `src/schemas/`.
- Keep FastAPI endpoint definitions inside `routes/`.
- Do not hard-code the Gemini API key in Python files.
- Do not commit `.env` to Git.
