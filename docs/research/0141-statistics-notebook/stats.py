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


# --- loading -------------------------------------------------------------


def load(repo_root: Path = REPO_ROOT) -> pd.DataFrame:
    """One row per proposal, with its municipality's name and threshold."""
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
    `vote_conflict`, `municipality_id` and `threshold_kind`. Empty when
    nothing disagrees.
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
    return (f"För {len(conflicts)} förslag, hos {municipalities} "
            f"{'kommun' if municipalities == 1 else 'kommuner'}, "
            f"säger rösterna och Etiketten emot varandra: {' och '.join(parts)}. "
            f"{kinds}Där räknar vi med det Etiketten säger.")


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


def _closed(df: pd.DataFrame) -> pd.DataFrame:
    return df[~df["voting_open"].astype(bool)]


def _label_text(label) -> str:
    return NO_LABEL if is_empty(label) else label


def is_clear(states: frozenset[str]) -> bool:
    """True when the states say both where the proposal is (Läge) and what was
    decided (Utfall): stopped, or in beredning, or decided with a known Utfall."""
    return stage(states) != "okänt" and outcome(states) not in ("okänt", "beslutat, okänt utfall")


def label_table(df: pd.DataFrame, readings: dict[str, Reading]) -> pd.DataFrame:
    """Table 1: every Etikett text on an arkiverad proposal, and how we read it.

    One row per text, most used first: the proposals and municipalities
    carrying it, our reading, the Läge, Utfall and Skäl read off it, whether
    it is clear on its own, our note, and whether it is reviewed. An empty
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
            "clear": "ja" if is_clear(states) else "",
            "note": reading.note if reading else "",
            "reviewed": "ja" if reading and reading.reviewed else "",
        })
    return pd.DataFrame(rows).set_index("label")


def clarity_by_municipality(df: pd.DataFrame) -> pd.DataFrame:
    """Per municipality, the share of its arkiverade proposals whose Läge and
    Utfall are clear: from the label alone, and once the votes narrow it.
    Least clear first."""
    closed = _closed(df)
    table = (closed.assign(from_label=closed["label_states"].map(is_clear),
                           with_votes=closed["possible_states"].map(is_clear))
             .groupby("municipality")
             .agg(proposals=("id", "size"),
                  labels=("label", lambda s: s.map(_label_text).nunique()),
                  from_label=("from_label", "mean"),
                  with_votes=("with_votes", "mean")))
    return table.sort_values(["with_votes", "from_label", "proposals"])


def clarity_footnote(df: pd.DataFrame, min_n: int = 30) -> str:
    """Table 1's finding, in Swedish: how much the label says, and how much
    that differs between municipalities. The extremes are taken among
    municipalities with at least `min_n` arkiverade proposals."""
    closed = _closed(df)
    n = len(closed)
    from_label = int(closed["label_states"].map(is_clear).sum())
    with_votes = int(closed["possible_states"].map(is_clear).sum())
    table = clarity_by_municipality(df)
    big = table[table["proposals"] >= min_n]
    low = big.iloc[0]
    complete = big[big["with_votes"] >= 1].index
    half = int((table["with_votes"] < 0.5).sum())
    texts = closed["label"].map(_label_text)
    shared = closed[texts != NO_LABEL].assign(label=texts).groupby("label")["municipality_id"].nunique()
    top = shared.sort_values(ascending=False)
    return (
        f"Etiketten ensam säger både var förslaget hamnade och vad som beslutades för "
        f"{from_label} av {n} arkiverade förslag ({_pct(from_label, n)}); med rösterna mot "
        f"Tröskeln {with_votes} ({_pct(with_votes, n)}). Det beror på kommunens sätt att skriva: "
        f"bland kommuner med minst {min_n} förslag går det från {_share(low['with_votes'])} i "
        f"{low.name} till 100 % i {len(complete)} av dem, och i {half} av {len(table)} kommuner är "
        f"mindre än hälften tydliga. {int((top > 1).sum())} av {len(top)} Etikett-texter används "
        f"av mer än en kommun ('{top.index[0]}' av {int(top.iloc[0])}), och ingenting i datan "
        f"säger om samma text betyder samma sak hos dem."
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
    return maybe["label"].map(_label_text).value_counts()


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


def drift_footnote(df: pd.DataFrame, top: int = 3) -> str:
    """Table 2's finding, in Swedish: how far the share that got a ja moves
    with what the labels leave open, and which labels move it."""
    closed = _closed(df)
    n = len(closed)
    yes = bounds(closed["possible_states"], {"beslut:ja"})
    decided = bounds(closed["possible_states"], DECIDED)
    gap = gap_by_label(df, {"beslut:ja"})
    where = closed.assign(label=closed["label"].map(_label_text)).groupby("label")["municipality"]
    named = ", ".join(
        f"{'förslag utan Etikett' if label == NO_LABEL else repr(label)} ({count}, "
        f"{where.get_group(label).value_counts().index[0]}"
        f"{' m.fl.' if where.get_group(label).nunique() > 1 else ''})"
        for label, count in gap.iloc[:top].items())
    return (
        f"Hur många förslag fick ja? Mellan {yes[0]} och {yes[1]} av {n} arkiverade "
        f"({_pct(yes[0], n)}–{_pct(yes[1], n)}). Hur många fick något beslut alls? Mellan "
        f"{decided[0]} och {decided[1]} ({_pct(decided[0], n)}–{_pct(decided[1], n)}). "
        f"Skillnaden är förslag vars Etikett inte säger utfallet, mest {named}. "
        f"Vilket tal som är rätt beror på vad de texterna betyder hos kommunerna som skriver så."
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
