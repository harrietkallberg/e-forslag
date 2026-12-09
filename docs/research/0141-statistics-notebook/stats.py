"""Loading and counting for the statistics notebook (#141).

Reads only the committed data: data/kommuner.json and data/forslag/*.json.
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
    """Section 3's finding, in Swedish: how much of the material we can map,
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
    """Section 4's finding, in Swedish: how many got a ja in each case, the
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
    """Section 1's finding, in Swedish: how young and uneven the material is."""
    first = df.dropna(subset=["year"]).groupby("municipality")["year"].min()
    per = df["municipality"].value_counts()
    return (
        f"{int((first >= since).sum())} av {df['municipality_id'].nunique()} kommuner har sina "
        f"första förslag {since} eller senare. {per.index[0]} ensam har {int(per.iloc[0])} av "
        f"{len(df)} förslag ({_pct(int(per.iloc[0]), len(df))}). En kurva per år visar mest att "
        f"kommuner tillkommer, inte att fler lämnar förslag."
    )


def bunching_footnote(shares: pd.DataFrame) -> str:
    """Section 2's finding, in Swedish: proposals bunch just over the threshold.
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
    """Section 2's population, graded: arkiverade proposals with a Tröskel and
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
    """Section 6's finding, in Swedish: what the proposals are about."""
    graded = df[df["graded"]]
    areas = _most_first(graded["area"].value_counts())
    words = keyword_counts(graded)
    big = areas.iloc[:top]
    names = ", ".join(big.index[:-1]) + f" och {big.index[-1]}"
    listed = ", ".join(f"{w} ({n})" for w, n in words.iloc[:5].items())
    return (
        f"{names} står för {_pct(int(big.sum()), len(graded))} av de {len(graded)} förslagen. "
        f"Under de breda områdena handlar de oftast om {listed}."
    )


def feasibility_footnote(df: pd.DataFrame) -> str:
    """Section 7's finding, in Swedish: how feasible the proposals look to us."""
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
    """Section 8's finding, in Swedish: which proposals reach the Tröskel."""
    overall = _pct(int(pop["reached"].sum()), len(pop))
    cost = pass_rates(pop, "cost")
    areas = pass_rates(pop, "area", min_n)
    cheap, dear = cost.loc["under 100 tkr"], cost.loc["över 10 Mkr"]
    top, bottom = areas.index[0], areas.index[-1]
    return (
        f"{overall} av {len(pop)} förslag når Tröskeln. Det skiljer lite på kostnad: av dem som "
        f"bedöms kosta under 100 tkr når {_share(cheap['rate'])}, av dem över 10 Mkr {_share(dear['rate'])}. "
        if abs(cheap["rate"] - dear["rate"]) < 0.05 else
        f"{overall} av {len(pop)} förslag når Tröskeln. Av dem som bedöms kosta under 100 tkr når "
        f"{_share(cheap['rate'])}, av dem över 10 Mkr {_share(dear['rate'])}. "
    ) + (
        f"Mellan områdena går andelen från {_share(areas.loc[top, 'rate'])} ({top}) till "
        f"{_share(areas.loc[bottom, 'rate'])} ({bottom}), bland områden med minst {min_n} förslag."
    )


def decision_footnote(dec: pd.DataFrame) -> str:
    """Section 9's finding, in Swedish: what the proposals with a known beslut were."""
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
