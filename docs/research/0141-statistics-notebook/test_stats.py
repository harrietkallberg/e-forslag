import importlib.util
import itertools
import json
import sys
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


def test_load_gives_ostersund_its_earlier_threshold_before_2026(tmp_path):
    repo = write_repo(tmp_path, [
        {"id": "ostersund-2380", "name": "Östersund", "troskel": {"kind": "verifierad", "votes": 65}},
    ], {"ostersund-2380": [proposal("old", end_date="2025-12-31"), proposal("new", end_date="2026-01-01"),
                           proposal("none", end_date=None)]})

    df = stats.load(repo).set_index("id")

    assert df.loc["old", "threshold"] == 25
    assert df.loc["new", "threshold"] == 65
    assert df.loc["none", "threshold"] == 65
    assert (df["threshold_kind"] == "verifierad").all()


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
    ("stoppad:avvisat", 2, 50.0, ""),            # stopped before the vote: low votes are expected
    ("stoppad:avvisat|beslut:nej", 2, 50.0, ""),  # may have been avvisat
    ("röstning", 12, 50.0, ""),
    ("beslut:nej", 12, 0.0, ""),                 # a Tröskel of zero says nothing
    ("stoppad:röster", 60, 50.0, "nådde, men för få röster"),
    ("stoppad:*", 60, 50.0, ""),
    ("beslut:ja", 60, 50.0, ""),
])
def test_vote_conflict(text, votes, threshold, conflict):
    assert stats.vote_conflict(P(text), votes, threshold) == conflict


def test_the_footnote_counts_both_kinds_and_the_municipalities():
    df = pd.DataFrame({"municipality_id": ["a", "a", "b", "c"],
                       "threshold_kind": ["uppskattad", "verifierad", "verifierad", "verifierad"],
                       "vote_conflict": ["nådde, men för få röster", "under, men inte för få röster",
                                    "under, men inte för få röster", ""]})

    assert stats.vote_conflict_footnote(df) == (
        "För 3 förslag, hos 2 kommuner, säger rösterna och Etiketten emot varandra: "
        "1 nådde Tröskeln men har en Etikett som säger för få röster och "
        "2 låg under Tröskeln men har en Etikett som säger att de gick vidare eller fick ett beslut. "
        "1 av dem gäller en uppskattad Tröskel. Där räknar vi med det Etiketten säger.")


def test_the_footnote_names_only_the_kind_there_is_and_one_municipality():
    df = pd.DataFrame({"municipality_id": ["a"], "threshold_kind": ["verifierad"],
                       "vote_conflict": ["nådde, men för få röster"]})

    assert stats.vote_conflict_footnote(df) == (
        "För 1 förslag, hos 1 kommun, säger rösterna och Etiketten emot varandra: "
        "1 nådde Tröskeln men har en Etikett som säger för få röster. "
        "Alla gäller en verifierad Tröskel. Där räknar vi med det Etiketten säger.")


def test_the_footnote_names_the_municipalities_with_most_of_the_conflicts():
    below = "under, men inte för få röster"
    df = pd.DataFrame({"municipality_id": ["a"] * 6 + ["b"] * 3 + ["c"],
                       "municipality": ["Östersund"] * 6 + ["Västervik"] * 3 + ["Nybro"],
                       "threshold_kind": ["verifierad"] * 10, "vote_conflict": [below] * 10})

    assert "6 av dem hos Östersund och 3 hos Västervik. " in stats.vote_conflict_footnote(df)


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
        {"votes": 5, "threshold": 0.0},
    ])

    shares, left_out = stats.share_of_threshold(df)

    assert list(shares.share) == [0.5, 1.2]
    assert left_out == {"no threshold": 2, "no votes": 1}


def test_bands_count_just_under_and_just_over_the_threshold():
    shares = pd.Series([0.79, 0.80, 0.99, 1.00, 1.24, 1.25])

    assert stats.bands(shares) == {"80–99 %": 2, "100–124 %": 2}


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

    assert list(kept["days"]) == [30]
    assert left_out == {"no end date": 1, "active": 1, "end date after the run": 1}


# --- the three Etikett tables ----------------------------------------------


def closed_frame(rows):
    """Arkiverade proposals: (municipality, label, label_states, possible_states)."""
    return pd.DataFrame([
        {"id": str(i), "municipality_id": m.lower(), "municipality": m, "label": label,
         "voting_open": False, "label_states": P(ls), "possible_states": P(ps),
         "end_date": pd.Timestamp("2025-06-01")}
        for i, (m, label, ls, ps) in enumerate(rows)
    ])


