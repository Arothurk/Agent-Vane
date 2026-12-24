from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from av_bridge import host_supervisor as hs


class FakeProc:
    def __init__(self, pid: int):
        self.pid = pid
        self.returncode = None
        self.terminated = False
        self.killed = False

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminated = True
        if self.returncode is None:
            self.returncode = 0

    def kill(self):
        self.killed = True
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode


class HostSupervisorTests(unittest.TestCase):
    def test_command_lines_contain_required_arguments(self):
        webui = hs.build_webui_args(
            port=8791,
            workspace=Path(r"D:\ws"),
            project="projects/token_dial",
            device_id="dev1",
            out_dir=Path(r"D:\out"),
        )
        self.assertIn("av_bridge.webui", webui)
        self.assertIn("8791", webui)
        self.assertIn("--no-open", webui)
        self.assertIn("D:\\out", webui)
        push = hs.build_push_args(
            workspace=Path(r"D:\ws"),
            project="projects/token_dial",
            device_id="dev1",
            out_dir=Path(r"D:\out"),
        )
        self.assertIn("av_bridge.push_service", push)
        self.assertIn("--source", push)
        self.assertIn("opencode", push)
        self.assertIn("dev1", push)
        self.assertIn("--raw-rpc", push)

    def test_children_env_uses_local_usage_unless_explicitly_disabled(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("TOKEN_DIAL_LOCAL_USAGE", None)
                sup = hs.HostSupervisor(
                    bridge_dir=Path(td),
                    workspace=Path(td),
                    project="projects/token_dial",
                    device_id="dev1",
                    out_dir=Path(td) / "out",
                    logger=lambda m: None,
                )
                self.assertEqual(sup._env.get("TOKEN_DIAL_LOCAL_USAGE"), "1")
                self.assertEqual(sup._env.get("PYTHONUTF8"), "1")
            with mock.patch.dict(
                os.environ, {"TOKEN_DIAL_LOCAL_USAGE": "0"}, clear=False
            ):
                sup2 = hs.HostSupervisor(
                    bridge_dir=Path(td),
                    workspace=Path(td),
                    project="projects/token_dial",
                    device_id="dev1",
                    out_dir=Path(td) / "out2",
                    logger=lambda m: None,
                )
                self.assertEqual(sup2._env.get("TOKEN_DIAL_LOCAL_USAGE"), "0")

    def test_supervisor_spawns_children_and_writes_pid_files(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "out"
            procs = []
            cmds = []

            def fake_popen(cmd, **kwargs):
                cmds.append(cmd)
                proc = FakeProc(100 + len(procs))
                procs.append(proc)
                return proc

            sup = hs.HostSupervisor(
                bridge_dir=Path(td),
                workspace=Path(td),
                project="projects/token_dial",
                device_id="dev1",
                out_dir=out,
                poll_interval=0.1,
                popen=fake_popen,
                sleep=lambda s: None,
                logger=lambda m: None,
            )
            sup.run_once()
            self.assertEqual(len(cmds), 2)
            self.assertEqual(len(sup.children), 2)
            for child in sup.children:
                pid = int(child.spec.pid_file.read_text(encoding="utf-8"))
                self.assertGreater(pid, 0)
            state = (out / "host_supervisor_state.json").read_text(encoding="utf-8")
            self.assertIn('"webui"', state)
            self.assertIn('"push_service"', state)
            sup.run_once()  # still alive -> no duplicate spawns
            self.assertEqual(len(cmds), 2)
            for child in sup.children:
                child.stop()

    def test_exited_child_is_restarted_after_backoff(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "out"
            now = [100.0]
            procs = []

            def fake_popen(cmd, **kwargs):
                proc = FakeProc(200 + len(procs))
                procs.append(proc)
                return proc

            sup = hs.HostSupervisor(
                bridge_dir=Path(td),
                workspace=Path(td),
                project="projects/token_dial",
                device_id="dev1",
                out_dir=out,
                enable_webui=True,
                enable_push=False,
                popen=fake_popen,
                clock=lambda: now[0],
                sleep=lambda s: None,
                logger=lambda m: None,
            )
            sup.run_once()
            self.assertEqual(len(procs), 1)
            self.assertIsNotNone(sup.children[0].proc)
            procs[0].returncode = 3
            sup.run_once()  # detects exit, schedules retry
            self.assertIsNone(sup.children[0].proc)
            self.assertEqual(sup.children[0].last_exit_code, 3)
            self.assertEqual(sup.children[0].restarts, 1)
            now[0] += 5.0
            sup.run_once()
            self.assertEqual(len(procs), 2)
            self.assertIsNotNone(sup.children[0].proc)
            sup.children[0].stop()

    def test_already_running_supervisor_is_not_duplicated(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "out"
            out.mkdir(parents=True)
            (out / "host_supervisor.pid").write_text("4242", encoding="utf-8")
            sup = hs.HostSupervisor(
                bridge_dir=Path(td),
                workspace=Path(td),
                project="projects/token_dial",
                device_id="dev1",
                out_dir=out,
                pid_alive=lambda pid: pid == 4242,
                popen=lambda *a, **k: (_ for _ in ()).throw(AssertionError("should not spawn")),
                logger=lambda m: None,
            )
            self.assertEqual(sup.run_forever(), 0)
            self.assertIsNone(sup.children[0].proc)

    def test_default_logger_writes_no_environment(self):
        with tempfile.TemporaryDirectory() as td:
            sup = hs.HostSupervisor(
                bridge_dir=Path(td),
                workspace=Path(td),
                project="projects/token_dial",
                device_id="dev1",
                out_dir=Path(td) / "out",
            )
            sup.log("hello")
            self.assertIn("hello", sup.log_file.read_text(encoding="utf-8"))

    def test_console_python_prefers_python_exe_over_pythonw(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pyw = root / "pythonw.exe"
            py = root / "python.exe"
            pyw.write_text("", encoding="utf-8")
            self.assertEqual(hs._console_python(str(pyw)), str(pyw))
            py.write_text("", encoding="utf-8")
            self.assertEqual(hs._console_python(str(pyw)), str(py))
            self.assertEqual(hs._console_python(str(py)), str(py))

    def test_hold_file_prevents_push_service_restart(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "out"
            out.mkdir(parents=True)
            (out / "supervisor.hold").write_text("hold\n", encoding="utf-8")
            calls = []

            def fake_popen(cmd, **kwargs):
                calls.append(cmd)
                return FakeProc(500 + len(calls))

            sup = hs.HostSupervisor(
                bridge_dir=Path(td),
                workspace=Path(td),
                project="projects/token_dial",
                device_id="dev1",
                out_dir=out,
                enable_webui=False,
                enable_push=True,
                popen=fake_popen,
                sleep=lambda s: None,
                logger=lambda m: None,
            )
            sup.run_once()
            self.assertEqual(calls, [])
            self.assertIsNone(sup.children[0].proc)
            (out / "supervisor.hold").unlink()
            sup.run_once()
            self.assertEqual(len(calls), 1)
            self.assertIsNotNone(sup.children[0].proc)
            sup.children[0].stop()


if __name__ == "__main__":
    unittest.main()
