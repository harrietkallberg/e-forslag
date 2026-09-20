"""The daily ingest: fetch each Ansluten kommuns feeds, land them, load them.

The order of the four steps is the design, not an implementation detail:

1. **Fetch both feeds.** Active and archived, from `municipalities`. Reconcile
   needs both — a Förslag missing from the active feed alone is merely
   Avslutat, while one missing from both is a candidate for delisting.
2. **Land the raw payload as JSONB, before anything transforms it.** A
   transform bug is then recoverable without re-fetching, which matters because
   re-fetching means walking a Kommun's whole archive one rate-limited detail
   page at a time, and ADR 0007 records that nobody knows whether an archived
   feed still serves what it served yesterday. **The landing is the one step
   that can stop the Kommun**: if it fails, the run is recorded as failed and
   nothing is transformed, because a payload nothing stored must not become
   rows in `proposals`.
3. **Upsert source-owned columns.** `rostlank` is ingest-owned and written once
   on insert; the delisting determination is never written by an upsert
   (ADR 0008).
4. **Reconcile absences into `delisted_at`**, an auditable timestamp, rather
   than stamping a status string (ADR 0002 as amended by 0008).

Every Kommun gets its own `sync_runs` row and its own try/except. One broken
feed must not fail the other 52 — and neither must a dropped connection, which
is shared state and so is not isolated by that try/except at all. `main` holds
a `ReconnectingConnection` (see `etl.infra.db`) for exactly that: Neon suspends
an idle compute, and step 1 above is minutes of pure HTTP with the connection
sitting idle.
"""

import argparse
import os
import logging
from dataclasses import dataclass
from typing import Iterable, Mapping, Optional

import requests
from tqdm import tqdm
from etl.infra.db import fetch, load_env, reconnecting
from etl.infra.storage_client import create_object_store, drop_mirrored_files
from etl.transform.proposal_files import (
    apply_proposal_files,
    drop_mirrored_files_outside_keep_set,
    keeps_mirrored_files,
)

from etl.extract.gbg_fetch import fetch_goteborg_for_sync
from etl.extract.url_fetch import fetch_municipality_for_sync

from etl.transform.decision_mapping import (
    fetch_municipality_context,
    apply_standardized_decision,
)
from etl.transform.normalize import normalize_for_db
from etl.transform.amne import collect_promotions, is_goteborg_municipality, prepare_sync_row

from etl.load.amnen_store import NeonAmnenStore
from etl.load.reconcile import sync_municipality_direct
from etl.load.proposals_store import NeonProposalsStore
from etl.load.sync_runs_store import NeonSyncRunsStore

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RawFetch:
    """What the feeds gave us, before any transform touched it.

    `orphan_stamp_allowed` travels with the items because it cannot be
    re-derived from them: an archived fetch that failed and softened to `[]`
    looks exactly like a Kommun with an empty archive once the two lists are
    flattened into one, and the difference decides whether reconcile may delist
    anything at all (ADR 0002).
    """

    items: list
    active_matter_ids: frozenset
    archived_matter_ids: frozenset
    orphan_stamp_allowed: bool

    @property
    def details_skipped(self) -> int:
        """How many Förslag were carried through without a detail fetch.

        Counted off the items rather than returned by the extractor, so that
        what is recorded is what the payload *says*. `sync_one_municipality`
        reads it after `from_payload`, which makes that literal: the count then
        comes from the same rebuilt items the transform consumes, and cannot
        drift from the copy landed in `sync_raw_payloads`.
        """
        return sum(1 for item in self.items if item.get("_detail_fetch_skipped"))

    def as_payload(self) -> dict:
        """The JSONB form landed in `sync_raw_payloads`."""
        return {
            "items": list(self.items),
            "active_matter_ids": sorted(self.active_matter_ids),
            "archived_matter_ids": sorted(self.archived_matter_ids),
            "orphan_stamp_allowed": self.orphan_stamp_allowed,
        }

    @classmethod
    def from_payload(cls, payload: Mapping) -> "RawFetch":
        """Rebuild a fetch from the payload form — the transform's only input.

        This is half of step 2's guarantee and it is worth being exact about
        which half. It does *not* read the stored row back; it rebuilds from
        the same dict that was handed to the landing. What it rules out is the
        transform consuming anything `as_payload` cannot carry — a field, a
        set, an object that survives in memory but would not survive the
        JSONB round trip. The other half is that the landing must have
        succeeded to get here at all: `land_raw_payload` raises rather than
        swallowing, so an INSERT that failed or a value psycopg could not
        serialise fails the Kommun instead of letting the transform run.

        Together those two are the guarantee: what the transform consumed is
        reconstructible from a payload, and that payload is in the database.
        """
        return cls(
            items=list(payload.get("items") or []),
            active_matter_ids=frozenset(
                str(m) for m in payload.get("active_matter_ids") or []
            ),
            archived_matter_ids=frozenset(
                str(m) for m in payload.get("archived_matter_ids") or []
            ),
            orphan_stamp_allowed=bool(payload.get("orphan_stamp_allowed")),
        )


