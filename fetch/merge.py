"""How one night's feeds change a Kommun's stored Förslag.

Pure: it reads what is stored and what the feeds list, and returns the new
list; fetching is the caller's.

- A listed Förslag that is new is added; one already stored gets the listed
  title, votes, Etikett, end date and open state, and its recipient when the
  Kommun's list gives one (Göteborg's does; the standard feeds don't).
- Details (body, attachments) are fetched for Förslag that are new, open, or
  were open when last stored (just closed: when the Kommun writes its answer).
  Other closed Förslag keep their stored details. A failed detail fetch keeps
  the stored details too, and marks the Förslag details_pending so later
  nights try again until a fetch succeeds; the mark goes with that success.
- A stored Förslag the feeds no longer list is kept and marked Ej längre
  listad, with the Kommun's previous Senast hämtad as its last-seen date
  (ADR-0004, ADR-0010). One already marked keeps its first last-seen date.
- A Förslag that is listed again loses the mark.

Nothing here writes a value that changes every night on its own, so unchanged
feeds give unchanged Förslag (ADR-0010).
"""

from __future__ import annotations

from collections.abc import Callable

LISTED_FIELDS = ("title", "votes", "etikett", "end_date", "voting_open")
# Taken from the list only when the provider's list has it.
LISTED_IF_GIVEN = ("recipient",)
DETAIL_FIELDS = ("body", "attachments")
EJ_LANGRE_LISTAD = "ej_langre_listad"
DETAILS_PENDING = "details_pending"

# Given a Förslag id, its details, or an exception when the page failed.
FetchDetails = Callable[[str], dict]


def merge(
    stored: list[dict],
    listed: list[dict],
    *,
    link_for: Callable[[str], str],
    fetch_details: FetchDetails,
    previous_senast_hamtad: str | None,
) -> tuple[list[dict], list[str]]:
    """The Kommun's Förslag after this fetch, and the ids whose details failed."""
    by_id = {forslag["id"]: forslag for forslag in stored}
    # A Förslag in both feeds counts once; the archived row, listed last, wins.
    listed_by_id = {item["id"]: item for item in listed}

    merged = []
    failed_details = []
    for forslag_id, item in listed_by_id.items():
        old = by_id.get(forslag_id)
        if old is None:
            forslag = {
                "id": forslag_id,
                "body": None,
                "recipient": None,
                "link": link_for(forslag_id),
                "attachments": [],
            }
        else:
            forslag = {k: v for k, v in old.items() if k != EJ_LANGRE_LISTAD}
        forslag.update({field: item[field] for field in LISTED_FIELDS})
        forslag.update({field: item[field] for field in LISTED_IF_GIVEN if field in item})

        if (
            old is None
            or item["voting_open"]
            or old.get("voting_open")
            or old.get(DETAILS_PENDING)
        ):
            try:
                details = fetch_details(forslag_id)
            except Exception:
                failed_details.append(forslag_id)
                forslag[DETAILS_PENDING] = True
            else:
                forslag.update({field: details[field] for field in DETAIL_FIELDS})
                forslag.pop(DETAILS_PENDING, None)
        merged.append(forslag)

    for forslag_id, old in by_id.items():
        if forslag_id in listed_by_id:
            continue
        forslag = dict(old)
        if EJ_LANGRE_LISTAD not in forslag:
            forslag[EJ_LANGRE_LISTAD] = {"last_seen": previous_senast_hamtad}
        merged.append(forslag)

    return merged, failed_details
