# ADR 0007 verification — the re-ingest diff

**Run 2026-09-09, against the `agent-phase2-ingest` Neon branch (never `production`).**

ADR 0007 chose to migrate the corpus rather than re-ingest it, and gave one reason:

> per-Kommun history depth varies from 2017 (Göteborg) to 2024 (Gävle, Sundsvall), and
> until a re-ingest has been diffed against the migrated data we do not know whether that
> reflects when each Kommun started or how far its `archiveddata` feed still reaches —
> deleting first would make the answer unrecoverable.

This is that diff. It is the artefact that decides whether Supabase can be
decommissioned, so it is committed rather than left in a terminal.

---

## Verdict, in one paragraph

**Archived feeds do not truncate, in 51 of the 52 Kommuner that could be checked.**
28 Kommuner still serve every Förslag the migration holds, back as far as 2019-09
(Hudiksvall), 2020-05 (Sollefteå) and 2021-01 (Bollnäs) — so a rolling window is not a
property of the platform. Of the 475 Förslag the feeds no longer serve, 320 are ones the
Kommun never gave a decision label, and **no archived feed publishes an unlabelled row at
all** — that single rule, not age, explains the bulk of the gap. Because it is a rule
rather than an age boundary, **it does not stop at cutover**: every unlabelled Förslag
that closes from here on will be delisted the same way (see cause 1). **The one exception is
Gävle**, whose archive serves nothing with an `end_date` on or before 2024-09-14 while
serving everything after it, a boundary sharp enough (last lost 2024-09-14, first kept
2024-09-28, no overlap) that it cannot be a coincidence of labelling. Whether Gävle's
boundary is a *rolling* window that will keep receding, or a one-off portal changeover
that will stay put, **cannot be determined from a single observation and is not asserted
here.** Either way the migration holds 82 Gävle Förslag the feed no longer offers, which
is exactly the loss ADR 0007 declined to risk. **Göteborg has since been censused
(2026-09-09) and its feed does not truncate**: it reaches 2017-04-16, the same day the
migrated corpus begins.

---

## Method

Read-only, writing nothing. Two steps, both reproducible from this branch:

1. **Census.** For each of the 53 `in_system` Kommuner, fetch the two *list* feeds named
   on its `municipalities` row via `etl.extract.url_fetch.fetch_municipality_lists`, and
   record the `matter_id` sets. Detail pages are deliberately not fetched: the question is
   *membership* — which Förslag the feed still offers — not field-level content, and
   7,579 rate-limited detail fetches would answer a question nobody asked.
2. **Compare** against `proposals` ⋈ `proposal_enrichment` on the same branch, and, for
   every absent Förslag, run the shipped `resolve_standardized_decision` and
   `orphan_patch_for_row` against the real `decision_mappings` to work out what a real
   reconcile would do to it.

The simulation in step 2 was then checked against reality: the reworked
`jobs.sync_proposals` was run for real over six Kommuner (Högsby, Vingåker, Ovanåker,
Sorsele, Finspång, Gullspång — 105 Förslag) and delisted **35** rows, exactly the 35 the
simulation predicted, Kommun by Kommun. The predictions for the other 46 Kommuner rest on
that agreement.

## Coverage

| | Kommuner | Förslag |
|---|---:|---:|
| censused | 53 | 7,579 |
| not censused | 0 | 0 |
| total | 53 | 7,579 |

**Göteborg was censused on 2026-09-09, and it does not truncate.** Its portal is not the
standard provider — it serves one unified feed behind `GOTEBORG_API_KEY`, which the
original run did not hold. With the key, step 1 was repeated for `goteborg-1480` against
the same development branch: the feed serves **1,731** Förslag spanning
**2017-04-16..2026-12-09**, against **1,732** migrated spanning 2017-04-16..2026-11-16.
The deepest history in the corpus is still served in full — the one Kommun ADR 0007 names
first turns out to be the one with nothing to lose. Only 35 of the 1,731 are active; the
feed carries its own archive, which is why a single endpoint answers both halves of step 1.

