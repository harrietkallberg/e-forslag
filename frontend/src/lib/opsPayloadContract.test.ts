import { describe, expect, it } from 'vitest'
import contract from '../../../contracts/ops-payload.generated.json'
import {
  AVSLUTADE_MAPPING_TARGETS,
  CONFIRM_REFUSAL_REASONS,
  TROSKEL_ESTIMATE_REASONS,
  UTFALL_TARGETS,
  type AmneAnnotationState,
  type ConnectKommunResult,
  type ForslagstypAnnotationState,
  type OpsDecisionWorkspace,
  type OpsMunicipality,
  type TroskelEstimateReason,
} from './adminApi'

/**
 * The frontend half of the ops payload contract (ADR 0012).
 *
 * `contracts/ops-payload.generated.json` is written by
 * `backend/api/lib/opsPayloadContract.test.js` from the real payload builders.
 * Here the load-bearing assertions are the type annotations: `tsc -b` fails if
 * `OpsMunicipality` or `ConnectKommunResult` cannot accept a body the backend
 * actually sends — the failure that ran unnoticed through the whole Neon
 * migration, because the frontend's types were consistent with themselves and
 * its tests mocked the API.
 *
 * The runtime expectations cover what a structural check cannot: an optional
 * field is accepted whether or not it is there, so `sync_error` and
 * `has_unmapped_decisions` are checked for by name.
 */

/**
 * A JSON module types every string as `string`, so the reason has to be put
 * back into its union by hand. The parameter type is what does the work — a
 * field the backend stopped sending fails to typecheck here — and the runtime
 * check catches a fourth reason the frontend has no branch for.
 */
function connectResult(
  body: Omit<ConnectKommunResult, 'troskel_estimate_reason'> & {
    troskel_estimate_reason: string | null
  },
): ConnectKommunResult {
  const reason = body.troskel_estimate_reason
  if (reason !== null && !TROSKEL_ESTIMATE_REASONS.includes(reason as TroskelEstimateReason)) {
    throw new Error(`Okänd troskel_estimate_reason: ${reason}`)
  }
  return { ...body, troskel_estimate_reason: reason as TroskelEstimateReason | null }
}

describe('the ops payload contract', () => {
  it('types the kommun list the backend sends', () => {
    const ansluten: OpsMunicipality = contract.list_ansluten
    const staged: OpsMunicipality = contract.list_staged

    expect(ansluten.in_system).toBe(true)
    expect(staged.in_system).toBe(false)
    // The list is the only surface staging is visible on, and CONTEXT.md
    // requires it to be shown there with its age.
    expect(staged.staged_at).not.toBeNull()
    expect(typeof staged.staging_age_hours).toBe('number')
    expect(typeof staged.staging_expires_at).toBe('string')
    // Optional in the type, always sent by the list route.
    expect(contract.list_ansluten).toHaveProperty('has_unmapped_decisions')
    expect(contract.list_staged).toHaveProperty('has_unmapped_decisions')
  })

  it('types a staging that produced a Tröskel-estimat', () => {
    const staged = connectResult(contract.stage_with_estimate)

    expect(staged.troskel_estimate_reason).toBeNull()
    expect(staged.troskel_estimate?.troskel).toBeGreaterThan(0)
    expect(staged.troskel_estimate?.confidence).toBeLessThanOrEqual(1)
    expect(staged.troskel_estimate?.likely_changed).toBe(false)
    // Staging never publishes. That is confirm's job alone (ADR 0010).
    expect(staged.in_system).toBe(false)
  })

  it('types a staging whose Kommun probably moved its Tröskel', () => {
    const moved = connectResult(contract.stage_with_moved_troskel)

    expect(moved.troskel_estimate?.likely_changed).toBe(true)
    expect(moved.troskel_estimate?.agreed).toBeLessThan(moved.troskel_estimate!.considered)
  })

  it('types a staging with no estimate behind it', () => {
    const noEstimate = connectResult(contract.stage_without_estimate)

    expect(noEstimate.troskel_estimate).toBeNull()
    expect(noEstimate.troskel_estimate_reason).toBe('no_history')
  })

  it('types a staging whose history yielded no candidate Tröskel', () => {
    const noCandidate = connectResult(contract.stage_without_candidate)

    expect(noCandidate.troskel_estimate).toBeNull()
    expect(noCandidate.troskel_estimate_reason).toBe('no_candidate')
    // Not an error state: the operator types the number and confirms.
    expect(noCandidate.staged_synced_at).not.toBeNull()
  })

  it('types a staging whose sync failed', () => {
    const failed = connectResult(contract.stage_sync_failed)

    expect(failed.troskel_estimate_reason).toBe('sync_failed')
    expect(contract.stage_sync_failed).toHaveProperty('sync_error')
    expect(failed.sync_error).toBeTruthy()
    // No mirror behind the staging, so confirm would 409 — the page must not
    // offer it.
    expect(failed.staged_synced_at).toBeNull()
  })

  it('has a branch for every refusal the confirm route can send', () => {
    // The page renders one Swedish state per reason, so a reason the backend
    // adds or renames has to redden here rather than reach an operator as
    // English prose. `CONFIRM_REFUSAL_REASONS` is the frontend's list; the
    // fixture's keys are the backend's.
    expect([...CONFIRM_REFUSAL_REASONS].sort()).toEqual(
      Object.keys(contract.confirm_refusals).sort(),
    )
    for (const [reason, refusal] of Object.entries(contract.confirm_refusals)) {
      expect(refusal.body.reason).toBe(reason)
      expect([400, 409]).toContain(refusal.status)
    }
    // The two endings of an expired staging are opposite outcomes and arrive
    // under one status, so only the name tells them apart.
    expect(contract.confirm_refusals.expired_reverted.status).toBe(
      contract.confirm_refusals.expired_discarded.status,
    )
  })

  it('types a confirmed Kommun', () => {
    // Confirm answers with the row alone: no estimate, because nobody
    // estimated anything on this request.
    const confirmed: OpsMunicipality = contract.confirm_ansluten

    expect(confirmed.in_system).toBe(true)
    expect(confirmed.voting_threshold_manually_verified).toBe(true)
    // Confirming ends the staging, so its clock is gone from the row.
    expect(confirmed.staged_at).toBeNull()
  })
})