def detail_outcome(item: Mapping) -> tuple[bool, bool]:
    """One payload item's detail-fetch outcome as `(skipped, succeeded)`.

    Three states travel on two flags, so this is the single place that reads
    them and the only place that has to know the pair is not free-form:

    * **skipped** — `_detail_fetch_skipped`, and no `_detail_fetch_succeeded`
      at all, because nothing was asked and neither True nor False describes
      that (ADR 0013);
    * **fetched** — `_detail_fetch_succeeded=True`;
    * **unavailable** — `_detail_fetch_succeeded=False`.

    `succeeded` is forced False whenever `skipped` is set, so the two can never
    both be true and no consumer depends on testing them in a particular order.
    Without that, a skipped item would read as a success through the
    `.get(..., True)` default below — which is the value an *older* payload,
    landed before this flag existed, correctly needs.
    """
    skipped = bool(item.get("_detail_fetch_skipped"))
    succeeded = (not skipped) and bool(item.get("_detail_fetch_succeeded", True))
    return skipped, succeeded


def matter_id_of(item: Mapping) -> str:
    """The Kommun's own id for a raw feed item, or '' when it published none."""
    return str(item.get("proposal_id") or item.get("MatterId") or "")


def resolve_write_mode(api_sync_url, sync_token):
    """
    Prefer HTTP admin-sync when both API_SYNC_URL and SYNC_TOKEN are set.
    Otherwise write straight to the database (what CI already has).
    """
    url = (api_sync_url or "").strip()
    token = (sync_token or "").strip()
    if url and token:
        return "api"
    return "direct"


@dataclass(frozen=True)
class WriteTarget:
    """Where a Kommun's rows go, and what it takes to get them there.

    The three fields are one decision rather than three settings: `mode` is
    *derived* from whether the other two are both present, and no caller ever
    varies one without the others. Travelling as one object keeps them from
    being passed inconsistently, and keeps `sync_one_municipality`'s signature
    describing steps rather than configuration.
    """

    mode: str
    api_sync_url: str = ""
    sync_token: str = ""

    @classmethod
    def resolve(cls, api_sync_url, sync_token) -> "WriteTarget":
        url = (api_sync_url or "").strip()
        token = (sync_token or "").strip()
        return cls(resolve_write_mode(url, token), url, token)

    @property
    def writes_over_http(self) -> bool:
        return self.mode == "api"


DIRECT_TO_DATABASE = WriteTarget("direct")


#: The columns a detail page owns, and so the columns a skipped or failed
#: detail fetch must not invent. The standard provider's `show/{matter_id}`
#: page is the only source for all three.
DETAIL_OWNED_COLUMNS = ("description", "summary", "files")

#: Göteborg's are not the same three. Its `Sammanfattning` arrives on the
#: statistics API alongside `Rubrik` (see `gbg_fetch`), so it is list data and
#: is always fresh — withholding it because a *detail* page failed would
#: discard a value we hold in our hand. Only the body comes off the page.
GOTEBORG_DETAIL_OWNED_COLUMNS = ("description",)


