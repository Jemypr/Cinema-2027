"""Conservatively triage discovery leads; human review is required before publication."""

import argparse
import datetime as dt
import http.client
import html.parser
import ipaddress
import json
import re
import socket
import ssl
import urllib.error
import urllib.parse
from collections import Counter
from pathlib import Path

from discover import canonical_url

DEFAULT_INPUT = Path(__file__).with_name("discovered_raw.json")
DEFAULT_CONFIG = Path(__file__).with_name("search_sources.json")
DEFAULT_PENDING = Path(__file__).with_name("pending.json")
DEFAULT_REPORT = Path(__file__).with_name("verification_report.json")
USER_AGENT = "Cinema-2027-verification/1.0 (+https://jemypr.github.io/Cinema-2027/)"
MAX_PAGE_BYTES = 2_000_000
ALLOWED_PORTS = {80, 443}
MONTHS = {
    month.lower(): number
    for number, names in enumerate(
        (
            ("January", "Jan"),
            ("February", "Feb"),
            ("March", "Mar"),
            ("April", "Apr"),
            ("May",),
            ("June", "Jun"),
            ("July", "Jul"),
            ("August", "Aug"),
            ("September", "Sep", "Sept"),
            ("October", "Oct"),
            ("November", "Nov"),
            ("December", "Dec"),
        ),
        1,
    )
    for month in names
}
MONTH_PATTERN = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE_PATTERNS = (
    re.compile(r"(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?!\d)"),
    re.compile(rf"\b({MONTH_PATTERN})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?[,]?\s+(20\d{{2}})\b", re.I),
    re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTH_PATTERN})\.?[,]?\s+(20\d{{2}})\b", re.I),
)


class _TextExtractor(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.title_parts = []
        self.in_title = False
        self.hidden_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"script", "style", "noscript"}:
            self.hidden_depth += 1
        if tag.lower() == "title":
            self.in_title = True

    def handle_endtag(self, tag):
        if tag.lower() in {"script", "style", "noscript"} and self.hidden_depth:
            self.hidden_depth -= 1
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.hidden_depth:
            return
        text = " ".join(data.split())
        if text:
            self.parts.append(text)
            if self.in_title:
                self.title_parts.append(text)


def extract_page_text(document):
    parser = _TextExtractor()
    parser.feed(document)
    return " ".join(parser.parts), " ".join(parser.title_parts)


class UnsafeURL(ValueError):
    """A URL resolves to, or redirects to, a non-public network destination."""


