# Dawri frontend

React, TypeScript and Vite app with four areas: the customer ticket pages, the staff dashboard, the display board and the admin panel.

## Setup (PowerShell)

```powershell
cd frontend
npm install
```

## Run in development

Start the backend first (see `backend/README.md`), then:

```powershell
npm run dev
```

Open http://localhost:5173. Requests to `/api` and `/ws` are proxied to the backend on port 8000.

## Quality checks

```powershell
npm run lint
npm run format:check
npm run typecheck
npm test
npm run build
```
