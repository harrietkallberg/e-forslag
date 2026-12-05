import json

import pytest

import forslag as forslag_files
import goteborg_api
import kommuner as kommun_list
import nightly_fetch
from nightly_fetch import Provider, run


def kommun(kommun_id, **extra):
    return {
        "id": kommun_id,
        "name": kommun_id.title(),
        "provider": "standard",
        "base_url": f"https://{kommun_id}.se/forslag/",
        "service_number": "1",
        **extra,
    }


GOTEBORG = {"id": "goteborg-1480", "name": "Göteborg", "provider": "goteborg"}


def stored(forslag_id, **extra):
    return {
        "id": forslag_id,
        "title": f"Förslag {forslag_id}",
        "body": "Text",
        "recipient": None,
        "end_date": "2024-01-01",
        "votes": 5,
        "etikett": "Utreds",
        "voting_open": False,
        "link": f"https://a.se/forslag/show/{forslag_id}",
        "attachments": [],
        **extra,
    }


def listed(forslag_id, **extra):
    item = {k: stored(forslag_id)[k] for k in ("id", "title", "end_date", "votes", "etikett", "voting_open")}
    return {**item, **extra}


@pytest.fixture
def data(tmp_path):
    class Data:
        kommuner_path = tmp_path / "kommuner.json"
        forslag_dir = tmp_path / "forslag"

        def setup(self, kommuner, files):
            kommun_list.write(kommuner, self.kommuner_path)
            for kommun_id, forslag in files.items():
                forslag_files.write(kommun_id, forslag, self.forslag_dir)

        def kommuner(self):
            return {k["id"]: k for k in kommun_list.load(self.kommuner_path)}

        def forslag(self, kommun_id):
            return forslag_files.load(kommun_id, self.forslag_dir)

        def raw(self, kommun_id):
            return forslag_files.path_for(kommun_id, self.forslag_dir).read_bytes()

        def run(self, feeds, today="2026-12-05", details=None, providers=None):
            def fetch_listed(k):
                answer = feeds[k["id"]]
                if isinstance(answer, Exception):
                    raise answer
                return answer

            def fetch_details(k, item):
                if details is None:
                    return {"body": "Ny", "attachments": []}
                return details(k["base_url"], item["id"])

            standard = Provider(
                fetch_listed=fetch_listed,
                fetch_details=fetch_details,
                link_for=nightly_fetch.STANDARD.link_for,
            )
            return run(
                today=today,
                providers=providers or {"standard": standard},
                kommuner_path=self.kommuner_path,
                forslag_dir=self.forslag_dir,
            )

    return Data()


def test_a_successful_kommun_is_merged_and_gets_todays_senast_hamtad(data):
    data.setup(
        [kommun("a", senast_hamtad="2026-12-04")],
        {"a": [stored("1"), stored("2")]},
    )

    result = data.run({"a": [listed("1", votes=7), listed("3", voting_open=True)]})

    assert result.succeeded
    assert data.kommuner()["a"]["senast_hamtad"] == "2026-12-05"
    by_id = {f["id"]: f for f in data.forslag("a")}
    assert by_id["1"]["votes"] == 7
    assert by_id["2"]["ej_langre_listad"] == {"last_seen": "2026-12-04"}
    assert by_id["3"]["body"] == "Ny"
    assert by_id["3"]["link"] == "https://a.se/forslag/show/3"


class GoteborgHttp:
    """Göteborg's API and pages: answers by URL, with a body on the right feed only."""

    def __init__(self, matters, pages=None):
        self.matters = matters
        self.pages = pages or {}
        self.asked = []

    def __call__(self, url, headers=None, timeout=None):
        self.asked.append(url)
        if url == goteborg_api.API_URL:
            if isinstance(self.matters, Exception):
                raise self.matters
            return FakeResponse(json_data={"Matter": self.matters})
        return FakeResponse(text=self.pages.get(url, "<h1>Ogiltigt ärende</h1>"))


