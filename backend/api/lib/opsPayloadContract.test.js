/**
 * The ops payload contract, generated from the real builders (ADR 0012).
 *
 * `contracts/ops-payload.generated.json` is the one place the shape of every
 * `/api/admin/municipalities`, `/api/admin/amne-annotations`,
 * `/api/admin/forslagstyp-annotations` and `/api/admin/decision-mappings`
 * response body is written down. This test builds
 * that file by calling the same functions the routes call — never by hand —
 * and fails when what they produce and what is committed have drifted apart.
 * `frontend/src/lib/opsPayloadContract.test.ts` then asserts the frontend's
 * types accept the committed file.
 *
 * That is a deliberate two-step. Renaming a field here reddens this test
 * first; regenerating the fixture reddens the frontend one, at the moment of
 * the rename rather than at the next hand-audit. The whole Neon migration
 * renamed four ops fields and added three with nothing going red anywhere,
 * because the frontend's types were consistent with themselves and its tests
 * mocked the API.
 *
 * To regenerate after a deliberate change:
 *
 *     UPDATE_OPS_CONTRACT=1 node --test api/lib/opsPayloadContract.test.js
 *
 * This pins *shape*, not values. A backend returning the right fields with
 * wrong numbers still passes here; correctness stays with each side's own
 * tests. In particular the timestamps are whatever the in-memory store hands
 * back, so `staged_synced_at` is spelled the way a JS `Date` serialises and
 * `staged_at` the way Postgres does; production reads both out of columns
 * through `pgTimestamp.js` and spells them alike. Read the fixture for its
 * keys and its types, not for its strings.
 */

import assert from 'node:assert/strict'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, it } from 'node:test'

import {
  CONFIRM_REFUSAL_REASONS,
  confirmKommun,
  confirmRefusal,
  createMemoryConnectKommunStore,
  stageKommun,
} from './connectKommun.js'
import { toOpsMunicipality, withUnmappedLabelCount } from './opsMunicipalities.js'
import { jsonTimestampFromDate } from './pgTimestamp.js'
import {
  createMemoryAmneAnnotationStore,
  getNextAmneAnnotation,
  submitAmneAnnotation,
  undoAmneAnnotation,
} from './amneAnnotations.js'
import {
  createMemoryForslagstypAnnotationStore,
  getNextForslagstypAnnotation,
  submitForslagstypAnnotation,
  undoForslagstypAnnotation,
} from './forslagstypAnnotations.js'
import {
  createMemoryOpsDecisionStore,
  getOpsDecisionWorkspace,
  listFlaggedDecisionMappings,
  saveOpsDecisionDrafts,
  upsertOpsDecisionMapping,
} from './opsDecisionMappings.js'
import { previewOpsDecisionDrafts } from './opsDecisionPreview.js'

const CONTRACT_PATH = join(
  dirname(fileURLToPath(import.meta.url)),
  '../../../contracts/ops-payload.generated.json',
)

/** A fixed clock, so the committed file only changes when a shape changes. */
const NOW = new Date('2026-09-09T12:00:00.000Z')
const STAGED_AT = jsonTimestampFromDate(new Date('2026-09-08T09:00:00.000Z'))
const ADMIN_SECRET = 'contract-fixture-secret-32-chars'

const FEEDS = { baseUrl: 'https://sjalvservice.malmo.se/forslag/', serviceId: '42' }

/** Malmö before anyone touched it: not Ansluten, never staged. */
const MALMO = {
  municipality_code: 1280,
  safe_name: 'malmo-1280',
  proper_name: 'Malmö',
  in_system: false,
  base_url: null,
  active_url: null,
  archived_url: null,
  staged_at: null,
  staged_synced_at: null,
  staged_prior_in_system: null,
  voting_threshold: null,
  voting_threshold_manually_verified: false,
}

/** Falun as an Ansluten Kommun looks in the list. */
const FALUN_ANSLUTEN = {
  municipality_code: 2080,
  safe_name: 'falun-2080',
  proper_name: 'Falun',
  in_system: true,
  base_url: 'https://sjalvservice.falun.se/forslag/',
  active_url: 'https://sjalvservice.falun.se/forslag/activedata/99',
  archived_url: 'https://sjalvservice.falun.se/forslag/archiveddata/99',
  staged_at: null,
  staged_synced_at: null,
  staged_prior_in_system: null,
  voting_threshold: 40,
  voting_threshold_manually_verified: true,
}

