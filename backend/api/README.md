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
- `GET /api/proposals/search?q=&kommun=&oppna=1` – search Aktiva and Avslutade across every Ansluten kommun, at most 50 results. All three are optional: `kommun` is a safe_name, and `oppna=1` keeps only Förslag open for voting. Every word of `q` must occur in the title, summary, description or Kommun name. Ordered by title match, never by Utfall or votes. Returns `id`, `title`, `municipality_name`, `standardized_decision`, `utfall`, `voting_active`, `rostlank`; a `q` under two characters is ignored, and a request with neither text nor a filter returns `[]`.
- `GET /api/municipalities/anslutna` – `safe_name` and `proper_name` of every Ansluten kommun, for the search filter
- `GET /api/municipalities` – list municipalities for the map
- `GET|POST /api/efterfragan?municipality_safe_name=` – Efterfrågan count / record (POST needs an `X-Client-Token` header)
- `POST /api/admin/sync` – privileged proposal sync (Bearer `SYNC_TOKEN`). Upserts source- and ingest-owned columns only, and reconciles absences into `proposal_enrichment.delisted_at` (ADR 0002/0008).
- `GET /api/admin/decision-mappings/:municipalitySafeName` – one Kommun's decision workspace (Bearer `ADMIN_SECRET`): `{ kommun: { safe_name, proper_name, troskel, troskel_manually_verified }, labels: [{ raw_decision, forslag, reached_troskel, median_votes, example_titles, standardized_decision, utfall, needs_new_value_note }] }`. Every raw label the Kommun's Förslag carry, mapped or not, plus mapping rows no Förslag carries; unmapped labels (`standardized_decision: null`, which hides their Förslag, ADR 0009) come first, then by Förslag count. `reached_troskel` counts Förslag whose votes reached the Tröskel, and is `null` when the Kommun has none; `troskel_manually_verified` says whether an operator confirmed it (ADR 0010). `median_votes` is `null` when no Förslag has a vote count. `example_titles` holds up to three titles, most-voted first. `needs_new_value_note` is the "behöver nytt värde" flag (migration 0007): present means flagged. The blank label and ADR 0002's sentinel are left out. 404 for an unknown Kommun.
- `POST /api/admin/decision-mappings/:municipalitySafeName/preview` – Granska (Bearer `ADMIN_SECRET`). Body: `{ drafts: [{ raw_decision, standardized_decision, utfall, needs_new_value_note }] }`, every key required (`null` for no Utfall and not flagged). Writes nothing. Returns `{ changing_label, becoming_hidden, becoming_visible, aktiva_affected }`, all counts of Förslag. `changing_label` counts those a visitor would see change: visible before or after, with a different Status or Utfall. A remap between the two hidden Statusar shows nothing, so it isn't counted. `becoming_hidden` and `becoming_visible` count those that would leave or reach visitor surfaces. `aktiva_affected` counts those that are Aktiva (Röstning pågår) now or after. The counts come from the database itself. The drafts are applied with the same statement as `save`, inside a transaction that is always rolled back, and `proposals_public` is read before and after. So the preview can't drift from the view's rule (ADR 0009), and nothing is ever committed, even when a statement fails. 400, naming the draft, when any draft is refused: a label the Kommun doesn't have, the same label twice, a Status outside the five ops can map to, an Utfall outside the four or beside a Status other than Beslut fattat (ADR 0015), or a blank note, or one longer than 1,000 characters.
- `POST /api/admin/decision-mappings/:municipalitySafeName/save` – Spara (Bearer `ADMIN_SECRET`). The same body and checks as `preview`. Every draft is written in one statement, so all of them land or none does, and each draft sets the row's Status, Utfall and note exactly as given. Answers with the workspace.
- `GET /api/admin/decision-mappings/flagged` – every mapping flagged "behöver nytt värde", across all Kommuner, so each gap can become an issue: `{ flagged: [{ municipality_safe_name, proper_name, raw_decision, standardized_decision, utfall, needs_new_value_note }] }` (Bearer `ADMIN_SECRET`). The ops page can flag a label but never create a Status or Utfall (ADR 0015).
- `PUT /api/admin/decision-mappings/:municipalitySafeName` – single-row upsert, kept for scripts; the ops page saves through `save` (Bearer `ADMIN_SECRET`). Body: `{ raw_decision, standardized_decision, utfall? }`, where `standardized_decision` is one of the Avslutade Statusar and `utfall` one of the four Utfall, allowed only with Status Beslut fattat (400 otherwise; ADR 0015). Omitting `utfall` keeps the row's existing Utfall while its Status stays Beslut fattat; `null` clears it; any other Status clears it. It never touches the "behöver nytt värde" note. Answers with the workspace, in the same shape as the GET.
- `GET /api/admin/amne-annotations/next` – next blind Ämnesannotering card: `{ card: { proposal_id, title, text } | null, labels, progress }` (Bearer `ADMIN_SECRET`)
- `POST /api/admin/amne-annotations` – record one answer (`labelled` with a label from `amnen`, or `skipped`) and return the next card (Bearer `ADMIN_SECRET`)
- `POST /api/admin/amne-annotations/undo` – remove the most recent answer and serve that Förslag again; 409 when there is none (Bearer `ADMIN_SECRET`)
- `GET /api/admin/forslagstyp-annotations/next` – next blind Förslagstyp card, in its own fixed order: `{ card: { proposal_id, title, text } | null, labels, progress }`, `labels` always `E-förslag`, `Synpunkt`, `Felanmälan`, `Fråga` in that order (Bearer `ADMIN_SECRET`)
- `POST /api/admin/forslagstyp-annotations` – record one answer (`labelled` with one of the four Förslagstyper, or `skipped`) and return the next card; stored in `forslagstyp_annotations`, never read by a visitor surface (Bearer `ADMIN_SECRET`)
- `POST /api/admin/forslagstyp-annotations/undo` – remove the most recent Förslagstyp answer and serve that Förslag again; 409 when there is none (Bearer `ADMIN_SECRET`)
- `GET /api/admin/municipalities` – ops kommuner list (Bearer `ADMIN_SECRET`; includes feed URLs and voting threshold). Each row carries `unmapped_label_count`: how many of an Ansluten Kommun's raw labels nobody has mapped (0 for a Kommun that is not Ansluten). The Beslutsmappning picker shows it.
- `POST /api/admin/municipalities/:safeName/connect` – staged connect: persist standard-provider feeds, run one-Kommun sync, flip Ansluten on success (Bearer `ADMIN_SECRET`). Body: `{ base_url, service_id, voting_threshold?, voting_threshold_manually_verified? }`.

## Database tests (opt-in)

A few tests run against a real Postgres: the Node guard for the decision preview (`api/lib/opsDecisionStore.neon.test.js`) and the Python SQL tests behind `tests/neon_test_schema.py`. They build throwaway schemas, so they must only ever run on a Neon **dev** branch.

- A plain `npm test` or `npm run test:aggregation` skips them everywhere, whatever `.env.local` points at. CI has no credentials and skips them too.
- They run only when the command itself sets `RUN_NEON_TESTS=1`. The value is never taken from an `.env.local`.
- Once opted in, they refuse to start (they throw, they don't skip) unless `NEON_BRANCH` names a branch other than `production`.

With `.env.local` pointing at your dev branch and `NEON_BRANCH` naming it:

```bash
cd backend
RUN_NEON_TESTS=1 npm test                  # Node, including the preview guard
RUN_NEON_TESTS=1 npm run test:aggregation  # the Python SQL tests
# PowerShell: $env:RUN_NEON_TESTS = '1'; npm test
```

## Frontend

Set `VITE_API_BASE_URL=http://localhost:3000` in the frontend `.env` or `.env.local` (see `frontend/.env.example`). Run the API and the frontend at the same time when developing.
