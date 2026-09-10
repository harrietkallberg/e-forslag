-- What the run did *not* fetch, and why that needs its own column.
--
-- ADR 0013 lets the sync skip the detail page of an Avslutat förslag the list
-- feed says cannot have changed. The saving is large — a detail page costs a
-- measured ~1.58s, so the national walk is ~203 minutes, and the skip applies
-- to the large majority of the corpus — but it is invisible in every other
-- column: a run that skipped 200 detail pages and a run that fetched all 200
-- and found them unchanged write the same `proposals` rows and the same
-- `rows_upserted`. They differ only in wall-clock time, which nothing here
-- records.
--
-- So the count is stored rather than inferred. It answers two questions a
-- stopwatch cannot: whether the skip is still applying at all — a Kommun whose
-- `skipped` falls to 0 has started editing its archive, or its feed has begun
-- moving `title`/`raw_decision`/`end_date` on rows that did not change — and
-- how much of a run's duration was work rather than round trips.
--
-- It is written on the failed path too. A Kommun that dies after its fetch has
-- already spent, or saved, the whole budget: `skipped = 0` against
-- `skipped = 200` on a failed run distinguishes a feed that never answered
-- from one that was walked and then fell over somewhere in the load.
--
-- NOT NULL DEFAULT 0 is the honest value for the runs already in the table.
-- Before this migration no run could skip anything, so 0 is what they did
-- rather than a placeholder for what nobody recorded. It stays 0 for Göteborg,
-- which serves one unified feed with no per-Förslag detail page to skip, and
-- for any run made with --full.

ALTER TABLE sync_runs
  ADD COLUMN skipped INTEGER NOT NULL DEFAULT 0;
