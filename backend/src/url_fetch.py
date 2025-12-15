import re
import time
import json
import logging
import requests
from pathlib import Path
from bs4 import BeautifulSoup
from typing import List, Dict, Optional
from datetime import datetime
from src.helpers import url_progress_num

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
# FETCHING LAYER (Pure HTTP - returns raw data)
# ============================================================================

def fetch_list_json(api_url: str) -> dict:
    """
    Fetch raw JSON from municipality list API endpoint.
    Pure HTTP function - no parsing logic.
    Returns raw JSON dict with 'rows' key.
    """
    timestamp = int(time.time() * 1000)
    api_url_with_timestamp = f"{api_url}?_={timestamp}"
    
    logger.info(f"Fetching list JSON from API: {api_url_with_timestamp}")
    response = requests.get(api_url_with_timestamp, timeout=30)
    response.raise_for_status()
    
    return response.json()


def fetch_detail_html(proposal_id: str, base_url: str) -> Optional[str]:
    """
    Fetch raw HTML from proposal detail page.
    Pure HTTP function - no parsing logic.
    Returns HTML string or None if fetch fails after retries.
    
    Args:
        proposal_id: The proposal ID to fetch
        base_url: Base URL for the municipality (e.g., https://service2.falun.se/forslag)
    """
    url = f"{base_url}/show/{proposal_id}"
    
    # Rate limiting: 1 second delay
    time.sleep(1)
    
    for attempt in range(2):
        try:
            logger.info(f"Fetching detail HTML (attempt {attempt + 1}/2): {url}")
            response = requests.get(url, timeout=30)
            
            if response.status_code == 404:
                logger.error(f"Proposal {proposal_id} not found (404) at {url} (attempt {attempt + 1}/2)")
                if attempt == 1:
                    return None
                time.sleep(0.5)  # Brief delay before retry
                continue
            
            response.raise_for_status()
            return response.text
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Error fetching proposal {proposal_id} at {url} (attempt {attempt + 1}/2): HTTP {getattr(e.response, 'status_code', 'N/A')} - {e}")
            if attempt == 1:
                logger.error(f"Failed to fetch proposal {proposal_id} after 2 attempts. URL: {url}, Error: {e}")
                return None
            time.sleep(0.5)  # Brief delay before retry
            
        except Exception as e:
            logger.error(f"Unexpected error fetching proposal {proposal_id} at {url} (attempt {attempt + 1}/2): {e}")
            if attempt == 1:
                return None
            time.sleep(0.5)
    
    return None


# ============================================================================
# PARSING LAYER (Pure data extraction - no HTTP)
# ============================================================================

def parse_active_row(row: list) -> Optional[Dict[str, str]]:
    """
    Parse a single active proposal row into structured dict.
    Row format: [proposal_id, title, end_date, votes, "", ""]
    """
    if not isinstance(row, list) or len(row) < 4:
        return None
    
    try:
        proposal_id = str(row[0]) if row[0] is not None else None
        if not proposal_id:
            return None
        
        title = str(row[1]) if len(row) > 1 and row[1] else None
        end_date = datetime.strptime(row[2], '%Y-%m-%d').strftime('%Y-%m-%d') if len(row) > 2 and row[2] else None
        votes = str(row[3]) if len(row) > 3 and row[3] is not None else None
        
        status = 'Röstning pågår'
        progress_num = url_progress_num(status)
        
        return {
            'proposal_id': proposal_id,
            'title': title,
            'status': status,
            'end_date': end_date,
            'votes': votes,
            'voting_active': 1,
            'progress_num': progress_num,
            'decision': None,  # No decision for active proposals
        }
    except Exception as e:
        logger.error(f"Error parsing active row: {e}, row data: {row}")
        return None


def parse_archived_row(row: list) -> Optional[Dict[str, str]]:
    """
    Parse a single archived proposal row into structured dict.
    Row format: [proposal_id, title, status, end_date, votes, "", ""]
    Note: row[2] contains the status/decision field for archived proposals.
    """
    if not isinstance(row, list) or len(row) < 4:
        return None
    
    try:
        proposal_id = str(row[0]) if row[0] is not None else None
        if not proposal_id:
            return None
        
        title = row[1] if len(row) > 1 and row[1] else None
        status = row[2] if len(row) > 2 and row[2] else None  # Third entry is status/decision for archived
        end_date = datetime.strptime(row[3], '%Y-%m-%d').strftime('%Y-%m-%d') if len(row) > 3 and row[3] else None
        votes = row[4] if len(row) > 4 and row[4] is not None else None
        
        # Calculate progress_num (default to 1 if status is missing)
        progress_num = url_progress_num(status) if status else 1
        
        # Decision: Since this is from archived list, decision should be the status field
        # (all archived proposals should have a decision, regardless of progress_num)
        decision = status if status else None
        
        return {
            'proposal_id': proposal_id,
            'title': title,
            'status': status,
            'end_date': end_date,
            'votes': votes,
            'voting_active': 0,
            'progress_num': progress_num,
            'decision': decision,  # Decision from list (only for archived, progress_num = 4)
        }
    except Exception as e:
        logger.error(f"Error parsing archived row: {e}, row data: {row}")
        return None