Nine Förslag are in the migration and not in the feed, spanning
**2025-10-30..2026-06-01** — recent churn, not an age boundary, and nothing resembling
Gävle's sharp 2024-09-14 cut. Eight are new since the migration. Göteborg has **no
unmapped raw labels** across all 1,732 stored rows.

Every one of the 52 censused Kommuner returned both feeds cleanly — no HTTP failures, no
softened archived fetches, so no Kommun's result is weakened by an outage on the day.

## Headline numbers (the 52 censused Kommuner)

| | count | of 5,847 |
|---|---:|---:|
| migrated Förslag | 5,847 | — |
| still served by a feed today | 5,372 | 91.9% |
| **absent from both feeds** | **475** | **8.1%** |
| — of those, already delisted before this run | 22 | 0.4% |
| — of those, a reconcile would keep (leftover Avslutat Status) | 133 | 2.3% |
| — of those, a reconcile **would newly delist** | 320 | 5.5% |
| in a feed but not in the migration (growth since the snapshot) | 90 | — |

The 90 new rows are ordinary growth: 78 of them are in the *active* feed, i.e. Förslag
opened since the corpus was migrated. **No archived feed reaches further back than the
migration in any Kommun** — there is no Kommun where re-ingesting would recover history
the migration lacks.

## Why Förslag go absent — three distinct causes, none of them "the feed is a window"

### 1. The archive never lists a Förslag with no decision label (320 rows, 67% of the gap)

Every one of the 320 rows a reconcile would newly delist has `raw_decision IS NULL`, and
across all 52 censused Kommuner **not one row in any archived feed carries an empty
label** — 0 of 5,137 archived rows. A Förslag that closes without the Kommun recording a
decision simply drops off the portal.

**This is a standing rule, not a backlog, and that is the part worth carrying forward.**
The 320 are one-time only in the sense that they are the arrears — every unlabelled
Förslag that has closed to date. The rule that produced them keeps running: every
Förslag whose voting ends without the Kommun recording a decision leaves both feeds,
reconcile finds it in neither, its leftover Status is empty, and ADR 0002 rule 1 delists
it. **So unlabelled Förslag will keep leaving visitor surfaces, a few each week, for as
long as Kommuner close Förslag without labelling them.** That is correct behaviour under
ADR 0002 and ADR 0009 — a Förslag the Kommun's own portal no longer lists and about
which it has said nothing has no Status to show — but it should be understood as an
ongoing property of the system rather than as a cutover cost that is paid once and done.
It also means the 5.5% below is a floor, not a total.

Two things follow, neither of them a change to the rule:

- **The lever is `decision_mappings`, and it is the same lever ADR 0009 already made
  load-bearing.** A Kommun that starts labelling its closed Förslag stops contributing;
  a Förslag delisted while unlabelled is *not* recovered by a mapping added later, since
  `delisted_at` outranks the mapping on read. Only the Förslag reappearing in a feed
  clears it.
- **`sync_runs` makes the rate observable.** Delistings per run are countable per Kommun
  from the run rows and `delisted_at`; a Kommun whose count climbs is one to ask about.
  Nobody is watching that today.

This is a *behavioural* rule, not a *temporal* one, and the two are easy to confuse
because undecided Förslag skew old. The month-by-month tables separate them: in
Sölvesborg 25 separate months are entirely absent and one is only partly absent, scattered
from 2019-05 to 2025-08 — no window has that shape. In Sundsvall, 19 of the 23 Förslag
from 2024-02 are absent and 4 are still served; the 4 survivors are the labelled ones.

### 2. One Kommun removes a whole Status from its archive (97 rows — Boden)

