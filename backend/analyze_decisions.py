"""
Helper script to analyze all unique decision/status values from archived proposals.
Fetches JSON from all archived URLs in ListedURLS.txt and extracts the third element (index 2) from each row.
Categorizes decisions into: disqualified, low_votes, pending, formal_decisions.

Note: This only processes municipalities from ListedURLS.txt, NOT Göteborg (GBG).
"""
import json
import time
import requests
from pathlib import Path
from src.url_fetch import list_municipalities, read_municipality_urls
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


def categorize_decision(decision: str, categories: dict) -> str:
    """
    Return the category name for a given decision.
    """
    if decision in categories['disqualified']:
        return 'disqualified'
    elif decision in categories['low_votes']:
        return 'low_votes'
    elif decision in categories['pending']:
        return 'pending'
    elif decision in categories['formal_approved']:
        return 'formal_approved'
    elif decision in categories['formal_denied']:
        return 'formal_denied'
    elif decision in categories['formal_decided_but_unknown']:
        return 'formal_decided_but_unknown'
    else:
        return 'uncategorized'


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
    
    # Get all municipalities from ListedURLS.txt (excludes GBG)
    municipalities = list_municipalities()
    print(f"\nFound {len(municipalities)} municipalities to analyze (from ListedURLS.txt, excluding GBG)")
    
    all_results = {}
    all_unique_decisions = set()
    
    for municipality in municipalities:
        print(f"\nAnalyzing {municipality}...")
        try:
            # Get archived URL for this municipality
            urls = read_municipality_urls(municipality)
            archived_url = urls.get('archived')
            
            if not archived_url:
                print(f"  No archived URL found for {municipality}")
                continue
            
            # Fetch the JSON data
            timestamp = int(time.time() * 1000)
            api_url_with_timestamp = f"{archived_url}?_={timestamp}"
            
            print(f"  Fetching: {api_url_with_timestamp}")
            response = requests.get(api_url_with_timestamp, timeout=30)
            response.raise_for_status()
            json_data = response.json()
            
            # Extract rows
            rows = json_data.get('rows', [])
            print(f"  Found {len(rows)} archived proposals")
            
            # Extract third element (index 2) from each row - this is the status/decision field
            decisions = []
            for row in rows:
                if isinstance(row, list) and len(row) > 2:
                    decision = row[2]  # Third element (index 2)
                    if decision:  # Only add non-empty values
                        decisions.append(str(decision).strip())
            
            # Count unique decisions
            decision_counts = Counter(decisions)
            unique_decisions = sorted(set(decisions))
            
            # Categorize decisions for this municipality
            categorized = {
                'disqualified': [],
                'low_votes': [],
                'pending': [],
                'formal_approved': [],
                'formal_denied': [],
                'formal_decided_but_unknown': [],
                'uncategorized': []
            }
            
            for decision in unique_decisions:
                category = categorize_decision(decision, categories)
                categorized[category].append(decision)
            
            # Build result for this municipality
            all_results[municipality] = {
                'total_proposals': len(rows),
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
            
            all_unique_decisions.update(unique_decisions)
            
            # Print summary for this municipality
            print(f"  Categorized {len(unique_decisions)} unique decisions:")
            if categorized['disqualified']:
                print(f"    - disqualified: {categorized['disqualified']}")
            if categorized['low_votes']:
                print(f"    - low_votes: {categorized['low_votes']}")
            if categorized['pending']:
                print(f"    - pending: {categorized['pending']}")
            if categorized['formal_approved']:
                print(f"    - formal_approved: {categorized['formal_approved']}")
            if categorized['formal_denied']:
                print(f"    - formal_denied: {categorized['formal_denied']}")
            if categorized['formal_decided_but_unknown']:
                print(f"    - formal_decided_but_unknown: {categorized['formal_decided_but_unknown']}")
            if categorized['uncategorized']:
                print(f"    - UNCATEGORIZED: {categorized['uncategorized']}")
            
            # Rate limiting
            time.sleep(0.5)
            
        except Exception as e:
            print(f"  Error analyzing {municipality}: {e}")
            all_results[municipality] = {
                'error': str(e)
            }
            continue
    
    # Create summary
    summary = {
        'total_municipalities': len(municipalities),
        'successful_municipalities': len([r for r in all_results.values() if 'error' not in r]),
        'all_unique_decisions': sorted(list(all_unique_decisions)),
        'municipalities': all_results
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
