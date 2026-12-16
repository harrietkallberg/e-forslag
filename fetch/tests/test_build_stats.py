"""The statistics build: data/ and our readings in, site/stats.json out (ADR-0007, ADR-0013)."""

import json

import pytest

import build_stats as bs
from forslag import write as write_forslag
from kommuner import write as write_kommuner


# --- reading an Etikett ------------------------------------------------------


@pytest.mark.parametrize(
    "text, states",
    [
        ("beslut:ja", {"beslut:ja"}),
        ("stoppad:*", bs.STOPPED),
        ("beredning|beslut:*", {"beredning"} | bs.DECIDED),
        ("*", bs.AFTER_VOTE),
    ],
)
def test_parse_states(text, states):
    assert bs.parse_states(text) == frozenset(states)


def test_parse_states_refuses_an_unknown_state():
    with pytest.raises(ValueError):
        bs.parse_states("beslut:kanske")


@pytest.mark.parametrize(
    "states, reading",
    [
        ({"beslut:ja"}, "Beviljat"),
        ({"beslut:delvis"}, "Beviljat delvis"),
        ({"beslut:nej"}, "Avslag"),
        ({"beredning"}, "Under beredning"),
        ({"stoppad:röster"}, "Stoppat: för få röster"),
        ({"stoppad:avvisat"}, "Stoppat: avvisat"),
        ({"stoppad:fel_kanal"}, "Stoppat: fel kanal"),
        (bs.STOPPED, "Stoppat, okänt varför"),
        (bs.DECIDED, "Beslutat, okänt utfall"),
        ({"beredning"} | bs.DECIDED, "Vidare, okänt om avgjort"),
        (bs.AFTER_VOTE, "Okänt"),
        ({"beslut:delvis", "beslut:nej"}, "Okänt"),
    ],
)
def test_reading_names_the_states_an_etikett_leaves_open(states, reading):
    assert bs.reading(frozenset(states)) == reading


# --- the votes against the Tröskel --------------------------------------------


@pytest.mark.parametrize(
    "votes, threshold, reached",
    [
        (30, 25, bs.REACHED),
        (25, 25, bs.REACHED),
        (24, 25, bs.NOT_REACHED),
        (0, 25, bs.NOT_REACHED),
        (None, 25, bs.UNKNOWN),
        (30, None, bs.UNKNOWN),
        (30, 0, bs.UNKNOWN),
    ],
)
def test_reached(votes, threshold, reached):
    assert bs.reached(votes, threshold) == reached


def test_below_the_troskel_a_forslag_that_may_have_stopped_for_votes_did():
    assert bs.narrow_by_votes(bs.AFTER_VOTE, 3, 25) == {"stoppad:röster"}


def test_at_the_troskel_it_did_not_stop_for_votes():
    assert "stoppad:röster" not in bs.narrow_by_votes(bs.AFTER_VOTE, 25, 25)


def test_zero_votes_narrow_nothing():
    # An avvisat Förslag is stopped before anyone votes.
    assert bs.narrow_by_votes(bs.AFTER_VOTE, 0, 25) == bs.AFTER_VOTE


def test_where_the_votes_and_the_etikett_disagree_the_etikett_stands():
    assert bs.narrow_by_votes(frozenset({"stoppad:röster"}), 90, 25) == {"stoppad:röster"}


# --- the outcome group a Förslag is counted in ---------------------------------


@pytest.mark.parametrize(
    "states, has_label, group",
    [
        ({"stoppad:röster"}, True, "Stoppat före beslut"),
        (bs.STOPPED, True, "Stoppat före beslut"),
        ({"beslut:ja"}, True, "Beviljat"),
        ({"beslut:delvis"}, True, "Beviljat delvis"),
        ({"beslut:nej"}, True, "Avslag"),
        ({"beredning"}, True, "Under beredning"),
        ({"beredning"} | bs.DECIDED, True, "Vidare, okänt om avgjort"),
        (bs.DECIDED, True, "Beslutat, okänt utfall"),
        (bs.AFTER_VOTE, False, "Ingen etikett"),
        ({"stoppad:röster"}, False, "Stoppat före beslut"),
        (bs.AFTER_VOTE, True, "Övrigt oklart"),
    ],
)
def test_outcome_group(states, has_label, group):
    assert bs.OUTCOME_GROUPS[bs.outcome_group(frozenset(states), has_label)] == group


# --- the whole build -----------------------------------------------------------


READINGS = """label,possible_states,note,reviewed
Avslag,beslut:nej,,ja
Arkiverat,*,Arkivnamn,ja
Utreds,beredning,,ja
"""

GRADES_HEADER = "key,area,keywords,cost,time,authority\n"


