"""Göteborg's sources: one statistics API, and one detail page per Förslag.

Ported from the old backend's `etl/extract/gbg_fetch.py`, with everything that
served Neon left behind (ADR-0009).

Göteborg serves no list feeds. `/api/matterstatistic` returns every Förslag,
open and closed, in one call authenticated with an API key. It gives title,
end date, votes, Etikett (`Resultat`), recipient (`Lämnas_till`) and Status,
but not the body. The body is only on the Förslag's public page, under the
label "Hela förslaget".

The page to ask depends on the Förslag's Status: the portal splits Förslag
across three feeds, and a Förslag renders on exactly one. Asking the wrong
feed answers 200 with "Ogiltigt ärende", not an error, so a page without the
body label is never read as "this Förslag has no body".

Only the body is read from the page. It also shows the submitter's name
("Registrerat av"), which is never parsed and never stored.

Errors are raised, never softened: a failed API call makes Göteborg fail
(ADR-0005), and the caller decides what a failed detail page means.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable

import requests
from bs4 import BeautifulSoup

from standard_feeds import (
    DETAIL_PAGE_PAUSE,
    LIST_FEED_RETRY_WAITS,
    is_transient,
    text_with_line_breaks,
    to_date,
    to_int,
)

logger = logging.getLogger(__name__)

API_KEY_ENV = "GOTEBORG_API_KEY"
API_URL = "https://eforslag.goteborg.se/api/matterstatistic"
DETAIL_URL = "https://eforslag.goteborg.se/ViewFeedBasic.aspx?FeedId={feed_id}&ItemId={forslag_id}"

OPEN_STATUS = "Samlar underskrifter"

# The feed each known Status renders on.
FEED_ID_BY_STATUS = {
    OPEN_STATUS: 1,  # Aktuella förslag
    "Godkänd arkiverad": 2,  # Arkiverade förslag
    "Inväntar beslut från nämnd": 3,  # Förslag under behandling
}

# Tried in turn for a Status not seen before: Göteborg can add one, and a new
# label must not cost every Förslag carrying it its body.
ALL_FEED_IDS = (1, 3, 2)

BODY_LABEL = "Hela förslaget"

HttpGet = Callable[..., requests.Response]


def fetch_listed(
    api_key: str | None,
    *,
    http_get: HttpGet = requests.get,
    sleep: Callable[[float], None] = time.sleep,
) -> list[dict]:
    """Every Förslag the statistics API lists now.

    Each has id, title, end_date, votes, etikett, voting_open, recipient and
    status. Raises without an API key, when the call fails, and when the API
    lists Förslag of which none is usable.
    """
    if not api_key:
        raise ValueError(f"{API_KEY_ENV} is not set")
    matters = _get_matters(api_key, http_get, sleep)
    listed = parse_matters(matters)
    if matters and not listed:
        raise ValueError("Invalid statistics API answer: no usable Förslag")
    return listed


def _get_matters(api_key: str, http_get: HttpGet, sleep) -> list:
    attempts = len(LIST_FEED_RETRY_WAITS) + 1
    for attempt in range(1, attempts + 1):
        try:
            response = http_get(API_URL, headers={"x-apikey": api_key}, timeout=30)
            response.raise_for_status()
            break
        except Exception as error:
            if attempt == attempts or not is_transient(error):
                raise
            wait = LIST_FEED_RETRY_WAITS[attempt - 1]
            logger.warning(
                "Göteborg API failed on attempt %d of %d (%s); retrying in %ss",
                attempt, attempts, error, wait,
            )
            sleep(wait)
    data = response.json()
    matters = data.get("Matter") if isinstance(data, dict) else None
    if not isinstance(matters, list):
        raise ValueError("Invalid statistics API answer: expected a Matter list")
    return matters


def parse_matters(matters: list) -> list[dict]:
    """The API's matters as Förslag fields. Matters without an id are skipped."""
    listed = []
    for matter in matters:
        if not isinstance(matter, dict) or matter.get("MatterId") is None:
            continue
        forslag_id = str(matter["MatterId"]).strip()
        if not forslag_id:
            continue
        status = (matter.get("Status") or "").strip()
        listed.append(
            {
                "id": forslag_id,
                "title": matter.get("Rubrik"),
                "end_date": to_date(matter.get("Slutdatum")),
                "votes": to_int(matter.get("Röster")),
                # Verbatim, as the Kommun wrote it (ADR-0002).
                "etikett": matter.get("Resultat"),
                "voting_open": status == OPEN_STATUS,
                "recipient": matter.get("Lämnas_till"),
                # Only for choosing the detail page; merge does not store it.
                "status": status,
            }
        )
    return listed


def feed_ids_for(status: str) -> tuple[int, ...]:
    """The feed to ask for a Förslag with this Status, or all three if it is new."""
    known = FEED_ID_BY_STATUS.get(status)
    if known is not None:
        return (known,)
    logger.warning("Unknown Göteborg Status %r: trying every feed for its page", status)
    return ALL_FEED_IDS


def detail_url(feed_id: int, forslag_id: str) -> str:
    return DETAIL_URL.format(feed_id=feed_id, forslag_id=forslag_id)


def fetch_details(
    forslag_id: str,
    status: str,
    *,
    http_get: HttpGet = requests.get,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """A Förslag's body, read from its page. Raises when no page gives one.

    Göteborg's pages list no attachments, so this gives none.
    """
    last_error: Exception | None = None
    for feed_id in feed_ids_for(status):
        sleep(DETAIL_PAGE_PAUSE)
        try:
            response = http_get(detail_url(feed_id, forslag_id), timeout=30)
            response.raise_for_status()
        except Exception as error:
            last_error = error
            continue
        body = page_body(response.text)
        if body is not None:
            return {"body": body or None, "attachments": []}
        # "Ogiltigt ärende" (the Förslag is on another feed), or a page that
        # rendered without its body label. Either way not a body; a renamed
        # label must not blank every stored body.
    if last_error is not None:
        raise last_error
    raise ValueError(f"No page of Göteborg Förslag {forslag_id} has {BODY_LABEL!r}")


def page_body(html: str) -> str | None:
    """The text under the page's body label, or None when it has no such label.

    Each field is a `div.field` holding a `div.title` (the label) and a
    `div.value`. Found by its label, so a field added above it moves nothing;
    no other field's value is read.
    """
    soup = BeautifulSoup(html, "lxml")
    for field in soup.select("div.field"):
        title = field.find("div", class_="title")
        value = field.find("div", class_="value")
        if title is None or value is None:
            continue
        if " ".join(title.get_text(" ").split()) == BODY_LABEL:
            return text_with_line_breaks(value)
    return None
