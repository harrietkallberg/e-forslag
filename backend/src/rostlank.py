"""Attach Röstlänk for the standard show/matter URL pattern."""


def attach_rostlank(parts: dict):
    """
    Standard provider: `{base_url}/show/{matter_id}` (trailing slash on base stripped).
    Returns None when either part is missing — never invent a host.
    """
    matter_id = str(parts.get("matter_id") or "").strip()
    base_url = str(parts.get("base_url") or "").strip()
    if not matter_id or not base_url:
        return None
    return f"{base_url.rstrip('/')}/show/{matter_id}"
