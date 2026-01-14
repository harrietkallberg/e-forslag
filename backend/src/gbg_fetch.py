import requests
from typing import List, Dict
from src.helpers import calculate_derived_fields

API_URL = "https://eforslag.goteborg.se/api/matterstatistic"

def fetch_goteborg(api_key: str) -> List[Dict]:
    """
    Fetch raw Göteborg API data (all proposals).
    Returns list of proposal dictionaries as-is from API.
    """
    r = requests.get(API_URL, headers={"x-apikey": api_key}, timeout=10)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict) and "Matter" in data:
        data = data["Matter"]
    return data


def fetch_goteborg_unified(api_key: str) -> List[Dict]:
    """
    Fetch and process Göteborg proposals, splitting into active/archived.
    Mirrors the structure of fetch_municipality() for consistency.
    Returns list of proposal dictionaries with progress_num calculated.
    """
    # Fetch all data
    all_data = fetch_goteborg(api_key)
    
    # Split into active and archived, and calculate progress_num
    active_status = "Samlar underskrifter"
    processed_proposals = []
    
    for item in all_data:

        derived_fields = {
            'progress_num': None,
            'raw_decision': None,
            'standardized_decision': None,
        }

        status = item.get("Status", "").strip()
        is_active = status == active_status
        
        # Calculate progress_num using categorized decisions
        decision = item.get("Resultat")  # Resultat is the decision field
        if is_active:
            derived_fields['progress_num'] = 2
            derived_fields['raw_decision'] = None
            derived_fields['standardized_decision'] = None
        else:
            derived_fields = calculate_derived_fields(decision=decision, municipality='goteborg')
        
        # Add calculated fields to the proposal
        processed_item = dict(item)
        processed_item['voting_active'] = True if is_active else False
        processed_item['progress_num'] = derived_fields['progress_num']
        # Keep original/municipality-specific label as the raw decision text.
        # Standardized label is stored separately for cross-municipality analytics.
        processed_item['decision'] = derived_fields['raw_decision']
        processed_item['raw_decision'] = derived_fields['raw_decision']
        processed_item['standardized_decision'] = derived_fields['standardized_decision']
        
        processed_proposals.append(processed_item)
    
    return processed_proposals