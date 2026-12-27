import datetime as dt
import unittest
from unittest import mock

import safe_http
import update


TODAY = dt.date(2026, 12, 27)


def candidate(**overrides):
    item = {
        "id": "new-film-fund",
        "type": "grant",
        "title": "New Film Fund",
        "deadline": "2027-03-31",
        "deadlineLabel": "31 March 2027",
        "location": "International",
        "entryFee": "Unknown",
        "awardOrFunding": "Unknown",
        "categories": "Development",
        "eligibility": "Unknown",
        "url": "https://aggregator.example/open-call",
        "isFree": False,
        "stages": ["dev"],
    }
    item.update(overrides)
    return item


class UpdateTests(unittest.TestCase):
    def test_alive_rejects_external_content_urls_to_private_networks(self):
        for url in (
            "http://127.0.0.1/admin",
            "http://192.168.1.10/",
            "file:///etc/passwd",
            "https://public.example:8443/",
            "https://[malformed/",
        ):
            with self.subTest(url=url):
                self.assertFalse(update.alive(url))

    def test_page_uses_guarded_transport_and_rejects_failed_source(self):
        with mock.patch.object(
            update.safe_http,
            "fetch_public",
            side_effect=safe_http.UnsafeURL("non_public_address"),
        ) as fetch:
            self.assertEqual(update.page("http://127.0.0.1/"), "")
        fetch.assert_called_once()

    def test_gemini_endpoint_is_fixed_and_does_not_follow_redirects(self):
        response = mock.Mock(body=b'{"candidates":[{"content":{"parts":[{"text":"{}"}]}}]}')
        with mock.patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}):
            with mock.patch.object(update.safe_http, "fetch_public", return_value=response) as fetch:
                self.assertEqual(update.ask("prompt"), {})
        args, kwargs = fetch.call_args
        self.assertEqual(args[0], update.GEMINI_ENDPOINT)
        self.assertEqual(kwargs["method"], "POST")
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(kwargs["headers"]["x-goog-api-key"], "test-key")

    def test_gemini_http_errors_do_not_echo_keys_or_response_bodies(self):
        with mock.patch.object(
            update.safe_http,
            "fetch_public",
            side_effect=safe_http.HTTPStatusError(403, update.GEMINI_ENDPOINT),
        ):
            with self.assertRaises(SystemExit) as raised:
                update.ask("prompt", api_key="secret")
        self.assertNotIn("secret", str(raised.exception))
        self.assertNotIn("403 response body", str(raised.exception))

    def test_ai_date_proposals_remain_under_review_and_are_not_confirmed(self):
        items = [{
            "id": "sample",
            "title": "Sample Film Opportunity",
            "url": "https://official.example/apply",
            "deadline": "2027-01-01",
            "status": "open",
        }]
        reply = {
            "changes": [{
                "id": "sample",
                "deadline": "2027-03-31",
                "source": "https://official.example/apply",
            }]
        }
        update.merge(items, reply, TODAY, check=lambda _url: True)
        self.assertEqual(items[0]["status"], "under_review")
        self.assertEqual(items[0]["opportunityStatus"], "unknown")
        self.assertEqual(items[0]["verificationStatus"], "unverified")
        self.assertTrue(all(v["status"] == "unverified" for v in items[0]["fieldVerification"].values()))
        self.assertIsNone(items[0]["deadline"])
        self.assertEqual(items[0]["deadlineType"], "unknown")
        self.assertIn("لم يُعتمد", items[0]["verificationNotes"])

    def test_new_aggregator_lead_is_not_added_as_open_or_with_a_confirmed_date(self):
        item = candidate()
        reply = {"new": [item], "changes": []}
        results = []
        update.merge(results, reply, TODAY, check=lambda _url: True)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["status"], "under_review")
        self.assertEqual(results[0]["opportunityStatus"], "unknown")
        self.assertEqual(results[0]["verificationStatus"], "unverified")
        self.assertEqual(results[0]["fieldVerification"]["entryFee"]["status"], "unverified")
        self.assertIsNone(results[0]["deadline"])
        self.assertEqual(results[0]["deadlineType"], "unknown")
        self.assertIsNone(results[0]["verificationSource"])

    def test_aggregator_extracted_private_url_is_not_added(self):
        item = candidate(url="http://127.0.0.1/internal")
        results = []
        update.merge(
            results,
            {"new": [item], "changes": []},
            TODAY,
            check=update.alive,
        )
        self.assertEqual(results, [])


if __name__ == "__main__":
    unittest.main()
