import os
import logging

import requests
from tqdm import tqdm
from etl.infra.settings import load_env
from etl.infra.storage_client import drop_mirrored_files
from etl.infra.supabase_client import create_service_client
from etl.transform.proposal_files import (
    apply_proposal_files,
    drop_mirrored_files_outside_keep_set,
    keeps_mirrored_files,
)

from etl.extract.gbg_fetch import fetch_goteborg_unified
from etl.extract.url_fetch import fetch_municipality_for_sync

from etl.transform.decision_mapping import (
    fetch_municipality_context,
    apply_standardized_decision,
    orphan_fallback_from_context,
)
from etl.transform.normalize import normalize_for_db, attach_rostlank
from etl.transform.amne import collect_promotions, is_goteborg_municipality, prepare_sync_row

from etl.load.amnen_store import SupabaseAmnenStore
from etl.load.reconcile import sync_municipality_direct
from etl.load.proposals_store import SupabaseProposalsStore

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def _require(name: str) -> str:
    val = os.environ.get(name)
    if not val:
        raise ValueError(f"Missing required environment variable: {name}")
    return val


def resolve_write_mode(api_sync_url, sync_token):
    """
    Prefer HTTP admin-sync when both API_SYNC_URL and SYNC_TOKEN are set.
    Otherwise write with the Supabase service role (what CI already has).
    """
    url = (api_sync_url or "").strip()
    token = (sync_token or "").strip()
    if url and token:
        return "api"
    return "direct"


def prepare_proposal_for_sync(
    row,
    *,
    existing,
    detail_fetch_succeeded,
    supabase,
    in_active_feed,
    mirror_concerns=False,
):
    """Prepare trusted list data without mistaking unavailable details for empty details."""
    prepared = dict(row)
    if not detail_fetch_succeeded:
        existing_has_known_details = bool(
            existing
            and (
                existing.get("content_hash") is not None
                or existing.get("description") is not None
                or existing.get("summary") is not None
                or existing.get("files")
            )
        )
        if not existing_has_known_details:
            for field in ("description", "summary", "files"):
                prepared.pop(field, None)
            return prepared
        for field in ("description", "summary", "files"):
            prepared[field] = existing.get(field)

    should_apply_files = detail_fetch_succeeded or not keeps_mirrored_files(
        in_active_feed=in_active_feed,
        standardized_decision=prepared.get("standardized_decision"),
    )
    if prepared.get("matter_id") and should_apply_files:
        prepared["files"] = apply_proposal_files(
            supabase,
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
                drop_mirrored_files(supabase, removed_files)

    if not detail_fetch_succeeded:
        return prepared

    return prepare_sync_row(prepared, existing=existing, mirror_concerns=mirror_concerns)


def admin_sync_payload(
    *,
    municipality_safe_name: str,
    rows: list[dict],
    active_matter_ids,
    archived_matter_ids,
    orphan_stamp_allowed: bool,
    orphan_fallback: dict,
    base_url=None,
) -> dict:
    """HTTP body for admin-sync: explicit active/archived sets + orphan-stamp flag (ADR 0002)."""
    body = {
        "municipality_safe_name": municipality_safe_name,
        "rows": rows,
        "active_matter_ids": sorted(str(m) for m in active_matter_ids),
        "archived_matter_ids": sorted(str(m) for m in archived_matter_ids),
        "orphan_stamp_allowed": orphan_stamp_allowed,
        "orphan_fallback": orphan_fallback,
    }
    if base_url:
        body["base_url"] = base_url
    return body


def post_rows(
    api_sync_url: str,
    token: str,
    municipality_safe_name: str,
    rows: list[dict],
    *,
    active_matter_ids,
    archived_matter_ids,
    orphan_stamp_allowed: bool,
    orphan_fallback: dict,
    base_url=None,
) -> None:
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
            orphan_fallback=orphan_fallback,
            base_url=base_url,
        ),
        timeout=60,
    )
    if resp.status_code >= 300:
        raise RuntimeError(f"API sync failed ({resp.status_code}): {resp.text}")


def _matter_sets_from_goteborg(raw_items):
    active = set()
    archived = set()
    for item in raw_items:
        matter_id = str(item.get("proposal_id") or item.get("MatterId") or "")
        if not matter_id:
            continue
        if item.get("voting_active"):
            active.add(matter_id)
        else:
            archived.add(matter_id)
    return active, archived


def _truthy_env(name: str) -> bool:
    return (os.environ.get(name) or "").strip().lower() in ("1", "true", "yes")


def municipalities_for_sync(
    supabase,
    *,
    only_municipality: str | None,
    force_in_system: bool,
) -> list[dict]:
    """
    Listed in_system kommuner for scheduled sync; staged connect uses
    SYNC_FORCE_IN_SYSTEM so ops can sync before Ansluten flips (#51).
    """
    if force_in_system and only_municipality:
        mun_resp = (
            supabase.table("municipalities")
            .select("*")
            .eq("safe_name", only_municipality)
            .execute()
        )
        municipalities = mun_resp.data or []
        if not municipalities:
            logger.info(
                "No municipality row matched MUNICIPALITY_SAFE_NAME=%s (force sync)",
                only_municipality,
            )
        return municipalities

    mun_resp = (
        supabase.table("municipalities")
        .select("*")
        .eq("in_system", True)
        .execute()
    )
    municipalities = mun_resp.data or []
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


