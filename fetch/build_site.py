"""The build step: turn data/ into the derived files the page reads.

Writes site/kommuner.json, one entry per Kommun with its id, name, Förslag
count and Senast hämtad (null for a Kommun never fetched), sorted by id. The
page and its CSS and JavaScript under site/ are committed; the files written
here are not: the nightly workflow builds them before it deploys site/
(ADR-0007), and .gitignore keeps them out of git.

Usage (from the repo root):
    python fetch/build_site.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import forslag as forslag_files
import kommuner as kommun_list

SITE_DIR = kommun_list.REPO_ROOT / "site"


def kommun_overview(kommuner: list[dict], forslag_dir: Path) -> list[dict]:
    overview = []
    for kommun in sorted(kommuner, key=lambda kommun: kommun["id"]):
        path = forslag_files.path_for(kommun["id"], forslag_dir)
        count = len(forslag_files.load(kommun["id"], forslag_dir)) if path.exists() else 0
        overview.append(
            {
                "id": kommun["id"],
                "name": kommun["name"],
                "forslag": count,
                "senast_hamtad": kommun.get("senast_hamtad"),
            }
        )
    return overview


def build(
    *,
    kommuner_path: Path = kommun_list.KOMMUNER_PATH,
    forslag_dir: Path = forslag_files.FORSLAG_DIR,
    site_dir: Path = SITE_DIR,
) -> None:
    overview = kommun_overview(kommun_list.load(kommuner_path), forslag_dir)
    site_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(overview, ensure_ascii=False, separators=(",", ":")) + "\n"
    (site_dir / "kommuner.json").write_bytes(text.encode("utf-8"))


def main() -> int:
    build()
    print(f"Built {SITE_DIR / 'kommuner.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
