# Backend API — Architecture

The backend is the central orchestration layer of the Meeting Intelligence Assistant.
The browser talks only to the backend; the backend authenticates the user, stores
uploads and results, and calls the AI Processing Service and the Knowledge Assistant
Service (KAS) on the user's behalf.

Contents

1. [System context](#1-system-context)
2. [Backend components](#2-backend-components)
3. [Data model](#3-data-model)
4. [Upload and processing workflow](#4-upload-and-processing-workflow)
5. [Meeting lifecycle](#5-meeting-lifecycle)
6. [Authentication and sessions](#6-authentication-and-sessions)
7. [Question answering with citations](#7-question-answering-with-citations)
8. [Deleting a meeting](#8-deleting-a-meeting)
9. [API reference](#9-api-reference)
10. [Service contracts](#10-service-contracts)
11. [Design decisions](#11-design-decisions)

## 1. System context

Four services communicate over HTTP. Each Python service owns its own data: the
backend never reads the KAS database and the AI Processing Service has no database.

```mermaid
flowchart LR
    user([User])

    subgraph browser [Browser]
        fe["Frontend<br/>React + Vite :5173"]
    end

    subgraph core [Backend API :8000]
        be["FastAPI<br/>auth, meetings, chat"]
    end

    subgraph ai [AI Processing Service :8001]
        aip["FastAPI<br/>summary, action items,<br/>decisions, topics"]
    end

    subgraph kas [Knowledge Assistant Service :8002]
        kasapp["FastAPI<br/>parse, chunk, embed,<br/>search, answer"]
    end

    bedb[("Postgres :5433<br/>users, sessions, meetings,<br/>analyses, chat")]
    files[("Object storage<br/>uploaded transcripts")]
    kasdb[("Postgres + pgvector :5432<br/>turns, chunks, embeddings")]
    gemini{{"Gemini API"}}

    user --> fe
    fe -- "REST + JSON<br/>Bearer token" --> be
    be -- "POST /processing/process" --> aip
    be -- "POST /index<br/>POST /ask<br/>DELETE /meetings/id" --> kasapp
    be --> bedb
    be --> files
    aip --> gemini
    kasapp --> kasdb
    kasapp -. "answer generation" .-> gemini
```

## 2. Backend components

One module per responsibility, in `backend/src/`. Routers hold HTTP concerns only;
`processing.py` holds the workflow; `clients.py` is the only place that knows the other
services' URLs and payloads.

```mermaid
flowchart TB
    subgraph routers [routers/]
        r_auth["auth.py<br/>register, login,<br/>refresh, logout, me"]
        r_meet["meetings.py<br/>upload, list, get,<br/>reprocess, delete, file"]
        r_chat["chat.py<br/>history, ask"]
    end

    main["main.py<br/>app, CORS, /health,<br/>startup recovery"]
    deps["deps.py<br/>current user,<br/>owned meeting"]
    schemas["schemas.py<br/>camelCase request<br/>and response models"]
    proc["processing.py<br/>background workflow"]
    sec["security.py<br/>scrypt, JWT,<br/>refresh tokens"]
    clients["clients.py<br/>AIProcessingClient<br/>KnowledgeAssistantClient"]
    storage["storage.py<br/>LocalStorage"]
    models["models.py<br/>SQLAlchemy tables"]
    db["db.py<br/>engine, sessions"]
    config["config.py<br/>settings from env"]

    main --> routers
    r_auth --> deps
    r_meet --> deps
    r_chat --> deps
    r_auth --> sec
    deps --> sec
    r_meet --> proc
    r_meet --> storage
    r_meet --> clients
    r_chat --> clients
    proc --> clients
    proc --> storage
    routers --> schemas
    schemas --> models
    proc --> models
    deps --> db
    db --> config
    clients --> config
    sec --> config
```

## 3. Data model

The backend's Postgres database. Everything under a meeting is removed with it, and
everything under a user is removed with the user (`ON DELETE CASCADE`).

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : "signs in with"
    USERS ||--o{ MEETINGS : owns
    MEETINGS ||--o{ TRANSCRIPT_TURNS : "is split into"
    MEETINGS ||--o| MEETING_ANALYSES : "is summarised by"
    MEETINGS ||--o{ ACTION_ITEMS : yields
    MEETINGS ||--o{ DECISIONS : yields
    MEETINGS ||--o{ CHAT_MESSAGES : "is discussed in"

    USERS {
        int id PK
        string email UK "lowercased"
        string name
        string password_hash "scrypt, salted"
        timestamptz created_at
    }
    SESSIONS {
        int id PK
        int user_id FK
        string refresh_token_hash UK "SHA-256 of the cookie"
        timestamptz created_at
        timestamptz expires_at
        timestamptz revoked_at "set on logout"
    }
    MEETINGS {
        int id PK "shared with AI service and KAS"
        int user_id FK
        string title
        string filename "display name of the upload"
        string storage_key "object storage key"
        string status "processing, ready, failed"
        string stage "uploading, indexing, analysing, complete"
        text failure_reason
        int duration_minutes
        int participant_count
        timestamptz created_at
    }
    TRANSCRIPT_TURNS {
        int meeting_id PK, FK
        int turn_index PK "citations refer to this"
        text speaker
        text content
        float start_seconds
        float end_seconds
    }
    MEETING_ANALYSES {
        int meeting_id PK, FK
        text summary
        json topics
        timestamptz created_at
    }
    ACTION_ITEMS {
        int id PK
        int meeting_id FK
        int position
        text person
        text task
        text deadline
    }
    DECISIONS {
        int id PK
        int meeting_id FK
        int position
        text decision
    }
    CHAT_MESSAGES {
        int id PK
        int meeting_id FK
        string role "user or assistant"
        text content
        json citations "turn ranges"
        timestamptz created_at
    }
```

## 4. Upload and processing workflow

Indexing embeds the whole transcript and analysis makes one long LLM call, so the upload
returns `202 Accepted` at once and the work continues in the background. The frontend
polls the meeting and maps `stage` onto its progress timeline
(`uploading → indexing → analysing → complete`).

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant FE as Frontend
    participant BE as Backend API
    participant ST as Object storage
    participant DB as Backend DB
    participant KAS as Knowledge Assistant
    participant AI as AI Processing

    U->>FE: choose file, enter title
    FE->>BE: POST /api/meetings (title, file)
    BE->>BE: check token, extension, size
    BE->>ST: save file under generated key
    BE->>DB: insert meeting (processing, uploading)
    BE-->>FE: 202 meeting

    par background workflow
        BE->>DB: stage = indexing
        BE->>ST: read file
        BE->>KAS: POST /index (meeting_id, file)
        KAS-->>BE: numbered turns
        BE->>DB: store turns, duration, participants
        BE->>DB: stage = analysing
        BE->>AI: POST /processing/process (meeting_id, transcript)
        AI-->>BE: summary, action items, decisions, topics
        BE->>DB: store analysis, status = ready, stage = complete
    and polling
        loop until status is ready or failed
            FE->>BE: GET /api/meetings/{id}
            BE-->>FE: meeting with status and stage
        end
    end

    FE-->>U: summary, action items, decisions, transcript
```

Failure at any step is recorded on the meeting instead of being lost in a log:

| What went wrong | `status` | `stage` | `failureReason` |
| --- | --- | --- | --- |
| KAS cannot parse the file (its 422) | `failed` | `indexing` | `The transcript could not be read: <parser message>` |
| KAS down, timed out, or bad response | `failed` | `indexing` | `Knowledge Assistant Service failed: <why>` |
| AI service down, timed out, LLM error (its 502) | `failed` | `analysing` | `AI Processing Service failed: <why>` |
| Server restarted mid-workflow | `failed` | where it stopped | `Processing was interrupted by a server restart; please retry` |

## 5. Meeting lifecycle

```mermaid
stateDiagram-v2
    [*] --> processing: POST /api/meetings

    state processing {
        [*] --> uploading
        uploading --> indexing: file stored
        indexing --> analysing: turns stored
        analysing --> [*]: analysis stored
    }

    processing --> ready: workflow finished
    processing --> failed: a step failed or the server restarted
    failed --> processing: POST /reprocess
    ready --> processing: POST /reprocess
    ready --> [*]: DELETE
    failed --> [*]: DELETE
```

Chat is only available in `ready`. Delete and reprocess are refused with `409` while
`processing`, because the background workflow is still writing.

## 6. Authentication and sessions

Two tokens with different jobs:

| | Access token | Refresh token |
| --- | --- | --- |
| Form | Signed JWT (HS256) with user id and session id | 48 random bytes, opaque |
| Lifetime | 15 minutes | 7 days, rotated on every use |
| Held by the browser in | JavaScript memory | `httpOnly` cookie scoped to `/api/auth` |
| Sent as | `Authorization: Bearer …` on every API call | Cookie, only to `/api/auth/*` |
| Stored by the backend | Not stored | SHA-256 hash in `sessions` |

```mermaid
sequenceDiagram
    autonumber
    participant FE as Frontend
    participant BE as Backend API
    participant DB as Backend DB

    Note over FE,DB: Sign in
    FE->>BE: POST /api/auth/login (email, password)
    BE->>DB: load user by email
    BE->>BE: verify scrypt hash
    BE->>DB: insert session (hash of refresh token)
    BE-->>FE: 200 accessToken, user + Set-Cookie refresh_token

    Note over FE,DB: Authenticated request
    FE->>BE: GET /api/meetings + Bearer accessToken
    BE->>BE: verify JWT signature and expiry
    BE->>DB: session not revoked? load user
    BE-->>FE: 200 only this user's meetings

    Note over FE,DB: Access token expired
    FE->>BE: GET /api/meetings + expired token
    BE-->>FE: 401
    FE->>BE: POST /api/auth/refresh (cookie)
    BE->>DB: find session by token hash, check expiry
    BE->>DB: replace hash with a new token's
    BE-->>FE: 200 new accessToken + new cookie
    FE->>BE: retry GET /api/meetings

    Note over FE,DB: Sign out
    FE->>BE: POST /api/auth/logout (cookie)
    BE->>DB: set revoked_at
    BE-->>FE: 204 + cookie cleared
```

## 7. Question answering with citations

KAS retrieves and answers; the backend owns the conversation and turns each citation
(an inclusive range of turn indices) into a quoted excerpt from its own copy of the
transcript. Citations that do not point at real turns are dropped, so the UI can never
show a reference that leads nowhere.

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant FE as Frontend
    participant BE as Backend API
    participant DB as Backend DB
    participant KAS as Knowledge Assistant

    U->>FE: "Which supplier did they choose?"
    FE->>BE: POST /api/meetings/{id}/chat (message)
    BE->>DB: load meeting, check owner and status = ready
    BE->>DB: last 10 chat messages
    BE->>KAS: POST /ask (meeting_id, question, history)
    KAS->>KAS: retrieve chunks, generate grounded answer
    KAS-->>BE: answer + citations (turn_start, turn_end)
    BE->>BE: keep citations inside the transcript
    BE->>DB: store user message and assistant message
    BE->>DB: read cited turns
    BE-->>FE: assistant message + sources (label, excerpt)
    FE-->>U: answer with clickable references
```

If KAS fails, the backend answers `502` and stores nothing, so the history never holds
a question without an answer.

## 8. Deleting a meeting

```mermaid
flowchart TD
    start([DELETE /api/meetings/id]) --> owner{signed in<br/>and owner?}
    owner -- no --> e404[404 Meeting not found]
    owner -- yes --> busy{status is<br/>processing?}
    busy -- yes --> e409[409 still being processed]
    busy -- no --> kas["KAS: DELETE /meetings/id"]
    kas --> ok{succeeded,<br/>or 404 from KAS?}
    ok -- no --> e502[502, nothing deleted,<br/>user can retry]
    ok -- yes --> rows[delete meeting row,<br/>cascades to turns, analysis,<br/>action items, decisions, chat]
    rows --> file[delete stored file]
    file --> done([204 No Content])
```

The index is removed first: if that fails nothing has been deleted, rather than
transcript text being left behind in KAS where the user can no longer see or remove it.

## 9. API reference

Interactive docs: `http://127.0.0.1:8000/docs`. All bodies are JSON in camelCase,
except the multipart upload. Errors are `{"detail": "<message>"}`.

| Method | Path | Auth | Purpose | Success | Errors |
| --- | --- | --- | --- | --- | --- |
| GET | `/` | – | Liveness | 200 | |
| GET | `/health` | – | Database and downstream status | 200 | 503 database down |
| POST | `/api/auth/register` | – | Create account, sign in | 201 | 409 email taken, 422 |
| POST | `/api/auth/login` | – | Sign in | 200 | 401 |
| POST | `/api/auth/refresh` | cookie | New access token | 200 | 401 |
| POST | `/api/auth/logout` | cookie | End session | 204 | |
| GET | `/api/auth/me` | Bearer | Current user | 200 | 401 |
| GET | `/api/meetings` | Bearer | My meetings, newest first | 200 | 401 |
| POST | `/api/meetings` | Bearer | Upload (`title`, `file`) and start processing | 202 | 413 too big, 415 wrong type, 422 blank title, empty file, not UTF-8 text or not a real .docx |
| GET | `/api/meetings/{id}` | Bearer | Meeting with insights and transcript | 200 | 404 |
| POST | `/api/meetings/{id}/reprocess` | Bearer | Run the workflow again | 202 | 404, 409 |
| DELETE | `/api/meetings/{id}` | Bearer | Delete everywhere | 204 | 404, 409, 502 |
| GET | `/api/meetings/{id}/file` | Bearer | Download original upload, with its own content type | 200 | 404 |
| GET | `/api/meetings/{id}/chat` | Bearer | Conversation history | 200 | 404 |
| POST | `/api/meetings/{id}/chat` | Bearer | Ask a question (`message`) | 200 | 404, 409 not ready, 502 |

Response shapes follow the frontend's domain types, so `HttpMeetingService` can return
them as they are:

| Frontend `MeetingService` method | Backend call | Returns |
| --- | --- | --- |
| `listMeetings()` | `GET /api/meetings` | `MeetingListItem[]` |
| `getMeeting(id)` | `GET /api/meetings/{id}` | `Meeting` (`null` on 404) |
| `createMeeting(input, onProgress)` | `POST /api/meetings`, then poll `GET /api/meetings/{id}` and report `stage` | `Meeting` |
| `getChatHistory(id)` | `GET /api/meetings/{id}/chat` | `ChatMessage[]` |
| `sendChatMessage(id, message)` | `POST /api/meetings/{id}/chat` | `ChatMessage` (assistant) |

Two additions to the frontend's types: every meeting carries `stage`, and
`failureReason` / `insightCounts` / `sources` are `null` rather than absent.

## 10. Service contracts

What the backend expects from the other services, and where each contract comes from.

| Call | Request | Response used | Status |
| --- | --- | --- | --- |
| AI `POST /processing/process` | `{meeting_id: int, transcript: str}` | `{summary, action_items[{person, task, deadline, citations[]}], decisions[{decision, citations[]}], topics[]}` | Implemented on `ai-processing-service` |
| KAS `POST /index` | multipart `meeting_id` (string), `file` | `{turns[{index, speaker, content, start, end}]}` | Implemented on `main` |
| KAS `DELETE /meetings/{id}` | – | 204, or 404 if never indexed | Implemented on `main` |
| KAS `GET /health` | – | 200 | Implemented on `main` |
| KAS `POST /ask` | `{meeting_id: str, question: str, history[{role, content}]}` | `{answer: str, citations[{turn_start: int, turn_end: int}]}` | Built. |

The meeting id is an integer in the backend because the AI service declares
`meeting_id: int`; KAS receives the same number as a string, which fits its
`^[A-Za-z0-9_-]{1,64}$` pattern. The transcript sent to the AI service is rebuilt from
the KAS turns as `Speaker: text` lines, so both services analyse the same parsed text.

## 11. Design decisions

| Decision | Why |
| --- | --- |
| Asynchronous processing with polling | Embedding plus a long LLM call takes far longer than a request should stay open. `202` + `stage` gives the user progress without WebSockets or a queue to operate. |
| In-process background tasks, not a job queue | One less service to run for a prototype. The cost is that work does not survive a restart; that is handled by failing interrupted meetings on startup and offering reprocess. |
| Backend keeps its own copy of the turns | It can show the transcript and resolve citations without a call to KAS per page view, and it stays the single source the frontend reads from. |
| Short JWT access token + rotating refresh cookie | The access token is never stored where a script-injection attack survives a reload; the refresh token is unreadable from JavaScript; logout and theft are handled by revoking the session row. |
| Session checked on every request | Logout takes effect immediately instead of when the JWT expires, for the price of one primary-key lookup. |
| scrypt from the standard library | A memory-hard password hash with no extra dependency. Parameters are stored in the hash so they can be raised later. |
| 404, not 403, for another user's meeting | Does not confirm that a meeting id exists. |
| Generated storage keys | The uploaded filename is display-only and never part of a path, which rules out path traversal. |
| Storage behind a three-method class | Local disk today; an S3/MinIO class with `save`, `read`, `delete` replaces it without touching the routes. |
| Separate database from KAS | Each service owns its schema and migrations, so they can change and deploy independently. |
| camelCase responses | Matches the frontend's TypeScript types exactly; the Python services keep snake_case between themselves. |
