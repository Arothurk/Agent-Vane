"""Unit tests for Token Dial v1.0 Agent Deck host code.

Covers opencode_agents (OpenCodeSessions, transcription, rendering, protocol
re-exports), agent_protocol (AGS1/AGP1/AVS1/AUD1), gateway_raw_rpc (local mock
HTTP server) and agent_worker (fake RPC/session/transcriber/prompt).
No real OpenCode writes, no real Gateway/device, no credentials.
"""

from __future__ import annotations

import base64
import contextlib
import http.server
import importlib.util
import io
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
import wave
from pathlib import Path
from unittest import mock

BRIDGE_DIR = Path(__file__).resolve().parents[1]
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from av_bridge import agent_protocol, agent_worker, gateway_raw_rpc, opencode_agents  # noqa: E402
from av_bridge.agent_protocol import (  # noqa: E402
    AGENT_MAX_TOTAL_BYTES,
    AGENT_RPC_MAX_BYTES,
    AGENT_SYNC_CHUNK_HEADER_SIZE,
    AGENT_SYNC_CHUNK_MAGIC,
    ProtocolError,
    build_poll,
    build_voice_chunk,
    build_voice_status,
    pack_agent_sync,
    parse_poll,
    parse_voice_chunk,
    split_sync_request,
)
from av_bridge.agent_worker import AgentWorker  # noqa: E402
from av_bridge.gateway_raw_rpc import (  # noqa: E402
    GatewayRawRpc,
    RawRpcError,
    parse_raw_rpc_response,
)
from av_bridge.opencode_agents import (  # noqa: E402
    OpenCodeAgentsError,
    OpenCodeSessions,
    TranscriptionError,
    build_hex_transcribe_command,
    build_sapi_command,
    build_sapi_script,
    clear_strip_cache,
    find_hex_binary,
    render_text_strip,
    render_title_strip,
)

FAKE_PASSWORD = "test-secret-pass-123"
FAKE_URL = "http://127.0.0.1:4096"


class FakeHTTP:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": dict(headers),
                "body": body,
                "timeout": timeout,
            }
        )
        if not self.responses:
            raise AssertionError("unexpected HTTP call")
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        status, payload = response
        if isinstance(payload, (dict, list)):
            payload = json.dumps(payload).encode("utf-8")
        elif isinstance(payload, str):
            payload = payload.encode("utf-8")
        return status, payload


def _state_file(tmp: Path, password: str = FAKE_PASSWORD, url: str = FAKE_URL) -> Path:
    tmp.mkdir(parents=True, exist_ok=True)
    path = tmp / "service.json"
    path.write_text(
        json.dumps({"url": url, "password": password, "version": "2.6.6"}),
        encoding="utf-8",
    )
    return path


def _sessions_client_with(tmp: Path, responses, **kwargs):
    state = kwargs.pop("state_file", None) or _state_file(tmp)
    fake = FakeHTTP(responses)
    sessions = OpenCodeSessions(
        state_file=state,
        environ=kwargs.pop("environ", {}),
        http_request=fake,
        **kwargs,
    )
    return sessions, fake


class OpenCodeSessionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="td-agents-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_state_discovery_env_override_missing_and_invalid(self):
        sessions, fake = _sessions_client_with(
            self.tmp,
            [(200, {"data": [], "cursor": None}), (200, {"data": {}})],
        )
        self.assertEqual(sessions.list_sessions(), [])
        self.assertEqual(len(fake.calls), 2)
        call = fake.calls[0]
        self.assertEqual(call["method"], "GET")
        self.assertEqual(call["url"], FAKE_URL + "/api/session")
        self.assertEqual(call["timeout"], 5.0)
        expected_auth = "Basic " + base64.b64encode(
            ("opencode:" + FAKE_PASSWORD).encode()
        ).decode()
        self.assertEqual(call["headers"]["Authorization"], expected_auth)
        self.assertEqual(call["headers"]["Accept"], "application/json")
        self.assertNotIn(FAKE_PASSWORD, json.dumps(fake.calls[0]["headers"]))

        # Env-selected state file path is used.
        env_state = _state_file(self.tmp / "env", password=FAKE_PASSWORD)
        sessions2 = OpenCodeSessions(
            environ={"TOKEN_DIAL_OPENCODE_STATE": str(env_state)},
            http_request=FakeHTTP([(200, {"data": []}), (200, {"data": {}})]),
        )
        self.assertEqual(sessions2.list_sessions(), [])

        # Default state path fallback without explicit file/env.
        default_path = opencode_agents.default_state_path({})
        self.assertEqual(default_path.name, "service.json")
        self.assertIn("opencode", str(default_path))

        # Missing / corrupt / incomplete state never leaks values.
        missing = OpenCodeSessions(state_file=self.tmp / "nope.json")
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            missing.active_ids()
        self.assertEqual(ctx.exception.code, "state_unavailable")
        self.assertEqual(str(ctx.exception), "state_unavailable")

        bad = self.tmp / "bad.json"
        bad.write_text("{not-json", encoding="utf-8")
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            OpenCodeSessions(state_file=bad).active_ids()
        self.assertEqual(ctx.exception.code, "state_invalid")

        no_pw = self.tmp / "nopw.json"
        no_pw.write_text(json.dumps({"url": FAKE_URL}), encoding="utf-8")
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            OpenCodeSessions(state_file=no_pw).active_ids()
        self.assertEqual(ctx.exception.code, "state_invalid")
        self.assertNotIn(FAKE_PASSWORD, str(ctx.exception))

    def test_list_sessions_normalizes_active_children_order_and_limit(self):
        items = [
            {
                "id": "root1",
                "title": " Root  One ",
                "parentID": None,
                "agent": "build",
                "model": {"id": "m1", "providerID": "p1", "variant": "v"},
                "time": {"updated": 1700000001000},
                "location": {"directory": "C:/proj/a"},
            },
            {
                "id": "root2",
                "title": "Newest",
                "parentID": None,
                "model": {"id": "m2", "providerID": "p2"},
                "time": {"updated": 1700000005000},
                "location": {"directory": "C:/proj/b"},
            },
            {
                "id": "root3",
                "title": "Middle",
                "parentID": None,
                "model": "plain-model",
                "time": {"updated": 1700000002000},
            },
            {
                "id": "child1",
                "title": "Child Running",
                "parentID": "root1",
                "time": {"updated": 1700000003000},
            },
            {
                "id": "child2",
                "title": "Child Idle",
                "parentID": "root1",
                "time": {"updated": 1700000004000},
            },
        ]
        active = {"data": {"root1": {"type": "running"}, "child1": {"type": "running"}}}
        sessions, fake = _sessions_client_with(
            self.tmp,
            [(200, {"data": items, "cursor": None}), (200, active)],
        )
        listed = sessions.list_sessions(limit=20)
        self.assertEqual([s["id"] for s in listed], ["root2", "root3", "root1"])
        by_id = {s["id"]: s for s in listed}
        self.assertEqual(by_id["root1"]["title"], "Root One")
        self.assertEqual(by_id["root1"]["status"], "running")
        self.assertEqual(by_id["root1"]["parent_id"], None)
        self.assertEqual(by_id["root1"]["agent"], "build")
        self.assertEqual(by_id["root1"]["model"], "p1/m1#v")
        self.assertEqual(by_id["root1"]["updated_ms"], 1700000001000)
        self.assertEqual(by_id["root1"]["directory"], "C:/proj/a")
        self.assertEqual(by_id["root1"]["children_total"], 2)
        self.assertEqual(by_id["root1"]["children_running"], 1)
        self.assertEqual(by_id["root2"]["status"], "idle")
        self.assertEqual(by_id["root2"]["children_total"], 0)
        self.assertEqual(by_id["root3"]["model"], "plain-model")
        self.assertEqual(fake.calls[0]["url"].split("?")[0], FAKE_URL + "/api/session")
        self.assertEqual(fake.calls[1]["url"], FAKE_URL + "/api/session/active")

        sessions_limited, _ = _sessions_client_with(
            self.tmp,
            [(200, {"data": items}), (200, active)],
        )
        self.assertEqual(
            [s["id"] for s in sessions_limited.list_sessions(limit=2)],
            ["root2", "root3"],
        )
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            sessions_limited.list_sessions(limit=0)
        self.assertEqual(ctx.exception.code, "invalid_limit")

        sessions_active, _ = _sessions_client_with(
            self.tmp, [(200, {"data": active["data"]})]
        )
        self.assertEqual(sessions_active.active_ids(), {"root1", "child1"})

    def test_list_sessions_errors_are_fixed_codes_without_secrets(self):
        for status, code in (
            (401, "unauthorized"),
            (403, "forbidden"),
            (500, "http_500"),
        ):
            with self.subTest(status=status):
                sessions, _ = _sessions_client_with(
                    self.tmp,
                    [(status, {"error": "Bearer " + FAKE_PASSWORD})],
                )
                with self.assertRaises(OpenCodeAgentsError) as ctx:
                    sessions.list_sessions()
                self.assertEqual(ctx.exception.code, code)
                self.assertEqual(str(ctx.exception), code)
                self.assertNotIn(FAKE_PASSWORD, str(ctx.exception))

        sessions, _ = _sessions_client_with(
            self.tmp, [TimeoutError("Bearer " + FAKE_PASSWORD)]
        )
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            sessions.list_sessions()
        self.assertEqual(ctx.exception.code, "timeout")
        self.assertNotIn(FAKE_PASSWORD, str(ctx.exception))

        sessions, _ = _sessions_client_with(
            self.tmp, [(200, "{bad json")]
        )
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            sessions.list_sessions()
        self.assertEqual(ctx.exception.code, "invalid_json")

        sessions, _ = _sessions_client_with(self.tmp, [(200, {"no": "data"})])
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            sessions.list_sessions()
        self.assertEqual(ctx.exception.code, "invalid_payload")

    def test_interrupt_prompt_http_shapes_and_validation(self):
        sessions, fake = _sessions_client_with(
            self.tmp,
            [
                (200, {"interrupted": True}),
                (200, {"interrupted": False}),
                (200, {"data": {"id": "msg_abc"}}),
            ],
        )
        self.assertTrue(sessions.interrupt("ses_abc"))
        self.assertFalse(sessions.interrupt("ses_abc"))
        call = fake.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], FAKE_URL + "/api/session/ses_abc/interrupt")
        self.assertEqual(json.loads(call["body"].decode("utf-8")), {})
        self.assertEqual(call["headers"]["Content-Type"], "application/json")

        self.assertTrue(sessions.prompt("ses_abc", "hello world"))
        call = fake.calls[2]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], FAKE_URL + "/api/session/ses_abc/prompt")
        body = json.loads(call["body"].decode("utf-8"))
        self.assertEqual(body["text"], "hello world")
        self.assertTrue(body["id"].startswith("msg_"))
        self.assertEqual(
            body["id"][len("msg_") :],
            body["id"][len("msg_") :].strip(),
        )
        self.assertNotIn(FAKE_PASSWORD, call["body"].decode("utf-8"))

        for bad_sid in ("", "../x", "a/b", "a b", None, 5):
            with self.subTest(bad_sid=bad_sid):
                with self.assertRaises(OpenCodeAgentsError) as ctx:
                    sessions.interrupt(bad_sid)
                self.assertEqual(ctx.exception.code, "invalid_session_id")
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            sessions.prompt("ses_abc", "  ")
        self.assertEqual(ctx.exception.code, "invalid_prompt")
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            sessions.prompt("ses_abc", "x" * 8001)
        self.assertEqual(ctx.exception.code, "prompt_too_long")

    def test_prompt_falls_back_to_injected_runner_only_on_http_failure(self):
        runner_calls = []

        def runner(sid, text):
            runner_calls.append((sid, text))
            return True

        sessions, fake = _sessions_client_with(
            self.tmp,
            [(503, {"error": "down"})],
            prompt_runner=runner,
        )
        self.assertTrue(sessions.prompt("ses_1", "retry me"))
        self.assertEqual(len(fake.calls), 1)
        self.assertEqual(runner_calls, [("ses_1", "retry me")])

        sessions2, _ = _sessions_client_with(
            self.tmp,
            [(200, {"data": {}})],
            prompt_runner=runner,
        )
        runner_calls.clear()
        self.assertTrue(sessions2.prompt("ses_1", "http ok"))
        self.assertEqual(runner_calls, [])

        sessions3, _ = _sessions_client_with(
            self.tmp, [(500, {})], prompt_runner=lambda sid, text: False
        )
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            sessions3.prompt("ses_1", "x")
        self.assertEqual(ctx.exception.code, "prompt_failed")

        sessions4, _ = _sessions_client_with(
            self.tmp, [(500, {})], prompt_runner=lambda sid, text: 1 / 0
        )
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            sessions4.prompt("ses_1", "x")
        self.assertEqual(ctx.exception.code, "prompt_failed")
        self.assertEqual(str(ctx.exception), "prompt_failed")

        # CLI command builder is deterministic and shell-free.
        sessions5 = OpenCodeSessions(
            state_file=_state_file(self.tmp),
            cli_command_builder=lambda sid, text: ["cli", "run", "--session", sid, text],
        )
        built = sessions5._build_prompt_cli_command("cli", "ses_9", "hi")
        self.assertEqual(built, ["cli", "run", "--session", "ses_9", "hi"])
        sessions6 = OpenCodeSessions(state_file=_state_file(self.tmp))
        default_cmd = sessions6._build_prompt_cli_command(
            "opencode-cli", "ses_9", "hi"
        )
        self.assertEqual(
            default_cmd[:3], ["opencode-cli", "run", "--session"]
        )
        self.assertIn("--format", default_cmd)

    def test_prompt_cli_default_spawn_is_windowless(self):
        sessions = OpenCodeSessions(state_file=_state_file(self.tmp))
        sessions._find_cli = lambda: "opencode-cli"
        captured = {}

        def fake_popen(command, **kwargs):
            captured["command"] = command
            captured.update(kwargs)
            return object()

        with mock.patch.object(
            opencode_agents.subprocess, "Popen", side_effect=fake_popen
        ):
            self.assertTrue(sessions._run_default_prompt_cli("ses_9", "hi"))
        self.assertEqual(
            captured["command"][:3], ["opencode-cli", "run", "--session"]
        )
        self.assertIs(captured["stdin"], subprocess.DEVNULL)
        if sys.platform == "win32":
            flags = captured["creationflags"]
            self.assertTrue(flags & subprocess.CREATE_NO_WINDOW)
            self.assertFalse(flags & getattr(subprocess, "DETACHED_PROCESS", 0))
        else:
            self.assertTrue(captured["start_new_session"])

    def test_messages_extracts_text_and_tools_only(self):
        payload = {
            "data": [
                {
                    "id": "m1",
                    "type": "assistant",
                    "content": [
                        {"type": "reasoning", "text": "secret reasoning"},
                        {"type": "text", "text": "final answer"},
                        {"type": "tool", "name": "bash"},
                    ],
                },
                {
                    "id": "m2",
                    "type": "user",
                    "content": [{"type": "text", "text": "hello\nworld"}],
                },
            ],
            "cursor": None,
        }
        sessions, fake = _sessions_client_with(self.tmp, [(200, payload)])
        result = sessions.messages("ses_1", limit=2)
        self.assertEqual(
            fake.calls[0]["url"], FAKE_URL + "/api/session/ses_1/message?limit=2"
        )
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["text"], "final answer")
        self.assertEqual(result[0]["tools"], ["bash"])
        self.assertEqual(result[1]["text"], "hello world")
        self.assertNotIn("secret reasoning", json.dumps(result))
        with self.assertRaises(OpenCodeAgentsError) as ctx:
            sessions.messages("ses_1", limit=0)
        self.assertEqual(ctx.exception.code, "invalid_limit")

    def test_transcribe_default_local_hex_then_sapi_never_cloud(self):
        wav = b"RIFF" + b"\x00" * 60
        hex_calls = []

        def hex_runner(data, lang):
            hex_calls.append((data, lang))
            return "本地识别文本"

        sapi_called = []

        def sapi_runner(data, lang):
            sapi_called.append((data, lang))
            return "SAPI文本"

        sessions, fake = _sessions_client_with(
            self.tmp,
            [],
            environ={},
            hex_runner=hex_runner,
            sapi_runner=sapi_runner,
        )
        self.assertEqual(sessions.transcribe(wav), "本地识别文本")
        self.assertEqual(hex_calls, [(wav, "zh")])
        self.assertEqual(sapi_called, [])
        self.assertEqual(fake.calls, [])

        # Hex fails/empty -> SAPI local fallback, still zero HTTP.
        sessions2, fake2 = _sessions_client_with(
            self.tmp,
            [],
            environ={},
            hex_runner=lambda data, lang: "",
            sapi_runner=sapi_runner,
        )
        self.assertEqual(sessions2.transcribe(wav, language="en"), "SAPI文本")
        self.assertEqual(sapi_called, [(wav, "en")])
        self.assertEqual(fake2.calls, [])

        # Both local fail and no TOKEN_DIAL_ASR_MODEL -> no cloud request.
        sessions3, fake3 = _sessions_client_with(
            self.tmp,
            [],
            environ={},
            hex_runner=lambda data, lang: None,
            sapi_runner=lambda data, lang: None,
        )
        with self.assertRaises(TranscriptionError) as ctx:
            sessions3.transcribe(wav)
        self.assertEqual(ctx.exception.code, "transcription_failed")
        self.assertEqual(fake3.calls, [])

        with self.assertRaises(TranscriptionError):
            sessions3.transcribe(b"")
        with self.assertRaises(TranscriptionError):
            sessions3.transcribe("not-bytes")  # type: ignore[arg-type]

    def test_transcribe_cloud_only_opt_in_with_model_env_body(self):
        wav = b"RIFF" + bytes(range(32))
        sessions, fake = _sessions_client_with(
            self.tmp,
            [(200, {"data": {"text": "  云端文本  "}})],
            environ={"TOKEN_DIAL_ASR_MODEL": "example/test-model"},
            hex_runner=lambda data, lang: None,
            sapi_runner=lambda data, lang: None,
        )
        self.assertEqual(sessions.transcribe(wav, language="zh"), "云端文本")
        self.assertEqual(len(fake.calls), 1)
        call = fake.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(
            call["url"],
            FAKE_URL + "/api/experimental/generate/transcription",
        )
        body = json.loads(call["body"].decode("utf-8"))
        self.assertEqual(
            body["model"], {"id": "test-model", "providerID": "example"}
        )
        self.assertEqual(body["audio"]["mime"], "audio/wav")
        self.assertEqual(body["audio"]["name"], "clip.wav")
        self.assertEqual(
            base64.b64decode(body["audio"]["data"]), wav
        )
        self.assertEqual(body["language"], "zh")
        self.assertIn("transcript", body["prompt"].lower())
        self.assertTrue(
            call["headers"]["Authorization"].startswith("Basic ")
        )
        self.assertNotIn(FAKE_PASSWORD, json.dumps(body))

        # Local success short-circuits before any cloud request even when set.
        sessions_local, fake_local = _sessions_client_with(
            self.tmp,
            [],
            environ={"TOKEN_DIAL_ASR_MODEL": "example/test-model"},
            hex_runner=lambda data, lang: "local wins",
            sapi_runner=lambda data, lang: None,
        )
        self.assertEqual(sessions_local.transcribe(wav), "local wins")
        self.assertEqual(fake_local.calls, [])

        # Empty cloud text is a failure (no success on whitespace).
        sessions_empty, _ = _sessions_client_with(
            self.tmp,
            [(200, {"data": {"text": "   "}})],
            environ={"TOKEN_DIAL_ASR_MODEL": "example/test-model"},
            hex_runner=lambda data, lang: None,
            sapi_runner=lambda data, lang: None,
        )
        with self.assertRaises(TranscriptionError):
            sessions_empty.transcribe(wav)

        # Malformed env model does not enable cloud.
        sessions_bad, fake_bad = _sessions_client_with(
            self.tmp,
            [],
            environ={"TOKEN_DIAL_ASR_MODEL": "no-slash"},
            hex_runner=lambda data, lang: None,
            sapi_runner=lambda data, lang: None,
        )
        with self.assertRaises(TranscriptionError):
            sessions_bad.transcribe(wav)
        self.assertEqual(fake_bad.calls, [])

    def test_hex_discovery_order_versions_and_command(self):
        base = self.tmp / "hexenv"
        appdata = base / "appdata"
        local = base / "local"
        versions = appdata / "hex" / "versions"
        for version in ("3.4.0", "3.5.0", "3.10.0"):
            exe = versions / version / "hex.exe"
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_bytes(b"fake")
        fallback = local / "Programs" / "Hex" / "hex.exe"
        fallback.parent.mkdir(parents=True, exist_ok=True)
        fallback.write_bytes(b"fake")

        env = {"APPDATA": str(appdata), "LOCALAPPDATA": str(local)}
        with mock.patch.object(opencode_agents.shutil, "which", return_value=None):
            self.assertEqual(
                find_hex_binary(env),
                str(versions / "3.10.0" / "hex.exe"),
            )

        explicit = self.tmp / "custom-hex.exe"
        explicit.write_bytes(b"fake")
        with mock.patch.object(
            opencode_agents.shutil, "which", return_value="/should/not/use"
        ) as which_mock:
            self.assertEqual(
                find_hex_binary({**env, "TOKEN_DIAL_HEX_BIN": str(explicit)}),
                str(explicit),
            )
            which_mock.assert_not_called()
            self.assertEqual(
                find_hex_binary({**env, "TOKEN_DIAL_HEX_BIN": "missing-hex"}),
                "/should/not/use",
            )

        with mock.patch.object(
            opencode_agents.shutil, "which", return_value="/usr/bin/hex"
        ):
            self.assertEqual(find_hex_binary({}), "/usr/bin/hex")

        shutil.rmtree(versions)
        with mock.patch.object(opencode_agents.shutil, "which", return_value=None):
            self.assertEqual(find_hex_binary(env), str(fallback))
        with mock.patch.object(sys, "platform", "win32"), mock.patch.object(
            opencode_agents.shutil, "which", return_value=None
        ):
            self.assertEqual(find_hex_binary(env), str(fallback))
            self.assertIsNone(find_hex_binary({}))

        self.assertEqual(
            build_hex_transcribe_command(
                r"C:\hex\hex.exe", r"C:\tmp\clip.wav", "zh"
            ),
            [
                r"C:\hex\hex.exe",
                "transcribe",
                r"C:\tmp\clip.wav",
                "--language",
                "zh",
                "--json",
            ],
        )

    def test_default_hex_transcribe_subprocess_json_temp_cleanup(self):
        wav_bytes = b"RIFF" + b"\x01\x02" * 40
        seen = {}

        def fake_run(cmd, **kwargs):
            seen["cmd"] = list(cmd)
            seen["kwargs"] = kwargs
            wav_path = Path(cmd[2])
            seen["wav_exists"] = wav_path.is_file()
            seen["wav_bytes"] = wav_path.read_bytes()
            seen["wav_path"] = wav_path
            return subprocess_result(
                cmd,
                0,
                '{"version":4,"status":"transcript","text":"你好，测试语音输入。"}',
            )

        with mock.patch.object(
            opencode_agents, "find_hex_binary", return_value=r"C:\hex\hex.exe"
        ), mock.patch.object(
            opencode_agents.subprocess, "run", side_effect=fake_run
        ) as run_mock:
            text = opencode_agents._default_hex_transcribe(wav_bytes, "zh")
        self.assertEqual(text, "你好，测试语音输入。")
        self.assertEqual(run_mock.call_count, 1)
        self.assertEqual(seen["cmd"][0], r"C:\hex\hex.exe")
        self.assertEqual(seen["cmd"][1], "transcribe")
        self.assertEqual(
            seen["cmd"][3:], ["--language", "zh", "--json"]
        )
        self.assertTrue(seen["wav_bytes"], wav_bytes)
        self.assertEqual(seen["wav_bytes"], wav_bytes)
        self.assertNotIn("shell", {k.lower() for k in seen["kwargs"]})
        self.assertFalse(seen["kwargs"].get("shell", False))
        self.assertEqual(seen["kwargs"]["timeout"], 30.0)
        self.assertFalse(seen["wav_path"].exists())

        # Non-zero return code, empty text, bad JSON all yield None and clean up.
        for result in (
            subprocess_result(["hex"], 1, '{"text":"x"}'),
            subprocess_result(["hex"], 0, '{"text":"   "}'),
            subprocess_result(["hex"], 0, "not json"),
            subprocess_result(["hex"], 0, '{"status":"transcript"}'),
        ):
            with self.subTest(result=result.stdout):
                paths = []

                def capture_run(cmd, **kwargs):
                    paths.append(Path(cmd[2]))
                    return result

                with mock.patch.object(
                    opencode_agents, "find_hex_binary", return_value="hex"
                ), mock.patch.object(
                    opencode_agents.subprocess, "run", side_effect=capture_run
                ):
                    value = opencode_agents._default_hex_transcribe(wav_bytes, "zh")
                self.assertIsNone(value)
                self.assertEqual(len(paths), 1)
                self.assertFalse(paths[0].exists())

        with mock.patch.object(
            opencode_agents, "find_hex_binary", return_value=None
        ), mock.patch.object(opencode_agents.subprocess, "run") as run_mock:
            self.assertIsNone(opencode_agents._default_hex_transcribe(wav_bytes))
        run_mock.assert_not_called()

    def test_sapi_builder_and_sapi_fallback_after_hex(self):
        script = build_sapi_script(
            r"C:\tmp\it's a clip.wav", r"C:\tmp\result.txt", "zh"
        )
        self.assertIn("System.Speech", script)
        self.assertIn("SpeechRecognitionEngine", script)
        self.assertIn("DictationGrammar", script)
        self.assertIn("SetInputToWaveFile", script)
        self.assertIn("zh-CN", script)
        self.assertIn("it''s a clip.wav", script)
        self.assertIn("WriteAllText", script)
        self.assertIn("UTF8", script)
        command = build_sapi_command(
            r"C:\tmp\clip.wav", r"C:\tmp\result.txt", "zh", powershell="pwsh.exe"
        )
        self.assertEqual(command[0], "pwsh.exe")
        self.assertIn("-NoProfile", command)
        self.assertIn("-NonInteractive", command)
        self.assertIn("-ExecutionPolicy", command)
        self.assertIn("-Command", command)
        self.assertNotIn("shell", " ".join(command[:5]).lower())

        # Transcribe falls back to SAPI runner after Hex returns None.
        wav = b"RIFF" + b"\x00" * 40
        order = []
        sessions = OpenCodeSessions(
            state_file=_state_file(self.tmp),
            environ={},
            hex_runner=lambda data, lang: order.append("hex") or None,
            sapi_runner=lambda data, lang: order.append("sapi") or "本地SAPI",
        )
        self.assertEqual(sessions.transcribe(wav), "本地SAPI")
        self.assertEqual(order, ["hex", "sapi"])

    def test_render_title_and_text_strip_output_shape_or_none(self):
        clear_strip_cache()
        self.assertIsNone(render_text_strip(""))
        self.assertIsNone(render_text_strip("  \n\t  "))
        self.assertIsNone(render_title_strip(""))
        self.assertIsNone(render_title_strip(None))  # type: ignore[arg-type]

        pillow = importlib.util.find_spec("PIL") is not None
        fonts = [p for p in opencode_agents._font_candidates() if os.path.isfile(p)]
        result = render_title_strip("构建 Token Dial 标题", max_w=320, h=20)
        text_result = render_text_strip("你好\n世界   test", max_w=320, h=20)
        if pillow and fonts:
            self.assertIsNotNone(result)
            self.assertIsNotNone(text_result)
            width, height, bitmap = result
            self.assertTrue(1 <= width <= 320)
            self.assertEqual(height, 20)
            self.assertEqual(len(bitmap), ((width + 7) // 8) * height)
            self.assertTrue(any(bitmap))
            narrow = render_title_strip("A very long title " * 10, max_w=80, h=20)
            self.assertIsNotNone(narrow)
            self.assertLessEqual(narrow[0], 80)
            self.assertEqual(len(narrow[2]), ((narrow[0] + 7) // 8) * narrow[1])
        else:
            self.assertIsNone(result)
            self.assertIsNone(text_result)

        # Renderer failures never propagate.
        clear_strip_cache()
        with mock.patch.object(
            opencode_agents, "_render_strip_cached", side_effect=RuntimeError("boom")
        ):
            self.assertIsNone(render_title_strip("crash test"))
        clear_strip_cache()

    def test_protocol_reexports_match_module(self):
        self.assertIs(opencode_agents.pack_agent_sync, agent_protocol.pack_agent_sync)
        self.assertIs(opencode_agents.parse_poll, agent_protocol.parse_poll)
        self.assertIs(
            opencode_agents.build_voice_status, agent_protocol.build_voice_status
        )
        self.assertIs(
            opencode_agents.parse_voice_chunk, agent_protocol.parse_voice_chunk
        )


def subprocess_result(cmd, returncode, stdout, stderr=""):
    import subprocess

    return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr=stderr)


class AgentProtocolTests(unittest.TestCase):
    def _session(self, sid, **kwargs):
        base = {
            "id": sid,
            "title": "",
            "parent_id": None,
            "status": "idle",
            "agent": "build",
            "model": "p/m",
            "updated_ms": 1700000000000,
            "directory": "C:/p",
            "children_running": 0,
            "children_total": 0,
        }
        base.update(kwargs)
        return base

    def test_ags1_golden_empty_and_header_offsets(self):
        payload = pack_agent_sync([], 1, 0x01020304)
        self.assertEqual(len(payload), 16)
        self.assertEqual(
            payload.hex(), "41475331010001000100000004030201"
        )
        self.assertEqual(payload[0:4], b"AGS1")
        self.assertEqual(payload[4], 1)
        self.assertEqual(payload[5], 0)
        self.assertEqual(payload[6], 0x01)
        self.assertEqual(payload[7], 0)
        self.assertEqual(payload[8:12], b"\x01\x00\x00\x00")
        self.assertEqual(payload[12:16], b"\x04\x03\x02\x01")

        with self.assertRaises(ProtocolError):
            pack_agent_sync([], 0, 0)
        with self.assertRaises(ProtocolError):
            pack_agent_sync([], 1, -1)
        with self.assertRaises(ProtocolError):
            pack_agent_sync([], 1, 0x100000000)
        self.assertEqual(pack_agent_sync([], 0xFFFFFFFF, 0)[8:12], b"\xff\xff\xff\xff")

    def test_ags1_selection_entries_status_and_bitmap(self):
        sessions = [
            self._session("idle-old", status="idle", updated_ms=1700000000000),
            self._session("idle-new", status="idle", updated_ms=1700000009000),
            self._session("attn", status="attention", updated_ms=1700000009500,
                          children_running=2, children_total=5),
            self._session("run-new", status="running", updated_ms=1700000008000),
            self._session("run-old", status="running", updated_ms=1700000002000),
            self._session("run-err", status="error", updated_ms=1700000003000),
            self._session("child", status="running", updated_ms=1700000009999,
                          parent_id="attn"),
        ]
        rendered = []

        def renderer(title, max_w=320, h=20):
            rendered.append((title, max_w, h))
            if title == "Title A":
                return (8, 2, b"\xaa\xcc")
            return None

        for s in sessions:
            if s["id"] == "run-new":
                s["title"] = "Title A"
        payload = pack_agent_sync(
            sessions, 7, 1700000123, renderer=renderer
        )
        self.assertEqual(payload[0:4], b"AGS1")
        self.assertEqual(payload[4], 1)
        self.assertEqual(payload[5], 4)
        self.assertEqual(payload[6], 0x01)
        self.assertEqual(payload[7], 0)
        self.assertEqual(struct.unpack_from("<I", payload, 8)[0], 7)
        self.assertEqual(struct.unpack_from("<I", payload, 12)[0], 1700000123)
        # Top-level order: running by updated desc, then all non-running by
        # updated desc; child sessions are excluded.
        expected_headers = [
            ("run-new", 1, 1, 1700000008, 8, 2),
            ("run-old", 1, 0, 1700000002, 0, 0),
            ("attn", 2, 0, 1700000009, 0, 0),
            ("idle-new", 0, 0, 1700000009, 0, 0),
        ]
        offset = 16
        for sid, status_code, has_title, updated_s, tw, th in expected_headers:
            entry = payload[offset : offset + 16]
            self.assertEqual(entry[0], status_code, sid)
            self.assertEqual(entry[1], has_title, sid)
            if sid == "attn":
                self.assertEqual(entry[2], 2)
                self.assertEqual(entry[3], 5)
            else:
                self.assertEqual(entry[2], 0, sid)
                self.assertEqual(entry[3], 0, sid)
            self.assertEqual(struct.unpack_from("<I", entry, 4)[0], updated_s)
            self.assertEqual(struct.unpack_from("<H", entry, 8)[0], tw)
            self.assertEqual(struct.unpack_from("<H", entry, 10)[0], th)
            self.assertEqual(entry[12:16], b"\x00\x00\x00\x00")
            offset += 16
        self.assertEqual(payload[offset:], b"\xaa\xcc")
        self.assertEqual(len(payload), 16 + 64 + 2)
        self.assertIn(("Title A", 320, 20), rendered)
        error_pack = pack_agent_sync(
            [self._session("e", status="error")], 1, 0,
            renderer=lambda title, **kw: None,
        )
        self.assertEqual(error_pack[16], 3)

    def test_ags1_strip_validation_and_total_length_budget(self):
        sessions = [
            self._session(f"s{i}", title=f"T{i}", status="running",
                          updated_ms=1700000000000 + i * 1000)
            for i in range(4)
        ]
        big_bitmap = b"\xff" * (40 * 20)
        payload = pack_agent_sync(
            sessions, 1, 100, renderer=lambda title, **kw: (320, 20, big_bitmap)
        )
        # 80 bytes headers + four 800-byte strips = 3280 <= 4000.
        self.assertEqual(len(payload), 80 + 4 * 800)
        self.assertLessEqual(len(payload), AGENT_MAX_TOTAL_BYTES)
        for i in range(4):
            entry = payload[16 + i * 16 : 16 + (i + 1) * 16]
            self.assertEqual(entry[1], 0x01)
            self.assertEqual(struct.unpack_from("<H", entry, 8)[0], 320)
            self.assertEqual(struct.unpack_from("<H", entry, 10)[0], 20)

        invalid = pack_agent_sync(
            sessions,
            1,
            100,
            renderer=lambda title, **kw: (321, 20, b"\x00" * 1000),
        )
        for i in range(4):
            entry = invalid[16 + i * 16 : 16 + (i + 1) * 16]
            self.assertEqual(entry[1], 0x00)
        self.assertEqual(len(invalid), 80)

        with mock.patch.object(agent_protocol, "AGENT_MAX_TOTAL_BYTES", 900):
            capped = pack_agent_sync(
                sessions,
                1,
                100,
                renderer=lambda title, **kw: (320, 20, big_bitmap),
            )
        self.assertLessEqual(len(capped), 900)
        self.assertEqual(len(capped), 16 + 64 + 800)
        eflags = [capped[16 + i * 16 + 1] for i in range(4)]
        self.assertEqual(eflags, [1, 0, 0, 0])

    def test_sync_split_respects_gateway_1024_limit(self):
        sessions = [
            self._session(f"s{i}", title=f"T{i}", status="running",
                          updated_ms=1700000000000 + i * 1000)
            for i in range(4)
        ]
        strip = b"\xff" * (320 * 20 // 8)
        payload = pack_agent_sync(
            sessions, 9, 1700000100,
            renderer=lambda title, **kw: (320, 20, strip),
        )
        self.assertEqual(len(payload), 16 + 64 + 4 * 800)
        chunks = split_sync_request(payload)
        self.assertEqual(len(chunks), 4)
        self.assertTrue(all(len(chunk) <= AGENT_RPC_MAX_BYTES for chunk in chunks))
        parts = bytearray()
        expected_offset = 0
        for chunk in chunks:
            self.assertEqual(chunk[:4], AGENT_SYNC_CHUNK_MAGIC)
            self.assertEqual(chunk[4], 1)
            self.assertEqual(chunk[5], 0)
            self.assertEqual(struct.unpack_from("<H", chunk, 6)[0], len(payload))
            offset = struct.unpack_from("<H", chunk, 8)[0]
            self.assertEqual(offset, expected_offset)
            self.assertEqual(chunk[10:12], b"\x00\x00")
            body = chunk[AGENT_SYNC_CHUNK_HEADER_SIZE:]
            self.assertTrue(body)
            parts.extend(body)
            expected_offset += len(body)
        self.assertEqual(bytes(parts), payload)
        small = pack_agent_sync([], 1, 100)
        self.assertEqual(split_sync_request(small), [small])
        with self.assertRaises(ProtocolError):
            split_sync_request(b"")
        with self.assertRaises(ProtocolError):
            split_sync_request(payload, 8)
        with self.assertRaises(ProtocolError):
            split_sync_request(b"x" * (AGENT_MAX_TOTAL_BYTES + 1))

    def test_agp1_golden_build_parse_and_invalid(self):
        self.assertEqual(
            build_poll().hex(),
            "4147503101" + "00" * 27,
        )
        raw = build_poll(
            voice_flags=0x07,
            selected_index=2,
            count=3,
            last_sync_seq=0x11223344,
            action_seq=9,
            action_code=1,
            action_index=1,
            voice_len=640,
            voice_seq=5,
        )
        self.assertEqual(len(raw), 32)
        self.assertEqual(raw[0:4], b"AGP1")
        self.assertEqual(raw[4], 1)
        self.assertEqual(raw[5], 7)
        self.assertEqual(raw[6], 2)
        self.assertEqual(raw[7], 3)
        self.assertEqual(raw[8:12], b"\x44\x33\x22\x11")
        self.assertEqual(raw[12:16], b"\x09\x00\x00\x00")
        self.assertEqual(raw[16], 1)
        self.assertEqual(raw[17], 1)
        self.assertEqual(raw[18:20], b"\x00\x00")
        self.assertEqual(raw[20:24], struct.pack("<I", 640))
        self.assertEqual(raw[24:28], b"\x05\x00\x00\x00")
        self.assertEqual(raw[28:32], b"\x00\x00\x00\x00")
        poll = parse_poll(raw)
        self.assertTrue(poll["recording"])
        self.assertTrue(poll["clip_ready"])
        self.assertTrue(poll["fetching"])
        self.assertEqual(poll["selected_index"], 2)
        self.assertEqual(poll["count"], 3)
        self.assertEqual(poll["last_sync_seq"], 0x11223344)
        self.assertEqual(poll["action_seq"], 9)
        self.assertEqual(poll["action_code"], 1)
        self.assertEqual(poll["action_index"], 1)
        self.assertEqual(poll["voice_len"], 640)
        self.assertEqual(poll["voice_seq"], 5)
        no_flags = parse_poll(build_poll(selected_index=0xFF))
        self.assertFalse(no_flags["recording"])
        self.assertEqual(no_flags["selected_index"], 0xFF)

        for bad in (raw[:31], raw + b"\x00", b"XGP1" + raw[4:]):
            with self.assertRaises(ProtocolError):
                parse_poll(bad)
        bad_ver = bytearray(raw)
        bad_ver[4] = 2
        with self.assertRaises(ProtocolError):
            parse_poll(bytes(bad_ver))
        bad_count = bytearray(raw)
        bad_count[7] = 5
        with self.assertRaises(ProtocolError):
            parse_poll(bytes(bad_count))
        bad_sel = bytearray(raw)
        bad_sel[6] = 4
        with self.assertRaises(ProtocolError):
            parse_poll(bytes(bad_sel))
        bad_reserved = bytearray(raw)
        bad_reserved[18] = 1
        with self.assertRaises(ProtocolError):
            parse_poll(bytes(bad_reserved))
        with self.assertRaises(ProtocolError):
            parse_poll("not bytes")
        with self.assertRaises(ProtocolError):
            build_poll(count=5)

    def test_avs1_and_aud1_codecs(self):
        self.assertEqual(
            build_voice_status(0).hex(), "415653310100000000000000"
        )
        strip = (8, 2, b"\xaa\xcc")
        payload = build_voice_status(3, strip)
        self.assertEqual(len(payload), 14)
        self.assertEqual(payload[0:4], b"AVS1")
        self.assertEqual(payload[4], 1)
        self.assertEqual(payload[5], 3)
        self.assertEqual(payload[6], 0x01)
        self.assertEqual(payload[7], 0)
        self.assertEqual(struct.unpack_from("<H", payload, 8)[0], 8)
        self.assertEqual(struct.unpack_from("<H", payload, 10)[0], 2)
        self.assertEqual(payload[12:], b"\xaa\xcc")
        for state in (0, 1, 2, 4):
            p = build_voice_status(state, strip)
            self.assertEqual(p[5], state)
        no_strip = build_voice_status(3, (8, 2, b"\x00"))
        self.assertEqual(no_strip[6], 0)
        self.assertEqual(len(no_strip), 12)
        for bad_state in (-1, 5, True, "1"):
            with self.assertRaises(ProtocolError):
                build_voice_status(bad_state)

        pcm = b"\x01\x02\x03\x04"
        chunk = build_voice_chunk(pcm)
        self.assertEqual(chunk[:8], b"AUD1\x01\x00\x04\x00")
        self.assertEqual(parse_voice_chunk(chunk), (pcm, None))
        self.assertEqual(chunk.hex(), "415544310100040001020304")
        self.assertEqual(
            parse_voice_chunk(build_voice_chunk(b"", status=1)),
            (b"", "unavailable"),
        )
        self.assertEqual(
            parse_voice_chunk(build_voice_chunk(b"", status=2)),
            (b"", "error"),
        )
        self.assertEqual(parse_voice_chunk(b"short"), (b"", "invalid_length"))
        self.assertEqual(
            parse_voice_chunk(b"XXXX\x01\x00\x00\x00"), (b"", "invalid_magic")
        )
        self.assertEqual(
            parse_voice_chunk(b"AUD1\x02\x00\x00\x00"), (b"", "invalid_version")
        )
        mismatch = b"AUD1\x01\x00\x05\x00" + b"\x00\x00"
        self.assertEqual(
            parse_voice_chunk(mismatch), (b"", "length_mismatch")
        )
        too_big = b"AUD1\x01\x00" + struct.pack("<H", 3501) + b""
        self.assertEqual(
            parse_voice_chunk(too_big), (b"", "chunk_too_large")
        )
        with self.assertRaises(ProtocolError):
            build_voice_chunk(b"x" * 3501)


class _MockGatewayHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):  # noqa: A002
        return

    def do_POST(self):  # noqa: N802
        server = self.server
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        server.requests.append(
            {
                "path": self.path,
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": body,
                "client_port": self.client_address[1],
            }
        )
        action = server.script.pop(0) if server.script else ("json", 200, {"ok": True, "response": {"payload_base64": "AA=="}})
        if action[0] == "drop":
            self.close_connection = True
            try:
                self.connection.close()
            except OSError:
                pass
            return
        if action[0] == "raw":
            status, raw = action[1], action[2]
        else:
            status, obj = action[1], action[2]
            raw = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except OSError:
            pass


class _MockGateway:
    def __init__(self, script=None):
        self.server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), _MockGatewayHandler
        )
        self.server.daemon_threads = True
        self.server.script = list(script or [])
        self.server.requests = []
        self.connections = 0
        self._thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self._thread.start()

    @property
    def url(self):
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}"

    @property
    def requests(self):
        return self.server.requests

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self._thread.join(timeout=2)


