# Meeting Intelligence Frontend

Phase 1 React and TypeScript frontend for the SC3099 Meeting Intelligence Assistant.

The application currently uses `MockMeetingService`. Pages and components depend on the
`MeetingService` interface so a future HTTP implementation can replace the mock without
changing the UI. No backend, AI Processing Service, or Knowledge Assistant endpoints are
called from the browser in this phase.

## Commands

```bash
npm install
npm run dev
npm run typecheck
npm run build
```