/** Malmö mid-staging, as the list shows it: staged, synced, not yet Ansluten. */
const MALMO_STAGED = {
  ...MALMO,
  base_url: FEEDS.baseUrl,
  active_url: 'https://sjalvservice.malmo.se/forslag/activedata/42',
  archived_url: 'https://sjalvservice.malmo.se/forslag/archiveddata/42',
  staged_at: STAGED_AT,
  staged_synced_at: STAGED_AT,
  staged_prior_in_system: false,
}

/** A history the estimator agrees with completely: Tröskel 40 at 100%. */
const CLEAR_HISTORY = [
  { standardized_decision: 'Utreds ej, för få röster', votes: 12 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 39 },
  { standardized_decision: 'Utredning pågår', votes: 40 },
  { standardized_decision: 'Beslut fattat', votes: 55 },
]

/**
 * A history with one Förslag on the wrong side of every candidate — the shape
 * of a Kommun that moved its Tröskel during the period, which is what
 * `likely_changed` reports.
 */
const MOVED_HISTORY = [
  { standardized_decision: 'Utreds ej, för få röster', votes: 10 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 20 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 30 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 35 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 100 },
  { standardized_decision: 'Utredning pågår', votes: 40 },
  { standardized_decision: 'Beslut fattat', votes: 45 },
  { standardized_decision: 'Genomförs', votes: 50 },
  { standardized_decision: 'Genomförs ej', votes: 60 },
  { standardized_decision: 'Beslut fattat', votes: 70 },
]

/**
 * A history with evidence but nothing to estimate from: every Förslag is
 * below the first round value, so `votes - votes % 5` yields only zero and
 * there is no candidate Tröskel to score. This is the third no-estimate
 * reason, and the confirm form branches on it like the other two.
 */
const NO_CANDIDATE_HISTORY = [
  { standardized_decision: 'Utreds ej, för få röster', votes: 1 },
  { standardized_decision: 'Röstning pågår', votes: 3 },
  { standardized_decision: 'Utreds ej, för få röster', votes: 4 },
]

const okSync = { async run() {} }
const failingSync = {
  async run() {
    throw new Error('feed unreachable')
  },
}

function stagingStore(history) {
  const store = createMemoryConnectKommunStore([{ ...MALMO, staged_at: STAGED_AT }])
  store.seedHistory('malmo-1280', history)
  return store
}

async function stageBody(history, sync = okSync) {
  const result = await stageKommun(
    { adminSecret: ADMIN_SECRET, store: stagingStore(history), sync },
    { providedSecret: ADMIN_SECRET, safeName: 'malmo-1280', ...FEEDS, now: NOW },
  )
  assert.equal(result.status, 200)
  return result.body
}

async function confirmBody() {
  const store = stagingStore(CLEAR_HISTORY)
  await stageKommun(
    { adminSecret: ADMIN_SECRET, store, sync: okSync },
    { providedSecret: ADMIN_SECRET, safeName: 'malmo-1280', ...FEEDS, now: NOW },
  )
  const result = await confirmKommun(
    { adminSecret: ADMIN_SECRET, store },
    { providedSecret: ADMIN_SECRET, safeName: 'malmo-1280', troskel: 40, now: NOW },
  )
  assert.equal(result.status, 200)
  return result.body
}

/** The Ämne vocabulary as `amnen` holds it. */
const AMNEN = [
  'Bygga och bo',
  'Gata, park och lekplatser',
  'Kultur och fritid',
  'Miljö och hälsa',
  'Skola och utbildning',
  'Trafik och kommunikationer',
  'Trygghet och säkerhet',
  'Turism och näringsliv',
  'Vård och omsorg',
  'Övrigt/Annat',
]

/**
 * Two Göteborg Förslag as `proposals_public` hands them to the store — with
 * the Kommun, the Gäller label and the Ämne on the row, so the fixture shows
 * the builder dropping them rather than never having been given them.
 */