class GatewayRawRpcTests(unittest.TestCase):
    def setUp(self):
        self.gw = None

    def tearDown(self):
        if self.gw is not None:
            self.gw.close()

    def test_keep_alive_json_shape_base64_and_headers(self):
        self.gw = _MockGateway(
            [
                ("json", 200, {"ok": True, "response": {"payload_base64": "AA=="}}),
                ("json", 200, {"ok": True, "response": {"payload_base64": "AQ=="}}),
            ]
        )
        rpc = GatewayRawRpc(
            device_id="dev 1/2",
            environ={"TOKEN_DIAL_GATEWAY_URL": self.gw.url},
        )
        self.addCleanup(rpc.close)
        payload = b"\x00\x01\xff"
        first = rpc.call(0x2001, 6, payload, 1200)
        second = rpc.call(0x2001, 8, b"", 1300)
        self.assertEqual(first, b"\x00")
        self.assertEqual(second, b"\x01")
        self.assertEqual(len(self.gw.requests), 2)
        req0 = self.gw.requests[0]
        self.assertEqual(req0["path"], "/v2/devices/dev%201%2F2/rpc/raw")
        self.assertEqual(req0["headers"]["content-type"], "application/json")
        op_id = req0["headers"]["x-operation-id"]
        uuid.UUID(op_id)
        body = json.loads(req0["body"].decode("utf-8"))
        self.assertEqual(
            set(body.keys()),
            {"service_id", "method_id", "deadline_ms", "payload_base64"},
        )
        self.assertEqual(body["service_id"], 0x2001)
        self.assertEqual(body["method_id"], 6)
        self.assertEqual(body["deadline_ms"], 1200)
        self.assertEqual(
            base64.b64decode(body["payload_base64"]), payload
        )
        self.assertNotEqual(op_id, self.gw.requests[1]["headers"]["x-operation-id"])
        # Same client port for both requests => HTTP keep-alive reused.
        self.assertEqual(
            self.gw.requests[0]["client_port"],
            self.gw.requests[1]["client_port"],
        )
        rpc.close()
        self.assertEqual(rpc.call(0x2001, 6, b"", 1000), b"\x00")
        self.assertNotEqual(
            self.gw.requests[0]["client_port"],
            self.gw.requests[2]["client_port"],
        )
        rpc.close()

    def test_response_shape_compatibility_and_parse_errors(self):
        self.gw = _MockGateway(
            [
                ("json", 200, {"response": {"payload_base64": "AAE="}}),
                ("json", 200, {"response": {"payload_hex": "0001"}}),
                ("json", 200, {"response": {"bytes": [0, 1]}}),
                ("json", 200, {"payload_base64": "AAE="}),
                ("json", 200, {"response": {"response": {"bytes": [0, 1]}}}),
            ]
        )
        rpc = GatewayRawRpc(
            device_id="dev1",
            environ={"TOKEN_DIAL_GATEWAY_URL": self.gw.url},
        )
        self.addCleanup(rpc.close)
        for _ in range(5):
            self.assertEqual(rpc.call(0x2001, 6, b"", 1000), b"\x00\x01")

        self.assertEqual(
            parse_raw_rpc_response({"response": {"payload_base64": "AA=="}}),
            b"\x00",
        )
        self.assertEqual(
            parse_raw_rpc_response({"response": {"payload_hex": "00ff"}}),
            b"\x00\xff",
        )
        self.assertEqual(
            parse_raw_rpc_response({"bytes": [1, 2, 3]}), b"\x01\x02\x03"
        )
        for raw, code in (
            ({"ok": False}, "rpc_rejected"),
            ({"ok": True}, "missing_payload"),
            ({"payload_base64": "!!!"}, "invalid_payload"),
            ({"payload_hex": "0"}, "invalid_payload"),
            ({"bytes": [256]}, "invalid_payload"),
            ("not json", "invalid_response"),
            ("", "invalid_response"),
        ):
            with self.subTest(raw=raw):
                with self.assertRaises(RawRpcError) as ctx:
                    parse_raw_rpc_response(raw)
                self.assertEqual(ctx.exception.code, code)

    def test_status_runner_discovery_cache_http_error_retry_and_rediscovery(self):
        self.gw = _MockGateway(
            [
                ("json", 500, {"error": "boom"}),
                ("json", 200, {"ok": True, "response": {"payload_base64": "AA=="}}),
                ("json", 200, {"ok": True, "response": {"payload_base64": "AQ=="}}),
            ]
        )
        status_calls = []

        def status_runner():
            status_calls.append(1)
            return {
                "running": True,
                "reachable": True,
                "session": {"session_id": "s1", "url": self.gw.url},
                "device_ids": ["dev-status"],
            }

        rpc = GatewayRawRpc(
            status_runner=status_runner, environ={}
        )
        self.addCleanup(rpc.close)
        self.assertEqual(rpc.call(0x2001, 6, b"", 1000), b"\x00")
        self.assertEqual(len(status_calls), 2)  # re-discovered after 500
        self.assertEqual(len(self.gw.requests), 2)
        self.assertEqual(
            self.gw.requests[0]["path"], "/v2/devices/dev-status/rpc/raw"
        )
        # Success caches target URL; subsequent call does not re-run status.
        self.assertEqual(rpc.call(0x2001, 6, b"", 1000), b"\x01")
        self.assertEqual(len(status_calls), 2)
        self.assertEqual(len(self.gw.requests), 3)
        self.assertEqual(
            self.gw.requests[1]["client_port"],
            self.gw.requests[2]["client_port"],
        )

        # Status JSON string + claims device id parsing.
        self.assertEqual(
            gateway_raw_rpc._status_url_and_devices(
                {
                    "running": True,
                    "reachable": True,
                    "session": {"url": "http://127.0.0.1:1234"},
                    "claims": [{"device_id": "d-claim"}],
                }
            ),
            ("http://127.0.0.1:1234", ["d-claim"]),
        )
        self.assertEqual(
            gateway_raw_rpc._status_url_and_devices(
                {"running": False, "session": None}
            ),
            (None, []),
        )

    def test_disconnect_retry_error_status_and_safe_errors(self):
        self.gw = _MockGateway(
            [
                ("drop",),
                ("json", 200, {"ok": True, "response": {"payload_base64": "AA=="}}),
            ]
        )
        rpc = GatewayRawRpc(
            device_id="dev1",
            environ={"TOKEN_DIAL_GATEWAY_URL": self.gw.url},
        )
        self.addCleanup(rpc.close)
        self.assertEqual(rpc.call(0x2001, 6, b"\x00", 1000), b"\x00")
        self.assertGreaterEqual(len(self.gw.requests), 2)
        self.assertEqual(
            self.gw.requests[0]["headers"]["x-operation-id"],
            self.gw.requests[1]["headers"]["x-operation-id"],
        )
        self.assertNotEqual(
            self.gw.requests[0]["client_port"],
            self.gw.requests[1]["client_port"],
        )

        # Always 500 -> fixed http_500 after retry, cache cleared.
        self.gw.server.script = [
            ("json", 500, {"error": "Bearer SECRET"}),
            ("json", 500, {"error": "Bearer SECRET"}),
        ]
        with self.assertRaises(RawRpcError) as ctx:
            rpc.call(0x2001, 6, b"", 1000)
        self.assertEqual(ctx.exception.code, "http_500")
        self.assertNotIn("SECRET", str(ctx.exception))

        # Always drop -> fixed network_error after cached retry + rediscovery.
        self.gw.server.script = [("drop",), ("drop",), ("drop",)]
        with self.assertRaises(RawRpcError) as ctx:
            rpc.call(0x2001, 6, b"", 1000)
        self.assertEqual(ctx.exception.code, "network_error")
        self.assertEqual(str(ctx.exception), "network_error")

        # Missing gateway / unavailable status.
        rpc2 = GatewayRawRpc(
            status_runner=lambda: {"running": False, "session": None},
            environ={},
        )
        with self.assertRaises(RawRpcError) as ctx:
            rpc2.call(0x2001, 6, b"", 1000)
        self.assertEqual(ctx.exception.code, "gateway_unavailable")

        rpc3 = GatewayRawRpc(
            status_runner=lambda: {
                "running": True, "reachable": True,
                "session": {"url": "http://127.0.0.1:1"},
                "device_ids": ["a", "b"],
            },
            environ={},
        )
        with self.assertRaises(RawRpcError) as ctx:
            rpc3.call(0x2001, 6, b"", 1000)
        self.assertEqual(ctx.exception.code, "device_ambiguous")

        with self.assertRaises(RawRpcError):
            rpc.call("bad", 6, b"", 1000)
        with self.assertRaises(RawRpcError):
            rpc.call(0x2001, 6, "not-bytes", 1000)
        with self.assertRaises(RawRpcError):
            rpc.call(0x2001, 6, b"", 0)

    def test_build_status_command_and_env_url_validation(self):
        cmd = gateway_raw_rpc.build_status_command(
            workspace=r"C:\ws", project="projects/token_dial", python="py"
        )
        self.assertEqual(
            cmd,
            [
                "py",
                str(Path(r"C:\ws") / "mosaico.py"),
                "iris",
                "status",
                "--project",
                "projects/token_dial",
                "--json",
            ],
        )
        with self.assertRaises(RawRpcError):
            gateway_raw_rpc._validate_base_url("ftp://127.0.0.1:1")
        with self.assertRaises(RawRpcError):
            gateway_raw_rpc._validate_base_url("http://user:pw@127.0.0.1:1")
        self.assertEqual(
            gateway_raw_rpc._validate_base_url("http://127.0.0.1:1234/"),
            "http://127.0.0.1:1234",
        )

    def test_has_orphaned_claim_reads_status_claims(self):
        status = {
            "running": True,
            "reachable": True,
            "session": {"url": "http://127.0.0.1:1234"},
            "claims": [
                {"device_id": "dev1", "state": "owned", "owner_alive": False},
                {"device_id": "dev2", "state": "owned", "owner_alive": True},
                {"device_id": "dev3", "state": "accepting", "owner_alive": False},
            ],
        }
        rpc = GatewayRawRpc(device_id="dev1", status_runner=lambda: status)
        self.addCleanup(rpc.close)
        self.assertTrue(rpc.has_orphaned_claim())
        for device_id in ("dev2", "dev3", None):
            other = GatewayRawRpc(device_id=device_id, status_runner=lambda: status)
            self.addCleanup(other.close)
            self.assertFalse(other.has_orphaned_claim())
        broken = GatewayRawRpc(
            device_id="dev1", status_runner=lambda: {"running": False}
        )
        self.addCleanup(broken.close)
        self.assertFalse(broken.has_orphaned_claim())

    def test_stale_keepalive_retries_cached_target_then_rediscovers(self):
        self.gw = _MockGateway(
            [
                ("json", 200, {"ok": True, "response": {"payload_base64": "AA=="}}),
                ("drop",),
                ("json", 200, {"ok": True, "response": {"payload_base64": "AQ=="}}),
                ("drop",),
                ("drop",),
                ("json", 200, {"ok": True, "response": {"payload_base64": "Ag=="}}),
            ]
        )
        status_calls = []

        def status_runner():
            status_calls.append(1)
            return {
                "running": True,
                "reachable": True,
                "session": {"session_id": "s1", "url": self.gw.url},
                "device_ids": ["dev-status"],
            }

        rpc = GatewayRawRpc(status_runner=status_runner, environ={})
        self.addCleanup(rpc.close)
        self.assertEqual(rpc.call(0x2001, 6, b"", 1000), b"\x00")
        self.assertEqual(len(status_calls), 1)
        # A stale keep-alive drop retries the cached target on a fresh socket
        # without spawning the status CLI again.
        self.assertEqual(rpc.call(0x2001, 6, b"", 1000), b"\x01")
        self.assertEqual(len(status_calls), 1)
        self.assertEqual(len(self.gw.requests), 3)
        self.assertEqual(
            self.gw.requests[0]["client_port"],
            self.gw.requests[1]["client_port"],
        )
        self.assertNotEqual(
            self.gw.requests[1]["client_port"],
            self.gw.requests[2]["client_port"],
        )
        # Two transport failures clear the cached target and rediscover within
        # the same call (Gateway may have restarted on a new port).
        self.assertEqual(rpc.call(0x2001, 6, b"", 1000), b"\x02")
        self.assertEqual(len(status_calls), 2)
        self.assertEqual(len(self.gw.requests), 6)

    def test_discovery_failure_cooldown_reset_and_recovery(self):
        now = [100.0]
        calls = []
        state = {"ok": False}

        self.gw = _MockGateway(
            [("json", 200, {"ok": True, "response": {"payload_base64": "AA=="}})]
        )

        def status_runner():
            calls.append(1)
            if not state["ok"]:
                return {"running": False, "session": None}
            return {
                "running": True,
                "reachable": True,
                "session": {"url": self.gw.url},
                "device_ids": ["dev1"],
            }

        rpc = GatewayRawRpc(
            status_runner=status_runner,
            environ={},
            clock=lambda: now[0],
            discovery_cooldown=1.0,
        )
        self.addCleanup(rpc.close)
        with self.assertRaises(RawRpcError) as ctx:
            rpc.call(0x2001, 6, b"", 1000)
        self.assertEqual(ctx.exception.code, "gateway_unavailable")
        self.assertEqual(len(calls), 1)
        # Inside the cooldown the status CLI must not be spawned again.
        now[0] += 0.5
        with self.assertRaises(RawRpcError) as ctx:
            rpc.call(0x2001, 6, b"", 1000)
        self.assertEqual(ctx.exception.code, "gateway_unavailable")
        self.assertEqual(len(calls), 1)
        # reset() clears the failure cache for immediate rediscovery.
        rpc.reset()
        with self.assertRaises(RawRpcError) as ctx:
            rpc.call(0x2001, 6, b"", 1000)
        self.assertEqual(ctx.exception.code, "gateway_unavailable")
        self.assertEqual(len(calls), 2)
        # Once the cooldown elapses a live Gateway is picked up again.
        now[0] += 1.1
        state["ok"] = True
        self.assertEqual(rpc.call(0x2001, 6, b"", 1000), b"\x00")
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(self.gw.requests), 1)
        with self.assertRaises(RawRpcError):
            GatewayRawRpc(discovery_cooldown=-1.0)
        with self.assertRaises(RawRpcError):
            GatewayRawRpc(discovery_cooldown=True)


