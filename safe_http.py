"""Public-only HTTP transport with pinned DNS results and checked redirects."""

from dataclasses import dataclass
import http.client
import ipaddress
import socket
import ssl
import urllib.parse


ALLOWED_PORTS = {80, 443}
REDIRECT_STATUSES = {301, 302, 303, 307, 308}


class SafeHTTPError(Exception):
    """Base class for errors returned by the guarded HTTP transport."""


class UnsafeURL(SafeHTTPError):
    """A URL resolves to, or redirects to, a non-public network destination."""


class DNSResolutionError(SafeHTTPError):
    """The host could not be resolved to a public address."""


class HTTPStatusError(SafeHTTPError):
    def __init__(self, status, url):
        self.status = status
        self.url = url
        super().__init__(f"http_{status}")


class TooManyRedirects(SafeHTTPError):
    pass


@dataclass
class SafeResponse:
    url: str
    status: int
    headers: dict
    body: bytes


def _public_destination(url, resolver):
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
        literal_address = ipaddress.ip_address(hostname)
    except ValueError:
        try:
            answers = resolver(
                hostname,
                port or (443 if parts.scheme.lower() == "https" else 80),
                type=socket.SOCK_STREAM,
            )
        except (OSError, TimeoutError) as exc:
            raise DNSResolutionError(f"dns_resolution_failed: {exc}") from exc
        addresses = list(
            dict.fromkeys(answer[4][0].split("%", 1)[0] for answer in answers)
        )
        if not addresses:
            raise DNSResolutionError("dns_resolution_failed: no addresses returned")
    else:
        addresses = [str(literal_address)]

    for address in addresses:
        try:
            parsed_address = ipaddress.ip_address(address)
        except ValueError as exc:
            raise UnsafeURL("invalid_dns_address") from exc
        if not parsed_address.is_global:
            raise UnsafeURL("non_public_address")

    try:
        normalized_host = str(ipaddress.ip_address(hostname))
    except ValueError:
        normalized_host = hostname.encode("idna").decode("ascii")
    safe_url = urllib.parse.urlunsplit(
        (
            parts.scheme.lower(),
            parts.netloc,
            parts.path or "/",
            parts.query,
            "",
        )
    )
    return (
        safe_url,
        normalized_host,
        port or (443 if parts.scheme.lower() == "https" else 80),
        sorted(addresses, key=lambda value: ipaddress.ip_address(value).version),
    )


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, hostname, address, port, timeout):
        super().__init__(
            hostname,
            port,
            timeout=timeout,
            context=ssl.create_default_context(),
        )
        self._pinned_address = address

    def connect(self):
        sock = socket.create_connection((self._pinned_address, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def fetch_public(
    url,
    timeout=20,
    max_bytes=5_000_000,
    headers=None,
    resolver=socket.getaddrinfo,
    method="GET",
    body=None,
    allow_redirects=True,
):
    """Fetch a public HTTP(S) resource without DNS rebinding or unsafe redirects."""
    if method not in {"GET", "HEAD", "POST"}:
        raise SafeHTTPError("unsupported_http_method")
    if body is not None and not isinstance(body, bytes):
        raise SafeHTTPError("request_body_must_be_bytes")
    current_url = url
    current_method = method
    current_body = body
    original_origin = None
    for _ in range(6):
        safe_url, hostname, port, addresses = _public_destination(current_url, resolver)
        parts = urllib.parse.urlsplit(safe_url)
        origin = (parts.scheme.lower(), hostname.lower(), port)
        if original_origin is None:
            original_origin = origin
        elif origin != original_origin and current_method != "GET":
            raise UnsafeURL("cross_origin_redirect_for_non_get")
        path = urllib.parse.urlunsplit(("", "", parts.path or "/", parts.query, ""))
        address = addresses[0]
        if parts.scheme == "https":
            connection = _PinnedHTTPSConnection(hostname, address, port, timeout)
        else:
            connection = http.client.HTTPConnection(address, port, timeout=timeout)
        host_header = f"[{hostname}]" if ":" in hostname else hostname
        request_headers = {
            "Connection": "close",
        }
        request_headers.update(headers or {})
        if origin != original_origin:
            request_headers = {
                key: value for key, value in request_headers.items()
                if key.lower() not in {"authorization", "proxy-authorization", "x-goog-api-key"}
            }
        request_headers["Host"] = host_header
        try:
            connection.request(current_method, path, body=current_body, headers=request_headers)
            response = connection.getresponse()
            if response.status in REDIRECT_STATUSES:
                location = response.getheader("Location")
                response.read(1024)
                if not location:
                    raise SafeHTTPError("http_redirect_without_location")
                if not allow_redirects:
                    raise SafeHTTPError("redirect_not_allowed")
                if response.status in {301, 302, 303} and current_method != "GET":
                    current_method = "GET"
                    current_body = None
                current_url = urllib.parse.urljoin(safe_url, location)
                continue
            if response.status < 200 or response.status >= 300:
                raise HTTPStatusError(response.status, safe_url)
            body = response.read(max_bytes)
            return SafeResponse(
                url=safe_url,
                status=response.status,
                headers=dict(response.getheaders()),
                body=body,
            )
        except socket.gaierror as exc:
            raise DNSResolutionError(f"dns_resolution_failed: {exc}") from exc
        except (TimeoutError, socket.timeout) as exc:
            raise SafeHTTPError(f"timeout: {exc}") from exc
        except http.client.HTTPException as exc:
            raise SafeHTTPError(f"http_protocol_error: {exc}") from exc
        except OSError as exc:
            raise SafeHTTPError(f"connection_error: {exc}") from exc
        finally:
            connection.close()
    raise TooManyRedirects("too_many_redirects")
