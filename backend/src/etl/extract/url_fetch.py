import re
import time
import logging
import requests
from bs4 import BeautifulSoup, NavigableString
from dataclasses import dataclass
from typing import List, Dict, Optional
from urllib.parse import urljoin
from tqdm import tqdm

from etl.transform.detail_skip import should_fetch_details

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)



def _text_with_structural_line_breaks(container) -> str:
    """Preserve rendered HTML line breaks without splitting inline markup."""
    parts = []

    def append_line_break():
        if parts and parts[-1] != "\n":
            parts.append("\n")

    def visit(node):
        if isinstance(node, NavigableString):
            text = re.sub(r"\s+", " ", str(node))
            if text.strip():
                parts.append(text)
            return

        if node.name == "br":
            append_line_break()
            return

        is_block = node is not container and node.name in {
            "article", "blockquote", "div", "li", "p", "section",
        }
        if is_block:
            append_line_break()

        for child in node.children:
            visit(child)

        if is_block:
            append_line_break()

    visit(container)
    return "\n".join(
        line.strip()
        for line in "".join(parts).split("\n")
        if line.strip()
    )

def fetch_proposal_details(
    proposal_id: str,
    base_url: str,
    *,
    http_get=None,
    strict: bool = False,
) -> Optional[Dict]:
    """Fetch detail page for description, summary, and attached files."""
    url = f"{base_url}/show/{proposal_id}"
    time.sleep(0.5) # Modest rate limiting
    get = http_get or requests.get
    try:
        response = get(url, timeout=30)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        
        result = {'description': None, 'summary': None, 'files': []}
        
        # Helper to find text after specific strong tags
        for label, key in [("Beskrivning", "description"), ("Sammanfattning", "summary")]:
            tag = soup.find('strong', string=re.compile(f'^{label}', re.I))
            if tag:
                container = tag.find_parent(['p', 'div'])
                if container:
                    text = re.sub(f'^{label}\\s*:?\\s*', '', _text_with_structural_line_breaks(container), flags=re.I)
                    result[key] = text

        # "Bifogade filer" (attached files) — a <strong> label followed by
        # one <a href> per attachment inside the same container, e.g.:
        #   <p><strong>Bifogade filer</strong><br><a href="/forslag/file/488861/0">name.png</a></p>
        # hrefs are domain-relative, so resolve them against base_url.
        files_tag = soup.find('strong', string=re.compile(r'^Bifogade filer', re.I))
        if files_tag:
            container = files_tag.find_parent(['p', 'div'])
            if container:
                result['files'] = [
                    {
                        'name': a.get_text(strip=True),
                        'url': urljoin(base_url, a['href']),
                    }
                    for a in container.find_all('a', href=True)
                ]

        return result
    except Exception as e:
        if strict:
            raise
        logger.error(f"Error details for {proposal_id}: {e}")
        return None


@dataclass(frozen=True)
class MunicipalityListFetch:
    active: List[Dict]
    archived: List[Dict]
    orphan_stamp_allowed: bool


@dataclass(frozen=True)
class MunicipalitySyncFetch:
    proposals: List[Dict]
    active_matter_ids: frozenset
    archived_matter_ids: frozenset
    orphan_stamp_allowed: bool


def fetch_municipality_lists(urls: dict, *, http_get=None, strict: bool = False) -> MunicipalityListFetch:
    """
    Fetch active + archived list feeds for a Kommun.
    Active HTTP/parse failure raises. Archived failure softens to [] and
    orphan_stamp_allowed=False unless strict=True (ops connect). Missing
    archived_url allows orphan stamp.
    """
    get = http_get or requests.get
    active_url = urls.get("active_url")
    archived_url = urls.get("archived_url")

    if not isinstance(active_url, str) or not active_url.strip():
        raise ValueError("An active proposal feed URL is required")

    active: List[Dict] = []
    if active_url:
        active = _fetch_list_proposals_raising(active_url, "active", get)

    archived: List[Dict] = []
    orphan_stamp_allowed = True
    if archived_url:
        try:
            archived = _fetch_list_proposals_raising(archived_url, "archived", get)
        except Exception as e:
            if strict:
                raise
            logger.error(f"Error fetching archived API: {e}")
            archived = []
            orphan_stamp_allowed = False

    return MunicipalityListFetch(
        active=active,
        archived=archived,
        orphan_stamp_allowed=orphan_stamp_allowed,
    )


