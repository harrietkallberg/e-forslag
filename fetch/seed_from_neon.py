"""One-off: seed data/forslag/ with every Förslag Neon holds.

Reads every Förslag from Neon and writes one file per Kommun in the committed
Kommun list (ADR-0008). Only what the Kommun published is carried over: the
old system's summary, concerns, Ämne, storage links and update timestamps are
not, and no Förslag gets a last-seen date or the Ej längre listad mark; the
nightly fetch sets both (ADR-0010). A Kommun with no Förslag in Neon gets no
file. Re-running on the same Neon data rewrites the same files, so it gives no
diff. Nothing in Neon is changed.

Usage (from the repo root, with psycopg installed):
    DATABASE_URL=postgresql://... python fetch/seed_from_neon.py
"""

from __future__ import annotations

import datetime
import os
from collections.abc import Iterable

import forslag as forslag_files
import kommuner

QUERY = """
    SELECT municipality_safe_name, matter_id, title, description, send_to,
           end_date, votes, raw_decision, voting_active, rostlank, files
    FROM proposals
"""


def to_forslag(row: dict) -> dict:
    return {
        "id": row["matter_id"],
        "title": row["title"],
        "body": row["description"],
        "recipient": row["send_to"],
        "end_date": _utc_date(row["end_date"]),
        "votes": row["votes"],
        "etikett": row["raw_decision"],
        "voting_open": row["voting_active"],
        "link": row["rostlank"],
        "attachments": [
            {"name": file["name"], "url": file["source_url"]}
            for file in row["files"] or []
            # Only the Kommun's own link is kept; storage copies are not (ADR-0006).
            if file.get("source_url")
        ],
    }


def _utc_date(moment: datetime.datetime | None) -> str | None:
    if moment is None:
        return None
    return moment.astimezone(datetime.timezone.utc).date().isoformat()


def seed(rows: Iterable[dict], kommun_ids: set[str]) -> dict[str, list[dict]]:
    """Group Neon rows into each listed Kommun's Förslag, sorted by id."""
    by_kommun: dict[str, list[dict]] = {}
    for row in rows:
        by_kommun.setdefault(row["municipality_safe_name"], []).append(to_forslag(row))
    unlisted = sorted(set(by_kommun) - kommun_ids)
    if unlisted:
        raise ValueError(f"Neon has Förslag of Kommuner not in the list: {unlisted}")
    return {
        kommun_id: sorted(forslag, key=forslag_files.sort_key)
        for kommun_id, forslag in sorted(by_kommun.items())
    }


def main() -> None:
    import psycopg
    from psycopg.rows import dict_row

    kommun_ids = {kommun["id"] for kommun in kommuner.load()}
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as connection:
        # Read only: the seed must not change anything in Neon.
        connection.read_only = True
        rows = connection.execute(QUERY).fetchall()
    files = seed(rows, kommun_ids)
    for kommun_id, forslag in files.items():
        forslag_files.write(kommun_id, forslag)
    print(f"Wrote {sum(map(len, files.values()))} Förslag in {len(files)} files.")


if __name__ == "__main__":
    main()
