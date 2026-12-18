"""The Förslag on Hugging Face: the private working copy and the public export (ADR-0014).

Two datasets hold what used to be committed under data/:

- the private one, PRIVATE_DATASET, is data/ as the fetch writes it. The
  nightly workflow downloads it, fetches, and uploads what changed back.
  Developers download it into the gitignored data/ for local work and tests.
- the public one, PUBLIC_DATASET, is exported from it each night: the
  Förslag without links, without the body of any Ej längre listad Förslag,
  and with email addresses, phone numbers and personnummer masked; the Kommun
  list without its feed addresses; the Gäller labels; the Kommuner's contact
  list; our readings from docs/research/ (ADR-0012); and the dataset card.

Usage, from the repo root, with HF_TOKEN set or `hf auth login` done:

    python fetch/hf_datasets.py download          # private dataset -> data/
    python fetch/hf_datasets.py upload "message"  # data/ -> private dataset
    python fetch/hf_datasets.py export            # data/ -> build/public-dataset/
    python fetch/hf_datasets.py publish           # build/public-dataset/ -> public dataset

Upload only what you downloaded just before: upload sends every file that
differs from the private dataset, so an old data/ would undo the nightly fetch.
"""

from __future__ import annotations

import copy
import csv
import io
import json
import os
import re
import shutil
import sys
from pathlib import Path

from forslag import render
from kommuner import REPO_ROOT

PRIVATE_DATASET = os.environ.get("HF_PRIVATE_DATASET", "mittmedborgarforslag/e-forslag-raw")
PUBLIC_DATASET = os.environ.get("HF_PUBLIC_DATASET", "mittmedborgarforslag/e-forslag")

DATA_DIR = REPO_ROOT / "data"
PUBLIC_DIR = REPO_ROOT / "build" / "public-dataset"
CARD_PATH = Path(__file__).resolve().parent / "dataset-card.md"
RESEARCH_DIR = REPO_ROOT / "docs" / "research"
READINGS = [
    RESEARCH_DIR / "0142-feasibility" / "grades.csv",
    RESEARCH_DIR / "0142-feasibility" / "review.csv",
    RESEARCH_DIR / "0142-feasibility" / "agreement.csv",
    RESEARCH_DIR / "0141-statistics-notebook" / "label-states.csv",
    RESEARCH_DIR / "0142-feasibility" / "keyword-merges.csv",
]

# snapshot_download keeps its bookkeeping in data/.cache/; it is not data.
IGNORE = [".cache/**", ".gitattributes"]

LINK_MASK = "[länk borttagen]"
EMAIL_MASK = "[e-post borttagen]"
PHONE_MASK = "[telefonnummer borttaget]"
PERSONNUMMER_MASK = "[personnummer borttaget]"

LINK = re.compile(r"(?:https?://|www\.)[^\s<>\"]*[^\s<>\".,;:!?)\]]", re.IGNORECASE)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# A Swedish number: 0 or +46, then an area code that never starts with 0, then
# 7 or 8 more digits with spaces or dashes between, 9 or 10 digits in all.
# Amounts such as "50 000 000" go on with 0 after the first 0, and times and
# dates such as "0700-0900" or "02-10-2004" have only 8 digits, so they don't
# match.
PHONE = re.compile(r"(?<![\d+])(?:(?:\+46|0046)[\s-]?(?:\(0\)[\s-]?)?|0)[1-9](?:[\s-]?\d){7,8}(?!\d)")
# YYMMDD-NNNN or YYYYMMDDNNNN, with a real month and day. Run after PHONE:
# a 10-digit number starting with 0 is masked as a phone number either way.
PERSONNUMMER = re.compile(
    r"(?<!\d)(?:19|20)?\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])[-+]?\d{4}(?!\d)"
)

# Fields that point to where things are at the Kommun (#167: no links in the export).
FORSLAG_LINK_FIELDS = ("link", "attachments")
KOMMUN_LINK_FIELDS = ("base_url",)
READING_LINK_COLUMNS = ("link",)
FORSLAG_TEXT_FIELDS = ("title", "body", "recipient")


def mask(text: str | None) -> str | None:
    if text is None:
        return None
    text = LINK.sub(LINK_MASK, text)
    text = EMAIL.sub(EMAIL_MASK, text)
    text = PHONE.sub(PHONE_MASK, text)
    return PERSONNUMMER.sub(PERSONNUMMER_MASK, text)


