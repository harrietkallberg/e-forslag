"""Grade Förslag on Genomförbarhet: kostnad, tid and Rådighet (#142).

The grades are our judgement, not the Kommun's (ADR-0012). They live in
betyg.csv beside this file, never under data/.

The same call also puts each Förslag under one Gäller, gives it one to three
Nyckelord and, outside Göteborg, writes a Kortbeskrivning. All of it is ours.

Four commands, run from this folder:

    python genomforbarhet.py betygsatt --dokument <folder>   # grade, resumable
    python genomforbarhet.py stickprov                       # random sample to review
    python genomforbarhet.py overensstammelse                # agreement per axis
    python genomforbarhet.py sammanslagning                  # propose Nyckelord merges

`betygsatt` reads the committed Förslag, the source list (kallor.csv) and the
documents it names, and asks Claude Code (`claude -p`, on the user's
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
SOURCES_PATH = HERE / "kallor.csv"
GALLER_PATH = REPO_ROOT / "data" / "galler.json"
GRADES_PATH = HERE / "betyg.csv"
REVIEW_PATH = HERE / "granskning.csv"
AGREEMENT_PATH = HERE / "overensstammelse.csv"
SAMMANSLAGNING_PROMPT_PATH = HERE / "sammanslagning-prompt.md"
SAMMANSLAGNING_PATH = HERE / "nyckelord-sammanslagning.csv"

# Göteborg publishes a sammanfattning as each Förslag's text, so we write no
# Kortbeskrivning of our own for its Förslag.
KORTBESKRIVNING_GIVEN = {"goteborg-1480"}
KORTBESKRIVNING_WORDS = (20, 40)

NYCKELORD_MAX = 3
NYCKELORD_MAX_WORDS = 2
NYCKELORD_SEP = "; "
VOCABULARY_LIMIT = 300  # most used Nyckelord sent with each batch

FIRST_PASS_SHARE = 0.8  # of the Kommun's Tröskel
SAMPLE_SEED = 142

KAN_INTE = "kan inte bedömas"
INGEN_KALLA = "ingen källa"

SCALES = {
    "kostnad": ("under 100 tkr", "100 tkr–1 Mkr", "1–10 Mkr", "över 10 Mkr", KAN_INTE),
    "tid": ("under 1 år", "1–3 år", "över 3 år", KAN_INTE),
    "radighet": ("inom", "delvis", "utanför", KAN_INTE),
}
AXES = tuple(SCALES)
REVIEWED = AXES + ("galler", "kortbeskrivning", "nyckelord")  # what the sample review marks
NEEDS_OTHER_BODY = ("delvis", "utanför")

ANSWER_FIELDS = (
    "nyckel",
    "galler",
    "kortbeskrivning",
    "nyckelord",
    "kostnad", "kostnad_motivering", "kostnad_kalla",
    "tid", "tid_motivering", "tid_kalla",
    "radighet", "radighet_annan", "radighet_motivering", "radighet_kalla",
)
GRADE_FIELDS = ("kommun_id", "forslag_id") + ANSWER_FIELDS + ("prompt", "modell", "betygsatt")
SOURCE_FIELDS = ("id", "titel", "utgivare", "url", "hamtad", "sokvag")
TEXT_SUFFIXES = (".txt", ".md")
MARKS = ("ja", "nej")


class RunFailed(Exception):
    """Something the user must fix; nothing more is graded."""


class UsageLimit(RunFailed):
    """The subscription's usage limit was hit."""


# --- the Förslag ---------------------------------------------------------


@dataclass(frozen=True)
class Forslag:
    kommun_id: str
    kommun: str
    troskel: int | None
    id: str
    title: str
    body: str
    votes: int | None
    link: str

    @property
    def key(self) -> str:
        return f"{self.kommun_id}/{self.id}"

    @property
    def needs_kortbeskrivning(self) -> bool:
        return self.kommun_id not in KORTBESKRIVNING_GIVEN