class _FakeSessions:
    def __init__(self, sessions=None, raise_on_list=None):
        self.sessions = list(sessions or [])
        self.raise_on_list = raise_on_list
        self.list_calls = 0
        self.interrupts = []
        self.interrupt_error = None

    def list_sessions(self):
        self.list_calls += 1
        if self.raise_on_list is not None:
            raise self.raise_on_list
        # Return a fresh copy to detect mutation bugs.
        return [dict(s) for s in self.sessions]

    def interrupt(self, session_id):
        self.interrupts.append(session_id)
        if self.interrupt_error is not None:
            raise self.interrupt_error
        return True


class _FakeRpc:
    def __init__(self, handlers=None):
        self.calls = []
        self.handlers = dict(handlers or {})

    def __call__(self, service_id, method_id, payload, deadline_ms):
        self.calls.append((service_id, method_id, bytes(payload), deadline_ms))
        handler = self.handlers.get(method_id)
        if handler is None:
            return b"\x00"
        if callable(handler):
            return handler(payload)
        return handler

    def method_calls(self, method_id):
        return [call for call in self.calls if call[1] == method_id]


def _session(sid, title="Session", status="idle", updated_ms=1700000000000, **kw):
    data = {
        "id": sid,
        "title": title,
        "parent_id": None,
        "status": status,
        "agent": "build",
        "model": "p/m",
        "updated_ms": updated_ms,
        "directory": "C:/p",
        "children_running": 0,
        "children_total": 0,
    }
    data.update(kw)
    return data