def prepare_proposal_for_sync(
    row,
    *,
    existing,
    detail_fetch_succeeded,
    storage,
    in_active_feed,
    mirror_concerns=False,
    detail_fetch_skipped=False,
    detail_owned_columns=DETAIL_OWNED_COLUMNS,
):
    """Prepare trusted list data without mistaking unavailable details for empty details.

    Three cases, and only two of them are the same case:

    * **Fetched.** The detail page answered. What it said is the truth, and
      reconciling it against Storage is this function's job.
    * **Skipped** (`detail_fetch_skipped`, ADR 0013). We never asked, because
      the list feed says this Förslag cannot have changed. The stored details
      are therefore still the truth: they are written back verbatim, and the
      row that comes out is the row a fetch finding nothing changed would have
      produced — same columns, same `content_hash`, same summary queue.
    * **Unavailable** (`detail_fetch_succeeded=False`). We asked and got
      nothing, so we know *less* than we did. The detail-owned columns are
      withheld rather than written, and the enrichment is not re-derived from
      data we do not have.

    `detail_owned_columns` is which columns that reasoning covers, because it
    is not the same set for every Kommun. Withholding a column a *list* feed
    supplied would throw away a fresh value over an unrelated failure — see
    `GOTEBORG_DETAIL_OWNED_COLUMNS`.

    Routing a skip through the third case — reusing `detail_fetch_succeeded=False`
    for it — would blank `description` on every Avslutat förslag whose stored
    details happened to be empty, which is the distinction this function was
    written to keep in the first place.

    **A skip returns early, before Storage is touched at all.** That is not a
    shortcut, it is the point: everything below this is a *delete* path for a
    Förslag that is not Aktivt. `apply_proposal_files` demirrors, and
    `drop_mirrored_files` falls back to listing the matter's whole bucket
    prefix once the JSON has no `storage_path` left — so a file list arrived at
    by *assumption* rather than by reading a page must never reach it. Nothing
    is missed by leaving: `drop_mirrored_files_outside_keep_set` still sweeps
    the whole Kommun after the upsert, and its keep set is the **active list
    feed**, which is fetched in full no matter what the skip decided.
    """
    prepared = dict(row)
    if detail_fetch_skipped:
        for field in detail_owned_columns:
            stored = (existing or {}).get(field)
            prepared[field] = (stored or []) if field == "files" else stored
        return prepare_sync_row(
            prepared, existing=existing, mirror_concerns=mirror_concerns
        )

    if not detail_fetch_succeeded:
        existing_has_known_details = bool(
            existing
            and (
                existing.get("content_hash") is not None
                # `files` counts by truthiness, the text columns by presence:
                # a stored empty list is not knowledge of an attachment.
                or any(
                    bool(existing.get(field))
                    if field == "files"
                    else existing.get(field) is not None
                    for field in detail_owned_columns
                )
            )
        )
        if not existing_has_known_details:
            for field in detail_owned_columns:
                prepared.pop(field, None)
            return prepared
        for field in detail_owned_columns:
            prepared[field] = existing.get(field)

    should_apply_files = detail_fetch_succeeded or not keeps_mirrored_files(
        in_active_feed=in_active_feed,
        standardized_decision=prepared.get("standardized_decision"),
    )
    if prepared.get("matter_id") and should_apply_files:
        prepared["files"] = apply_proposal_files(
            storage,
            prepared["municipality_safe_name"],
            str(prepared["matter_id"]),
            prepared.get("files") or [],
            in_active_feed=in_active_feed,
            standardized_decision=prepared.get("standardized_decision"),
        )
        if detail_fetch_succeeded and existing and not mirror_concerns:
            retained_paths = {
                file_info.get("storage_path")
                for file_info in prepared["files"]
                if file_info.get("storage_path")
            }
            removed_files = [
                file_info
                for file_info in existing.get("files") or []
                if file_info.get("storage_path") not in retained_paths
                and file_info.get("storage_path")
            ]
            if removed_files:
                drop_mirrored_files(storage, removed_files)

    if not detail_fetch_succeeded:
        return prepared

    return prepare_sync_row(prepared, existing=existing, mirror_concerns=mirror_concerns)


def admin_sync_payload(
    *,
    municipality_safe_name: str,
    rows: list,
    active_matter_ids,
    archived_matter_ids,
    orphan_stamp_allowed: bool,
    base_url=None,
) -> dict:
    """HTTP body for admin-sync: explicit active/archived sets + orphan-stamp flag (ADR 0002).

    `orphan_fallback` is gone. It carried the Status to stamp on an orphan, from
    the days when delisting was a string; it has read nothing since ADR 0008
    made delisting a timestamp. The Node route was changed to ignore the field
    in the same commit, so an older sync still sending it is accepted rather
    than rejected.
    """
    body = {
        "municipality_safe_name": municipality_safe_name,
        "rows": rows,
        "active_matter_ids": sorted(str(m) for m in active_matter_ids),
        "archived_matter_ids": sorted(str(m) for m in archived_matter_ids),
        "orphan_stamp_allowed": orphan_stamp_allowed,
    }
    if base_url:
        body["base_url"] = base_url
    return body


