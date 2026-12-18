"""Loading and counting for the statistics notebook (#141).

Reads only the fetched data (python fetch/hf_datasets.py download): data/kommuner.json and data/forslag/*.json.
Their Swedish keys are translated to English column names in `load`, once.
Every function that leaves Förslag out of a figure also returns how many it
left out and why, so the notebook can state it beside the figure.

How each Etikett is read, the Tillstånd it leaves open, is our judgement, not
the Kommun's (ADR-0012). It lives in label-states.csv beside this file, never
under data/.

Code names for the glossary's terms are listed in CONTEXT.md (Förslag =
proposal, Kommun = municipality, Etikett = label, Tröskel = threshold,
Tillstånd = state, Aktiv/Arkiverad = feed, Läge = stage, Utfall = outcome,
Skäl = reason).
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
READINGS_PATH = Path(__file__).with_name("label-states.csv")

# TODO(#156, low priority): data/kommuner.json holds one Tröskel per Kommun, today's.
# Until it can hold a Tröskel with dates, a Förslag whose vote ended before the date
# here is measured against the earlier Tröskel instead. Only Kommuner whose own rules
# state the change: Östersund's say 25 before 2026, 65 from 2026
# (docs/research/0142-feasibility/sources/e-forslag-regler-per-kommun.md). Remove this once #156 is done.
EARLIER_THRESHOLDS = {"Östersund": (pd.Timestamp("2026-01-01"), 25)}


# --- loading -------------------------------------------------------------


def load(repo_root: Path = REPO_ROOT) -> pd.DataFrame:
    """One row per proposal, with its municipality's name and threshold.

    The threshold is today's, except where EARLIER_THRESHOLDS says the
    Kommun had another before the proposal's end date.
    """
    data = repo_root / "data"
    municipalities = json.loads((data / "kommuner.json").read_bytes().decode("utf-8"))
    rows = []
    for municipality in municipalities:
        path = data / "forslag" / f"{municipality['id']}.json"
        if not path.exists():
            continue
        threshold = municipality.get("troskel") or {}
        for proposal in json.loads(path.read_bytes().decode("utf-8")):
            mark = proposal.get("ej_langre_listad")
            rows.append({
                "municipality_id": municipality["id"],
                "municipality": municipality["name"],
                "threshold": threshold.get("votes"),
                "threshold_kind": threshold.get("kind"),
                "id": proposal["id"],
                "title": proposal.get("title"),
                "votes": proposal.get("votes"),
                "end_date": proposal.get("end_date"),
                "label": proposal.get("etikett"),
                "voting_open": bool(proposal.get("voting_open")),
                "no_longer_listed": mark is not None,
                "last_seen": (mark or {}).get("last_seen"),
            })
    df = pd.DataFrame(rows)
    df["threshold"] = df["threshold"].astype("Float64")
    df["votes"] = df["votes"].astype("Float64")
    df["end_date"] = pd.to_datetime(df["end_date"])
    df["last_seen"] = pd.to_datetime(df["last_seen"])
    df["year"] = df["end_date"].dt.year.astype("Int64")
    for name, (until, votes) in EARLIER_THRESHOLDS.items():
        df.loc[(df["municipality"] == name) & (df["end_date"] < until), "threshold"] = votes
    return df


# --- the states a label leaves open --------------------------------------
#
# A proposal is in exactly one state (Tillstånd). Its label rarely says which:
# it leaves a set of them open. "Vidare" leaves beredning and every beslut
# open; "Avslag" leaves only beslut:nej. Not knowing is a larger set, never a
# value of its own. Stage, outcome and reason are read off the set, and every
# count over it is a range (see `bounds`). The state codes and every value
# below are Swedish: they are entries, shown as they are.

STATES = (
    "röstning",
    "stoppad:röster", "stoppad:avvisat", "stoppad:fel_kanal",
    "beredning",
    "beslut:ja", "beslut:delvis", "beslut:nej",
)
AFTER_VOTE = frozenset(STATES) - {"röstning"}
STOPPED = frozenset(s for s in STATES if s.startswith("stoppad:"))
DECIDED = frozenset(s for s in STATES if s.startswith("beslut:"))
ALL = "*"  # in the table: every state after the vote

# Where a proposal's label stands in the table.
EMPTY = "tom"  # no label: null or empty text
NOT_IN_TABLE = "ej i tabellen"
IN_TABLE = "i tabellen"

FEEDS = ("aktiv", "arkiverad")  # the municipality's list: open for votes, or not
STAGES = ("pågår", "klart", "okänt")  # our Läge: under way, done, or unknown
OUTCOMES = ("ja", "delvis", "nej", "beslutat, okänt utfall", "ej beslutat", "okänt")
REASONS = ("för få röster", "avvisat", "fel kanal", "okänt skäl")


def parse_states(text: str) -> frozenset[str]:
    """'beredning|beslut:*' -> its states. '*' is every one after the vote."""
    states: set[str] = set()
    for part in (p.strip() for p in text.split("|")):
        if part == ALL:
            states |= AFTER_VOTE
        elif part.endswith(":*") and any(s.startswith(part[:-1]) for s in STATES):
            states |= {s for s in STATES if s.startswith(part[:-1])}
        elif part in STATES:
            states.add(part)
        else:
            raise ValueError(f"unknown state {part!r} in {text!r}")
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
    """Label text -> Reading. Columns: label, possible_states, note, reviewed."""
    readings: dict[str, Reading] = {}
    with open(path, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            label = row["label"]
            if label in readings:
                raise ValueError(f"label {label!r} is listed twice")
            states = parse_states(row["possible_states"])
            if not states <= AFTER_VOTE:
                raise ValueError(f"label {label!r}: a label is set after the vote")
            readings[label] = Reading(states, row["note"], row["reviewed"].strip() == "ja")
    return readings


def is_empty(label) -> bool:
    """No label: null, NaN (how pandas loads null) or empty text."""
    return label is None or label == "" or (isinstance(label, float) and pd.isna(label))


def label_source(label, readings: dict[str, Reading]) -> str:
    if is_empty(label):
        return EMPTY
    return IN_TABLE if label in readings else NOT_IN_TABLE


def label_states(label, voting_open: bool, readings: dict[str, Reading]) -> frozenset[str]:
    """The states left open by the label alone, and by whether the vote is open.

    An empty set means the two contradict each other (an open vote with a
    label only set after it).
    """
    known = frozenset({"röstning"}) if voting_open else AFTER_VOTE
    if label_source(label, readings) != IN_TABLE:
        return known
    return readings[label].states & known


def is_reviewed(readings: dict[str, Reading], labels) -> bool:
    """True when every non-empty label in use has a reviewed row."""
    return all(
        label in readings and readings[label].reviewed
        for label in set(labels) if not is_empty(label)
    )


def _one(values: set[str]) -> str | None:
    return next(iter(values)) if len(values) == 1 else None


def feed(voting_open: bool) -> str:
    """The municipality's list the proposal is on: aktiv while open for votes, else arkiverad.

    Göteborg's third list, Förslag under behandling, counts as arkiverad.
    """
    return "aktiv" if voting_open else "arkiverad"


def stage(states: frozenset[str]) -> str:
    """Our Läge: pågår (röstning or beredning), klart (stopped or decided),
    or okänt when the open states disagree. An aktiv proposal is pågår; its
    feed tells röstning from beredning."""
    under_way = {"röstning", "beredning"}
    return _one({"pågår" if s in under_way else "klart" for s in states}) or "okänt"


def outcome(states: frozenset[str]) -> str:
    """What was decided (Utfall), as far as the open states say."""
    if states and states <= DECIDED:
        return _one({s.split(":")[1] for s in states}) or "beslutat, okänt utfall"
    if states and not states & DECIDED:
        return "ej beslutat"
    return "okänt"


def reason(states: frozenset[str]) -> str:
    """Why it stopped without a decision (Skäl); empty unless it surely stopped."""
    if not states or not states <= STOPPED:
        return ""
    code = _one({s.split(":")[1] for s in states})
    return {"röster": "för få röster", "avvisat": "avvisat", "fel_kanal": "fel kanal"}.get(code, "okänt skäl")


def _votes_against_threshold(votes, threshold) -> str | None:
    """'below' or 'reached', or None when there is nothing to compare.

    Zero votes say nothing: a proposal avvisat or sent to the wrong channel is
    stopped before anyone votes. Nor does a threshold of zero or less, which
    every proposal would reach.
    """
    if votes is None or threshold is None or pd.isna(votes) or pd.isna(threshold):
        return None
    if votes == 0 or threshold <= 0:
        return None
    return "below" if votes < threshold else "reached"


def narrow_by_votes(states: frozenset[str], votes, threshold) -> frozenset[str]:
    """The states the label leaves open, narrowed by votes against the threshold.

    Our judgement, applied after the label's reading and kept apart from it:
    the threshold is trusted. Below it (and above zero), a proposal that may
    have stopped for too few votes did. At or above it, it did not, unless
    that is all the label allows. Never narrows to nothing: where the votes
    and the label disagree, the label stands (see `vote_conflict`).
    """
    side = _votes_against_threshold(votes, threshold)
    if side == "below" and "stoppad:röster" in states:
        return frozenset({"stoppad:röster"})
    if side == "reached" and len(states) > 1:
        return states - {"stoppad:röster"}
    return states


def vote_conflict(states: frozenset[str], votes, threshold) -> str:
    """Where the label's reading and the votes disagree, which way; else ''.

    'under, men inte för få röster': below the threshold, yet the label says
    the proposal went further: beredning or a beslut (an Avslag at 12 votes,
    say). A label that says it was stopped otherwise, avvisat or fel kanal, is
    no conflict: those stop before or regardless of the vote. 'nådde, men för
    få röster': at or above it, yet the label says too few votes.
    """
    side = _votes_against_threshold(votes, threshold)
    if side == "below" and states and not states & (STOPPED | {"röstning"}):
        return "under, men inte för få röster"
    if side == "reached" and states == frozenset({"stoppad:röster"}):
        return "nådde, men för få röster"
    return ""


def vote_conflict_footnote(df: pd.DataFrame) -> str:
    """The footnote on proposals whose votes and label disagree, in Swedish.

    Written for the statistics page as well as the notebook. Needs
    `vote_conflict`, `municipality_id` and `threshold_kind`; with
    `municipality` it also names each Kommun holding more than a tenth of the
    conflicts. Empty when nothing disagrees.
    """
    conflicts = df[df["vote_conflict"] != ""]
    if conflicts.empty:
        return ""
    reached = int((conflicts["vote_conflict"] == "nådde, men för få röster").sum())
    below = int((conflicts["vote_conflict"] == "under, men inte för få röster").sum())
    municipalities = conflicts["municipality_id"].nunique()
    parts = []
    if reached:
        parts.append(f"{reached} nådde Tröskeln men har en Etikett som säger för få röster")
    if below:
        parts.append(f"{below} låg under Tröskeln men har en Etikett som säger att de gick vidare "
                     f"eller fick ett beslut")
    estimated = int((conflicts["threshold_kind"] == "uppskattad").sum())
    if estimated == len(conflicts):
        kinds = "Alla gäller en uppskattad Tröskel. "
    elif estimated:
        kinds = f"{estimated} av dem gäller en uppskattad Tröskel. "
    else:
        kinds = "Alla gäller en verifierad Tröskel. "
    most = ""
    if "municipality" in conflicts and municipalities > 1:
        counts = conflicts["municipality"].value_counts()
        named = counts[counts * 10 > len(conflicts)]
        if not named.empty:
            names = [f"{count} {'av dem ' if i == 0 else ''}hos {name}"
                     for i, (name, count) in enumerate(named.items())]
            most = f"{' och '.join(names)}. "
    return (f"För {len(conflicts)} förslag, hos {municipalities} "
            f"{'kommun' if municipalities == 1 else 'kommuner'}, "
            f"säger rösterna och Etiketten emot varandra: {' och '.join(parts)}. "
            f"{most}{kinds}Där räknar vi med det Etiketten säger.")


def bounds(states, target) -> tuple[int, int]:
    """How many proposals are in `target`, as a range.

    At least: those whose open states all lie in it. At most: those with any
    open state in it. Contradictions (empty sets) count in neither.
    """
    target = frozenset(target)
    sets = list(states)
    return (sum(1 for s in sets if s and s <= target), sum(1 for s in sets if s & target))


# --- votes against the threshold ----------------------------------------


def share_of_threshold(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Each proposal's votes ÷ its municipality's threshold, in a `share` column."""
    no_threshold = df["threshold"].isna() | (df["threshold"].fillna(0) <= 0)
    no_votes = ~no_threshold & df["votes"].isna()
    kept = df[~no_threshold & ~no_votes].copy()
    kept["share"] = (kept["votes"] / kept["threshold"]).astype(float)
    return kept, {"no threshold": int(no_threshold.sum()), "no votes": int(no_votes.sum())}


