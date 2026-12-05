"""The nightly fetch: bring every Kommun's Förslag up to date.

For each Kommun in data/kommuner.json it lists the Förslag its provider lists
now (both feeds of a standard-provider Kommun, the statistics API for
Göteborg), merges them into data/forslag/<kommun-id>.json (see merge.py), and
sets the Kommun's Senast hämtad to today.

A Kommun fails when a feed errors, or when the feeds list nothing although the
Kommun has stored Förslag. Göteborg also fails without its API key, read from
GOTEBORG_API_KEY, and any Kommun fails whose provider is unknown. A failed
Kommun keeps its file and its Senast hämtad untouched (ADR-0005). The run
prints a summary and exits with failure only when more than a third of the
Kommuner failed; the others are written either way. Committing the result is the nightly workflow's job.

Usage (from the repo root):
    python fetch/nightly_fetch.py
"""

from __future__ import annotations

import datetime
import logging
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import requests

import forslag as forslag_files
import goteborg_api
import kommuner as kommun_list
import standard_feeds
from merge import merge


@dataclass
class Provider:
    """How to fetch the Kommuner of one provider."""

    # The Kommun's Förslag as listed now; raises when the listing fails.
    fetch_listed: Callable[[dict], list[dict]]
    # Given the Kommun and a listed Förslag, its details; raises on failure.
    fetch_details: Callable[[dict, dict], dict]
    # Given the Kommun and a Förslag id, the link to it on the Kommun's site.
    link_for: Callable[[dict, str], str | None]


STANDARD = Provider(
    fetch_listed=standard_feeds.fetch_listed,
    fetch_details=lambda kommun, item: standard_feeds.fetch_details(
        kommun["base_url"], item["id"]
    ),
    link_for=lambda kommun, forslag_id: standard_feeds.forslag_link(
        kommun["base_url"], forslag_id
    ),
)


def goteborg(
    api_key: str | None,
    *,
    http_get: goteborg_api.HttpGet = requests.get,
    sleep: Callable[[float], None] = time.sleep,
) -> Provider:
    return Provider(
        fetch_listed=lambda kommun: goteborg_api.fetch_listed(
            api_key, http_get=http_get, sleep=sleep
        ),
        fetch_details=lambda kommun, item: goteborg_api.fetch_details(
            item["id"], item["status"], http_get=http_get, sleep=sleep
        ),
        # Göteborg's link rule is its own ticket (#96); until then, none.
        link_for=lambda kommun, forslag_id: None,
    )


@dataclass
class Outcome:
    kommun_id: str
    error: str | None = None
    forslag: int = 0
    failed_details: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.error is None


@dataclass
class Run:
    outcomes: list[Outcome]

    @property
    def failed(self) -> list[Outcome]:
        return [outcome for outcome in self.outcomes if not outcome.ok]

    @property
    def succeeded(self) -> bool:
        """False when more than a third of the Kommuner failed (ADR-0005)."""
        return len(self.failed) * 3 <= len(self.outcomes)

    def summary(self) -> str:
        ok = [outcome for outcome in self.outcomes if outcome.ok]
        lines = [f"Fetched {len(ok)} of {len(self.outcomes)} Kommuner."]
        for outcome in ok:
            line = f"  ok      {outcome.kommun_id}: {outcome.forslag} Förslag"
            if outcome.failed_details:
                line += f", details failed for {', '.join(outcome.failed_details)}"
            lines.append(line)
        for outcome in self.failed:
            lines.append(f"  FAILED  {outcome.kommun_id}: {outcome.error}")
        if not self.succeeded:
            lines.append("More than a third of the Kommuner failed.")
        return "\n".join(lines)


def run(
    *,
    today: str,
    providers: dict[str, Provider],
    kommuner_path: Path = kommun_list.KOMMUNER_PATH,
    forslag_dir: Path = forslag_files.FORSLAG_DIR,
) -> Run:
    """Fetch every Kommun and write the ones that succeed."""
    kommuner = kommun_list.load(kommuner_path)
    outcomes = []
    for kommun in kommuner:
        provider = providers.get(kommun["provider"])
        if provider is None:
            outcome = Outcome(kommun["id"], error=f"unknown provider {kommun['provider']!r}")
        else:
            outcome = _fetch_kommun(kommun, provider, forslag_dir)
        if outcome.ok:
            kommun["senast_hamtad"] = today
        outcomes.append(outcome)
    kommun_list.write(kommuner, kommuner_path)
    return Run(outcomes)


def _fetch_kommun(kommun: dict, provider: Provider, forslag_dir: Path) -> Outcome:
    kommun_id = kommun["id"]
    path = forslag_files.path_for(kommun_id, forslag_dir)
    stored = forslag_files.load(kommun_id, forslag_dir) if path.exists() else []
    try:
        listed = provider.fetch_listed(kommun)
    except Exception as error:
        return Outcome(kommun_id, error=f"feed failed: {error}")
    if not listed and stored:
        # Most likely the Kommun's site, not the Kommun removing everything
        # (ADR-0004): treat it as a failed fetch.
        return Outcome(kommun_id, error="feeds listed no Förslag")

    listed_by_id = {item["id"]: item for item in listed}
    merged, failed_details = merge(
        stored,
        listed,
        link_for=lambda forslag_id: provider.link_for(kommun, forslag_id),
        fetch_details=lambda forslag_id: provider.fetch_details(
            kommun, listed_by_id[forslag_id]
        ),
        previous_senast_hamtad=kommun.get("senast_hamtad"),
    )
    if merged:
        forslag_files.write(kommun_id, merged, forslag_dir)
    return Outcome(kommun_id, forslag=len(merged), failed_details=failed_details)


def main() -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    providers = {
        "standard": STANDARD,
        "goteborg": goteborg(os.environ.get(goteborg_api.API_KEY_ENV)),
    }
    result = run(today=today, providers=providers)
    print(result.summary())
    return 0 if result.succeeded else 1


if __name__ == "__main__":
    sys.exit(main())