def post_rows(
    api_sync_url: str,
    token: str,
    municipality_safe_name: str,
    rows: list,
    *,
    active_matter_ids,
    archived_matter_ids,
    orphan_stamp_allowed: bool,
    base_url=None,
) -> int:
    """POST one Kommun to admin-sync. Returns how many rows the API upserted."""
    resp = requests.post(
        api_sync_url,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        json=admin_sync_payload(
            municipality_safe_name=municipality_safe_name,
            rows=rows,
            active_matter_ids=active_matter_ids,
            archived_matter_ids=archived_matter_ids,
            orphan_stamp_allowed=orphan_stamp_allowed,
            base_url=base_url,
        ),
        timeout=60,
    )
    if resp.status_code >= 300:
        raise RuntimeError(f"API sync failed ({resp.status_code}): {resp.text}")
    try:
        return int((resp.json() or {}).get("upserted", len(rows)))
    except ValueError:
        return len(rows)


def fetch_raw(
    municipality: Mapping,
    *,
    goteborg_api_key: Optional[str],
    strict: bool,
    existing_state: Optional[Mapping] = None,
    full_refetch: bool = False,
    goteborg_detail_statuses: Optional[Iterable[str]] = None,
) -> RawFetch:
    """Step 1: both feeds for one Kommun, untransformed.

    Göteborg's portal serves one unified feed and splits into active/archived on
    its own `Status`; every other Kommun has two URLs on its `municipalities`
    row. Either way what comes back is the provider's own shape — normalizing it
    is step 3's job, after it has been landed.

    `existing_state` is what the database already holds for this Kommun, and it
    is here for one reason: the detail-page skip (ADR 0013) is a decision about
    whether to *extract*, so it has to be made here rather than downstream of a
    fetch that already paid for itself. Both branches take it: Göteborg's list
    side is one call instead of two, but its Förslag have detail pages like
    everyone else's (ADR 0016), and they are skipped on the same terms.

    `goteborg_detail_statuses` bounds which Göteborg matters may cost a detail
    request. It is the rollout control described in `gbg_fetch`, not a rule.
    """
    safe_name = municipality["safe_name"]
    if is_goteborg_municipality(safe_name):
        if not goteborg_api_key:
            raise ValueError("GOTEBORG_API_KEY is required to sync Göteborg")
        gbg_fetch_result = fetch_goteborg_for_sync(
            goteborg_api_key,
            existing_state=existing_state,
            full_refetch=full_refetch,
            strict=strict,
            detail_statuses=goteborg_detail_statuses,
        )
        return RawFetch(
            items=list(gbg_fetch_result.proposals),
            active_matter_ids=gbg_fetch_result.active_matter_ids,
            archived_matter_ids=gbg_fetch_result.archived_matter_ids,
            orphan_stamp_allowed=gbg_fetch_result.orphan_stamp_allowed,
        )

    # Ops connect must not treat a softened archived/detail failure as success.
    sync_fetch = fetch_municipality_for_sync(
        safe_name,
        urls=municipality,
        strict=strict,
        existing_state=existing_state,
        full_refetch=full_refetch,
    )
    return RawFetch(
        items=list(sync_fetch.proposals),
        active_matter_ids=frozenset(sync_fetch.active_matter_ids),
        archived_matter_ids=frozenset(sync_fetch.archived_matter_ids),
        orphan_stamp_allowed=sync_fetch.orphan_stamp_allowed,
    )


def transform_rows(
    raw: RawFetch,
    *,
    municipality: Mapping,
    context: Mapping,
    existing_state: Mapping,
    storage,
) -> list:
    """Step 3: the landed payload as rows the proposals store can write.

    An item the Kommun published without an id is dropped rather than written
    with an empty `matter_id`: the natural key is `(safe_name, matter_id)`, so
    such rows would all collide on one junk row. Dropped items are the gap
    between a run's `rows_seen` and its `rows_upserted`.
    """
    safe_name = municipality["safe_name"]
    goteborg = is_goteborg_municipality(safe_name)
    rows = []
    for item in raw.items:
        matter_id = matter_id_of(item)
        if not matter_id:
            logger.warning("%s: skipping a feed item with no matter_id", safe_name)
            continue
        row = normalize_for_db(
            item,
            municipality_safe_name=safe_name,
            base_url=municipality.get("base_url"),
        )
        row = apply_standardized_decision(row, context)
        skipped, succeeded = detail_outcome(item)
        row = prepare_proposal_for_sync(
            row,
            existing=existing_state.get(matter_id),
            detail_fetch_succeeded=succeeded,
            detail_fetch_skipped=skipped,
            storage=storage,
            in_active_feed=matter_id in raw.active_matter_ids,
            mirror_concerns=goteborg,
            detail_owned_columns=(
                GOTEBORG_DETAIL_OWNED_COLUMNS if goteborg else DETAIL_OWNED_COLUMNS
            ),
        )
        rows.append(row)
    return rows