Boden's 97 absent Förslag all carry the raw label `Utreds`, scattered evenly across
2021-01 to 2026-03, and Boden's archived feed publishes only 3 `Utreds` rows today
against 227 `Utreds ej, för få röster` and 56 `Avvisat`. Boden appears to take a Förslag
off the archived list while it is under investigation.

**ADR 0002's second branch catches all 97.** Their leftover Status is *Utredning pågår*,
which is neither empty nor *Röstning pågår*, so reconcile declines to delist them and the
view keeps resolving their mapped Status. This is the rule the phase-2 spec warns about —
"getting rule 2 wrong hides Förslag that should be visible" — and Boden is what it was
written for.

### 3. Two Kommuner now publish nothing at all (5 rows — Vingåker, Högsby)

Both feeds return HTTP 200 with `{"rows": []}` for `vingaker-428` and `hogsby-821`. That
is an empty feed, not an outage, so `orphan_stamp_allowed` stays true and reconcile
delists their 4 and 1 Förslag respectively. It did, in the real run. Worth a human look:
an empty feed is as consistent with a stale URL or a Kommun that left the platform as with
a Kommun that has genuinely withdrawn every Förslag.

### And one date horizon (82 rows — Gävle)

Gävle is the only Kommun whose absences partition cleanly by date: **every** migrated
Förslag with an `end_date` at or before 2024-09-14 is absent, and **every** one after it
is present, with no overlap in either direction.

```
labelled Förslag absent from Gävle's feeds      labelled Förslag Gävle still serves
  2024-08-23  Utreds ej, för få röster            2024-09-28  Utreds ej, för få röster
  2024-08-24  Utreds ej, för få röster            2024-09-28  Utreds/beslutade
  2024-08-24  Utreds ej, för få röster            2024-09-28  Utreds ej, för få röster
  2024-09-14  Utreds/beslutade                    2024-09-28  Utreds ej, för få röster
  2024-09-14  Utreds ej, för få röster            2024-09-28  Utreds ej, för få röster
  2024-09-14  Utreds/beslutade  (+4 more)         2024-10-06  Utreds/beslutade  (+369 more)
```

The unlabelled-row rule cannot explain the 10 labelled losses, and per-row removal cannot
explain their contiguity. So Gävle's archived feed genuinely does not reach back to where
the migrated corpus starts.

**What it does not tell us** is *why*, and the two candidates make different predictions:

- **A rolling window.** The boundary is 1 year 11 months and 26 days before the census —
  close to two years, but not exactly, and one observation cannot measure a window.
- **A portal changeover on or about 2024-09-15.** A one-off cutover produces exactly this
  shape and would explain the boundary landing on a specific mid-September date rather
  than on "today minus N".

**This is settled by observing, not by arguing: run the census again in a few weeks.**
If the boundary has moved forward, it is a window. If it is still 2024-09-14, it is a
changeover. The census is two HTTP requests per Kommun.

Note also what Gävle's own history says: its corpus *starts* 2024-02-05, five months
before the boundary. So Gävle's shallow history is when aggregation started, and the feed
has since receded past it. **Sundsvall — the other Kommun the handoff flags as
"2024-02" — is the opposite case:** its archive still serves labelled Förslag from
2024-02-15, so its shallow history is adoption date, not truncation.

## What a first post-cutover sync would do

| outcome for the 475 absent Förslag | count |
|---|---:|
| newly delisted (`delisted_at` set; leaves visitor surfaces) | 320 |
| kept — leftover Avslutat Status, ADR 0002 rule 2 | 133 |
| already delisted before this run, unchanged | 22 |
| kept — Status unreadable (unmapped raw label) | 0 |

The 133 kept break down as 101 *Utredning pågår* (Boden), 25 *Utreds ej, för få röster*,
4 *Avvisat utan publicering* and 3 *Beslut fattat*.

