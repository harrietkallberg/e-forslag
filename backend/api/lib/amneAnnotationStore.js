/**
 * The Ämnesannotering store: SQL only, no decisions (those are in
 * amneAnnotations.js, whose memory store has this exact surface).
 *
 * Everything but the vocabulary is the shared annotation-table store
 * (blindAnnotationStore.js) over `amne_annotations`; the vocabulary is the
 * `amnen` table.
 *
 * There is no way to write a Förslag or its Ämne from here. An annotation
 * never sets an Ämne (CONTEXT.md, Ämnesannotering).
 */

import { queryRows } from './db.js'
import { createAnnotationTableStore } from './blindAnnotationStore.js'

export function createAmneAnnotationStore() {
  return {
    ...createAnnotationTableStore('amne_annotations'),

    async listLabels() {
      const rows = await queryRows('SELECT label FROM amnen')
      return rows.map((row) => row.label)
    },
  }
}