READINGS = {
    "Avslag": stats.Reading(P("beslut:nej"), "", True),
    "Vidare": stats.Reading(P("beredning|beslut:*"), "Säger inte om det är avgjort", False),
    "Utreds": stats.Reading(P("beredning"), "", False),
}


@pytest.mark.parametrize("text, level", [
    ("beslut:nej", "fullt"), ("beredning", "fullt"), ("stoppad:röster", "fullt"),
    ("stoppad:*", "delvis"),             # done, Skäl unknown
    ("beslut:*", "delvis"),              # decided, Utfall unknown
    ("beredning|beslut:*", "otillräckligt"),  # not even whether it is done
    ("*", "otillräckligt"),
])
def test_certainty_is_one_state_or_a_known_lage(text, level):
    assert stats.certainty(P(text)) == level


def test_the_label_table_has_one_row_per_text_with_our_reading():
    df = closed_frame([
        ("A", "Avslag", "beslut:nej", "beslut:nej"),
        ("B", "Avslag", "beslut:nej", "beslut:nej"),
        ("A", "Vidare", "beredning|beslut:*", "beredning|beslut:*"),
        ("A", None, "*", "stoppad:röster"),
        ("A", "Okänd text", "*", "*"),
    ]).assign(voting_open=[False, False, False, False, False])
    df.loc[len(df)] = {**df.iloc[0].to_dict(), "id": "open", "voting_open": True, "label": "Utreds"}

    table = stats.label_table(df, READINGS)

    assert list(table.index) == ["Avslag", stats.NO_LABEL, "Okänd text", "Vidare"]
    assert table.loc["Avslag", ["proposals", "municipalities", "used_by", "certainty"]].tolist() == [
        2, 2, "A, B", "fullt"]
    assert table.loc["Vidare", ["possible_states", "stage", "outcome", "certainty", "reviewed"]].tolist() == [
        "beredning|beslut:*", "okänt", "okänt", "otillräckligt", ""]
    assert table.loc[stats.NO_LABEL, "possible_states"] == "*"
    assert table.loc["Okänd text", "possible_states"] == "ej i tabellen"


def certainty_frame():
    df = closed_frame([
        ("A", "Avslag", "beslut:nej", "beslut:nej"),
        ("A", None, "*", "stoppad:röster"),
        ("B", "Vidare", "beredning|beslut:*", "beredning|beslut:*"),
        ("B", "Beslut", "beslut:*", "beslut:*"),
        ("B", "Avslag", "beslut:nej", "beslut:nej"),
    ])
    df.loc[len(df)] = {**df.iloc[0].to_dict(), "id": "open", "voting_open": True, "possible_states": P("röstning")}
    return df


def test_certainty_counts_every_proposal_today():
    assert stats.certainty_counts(certainty_frame()).to_dict() == {
        "aktiv": 1, "fullt": 3, "delvis": 1, "otillräckligt": 1}


def test_certainty_per_municipality_best_mapped_first():
    table = stats.certainty_by_municipality(certainty_frame())

    assert list(table.index) == ["A", "B"]
    assert table.loc["A", ["proposals", "labels", "fullt", "mapped"]].tolist() == [2, 2, 1.0, 1.0]
    assert table.loc["B", "otillräckligt"] == pytest.approx(1 / 3)
    assert table.loc["B", "mapped"] == pytest.approx(2 / 3)


def test_the_certainty_footnote():
    assert stats.certainty_footnote(certainty_frame(), min_n=1) == (
        "Av 6 förslag i dag är 1 öppna för röstning. Av de 5 arkiverade kan vi kartlägga 3 helt (60 %) "
        "och 1 delvis (20 %: vi vet om förslaget är klart, men inte allt). För 1 (20 %) säger Etiketten "
        "inte ens det. Det beror på kommunens sätt att skriva: bland kommuner med minst 1 förslag går "
        "andelen helt eller delvis kartlagda från 67 % i B till 100 % i 1 av dem. 1 av 3 Etikett-texter "
        "används av mer än en kommun ('Avslag' av 2), och ingenting i datan säger om samma text betyder "
        "samma sak hos dem.")


def test_drift_ranges_each_state_and_names_the_labels_that_make_the_gap():
    df = closed_frame([
        ("A", "Avslag", "beslut:nej", "beslut:nej"),
        ("A", "Vidare", "beredning|beslut:*", "beredning|beslut:*"),
        ("A", "Vidare", "beredning|beslut:*", "beredning|beslut:*"),
        ("B", None, "*", "stoppad:röster"),
    ])

    table = stats.drift(df)

    assert table.loc["beslut: nej", ["at_least", "at_most", "label_only", "most_of_the_gap"]].tolist() == [
        1, 3, "1–4", "Vidare (2)"]
    assert table.loc["stoppad: för få röster", ["at_least", "at_most", "label_only"]].tolist() == [1, 1, "0–1"]