def parse_list_response(json_data: dict, page_type: str) -> List[Dict[str, str]]:
    """
    Parse JSON response from list API into list of proposal dicts.
    Handles both active and archived data formats.
    """
    if not isinstance(json_data, dict) or 'rows' not in json_data:
        logger.error(f"'rows' key not found in response. Available keys: {list(json_data.keys()) if isinstance(json_data, dict) else 'Not a dict'}")
        return []
    
    rows = json_data['rows']
    logger.info(f"Found {len(rows)} proposals in API response")
    
    if len(rows) == 0:
        logger.warning("No proposals found in API response")
        return []
    
    # Log first row for debugging
    if len(rows) > 0:
        logger.debug(f"First row sample: {rows[0]}")
        logger.debug(f"First row length: {len(rows[0])}")
    
    all_proposals = []
    parsed_count = 0
    
    for idx, row in enumerate(rows):
        if page_type == 'active':
            parsed = parse_active_row(row)
        elif page_type == 'archived':
            parsed = parse_archived_row(row)
        else:
            logger.warning(f"Unknown page_type: {page_type}")
            continue
        
        if parsed:
            all_proposals.append(parsed)
            parsed_count += 1
    
    logger.info(f"Successfully parsed {parsed_count} out of {len(rows)} rows")
    return all_proposals


def parse_detail_html(html: str, proposal_id: str) -> Dict[str, str]:
    """
    Parse HTML detail page into dict with description and summary.
    Returns dict with 'description' and 'summary' fields.
    """
    soup = BeautifulSoup(html, 'lxml')
    
    proposal_data = {
        'proposal_id': proposal_id,
        'description': None,
        'summary': None,
    }
    
    # Extract "Beskrivning" - look for <strong> tag with "Beskrivning" text
    desc_strong = soup.find('strong', string=re.compile(r'^Beskrivning\s*$', re.I))
    if desc_strong:
        # Get the parent element (<p> or <div>) that contains both heading and content
        container = desc_strong.find_parent(['p', 'div'])
        if container:
            # Get all text from the container, including content after <br> tags
            desc_text = container.get_text(separator=' ', strip=True)
            # Remove "Beskrivning" heading text (case-insensitive) and any following whitespace
            desc_text = re.sub(r'^Beskrivning\s*:?\s*', '', desc_text, flags=re.I)
            # Clean up multiple spaces but preserve single spaces
            desc_text = re.sub(r'\s+', ' ', desc_text).strip()
            
            if desc_text and len(desc_text) > 0:
                proposal_data['description'] = desc_text
                logger.info(f"Found description for proposal {proposal_id} (length: {len(desc_text)} chars)")
            else:
                logger.warning(f"Didn't find description for proposal {proposal_id} (heading found but no content)")
        else:
            logger.warning(f"Didn't find description for proposal {proposal_id} (heading found but no container)")
    else:
        logger.warning(f"Didn't find description for proposal {proposal_id} (no 'Beskrivning' heading found)")
    
    # Extract "Sammanfattning" - look for <strong> tag with "Sammanfattning" text
    summary_strong = soup.find('strong', string=re.compile(r'^Sammanfattning\s*$', re.I))
    if summary_strong:
        # Get the parent element (<p> or <div>) that contains both heading and content
        container = summary_strong.find_parent(['p', 'div'])
        if container:
            # Get all text from the container, including content after <br> tags
            summary_text = container.get_text(separator=' ', strip=True)
            # Remove "Sammanfattning" heading text (case-insensitive) and any following whitespace
            summary_text = re.sub(r'^Sammanfattning\s*:?\s*', '', summary_text, flags=re.I)
            # Clean up multiple spaces but preserve single spaces
            summary_text = re.sub(r'\s+', ' ', summary_text).strip()
            
            if summary_text and len(summary_text) > 0:
                proposal_data['summary'] = summary_text
                logger.info(f"Found summary for proposal {proposal_id} (length: {len(summary_text)} chars)")
            else:
                logger.warning(f"Didn't find summary for proposal {proposal_id} (heading found but no content)")
        else:
            logger.warning(f"Didn't find summary for proposal {proposal_id} (heading found but no container)")
    else:
        logger.warning(f"Didn't find summary for proposal {proposal_id} (no 'Sammanfattning' heading found)")
    
    return proposal_data


# ============================================================================
# ORCHESTRATION LAYER (Coordinates fetching + parsing)
# ============================================================================

def fetch_list_page(api_url: str, page_type: str) -> List[Dict[str, str]]:
    """
    Fetch and parse list page proposals.
    Combines fetching (HTTP) and parsing (data extraction) logic.
    """
    try:
        json_data = fetch_list_json(api_url)
        return parse_list_response(json_data, page_type)
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Error fetching API: {e}")
        return []
    except json.JSONDecodeError as e:
        logger.error(f"Error parsing JSON response: {e}")
        return []
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return []


def fetch_proposal_description(proposal_id: str, base_url: str) -> Optional[Dict[str, str]]:
    """
    Fetch and parse proposal detail page.
    Combines fetching (HTTP) and parsing (data extraction) logic.
    Returns dict with description and summary, or None if fetch fails.
    
    Args:
        proposal_id: The proposal ID to fetch
        base_url: Base URL for the municipality (e.g., https://service2.falun.se/forslag)
    """
    html = fetch_detail_html(proposal_id, base_url)
    
    if html is None:
        return None
    
    try:
        return parse_detail_html(html, proposal_id)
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
    
    # Fetch list pages
    for page_type, url in urls.items():
        if page_type == 'base_url':
            continue  # Skip base_url, it's not a list endpoint
        try:
            list_proposals = fetch_list_page(url, page_type)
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
        
        detail_data = fetch_proposal_description(proposal_id, base_url)
        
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
