import re
import time
import json
import logging
import requests
from pathlib import Path
from bs4 import BeautifulSoup
from typing import List, Dict, Optional
from datetime import datetime
from src.helpers import calculate_derived_fields

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def read_municipality_urls(municipality: str) -> Dict[str, str]:
    """
    Read API endpoints for a specific municipality from ListedURLS.txt file.
    Returns dict with 'active', 'archived' API URLs, and 'base_url' for detail pages.
    
    Args:
        municipality: Municipality name (e.g., 'falun', 'boden', 'pitea')
    
    Returns:
        Dict with 'active', 'archived', and 'base_url' keys
    """
    backend_dir = Path(__file__).parent.parent
    urls_file = backend_dir / "ListedURLS.txt"
    
    if not urls_file.exists():
        raise FileNotFoundError(f"ListedURLS.txt not found at {urls_file}")
    
    urls = {}
    municipality_lower = municipality.lower()
    
    with open(urls_file, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            
            # Parse lines like: "falun_active = https://service2.falun.se/forslag/activedata/11?_=..."
            if '=' in line:
                key, value = line.split('=', 1)
                key = key.strip()
                value = value.strip()
                
                # Check if this line is for the requested municipality
                if not key.startswith(municipality_lower + '_'):
                    continue
                
                # Remove the timestamp query parameter (we'll add a fresh one when fetching)
                # Keep the URL path as-is (including any numbers like /11)
                api_url = re.sub(r'\?.*$', '', value)  # Remove query string
                
                if 'active' in key.lower():
                    urls['active'] = api_url
                elif 'archived' in key.lower():
                    urls['archived'] = api_url
    
    if 'active' not in urls or 'archived' not in urls:
        raise ValueError(f"Could not find both active and archived URLs for municipality '{municipality}' in {urls_file}")
    
    # Extract base URL from active URL (e.g., https://service2.falun.se/forslag from .../activedata/11)
    # Pattern: remove /activedata/... or /archiveddata/... from the end
    active_url = urls['active']
    base_url = re.sub(r'/(activedata|archiveddata)/.*$', '', active_url)
    urls['base_url'] = base_url
    
    logger.info(f"Read API endpoints for {municipality}: active={urls['active']}, archived={urls['archived']}, base_url={urls['base_url']}")
    return urls


def list_municipalities() -> List[str]:
    """
    List all municipalities available in ListedURLS.txt.
    Returns list of municipality names.
    """
    backend_dir = Path(__file__).parent.parent
    urls_file = backend_dir / "ListedURLS.txt"
    
    if not urls_file.exists():
        raise FileNotFoundError(f"ListedURLS.txt not found at {urls_file}")
    
    municipalities = set()
    
    with open(urls_file, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            
            # Parse lines like: "falun_active = ..."
            if '=' in line:
                key, _ = line.split('=', 1)
                key = key.strip()
                
                # Extract municipality name (everything before the first underscore)
                if '_' in key:
                    municipality = key.split('_')[0].lower()
                    municipalities.add(municipality)
    
    return sorted(list(municipalities))


# ============================================================================
# FETCHING FUNCTIONS (HTTP + Parsing combined)
# ============================================================================

def fetch_list_proposals(api_url: str, page_type: str, municipality: str) -> List[Dict[str, str]]:
    """
    Fetch and parse list page proposals (active or archived).
    Combines HTTP fetching and parsing into one function.
    
    Args:
        api_url: Base API URL (without timestamp)
        page_type: 'active' or 'archived'
        municipality: Municipality code (e.g., 'falun', 'boden')
    
    Returns:
        List of proposal dictionaries
    """
    try:
        # Fetch JSON
        timestamp = int(time.time() * 1000)
        api_url_with_timestamp = f"{api_url}?_={timestamp}"
        logger.info(f"Fetching {page_type} proposals from: {api_url_with_timestamp}")
        
        response = requests.get(api_url_with_timestamp, timeout=30)
        response.raise_for_status()
        json_data = response.json()
        
        # Parse response
        if not isinstance(json_data, dict) or 'rows' not in json_data:
            logger.error(f"'rows' key not found in response. Available keys: {list(json_data.keys()) if isinstance(json_data, dict) else 'Not a dict'}")
            return []
        
        rows = json_data['rows']
        logger.info(f"Found {len(rows)} {page_type} proposals")
        
        if len(rows) == 0:
            return []
        
        # Parse each row
        proposals = []
        for row in rows:
            if not isinstance(row, list) or len(row) < 4:
                continue
            try:
                proposal_id = str(row[0]) if row[0] is not None else None
                if not proposal_id:
                    continue
                
                if page_type == 'active':
                    # Active format: [proposal_id, title, end_date, votes, "", ""]
                    title = str(row[1]) if len(row) > 1 and row[1] else None
                    end_date = datetime.strptime(row[2], '%Y-%m-%d').strftime('%Y-%m-%d') if len(row) > 2 and row[2] else None
                    votes = str(row[3]) if len(row) > 3 and row[3] is not None else None
                    proposals.append({
                        'proposal_id': proposal_id,
                        'title': title,
                        'end_date': end_date,
                        'votes': votes,
                        'voting_active': True,
                        'progress_num': 2,
                        'decision': None,
                    })
                else:  # archived
                    # Archived format: [proposal_id, title, status, end_date, votes, "", ""]
                    title = row[1] if len(row) > 1 and row[1] else None
                    decision = row[2] if len(row) > 2 and row[2] else None
                    end_date = datetime.strptime(row[3], '%Y-%m-%d').strftime('%Y-%m-%d') if len(row) > 3 and row[3] else None
                    votes = row[4] if len(row) > 4 and row[4] is not None else None
                    derived_fields = calculate_derived_fields(decision=decision, municipality=municipality)
                    
                    proposals.append({
                        'proposal_id': proposal_id,
                        'title': title,
                        'end_date': end_date,
                        'votes': votes,
                        'voting_active': False,
                        'progress_num': derived_fields['progress_num'],
                        # Keep original/municipality-specific label as the raw decision text.
                        # Standardized label is stored separately for cross-municipality analytics.
                        'decision': derived_fields['raw_decision'],
                        'raw_decision': derived_fields['raw_decision'],
                        'standardized_decision': derived_fields['standardized_decision'],
                    })
            except Exception as e:
                logger.error(f"Error parsing {page_type} row: {e}, row data: {row}")
                continue
        
        logger.info(f"Successfully parsed {len(proposals)} out of {len(rows)} {page_type} proposals")
        return proposals
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Error fetching {page_type} API: {e}")
        return []
    except json.JSONDecodeError as e:
        logger.error(f"Error parsing JSON response: {e}")
        return []
    except Exception as e:
        logger.error(f"Unexpected error fetching {page_type} proposals: {e}")
        import traceback
        traceback.print_exc()
        return []


def fetch_proposal_details(proposal_id: str, base_url: str) -> Optional[Dict[str, str]]:
    """
    Fetch and parse proposal detail page for description and summary.
    Combines HTTP fetching and HTML parsing into one function.
    
    Args:
        proposal_id: The proposal ID to fetch
        base_url: Base URL for the municipality (e.g., https://service2.falun.se/forslag)
    
    Returns:
        Dict with 'description' and 'summary' fields, or None if fetch fails
    """
    url = f"{base_url}/show/{proposal_id}"
    
    # Rate limiting
    time.sleep(1)
    
    # Fetch HTML with retries
    html = None
    for attempt in range(2):
        try:
            logger.info(f"Fetching detail page (attempt {attempt + 1}/2): {url}")
            response = requests.get(url, timeout=30)
            
            if response.status_code == 404:
                logger.error(f"Proposal {proposal_id} not found (404)")
                if attempt == 1:
                    return None
                time.sleep(0.5)
                continue
            
            response.raise_for_status()
            html = response.text
            break
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Error fetching proposal {proposal_id}: {e}")
            if attempt == 1:
                return None
            time.sleep(0.5)
        except Exception as e:
            logger.error(f"Unexpected error fetching proposal {proposal_id}: {e}")
            if attempt == 1:
                return None
            time.sleep(0.5)
    
    if html is None:
        return None
    
    # Parse HTML
    try:
        soup = BeautifulSoup(html, 'lxml')
        result = {
            'proposal_id': proposal_id,
            'description': None,
            'summary': None,
        }
        
        # Extract "Beskrivning"
        desc_strong = soup.find('strong', string=re.compile(r'^Beskrivning\s*$', re.I))
        if desc_strong:
            container = desc_strong.find_parent(['p', 'div'])
            if container:
                desc_text = container.get_text(separator=' ', strip=True)
                desc_text = re.sub(r'^Beskrivning\s*:?\s*', '', desc_text, flags=re.I)
                desc_text = re.sub(r'\s+', ' ', desc_text).strip()
                if desc_text:
                    result['description'] = desc_text
                    logger.info(f"Found description for proposal {proposal_id} ({len(desc_text)} chars)")
        
        # Extract "Sammanfattning"
        summary_strong = soup.find('strong', string=re.compile(r'^Sammanfattning\s*$', re.I))
        if summary_strong:
            container = summary_strong.find_parent(['p', 'div'])
            if container:
                summary_text = container.get_text(separator=' ', strip=True)
                summary_text = re.sub(r'^Sammanfattning\s*:?\s*', '', summary_text, flags=re.I)
                summary_text = re.sub(r'\s+', ' ', summary_text).strip()
                if summary_text:
                    result['summary'] = summary_text
                    logger.info(f"Found summary for proposal {proposal_id} ({len(summary_text)} chars)")
        
        return result
        
    except Exception as e:
        logger.error(f"Error parsing detail HTML for proposal {proposal_id}: {e}")
        return None


def fetch_municipality(municipality: str) -> List[Dict[str, str]]:
    """
    Main function to fetch all proposals for a specific municipality.
    Coordinates fetching list pages, parsing them, fetching detail pages, and merging data.
    Returns list of proposal dictionaries.
    
    Args:
        municipality: Municipality name (e.g., 'falun', 'boden', 'pitea')
    
    Returns:
        List of proposal dictionaries
    """
    urls = read_municipality_urls(municipality)
    base_url = urls['base_url']
    all_proposals = []
    
    # Fetch list pages (active and archived)
    for page_type, url in urls.items():
        if page_type == 'base_url':
            continue  # Skip base_url, it's not a list endpoint
        try:
            list_proposals = fetch_list_proposals(url, page_type, municipality)
            all_proposals.extend(list_proposals)
        except Exception as e:
            logger.error(f"Error processing {page_type} list page for {municipality}: {e}")
            continue
    
    logger.info(f"Found {len(all_proposals)} total proposals from list pages for {municipality}")
    
    # Fetch detail pages for all proposals
    detailed_proposals = []
    failed_count = 0
    
    for i, proposal in enumerate(all_proposals, 1):
        proposal_id = proposal['proposal_id']
        logger.info(f"Processing proposal {i}/{len(all_proposals)} for {municipality}: {proposal_id}")
        
        detail_data = fetch_proposal_details(proposal_id, base_url)
        
        if detail_data:
            # Merge list page data with detail page data (detail page takes precedence)
            merged = {**proposal, **detail_data}
            detailed_proposals.append(merged)
        else:
            # Even if detail fetch fails, keep the list page data
            logger.warning(f"Using list page data only for proposal {proposal_id} (detail fetch failed)")
            detailed_proposals.append(proposal)
            failed_count += 1
    
    logger.info(f"Successfully fetched {len(detailed_proposals) - failed_count} detailed proposals for {municipality}, {failed_count} with list data only")
    
    return detailed_proposals
