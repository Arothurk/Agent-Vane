"""Token Dial host supervisor.

Keeps the local Web Console and the resident OpenCode push service alive without
a terminal window. Meant to be started once per user session (see
``scripts/register_startup.ps1``); it restarts either child if it exits and
writes PID/state files under ``bridge/out/`` so the Web Console and QA tools can
inspect what is running.

Only the Python standard library is used. No secrets, tokens or device payloads
are logged. The supervisor never talks to the OpenCode API or the device itself;
all device access stays in the child processes.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

DEFAULT_BRIDGE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_WORKSPACE = Path(r"D:\Mosaico\agent_vane_ws")
DEFAULT_PROJECT = "projects/token_dial"
DEFAULT_DEVICE_ID = "4553502d49524953010030eda0f4609e"
DEFAULT_WEBUI_PORT = 8791
DEFAULT_OUT_DIRNAME = "out"
DEFAULT_POLL_INTERVAL_S = 2.0
MAX_RESTART_BACKOFF_S = 10.0
INITIAL_RESTART_BACKOFF_S = 1.0
STOP_TIMEOUT_S = 5.0
HIDE_WINDOW_INTERVAL_S = 1.0


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime())


def build_webui_args(
    *,
    port: int,
    workspace: Path,
    project: str,
    device_id: str,
    out_dir: Path,
    open_browser: bool = False,
) -> list[str]:
    args = [
        "-X", "utf8", "-m", "av_bridge.webui",
        "--port", str(int(port)),
        "--workspace", str(workspace),
        "--project", str(project),
        "--device-id", str(device_id),
        "--out", str(out_dir),
    ]
    if not open_browser:
        args.append("--no-open")
    return args


def build_push_args(
    *,
    workspace: Path,
    project: str,
    device_id: str,
    out_dir: Path,
    interval: float = 4.0,
) -> list[str]:
    return [
        "-X", "utf8", "-m", "av_bridge.push_service",
        "--source", "opencode",
        "--interval", str(float(interval)),
        "--project", str(project),
        "--workspace", str(workspace),
        "--device-id", str(device_id),
        "--out", str(out_dir),
        "--raw-rpc",
    ]


def _console_python(exe: str) -> str:
    """Prefer the console-subsystem python.exe for child processes.

    Children are started with CREATE_NO_WINDOW; a real python.exe attached to
    that hidden console makes its own console grandchildren (mosaico.py ->
    esp_iris.py) inherit the hidden console instead of allocating visible
    terminal windows on the user's desktop.
    """
    path = Path(exe)
    if path.name.lower() == "pythonw.exe":
        candidate = path.with_name("python.exe")
        if candidate.exists():
            return str(candidate)
    return exe


def _hide_gateway_console_windows() -> int:
    """Hide console windows created for the ESP-Iris runtime Gateway.

    Mosaico's shared project Gateway is launched by the official CLI with
    DETACHED_PROCESS on Windows. Because the Gateway runtime is a console
    ``python.exe``, Windows allocates a visible terminal window for it. The
    Gateway is an infrastructure process, so its window is hidden as soon as
    it appears. Only windows whose title contains the ESP-Iris runtime path
    are touched; the user's own terminals are never modified.
    """
    if os.name != "nt":
        return 0
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        hidden = 0

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _callback(hwnd, _lparam):
            nonlocal hidden
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                cls = ctypes.create_unicode_buffer(256)
                title = ctypes.create_unicode_buffer(512)
                user32.GetClassNameW(hwnd, cls, 256)
                if cls.value not in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"):
                    return True
                user32.GetWindowTextW(hwnd, title, 512)
                normalized = title.value.replace("/", "\\").lower()
                if "esp-mosaico\\runtimes\\esp-iris" in normalized:
                    user32.ShowWindow(hwnd, 0)  # SW_HIDE
                    hidden += 1
            except Exception:
                pass
            return True

        user32.EnumWindows(_callback, 0)
        return hidden
    except Exception:
        return 0


def _read_pid(path: Path) -> int | None:
    try:
        raw = path.read_text(encoding="utf-8").strip()
        value = int(raw)
    except (OSError, ValueError):
        return None
    return value if value > 0 else None


def _write_pid(path: Path, pid: int) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(str(int(pid)), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass


def _remove_file(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def _pid_is_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            handle = ctypes.windll.kernel32.OpenProcess(
                PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid)
            )
            if not handle:
                return False
            try:
                exit_code = ctypes.c_ulong(0)
                if not ctypes.windll.kernel32.GetExitCodeProcess(
                    handle, ctypes.byref(exit_code)
                ):
                    return False
                return exit_code.value == 259  # STILL_ACTIVE
            finally:
                ctypes.windll.kernel32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


@dataclass
class ChildSpec:
    name: str
    args: list[str]
    pid_file: Path
    out_log: Path
    err_log: Path


@dataclass
class ManagedChild:
    spec: ChildSpec
    proc: Any = None
    started_at: float = 0.0
    restarts: int = 0
    next_start_at: float = 0.0
    backoff_s: float = INITIAL_RESTART_BACKOFF_S
    last_exit_code: int | None = None
    last_started_iso: str | None = None
    _log_handle: Any = None
    _err_handle: Any = None

    def close_handles(self) -> None:
        for attr in ("_log_handle", "_err_handle"):
            handle = getattr(self, attr)
            if handle is not None:
                try:
                    handle.close()
                except Exception:
                    pass
                setattr(self, attr, None)

    def poll(self) -> int | None:
        if self.proc is None:
            return None
        try:
            code = self.proc.poll()
        except Exception:
            return None
        return code

    def start(
        self,
        *,
        python_exe: str,
        cwd: Path,
        env: Mapping[str, str],
        popen: Callable[..., Any],
    ) -> None:
        self.spec.out_log.parent.mkdir(parents=True, exist_ok=True)
        self._log_handle = open(self.spec.out_log, "ab")
        self._err_handle = open(self.spec.err_log, "ab")
        kwargs: dict[str, Any] = {
            "cwd": str(cwd),
            "env": dict(env),
            "stdin": subprocess.DEVNULL,
            "stdout": self._log_handle,
            "stderr": self._err_handle,
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self.proc = popen([python_exe, *self.spec.args], **kwargs)
            self.started_at = time.monotonic()
            self.last_started_iso = _now_iso()
            pid = int(getattr(self.proc, "pid", 0) or 0)
            if pid > 0:
                _write_pid(self.spec.pid_file, pid)
        except Exception:
            self.close_handles()
            self.proc = None
            self.next_start_at = time.monotonic() + self.backoff_s
            self.backoff_s = min(MAX_RESTART_BACKOFF_S, self.backoff_s * 2.0)

    def stop(self, timeout_s: float = STOP_TIMEOUT_S) -> None:
        proc = self.proc
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    deadline = time.monotonic() + timeout_s
                    while proc.poll() is None and time.monotonic() < deadline:
                        time.sleep(0.05)
            except Exception:
                pass
            try:
                if proc.poll() is None:
                    proc.kill()
            except Exception:
                pass
            try:
                proc.wait(timeout=1.0)
            except Exception:
                pass
        _remove_file(self.spec.pid_file)
        self.proc = None
        self.close_handles()


class HostSupervisor:
    def __init__(
        self,
        *,
        bridge_dir: Path,
        workspace: Path,
        project: str,
        device_id: str,
        out_dir: Path,
        port: int = DEFAULT_WEBUI_PORT,
        python_exe: str | None = None,
        poll_interval: float = DEFAULT_POLL_INTERVAL_S,
        enable_webui: bool = True,
        enable_push: bool = True,
        open_browser: bool = False,
        popen: Callable[..., Any] = subprocess.Popen,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        pid_alive: Callable[[int | None], bool] = _pid_is_alive,
        logger: Callable[[str], None] | None = None,
    ) -> None:
        self.bridge_dir = Path(bridge_dir)
        self.workspace = Path(workspace)
        self.project = str(project)
        self.device_id = str(device_id)
        self.out_dir = Path(out_dir)
        self.port = int(port)
        self.python_exe = _console_python(python_exe or sys.executable)
        self.poll_interval = max(0.1, float(poll_interval))
        self.popen = popen
        self.clock = clock
        self.sleep = sleep
        self.pid_alive = pid_alive
        self.stop_requested = False
        self._logger = logger or self._default_log

        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        env.setdefault("TOKEN_DIAL_LOCAL_USAGE", "1")
        self._env = env

        self.children: list[ManagedChild] = []
        if enable_webui:
            self.children.append(
                ManagedChild(
                    spec=ChildSpec(
                        name="webui",
                        args=build_webui_args(
                            port=self.port,
                            workspace=self.workspace,
                            project=self.project,
                            device_id=self.device_id,
                            out_dir=self.out_dir,
                            open_browser=open_browser,
                        ),
                        pid_file=self.out_dir / "webui.pid",
                        out_log=self.out_dir / "webui.log",
                        err_log=self.out_dir / "webui.err.log",
                    )
                )
            )
        if enable_push:
            self.children.append(
                ManagedChild(
                    spec=ChildSpec(
                        name="push_service",
                        args=build_push_args(
                            workspace=self.workspace,
                            project=self.project,
                            device_id=self.device_id,
                            out_dir=self.out_dir,
                        ),
                        pid_file=self.out_dir / "push_service.pid",
                        out_log=self.out_dir / "push_service.log",
                        err_log=self.out_dir / "push_service.err.log",
                    )
                )
            )
        self.supervisor_pid_file = self.out_dir / "host_supervisor.pid"
        self.state_file = self.out_dir / "host_supervisor_state.json"
        self.log_file = self.out_dir / "host_supervisor.log"
        self.hold_file = self.out_dir / "supervisor.hold"

    def _default_log(self, message: str) -> None:
        try:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_file, "a", encoding="utf-8") as handle:
                handle.write(f"{_now_iso()} {message}\n")
        except OSError:
            pass

    def log(self, message: str) -> None:
        try:
            self._logger(message)
        except Exception:
            pass

    def request_stop(self, *_args: Any) -> None:
        self.stop_requested = True

    def _snapshot(self) -> dict[str, Any]:
        children: dict[str, Any] = {}
        for child in self.children:
            proc = child.proc
            pid = int(getattr(proc, "pid", 0) or 0) if proc is not None else None
            alive = bool(proc is not None and child.poll() is None)
            children[child.spec.name] = {
                "alive": alive,
                "pid": pid if alive else None,
                "restarts": child.restarts,
                "last_exit_code": child.last_exit_code,
                "last_started_at": child.last_started_iso,
            }
        return {
            "ok": True,
            "pid": os.getpid(),
            "updated_at": _now_iso(),
            "port": self.port,
            "children": children,
        }

    def _write_state(self) -> None:
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            tmp = self.state_file.with_suffix(self.state_file.suffix + ".tmp")
            tmp.write_text(
                json.dumps(self._snapshot(), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            tmp.replace(self.state_file)
        except OSError:
            pass

    def _reap_and_start(self) -> None:
        now = self.clock()
        for child in self.children:
            if child.proc is not None:
                code = child.poll()
                if code is not None:
                    child.last_exit_code = code
                    child.proc = None
                    _remove_file(child.spec.pid_file)
                    child.close_handles()
                    child.restarts += 1
                    child.backoff_s = min(
                        MAX_RESTART_BACKOFF_S, max(INITIAL_RESTART_BACKOFF_S, child.backoff_s * 2.0)
                    )
                    child.next_start_at = now + child.backoff_s
                    self.log(
                        f"child_exit name={child.spec.name} code={code} "
                        f"restarts={child.restarts} retry_in={child.backoff_s:.1f}s"
                    )
                continue
            if now < child.next_start_at:
                continue
            if child.spec.name == "push_service" and self.hold_file.exists():
                continue
            child.start(
                python_exe=self.python_exe,
                cwd=self.bridge_dir,
                env=self._env,
                popen=self.popen,
            )
            if child.proc is not None:
                # Reset backoff after a child stayed up for long enough.
                child.backoff_s = INITIAL_RESTART_BACKOFF_S
                self.log(
                    f"child_start name={child.spec.name} pid={getattr(child.proc, 'pid', None)}"
                )
            else:
                self.log(f"child_start_failed name={child.spec.name}")
                child.next_start_at = now + child.backoff_s

    def run_once(self) -> None:
        if self.stop_requested:
            return
        self._reap_and_start()
        self._write_state()

    def run_forever(self) -> int:
        previous_pid = _read_pid(self.supervisor_pid_file)
        if self.pid_alive(previous_pid) and previous_pid != os.getpid():
            self.log(f"already_running pid={previous_pid}")
            return 0
        self.out_dir.mkdir(parents=True, exist_ok=True)
        _write_pid(self.supervisor_pid_file, os.getpid())
        for sig_name in ("SIGINT", "SIGTERM"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                try:
                    signal.signal(sig, self.request_stop)
                except (ValueError, OSError):
                    pass
        self.log(
            f"supervisor_start pid={os.getpid()} port={self.port} "
            f"children={[c.spec.name for c in self.children]}"
        )
        last_hide: float | None = None

        def hide_due() -> None:
            nonlocal last_hide
            if os.name != "nt":
                return
            now = time.monotonic()
            if last_hide is not None and (now - last_hide) < HIDE_WINDOW_INTERVAL_S:
                return
            _hide_gateway_console_windows()
            last_hide = time.monotonic()

        try:
            while not self.stop_requested:
                self.run_once()
                hide_due()
                # Sleep in small slices so Ctrl-C is responsive and any
                # detached Gateway console window is hidden promptly without
                # enumerating every desktop window on every slice.
                remaining = self.poll_interval
                while remaining > 0 and not self.stop_requested:
                    step = min(0.25, remaining)
                    self.sleep(step)
                    hide_due()
                    remaining -= step
        finally:
            for child in self.children:
                child.stop()
            _remove_file(self.supervisor_pid_file)
            self.log("supervisor_stop")
        return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="av_bridge.host_supervisor",
        description="Keep the Token Dial local Web Console and push service running.",
    )
    parser.add_argument("--bridge-dir", default=str(DEFAULT_BRIDGE_DIR))
    parser.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    parser.add_argument("--project", default=DEFAULT_PROJECT)
    parser.add_argument("--device-id", default=os.environ.get("TOKEN_DIAL_DEVICE_ID", DEFAULT_DEVICE_ID))
    parser.add_argument("--out", default=None, help="runtime directory (default: <bridge>/out)")
    parser.add_argument("--port", type=int, default=DEFAULT_WEBUI_PORT)
    parser.add_argument("--no-webui", action="store_true")
    parser.add_argument("--no-push", action="store_true")
    parser.add_argument("--open-ui", action="store_true", help="open the Web Console in a browser")
    parser.add_argument("--once", action="store_true", help="debug: start children once and exit")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    bridge_dir = Path(args.bridge_dir)
    out_dir = Path(args.out) if args.out else bridge_dir / DEFAULT_OUT_DIRNAME
    supervisor = HostSupervisor(
        bridge_dir=bridge_dir,
        workspace=Path(args.workspace),
        project=args.project,
        device_id=args.device_id,
        out_dir=out_dir,
        port=args.port,
        enable_webui=not args.no_webui,
        enable_push=not args.no_push,
        open_browser=bool(args.open_ui),
    )
    if args.once:
        supervisor.out_dir.mkdir(parents=True, exist_ok=True)
        _write_pid(supervisor.supervisor_pid_file, os.getpid())
        try:
            supervisor.run_once()
        finally:
            for child in supervisor.children:
                child.stop()
            _remove_file(supervisor.supervisor_pid_file)
        return 0
    return supervisor.run_forever()


if __name__ == "__main__":
    raise SystemExit(main())
