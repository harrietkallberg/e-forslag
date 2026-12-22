"""Find the names of private persons in Förslag, so the export can mask them (#194).

Claude reads each Förslag's title and text and our readings of it, and
returns the names of private persons in it: the author, a neighbour,
staff. Officials named in their role, street and place names, historical
figures and companies stay. The rule is in names-prompt.md.

The names are never stored. For each Förslag, names.csv holds where in the
title and the text they are: the key, the field, a hash of that field's text
and the start and end of each name. Without the text the positions say
nothing, so the file is public like the other readings (ADR-0012). The
export masks them with [namn borttaget], only while the text still matches
its hash.

Where a Kortbeskrivning or a rationale in grades.csv names a private person,
Claude rewrites it without the name, and the run puts the rewrite in
grades.csv. review.csv's copies of those readings are then copied again from
grades.csv, and its titles are masked. Nothing else in those files changes.

Three commands, run from this folder:

    python names.py find        # find names, resumable
    python names.py sample      # names-review.csv, a sample to check by hand
    python names.py agreement   # count the checked sample into names-agreement.csv

`find` covers every Förslag without a row in names.csv, and every one whose
title or text has changed since its row was written. Like the grading, it
asks Claude Code (`claude -p`, on the user's subscription) in batches,
checks each row before writing it, and resumes where it stopped.

names-review.csv holds the texts with their names, so it is never committed
(.gitignore); only names-agreement.csv is.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Callable

import feasibility as g

sys.path.insert(0, str(g.REPO_ROOT / "fetch"))
from hf_datasets import EMAIL, LINK, NAME_MASK, mask, mask_names, mask_signature, text_hash  # noqa: E402

HERE = g.HERE
PROMPT_PATH = HERE / "names-prompt.md"
NAMES_PATH = HERE / "names.csv"
SAMPLE_PATH = HERE / "names-review.csv"
AGREEMENT_PATH = HERE / "names-agreement.csv"

# The fields of a Förslag names are looked for in; the export masks the same.
TEXT_FIELDS = ("title", "body")
# Our readings that retell a Förslag, and may name someone in it.
READING_FIELDS = ("short_description", "cost_rationale", "time_rationale", "authority_rationale")
NAMES_FIELDS = ("key", "field", "hash", "spans", "prompt", "model", "checked_on")
SAMPLE_FIELDS = (
    "key", "municipality", "title", "body", "title_masked", "body_masked",
    "missed_name", "masked_wrongly", "note",
)
SAMPLE_MARKS = ("missed_name", "masked_wrongly")
SAMPLE_SEED = 194

RunFailed = g.RunFailed
UsageLimit = g.UsageLimit


# --- finding a name in a text --------------------------------------------


def is_word_char(c: str) -> bool:
    return c.isalnum() or c == "_"


def starts_word(text: str, i: int) -> bool:
    """Whether a word starts at i: after a non-word character, or glued, a capital after a lowercase letter."""
    if i == 0 or not is_word_char(text[i - 1]):
        return True
    return text[i - 1].islower() and text[i].isupper()


def ends_word(text: str, j: int) -> bool:
    """Whether a word ends at j: before a non-word character, or glued, a lowercase letter before a capital."""
    if j >= len(text) or not is_word_char(text[j]):
        return True
    return text[j - 1].islower() and text[j].isupper()


def name_spans(text: str, names: list[str]) -> list[tuple[int, int]]:
    """Where each name stands in the text, as a whole word, merged where they overlap.

    "Anna" is not found in "Annandag", but is found in "Annas", and then the
    genitive s is masked with it. Some texts lost their line breaks when
    fetched, gluing words together: a name also starts where a lowercase
    letter meets its capital ("hälsningKatarina"), and ends where it meets
    the next capital ("BerglundHej").
    """
    spans = []
    for name in filter(None, names):
        i = text.find(name)
        while i >= 0:
            j = i + len(name)
            if starts_word(text, i):
                if ends_word(text, j):
                    spans.append((i, j))
                elif text[j:j + 1] == "s" and ends_word(text, j + 1):
                    spans.append((i, j + 1))
            i = text.find(name, i + 1)
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def only_in_masked_links(text: str, name: str) -> bool:
    """Whether the name stands only inside email addresses or links, which the export masks whole anyway.

    Such as "robins" in www.robinsveganmat.se: not a word of its own, so it
    gets no position, but it never reaches the public data either. Only if
    it appears nowhere else in the text, in any case: "Robins vill ..." at
    the start would otherwise be published while the answer passed.
    """
    lowered = name.lower()
    whole = [m.span() for pattern in (EMAIL, LINK) for m in pattern.finditer(text)]
    if not any(lowered in text[s:e].lower() for s, e in whole):
        return False
    outside = list(text)
    for s, e in whole:
        outside[s:e] = " " * (e - s)
    return lowered not in "".join(outside).lower()


def format_spans(spans: list[tuple[int, int]]) -> str:
    return ";".join(f"{start}-{end}" for start, end in spans)


def mask_with(text: str, spans: list[tuple[int, int]]) -> str:
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + NAME_MASK + text[end:]
    return text


# --- names.csv -----------------------------------------------------------


def read_names(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    return {(r["key"], r["field"]): r for r in g.read_rows(path)}


def replace_csv(path: Path, header: list[str] | tuple[str, ...], rows) -> None:
    """Write a CSV file whole, or not at all.

    Written beside the file and swapped in, so a run stopped mid-write leaves
    the old file as it was, never a half-written one.
    """
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=header)
            w.writeheader()
            w.writerows(rows)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_names(path: Path, rows: dict[tuple[str, str], dict[str, str]]) -> None:
    replace_csv(path, NAMES_FIELDS, [rows[k] for k in sorted(rows)])


def field_text(p: g.Proposal, name: str) -> str:
    return p.title if name == "title" else p.body


def is_due(p: g.Proposal, names: dict[tuple[str, str], dict[str, str]]) -> bool:
    """A Förslag needs the pass when a field has no row, or its text has changed."""
    for name in TEXT_FIELDS:
        row = names.get((p.key, name))
        if row is None or row["hash"] != text_hash(field_text(p, name)):
            return True
    return False


# --- checking an answer --------------------------------------------------


@dataclass
class Checked:
    names: list[str]
    rewrite: dict[str, str]


def check_answer(answer: dict, p: g.Proposal, readings: dict[str, str]) -> tuple[list[str], Checked | None]:
    """What is wrong with one answer, or the names and rewrites in it.

    Every name must be found in the title or text, as a whole word, so no
    position is ever stored for a string Claude made up. A name found only
    inside an email address or link is accepted without a position: the
    export masks the address or link whole. No reading may name
    a found name once rewritten, and only readings the Förslag has may be
    rewritten.
    """
    problems = []
    raw_names = answer.get("names")
    raw_rewrite = answer.get("rewrite") or {}
    if not isinstance(raw_names, list) or not all(isinstance(n, str) for n in raw_names):
        return ["names: ska vara en lista med text"], None
    if not isinstance(raw_rewrite, dict):
        return ["rewrite: ska vara ett objekt"], None
    names = list(dict.fromkeys(n.strip() for n in raw_names if n.strip()))
    for n in names:
        if not any(name_spans(field_text(p, f), [n]) or only_in_masked_links(field_text(p, f), n) for f in TEXT_FIELDS):
            problems.append(f"names: {len(n)} tecken långt namn finns inte i titeln eller texten")
    rewrite = {}
    for column, value in raw_rewrite.items():
        if column not in readings:
            problems.append(f"rewrite: {column!r} är ingen av Förslagets texter")
            continue
        value = "" if value is None else str(value).strip()
        if not value:
            problems.append(f"rewrite: {column} är tom")
            continue
        rewrite[column] = value
    low, high = g.SHORT_DESCRIPTION_WORDS
    if "short_description" in rewrite and not low <= len(rewrite["short_description"].split()) <= high:
        problems.append(f"rewrite: short_description ska vara {low}–{high} ord")
    for column, text in readings.items():
        if name_spans(rewrite.get(column, text), names):
            problems.append(f"{column}: nämner fortfarande ett av namnen")
    # Messages never quote a name: they are printed, and may be pasted anywhere.
    return problems, (None if problems else Checked(names, rewrite))


# --- the readings ---------------------------------------------------------


def readings_of(grades: Path) -> dict[str, dict[str, str]]:
    """Each Förslag's readings that retell it, the empty ones left out."""
    return {
        r["key"]: {c: r[c] for c in READING_FIELDS if (r.get(c) or "").strip()}
        for r in g.read_rows(grades)
    }


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def rewrite_readings(path: Path, rewrites: dict[str, dict[str, str]]) -> None:
    """Put the rewrites in grades.csv. Every other cell and the order stay as they are."""
    if not path.exists() or not rewrites:
        return
    header, rows = read_csv(path)
    for row in rows:
        for column, value in rewrites.get(row.get("key", ""), {}).items():
            if column in header:
                row[column] = value
    replace_csv(path, header, rows)


