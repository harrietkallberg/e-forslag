"""The statistics build: turn data/ and our readings into site/stats.json.

The page (site/index.html, the statistics), the Etikett list
(site/labels.html) and the method page (site/metod.html, for the date the
numbers were built) read this one file. It is built at deploy and never
committed (ADR-0007).

What goes in:
- data/kommuner.json and data/forslag/*.json, what the Kommuner publish;
- our readings, which live beside the research that made them (ADR-0012):
  how each Etikett is read, docs/research/0141-statistics-notebook/label-states.csv,
  and the Genomförbarhet, Gäller and Nyckelord of each Förslag,
  docs/research/0142-feasibility/grades.csv, with the Nyckelord merges in
  keyword-merges.csv that are marked reviewed.

How the page shows our readings beside the Kommun's Etikett is ADR-0013.

It also writes site/kontakt.json, every Kommun's contact address for the
"Saknas din kommun?" dialog, from data/kommun-kontakt.json (fetch/kommun_kontakt.py).

Only Förslag whose vote has closed are counted. Each becomes one row of small
numbers; the page counts the rows for whichever Kommun is chosen, which is
light work for some 8,000 rows.

The reading of an Etikett, and its narrowing by the votes against the Tröskel,
follow docs/research/0141-statistics-notebook/stats.py (#141). That module is
research code on pandas; this one repeats the few rules the page needs, with
the standard library only, so the deploy installs nothing more.

Usage (from the repo root):
    python fetch/build_stats.py
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import forslag as forslag_files
import kommuner as kommun_list

REPO_ROOT = kommun_list.REPO_ROOT
SITE_DIR = REPO_ROOT / "site"
GALLER_PATH = REPO_ROOT / "data" / "galler.json"
READINGS_PATH = REPO_ROOT / "docs" / "research" / "0141-statistics-notebook" / "label-states.csv"
GRADES_PATH = REPO_ROOT / "docs" / "research" / "0142-feasibility" / "grades.csv"
MERGES_PATH = GRADES_PATH.with_name("keyword-merges.csv")
KONTAKT_PATH = REPO_ROOT / "data" / "kommun-kontakt.json"

# TODO(#156): data/kommuner.json holds one Tröskel per Kommun, today's. Until it
# holds a Tröskel with dates, a Förslag whose vote ended before the date here is
# measured against the earlier Tröskel. Same stopgap as stats.EARLIER_THRESHOLDS.
EARLIER_THRESHOLDS = {"Östersund": ("2026-01-01", 25)}

# --- Tillstånd and how an Etikett is read --------------------------------------

STATES = (
    "röstning",
    "stoppad:röster", "stoppad:avvisat", "stoppad:fel_kanal",
    "beredning",
    "beslut:ja", "beslut:delvis", "beslut:nej",
)
AFTER_VOTE = frozenset(STATES) - {"röstning"}
STOPPED = frozenset(s for s in STATES if s.startswith("stoppad:"))
DECIDED = frozenset(s for s in STATES if s.startswith("beslut:"))
ALL = "*"


def parse_states(text: str) -> frozenset[str]:
    """'beredning|beslut:*' -> its states. '*' is every state after the vote."""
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


def load_readings(path: Path = READINGS_PATH) -> dict[str, tuple[frozenset[str], str]]:
    """Etikett text -> (the states it leaves open, our note)."""
    readings = {}
    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            readings[row["label"]] = (parse_states(row["possible_states"]) & AFTER_VOTE, row["note"])
    return readings


_SINGLE_READINGS = {
    "beslut:ja": "Beviljat",
    "beslut:delvis": "Beviljat delvis",
    "beslut:nej": "Avslag",
    "beredning": "Under beredning",
    "stoppad:röster": "Stoppat: för få röster",
    "stoppad:avvisat": "Stoppat: avvisat",
    "stoppad:fel_kanal": "Stoppat: fel kanal",
}


def reading(states: frozenset[str]) -> str:
    """What an Etikett says, in the page's words, from the states it leaves open."""
    if len(states) == 1:
        return _SINGLE_READINGS[next(iter(states))]
    if states and states <= STOPPED:
        return "Stoppat, okänt varför"
    if states == DECIDED:
        return "Beslutat, okänt utfall"
    if states == DECIDED | {"beredning"}:
        return "Vidare, okänt om avgjort"
    return "Okänt"


