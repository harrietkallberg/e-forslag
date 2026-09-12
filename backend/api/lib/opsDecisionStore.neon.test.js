/**
 * The decision workspace's preview and Spara against real Postgres — opt-in.
 *
 * The preview no longer carries its own copy of `proposals_public`'s rule
 * (ADR 0009 puts the rule in the view). It applies the drafts inside a
 * transaction that is always rolled back, and reads the view before and
 * after. What is left to guard is the database half: that the counts it
 * reports are what the view really shows once the same drafts are saved,
 * that no path ever commits, and that Spara is all or nothing. Those need a
 * database, so this test runs only where one is configured.
 *
 * **It is opt-in, and it refuses production.** A plain `npm test` skips it
 * everywhere, whatever `.env.local` points at — including a checkout whose
 * root `.env.local` names production. It runs only when the command itself
 * sets `RUN_NEON_TESTS=1`; that variable is read before any `.env.local` is
 * loaded, so no env file can switch it on. Once opted in, it throws before
 * connecting unless `NEON_BRANCH` names a branch other than `production`,
 * and the connection string's production tripwire stays as a second check.
 * The Python SQL tests (`tests/neon_test_schema.py`) follow the same rules.
 *
 * To run it against a dev branch, with `.env.local` pointing at that branch
 * and `NEON_BRANCH` naming it:
 *
 *     cd backend
 *     RUN_NEON_TESTS=1 node --test api/lib/opsDecisionStore.neon.test.js
 *     # or the whole suite:  RUN_NEON_TESTS=1 npm test
 *     # PowerShell:          $env:RUN_NEON_TESTS = '1'; npm test
 *
 * It builds a throwaway schema from `backend/migrations/neon/*.sql`, seeds a
 * Kommun worked by hand, points the API's own store at that schema, and drops
 * the schema afterwards. Nothing outside it is read or written.
 *
 * Why Node and not Python: the code under test is the Node store's SQL and
 * the lib that calls it. A Node test calls them directly; a Python test would
 * have to start the API and go through HTTP to reach the same statements.
 *
 * Why the unpooled URL: the store is pointed at the schema with a
 * `search_path` startup option, which only the direct endpoint accepts (the
 * pooler refuses startup options). The API runs the same one-transaction
 * preview on the pooled URL, where PgBouncer's transaction mode serves a
 * single BEGIN…ROLLBACK on one client like the direct endpoint does.
 */

import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { after, before, describe, it } from 'node:test'
import dotenv from 'dotenv'
import pg from 'pg'

import { endPool, queryRows } from './db.js'
import { saveOpsDecisionDrafts } from './opsDecisionMappings.js'
import { previewOpsDecisionDrafts } from './opsDecisionPreview.js'
import { createOpsDecisionStore } from './opsDecisionStore.js'

const BACKEND_DIR = join(dirname(fileURLToPath(import.meta.url)), '..', '..')

// Read from the command's own environment, before any .env.local is loaded:
// the env files point at whatever branch the checkout uses, production
// included, and must never be able to switch this on.
const OPTED_IN = process.env.RUN_NEON_TESTS === '1'

// The same files, in the same order, as api/index.js.
dotenv.config({ path: join(BACKEND_DIR, '.env.local') })
dotenv.config({ path: join(BACKEND_DIR, '..', '.env.local') })

const DIRECT_URL = process.env.DATABASE_URL_UNPOOLED
// A tripwire, as in `migration.neon_connection`: a Neon host does not name its
// branch, so this catches only the explicit form. `NEON_BRANCH` is the check
// that actually fires.
const PRODUCTION_BRANCH_ID = 'br-muddy-band-b1apd9ov'

/**
 * Refuse, loudly, to run anywhere but a named dev branch. Throws rather than
 * skips: someone who opted in and is pointed at production must hear so.
 */
function requireDevBranch(url) {
  const branch = (process.env.NEON_BRANCH ?? '').trim()
  if (!branch || branch.toLowerCase() === 'production') {
    throw new Error(
      `Refusing to run the database tests: NEON_BRANCH is ${branch || 'unset'}. ` +
        'Point .env.local at a Neon dev branch and name it in NEON_BRANCH.',
    )
  }
  if (!url) {
    throw new Error('RUN_NEON_TESTS=1 is set, but DATABASE_URL_UNPOOLED is not.')
  }
  if (url.includes(PRODUCTION_BRANCH_ID)) {
    throw new Error('Refusing to run: DATABASE_URL_UNPOOLED names the production branch.')
  }
}

// Checked as the file loads, before anything could connect.
if (OPTED_IN) requireDevBranch(DIRECT_URL)
const SKIP = OPTED_IN
  ? false
  : 'opt-in: set RUN_NEON_TESTS=1 on the command, with .env.local on a Neon dev branch named in NEON_BRANCH'

