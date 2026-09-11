/**
 * The Förslagstyp queue: the operator says what kind of submission a Förslag
 * really is — an E-förslag, a Synpunkt, a Felanmälan or a Fråga — blind, one
 * card at a time (docs/specs/status-and-utfall/README.md, Phase C; CONTEXT.md,
 * Förslagstyp).
 *
 * It is the Ämnesannotering queue with a different question: the same blind
 * card, re-checks, skip and undo (blindAnnotation.js), in its own fixed order,
 * with its own re-check draw, into its own table. Blind here includes the
 * Status and Utfall: some Kommuner already say "hanteras som en fråga,
 * synpunkt eller felanmälan" in a raw label, and a card that showed it would
 * be collecting the Kommun's answer instead of the operator's.
 *
 * It has no visitor effect. Nothing reads the answers but later analysis;
 * whether a Synpunkt or a Felanmälan is hidden, badged or filtered is a
 * product decision that waits for them.
 */

import {
  createBlindAnnotationQueue,
  createMemoryAnnotationStore,
  stateDrawFor,
} from './blindAnnotation.js'

/**
 * Fixed forever, and not the Ämne queue's: the two queues walk the Förslag in
 * unrelated orders, so one does not prime the other.
 */
export const FORSLAGSTYP_QUEUE_SEED = 'forslagstyp-v1'

/**
 * The Förslagstyp queue's re-check draw (see `stateDrawFor`): keyed on its own
 * seed, so its re-checks do not fall on the same answer counts as the Ämne
 * queue's.
 */
export const forslagstypStateDraw = stateDrawFor(FORSLAGSTYP_QUEUE_SEED)

/**
 * The four Förslagstyper, in the order the card offers them and keys 1–4
 * pick them. A fixed list, not a table: the migration CHECK-constrains the
 * column to exactly these.
 */
export const FORSLAGSTYP_LABELS = Object.freeze(['E-förslag', 'Synpunkt', 'Felanmälan', 'Fråga'])

const queue = createBlindAnnotationQueue({
  seed: FORSLAGSTYP_QUEUE_SEED,
  labels: async () => [...FORSLAGSTYP_LABELS],
  labelRefusal: 'label must be one of E-förslag, Synpunkt, Felanmälan or Fråga',
})

export const getNextForslagstypAnnotation = queue.next
export const submitForslagstypAnnotation = queue.submit
export const undoForslagstypAnnotation = queue.undo

/**
 * Test double for the Förslagstyp store. `proposals` stands for
 * `proposals_public`; there is no vocabulary table to stand for.
 *
 * @param {{ proposals?: Array<Record<string, any>>, answers?: Array<Record<string, any>> }} [seed]
 */
export function createMemoryForslagstypAnnotationStore({ proposals = [], answers = [] } = {}) {
  return createMemoryAnnotationStore({ proposals, answers })
}
