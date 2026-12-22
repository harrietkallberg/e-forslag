"""The public dataset: what the export keeps, drops and masks (ADR-0014)."""

import csv
import io
import json

import pytest

import hf_datasets
from forslag import render
from hf_datasets import (
    EMAIL_MASK,
    LINK_MASK,
    NAME_MASK,
    PERSONNUMMER_MASK,
    PHONE_MASK,
    check_data,
    export,
    mask,
    mask_names,
    mask_signature,
    public_contacts,
    public_forslag,
    public_kommuner,
    public_reading,
    load_takedowns,
    publish,
    read_names,
    remove_extra_files,
    text_hash,
    upload,
    REVISION_FILE,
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
        ("eller 850101 1234", f"eller {PERSONNUMMER_MASK}"),
        ("Se https://www.falun.se/sida?a=1.", f"Se {LINK_MASK}."),
        ("Se www.falun.se/parker, tack", f"Se {LINK_MASK}, tack"),
        ("Se falun.se/parker eller facebook.com/groups/parken.", f"Se {LINK_MASK} eller {LINK_MASK}."),
        ("Skriv till anna@www.foretag.se", f"Skriv till {EMAIL_MASK}"),
        ("Ring (08) 123 45 67", f"Ring {PHONE_MASK}"),
        ("Läs parkvanner.nu/haga eller bit.ly/3xYz", f"Läs {LINK_MASK} eller {LINK_MASK}"),
        ("Ring 070 - 123 45 67", f"Ring {PHONE_MASK}"),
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
        "t.ex. bänkar, m.m. och s.k. parklets",
        "Ånge kommun.Vi vill ha fler bänkar",
        "en tomt.Nu vill vi",
        "i Haga.Se skiss bifogad",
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


def test_public_forslag_drops_the_title_and_body_of_an_ej_langre_listad_forslag():
    gone = forslag(ej_langre_listad={"last_seen": "2026-11-01"})

    [public] = public_forslag([gone])

    assert public["body"] is None
    assert public["title"] is None
    assert public["ej_langre_listad"] == {"last_seen": "2026-11-01"}


def test_public_forslag_masks_the_title_and_recipient_too():
    [public] = public_forslag([forslag(title="Kontakta a@b.se", recipient="Ring 0701234567")])

    assert public["title"] == f"Kontakta {EMAIL_MASK}"
    assert public["recipient"] == f"Ring {PHONE_MASK}"


def test_public_forslag_does_not_change_its_input():
    original = forslag()

    public_forslag([original])

    assert original == forslag()


def test_public_forslag_leaves_out_a_forslag_taken_down():
    kept, gone = forslag(id="96"), forslag(id="97")

    public = public_forslag([kept, gone], "falun-2080", taken_down={"falun-2080/97"})

    assert [f["id"] for f in public] == ["96"]


def test_public_kommuner_drops_the_base_url():
    kommun = {"base_url": "https://e-tjanster.ange.se/forslag/", "id": "ange-2260", "name": "Ånge"}

    assert public_kommuner([kommun]) == [{"id": "ange-2260", "name": "Ånge"}]


def test_public_contacts_keep_an_email_whose_name_looks_like_a_domain():
    contact = {"email": "kommun.info@sala.se", "name": "Sala"}

    assert public_contacts([contact]) == [contact]


def test_public_contacts_keep_the_kommun_email_and_drop_links():
    contact = {"email": "kommun@vallentuna.se", "name": "Vallentuna", "source": "https://www.vallentuna.se/kontakt"}

    assert public_contacts([contact]) == [{"email": "kommun@vallentuna.se", "name": "Vallentuna", "source": LINK_MASK}]


def test_public_reading_drops_the_link_column_and_masks_the_cells():
    reading = "key,title,link,note\nfalun-2080/96,Ring 0701234567,https://example.se/96,ok\n"

    rows = list(csv.reader(io.StringIO(public_reading(reading))))

    assert rows == [["key", "title", "note"], ["falun-2080/96", f"Ring {PHONE_MASK}", "ok"]]


def test_public_reading_leaves_out_rows_taken_down():
    reading = "key,note\nfalun-2080/96,ok\nfalun-2080/97,borta\n"

    rows = list(csv.reader(io.StringIO(public_reading(reading, taken_down={"falun-2080/97"}))))

    assert rows == [["key", "note"], ["falun-2080/96", "ok"]]


def test_public_reading_blanks_the_title_and_summaries_of_an_ej_langre_listad_forslag():
    reading = "key,title,short_description,cost,cost_rationale\nfalun-2080/97,Parken,Vill ha en park,<100 tkr,En park kostar\n"

    rows = list(csv.reader(io.StringIO(public_reading(reading, no_body={"falun-2080/97"}))))

    assert rows[1] == ["falun-2080/97", "", "", "<100 tkr", ""]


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

    export(data_dir, out_dir, readings=[reading], card=card, taken_down=set())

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

    export(data_dir, out_dir, readings=[], card=card, taken_down=set())

    assert not (out_dir / "forslag" / "gone-1.json").exists()


def test_export_blanks_readings_of_ej_langre_listad_forslag_and_drops_taken_down_ones(tmp_path):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    gone = forslag(id="97", ej_langre_listad={"last_seen": None})
    (data_dir / "forslag" / "falun-2080.json").write_text(render([forslag(), gone, forslag(id="98")]), encoding="utf-8")
    reading = tmp_path / "grades.csv"
    reading.write_text(
        "key,short_description\nfalun-2080/96,Ett\nfalun-2080/97,Två\nfalun-2080/98,Tre\n", encoding="utf-8"
    )
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")

    export(data_dir, out_dir, readings=[reading], card=card, taken_down={"falun-2080/98"})

    public = json.loads((out_dir / "forslag" / "falun-2080.json").read_text(encoding="utf-8"))
    assert [f["id"] for f in public] == ["96", "97"]
    assert (out_dir / "readings" / "grades.csv").read_text(encoding="utf-8") == (
        "key,short_description\nfalun-2080/96,Ett\nfalun-2080/97,\n"
    )


def test_no_takedown_list_means_no_takedowns(tmp_path):
    assert load_takedowns(tmp_path / "takedowns.csv") == set()


def test_the_takedown_list_is_read_by_key(tmp_path):
    path = tmp_path / "takedowns.csv"
    path.write_text("key,requested\nfalun-2080/97,2026-12-20\n", encoding="utf-8")

    assert load_takedowns(path) == {"falun-2080/97"}


def test_export_reads_the_takedown_list_from_data(tmp_path):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    (data_dir / "takedowns.csv").write_text("key,requested\nfalun-2080/96,2026-12-20\n", encoding="utf-8")
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")

    export(data_dir, out_dir, readings=[], card=card)

    assert json.loads((out_dir / "forslag" / "falun-2080.json").read_text(encoding="utf-8")) == []


def test_check_data_refuses_an_empty_download(tmp_path):
    with pytest.raises(SystemExit):
        check_data(tmp_path)


def test_check_data_accepts_a_full_download(tmp_path):
    write_data(tmp_path)

    check_data(tmp_path)


class FakeApi:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def call(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            if name == "upload_folder":
                return type("CommitInfo", (), {"oid": "new-sha"})()
        return call


def downloaded(tmp_path):
    write_data(tmp_path)
    (tmp_path / REVISION_FILE).write_text("old-sha\n", encoding="utf-8")
    return tmp_path


def test_upload_builds_on_the_downloaded_commit_and_records_the_new_one(tmp_path):
    api = FakeApi()

    upload("msg", downloaded(tmp_path), api=api)

    [(name, _, kwargs)] = api.calls
    assert name == "upload_folder"
    assert kwargs["parent_commit"] == "old-sha"
    assert kwargs["revision"] is None
    assert kwargs["delete_patterns"] == ["forslag/*.json"]
    assert REVISION_FILE in kwargs["ignore_patterns"]
    assert (tmp_path / REVISION_FILE).read_text(encoding="utf-8") == "new-sha\n"


def test_upload_to_a_branch_creates_it_from_the_downloaded_commit(tmp_path):
    api = FakeApi()

    upload("msg", downloaded(tmp_path), branch="try-1", api=api)

    (create, _, create_kwargs), (_, _, upload_kwargs) = api.calls
    assert create == "create_branch"
    assert create_kwargs["branch"] == "try-1" and create_kwargs["revision"] == "old-sha"
    assert upload_kwargs["revision"] == "try-1"


def test_upload_refuses_without_a_download(tmp_path):
    write_data(tmp_path)

    with pytest.raises(SystemExit):
        upload("msg", tmp_path, api=FakeApi())


def test_publish_keeps_no_earlier_version(tmp_path):
    api = FakeApi()

    publish(tmp_path, api=api)

    assert [name for name, _, _ in api.calls] == ["upload_folder", "super_squash_history"]


def test_a_new_download_removes_forslag_files_the_dataset_has_dropped(tmp_path):
    write_data(tmp_path)
    (tmp_path / "forslag" / "gone-1.json").write_text("[]", encoding="utf-8")

    remove_extra_files(tmp_path, {"kommuner.json", "forslag/falun-2080.json"})

    assert sorted(p.name for p in (tmp_path / "forslag").iterdir()) == ["falun-2080.json"]


def test_the_takedown_list_may_be_saved_by_excel(tmp_path):
    path = tmp_path / "takedowns.csv"
    path.write_bytes("\ufeffkey,requested\r\n falun-2080/97 ,2026-12-20\r\n".encode("utf-8"))

    assert load_takedowns(path) == {"falun-2080/97"}


@pytest.mark.parametrize("key", ["falun-2080", "falun-2080/", "/97", "falun 2080/97", ""])
def test_a_takedown_key_that_is_not_kommun_id_slash_id_stops_the_export(tmp_path, key):
    path = tmp_path / "takedowns.csv"
    path.write_text(f"key,requested\n{key},2026-12-20\n", encoding="utf-8")

    with pytest.raises(SystemExit):
        load_takedowns(path)


def test_a_takedown_that_matches_no_forslag_stops_the_export(tmp_path):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")

    with pytest.raises(SystemExit):
        export(data_dir, out_dir, readings=[], card=card, taken_down={"falun-2080/123"})
    assert not out_dir.exists()


def test_a_takedown_whose_kommun_has_left_still_drops_its_readings(tmp_path):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    reading = tmp_path / "grades.csv"
    reading.write_text("key,short_description\nborta-1/5,Kvar i läsningen\nfalun-2080/96,Ett\n", encoding="utf-8")
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")

    export(data_dir, out_dir, readings=[reading], card=card, taken_down={"borta-1/5"})

    assert (out_dir / "readings" / "grades.csv").read_text(encoding="utf-8") == "key,short_description\nfalun-2080/96,Ett\n"


@pytest.mark.parametrize("key", ["faluun-2080/96", "Falun-2080/96", "gone-2/7"])
def test_a_takedown_nothing_holds_stops_the_export_naming_the_line_not_the_key(tmp_path, key):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    (data_dir / "takedowns.csv").write_text(f"key,requested\nfalun-2080/96,2026-12-20\n{key},2026-12-21\n", encoding="utf-8")
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")

    with pytest.raises(SystemExit) as stopped:
        export(data_dir, out_dir, readings=[], card=card)

    assert "lines [3]" in str(stopped.value)
    assert key not in str(stopped.value)


def test_a_malformed_takedown_names_the_line_not_the_key(tmp_path):
    path = tmp_path / "takedowns.csv"
    path.write_text("key,requested\nfalun 2080/97,2026-12-20\n", encoding="utf-8")

    with pytest.raises(SystemExit) as stopped:
        load_takedowns(path)

    assert "lines [2]" in str(stopped.value)
    assert "falun" not in str(stopped.value)


def test_a_takedown_marked_gone_may_match_nothing_and_still_holds_if_it_comes_back(tmp_path):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    (data_dir / "takedowns.csv").write_text(
        "key,requested,gone\ngone-2/7,2026-12-20,ja\nfalun-2080/96,2026-12-21,ja\n", encoding="utf-8"
    )
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")

    export(data_dir, out_dir, readings=[], card=card)

    assert json.loads((out_dir / "forslag" / "falun-2080.json").read_text(encoding="utf-8")) == []


def test_a_stopped_export_leaves_no_old_build_to_publish(tmp_path):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    (out_dir / "forslag").mkdir(parents=True)
    (out_dir / "forslag" / "falun-2080.json").write_text("[]", encoding="utf-8")
    (data_dir / "takedowns.csv").write_text("key,requested\nfaluun-2080/96,2026-12-20\n", encoding="utf-8")
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")

    with pytest.raises(SystemExit):
        export(data_dir, out_dir, readings=[], card=card)
    assert not out_dir.exists()


def test_a_reading_saved_with_a_bom_still_drops_taken_down_rows(tmp_path):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    reading = tmp_path / "grades.csv"
    reading.write_bytes("\ufeffkey,note\nfalun-2080/96,borta\n".encode("utf-8"))
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")

    export(data_dir, out_dir, readings=[reading], card=card, taken_down={"falun-2080/96"})

    assert (out_dir / "readings" / "grades.csv").read_text(encoding="utf-8") == "key,note\n"


def test_a_stopped_export_names_the_file_line_after_a_blank_line(tmp_path):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    (data_dir / "takedowns.csv").write_text(
        "key,requested\nfalun-2080/96,2026-12-20\n\nfaluun-2080/97,2026-12-21\n", encoding="utf-8"
    )
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")

    with pytest.raises(SystemExit) as stopped:
        export(data_dir, out_dir, readings=[], card=card)

    assert "lines [4]" in str(stopped.value)


def export_with_reading(tmp_path, reading_text):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    (data_dir / "takedowns.csv").write_text("key,requested\nfalun-2080/96,2026-12-20\n", encoding="utf-8")
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")
    reading = tmp_path / "grades.csv"
    reading.write_text(reading_text, encoding="utf-8")
    export(data_dir, out_dir, readings=[reading], card=card)
    return out_dir


def test_a_takedown_still_in_the_repos_readings_warns_naming_the_line_not_the_key(tmp_path, capsys):
    out_dir = export_with_reading(tmp_path, "key,short_description\nfalun-2080/96,Vill ha en park\n")

    warning = capsys.readouterr().out
    assert "::warning::" in warning
    assert "line 2" in warning and "grades.csv" in warning
    assert "falun-2080/96" not in warning
    # The export itself still leaves the row out.
    assert (out_dir / "readings" / "grades.csv").read_text(encoding="utf-8") == "key,short_description\n"


def test_no_warning_once_the_takedown_is_gone_from_the_repos_readings(tmp_path, capsys):
    export_with_reading(tmp_path, "key,short_description\nfalun-2080/97,Vill ha en park\n")

    assert "::warning::" not in capsys.readouterr().out


# --- names (#194) --------------------------------------------------------


@pytest.fixture(autouse=True)
def no_names_from_the_repo(monkeypatch, tmp_path):
    # The export reads docs/research/.../names.csv by default; tests start without one.
    monkeypatch.setattr(hf_datasets, "NAMES_PATH", tmp_path / "no-names.csv")


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Vi vill ha bänkar.\nMvh Anna Svensson", f"Vi vill ha bänkar.\nMvh {NAME_MASK}"),
        ("Vi vill ha bänkar.\nMed vänliga hälsningar,\nAnna\nStorgatan 4", f"Vi vill ha bänkar.\nMed vänliga hälsningar,\n{NAME_MASK}"),
        ("Tack på förhand. Mvh Jenny", f"Tack på förhand. Mvh {NAME_MASK}"),
        ("det kan lösas mvh Ella", f"det kan lösas mvh {NAME_MASK}"),
        ("bra.Mvh/Ove Ps.Ni har ju 30 km", f"bra.Mvh/{NAME_MASK}"),
        ("Klart.\nMvh,\n// Pierre", f"Klart.\nMvh,\n// {NAME_MASK}"),
        ("Klart.\nMed varma och friska hälsningar\nElisabeth", f"Klart.\nMed varma och friska hälsningar\n{NAME_MASK}"),
        ("Tänk på hamnen Med vänlig hälsning, Göran", f"Tänk på hamnen Med vänlig hälsning, {NAME_MASK}"),
        ("Hej!\nHälsar,\nHugo", f"Hej!\nHälsar,\n{NAME_MASK}"),
        (
            "Bänkar.\nMed vänlig hälsning\nMaria\n______________\nUppföljning:\nFörslaget har behandlats.",
            f"Bänkar.\nMed vänlig hälsning\n{NAME_MASK}\n______________\nUppföljning:\nFörslaget har behandlats.",
        ),
        ("soffor där.Med vänlig hälsningIngemo Kunnari", f"soffor där.Med vänlig hälsning{NAME_MASK}"),
        ("för piteborna.HälsningarGunnel", f"för piteborna.Hälsningar{NAME_MASK}"),
        ("Vi vill. MvhAnna", f"Vi vill. Mvh{NAME_MASK}"),
        ("länk&t=73sVänligenMaria Möhring", f"länk&t=73sVänligen{NAME_MASK}"),
        ("Tack!\nVänligen\nCarolin", f"Tack!\nVänligen\n{NAME_MASK}"),
        ("Klart. Vänligen, Christian Nelin", f"Klart. Vänligen, {NAME_MASK}"),
        (
            "Bänkar.\nMVH\nNegar Riahi\nPS: " + "ord " * 30,
            f"Bänkar.\nMVH\n{NAME_MASK}\nPS: " + "ord " * 30,
        ),
    ],
)
def test_mask_signature_masks_the_name_after_a_sign_off(text, expected):
    assert mask_signature(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Med vänlig hälsning.",
        "Bänkar, tack.\nMvh",
        "en person som åker runt och hälsar på dessa äldre personer",
        "infarterna till Hudiksvall med en hälsning i form av en skylt",
        "Det vore bra.\nVänligen se bifogad fil med bilder.",
        "Vänligen: Gör något snarast!",
        "vänligen kontakta mig om ni har frågor",
        "Avsluta med ?Mvh?; även om man svarar via e-postklient i telefonen. " + "ord " * 30,
    ],
)
def test_mask_signature_leaves_text_without_a_signature_alone(text):
    assert mask_signature(text) == text


