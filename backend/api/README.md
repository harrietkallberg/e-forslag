# NQG API

HTTP API that the frontend calls instead of Supabase directly. The API uses the Supabase service role key (server-side only).

## Setup

1. Copy `backend/.env.example` to `backend/.env` (or `.env.local`) and set:
   - `SUPABASE_URL` – your Supabase project URL
   - `SUPABASE_SERVICE_ROLE_KEY` – service role key (from Supabase dashboard)
   - `PORT` (optional, default 3000)
   - `CORS_ORIGIN` (optional, default `http://localhost:5173`)
   - `ADMIN_SECRET` – shared secret for `/fancy-cat-ops` and `GET /api/admin/municipalities` (operator reads). Distinct from `SYNC_TOKEN`. At least 32 characters.
   - `SYNC_TOKEN` – privileged proposal sync (GitHub Actions / ETL)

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
- `GET /api/municipalities` – list municipalities for map (from `municipalities` view)
- `GET /api/admin/municipalities` – ops kommuner list (Bearer `ADMIN_SECRET`; includes feed URLs and voting threshold)
- `POST /api/admin/municipalities/:safeName/connect` – staged connect: persist standard-provider feeds, run one-Kommun sync, flip Ansluten on success (Bearer `ADMIN_SECRET`). Body: `{ base_url, service_id, voting_threshold?, voting_threshold_manually_verified? }`.

## Frontend

Set `VITE_API_BASE_URL=http://localhost:3000` in the frontend `.env` or `.env.local` (see `frontend/.env.example`). Run the API and the frontend at the same time when developing.
