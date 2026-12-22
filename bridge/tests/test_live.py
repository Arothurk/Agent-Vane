"""Unit tests for Token Dial Host Bridge live read-only collectors.

Run from the bridge directory:
    python -m unittest discover -s tests

All tests are self-contained, use temporary input/output directories, and never
touch the network, device, credentials, or the real bridge/out directory.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

BRIDGE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BRIDGE_DIR.parent
MOCK_DIR = REPO_ROOT / "mock"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from av_bridge import adapters, daemon, live, snapshot  # noqa: E402
from av_bridge.adapters import AdapterError  # noqa: E402
from av_bridge.live import LiveError  # noqa: E402

try:  # optional dependency, same convention as test_adapters.py
    import jsonschema  # noqa: F401

    HAVE_JSONSCHEMA = True
except ImportError:  # pragma: no cover
    HAVE_JSONSCHEMA = False


OBS = "2026-12-24T12:25:52Z"
RESET_5H = "2026-12-24T14:40:00Z"
RESET_CODEX_5H = "2026-12-24T15:38:00Z"
RESET_5H_OC = "2026-12-24T15:31:00Z"
RESET_WK = "2026-12-27T16:00:00Z"
RESET_30D = "2027-01-23T16:00:00Z"

SECRETS = (
    "sk-live-secret-do-not-leak",
    "Bearer secret-token-value",
    "private prompt text",
    "user@example.com",
    "secret-session-id",
    "/home/private/transcript.jsonl",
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


def _claude_payload(used_5h: int = 36, used_wk: int = 59) -> dict:
    return {
        "observed_at": OBS,
        "hook_event_name": "Status",
        "session_id": "secret-session-id",
        "transcript_path": "/home/private/transcript.jsonl",
        "api_key": "sk-live-secret-do-not-leak",
        "authorization": "Bearer secret-token-value",
        "email": "user@example.com",
        "prompt": "private prompt text",
        "rate_limits": {
            "five_hour": {
                "used_percentage": used_5h,
                "resets_at": _epoch(2026, 12, 24, 14, 40, 0),
            },
            "seven_day": {
                "used_percentage": used_wk,
                "resets_at": _epoch(2026, 12, 27, 16, 0, 0),
            },
        },
    }


def _codex_event(
    timestamp: str,
    *,
    primary_used: float = 48,
    secondary_used: float = 33,
    include_secrets: bool = False,
) -> dict:
    event = {
        "timestamp": timestamp,
        "type": "event_msg",
        "payload": {
            "type": "token_count",
            "rate_limits": {
                "primary": {
                    "used_percent": primary_used,
                    "window_minutes": 300,
                    "resets_at": _epoch(2026, 12, 24, 15, 38, 0),
                },
                "secondary": {
                    "used_percent": secondary_used,
                    "window_minutes": 10080,
                    "resets_at": _epoch(2026, 12, 27, 16, 0, 0),
                },
            },
        },
    }
    if include_secrets:
        event["api_key"] = "sk-live-secret-do-not-leak"
        event["email"] = "user@example.com"
        event["payload"]["message"] = "private prompt text"
    return event


def _opencode_usage_payload() -> dict:
    return {
        "observed_at": OBS,
        "api_key": "sk-live-secret-do-not-leak",
        "authorization": "Bearer secret-token-value",
        "email": "user@example.com",
        "usage": {
            "rolling": {
                "status": "ok",
                "percent": 30,
                "resetsAt": RESET_5H_OC,
            },
            "weekly": {
                "status": "ok",
                "percent": 20,
                "resetsAt": RESET_WK,
            },
            "monthly": {
                "status": "ok",
                "percent": 10,
                "resetsAt": RESET_30D,
            },
        },
    }


def _opencode_go_payload() -> dict:
    return {
        "go": {
            "rolling": {
                "percent": 38,
                "limited": False,
                "resetsAt": _epoch(2026, 12, 24, 15, 31, 0) * 1000,
            },
            "weekly": {
                "percent": 30,
                "limited": False,
                "resetsAt": _epoch(2026, 12, 27, 16, 0, 0) * 1000,
            },
            "monthly": {
                "percent": 24,
                "limited": False,
                "resetsAt": _epoch(2027, 1, 23, 16, 0, 0) * 1000,
            },
        }
    }


def _stats_payload() -> dict:
    return {
        "tokens": 612000,
        "cost": 1.86,
        "sessions": 12,
        "api_key": "sk-live-secret-do-not-leak",
        "email": "user@example.com",
        "observed_at": OBS,
    }


class LiveCollectorTests(unittest.TestCase):
    def test_claude_live_file_and_stdin(self) -> None:
        payload = _claude_payload()
        with tempfile.TemporaryDirectory() as tmp:
            inputs = Path(tmp)
            path = inputs / live.INPUT_FILENAMES["claude"]
            path.write_text(json.dumps(payload), encoding="utf-8")
            snap = live.collect_live_snapshot("claude", input_dir=inputs)
            self.assertIsNotNone(snap)
            assert snap is not None
            self.assertEqual(snap["provider"], "claude_code")
            self.assertEqual(snap["agent_label"], "CLAUDE CODE")
            self.assertEqual(snap["source"], "official")
            self.assertEqual(snap["raw_source"], "claude_statusline.rate_limits")
            self.assertEqual(snap["state"], "normal")
            self.assertEqual(snap["observed_at"], OBS)
            self.assertEqual(snap["expires_at"], "2026-12-24T12:55:52Z")
            self.assertEqual(snap["sequence"], 1)
            self.assertEqual(len(snap["windows"]), 2)
            by_id = {w["id"]: w for w in snap["windows"]}
            self.assertEqual(by_id["five_hour"]["used_pct"], 36)
            self.assertEqual(by_id["five_hour"]["resets_at"], RESET_5H)
            self.assertEqual(by_id["seven_day"]["used_pct"], 59)
            self.assertEqual(by_id["seven_day"]["resets_at"], RESET_WK)
            _assert_schema(self, snap)
            self.assertEqual(_forbidden_keys(snap), [])
            stored = path.read_text(encoding="utf-8")
            out_text = json.dumps(snap, ensure_ascii=False)
            # Raw input still has secrets; the snapshot must not contain them.
            self.assertIn("sk-live-secret-do-not-leak", stored)
            _assert_no_secrets(self, out_text)

            # Deterministic snapshot_id for identical content/time.
            snap_again = live.collect_live_snapshot("claude", input_dir=inputs)
            assert snap_again is not None
            self.assertEqual(snap_again["snapshot_id"], snap["snapshot_id"])

            # Explicit sequence / observation overrides pass through.
            snap_seq = live.collect_live_snapshot(
                "claude", input_dir=inputs, sequence=7
            )
            assert snap_seq is not None
            self.assertEqual(snap_seq["sequence"], 7)

            # stdin supports the same JSON payload without any file input.
            snap_stdin = live.collect_live_snapshot(
                "claude", stdin_text=json.dumps(payload)
            )
            assert snap_stdin is not None
            self.assertEqual(snap_stdin["provider"], "claude_code")
            self.assertEqual(snap_stdin["observed_at"], OBS)
            self.assertEqual(snap_stdin["snapshot_id"], snap["snapshot_id"])
            _assert_schema(self, snap_stdin)
            _assert_no_secrets(self, json.dumps(snap_stdin, ensure_ascii=False))

    def test_claude_missing_invalid_and_no_fabrication(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp)
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("claude", input_dir=empty)
            self.assertEqual(ctx.exception.code, "input_missing")
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("claude")
            self.assertEqual(ctx.exception.code, "input_missing")

            bad = empty / live.INPUT_FILENAMES["claude"]
            bad.write_text("{not json", encoding="utf-8")
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("claude", input_dir=empty)
            self.assertEqual(ctx.exception.code, "invalid_json")

            bad.write_text(json.dumps({"session_id": "x"}), encoding="utf-8")
            self.assertIsNone(live.collect_live_snapshot("claude", input_dir=empty))

            bad.write_text(
                json.dumps(
                    {
                        "observed_at": OBS,
                        "rate_limits": {
                            "five_hour": {"used_percentage": 36}
                        },
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(AdapterError) as ctx:
                live.collect_live_snapshot("claude", input_dir=empty)
            self.assertEqual(ctx.exception.code, "missing_fields")

            bad.write_text(json.dumps({"error": "401 Unauthorized"}), encoding="utf-8")
            with self.assertRaises(AdapterError) as ctx:
                live.collect_live_snapshot("claude", input_dir=empty)
            self.assertEqual(ctx.exception.code, "unauthorized")

            # A prebuilt v2 snapshot/fixture must not be accepted as live input.
            fixture = (MOCK_DIR / "snapshot_claude_normal.json").read_text(
                encoding="utf-8"
            )
            bad.write_text(fixture, encoding="utf-8")
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("claude", input_dir=empty)
            self.assertEqual(ctx.exception.code, "prebuilt_snapshot")

            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("claude", mode="bogus")
            self.assertEqual(ctx.exception.code, "invalid_mode")
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("nope")
            self.assertEqual(ctx.exception.code, "unknown_source")

    def test_codex_live_jsonl_latest_valid_and_stdin(self) -> None:
        lines = [
            "{this line is broken",
            json.dumps(
                {
                    "timestamp": "2026-12-24T11:00:00Z",
                    "type": "response_item",
                    "payload": {
                        "type": "message",
                        "content": "private prompt text",
                        "email": "user@example.com",
                    },
                }
            ),
            json.dumps(_codex_event("2026-12-24T11:55:52Z", primary_used=20)),
            json.dumps(
                {
                    "type": "event_msg",
                    "payload": {"type": "token_count"},
                }
            ),
            # malformed rate_limit candidate: ignored because a later valid one exists
            json.dumps(
                {
                    "timestamp": "2026-12-24T12:00:00Z",
                    "type": "event_msg",
                    "payload": {
                        "type": "token_count",
                        "rate_limits": {"primary": {"used_percent": 21}},
                    },
                }
            ),
            json.dumps(
                _codex_event(
                    OBS, primary_used=48, secondary_used=33, include_secrets=True
                )
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            inputs = Path(tmp)
            rollout = inputs / live.INPUT_FILENAMES["codex"]
            rollout.write_text("\n".join(lines) + "\n", encoding="utf-8")
            snap = live.collect_live_snapshot("codex", input_dir=inputs)
            self.assertIsNotNone(snap)
            assert snap is not None
            self.assertEqual(snap["provider"], "codex")
            self.assertEqual(snap["agent_label"], "CODEX")
            self.assertEqual(
                snap["raw_source"], "codex_rollout.token_count.rate_limits"
            )
            self.assertEqual(snap["observed_at"], OBS)
            self.assertEqual(snap["state"], "pace")
            self.assertEqual(snap["master_window_id"], "five_hour")
            by_id = {w["id"]: w for w in snap["windows"]}
            self.assertEqual(by_id["five_hour"]["used_pct"], 48)
            self.assertEqual(by_id["five_hour"]["minutes"], 300)
            self.assertEqual(by_id["five_hour"]["label"], "5H")
            self.assertEqual(by_id["five_hour"]["resets_at"], RESET_CODEX_5H)
            self.assertEqual(by_id["seven_day"]["used_pct"], 33)
            self.assertEqual(by_id["seven_day"]["minutes"], 10080)
            self.assertEqual(by_id["seven_day"]["resets_at"], RESET_WK)
            self.assertAlmostEqual(snap["pace"]["gap_pp"], 12.04, places=2)
            self.assertEqual(snap["pace"]["status"], "ease_off")
            self.assertEqual(snap["sequence"], 1)
            _assert_schema(self, snap)
            self.assertEqual(_forbidden_keys(snap), [])
            _assert_no_secrets(self, json.dumps(snap, ensure_ascii=False))

            # stdin JSONL works the same way (bad lines/non-rate events ignored).
            stdin_text = "\n".join(["{broken", lines[1], lines[-1]])
            snap_stdin = live.collect_live_snapshot("codex", stdin_text=stdin_text)
            assert snap_stdin is not None
            self.assertEqual(snap_stdin["provider"], "codex")
            self.assertEqual(snap_stdin["observed_at"], OBS)
            self.assertEqual(
                snap_stdin["windows"][0]["used_pct"], 48
            )
            _assert_schema(self, snap_stdin)
            _assert_no_secrets(self, json.dumps(snap_stdin, ensure_ascii=False))

            # Single JSON object (formatted across lines) is accepted too.
            pretty = json.dumps(_codex_event(OBS), indent=2)
            snap_single = live.collect_live_snapshot("codex", stdin_text=pretty)
            assert snap_single is not None
            self.assertEqual(snap_single["observed_at"], OBS)
            _assert_schema(self, snap_single)

    def test_codex_empty_invalid_missing_and_missing_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inputs = Path(tmp)
            rollout = inputs / live.INPUT_FILENAMES["codex"]

            rollout.write_text("", encoding="utf-8")
            self.assertIsNone(live.collect_live_snapshot("codex", input_dir=inputs))
            rollout.write_text("  \n\n", encoding="utf-8")
            self.assertIsNone(live.collect_live_snapshot("codex", input_dir=inputs))

            rollout.write_text("{bad\nstill bad\n", encoding="utf-8")
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("codex", input_dir=inputs)
            self.assertEqual(ctx.exception.code, "invalid_json")

            rollout.write_text(
                json.dumps({"type": "response_item", "payload": {"type": "message"}})
                + "\n",
                encoding="utf-8",
            )
            self.assertIsNone(live.collect_live_snapshot("codex", input_dir=inputs))

            rollout.write_text(
                json.dumps(
                    {
                        "timestamp": OBS,
                        "type": "event_msg",
                        "payload": {
                            "type": "token_count",
                            "rate_limits": {
                                "primary": {"used_percent": 20}
                            },
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(AdapterError) as ctx:
                live.collect_live_snapshot("codex", input_dir=inputs)
            self.assertEqual(ctx.exception.code, "missing_fields")

            rollout.write_text(
                (MOCK_DIR / "snapshot_codex_pace.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("codex", input_dir=inputs)
            self.assertEqual(ctx.exception.code, "prebuilt_snapshot")

            rollout.unlink()
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("codex", input_dir=inputs)
            self.assertEqual(ctx.exception.code, "input_missing")

    def test_opencode_live_official_usage_and_errors(self) -> None:
        payload = _opencode_usage_payload()
        with tempfile.TemporaryDirectory() as tmp:
            inputs = Path(tmp)
            usage = inputs / live.INPUT_FILENAMES["opencode"]
            usage.write_text(json.dumps(payload), encoding="utf-8")
            snap = live.collect_live_snapshot("opencode", input_dir=inputs)
            self.assertIsNotNone(snap)
            assert snap is not None
            self.assertEqual(snap["provider"], "opencode")
            self.assertEqual(snap["agent_label"], "OPENCODE")
            self.assertEqual(snap["raw_source"], "opencode_go.usage")
            self.assertEqual(snap["state"], "normal")
            self.assertEqual(snap["observed_at"], OBS)
            self.assertEqual(len(snap["windows"]), 3)
            by_id = {w["id"]: w for w in snap["windows"]}
            self.assertEqual(by_id["five_hour"]["used_pct"], 30)
            self.assertEqual(by_id["five_hour"]["minutes"], 300)
            self.assertEqual(by_id["five_hour"]["resets_at"], RESET_5H_OC)
            self.assertEqual(by_id["seven_day"]["used_pct"], 20)
            self.assertEqual(by_id["seven_day"]["minutes"], 10080)
            self.assertEqual(by_id["extra_monthly"]["used_pct"], 10)
            self.assertEqual(by_id["extra_monthly"]["label"], "30D")
            self.assertEqual(by_id["extra_monthly"]["minutes"], 43200)
            self.assertEqual(by_id["extra_monthly"]["resets_at"], RESET_30D)
            _assert_schema(self, snap)
            self.assertEqual(_forbidden_keys(snap), [])
            _assert_no_secrets(self, json.dumps(snap, ensure_ascii=False))

            # `go` wrapper with epoch milliseconds via stdin.
            snap_go = live.collect_live_snapshot(
                "opencode",
                stdin_text=json.dumps(_opencode_go_payload()),
                observed_at=OBS,
            )
            assert snap_go is not None
            self.assertEqual(snap_go["observed_at"], OBS)
            self.assertEqual(snap_go["windows"][0]["used_pct"], 38)
            self.assertEqual(snap_go["windows"][0]["resets_at"], RESET_5H_OC)
            _assert_schema(self, snap_go)

            # HTTP error envelopes -> AdapterError fixed codes, never a snapshot.
            cases = [
                ({"status": 401}, "unauthorized"),
                ({"status": 403}, "forbidden"),
                ({"status": 429}, "rate_limited"),
                ({"error": "rate limited"}, "rate_limited"),
                ({"ok": False}, "upstream_error"),
            ]
            for bad_payload, code in cases:
                with self.subTest(payload=bad_payload):
                    with self.assertRaises(AdapterError) as ctx:
                        live.collect_live_snapshot(
                            "opencode", stdin_text=json.dumps(bad_payload)
                        )
                    self.assertEqual(ctx.exception.code, code)

            usage.write_text(
                json.dumps({"usage": {"rolling": {"percent": 30}}}),
                encoding="utf-8",
            )
            with self.assertRaises(AdapterError) as ctx:
                live.collect_live_snapshot("opencode", input_dir=inputs)
            self.assertEqual(ctx.exception.code, "missing_fields")

            usage.write_text(json.dumps({"usage": {}}), encoding="utf-8")
            self.assertIsNone(
                live.collect_live_snapshot("opencode", input_dir=inputs)
            )

            usage.write_text(
                (MOCK_DIR / "snapshot_opencode_normal.json").read_text(
                    encoding="utf-8"
                ),
                encoding="utf-8",
            )
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("opencode", input_dir=inputs)
            self.assertEqual(ctx.exception.code, "prebuilt_snapshot")

            usage.unlink()
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("opencode", input_dir=inputs)
            self.assertEqual(ctx.exception.code, "input_missing")

    def test_opencode_stats_rejected_but_estimate_supported(self) -> None:
        stats = _stats_payload()
        with tempfile.TemporaryDirectory() as tmp:
            inputs = Path(tmp)
            usage = inputs / live.INPUT_FILENAMES["opencode"]
            usage.write_text(json.dumps(stats), encoding="utf-8")
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot("opencode", input_dir=inputs)
            self.assertEqual(ctx.exception.code, "local_estimate_only")
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot(
                    "opencode", stdin_text=json.dumps(stats)
                )
            self.assertEqual(ctx.exception.code, "local_estimate_only")

            # Even an explicit input path named opencode_stats.json is rejected
            # for official snapshot collection.
            stats_path = inputs / live.OPENCODE_STATS_FILENAME
            stats_path.write_text(json.dumps(stats), encoding="utf-8")
            with self.assertRaises(LiveError) as ctx:
                live.collect_live_snapshot(
                    "opencode", input_path=stats_path
                )
            self.assertEqual(ctx.exception.code, "local_estimate_only")

            # Stats are only accepted through opencode_local_estimate.
            est = live.collect_opencode_local_estimate(input_dir=inputs)
            self.assertEqual(est["source"], "local_estimate")
            self.assertEqual(est["raw_source"], "opencode_stats.local_estimate")
            self.assertEqual(est["provider"], "opencode")
            self.assertEqual(est["agent_label"], "OPENCODE")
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
            dump = json.dumps(est, ensure_ascii=False)
            self.assertNotIn("windows", est)
            self.assertNotIn("master_window_id", est)
            for forbidden in (
                "remaining",
                "left_pct",
                "master_window",
                "used_pct",
                "resets_at",
            ):
                self.assertNotIn(forbidden, dump.lower())
            _assert_no_secrets(self, dump)

            est_stdin = live.collect_opencode_local_estimate(
                stdin_text=json.dumps(stats)
            )
            self.assertEqual(est_stdin["ledger"]["tokens"], 612000)
            _assert_no_secrets(self, json.dumps(est_stdin, ensure_ascii=False))

            stats_path.unlink()
            with self.assertRaises(LiveError) as ctx:
                live.collect_opencode_local_estimate(input_dir=inputs)
            self.assertEqual(ctx.exception.code, "input_missing")
            stats_path.write_text("{bad", encoding="utf-8")
            with self.assertRaises(LiveError) as ctx:
                live.collect_opencode_local_estimate(input_dir=inputs)
            self.assertEqual(ctx.exception.code, "invalid_json")

    def test_live_mode_without_inputs_never_fabricates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp)
            for source in ("claude", "codex", "opencode"):
                with self.subTest(source=source):
                    with self.assertRaises(LiveError) as ctx:
                        live.collect_live_snapshot(source, input_dir=empty)
                    self.assertEqual(ctx.exception.code, "input_missing")
                    with self.assertRaises(LiveError) as ctx:
                        live.collect_live_snapshot(source)
                    self.assertEqual(ctx.exception.code, "input_missing")


class SampleModeTests(unittest.TestCase):
    def test_sample_mode_is_demo_marked_and_valid(self) -> None:
        expected = {
            "claude": ("claude_code", "CLAUDE CODE", 2),
            "codex": ("codex", "CODEX", 2),
            "opencode": ("opencode", "OPENCODE", 3),
        }
        for source, (provider, label, nwin) in expected.items():
            with self.subTest(source=source):
                snap = live.collect_live_snapshot(source, mode="sample")
                self.assertIsNotNone(snap)
                assert snap is not None
                self.assertEqual(snap["provider"], provider)
                self.assertEqual(snap["agent_label"], label)
                self.assertEqual(snap["state"], "demo")
                self.assertEqual(snap["source"], "demo")
                self.assertEqual(snap["raw_source"], "host_demo_fixture")
                self.assertTrue(snap["demo"])
                self.assertTrue(snap["isolated_cache_key"])
                self.assertEqual(
                    snap["alerts"], {"enabled": False, "reason": "demo"}
                )
                self.assertTrue(snap["clock_trust"]["source"] == "demo")
                self.assertEqual(snap["bridge"]["transport"], "demo")
                self.assertEqual(len(snap["windows"]), nwin)
                self.assertTrue(
                    all(w["source"] == "demo" for w in snap["windows"])
                )
                self.assertIn("evaluated_at", snap)
                self.assertIn("derived", snap)
                _assert_schema(self, snap)
                # Must match the S5 daemon's fixture detection exactly.
                self.assertTrue(daemon._is_fixture(snap))
                self.assertEqual(_forbidden_keys(snap), [])

        snap_obs = live.collect_live_snapshot(
            "claude", mode="sample", observed_at=OBS, sequence=5
        )
        assert snap_obs is not None
        self.assertEqual(snap_obs["observed_at"], OBS)
        self.assertEqual(snap_obs["expires_at"], "2026-12-24T12:55:52Z")
        self.assertEqual(snap_obs["sequence"], 5)
        self.assertTrue(snap_obs["demo"])
        _assert_schema(self, snap_obs)


class CliLiveTests(unittest.TestCase):
    def _run_cli(
        self,
        *args: str,
        input_text: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(BRIDGE_DIR) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        return subprocess.run(
            [sys.executable, "-m", "av_bridge.live", *args],
            cwd=str(BRIDGE_DIR),
            env=env,
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
            check=False,
        )

    def _write_live_inputs(self, inputs: Path) -> None:
        (inputs / live.INPUT_FILENAMES["claude"]).write_text(
            json.dumps(_claude_payload()), encoding="utf-8"
        )
        codex_lines = [
            "{broken line",
            json.dumps(
                {
                    "type": "response_item",
                    "payload": {"type": "message", "content": "private prompt text"},
                }
            ),
            json.dumps(
                _codex_event(OBS, primary_used=48, secondary_used=33, include_secrets=True)
            ),
        ]
        (inputs / live.INPUT_FILENAMES["codex"]).write_text(
            "\n".join(codex_lines) + "\n", encoding="utf-8"
        )
        (inputs / live.INPUT_FILENAMES["opencode"]).write_text(
            json.dumps(_opencode_usage_payload()), encoding="utf-8"
        )

    def test_cli_live_all_writes_valid_snapshots_and_increments_sequence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = root / "inputs"
            inputs.mkdir()
            self._write_live_inputs(inputs)
            out = root / "out"

            proc = self._run_cli(
                "--source", "all", "--input-dir", str(inputs), "--out", str(out)
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            names = sorted(p.name for p in out.iterdir())
            self.assertEqual(
                names,
                [
                    "snapshot_claude.json",
                    "snapshot_codex.json",
                    "snapshot_opencode.json",
                ],
            )
            expected = {
                "claude": ("claude_code", "normal", 2),
                "codex": ("codex", "pace", 2),
                "opencode": ("opencode", "normal", 3),
            }
            first_ids = {}
            for source, (provider, state, nwin) in expected.items():
                raw = (out / f"snapshot_{source}.json").read_bytes()
                self.assertTrue(raw.endswith(b"\n"))
                text = raw.decode("utf-8")
                data = json.loads(text)
                self.assertEqual(data["provider"], provider)
                self.assertEqual(data["state"], state)
                self.assertEqual(len(data["windows"]), nwin)
                self.assertEqual(data["sequence"], 1)
                self.assertNotIn("evaluated_at", data)
                self.assertNotIn("derived", data)
                self.assertEqual(_forbidden_keys(data), [])
                _assert_no_secrets(self, text)
                _assert_schema(self, data)
                first_ids[source] = data["snapshot_id"]
            _assert_no_secrets(self, proc.stdout)
            _assert_no_secrets(self, proc.stderr)

            # Second run increments sequence while keeping content-addressed id.
            proc2 = self._run_cli(
                "--source", "all", "--input-dir", str(inputs), "--out", str(out)
            )
            self.assertEqual(proc2.returncode, 0, msg=proc2.stderr)
            for source in expected:
                data = json.loads(
                    (out / f"snapshot_{source}.json").read_text(encoding="utf-8")
                )
                self.assertEqual(data["sequence"], 2)
                self.assertEqual(data["snapshot_id"], first_ids[source])
                _assert_schema(self, data)

    def test_cli_live_missing_bad_and_preserve_existing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            empty = root / "empty"
            empty.mkdir()
            out = root / "out"

            proc = self._run_cli(
                "--source", "all", "--input-dir", str(empty), "--out", str(out)
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("input_missing", proc.stderr)
            self.assertFalse((out / "snapshot_claude.json").exists())
            self.assertFalse((out / "snapshot_codex.json").exists())
            self.assertFalse((out / "snapshot_opencode.json").exists())

            # OpenCode stats-shaped input is rejected and produces no snapshot.
            inputs = root / "stats"
            inputs.mkdir()
            (inputs / live.INPUT_FILENAMES["opencode"]).write_text(
                json.dumps(_stats_payload()), encoding="utf-8"
            )
            stats_out = root / "stats_out"
            proc_stats = self._run_cli(
                "--source",
                "opencode",
                "--input-dir",
                str(inputs),
                "--out",
                str(stats_out),
            )
            self.assertNotEqual(proc_stats.returncode, 0)
            self.assertIn("local_estimate_only", proc_stats.stderr)
            self.assertFalse(
                (stats_out / "snapshot_opencode.json").exists()
            )

            # A failed refresh must leave an existing valid snapshot untouched.
            good = root / "good"
            good.mkdir()
            (good / live.INPUT_FILENAMES["claude"]).write_text(
                json.dumps(_claude_payload()), encoding="utf-8"
            )
            preserve_out = root / "preserve"
            proc_ok = self._run_cli(
                "--source",
                "claude",
                "--input-dir",
                str(good),
                "--out",
                str(preserve_out),
            )
            self.assertEqual(proc_ok.returncode, 0, msg=proc_ok.stderr)
            snapshot_path = preserve_out / "snapshot_claude.json"
            before = snapshot_path.read_bytes()
            proc_fail = self._run_cli(
                "--source",
                "claude",
                "--input-dir",
                str(empty),
                "--out",
                str(preserve_out),
            )
            self.assertNotEqual(proc_fail.returncode, 0)
            self.assertIn("input_missing", proc_fail.stderr)
            self.assertEqual(snapshot_path.read_bytes(), before)

    def test_cli_live_stdin_single_and_all_inference(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = _claude_payload()
            out = root / "out"
            proc = self._run_cli(
                "--source",
                "claude",
                "--stdin",
                "--out",
                str(out),
                input_text=json.dumps(payload),
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertEqual(
                sorted(p.name for p in out.iterdir()),
                ["snapshot_claude.json"],
            )
            text = (out / "snapshot_claude.json").read_text(encoding="utf-8")
            data = json.loads(text)
            self.assertEqual(data["provider"], "claude_code")
            self.assertEqual(data["state"], "normal")
            _assert_schema(self, data)
            _assert_no_secrets(self, text)
            _assert_no_secrets(self, proc.stdout)
            _assert_no_secrets(self, proc.stderr)

            # Codex JSONL via stdin.
            out_codex = root / "out_codex"
            jsonl = "\n".join(
                [
                    "{bad",
                    json.dumps(_codex_event(OBS, include_secrets=True)),
                ]
            )
            proc_codex = self._run_cli(
                "--source",
                "codex",
                "--stdin",
                "--out",
                str(out_codex),
                input_text=jsonl,
            )
            self.assertEqual(proc_codex.returncode, 0, msg=proc_codex.stderr)
            data_codex = json.loads(
                (out_codex / "snapshot_codex.json").read_text(encoding="utf-8")
            )
            self.assertEqual(data_codex["provider"], "codex")
            self.assertEqual(data_codex["observed_at"], OBS)
            _assert_schema(self, data_codex)

            # --source all --stdin infers the single source from the payload.
            out_infer = root / "out_infer"
            proc_infer = self._run_cli(
                "--source", "all", "--stdin", "--out", str(out_infer),
                input_text=json.dumps(payload),
            )
            self.assertEqual(proc_infer.returncode, 0, msg=proc_infer.stderr)
            self.assertEqual(
                sorted(p.name for p in out_infer.iterdir()),
                ["snapshot_claude.json"],
            )

            # Stats via stdin for opencode is rejected, no file created.
            out_stats = root / "out_stats"
            proc_stats = self._run_cli(
                "--source",
                "opencode",
                "--stdin",
                "--out",
                str(out_stats),
                input_text=json.dumps(_stats_payload()),
            )
            self.assertNotEqual(proc_stats.returncode, 0)
            self.assertIn("local_estimate_only", proc_stats.stderr)
            self.assertFalse(
                (out_stats / "snapshot_opencode.json").exists()
            )

    def test_cli_sample_and_allow_sample_are_fixture_marked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_sample = root / "sample"
            proc = self._run_cli(
                "--source", "all", "--sample", "--out", str(out_sample)
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertIn("fixture=demo", proc.stdout)
            for source, provider in (
                ("claude", "claude_code"),
                ("codex", "codex"),
                ("opencode", "opencode"),
            ):
                data = json.loads(
                    (out_sample / f"snapshot_{source}.json").read_text(
                        encoding="utf-8"
                    )
                )
                self.assertIs(data["demo"], True)
                self.assertEqual(data["source"], "demo")
                self.assertEqual(data["state"], "demo")
                self.assertEqual(data["provider"], provider)
                _assert_schema(self, data)
                self.assertTrue(daemon._is_fixture(data))

            # --allow-sample: live claude succeeds; missing others fall back to
            # demo-marked fixtures (never presented as official/live).
            inputs = root / "inputs"
            inputs.mkdir()
            (inputs / live.INPUT_FILENAMES["claude"]).write_text(
                json.dumps(_claude_payload()), encoding="utf-8"
            )
            out_fallback = root / "fallback"
            proc_fb = self._run_cli(
                "--source",
                "all",
                "--allow-sample",
                "--input-dir",
                str(inputs),
                "--out",
                str(out_fallback),
            )
            self.assertEqual(proc_fb.returncode, 0, msg=proc_fb.stderr)
            self.assertIn("fallback", proc_fb.stderr)
            claude = json.loads(
                (out_fallback / "snapshot_claude.json").read_text(encoding="utf-8")
            )
            self.assertEqual(claude["source"], "official")
            self.assertEqual(claude["state"], "normal")
            self.assertNotIn("demo", claude)
            self.assertFalse(daemon._is_fixture(claude))
            _assert_schema(self, claude)
            for source in ("codex", "opencode"):
                data = json.loads(
                    (out_fallback / f"snapshot_{source}.json").read_text(
                        encoding="utf-8"
                    )
                )
                self.assertIs(data["demo"], True)
                self.assertEqual(data["source"], "demo")
                _assert_schema(self, data)
                self.assertTrue(daemon._is_fixture(data))

            # --sample and --allow-sample are mutually exclusive CLI errors.
            proc_bad = self._run_cli(
                "--source", "all", "--sample", "--allow-sample",
                "--out", str(root / "bad"),
            )
            self.assertNotEqual(proc_bad.returncode, 0)

    def test_cli_explicit_input_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "my_statusline.json"
            path.write_text(json.dumps(_claude_payload()), encoding="utf-8")
            out = root / "out"
            proc = self._run_cli(
                "--source", "claude", "--input", str(path), "--out", str(out)
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertEqual(
                sorted(p.name for p in out.iterdir()),
                ["snapshot_claude.json"],
            )
            data = json.loads(
                (out / "snapshot_claude.json").read_text(encoding="utf-8")
            )
            self.assertEqual(data["provider"], "claude_code")
            _assert_schema(self, data)


if __name__ == "__main__":
    unittest.main()