@pytest.mark.parametrize("text, best, worst", [
    ("beredning|beslut:*", "beslut:ja", "beslut:nej"),
    ("*", "beslut:ja", "stoppad:röster"),
    ("stoppad:*", "stoppad:avvisat", "stoppad:röster"),
    ("beredning|beslut:nej", "beredning", "beslut:nej"),  # beredning ranks above nej
    ("beslut:nej", "beslut:nej", "beslut:nej"),
])
def test_extreme_state_picks_the_best_or_worst_the_states_allow(text, best, worst):
    assert stats.extreme_state(P(text), best=True) == best
    assert stats.extreme_state(P(text), best=False) == worst


def test_spread_follows_the_base_within_the_states_and_falls_back_to_even():
    base = pd.Series({"beslut:ja": 1.0, "beslut:nej": 3.0, "stoppad:röster": 100.0})

    assert stats.spread(P("beslut:ja|beslut:nej"), base) == {"beslut:ja": 0.25, "beslut:nej": 0.75}
    assert stats.spread(P("beredning|beslut:delvis"), base) == {"beredning": 0.5, "beslut:delvis": 0.5}


def scenario_frame():
    return closed_frame([
        ("A", "Avslag", "beslut:nej", "beslut:nej"),
        ("A", "Avslag", "beslut:nej", "beslut:nej"),
        ("G", "Bifall", "beslut:ja", "beslut:ja"),
        ("A", None, "*", "stoppad:röster"),
        ("A", "Vidare", "beredning|beslut:*", "beredning|beslut:*"),
        ("A", "Beslut", "beslut:*", "beslut:*"),
    ])


def test_every_case_sums_to_every_arkiverad_proposal():
    table = stats.scenarios(scenario_frame())

    assert list(table.index) == list(stats.CASES)
    assert table.sum(axis=1).tolist() == [6.0] * 4
    assert table.loc["känt i dag"].to_dict() == {
        "ja": 1, "delvis": 0, "nej": 2, "beredning": 0, "stoppad": 1, "oklart": 2}
    assert table.loc["så bra som möjligt", "ja"] == 3
    assert table.loc["så illa som möjligt", ["ja", "nej"]].tolist() == [1, 4]
    # base: ja 1, nej 2, röster 1; Vidare and Beslut each spread 1/3 ja, 2/3 nej
    assert table.loc["mittemellan", "ja"] == pytest.approx(1 + 2 / 3)
    assert table.loc["mittemellan", "nej"] == pytest.approx(2 + 4 / 3)


def test_the_middle_case_can_leave_a_municipality_out_of_its_base():
    without = stats.scenarios(scenario_frame(), leave_out="G")

    assert without.loc["mittemellan", "ja"] == pytest.approx(1.0)  # no ja left in the base


def test_the_scenario_footnote():
    assert stats.scenario_footnote(scenario_frame(), check="G") == (
        "Hur många av de 6 arkiverade förslagen fick ja? Säkert 1 (17 %). Om alla oklara förslag gick "
        "så illa som möjligt blir det inte fler än så; om de gick så bra som möjligt 3 (50 %). Fördelas "
        "de som de förslag där Etiketten är tydlig blir det omkring 2 (33 %), eller 1 (17 %) om G lämnas "
        "utanför den fördelningen. Mest öppet lämnar 'Beslut' (1, A), 'Vidare' (1, A). Det som står "
        "fast i alla fall: 17 % stoppades utan beslut.")


def test_every_vocabulary_bar_sums_to_every_arkiverad_proposal():
    df = closed_frame([
        ("A", "Avslag", "beslut:nej", "beslut:nej"),
        ("A", "Utreds", "beredning", "beredning"),
        ("A", None, "*", "stoppad:röster"),
        ("A", "Vidare", "beredning|beslut:*", "beredning|beslut:*"),
        ("A", "Beslut", "beslut:*", "beslut:*"),
    ])

    counts = stats.vocabulary(df)

    assert {name: int(c.sum()) for name, c in counts.items()} == {"Läge": 5, "Utfall": 5, "Skäl": 5}
    assert counts["Läge"].to_dict() == {"pågår": 1, "klart": 3, "okänt": 1}
    assert counts["Utfall"]["beslutat, okänt utfall"] == 1
    assert counts["Skäl"].to_dict()["inte säkert stoppad"] == 4