class FakeResponse:
    def __init__(self, json_data=None, text=""):
        self._json = json_data
        self.text = text

    def json(self):
        return self._json

    def raise_for_status(self):
        pass


def body_page(body):
    return (
        '<div class="field"><div class="title">Registrerat av</div>'
        '<div class="value">Anna A</div></div>'
        '<div class="field"><div class="title">Hela förslaget</div>'
        f'<div class="value">{body}</div></div>'
    )


def matter(forslag_id, status="Godkänd arkiverad", **extra):
    return {
        "MatterId": int(forslag_id),
        "Rubrik": f"Förslag {forslag_id}",
        "Slutdatum": "2024-01-01T00:00:00",
        "Röster": "5",
        "Resultat": "Utreds",
        "Status": status,
        "Lämnas_till": "Trafiknämnden",
        "Registrerat_av": "Anna A",
        **extra,
    }


def goteborg_stored(forslag_id, **extra):
    return stored(forslag_id, recipient="Trafiknämnden", link=None, **extra)


def run_goteborg(data, http, api_key="key"):
    provider = nightly_fetch.goteborg(api_key, http_get=http, sleep=lambda seconds: None)
    return data.run({}, providers={"goteborg": provider})


def test_goteborg_is_merged_from_its_api_and_detail_pages(data):
    data.setup(
        [{**GOTEBORG, "senast_hamtad": "2026-12-04"}],
        {"goteborg-1480": [goteborg_stored("1"), goteborg_stored("2")]},
    )
    http = GoteborgHttp(
        [matter("1", Röster="9"), matter("3", status="Samlar underskrifter")],
        {goteborg_api.detail_url(1, "3"): body_page("Ny text")},
    )

    result = run_goteborg(data, http)

    assert result.succeeded
    assert data.kommuner()["goteborg-1480"]["senast_hamtad"] == "2026-12-05"
    by_id = {f["id"]: f for f in data.forslag("goteborg-1480")}
    assert by_id["1"]["votes"] == 9
    assert by_id["2"]["ej_langre_listad"] == {"last_seen": "2026-12-04"}
    assert by_id["3"] == {
        "id": "3",
        "title": "Förslag 3",
        "body": "Ny text",
        "recipient": "Trafiknämnden",
        "end_date": "2024-01-01",
        "votes": 5,
        "etikett": "Utreds",
        "voting_open": True,
        "link": None,
        "attachments": [],
    }
    # Only the open Förslag's page was asked for; the closed one keeps its body.
    assert http.asked == [goteborg_api.API_URL, goteborg_api.detail_url(1, "3")]


@pytest.mark.parametrize("api_key, matters", [(None, []), ("key", ConnectionError("down"))])
def test_goteborg_without_its_key_or_api_keeps_its_file_and_senast_hamtad(
    data, api_key, matters
):
    data.setup(
        [{**GOTEBORG, "senast_hamtad": "2026-12-01"}],
        {"goteborg-1480": [goteborg_stored("1")]},
    )
    before = data.raw("goteborg-1480")
    http = GoteborgHttp(matters)

    result = run_goteborg(data, http, api_key=api_key)

    assert [o.kommun_id for o in result.failed] == ["goteborg-1480"]
    assert data.raw("goteborg-1480") == before
    assert data.kommuner()["goteborg-1480"]["senast_hamtad"] == "2026-12-01"


def test_a_goteborg_page_without_its_body_label_keeps_the_stored_body(data):
    data.setup([GOTEBORG], {"goteborg-1480": [goteborg_stored("1", voting_open=True)]})
    http = GoteborgHttp(
        [matter("1", status="Samlar underskrifter")],
        {goteborg_api.detail_url(1, "1"): "<div class='field'>Ombyggd sida</div>"},
    )

    result = run_goteborg(data, http)

    assert result.succeeded
    assert result.outcomes[0].failed_details == ["1"]
    assert data.forslag("goteborg-1480")[0]["body"] == "Text"
    assert data.forslag("goteborg-1480")[0]["details_pending"] is True


