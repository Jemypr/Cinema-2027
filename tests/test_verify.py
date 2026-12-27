import datetime as dt
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import verify


TODAY = dt.date(2026, 12, 27)


def reachable(_url):
    return {
        "url": _url,
        "final_url": _url,
        "reachable": True,
        "status": 200,
        "page_text": "Applications close on 2027-01-10.",
        "title": "Official Film Grant",
    }


def raw_candidate(**overrides):
    candidate = {
        "title": "Film grant opportunity",
        "description": "Apply now; deadline 2027-01-10.",
        "url": "https://official.example/apply",
        "source_url": "https://official.example/call",
        "category": "production_grants",
    }
    candidate.update(overrides)
    return candidate


class VerifyTests(unittest.TestCase):
    def test_extracts_iso_and_english_date_candidates_without_claiming_deadline(self):
        candidates = verify.extract_date_candidates(
            "Apply by 10 January 2027, or March 4, 2027.", "official_source_page"
        )
        self.assertEqual([item["date"] for item in candidates], ["2027-01-10", "2027-03-04"])
        self.assertTrue(all(item["observed_in"] == "official_source_page" for item in candidates))

    def test_raw_discovery_needs_review_even_when_links_work(self):
        item = verify.verify_candidate(
            raw_candidate(),
            {"official.example"},
            today=TODAY,
            check=reachable,
        )
        self.assertEqual(item["verification"]["status"], "needs_human_verification")
        self.assertIsNone(item["verification"]["egypt_eligible"])
        self.assertIsNone(item["verification"]["confirmed_deadline"])

    def test_confirmed_requires_complete_human_review_and_working_links(self):
        item = verify.verify_candidate(
            raw_candidate(
                human_review={
                    "official_source_url": "https://official.example/call",
                    "application_url": "https://official.example/apply",
                    "source_official": True,
                    "current_cycle": True,
                    "egypt_eligible": True,
                    "application_open": True,
                    "deadline": "2027-01-10",
                    "opportunity_type": "production_grant",
                    "entry_fee": "Free",
                    "reviewer": "reviewer",
                    "reviewed_at": "2026-12-27T08:00:00Z",
                }
            ),
            {"official.example"},
            today=TODAY,
            check=reachable,
        )
        self.assertEqual(item["verification"]["status"], "confirmed")

    def test_explicit_ineligibility_and_expired_reviewed_deadline_are_rejected(self):
        ineligible = raw_candidate(
            human_review={
                "egypt_eligible": False,
                "official_source_url": "https://official.example/call",
                "source_official": True,
                "reviewer": "reviewer",
                "reviewed_at": "2026-12-27T08:00:00Z",
            }
        )
        expired = raw_candidate(
            human_review={
                "official_source_url": "https://official.example/call",
                "application_url": "https://official.example/apply",
                "source_official": True,
                "current_cycle": True,
                "egypt_eligible": True,
                "application_open": True,
                "deadline": "2026-12-01",
                "opportunity_type": "festival",
                "entry_fee": "Free",
                "reviewer": "reviewer",
                "reviewed_at": "2026-12-27T08:00:00Z",
            }
        )
        for candidate in (ineligible, expired):
            with self.subTest(candidate=candidate):
                item = verify.verify_candidate(candidate, [], today=TODAY, check=reachable)
                self.assertEqual(item["verification"]["status"], "rejected")

    def test_missing_and_unreachable_links_do_not_become_confirmed(self):
        missing = verify.verify_candidate(
            raw_candidate(url=""), {"official.example"}, today=TODAY, check=reachable
        )
        self.assertEqual(missing["verification"]["status"], "rejected")

        failed = verify.verify_candidate(
            raw_candidate(),
            {"official.example"},
            today=TODAY,
            check=lambda url: {"url": url, "reachable": False, "error": "timeout"},
        )
        self.assertEqual(failed["verification"]["status"], "needs_human_verification")

    def test_network_failures_are_reported_as_unreachable(self):
        with mock.patch(
            "verify.urllib.request.urlopen", side_effect=urllib.error.URLError("offline")
        ):
            result = verify.check_url("https://official.example/call")
        self.assertFalse(result["reachable"])
        self.assertIn("offline", result["error"])

    def test_report_rejects_duplicates_and_keeps_review_queue_separate(self):
        candidate = raw_candidate()
        report = verify.verify_all(
            {"results": [candidate, candidate], "source_failures": [{"url": "broken"}]},
            {
                "categories": [
                    {
                        "id": "production_grants",
                        "official_domains": ["official.example"],
                    }
                ]
            },
            today=TODAY,
            check=reachable,
        )
        self.assertEqual(report["summary"]["needs_human_verification"], 1)
        self.assertEqual(report["summary"]["rejected"], 1)
        self.assertEqual(report["source_failures"], [{"url": "broken"}])
        self.assertTrue(
            any(
                "مكررة" in reason
                for reason in report["results"][1]["verification"]["reasons"]
            )
        )

    def test_cli_writes_report_and_pending_queue_without_network(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            raw_path = base / "raw.json"
            config_path = base / "sources.json"
            pending_path = base / "pending.json"
            report_path = base / "report.json"
            raw_path.write_text(
                json.dumps({"results": [raw_candidate()], "source_failures": []}),
                encoding="utf-8",
            )
            config_path.write_text(json.dumps({"categories": []}), encoding="utf-8")
            args = [
                "verify.py",
                "--input", str(raw_path),
                "--config", str(config_path),
                "--pending", str(pending_path),
                "--report", str(report_path),
                "--offline",
            ]
            with mock.patch.object(sys, "argv", args):
                self.assertEqual(verify.main(), 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            pending = json.loads(pending_path.read_text(encoding="utf-8"))
            self.assertEqual(report["summary"]["needs_human_verification"], 1)
            self.assertEqual(len(pending["results"]), 1)
            self.assertEqual(pending["results"][0]["verification"]["status"], "needs_human_verification")


if __name__ == "__main__":
    unittest.main()