# --- the votes against the Tröskel ---------------------------------------------

NOT_REACHED, REACHED, UNKNOWN = 0, 1, 2


def reached(votes, threshold) -> int:
    """Whether the Förslag reached its Kommun's Tröskel, or UNKNOWN when there is
    no Tröskel (or no vote count) to measure it against."""
    if votes is None or not threshold or threshold <= 0:
        return UNKNOWN
    return REACHED if votes >= threshold else NOT_REACHED


def narrow_by_votes(states: frozenset[str], votes, threshold) -> frozenset[str]:
    """The states the Etikett leaves open, narrowed by the votes (stats.narrow_by_votes).

    Below the Tröskel and above zero, a Förslag that may have stopped for too
    few votes did. At or above it, it did not, unless that is all the Etikett
    allows: where the two disagree, the Etikett stands. Zero votes say nothing,
    since an avvisat Förslag is stopped before anyone votes.
    """
    if votes is None or not votes or not threshold or threshold <= 0:
        return states
    if votes < threshold and "stoppad:röster" in states:
        return frozenset({"stoppad:röster"})
    if votes >= threshold and len(states) > 1:
        return states - {"stoppad:röster"}
    return states


# --- the outcome group each Förslag is counted in --------------------------------

# A group that is one state is named as that state's reading, so the two never drift apart.
OUTCOME_GROUPS = (
    "Stoppat före beslut",
    _SINGLE_READINGS["beslut:ja"],
    _SINGLE_READINGS["beslut:delvis"],
    _SINGLE_READINGS["beslut:nej"],
    _SINGLE_READINGS["beredning"],
    "Vidare, okänt om avgjort",
    "Beslutat, okänt utfall",
    "Ingen etikett",
    "Övrigt oklart",
    "Ej tolkad än",
)
# An Etikett not yet in label-states.csv. It is kept apart from the unclear
# ones until someone reads it: new is not the same as unclear.
UNREAD = "Ej tolkad än"


def outcome_group(states: frozenset[str], has_label: bool) -> int:
    """The index in OUTCOME_GROUPS of a Förslag with these (narrowed) states."""
    if states and states <= STOPPED:
        return 0
    single = {"beslut:ja": 1, "beslut:delvis": 2, "beslut:nej": 3, "beredning": 4}
    if len(states) == 1 and next(iter(states)) in single:
        return single[next(iter(states))]
    if states == DECIDED | {"beredning"}:
        return 5
    if states == DECIDED:
        return 6
    return 8 if has_label else 7


# --- Genomförbarhet, Gäller and Nyckelord -----------------------------------------

UNJUDGED = "kan inte bedömas"
GRADE_SCALES = {
    "cost": ("under 100 tkr", "100 tkr–1 Mkr", "1–10 Mkr", "över 10 Mkr", UNJUDGED),
    "time": ("under 1 år", "1–3 år", "över 3 år", UNJUDGED),
    "authority": ("inom", "delvis", "utanför", UNJUDGED),
}
# A Nyckelord used by fewer Förslag than this can't be ranked anywhere on the page.
KEYWORD_MIN = 10


def load_merges(path: Path = MERGES_PATH) -> dict[str, str]:
    """The Nyckelord merges marked reviewed = ja (stats.load_merges)."""
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as file:
        return {
            row["keyword"]: row["merged_into"]
            for row in csv.DictReader(file)
            if (row.get("reviewed") or "").strip().lower() == "ja"
            and row["merged_into"] and row["merged_into"] != row["keyword"]
        }