def copy_readings(review: Path, grades: Path, keys: set[str], titles: dict[str, list[str]]) -> None:
    """Bring review.csv's copies of the readings in line with grades.csv, and mask its titles.

    review.csv copied its readings from grades.csv when the sample was drawn,
    so for each Förslag the pass has finished, the readings are copied again
    from grades.csv rather than rewritten from Claude's answer. A run stopped
    between the two files then still finishes review.csv next time, though
    Claude, reading the cleaned grades.csv, has nothing left to rewrite.
    """
    if not review.exists() or not keys:
        return
    graded = {r["key"]: r for r in g.read_rows(grades)}
    header, rows = read_csv(review)
    if not any(row.get("key") in keys for row in rows):
        return
    for row in rows:
        key = row.get("key", "")
        if key not in keys:
            continue
        for column in READING_FIELDS:
            if column in header and key in graded and column in graded[key]:
                row[column] = graded[key][column]
        if titles.get(key) and "title" in header:
            row["title"] = mask_with(row["title"], name_spans(row["title"], titles[key]))
    replace_csv(review, header, rows)


# --- the run -------------------------------------------------------------


@dataclass
class RunResult:
    written: int = 0
    rewritten: int = 0
    rejected: int = 0
    given_up: list[str] = field(default_factory=list)
    stopped: str = ""


