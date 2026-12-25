"""Unit tests for the Token Dial v0.9 local web console (av_bridge.webui).

Run from the bridge directory:
    python -m unittest discover -s tests

All tests are self-contained: temporary directories, a real ThreadingHTTPServer
on an ephemeral 127.0.0.1 port with injected fake RPC runners, fake CLI
runners, fake subprocess handles and fake pid liveness checks.  No real device,
network, credentials, Gateway, resident service or shared build is touched.
"""

from __future__ import annotations

import base64
import contextlib
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

BRIDGE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BRIDGE_DIR.parent
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from av_bridge import webui  # noqa: E402
from av_bridge.webui import (  # noqa: E402
    ACCENT_NAMES,
    AVC1_SIZE,
    PREF_DEFAULTS,
    PREF_FIELDS,
    PREF_OFFSETS,
    ConsoleContext,
    PrefsError,
    pack_avc1,
    unpack_avc1,
)

OBSERVED = "2026-12-22T11:57:19Z"
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _epoch(year: int, month: int, day: int, hour: int, minute: int, second: int = 0) -> int:
    return int(datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc).timestamp())


def _snapshot() -> dict:
    return {
        "schema_version": 2,
        "protocol_version": "2.0",
        "snapshot_id": "opencode-test",
        "sequence": 4,
        "state": "normal",
        "provider": "opencode",
        "agent_label": "OPENCODE",
        "source_id": "opencode-main",
        "source": "official",
        "raw_source": "opencode_go.usage",
        "observed_at": OBSERVED,
        "expires_at": "2026-12-22T12:27:19Z",
        "utc_offset_minutes": 480,
        "clock_trust": {"trusted": True, "source": "host_bridge"},
        "master_window_id": "five_hour",
        "overage_pct": 0,
        "windows": [
            {
                "id": "five_hour",
                "role": "primary",
                "label": "5H",
                "minutes": 300,
                "used_pct": 28,
                "resets_at": "2026-12-22T14:42:52Z",
                "source": "official",
                "blocked": False,
            },
            {
                "id": "seven_day",
                "role": "weekly",
                "label": "WK",
                "minutes": 10080,
                "used_pct": 65,
                "resets_at": "2026-12-28T00:00:00Z",
                "source": "official",
                "blocked": False,
            },
            {
                "id": "extra_monthly",
                "role": "extra",
                "label": "30D",
                "minutes": 43200,
                "used_pct": 43,
                "resets_at": "2027-01-17T15:20:24Z",
                "source": "official",
                "blocked": False,
            },
        ],
        "pace": {
            "status": "cruise",
            "burn_pp_per_h": 0.0,
            "eta_minutes": None,
            "reliable": False,
            "gap_pp": -16.82,
            "sample_count": 0,
            "sample_span_min": 0,
        },
        "ledger": {
            "tokens": 0,
            "cost_usd_est": 0.0,
            "estimated": True,
            "period": "five_hour",
        },
        "bridge": {
            "bridge_id": "bridge-01",
            "transport": "usb",
            "heartbeat_interval_s": 5,
            "last_heartbeat_at": OBSERVED,
            "missed_heartbeats": 0,
            "online": True,
        },
    }


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _completed(returncode: int = 0, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


# ---------------------------------------------------------------------------
# AVC1 preferences block
# ---------------------------------------------------------------------------


class PrefsAvc1Tests(unittest.TestCase):
    def test_defaults_layout_and_length(self) -> None:
        block = pack_avc1({})
        self.assertEqual(len(block), AVC1_SIZE)
        self.assertEqual(block, pack_avc1(PREF_DEFAULTS))
        self.assertEqual(block[0:4], b"AVC1")
        self.assertEqual(block[4], 1)
        self.assertEqual(block[5], 0)
        self.assertEqual(block[6], 0)  # lang EN
        self.assertEqual(block[7], 0)  # large_type
        self.assertEqual(block[8], 0)  # reduce_motion
        self.assertEqual(block[9], 0)  # aod_enabled
        self.assertEqual(block[10], 60)  # brightness
        self.assertEqual(block[11], 0)  # sound_on
        self.assertEqual(block[12], 35)  # sound_volume
        self.assertEqual(block[13], 0)  # sound_tone RELAY
        self.assertEqual(block[14], 0)  # adaptive_chime
        self.assertEqual(block[15], 1)  # haptics_on
        self.assertEqual(block[16], 1)  # haptics_strength STANDARD
        self.assertEqual(block[17], 1)  # dnd
        self.assertEqual(block[18], 1)  # face_dnd
        self.assertEqual(block[19], 0)  # accent_theme SIGNAL
        self.assertEqual(block[20], 1)  # show_30d
        self.assertEqual(block[21], 0)  # default_lens 5H
        self.assertEqual(block[22], 0)
        self.assertEqual(block[23], 0)
        self.assertEqual(PREF_OFFSETS["accent_theme"], 19)
        self.assertEqual(PREF_OFFSETS["show_30d"], 20)
        self.assertEqual(PREF_OFFSETS["default_lens"], 21)

    def test_pack_all_fields_offsets(self) -> None:
        prefs = {
            "lang": 1,
            "large_type": True,
            "reduce_motion": False,
            "aod_enabled": True,
            "brightness": 100,
            "sound_on": True,
            "sound_volume": 80,
            "sound_tone": 1,
            "adaptive_chime": True,
            "haptics_on": False,
            "haptics_strength": 0,
            "dnd": False,
            "face_dnd": False,
            "accent_theme": 4,
            "show_30d": False,
            "default_lens": 2,
        }
        block = pack_avc1(prefs)
        expected = bytearray(24)
        expected[0:4] = b"AVC1"
        expected[4] = 1
        expected[6:22] = bytes(
            (1, 1, 0, 1, 100, 1, 80, 1, 1, 0, 0, 0, 0, 4, 0, 2)
        )
        self.assertEqual(block, bytes(expected))
        for name in PREF_FIELDS:
            self.assertEqual(block[PREF_OFFSETS[name]], expected[PREF_OFFSETS[name]])

    def test_roundtrip_unpack(self) -> None:
        prefs = {
            "lang": 1,
            "large_type": True,
            "reduce_motion": True,
            "aod_enabled": False,
            "brightness": 40,
            "sound_on": True,
            "sound_volume": 50,
            "sound_tone": 0,
            "adaptive_chime": True,
            "haptics_on": True,
            "haptics_strength": 0,
            "dnd": False,
            "face_dnd": True,
            "accent_theme": 3,
            "show_30d": True,
            "default_lens": 1,
        }
        decoded = unpack_avc1(pack_avc1(prefs))
        self.assertEqual(decoded, prefs)
        for name in (
            "large_type",
            "reduce_motion",
            "aod_enabled",
            "sound_on",
            "adaptive_chime",
            "haptics_on",
            "dnd",
            "face_dnd",
            "show_30d",
        ):
            self.assertIs(type(decoded[name]), bool)
        self.assertIs(type(decoded["brightness"]), int)
        self.assertIs(type(decoded["accent_theme"]), int)

    def test_unpack_rejects_invalid_layout(self) -> None:
        good = pack_avc1({})
        bad_cases = [
            good[:-1],
            good + b"\x00",
            b"AVC2" + good[4:],
            good[:4] + b"\x02" + good[5:],
            good[:5] + b"\x01" + good[6:],
            good[:22] + b"\x01" + good[23:],
            good[:23] + b"\x01",
        ]
        for block in bad_cases:
            with self.assertRaises(PrefsError) as ctx:
                unpack_avc1(block)
            self.assertEqual(ctx.exception.code, "invalid_layout")
        with self.assertRaises(PrefsError):
            unpack_avc1("AVC1")  # type: ignore[arg-type]

    def test_unpack_rejects_invalid_values(self) -> None:
        cases = [
            ("lang", 2),
            ("large_type", 2),
            ("reduce_motion", 3),
            ("aod_enabled", 2),
            ("brightness", 19),
            ("brightness", 101),
            ("sound_on", 2),
            ("sound_volume", 19),
            ("sound_volume", 101),
            ("sound_tone", 2),
            ("adaptive_chime", 2),
            ("haptics_on", 2),
            ("haptics_strength", 2),
            ("dnd", 2),
            ("face_dnd", 2),
            ("accent_theme", 5),
            ("show_30d", 2),
            ("default_lens", 3),
        ]
        baseline = bytearray(pack_avc1({}))
        for field, value in cases:
            block = bytearray(baseline)
            block[PREF_OFFSETS[field]] = value
            with self.assertRaises(PrefsError) as ctx:
                unpack_avc1(bytes(block))
            self.assertEqual(ctx.exception.field, field)
            self.assertEqual(ctx.exception.code, "invalid_value")

    def test_patch_validation_rejects(self) -> None:
        bad_patches = [
            {"brightness": 5},
            {"brightness": 101},
            {"brightness": True},
            {"brightness": "60"},
            {"brightness": 60.5},
            {"lang": 2},
            {"sound_tone": 2},
            {"haptics_strength": 2},
            {"accent_theme": 5},
            {"default_lens": 3},
            {"show_30d": 2},
            {"show_30d": "true"},
            {"large_type": 1.0},
            {"unknown": 1},
            {"accent_name": "SIGNAL"},
        ]
        for patch in bad_patches:
            with self.assertRaises(PrefsError):
                webui.normalize_pref_patch(patch)
        with self.assertRaises(PrefsError):
            webui.normalize_pref_patch([])  # type: ignore[arg-type]

    def test_patch_accepts_bool_and_01(self) -> None:
        self.assertEqual(
            webui.normalize_pref_patch({"show_30d": 0, "large_type": 1}),
            {"show_30d": False, "large_type": True},
        )
        self.assertEqual(
            webui.normalize_pref_patch({"show_30d": False, "brightness": 20}),
            {"show_30d": False, "brightness": 20},
        )

    def test_merge_partial_defaults_and_current(self) -> None:
        merged = webui.merge_prefs(None, {"brightness": 80})
        self.assertEqual(merged["brightness"], 80)
        self.assertEqual(merged["sound_volume"], 35)
        self.assertEqual(merged["show_30d"], True)
        self.assertEqual(merged["default_lens"], 0)
        current = {
            **PREF_DEFAULTS,
            "brightness": 90,
            "accent_theme": 2,
            "show_30d": False,
            "default_lens": 1,
        }
        merged2 = webui.merge_prefs(current, {"lang": 1})
        self.assertEqual(merged2["lang"], 1)
        self.assertEqual(merged2["brightness"], 90)
        self.assertEqual(merged2["accent_theme"], 2)
        self.assertFalse(merged2["show_30d"])
        self.assertEqual(merged2["default_lens"], 1)
        self.assertEqual(list(merged2.keys()), list(PREF_FIELDS))

    def test_prefs_public_accent_names(self) -> None:
        for theme, name in enumerate(ACCENT_NAMES):
            public = webui.prefs_public({**PREF_DEFAULTS, "accent_theme": theme})
            self.assertEqual(public["accent_name"], name)
            self.assertEqual(public["accent_theme"], theme)
            for field in PREF_FIELDS:
                self.assertIn(field, public)


# ---------------------------------------------------------------------------
# Remote action payloads
# ---------------------------------------------------------------------------


class ActionPayloadTests(unittest.TestCase):
    def test_lens_payloads(self) -> None:
        self.assertEqual(webui.build_action_payload({"action": "lens", "lens": 0}), b"\x01\x00\x00\x00")
        self.assertEqual(webui.build_action_payload({"action": "lens", "lens": 1}), b"\x01\x01\x00\x00")
        self.assertEqual(webui.build_action_payload({"action": "lens", "lens": 2}), b"\x01\x02\x00\x00")

    def test_screen_payloads(self) -> None:
        self.assertEqual(webui.build_action_payload({"action": "screen", "screen": "main"}), b"\x02\x00\x00\x00")
        self.assertEqual(webui.build_action_payload({"action": "screen", "screen": "detail"}), b"\x03\x00\x00\x00")
        self.assertEqual(
            webui.build_action_payload({"action": "screen", "screen": "detail", "tab": 0}),
            b"\x03\x00\x00\x00",
        )
        self.assertEqual(
            webui.build_action_payload({"action": "screen", "screen": "detail", "tab": 1}),
            b"\x03\x01\x00\x00",
        )
        self.assertEqual(
            webui.build_action_payload({"action": "screen", "screen": "detail", "tab": 2}),
            b"\x03\x02\x00\x00",
        )
        self.assertEqual(webui.build_action_payload({"action": "screen", "screen": "hub"}), b"\x04\x00\x00\x00")
        self.assertEqual(webui.build_action_payload({"action": "screen", "screen": "about"}), b"\x05\x00\x00\x00")

    def test_invalid_action_bodies(self) -> None:
        bad = [
            None,
            [],
            {},
            {"action": "lens"},
            {"action": "lens", "lens": 3},
            {"action": "lens", "lens": -1},
            {"action": "lens", "lens": True},
            {"action": "lens", "lens": "1"},
            {"action": "screen"},
            {"action": "screen", "screen": "settings"},
            {"action": "screen", "screen": "detail", "tab": 3},
            {"action": "screen", "screen": "detail", "tab": None},
            {"action": "screen", "screen": "detail", "tab": True},
            {"action": "screen", "screen": "main", "tab": 9},
            {"action": "navigate", "screen": "main"},
        ]
        for body in bad:
            with self.assertRaises(webui.ActionError):
                webui.build_action_payload(body)


# ---------------------------------------------------------------------------
# CLI commands + RPC parsing
# ---------------------------------------------------------------------------


class CommandAndRpcTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="td-webui-rpc-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.ctx = ConsoleContext(
            workspace=self.tmp / "ws",
            project="projects/token_dial",
            device_id="dev-1",
            out_dir=self.tmp / "out",
        )

    def test_build_rpc_command(self) -> None:
        argv = webui.build_rpc_command(self.ctx, 3, "", python="python")
        self.assertEqual(
            argv,
            [
                "python",
                str(self.ctx.workspace / "mosaico.py"),
                "iris",
                "rpc",
                "0x2001",
                "3",
                "--payload-hex",
                "",
                "--project",
                "projects/token_dial",
                "--device-id",
                "dev-1",
                "--json",
            ],
        )
        argv2 = webui.build_rpc_command(self.ctx, 2, "01020000", python="python")
        self.assertEqual(argv2[argv2.index("--payload-hex") + 1], "01020000")
        self.assertEqual(argv2[argv2.index("0x2001") + 1], "2")
        self.ctx.device_id = None
        self.assertNotIn("--device-id", webui.build_rpc_command(self.ctx, 4, "01000000"))

    def test_build_rpc_command_validation(self) -> None:
        for method in (-1, 256, True, "3"):
            with self.assertRaises(ValueError):
                webui.build_rpc_command(self.ctx, method, "")  # type: ignore[arg-type]
        for payload in ("zz", "abc", "AA", "0x01", None):
            with self.assertRaises(ValueError):
                webui.build_rpc_command(self.ctx, 2, payload)  # type: ignore[arg-type]
        for device_id in ("bad id", "a\nb", "x" * 200, ""):
            self.ctx.device_id = device_id
            with self.assertRaises(ValueError):
                webui.build_rpc_command(self.ctx, 3, "")
        self.ctx.device_id = "dev-1"
        self.ctx.project = ""
        with self.assertRaises(ValueError):
            webui.build_rpc_command(self.ctx, 3, "")

    def test_build_device_and_screenshot_commands(self) -> None:
        out_path = self.tmp / "out" / "webui_device_screenshot.png"
        device_argv = webui.build_device_command(self.ctx, python="python")
        self.assertEqual(
            device_argv,
            [
                "python",
                str(self.ctx.workspace / "mosaico.py"),
                "iris",
                "device-status",
                "--project",
                "projects/token_dial",
                "--device-id",
                "dev-1",
                "--json",
            ],
        )
        shot_argv = webui.build_screenshot_command(self.ctx, out_path, python="python")
        self.assertEqual(
            shot_argv,
            [
                "python",
                str(self.ctx.workspace / "mosaico.py"),
                "iris",
                "screenshot",
                str(out_path),
                "--project",
                "projects/token_dial",
                "--device-id",
                "dev-1",
                "--json",
            ],
        )
        self.ctx.device_id = None
        self.assertNotIn("--device-id", webui.build_device_command(self.ctx))
        self.assertNotIn("--device-id", webui.build_screenshot_command(self.ctx, out_path))

    def test_extract_response_bytes_shapes(self) -> None:
        payload = b"AVC1" + bytes([1, 0, 0, 0, 0, 0, 60, 0, 35, 0, 0, 1, 1, 1, 1, 0, 0, 1, 0, 0])
        shapes = [
            {"ok": True, "response": {"payload_base64": _b64(payload)}},
            {"ok": True, "response": {"bytes": list(payload)}},
            {"ok": True, "response": {"response": {"payload_base64": _b64(payload)}}},
            {"ok": True, "response": {"payload_hex": payload.hex()}},
            {"ok": True, "response": {"response_hex": payload.hex().upper()}},
            {"ok": True, "response": [int(b) for b in payload]},
            {"ok": True, "response": payload, "payload_base64": _b64(payload)},
        ]
        for result in shapes:
            ctx = ConsoleContext(
                workspace=self.tmp / "ws",
                out_dir=self.tmp / "out",
                rpc_sender=lambda method, payload_hex, timeout, r=result: r,
            )
            rpc = webui.call_rpc(ctx, 3, b"")
            self.assertTrue(rpc.ok, result)
            self.assertEqual(rpc.data, payload)

    def test_call_rpc_error_mapping_and_redaction(self) -> None:
        secret = "SUPERSECRET_RPC_TOKEN_987"
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            cases = [
                ({"ok": False, "error": "timeout", "detail": "timeout"}, "rpc_timeout"),
                ({"ok": False, "error": "spawn_failed", "detail": "spawn_failed"}, "rpc_spawn_failed"),
                ({"ok": False, "error": "rpc_failed", "detail": "boom " + secret}, "rpc_failed"),
                ({"ok": False, "error": "weird", "detail": secret}, "rpc_failed"),
                ({"ok": True, "response": {}}, "rpc_invalid_response"),
                ({"ok": True, "response": {"payload_base64": "!!!notbase64"}}, "rpc_invalid_response"),
                ("not-a-dict", "rpc_invalid_response"),
            ]
            for result, expected in cases:
                ctx = ConsoleContext(
                    workspace=self.tmp / "ws",
                    out_dir=self.tmp / "out",
                    rpc_sender=lambda method, payload_hex, timeout, r=result: r,
                )
                rpc = webui.call_rpc(ctx, 3, b"")
                self.assertFalse(rpc.ok)
                self.assertEqual(rpc.error, expected)
                if rpc.detail:
                    self.assertNotIn(secret, rpc.detail)

    def test_call_rpc_exception_mapping(self) -> None:
        def raise_timeout(**_kwargs):
            raise subprocess.TimeoutExpired("cmd", 20)

        def raise_os(**_kwargs):
            raise OSError("nope")

        for sender, expected in ((raise_timeout, "rpc_timeout"), (raise_os, "rpc_spawn_failed")):
            ctx = ConsoleContext(
                workspace=self.tmp / "ws",
                out_dir=self.tmp / "out",
                rpc_sender=sender,
            )
            rpc = webui.call_rpc(ctx, 3, b"")
            self.assertFalse(rpc.ok)
            self.assertEqual(rpc.error, expected)

    def test_call_rpc_default_runner_and_argv(self) -> None:
        payload = pack_avc1(PREF_DEFAULTS)
        calls = []

        def runner(argv, **kwargs):
            calls.append((argv, kwargs))
            return _completed(
                0,
                json.dumps(
                    {
                        "ok": True,
                        "command": "rpc",
                        "status": "succeeded",
                        "response": {"payload_base64": _b64(payload)},
                    }
                ),
            )

        ctx = ConsoleContext(
            workspace=self.tmp / "ws",
            project="projects/token_dial",
            device_id="dev-9",
            out_dir=self.tmp / "out",
            python="python",
            runner=runner,
        )
        rpc = webui.call_rpc(ctx, 3, b"", timeout=5.0)
        self.assertTrue(rpc.ok)
        self.assertEqual(rpc.data, payload)
        argv, kwargs = calls[0]
        self.assertEqual(
            argv,
            webui.build_rpc_command(ctx, 3, "", python="python"),
        )
        self.assertEqual(kwargs["timeout"], 5.0)
        self.assertEqual(kwargs["cwd"], str(ctx.workspace))
        self.assertFalse(kwargs["check"])
        self.assertNotIn("shell", kwargs)

    def test_call_rpc_default_runner_failures(self) -> None:
        secret = "SECRET_OPENCODE_TOKEN_XYZ"
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            cases = [
                (_completed(2, "", "stderr " + secret), "rpc_failed"),
                (_completed(0, "not json", ""), "rpc_invalid_response"),
                (_completed(0, json.dumps({"ok": False, "error": "denied"}), ""), "rpc_failed"),
            ]
            for proc, expected in cases:
                ctx = ConsoleContext(
                    workspace=self.tmp / "ws",
                    out_dir=self.tmp / "out",
                    runner=lambda argv, _p=proc, **kwargs: _p,
                )
                rpc = webui.call_rpc(ctx, 3, b"")
                self.assertFalse(rpc.ok)
                self.assertEqual(rpc.error, expected)
                if rpc.detail:
                    self.assertNotIn(secret, rpc.detail)

            def timeout_runner(argv, **kwargs):
                raise subprocess.TimeoutExpired(argv, 15)

            def os_runner(argv, **kwargs):
                raise OSError("no python")

            for runner, expected in ((timeout_runner, "rpc_timeout"), (os_runner, "rpc_spawn_failed")):
                ctx = ConsoleContext(
                    workspace=self.tmp / "ws", out_dir=self.tmp / "out", runner=runner
                )
                rpc = webui.call_rpc(ctx, 3, b"")
                self.assertFalse(rpc.ok)
                self.assertEqual(rpc.error, expected)


