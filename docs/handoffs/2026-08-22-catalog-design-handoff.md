# Handoff: Catalog Design C (ADR + implement)

**Next session focus:** Record ADR-0007 for Catalog Design C, then start implementing that **module**. User chose C as recommended (Python caller-first Catalog). Do not re-open A vs B vs C unless the ADR draft is wrong.

**Repo / branch:** `C:\Users\harri\.cursor\worktrees\mittmedborgarforslag\1s1d` on `design/codebase-structure` (created this conversation; no Catalog code committed). Git remote: `harrietkallberg/mittmedborgarforslag`.

**Do not duplicate:** Domain language is `CONTEXT.md`. Existing decisions are `docs/adr/0001`–`0006` (Lämnalänk, leftover Förslag, Ämne job split, Startsida path, closed Status, staged Ansluten). ADR format: `.agents/skills/domain-modeling/ADR-FORMAT.md` (short title + 1–3 sentences; Considered Options when alternatives matter).

---

## Suggested skills

1. **domain-modeling** — write `docs/adr/0007-python-caller-first-catalog.md` (next number after 0006). Add Catalog to `CONTEXT.md` only if you introduce a product term not already there (you likely should not; Catalog is architecture, not visitor vocabulary).
2. **codebase-design** — keep **module / interface / seam / adapter / depth / locality**; do not say component/service/API/boundary.
3. **tdd** — tests at the Catalog **interface** (`ingest_*`, `connect_standard`, `list_forslag`, `visitor_kommun`); delete twin tests once they duplicate.
4. **implement** — after ADR is in the repo, move write+visitor rules into Catalog; Node HTTP becomes transport only.

---

## Decision the next agent must record (ADR-0007)

**Title (suggested):** Python caller-first Catalog

**Decision:** Mitt Förslag’s Förslag/Kommun catalog is one Python **module** whose default **interface** is ingest Anslutna, staged connect, and visitor list. Node Express is thin HTTP over those methods, not a second write path. Ämne embed/classify stays a separate job (0003). Ingest fetch adapters (Göteborg vs standard feeds) are injected **inside** Catalog; callers do not orchestrate Status, leftover reconcile, Röstlänk, Lämnalänk, or Ansluten.

**Why:** Hot callers are nightly/one-Kommun ingest, visitor lists, and ops connect. Two-verb `apply` overloads connect vs ingest. A large command/query surface lets callers flip Ansluten or reconcile in the wrong order. Catalog in TypeScript would force Python ingest to POST snapshots and keep fetch split from the rules it already owns. Ops already spawn Python.

**Rejected (record in Considered Options):**

- **A — TS `apply` + `forVisitors`:** too few names; `apply` optional fields are the real interface.
- **B — TS kitchen-sink commands** (`stageFeeds`, `setAnsluten`, `reconcileLeftovers`, …): ordering leaks onto every caller; shallow surface.
- **TS Catalog + Python fetch-only:** keeps visitor omit/Ansluten in Node while writes stay in Python unless every `GET` also calls TS — two languages still share the brain.

**Does not change:** 0001–0006. Storage label `in_system` may remain internally; product term is Ansluten. `voting_active` stays storage, not visitor JSON.

### Interface to implement (public)

```python
class Catalog:
    def ingest_anslutna(self) -> list[IngestReport]: ...
    def ingest_kommun(self, safe_name: str) -> IngestReport: ...
    def connect_standard(self, safe_name: str, *, base_url: str, service_id: str, voting_threshold: int | None = None) -> ConnectReport: ...
    def list_forslag(self, kommun: str | None = None, *, include_avslutade: bool = False) -> list[Forslag]: ...
    def visitor_kommun(self, safe_name: str) -> VisitorKommun | None: ...
    def list_visitor_kommuner(self) -> list[VisitorKommun]: ...
    # ugly on purpose:
    def ingest_kommun_forced(self, safe_name: str, *, strict: bool = True) -> IngestReport: ...
    def list_forslag_including_omitted(self, kommun: str) -> list[Forslag]: ...
```

Invariants (already in ADRs; Catalog must enforce them):

- `list_forslag` never returns Status `Avvisat utan publicering` or `Ej längre listad`; never returns Förslag whose Kommun is not Ansluten; default only Aktivt (`Röstning pågår`).
- `connect_standard`: persist feeds immediately; Ansluten only after complete strict ingest; fail → keep URLs, Ansluten false. Odd providers (Göteborg) rejected.
- Nightly `ingest_anslutna` only Anslutna. Leftover reconcile inside ingest (0002).
- Visitor types: no feed URLs, no `progress_num`, no `in_system` name. Lämnalänk derived (0001).
- Store **seam**: Supabase adapter + in-memory (or PGLite) adapter. Feed **seam**: live HTTP + test fake. No Node upsert+reconcile.

Visitor HTTP: query → `list_forslag` / `list_visitor_kommuner`. Ops connect HTTP → `connect_standard`. Nightly job → `catalog.ingest_anslutna()`.