def batch_text(batch: list[g.Proposal], readings: dict[str, dict[str, str]]) -> str:
    return json.dumps(
        [
            {"key": p.key, "municipality": p.municipality, "title": p.title, "text": p.body,
             "readings": readings.get(p.key, {})}
            for p in batch
        ],
        ensure_ascii=False,
        indent=1,
    )


def run(
    proposals: list[g.Proposal],
    *,
    names_path: Path,
    grades: Path,
    review: Path,
    system: str,
    prompt_id: str,
    ask: Callable[[str, str], tuple[str, str]],
    batch_size: int,
    max_attempts: int,
    log: Callable[[str], None] = lambda _: None,
) -> RunResult:
    """Find names in every Förslag that is due, one batch at a time.

    After each batch, names.csv, grades.csv and review.csv are written, so a
    stopped run keeps what it did. A Förslag whose answer is missing or
    fails the checks goes back in the queue, up to `max_attempts` tries.
    """
    if batch_size < 1 or max_attempts < 1:
        raise RunFailed("--batch och --max-attempts måste vara minst 1")
    result = RunResult()
    names = read_names(names_path)
    queue = [p for p in proposals if is_due(p, names)]
    attempts: dict[str, int] = {}
    total = len(queue)
    while queue:
        batch, queue = queue[:batch_size], queue[batch_size:]
        readings = readings_of(grades)
        try:
            text, model = ask(system, batch_text(batch, readings))
        except UsageLimit as e:
            result.stopped = "usage limit"
            log(f"Användningsgränsen nådd, körningen stoppas: {e}")
            break
        except RunFailed as e:
            result.stopped = str(e)
            log(f"Körningen stoppas: {e}")
            break
        by_key = {p.key: p for p in batch}
        good: dict[str, Checked] = {}
        for answer in g.parse_answer(text):
            key = str(answer.get("key") or "")
            if key not in by_key or key in good:
                continue
            problems, checked = check_answer(answer, by_key[key], readings.get(key, {}))
            if problems:
                log(f"  {key}: {'; '.join(problems)}")
            else:
                good[key] = checked
        today = date.today().isoformat()
        for key, checked in good.items():
            p = by_key[key]
            for name in TEXT_FIELDS:
                text_of = field_text(p, name)
                names[(key, name)] = {
                    "key": key, "field": name, "hash": text_hash(text_of),
                    "spans": format_spans(name_spans(text_of, checked.names)),
                    "prompt": prompt_id, "model": model, "checked_on": today,
                }
        rewrites = {k: c.rewrite for k, c in good.items() if c.rewrite}
        titles = {k: c.names for k, c in good.items() if c.names}
        # Readings first, names.csv last: a run stopped before names.csv is
        # written does the batch again, and review.csv catches up from
        # grades.csv either way.
        rewrite_readings(grades, rewrites)
        copy_readings(review, grades, set(good), titles)
        write_names(names_path, names)
        result.written += len(good)
        result.rewritten += len(rewrites)
        for p in batch:
            if p.key in good:
                continue
            result.rejected += 1
            attempts[p.key] = attempts.get(p.key, 0) + 1
            if attempts[p.key] >= max_attempts:
                result.given_up.append(p.key)
            else:
                queue.append(p)
        log(f"{result.written}/{total} klara, {len(queue)} kvar")
    return result


# --- the hand check ------------------------------------------------------


def published(p: g.Proposal, names: dict[tuple[str, str], dict[str, str]], name: str) -> str:
    """A field as the export publishes it: names, then the signature, then the other masks."""
    text = field_text(p, name)
    row = names.get((p.key, name))
    if row:
        spans = [tuple(int(x) for x in s.split("-")) for s in filter(None, row["spans"].split(";"))]
        text, _ = mask_names(text, (row["hash"], spans))
    if name == "body":
        text = mask_signature(text)
    return mask(text)


