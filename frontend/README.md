# Meeting Intelligence Frontend

React and TypeScript frontend for the SC3099 Meeting Intelligence Assistant.

Pages and components depend on the `MeetingService` interface. Runtime configuration selects
either the self-contained `MockMeetingService` or the backend-backed `HttpMeetingService`;
the UI never calls the AI Processing Service or Knowledge Assistant directly.

## Environment

Copy `environment.example` to `.env.local` and choose a service mode:

```dotenv
VITE_API_MODE=mock
VITE_BACKEND_BASE_URL=http://localhost:8000
```

- `VITE_API_MODE=mock` (the default) keeps the Phase 1 fixtures, provisional fixture
  citations, and simulated processing. Mock/Phase 1 labels are visible only in this mode.
- `VITE_API_MODE=http` uses the confirmed `/api/auth`, `/api/meetings`, and meeting chat
  endpoints at `VITE_BACKEND_BASE_URL`.
- Restart the Vite development server after changing environment variables.

HTTP mode requires the backend stack to be running. Meeting processing is orchestrated by
the backend and depends on both the AI Processing Service and Knowledge Assistant Service.
The browser should open the Vite app at `http://localhost:5173` when the backend URL is
`http://localhost:8000`. Keep the frontend and backend on the same hostname (`localhost` in
development) so the backend's `SameSite=Lax` refresh cookie is sent correctly.

## Authentication

In HTTP mode, the access token is held in JavaScript memory only. The backend owns the
HTTP-only refresh cookie. On startup the app calls `POST /api/auth/refresh` with credentials
included. A protected request that returns 401 triggers one shared refresh attempt and one
retry; a failed refresh clears the session and returns the user to the login page. Tokens are
not written to local storage or session storage.

## Processing and polling

Transcript upload uses multipart form data with `title` and `file`. The backend returns 202,
after which the frontend polls the meeting detail endpoint and displays the `uploading`,
`indexing`, `analysing`, and `complete` stages. The meetings dashboard also polls while any
listed meeting is processing. Polling stops at `ready` or `failed`, and requests/timers are
cancelled when their page unmounts.

The upload page accepts `.vtt`, `.docx` and `.txt`, with a 10 MB frontend validation limit
and a 200-character meeting-title limit. The backend must allow the same types
(`BACKEND_ALLOWED_EXTENSIONS=.vtt,.docx,.txt`); otherwise it answers 415 and the page shows
its message.

Full-stack end-to-end testing is still required after the backend, AI Processing, and KAS
changes are merged and the complete stack is running.

## Commands

```bash
npm install
npm run dev
npm run typecheck
npm run build
npm audit --omit=dev
```