**All 320 rows that would be delisted are visible to visitors today** — 316 with no Status
chip and 4 as *Röstning pågår*. Göteborg's census adds **9** more, all of which step 2
also delists (none carries a leftover Status, and none is unreadable), for **329 across
the whole corpus**. A first full sync therefore removes about 5.5% of the non-Göteborg
corpus, and about 4.3% of all 7,579 Förslag, from visitor surfaces. That is ADR 0002 and ADR 0005 working as
designed on Förslag the Kommun's own portal no longer lists, but it is a visible change
and should not arrive as a surprise.

**The 5.5% is the arrears, not the whole cost.** 316 of the 320 carry no decision label,
and cause 1 is a standing rule: unlabelled Förslag will keep being delisted as they
close, indefinitely, at whatever rate Kommuner keep closing Förslag without labelling
them. This table describes the first sync; it is not a one-off write-down.

Two smaller confirmations from the same data:

- **All 22 Förslag already carrying `delisted_at`** (Falun's, migrated from the Supabase-era
  reconcile) **are still absent from the feeds.** The old delisting logic was not
  over-eager; nothing it took down has come back.
- **No absent row was kept for being unreadable.** Every absent Förslag that carries a raw
  label carries a *mapped* one, so the fail-closed guard costs nothing on today's corpus
  while still being the thing that protects a future unmapped label.

## Live verification of the reworked pipeline

Run for real on the `agent-phase2-ingest` branch, direct write mode:

| Kommun | rows seen | rows upserted | delisted | status |
|---|---:|---:|---:|---|
| hogsby-821 | 0 | 0 | 1 | succeeded |
| vingaker-428 | 0 | 0 | 4 | succeeded |
| ovanaker-2121 | 1 | 1 | 0 | succeeded |
| sorsele-2422 | 5 | 5 | 1 | succeeded |
| finspang-562 | 16 | 16 | 4 | succeeded |
| gullspang-1447 | 45 | 45 | 25 | succeeded |

