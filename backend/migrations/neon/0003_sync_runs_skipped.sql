-- What the run did *not* fetch, and why that needs its own column.
--
-- ADR 0013 lets the sync skip the detail page of an Avslutat förslag the list
-- feed says cannot have changed. The saving is large — nationally most of a
-- ~64-minute sleep budget — but it is invisible in every other column: a run
-- that skipped 200 detail pages and a run that fetched all 200 and found them
-- unchanged write the same `proposals` rows and the same `rows_upserted`.
-- They differ only in wall-clock time, which nothing here records.
--
-- So the count is stored rather than inferred. It answers two questions a
-- stopwatch cannot: whether the skip is still applying at all (a Kommun whose
-- `skipped` falls to 0 has started editing its archive, or its feed has begun
-- moving `title`/`end_date` on rows that did not change), and how much of a
-- given run's duration was work rather than rate limiting.
--
-- NOT NULL DEFAULT 0 is the honest value for the runs already in the table:
-- before this migration no run could skip anything, so 0 is what they did,
-- not a placeholder for what nobody recorded.

ALTER TABLE sync_runs
  ADD COLUMN skipped INTEGER NOT NULL DEFAULT 0;

COMMENT ON COLUMN sync_runs.skipped IS
  'Förslag carried through this run without a detail-page fetch (ADR 0013). '
  'Always 0 for Göteborg, which serves one unified feed and has no per-Förslag '
  'detail page to skip, and 0 for any run made with --full.';
