"""Checks on the committed Förslag files, data/forslag/<kommun-id>.json."""

import re

import pytest

from forslag import FORSLAG_DIR, load, render
from kommuner import load as load_kommuner

KOMMUN_IDS = {kommun["id"] for kommun in load_kommuner()}
FILES = sorted(FORSLAG_DIR.glob("*.json"))
FIELDS = {
    "id",
    "title",
    "body",
    "recipient",
    "end_date",
    "votes",
    "etikett",
    "voting_open",
    "link",
    "attachments",
}
OPTIONAL_FIELDS = {"ej_langre_listad", "details_pending"}


def test_there_are_forslag_files():
    assert FILES


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_each_file_belongs_to_a_listed_kommun(path):
    assert path.stem in KOMMUN_IDS


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_each_file_is_written_in_its_stable_format(path):
    forslag = load(path.stem)

    assert forslag
    assert path.read_bytes().decode("utf-8") == render(forslag)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_each_forslag_has_an_id_and_a_title_and_no_duplicate(path):
    forslag = load(path.stem)
    ids = [f["id"] for f in forslag]

    assert all(isinstance(i, str) and i for i in ids)
    assert all(isinstance(f["title"], str) and f["title"] for f in forslag)
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_each_forslag_has_exactly_the_expected_fields(path):
    for forslag in load(path.stem):
        assert FIELDS <= set(forslag) <= FIELDS | OPTIONAL_FIELDS


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_an_ej_langre_listad_mark_holds_only_a_last_seen_date(path):
    for forslag in load(path.stem):
        if "ej_langre_listad" in forslag:
            mark = forslag["ej_langre_listad"]
            assert set(mark) == {"last_seen"}
            last_seen = mark["last_seen"]
            assert last_seen is None or re.fullmatch(r"\d{4}-\d{2}-\d{2}", last_seen)


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_a_details_pending_mark_is_only_ever_true(path):
    for forslag in load(path.stem):
        assert forslag.get("details_pending", True) is True