def _truthy_env(name: str) -> bool:
    return (os.environ.get(name) or "").strip().lower() in ("1", "true", "yes")


def municipalities_for_sync(
    conn,
    *,
    only_municipality: str | None,
    force_in_system: bool,
) -> list[dict]:
    """
    Listed in_system kommuner for scheduled sync; staged connect uses
    SYNC_FORCE_IN_SYSTEM so ops can sync before Ansluten flips (#51).
    """
    if force_in_system and only_municipality:
        municipalities = fetch(
            conn, "SELECT * FROM municipalities WHERE safe_name = %s", (only_municipality,)
        )
        if not municipalities:
            logger.info(
                "No municipality row matched MUNICIPALITY_SAFE_NAME=%s (force sync)",
                only_municipality,
            )
        return municipalities

    municipalities = fetch(conn, "SELECT * FROM municipalities WHERE in_system")
    if not municipalities:
        logger.info("No municipalities with in_system=true found; nothing to sync.")
        return []
    if only_municipality:
        municipalities = [m for m in municipalities if m.get("safe_name") == only_municipality]
        if not municipalities:
            logger.info(
                "No in_system municipality matched MUNICIPALITY_SAFE_NAME=%s",
                only_municipality,
            )
    return municipalities


def sync_one_municipality(
    municipality: Mapping,
    *,
    conn,
    proposals_store,
    amnen_store,
    sync_runs,
    storage,
    write_target: WriteTarget,
    goteborg_api_key: Optional[str],
    strict: bool,
    full_refetch: bool = False,
    goteborg_detail_statuses: Optional[Iterable[str]] = None,
    fetch=fetch_raw,
) -> int:
    """Fetch, land, transform, write and reconcile one Kommun. Returns rows written.

    Isolated by `sync_each_municipality`: anything raised here belongs to this
    Kommun alone, and is recorded before it is re-raised. The `sync_runs` row is
    opened before the fetch and closed on both paths, so a Kommun that dies
    mid-run leaves a `running` row rather than no row —
    which is the one thing a summary counter printed at the end cannot tell
    apart from "never started". A `running` row that outlives its job is
    settled by the next run for the same Kommun (`sync_runs.start`), so it
    stops reading as work in progress.

    `fetch` is the extract step, injectable so the load and reconcile steps can
    be exercised without a live portal behind them.

    **The four-step order is unchanged**, and so is the state the transform
    reads. ADR 0013's detail skip needs to know what we already hold *before*
    the fetch, because whether to extract cannot be decided after extracting —
    so `list_amne_sync_state` is read twice, and the two reads are not
    interchangeable. The first is a decision input, and staleness only ever
    costs it an unnecessary fetch. The second is what the transform writes
    back from, and it must be current: `prepare_sync_row` carries
    `summary_status`, `summary_attempts` and `needs_embed` forward out of it,
    and those belong to the separable embed/classify job (ADR 0003). Handing
    the transform a snapshot taken before a multi-minute detail walk would roll
    back any summary that job completed while we were fetching. The second read
    costs milliseconds against that walk.
    """
    safe_name = municipality["safe_name"]
    run_id = sync_runs.start(safe_name)
    rows_seen = 0
    skipped = 0
    try:
        context = fetch_municipality_context(conn, safe_name)

        # Read one: the skip decision only. Nothing is written back from this,
        # so a row that changes under it costs at worst a detail page we did
        # not need to fetch.
        state_for_skip = {
            str(row["matter_id"]): row
            for row in proposals_store.list_amne_sync_state(safe_name)
            if row.get("matter_id") is not None
        }

        raw = fetch(
            municipality,
            goteborg_api_key=goteborg_api_key,
            strict=strict,
            existing_state=state_for_skip,
            full_refetch=full_refetch,
            goteborg_detail_statuses=goteborg_detail_statuses,
        )
        rows_seen = len(raw.items)

        # Raw first, transform second — and it is a guarantee because this
        # line can end the Kommun. `land_raw_payload` raises on a failed
        # INSERT or an unserialisable item, so the `except` below records the
        # run as failed and `main` moves on; nothing reaches the transform
        # from a fetch the database did not take. Rebuilding through
        # `from_payload` adds the other half: the transform then consumes only
        # what the payload form can carry. See `RawFetch.from_payload`.
        payload = raw.as_payload()
        sync_runs.land_raw_payload(run_id, safe_name, payload)
        raw = RawFetch.from_payload(payload)

        # Counted after the rebuild, so the number recorded is the one the
        # landed payload carries rather than one only this process ever saw.
        skipped = raw.details_skipped

        # Read two: what the transform writes back from, taken now rather than
        # before the fetch. See the docstring — this is the ADR 0003 enrichment
        # the embed/classify job owns, and the fetch above may have taken
        # minutes.
        existing_state = {
            str(row["matter_id"]): row
            for row in proposals_store.list_amne_sync_state(safe_name)
            if row.get("matter_id") is not None
        }
        rows_to_save = transform_rows(
            raw,
            municipality=municipality,
            context=context,
            existing_state=existing_state,
            storage=storage,
        )

        # Promote new Göteborg Gäller labels into national amnen (no classify).
        if is_goteborg_municipality(safe_name):
            existing_labels = set(amnen_store.list_labels())
            for label in collect_promotions(rows_to_save, existing_labels=existing_labels):
                amnen_store.upsert_label(label)
                existing_labels.add(label)

        if not write_target.writes_over_http:
            sync_municipality_direct(
                proposals_store,
                municipality_safe_name=safe_name,
                rows=rows_to_save,
                active_matter_ids=raw.active_matter_ids,
                archived_matter_ids=raw.archived_matter_ids,
                orphan_stamp_allowed=raw.orphan_stamp_allowed,
                base_url=municipality.get("base_url"),
            )
            # The two-table write is one transaction, so there is no partial
            # count to report: either every row landed or the call raised.
            upserted = len(rows_to_save)
        else:
            upserted = post_rows(
                write_target.api_sync_url,
                write_target.sync_token,
                safe_name,
                rows_to_save,
                active_matter_ids=raw.active_matter_ids,
                archived_matter_ids=raw.archived_matter_ids,
                orphan_stamp_allowed=raw.orphan_stamp_allowed,
                base_url=municipality.get("base_url"),
            )

        drop_mirrored_files_outside_keep_set(
            storage,
            proposals_store,
            safe_name,
            raw.active_matter_ids,
        )

        sync_runs.succeed(
            run_id, rows_seen=rows_seen, rows_upserted=upserted, skipped=skipped
        )
        return upserted
    except Exception as error:
        sync_runs.fail(run_id, error=error, rows_seen=rows_seen, skipped=skipped)
        raise


