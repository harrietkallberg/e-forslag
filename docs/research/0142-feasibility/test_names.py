"""Tests for the names pass (#194).

Run from this folder: python -m pytest
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

import feasibility as g
import names as n
from hf_datasets import NAME_MASK, text_hash


def proposal(fid="1", title="Bänkar i parken", body="Vi vill ha bänkar.\nMvh Anna Svensson", municipality_id="a-1"):
    return g.Proposal(
        municipality_id=municipality_id, municipality="A", threshold=None, id=fid,
        title=title, body=body, votes=10, link="",
    )


def write_csv(path: Path, header: list[str], rows: list[dict]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=header)
        w.writeheader()
        w.writerows(rows)
    return path


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


GRADES_HEADER = ["municipality_id", "proposal_id", "key", "area", "short_description", "cost", "cost_rationale"]


def grades(tmp_path, short_description="Anna Svensson vill ha fler bänkar i parken vid sjön.", key="a-1/1"):
    return write_csv(tmp_path / "grades.csv", GRADES_HEADER, [{
        "municipality_id": key.split("/")[0], "proposal_id": key.split("/")[1], "key": key,
        "area": "Bygga och bo", "short_description": short_description,
        "cost": "under 100 tkr", "cost_rationale": "Några bänkar kostar lite.",
    }])


def answering(*answers):
    """A stand-in for Claude that gives each answer in turn."""
    calls = []

    def ask(system, batch):
        calls.append(json.loads(batch))
        return json.dumps(answers[len(calls) - 1], ensure_ascii=False), "claude-test"

    ask.calls = calls
    return ask


def run(tmp_path, proposals, ask, **kw):
    return n.run(
        proposals,
        names_path=tmp_path / "names.csv",
        grades=kw.pop("grades_path", tmp_path / "grades.csv"),
        review=tmp_path / "review.csv",
        system="prompt",
        prompt_id="p1",
        ask=ask,
        batch_size=kw.pop("batch_size", 20),
        max_attempts=kw.pop("max_attempts", 2),
        **kw,
    )


# --- finding a name ------------------------------------------------------


def test_name_spans_finds_whole_words_and_the_genitive():
    text = "Annas förslag: Anna vill fira Annandag med Anna Svensson."

    spans = n.name_spans(text, ["Anna", "Anna Svensson"])

    assert [text[s:e] for s, e in spans] == ["Annas", "Anna", "Anna Svensson"]


def test_name_spans_finds_a_name_glued_to_the_words_around_it():
    text = "Med vänlig hälsningKatarina BerglundHej igen"

    assert [text[s:e] for s, e in n.name_spans(text, ["Katarina Berglund"])] == ["Katarina Berglund"]


def test_name_spans_does_not_take_a_lowercase_join_for_a_boundary():
    assert n.name_spans("annanna", ["anna"]) == []


def test_name_spans_merges_overlapping_names():
    assert n.name_spans("Mvh Anna Svensson", ["Anna", "Anna Svensson", "Svensson"]) == [(4, 17)]


# --- checking an answer --------------------------------------------------


def test_check_answer_accepts_names_found_in_the_text():
    problems, checked = n.check_answer({"names": ["Anna Svensson"], "rewrite": {}}, proposal(), {})

    assert problems == []
    assert checked.names == ["Anna Svensson"]


def test_check_answer_refuses_a_name_not_in_the_text_without_quoting_it():
    problems, checked = n.check_answer({"names": ["Bertil"], "rewrite": {}}, proposal(), {})

    assert checked is None
    assert problems and "Bertil" not in problems[0]


def test_check_answer_accepts_a_name_only_inside_a_link_or_email_and_stores_no_position(tmp_path):
    p = proposal(body="Se www.robinsveganmat.se eller mejla ivarson21@gmail.com.\nMvh Lars Ivarsson")

    problems, checked = n.check_answer({"names": ["robins", "ivarson", "Lars Ivarsson"], "rewrite": {}}, p, {})

    assert problems == []
    assert [p.body[s:e] for s, e in n.name_spans(p.body, checked.names)] == ["Lars Ivarsson"]


def test_check_answer_refuses_a_name_in_a_link_that_also_stands_outside_it_in_another_case():
    p = proposal(body="Robins vill ha bänkar, se www.robinsbygg.se")

    problems, checked = n.check_answer({"names": ["robins"], "rewrite": {}}, p, {})

    assert checked is None
    assert problems == ["names: 6 tecken långt namn finns inte i titeln eller texten"]


def test_check_answer_refuses_a_reading_that_still_names_someone():
    readings = {"short_description": "Anna Svensson vill ha fler bänkar i parken vid sjön."}

    problems, _ = n.check_answer({"names": ["Anna Svensson"], "rewrite": {}}, proposal(), readings)

    assert problems == ["short_description: nämner fortfarande ett av namnen"]


def test_check_answer_accepts_a_rewrite_without_the_name():
    readings = {"short_description": "Anna Svensson vill ha fler bänkar i parken vid sjön."}
    rewrite = {"short_description": "Förslagsställaren vill ha fler bänkar i parken vid sjön."}

    problems, checked = n.check_answer({"names": ["Anna Svensson"], "rewrite": rewrite}, proposal(), readings)

    assert problems == []
    assert checked.rewrite == rewrite


@pytest.mark.parametrize(
    "rewrite, problem",
    [
        ({"note": "x"}, "rewrite: 'note' är ingen av Förslagets texter"),
        ({"short_description": " "}, "rewrite: short_description är tom"),
        ({"short_description": "För kort."}, "rewrite: short_description ska vara 8–40 ord"),
    ],
)
def test_check_answer_refuses_a_rewrite_off_the_rules(rewrite, problem):
    readings = {"short_description": "Förslagsställaren vill ha fler bänkar i parken vid sjön."}

    problems, _ = n.check_answer({"names": [], "rewrite": rewrite}, proposal(), readings)

    assert problem in problems


def test_check_answer_refuses_names_that_are_not_a_list_of_text():
    problems, _ = n.check_answer({"names": "Anna", "rewrite": {}}, proposal(), {})

    assert problems == ["names: ska vara en lista med text"]


# --- the run -------------------------------------------------------------


def test_run_stores_positions_not_names_and_rewrites_the_reading(tmp_path):
    grades(tmp_path)
    p = proposal()
    rewrite = {"short_description": "Förslagsställaren vill ha fler bänkar i parken vid sjön."}
    ask = answering([{"key": "a-1/1", "names": ["Anna Svensson"], "rewrite": rewrite}])

    result = run(tmp_path, [p], ask)

    assert result.written == 1 and result.rewritten == 1
    names_text = (tmp_path / "names.csv").read_text(encoding="utf-8")
    assert "Anna" not in names_text
    rows = {r["field"]: r for r in read_csv(tmp_path / "names.csv")}
    assert rows["body"]["hash"] == text_hash(p.body)
    assert rows["body"]["spans"] == "23-36"
    assert p.body[23:36] == "Anna Svensson"
    assert rows["title"]["spans"] == ""
    assert rows["body"]["model"] == "claude-test" and rows["body"]["prompt"] == "p1"
    [graded] = read_csv(tmp_path / "grades.csv")
    assert graded["short_description"] == rewrite["short_description"]
    assert graded["cost_rationale"] == "Några bänkar kostar lite."
    assert ask.calls[0][0]["readings"]["short_description"].startswith("Anna Svensson")


def test_run_skips_forslag_already_covered_and_redoes_changed_ones(tmp_path):
    grades(tmp_path, short_description="Förslagsställaren vill ha fler bänkar i parken vid sjön.")
    first = answering([{"key": "a-1/1", "names": ["Anna Svensson"], "rewrite": {}}])
    run(tmp_path, [proposal()], first)

    unchanged = answering()
    assert run(tmp_path, [proposal()], unchanged).written == 0
    assert unchanged.calls == []

    changed = proposal(body="Vi vill ha bänkar.\nMvh Bertil")
    again = answering([{"key": "a-1/1", "names": ["Bertil"], "rewrite": {}}])
    assert run(tmp_path, [changed], again).written == 1
    body = next(r for r in read_csv(tmp_path / "names.csv") if r["field"] == "body")
    assert body["hash"] == text_hash(changed.body)
    assert len(read_csv(tmp_path / "names.csv")) == 2


def test_run_retries_a_refused_answer_then_gives_up(tmp_path):
    grades(tmp_path, short_description="Förslagsställaren vill ha fler bänkar i parken vid sjön.")
    bad = [{"key": "a-1/1", "names": ["Ingen"], "rewrite": {}}]
    ask = answering(bad, bad)

    result = run(tmp_path, [proposal()], ask, max_attempts=2)

    assert result.written == 0 and result.rejected == 2
    assert result.given_up == ["a-1/1"]
    assert not read_csv(tmp_path / "names.csv")


def test_run_stops_on_a_failed_call_and_keeps_what_it_wrote(tmp_path):
    grades(tmp_path, short_description="Förslagsställaren vill ha fler bänkar i parken vid sjön.")
    calls = []

    def ask(system, batch):
        calls.append(batch)
        if len(calls) > 1:
            raise g.UsageLimit("limit")
        return json.dumps([{"key": "a-1/1", "names": [], "rewrite": {}}]), "m"

    result = run(tmp_path, [proposal(), proposal(fid="2")], ask, batch_size=1)

    assert result.stopped == "usage limit"
    assert [r["key"] for r in read_csv(tmp_path / "names.csv")] == ["a-1/1", "a-1/1"]


def test_run_masks_names_in_review_titles_and_rewrites_its_readings(tmp_path):
    grades(tmp_path)
    write_csv(tmp_path / "review.csv", ["key", "title", "short_description", "cost_ok"], [{
        "key": "a-1/1", "title": "Annas bänkar", "short_description": "Anna Svensson vill ha bänkar.",
        "cost_ok": "ja",
    }])
    rewrite = {"short_description": "Förslagsställaren vill ha fler bänkar i parken vid sjön."}
    ask = answering([{"key": "a-1/1", "names": ["Anna Svensson", "Annas"], "rewrite": rewrite}])

    run(tmp_path, [proposal(title="Annas bänkar")], ask)

    [row] = read_csv(tmp_path / "review.csv")
    assert row["title"] == f"{NAME_MASK} bänkar"
    assert row["short_description"] == rewrite["short_description"]
    assert row["cost_ok"] == "ja"


# --- the hand check ------------------------------------------------------


def test_sample_shows_the_text_as_published_beside_the_original(tmp_path):
    grades(tmp_path, short_description="Förslagsställaren vill ha fler bänkar i parken vid sjön.")
    p = proposal(body="Anna vill ha bänkar, ring 070-123 45 67.\nMvh Anna")
    run(tmp_path, [p], answering([{"key": "a-1/1", "names": ["Anna"], "rewrite": {}}]))

    assert n.make_sample([p], tmp_path / "names.csv", tmp_path / "s.csv", size=5, seed=1) == 1

    [row] = read_csv(tmp_path / "s.csv")
    assert row["body"] == p.body
    assert row["body_masked"] == f"{NAME_MASK} vill ha bänkar, ring [telefonnummer borttaget].\nMvh {NAME_MASK}"
    with pytest.raises(g.RunFailed):
        n.make_sample([p], tmp_path / "names.csv", tmp_path / "s.csv", size=5, seed=1)


def test_agreement_counts_the_marked_rows(tmp_path):
    sample = write_csv(tmp_path / "s.csv", list(n.SAMPLE_FIELDS), [
        {"key": "a", "missed_name": "ja", "masked_wrongly": "nej"},
        {"key": "b", "missed_name": "nej", "masked_wrongly": "nej"},
        {"key": "c", "missed_name": "", "masked_wrongly": ""},
    ])

    assert n.agreement(sample) == (2, {"missed_name": 1, "masked_wrongly": 0})


def test_agreement_refuses_a_mark_that_is_not_ja_or_nej(tmp_path):
    sample = write_csv(tmp_path / "s.csv", list(n.SAMPLE_FIELDS), [{"key": "a", "missed_name": "kanske"}])

    with pytest.raises(g.RunFailed):
        n.agreement(sample)


def test_a_run_stopped_between_grades_and_review_finishes_review_on_restart(tmp_path):
    # The stop: grades.csv already has the rewrite, review.csv and names.csv don't.
    clean = "Förslagsställaren vill ha fler bänkar i parken vid sjön."
    grades(tmp_path, short_description=clean)
    write_csv(tmp_path / "review.csv", ["key", "title", "short_description"], [{
        "key": "a-1/1", "title": "Bänkar", "short_description": "Anna Svensson vill ha fler bänkar i parken vid sjön.",
    }])
    # Claude reads the cleaned grades.csv, so it has nothing to rewrite.
    ask = answering([{"key": "a-1/1", "names": ["Anna Svensson"], "rewrite": {}}])

    assert run(tmp_path, [proposal()], ask).written == 1

    [row] = read_csv(tmp_path / "review.csv")
    assert row["short_description"] == clean


def test_a_write_that_fails_halfway_leaves_the_old_file(tmp_path):
    path = write_csv(tmp_path / "grades.csv", ["key"], [{"key": "a-1/1"}, {"key": "a-1/2"}])
    before = path.read_bytes()

    def rows():
        yield {"key": "a-1/1"}
        raise OSError("disk full")

    with pytest.raises(OSError):
        n.replace_csv(path, ["key"], rows())

    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["grades.csv"]
