"""Shared constants and helper functions for Section 1 scripts."""

from __future__ import annotations

import argparse
import hashlib
import re
from datetime import datetime


DATE_PARTITION_FORMAT = "%Y%m%d"
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.(com|net)$")
MOBILE_PATTERN = re.compile(r"\d{8}")


def parse_partition_date(value: str) -> str:
    """Validate and normalize a YYYYMMDD partition date string."""
    try:
        return datetime.strptime(value, DATE_PARTITION_FORMAT).strftime(DATE_PARTITION_FORMAT)
    except ValueError as error:
        raise argparse.ArgumentTypeError("partition date must use YYYYMMDD format") from error


def is_valid_email(value: object) -> bool:
    """Validate email addresses accepted by the membership application rules."""
    email = str(value or "").strip().lower()
    return EMAIL_PATTERN.fullmatch(email) is not None


def is_valid_mobile(value: object) -> bool:
    """Validate Singapore-style 8-digit mobile numbers from the source files."""
    mobile_no = str(value or "").strip()
    return MOBILE_PATTERN.fullmatch(mobile_no) is not None


def create_membership_id(last_name: str, birthday_yyyymmdd: str) -> str:
    """Create a deterministic membership ID from last name and birth date."""
    digest = hashlib.sha256(birthday_yyyymmdd.encode("utf-8")).hexdigest()[:5]
    return f"{last_name}_{digest}"
