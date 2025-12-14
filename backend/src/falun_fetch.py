import re
import time
import json
import logging
import requests
from pathlib import Path
from bs4 import BeautifulSoup
from typing import List, Dict, Optional

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def read_falun_urls() -> Dict[str, str]:
    """
    Read Falun API endpoints from ListedURLS.txt file.
    Returns dict with 'active' and 'archived' API URLs (all data in one response, no pagination).
    """
    backend_dir = Path(__file__).parent.parent
    urls_file = backend_dir / "ListedURLS.txt"
    
    if not urls_file.exists():
        raise FileNotFoundError(f"ListedURLS.txt not found at {urls_file}")
    
    urls = {}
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
                
                # Remove the timestamp query parameter (we'll add a fresh one when fetching)
                # Keep the URL path as-is (including any numbers like /11)
                api_url = re.sub(r'\?.*$', '', value)  # Remove query string
                
                if 'active' in key.lower():
                    urls['active'] = api_url
                elif 'archived' in key.lower():
                    urls['archived'] = api_url
    
    if 'active' not in urls or 'archived' not in urls:
        raise ValueError(f"Could not find both active and archived URLs in {urls_file}")
    
    logger.info(f"Read Falun API endpoints: active={urls['active']}, archived={urls['archived']}")
    return urls


def extract_proposal_ids_from_json(json_data: dict, page_type: str) -> List[Dict[str, str]]:
    """
    Extract proposal IDs and basic info from Falun API JSON response.
    Simplified approach - parses JSON directly instead of HTML.
    
    Args:
        json_data: JSON dict with 'rows' key containing array of proposal arrays
        page_type: 'active' or 'archived'
    
    Returns:
        List of dicts with 'proposal_id' and other fields
    """
    if not isinstance(json_data, dict) or 'rows' not in json_data:
        logger.warning(f"Invalid JSON data structure. Expected dict with 'rows' key.")
        return []
    
    rows = json_data['rows']
    if not isinstance(rows, list):
        logger.warning(f"'rows' is not a list, it's {type(rows)}")
        return []
    
    proposals = []
    
    # Parse each row
    # Format: [proposal_id, title, status, end_date, votes, "", ""]
    # Example: [21614,"Solel-parkeringar...","Avslag","2023-12-10",42,"",""]
    for idx, row in enumerate(rows):
        try:
            if not isinstance(row, list):
                logger.warning(f"Row {idx} is not a list, it's {type(row)}: {row}")
                continue
            
            if len(row) < 4:
                logger.warning(f"Row {idx} has less than 4 elements (has {len(row)}): {row}")
                continue
            
            proposal_id = str(row[0]) if row[0] is not None else None
            title = row[1] if len(row) > 1 and row[1] else None
            status = row[2] if len(row) > 2 and row[2] else None
            end_date = row[3] if len(row) > 3 and row[3] else None
            votes = row[4] if len(row) > 4 and row[4] is not None else None
            # row[5] and row[6] are empty strings
            
            if not proposal_id:
                logger.warning(f"Row {idx} has no proposal_id: {row}")
                continue
            
            # For active proposals, default status if missing
            if page_type == 'active' and not status:
                status = 'röstning pågår'
            
            proposals.append({
                'proposal_id': proposal_id,
                'title': title,
                'status': status,
                'votes': str(votes) if votes is not None else None,
                'end_date': end_date,
            })
        except Exception as e:
            logger.error(f"Error parsing row {idx}: {e}, row data: {row}")
            continue
    
    logger.info(f"Extracted {len(proposals)} proposal IDs from {page_type} JSON data")
    return proposals


