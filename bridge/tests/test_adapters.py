"""Unit tests for Token Dial v2 host adapters and snapshot builder.

Runnable from the repository root or from ``bridge/``:
    python -m unittest discover -s bridge/tests -t bridge   (needs tests/__init__.py)
    python -m unittest bridge/tests/test_adapters.py
    cd bridge && python -m unittest tests/test_adapters.py
    python bridge/tests/test_adapters.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

BRIDGE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BRIDGE_DIR.parent
MOCK_DIR = REPO_ROOT / "mock"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from av_bridge import adapters, snapshot  # noqa: E402
from av_bridge.adapters import AdapterError  # noqa: E402

try:  # optional dependency
    import jsonschema  # noqa: F401

    HAVE_JSONSCHEMA = True
except ImportError:  # pragma: no cover
    HAVE_JSONSCHEMA = False


def _utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


def _epoch(*args: int) -> int:
    return int(_utc(*args).timestamp())


OBS = "2026-12-24T12:25:52Z"
OBS_DT = _utc(2026, 12, 24, 12, 25, 52)
RESET_5H = "2026-12-24T14:40:00Z"  # +2h14m08s
RESET_5H_OC = "2026-12-24T15:31:00Z"  # +3h05m08s
RESET_WK = "2026-12-27T16:00:00Z"


def _assert_schema(test: unittest.TestCase, snap: dict) -> None:
    if HAVE_JSONSCHEMA:
        snapshot.validate_snapshot(snap)
    else:  # basic structural fallback when jsonschema is absent
        test.assertEqual(snap["schema_version"], 2)
        test.assertEqual(snap["protocol_version"], "2.0")
        test.assertIn("windows", snap)
        test.assertIn("pace", snap)
        test.assertIn("ledger", snap)
        test.assertIn("bridge", snap)


def _window(
    wid: str = "five_hour",
    *,
    used: float = 36,
    resets_at: str = RESET_5H,
    role: str | None = None,
    label: str | None = None,
    minutes: int | None = None,
    source: str = "official",
    blocked: bool = False,
) -> dict:
    return snapshot.make_window(
        wid,
        used_pct=used,
        resets_at=resets_at,
        role=role,
        label=label,
        minutes=minutes,
        source=source,
        blocked=blocked,
    )


class SnapshotHelperTests(unittest.TestCase):
    def test_time_helpers_and_expiry(self) -> None:
        now = snapshot.utc_now()
        self.assertIsNotNone(now.tzinfo)
        self.assertEqual(now.utcoffset(), timedelta(0))
        self.assertEqual(snapshot.iso_z("2026-12-24T20:25:52+08:00"), OBS)
        self.assertEqual(snapshot.iso_z(_epoch(2026, 12, 24, 12, 25, 52)), OBS)
        self.assertEqual(
            snapshot.expires_at_for(OBS), "2026-12-24T12:55:52Z"
        )
        self.assertEqual(
            snapshot.epoch_ms_to_iso_z(_epoch(2026, 12, 24, 12, 25, 52) * 1000),
            OBS,
        )

    def test_left_and_overage(self) -> None:
        self.assertEqual(snapshot.left_pct(36), 64)
        self.assertEqual(snapshot.left_pct(100), 0)
        self.assertEqual(snapshot.left_pct(104), 0)
        self.assertEqual(snapshot.compute_overage_pct(36), 0)
        self.assertEqual(snapshot.compute_overage_pct(99), 0)
        self.assertEqual(snapshot.compute_overage_pct(100), 0)
        self.assertEqual(snapshot.compute_overage_pct(104), 4)
        self.assertEqual(snapshot.compute_overage_pct(200), 100)

    def test_gap_formula(self) -> None:
        # U=36, C=134.1333m, L=300 -> expected 55.2889 -> gap -19.29
        gap = snapshot.compute_gap_pp(36, RESET_5H, 300, OBS_DT)
        self.assertIsNotNone(gap)
        self.assertAlmostEqual(gap, -19.29, places=2)
        # C > L or C <= 0 -> no trustworthy gap
        self.assertIsNone(
            snapshot.compute_gap_pp(36, "2026-12-30T00:00:00Z", 300, OBS_DT)
        )
        self.assertIsNone(
            snapshot.compute_gap_pp(36, "2026-12-24T12:00:00Z", 300, OBS_DT)
        )

    def test_master_selection_rules(self) -> None:
        five = _window("five_hour", used=36, role="primary", label="5H")
        week = _window(
            "seven_day",
            used=59,
            resets_at=RESET_WK,
            role="weekly",
            label="WK",
            minutes=10080,
        )
        # lowest remaining: WK left 41 < 5H left 64
        self.assertEqual(
            snapshot.select_master_window([five, week]), "seven_day"
        )
        # earliest reliable ETA beats lowest remaining
        self.assertEqual(
            snapshot.select_master_window(
                [five, week],
                paces={
                    "five_hour": {
                        "reliable": True,
                        "eta_minutes": 23,
                    }
                },
            ),
            "five_hour",
        )
        # untrusted clock ignores ETA tier
        self.assertEqual(
            snapshot.select_master_window(
                [five, week],
                paces={"five_hour": {"reliable": True, "eta_minutes": 23}},
                trusted=False,
            ),
            "seven_day",
        )

    def test_master_blocked_over_and_role_tiebreak(self) -> None:
        five = _window("five_hour", used=50, role="primary", label="5H")
        week = _window(
            "seven_day",
            used=50,
            resets_at=RESET_WK,
            role="weekly",
            label="WK",
            minutes=10080,
        )
        self.assertEqual(snapshot.select_master_window([week, five]), "five_hour")

        blocked = _window(
            "seven_day",
            used=87,
            resets_at=RESET_WK,
            role="weekly",
            label="WK",
            minutes=10080,
            blocked=True,
        )
        over = _window("extra_monthly", used=104, role="extra", label="30D", minutes=43200)
        self.assertEqual(
            snapshot.select_master_window([five, week, blocked]), "seven_day"
        )
        self.assertEqual(
            snapshot.select_master_window([five, over]), "extra_monthly"
        )
        # local_estimate never participates / never becomes master
        local = _window("five_hour", used=99, source="local_estimate")
        with self.assertRaises(ValueError):
            snapshot.select_master_window([local])

    def test_state_thresholds_and_overrides(self) -> None:
        derive = snapshot.derive_state
        self.assertEqual(derive(0), "normal")
        self.assertEqual(derive(79.9), "normal")
        self.assertEqual(derive(80), "warn80")
        self.assertEqual(derive(94.9), "warn80")
        self.assertEqual(derive(95), "crit95")
        self.assertEqual(derive(99.9), "crit95")
        self.assertEqual(derive(100), "over")
        self.assertEqual(derive(104), "over")
        self.assertEqual(derive(87, blocked=True), "over")
        self.assertEqual(derive(20, pace_status="ease_off"), "pace")
        self.assertEqual(derive(20, pace_status="ease_off", trusted=False), "normal")
        self.assertEqual(derive(80, pace_status="ease_off"), "warn80")
        self.assertEqual(derive(95, pace_status="ease_off"), "crit95")
        self.assertEqual(derive(20, stale={"reason": "snapshot_age"}), "stale")
        self.assertEqual(derive(20, offline=True), "offline")
        self.assertEqual(derive(20, demo=True), "demo")

    def test_build_snapshot_over_and_blocked(self) -> None:
        over = snapshot.build_snapshot(
            provider="claude_code",
            windows=[
                _window("five_hour", used=104, role="primary", label="5H"),
                _window(
                    "seven_day",
                    used=59,
                    resets_at=RESET_WK,
                    role="weekly",
                    label="WK",
                    minutes=10080,
                ),
            ],
            observed_at=OBS,
            evaluated_at=OBS,
            sequence=7,
        )
        self.assertEqual(over["state"], "over")
        self.assertEqual(over["master_window_id"], "five_hour")
        self.assertEqual(over["overage_pct"], 4)
        self.assertEqual(over["windows"][0]["used_pct"], 104)
        self.assertEqual(over["pace"]["status"], "hold")
        self.assertIsNone(over["pace"]["eta_minutes"])
        self.assertFalse(over["pace"]["reliable"])
        self.assertEqual(over["expires_at"], "2026-12-24T12:55:52Z")
        _assert_schema(self, over)

        blocked = snapshot.build_snapshot(
            provider="opencode",
            windows=[
                _window("five_hour", used=87, blocked=True),
                _window(
                    "seven_day",
                    used=20,
                    resets_at=RESET_WK,
                    role="weekly",
                    label="WK",
                    minutes=10080,
                ),
            ],
            observed_at=OBS,
            evaluated_at=OBS,
        )
        self.assertEqual(blocked["state"], "over")
        self.assertEqual(blocked["master_window_id"], "five_hour")
        self.assertEqual(blocked["overage_pct"], 0)
        self.assertEqual(blocked["windows"][0]["used_pct"], 87)
        self.assertTrue(blocked["windows"][0]["blocked"])
        self.assertEqual(blocked["pace"]["status"], "hold")
        self.assertIsNone(blocked["pace"]["eta_minutes"])
        _assert_schema(self, blocked)

    def test_build_snapshot_pace_and_demo(self) -> None:
        pace = snapshot.build_snapshot(
            provider="codex",
            windows=[
                _window("five_hour", used=48, resets_at="2026-12-24T15:38:00Z"),
                _window(
                    "seven_day",
                    used=33,
                    resets_at=RESET_WK,
                    role="weekly",
                    label="WK",
                    minutes=10080,
                ),
            ],
            observed_at=OBS,
            evaluated_at=OBS,
        )
        self.assertEqual(pace["master_window_id"], "five_hour")
        self.assertEqual(pace["state"], "pace")
        self.assertAlmostEqual(pace["pace"]["gap_pp"], 12.04, places=2)
        self.assertEqual(pace["pace"]["status"], "ease_off")
        _assert_schema(self, pace)

        demo = snapshot.build_snapshot(
            provider="claude_code",
            windows=[_window("five_hour", used=36)],
            observed_at=OBS,
            demo=True,
        )
        self.assertEqual(demo["state"], "demo")
        self.assertTrue(demo["demo"])
        self.assertEqual(demo["source"], "demo")
        self.assertEqual(demo["raw_source"], "host_demo_fixture")
        self.assertTrue(demo["isolated_cache_key"])
        self.assertEqual(demo["alerts"], {"enabled": False, "reason": "demo"})
        self.assertEqual(demo["windows"][0]["source"], "demo")
        _assert_schema(self, demo)

        with self.assertRaises(ValueError):
            snapshot.build_snapshot(
                provider="claude_code",
                windows=[_window("five_hour", used=36)],
                observed_at=OBS,
                source="demo",
            )

    def test_build_snapshot_rejects_invalid_windows(self) -> None:
        with self.assertRaises(ValueError):
            snapshot.build_snapshot(
                provider="claude_code", windows=[], observed_at=OBS
            )
        with self.assertRaises(ValueError):
            snapshot.build_snapshot(
                provider="claude_code",
                windows=[_window("five_hour", used=-1)],
                observed_at=OBS,
            )
        with self.assertRaises(ValueError):
            snapshot.build_snapshot(
                provider="claude_code",
                windows=[_window("five_hour", used=201)],
                observed_at=OBS,
            )
        with self.assertRaises(ValueError):
            snapshot.build_snapshot(
                provider="claude_code",
                windows=[_window("five_hour", used=36)] * 2,
                observed_at=OBS,
            )


class SampleFixtureTests(unittest.TestCase):
    def test_collect_all_sources_from_samples(self) -> None:
        expected = {
            "claude": ("claude_code", "CLAUDE CODE", "normal", 2),
            "codex": ("codex", "CODEX", "pace", 2),
            "opencode": ("opencode", "OPENCODE", "normal", 3),
        }
        for mode in ("auto", "sample"):
            for source, (provider, label, state, nwin) in expected.items():
                with self.subTest(mode=mode, source=source):
                    snap = adapters.collect_snapshot(source, mode=mode)
                    self.assertIsNotNone(snap)
                    assert snap is not None
                    self.assertEqual(snap["provider"], provider)
                    self.assertEqual(snap["agent_label"], label)
                    self.assertEqual(snap["state"], state)
                    self.assertEqual(len(snap["windows"]), nwin)
                    self.assertEqual(snap["master_window_id"], "five_hour")
                    self.assertEqual(snap["expires_at"], "2026-12-24T12:55:52Z")
                    self.assertEqual(snap["raw_source"] in snapshot.VALID_RAW_SOURCES, True)
                    # fixture-only markers preserved
                    self.assertIn("evaluated_at", snap)
                    self.assertIn("derived", snap)
                    _assert_schema(self, snap)

    def test_opencode_sample_three_windows(self) -> None:
        snap = adapters.collect_snapshot("opencode", mode="sample")
        assert snap is not None
        by_id = {w["id"]: w for w in snap["windows"]}
        self.assertEqual(set(by_id), {"five_hour", "seven_day", "extra_monthly"})
        self.assertEqual(by_id["five_hour"]["label"], "5H")
        self.assertEqual(by_id["five_hour"]["minutes"], 300)
        self.assertEqual(by_id["five_hour"]["used_pct"], 38)
        self.assertEqual(by_id["seven_day"]["label"], "WK")
        self.assertEqual(by_id["seven_day"]["minutes"], 10080)
        self.assertEqual(by_id["extra_monthly"]["label"], "30D")
        self.assertEqual(by_id["extra_monthly"]["role"], "extra")
        self.assertEqual(by_id["extra_monthly"]["minutes"], 43200)
        self.assertEqual(by_id["extra_monthly"]["used_pct"], 24)
        self.assertEqual(snapshot.left_pct(by_id["five_hour"]["used_pct"]), 62)
        self.assertEqual(snapshot.left_pct(by_id["seven_day"]["used_pct"]), 70)
        self.assertEqual(snapshot.left_pct(by_id["extra_monthly"]["used_pct"]), 76)
        self.assertEqual(snap["raw_source"], "opencode_go.usage")

    def test_stale_fixture_payload_roundtrip(self) -> None:
        fixture = json.loads(
            (MOCK_DIR / "snapshot_stale.json").read_text(encoding="utf-8")
        )
        snap = adapters.collect_snapshot("claude", payload=fixture)
        assert snap is not None
        self.assertEqual(snap["state"], "stale")
        self.assertEqual(snap["stale"]["reason"], "snapshot_age")
        self.assertEqual(snap["stale"]["age_s"], 1808)
        self.assertEqual(snap["alerts"], {"enabled": False, "reason": "stale"})
        _assert_schema(self, snap)


class ClaudeAdapterTests(unittest.TestCase):
    def test_raw_statusline_mapping(self) -> None:
        payload = {
            "hook_event_name": "Status",
            "session_id": "secret-session-id",
            "transcript_path": "/home/private/transcript.jsonl",
            "api_key": "sk-secret-do-not-copy",
            "rate_limits": {
                "five_hour": {
                    "used_percentage": 36,
                    "resets_at": _epoch(2026, 12, 24, 14, 40, 0),
                },
                "seven_day": {
                    "used_percentage": 59,
                    "resets_at": _epoch(2026, 12, 27, 16, 0, 0),
                },
            },
        }
        snap = adapters.collect_snapshot(
            "claude", payload=payload, observed_at=OBS
        )
        assert snap is not None
        self.assertEqual(snap["provider"], "claude_code")
        self.assertEqual(snap["agent_label"], "CLAUDE CODE")
        self.assertEqual(snap["raw_source"], "claude_statusline.rate_limits")
        self.assertEqual(snap["observed_at"], OBS)
        self.assertEqual(snap["expires_at"], "2026-12-24T12:55:52Z")
        by_id = {w["id"]: w for w in snap["windows"]}
        self.assertEqual(by_id["five_hour"]["used_pct"], 36)
        self.assertEqual(by_id["five_hour"]["resets_at"], RESET_5H)
        self.assertEqual(by_id["five_hour"]["label"], "5H")
        self.assertEqual(by_id["five_hour"]["minutes"], 300)
        self.assertEqual(by_id["seven_day"]["used_pct"], 59)
        self.assertEqual(by_id["seven_day"]["resets_at"], RESET_WK)
        self.assertEqual(by_id["seven_day"]["label"], "WK")
        self.assertEqual(by_id["seven_day"]["minutes"], 10080)
        _assert_schema(self, snap)
        blob = json.dumps(snap, ensure_ascii=False)
        for secret in (
            "secret-session-id",
            "sk-secret-do-not-copy",
            "transcript.jsonl",
            "api_key",
        ):
            self.assertNotIn(secret, blob)

    def test_raw_over_and_warn80_boundaries(self) -> None:
        over_payload = {
            "rate_limits": {
                "five_hour": {
                    "used_percentage": 104,
                    "resets_at": RESET_5H,
                },
                "seven_day": {
                    "used_percentage": 59,
                    "resets_at": RESET_WK,
                },
            }
        }
        over = adapters.collect_snapshot(
            "claude", payload=over_payload, observed_at=OBS
        )
        assert over is not None
        self.assertEqual(over["state"], "over")
        self.assertEqual(over["master_window_id"], "five_hour")
        self.assertEqual(over["overage_pct"], 4)
        self.assertEqual(over["pace"]["status"], "hold")
        self.assertIsNone(over["pace"]["eta_minutes"])
        _assert_schema(self, over)

        warn_payload = {
            "rate_limits": {
                "five_hour": {
                    "used_percentage": 80,
                    "resets_at": RESET_5H,
                }
            }
        }
        warn = adapters.collect_snapshot(
            "claude", payload=warn_payload, observed_at=OBS
        )
        assert warn is not None
        self.assertEqual(len(warn["windows"]), 1)
        self.assertEqual(warn["state"], "warn80")
        self.assertEqual(warn["windows"][0]["id"], "five_hour")
        _assert_schema(self, warn)

    def test_claude_missing_and_invalid(self) -> None:
        self.assertIsNone(adapters.adapt_claude(None))
        self.assertIsNone(adapters.adapt_claude({}))
        self.assertIsNone(adapters.adapt_claude({"rate_limits": {}}))
        self.assertIsNone(
            adapters.adapt_claude(
                {"rate_limits": {"five_hour": None, "seven_day": None}}
            )
        )
        with self.assertRaises(AdapterError) as ctx:
            adapters.adapt_claude(
                {"rate_limits": {"five_hour": {"used_percentage": 36}}}
            )
        self.assertEqual(ctx.exception.code, "missing_fields")
        with self.assertRaises(AdapterError) as ctx:
            adapters.adapt_claude(
                {
                    "rate_limits": {
                        "five_hour": {
                            "used_percentage": 36,
                            "resets_at": "not-a-date",
                        }
                    }
                }
            )
        self.assertEqual(ctx.exception.code, "invalid_window")
        with self.assertRaises(AdapterError) as ctx:
            adapters.adapt_claude(
                {
                    "rate_limits": {
                        "five_hour": {
                            "used_percentage": 250,
                            "resets_at": RESET_5H,
                        }
                    }
                }
            )
        self.assertEqual(ctx.exception.code, "invalid_window")
        with self.assertRaises(AdapterError) as ctx:
            adapters.adapt_claude({"rate_limits": "broken"})
        self.assertEqual(ctx.exception.code, "invalid_payload")


class CodexAdapterTests(unittest.TestCase):
    def test_raw_rollout_mapping_and_pace(self) -> None:
        payload = {
            "timestamp": "2026-12-24T12:25:52Z",
            "type": "event_msg",
            "payload": {
                "type": "token_count",
                "rate_limits": {
                    "primary": {
                        "used_percent": 48,
                        "window_minutes": 300,
                        "resets_at": _epoch(2026, 12, 24, 15, 38, 0),
                    },
                    "secondary": {
                        "used_percent": 33,
                        "window_minutes": 10080,
                        "resets_at": _epoch(2026, 12, 27, 16, 0, 0),
                    },
                },
            },
        }
        snap = adapters.collect_snapshot("codex", payload=payload)
        assert snap is not None
        self.assertEqual(snap["provider"], "codex")
        self.assertEqual(snap["agent_label"], "CODEX")
        self.assertEqual(snap["raw_source"], "codex_rollout.token_count.rate_limits")
        self.assertEqual(snap["observed_at"], OBS)
        by_id = {w["id"]: w for w in snap["windows"]}
        self.assertEqual(by_id["five_hour"]["used_pct"], 48)
        self.assertEqual(by_id["five_hour"]["minutes"], 300)
        self.assertEqual(by_id["five_hour"]["label"], "5H")
        self.assertEqual(by_id["five_hour"]["resets_at"], "2026-12-24T15:38:00Z")
        self.assertEqual(by_id["seven_day"]["used_pct"], 33)
        self.assertEqual(by_id["seven_day"]["minutes"], 10080)
        self.assertEqual(by_id["seven_day"]["label"], "WK")
        self.assertEqual(snap["master_window_id"], "five_hour")
        self.assertEqual(snap["state"], "pace")
        self.assertEqual(snap["pace"]["status"], "ease_off")
        self.assertAlmostEqual(snap["pace"]["gap_pp"], 12.04, places=2)
        self.assertFalse(snap["pace"]["reliable"])
        self.assertIsNone(snap["pace"]["eta_minutes"])
        _assert_schema(self, snap)

    def test_token_count_wrapper_and_relative_resets(self) -> None:
        payload = {
            "token_count": {
                "rate_limits": {
                    "primary": {
                        "used_percent": 20,
                        "window_minutes": 300,
                        "resets_in_seconds": 3600,
                    }
                }
            },
            "observed_at": OBS,
        }
        snap = adapters.adapt_codex(payload)
        assert snap is not None
        self.assertEqual(snap["windows"][0]["resets_at"], "2026-12-24T13:25:52Z")
        self.assertEqual(snap["state"], "normal")
        _assert_schema(self, snap)

    def test_codex_extra_window_and_over(self) -> None:
        payload = {
            "observed_at": OBS,
            "rate_limits": {
                "primary": {
                    "used_percent": 104,
                    "window_minutes": 300,
                    "resets_at": RESET_5H,
                },
                "secondary": {
                    "used_percent": 40,
                    "window_minutes": 10080,
                    "resets_at": RESET_WK,
                },
                "extra": {
                    "used_percent": 24,
                    "window_minutes": 43200,
                    "resets_at": "2027-01-23T16:00:00Z",
                },
            },
        }
        snap = adapters.collect_snapshot("codex", payload=payload)
        assert snap is not None
        self.assertEqual(len(snap["windows"]), 3)
        by_id = {w["id"]: w for w in snap["windows"]}
        self.assertIn("extra_monthly", by_id)
        self.assertEqual(by_id["extra_monthly"]["role"], "extra")
        self.assertEqual(by_id["extra_monthly"]["label"], "30D")
        self.assertEqual(by_id["extra_monthly"]["minutes"], 43200)
        self.assertEqual(by_id["extra_monthly"]["used_pct"], 24)
        self.assertEqual(snap["state"], "over")
        self.assertEqual(snap["overage_pct"], 4)
        self.assertIsNone(snap["pace"]["eta_minutes"])
        _assert_schema(self, snap)

    def test_codex_missing_invalid(self) -> None:
        self.assertIsNone(adapters.adapt_codex(None))
        self.assertIsNone(adapters.adapt_codex({}))
        self.assertIsNone(adapters.adapt_codex({"rate_limits": {}}))
        with self.assertRaises(AdapterError) as ctx:
            adapters.adapt_codex(
                {
                    "rate_limits": {
                        "primary": {
                            "used_percent": 20,
                            "resets_at": RESET_5H,
                        }
                    }
                }
            )
        self.assertEqual(ctx.exception.code, "missing_fields")
        with self.assertRaises(AdapterError) as ctx:
            adapters.adapt_codex(
                {
                    "rate_limits": {
                        "primary": {
                            "used_percent": "20",
                            "window_minutes": 300,
                            "resets_at": RESET_5H,
                        }
                    }
                }
            )
        self.assertEqual(ctx.exception.code, "invalid_window")


class OpenCodeAdapterTests(unittest.TestCase):
    def test_usage_envelope_three_windows(self) -> None:
        payload = {
            "usage": {
                "rolling": {
                    "status": "ok",
                    "percent": 30,
                    "resetsAt": "2026-12-24T15:31:00Z",
                },
                "weekly": {
                    "status": "ok",
                    "percent": 20,
                    "resetsAt": RESET_WK,
                },
                "monthly": {
                    "status": "ok",
                    "percent": 10,
                    "resetsAt": "2027-01-23T16:00:00Z",
                },
            }
        }
        snap = adapters.collect_snapshot(
            "opencode", payload=payload, observed_at=OBS
        )
        assert snap is not None
        self.assertEqual(snap["provider"], "opencode")
        self.assertEqual(snap["agent_label"], "OPENCODE")
        self.assertEqual(snap["source_id"], "opencode-main")
        self.assertEqual(snap["raw_source"], "opencode_go.usage")
        self.assertEqual(len(snap["windows"]), 3)
        by_id = {w["id"]: w for w in snap["windows"]}
        self.assertEqual(by_id["five_hour"]["used_pct"], 30)
        self.assertEqual(by_id["five_hour"]["role"], "primary")
        self.assertEqual(by_id["five_hour"]["label"], "5H")
        self.assertEqual(by_id["five_hour"]["minutes"], 300)
        self.assertEqual(by_id["five_hour"]["resets_at"], RESET_5H_OC)
        self.assertEqual(by_id["seven_day"]["used_pct"], 20)
        self.assertEqual(by_id["seven_day"]["role"], "weekly")
        self.assertEqual(by_id["seven_day"]["label"], "WK")
        self.assertEqual(by_id["seven_day"]["minutes"], 10080)
        self.assertEqual(by_id["extra_monthly"]["used_pct"], 10)
        self.assertEqual(by_id["extra_monthly"]["role"], "extra")
        self.assertEqual(by_id["extra_monthly"]["label"], "30D")
        self.assertEqual(by_id["extra_monthly"]["minutes"], 43200)
        self.assertEqual(by_id["extra_monthly"]["resets_at"], "2027-01-23T16:00:00Z")
        # percent means used; remaining = 100 - used
        self.assertEqual(snapshot.left_pct(by_id["five_hour"]["used_pct"]), 70)
        # rolling (30 used / 70 left) is the most consumed -> five_hour master
        self.assertEqual(snap["master_window_id"], "five_hour")
        _assert_schema(self, snap)

    def test_go_local_openapi_epoch_ms(self) -> None:
        payload = {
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
        snap = adapters.collect_snapshot(
            "opencode", payload=payload, observed_at=OBS
        )
        assert snap is not None
        by_id = {w["id"]: w for w in snap["windows"]}
        self.assertEqual(set(by_id), {"five_hour", "seven_day", "extra_monthly"})
        self.assertEqual(by_id["five_hour"]["resets_at"], RESET_5H_OC)
        self.assertEqual(by_id["five_hour"]["used_pct"], 38)
        self.assertEqual(snap["master_window_id"], "five_hour")
        self.assertEqual(snap["state"], "normal")
        _assert_schema(self, snap)

    def test_rate_limited_marks_blocked_without_fabricating(self) -> None:
        payload = {
            "usage": {
                "rolling": {
                    "status": "rate-limited",
                    "percent": 30,
                    "resetsAt": "2026-12-24T15:31:00Z",
                },
                "weekly": {
                    "status": "ok",
                    "percent": 20,
                    "resetsAt": RESET_WK,
                },
            }
        }
        snap = adapters.collect_snapshot(
            "opencode", payload=payload, observed_at=OBS
        )
        assert snap is not None
        by_id = {w["id"]: w for w in snap["windows"]}
        self.assertTrue(by_id["five_hour"]["blocked"])
        self.assertEqual(by_id["five_hour"]["used_pct"], 30)
        self.assertFalse(by_id["seven_day"]["blocked"])
        self.assertEqual(snap["master_window_id"], "five_hour")
        self.assertEqual(snap["state"], "over")
        self.assertEqual(snap["overage_pct"], 0)
        self.assertEqual(snap["pace"]["status"], "hold")
        self.assertIsNone(snap["pace"]["eta_minutes"])
        _assert_schema(self, snap)

        limited = {
            "go": {
                "rolling": {
                    "percent": 14,
                    "limited": True,
                    "resetsAt": _epoch(2026, 12, 24, 15, 31, 0) * 1000,
                }
            }
        }
        snap2 = adapters.adapt_opencode(limited, observed_at=OBS)
        assert snap2 is not None
        self.assertTrue(snap2["windows"][0]["blocked"])
        self.assertEqual(snap2["state"], "over")
        _assert_schema(self, snap2)

    def test_http_error_codes(self) -> None:
        cases = [
            ({"status": 401}, "unauthorized"),
            ({"status": 403}, "forbidden"),
            ({"status": 420}, "rate_limited"),
            ({"status": 429}, "rate_limited"),
            ({"status_code": 429}, "rate_limited"),
            ({"error": "429 Too Many Requests"}, "rate_limited"),
            ({"error": "invalid api key"}, "upstream_error"),
            ({"error": {"statusCode": 401}}, "unauthorized"),
            ({"ok": False}, "upstream_error"),
            ({"go": {"status": 403}}, "forbidden"),
        ]
        for payload, code in cases:
            with self.subTest(payload=payload):
                with self.assertRaises(AdapterError) as ctx:
                    adapters.adapt_opencode(payload)
                self.assertEqual(ctx.exception.code, code)
                # never echo upstream body/text
                self.assertNotIn("Too Many", str(ctx.exception))

    def test_opencode_missing_invalid(self) -> None:
        self.assertIsNone(adapters.adapt_opencode(None))
        self.assertIsNone(adapters.adapt_opencode({}))
        self.assertIsNone(adapters.adapt_opencode({"usage": {}}))
        with self.assertRaises(AdapterError) as ctx:
            adapters.adapt_opencode(
                {"usage": {"rolling": {"percent": 30}}}
            )
        self.assertEqual(ctx.exception.code, "missing_fields")
        with self.assertRaises(AdapterError) as ctx:
            adapters.adapt_opencode(
                {"usage": {"rolling": {"resetsAt": RESET_5H_OC}}}
            )
        self.assertEqual(ctx.exception.code, "missing_fields")
        with self.assertRaises(AdapterError) as ctx:
            adapters.adapt_opencode(
                {
                    "usage": {
                        "rolling": {
                            "percent": -1,
                            "resetsAt": RESET_5H_OC,
                        }
                    }
                }
            )
        self.assertEqual(ctx.exception.code, "invalid_window")
        with self.assertRaises(AdapterError) as ctx:
            adapters.adapt_opencode({"go": "broken"})
        self.assertEqual(ctx.exception.code, "invalid_payload")

    def test_stats_is_never_official_quota(self) -> None:
        stats = {
            "tokens": 123456,
            "cost": 0.87,
            "sessions": 12,
        }
        self.assertIsNone(adapters.adapt_opencode(stats))
        self.assertIsNone(
            adapters.collect_snapshot("opencode", payload=stats)
        )

    def test_opencode_local_estimate(self) -> None:
        stats = {
            "tokens": 612000,
            "cost": 1.86,
            "observed_at": OBS,
        }
        est = adapters.opencode_local_estimate(stats)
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
        # No quota window / remaining % / master fields exist at all.
        self.assertNotIn("windows", est)
        self.assertNotIn("master_window_id", est)
        self.assertNotIn("used_pct", est)
        self.assertNotIn("remaining_pct", est)
        self.assertNotIn("left_pct", est)
        self.assertNotIn("resets_at", est)
        dump = json.dumps(est, ensure_ascii=False).lower()
        for forbidden in ("remaining", "left_pct", "master_window", "used_pct", "resets_at"):
            self.assertNotIn(forbidden, dump)

        # Component tokens are summed when only input/output are present.
        est2 = adapters.opencode_local_estimate(
            {"input_tokens": 100, "output_tokens": 25, "total_cost": 0.5}
        )
        self.assertEqual(est2["ledger"]["tokens"], 125)
        self.assertEqual(est2["ledger"]["cost_usd_est"], 0.5)

        # Nested totals and camelCase variants are supported.
        est3 = adapters.opencode_local_estimate(
            {"totals": {"totalTokens": 42, "totalCost": 0.1}}
        )
        self.assertEqual(est3["ledger"]["tokens"], 42)
        self.assertEqual(est3["ledger"]["cost_usd_est"], 0.1)

        # Nested tokens/cost objects (alternate CLI stats shapes).
        est4 = adapters.opencode_local_estimate(
            {
                "tokens": {"input": 70, "output": 30},
                "cost": {"total": 0.25},
            }
        )
        self.assertEqual(est4["ledger"]["tokens"], 100)
        self.assertEqual(est4["ledger"]["cost_usd_est"], 0.25)

        with self.assertRaises(AdapterError) as ctx:
            adapters.opencode_local_estimate({"sessions": 3})
        self.assertEqual(ctx.exception.code, "missing_fields")


class CliTests(unittest.TestCase):
    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(BRIDGE_DIR) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        return subprocess.run(
            [sys.executable, "-m", "av_bridge.adapters", *args],
            cwd=str(BRIDGE_DIR),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
            check=False,
        )

    def _forbidden_keys(self, obj: object) -> list[str]:
        forbidden = {
            "api_key",
            "apikey",
            "token",
            "secret",
            "authorization",
            "cookie",
            "password",
            "prompt",
            "prompts",
            "email",
            "credential",
            "credentials",
            "session_id",
            "transcript_path",
        }
        found: list[str] = []
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key.lower() in forbidden:
                    found.append(key)
                found.extend(self._forbidden_keys(value))
        elif isinstance(obj, list):
            for item in obj:
                found.extend(self._forbidden_keys(item))
        return found

    def test_cli_all_writes_three_valid_snapshots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc = self._run_cli("--source", "all", "--out", tmp)
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            out = Path(tmp)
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
                "claude": ("claude_code", "normal"),
                "codex": ("codex", "pace"),
                "opencode": ("opencode", "normal"),
            }
            for source, (provider, state) in expected.items():
                raw = (out / f"snapshot_{source}.json").read_bytes()
                self.assertTrue(raw.endswith(b"\n"))
                text = raw.decode("utf-8")
                data = json.loads(text)
                self.assertEqual(data["provider"], provider)
                self.assertEqual(data["state"], state)
                self.assertEqual(self._forbidden_keys(data), [])
                self.assertNotIn("api_key", text)
                self.assertNotIn("Bearer", text)
                _assert_schema(self, data)

    def test_cli_payload_and_sensitive_field_filtering(self) -> None:
        payload = {
            "observed_at": OBS,
            "api_key": "sk-cli-secret-value",
            "prompt": "private prompt text",
            "rate_limits": {
                "five_hour": {
                    "used_percentage": 80,
                    "resets_at": RESET_5H,
                },
                "seven_day": {
                    "used_percentage": 59,
                    "resets_at": RESET_WK,
                },
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            payload_path = Path(tmp) / "payload.json"
            payload_path.write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
            out = Path(tmp) / "out"
            proc = self._run_cli(
                "--source",
                "claude",
                "--payload",
                str(payload_path),
                "--out",
                str(out),
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            files = sorted(p.name for p in out.iterdir())
            self.assertEqual(files, ["snapshot_claude.json"])
            text = (out / "snapshot_claude.json").read_text(encoding="utf-8")
            data = json.loads(text)
            self.assertEqual(data["state"], "warn80")
            self.assertEqual(self._forbidden_keys(data), [])
            for secret in ("sk-cli-secret-value", "private prompt text", "api_key"):
                self.assertNotIn(secret, text)
                self.assertNotIn(secret, proc.stdout)
                self.assertNotIn(secret, proc.stderr)
            _assert_schema(self, data)

    def test_cli_invalid_payload_fails_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload_path = Path(tmp) / "bad.json"
            payload_path.write_text(
                json.dumps({"usage": {"rolling": {"percent": 30}}}),
                encoding="utf-8",
            )
            out = Path(tmp) / "out"
            proc = self._run_cli(
                "--source",
                "opencode",
                "--payload",
                str(payload_path),
                "--out",
                str(out),
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("missing_fields", proc.stderr)
            self.assertFalse((out / "snapshot_opencode.json").exists())

    def test_cli_payload_without_source_infers_source(self) -> None:
        payload = {
            "observed_at": OBS,
            "rate_limits": {
                "five_hour": {
                    "used_percentage": 36,
                    "resets_at": RESET_5H,
                }
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            payload_path = Path(tmp) / "payload.json"
            payload_path.write_text(
                json.dumps(payload), encoding="utf-8"
            )
            out = Path(tmp) / "out"
            proc = self._run_cli(
                "--payload", str(payload_path), "--out", str(out)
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
            self.assertEqual(data["state"], "normal")
            _assert_schema(self, data)

    def test_cli_sample_flag_explicit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc = self._run_cli(
                "--source", "opencode", "--sample", "--out", tmp
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            files = sorted(p.name for p in Path(tmp).iterdir())
            self.assertEqual(files, ["snapshot_opencode.json"])


if __name__ == "__main__":
    unittest.main()