def test_the_vocabulary_footnote_says_how_long_the_pagar_ones_have_waited():
    df = closed_frame([
        ("A", "Avslag", "beslut:nej", "beslut:nej"),
        ("A", "Utreds", "beredning", "beredning"),
        ("A", None, "*", "stoppad:röster"),
        ("A", "Beslut", "beslut:*", "beslut:*"),
    ])

    assert stats.vocabulary_footnote(df, as_of=date(2026, 12, 1)) == (
        "Av 4 arkiverade förslag är 3 klara, 1 pågår och för 0 säger Etiketten inte vilket. "
        "1 stoppades utan beslut, 1 av dem för att de fick för få röster. 2 fick ett beslut, men "
        "bara för 1 säger Etiketten vilket (ja 0, delvis 0, nej 1). De som pågår har väntat länge: "
        "i median 18 månader sedan omröstningen slutade, och 1 av 1 i mer än ett år. Många av de "
        "Etiketterna har troligen aldrig uppdaterats.")


def test_the_material_footnote():
    df = pd.DataFrame({"municipality_id": ["a", "a", "a", "b"], "municipality": ["A", "A", "A", "B"],
                       "year": pd.array([2019, 2025, None, 2025], dtype="Int64")})

    assert stats.material_footnote(df) == (
        "1 av 2 kommuner har sina första förslag 2024 eller senare. A ensam har 3 av 4 förslag "
        "(75 %). En kurva per år visar mest att kommuner tillkommer, inte att fler lämnar förslag.")


def test_the_bunching_footnote_counts_each_kind():
    shares = pd.DataFrame({"threshold_kind": ["verifierad", "verifierad", "uppskattad"],
                           "share": [0.9, 1.1, 1.1]})

    assert stats.bunching_footnote(shares).startswith(
        "Fler förslag hamnar strax över Tröskeln än strax under: med verifierad Tröskel 1 på "
        "80–99 % och 1 på 100–124 %, med uppskattad Tröskel 0 på 80–99 % och 1 på 100–124 %.")


def test_the_vocabulary_footnote_says_how_many_pagar_ones_have_no_usable_end_date():
    df = closed_frame([
        ("A", "Utreds", "beredning", "beredning"),
        ("A", "Utreds", "beredning", "beredning"),
        ("A", "Utreds", "beredning", "beredning"),
    ])
    df.loc[1, "end_date"] = pd.NaT
    df.loc[2, "end_date"] = pd.Timestamp("2027-01-31")

    assert stats.vocabulary_footnote(df, as_of=date(2026, 12, 1)).endswith(
        "i median 18 månader sedan omröstningen slutade, och 1 av 1 i mer än ett år "
        "(2 saknar ett slutdatum före i dag). Många av de Etiketterna har troligen aldrig uppdaterats.")


# --- the grades from #142 ------------------------------------------------


def write_grades(tmp_path, rows, merges=None):
    path = tmp_path / "grades.csv"
    fields = ["key", "area", "short_description", "keywords", "cost", "time", "authority",
              "authority_other", "prompt"]
    with path.open("w", encoding="utf-8", newline="") as f:
        import csv
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in rows:
            w.writerow({"area": "Kultur och fritid", "short_description": "", "cost": "under 100 tkr",
                        "time": "under 1 år", "authority": "inom", "authority_other": "",
                        "prompt": "p", **row})
    merges_path = tmp_path / "keyword-merges.csv"
    if merges is not None:
        lines = ["keyword,count,merged_into,reviewed"] + [",".join(m) for m in merges]
        merges_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path, merges_path


def test_load_grades_applies_only_reviewed_merges_and_drops_repeats(tmp_path):
    grades, merges = write_grades(tmp_path, [
        {"key": "a-1/1", "keywords": "pingisbord; bordtennisbord; ridväg"},
    ], merges=[("pingisbord", "3", "bordtennisbord", "ja"), ("ridväg", "3", "ridslinga", "")])

    loaded = stats.load_grades(grades, merges)

    assert loaded.loc[0, "keywords"] == ("bordtennisbord", "ridväg")


def test_load_grades_without_a_merge_file_keeps_the_raw_words(tmp_path):
    grades, merges = write_grades(tmp_path, [{"key": "a-1/1", "keywords": "lekplats"}])

    assert stats.load_grades(grades, merges).loc[0, "keywords"] == ("lekplats",)


def test_add_grades_marks_the_proposals_the_run_has_not_reached():
    df = pd.DataFrame({"municipality_id": ["a-1", "a-1"], "id": ["1", "2"]})
    grades = pd.DataFrame({"key": ["a-1/1"], "area": ["Kultur och fritid"]})

    merged, left_out = stats.add_grades(df, grades)

    assert list(merged["graded"]) == [True, False]
    assert left_out == {"not graded yet": 1}


