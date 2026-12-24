"""Unit tests for Token Dial OpenCode official live collector (v0.7 / OC1).

Run from the bridge directory:
    python -m unittest discover -s tests

All tests use temporary auth/cookie/output files with fake values and a local
loopback ``http.server`` mock endpoint. They never touch the network, the real
OpenCode credential file, the device, or the real ``bridge/out`` directory.
"""

from __future__ import annotations

import base64
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

BRIDGE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BRIDGE_DIR.parent
MOCK_DIR = REPO_ROOT / "mock"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from av_bridge import adapters, daemon, live, opencode_live, snapshot  # noqa: E402
from av_bridge.adapters import AdapterError  # noqa: E402
from av_bridge.live import LiveError  # noqa: E402
from av_bridge.opencode_live import OpenCodeLiveError  # noqa: E402

try:  # optional dependency, same convention as test_live.py
    import jsonschema  # noqa: F401

    HAVE_JSONSCHEMA = True
except ImportError:  # pragma: no cover
    HAVE_JSONSCHEMA = False


OBS = "2026-12-24T12:25:52Z"
RESET_5H = "2026-12-24T15:31:00Z"
RESET_WK = "2026-12-27T16:00:00Z"
RESET_30D = "2027-01-23T16:00:00Z"

FAKE_TOKEN = "test-fake-go-key-0123456789abcdef"
FAKE_COOKIE = "session=test-fake-cookie-0123456789abcdef"
FAKE_EMAIL = "user@example.com"
SECRETS = (
    FAKE_TOKEN,
    "Bearer " + FAKE_TOKEN,
    FAKE_COOKIE,
    "test-fake-cookie",
    FAKE_EMAIL,
    "private prompt text",
    "upstream-secret-body",
)

FORBIDDEN_KEYS = {
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "credential",
    "credentials",
    "email",
    "password",
    "prompt",
    "prompts",
    "secret",
    "session_id",
    "token",
    "transcript_path",
}


def _utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


def _epoch(*args: int) -> int:
    return int(_utc(*args).timestamp())


def _epoch_ms(*args: int) -> int:
    return _epoch(*args) * 1000


def _assert_schema(test: unittest.TestCase, snap: dict) -> None:
    if HAVE_JSONSCHEMA:
        snapshot.validate_snapshot(snap)
    else:  # minimal structural fallback when jsonschema is absent
        test.assertEqual(snap["schema_version"], 2)
        test.assertEqual(snap["protocol_version"], "2.0")
        for key in (
            "snapshot_id",
            "sequence",
            "state",
            "provider",
            "windows",
            "pace",
            "ledger",
            "bridge",
            "observed_at",
            "expires_at",
            "master_window_id",
            "overage_pct",
        ):
            test.assertIn(key, snap)


def _forbidden_keys(obj: object) -> list[str]:
    found: list[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key.lower() in FORBIDDEN_KEYS:
                found.append(key)
            found.extend(_forbidden_keys(value))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_forbidden_keys(item))
    return found


def _assert_no_secrets(test: unittest.TestCase, text: str) -> None:
    for secret in SECRETS:
        test.assertNotIn(secret, text)


def _usage_payload(
    *,
    rolling_pct: int = 38,
    weekly_pct: int = 30,
    monthly_pct: int = 24,
    rolling_status: str = "ok",
) -> dict:
    return {
        "usage": {
            "rolling": {
                "status": rolling_status,
                "percent": rolling_pct,
                "resetsAt": "2026-12-24T15:31:00.000Z",
            },
            "weekly": {
                "status": "ok",
                "percent": weekly_pct,
                "resetsAt": RESET_WK,
            },
            "monthly": {
                "status": "ok",
                "percent": monthly_pct,
                "resetsAt": RESET_30D,
            },
        }
    }


def _go_payload(*, rolling_pct: int = 38, limited: bool = False) -> dict:
    return {
        "go": {
            "rolling": {
                "percent": rolling_pct,
                "limited": limited,
                "resetsAt": _epoch_ms(2026, 12, 24, 15, 31, 0),
            },
            "weekly": {
                "percent": 30,
                "limited": False,
                "resetsAt": _epoch_ms(2026, 12, 27, 16, 0, 0),
            },
            "monthly": {
                "percent": 24,
                "limited": False,
                "resetsAt": _epoch_ms(2027, 1, 23, 16, 0, 0),
            },
        }
    }


def _stats_payload() -> dict:
    return {
        "tokens": 612000,
        "cost": 1.86,
        "sessions": 12,
        "email": FAKE_EMAIL,
        "api_key": FAKE_TOKEN,
        "observed_at": OBS,
    }


def _write_auth(path: Path, *, token: str = FAKE_TOKEN) -> Path:
    path.write_text(
        json.dumps({"opencode-go": {"type": "api", "key": token}}),
        encoding="utf-8",
    )
    return path


class _MockHandler(http.server.BaseHTTPRequestHandler):
    server_version = "MockOfficial/1.0"

    def do_GET(self) -> None:  # noqa: N802
        server = self.server
        with server.lock:
            server.requests.append(
                {
                    "method": self.command,
                    "path": self.path,
                    "headers": {
                        key.lower(): value
                        for key, value in self.headers.items()
                    },
                }
            )
            spec = dict(server.spec)
        delay = float(spec.get("delay", 0.0) or 0.0)
        if delay > 0:
            time.sleep(delay)
        body = spec.get("body", b"{}")
        if isinstance(body, str):
            body = body.encode("utf-8")
        status = int(spec.get("status", 200))
        try:
            self.send_response(status)
            content_type = spec.get("content_type", "application/json")
            if content_type:
                self.send_header("Content-Type", content_type)
            for key, value in (spec.get("headers") or {}).items():
                self.send_header(str(key), str(value))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


class _MockServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _MockHandler)
        self.lock = threading.Lock()
        self.requests: list[dict] = []
        self.spec: dict = {"status": 200, "body": "{}"}


class _MockEndpoint:
    def __enter__(self) -> "_MockEndpoint":
        self.server = _MockServer()
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        return self

    @property
    def base_url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}"

    @property
    def endpoint(self) -> str:
        return self.base_url + "/inference/go/v1/usage"

    @property
    def requests(self) -> list[dict]:
        return self.server.requests

    def set_response(
        self,
        *,
        status: int = 200,
        body: object = None,
        delay: float = 0.0,
        headers: dict | None = None,
        content_type: str = "application/json",
    ) -> None:
        if body is None:
            body = {}
        if not isinstance(body, (str, bytes)):
            body = json.dumps(body, ensure_ascii=False)
        self.server.spec = {
            "status": status,
            "body": body,
            "delay": delay,
            "headers": headers or {},
            "content_type": content_type,
        }

    def __exit__(self, exc_type, exc, tb) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


