"""Unit tests for Token Dial v0.7 resident live push service.

Run from the bridge directory:
    python -m unittest discover -s tests

All tests are self-contained: temporary directories, synthetic mock snapshots,
mocked collectors/send_rpc/time.sleep, and a fake local mosaico.py for the
cross-process state test. No real device, network, credentials, or real
``bridge/out`` state are touched.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

BRIDGE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BRIDGE_DIR.parent
MOCK_DIR = REPO_ROOT / "mock"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from av_bridge import push_service  # noqa: E402
from av_bridge.gateway_raw_rpc import RawRpcError  # noqa: E402
from av_bridge.push_service import (  # noqa: E402
    PushService,
    read_sequence_state,
    write_sequence_state,
)

CLAUDE_MOCK = "snapshot_claude_normal.json"
CODEX_MOCK = "snapshot_codex_pace.json"
OPENCODE_MOCK = "snapshot_opencode_normal.json"

OBS = "2026-12-24T12:25:52Z"


def _mock(name: str) -> dict:
    return json.loads((MOCK_DIR / name).read_text(encoding="utf-8"))


def _epoch(year: int, month: int, day: int, hour: int, minute: int, second: int = 0) -> int:
    return int(datetime(year, month, day, hour, minute, second, tzinfo=timezone.utc).timestamp())


def _ok_send(status: int = 0) -> dict:
    return {
        "ok": True,
        "error": None,
        "returncode": 0,
        "response": {
            "ok": True,
            "command": "rpc",
            "status": "succeeded",
            "response": {"bytes": [status]},
        },
        "detail": None,
    }


def _fail_send(error: str = "rpc_failed", **extra) -> dict:
    result = {
        "ok": False,
        "error": error,
        "returncode": extra.pop("returncode", 3),
        "response": extra.pop("response", None),
        "detail": extra.pop("detail", None),
    }
    result.update(extra)
    return result


def _claude_payload(used_5h: int = 36, used_wk: int = 59) -> dict:
    return {
        "observed_at": OBS,
        "hook_event_name": "Status",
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


def _codex_event() -> dict:
    return {
        "timestamp": OBS,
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


class ServiceTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="td-push-service-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.ws = self.tmp / "ws"
        self.ws.mkdir()
        self.out = self.tmp / "out"
        self.state = self.tmp / "state" / ".push_sequence.json"

    def write_snapshot(self, name: str, data: dict | None = None, directory: Path | None = None) -> Path:
        target_dir = directory or self.tmp
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / name
        if data is None:
            data = _mock(name)
        target.write_text(json.dumps(data), encoding="utf-8")
        return target

    def write_claude(self, **changes) -> Path:
        data = _mock(CLAUDE_MOCK)
        data.update(changes)
        return self.write_snapshot("claude.json", data)

    def make_service(self, **kwargs) -> PushService:
        options = {
            "source": "claude",
            "workspace": self.ws,
            "out_dir": self.out,
            "state_file": self.state,
            "agent_deck": False,
        }
        options.update(kwargs)
        return PushService(**options)

    def fake_opencode_module(self, fn) -> types.ModuleType:
        module = types.ModuleType("av_bridge.opencode_live")
        module.collect_to_out_dir = fn
        return module


class SequenceTests(ServiceTestBase):
    def test_defaults_and_default_state_file_location(self):
        self.assertEqual(push_service.DEFAULT_SOURCE, "opencode")
        self.assertEqual(push_service.DEFAULT_INTERVAL_S, 4.0)
        self.assertEqual(
            push_service.DEFAULT_STATE_FILE,
            BRIDGE_DIR / "out" / ".push_sequence.json",
        )
        self.assertEqual(push_service.DEFAULT_STATE_FILE.name, ".push_sequence.json")

    def test_sequence_advances_across_instances_and_state_is_atomic(self):
        snap_file = self.write_claude()
        with mock.patch.object(push_service, "_now_unix", return_value=1000), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send:
            first = self.make_service(file=snap_file).run_tick(1)
        self.assertTrue(first["ok"])
        self.assertEqual(first["sequence"], 1000)  # max(snapshot 101, epoch 1000)
        self.assertEqual(read_sequence_state(self.state), 1000)
        self.assertEqual(list(self.state.parent.glob(".push_sequence-*")), [])
        self.assertEqual(send.call_count, 1)

        # A brand new service instance (simulating a restart) reads the state file.
        with mock.patch.object(push_service, "_now_unix", return_value=1000), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send2:
            second = self.make_service(file=snap_file).run_tick(1)
        self.assertTrue(second["ok"])
        self.assertEqual(second["sequence"], 1001)
        self.assertEqual(read_sequence_state(self.state), 1001)
        self.assertEqual(send2.call_count, 1)

    def test_sequence_takes_max_of_state_snapshot_and_epoch(self):
        snap_file = self.write_claude()
        svc = self.make_service(file=snap_file)
        write_sequence_state(self.state, 200)

        # State wins: state+1=201 > snapshot 50 and epoch 100.
        self.assertEqual(svc.next_sequence(50, 100), 201)
        # Snapshot wins: snapshot 500 > state+1=201 and epoch 100.
        self.assertEqual(svc.next_sequence(500, 100), 500)
        # Epoch wins: epoch 10000 > state+1=201 and snapshot 50.
        self.assertEqual(svc.next_sequence(50, 10000), 10000)
        # Invalid ignored values fall through safely.
        self.assertEqual(svc.next_sequence(0, 0), 201)
        self.assertEqual(svc.next_sequence(True, False), 201)
        self.assertEqual(svc.next_sequence(0x100000000, 100), 201)

        self.state.unlink()
        self.assertEqual(svc.next_sequence(500, 100), 500)
        self.assertEqual(svc.next_sequence(50, 10000), 10000)
        self.assertEqual(svc.next_sequence(0, 0), 1)

    def test_corrupt_or_missing_state_falls_back_safely(self):
        self.assertIsNone(read_sequence_state(self.state))
        bad_values = (
            "{not json",
            "[]",
            "null",
            "",
            json.dumps({"sequence": "5"}),
            json.dumps({"sequence": 0}),
            json.dumps({"sequence": True}),
            json.dumps({"sequence": 0x100000000}),
        )
        snap_file = self.write_claude()
        for raw in bad_values:
            with self.subTest(raw=raw):
                self.state.parent.mkdir(parents=True, exist_ok=True)
                self.state.write_text(raw, encoding="utf-8")
                self.assertIsNone(read_sequence_state(self.state))
                with mock.patch.object(
                    push_service, "_now_unix", return_value=1000
                ), mock.patch.object(
                    push_service, "send_rpc", return_value=_ok_send()
                ) as send:
                    record = self.make_service(file=snap_file).run_tick(1)
                self.assertTrue(record["ok"], record)
                self.assertEqual(record["sequence"], 1000)
                self.assertEqual(read_sequence_state(self.state), 1000)
                self.assertEqual(send.call_count, 1)

    def test_sequence_never_wraps_on_uint32_exhaustion(self):
        # Existing state at uint32 max -> error and no send.
        write_sequence_state(self.state, 0xFFFFFFFF)
        snap_file = self.write_claude()
        with mock.patch.object(push_service, "_now_unix", return_value=1000), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send:
            record = self.make_service(file=snap_file).run_tick(1)
        self.assertFalse(record["ok"])
        self.assertFalse(record["sent"])
        self.assertEqual(record["error"], "sequence_exhausted")
        self.assertIsNone(record["sequence"])
        self.assertEqual(send.call_count, 0)
        self.assertEqual(read_sequence_state(self.state), 0xFFFFFFFF)

        # Snapshot sequence == uint32 max can be sent once, then exhausted.
        state2 = self.tmp / "state2" / ".push_sequence.json"
        snap_max = self.write_snapshot(
            "claude_max.json", _mock(CLAUDE_MOCK) | {"sequence": 0xFFFFFFFF}
        )
        svc = self.make_service(file=snap_max, state_file=state2)
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send2:
            first = svc.run_tick(1)
            second = svc.run_tick(2)
        self.assertTrue(first["ok"])
        self.assertEqual(first["sequence"], 0xFFFFFFFF)
        self.assertFalse(second["ok"])
        self.assertEqual(second["error"], "sequence_exhausted")
        self.assertEqual(send2.call_count, 1)
        self.assertEqual(read_sequence_state(state2), 0xFFFFFFFF)


class OpencodeCollectTests(ServiceTestBase):
    def test_opencode_module_success_packs_sends_and_formats_log(self):
        snapshot = _mock(OPENCODE_MOCK)
        snapshot["sequence"] = 1_700_000_050  # above mocked epoch -> wins
        calls = []

        def collect_to_out_dir(out_dir, **kwargs):
            calls.append((Path(out_dir), dict(kwargs)))
            target = Path(out_dir) / "snapshot_opencode.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(snapshot), encoding="utf-8")
            return True, snapshot

        module = self.fake_opencode_module(collect_to_out_dir)
        svc = self.make_service(
            source="opencode",
            project="projects/token_dial",
            device_id="dev-oc",
            rpc_timeout=5.0,
        )
        with mock.patch.dict(sys.modules, {"av_bridge.opencode_live": module}), mock.patch.object(
            push_service, "_now_unix", return_value=1_700_000_000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send:
            record = svc.run_tick(1)

        self.assertTrue(record["ok"], record)
        self.assertTrue(record["sent"])
        self.assertFalse(record["sample"])
        self.assertEqual(record["origin"], "opencode_live_module")
        self.assertEqual(record["sequence"], 1_700_000_050)
        self.assertEqual(record["provider"], "opencode")
        self.assertEqual(record["state"], "normal")
        self.assertEqual(record["hero_left_pct"], 62)
        self.assertEqual(record["week_left_pct"], 70)
        self.assertEqual(record["status"], 0)
        self.assertEqual(record["observed_unix"], 1_700_000_000)
        self.assertIsNone(record["error"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], self.out)
        self.assertEqual(calls[0][1], {"timeout": 6.0})
        self.assertTrue(self.out.is_dir())

        send.assert_called_once()
        payload_hex = send.call_args.args[0]
        self.assertRegex(payload_hex, r"^[0-9a-f]{128}$")
        send_kwargs = send.call_args.kwargs
        self.assertEqual(Path(send_kwargs["workspace"]), self.ws)
        self.assertEqual(send_kwargs["project"], "projects/token_dial")
        self.assertEqual(send_kwargs["device_id"], "dev-oc")
        self.assertEqual(send_kwargs["timeout"], 5.0)

        packet = bytes.fromhex(payload_hex)
        self.assertEqual(len(packet), 64)
        self.assertEqual(packet[:4], b"AVL1")
        self.assertEqual(packet[6], 2)  # opencode
        self.assertEqual(packet[7], 0)  # normal
        self.assertEqual(struct.unpack_from("<h", packet, 8)[0], 62)
        self.assertEqual(struct.unpack_from("<h", packet, 10)[0], 70)
        self.assertEqual(struct.unpack_from("<I", packet, 50)[0], 1_700_000_050)
        self.assertEqual(struct.unpack_from("<I", packet, 54)[0], 1_700_000_000)
        self.assertEqual(packet[58:64], b"\x4c\x80\xd3\x02\x4b\x00")
        self.assertEqual(read_sequence_state(self.state), 1_700_000_050)

        log = push_service.format_log_line(record)
        self.assertIn("source=opencode", log)
        self.assertIn("seq=1700000050", log)
        self.assertIn("provider=opencode", log)
        self.assertIn("state=normal", log)
        self.assertIn("hero=62", log)
        self.assertIn("week=70", log)
        self.assertIn("sent=ok", log)
        self.assertNotIn("sample=true", log)
        self.assertNotIn(payload_hex, log)

    def test_interpret_send_result_reads_real_cli_base64_status(self):
        accepted = {
            "ok": True,
            "status": "succeeded",
            "response": {
                "operation": {"action": "rpc.raw", "status": "succeeded"},
                "payload_base64": "AA==",
                "response_bytes": 1,
            },
        }
        rejected = {
            "ok": True,
            "status": "succeeded",
            "response": {
                "operation": {"action": "rpc.raw", "status": "succeeded"},
                "payload_base64": "AQ==",
                "response_bytes": 1,
            },
        }
        self.assertEqual(push_service._interpret_send_result(accepted), (True, 0, None))
        self.assertEqual(
            push_service._interpret_send_result(rejected), (False, 1, "status_0x01")
        )

    def test_opencode_three_heartbeat_ticks_increment_sequence(self):
        snapshot = _mock(OPENCODE_MOCK)
        snapshot["sequence"] = 50

        def collect_to_out_dir(out_dir, **kwargs):
            target = Path(out_dir) / "snapshot_opencode.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(snapshot), encoding="utf-8")
            return True, snapshot

        module = self.fake_opencode_module(collect_to_out_dir)
        svc = self.make_service(source="opencode")
        stdout = io.StringIO()
        with mock.patch.dict(
            sys.modules, {"av_bridge.opencode_live": module}
        ), mock.patch.object(
            push_service, "_now_unix", side_effect=[1000, 1001, 1002]
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send, mock.patch.object(
            push_service.time, "sleep"
        ) as sleep:
            rc = svc.run(max_ticks=3, out_stream=stdout)
        self.assertEqual(rc, 0)
        self.assertEqual(send.call_count, 3)
        self.assertEqual(
            [call.args[0] for call in sleep.call_args_list], [4.0, 4.0]
        )
        packets = [
            bytes.fromhex(call.args[0]) for call in send.call_args_list
        ]
        self.assertEqual(
            [struct.unpack_from("<I", p, 50)[0] for p in packets],
            [1000, 1001, 1002],
        )
        self.assertEqual(
            [struct.unpack_from("<I", p, 54)[0] for p in packets],
            [1000, 1001, 1002],
        )
        for packet in packets:
            self.assertEqual(packet[:4], b"AVL1")
            self.assertEqual(packet[6], 2)
            self.assertEqual(packet[7], 0)
            self.assertEqual(struct.unpack_from("<h", packet, 8)[0], 62)
            self.assertEqual(struct.unpack_from("<h", packet, 10)[0], 70)
        lines = stdout.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual([line.split()[2] for line in lines], ["seq=1000", "seq=1001", "seq=1002"])
        self.assertEqual(read_sequence_state(self.state), 1002)

    def test_real_opencode_live_module_integration_with_mocked_official(self):
        try:
            from av_bridge import opencode_live
        except ImportError:
            self.skipTest("av_bridge.opencode_live not present")
        snapshot = _mock(OPENCODE_MOCK)
        snapshot["sequence"] = 50
        calls = []

        def fake_official(**kwargs):
            calls.append(kwargs)
            return json.loads(json.dumps(snapshot))

        svc = self.make_service(source="opencode")
        with mock.patch.object(
            opencode_live, "collect_opencode_official", side_effect=fake_official
        ), mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ):
            record = svc.run_tick(1)
        self.assertTrue(record["ok"], record)
        self.assertEqual(record["origin"], "opencode_live_module")
        self.assertEqual(record["provider"], "opencode")
        self.assertFalse(record["sample"])
        self.assertEqual(record["sequence"], 1000)
        self.assertEqual(record["hero_left_pct"], 62)
        self.assertEqual(record["week_left_pct"], 70)
        self.assertEqual(len(calls), 1)
        self.assertTrue((self.out / "snapshot_opencode.json").is_file())

    def test_opencode_collector_signature_variants_and_file_read(self):
        seen = []

        def fn_with_timeout(out_dir, timeout=None):
            seen.append(("pos", Path(out_dir), timeout))
            data = _mock(OPENCODE_MOCK)
            data["sequence"] = 50
            (Path(out_dir) / "snapshot_opencode.json").write_text(
                json.dumps(data), encoding="utf-8"
            )
            return True, None

        def fn_keyword_only(*, out_dir, **kwargs):
            seen.append(("kw", Path(out_dir), dict(kwargs)))
            data = _mock(OPENCODE_MOCK)
            data["sequence"] = 50
            (Path(out_dir) / "snapshot_opencode.json").write_text(
                json.dumps(data), encoding="utf-8"
            )
            return True, data

        for label, fn, expected_timeout in (
            ("positional", fn_with_timeout, 3.5),
            ("keyword_only", fn_keyword_only, None),
        ):
            with self.subTest(label=label):
                out = self.tmp / f"out-{label}"
                state = self.tmp / f"state-{label}.json"
                module = self.fake_opencode_module(fn)
                svc = self.make_service(
                    source="opencode",
                    out_dir=out,
                    state_file=state,
                    collect_timeout=3.5,
                )
                with mock.patch.dict(
                    sys.modules, {"av_bridge.opencode_live": module}
                ), mock.patch.object(
                    push_service, "_now_unix", return_value=1000
                ), mock.patch.object(
                    push_service, "send_rpc", return_value=_ok_send()
                ):
                    record = svc.run_tick(1)
                self.assertTrue(record["ok"], record)
                self.assertEqual(record["origin"], "opencode_live_module")
                self.assertEqual(record["sequence"], 1000)
                self.assertEqual(record["provider"], "opencode")
                self.assertEqual(record["hero_left_pct"], 62)
        self.assertEqual(seen[0][0], "pos")
        self.assertEqual(seen[0][1], self.tmp / "out-positional")
        self.assertEqual(seen[0][2], 3.5)
        self.assertEqual(seen[1][0], "kw")
        self.assertEqual(seen[1][1], self.tmp / "out-keyword_only")
        self.assertEqual(seen[1][2], {"timeout": 3.5})

    def test_opencode_cli_fallback_when_module_missing(self):
        cli_calls = []

        def fake_run(cmd, **kwargs):
            cli_calls.append((cmd, kwargs))
            out_dir = Path(cmd[cmd.index("--out") + 1])
            out_dir.mkdir(parents=True, exist_ok=True)
            data = _mock(OPENCODE_MOCK)
            data["sequence"] = 50
            (out_dir / "snapshot_opencode.json").write_text(
                json.dumps(data), encoding="utf-8"
            )
            return subprocess.CompletedProcess(cmd, 0, "wrote snapshot_opencode.json\n", "")

        svc = self.make_service(source="opencode", collect_timeout=4.0)
        with mock.patch.object(
            push_service.importlib,
            "import_module",
            side_effect=ModuleNotFoundError("av_bridge.opencode_live"),
        ), mock.patch.object(
            push_service.subprocess, "run", side_effect=fake_run
        ) as run_mock, mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send:
            record = svc.run_tick(1)

        self.assertTrue(record["ok"], record)
        self.assertEqual(record["origin"], "opencode_live_cli")
        self.assertEqual(record["sequence"], 1000)
        self.assertEqual(send.call_count, 1)
        self.assertEqual(run_mock.call_count, 1)
        cmd, kwargs = cli_calls[0]
        self.assertEqual(cmd[0], sys.executable)
        self.assertEqual(cmd[1:4], ["-m", "av_bridge.opencode_live", "--out"])
        self.assertEqual(Path(cmd[4]), self.out)
        self.assertEqual(kwargs["cwd"], str(BRIDGE_DIR))
        self.assertEqual(kwargs["timeout"], 4.0)
        self.assertTrue(kwargs["capture_output"])
        self.assertIn(str(BRIDGE_DIR), kwargs["env"]["PYTHONPATH"])

    def test_opencode_module_exception_falls_back_to_cli(self):
        def broken_collector(out_dir, **kwargs):
            raise RuntimeError("Bearer secret-token-value")

        def fake_run(cmd, **kwargs):
            out_dir = Path(cmd[cmd.index("--out") + 1])
            out_dir.mkdir(parents=True, exist_ok=True)
            data = _mock(OPENCODE_MOCK)
            (out_dir / "snapshot_opencode.json").write_text(
                json.dumps(data), encoding="utf-8"
            )
            return subprocess.CompletedProcess(cmd, 0, "", "")

        module = self.fake_opencode_module(broken_collector)
        svc = self.make_service(source="opencode")
        with mock.patch.dict(
            sys.modules, {"av_bridge.opencode_live": module}
        ), mock.patch.object(
            push_service.subprocess, "run", side_effect=fake_run
        ), mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ):
            record = svc.run_tick(1)
        self.assertTrue(record["ok"], record)
        self.assertEqual(record["origin"], "opencode_live_cli")
        self.assertNotIn("secret-token-value", json.dumps(record))
        self.assertEqual(record["provider"], "opencode")

    def test_opencode_failure_without_allow_sample_no_send_no_fake(self):
        # Stale/mock snapshot sitting in out_dir must not be pushed on failure.
        self.out.mkdir(parents=True, exist_ok=True)
        self.write_snapshot("snapshot_opencode.json", _mock(OPENCODE_MOCK), self.out)

        def failing_collector(out_dir, **kwargs):
            return False, "missing_credentials"

        module = self.fake_opencode_module(failing_collector)
        svc = self.make_service(source="opencode")
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.dict(
            sys.modules, {"av_bridge.opencode_live": module}
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send:
            rc = svc.run(once=True, out_stream=stdout, err_stream=stderr)
        self.assertEqual(rc, 1)
        send.assert_not_called()
        self.assertFalse(self.state.exists())
        log = stdout.getvalue()
        self.assertIn("sent=error", log)
        self.assertIn("error=missing_credentials", log)
        self.assertNotIn("sample=false", log)
        self.assertNotIn("sample=true", log)
        self.assertNotIn("sent=ok", log)
        self.assertIn("provider=-", log)
        self.assertIn("hero=-", log)
        self.assertIn("week=-", log)
        self.assertEqual(stderr.getvalue(), "")

    def test_opencode_both_module_and_cli_fail_no_secret_leak(self):
        def broken_collector(out_dir, **kwargs):
            raise RuntimeError("hidden failure")

        module = self.fake_opencode_module(broken_collector)
        failed = subprocess.CompletedProcess(
            ["python"],
            1,
            stdout="",
            stderr="error: opencode: missing_credentials\ntoken=SECRET_TOKEN_ABC\n",
        )
        svc = self.make_service(source="opencode")
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.dict(
            sys.modules, {"av_bridge.opencode_live": module}
        ), mock.patch.object(
            push_service.subprocess, "run", return_value=failed
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send:
            rc = svc.run(once=True, out_stream=stdout, err_stream=stderr)
        self.assertEqual(rc, 1)
        send.assert_not_called()
        log = stdout.getvalue()
        self.assertIn("error=opencode_live_failed:missing_credentials", log)
        combined = stdout.getvalue() + stderr.getvalue()
        self.assertNotIn("SECRET_TOKEN_ABC", combined)
        self.assertNotIn("hidden failure", combined)
        self.assertFalse(self.state.exists())

    def test_allow_sample_fallback_marks_sample_and_sends(self):
        def failing_collector(out_dir, **kwargs):
            return False, "missing_credentials"

        module = self.fake_opencode_module(failing_collector)
        stdout = io.StringIO()
        with mock.patch.dict(
            sys.modules, {"av_bridge.opencode_live": module}
        ), mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send, contextlib.redirect_stdout(stdout):
            rc = push_service.main(
                [
                    "--source",
                    "opencode",
                    "--allow-sample",
                    "--once",
                    "--json",
                    "--no-agent-deck",
                    "--out",
                    str(self.out),
                    "--state-file",
                    str(self.state),
                    "--workspace",
                    str(self.ws),
                ]
            )
        self.assertEqual(rc, 0)
        lines = stdout.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 1)
        record = json.loads(lines[0])
        self.assertTrue(record["ok"])
        self.assertTrue(record["sent"])
        self.assertTrue(record["sample"])
        self.assertEqual(record["origin"], "sample")
        self.assertEqual(record["fallback_error"], "missing_credentials")
        self.assertEqual(record["provider"], "opencode")
        self.assertEqual(record["state"], "demo")
        self.assertEqual(record["hero_left_pct"], 62)
        self.assertEqual(record["week_left_pct"], 70)
        self.assertEqual(send.call_count, 1)
        packet = bytes.fromhex(send.call_args.args[0])
        self.assertEqual(packet[6], 2)  # opencode
        self.assertEqual(packet[7], 8)  # demo phase
        self.assertIn("sample=true", push_service.format_log_line(record))

        # Console (non-JSON) log also explicitly marks sample=true.
        out2 = self.tmp / "out2"
        state2 = self.tmp / "state2.json"
        stdout2 = io.StringIO()
        with mock.patch.dict(
            sys.modules, {"av_bridge.opencode_live": module}
        ), mock.patch.object(
            push_service, "_now_unix", return_value=1001
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ), contextlib.redirect_stdout(stdout2):
            rc2 = push_service.main(
                [
                    "--source",
                    "opencode",
                    "--allow-sample",
                    "--once",
                    "--no-agent-deck",
                    "--out",
                    str(out2),
                    "--state-file",
                    str(state2),
                    "--workspace",
                    str(self.ws),
                ]
            )
        self.assertEqual(rc2, 0)
        self.assertIn("sample=true", stdout2.getvalue())
        self.assertIn("sent=ok", stdout2.getvalue())

    def test_claude_allow_sample_fallback_marks_sample(self):
        missing = self.tmp / "missing.json"
        stdout = io.StringIO()
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send, contextlib.redirect_stdout(stdout):
            rc = push_service.main(
                [
                    "--source",
                    "claude",
                    "--file",
                    str(missing),
                    "--allow-sample",
                    "--once",
                    "--json",
                    "--state-file",
                    str(self.state),
                    "--workspace",
                    str(self.ws),
                ]
            )
        self.assertEqual(rc, 0)
        record = json.loads(stdout.getvalue().strip())
        self.assertTrue(record["sent"])
        self.assertTrue(record["sample"])
        self.assertEqual(record["origin"], "sample")
        self.assertEqual(record["fallback_error"], "snapshot_missing")
        self.assertEqual(record["provider"], "claude_code")
        self.assertEqual(record["state"], "demo")
        self.assertEqual(send.call_count, 1)

    def test_invalid_snapshot_from_collector_fails_without_send(self):
        bad = _mock(OPENCODE_MOCK)
        bad["provider"] = "bogus"

        def bad_collector(out_dir, **kwargs):
            target = Path(out_dir) / "snapshot_opencode.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(bad), encoding="utf-8")
            return True, None

        module = self.fake_opencode_module(bad_collector)
        svc = self.make_service(source="opencode")
        with mock.patch.dict(
            sys.modules, {"av_bridge.opencode_live": module}
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send:
            record = svc.run_tick(1)
        self.assertFalse(record["ok"])
        self.assertFalse(record["sent"])
        self.assertEqual(record["error"], "invalid_snapshot:provider")
        self.assertIsNone(record["sequence"])
        send.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_pack_error_skips_send_and_does_not_consume_sequence(self):
        snap_file = self.write_claude()
        svc = self.make_service(file=snap_file)
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service,
            "pack_snapshot",
            side_effect=push_service.PacketValueError("unsupported_provider"),
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send:
            record = svc.run_tick(1)
        self.assertFalse(record["ok"])
        self.assertFalse(record["sent"])
        self.assertEqual(record["error"], "pack_failed:unsupported_provider")
        self.assertIsNone(record["sequence"])
        send.assert_not_called()
        self.assertFalse(self.state.exists())


class ClaudeCodexTests(ServiceTestBase):
    def test_claude_file_success_fields_and_log(self):
        snap_file = self.write_claude()
        svc = self.make_service(source="claude", file=snap_file)
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send:
            record = svc.run_tick(1)
        self.assertTrue(record["ok"], record)
        self.assertEqual(record["origin"], "file")
        self.assertFalse(record["sample"])
        self.assertEqual(record["provider"], "claude_code")
        self.assertEqual(record["state"], "normal")
        self.assertEqual(record["hero_left_pct"], 64)
        self.assertEqual(record["week_left_pct"], 41)
        self.assertEqual(record["sequence"], 1000)
        self.assertEqual(send.call_count, 1)
        packet = bytes.fromhex(send.call_args.args[0])
        self.assertEqual(packet[:4], b"AVL1")
        self.assertEqual(packet[6], 0)
        self.assertEqual(packet[7], 0)
        log = push_service.format_log_line(record)
        self.assertIn("source=claude", log)
        self.assertIn("seq=1000", log)
        self.assertIn("provider=claude_code", log)
        self.assertIn("state=normal", log)
        self.assertIn("hero=64", log)
        self.assertIn("week=41", log)
        self.assertIn("sent=ok", log)

    def test_bad_and_missing_files_fail_nonzero_without_send(self):
        bad_json = self.tmp / "bad.json"
        bad_json.write_text("{not json", encoding="utf-8")
        bad_schema_data = _mock(CLAUDE_MOCK) | {"state": "bogus"}
        bad_schema = self.write_snapshot("bad_schema.json", bad_schema_data)
        missing = self.tmp / "missing.json"
        cases = (
            ("claude", bad_json, "invalid_snapshot_json"),
            ("claude", bad_schema, "invalid_snapshot:state"),
            ("claude", missing, "snapshot_missing"),
            ("codex", bad_json, "invalid_snapshot_json"),
        )
        for index, (source, path, expected_error) in enumerate(cases):
            with self.subTest(case=index):
                state = self.tmp / f"bad-state-{index}.json"
                svc = self.make_service(
                    source=source, file=path, state_file=state
                )
                stdout = io.StringIO()
                with mock.patch.object(
                    push_service, "send_rpc", return_value=_ok_send()
                ) as send:
                    rc = svc.run(once=True, out_stream=stdout)
                self.assertEqual(rc, 1)
                send.assert_not_called()
                self.assertFalse(state.exists())
                log = stdout.getvalue()
                self.assertIn("sent=error", log)
                self.assertIn(f"error={expected_error}", log)

    def test_codex_file_success(self):
        snap_file = self.write_snapshot("codex.json", _mock(CODEX_MOCK))
        svc = self.make_service(source="codex", file=snap_file)
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send:
            record = svc.run_tick(1)
        self.assertTrue(record["ok"], record)
        self.assertEqual(record["provider"], "codex")
        self.assertEqual(record["state"], "pace")
        self.assertEqual(record["hero_left_pct"], 52)
        self.assertEqual(record["week_left_pct"], 67)
        self.assertEqual(record["sequence"], 1000)
        packet = bytes.fromhex(send.call_args.args[0])
        self.assertEqual(packet[6], 1)
        self.assertEqual(packet[7], 1)

    def test_claude_and_codex_live_input_dir_collection(self):
        in_dir = self.tmp / "inputs"
        in_dir.mkdir()
        (in_dir / "claude_statusline.json").write_text(
            json.dumps(_claude_payload()), encoding="utf-8"
        )
        (in_dir / "codex_rollout.jsonl").write_text(
            json.dumps(_codex_event()) + "\n", encoding="utf-8"
        )

        for source, provider, hero, week, phase in (
            # adapt_claude selects seven_day (used 59) as master for this
            # payload, so both master and weekly remaining are 41.
            ("claude", "claude_code", 41, 41, 0),
            ("codex", "codex", 52, 67, 1),
        ):
            with self.subTest(source=source):
                state = self.tmp / f"live-state-{source}.json"
                svc = self.make_service(
                    source=source,
                    input_dir=in_dir,
                    state_file=state,
                )
                with mock.patch.object(
                    push_service, "_now_unix", return_value=1000
                ), mock.patch.object(
                    push_service, "send_rpc", return_value=_ok_send()
                ) as send:
                    record = svc.run_tick(1)
                self.assertTrue(record["ok"], record)
                self.assertEqual(record["origin"], "live")
                self.assertFalse(record["sample"])
                self.assertEqual(record["provider"], provider)
                self.assertEqual(record["hero_left_pct"], hero)
                self.assertEqual(record["week_left_pct"], week)
                packet = bytes.fromhex(send.call_args.args[0])
                self.assertEqual(packet[7], phase)

    def test_live_input_missing_and_no_data_fail_without_send(self):
        empty_dir = self.tmp / "empty"
        empty_dir.mkdir()
        svc = self.make_service(source="claude", input_dir=empty_dir)
        with mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send:
            record = svc.run_tick(1)
        self.assertFalse(record["ok"])
        self.assertEqual(record["error"], "input_missing")
        send.assert_not_called()

        # live.collect_live_snapshot returning None (no official data) -> fail.
        with mock.patch.object(
            push_service.live_mod, "collect_live_snapshot", return_value=None
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send2:
            record2 = svc.run_tick(1)
        self.assertFalse(record2["ok"])
        self.assertEqual(record2["error"], "no_official_data")
        send2.assert_not_called()


class SendLoopTests(ServiceTestBase):
    def test_push_device_level_mocks_are_honored(self):
        snap_file = self.write_claude()
        svc = self.make_service(file=snap_file)
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service.push_device,
            "send_rpc",
            return_value=_ok_send(),
        ) as send:
            record = svc.run_tick(1)
        self.assertTrue(record["ok"], record)
        self.assertEqual(record["sequence"], 1000)
        self.assertEqual(send.call_count, 1)

        state2 = self.tmp / "state-hook.json"
        svc2 = self.make_service(file=snap_file, state_file=state2)
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service.push_device,
            "pack_snapshot",
            side_effect=push_service.PacketValueError("unsupported_state"),
        ), mock.patch.object(
            push_service.push_device,
            "send_rpc",
            return_value=_ok_send(),
        ) as send2:
            record2 = svc2.run_tick(1)
        self.assertFalse(record2["ok"])
        self.assertEqual(record2["error"], "pack_failed:unsupported_state")
        self.assertEqual(send2.call_count, 0)

    def test_interpret_send_result_statuses(self):
        cases = (
            (_ok_send(0), (True, 0, None)),
            (
                {
                    "ok": True,
                    "response": {"response": {"bytes": [0, 1]}},
                },
                (True, 0, None),
            ),
            (_ok_send(1), (False, 1, "status_0x01")),
            (_ok_send(2), (False, 2, "status_0x02")),
            (
                {"ok": True, "response": {"response": {"bytes": []}}},
                (False, None, "missing_status"),
            ),
            (
                {"ok": True, "response": {"bytes": []}},
                (False, None, "missing_status"),
            ),
            (
                {"ok": False, "error": "timeout"},
                (False, None, "timeout"),
            ),
            (
                {"ok": False},
                (False, None, "rpc_failed"),
            ),
            ("not-a-dict", (False, None, "invalid_response")),
            (
                {"ok": True, "response": {"response": {"bytes": [True]}}},
                (False, None, "invalid_status"),
            ),
        )
        for result, expected in cases:
            with self.subTest(result=result):
                self.assertEqual(push_service._interpret_send_result(result), expected)

    def test_once_rejected_status_01_nonzero_and_state_still_advances(self):
        snap_file = self.write_claude()
        stdout = io.StringIO()
        stderr = io.StringIO()
        svc = self.make_service(file=snap_file)
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service,
            "send_rpc",
            side_effect=[_ok_send(0x01)],
        ) as send:
            rc = svc.run(once=True, out_stream=stdout, err_stream=stderr)
        self.assertEqual(rc, 1)
        self.assertEqual(send.call_count, 1)
        log = stdout.getvalue().strip()
        self.assertIn("sent=error", log)
        self.assertIn("error=status_0x01", log)
        self.assertIn("seq=1000", log)
        self.assertEqual(read_sequence_state(self.state), 1000)
        self.assertEqual(stderr.getvalue(), "")

        # A new instance/attempt uses a higher sequence (never reuses 1000).
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ):
            next_record = self.make_service(file=snap_file).run_tick(1)
        self.assertTrue(next_record["ok"])
        self.assertEqual(next_record["sequence"], 1001)

    def test_max_ticks_continues_after_failure_and_exits_nonzero(self):
        snap_file = self.write_claude()
        svc = self.make_service(file=snap_file)
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.object(
            push_service,
            "_now_unix",
            side_effect=[1000, 1001, 1002],
        ), mock.patch.object(
            push_service,
            "send_rpc",
            side_effect=[
                _ok_send(0x01),
                _fail_send("timeout"),
                _ok_send(0x00),
            ],
        ) as send, mock.patch.object(push_service.time, "sleep") as sleep:
            rc = svc.run(
                max_ticks=3, out_stream=stdout, err_stream=stderr
            )
        self.assertEqual(rc, 1)
        self.assertEqual(send.call_count, 3)
        self.assertEqual(
            [call.args[0] for call in sleep.call_args_list], [4.0, 4.0]
        )
        lines = stdout.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertIn("sent=error", lines[0])
        self.assertIn("error=status_0x01", lines[0])
        self.assertIn("seq=1000", lines[0])
        self.assertIn("sent=error", lines[1])
        self.assertIn("error=timeout", lines[1])
        self.assertIn("seq=1001", lines[1])
        self.assertIn("sent=ok", lines[2])
        self.assertIn("seq=1002", lines[2])
        self.assertEqual(read_sequence_state(self.state), 1002)
        self.assertEqual(stderr.getvalue(), "")

    def test_loop_mode_survives_failure_and_ctrl_c_exits_zero(self):
        snap_file = self.write_claude()
        svc = self.make_service(file=snap_file)
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.object(
            push_service, "_now_unix", side_effect=[1000, 1001]
        ), mock.patch.object(
            push_service,
            "send_rpc",
            side_effect=[_fail_send("timeout"), _ok_send()],
        ) as send, mock.patch.object(
            push_service.time,
            "sleep",
            side_effect=[None, KeyboardInterrupt()],
        ) as sleep:
            rc = svc.run(out_stream=stdout, err_stream=stderr)
        self.assertEqual(rc, 0)
        self.assertEqual(send.call_count, 2)
        self.assertEqual(sleep.call_count, 2)
        lines = stdout.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("sent=error", lines[0])
        self.assertIn("error=timeout", lines[0])
        self.assertIn("sent=ok", lines[1])
        self.assertIn("interrupted", stderr.getvalue())
        self.assertEqual(read_sequence_state(self.state), 1001)

    def test_send_exception_caught_and_loop_continues(self):
        snap_file = self.write_claude()
        svc = self.make_service(file=snap_file)
        stdout = io.StringIO()
        with mock.patch.object(
            push_service, "_now_unix", side_effect=[1000, 1001]
        ), mock.patch.object(
            push_service,
            "send_rpc",
            side_effect=[RuntimeError("Bearer SECRET_TOKEN_X"), _ok_send()],
        ) as send, mock.patch.object(push_service.time, "sleep"):
            rc = svc.run(max_ticks=2, out_stream=stdout)
        self.assertEqual(rc, 1)
        self.assertEqual(send.call_count, 2)
        lines = stdout.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("error=send_exception", lines[0])
        self.assertIn("sent=ok", lines[1])
        self.assertNotIn("SECRET_TOKEN_X", stdout.getvalue())

    def test_logs_and_json_do_not_leak_raw_response_or_credentials(self):
        snap_file = self.write_claude()
        secret_result = _fail_send(
            "rpc_failed",
            response={
                "raw": "RAW_SECRET_RESPONSE",
                "secret": "cookie=ABC",
            },
            detail="Bearer SECRET_TOKEN_XYZ",
        )
        svc = self.make_service(file=snap_file)
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=secret_result
        ):
            rc = svc.run(once=True, out_stream=stdout, err_stream=stderr)
        self.assertEqual(rc, 1)
        combined = stdout.getvalue() + stderr.getvalue()
        for secret in (
            "RAW_SECRET_RESPONSE",
            "cookie=ABC",
            "SECRET_TOKEN_XYZ",
        ):
            self.assertNotIn(secret, combined)
        self.assertIn("sent=error", stdout.getvalue())
        self.assertIn("error=rpc_failed", stdout.getvalue())

        # JSON mode also excludes raw response/detail fields.
        state2 = self.tmp / "json-state.json"
        json_svc = self.make_service(
            file=snap_file, state_file=state2, json_mode=True
        )
        json_out = io.StringIO()
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=secret_result
        ):
            rc2 = json_svc.run(once=True, out_stream=json_out)
        self.assertEqual(rc2, 1)
        text = json_out.getvalue()
        for secret in (
            "RAW_SECRET_RESPONSE",
            "cookie=ABC",
            "SECRET_TOKEN_XYZ",
        ):
            self.assertNotIn(secret, text)
        record = json.loads(text.strip())
        self.assertNotIn("response", record)
        self.assertNotIn("detail", record)
        self.assertNotIn("hex", record)
        self.assertEqual(record["error"], "rpc_failed")
        self.assertFalse(record["ok"])
        self.assertFalse(record["sent"])

    def test_max_ticks_json_ndjson_sequences_sleep_and_final(self):
        snap_file = self.write_claude()
        stdout = io.StringIO()
        with mock.patch.object(
            push_service, "_now_unix", side_effect=[1000, 1001, 1002]
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send, mock.patch.object(
            push_service.time, "sleep"
        ) as sleep, contextlib.redirect_stdout(stdout):
            rc = push_service.main(
                [
                    "--source",
                    "claude",
                    "--file",
                    str(snap_file),
                    "--max-ticks",
                    "3",
                    "--interval",
                    "2.5",
                    "--state-file",
                    str(self.state),
                    "--out",
                    str(self.out),
                    "--json",
                    "--workspace",
                    str(self.ws),
                ]
            )
        self.assertEqual(rc, 0)
        self.assertEqual(send.call_count, 3)
        self.assertEqual(
            [call.args[0] for call in sleep.call_args_list], [2.5, 2.5]
        )
        lines = stdout.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 3)
        records = [json.loads(line) for line in lines]
        self.assertEqual([r["tick"] for r in records], [1, 2, 3])
        self.assertEqual([r["sequence"] for r in records], [1000, 1001, 1002])
        self.assertEqual([r["final"] for r in records], [False, False, True])
        for record in records:
            self.assertTrue(record["ok"])
            self.assertTrue(record["sent"])
            self.assertEqual(record["status"], 0)
            self.assertFalse(record["sample"])
            self.assertEqual(record["source"], "claude")
            self.assertEqual(record["provider"], "claude_code")
            self.assertEqual(record["state"], "normal")
            self.assertEqual(record["hero_left_pct"], 64)
            self.assertEqual(record["week_left_pct"], 41)
        self.assertEqual(read_sequence_state(self.state), 1002)

    def test_once_json_single_object_and_args_forwarded(self):
        snap_file = self.write_claude()
        stdout = io.StringIO()
        custom_ws = self.tmp / "custom_ws"
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send, contextlib.redirect_stdout(stdout):
            rc = push_service.main(
                [
                    "--source",
                    "claude",
                    "--file",
                    str(snap_file),
                    "--once",
                    "--json",
                    "--project",
                    "custom/proj",
                    "--device-id",
                    "dev-1",
                    "--workspace",
                    str(custom_ws),
                    "--state-file",
                    str(self.state),
                    "--out",
                    str(self.out),
                    "--timeout",
                    "7",
                    "--collect-timeout",
                    "2.5",
                ]
            )
        self.assertEqual(rc, 0)
        lines = stdout.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 1)
        record = json.loads(lines[0])
        self.assertTrue(record["ok"])
        self.assertTrue(record["final"])
        self.assertEqual(record["tick"], 1)
        self.assertEqual(record["origin"], "file")
        send.assert_called_once()
        self.assertEqual(
            Path(send.call_args.kwargs["workspace"]), custom_ws
        )
        self.assertEqual(send.call_args.kwargs["project"], "custom/proj")
        self.assertEqual(send.call_args.kwargs["device_id"], "dev-1")
        self.assertEqual(send.call_args.kwargs["timeout"], 7.0)

    def test_parser_defaults_and_invalid_arguments_exit_2(self):
        defaults = push_service._build_parser().parse_args([])
        self.assertEqual(defaults.source, "opencode")
        self.assertEqual(defaults.interval, 4.0)
        self.assertEqual(defaults.project, "projects/token_dial")
        self.assertEqual(defaults.workspace, str(push_service.DEFAULT_WORKSPACE))
        self.assertFalse(defaults.once)
        self.assertIsNone(defaults.max_ticks)
        self.assertFalse(defaults.allow_sample)
        self.assertFalse(defaults.json)
        self.assertEqual(defaults.timeout, 12.0)
        self.assertEqual(defaults.collect_timeout, 6.0)
        self.assertIsNone(defaults.agent_deck)
        self.assertTrue(
            push_service._build_parser().parse_args(["--no-agent-deck"]).agent_deck
            is False
        )
        self.assertTrue(
            push_service._build_parser().parse_args(["--agent-deck"]).agent_deck
            is True
        )

        bad_argvs = (
            ["--interval", "15"],
            ["--interval", "16"],
            ["--interval", "-0.1"],
            ["--interval", "nan"],
            ["--interval", "inf"],
            ["--once", "--max-ticks", "1"],
            ["--max-ticks", "0"],
            ["--timeout", "0"],
            ["--collect-timeout", "0"],
            ["--source", "opencode", "--file", "snapshot.json"],
            ["--source", "bogus"],
        )
        for argv in bad_argvs:
            with self.subTest(argv=argv):
                stderr = io.StringIO()
                with contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as ctx:
                        push_service.main(argv)
                self.assertEqual(ctx.exception.code, 2)

    def test_help_cli_via_subprocess(self):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(BRIDGE_DIR)
        proc = subprocess.run(
            [sys.executable, "-m", "av_bridge.push_service", "--help"],
            cwd=str(BRIDGE_DIR),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for option in (
            "--source",
            "--interval",
            "--once",
            "--max-ticks",
            "--state-file",
            "--agent-deck",
            "--no-agent-deck",
            "--allow-sample",
            "--json",
            "--raw-rpc",
            "0x2001",
        ):
            self.assertIn(option, proc.stdout)


class RawRpcSendTests(ServiceTestBase):
    def test_raw_rpc_reuses_single_client_and_never_spawns_cli(self):
        snap_file = self.write_claude()
        gateway = mock.MagicMock()
        gateway.call.return_value = b"\x00"
        created = []

        def factory(**kwargs):
            created.append(kwargs)
            return gateway

        svc = self.make_service(file=snap_file, raw_rpc=True)
        with mock.patch.object(push_service, "GatewayRawRpc", side_effect=factory), \
                mock.patch.object(push_service, "send_rpc", side_effect=AssertionError("cli")), \
                mock.patch.object(push_service, "_now_unix", return_value=1000):
            first = svc.run_tick(1)
            second = svc.run_tick(2)
        self.assertTrue(first["ok"])
        self.assertTrue(first["sent"])
        self.assertEqual(first["status"], 0)
        self.assertEqual(second["sequence"], 1001)
        self.assertTrue(second["ok"])
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0]["workspace"], self.ws)
        self.assertEqual(created[0]["project"], push_service.DEFAULT_PROJECT)
        self.assertIs(svc._raw_gateway, gateway)
        self.assertEqual(gateway.call.call_count, 2)
        args = gateway.call.call_args_list[0][0]
        self.assertEqual(args[0], 0x2001)
        self.assertEqual(args[1], 1)
        self.assertEqual(len(args[2]), 64)
        self.assertEqual(args[3], int(svc.rpc_timeout * 1000))

    def test_raw_rpc_nonzero_status_is_rejected_without_cli_fallback(self):
        snap_file = self.write_claude()
        gateway = mock.MagicMock()
        gateway.call.return_value = b"\x01"
        svc = self.make_service(file=snap_file, raw_rpc=True)
        with mock.patch.object(push_service, "GatewayRawRpc", return_value=gateway), \
                mock.patch.object(push_service, "send_rpc", side_effect=AssertionError("cli")), \
                mock.patch.object(push_service, "_now_unix", return_value=1000):
            record = svc.run_tick(1)
        self.assertFalse(record["ok"])
        self.assertFalse(record["sent"])
        self.assertEqual(record["error"], "rpc_rejected")
        gateway.reset.assert_not_called()
        self.assertIs(svc._raw_gateway, gateway)

    def test_raw_rpc_fallback_codes_use_cli_and_keep_shared_client(self):
        for index, code in enumerate(
            ("gateway_unavailable", "gateway_timeout", "network_error", "timeout")
        ):
            with self.subTest(code=code):
                snap_file = self.write_claude()
                gateway = mock.MagicMock()
                gateway.call.side_effect = [RawRpcError(code), b"\x00"]
                svc = self.make_service(
                    file=snap_file,
                    raw_rpc=True,
                    state_file=self.tmp / f"state-fallback-{index}.json",
                )
                cli_calls = []

                def fake_cli(payload_hex, **kwargs):
                    cli_calls.append((payload_hex, kwargs))
                    return _ok_send()

                with mock.patch.object(
                    push_service, "GatewayRawRpc", return_value=gateway
                ) as gateway_cls, mock.patch.object(
                    push_service, "send_rpc", side_effect=fake_cli
                ), mock.patch.object(push_service, "_now_unix", return_value=1000):
                    first = svc.run_tick(1)
                    second = svc.run_tick(2)
                self.assertTrue(first["ok"], code)
                self.assertEqual(len(cli_calls), 1)
                payload_hex, kwargs = cli_calls[0]
                self.assertEqual(len(payload_hex), 128)
                self.assertEqual(kwargs["workspace"], self.ws)
                self.assertEqual(kwargs["project"], push_service.DEFAULT_PROJECT)
                self.assertEqual(kwargs["timeout"], svc.rpc_timeout)
                gateway.reset.assert_called_once()
                gateway.close.assert_not_called()
                self.assertIs(svc._raw_gateway, gateway)
                gateway_cls.assert_called_once()
                self.assertEqual(gateway.call.call_count, 2)
                self.assertTrue(second["ok"], code)

    def test_raw_rpc_non_fallback_errors_do_not_spawn_cli(self):
        for index, code in enumerate(("http_500", "rpc_rejected", "invalid_response")):
            with self.subTest(code=code):
                snap_file = self.write_claude()
                gateway = mock.MagicMock()
                gateway.call.side_effect = RawRpcError(code)
                svc = self.make_service(
                    file=snap_file,
                    raw_rpc=True,
                    state_file=self.tmp / f"state-nofallback-{index}.json",
                )
                with mock.patch.object(
                    push_service, "GatewayRawRpc", return_value=gateway
                ), mock.patch.object(
                    push_service, "send_rpc", side_effect=AssertionError("cli")
                ), mock.patch.object(push_service, "_now_unix", return_value=1000):
                    record = svc.run_tick(1)
                self.assertFalse(record["ok"])
                self.assertEqual(record["error"], code)
                gateway.reset.assert_called_once()
                self.assertIs(svc._raw_gateway, gateway)

    def test_raw_rpc_cli_fallback_failure_reports_raw_error(self):
        snap_file = self.write_claude()
        gateway = mock.MagicMock()
        gateway.call.side_effect = RawRpcError("network_error")
        svc = self.make_service(file=snap_file, raw_rpc=True)
        with mock.patch.object(push_service, "GatewayRawRpc", return_value=gateway), \
                mock.patch.object(
                    push_service, "send_rpc", side_effect=RuntimeError("boom")
                ), mock.patch.object(push_service, "_now_unix", return_value=1000):
            record = svc.run_tick(1)
        self.assertFalse(record["ok"])
        self.assertEqual(record["error"], "network_error")

    def test_raw_rpc_409_reconciles_orphaned_claim_then_next_tick_sends(self):
        snap_file = self.write_claude()
        gateway = mock.MagicMock()
        gateway.call.side_effect = [RawRpcError("http_409"), b"\x00"]
        gateway.has_orphaned_claim.return_value = True
        svc = self.make_service(file=snap_file, raw_rpc=True, device_id="dev-1")
        with mock.patch.object(push_service, "GatewayRawRpc", return_value=gateway), \
                mock.patch.object(push_service, "send_rpc", side_effect=AssertionError("cli")), \
                mock.patch.object(push_service, "reconcile_device", return_value={"ok": True}) as reconcile, \
                mock.patch.object(push_service, "_now_unix", return_value=1000):
            first = svc.run_tick(1)
            second = svc.run_tick(2)
        self.assertFalse(first["ok"])
        self.assertEqual(first["error"], "http_409")
        reconcile.assert_called_once_with(
            workspace=self.ws,
            project=push_service.DEFAULT_PROJECT,
            device_id="dev-1",
            python=None,
        )
        gateway.has_orphaned_claim.assert_called_once()
        self.assertTrue(second["ok"])
        self.assertTrue(second["sent"])
        self.assertEqual(gateway.call.call_count, 2)

    def test_raw_rpc_409_without_orphaned_claim_skips_reconcile(self):
        snap_file = self.write_claude()
        gateway = mock.MagicMock()
        gateway.call.side_effect = RawRpcError("http_409")
        gateway.has_orphaned_claim.return_value = False
        svc = self.make_service(file=snap_file, raw_rpc=True, device_id="dev-1")
        with mock.patch.object(push_service, "GatewayRawRpc", return_value=gateway), \
                mock.patch.object(push_service, "send_rpc", side_effect=AssertionError("cli")), \
                mock.patch.object(push_service, "reconcile_device") as reconcile, \
                mock.patch.object(push_service, "_now_unix", return_value=1000):
            record = svc.run_tick(1)
        self.assertFalse(record["ok"])
        self.assertEqual(record["error"], "http_409")
        reconcile.assert_not_called()

    def test_raw_rpc_cli_fallback_rpc_failed_reconciles_orphaned_claim(self):
        snap_file = self.write_claude()
        gateway = mock.MagicMock()
        gateway.call.side_effect = RawRpcError("network_error")
        gateway.has_orphaned_claim.return_value = True
        svc = self.make_service(file=snap_file, raw_rpc=True, device_id="dev-1")
        with mock.patch.object(push_service, "GatewayRawRpc", return_value=gateway), \
                mock.patch.object(push_service, "send_rpc", return_value=_fail_send("rpc_failed")), \
                mock.patch.object(push_service, "reconcile_device", return_value={"ok": True}) as reconcile, \
                mock.patch.object(push_service, "_now_unix", return_value=1000):
            record = svc.run_tick(1)
        self.assertFalse(record["ok"])
        self.assertEqual(record["error"], "rpc_failed")
        reconcile.assert_called_once()

    def test_agent_worker_shares_gateway_client_with_push_service(self):
        snap_file = self.write_claude()
        for index, raw_rpc in enumerate((True, False)):
            with self.subTest(raw_rpc=raw_rpc):
                gateway = mock.MagicMock()
                gateway.call.return_value = b"\x00"
                created = []
                worker_kwargs = {}

                def factory(**kwargs):
                    created.append(kwargs)
                    return gateway

                class FakeWorker:
                    def __init__(self, **kwargs):
                        worker_kwargs.update(kwargs)

                    def start(self):
                        return None

                    def stop(self, timeout=None):
                        return True

                svc = self.make_service(
                    file=snap_file,
                    raw_rpc=raw_rpc,
                    agent_deck=True,
                    state_file=self.tmp / f"state-agent-{index}.json",
                )
                with mock.patch.object(
                    push_service, "GatewayRawRpc", side_effect=factory
                ), mock.patch.object(
                    push_service, "AgentWorker", FakeWorker
                ), mock.patch.object(
                    push_service, "OpenCodeSessions", return_value=mock.MagicMock()
                ), mock.patch.object(
                    push_service, "send_rpc", return_value=_ok_send()
                ) as cli, mock.patch.object(
                    push_service, "_now_unix", return_value=1000
                ):
                    rc = svc.run(
                        once=True,
                        out_stream=io.StringIO(),
                        err_stream=io.StringIO(),
                    )
                self.assertEqual(rc, 0)
                self.assertEqual(len(created), 1)
                self.assertEqual(worker_kwargs["rpc"], gateway.call)
                gateway.close.assert_called_once()
                self.assertIsNone(svc._raw_gateway)
                if raw_rpc:
                    cli.assert_not_called()
                    gateway.call.assert_called_once()
                else:
                    cli.assert_called_once()
                    gateway.call.assert_not_called()


class CrossProcessTests(ServiceTestBase):
    def test_cross_process_cli_sequence_increments_with_fake_workspace(self):
        fake_ws = self.tmp / "fake_ws"
        fake_ws.mkdir()
        (fake_ws / "mosaico.py").write_text(
            "import json, sys\n"
            "from pathlib import Path\n"
            "log = Path(__file__).with_name('rpc_calls.jsonl')\n"
            "with log.open('a', encoding='utf-8') as handle:\n"
            "    handle.write(json.dumps(sys.argv[1:]) + '\\n')\n"
            "print(json.dumps({'ok': True, 'command': 'rpc', 'status': 'succeeded', 'response': {'bytes': [0]}}))\n",
            encoding="utf-8",
        )
        snap_file = self.write_claude()
        cmd = [
            sys.executable,
            "-m",
            "av_bridge.push_service",
            "--source",
            "claude",
            "--file",
            str(snap_file),
            "--once",
            "--json",
            "--workspace",
            str(fake_ws),
            "--project",
            "projects/token_dial",
            "--device-id",
            "dev-x",
            "--state-file",
            str(self.state),
            "--out",
            str(self.out),
        ]
        env = dict(os.environ)
        env["PYTHONPATH"] = str(BRIDGE_DIR)
        first_proc = subprocess.run(
            cmd,
            cwd=str(BRIDGE_DIR),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        second_proc = subprocess.run(
            cmd,
            cwd=str(BRIDGE_DIR),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        self.assertEqual(first_proc.returncode, 0, first_proc.stderr)
        self.assertEqual(second_proc.returncode, 0, second_proc.stderr)
        first = json.loads(first_proc.stdout.strip())
        second = json.loads(second_proc.stdout.strip())
        self.assertTrue(first["ok"])
        self.assertTrue(second["ok"])
        self.assertGreater(second["sequence"], first["sequence"])
        self.assertGreaterEqual(first["sequence"], 101)
        self.assertEqual(read_sequence_state(self.state), second["sequence"])

        call_lines = (fake_ws / "rpc_calls.jsonl").read_text(
            encoding="utf-8"
        ).splitlines()
        self.assertEqual(len(call_lines), 2)
        for call_line, record in zip(call_lines, (first, second)):
            argv = json.loads(call_line)
            self.assertEqual(argv[0:5], ["iris", "rpc", "0x2001", "1", "--payload-hex"])
            payload_hex = argv[5]
            self.assertRegex(payload_hex, r"^[0-9a-f]{128}$")
            self.assertEqual(argv[argv.index("--project") + 1], "projects/token_dial")
            self.assertIn("--json", argv)
            self.assertEqual(argv[argv.index("--device-id") + 1], "dev-x")
            packet = bytes.fromhex(payload_hex)
            self.assertEqual(packet[:4], b"AVL1")
            self.assertEqual(packet[6], 0)
            self.assertEqual(
                struct.unpack_from("<I", packet, 50)[0], record["sequence"]
            )


class AgentDeckIntegrationTests(ServiceTestBase):
    def test_resolve_agent_deck_defaults_and_env(self):
        resolve = push_service._resolve_agent_deck
        self.assertTrue(resolve(None, "opencode", {}))
        self.assertTrue(resolve(None, "opencode", {"TOKEN_DIAL_AGENT_DECK": "1"}))
        for value in ("0", "false", "FALSE", "off", "no", " 0 "):
            self.assertFalse(
                resolve(None, "opencode", {"TOKEN_DIAL_AGENT_DECK": value}),
                value,
            )
        self.assertFalse(resolve(None, "claude", {}))
        self.assertFalse(resolve(None, "codex", {}))
        self.assertTrue(resolve(True, "claude", {"TOKEN_DIAL_AGENT_DECK": "0"}))
        self.assertFalse(resolve(False, "opencode", {}))
        self.assertFalse(
            PushService(
                source="opencode", workspace=self.ws, out_dir=self.out,
                state_file=self.state, agent_deck=False,
            ).agent_deck
        )
        with mock.patch.dict(os.environ, {"TOKEN_DIAL_AGENT_DECK": "0"}):
            svc = PushService(
                source="opencode", workspace=self.ws, out_dir=self.out,
                state_file=self.state,
            )
        self.assertFalse(svc.agent_deck)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TOKEN_DIAL_AGENT_DECK", None)
            svc2 = PushService(
                source="opencode", workspace=self.ws, out_dir=self.out,
                state_file=self.state,
            )
        self.assertTrue(svc2.agent_deck)

    def test_worker_started_and_stopped_on_success_and_keyboard_interrupt(self):
        events: list[str] = []

        class FakeWorker:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

            def start(self):
                events.append("start")

            def stop(self, timeout=None):
                events.append(f"stop:{timeout}")
                return True

        snap_file = self.write_claude()
        svc = self.make_service(
            file=snap_file,
            agent_deck=True,
            agent_worker_factory=lambda: FakeWorker(),
        )
        out = io.StringIO()
        err = io.StringIO()
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ):
            rc = svc.run(once=True, out_stream=out, err_stream=err)
        self.assertEqual(rc, 0)
        self.assertEqual(events, ["start", "stop:2.0"])
        self.assertEqual(svc.agent_deck_status, "stopped")
        self.assertEqual(err.getvalue(), "")

        events.clear()
        svc2 = self.make_service(
            file=snap_file,
            agent_deck=True,
            agent_worker_factory=lambda: FakeWorker(),
        )
        err2 = io.StringIO()
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", side_effect=KeyboardInterrupt()
        ):
            rc2 = svc2.run(once=True, out_stream=io.StringIO(), err_stream=err2)
        self.assertEqual(rc2, 0)
        self.assertEqual(events, ["start", "stop:2.0"])
        self.assertIn("interrupted", err2.getvalue())

    def test_disable_flag_env_and_parser_skip_worker_factory(self):
        snap_file = self.write_claude()

        def bad_factory():
            raise AssertionError("factory must not be called")

        svc = self.make_service(
            file=snap_file,
            agent_deck=False,
            agent_worker_factory=bad_factory,
        )
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ):
            rc = svc.run(once=True, out_stream=io.StringIO())
        self.assertEqual(rc, 0)
        self.assertEqual(svc.agent_deck_status, "disabled")

        with mock.patch.dict(os.environ, {"TOKEN_DIAL_AGENT_DECK": "0"}):
            env_svc = PushService(
                source="opencode",
                workspace=self.ws,
                out_dir=self.out,
                state_file=self.state,
                agent_worker_factory=bad_factory,
            )
        self.assertFalse(env_svc.agent_deck)
        self.assertEqual(env_svc.agent_deck_status, "disabled")

        out = io.StringIO()
        with mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ), contextlib.redirect_stdout(out):
            rc2 = push_service.main(
                [
                    "--source",
                    "claude",
                    "--file",
                    str(snap_file),
                    "--once",
                    "--no-agent-deck",
                    "--json",
                    "--state-file",
                    str(self.state),
                    "--out",
                    str(self.out),
                    "--workspace",
                    str(self.ws),
                ]
            )
        self.assertEqual(rc2, 0)
        self.assertTrue(json.loads(out.getvalue().strip())["sent"])

    def test_worker_init_failure_warns_once_and_heartbeat_continues(self):
        snap_file = self.write_claude()

        def broken_factory():
            raise RuntimeError("Bearer SECRET_TOKEN_ABC")

        svc = self.make_service(
            file=snap_file,
            agent_deck=True,
            agent_worker_factory=broken_factory,
        )
        out = io.StringIO()
        err = io.StringIO()
        with mock.patch.object(
            push_service, "_now_unix", side_effect=[1000, 1001]
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ) as send, mock.patch.object(push_service.time, "sleep"):
            rc = svc.run(max_ticks=2, out_stream=out, err_stream=err)
        self.assertEqual(rc, 0)
        self.assertEqual(send.call_count, 2)
        self.assertEqual(err.getvalue().count("warning: agent_deck:"), 1)
        self.assertIn("RuntimeError", err.getvalue())
        self.assertNotIn("SECRET_TOKEN_ABC", err.getvalue() + out.getvalue())
        self.assertEqual(svc.agent_deck_status, "unavailable:RuntimeError")
        self.assertEqual(len(out.getvalue().strip().splitlines()), 2)
        self.assertIn("sent=ok", out.getvalue())

    def test_missing_opencode_state_warns_without_failing_push(self):
        snap_file = self.write_claude()
        missing_state = self.tmp / "missing_opencode_state.json"
        err = io.StringIO()
        out = io.StringIO()
        with mock.patch.dict(
            os.environ, {"TOKEN_DIAL_OPENCODE_STATE": str(missing_state)}
        ):
            svc = self.make_service(
                file=snap_file, agent_deck=True, agent_worker_factory=None
            )
            with mock.patch.object(
                push_service, "_now_unix", return_value=1000
            ), mock.patch.object(
                push_service, "send_rpc", return_value=_ok_send()
            ) as send:
                rc = svc.run(once=True, out_stream=out, err_stream=err)
        self.assertEqual(rc, 0)
        self.assertEqual(send.call_count, 1)
        self.assertIn("warning: agent_deck: state_unavailable", err.getvalue())
        self.assertEqual(svc.agent_deck_status, "unavailable:state_unavailable")

    def test_cli_agent_deck_flag_creates_and_stops_patched_worker(self):
        events: list[str] = []

        class FakeWorker:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

            def start(self):
                events.append("start")

            def stop(self, timeout=None):
                events.append("stop")
                return True

        snap_file = self.write_claude()
        out = io.StringIO()
        err = io.StringIO()
        with mock.patch.object(
            push_service, "AgentWorker", FakeWorker
        ), mock.patch.object(
            push_service, "_now_unix", return_value=1000
        ), mock.patch.object(
            push_service, "send_rpc", return_value=_ok_send()
        ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = push_service.main(
                [
                    "--source",
                    "claude",
                    "--file",
                    str(snap_file),
                    "--once",
                    "--agent-deck",
                    "--state-file",
                    str(self.state),
                    "--out",
                    str(self.out),
                    "--workspace",
                    str(self.ws),
                ]
            )
        self.assertEqual(rc, 0, err.getvalue())
        self.assertEqual(events, ["start", "stop"])
        self.assertEqual(err.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
