"""Status from decision_mappings, for the ETL's own use.

`standardized_decision` is no longer a column and `progress_num` is gone
entirely (ADR 0009): `proposals_public` computes Status on read by joining
`decision_mappings`. The ETL still needs a Status *in flight*, because
`etl.transform.proposal_files` mirrors Bifogade filer only while a Förslag is
Röstning pågår and reconcile's ADR 0002 rule turns on the leftover Status of a
row it is about to take down. So Status is still computed here — it is simply
never written to a column.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Mapping, Optional

from etl.infra.db import fetch

ACTIVE_STANDARDIZED_DECISION = "Röstning pågår"
ORPHAN_RAW_DECISION = "Ej längre listad"

NATIONAL_STATUS = frozenset(
    {
        "Avvisat utan publicering",
        "Utreds ej, för få röster",
        "Ej längre listad",
        "Genomförs ej",
        "Utredning pågår",
        "Beslut fattat",
        "Röstning pågår",
        "Genomförs",
    }
)


def unknown_national_status(decision_mappings: list) -> set:
    """Return standardized_decision values that are not in the closed national set."""
    unknown = set()
    for row in decision_mappings:
        name = row.get("standardized_decision")
        if name and name not in NATIONAL_STATUS:
            unknown.add(name)
    return unknown


def fetch_decision_mappings(conn) -> list:
    """The whole mapping table, ordered — for whoever needs all of it at once.

    Two callers want exactly this read and carried byte-identical copies of it:
    `jobs.check_decision_mappings`, which asks which labels are unmapped, and
    `scripts/backup_decision_mappings.py`, which exports the table. Two copies
    of one SELECT is two places a column rename has to land, and the one that
    gets forgotten fails at 08:00 UTC rather than here.

    The `ORDER BY` is load-bearing rather than tidy: ADR 0009 wants
    `git log -p backend/backups/` to be an audit trail of mapping changes, and
    that only holds if an unchanged table exports to an identical file.
    """
    return fetch(
        conn,
        "SELECT municipality_safe_name, raw_decision, standardized_decision"
        " FROM decision_mappings"
        " ORDER BY municipality_safe_name, raw_decision",
    )


def fetch_municipality_context(conn, safe_name):
    """Fetches Ground Truth (Threshold + Decision Mappings) from Neon."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT voting_threshold FROM municipalities WHERE safe_name = %s",
            (safe_name,),
        )
        municipality = cur.fetchone()
        cur.execute(
            "SELECT raw_decision, standardized_decision FROM decision_mappings"
            " WHERE municipality_safe_name = %s",
            (safe_name,),
        )
        mappings = cur.fetchall()
    return {
        "threshold": (municipality or {}).get("voting_threshold") or 0,
        "mappings": {row["raw_decision"]: row for row in mappings},
    }


def apply_standardized_decision(proposal, context):
    """Applies DB-driven logic to a single proposal, in memory only.

    Nothing persists what this writes: `NeonProposalsStore.upsert` drops
    `standardized_decision` before it builds the INSERT, because ADR 0009 makes
    Status a join. It is set on the dict because the rest of the sync pass reads
    it — most importantly `keeps_mirrored_files`, which mirrors attachments only
    for Röstning pågår.
    """
    # Still-open proposals never have a raw_decision to look up — they always
    # mean the same thing, so stamp them directly instead of falling through
    # to "uncategorized".
    #
    # **ADR 0011.** This rule now also lives in `proposals_public`, where it is
    # deliberately *narrower*: the view applies it only when `raw_decision IS
    # NULL`, so that a Förslag carrying a label nobody has mapped stays hidden
    # even while the Kommun still lists it as open. Do not delete this branch —
    # it is the same rule, and the two must agree until the ETL stops computing
    # Status at all. On the migrated corpus they do: every voting_active Förslag
    # that carries a raw_decision carries a mapped one, and all of them map to
    # Röstning pågår.
    if proposal.get("voting_active"):
        proposal["standardized_decision"] = ACTIVE_STANDARDIZED_DECISION
        return proposal

    # Handle the various ways the raw decision text might be keyed
    raw_label = (proposal.get("raw_decision") or proposal.get("decision_raw") or "").strip()
    mapping = context["mappings"].get(raw_label)

    if mapping:
        proposal["standardized_decision"] = mapping["standardized_decision"]
    else:
        # No decision_mappings row for this raw_decision — whether raw_decision
        # is empty/not yet scraped, or it's real text nobody has mapped yet.
        # standardized_decision must only ever hold a value from the
        # standardized list, or null — never a synthetic "uncategorized"
        # string. check_decision_mappings.py already flags municipalities
        # with an unmapped (non-null) raw_decision so a real mapping gets
        # added instead.
        proposal["standardized_decision"] = None

    return proposal