def bands(shares: pd.Series) -> dict[str, int]:
    return {
        "80–99 %": int(((shares >= 0.80) & (shares < 1.00)).sum()),
        "100–124 %": int(((shares >= 1.00) & (shares < 1.25)).sum()),
    }


# --- labels that may never have been updated -----------------------------


def stale(df: pd.DataFrame, as_of: date) -> tuple[pd.DataFrame, dict[str, int]]:
    """Proposals whose label says beredning and nothing else ("Utreds"), with
    the days since their vote ended in `days`.

    These are the arkiverade proposals whose Läge is pågår. Needs
    `possible_states`. Leaves out open votes, missing end dates, and end dates
    after `as_of` (a few closed proposals carry one), so no age is negative.
    """
    picked = df[df["possible_states"].map(lambda s: s == frozenset({"beredning"}))]
    as_of = pd.Timestamp(as_of)
    open_ = picked["voting_open"].astype(bool)
    no_end = ~open_ & picked["end_date"].isna()
    future = ~open_ & ~no_end & (picked["end_date"] > as_of)
    kept = picked[~open_ & ~no_end & ~future].copy()
    kept["days"] = (as_of - kept["end_date"]).dt.days
    return kept, {
        "no end date": int(no_end.sum()),
        "active": int(open_.sum()),
        "end date after the run": int(future.sum()),
    }


# --- the three Etikett tables ----------------------------------------------
#
# Population for all three: arkiverade proposals. An aktiv one is in röstning
# whatever its label, so it says nothing about the conventions. Each needs the
# `label_states` and `possible_states` columns the notebook adds.

NO_LABEL = "(ingen Etikett)"
DAYS_PER_MONTH = 30.44


def _share(value: float) -> str:
    return f"{value:.0%}".replace("%", " %")


def _pct(part: int, whole: int) -> str:
    return _share(part / whole) if whole else "–"


def _range(low: str, high: str) -> str:
    return low if low == high else f"{low}–{high}"


def _closed(df: pd.DataFrame) -> pd.DataFrame:
    return df[~df["voting_open"].astype(bool)]


def _label_text(label) -> str:
    return NO_LABEL if is_empty(label) else label


CERTAINTY = ("fullt", "delvis", "otillräckligt")


def certainty(states: frozenset[str]) -> str:
    """How far we can map a proposal: fullt (one Tillstånd), delvis (several,
    but its Läge is known: we know whether it is done), or otillräckligt (not
    even that)."""
    if len(states) == 1:
        return "fullt"
    return "delvis" if stage(states) != "okänt" else "otillräckligt"


def label_table(df: pd.DataFrame, readings: dict[str, Reading]) -> pd.DataFrame:
    """Table 1: every Etikett text on an arkiverad proposal, and how we read it.

    One row per text, most used first: the proposals and municipalities
    carrying it, our reading, the Läge, Utfall and Skäl read off it, how far
    it maps on its own (`certainty`), our note, and whether it is reviewed. An empty
    label is one row, `NO_LABEL`, read as every state after the vote.
    """
    closed = _closed(df).assign(label=lambda d: d["label"].map(_label_text))
    use = (closed.groupby("label")
           .agg(proposals=("id", "size"),
                municipalities=("municipality_id", "nunique"),
                names=("municipality", lambda s: ", ".join(s.value_counts().index[:3])
                                                + (" …" if s.nunique() > 3 else "")))
           .sort_values(["proposals", "municipalities"], ascending=False))
    rows = []
    for label, row in use.iterrows():
        reading = readings.get(label)
        states = reading.states if reading else AFTER_VOTE
        rows.append({
            "label": label,
            "proposals": int(row["proposals"]),
            "municipalities": int(row["municipalities"]),
            "used_by": row["names"],
            "possible_states": format_states(states) if label == NO_LABEL or reading else "ej i tabellen",
            "stage": stage(states),
            "outcome": outcome(states),
            "reason": reason(states),
            "certainty": certainty(states),
            "note": reading.note if reading else "",
            "reviewed": "ja" if reading and reading.reviewed else "",
        })
    return pd.DataFrame(rows).set_index("label")


