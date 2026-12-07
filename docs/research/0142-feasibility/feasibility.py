"""Grade Förslag on Genomförbarhet: cost, time and Rådighet (#142).

The grades are our judgement, not the Kommun's (ADR-0012). They live in
grades.csv beside this file, never under data/.

The same call also puts each Förslag under one Gäller, gives it one to three
Nyckelord and, outside Göteborg, writes a Kortbeskrivning. All of it is ours.

Four commands, run from this folder:

    python feasibility.py grade                        # grade, resumable
    python feasibility.py sample                       # random sample to review
    python feasibility.py agreement                    # agreement per axis
    python feasibility.py merge-keywords               # propose Nyckelord merges

`grade` reads the committed Förslag, the source list (sources/sources.csv)
and the documents it names, and asks Claude Code (`claude -p`, on the user's
subscription) to grade the Förslag in batches. Each returned row is checked
against the scales before it is appended, so a stopped run resumes where it
stopped. Standard library only.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable, Iterable

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
PROMPT_PATH = HERE / "prompt.md"
SOURCES_DIR = HERE / "sources"
SOURCES_PATH = SOURCES_DIR / "sources.csv"
AREAS_PATH = REPO_ROOT / "data" / "galler.json"
GRADES_PATH = HERE / "grades.csv"
REVIEW_PATH = HERE / "review.csv"
AGREEMENT_PATH = HERE / "agreement.csv"
MERGE_PROMPT_PATH = HERE / "merge-prompt.md"
MERGES_PATH = HERE / "keyword-merges.csv"

# Göteborg publishes a sammanfattning as each Förslag's text, so we write no
# Kortbeskrivning of our own for its Förslag.
SHORT_DESCRIPTION_GIVEN = {"goteborg-1480"}
# A short Förslag gets a short Kortbeskrivning: the floor is one full sentence.
SHORT_DESCRIPTION_WORDS = (8, 40)

KEYWORDS_MAX = 3
KEYWORD_MAX_WORDS = 2
KEYWORD_SEP = "; "
VOCABULARY_LIMIT = 300  # most used Nyckelord sent with each batch

SAMPLE_SEED = 142

CANNOT_JUDGE = "kan inte bedömas"
NO_SOURCE = "ingen källa"

SCALES = {
    "cost": ("under 100 tkr", "100 tkr–1 Mkr", "1–10 Mkr", "över 10 Mkr", CANNOT_JUDGE),
    "time": ("under 1 år", "1–3 år", "över 3 år", CANNOT_JUDGE),
    "authority": ("inom", "delvis", "utanför", CANNOT_JUDGE),
}
AXES = tuple(SCALES)
REVIEWED = AXES + ("area", "short_description", "keywords")  # what the sample review marks
# How each reviewed field is named in the report: values are Swedish (PCR-0002).
REVIEWED_NAMES = {
    "cost": "kostnad", "time": "tid", "authority": "Rådighet",
    "area": "Gäller", "short_description": "Kortbeskrivning", "keywords": "Nyckelord",
}
NEEDS_OTHER_BODY = ("delvis", "utanför")

ANSWER_FIELDS = (
    "key",
    "area",
    "short_description",
    "keywords",
    "cost", "cost_rationale", "cost_source",
    "time", "time_rationale", "time_source",
    "authority", "authority_other", "authority_rationale", "authority_source",
)
GRADE_FIELDS = ("municipality_id", "proposal_id") + ANSWER_FIELDS + ("prompt", "model", "graded_on")
SOURCE_FIELDS = ("id", "title", "publisher", "url", "fetched", "path")
TEXT_SUFFIXES = (".txt", ".md")
MARKS = ("ja", "nej")


class RunFailed(Exception):
    """Something the user must fix; nothing more is graded."""


class UsageLimit(RunFailed):
    """The subscription's usage limit was hit."""


# --- the Förslag ---------------------------------------------------------


@dataclass(frozen=True)
class Proposal:
    municipality_id: str
    municipality: str
    threshold: int | None
    id: str
    title: str
    body: str
    votes: int | None
    link: str

    @property
    def key(self) -> str:
        return f"{self.municipality_id}/{self.id}"

    @property
    def needs_short_description(self) -> bool:
        return self.municipality_id not in SHORT_DESCRIPTION_GIVEN


