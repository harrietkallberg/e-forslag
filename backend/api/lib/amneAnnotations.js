/**
 * Ämnesannotering: the operator labels Förslag blind, one card at a time
 * (docs/specs/amne-redesign/phase-0-annotation-page.md).
 *
 * The queue itself — blind card, fixed order, re-checks, undo — is
 * blindAnnotation.js, shared with the Förslagstyp queue. What is Ämne's own is
 * here: its seed, and its vocabulary, read from `amnen`.
 *
 * Nothing here writes a Förslag or its Ämne. An annotation never sets an Ämne
 * (CONTEXT.md, Ämnesannotering).
 */

import {
  createBlindAnnotationQueue,
  createMemoryAnnotationStore,
  queueKey as blindQueueKey,
  stateDrawFor,
} from './blindAnnotation.js'

export {
  ANNOTATION_OUTCOMES,
  OPENING_TEXT_MAX_CHARS,
  RECHECK_MIN_ANSWERS_AGO,
  RECHECK_RATE,
  openingText,
  recheckCandidates,
  toAnnotationCard,
} from './blindAnnotation.js'

/**
 * Fixed forever: changing it reshuffles the queue under an operator who is
 * halfway through it. New Förslag still slot in at random positions, because
 * their key is as random as everyone else's.
 */
export const QUEUE_SEED = 'amnesannotering-v1'

/** The Ämne queue's re-check draw (see `stateDrawFor`). */
export const stateDraw = stateDrawFor(QUEUE_SEED)

/** The Ämne queue's sort key, as Postgres computes it. */
export function queueKey(municipalitySafeName, matterId, seed = QUEUE_SEED) {
  return blindQueueKey(municipalitySafeName, matterId, seed)
}

/**
 * The Ämne vocabulary's 10 labels in one fixed order, which is also the order
 * of keys 1–9, 0. Övrigt/Annat is among them as an answer ("fits nowhere"),
 * not as an Ämne (CONTEXT.md).
 */
export function orderLabels(labels) {
  return [...labels].sort((a, b) => a.localeCompare(b, 'sv'))
}

const queue = createBlindAnnotationQueue({
  seed: QUEUE_SEED,
  readLabels: async (store) => orderLabels(await store.listLabels()),
  labelRefusal: 'label must be one of amnen',
})

export const getNextAmneAnnotation = queue.next
export const submitAmneAnnotation = queue.submit
export const undoAmneAnnotation = queue.undo

/** Test double for the Ämne store: the shared memory store, `labels` standing for `amnen`. */
export const createMemoryAmneAnnotationStore = createMemoryAnnotationStore
