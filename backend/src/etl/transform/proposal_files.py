"""Bifogade filer stay mirrored only while a Förslag is Aktivt.

Aktivt is Status Röstning pågår *and* still listed in the Kommun's active
feed. Avslutade / left-active rows keep {name, source_url} for remirror
and drop the Storage objects so the bucket does not grow with archives.

`storage` is the Neon Object Storage adapter from etl.infra.storage_client;
this module only decides *whether* to keep a mirror, never how to store one.
"""

from __future__ import annotations

from typing import AbstractSet, Mapping, Optional, Sequence

from etl.infra.storage_client import drop_mirrored_files, mirror_proposal_files, provenance_only
from etl.transform.decision_mapping import ACTIVE_STANDARDIZED_DECISION


def keeps_mirrored_files(
    *,
    in_active_feed: bool,
    standardized_decision: Optional[str],
) -> bool:
    return bool(in_active_feed) and standardized_decision == ACTIVE_STANDARDIZED_DECISION


def apply_proposal_files(
    storage,
    municipality_safe_name: str,
    matter_id: str,
    files: Sequence[Mapping],
    *,
    in_active_feed: bool,
    standardized_decision: Optional[str],
    http_get=None,
) -> list[dict]:
    """Mirror into Storage when the Förslag should keep Bifogade filer; else demirror."""
    file_list = [dict(f) for f in files or []]
    if keeps_mirrored_files(
        in_active_feed=in_active_feed,
        standardized_decision=standardized_decision,
    ):
        return mirror_proposal_files(
            storage,
            municipality_safe_name,
            matter_id,
            file_list,
            http_get=http_get,
        )
    drop_mirrored_files(
        storage,
        file_list,
        municipality_safe_name=municipality_safe_name,
        matter_id=str(matter_id),
    )
    return provenance_only(file_list)


def drop_mirrored_files_outside_keep_set(
    storage,
    proposals_store,
    municipality_safe_name: str,
    active_matter_ids: AbstractSet[str],
) -> None:
    """Delete leftover mirrors for rows this sync did not rewrite (left-active / orphan)."""
    active = {str(matter_id) for matter_id in active_matter_ids}
    for row in proposals_store.list_by_municipality(municipality_safe_name):
        matter_id = str(row["matter_id"])
        if keeps_mirrored_files(
            in_active_feed=matter_id in active,
            standardized_decision=row.get("standardized_decision"),
        ):
            continue
        files = row.get("files") or []
        new_files = apply_proposal_files(
            storage,
            municipality_safe_name,
            matter_id,
            files,
            in_active_feed=False,
            standardized_decision=row.get("standardized_decision"),
        )
        if new_files != files:
            proposals_store.patch_matter(
                municipality_safe_name,
                matter_id,
                {"files": new_files},
            )