def test_mask_signature_passes_none_through():
    assert mask_signature(None) is None


def test_mask_names_masks_the_positions_while_the_text_matches_its_hash():
    text = "Anna Svensson vill ha en bänk, säger Anna."
    entry = (text_hash(text), [(0, 13), (37, 41)])

    assert mask_names(text, entry) == (f"{NAME_MASK} vill ha en bänk, säger {NAME_MASK}.", False)


def test_mask_names_leaves_a_changed_text_alone_and_says_so():
    entry = (text_hash("Anna vill ha en bänk."), [(0, 4)])

    assert mask_names("Vi vill ha en bänk.", entry) == ("Vi vill ha en bänk.", True)


def test_read_names_reads_positions_by_key_and_field(tmp_path):
    path = tmp_path / "names.csv"
    path.write_text(
        "key,field,hash,spans,prompt,model,checked_on\n"
        "falun-2080/96,body,abc,0-4;10-14,p,m,2026-12-22\n"
        "falun-2080/96,title,def,,p,m,2026-12-22\n",
        encoding="utf-8",
    )

    assert read_names(path) == {
        ("falun-2080/96", "body"): ("abc", [(0, 4), (10, 14)]),
        ("falun-2080/96", "title"): ("def", []),
    }


def test_no_names_file_means_no_positions(tmp_path):
    assert read_names(tmp_path / "names.csv") == {}