def test_keyword_counts_count_a_proposal_once_per_word():
    df = pd.DataFrame({"keywords": [("lekplats", "park"), ("lekplats",), None]})

    assert stats.keyword_counts(df).to_dict() == {"lekplats": 2, "park": 1}


def test_distribution_follows_the_scale_and_puts_the_largest_group_first():
    df = pd.DataFrame({"area": ["A", "B", "B"], "cost": ["över 10 Mkr", "under 100 tkr", "över 10 Mkr"]})

    table = stats.distribution(df, "area", "cost")

    assert list(table.index) == ["B", "A"]
    assert list(table.columns) == ["n", *stats.GRADE_SCALES["cost"]]
    assert table.loc["B", "under 100 tkr"] == 0.5


@pytest.mark.parametrize("text,kind", [
    ("Trafikverket", "Trafikverket"),
    ("Trafikverket och Polismyndigheten", "Trafikverket"),
    ("Västtrafik (Västra Götalandsregionen)", "Region, kollektivtrafik"),
    ("Region Gävleborg (X-trafik)", "Region, kollektivtrafik"),
    ("Länsstyrelsen i Västra Götalands län", "Länsstyrelsen"),
    ("berörda markägare", "Privat ägare, företag, förening"),
    ("Staten (riksdagen)", "Staten: riksdag, regering, myndighet"),
    ("Sjöfartsverket", "Staten: riksdag, regering, myndighet"),
    ("Försvarsmakten", "Staten: riksdag, regering, myndighet"),
    ("fastighetsägarna", "Privat ägare, företag, förening"),
    ("Svenska kyrkan", "Annan"),
    ("", ""),
    (None, ""),
])
def test_body_kind_groups_the_free_text(text, kind):
    assert stats.body_kind(text) == kind


def test_wilson_interval():
    low, high = stats.wilson(99, 100)
    assert round(low, 3) == 0.946 and round(high, 3) == 0.998
    assert stats.wilson(0, 0) != stats.wilson(0, 0)  # nan


def graded_frame(rows):
    """(municipality, votes, threshold, voting_open, area, cost, authority, keywords)"""
    return pd.DataFrame([{
        "municipality": m, "votes": v, "threshold": t, "voting_open": o, "graded": True,
        "area": a, "cost": c, "authority": au, "keywords": k, "time": "under 1 år",
        "authority_other": "",
    } for m, v, t, o, a, c, au, k in rows]).astype({"votes": "Float64", "threshold": "Float64"})


def test_threshold_population_leaves_out_active_and_unknown_and_says_so():
    df = graded_frame([
        ("A", 60, 50, False, "X", "under 100 tkr", "inom", ("a",)),
        ("A", 10, 50, False, "X", "under 100 tkr", "inom", ("a",)),
        ("A", 99, 50, True, "X", "under 100 tkr", "inom", ("a",)),
        ("A", None, 50, False, "X", "under 100 tkr", "inom", ("a",)),
        ("B", 5, None, False, "X", "under 100 tkr", "inom", ("a",)),
    ])
    df.loc[1, "graded"] = False

    pop, left_out = stats.threshold_population(df)

    assert list(pop["reached"]) == [True]
    assert left_out == {"active": 1, "no threshold": 1, "no votes": 1, "not graded yet": 1}


def test_pass_rates_follow_the_scale_and_leave_out_small_groups():
    pop = pd.DataFrame({"cost": ["över 10 Mkr", "under 100 tkr", "under 100 tkr", "1–10 Mkr"],
                        "reached": [True, True, False, True]})

    rates = stats.pass_rates(pop, "cost", min_n=1)
    assert list(rates.index) == ["under 100 tkr", "1–10 Mkr", "över 10 Mkr"]
    assert rates.loc["under 100 tkr", "rate"] == 0.5
    assert list(stats.pass_rates(pop, "cost", min_n=2).index) == ["under 100 tkr"]


def test_keyword_pass_rates_count_each_word():
    pop = pd.DataFrame({"keywords": [("lekplats", "park"), ("lekplats",)], "reached": [True, False]})

    rates = stats.keyword_pass_rates(pop, min_n=2)

    assert list(rates.index) == ["lekplats"] and rates.loc["lekplats", "rate"] == 0.5


def test_decided_keeps_only_a_known_beslut():
    df = pd.DataFrame({
        "voting_open": [False, False, False, True],
        "graded": [True, True, True, True],
        "possible_states": [frozenset({"beslut:ja"}), frozenset({"beslut:ja", "beslut:nej"}),
                            frozenset({"stoppad:röster"}), frozenset({"beslut:nej"})],
    })

    assert list(stats.decided(df)["outcome"]) == ["ja"]