def drop_links(text: str | None) -> str | None:
    return None if text is None else LINK.sub(LINK_MASK, text)


def public_forslag(forslag: list[dict]) -> list[dict]:
    public = []
    for item in copy.deepcopy(forslag):
        for field in FORSLAG_LINK_FIELDS:
            item.pop(field, None)
        if "ej_langre_listad" in item:
            item["body"] = None
        for field in FORSLAG_TEXT_FIELDS:
            item[field] = mask(item.get(field))
        public.append(item)
    return public


def public_kommuner(kommuner: list[dict]) -> list[dict]:
    return [{k: v for k, v in kommun.items() if k not in KOMMUN_LINK_FIELDS} for kommun in kommuner]


def public_contacts(contacts: list[dict]) -> list[dict]:
    # The Kommuner's own addresses are public and stay; only links go.
    return [{k: drop_links(v) if isinstance(v, str) else v for k, v in c.items()} for c in contacts]


def public_reading(text: str) -> str:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return text
    keep = [i for i, column in enumerate(rows[0]) if column not in READING_LINK_COLUMNS]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([rows[0][i] for i in keep])
    for row in rows[1:]:
        writer.writerow([mask(row[i]) if i < len(row) else "" for i in keep])
    return out.getvalue()


def read_json(path: Path):
    return json.loads(path.read_bytes().decode("utf-8"))


def write_text(path: Path, text: str) -> None:
    # Bytes, not text, so Windows doesn't turn the newlines into CRLF.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def write_json(path: Path, value) -> None:
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def export(
    data_dir: Path = DATA_DIR,
    out_dir: Path = PUBLIC_DIR,
    readings: list[Path] = READINGS,
    card: Path = CARD_PATH,
) -> None:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    for path in sorted((data_dir / "forslag").glob("*.json")):
        write_text(out_dir / "forslag" / path.name, render(public_forslag(read_json(path))))
    write_json(out_dir / "kommuner.json", public_kommuner(read_json(data_dir / "kommuner.json")))
    write_json(out_dir / "kommun-kontakt.json", public_contacts(read_json(data_dir / "kommun-kontakt.json")))
    write_text(out_dir / "galler.json", (data_dir / "galler.json").read_bytes().decode("utf-8"))
    for path in readings:
        write_text(out_dir / "readings" / path.name, public_reading(path.read_bytes().decode("utf-8")))
    write_text(out_dir / "README.md", card.read_bytes().decode("utf-8"))


def check_data(data_dir: Path = DATA_DIR) -> None:
    # A fetch that starts from an empty folder would lose every Ej längre
    # listad Förslag (ADR-0004) and the last data of failed Kommuner (ADR-0005),
    # and an upload of one would offer nothing to keep them.
    if not (data_dir / "kommuner.json").is_file() or not any((data_dir / "forslag").glob("*.json")):
        sys.exit(f"{data_dir} has no kommuner.json or no Förslag files; refusing to go on.")


def download(data_dir: Path = DATA_DIR) -> None:
    from huggingface_hub import snapshot_download

    snapshot_download(repo_id=PRIVATE_DATASET, repo_type="dataset", local_dir=data_dir)
    check_data(data_dir)


def upload(message: str, data_dir: Path = DATA_DIR) -> None:
    from huggingface_hub import HfApi

    check_data(data_dir)
    # Only files that differ from the dataset are committed; a quiet night
    # makes no commit at all (ADR-0010).
    HfApi().upload_folder(
        folder_path=data_dir,
        repo_id=PRIVATE_DATASET,
        repo_type="dataset",
        commit_message=message,
        ignore_patterns=IGNORE,
    )


def publish(out_dir: Path = PUBLIC_DIR) -> None:
    from huggingface_hub import HfApi

    # delete_patterns removes a Kommun's file from the public dataset when the
    # Kommun has left data/.
    HfApi().upload_folder(
        folder_path=out_dir,
        repo_id=PUBLIC_DATASET,
        repo_type="dataset",
        commit_message="Nightly export",
        delete_patterns=["forslag/*.json", "readings/*.csv"],
    )


def main(argv: list[str]) -> None:
    command = argv[1] if len(argv) > 1 else ""
    if command == "download":
        download()
    elif command == "upload":
        upload(argv[2] if len(argv) > 2 else "Update data/")
    elif command == "export":
        export()
    elif command == "publish":
        publish()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
