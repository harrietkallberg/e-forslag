"""Loading and counting for the statistics notebook (#141).

Reads only the committed data: data/kommuner.json and data/forslag/*.json.
Every function that leaves Förslag out of a figure also returns how many it
left out and why, so the notebook can state it beside the figure.

How each Etikett is read, the Tillstånd it leaves open, is our judgement, not
the Kommun's (ADR-0012). It lives in etikett-tillstand.csv beside this file,
never under data/.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
READINGS_PATH = Path(__file__).with_name("etikett-tillstand.csv")


# --- loading -------------------------------------------------------------


def load(repo_root: Path = REPO_ROOT) -> pd.DataFrame:
    """One row per Förslag, with its Kommun's name and Tröskel."""
    data = repo_root / "data"
    kommuner = json.loads((data / "kommuner.json").read_bytes().decode("utf-8"))
    rows = []
    for kommun in kommuner:
        path = data / "forslag" / f"{kommun['id']}.json"
        if not path.exists():
            continue
        troskel = kommun.get("troskel") or {}
        for f in json.loads(path.read_bytes().decode("utf-8")):
            mark = f.get("ej_langre_listad")
            rows.append({
                "kommun_id": kommun["id"],
                "kommun": kommun["name"],
                "troskel": troskel.get("votes"),
                "troskel_kind": troskel.get("kind"),
                "id": f["id"],
                "title": f.get("title"),
                "votes": f.get("votes"),
                "end_date": f.get("end_date"),
                "etikett": f.get("etikett"),
                "voting_open": bool(f.get("voting_open")),
                "ej_langre_listad": mark is not None,
                "last_seen": (mark or {}).get("last_seen"),
            })
    df = pd.DataFrame(rows)
    df["troskel"] = df["troskel"].astype("Float64")
    df["votes"] = df["votes"].astype("Float64")
    df["end_date"] = pd.to_datetime(df["end_date"])
    df["last_seen"] = pd.to_datetime(df["last_seen"])
    df["year"] = df["end_date"].dt.year.astype("Int64")
    return df


# --- the Tillstånd an Etikett leaves open --------------------------------
#
# A Förslag is in exactly one Tillstånd. Its Etikett rarely says which: it
# leaves a set of them open, its möjliga Tillstånd. "Vidare" leaves beredning
# and every beslut open; "Avslag" leaves only beslut:nej. Not knowing is a
# larger set, never a value of its own. Status, Utfall and skäl are read off
# the set, and every count over it is a range (see `bounds`).

STATES = (
    "röstning",
    "stoppad:röster", "stoppad:avvisat", "stoppad:fel_kanal",
    "beredning",
    "beslut:ja", "beslut:delvis", "beslut:nej",
)
AFTER_VOTE = frozenset(STATES) - {"röstning"}
STOPPAD = frozenset(s for s in STATES if s.startswith("stoppad:"))
BESLUT = frozenset(s for s in STATES if s.startswith("beslut:"))
ALL = "*"  # in the table: every Tillstånd after the vote

TOM = "tom"  # no Etikett: null or empty text
EJ_I_TABELLEN = "ej i tabellen"  # an Etikett text the table doesn't list
I_TABELLEN = "i tabellen"

OKAND = "okänd"
STATUSES = ("röstning pågår", "under beredning", "avslutad", OKAND)
UTFALL = ("ja", "delvis", "nej", "beslutat, okänt utfall", "ej beslutat", "okänt")
SKAL = ("för få röster", "avvisat", "fel kanal", "okänt skäl")


def parse_states(text: str) -> frozenset[str]:
    """'beredning|beslut:*' -> its Tillstånd. '*' is every one after the vote."""
    states: set[str] = set()
    for part in (p.strip() for p in text.split("|")):
        if part == ALL:
            states |= AFTER_VOTE
        elif part.endswith(":*") and any(s.startswith(part[:-1]) for s in STATES):
            states |= {s for s in STATES if s.startswith(part[:-1])}
        elif part in STATES:
            states.add(part)
        else:
            raise ValueError(f"unknown Tillstånd {part!r} in {text!r}")
    return frozenset(states)


def format_states(states: frozenset[str]) -> str:
    """The inverse of parse_states, as short as it goes."""
    if states == AFTER_VOTE:
        return ALL
    parts, rest = [], set(states)
    for state in STATES:
        if state not in rest:
            continue
        prefix = state.split(":")[0] + ":"
        family = {s for s in STATES if s.startswith(prefix)} if ":" in state else set()
        if len(family) > 1 and family <= rest:
            parts.append(prefix + "*")
            rest -= family
        else:
            parts.append(state)
            rest.discard(state)
    return "|".join(parts)


@dataclass(frozen=True)
class Reading:
    states: frozenset[str]
    note: str
    reviewed: bool