def load_grades(path: Path = GRADES_PATH, merges_path: Path = MERGES_PATH) -> dict[str, dict]:
    """key ("<kommun-id>/<förslag-id>") -> its grades, with merged Nyckelord."""
    merges = load_merges(merges_path)
    grades = {}
    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            words: list[str] = []
            for word in (row["keywords"] or "").split(";"):
                word = merges.get(word.strip(), word.strip())
                if word and word not in words:
                    words.append(word)
            grades[row["key"]] = {**row, "keywords": words}
    return grades


def _index(scale: tuple[str, ...], value) -> int:
    return scale.index(value) if value in scale else -1


# --- the build ---------------------------------------------------------------------

NO_LABEL = "(ingen etikett)"


def _threshold(municipality: dict, end_date) -> float | None:
    votes = (municipality.get("troskel") or {}).get("votes")
    earlier = EARLIER_THRESHOLDS.get(municipality["name"])
    if earlier and end_date and end_date < earlier[0]:
        return earlier[1]
    return votes


def build_stats(
    municipalities: list[dict],
    proposals_by_municipality: dict[str, list[dict]],
    areas: list[str],
    readings: dict[str, tuple[frozenset[str], str]],
    grades: dict[str, dict],
) -> dict:
    # Every Kommun is listed, even one with no closed Förslag yet (ADR-0003).
    named = sorted(municipalities, key=lambda m: _swedish_key(m["name"]))
    rows: list[list[int]] = []
    keyword_rows: dict[str, list[int]] = defaultdict(list)
    label_index: dict[str, int] = {}
    label_totals: Counter = Counter()
    counts = {"all": defaultdict(Counter), "reached": defaultdict(Counter)}
    per_label: dict[str, dict[int, list[int]]] = defaultdict(dict)  # label -> m -> [n, reached]

    for m, municipality in enumerate(named):
        for proposal in proposals_by_municipality.get(municipality["id"], []):
            if proposal.get("voting_open"):
                continue
            label = (proposal.get("etikett") or "").strip()
            votes = proposal.get("votes")
            threshold = _threshold(municipality, proposal.get("end_date"))
            unread = bool(label) and label not in readings
            states = readings[label][0] if label in readings else AFTER_VOTE
            narrowed = narrow_by_votes(states, votes, threshold)
            got = reached(votes, threshold)
            grade = grades.get(f"{municipality['id']}/{proposal['id']}")
            area = areas.index(grade["area"]) if grade and grade["area"] in areas else -1
            row = [
                m,
                area,
                _index(GRADE_SCALES["cost"], grade and grade["cost"]),
                _index(GRADE_SCALES["time"], grade and grade["time"]),
                _index(GRADE_SCALES["authority"], grade and grade["authority"]),
                got,
                OUTCOME_GROUPS.index(UNREAD) if unread else outcome_group(narrowed, bool(label)),
            ]
            for word in (grade or {}).get("keywords", []):
                keyword_rows[word].append(len(rows))
            rows.append(row)

            shown = label or NO_LABEL
            label_index.setdefault(shown, len(label_index))
            label_totals[shown] += 1
            counts["all"][m][shown] += 1
            if got == REACHED:
                counts["reached"][m][shown] += 1
            if label:
                tally = per_label[label].setdefault(m, [0, 0])
                tally[0] += 1
                tally[1] += got == REACHED

    order = sorted(label_index, key=lambda label: (-label_totals[label], label))
    position = {label: i for i, label in enumerate(order)}

    def label_entry(label: str) -> list[str]:
        if label == NO_LABEL:
            return [label, "Ingen etikett", ""]
        if label in readings:
            states, note = readings[label]
            return [label, reading(states), note]
        return [label, UNREAD, ""]

    def counted(by_m: dict) -> dict[str, list[list[int]]]:
        return {
            str(m): [[position[label], n] for label, n in c.most_common()]
            for m, c in sorted(by_m.items())
        }

    quiz = {}
    for label, by_m in per_label.items():
        if label not in readings:
            continue
        clues = []
        for m, (n, got) in by_m.items():
            others = [
                other for other, _ in counts["all"][m].most_common()
                if other not in (label, NO_LABEL)
            ]
            clues.append([n, got, others[:4], len(others)])
        quiz[label] = sorted(clues, key=lambda clue: -clue[0])

    keywords = sorted(
        ((word, ids) for word, ids in keyword_rows.items() if len(ids) >= KEYWORD_MIN),
        key=lambda item: (-len(item[1]), item[0]),
    )

    return {
        "built_on": date.today().isoformat(),
        "municipalities": [m["name"] for m in named],
        "last_fetched": [m.get("senast_hamtad") for m in named],
        "areas": areas,
        "outcome_groups": list(OUTCOME_GROUPS),
        "proposals": rows,
        "keywords": [[word, ids] for word, ids in keywords],
        "labels": [label_entry(label) for label in order],
        "label_counts": {"all": counted(counts["all"]), "reached": counted(counts["reached"])},
        "quiz": quiz,
    }


