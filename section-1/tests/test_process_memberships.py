from __future__ import annotations

import importlib.util
import hashlib
import sys
from datetime import date
from pathlib import Path

import polars as pl


SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"

sys.path.insert(0, str(SCRIPTS_DIR))

from modules.common import create_membership_id, is_valid_email

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "process_memberships.py"
SPEC = importlib.util.spec_from_file_location("process_memberships", SCRIPT_PATH)
process_memberships = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(process_memberships)


def test_parse_birth_date_supports_source_formats() -> None:
    assert process_memberships.parse_birth_date("1986/01/10") == date(1986, 1, 10)
    assert process_memberships.parse_birth_date("2001-09-22") == date(2001, 9, 22)
    assert process_memberships.parse_birth_date("02/27/1974") == date(1974, 2, 27)
    assert process_memberships.parse_birth_date("14-03-1973") == date(1973, 3, 14)
    assert process_memberships.parse_birth_date("") is None


def test_membership_id_uses_last_name_and_birthday_hash() -> None:
    expected_hash = hashlib.sha256("20000101".encode("utf-8")).hexdigest()[:5]
    assert create_membership_id("Doe", "20000101") == f"Doe_{expected_hash}"


def test_email_validation_allows_any_com_or_net_provider() -> None:
    assert is_valid_email("person@example.com") is True
    assert is_valid_email("person@example.net") is True
    assert is_valid_email("person@sub-domain.example.com") is True
    assert is_valid_email("person@example.biz") is False
    assert is_valid_email("not-an-email.com") is False


def test_process_applications_splits_successful_and_unsuccessful_rows() -> None:
    applications = pl.DataFrame(
        [
            {
                "name": "Jane Doe",
                "email": "jane.doe@emailprovider.com",
                "date_of_birth": "2000-01-01",
                "mobile_no": "12345678",
                "source_file": "unit.csv",
            },
            {
                "name": "",
                "email": "missing.name@emailprovider.net",
                "date_of_birth": "1980/01/01",
                "mobile_no": "87654321",
                "source_file": "unit.csv",
            },
            {
                "name": "Young Person",
                "email": "young.person@emailprovider.net",
                "date_of_birth": "2008-01-01",
                "mobile_no": "87654321",
                "source_file": "unit.csv",
            },
            {
                "name": "Bad Mobile",
                "email": "bad.mobile@emailprovider.net",
                "date_of_birth": "1980/01/01",
                "mobile_no": "1234567",
                "source_file": "unit.csv",
            },
            {
                "name": "Bad Email",
                "email": "bad.email@example.biz",
                "date_of_birth": "1980/01/01",
                "mobile_no": "87654321",
                "source_file": "unit.csv",
            },
        ]
    )

    successful, unsuccessful = process_memberships.process_applications(applications)

    assert len(successful) == 1
    assert len(unsuccessful) == 4
    successful_row = successful.row(0, named=True)
    unsuccessful_reasons = ";".join(unsuccessful["failure_reasons"].to_list())

    assert successful_row["first_name"] == "Jane"
    assert successful_row["last_name"] == "Doe"
    assert successful_row["date_of_birth"] == "20000101"
    assert successful_row["above_18"] is True
    assert "missing_name" in unsuccessful_reasons
    assert "not_above_18" in unsuccessful_reasons
    assert "invalid_mobile_no" in unsuccessful_reasons
    assert "invalid_email" in unsuccessful_reasons


def test_strictly_above_18_cutoff() -> None:
    assert process_memberships.is_above_18(date(2003, 12, 31)) is True
    assert process_memberships.is_above_18(date(2004, 1, 1)) is False


def test_write_outputs_uses_hive_style_date_partitions(tmp_path: Path) -> None:
    successful = pl.DataFrame(
        {
            "membership_id": ["Doe_80a1a"],
            "first_name": ["Jane"],
            "last_name": ["Doe"],
            "email": ["jane.doe@emailprovider.com"],
            "date_of_birth": ["20000101"],
            "mobile_no": ["12345678"],
            "above_18": [True],
            "source_file": ["unit.csv"],
        }
    )
    unsuccessful = pl.DataFrame(
        {
            "name": ["Bad Email"],
            "first_name": ["Bad"],
            "last_name": ["Email"],
            "email": ["bad.email@example.biz"],
            "raw_date_of_birth": ["1980/01/01"],
            "date_of_birth": ["19800101"],
            "mobile_no": ["87654321"],
            "above_18": [True],
            "membership_id": [""],
            "failure_reasons": ["invalid_email"],
            "source_file": ["unit.csv"],
        }
    )

    successful_path, unsuccessful_path = process_memberships.write_outputs(
        successful,
        unsuccessful,
        tmp_path,
        "20260501",
    )

    assert successful_path == (
        tmp_path / "successful" / "datestr=20260501" / "applications.csv"
    )
    assert unsuccessful_path == (
        tmp_path / "unsuccessful" / "datestr=20260501" / "applications.csv"
    )
    assert successful_path.exists()
    assert unsuccessful_path.exists()


def test_write_outputs_skips_csv_for_empty_result_sets(tmp_path: Path) -> None:
    successful = pl.DataFrame(schema=process_memberships._successful_columns())
    unsuccessful = pl.DataFrame(schema=process_memberships._unsuccessful_columns())

    successful_path, unsuccessful_path = process_memberships.write_outputs(
        successful,
        unsuccessful,
        tmp_path,
        "20260501",
    )

    assert successful_path is None
    assert unsuccessful_path is None
    assert not (tmp_path / "successful" / "datestr=20260501" / "applications.csv").exists()
    assert not (tmp_path / "unsuccessful" / "datestr=20260501" / "applications.csv").exists()


def test_write_outputs_removes_stale_empty_result_file(tmp_path: Path) -> None:
    successful_file = (
        tmp_path / "successful" / "datestr=20260501" / "applications.csv"
    )
    successful_file.parent.mkdir(parents=True)
    successful_file.write_text("stale output", encoding="utf-8")
    successful = pl.DataFrame(schema=process_memberships._successful_columns())
    unsuccessful = pl.DataFrame(schema=process_memberships._unsuccessful_columns())

    process_memberships.write_outputs(successful, unsuccessful, tmp_path, "20260501")

    assert not successful_file.exists()


def test_write_outputs_removes_legacy_status_file_names(tmp_path: Path) -> None:
    successful_dir = tmp_path / "successful" / "datestr=20260501"
    unsuccessful_dir = tmp_path / "unsuccessful" / "datestr=20260501"
    successful_dir.mkdir(parents=True)
    unsuccessful_dir.mkdir(parents=True)
    (successful_dir / "successful_applications.csv").write_text("stale", encoding="utf-8")
    (unsuccessful_dir / "unsuccessful_applications.csv").write_text("stale", encoding="utf-8")

    process_memberships.write_outputs(
        pl.DataFrame(schema=process_memberships._successful_columns()),
        pl.DataFrame(schema=process_memberships._unsuccessful_columns()),
        tmp_path,
        "20260501",
    )

    assert not (successful_dir / "successful_applications.csv").exists()
    assert not (unsuccessful_dir / "unsuccessful_applications.csv").exists()
