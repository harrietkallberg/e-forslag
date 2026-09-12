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
 *   - no session state: no `SET`, no advisory locks, no session temp tables.
 *
 * Transactions are fine on the pooler, and `withTransaction` uses them.
 * Transaction mode pins one server connection for the length of a
 * transaction, so `BEGIN`/`COMMIT` on a single checked-out client behaves
 * exactly as it would on the direct endpoint; what transaction mode forbids
 * is session state carried *between* transactions, which nothing here wants.
 * Pooling additionally keeps the Neon-side connection count bounded when the
 * daily sync and the ops UI run at once.
 *
 * If a future call site needs session state, give it its own pool on
 * `DATABASE_URL_UNPOOLED` rather than moving this one off the pooler.
 */

import pg from 'pg'
import { registerTimestampParsers } from './pgTimestamp.js'

// Registered before any pool exists, so no query can decode a timestamp into
// a JS Date and quietly reshape the visitor payload. See pgTimestamp.js.
registerTimestampParsers(pg.types)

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

/**
 * A statement run for its effect. Same call as `queryRows`, named for what
 * the caller means, so a write does not read as though rows were wanted.
 * @param {string} text
 * @param {unknown[]} [values]
 */
export async function execute(text, values = []) {
  await query(text, values)
}

/**
 * Run several statements as one transaction on a single client, so a failure
 * part-way leaves nothing behind. The callback gets a `run(text, values)`
 * that goes to that client — using the module-level helpers inside it would
 * check out a *different* connection and escape the transaction.
 *
 * @template T
 * @param {(run: (text: string, values?: unknown[]) => Promise<pg.QueryResult>) => Promise<T>} work
 * @returns {Promise<T>}
 */
export async function withTransaction(work) {
  const client = await getPool().connect()
  let clientIsBroken = false
  try {
    await client.query('BEGIN')
    const result = await work((text, values = []) => client.query(text, values))
    await client.query('COMMIT')
    return result
  } catch (err) {
    try {
      await client.query('ROLLBACK')
    } catch {
      // The connection itself is gone, so the transaction is already undone.
      // Do not hand a client in an unknown state back to the pool.
      clientIsBroken = true
    }
    throw err
  } finally {
    client.release(clientIsBroken)
  }
}

/**
 * `['title = $3', 'votes = $4']` for `SET` clauses, numbered from `start`.
 * Hand-rolled offsets were the one place this file's SQL got fragile.
 * @param {string[]} columns
 * @param {number} start the placeholder number of the first column
 */
export function buildAssignments(columns, start) {
  return columns.map((column, i) => `${column} = $${start + i}`)
}

/**
 * `['$3', '$4']`, numbered from `start`.
 * @param {number} count
 * @param {number} start
 */
export function buildPlaceholders(count, start) {
  return Array.from({ length: count }, (_, i) => `$${start + i}`)
}

/**
 * Run statements in a transaction that is **always rolled back**, on one
 * client, and return what `work` returns.
 *
 * For reads that have to see what a write would do without ever keeping it:
 * the decision preview applies drafts and reads `proposals_public` before and
 * after. The ROLLBACK sits in `finally`, so a statement that fails, or a
 * `work` that throws, is rolled back exactly like one that succeeds — there is
 * no path that commits. As with `withTransaction`, the callback gets a `run`
 * bound to the one client; one transaction on one checked-out client is what
 * PgBouncer's transaction mode serves, so this works on the pooled URL.
 *
 * @template T
 * @param {(run: (text: string, values?: unknown[]) => Promise<pg.QueryResult>) => Promise<T>} work
 * @returns {Promise<T>}
 */
export async function withRollback(work) {
  const client = await getPool().connect()
  let clientIsBroken = false
  try {
    await client.query('BEGIN')
    return await work((text, values = []) => client.query(text, values))
  } finally {
    try {
      await client.query('ROLLBACK')
    } catch {
      // The connection itself is gone, so nothing it held survives. Do not
      // hand a client in an unknown state back to the pool.
      clientIsBroken = true
    }
    client.release(clientIsBroken)
  }
}

/**
 * Close the pool, so a script or test that used it can exit. The API never
 * calls this; its pool lives as long as the process.
 */
export async function endPool() {
  if (!pool) return
  const ending = pool
  pool = null
  await ending.end()
}
