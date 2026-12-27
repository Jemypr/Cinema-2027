"""Collect unverified cinema opportunity leads from RSS feeds and Google News RSS."""

import argparse
import concurrent.futures
import datetime as dt
import email.utils
import html
import html.parser
import http.client
import json
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

USER_AGENT = "Cinema-2027-discovery/1.0 (+https://jemypr.github.io/Cinema-2027/)"
DEFAULT_CONFIG = Path(__file__).with_name("search_sources.json")
DEFAULT_OUTPUT = Path(__file__).with_name("discovered_raw.json")
TRACKING_PARAMS = {"fbclid", "gclid", "mc_cid", "mc_eid"}
OPPORTUNITY_TERMS = re.compile(
    r"\b(open call|call for|application|apply|submission|grant|fund|residen|lab|"
    r"workshop|festival|market|training)\b|"
    r"فرص|تقديم|منح|تمويل|إقامة|ورشة|مهرجان|تدريب|سينما|أفلام|"
    r"appel|candidature|aide|résidence|atelier|festival|cinéma|formation",
    re.IGNORECASE,
)


def _local_name(tag):
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(element, names):
    for child in element:
        if _local_name(child.tag) in names:
            text = " ".join(child.itertext()).strip()
            if text:
                return text
            href = child.attrib.get("href")
            if href:
                return href.strip()
    return ""


def _publication_date(value):
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def detect_language(text):
    """Identify Arabic/French/English where there is a clear textual signal."""
    text = html.unescape(text)
    if re.search(r"[\u0600-\u06ff]", text):
        return "ar"
    lowered = f" {text.lower()} "
    if re.search(r"[àâçéèêëîïôùûüÿœæ]", lowered) or re.search(
        r"\b(appel|aide|cinéma|festival|résidence|candidatures|films|pour|avec)\b",
        lowered,
    ):
        return "fr"
    if re.search(
        r"\b(the|and|for|film|films|open|call|grant|festival|deadline|applications)\b",
        lowered,
    ):
        return "en"
    return "und"


def canonical_url(url):
    try:
        parts = urllib.parse.urlsplit(url.strip())
        hostname = parts.hostname
    except (AttributeError, ValueError):
        return ""
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return ""
    if not hostname:
        return ""
    query = [
        (key, value)
        for key, value in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in TRACKING_PARAMS
    ]
    path = parts.path.rstrip("/") or "/"
    return urllib.parse.urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), path, urllib.parse.urlencode(query), "")
    )


def parse_feed(
    content,
    feed_url,
    category,
    query="",
    search_language="und",
    source_kind="discovery_only",
    source_name="",
):
    """Extract feed records while preserving publisher and feed provenance."""
    root = ET.fromstring(content)
    entries = [node for node in root.iter() if _local_name(node.tag) in {"item", "entry"}]
    records = []
    for entry in entries:
        title = _child_text(entry, {"title"})
        link = _child_text(entry, {"link"})
        if not link:
            continue
        url = canonical_url(urllib.parse.urljoin(feed_url, html.unescape(link)))
        if not title or not url:
            continue
        description = _child_text(entry, {"description", "summary", "content"})
        source = ""
        source_url = ""
        for node in entry:
            if _local_name(node.tag) == "source":
                source = " ".join(node.itertext()).strip()
                source_url = node.attrib.get("url", "").strip()
                break
        if not source:
            source = urllib.parse.urlsplit(url).hostname or ""
        records.append(
            {
                "title": html.unescape(re.sub(r"<[^>]*>", " ", title)).strip(),
                "url": url,
                "published_at": _publication_date(
                    _child_text(entry, {"pubdate", "published", "updated", "date"})
                ),
                "language": detect_language(f"{title} {description}"),
                "search_language": search_language,
                "source": source,
                "source_url": source_url,
                "feed_url": feed_url,
                "source_kind": source_kind,
                "source_name": source_name or urllib.parse.urlsplit(feed_url).netloc,
                "category": category,
                "query": query,
                "description": html.unescape(
                    re.sub(r"<[^>]*>", " ", description)
                ).strip(),
            }
        )
    return records


class _PageLinkParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self._href = None
        self._text = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data):
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            title = " ".join(" ".join(self._text).split())
            self.links.append((self._href, title))
            self._href = None
            self._text = []


