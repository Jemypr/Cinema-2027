import datetime as dt
import json
import unittest
from pathlib import Path

from data_integrity import FIELD_NAMES, validate_opportunities


def verified_field():
    return {"status": "verified", "sourceUrl": "https://fund.example/apply", "verifiedAt": "2026-12-27"}


def record(**overrides):
    item = {
        "id": "sample", "type": "grant", "title": "Sample Film Fund",
        "status": "under_review", "opportunityStatus": "open",
        "verificationStatus": "verified",
        "fieldVerification": {field: verified_field() for field in FIELD_NAMES},
        "opens": None, "deadline": "2027-01-31", "deadlineType": "fixed",
        "lastVerified": "2026-12-27", "verificationSource": "https://fund.example/apply",
        "verificationNotes": "Official call verified.",
    }
    item.update(overrides)
    return item


class DataIntegrityTests(unittest.TestCase):
    def test_current_dataset_has_separate_status_and_field_evidence(self):
        source = Path("data.js").read_text(encoding="utf-8")
        items = json.loads(source.split("window.ITEMS = ", 1)[1].strip().rstrip(";"))
        self.assertEqual(len(items), 33)
        errors, _warnings = validate_opportunities(items, today=dt.date(2026, 12, 27))
        self.assertEqual(errors, [])
        self.assertTrue(all(i["opportunityStatus"] in {"unknown", "open", "upcoming", "closed"} for i in items))
        self.assertTrue(all(i["verificationStatus"] in {"unverified", "partially_verified"} for i in items))
        expected = {
            "maff-fest": ("closed", "2026-12-08"),
            "asff": ("open", "2027-01-20"),
            "aswan": ("closed", "2026-12-20"),
            "cannes-cinef": ("open", "2027-02-15"),
            "ismailia": ("open", "2027-02-28"),
            "alternativa": ("open", "2027-03-01"),
            "dfi-spring": ("open", "2027-01-06"),
            "maff-fund": ("open", "2027-01-15"),
            "afac-doc": ("upcoming", None),
            "mawred-grants": ("closed", "2026-10-19"),
            "amman": ("open", "2027-03-06"),
            "krakow": ("open", "2027-01-31"),
            "locarno-pardi": ("open", "2027-02-19"),
            "wcf-berlinale": ("upcoming", None),
            "annecy-2027": ("open", "2027-02-15"),
            "lafabrique-cinema": ("closed", None),
        }
        by_id = {item["id"]: item for item in items}
        for item_id, (status, deadline) in expected.items():
            self.assertEqual(by_id[item_id]["opportunityStatus"], status, item_id)
            self.assertEqual(by_id[item_id]["deadline"], deadline, item_id)
            evidence = by_id[item_id]["fieldVerification"]["opportunityStatus"]
            self.assertEqual(evidence["status"], "verified", item_id)
            self.assertEqual(evidence["verifiedAt"], "2026-12-27", item_id)

    def test_detects_duplicate_ids_invalid_dates_status_and_source(self):
        first = record(deadline="2027-02-30")
        second = record(opportunityStatus="invalid", id=first["id"],
                        verificationSource="https://127.0.0.1/private")
        errors, _ = validate_opportunities([first, second])
        self.assertTrue(any("duplicate id" in e for e in errors))
        self.assertTrue(any("invalid deadline date" in e for e in errors))
        self.assertTrue(any("invalid opportunityStatus" in e for e in errors))
        self.assertTrue(any("invalid verificationSource URL" in e for e in errors))

    def test_detects_missing_fields_and_unverified_opening_date(self):
        incomplete = record()
        incomplete.pop("verificationNotes")
        future_open = record(opportunityStatus="upcoming", opens="2027-02-01",
                             deadline=None, deadlineType="unknown")
        future_open["fieldVerification"]["opens"] = {
            "status": "unverified", "sourceUrl": None, "verifiedAt": None
        }
        errors, _ = validate_opportunities([incomplete, future_open])
        self.assertTrue(any("missing required fields" in e for e in errors))
        self.assertTrue(any("verified opening date" in e for e in errors))

    def test_expired_open_deadline_warns_without_changing_status(self):
        item = record(deadline="2026-12-26")
        errors, warnings = validate_opportunities([item], today=dt.date(2026, 12, 27))
        self.assertEqual(errors, [])
        self.assertEqual(item["opportunityStatus"], "open")
        self.assertEqual(len(warnings), 1)

    def test_unknown_status_cannot_publish_candidate_dates(self):
        item = record(opportunityStatus="unknown", verificationStatus="unverified",
                      deadline=None, opens=None, deadlineType="unknown",
                      lastVerified=None, verificationSource=None)
        item["fieldVerification"] = {
            f: {"status": "unverified", "sourceUrl": None, "verifiedAt": None}
            for f in FIELD_NAMES
        }
        errors, _ = validate_opportunities([item])
        self.assertEqual(errors, [])

    def test_field_cannot_be_verified_without_source_and_date(self):
        item = record()
        item["fieldVerification"]["entryFee"] = {
            "status": "verified", "sourceUrl": None, "verifiedAt": None
        }
        errors, _ = validate_opportunities([item])
        self.assertTrue(any("entryFee marked verified without source and date" in e for e in errors))

    def test_unverified_field_must_not_carry_evidence(self):
        item = record()
        item["fieldVerification"]["isFree"] = {
            "status": "unverified", "sourceUrl": "https://fund.example/apply",
            "verifiedAt": "2026-12-27"
        }
        errors, _ = validate_opportunities([item])
        self.assertTrue(any("unverified isFree must not carry verification evidence" in e for e in errors))

    def test_upcoming_requires_verified_opening_date(self):
        item = record(opportunityStatus="upcoming", opens=None, deadline=None, deadlineType="unknown")
        errors, _ = validate_opportunities([item])
        self.assertTrue(any("verified opening date" in e for e in errors))

    def test_not_announced_rejects_current_dates(self):
        item = record(opportunityStatus="not_announced", deadline=None, deadlineType="not_announced")
        errors, _ = validate_opportunities([item])
        self.assertEqual(errors, [])

    def test_closed_deadline_requires_field_evidence(self):
        item = record(opportunityStatus="closed")
        item["fieldVerification"]["deadline"] = {
            "status": "unverified", "sourceUrl": None, "verifiedAt": None
        }
        errors, _ = validate_opportunities([item])
        self.assertTrue(any("closed deadline must be verified" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
