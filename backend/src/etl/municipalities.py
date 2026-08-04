"""Shared, cross-municipality constants and helpers.

Currently just the Göteborg special-case (it's the one municipality on a
different API/decision-mapping path), but this is the intended home for any
future municipality-level helpers rather than duplicating them per-module.
"""

# Canonical Göteborg id for Ämne pipeline (ADR 0003 / #38). Exact match only —
# never substring, never bare `goteborg` (map drift is #41).
GBG_MUNICIPALITY_SAFE_NAME = "goteborg-1480"


def is_goteborg_municipality(safe_name: object) -> bool:
    return str(safe_name or "") == GBG_MUNICIPALITY_SAFE_NAME