def parse_open_calls_page(
    content,
    page_url,
    category,
    source_name="",
    search_language="und",
    source_kind="unverified_page_candidate",
    keywords=None,
    keyword_groups=None,
):
    """Extract opportunity-like links from a configured open-calls page."""
    parser = _PageLinkParser()
    parser.feed(content.decode("utf-8", "replace") if isinstance(content, bytes) else content)
    records = []
    for href, title in parser.links:
        url = canonical_url(urllib.parse.urljoin(page_url, html.unescape(href or "")))
        if not url or not title:
            continue
        if keyword_groups:
            title_lower = title.lower()
            if not all(
                any(phrase.lower() in title_lower for phrase in group)
                for group in keyword_groups
            ):
                continue
        elif keywords:
            if not any(word.lower() in title.lower() for word in keywords):
                continue
        elif not OPPORTUNITY_TERMS.search(title):
            continue
        records.append(
            {
                "title": html.unescape(title),
                "url": url,
                "published_at": None,
                "language": detect_language(title),
                "search_language": search_language,
                "source": source_name or urllib.parse.urlsplit(page_url).netloc,
                "source_url": page_url,
                "feed_url": page_url,
                "source_kind": source_kind,
                "source_name": source_name or urllib.parse.urlsplit(page_url).netloc,
                "category": category,
                "query": "",
                "description": "",
            }
        )
    return records


def _google_news_url(query, locale, days):
    search = f"({query}) when:{days}d"
    parameters = urllib.parse.urlencode(
        {
            "q": search,
            "hl": locale["hl"],
            "gl": locale["gl"],
            "ceid": locale["ceid"],
        }
    )
    return f"https://news.google.com/rss/search?{parameters}"


def build_tasks(config):
    tasks = []
    news = config.get("google_news", {})
    if news.get("enabled", False):
        for category in config.get("categories", []):
            for language, queries in category.get("queries", {}).items():
                locale = news.get("locales", {}).get(language)
                if locale is None:
                    raise ValueError(f"Google News locale is not configured: {language}")
                for query in queries:
                    tasks.append(
                        {
                            "url": _google_news_url(query, locale, int(news.get("days", 30))),
                            "category": category["id"],
                            "query": query,
                            "search_language": language,
                            "source_kind": "discovery_only",
                            "source_name": "Google News RSS",
                        }
                    )
    for category in config.get("categories", []):
        for feed in category.get("feeds", []):
            tasks.append(
                {
                    "url": feed["url"],
                    "category": category["id"],
                    "query": "",
                    "search_language": feed.get("language", "und"),
                    "source_kind": feed.get("kind", "discovery_only"),
                    "source_name": feed.get("name", urllib.parse.urlsplit(feed["url"]).netloc),
                }
            )
        for page in category.get("pages", []):
            tasks.append(
                {
                    "url": page["url"],
                    "category": category["id"],
                    "query": "",
                    "search_language": page.get("language", "und"),
                    "source_kind": page.get("kind", "official_open_calls"),
                    "source_name": page.get("name", urllib.parse.urlsplit(page["url"]).netloc),
                    "transport": "html",
                    "keywords": page.get("keywords", []),
                    "keyword_groups": page.get("keyword_groups", []),
                    "enabled": page.get("enabled", True),
                }
            )
    return [task for task in tasks if task.get("enabled", True)]