def certainty_counts(df: pd.DataFrame) -> pd.Series:
    """Every proposal today: the aktiv ones, then the arkiverade by how far we
    can map them. Sums to every proposal."""
    closed = _closed(df)
    levels = closed["possible_states"].map(certainty).value_counts().reindex(CERTAINTY, fill_value=0)
    return pd.concat([pd.Series({"aktiv": len(df) - len(closed)}), levels])


def certainty_by_municipality(df: pd.DataFrame) -> pd.DataFrame:
    """Per municipality, the share of its arkiverade proposals at each level
    of `certainty`. Best mapped first."""
    closed = _closed(df)
    table = (pd.crosstab(closed["municipality"], closed["possible_states"].map(certainty), normalize="index")
             .reindex(columns=CERTAINTY, fill_value=0.0))
    table.insert(0, "labels", closed.groupby("municipality")["label"].agg(lambda s: s.map(_label_text).nunique()))
    table.insert(0, "proposals", closed.groupby("municipality").size())
    table.columns.name = None
    table["mapped"] = table["fullt"] + table["delvis"]
    return table.sort_values(["mapped", "fullt", "proposals"], ascending=False)


def certainty_footnote(df: pd.DataFrame, min_n: int = 30) -> str:
    """Appendix C's finding, in Swedish: how much of the material we can map,
    and how much that differs between municipalities. The extremes are taken
    among municipalities with at least `min_n` arkiverade proposals."""
    counts = certainty_counts(df)
    n = int(counts[list(CERTAINTY)].sum())
    table = certainty_by_municipality(df)
    big = table[table["proposals"] >= min_n]
    low = big.iloc[-1]
    complete = int((big["mapped"] >= 1).sum())
    closed = _closed(df)
    texts = closed["label"].map(_label_text)
    shared = (closed[texts != NO_LABEL].assign(label=texts).groupby("label")["municipality_id"]
              .nunique().sort_values(ascending=False))
    return (
        f"Av {len(df)} förslag i dag är {counts['aktiv']} öppna för röstning. Av de {n} arkiverade kan "
        f"vi kartlägga {counts['fullt']} helt ({_pct(counts['fullt'], n)}) och {counts['delvis']} delvis "
        f"({_pct(counts['delvis'], n)}: vi vet om förslaget är klart, men inte allt). För "
        f"{counts['otillräckligt']} ({_pct(counts['otillräckligt'], n)}) säger Etiketten inte ens det. "
        f"Det beror på kommunens sätt att skriva: bland kommuner med minst {min_n} förslag går andelen "
        f"helt eller delvis kartlagda från {_share(low['mapped'])} i {low.name} till 100 % i {complete} "
        f"av dem. {int((shared > 1).sum())} av {len(shared)} Etikett-texter används av mer än en kommun "
        f"('{shared.index[0]}' av {int(shared.iloc[0])}), och ingenting i datan säger om samma text "
        f"betyder samma sak hos dem."
    )


TARGETS = {
    "beslut: ja": frozenset({"beslut:ja"}),
    "beslut: delvis": frozenset({"beslut:delvis"}),
    "beslut: nej": frozenset({"beslut:nej"}),
    "beslut: alla": DECIDED,
    "beredning": frozenset({"beredning"}),
    "stoppad: för få röster": frozenset({"stoppad:röster"}),
    "stoppad: avvisat": frozenset({"stoppad:avvisat"}),
    "stoppad: fel kanal": frozenset({"stoppad:fel_kanal"}),
}


def gap_by_label(df: pd.DataFrame, target) -> pd.Series:
    """The arkiverade proposals that may be in `target` but need not be, per
    label text: what makes the range between at least and at most."""
    target = frozenset(target)
    closed = _closed(df)
    maybe = closed[closed["possible_states"].map(lambda s: bool(s & target) and not s <= target)]
    counts = maybe["label"].map(_label_text).value_counts().sort_index()
    return counts.sort_values(ascending=False, kind="stable")  # ties in text order


def drift(df: pd.DataFrame, targets: dict = TARGETS, top: int = 3) -> pd.DataFrame:
    """Table 2: per Tillstånd, how many arkiverade proposals are surely in it
    and how many may be, and the labels that make most of the difference."""
    closed = _closed(df)
    n = len(closed)
    rows = []
    for name, target in targets.items():
        low, high = bounds(closed["possible_states"], target)
        gap = gap_by_label(df, target)
        rows.append({
            "state": name, "at_least": low, "at_most": high,
            "at_least_share": _pct(low, n), "at_most_share": _pct(high, n),
            "label_only": "–".join(map(str, bounds(closed["label_states"], target))),
            "most_of_the_gap": "; ".join(f"{label} ({count})" for label, count in gap.iloc[:top].items()),
        })
    return pd.DataFrame(rows).set_index("state")


# --- three cases: what the unclear proposals could look like ----------------

# How well a Tillstånd went for whoever proposed it, best first. Beredning sits
# between delvis and nej: the proposal is still alive.
BEST_FIRST = (
    "beslut:ja", "beslut:delvis", "beredning", "beslut:nej",
    "stoppad:avvisat", "stoppad:fel_kanal", "stoppad:röster",
)
SEGMENTS = {
    "ja": frozenset({"beslut:ja"}),
    "delvis": frozenset({"beslut:delvis"}),
    "nej": frozenset({"beslut:nej"}),
    "beredning": frozenset({"beredning"}),
    "stoppad": STOPPED,
}
UNCLEAR = "oklart"
CASES = ("känt i dag", "så illa som möjligt", "mittemellan", "så bra som möjligt")


def _states_or_all(states: frozenset[str]) -> frozenset[str]:
    return states or AFTER_VOTE  # a contradiction leaves everything after the vote open


def extreme_state(states: frozenset[str], best: bool) -> str:
    """The one Tillstånd a proposal is put in under an extreme case: the best
    its states allow, or the worst."""
    order = BEST_FIRST if best else BEST_FIRST[::-1]
    states = _states_or_all(states)
    return next(s for s in order if s in states)


def base_proportions(df: pd.DataFrame, leave_out: str | None = None) -> pd.Series:
    """How the fully mapped arkiverade proposals spread over the Tillstånd:
    the middle case's assumption. `leave_out` drops one municipality (by
    name) from the base, as a check on how much it sets the middle."""
    closed = _closed(df)
    if leave_out:
        closed = closed[closed["municipality"] != leave_out]
    known = closed[closed["possible_states"].map(len) == 1]["possible_states"].map(lambda s: next(iter(s)))
    return known.value_counts().reindex(BEST_FIRST, fill_value=0).astype(float)


def spread(states: frozenset[str], base: pd.Series) -> dict[str, float]:
    """One proposal spread over its possible Tillstånd in the base's
    proportions, so the weights sum to 1. Evenly if the base has none of them."""
    states = _states_or_all(states)
    weights = {s: float(base.get(s, 0.0)) for s in states}
    total = sum(weights.values())
    if not total:
        return {s: 1 / len(states) for s in states}
    return {s: w / total for s, w in weights.items()}


def _segment(state: str) -> str:
    return next(name for name, members in SEGMENTS.items() if state in members)


