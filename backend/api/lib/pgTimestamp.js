/**
 * Keep timestamps looking exactly the way PostgREST sent them.
 *
 * The visitor API contract does not change in this migration, and that
 * includes the string form of every value in it — the frontend is being
 * redesigned separately and has to keep parsing what it parsed yesterday.
 *
 * PostgREST built its response body inside Postgres, so a `timestamptz`
 * reached the frontend as Postgres's own JSON rendering:
 *
 *     2026-01-23T20:29:13.232409+00:00
 *
 * `pg` instead decodes the column into a JS `Date`, which `res.json` then
 * writes as `2026-01-23T20:29:13.232Z` — a different separator, a different
 * zone spelling, and three digits of precision silently dropped, on
 * `end_date` and `updated_at` of every visitor row.
 *
 * Postgres puts the value on the wire as text, one space-separated form
 * short of the JSON one:
 *
 *     2026-01-23 20:29:13.232409+00
 *
 * so the conversion is exact and lossless, which decoding to a Date is not.
 */

const OID_TIMESTAMP = 1114
const OID_TIMESTAMPTZ = 1184

/** Postgres text output for a timestamp → its JSON rendering. */
export function toJsonTimestamp(value) {
  if (value == null) return value
  return (
    value
      // Date and time are space-separated on the wire, `T`-separated in JSON.
      .replace(' ', 'T')
      // Postgres drops the `:00` from a whole-hour offset on the wire but
      // writes the full ±HH:MM in JSON. `infinity` has no offset to expand,
      // and an offset that already carries minutes is left alone. The
      // lookahead tolerates the ` BC` era suffix.
      .replace(/([+-]\d{2})(?=( BC)?$)/, '$1:00')
  )
}

/**
 * `DATE` and `NUMERIC` would need the same treatment — pg gives a Date for
 * the first and a string for the second, where Postgres JSON gives a plain
 * date and an unquoted number. Neither is registered here because the schema
 * has no column of either type; `information_schema` was checked. Add them
 * here, with the same kind of test, if one ever appears.
 *
 * @param {{ setTypeParser(oid: number, parse: (value: string) => unknown): void }} types
 */
export function registerTimestampParsers(types) {
  types.setTypeParser(OID_TIMESTAMP, toJsonTimestamp)
  types.setTypeParser(OID_TIMESTAMPTZ, toJsonTimestamp)
}
