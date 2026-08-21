"""
Mirrors proposal attachment files ("Bifogade filer") from a municipality's
own site into Supabase Storage, so public links don't depend on the source
site staying up.

Bucket layout (public bucket "proposal_files"):
    proposal_files/{municipality_safe_name}/{matter_id}/{index}-{safe_filename}

Lives in infra/ alongside embedder.py and supabase_client.py — like those,
it's a thin wrapper around an external service. Callers decide *whether*
to keep a mirror (see etl.transform.proposal_files).
"""
import re
import logging
import requests
from typing import Dict, List, Mapping, Optional, Sequence

logger = logging.getLogger(__name__)

BUCKET_NAME = "proposal_files"
_UNSAFE_CHARS = re.compile(r"[^a-zA-Z0-9._-]+")


def _sanitize_filename(name: str) -> str:
    """Collapse anything outside [a-zA-Z0-9._-] to underscores.

    Storage keys tolerate spaces/åäö/etc, but URL-encoding surprises are a
    common source of broken links downstream — safer to slugify the path
    and keep the original human-readable name only in the DB record.
    """
    cleaned = _UNSAFE_CHARS.sub("_", name.strip())
    return cleaned or "file"


def _source_url(file_info: Mapping) -> Optional[str]:
    return file_info.get("url") or file_info.get("source_url") or None


def _listed_object_paths(supabase, municipality_safe_name: str, matter_id: str) -> List[str]:
    """Object keys under proposal_files/{municipality}/{matter_id}/."""
    folder = f"{municipality_safe_name}/{matter_id}"
    try:
        entries = supabase.storage.from_(BUCKET_NAME).list(folder) or []
    except Exception as e:
        logger.error(f"Error listing mirrored attachments in {folder}: {e}")
        return []
    paths: List[str] = []
    for entry in entries:
        name = entry.get("name") if isinstance(entry, Mapping) else None
        if not name or name == ".emptyFolderPlaceholder":
            continue
        paths.append(f"{folder}/{name}")
    return paths


def provenance_only(files: Sequence[Mapping]) -> List[Dict]:
    """Keep filename + Kommun URL; drop Storage fields so the public API cannot serve them."""
    kept: List[Dict] = []
    for index, file_info in enumerate(files or []):
        source_url = _source_url(file_info)
        name = file_info.get("name") or f"file-{index}"
        if not source_url:
            continue
        kept.append({"name": name, "source_url": source_url})
    return kept


def drop_mirrored_files(
    supabase,
    files: Sequence[Mapping],
    *,
    municipality_safe_name: str = "",
    matter_id: str = "",
) -> None:
    """Delete mirrored objects. Missing paths or a failed remove are logged, not raised.

    If the JSON no longer has storage_path (e.g. a prior sync already stripped it),
    list the matter prefix in the bucket so orphaned objects still get removed.
    """
    paths = [
        file_info["storage_path"]
        for file_info in files or []
        if file_info.get("storage_path")
    ]
    if not paths and municipality_safe_name and matter_id:
        paths = _listed_object_paths(supabase, municipality_safe_name, str(matter_id))
    if not paths:
        return
    try:
        supabase.storage.from_(BUCKET_NAME).remove(paths)
    except Exception as e:
        logger.error(f"Error removing mirrored attachments {paths}: {e}")


def mirror_proposal_files(
    supabase,
    municipality_safe_name: str,
    matter_id: str,
    files: List[Dict],
    *,
    http_get=None,
) -> List[Dict]:
    """
    Downloads each {name, url} or {name, source_url} attachment and uploads
    it to Supabase Storage.

    Returns a new list, one entry per successfully mirrored file:
        {
            "name": original filename,
            "source_url": the municipality's own URL (kept for provenance
                           / remirror if the Förslag becomes Aktivt again),
            "storage_path": path within the bucket,
            "storage_url": public URL to the mirrored copy,
        }

    A file that fails to download or upload is logged and skipped rather
    than raising — matches the "soften to []" pattern url_fetch.py already
    uses for archived-feed failures, so one bad attachment doesn't fail the
    whole proposal.
    """
    get = http_get or requests.get
    mirrored: List[Dict] = []

    for index, file_info in enumerate(files):
        source_url = _source_url(file_info)
        name = file_info.get("name") or f"file-{index}"
        if not source_url:
            continue

        safe_name = _sanitize_filename(name)
        storage_path = f"{municipality_safe_name}/{matter_id}/{index}-{safe_name}"

        try:
            response = get(source_url, timeout=30)
            response.raise_for_status()
        except Exception as e:
            logger.error(f"Error downloading attachment {source_url}: {e}")
            continue

        content_type = response.headers.get("content-type", "application/octet-stream")
        try:
            supabase.storage.from_(BUCKET_NAME).upload(
                storage_path,
                response.content,
                file_options={"content-type": content_type, "upsert": "true"},
            )
        except Exception as e:
            logger.error(f"Error uploading attachment {storage_path}: {e}")
            continue

        storage_url = supabase.storage.from_(BUCKET_NAME).get_public_url(storage_path)

        mirrored.append(
            {
                "name": name,
                "source_url": source_url,
                "storage_path": storage_path,
                "storage_url": storage_url,
            }
        )

    return mirrored