def load_proposals(repo_root: Path = REPO_ROOT) -> list[Proposal]:
    """Every committed Förslag, in municipalities.json order."""
    data = repo_root / "data"
    municipalities = json.loads((data / "kommuner.json").read_text(encoding="utf-8"))
    out = []
    for municipality in municipalities:
        path = data / "forslag" / f"{municipality['id']}.json"
        if not path.exists():
            continue
        threshold = (municipality.get("troskel") or {}).get("votes")
        for f in json.loads(path.read_text(encoding="utf-8")):
            out.append(Proposal(
                municipality_id=municipality["id"],
                municipality=municipality["name"],
                threshold=threshold,
                id=str(f["id"]),
                title=f.get("title") or "",
                body=f.get("body") or "",
                votes=f.get("votes"),
                link=f.get("link") or "",
            ))
    return out


# --- the grades table ----------------------------------------------------


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def graded_keys(path: Path) -> set[str]:
    return {r["key"] for r in read_rows(path)}


def not_yet_graded(picked: Iterable[Proposal], grades: Path) -> list[Proposal]:
    done = graded_keys(grades)
    return [f for f in picked if f.key not in done]


def split_keywords(value: str) -> list[str]:
    return [w.strip() for w in value.split(";")] if value.strip() else []


def vocabulary(grades: Path, limit: int = VOCABULARY_LIMIT) -> list[str]:
    """The Nyckelord used so far, most used first, then alphabetically."""
    counts = keyword_counts(grades)
    return sorted(counts, key=lambda w: (-counts[w], w))[:limit]


def keyword_counts(grades: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in read_rows(grades):
        for word in split_keywords(row.get("keywords", "")):
            if word:
                counts[word] = counts.get(word, 0) + 1
    return counts


def complete(answer: dict[str, str], prompt_id: str, model: str) -> dict[str, str]:
    """A checked answer row as a row of the grades table."""
    municipality_id, proposal_id = answer["key"].split("/", 1)
    row = {k: answer.get(k, "") for k in ANSWER_FIELDS}
    row.update(
        municipality_id=municipality_id,
        proposal_id=proposal_id,
        prompt=prompt_id,
        model=model,
        graded_on=date.today().isoformat(),
    )
    return row


def append_rows(path: Path, rows: list[dict[str, str]]) -> None:
    new = not path.exists() or path.stat().st_size == 0
    with path.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=GRADE_FIELDS)
        if new:
            w.writeheader()
        w.writerows(rows)


# --- checking rows against the scales ------------------------------------


def normalise(answer: dict) -> dict[str, str]:
    """Strip text, join a list of Nyckelord, and accept a hyphen where the scales have an en dash."""
    answer = dict(answer)
    if isinstance(answer.get("keywords"), list):
        answer["keywords"] = KEYWORD_SEP.join(str(w).strip() for w in answer["keywords"])
    row = {k: ("" if v is None else str(v).strip()) for k, v in answer.items()}
    for axis in ("cost", "time"):
        if axis in row:
            row[axis] = row[axis].replace("-", "–")
    return row


def check_row(
    row: dict[str, str], batch: dict[str, bool], source_ids: set[str], area: set[str]
) -> list[str]:
    """What is wrong with one answer row; empty when it fits the scales.

    `batch` maps each key in the batch to whether it needs a Kortbeskrivning.
    """
    problems = []
    key = row.get("key")
    if key not in batch:
        problems.append(f"okänd key {key!r}")
    words = len(row.get("short_description", "").split())
    low, high = SHORT_DESCRIPTION_WORDS
    if batch.get(key) and not low <= words <= high:
        problems.append(f"short_description: {words} ord, ska vara {low}–{high}")
    if key in batch and not batch[key] and words:
        problems.append("short_description: ska vara tom, Kommunen har redan en sammanfattning")
    if row.get("area") not in area:
        problems.append(f"area: {row.get('area')!r} finns inte i galler.json")
    problems += check_keywords(row.get("keywords", ""), area)
    for axis, scale in SCALES.items():
        value = row.get(axis, "")
        if value not in scale:
            problems.append(f"{axis}: {value!r} finns inte på skalan")
        if not row.get(f"{axis}_rationale", "").strip():
            problems.append(f"{axis}: motivering saknas")
        source = row.get(f"{axis}_source", "")
        if source != NO_SOURCE and source not in source_ids:
            problems.append(f"{axis}: okänd källa {source!r}")
    other = row.get("authority_other", "").strip()
    if row.get("authority") in NEEDS_OTHER_BODY and not other:
        problems.append("authority: den andra aktören saknas")
    if row.get("authority") not in NEEDS_OTHER_BODY and other:
        problems.append("authority: annan aktör bara vid delvis eller utanför")
    return problems


