"""Loading and counting for the statistics notebook (#141).

Reads only the committed data: data/kommuner.json and data/forslag/*.json.
Every function that leaves Förslag out of a figure also returns how many it
left out and why, so the notebook can state it beside the figure.

The Etikett grouping is our judgement, not the Kommun's (ADR-0012). It lives
in etikett-grupper.csv beside this file, never under data/.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
GROUPING_PATH = Path(__file__).with_name("etikett-grupper.csv")

GROUPS = ("för få röster", "ja", "nej", "utreds", "oklart")
TOM = "tom"  # no Etikett: null or empty text
OGRUPPERAD = "ogrupperad"  # an Etikett text missing from the grouping table
OUTCOME_GROUPS = ("ja", "nej")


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


# --- the Etikett grouping ------------------------------------------------


@dataclass(frozen=True)
class Group:
    group: str
    note: str
    reviewed: bool


def load_grouping(path: Path = GROUPING_PATH) -> dict[str, Group]:
    """Etikett text -> Group. Columns: etikett, grupp, anteckning, granskad."""
    grouping: dict[str, Group] = {}
    with open(path, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            etikett, group = row["etikett"], row["grupp"]
            if group not in GROUPS:
                raise ValueError(f"unknown group {group!r} for Etikett {etikett!r}")
            if etikett in grouping:
                raise ValueError(f"Etikett {etikett!r} is listed twice")
            grouping[etikett] = Group(group, row["anteckning"], row["granskad"].strip() == "ja")
    return grouping


def is_empty(etikett) -> bool:
    """No Etikett: null, NaN (how pandas loads null) or empty text."""
    return etikett is None or etikett == "" or (isinstance(etikett, float) and pd.isna(etikett))


def group_of(etikett: str | None, grouping: dict[str, Group]) -> str:
    if is_empty(etikett):
        return TOM
    entry = grouping.get(etikett)
    return entry.group if entry else OGRUPPERAD


def is_reviewed(grouping: dict[str, Group], etiketter) -> bool:
    """True when every non-empty Etikett in use has a reviewed row."""
    return all(
        etikett in grouping and grouping[etikett].reviewed
        for etikett in set(etiketter) if not is_empty(etikett)
    )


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


def funnel(df: pd.DataFrame) -> tuple[dict[str, int], dict[str, int]]:
    """Submitted -> reached the Tröskel -> Etikett states the outcome -> ja.

    Population: Förslag whose vote has ended, whose Kommun has a Tröskel and
    whose votes are known. Needs a `grupp` column.
    """
    open_ = df["voting_open"].astype(bool)
    no_troskel = ~open_ & df["troskel"].isna()
    no_votes = ~open_ & ~no_troskel & df["votes"].isna()
    kept = df[~open_ & ~no_troskel & ~no_votes]
    reached = kept[kept["votes"] >= kept["troskel"]]
    outcome = reached[reached["grupp"].isin(OUTCOME_GROUPS)]
    steps = {
        "inlämnade": len(kept),
        "nådde Tröskeln": len(reached),
        "Etiketten säger utfallet": len(outcome),
        "ja": int((outcome["grupp"] == "ja").sum()),
    }
    left_out = {
        "röstning pågår": int(open_.sum()),
        "ingen Tröskel": int(no_troskel.sum()),
        "inga röster": int(no_votes.sum()),
    }
    return steps, left_out


# --- stale Etiketter -----------------------------------------------------


def stale(df: pd.DataFrame, as_of: date) -> tuple[pd.DataFrame, dict[str, int]]:
    """Förslag grouped utreds, with the days since their vote ended in `days`.

    Needs `grupp`. Leaves out open votes, missing end dates, and end dates
    after `as_of` (a few closed Förslag carry one), so no age is negative.
    """
    utreds = df[df["grupp"] == "utreds"]
    as_of = pd.Timestamp(as_of)
    open_ = utreds["voting_open"].astype(bool)
    no_end = ~open_ & utreds["end_date"].isna()
    future = ~open_ & ~no_end & (utreds["end_date"] > as_of)
    kept = utreds[~open_ & ~no_end & ~future].copy()
    kept["days"] = (as_of - kept["end_date"]).dt.days
    return kept, {
        "inget slutdatum": int(no_end.sum()),
        "röstning pågår": int(open_.sum()),
        "slutdatum efter körningen": int(future.sum()),
    }