const ANNOTATION_FORSLAG = [
  {
    id: '6f1c2a3e-0b4d-4c5e-9f60-7a8b9c0d1e2f',
    municipality_safe_name: 'goteborg-1480',
    matter_id: '1001',
    title: 'Fler cykelbanor längs älven',
    description: '',
    summary: 'Cykelbanan tar slut vid bron. Förlängningen skulle knyta ihop stråket. Den används mycket.',
    concerns: 'Trafik och kommunikationer',
    amne: 'Trafik och kommunikationer',
  },
  {
    id: '0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d',
    municipality_safe_name: 'goteborg-1480',
    matter_id: '1002',
    title: 'Utegym i parken',
    description: 'Ett utegym i parken vore bra för alla',
    summary: null,
    concerns: 'Gata, park och lekplatser',
    amne: 'Gata, park och lekplatser',
  },
]

/** Never a re-check, so the fixture is the same on every run. */
const NO_RECHECK = () => 0.99

/**
 * Every Ämnesannotering body, from the real functions: the first card, the
 * card an answer hands back, the Förslag an undo serves again, and the empty
 * queue. All three routes answer with the same builder, so one shape covers
 * them — but each is pinned, so a route that starts answering differently
 * cannot do it quietly.
 */
async function annotationBodies() {
  const deps = {
    adminSecret: ADMIN_SECRET,
    store: createMemoryAmneAnnotationStore({ proposals: ANNOTATION_FORSLAG, labels: AMNEN }),
    draw: NO_RECHECK,
  }
  const auth = { providedSecret: ADMIN_SECRET }

  const next = await getNextAmneAnnotation(deps, auth)
  const answered = await submitAmneAnnotation(deps, {
    ...auth,
    answer: {
      proposal_id: next.body.card.proposal_id,
      outcome: 'labelled',
      label: 'Trafik och kommunikationer',
      unsure: true,
      note: 'nämner en bro',
      shown_title: next.body.card.title,
      shown_text: next.body.card.text,
    },
  })
  const undone = await undoAmneAnnotation(deps, auth)

  const done = createMemoryAmneAnnotationStore({
    proposals: [],
    labels: AMNEN,
    answers: [
      { municipality_safe_name: 'goteborg-1480', matter_id: '1001', outcome: 'labelled' },
      { municipality_safe_name: 'goteborg-1480', matter_id: '1002', outcome: 'skipped' },
    ],
  })
  const empty = await getNextAmneAnnotation({ ...deps, store: done }, auth)

  for (const result of [next, answered, undone, empty]) assert.equal(result.status, 200)
  return {
    amne_annotation_next: next.body,
    amne_annotation_after_answer: answered.body,
    amne_annotation_after_undo: undone.body,
    amne_annotation_empty: empty.body,
  }
}

/**
 * The same two Förslag with a raw label, a Status and an Utfall on the rows —
 * the first says, in its Kommun's own words, which Förslagstyp it is — so the
 * fixture shows the card builder dropping them too.
 */
const FORSLAGSTYP_FORSLAG = [
  {
    ...ANNOTATION_FORSLAG[0],
    raw_decision: 'Hanteras som en fråga, synpunkt eller felanmälan',
    standardized_decision: 'Beslut fattat',
  },
  {
    ...ANNOTATION_FORSLAG[1],
    raw_decision: 'Genomförs delvis',
    standardized_decision: 'Beslut fattat',
    utfall: 'Genomförs delvis',
  },
]

/**
 * Every Förslagstyp body, from the real functions, the same four states as
 * the Ämne queue's. `labels` is the four Förslagstyper in key order.
 */