def make_sample(proposals: list[g.Proposal], names_path: Path, out: Path, size: int, seed: int) -> int:
    """Write a random sample of checked Förslag, original beside masked, to check by hand."""
    if out.exists():
        raise RunFailed(f"{out.name} finns redan; den skrivs aldrig över")
    names = read_names(names_path)
    checked = [p for p in proposals if not is_due(p, names)]
    if not checked:
        raise RunFailed(f"{names_path.name} har inga rader ännu; kör find först")
    sample = random.Random(seed).sample(checked, min(size, len(checked)))
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SAMPLE_FIELDS)
        w.writeheader()
        for p in sample:
            w.writerow({
                "key": p.key, "municipality": p.municipality, "title": p.title, "body": p.body,
                "title_masked": published(p, names, "title"), "body_masked": published(p, names, "body"),
                "missed_name": "", "masked_wrongly": "", "note": "",
            })
    return len(sample)


def agreement(sample: Path) -> tuple[int, dict[str, int]]:
    """(Förslag checked, and how many were marked ja for each mark)."""
    if not sample.exists():
        raise RunFailed(f"{sample.name} finns inte; kör sample först")
    checked, yes = 0, {m: 0 for m in SAMPLE_MARKS}
    for i, row in enumerate(g.read_rows(sample), start=2):
        marks = {m: (row.get(m) or "").strip().lower() for m in SAMPLE_MARKS}
        if not any(marks.values()):
            continue
        for m, value in marks.items():
            if value not in g.MARKS:
                raise RunFailed(f"{sample.name} rad {i}: {m} är {value!r}, ska vara ja eller nej")
            yes[m] += value == "ja"
        checked += 1
    return checked, yes


def write_agreement(checked: int, yes: dict[str, int], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["checked"] + list(SAMPLE_MARKS))
        w.writerow([checked] + [yes[m] for m in SAMPLE_MARKS])


# --- command line --------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    find = sub.add_parser("find", help="hitta namn i Förslag som saknar rad i names.csv eller har ändrats")
    find.add_argument("--batch", type=int, default=20, help="Förslag per anrop (20)")
    find.add_argument("--max-attempts", type=int, default=3, help="försök per Förslag och körning (3)")
    find.add_argument("--limit", type=int, help="högst så många Förslag i den här körningen")
    find.add_argument("--model", help="modell att be claude använda")

    sample = sub.add_parser("sample", help="skriv names-review.csv med slumpvis valda Förslag")
    sample.add_argument("--size", type=int, default=100)
    sample.add_argument("--seed", type=int, default=SAMPLE_SEED)

    sub.add_parser("agreement", help="räkna names-review.csv till names-agreement.csv")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "find":
            return find_command(args)
        if args.cmd == "sample":
            n = make_sample(g.load_proposals(), NAMES_PATH, SAMPLE_PATH, args.size, args.seed)
            print(f"{n} Förslag i {SAMPLE_PATH.name} (seed {args.seed}). Fyll i ja/nej i missed_name och masked_wrongly.")
            return 0
        checked, yes = agreement(SAMPLE_PATH)
        write_agreement(checked, yes, AGREEMENT_PATH)
        print(f"{checked} granskade: {yes['missed_name']} med missat namn, {yes['masked_wrongly']} med fel maskering")
        print(f"Sparat i {AGREEMENT_PATH.name}")
        return 0
    except RunFailed as e:
        print(e, file=sys.stderr)
        return 1


def find_command(args: argparse.Namespace) -> int:
    prompt = PROMPT_PATH.read_text(encoding="utf-8")
    proposals = g.load_proposals()
    names = read_names(NAMES_PATH)
    due = [p for p in proposals if is_due(p, names)]
    print(f"{len(proposals)} Förslag, {len(due)} att gå igenom")
    if args.limit is not None:
        due = due[: args.limit]
    result = run(
        due,
        names_path=NAMES_PATH,
        grades=g.GRADES_PATH,
        review=g.REVIEW_PATH,
        system=prompt,
        prompt_id=hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12],
        ask=lambda s, b: g.ask_claude(s, b, args.model),
        batch_size=args.batch,
        max_attempts=args.max_attempts,
        log=print,
    )
    print(f"Klart: {result.written} Förslag, {result.rewritten} med omskrivna texter, {result.rejected} avvisade svar")
    if result.given_up:
        print(f"Gav upp för den här körningen ({len(result.given_up)}): {', '.join(result.given_up)}")
    if result.stopped:
        print(f"Stoppad: {result.stopped}. Kör igen för att fortsätta.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