def resolve_public_url(url, resolver=socket.getaddrinfo):
    """Validate a public destination and return the exact IPs safe to connect to."""
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise UnsafeURL("invalid_url") from exc
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        raise UnsafeURL("unsupported_url")
    if parts.username is not None or parts.password is not None:
        raise UnsafeURL("embedded_credentials")
    if port is not None and port not in ALLOWED_PORTS:
        raise UnsafeURL("disallowed_port")

    hostname = parts.hostname.rstrip(".").lower()
    if hostname == "localhost" or hostname.endswith((".localhost", ".local", ".internal")):
        raise UnsafeURL("non_public_hostname")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        try:
            answers = resolver(hostname, port or (443 if parts.scheme.lower() == "https" else 80),
                               type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise UnsafeURL("dns_resolution_failed") from exc
        except (OSError, TimeoutError) as exc:
            raise UnsafeURL("dns_resolution_failed") from exc
        addresses = list(dict.fromkeys(
            answer[4][0].split("%", 1)[0] for answer in answers
        ))
        if not addresses:
            raise UnsafeURL("dns_resolution_failed")
    else:
        addresses = [str(address)]
    for resolved in addresses:
        try:
            parsed_address = ipaddress.ip_address(resolved)
        except ValueError as exc:
            raise UnsafeURL("invalid_dns_address") from exc
        if not parsed_address.is_global:
            raise UnsafeURL("non_public_address")
    safe_url = urllib.parse.urlunsplit(
        (parts.scheme.lower(), parts.netloc, parts.path or "/", parts.query, "")
    )
    try:
        normalized_host = str(ipaddress.ip_address(hostname))
    except ValueError:
        normalized_host = hostname.encode("idna").decode("ascii")
    return (
        safe_url,
        normalized_host,
        port or (443 if parts.scheme.lower() == "https" else 80),
        sorted(addresses, key=lambda value: ipaddress.ip_address(value).version),
    )


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, hostname, address, port, timeout):
        super().__init__(hostname, port, timeout=timeout, context=ssl.create_default_context())
        self._pinned_address = address

    def connect(self):
        sock = socket.create_connection((self._pinned_address, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def extract_date_candidates(text, observed_in):
    """Extract possible dates, without assuming they are application deadlines."""
    candidates = []
    for pattern_index, pattern in enumerate(DATE_PATTERNS):
        for match in pattern.finditer(text):
            try:
                if pattern_index == 0:
                    year, month, day = (int(value) for value in match.groups())
                elif pattern_index == 1:
                    month_name, day, year = match.groups()
                    month, day, year = MONTHS[month_name.lower().rstrip(".")], int(day), int(year)
                else:
                    day, month_name, year = match.groups()
                    month, day, year = MONTHS[month_name.lower().rstrip(".")], int(day), int(year)
                date = dt.date(int(year), int(month), int(day))
            except (KeyError, ValueError):
                continue
            candidate = {
                "date": date.isoformat(),
                "text": match.group(0),
                "observed_in": observed_in,
            }
            if all(existing[1] != candidate for existing in candidates):
                candidates.append((match.start(), candidate))
    return [candidate for _, candidate in sorted(candidates, key=lambda value: value[0])]


def check_url(url, timeout=15):
    """Check a public URL, validating every redirect target before following it."""
    normalized = canonical_url(url or "")
    if not normalized:
        return {"url": url or "", "reachable": False, "error": "invalid_http_url"}
    current_url = normalized
    try:
        for _ in range(6):
            safe_url, hostname, port, addresses = resolve_public_url(current_url)
            parts = urllib.parse.urlsplit(safe_url)
            path = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, ""))
            address = addresses[0]
            if parts.scheme == "https":
                connection = _PinnedHTTPSConnection(hostname, address, port, timeout)
            else:
                connection = http.client.HTTPConnection(address, port, timeout=timeout)
            host_header = f"[{hostname}]" if ":" in hostname else hostname
            try:
                connection.request(
                    "GET",
                    path,
                    headers={
                        "Host": host_header,
                        "User-Agent": USER_AGENT,
                        "Range": f"bytes=0-{MAX_PAGE_BYTES - 1}",
                        "Connection": "close",
                    },
                )
                response = connection.getresponse()
                if response.status in {301, 302, 303, 307, 308}:
                    location = response.getheader("Location")
                    response.read(1024)
                    if not location:
                        return {
                            "url": normalized,
                            "reachable": False,
                            "status": response.status,
                            "error": "http_redirect_without_location",
                        }
                    current_url = urllib.parse.urljoin(safe_url, location)
                    continue
                if response.status < 200 or response.status >= 300:
                    return {
                        "url": normalized,
                        "final_url": safe_url,
                        "reachable": False,
                        "status": response.status,
                        "error": f"http_{response.status}",
                    }
                body = response.read(MAX_PAGE_BYTES)
                content_type = response.getheader("Content-Type", "")
                is_html = "html" in content_type.lower() or not content_type
                text, title = extract_page_text(body.decode("utf-8", "replace")) if is_html else ("", "")
                return {
                    "url": normalized,
                    "final_url": safe_url,
                    "reachable": True,
                    "status": response.status,
                    "content_type": content_type,
                    "title": title,
                    "page_text": text,
                }
            finally:
                connection.close()
        return {
            "url": normalized,
            "reachable": False,
            "error": "too_many_redirects",
        }
    except UnsafeURL as exc:
        return {"url": normalized, "reachable": False, "error": str(exc)}
    except socket.gaierror as exc:
        return {"url": normalized, "reachable": False, "error": f"dns_resolution_failed: {exc}"}
    except (TimeoutError, socket.timeout) as exc:
        return {"url": normalized, "reachable": False, "error": f"timeout: {exc}"}
    except http.client.HTTPException as exc:
        return {"url": normalized, "reachable": False, "error": f"http_protocol_error: {exc}"}
    except OSError as exc:
        return {"url": normalized, "reachable": False, "error": f"connection_error: {exc}"}