# ---------------------------------------------------------------------------
# HTTP server tests
# ---------------------------------------------------------------------------


class FakeProc:
    def __init__(self, pid: int) -> None:
        self.pid = pid
        self._poll: int | None = None
        self.terminated = False
        self.killed = False
        self.waited = False

    def poll(self) -> int | None:
        return self._poll

    def wait(self, timeout: float | None = None) -> int:
        self.waited = True
        self._poll = 0
        return 0

    def terminate(self) -> None:
        self.terminated = True
        self._poll = 0

    def kill(self) -> None:
        self.killed = True
        self._poll = 0


class WebUIServerTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="td-webui-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.out = self.tmp / "out"
        self.out.mkdir()
        self.fallback = self.tmp / "fallback"
        self.workspace = self.tmp / "ws"
        self.workspace.mkdir()
        self.now_ts = _epoch(2026, 12, 22, 12, 0, 0)
        self.rpc_calls: list[dict] = []
        self.rpc_handler = self._default_rpc
        self.runner_calls: list[dict] = []
        self.runner_handler = None
        self.popen_calls: list[dict] = []
        self.popen_factory = lambda argv, kwargs: FakeProc(5555)
        self.terminated: list[tuple[int, object]] = []
        self.alive_pids: set[int] = set()
        self.ctx = ConsoleContext(
            workspace=self.workspace,
            project="projects/token_dial",
            device_id="dev-123",
            out_dir=self.out,
            fallback_out_dir=self.fallback,
            python="python",
            runner=self._fake_runner,
            popen=self._fake_popen,
            rpc_sender=self._fake_rpc,
            pid_alive=lambda pid: pid in self.alive_pids,
            terminate_tree=self._fake_terminate,
            now=lambda: self.now_ts,
        )
        self.server = webui.create_console_server(
            host="127.0.0.1", port=0, context=self.ctx
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.02},
            daemon=True,
        )
        self.thread.start()
        self.addCleanup(self._stop_server)
        self.port = self.server.server_address[1]

    def _stop_server(self) -> None:
        try:
            self.server.shutdown()
        finally:
            self.server.server_close()
            self.thread.join(timeout=2)

    def _default_rpc(self, method: int, payload_hex: str, timeout: float) -> dict:
        if method == 3:
            return {"ok": True, "response": {"payload_base64": _b64(pack_avc1(PREF_DEFAULTS))}}
        if method in (2, 4):
            return {"ok": True, "response": {"bytes": [0]}}
        return {"ok": False, "error": "rpc_failed", "detail": "unexpected_method"}

    def _fake_rpc(self, *, method: int, payload_hex: str, timeout: float) -> dict:
        self.rpc_calls.append(
            {"method": method, "payload_hex": payload_hex, "timeout": timeout}
        )
        if self.rpc_handler is None:
            return {"ok": False, "error": "timeout", "detail": "timeout"}
        return self.rpc_handler(method, payload_hex, timeout)

    def _fake_runner(self, argv, **kwargs):
        self.runner_calls.append({"argv": list(argv), **kwargs})
        if self.runner_handler is None:
            raise OSError("no runner configured")
        return self.runner_handler(argv, kwargs)

    def _fake_popen(self, argv, **kwargs):
        self.popen_calls.append({"argv": list(argv), "kwargs": dict(kwargs)})
        proc = self.popen_factory(argv, kwargs)
        if isinstance(proc, FakeProc):
            proc._poll = None
        return proc

    def _fake_terminate(self, pid: int, proc) -> None:
        self.terminated.append((pid, proc))
        self.alive_pids.discard(pid)
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass

    # -- HTTP helpers -------------------------------------------------------

    def request(
        self,
        method: str,
        path: str,
        *,
        body=None,
        raw_body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            request_headers = {"Connection": "close"}
            if headers:
                request_headers.update(headers)
            data: bytes | None
            if raw_body is not None:
                data = raw_body
            elif body is not None:
                data = json.dumps(body).encode("utf-8")
                request_headers.setdefault("Content-Type", "application/json")
            else:
                data = None
            conn.request(method, path, body=data, headers=request_headers)
            response = conn.getresponse()
            raw = response.read()
            response_headers = {
                key.lower(): value for key, value in response.getheaders()
            }
            return response.status, response_headers, raw
        finally:
            conn.close()

    def get_json(self, path: str) -> tuple[int, dict[str, str], dict]:
        status, headers, raw = self.request("GET", path)
        return status, headers, json.loads(raw.decode("utf-8"))

    def post_json(self, path: str, body) -> tuple[int, dict[str, str], dict]:
        status, headers, raw = self.request("POST", path, body=body)
        return status, headers, json.loads(raw.decode("utf-8"))

    def write_snapshot(self, data: dict | None = None, directory: Path | None = None) -> Path:
        target_dir = directory or self.out
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / "snapshot_opencode.json"
        target.write_text(
            json.dumps(data if data is not None else _snapshot()), encoding="utf-8"
        )
        return target


class StaticAndRoutingTests(WebUIServerTestBase):
    CORE_IDS = (
        "pill-device",
        "pill-snapshot",
        "pill-service",
        "preview-lens-5h",
        "preview-lens-wk",
        "preview-lens-30d",
        "dial-preview",
        "dial-provider",
        "dial-hero",
        "dial-state",
        "dial-out",
        "dial-reset",
        "dial-wk-bar",
        "dial-wk-text",
        "btn-screenshot",
        "device-shot",
        "screenshot-status",
        "btn-refresh-snapshot",
        "snapshot-error",
        "meta-provider",
        "meta-state",
        "meta-source",
        "meta-observed",
        "meta-sequence",
        "meta-age",
        "window-5h",
        "window-wk",
        "window-30d",
        "win-5h-left",
        "win-5h-used",
        "win-5h-reset",
        "win-wk-left",
        "win-30d-left",
        "remote-lens-5h",
        "remote-lens-wk",
        "remote-lens-30d",
        "remote-main",
        "remote-detail-pulse",
        "remote-detail-ledger",
        "remote-detail-log",
        "remote-hub",
        "remote-about",
        "remote-status",
        "service-status",
        "service-pid",
        "service-log",
        "service-interval",
        "service-source",
        "btn-service-start",
        "btn-service-stop",
        "pref-lang-en",
        "pref-lang-zh",
        "pref-large-type",
        "pref-reduce-motion",
        "pref-aod",
        "pref-show-30d",
        "pref-brightness",
        "pref-volume",
        "pref-tone-relay",
        "pref-tone-soft",
        "pref-haptics-light",
        "pref-haptics-standard",
        "pref-accent-signal",
        "pref-accent-cyan",
        "pref-accent-amber",
        "pref-accent-violet",
        "pref-accent-coral",
        "pref-default-5h",
        "pref-default-wk",
        "pref-default-30d",
        "pref-sound-on",
        "pref-adaptive-chime",
        "pref-haptics-on",
        "pref-dnd",
        "pref-face-dnd",
        "btn-preset-focus",
        "btn-preset-showcase",
        "btn-preset-night",
        "btn-apply-prefs",
        "btn-reload-prefs",
        "btn-reset-defaults",
        "prefs-status",
        "prefs-current",
        "activity-log",
    )

    def test_index_controls_and_no_external_resources(self) -> None:
        status, headers, raw = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["content-type"])
        self.assertIn("no-store", headers["cache-control"])
        self.assertIn("nosniff", headers["x-content-type-options"])
        self.assertIn("content-security-policy", headers)
        self.assertNotIn("access-control-allow-origin", headers)
        html = raw.decode("utf-8")
        self.assertIn("TOKEN DIAL", html)
        self.assertIn("LOCAL CONSOLE", html)
        for element_id in self.CORE_IDS:
            self.assertIn(f'id="{element_id}"', html, element_id)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertNotIn("cdn", html.lower())
        self.assertNotIn("innerHTML", html)

    def test_css_and_js_are_local_and_clean(self) -> None:
        for path, content_type in (
            ("/style.css", "text/css"),
            ("/app.js", "application/javascript"),
        ):
            status, headers, raw = self.request("GET", path)
            self.assertEqual(status, 200, path)
            self.assertIn(content_type, headers["content-type"])
            self.assertIn("no-store", headers["cache-control"])
            text = raw.decode("utf-8")
            self.assertNotIn("http://", text)
            self.assertNotIn("https://", text)
            self.assertNotIn("@import", text)
            self.assertNotIn("eval(", text)
            self.assertNotIn("innerHTML", text)
        status, headers, raw = self.request("GET", "/favicon.ico")
        self.assertEqual(status, 204)
        self.assertEqual(raw, b"")
        self.assertIn("no-store", headers["cache-control"])

    def test_path_traversal_and_unknown_paths_404(self) -> None:
        paths = [
            "/../av_bridge/webui.py",
            "/%2e%2e/av_bridge/webui.py",
            "/%2E%2E%2Fav_bridge%2Fwebui.py",
            "/webui/../app.js",
            "/av_bridge/webui.py",
            "/..%5cav_bridge%5cwebui.py",
            "/nope",
            "/api/unknown",
            "/api/prefs/../../etc/passwd",
            "/static/app.js",
            "/app.js/extra",
        ]
        for path in paths:
            status, headers, raw = self.request("GET", path)
            self.assertEqual(status, 404, path)
            data = json.loads(raw.decode("utf-8"))
            self.assertEqual(data["ok"], False)
            self.assertEqual(data["error"], "not_found")
            self.assertIn("message", data)

    def test_method_not_allowed(self) -> None:
        cases = [
            ("POST", "/api/health", "GET"),
            ("POST", "/api/snapshot", "GET"),
            ("POST", "/api/device", "GET"),
            ("GET", "/api/remote", "POST"),
            ("POST", "/", "GET"),
            ("POST", "/favicon.ico", "GET"),
            ("PUT", "/api/prefs", "GET, POST"),
            ("DELETE", "/api/service", "GET, POST"),
            ("OPTIONS", "/api/prefs", "GET, POST"),
            ("PATCH", "/api/health", "GET"),
        ]
        for method, path, allow in cases:
            status, headers, raw = self.request(method, path)
            self.assertEqual(status, 405, f"{method} {path}")
            self.assertEqual(headers.get("allow"), allow, f"{method} {path}")
            data = json.loads(raw.decode("utf-8"))
            self.assertEqual(data["error"], "method_not_allowed")
        status, _headers, _raw = self.request("DELETE", "/unknown")
        self.assertEqual(status, 404)

    def test_health(self) -> None:
        status, headers, data = self.get_json("/api/health")
        self.assertEqual(status, 200)
        self.assertIn("application/json", headers["content-type"])
        self.assertTrue(data["ok"])
        self.assertEqual(data["version"], "2.5")
        self.assertEqual(data["device_id"], "dev-123")
        self.assertEqual(data["project"], "projects/token_dial")
        self.assertEqual(data["workspace"], str(self.workspace))
        self.assertIn("now", data)
        self.assertIn("T", data["now"])
        self.assertNotIn("access-control-allow-origin", headers)

    def test_body_too_large_413(self) -> None:
        big = json.dumps({"padding": "x" * 20000}).encode("utf-8")
        status, headers, raw = self.request("POST", "/api/prefs", raw_body=big)
        self.assertEqual(status, 413)
        data = json.loads(raw.decode("utf-8"))
        self.assertFalse(data["ok"])
        self.assertEqual(data["error"], "payload_too_large")
        self.assertEqual(self.rpc_calls, [])

    def test_invalid_json_and_body_errors(self) -> None:
        for raw_body, expected in (
            (b"{not json", "invalid_json"),
            (b"[]", "invalid_json"),
            (b"\"text\"", "invalid_json"),
            (b"", "invalid_json"),
            (b"\xff\xfe", "invalid_json"),
        ):
            status, _headers, raw = self.request(
                "POST", "/api/prefs", raw_body=raw_body,
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(status, 400, raw_body)
            data = json.loads(raw.decode("utf-8"))
            self.assertFalse(data["ok"])
            self.assertEqual(data["error"], expected)
        status, _headers, raw = self.request(
            "POST", "/api/prefs", raw_body=b"{}",
            headers={"Content-Length": "not-a-number"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(raw.decode("utf-8"))["error"], "invalid_body")

    def test_sidebar_layout_markup_and_voice_target(self) -> None:
        status, _headers, raw = self.request("GET", "/")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        self.assertIn('name="viewport" content="width=device-width, initial-scale=1"', html)
        self.assertIn('class="skip-link"', html)
        self.assertIn('id="main"', html)
        for element_id in (
            "preview-panel",
            "windows-panel",
            "remote-panel",
            "service-panel",
            "prefs-panel",
            "activity-panel",
            "agents-voice",
            "agents-voice-target",
            "agents-voice-slot",
            "agents-voice-state",
            "agents-voice-meta",
            "btn-screenshot-label",
            "screenshot-empty",
        ):
            self.assertIn(f'id="{element_id}"', html, element_id)
        # Voice target callout sits above the list/composer and labels both
        # prompt targets distinctly (dial voice vs typed prompt).
        self.assertIn("DIAL VOICE TARGET", html)
        self.assertIn("TYPED PROMPT TARGET", html)
        self.assertIn("AGENT DECK", html)
        self.assertLess(html.index('id="agents-voice"'), html.index('id="agents-list"'))
        self.assertLess(html.index('id="agents-voice"'), html.index('id="agents-composer"'))
        # Compact anchor strip + scrollable/focusable window and metadata strips.
        self.assertIn('class="section-nav"', html)
        for anchor in (
            "#preview-panel",
            "#windows-panel",
            "#agents-panel",
            "#remote-panel",
            "#service-panel",
            "#prefs-panel",
            "#activity-panel",
        ):
            self.assertIn(f'href="{anchor}"', html, anchor)
        self.assertIn('class="meta-grid" role="group" aria-label="Snapshot metadata" tabindex="0"', html)
        self.assertIn('class="windows-grid" role="group" aria-label="Snapshot windows" tabindex="0"', html)
        # Capture button keeps an inline icon span next to its text label.
        self.assertIn('id="btn-screenshot"', html)
        self.assertIn("Capture screenshot", html)
        self.assertIn('class="btn-glyph"', html)

    def test_sidebar_assets_responsive_and_voice_rendering(self) -> None:
        status, _headers, css_raw = self.request("GET", "/style.css")
        self.assertEqual(status, 200)
        css = css_raw.decode("utf-8")
        for needle in (
            "@media (max-width: 560px)",
            "@media (max-width: 380px)",
            "prefers-reduced-motion",
            "body.reduce-motion",
            "overflow-x: auto",
            "scroll-snap-type",
            ".section-nav",
            ".agents-voice",
            ".voice-slot",
            ".voice-state-sent",
            ".voice-state-error",
            ".agent-voice-tag",
            ".shot-column",
            ".btn-glyph",
            "--range-fill",
        ):
            self.assertIn(needle, css, needle)
        self.assertNotIn("@import", css)

        status, _headers, js_raw = self.request("GET", "/app.js")
        self.assertEqual(status, 200)
        js = js_raw.decode("utf-8")
        for needle in (
            "renderVoiceTarget",
            "voiceTargetInfo",
            "agents-voice-slot",
            "agents-voice-state",
            "agents-voice-meta",
            "voice-state-",
            "is-voice-target",
            "agent-voice-tag",
            "/api/voice",
            "setScreenshotButton",
            "btn-screenshot-label",
            "has-shot",
            "updateRangeFill",
        ):
            self.assertIn(needle, js, needle)
        for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(unsafe, js, unsafe)

    def test_custom_settings_live_preview_hooks(self) -> None:
        status, _headers, raw = self.request("GET", "/")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        for needle in (
            'id="dial-reset-label"',
            'id="prefs-note"',
            "panel AOD not wired",
            "no mic analysis",
        ):
            self.assertIn(needle, html, needle)

        status, _headers, css_raw = self.request("GET", "/style.css")
        self.assertEqual(status, 200)
        css = css_raw.decode("utf-8")
        for needle in (
            "brightness(var(--preview-brightness, 1))",
            "transition: filter",
            ".prefs-note",
        ):
            self.assertIn(needle, css, needle)

        status, _headers, js_raw = self.request("GET", "/app.js")
        self.assertEqual(status, 200)
        js = js_raw.decode("utf-8")
        for needle in (
            "--preview-brightness",
            "is-large-type",
            "syncFormDerived",
            "captureScreenshot()",
            "Unsaved changes",
        ):
            self.assertIn(needle, js, needle)

    def test_custom_settings_panel_localizes_with_language(self) -> None:
        status, _headers, raw = self.request("GET", "/")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        for needle in (
            'data-i18n="prefs.title"',
            'data-i18n="prefs.lang"',
            'data-i18n="prefs.note"',
            'data-i18n="prefs.apply"',
            'data-i18n-aria="prefs.aria.brightness_dec"',
        ):
            self.assertIn(needle, html, needle)

        status, _headers, js_raw = self.request("GET", "/app.js")
        self.assertEqual(status, 200)
        js = js_raw.decode("utf-8")
        for needle in (
            "const PANEL_ZH",
            "applyPanelLanguage",
            "panelText",
            "document.documentElement.lang",
            "自定义设置",
            "未应用更改",
            "已读取设备偏好",
        ):
            self.assertIn(needle, js, needle)
        for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(unsafe, js, unsafe)

        status, _headers, css_raw = self.request("GET", "/style.css")
        self.assertEqual(status, 200)
        css = css_raw.decode("utf-8")
        self.assertIn('html[lang="zh-CN"] #prefs-panel', css)
        self.assertIn("font-family: var(--font-cjk)", css)
        self.assertNotIn("@import", css)

    def test_design_study_page_and_assets_are_local_and_csp_safe(self) -> None:
        status, headers, raw = self.request("GET", "/design")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["content-type"])
        self.assertIn("no-store", headers["cache-control"])
        self.assertIn("content-security-policy", headers)
        html = raw.decode("utf-8")
        for needle in (
            "TOKEN DIAL // DESIGN STUDY",
            'id="boot-canvas"',
            'id="standby-canvas"',
            "ZERO SWEEP",
            "NIGHT DIAL",
            "CONCEPT SIMULATION",
            "CONCEPT A",
            "FULL · DIM",
            "LITE · AOD",
            "SLEEP",
        ):
            self.assertIn(needle, html, needle)
        self.assertIn('href="design.css"', html)
        self.assertIn('src="design.js"', html)
        self.assertNotIn("<script>", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)

        status, headers, raw = self.request("GET", "/design.css")
        self.assertEqual(status, 200)
        self.assertIn("text/css", headers["content-type"])
        self.assertIn("content-security-policy", headers)
        css = raw.decode("utf-8")
        for needle in (".lab-tabs", ".device-screen", ".phase-list", ".swatch"):
            self.assertIn(needle, css, needle)
        self.assertNotIn("@import", css)
        self.assertNotIn("http://", css)
        self.assertNotIn("https://", css)

        status, headers, raw = self.request("GET", "/design.js")
        self.assertEqual(status, 200)
        self.assertIn("application/javascript", headers["content-type"])
        self.assertIn("content-security-policy", headers)
        js = raw.decode("utf-8")
        for needle in (
            "ZERO SWEEP",
            "NIGHT DIAL",
            "drawBootPlate",
            "drawProbe",
            "renderStandby",
            "SHIFT_PHASES",
            "LIVE",
            "UNPAIRED",
            "requestAnimationFrame",
        ):
            self.assertIn(needle, js, needle)
        for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML",
                       "document.write", "eval(", "http://", "https://"):
            self.assertNotIn(unsafe, js, unsafe)