def scenarios(df: pd.DataFrame, leave_out: str | None = None) -> pd.DataFrame:
    """The arkiverade proposals as they could look, one row per case in
    `CASES`, one column per segment. Every row sums to every arkiverad
    proposal. *känt i dag* counts only the fully mapped ones and puts the
    rest in `UNCLEAR`; the extremes put each unclear proposal in its best or
    worst Tillstånd; *mittemellan* spreads it in the proportions of the fully
    mapped ones (`base_proportions`), so its counts are expected values."""
    states = _closed(df)["possible_states"]
    columns = list(SEGMENTS) + [UNCLEAR]
    rows = {case: dict.fromkeys(columns, 0.0) for case in CASES}
    base = base_proportions(df, leave_out)
    for s in states:
        if len(s) == 1:
            segment = _segment(next(iter(s)))
            for case in CASES:
                rows[case][segment] += 1
            continue
        rows["känt i dag"][UNCLEAR] += 1
        rows["så illa som möjligt"][_segment(extreme_state(s, best=False))] += 1
        rows["så bra som möjligt"][_segment(extreme_state(s, best=True))] += 1
        for state, weight in spread(s, base).items():
            rows["mittemellan"][_segment(state)] += weight
    return pd.DataFrame.from_dict(rows, orient="index")[columns]


def scenario_footnote(df: pd.DataFrame, check: str = "Göteborg", top: int = 3) -> str:
    """Appendix D's finding, in Swedish: how many got a ja in each case, the
    middle case without `check` in its base, and the labels that leave most
    of the ja open."""
    table = scenarios(df)
    n = len(_closed(df))
    yes = {case: table.loc[case, "ja"] for case in CASES}
    stopped = table.loc[list(CASES[1:]), "stoppad"]
    without = scenarios(df, leave_out=check).loc["mittemellan", "ja"]
    closed = _closed(df)
    gap = gap_by_label(df, {"beslut:ja"})
    where = closed.assign(label=closed["label"].map(_label_text)).groupby("label")["municipality"]
    named = ", ".join(
        f"{'förslag utan Etikett' if label == NO_LABEL else repr(label)} ({count}, "
        f"{where.get_group(label).value_counts().index[0]}"
        f"{' m.fl.' if where.get_group(label).nunique() > 1 else ''})"
        for label, count in gap.iloc[:top].items())

    def part(value: float) -> str:
        return f"{value:.0f} ({_pct(round(value), n)})"

    return (
        f"Hur många av de {n} arkiverade förslagen fick ja? Säkert {part(yes['känt i dag'])}. Om alla "
        f"oklara förslag gick så illa som möjligt blir det inte fler än så; om de gick så bra som möjligt "
        f"{part(yes['så bra som möjligt'])}. Fördelas de som de förslag där Etiketten är tydlig blir det "
        f"omkring {part(yes['mittemellan'])}, eller {part(without)} om {check} lämnas utanför den "
        f"fördelningen. Mest öppet lämnar {named}. Det som står fast i alla fall: "
        f"{_range(_pct(round(stopped.min()), n), _pct(round(stopped.max()), n))} stoppades utan beslut."
    )


VOCABULARY = {
    "Läge": ("pågår", "klart", "okänt"),
    "Utfall": OUTCOMES,
    "Skäl": REASONS + ("inte säkert stoppad",),
}


def vocabulary(df: pd.DataFrame) -> dict[str, pd.Series]:
    """Table 3: arkiverade proposals by Läge, Utfall and Skäl. Each sums to
    every arkiverad proposal: what we can't tell is a value of its own here
    (okänt), so nothing is left out of a bar."""
    states = _closed(df)["possible_states"]
    values = {
        "Läge": states.map(stage),
        "Utfall": states.map(outcome),
        "Skäl": states.map(reason).replace("", "inte säkert stoppad"),
    }
    return {name: values[name].value_counts().reindex(order, fill_value=0)
            for name, order in VOCABULARY.items()}


def vocabulary_footnote(df: pd.DataFrame, as_of: date) -> str:
    """Table 3's finding, in Swedish: what our three readings say, and how
    long the pågår ones have been waiting."""
    counts = vocabulary(df)
    n = int(counts["Läge"].sum())
    stage_, outcome_, reason_ = counts["Läge"], counts["Utfall"], counts["Skäl"]
    decided = int(outcome_[["ja", "delvis", "nej", "beslutat, okänt utfall"]].sum())
    stopped = int(reason_.drop("inte säkert stoppad").sum())
    waiting, left_out = stale(_closed(df), as_of)
    undated = left_out["no end date"] + left_out["end date after the run"]
    months = waiting["days"] / DAYS_PER_MONTH
    text = (
        f"Av {n} arkiverade förslag är {stage_['klart']} klara, {stage_['pågår']} pågår och för "
        f"{stage_['okänt']} säger Etiketten inte vilket. {stopped} stoppades utan beslut, "
        f"{reason_['för få röster']} av dem för att de fick för få röster. {decided} fick ett beslut, "
        f"men bara för {decided - outcome_['beslutat, okänt utfall']} säger Etiketten vilket "
        f"(ja {outcome_['ja']}, delvis {outcome_['delvis']}, nej {outcome_['nej']})."
    )
    if len(waiting):
        text += (
            f" De som pågår har väntat länge: i median {months.median():.0f} månader sedan "
            f"omröstningen slutade, och {int((months > 12).sum())} av {len(waiting)} i mer än ett år"
            + (f" ({undated} saknar ett slutdatum före i dag)" if undated else "")
            + ". Många av de Etiketterna har troligen aldrig uppdaterats."
        )
    return text


# --- the material and the threshold, as footnotes -----------------------------


def material_footnote(df: pd.DataFrame, since: int = 2024) -> str:
    """Appendix A's finding, in Swedish: how young and uneven the material is."""
    first = df.dropna(subset=["year"]).groupby("municipality")["year"].min()
    per = df["municipality"].value_counts()
    return (
        f"{int((first >= since).sum())} av {df['municipality_id'].nunique()} kommuner har sina "
        f"första förslag {since} eller senare. {per.index[0]} ensam har {int(per.iloc[0])} av "
        f"{len(df)} förslag ({_pct(int(per.iloc[0]), len(df))}). En kurva per år visar mest att "
        f"kommuner tillkommer, inte att fler lämnar förslag."
    )


def bunching_footnote(shares: pd.DataFrame) -> str:
    """Appendix B's finding, in Swedish: proposals bunch just over the threshold.
    Needs `share_of_threshold`'s `share` and `threshold_kind` columns."""
    parts = []
    for kind in ("verifierad", "uppskattad"):
        b = bands(shares.loc[shares["threshold_kind"] == kind, "share"])
        parts.append(f"med {kind} Tröskel {b['80–99 %']} på 80–99 % och {b['100–124 %']} på 100–124 %")
    return (
        f"Fler förslag hamnar strax över Tröskeln än strax under: {', '.join(parts)}. "
        f"Att det syns lika tydligt med verifierad Tröskel talar för att det är verkligt: "
        f"röstandet stannar när Tröskeln är nådd, eller förslagsställaren samlar röster till den."
    )


# --- the grades from #142: Gäller, Nyckelord, kostnad, tid, Rådighet ----------
#
# Our judgement, not the Kommun's (ADR-0012): Claude graded every Förslag
# from its text, and a sample review of 100 accepted 99-100 % of the grades
# (docs/research/0142-feasibility.md). Kostnad cites a source in almost no
# row: it is a judgement throughout. Code names: Gäller = area, Nyckelord =
# keyword, kostnad = cost, tid = time, Rådighet = authority.

GRADES_PATH = REPO_ROOT / "docs" / "research" / "0142-feasibility" / "grades.csv"
MERGES_PATH = GRADES_PATH.with_name("keyword-merges.csv")
UNJUDGED = "kan inte bedömas"
GRADE_SCALES = {
    "cost": ("under 100 tkr", "100 tkr–1 Mkr", "1–10 Mkr", "över 10 Mkr", UNJUDGED),
    "time": ("under 1 år", "1–3 år", "över 3 år", UNJUDGED),
    "authority": ("inom", "delvis", "utanför", UNJUDGED),
}
GRADE_NAMES = {"area": "Gäller", "keywords": "Nyckelord", "cost": "Kostnad", "time": "Tid",
               "authority": "Rådighet"}