def check_keywords(value: str, area: set[str]) -> list[str]:
    words = split_keywords(value)
    labels = {label.lower() for label in area}
    if not 1 <= len(words) <= KEYWORDS_MAX:
        return [f"keywords: {len(words)} st, ska vara 1–{KEYWORDS_MAX}"]
    problems = []
    if len(set(words)) != len(words):
        problems.append("keywords: samma ord två gånger")
    for w in words:
        if not w:
            problems.append("keywords: tomt ord")
        elif w != w.lower():
            problems.append(f"keywords: {w!r} ska vara gemener")
        elif len(w.split()) > KEYWORD_MAX_WORDS:
            problems.append(f"keywords: {w!r} har fler än {KEYWORD_MAX_WORDS} ord")
        elif w in labels:
            problems.append(f"keywords: {w!r} är en Gäller")
    return problems


# --- calling Claude Code -------------------------------------------------


def read_array(text: str) -> list[dict] | None:
    """The JSON array of rows in Claude's answer, or None if there is none to read."""
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end < start:
        return None
    try:
        rows = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(rows, list):
        return None
    return [r for r in rows if isinstance(r, dict)]


def parse_answer(text: str) -> list[dict]:
    """The rows in Claude's answer, or nothing if unreadable."""
    return read_array(text) or []


def read_cli_output(stdout: str, returncode: int) -> tuple[str, str]:
    """(answer text, model) from `claude -p --output-format json`."""
    try:
        out = json.loads(stdout)
    except json.JSONDecodeError:
        raise RunFailed(f"claude gav inget JSON-svar (kod {returncode}): {stdout[:300]}")
    text = str(out.get("result") or "")
    if out.get("is_error") or returncode != 0:
        lowered = text.lower()
        if out.get("api_error_status") == 429 or "limit" in lowered:
            raise UsageLimit(text)
        raise RunFailed(f"claude misslyckades (kod {returncode}): {text[:300]}")
    model = ",".join(out.get("modelUsage") or {}) or "okänd"
    return text, model


def ask_claude(system: str, batch_text: str, model: str | None = None) -> tuple[str, str]:
    """Send one batch to Claude Code without tools; return (text, model)."""
    claude = shutil.which("claude")  # on Windows the CLI is a .cmd/.exe shim
    if not claude:
        raise RunFailed("hittar inte claude; installera Claude Code och logga in")
    with tempfile.TemporaryDirectory() as tmp:
        system_file = Path(tmp) / "system.md"
        system_file.write_text(system, encoding="utf-8")
        cmd = [
            claude, "-p",
            "--output-format", "json",
            "--tools", "",
            "--no-session-persistence",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--system-prompt-file", str(system_file),
        ]
        if model:
            cmd += ["--model", model]
        done = subprocess.run(
            cmd, input=batch_text, capture_output=True, text=True,
            encoding="utf-8", cwd=tmp,
        )
    return read_cli_output(done.stdout, done.returncode)


# --- the run -------------------------------------------------------------


@dataclass
class RunResult:
    written: int = 0
    rejected: int = 0
    given_up: list[str] = field(default_factory=list)
    stopped: str = ""


def batch_text(batch: list[Proposal], words: list[str]) -> str:
    """One batch, with the Nyckelord used so far for Claude to reuse."""
    return json.dumps(
        {
            "keywords_so_far": words,
            "proposals": [
                {"key": f.key, "municipality": f.municipality, "title": f.title, "text": f.body,
                 "describe": f.needs_short_description}
                for f in batch
            ],
        },
        ensure_ascii=False,
        indent=1,
    )


