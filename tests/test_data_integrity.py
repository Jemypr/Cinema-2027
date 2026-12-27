import datetime as dt
import json
import unittest
from pathlib import Path

from data_integrity import validate_opportunities


def record(**overrides):
    item = {
        "id": "sample",
        "type": "grant",
        "title": "Sample Film Fund",
        "status": "open",
        "opens": None,
        "deadline": "2027-01-31",
        "deadlineType": "fixed",
        "lastVerified": "2026-12-27",
        "verificationSource": "https://fund.example/apply",
        "verificationNotes": "Official call verified.",
    }
    item.update(overrides)
    return item


class DataIntegrityTests(unittest.TestCase):
    def test_current_dataset_has_unique_ids_and_valid_verification_metadata(self):
        source = Path("data.js").read_text(encoding="utf-8")
        items = json.loads(source.split("window.ITEMS = ", 1)[1].strip().rstrip(";"))
        self.assertGreater(len(items), 0)
        errors, _warnings = validate_opportunities(items, today=dt.date(2026, 12, 27))
        self.assertEqual(errors, [])

    def test_detects_duplicate_ids_invalid_dates_status_and_source(self):
        first = record(deadline="2027-02-30")
        second = record(
            status="unknown",
            id=first["id"],
            verificationSource="https://127.0.0.1/private",
        )
        errors, _warnings = validate_opportunities([first, second])
        self.assertTrue(any("duplicate id" in error for error in errors))
        self.assertTrue(any("invalid deadline date" in error for error in errors))
        self.assertTrue(any("invalid status" in error for error in errors))
        self.assertTrue(any("invalid verificationSource URL" in error for error in errors))

    def test_detects_missing_fields_and_inconsistent_opening_date(self):
        incomplete = record()
        incomplete.pop("verificationNotes")
        future_open = record(opens="2027-02-01")
        errors, _warnings = validate_opportunities([incomplete, future_open])
        self.assertTrue(any("missing required fields" in error for error in errors))
        self.assertTrue(any("open status has a future opening date" in error for error in errors))

    def test_expired_open_deadline_warns_without_changing_status(self):
        item = record(deadline="2026-12-26")
        errors, warnings = validate_opportunities([item], today=dt.date(2026, 12, 27))
        self.assertEqual(errors, [])
        self.assertEqual(item["status"], "open")
        self.assertEqual(len(warnings), 1)

    def test_upcoming_requires_opening_date_and_not_announced_rejects_dates(self):
        upcoming = record(status="upcoming", opens=None)
        not_announced = record(
            status="not_announced",
            deadline="2027-01-31",
            deadlineType="not_announced",
        )
        errors, _warnings = validate_opportunities([upcoming, not_announced])
        self.assertTrue(any("confirmed opening date" in error for error in errors))
        self.assertTrue(any("must not include current dates" in error for error in errors))

    def test_closed_requires_verification_metadata(self):
        item = record(status="closed", lastVerified=None, verificationSource=None)
        errors, _warnings = validate_opportunities([item])
        self.assertTrue(any("requires source and lastVerified" in error for error in errors))

    def test_closed_without_evidence_notes_is_invalid(self):
        item = record(status="closed", verificationNotes="")
        errors, _warnings = validate_opportunities([item])
        self.assertTrue(any("closed status requires verificationNotes" in error for error in errors))

    def test_under_review_cannot_expose_unverified_deadline(self):
        item = record(
            status="under_review",
            deadline="2027-01-31",
            deadlineType="unknown",
            lastVerified=None,
            verificationSource=None,
            verificationNotes="Candidate date only.",
        )
        errors, _warnings = validate_opportunities([item])
        self.assertTrue(any("cannot present unverified current dates" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