def _display_name(municipality: Mapping) -> str:
    """How a Kommun is named in the run's progress lines.

    `proper_name` is nullable on `municipalities`, so it falls back to `name`
    and then to `safe_name`, which is always there. The names are for a person
    reading the log. What a machine reads (`SyncOutcome`, the exit message)
    stays in safe_names.
    """
    return (
        municipality.get("proper_name")
        or municipality.get("name")
        or municipality["safe_name"]
    )


def sync_each_municipality(municipalities, sync_one, *, mode: str = "direct"):
    """Run `sync_one` over every Kommun, isolating each failure. -> (rows, failures).

    **This loop is the per-Kommun isolation the phase-2 spec asks for**, and it
    is all of it: `sync_one_municipality` records the failed run and then
    re-raises, which is only useful because something catches the re-raise and
    keeps walking. One broken feed must not fail the other 52 — Kommun 3 of 53
    throwing has to leave Kommun 4 syncing. Isolation means the run continues,
    not that nobody is told: each failure is printed here, and the Kommun
    records it in `sync_runs` itself.

    The failure count that comes back is this pass's own tally, and it no
    longer decides the exit status. That decision needs to know *which*
    Kommuner failed, so that they can be run again, and a count cannot say.
    `sync_with_a_second_attempt` collects them as they fail and leaves the
    exit to `report_outcome`. The count is still returned so that this loop
    stays usable and testable on its own: a single pass says how it went
    without its caller having to track identities.

    Taking the per-Kommun work as one callable rather than as its nine
    dependencies is what makes that testable: the loop's own behaviour has
    nothing to do with feeds, stores or credentials.

    It is also what lets the end-of-run second attempt be built on top of this
    loop rather than inside it (`sync_with_a_second_attempt`): both passes are
    calls to this function, so the contract above holds on each without being
    restated.
    """
    total_rows = 0
    failures = 0

    for municipality in tqdm(municipalities, desc="Syncing municipalities", unit="mun"):
        proper_name = _display_name(municipality)
        # The connection is autocommit, so a statement that failed inside this
        # Kommun cannot poison the next one's.
        try:
            count = sync_one(municipality)
            total_rows += count
            if count:
                tqdm.write(f"{proper_name}: {count} proposals synced ({mode})")
            else:
                tqdm.write(f"{proper_name}: No data found; reconcile applied ({mode})")
        except Exception as error:
            failures += 1
            tqdm.write(f"{proper_name}: Sync failed. Error: {error}")

    return total_rows, failures


