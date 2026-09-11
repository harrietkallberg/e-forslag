/**
 * The Förslagstyp annotation store: SQL only, no decisions (those are in
 * forslagstypAnnotations.js, whose memory store has this exact surface).
 *
 * It is the shared annotation-table store (blindAnnotationStore.js) over
 * `forslagstyp_annotations`. There is no vocabulary to read: the four
 * Förslagstyper are a fixed list in the lib, and the migration's CHECK holds
 * the column to the same four.
 *
 * There is no way to write a Förslag from here. A Förslagstyp annotation has
 * no visitor effect (CONTEXT.md, Förslagstyp).
 */

import { createAnnotationTableStore } from './blindAnnotationStore.js'

export function createForslagstypAnnotationStore() {
  return createAnnotationTableStore('forslagstyp_annotations')
}