def load_merges(path: Path = MERGES_PATH) -> dict[str, str]:
    """The Nyckelord merges that were reviewed and accepted (`reviewed` = ja)."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {row["keyword"]: row["merged_into"] for row in csv.DictReader(f)
                if (row.get("reviewed") or "").strip().lower() == "ja"
                and row["merged_into"] and row["merged_into"] != row["keyword"]}


def load_grades(path: Path = GRADES_PATH, merges_path: Path = MERGES_PATH) -> pd.DataFrame:
    """One row per graded proposal, keyed `municipality_id/id`. `keywords` is a
    tuple, most central first, with accepted merges applied and no repeats."""
    merges = load_merges(merges_path)
    with path.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    out = []
    for row in rows:
        words = []
        for word in (row["keywords"] or "").split(";"):
            word = merges.get(word.strip(), word.strip())
            if word and word not in words:
                words.append(word)
        out.append({"key": row["key"], "area": row["area"], "keywords": tuple(words),
                    "cost": row["cost"], "time": row["time"], "authority": row["authority"],
                    "authority_other": row["authority_other"], "short_description": row["short_description"],
                    "prompt": row["prompt"]})
    return pd.DataFrame(out)


def add_grades(df: pd.DataFrame, grades: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """The proposals with their grades; `graded` is False for those the run
    has not reached yet (newer than the grading)."""
    keyed = df.assign(key=df["municipality_id"] + "/" + df["id"].astype(str))
    merged = keyed.merge(grades, on="key", how="left", validate="one_to_one")
    merged["graded"] = merged["area"].notna()
    return merged, {"not graded yet": int((~merged["graded"]).sum())}


def keyword_counts(df: pd.DataFrame) -> pd.Series:
    """Proposals per Nyckelord, most used first (a proposal counts once per word)."""
    words = df["keywords"].dropna().explode().dropna()
    return _most_first(words.value_counts()).rename_axis("keyword").rename("proposals")


def _most_first(counts: pd.Series) -> pd.Series:
    """Counts, most first; ties in alphabetical order, so a rerun gives the same order."""
    return counts.sort_index().sort_values(ascending=False, kind="stable")


def distribution(df: pd.DataFrame, by: str, column: str) -> pd.DataFrame:
    """Share of each `column` value within each `by` group, in the column's scale
    order; `n` is the group's size. Largest group first."""
    order = GRADE_SCALES.get(column)
    table = pd.crosstab(df[by], df[column])
    if order:
        table = table.reindex(columns=list(order), fill_value=0)
    n = table.sum(axis=1)
    shares = table.div(n, axis=0)
    shares.insert(0, "n", n)
    return shares.sort_values("n", ascending=False)


# The bodies a Förslag also depends on (`authority_other`), grouped into kinds.
# The text is free: "Västtrafik", "Västtrafik (Västra Götalandsregionen)". The
# first rule that matches decides, so "Trafikverket och Polismyndigheten" is
# Trafikverket.
BODY_KINDS = (
    ("Trafikverket", ("trafikverket",)),
    ("Polismyndigheten", ("polis",)),
    ("Länsstyrelsen", ("länsstyrelse",)),
    ("Region, kollektivtrafik", ("region", "trafiken", "trafik", "din tur", "landsting")),
    ("Privat ägare, företag, förening", ("ägare", "ägarna", "företag", "privat", "förening", "bolag")),
    ("Staten: riksdag, regering, myndighet", ("riksdag", "regering", "staten", "myndighet", "verket",
                                              "styrelsen", "domstol", "inspektion", "försvarsmakt", "kriminalvård",
                                              "arbetsförmedling", "försäkringskassa", "skatteverk")),
)
OTHER_BODY = "Annan"


def body_kind(text) -> str:
    """The kind of body named in `authority_other`, or '' when none is named."""
    if text is None or (isinstance(text, float) and pd.isna(text)) or not str(text).strip():
        return ""
    low = str(text).lower()
    for kind, needles in BODY_KINDS:
        if any(n in low for n in needles):
            return kind
    return OTHER_BODY


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """The 95 % Wilson interval for k successes of n."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def threshold_population(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Appendix B's population, graded: arkiverade proposals with a Tröskel and
    known votes, with `reached` (votes ≥ Tröskel)."""
    closed = _closed(df)
    shares, left_out = share_of_threshold(closed)
    graded = shares[shares["graded"]].copy()
    graded["reached"] = graded["share"] >= 1
    return graded, {"active": int(df["voting_open"].astype(bool).sum()), **left_out,
                    "not graded yet": int((~shares["graded"]).sum())}


def pass_rates(pop: pd.DataFrame, by: str, min_n: int = 1) -> pd.DataFrame:
    """Per group: n, how many reached the Tröskel, the share and its 95 %
    interval. Groups under `min_n` are left out. Highest share first."""
    groups = pop.groupby(by)["reached"].agg(n="size", reached="sum")
    groups = groups[groups["n"] >= min_n].copy()
    groups["reached"] = groups["reached"].astype(int)
    groups["rate"] = groups["reached"] / groups["n"]
    intervals = [wilson(k, n) for k, n in zip(groups["reached"], groups["n"])]
    groups["low"] = [lo for lo, _ in intervals]
    groups["high"] = [hi for _, hi in intervals]
    order = GRADE_SCALES.get(by)
    if order:
        return groups.reindex([v for v in order if v in groups.index])
    return groups.sort_values("rate", ascending=False)


def keyword_pass_rates(pop: pd.DataFrame, min_n: int = 30) -> pd.DataFrame:
    """`pass_rates` per Nyckelord, a proposal counting once under each of its words."""
    return pass_rates(pop.explode("keywords").dropna(subset=["keywords"]), "keywords", min_n)


DECIDED_OUTCOMES = ("ja", "delvis", "nej")


def decided(df: pd.DataFrame) -> pd.DataFrame:
    """Graded arkiverade proposals whose Etikett and votes say which beslut
    they got, with that `outcome`: ja, delvis or nej."""
    closed = _closed(df)
    out = closed.assign(outcome=closed["possible_states"].map(outcome))
    return out[out["outcome"].isin(DECIDED_OUTCOMES) & out["graded"]]


def profile(df: pd.DataFrame, chosen: pd.Series, columns=("area", "cost", "time", "authority")) -> pd.DataFrame:
    """Each value's share among the `chosen` proposals beside its share among
    the rest: the profile of a subset."""
    parts = []
    for column in columns:
        inside = df.loc[chosen, column].value_counts(normalize=True)
        outside = df.loc[~chosen, column].value_counts(normalize=True)
        order = GRADE_SCALES.get(column) or list(inside.add(outside, fill_value=0).sort_values(ascending=False).index)
        table = pd.DataFrame({"chosen": inside, "rest": outside}).reindex(list(order)).fillna(0.0)
        table.index = pd.MultiIndex.from_product([[GRADE_NAMES[column]], table.index], names=["axis", "value"])
        parts.append(table)
    return pd.concat(parts)


# --- the grades, as footnotes --------------------------------------------------


def topics_footnote(df: pd.DataFrame, top: int = 3) -> str:
    """Del 1's first finding, in Swedish, in the page's words: what the proposals are about."""
    graded = df[df["graded"]]
    areas = _most_first(graded["area"].value_counts())
    words = keyword_counts(graded)
    big = areas.iloc[:top]
    names = ", ".join(big.index[:-1]) + f" och {big.index[-1]}"
    listed = ", ".join(f"{w} ({n})" for w, n in words.iloc[:5].items())
    return (
        f"{names} står för {_pct(int(big.sum()), len(graded))} av de {len(graded)} förslagen. "
        f"Inom ämnena handlar de oftast om {listed}."
    )


def feasibility_footnote(df: pd.DataFrame) -> str:
    """Del 2's finding on the three grades, in Swedish: how feasible the proposals look to us."""
    graded = df[df["graded"]]
    n = len(graded)
    count = lambda column, values: int(graded[column].isin(values).sum())
    return (
        f"Av {n} förslag ligger {_pct(count('authority', ['inom']), n)} helt inom kommunens rådighet "
        f"och {_pct(count('authority', ['delvis']), n)} delvis, och då är det oftast "
        f"{body_kind_top(graded)} som också behöver vara med. {_pct(count('cost', GRADE_SCALES['cost'][:2]), n)} "
        f"bedöms kosta under 1 Mkr och {_pct(count('time', ['under 1 år']), n)} gå att genomföra inom ett år. "
        f"Bedömningarna är våra, inte kommunernas, och kostnaden är en uppskattning utan källa."
    )


