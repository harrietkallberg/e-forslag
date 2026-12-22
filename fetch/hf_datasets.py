"""The Förslag on Hugging Face: the private working copy and the public export (ADR-0014).

Two datasets hold what used to be committed under data/:

- the private one, PRIVATE_DATASET, is data/ as the fetch writes it. The
  nightly workflow downloads it, fetches, and uploads what changed back.
  Developers download it into the gitignored data/ for local work and tests.
- the public one, PUBLIC_DATASET, is exported from it each night: the
  Förslag without links, without the title or body of any Ej längre listad Förslag,
  and with email addresses, phone numbers, personnummer and the names of
  private persons masked (the names by a sign-off rule and by the positions
  the names pass in docs/research/0142-feasibility/ found, #194); the Kommun
  list without its feed addresses; the Gäller labels; the Kommuner's contact
  list; our readings from docs/research/ (ADR-0012); and the dataset card.

Usage, from the repo root, with HF_TOKEN set or `hf auth login` done:

    python fetch/hf_datasets.py download          # private dataset -> data/
    python fetch/hf_datasets.py upload "message"  # data/ -> private dataset
    python fetch/hf_datasets.py upload "message" try-1  # ... to a new dataset branch
    python fetch/hf_datasets.py seed              # data/ -> an empty private dataset, once
    python fetch/hf_datasets.py export            # data/ -> build/public-dataset/
    python fetch/hf_datasets.py publish           # build/public-dataset/ -> public dataset

download records the dataset commit it fetched, and upload refuses to write
unless that is still the dataset's latest commit, so an old data/ can't undo
a change made since. Download again and redo the change if it refuses.

A Förslag taken down on request is listed in data/takedowns.csv, in the
private dataset, by its key, <kommun-id>/<id>, with the date it was asked
for; the export leaves it and its readings out. Kept private, so the list
doesn't tell anyone who asked. To add one: download, add the row, upload.
Never remove a row: if its Förslag is gone from everywhere, write ja in its
gone column instead, so the takedown still holds if the Förslag comes back.
Then delete the Förslag's rows from the readings under docs/research/ in a
pull request: the repo is public too, and the export only filters its own
copy. Until they are gone, the export warns, naming the takedown's line.
"""

from __future__ import annotations

import copy
import csv
import hashlib
import io
import json
import os
import re
import shutil
import sys
from pathlib import Path

from forslag import render
from kommuner import REPO_ROOT

PRIVATE_DATASET = os.environ.get("HF_PRIVATE_DATASET", "harrietkallberg/e-forslag-raw")
PUBLIC_DATASET = os.environ.get("HF_PUBLIC_DATASET", "harrietkallberg/e-forslag")

DATA_DIR = REPO_ROOT / "data"
PUBLIC_DIR = REPO_ROOT / "build" / "public-dataset"
CARD_PATH = Path(__file__).resolve().parent / "dataset-card.md"
TAKEDOWNS_FILE = "takedowns.csv"
# The names pass's positions (#194): public, since they hold no names.
NAMES_PATH = REPO_ROOT / "docs" / "research" / "0142-feasibility" / "names.csv"
# The dataset commit data/ was downloaded at; kept out of the upload.
REVISION_FILE = ".hf-revision"
RESEARCH_DIR = REPO_ROOT / "docs" / "research"
READINGS = [
    RESEARCH_DIR / "0142-feasibility" / "grades.csv",
    RESEARCH_DIR / "0142-feasibility" / "review.csv",
    RESEARCH_DIR / "0142-feasibility" / "agreement.csv",
    RESEARCH_DIR / "0141-statistics-notebook" / "label-states.csv",
    RESEARCH_DIR / "0142-feasibility" / "keyword-merges.csv",
]

# snapshot_download keeps its bookkeeping in data/.cache/; it is not data.
IGNORE = [".cache/**", ".gitattributes", REVISION_FILE]

LINK_MASK = "[länk borttagen]"
EMAIL_MASK = "[e-post borttagen]"
PHONE_MASK = "[telefonnummer borttaget]"
PERSONNUMMER_MASK = "[personnummer borttaget]"
NAME_MASK = "[namn borttaget]"

