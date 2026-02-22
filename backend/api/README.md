# NQG API

HTTP API that the frontend calls instead of Supabase directly. The API uses the Supabase service role key (server-side only).

## Setup

1. Copy `.env.example` to `.env` and set:
   - `SUPABASE_URL` – your Supabase project URL
   - `SUPABASE_SERVICE_ROLE_KEY` – service role key (from Supabase dashboard)
   - `PORT` (optional, default 3000)
   - `CORS_ORIGIN` (optional, default `http://localhost:5173`)

2. Install and run:

   ```bash
   cd backend/api
   npm install
   npm run dev
   ```

   API will be at `http://localhost:3000`. Health: `GET /api/health`.

## Endpoints

- `GET /api/health` – health check
- `GET /api/proposals?municipality_safe_name=&limit=` – list active proposals
- `GET /api/user-proposals` – list user’s proposals (requires `X-User-Id` header)
- `POST /api/user-proposals` – create proposal (requires `X-User-Id`, body: `{ title, summary, municipality? }`)
- `DELETE /api/user-proposals/:id` – delete proposal (requires `X-User-Id`)
- `GET /api/municipalities` – list municipalities for map (from `municipalities_public` view)

## Frontend

Set `VITE_API_BASE_URL=http://localhost:3000` in the frontend `.env` or `.env.local` (see `frontend/.env.example`). Run the API and the frontend at the same time when developing.
