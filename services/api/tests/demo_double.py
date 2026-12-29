"""In-process stdlib test double for GoTrue (/auth/v1/signup, /auth/v1/token) and a few role-guarded API routes."""
from __future__ import annotations

import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

SENTINEL_PASSWORD = "Sentinel-Pw-7f3a91"
TOKEN_PREFIX = "sentinel-token-"


class DemoDouble:
    def __init__(self, host: str = "127.0.0.1", port: int = 0, token_factory=None) -> None:  # type: ignore[no-untyped-def]
        self.token_factory = token_factory or (lambda user_id, email: TOKEN_PREFIX + user_id)
        self.users: dict[str, dict[str, str]] = {}  # email -> {id, password}
        self.roles: dict[str, str] = {}  # email -> API role for the fake API routes
        self.confirmations = False
        self.signups_disabled = False
        self.requests: list[str] = []
        double = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                return

            def _send(self, status: int, body: object) -> None:
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _body(self) -> dict:
                length = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(length) or b"{}")

            def do_POST(self) -> None:  # noqa: N802
                path = urlparse(self.path)
                double.requests.append(f"POST {path.path}")
                body = self._body()
                email, password = body.get("email", ""), body.get("password", "")
                if path.path == "/auth/v1/signup":
                    if double.signups_disabled:
                        return self._send(422, {"error_code": "signup_disabled", "msg": "Signups not allowed for this instance"})
                    if email in double.users:
                        return self._send(422, {"error_code": "user_already_exists", "msg": "User already registered"})
                    user = {"id": str(uuid.uuid4()), "password": password}
                    double.users[email] = user
                    if double.confirmations:
                        return self._send(200, {"id": user["id"], "email": email})
                    return self._send(200, {"access_token": double.token_factory(user["id"], email), "user": {"id": user["id"], "email": email, "email_confirmed_at": "2026-01-01T00:00:00Z"}})
                if path.path == "/auth/v1/token":
                    user = double.users.get(email)
                    if user is None or user["password"] != password:
                        return self._send(400, {"error_code": "invalid_credentials", "msg": "Invalid login credentials"})
                    return self._send(200, {"access_token": double.token_factory(user["id"], email), "user": {"id": user["id"], "email": email}})
                if path.path == "/people-search/query":
                    return self._api(lambda role: (200, {"hits": [{"candidate_id": "candidate-poc-001"}]}) if role == "recruiter" else (403, {}))
                self._send(404, {})

            def do_GET(self) -> None:  # noqa: N802
                path = urlparse(self.path).path
                double.requests.append(f"GET {path}")
                allowed = {
                    "/admin/company-boards": "admin",
                    "/profile/overview": "job_seeker",
                    "/jobs/fit": "job_seeker",
                    "/people-search/capabilities": "recruiter",
                }
                if path == "/auth/v1/health":
                    return self._send(200, {"name": "GoTrue"})
                if path == "/me":
                    return self._api(lambda role: (200, {"role": role}))
                if path in allowed:
                    return self._api(lambda role: (200, {}) if role == allowed[path] else (403, {}))
                self._send(404, {})

            def _api(self, handler) -> None:  # type: ignore[no-untyped-def]
                token = (self.headers.get("Authorization") or "").removeprefix("Bearer ")
                user_id = token.removeprefix(TOKEN_PREFIX)
                email = next((e for e, u in double.users.items() if u["id"] == user_id), None)
                if email is None:
                    return self._send(401, {})
                status, body = handler(double.roles.get(email, "job_seeker"))
                self._send(status, body)

        self._server = ThreadingHTTPServer((host, port), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> "DemoDouble":
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._server.shutdown()
        self._server.server_close()