def run(
    picked: list[Proposal],
    *,
    grades: Path,
    system: str,
    prompt_id: str,
    sources: set[str],
    area: set[str],
    ask: Callable[[str, str], tuple[str, str]],
    batch_size: int,
    max_attempts: int,
    log: Callable[[str], None] = lambda _: None,
) -> RunResult:
    """Grade the picked Förslag that have no row yet, one batch at a time.

    Rows are appended after each batch. A Förslag whose row is missing or off
    the scales goes back in the queue, up to `max_attempts` tries in this run.
    A failed call stops the run; every row already written stays.
    """
    if batch_size < 1 or max_attempts < 1:
        raise RunFailed("--batch och --max-attempts måste vara minst 1")
    result = RunResult()
    queue = not_yet_graded(picked, grades)
    attempts: dict[str, int] = {}
    total = len(queue)
    while queue:
        batch, queue = queue[:batch_size], queue[batch_size:]
        keys = {f.key: f.needs_short_description for f in batch}
        try:
            text, model = ask(system, batch_text(batch, vocabulary(grades)))
        except UsageLimit as e:
            result.stopped = "usage limit"
            log(f"Användningsgränsen nådd, körningen stoppas: {e}")
            break
        except RunFailed as e:
            result.stopped = str(e)
            log(f"Körningen stoppas: {e}")
            break
        good: dict[str, dict[str, str]] = {}
        for answer in parse_answer(text):
            row = normalise(answer)
            key = row.get("key", "")
            if key in good:
                continue
            problems = check_row(row, keys, sources, area)
            if problems:
                log(f"  {key}: {'; '.join(problems)}")
            else:
                good[key] = complete(row, prompt_id, model)
        append_rows(grades, [good[f.key] for f in batch if f.key in good])
        result.written += len(good)
        for f in batch:
            if f.key in good:
                continue
            result.rejected += 1
            attempts[f.key] = attempts.get(f.key, 0) + 1
            if attempts[f.key] >= max_attempts:
                result.given_up.append(f.key)
            else:
                queue.append(f)
        log(f"{result.written}/{total} betygsatta, {len(queue)} kvar")
    return result


# --- sources and prompt --------------------------------------------------


def load_sources(path: Path = SOURCES_PATH) -> list[dict[str, str]]:
    rows = read_rows(path)
    seen: set[str] = set()
    for i, row in enumerate(rows, start=2):
        missing = [k for k in SOURCE_FIELDS if not (row.get(k) or "").strip()]
        if missing:
            raise RunFailed(f"{path.name} rad {i}: {', '.join(missing)} saknas")
        if row["id"] == NO_SOURCE or row["id"] in seen:
            raise RunFailed(f"{path.name} rad {i}: id {row['id']!r} går inte att använda")
        seen.add(row["id"])
    return rows


def load_areas(path: Path = AREAS_PATH) -> list[str]:
    """The Gäller labels a Förslag can be put under, in file order."""
    if not path.exists():
        raise RunFailed(f"{path} finns inte")
    labels = [str(g.get("label") or "").strip() for g in json.loads(path.read_text(encoding="utf-8"))]
    if not labels or not all(labels) or len(set(labels)) != len(labels):
        raise RunFailed(f"{path.name}: varje Gäller ska ha en egen, icke-tom label")
    return labels


def build_system(
    prompt: str, sources: list[dict[str, str]], docs_dir: Path | None, area: list[str],
    committed_dir: Path = SOURCES_DIR,
) -> str:
    """The prompt, the Gäller labels, then every document in full.

    Every document is read from `committed_dir` (sources/). `docs_dir` is an
    optional extra folder outside the repo, for a document not committed yet;
    the committed copy wins.
    """
    parts = [prompt.rstrip(), "", "# Gäller", ""]
    parts += [f"- {label}" for label in area]
    parts += ["", "# Dokument", ""]
    for s in sources:
        path = committed_dir / s["path"]
        if not path.exists() and docs_dir is not None:
            path = docs_dir / s["path"]
        if path.suffix.lower() not in TEXT_SUFFIXES:
            raise RunFailed(f"{s['path']}: bara text (.txt, .md) går att skicka; gör om den till text först")
        if not path.exists():
            places = f"{committed_dir}" + (f" eller i {docs_dir}" if docs_dir is not None else "")
            raise RunFailed(f"{s['path']} finns inte i {places}")
        parts.append(
            f'<dokument id="{s["id"]}" title="{s["title"]}" publisher="{s["publisher"]}" '
            f'url="{s["url"]}" fetched="{s["fetched"]}">'
        )
        parts.append(path.read_text(encoding="utf-8").strip())
        parts.append("</dokument>")
        parts.append("")
    return "\n".join(parts)