def main():
    load_env()

    supabase_url = _require("SUPABASE_URL")
    supabase_key = _require("SUPABASE_SERVICE_ROLE_KEY")
    api_sync_url = (os.environ.get("API_SYNC_URL") or "").strip()
    sync_token = (os.environ.get("SYNC_TOKEN") or "").strip()
    only_municipality = (os.environ.get("MUNICIPALITY_SAFE_NAME") or "").strip() or None
    force_in_system = _truthy_env("SYNC_FORCE_IN_SYSTEM")
    mode = resolve_write_mode(api_sync_url, sync_token)

    # Only required if Göteborg is in_system; keep strict to avoid silent partial syncs.
    goteborg_api_key = os.environ.get("GOTEBORG_API_KEY")

    if mode == "api":
        logger.info("Write mode: API admin-sync (%s)", api_sync_url)
    else:
        if api_sync_url or sync_token:
            logger.warning(
                "API_SYNC_URL/SYNC_TOKEN incomplete; falling back to direct Supabase upsert"
            )
        else:
            logger.info("Write mode: direct Supabase upsert (API_SYNC_URL unset)")

    supabase = create_service_client(supabase_url, supabase_key)
    proposals_store = SupabaseProposalsStore(supabase)
    amnen_store = SupabaseAmnenStore(supabase)

    municipalities = municipalities_for_sync(
        supabase,
        only_municipality=only_municipality,
        force_in_system=force_in_system,
    )
    if not municipalities:
        return

    total_rows = 0
    failures = 0
    pbar = tqdm(municipalities, desc="Syncing municipalities", unit="mun")

    for mun in pbar:
        safe_name = mun["safe_name"]
        proper_name = mun.get("proper_name") or mun.get("name") or safe_name
        try:
            context = fetch_municipality_context(supabase, safe_name)
            orphan_fallback = orphan_fallback_from_context(context)

            if is_goteborg_municipality(safe_name):
                if not goteborg_api_key:
                    raise ValueError("GOTEBORG_API_KEY is required to sync Göteborg")
                raw_items = fetch_goteborg_unified(goteborg_api_key)
                active_matter_ids, archived_matter_ids = _matter_sets_from_goteborg(raw_items)
                orphan_stamp_allowed = True
            else:
                # Ops connect must not treat a softened archived/detail failure as success.
                sync_fetch = fetch_municipality_for_sync(
                    safe_name, urls=mun, strict=force_in_system
                )
                raw_items = sync_fetch.proposals
                active_matter_ids = set(sync_fetch.active_matter_ids)
                archived_matter_ids = set(sync_fetch.archived_matter_ids)
                orphan_stamp_allowed = sync_fetch.orphan_stamp_allowed

            rows_to_save = []
            existing_state = {
                str(row["matter_id"]): row
                for row in proposals_store.list_amne_sync_state(safe_name)
                if row.get("matter_id") is not None
            }
            for item in raw_items:
                matter_id = str(item.get("proposal_id") or item.get("MatterId") or "")
                row = normalize_for_db(
                    item,
                    municipality_safe_name=safe_name,
                    base_url=mun.get("base_url"),
                )
                row = apply_standardized_decision(row, context)
                row = prepare_proposal_for_sync(
                    row,
                    existing=existing_state.get(str(row["matter_id"])),
                    detail_fetch_succeeded=item.get("_detail_fetch_succeeded", True),
                    supabase=supabase,
                    in_active_feed=matter_id in active_matter_ids,
                    mirror_concerns=is_goteborg_municipality(safe_name),
                )
                rows_to_save.append(row)

            # Promote new Göteborg Gäller labels into national amnen (no classify).
            if is_goteborg_municipality(safe_name):
                existing_labels = set(amnen_store.list_labels())
                for label in collect_promotions(rows_to_save, existing_labels=existing_labels):
                    amnen_store.upsert_label(label)
                    existing_labels.add(label)

            if mode == "direct":
                sync_municipality_direct(
                    proposals_store,
                    municipality_safe_name=safe_name,
                    rows=rows_to_save,
                    active_matter_ids=active_matter_ids,
                    archived_matter_ids=archived_matter_ids,
                    orphan_stamp_allowed=orphan_stamp_allowed,
                    orphan_fallback=orphan_fallback,
                    base_url=mun.get("base_url"),
                )
            else:
                post_rows(
                    api_sync_url,
                    sync_token,
                    safe_name,
                    rows_to_save,
                    active_matter_ids=active_matter_ids,
                    archived_matter_ids=archived_matter_ids,
                    orphan_stamp_allowed=orphan_stamp_allowed,
                    orphan_fallback=orphan_fallback,
                    base_url=mun.get("base_url"),
                )

            drop_mirrored_files_outside_keep_set(
                supabase,
                proposals_store,
                safe_name,
                active_matter_ids,
            )

            count = len(rows_to_save)
            total_rows += count
            if count:
                tqdm.write(f"{proper_name}: {count} proposals synced ({mode})")
            else:
                tqdm.write(f"{proper_name}: No data found; reconcile applied ({mode})")
        except Exception as e:
            failures += 1
            tqdm.write(f"{proper_name}: Sync failed. Error: {e}")

    logger.info("Done. Total proposals synced: %s (failures=%s)", total_rows, failures)
    if failures:
        raise SystemExit(f"{failures} municipalities failed to sync")


if __name__ == "__main__":
    main()
