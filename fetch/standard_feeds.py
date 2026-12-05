"""The feeds most Kommuner share: two list feeds and one detail page per Förslag.

Ported from the old backend's `etl/extract/url_fetch.py` and `html_text.py`,
with everything that served Neon, storage or embeddings left behind (ADR-0009).

A standard-provider Kommun has a base_url and a service_number in the Kommun
list. From them come:

- the active list feed, `{base}activedata/{service}`: Förslag open for voting;
- the archived list feed, `{base}archiveddata/{service}`: closed Förslag, with
  the Etikett the Kommun put on each;
- each Förslag's page, `{base}show/{id}`: its body and attachments.

Errors are raised, never softened: a feed that fails makes the whole Kommun
fail (ADR-0005), and the caller decides what a failed detail page means.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, NavigableString

logger = logging.getLogger(__name__)

# The waits between list-feed attempts: three attempts over about twelve
# seconds. Long enough to ride out a host that refused one connection and
# answered again seconds later; short enough that a Kommun that is really down
# fails fast.
LIST_FEED_RETRY_WAITS = (2, 10)

# Gateway statuses: something in front of the portal could not reach it just
# now. A 500 is the portal itself failing, and a 4xx is it refusing the
# request; asking again changes neither.
TRANSIENT_HTTP_STATUSES = frozenset({502, 503, 504})

# Pause before each detail page, to be gentle with the Kommun's site.
DETAIL_PAGE_PAUSE = 0.5

HttpGet = Callable[..., requests.Response]


def feed_urls(kommun: dict) -> tuple[str, str]:
    """The active and archived list feed URLs of a standard-provider Kommun."""
    stem = kommun["base_url"].rstrip("/")
    service = kommun["service_number"]
    return f"{stem}/activedata/{service}", f"{stem}/archiveddata/{service}"


def forslag_link(base_url: str, forslag_id: str) -> str:
    """The Förslag's page on the Kommun's own site."""
    return f"{base_url.rstrip('/')}/show/{forslag_id}"


def fetch_listed(
    kommun: dict,
    *,
    http_get: HttpGet = requests.get,
    sleep: Callable[[float], None] = time.sleep,
) -> list[dict]:
    """Every Förslag the Kommun's two list feeds list now.

    Each has id, title, end_date, votes, etikett and voting_open. Raises if
    either feed fails, including a feed with rows of which none is usable: a
    changed row shape must not read as the Kommun unlisting everything.
    """
    active_url, archived_url = feed_urls(kommun)
    return _listed_in(active_url, "active", http_get, sleep) + _listed_in(
        archived_url, "archived", http_get, sleep
    )


def _listed_in(url: str, page_type: str, http_get: HttpGet, sleep) -> list[dict]:
    rows = _get_rows(url, http_get, sleep)
    listed = parse_list_rows(rows, page_type)
    if rows and not listed:
        raise ValueError(f"Invalid feed {url}: no usable rows")
    return listed


def parse_list_rows(rows: list, page_type: str) -> list[dict]:
    """List-feed rows as Förslag fields.

    An active row is [id, title, end date, votes, ...]; an archived row is
    [id, title, Etikett, end date, votes, ...]. Rows without an id are skipped.
    """
    listed = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 4 or row[0] is None:
            continue
        forslag_id = str(row[0])
        if not forslag_id:
            continue
        if page_type == "active":
            etikett, end_date, votes, voting_open = None, row[2], row[3], True
        else:
            if len(row) < 5:
                continue
            etikett, end_date, votes, voting_open = row[2], row[3], row[4], False
        listed.append(
            {
                "id": forslag_id,
                "title": row[1],
                "end_date": to_date(end_date),
                "votes": to_int(votes),
                # Verbatim, as the Kommun wrote it (ADR-0002).
                "etikett": etikett,
                "voting_open": voting_open,
            }
        )
    return listed


def to_date(value: object) -> str | None:
    """A feed date as YYYY-MM-DD, or None when it has none."""
    if not value:
        return None
    match = re.match(r"\d{4}-\d{2}-\d{2}", str(value).strip())
    return match.group(0) if match else None


def to_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(str(value).strip())
    except ValueError:
        return None


def is_transient(error: BaseException) -> bool:
    """Whether a failed list-feed request is worth asking again.

    Transient means the host was not there for a moment: the connection was
    refused or reset, the request timed out, or a gateway answered for it.
    A host that answered wrongly (a 4xx, a body that is not a feed) is not.
    """
    if isinstance(error, requests.HTTPError):
        return getattr(error.response, "status_code", None) in TRANSIENT_HTTP_STATUSES
    return isinstance(
        error,
        (
            requests.ConnectionError,
            requests.Timeout,
            requests.exceptions.ChunkedEncodingError,
            ConnectionError,
            TimeoutError,
        ),
    )


def _get_rows(url: str, http_get: HttpGet, sleep: Callable[[float], None]) -> list:
    attempts = len(LIST_FEED_RETRY_WAITS) + 1
    for attempt in range(1, attempts + 1):
        # A fresh cache-buster each attempt, so a retry is never answered from
        # a cache that stored the failure.
        timestamp = int(time.time() * 1000)
        try:
            response = http_get(f"{url}?_={timestamp}", timeout=30)
            response.raise_for_status()
            break
        except Exception as error:
            if attempt == attempts or not is_transient(error):
                raise
            wait = LIST_FEED_RETRY_WAITS[attempt - 1]
            logger.warning(
                "feed %s failed on attempt %d of %d (%s); retrying in %ss",
                url, attempt, attempts, error, wait,
            )
            sleep(wait)
    rows = response.json().get("rows")
    if not isinstance(rows, list):
        raise ValueError(f"Invalid feed {url}: expected a rows list")
    return rows


def fetch_details(
    base_url: str,
    forslag_id: str,
    *,
    http_get: HttpGet = requests.get,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """A Förslag's body and attachments, read from its page. Raises on failure."""
    sleep(DETAIL_PAGE_PAUSE)
    response = http_get(forslag_link(base_url, forslag_id), timeout=30)
    response.raise_for_status()
    return parse_details(response.text, base_url)