def body_kind_top(df: pd.DataFrame) -> str:
    kinds = df["authority_other"].map(body_kind)
    kinds = kinds[kinds != ""]
    return kinds.value_counts().index[0] if len(kinds) else OTHER_BODY


def threshold_footnote(pop: pd.DataFrame, min_n: int = 100) -> str:
    """Del 2's fördjupning, in Swedish, in the page's words: which proposals reach the röstgräns."""
    overall = _pct(int(pop["reached"].sum()), len(pop))
    cost = pass_rates(pop, "cost")
    areas = pass_rates(pop, "area", min_n)
    cheap, dear = cost.loc["under 100 tkr"], cost.loc["över 10 Mkr"]
    top, bottom = areas.index[0], areas.index[-1]
    return (
        f"{overall} av {len(pop)} förslag når röstgränsen. Det skiljer lite på kostnad: av dem som "
        f"bedöms kosta under 100 tkr når {_share(cheap['rate'])}, av dem över 10 Mkr {_share(dear['rate'])}. "
        if abs(cheap["rate"] - dear["rate"]) < 0.05 else
        f"{overall} av {len(pop)} förslag når röstgränsen. Av dem som bedöms kosta under 100 tkr når "
        f"{_share(cheap['rate'])}, av dem över 10 Mkr {_share(dear['rate'])}. "
    ) + (
        f"Mellan ämnena går andelen från {_share(areas.loc[top, 'rate'])} ({top}) till "
        f"{_share(areas.loc[bottom, 'rate'])} ({bottom}), bland ämnen med minst {min_n} förslag."
    )


def decision_footnote(dec: pd.DataFrame) -> str:
    """Appendix F's finding, in Swedish: what the proposals with a known beslut were."""
    n = len(dec)
    yes = dec["outcome"].isin(["ja", "delvis"])
    by_authority = dec.groupby("authority")["outcome"].apply(lambda s: s.isin(["ja", "delvis"]).mean())
    sure = dec[dec["outcome"] == "ja"]
    inside = _pct(int((sure["authority"] == "inom").sum()), len(sure))
    cheap = _pct(int(sure["cost"].isin(GRADE_SCALES["cost"][:2]).sum()), len(sure))
    text = (
        f"Av {n} förslag där Etiketten säger vilket beslut de fick blev {int(yes.sum())} "
        f"({_pct(int(yes.sum()), n)}) ja eller delvis."
    )
    by_cost = dec.groupby("cost")["outcome"].agg(lambda s: (s == "ja").mean())
    if {"under 100 tkr", "över 10 Mkr"} <= set(by_cost.index):
        text += (
            f" Kommunerna sa oftare ja till det vi bedömer billigt: {_share(by_cost['under 100 tkr'])} "
            f"av förslagen under 100 tkr fick ja, {_share(by_cost['över 10 Mkr'])} av dem över 10 Mkr."
            if by_cost["under 100 tkr"] > by_cost["över 10 Mkr"] else
            f" {_share(by_cost['under 100 tkr'])} av förslagen vi bedömer kosta under 100 tkr fick ja, "
            f"{_share(by_cost['över 10 Mkr'])} av dem över 10 Mkr."
        )
    if {"inom", "delvis"} <= set(by_authority.index):
        text += (
            f" Ja eller delvis fick {_share(by_authority['inom'])} av dem helt inom kommunens rådighet "
            f"och {_share(by_authority['delvis'])} av dem där någon annan också behövs."
        )
    return text + (
        f" De {len(sure)} som säkert fick ja ligger till {inside} inom kommunens rådighet, "
        f"och {cheap} bedöms kosta under 1 Mkr."
    )


# --- the statistics page: its groupings and figures ------------------------------
#
# site/index.html shows these readings in its own words, grouped as
# fetch/build_stats.py and site/statistics.js group them. The functions below
# repeat those groupings, so the notebook shows the page's numbers and checks
# them. test_stats.py compares `page_reading`, `outcome_group` and `reach` with
# fetch/build_stats.py; `feasibility_level` repeats FEASIBILITY.of in
# site/statistics.js, which has no Python twin to test against.
#
# The page's population is every arkiverad Förslag (build_stats skips an open
# vote). A Förslag whose Etikett we have not read yet is kept apart, never
# counted as clear or unclear.

# What a single Tillstånd is called on the page.
PAGE_WORDS = {
    "beslut:ja": "Beviljat",
    "beslut:delvis": "Beviljat delvis",
    "beslut:nej": "Avslag",
    "beredning": "Under beredning",
    "stoppad:röster": "Stoppat: för få röster",
    "stoppad:avvisat": "Stoppat: avvisat",
    "stoppad:fel_kanal": "Stoppat: fel kanal",
}
# The eight words of Del 4, in the order of the process.
EIGHT_WORDS = ("Röstning", "Stoppat: avvisat", "Stoppat: fel kanal", "Stoppat: för få röster",
               "Under beredning", "Beviljat", "Beviljat delvis", "Avslag")
CLEAR_READINGS = frozenset(PAGE_WORDS.values())
UNREAD = "Ej tolkad än"  # an Etikett not yet in label-states.csv
NO_LABEL_READING = "Ingen etikett"
UNKNOWN_WORD = "Går inte att avgöra"
STOPPED_WORD = "Stoppat"


def page_reading(states: frozenset[str]) -> str:
    """What an Etikett says, in the page's words, from the Tillstånd it leaves
    open (fetch/build_stats.py `reading`)."""
    if len(states) == 1:
        return PAGE_WORDS[next(iter(states))]
    if states and states <= STOPPED:
        return "Stoppat, okänt varför"
    if states == DECIDED:
        return "Beslutat, okänt utfall"
    if states == DECIDED | {"beredning"}:
        return "Vidare, okänt om avgjort"
    return "Okänt"


# The groups a Förslag is counted in on the page, after the votes narrow its
# Etikett (fetch/build_stats.py OUTCOME_GROUPS, same order).
OUTCOME_GROUPS = (
    "Stoppat före beslut", "Beviljat", "Beviljat delvis", "Avslag", "Under beredning",
    "Vidare, okänt om avgjort", "Beslutat, okänt utfall", "Ingen etikett", "Övrigt oklart", UNREAD,
)
# The four the page shows as one: Går inte att avgöra.
UNCLEAR_GROUPS = ("Vidare, okänt om avgjort", "Beslutat, okänt utfall", "Ingen etikett", "Övrigt oklart")


def outcome_group(states: frozenset[str], has_label: bool) -> str:
    """The page's group for a Förslag with these narrowed Tillstånd
    (fetch/build_stats.py `outcome_group`, by name rather than index)."""
    if states and states <= STOPPED:
        return "Stoppat före beslut"
    if len(states) == 1 and next(iter(states)) in ("beslut:ja", "beslut:delvis", "beslut:nej", "beredning"):
        return PAGE_WORDS[next(iter(states))]
    if states == DECIDED | {"beredning"}:
        return "Vidare, okänt om avgjort"
    if states == DECIDED:
        return "Beslutat, okänt utfall"
    return "Övrigt oklart" if has_label else "Ingen etikett"


REACH = ("nådde", "under", "okänt")


def reach(votes, threshold) -> str:
    """Whether a Förslag reached its Kommun's röstgräns (fetch/build_stats.py
    `reached`): okänt with no Tröskel above zero or no vote count. Unlike
    `narrow_by_votes`, zero votes count as under."""
    if votes is None or pd.isna(votes) or threshold is None or pd.isna(threshold) or threshold <= 0:
        return "okänt"
    return "nådde" if votes >= threshold else "under"


FEASIBILITY_LEVELS = ("Hög", "Medel", "Kräver annan aktör", "Låg", "Går inte att bedöma")


def feasibility_level(cost, time, authority) -> str:
    """The page's one Genomförbarhet from the three grades (FEASIBILITY.of in
    site/statistics.js). Hög: under 100 tkr, under 1 år and inom; Kräver annan
    aktör: as cheap and quick but not inom; Låg: över 10 Mkr, över 3 år or
    utanför; Medel: everything between. A grade we could not judge decides first."""
    if UNJUDGED in (cost, time, authority):
        return "Går inte att bedöma"
    if cost == "över 10 Mkr" or time == "över 3 år" or authority == "utanför":
        return "Låg"
    if cost == "under 100 tkr" and time == "under 1 år":
        return "Hög" if authority == "inom" else "Kräver annan aktör"
    return "Medel"


