"""Process hourly membership application batches.

The pipeline reads every CSV file from an input directory, standardizes the
application fields, validates each row, and writes consolidated successful and
unsuccessful application datasets.
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, datetime
from pathlib import Path

import polars as pl

from modules.common import (
    create_membership_id,
    is_valid_email,
    is_valid_mobile,
    parse_partition_date,
)

logger = logging.getLogger(__name__)

# Business rule constants used by both row validation and output formatting.
REFERENCE_DATE = date(2022, 1, 1)
ADULT_AGE = date(REFERENCE_DATE.year - 18, REFERENCE_DATE.month, REFERENCE_DATE.day)
OUTPUT_FILE_NAME = "applications.csv"
LEGACY_OUTPUT_FILE_NAMES = ("successful_applications.csv", "unsuccessful_applications.csv")
REQUIRED_COLUMNS = ("name", "email", "date_of_birth", "mobile_no")


def parse_birth_date(value: object) -> date | None:
    """Parse the date formats observed in the source application files."""
    if value is None:
        return None

    date_text = str(value).strip()
    if not date_text:
        return None

    for date_format in ("%Y/%m/%d", "%Y-%m-%d", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(date_text, date_format).date()
        except ValueError:
            continue

    return None


def format_birth_date(birth_date: date | None) -> str:
    """Format parsed birth dates for the downstream output contract."""
    if birth_date is None:
        return ""
    return birth_date.strftime("%Y%m%d")


def is_above_18(birth_date: date | None) -> bool:
    """Return True only when the applicant is strictly older than 18."""
    return birth_date is not None and birth_date < ADULT_AGE


def split_name(value: object) -> tuple[str, str]:
    """Split full names into first and last name fields for the output schema."""
    name = " ".join(str(value or "").strip().split())
    if not name:
        return "", ""

    name_parts = name.rsplit(maxsplit=1)
    if len(name_parts) == 1:
        return name_parts[0], name_parts[0]

    return name_parts[0], name_parts[1]


def load_application_files(input_dir: Path) -> pl.DataFrame:
    """Load every source CSV file and preserve the source file for traceability."""
    csv_files = sorted(input_dir.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {input_dir}")

    frames: list[pl.DataFrame] = []
    for csv_file in csv_files:
        # Read required fields as strings so leading zeroes and raw bad values are preserved.
        frame = pl.read_csv(
            csv_file,
            infer_schema_length=0,
            schema_overrides={column: pl.String for column in REQUIRED_COLUMNS},
        ).fill_null("")
        missing_columns = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
        if missing_columns:
            missing_text = ", ".join(missing_columns)
            raise ValueError(f"{csv_file} is missing required columns: {missing_text}")

        frames.append(
            frame.select(REQUIRED_COLUMNS).with_columns(pl.lit(csv_file.name).alias("source_file"))
        )

    return pl.concat(frames)


def process_applications(applications: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Apply row-level validation and split results into output datasets."""
    processed_rows = [_process_row(row) for row in applications.iter_rows(named=True)]
    processed = pl.DataFrame(processed_rows)

    successful = processed.filter(pl.col("is_successful")).select(_successful_columns())
    unsuccessful = processed.filter(~pl.col("is_successful")).select(_unsuccessful_columns())

    return successful, unsuccessful


