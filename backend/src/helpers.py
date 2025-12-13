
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