def page_frame(df: pd.DataFrame, readings: dict[str, Reading]) -> pd.DataFrame:
    """The page's population: every arkiverad Förslag, with the page's columns.

    Needs `possible_states` and, for the grades, `add_grades`'s columns. Adds
    `reading` (the Etikett's, before the votes), `group` (after them),
    `reach`, `level` (Genomförbarhet, empty when not graded) and `easy`."""
    page = _closed(df).copy()
    unread = page["label"].map(lambda l: label_source(l, readings) == NOT_IN_TABLE)
    page["reading"] = [
        NO_LABEL_READING if is_empty(l) else UNREAD if u else page_reading(readings[l].states)
        for l, u in zip(page["label"], unread)
    ]
    page["group"] = [
        UNREAD if u else outcome_group(s, not is_empty(l))
        for s, l, u in zip(page["possible_states"], page["label"], unread)
    ]
    page["reach"] = [reach(v, t) for v, t in zip(page["votes"], page["threshold"])]
    if "graded" in page:
        page["level"] = [
            feasibility_level(c, t, a) if g else ""
            for c, t, a, g in zip(page["cost"], page["time"], page["authority"], page["graded"])
        ]
        page["easy"] = page["level"] == "Hög"
    return page


# --- Del 1: Vad vill invånarna? ---------------------------------------------------

PODIUM_MIN = 30  # a Nyckelord needs this many Förslag to be ranked nationally (NATIONAL_KEYWORD_MIN)


def keyword_table(page: pd.DataFrame) -> pd.DataFrame:
    """Per Nyckelord over graded arkiverade Förslag: `n`, `known` (reach not
    okänt), `reached`, `rate` (reached ÷ known) and its usual Gäller (`area`)."""
    words = page[page["graded"]].explode("keywords").dropna(subset=["keywords"])
    table = words.groupby("keywords").agg(
        n=("id", "size"),
        known=("reach", lambda s: int((s != "okänt").sum())),
        reached=("reach", lambda s: int((s == "nådde").sum())),
        area=("area", lambda s: _most_first(s.value_counts()).index[0]),
    )
    table["rate"] = (table["reached"] / table["known"]).where(table["known"] > 0, 0.0)
    return table.rename_axis("keyword")


def podium(page: pd.DataFrame, by_count: bool, min_n: int = PODIUM_MIN, top: int = 3) -> pd.DataFrame:
    """The page's podium: the `top` Nyckelord by share reaching the röstgräns
    (among those with `min_n` known), or by number of Förslag (`min_n` in all)."""
    table = keyword_table(page)
    if by_count:
        kept = table[table["n"] >= min_n]
        return kept.sort_index().sort_values("n", ascending=False, kind="stable").iloc[:top]
    kept = table[table["known"] >= min_n]
    return kept.sort_index().sort_values("rate", ascending=False, kind="stable").iloc[:top]


def podium_footnote(page: pd.DataFrame) -> str:
    """Del 1's second finding, in Swedish: the Nyckelord people vote for are
    not the ones most proposed."""
    by_rate, by_count = podium(page, by_count=False), podium(page, by_count=True)
    rate = ", ".join(f"{w} ({_share(r)})" for w, r in by_rate["rate"].items())
    count = ", ".join(f"{w} ({n})" for w, n in by_count["n"].items())
    table = keyword_table(page)
    usual = ", ".join(f"{w} {_share(table.loc[w, 'rate'])}" for w in by_count.index)
    return (
        f"Folk röstar inte mest på de vanligaste förslagen. De nyckelord vars förslag oftast når "
        f"röstgränsen är {rate}. Flest förslag har {count}, och av dem når {usual} röstgränsen."
    )


# --- Del 2: Vad kan kommunerna genomföra? -----------------------------------------

ALL_AREAS = "Alla ämnen"


def feasibility_by_area(page: pd.DataFrame) -> pd.DataFrame:
    """Share of each Genomförbarhet level per Gäller, with every graded
    arkiverad Förslag first as `ALL_AREAS`; `n` is the row's size."""
    graded = page[page["graded"]]
    table = pd.crosstab(graded["area"], graded["level"]).reindex(columns=list(FEASIBILITY_LEVELS), fill_value=0)
    table.loc[ALL_AREAS] = table.sum()
    n = table.sum(axis=1)
    shares = table.div(n, axis=0)
    shares.insert(0, "n", n)
    first = shares.loc[[ALL_AREAS]]
    rest = shares.drop(index=ALL_AREAS).sort_values("Hög", ascending=False)
    return pd.concat([first, rest])


def feasibility_level_footnote(page: pd.DataFrame) -> str:
    """Del 2's first finding, in Swedish: how many Förslag are enkla, and how
    that differs between Gäller."""
    table = feasibility_by_area(page)
    all_ = table.loc[ALL_AREAS]
    areas = table.drop(index=ALL_AREAS)
    top, bottom = areas.index[0], areas.index[-1]
    return (
        f"{_share(all_['Hög'])} av de {int(all_['n'])} förslagen har hög genomförbarhet: billiga, "
        f"snabba och kommunens eget beslut. {_share(all_['Kräver annan aktör'])} skulle vara lika enkla "
        f"om inte någon annan också måste besluta, och {_share(all_['Låg'])} har låg genomförbarhet. "
        f"Ämnet spelar roll: andelen enkla går från {_share(areas.loc[top, 'Hög'])} ({top}) till "
        f"{_share(areas.loc[bottom, 'Hög'])} ({bottom})."
    )


EASY_MIN = 30  # the scatter shows a Kommun with this many on each side (FEW)


def easy_by_reach(page: pd.DataFrame, min_n: int = EASY_MIN) -> pd.DataFrame:
    """The page's scatter: per Kommun, the share of enkla Förslag among those
    that reached the röstgräns (`reached_easy`) and among those under it
    (`stopped_easy`), over graded Förslag with a known reach. `shown` when
    both sides have `min_n`; `more_stopped` when the second share is larger."""
    graded = page[page["graded"] & (page["reach"] != "okänt")]
    rows = {}
    for name, group in graded.groupby("municipality"):
        a, b = group[group["reach"] == "nådde"], group[group["reach"] == "under"]
        rows[name] = {
            "reached": len(a), "reached_easy": a["easy"].mean() if len(a) else 0.0,
            "stopped": len(b), "stopped_easy": b["easy"].mean() if len(b) else 0.0,
        }
    table = pd.DataFrame.from_dict(rows, orient="index")
    table["shown"] = (table["reached"] >= min_n) & (table["stopped"] >= min_n)
    table["more_stopped"] = table["stopped_easy"] > table["reached_easy"]
    return table.sort_values(["shown", "stopped"], ascending=False)


def easy_footnote(page: pd.DataFrame, min_n: int = EASY_MIN) -> str:
    """Del 2's fördjupning, in Swedish: enkla Förslag do not reach the röstgräns more often."""
    table = easy_by_reach(page, min_n)
    shown = table[table["shown"]]
    known = page[page["graded"] & (page["reach"] != "okänt")]
    easy = known[known["easy"]]
    return (
        f"I {int(shown['more_stopped'].sum())} av {len(shown)} kommuner (med minst {min_n} förslag på "
        f"varje sida) är de enkla förslagen vanligare bland dem som stoppades än bland dem som nådde "
        f"röstgränsen. I hela landet når {_pct(int((easy['reach'] == 'nådde').sum()), len(easy))} av de "
        f"enkla förslagen röstgränsen, mot {_pct(int((known['reach'] == 'nådde').sum()), len(known))} av alla."
    )


# --- Del 3: Hur gick det för förslagen? -------------------------------------------

RING = ("Beviljat", "Beviljat delvis", "Avslag", "Under beredning", UNKNOWN_WORD, STOPPED_WORD)


