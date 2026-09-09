/**
 * SQL for the admin-sync write path.
 *
 * PostgREST used to decide which columns existed; now this module does, and
 * it decides in ADR 0008's terms. The sync may write source-owned columns
 * (what the Kommun published) and the one ingest-owned column, `rostlank`.
 * It may not write anything derived — those live in `proposal_enrichment`
 * precisely so a re-ingest cannot damage them — and it cannot write
 * `standardized_decision` or `progress_num`, which the new schema does not
 * have (ADR 0009).
 *
 * Anything else in the payload is dropped rather than rejected: the Python
 * ETL is being cut over in parallel and may still send derived columns for a
 * while, and dropping them is what ADR 0008 asks for either way.
 */

/** Source-owned and ingest-owned columns of `proposals`, in schema order. */
export const PROPOSAL_WRITE_COLUMNS = Object.freeze([
  'title',
  'description',
  'summary',
  'concerns',
  'send_to',
  'end_date',
  'votes',
  'raw_decision',
  'voting_active',
  'files',
  'rostlank',
])

/** Columns of `proposals` that need JSON, not pg's array encoding. */
const JSONB_COLUMNS = new Set(['files'])

/** The enrichment columns this API writes. Delisting is a timestamp now. */
export const ENRICHMENT_PATCH_COLUMNS = Object.freeze([
  'delisted_at',
  'last_seen_in_active_feed_at',
])

const PROPOSAL_WRITE_SET = new Set(PROPOSAL_WRITE_COLUMNS)
const ENRICHMENT_PATCH_SET = new Set(ENRICHMENT_PATCH_COLUMNS)

/** @param {string} column @param {unknown} value */
function encode(column, value) {
  return JSONB_COLUMNS.has(column) && value != null ? JSON.stringify(value) : value
}

/**
 * One multi-row upsert on `(municipality_safe_name, matter_id)`.
 *
 * Every row in a batch must carry the same writable columns. A row that is
 * missing one would otherwise have to be padded with NULL, which is the
 * PostgREST behaviour `adminSync` groups rows to avoid — it wipes a column
 * the Kommun still publishes. `adminSync` does that grouping; this throws if
 * it ever stops.
 *
 * @param {string} municipalitySafeName
 * @param {Array<Record<string, unknown>>} rows
 * @returns {{ text: string, values: unknown[] } | null} null for an empty batch
 */
export function buildProposalsUpsert(municipalitySafeName, rows) {
  if (rows.length === 0) return null

  const columns = PROPOSAL_WRITE_COLUMNS.filter((column) =>
    rows.some((row) => column in row),
  )
  for (const row of rows) {
    if (row.matter_id == null || String(row.matter_id) === '') {
      throw new Error('Every synced row needs a matter_id')
    }
    for (const column of columns) {
      if (!(column in row)) {
        throw new Error(
          `Rows upserted together must carry the same columns; "${column}" is missing`,
        )
      }
    }
  }

  // The Kommun goes in first and is $1 for every tuple, so each placeholder
  // is simply the value's own position. Pushing it afterwards would make the
  // arithmetic below encode a shift that had not happened yet.
  const values = [municipalitySafeName]
  const tuples = rows.map((row) => {
    const placeholders = ['$1']
    const tupleValues = [
      String(row.matter_id),
      ...columns.map((column) => encode(column, row[column])),
    ]
    for (const value of tupleValues) {
      values.push(value)
      placeholders.push(`$${values.length}`)
    }
    return `(${placeholders.join(', ')})`
  })

  const assignments = columns.map((column) => `${column} = EXCLUDED.${column}`)
  // A key-only payload still has to come back through RETURNING so the
  // upserted count matches what the caller sent.
  const doUpdate =
    assignments.length > 0
      ? assignments.join(', ')
      : 'matter_id = EXCLUDED.matter_id'

  const text = `
    INSERT INTO proposals (municipality_safe_name, matter_id${columns.map((c) => `, ${c}`).join('')})
    VALUES ${tuples.join(', ')}
    ON CONFLICT (municipality_safe_name, matter_id)
    DO UPDATE SET ${doUpdate}
    RETURNING matter_id
  `

  return { text, values }
}

/**
 * Split a reconcile patch by owning table (ADR 0008). Unknown fields throw
 * rather than being dropped: a patch is built in this repo, not received, so
 * a name that matches neither table is a bug, not input.
 *
 * @param {Record<string, unknown>} fields
 * @returns {{ proposals: Record<string, unknown>, enrichment: Record<string, unknown> }}
 */
export function splitProposalPatch(fields) {
  /** @type {Record<string, unknown>} */
  const proposals = {}
  /** @type {Record<string, unknown>} */
  const enrichment = {}
  for (const [field, value] of Object.entries(fields)) {
    if (PROPOSAL_WRITE_SET.has(field)) {
      proposals[field] = value
    } else if (ENRICHMENT_PATCH_SET.has(field)) {
      enrichment[field] = value
    } else {
      throw new Error(`No table owns the patched field "${field}"`)
    }
  }
  return { proposals, enrichment }
}
