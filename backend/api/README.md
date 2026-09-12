# NQG API

HTTP API over Neon Postgres. There is no PostgREST and no anon key any more: this API is the only door to the data (ADR 0007), and visitor reads go through the `proposals_public` view, which computes Status and returns only rows a visitor may see (ADR 0009, ADR 0011).

## Setup

1. Set the connection string in `.env.local` at the repo root (what `neon env pull` writes) or in `backend/.env.local`; the API reads `backend/.env.local`, `backend/.env`, then the repo-root files, and the first definition wins:
   - `DATABASE_URL` – **pooled** Neon connection string (hostname with `-pooler`). Every call site in this API uses it; nothing here needs the direct endpoint. See the note at the top of `api/lib/db.js`.
   - `PORT` (optional, default 3000)
   - `CORS_ORIGIN` (optional, default `http://localhost:5173`)
   - `ADMIN_SECRET` – shared secret for `/fancy-cat-ops` and `GET /api/admin/municipalities` (operator reads). Distinct from `SYNC_TOKEN`. At least 32 characters.
   - `SYNC_TOKEN` – privileged proposal sync (GitHub Actions / ETL)

2. Install and run:

   ```bash
   cd backend
   npm install
   npm run dev
   ```

   API will be at `http://localhost:3000`. Health: `GET /api/health`.

## Endpoints

- `GET /api/health` – health check
- `GET /api/proposals?municipality_safe_name=&limit=&include_avslutade=` – list Förslag from `proposals_public`. Aktiva only unless `include_avslutade` is set. Each Förslag carries its Status as `standardized_decision` and, since ADR 0015, `utfall`: what the Kommun decided (Genomförs, Genomförs delvis, Tas med i framtida planering or Genomförs ej), or `null` when there is none. An Utfall only ever appears beside Status Beslut fattat. `utfall` is additive; no other field changed.
- `GET /api/municipalities` – list municipalities for the map
- `GET|POST /api/efterfragan?municipality_safe_name=` – Efterfrågan count / record (POST needs an `X-Client-Token` header)
- `POST /api/admin/sync` – privileged proposal sync (Bearer `SYNC_TOKEN`). Upserts source- and ingest-owned columns only, and reconciles absences into `proposal_enrichment.delisted_at` (ADR 0002/0008).
- `GET|PUT /api/admin/decision-mappings/:municipalitySafeName` – per-Kommun mapping workspace (Bearer `ADMIN_SECRET`). GET returns `{ mappings: [{ raw_decision, standardized_decision, utfall }], unmapped }`. PUT body: `{ raw_decision, standardized_decision, utfall? }`, where `standardized_decision` is one of the Avslutade Statusar and `utfall` one of the four Utfall, allowed only with Status Beslut fattat (400 otherwise; ADR 0015). Omitting `utfall` keeps the row's existing Utfall while its Status stays Beslut fattat; `null` clears it; any other Status clears it.
- `GET /api/admin/amne-annotations/next` – next blind Ämnesannotering card: `{ card: { proposal_id, title, text } | null, labels, progress }` (Bearer `ADMIN_SECRET`)
- `POST /api/admin/amne-annotations` – record one answer (`labelled` with a label from `amnen`, or `skipped`) and return the next card (Bearer `ADMIN_SECRET`)
- `POST /api/admin/amne-annotations/undo` – remove the most recent answer and serve that Förslag again; 409 when there is none (Bearer `ADMIN_SECRET`)
- `GET /api/admin/forslagstyp-annotations/next` – next blind Förslagstyp card, in its own fixed order: `{ card: { proposal_id, title, text } | null, labels, progress }`, `labels` always `E-förslag`, `Synpunkt`, `Felanmälan`, `Fråga` in that order (Bearer `ADMIN_SECRET`)
- `POST /api/admin/forslagstyp-annotations` – record one answer (`labelled` with one of the four Förslagstyper, or `skipped`) and return the next card; stored in `forslagstyp_annotations`, never read by a visitor surface (Bearer `ADMIN_SECRET`)
- `POST /api/admin/forslagstyp-annotations/undo` – remove the most recent Förslagstyp answer and serve that Förslag again; 409 when there is none (Bearer `ADMIN_SECRET`)
- `GET /api/admin/municipalities` – ops kommuner list (Bearer `ADMIN_SECRET`; includes feed URLs and voting threshold)
- `POST /api/admin/municipalities/:safeName/connect` – staged connect: persist standard-provider feeds, run one-Kommun sync, flip Ansluten on success (Bearer `ADMIN_SECRET`). Body: `{ base_url, service_id, voting_threshold?, voting_threshold_manually_verified? }`.

## Frontend

Set `VITE_API_BASE_URL=http://localhost:3000` in the frontend `.env` or `.env.local` (see `frontend/.env.example`). Run the API and the frontend at the same time when developing.
