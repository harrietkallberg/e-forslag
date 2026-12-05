import datetime

import pytest

from seed_from_neon import seed, to_forslag


def neon_row(**overrides):
    row = {
        "municipality_safe_name": "ange-2260",
        "matter_id": "12590",
        "title": "Fler bänkar i parken",
        "description": "Det behövs fler bänkar.",
        "send_to": "Kommunstyrelsen",
        "end_date": datetime.datetime(2024, 9, 1, tzinfo=datetime.timezone.utc),
        "votes": 42,
        "raw_decision": "Utreds ej, för få röster",
        "voting_active": False,
        "rostlank": "https://e-tjanster.ange.se/forslag/show/12590",
        "files": [
            {
                "name": "Karta.pdf",
                "source_url": "https://e-tjanster.ange.se/forslag/file/1/0",
            }
        ],
    }
    return {**row, **overrides}


def test_a_forslag_carries_the_kommuns_own_fields():
    assert to_forslag(neon_row()) == {
        "id": "12590",
        "title": "Fler bänkar i parken",
        "body": "Det behövs fler bänkar.",
        "recipient": "Kommunstyrelsen",
        "end_date": "2024-09-01",
        "votes": 42,
        "etikett": "Utreds ej, för få röster",
        "voting_open": False,
        "link": "https://e-tjanster.ange.se/forslag/show/12590",
        "attachments": [
            {"name": "Karta.pdf", "url": "https://e-tjanster.ange.se/forslag/file/1/0"}
        ],
    }


def test_the_etikett_is_kept_verbatim():
    forslag = to_forslag(neon_row(raw_decision="  Arkiverat  "))

    assert forslag["etikett"] == "  Arkiverat  "


def test_missing_values_stay_null():
    forslag = to_forslag(
        neon_row(
            send_to=None,
            end_date=None,
            votes=None,
            raw_decision=None,
            rostlank=None,
            files=None,
        )
    )

    assert forslag["recipient"] is None
    assert forslag["end_date"] is None
    assert forslag["votes"] is None
    assert forslag["etikett"] is None
    assert forslag["link"] is None
    assert forslag["attachments"] == []


def test_the_end_date_is_the_utc_date():
    forslag = to_forslag(
        neon_row(
            end_date=datetime.datetime(
                2024, 9, 1, 23, 30, tzinfo=datetime.timezone(datetime.timedelta(hours=-2))
            )
        )
    )

    assert forslag["end_date"] == "2024-09-02"


def test_an_attachment_keeps_only_the_kommuns_link():
    forslag = to_forslag(
        neon_row(
            files=[
                {
                    "name": "Bild.png",
                    "source_url": "https://e-tjanster.ange.se/forslag/file/2/0",
                    "storage_path": "attachments/ange-2260/12590/Bild.png",
                    "public_url": "https://storage.example/attachments/Bild.png",
                }
            ]
        )
    )

    assert forslag["attachments"] == [
        {"name": "Bild.png", "url": "https://e-tjanster.ange.se/forslag/file/2/0"}
    ]


def test_an_attachment_with_no_kommun_link_is_dropped():
    forslag = to_forslag(
        neon_row(files=[{"name": "Bild.png", "storage_path": "attachments/x.png"}])
    )

    assert forslag["attachments"] == []


def test_seeding_groups_by_kommun_and_sorts_by_id_as_numbers():
    rows = [
        neon_row(matter_id="100"),
        neon_row(municipality_safe_name="are-2321", matter_id="7"),
        neon_row(matter_id="9"),
    ]

    files = seed(rows, kommun_ids={"ange-2260", "are-2321"})

    assert {kommun_id: [f["id"] for f in forslag] for kommun_id, forslag in files.items()} == {
        "ange-2260": ["9", "100"],
        "are-2321": ["7"],
    }


def test_a_kommun_with_no_forslag_gets_no_file():
    files = seed([neon_row()], kommun_ids={"ange-2260", "boden-2582"})

    assert set(files) == {"ange-2260"}


def test_forslag_of_an_unlisted_kommun_are_refused():
    with pytest.raises(ValueError, match="okand-1"):
        seed([neon_row(municipality_safe_name="okand-1")], kommun_ids={"ange-2260"})
