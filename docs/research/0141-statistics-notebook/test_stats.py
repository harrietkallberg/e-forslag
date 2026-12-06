import json
from datetime import date

import pandas as pd
import pytest

import stats


def write_repo(tmp_path, municipalities, proposals_by_municipality):
    (tmp_path / "data" / "forslag").mkdir(parents=True)
    (tmp_path / "data" / "kommuner.json").write_text(json.dumps(municipalities), encoding="utf-8")
    for municipality_id, proposals in proposals_by_municipality.items():
        path = tmp_path / "data" / "forslag" / f"{municipality_id}.json"
        path.write_text(json.dumps(proposals), encoding="utf-8")
    return tmp_path


def proposal(id, votes=10, end_date="2024-05-01", label="Avslag", voting_open=False, **extra):
    """One stored Förslag, in the data/ format (its keys stay Swedish)."""
    return {"id": id, "title": f"F {id}", "votes": votes, "end_date": end_date,
            "etikett": label, "voting_open": voting_open, **extra}


def write_readings(tmp_path, rows):
    path = tmp_path / "label-states.csv"
    lines = ["label,possible_states,note,reviewed"]
    lines += [",".join(row) for row in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# --- loading -------------------------------------------------------------


def test_load_reads_every_municipality_with_its_threshold(tmp_path):
    repo = write_repo(tmp_path, [
        {"id": "a-1", "name": "A", "troskel": {"kind": "verifierad", "votes": 50}},
        {"id": "b-2", "name": "B"},
    ], {"a-1": [proposal("1")], "b-2": [proposal("2"), proposal("3")]})

    df = stats.load(repo)

    assert len(df) == 3
    a = df[df.municipality_id == "a-1"].iloc[0]
    assert (a.municipality, a.threshold, a.threshold_kind) == ("A", 50, "verifierad")
    assert df[df.municipality_id == "b-2"].threshold.isna().all()


def test_load_marks_no_longer_listed_with_its_last_seen_date(tmp_path):
    repo = write_repo(tmp_path, [{"id": "a-1", "name": "A"}], {"a-1": [
        proposal("1", ej_langre_listad={"last_seen": "2026-11-30"}),
        proposal("2"),
    ]})

    df = stats.load(repo).set_index("id")

    assert df.loc["1", "no_longer_listed"]
    assert df.loc["1", "last_seen"] == pd.Timestamp("2026-11-30")
    assert not df.loc["2", "no_longer_listed"]


def test_load_gives_the_year_of_the_end_date_or_none(tmp_path):
    repo = write_repo(tmp_path, [{"id": "a-1", "name": "A"}], {"a-1": [
        proposal("1", end_date="2023-04-26"), proposal("2", end_date=None),
    ]})

    df = stats.load(repo).set_index("id")

    assert df.loc["1", "year"] == 2023
    assert pd.isna(df.loc["2", "year"])


# --- the Tillstånd an Etikett leaves open --------------------------------


def S(*states):
    return frozenset(states)


@pytest.mark.parametrize("text, states", [
    ("beslut:nej", S("beslut:nej")),
    ("beredning|beslut:*", S("beredning", "beslut:ja", "beslut:delvis", "beslut:nej")),
    ("stoppad:*", S("stoppad:röster", "stoppad:avvisat", "stoppad:fel_kanal")),
    ("*", stats.AFTER_VOTE),
])
def test_parse_states_expands_families_and_star(text, states):
    assert stats.parse_states(text) == states


@pytest.mark.parametrize("text", ["kanske", "beslut:kanske", "foo:*", ""])
def test_parse_states_refuses_an_unknown_state(text):
    with pytest.raises(ValueError):
        stats.parse_states(text)


@pytest.mark.parametrize("text", ["beslut:nej", "beredning|beslut:*", "stoppad:*", "*",
                                  "stoppad:avvisat|stoppad:fel_kanal|beslut:ja"])
def test_format_states_gives_back_the_short_form(text):
    assert stats.format_states(stats.parse_states(text)) == text


def test_readings_read_states_note_and_review_mark(tmp_path):
    path = write_readings(tmp_path, [["Avslag", "beslut:nej", "", "ja"], ["Vidare", "beredning|beslut:*", "Säger inte", ""]])

    readings = stats.load_readings(path)

    assert readings["Avslag"] == stats.Reading(S("beslut:nej"), "", True)
    assert readings["Vidare"].states == S("beredning", "beslut:ja", "beslut:delvis", "beslut:nej")
    assert not readings["Vidare"].reviewed


def test_readings_refuse_a_label_listed_twice(tmp_path):
    path = write_readings(tmp_path, [["Avslag", "beslut:nej", "", ""], ["Avslag", "beslut:ja", "", ""]])

    with pytest.raises(ValueError, match="Avslag"):
        stats.load_readings(path)


def test_readings_refuse_a_label_read_as_an_open_vote(tmp_path):
    path = write_readings(tmp_path, [["Röstning pågår", "röstning", "", ""]])

    with pytest.raises(ValueError, match="Röstning pågår"):
        stats.load_readings(path)


def test_the_committed_table_loads():
    assert stats.load_readings()


@pytest.mark.parametrize("label", [None, "", float("nan")])
def test_an_empty_label_is_tom(label):
    assert stats.label_source(label, {}) == stats.EMPTY


def test_a_label_missing_from_the_table_is_not_in_table():
    assert stats.label_source("Något nytt", {}) == stats.NOT_IN_TABLE


READINGS = {"Avslag": stats.Reading(S("beslut:nej"), "", False)}


def test_an_open_vote_is_rostning_and_an_unread_label_leaves_everything_after_it():
    assert stats.label_states(None, True, READINGS) == S("röstning")
    assert stats.label_states(None, False, READINGS) == stats.AFTER_VOTE
    assert stats.label_states("Något nytt", False, READINGS) == stats.AFTER_VOTE


def test_a_label_in_the_table_narrows_the_states():
    assert stats.label_states("Avslag", False, READINGS) == S("beslut:nej")


def test_an_open_vote_with_an_after_vote_label_is_a_contradiction():
    assert stats.label_states("Avslag", True, READINGS) == frozenset()


def test_reviewed_only_when_every_label_in_use_is():
    readings = {"Avslag": stats.Reading(S("beslut:nej"), "", True),
                "Beslut": stats.Reading(stats.DECIDED, "", False)}

    assert stats.is_reviewed(readings, ["Avslag", None, "", float("nan")])
    assert not stats.is_reviewed(readings, ["Avslag", "Beslut"])
    assert not stats.is_reviewed(readings, ["Avslag", "Något nytt"])


P = stats.parse_states


@pytest.mark.parametrize("text, stage, outcome, reason", [
    ("beslut:ja", "klart", "ja", ""),
    ("beslut:delvis|beslut:nej", "klart", "beslutat, okänt utfall", ""),
    ("beslut:*", "klart", "beslutat, okänt utfall", ""),
    ("beredning", "pågår", "ej beslutat", ""),
    ("beredning|beslut:*", "okänt", "okänt", ""),
    ("stoppad:röster", "klart", "ej beslutat", "för få röster"),
    ("stoppad:fel_kanal", "klart", "ej beslutat", "fel kanal"),
    ("stoppad:*", "klart", "ej beslutat", "okänt skäl"),
    ("stoppad:*|beslut:*", "klart", "okänt", ""),
    ("*", "okänt", "okänt", ""),
])
def test_stage_outcome_and_reason_are_read_off_the_states(text, stage, outcome, reason):
    states = P(text)
    assert (stats.stage(states), stats.outcome(states), stats.reason(states)) == (stage, outcome, reason)


def test_an_aktiv_proposal_is_under_way_and_not_decided():
    assert stats.stage(S("röstning")) == "pågår"
    assert stats.outcome(S("röstning")) == "ej beslutat"


def test_feed_is_aktiv_while_open_for_votes():
    assert (stats.feed(True), stats.feed(False)) == ("aktiv", "arkiverad")


def test_a_contradiction_is_unknown_everywhere():
    assert (stats.stage(S()), stats.outcome(S()), stats.reason(S())) == ("okänt", "okänt", "")


def test_bounds_count_the_sure_and_the_possible():
    states = [P("beslut:ja"), P("beslut:*"), P("beredning|beslut:*"), P("stoppad:röster"), S()]

    assert stats.bounds(states, {"beslut:ja"}) == (1, 3)
    assert stats.bounds(states, stats.DECIDED) == (2, 3)
    assert stats.bounds(states, stats.STOPPED) == (1, 1)


# --- the votes narrow the Etikett's reading -------------------------------


@pytest.mark.parametrize("text, votes, threshold, narrowed", [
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
def test_narrow_by_votes(text, votes, threshold, narrowed):
    assert stats.format_states(stats.narrow_by_votes(P(text), votes, threshold)) == narrowed


def test_narrow_by_votes_leaves_an_open_vote_alone():
    assert stats.narrow_by_votes(S("röstning"), 12, 50.0) == S("röstning")


def test_narrow_by_votes_takes_pandas_missing_values():
    assert stats.narrow_by_votes(P("stoppad:*"), pd.NA, 50.0) == P("stoppad:*")
    assert stats.narrow_by_votes(P("stoppad:*"), 12, float("nan")) == P("stoppad:*")


@pytest.mark.parametrize("text, votes, threshold, conflict", [
    ("beslut:nej", 12, 50.0, "under, men inte för få röster"),
    ("beredning", 12, 50.0, "under, men inte för få röster"),
    ("beslut:nej", 0, 50.0, ""),
    ("stoppad:*", 12, 50.0, ""),
    ("röstning", 12, 50.0, ""),
    ("stoppad:röster", 60, 50.0, "nådde, men för få röster"),
    ("stoppad:*", 60, 50.0, ""),
    ("beslut:ja", 60, 50.0, ""),
])
def test_vote_conflict(text, votes, threshold, conflict):
    assert stats.vote_conflict(P(text), votes, threshold) == conflict


def test_the_footnote_counts_both_kinds_and_the_municipalities():
    df = pd.DataFrame({"municipality_id": ["a", "a", "b", "c"],
                       "vote_conflict": ["nådde, men för få röster", "under, men inte för få röster",
                                    "under, men inte för få röster", ""]})

    assert stats.vote_conflict_footnote(df) == (
        "För 3 förslag, hos 2 kommuner, säger rösterna och Etiketten emot varandra: "
        "1 nådde Tröskeln men har en Etikett som säger för få röster och "
        "2 låg under Tröskeln men har en Etikett som säger att de gick vidare, fick ett beslut eller avvisades. "
        "Där räknar vi med det Etiketten säger.")


def test_the_footnote_names_only_the_kind_there_is_and_one_municipality():
    df = pd.DataFrame({"municipality_id": ["a"], "vote_conflict": ["nådde, men för få röster"]})

    assert stats.vote_conflict_footnote(df) == (
        "För 1 förslag, hos 1 kommun, säger rösterna och Etiketten emot varandra: "
        "1 nådde Tröskeln men har en Etikett som säger för få röster. "
        "Där räknar vi med det Etiketten säger.")


def test_no_footnote_when_nothing_disagrees():
    assert stats.vote_conflict_footnote(pd.DataFrame({"municipality_id": ["a"], "vote_conflict": [""]})) == ""


# --- votes against the threshold -------------------------------------------


def frame(rows):
    return pd.DataFrame(rows)


def test_share_of_threshold_leaves_out_and_counts_proposals_without_threshold_or_votes():
    df = frame([
        {"votes": 50, "threshold": 100.0},
        {"votes": 120, "threshold": 100.0},
        {"votes": 50, "threshold": None},
        {"votes": None, "threshold": 100.0},
    ])

    shares, left_out = stats.share_of_threshold(df)

    assert list(shares.share) == [0.5, 1.2]
    assert left_out == {"no threshold": 1, "no votes": 1}


def test_bands_count_just_under_and_just_over_the_threshold():
    shares = pd.Series([0.79, 0.80, 0.99, 1.00, 1.24, 1.25])

    assert stats.bands(shares) == {"80–99 %": 2, "100–124 %": 2}


# --- the funnel ----------------------------------------------------------


def test_funnel_counts_submitted_and_reached_and_ranges_decided_and_ja():
    df = frame([
        {"votes": 10, "threshold": 50.0, "voting_open": False, "possible_states": P("stoppad:röster")},
        {"votes": 60, "threshold": 50.0, "voting_open": False, "possible_states": P("beslut:ja")},
        {"votes": 60, "threshold": 50.0, "voting_open": False, "possible_states": P("beslut:nej")},
        {"votes": 60, "threshold": 50.0, "voting_open": False, "possible_states": P("beredning|beslut:*")},
        {"votes": 60, "threshold": 50.0, "voting_open": True, "possible_states": P("röstning")},
        {"votes": 60, "threshold": None, "voting_open": False, "possible_states": P("beslut:ja")},
    ])

    steps, left_out = stats.funnel(df)

    assert steps == {"submitted": 4, "reached_threshold": 3, "decided": (2, 3), "yes_or_partly": (1, 2)}
    assert left_out == {"active": 1, "no threshold": 1, "no votes": 0}


# --- Etiketter that may never have been updated ---------------------------


def test_stale_gives_days_since_the_vote_ended_for_closed_beredning():
    df = frame([
        {"possible_states": P("beredning"), "voting_open": False, "end_date": pd.Timestamp("2026-11-01")},
        {"possible_states": P("beredning"), "voting_open": False, "end_date": pd.NaT},
        {"possible_states": P("beredning"), "voting_open": True, "end_date": pd.Timestamp("2026-12-01")},
        {"possible_states": P("beslut:ja"), "voting_open": False, "end_date": pd.Timestamp("2020-01-01")},
        {"possible_states": P("beredning|beslut:*"), "voting_open": False, "end_date": pd.Timestamp("2026-10-02")},
        {"possible_states": P("beredning"), "voting_open": False, "end_date": pd.Timestamp("2027-01-31")},
    ])

    kept, left_out = stats.stale(df, as_of=date(2026, 12, 1))
    maybe, _ = stats.stale(df, as_of=date(2026, 12, 1), certain=False)

    assert list(kept["days"]) == [30]
    assert left_out == {"no end date": 1, "active": 1, "end date after the run": 1}
    assert list(maybe["days"]) == [60]


def test_stale_uncertain_leaves_out_a_label_that_may_also_have_stopped():
    df = frame([
        {"possible_states": stats.AFTER_VOTE, "voting_open": False, "end_date": pd.Timestamp("2026-10-02")},
        {"possible_states": stats.AFTER_VOTE - {"stoppad:röster"}, "voting_open": False, "end_date": pd.Timestamp("2026-10-02")},
        {"possible_states": P("beredning|beslut:*"), "voting_open": False, "end_date": pd.Timestamp("2026-11-01")},
    ])

    maybe, _ = stats.stale(df, as_of=date(2026, 12, 1), certain=False)

    assert list(maybe["days"]) == [30]
