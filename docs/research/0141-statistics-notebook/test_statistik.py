import json
from datetime import date

import pandas as pd
import pytest

import statistik


def write_repo(tmp_path, kommuner, forslag_by_kommun):
    (tmp_path / "data" / "forslag").mkdir(parents=True)
    (tmp_path / "data" / "kommuner.json").write_text(json.dumps(kommuner), encoding="utf-8")
    for kommun_id, forslag in forslag_by_kommun.items():
        path = tmp_path / "data" / "forslag" / f"{kommun_id}.json"
        path.write_text(json.dumps(forslag), encoding="utf-8")
    return tmp_path


def forslag(id, votes=10, end_date="2024-05-01", etikett="Avslag", voting_open=False, **extra):
    return {"id": id, "title": f"F {id}", "votes": votes, "end_date": end_date,
            "etikett": etikett, "voting_open": voting_open, **extra}


def write_readings(tmp_path, rows):
    path = tmp_path / "tillstand.csv"
    lines = ["etikett,möjliga,anteckning,granskad"]
    lines += [",".join(row) for row in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# --- loading -------------------------------------------------------------


def test_load_reads_every_kommun_with_its_troskel(tmp_path):
    repo = write_repo(tmp_path, [
        {"id": "a-1", "name": "A", "troskel": {"kind": "verifierad", "votes": 50}},
        {"id": "b-2", "name": "B"},
    ], {"a-1": [forslag("1")], "b-2": [forslag("2"), forslag("3")]})

    df = statistik.load(repo)

    assert len(df) == 3
    a = df[df.kommun_id == "a-1"].iloc[0]
    assert (a.kommun, a.troskel, a.troskel_kind) == ("A", 50, "verifierad")
    assert df[df.kommun_id == "b-2"].troskel.isna().all()


def test_load_marks_ej_langre_listad_with_its_last_seen_date(tmp_path):
    repo = write_repo(tmp_path, [{"id": "a-1", "name": "A"}], {"a-1": [
        forslag("1", ej_langre_listad={"last_seen": "2026-11-30"}),
        forslag("2"),
    ]})

    df = statistik.load(repo).set_index("id")

    assert df.loc["1", "ej_langre_listad"]
    assert df.loc["1", "last_seen"] == pd.Timestamp("2026-11-30")
    assert not df.loc["2", "ej_langre_listad"]


def test_load_gives_the_year_of_the_end_date_or_none(tmp_path):
    repo = write_repo(tmp_path, [{"id": "a-1", "name": "A"}], {"a-1": [
        forslag("1", end_date="2023-04-26"), forslag("2", end_date=None),
    ]})

    df = statistik.load(repo).set_index("id")

    assert df.loc["1", "year"] == 2023
    assert pd.isna(df.loc["2", "year"])


# --- the Tillstånd an Etikett leaves open --------------------------------


def S(*states):
    return frozenset(states)


@pytest.mark.parametrize("text, states", [
    ("beslut:nej", S("beslut:nej")),
    ("beredning|beslut:*", S("beredning", "beslut:ja", "beslut:delvis", "beslut:nej")),
    ("stoppad:*", S("stoppad:röster", "stoppad:avvisat", "stoppad:fel_kanal")),
    ("*", statistik.AFTER_VOTE),
])
def test_parse_states_expands_families_and_star(text, states):
    assert statistik.parse_states(text) == states


@pytest.mark.parametrize("text", ["kanske", "beslut:kanske", "foo:*", ""])
def test_parse_states_refuses_an_unknown_tillstand(text):
    with pytest.raises(ValueError):
        statistik.parse_states(text)


@pytest.mark.parametrize("text", ["beslut:nej", "beredning|beslut:*", "stoppad:*", "*",
                                  "stoppad:avvisat|stoppad:fel_kanal|beslut:ja"])
def test_format_states_gives_back_the_short_form(text):
    assert statistik.format_states(statistik.parse_states(text)) == text


def test_readings_read_states_note_and_review_mark(tmp_path):
    path = write_readings(tmp_path, [["Avslag", "beslut:nej", "", "ja"], ["Vidare", "beredning|beslut:*", "Säger inte", ""]])

    readings = statistik.load_readings(path)

    assert readings["Avslag"] == statistik.Reading(S("beslut:nej"), "", True)
    assert readings["Vidare"].states == S("beredning", "beslut:ja", "beslut:delvis", "beslut:nej")
    assert not readings["Vidare"].reviewed


def test_readings_refuse_an_etikett_listed_twice(tmp_path):
    path = write_readings(tmp_path, [["Avslag", "beslut:nej", "", ""], ["Avslag", "beslut:ja", "", ""]])

    with pytest.raises(ValueError, match="Avslag"):
        statistik.load_readings(path)


def test_readings_refuse_an_etikett_read_as_an_open_vote(tmp_path):
    path = write_readings(tmp_path, [["Röstning pågår", "röstning", "", ""]])

    with pytest.raises(ValueError, match="Röstning pågår"):
        statistik.load_readings(path)


def test_the_committed_table_loads():
    assert statistik.load_readings()


@pytest.mark.parametrize("etikett", [None, "", float("nan")])
def test_an_empty_etikett_is_tom(etikett):
    assert statistik.source_of(etikett, {}) == statistik.TOM


def test_an_etikett_missing_from_the_table_is_ej_i_tabellen():
    assert statistik.source_of("Något nytt", {}) == statistik.EJ_I_TABELLEN


READINGS = {"Avslag": statistik.Reading(S("beslut:nej"), "", False)}


def test_an_open_vote_is_rostning_and_an_unread_etikett_leaves_everything_after_it():
    assert statistik.states_of(None, True, READINGS) == S("röstning")
    assert statistik.states_of(None, False, READINGS) == statistik.AFTER_VOTE
    assert statistik.states_of("Något nytt", False, READINGS) == statistik.AFTER_VOTE


def test_an_etikett_in_the_table_narrows_the_states():
    assert statistik.states_of("Avslag", False, READINGS) == S("beslut:nej")


def test_an_open_vote_with_an_after_vote_etikett_is_a_contradiction():
    assert statistik.states_of("Avslag", True, READINGS) == frozenset()


def test_reviewed_only_when_every_etikett_in_use_is():
    readings = {"Avslag": statistik.Reading(S("beslut:nej"), "", True),
                "Beslut": statistik.Reading(statistik.BESLUT, "", False)}

    assert statistik.is_reviewed(readings, ["Avslag", None, "", float("nan")])
    assert not statistik.is_reviewed(readings, ["Avslag", "Beslut"])
    assert not statistik.is_reviewed(readings, ["Avslag", "Något nytt"])


P = statistik.parse_states


@pytest.mark.parametrize("text, status, utfall, skal", [
    ("beslut:ja", "avslutad", "ja", ""),
    ("beslut:delvis|beslut:nej", "avslutad", "beslutat, okänt utfall", ""),
    ("beslut:*", "avslutad", "beslutat, okänt utfall", ""),
    ("beredning", "under beredning", "ej beslutat", ""),
    ("beredning|beslut:*", "okänd", "okänt", ""),
    ("stoppad:röster", "avslutad", "ej beslutat", "för få röster"),
    ("stoppad:fel_kanal", "avslutad", "ej beslutat", "fel kanal"),
    ("stoppad:*", "avslutad", "ej beslutat", "okänt skäl"),
    ("stoppad:*|beslut:*", "avslutad", "okänt", ""),
    ("*", "okänd", "okänt", ""),
])
def test_status_utfall_and_skal_are_read_off_the_states(text, status, utfall, skal):
    states = P(text)
    assert (statistik.status(states), statistik.utfall(states), statistik.skal(states)) == (status, utfall, skal)


def test_an_open_vote_is_rostning_pagar_and_not_decided():
    assert statistik.status(S("röstning")) == "röstning pågår"
    assert statistik.utfall(S("röstning")) == "ej beslutat"


def test_a_contradiction_is_unknown_everywhere():
    assert (statistik.status(S()), statistik.utfall(S()), statistik.skal(S())) == ("okänd", "okänt", "")


def test_bounds_count_the_sure_and_the_possible():
    states = [P("beslut:ja"), P("beslut:*"), P("beredning|beslut:*"), P("stoppad:röster"), S()]

    assert statistik.bounds(states, {"beslut:ja"}) == (1, 3)
    assert statistik.bounds(states, statistik.BESLUT) == (2, 3)
    assert statistik.bounds(states, statistik.STOPPAD) == (1, 1)


# --- the votes narrow the Etikett's reading -------------------------------


@pytest.mark.parametrize("text, votes, troskel, narrowed", [
    ("*", 12, 50.0, "stoppad:röster"),                     # an archive name below the Tröskel
    ("stoppad:*", 12, 50.0, "stoppad:röster"),             # "Ej vidare" below it
    ("stoppad:*", 0, 50.0, "stoppad:*"),                   # zero votes say nothing
    ("stoppad:*", None, 50.0, "stoppad:*"),                # unknown votes
    ("stoppad:*", 12, None, "stoppad:*"),                  # no Tröskel
    ("beredning|beslut:*", 12, 50.0, "beredning|beslut:*"),  # rules out för få röster: unchanged
    ("*", 60, 50.0, "stoppad:avvisat|stoppad:fel_kanal|beredning|beslut:*"),
    ("stoppad:*", 50, 50.0, "stoppad:avvisat|stoppad:fel_kanal"),  # reaching it counts
    ("stoppad:röster", 60, 50.0, "stoppad:röster"),        # the Etikett stands
])
def test_narrow_by_votes(text, votes, troskel, narrowed):
    assert statistik.format_states(statistik.narrow_by_votes(P(text), votes, troskel)) == narrowed


def test_narrow_by_votes_leaves_an_open_vote_alone():
    assert statistik.narrow_by_votes(S("röstning"), 12, 50.0) == S("röstning")


def test_narrow_by_votes_takes_pandas_missing_values():
    assert statistik.narrow_by_votes(P("stoppad:*"), pd.NA, 50.0) == P("stoppad:*")
    assert statistik.narrow_by_votes(P("stoppad:*"), 12, float("nan")) == P("stoppad:*")


@pytest.mark.parametrize("text, votes, troskel, conflict", [
    ("beslut:nej", 12, 50.0, "under, men inte för få röster"),
    ("beredning", 12, 50.0, "under, men inte för få röster"),
    ("beslut:nej", 0, 50.0, ""),
    ("stoppad:*", 12, 50.0, ""),
    ("röstning", 12, 50.0, ""),
    ("stoppad:röster", 60, 50.0, "nådde, men för få röster"),
    ("stoppad:*", 60, 50.0, ""),
    ("beslut:ja", 60, 50.0, ""),
])
def test_vote_conflict(text, votes, troskel, conflict):
    assert statistik.vote_conflict(P(text), votes, troskel) == conflict


def test_the_footnote_counts_both_kinds_and_the_kommuner():
    df = pd.DataFrame({"kommun_id": ["a", "a", "b", "c"],
                       "konflikt": ["nådde, men för få röster", "under, men inte för få röster",
                                    "under, men inte för få röster", ""]})

    assert statistik.vote_conflict_footnote(df) == (
        "För 3 förslag, hos 2 kommuner, säger rösterna och Etiketten emot varandra: "
        "1 nådde Tröskeln men har en Etikett som säger för få röster och "
        "2 låg under Tröskeln men har en Etikett som säger att de gick vidare, fick ett beslut eller avvisades. "
        "Där räknar vi med det Etiketten säger.")


def test_the_footnote_names_only_the_kind_there_is_and_one_kommun():
    df = pd.DataFrame({"kommun_id": ["a"], "konflikt": ["nådde, men för få röster"]})

    assert statistik.vote_conflict_footnote(df) == (
        "För 1 förslag, hos 1 kommun, säger rösterna och Etiketten emot varandra: "
        "1 nådde Tröskeln men har en Etikett som säger för få röster. "
        "Där räknar vi med det Etiketten säger.")


def test_no_footnote_when_nothing_disagrees():
    assert statistik.vote_conflict_footnote(pd.DataFrame({"kommun_id": ["a"], "konflikt": [""]})) == ""


# --- votes against the Tröskel -------------------------------------------


def frame(rows):
    return pd.DataFrame(rows)


def test_share_of_troskel_leaves_out_and_counts_forslag_without_troskel_or_votes():
    df = frame([
        {"votes": 50, "troskel": 100.0},
        {"votes": 120, "troskel": 100.0},
        {"votes": 50, "troskel": None},
        {"votes": None, "troskel": 100.0},
    ])

    shares, left_out = statistik.share_of_troskel(df)

    assert list(shares.share) == [0.5, 1.2]
    assert left_out == {"ingen Tröskel": 1, "inga röster": 1}


def test_bands_count_just_under_and_just_over_the_troskel():
    shares = pd.Series([0.79, 0.80, 0.99, 1.00, 1.24, 1.25])

    assert statistik.bands(shares) == {"80–99 %": 2, "100–124 %": 2}


# --- the funnel ----------------------------------------------------------


def test_funnel_counts_submitted_and_reached_and_ranges_decided_and_ja():
    df = frame([
        {"votes": 10, "troskel": 50.0, "voting_open": False, "möjliga": P("stoppad:röster")},
        {"votes": 60, "troskel": 50.0, "voting_open": False, "möjliga": P("beslut:ja")},
        {"votes": 60, "troskel": 50.0, "voting_open": False, "möjliga": P("beslut:nej")},
        {"votes": 60, "troskel": 50.0, "voting_open": False, "möjliga": P("beredning|beslut:*")},
        {"votes": 60, "troskel": 50.0, "voting_open": True, "möjliga": P("röstning")},
        {"votes": 60, "troskel": None, "voting_open": False, "möjliga": P("beslut:ja")},
    ])

    steps, left_out = statistik.funnel(df)

    assert steps == {"inlämnade": 4, "nådde Tröskeln": 3, "beslutade": (2, 3), "ja eller delvis": (1, 2)}
    assert left_out == {"röstning pågår": 1, "ingen Tröskel": 1, "inga röster": 0}


# --- Etiketter that may never have been updated ---------------------------


def test_stale_gives_days_since_the_vote_ended_for_closed_beredning():
    df = frame([
        {"möjliga": P("beredning"), "voting_open": False, "end_date": pd.Timestamp("2026-11-01")},
        {"möjliga": P("beredning"), "voting_open": False, "end_date": pd.NaT},
        {"möjliga": P("beredning"), "voting_open": True, "end_date": pd.Timestamp("2026-12-01")},
        {"möjliga": P("beslut:ja"), "voting_open": False, "end_date": pd.Timestamp("2020-01-01")},
        {"möjliga": P("beredning|beslut:*"), "voting_open": False, "end_date": pd.Timestamp("2026-10-02")},
        {"möjliga": P("beredning"), "voting_open": False, "end_date": pd.Timestamp("2027-01-31")},
    ])

    kept, left_out = statistik.stale(df, as_of=date(2026, 12, 1))
    maybe, _ = statistik.stale(df, as_of=date(2026, 12, 1), certain=False)

    assert list(kept["days"]) == [30]
    assert left_out == {"inget slutdatum": 1, "röstning pågår": 1, "slutdatum efter körningen": 1}
    assert list(maybe["days"]) == [60]


def test_stale_kanske_leaves_out_an_etikett_that_may_also_have_stopped():
    df = frame([
        {"möjliga": statistik.AFTER_VOTE, "voting_open": False, "end_date": pd.Timestamp("2026-10-02")},
        {"möjliga": statistik.AFTER_VOTE - {"stoppad:röster"}, "voting_open": False, "end_date": pd.Timestamp("2026-10-02")},
        {"möjliga": P("beredning|beslut:*"), "voting_open": False, "end_date": pd.Timestamp("2026-11-01")},
    ])

    maybe, _ = statistik.stale(df, as_of=date(2026, 12, 1), certain=False)

    assert list(maybe["days"]) == [30]