def _build(tmp_path, kommuner, forslag_by_kommun, grades="", merges=None, readings=READINGS):
    data = tmp_path / "data"
    write_kommuner(kommuner, data / "kommuner.json")
    for kommun_id, forslag in forslag_by_kommun.items():
        write_forslag(kommun_id, forslag, data / "forslag")
    (data / "galler.json").write_text(
        json.dumps([{"label": "Bygga och bo"}, {"label": "Trafik och kommunikationer"}]),
        encoding="utf-8",
    )
    readings_path = tmp_path / "label-states.csv"
    readings_path.write_text(readings, encoding="utf-8")
    grades_path = tmp_path / "grades.csv"
    grades_path.write_text(GRADES_HEADER + grades, encoding="utf-8")
    merges_path = tmp_path / "keyword-merges.csv"
    merges_path.write_text(
        "keyword,count,merged_into,reviewed\n" + (merges or ""), encoding="utf-8"
    )
    site = tmp_path / "site"
    bs.build(
        kommuner_path=data / "kommuner.json",
        forslag_dir=data / "forslag",
        galler_path=data / "galler.json",
        readings_path=readings_path,
        grades_path=grades_path,
        merges_path=merges_path,
        site_dir=site,
        kontakt_path=tmp_path / "kommun-kontakt.json",
    )
    return json.loads((site / "stats.json").read_bytes().decode("utf-8"))


def _kommun(kommun_id, name, votes=25):
    return {"id": kommun_id, "name": name, "provider": "standard",
            "troskel": {"kind": "verifierad", "votes": votes}}


def _forslag(fid, etikett=None, votes=10, voting_open=False):
    return {"id": fid, "etikett": etikett, "votes": votes, "voting_open": voting_open,
            "end_date": "2025-05-01"}


def test_only_forslag_whose_vote_has_closed_are_counted(tmp_path):
    built = _build(
        tmp_path,
        [_kommun("ange-2260", "Ånge")],
        {"ange-2260": [_forslag("1", "Avslag", 40), _forslag("2", None, 3, voting_open=True)]},
    )

    assert len(built["proposals"]) == 1


def test_a_proposal_row_carries_kommun_galler_grades_votes_and_outcome(tmp_path):
    built = _build(
        tmp_path,
        [_kommun("ange-2260", "Ånge")],
        {"ange-2260": [_forslag("1", "Avslag", 40)]},
        grades="ange-2260/1,Trafik och kommunikationer,rondell,under 100 tkr,1–3 år,delvis\n",
    )

    assert built["municipalities"] == ["Ånge"]
    assert built["areas"] == ["Bygga och bo", "Trafik och kommunikationer"]
    m, area, cost, time, authority, reached, group = built["proposals"][0]
    assert (m, area, cost, time, authority) == (0, 1, 0, 1, 1)
    assert reached == bs.REACHED
    assert built["outcome_groups"][group] == "Avslag"


def test_an_ungraded_forslag_has_no_galler_or_grades(tmp_path):
    built = _build(tmp_path, [_kommun("ange-2260", "Ånge")], {"ange-2260": [_forslag("1")]})

    assert built["proposals"][0][1:5] == [-1, -1, -1, -1]


def test_an_empty_etikett_below_the_troskel_counts_as_stopped(tmp_path):
    built = _build(tmp_path, [_kommun("ange-2260", "Ånge")], {"ange-2260": [_forslag("1", None, 3)]})

    assert built["outcome_groups"][built["proposals"][0][6]] == "Stoppat före beslut"


def test_every_kommun_is_listed_even_one_without_closed_forslag(tmp_path):
    built = _build(
        tmp_path,
        [_kommun("ange-2260", "Ånge"), {**_kommun("boden-2582", "Boden"), "senast_hamtad": "2026-12-10"}],
        {"ange-2260": [_forslag("1")], "boden-2582": [_forslag("2", voting_open=True)]},
    )

    assert built["municipalities"] == ["Boden", "Ånge"]
    assert built["last_fetched"] == ["2026-12-10", None]
    assert [row[0] for row in built["proposals"]] == [1]


def test_municipalities_are_listed_by_swedish_name(tmp_path):
    built = _build(
        tmp_path,
        [_kommun("ange-2260", "Ånge"), _kommun("boden-2582", "Boden"), _kommun("are-2321", "Åre")],
        {"ange-2260": [_forslag("1")], "boden-2582": [_forslag("1")], "are-2321": [_forslag("1")]},
    )

    assert built["municipalities"] == ["Boden", "Ånge", "Åre"]


def test_accepted_merges_are_applied_to_nyckelord(tmp_path):
    rows = "".join(
        f"ange-2260/{i},Bygga och bo,{'fartgräns' if i % 2 else 'hastighetsbegränsning'},"
        "under 100 tkr,under 1 år,inom\n"
        for i in range(1, 13)
    )
    built = _build(
        tmp_path,
        [_kommun("ange-2260", "Ånge")],
        {"ange-2260": [_forslag(str(i)) for i in range(1, 13)]},
        grades=rows,
        merges="fartgräns,6,hastighetsbegränsning,ja\n",
    )

    assert [k for k, _ in built["keywords"]] == ["hastighetsbegränsning"]
    assert len(built["keywords"][0][1]) == 12