class SnapshotApiTests(WebUIServerTestBase):
    def test_snapshot_success_trimmed_and_safe(self) -> None:
        data = _snapshot()
        data["api_key"] = "SNAPSHOT_SECRET_TOKEN"
        data["bridge"]["credential"] = "SNAPSHOT_SECRET_TOKEN"
        data["windows"][0]["raw_secret"] = "SNAPSHOT_SECRET_TOKEN"
        self.write_snapshot(data)
        status, headers, raw = self.request("GET", "/api/snapshot")
        self.assertEqual(status, 200)
        self.assertNotIn(b"SNAPSHOT_SECRET_TOKEN", raw)
        payload = json.loads(raw.decode("utf-8"))
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["age_seconds"], 161)
        snapshot = payload["snapshot"]
        self.assertEqual(snapshot["provider"], "opencode")
        self.assertEqual(snapshot["agent_label"], "OPENCODE")
        self.assertEqual(snapshot["state"], "normal")
        self.assertEqual(snapshot["source"], "official")
        self.assertEqual(snapshot["raw_source"], "opencode_go.usage")
        self.assertEqual(snapshot["master_window_id"], "five_hour")
        self.assertEqual(snapshot["observed_at"], OBSERVED)
        self.assertEqual(snapshot["sequence"], 4)
        self.assertEqual(len(snapshot["windows"]), 3)
        for window in snapshot["windows"]:
            self.assertEqual(
                set(window.keys()),
                {"id", "role", "label", "used_pct", "left_pct", "resets_at"},
            )
        self.assertEqual([w["left_pct"] for w in snapshot["windows"]], [72, 35, 57])
        self.assertEqual([w["used_pct"] for w in snapshot["windows"]], [28, 65, 43])
        self.assertEqual(snapshot["pace"]["status"], "cruise")
        self.assertIn("eta_minutes", snapshot["pace"])
        self.assertEqual(snapshot["ledger"]["period"], "five_hour")
        self.assertNotIn("api_key", snapshot)
        self.assertNotIn("bridge", snapshot)
        self.assertNotIn("access-control-allow-origin", headers)

    def test_snapshot_fallback_and_priority(self) -> None:
        fallback_snap = _snapshot()
        fallback_snap["sequence"] = 3
        self.write_snapshot(fallback_snap, directory=self.fallback)
        status, _headers, data = self.get_json("/api/snapshot")
        self.assertEqual(status, 200)
        self.assertEqual(data["snapshot"]["sequence"], 3)
        out_snap = _snapshot()
        out_snap["sequence"] = 7
        self.write_snapshot(out_snap, directory=self.out)
        status, _headers, data = self.get_json("/api/snapshot")
        self.assertEqual(status, 200)
        self.assertEqual(data["snapshot"]["sequence"], 7)

    def test_snapshot_missing_and_corrupt(self) -> None:
        status, headers, data = self.get_json("/api/snapshot")
        self.assertEqual(status, 503)
        self.assertFalse(data["ok"])
        self.assertEqual(data["error"], "snapshot_missing")
        self.assertIn("message", data)
        target = self.out / "snapshot_opencode.json"
        for content in ("{bad json", "[]", "null", json.dumps({"no_windows": True})):
            target.write_text(content, encoding="utf-8")
            status, _headers, data = self.get_json("/api/snapshot")
            self.assertEqual(status, 503, content)
            self.assertEqual(data["error"], "snapshot_missing")

    def test_snapshot_loader_injection(self) -> None:
        self.ctx.snapshot_loader = lambda ctx: _snapshot()
        status, _headers, data = self.get_json("/api/snapshot")
        self.assertEqual(status, 200)
        self.assertEqual(data["snapshot"]["sequence"], 4)
        self.ctx.snapshot_loader = lambda ctx: None
        status, _headers, data = self.get_json("/api/snapshot")
        self.assertEqual(status, 503)
        self.assertEqual(data["error"], "snapshot_missing")


