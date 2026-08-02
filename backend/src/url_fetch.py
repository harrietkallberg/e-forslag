import re
import time
import logging
import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Optional

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def fetch_list_proposals(api_url: str, page_type: str) -> List[Dict]:
    """
    Fetch and parse list page proposals. 
    Does not perform logic normalization; just returns raw data with source hints.
    """
    try:
        timestamp = int(time.time() * 1000)
        api_url_with_timestamp = f"{api_url}?_={timestamp}"
        
        response = requests.get(api_url_with_timestamp, timeout=30)
        response.raise_for_status()
        json_data = response.json()
        
        rows = json_data.get('rows', [])
        proposals = []
        for row in rows:
            if not isinstance(row, list) or len(row) < 4:
                continue
            
            proposal_id = str(row[0]) if row[0] is not None else None
            if not proposal_id:
                continue
                
            if page_type == 'active':
                proposals.append({
                    'proposal_id': proposal_id,
                    'title': row[1],
                    'end_date': row[2],
                    'votes': row[3],
                    'voting_active': True,
                    'progress_num': 2
                })
            else:  # archived
                proposals.append({
                    'proposal_id': proposal_id,
                    'title': row[1],
                    'raw_decision': row[2],  # Raw label to be mapped via DB context later
                    'end_date': row[3],
                    'votes': row[4],
                    'voting_active': False
                })
        return proposals
    except Exception as e:
        logger.error(f"Error fetching {page_type} API: {e}")
        return []

def fetch_proposal_details(proposal_id: str, base_url: str) -> Optional[Dict]:
    """Fetch detail page for description and summary."""
    url = f"{base_url}/show/{proposal_id}"
    time.sleep(0.5) # Modest rate limiting
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'lxml')
        
        result = {'description': None, 'summary': None}
        
        # Helper to find text after specific strong tags
        for label, key in [("Beskrivning", "description"), ("Sammanfattning", "summary")]:
            tag = soup.find('strong', string=re.compile(f'^{label}', re.I))
            if tag:
                container = tag.find_parent(['p', 'div'])
                if container:
                    text = re.sub(f'^{label}\\s*:?\\s*', '', container.get_text(strip=True), flags=re.I)
                    result[key] = text
        return result
    except Exception as e:
        logger.error(f"Error details for {proposal_id}: {e}")
        return None

# Inside src/url_fetch.py
from dataclasses import dataclass
from tqdm import tqdm


@dataclass(frozen=True)
class MunicipalityListFetch:
    active: List[Dict]
    archived: List[Dict]
    orphan_stamp_allowed: bool


def fetch_municipality_lists(urls: dict, *, http_get=None) -> MunicipalityListFetch:
    """
    Fetch active + archived list feeds for a Kommun.
    Active HTTP/parse failure raises. Archived failure softens to [] and
    orphan_stamp_allowed=False. Missing archived_url allows orphan stamp.
    """
    get = http_get or requests.get
    active_url = urls.get("active_url")
    archived_url = urls.get("archived_url")

    active: List[Dict] = []
    if active_url:
        active = _fetch_list_proposals_raising(active_url, "active", get)

    archived: List[Dict] = []
    orphan_stamp_allowed = True
    if archived_url:
        try:
            archived = _fetch_list_proposals_raising(archived_url, "archived", get)
        except Exception as e:
            logger.error(f"Error fetching archived API: {e}")
            archived = []
            orphan_stamp_allowed = False

    return MunicipalityListFetch(
        active=active,
        archived=archived,
        orphan_stamp_allowed=orphan_stamp_allowed,
    )


def _fetch_list_proposals_raising(api_url: str, page_type: str, http_get) -> List[Dict]:
    timestamp = int(time.time() * 1000)
    api_url_with_timestamp = f"{api_url}?_={timestamp}"
    response = http_get(api_url_with_timestamp, timeout=30)
    response.raise_for_status()
    json_data = response.json()
    rows = json_data.get("rows", [])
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
                    "progress_num": 2,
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


def fetch_municipality(municipality_safe_name: str, urls: dict) -> List[Dict]:
    base_url = urls.get('base_url')
    lists = fetch_municipality_lists(urls)
    all_proposals = list(lists.active) + list(lists.archived)

    # Nested progress bar for fetching the actual content of each proposal
    detailed_proposals = []
    pbar = tqdm(all_proposals, desc="   ∟ Fetching details", leave=False, position=1)
    
    for proposal in pbar:
        details = fetch_proposal_details(proposal['proposal_id'], base_url)
        if details:
            proposal.update(details)
        detailed_proposals.append(proposal)
            
    return detailed_proposals