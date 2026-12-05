import pytest

from merge import merge


def stored_forslag(**overrides):
    forslag = {
        "id": "1",
        "title": "Fler bänkar",
        "body": "Det behövs fler bänkar.",
        "recipient": None,
        "end_date": "2024-09-01",
        "votes": 10,
        "etikett": "Utreds",
        "voting_open": False,
        "link": "https://k.se/forslag/show/1",
        "attachments": [{"name": "a.pdf", "url": "https://k.se/forslag/file/1/0"}],
    }
    return {**forslag, **overrides}


def listed(**overrides):
    item = {
        "id": "1",
        "title": "Fler bänkar",
        "end_date": "2024-09-01",
        "votes": 10,
        "etikett": "Utreds",
        "voting_open": False,
    }
    return {**item, **overrides}


class Details:
    def __init__(self, answers=None, fail=()):
        self.answers = answers or {}
        self.fail = set(fail)
        self.asked = []

    def __call__(self, forslag_id):
        self.asked.append(forslag_id)
        if forslag_id in self.fail:
            raise ConnectionError("down")
        return self.answers.get(
            forslag_id, {"body": f"Text {forslag_id}", "attachments": []}
        )


def run_merge(stored, items, details=None, previous="2026-12-04"):
    return merge(
        stored,
        items,
        link_for=lambda i: f"https://k.se/forslag/show/{i}",
        fetch_details=details or Details(),
        previous_senast_hamtad=previous,
    )


def test_a_new_forslag_is_added_with_its_details():
    details = Details({"2": {"body": "Ny text", "attachments": [{"name": "b", "url": "u"}]}})

    merged, failed = run_merge([], [listed(id="2", voting_open=True, etikett=None)], details)

    assert merged == [
        {
            "id": "2",
            "title": "Fler bänkar",
            "body": "Ny text",
            "recipient": None,
            "end_date": "2024-09-01",
            "votes": 10,
            "etikett": None,
            "voting_open": True,
            "link": "https://k.se/forslag/show/2",
            "attachments": [{"name": "b", "url": "u"}],
        }
    ]
    assert failed == []


def test_a_listed_forslag_gets_the_listed_fields_updated():
    item = listed(title="Ny titel", votes=99, etikett="Beslutat", end_date="2025-01-01")

    merged, _ = run_merge([stored_forslag()], [item])

    assert merged == [
        stored_forslag(title="Ny titel", votes=99, etikett="Beslutat", end_date="2025-01-01")
    ]


def test_a_closed_forslag_keeps_its_stored_details_without_a_fetch():
    details = Details()

    merged, _ = run_merge([stored_forslag()], [listed()], details)

    assert details.asked == []
    assert merged == [stored_forslag()]


@pytest.mark.parametrize(
    "stored_open, listed_open", [(True, True), (True, False), (False, True)]
)
def test_an_open_or_just_closed_forslag_gets_its_details_again(stored_open, listed_open):
    details = Details({"1": {"body": "Ändrad", "attachments": []}})

    merged, _ = run_merge(
        [stored_forslag(voting_open=stored_open)], [listed(voting_open=listed_open)], details
    )

    assert details.asked == ["1"]
    assert merged[0]["body"] == "Ändrad"
    assert merged[0]["attachments"] == []


def test_a_failed_detail_fetch_keeps_the_stored_details():
    merged, failed = run_merge(
        [stored_forslag(voting_open=True)],
        [listed(voting_open=True, votes=11)],
        Details(fail={"1"}),
    )

    assert failed == ["1"]
    assert merged == [stored_forslag(voting_open=True, votes=11, details_pending=True)]


def test_a_new_forslag_whose_details_fail_is_still_added():
    merged, failed = run_merge([], [listed(id="2")], Details(fail={"2"}))

    assert failed == ["2"]
    assert merged[0]["id"] == "2"
    assert merged[0]["body"] is None
    assert merged[0]["attachments"] == []
    assert merged[0]["details_pending"] is True


def test_a_closed_forslag_with_details_pending_is_fetched_again():
    details = Details({"1": {"body": "Svar", "attachments": []}})

    merged, failed = run_merge(
        [stored_forslag(details_pending=True)], [listed()], details
    )

    assert details.asked == ["1"]
    assert failed == []
    assert merged == [stored_forslag(body="Svar", attachments=[])]


def test_details_pending_stays_while_the_fetch_keeps_failing():
    merged, _ = run_merge(
        [stored_forslag(details_pending=True)], [listed()], Details(fail={"1"})
    )

    assert merged == [stored_forslag(details_pending=True)]


def test_a_just_closed_forslag_whose_details_fail_is_retried_next_night():
    first, _ = run_merge(
        [stored_forslag(voting_open=True)], [listed()], Details(fail={"1"})
    )
    details = Details({"1": {"body": "Beslut", "attachments": []}})

    second, _ = run_merge(first, [listed()], details)

    assert details.asked == ["1"]
    assert second == [stored_forslag(body="Beslut", attachments=[])]


def test_a_forslag_no_longer_listed_is_kept_with_the_previous_senast_hamtad():
    merged, _ = run_merge(
        [stored_forslag(), stored_forslag(id="2")], [listed()], previous="2026-12-04"
    )

    assert merged == [
        stored_forslag(),
        stored_forslag(id="2", ej_langre_listad={"last_seen": "2026-12-04"}),
    ]


def test_a_forslag_already_unlisted_keeps_its_first_last_seen_date():
    gone = stored_forslag(id="2", ej_langre_listad={"last_seen": "2026-01-01"})

    merged, _ = run_merge([stored_forslag(), gone], [listed()], previous="2026-12-04")

    assert merged[1] == gone


def test_a_forslag_unlisted_before_any_senast_hamtad_has_no_last_seen_date():
    merged, _ = run_merge([stored_forslag(), stored_forslag(id="2")], [listed()], previous=None)

    assert merged[1]["ej_langre_listad"] == {"last_seen": None}


def test_a_forslag_listed_again_loses_the_mark():
    gone = stored_forslag(ej_langre_listad={"last_seen": "2026-01-01"})

    merged, _ = run_merge([gone], [listed()])

    assert merged == [stored_forslag()]


def test_a_forslag_in_both_feeds_counts_once():
    merged, _ = run_merge(
        [], [listed(voting_open=True, etikett=None), listed(etikett="Utreds")]
    )

    assert len(merged) == 1
    assert merged[0]["etikett"] == "Utreds"


def test_unchanged_feeds_give_unchanged_forslag():
    stored = [
        stored_forslag(),
        stored_forslag(id="2", ej_langre_listad={"last_seen": "2026-01-01"}),
    ]

    merged, _ = run_merge(stored, [listed()])

    assert merged == stored


def test_a_listed_recipient_is_taken_and_one_the_list_lacks_is_kept():
    stored = [stored_forslag(id="1", recipient="Nämnd A"), stored_forslag(id="2", recipient="Nämnd B")]
    items = [listed(id="1", recipient="Nämnd C"), listed(id="2")]

    merged, _ = run_merge(stored, items)

    assert {f["id"]: f["recipient"] for f in merged} == {"1": "Nämnd C", "2": "Nämnd B"}


def test_fields_beyond_the_forslag_fields_are_not_stored():
    merged, _ = run_merge([], [listed(status="Samlar underskrifter")])

    assert "status" not in merged[0]