def load_forslag(repo_root: Path = REPO_ROOT) -> list[Forslag]:
    """Every committed Förslag, in kommuner.json order."""
    data = repo_root / "data"
    kommuner = json.loads((data / "kommuner.json").read_text(encoding="utf-8"))
    out = []
    for kommun in kommuner:
        path = data / "forslag" / f"{kommun['id']}.json"
        if not path.exists():
            continue
        troskel = (kommun.get("troskel") or {}).get("votes")
        for f in json.loads(path.read_text(encoding="utf-8")):
            out.append(Forslag(
                kommun_id=kommun["id"],
                kommun=kommun["name"],
                troskel=troskel,
                id=str(f["id"]),
                title=f.get("title") or "",
                body=f.get("body") or "",
                votes=f.get("votes"),
                link=f.get("link") or "",
            ))
    return out


def pick(forslag: Iterable[Forslag], alla: bool) -> tuple[list[Forslag], dict[str, int]]:
    """The Förslag to grade, and how many were left out and why.

    The first pass takes every Förslag at 80 % of its Kommun's Tröskel or more.
    With `alla`, every Förslag is taken.
    """
    picked: list[Forslag] = []
    left_out: dict[str, int] = {}
    for f in forslag:
        if alla:
            picked.append(f)
        elif f.troskel is None:
            left_out["utan Tröskel"] = left_out.get("utan Tröskel", 0) + 1
        elif f.votes is None or f.votes < FIRST_PASS_SHARE * f.troskel:
            left_out["under 80 % av Tröskeln"] = left_out.get("under 80 % av Tröskeln", 0) + 1
        else:
            picked.append(f)
    return picked, left_out


# --- the grades table ----------------------------------------------------


def read_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def graded_keys(path: Path) -> set[str]:
    return {r["nyckel"] for r in read_rows(path)}


def not_yet_graded(picked: Iterable[Forslag], grades: Path) -> list[Forslag]:
    done = graded_keys(grades)
    return [f for f in picked if f.key not in done]


def split_nyckelord(value: str) -> list[str]:
    return [w.strip() for w in value.split(";")] if value.strip() else []


def vocabulary(grades: Path, limit: int = VOCABULARY_LIMIT) -> list[str]:
    """The Nyckelord used so far, most used first, then alphabetically."""
    counts = nyckelord_counts(grades)
    return sorted(counts, key=lambda w: (-counts[w], w))[:limit]