# A URL with a scheme or www., or a bare domain under a common top-level
# domain, such as falun.se/parker or bit.ly/3x. The domain must be in lower
# case: "Haga.Se skiss" and "tomt.Nu vill" are sentences that lost a space.
# Never the part of an email address before the @, as in kommun.info@sala.se. Run after EMAIL, or an address's domain
# would be taken for a link and the name before the @ left behind.
LINK = re.compile(
    r"(?:https?://|www\.)[^\s<>\"]*[^\s<>\".,;:!?)\]]"
    r"|(?<![\w@.-])(?:[\w-]+\.)+(?-i:se|nu|com|org|net|eu|info|io|dk|no|fi|de|uk|ly|be|co|me|tv)\b(?!@)(?:/[^\s<>\"]*[^\s<>\".,;:!?)\]])?",
    re.IGNORECASE,
)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# A Swedish number: 0 or +46, then an area code that never starts with 0, then
# 7 or 8 more digits with spaces or dashes between, 9 or 10 digits in all. The
# area code may be in brackets, as in "(08) 123 45 67".
# Amounts such as "50 000 000" go on with 0 after the first 0, and times and
# dates such as "0700-0900" or "02-10-2004" have only 8 digits, so they don't
# match.
PHONE = re.compile(
    r"(?<![\d+])(?:(?:\+46|0046)[ \t]*-?[ \t]*(?:\(0\)[ \t]*)?|\(0|0)[1-9](?:\)?[ \t]*-?[ \t]*\d){7,8}(?!\d)"
)
# YYMMDD-NNNN, YYMMDD NNNN or YYYYMMDDNNNN, with a real month and day. Run after PHONE:
# a 10-digit number starting with 0 is masked as a phone number either way.
PERSONNUMMER = re.compile(
    r"(?<!\d)(?:19|20)?\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])[-+ ]?\d{4}(?!\d)"
)

# Fields that point to where things are at the Kommun (#167: no links in the export).
FORSLAG_LINK_FIELDS = ("link", "attachments")
KOMMUN_LINK_FIELDS = ("base_url",)
READING_LINK_COLUMNS = ("link",)
# Reading columns that give a Förslag's title or retell its body: blanked for
# an Ej längre listad Förslag, whose title and body the export leaves out.
def retells_body(column: str) -> bool:
    return column in ("title", "short_description") or column.endswith("_rationale")

FORSLAG_TEXT_FIELDS = ("title", "body", "recipient")
# The fields the names pass looks for names in (#194).
NAMED_FIELDS = ("title", "body")


def mask(text: str | None) -> str | None:
    if text is None:
        return None
    text = EMAIL.sub(EMAIL_MASK, text)
    text = LINK.sub(LINK_MASK, text)
    text = PHONE.sub(PHONE_MASK, text)
    return PERSONNUMMER.sub(PERSONNUMMER_MASK, text)


# Some texts lost their line breaks when fetched, gluing words together
# ("hälsningKatarina"): a lowercase letter meeting a capital is also a word
# boundary. Case-sensitive, inside patterns that otherwise ignore case.
GLUED = r"(?-i:(?<=[a-zåäö])(?=[A-ZÅÄÖ]))"
# A sign-off is "Mvh", counted anywhere since it is never anything else, or a
# greeting such as "Med vänliga hälsningar", "Hälsningar", "Hälsar" or
# "Vänligen".
MVH = re.compile(rf"(?:\b|{GLUED})m\.?v\.?h(?:\b|{GLUED})\.?", re.IGNORECASE)
# Every start a greeting could have, overlapping, so "Tack så mycket. Med
# varma och friska hälsningar" is found at "Med" and not only at "mycket".
GREETING = re.compile(
    rf"(?=(?:\b|{GLUED})((?:med[ \t]+)?(?:\w+[ \t]+){{0,3}}hälsning(?:ar)?(?:\b|{GLUED})"
    rf"|hälsar(?:\b|{GLUED})"
    # "Vänligen" is also "please" ("Vänligen se bifogad fil"), so only before
    # a comma, a line break, the end or a capital: "Vänligen, Anna".
    rf"|vänligen(?-i:(?=[ \t]*(?:[,\n]|[A-ZÅÄÖ]|$)))))",
    re.IGNORECASE,
)
# A greeting counts where a line or sentence starts, or when it starts with a
# capital "Med", "Häls..." or "Vänligen" mid-line, so "en hälsning i form
# av" and "hälsar på dessa äldre" are left alone.
GREETING_CAPITAL = re.compile(r"Med\b|Häls|Vänligen")
SIGN_OFF = re.compile(f"{MVH.pattern}|{GREETING.pattern}", re.IGNORECASE)
# What a sign-off may be separated from the name with: "Mvh,", "Mvh/ Ove",
# "Mvh,\n// Pierre".
SIGN_OFF_SEPARATOR = re.compile(r"[\s,.!:;/-]*")
# A line of underscores or dashes: some Kommuner add their own follow-up
# below one ("Uppföljning: ..."), and the signature ends there.
SIGNATURE_END = re.compile(r"\n[ \t]*[_=*-]{5,}")
# The most words after a sign-off that are still taken for a signature: a
# name, a role, a place, a date, a contact line. More, and only the first
# line is, if it is no longer than SIGNATURE_LINE_MAX_WORDS ("Mvh\nAnna
# Svensson\nPS: ..." followed by a long postscript).
SIGNATURE_MAX_WORDS = 25
SIGNATURE_LINE_MAX_WORDS = 6


