"""The committed Kommun list, data/kommuner.json: every Kommun the fetch reads.

Each entry has the Kommun id, its display name and its provider: "standard"
for the e-förslag feeds most Kommuner share, which also need a base_url and a
service_number, or "goteborg" for Göteborg's statistics API, which needs
neither. A Kommun whose Tröskel is known has a troskel with its vote count and
whether it is "verifierad" or "uppskattad"; one whose Tröskel isn't known has
no troskel at all. A Kommun fetched successfully at least once has its
senast_hamtad date (YYYY-MM-DD), set by the nightly fetch (ADR-0010).

The file is always written through render(), sorted by id with sorted keys, so
rewriting an unchanged list gives no diff (ADR-0001).
"""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
KOMMUNER_PATH = REPO_ROOT / "data" / "kommuner.json"


def render(kommuner: list[dict]) -> str:
    ordered = sorted(kommuner, key=lambda kommun: kommun["id"])
    return json.dumps(ordered, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def load(path: Path = KOMMUNER_PATH) -> list[dict]:
    return json.loads(path.read_bytes().decode("utf-8"))


def write(kommuner: list[dict], path: Path = KOMMUNER_PATH) -> None:
    # Bytes, not text, so Windows doesn't turn the newlines into CRLF.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(render(kommuner).encode("utf-8"))
