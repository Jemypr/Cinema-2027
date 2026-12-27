"""Validation helpers for separated opportunity and evidence metadata."""
from datetime import date
import ipaddress
import re
from urllib.parse import urlsplit

OPPORTUNITY_STATUSES = {"open", "upcoming", "closed", "not_announced", "unknown"}
LEGACY_STATUSES = {"open", "upcoming", "closed", "not_announced", "under_review"}
VERIFICATION_STATUSES = {"verified", "partially_verified", "unverified", "verification_failed"}
FIELD_NAMES = {"opportunityStatus", "deadline", "opens", "deadlineType", "entryFee", "awardOrFunding", "eligibility", "requirements", "location", "categories", "isFree", "half", "stages"}
DEADLINE_TYPES = {"fixed", "rolling", "multiple", "not_announced", "unknown"}
REQUIRED_FIELDS = {"id", "type", "title", "opportunityStatus", "verificationStatus", "fieldVerification", "deadlineType", "lastVerified", "verificationSource", "verificationNotes"}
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
        valid = (parts.scheme in {"http", "https"} and bool(parts.hostname)
                 and parts.username is None and parts.password is None
                 and parts.port in (None, 443 if parts.scheme == "https" else 80))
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
    """Return (errors, warnings); never infer status or promote candidate data."""
    today = today or date.today()
    errors, warnings, seen_ids = [], [], set()
    for index, item in enumerate(items):
        label = item.get("id") or f"record[{index}]"
        missing = sorted(REQUIRED_FIELDS - item.keys())
        if missing:
            errors.append(f"{label}: missing required fields: {', '.join(missing)}")
        if item.get("id") in seen_ids:
            errors.append(f"{label}: duplicate id")
        if item.get("id"):
            seen_ids.add(item["id"])
        if item.get("type") not in {"festival", "grant"}:
            errors.append(f"{label}: invalid type")
        if item.get("opportunityStatus") not in OPPORTUNITY_STATUSES:
            errors.append(f"{label}: invalid opportunityStatus")
        if item.get("verificationStatus") not in VERIFICATION_STATUSES:
            errors.append(f"{label}: invalid verificationStatus")
        if item.get("status") is not None and item.get("status") not in LEGACY_STATUSES:
            errors.append(f"{label}: invalid legacy status")
        if item.get("deadlineType") not in DEADLINE_TYPES:
            errors.append(f"{label}: invalid deadlineType")
        for field in ("opens", "deadline", "lastVerified"):
            value = item.get(field)
            if value is not None and not _valid_date(value):
                errors.append(f"{label}: invalid {field} date")
        source, verified_at = item.get("verificationSource"), item.get("lastVerified")
        if source is not None and not _valid_source_url(source):
            errors.append(f"{label}: invalid verificationSource URL")
        if bool(source) != bool(verified_at):
            errors.append(f"{label}: record-level source and lastVerified must be supplied together")
        if item.get("verificationStatus") in {"verified", "partially_verified"} and not (_valid_source_url(source) and _valid_date(verified_at)):
            errors.append(f"{label}: verified record requires source and lastVerified")
        field_map = item.get("fieldVerification")
        if not isinstance(field_map, dict):
            errors.append(f"{label}: fieldVerification must be an object")
            field_map = {}
        for field in FIELD_NAMES:
            evidence = field_map.get(field)
            if not isinstance(evidence, dict):
                errors.append(f"{label}: missing field verification metadata for {field}")
                continue
            status = evidence.get("status")
            if status not in VERIFICATION_STATUSES:
                errors.append(f"{label}: invalid verification status for {field}")
                continue
            field_source, field_date = evidence.get("sourceUrl"), evidence.get("verifiedAt")
            if field_source is not None and not _valid_source_url(field_source):
                errors.append(f"{label}: invalid source URL for {field}")
            if field_date is not None and not _valid_date(field_date):
                errors.append(f"{label}: invalid verification date for {field}")
            if status in {"verified", "partially_verified"} and not (_valid_source_url(field_source) and _valid_date(field_date)):
                errors.append(f"{label}: {field} marked verified without source and date")
            if status == "unverified" and (field_source is not None or field_date is not None):
                errors.append(f"{label}: unverified {field} must not carry verification evidence")
        opportunity_status = item.get("opportunityStatus")
        if opportunity_status == "unknown":
            if item.get("deadline") or item.get("opens") or item.get("deadlineType") != "unknown":
                errors.append(f"{label}: unknown opportunity status cannot expose current dates")
        elif opportunity_status in {"open", "upcoming", "closed", "not_announced"}:
            if not (_valid_source_url(source) and _valid_date(verified_at)):
                errors.append(f"{label}: confirmed opportunity status requires source and lastVerified")
            status_evidence = field_map.get("opportunityStatus") or {}
            if status_evidence.get("status") != "verified" or not (
                _valid_source_url(status_evidence.get("sourceUrl"))
                and _valid_date(status_evidence.get("verifiedAt"))
            ):
                errors.append(f"{label}: current opportunity status requires field-level source and date")
        if opportunity_status == "open":
            if item.get("deadlineType") not in {"fixed", "multiple", "rolling"}:
                errors.append(f"{label}: open status requires a known deadline type")
            if (field_map.get("deadlineType") or {}).get("status") != "verified":
                errors.append(f"{label}: open status requires verified deadlineType")
            if item.get("deadlineType") in {"fixed", "multiple"} and (
                not item.get("deadline") or (field_map.get("deadline") or {}).get("status") != "verified"
            ):
                errors.append(f"{label}: open fixed/multiple deadline must be verified")
            if item.get("deadlineType") == "rolling" and item.get("deadline"):
                errors.append(f"{label}: rolling deadline must not have a fixed date")
            deadline = item.get("deadline")
            if _valid_date(deadline) and date.fromisoformat(deadline) < today:
                warnings.append(f"{label}: deadline passed; status requires evidence-based review")
        elif opportunity_status == "upcoming":
            if not _valid_date(item.get("opens")) or (field_map.get("opens") or {}).get("status") != "verified":
                errors.append(f"{label}: upcoming status requires a verified opening date")
            elif date.fromisoformat(item["opens"]) <= today:
                warnings.append(f"{label}: opening date passed; status requires evidence-based review")
        elif opportunity_status == "closed" and item.get("deadline"):
            if field_map.get("deadline", {}).get("status") != "verified":
                errors.append(f"{label}: closed deadline must be verified")
        elif opportunity_status == "not_announced":
            if item.get("deadline") or item.get("opens") or item.get("deadlineType") != "not_announced":
                errors.append(f"{label}: not_announced must not include current dates")
    return errors, warnings
