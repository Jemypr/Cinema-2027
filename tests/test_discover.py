import datetime as dt
import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import discover
import safe_http


RSS = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><item>
  <title>Film funding open call for Arab filmmakers</title>
  <link>https://example.org/opportunity?utm_source=newsletter</link>
  <description>Applications are open for a film grant.</description>
  <pubDate>Sun, 27 Dec 2026 06:00:00 GMT</pubDate>
  <source url="https://example.org/">Example Films</source>
</item></channel></rss>"""

ATOM = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><entry>
  <title>منحة إنتاج أفلام</title>
  <link href="https://example.org/ar/grant"/>
  <updated>2026-12-26T12:00:00Z</updated>
  <summary>فتح باب التقديم</summary>
</entry></feed>""".encode("utf-8")


class FakeResponse:
    def __init__(self, status=200, headers=None, body=b""):
        self.status = status
        self.headers = headers or {}
        self.body = body

    def getheader(self, name, default=None):
        return self.headers.get(name, default)

    def getheaders(self):
        return list(self.headers.items())

    def read(self, _limit=-1):
        return self.body


class FakeConnection:
    def __init__(self, response):
        self.response = response
        self.closed = False

    def request(self, *_args, **_kwargs):
        pass

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


class DiscoverTests(unittest.TestCase):
    def test_loads_all_eight_categories_and_multilingual_queries(self):
        with discover.DEFAULT_CONFIG.open(encoding="utf-8") as stream:
            config = json.load(stream)
        self.assertEqual(len(config["categories"]), 8)
        self.assertTrue(all(category["feeds"] == [] for category in config["categories"]))
        tasks = discover.build_tasks(config)
        self.assertEqual(len(tasks), 28)
        self.assertEqual(
            {task["search_language"] for task in tasks},
            {"en", "ar", "fr"},
        )
        self.assertEqual(
            sum(task["source_kind"] == "discovery_only" for task in tasks),
            24,
        )
        self.assertEqual(
            sum(task["source_kind"] == "unverified_page_candidate" for task in tasks),
            4,
        )
        self.assertEqual(
            {task["url"] for task in tasks if task.get("transport") == "html"},
            {
                "https://www.maffswe.com/submit/",
                "https://alex-sff.com/film-submission/",
                "https://iffr.com/en/hubert-bals-fund/hbf-practical-info-deadlines",
                "https://www.festival-cannes.com/en/take-part/submit-a-film/la-cinef-rules-and-regulations/",
            },
        )

    def test_parses_rss_and_normalizes_metadata(self):
        records = discover.parse_feed(
            RSS, "https://feeds.example.org/cinema.xml", "production_grants", "grant", "en"
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["url"], "https://example.org/opportunity")
        self.assertEqual(records[0]["published_at"], "2026-12-27T06:00:00Z")
        self.assertEqual(records[0]["source"], "Example Films")
        self.assertEqual(records[0]["language"], "en")

    def test_skips_rss_entries_without_title_or_valid_url(self):
        content = b"""<rss><channel>
        <item><title>Missing link</title></item>
        <item><title>Bad URL</title><link>javascript:alert(1)</link></item>
        </channel></rss>"""
        self.assertEqual(
            discover.parse_feed(content, "https://example.org/feed", "training"),
            [],
        )

    def test_parses_atom_and_detects_arabic(self):
        records = discover.parse_feed(
            ATOM, "https://example.org/feed", "production_grants", search_language="ar"
        )
        self.assertEqual(records[0]["language"], "ar")
        self.assertEqual(records[0]["url"], "https://example.org/ar/grant")

    def test_extracts_links_from_configured_open_calls_page(self):
        page = """
        <html><body>
          <a href="/call/2027">Film grant open call 2027</a>
          <a href="/contact">Contact us</a>
          <a href="mailto:hello@example.org">Film submissions</a>
        </body></html>
        """
        records = discover.parse_open_calls_page(
            page,
            "https://official.example/opportunities",
            "production_grants",
            "Official fund",
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["url"], "https://official.example/call/2027")
        self.assertEqual(records[0]["source_url"], "https://official.example/opportunities")
        self.assertEqual(records[0]["source_kind"], "unverified_page_candidate")

    def test_open_calls_keyword_groups_require_relevant_terms(self):
        page = """
        <a href="/general">Film and festival news</a>
        <a href="/call">Submit a film to the 2027 festival</a>
        """
        records = discover.parse_open_calls_page(
            page,
            "https://official.example/opportunities",
            "festivals",
            keyword_groups=[["submit", "submission"], ["film", "festival"]],
        )
        self.assertEqual([record["url"] for record in records], [
            "https://official.example/call"
        ])

    def test_deduplicates_tracking_variants_and_merges_provenance(self):
        first = {
            "url": "https://example.org/opportunity?utm_source=one",
            "title": "Opportunity",
            "published_at": "2026-12-26T06:00:00Z",
            "category": "festivals",
            "query": "festival call",
            "search_language": "en",
        }
        second = {
            **first,
            "url": "https://example.org/opportunity?gclid=abc",
            "category": "student_films",
            "query": "student film",
            "search_language": "ar",
        }
        result = discover.deduplicate(
            [first, second],
            60,
            today=dt.datetime(2026, 12, 27, tzinfo=dt.timezone.utc),
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["categories"], ["festivals", "student_films"])
        self.assertEqual(result[0]["search_languages"], ["en", "ar"])
        self.assertEqual(len(result[0]["discovery_sources"]), 1)

    def test_drops_stale_records_but_keeps_records_without_dates(self):
        recent = {
            "url": "https://example.org/recent",
            "published_at": "2026-12-26T00:00:00Z",
            "category": "training",
        }
        old = {
            "url": "https://example.org/old",
            "published_at": "2026-01-01T00:00:00Z",
            "category": "training",
        }
        undated = {"url": "https://example.org/undated", "category": "training"}
        result = discover.deduplicate(
            [recent, old, undated],
            30,
            today=dt.datetime(2026, 12, 27, tzinfo=dt.timezone.utc),
        )
        self.assertEqual({item["url"] for item in result}, {recent["url"], undated["url"]})

    def test_collection_records_failed_sources_without_stopping(self):
        config = {
            "max_age_days": 60,
            "categories": [
                {
                    "id": "training",
                    "feeds": [
                        {
                            "url": "https://bad.example/feed.xml",
                            "kind": "official_rss",
                        }
                    ],
                    "pages": [],
                }
            ],
        }
        with mock.patch.object(discover, "fetch_feed", side_effect=safe_http.SafeHTTPError("unavailable")):
            tasks, records, failures, source_results = discover.collect(config, max_workers=1)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(records, [])
        self.assertEqual(failures[0]["url"], "https://bad.example/feed.xml")
        self.assertEqual(source_results[0]["status"], "failed")

    def test_one_source_failure_does_not_discard_successful_source(self):
        config = {
            "max_age_days": 60,
            "categories": [
                {
                    "id": "training",
                    "feeds": [
                        {"url": "https://good.example/feed.xml"},
                        {"url": "https://bad.example/feed.xml"},
                    ],
                    "pages": [],
                }
            ],
        }
        record = {
            "url": "https://good.example/call",
            "title": "Film workshop",
            "category": "training",
            "query": "",
            "search_language": "en",
        }

        def fetch(task):
            if "bad.example" in task["url"]:
                raise safe_http.SafeHTTPError("unavailable")
            return [record]

        with mock.patch.object(discover, "fetch_feed", side_effect=fetch):
            tasks, records, failures, source_results = discover.collect(config, max_workers=2)
        self.assertEqual(len(tasks), 2)
        self.assertEqual([item["url"] for item in records], [record["url"]])
        self.assertEqual(len(failures), 1)
        self.assertCountEqual(
            [item["status"] for item in source_results],
            ["success", "failed"],
        )

    def test_source_failures_are_classified_by_network_or_parse_error(self):
        cases = (
            (safe_http.HTTPStatusError(503, "https://x"), "http"),
            (safe_http.DNSResolutionError("no DNS"), "dns"),
            (safe_http.SafeHTTPError("timeout: slow"), "timeout"),
            (discover.ET.ParseError("bad XML"), "rss_parse"),
            (safe_http.SafeHTTPError("connection_error: reset"), "connection"),
        )
        for error, expected in cases:
            with self.subTest(error=error):
                self.assertEqual(discover.classify_source_error(error), expected)

    def test_fetch_feed_blocks_private_ip_before_opening_connection(self):
        task = {
            "url": "http://10.0.0.12/feed.xml",
            "category": "training",
            "query": "",
            "search_language": "en",
        }
        with mock.patch("safe_http.http.client.HTTPConnection") as connection:
            with self.assertRaisesRegex(safe_http.UnsafeURL, "non_public_address"):
                discover.fetch_feed(task)
        connection.assert_not_called()

    def test_fetch_feed_pins_public_dns_answer_to_prevent_rebinding(self):
        task = {
            "url": "https://feeds.example.org/feed.xml",
            "category": "training",
            "query": "",
            "search_language": "en",
            "source_kind": "official_rss",
            "source_name": "test",
        }
        response_body = b"<rss><channel/></rss>"
        connection = FakeConnection(FakeResponse(body=response_body))
        resolver_calls = []

        def changing_resolver(hostname, port, **kwargs):
            resolver_calls.append((hostname, port))
            address = "93.184.216.34" if len(resolver_calls) == 1 else "10.0.0.8"
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]

        with mock.patch("safe_http._PinnedHTTPSConnection", return_value=connection) as connect:
            records = discover.fetch_feed(task, resolver=changing_resolver)
        self.assertEqual(records, [])
        self.assertEqual(len(resolver_calls), 1)
        self.assertEqual(connect.call_args.args[1], "93.184.216.34")
        self.assertTrue(connection.closed)

    def test_fetch_feed_rejects_redirect_to_internal_destination(self):
        task = {
            "url": "https://feeds.example.org/feed.xml",
            "category": "training",
            "query": "",
            "search_language": "en",
        }
        connection = FakeConnection(
            FakeResponse(302, {"Location": "http://127.0.0.1/private"})
        )
        with mock.patch(
            "safe_http._PinnedHTTPSConnection", return_value=connection
        ) as connect:
            with self.assertRaisesRegex(safe_http.UnsafeURL, "non_public_address"):
                discover.fetch_feed(
                    task,
                    resolver=lambda host, port, **kwargs: [
                        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))
                    ],
                )
        self.assertEqual(connect.call_count, 1)
        self.assertTrue(connection.closed)

    def test_fetch_feed_allows_redirect_to_public_external_host(self):
        task = {
            "url": "https://feeds.example.org/feed.xml",
            "category": "training",
            "query": "",
            "search_language": "en",
        }
        first = FakeConnection(
            FakeResponse(302, {"Location": "https://cdn.example.net/feed.xml"})
        )
        second = FakeConnection(FakeResponse(body=RSS))
        calls = []
        dns = {
            "feeds.example.org": "93.184.216.34",
            "cdn.example.net": "93.184.216.35",
        }

        def resolver(hostname, port, **kwargs):
            calls.append(hostname)
            address = dns[hostname]
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]

        with mock.patch(
            "safe_http._PinnedHTTPSConnection", side_effect=[first, second]
        ):
            records = discover.fetch_feed(task, resolver=resolver)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["url"], "https://example.org/opportunity")
        self.assertEqual(calls, ["feeds.example.org", "cdn.example.net"])
        self.assertTrue(first.closed)
        self.assertTrue(second.closed)

    def test_cli_saves_failure_report_when_every_source_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            config_path = base / "config.json"
            output_path = base / "raw.json"
            config_path.write_text(json.dumps({"categories": []}), encoding="utf-8")
            args = [
                "discover.py",
                "--config", str(config_path),
                "--output", str(output_path),
            ]
            with mock.patch.object(sys, "argv", args), mock.patch.object(
                discover,
                "collect",
                return_value=(
                    [{"url": "https://offline.example/feed"}],
                    [],
                    [
                        {
                            "url": "https://offline.example/feed",
                            "error_type": "connection",
                            "error": "offline",
                        }
                    ],
                    [{"url": "https://offline.example/feed", "status": "failed"}],
                ),
            ):
                self.assertEqual(discover.main(), 1)
            output = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(len(output["source_failures"]), 1)
            self.assertEqual(output["results"], [])


if __name__ == "__main__":
    unittest.main()
