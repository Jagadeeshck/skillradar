from __future__ import annotations

import pytest
from starlette.requests import Request

from app.core.logging import _request_fields, truncate_ip


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("203.0.113.77", "203.0.113.0"),
        ("2001:db8:abcd:12:3456:789a:bcde:f012", "2001:db8:abcd::"),
        ("::ffff:198.51.100.9", "198.51.100.0"),
        ("fe80::1%eth0", "fe80::"),
        ("not-an-ip", None),
        ("", None),
        (None, None),
    ],
)
def test_truncate_ip(host, expected) -> None:  # type: ignore[no-untyped-def]
    assert truncate_ip(host) == expected


def _request(client: tuple[str, int] | None) -> Request:
    scope = {"type": "http", "method": "GET", "path": "/health", "headers": [], "client": client, "query_string": b""}
    return Request(scope)


def test_request_fields_hold_truncated_address() -> None:
    fields = _request_fields(_request(("203.0.113.77", 5000)), 200, 1, "rid", "api.request")
    assert fields["client.address"] == "203.0.113.0"
    assert "203.0.113.77" not in str(fields)


def test_request_fields_omit_invalid_or_missing_client() -> None:
    assert "client.address" not in _request_fields(_request(("garbage", 1)), 200, 1, "rid", "a")
    assert "client.address" not in _request_fields(_request(None), 200, 1, "rid", "a")
