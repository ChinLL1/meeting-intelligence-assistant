# SC3099 Group 5 – Meeting Intelligence Assistant

A web app that analyses meeting transcripts. Upload a transcript and it
generates a summary, action items, decisions and topics, and lets you ask
questions about the meeting with references back to the transcript.

## Architecture

The system is made of four services that talk to each other over HTTP. The
browser only ever talks to the backend.

```text
                 Browser
                    │
                    ▼
        ┌───────────────────────┐
        │  Frontend  :5173      │  React + TypeScript
        └───────────┬───────────┘
                    ▼
        ┌───────────────────────┐        ┌──────────────────────┐
        │  Backend API  :8000   │───────►│ backend-db  :5433    │  Postgres
        │  auth, uploads,       │        │ users, meetings,     │
        │  orchestration        │        │ generated outputs    │
        └─────┬───────────┬─────┘        └──────────────────────┘
              │           │
   transcript │           │ index / ask
              ▼           ▼
┌──────────────────┐  ┌──────────────────────────┐   ┌──────────────────┐
│ AI Processing    │  │ Knowledge Assistant      │──►│ kas-db  :5432    │
│ Service  :8001   │  │ Service (KAS)  :8002     │   │ Postgres +       │
│ summary, actions,│  │ search, Q&A, citations   │   │ pgvector         │
│ decisions, topics│  └────────────┬─────────────┘   └──────────────────┘
└────────┬─────────┘               │
         └──────────► Gemini API ◄─┘
```

| Service | Folder | Port | What it does |
|---|---|---|---|
| Frontend | `frontend/` | 5173 | User interface: upload, view results, chat |
| Backend API | `backend/` | 8000 | Sign-in, file storage, runs the processing workflow, stores results |
| AI Processing Service | `ai-processing-service/` | 8001 | Summary, action items, decisions and topics using Gemini |
| Knowledge Assistant Service | `knowledge-assistant-service/` | 8002 | Parses transcripts, semantic search, question answering with citations |
| backend-db | (Docker) | 5433 | Postgres for the backend |
| kas-db | (Docker) | 5432 | Postgres with pgvector for the KAS |

### What happens when a transcript is uploaded

```text
1. Frontend   ──upload──►  Backend           stage: uploading
2. Backend    ──file────►  KAS /index        stage: indexing
                           (splits into speaker turns, builds the search index)
3. Backend    ──text────►  AI /processing/process
                           (summary, action items, decisions, topics)
                                             stage: analysing
4. Backend stores the results                status: ready
5. Frontend polls the backend and shows the results
```

If any step fails, the meeting is marked `failed` with a reason naming the
service, and it can be processed again from the app.

## Project Structure

```text
SC3099_Group5/
├── frontend/                      React + TypeScript (Vite)
├── backend/                       Backend API (FastAPI)
├── ai-processing-service/         AI Processing Service (FastAPI)
├── knowledge-assistant-service/   Knowledge Assistant Service (FastAPI)
├── docker-compose.yml             Starts the whole system
├── requirements.txt               Python packages for running services locally
├── .env                           Your Gemini API key (not committed)
└── README.md
```

Each service has its own README with more detail:

- [backend/README.md](backend/README.md) – plus [backend/docs/ARCHITECTURE.md](backend/docs/ARCHITECTURE.md) for diagrams and the full API reference
- [ai-processing-service/README.md](ai-processing-service/README.md)
- [frontend/README.md](frontend/README.md)

---

## Quick Start (Docker – recommended)

This runs the whole system with one command. You do **not** need the Python
virtual environment for this.

### 1. Install Docker Desktop

Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and
make sure it is running before using any `docker` command.

### 2. Add your Gemini API key

Create a `.env` file in the **project root** (next to `docker-compose.yml`):

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.1-flash-lite
```

- No quotes, no spaces around `=`.
- On Windows, check the file is really called `.env` and not `.env.txt`.
- Never commit this file.

### 3. Start everything

From the project root:

```bash
docker compose up -d --build
```

The **first** start is slow: Docker builds every service and the KAS downloads
a 2.3 GB embedding model (up to about 15 minutes). Later starts are fast.

Check progress:

```bash
docker compose ps
```

Wait until the services show `healthy`.

### 4. Use the app

1. Open **http://localhost:5173**
2. Register an account and log in
3. Upload a transcript (`.txt`, `.vtt` or `.docx`)
4. Watch it go through *uploading → indexing → analysing → complete*
5. Open the meeting to see the summary, action items, decisions and topics,
   and ask questions in the chat

A `.txt` transcript can simply be lines in the form `Name: what they said`:

```text
Alice: Should we use PostgreSQL or MongoDB?
Ben: PostgreSQL, since the backend already uses it.
Alice: Okay, we will go with PostgreSQL.
Ben: I will write the API documentation by Wednesday.
```

### 5. Useful Docker commands

| Command | What it does |
|---|---|
| `docker compose ps` | Show which services are running and healthy |
| `docker compose logs -f ai` | Follow one service's logs (`frontend`, `backend`, `ai`, `kas`) |
| `docker compose up -d --build ai` | Rebuild and restart one service after changing its code |
| `docker compose down` | Stop everything (keeps your data and the downloaded model) |
| `docker compose down -v --rmi all` | Remove everything: containers, data, model and images |

Docker does not reload code automatically. After editing a service, rebuild it
with `docker compose up -d --build <service>`.

---

## Running Services Locally (without Docker)

Useful while developing one service, because `--reload` picks up code changes
straight away. Each service runs in its own terminal.

### Set up the virtual environment (once)

From the project root:

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r backend/requirements.txt
```