def outcome_ring(page: pd.DataFrame, reached_only: bool = True, with_pending: bool = False) -> pd.Series:
    """The page's outcome ring: Förslag per segment, leaving out unread
    Etiketter and, as the page does at its start, those under the röstgräns
    and those Under beredning. The four unclear groups are one segment."""
    rows = page[page["group"] != UNREAD]
    if reached_only:
        rows = rows[rows["reach"] == "nådde"]
    if not with_pending:
        rows = rows[rows["group"] != "Under beredning"]
    segment = rows["group"].replace({g: UNKNOWN_WORD for g in UNCLEAR_GROUPS}).replace(
        {"Stoppat före beslut": STOPPED_WORD})
    counts = segment.value_counts().reindex(RING, fill_value=0)
    return counts if with_pending else counts.drop("Under beredning")


def outcome_ring_by_municipality(page: pd.DataFrame, reached_only: bool = True) -> pd.DataFrame:
    """The ring per Kommun, as shares, with `n` and the unclear share first."""
    rows = {name: outcome_ring(group, reached_only) for name, group in page.groupby("municipality")}
    table = pd.DataFrame(rows).T
    n = table.sum(axis=1)
    shares = table.div(n.where(n > 0, 1), axis=0)
    shares.insert(0, "n", n)
    return shares.sort_values(UNKNOWN_WORD, ascending=False)


def outcome_footnote(page: pd.DataFrame) -> str:
    """Del 3's ring, in Swedish: how often the Etikett does not say how it went."""
    start = outcome_ring(page)
    every = outcome_ring(page, reached_only=False)
    n, m = int(start.sum()), int(every.sum())
    decided = int(start[["Beviljat", "Beviljat delvis", "Avslag"]].sum())
    return (
        f"Av de {n} förslag som nådde röstgränsen och inte är under beredning går det inte att avgöra "
        f"hur det gick för {_pct(int(start[UNKNOWN_WORD]), n)}. Bara för {_pct(decided, n)} säger "
        f"etiketten om förslaget blev beviljat, beviljat delvis eller fick avslag. Tas alla {m} förslag "
        f"med, också de under röstgränsen, stoppades {_pct(int(every[STOPPED_WORD]), m)} före beslut."
    )


def label_clarity(page: pd.DataFrame) -> pd.DataFrame:
    """Every Etikett text on an arkiverad Förslag (none and unread left out),
    with its page reading, whether that is clear, and its Förslag and Kommuner."""
    named = page[(page["reading"] != NO_LABEL_READING) & (page["reading"] != UNREAD)]
    table = named.groupby("label").agg(reading=("reading", "first"), proposals=("id", "size"),
                                       municipalities=("municipality", "nunique"))
    table["clear"] = table["reading"].isin(CLEAR_READINGS)
    return table.sort_values(["proposals", "municipalities"], ascending=False)


def label_clarity_by_municipality(page: pd.DataFrame) -> pd.DataFrame:
    """Per Kommun, as the page's label check: its Etiketter, how many are
    clear, and how many are unread (shown apart)."""
    labelled = page[page["reading"] != NO_LABEL_READING]
    table = labelled.groupby("municipality").agg(
        labels=("label", "nunique"),
        clear=("label", lambda s: s[labelled.loc[s.index, "reading"].isin(CLEAR_READINGS)].nunique()),
        unread=("label", lambda s: s[labelled.loc[s.index, "reading"] == UNREAD].nunique()),
    )
    table["read"] = table["labels"] - table["unread"]
    table["clear_share"] = table["clear"] / table["read"].where(table["read"] > 0, 1)
    return table.sort_values(["clear_share", "read"], ascending=[True, False])


def clarity_footnote(page: pd.DataFrame) -> str:
    """The intro's and Del 3's count, in Swedish: how many ways the Kommuner
    describe the outcome, and how many of them are clear."""
    table = label_clarity(page)
    clear = int(table["clear"].sum())
    by_m = label_clarity_by_municipality(page)
    whole = by_m[(by_m["read"] > 0) & (by_m["clear"] == by_m["read"])]
    return (
        f"Kommunerna beskriver utfallet med {len(table)} olika etiketter. {clear} av dem är tydliga "
        f"och {len(table) - clear} så otydliga att vi inte förstår vad som menas. "
        f"{len(whole)} av {len(by_m)} kommuner har bara tydliga etiketter."
    )


def funnel(page: pd.DataFrame) -> pd.DataFrame:
    """The page's label funnel: per group of readings, its Etiketter and its
    Förslag, by the Etikett alone (before the votes). Unread Etiketter are left
    out; Förslag without an Etikett count under Går inte att avgöra."""
    rows = page[page["reading"] != UNREAD]
    bins = rows["reading"].map(lambda r: r if r in ("Beviljat", "Beviljat delvis", "Avslag", "Under beredning")
                               else STOPPED_WORD if r.startswith("Stoppat") else UNKNOWN_WORD)
    order = ["Beviljat", "Beviljat delvis", "Avslag", "Under beredning", STOPPED_WORD, UNKNOWN_WORD]
    labelled = rows["reading"] != NO_LABEL_READING
    table = pd.DataFrame({
        "labels": rows[labelled].groupby(bins[labelled])["label"].nunique(),
        "proposals": rows.groupby(bins).size(),
    }).reindex(order).fillna(0).astype(int)
    table["share"] = table["proposals"] / table["proposals"].sum()
    return table


def unanswered(page: pd.DataFrame) -> pd.Series:
    """The numbers behind the page's questions we cannot answer, for the
    whole country. `done` leaves out Förslag under beredning and unread ones,
    as the page's best and worst case does."""
    done = page[(page["group"] != "Under beredning") & (page["group"] != UNREAD)]
    reached = done[done["reach"] == "nådde"]
    unclear = done["group"].isin(UNCLEAR_GROUPS)
    granted = done["group"].isin(["Beviljat", "Beviljat delvis"])
    labels = label_clarity(page)
    of = lambda reading: labels[labels["reading"] == reading]
    return pd.Series({
        "reached, label says how it went": _pct(int((~reached["group"].isin(UNCLEAR_GROUPS)).sum()), len(reached)),
        "reached, label does not say": _pct(int(reached["group"].isin(UNCLEAR_GROUPS).sum()), len(reached)),
        "beviljat as the labels say": _pct(int(granted.sum()), len(done)),
        "beviljat if every unclear label meant beviljat": _pct(int((granted | unclear).sum()), len(done)),
        "proposals without a label": int((page["reading"] == NO_LABEL_READING).sum()),
        "labels for stopped, unknown why": len(of("Stoppat, okänt varför")),
        "labels meaning för få röster": len(of("Stoppat: för få röster")),
        "labels for avvisat": len(of("Stoppat: avvisat")),
        "proposals vidare, unknown if decided": int(of("Vidare, okänt om avgjort")["proposals"].sum()),
        "proposals decided, unknown outcome": int(of("Beslutat, okänt utfall")["proposals"].sum()),
    })


# --- Del 4: åtta ord -----------------------------------------------------------------

WORD_STATES = {word: frozenset({state}) for state, word in PAGE_WORDS.items()}


def eight_words(df: pd.DataFrame) -> pd.DataFrame:
    """Del 4's words over every Förslag today: how many are surely in each
    (`at_least`) and how many may be (`at_most`). Röstning is the aktiva;
    an arkiverad Förslag whose Etikett leaves more than one word open is also
    counted once under Går inte att avgöra."""
    closed = _closed(df)
    rows = {"Röstning": {"at_least": len(df) - len(closed), "at_most": len(df) - len(closed)}}
    for word in EIGHT_WORDS[1:]:
        low, high = bounds(closed["possible_states"], WORD_STATES[word])
        rows[word] = {"at_least": low, "at_most": high}
    unknown = int((closed["possible_states"].map(len) != 1).sum())
    rows[UNKNOWN_WORD] = {"at_least": unknown, "at_most": unknown}
    return pd.DataFrame.from_dict(rows, orient="index")


def eight_words_footnote(df: pd.DataFrame) -> str:
    """Del 4's finding, in Swedish: how much of the material the eight words cover today."""
    words = eight_words(df)
    n = len(_closed(df))
    sure = int(words.loc[list(EIGHT_WORDS[1:]), "at_least"].sum())
    return (
        f"Av {n} avslutade förslag kan vi i dag placera {sure} ({_pct(sure, n)}) i exakt ett av de åtta "
        f"orden. För resten, {_pct(n - sure, n)}, lämnar etiketten flera öppna. Med samma åtta ord i alla "
        f"kommuner skulle varje förslag ha ett."
    )