@dataclass(frozen=True)
class SyncOutcome:
    """What a whole run came to, once every failed Kommun has had its second try.

    `recovered` and `still_failing` are safe_names, in the order the Kommuner
    first failed, so the exit message can name them. Only `still_failing`
    decides the exit code. A Kommun that recovered already has its failed first
    attempt in `sync_runs`, which is where a blip belongs: visible to anyone who
    looks, without marking a run failed when every Kommun in it did sync.
    """

    total_rows: int
    recovered: tuple = ()
    still_failing: tuple = ()


def _noting_failures(sync_one, failed: list):
    """`sync_one`, appending each Kommun it throws for to `failed` and re-raising.

    The re-raise is what keeps `sync_each_municipality` the only place a
    failure is caught, reported and counted. This wrapper only watches.
    """

    def attempt(municipality):
        try:
            return sync_one(municipality)
        except Exception:
            failed.append(municipality)
            raise

    return attempt


def sync_with_a_second_attempt(municipalities, sync_one, *, mode: str = "direct") -> SyncOutcome:
    """Run every Kommun once, then each one that failed once more (#113).

    The fetch already retries a transient failure, over about twelve seconds.
    This is the coarser net under it, for a host that stays away longer than
    that. On 2026-09-11 Sundsvall's host refused a connection at 09:24 and was
    back well before the run ended twenty minutes later, but nothing asked it
    again, so it lost the day. Waiting until the end of the run, rather than
    retrying straight away, is the point: a whole pass over the other Kommuner
    is the backoff, and it costs nothing, because that work had to be done anyway.

    Both passes go through `sync_each_municipality`, so its isolation contract
    covers the second pass exactly as it covers the first: a Kommun that throws
    again is recorded, and the next one still gets its second attempt. Nothing
    here catches anything. `_noting_failures` only watches the re-raise go by.

    Every attempt calls `sync_one` afresh, so every attempt opens its own
    `sync_runs` row. A failed first attempt stays in the history as a failure,
    and is not overwritten by the success that followed it.

    There is exactly one second attempt. A Kommun that fails twice is broken
    for today, and a third pass would only delay the run's exit status.
    """
    failed_once: list = []
    total_rows, _failures = sync_each_municipality(
        municipalities, _noting_failures(sync_one, failed_once), mode=mode
    )
    if not failed_once:
        return SyncOutcome(total_rows)

    tqdm.write(
        f"Second attempt for {len(failed_once)} that failed: "
        + ", ".join(_display_name(m) for m in failed_once)
    )
    failed_twice: list = []
    retried_rows, _failures = sync_each_municipality(
        failed_once, _noting_failures(sync_one, failed_twice), mode=mode
    )
    still = {m["safe_name"] for m in failed_twice}
    return SyncOutcome(
        total_rows + retried_rows,
        recovered=tuple(m["safe_name"] for m in failed_once if m["safe_name"] not in still),
        still_failing=tuple(m["safe_name"] for m in failed_twice),
    )


