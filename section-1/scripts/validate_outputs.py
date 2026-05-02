"""Validate Section 1 outputs against the YAML data contract."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

import polars as pl
import yaml

from modules.common import (
    create_membership_id,
    is_valid_email,
    is_valid_mobile,
    parse_partition_date,
)

logger = logging.getLogger(__name__)


def load_contract(contract_path: Path) -> dict[str, Any]:
    """Load the output contract and verify that it has the expected root shape."""
    with contract_path.open("r", encoding="utf-8") as contract_file:
        contract = yaml.safe_load(contract_file)

    if not isinstance(contract, dict) or "datasets" not in contract:
        raise ValueError("Contract must be a YAML mapping")

    return contract


def validate_outputs(contract_path: Path, output_dir: Path, partition_date: str) -> list[str]:
    """Validate all datasets defined by the contract for one partition date."""
    contract = load_contract(contract_path)
    errors: list[str] = []

    for dataset_name, dataset_contract in contract["datasets"].items():
        path_template = dataset_contract["path_template"]
        output_path = Path(
            path_template.format(output_dir=output_dir, partition_date=partition_date)
        )
        errors.extend(validate_dataset(dataset_name, dataset_contract, output_path))

    return errors


def validate_dataset(
    dataset_name: str,
    dataset_contract: dict[str, Any],
    output_path: Path,
) -> list[str]:
    """Validate one output CSV against its schema, required fields, and rules."""
    if not output_path.exists():
        # Missing files are allowed because the pipeline will remove empty result sets
        logger.info("%s output is not present; treating it as an empty result set.", dataset_name)
        return []

    if output_path.stat().st_size == 0:
        return [f"{dataset_name}: {output_path} exists but is empty; omit empty result files."]

    try:
        frame = pl.read_csv(output_path, infer_schema_length=0)
    except Exception as error:  
        return [f"{dataset_name}: could not read {output_path}: {error}"]

    errors: list[str] = []
    expected_columns = dataset_contract["columns"]
    if frame.columns != expected_columns:
        errors.append(
            f"{dataset_name}: columns do not match contract. "
            f"expected={expected_columns}, actual={frame.columns}"
        )
        return errors

    if frame.is_empty():
        errors.append(f"{dataset_name}: {output_path} has a header but no data rows.")
        return errors

    errors.extend(validate_required_fields(dataset_name, frame, dataset_contract))
    errors.extend(validate_rules(dataset_name, frame, dataset_contract.get("rules", {})))
    return errors


def validate_required_fields(
    dataset_name: str,
    frame: pl.DataFrame,
    dataset_contract: dict[str, Any],
) -> list[str]:
    """Check contract-required fields for blank string values."""
    errors: list[str] = []
    for column in dataset_contract.get("required_fields", []):
        invalid_count = frame.filter(pl.col(column).str.strip_chars() == "").height
        if invalid_count:
            errors.append(f"{dataset_name}: {column} has {invalid_count} empty values.")

    return errors


def validate_rules(dataset_name: str, frame: pl.DataFrame, rules: dict[str, str]) -> list[str]:
    """Apply named contract rules row by row for precise error messages."""
    errors: list[str] = []
    for row_number, row in enumerate(frame.iter_rows(named=True), start=2):
        for column, rule_name in rules.items():
            value = str(row.get(column, "") or "")
            if not _passes_rule(rule_name, value, row):
                errors.append(
                    f"{dataset_name}: row {row_number} column {column} failed {rule_name}."
                )

    return errors


def _passes_rule(rule_name: str, value: str, row: dict[str, Any]) -> bool:
    """Dispatch a contract rule name to its concrete validation function."""
    if rule_name == "yyyymmdd":
        return _is_yyyymmdd(value)
    if rule_name == "eight_digits":
        return is_valid_mobile(value)
    if rule_name == "email_com_or_net":
        return is_valid_email(value)
    if rule_name == "true":
        return value.lower() == "true"
    if rule_name == "last_name_sha256_birthdate":
        return value == _expected_membership_id(row)

    raise ValueError(f"Unsupported contract rule: {rule_name}")


def _is_yyyymmdd(value: str) -> bool:
    """Return True when a value is a valid calendar date in YYYYMMDD format."""
    if len(value) != 8 or not value.isdigit():
        return False
    try:
        datetime.strptime(value, "%Y%m%d")
    except ValueError:
        return False
    return True


def _expected_membership_id(row: dict[str, Any]) -> str:
    """Recompute the membership ID expected by the output contract."""
    last_name = str(row.get("last_name", "") or "")
    date_of_birth = str(row.get("date_of_birth", "") or "")
    return create_membership_id(last_name, date_of_birth)


def build_parser() -> argparse.ArgumentParser:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Validate Section 1 output files.")
    parser.add_argument(
        "--contract",
        type=Path,
        default=repo_root / "section-1" / "scripts" / "contracts" / "output_contract.yml",
        help="Path to the output data contract YAML file.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=repo_root / "section-1" / "output",
        help="Root output directory containing successful and unsuccessful partitions.",
    )
    parser.add_argument(
        "--partition-date",
        type=parse_partition_date,
        default=date.today().strftime("%Y%m%d"),
        help="Hive partition date in YYYYMMDD format. Defaults to today's date.",
    )
    return parser


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = build_parser().parse_args()

    errors = validate_outputs(args.contract, args.output_dir, args.partition_date)
    if errors:
        for error in errors:
            logger.error(error)
        return 1

    logger.info("Output contract validation passed for datestr=%s.", args.partition_date)
    return 0


if __name__ == "__main__":
    sys.exit(main())
