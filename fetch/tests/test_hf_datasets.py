"""The public dataset: what the export keeps, drops and masks (ADR-0014)."""

import csv
import io
import json

import pytest

from forslag import render
from hf_datasets import (
    EMAIL_MASK,
    LINK_MASK,
    PERSONNUMMER_MASK,
    PHONE_MASK,
    check_data,
    export,
    mask,
    public_contacts,
    public_forslag,
    public_kommuner,
    public_reading,
)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Mejla anna.svensson@example.se om detta", f"Mejla {EMAIL_MASK} om detta"),
        ("Ring 070-123 45 67.", f"Ring {PHONE_MASK}."),
        ("Ring 08-123 456 78", f"Ring {PHONE_MASK}"),
        ("Ring +46 70 123 45 67", f"Ring {PHONE_MASK}"),
        ("Ring 0701234567", f"Ring {PHONE_MASK}"),
        ("Mitt personnummer är 850101-1234", f"Mitt personnummer är {PERSONNUMMER_MASK}"),
        ("eller 198501011234", f"eller {PERSONNUMMER_MASK}"),
        ("Se https://www.falun.se/sida?a=1.", f"Se {LINK_MASK}."),
        ("Se www.falun.se/parker, tack", f"Se {LINK_MASK}, tack"),
    ],
)
def test_mask_replaces_contact_details_and_links(text, expected):
    assert mask(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Det kostar 50 000 000 000 kronor",
        "Beslutat 2021-06-01 i fullmäktige",
        "Cirka 400 hektar och 10 000 träd",
        "År 2020 och 2021",
        "Röstningen slutar 2021-06-01, 46 röster",
        "öppet klockan 0700-0900 på vardagar",
        "riksdagen (02-10-2004) beslutade",
    ],
)
def test_mask_leaves_amounts_dates_and_years_alone(text):
    assert mask(text) == text


def test_mask_passes_none_through():
    assert mask(None) is None


def forslag(**overrides):
    base = {
        "attachments": [{"name": "bild.jpg", "url": "https://example.se/bild.jpg"}],
        "body": "Ring mig på 070-123 45 67",
        "end_date": "2021-06-01",
        "etikett": "Godkänd",
        "id": "96",
        "link": "https://service2.falun.se/forslag/show/96",
        "recipient": None,
        "title": "Färgläggning av gångtunnlar",
        "votes": 46,
        "voting_open": False,
    }
    return base | overrides


def test_public_forslag_drops_the_links_and_masks_the_text():
    [public] = public_forslag([forslag()])

    assert "link" not in public
    assert "attachments" not in public
    assert public["body"] == f"Ring mig på {PHONE_MASK}"
    assert public["title"] == "Färgläggning av gångtunnlar"
    assert public["votes"] == 46


def test_public_forslag_drops_the_body_of_an_ej_langre_listad_forslag():
    gone = forslag(ej_langre_listad={"last_seen": "2026-11-01"})

    [public] = public_forslag([gone])

    assert public["body"] is None
    assert public["ej_langre_listad"] == {"last_seen": "2026-11-01"}


def test_public_forslag_masks_the_title_and_recipient_too():
    [public] = public_forslag([forslag(title="Kontakta a@b.se", recipient="Ring 0701234567")])

    assert public["title"] == f"Kontakta {EMAIL_MASK}"
    assert public["recipient"] == f"Ring {PHONE_MASK}"


def test_public_forslag_does_not_change_its_input():
    original = forslag()

    public_forslag([original])

    assert original == forslag()


def test_public_kommuner_drops_the_base_url():
    kommun = {"base_url": "https://e-tjanster.ange.se/forslag/", "id": "ange-2260", "name": "Ånge"}

    assert public_kommuner([kommun]) == [{"id": "ange-2260", "name": "Ånge"}]


def test_public_contacts_keep_the_kommun_email_and_drop_links():
    contact = {"email": "kommun@vallentuna.se", "name": "Vallentuna", "source": "https://www.vallentuna.se/kontakt"}

    assert public_contacts([contact]) == [{"email": "kommun@vallentuna.se", "name": "Vallentuna", "source": LINK_MASK}]


def test_public_reading_drops_the_link_column_and_masks_the_cells():
    reading = "key,title,link,note\nfalun-2080/96,Ring 0701234567,https://example.se/96,ok\n"

    rows = list(csv.reader(io.StringIO(public_reading(reading))))

    assert rows == [["key", "title", "note"], ["falun-2080/96", f"Ring {PHONE_MASK}", "ok"]]


def write_data(data_dir):
    (data_dir / "forslag").mkdir(parents=True)
    (data_dir / "forslag" / "falun-2080.json").write_text(render([forslag()]), encoding="utf-8")
    kommuner = [{"base_url": "https://service2.falun.se/forslag/", "id": "falun-2080", "name": "Falun"}]
    (data_dir / "kommuner.json").write_text(json.dumps(kommuner), encoding="utf-8")
    (data_dir / "galler.json").write_text('[{"label": "Bygga och bo"}]', encoding="utf-8")
    (data_dir / "kommun-kontakt.json").write_text('[{"email": "kommun@falun.se", "name": "Falun"}]', encoding="utf-8")


def test_export_writes_the_public_dataset(tmp_path):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    reading = tmp_path / "grades.csv"
    reading.write_text("key,link\nfalun-2080/96,https://example.se\n", encoding="utf-8")
    card = tmp_path / "card.md"
    card.write_text("# Kortet\n", encoding="utf-8")

    export(data_dir, out_dir, readings=[reading], card=card)

    [public] = json.loads((out_dir / "forslag" / "falun-2080.json").read_text(encoding="utf-8"))
    assert "link" not in public
    assert json.loads((out_dir / "kommuner.json").read_text(encoding="utf-8")) == [{"id": "falun-2080", "name": "Falun"}]
    assert (out_dir / "galler.json").exists()
    assert json.loads((out_dir / "kommun-kontakt.json").read_text(encoding="utf-8"))[0]["email"] == "kommun@falun.se"
    assert (out_dir / "readings" / "grades.csv").read_text(encoding="utf-8") == "key\nfalun-2080/96\n"
    assert (out_dir / "README.md").read_text(encoding="utf-8") == "# Kortet\n"


def test_export_clears_files_left_from_an_earlier_export(tmp_path):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    (out_dir / "forslag").mkdir(parents=True)
    (out_dir / "forslag" / "gone-1.json").write_text("[]", encoding="utf-8")
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")

    export(data_dir, out_dir, readings=[], card=card)

    assert not (out_dir / "forslag" / "gone-1.json").exists()


def test_check_data_refuses_an_empty_download(tmp_path):
    with pytest.raises(SystemExit):
        check_data(tmp_path)


def test_check_data_accepts_a_full_download(tmp_path):
    write_data(tmp_path)

    check_data(tmp_path)
