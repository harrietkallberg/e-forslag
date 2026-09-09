"""Shared Supabase client construction for long-running batch jobs.

**One caller left: `scripts/map_decisions.py`.** ADR 0007 moved everything else
off PostgREST — Phase 1b converted `src/etl/` and `src/jobs/`, Phase 4 the two
backup scripts, and the ADR 0007 data migration reads Supabase over plain HTTP
rather than through this client. `map_decisions.py` is blocked on a human
mapping pass, so it was left working against Supabase rather than
half-migrated, and this module survives for it alone.

Delete the two together. When `map_decisions.py` is retired — after that
mapping pass, and after Supabase is decommissioned following the Phase 2 diff —
this file and `tests/etl/infra/test_supabase_client.py` go with it, and
`supabase` comes out of `requirements.txt`. Nothing else will be holding it up:
the comment there that says "still needed by scripts/" means this, and only
this.
"""

from __future__ import annotations

import httpx
from supabase import Client, ClientOptions, create_client


def create_service_client(url: str, key: str) -> Client:
    """Create a service-role client safe for thousands of sequential writes.

    postgrest-py defaults to ``http2=True``. After ~10k streams on one connection,
    edge proxies (e.g. Cloudflare in front of Supabase) send GOAWAY /
    ``ConnectionTerminated`` with ``last_stream_id`` around 19999, which surfaces
    as ``httpx.RemoteProtocolError`` and aborts jobs like Ämne embed/classify.
    HTTP/1.1 avoids that stream-id ceiling.
    """
    http = httpx.Client(
        http2=False,
        follow_redirects=True,
        timeout=httpx.Timeout(120.0),
    )
    return create_client(url, key, options=ClientOptions(httpx_client=http))