def sign_off_ends(text: str) -> list[int]:
    """Where each sign-off in the text ends, in order."""
    ends = [(m.start(), m.end()) for m in MVH.finditer(text)]
    for m in GREETING.finditer(text):
        before = text[: m.start()].rstrip(" \t")
        if not before or before[-1] in "\n.!?):/" or GREETING_CAPITAL.match(m.group(1)):
            ends.append((m.start(), m.start() + len(m.group(1))))
    return [end for _, end in sorted(ends)]


def mask_signature(text: str | None) -> str | None:
    """Mask the signature after a sign-off, such as "Mvh Anna Svensson".

    The signature runs from the sign-off to the end of the text, or to a line
    of underscores or dashes. The sign-off itself stays, and the signature
    becomes one NAME_MASK. Errs toward masking: a short "Ps." after the name
    goes too. Only the first sign-off with a signature after it counts.
    """
    if text is None:
        return None
    for end in sign_off_ends(text):
        start = SIGN_OFF_SEPARATOR.match(text, end).end()
        found = SIGNATURE_END.search(text, start)
        end = found.start() if found else len(text)
        signature = text[start:end].rstrip()
        if not signature:
            continue
        if len(signature.split()) > SIGNATURE_MAX_WORDS:
            signature = signature.split("\n", 1)[0].rstrip()
            if len(signature.split()) > SIGNATURE_LINE_MAX_WORDS:
                continue
        return text[:start] + NAME_MASK + text[start + len(signature):]
    return text


def text_hash(text: str) -> str:
    """The hash a names row stores for the text its positions point into.

    The names pass (docs/research/0142-feasibility/names.py) imports it, so
    the pass and the export always agree.
    """
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


NameSpans = dict[tuple[str, str], tuple[str, list[tuple[int, int]]]]


def read_names(path: Path) -> NameSpans:
    """The name positions from the names pass, by (Förslag key, field).

    No file means no positions: the export then masks by rule only.
    """
    if not path.is_file():
        return {}
    out: NameSpans = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            spans = []
            for part in filter(None, (row.get("spans") or "").split(";")):
                start, end = part.split("-")
                spans.append((int(start), int(end)))
            out[(row["key"], row["field"])] = (row["hash"], spans)
    return out


def mask_names(text: str | None, entry: tuple[str, list[tuple[int, int]]] | None) -> tuple[str | None, bool]:
    """The text with the names pass's positions masked, and whether they were stale.

    Positions are applied only to the text they were found in: if the text
    has changed since, they would mask the wrong words, so it is left as it
    is until the pass runs again.
    """
    if text is None or entry is None:
        return text, False
    digest, spans = entry
    if digest != text_hash(text):
        return text, True
    # A name inside an email address or link ("anna@foretaget.se") is left to
    # mask(), which masks the address or link whole. Masked here, it would
    # break the address, and the domain would be published.
    whole = [m.span() for pattern in (EMAIL, LINK) for m in pattern.finditer(text)]
    spans = [(s, e) for s, e in spans if not any(s < we and ws < e for ws, we in whole)]
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + NAME_MASK + text[end:]
    return text, False