def test_public_forslag_masks_names_before_the_other_masks_and_counts_stale_texts():
    body = "Anna Svensson, ring 070-123 45 67.\nMvh Anna"
    item = forslag(body=body, title="Annas förslag")
    names = {
        ("falun-2080/96", "body"): (text_hash(body), [(0, 13)]),
        ("falun-2080/96", "title"): (text_hash("ett äldre namn"), [(0, 4)]),
    }
    stale = []

    [public] = public_forslag([item], "falun-2080", names=names, stale=stale)

    assert public["body"] == f"{NAME_MASK}, ring {PHONE_MASK}.\nMvh {NAME_MASK}"
    assert public["title"] == "Annas förslag"
    assert stale == ["falun-2080/96/title"]


def test_export_masks_names_and_counts_stale_texts_without_naming_them(tmp_path, capsys):
    data_dir, out_dir = tmp_path / "data", tmp_path / "public"
    write_data(data_dir)
    body = "Anna vill ha bänkar."
    (data_dir / "forslag" / "falun-2080.json").write_text(
        render([forslag(body=body), forslag(id="97", body="Ny text")]), encoding="utf-8"
    )
    names = tmp_path / "names.csv"
    names.write_text(
        "key,field,hash,spans,prompt,model,checked_on\n"
        f"falun-2080/96,body,{text_hash(body)},0-4,p,m,2026-12-22\n"
        f"falun-2080/97,body,{text_hash('Gammal text')},0-4,p,m,2026-12-22\n",
        encoding="utf-8",
    )
    card = tmp_path / "card.md"
    card.write_text("x", encoding="utf-8")

    export(data_dir, out_dir, readings=[], card=card, taken_down=set(), names_path=names)

    public = json.loads((out_dir / "forslag" / "falun-2080.json").read_text(encoding="utf-8"))
    assert [f["body"] for f in public] == [f"{NAME_MASK} vill ha bänkar.", "Ny text"]
    out = capsys.readouterr().out
    assert "1 titles or bodies changed since the names pass" in out
    assert "falun-2080/97" not in out


def test_a_name_inside_an_email_address_or_link_is_left_for_the_whole_address_to_be_masked():
    body = "Anna Svensson, mejla anna@foretaget.se eller se annasbygg.se/om"
    # Positions for "Anna Svensson", "anna" before the @, and "anna" inside the link.
    names = {("falun-2080/96", "body"): (text_hash(body), [(0, 13), (21, 25), (46, 50)])}

    [public] = public_forslag([forslag(body=body)], "falun-2080", names=names)

    assert public["body"] == f"{NAME_MASK}, mejla {EMAIL_MASK} eller se {LINK_MASK}"