def parse_details(html: str, base_url: str) -> dict:
    """Body and attachments from a Förslag's page.

    The body follows a <strong>Beskrivning</strong> label. Attachments are the
    links after a <strong>Bifogade filer</strong> label, e.g.
    `<p><strong>Bifogade filer</strong><br><a href="/forslag/file/1/0">a.png</a></p>`,
    with domain-relative hrefs resolved against base_url. The standard pages
    show no recipient, so this gives none.
    """
    soup = BeautifulSoup(html, "lxml")
    body = None
    label = soup.find("strong", string=re.compile(r"^Beskrivning", re.I))
    if label:
        container = label.find_parent(["p", "div"])
        if container:
            body = re.sub(
                r"^Beskrivning\s*:?\s*", "", text_with_line_breaks(container), flags=re.I
            )
    attachments = []
    label = soup.find("strong", string=re.compile(r"^Bifogade filer", re.I))
    if label:
        container = label.find_parent(["p", "div"])
        if container:
            attachments = [
                {"name": a.get_text(strip=True), "url": urljoin(base_url, a["href"])}
                for a in container.find_all("a", href=True)
            ]
    return {"body": body, "attachments": attachments}


_BLOCK_TAGS = {"article", "blockquote", "div", "li", "p", "section"}


def text_with_line_breaks(container) -> str:
    """Rendered text of `container`, keeping only the line breaks a reader sees.

    `get_text()` welds paragraphs together and `get_text("\\n")` breaks at
    every inline tag; this breaks only at <br> and block tags.
    """
    parts: list[str] = []

    def line_break():
        if parts and parts[-1] != "\n":
            parts.append("\n")

    def visit(node):
        if isinstance(node, NavigableString):
            text = re.sub(r"\s+", " ", str(node))
            if text.strip():
                parts.append(text)
            return
        if node.name == "br":
            line_break()
            return
        is_block = node is not container and node.name in _BLOCK_TAGS
        if is_block:
            line_break()
        for child in node.children:
            visit(child)
        if is_block:
            line_break()

    visit(container)
    return "\n".join(
        line.strip() for line in "".join(parts).split("\n") if line.strip()
    )
