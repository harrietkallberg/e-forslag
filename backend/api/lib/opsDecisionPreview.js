/**
 * Granska: what a set of drafts would do to one Kommun's Förslag, before
 * anything is saved (Phase B of docs/specs/status-and-utfall/README.md).
 *
 * The answer comes from the database, not from a copy of its rule. ADR 0009
 * puts the rule in `proposals_public`: Status and Utfall are a join onto
 * `decision_mappings`, delisting beats the mapping, an open Förslag with no
 * label is Röstning pågår (ADR 0011), and a Förslag whose label nobody has
 * mapped is hidden. The store applies the drafts with the very statement
 * Spara uses, inside a transaction that is always rolled back, and reads the
 * view before and after (`opsDecisionStore.previewDrafts`). This module only
 * compares the two readings, so when the view's rule changes, the preview
 * changes with it.
 */

import { readCheckedDrafts } from './opsDecisionMappings.js'
import { authorizeOps } from './opsMunicipalities.js'

/** Aktivt förslag is exactly Status Röstning pågår (ADR 0005). */
const ROSTNING_PAGAR = 'Röstning pågår'

/**
 * The difference between two readings of the view, one row per Förslag:
 * `{ id, standardized_decision, utfall, visible }`, where a Förslag the view
 * leaves out has `visible: false` and no Status.
 *
 *   - `changing_label`: Förslag a visitor would see change — visible before or
 *     after, with a different Status or Utfall. A remap between the two hidden
 *     Statusar shows nothing either way (ADR 0015), so it is not counted;
 *   - `becoming_hidden` / `becoming_visible`: those that leave or reach
 *     visitor surfaces;
 *   - `aktiva_affected`: those among them that are Aktiva now or would be
 *     after. No draft can target Röstning pågår, so in practice these are
 *     Aktiva that stop being Aktiva.
 *
 * A draft that only flags a label changes nothing here.
 */
function countChanges(before, after) {
  const was = new Map(before.map((row) => [row.id, row]))
  const counts = {
    changing_label: 0,
    becoming_hidden: 0,
    becoming_visible: 0,
    aktiva_affected: 0,
  }
  for (const now of after) {
    const then = was.get(now.id)
    if (!then) continue
    if (!then.visible && !now.visible) continue
    const sameLabel =
      then.visible === now.visible &&
      then.standardized_decision === now.standardized_decision &&
      then.utfall === now.utfall
    if (sameLabel) continue
    counts.changing_label += 1
    if (then.visible && !now.visible) counts.becoming_hidden += 1
    if (!then.visible && now.visible) counts.becoming_visible += 1
    if (then.standardized_decision === ROSTNING_PAGAR || now.standardized_decision === ROSTNING_PAGAR) {
      counts.aktiva_affected += 1
    }
  }
  return counts
}

/**
 * Granska: the drafts are checked exactly as Spara checks them, then handed to
 * the store, which answers from the database without committing anything.
 *
 * @param {{
 *   adminSecret: string | null | undefined,
 *   store: import('./opsDecisionMappings.js').OpsDecisionReadStore & {
 *     previewDrafts(municipalitySafeName: string, drafts: object[]): Promise<{ before: object[], after: object[] }>,
 *   },
 *   limiter?: { isLimited(clientKey: string): boolean, recordFailure(clientKey: string): void },
 * }} deps
 * @param {{
 *   providedSecret: string | null | undefined,
 *   clientKey?: string,
 *   municipalitySafeName: string,
 *   drafts: unknown,
 * }} input
 */
export async function previewOpsDecisionDrafts(
  deps,
  { providedSecret, clientKey, municipalitySafeName, drafts },
) {
  const denied = authorizeOps(deps, { providedSecret, clientKey })
  if (denied) return denied

  const read = await readCheckedDrafts(deps.store, municipalitySafeName, drafts)
  if (read.refused) return read.refused
  const { before, after } = await deps.store.previewDrafts(municipalitySafeName, read.checked)
  return { status: 200, body: countChanges(before, after) }
}