class DeviceApiTests(WebUIServerTestBase):
    def _device_envelope(self, **device_extra) -> str:
        device = {
            "device_id": "dev-123",
            "boot_id": "boot-abc",
            "app_version": "0.9.0",
            "firmware_mode": "normal",
            "crash_count": 0,
            "stale": False,
            "secret_field": "DEVICE_SECRET_TOKEN",
            **device_extra,
        }
        return json.dumps(
            {
                "ok": True,
                "command": "device-status",
                "gateway_started": False,
                "log": "C:/secret/path/gateway.log",
                "device_id": "dev-123",
                "boot_id": "boot-abc",
                "device": device,
            }
        )

    def test_device_success_trimmed(self) -> None:
        self.runner_handler = lambda argv, kwargs: _completed(0, self._device_envelope())
        status, headers, raw = self.request("GET", "/api/device")
        self.assertEqual(status, 200)
        self.assertNotIn(b"DEVICE_SECRET_TOKEN", raw)
        self.assertNotIn(b"secret/path", raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertTrue(data["ok"])
        self.assertEqual(data["app_version"], "0.9.0")
        self.assertEqual(data["boot_id"], "boot-abc")
        self.assertEqual(data["crash_count"], 0)
        self.assertEqual(data["firmware_mode"], "normal")
        self.assertEqual(data["device_id"], "dev-123")
        self.assertIs(data["online"], True)
        self.assertEqual(
            set(data.keys()),
            {"ok", "app_version", "boot_id", "crash_count", "firmware_mode", "device_id", "online"},
        )
        call = self.runner_calls[0]
        self.assertEqual(call["timeout"], 15.0)
        self.assertEqual(
            call["argv"],
            webui.build_device_command(self.ctx, python="python"),
        )
        self.assertIn("device-status", call["argv"])
        self.assertIn("--project", call["argv"])
        self.assertIn("--device-id", call["argv"])

    def test_device_online_derivation(self) -> None:
        self.runner_handler = lambda argv, kwargs: _completed(
            0, self._device_envelope(stale=True)
        )
        status, _headers, data = self.get_json("/api/device")
        self.assertEqual(status, 200)
        self.assertIs(data["online"], False)
        self.runner_handler = lambda argv, kwargs: _completed(
            0,
            json.dumps(
                {
                    "ok": True,
                    "device": {
                        "device_id": "dev-123",
                        "boot_id": "b",
                        "app_version": "0.9.0",
                        "firmware_mode": "normal",
                    },
                }
            ),
        )
        status, _headers, data = self.get_json("/api/device")
        self.assertEqual(status, 200)
        self.assertIs(data["online"], True)
        self.assertIsNone(data["crash_count"])

    def test_device_failures_sanitized(self) -> None:
        secret = "SECRET_DEVICE_TOKEN_ABC"
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            handlers = [
                lambda argv, kwargs: _completed(2, "", "stderr " + secret),
                lambda argv, kwargs: _completed(0, "not json", ""),
                lambda argv, kwargs: _completed(0, json.dumps({"ok": False, "error": "no"}), ""),
            ]

            def timeout_handler(argv, kwargs):
                raise subprocess.TimeoutExpired(argv, 15)

            handlers.append(timeout_handler)

            def os_handler(argv, kwargs):
                raise OSError("spawn " + secret)

            handlers.append(os_handler)
            for handler in handlers:
                self.runner_handler = handler
                status, _headers, raw = self.request("GET", "/api/device")
                self.assertEqual(status, 503)
                self.assertNotIn(secret.encode(), raw)
                data = json.loads(raw.decode("utf-8"))
                self.assertFalse(data["ok"])
                self.assertEqual(data["error"], "device_unavailable")
                self.assertIn("detail", data)
                self.assertIn("message", data)

    def test_device_loader_injection_and_redaction(self) -> None:
        secret = "SECRET_LOADER_TOKEN_ABC"
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            self.ctx.device_loader = lambda ctx: {
                "app_version": "0.9.0",
                "boot_id": "boot-1",
                "crash_count": 2,
                "firmware_mode": "normal",
                "device_id": "dev-123",
                "online": True,
            }
            status, _headers, data = self.get_json("/api/device")
            self.assertEqual(status, 200)
            self.assertEqual(data["crash_count"], 2)

            def raise_loader(ctx):
                raise RuntimeError("failed " + secret)

            self.ctx.device_loader = raise_loader
            status, _headers, raw = self.request("GET", "/api/device")
            self.assertEqual(status, 503)
            self.assertNotIn(secret.encode(), raw)
            self.assertTrue(json.loads(raw.decode("utf-8"))["detail"].startswith("failed"))


class PrefsApiTests(WebUIServerTestBase):
    def test_prefs_get_success(self) -> None:
        prefs = {
            **PREF_DEFAULTS,
            "lang": 1,
            "brightness": 90,
            "accent_theme": 2,
            "show_30d": False,
            "default_lens": 1,
        }
        self.rpc_handler = lambda method, payload_hex, timeout: {
            "ok": True,
            "response": {"payload_base64": _b64(pack_avc1(prefs))},
        }
        status, headers, data = self.get_json("/api/prefs")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["prefs"]["lang"], 1)
        self.assertEqual(data["prefs"]["brightness"], 90)
        self.assertEqual(data["prefs"]["accent_theme"], 2)
        self.assertEqual(data["prefs"]["accent_name"], "AMBER")
        self.assertIs(data["prefs"]["show_30d"], False)
        self.assertEqual(data["prefs"]["default_lens"], 1)
        for field in PREF_FIELDS:
            self.assertIn(field, data["prefs"])
        self.assertEqual(len(self.rpc_calls), 1)
        self.assertEqual(self.rpc_calls[0]["method"], 3)
        self.assertEqual(self.rpc_calls[0]["payload_hex"], "")
        self.assertIn("no-store", headers["cache-control"])
        self.assertEqual(self.ctx.prefs_cache["accent_theme"], 2)

    def test_prefs_get_via_default_runner_argv(self) -> None:
        self.ctx.rpc_sender = None
        prefs = {**PREF_DEFAULTS, "accent_theme": 1}
        envelope = {
            "ok": True,
            "command": "rpc",
            "status": "succeeded",
            "response": {"payload_base64": _b64(pack_avc1(prefs))},
        }
        self.runner_handler = lambda argv, kwargs: _completed(0, json.dumps(envelope))
        status, _headers, data = self.get_json("/api/prefs")
        self.assertEqual(status, 200)
        self.assertEqual(data["prefs"]["accent_name"], "CYAN")
        argv = self.runner_calls[0]["argv"]
        self.assertEqual(argv, webui.build_rpc_command(self.ctx, 3, "", python="python"))
        self.assertIn("--payload-hex", argv)
        self.assertEqual(argv[argv.index("--payload-hex") + 1], "")
        self.assertEqual(argv[argv.index("0x2001") + 1], "3")

    def test_prefs_get_errors(self) -> None:
        cases = [
            ({"ok": False, "error": "timeout", "detail": "timeout"}, "rpc_timeout"),
            ({"ok": False, "error": "rpc_failed", "detail": "bad"}, "rpc_failed"),
            ({"ok": True, "response": {"bytes": [1]}}, "rpc_invalid_payload"),
            ({"ok": True, "response": {"bytes": list(b"AVC2" + bytes(20))}}, "rpc_invalid_payload"),
            ({"ok": True, "response": {}}, "rpc_invalid_response"),
        ]
        for result, expected in cases:
            self.rpc_handler = lambda method, payload_hex, timeout, r=result: r
            status, _headers, data = self.get_json("/api/prefs")
            self.assertEqual(status, 502, expected)
            self.assertFalse(data["ok"])
            self.assertEqual(data["error"], expected)
            self.assertIn("detail", data)

    def test_prefs_post_full_with_cache(self) -> None:
        self.ctx.prefs_cache = {**PREF_DEFAULTS, "brightness": 90}
        body = {
            **PREF_DEFAULTS,
            "lang": 1,
            "brightness": 80,
            "sound_volume": 50,
            "accent_theme": 4,
            "show_30d": False,
            "default_lens": 2,
        }
        status, _headers, data = self.post_json("/api/prefs", body)
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["prefs"]["accent_name"], "CORAL")
        self.assertEqual(data["prefs"]["show_30d"], False)
        self.assertEqual(len(self.rpc_calls), 1)
        call = self.rpc_calls[0]
        self.assertEqual(call["method"], 2)
        self.assertEqual(bytes.fromhex(call["payload_hex"]), pack_avc1(body))
        self.assertEqual(len(bytes.fromhex(call["payload_hex"])), 24)
        self.assertEqual(self.ctx.prefs_cache["accent_theme"], 4)

    def test_prefs_post_partial_merges_cached_current(self) -> None:
        self.ctx.prefs_cache = {
            **PREF_DEFAULTS,
            "brightness": 90,
            "accent_theme": 2,
            "show_30d": False,
            "default_lens": 1,
            "lang": 1,
        }
        status, _headers, data = self.post_json("/api/prefs", {"brightness": 80})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["prefs"]["brightness"], 80)
        self.assertEqual(data["prefs"]["accent_theme"], 2)
        self.assertEqual(data["prefs"]["accent_name"], "AMBER")
        self.assertEqual(data["prefs"]["show_30d"], False)
        self.assertEqual(data["prefs"]["default_lens"], 1)
        self.assertEqual(data["prefs"]["lang"], 1)
        self.assertEqual(len(self.rpc_calls), 1)
        self.assertEqual(self.rpc_calls[0]["method"], 2)
        captured = bytes.fromhex(self.rpc_calls[0]["payload_hex"])
        sent = unpack_avc1(captured)
        self.assertEqual(sent["brightness"], 80)
        self.assertEqual(sent["accent_theme"], 2)
        self.assertEqual(sent["show_30d"], False)
        self.assertEqual(sent["default_lens"], 1)

    def test_prefs_post_without_cache_fetches_current(self) -> None:
        current = {**PREF_DEFAULTS, "brightness": 70, "accent_theme": 3}

        def handler(method, payload_hex, timeout):
            if method == 3:
                return {"ok": True, "response": {"payload_base64": _b64(pack_avc1(current))}}
            return {"ok": True, "response": {"bytes": [0]}}

        self.rpc_handler = handler
        status, _headers, data = self.post_json("/api/prefs", {"lang": 1})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual([c["method"] for c in self.rpc_calls], [3, 2])
        sent = unpack_avc1(bytes.fromhex(self.rpc_calls[1]["payload_hex"]))
        self.assertEqual(sent["lang"], 1)
        self.assertEqual(sent["brightness"], 70)
        self.assertEqual(sent["accent_theme"], 3)

    def test_prefs_post_without_cache_and_get_fails_uses_defaults(self) -> None:
        def handler(method, payload_hex, timeout):
            if method == 3:
                return {"ok": False, "error": "timeout", "detail": "timeout"}
            return {"ok": True, "response": {"bytes": [0]}}

        self.rpc_handler = handler
        status, _headers, data = self.post_json("/api/prefs", {"brightness": 80})
        self.assertEqual(status, 200)
        sent = unpack_avc1(bytes.fromhex(self.rpc_calls[1]["payload_hex"]))
        self.assertEqual(sent, unpack_avc1(pack_avc1({**PREF_DEFAULTS, "brightness": 80})))
        self.assertEqual([c["method"] for c in self.rpc_calls], [3, 2])

    def test_prefs_post_rejected_409(self) -> None:
        self.ctx.prefs_cache = {**PREF_DEFAULTS, "brightness": 90}
        self.rpc_handler = lambda method, payload_hex, timeout: {
            "ok": True,
            "response": {"bytes": [1]},
        }
        status, _headers, data = self.post_json("/api/prefs", {"brightness": 80})
        self.assertEqual(status, 409)
        self.assertFalse(data["ok"])
        self.assertEqual(data["error"], "rpc_rejected")
        self.assertEqual(data["detail"], "status_0x01")
        self.assertEqual(data["status"], 1)
        self.assertEqual(self.ctx.prefs_cache["brightness"], 90)

    def test_prefs_post_validation_400(self) -> None:
        bad_bodies = [
            {"brightness": 5},
            {"brightness": 101},
            {"brightness": True},
            {"brightness": "90"},
            {"accent_theme": 9},
            {"accent_theme": -1},
            {"show_30d": 2},
            {"default_lens": 3},
            {"unknown_field": 1},
            {"accent_name": "SIGNAL"},
            {},
        ]
        print_bad = bad_bodies[:-1]
        for body in print_bad:
            self.rpc_calls.clear()
            status, _headers, data = self.post_json("/api/prefs", body)
            self.assertEqual(status, 400, body)
            self.assertFalse(data["ok"])
            self.assertEqual(data["error"], "invalid_prefs")
            self.assertIn("message", data)
            self.assertEqual(self.rpc_calls, [])
        # empty object is a valid no-op patch (merged from current) and is sent
        self.ctx.prefs_cache = dict(PREF_DEFAULTS)
        self.rpc_calls.clear()
        status, _headers, data = self.post_json("/api/prefs", {})
        self.assertEqual(status, 200)
        self.assertEqual(self.rpc_calls[0]["method"], 2)

    def test_prefs_post_rpc_failure(self) -> None:
        self.ctx.prefs_cache = {**PREF_DEFAULTS}
        self.rpc_handler = lambda method, payload_hex, timeout: {
            "ok": False,
            "error": "timeout",
            "detail": "timeout",
        }
        status, _headers, data = self.post_json("/api/prefs", {"brightness": 80})
        self.assertEqual(status, 502)
        self.assertEqual(data["error"], "rpc_timeout")

    def test_prefs_post_empty_status_response(self) -> None:
        self.ctx.prefs_cache = {**PREF_DEFAULTS}
        self.rpc_handler = lambda method, payload_hex, timeout: {
            "ok": True,
            "response": {"bytes": []},
        }
        # bytes [] is treated as missing response bytes
        status, _headers, data = self.post_json("/api/prefs", {"brightness": 80})
        self.assertEqual(status, 502)
        self.assertEqual(data["error"], "rpc_invalid_response")