def test_profile_sets_the_chosen_beside_the_rest():
    df = pd.DataFrame({"area": ["A", "A", "B", "B"], "cost": ["under 100 tkr"] * 3 + ["över 10 Mkr"],
                       "time": ["under 1 år"] * 4, "authority": ["inom"] * 4})
    chosen = pd.Series([True, True, False, False])

    table = stats.profile(df, chosen)

    assert table.loc[("Gäller", "A"), "chosen"] == 1.0
    assert table.loc[("Kostnad", "över 10 Mkr"), "rest"] == 0.5
    assert table.loc[("Kostnad", "1–10 Mkr"), "chosen"] == 0.0


def test_the_topics_footnote():
    df = pd.DataFrame({"graded": True, "area": ["A", "A", "B", "C", "D"],
                       "keywords": [("lekplats",), ("lekplats", "park"), ("park",), ("bro",), ("bro",)]})

    assert stats.topics_footnote(df) == (
        "A, B och C står för 80 % av de 5 förslagen. Inom ämnena handlar de oftast om "
        "bro (2), lekplats (2), park (2).")


def test_the_feasibility_footnote():
    df = graded_frame([
        ("A", 1, 1, False, "X", "under 100 tkr", "inom", ("a",)),
        ("A", 1, 1, False, "X", "över 10 Mkr", "delvis", ("a",)),
    ])
    df.loc[1, "authority_other"] = "Trafikverket"

    assert stats.feasibility_footnote(df) == (
        "Av 2 förslag ligger 50 % helt inom kommunens rådighet och 50 % delvis, och då är det oftast "
        "Trafikverket som också behöver vara med. 50 % bedöms kosta under 1 Mkr och 100 % gå "
        "att genomföra inom ett år. Bedömningarna är våra, inte kommunernas, och kostnaden är en "
        "uppskattning utan källa.")


def test_the_threshold_footnote():
    pop = pd.DataFrame({
        "area": ["X"] * 4 + ["Y"] * 4,
        "cost": ["under 100 tkr", "under 100 tkr", "över 10 Mkr", "över 10 Mkr"] * 2,
        "reached": [True, True, False, False, True, False, False, False],
    })

    assert stats.threshold_footnote(pop, min_n=4) == (
        "38 % av 8 förslag når röstgränsen. Av dem som bedöms kosta under 100 tkr når 75 %, av dem "
        "över 10 Mkr 0 %. Mellan ämnena går andelen från 50 % (X) till 25 % (Y), bland ämnen "
        "med minst 4 förslag.")


def test_the_decision_footnote():
    dec = pd.DataFrame({"outcome": ["ja", "nej", "delvis", "nej"],
                        "authority": ["inom", "inom", "delvis", "delvis"],
                        "cost": ["under 100 tkr", "över 10 Mkr", "1–10 Mkr", "1–10 Mkr"]})

    assert stats.decision_footnote(dec) == (
        "Av 4 förslag där Etiketten säger vilket beslut de fick blev 2 (50 %) ja eller delvis. "
        "Kommunerna sa oftare ja till det vi bedömer billigt: 100 % av förslagen under 100 tkr fick ja, "
        "0 % av dem över 10 Mkr. "
        "Ja eller delvis fick 50 % av dem helt inom kommunens rådighet och 50 % av dem där någon annan "
        "också behövs. "
        "De 1 som säkert fick ja ligger till 100 % inom kommunens rådighet, och 100 % bedöms kosta "
        "under 1 Mkr.")


# --- the statistics page: its groupings, checked against fetch/build_stats.py ------