async function forslagstypAnnotationBodies() {
  const deps = {
    adminSecret: ADMIN_SECRET,
    store: createMemoryForslagstypAnnotationStore({ proposals: FORSLAGSTYP_FORSLAG }),
    draw: NO_RECHECK,
  }
  const auth = { providedSecret: ADMIN_SECRET }

  const next = await getNextForslagstypAnnotation(deps, auth)
  const answered = await submitForslagstypAnnotation(deps, {
    ...auth,
    answer: {
      proposal_id: next.body.card.proposal_id,
      outcome: 'labelled',
      label: 'Synpunkt',
      unsure: true,
      note: 'kan också vara en fråga',
      shown_title: next.body.card.title,
      shown_text: next.body.card.text,
    },
  })
  const undone = await undoForslagstypAnnotation(deps, auth)

  const done = createMemoryForslagstypAnnotationStore({
    proposals: [],
    answers: [
      { municipality_safe_name: 'goteborg-1480', matter_id: '1001', outcome: 'labelled' },
      { municipality_safe_name: 'goteborg-1480', matter_id: '1002', outcome: 'skipped' },
    ],
  })
  const empty = await getNextForslagstypAnnotation({ ...deps, store: done }, auth)

  for (const result of [next, answered, undone, empty]) assert.equal(result.status, 200)
  return {
    forslagstyp_annotation_next: next.body,
    forslagstyp_annotation_after_answer: answered.body,
    forslagstyp_annotation_after_undo: undone.body,
    forslagstyp_annotation_empty: empty.body,
  }
}

/**
 * The decision workspace for one Kommun, from the real functions (Phase B):
 * the GET body, a Granska preview, the drafts' refusal, the body Spara answers
 * with, the flagged list, and the single-row PUT's body and refusal.
 *
 * The seed holds an unmapped label, a mapping with an Utfall and one without,
 * a flagged row and an unflagged one, and a label whose Förslag have no vote
 * count, so every nullable field is pinned as nullable rather than as
 * whichever value the fixture happened to hold. The preview unmaps nothing but
 * hides Förslag, the shape the spec's exit asks the page to show.
 */
async function decisionWorkspaceBodies() {
  const forslag = (raw_decision, title, votes) => ({
    municipality_safe_name: 'falun-2080',
    raw_decision,
    title,
    votes,
    voting_active: false,
    delisted_at: null,
  })
  const deps = {
    adminSecret: ADMIN_SECRET,
    store: createMemoryOpsDecisionStore({
      kommuner: [FALUN_ANSLUTEN],
      // What the database answers for the drafts below: the view before and
      // after them, read in a rolled-back transaction (store.previewDrafts).
      // "Avslag" hides two Förslag, "Delvis bifall" shows one.
      preview: {
        before: [
          { id: 'a1', standardized_decision: 'Beslut fattat', utfall: 'Genomförs ej', visible: true },
          { id: 'a2', standardized_decision: 'Beslut fattat', utfall: 'Genomförs ej', visible: true },
          { id: 'b1', standardized_decision: 'Beslut fattat', utfall: null, visible: true },
          { id: 'd1', standardized_decision: null, utfall: null, visible: false },
          { id: 'u1', standardized_decision: null, utfall: null, visible: false },
        ],
        after: [
          { id: 'a1', standardized_decision: null, utfall: null, visible: false },
          { id: 'a2', standardized_decision: null, utfall: null, visible: false },
          { id: 'b1', standardized_decision: 'Beslut fattat', utfall: null, visible: true },
          { id: 'd1', standardized_decision: 'Beslut fattat', utfall: 'Genomförs delvis', visible: true },
          { id: 'u1', standardized_decision: null, utfall: null, visible: false },
        ],
      },
      mappings: [
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Avslag',
          standardized_decision: 'Beslut fattat',
          utfall: 'Genomförs ej',
          needs_new_value_note: null,
        },
        {
          municipality_safe_name: 'falun-2080',
          raw_decision: 'Besvarad',
          standardized_decision: 'Beslut fattat',
          utfall: null,
          needs_new_value_note: 'Besvarad säger varken bifall eller avslag',
        },
      ],
      proposals: [
        forslag('Avslag', 'Fler bänkar', 12),
        forslag('Avslag', 'Ny lekplats', 55),
        forslag('Besvarad', 'Belysning i parken', 40),
        forslag('Delvis bifall', 'Hundrastgård', 61),
        forslag('Utreds', 'Utegym', null),
      ],
    }),
  }
  const request = { providedSecret: ADMIN_SECRET, municipalitySafeName: 'falun-2080' }
  const drafts = [
    {
      raw_decision: 'Delvis bifall',
      standardized_decision: 'Beslut fattat',
      utfall: 'Genomförs delvis',
      needs_new_value_note: null,
    },
    {
      raw_decision: 'Avslag',
      standardized_decision: 'Avvisat utan publicering',
      utfall: null,
      needs_new_value_note: 'Avvisas utan prövning; inget värde säger det',
    },
  ]

  const workspace = await getOpsDecisionWorkspace(deps, request)
  const preview = await previewOpsDecisionDrafts(deps, { ...request, drafts })
  const draftsRefused = await previewOpsDecisionDrafts(deps, {
    ...request,
    drafts: [
      {
        raw_decision: 'Utreds',
        standardized_decision: 'Utredning pågår',
        utfall: 'Genomförs',
        needs_new_value_note: null,
      },
    ],
  })
  const saved = await saveOpsDecisionDrafts(deps, { ...request, drafts })
  const flagged = await listFlaggedDecisionMappings(deps, { providedSecret: ADMIN_SECRET })
  const upserted = await upsertOpsDecisionMapping(deps, {
    ...request,
    rawDecision: 'Utreds',
    standardizedDecision: 'Utredning pågår',
    utfall: null,
  })
  const refused = await upsertOpsDecisionMapping(deps, {
    ...request,
    rawDecision: 'Utreds',
    standardizedDecision: 'Utredning pågår',
    utfall: 'Genomförs',
  })

  assert.equal(workspace.status, 200)
  assert.equal(preview.status, 200)
  assert.equal(draftsRefused.status, 400)
  assert.equal(saved.status, 200)
  assert.equal(flagged.status, 200)
  assert.equal(upserted.status, 200)
  assert.equal(refused.status, 400)
  return {
    decision_workspace: workspace.body,
    decision_preview: preview.body,
    decision_drafts_refused: draftsRefused,
    decision_workspace_after_save: saved.body,
    decision_mappings_flagged: flagged.body,
    decision_workspace_after_upsert: upserted.body,
    decision_mapping_refused: refused,
  }
}

