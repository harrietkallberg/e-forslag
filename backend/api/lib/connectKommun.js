/**
 * Staged connect: persist standard-provider feeds, sync one Kommun, flip
 * Ansluten only on success (ADR 0006).
 */

import { deriveStandardProviderFeeds } from './standardProviderFeeds.js'
import { inferVotingThreshold } from './inferVotingThreshold.js'
import { verifyAdminSecret } from './opsMunicipalities.js'
import { canonicalMunicipalitySafeName, GBG_MUNICIPALITY_SAFE_NAME } from './municipalitySafeName.js'

export { GBG_MUNICIPALITY_SAFE_NAME }

export function isStandardProviderKommun(safeName) {
  return canonicalMunicipalitySafeName(safeName) !== GBG_MUNICIPALITY_SAFE_NAME
}

export function createMemoryConnectKommunStore(seed = []) {
  /** @type {Map<string, object>} */
  const rows = new Map(seed.map((row) => [row.safe_name, { ...row }]))
  /** @type {Map<string, object[]>} */
  const archivedByMunicipality = new Map()

  return {
    async findBySafeName(safeName) {
      const row = rows.get(safeName)
      return row ? { ...row } : null
    },
    async updateFeedUrls(safeName, feeds) {
      const row = rows.get(safeName)
      if (!row) return null
      Object.assign(row, feeds)
      return { ...row }
    },
    async setInSystem(safeName, inSystem) {
      const row = rows.get(safeName)
      if (!row) return null
      row.in_system = inSystem
      return { ...row }
    },
    async setVotingThreshold(safeName, threshold, manuallyVerified) {
      const row = rows.get(safeName)
      if (!row) return null
      row.voting_threshold = threshold
      row.voting_threshold_manually_verified = manuallyVerified
      return { ...row }
    },
    async listArchivedProposalsForInference(safeName) {
      return (archivedByMunicipality.get(safeName) ?? []).map((p) => ({ ...p }))
    },
    seedArchivedProposals(safeName, proposals) {
      archivedByMunicipality.set(
        safeName,
        proposals.map((p) => ({ ...p })),
      )
    },
  }
}

function toConnectResponse(row, extras = {}) {
  return {
    municipality_code: row.municipality_code,
    safe_name: row.safe_name,
    proper_name: row.proper_name,
    in_system: row.in_system,
    base_url: row.base_url ?? null,
    active_url: row.active_url ?? null,
    archived_url: row.archived_url ?? null,
    voting_threshold: row.voting_threshold ?? null,
    voting_threshold_manually_verified: row.voting_threshold_manually_verified ?? false,
    ...extras,
  }
}

/**
 * @param {{
 *   adminSecret: string | null | undefined,
 *   store: ReturnType<typeof createMemoryConnectKommunStore>,
 *   sync: { run(safeName: string): Promise<void> },
 * }} deps
 * @param {{
 *   providedSecret: string | null | undefined,
 *   safeName: string,
 *   baseUrl: string,
 *   serviceId: string,
 *   activeFeedPath?: string,
 *   archivedFeedPath?: string,
 *   manualVotingThreshold?: number | null,
 *   votingThresholdManuallyVerified?: boolean,
 * }} input
 */
export async function connectKommun(deps, input) {
  const auth = verifyAdminSecret(deps, input.providedSecret)
  if (!auth.ok) return { status: auth.status, body: auth.body }

  const safeName = String(input.safeName || '').trim()
  const baseUrl = String(input.baseUrl || '').trim()
  const serviceId = String(input.serviceId || '').trim()

  if (!safeName || !baseUrl || !serviceId) {
    return { status: 400, body: { error: 'safe_name, base_url, and service_id are required' } }
  }

  if (!isStandardProviderKommun(safeName)) {
    return { status: 400, body: { error: 'Odd providers are not supported by this form' } }
  }

  const existing = await deps.store.findBySafeName(safeName)
  if (!existing) {
    return { status: 404, body: { error: 'Kommun not found' } }
  }

  let feeds
  try {
    feeds = deriveStandardProviderFeeds(baseUrl, serviceId, {
      activePath: input.activeFeedPath,
      archivedPath: input.archivedFeedPath,
    })
  } catch (err) {
    return {
      status: 400,
      body: { error: err instanceof Error ? err.message : String(err) },
    }
  }
  await deps.store.updateFeedUrls(safeName, feeds)

  try {
    await deps.sync.run(safeName)
  } catch (err) {
    await deps.store.setInSystem(safeName, false)
    const row = await deps.store.findBySafeName(safeName)
    return {
      status: 200,
      body: toConnectResponse(row, {
        sync_error: err instanceof Error ? err.message : String(err),
      }),
    }
  }

  await deps.store.setInSystem(safeName, true)
  let row = await deps.store.findBySafeName(safeName)

  const proposals = await deps.store.listArchivedProposalsForInference(safeName)
  /** @type {Record<string, unknown>} */
  const extras = {}

  const manualThreshold = input.manualVotingThreshold
  const manualVerified = input.votingThresholdManuallyVerified === true
  const hasManualThreshold =
    manualVerified && manualThreshold != null && Number.isFinite(Number(manualThreshold))

  if (hasManualThreshold) {
    await deps.store.setVotingThreshold(safeName, Number(manualThreshold), true)
    row = await deps.store.findBySafeName(safeName)
  }

  if (proposals.length > 0) {
    const inferred = inferVotingThreshold(proposals)
    extras.threshold_inference = inferred.ok ? 'success' : 'fail'

    if (!hasManualThreshold && inferred.ok) {
      await deps.store.setVotingThreshold(safeName, inferred.threshold, false)
      row = await deps.store.findBySafeName(safeName)
      extras.inferred_voting_threshold = inferred.threshold
    }
  }

  return { status: 200, body: toConnectResponse(row, extras) }
}
