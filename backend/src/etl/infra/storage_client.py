"""
Mirrors proposal attachment files ("Bifogade filer") from a municipality's
own site into Neon Object Storage, so public links don't depend on the source
site staying up.

Bucket layout (public_read bucket "proposal-files"):
    proposal-files/{municipality_safe_name}/{matter_id}/{index}-{safe_filename}

ADR 0007 puts the bucket on Neon rather than a third provider so that objects
branch with the database: fork a branch and the child inherits both the
`proposals` rows and the objects their `storage_url` points at, so a branched
row's link still resolves. Neon speaks S3, so this is boto3 against the
branch's own endpoint — path-style addressing, credentials from the standard
`AWS_*` environment chain.

The bucket is `public_read` because that is what the Supabase bucket was: the
mirrored URL is stored in `proposals.files` and served to visitors as-is.
Presigned URLs expire, and a stored URL that expires is a broken link.

Lives in infra/ alongside embedder.py — like that one, it's a thin wrapper
around an external service. Callers decide *whether* to keep a mirror (see
etl.transform.proposal_files).
"""
from __future__ import annotations

import os
import re
import logging
import requests
from typing import Dict, List, Mapping, Optional, Sequence

logger = logging.getLogger(__name__)

# Neon bucket names follow S3/DNS rules, so the Supabase bucket's underscore
# becomes a hyphen. Nothing depends on the old name: `storage_url` is rewritten
# wholesale by migration.supabase_storage_to_neon.
BUCKET_NAME = "proposal-files"

ENDPOINT_ENV = "AWS_ENDPOINT_URL_S3"
REGION_ENV = "AWS_REGION"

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


class NeonObjectStore:
    """One bucket on one Neon branch, over the S3 API.

    Deliberately narrow — upload, remove, exists, list, public URL — because that
    is all the mirror and the one-off object migration need between them, and a
    small seam is what lets a test hand the same shape to `mirror_proposal_files`
    without standing up an S3 stub.
    """

    def __init__(self, client, bucket: str = BUCKET_NAME, *, endpoint: str = ""):
        self._client = client
        self._bucket = bucket
        self._endpoint = endpoint.rstrip("/")

    @property
    def bucket(self) -> str:
        return self._bucket

    def upload(self, key: str, body: bytes, *, content_type: str) -> None:
        self._client.put_object(
            Bucket=self._bucket, Key=key, Body=body, ContentType=content_type
        )

    def remove(self, keys: Sequence[str]) -> None:
        for key in keys:
            self._client.delete_object(Bucket=self._bucket, Key=key)

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
            return True
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code")
            if code in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def list_keys(self, prefix: str) -> List[str]:
        keys: List[str] = []
        token: Optional[str] = None
        while True:
            kwargs = {"Bucket": self._bucket, "Prefix": prefix}
            if token:
                kwargs["ContinuationToken"] = token
            response = self._client.list_objects_v2(**kwargs)
            for entry in response.get("Contents") or []:
                keys.append(entry["Key"])
            token = response.get("NextContinuationToken")
            if not response.get("IsTruncated") or not token:
                return keys

    def public_url(self, key: str) -> str:
        """The anonymous read URL for a public_read object.

        Keys are slugified to [a-zA-Z0-9._-] and `/`, so there is nothing here
        that needs percent-encoding — which is exactly why the sanitizer exists.
        """
        return f"{self._endpoint}/{self._bucket}/{key}"


def create_object_store(bucket: str = BUCKET_NAME) -> NeonObjectStore:
    """Build the store from the branch's injected `AWS_*` variables.

    `neon env pull` writes AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY,
    AWS_ENDPOINT_URL_S3 and AWS_REGION into the gitignored .env.local; boto3
    picks the credentials up from the environment on its own. The endpoint is
    passed explicitly rather than left to botocore's version-dependent reading
    of AWS_ENDPOINT_URL_S3, and path-style addressing is required by Neon.
    """
    import boto3
    from botocore.config import Config

    endpoint = os.environ.get(ENDPOINT_ENV)
    if not endpoint:
        raise RuntimeError(
            f"{ENDPOINT_ENV} is not set. The branch's storage credentials live "
            "in the gitignored .env.local (`neon env pull`); never hardcode one."
        )
    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=os.environ.get(REGION_ENV),
        config=Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
    )
    return NeonObjectStore(client, bucket, endpoint=endpoint)


def _listed_object_paths(storage, municipality_safe_name: str, matter_id: str) -> List[str]:
    """Object keys under {municipality_safe_name}/{matter_id}/."""
    folder = f"{municipality_safe_name}/{matter_id}"
    try:
        return list(storage.list_keys(f"{folder}/"))
    except Exception as e:
        logger.error(f"Error listing mirrored attachments in {folder}: {e}")
        return []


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
    storage,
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
        paths = _listed_object_paths(storage, municipality_safe_name, str(matter_id))
    if not paths:
        return
    try:
        storage.remove(paths)
    except Exception as e:
        logger.error(f"Error removing mirrored attachments {paths}: {e}")


def mirror_proposal_files(
    storage,
    municipality_safe_name: str,
    matter_id: str,
    files: List[Dict],
    *,
    http_get=None,
) -> List[Dict]:
    """
    Downloads each {name, url} or {name, source_url} attachment and uploads
    it to Neon Object Storage.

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
            storage.upload(storage_path, response.content, content_type=content_type)
        except Exception as e:
            logger.error(f"Error uploading attachment {storage_path}: {e}")
            continue

        mirrored.append(
            {
                "name": name,
                "source_url": source_url,
                "storage_path": storage_path,
                "storage_url": storage.public_url(storage_path),
            }
        )

    return mirrored
