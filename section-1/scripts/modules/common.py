"""Common utilitiy script

This file for shared constants and helpers for scripts in section-1"""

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
    email = str(value or "").strip().lower()
    return EMAIL_PATTERN.fullmatch(email) is not None


def is_valid_mobile(value: object) -> bool:
    mobile_no = str(value or "").strip()
    return MOBILE_PATTERN.fullmatch(mobile_no) is not None


def create_membership_id(last_name: str, birthday_yyyymmdd: str) -> str:
    digest = hashlib.sha256(birthday_yyyymmdd.encode("utf-8")).hexdigest()[:5]
    return f"{last_name}_{digest}"
