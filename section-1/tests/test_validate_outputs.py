from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path

import polars as pl


SECTION_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SECTION_DIR.parents[0]
CONTRACT_PATH = SECTION_DIR / "scripts" / "contracts" / "output_contract.yml"
SCRIPT_PATH = SECTION_DIR / "scripts" / "validate_outputs.py"
SPEC = importlib.util.spec_from_file_location("validate_outputs", SCRIPT_PATH)
validate_outputs = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(validate_outputs)


def test_valid_outputs_pass_contract(tmp_path: Path) -> None:
    _write_successful(tmp_path)
    _write_unsuccessful(tmp_path)

    errors = validate_outputs.validate_outputs(CONTRACT_PATH, tmp_path, "20260501")

    assert errors == []


def test_missing_output_files_are_accepted_as_empty_result_sets(tmp_path: Path) -> None:
    errors = validate_outputs.validate_outputs(CONTRACT_PATH, tmp_path, "20260501")

    assert errors == []


def test_empty_existing_output_file_fails_contract(tmp_path: Path) -> None:
    output_path = tmp_path / "successful" / "datestr=20260501" / "applications.csv"
    output_path.parent.mkdir(parents=True)
    output_path.write_text("", encoding="utf-8")

    errors = validate_outputs.validate_outputs(CONTRACT_PATH, tmp_path, "20260501")

    assert any("exists but is empty" in error for error in errors)


def test_missing_expected_columns_fail_contract(tmp_path: Path) -> None:
    frame = _successful_frame().drop("source_file")
    _write_frame(frame, tmp_path / "successful" / "datestr=20260501" / "applications.csv")

    errors = validate_outputs.validate_outputs(CONTRACT_PATH, tmp_path, "20260501")

    assert any("columns do not match contract" in error for error in errors)


def test_incorrect_column_order_fails_contract(tmp_path: Path) -> None:
    frame = _successful_frame().select(
        [
            "first_name",
            "membership_id",
            "last_name",
            "email",
            "date_of_birth",
            "mobile_no",
            "above_18",
            "source_file",
        ]
    )
    _write_frame(frame, tmp_path / "successful" / "datestr=20260501" / "applications.csv")

    errors = validate_outputs.validate_outputs(CONTRACT_PATH, tmp_path, "20260501")

    assert any("columns do not match contract" in error for error in errors)


def test_invalid_successful_values_fail_contract(tmp_path: Path) -> None:
    frame = pl.DataFrame(
        [
            _successful_row(mobile_no="1234567"),
            _successful_row(email="jane.doe@example.biz"),
            _successful_row(date_of_birth="20000132"),
            _successful_row(above_18="false"),
            _successful_row(membership_id="Doe_wrong"),
        ]
    ).select(_successful_columns())
    _write_frame(frame, tmp_path / "successful" / "datestr=20260501" / "applications.csv")

    errors = validate_outputs.validate_outputs(CONTRACT_PATH, tmp_path, "20260501")

    assert any("mobile_no failed eight_digits" in error for error in errors)
    assert any("email failed email_com_or_net" in error for error in errors)
    assert any("date_of_birth failed yyyymmdd" in error for error in errors)
    assert any("above_18 failed true" in error for error in errors)
    assert any("membership_id failed last_name_sha256_birthdate" in error for error in errors)


def test_current_generated_partition_passes_contract() -> None:
    errors = validate_outputs.validate_outputs(
        CONTRACT_PATH,
        SECTION_DIR / "output",
        "20260501",
    )

    assert errors == []


def _write_successful(output_dir: Path) -> None:
    _write_frame(
        _successful_frame(),
        output_dir / "successful" / "datestr=20260501" / "applications.csv",
    )


def _write_unsuccessful(output_dir: Path) -> None:
    frame = pl.DataFrame(
        {
            "name": ["Bad Email"],
            "first_name": ["Bad"],
            "last_name": ["Email"],
            "email": ["bad.email@example.biz"],
            "raw_date_of_birth": ["1980/01/01"],
            "date_of_birth": ["19800101"],
            "mobile_no": ["87654321"],
            "above_18": ["true"],
            "membership_id": [""],
            "failure_reasons": ["invalid_email"],
            "source_file": ["unit.csv"],
        }
    )
    _write_frame(
        frame,
        output_dir / "unsuccessful" / "datestr=20260501" / "applications.csv",
    )


def _successful_frame() -> pl.DataFrame:
    return pl.DataFrame([_successful_row()]).select(_successful_columns())


def _successful_row(**overrides: str) -> dict[str, str]:
    row = {
        "membership_id": _membership_id("Doe", "20000101"),
        "first_name": "Jane",
        "last_name": "Doe",
        "email": "jane.doe@example.com",
        "date_of_birth": "20000101",
        "mobile_no": "12345678",
        "above_18": "true",
        "source_file": "unit.csv",
    }
    row.update(overrides)
    return row


def _membership_id(last_name: str, date_of_birth: str) -> str:
    digest = hashlib.sha256(date_of_birth.encode("utf-8")).hexdigest()[:5]
    return f"{last_name}_{digest}"


def _successful_columns() -> list[str]:
    return [
        "membership_id",
        "first_name",
        "last_name",
        "email",
        "date_of_birth",
        "mobile_no",
        "above_18",
        "source_file",
    ]


def _write_frame(frame: pl.DataFrame, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True)
    frame.write_csv(output_path)
