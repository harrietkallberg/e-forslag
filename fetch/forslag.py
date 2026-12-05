"""The committed Förslag files: data/forslag/<kommun-id>.json, one per Kommun.

Each file is a list of that Kommun's Förslag. A Förslag has its id at the
Kommun, title, body, recipient, end date (YYYY-MM-DD), votes, Etikett verbatim
(ADR-0002), whether voting is open, the link to it on the Kommun's site, and
its attachments as links to the Kommun's own files (ADR-0006). A value the
Kommun hasn't given is null. A Förslag the Kommun's feeds no longer list also
has ej_langre_listad: {"last_seen": date or null}, the Kommun's last Senast
hämtad that still listed it (ADR-0004, ADR-0010). A Förslag whose details
(body, attachments) could not be fetched has details_pending: true until a
later fetch of them succeeds.

A file is always written through render(), sorted by id with sorted keys, so
rewriting unchanged Förslag gives no diff (ADR-0001, ADR-0010).
"""

from __future__ import annotations

import json
from pathlib import Path

from kommuner import REPO_ROOT

FORSLAG_DIR = REPO_ROOT / "data" / "forslag"


def sort_key(forslag: dict) -> tuple:
    # Ids are numbers at most Kommuner; sort those as numbers so "9" comes
    # before "100", and any other id after them as text.
    forslag_id = forslag["id"]
    if forslag_id.isdigit():
        return (0, int(forslag_id), forslag_id)
    return (1, 0, forslag_id)


def render(forslag: list[dict]) -> str:
    ordered = sorted(forslag, key=sort_key)
    return json.dumps(ordered, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def path_for(kommun_id: str, directory: Path = FORSLAG_DIR) -> Path:
    return directory / f"{kommun_id}.json"


def load(kommun_id: str, directory: Path = FORSLAG_DIR) -> list[dict]:
    return json.loads(path_for(kommun_id, directory).read_bytes().decode("utf-8"))


def write(kommun_id: str, forslag: list[dict], directory: Path = FORSLAG_DIR) -> None:
    # Bytes, not text, so Windows doesn't turn the newlines into CRLF.
    directory.mkdir(parents=True, exist_ok=True)
    path_for(kommun_id, directory).write_bytes(render(forslag).encode("utf-8"))
