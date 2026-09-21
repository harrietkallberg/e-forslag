"""Göteborg's two sources: one statistics API, and one detail page per Förslag.

Göteborg is the only Kommun that does not serve list feeds. `/api/matterstatistic`
returns the whole corpus in a single authenticated call — every Förslag, active
and archived alike — so there is no active/archived split to fetch and no
archived feed that can fail. What that call does *not* carry is the proposal
text: it gives `Rubrik` and `Sammanfattning`, never the body. The body lives
only on the public matter page, under the label **Hela förslaget**.

That is why this module has a detail fetch at all. Before it, every Göteborg
row reached the database with `description` NULL — 1,746 of them, which was
every description-less row in the corpus.

**Which page a Förslag is on is decided by its Status.** The portal splits its
matters across three feeds, and a matter renders on exactly one of them;
asking the wrong feed returns HTTP 200 with "Ogiltigt ärende", not an error.
A naive `FeedId=1` fetch would therefore look like it worked and silently
return nothing for 98% of the corpus.

**Only the description is read.** The page also shows `Röstmål` (the Kommun's
stated Tröskel), coordinates, and `Registrerat av` — the submitter's *name*.
`_DESCRIPTION_LABEL` is the only field this module looks for, so the name is
never parsed, never normalized and never stored. Anything else that page
offers is a separate product decision, not a side effect of reading text.
"""

import logging
import time
from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Optional, Sequence

import requests
from bs4 import BeautifulSoup
from tqdm import tqdm

from etl.extract.html_text import text_with_structural_line_breaks
from etl.transform.detail_skip import should_fetch_details

logger = logging.getLogger(__name__)

API_URL = "https://eforslag.goteborg.se/api/matterstatistic"
DETAIL_URL = "https://eforslag.goteborg.se/ViewFeedBasic.aspx?FeedId={feed_id}&ItemId={matter_id}"

ACTIVE_STATUS = "Samlar underskrifter"

#: The portal's three feeds, by the `Status` the statistics API reports.
#: Measured against the live corpus: 35 `Samlar underskrifter`, 1,685
#: `Godkänd arkiverad`, 17 `Inväntar beslut från nämnd`, and every one of them
#: renders on exactly the feed below and on no other.
FEED_ID_BY_STATUS = {
    ACTIVE_STATUS: 1,                 # Aktuella förslag
    "Godkänd arkiverad": 2,           # Arkiverade förslag
    "Inväntar beslut från nämnd": 3,  # Förslag under behandling
}

#: Tried in turn for a Status this module has not seen before. Göteborg can add
#: one — the vocabulary is theirs — and a new label must not silently cost every
#: Förslag carrying it its description. Three requests spent on an unknown
#: Status is the cheapest way to keep failing towards a fetch.
_FEED_IDS = (1, 3, 2)

_DESCRIPTION_LABEL = "Hela förslaget"

_DETAIL_RATE_LIMIT_SECONDS = 0.5


@dataclass(frozen=True)
class GoteborgSyncFetch:
    """Mirrors `url_fetch.MunicipalitySyncFetch` so the sync can treat both alike."""

    proposals: List[Dict]
    active_matter_ids: frozenset
    archived_matter_ids: frozenset
    orphan_stamp_allowed: bool


def fetch_goteborg(api_key: str) -> List[Dict]:
    """
    Fetch raw Göteborg API data (all proposals).
    Soft-fails to [] for ad-hoc analysis scripts.
    """
    try:
        return _fetch_goteborg_raising(api_key)
    except Exception as e:
        logger.error(f"Failed to fetch Göteborg data: {e}")
        return []


def _fetch_goteborg_raising(api_key: str) -> List[Dict]:
    r = requests.get(API_URL, headers={"x-apikey": api_key}, timeout=15)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict) and "Matter" in data:
        return data["Matter"]
    return data if isinstance(data, list) else []


def fetch_goteborg_unified(api_key: str) -> List[Dict]:
    """
    Fetch and prepare Göteborg proposals for normalization.
    Raises on HTTP/parse failure so sync cannot mass-Avslutade on outage.
    """
    all_data = _fetch_goteborg_raising(api_key)
    processed_proposals = []

    for item in all_data:
        status = item.get("Status", "").strip()
        is_active = (status == ACTIVE_STATUS)

        # We simplify the item so it looks like the URL-based fetchers
        # Logic mapping happens later in the sync normalize path.
        processed_item = dict(item)
        processed_item['voting_active'] = is_active

        # Map their specific field name 'Resultat' to our internal 'raw_decision'
        processed_item['raw_decision'] = item.get("Resultat")

        processed_proposals.append(processed_item)

    return processed_proposals


def feed_ids_for_status(status: Optional[str]) -> Sequence[int]:
    """The feed to ask for this Status, or all three when the Status is new."""
    known = FEED_ID_BY_STATUS.get((status or "").strip())
    if known is not None:
        return (known,)
    if status:
        logger.warning(
            "Unknown Göteborg Status %r — probing all feeds for its detail page. "
            "If this label is real, add it to FEED_ID_BY_STATUS.",
            status,
        )
    return _FEED_IDS