Activate the virtual environment in every new terminal.

### Backend (port 8000)

The backend needs its database, which still runs in Docker:

```powershell
docker compose up -d backend-db
cd backend
alembic upgrade head
uvicorn src.main:app --reload --port 8000
```

### AI Processing Service (port 8001)

Needs `GEMINI_API_KEY` and `GEMINI_MODEL`, in either the root `.env` or
`ai-processing-service/.env` (see `.env.example`). It checks
`ai-processing-service/.env` first, then the root `.env`.

```powershell
cd ai-processing-service
uvicorn src.main:app --reload --port 8001
```

### Knowledge Assistant Service (port 8002)

Needs its database (`docker compose up -d kas-db`) and reads `GEMINI_API_KEY`
from the root `.env`.

```powershell
cd knowledge-assistant-service
alembic upgrade head
uvicorn src.main:app --reload --port 8002
```

### Frontend (port 5173)

Needs [Node.js](https://nodejs.org/). Copy `frontend/environment.example` to
`frontend/.env.local` and set `VITE_API_MODE=http` to use the real backend
(or `mock` to run the UI on its own with sample data).

```powershell
cd frontend
npm install
npm run dev
```

> Don't run a service locally and in Docker at the same time – they use the
> same ports. Stop it in Docker first with `docker compose stop <service>`.

---

## API Documentation

Every backend service has interactive Swagger docs while it is running:

| Service | Swagger UI |
|---|---|
| Backend API | http://localhost:8000/docs |
| AI Processing Service | http://localhost:8001/docs |
| Knowledge Assistant Service | http://localhost:8002/docs |

Health checks: `http://localhost:8000/health` shows the status of the backend's
database and both AI services.

---

## Testing

Run each service's tests from its own folder with the virtual environment
activated.

| Service | Command | Needs |
|---|---|---|
| Backend | `cd backend` → `pytest` | Nothing (uses SQLite and fake services) |
| AI Processing – unit | `cd ai-processing-service` → `pytest tests/unit -v` | Nothing (uses a fake LLM) |
| AI Processing – integration | `cd ai-processing-service` → `pytest tests/integration -v` | AI service running on port 8001 and a Gemini key |
| Knowledge Assistant | `cd knowledge-assistant-service` → `pytest` | See the service's tests |
| Frontend | `cd frontend` → `npm run typecheck` | Node.js |

Integration tests use real Gemini requests, so they count towards the API's
rate limits.

---

## Configuration

All settings have working defaults for local development. The only value you
must provide is the Gemini API key.

| Where | Variable | Purpose |
|---|---|---|
| root `.env` | `GEMINI_API_KEY` | Gemini key for the AI service and KAS (required) |
| root `.env` | `GEMINI_MODEL` | Gemini model used by the AI Processing Service |
| root `.env` | `GEMINI_FALLBACK_MODEL` | Optional second model, tried once when the first is busy |
| root `.env` | `BACKEND_JWT_SECRET` | Optional; without it, everyone is logged out when the backend restarts |
| `ai-processing-service/.env` | `GEMINI_API_KEY`, `GEMINI_MODEL` | Optional; overrides the root `.env` when running the AI service locally |
| `backend/.env` | see `backend/.env.example` | Only used when running the backend locally |
| `frontend/.env.local` | `VITE_API_MODE`, `VITE_BACKEND_BASE_URL` | Only used when running the frontend locally |

---

## Troubleshooting

### `dependency failed to start: container ai-service exited (1)`

Usually the Gemini key is missing. Check the error with:

```bash
docker compose logs ai
```

If it says `No API key was provided`, make sure `.env` is in the project root
(not only inside `ai-processing-service/`) and contains `GEMINI_API_KEY`. Then
run `docker compose up -d` again.

### A meeting shows `failed`

The meeting page shows which service failed and why. Check that service's logs
with `docker compose logs <service>`, fix the problem, then process the meeting
again from the app.

### KAS stays `starting` for a long time

On the first start it is downloading the 2.3 GB model. Follow progress with
`docker compose logs -f kas`.

### Port already in use

Another program (or a service you started locally) is using one of the ports
5173, 8000, 8001, 8002, 5432 or 5433. Stop it, or stop the local `uvicorn`
with `Ctrl + C`.

### Gemini rate-limit errors

The Gemini project has reached a request limit. Wait for it to reset before
testing again.

---

## Development Notes

- The browser only talks to the backend; the backend calls the other services.
- Each service owns its own data: the backend and KAS have separate databases.
- Keep all Gemini calls inside the AI Processing Service and KAS.
- Never commit `.env` files or API keys.