class RemoteApiTests(WebUIServerTestBase):
    def _last_payload_hex(self) -> str:
        self.assertEqual(self.rpc_calls[-1]["method"], 4)
        return self.rpc_calls[-1]["payload_hex"]

    def test_remote_lens_payloads(self) -> None:
        for lens, expected in ((0, "01000000"), (1, "01010000"), (2, "01020000")):
            self.rpc_calls.clear()
            status, _headers, data = self.post_json(
                "/api/remote", {"action": "lens", "lens": lens}
            )
            self.assertEqual(status, 200)
            self.assertEqual(data, {"ok": True, "accepted": True})
            self.assertEqual(self._last_payload_hex(), expected)

    def test_remote_screen_payloads(self) -> None:
        cases = [
            ({"action": "screen", "screen": "main"}, "02000000"),
            ({"action": "screen", "screen": "detail"}, "03000000"),
            ({"action": "screen", "screen": "detail", "tab": 0}, "03000000"),
            ({"action": "screen", "screen": "detail", "tab": 1}, "03010000"),
            ({"action": "screen", "screen": "detail", "tab": 2}, "03020000"),
            ({"action": "screen", "screen": "hub"}, "04000000"),
            ({"action": "screen", "screen": "about"}, "05000000"),
        ]
        for body, expected in cases:
            self.rpc_calls.clear()
            status, _headers, data = self.post_json("/api/remote", body)
            self.assertEqual(status, 200, body)
            self.assertTrue(data["ok"])
            self.assertTrue(data["accepted"])
            self.assertEqual(self._last_payload_hex(), expected, body)
            self.assertEqual(len(bytes.fromhex(expected)), 4)

    def test_remote_rejected_and_rpc_failure(self) -> None:
        self.rpc_handler = lambda method, payload_hex, timeout: {
            "ok": True,
            "response": {"bytes": [1]},
        }
        status, _headers, data = self.post_json(
            "/api/remote", {"action": "lens", "lens": 1}
        )
        self.assertEqual(status, 409)
        self.assertFalse(data["ok"])
        self.assertEqual(data["error"], "rpc_rejected")
        self.assertEqual(data["status"], 1)
        self.rpc_handler = lambda method, payload_hex, timeout: {
            "ok": False,
            "error": "timeout",
            "detail": "timeout",
        }
        status, _headers, data = self.post_json(
            "/api/remote", {"action": "screen", "screen": "main"}
        )
        self.assertEqual(status, 502)
        self.assertEqual(data["error"], "rpc_timeout")

    def test_remote_invalid_bodies_400(self) -> None:
        bad_bodies = [
            {"action": "lens", "lens": 3},
            {"action": "lens", "lens": True},
            {"action": "lens"},
            {"action": "screen", "screen": "settings"},
            {"action": "screen", "screen": "detail", "tab": 5},
            {"action": "unknown"},
            {},
        ]
        for body in bad_bodies:
            self.rpc_calls.clear()
            status, _headers, data = self.post_json("/api/remote", body)
            self.assertEqual(status, 400, body)
            self.assertFalse(data["ok"])
            self.assertEqual(data["error"], "invalid_action")
            self.assertEqual(self.rpc_calls, [])


