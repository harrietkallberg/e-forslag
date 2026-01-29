"""
Script to check if all decisions in unique_decisions.json are present in category files
and that each decision appears only once across all category files.
"""
import json
from pathlib import Path
from collections import defaultdict

def load_all_decisions(backend_dir: Path) -> list:
    """Load all_unique_decisions from unique_decisions.json"""
    unique_file = backend_dir / "data" / "unique_decisions.json"
    with open(unique_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('all_unique_decisions', [])

def load_category_decisions(backend_dir: Path) -> dict:
    """Load all decisions from all four category files"""
    categories = {
        'disqualified': [],
        'low_votes': [],
        'pending': [],
        'formal_approved': [],
        'formal_denied': [],
        'formal_decided_but_unknown': []
    }
    
    # Load disqualified
    disqualified_file = backend_dir / "data" / "disqualified_proposal.json"
    if disqualified_file.exists():
        with open(disqualified_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            categories['disqualified'] = data.get('disqualified_decisions', [])
    
    # Load low_votes
    low_votes_file = backend_dir / "data" / "low_votes.json"
    if low_votes_file.exists():
        with open(low_votes_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            categories['low_votes'] = data.get('low_votes_decisions', [])
    
    # Load pending
    pending_file = backend_dir / "data" / "pending.json"
    if pending_file.exists():
        with open(pending_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            categories['pending'] = data.get('pending_decisions', [])
    
    # Load formal_decisions (nested structure)
    formal_file = backend_dir / "data" / "formal_decisions.json"
    if formal_file.exists():
        with open(formal_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            formal = data.get('formal_decisions', {})
            categories['formal_approved'] = formal.get('approved', [])
            categories['formal_denied'] = formal.get('denied', [])
            categories['formal_decided_but_unknown'] = formal.get('decided but unknown', [])
    
    return categories

def main():
    backend_dir = Path(__file__).parent
    
    # Load all unique decisions
    all_unique = set(load_all_decisions(backend_dir))
    print(f"Total unique decisions in unique_decisions.json: {len(all_unique)}")
    
    # Load category decisions
    categories = load_category_decisions(backend_dir)
    
    # Flatten all category decisions into a single set
    all_categorized = set()
    category_map = {}  # decision -> list of categories it appears in
    
    for category_name, decisions in categories.items():
        for decision in decisions:
            all_categorized.add(decision)
            if decision not in category_map:
                category_map[decision] = []
            category_map[decision].append(category_name)
    
    print(f"\nTotal decisions in category files: {len(all_categorized)}")
    print(f"\nBreakdown by category:")
    for category_name, decisions in categories.items():
        print(f"  - {category_name}: {len(decisions)} decisions")
    
    # Check 1: Are all unique_decisions present in category files?
    missing_from_categories = all_unique - all_categorized
    extra_in_categories = all_categorized - all_unique
    
    print(f"\n{'='*60}")
    print("CHECK 1: Coverage Analysis")
    print(f"{'='*60}")
    print(f"Decisions in unique_decisions.json but NOT in any category file: {len(missing_from_categories)}")
    if missing_from_categories:
        print("\nMissing decisions:")
        for decision in sorted(missing_from_categories):
            print(f"  - {decision}")
    
    print(f"\nDecisions in category files but NOT in unique_decisions.json: {len(extra_in_categories)}")
    if extra_in_categories:
        print("\nExtra decisions (not in unique_decisions.json):")
        for decision in sorted(extra_in_categories):
            print(f"  - {decision}")
    
    # Check 2: Are there duplicates (decisions appearing in multiple categories)?
    duplicates = {decision: cats for decision, cats in category_map.items() if len(cats) > 1}
    
    print(f"\n{'='*60}")
    print("CHECK 2: Duplicate Analysis")
    print(f"{'='*60}")
    print(f"Decisions appearing in multiple categories: {len(duplicates)}")
    if duplicates:
        print("\nDuplicates found:")
        for decision, cats in sorted(duplicates.items()):
            print(f"  - '{decision}' appears in: {', '.join(cats)}")
    else:
        print("✓ No duplicates found - each decision appears in exactly one category!")
    
    # Summary
    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    if not missing_from_categories and not duplicates:
        print("✓ All checks passed!")
        print("  - All unique_decisions are present in category files")
        print("  - No decisions appear in multiple categories")
    else:
        if missing_from_categories:
            print("✗ Some decisions are missing from category files")
        if duplicates:
            print("✗ Some decisions appear in multiple categories")

if __name__ == "__main__":
    main()