const MIGRATIONS_DIR = join(BACKEND_DIR, 'migrations', 'neon')
const KOMMUN = 'provkommun-9999'
const ADMIN_SECRET = 'neon-test-secret-at-least-32-characters'
const deps = () => ({ adminSecret: ADMIN_SECRET, store: createOpsDecisionStore() })
const request = (drafts) => ({
  providedSecret: ADMIN_SECRET,
  municipalitySafeName: KOMMUN,
  drafts,
})
const draft = (raw_decision, standardized_decision, utfall = null, needs_new_value_note = null) => ({
  raw_decision,
  standardized_decision,
  utfall,
  needs_new_value_note,
})

/**
 * Provkommun, worked by hand. Every expected number below comes from this
 * table and the view's rule as ADR 0009/0011/0015 state it, not from the code.
 *
 *   Förslag   label     today                          draft
 *   m1, m2    Avslag    Beslut fattat + Genomförs ej   Avvisat utan publicering (hides both)
 *   m3        Avslag    delisted: Ej längre listad     (delisting beats any mapping)
 *   m4, m5    Pågår     Röstning pågår, open (Aktiva)  Utredning pågår
 *   m6, m7    Beslutad  unmapped: hidden               Beslut fattat + Genomförs (shows both)
 *   m8        Avvisad   Avvisat utan publicering       Ej längre listad (hidden either way)
 *   m9        Delvis    Beslut fattat + Genomförs      Beslut fattat + Genomförs delvis
 *   m10       (none)    open: Röstning pågår           (no label to map)
 */
const DRAFTS = [
  draft('Avslag', 'Avvisat utan publicering'),
  draft('Pågår', 'Utredning pågår'),
  draft('Beslutad', 'Beslut fattat', 'Genomförs', 'Kommunen skriver bara "Beslutad"'),
  draft('Avvisad', 'Ej längre listad'),
  draft('Delvis', 'Beslut fattat', 'Genomförs delvis'),
]
const EXPECTED_PREVIEW = {
  // m1, m2, m4, m5, m6, m7, m9 — not m3 (delisted), m8 (hidden before and
  // after) or m10 (no label).
  changing_label: 7,
  becoming_hidden: 2,
  becoming_visible: 2,
  aktiva_affected: 2,
}

function migrationFiles() {
  return readdirSync(MIGRATIONS_DIR)
    .filter((name) => /^\d{4}_[a-z0-9_]+\.sql$/.test(name))
    .sort()
    .map((name) => join(MIGRATIONS_DIR, name))
}

