import socket
import unittest
from unittest import mock

import safe_http


PUBLIC_IPV4 = "93.184.216.34"


def answer(address):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))]


class FakeResponse:
    def __init__(self, status=200, headers=None, body=b"ok"):
        self.status = status
        self.headers = headers or {}
        self.body = body

    def getheader(self, key):
        return self.headers.get(key)

    def getheaders(self):
        return list(self.headers.items())

    def read(self, _limit=-1):
        return self.body


class FakeConnection:
    def __init__(self, response):
        self.response = response

    def request(self, *_args, **_kwargs):
        pass

    def getresponse(self):
        return self.response

    def close(self):
        pass


class SafeHTTPTests(unittest.TestCase):
    def test_blocks_private_ipv4_ipv6_and_localhost(self):
        for url in (
            "http://127.0.0.1/",
            "http://10.1.2.3/",
            "http://192.168.1.4/",
            "http://[::1]/",
            "http://[fd00::1]/",
            "http://localhost/",
        ):
            with self.subTest(url=url), self.assertRaises(safe_http.UnsafeURL):
                safe_http.fetch_public(url)

    def test_rejects_dns_rebinding_with_any_private_answer(self):
        resolver = lambda *_args, **_kwargs: answer(PUBLIC_IPV4) + answer("169.254.1.2")
        with self.assertRaises(safe_http.UnsafeURL):
            safe_http.fetch_public("https://rebind.example/", resolver=resolver)

    def test_redirect_to_private_address_is_blocked_before_connection(self):
        responses = [FakeResponse(302, {"Location": "http://127.0.0.1/admin"})]
        with mock.patch.object(
            safe_http, "_PinnedHTTPSConnection", side_effect=lambda *_args: FakeConnection(responses.pop(0))
        ):
            with self.assertRaises(safe_http.UnsafeURL):
                safe_http.fetch_public(
                    "https://public.example/", resolver=lambda *_args, **_kwargs: answer(PUBLIC_IPV4)
                )

    def test_redirect_to_unsafe_protocol_is_blocked(self):
        with mock.patch.object(
            safe_http,
            "_PinnedHTTPSConnection",
            return_value=FakeConnection(FakeResponse(302, {"Location": "file:///etc/passwd"})),
        ):
            with self.assertRaises(safe_http.UnsafeURL):
                safe_http.fetch_public(
                    "https://public.example/",
                    resolver=lambda *_args, **_kwargs: answer(PUBLIC_IPV4),
                )

    def test_allows_redirect_to_a_public_host(self):
        connections = [
            FakeConnection(FakeResponse(302, {"Location": "https://other.example/path"})),
            FakeConnection(FakeResponse(body=b"done")),
        ]
        with mock.patch.object(safe_http, "_PinnedHTTPSConnection", side_effect=connections):
            response = safe_http.fetch_public(
                "https://public.example/",
                resolver=lambda *_args, **_kwargs: answer(PUBLIC_IPV4),
            )
        self.assertEqual(response.url, "https://other.example/path")
        self.assertEqual(response.body, b"done")

    def test_rejects_unsafe_scheme_port_and_malformed_url(self):
        for url in ("file:///etc/passwd", "https://example.org:8443/", "https://[broken/"):
            with self.subTest(url=url), self.assertRaises(safe_http.UnsafeURL):
                safe_http.fetch_public(url)

    def test_api_request_can_explicitly_refuse_redirects(self):
        with mock.patch.object(
            safe_http,
            "_PinnedHTTPSConnection",
            return_value=FakeConnection(FakeResponse(302, {"Location": "https://other.example/"})),
        ):
            with self.assertRaisesRegex(safe_http.SafeHTTPError, "redirect_not_allowed"):
                safe_http.fetch_public(
                    "https://public.example/api",
                    resolver=lambda *_args, **_kwargs: answer(PUBLIC_IPV4),
                    method="POST",
                    body=b"{}",
                    allow_redirects=False,
                )


if __name__ == "__main__":
    unittest.main()