def _detail_fields(html: str) -> Dict[str, str]:
    """The page's label-to-value pairs, or {} when the matter is not on this feed.

    The portal renders each field as `div.field` wrapping a `div.title` (the
    label) and a `div.value`. Keying on the label rather than on position or on
    the ASP.NET control ids (`..._PField_3`) means a field being added above
    this one does not move the description out from under us.
    """
    soup = BeautifulSoup(html, "lxml")
    fields: Dict[str, str] = {}
    for field in soup.select("div.field"):
        title = field.find("div", class_="title")
        value = field.find("div", class_="value")
        if title is None or value is None:
            continue
        label = " ".join(title.get_text(" ").split())
        if label:
            fields[label] = text_with_structural_line_breaks(value)
    return fields


def fetch_goteborg_details(
    matter_id: str,
    status: Optional[str] = None,
    *,
    http_get=None,
    strict: bool = False,
    sleep=None,
) -> Optional[Dict]:
    """Read one Förslag's `Hela förslaget` off its matter page.

    Returns `{"description": ...}` on success, or None when the body could not
    be read — the same contract as `url_fetch.fetch_proposal_details`, so
    `_detail_fetch_succeeded=False` keeps its meaning: we asked and know less
    than we did, so stored text is preserved rather than overwritten.

    **A page that renders without the body label counts as "could not read",
    not as "this Förslag has no body."** See the comment at the `continue`
    below: the difference is one upstream rename away from blanking the whole
    corpus, and only one of the two readings is recoverable.
    """
    get = http_get or requests.get
    pause = sleep if sleep is not None else time.sleep
    last_error: Optional[Exception] = None

    for feed_id in feed_ids_for_status(status):
        url = DETAIL_URL.format(feed_id=feed_id, matter_id=matter_id)
        pause(_DETAIL_RATE_LIMIT_SECONDS)
        try:
            response = get(url, timeout=30)
            response.raise_for_status()
        except Exception as e:
            last_error = e
            continue
        fields = _detail_fields(response.text)
        if _DESCRIPTION_LABEL not in fields:
            # Either "Ogiltigt ärende" — a 200 meaning this matter is on another
            # feed — or a page that rendered without the field we came for.
            #
            # The two are not distinguished on purpose. A rendered page missing
            # its body label is not "this Förslag has no text": it is Göteborg
            # having renamed, removed or failed to render the field, and
            # returning `{"description": None}` for it would count as a
            # *successful* fetch and write NULL over stored text — turning one
            # upstream rename into 1,746 blanked bodies on the next --full.
            #
            # So it falls through to the failure return below, which preserves
            # what is stored. The cost is re-fetching a Förslag that genuinely
            # has no body on every run; measured against the live corpus that
            # is no Förslag at all — all 52 fetched in the first rollout had
            # one. ADR 0013's rule applies: fail towards fetching.
            continue
        return {"description": fields[_DESCRIPTION_LABEL] or None}

    if last_error is not None:
        if strict:
            raise last_error
        logger.error(f"Error details for Göteborg {matter_id}: {last_error}")
        return None

    # Every feed answered and none of them knows this matter.
    logger.warning(
        "Göteborg %s is on no feed (Status %r) — no detail page to read.",
        matter_id, status,
    )
    return None


def fetch_goteborg_for_sync(
    api_key: str,
    *,
    existing_state: Optional[Mapping] = None,
    full_refetch: bool = False,
    strict: bool = False,
    http_get=None,
    detail_statuses: Optional[Iterable[str]] = None,
    sleep=None,
) -> GoteborgSyncFetch:
    """The statistics feed plus a detail page per Förslag that needs one.

    The shape of `url_fetch.fetch_municipality_for_sync`, and for the same
    reasons: the list side is always fetched whole so reconcile's delisting
    determination (ADR 0002) reads a complete picture, while the per-Förslag
    detail page is conditional on ADR 0013's skip.

    `detail_statuses` bounds which matters may cost a detail request, by Status.
    It is a rollout control, not a rule: the archive is 1,685 pages at the rate
    limit above, so the first run takes the 52 live ones and a later, deliberate
    run takes the rest. A Förslag held back this way is marked
    `_detail_fetch_skipped`, which is true — we did not ask — and leaves its
    stored text alone.
    """
    raw_items = fetch_goteborg_unified(api_key)
    known = existing_state or {}
    only = None if detail_statuses is None else {s.strip() for s in detail_statuses}

    active, archived = set(), set()
    detailed: List[Dict] = []

    pbar = tqdm(raw_items, desc="   Fetching details", leave=False, position=1)
    for item in pbar:
        matter_id = str(item.get("MatterId") or "").strip()
        if matter_id:
            (active if item.get("voting_active") else archived).add(matter_id)

        status = (item.get("Status") or "").strip()
        held_back = only is not None and status not in only
        if held_back or not matter_id or not should_fetch_details(
            item, known.get(matter_id), full_refetch=full_refetch
        ):
            item["_detail_fetch_skipped"] = True
            detailed.append(item)
            continue

        item["_detail_fetch_skipped"] = False
        details = fetch_goteborg_details(
            matter_id, status, http_get=http_get, strict=strict, sleep=sleep
        )
        item["_detail_fetch_succeeded"] = details is not None
        if details is not None:
            item.update(details)
        detailed.append(item)

    return GoteborgSyncFetch(
        proposals=detailed,
        active_matter_ids=frozenset(active),
        archived_matter_ids=frozenset(archived),
        # One feed, so there is no archived fetch that can fail and no reason to
        # withhold the orphan determination.
        orphan_stamp_allowed=True,
    )
