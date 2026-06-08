# Psycho AI Backend

FastAPI backend for generating short AI progress summaries for completed therapy sessions.

## Setup

```bash
cd backend
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Fill `.env` with Supabase keys and `OPENAI_API_KEY`.

Use the Supabase `service_role` key only on the backend. Never expose it in the frontend.

## Database

Run the SQL migration:

```bash
supabase/migrations/20260608_ai_usage_limits.sql
```

You can paste it into Supabase SQL Editor if you are not using the Supabase CLI.

## Run locally

```bash
cd backend
venv/bin/uvicorn app.main:app --reload --port 8000
```

## Request

Send the same Supabase user access token that your frontend already has:

```http
POST /ai/session-summary
Authorization: Bearer <supabase-user-jwt>
Content-Type: application/json

{
  "session_id": "session-uuid",
  "force_regenerate": false
}
```

The backend:

1. Verifies the Supabase JWT.
2. Checks that the session belongs to the authenticated therapist.
3. Allows only completed sessions.
4. Enforces monthly summary and token limits.
5. Calls the LLM.
6. Saves the result into `sessions.ai_summary`.
7. Logs usage in `ai_summary_events`.
