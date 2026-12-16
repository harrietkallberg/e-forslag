"""Every Kommun's public contact address: data/kommun-kontakt.json.

The "Saknas din kommun?" dialog opens an email to the reader's own Kommun, so
this list has all 290 Kommuner, not only the ones we fetch (data/kommuner.json).

Where it comes from:
- the Kommuner and their names, from SCB's region list (the same names as
  data/kommuner.json, such as "Göteborg" and "Gotland");
- each Kommun's email address, from Wikidata (P968), matched by kommunkod;
- a few addresses read by hand off the Kommun's own website, in MANUAL, where
  Wikidata has none.

Where Wikidata has several addresses, the one most likely to reach a person
who forwards mail is chosen (PREFERENCE). A Kommun with no address found has
an empty email; the dialog then mails us instead.

Run it again to refresh the list; nothing checks it automatically.

Usage (from the repo root):
    python fetch/kommun_kontakt.py
"""

from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
KONTAKT_PATH = REPO_ROOT / "data" / "kommun-kontakt.json"

SCB_URL = "https://api.scb.se/OV0104/v1/doris/sv/ssd/BE/BE0101/BE0101A/BefolkningNy"
WIKIDATA_URL = "https://query.wikidata.org/sparql"
WIKIDATA_QUERY = """
SELECT ?code ?email WHERE {
  ?k wdt:P31 wd:Q127448 ; wdt:P525 ?code ; wdt:P968 ?email .
}
"""
USER_AGENT = "e-forslag-statistics/1.0 (kommun contact list)"

# kommunkod -> (address, page it was read from, date read). Wikidata has none.
MANUAL = {
    "1435": (
        "kommun@tanum.se",
        "https://www.tanum.se/kommunpolitik/kontaktaoss.4.7664b4813898b7df98458dd.html",
        "2026-12-16",
    ),
    # karlskrona.se turns away automated reads; read in a browser.
    "1080": ("kundservice@karlskrona.se", "https://www.karlskrona.se", "2026-12-16"),
}

# Parts of an address, best first: a contact centre forwards mail to the right
# person; a board or an archive does not.
PREFERENCE = ("kontaktcenter", "servicecenter", "medborgarservice", "kundcenter",
              "kundtjanst", "kommun", "info")
# An archive or a board is the last choice, even when "kommun" is in its name.
AVOID = ("arkiv", "styrelse", "namnd", "nämnd")


def choose(addresses: list[str]) -> str:
    """The address most likely to reach someone who forwards it, or ""."""
    clean = sorted({a.removeprefix("mailto:").replace("­", "").strip().lower() for a in addresses} - {""})
    if not clean:
        return ""

    def rank(address: str) -> tuple[int, str]:
        local = address.split("@")[0]
        if any(part in local for part in AVOID):
            return (len(PREFERENCE) + 1, address)
        hits = [i for i, part in enumerate(PREFERENCE) if part in local]
        return (min(hits) if hits else len(PREFERENCE), address)

    return min(clean, key=rank)


def build(kommuner: list[tuple[str, str]], wikidata: dict[str, list[str]], checked: str) -> list[dict]:
    """kommuner: (kommunkod, name) from SCB. wikidata: kommunkod -> addresses."""
    entries = []
    for code, name in kommuner:
        if code in MANUAL:
            email, source, read_on = MANUAL[code]
        else:
            email, source, read_on = choose(wikidata.get(code, [])), "Wikidata", checked
        entries.append({"kod": code, "name": name, "email": email,
                        "source": source if email else "", "checked": read_on})
    return sorted(entries, key=lambda e: e["kod"])


def _get(url: str, accept: str) -> bytes:
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def fetch_kommuner() -> list[tuple[str, str]]:
    meta = json.loads(_get(SCB_URL, "application/json").decode("utf-8-sig"))
    region = next(v for v in meta["variables"] if v["code"] == "Region")
    return [(c, n) for c, n in zip(region["values"], region["valueTexts"]) if len(c) == 4]


def fetch_wikidata() -> dict[str, list[str]]:
    url = WIKIDATA_URL + "?" + urllib.parse.urlencode({"query": WIKIDATA_QUERY})
    rows = json.loads(_get(url, "application/sparql-results+json"))["results"]["bindings"]
    addresses: dict[str, list[str]] = {}
    for row in rows:
        addresses.setdefault(row["code"]["value"], []).append(row["email"]["value"])
    return addresses


def render(entries: list[dict]) -> str:
    return json.dumps(entries, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def load(path: Path = KONTAKT_PATH) -> list[dict]:
    return json.loads(path.read_bytes().decode("utf-8")) if path.exists() else []


def main() -> int:
    kommuner = fetch_kommuner()
    if len(kommuner) != 290:
        print(f"SCB listed {len(kommuner)} Kommuner, not 290; nothing written.", file=sys.stderr)
        return 1
    entries = build(kommuner, fetch_wikidata(), date.today().isoformat())
    KONTAKT_PATH.write_bytes(render(entries).encode("utf-8"))
    missing = [e["name"] for e in entries if not e["email"]]
    print(f"Wrote {KONTAKT_PATH}: {len(entries) - len(missing)} of {len(entries)} with an address.")
    if missing:
        print("No address for: " + ", ".join(missing), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