def drop_links(text: str | None) -> str | None:
    return None if text is None else LINK.sub(LINK_MASK, text)


TAKEDOWN_KEY = re.compile(r"[\w-]+/[^/\s]+")


def read_takedowns(path: Path) -> dict[str, tuple[int, bool]]:
    """Each takedown key with its line in the file and whether it is marked gone.

    No file yet means no takedowns; the first one creates it. The file is
    edited by hand, so a BOM (Excel) and spaces around a key are allowed, but
    a key that isn't <kommun-id>/<id> stops the export. Messages name lines,
    never keys: the export runs in public logs, and the list is private so no
    one can tell who asked.
    """
    if not path.is_file():
        return {}
    rows = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # line_num is the file's line, after blank lines and quoted
            # fields that span lines, so the message points at the right row.
            rows[(row.get("key") or "").strip()] = (reader.line_num, (row.get("gone") or "").strip().lower() == "ja")
    bad = sorted(n for k, (n, _) in rows.items() if not TAKEDOWN_KEY.fullmatch(k))
    if bad:
        sys.exit(f"{path.name}: lines {bad} are not <kommun-id>/<id>; the export stopped.")
    return rows


def load_takedowns(path: Path) -> set[str]:
    return set(read_takedowns(path))


def public_forslag(
    forslag: list[dict],
    kommun_id: str = "",
    taken_down: set[str] = frozenset(),
    names: NameSpans | None = None,
    stale: list[str] | None = None,
) -> list[dict]:
    """The Förslag as the public dataset has them.

    `names` holds the names pass's positions; a text they no longer fit is
    added to `stale`, as "<key>/<field>", so the export can count them.
    """
    names = names or {}
    public = []
    for item in copy.deepcopy(forslag):
        key = f"{kommun_id}/{item['id']}"
        if key in taken_down:
            continue
        for field in FORSLAG_LINK_FIELDS:
            item.pop(field, None)
        if "ej_langre_listad" in item:
            item["title"] = None
            item["body"] = None
        # The positions point into the text as fetched, so they go first.
        for field in NAMED_FIELDS:
            item[field], is_stale = mask_names(item.get(field), names.get((key, field)))
            if is_stale and stale is not None:
                stale.append(f"{key}/{field}")
        item["body"] = mask_signature(item.get("body"))
        for field in FORSLAG_TEXT_FIELDS:
            item[field] = mask(item.get(field))
        public.append(item)
    return public


def public_kommuner(kommuner: list[dict]) -> list[dict]:
    return [{k: v for k, v in kommun.items() if k not in KOMMUN_LINK_FIELDS} for kommun in kommuner]


def public_contacts(contacts: list[dict]) -> list[dict]:
    # The Kommuner's own addresses are public and stay; only links go.
    return [{k: drop_links(v) if isinstance(v, str) else v for k, v in c.items()} for c in contacts]


def public_reading(text: str, taken_down: set[str] = frozenset(), no_body: set[str] = frozenset()) -> str:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return text
    header = rows[0]
    keep = [i for i, column in enumerate(header) if column not in READING_LINK_COLUMNS]
    key = header.index("key") if "key" in header else None
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([header[i] for i in keep])
    for row in rows[1:]:
        row_key = row[key] if key is not None and key < len(row) else None
        if row_key in taken_down:
            continue
        blank = row_key in no_body
        writer.writerow(
            ["" if i >= len(row) or (blank and retells_body(header[i])) else mask(row[i]) for i in keep]
        )
    return out.getvalue()


def read_json(path: Path):
    return json.loads(path.read_bytes().decode("utf-8"))


def write_text(path: Path, text: str) -> None:
    # Bytes, not text, so Windows doesn't turn the newlines into CRLF.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def write_json(path: Path, value) -> None:
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def reading_keys(text: str) -> set[str]:
    return {row["key"] for row in csv.DictReader(io.StringIO(text)) if row.get("key")}


