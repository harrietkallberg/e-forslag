/**
 * The one door to Neon (ADR 0007).
 *
 * PostgREST is gone, so every read and write in this API is SQL over
 * `pg`. One process-wide pool, created lazily so `dotenv` in index.js has
 * already run by the time the first request needs a connection.
 *
 * ## Pooled, everywhere
 *
 * `DATABASE_URL` is the **pooled** endpoint (`-pooler`, PgBouncer in
 * transaction mode) and every call site in this API uses it. That is the
 * Neon recommendation for ordinary application query traffic, and nothing
 * here needs the direct endpoint:
 *
 *   - no schema migrations (those run from `backend/migrations/neon` against
 *     `DATABASE_URL_UNPOOLED`, outside the API),
 *   - no `pg_dump` / `pg_restore`, no logical replication, no LISTEN/NOTIFY,
 *   - no session state: no `SET`, no advisory locks, no session temp tables,
 *   - no multi-statement transaction that has to span requests.
 *
 * The heaviest call site is admin-sync, which issues a bulk upsert and a run
 * of single-row patches. Those are independent statements, each complete in
 * itself; transaction-mode pooling handles them exactly as the direct
 * endpoint would. Pooling additionally keeps the Neon-side connection count
 * bounded when the daily sync and the ops UI run at once.
 *
 * If a future call site needs session state, give it its own pool on
 * `DATABASE_URL_UNPOOLED` rather than moving this one off the pooler.
 */

import pg from 'pg'

/** @type {pg.Pool | null} */
let pool = null

/**
 * Lazily built so the module can be imported before dotenv has run.
 * @returns {pg.Pool}
 */
function getPool() {
  if (pool) return pool
  const connectionString = process.env.DATABASE_URL
  if (!connectionString) {
    throw new Error(
      'Missing DATABASE_URL. Set it in .env.local (repo root) or backend/.env.local.',
    )
  }
  pool = new pg.Pool({ connectionString })
  // Neon suspends an idle compute, which drops idle pooled clients. That
  // error arrives on the pool, not on any request, and an unhandled 'error'
  // event takes the process down. Log it and let pg discard the client.
  pool.on('error', (err) => {
    console.error('Idle Postgres client error:', err.message)
  })
  return pool
}

/**
 * @param {string} text
 * @param {unknown[]} [values]
 * @returns {Promise<pg.QueryResult>}
 */
function query(text, values = []) {
  return getPool().query(text, values)
}

/**
 * @param {string} text
 * @param {unknown[]} [values]
 * @returns {Promise<Record<string, any>[]>}
 */
export async function queryRows(text, values = []) {
  const result = await query(text, values)
  return result.rows
}

/**
 * Zero or one row. Mirrors what `.maybeSingle()` gave us on PostgREST.
 * @param {string} text
 * @param {unknown[]} [values]
 * @returns {Promise<Record<string, any> | null>}
 */
export async function maybeOne(text, values = []) {
  const result = await query(text, values)
  if (result.rows.length > 1) {
    throw new Error('Expected at most one row')
  }
  return result.rows[0] ?? null
}

/**
 * Exactly one row, or an error. Mirrors `.single()` on PostgREST, so a write
 * that matched nothing still surfaces as a failure rather than a silent null.
 * @param {string} text
 * @param {unknown[]} [values]
 * @returns {Promise<Record<string, any>>}
 */
export async function one(text, values = []) {
  const result = await query(text, values)
  if (result.rows.length !== 1) {
    throw new Error(`Expected exactly one row, got ${result.rows.length}`)
  }
  return result.rows[0]
}