/**
 * Every ops response body an operator's browser can receive, built the way
 * the routes build it.
 *
 * The list rows go through `withUnmappedLabelCount` because that is what
 * `GET /api/admin/municipalities` answers with — the unmapped-label count is
 * part of the contract, and a fixture that stopped at `toOpsMunicipality`
 * would leave the one number the Beslutsmappning picker renders unpinned.
 *
 * The refusals are here for the same reason the success bodies are. Each is a
 * different state the operator can act on — re-stage, stage again, fix the
 * number — so the page has a branch per `reason`, and a reason the backend
 * renames or adds has to redden that page rather than reach it as English
 * prose.
 */
async function buildContract() {
  return {
    list_ansluten: withUnmappedLabelCount(toOpsMunicipality(FALUN_ANSLUTEN, NOW), 2),
    list_staged: withUnmappedLabelCount(toOpsMunicipality(MALMO_STAGED, NOW), 0),
    stage_with_estimate: await stageBody(CLEAR_HISTORY),
    stage_with_moved_troskel: await stageBody(MOVED_HISTORY),
    stage_without_estimate: await stageBody([]),
    stage_without_candidate: await stageBody(NO_CANDIDATE_HISTORY),
    stage_sync_failed: await stageBody(CLEAR_HISTORY, failingSync),
    confirm_ansluten: await confirmBody(),
    confirm_refusals: Object.fromEntries(
      CONFIRM_REFUSAL_REASONS.map((reason) => [reason, confirmRefusal(reason)]),
    ),
    ...(await annotationBodies()),
    ...(await forslagstypAnnotationBodies()),
    ...(await decisionWorkspaceBodies()),
  }
}