def _domain_allowed(url, domains):
    hostname = (urllib.parse.urlsplit(url or "").hostname or "").lower().rstrip(".")
    return bool(hostname) and any(
        hostname == domain.lower().lstrip(".").rstrip(".")
        or hostname.endswith("." + domain.lower().lstrip(".").rstrip("."))
        for domain in domains
    )


def _parse_iso_date(value):
    try:
        return dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def verify_candidate(candidate, approved_domains, today=None, check=check_url):
    """Return one conservative triage record; never auto-approve a raw discovery."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    item = dict(candidate)
    review = candidate.get("human_review") or {}
    discovery_sources = candidate.get("discovery_sources", [])
    provenance_url = next(
        (
            source.get("feed_url")
            for source in discovery_sources
            if source.get("feed_url") and source.get("kind") != "discovery_only"
        ),
        "",
    )
    official_url = (
        review.get("official_source_url")
        or candidate.get("source_url")
        or provenance_url
        or candidate.get("url", "")
    )
    application_url = review.get("application_url") or candidate.get("url", "")
    category_domains = (
        approved_domains.get(candidate.get("category", ""), [])
        if isinstance(approved_domains, dict)
        else approved_domains
    )
    official_by_allowlist = _domain_allowed(official_url, category_domains)
    checks = {}
    if official_url:
        checks["official_source"] = check(official_url)
    if application_url and canonical_url(application_url) != canonical_url(official_url):
        checks["application"] = check(application_url)
    elif application_url:
        checks["application"] = checks.get("official_source") or check(application_url)

    page = checks.get("official_source", {})
    official_page_reachable = bool(page.get("reachable"))
    official_evidence = official_by_allowlist or (
        review.get("source_official") is True
        and bool(review.get("reviewer"))
        and bool(review.get("reviewed_at"))
        and bool(review.get("official_source_url"))
    )

    deadline = review.get("deadline")
    deadline_date = _parse_iso_date(deadline)
    page_candidates = (
        extract_date_candidates(page.get("page_text", ""), "official_source_page")
        if official_evidence and official_page_reachable
        else []
    )
    snippet_candidates = extract_date_candidates(
        " ".join(str(candidate.get(key, "")) for key in ("title", "description")),
        "discovery_snippet",
    )
    extracted_candidates = page_candidates + snippet_candidates
    reasons = []

    if not canonical_url(application_url):
        status = "rejected"
        reasons.append("لا يوجد رابط تقديم صالح ببروتوكول HTTP أو HTTPS.")
    elif review.get("egypt_eligible") is False:
        status = "rejected"
        reasons.append("المراجعة البشرية تؤكد عدم أهلية المتقدمين من مصر.")
    elif review.get("application_open") is False:
        status = "rejected"
        reasons.append("المراجعة البشرية تؤكد إغلاق التقديم.")
    elif (
        official_evidence
        and review.get("source_official") is True
        and review.get("reviewer")
        and review.get("reviewed_at")
        and deadline_date
        and deadline_date < today
    ):
        status = "rejected"
        reasons.append("الموعد النهائي المؤكد في المراجعة البشرية قد مضى.")
    else:
        complete_human_review = (
            official_evidence
            and review.get("egypt_eligible") is True
            and review.get("application_open") is True
            and review.get("source_official") is True
            and review.get("current_cycle") is True
            and bool(review.get("reviewer"))
            and bool(review.get("reviewed_at"))
            and bool(review.get("official_source_url"))
            and bool(review.get("application_url"))
            and deadline_date is not None
            and deadline_date >= today
            and bool(review.get("opportunity_type"))
            and isinstance(review.get("entry_fee"), str)
            and bool(review.get("entry_fee").strip())
            and checks.get("application", {}).get("reachable") is True
            and official_page_reachable
        )
        if complete_human_review:
            status = "confirmed"
            reasons.append("الحقول الأساسية موثقة بالمصدر الرسمي ومراجعة بشرية.")
        else:
            status = "needs_human_verification"
            if not official_evidence:
                reasons.append("لم يُثبت أن المصدر رسمي وفق قائمة النطاقات المعتمدة أو مراجعة بشرية.")
            if not official_page_reachable:
                reasons.append("تعذر تأكيد الوصول إلى صفحة المصدر الرسمي.")
            if not deadline_date:
                reasons.append("لا يوجد موعد نهائي مؤكد يدويًا بصيغة YYYY-MM-DD.")
            if review.get("current_cycle") is not True:
                reasons.append("لم يتم تأكيد أن الإعلان يخص الدورة الحالية.")
            if review.get("egypt_eligible") is not True:
                reasons.append("أهلية المتقدمين من مصر غير مؤكدة.")
            if review.get("application_open") is not True:
                reasons.append("حالة فتح التقديم غير مؤكدة.")
            if not checks.get("application", {}).get("reachable"):
                reasons.append("رابط التقديم لم يُتحقق من إمكانية الوصول إليه.")
            if not review.get("opportunity_type"):
                reasons.append("نوع الفرصة يحتاج إلى مراجعة.")
            if not review.get("application_url"):
                reasons.append("رابط التقديم الرسمي غير موثق في المراجعة البشرية.")
            if not review.get("entry_fee"):
                reasons.append("رسوم التقديم أو عدم وجودها غير موثق.")

    item["verification"] = {
        "status": status,
        "checked_at": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
        "official_source_url": official_url,
        "official_by_allowlist": official_by_allowlist,
        "official_evidence": official_evidence,
        "egypt_eligible": review.get("egypt_eligible"),
        "application_open": review.get("application_open"),
        "confirmed_deadline": deadline if deadline_date else None,
        "date_candidates": extracted_candidates,
        "link_checks": {
            key: {field: value for field, value in result.items() if field != "page_text"}
            for key, result in checks.items()
        },
        "reasons": reasons,
    }
    return item


def verify_all(raw, config, today=None, check=check_url):
    approved = {
        category["id"]: {
            str(domain).lower().lstrip(".").rstrip(".")
            for domain in category.get("official_domains", [])
        }
        for category in config.get("categories", [])
    }
    results = []
    seen = set()
    for candidate in raw.get("results", []):
        item = verify_candidate(candidate, approved, today=today, check=check)
        key = canonical_url(item.get("url", ""))
        if key and key in seen:
            item["verification"]["status"] = "rejected"
            item["verification"]["reasons"].append("نتيجة مكررة داخل ملف الاكتشاف.")
        elif key:
            seen.add(key)
        results.append(item)
    counts = Counter(item["verification"]["status"] for item in results)
    return {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
        "source_failures": raw.get("source_failures", []),
        "summary": {
            "total": len(results),
            "confirmed": counts["confirmed"],
            "needs_human_verification": counts["needs_human_verification"],
            "rejected": counts["rejected"],
        },
        "results": results,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--pending", type=Path, default=DEFAULT_PENDING)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--offline", action="store_true", help="Skip all HTTP link checks.")
    args = parser.parse_args(argv)
    with args.input.open(encoding="utf-8") as stream:
        raw = json.load(stream)
    with args.config.open(encoding="utf-8") as stream:
        config = json.load(stream)
    link_checker = (lambda _url: {"url": _url, "reachable": False, "error": "offline"}) if args.offline else check_url
    report = verify_all(raw, config, check=link_checker)
    pending = {
        "generated_at": report["generated_at"],
        "results": [
            item
            for item in report["results"]
            if item["verification"]["status"] == "needs_human_verification"
        ],
    }
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.pending.write_text(json.dumps(pending, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = report["summary"]
    print(
        "نتائج التحقق الأولي: "
        f"{summary['confirmed']} مؤكدة بمراجعة بشرية، "
        f"{summary['needs_human_verification']} تحتاج مراجعة، "
        f"{summary['rejected']} مرفوضة."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
