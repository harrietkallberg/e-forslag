"""Tests for the Genomförbarhet grading run (#142).

Run from this folder: python -m pytest
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

import feasibility as g


# --- fixtures ------------------------------------------------------------


def write_repo(root: Path, municipalities, proposals_by_municipality) -> Path:
    (root / "data" / "forslag").mkdir(parents=True)
    (root / "data" / "kommuner.json").write_text(json.dumps(municipalities), encoding="utf-8")
    for kid, proposals in proposals_by_municipality.items():
        (root / "data" / "forslag" / f"{kid}.json").write_text(
            json.dumps(proposals, ensure_ascii=False), encoding="utf-8"
        )
    return root


def proposals(fid, votes, title="Titel", body="Text"):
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
            "a-1": [proposals("1", 79), proposals("2", 80), proposals("3", 500), proposals("4", None)],
            "b-2": [proposals("9", 1000)],
        },
    )


def good_row(proposal_key, **over):
    row = {
        "key": proposal_key,
        "area": "Gata, park och lekplatser",
        "short_description": " ".join(["ord"] * 25),
        "keywords": "lekplats; gungor",
        "cost": "100 tkr–1 Mkr",
        "cost_rationale": "En lekplats kostar några hundra tusen.",
        "cost_source": "ingen källa",
        "time": "under 1 år",
        "time_rationale": "Kan byggas på en säsong.",
        "time_source": "ingen källa",
        "authority": "inom",
        "authority_other": "",
        "authority_rationale": "Kommunal mark.",
        "authority_source": "kl",
    }
    row.update(over)
    return row


# --- picking Förslag -----------------------------------------------------


def test_every_proposal_is_graded_whatever_its_votes(repo):
    proposals = g.load_proposals(repo)
    assert [f.key for f in proposals] == ["a-1/1", "a-1/2", "a-1/3", "a-1/4", "b-2/9"]


def test_proposal_that_already_have_a_row_are_skipped(repo, tmp_path):
    grades = tmp_path / "grades.csv"
    g.append_rows(grades, [g.complete(good_row("a-1/2"), "abc", "m")])
    picked = g.load_proposals(repo)
    assert [f.key for f in g.not_yet_graded(picked, grades)] == ["a-1/1", "a-1/3", "a-1/4", "b-2/9"]


# --- checking rows against the scales ------------------------------------


SOURCES = {"kl"}
AREAS = {"Gata, park och lekplatser", "Övrigt/Annat"}


def test_a_row_on_the_scales_passes():
    assert g.check_row(good_row("a-1/2"), {"a-1/2": True}, SOURCES, AREAS) == []


def test_cannot_judge_is_allowed_on_any_axis():
    row = good_row("a-1/2", cost="kan inte bedömas", time="kan inte bedömas", authority="kan inte bedömas")
    assert g.check_row(row, {"a-1/2": True}, SOURCES, AREAS) == []


@pytest.mark.parametrize(
    "over",
    [
        {"cost": "billigt"},
        {"time": "2 år"},
        {"authority": "kanske"},
        {"cost_source": "okänd-källa"},
        {"time_rationale": ""},
        {"authority": "delvis", "authority_other": ""},
        {"authority": "utanför", "authority_other": " "},
        {"authority": "inom", "authority_other": "Trafikverket"},
        {"key": "a-1/999"},
        {"area": "Lekplatser"},
        {"area": ""},
        {"short_description": " ".join(["ord"] * 19)},
        {"short_description": " ".join(["ord"] * 41)},
        {"short_description": ""},
    ],
)
def test_a_row_off_the_scales_fails(over):
    assert g.check_row(good_row("a-1/2", **over), {"a-1/2": True}, SOURCES, AREAS) != []


def test_delvis_names_the_other_body():
    row = good_row("a-1/2", authority="delvis", authority_other="Trafikverket")
    assert g.check_row(row, {"a-1/2": True}, SOURCES, AREAS) == []


# --- reading Claude's answer ---------------------------------------------


def test_parse_answer_reads_a_json_array_inside_text():
    text = 'Här är betygen:\n```json\n[{"key": "a-1/2"}]\n```'
    assert g.parse_answer(text) == [{"key": "a-1/2"}]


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

    grades = tmp_path / "grades.csv"
    picked = [f for f in g.load_proposals(repo) if f.key in ("a-1/2", "a-1/3")]
    result = g.run(
        picked,
        grades=grades,
        system="prompt",
        prompt_id="p1",
        sources=SOURCES,
        area=AREAS,
        ask=ask,
        batch_size=kw.get("batch_size", 1),
        max_attempts=kw.get("max_attempts", 3),
    )
    return result, calls, grades


def keys_in(grades: Path):
    with grades.open(encoding="utf-8", newline="") as f:
        return [r["key"] for r in csv.DictReader(f)]


def test_run_appends_valid_rows_with_prompt_and_model(repo, tmp_path):
    result, _, grades = run_with(
        repo, tmp_path, [[good_row("a-1/2"), good_row("a-1/3")]], batch_size=2
    )
    assert keys_in(grades) == ["a-1/2", "a-1/3"]
    with grades.open(encoding="utf-8", newline="") as f:
        row = next(csv.DictReader(f))
    assert row["prompt"] == "p1" and row["model"] == "fake-model"
    assert row["municipality_id"] == "a-1" and row["proposal_id"] == "2"
    assert result.written == 2 and not result.stopped


def test_batch_text_carries_title_body_and_municipality(repo, tmp_path):
    _, calls, _ = run_with(repo, tmp_path, [[good_row("a-1/2")], [good_row("a-1/3")]])
    sent = json.loads(calls[0])
    assert sent == {
        "keywords_so_far": [],
        "proposals": [{"key": "a-1/2", "municipality": "A", "title": "Titel", "text": "Text",
                     "describe": True}],
    }


def test_a_row_off_the_scales_is_retried_in_a_later_batch(repo, tmp_path):
    result, calls, grades = run_with(
        repo,
        tmp_path,
        [[good_row("a-1/2", cost="billigt")], [good_row("a-1/3")], [good_row("a-1/2")]],
    )
    assert keys_in(grades) == ["a-1/3", "a-1/2"]
    assert json.loads(calls[2])["proposals"][0]["key"] == "a-1/2"
    assert result.rejected == 1


def test_a_proposal_that_keeps_failing_is_given_up_for_this_run(repo, tmp_path):
    bad = [good_row("a-1/2", time="snart")]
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
    assert [json.loads(c)["proposals"][0]["key"] for c in calls] == ["a-1/3"]
    assert keys_in(grades) == ["a-1/2", "a-1/3"]


# --- sources and prompt --------------------------------------------------


def write_sources(folder: Path, rows) -> Path:
    path = folder / "sources.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=g.SOURCE_FIELDS)
        w.writeheader()
        w.writerows(rows)
    return path


def source(id_, path):
    return {"id": id_, "title": "Kommunallagen", "publisher": "Riksdagen",
            "url": "https://x", "fetched": "2026-12-05", "path": path}


def test_documents_are_read_in_full_from_the_documents_folder(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "kl.txt").write_text("Hela lagen.", encoding="utf-8")
    sources = g.load_sources(write_sources(tmp_path, [source("kl", "kl.txt")]))
    system = g.build_system("PROMPT", sources, docs, ["Kultur och fritid"], tmp_path / "sources")
    assert "PROMPT" in system and "Hela lagen." in system and 'id="kl"' in system
    assert "- Kultur och fritid" in system


def test_a_missing_document_stops_before_any_call(tmp_path):
    sources = g.load_sources(write_sources(tmp_path, [source("kl", "saknas.txt")]))
    with pytest.raises(g.RunFailed, match="saknas.txt"):
        g.build_system("PROMPT", sources, tmp_path, ["A"], tmp_path / "sources")


def test_a_document_missing_from_the_folder_is_read_from_the_committed_sources(tmp_path):
    docs, committed = tmp_path / "docs", tmp_path / "sources"
    docs.mkdir()
    committed.mkdir()
    (committed / "regler.md").write_text("Reglerna.", encoding="utf-8")
    sources = g.load_sources(write_sources(tmp_path, [source("regler", "regler.md")]))
    assert "Reglerna." in g.build_system("PROMPT", sources, docs, ["A"], committed)


def test_the_committed_copy_wins_over_the_folder(tmp_path):
    docs, committed = tmp_path / "docs", tmp_path / "sources"
    docs.mkdir()
    committed.mkdir()
    (docs / "regler.md").write_text("Gammal kopia.", encoding="utf-8")
    (committed / "regler.md").write_text("Reglerna.", encoding="utf-8")
    sources = g.load_sources(write_sources(tmp_path, [source("regler", "regler.md")]))
    system = g.build_system("PROMPT", sources, docs, ["A"], committed)
    assert "Reglerna." in system and "Gammal kopia." not in system


def test_without_a_documents_folder_only_the_committed_sources_are_read(tmp_path):
    committed = tmp_path / "sources"
    committed.mkdir()
    (committed / "kl.txt").write_text("Hela lagen.", encoding="utf-8")
    sources = g.load_sources(write_sources(tmp_path, [source("kl", "kl.txt"), source("pbl", "pbl.txt")]))
    with pytest.raises(g.RunFailed, match="pbl.txt"):
        g.build_system("PROMPT", sources, None, ["A"], committed)
    assert "Hela lagen." in g.build_system("PROMPT", sources[:1], None, ["A"], committed)


def test_every_listed_source_is_committed():
    missing = [s["path"] for s in g.load_sources() if not (g.SOURCES_DIR / s["path"]).exists()]
    assert missing == []


def test_the_source_list_lives_in_the_sources_folder():
    assert g.SOURCES_PATH == g.SOURCES_DIR / "sources.csv"
    assert g.SOURCES_PATH.exists()


def test_a_document_that_is_not_text_is_refused(tmp_path):
    (tmp_path / "kl.pdf").write_bytes(b"%PDF")
    sources = g.load_sources(write_sources(tmp_path, [source("kl", "kl.pdf")]))
    with pytest.raises(g.RunFailed, match="text"):
        g.build_system("PROMPT", sources, tmp_path, ["A"], tmp_path / "sources")


def test_ingen_source_cannot_be_a_source_id(tmp_path):
    with pytest.raises(g.RunFailed):
        g.load_sources(write_sources(tmp_path, [source("ingen källa", "x.txt")]))


# --- the sample review ---------------------------------------------------


def test_sample_picks_at_random_with_a_fixed_seed_and_blank_marks(repo, tmp_path):
    grades = tmp_path / "grades.csv"
    g.append_rows(grades, [g.complete(good_row(k), "p", "m") for k in ("a-1/2", "a-1/3")])
    review = tmp_path / "review.csv"
    g.make_sample(grades, review, g.load_proposals(repo), size=1, seed=7)
    with review.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 1
    assert rows[0]["title"] == "Titel" and rows[0]["link"].startswith("https://x/")
    assert rows[0]["area"] == "Gata, park och lekplatser"
    assert rows[0]["cost_ok"] == rows[0]["time_ok"] == rows[0]["authority_ok"] == rows[0]["area_ok"] == rows[0]["short_description_ok"] == rows[0]["keywords_ok"] == ""
    assert rows[0]["short_description"].startswith("ord ")
    again = tmp_path / "igen.csv"
    g.make_sample(grades, again, g.load_proposals(repo), size=1, seed=7)
    assert review.read_text(encoding="utf-8") == again.read_text(encoding="utf-8")


def test_sample_never_overwrites_a_review(repo, tmp_path):
    grades = tmp_path / "grades.csv"
    g.append_rows(grades, [g.complete(good_row("a-1/2"), "p", "m")])
    review = tmp_path / "review.csv"
    review.write_text("redan granskat", encoding="utf-8")
    with pytest.raises(g.RunFailed):
        g.make_sample(grades, review, g.load_proposals(repo), size=1, seed=1)


def test_agreement_per_axis_counts_only_marked_rows(tmp_path):
    review = tmp_path / "review.csv"
    with review.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["key", "cost_ok", "time_ok", "authority_ok"])
        w.writeheader()
        w.writerow({"key": "1", "cost_ok": "ja", "time_ok": "nej", "authority_ok": "ja"})
        w.writerow({"key": "2", "cost_ok": "nej", "time_ok": "nej", "authority_ok": "ja"})
        w.writerow({"key": "3", "cost_ok": "", "time_ok": "ja", "authority_ok": "Ja"})
    assert g.agreement(review) == {
        "cost": (1, 2),
        "time": (1, 3),
        "authority": (3, 3),
        "area": (0, 0),
        "short_description": (0, 0),
        "keywords": (0, 0),
    }


def test_agreement_refuses_marks_other_than_ja_or_nej(tmp_path):
    review = tmp_path / "review.csv"
    review.write_text("key,cost_ok,time_ok,authority_ok\n1,kanske,,\n", encoding="utf-8")
    with pytest.raises(g.RunFailed):
        g.agreement(review)


# --- refusing input that would waste calls or results --------------------


@pytest.mark.parametrize("over", [{"batch_size": 0}, {"batch_size": -1}, {"max_attempts": 0}])
def test_non_positive_batch_or_attempts_is_refused_before_any_call(repo, tmp_path, over):
    with pytest.raises(g.RunFailed):
        run_with(repo, tmp_path, [], **over)


def test_agreement_refuses_a_missing_review(tmp_path):
    with pytest.raises(g.RunFailed, match="review.csv"):
        g.agreement(tmp_path / "review.csv")


# --- Gäller --------------------------------------------------------------


def write_areas(tmp_path, labels):
    path = tmp_path / "galler.json"
    path.write_text(json.dumps([{"label": l, "created_at": "x"} for l in labels]), encoding="utf-8")
    return path


def test_areas_labels_are_read_in_order(tmp_path):
    assert g.load_areas(write_areas(tmp_path, ["B", "A"])) == ["B", "A"]


@pytest.mark.parametrize("labels", [[], ["A", ""], ["A", "A"]])
def test_areas_without_usable_labels_is_refused(tmp_path, labels):
    with pytest.raises(g.RunFailed):
        g.load_areas(write_areas(tmp_path, labels))


def test_the_committed_areas_file_loads():
    assert "Övrigt/Annat" in g.load_areas()


def test_prompt_id_changes_with_the_areas_file(tmp_path):
    sources = tmp_path / "sources.csv"
    sources.write_text("id\n", encoding="utf-8")
    a = g.prompt_id("P", sources, write_areas(tmp_path, ["A"]))
    b = g.prompt_id("P", sources, write_areas(tmp_path, ["A", "B"]))
    assert a != b


# --- the short_description ---------------------------------------------------------


def test_short_description_of_20_and_40_words_passes():
    for n in (20, 40):
        row = good_row("a-1/2", short_description=" ".join(["ord"] * n))
        assert g.check_row(row, {"a-1/2": True}, SOURCES, AREAS) == []


def test_goteborg_gets_no_short_description():
    f = g.Proposal("goteborg-1480", "Göteborg", 1000, "7", "T", "Sammanfattning från Göteborg", 5, "")
    assert not f.needs_short_description
    assert json.loads(g.batch_text([f], []))["proposals"][0]["describe"] is False
    row = good_row("goteborg-1480/7", short_description="")
    assert g.check_row(row, {"goteborg-1480/7": False}, SOURCES, AREAS) == []
    row = good_row("goteborg-1480/7")
    assert g.check_row(row, {"goteborg-1480/7": False}, SOURCES, AREAS) != []


# --- keywords -----------------------------------------------------------


def test_keywords_given_as_a_list_are_stored_joined():
    row = g.normalise({"keywords": [" rondell ", "hastighetsbegränsning"]})
    assert row["keywords"] == "rondell; hastighetsbegränsning"


@pytest.mark.parametrize("words", ["skolmat", "skolmat; lekplats; cykelväg", "fri parkering"])
def test_one_to_three_short_lowercase_keywords_pass(words):
    assert g.check_row(good_row("a-1/2", keywords=words), {"a-1/2": True}, SOURCES, AREAS) == []


@pytest.mark.parametrize(
    "words",
    [
        "",
        "a; b; c; d",
        "Skolmat",
        "skolmat; skolmat",
        "gång och cykelväg",
        "skolmat; ",
        "gata, park och lekplatser",  # a Gäller label repeated
    ],
)
def test_keywords_off_the_rules_fail(words):
    assert g.check_row(good_row("a-1/2", keywords=words), {"a-1/2": True}, SOURCES, AREAS) != []


def test_vocabulary_is_the_most_used_keywords_first(tmp_path):
    grades = tmp_path / "grades.csv"
    g.append_rows(grades, [
        g.complete(good_row("a-1/1", keywords="rondell; skolmat"), "p", "m"),
        g.complete(good_row("a-1/2", keywords="skolmat"), "p", "m"),
        g.complete(good_row("a-1/3", keywords="bad"), "p", "m"),
    ])
    assert g.vocabulary(grades) == ["skolmat", "bad", "rondell"]
    assert g.vocabulary(grades, limit=1) == ["skolmat"]
    assert g.vocabulary(tmp_path / "saknas.csv") == []


def test_each_batch_gets_the_keywords_used_so_far(repo, tmp_path):
    _, calls, _ = run_with(
        repo, tmp_path,
        [[good_row("a-1/2", keywords="rondell")], [good_row("a-1/3")]],
    )
    assert json.loads(calls[0])["keywords_so_far"] == []
    assert json.loads(calls[1])["keywords_so_far"] == ["rondell"]


# --- merging Nyckelord ---------------------------------------------------


def graded_with(tmp_path, *word_lists):
    grades = tmp_path / "grades.csv"
    g.append_rows(grades, [
        g.complete(good_row(f"a-1/{i}", keywords=w), "p", "m") for i, w in enumerate(word_lists)
    ])
    return grades


def merge_with(tmp_path, grades, answer):
    sent = []

    def ask(system, text):
        sent.append(json.loads(text))
        return json.dumps(answer), "fake-model"

    out = tmp_path / "keyword-merges.csv"
    g.propose_merges(grades, out, system="SLA", ask=ask)
    return sent, read_csv(out)


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_merge_sends_each_distinct_keywords_with_its_count(tmp_path):
    grades = graded_with(tmp_path, "hastighetsbegränsning; rondell", "fartgräns", "hastighetsbegränsning")
    sent, _ = merge_with(tmp_path, grades, [])
    assert sent == [[
        {"keyword": "hastighetsbegränsning", "count": 2},
        {"keyword": "fartgräns", "count": 1},
        {"keyword": "rondell", "count": 1},
    ]]


def test_merge_writes_every_word_with_its_target_for_review(tmp_path):
    grades = graded_with(tmp_path, "hastighetsbegränsning", "fartgräns", "rondell")
    _, rows = merge_with(tmp_path, grades, [
        {"keyword": "fartgräns", "merged_into": "hastighetsbegränsning"},
    ])
    assert rows == [
        {"keyword": "fartgräns", "count": "1", "merged_into": "hastighetsbegränsning", "reviewed": ""},
        {"keyword": "hastighetsbegränsning", "count": "1", "merged_into": "hastighetsbegränsning", "reviewed": ""},
        {"keyword": "rondell", "count": "1", "merged_into": "rondell", "reviewed": ""},
    ]


@pytest.mark.parametrize(
    "answer",
    [
        [{"keyword": "fartgräns", "merged_into": "ny påhittad"}],  # target not among the words
        [{"keyword": "fartgräns", "merged_into": "rondell"},
         {"keyword": "rondell", "merged_into": "hastighetsbegränsning"}],  # a chain
    ],
)
def test_a_merge_into_an_unknown_word_or_a_chain_keeps_the_word(tmp_path, answer):
    grades = graded_with(tmp_path, "hastighetsbegränsning", "fartgräns", "rondell")
    _, rows = merge_with(tmp_path, grades, answer)
    targets = {r["keyword"]: r["merged_into"] for r in rows}
    assert targets["fartgräns"] == "fartgräns"


def test_merge_never_overwrites_a_merge_file(tmp_path):
    grades = graded_with(tmp_path, "rondell")
    out = tmp_path / "keyword-merges.csv"
    out.write_text("redan granskad", encoding="utf-8")
    with pytest.raises(g.RunFailed):
        g.propose_merges(grades, out, system="S", ask=lambda s, t: ("[]", "m"))


def test_merge_needs_grades(tmp_path):
    with pytest.raises(g.RunFailed):
        g.propose_merges(tmp_path / "grades.csv", tmp_path / "ut.csv", system="S", ask=lambda s, t: ("[]", "m"))


@pytest.mark.parametrize("text", ["inga sammanslagningar", "[{trasig", '{"keywords": "x"}'])
def test_an_unreadable_merge_answer_stops_before_writing(tmp_path, text):
    grades = graded_with(tmp_path, "rondell")
    out = tmp_path / "keyword-merges.csv"
    with pytest.raises(g.RunFailed):
        g.propose_merges(grades, out, system="S", ask=lambda s, t: (text, "m"))
    assert not out.exists()


def test_an_empty_merge_answer_keeps_every_word(tmp_path):
    grades = graded_with(tmp_path, "rondell")
    _, rows = merge_with(tmp_path, grades, [])
    assert rows[0]["merged_into"] == "rondell"


def test_the_agreement_report_names_each_field_in_swedish(tmp_path):
    out = tmp_path / "agreement.csv"
    g.write_agreement({axis: (1, 2) for axis in g.REVIEWED}, out)

    with out.open(encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f))

    assert rows[0] == ["axis", "marked", "yes", "share_yes"]
    assert [r[0] for r in rows[1:]] == ["kostnad", "tid", "Rådighet", "Gäller", "Kortbeskrivning", "Nyckelord"]