describe('the ops payload contract', () => {
  it('matches what the ops payload builders produce', async () => {
    const built = await buildContract()
    const serialised = `${JSON.stringify(built, null, 2)}\n`

    if (process.env.UPDATE_OPS_CONTRACT) {
      mkdirSync(dirname(CONTRACT_PATH), { recursive: true })
      writeFileSync(CONTRACT_PATH, serialised)
    }

    let committed
    try {
      committed = readFileSync(CONTRACT_PATH, 'utf8')
    } catch {
      assert.fail(
        `contracts/ops-payload.generated.json is missing. Regenerate it with ` +
          `UPDATE_OPS_CONTRACT=1 node --test api/lib/opsPayloadContract.test.js`,
      )
    }

    assert.deepEqual(
      JSON.parse(committed),
      built,
      'The ops payload has drifted from the committed contract. If the change is ' +
        'deliberate, regenerate with UPDATE_OPS_CONTRACT=1 node --test ' +
        'api/lib/opsPayloadContract.test.js — and expect the frontend contract ' +
        'test to fail next, which is the point.',
    )
    assert.equal(committed, serialised, 'Regenerate the contract file rather than editing it.')
  })

  it('covers every no-estimate reason the confirm form has to branch on', async () => {
    const contract = await buildContract()
    assert.equal(contract.stage_without_estimate.troskel_estimate, null)
    assert.equal(contract.stage_without_estimate.troskel_estimate_reason, 'no_history')
    assert.equal(contract.stage_without_candidate.troskel_estimate, null)
    assert.equal(contract.stage_without_candidate.troskel_estimate_reason, 'no_candidate')
    assert.equal(contract.stage_sync_failed.troskel_estimate_reason, 'sync_failed')
    assert.equal(typeof contract.stage_sync_failed.sync_error, 'string')
    assert.equal(contract.stage_with_moved_troskel.troskel_estimate.likely_changed, true)
    assert.equal(contract.stage_with_estimate.troskel_estimate.likely_changed, false)

    // The claim in this test's name, checked rather than asserted by example:
    // every reason `estimateTroskel` and `stageKommun` can emit is in the
    // fixture, so a fourth one cannot appear without landing here first.
    assert.deepEqual(
      new Set(
        [
          contract.stage_without_estimate,
          contract.stage_without_candidate,
          contract.stage_sync_failed,
        ].map((body) => body.troskel_estimate_reason),
      ),
      new Set(['no_history', 'no_candidate', 'sync_failed']),
    )
  })

  it('covers every refusal the confirm form has to branch on', async () => {
    const contract = await buildContract()

    assert.deepEqual(Object.keys(contract.confirm_refusals), [
      'not_staged',
      'expired_discarded',
      'expired_reverted',
      'no_mirror',
      'troskel_missing',
      'troskel_invalid',
    ])
    for (const [reason, refusal] of Object.entries(contract.confirm_refusals)) {
      assert.equal(refusal.body.reason, reason, 'each refusal names itself')
      assert.equal(typeof refusal.body.error, 'string')
    }
    // Reverted and discarded are one status and two opposite outcomes: the
    // first Kommun is Ansluten with its Förslag, the second is gone. The page
    // cannot say which unless the wire does.
    assert.equal(contract.confirm_refusals.expired_reverted.status, 409)
    assert.equal(contract.confirm_refusals.expired_discarded.status, 409)
    assert.notEqual(
      contract.confirm_refusals.expired_reverted.body.error,
      contract.confirm_refusals.expired_discarded.body.error,
    )
    assert.equal(contract.confirm_refusals.troskel_missing.status, 400)
    assert.equal(contract.confirm_refusals.troskel_invalid.status, 400)
  })

  it('pins an Ämnesannotering card that carries nothing but the id, the title and the text', async () => {
    const contract = await buildContract()
    const bodies = [
      contract.amne_annotation_next,
      contract.amne_annotation_after_answer,
      contract.amne_annotation_after_undo,
    ]

    for (const body of bodies) {
      assert.deepEqual(Object.keys(body), ['card', 'labels', 'progress'])
      assert.deepEqual(Object.keys(body.card), ['proposal_id', 'title', 'text'])
      const wire = JSON.stringify(body)
      for (const leak of ['municipality_safe_name', 'matter_id', 'concerns', 'amne', 'goteborg']) {
        assert.equal(wire.includes(leak), false, `${leak} reached the wire`)
      }
    }
    assert.equal(contract.amne_annotation_empty.card, null)
    assert.equal(contract.amne_annotation_next.labels.length, 10)
    // Undo serves the answered Förslag again.
    assert.deepEqual(contract.amne_annotation_after_undo.card, contract.amne_annotation_next.card)
  })

  it('pins the decision workspace, its preview, its save and the flagged list (Phase B)', async () => {
    const contract = await buildContract()
    const LABEL_KEYS = [
      'raw_decision',
      'forslag',
      'reached_troskel',
      'median_votes',
      'example_titles',
      'standardized_decision',
      'utfall',
      'needs_new_value_note',
    ]

    // One shape for the workspace, whichever request produced it.
    for (const body of [
      contract.decision_workspace,
      contract.decision_workspace_after_save,
      contract.decision_workspace_after_upsert,
    ]) {
      assert.deepEqual(Object.keys(body), ['kommun', 'labels'])
      assert.deepEqual(Object.keys(body.kommun), [
        'safe_name',
        'proper_name',
        'troskel',
        'troskel_manually_verified',
      ])
      for (const label of body.labels) assert.deepEqual(Object.keys(label), LABEL_KEYS)
    }
    const labels = contract.decision_workspace.labels
    assert.ok(labels.some((l) => l.standardized_decision === null), 'an unmapped label')
    assert.ok(labels.some((l) => l.standardized_decision !== null && l.utfall === null), 'a mapping with no Utfall')
    assert.ok(labels.some((l) => typeof l.utfall === 'string'), 'a mapping with one')
    assert.ok(labels.some((l) => typeof l.needs_new_value_note === 'string'), 'a flagged label')
    assert.ok(labels.some((l) => l.needs_new_value_note === null), 'an unflagged one')
    assert.ok(labels.some((l) => l.median_votes === null), 'a label with no votes to take a median of')

    assert.deepEqual(Object.keys(contract.decision_preview), [
      'changing_label',
      'becoming_hidden',
      'becoming_visible',
      'aktiva_affected',
    ])
    assert.ok(contract.decision_preview.becoming_hidden > 0, 'a preview that hides Förslag')

    assert.deepEqual(Object.keys(contract.decision_mappings_flagged), ['flagged'])
    assert.ok(contract.decision_mappings_flagged.flagged.length > 0)
    for (const row of contract.decision_mappings_flagged.flagged) {
      assert.deepEqual(Object.keys(row), [
        'municipality_safe_name',
        'proper_name',
        'raw_decision',
        'standardized_decision',
        'utfall',
        'needs_new_value_note',
      ])
    }

    for (const refusal of [contract.decision_mapping_refused, contract.decision_drafts_refused]) {
      assert.equal(refusal.status, 400)
      assert.deepEqual(Object.keys(refusal.body), ['error'])
    }
  })
})