def build_contacts(contacts: list[dict], municipalities: list[dict]) -> list[list]:
    """site/kontakt.json for the "Saknas din kommun?" dialog: [name, email, on the page]
    for every Kommun, by Swedish name. A Kommun is on the page when we fetch it;
    the two lists are matched by kommunkod, the number that ends a Kommun's id."""
    fetched = {m["id"].rsplit("-", 1)[1].zfill(4) for m in municipalities}
    return [
        [c["name"], c["email"], int(c["kod"] in fetched)]
        for c in sorted(contacts, key=lambda c: _swedish_key(c["name"]))
    ]


_SWEDISH = "abcdefghijklmnopqrstuvwxyzåäö"


def _swedish_key(name: str) -> list[int]:
    """Sort key putting Å, Ä and Ö last, as Swedish does."""
    return [_SWEDISH.index(c) if c in _SWEDISH else 100 + ord(c) for c in name.lower()]


def build(
    *,
    kommuner_path: Path = kommun_list.KOMMUNER_PATH,
    forslag_dir: Path = forslag_files.FORSLAG_DIR,
    galler_path: Path = GALLER_PATH,
    readings_path: Path = READINGS_PATH,
    grades_path: Path = GRADES_PATH,
    merges_path: Path = MERGES_PATH,
    site_dir: Path = SITE_DIR,
    kontakt_path: Path = KONTAKT_PATH,
) -> None:
    municipalities = kommun_list.load(kommuner_path)
    proposals = {
        m["id"]: forslag_files.load(m["id"], forslag_dir)
        for m in municipalities
        if forslag_files.path_for(m["id"], forslag_dir).exists()
    }
    areas = [entry["label"] for entry in json.loads(galler_path.read_bytes().decode("utf-8"))]
    stats = build_stats(
        municipalities, proposals, areas, load_readings(readings_path),
        load_grades(grades_path, merges_path),
    )
    site_dir.mkdir(parents=True, exist_ok=True)
    text = json.dumps(stats, ensure_ascii=False, separators=(",", ":")) + "\n"
    (site_dir / "stats.json").write_bytes(text.encode("utf-8"))
    if kontakt_path.exists():
        contacts = json.loads(kontakt_path.read_bytes().decode("utf-8"))
        text = json.dumps(build_contacts(contacts, municipalities), ensure_ascii=False, separators=(",", ":")) + "\n"
        (site_dir / "kontakt.json").write_bytes(text.encode("utf-8"))


def main() -> int:
    build()
    print(f"Built {SITE_DIR / 'stats.json'}")
    stats = json.loads((SITE_DIR / "stats.json").read_bytes().decode("utf-8"))
    unread = [label for label, reading, _ in stats["labels"] if reading == UNREAD]
    if unread:
        # Not an error: the page keeps them apart. But they should be read soon.
        print(f"{len(unread)} Etikett(er) not yet in {READINGS_PATH.name}:", file=sys.stderr)
        for label in unread:
            print(f"  {label}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