def find_datatables_ajax_url(html: str, table_id: str) -> Optional[str]:
    """
    Try to find the DataTables AJAX endpoint from JavaScript configuration.
    Returns the AJAX URL if found, None otherwise.
    """
    # Look for DataTables initialization in script tags
    soup = BeautifulSoup(html, 'lxml')
    scripts = soup.find_all('script')
    
    for script in scripts:
        if not script.string:
            continue
        
        script_text = script.string
        
        # Look for DataTables configuration with ajax URL
        # Pattern: $('#table_id').DataTable({ ajax: { url: '...' } })
        patterns = [
            rf'\$\('#{re.escape(table_id)}'\)\.DataTable\([^)]*ajax[^)]*url[^:]*:[\s]*[\'"]?([^\'"\s,)]+)',
            rf'\.DataTable\([^)]*ajax[^)]*url[^:]*:[\s]*[\'"]?([^\'"\s,)]+)',
            rf'ajax[^:]*url[^:]*:[\s]*[\'"]?([^\'"\s,)]+)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, script_text, re.IGNORECASE | re.DOTALL)
            if match:
                ajax_url = match.group(1).strip('\'"')
                # Make it absolute if relative
                if ajax_url.startswith('/'):
                    ajax_url = 'https://service2.falun.se' + ajax_url
                logger.info(f"Found DataTables AJAX URL: {ajax_url}")
                return ajax_url
    
    return None


def fetch_list_page(api_url: str, page_type: str) -> List[Dict[str, str]]:
    """
    Fetch all proposals from Falun DataTables API endpoint in a single request.
    No pagination - all data is in one JSON response.
    
    Response format: {"rows": [[proposal_id, title, status, end_date, votes, "", ""], ...]}
    """
    logger.info(f"Fetching {page_type} proposals from API: {api_url}")
    
    # Add timestamp for cache-busting
    timestamp = int(time.time() * 1000)
    api_url_with_timestamp = f"{api_url}?_={timestamp}"
    
    try:
        logger.info(f"Fetching all proposals from API: {api_url_with_timestamp}")
        response = requests.get(api_url_with_timestamp, timeout=30)
        response.raise_for_status()
        
        # Parse JSON
        data = response.json()
        
        # Check if we have data
        if 'rows' not in data:
            logger.error(f"'rows' key not found in response. Available keys: {list(data.keys()) if isinstance(data, dict) else 'Not a dict'}")
            logger.debug(f"Full response: {data}")
            return []
        
        rows = data['rows']
        logger.info(f"Found {len(rows)} proposals in API response")
        
        if len(rows) == 0:
            logger.warning("No proposals found in API response")
            return []
        
        # Log first row for debugging
        if len(rows) > 0:
            logger.debug(f"First row sample: {rows[0]}")
            logger.debug(f"First row length: {len(rows[0])}")
        
        # Parse each row
        # Format: [proposal_id, title, status, end_date, votes, "", ""]
        # Example: [21614,"Solel-parkeringar...","Avslag","2023-12-10",42,"",""]
        all_proposals = []
        parsed_count = 0
        
        for idx, row in enumerate(rows):
            try:
                if not isinstance(row, list):
                    logger.warning(f"Row {idx} is not a list, it's {type(row)}: {row}")
                    continue
                
                if len(row) < 4:
                    logger.warning(f"Row {idx} has less than 4 elements (has {len(row)}): {row}")
                    continue
                
                proposal_id = str(row[0]) if row[0] is not None else None
                title = row[1] if len(row) > 1 and row[1] else None
                status = row[2] if len(row) > 2 and row[2] else None
                end_date = row[3] if len(row) > 3 and row[3] else None
                votes = row[4] if len(row) > 4 and row[4] is not None else None
                # row[5] and row[6] are empty strings
                
                if not proposal_id:
                    logger.warning(f"Row {idx} has no proposal_id: {row}")
                    continue
                
                # For active proposals, default status if missing
                if page_type == 'active' and not status:
                    status = 'röstning pågår'
                
                all_proposals.append({
                    'proposal_id': proposal_id,
                    'title': title,
                    'status': status,
                    'votes': str(votes) if votes is not None else None,
                    'end_date': end_date,
                })
                parsed_count += 1
            except Exception as e:
                logger.error(f"Error parsing row {idx}: {e}, row data: {row}")
                continue
        
        logger.info(f"Successfully parsed {parsed_count} out of {len(rows)} rows")
        return all_proposals
        
    except requests.exceptions.RequestException as e:
        logger.error(f"Error fetching API: {e}")
        return []
    except json.JSONDecodeError as e:
        logger.error(f"Error parsing JSON response: {e}")
        if 'response' in locals():
            logger.debug(f"Response text: {response.text[:1000]}")
        return []
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return []


def fetch_list_page_with_selenium(url: str, page_type: str) -> List[Dict[str, str]]:
    """
    Fetch list page using Selenium, click each "Visa förslag" button to get proposal IDs from detail page URLs.
    This is needed when DataTables loads data via AJAX after page load.
    
    Requires: pip install selenium
    Also requires ChromeDriver or use webdriver-manager: pip install webdriver-manager
    """
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        try:
            from webdriver_manager.chrome import ChromeDriverManager
            use_webdriver_manager = True
        except ImportError:
            use_webdriver_manager = False
    except ImportError:
        raise ImportError("Selenium is not installed. Install with: pip install selenium")
    
    driver = None
    try:
        logger.info(f"Using Selenium to fetch {page_type} list page: {url}")
        
        # Set up Chrome options
        chrome_options = Options()
        chrome_options.add_argument('--headless')  # Run in background
        chrome_options.add_argument('--no-sandbox')
        chrome_options.add_argument('--disable-dev-shm-usage')
        chrome_options.add_argument('--disable-gpu')
        chrome_options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
        
        # Set up ChromeDriver
        if use_webdriver_manager:
            service = Service(ChromeDriverManager().install())
        else:
            # Assume ChromeDriver is in PATH
            service = Service()
        
        driver = webdriver.Chrome(service=service, options=chrome_options)
        driver.set_page_load_timeout(30)
        
        # Load the page
        driver.get(url)
        
        # Wait for DataTables to load data
        table_id = 'archived' if page_type == 'archived' else 'active'
        wait = WebDriverWait(driver, 30)
        
        # Wait for table to be present
        wait.until(EC.presence_of_element_located((By.ID, table_id)))
        logger.debug("Table element found, waiting for data to load...")
        
        # Wait for DataTables processing indicator to disappear (if present)
        try:
            wait.until(EC.invisibility_of_element_located((By.CSS_SELECTOR, ".dataTables_processing")))
            logger.debug("DataTables processing indicator disappeared")
        except:
            logger.debug("No processing indicator found or it didn't disappear")
        
        # Wait for tbody to have at least one row
        try:
            wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, f"#{table_id} tbody tr")) > 0)
            logger.debug("Found rows in tbody")
        except:
            logger.warning("Timeout waiting for rows in tbody - checking if data exists anyway...")
            rows_found = len(driver.find_elements(By.CSS_SELECTOR, f"#{table_id} tbody tr"))
            logger.debug(f"Found {rows_found} rows after timeout")
        
        # Additional delay to ensure all data is loaded
        time.sleep(3)
        
        # Collect all proposal IDs by clicking through each "Visa förslag" button
        all_proposals = []
        page_num = 1
        
        while True:
            # Get all "Visa förslag" buttons on current page
            # Find buttons within table rows to avoid header interference
            visa_buttons = driver.find_elements(By.XPATH, f"//table[@id='{table_id}']//tbody//a[contains(text(), 'Visa förslag')]")
            if len(visa_buttons) == 0:
                # Fallback: try finding anywhere on page
                visa_buttons = driver.find_elements(By.XPATH, f"//a[contains(text(), 'Visa förslag')]")
            
            logger.info(f"Page {page_num}: Found {len(visa_buttons)} 'Visa förslag' buttons")
            
            if len(visa_buttons) == 0:
                logger.warning(f"No 'Visa förslag' buttons found on page {page_num}, stopping pagination")
                break
            
            # Click each button to get the proposal ID from the detail page URL
            for i, button in enumerate(visa_buttons, 1):
                try:
                    # Scroll button into view (center it in viewport)
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center', behavior: 'instant'});", button)
                    time.sleep(0.5)
                    
                    # Use JavaScript click to bypass element interception issues
                    # This is more reliable when elements are covered by other elements (like table headers)
                    try:
                        driver.execute_script("arguments[0].click();", button)
                    except Exception as js_error:
                        # If JS click fails, try regular click as fallback
                        logger.warning(f"JavaScript click failed, trying regular click: {js_error}")
                        button.click()
                    
                    # Wait for page to navigate
                    time.sleep(2)
                    
                    # Wait for URL to change (indicates navigation happened)
                    try:
                        wait.until(lambda d: '/forslag/show/' in d.current_url)
                    except:
                        # If URL didn't change, might already be on detail page
                        pass
                    
                    # Get current URL - should be /forslag/show/{id}
                    current_url = driver.current_url
                    logger.debug(f"Button {i}/{len(visa_buttons)}: Navigated to {current_url}")
                    
                    # Extract proposal ID from URL
                    match = re.search(r'/forslag/show/(\d+)', current_url)
                    if match:
                        proposal_id = match.group(1)
                        
                        # Get basic info from the detail page (we'll get full details later)
                        # For now, just collect the ID and any visible data
                        proposal_data = {
                            'proposal_id': proposal_id,
                            'title': None,
                            'status': None,
                            'votes': None,
                            'end_date': None,
                        }
                        
                        # Try to get title from detail page (h1 or h2)
                        try:
                            try:
                                title_elem = driver.find_element(By.TAG_NAME, 'h1')
                            except:
                                try:
                                    title_elem = driver.find_element(By.TAG_NAME, 'h2')
                                except:
                                    title_elem = None
                            if title_elem:
                                proposal_data['title'] = title_elem.text.strip()
                        except:
                            pass
                        
                        all_proposals.append(proposal_data)
                        logger.debug(f"Extracted proposal ID: {proposal_id}")
                    else:
                        logger.warning(f"Could not extract proposal ID from URL: {current_url}")
                    
                    # Go back to list page
                    driver.back()
                    time.sleep(2)
                    
                    # Wait for list page to reload and DataTables to be ready
                    wait.until(EC.presence_of_element_located((By.ID, table_id)))
                    # Wait for DataTables processing to finish
                    try:
                        wait.until(EC.invisibility_of_element_located((By.CSS_SELECTOR, ".dataTables_processing")))
                    except:
                        pass
                    time.sleep(1)
                    
                except Exception as e:
                    logger.error(f"Error clicking button {i}: {e}")
                    # Try to go back if we're on wrong page
                    try:
                        if '/forslag/show/' in driver.current_url:
                            driver.back()
                            time.sleep(2)
                    except:
                        pass
                    continue
            
            logger.info(f"Page {page_num}: Extracted {len([p for p in all_proposals if p.get('proposal_id')])} proposal IDs")
            
            # Try to find and click "Next" button for pagination
            try:
                next_button = driver.find_element(By.CSS_SELECTOR, f"#{table_id}_paginate .paginate_button.next:not(.disabled)")
                
                # Check if it's disabled
                if 'disabled' in next_button.get_attribute('class'):
                    logger.info(f"Next button is disabled - reached last page")
                    break
                
                # Click next button
                logger.info(f"Clicking 'Next' button to go to page {page_num + 1}...")
                next_button.click()
                
                # Wait for new page to load
                time.sleep(2)
                
                # Wait for DataTables to finish loading new page
                try:
                    wait.until(EC.invisibility_of_element_located((By.CSS_SELECTOR, ".dataTables_processing")))
                except:
                    pass
                
                time.sleep(2)
                
                page_num += 1
                
                # Safety limit
                if page_num > 100:
                    logger.warning("Reached page limit (100), stopping pagination")
                    break
                    
            except Exception as e:
                # No next button found - we're done
                logger.info(f"Could not find/click next button (likely on last page): {e}")
                break
        
        logger.info(f"Extracted {len(all_proposals)} total proposals from {page_num} page(s) using Selenium")
        return all_proposals
        
    except Exception as e:
        logger.error(f"Selenium error: {e}")
        raise
    finally:
        if driver:
            driver.quit()