def _build_stats():
    """fetch/build_stats.py, the page's build, imported from its own folder."""
    fetch = stats.REPO_ROOT / "fetch"
    if str(fetch) not in sys.path:
        sys.path.insert(0, str(fetch))
    spec = importlib.util.spec_from_file_location("build_stats", fetch / "build_stats.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _every_set_after_the_vote():
    states = sorted(stats.AFTER_VOTE)
    for k in range(len(states) + 1):
        for combo in itertools.combinations(states, k):
            yield frozenset(combo)


def test_page_reading_and_outcome_group_match_the_pages_build_for_every_set_of_states():
    build = _build_stats()
    assert stats.OUTCOME_GROUPS == build.OUTCOME_GROUPS
    for states in _every_set_after_the_vote():
        if states:
            assert stats.page_reading(states) == build.reading(states), states
        for has_label in (True, False):
            assert stats.outcome_group(states, has_label) == build.OUTCOME_GROUPS[
                build.outcome_group(states, has_label)], (states, has_label)


def test_reach_matches_the_pages_build():
    build = _build_stats()
    names = {build.REACHED: "nådde", build.NOT_REACHED: "under", build.UNKNOWN: "okänt"}
    for votes, threshold in [(0, 50), (49, 50), (50, 50), (51, 50), (None, 50), (10, None), (10, 0), (10, -1)]:
        assert stats.reach(votes, threshold) == names[build.reached(votes, threshold)], (votes, threshold)
    assert stats.reach(float("nan"), 50.0) == "okänt"


def test_the_page_words_match_the_pages_build():
    build = _build_stats()
    assert stats.PAGE_WORDS == build._SINGLE_READINGS


@pytest.mark.parametrize("cost, time, authority, level", [
    ("under 100 tkr", "under 1 år", "inom", "Hög"),
    ("under 100 tkr", "under 1 år", "delvis", "Kräver annan aktör"),
    ("under 100 tkr", "under 1 år", "utanför", "Låg"),
    ("100 tkr–1 Mkr", "under 1 år", "inom", "Medel"),
    ("under 100 tkr", "1–3 år", "delvis", "Medel"),
    ("över 10 Mkr", "under 1 år", "inom", "Låg"),
    ("1–10 Mkr", "över 3 år", "inom", "Låg"),
    ("över 10 Mkr", "kan inte bedömas", "inom", "Går inte att bedöma"),
    ("under 100 tkr", "under 1 år", "kan inte bedömas", "Går inte att bedöma"),
])
def test_feasibility_level_follows_the_pages_rule(cost, time, authority, level):
    assert stats.feasibility_level(cost, time, authority) == level


def page_rows(rows):
    """Arkiverade Förslag as `page_frame` returns them, with only the columns a test needs."""
    defaults = {"municipality": "A", "id": "1", "label": "x", "reading": "Avslag", "group": "Avslag",
                "reach": "nådde", "graded": True, "area": "Trafik", "keywords": (), "easy": False,
                "possible_states": frozenset({"beslut:nej"}), "voting_open": False}
    return pd.DataFrame([{**defaults, "id": str(i), **row} for i, row in enumerate(rows)])


def test_page_frame_reads_the_etikett_before_the_votes_and_groups_after_them():
    readings = {"Ej aktuell": stats.Reading(frozenset({"stoppad:röster", "beslut:nej"}), "", True)}
    df = pd.DataFrame({
        "label": ["Ej aktuell", "Ej aktuell", None, "Nytt"],
        "voting_open": [False, False, False, False],
        "possible_states": [frozenset({"stoppad:röster"}), frozenset({"beslut:nej"}),
                            stats.AFTER_VOTE, stats.AFTER_VOTE],
        "votes": [5.0, 80.0, 10.0, 10.0], "threshold": [50.0, 50.0, None, 50.0],
        "graded": [True, True, False, True],
        "cost": ["under 100 tkr", "över 10 Mkr", None, "under 100 tkr"],
        "time": ["under 1 år", "under 1 år", None, "under 1 år"],
        "authority": ["inom", "inom", None, "inom"],
    })

    page = stats.page_frame(df, readings)

    assert list(page["reading"]) == ["Okänt", "Okänt", "Ingen etikett", "Ej tolkad än"]
    assert list(page["group"]) == ["Stoppat före beslut", "Avslag", "Ingen etikett", "Ej tolkad än"]
    assert list(page["reach"]) == ["under", "nådde", "okänt", "under"]
    assert list(page["level"]) == ["Hög", "Låg", "", "Hög"]


def test_page_frame_leaves_out_open_votes():
    df = pd.DataFrame({"label": [None, None], "voting_open": [True, False],
                       "possible_states": [frozenset({"röstning"}), stats.AFTER_VOTE],
                       "votes": [1.0, 1.0], "threshold": [5.0, 5.0]})

    assert len(stats.page_frame(df, {})) == 1


def test_outcome_ring_starts_with_what_reached_the_threshold_and_leaves_out_beredning_and_unread():
    page = page_rows([
        {"group": "Beviljat"}, {"group": "Avslag"}, {"group": "Beslutat, okänt utfall"},
        {"group": "Ingen etikett"}, {"group": "Under beredning"}, {"group": "Ej tolkad än"},
        {"group": "Stoppat före beslut", "reach": "under"}, {"group": "Avslag", "reach": "okänt"},
    ])

    start = stats.outcome_ring(page)
    every = stats.outcome_ring(page, reached_only=False, with_pending=True)

    assert start.to_dict() == {"Beviljat": 1, "Beviljat delvis": 0, "Avslag": 1,
                               "Går inte att avgöra": 2, "Stoppat": 0}
    assert every.to_dict() == {"Beviljat": 1, "Beviljat delvis": 0, "Avslag": 2, "Under beredning": 1,
                               "Går inte att avgöra": 2, "Stoppat": 1}


def test_podium_ranks_by_share_among_known_reach_or_by_count():
    rows = ([{"keywords": ("bad",), "reach": "nådde"}] * 2 + [{"keywords": ("bad",), "reach": "under"}] * 2
            + [{"keywords": ("bänk",), "reach": "nådde"}] * 3 + [{"keywords": ("bänk",), "reach": "okänt"}] * 2
            + [{"keywords": ("cykel", "bad"), "reach": "under"}] * 5)
    page = page_rows(rows)

    by_rate = stats.podium(page, by_count=False, min_n=3, top=3)
    by_count = stats.podium(page, by_count=True, min_n=5, top=3)

    assert list(by_rate.index) == ["bänk", "bad", "cykel"]
    assert by_rate.loc["bad", "rate"] == pytest.approx(2 / 9)
    assert list(by_count.index) == ["bad", "bänk", "cykel"]
    assert by_count.loc["bänk", "known"] == 3


def test_easy_by_reach_compares_the_share_of_easy_proposals_on_each_side():
    rows = ([{"municipality": "A", "reach": "nådde", "easy": e} for e in (True, False, False, False)]
            + [{"municipality": "A", "reach": "under", "easy": e} for e in (True, True, False, False)]
            + [{"municipality": "B", "reach": "nådde", "easy": True}, {"municipality": "B", "reach": "okänt", "easy": True}])
    table = stats.easy_by_reach(page_rows(rows), min_n=2)

    assert table.loc["A", "reached_easy"] == 0.25
    assert table.loc["A", "stopped_easy"] == 0.5
    assert bool(table.loc["A", "more_stopped"]) and bool(table.loc["A", "shown"])
    assert not bool(table.loc["B", "shown"])


def test_label_clarity_counts_named_etiketter_and_leaves_out_none_and_unread():
    page = page_rows([
        {"label": "Avslag", "reading": "Avslag", "municipality": "A"},
        {"label": "Avslag", "reading": "Avslag", "municipality": "B"},
        {"label": "Avslutad", "reading": "Okänt", "municipality": "A"},
        {"label": None, "reading": "Ingen etikett"},
        {"label": "Nytt", "reading": "Ej tolkad än", "municipality": "B"},
    ])

    table = stats.label_clarity(page)
    by_m = stats.label_clarity_by_municipality(page)

    assert list(table.index) == ["Avslag", "Avslutad"]
    assert list(table["clear"]) == [True, False]
    assert table.loc["Avslag", "municipalities"] == 2
    assert by_m.loc["A", ["labels", "clear", "unread", "read"]].tolist() == [2, 1, 0, 2]
    assert by_m.loc["B", ["labels", "clear", "unread", "read"]].tolist() == [2, 1, 1, 1]


def test_funnel_groups_readings_and_counts_no_label_as_unknown():
    page = page_rows([
        {"label": "Avslag", "reading": "Avslag"},
        {"label": "Ej", "reading": "Stoppat: för få röster"},
        {"label": "Stängd", "reading": "Stoppat, okänt varför"},
        {"label": "Avslutad", "reading": "Okänt"},
        {"label": None, "reading": "Ingen etikett"},
        {"label": "Nytt", "reading": "Ej tolkad än"},
    ])

    table = stats.funnel(page)

    assert table["labels"].to_dict() == {"Beviljat": 0, "Beviljat delvis": 0, "Avslag": 1, "Under beredning": 0,
                                         "Stoppat": 2, "Går inte att avgöra": 1}
    assert table.loc["Går inte att avgöra", "proposals"] == 2
    assert table["proposals"].sum() == 5


def test_eight_words_counts_aktiva_as_rostning_and_the_rest_as_ranges():
    df = pd.DataFrame({
        "voting_open": [True, False, False, False],
        "possible_states": [frozenset({"röstning"}), frozenset({"beslut:ja"}),
                            frozenset({"beslut:ja", "beslut:nej"}), frozenset({"stoppad:röster"})],
    })

    words = stats.eight_words(df)

    assert words.loc["Röstning"].tolist() == [1, 1]
    assert words.loc["Beviljat"].tolist() == [1, 2]
    assert words.loc["Avslag"].tolist() == [0, 1]
    assert words.loc["Stoppat: för få röster"].tolist() == [1, 1]
    assert words.loc["Går inte att avgöra"].tolist() == [1, 1]