def prompt_id(prompt: str, sources_path: Path, area_path: Path = AREAS_PATH) -> str:
    """A short hash of the prompt, the source list and the Gäller labels, stored on each row."""
    h = hashlib.sha256(prompt.encode("utf-8"))
    for path in (sources_path, area_path):
        h.update(path.read_bytes() if path.exists() else b"")
    return h.hexdigest()[:12]


# --- the sample review ---------------------------------------------------


REVIEW_FIELDS = (
    ("key", "municipality", "title", "link")
    + ANSWER_FIELDS[1:]
    + tuple(f"{axis}_ok" for axis in REVIEWED)
    + ("note",)
)


def make_sample(grades: Path, review: Path, proposals: list[Proposal], size: int, seed: int) -> int:
    """Write a random sample of graded Förslag to review; return its size."""
    if review.exists():
        raise RunFailed(f"{review.name} finns redan; den skrivs aldrig över")
    rows = read_rows(grades)
    if not rows:
        raise RunFailed(f"{grades.name} har inga betyg ännu")
    by_key = {f.key: f for f in proposals}
    sample = random.Random(seed).sample(rows, min(size, len(rows)))
    with review.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=REVIEW_FIELDS, extrasaction="ignore")
        w.writeheader()
        for row in sample:
            found = by_key.get(row["key"])
            w.writerow({
                **row,
                "municipality": found.municipality if found else "",
                "title": found.title if found else "",
                "link": found.link if found else "",
            })
    return len(sample)


def agreement(review: Path) -> dict[str, tuple[int, int]]:
    """Per axis: (marked ja, marked at all). Blank marks are not counted."""
    if not review.exists():
        raise RunFailed(f"{review.name} finns inte; kör stickprov först")
    counts = {axis: [0, 0] for axis in REVIEWED}
    for i, row in enumerate(read_rows(review), start=2):
        for axis in REVIEWED:
            mark = (row.get(f"{axis}_ok") or "").strip().lower()
            if not mark:
                continue
            if mark not in MARKS:
                raise RunFailed(f"{review.name} rad {i}: {axis}_ok är {mark!r}, ska vara ja eller nej")
            counts[axis][1] += 1
            counts[axis][0] += mark == "ja"
    return {axis: (c[0], c[1]) for axis, c in counts.items()}


def write_agreement(result: dict[str, tuple[int, int]], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["axis", "marked", "yes", "share_yes"])
        for axis, (yes, marked) in result.items():
            w.writerow([REVIEWED_NAMES[axis], marked, yes, f"{yes / marked:.2f}" if marked else ""])


# --- merging Nyckelord ---------------------------------------------------


MERGE_FIELDS = ("keyword", "count", "merged_into", "reviewed")


def propose_merges(
    grades: Path, out: Path, *, system: str, ask: Callable[[str, str], tuple[str, str]],
    log: Callable[[str], None] = lambda _: None,
) -> int:
    """Ask Claude which Nyckelord mean the same thing; write the proposal for review.

    Every distinct Nyckelord gets a row. A word is only merged into another
    word that is itself kept as it is; any other answer keeps the word.
    The raw Nyckelord in grades.csv are never changed.
    """
    if out.exists():
        raise RunFailed(f"{out.name} finns redan; den skrivs aldrig över")
    counts = keyword_counts(grades)
    if not counts:
        raise RunFailed(f"{grades.name} har inga Nyckelord ännu")
    ordered = sorted(counts, key=lambda w: (-counts[w], w))
    text, _ = ask(system, json.dumps(
        [{"keyword": w, "count": counts[w]} for w in ordered], ensure_ascii=False, indent=1,
    ))
    answers = read_array(text)
    if answers is None:
        raise RunFailed(f"claude gav inget läsbart svar; inget skrevs: {text[:300]}")
    proposed: dict[str, str] = {}
    for answer in answers:
        word = str(answer.get("keyword") or "").strip()
        target = str(answer.get("merged_into") or "").strip()
        if word in counts and word not in proposed:
            proposed[word] = target
    target_of: dict[str, str] = {}
    for word in counts:
        target = proposed.get(word, word)
        kept = target in counts and proposed.get(target, target) == target
        if target != word and not kept:
            log(f"  {word} -> {target!r} avvisas")
            target = word
        target_of[word] = target
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MERGE_FIELDS)
        w.writeheader()
        for word in sorted(counts):
            w.writerow({"keyword": word, "count": counts[word],
                        "merged_into": target_of[word], "reviewed": ""})
    return sum(1 for word, target in target_of.items() if word != target)


