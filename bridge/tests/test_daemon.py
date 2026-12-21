"""Unit tests for the local read-only Token Dial Host Bridge daemon.

Run from the bridge directory:
    python -m unittest discover -s tests

The tests are self-contained: they use temporary output directories with
copies of the legal mock snapshots and an ephemeral loopback port. They do
not call real Claude/Codex/OpenCode adapters and do not touch credentials.
"""

from __future__ import annotations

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

BRIDGE_DIR = Path(__file__).resolve().parents[1]
TOKEN_DIAL_DIR = BRIDGE_DIR.parent
MOCK_DIR = TOKEN_DIAL_DIR / "mock"

if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))

from av_bridge import create_server, daemon, serve  # noqa: E402

FIXTURE_FILES = {
    "claude": MOCK_DIR / "snapshot_claude_normal.json",
    "codex": MOCK_DIR / "snapshot_codex_pace.json",
    "opencode": MOCK_DIR / "snapshot_opencode_normal.json",
}
DEMO_FIXTURE = MOCK_DIR / "snapshot_demo.json"


class DaemonTestBase(unittest.TestCase):
    """Starts one server per test against a fresh temp snapshot dir."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self.out_dir = self.tmp_path / "out"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        for source, fixture in FIXTURE_FILES.items():
            shutil.copyfile(
                fixture, self.out_dir / f"snapshot_{source}.json"
            )
        self.server = create_server(
            host="127.0.0.1", port=0, out_dir=self.out_dir
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self._tmp.cleanup()

    def request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        port: int | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection(
            "127.0.0.1", port or self.port, timeout=5
        )
        try:
            req_headers = {"Connection": "close"}
            if headers:
                req_headers.update(headers)
            conn.request(method, path, body=body, headers=req_headers)
            response = conn.getresponse()
            raw = response.read()
            response_headers = {
                key.lower(): value for key, value in response.getheaders()
            }
            return response.status, response_headers, raw
        finally:
            conn.close()

    def get_json(
        self, path: str
    ) -> tuple[int, dict[str, str], object]:
        status, headers, raw = self.request("GET", path)
        return status, headers, json.loads(raw.decode("utf-8"))


class HealthAndListingTests(DaemonTestBase):
    def test_public_exports(self) -> None:
        self.assertTrue(callable(create_server))
        self.assertTrue(callable(serve))

    def test_health(self) -> None:
        status, headers, raw = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(
            headers["content-type"], "application/json; charset=utf-8"
        )
        self.assertIn("no-store", headers["cache-control"])
        data = json.loads(raw.decode("utf-8"))
        self.assertEqual(
            data,
            {
                "ok": True,
                "service": "agent-vane-bridge",
                "snapshots": ["claude", "codex", "opencode"],
            },
        )

    def test_snapshots_summary(self) -> None:
        status, headers, raw = self.request("GET", "/snapshots")
        self.assertEqual(status, 200)
        self.assertEqual(
            headers["content-type"], "application/json; charset=utf-8"
        )
        self.assertIn("no-store", headers["cache-control"])
        data = json.loads(raw.decode("utf-8"))
        self.assertTrue(data["ok"])
        self.assertEqual(data["service"], "agent-vane-bridge")
        self.assertEqual(data["sources"], ["claude", "codex", "opencode"])
        self.assertEqual(len(data["snapshots"]), 3)

        by_source = {item["source"]: item for item in data["snapshots"]}
        claude = by_source["claude"]
        self.assertEqual(claude["source_id"], "claude-code-main")
        self.assertEqual(claude["state"], "normal")
        self.assertEqual(claude["observed_at"], "2026-12-24T12:25:52Z")
        self.assertIn(claude["freshness"], ("fresh", "stale"))
        self.assertIsInstance(claude["age_s"], int)
        self.assertFalse(claude["fixture"])

        opencode = by_source["opencode"]
        self.assertEqual(opencode["provider"], "opencode")
        self.assertEqual(opencode["source_id"], "opencode-main")

        # Summary must not expose full payload or raw secret-like material.
        text = raw.decode("utf-8")
        for forbidden in (
            '"derived":',
            '"windows":',
            '"pace":',
            '"ledger":',
            '"cost_usd_est":',
            '"tokens":',
            "Bearer",
            "sk-",
        ):
            self.assertNotIn(forbidden, text)
        allowed_keys = {
            "source",
            "available",
            "snapshot_id",
            "source_id",
            "provider",
            "agent_label",
            "state",
            "observed_at",
            "expires_at",
            "freshness",
            "age_s",
            "fixture",
        }
        for item in data["snapshots"]:
            self.assertLessEqual(set(item), allowed_keys)

    def test_freshness_threshold(self) -> None:
        now = datetime(2026, 12, 24, 12, 25, 52, tzinfo=timezone.utc)
        listing = daemon.build_listing(self.out_dir, now=now)
        self.assertEqual(listing["snapshots"][0]["freshness"], "fresh")
        self.assertEqual(listing["snapshots"][0]["age_s"], 0)

        payload = json.loads(
            (self.out_dir / "snapshot_claude.json").read_text(encoding="utf-8")
        )
        payload["observed_at"] = "2026-12-24T11:57:52Z"  # 28 min
        payload["expires_at"] = "2026-12-24T12:27:52Z"
        (self.out_dir / "snapshot_claude.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )
        listing = daemon.build_listing(self.out_dir, now=now)
        claude = listing["snapshots"][0]
        self.assertEqual(claude["age_s"], 1680)
        self.assertEqual(claude["freshness"], "fresh")

        payload["observed_at"] = "2026-12-24T11:55:44Z"  # 30m08s
        (self.out_dir / "snapshot_claude.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )
        listing = daemon.build_listing(self.out_dir, now=now)
        claude = listing["snapshots"][0]
        self.assertEqual(claude["age_s"], 1808)
        self.assertEqual(claude["freshness"], "stale")

    def test_status_page(self) -> None:
        status, headers, raw = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertTrue(
            headers["content-type"].startswith("text/html; charset=utf-8")
        )
        self.assertIn("no-store", headers["cache-control"])
        body = raw.decode("utf-8")
        self.assertIn("Agent Vane", body)
        self.assertIn("agent-vane", body)
        self.assertIn("claude", body)
        self.assertIn("Credentials stay home", body)


class SnapshotEndpointTests(DaemonTestBase):
    def test_three_sources_content_type_and_payload(self) -> None:
        for source, fixture in FIXTURE_FILES.items():
            with self.subTest(source=source):
                status, headers, raw = self.request(
                    "GET", f"/snapshot/{source}"
                )
                self.assertEqual(status, 200)
                self.assertEqual(
                    headers["content-type"],
                    "application/json; charset=utf-8",
                )
                self.assertIn("no-store", headers["cache-control"])
                self.assertEqual(
                    headers["x-content-type-options"], "nosniff"
                )
                expected = json.loads(fixture.read_text(encoding="utf-8"))
                actual = json.loads(raw.decode("utf-8"))
                self.assertEqual(actual, expected)
                self.assertEqual(actual["schema_version"], 2)

        status, _, raw = self.request("GET", "/snapshot/opencode")
        payload = json.loads(raw.decode("utf-8"))
        self.assertEqual(payload["provider"], "opencode")
        self.assertEqual(payload["agent_label"], "OPENCODE")
        self.assertEqual(len(payload["windows"]), 3)
        self.assertEqual(payload["windows"][2]["label"], "30D")

    def test_unknown_source_404(self) -> None:
        for path in (
            "/snapshot/unknown",
            "/snapshot/",
            "/snapshot/CLAUDE",
            "/snapshot/claude/extra",
            "/snapshot/claude.json",
        ):
            with self.subTest(path=path):
                status, headers, data = self.get_json(path)
                self.assertEqual(status, 404)
                self.assertEqual(
                    headers["content-type"],
                    "application/json; charset=utf-8",
                )
                self.assertEqual(data["error"], "unknown_source")

        status, _, data = self.get_json("/not-a-route")
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "not_found")

    def test_missing_file_returns_503(self) -> None:
        (self.out_dir / "snapshot_codex.json").unlink()
        status, headers, data = self.get_json("/snapshot/codex")
        self.assertEqual(status, 503)
        self.assertEqual(
            headers["content-type"], "application/json; charset=utf-8"
        )
        self.assertIn("no-store", headers["cache-control"])
        self.assertEqual(
            data, {"error": "snapshot_unavailable", "source": "codex"}
        )

        status, _, body = self.request("GET", "/health")
        self.assertEqual(status, 200)
        health = json.loads(body.decode("utf-8"))
        self.assertEqual(health["snapshots"], ["claude", "opencode"])

        status, _, body = self.request("GET", "/snapshots")
        self.assertEqual(status, 200)
        listing = json.loads(body.decode("utf-8"))
        self.assertEqual(listing["sources"], ["claude", "opencode"])
        self.assertNotIn(
            "codex", [item["source"] for item in listing["snapshots"]]
        )

    def test_invalid_json_returns_503(self) -> None:
        (self.out_dir / "snapshot_claude.json").write_text(
            "{not valid json", encoding="utf-8"
        )
        status, _, data = self.get_json("/snapshot/claude")
        self.assertEqual(status, 503)
        self.assertEqual(
            data, {"error": "snapshot_invalid", "source": "claude"}
        )

    def test_path_traversal_rejected(self) -> None:
        paths = (
            "/snapshot/../mock/snapshot_claude_normal.json",
            "/snapshot/../../mock/snapshot_claude_normal.json",
            "/snapshot/..%2f..%2fmock%2fsnapshot_claude_normal.json",
            "/snapshot/%2e%2e%2fmock%2fsnapshot_claude_normal.json",
            "/snapshot/..%5c..%5cmock%5csnapshot_claude_normal.json",
            "/snapshot/%2e%2e%5cmock%5csnapshot_claude_normal.json",
            "/snapshot/..%252f..%252fmock",
            "/snapshot/demo-sample",
        )
        for path in paths:
            with self.subTest(path=path):
                status, headers, raw = self.request("GET", path)
                self.assertIn(status, (400, 404))
                self.assertEqual(status, 404)
                data = json.loads(raw.decode("utf-8"))
                self.assertEqual(data["error"], "unknown_source")
                text = raw.decode("utf-8")
                self.assertNotIn("claude-normal-01", text)
                self.assertNotIn("schema_version", text)
                self.assertNotIn("windows", text)

    def test_write_methods_rejected(self) -> None:
        original = (self.out_dir / "snapshot_claude.json").read_bytes()
        for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS"):
            for path in ("/snapshot/claude", "/snapshots", "/health"):
                with self.subTest(method=method, path=path):
                    status, headers, data = self.request(
                        method,
                        path,
                        body=b'{"action":"write"}',
                        headers={"Content-Type": "application/json"},
                    )
                    self.assertEqual(status, 405)
                    self.assertEqual(headers.get("allow"), "GET")
                    parsed = json.loads(data.decode("utf-8"))
                    self.assertEqual(
                        parsed["error"], "method_not_allowed"
                    )
        self.assertEqual(
            (self.out_dir / "snapshot_claude.json").read_bytes(), original
        )

    def test_demo_fixture_is_marked(self) -> None:
        shutil.copyfile(DEMO_FIXTURE, self.out_dir / "snapshot_claude.json")
        status, _, body = self.request("GET", "/snapshots")
        self.assertEqual(status, 200)
        listing = json.loads(body.decode("utf-8"))
        claude = next(
            item for item in listing["snapshots"] if item["source"] == "claude"
        )
        self.assertTrue(claude["fixture"])
        self.assertEqual(claude["state"], "demo")

        status, headers, raw = self.request("GET", "/snapshot/claude")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("x-token-dial-fixture"), "true")
        payload = json.loads(raw.decode("utf-8"))
        self.assertTrue(payload["demo"])
        self.assertEqual(payload["source"], "demo")


class MissingAndRefreshTests(DaemonTestBase):
    def _start_extra(self, out_dir: Path, **kwargs):
        server = create_server(
            host="127.0.0.1", port=0, out_dir=out_dir, **kwargs
        )
        thread = threading.Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        thread.start()

        def stop() -> None:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

        self.addCleanup(stop)
        return server

    def _request_port(
        self, port: int, path: str
    ) -> tuple[int, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", path, headers={"Connection": "close"})
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_missing_out_dir_does_not_fabricate(self) -> None:
        missing = self.tmp_path / "does-not-exist"
        server = self._start_extra(missing)
        port = server.server_address[1]

        status, raw = self._request_port(port, "/health")
        self.assertEqual(status, 200)
        health = json.loads(raw.decode("utf-8"))
        self.assertEqual(health["snapshots"], [])

        status, raw = self._request_port(port, "/snapshots")
        self.assertEqual(status, 200)
        listing = json.loads(raw.decode("utf-8"))
        self.assertEqual(listing["sources"], [])
        self.assertEqual(listing["snapshots"], [])

        status, raw = self._request_port(port, "/snapshot/claude")
        self.assertEqual(status, 503)
        self.assertEqual(
            json.loads(raw.decode("utf-8")),
            {"error": "snapshot_unavailable", "source": "claude"},
        )
        self.assertFalse(missing.exists())

    def test_failed_refresh_does_not_fabricate_or_clobber(self) -> None:
        def failing_runner(out_dir: Path, timeout: float = 30.0) -> bool:
            return False

        empty_dir = self.tmp_path / "empty-out"
        empty_dir.mkdir()
        self.assertFalse(
            daemon.refresh_snapshots(empty_dir, runner=failing_runner)
        )
        self.assertEqual(list(empty_dir.iterdir()), [])

        before = {
            path.name: path.read_bytes()
            for path in self.out_dir.glob("snapshot_*.json")
        }
        self.assertFalse(
            daemon.refresh_snapshots(self.out_dir, runner=failing_runner)
        )
        after = {
            path.name: path.read_bytes()
            for path in self.out_dir.glob("snapshot_*.json")
        }
        self.assertEqual(before, after)

        server = self._start_extra(
            empty_dir, refresh=True, runner=failing_runner
        )
        self.assertIs(server.refresh_ok, False)
        port = server.server_address[1]
        status, raw = self._request_port(port, "/health")
        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(raw.decode("utf-8"))["snapshots"], []
        )
        status, raw = self._request_port(port, "/snapshot/opencode")
        self.assertEqual(status, 503)

    def test_successful_refresh_runner_is_loaded(self) -> None:
        target_dir = self.tmp_path / "runner-out"

        def ok_runner(out_dir: Path, timeout: float = 30.0) -> bool:
            out_dir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(
                FIXTURE_FILES["claude"], out_dir / "snapshot_claude.json"
            )
            return True

        server = create_server(
            host="127.0.0.1",
            port=0,
            out_dir=target_dir,
            refresh=True,
            runner=ok_runner,
        )
        self.assertIs(server.refresh_ok, True)
        thread = threading.Thread(
            target=server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        thread.start()
        try:
            port = server.server_address[1]
            status, raw = self._request_port(port, "/snapshots")
            self.assertEqual(status, 200)
            listing = json.loads(raw.decode("utf-8"))
            self.assertEqual(listing["sources"], ["claude"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_rejects_non_loopback_host(self) -> None:
        for host in ("0.0.0.0", "192.168.1.10", "::", "example.com", ""):
            with self.subTest(host=host):
                with self.assertRaises(ValueError):
                    create_server(host=host, port=0, out_dir=self.out_dir)

    def test_invalid_port_rejected(self) -> None:
        with self.assertRaises(ValueError):
            create_server(
                host="127.0.0.1", port=70000, out_dir=self.out_dir
            )


class CliTests(DaemonTestBase):
    def test_once_main_prints_summaries(self) -> None:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = daemon.main(["--once", "--out", str(self.out_dir)])
        self.assertEqual(code, 0)
        data = json.loads(buffer.getvalue())
        self.assertTrue(data["ok"])
        self.assertEqual(data["service"], "agent-vane-bridge")
        self.assertEqual(
            data["sources"], ["claude", "codex", "opencode"]
        )
        self.assertEqual(len(data["snapshots"]), 3)

    def test_once_subprocess_entrypoints(self) -> None:
        env = os.environ.copy()
        existing = env.get("PYTHONPATH")
        env["PYTHONPATH"] = (
            str(BRIDGE_DIR) + (os.pathsep + existing if existing else "")
        )
        for module in ("av_bridge", "av_bridge.daemon"):
            with self.subTest(module=module):
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        module,
                        "--once",
                        "--out",
                        str(self.out_dir),
                    ],
                    cwd=str(BRIDGE_DIR),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                data = json.loads(proc.stdout)
                self.assertEqual(
                    data["sources"], ["claude", "codex", "opencode"]
                )

    def test_once_empty_out_dir(self) -> None:
        missing = self.tmp_path / "cli-missing"
        buffer = io.StringIO()
        # Patch adapter refresh so this test never touches real adapters.
        original = daemon.refresh_snapshots
        daemon.refresh_snapshots = lambda *a, **k: False
        try:
            with contextlib.redirect_stdout(buffer):
                code = daemon.main(["--once", "--out", str(missing)])
        finally:
            daemon.refresh_snapshots = original
        self.assertEqual(code, 0)
        data = json.loads(buffer.getvalue())
        self.assertEqual(data["sources"], [])
        self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