class OfficialCollectorTests(unittest.TestCase):
    def test_usage_shape_mapping_and_snapshot_fields(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            mock.set_response(body=_usage_payload())
            auth = _write_auth(Path(tmp) / "auth.json")
            snap = opencode_live.collect_opencode_official(
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
                sequence=4,
            )
            self.assertEqual(len(mock.requests), 1)
            req = mock.requests[0]
            self.assertEqual(req["method"], "GET")
            self.assertEqual(req["path"], "/inference/go/v1/usage")
            self.assertEqual(req["headers"].get("authorization"), f"Bearer {FAKE_TOKEN}")
            self.assertNotIn("cookie", req["headers"])

            self.assertEqual(snap["schema_version"], 2)
            self.assertEqual(snap["protocol_version"], "2.0")
            self.assertEqual(snap["provider"], "opencode")
            self.assertEqual(snap["agent_label"], "OPENCODE")
            self.assertEqual(snap["source_id"], "opencode-main")
            self.assertEqual(snap["source"], "official")
            self.assertEqual(snap["raw_source"], "opencode_go.usage")
            self.assertEqual(snap["observed_at"], OBS)
            self.assertEqual(snap["expires_at"], "2026-12-24T12:55:52Z")
            self.assertEqual(snap["sequence"], 4)
            self.assertEqual(snap["state"], "normal")
            self.assertEqual(snap["master_window_id"], "five_hour")
            self.assertNotIn("demo", snap)
            self.assertNotIn("derived", snap)
            self.assertNotIn("evaluated_at", snap)

            self.assertEqual(len(snap["windows"]), 3)
            by_id = {w["id"]: w for w in snap["windows"]}
            self.assertEqual(
                sorted(by_id),
                ["extra_monthly", "five_hour", "seven_day"],
            )
            self.assertEqual(by_id["five_hour"]["role"], "primary")
            self.assertEqual(by_id["five_hour"]["label"], "5H")
            self.assertEqual(by_id["five_hour"]["minutes"], 300)
            self.assertEqual(by_id["five_hour"]["used_pct"], 38)
            self.assertEqual(by_id["five_hour"]["resets_at"], RESET_5H)
            self.assertEqual(by_id["five_hour"]["source"], "official")
            self.assertFalse(by_id["five_hour"]["blocked"])

            self.assertEqual(by_id["seven_day"]["role"], "weekly")
            self.assertEqual(by_id["seven_day"]["label"], "WK")
            self.assertEqual(by_id["seven_day"]["minutes"], 10080)
            self.assertEqual(by_id["seven_day"]["used_pct"], 30)
            self.assertEqual(by_id["seven_day"]["resets_at"], RESET_WK)
            self.assertFalse(by_id["seven_day"]["blocked"])

            self.assertEqual(by_id["extra_monthly"]["role"], "extra")
            self.assertEqual(by_id["extra_monthly"]["label"], "30D")
            self.assertEqual(by_id["extra_monthly"]["minutes"], 43200)
            self.assertEqual(by_id["extra_monthly"]["used_pct"], 24)
            self.assertEqual(by_id["extra_monthly"]["resets_at"], RESET_30D)
            self.assertFalse(by_id["extra_monthly"]["blocked"])

            _assert_schema(self, snap)
            self.assertEqual(_forbidden_keys(snap), [])
            dump = json.dumps(snap, ensure_ascii=False)
            _assert_no_secrets(self, dump)
            _assert_no_secrets(self, repr(snap))

            again = opencode_live.collect_opencode_official(
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
                sequence=4,
            )
            self.assertEqual(again["snapshot_id"], snap["snapshot_id"])

    def test_go_shape_epoch_ms_and_limited_blocked(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            auth = _write_auth(Path(tmp) / "auth.json")

            mock.set_response(body=_go_payload(rolling_pct=87, limited=True))
            snap = opencode_live.collect_opencode_official(
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
            )
            self.assertEqual(snap["provider"], "opencode")
            self.assertEqual(snap["source"], "official")
            self.assertEqual(snap["raw_source"], "opencode_go.usage")
            by_id = {w["id"]: w for w in snap["windows"]}
            self.assertTrue(by_id["five_hour"]["blocked"])
            self.assertEqual(by_id["five_hour"]["used_pct"], 87)  # raw used preserved
            self.assertEqual(by_id["five_hour"]["resets_at"], RESET_5H)
            self.assertEqual(by_id["seven_day"]["resets_at"], RESET_WK)
            self.assertEqual(by_id["extra_monthly"]["resets_at"], RESET_30D)
            self.assertEqual(snap["master_window_id"], "five_hour")
            self.assertEqual(snap["state"], "over")
            self.assertEqual(snap["pace"]["status"], "hold")
            self.assertIsNone(snap["pace"]["eta_minutes"])
            self.assertFalse(snap["pace"]["reliable"])
            _assert_schema(self, snap)
            _assert_no_secrets(self, json.dumps(snap, ensure_ascii=False))

            # Same local shape unblocked derives normal state.
            mock.set_response(body=_go_payload(rolling_pct=38, limited=False))
            snap_ok = opencode_live.collect_opencode_official(
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
            )
            by_id = {w["id"]: w for w in snap_ok["windows"]}
            self.assertFalse(by_id["five_hour"]["blocked"])
            self.assertEqual(snap_ok["state"], "normal")
            _assert_schema(self, snap_ok)

            # D12 status="rate-limited" blocks even below 100, preserving used.
            mock.set_response(body=_usage_payload(rolling_pct=60, rolling_status="rate-limited"))
            snap_blocked = opencode_live.collect_opencode_official(
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
            )
            by_id = {w["id"]: w for w in snap_blocked["windows"]}
            self.assertTrue(by_id["five_hour"]["blocked"])
            self.assertEqual(by_id["five_hour"]["used_pct"], 60)
            self.assertEqual(snap_blocked["master_window_id"], "five_hour")
            self.assertEqual(snap_blocked["state"], "over")
            self.assertIsNone(snap_blocked["pace"]["eta_minutes"])
            _assert_schema(self, snap_blocked)

    def test_reset_normalization_iso_epoch_seconds_and_ms(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            auth = _write_auth(Path(tmp) / "auth.json")
            payload = {
                "go": {
                    "rolling": {
                        "percent": 11,
                        "limited": False,
                        "resetsAt": _epoch(2026, 12, 24, 15, 31, 0),
                    },
                    "weekly": {
                        "percent": 22,
                        "limited": False,
                        "resetsAt": _epoch_ms(2026, 12, 27, 16, 0, 0),
                    },
                    "monthly": {
                        "percent": 33,
                        "limited": False,
                        "resetsAt": "2027-01-23T16:00:00+00:00",
                    },
                }
            }
            mock.set_response(body=payload)
            snap = opencode_live.collect_opencode_official(
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
            )
            by_id = {w["id"]: w for w in snap["windows"]}
            self.assertEqual(by_id["five_hour"]["resets_at"], RESET_5H)
            self.assertEqual(by_id["seven_day"]["resets_at"], RESET_WK)
            self.assertEqual(by_id["extra_monthly"]["resets_at"], RESET_30D)
            self.assertEqual(by_id["five_hour"]["used_pct"], 11)
            self.assertEqual(by_id["seven_day"]["used_pct"], 22)
            self.assertEqual(by_id["extra_monthly"]["used_pct"], 33)
            _assert_schema(self, snap)

    def test_missing_meter_or_field_errors_never_fabricate(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            auth = _write_auth(Path(tmp) / "auth.json")
            base = _usage_payload()
            missing_monthly = {
                "usage": {
                    "rolling": base["usage"]["rolling"],
                    "weekly": base["usage"]["weekly"],
                }
            }
            missing_reset = {
                "usage": {
                    "rolling": {"status": "ok", "percent": 30},
                    "weekly": base["usage"]["weekly"],
                    "monthly": base["usage"]["monthly"],
                }
            }
            missing_percent = {
                "usage": {
                    "rolling": {"status": "ok", "resetsAt": RESET_5H},
                    "weekly": base["usage"]["weekly"],
                    "monthly": base["usage"]["monthly"],
                }
            }
            status_error = {
                "usage": {
                    "rolling": {
                        "status": "error",
                        "percent": 30,
                        "resetsAt": RESET_5H,
                    },
                    "weekly": base["usage"]["weekly"],
                    "monthly": base["usage"]["monthly"],
                }
            }
            cases = [
                (missing_monthly, "missing_fields"),
                (missing_reset, "missing_fields"),
                (missing_percent, "missing_fields"),
                (status_error, "upstream_error"),
                ({"usage": {}}, "no_official_data"),
                ({"usage": None}, "no_official_data"),
                ({"go": {"rolling": {}}}, "missing_fields"),
                ({}, "no_official_data"),
            ]
            for payload, expected in cases:
                with self.subTest(expected=expected, payload=payload):
                    mock.set_response(body=payload)
                    with self.assertRaises(OpenCodeLiveError) as ctx:
                        opencode_live.collect_opencode_official(
                            auth_file=auth,
                            base_url=mock.base_url,
                            observed_at=OBS,
                        )
                    self.assertEqual(ctx.exception.code, expected)
                    self.assertIsNone(ctx.exception.__cause__)
                    _assert_no_secrets(self, str(ctx.exception))

    def test_http_error_statuses_and_no_redirect_follow(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            auth = _write_auth(Path(tmp) / "auth.json")
            cases = [
                (401, "unauthorized"),
                (403, "forbidden"),
                (420, "rate_limited"),
                (429, "rate_limited"),
                (500, "http_500"),
                (503, "http_503"),
            ]
            for status, expected in cases:
                with self.subTest(status=status):
                    mock.set_response(
                        status=status,
                        body={"error": "upstream-secret-body", "email": FAKE_EMAIL},
                    )
                    with self.assertRaises(OpenCodeLiveError) as ctx:
                        opencode_live.collect_opencode_official(
                            auth_file=auth,
                            base_url=mock.base_url,
                            observed_at=OBS,
                        )
                    self.assertEqual(ctx.exception.code, expected)
                    self.assertEqual(str(ctx.exception), expected)
                    self.assertIsNone(ctx.exception.__cause__)
                    _assert_no_secrets(self, repr(ctx.exception))

            # Redirects are refused (no credential forwarding to Location).
            mock.requests.clear()
            mock.set_response(
                status=302,
                body="",
                headers={"Location": mock.base_url + "/redirected-target"},
            )
            with self.assertRaises(OpenCodeLiveError) as ctx:
                opencode_live.collect_opencode_official(
                    auth_file=auth,
                    base_url=mock.base_url,
                    observed_at=OBS,
                )
            self.assertEqual(ctx.exception.code, "http_302")
            self.assertEqual(len(mock.requests), 1)
            self.assertEqual(mock.requests[0]["path"], "/inference/go/v1/usage")

    def test_timeout_invalid_json_and_non_object(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            auth = _write_auth(Path(tmp) / "auth.json")

            mock.set_response(body=_usage_payload(), delay=0.6)
            started = time.monotonic()
            with self.assertRaises(OpenCodeLiveError) as ctx:
                opencode_live.collect_opencode_official(
                    auth_file=auth,
                    base_url=mock.base_url,
                    timeout=0.15,
                )
            elapsed = time.monotonic() - started
            self.assertEqual(ctx.exception.code, "timeout")
            self.assertLess(elapsed, 2.0)

            mock.set_response(body="{not json")
            with self.assertRaises(OpenCodeLiveError) as ctx:
                opencode_live.collect_opencode_official(
                    auth_file=auth,
                    base_url=mock.base_url,
                    observed_at=OBS,
                )
            self.assertEqual(ctx.exception.code, "invalid_json")

            mock.set_response(body="[1, 2, 3]")
            with self.assertRaises(OpenCodeLiveError) as ctx:
                opencode_live.collect_opencode_official(
                    auth_file=auth,
                    base_url=mock.base_url,
                    observed_at=OBS,
                )
            self.assertEqual(ctx.exception.code, "invalid_payload")

    def test_error_envelopes_stats_and_prebuilt_snapshot_rejected(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            auth = _write_auth(Path(tmp) / "auth.json")
            fixture = json.loads(
                (MOCK_DIR / "snapshot_opencode_normal.json").read_text(
                    encoding="utf-8"
                )
            )
            cases = [
                ({"status": 401}, "unauthorized"),
                ({"status": 429}, "rate_limited"),
                ({"error": "rate limited"}, "rate_limited"),
                ({"ok": False}, "upstream_error"),
                (_stats_payload(), "local_estimate_only"),
                (fixture, "prebuilt_snapshot"),
            ]
            for payload, expected in cases:
                with self.subTest(expected=expected):
                    mock.set_response(body=payload)
                    with self.assertRaises(OpenCodeLiveError) as ctx:
                        opencode_live.collect_opencode_official(
                            auth_file=auth,
                            base_url=mock.base_url,
                            observed_at=OBS,
                        )
                    self.assertEqual(ctx.exception.code, expected)
                    _assert_no_secrets(self, repr(ctx.exception))

    def test_credential_sources_validation_and_header_safety(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            auth = _write_auth(root / "auth.json")
            mock.set_response(body=_usage_payload())

            # token_env override.
            snap = opencode_live.collect_opencode_official(
                token_env="TEST_OC_TOKEN",
                environ={"TEST_OC_TOKEN": FAKE_TOKEN},
                base_url=mock.base_url,
                observed_at=OBS,
            )
            self.assertEqual(snap["provider"], "opencode")
            self.assertEqual(
                mock.requests[-1]["headers"].get("authorization"),
                f"Bearer {FAKE_TOKEN}",
            )

            # cookie_env override sends Cookie and no Authorization.
            opencode_live.collect_opencode_official(
                cookie_env="TEST_OC_COOKIE",
                environ={"TEST_OC_COOKIE": FAKE_COOKIE},
                base_url=mock.base_url,
                observed_at=OBS,
            )
            last_headers = mock.requests[-1]["headers"]
            self.assertEqual(last_headers.get("cookie"), FAKE_COOKIE)
            self.assertNotIn("authorization", last_headers)

            # cookie_file raw and JSON object formats.
            cookie_raw = root / "cookie.txt"
            cookie_raw.write_text(FAKE_COOKIE + "\n", encoding="utf-8")
            opencode_live.collect_opencode_official(
                cookie_file=cookie_raw,
                base_url=mock.base_url,
                observed_at=OBS,
            )
            self.assertEqual(mock.requests[-1]["headers"].get("cookie"), FAKE_COOKIE)
            self.assertNotIn("authorization", mock.requests[-1]["headers"])

            cookie_json = root / "cookie.json"
            cookie_json.write_text(
                json.dumps({"cookie": "Cookie: " + FAKE_COOKIE}),
                encoding="utf-8",
            )
            opencode_live.collect_opencode_official(
                cookie_file=cookie_json,
                base_url=mock.base_url,
                observed_at=OBS,
            )
            self.assertEqual(mock.requests[-1]["headers"].get("cookie"), FAKE_COOKIE)

            # Auth-file failures use fixed codes and never echo content.
            bad_json = root / "bad_auth.json"
            bad_json.write_text("{" + FAKE_TOKEN, encoding="utf-8")
            with self.assertRaises(OpenCodeLiveError) as ctx:
                opencode_live.collect_opencode_official(
                    auth_file=bad_json, base_url=mock.base_url, observed_at=OBS
                )
            self.assertEqual(ctx.exception.code, "invalid_auth_file")
            _assert_no_secrets(self, repr(ctx.exception))

            missing_key = root / "no_key_auth.json"
            missing_key.write_text(json.dumps({"opencode-go": {"type": "api"}}), encoding="utf-8")
            with self.assertRaises(OpenCodeLiveError) as ctx:
                opencode_live.collect_opencode_official(
                    auth_file=missing_key, base_url=mock.base_url, observed_at=OBS
                )
            self.assertEqual(ctx.exception.code, "missing_credentials")

            with self.assertRaises(OpenCodeLiveError) as ctx:
                opencode_live.collect_opencode_official(
                    auth_file=root / "does-not-exist.json",
                    base_url=mock.base_url,
                    observed_at=OBS,
                )
            self.assertEqual(ctx.exception.code, "missing_credentials")

            newline_token = root / "newline_auth.json"
            _write_auth(newline_token, token=FAKE_TOKEN + "\nX-Injected: 1")
            with self.assertRaises(OpenCodeLiveError) as ctx:
                opencode_live.collect_opencode_official(
                    auth_file=newline_token, base_url=mock.base_url, observed_at=OBS
                )
            self.assertEqual(ctx.exception.code, "invalid_credentials")

            with self.assertRaises(OpenCodeLiveError) as ctx:
                opencode_live.collect_opencode_official(
                    token_env="TEST_OC_UNSET_TOKEN",
                    environ={},
                    base_url=mock.base_url,
                    observed_at=OBS,
                )
            self.assertEqual(ctx.exception.code, "missing_credentials")

            # No explicit credentials resolves default file/env; simulate via empty env
            # and a non-existent auth path only when home is patched below.
            # (Covered by CLI tests with explicit unset token env.)

    def test_endpoint_url_validation_and_variants(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            auth = _write_auth(Path(tmp) / "auth.json")
            mock.set_response(body=_usage_payload())

            # Custom full path through --base-url is preserved as-is.
            custom_url = mock.base_url + "/api/experimental/usage/limits"
            opencode_live.collect_opencode_official(
                auth_file=auth,
                base_url=custom_url,
                observed_at=OBS,
            )
            self.assertEqual(mock.requests[-1]["path"], "/api/experimental/usage/limits")

            # --endpoint full URL works too.
            opencode_live.collect_opencode_official(
                auth_file=auth,
                endpoint=mock.endpoint,
                observed_at=OBS,
            )
            self.assertEqual(mock.requests[-1]["path"], "/inference/go/v1/usage")

            invalid_endpoints = [
                ("file:///etc/passwd", "invalid_endpoint"),
                ("ftp://127.0.0.1/usage", "invalid_endpoint"),
                ("not a url", "invalid_endpoint"),
                ("http://example.com", "insecure_endpoint"),
                ("http://user:pass@127.0.0.1:1/usage", "invalid_endpoint"),
            ]
            for url, expected in invalid_endpoints:
                with self.subTest(url=url):
                    with self.assertRaises(OpenCodeLiveError) as ctx:
                        opencode_live.collect_opencode_official(
                            auth_file=auth,
                            base_url=url,
                            observed_at=OBS,
                        )
                    self.assertEqual(ctx.exception.code, expected)
                    self.assertNotIn("pass", str(ctx.exception))

            for timeout in (0, -1, float("nan"), float("inf"), True, "3"):
                with self.subTest(timeout=timeout):
                    with self.assertRaises(OpenCodeLiveError) as ctx:
                        opencode_live.collect_opencode_official(
                            auth_file=auth,
                            base_url=mock.base_url,
                            timeout=timeout,
                        )
                    self.assertEqual(ctx.exception.code, "invalid_timeout")

    def test_local_estimate_is_isolated_from_official(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stats = root / live.OPENCODE_STATS_FILENAME
            stats.write_text(
                json.dumps(_stats_payload()), encoding="utf-8"
            )
            est = opencode_live.collect_local_estimate(input_dir=root)
            self.assertEqual(est["provider"], "opencode")
            self.assertEqual(est["source"], "local_estimate")
            self.assertEqual(est["raw_source"], "opencode_stats.local_estimate")
            self.assertEqual(est["observed_at"], OBS)
            self.assertTrue(est["estimate_only"])
            self.assertFalse(est["l1_eligible"])
            self.assertFalse(est["quota_eligible"])
            self.assertEqual(
                est["ledger"],
                {
                    "tokens": 612000,
                    "cost_usd_est": 1.86,
                    "estimated": True,
                    "period": "session",
                },
            )
            self.assertNotIn("windows", est)
            self.assertNotIn("master_window_id", est)
            dump = json.dumps(est, ensure_ascii=False)
            _assert_no_secrets(self, dump)
            for forbidden in ("used_pct", "resets_at", "left_pct", "remaining"):
                self.assertNotIn(forbidden, dump.lower())

            est_stdin = opencode_live.collect_local_estimate(
                stdin_text=json.dumps(_stats_payload())
            )
            self.assertEqual(est_stdin["ledger"]["tokens"], 612000)

            with self.assertRaises(OpenCodeLiveError) as ctx:
                opencode_live.collect_local_estimate(input_dir=root / "missing")
            self.assertEqual(ctx.exception.code, "input_missing")

            bad = root / "bad_stats.json"
            bad.write_text("{" + FAKE_TOKEN, encoding="utf-8")
            with self.assertRaises(OpenCodeLiveError) as ctx:
                opencode_live.collect_local_estimate(stats_path=bad)
            self.assertEqual(ctx.exception.code, "invalid_json")
            _assert_no_secrets(self, repr(ctx.exception))

    def test_collect_to_out_dir_sequence_failure_and_sample(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            auth = _write_auth(root / "auth.json")
            mock.set_response(body=_usage_payload())

            ok, snap = opencode_live.collect_to_out_dir(
                out,
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
            )
            self.assertTrue(ok)
            assert isinstance(snap, dict)
            self.assertEqual(snap["sequence"], 1)
            path = out / "snapshot_opencode.json"
            self.assertTrue(path.is_file())
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["sequence"], 1)
            self.assertEqual(data["provider"], "opencode")
            self.assertEqual(data["source"], "official")
            _assert_schema(self, data)
            _assert_no_secrets(self, path.read_text(encoding="utf-8"))

            ok2, snap2 = opencode_live.collect_to_out_dir(
                out,
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
            )
            self.assertTrue(ok2)
            assert isinstance(snap2, dict)
            self.assertEqual(snap2["sequence"], 2)
            self.assertEqual(snap2["snapshot_id"], snap["snapshot_id"])
            before = path.read_bytes()

            # Failure (401) returns fixed code and leaves existing snapshot untouched.
            mock.set_response(
                status=401,
                body={"error": "upstream-secret-body", "api_key": FAKE_TOKEN},
            )
            ok3, err3 = opencode_live.collect_to_out_dir(
                out,
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
            )
            self.assertFalse(ok3)
            self.assertEqual(err3, "unauthorized")
            self.assertIs(type(err3), str)
            _assert_no_secrets(self, str(err3))
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(
                sorted(p.name for p in out.iterdir()), ["snapshot_opencode.json"]
            )

            # Failure with missing credentials does not create a fresh snapshot.
            fresh = root / "fresh"
            ok_missing, err_missing = opencode_live.collect_to_out_dir(
                fresh,
                token_env="TEST_OC_UNSET_TOKEN",
                environ={},
                base_url=mock.base_url,
            )
            self.assertFalse(ok_missing)
            self.assertEqual(err_missing, "missing_credentials")
            self.assertFalse((fresh / "snapshot_opencode.json").exists())

            # Stats response is rejected and writes nothing.
            mock.set_response(body=_stats_payload())
            stats_out = root / "stats_out"
            ok_stats, err_stats = opencode_live.collect_to_out_dir(
                stats_out,
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
            )
            self.assertFalse(ok_stats)
            self.assertEqual(err_stats, "local_estimate_only")
            self.assertFalse((stats_out / "snapshot_opencode.json").exists())

            # Unknown option -> fixed invalid_options, not a sensitive exception.
            mock.set_response(body=_usage_payload())
            ok_ind, err_ind = opencode_live.collect_to_out_dir(
                root / "ind",
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
                unexpected_build_option=1,
            )
            self.assertFalse(ok_ind)
            self.assertEqual(err_ind, "invalid_options")
            self.assertFalse((root / "ind" / "snapshot_opencode.json").exists())

            # Explicit sample is demo-marked, needs no creds/network.
            sample_out = root / "sample"
            ok_sample, sample_snap = opencode_live.collect_to_out_dir(
                sample_out, sample=True
            )
            self.assertTrue(ok_sample)
            assert isinstance(sample_snap, dict)
            self.assertIs(sample_snap["demo"], True)
            self.assertEqual(sample_snap["source"], "demo")
            self.assertEqual(sample_snap["state"], "demo")
            self.assertEqual(sample_snap["raw_source"], "host_demo_fixture")
            self.assertEqual(sample_snap["provider"], "opencode")
            self.assertEqual(len(sample_snap["windows"]), 3)
            self.assertTrue(
                all(w["source"] == "demo" for w in sample_snap["windows"])
            )
            self.assertTrue(daemon._is_fixture(sample_snap))
            _assert_schema(self, sample_snap)
            sample_path = sample_out / "snapshot_opencode.json"
            self.assertTrue(sample_path.is_file())
            _assert_no_secrets(self, sample_path.read_text(encoding="utf-8"))

            ok_sample2, sample_snap2 = opencode_live.collect_to_out_dir(
                sample_out, sample=True
            )
            self.assertTrue(ok_sample2)
            assert isinstance(sample_snap2, dict)
            self.assertEqual(
                sample_snap2["sequence"], sample_snap["sequence"] + 1
            )

            # Output path blocked by a regular file -> write_failed (no crash).
            blocker = root / "blocker"
            blocker.write_text("x", encoding="utf-8")
            mock.set_response(body=_usage_payload())
            ok_write, err_write = opencode_live.collect_to_out_dir(
                blocker,
                auth_file=auth,
                base_url=mock.base_url,
                observed_at=OBS,
            )
            self.assertFalse(ok_write)
            self.assertEqual(err_write, "write_failed")
            self.assertEqual(blocker.read_text(encoding="utf-8"), "x")

    def test_collect_to_out_dir_local_usage_endpoint(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            password = "local-test-password-0123456789"
            state = root / "opencode_service.json"
            state.write_text(
                json.dumps({"url": mock.base_url, "password": password}),
                encoding="utf-8",
            )
            env = {
                opencode_live._LOCAL_USAGE_ENV: "1",
                opencode_live._LOCAL_STATE_ENV: str(state),
            }
            mock.set_response(body=_go_payload(rolling_pct=41))

            ok, snap = opencode_live.collect_to_out_dir(
                out, observed_at=OBS, timeout=5.0, environ=env
            )
            self.assertTrue(ok)
            assert isinstance(snap, dict)
            self.assertEqual(snap["provider"], "opencode")
            self.assertEqual(snap["source"], "official")
            self.assertEqual(snap["sequence"], 1)
            by_id = {w["id"]: w for w in snap["windows"]}
            self.assertEqual(by_id["five_hour"]["used_pct"], 41)
            _assert_schema(self, snap)

            req = mock.requests[-1]
            self.assertEqual(req["path"], "/api/experimental/usage/limits")
            token = base64.b64encode(
                f"opencode:{password}".encode("utf-8")
            ).decode("ascii")
            self.assertEqual(req["headers"].get("authorization"), "Basic " + token)
            path = out / "snapshot_opencode.json"
            for secret in (password, token, f"opencode:{password}"):
                self.assertNotIn(secret, json.dumps(snap, ensure_ascii=False))
                self.assertNotIn(secret, path.read_text(encoding="utf-8"))

            ok2, snap2 = opencode_live.collect_to_out_dir(
                out, observed_at=OBS, timeout=5.0, environ=env
            )
            self.assertTrue(ok2)
            assert isinstance(snap2, dict)
            self.assertEqual(snap2["sequence"], 2)
            self.assertEqual(len(mock.requests), 2)

    def test_local_usage_target_guardrails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def write_state(url: str, password: str = "pw") -> Path:
                path = root / "state.json"
                path.write_text(
                    json.dumps({"url": url, "password": password}),
                    encoding="utf-8",
                )
                return path

            state = write_state("http://127.0.0.1:4096")
            for flag in ("", "0", "off", "no"):
                self.assertIsNone(
                    opencode_live._local_usage_target(
                        {
                            opencode_live._LOCAL_USAGE_ENV: flag,
                            opencode_live._LOCAL_STATE_ENV: str(state),
                        }
                    ),
                    flag,
                )
            target = opencode_live._local_usage_target(
                {
                    opencode_live._LOCAL_USAGE_ENV: "1",
                    opencode_live._LOCAL_STATE_ENV: str(state),
                }
            )
            self.assertIsNotNone(target)
            assert target is not None
            self.assertEqual(
                target[0], "http://127.0.0.1:4096/api/experimental/usage/limits"
            )
            self.assertTrue(target[1].startswith("Basic "))
            for url in (
                "https://127.0.0.1:4096",
                "http://192.168.1.5:4096",
                "http://user:pw@127.0.0.1:4096",
                "http://127.0.0.1",
                "http://127.0.0.1:0",
            ):
                bad = write_state(url)
                self.assertIsNone(
                    opencode_live._local_usage_target(
                        {
                            opencode_live._LOCAL_USAGE_ENV: "1",
                            opencode_live._LOCAL_STATE_ENV: str(bad),
                        }
                    ),
                    url,
                )
            empty_pw = write_state("http://127.0.0.1:4096", password="")
            self.assertIsNone(
                opencode_live._local_usage_target(
                    {
                        opencode_live._LOCAL_USAGE_ENV: "1",
                        opencode_live._LOCAL_STATE_ENV: str(empty_pw),
                    }
                )
            )
            self.assertIsNone(
                opencode_live._local_usage_target(
                    {
                        opencode_live._LOCAL_USAGE_ENV: "1",
                        opencode_live._LOCAL_STATE_ENV: str(root / "missing.json"),
                    }
                )
            )

    def test_local_usage_failure_falls_back_within_timeout_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            state = root / "state.json"
            state.write_text(
                json.dumps({"url": "http://127.0.0.1:9", "password": "pw"}),
                encoding="utf-8",
            )
            env = {
                opencode_live._LOCAL_USAGE_ENV: "1",
                opencode_live._LOCAL_STATE_ENV: str(state),
            }
            calls = []

            def fake_get(url, *, token, cookie, timeout, authorization=None, direct=False):
                calls.append(
                    {
                        "url": url,
                        "timeout": timeout,
                        "direct": direct,
                        "authorization": authorization,
                    }
                )
                raise OpenCodeLiveError("network_error")

            remote_snapshot = opencode_live.collect_opencode_sample()
            with mock.patch.object(
                opencode_live, "_http_get_json", side_effect=fake_get
            ), mock.patch.object(
                opencode_live,
                "collect_opencode_official",
                return_value=remote_snapshot,
            ) as remote:
                ok, snap = opencode_live.collect_to_out_dir(
                    out, observed_at=OBS, timeout=3.0, environ=env
                )
            self.assertTrue(ok)
            self.assertEqual(snap, remote_snapshot)
            self.assertEqual(len(calls), 1)
            self.assertEqual(calls[0]["url"], "http://127.0.0.1:9/api/experimental/usage/limits")
            self.assertEqual(calls[0]["timeout"], 2.0)
            self.assertTrue(calls[0]["direct"])
            self.assertTrue(calls[0]["authorization"].startswith("Basic "))
            remote.assert_called_once()
            remote_timeout = remote.call_args.kwargs["timeout"]
            self.assertGreater(remote_timeout, 0.0)
            self.assertLessEqual(remote_timeout, 3.0)

    def test_local_usage_exhausted_budget_returns_local_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / "state.json"
            state.write_text(
                json.dumps({"url": "http://127.0.0.1:9", "password": "pw"}),
                encoding="utf-8",
            )
            env = {
                opencode_live._LOCAL_USAGE_ENV: "1",
                opencode_live._LOCAL_STATE_ENV: str(state),
            }
            with mock.patch.object(
                opencode_live,
                "_http_get_json",
                side_effect=OpenCodeLiveError("timeout"),
            ), mock.patch.object(
                opencode_live, "collect_opencode_official"
            ) as remote:
                ok, err = opencode_live.collect_to_out_dir(
                    root / "out", observed_at=OBS, timeout=0.01, environ=env
                )
            self.assertFalse(ok)
            self.assertEqual(err, "timeout")
            remote.assert_not_called()

    def test_local_usage_invalid_timeout_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / "state.json"
            state.write_text(
                json.dumps({"url": "http://127.0.0.1:4096", "password": "pw"}),
                encoding="utf-8",
            )
            env = {
                opencode_live._LOCAL_USAGE_ENV: "1",
                opencode_live._LOCAL_STATE_ENV: str(state),
            }
            for bad in (0, -1, True, "3", float("nan"), float("inf")):
                with self.subTest(timeout=bad):
                    with mock.patch.object(
                        opencode_live, "_http_get_json"
                    ) as fetch:
                        ok, err = opencode_live.collect_to_out_dir(
                            root / "out",
                            observed_at=OBS,
                            timeout=bad,
                            environ=env,
                        )
                    self.assertFalse(ok)
                    self.assertEqual(err, "invalid_timeout")
                    fetch.assert_not_called()

    def test_lazy_package_exports(self) -> None:
        import av_bridge

        for name in (
            "OpenCodeLiveError",
            "collect_opencode_official",
            "collect_opencode_sample",
            "collect_local_estimate",
            "collect_to_out_dir",
        ):
            self.assertIn(name, av_bridge.__all__)
            if name == "OpenCodeLiveError":
                self.assertIs(getattr(av_bridge, name), OpenCodeLiveError)
            else:
                self.assertTrue(callable(getattr(av_bridge, name)))


class CliOpenCodeLiveTests(unittest.TestCase):
    def _run_cli(
        self,
        *args: str,
        env_extra: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(BRIDGE_DIR) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [sys.executable, "-m", "av_bridge.opencode_live", *args],
            cwd=str(BRIDGE_DIR),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
            check=False,
        )

    def test_cli_success_json_sequence_and_no_secret_leak(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            auth = _write_auth(root / "auth.json")
            mock.set_response(body=_usage_payload())

            proc = self._run_cli(
                "--out",
                str(out),
                "--auth-file",
                str(auth),
                "--base-url",
                mock.base_url,
                "--json",
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            payload = json.loads(proc.stdout.strip())
            self.assertEqual(
                payload,
                {
                    "ok": True,
                    "file": "snapshot_opencode.json",
                    "provider": "opencode",
                    "state": "normal",
                    "sequence": 1,
                    "sample": False,
                },
            )
            self.assertEqual(proc.stderr, "")
            _assert_no_secrets(self, proc.stdout)
            _assert_no_secrets(self, proc.stderr)
            self.assertEqual(
                mock.requests[-1]["headers"].get("authorization"),
                f"Bearer {FAKE_TOKEN}",
            )
            path = out / "snapshot_opencode.json"
            text = path.read_text(encoding="utf-8")
            data = json.loads(text)
            self.assertEqual(data["provider"], "opencode")
            self.assertEqual(data["source"], "official")
            self.assertEqual(data["raw_source"], "opencode_go.usage")
            self.assertEqual(data["sequence"], 1)
            self.assertEqual(data["state"], "normal")
            _assert_schema(self, data)
            self.assertEqual(_forbidden_keys(data), [])
            _assert_no_secrets(self, text)

            # Second run increments sequence on the same output file.
            proc2 = self._run_cli(
                "--out",
                str(out),
                "--auth-file",
                str(auth),
                "--base-url",
                mock.base_url,
                "--json",
            )
            self.assertEqual(proc2.returncode, 0, msg=proc2.stderr)
            payload2 = json.loads(proc2.stdout.strip())
            self.assertEqual(payload2["sequence"], 2)
            data2 = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data2["sequence"], 2)
            _assert_schema(self, data2)
            _assert_no_secrets(self, proc2.stdout)
            _assert_no_secrets(self, proc2.stderr)

            # Non-JSON success output is fixed and secret-free.
            proc3 = self._run_cli(
                "--out",
                str(out),
                "--auth-file",
                str(auth),
                "--base-url",
                mock.base_url,
            )
            self.assertEqual(proc3.returncode, 0, msg=proc3.stderr)
            self.assertIn("wrote snapshot_opencode.json", proc3.stdout)
            self.assertIn("state=normal", proc3.stdout)
            self.assertNotIn("fixture=demo", proc3.stdout)
            _assert_no_secrets(self, proc3.stdout)
            _assert_no_secrets(self, proc3.stderr)

    def test_cli_failure_codes_no_snapshot_and_preserve_existing(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out"
            auth = _write_auth(root / "auth.json")

            # 401 without --json: fixed code only, no file, body/token not echoed.
            mock.set_response(
                status=401,
                body={"error": "upstream-secret-body", "api_key": FAKE_TOKEN},
            )
            proc = self._run_cli(
                "--out",
                str(out),
                "--auth-file",
                str(auth),
                "--base-url",
                mock.base_url,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(proc.stdout, "")
            self.assertIn("unauthorized", proc.stderr)
            self.assertNotIn("upstream-secret-body", proc.stderr)
            _assert_no_secrets(self, proc.stdout)
            _assert_no_secrets(self, proc.stderr)
            self.assertFalse((out / "snapshot_opencode.json").exists())

            # 401 with --json: JSON fixed error + stderr code.
            proc_json = self._run_cli(
                "--out",
                str(out),
                "--auth-file",
                str(auth),
                "--base-url",
                mock.base_url,
                "--json",
            )
            self.assertNotEqual(proc_json.returncode, 0)
            self.assertEqual(
                json.loads(proc_json.stdout.strip()),
                {"ok": False, "error": "unauthorized"},
            )
            self.assertIn("unauthorized", proc_json.stderr)
            _assert_no_secrets(self, proc_json.stdout)
            _assert_no_secrets(self, proc_json.stderr)
            self.assertFalse((out / "snapshot_opencode.json").exists())

            # Other failure codes via CLI.
            for status, expected in ((403, "forbidden"), (429, "rate_limited"), (500, "http_500")):
                with self.subTest(status=status):
                    mock.set_response(status=status, body="upstream-secret-body")
                    sub_out = root / f"out_{status}"
                    proc_err = self._run_cli(
                        "--out",
                        str(sub_out),
                        "--auth-file",
                        str(auth),
                        "--base-url",
                        mock.base_url,
                        "--json",
                    )
                    self.assertNotEqual(proc_err.returncode, 0)
                    self.assertEqual(
                        json.loads(proc_err.stdout.strip()),
                        {"ok": False, "error": expected},
                    )
                    self.assertIn(expected, proc_err.stderr)
                    _assert_no_secrets(self, proc_err.stdout)
                    _assert_no_secrets(self, proc_err.stderr)
                    self.assertFalse(
                        (sub_out / "snapshot_opencode.json").exists()
                    )

            # Timeout and invalid JSON via CLI.
            mock.set_response(body=_usage_payload(), delay=0.5)
            proc_timeout = self._run_cli(
                "--out",
                str(root / "out_timeout"),
                "--auth-file",
                str(auth),
                "--base-url",
                mock.base_url,
                "--timeout",
                "0.1",
                "--json",
            )
            self.assertNotEqual(proc_timeout.returncode, 0)
            self.assertEqual(
                json.loads(proc_timeout.stdout.strip())["error"], "timeout"
            )
            self.assertFalse(
                (root / "out_timeout" / "snapshot_opencode.json").exists()
            )

            mock.set_response(body="{broken json", delay=0.0)
            proc_bad = self._run_cli(
                "--out",
                str(root / "out_bad_json"),
                "--auth-file",
                str(auth),
                "--base-url",
                mock.base_url,
                "--json",
            )
            self.assertNotEqual(proc_bad.returncode, 0)
            self.assertEqual(
                json.loads(proc_bad.stdout.strip())["error"], "invalid_json"
            )

            # Missing credentials via explicit unset env var.
            proc_missing = self._run_cli(
                "--out",
                str(root / "out_missing"),
                "--token-env",
                "TEST_OC_CLI_UNSET_TOKEN",
                "--base-url",
                mock.base_url,
                "--json",
            )
            self.assertNotEqual(proc_missing.returncode, 0)
            self.assertEqual(
                json.loads(proc_missing.stdout.strip()),
                {"ok": False, "error": "missing_credentials"},
            )
            self.assertFalse(
                (root / "out_missing" / "snapshot_opencode.json").exists()
            )

            # Existing valid snapshot is preserved when a later run fails.
            mock.set_response(body=_usage_payload())
            proc_ok = self._run_cli(
                "--out",
                str(out),
                "--auth-file",
                str(auth),
                "--base-url",
                mock.base_url,
            )
            self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stderr)
            before = (out / "snapshot_opencode.json").read_bytes()
            mock.set_response(status=403, body="upstream-secret-body")
            proc_fail = self._run_cli(
                "--out",
                str(out),
                "--auth-file",
                str(auth),
                "--base-url",
                mock.base_url,
            )
            self.assertNotEqual(proc_fail.returncode, 0)
            self.assertIn("forbidden", proc_fail.stderr)
            self.assertEqual((out / "snapshot_opencode.json").read_bytes(), before)
            _assert_no_secrets(self, proc_fail.stdout)
            _assert_no_secrets(self, proc_fail.stderr)

    def test_cli_sample_demo_marked_no_network_no_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "sample"
            proc = self._run_cli(
                "--out",
                str(out),
                "--sample",
                "--json",
                "--token-env",
                "TEST_OC_CLI_UNSET_TOKEN",
            )
            # --sample ignores credentials/network entirely.
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            payload = json.loads(proc.stdout.strip())
            self.assertEqual(payload["ok"], True)
            self.assertEqual(payload["sample"], True)
            self.assertEqual(payload["provider"], "opencode")
            self.assertEqual(payload["state"], "demo")
            self.assertEqual(payload["file"], "snapshot_opencode.json")
            path = out / "snapshot_opencode.json"
            text = path.read_text(encoding="utf-8")
            data = json.loads(text)
            self.assertIs(data["demo"], True)
            self.assertEqual(data["source"], "demo")
            self.assertEqual(data["state"], "demo")
            self.assertEqual(data["raw_source"], "host_demo_fixture")
            self.assertEqual(data["provider"], "opencode")
            self.assertTrue(data["isolated_cache_key"])
            self.assertEqual(data["alerts"], {"enabled": False, "reason": "demo"})
            self.assertEqual(len(data["windows"]), 3)
            self.assertTrue(all(w["source"] == "demo" for w in data["windows"]))
            self.assertIn("evaluated_at", data)
            self.assertIn("derived", data)
            self.assertTrue(daemon._is_fixture(data))
            _assert_schema(self, data)
            self.assertEqual(_forbidden_keys(data), [])
            _assert_no_secrets(self, proc.stdout)
            _assert_no_secrets(self, proc.stderr)
            _assert_no_secrets(self, text)

            # Non-JSON sample output is fixture-marked and sequence increments.
            proc2 = self._run_cli("--out", str(out), "--sample")
            self.assertEqual(proc2.returncode, 0, msg=proc2.stderr)
            self.assertIn("fixture=demo", proc2.stdout)
            data2 = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data2["sequence"], data["sequence"] + 1)
            self.assertIs(data2["demo"], True)

    def test_cli_cookie_auth_endpoint_and_invalid_endpoint(self) -> None:
        with _MockEndpoint() as mock, tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mock.set_response(body=_usage_payload())

            # cookie-env + custom endpoint path, no Authorization header.
            out_cookie = root / "cookie_out"
            proc = self._run_cli(
                "--out",
                str(out_cookie),
                "--base-url",
                mock.base_url + "/api/experimental/usage/limits",
                "--cookie-env",
                "TEST_OC_CLI_COOKIE",
                "--json",
                env_extra={"TEST_OC_CLI_COOKIE": FAKE_COOKIE},
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertEqual(mock.requests[-1]["path"], "/api/experimental/usage/limits")
            self.assertEqual(mock.requests[-1]["headers"].get("cookie"), FAKE_COOKIE)
            self.assertNotIn("authorization", mock.requests[-1]["headers"])
            self.assertEqual(json.loads(proc.stdout.strip())["ok"], True)
            _assert_no_secrets(self, proc.stdout)
            _assert_no_secrets(self, proc.stderr)
            _assert_no_secrets(
                self, (out_cookie / "snapshot_opencode.json").read_text(encoding="utf-8")
            )

            # --endpoint with --token-env.
            out_token = root / "token_out"
            proc_token = self._run_cli(
                "--out",
                str(out_token),
                "--endpoint",
                mock.base_url + "/custom/usage",
                "--token-env",
                "TEST_OC_CLI_TOKEN",
                "--json",
                env_extra={"TEST_OC_CLI_TOKEN": FAKE_TOKEN},
            )
            self.assertEqual(proc_token.returncode, 0, msg=proc_token.stderr)
            self.assertEqual(mock.requests[-1]["path"], "/custom/usage")
            self.assertEqual(
                mock.requests[-1]["headers"].get("authorization"),
                f"Bearer {FAKE_TOKEN}",
            )
            _assert_no_secrets(self, proc_token.stdout)
            _assert_no_secrets(self, proc_token.stderr)

            # Insecure non-loopback HTTP endpoint is refused, no file written.
            out_insecure = root / "insecure_out"
            proc_insecure = self._run_cli(
                "--out",
                str(out_insecure),
                "--token-env",
                "TEST_OC_CLI_TOKEN",
                "--base-url",
                "http://example.com",
                "--json",
                env_extra={"TEST_OC_CLI_TOKEN": FAKE_TOKEN},
            )
            self.assertNotEqual(proc_insecure.returncode, 0)
            self.assertEqual(
                json.loads(proc_insecure.stdout.strip()),
                {"ok": False, "error": "insecure_endpoint"},
            )
            self.assertIn("insecure_endpoint", proc_insecure.stderr)
            _assert_no_secrets(self, proc_insecure.stdout)
            _assert_no_secrets(self, proc_insecure.stderr)
            self.assertFalse(
                (out_insecure / "snapshot_opencode.json").exists()
            )


if __name__ == "__main__":
    unittest.main()