class ServiceApiTests(WebUIServerTestBase):
    def test_service_initial_stopped(self) -> None:
        status, _headers, data = self.get_json("/api/service")
        self.assertEqual(status, 200)
        self.assertEqual(
            data,
            {
                "ok": True,
                "running": False,
                "pid": None,
                "interval": None,
                "source": None,
                "managed_by_webui": False,
                "log_tail": [],
            },
        )

    def test_external_service_blocks_start_and_stop(self) -> None:
        ext_pid = self.out / "push_service.pid"
        ext_pid.write_text("4321\n", encoding="utf-8")
        self.alive_pids.add(4321)
        status, _headers, data = self.get_json("/api/service")
        self.assertEqual(status, 200)
        self.assertTrue(data["running"])
        self.assertEqual(data["pid"], 4321)
        self.assertFalse(data["managed_by_webui"])

        status, _headers, data = self.post_json("/api/service", {"action": "start"})
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "external_service_running")
        self.assertFalse(data["ok"])
        self.assertEqual(self.popen_calls, [])

        status, _headers, data = self.post_json("/api/service", {"action": "stop"})
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "external_service_running")
        self.assertEqual(self.terminated, [])
        self.assertEqual(ext_pid.read_text(encoding="utf-8").strip(), "4321")

    def test_start_and_stop_own_child(self) -> None:
        proc_holder: list[FakeProc] = []

        def factory(argv, kwargs):
            proc = FakeProc(5555)
            proc_holder.append(proc)
            return proc

        self.popen_factory = factory
        status, _headers, data = self.post_json(
            "/api/service", {"action": "start", "interval": 6, "source": "opencode"}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertTrue(data["running"])
        self.assertTrue(data["managed_by_webui"])
        self.assertEqual(data["pid"], 5555)
        self.assertEqual(data["interval"], 6.0)
        self.assertEqual(data["source"], "opencode")
        self.assertEqual(len(self.popen_calls), 1)
        argv = self.popen_calls[0]["argv"]
        self.assertEqual(
            argv,
            webui.build_push_service_command(self.ctx, 6.0, "opencode"),
        )
        self.assertIn("av_bridge.push_service", argv)
        self.assertEqual(argv[argv.index("--source") + 1], "opencode")
        self.assertEqual(argv[argv.index("--interval") + 1], "6")
        self.assertEqual(argv[argv.index("--project") + 1], "projects/token_dial")
        self.assertEqual(argv[argv.index("--workspace") + 1], str(self.workspace))
        self.assertEqual(argv[argv.index("--device-id") + 1], "dev-123")
        self.assertEqual(argv[argv.index("--out") + 1], str(self.out))
        self.assertEqual(
            argv[argv.index("--state-file") + 1],
            str(self.out / ".push_sequence.json"),
        )
        self.assertIn("env", self.popen_calls[0]["kwargs"])
        kwargs = self.popen_calls[0]["kwargs"]
        self.assertEqual(Path(kwargs["stdout"].name), self.out / "webui_push_service.log")
        # fake Popen closed its log handle; check log file exists and pid file written
        self.assertEqual(
            (self.out / "webui_push_service.pid").read_text(encoding="utf-8").strip(),
            "5555",
        )

        status, _headers, data = self.post_json("/api/service", {"action": "start"})
        self.assertEqual(status, 409)
        self.assertEqual(data["error"], "service_already_running")
        self.assertEqual(len(self.popen_calls), 1)

        status, _headers, data = self.post_json("/api/service", {"action": "stop"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertFalse(data["running"])
        self.assertFalse(data["managed_by_webui"])
        self.assertTrue(data["stopped"])
        self.assertEqual(len(self.terminated), 1)
        self.assertEqual(self.terminated[0][0], 5555)
        self.assertIs(self.terminated[0][1], proc_holder[0])
        self.assertTrue(proc_holder[0].waited)
        self.assertFalse((self.out / "webui_push_service.pid").exists())

        status, _headers, data = self.post_json("/api/service", {"action": "stop"})
        self.assertEqual(status, 200)
        self.assertFalse(data["stopped"])
        self.assertEqual(len(self.terminated), 1)
        status, _headers, data = self.get_json("/api/service")
        self.assertFalse(data["running"])

    def test_service_log_tail_sanitized(self) -> None:
        secret = "SUPERSECRET_LOG_TOKEN_123"
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            log_path = self.out / "webui_push_service.log"
            lines = []
            for i in range(60):
                lines.append(
                    f"2026-12-22T12:00:{i:02d}Z source=opencode seq={i} provider=opencode state=normal hero=72 week=35 sent=ok"
                )
            lines[30] = "line with " + secret + " and control \x07\x01 and " + ("x" * 400)
            log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            status, _headers, data = self.get_json("/api/service")
            self.assertEqual(status, 200)
            tail = data["log_tail"]
            self.assertEqual(len(tail), 40)
            self.assertIn("seq=20 ", tail[0])
            self.assertIn("seq=59", tail[-1])
            joined = "\n".join(tail)
            self.assertNotIn(secret, joined)
            self.assertNotIn("\x07", joined)
            self.assertNotIn("\x01", joined)
            for line in tail:
                self.assertLessEqual(len(line), 240)

    def test_service_stale_pid_files(self) -> None:
        (self.out / "webui_push_service.pid").write_text("9999\n", encoding="utf-8")
        (self.out / "push_service.pid").write_text("8888\n", encoding="utf-8")
        status, _headers, data = self.get_json("/api/service")
        self.assertEqual(status, 200)
        self.assertFalse(data["running"])
        self.assertFalse(data["managed_by_webui"])
        self.assertFalse((self.out / "webui_push_service.pid").exists())
        self.assertTrue((self.out / "push_service.pid").exists())

    def test_service_adopts_own_pid_file(self) -> None:
        own_pid = self.out / "webui_push_service.pid"
        own_pid.write_text("7777\n", encoding="utf-8")
        self.alive_pids.add(7777)
        status, _headers, data = self.get_json("/api/service")
        self.assertEqual(status, 200)
        self.assertTrue(data["running"])
        self.assertTrue(data["managed_by_webui"])
        self.assertEqual(data["pid"], 7777)
        status, _headers, data = self.post_json("/api/service", {"action": "stop"})
        self.assertEqual(status, 200)
        self.assertTrue(data["stopped"])
        self.assertEqual(self.terminated[0][0], 7777)
        self.assertFalse(own_pid.exists())
        self.assertFalse(data["running"])

    def test_service_exited_child_detected(self) -> None:
        proc = FakeProc(5555)
        proc._poll = 1
        self.ctx.service_proc = proc
        (self.out / "webui_push_service.pid").write_text("5555\n", encoding="utf-8")
        status, _headers, data = self.get_json("/api/service")
        self.assertEqual(status, 200)
        self.assertFalse(data["running"])
        self.assertIsNone(self.ctx.service_proc)
        self.assertFalse((self.out / "webui_push_service.pid").exists())

    def test_service_validation_400(self) -> None:
        bad_bodies = [
            {"action": "start", "interval": 1},
            {"action": "start", "interval": 13},
            {"action": "start", "interval": "4"},
            {"action": "start", "interval": True},
            {"action": "start", "interval": None},
            {"action": "start", "source": "claude"},
            {"action": "restart"},
            {"action": None},
            {},
        ]
        for body in bad_bodies:
            status, _headers, data = self.post_json("/api/service", body)
            self.assertEqual(status, 400, body)
            self.assertFalse(data["ok"])
            self.assertIn(data["error"], {"invalid_interval", "invalid_source", "invalid_action"})
            self.assertEqual(self.popen_calls, [])
        status, _headers, data = self.post_json("/api/service", {"action": "start", "interval": 2})
        self.assertEqual(status, 200)
        self.assertEqual(data["interval"], 2.0)

    def test_external_log_tail_used_when_external_running(self) -> None:
        (self.out / "push_service.pid").write_text("4321\n", encoding="utf-8")
        self.alive_pids.add(4321)
        (self.out / "push_service.log").write_text("external line 1\nexternal line 2\n", encoding="utf-8")
        status, _headers, data = self.get_json("/api/service")
        self.assertEqual(status, 200)
        self.assertEqual(data["log_tail"], ["external line 1", "external line 2"])


class ScreenshotApiTests(WebUIServerTestBase):
    def test_screenshot_success(self) -> None:
        def runner(argv, kwargs):
            target = Path(argv[argv.index("screenshot") + 1])
            target.write_bytes(PNG_BYTES)
            return _completed(
                0,
                json.dumps(
                    {
                        "ok": True,
                        "command": "screenshot",
                        "capture": {
                            "path": str(target),
                            "bytes": len(PNG_BYTES),
                            "content_type": "image/png",
                        },
                    }
                ),
            )

        self.runner_handler = runner
        status, headers, raw = self.request("GET", "/api/screenshot")
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "image/png")
        self.assertIn("no-store", headers["cache-control"])
        self.assertEqual(raw, PNG_BYTES)
        call = self.runner_calls[0]
        self.assertEqual(call["timeout"], 30.0)
        expected_target = (self.out / "webui_device_screenshot.png").resolve()
        self.assertEqual(
            call["argv"],
            webui.build_screenshot_command(self.ctx, expected_target, python="python"),
        )
        self.assertEqual(call["argv"][call["argv"].index("screenshot") + 1], str(expected_target))
        self.assertTrue(expected_target.is_file())

    def test_screenshot_retries_transient_0x103(self) -> None:
        calls = {"n": 0}
        lock = self.out / "device_quiet.lock"

        def runner(argv, kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return _completed(
                    2,
                    json.dumps(
                        {
                            "error": {
                                "code": "device_request_failed",
                                "message": "device error 0x00000103",
                            },
                            "http_status": 409,
                        }
                    ),
                    "",
                )
            target = Path(argv[argv.index("screenshot") + 1])
            target.write_bytes(PNG_BYTES)
            return _completed(
                0,
                json.dumps(
                    {
                        "ok": True,
                        "command": "screenshot",
                        "capture": {"path": str(target), "bytes": len(PNG_BYTES)},
                    }
                ),
            )

        self.runner_handler = runner
        with mock.patch.dict(os.environ, {"TOKEN_DIAL_QUIET_LOCK": str(lock)}):
            status, _headers, raw = self.request("GET", "/api/screenshot")
        self.assertEqual(status, 200)
        self.assertEqual(raw, PNG_BYTES)
        self.assertEqual(calls["n"], 2)
        self.assertFalse(lock.exists())

    def test_screenshot_failures_503(self) -> None:
        secret = "SECRET_SHOT_TOKEN_ABC"
        target = self.out / "webui_device_screenshot.png"
        target.write_bytes(PNG_BYTES)  # stale file must not be returned on failure
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            handlers = [
                lambda argv, kwargs: _completed(2, "", "stderr " + secret),
                lambda argv, kwargs: _completed(0, "not json", ""),
                lambda argv, kwargs: _completed(0, json.dumps({"ok": False}), ""),
                lambda argv, kwargs: _completed(0, json.dumps({"ok": True}), ""),
            ]
            for handler in handlers:
                target.write_bytes(PNG_BYTES)
                self.runner_handler = handler
                status, _headers, raw = self.request("GET", "/api/screenshot")
                self.assertEqual(status, 503)
                self.assertNotIn(secret.encode(), raw)
                data = json.loads(raw.decode("utf-8"))
                self.assertFalse(data["ok"])
                self.assertEqual(data["error"], "screenshot_failed")
                self.assertIn("detail", data)

            def timeout_handler(argv, kwargs):
                raise subprocess.TimeoutExpired(argv, 30)

            self.runner_handler = timeout_handler
            status, _headers, data = self.get_json("/api/screenshot")
            self.assertEqual(status, 503)
            self.assertEqual(data["detail"], "timeout")

            def non_png(argv, kwargs):
                Path(argv[argv.index("screenshot") + 1]).write_bytes(b"not a png")
                return _completed(0, json.dumps({"ok": True}))

            self.runner_handler = non_png
            status, _headers, raw = self.request("GET", "/api/screenshot")
            self.assertEqual(status, 503)
            self.assertEqual(json.loads(raw.decode("utf-8"))["detail"], "invalid_png")

            def wrong_size(argv, kwargs):
                Path(argv[argv.index("screenshot") + 1]).write_bytes(PNG_BYTES)
                return _completed(
                    0,
                    json.dumps({"ok": True, "capture": {"bytes": len(PNG_BYTES) + 5}}),
                )

            self.runner_handler = wrong_size
            status, _headers, raw = self.request("GET", "/api/screenshot")
            self.assertEqual(status, 503)
            self.assertEqual(json.loads(raw.decode("utf-8"))["detail"], "screenshot_incomplete")

            # valid png but empty file
            def empty_file(argv, kwargs):
                Path(argv[argv.index("screenshot") + 1]).write_bytes(b"")
                return _completed(0, json.dumps({"ok": True}))

            self.runner_handler = empty_file
            status, _headers, raw = self.request("GET", "/api/screenshot")
            self.assertEqual(status, 503)
            self.assertEqual(json.loads(raw.decode("utf-8"))["detail"], "screenshot_empty")


class FakeOpenCodeAgentsError(Exception):
    def __init__(self, code: str = "opencode_unavailable") -> None:
        super().__init__(code)
        self.code = code


class FakeSessionsClient:
    def __init__(
        self,
        sessions=None,
        *,
        list_error=None,
        interrupt_error=None,
        prompt_error=None,
        interrupt_result=True,
        prompt_result=True,
        list_result=None,
    ) -> None:
        self.sessions = (
            [dict(item) if isinstance(item, dict) else item for item in sessions]
            if sessions is not None
            else []
        )
        self.list_error = list_error
        self.interrupt_error = interrupt_error
        self.prompt_error = prompt_error
        self.interrupt_result = interrupt_result
        self.prompt_result = prompt_result
        self.list_result = list_result
        self.calls: list[tuple] = []

    def list_sessions(self, limit: int = 20):
        self.calls.append(("list_sessions", limit))
        if self.list_error is not None:
            raise self.list_error
        if self.list_result is not None:
            return self.list_result
        return [dict(item) if isinstance(item, dict) else item for item in self.sessions]

    def interrupt(self, session_id: str):
        self.calls.append(("interrupt", session_id))
        if self.interrupt_error is not None:
            raise self.interrupt_error
        return self.interrupt_result

    def prompt(self, session_id: str, text: str):
        self.calls.append(("prompt", session_id, text))
        if self.prompt_error is not None:
            raise self.prompt_error
        return self.prompt_result


def _agent_session(**overrides) -> dict:
    session = {
        "id": "ses_alpha01",
        "title": "Build parser",
        "parent_id": None,
        "status": "running",
        "agent": "build",
        "model": "openai/gpt-5",
        "updated_ms": _epoch(2026, 12, 22, 12, 30, 0) * 1000,
        "directory": "D:\\Mosaico\\token_dial",
        "children_running": 1,
        "children_total": 2,
    }
    session.update(overrides)
    return session


class AgentsApiTests(WebUIServerTestBase):
    def _install(self, client: FakeSessionsClient) -> FakeSessionsClient:
        self.ctx.sessions_client = client
        return client

    def test_agents_get_connected_and_whitelisted(self) -> None:
        secret = "AGENT_SECRET_TOKEN_998877"
        sessions = [
            _agent_session(id="ses_alpha01", title="  Build parser  "),
            _agent_session(
                id="ses_beta02",
                title="Docs",
                parent_id="ses_alpha01",
                status="idle",
                agent=None,
                model=123,
                updated_ms="bad",
                directory=None,
                children_running=-3,
                children_total="x",
                api_key=secret,
                password=secret,
                raw_prompt="internal " + secret,
            ),
            {"id": ""},
            {"title": "no id"},
            "not-a-mapping",
            _agent_session(id="ses_gamma03", status="attention"),
        ]
        client = self._install(FakeSessionsClient(sessions=sessions))
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            status, headers, raw = self.request("GET", "/api/agents")
        self.assertEqual(status, 200)
        self.assertIn("no-store", headers["cache-control"])
        self.assertEqual(headers["x-content-type-options"], "nosniff")
        self.assertEqual(headers["referrer-policy"], "no-referrer")
        self.assertEqual(headers["x-frame-options"], "DENY")
        self.assertNotIn("access-control-allow-origin", headers)
        self.assertNotIn(secret.encode(), raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertEqual(data["ok"], True)
        self.assertEqual(data["connected"], True)
        self.assertEqual(set(data.keys()), {"ok", "connected", "sessions"})
        self.assertEqual(len(data["sessions"]), 3)
        first = data["sessions"][0]
        self.assertEqual(
            set(first.keys()),
            {
                "id",
                "title",
                "parent_id",
                "status",
                "agent",
                "model",
                "updated_ms",
                "directory",
                "children_running",
                "children_total",
            },
        )
        self.assertEqual(first["id"], "ses_alpha01")
        self.assertEqual(first["title"], "Build parser")
        self.assertEqual(first["status"], "running")
        self.assertEqual(first["agent"], "build")
        self.assertEqual(first["children_running"], 1)
        self.assertEqual(first["children_total"], 2)
        self.assertIsInstance(first["updated_ms"], int)
        second = data["sessions"][1]
        self.assertEqual(second["status"], "idle")
        self.assertEqual(second["parent_id"], "ses_alpha01")
        self.assertIsNone(second["agent"])
        self.assertIsNone(second["model"])
        self.assertIsNone(second["updated_ms"])
        self.assertIsNone(second["directory"])
        self.assertEqual(second["children_running"], 0)
        self.assertEqual(second["children_total"], 0)
        self.assertNotIn("api_key", second)
        self.assertNotIn("password", second)
        self.assertNotIn("raw_prompt", second)
        self.assertEqual(data["sessions"][2]["status"], "idle")
        self.assertEqual(client.calls, [("list_sessions", 20)])
        self.assertEqual(self.rpc_calls, [])
        self.assertEqual(self.runner_calls, [])
        self.assertEqual(self.popen_calls, [])

    def test_agents_get_trims_long_values_and_caps_sessions(self) -> None:
        secret = "AGENT_LONG_SECRET_5566"
        long_text = "T" * 500
        long_dir = "D:\\" + ("segment\\" * 80)
        sessions = [
            _agent_session(
                id="id_" + "a" * 200,
                title=long_text + secret,
                parent_id="p" * 300,
                agent="A" * 300,
                model="M" * 300,
                directory=long_dir + secret,
                children_total=999999,
                children_running=50000,
                updated_ms=10**20,
            )
        ] + [_agent_session(id=f"ses_{i:02d}") for i in range(25)]
        self._install(FakeSessionsClient(sessions=sessions))
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            status, _headers, raw = self.request("GET", "/api/agents")
        self.assertEqual(status, 200)
        self.assertNotIn(secret.encode(), raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertEqual(len(data["sessions"]), webui.AGENTS_MAX_SESSIONS)
        first = data["sessions"][0]
        self.assertLessEqual(len(first["id"]), webui.AGENTS_ID_MAX)
        self.assertLessEqual(len(first["title"]), webui.AGENTS_TITLE_MAX)
        self.assertLessEqual(len(first["parent_id"]), webui.AGENTS_ID_MAX)
        self.assertLessEqual(len(first["agent"]), webui.AGENTS_AGENT_MAX)
        self.assertLessEqual(len(first["model"]), webui.AGENTS_MODEL_MAX)
        self.assertLessEqual(len(first["directory"]), webui.AGENTS_DIRECTORY_MAX)
        self.assertEqual(first["children_total"], 9999)
        self.assertEqual(first["children_running"], 9999)
        self.assertEqual(first["updated_ms"], (1 << 53) - 1)

    def test_agents_get_empty_session_list_200(self) -> None:
        self._install(FakeSessionsClient())
        status, _headers, data = self.get_json("/api/agents")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"ok": True, "connected": True, "sessions": []})

    def test_voice_endpoint_whitelists_worker_target(self) -> None:
        status, _headers, data = self.get_json("/api/voice")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"ok": True, "available": False, "voice_target": None})
        state_file = self.out / "agent_worker_state.json"
        state_file.write_text(
            json.dumps(
                {
                    "ok": True,
                    "updated_at": 1700000000,
                    "selected": 1,
                    "last_event": "voice_sent",
                    "voice_target": {
                        "index": 1,
                        "slot": 2,
                        "session_id": "ses_target02",
                        "title": "Second chat",
                        "state": "sent",
                        "error": None,
                        "transcript": "SECRET_TRANSCRIPT",
                        "audio": "SECRET_AUDIO",
                    },
                    "transcript": "SECRET_TOP",
                }
            ),
            encoding="utf-8",
        )
        status, _headers, raw = self.request("GET", "/api/voice")
        self.assertEqual(status, 200)
        self.assertNotIn(b"SECRET_", raw)
        data = json.loads(raw.decode("utf-8"))
        self.assertEqual(data["available"], True)
        self.assertEqual(data["updated_at"], 1700000000)
        self.assertEqual(data["selected"], 1)
        self.assertEqual(
            data["voice_target"],
            {
                "slot": 2,
                "session_id": "ses_target02",
                "title": "Second chat",
                "state": "sent",
                "error": None,
            },
        )
        # Malformed state files degrade cleanly instead of failing the API.
        state_file.write_text("{bad", encoding="utf-8")
        status, _headers, data = self.get_json("/api/voice")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"ok": True, "available": False, "voice_target": None})
        state_file.write_text(json.dumps([1, 2]), encoding="utf-8")
        status, _headers, data = self.get_json("/api/voice")
        self.assertEqual(data["available"], False)
        # Non-GET methods are rejected with Allow: GET.
        status, headers, raw = self.request("POST", "/api/voice")
        self.assertEqual(status, 405)
        self.assertEqual(headers.get("allow"), "GET")

    def test_agents_get_unavailable_sanitized_503(self) -> None:
        secret = "AGENT_OFFLINE_SECRET_112233"
        errors = [
            FakeOpenCodeAgentsError("unauthorized " + secret),
            RuntimeError("boom " + secret),
        ]
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            for exc in errors:
                self._install(FakeSessionsClient(list_error=exc))
                status, headers, raw = self.request("GET", "/api/agents")
                self.assertEqual(status, 503)
                self.assertIn("no-store", headers["cache-control"])
                self.assertNotIn(secret.encode(), raw)
                self.assertNotIn(b"boom", raw)
                self.assertNotIn(b"unauthorized", raw)
                data = json.loads(raw.decode("utf-8"))
                self.assertEqual(
                    data,
                    {
                        "ok": False,
                        "error": "opencode_unavailable",
                        "message": "OpenCode is not reachable",
                    },
                )
        self._install(FakeSessionsClient(list_result={"oops": secret}))
        status, _headers, raw = self.request("GET", "/api/agents")
        self.assertEqual(status, 503)
        self.assertNotIn(secret.encode(), raw)
        self.assertEqual(json.loads(raw.decode("utf-8"))["error"], "opencode_unavailable")

    def test_agents_lazy_factory_created_once_and_injection_priority(self) -> None:
        created: list[bool] = []
        client = FakeSessionsClient(sessions=[_agent_session(id="ses_factory")])

        def factory():
            created.append(True)
            return client

        self.ctx.sessions_client = None
        self.ctx.sessions_factory = factory
        self.ctx.sessions_client_cache = None
        for _ in range(2):
            status, _headers, data = self.get_json("/api/agents")
            self.assertEqual(status, 200)
            self.assertTrue(data["ok"])
            self.assertEqual(data["sessions"][0]["id"], "ses_factory")
        self.assertEqual(len(created), 1)
        self.assertIs(self.ctx.sessions_client_cache, client)
        self.assertEqual(len(client.calls), 2)
        injected = FakeSessionsClient(sessions=[_agent_session(id="ses_injected")])
        self.ctx.sessions_client = injected
        status, _headers, data = self.get_json("/api/agents")
        self.assertEqual(status, 200)
        self.assertEqual(data["sessions"][0]["id"], "ses_injected")
        self.assertEqual(len(created), 1)
        self.assertEqual(len(injected.calls), 1)

    def test_agents_factory_failure_and_none_503(self) -> None:
        secret = "FACTORY_SECRET_7788"
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            def bad_factory():
                raise RuntimeError("factory " + secret)

            self.ctx.sessions_client = None
            self.ctx.sessions_factory = bad_factory
            status, _headers, raw = self.request("GET", "/api/agents")
            self.assertEqual(status, 503)
            self.assertNotIn(secret.encode(), raw)
            data = json.loads(raw.decode("utf-8"))
            self.assertEqual(data["error"], "opencode_unavailable")
            self.assertIsNone(self.ctx.sessions_client_cache)
            self.ctx.sessions_factory = lambda: None
            status, _headers, data = self.get_json("/api/agents")
            self.assertEqual(status, 503)
            self.assertEqual(data["error"], "opencode_unavailable")

    def test_agents_create_console_server_accepts_injection(self) -> None:
        client = FakeSessionsClient(sessions=[_agent_session(id="ses_server")])
        server = webui.create_console_server(
            host="127.0.0.1",
            port=0,
            workspace=self.workspace,
            out_dir=self.out,
            fallback_out_dir=self.fallback,
            sessions_client=client,
        )
        try:
            self.assertIs(server.context.sessions_client, client)
            self.assertIsNone(server.context.sessions_factory)
        finally:
            server.server_close()
        ctx = ConsoleContext(workspace=self.workspace, out_dir=self.out)
        server2 = webui.create_console_server(
            host="127.0.0.1",
            port=0,
            context=ctx,
            sessions_client=client,
        )
        try:
            self.assertIs(server2.context.sessions_client, client)
        finally:
            server2.server_close()
        ctx3 = ConsoleContext(workspace=self.workspace, out_dir=self.out)
        server3 = webui.create_console_server(
            host="127.0.0.1",
            port=0,
            context=ctx3,
            sessions_factory=lambda: client,
        )
        try:
            self.assertIs(server3.context.sessions_factory(), client)
        finally:
            server3.server_close()

    def test_agents_default_client_honors_module_attribute_patch(self) -> None:
        client = FakeSessionsClient(sessions=[_agent_session(id="ses_module")])
        self.ctx.sessions_client = None
        self.ctx.sessions_factory = None
        self.ctx.sessions_client_cache = None
        with mock.patch.object(
            webui, "OpenCodeSessions", return_value=client
        ) as ctor:
            status, _headers, data = self.get_json("/api/agents")
        self.assertEqual(status, 200)
        self.assertEqual(data["sessions"][0]["id"], "ses_module")
        ctor.assert_called_once_with()
        self.assertIs(self.ctx.sessions_client_cache, client)

    def test_agents_context_fields_backward_compatible(self) -> None:
        ctx = ConsoleContext(workspace=self.workspace, out_dir=self.out)
        self.assertIsNone(ctx.sessions_client)
        self.assertIsNone(ctx.sessions_factory)
        self.assertIsNone(ctx.sessions_client_cache)
        self.assertEqual(ctx.project, "projects/token_dial")
        client = FakeSessionsClient()
        ctx2 = ConsoleContext(
            workspace=self.workspace,
            out_dir=self.out,
            sessions_client=client,
        )
        self.assertIs(ctx2.sessions_client, client)
        called: list[bool] = []
        ctx3 = ConsoleContext(
            workspace=self.workspace,
            out_dir=self.out,
            sessions_factory=lambda: (called.append(True) or client),
        )
        self.assertIs(ctx3.sessions_client, None)
        self.assertIsNotNone(ctx3.sessions_factory)

    def test_agents_post_interrupt_success(self) -> None:
        client = self._install(FakeSessionsClient())
        status, headers, raw = self.request(
            "POST",
            "/api/agents",
            body={"action": "interrupt", "session_id": "ses_alpha01"},
        )
        self.assertEqual(status, 200)
        self.assertIn("no-store", headers["cache-control"])
        self.assertEqual(headers["x-content-type-options"], "nosniff")
        self.assertEqual(json.loads(raw.decode("utf-8")), {"ok": True})
        self.assertEqual(client.calls, [("interrupt", "ses_alpha01")])
        self.assertEqual(self.rpc_calls, [])
        self.assertEqual(self.runner_calls, [])

    def test_agents_post_prompt_success_trims_and_hides_prompt(self) -> None:
        secret_prompt = "INTERNAL PROMPT TEXT " + ("x" * 20)
        client = self._install(
            FakeSessionsClient(
                prompt_result={"internal": secret_prompt, "text": secret_prompt}
            )
        )
        status, _headers, raw = self.request(
            "POST",
            "/api/agents",
            body={
                "action": "prompt",
                "session_id": "ses_alpha01",
                "text": "  " + secret_prompt + "\n",
            },
        )
        self.assertEqual(status, 200)
        self.assertNotIn(b"INTERNAL PROMPT", raw)
        self.assertNotIn(b"internal", raw)
        self.assertEqual(json.loads(raw.decode("utf-8")), {"ok": True})
        self.assertEqual(client.calls[0][0], "prompt")
        self.assertEqual(client.calls[0][1], "ses_alpha01")
        self.assertEqual(client.calls[0][2], secret_prompt)
        client.calls.clear()
        boundary = "b" * 2000
        status, _headers, raw = self.request(
            "POST",
            "/api/agents",
            body={
                "action": "prompt",
                "session_id": "ses-b_02",
                "text": "  " + boundary + "  ",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(client.calls, [("prompt", "ses-b_02", boundary)])
        self.assertEqual(json.loads(raw.decode("utf-8")), {"ok": True})

    def test_agents_post_invalid_session_id_400(self) -> None:
        client = self._install(FakeSessionsClient())
        bad_ids = [
            "",
            "ab",
            "a" * 81,
            "bad id",
            "bad/id",
            "bad.id",
            "bad\nid",
            "bad\x00id",
            "会话id",
            None,
            123,
            True,
            ["x"],
        ]
        for action in ("interrupt", "prompt"):
            for bad in bad_ids:
                body: dict = {"action": action, "session_id": bad}
                if action == "prompt":
                    body["text"] = "hello"
                status, _headers, raw = self.request("POST", "/api/agents", body=body)
                self.assertEqual(status, 400, (action, bad))
                data = json.loads(raw.decode("utf-8"))
                self.assertFalse(data["ok"])
                self.assertEqual(data["error"], "invalid_request")
                self.assertEqual(data["field"], "session_id")
                self.assertIn("message", data)
        status, _headers, data = self.post_json("/api/agents", {"action": "interrupt"})
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "invalid_request")
        self.assertEqual(data["field"], "session_id")
        self.assertEqual(client.calls, [])
        # 80-character boundary is accepted
        status, _headers, data = self.post_json(
            "/api/agents", {"action": "interrupt", "session_id": "s" * 80}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])

    def test_agents_post_invalid_prompt_400(self) -> None:
        client = self._install(FakeSessionsClient())
        cases = [
            {},
            {"text": None},
            {"text": 123},
            {"text": ["hi"]},
            {"text": ""},
            {"text": "   \n\t "},
            {"text": "x" * 2001},
            {"text": "  " + "x" * 2001 + "  "},
        ]
        for extra in cases:
            body = {"action": "prompt", "session_id": "ses_alpha01", **extra}
            status, _headers, raw = self.request("POST", "/api/agents", body=body)
            self.assertEqual(status, 400, extra)
            data = json.loads(raw.decode("utf-8"))
            self.assertFalse(data["ok"])
            self.assertEqual(data["error"], "invalid_request")
            self.assertEqual(data["field"], "text")
            self.assertIn("message", data)
        self.assertEqual(client.calls, [])

    def test_agents_post_invalid_action_and_body_400(self) -> None:
        client = self._install(FakeSessionsClient())
        for body in (
            {},
            {"action": "unknown", "session_id": "ses_alpha01"},
            {"action": "INTERRUPT", "session_id": "ses_alpha01"},
            {"action": None, "session_id": "ses_alpha01"},
            {"action": 1, "session_id": "ses_alpha01"},
            {"session_id": "ses_alpha01"},
        ):
            status, _headers, data = self.post_json("/api/agents", body)
            self.assertEqual(status, 400, body)
            self.assertFalse(data["ok"])
            self.assertEqual(data["error"], "invalid_request")
            if "action" in body:
                self.assertEqual(data.get("field"), "action")
        with self.assertRaises(webui.ApiError) as ctx:
            webui.api_agents_post(self.ctx, [])
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.code, "invalid_request")
        self.assertEqual(client.calls, [])

    def test_agents_post_opencode_error_and_false_result_503(self) -> None:
        secret = "POST_OPENCODE_SECRET_3344"
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            cases = [
                (
                    FakeSessionsClient(
                        interrupt_error=FakeOpenCodeAgentsError("denied " + secret)
                    ),
                    {"action": "interrupt", "session_id": "ses_alpha01"},
                ),
                (
                    FakeSessionsClient(interrupt_error=RuntimeError("interrupt " + secret)),
                    {"action": "interrupt", "session_id": "ses_alpha01"},
                ),
                (
                    FakeSessionsClient(
                        prompt_error=FakeOpenCodeAgentsError("prompt " + secret)
                    ),
                    {
                        "action": "prompt",
                        "session_id": "ses_alpha01",
                        "text": "hello " + secret,
                    },
                ),
                (
                    FakeSessionsClient(interrupt_result=False),
                    {"action": "interrupt", "session_id": "ses_alpha01"},
                ),
                (
                    FakeSessionsClient(prompt_result=False),
                    {
                        "action": "prompt",
                        "session_id": "ses_alpha01",
                        "text": "hello " + secret,
                    },
                ),
            ]
            for client, body in cases:
                self._install(client)
                status, headers, raw = self.request("POST", "/api/agents", body=body)
                self.assertEqual(status, 503, body)
                self.assertIn("no-store", headers["cache-control"])
                self.assertNotIn(secret.encode(), raw)
                self.assertNotIn(b"denied", raw)
                self.assertNotIn(b"interrupt", raw)
                self.assertNotIn(b"prompt", raw)
                data = json.loads(raw.decode("utf-8"))
                self.assertEqual(
                    data,
                    {
                        "ok": False,
                        "error": "opencode_unavailable",
                        "message": "OpenCode is not reachable",
                    },
                )

    def test_agents_post_route_methods_and_body_guards(self) -> None:
        client = self._install(FakeSessionsClient())
        for method, path, allow in (
            ("PUT", "/api/agents", "GET, POST"),
            ("DELETE", "/api/agents", "GET, POST"),
            ("PATCH", "/api/agents", "GET, POST"),
            ("POST", "/api/health", "GET"),
        ):
            status, headers, raw = self.request(method, path)
            self.assertEqual(status, 405, (method, path))
            self.assertEqual(headers.get("allow"), allow)
            self.assertEqual(
                json.loads(raw.decode("utf-8"))["error"], "method_not_allowed"
            )
        status, _headers, raw = self.request(
            "POST",
            "/api/agents",
            raw_body=b"{bad",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(raw.decode("utf-8"))["error"], "invalid_json")
        status, _headers, raw = self.request(
            "POST",
            "/api/agents",
            raw_body=b"[]",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(raw.decode("utf-8"))["error"], "invalid_json")
        big = json.dumps(
            {
                "action": "prompt",
                "session_id": "ses_alpha01",
                "text": "x" * 20000,
            }
        ).encode("utf-8")
        status, _headers, raw = self.request(
            "POST",
            "/api/agents",
            raw_body=big,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 413)
        self.assertEqual(
            json.loads(raw.decode("utf-8"))["error"], "payload_too_large"
        )
        self.assertEqual(client.calls, [])

    def test_agents_offline_isolated_from_other_panels(self) -> None:
        self.write_snapshot()
        self._install(FakeSessionsClient(list_error=RuntimeError("offline")))
        for path, expected in (
            ("/api/agents", 503),
            ("/api/snapshot", 200),
            ("/api/health", 200),
            ("/api/service", 200),
            ("/api/device", 503),
            ("/", 200),
        ):
            status, headers, _raw = self.request("GET", path)
            self.assertEqual(status, expected, path)
            self.assertIn("no-store", headers["cache-control"])
        status, _headers, data = self.get_json("/api/agents")
        self.assertEqual(status, 503)
        self.assertEqual(data["error"], "opencode_unavailable")
        status, _headers, data = self.get_json("/api/snapshot")
        self.assertEqual(status, 200)
        self.assertEqual(data["snapshot"]["sequence"], 4)
        self.assertEqual(self.rpc_calls, [])
        self.assertEqual(self.popen_calls, [])
        for call in self.runner_calls:
            self.assertIn("device-status", call["argv"])

    def test_agents_panel_controls_and_assets_offline(self) -> None:
        status, headers, raw = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("no-store", headers["cache-control"])
        html = raw.decode("utf-8")
        for element_id in (
            "agents-panel",
            "agents-title",
            "agents-status",
            "agents-refresh",
            "agents-list",
            "agents-empty",
            "agents-message",
            "agents-selected",
            "agents-prompt-input",
            "agents-prompt-send",
        ):
            self.assertIn(f'id="{element_id}"', html, element_id)
        self.assertIn("OPENCODE OFFLINE", html)
        self.assertIn("SEND PROMPT", html)
        self.assertNotIn("http://", html)
        self.assertNotIn("https://", html)
        self.assertNotIn("cdn", html.lower())
        self.assertNotIn("innerHTML", html)
        self.assertLess(html.index('id="window-5h"'), html.index('id="agents-panel"'))
        self.assertLess(html.index('id="agents-panel"'), html.index('id="remote-title"'))
        self.assertLess(html.index('id="agents-panel"'), html.index('id="prefs-title"'))

        status, headers, js_raw = self.request("GET", "/app.js")
        self.assertEqual(status, 200)
        self.assertIn("no-store", headers["cache-control"])
        js = js_raw.decode("utf-8")
        for needle in (
            "fetchAgents",
            "sendAgentAction",
            "interruptSession",
            "sendAgentPrompt",
            "/api/agents",
            "OPENCODE OFFLINE",
            "INTERRUPT",
            "SEND PROMPT",
            "agents-prompt-input",
            "agents-prompt-send",
            "4000",
            "15000",
        ):
            self.assertIn(needle, js, needle)
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("eval(", js)
        self.assertNotIn("http://", js)
        self.assertNotIn("https://", js)

        status, headers, css_raw = self.request("GET", "/style.css")
        self.assertEqual(status, 200)
        self.assertIn("no-store", headers["cache-control"])
        css = css_raw.decode("utf-8")
        for needle in (
            ".agents-panel",
            ".agents-list",
            ".agent-row",
            ".agents-composer",
            ".badge.agents-badge.is-connected",
        ):
            self.assertIn(needle, css, needle)
        self.assertNotIn("@import", css)
        self.assertNotIn("http://", css)
        self.assertNotIn("https://", css)