def test_unchanged_goteborg_api_leaves_its_file_unchanged(data):
    data.setup([GOTEBORG], {"goteborg-1480": [goteborg_stored("1")]})
    before = data.raw("goteborg-1480")
    http = GoteborgHttp([matter("1")])

    run_goteborg(data, http)

    assert data.raw("goteborg-1480") == before
    assert http.asked == [goteborg_api.API_URL]


def test_a_kommun_with_an_unknown_provider_fails(data):
    data.setup([kommun("a", provider="okand")], {})

    result = data.run({})

    assert result.failed[0].error == "unknown provider 'okand'"


@pytest.mark.parametrize("feed", [ConnectionError("down"), []])
def test_a_failed_kommun_keeps_its_file_and_senast_hamtad(data, feed):
    data.setup(
        [kommun("a", senast_hamtad="2026-12-01"), kommun("b"), kommun("c"), kommun("d")],
        {"a": [stored("1")]},
    )
    before = data.raw("a")

    result = data.run({"a": feed, "b": [listed("1")], "c": [listed("1")], "d": [listed("1")]})

    assert [o.kommun_id for o in result.failed] == ["a"]
    assert data.raw("a") == before
    assert data.kommuner()["a"]["senast_hamtad"] == "2026-12-01"
    assert data.kommuner()["b"]["senast_hamtad"] == "2026-12-05"
    assert result.succeeded


def test_a_kommun_with_no_forslag_anywhere_succeeds_without_a_file(data):
    data.setup([kommun("a")], {})

    result = data.run({"a": []})

    assert result.succeeded
    assert data.kommuner()["a"]["senast_hamtad"] == "2026-12-05"
    assert not forslag_files.path_for("a", data.forslag_dir).exists()


def test_a_failed_detail_page_does_not_fail_the_kommun(data):
    data.setup([kommun("a")], {"a": [stored("1", voting_open=True)]})

    def details(base_url, forslag_id):
        raise TimeoutError("slow")

    result = data.run({"a": [listed("1", voting_open=True)]}, details=details)

    assert result.succeeded
    assert result.outcomes[0].failed_details == ["1"]
    assert data.forslag("a") == [stored("1", voting_open=True, details_pending=True)]
    assert "details failed for 1" in result.summary()


def test_more_than_a_third_failing_fails_the_run_but_writes_the_rest(data):
    data.setup([kommun("a"), kommun("b"), kommun("c")], {})

    result = data.run({"a": ConnectionError("x"), "b": ConnectionError("y"), "c": [listed("1")]})

    assert not result.succeeded
    assert data.forslag("c")[0]["id"] == "1"
    assert data.kommuner()["c"]["senast_hamtad"] == "2026-12-05"
    summary = result.summary()
    assert "FAILED  a: feed failed: x" in summary
    assert "More than a third" in summary


def test_exactly_a_third_failing_still_succeeds(data):
    data.setup([kommun("a"), kommun("b"), kommun("c")], {})

    result = data.run({"a": ConnectionError("x"), "b": [listed("1")], "c": [listed("1")]})

    assert result.succeeded


def test_unchanged_feeds_leave_every_forslag_file_unchanged(data):
    files = {
        "a": [stored("1"), stored("2", ej_langre_listad={"last_seen": "2026-11-01"})],
        "b": [stored("10"), stored("9")],
    }
    data.setup([kommun("a", senast_hamtad="2026-12-04"), kommun("b")], files)
    before = {k: data.raw(k) for k in files}

    def details(base_url, forslag_id):
        raise AssertionError("closed Förslag need no details")

    data.run({"a": [listed("1")], "b": [listed("9"), listed("10")]}, details=details)

    assert {k: data.raw(k) for k in files} == before
    assert {k["senast_hamtad"] for k in data.kommuner().values()} == {"2026-12-05"}


def test_the_kommun_list_stays_in_its_stable_format(data):
    data.setup([kommun("b"), kommun("a")], {})

    data.run({"a": [], "b": []})

    text = data.kommuner_path.read_bytes().decode("utf-8")
    assert text == kommun_list.render(json.loads(text))