# --- command line --------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    grade = sub.add_parser("grade", help="betygsätt Förslag som saknar rad i grades.csv")
    grade.add_argument("--documents", type=Path, default=os.environ.get("FEASIBILITY_DOCUMENTS"),
                       help="valfri extra mapp för dokument som inte ligger i sources/ än (eller FEASIBILITY_DOCUMENTS)")
    grade.add_argument("--batch", type=int, default=20, help="Förslag per anrop (20)")
    grade.add_argument("--max-attempts", type=int, default=3, help="försök per Förslag och körning (3)")
    grade.add_argument("--model", help="modell att be claude använda")

    sample = sub.add_parser("sample", help="skriv review.csv med slumpvis valda betyg")
    sample.add_argument("--size", type=int, default=100)
    sample.add_argument("--seed", type=int, default=SAMPLE_SEED)

    sub.add_parser("agreement", help="räkna andelen ja per axel i review.csv")

    merge_parser = sub.add_parser("merge-keywords", help="föreslå sammanslagningar av Nyckelord för granskning")
    merge_parser.add_argument("--model", help="modell att be claude använda")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "grade":
            return grade_command(args)
        if args.cmd == "merge-keywords":
            n = propose_merges(
                GRADES_PATH, MERGES_PATH,
                system=MERGE_PROMPT_PATH.read_text(encoding="utf-8"),
                ask=lambda s, b: ask_claude(s, b, args.model),
                log=print,
            )
            print(f"{n} Nyckelord föreslås slås ihop. Granska {MERGES_PATH.name} och fyll i reviewed.")
            return 0
        if args.cmd == "sample":
            n = make_sample(GRADES_PATH, REVIEW_PATH, load_proposals(), args.size, args.seed)
            print(f"{n} Förslag i {REVIEW_PATH.name} (seed {args.seed}). Fyll i ja/nej per axel.")
            return 0
        result = agreement(REVIEW_PATH)
        write_agreement(result, AGREEMENT_PATH)
        for axis, (yes, marked) in result.items():
            share = f"{yes / marked:.0%}" if marked else "–"
            print(f"{REVIEWED_NAMES[axis]}: {yes}/{marked} ja ({share})")
        print(f"Sparat i {AGREEMENT_PATH.name}")
        return 0
    except RunFailed as e:
        print(e, file=sys.stderr)
        return 1


def grade_command(args: argparse.Namespace) -> int:
    sources = load_sources()
    if not sources:
        raise RunFailed(f"{SOURCES_PATH.name} har inga källor")
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    area = load_areas()
    system = build_system(prompt, sources, args.documents, area)
    picked = load_proposals()
    print(f"{len(picked)} Förslag, {len(not_yet_graded(picked, GRADES_PATH))} utan betyg")
    result = run(
        picked,
        grades=GRADES_PATH,
        system=system,
        prompt_id=prompt_id(prompt, SOURCES_PATH),
        sources={s["id"] for s in sources},
        area=set(area),
        ask=lambda s, b: ask_claude(s, b, args.model),
        batch_size=args.batch,
        max_attempts=args.max_attempts,
        log=print,
    )
    print(f"Klart: {result.written} nya rader, {result.rejected} avvisade svar")
    if result.given_up:
        print(f"Gav upp för den här körningen ({len(result.given_up)}): {', '.join(result.given_up)}")
    if result.stopped:
        print(f"Stoppad: {result.stopped}. Kör igen för att fortsätta.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
