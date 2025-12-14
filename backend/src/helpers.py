
from datetime import datetime

def status_num(status_text: str, result_text: str, decision_text: str) -> dict:
    """
    Derive structured status flags for a Göteborgsförslag.
    Returns dict:
        proposal_active: bool - still considered 'active' in feed
        voting_approved: bool - passed baseline rules
        voting_active: bool   - currently collecting signatures
        progress_num: int     - stage in process (0..4)
        pending: bool         - waiting on nämnd decision
        flagged: bool         - political decision went against voters' will
    """

    s = (status_text or "").lower()
    r = (result_text or "").lower()
    d = (decision_text or "").lower()

    status = {
        "proposal_active": True,
        "voting_approved": True,
        "voting_active": False,
        "progress_num": 0,
        "pending": False,
        "flagged": False,
    }

    # archived / closed marker: proposal shouldn't appear as "live"
    if "godkänd arkiverad" in s:
        status["proposal_active"] = False

    # disqualified early (rule violation)
    if "uppfyller ej regelverket" in r:
        status.update({
            "voting_approved": False,
            "progress_num": 1,
        })

    # collecting signatures
    elif "samlar underskrifter" in s:
        status["progress_num"] = 2
        status["voting_active"] = True

    # waiting on political decision after signatures
    elif "inväntar beslut från nämnd" in s and not r and not d:
        status.update({
            "progress_num": 3,
            "pending": True
        })

    # signature campaign ended (not enough signatures), but no decision text
    elif ("för få underskrifter" in r or "få underskrifter" in r) and not d:
        status["progress_num"] = 3

    # final decision exists
    elif d:
        if ("genomförs inte" in r or "genomf\u00f6rs inte" in r) or ("genomförs ej" in r or "genomf\u00f6rs ej" in r):
            status.update({
                "flagged": True,
                "progress_num": 4
            })
        elif "genomförs" in r or "genomf\u00f6rs" in r:
            status["progress_num"] = 4

    return status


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


def analyze_falun_statuses(proposals: list[dict]) -> dict:
    """
    Analyze all unique status strings from Falun proposals and create a mapping.
    Returns dict mapping status_string -> normalized_flags.
    """
    import logging
    logger = logging.getLogger(__name__)
    
    # Collect all unique status strings
    status_strings = set()
    for proposal in proposals:
        status = proposal.get('status')
        if status:
            status_strings.add(status.strip())
        else:
            # Active proposals without status default to "röstning pågår"
            status_strings.add("röstning pågår")
    
    logger.info(f"Found {len(status_strings)} unique status strings: {sorted(status_strings)}")
    
    # Build mapping using pattern matching
    status_mapping = {}
    
    for status_str in status_strings:
        status_lower = status_str.lower()
        
        # Initialize default flags
        flags = {
            "proposal_active": True,
            "voting_approved": True,
            "voting_active": False,
            "progress_num": 0,
            "pending": False,
            "flagged": False,
        }
        
        # Pattern matching (check more specific patterns first)
        
        # "utreds ej, för få röster" - not investigated, too few votes
        if "utreds ej" in status_lower and "för få röster" in status_lower:
            flags.update({
                "progress_num": 3,
                "voting_approved": False,
                "proposal_active": False,
            })
        
        # "för få röster" - too few votes (voting failed)
        elif "för få röster" in status_lower or "få röster" in status_lower:
            flags.update({
                "progress_num": 3,
                "voting_approved": False,
                "proposal_active": False,
            })
        
        # "godkänd" - approved (completed)
        elif "godkänd" in status_lower:
            flags.update({
                "progress_num": 4,
                "proposal_active": False,
            })
        
        # "avslag" - rejected (completed, flagged)
        elif "avslag" in status_lower:
            flags.update({
                "progress_num": 4,
                "proposal_active": False,
                "flagged": True,
            })
        
        # "utreds" (but not "utreds ej") - under investigation (pending)
        elif "utreds" in status_lower and "utreds ej" not in status_lower:
            flags.update({
                "progress_num": 3,
                "pending": True,
                "proposal_active": True,
            })
        
        # "besvarad" - answered (may be pending further action)
        elif "besvarad" in status_lower:
            flags.update({
                "progress_num": 3,
                "proposal_active": True,
            })
        
        # "röstning pågår" - voting in progress (active)
        elif "röstning pågår" in status_lower or "pågår" in status_lower:
            flags.update({
                "progress_num": 2,
                "voting_active": True,
                "proposal_active": True,
            })
        
        # Unknown status - use conservative defaults and log warning
        else:
            logger.warning(f"Unknown status pattern: '{status_str}' - using conservative defaults")
            flags.update({
                "progress_num": 0,
                "proposal_active": True,
            })
        
        status_mapping[status_str] = flags
    
    logger.info(f"Created status mapping for {len(status_mapping)} status types")
    return status_mapping


def status_num_falun(status_text: str, status_mapping: dict) -> dict:
    """
    Derive structured status flags for a Falun proposal using the status mapping.
    Returns dict with same structure as status_num().
    """
    import logging
    logger = logging.getLogger(__name__)
    
    if not status_text:
        # Default for active proposals without status
        status_text = "röstning pågår"
    
    status_text = status_text.strip()
    
    # Look up in mapping
    if status_text in status_mapping:
        return status_mapping[status_text].copy()
    
    # If not found, use conservative defaults and log warning
    logger.warning(f"Status '{status_text}' not found in mapping - using conservative defaults")
    return {
        "proposal_active": True,
        "voting_approved": True,
        "voting_active": False,
        "progress_num": 0,
        "pending": False,
        "flagged": False,
    }