def check_takedowns(
    taken_down: set[str],
    by_kommun: dict[str, list[dict]],
    reading_texts,
    rows: dict[str, tuple[int, bool]] | None = None,
) -> None:
    """Stop the export on a takedown key that nothing holds.

    A key is held if a Förslag or a reading row has it, and is then left out
    wherever it appears. A key nothing holds is either a typo, in the Kommun
    or the id, and the Förslag it meant would be published, or a Förslag gone
    from everywhere. The export can't tell them apart, so it stops unless the
    row is marked gone. A gone row is never removed: if its Kommun comes back,
    the row keeps the Förslag out again.
    """
    held = {f"{kommun_id}/{f['id']}" for kommun_id, forslag in by_kommun.items() for f in forslag}
    for text in reading_texts:
        held |= reading_keys(text)
    rows = rows or {}
    unheld = {k for k in taken_down - held if not rows.get(k, (0, False))[1]}
    if unheld:
        where = f"lines {sorted(rows[k][0] for k in unheld)}" if rows else f"{len(unheld)} keys"
        sys.exit(
            f"{TAKEDOWNS_FILE}: {where} match no Förslag and no reading; the export stopped. "
            "Fix a mistyped key, or write ja in the gone column if that Förslag is gone from everywhere. "
            "Never remove the row."
        )


def warn_of_takedowns_in_readings(
    taken_down: set[str], reading_texts: dict[str, str], rows: dict[str, tuple[int, bool]] | None = None,
) -> None:
    """Warn when a taken-down Förslag still has rows in the repo's readings.

    The export leaves those rows out, but the repo itself is public, so the
    rows must also be deleted there. A warning, not a stop: the export is
    right either way. Like check_takedowns, it names lines, never keys.
    """
    for name, text in reading_texts.items():
        left = taken_down & reading_keys(text)
        if left:
            where = f"line {', '.join(str(n) for n in sorted(rows[k][0] for k in left))}" if rows else f"{len(left)} keys"
            print(f"::warning::{TAKEDOWNS_FILE}: {where} still in {name} in the repo; delete its rows there in a pull request.")


def export(
    data_dir: Path = DATA_DIR,
    out_dir: Path = PUBLIC_DIR,
    readings: list[Path] = READINGS,
    card: Path = CARD_PATH,
    taken_down: set[str] | None = None,
    names_path: Path | None = None,
) -> None:
    # First, so a stopped export leaves no old build for publish to upload.
    if out_dir.exists():
        shutil.rmtree(out_dir)
    rows = None
    if taken_down is None:
        rows = read_takedowns(data_dir / TAKEDOWNS_FILE)
        taken_down = set(rows)
    by_kommun = {path.stem: read_json(path) for path in sorted((data_dir / "forslag").glob("*.json"))}
    # utf-8-sig: a reading saved with a BOM must still have its key column.
    reading_texts = {path.name: path.read_bytes().decode("utf-8-sig") for path in readings}
    check_takedowns(taken_down, by_kommun, reading_texts.values(), rows)
    warn_of_takedowns_in_readings(taken_down, reading_texts, rows)
    names = read_names(NAMES_PATH if names_path is None else names_path)
    stale: list[str] = []
    no_body = set()
    for kommun_id, forslag in by_kommun.items():
        no_body |= {f"{kommun_id}/{f['id']}" for f in forslag if "ej_langre_listad" in f}
        public = public_forslag(forslag, kommun_id, taken_down, names, stale)
        write_text(out_dir / "forslag" / f"{kommun_id}.json", render(public))
    if stale:
        # A count, never keys: the export runs in public logs.
        print(f"{len(stale)} titles or bodies changed since the names pass; run it again to mask their names.")
    write_json(out_dir / "kommuner.json", public_kommuner(read_json(data_dir / "kommuner.json")))
    write_json(out_dir / "kommun-kontakt.json", public_contacts(read_json(data_dir / "kommun-kontakt.json")))
    write_text(out_dir / "galler.json", (data_dir / "galler.json").read_bytes().decode("utf-8"))
    for name, text in reading_texts.items():
        write_text(out_dir / "readings" / name, public_reading(text, taken_down, no_body))
    write_text(out_dir / "README.md", card.read_bytes().decode("utf-8"))


def check_data(data_dir: Path = DATA_DIR) -> None:
    # A fetch that starts from an empty folder would lose every Ej längre
    # listad Förslag (ADR-0004) and the last data of failed Kommuner (ADR-0005),
    # and an upload of one would offer nothing to keep them.
    if not (data_dir / "kommuner.json").is_file() or not any((data_dir / "forslag").glob("*.json")):
        sys.exit(f"{data_dir} has no kommuner.json or no Förslag files; refusing to go on.")


