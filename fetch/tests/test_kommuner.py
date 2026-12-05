"""Checks on the committed Kommun list, data/kommuner.json."""

import re

import pytest

from kommuner import KOMMUNER_PATH, load, render

FIELDS_BY_PROVIDER = {
    "standard": {"id", "name", "provider", "base_url", "service_number"},
    "goteborg": {"id", "name", "provider"},
}
OPTIONAL_FIELDS = {"troskel", "senast_hamtad"}

KOMMUNER = load()


def test_the_list_is_sorted_by_kommun_id_with_no_duplicates():
    ids = [k["id"] for k in KOMMUNER]

    assert ids == sorted(set(ids))


def test_the_file_is_written_in_its_stable_format():
    assert KOMMUNER_PATH.read_bytes().decode("utf-8") == render(KOMMUNER)


@pytest.mark.parametrize("kommun", KOMMUNER, ids=lambda k: k["id"])
def test_each_kommun_has_the_fields_its_provider_needs(kommun):
    required = FIELDS_BY_PROVIDER[kommun["provider"]]
    fields = set(kommun)

    assert required <= fields
    assert fields - required <= OPTIONAL_FIELDS
    assert all(kommun[f] for f in required)


@pytest.mark.parametrize(
    "kommun",
    [k for k in KOMMUNER if k["provider"] == "standard"],
    ids=lambda k: k["id"],
)
def test_standard_feeds_have_a_base_url_and_numeric_service_number(kommun):
    assert kommun["base_url"].startswith("https://")
    assert kommun["base_url"].endswith("/")
    assert kommun["service_number"].isdigit()


@pytest.mark.parametrize(
    "kommun", [k for k in KOMMUNER if "troskel" in k], ids=lambda k: k["id"]
)
def test_a_troskel_has_a_positive_vote_count_and_a_kind(kommun):
    troskel = kommun["troskel"]

    assert set(troskel) == {"votes", "kind"}
    assert isinstance(troskel["votes"], int) and troskel["votes"] > 0
    assert troskel["kind"] in {"verifierad", "uppskattad"}


@pytest.mark.parametrize(
    "kommun", [k for k in KOMMUNER if "senast_hamtad" in k], ids=lambda k: k["id"]
)
def test_senast_hamtad_is_a_date(kommun):
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", kommun["senast_hamtad"])