def _process_row(row: dict[str, object]) -> dict[str, object]:
    """Normalize one source row and collect every validation failure found."""
    name = str(row.get("name", "") or "").strip()
    raw_birth_date = str(row.get("date_of_birth", "") or "").strip()
    birth_date = parse_birth_date(raw_birth_date)
    birthday_yyyymmdd = format_birth_date(birth_date)
    above_18 = is_above_18(birth_date)
    first_name, last_name = split_name(name)

    failure_reasons: list[str] = []
    if not name:
        failure_reasons.append("missing_name")
    if birth_date is None:
        failure_reasons.append("invalid_date_of_birth")
    elif not above_18:
        failure_reasons.append("not_above_18")
    if not is_valid_mobile(row.get("mobile_no", "")):
        failure_reasons.append("invalid_mobile_no")
    if not is_valid_email(row.get("email", "")):
        failure_reasons.append("invalid_email")

    is_successful = len(failure_reasons) == 0
    membership_id = create_membership_id(last_name, birthday_yyyymmdd) if is_successful else ""

    return {
        "name": name,
        "first_name": first_name,
        "last_name": last_name,
        "email": str(row.get("email", "") or "").strip(),
        "raw_date_of_birth": raw_birth_date,
        "date_of_birth": birthday_yyyymmdd,
        "mobile_no": str(row.get("mobile_no", "") or "").strip(),
        "above_18": above_18,
        "membership_id": membership_id,
        "failure_reasons": ";".join(failure_reasons),
        "source_file": str(row.get("source_file", "") or "").strip(),
        "is_successful": is_successful,
    }


def _successful_columns() -> list[str]:
    return [
        "membership_id",
        "first_name",
        "last_name",
        "email",
        "date_of_birth",
        "mobile_no",
        "source_file",
    ]


def _unsuccessful_columns() -> list[str]:
    return [
        "name",
        "first_name",
        "last_name",
        "email",
        "raw_date_of_birth",
        "date_of_birth",
        "mobile_no",
        "above_18",
        "membership_id",
        "failure_reasons",
        "source_file",
    ]


def write_outputs(
    successful: pl.DataFrame,
    unsuccessful: pl.DataFrame,
    output_dir: Path,
    partition_date: str,
) -> tuple[Path | None, Path | None]:
    """Write partitioned output files and return paths for files that were created."""
    successful_dir = output_dir / "successful" / f"datestr={partition_date}"
    unsuccessful_dir = output_dir / "unsuccessful" / f"datestr={partition_date}"
    successful_dir.mkdir(parents=True, exist_ok=True)
    unsuccessful_dir.mkdir(parents=True, exist_ok=True)
    _remove_legacy_output_files(successful_dir)
    _remove_legacy_output_files(unsuccessful_dir)

    successful_path = _write_csv_if_not_empty(
        successful,
        successful_dir / OUTPUT_FILE_NAME,
    )
    unsuccessful_path = _write_csv_if_not_empty(
        unsuccessful,
        unsuccessful_dir / OUTPUT_FILE_NAME,
    )

    return successful_path, unsuccessful_path


def _write_csv_if_not_empty(frame: pl.DataFrame, output_path: Path) -> Path | None:
    """Skip empty result files so downstream readers do not see header-only CSVs."""
    if frame.is_empty():
        if output_path.exists():
            output_path.unlink()
        return None

    frame.write_csv(output_path)
    return output_path


def _remove_legacy_output_files(output_dir: Path) -> None:
    """Remove old file names so each partition has a single canonical output."""
    for file_name in LEGACY_OUTPUT_FILE_NAMES:
        legacy_path = output_dir / file_name
        if legacy_path.exists():
            legacy_path.unlink()


def build_parser() -> argparse.ArgumentParser:
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description="Process membership application CSV batches.")
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=repo_root / "data",
        help="Directory containing source application CSV files.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=repo_root / "section-1" / "output",
        help="Directory where consolidated output CSV files will be written.",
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
    applications = load_application_files(args.input_dir)
    successful, unsuccessful = process_applications(applications)
    successful_path, unsuccessful_path = write_outputs(
        successful,
        unsuccessful,
        args.output_dir,
        args.partition_date,
    )

    logger.info("Processed applications: %s", applications.height)
    logger.info("Successful applications: %s", successful.height)
    logger.info("Unsuccessful applications: %s", unsuccessful.height)
    logger.info("Successful output: %s", successful_path or "not written because result set is empty")
    logger.info(
        "Unsuccessful output: %s",
        unsuccessful_path or "not written because result set is empty",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