def nyckelord_counts(grades: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in read_rows(grades):
        for word in split_nyckelord(row.get("nyckelord", "")):
            if word:
                counts[word] = counts.get(word, 0) + 1
    return counts


def complete(answer: dict[str, str], prompt_id: str, model: str) -> dict[str, str]:
    """A checked answer row as a row of the grades table."""
    kommun_id, forslag_id = answer["nyckel"].split("/", 1)
    row = {k: answer.get(k, "") for k in ANSWER_FIELDS}
    row.update(
        kommun_id=kommun_id,
        forslag_id=forslag_id,
        prompt=prompt_id,
        modell=model,
        betygsatt=date.today().isoformat(),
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
    if isinstance(answer.get("nyckelord"), list):
        answer["nyckelord"] = NYCKELORD_SEP.join(str(w).strip() for w in answer["nyckelord"])
    row = {k: ("" if v is None else str(v).strip()) for k, v in answer.items()}
    for axis in ("kostnad", "tid"):
        if axis in row:
            row[axis] = row[axis].replace("-", "–")
    return row


def check_row(
    row: dict[str, str], batch: dict[str, bool], source_ids: set[str], galler: set[str]
) -> list[str]:
    """What is wrong with one answer row; empty when it fits the scales.

    `batch` maps each key in the batch to whether it needs a Kortbeskrivning.
    """
    problems = []
    key = row.get("nyckel")
    if key not in batch:
        problems.append(f"okänd nyckel {key!r}")
    words = len(row.get("kortbeskrivning", "").split())
    low, high = KORTBESKRIVNING_WORDS
    if batch.get(key) and not low <= words <= high:
        problems.append(f"kortbeskrivning: {words} ord, ska vara {low}–{high}")
    if key in batch and not batch[key] and words:
        problems.append("kortbeskrivning: ska vara tom, Kommunen har redan en sammanfattning")
    if row.get("galler") not in galler:
        problems.append(f"galler: {row.get('galler')!r} finns inte i galler.json")
    problems += check_nyckelord(row.get("nyckelord", ""), galler)
    for axis, scale in SCALES.items():
        value = row.get(axis, "")
        if value not in scale:
            problems.append(f"{axis}: {value!r} finns inte på skalan")
        if not row.get(f"{axis}_motivering", "").strip():
            problems.append(f"{axis}: motivering saknas")
        source = row.get(f"{axis}_kalla", "")
        if source != INGEN_KALLA and source not in source_ids:
            problems.append(f"{axis}: okänd källa {source!r}")
    other = row.get("radighet_annan", "").strip()
    if row.get("radighet") in NEEDS_OTHER_BODY and not other:
        problems.append("radighet: den andra aktören saknas")
    if row.get("radighet") not in NEEDS_OTHER_BODY and other:
        problems.append("radighet: annan aktör bara vid delvis eller utanför")
    return problems


def check_nyckelord(value: str, galler: set[str]) -> list[str]:
    words = split_nyckelord(value)
    labels = {label.lower() for label in galler}
    if not 1 <= len(words) <= NYCKELORD_MAX:
        return [f"nyckelord: {len(words)} st, ska vara 1–{NYCKELORD_MAX}"]
    problems = []
    if len(set(words)) != len(words):
        problems.append("nyckelord: samma ord två gånger")
    for w in words:
        if not w:
            problems.append("nyckelord: tomt ord")
        elif w != w.lower():
            problems.append(f"nyckelord: {w!r} ska vara gemener")
        elif len(w.split()) > NYCKELORD_MAX_WORDS:
            problems.append(f"nyckelord: {w!r} har fler än {NYCKELORD_MAX_WORDS} ord")
        elif w in labels:
            problems.append(f"nyckelord: {w!r} är en Gäller")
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


def batch_text(batch: list[Forslag], words: list[str]) -> str:
    """One batch, with the Nyckelord used so far for Claude to reuse."""
    return json.dumps(
        {
            "nyckelord_hittills": words,
            "forslag": [
                {"nyckel": f.key, "kommun": f.kommun, "titel": f.title, "text": f.body,
                 "beskriv": f.needs_kortbeskrivning}
                for f in batch
            ],
        },
        ensure_ascii=False,
        indent=1,
    )


def run(
    picked: list[Forslag],
    *,
    grades: Path,
    system: str,
    prompt_id: str,
    sources: set[str],
    galler: set[str],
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
        raise RunFailed("--batch och --max-forsok måste vara minst 1")
    result = RunResult()
    queue = not_yet_graded(picked, grades)
    attempts: dict[str, int] = {}
    total = len(queue)
    while queue:
        batch, queue = queue[:batch_size], queue[batch_size:]
        keys = {f.key: f.needs_kortbeskrivning for f in batch}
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
            key = row.get("nyckel", "")
            if key in good:
                continue
            problems = check_row(row, keys, sources, galler)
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
        if row["id"] == INGEN_KALLA or row["id"] in seen:
            raise RunFailed(f"{path.name} rad {i}: id {row['id']!r} går inte att använda")
        seen.add(row["id"])
    return rows


def load_galler(path: Path = GALLER_PATH) -> list[str]:
    """The Gäller labels a Förslag can be put under, in file order."""
    if not path.exists():
        raise RunFailed(f"{path} finns inte")
    labels = [str(g.get("label") or "").strip() for g in json.loads(path.read_text(encoding="utf-8"))]
    if not labels or not all(labels) or len(set(labels)) != len(labels):
        raise RunFailed(f"{path.name}: varje Gäller ska ha en egen, icke-tom label")
    return labels


def build_system(
    prompt: str, sources: list[dict[str, str]], docs_dir: Path, galler: list[str]
) -> str:
    """The prompt, the Gäller labels, then every document in full."""
    parts = [prompt.rstrip(), "", "# Gäller", ""]
    parts += [f"- {label}" for label in galler]
    parts += ["", "# Dokument", ""]
    for s in sources:
        path = docs_dir / s["sokvag"]
        if path.suffix.lower() not in TEXT_SUFFIXES:
            raise RunFailed(f"{s['sokvag']}: bara text (.txt, .md) går att skicka; gör om den till text först")
        if not path.exists():
            raise RunFailed(f"{s['sokvag']} finns inte i {docs_dir}")
        parts.append(
            f'<dokument id="{s["id"]}" titel="{s["titel"]}" utgivare="{s["utgivare"]}" '
            f'url="{s["url"]}" hamtad="{s["hamtad"]}">'
        )
        parts.append(path.read_text(encoding="utf-8").strip())
        parts.append("</dokument>")
        parts.append("")
    return "\n".join(parts)


def prompt_id(prompt: str, sources_path: Path, galler_path: Path = GALLER_PATH) -> str:
    """A short hash of the prompt, the source list and the Gäller labels, stored on each row."""
    h = hashlib.sha256(prompt.encode("utf-8"))
    for path in (sources_path, galler_path):
        h.update(path.read_bytes() if path.exists() else b"")
    return h.hexdigest()[:12]


# --- the sample review ---------------------------------------------------


REVIEW_FIELDS = (
    ("nyckel", "kommun", "titel", "lank")
    + ANSWER_FIELDS[1:]
    + tuple(f"{axis}_ok" for axis in REVIEWED)
    + ("anteckning",)
)


def make_sample(grades: Path, review: Path, forslag: list[Forslag], size: int, seed: int) -> int:
    """Write a random sample of graded Förslag to review; return its size."""
    if review.exists():
        raise RunFailed(f"{review.name} finns redan; den skrivs aldrig över")
    rows = read_rows(grades)
    if not rows:
        raise RunFailed(f"{grades.name} har inga betyg ännu")
    by_key = {f.key: f for f in forslag}
    sample = random.Random(seed).sample(rows, min(size, len(rows)))
    with review.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=REVIEW_FIELDS, extrasaction="ignore")
        w.writeheader()
        for row in sample:
            found = by_key.get(row["nyckel"])
            w.writerow({
                **row,
                "kommun": found.kommun if found else "",
                "titel": found.title if found else "",
                "lank": found.link if found else "",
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
        w.writerow(["axel", "granskade", "ja", "andel_ja"])
        for axis, (yes, marked) in result.items():
            w.writerow([axis, marked, yes, f"{yes / marked:.2f}" if marked else ""])


# --- sammanslagning: merging Nyckelord ----------------------------------


SAMMANSLAGNING_FIELDS = ("nyckelord", "antal", "sammanslagen", "granskad")


def propose_sammanslagning(
    grades: Path, out: Path, *, system: str, ask: Callable[[str, str], tuple[str, str]],
    log: Callable[[str], None] = lambda _: None,
) -> int:
    """Ask Claude which Nyckelord mean the same thing; write the proposal for review.

    Every distinct Nyckelord gets a row. A word is only merged into another
    word that is itself kept as it is; any other answer keeps the word.
    The raw Nyckelord in betyg.csv are never changed.
    """
    if out.exists():
        raise RunFailed(f"{out.name} finns redan; den skrivs aldrig över")
    counts = nyckelord_counts(grades)
    if not counts:
        raise RunFailed(f"{grades.name} har inga Nyckelord ännu")
    ordered = sorted(counts, key=lambda w: (-counts[w], w))
    text, _ = ask(system, json.dumps(
        [{"nyckelord": w, "antal": counts[w]} for w in ordered], ensure_ascii=False, indent=1,
    ))
    answers = read_array(text)
    if answers is None:
        raise RunFailed(f"claude gav inget läsbart svar; inget skrevs: {text[:300]}")
    proposed: dict[str, str] = {}
    for answer in answers:
        word = str(answer.get("nyckelord") or "").strip()
        target = str(answer.get("sammanslagen") or "").strip()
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
        w = csv.DictWriter(f, fieldnames=SAMMANSLAGNING_FIELDS)
        w.writeheader()
        for word in sorted(counts):
            w.writerow({"nyckelord": word, "antal": counts[word],
                        "sammanslagen": target_of[word], "granskad": ""})
    return sum(1 for word, target in target_of.items() if word != target)


# --- command line --------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    grade = sub.add_parser("betygsatt", help="betygsätt Förslag som saknar rad i betyg.csv")
    grade.add_argument("--dokument", type=Path, default=os.environ.get("GENOMFORBARHET_DOKUMENT"),
                       help="mappen med dokumenten i kallor.csv (eller GENOMFORBARHET_DOKUMENT)")
    grade.add_argument("--alla", action="store_true", help="betygsätt alla Förslag, inte bara första omgången")
    grade.add_argument("--batch", type=int, default=20, help="Förslag per anrop (20)")
    grade.add_argument("--max-forsok", type=int, default=3, help="försök per Förslag och körning (3)")
    grade.add_argument("--modell", help="modell att be claude använda")

    sample = sub.add_parser("stickprov", help="skriv granskning.csv med slumpvis valda betyg")
    sample.add_argument("--antal", type=int, default=100)
    sample.add_argument("--seed", type=int, default=SAMPLE_SEED)

    sub.add_parser("overensstammelse", help="räkna andelen ja per axel i granskning.csv")

    sammanslagning = sub.add_parser("sammanslagning", help="föreslå sammanslagningar av Nyckelord för granskning")
    sammanslagning.add_argument("--modell", help="modell att be claude använda")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "betygsatt":
            return grade_command(args)
        if args.cmd == "sammanslagning":
            n = propose_sammanslagning(
                GRADES_PATH, SAMMANSLAGNING_PATH,
                system=SAMMANSLAGNING_PROMPT_PATH.read_text(encoding="utf-8"),
                ask=lambda s, b: ask_claude(s, b, args.modell),
                log=print,
            )
            print(f"{n} Nyckelord föreslås slås ihop. Granska {SAMMANSLAGNING_PATH.name} och fyll i granskad.")
            return 0
        if args.cmd == "stickprov":
            n = make_sample(GRADES_PATH, REVIEW_PATH, load_forslag(), args.antal, args.seed)
            print(f"{n} Förslag i {REVIEW_PATH.name} (seed {args.seed}). Fyll i ja/nej per axel.")
            return 0
        result = agreement(REVIEW_PATH)
        write_agreement(result, AGREEMENT_PATH)
        for axis, (yes, marked) in result.items():
            share = f"{yes / marked:.0%}" if marked else "–"
            print(f"{axis}: {yes}/{marked} ja ({share})")
        print(f"Sparat i {AGREEMENT_PATH.name}")
        return 0
    except RunFailed as e:
        print(e, file=sys.stderr)
        return 1


def grade_command(args: argparse.Namespace) -> int:
    if not args.dokument:
        raise RunFailed("ange --dokument eller GENOMFORBARHET_DOKUMENT")
    sources = load_sources()
    if not sources:
        raise RunFailed(f"{SOURCES_PATH.name} har inga källor")
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    galler = load_galler()
    system = build_system(prompt, sources, args.dokument, galler)
    picked, left_out = pick(load_forslag(), alla=args.alla)
    for reason, n in left_out.items():
        print(f"Utanför den här omgången: {n} Förslag {reason}")
    print(f"{len(picked)} Förslag valda, {len(not_yet_graded(picked, GRADES_PATH))} utan betyg")
    result = run(
        picked,
        grades=GRADES_PATH,
        system=system,
        prompt_id=prompt_id(prompt, SOURCES_PATH),
        sources={s["id"] for s in sources},
        galler=set(galler),
        ask=lambda s, b: ask_claude(s, b, args.modell),
        batch_size=args.batch,
        max_attempts=args.max_forsok,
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