class SecretAndHeaderTests(WebUIServerTestBase):
    def test_secret_never_leaks_in_any_response(self) -> None:
        secret = "SUPERSECRET_CONSOLE_TOKEN_123456"
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": secret}):
            # snapshot missing
            responses = []
            for path in (
                "/",
                "/style.css",
                "/app.js",
                "/api/health",
                "/api/snapshot",
                "/api/device",
                "/api/prefs",
                "/api/service",
                "/api/screenshot",
            ):
                status, headers, raw = self.request("GET", path)
                responses.append(raw)
                self.assertIn("no-store", headers["cache-control"])
                self.assertNotIn("access-control-allow-origin", headers)
            # POST failures
            self.ctx.prefs_cache = {**PREF_DEFAULTS}
            self.rpc_handler = lambda method, payload_hex, timeout: {
                "ok": False,
                "error": "rpc_failed",
                "detail": "boom " + secret,
            }
            for path, body in (
                ("/api/prefs", {"brightness": 80}),
                ("/api/remote", {"action": "screen", "screen": "main"}),
            ):
                status, headers, raw = self.request("POST", path, body=body)
                responses.append(raw)
                self.assertNotIn(secret.encode(), raw)
                self.assertIn("no-store", headers["cache-control"])
            # log tail containing secret is redacted
            (self.out / "webui_push_service.log").write_text(
                "line " + secret + "\nsecond line\n", encoding="utf-8"
            )
            status, _headers, raw = self.request("GET", "/api/service")
            self.assertEqual(status, 200)
            responses.append(raw)
            self.assertNotIn(secret.encode(), raw)
            joined = b"\n".join(responses)
            self.assertNotIn(secret.encode(), joined)
            self.assertEqual(webui.redact_secrets("a " + secret + " b"), "a [redacted] b")

    def test_cache_and_security_headers_on_api(self) -> None:
        self.write_snapshot()
        for path in ("/api/health", "/api/snapshot", "/api/device", "/api/prefs", "/api/service"):
            status, headers, _raw = self.request("GET", path)
            self.assertIn("no-store", headers["cache-control"])
            self.assertEqual(headers["x-content-type-options"], "nosniff")
            self.assertEqual(headers["referrer-policy"], "no-referrer")
            self.assertEqual(headers["x-frame-options"], "DENY")
            self.assertNotIn("access-control-allow-origin", headers)


