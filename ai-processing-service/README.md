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
- **Combined meeting processing** (all four in a single LLM call)

The AI Processing Service does **not** access the database directly. The
backend is responsible for storing meeting data and communicating with
this service.

## Project Structure

```text
ai-processing-service/
├── src/
│   ├── __init__.py
│   ├── main.py                        # FastAPI app
│   ├── routes/
│   │   ├── __init__.py
│   │   └── processing_routes.py       # API endpoints
│   ├── controllers/
│   │   ├── __init__.py
│   │   └── processing_controller.py   # points /process to meeting_processor
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── summary.py
│   │   ├── action_item.py
│   │   ├── decision.py
│   │   ├── topic.py
│   │   └── process.py
│   └── services/
│       ├── __init__.py
│       ├── llm_service.py             # the only place that calls Gemini
│       ├── summary_extractor.py
│       ├── actionItem_extractor.py
│       ├── decision_extractor.py
│       ├── topic_extractor.py
│       └── meeting_processor.py       # combined /process logic
├── tests/
│   ├── unit/
│   └── integration/
├── conftest.py
├── .env
├── .env.example
└── README.md
```

## 1. Set Up the Gemini API Key

The service uses Google's Gemini API.

Create a `.env` file in the `ai-processing-service/` folder (copy
`.env.example`):

```text
ai-processing-service/
├── .env
└── src/
```

Add the following:

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.1-flash-lite
```

Replace `your_gemini_api_key` with your actual Gemini API key.

## 2. Run the Project

From the `ai-processing-service/` folder, with the virtual environment
activated, run:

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

All endpoints are under the `/processing` prefix.

| Endpoint                        | Purpose                                              | LLM calls |
| ------------------------------- | ---------------------------------------------------- | --------- |
| `POST /processing/process`      | Summary, action items, decisions and topics together | 1         |
| `POST /processing/summarize`    | Summary only                                         | 1         |
| `POST /processing/action-items` | Action items only                                    | 1         |
| `POST /processing/decisions`    | Decisions only                                       | 1         |
| `POST /processing/topics`       | Topics only                                          | 1         |

The backend should use `/processing/process`. The single endpoints are
mainly for testing and tuning one feature at a time.

### Process a Complete Meeting

Endpoint:

```http
POST /processing/process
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
      "deadline": "Thursday",
      "citations": [{"turn_start": 1, "turn_end": 1}]
    }
  ],
  "decisions": [
    {
      "decision": "The team agreed to launch the first prototype on Friday.",
      "citations": [{"turn_start": 4, "turn_end": 5}]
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
   │  1 combined prompt → Gemini → 1 JSON answer
   │
   ├──► Summary       (checked by _parse_summary)
   ├──► Action Items  (checked by _parse_actions)
   ├──► Decisions     (checked by _parse_decisions)
   └──► Topics        (checked by _parse_topics)
   │
   ▼
Backend
   │
   ▼
Database
```

### Single LLM call

`/processing/process` builds **one prompt** containing all four tasks
and sends it to Gemini once. Gemini returns one JSON object with
`summary`, `action_items`, `decisions` and `topics`.

Each section of that answer is then validated by its own parser. If a
section is missing or invalid, **only that section** is retried with its
single-task extractor. The other sections keep their results.

### Shared prompt rules

Each extractor file keeps its prompt rules in a constant (for example
`TOPIC_RULES` in `topic_extractor.py`). Both the single endpoint
(`/processing/topics`) and the combined `/processing/process` prompt use
the same constant, so editing a rule once updates both.

### Switching back to four calls

The previous approach (one LLM call per feature, run in parallel) is
kept as `process_meeting_four_calls`. To switch, change the last line of
`src/services/meeting_processor.py`:

```python
process_meeting = process_meeting_single_call   # current: 1 call
process_meeting = process_meeting_four_calls    # backup: 4 calls
```

Both versions passed the same integration tests. The single-call version
was chosen because it uses 4x fewer Gemini requests per meeting.

The `meeting_id` is used as a correlation ID so the backend can match
the AI results to the correct meeting.

## Gemini Configuration

The Gemini model is configured through `.env`:

```env
GEMINI_MODEL=gemini-3.1-flash-lite
```

This means the model can be changed without modifying the Python source
code.

The API key is loaded from:

```env
GEMINI_API_KEY=...
```

`src/services/llm_service.py` creates the Gemini client and is the only
place that calls the Gemini API. Requests use:

- `temperature=0.2` for more consistent output between runs
- JSON response mode so Gemini returns plain JSON

## Testing

Run all commands from the `ai-processing-service/` folder with the
virtual environment activated.

### Unit tests

Unit tests use a fake LLM, so they do not need the server or an API key.

```bash
pytest tests/unit -v
```

### Integration tests

Integration tests send real requests to `/processing/process` and use
real Gemini requests.

Start the server in one terminal:

```bash
uvicorn src.main:app --port 8001 --reload
```

Then run the tests in another terminal:

```bash
pytest tests/integration -v
```

### Testing individual features

Each feature can also be tested on its own through Swagger UI at
`http://127.0.0.1:8001/docs` using `/processing/summarize`,
`/processing/action-items`, `/processing/decisions` or
`/processing/topics`.

## Error Handling

The API validates incoming transcripts before processing.

For example, an empty or whitespace-only transcript is rejected with
HTTP `422`.

If the Gemini API fails while processing a request, the service returns
an HTTP `502 Bad Gateway` response instead of returning an invalid AI
result.

AI-generated JSON is also validated before it is returned to the
backend. This helps prevent malformed LLM output from reaching the
frontend. In `/processing/process`, an invalid section is retried on its
own before giving up.

## API Rate Limits

Gemini API usage is subject to the limits of the Google Cloud / AI
Studio project being used.

A single request to `/processing/process` normally uses **one** Gemini
request:

```text
1 request → Summary + Action items + Decisions + Topics
--------------------------------
1 Gemini API request per /process call
(+1 extra request only for each section that comes back invalid)
```

Integration tests still use real requests, so repeated testing can
consume the project's request quota.

For development, avoid repeatedly sending the same transcript
unnecessarily.

## Troubleshooting

### `GEMINI_API_KEY environment variable is not set`

Check that:

1.  `.env` exists in the `ai-processing-service/` folder.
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

Make sure the virtual environment is activated, dependencies are
installed, and you are running commands from the `ai-processing-service/`
folder:

```bash
pip install -r requirements.txt
```

### Port 8001 is already in use

Run the application on another port:

```bash
uvicorn src.main:app --reload --port 8002
```

Then open:

```text
http://127.0.0.1:8002/docs
```

## Development Notes

- Keep database logic in the backend service.
- Keep Gemini/LLM logic inside `src/services/`.
- Only `llm_service.py` should call the Gemini API directly.
- Edit prompt rules in the `*_RULES` constants so the single endpoints
  and `/processing/process` stay in sync.
- Keep API request/response models inside `src/schemas/`.
- Keep FastAPI endpoint definitions inside `src/routes/`.
- Do not hard-code the Gemini API key in Python files.
- Do not commit `.env` to Git.
