"""The build step: data/ in, the derived files beside the page out (ADR-0007)."""

import json

from build_site import build
from forslag import write as write_forslag
from kommuner import write as write_kommuner


def _build(tmp_path, kommuner, forslag_by_kommun):
    kommuner_path = tmp_path / "data" / "kommuner.json"
    forslag_dir = tmp_path / "data" / "forslag"
    site_dir = tmp_path / "site"
    write_kommuner(kommuner, kommuner_path)
    for kommun_id, forslag in forslag_by_kommun.items():
        write_forslag(kommun_id, forslag, forslag_dir)
    build(kommuner_path=kommuner_path, forslag_dir=forslag_dir, site_dir=site_dir)
    return json.loads((site_dir / "kommuner.json").read_bytes().decode("utf-8"))


def _kommun(kommun_id, name, **extra):
    return {"id": kommun_id, "name": name, "provider": "goteborg", **extra}


def test_each_kommun_gets_its_name_forslag_count_and_senast_hamtad(tmp_path):
    built = _build(
        tmp_path,
        [_kommun("falun-2080", "Falun", senast_hamtad="2026-12-04")],
        {"falun-2080": [{"id": "1"}, {"id": "2"}, {"id": "3"}]},
    )

    assert built == [
        {"id": "falun-2080", "name": "Falun", "forslag": 3, "senast_hamtad": "2026-12-04"}
    ]


def test_a_kommun_never_fetched_has_no_senast_hamtad(tmp_path):
    built = _build(tmp_path, [_kommun("ange-2260", "Ånge")], {"ange-2260": [{"id": "1"}]})

    assert built[0]["senast_hamtad"] is None


def test_a_kommun_with_no_forslag_file_has_zero_forslag(tmp_path):
    built = _build(tmp_path, [_kommun("ange-2260", "Ånge")], {})

    assert built[0]["forslag"] == 0


def test_every_kommun_is_listed(tmp_path):
    built = _build(
        tmp_path,
        [_kommun("are-2321", "Åre"), _kommun("ange-2260", "Ånge"), _kommun("boden-2582", "Boden")],
        {},
    )

    assert [k["id"] for k in built] == ["ange-2260", "are-2321", "boden-2582"]


def test_the_built_file_lands_beside_the_page_in_an_existing_site_folder(tmp_path):
    (tmp_path / "site").mkdir()
    (tmp_path / "site" / "index.html").write_text("<!DOCTYPE html>")

    _build(tmp_path, [_kommun("ange-2260", "Ånge")], {})

    assert (tmp_path / "site" / "index.html").exists()
    assert (tmp_path / "site" / "kommuner.json").exists()