# ---------------------------------------------------------------------------
# CLI / create_console_server tests
# ---------------------------------------------------------------------------


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="td-webui-cli-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_parser_defaults_and_options(self) -> None:
        parser = webui._build_parser()
        args = parser.parse_args([])
        self.assertEqual(args.host, "127.0.0.1")
        self.assertEqual(args.port, 8765)
        self.assertEqual(args.workspace, str(webui.DEFAULT_WORKSPACE))
        self.assertEqual(args.project, "projects/token_dial")
        self.assertIsNone(args.device_id)
        self.assertIsNone(args.out)
        self.assertFalse(args.allow_remote)
        self.assertFalse(args.no_open)
        args2 = parser.parse_args(
            [
                "--port", "9000",
                "--host", "0.0.0.0",
                "--workspace", "W",
                "--project", "P",
                "--device-id", "D",
                "--out", "O",
                "--allow-remote",
                "--no-open",
            ]
        )
        self.assertEqual(args2.port, 9000)
        self.assertEqual(args2.host, "0.0.0.0")
        self.assertEqual(args2.workspace, "W")
        self.assertEqual(args2.project, "P")
        self.assertEqual(args2.device_id, "D")
        self.assertEqual(args2.out, "O")
        self.assertTrue(args2.allow_remote)
        self.assertTrue(args2.no_open)

    def test_loopback_host_detection(self) -> None:
        for host in ("127.0.0.1", "127.0.0.2", "localhost", "LOCALHOST", "::1", "[::1]"):
            self.assertTrue(webui._is_loopback_host(host), host)
        for host in ("0.0.0.0", "192.168.1.10", "example.com", "", "::", None):
            self.assertFalse(webui._is_loopback_host(host), str(host))

    def test_non_loopback_requires_allow_remote(self) -> None:
        for host in ("0.0.0.0", "192.168.1.10", "example.com"):
            stderr = io.StringIO()
            with mock.patch.object(webui, "create_console_server") as create, contextlib.redirect_stderr(stderr):
                code = webui.main(
                    ["--host", host, "--port", "8765", "--no-open"]
                )
            self.assertEqual(code, 2, host)
            create.assert_not_called()
            self.assertIn("allow-remote", stderr.getvalue())

    def test_allow_remote_warns_and_no_open(self) -> None:
        class FakeServer:
            server_address = ("0.0.0.0", 18123)
            context = None

            def serve_forever(self, poll_interval=0.25):
                return None

            def server_close(self):
                return None

        stderr = io.StringIO()
        stdout = io.StringIO()
        with mock.patch.object(
            webui, "create_console_server", return_value=FakeServer()
        ) as create, mock.patch.object(webui.webbrowser, "open") as open_browser:
            with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(stdout):
                code = webui.main(
                    [
                        "--host",
                        "0.0.0.0",
                        "--allow-remote",
                        "--port",
                        "18123",
                        "--no-open",
                    ]
                )
        self.assertEqual(code, 0)
        create.assert_called_once()
        self.assertIn("warning", stderr.getvalue().lower())
        self.assertIn("non-loopback", stderr.getvalue().lower())
        open_browser.assert_not_called()
        self.assertIn("http://127.0.0.1:18123", stdout.getvalue())

    def test_default_opens_browser_with_url(self) -> None:
        class FakeServer:
            server_address = ("127.0.0.1", 18765)
            context = None

            def serve_forever(self, poll_interval=0.25):
                return None

            def server_close(self):
                return None

        stdout = io.StringIO()
        with mock.patch.object(
            webui, "create_console_server", return_value=FakeServer()
        ), mock.patch.object(webui.webbrowser, "open") as open_browser:
            with contextlib.redirect_stdout(stdout):
                code = webui.main(["--port", "18765"])
        self.assertEqual(code, 0)
        open_browser.assert_called_once_with("http://127.0.0.1:18765")
        self.assertIn("http://127.0.0.1:18765", stdout.getvalue())

    def test_ctrl_c_cleanup_stops_only_own_child(self) -> None:
        proc = FakeProc(8888)
        ctx = ConsoleContext(
            workspace=self.tmp / "ws",
            out_dir=self.tmp / "out",
            terminate_tree=lambda pid, p: (p.terminate() if p else None),
        )
        ctx.out_dir.mkdir(parents=True, exist_ok=True)
        (ctx.out_dir / "webui_push_service.pid").write_text("8888\n", encoding="utf-8")
        ctx.service_proc = proc
        closed = []

        class FakeServer:
            server_address = ("127.0.0.1", 18888)
            context = ctx

            def serve_forever(self, poll_interval=0.25):
                raise KeyboardInterrupt

            def server_close(self):
                closed.append(True)

        stdout = io.StringIO()
        with mock.patch.object(
            webui, "create_console_server", return_value=FakeServer()
        ), mock.patch.object(webui.webbrowser, "open"):
            with contextlib.redirect_stdout(stdout):
                code = webui.main(["--no-open"])
        self.assertEqual(code, 0)
        self.assertTrue(proc.terminated)
        self.assertTrue(proc.waited)
        self.assertEqual(closed, [True])
        self.assertIsNone(ctx.service_proc)
        self.assertFalse((ctx.out_dir / "webui_push_service.pid").exists())

    def test_create_console_server_validation(self) -> None:
        with self.assertRaises(ValueError):
            webui.create_console_server(host="0.0.0.0", port=0)
        with self.assertRaises(ValueError):
            webui.create_console_server(host="192.168.1.5", port=0)
        with self.assertRaises(ValueError):
            webui.create_console_server(host="127.0.0.1", port=-1)
        with self.assertRaises(ValueError):
            webui.create_console_server(host="127.0.0.1", port=70000)
        server = webui.create_console_server(
            host="127.0.0.1",
            port=0,
            workspace=self.tmp / "ws",
            out_dir=self.tmp / "out",
            fallback_out_dir=self.tmp / "fallback",
        )
        try:
            self.assertEqual(server.context.project, "projects/token_dial")
            self.assertEqual(server.context.out_dir, self.tmp / "out")
        finally:
            server.server_close()
        with mock.patch.object(webui, "ConsoleServer") as server_cls:
            fake_remote = mock.MagicMock()
            server_cls.return_value = fake_remote
            remote = webui.create_console_server(
                host="0.0.0.0",
                port=0,
                workspace=self.tmp / "ws",
                out_dir=self.tmp / "out",
                allow_remote=True,
            )
            self.assertIs(remote, fake_remote)
            server_cls.assert_called_once()
            self.assertEqual(server_cls.call_args.args[0], ("0.0.0.0", 0))
            self.assertEqual(fake_remote.context.project, "projects/token_dial")

    def test_help_and_import_do_not_start_server(self) -> None:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(BRIDGE_DIR) + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        help_proc = subprocess.run(
            [sys.executable, "-m", "av_bridge.webui", "--help"],
            cwd=str(BRIDGE_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        self.assertEqual(help_proc.returncode, 0, help_proc.stderr)
        self.assertIn("--allow-remote", help_proc.stdout)
        self.assertIn("--no-open", help_proc.stdout)
        self.assertIn("--host", help_proc.stdout)

        script = (
            "import sys, av_bridge; "
            "assert 'av_bridge.webui' not in sys.modules; "
            "from av_bridge import create_console_server, ConsoleContext, serve_console; "
            "assert 'av_bridge.webui' in sys.modules; "
            "assert 'create_console_server' in av_bridge.__all__; "
            "print('ok')"
        )
        import_proc = subprocess.run(
            [sys.executable, "-c", script],
            cwd=str(BRIDGE_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        self.assertEqual(import_proc.returncode, 0, import_proc.stderr)
        self.assertEqual(import_proc.stdout.strip(), "ok")

    def test_redact_secrets_helper(self) -> None:
        with mock.patch.dict(os.environ, {"OPENCODE_API_KEY": "abcdef123456"}):
            self.assertEqual(
                webui.redact_secrets("token=abcdef123456 done"),
                "token=[redacted] done",
            )
            self.assertEqual(webui.redact_secrets("plain text"), "plain text")


if __name__ == "__main__":
    unittest.main()
