import requests
import logging
from typing import List, Dict

logger = logging.getLogger(__name__)

API_URL = "https://eforslag.goteborg.se/api/matterstatistic"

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
    active_status = "Samlar underskrifter"
    processed_proposals = []
    
    for item in all_data:
        status = item.get("Status", "").strip()
        is_active = (status == active_status)
        
        # We simplify the item so it looks like the URL-based fetchers
        # Logic mapping happens later in the sync normalize path.
        processed_item = dict(item)
        processed_item['voting_active'] = is_active
        
        # If active, we know the progress is 2. 
        # If archived, we set it to None so apply_standardized_decision can fill it.
        processed_item['progress_num'] = 2 if is_active else None
        
        # Map their specific field name 'Resultat' to our internal 'raw_decision'
        processed_item['raw_decision'] = item.get("Resultat")
        
        processed_proposals.append(processed_item)
    
    return processed_proposals