describe('the Ämnesannotering payload contract', () => {
  it('types every annotation response the backend sends', () => {
    const next: AmneAnnotationState = contract.amne_annotation_next
    const afterAnswer: AmneAnnotationState = contract.amne_annotation_after_answer
    const afterUndo: AmneAnnotationState = contract.amne_annotation_after_undo
    const empty: AmneAnnotationState = contract.amne_annotation_empty

    expect(next.labels).toHaveLength(10)
    expect(afterAnswer.progress.labelled).toBe(1)
    // Undo serves the answered Förslag again.
    expect(afterUndo.card).toEqual(next.card)
    expect(empty.card).toBeNull()
  })

  it('carries a card with nothing but the id, the title and the text', () => {
    // The operator labels blind. A field the backend adds to the card — the
    // Kommun, Göteborg's label, the current Ämne — has to redden here, not
    // quietly arrive in the operator's network tab.
    for (const body of [
      contract.amne_annotation_next,
      contract.amne_annotation_after_answer,
      contract.amne_annotation_after_undo,
    ]) {
      expect(Object.keys(body.card)).toEqual(['proposal_id', 'title', 'text'])
    }
  })
})

describe('the Förslagstyp payload contract', () => {
  it('types every Förslagstyp response the backend sends', () => {
    const next: ForslagstypAnnotationState = contract.forslagstyp_annotation_next
    const afterAnswer: ForslagstypAnnotationState = contract.forslagstyp_annotation_after_answer
    const afterUndo: ForslagstypAnnotationState = contract.forslagstyp_annotation_after_undo
    const empty: ForslagstypAnnotationState = contract.forslagstyp_annotation_empty

    // The page's keys 1–4 follow the server's order, so the order is the contract.
    expect(next.labels).toEqual(['E-förslag', 'Synpunkt', 'Felanmälan', 'Fråga'])
    expect(afterAnswer.progress.labelled).toBe(1)
    expect(afterUndo.card).toEqual(next.card)
    expect(empty.card).toBeNull()
  })

  it('carries a card with nothing but the id, the title and the text', () => {
    // No Kommun, and no Status or Utfall: a raw label can say "hanteras som en
    // fråga", and a card that showed it would be collecting the Kommun's answer.
    for (const body of [
      contract.forslagstyp_annotation_next,
      contract.forslagstyp_annotation_after_answer,
      contract.forslagstyp_annotation_after_undo,
    ]) {
      expect(Object.keys(body.card)).toEqual(['proposal_id', 'title', 'text'])
    }
  })
})

describe('the decision workspace payload contract (ADR 0015)', () => {
  it('types every workspace body the backend sends', () => {
    const workspace: OpsDecisionWorkspace = contract.decision_workspace
    const afterSave: OpsDecisionWorkspace = contract.decision_workspace_after_save

    for (const body of [workspace, afterSave]) {
      for (const mapping of body.mappings) {
        // Sent on every row, null when the label states no outcome.
        expect(mapping).toHaveProperty('utfall')
        expect<readonly string[]>(AVSLUTADE_MAPPING_TARGETS).toContain(
          mapping.standardized_decision,
        )
        if (mapping.utfall !== null) {
          expect<readonly string[]>(UTFALL_TARGETS).toContain(mapping.utfall)
          expect(mapping.standardized_decision).toBe('Beslut fattat')
        }
      }
    }
    expect(afterSave.mappings.map((mapping) => mapping.utfall)).toContain('Genomförs delvis')
  })

  it('carries the refusal of an Utfall beside the wrong Status as an error string', () => {
    expect(contract.decision_mapping_refused.status).toBe(400)
    expect(typeof contract.decision_mapping_refused.body.error).toBe('string')
  })
})
