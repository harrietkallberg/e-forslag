from convert_backup import convert


def backup_of(**municipalities):
    return {"municipalities": municipalities, "unresolved_safe_names": []}


def standard_entry(**overrides):
    entry = {
        "base_url": "https://e-tjanster.ange.se/forslag/",
        "proper_name": "Ånge",
        "provider": "url",
        "service_number": "428",
        "voting_threshold": 15,
        "voting_threshold_manually_verified": False,
    }
    return {**entry, **overrides}


def test_a_standard_kommun_is_carried_over_unchanged():
    [kommun] = convert(backup_of(**{"ange-2260": standard_entry()}))

    assert kommun == {
        "id": "ange-2260",
        "name": "Ånge",
        "provider": "standard",
        "base_url": "https://e-tjanster.ange.se/forslag/",
        "service_number": "428",
        "troskel": {"votes": 15, "kind": "uppskattad"},
    }


def test_a_manually_verified_threshold_becomes_a_verifierad_troskel():
    [kommun] = convert(
        backup_of(
            **{
                "atvidaberg-561": standard_entry(
                    voting_threshold=40, voting_threshold_manually_verified=True
                )
            }
        )
    )

    assert kommun["troskel"] == {"votes": 40, "kind": "verifierad"}


def test_a_threshold_of_zero_means_no_troskel():
    [kommun] = convert(
        backup_of(**{"arvidsjaur-2505": standard_entry(voting_threshold=0)})
    )

    assert "troskel" not in kommun


def test_goteborg_has_no_base_url_or_service_number():
    [kommun] = convert(
        backup_of(
            **{
                "goteborg-1480": {
                    "base_url": None,
                    "proper_name": "Göteborg",
                    "provider": "api",
                    "service_number": None,
                    "voting_threshold": 200,
                    "voting_threshold_manually_verified": True,
                }
            }
        )
    )

    assert kommun == {
        "id": "goteborg-1480",
        "name": "Göteborg",
        "provider": "goteborg",
        "troskel": {"votes": 200, "kind": "verifierad"},
    }


def test_kommuner_come_out_sorted_by_id():
    kommuner = convert(
        backup_of(
            **{
                "boden-2582": standard_entry(),
                "ange-2260": standard_entry(),
                "are-2321": standard_entry(),
            }
        )
    )

    assert [k["id"] for k in kommuner] == ["ange-2260", "are-2321", "boden-2582"]