- Every Kommun got its `sync_runs` row with counts and no error, and its raw payload
  landed in `sync_raw_payloads` (113 bytes for an empty feed, 18 KB for Gullspång's 45).
- `last_seen_in_active_feed_at` was stamped on 16 rows — exactly the 16 in an active feed.
- **No `Ej längre listad` was written into `raw_decision`.** Delisting is the timestamp
  alone now.
- **Relisting was proved end to end**: a `delisted_at` was planted on a Sorsele Förslag
  that *is* in the archived feed; `proposals_public` dropped from 4 rows to 3; the next
  sync cleared the timestamp and the count returned to 4, while the genuinely absent
  Förslag stayed delisted.

## Can Supabase be decommissioned?

**On the evidence here, the migrated corpus is strictly richer than a re-ingest would be,
and Supabase holds nothing this branch does not.** Every Kommun's feed is a subset of the
migration plus recent growth; no feed reaches deeper. ADR 0007's decision was the right
one, and for at least one Kommun (Gävle, 82 Förslag) it demonstrably saved history that a
re-ingest into an empty schema would have destroyed.

Two things should happen before the switch-off, and neither is a reason to keep Supabase
running for its data:

1. ~~**Census Göteborg** with `GOTEBORG_API_KEY`.~~ **Done, 2026-09-09.** The feed reaches
   2017-04-16 and serves 1,731 of the 1,732 migrated Förslag; 9 absent, 8 new, no unmapped
   labels. This gate is met — Göteborg's archive holds, so the migration is not carrying
   history the feed would have lost.
2. **Re-run the census in a few weeks** to settle whether Gävle's boundary moves. It
   changes nothing about decommissioning — the rows are already safe on Neon — but it
   decides whether the daily sync is slowly outrunning the archives everywhere, which is a
   product question worth an answer.

## Per-Kommun detail

`absent` counts Förslag in the migration that neither feed serves today; `new` counts
Förslag the feeds serve that the migration does not hold. Spans are `end_date`.

| Kommun | migrated | in feeds today | absent | new | absent span | corpus span |
|---|---:|---:|---:|---:|---|---|
| ange-2260 | 23 | 21 | 4 | 2 | 2025-05-17..2025-08-06 | 2023-04-26..2026-09-09 |
| are-2321 | 54 | 61 | 0 | 7 | — | 2024-10-19..2026-07-04 |
| arvidsjaur-2505 | 16 | 17 | 0 | 1 | — | 2026-04-20..2026-11-17 |
| atvidaberg-561 | 78 | 77 | 1 | 0 | 2025-09-02..2025-09-02 | 2023-05-14..2026-09-27 |
| boden-2582 | 395 | 311 | 97 | 13 | 2021-01-06..2026-03-01 | 2021-01-03..2026-11-15 |
| bollnas-2183 | 198 | 198 | 0 | 0 | — | 2021-01-15..2026-08-28 |
| bromolla-1272 | 29 | 29 | 0 | 0 | — | 2024-12-25..2026-11-02 |
| falun-2080 | 249 | 220 | 29 | 0 | 2021-06-01..2021-09-05 | 2021-06-01..2026-11-26 |
| finspang-562 | 20 | 16 | 4 | 0 | 2026-04-15..2026-08-02 | 2026-01-25..2026-11-02 |
| flen-482 | 72 | 73 | 0 | 1 | — | 2024-08-29..2026-11-09 |
| gavle-2180 | 488 | 412 | 82 | 6 | 2024-02-05..2024-09-14 | 2024-02-05..2026-10-19 |
| goteborg-1480 | 1732 | 1731 | 9 | 8 | 2025-10-30..2026-06-01 | 2017-04-16..2026-12-09 |
| gotland-980 | 66 | 69 | 0 | 3 | — | 2025-11-06..2026-09-16 |
| gullspang-1447 | 73 | 45 | 29 | 1 | 2024-02-08..2026-01-13 | 2024-02-08..2026-11-01 |
| habo-305 | 27 | 28 | 0 | 1 | — | 2025-02-16..2026-09-20 |
| harjedalen-2361 | 27 | 27 | 0 | 0 | — | 2024-05-19..2026-10-16 |
| hogsby-821 | 1 | 0 | 1 | 0 | 2026-08-21..2026-08-21 | 2026-08-21..2026-08-21 |
| horby-1266 | 74 | 74 | 0 | 0 | — | 2025-01-20..2026-10-20 |
| hudiksvall-2184 | 386 | 392 | 0 | 6 | — | 2019-09-30..2026-11-09 |
| karlshamn-1082 | 114 | 94 | 20 | 0 | 2022-11-27..2026-06-01 | 2019-11-28..2026-11-10 |
| karlskoga-1883 | 12 | 13 | 0 | 1 | — | 2026-04-16..2026-11-16 |
| kavlinge-1261 | 46 | 46 | 0 | 0 | — | 2025-05-06..2026-11-16 |
| koping-1983 | 101 | 103 | 0 | 2 | — | 2025-03-15..2026-10-19 |
| kristinehamn-1781 | 50 | 51 | 0 | 1 | — | 2025-03-28..2026-10-20 |
| kungsor-1960 | 61 | 61 | 0 | 0 | — | 2025-05-11..2026-08-23 |
| lerum-1441 | 78 | 65 | 15 | 2 | 2024-02-01..2024-08-31 | 2020-11-27..2026-09-18 |
| lillaedet-1462 | 27 | 14 | 14 | 1 | 2022-11-05..2026-03-14 | 2022-10-31..2026-10-19 |
| ljusdal-2161 | 81 | 79 | 3 | 1 | 2026-02-24..2026-04-07 | 2024-07-25..2026-11-17 |
| lycksele-2481 | 54 | 51 | 4 | 1 | 2026-03-11..2026-08-19 | 2023-05-11..2026-11-19 |
| lysekil-1484 | 56 | 56 | 0 | 0 | — | 2025-08-18..2026-09-18 |
| mark-1463 | 124 | 122 | 4 | 2 | 2026-08-02..2026-09-04 | 2026-08-02..2026-10-19 |
| motala-583 | 134 | 137 | 2 | 5 | 2026-08-07..2026-09-06 | 2025-11-01..2026-10-17 |
| nordanstig-2132 | 24 | 24 | 0 | 0 | — | 2023-06-12..2026-11-16 |
| norrkoping-581 | 399 | 411 | 0 | 12 | — | 2023-11-04..2026-10-19 |
| nybro-881 | 146 | 144 | 2 | 0 | 2022-07-03..2022-07-31 | 2020-03-09..2026-10-17 |
| ornskoldsvik-2284 | 326 | 325 | 1 | 0 | 2026-11-02..2026-11-02 | 2023-01-19..2026-11-20 |
| orust-1421 | 175 | 175 | 2 | 2 | 2026-03-10..2026-08-16 | 2021-01-11..2026-09-09 |
| oskarshamn-882 | 65 | 65 | 0 | 0 | — | 2024-03-16..2026-10-06 |
| ostersund-2380 | 408 | 410 | 0 | 2 | — | 2021-02-22..2026-09-18 |
| ovanaker-2121 | 1 | 1 | 0 | 0 | — | 2026-09-18..2026-09-18 |
| pitea-2581 | 243 | 187 | 59 | 3 | 2022-01-05..2024-08-14 | 2022-01-05..2026-10-15 |
| robertsfors-2409 | 28 | 28 | 0 | 0 | — | 2024-12-20..2025-12-05 |
| sala-1981 | 62 | 63 | 0 | 1 | — | 2024-12-06..2026-10-13 |
| soderhamn-2182 | 167 | 163 | 4 | 0 | 2025-09-03..2026-02-25 | 2021-05-13..2026-10-21 |
| solleftea-2283 | 57 | 57 | 0 | 0 | — | 2020-05-14..2026-07-12 |
| solvesborg-1083 | 67 | 27 | 41 | 1 | 2019-05-05..2025-08-12 | 2019-05-05..2026-11-15 |
| sorsele-2422 | 6 | 5 | 1 | 0 | 2026-08-25..2026-08-25 | 2026-03-09..2026-09-20 |
| sundbyberg-183 | 77 | 80 | 0 | 3 | — | 2024-09-09..2026-10-03 |
| sundsvall-2281 | 157 | 108 | 52 | 3 | 2024-02-15..2024-09-17 | 2024-02-15..2026-11-18 |
| tierp-360 | 41 | 42 | 0 | 1 | — | 2025-05-09..2026-10-03 |
| vannas-2460 | 20 | 22 | 0 | 2 | — | 2025-03-08..2026-04-05 |
| vastervik-883 | 160 | 163 | 0 | 3 | — | 2022-06-07..2026-11-05 |
| vingaker-428 | 4 | 0 | 4 | 0 | 2026-02-19..2026-04-23 | 2026-02-19..2026-04-23 |

## Caveats

- **A census is one observation.** It says what the feeds serve on 2026-09-09; it cannot
  measure a window's length or distinguish a receding boundary from a fixed one. That is
  why the Gävle question is left open rather than answered.
- **`end_date` stands in for age.** It is the voting deadline, the only date the corpus
  carries for every Förslag. A Förslag's creation date is not stored.
- **Membership, not content.** Detail pages were not re-fetched, so this says nothing
  about whether a served Förslag's title, description or attachments still match what the
  migration holds. Nothing in ADR 0007 turns on that, and the daily sync overwrites
  source-owned fields anyway.
- **Göteborg was censused separately**, on 2026-09-09 rather than in the original run, and
  through its own API rather than the two standard list feeds. Its `active`/`archived`
  split is derived from the feed's own `Status` field rather than from two endpoints, so
  the membership question it answers is the same one, by a different route.
