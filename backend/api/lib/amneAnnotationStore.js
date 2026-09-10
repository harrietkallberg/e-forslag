/**
 * The Ämnesannotering store: SQL only, no decisions (those are in
 * amneAnnotations.js, whose memory store has this exact surface).
 *
 * Förslag are read from `proposals_public` and nowhere else. The queue is
 * "every visible Förslag", and a Förslag the visitor surfaces hide — an
 * unmapped raw label, a Status ADR 0005 forbids showing — has no settled text
 * to judge, so it is not in it.
 *
 * The card columns are selected by name, and the three Förslag reads never
 * select `concerns` or `amne`. The card builder picks its fields by name too;
 * this is the second of two locks, not the only one.
 *
 * There is no way to write a Förslag or its Ämne from here. An annotation
 * never sets an Ämne (CONTEXT.md, Ämnesannotering).
 */

import { execute, maybeOne, one, queryRows } from './db.js'

const PROPOSAL_COLUMNS = 'p.id, p.municipality_safe_name, p.matter_id, p.title, p.description, p.summary'

export function createAmneAnnotationStore() {
  return {
    async listLabels() {
      const rows = await queryRows('SELECT label FROM amnen')
      return rows.map((row) => row.label)
    },

    /** Answers, not Förslag: a re-check adds one like any other answer. */
    async countAnswers() {
      return one(
        `SELECT count(*) FILTER (WHERE outcome = 'labelled')::int AS labelled,
                count(*) FILTER (WHERE outcome = 'skipped')::int  AS skipped
           FROM amne_annotations`,
      )
    },

    /**
     * The first visible Förslag in the fixed order with no answer at all.
     * A skip is an answer, so a skipped Förslag does not come back.
     * @param {string} seed
     */
    async nextUnannotated(seed) {
      return maybeOne(
        `SELECT ${PROPOSAL_COLUMNS}
           FROM proposals_public p
          WHERE NOT EXISTS (
                  SELECT 1 FROM amne_annotations a
                   WHERE a.municipality_safe_name = p.municipality_safe_name
                     AND a.matter_id = p.matter_id)
          ORDER BY md5($1 || p.municipality_safe_name || ':' || p.matter_id)
          LIMIT 1`,
        [seed],
      )
    },

    /**
     * Every answer, oldest first, reduced to what re-check eligibility needs.
     * A Förslag no longer visible keeps its place in the count with a null id:
     * it was still an answer the operator gave.
     */
    async answerHistory() {
      return queryRows(
        `SELECT p.id AS proposal_id, a.outcome
           FROM amne_annotations a
           LEFT JOIN proposals_public p
             ON p.municipality_safe_name = a.municipality_safe_name
            AND p.matter_id = a.matter_id
          ORDER BY a.id`,
      )
    },

    /** @param {string} id a proposals.id, already checked to be a UUID */
    async findVisibleProposalById(id) {
      return maybeOne(`SELECT ${PROPOSAL_COLUMNS} FROM proposals_public p WHERE p.id = $1`, [id])
    },

    async findVisibleProposalByKey(municipalitySafeName, matterId) {
      return maybeOne(
        `SELECT ${PROPOSAL_COLUMNS}
           FROM proposals_public p
          WHERE p.municipality_safe_name = $1 AND p.matter_id = $2`,
        [municipalitySafeName, matterId],
      )
    },

    async hasLabelledAnswer(municipalitySafeName, matterId) {
      const row = await one(
        `SELECT EXISTS (
                  SELECT 1 FROM amne_annotations
                   WHERE municipality_safe_name = $1
                     AND matter_id = $2
                     AND outcome = 'labelled') AS found`,
        [municipalitySafeName, matterId],
      )
      return row.found
    },

    /** @param {Record<string, any>} row */
    async insertAnswer(row) {
      await execute(
        `INSERT INTO amne_annotations
           (municipality_safe_name, matter_id, outcome, label, unsure, note,
            is_recheck, shown_title, shown_text)
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)`,
        [
          row.municipality_safe_name,
          row.matter_id,
          row.outcome,
          row.label,
          row.unsure,
          row.note,
          row.is_recheck,
          row.shown_title,
          row.shown_text,
        ],
      )
    },

    /** The single most recent answer, by id. Nothing else is touched. */
    async deleteLatestAnswer() {
      return maybeOne(
        `DELETE FROM amne_annotations
          WHERE id = (SELECT max(id) FROM amne_annotations)
          RETURNING municipality_safe_name, matter_id`,
      )
    },
  }
}
