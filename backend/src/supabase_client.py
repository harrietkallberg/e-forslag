"""Shared Supabase client construction for long-running batch jobs."""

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
