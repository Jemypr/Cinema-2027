"""Validation helpers for the public opportunity dataset."""

from datetime import date
import ipaddress
import re
from urllib.parse import urlsplit


STATUSES = {"open", "upcoming", "closed", "not_announced", "under_review"}
DEADLINE_TYPES = {"fixed", "rolling", "multiple", "not_announced", "unknown"}
REQUIRED_FIELDS = {
    "id",
    "type",
    "title",
    "status",
    "deadlineType",
    "lastVerified",
    "verificationSource",
    "verificationNotes",
}
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _valid_date(value):
    if not isinstance(value, str) or not ISO_DATE.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _valid_source_url(value):
    if not isinstance(value, str) or not value:
        return False
    try:
        parts = urlsplit(value)
        valid = (
            parts.scheme in {"http", "https"}
            and bool(parts.hostname)
            and parts.username is None
            and parts.password is None
            and parts.port in (None, 443 if parts.scheme == "https" else 80)
        )
        if not valid:
            return False
        hostname = parts.hostname.rstrip(".").lower()
        if hostname == "localhost" or hostname.endswith((".localhost", ".local", ".internal")):
            return False
        try:
            return ipaddress.ip_address(hostname).is_global
        except ValueError:
            return True
    except ValueError:
        return False


def validate_opportunities(items, today=None):
    """Return (errors, warnings) without inferring or changing opportunity status."""
    today = today or date.today()
    errors = []
    warnings = []
    seen_ids = set()

    for index, item in enumerate(items):
        label = item.get("id") or f"record[{index}]"
        missing = sorted(REQUIRED_FIELDS - item.keys())
        if missing:
            errors.append(f"{label}: missing required fields: {', '.join(missing)}")
        item_id = item.get("id")
        if item_id in seen_ids:
            errors.append(f"{label}: duplicate id")
        if item_id:
            seen_ids.add(item_id)

        status = item.get("status")
        if status not in STATUSES:
            errors.append(f"{label}: invalid status")
        deadline_type = item.get("deadlineType")
        if deadline_type not in DEADLINE_TYPES:
            errors.append(f"{label}: invalid deadlineType")

        for field in ("opens", "deadline", "lastVerified"):
            value = item.get(field)
            if value is not None and not _valid_date(value):
                errors.append(f"{label}: invalid {field} date")
        if item.get("verificationSource") is not None and not _valid_source_url(
            item.get("verificationSource")
        ):
            errors.append(f"{label}: invalid verificationSource URL")

        notes = item.get("verificationNotes")
        if status in {"under_review", "closed", "not_announced"} and not notes:
            errors.append(f"{label}: {status} status requires verificationNotes")
        if status in {"open", "upcoming", "closed", "not_announced"}:
            if not item.get("lastVerified") or not _valid_source_url(
                item.get("verificationSource")
            ):
                errors.append(f"{label}: verified status requires source and lastVerified")

        if status == "open":
            if deadline_type not in {"fixed", "multiple", "rolling"}:
                errors.append(f"{label}: open status requires a known deadline type")
            if _valid_date(item.get("opens")) and date.fromisoformat(item["opens"]) > today:
                errors.append(f"{label}: open status has a future opening date")
            if deadline_type == "rolling" and item.get("deadline"):
                errors.append(f"{label}: rolling deadline must not have a fixed date")
            if deadline_type in {"fixed", "multiple"} and not item.get("deadline"):
                errors.append(f"{label}: open fixed/multiple deadline is missing")
            deadline = item.get("deadline")
            if _valid_date(deadline) and date.fromisoformat(deadline) < today:
                warnings.append(f"{label}: deadline passed; status requires evidence-based review")
        elif status == "upcoming":
            if not _valid_date(item.get("opens")):
                errors.append(f"{label}: upcoming status requires a confirmed opening date")
            elif date.fromisoformat(item["opens"]) <= today:
                warnings.append(f"{label}: opening date passed; status requires evidence-based review")
        elif status == "closed" and not (item.get("deadline") or notes):
            errors.append(f"{label}: closed status requires deadline or evidence notes")
        elif status == "not_announced" and (
            item.get("deadline") or item.get("opens")
            or deadline_type != "not_announced"
        ):
            errors.append(f"{label}: not_announced must not include current dates")
        elif status == "under_review" and (
            item.get("deadline") or item.get("opens")
            or deadline_type != "unknown"
        ):
            errors.append(f"{label}: under_review cannot present unverified current dates")

    return errors, warnings
