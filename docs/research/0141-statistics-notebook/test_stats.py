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


@pytest.mark.parametrize("text, clear", [
    ("beslut:nej", True), ("beredning", True), ("stoppad:röster", True), ("stoppad:*", True),
    ("beslut:*", False),            # decided, but not what
    ("beredning|beslut:*", False),  # not even whether decided
    ("*", False),
])
def test_is_clear_needs_both_lage_and_utfall(text, clear):
    assert stats.is_clear(P(text)) is clear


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
    assert table.loc["Avslag", ["proposals", "municipalities", "used_by", "clear"]].tolist() == [2, 2, "A, B", "ja"]
    assert table.loc["Vidare", ["possible_states", "stage", "outcome", "clear", "reviewed"]].tolist() == [
        "beredning|beslut:*", "okänt", "okänt", "", ""]
    assert table.loc[stats.NO_LABEL, "possible_states"] == "*"
    assert table.loc["Okänd text", "possible_states"] == "ej i tabellen"


def test_clarity_per_municipality_from_the_label_and_with_the_votes():
    df = closed_frame([
        ("A", "Avslag", "beslut:nej", "beslut:nej"),
        ("A", None, "*", "stoppad:röster"),
        ("B", "Vidare", "beredning|beslut:*", "beredning|beslut:*"),
        ("B", "Avslag", "beslut:nej", "beslut:nej"),
    ])

    table = stats.clarity_by_municipality(df)

    assert list(table.index) == ["B", "A"]
    assert table.loc["A", ["proposals", "labels", "from_label", "with_votes"]].tolist() == [2, 2, 0.5, 1.0]
    assert table.loc["B", ["from_label", "with_votes"]].tolist() == [0.5, 0.5]


def test_the_clarity_footnote():
    df = closed_frame([
        ("A", "Avslag", "beslut:nej", "beslut:nej"),
        ("A", None, "*", "stoppad:röster"),
        ("B", "Vidare", "beredning|beslut:*", "beredning|beslut:*"),
        ("B", "Avslag", "beslut:nej", "beslut:nej"),
    ])

    assert stats.clarity_footnote(df, min_n=1) == (
        "Etiketten ensam säger både var förslaget hamnade och vad som beslutades för 2 av 4 "
        "arkiverade förslag (50 %); med rösterna mot Tröskeln 3 (75 %). Det beror på kommunens "
        "sätt att skriva: bland kommuner med minst 1 förslag går det från 50 % i B till 100 % i 1 "
        "av dem, och i 0 av 2 kommuner är mindre än hälften tydliga. 1 av 2 Etikett-texter används "
        "av mer än en kommun ('Avslag' av 2), och ingenting i datan säger om samma text betyder "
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


def test_the_drift_footnote_names_the_labels_and_where_they_are_used():
    df = closed_frame([
        ("A", "Avslag", "beslut:nej", "beslut:nej"),
        ("A", "Vidare", "beredning|beslut:*", "beredning|beslut:*"),
        ("B", "Vidare", "beredning|beslut:*", "beredning|beslut:*"),
        ("A", "Vidare", "beredning|beslut:*", "beredning|beslut:*"),
        ("B", None, "*", "*"),
    ])

    assert stats.drift_footnote(df) == (
        "Hur många förslag fick ja? Mellan 0 och 4 av 5 arkiverade (0 %–80 %). Hur många fick "
        "något beslut alls? Mellan 1 och 5 (20 %–100 %). Skillnaden är förslag vars Etikett inte "
        "säger utfallet, mest 'Vidare' (3, A m.fl.), förslag utan Etikett (1, B). Vilket tal som "
        "är rätt beror på vad de texterna betyder hos kommunerna som skriver så.")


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
