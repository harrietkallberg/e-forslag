"""Tests for the Genomförbarhet grading run (#142).

Run from this folder: python -m pytest
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

import genomforbarhet as g


# --- fixtures ------------------------------------------------------------


def write_repo(root: Path, kommuner, forslag_by_kommun) -> Path:
    (root / "data" / "forslag").mkdir(parents=True)
    (root / "data" / "kommuner.json").write_text(json.dumps(kommuner), encoding="utf-8")
    for kid, forslag in forslag_by_kommun.items():
        (root / "data" / "forslag" / f"{kid}.json").write_text(
            json.dumps(forslag, ensure_ascii=False), encoding="utf-8"
        )
    return root


def forslag(fid, votes, title="Titel", body="Text"):
    return {"id": fid, "title": title, "body": body, "votes": votes, "link": f"https://x/{fid}"}


@pytest.fixture
def repo(tmp_path):
    return write_repo(
        tmp_path,
        [
            {"id": "a-1", "name": "A", "troskel": {"kind": "verifierad", "votes": 100}},
            {"id": "b-2", "name": "B", "troskel": None},
            {"id": "c-3", "name": "C"},  # never fetched: no file
        ],
        {
            "a-1": [forslag("1", 79), forslag("2", 80), forslag("3", 500), forslag("4", None)],
            "b-2": [forslag("9", 1000)],
        },
    )


def good_row(key, **over):
    row = {
        "nyckel": key,
        "galler": "Gata, park och lekplatser",
        "sammanfattning": " ".join(["ord"] * 25),
        "kostnad": "100 tkr–1 Mkr",
        "kostnad_motivering": "En lekplats kostar några hundra tusen.",
        "kostnad_kalla": "ingen källa",
        "tid": "under 1 år",
        "tid_motivering": "Kan byggas på en säsong.",
        "tid_kalla": "ingen källa",
        "radighet": "inom",
        "radighet_annan": "",
        "radighet_motivering": "Kommunal mark.",
        "radighet_kalla": "kl",
    }
    row.update(over)
    return row


# --- picking Förslag -----------------------------------------------------


def test_first_pass_picks_forslag_at_80_percent_of_troskel_or_more(repo):
    picked, left_out = g.pick(g.load_forslag(repo), alla=False)
    assert [f.key for f in picked] == ["a-1/2", "a-1/3"]
    assert left_out == {"utan Tröskel": 1, "under 80 % av Tröskeln": 2}


def test_alla_picks_every_forslag(repo):
    picked, left_out = g.pick(g.load_forslag(repo), alla=True)
    assert [f.key for f in picked] == ["a-1/1", "a-1/2", "a-1/3", "a-1/4", "b-2/9"]
    assert left_out == {}


def test_forslag_that_already_have_a_row_are_skipped(repo, tmp_path):
    grades = tmp_path / "betyg.csv"
    g.append_rows(grades, [g.complete(good_row("a-1/2"), "abc", "m")])
    picked, _ = g.pick(g.load_forslag(repo), alla=False)
    assert [f.key for f in g.not_yet_graded(picked, grades)] == ["a-1/3"]


# --- checking rows against the scales ------------------------------------


SOURCES = {"kl"}
GALLER = {"Gata, park och lekplatser", "Övrigt/Annat"}


def test_a_row_on_the_scales_passes():
    assert g.check_row(good_row("a-1/2"), {"a-1/2": True}, SOURCES, GALLER) == []


def test_kan_inte_bedomas_is_allowed_on_any_axis():
    row = good_row("a-1/2", kostnad="kan inte bedömas", tid="kan inte bedömas", radighet="kan inte bedömas")
    assert g.check_row(row, {"a-1/2": True}, SOURCES, GALLER) == []


@pytest.mark.parametrize(
    "over",
    [
        {"kostnad": "billigt"},
        {"tid": "2 år"},
        {"radighet": "kanske"},
        {"kostnad_kalla": "okänd-källa"},
        {"tid_motivering": ""},
        {"radighet": "delvis", "radighet_annan": ""},
        {"radighet": "utanför", "radighet_annan": " "},
        {"radighet": "inom", "radighet_annan": "Trafikverket"},
        {"nyckel": "a-1/999"},
        {"galler": "Lekplatser"},
        {"galler": ""},
        {"sammanfattning": " ".join(["ord"] * 19)},
        {"sammanfattning": " ".join(["ord"] * 41)},
        {"sammanfattning": ""},
    ],
)
def test_a_row_off_the_scales_fails(over):
    assert g.check_row(good_row("a-1/2", **over), {"a-1/2": True}, SOURCES, GALLER) != []


def test_delvis_names_the_other_body():
    row = good_row("a-1/2", radighet="delvis", radighet_annan="Trafikverket")
    assert g.check_row(row, {"a-1/2": True}, SOURCES, GALLER) == []


# --- reading Claude's answer ---------------------------------------------


def test_parse_answer_reads_a_json_array_inside_text():
    text = 'Här är betygen:\n```json\n[{"nyckel": "a-1/2"}]\n```'
    assert g.parse_answer(text) == [{"nyckel": "a-1/2"}]


def test_parse_answer_gives_nothing_for_unreadable_text():
    assert g.parse_answer("inga betyg") == []
    assert g.parse_answer("[{trasig") == []


def test_usage_limit_is_recognised():
    out = {"is_error": True, "result": "Claude AI usage limit reached|1765000000"}
    with pytest.raises(g.UsageLimit):
        g.read_cli_output(json.dumps(out), returncode=1)


def test_other_cli_errors_stop_the_run():
    out = {"is_error": True, "result": "Something broke"}
    with pytest.raises(g.RunFailed):
        g.read_cli_output(json.dumps(out), returncode=1)


def test_cli_output_gives_text_and_model():
    out = {"is_error": False, "result": "[]", "modelUsage": {"claude-x": {}}}
    assert g.read_cli_output(json.dumps(out), returncode=0) == ("[]", "claude-x")


# --- the run -------------------------------------------------------------


def run_with(repo, tmp_path, answers, **kw):
    """Run the grading with a fake Claude that returns the given answers in turn."""
    calls = []

    def ask(system, batch_text):
        calls.append(batch_text)
        answer = answers[len(calls) - 1]
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer(batch_text) if callable(answer) else answer), "fake-model"

    grades = tmp_path / "betyg.csv"
    picked, _ = g.pick(g.load_forslag(repo), alla=False)
    result = g.run(
        picked,
        grades=grades,
        system="prompt",
        prompt_id="p1",
        sources=SOURCES,
        galler=GALLER,
        ask=ask,
        batch_size=kw.get("batch_size", 1),
        max_attempts=kw.get("max_attempts", 3),
    )
    return result, calls, grades


def keys_in(grades: Path):
    with grades.open(encoding="utf-8", newline="") as f:
        return [r["nyckel"] for r in csv.DictReader(f)]


def test_run_appends_valid_rows_with_prompt_and_model(repo, tmp_path):
    result, _, grades = run_with(
        repo, tmp_path, [[good_row("a-1/2"), good_row("a-1/3")]], batch_size=2
    )
    assert keys_in(grades) == ["a-1/2", "a-1/3"]
    with grades.open(encoding="utf-8", newline="") as f:
        row = next(csv.DictReader(f))
    assert row["prompt"] == "p1" and row["modell"] == "fake-model"
    assert row["kommun_id"] == "a-1" and row["forslag_id"] == "2"
    assert result.written == 2 and not result.stopped


def test_batch_text_carries_title_body_and_kommun(repo, tmp_path):
    _, calls, _ = run_with(repo, tmp_path, [[good_row("a-1/2")], [good_row("a-1/3")]])
    sent = json.loads(calls[0])
    assert sent == [{"nyckel": "a-1/2", "kommun": "A", "titel": "Titel", "text": "Text",
                     "sammanfatta": True}]


def test_a_row_off_the_scales_is_retried_in_a_later_batch(repo, tmp_path):
    result, calls, grades = run_with(
        repo,
        tmp_path,
        [[good_row("a-1/2", kostnad="billigt")], [good_row("a-1/3")], [good_row("a-1/2")]],
    )
    assert keys_in(grades) == ["a-1/3", "a-1/2"]
    assert json.loads(calls[2])[0]["nyckel"] == "a-1/2"
    assert result.rejected == 1


def test_a_forslag_that_keeps_failing_is_given_up_for_this_run(repo, tmp_path):
    bad = [good_row("a-1/2", tid="snart")]
    result, calls, grades = run_with(
        repo, tmp_path, [bad, [good_row("a-1/3")], bad], max_attempts=2
    )
    assert keys_in(grades) == ["a-1/3"]
    assert len(calls) == 3
    assert result.given_up == ["a-1/2"]


def test_usage_limit_stops_cleanly_keeping_rows_written(repo, tmp_path):
    result, _, grades = run_with(repo, tmp_path, [[good_row("a-1/2")], g.UsageLimit("limit")])
    assert keys_in(grades) == ["a-1/2"]
    assert result.stopped == "usage limit"


def test_a_stopped_run_resumes_where_it_stopped(repo, tmp_path):
    run_with(repo, tmp_path, [[good_row("a-1/2")], g.UsageLimit("limit")])
    _, calls, grades = run_with(repo, tmp_path, [[good_row("a-1/3")]])
    assert [json.loads(c)[0]["nyckel"] for c in calls] == ["a-1/3"]
    assert keys_in(grades) == ["a-1/2", "a-1/3"]


# --- sources and prompt --------------------------------------------------


def write_sources(folder: Path, rows) -> Path:
    path = folder / "kallor.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=g.SOURCE_FIELDS)
        w.writeheader()
        w.writerows(rows)
    return path


def source(id_, path):
    return {"id": id_, "titel": "Kommunallagen", "utgivare": "Riksdagen",
            "url": "https://x", "hamtad": "2026-12-05", "sokvag": path}


def test_documents_are_read_in_full_from_the_documents_folder(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "kl.txt").write_text("Hela lagen.", encoding="utf-8")
    sources = g.load_sources(write_sources(tmp_path, [source("kl", "kl.txt")]))
    system = g.build_system("PROMPT", sources, docs, ["Kultur och fritid"])
    assert "PROMPT" in system and "Hela lagen." in system and 'id="kl"' in system
    assert "- Kultur och fritid" in system


def test_a_missing_document_stops_before_any_call(tmp_path):
    sources = g.load_sources(write_sources(tmp_path, [source("kl", "saknas.txt")]))
    with pytest.raises(g.RunFailed, match="saknas.txt"):
        g.build_system("PROMPT", sources, tmp_path, ["A"])


def test_a_document_that_is_not_text_is_refused(tmp_path):
    (tmp_path / "kl.pdf").write_bytes(b"%PDF")
    sources = g.load_sources(write_sources(tmp_path, [source("kl", "kl.pdf")]))
    with pytest.raises(g.RunFailed, match="text"):
        g.build_system("PROMPT", sources, tmp_path, ["A"])


def test_ingen_kalla_cannot_be_a_source_id(tmp_path):
    with pytest.raises(g.RunFailed):
        g.load_sources(write_sources(tmp_path, [source("ingen källa", "x.txt")]))


# --- the sample review ---------------------------------------------------


def test_sample_picks_at_random_with_a_fixed_seed_and_blank_marks(repo, tmp_path):
    grades = tmp_path / "betyg.csv"
    g.append_rows(grades, [g.complete(good_row(k), "p", "m") for k in ("a-1/2", "a-1/3")])
    review = tmp_path / "granskning.csv"
    g.make_sample(grades, review, g.load_forslag(repo), size=1, seed=7)
    with review.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    assert rows[0]["titel"] == "Titel" and rows[0]["lank"].startswith("https://x/")
    assert rows[0]["galler"] == "Gata, park och lekplatser"
    assert rows[0]["kostnad_ok"] == rows[0]["tid_ok"] == rows[0]["radighet_ok"] == rows[0]["galler_ok"] == rows[0]["sammanfattning_ok"] == ""
    assert rows[0]["sammanfattning"].startswith("ord ")
    again = tmp_path / "igen.csv"
    g.make_sample(grades, again, g.load_forslag(repo), size=1, seed=7)
    assert review.read_text(encoding="utf-8") == again.read_text(encoding="utf-8")


def test_sample_never_overwrites_a_review(repo, tmp_path):
    grades = tmp_path / "betyg.csv"
    g.append_rows(grades, [g.complete(good_row("a-1/2"), "p", "m")])
    review = tmp_path / "granskning.csv"
    review.write_text("redan granskat", encoding="utf-8")
    with pytest.raises(g.RunFailed):
        g.make_sample(grades, review, g.load_forslag(repo), size=1, seed=1)


def test_agreement_per_axis_counts_only_marked_rows(tmp_path):
    review = tmp_path / "granskning.csv"
    with review.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["nyckel", "kostnad_ok", "tid_ok", "radighet_ok"])
        w.writeheader()
        w.writerow({"nyckel": "1", "kostnad_ok": "ja", "tid_ok": "nej", "radighet_ok": "ja"})
        w.writerow({"nyckel": "2", "kostnad_ok": "nej", "tid_ok": "nej", "radighet_ok": "ja"})
        w.writerow({"nyckel": "3", "kostnad_ok": "", "tid_ok": "ja", "radighet_ok": "Ja"})
    assert g.agreement(review) == {
        "kostnad": (1, 2),
        "tid": (1, 3),
        "radighet": (3, 3),
        "galler": (0, 0),
        "sammanfattning": (0, 0),
    }


def test_agreement_refuses_marks_other_than_ja_or_nej(tmp_path):
    review = tmp_path / "granskning.csv"
    review.write_text("nyckel,kostnad_ok,tid_ok,radighet_ok\n1,kanske,,\n", encoding="utf-8")
    with pytest.raises(g.RunFailed):
        g.agreement(review)


# --- refusing input that would waste calls or results --------------------


@pytest.mark.parametrize("over", [{"batch_size": 0}, {"batch_size": -1}, {"max_attempts": 0}])
def test_non_positive_batch_or_attempts_is_refused_before_any_call(repo, tmp_path, over):
    with pytest.raises(g.RunFailed):
        run_with(repo, tmp_path, [], **over)


def test_agreement_refuses_a_missing_review(tmp_path):
    with pytest.raises(g.RunFailed, match="granskning.csv"):
        g.agreement(tmp_path / "granskning.csv")


# --- Gäller --------------------------------------------------------------


def write_galler(tmp_path, labels):
    path = tmp_path / "galler.json"
    path.write_text(json.dumps([{"label": l, "created_at": "x"} for l in labels]), encoding="utf-8")
    return path


def test_galler_labels_are_read_in_order(tmp_path):
    assert g.load_galler(write_galler(tmp_path, ["B", "A"])) == ["B", "A"]


@pytest.mark.parametrize("labels", [[], ["A", ""], ["A", "A"]])
def test_galler_without_usable_labels_is_refused(tmp_path, labels):
    with pytest.raises(g.RunFailed):
        g.load_galler(write_galler(tmp_path, labels))


def test_the_committed_galler_file_loads():
    assert "Övrigt/Annat" in g.load_galler()


def test_prompt_id_changes_with_the_galler_file(tmp_path):
    sources = tmp_path / "kallor.csv"
    sources.write_text("id\n", encoding="utf-8")
    a = g.prompt_id("P", sources, write_galler(tmp_path, ["A"]))
    b = g.prompt_id("P", sources, write_galler(tmp_path, ["A", "B"]))
    assert a != b


# --- the summary ---------------------------------------------------------


def test_summary_of_20_and_40_words_passes():
    for n in (20, 40):
        row = good_row("a-1/2", sammanfattning=" ".join(["ord"] * n))
        assert g.check_row(row, {"a-1/2": True}, SOURCES, GALLER) == []


def test_goteborg_gets_no_summary_of_ours():
    f = g.Forslag("goteborg-1480", "Göteborg", 1000, "7", "T", "Sammanfattning från Göteborg", 5, "")
    assert not f.needs_summary
    assert json.loads(g.batch_text([f]))[0]["sammanfatta"] is False
    row = good_row("goteborg-1480/7", sammanfattning="")
    assert g.check_row(row, {"goteborg-1480/7": False}, SOURCES, GALLER) == []
    row = good_row("goteborg-1480/7")
    assert g.check_row(row, {"goteborg-1480/7": False}, SOURCES, GALLER) != []