def test_a_merge_not_yet_accepted_is_not_applied(tmp_path):
    rows = "".join(
        f"ange-2260/{i},Bygga och bo,fartgräns,under 100 tkr,under 1 år,inom\n" for i in range(1, 11)
    )
    built = _build(
        tmp_path,
        [_kommun("ange-2260", "Ånge")],
        {"ange-2260": [_forslag(str(i)) for i in range(1, 11)]},
        grades=rows,
        merges="fartgräns,10,hastighetsbegränsning,\n",
    )

    assert [k for k, _ in built["keywords"]] == ["fartgräns"]


def test_rare_nyckelord_are_left_out(tmp_path):
    built = _build(
        tmp_path,
        [_kommun("ange-2260", "Ånge")],
        {"ange-2260": [_forslag("1")]},
        grades="ange-2260/1,Bygga och bo,rondell,under 100 tkr,under 1 år,inom\n",
    )

    assert built["keywords"] == []


def test_each_etikett_is_listed_with_its_reading_and_note(tmp_path):
    built = _build(
        tmp_path,
        [_kommun("ange-2260", "Ånge")],
        {"ange-2260": [_forslag("1", "Arkiverat", 40), _forslag("2", "Avslag", 40)]},
    )

    assert ["Arkiverat", "Okänt", "Arkivnamn"] in built["labels"]
    assert ["Avslag", "Avslag", ""] in built["labels"]


def test_an_etikett_not_yet_read_is_kept_apart_from_the_unclear(tmp_path):
    built = _build(
        tmp_path, [_kommun("ange-2260", "Ånge")], {"ange-2260": [_forslag("1", "Nytt namn", 40)]}
    )

    assert ["Nytt namn", "Ej tolkad än", ""] in built["labels"]
    assert built["outcome_groups"][built["proposals"][0][6]] == "Ej tolkad än"
    assert "Nytt namn" not in built["quiz"]


def test_label_counts_per_kommun_for_all_and_for_those_that_reached_the_troskel(tmp_path):
    built = _build(
        tmp_path,
        [_kommun("ange-2260", "Ånge")],
        {"ange-2260": [_forslag("1", "Avslag", 40), _forslag("2", "Avslag", 3),
                       _forslag("3", None, 3)]},
    )

    names = [label[0] for label in built["labels"]]
    counts = {names[i]: n for i, n in built["label_counts"]["all"]["0"]}
    reached = {names[i]: n for i, n in built["label_counts"]["reached"]["0"]}
    assert counts == {"Avslag": 2, bs.NO_LABEL: 1}
    assert reached == {"Avslag": 1}


def test_quiz_clues_say_how_many_have_the_etikett_how_many_reached_and_the_kommun_s_other_etiketter(tmp_path):
    built = _build(
        tmp_path,
        [_kommun("ange-2260", "Ånge")],
        {"ange-2260": [_forslag("1", "Avslag", 40), _forslag("2", "Avslag", 3),
                       _forslag("3", "Utreds", 30), _forslag("4", "Arkiverat", 30)]},
    )

    clue = built["quiz"]["Avslag"][0]
    assert clue[:2] == [2, 1]
    assert sorted(clue[2]) == ["Arkiverat", "Utreds"]
    assert clue[3] == 2


def test_the_built_file_lands_beside_the_page(tmp_path):
    (tmp_path / "site").mkdir()
    (tmp_path / "site" / "index.html").write_text("<!DOCTYPE html>")

    _build(tmp_path, [_kommun("ange-2260", "Ånge")], {})

    assert (tmp_path / "site" / "index.html").exists()
    assert (tmp_path / "site" / "stats.json").exists()


# --- the contact list for "Saknas din kommun?" -----------------------------------


def test_contacts_list_every_kommun_by_swedish_name_and_mark_the_ones_on_the_page():
    contacts = [
        {"kod": "2260", "name": "Ånge", "email": "kommun@ange.se"},
        {"kod": "0114", "name": "Upplands Väsby", "email": ""},
        {"kod": "1080", "name": "Karlskrona", "email": ""},
    ]

    built = bs.build_contacts(contacts, [_kommun("ange-2260", "Ånge"), _kommun("motala-583", "Motala")])

    assert built == [["Karlskrona", "", 0], ["Upplands Väsby", "", 0], ["Ånge", "kommun@ange.se", 1]]


def test_the_contact_list_lands_beside_the_page(tmp_path):
    (tmp_path / "kommun-kontakt.json").write_text(
        json.dumps([{"kod": "2260", "name": "Ånge", "email": "kommun@ange.se"}]), encoding="utf-8"
    )
    _build(tmp_path, [_kommun("ange-2260", "Ånge")], {"ange-2260": []})

    assert json.loads((tmp_path / "site" / "kontakt.json").read_text(encoding="utf-8")) == [["Ånge", "kommun@ange.se", 1]]
