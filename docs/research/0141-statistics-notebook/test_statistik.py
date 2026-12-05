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


def write_grouping(tmp_path, rows):
    path = tmp_path / "grupper.csv"
    lines = ["etikett,grupp,anteckning,granskad"]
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


# --- the Etikett grouping ------------------------------------------------


def test_grouping_reads_group_note_and_review_mark(tmp_path):
    path = write_grouping(tmp_path, [["Avslag", "nej", "", "ja"], ["Beslut", "oklart", "Säger inte hur", ""]])

    grouping = statistik.load_grouping(path)

    assert grouping["Avslag"] == statistik.Group("nej", "", True)
    assert grouping["Beslut"] == statistik.Group("oklart", "Säger inte hur", False)


def test_grouping_refuses_an_unknown_group(tmp_path):
    path = write_grouping(tmp_path, [["Avslag", "kanske", "", ""]])

    with pytest.raises(ValueError, match="kanske"):
        statistik.load_grouping(path)


def test_grouping_refuses_an_etikett_listed_twice(tmp_path):
    path = write_grouping(tmp_path, [["Avslag", "nej", "", ""], ["Avslag", "ja", "", ""]])

    with pytest.raises(ValueError, match="Avslag"):
        statistik.load_grouping(path)


@pytest.mark.parametrize("etikett", [None, "", float("nan")])
def test_an_empty_etikett_is_its_own_group(etikett):
    assert statistik.group_of(etikett, {}) == statistik.TOM


def test_an_etikett_missing_from_the_table_is_ogrupperad():
    assert statistik.group_of("Något nytt", {}) == statistik.OGRUPPERAD


def test_an_etikett_in_the_table_gets_its_group():
    grouping = {"Avslag": statistik.Group("nej", "", False)}
    assert statistik.group_of("Avslag", grouping) == "nej"


def test_the_grouping_is_reviewed_only_when_every_etikett_in_use_is():
    grouping = {"Avslag": statistik.Group("nej", "", True), "Beslut": statistik.Group("oklart", "", False)}

    assert statistik.is_reviewed(grouping, ["Avslag", None, "", float("nan")])
    assert not statistik.is_reviewed(grouping, ["Avslag", "Beslut"])
    assert not statistik.is_reviewed(grouping, ["Avslag", "Något nytt"])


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


def test_funnel_counts_submitted_reached_outcome_and_ja():
    df = frame([
        {"votes": 10, "troskel": 50.0, "voting_open": False, "grupp": "för få röster"},
        {"votes": 60, "troskel": 50.0, "voting_open": False, "grupp": "ja"},
        {"votes": 60, "troskel": 50.0, "voting_open": False, "grupp": "nej"},
        {"votes": 60, "troskel": 50.0, "voting_open": False, "grupp": "utreds"},
        {"votes": 60, "troskel": 50.0, "voting_open": True, "grupp": "tom"},
        {"votes": 60, "troskel": None, "voting_open": False, "grupp": "ja"},
    ])

    steps, left_out = statistik.funnel(df)

    assert steps == {"inlämnade": 4, "nådde Tröskeln": 3, "Etiketten säger utfallet": 2, "ja": 1}
    assert left_out == {"röstning pågår": 1, "ingen Tröskel": 1, "inga röster": 0}


# --- stale Etiketter -----------------------------------------------------


def test_stale_gives_days_since_the_vote_ended_for_closed_utreds():
    df = frame([
        {"grupp": "utreds", "voting_open": False, "end_date": pd.Timestamp("2026-11-01")},
        {"grupp": "utreds", "voting_open": False, "end_date": pd.NaT},
        {"grupp": "utreds", "voting_open": True, "end_date": pd.Timestamp("2026-12-01")},
        {"grupp": "ja", "voting_open": False, "end_date": pd.Timestamp("2020-01-01")},
        {"grupp": "utreds", "voting_open": False, "end_date": pd.Timestamp("2027-01-31")},
    ])

    kept, left_out = statistik.stale(df, as_of=date(2026, 12, 1))

    assert list(kept["days"]) == [30]
    assert left_out == {"inget slutdatum": 1, "röstning pågår": 1, "slutdatum efter körningen": 1}