def _parse_list_proposal_rows(rows, page_type: str) -> List[Dict]:
    """Parse provider list-feed rows into raw proposal dicts with source hints."""
    proposals = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 4:
            continue
        proposal_id = str(row[0]) if row[0] is not None else None
        if not proposal_id:
            continue
        if page_type == "active":
            proposals.append(
                {
                    "proposal_id": proposal_id,
                    "title": row[1],
                    "end_date": row[2],
                    "votes": row[3],
                    "voting_active": True,
                }
            )
        else:
            proposals.append(
                {
                    "proposal_id": proposal_id,
                    "title": row[1],
                    "raw_decision": row[2],
                    "end_date": row[3],
                    "votes": row[4],
                    "voting_active": False,
                }
            )
    return proposals


def _fetch_list_proposals_raising(api_url: str, page_type: str, http_get) -> List[Dict]:
    timestamp = int(time.time() * 1000)
    api_url_with_timestamp = f"{api_url}?_={timestamp}"
    response = http_get(api_url_with_timestamp, timeout=30)
    response.raise_for_status()
    json_data = response.json()
    rows = json_data.get("rows")
    if not isinstance(rows, list):
        raise ValueError(f"Invalid {page_type} proposal feed: expected a rows list")
    proposals = _parse_list_proposal_rows(rows, page_type)
    if rows and not proposals:
        raise ValueError(f"Invalid {page_type} proposal feed: no usable proposal rows")
    return proposals


def fetch_municipality_for_sync(
    municipality_safe_name: str,
    urls: dict,
    *,
    strict: bool = False,
    http_get=None,
    existing_state: Optional[Dict[str, Dict]] = None,
    full_refetch: bool = False,
) -> MunicipalitySyncFetch:
    """Fetch list feeds + details, preserving active/archived sets for reconcile.

    Both list feeds are always fetched in full — reconcile's delisting
    determination reads nothing but those two sets, so nothing decided here can
    cause a false delisting. What is conditional is the per-Förslag detail
    page: given `existing_state` (the stored rows by `matter_id`), a Förslag
    the list feed says cannot have changed is carried through with
    `_detail_fetch_skipped` set and no HTTP call spent on it. See
    `etl.transform.detail_skip` and ADR 0013.

    Without `existing_state` nothing is skipped and this behaves exactly as it
    did before — an ops one-off or a test that passes no stored rows still gets
    a complete fetch.
    """
    base_url = urls.get("base_url")
    lists = fetch_municipality_lists(urls, http_get=http_get, strict=strict)
    all_proposals = list(lists.active) + list(lists.archived)
    known = existing_state or {}

    detailed_proposals = []
    pbar = tqdm(all_proposals, desc="   Fetching details", leave=False, position=1)

    for proposal in pbar:
        existing = known.get(str(proposal["proposal_id"]))
        if not should_fetch_details(proposal, existing, full_refetch=full_refetch):
            # Deliberately *not* `_detail_fetch_succeeded = False`. That flag
            # means the page was asked for and gave nothing, and a consumer has
            # to be able to tell "we know less than we did" from "we did not
            # ask, because nothing can have changed". A skipped item carries
            # only this flag; `detail_outcome` below is the one place that
            # turns the pair into a state, so no reader has to know that an
            # absent `_detail_fetch_succeeded` is not a success.
            proposal["_detail_fetch_skipped"] = True
            detailed_proposals.append(proposal)
            continue
        proposal["_detail_fetch_skipped"] = False
        details = fetch_proposal_details(
            proposal["proposal_id"],
            base_url,
            http_get=http_get,
            strict=strict,
        )
        proposal["_detail_fetch_succeeded"] = details is not None
        if details is not None:
            proposal.update(details)
        detailed_proposals.append(proposal)

    return MunicipalitySyncFetch(
        proposals=detailed_proposals,
        active_matter_ids=frozenset(
            str(p["proposal_id"]) for p in lists.active if p.get("proposal_id") is not None
        ),
        archived_matter_ids=frozenset(
            str(p["proposal_id"]) for p in lists.archived if p.get("proposal_id") is not None
        ),
        orphan_stamp_allowed=lists.orphan_stamp_allowed,
    )
