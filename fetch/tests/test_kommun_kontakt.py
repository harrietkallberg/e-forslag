"""The contact list for "Saknas din kommun?": data/kommun-kontakt.json."""

import kommun_kontakt as kk


def test_a_contact_centre_is_chosen_over_the_kommun_s_other_addresses():
    assert kk.choose(["mailto:kommun@avesta.se", "mailto:servicecenter@avesta.se"]) == "servicecenter@avesta.se"


def test_an_archive_is_not_chosen_even_with_kommun_in_its_name():
    assert kk.choose(["mailto:kommunarkivet@sundsvall.se", "mailto:sundsvalls.kommun@sundsvall.se"]) == "sundsvalls.kommun@sundsvall.se"


def test_a_board_is_kept_when_it_is_the_only_address():
    assert kk.choose(["mailto:kommunstyrelsen@malmo.se"]) == "kommunstyrelsen@malmo.se"


def test_a_soft_hyphen_in_wikidata_is_removed():
    assert kk.choose(["mailto:kontaktcenter\u00ad@jonkoping.se"]) == "kontaktcenter@jonkoping.se"


def test_no_address_is_empty():
    assert kk.choose([]) == ""


def test_every_kommun_is_listed_with_its_source_and_manual_addresses_win():
    built = kk.build(
        [("1435", "Tanum"), ("2260", "Ånge"), ("1080", "Karlskrona")],
        {"2260": ["mailto:kommun@ange.se"], "1435": ["mailto:old@tanum.se"]},
        "2026-12-16",
    )

    assert built == [
        {"kod": "1080", "name": "Karlskrona", "email": "", "source": "", "checked": "2026-12-16"},
        {"kod": "1435", "name": "Tanum", "email": "kommun@tanum.se", "source": kk.MANUAL["1435"][1], "checked": "2026-12-16"},
        {"kod": "2260", "name": "Ånge", "email": "kommun@ange.se", "source": "Wikidata", "checked": "2026-12-16"},
    ]