def resolve_standardized_decision(
    row: Mapping[str, Any],
    mapped_decision: Optional[str] = None,
) -> Optional[str]:
    """Leftover Status of a *stored* Förslag, resolved the way the view does.

    `proposals_public` is the authority on Status, but the ETL cannot read it:
    the view omits exactly the rows reconcile most needs to see (an unmapped
    label, an *Avvisat utan publicering*). So the proposals adapters resolve it
    with this function instead, in the same order the view uses — delisted
    first, then still-open-and-silent (ADR 0011), then the mapping join.

    `mapped_decision` is what `decision_mappings` yields for the row's
    `raw_decision`; the adapter supplies it, because only the adapter knows
    where the mappings live.

    If the view's CASE changes, this changes with it.
    """
    if row.get("delisted_at"):
        return ORPHAN_RAW_DECISION
    if row.get("raw_decision") is None and row.get("voting_active"):
        return ACTIVE_STANDARDIZED_DECISION
    return mapped_decision


def orphan_fallback_from_context(context: Mapping[str, Any]) -> Dict[str, Any]:
    """Resolve orphan status fields via decision_mappings, like any raw label."""
    resolved = apply_standardized_decision(
        {"voting_active": False, "raw_decision": ORPHAN_RAW_DECISION},
        context,
    )
    return {"standardized_decision": resolved["standardized_decision"]}


def has_leftover_status(row: Mapping[str, Any]) -> bool:
    """True when leftover Status is already Avslutat (not empty or Röstning pågår)."""
    leftover = row.get("standardized_decision")
    return leftover not in (None, "", "Röstning pågår")


def orphan_patch_for_row(
    existing_row: Mapping[str, Any],
    orphan_fallback: Mapping[str, Any],
    *,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Patch fields for a true orphan.

    Delisting is a timestamp in `proposal_enrichment` now, not a string stamped
    onto the Förslag (ADR 0008). The distinction ADR 0002 draws survives in
    *whether* `delisted_at` is written: a row whose leftover Status is already
    Avslutat keeps that Status by not being marked delisted at all, because the
    view resolves delisting ahead of the mapping and could not tell the two
    cases apart on a later read.

    `raw_decision` still gets ADR 0002's sentinel when the Kommun published no
    label. Whether the sync should stop writing it is Phase 2's call — see
    `migration.supabase_to_neon.delisted_at_for`, which reads it back out.

    **`orphan_fallback` is dead, pending Phase 2.** Orphan Status used to be
    looked up in `decision_mappings` like any other raw label; it is a timestamp
    now, so nothing here reads the argument. It stays because it is also a field
    of the admin-sync HTTP body (`jobs.sync_proposals.admin_sync_payload`), which
    the Node API consumes — removing it is a contract change, and it belongs with
    Phase 2's reconcile rework rather than with the data-access swap.
    """
    patch: Dict[str, Any] = {}
    if not existing_row.get("raw_decision"):
        patch["raw_decision"] = ORPHAN_RAW_DECISION
    if not has_leftover_status(existing_row):
        patch["delisted_at"] = now or datetime.now(timezone.utc)
    return patch
