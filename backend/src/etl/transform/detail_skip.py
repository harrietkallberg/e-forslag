"""Whether a Förslag's detail page still has to be fetched (ADR 0013).

The detail page is the sync's whole cost. Both list feeds together are two
cheap HTTP calls per Kommun; the per-Förslag `show/{matter_id}` page is one
rate-limited round trip each, measured at ~1.58s, and nationally there are
7,686 of them. This module holds the one question that decides whether to
spend one.

**It lives in `transform/`, not `extract/`, because it is a comparison rather
than a fetch.** It asks whether a feed item and a stored row say the same
thing, which means reading the feed item the way the pipeline will *write* it —
through `normalize_for_db`. Putting it here keeps `extract/` from importing
`transform/`, and more usefully keeps this file from re-encoding which raw feed
key means "title". `normalize_for_db` owns that mapping (`raw.get("title") or
raw.get("Rubrik")`, and `to_ts` for dates); a second copy here would drift
silently, and silently towards trusting a comparison of two Nones.

**The default is to fetch.** Every helper fails towards `True`: an unparseable
date, an absent stored row, a field that cannot be compared — all mean fetch,
because a needless fetch costs a round trip and a wrongly skipped one costs a
stale `description` nobody notices.

**`votes` is deliberately not compared.** It comes from the list feed and is
upserted regardless, so a Förslag whose vote count moved still gets its new
count written — it just does not get its detail page re-read for it. Votes are
the most frequently changing value in the corpus; comparing them would make the
skip apply to almost nothing.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Mapping, Optional

from etl.transform.normalize import normalize_for_db

# Compared as `normalize_for_db` writes them, against the same columns on the
# stored row. `end_date` is compared too, but through `_instant` rather than as
# text — see `should_fetch_details`.
COMPARED_COLUMNS = ("title", "raw_decision")


def _text(value: object) -> Optional[str]:
    """One string form for a text column, or None. Deliberately not stripped —
    trimming would make more pairs compare equal, and equal means *skip*."""
    if value is None:
        return None
    return str(value)


def _instant(value: object) -> Optional[str]:
    """An `end_date` from either side of the comparison, in one comparable form.

    The two sides arrive differently even after normalization. The feed side is
    the ISO text `normalize_for_db` produced and will write; the stored side is
    whatever the `TIMESTAMPTZ` column hands back — a `datetime` from Postgres,
    and the text it was seeded with from the in-memory store tests use. Pulling
    both to naive UTC text is what makes them the same thing.

    Text that neither branch can parse comes back tagged, so it can only ever
    equal the identical unparsed text on the other side. Two sides agreeing on
    a string this function does not understand have still not changed.
    """
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        moment = value
    else:
        try:
            moment = datetime.fromisoformat(str(value).strip().rstrip("Z"))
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
    3. neither the incoming list item nor the stored row is `voting_active`;
    4. `title`, `raw_decision` and `end_date` are unchanged against the stored
       row. These are what a Kommun editing a Förslag moves; an edit that moves
       none of them is the residual risk the ADR accepts.

    Condition 3 reads *both* sides on purpose. A Förslag that has just closed is
    `voting_active` in the database and absent from the active feed, and that
    transition is exactly when its decision and its Bifogade filer are written.

    `full_refetch` is the `--full` escape hatch: True unconditionally, for when
    a Kommun is known to have rewritten its archive in place.
    """
    if full_refetch:
        return True
    if not existing:
        return True
    if existing.get("content_hash") is None:
        return True

    # Through the same function that will write these columns, so what is
    # compared is what the sync would store against what it stored last time —
    # not one module's reading of the feed against another's.
    incoming = normalize_for_db(item, municipality_safe_name="", base_url=None)

    if incoming.get("voting_active") or existing.get("voting_active"):
        return True
    for column in COMPARED_COLUMNS:
        if _text(incoming.get(column)) != _text(existing.get(column)):
            return True
    return _instant(incoming.get("end_date")) != _instant(existing.get("end_date"))
