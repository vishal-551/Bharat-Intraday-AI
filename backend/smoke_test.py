"""Post-deployment smoke check for the public FastAPI service.

Usage:
  python smoke_test.py https://your-service.onrender.com https://your-user.github.io
The script never accepts or sends credentials.
"""
from __future__ import annotations

import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def request(url: str, method: str = "GET", headers: dict[str, str] | None = None):
    req = Request(url, method=method, headers=headers or {})
    try:
        with urlopen(req, timeout=20) as response:
            return response.status, dict(response.headers.items()), response.read()
    except HTTPError as exc:
        return exc.code, dict(exc.headers.items()), exc.read()


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: python smoke_test.py <backend-base-url> <frontend-origin>")
        return 2

    base_url = sys.argv[1].rstrip("/")
    frontend_origin = sys.argv[2].rstrip("/")
    if not base_url.startswith("https://") or not frontend_origin.startswith("https://"):
        print("FAIL: Production smoke checks require HTTPS URLs.")
        return 2

    failures = 0

    status, headers, body = request(base_url + "/api/health")
    try:
        payload = json.loads(body)
    except (ValueError, TypeError):
        payload = {}

    health_ok = (
        status == 200
        and payload.get("status") == "ok"
        and payload.get("product_mode") == "INFORMATION_ONLY"
    )
    print(("PASS" if health_ok else "FAIL") + f": health endpoint (HTTP {status})")
    failures += not health_ok

    for name, expected in (
        ("X-Content-Type-Options", "nosniff"),
        ("X-Frame-Options", "DENY"),
        ("Referrer-Policy", "strict-origin-when-cross-origin"),
        ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
        ("Cross-Origin-Resource-Policy", "cross-origin"),
    ):
        actual = next((v for k, v in headers.items() if k.lower() == name.lower()), None)
        ok = actual == expected
        print(("PASS" if ok else "FAIL") + f": {name}={actual!r}")
        failures += not ok

    preflight_status, preflight_headers, _ = request(
        base_url + "/api/health",
        method="OPTIONS",
        headers={
            "Origin": frontend_origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    allowed_origin = next(
        (v for k, v in preflight_headers.items() if k.lower() == "access-control-allow-origin"),
        None,
    )
    cors_ok = preflight_status == 200 and allowed_origin == frontend_origin
    print(("PASS" if cors_ok else "FAIL") + f": CORS origin {frontend_origin} (HTTP {preflight_status}, allow={allowed_origin!r})")
    failures += not cors_ok

    print("PASS: no credentials were supplied; this check only tests public health and CORS.")
    print("Result: " + ("ALL CHECKS PASSED" if failures == 0 else f"{failures} CHECK(S) FAILED"))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