def remove_extra_files(data_dir: Path, dataset_files: set[str]) -> None:
    for path in (data_dir / "forslag").glob("*.json"):
        if path.relative_to(data_dir).as_posix() not in dataset_files:
            path.unlink()


def download(data_dir: Path = DATA_DIR) -> None:
    from huggingface_hub import HfApi, snapshot_download

    api = HfApi()
    revision = api.dataset_info(PRIVATE_DATASET).sha
    snapshot_download(repo_id=PRIVATE_DATASET, repo_type="dataset", revision=revision, local_dir=data_dir)
    # snapshot_download never deletes; a file the dataset has dropped since an
    # earlier download would otherwise be uploaded again.
    remove_extra_files(data_dir, set(api.list_repo_files(PRIVATE_DATASET, repo_type="dataset", revision=revision)))
    check_data(data_dir)
    write_text(data_dir / REVISION_FILE, revision + "\n")


def upload(message: str, data_dir: Path = DATA_DIR, branch: str | None = None, api=None) -> None:
    """Upload data/ to the private dataset's main, or to a new branch of it.

    A run of the nightly workflow on a code branch uploads to a dataset branch,
    so main is never written by unmerged code and the result can still be
    compared with main.
    """
    if api is None:
        from huggingface_hub import HfApi

        api = HfApi()
    check_data(data_dir)
    revision_path = data_dir / REVISION_FILE
    if not revision_path.is_file():
        sys.exit(f"{revision_path} is missing: download data/ first, then upload.")
    parent = revision_path.read_text(encoding="utf-8").strip()
    if branch:
        api.create_branch(PRIVATE_DATASET, branch=branch, revision=parent, repo_type="dataset")
    # Only files that differ from the dataset are committed; a quiet night
    # makes no commit at all (ADR-0010). parent_commit makes the upload fail,
    # instead of overwriting, if the dataset changed since the download.
    # delete_patterns removes a Kommun's file that has left data/ (ADR-0008).
    commit = api.upload_folder(
        folder_path=data_dir,
        repo_id=PRIVATE_DATASET,
        repo_type="dataset",
        revision=branch,
        commit_message=message,
        ignore_patterns=IGNORE,
        delete_patterns=["forslag/*.json"],
        parent_commit=parent,
    )
    # So a second upload from the same data/ builds on this one.
    if getattr(commit, "oid", None):
        write_text(revision_path, commit.oid + "\n")


def seed(data_dir: Path = DATA_DIR) -> None:
    # The first upload, of the data/ last committed to the repo, into a
    # dataset that has no Förslag yet.
    from huggingface_hub import HfApi

    check_data(data_dir)
    api = HfApi()
    files = api.list_repo_files(PRIVATE_DATASET, repo_type="dataset")
    if any(f.startswith("forslag/") for f in files):
        sys.exit(f"{PRIVATE_DATASET} already holds Förslag; download and upload instead.")
    write_text(data_dir / REVISION_FILE, api.dataset_info(PRIVATE_DATASET).sha + "\n")
    upload("Seed from the repo's data/", data_dir)


def publish(out_dir: Path = PUBLIC_DIR, api=None) -> None:
    if api is None:
        from huggingface_hub import HfApi

        api = HfApi()
    # delete_patterns removes a Kommun's file from the public dataset when the
    # Kommun has left data/.
    api.upload_folder(
        folder_path=out_dir,
        repo_id=PUBLIC_DATASET,
        repo_type="dataset",
        commit_message="Nightly export",
        delete_patterns=["forslag/*.json", "readings/*.csv"],
    )
    # One commit only: an earlier version would still serve the body of a
    # Förslag since gone from the Kommun's lists, or one taken down.
    api.super_squash_history(PUBLIC_DATASET, repo_type="dataset", commit_message="Nightly export")


def main(argv: list[str]) -> None:
    command = argv[1] if len(argv) > 1 else ""
    if command == "download":
        download()
    elif command == "upload":
        # upload "message" [branch]
        upload(argv[2] if len(argv) > 2 else "Update data/", branch=argv[3] if len(argv) > 3 else None)
    elif command == "seed":
        seed()
    elif command == "export":
        export()
    elif command == "publish":
        publish()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