def fetch_feed(task, timeout=20):
    request = urllib.request.Request(task["url"], headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        content = response.read(5_000_000)
    if task.get("transport") == "html":
        return parse_open_calls_page(
            content,
            task["url"],
            task["category"],
            task["source_name"],
            task["search_language"],
            task["source_kind"],
            task.get("keywords"),
            task.get("keyword_groups"),
        )
    return parse_feed(
        content,
        task["url"],
        task["category"],
        task["query"],
        task["search_language"],
        task["source_kind"],
        task["source_name"],
    )


def classify_source_error(error):
    if isinstance(error, urllib.error.HTTPError):
        return "http"
    if isinstance(error, urllib.error.URLError):
        reason = error.reason
        if isinstance(reason, socket.gaierror):
            return "dns"
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return "timeout"
        return "connection"
    if isinstance(error, (TimeoutError, socket.timeout)):
        return "timeout"
    if isinstance(error, ET.ParseError):
        return "rss_parse"
    if isinstance(error, socket.gaierror):
        return "dns"
    if isinstance(error, http.client.HTTPException):
        return "http_protocol"
    return "connection"


def collect(config, max_workers=8):
    tasks = build_tasks(config)
    records = []
    failures = []
    source_results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(fetch_feed, task): task for task in tasks}
        for future in concurrent.futures.as_completed(futures):
            task = futures[future]
            try:
                source_records = future.result()
                records.extend(source_records)
                source_results.append(
                    {
                        "url": task["url"],
                        "category": task["category"],
                        "query": task["query"],
                        "status": "success",
                        "records": len(source_records),
                    }
                )
            except (
                urllib.error.HTTPError,
                OSError,
                urllib.error.URLError,
                http.client.HTTPException,
                ET.ParseError,
                ValueError,
            ) as exc:
                failure = {
                    "url": task["url"],
                    "category": task["category"],
                    "query": task["query"],
                    "error_type": classify_source_error(exc),
                    "error": str(exc),
                }
                failures.append(failure)
                source_results.append({**failure, "status": "failed", "records": 0})
                print(f"تعذر جلب المصدر {task['url']}: {exc}", file=sys.stderr)
    return (
        tasks,
        deduplicate(records, int(config.get("max_age_days", 60))),
        failures,
        source_results,
    )


def deduplicate(records, max_age_days, today=None):
    today = today or dt.datetime.now(dt.timezone.utc)
    cutoff = today - dt.timedelta(days=max_age_days)
    by_url = {}
    for record in records:
        published = record.get("published_at")
        if published:
            try:
                published_date = dt.datetime.fromisoformat(published.replace("Z", "+00:00"))
            except (TypeError, ValueError):
                published_date = None
            if published_date and published_date < cutoff:
                continue
        key = canonical_url(record.get("url", ""))
        if not key:
            continue
        current = by_url.get(key)
        if current is None:
            current = dict(record)
            current["categories"] = [record["category"]] if record.get("category") else []
            current["matched_queries"] = [record["query"]] if record.get("query") else []
            current["search_languages"] = (
                [record["search_language"]] if record.get("search_language") else []
            )
            current["discovery_sources"] = [
                {
                    "kind": record.get("source_kind", "discovery_only"),
                    "name": record.get("source_name") or record.get("source", ""),
                    "feed_url": record.get("feed_url", ""),
                    "publisher_url": record.get("source_url", ""),
                }
            ]
            by_url[key] = current
            continue
        for field, value in (
            ("categories", record.get("category")),
            ("matched_queries", record.get("query")),
            ("search_languages", record.get("search_language")),
        ):
            if value and value not in current[field]:
                current[field].append(value)
        if record.get("published_at") and (
            not current.get("published_at")
            or record["published_at"] > current["published_at"]
        ):
            for field in ("title", "published_at", "language", "source", "source_url", "description"):
                if record.get(field):
                    current[field] = record[field]
        if not current.get("source_url") and record.get("source_url"):
            current["source_url"] = record["source_url"]
        provenance = {
            "kind": record.get("source_kind", "discovery_only"),
            "name": record.get("source_name") or record.get("source", ""),
            "feed_url": record.get("feed_url", ""),
            "publisher_url": record.get("source_url", ""),
        }
        if provenance not in current["discovery_sources"]:
            current["discovery_sources"].append(provenance)
    return sorted(
        by_url.values(),
        key=lambda item: item.get("published_at") or "",
        reverse=True,
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    with args.config.open(encoding="utf-8") as source_file:
        config = json.load(source_file)
    tasks, records, failures, source_results = collect(config, args.workers)
    result = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
        "queries_run": len(tasks),
        "source_results": sorted(
            source_results,
            key=lambda source: (
                source.get("category", ""),
                source.get("query", ""),
                source.get("url", ""),
            ),
        ),
        "source_failures": failures,
        "results": records,
    }
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"اكتمل الاكتشاف: {len(records)} نتيجة أولية من {len(tasks)} استعلام/خلاصة؛ "
        f"{len(tasks) - len(failures)} مصدر نجح و{len(failures)} فشل. النتائج غير متحقق منها."
    )
    for error_type, count in sorted(
        Counter(failure["error_type"] for failure in failures).items()
    ):
        print(f"إخفاقات {error_type}: {count}")
    return 1 if failures and not records else 0


if __name__ == "__main__":
    raise SystemExit(main())