Frontend Status chips/colors may remain; **omit/Ansluten filtering must not be re-implemented** once Catalog lists are trusted.

---

## Current twins (delete as Catalog absorbs them)

These are the duplicate **implementations** Design C exists to kill. Remove once Catalog methods are the only writers/readers of those rules — do not leave a “compat” copy.

| Path | Why it goes |
|------|-------------|
| `backend/api/lib/adminSync.js` | Node upsert + leftover reconcile (Python twin) |
| `backend/api/lib/adminSync.test.js` | Tests the twin, not Catalog |
| `backend/api/lib/orphanStatus.js` | Explicit mirror of `etl/transform/decision_mapping.py` orphan patch |
| `backend/api/lib/orphanStatus.test.js` | Same |
| `backend/api/routes/admin-sync.js` | HTTP body that re-encodes reconcile flags; replace with transport into `ingest_*` or delete if the job imports Catalog |
| `backend/api/lib/runOneKommunSync.js` | Spawn-Python as a **logic** fork; connect should call Catalog in-process (spawn may remain a *deploy* adapter only if HTTP cannot import Python) |

Thin later (do not keep domain rules here):

- `backend/api/lib/proposalsListFilter.js` (+ test) — visitor omit/Aktivt moves into `list_forslag`
- `backend/api/lib/toPublicMunicipality.js` — Lämnalänk/Ansluten shaping moves into `VisitorKommun`; route maps DTO only
- `backend/api/lib/toPublicProposal.js` — Catalog `Forslag` is the public shape; drop extra shaping
- `backend/api/lib/connectKommun.js` — Ansluten/staging moves into `connect_standard`; auth throttle can stay in the HTTP adapter
- `frontend/src/lib/standardizedDecisions.ts` — keep chip labels/tones; **remove** omit-from-visitor as a second gate once lists are Catalog-only
- `backend/src/jobs/sync_proposals.py` — becomes a few-line caller of `ingest_anslutna` / `ingest_kommun`, not an orchestrator

Do **not** delete: `etl/transform/decision_mapping.py`, `etl/load/reconcile.py`, `etl/transform/normalize.py` until their behaviour lives *inside* Catalog (they may become private helpers of the module). Ämne job `jobs/embed_classify_proposals.py` stays.

---

## Files to remove completely (dead leftovers — do not migrate)

Independent of Catalog; product does not use them. Delete in the same cleanup PR or a first commit on this branch.

### Backend (broken pre-`etl` layout)

- `backend/map.py` — `from src.url_fetch import list_municipalities` (path gone)
- `backend/inspect_gbg_api.py` — `from src.gbg_fetch import fetch_goteborg`
- `backend/export_map_data.py` — needs gitignored `backend/data/` (spmap `.dta`)
- `backend/src/nqg_backend.egg-info/` — committed install artifact (stale SOURCES.txt)

Fix, don’t keep: `backend/package.json` script `test:aggregation` still names `src.test_rostlank`, `test_fetch2_retired`, etc. Point `test` at `backend/tests/` + `api/lib/*.test.js`, or drop the stale npm script.

Keep: `backend/scripts/backup_municipality_urls.py`, `backup_decision_mappings.py`, `scripts/map_decisions.py` (interactive Status fixer; docstring still says `fix_decision_mappings.py` — rename comment only). `backend/migrations/`.

### Frontend

- `frontend/src/components/PageTabs.tsx`
- `frontend/src/components/PageHeader.tsx`
- `frontend/src/components/PatternTest.tsx`
- `frontend/src/hooks/usePattern.tsx`
- `frontend/public/pattern.txt`
- Route `/pattern-test` in `frontend/src/App.tsx` and `visitorRoutes.ts`
- `frontend/public/municipality_map.svg`
- `frontend/public/municipality_map_data.json`
- `frontend/public/municipality_map_in_system.json`
- `frontend/public/municipality_map_viewbox.json`  
  Live map uses API `path` (`coordinates`), not these files.

Optional / not blocking Catalog: Vite-template `frontend/README.md`; `index.html` title/favicon leftovers; unused `clearUserId()` export; unused `types.Municipality`; non-`compact` branch inside `ProposalCard` (edit, not a file). `.scratch/v1-product-shell-spec.md` is absorbed by CONTEXT/ADRs — delete or leave in scratch; do not treat as spec.

---

## Implementation order (suggested)

1. ADR-0007 in `docs/adr/` (accepted).
2. Delete dead leftover files (list above) so the tree matches the live system.
3. Introduce `Catalog` with memory store + fake feeds; tests for ingest leftover, staged Ansluten, visitor omit.
4. Point `sync_proposals` and ops connect at Catalog; delete Node twins.
5. Point `GET /api/proposals` and `GET /api/municipalities` at Catalog; strip frontend omit duplicate.
6. Do **not** start Kommun product/CMS in this work.

---

## Out of scope / do not re-litigate

Filter-by-Ämne, progress bars as visitor Status, per-Kommun Status vocabularies, showing `Ej längre listad` as ordinary Avslutade, flipping Ansluten before sync, leaking scrape URLs to the client.