def fetch_proposal_detail(proposal_id: str) -> Optional[Dict[str, str]]:
    """
    Fetch a single proposal detail page with retry logic.
    Returns dict with proposal data or None if both attempts fail.
    """
    url = f"https://service2.falun.se/forslag/show/{proposal_id}"
    
    # Rate limiting: 1 second delay
    time.sleep(1)
    
    for attempt in range(2):
        try:
            logger.info(f"Fetching detail page (attempt {attempt + 1}/2): {url}")
            response = requests.get(url, timeout=30)
            
            if response.status_code == 404:
                logger.error(f"Proposal {proposal_id} not found (404) at {url} (attempt {attempt + 1}/2)")
                if attempt == 1:
                    return None
                time.sleep(0.5)  # Brief delay before retry
                continue
            
            response.raise_for_status()
            
            # Parse the detail page
            soup = BeautifulSoup(response.text, 'lxml')
            
            proposal_data = {
                'proposal_id': proposal_id,
                'title': None,
                'status': None,
                'description': None,
                'summary': None,
                'decision': None,
                'votes': None,
                'end_date': None,
            }
            
            # Extract title (main heading)
            h1 = soup.find('h1') or soup.find('h2')
            if h1:
                proposal_data['title'] = h1.get_text(strip=True)
            
            # Extract status
            # Look for "Status" section - could be in <strong>, <b>, or as text node
            status_elem = soup.find(string=re.compile(r'^Status\s*$', re.I))
            if status_elem:
                # Find the next element or sibling that contains the status value
                parent = status_elem.find_parent()
                if parent:
                    # Look for next sibling or next element
                    next_elem = parent.find_next_sibling()
                    if next_elem:
                        status_text = next_elem.get_text(strip=True)
                    else:
                        # Try getting text from parent and removing the label
                        status_text = parent.get_text(strip=True)
                        status_text = re.sub(r'^Status\s*:?\s*', '', status_text, flags=re.I)
                    if status_text:
                        proposal_data['status'] = status_text
            
            # Alternative: look for status in bold/strong tags
            if not proposal_data['status']:
                for strong in soup.find_all(['strong', 'b']):
                    text = strong.get_text(strip=True)
                    if text and any(keyword in text.lower() for keyword in ['avslag', 'godkänd', 'utreds', 'besvarad', 'pågår']):
                        # Check if it's a status label or value
                        next_text = strong.find_next_sibling(string=True)
                        if next_text and next_text.strip():
                            proposal_data['status'] = next_text.strip()
                        else:
                            proposal_data['status'] = text
                        break
            
            # Extract "Motivering till avslag" or "Motivering från nämnd"
            decision_keywords = ['Motivering till avslag', 'Motivering från nämnd']
            for keyword in decision_keywords:
                elem = soup.find(string=re.compile(keyword, re.I))
                if elem:
                    parent = elem.find_parent()
                    if parent:
                        # Get the next sibling or parent's text
                        decision_text = parent.get_text(strip=True)
                        # Remove the label
                        decision_text = re.sub(rf'^{re.escape(keyword)}\s*:?\s*', '', decision_text, flags=re.I)
                        if decision_text:
                            proposal_data['decision'] = decision_text
                            break
            
            # Extract "Beskrivning" - look for heading and get following content
            desc_heading = soup.find(string=re.compile(r'^Beskrivning\s*$', re.I))
            if desc_heading:
                parent = desc_heading.find_parent()
                if parent:
                    # Get next sibling or parent's following siblings
                    next_p = parent.find_next_sibling(['p', 'div'])
                    if next_p:
                        desc_text = next_p.get_text(strip=True)
                    else:
                        desc_text = parent.find_next('p')
                        if desc_text:
                            desc_text = desc_text.get_text(strip=True)
                        else:
                            desc_text = parent.get_text(strip=True)
                            desc_text = re.sub(r'^Beskrivning\s*:?\s*', '', desc_text, flags=re.I)
                    if desc_text:
                        proposal_data['description'] = desc_text
            
            # Extract "Sammanfattning" - look for heading and get following content
            summary_heading = soup.find(string=re.compile(r'^Sammanfattning\s*$', re.I))
            if summary_heading:
                parent = summary_heading.find_parent()
                if parent:
                    next_p = parent.find_next_sibling(['p', 'div'])
                    if next_p:
                        summary_text = next_p.get_text(strip=True)
                    else:
                        summary_text = parent.find_next('p')
                        if summary_text:
                            summary_text = summary_text.get_text(strip=True)
                        else:
                            summary_text = parent.get_text(strip=True)
                            summary_text = re.sub(r'^Sammanfattning\s*:?\s*', '', summary_text, flags=re.I)
                    if summary_text:
                        proposal_data['summary'] = summary_text
            
            # Extract dates (look for YYYY-MM-DD pattern)
            date_pattern = re.compile(r'\d{4}-\d{2}-\d{2}')
            all_text = soup.get_text()
            dates = date_pattern.findall(all_text)
            if dates:
                # Use the first date found (could be end_date or created_at)
                proposal_data['end_date'] = dates[0]
            
            logger.info(f"Successfully fetched proposal {proposal_id}")
            return proposal_data
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Error fetching proposal {proposal_id} at {url} (attempt {attempt + 1}/2): HTTP {getattr(e.response, 'status_code', 'N/A')} - {e}")
            if attempt == 1:
                logger.error(f"Failed to fetch proposal {proposal_id} after 2 attempts. URL: {url}, Error: {e}")
                return None
            time.sleep(0.5)  # Brief delay before retry
            
        except Exception as e:
            logger.error(f"Unexpected error parsing proposal {proposal_id} at {url} (attempt {attempt + 1}/2): {e}")
            if attempt == 1:
                return None
            time.sleep(0.5)
    
    return None


