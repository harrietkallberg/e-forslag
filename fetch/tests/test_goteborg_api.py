import pytest
import requests

from goteborg_api import (
    API_URL,
    detail_url,
    fetch_details,
    fetch_listed,
    page_body,
    parse_matters,
)


class Response:
    def __init__(self, json_data=None, text="", status=200):
        self._json = json_data
        self.text = text
        self.status_code = status

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code}", response=self)


class Http:
    """Answers each URL from a list of responses; an unknown page is the wrong feed."""

    def __init__(self, answers):
        self.answers = {url: list(responses) for url, responses in answers.items()}
        self.asked = []

    def __call__(self, url, headers=None, timeout=None):
        self.asked.append((url, headers))
        answers = self.answers.get(url)
        answer = answers.pop(0) if answers else Response(text="<h1>Ogiltigt ärende</h1>")
        if isinstance(answer, Exception):
            raise answer
        return answer


def no_sleep(seconds):
    pass


MATTER = {
    "MatterId": 13738,
    "Rubrik": "Kamera i Slottskogens ishall ",
    "Sammanfattning": "Jag önskar att ni installerar en kamera",
    "Slutdatum": "2027-03-04T00:00:00",
    "Status": "Samlar underskrifter",
    "Lämnas_till": "Idrotts- och föreningsnämnden",
    "Resultat": "",
    "Röster": "30",
    "Gäller": "Kultur och fritid",
}


def field(label, value_html):
    return (
        f'<div class="field GenericField"><div class="title">\n  {label}\n</div>'
        f'<div class="value">{value_html}</div></div>'
    )


PAGE = (
    "<html><body>"
    + field("Rubrik", "Förbud för budmopeder")
    + field("Registrerat av", "Anna Pålsson (Mina Sidor)")
    + field("Hela förslaget", "<div>Första stycket.<br>Andra stycket.</div>")
    + "</body></html>"
)


def test_matters_become_forslag_fields():
    archived = {**MATTER, "MatterId": 1, "Status": "Godkänd arkiverad", "Resultat": "Genomförs ej"}

    assert parse_matters([MATTER, archived, {"Rubrik": "no id"}, "junk"]) == [
        {
            "id": "13738",
            "title": "Kamera i Slottskogens ishall ",
            "end_date": "2027-03-04",
            "votes": 30,
            "etikett": "",
            "voting_open": True,
            "recipient": "Idrotts- och föreningsnämnden",
            "status": "Samlar underskrifter",
        },
        {
            "id": "1",
            "title": "Kamera i Slottskogens ishall ",
            "end_date": "2027-03-04",
            "votes": 30,
            "etikett": "Genomförs ej",
            "voting_open": False,
            "recipient": "Idrotts- och föreningsnämnden",
            "status": "Godkänd arkiverad",
        },
    ]


def test_the_api_is_called_once_with_the_key():
    http = Http({API_URL: [Response({"Matter": [MATTER]})]})

    listed = fetch_listed("secret", http_get=http, sleep=no_sleep)

    assert [item["id"] for item in listed] == ["13738"]
    assert http.asked == [(API_URL, {"x-apikey": "secret"})]


@pytest.mark.parametrize("api_key", [None, ""])
def test_a_missing_key_raises_without_calling_the_api(api_key):
    http = Http({})

    with pytest.raises(ValueError, match="GOTEBORG_API_KEY"):
        fetch_listed(api_key, http_get=http, sleep=no_sleep)
    assert http.asked == []


@pytest.mark.parametrize(
    "answer",
    [
        Response(status=401),
        Response({"Error": "nope"}),
        Response([MATTER]),
        Response({"Matter": [{"Rubrik": "no id"}]}),
    ],
)
def test_a_failed_or_unusable_answer_raises(answer):
    http = Http({API_URL: [answer]})

    with pytest.raises(Exception):
        fetch_listed("key", http_get=http, sleep=no_sleep)
    assert len(http.asked) == 1


def test_a_transient_failure_is_asked_again():
    http = Http({API_URL: [requests.ConnectionError("refused"), Response({"Matter": [MATTER]})]})
    waits = []

    listed = fetch_listed("key", http_get=http, sleep=waits.append)

    assert len(listed) == 1
    assert waits == [2]


def test_an_empty_api_answer_lists_nothing():
    http = Http({API_URL: [Response({"Matter": []})]})

    assert fetch_listed("key", http_get=http, sleep=no_sleep) == []


@pytest.mark.parametrize(
    "status, feed_id",
    [("Samlar underskrifter", 1), ("Godkänd arkiverad", 2), ("Inväntar beslut från nämnd", 3)],
)
def test_the_body_is_read_from_the_page_its_status_names(status, feed_id):
    http = Http({detail_url(feed_id, "7"): [Response(text=PAGE)]})

    details = fetch_details("7", status, http_get=http, sleep=no_sleep)

    assert details == {"body": "Första stycket.\nAndra stycket.", "attachments": []}
    assert [url for url, _ in http.asked] == [detail_url(feed_id, "7")]


def test_an_unknown_status_tries_each_page_in_turn():
    http = Http({detail_url(2, "7"): [Response(text=PAGE)]})

    details = fetch_details("7", "Ny status", http_get=http, sleep=no_sleep)

    assert details["body"] == "Första stycket.\nAndra stycket."
    assert [url for url, _ in http.asked] == [detail_url(1, "7"), detail_url(3, "7"), detail_url(2, "7")]


def test_an_unknown_status_on_no_page_raises():
    http = Http({})

    with pytest.raises(ValueError, match="Hela förslaget"):
        fetch_details("7", "Ny status", http_get=http, sleep=no_sleep)
    assert len(http.asked) == 3


def test_a_page_without_its_body_label_raises():
    renamed = field("Förslaget i sin helhet", "Text")
    http = Http({detail_url(2, "7"): [Response(text=renamed)]})

    with pytest.raises(ValueError):
        fetch_details("7", "Godkänd arkiverad", http_get=http, sleep=no_sleep)


def test_a_failing_page_raises_its_error():
    http = Http({detail_url(2, "7"): [Response(status=500)]})

    with pytest.raises(requests.HTTPError):
        fetch_details("7", "Godkänd arkiverad", http_get=http, sleep=no_sleep)


def test_an_empty_body_under_its_label_is_no_body():
    http = Http({detail_url(2, "7"): [Response(text=field("Hela förslaget", " "))]})

    assert fetch_details("7", "Godkänd arkiverad", http_get=http, sleep=no_sleep) == {
        "body": None,
        "attachments": [],
    }


def test_only_the_body_is_read_never_the_submitter():
    assert page_body(PAGE) == "Första stycket.\nAndra stycket."
    assert page_body(field("Registrerat av", "Anna Pålsson")) is None
