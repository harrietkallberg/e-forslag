"""
Helper script to analyze all unique decision/status values from archived/completed proposals.
For URL-based municipalities: Fetches JSON from archived URLs and extracts decisions (3rd element).
For Göteborg: Fetches all proposals, filters out active ones (Status="Samlar underskrifter"), 
  then extracts Resultat and Status values from archived/completed proposals only.
Both approaches use the same categorization logic, categorizing decisions into: 
disqualified, low_votes, pending, formal_decisions (approved/denied/decided_but_unknown).
"""
import json
import os
import time
import requests
from pathlib import Path
from typing import Tuple, List
from dotenv import load_dotenv
from src.url_fetch import list_municipalities, read_municipality_urls
from src.gbg_fetch import fetch_goteborg
from collections import Counter

def load_category_files(backend_dir: Path) -> dict:
    """
    Load all category files and return a dict mapping decision -> category.
    Also returns the formal_decisions subcategories.
    """
    categories = {
        'disqualified': set(),
        'low_votes': set(),
        'pending': set(),
        'formal_approved': set(),
        'formal_denied': set(),
        'formal_decided_but_unknown': set(),
    }
    
    # Load disqualified
    disqualified_file = backend_dir / "data" / "disqualified_proposal.json"
    if disqualified_file.exists():
        with open(disqualified_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            categories['disqualified'] = set(data.get('disqualified_decisions', []))
    
    # Load low_votes
    low_votes_file = backend_dir / "data" / "low_votes.json"
    if low_votes_file.exists():
        with open(low_votes_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            categories['low_votes'] = set(data.get('low_votes_decisions', []))
    
    # Load pending
    pending_file = backend_dir / "data" / "pending.json"
    if pending_file.exists():
        with open(pending_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            categories['pending'] = set(data.get('pending_decisions', []))
    
    # Load formal_decisions (nested structure)
    formal_file = backend_dir / "data" / "formal_decisions.json"
    if formal_file.exists():
        with open(formal_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            formal = data.get('formal_decisions', {})
            categories['formal_approved'] = set(formal.get('approved', []))
            categories['formal_denied'] = set(formal.get('denied', []))
            categories['formal_decided_but_unknown'] = set(formal.get('decided but unknown', []))
    
    return categories


def categorize_decision(decision: str, categories: dict, debug_uncategorized: bool = False) -> str:
    """Return the category name for a given decision."""
    category_order = [
        'disqualified', 'low_votes', 'pending', 
        'formal_approved', 'formal_denied', 'formal_decided_but_unknown'
    ]
    
    for cat in category_order:
        if decision in categories[cat]:
            return cat
    
    # Uncategorized - debug if requested
    if debug_uncategorized:
        print(f"      DEBUG: Decision '{decision}' not found in any category")
        print(f"        Length: {len(decision)} chars, Repr: {repr(decision)}")
        
        # Find close matches
        all_category_decisions = set().union(*[categories[cat] for cat in category_order])
        decision_lower = decision.lower()
        close_matches = []
        
        for cat_decision in all_category_decisions:
            cat_lower = cat_decision.lower()
            if decision_lower == cat_lower:
                close_matches.append(f"EXACT MATCH (case): '{cat_decision}'")
            elif decision_lower in cat_lower or cat_lower in decision_lower:
                close_matches.append(f"Contains substring: '{cat_decision}'")
            elif decision.replace(' ', '') == cat_decision.replace(' ', ''):
                close_matches.append(f"Same without spaces: '{cat_decision}'")
        
        if close_matches:
            print(f"        Close matches found:")
            for match in close_matches[:5]:
                print(f"          - {match}")
        else:
            print(f"        No close matches found (total in categories: {len(all_category_decisions)})")
    
    return 'uncategorized'


def categorize_decisions(decisions: list, categories: dict, debug: bool = True) -> dict:
    """Categorize a list of decisions and return categorized dict."""
    categorized = {
        'disqualified': [], 'low_votes': [], 'pending': [],
        'formal_approved': [], 'formal_denied': [], 'formal_decided_but_unknown': [],
        'uncategorized': []
    }
    
    for decision in decisions:
        category = categorize_decision(decision, categories, debug_uncategorized=debug)
        categorized[category].append(decision)
    
    return categorized


def build_result(total_proposals: int, unique_decisions: list, decision_counts: dict, 
                 categorized: dict, **extra_fields) -> dict:
    """Build standardized result dictionary."""
    result = {
        'total_proposals': total_proposals,
        'unique_decisions': unique_decisions,
        'decision_counts': dict(decision_counts),
        'categorized': {
            'disqualified_text': categorized['disqualified'],
            'low_votes_text': categorized['low_votes'],
            'pending_text': categorized['pending'],
            'formal_approved_text': categorized['formal_approved'],
            'formal_denied_text': categorized['formal_denied'],
            'formal_decided_but_unknown_text': categorized['formal_decided_but_unknown'],
            'uncategorized_text': categorized['uncategorized']
        }
    }
    result.update(extra_fields)  # Add any extra fields (e.g., active_proposals, archived_proposals)
    return result


def print_categorization_summary(municipality: str, unique_decisions: list, categorized: dict):
    """Print summary of categorization results."""
    print(f"  Categorized {len(unique_decisions)} unique decisions:")
    category_labels = {
        'disqualified': 'disqualified',
        'low_votes': 'low_votes',
        'pending': 'pending',
        'formal_approved': 'formal_approved',
        'formal_denied': 'formal_denied',
        'formal_decided_but_unknown': 'formal_decided_but_unknown',
        'uncategorized': 'UNCATEGORIZED'
    }
    
    for cat, label in category_labels.items():
        if categorized[cat]:
            count = f" ({len(categorized[cat])})" if cat == 'uncategorized' else ""
            print(f"    - {label}{count}: {categorized[cat]}")


def extract_goteborg_decisions(data: list) -> Tuple[List[str], int, int]:
    """Extract decisions from Göteborg data, filtering out active proposals."""
    active_status = "Samlar underskrifter"
    archived_data = [item for item in data if item.get("Status", "").strip() != active_status]
    active_data = [item for item in data if item.get("Status", "").strip() == active_status]
    
    decisions = []
    for item in archived_data:
        for field in ["Resultat", "Status"]:
            value = item.get(field)
            if value:
                decisions.append(str(value).strip())
    
    return decisions, len(active_data), len(archived_data)


def extract_url_decisions(json_data: dict) -> list:
    """Extract decisions from URL-based municipality JSON data."""
    decisions = []
    for row in json_data.get('rows', []):
        if isinstance(row, list) and len(row) > 2 and row[2]:
            decisions.append(str(row[2]).strip())
    return decisions


def analyze_goteborg_decisions(categories: dict, backend_dir: Path) -> dict:
    """Analyze Göteborg proposals - fetch, filter active, categorize archived."""
    print(f"\nAnalyzing goteborg...")
    
    # Load API key
    env_local_path = backend_dir / ".env.local"
    env_path = backend_dir / ".env"
    if env_local_path.exists():
        load_dotenv(env_local_path)
    elif env_path.exists():
        load_dotenv(env_path)
    
    api_key = os.environ.get('GOTEBORG_API_KEY')
    if not api_key:
        print("  Error: GOTEBORG_API_KEY not found")
        return {'error': 'GOTEBORG_API_KEY not found'}
    
    try:
        print("  Fetching Göteborg API data...")
        all_data = fetch_goteborg(api_key)
        print(f"  Found {len(all_data)} total proposals")
        
        decisions, active_count, archived_count = extract_goteborg_decisions(all_data)
        print(f"  Active proposals: {active_count}, Archived/completed: {archived_count}")
        
        decision_counts = Counter(decisions)
        unique_decisions = sorted(set(decisions))
        categorized = categorize_decisions(unique_decisions, categories, debug=True)
        
        result = build_result(
            len(all_data), unique_decisions, decision_counts, categorized,
            active_proposals=active_count, archived_proposals=archived_count
        )
        
        print_categorization_summary("goteborg", unique_decisions, categorized)
        return result
        
    except Exception as e:
        print(f"  Error analyzing goteborg: {e}")
        import traceback
        traceback.print_exc()
        return {'error': str(e)}


def analyze_all_decisions():
    """
    Fetch all archived proposal data and collect unique decision/status values.
    Categorizes decisions per municipality into disqualified, low_votes, pending, formal.
    Returns dict mapping municipality -> categorized decisions.
    """
    backend_dir = Path(__file__).parent
    output_file = backend_dir / "data" / "unique_decisions.json"
    
    # Ensure data directory exists
    (backend_dir / "data").mkdir(exist_ok=True)
    
    # Load category files
    categories = load_category_files(backend_dir)
    print(f"Loaded categories:")
    print(f"  - disqualified: {len(categories['disqualified'])} decisions")
    print(f"  - low_votes: {len(categories['low_votes'])} decisions")
    print(f"  - pending: {len(categories['pending'])} decisions")
    print(f"  - formal_approved: {len(categories['formal_approved'])} decisions")
    print(f"  - formal_denied: {len(categories['formal_denied'])} decisions")
    print(f"  - formal_decided_but_unknown: {len(categories['formal_decided_but_unknown'])} decisions")
    
    # Get all municipalities from ListedURLS.txt
    municipalities = list_municipalities()
    print(f"\nFound {len(municipalities)} municipalities to analyze (from ListedURLS.txt)")
    
    all_results = {}
    all_unique_decisions = set()
    
    # Process URL-based municipalities
    for municipality in municipalities:
        print(f"\nAnalyzing {municipality}...")
        try:
            urls = read_municipality_urls(municipality)
            archived_url = urls.get('archived')
            if not archived_url:
                print(f"  No archived URL found for {municipality}")
                continue
            
            # Fetch archived data
            timestamp = int(time.time() * 1000)
            api_url = f"{archived_url}?_={timestamp}"
            print(f"  Fetching: {api_url}")
            response = requests.get(api_url, timeout=30)
            response.raise_for_status()
            json_data = response.json()
            
            rows = json_data.get('rows', [])
            print(f"  Found {len(rows)} archived proposals")
            
            # Extract, categorize, and build result
            decisions = extract_url_decisions(json_data)
            decision_counts = Counter(decisions)
            unique_decisions = sorted(set(decisions))
            categorized = categorize_decisions(unique_decisions, categories, debug=True)
            
            all_results[municipality] = build_result(len(rows), unique_decisions, decision_counts, categorized)
            all_unique_decisions.update(unique_decisions)
            
            print_categorization_summary(municipality, unique_decisions, categorized)
            time.sleep(0.5)  # Rate limiting
            
        except Exception as e:
            print(f"  Error analyzing {municipality}: {e}")
            all_results[municipality] = {'error': str(e)}
            continue
    
    # Analyze Göteborg (GBG)
    gbg_result = analyze_goteborg_decisions(categories, backend_dir)
    if 'error' not in gbg_result:
        all_results['goteborg'] = gbg_result
        all_unique_decisions.update(gbg_result.get('unique_decisions', []))
    else:
        all_results['goteborg'] = gbg_result
    
    # Sort municipalities alphabetically for JSON output
    sorted_results = {k: all_results[k] for k in sorted(all_results.keys())}
    
    # Create summary
    total_municipalities = len(municipalities) + (1 if 'goteborg' in all_results else 0)
    summary = {
        'total_municipalities': total_municipalities,
        'successful_municipalities': len([r for r in all_results.values() if 'error' not in r]),
        'all_unique_decisions': sorted(list(all_unique_decisions)),
        'municipalities': sorted_results
    }
    
    # Write to JSON file
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    
    print(f"\n{'='*60}")
    print(f"Analysis complete!")
    print(f"Total unique decisions across all municipalities: {len(all_unique_decisions)}")
    print(f"Results written to: {output_file}")
    print(f"{'='*60}")
    
    return summary

if __name__ == "__main__":
    analyze_all_decisions()