def report_outcome(outcome: SyncOutcome) -> None:
    """The run's last log line, and its exit status.

    The exit status is non-zero only for a Kommun still failing after its
    second attempt. That is the case a human has to look at. One that recovered
    has already been handled, and is counted on the same line so that a blip
    is still visible.
    """
    logger.info(
        "Done. Total proposals synced: %s (recovered on a second attempt: %s, "
        "still failing: %s)",
        outcome.total_rows,
        len(outcome.recovered),
        len(outcome.still_failing),
    )
    if outcome.still_failing:
        raise SystemExit(
            f"{len(outcome.still_failing)} municipalities failed to sync after a "
            f"second attempt ({len(outcome.recovered)} recovered): "
            + ", ".join(outcome.still_failing)
        )


def _split_statuses(value: Optional[str]) -> Optional[list]:
    """`--goteborg-detail-statuses` as a list, or None when the flag is absent.

    An empty string is None, not an empty list: "fetch nothing" is not a thing
    anyone means by passing the flag, whereas an unset env var expanding to ""
    in a workflow is entirely ordinary.
    """
    labels = [part.strip() for part in (value or "").split(",") if part.strip()]
    return labels or None


def parse_args(argv=None) -> argparse.Namespace:
    """The job's only command-line option, and why it is one.

    Everything else the sync needs comes from the environment, because it is
    configuration a workflow sets once. `--full` is not configuration: it is a
    thing an operator *decides*, on a day when a Kommun is known to have
    rewritten Förslag in place, and it has to be visible in the run that used
    it rather than inferable from an env var nobody logged.
    """
    parser = argparse.ArgumentParser(
        prog="sync-proposals",
        description="Fetch each Ansluten kommuns feeds, land them, load them.",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help=(
            "Fetch every detail page, including for unchanged Avslutade "
            "förslag. The default skips those (ADR 0013); pass this when a "
            "Kommun is known to have edited its archive in place."
        ),
    )
    parser.add_argument(
        "--goteborg-detail-statuses",
        default=None,
        help=(
            "Comma-separated Göteborg Status labels whose detail pages may be "
            "fetched this run; others are carried through untouched. The "
            "staged-rollout control from ADR 0016 — omit it to fetch whatever "
            "the ADR 0013 skip allows, which is every Förslag that needs one."
        ),
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    load_env()

    only_municipality = (os.environ.get("MUNICIPALITY_SAFE_NAME") or "").strip() or None
    force_in_system = _truthy_env("SYNC_FORCE_IN_SYSTEM")
    write_target = WriteTarget.resolve(
        os.environ.get("API_SYNC_URL"), os.environ.get("SYNC_TOKEN")
    )

    # Only required if Göteborg is Ansluten; keep strict to avoid silent partial syncs.
    goteborg_api_key = os.environ.get("GOTEBORG_API_KEY")

    if write_target.writes_over_http:
        logger.info("Write mode: API admin-sync (%s)", write_target.api_sync_url)
    elif write_target.api_sync_url or write_target.sync_token:
        logger.warning(
            "API_SYNC_URL/SYNC_TOKEN incomplete; falling back to direct database upsert"
        )
    else:
        logger.info("Write mode: direct database upsert (API_SYNC_URL unset)")

    if args.full:
        logger.info("--full: re-fetching every detail page, skipping nothing")

    # One connection for all 53 Kommuner, but not one *session*: the walk
    # inside a Kommun goes minutes without database traffic and Neon
    # suspends the compute under it (#109). `reconnecting` hands the stores
    # a live session before each new operation and refuses to do so inside a
    # transaction, so a drop that lands mid-write fails that Kommun and
    # `sync_each_municipality` carries on — rather than taking out every
    # Kommun that has not run yet.
    with reconnecting() as conn:
        storage = create_object_store()
        proposals_store = NeonProposalsStore(conn)
        amnen_store = NeonAmnenStore(conn)
        sync_runs = NeonSyncRunsStore(conn)

        municipalities = municipalities_for_sync(
            conn,
            only_municipality=only_municipality,
            force_in_system=force_in_system,
        )
        if not municipalities:
            return

        def sync_one(municipality):
            return sync_one_municipality(
                municipality,
                conn=conn,
                proposals_store=proposals_store,
                amnen_store=amnen_store,
                sync_runs=sync_runs,
                storage=storage,
                write_target=write_target,
                goteborg_api_key=goteborg_api_key,
                strict=force_in_system,
                full_refetch=args.full,
                goteborg_detail_statuses=_split_statuses(
                    args.goteborg_detail_statuses
                ),
            )

        report_outcome(
            sync_with_a_second_attempt(municipalities, sync_one, mode=write_target.mode)
        )


if __name__ == "__main__":
    main()