def fetch_falun() -> List[Dict[str, str]]:
    """
    Main function to fetch all Falun proposals.
    Returns list of raw proposal dictionaries.
    """
    urls = read_falun_urls()
    all_proposals = []
    
    # Fetch list pages
    for page_type, url in urls.items():
        try:
            list_proposals = fetch_list_page(url, page_type)
            
            # For active proposals, set default status if missing
            if page_type == 'active':
                for prop in list_proposals:
                    if not prop.get('status'):
                        prop['status'] = 'röstning pågår'
            
            all_proposals.extend(list_proposals)
            
        except Exception as e:
            logger.error(f"Error processing {page_type} list page: {e}")
            continue
    
    logger.info(f"Found {len(all_proposals)} total proposals from list pages")
    
    # Fetch detail pages for all proposals
    detailed_proposals = []
    failed_count = 0
    
    for i, proposal in enumerate(all_proposals, 1):
        proposal_id = proposal['proposal_id']
        logger.info(f"Processing proposal {i}/{len(all_proposals)}: {proposal_id}")
        
        detail_data = fetch_proposal_detail(proposal_id)
        
        if detail_data:
            # Save the title from list page (it should take precedence)
            list_title = proposal.get('title')
            
            # Merge list page data with detail page data (detail page takes precedence for most fields)
            merged = {**proposal, **detail_data}
            
            # Restore the list page title (it should override detail page title)
            if list_title:
                merged['title'] = list_title
            
            # Ensure proposal_id is set
            merged['proposal_id'] = proposal_id
            detailed_proposals.append(merged)
        else:
            # Even if detail fetch fails, keep the list page data
            logger.warning(f"Using list page data only for proposal {proposal_id} (detail fetch failed)")
            detailed_proposals.append(proposal)
            failed_count += 1
    
    logger.info(f"Successfully fetched {len(detailed_proposals) - failed_count} detailed proposals, {failed_count} with list data only")
    
    return detailed_proposals

