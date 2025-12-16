
from datetime import datetime

def url_progress_num(status):
    if status == 'Röstning pågår':
        return 2
    elif status == "Utreds ej, för få röster":
        return 4
    elif ('Utreds' in status and 'Utreds ej' not in status) or status == 'Inväntar beslut från nämnd':
        return 3
    elif status == 'Godkänd' or status == 'Besvarad' or status == 'Genomförs' or status == 'Beslut taget':
        return 4
    elif status == 'Avslag' or status == 'Genomförs ej':
        return 4
    # default: inkommet, ej granskat
    else:
        return 1

def gbg_progress_num(status_text: str, result_text: str, decision_text: str) -> int:
    """
    Derive progress number for a Göteborgsförslag.
    Returns int: stage in process (1-4)
        1 = inkommet, ej granskat
        2 = publicerat för röstning
        3 = inväntar svar från nämnd
        4 = arkiverat
    """

    s = (status_text or "").lower()
    r = (result_text or "").lower()
    d = (decision_text or "").lower()

    # collecting signatures
    if "samlar underskrifter" in s:
        return 2

    # waiting on political decision after signatures
    elif "inväntar beslut från nämnd" in s and not r and not d:
        return 3

    # disqualified early or archived
    elif "uppfyller ej regelverket" in r or "godkänd arkiverad" in s:
        return 4

    # signature campaign ended (not enough signatures)
    elif "för få underskrifter" in r or "få underskrifter" in r:
        return 4

    # final decision exists (archived)
    elif d:
        return 4

    # default: inkommet, ej granskat
    else:
        return 1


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
