"""Whether a Förslag's detail page still has to be fetched (ADR 0013).

The detail page is the sync's whole cost. Both list feeds together are two
cheap HTTP calls per Kommun; the per-Förslag `show/{matter_id}` page is one
rate-limited round trip each, and nationally there are 7,686 of them. This
module holds the one question that decides whether to spend one.

**The default is to fetch.** Every helper here fails towards `True`: an
unparseable date, an absent stored row, a field we cannot compare — all of them
mean fetch, because a needless fetch costs half a second and a wrongly skipped
one costs a stale `description` nobody notices. There is exactly one path to
`False`, and it is spelled out in `should_fetch_details`.

**`votes` is deliberately not one of the compared fields.** It comes from the
list feed and is upserted regardless of what happens here, so a Förslag whose
vote count moved still gets its new count written — it just does not get its
detail page re-read for it. Votes moving is the single most common change in
the corpus and it says nothing about the description.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Mapping, Optional

from etl.transform.normalize import to_ts

# The list-feed fields an edit to a Förslag would have to move. Compared
# against the stored row; any difference forces a fetch.
COMPARED_LIST_FIELDS = ("title", "raw_decision")


def _text(value: object) -> Optional[str]:
    """One string form for a text field, or None. Deliberately not stripped —
    trimming would make more pairs compare equal, and equal means *skip*."""
    if value is None:
        return None
    return str(value)


def _instant(value: object) -> object:
    """`end_date` from either side of the comparison, in one comparable form.

    The two sides arrive differently: the feed gives the string
    `normalize_for_db` will parse, and the stored row gives back whatever
    Postgres made of that string in a `TIMESTAMPTZ`. Parsing the feed value
    with `to_ts` — normalize's own parser, not a second opinion — and pulling
    both to naive UTC is what makes them the same thing.

    A value neither branch can parse is returned as its own raw text, which
    cannot equal the `datetime` the column yields, so it forces a fetch.
    """
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        moment = value
    else:
        stamped = to_ts(str(value))
        if stamped is None:
            return f"unparsed:{value}"
        try:
            moment = datetime.fromisoformat(stamped.rstrip("Z"))
        except ValueError:
            return f"unparsed:{value}"
    if moment.tzinfo is not None:
        moment = moment.astimezone(timezone.utc).replace(tzinfo=None)
    return moment.isoformat()


def should_fetch_details(
    item: Mapping,
    existing: Optional[Mapping],
    *,
    full_refetch: bool = False,
) -> bool:
    """True when this Förslag's detail page has to be read again.

    False — the skip — only when all four of ADR 0013's conditions hold:

    1. a row already exists for `(municipality_safe_name, matter_id)`;
    2. that row has a `content_hash`, so its details were fetched successfully
       at least once and what is stored is a real answer rather than an absence;
    3. neither the incoming list item nor the stored row is `voting_active` —
       an **Aktivt förslag** is still being edited, and its Bifogade filer are
       the only ones a visitor can see;
    4. `title`, `raw_decision` and `end_date` are unchanged against the stored
       row. These are what a Kommun editing a Förslag moves; a detail-page edit
       that moves none of them is the residual risk the ADR accepts.

    `full_refetch` is the `--full` escape hatch: it answers True unconditionally,
    for when a Kommun is known to have rewritten its archive in place.
    """
    if full_refetch:
        return True
    if not existing:
        return True
    if existing.get("content_hash") is None:
        return True
    if item.get("voting_active") or existing.get("voting_active"):
        return True
    for field in COMPARED_LIST_FIELDS:
        if _text(item.get(field)) != _text(existing.get(field)):
            return True
    return _instant(item.get("end_date")) != _instant(existing.get("end_date"))
