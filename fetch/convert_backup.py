"""One-off: build data/kommuner.json from the old backend's backup.

The backup (backend/backups/municipality_urls.json) is the last copy of each
Kommun's feed configuration and Tröskel from Neon. Re-running this on the same
backup rewrites the same file, so it gives no diff.

Usage (from the repo root):
    python fetch/convert_backup.py
"""

from __future__ import annotations

import json

from kommuner import REPO_ROOT, write

BACKUP_PATH = REPO_ROOT / "backend" / "backups" / "municipality_urls.json"

PROVIDER_BY_BACKUP_PROVIDER = {"url": "standard", "api": "goteborg"}


def convert(backup: dict) -> list[dict]:
    if backup["unresolved_safe_names"]:
        raise ValueError(
            f"backup has unresolved Kommuner: {backup['unresolved_safe_names']}"
        )
    kommuner = [
        _convert_kommun(kommun_id, entry)
        for kommun_id, entry in backup["municipalities"].items()
    ]
    return sorted(kommuner, key=lambda kommun: kommun["id"])


def _convert_kommun(kommun_id: str, entry: dict) -> dict:
    kommun = {
        "id": kommun_id,
        "name": entry["proper_name"],
        "provider": PROVIDER_BY_BACKUP_PROVIDER[entry["provider"]],
    }
    if entry["base_url"] is not None:
        kommun["base_url"] = entry["base_url"]
    if entry["service_number"] is not None:
        kommun["service_number"] = entry["service_number"]
    # The backup stores an unknown threshold as 0.
    if entry["voting_threshold"]:
        kommun["troskel"] = {
            "votes": entry["voting_threshold"],
            "kind": "verifierad"
            if entry["voting_threshold_manually_verified"]
            else "uppskattad",
        }
    return kommun


def main() -> None:
    backup = json.loads(BACKUP_PATH.read_bytes().decode("utf-8"))
    write(convert(backup))


if __name__ == "__main__":
    main()
