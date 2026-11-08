# Backend API

Backend for the SC3099 Meeting Intelligence Assistant: the one service the browser
talks to. It handles sign-in, stores uploaded transcripts and everything generated
from them, and orchestrates the AI Processing Service and the Knowledge Assistant
Service (KAS).

Design, diagrams and the full API reference: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## What it does

- **User authentication and session management** – register, login, refresh, logout
- **File upload and transcript management** – upload, list, view, download, delete
- **Integration with the AI services** – index with KAS, analyse with AI Processing
- **Storage and retrieval of results** – summary, topics, action items, decisions, transcript
- **Chat** – questions about a meeting, answered with references into the transcript

## Project structure

```text
backend/
├── src/
│   ├── main.py          app, CORS, /health
│   ├── config.py        settings from environment variables
│   ├── db.py            database engine and sessions
│   ├── models.py        tables
│   ├── schemas.py       request and response bodies
│   ├── security.py      password hashing and tokens
│   ├── deps.py          signed-in user, owned meeting
│   ├── clients.py       HTTP clients for the other two services
│   ├── processing.py    background workflow: index -> analyse -> ready
│   ├── storage.py       uploaded files
│   └── routers/         auth.py, meetings.py, chat.py
├── migrations/          Alembic schema migrations
├── tests/
├── docs/ARCHITECTURE.md
├── .env.example
└── requirements.txt
```

## 1. Install

From the repo root, with the virtual environment activated:

```powershell
pip install -r backend/requirements.txt
```

## 2. Start the database

The backend has its own Postgres (`backend-db`, host port 5433), separate from the KAS one.

```powershell
docker compose up -d backend-db
cd backend
alembic upgrade head
```

## 3. Configure (optional)

The defaults work for local development. To change anything, copy `.env.example` to
`.env`. Set `BACKEND_JWT_SECRET` if you do not want to be logged out every time the
server restarts.

## 4. Run

```powershell
cd backend
uvicorn src.main:app --reload --port 8000
```

- API: `http://127.0.0.1:8000`
- Interactive docs: `http://127.0.0.1:8000/docs`
- Status of the database and the other services: `http://127.0.0.1:8000/health`

The backend starts without the other services. Uploads then finish as `failed` with a
reason naming the service that was down, and can be retried with
`POST /api/meetings/{id}/reprocess` once it is up.

## 5. Test

```powershell
cd backend
pytest
```

The tests need no Postgres, no other services and no API key: they use a temporary
SQLite database and fake versions of the two services.

## Changing the schema

Edit `src/models.py`, then:

```powershell
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

## Notes for the other services

- **Frontend** – responses are camelCase and match `frontend/src/domain`. Send the
  access token as `Authorization: Bearer <token>`; call `/api/auth/refresh` with
  `credentials: "include"` when a request returns 401. After uploading, poll
  `GET /api/meetings/{id}` until `status` is `ready` or `failed`.
- **AI Processing** – the backend calls `POST /processing/process` with the integer
  meeting id and a `Speaker: text` transcript with exactly one line per turn, because
  action items and decisions cite turns by line number.
- **KAS** – the backend calls `POST /index`, `DELETE /meetings/{id}` and `GET /health`
  and `POST /ask`. The shapes are in
  [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#10-service-contracts).