def load_readings(path: Path = READINGS_PATH) -> dict[str, Reading]:
    """Etikett text -> Reading. Columns: etikett, möjliga, anteckning, granskad."""
    readings: dict[str, Reading] = {}
    with open(path, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            etikett = row["etikett"]
            if etikett in readings:
                raise ValueError(f"Etikett {etikett!r} is listed twice")
            states = parse_states(row["möjliga"])
            if not states <= AFTER_VOTE:
                raise ValueError(f"Etikett {etikett!r}: an Etikett is set after the vote")
            readings[etikett] = Reading(states, row["anteckning"], row["granskad"].strip() == "ja")
    return readings


def is_empty(etikett) -> bool:
    """No Etikett: null, NaN (how pandas loads null) or empty text."""
    return etikett is None or etikett == "" or (isinstance(etikett, float) and pd.isna(etikett))


def source_of(etikett, readings: dict[str, Reading]) -> str:
    if is_empty(etikett):
        return TOM
    return I_TABELLEN if etikett in readings else EJ_I_TABELLEN


def states_of(etikett, voting_open: bool, readings: dict[str, Reading]) -> frozenset[str]:
    """The Tillstånd left open by the Etikett and by whether the vote is open.

    An empty set means the two contradict each other (an open vote with an
    Etikett only set after it).
    """
    known = frozenset({"röstning"}) if voting_open else AFTER_VOTE
    if source_of(etikett, readings) != I_TABELLEN:
        return known
    return readings[etikett].states & known


def is_reviewed(readings: dict[str, Reading], etiketter) -> bool:
    """True when every non-empty Etikett in use has a reviewed row."""
    return all(
        etikett in readings and readings[etikett].reviewed
        for etikett in set(etiketter) if not is_empty(etikett)
    )


def _one(values: set[str]) -> str | None:
    return next(iter(values)) if len(values) == 1 else None


def status(states: frozenset[str]) -> str:
    """Where the Förslag is: one Status when every open Tillstånd agrees."""
    named = {"röstning": "röstning pågår", "beredning": "under beredning"}
    return _one({named.get(s, "avslutad") for s in states}) or OKAND


def utfall(states: frozenset[str]) -> str:
    """What was decided, as far as the open Tillstånd say."""
    if states and states <= BESLUT:
        return _one({s.split(":")[1] for s in states}) or "beslutat, okänt utfall"
    if states and not states & BESLUT:
        return "ej beslutat"
    return "okänt"


def skal(states: frozenset[str]) -> str:
    """Why it stopped without a decision; empty unless it surely stopped."""
    if not states or not states <= STOPPAD:
        return ""
    reason = _one({s.split(":")[1] for s in states})
    return {"röster": "för få röster", "avvisat": "avvisat", "fel_kanal": "fel kanal"}.get(reason, "okänt skäl")


def _votes_against_troskel(votes, troskel) -> str | None:
    """'under' or 'nådde', or None when there is nothing to compare.

    Zero votes say nothing: a Förslag avvisat or sent to the wrong channel is
    stopped before anyone votes.
    """
    if votes is None or troskel is None or pd.isna(votes) or pd.isna(troskel) or votes == 0:
        return None
    return "under" if votes < troskel else "nådde"


def narrow_by_votes(states: frozenset[str], votes, troskel) -> frozenset[str]:
    """The Tillstånd the Etikett leaves open, narrowed by votes against the Tröskel.

    Our judgement, applied after the Etikett's reading and kept apart from it:
    the Tröskel is trusted. Below it (and above zero), a Förslag that may have
    stopped for too few votes did. At or above it, it did not, unless that is
    all the Etikett allows. Never narrows to nothing: where the votes and the
    Etikett disagree, the Etikett stands (see `vote_conflict`).
    """
    side = _votes_against_troskel(votes, troskel)
    if side == "under" and "stoppad:röster" in states:
        return frozenset({"stoppad:röster"})
    if side == "nådde" and len(states) > 1:
        return states - {"stoppad:röster"}
    return states


def vote_conflict(states: frozenset[str], votes, troskel) -> str:
    """Where the Etikett's reading and the votes disagree, which way; else ''.

    'under, men inte för få röster': below the Tröskel, yet the Etikett rules
    out stopping for too few votes (an Avslag at 12 votes, say). 'nådde, men
    för få röster': at or above it, yet the Etikett says too few votes.
    """
    side = _votes_against_troskel(votes, troskel)
    if side == "under" and states and "stoppad:röster" not in states and "röstning" not in states:
        return "under, men inte för få röster"
    if side == "nådde" and states == frozenset({"stoppad:röster"}):
        return "nådde, men för få röster"
    return ""


def vote_conflict_footnote(df: pd.DataFrame) -> str:
    """The footnote on Förslag whose votes and Etikett disagree, in Swedish.

    Written for the statistics page as well as the notebook. Needs `konflikt`
    and `kommun_id`. Empty when nothing disagrees.
    """
    conflicts = df[df["konflikt"] != ""]
    if conflicts.empty:
        return ""
    reached = int((conflicts["konflikt"] == "nådde, men för få röster").sum())
    under = int((conflicts["konflikt"] == "under, men inte för få röster").sum())
    kommuner = conflicts["kommun_id"].nunique()
    parts = []
    if reached:
        parts.append(f"{reached} nådde Tröskeln men har en Etikett som säger för få röster")
    if under:
        parts.append(f"{under} låg under Tröskeln men har en Etikett som säger att de gick vidare, "
                     f"fick ett beslut eller avvisades")
    return (f"För {len(conflicts)} förslag, hos {kommuner} {'kommun' if kommuner == 1 else 'kommuner'}, "
            f"säger rösterna och Etiketten emot varandra: {' och '.join(parts)}. "
            f"Där räknar vi med det Etiketten säger.")


def bounds(states, target) -> tuple[int, int]:
    """How many Förslag are in `target`, as a range.

    At least: those whose open Tillstånd all lie in it. At most: those with
    any open Tillstånd in it. Contradictions (empty sets) count in neither.
    """
    target = frozenset(target)
    sets = list(states)
    return (sum(1 for s in sets if s and s <= target), sum(1 for s in sets if s & target))


# --- votes against the Tröskel -------------------------------------------


def share_of_troskel(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Each Förslag's votes ÷ its Kommun's Tröskel, in a `share` column."""
    no_troskel = df["troskel"].isna()
    no_votes = ~no_troskel & df["votes"].isna()
    kept = df[~no_troskel & ~no_votes].copy()
    kept["share"] = (kept["votes"] / kept["troskel"]).astype(float)
    return kept, {"ingen Tröskel": int(no_troskel.sum()), "inga röster": int(no_votes.sum())}


def bands(shares: pd.Series) -> dict[str, int]:
    return {
        "80–99 %": int(((shares >= 0.80) & (shares < 1.00)).sum()),
        "100–124 %": int(((shares >= 1.00) & (shares < 1.25)).sum()),
    }


# --- the funnel ----------------------------------------------------------


def funnel(df: pd.DataFrame) -> tuple[dict, dict[str, int]]:
    """Submitted -> reached the Tröskel -> decided -> ja or delvis.

    Population: Förslag whose vote has ended, whose Kommun has a Tröskel and
    whose votes are known. Needs a `möjliga` column. The first two steps are
    counts; the last two are (at least, at most) ranges over those that
    reached the Tröskel.
    """
    open_ = df["voting_open"].astype(bool)
    no_troskel = ~open_ & df["troskel"].isna()
    no_votes = ~open_ & ~no_troskel & df["votes"].isna()
    kept = df[~open_ & ~no_troskel & ~no_votes]
    reached = kept[kept["votes"] >= kept["troskel"]]
    steps = {
        "inlämnade": len(kept),
        "nådde Tröskeln": len(reached),
        "beslutade": bounds(reached["möjliga"], BESLUT),
        "ja eller delvis": bounds(reached["möjliga"], {"beslut:ja", "beslut:delvis"}),
    }
    left_out = {
        "röstning pågår": int(open_.sum()),
        "ingen Tröskel": int(no_troskel.sum()),
        "inga röster": int(no_votes.sum()),
    }
    return steps, left_out


# --- Etiketter that may never have been updated ---------------------------


def stale(df: pd.DataFrame, as_of: date, certain: bool = True) -> tuple[pd.DataFrame, dict[str, int]]:
    """Förslag possibly still under beredning, with the days since their vote ended in `days`.

    certain=True: the Etikett says beredning and nothing else ("Utreds").
    certain=False: the Etikett says it went further, not whether it has been
    decided since ("Vidare"): beredning is open, so is some beslut, and no
    stoppad is. An empty or archive-only Etikett (every Tillstånd open) is in
    neither, since nothing says it reached beredning. Needs `möjliga`. Leaves out open
    votes, missing end dates, and end dates after `as_of` (a few closed
    Förslag carry one), so no age is negative.
    """
    only = frozenset({"beredning"})
    if certain:
        picked = df[df["möjliga"].map(lambda s: s == only)]
    else:
        picked = df[df["möjliga"].map(lambda s: "beredning" in s and s != only and not s & STOPPAD)]
    as_of = pd.Timestamp(as_of)
    open_ = picked["voting_open"].astype(bool)
    no_end = ~open_ & picked["end_date"].isna()
    future = ~open_ & ~no_end & (picked["end_date"] > as_of)
    kept = picked[~open_ & ~no_end & ~future].copy()
    kept["days"] = (as_of - kept["end_date"]).dt.days
    return kept, {
        "inget slutdatum": int(no_end.sum()),
        "röstning pågår": int(open_.sum()),
        "slutdatum efter körningen": int(future.sum()),
    }