describe('the Förslagstyp payload contract', () => {
  it('pins a card with nothing but the id, the title and the text, and the four Förslagstyper in key order', async () => {
    const contract = await buildContract()
    const bodies = [
      contract.forslagstyp_annotation_next,
      contract.forslagstyp_annotation_after_answer,
      contract.forslagstyp_annotation_after_undo,
    ]

    for (const body of bodies) {
      assert.deepEqual(Object.keys(body), ['card', 'labels', 'progress'])
      assert.deepEqual(Object.keys(body.card), ['proposal_id', 'title', 'text'])
      assert.deepEqual(body.labels, ['E-förslag', 'Synpunkt', 'Felanmälan', 'Fråga'])
      const wire = JSON.stringify(body)
      for (const leak of [
        'municipality_safe_name',
        'matter_id',
        'concerns',
        'raw_decision',
        'standardized_decision',
        'utfall',
        'goteborg',
        'Hanteras som',
        'Beslut fattat',
        'Genomförs delvis',
      ]) {
        assert.equal(wire.includes(leak), false, `${leak} reached the wire`)
      }
    }
    assert.equal(contract.forslagstyp_annotation_empty.card, null)
    assert.deepEqual(
      contract.forslagstyp_annotation_after_undo.card,
      contract.forslagstyp_annotation_next.card,
    )
  })
})