describe('decision preview and Spara against Postgres (opt-in)', { skip: SKIP }, () => {
  const schema = `ops_preview_${randomUUID().replaceAll('-', '').slice(0, 12)}`
  /** @type {pg.Client} */
  let admin

  /** The whole mapping table, every column as text so pg's parsers never reshape it. */
  async function mappingsSnapshot() {
    const { rows } = await admin.query(
      `SELECT id::text, municipality_safe_name, raw_decision, standardized_decision, utfall,
              needs_new_value_note, created_at::text
         FROM decision_mappings ORDER BY municipality_safe_name, raw_decision`,
    )
    return JSON.stringify(rows)
  }

  /** What a visitor surface shows for Provkommun: matter_id -> "Status|Utfall". */
  async function viewLabels() {
    const { rows } = await admin.query(
      `SELECT matter_id, standardized_decision, utfall FROM proposals_public
        WHERE municipality_safe_name = $1`,
      [KOMMUN],
    )
    return new Map(rows.map((row) => [row.matter_id, `${row.standardized_decision}|${row.utfall}`]))
  }

  before(async () => {
    requireDevBranch(DIRECT_URL)
    admin = new pg.Client({ connectionString: DIRECT_URL })
    await admin.connect()
    await admin.query(`CREATE SCHEMA "${schema}"`)
    await admin.query(`SET search_path TO "${schema}"`)
    for (const file of migrationFiles()) await admin.query(readFileSync(file, 'utf8'))

    await admin.query(
      `INSERT INTO municipalities
         (municipality_code, safe_name, proper_name, in_system, voting_threshold,
          voting_threshold_manually_verified)
       VALUES (9999, $1, 'Provkommun', true, 40, true)`,
      [KOMMUN],
    )
    await admin.query(
      `INSERT INTO decision_mappings (municipality_safe_name, raw_decision, standardized_decision, utfall)
       VALUES ($1, 'Avslag', 'Beslut fattat', 'Genomförs ej'),
              ($1, 'Pågår', 'Röstning pågår', NULL),
              ($1, 'Avvisad', 'Avvisat utan publicering', NULL),
              ($1, 'Delvis', 'Beslut fattat', 'Genomförs')`,
      [KOMMUN],
    )
    await admin.query(
      `INSERT INTO proposals (municipality_safe_name, matter_id, title, votes, raw_decision, voting_active)
       VALUES ($1, 'm1', 'Fler bänkar', 10, 'Avslag', false),
              ($1, 'm2', 'Ny lekplats', 55, 'Avslag', false),
              ($1, 'm3', 'Borttagen', 3, 'Avslag', false),
              ($1, 'm4', 'Utegym', 12, 'Pågår', true),
              ($1, 'm5', 'Hundrastgård', 30, 'Pågår', true),
              ($1, 'm6', 'Cykelbana', 41, 'Beslutad', false),
              ($1, 'm7', 'Belysning', 7, 'Beslutad', false),
              ($1, 'm8', 'Avvisat förslag', 1, 'Avvisad', false),
              ($1, 'm9', 'Parkbänkar', 60, 'Delvis', false),
              ($1, 'm10', 'Pågående', 5, NULL, true)`,
      [KOMMUN],
    )
    await admin.query(
      `INSERT INTO proposal_enrichment (municipality_safe_name, matter_id, delisted_at)
       VALUES ($1, 'm3', now())`,
      [KOMMUN],
    )

    // Point the API's own store at the throwaway schema, and prove it went
    // there before anything can write.
    const url = new URL(DIRECT_URL)
    url.searchParams.set('options', `-c search_path=${schema}`)
    process.env.DATABASE_URL = url.toString()
    const [{ current_schema: storeSchema }] = await queryRows('SELECT current_schema()')
    assert.equal(storeSchema, schema, 'the store must run in the throwaway schema')
  })

  after(async () => {
    await endPool()
    if (!admin) return
    await admin.query(`DROP SCHEMA IF EXISTS "${schema}" CASCADE`)
    await admin.end()
  })

  it('(b) leaves decision_mappings unchanged, even when the preview’s own statement fails', async () => {
    const before = await mappingsSnapshot()

    const preview = await previewOpsDecisionDrafts(deps(), request(DRAFTS))
    assert.equal(preview.status, 200)
    assert.deepEqual(preview.body, EXPECTED_PREVIEW)
    assert.equal(await mappingsSnapshot(), before, 'a preview must never commit')

    // Past the lib's checks, a row the constraints refuse: the statement fails
    // inside the preview's transaction, and it is rolled back all the same.
    await assert.rejects(
      createOpsDecisionStore().previewDrafts(KOMMUN, [
        draft('Pågår', 'Utredning pågår'),
        draft('Avslag', 'Utredning pågår', 'Genomförs'),
      ]),
      (err) => err.constraint === 'decision_mappings_utfall_only_with_beslut_fattat',
    )
    assert.equal(await mappingsSnapshot(), before)
    // And the client went back to the pool fit for the next request.
    assert.deepEqual(await queryRows('SELECT 1 AS ok'), [{ ok: 1 }])
  })

  it('(a) reports what proposals_public shows once the same drafts are saved', async () => {
    const preview = await previewOpsDecisionDrafts(deps(), request(DRAFTS))
    const shownBefore = await viewLabels()

    const saved = await saveOpsDecisionDrafts(deps(), request(DRAFTS))
    assert.equal(saved.status, 200)
    const shownAfter = await viewLabels()

    // What a visitor now sees, row by row.
    assert.deepEqual(
      Object.fromEntries([...shownAfter].sort(([a], [b]) => a.localeCompare(b, 'sv', { numeric: true }))),
      {
        m4: 'Utredning pågår|null',
        m5: 'Utredning pågår|null',
        m6: 'Beslut fattat|Genomförs',
        m7: 'Beslut fattat|Genomförs',
        m9: 'Beslut fattat|Genomförs delvis',
        m10: 'Röstning pågår|null',
      },
    )
    // The committed change, counted from the view, equals the preview.
    const ids = new Set([...shownBefore.keys(), ...shownAfter.keys()])
    const committed = { changing_label: 0, becoming_hidden: 0, becoming_visible: 0, aktiva_affected: 0 }
    for (const id of ids) {
      const was = shownBefore.get(id)
      const now = shownAfter.get(id)
      if (was === now) continue
      committed.changing_label += 1
      if (was && !now) committed.becoming_hidden += 1
      if (!was && now) committed.becoming_visible += 1
      if (was?.startsWith('Röstning pågår|') || now?.startsWith('Röstning pågår|')) {
        committed.aktiva_affected += 1
      }
    }
    assert.deepEqual(committed, preview.body)
    assert.deepEqual(preview.body, EXPECTED_PREVIEW)
  })

  it('(c) writes nothing from a Spara batch with one invalid draft', async () => {
    const before = await mappingsSnapshot()

    // Through the lib: the whole set is refused before the store is asked.
    const refused = await saveOpsDecisionDrafts(
      deps(),
      request([draft('Delvis', 'Utredning pågår'), draft('Avslag', 'Utredning pågår', 'Genomförs')]),
    )
    assert.equal(refused.status, 400)
    assert.equal(await mappingsSnapshot(), before)

    // In the database: the store's one statement, handed a row a CHECK refuses
    // beside a valid row that would change something, writes neither.
    await assert.rejects(
      createOpsDecisionStore().applyDrafts(KOMMUN, [
        draft('Delvis', 'Utredning pågår'),
        draft('Avslag', 'Utredning pågår', 'Genomförs'),
      ]),
      (err) => err.constraint === 'decision_mappings_utfall_only_with_beslut_fattat',
    )
    assert.equal(await mappingsSnapshot(), before)
  })
})
