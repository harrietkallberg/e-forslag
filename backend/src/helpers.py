
import json
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Set, Any

# Cache for unique_decisions.json (loaded once)
_unique_decisions_cache: Optional[Dict] = None


def _load_unique_decisions() -> Dict:
    """
    Load unique_decisions.json with municipality-specific categorized decisions.
    Returns the full JSON structure.
    """
    global _unique_decisions_cache
    if _unique_decisions_cache is not None:
        return _unique_decisions_cache
    
    backend_dir = Path(__file__).parent.parent
    unique_decisions_file = backend_dir / "data" / "unique_decisions.json"
    
    if not unique_decisions_file.exists():
        raise FileNotFoundError(f"unique_decisions.json not found at {unique_decisions_file}")
    
    with open(unique_decisions_file, 'r', encoding='utf-8') as f:
        _unique_decisions_cache = json.load(f)
    
    return _unique_decisions_cache


def _get_municipality_categories(municipality: str) -> Dict[str, Set[str]]:
    """
    Get municipality-specific categorized decisions from unique_decisions.json.
    Returns dict mapping category name -> set of decisions for this municipality.
    """
    unique_decisions = _load_unique_decisions()
    municipalities = unique_decisions.get('municipalities', {})
    
    municipality_data = municipalities.get(municipality.lower())
    if not municipality_data:
        # Municipality not found, return empty categories
        return {
            'disqualified': set(),
            'low_votes': set(),
            'pending': set(),
            'formal_approved': set(),
            'formal_denied': set(),
            'formal_decided_but_unknown': set(),
        }
    
    categorized = municipality_data.get('categorized', {})
    
    return {
        'disqualified': set(categorized.get('disqualified_text', [])),
        'low_votes': set(categorized.get('low_votes_text', [])),
        'pending': set(categorized.get('pending_text', [])),
        'formal_approved': set(categorized.get('formal_approved_text', [])),
        'formal_denied': set(categorized.get('formal_denied_text', [])),
        'formal_decided_but_unknown': set(categorized.get('formal_decided_but_unknown_text', [])),
    }


def calculate_derived_fields(decision: Optional[str], municipality: str) -> Dict[str, Any]:
    """
    Calculate progress_num and decision fields based on municipality-specific categorized decisions.
    Uses categorized decisions from unique_decisions.json for the specific municipality.
    
    This function is only called for archived proposals. Active proposals are handled
    before calling this function (they get progress_num=2, decision=None).
    
    Args:
        decision: The decision/status string to categorize (for archived proposals)
        municipality: Municipality code (e.g., 'goteborg', 'falun', 'boden')

    Returns:
        Dict with keys:
            'progress_num': int (1-4)
                1 = inkommet, ej granskat (default for uncategorized archived)
                3 = inväntar svar från nämnd (pending decisions)
                4 = arkiverat (disqualified, low votes, formal decisions)
            'decision': str (the original decision text, or None if empty)
    """
    categories = _get_municipality_categories(municipality)
    
    decision_text = (decision or "").strip()
    if not decision_text:
        # No decision text: default to progress_num 1 (uncategorized)
        return {
            'progress_num': 1,
            'raw_decision': None,
            'standardized_decision': None,
        }
    
    # Check municipality-specific categories in priority order
    if decision_text in categories['disqualified']:
        progress_num = 4  # Disqualified before voting
        standardized_decision = 'Disqualified'
    elif decision_text in categories['low_votes']:
        progress_num = 4  # Went to voting but failed
        standardized_decision = 'Not Enough Votes'
    elif decision_text in categories['pending']:
        progress_num = 3  # Waiting for decision
        standardized_decision = 'Pending'
    elif decision_text in categories['formal_approved']:
        progress_num = 4  # Formal decision made - approved
        standardized_decision = 'Approved'
    elif decision_text in categories['formal_denied']:
        progress_num = 4  # Formal decision made - denied
        standardized_decision = 'Denied'
    elif decision_text in categories['formal_decided_but_unknown']:
        progress_num = 4  # Formal decision made - unknown outcome
        standardized_decision = 'Decided but Unknown'
    else:
        # Uncategorized archived: default to 1
        progress_num = 1
        standardized_decision = None
    
    return {
        'progress_num': progress_num,
        'raw_decision': decision_text,  # Original decision text
        'standardized_decision': standardized_decision,  # Standardized decision text
    }



def to_ts(val):
    if not val:
        return None
    try:
        return datetime.fromisoformat(val).isoformat() + "Z"
    except Exception:
        return None


def to_int(val):
    if val is None:
        return None
    try:
        return int(str(val).strip())
    except ValueError:
        return None