def _poll(**kwargs):
    base = {
        "selected_index": 0,
        "count": 1,
        "voice_flags": 0,
        "last_sync_seq": 0,
        "action_seq": 0,
        "action_code": 0,
        "action_index": 0,
        "voice_len": 0,
        "voice_seq": 0,
    }
    base.update(kwargs)
    return build_poll(**base)


class AgentWorkerTests(unittest.TestCase):
    def _clock(self, value):
        box = [value]
        return box, lambda: box[0]

    def test_initial_empty_sync_then_only_changes_push(self):
        sessions = _FakeSessions([])
        rpc = _FakeRpc({6: _poll(count=0, selected_index=0xFF)})
        clock, now = self._clock(1000)
        worker = AgentWorker(
            rpc=rpc,
            sessions_client=sessions,
            transcriber=lambda wav: "",
            prompt_sender=lambda sid, text: True,
            renderer=lambda title, **kw: None,
            strip_renderer=lambda text, **kw: None,
            now=now,
            logger=lambda msg: None,
            poll_interval=0.01,
            sync_interval=2.0,
        )
        status = worker.tick_once()
        self.assertEqual(len(rpc.method_calls(5)), 1)
        sync_payload = rpc.method_calls(5)[0][2]
        self.assertEqual(
            sync_payload.hex(), "414753310100010001000000e8030000"
        )
        self.assertEqual(rpc.method_calls(5)[0][3], 1300)
        self.assertEqual(rpc.method_calls(6)[0][3], 1200)
        self.assertEqual(rpc.method_calls(6)[0][2], b"")
        self.assertEqual(status["sync_seq"], 1)
        self.assertEqual(status["sessions"], 0)
        self.assertEqual(status["selected"], 0)
        self.assertEqual(status["last_sync"], 1000)
        self.assertEqual(status["error"], None)
        self.assertEqual(sessions.list_calls, 1)

        # Within 2s no session refresh and no duplicate sync.
        clock[0] = 1001
        worker.tick_once()
        self.assertEqual(len(rpc.method_calls(5)), 1)
        self.assertEqual(sessions.list_calls, 1)
        self.assertEqual(len(rpc.method_calls(6)), 2)

        # Refresh at 2s with identical empty list -> still no new sync.
        clock[0] = 1002
        worker.tick_once()
        self.assertEqual(sessions.list_calls, 2)
        self.assertEqual(len(rpc.method_calls(5)), 1)

    def test_session_change_pushes_new_seq_and_clamps_selection(self):
        sessions = _FakeSessions(
            [
                _session("s1", status="running", updated_ms=1700000002000),
                _session("s2", status="idle", updated_ms=1700000001000),
            ]
        )
        rpc = _FakeRpc(
            {6: _poll(count=2, selected_index=1, last_sync_seq=1)}
        )
        clock, now = self._clock(1000)
        worker = AgentWorker(
            rpc=rpc,
            sessions_client=sessions,
            renderer=lambda title, **kw: None,
            strip_renderer=lambda text, **kw: None,
            now=now,
            poll_interval=0.01,
            sync_interval=2.0,
        )
        status = worker.tick_once()
        self.assertEqual(status["sessions"], 2)
        self.assertEqual(status["selected"], 1)
        first = rpc.method_calls(5)[0][2]
        self.assertEqual(first[5], 2)
        self.assertEqual(struct.unpack_from("<I", first, 8)[0], 1)

        # Refresh unchanged at 2s -> same signature, no extra sync.
        clock[0] = 1002
        worker.tick_once()
        self.assertEqual(len(rpc.method_calls(5)), 1)

        # Shrink list to one session -> push seq 2 and clamp selection to 0.
        sessions.sessions = [_session("s3", status="idle")]
        clock[0] = 1004
        status = worker.tick_once()
        self.assertEqual(len(rpc.method_calls(5)), 2)
        second = rpc.method_calls(5)[1][2]
        self.assertEqual(struct.unpack_from("<I", second, 8)[0], 2)
        self.assertEqual(second[5], 1)
        self.assertEqual(struct.unpack_from("<I", second, 12)[0], 1004)
        self.assertEqual(status["sessions"], 1)
        self.assertEqual(status["selected"], 0)
        self.assertEqual(status["sync_seq"], 2)

        # Title change triggers a push as well.
        sessions.sessions = [_session("s3", title="renamed", status="idle")]
        clock[0] = 1006
        worker.tick_once()
        self.assertEqual(len(rpc.method_calls(5)), 3)

    def test_large_agent_sync_sends_agc1_chunks_under_1024(self):
        sessions = _FakeSessions(
            [
                _session(f"s{i}", title=f"long title {i}", status="running",
                         updated_ms=1700000000000 + i * 1000)
                for i in range(4)
            ]
        )
        rpc = _FakeRpc({6: _poll(count=4, selected_index=0), 5: b"\x00"})
        clock, now = self._clock(1000)
        worker = AgentWorker(
            rpc=rpc,
            sessions_client=sessions,
            renderer=lambda title, **kw: (320, 20, b"\xff" * 800),
            strip_renderer=lambda text, **kw: None,
            now=now,
            logger=lambda msg: None,
            poll_interval=0.01,
            sync_interval=60.0,
        )
        status = worker.tick_once()
        self.assertEqual(status["error"], None)
        self.assertEqual(status["sessions"], 4)
        self.assertEqual(status["sync_seq"], 1)
        sync_calls = rpc.method_calls(5)
        self.assertEqual(len(sync_calls), 4)
        self.assertTrue(all(len(call[2]) <= 1024 for call in sync_calls))
        self.assertTrue(all(call[2][:4] == b"AGC1" for call in sync_calls))
        offsets = [struct.unpack_from("<H", call[2], 8)[0] for call in sync_calls]
        self.assertEqual(offsets[0], 0)
        self.assertTrue(all(a < b for a, b in zip(offsets, offsets[1:])))

        # A rejected later chunk fails the sync atomically and is retried later.
        calls = {"n": 0}

        def reject_second(payload):
            calls["n"] += 1
            return b"\x00" if calls["n"] == 1 else b"\x01"

        sessions.sessions = list(reversed(sessions.sessions))
        rpc2 = _FakeRpc({6: _poll(count=4, selected_index=0), 5: reject_second})
        clock2, now2 = self._clock(2000)
        worker2 = AgentWorker(
            rpc=rpc2,
            sessions_client=sessions,
            renderer=lambda title, **kw: (320, 20, b"\xff" * 800),
            strip_renderer=lambda text, **kw: None,
            now=now2,
            logger=lambda msg: None,
            poll_interval=0.01,
            sync_interval=60.0,
        )
        bad = worker2.tick_once()
        self.assertEqual(bad["error"], "sync_rejected")
        self.assertEqual(bad["sessions"], 0)
        self.assertEqual(bad["sync_seq"], 0)
        self.assertEqual(len(rpc2.method_calls(5)), 2)

    def test_action_interrupt_growth_once_and_invalid_index(self):
        sessions = _FakeSessions(
            [_session("s0", status="running"), _session("s1", status="idle")]
        )
        poll_box = [
            _poll(count=2, selected_index=0, action_seq=1, action_code=1, action_index=1)
        ]
        rpc = _FakeRpc({6: lambda payload: poll_box[0]})
        clock, now = self._clock(1000)
        worker = AgentWorker(
            rpc=rpc,
            sessions_client=sessions,
            renderer=lambda title, **kw: None,
            strip_renderer=lambda text, **kw: None,
            now=now,
            poll_interval=0.01,
            sync_interval=60.0,
        )
        worker.tick_once()
        self.assertEqual(sessions.interrupts, ["s1"])

        # Same action_seq is not repeated.
        clock[0] = 1001
        worker.tick_once()
        self.assertEqual(sessions.interrupts, ["s1"])

        # New action_seq with invalid index ignored safely.
        poll_box[0] = _poll(
            count=2, selected_index=0, action_seq=2, action_code=1, action_index=5
        )
        clock[0] = 1002
        status = worker.tick_once()
        self.assertEqual(sessions.interrupts, ["s1"])
        self.assertEqual(status["last_event"], "action_invalid")
        self.assertEqual(status["error"], "invalid_action_index")

        # Other action codes advance action_seq without interrupting.
        poll_box[0] = _poll(
            count=2, selected_index=0, action_seq=3, action_code=2, action_index=0
        )
        clock[0] = 1003
        worker.tick_once()
        self.assertEqual(sessions.interrupts, ["s1"])

        # Next valid action seq triggers index 0.
        poll_box[0] = _poll(
            count=2, selected_index=0, action_seq=4, action_code=1, action_index=0
        )
        clock[0] = 1004
        worker.tick_once()
        self.assertEqual(sessions.interrupts, ["s1", "s0"])

        # Interrupt failure is captured as a safe error code.
        sessions.interrupt_error = OpenCodeAgentsError("network_error")
        poll_box[0] = _poll(
            count=2, selected_index=0, action_seq=5, action_code=1, action_index=0
        )
        clock[0] = 1005
        status = worker.tick_once()
        self.assertEqual(status["last_event"], "interrupt_error")
        self.assertEqual(status["error"], "network_error")

    def _voice_worker(self, pcm, poll_kwargs, *, transcriber=None, prompt_result=True,
                      strip_renderer=None, logger=None, sessions=None,
                      status_path=None):
        sessions_client = sessions or _FakeSessions([_session("s0", status="running")])
        chunk_size = 3500
        pcm_box = [pcm]

        def voice_chunk(payload):
            offset = struct.unpack("<I", payload)[0]
            data = pcm_box[0][offset : offset + chunk_size]
            return build_voice_chunk(data)

        voice_status_payloads = []

        def voice_status(payload):
            voice_status_payloads.append(payload)
            return b"\x00"

        rpc = _FakeRpc(
            {
                5: b"\x00",
                6: lambda payload: _poll(**poll_kwargs),
                7: voice_chunk,
                8: voice_status,
            }
        )
        recorder = []
        if transcriber is None:
            def transcriber(wav):
                recorder.append(wav)
                return "你好世界"
        prompt_calls = []

        def prompt_sender(sid, text):
            prompt_calls.append((sid, text))
            return prompt_result

        if strip_renderer is None:
            def strip_renderer(text, max_w=320, h=20):
                return (16, 20, b"\xaa\xcc" * 20)

        clock, now = self._clock(1000)
        worker = AgentWorker(
            rpc=rpc,
            sessions_client=sessions_client,
            transcriber=transcriber,
            prompt_sender=prompt_sender,
            renderer=lambda title, **kw: None,
            strip_renderer=strip_renderer,
            now=now,
            logger=logger,
            poll_interval=0.01,
            sync_interval=60.0,
            status_path=status_path,
        )
        return worker, rpc, voice_status_payloads, prompt_calls, recorder

    def test_voice_flow_fetch_chunks_wav_transcribe_prompt_state3_strip(self):
        pcm = bytes((i % 251 for i in range(7000)))
        logs = []
        worker, rpc, status_payloads, prompt_calls, recorder = self._voice_worker(
            pcm,
            {
                "count": 1,
                "selected_index": 0,
                "voice_seq": 5,
                "voice_len": len(pcm),
                "voice_flags": 0x03,
            },
            logger=logs.append,
        )
        status = worker.tick_once()
        chunk_calls = rpc.method_calls(7)
        self.assertEqual(len(chunk_calls), 2)
        self.assertEqual(
            [struct.unpack("<I", c[2])[0] for c in chunk_calls], [0, 3500]
        )
        self.assertEqual(chunk_calls[0][3], 1300)
        self.assertEqual(len(recorder), 1)
        wav_bytes = recorder[0]
        with wave.open(io.BytesIO(wav_bytes), "rb") as reader:
            self.assertEqual(reader.getnchannels(), 1)
            self.assertEqual(reader.getsampwidth(), 2)
            self.assertEqual(reader.getframerate(), 16000)
            self.assertEqual(reader.getnframes(), 3500)
            self.assertEqual(reader.readframes(3500), pcm)
        self.assertEqual(prompt_calls, [("s0", "你好世界")])

        self.assertEqual(len(status_payloads), 3)
        states = [p[5] for p in status_payloads]
        self.assertEqual(states, [1, 2, 3])
        for payload in status_payloads:
            self.assertEqual(payload[0:4], b"AVS1")
            self.assertEqual(payload[4], 1)
        final = status_payloads[2]
        self.assertEqual(final[6], 0x01)
        self.assertEqual(struct.unpack_from("<H", final, 8)[0], 16)
        self.assertEqual(struct.unpack_from("<H", final, 10)[0], 20)
        # Verify call ordering: state1 before transcribe, state2 before prompt.
        method_seq = [c[1] for c in rpc.calls]
        self.assertEqual(method_seq[:5], [5, 6, 7, 7, 8])
        self.assertEqual(status["last_event"], "voice_sent")
        self.assertIsNone(status["error"])
        self.assertTrue(status["clip_ready"])
        self.assertEqual(status["voice_seq"], 5)
        self.assertEqual(status["voice_target"]["slot"], 1)
        self.assertEqual(status["voice_target"]["session_id"], "s0")
        self.assertEqual(status["voice_target"]["state"], "sent")
        joined_logs = "\n".join(logs)
        self.assertIn("event=voice_sent", joined_logs)
        self.assertIn("target=s1", joined_logs)
        self.assertIn("chars=4", joined_logs)
        self.assertNotIn("你好世界", joined_logs)
        self.assertNotIn("test-secret", joined_logs)

    def test_voice_target_status_file_and_error_state(self):
        tmp = Path(tempfile.mkdtemp(prefix="td_voice_target_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        status_path = tmp / "agent_worker_state.json"
        pcm = b"\x01\x00" * 300
        sessions = _FakeSessions([
            _session("s0", title="First chat", status="running"),
            _session("s1", title="Second chat", status="idle"),
        ])
        worker, rpc, status_payloads, prompt_calls, _ = self._voice_worker(
            pcm,
            {"count": 2, "selected_index": 1, "voice_seq": 1, "voice_len": len(pcm)},
            sessions=sessions,
            status_path=status_path,
        )
        status = worker.tick_once()
        self.assertEqual(prompt_calls, [("s1", "你好世界")])
        self.assertEqual(status["voice_target"]["slot"], 2)
        self.assertEqual(status["voice_target"]["session_id"], "s1")
        self.assertEqual(status["voice_target"]["title"], "Second chat")
        self.assertEqual(status["voice_target"]["state"], "sent")
        saved = json.loads(status_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["voice_target"], status["voice_target"])
        self.assertTrue(saved["ok"])
        self.assertNotIn("你好世界", status_path.read_text(encoding="utf-8"))

        # A later prompt failure records an error state for the same target.
        failing_worker, _rpc2, payloads2, calls2, _ = self._voice_worker(
            pcm,
            {"count": 2, "selected_index": 1, "voice_seq": 2, "voice_len": len(pcm)},
            sessions=sessions,
            status_path=status_path,
            prompt_result=False,
        )
        st2 = failing_worker.tick_once()
        self.assertEqual(calls2, [("s1", "你好世界")])
        self.assertEqual(st2["error"], "prompt_failed")
        self.assertEqual(st2["voice_target"]["state"], "error")
        self.assertEqual(st2["voice_target"]["error"], "prompt_failed")
        self.assertEqual([p[5] for p in payloads2], [1, 2, 4])
        saved2 = json.loads(status_path.read_text(encoding="utf-8"))
        self.assertEqual(saved2["voice_target"]["state"], "error")

    def test_voice_strip_renderer_failure_still_sends_state3(self):
        pcm = b"\x01\x00" * 300

        def broken_strip(text, max_w=320, h=20):
            raise RuntimeError("strip failed")

        worker, rpc, status_payloads, prompt_calls, _ = self._voice_worker(
            pcm,
            {"count": 1, "selected_index": 0, "voice_seq": 1, "voice_len": len(pcm)},
            strip_renderer=broken_strip,
        )
        status = worker.tick_once()
        self.assertEqual([p[5] for p in status_payloads], [1, 2, 3])
        self.assertEqual(status_payloads[-1][6], 0x00)
        self.assertEqual(len(status_payloads[-1]), 12)
        self.assertEqual(prompt_calls, [("s0", "你好世界")])
        self.assertEqual(status["last_event"], "voice_sent")
        self.assertIsNone(status["error"])

    def test_voice_transcribe_failure_state4_no_prompt_no_secret_log(self):
        pcm = b"\x02\x00" * 200
        logs = []

        def failing(wav):
            raise RuntimeError("Bearer SECRET_VOICE_DATA")

        worker, rpc, status_payloads, prompt_calls, _ = self._voice_worker(
            pcm,
            {"count": 1, "selected_index": 0, "voice_seq": 2, "voice_len": len(pcm)},
            transcriber=failing,
            logger=logs.append,
        )
        status = worker.tick_once()
        self.assertEqual([p[5] for p in status_payloads], [1, 4])
        self.assertEqual(prompt_calls, [])
        self.assertEqual(status["last_event"], "voice_error")
        self.assertEqual(status["error"], "transcription_failed")
        joined = "\n".join(logs)
        self.assertNotIn("SECRET_VOICE_DATA", joined)
        self.assertIn("event=voice_error", joined)

    def test_voice_empty_transcript_and_prompt_failure_and_strip_failures(self):
        pcm = b"\x03\x00" * 100
        worker, rpc, status_payloads, prompt_calls, _ = self._voice_worker(
            pcm,
            {"count": 1, "selected_index": 0, "voice_seq": 1, "voice_len": len(pcm)},
            transcriber=lambda wav: "   \n",
        )
        status = worker.tick_once()
        self.assertEqual([p[5] for p in status_payloads], [1, 4])
        self.assertEqual(status["error"], "no_speech")
        self.assertEqual(prompt_calls, [])

        worker2, rpc2, status2, prompt2, _ = self._voice_worker(
            pcm,
            {"count": 1, "selected_index": 0, "voice_seq": 1, "voice_len": len(pcm)},
            prompt_result=False,
        )
        st2 = worker2.tick_once()
        self.assertEqual([p[5] for p in status2], [1, 2, 4])
        self.assertEqual(st2["error"], "prompt_failed")
        self.assertEqual(prompt2, [("s0", "你好世界")])

        def raising_prompt(sid, text):
            raise OpenCodeAgentsError("network_error")

        worker3, rpc3, status3, prompt3, _ = self._voice_worker(
            pcm,
            {"count": 1, "selected_index": 0, "voice_seq": 1, "voice_len": len(pcm)},
            prompt_result=True,
        )
        worker3._prompt_sender = raising_prompt
        st3 = worker3.tick_once()
        self.assertEqual(status3[-1][5], 4)
        self.assertEqual(st3["error"], "network_error")

    def test_voice_audio_errors_length_mismatch_and_invalid_selection(self):
        pcm = b"\x04\x00" * 50
        worker, rpc, status_payloads, prompt_calls, recorder = self._voice_worker(
            pcm,
            {"count": 1, "selected_index": 0, "voice_seq": 1, "voice_len": len(pcm)},
        )
        rpc.handlers[7] = lambda payload: build_voice_chunk(b"", status=1)
        status = worker.tick_once()
        self.assertEqual([p[5] for p in status_payloads], [4])
        self.assertEqual(status["error"], "voice_unavailable")
        self.assertEqual(recorder, [])
        self.assertEqual(prompt_calls, [])

        # Chunk exceeds requested total length -> state4.
        worker2, rpc2, status2, _, _ = self._voice_worker(
            pcm,
            {"count": 1, "selected_index": 0, "voice_seq": 1, "voice_len": 4},
        )
        rpc2.handlers[7] = lambda payload: build_voice_chunk(b"\x00\x00\x00\x00\x00\x00")
        st2 = worker2.tick_once()
        self.assertEqual([p[5] for p in status2], [4])
        self.assertEqual(st2["error"], "voice_length_mismatch")

        # Odd PCM length -> state4 after full fetch.
        worker3, rpc3, status3, _, _ = self._voice_worker(
            b"\x00\x00\x01",
            {"count": 1, "selected_index": 0, "voice_seq": 1, "voice_len": 3},
        )
        st3 = worker3.tick_once()
        self.assertEqual([p[5] for p in status3], [4])
        self.assertEqual(st3["error"], "voice_invalid_pcm")

        # count=0 / invalid selection -> state4 directly without voice fetch.
        worker4, rpc4, status4, _, _ = self._voice_worker(
            pcm,
            {"count": 0, "selected_index": 0, "voice_seq": 1, "voice_len": 10},
        )
        st4 = worker4.tick_once()
        self.assertEqual([p[5] for p in status4], [4])
        self.assertEqual(st4["error"], "invalid_selection")
        self.assertEqual(rpc4.method_calls(7), [])

    def test_invalid_poll_ignored_and_sync_failure_preserves_seq_for_retry(self):
        sessions = _FakeSessions([_session("s0", status="running")])
        poll_box = [b"BAD!"]
        sync_box = [b"\x01", b"\x00"]
        rpc = _FakeRpc(
            {
                5: lambda payload: sync_box.pop(0),
                6: lambda payload: poll_box[0],
            }
        )
        clock, now = self._clock(1000)
        logs = []
        worker = AgentWorker(
            rpc=rpc,
            sessions_client=sessions,
            renderer=lambda title, **kw: None,
            strip_renderer=lambda text, **kw: None,
            now=now,
            logger=logs.append,
            poll_interval=0.01,
            sync_interval=2.0,
        )
        status = worker.tick_once()
        self.assertEqual(status["sync_seq"], 0)
        self.assertEqual(status["error"], "sync_rejected")
        self.assertEqual(status["sessions"], 0)
        self.assertEqual(rpc.method_calls(8), [])
        self.assertIn("event=poll_ignored", "\n".join(logs))
        # Invalid poll didn't clear the sync error; valid poll clears it.
        poll_box[0] = _poll(count=1, selected_index=0)
        clock[0] = 1001  # not yet retry time (1000 + 2s)
        worker.tick_once()
        self.assertEqual(len(rpc.method_calls(5)), 1)
        # Advance past retry: same sequence 1 is retried and succeeds.
        clock[0] = 1003
        status = worker.tick_once()
        self.assertEqual(len(rpc.method_calls(5)), 2)
        self.assertEqual(status["sync_seq"], 1)
        self.assertEqual(status["sessions"], 1)
        self.assertIsNone(status["error"])
        second_payload = rpc.method_calls(5)[1][2]
        self.assertEqual(struct.unpack_from("<I", second_payload, 8)[0], 1)
        self.assertEqual(sessions.list_calls, 2)

    def test_poll_adopts_device_seq_and_baselines_events_after_restart(self):
        sessions = _FakeSessions([_session("s0", status="running")])
        poll = _poll(
            count=1, selected_index=0, last_sync_seq=7,
            action_seq=4, action_code=1, action_index=0,
            voice_seq=3, voice_len=10,
        )
        rpc = _FakeRpc({5: b"\x01", 6: poll})
        clock, now = self._clock(1000)
        worker = AgentWorker(
            rpc=rpc,
            sessions_client=sessions,
            renderer=lambda title, **kw: None,
            strip_renderer=lambda text, **kw: None,
            now=now,
            logger=lambda msg: None,
            poll_interval=0.01,
            sync_interval=2.0,
        )
        # Background workers baseline retained device events on the first poll.
        worker._suppress_first_poll_events = True
        status = worker.tick_once()
        self.assertEqual(status["error"], "sync_rejected")
        self.assertEqual(status["sync_seq"], 7)
        self.assertEqual(sessions.interrupts, [])
        self.assertEqual(rpc.method_calls(7), [])
        self.assertEqual(len(rpc.method_calls(8)), 0)

        rpc.handlers[5] = b"\x00"
        clock[0] = 1003
        status = worker.tick_once()
        sync_calls = rpc.method_calls(5)
        self.assertEqual(len(sync_calls), 2)
        second = sync_calls[1][2]
        self.assertEqual(struct.unpack_from("<I", second, 8)[0], 8)
        self.assertEqual(status["sync_seq"], 8)
        self.assertEqual(status["sessions"], 1)
        self.assertIsNone(status["error"])
        self.assertEqual(sessions.interrupts, [])

    def test_startup_processes_pending_voice_clip_but_not_retained_interrupt(self):
        pcm = b"\x11\x00" * 400
        worker, rpc, status_payloads, prompt_calls, _ = self._voice_worker(
            pcm,
            {
                "count": 1,
                "selected_index": 0,
                "last_sync_seq": 7,
                "action_seq": 4,
                "action_code": 1,
                "action_index": 0,
                "voice_seq": 9,
                "voice_len": len(pcm),
                "voice_flags": 0x02,
            },
            transcriber=lambda wav: "恢复的语音",
            sessions=_FakeSessions([_session("s0", status="running")]),
        )
        worker._suppress_first_poll_events = True
        status = worker.tick_once()
        self.assertEqual(status["last_event"], "voice_sent")
        self.assertEqual(prompt_calls, [("s0", "恢复的语音")])
        self.assertEqual([p[5] for p in status_payloads], [1, 2, 3])
        self.assertEqual(status["sync_seq"], 8)  # adopted device 7, then pushed 8
        self.assertEqual(status["selected"], 0)
        self.assertEqual(worker.status_snapshot()["last_action_seq"], 4)

        # A second poll with no new voice_seq must not replay the clip.
        status2 = worker.tick_once()
        self.assertEqual(prompt_calls, [("s0", "恢复的语音")])
        self.assertEqual([p[5] for p in status_payloads], [1, 2, 3])
        self.assertEqual(status2["last_event"], "voice_sent")

    def test_gateway_unavailable_loop_thread_and_clean_stop(self):
        def fail_rpc(service_id, method_id, payload, deadline_ms):
            raise RawRpcError("network_error")

        sessions = _FakeSessions(raise_on_list=OpenCodeAgentsError("state_unavailable"))
        worker = AgentWorker(
            rpc=fail_rpc,
            sessions_client=sessions,
            renderer=lambda title, **kw: None,
            strip_renderer=lambda text, **kw: None,
            now=lambda: 1000,
            poll_interval=0.01,
            sync_interval=0.01,
        )
        for _ in range(3):
            status = worker.tick_once()
            self.assertIn("error", status)
            self.assertIsNotNone(status["error"])
        self.assertFalse(worker.status_snapshot()["running"])
        self.assertTrue(worker.stop(timeout=0.1))

        calls = []

        def counting_fail(service_id, method_id, payload, deadline_ms):
            calls.append(method_id)
            raise RawRpcError("network_error")

        thread_worker = AgentWorker(
            rpc=counting_fail,
            sessions_client=_FakeSessions([]),
            renderer=lambda title, **kw: None,
            strip_renderer=lambda text, **kw: None,
            poll_interval=0.01,
            sync_interval=0.05,
        )
        thread_worker.start()
        deadline = time.time() + 1.0
        while time.time() < deadline and not calls:
            time.sleep(0.01)
        self.assertTrue(calls)
        self.assertTrue(thread_worker.status_snapshot()["running"])
        self.assertTrue(thread_worker.stop(timeout=1.0))
        self.assertFalse(thread_worker.status_snapshot()["running"])
        count_after_stop = len(calls)
        time.sleep(0.05)
        self.assertEqual(len(calls), count_after_stop)
        self.assertTrue(thread_worker.stop(timeout=0.1))

    def test_stop_is_bounded_during_long_tick(self):
        entered = threading.Event()
        release = threading.Event()
        self.addCleanup(release.set)

        class BlockingSessions(_FakeSessions):
            def list_sessions(self):
                self.list_calls += 1
                entered.set()
                release.wait(timeout=2.0)
                return []

        worker = AgentWorker(
            rpc=_FakeRpc({6: _poll(count=0, selected_index=0xFF)}),
            sessions_client=BlockingSessions([]),
            renderer=lambda title, **kw: None,
            strip_renderer=lambda text, **kw: None,
            now=lambda: 1000.0,
            poll_interval=0.01,
            sync_interval=0.01,
        )
        self.addCleanup(lambda: worker.stop(timeout=0.5))
        worker.start()
        self.assertTrue(entered.wait(timeout=1.0))
        started = time.monotonic()
        self.assertFalse(worker.stop(timeout=0.05))
        self.assertLess(time.monotonic() - started, 1.0)
        release.set()
        deadline = time.monotonic() + 2.0
        stopped = False
        while time.monotonic() < deadline:
            if worker.stop(timeout=0.05):
                stopped = True
                break
            time.sleep(0.01)
        self.assertTrue(stopped)
        self.assertFalse(worker.status_snapshot()["running"])


if __name__ == "__main__":
    unittest.main()
