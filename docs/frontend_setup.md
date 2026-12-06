# TrialBridge frontend setup

## Prerequisites

- Node.js 20.9 or newer (Node.js 24 is used in validation)
- npm
- Python 3.12 or newer for the existing FastAPI backend

## Backend

From the repository root:

```bash
python -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
.venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload
```

The database defaults to `sqlite:///./trialbridge.db`. Set `DATABASE_URL` only
when a different configured database is required.

## Frontend

In another terminal:

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open `http://localhost:3000`.

For Codespaces, use the forwarded port 3000 URL. Keep the default same-origin
proxy configuration and forward port 8000 only if direct backend access is
needed.

## Environment variables

```dotenv
NEXT_PUBLIC_API_BASE_URL=/backend-api
BACKEND_API_URL=http://localhost:8000
```

Only non-secret public configuration may be placed in
`NEXT_PUBLIC_API_BASE_URL`. Never place credentials in a `NEXT_PUBLIC_`
variable.

## Quality commands

```bash
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

## Production preview

```bash
cd frontend
npm run build
npm start
```
