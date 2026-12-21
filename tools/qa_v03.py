#!/usr/bin/env python3
"""Token Dial v0.3 QA harness (device matrix, host sim, image analysis).

Python 3.12 standard library only.

What it does
------------
* Device matrix (``--device``): starts a short-lived project Gateway through
  the official ``python mosaico.py iris run --project projects/token_dial``,
  parses its loopback URL, injects normalized pointer gestures through
  ``esp_iris.py ctl --url URL --json input <device_id> --gesture ...`` and
  captures 480x480 frames through ``mosaico.py iris screenshot``.  It always
  cleans up in ``finally``: releases the owned device, kills only its own
  ``iris run`` client process tree, waits for the shared Gateway to idle-stop
  and (only when needed) runs the official ``mosaico.py iris reconcile``.
  It never restarts, flashes, recovers or opens serial ports directly.
* Guest v0.3 scenarios (``--features v03``): detects PULSE/HUB integration in
  the runtime source and, when present, exercises swipe down (HUB), a true
  wall-clock long press via raw pointer/v1 RPC hold (PULSE), their return
  gestures and a 2-second countdown check.  On older firmware (0.1.0) these
  are recorded as ``expected-unsupported`` and skipped.  The legacy batched
  ``long_press`` gesture payload is kept for host replay only (on device it
  batches all points into one frame or times out).
* Host simulation (``--host``): runs ``python mosaico.py game sim --project
  projects/token_dial --headless --frames 120 --state-output ...`` with the
  pinned IDF environment and host C compiler wrapper, optionally replays
  gestures (``--replay``).  Build/concurrency failures are recorded, never
  fatal to the rest of the run.
* Analysis (``--analyze``, also run automatically after captures): decodes
  PNGs with stdlib zlib only, computes 480x480 check, non-black ratio, unique
  colours, adjacent-pixel difference distribution and difference against the
  legacy baseline ``evidence/firmware/device/device-current-review.png``.
  Writes ``analysis.json`` and ``summary.md``.

Outputs go under ``--out DIR`` or ``--tag NAME`` (default
``token_dial/evidence/firmware/v0.3/<timestamp>``).  No credentials, pairing
tokens or secrets are logged.
"""
from __future__ import annotations

import argparse
import base64
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path
from typing import Any, Callable

SCRIPT_PATH = Path(__file__).resolve()
TOKEN_DIAL_ROOT = SCRIPT_PATH.parents[1]
DEFAULT_WORKSPACE = Path(r"D:\Mosaico\agent_vane_ws")
DEFAULT_PROJECT_REL = "projects/token_dial"
DEFAULT_DEVICE_ID = "4553502d49524953010030eda0f4609e"
DEFAULT_OUT_ROOT = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.3"
DEFAULT_REFERENCE_IMAGE = (
    TOKEN_DIAL_ROOT / "evidence" / "firmware" / "device" / "device-current-review.png"
)
DEFAULT_IDF_PATH = Path(r"D:\Mosaico\esp-idf")
DEFAULT_IDF_TOOLS_PATH = Path(r"D:\Mosaico\esp-idf-tools")
IDF_PYTHON_SCRIPTS = (
    DEFAULT_IDF_TOOLS_PATH / "python_env" / "idf6.2_py3.12_env" / "Scripts"
)
DEFAULT_IRIS_PYTHON = Path(
    r"C:\Users\16super\AppData\Local\esp-mosaico\runtimes\esp-iris"
    r"\cf153d9cefa30290\py3.12\Scripts\python.exe"
)
DEFAULT_HOST_CC = Path(r"D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd")

PROVIDERS = [
    ("CLAUDE", "claude"),
    ("CODEX", "codex"),
    ("OPENCODE", "opencode"),
]
PHASES = ["normal", "pace", "warn80", "crit95", "over", "stale", "offline"]

RENDER_BUDGET_MS = 3.0
LEGACY_RENDER_REFERENCE_MS = 0.6

GESTURE_DEFS: dict[str, dict[str, Any]] = {
    "tap": {
        "begin": {"x": 5000, "y": 5000},
        "moves": [],
        "end": {"x": 5000, "y": 5000},
    },
    "swipe_right": {
        "begin": {"x": 2500, "y": 5000},
        "moves": [{"x": 4000, "y": 5000}, {"x": 5500, "y": 5000}, {"x": 7000, "y": 5000}],
        "end": {"x": 8000, "y": 5000},
    },
    "swipe_left": {
        "begin": {"x": 7500, "y": 5000},
        "moves": [{"x": 6000, "y": 5000}, {"x": 4500, "y": 5000}, {"x": 3000, "y": 5000}],
        "end": {"x": 2000, "y": 5000},
    },
    "swipe_down": {
        "begin": {"x": 5000, "y": 2500},
        "moves": [{"x": 5000, "y": 4000}, {"x": 5000, "y": 5500}, {"x": 5000, "y": 7000}],
        "end": {"x": 5000, "y": 8000},
    },
    "swipe_up": {
        "begin": {"x": 5000, "y": 7500},
        "moves": [{"x": 5000, "y": 6000}, {"x": 5000, "y": 4500}, {"x": 5000, "y": 3000}],
        "end": {"x": 5000, "y": 2000},
    },
}


class DeviceFlowError(RuntimeError):
    pass


def iso_now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def excerpt(text: str, limit: int = 800) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit] + "... [truncated]"


def png_size(path: Path) -> tuple[int, int] | None:
    try:
        with path.open("rb") as handle:
            head = handle.read(24)
    except OSError:
        return None
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return None
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def parse_json_output(text: str) -> Any:
    """Parse a JSON document from CLI stdout (whole output or last JSON line)."""
    stripped = (text or "").strip()
    if not stripped:
        return None
    try:
        return json.loads(stripped)
    except ValueError:
        pass
    for line in reversed(stripped.splitlines()):
        candidate = line.strip()
        if candidate.startswith("{") and candidate.endswith("}"):
            try:
                return json.loads(candidate)
            except ValueError:
                continue
    return None


class Logger:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fp = self.path.open("w", encoding="utf-8")

    def log(self, level: str, message: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] [{level}] {message}"
        print(line, flush=True)
        self._fp.write(line + "\n")
        self._fp.flush()

    def info(self, message: str) -> None:
        self.log("INFO", message)

    def ok(self, message: str) -> None:
        self.log("OK", message)

    def warn(self, message: str) -> None:
        self.log("WARN", message)

    def fail(self, message: str) -> None:
        self.log("FAIL", message)

    def close(self) -> None:
        try:
            self._fp.close()
        except OSError:
            pass


def find_python() -> str:
    return shutil.which("python") or sys.executable


def locate_iris_python(explicit: Path | None) -> Path:
    if explicit:
        return explicit
    if DEFAULT_IRIS_PYTHON.is_file():
        return DEFAULT_IRIS_PYTHON
    base = Path.home() / "AppData" / "Local" / "esp-mosaico" / "runtimes" / "esp-iris"
    if base.is_dir():
        matches = sorted(base.glob("*/py3.*/Scripts/python.exe"))
        if matches:
            return matches[-1]
    return DEFAULT_IRIS_PYTHON


def build_environment(workspace: Path, *, include_cc: bool = True) -> tuple[dict[str, str], dict[str, Any]]:
    env = os.environ.copy()
    env["IDF_PATH"] = str(DEFAULT_IDF_PATH)
    env["IDF_TOOLS_PATH"] = str(DEFAULT_IDF_TOOLS_PATH)
    prefixes: list[str] = []
    cc_path: str | None = None
    if include_cc:
        existing_cc = env.get("CC", "").strip()
        if existing_cc:
            cc_path = existing_cc
        elif DEFAULT_HOST_CC.is_file():
            cc_path = str(DEFAULT_HOST_CC)
            env["CC"] = cc_path
        if cc_path and Path(cc_path).is_file():
            comp_dir = str(Path(cc_path).resolve().parent)
            if comp_dir not in prefixes:
                prefixes.append(comp_dir)
    if IDF_PYTHON_SCRIPTS.is_dir():
        prefixes.append(str(IDF_PYTHON_SCRIPTS))
    if prefixes:
        env["PATH"] = os.pathsep.join(prefixes) + os.pathsep + env.get("PATH", "")
    env["PYTHONIOENCODING"] = "utf-8"
    info = {
        "idf_path": str(DEFAULT_IDF_PATH),
        "idf_tools_path": str(DEFAULT_IDF_TOOLS_PATH),
        "idf_python_scripts_present": IDF_PYTHON_SCRIPTS.is_dir(),
        "cc": cc_path,
        "path_prefixes": prefixes,
    }
    return env, info


def run_mosaico(
    python_exe: str,
    workspace: Path,
    env: dict[str, str],
    arguments: list[str],
    *,
    timeout: float,
    json_output: bool = True,
) -> tuple[int, str, str, float, list[str]]:
    cmd = [python_exe, "-X", "utf8", "mosaico.py", *arguments]
    started = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(workspace),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        rc, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired as error:
        raw_out = error.stdout if isinstance(error.stdout, str) else (error.stdout or b"").decode("utf-8", "replace")
        raw_err = error.stderr if isinstance(error.stderr, str) else (error.stderr or b"").decode("utf-8", "replace")
        rc, stdout, stderr = -1, raw_out, raw_err + f"\n[timeout after {timeout}s]"
    except OSError as error:
        rc, stdout, stderr = -1, "", f"failed to start: {error}"
    elapsed = round(time.monotonic() - started, 2)
    return rc, stdout, stderr, elapsed, cmd


def mosaico_json(
    python_exe: str,
    workspace: Path,
    env: dict[str, str],
    arguments: list[str],
    *,
    timeout: float,
) -> dict[str, Any]:
    rc, stdout, stderr, elapsed, cmd = run_mosaico(
        python_exe, workspace, env, arguments, timeout=timeout
    )
    parsed = parse_json_output(stdout)
    result = {
        "ok": rc == 0 and isinstance(parsed, dict) and parsed.get("ok") is not False,
        "exit_code": rc,
        "elapsed_seconds": elapsed,
        "command": cmd,
        "json": parsed if isinstance(parsed, dict) else None,
        "stdout_tail": excerpt(stdout, 600),
        "stderr_tail": excerpt(stderr, 600),
    }
    if result["ok"] and result["json"] is None:
        result["ok"] = False
        result["parse_error"] = "stdout did not contain a JSON object"
    return result


def strip_c_comments(text: str) -> str:
    return re.sub(r"/\*.*?\*/|//[^\n]*", " ", text, flags=re.DOTALL)


def parse_version_tuple(version: Any) -> tuple[int, ...] | None:
    match = re.match(r"^\s*v?(\d+)\.(\d+)(?:\.(\d+))?", str(version or ""))
    if not match:
        return None
    return tuple(int(part) for part in match.groups(default="0"))


NORMAL_GREEN_PIXEL_THRESHOLD = 400
SCREEN_MAIN_MAX_NONBLACK_RATIO = 0.28
SCREEN_PULSE_MAX_NONBLACK_RATIO = 0.47


def count_signal_green_pixels(rgb: bytes) -> int:
    """Count signal-lime (#C7FF3A) pixels; the NORMAL phase is the only main
    screen with a large green-dominant accent area (PACE/WARN80 accents are
    caution yellow, CRIT95 orange, OVER red, STALE/OFFLINE dim gray)."""
    r_ch = rgb[0::3]
    g_ch = rgb[1::3]
    b_ch = rgb[2::3]
    count = 0
    for r, g, b in zip(r_ch, g_ch, b_ch):
        if g >= 150 and g > r + 30 and g > b + 40:
            count += 1
    return count


def screen_metrics(rgb: bytes) -> dict[str, Any]:
    r_ch = rgb[0::3]
    g_ch = rgb[1::3]
    b_ch = rgb[2::3]
    total = len(r_ch)
    nonblack = 0
    green = 0
    for r, g, b in zip(r_ch, g_ch, b_ch):
        if r > 8 or g > 8 or b > 8:
            nonblack += 1
        if g >= 150 and g > r + 30 and g > b + 40:
            green += 1
    ratio = nonblack / total if total else 0.0
    if ratio < SCREEN_MAIN_MAX_NONBLACK_RATIO:
        screen = "main"
    elif ratio < SCREEN_PULSE_MAX_NONBLACK_RATIO:
        screen = "pulse"
    else:
        screen = "hub"
    return {
        "screen": screen,
        "nonblack_ratio": round(ratio, 6),
        "green_pixels": green,
    }


def detect_v03_source(project: Path) -> dict[str, Any]:
    runtime = project / "components" / "app_game_runtime" / "app_game_runtime.c"
    secondary_c = project / "components" / "app_game_runtime" / "av_secondary.c"
    markers: list[str] = []
    if runtime.is_file():
        code = strip_c_comments(read_text(runtime))
        for token in (
            "av_pulse_draw",
            "av_hub_draw",
            "av_secondary.h",
            "SCREEN_PULSE",
            "SCREEN_HUB",
            "AV_SCREEN_PULSE",
            "AV_SCREEN_HUB",
        ):
            if token in code:
                markers.append(f"app_game_runtime.c:{token}")
    return {
        "supported": bool(markers),
        "markers": markers,
        "files_checked": [str(runtime), str(secondary_c)],
        "av_secondary_c_present": secondary_c.is_file(),
        "method": "runtime source call/reference markers for PULSE/HUB (comments stripped)",
    }


# ---------------------------------------------------------------------------
# Device gateway session management
# ---------------------------------------------------------------------------


class GatewaySession:
    def __init__(
        self,
        python_exe: str,
        workspace: Path,
        rel_project: str,
        env: dict[str, str],
        device_id: str | None,
        logs_dir: Path,
        logger: Logger,
    ) -> None:
        self.python_exe = python_exe
        self.workspace = workspace
        self.rel_project = rel_project
        self.env = env
        self.device_id = device_id
        self.logs_dir = logs_dir
        self.logger = logger
        self.log_path = logs_dir / "gateway.log"
        self.proc: subprocess.Popen[bytes] | None = None
        self.url: str | None = None
        self.port: int | None = None
        self.session_id: str | None = None
        self.started = False
        self.cleanup_state: dict[str, Any] = {}

    def preflight(self) -> dict[str, Any]:
        res = mosaico_json(
            self.python_exe,
            self.workspace,
            self.env,
            ["iris", "status", "--project", self.rel_project, "--json"],
            timeout=25,
        )
        data = res.get("json") or {}
        return {
            "ok": res["ok"],
            "running": bool(data.get("running", False)),
            "session": data.get("session"),
            "orphaned_sessions": data.get("orphaned_sessions"),
            "raw": data,
            "exit_code": res["exit_code"],
            "stderr_tail": res["stderr_tail"],
        }

    def start(self, timeout: float = 45.0) -> tuple[str, str | None]:
        args = ["iris", "run", "--project", self.rel_project]
        if self.device_id:
            args += ["--device-id", self.device_id]
        cmd = [self.python_exe, "-X", "utf8", "mosaico.py", *args]
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.logger.info(f"starting project gateway: {' '.join(cmd)} (cwd={self.workspace})")
        log_fh = self.log_path.open("w", encoding="utf-8")
        try:
            self.proc = subprocess.Popen(
                cmd,
                cwd=str(self.workspace),
                env=self.env,
                stdin=subprocess.DEVNULL,
                stdout=log_fh,
                stderr=subprocess.STDOUT,
            )
        except OSError as error:
            log_fh.close()
            raise DeviceFlowError(f"failed to start mosaico.py iris run: {error}") from error
        log_fh.close()
        self.started = True

        deadline = time.monotonic() + timeout
        url: str | None = None
        session_id: str | None = None
        while time.monotonic() < deadline:
            text = self._log_text()
            match = re.search(r"(http://127\.0\.0\.1:(\d+))", text)
            if match:
                url = match.group(1)
                self.port = int(match.group(2))
                sid = re.search(r"session=([0-9a-fA-F-]+)", text)
                if sid:
                    session_id = sid.group(1)
                break
            if self.proc.poll() is not None:
                raise DeviceFlowError(
                    f"mosaico.py iris run exited early (rc={self.proc.returncode}); log: "
                    + excerpt(text, 500)
                )
            time.sleep(0.25)
        if not url:
            raise DeviceFlowError(
                f"timed out after {timeout}s waiting for project Gateway URL in {self.log_path}"
            )
        self.url = url
        self.session_id = session_id
        self.logger.info(f"project gateway ready at {url} session={session_id or 'unknown'}")
        return url, session_id

    def _log_text(self) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def wait_device(self, timeout: float = 25.0) -> tuple[str | None, str | None]:
        """Wait for the run client to acquire the device.

        Returns ``(device_id, skip_reason)``.  When another live Gateway owns
        the device, ``mosaico.py iris run`` keeps the Gateway up but reports an
        automatic-connection error; we return a skip reason instead of racing
        for ownership.
        """
        deadline = time.monotonic() + timeout
        selected_id: str | None = None
        error_line: str | None = None
        while time.monotonic() < deadline:
            text = self._log_text()
            sel = re.search(r"device: (?:automatically selected|selected) ([0-9a-f]{32})", text)
            if sel:
                selected_id = sel.group(1)
                break
            err = re.search(r"(?:Gateway ready; )?automatic connection: (.+)", text)
            if err:
                error_line = err.group(1).strip()
                break
            if self.proc is not None and self.proc.poll() is not None:
                break
            time.sleep(0.25)
        if self.device_id and selected_id and self.device_id != selected_id:
            return None, f"gateway selected {selected_id}, expected {self.device_id}"
        if self.device_id:
            # The gateway may have selected the requested ID; if no line was
            # observed but acquisition error did not occur, trust requested ID.
            if selected_id is None and error_line is None:
                return self.device_id, None
            return (self.device_id, None) if not error_line else (None, error_line)
        if selected_id:
            self.device_id = selected_id
            return selected_id, None
        if error_line:
            return None, error_line
        return None, "device selection was not observed in gateway log"

    def kill_client_tree(self) -> dict[str, Any]:
        info: dict[str, Any] = {"pid": None, "killed": False, "method": None, "exit_code": None}
        proc = self.proc
        if proc is None:
            return info
        info["pid"] = proc.pid
        if proc.poll() is not None:
            info["exit_code"] = proc.returncode
            info["killed"] = True
            info["method"] = "already-exited"
            return info
        if os.name == "nt":
            try:
                tk = subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=25,
                )
                info["method"] = "taskkill /PID <our-pid> /T /F"
                info["taskkill_exit"] = tk.returncode
                info["taskkill_output"] = excerpt((tk.stdout or "") + " " + (tk.stderr or ""), 300)
            except (OSError, subprocess.TimeoutExpired) as error:
                info["taskkill_error"] = str(error)
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        info["exit_code"] = proc.poll()
        info["killed"] = proc.poll() is not None
        if not info["method"]:
            info["method"] = "proc.kill"
        return info

    def status_passive(self) -> dict[str, Any]:
        res = mosaico_json(
            self.python_exe,
            self.workspace,
            self.env,
            ["iris", "status", "--project", self.rel_project, "--json"],
            timeout=25,
        )
        data = res.get("json") or {}
        return {
            "ok": res["ok"],
            "running": bool(data.get("running", False)),
            "session": data.get("session"),
            "orphaned_sessions": data.get("orphaned_sessions"),
            "raw": data,
            "exit_code": res["exit_code"],
            "stderr_tail": res["stderr_tail"],
        }

    def find_listening_pid(self) -> int | None:
        if not self.port or os.name != "nt":
            return None
        try:
            res = subprocess.run(
                ["netstat", "-ano", "-p", "tcp"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        pattern = re.compile(
            r"^\s*TCP\s+127\.0\.0\.1:" + str(self.port) + r"\s+\S+\s+LISTENING\s+(\d+)\s*$",
            re.IGNORECASE,
        )
        for line in (res.stdout or "").splitlines():
            match = pattern.match(line)
            if match:
                return int(match.group(1))
        return None

    def cleanup(
        self,
        *,
        device_id: str | None,
        release_owned: bool,
        wait_seconds: float = 42.0,
        logger: Logger,
    ) -> dict[str, Any]:
        """Release the device, stop our client tree, wait idle shutdown, reconcile if needed."""
        record: dict[str, Any] = {
            "started_by_us": self.started,
            "pid": self.proc.pid if self.proc is not None else None,
            "url": self.url,
            "session_id": self.session_id,
            "steps": [],
            "clean": False,
        }
        cleanup_log = self.logs_dir / "cleanup.json"
        if not self.started:
            record["clean"] = True
            record["reason"] = "no gateway started by this run"
            _write_json(cleanup_log, record)
            return record

        target_device = device_id or self.device_id
        release_ok = False
        if release_owned and target_device:
            res = mosaico_json(
                self.python_exe,
                self.workspace,
                self.env,
                ["iris", "release", "--device-id", target_device, "--project", self.rel_project, "--json"],
                timeout=30,
            )
            release_ok = bool(res["ok"])
            step = {
                "step": "release_device",
                "device_id": target_device,
                "ok": release_ok,
                "exit_code": res["exit_code"],
                "elapsed_seconds": res["elapsed_seconds"],
                "json": res.get("json"),
                "stderr_tail": res.get("stderr_tail"),
            }
            record["steps"].append(step)
            logger.info(
                "gateway cleanup: release device "
                + ("ok" if release_ok else f"failed (exit={res['exit_code']})")
            )

        kill_info = self.kill_client_tree()
        record["steps"].append({"step": "kill_our_client_tree", **kill_info})
        logger.info(
            f"gateway cleanup: stopped our iris run client pid={kill_info.get('pid')} "
            f"method={kill_info.get('method')} killed={kill_info.get('killed')}"
        )

        # Wait for the shared Gateway to expire our dead client lease (20 s)
        # and finish its 10 s idle shutdown, strictly by passive status polls.
        deadline = time.monotonic() + wait_seconds
        status = self.status_passive()
        poll_started = time.monotonic()
        while status.get("running") and time.monotonic() < deadline:
            time.sleep(1.0)
            status = self.status_passive()
        record["idle_wait_seconds"] = round(time.monotonic() - poll_started, 2)
        record["status_after_idle_wait"] = {
            "running": status.get("running"),
            "session": status.get("session"),
            "orphaned_sessions": status.get("orphaned_sessions"),
        }
        logger.info(
            f"gateway cleanup: idle shutdown wait {record['idle_wait_seconds']}s "
            f"running={status.get('running')}"
        )

        needs_reconcile = (not release_ok) or bool(status.get("orphaned_sessions"))
        if status.get("running") and status.get("session"):
            sess = status["session"]
            orphaned_device_ids: list[str] = []
            for orphan in status.get("orphaned_sessions") or []:
                session = orphan.get("session") if isinstance(orphan, dict) else None
                if isinstance(session, dict) and session.get("session_id") == sess.get("session_id"):
                    orphaned_device_ids.extend(orphan.get("device_ids") or [])
            if release_ok and not orphaned_device_ids:
                needs_reconcile = False

        if status.get("running") and time.monotonic() >= deadline:
            # Last resort: only if our exact Gateway port belongs to our
            # recorded session, target that PID tree (never another project).
            pid = self.find_listening_pid()
            record["still_running_after_wait"] = True
            record["listening_pid_on_our_port"] = pid
            if pid and status.get("session"):
                sess = status["session"]
                if sess.get("url") == self.url and (
                    not self.session_id or sess.get("session_id") == self.session_id
                ):
                    try:
                        if os.name == "nt":
                            tk = subprocess.run(
                                ["taskkill", "/PID", str(pid), "/T", "/F"],
                                capture_output=True,
                                text=True,
                                encoding="utf-8",
                                errors="replace",
                                timeout=25,
                            )
                            record["steps"].append({
                                "step": "targeted_kill_our_gateway",
                                "pid": pid,
                                "url": self.url,
                                "session_id": self.session_id,
                                "exit_code": tk.returncode,
                                "output": excerpt((tk.stdout or "") + " " + (tk.stderr or ""), 300),
                            })
                    except (OSError, subprocess.TimeoutExpired) as error:
                        record["steps"].append({"step": "targeted_kill_our_gateway", "pid": pid, "error": str(error)})
                    time.sleep(1.0)
                    status = self.status_passive()
                    needs_reconcile = True
                else:
                    record["steps"].append({
                        "step": "targeted_kill_skipped_identity_mismatch",
                        "listening_pid": pid,
                        "expected_url": self.url,
                        "status_session": sess,
                    })

        if needs_reconcile:
            rec_device = target_device or DEFAULT_DEVICE_ID
            if target_device:
                rec_res = mosaico_json(
                    self.python_exe,
                    self.workspace,
                    self.env,
                    ["iris", "reconcile", "--device-id", rec_device, "--project", self.rel_project, "--json"],
                    timeout=35,
                )
                record["steps"].append({
                    "step": "reconcile_orphan_ownership",
                    "device_id": rec_device,
                    "ok": bool(rec_res["ok"]),
                    "exit_code": rec_res["exit_code"],
                    "elapsed_seconds": rec_res["elapsed_seconds"],
                    "json": rec_res.get("json"),
                    "stderr_tail": rec_res.get("stderr_tail"),
                })
                logger.info(
                    "gateway cleanup: reconcile "
                    + ("ok" if rec_res["ok"] else f"failed (exit={rec_res['exit_code']})")
                )
                # reconcile may have briefly started a shared CLI client;
                # wait for its idle shutdown so we leave no live Gateway.
                rec_deadline = time.monotonic() + 16.0
                status = self.status_passive()
                while status.get("running") and time.monotonic() < rec_deadline:
                    time.sleep(1.0)
                    status = self.status_passive()
            else:
                record["steps"].append({
                    "step": "reconcile_skipped_no_device_id",
                    "reason": "no device id available for reconcile",
                })

        final = self.status_passive()
        record["final_status"] = {
            "running": final.get("running"),
            "session": final.get("session"),
            "orphaned_sessions": final.get("orphaned_sessions"),
        }
        record["clean"] = (not final.get("running")) and not final.get("orphaned_sessions") and (
            release_ok or bool(record["steps"])
        )
        if not record["clean"]:
            logger.warn(
                "gateway cleanup: not clean: "
                + json.dumps(record["final_status"], ensure_ascii=False)
            )
        else:
            logger.ok("gateway cleanup: no live project gateway, no orphan ownership")
        _write_json(cleanup_log, record)
        return record


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Device gestures and screenshots
# ---------------------------------------------------------------------------


def gesture_payload(name: str, *, moves_count: int | None = None) -> dict[str, Any]:
    if name == "long_press":
        count = int(moves_count or 160)
        return {
            "begin": {"x": 5000, "y": 5000},
            "moves": [{"x": 5000, "y": 5000} for _ in range(count)],
            "end": {"x": 5000, "y": 5000},
        }
    return json.loads(json.dumps(GESTURE_DEFS[name]))


def gesture_payload_summary(gesture: dict[str, Any]) -> dict[str, Any]:
    moves = gesture.get("moves", [])
    summary = {"begin": gesture.get("begin"), "end": gesture.get("end"), "moves_count": len(moves)}
    if len(moves) <= 8:
        summary["moves"] = moves
    else:
        summary["moves_repeated_point"] = moves[0] if moves else None
    return summary


class DeviceDriver:
    def __init__(
        self,
        *,
        iris_python: Path,
        iris_script: Path,
        mosaico_python: str,
        workspace: Path,
        rel_project: str,
        env: dict[str, str],
        url: str,
        device_id: str,
        gesture_wait: float,
        logger: Logger,
        out_dir: Path,
        screenshot_method: str = "ctl",
    ) -> None:
        self.iris_python = iris_python
        self.iris_script = iris_script
        self.mosaico_python = mosaico_python
        self.workspace = workspace
        self.rel_project = rel_project
        self.env = env
        self.url = url
        self.device_id = device_id
        self.gesture_wait = gesture_wait
        self.logger = logger
        self.out_dir = out_dir
        self.screenshot_method = screenshot_method
        self.gesture_seq = 0
        self.device_meta: dict[str, Any] = {}

    def ctl_screenshot(self, target: Path) -> dict[str, Any]:
        cmd = [
            str(self.iris_python),
            "-X",
            "utf8",
            str(self.iris_script),
            "ctl",
            "--url",
            self.url,
            "--json",
            "screenshot",
            self.device_id,
            str(target),
        ]
        started = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(self.workspace),
                env=self.env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            rc, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
        except (OSError, subprocess.TimeoutExpired) as error:
            rc, stdout, stderr = -1, "", f"ctl screenshot failed: {error}"
        elapsed = round(time.monotonic() - started, 2)
        parsed = parse_json_output(stdout)
        ok = (
            rc == 0
            and isinstance(parsed, dict)
            and parsed.get("device_id") == self.device_id
            and bool(parsed.get("operation_id"))
            and isinstance(parsed.get("content_type"), str)
            and parsed["content_type"].startswith("image/png")
            and parsed.get("path") == str(target)
            and target.is_file()
            and target.stat().st_size > 0
            and parsed.get("bytes") == target.stat().st_size
        )
        return {
            "ok": ok,
            "exit_code": rc,
            "elapsed_seconds": elapsed,
            "parsed": parsed if isinstance(parsed, dict) else None,
            "stderr_tail": excerpt(stderr, 200),
            "stdout_tail": excerpt(stdout, 300),
        }

    def ensure_main_screen(self, logs_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Return to the MAIN screen before phase/provider alignment.

        v0.3 PULSE exits on tap and HUB exits on swipe up; MAIN is recognized
        by its lower non-black pixel ratio (~0.13) versus PULSE (~0.36) and
        HUB (~0.55).  Does not restart the device.
        """
        probe = (logs_dir / "screen_probe.png").resolve()
        gestures: list[dict[str, Any]] = []
        last: dict[str, Any] = {}
        for step in range(6):
            if probe.exists():
                probe.unlink()
            result = self.ctl_screenshot(probe)
            if not result["ok"]:
                probe.unlink(missing_ok=True)
                raise DeviceFlowError(
                    "startup screen probe screenshot failed: "
                    + str(result.get("stderr_tail") or result.get("stdout_tail"))
                )
            try:
                w, h, rgb = decode_png_rgb(probe)
                metrics = screen_metrics(rgb)
            except (OSError, PngDecodeError) as error:
                probe.unlink(missing_ok=True)
                raise DeviceFlowError(f"startup screen probe decode failed: {error}") from error
            probe.unlink(missing_ok=True)
            last = metrics
            if metrics["screen"] == "main":
                return (
                    {
                        "ok": True,
                        "method": "non-black ratio screen probe (main < 0.28 < pulse < 0.47 < hub)",
                        "probe": metrics,
                        "gestures_needed": len(gestures),
                    },
                    gestures,
                )
            if metrics["screen"] == "pulse":
                g = self.inject_gesture("tap", f"startup screen probe {step + 1}: PULSE -> MAIN")
            else:
                g = self.inject_gesture("swipe_up", f"startup screen probe {step + 1}: HUB -> MAIN")
            gestures.append(g)
        return (
            {
                "ok": False,
                "method": "non-black ratio screen probe (main < 0.28 < pulse < 0.47 < hub)",
                "probe": last,
                "gestures_needed": len(gestures),
                "reason": "could not confirm MAIN screen via probe; continuing on current screen",
            },
            gestures,
        )

    def raw_pointer(self, phase: int, x: int, y: int, sequence: int, *, reason: str,
                    deadline_ms: int = 3000) -> dict[str, Any]:
        """Send one raw pointer/v1 RPC sample via official ctl rpc-raw.

        Raw pointer payload: <BBhhHI phase, track, x, y, pressure, sequence.
        Running down (phase 0) and up (phase 2) as separate RPCs with a real
        wall-clock hold is required on firmware 0.3.0 for long press; the
        gesture input endpoint batches points within one frame.
        """
        payload = struct.pack("<BBhhHI", phase & 0xFF, 0, int(x), int(y), 0, int(sequence) & 0xFFFFFFFF)
        payload_b64 = base64.b64encode(payload).decode("ascii")
        cmd = [
            str(self.iris_python),
            "-X",
            "utf8",
            str(self.iris_script),
            "ctl",
            "--url",
            self.url,
            "--json",
            "rpc-raw",
            self.device_id,
            "0x1001",
            "1",
            "--payload-base64-stdin",
            "--deadline-ms",
            str(deadline_ms),
        ]
        started = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(self.workspace),
                env=self.env,
                input=payload_b64 + "\n",
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=max(30.0, deadline_ms / 1000.0 + 20.0),
            )
            rc, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
        except (OSError, subprocess.TimeoutExpired) as error:
            rc, stdout, stderr = -1, "", f"ctl rpc-raw failed: {error}"
        wall_ms = round((time.monotonic() - started) * 1000.0, 2)
        parsed = parse_json_output(stdout)
        operation = parsed.get("operation") if isinstance(parsed, dict) and isinstance(parsed.get("operation"), dict) else {}
        entry: dict[str, Any] = {
            "method": "raw_pointer_rpc",
            "reason": reason,
            "rpc_service_id": "0x1001",
            "rpc_method_id": 1,
            "deadline_ms": deadline_ms,
            "pointer": {
                "phase": phase & 0xFF,
                "track": 0,
                "x": int(x),
                "y": int(y),
                "sequence": int(sequence) & 0xFFFFFFFF,
                "payload_bytes": len(payload),
            },
            "exit_code": rc,
            "wall_ms": wall_ms,
            "operation_id": operation.get("operation_id"),
            "action": operation.get("action"),
            "status": operation.get("status"),
            "duration_ms": None,
            "response_bytes": parsed.get("response_bytes") if isinstance(parsed, dict) else None,
            "response_base64": parsed.get("payload_base64") if isinstance(parsed, dict) else None,
            "ok": False,
            "stderr_tail": excerpt(stderr, 300),
        }
        started_ns = operation.get("started_ns")
        finished_ns = operation.get("finished_ns")
        if isinstance(started_ns, int) and isinstance(finished_ns, int):
            entry["duration_ms"] = round((finished_ns - started_ns) / 1e6, 2)
        entry["ok"] = (
            rc == 0
            and isinstance(parsed, dict)
            and operation.get("status") == "succeeded"
            and operation.get("device_id") == self.device_id
            and bool(operation.get("operation_id"))
        )
        if not entry["ok"]:
            error = operation.get("error") or (parsed.get("error") if isinstance(parsed, dict) else None) or stderr or stdout
            entry["error"] = excerpt(str(error), 400)
            self.logger.fail(
                f"raw pointer phase={phase} ({reason}) failed: {entry['error']}"
            )
            raise DeviceFlowError(f"raw pointer phase={phase} failed: {entry['error']}")
        self.logger.info(
            f"raw pointer phase={phase} ({reason}) x={x} y={y} seq={entry['pointer']['sequence']}: "
            f"op={entry['operation_id']} wall_ms={entry['wall_ms']} "
            f"duration_ms={entry['duration_ms']} resp_bytes={entry['response_bytes']}"
        )
        return entry

    def ensure_normal_phase(self, logs_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Align the main screen to NORMAL using the signal-green accent probe.

        Works on the deterministic 7-phase tap cycle without restarting the
        device: probe screenshot -> if not NORMAL, tap (up to 7 times).
        Returns (info, gestures_applied).  If no phase matches the heuristic
        (e.g. future visual tokens), assumes current phase and records a warning.
        """
        probe = (logs_dir / "normalize_probe.png").resolve()
        taps: list[dict[str, Any]] = []
        last_green = None
        for step in range(8):
            if probe.exists():
                probe.unlink()
            result = self.ctl_screenshot(probe)
            if not result["ok"]:
                if probe.exists():
                    probe.unlink()
                raise DeviceFlowError(
                    "normalize probe screenshot failed: "
                    + str(result.get("stderr_tail") or result.get("stdout_tail"))
                )
            try:
                w, h, rgb = decode_png_rgb(probe)
                green = count_signal_green_pixels(rgb)
            except (OSError, PngDecodeError) as error:
                probe.unlink(missing_ok=True)
                raise DeviceFlowError(f"normalize probe decode failed: {error}") from error
            probe.unlink(missing_ok=True)
            last_green = green
            if green >= NORMAL_GREEN_PIXEL_THRESHOLD:
                return (
                    {
                        "ok": True,
                        "method": "signal-green accent probe (threshold pixels)",
                        "threshold": NORMAL_GREEN_PIXEL_THRESHOLD,
                        "taps_needed": len(taps),
                        "green_pixels_final": green,
                    },
                    taps,
                )
            if step >= 7:
                break
            g = self.inject_gesture("tap", f"normalize phase probe {step + 1}/7")
            taps.append(g)
        return (
            {
                "ok": False,
                "method": "signal-green accent probe (threshold pixels)",
                "threshold": NORMAL_GREEN_PIXEL_THRESHOLD,
                "taps_needed": len(taps),
                "green_pixels_final": last_green,
                "reason": "no NORMAL anchor within 7 taps; assuming current phase",
            },
            taps,
        )

    def fetch_device_metadata(self) -> dict[str, Any]:
        """Read live device identity/status once (with up to 2 read-only retries)."""
        cmd = [
            str(self.iris_python),
            "-X",
            "utf8",
            str(self.iris_script),
            "ctl",
            "--url",
            self.url,
            "--json",
            "status",
            self.device_id,
        ]
        last_error = ""
        for attempt in range(1, 4):
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=str(self.workspace),
                    env=self.env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=20,
                )
                rc, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
            except (OSError, subprocess.TimeoutExpired) as error:
                rc, stdout, stderr = -1, "", str(error)
            parsed = parse_json_output(stdout)
            if rc == 0 and isinstance(parsed, dict):
                device = parsed.get("device") if isinstance(parsed.get("device"), dict) else parsed
                boot_id = device.get("boot_id", parsed.get("boot_id"))
                if device.get("device_id") in (None, self.device_id) and boot_id is not None:
                    meta = {
                        "device_id": device.get("device_id", self.device_id),
                        "boot_id": boot_id,
                        "boot_id_text": device.get("boot_id_text", str(boot_id)),
                        "firmware_mode": device.get("firmware_mode"),
                        "app_version": device.get("app_version"),
                        "project_name": device.get("project_name"),
                        "firmware_sha256": device.get("firmware_sha256"),
                        "chip_target": device.get("chip_target"),
                        "layout_id": device.get("layout_id"),
                        "stale": device.get("stale"),
                        "state": device.get("state"),
                    }
                    self.device_meta = meta
                    return meta
            last_error = excerpt(stderr or stdout, 300)
            if attempt < 3:
                self.logger.warn(
                    f"ctl status attempt {attempt} failed (read-only retry): {last_error}"
                )
                time.sleep(1.0)
        raise DeviceFlowError(f"could not read device status via ctl: {last_error}")

    def inject_gesture(
        self,
        name: str,
        reason: str,
        *,
        gesture: dict[str, Any] | None = None,
        moves_count: int | None = None,
    ) -> dict[str, Any]:
        self.gesture_seq += 1
        payload = gesture if gesture is not None else gesture_payload(name, moves_count=moves_count)
        gesture_json = json.dumps(payload, separators=(",", ":"))
        cmd = [
            str(self.iris_python),
            "-X",
            "utf8",
            str(self.iris_script),
            "ctl",
            "--url",
            self.url,
            "--json",
            "input",
            self.device_id,
            "--gesture",
            gesture_json,
        ]
        started = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(self.workspace),
                env=self.env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=40,
            )
            rc, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
        except (OSError, subprocess.TimeoutExpired) as error:
            rc, stdout, stderr = -1, "", f"ctl input failed: {error}"
        wall_ms = round((time.monotonic() - started) * 1000.0, 2)
        parsed = parse_json_output(stdout)
        entry: dict[str, Any] = {
            "seq": self.gesture_seq,
            "name": name,
            "reason": reason,
            "gesture": gesture_payload_summary(payload),
            "exit_code": rc,
            "wall_ms": wall_ms,
            "ok": False,
            "operation_id": None,
            "status": None,
            "accepted": None,
            "points": None,
            "duration_ms": None,
            "stderr_tail": excerpt(stderr, 300),
        }
        if isinstance(parsed, dict):
            operation = parsed.get("operation") if isinstance(parsed.get("operation"), dict) else {}
            input_result = parsed.get("input") if isinstance(parsed.get("input"), dict) else {}
            entry["operation_id"] = operation.get("operation_id")
            entry["status"] = operation.get("status")
            entry["accepted"] = input_result.get("accepted")
            entry["points"] = input_result.get("points")
            entry["sequence_begin"] = input_result.get("sequence_begin")
            entry["sequence_end"] = input_result.get("sequence_end")
            created_ns = operation.get("created_ns")
            started_ns = operation.get("started_ns")
            finished_ns = operation.get("finished_ns")
            if isinstance(created_ns, int):
                entry["created_ns"] = created_ns
            if isinstance(started_ns, int) and isinstance(finished_ns, int):
                entry["started_ns"] = started_ns
                entry["finished_ns"] = finished_ns
                entry["duration_ms"] = round((finished_ns - started_ns) / 1e6, 2)
            entry["ok"] = (
                rc == 0
                and operation.get("status") == "succeeded"
                and input_result.get("accepted") is True
                and operation.get("device_id") == self.device_id
            )
            if not entry["ok"]:
                entry["error"] = Excerpt.error_of(parsed)
        else:
            entry["error"] = "ctl input returned no JSON object: " + excerpt(stdout, 300)
        if not entry["ok"]:
            self.logger.fail(
                f"gesture {name} (#{self.gesture_seq}) failed: "
                + str(entry.get("error") or entry.get("stderr_tail") or rc)
            )
            raise DeviceFlowError(f"gesture {name} failed: {entry.get('error') or entry.get('stderr_tail')}")
        self.logger.info(
            f"gesture #{self.gesture_seq} {name} ({reason}): op={entry['operation_id']} "
            f"duration_ms={entry['duration_ms']} points={entry['points']}"
        )
        time.sleep(self.gesture_wait)
        return entry

    def capture(
        self,
        *,
        provider: str,
        phase: str,
        out_name: str,
        gestures: list[dict[str, Any]],
        kind: str = "matrix",
    ) -> dict[str, Any]:
        target = (self.out_dir / out_name).resolve()
        if target.exists():
            target.unlink()
        attempts: list[dict[str, Any]] = []
        shot: dict[str, Any] | None = None
        last_error = ""
        for attempt in range(1, 4):  # initial + at most 2 read-only retries
            if self.screenshot_method == "ctl":
                res = self.ctl_screenshot(target)
                attempts.append({
                    "attempt": attempt,
                    "method": "ctl screenshot",
                    "ok": res["ok"],
                    "exit_code": res["exit_code"],
                    "elapsed_seconds": res["elapsed_seconds"],
                    "stderr_tail": res["stderr_tail"],
                })
                if res["ok"]:
                    shot = {"_method": "ctl", "_data": res["parsed"]}
                    break
                last_error = res["stderr_tail"] or res["stdout_tail"] or "ctl screenshot validation failed"
            else:
                res = mosaico_json(
                    self.mosaico_python,
                    self.workspace,
                    self.env,
                    [
                        "iris",
                        "screenshot",
                        str(target),
                        "--project",
                        self.rel_project,
                        "--device-id",
                        self.device_id,
                        "--json",
                    ],
                    timeout=90,
                )
                attempts.append({
                    "attempt": attempt,
                    "method": "mosaico.py iris screenshot",
                    "ok": res["ok"],
                    "exit_code": res["exit_code"],
                    "elapsed_seconds": res["elapsed_seconds"],
                    "stderr_tail": res.get("stderr_tail"),
                })
                data = res.get("json")
                if res["ok"] and isinstance(data, dict) and target.is_file() and target.stat().st_size > 0:
                    shot = {"_method": "mosaico", "_data": data}
                    break
                last_error = (
                    (res.get("stderr_tail") or res.get("stdout_tail") or "")
                    if not res["ok"]
                    else "screenshot returned ok without a usable file"
                )
            if attempt < 3:
                self.logger.warn(
                    f"screenshot {out_name} attempt {attempt} failed; retrying (read-only): "
                    + excerpt(last_error, 200)
                )
                time.sleep(1.5)
        if shot is None:
            self.logger.fail(f"screenshot {out_name} failed after retries: {excerpt(last_error, 300)}")
            raise DeviceFlowError(f"screenshot {out_name} failed: {excerpt(last_error, 300)}")

        method = shot["_method"]
        raw = shot["_data"]
        if method == "mosaico":
            capture = raw.get("capture") if isinstance(raw.get("capture"), dict) else {}
            device = raw.get("device") if isinstance(raw.get("device"), dict) else {}
            operation_id = capture.get("operation_id")
            device_id = raw.get("device_id", capture.get("device_id"))
            boot_id = raw.get("boot_id")
            firmware_mode = device.get("firmware_mode")
            app_version = device.get("app_version")
            project_name = device.get("project_name")
            firmware_sha256 = device.get("firmware_sha256")
            desc = capture.get("description") if isinstance(capture.get("description"), dict) else {}
            captured_boot = boot_id
        else:
            operation_id = raw.get("operation_id")
            device_id = raw.get("device_id")
            meta = self.device_meta
            boot_id = meta.get("boot_id")
            firmware_mode = meta.get("firmware_mode")
            app_version = meta.get("app_version")
            project_name = meta.get("project_name")
            firmware_sha256 = meta.get("firmware_sha256")
            desc = raw.get("description") if isinstance(raw.get("description"), dict) else {}
            captured_boot = meta.get("boot_id")
        dims = png_size(target)
        size = target.stat().st_size
        digest = sha256_file(target)
        if device_id != self.device_id or not operation_id:
            raise DeviceFlowError(
                f"screenshot {out_name} identity/operation evidence invalid: device_id={device_id} "
                f"operation_id={operation_id}"
            )
        entry = {
            "name": f"{provider}_{phase}" if kind == "matrix" else out_name.removesuffix(".png"),
            "kind": kind,
            "provider": provider,
            "phase": phase,
            "file": out_name,
            "width": dims[0] if dims else desc.get("width"),
            "height": dims[1] if dims else desc.get("height"),
            "size": size,
            "sha256": digest,
            "device_id": device_id,
            "boot_id": boot_id,
            "boot_id_at_capture": captured_boot,
            "firmware_mode": firmware_mode,
            "app_version": app_version,
            "project_name": project_name,
            "firmware_sha256": firmware_sha256,
            "operation_id": operation_id,
            "screenshot_method": "ctl screenshot" if method == "ctl" else "mosaico.py iris screenshot",
            "captured_at": iso_now(),
            "gesture_log": gestures,
            "screenshot_attempts": attempts,
        }
        self.logger.info(
            f"screenshot {out_name}: {entry['width']}x{entry['height']} {size}B sha256={digest[:12]} "
            f"op={operation_id} app={entry['app_version']} boot={entry['boot_id']} [{entry['screenshot_method']}]"
        )
        return entry


class Excerpt:
    @staticmethod
    def error_of(parsed: dict[str, Any]) -> str:
        operation = parsed.get("operation") if isinstance(parsed.get("operation"), dict) else {}
        error = operation.get("error")
        if error:
            return str(error)
        if parsed.get("error"):
            return str(parsed.get("error"))
        return "gesture was not accepted"


def run_device_matrix(
    args: argparse.Namespace,
    out: Path,
    workspace: Path,
    project: Path,
    rel_project: str,
    env: dict[str, str],
    python_exe: str,
    iris_python: Path,
    iris_script: Path,
    logger: Logger,
) -> dict[str, Any]:
    logs_dir = out / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "mode": "device",
        "status": "not-started",
        "skipped": False,
        "reason": None,
        "started_at": iso_now(),
        "device_id": args.device_id,
        "features_requested": args.features,
        "feature_detection": detect_v03_source(project),
        "matrix": [],
        "v03": None,
        "gesture_log": [],
        "raw_pointer_log": [],
        "final_restore_gestures": [],
        "failures": [],
        "cleanup": None,
    }

    gateway = GatewaySession(
        python_exe,
        workspace,
        rel_project,
        env,
        args.device_id,
        logs_dir,
        logger,
    )
    device_id: str | None = None
    release_owned = False
    try:
        preflight = gateway.preflight()
        result["preflight"] = preflight
        _write_json(logs_dir / "preflight_status.json", preflight)
        logger.info(
            f"preflight iris status: running={preflight.get('running')} "
            f"orphaned={bool(preflight.get('orphaned_sessions'))}"
        )
        if preflight.get("running"):
            result["status"] = "skipped-busy"
            result["skipped"] = True
            result["reason"] = (
                "another Project Gateway session is already running for this project; "
                "not taking over or killing it"
            )
            logger.warn(result["reason"])
            return result
        if preflight.get("orphaned_sessions"):
            logger.warn("preflight found orphaned ownership records from a stopped session")
            rec_device = args.device_id or DEFAULT_DEVICE_ID
            rec = mosaico_json(
                python_exe,
                workspace,
                env,
                ["iris", "reconcile", "--device-id", rec_device, "--project", rel_project, "--json"],
                timeout=35,
            )
            result["preflight_reconcile"] = {
                "ok": bool(rec["ok"]),
                "exit_code": rec["exit_code"],
                "json": rec.get("json"),
                "stderr_tail": rec.get("stderr_tail"),
            }
            logger.info("preflight reconcile " + ("ok" if rec["ok"] else "failed"))
            # Wait briefly for the short-lived reconcile client Gateway to exit.
            deadline = time.monotonic() + 14.0
            st = gateway.status_passive()
            while st.get("running") and time.monotonic() < deadline:
                time.sleep(1.0)
                st = gateway.status_passive()

        url, session_id = gateway.start(timeout=args.gateway_timeout)
        result["gateway_url"] = url
        result["gateway_session_id"] = session_id
        selected_id, skip_reason = gateway.wait_device(timeout=args.device_timeout)
        if not selected_id:
            result["status"] = "skipped-busy"
            result["skipped"] = True
            result["reason"] = skip_reason or "device was not acquired by our Gateway"
            logger.warn("device not acquired by our Gateway; skipping device baseline: " + result["reason"])
            return result
        device_id = selected_id
        result["device_id"] = device_id
        release_owned = True
        logger.ok(f"gateway owns device {device_id}")

        driver = DeviceDriver(
            iris_python=iris_python,
            iris_script=iris_script,
            mosaico_python=python_exe,
            workspace=workspace,
            rel_project=rel_project,
            env=env,
            url=url,
            device_id=device_id,
            gesture_wait=args.gesture_wait,
            logger=logger,
            out_dir=out,
            screenshot_method=args.screenshot_method,
        )
        device_meta = driver.fetch_device_metadata()
        result["device_info"] = device_meta
        logger.info(
            f"device metadata: boot_id={device_meta.get('boot_id')} "
            f"firmware_mode={device_meta.get('firmware_mode')} "
            f"app_version={device_meta.get('app_version')} "
            f"project={device_meta.get('project_name')}"
        )

        pending_gestures: list[dict[str, Any]] = []
        screen_norm, screen_gestures = driver.ensure_main_screen(logs_dir)
        result["screen_normalization"] = screen_norm
        for g in screen_gestures:
            result["gesture_log"].append(g)
            pending_gestures.append(g)
        if screen_norm.get("ok"):
            if screen_gestures:
                logger.ok(
                    f"startup screen normalized to MAIN with {len(screen_gestures)} gesture(s) "
                    f"(probe={screen_norm.get('probe')})"
                )
            else:
                logger.info(f"startup screen MAIN confirmed (probe={screen_norm.get('probe')})")
        else:
            logger.warn(str(screen_norm.get("reason")))

        normalization, normalize_taps = driver.ensure_normal_phase(logs_dir)
        result["normalization"] = normalization
        for g in normalize_taps:
            result["gesture_log"].append(g)
            pending_gestures.append(g)
        if normalization.get("ok"):
            if normalize_taps:
                logger.ok(
                    f"normalized phase to NORMAL with {len(normalize_taps)} tap(s) "
                    f"(green_pixels={normalization.get('green_pixels_final')})"
                )
            else:
                logger.info(
                    f"phase anchor NORMAL confirmed without gestures "
                    f"(green_pixels={normalization.get('green_pixels_final')})"
                )
        else:
            logger.warn(str(normalization.get("reason")))

        previous_provider_slug: str | None = None
        for p_index, (provider_label, provider_slug) in enumerate(PROVIDERS):
            if p_index > 0:
                g = driver.inject_gesture(
                    "swipe_right",
                    f"provider {previous_provider_slug} -> {provider_slug} (phase stays normal)",
                )
                result["gesture_log"].append(g)
                pending_gestures.append(g)
            entry = driver.capture(
                provider=provider_slug,
                phase="normal",
                out_name=f"device_{provider_slug}_normal.png",
                gestures=pending_gestures,
                kind="matrix",
            )
            result["matrix"].append(entry)
            pending_gestures = []
            previous_phase = "normal"
            for phase in PHASES[1:]:
                g = driver.inject_gesture(
                    "tap",
                    f"{provider_slug}: {previous_phase} -> {phase}",
                )
                result["gesture_log"].append(g)
                pending_gestures.append(g)
                entry = driver.capture(
                    provider=provider_slug,
                    phase=phase,
                    out_name=f"device_{provider_slug}_{phase}.png",
                    gestures=pending_gestures,
                    kind="matrix",
                )
                result["matrix"].append(entry)
                pending_gestures = []
                previous_phase = phase
            # 7th tap cycles OFFLINE -> NORMAL.
            g = driver.inject_gesture("tap", f"{provider_slug}: offline -> normal (cycle wrap)")
            result["gesture_log"].append(g)
            pending_gestures.append(g)
            previous_provider_slug = provider_slug

        # Restore provider CLAUDE / phase NORMAL (wrap OPENCODE -> CLAUDE).
        restore = driver.inject_gesture(
            "swipe_right",
            "restore provider opencode -> claude (phase stays normal)",
        )
        result["gesture_log"].append(restore)
        pending_gestures.append(restore)
        result["final_restore_gestures"] = pending_gestures
        logger.ok(
            f"device matrix captured {len(result['matrix'])} frames with {len(result['gesture_log'])} gestures"
        )

        # ---- v0.3 scenarios (expected-unsupported on 0.1.0) ----------------
        detection = result["feature_detection"]
        device_app_version = (
            device_meta.get("app_version")
            or (result["matrix"][0].get("app_version") if result["matrix"] else None)
        )
        version_tuple = parse_version_tuple(device_app_version)
        version_supported = version_tuple is not None and version_tuple >= (0, 3)
        v03: dict[str, Any] = {
            "requested": args.features,
            "source_supported": detection["supported"],
            "markers": detection["markers"],
            "device_app_version": device_app_version,
            "device_version_supported": version_supported,
            "force_v03": bool(args.force_v03),
            "status": "disabled",
            "reason": None,
            "scenarios": [],
            "screenshots": [],
        }
        v03_supported = detection["supported"] and (version_supported or args.force_v03)
        if args.features == "off":
            v03["status"] = "disabled"
            v03["reason"] = "--features off"
            logger.info("v0.3 scenarios disabled by --features off")
        elif not v03_supported:
            v03["status"] = "expected-unsupported"
            missing_bits = []
            if not detection["supported"]:
                missing_bits.append("PULSE/HUB runtime markers not found in app_game_runtime.c")
            if not version_supported:
                missing_bits.append(
                    f"device app_version={device_app_version} is pre-v0.3 (use --force-v03 to override)"
                )
            v03["reason"] = (
                "--features " + args.features + ": " + "; ".join(missing_bits)
                + "; long-press/swipe-down/countdown scenarios skipped (non-fatal)"
            )
            logger.info(v03["reason"])
        else:
            v03["status"] = "executed"
            logger.info(
                "v0.3 runtime markers and device app_version>=0.3 present; "
                "running HUB / raw-pointer long-press / countdown scenarios"
            )
            try:
                # 1) Swipe down on MAIN -> HUB.
                g = driver.inject_gesture("swipe_down", "main -> HUB (swipe down)")
                result["gesture_log"].append(g)
                hub_entry = driver.capture(
                    provider="claude",
                    phase="hub",
                    out_name="device_hub.png",
                    gestures=[g],
                    kind="v03",
                )
                v03["screenshots"].append(hub_entry)
                v03["scenarios"].append({
                    "name": "gesture_swipe_down",
                    "gesture_seq": g["seq"],
                    "operation_id": g["operation_id"],
                    "screenshot": hub_entry["file"],
                    "screenshot_sha256": hub_entry["sha256"],
                    "ok": True,
                })
                # Swipe up returns HUB -> MAIN.
                g = driver.inject_gesture("swipe_up", "HUB -> main")
                result["gesture_log"].append(g)
                v03["scenarios"].append({
                    "name": "hub_back",
                    "gesture_seq": g["seq"],
                    "operation_id": g["operation_id"],
                    "ok": True,
                })

                # 2) True long press on MAIN -> PULSE via raw pointer/v1 RPC hold.
                # The gesture endpoint batches pointer points within one frame
                # on 0.3.0 (and 160 same-point moves can trigger ESP_ERR_TIMEOUT);
                # a real wall-clock hold requires raw pointer RPCs.
                hold_seconds = max(0.0, float(args.long_press_hold))
                seq_down = int(time.monotonic_ns() & 0xFFFFFFFF)
                seq_up = (seq_down + 1) & 0xFFFFFFFF
                px, py = 239, 239
                t_down = time.monotonic()
                down = driver.raw_pointer(
                    0, px, py, seq_down, reason="long press down (MAIN -> PULSE)"
                )
                t_down_done = time.monotonic()
                try:
                    time.sleep(hold_seconds)
                    t_up = time.monotonic()
                    up = driver.raw_pointer(
                        2, px, py, seq_up, reason="long press up (MAIN -> PULSE)"
                    )
                    t_up_done = time.monotonic()
                except Exception:
                    # Best-effort safety release so the pointer cannot stay down.
                    try:
                        driver.raw_pointer(
                            2, px, py, (seq_up + 1) & 0xFFFFFFFF,
                            reason="safety pointer release after failed hold",
                        )
                    except Exception as safety_error:  # noqa: BLE001
                        logger.warn(f"safety pointer release failed: {safety_error}")
                    raise
                result["raw_pointer_log"].extend([down, up])
                gap_ms = round((t_up - t_down_done) * 1000.0, 2)
                total_wall_ms = round((t_up_done - t_down) * 1000.0, 2)
                logger.info(
                    f"raw long press hold: sleep={hold_seconds}s gap_after_down_ms={gap_ms} "
                    f"total_wall_ms={total_wall_ms} down_op={down['operation_id']} "
                    f"up_op={up['operation_id']}"
                )
                time.sleep(max(0.0, float(args.hold_settle)))
                raw_entry = {
                    "name": "raw_pointer_hold",
                    "reason": "long press MAIN -> PULSE via raw pointer RPC hold",
                    "method": "raw_pointer_rpc",
                    "operation_id": down["operation_id"],
                    "down_operation_id": down["operation_id"],
                    "up_operation_id": up["operation_id"],
                    "status": "succeeded" if (down["ok"] and up["ok"]) else "failed",
                    "ok": bool(down["ok"] and up["ok"]),
                    "duration_ms": total_wall_ms,
                    "hold_seconds_requested": hold_seconds,
                    "gap_after_down_ms": gap_ms,
                    "steps": [down, up],
                }
                pulse_entry = driver.capture(
                    provider="claude",
                    phase="pulse",
                    out_name="device_pulse.png",
                    gestures=[raw_entry],
                    kind="v03",
                )
                v03["screenshots"].append(pulse_entry)
                v03["raw_long_press"] = {
                    "ok": bool(down["ok"] and up["ok"]),
                    "method": "raw pointer/v1 RPC hold via ctl rpc-raw (service 0x1001 method 1)",
                    "x": px,
                    "y": py,
                    "sequences": [seq_down, seq_up],
                    "hold_seconds_requested": hold_seconds,
                    "gap_after_down_ms": gap_ms,
                    "total_wall_ms": total_wall_ms,
                    "steps": [down, up],
                    "screenshot": pulse_entry["file"],
                    "screenshot_sha256": pulse_entry["sha256"],
                }
                v03["scenarios"].append({
                    "name": "raw_pointer_long_press",
                    "method": "raw_pointer_rpc_hold",
                    "operation_id": down["operation_id"],
                    "down_operation_id": down["operation_id"],
                    "up_operation_id": up["operation_id"],
                    "duration_ms": down.get("duration_ms"),
                    "up_duration_ms": up.get("duration_ms"),
                    "down_wall_ms": down.get("wall_ms"),
                    "up_wall_ms": up.get("wall_ms"),
                    "hold_seconds_requested": hold_seconds,
                    "gap_after_down_ms": gap_ms,
                    "total_wall_ms": total_wall_ms,
                    "status": "succeeded",
                    "ok": True,
                    "screenshot": pulse_entry["file"],
                    "screenshot_sha256": pulse_entry["sha256"],
                })
                # Tap returns PULSE -> MAIN.
                g = driver.inject_gesture("tap", "PULSE -> main")
                result["gesture_log"].append(g)
                v03["scenarios"].append({
                    "name": "pulse_back",
                    "gesture_seq": g["seq"],
                    "operation_id": g["operation_id"],
                    "ok": True,
                })

                # 3) Countdown: two main-screen frames ~2.2s apart should differ.
                count_a = driver.capture(
                    provider="claude",
                    phase="normal",
                    out_name="device_countdown_t0.png",
                    gestures=[],
                    kind="v03",
                )
                v03["screenshots"].append(count_a)
                time.sleep(2.2)
                count_b = driver.capture(
                    provider="claude",
                    phase="normal",
                    out_name="device_countdown_t1.png",
                    gestures=[],
                    kind="v03",
                )
                v03["screenshots"].append(count_b)
                changed = count_a["sha256"] != count_b["sha256"]
                v03["countdown"] = {
                    "ok": changed,
                    "t0_file": count_a["file"],
                    "t1_file": count_b["file"],
                    "t0_sha256": count_a["sha256"],
                    "t1_sha256": count_b["sha256"],
                    "changed_after_2_2s": changed,
                    "elapsed_seconds_between": 2.2,
                }
                if changed:
                    logger.ok("countdown check: frames differ after 2.2s")
                else:
                    logger.warn("countdown check: frames are identical after 2.2s (no visible countdown?)")
            except DeviceFlowError as error:
                v03["status"] = "failed"
                v03["reason"] = str(error)
                result["failures"].append({"stage": "v03", "detail": str(error)})
                logger.fail(f"v0.3 scenario failed: {error}")
        result["v03"] = v03

        final_screen, final_screen_gestures = driver.ensure_main_screen(logs_dir)
        result["final_screen_normalization"] = final_screen
        for g in final_screen_gestures:
            result["gesture_log"].append(g)
            result["final_restore_gestures"].append(g)
        if final_screen_gestures:
            logger.warn(
                f"final screen alignment needed {len(final_screen_gestures)} gesture(s); restored MAIN"
            )

        final_norm, final_taps = driver.ensure_normal_phase(logs_dir)
        result["final_normalization"] = final_norm
        for g in final_taps:
            result["gesture_log"].append(g)
            result["final_restore_gestures"].append(g)
        if final_norm.get("ok") and final_taps:
            logger.warn(
                f"final phase alignment needed {len(final_taps)} extra tap(s); device restored to NORMAL"
            )

        try:
            final_meta = driver.fetch_device_metadata()
            result["device_info_final"] = final_meta
            if final_meta.get("boot_id") != device_meta.get("boot_id"):
                result["failures"].append({
                    "stage": "identity",
                    "detail": (
                        f"device boot_id changed during capture: "
                        f"{device_meta.get('boot_id')} -> {final_meta.get('boot_id')}"
                    ),
                })
        except DeviceFlowError as error:
            result["device_info_final_error"] = str(error)
            logger.warn(f"could not re-read device metadata after captures: {error}")

        if len(result["matrix"]) == 21:
            result["status"] = "completed"
        else:
            result["status"] = "incomplete"
            result["failures"].append({
                "stage": "matrix",
                "detail": f"expected 21 matrix captures, got {len(result['matrix'])}",
            })
    except DeviceFlowError as error:
        result["status"] = "failed"
        result["failures"].append({"stage": "device", "detail": str(error)})
        logger.fail(f"device flow failed: {error}")
    except Exception as error:  # noqa: BLE001 - keep cleanup in finally
        result["status"] = "failed"
        result["failures"].append({"stage": "device-unexpected", "detail": f"{type(error).__name__}: {error}"})
        logger.fail(f"unexpected device flow error: {type(error).__name__}: {error}")
    finally:
        result["cleanup"] = gateway.cleanup(
            device_id=device_id,
            release_owned=release_owned,
            wait_seconds=args.cleanup_wait,
            logger=logger,
        )
        result["finished_at"] = iso_now()
        _write_json(out / "device_matrix.json", result)
        _write_json(logs_dir / "cleanup.json", result["cleanup"])
    return result


# ---------------------------------------------------------------------------
# Host simulator
# ---------------------------------------------------------------------------


def scenario_events(name: str) -> tuple[list[dict[str, Any]], int]:
    if name == "tap":
        return [
            {"frame": 0, "type": "pointer", "track": 0, "x": 240, "y": 240, "pressed": True},
            {"frame": 1, "type": "pointer", "track": 0, "x": 241, "y": 240, "pressed": False},
        ], 8
    if name == "swipe_right":
        return [
            {"frame": 0, "type": "pointer", "track": 0, "x": 120, "y": 240, "pressed": True},
            {"frame": 1, "type": "pointer", "track": 0, "x": 240, "y": 240, "pressed": True},
            {"frame": 2, "type": "pointer", "track": 0, "x": 360, "y": 240, "pressed": True},
            {"frame": 3, "type": "pointer", "track": 0, "x": 360, "y": 241, "pressed": False},
        ], 8
    if name == "swipe_left":
        return [
            {"frame": 0, "type": "pointer", "track": 0, "x": 360, "y": 240, "pressed": True},
            {"frame": 1, "type": "pointer", "track": 0, "x": 240, "y": 240, "pressed": True},
            {"frame": 2, "type": "pointer", "track": 0, "x": 120, "y": 240, "pressed": True},
            {"frame": 3, "type": "pointer", "track": 0, "x": 119, "y": 241, "pressed": False},
        ], 8
    if name == "long_press":
        events = [{"frame": 0, "type": "pointer", "track": 0, "x": 240, "y": 240, "pressed": True}]
        for frame in range(1, 25):
            events.append({"frame": frame, "type": "pointer", "track": 0, "x": 240, "y": 240, "pressed": True})
        events.append({"frame": 25, "type": "pointer", "track": 0, "x": 240, "y": 240, "pressed": False})
        return events, 34
    if name == "swipe_down":
        return [
            {"frame": 0, "type": "pointer", "track": 0, "x": 240, "y": 120, "pressed": True},
            {"frame": 1, "type": "pointer", "track": 0, "x": 240, "y": 190, "pressed": True},
            {"frame": 2, "type": "pointer", "track": 0, "x": 240, "y": 260, "pressed": True},
            {"frame": 3, "type": "pointer", "track": 0, "x": 240, "y": 330, "pressed": True},
            {"frame": 4, "type": "pointer", "track": 0, "x": 240, "y": 380, "pressed": False},
        ], 8
    if name == "swipe_up":
        return [
            {"frame": 0, "type": "pointer", "track": 0, "x": 240, "y": 360, "pressed": True},
            {"frame": 1, "type": "pointer", "track": 0, "x": 240, "y": 300, "pressed": True},
            {"frame": 2, "type": "pointer", "track": 0, "x": 240, "y": 240, "pressed": True},
            {"frame": 3, "type": "pointer", "track": 0, "x": 240, "y": 180, "pressed": True},
            {"frame": 4, "type": "pointer", "track": 0, "x": 240, "y": 100, "pressed": False},
        ], 8
    raise ValueError(f"unknown replay scenario: {name}")


def parse_replay_names(raw: str | None) -> list[str]:
    if raw is None:
        return []
    if raw.strip().lower() in ("legacy", "all", "default", ""):
        base = ["tap", "swipe_right", "swipe_left"]
        return base if raw.strip().lower() == "legacy" else base + ["long_press", "swipe_down", "swipe_up"]
    names: list[str] = []
    for part in raw.split(","):
        name = part.strip()
        if name:
            if name == "legacy":
                names.extend(["tap", "swipe_right", "swipe_left"])
            elif name == "all":
                names.extend(["tap", "swipe_right", "swipe_left", "long_press", "swipe_down", "swipe_up"])
            else:
                names.append(name)
    # de-duplicate preserving order
    seen: set[str] = set()
    ordered: list[str] = []
    for name in names:
        if name not in seen:
            seen.add(name)
            ordered.append(name)
    return ordered


def run_sim_command(
    python_exe: str,
    workspace: Path,
    env: dict[str, str],
    rel_project: str,
    *,
    frames: int,
    state_path: Path,
    scenario_path: Path | None,
    log_path: Path,
    timeout: float = 300.0,
) -> dict[str, Any]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if state_path.exists():
        state_path.unlink()
    args = [
        "game", "sim",
        "--project", rel_project,
        "--headless",
        "--frames", str(frames),
        "--state-output", str(state_path),
    ]
    if scenario_path is not None:
        args += ["--scenario", str(scenario_path)]
    cmd = [python_exe, "-X", "utf8", "mosaico.py", *args]
    started = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(workspace),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        rc, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
    except subprocess.TimeoutExpired as error:
        out = error.stdout if isinstance(error.stdout, str) else (error.stdout or b"").decode("utf-8", "replace")
        err = error.stderr if isinstance(error.stderr, str) else (error.stderr or b"").decode("utf-8", "replace")
        rc, stdout, stderr = -1, out, err + f"\n[timeout after {timeout}s]"
    except OSError as error:
        rc, stdout, stderr = -1, "", f"failed to start: {error}"
    elapsed = round(time.monotonic() - started, 2)
    log_lines = [
        f"command: {cmd}",
        f"cwd: {workspace}",
        f"env: IDF_PATH={env.get('IDF_PATH')} IDF_TOOLS_PATH={env.get('IDF_TOOLS_PATH')} CC={env.get('CC')}",
        f"exit_code: {rc}",
        f"elapsed_seconds: {elapsed}",
        "--- stdout ---",
        stdout,
        "--- stderr ---",
        stderr,
    ]
    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    parsed = parse_json_output(stdout)
    if not isinstance(parsed, dict) and state_path.is_file():
        try:
            parsed = json.loads(read_text(state_path))
        except (OSError, ValueError):
            parsed = None
    if isinstance(parsed, dict) and not parsed.get("frames") and state_path.is_file():
        try:
            state_data = json.loads(read_text(state_path))
            if isinstance(state_data, dict):
                parsed = state_data
        except (OSError, ValueError):
            pass
    return {
        "command": cmd,
        "exit_code": rc,
        "elapsed_seconds": elapsed,
        "stdout": stdout,
        "stderr": stderr,
        "log": str(log_path),
        "log_tail": ((stderr or "") + "\n" + (stdout or "")).strip()[-600:],
        "parsed": parsed if isinstance(parsed, dict) else None,
    }


def _parse_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _parse_float(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def run_host_mode(args: argparse.Namespace, out: Path, workspace: Path, project: Path, rel_project: str, env: dict[str, str], python_exe: str, logger: Logger) -> dict[str, Any]:
    host_dir = out / "host"
    replays_dir = host_dir / "replays"
    host_dir.mkdir(parents=True, exist_ok=True)
    detection = detect_v03_source(project)
    result: dict[str, Any] = {
        "mode": "host",
        "started_at": iso_now(),
        "status": "not-started",
        "fatal": False,
        "feature_detection": detection,
        "frames": args.frames,
        "render_budget_ms": RENDER_BUDGET_MS,
        "legacy_render_reference_ms": LEGACY_RENDER_REFERENCE_MS,
        "main": None,
        "replays": [],
        "failures": [],
    }
    main_log = host_dir / "host_sim.log"
    state_path = host_dir / "host_sim_state.json"
    logger.info(
        f"host sim: frames={args.frames} project={rel_project} cc={env.get('CC')} cwd={workspace}"
    )
    run = run_sim_command(
        python_exe,
        workspace,
        env,
        rel_project,
        frames=args.frames,
        state_path=state_path,
        scenario_path=None,
        log_path=main_log,
        timeout=args.host_timeout,
    )
    parsed = run["parsed"]
    frame_out = host_dir / "host_sim_frame.png"
    frame_info: dict[str, Any] | None = None
    if isinstance(parsed, dict):
        frame_value = parsed.get("frame")
        if isinstance(frame_value, str) and frame_value:
            src = Path(frame_value)
            if not src.is_absolute():
                src = workspace / src
            if src.is_file():
                shutil.copy2(src, frame_out)
                dims = png_size(frame_out)
                frame_info = {
                    "file": str(frame_out),
                    "width": dims[0] if dims else None,
                    "height": dims[1] if dims else None,
                    "bytes": frame_out.stat().st_size,
                    "sha256": sha256_file(frame_out),
                }
    width = _parse_int(parsed.get("width")) if isinstance(parsed, dict) else None
    height = _parse_int(parsed.get("height")) if isinstance(parsed, dict) else None
    frames = _parse_int(parsed.get("frames")) if isinstance(parsed, dict) else None
    render_ms = _parse_float(parsed.get("host_render_ms")) if isinstance(parsed, dict) else None
    render_mean_ms = _parse_float(parsed.get("host_render_mean_ms")) if isinstance(parsed, dict) else None
    encode_ms = _parse_float(parsed.get("host_encode_ms")) if isinstance(parsed, dict) else None
    state_hash = parsed.get("state_hash") if isinstance(parsed, dict) else None
    ok = (
        run["exit_code"] == 0
        and isinstance(parsed, dict)
        and width == 480
        and height == 480
        and frames == args.frames
        and frame_info is not None
        and frame_info.get("width") == 480
        and frame_info.get("height") == 480
    )
    failure: str | None = None
    if not ok:
        if run["exit_code"] != 0:
            failure = f"host sim exited {run['exit_code']}: {excerpt(run['log_tail'], 500)}"
        else:
            missing = []
            if not isinstance(parsed, dict):
                missing.append("no JSON result")
            if width != 480 or height != 480:
                missing.append(f"surface {width}x{height}")
            if frames != args.frames:
                missing.append(f"frames={frames} (expected {args.frames})")
            if frame_info is None:
                missing.append("frame PNG missing")
            failure = "host sim validation failed: " + ", ".join(missing or ["unknown"])
    budget_ok = render_ms is not None and render_ms <= RENDER_BUDGET_MS
    result["main"] = {
        "ok": ok,
        "status": "pass" if ok else "fail",
        "exit_code": run["exit_code"],
        "elapsed_seconds": run["elapsed_seconds"],
        "command": run["command"],
        "log": run["log"],
        "state_output": str(state_path) if state_path.is_file() else None,
        "width": width,
        "height": height,
        "frames": frames,
        "tick": _parse_int(parsed.get("tick")) if isinstance(parsed, dict) else None,
        "tick_hz": _parse_int(parsed.get("tick_hz")) if isinstance(parsed, dict) else None,
        "host_render_ms": render_ms,
        "host_render_mean_ms": render_mean_ms,
        "host_encode_ms": encode_ms,
        "state_hash": state_hash,
        "game_id": parsed.get("game_id") if isinstance(parsed, dict) else None,
        "render_budget_ms": RENDER_BUDGET_MS,
        "render_budget_ok": budget_ok,
        "vs_legacy_0_6ms_ratio": round(render_ms / LEGACY_RENDER_REFERENCE_MS, 3)
        if render_ms is not None else None,
        "frame": frame_info,
        "failure": failure,
    }
    if ok:
        logger.ok(
            f"host sim PASS: {width}x{height} frames={frames} render_ms={render_ms} "
            f"encode_ms={encode_ms} state_hash={state_hash} budget_ok={budget_ok}"
        )
        if not budget_ok:
            logger.warn(
                f"host_render_ms={render_ms} exceeds {RENDER_BUDGET_MS}ms budget (recorded, not fatal)"
            )
    else:
        result["failures"].append({"stage": "host-main", "fatal": False, "detail": failure})
        logger.fail(f"host sim failed (recorded, non-fatal): {failure}")

    replay_names = parse_replay_names(args.replay)
    replays_dir.mkdir(parents=True, exist_ok=True)
    for name in replay_names:
        try:
            events, frames_needed = scenario_events(name)
        except ValueError as error:
            result["replays"].append({
                "scenario": name,
                "status": "fail",
                "ok": False,
                "failure": str(error),
            })
            result["failures"].append({"stage": f"replay-{name}", "fatal": False, "detail": str(error)})
            logger.warn(f"replay {name}: {error}")
            continue
        is_v03 = name in ("long_press", "swipe_down", "swipe_up")
        if is_v03 and (args.features == "off" or (args.features == "v03" and not detection["supported"]) or (args.features == "auto" and not detection["supported"])):
            entry = {
                "scenario": name,
                "status": "expected-unsupported",
                "ok": None,
                "skipped": True,
                "reason": "v0.3 PULSE/HUB runtime markers not present in source; replay skipped (non-fatal)",
            }
            result["replays"].append(entry)
            logger.info(f"replay {name}: expected-unsupported (v0.3 markers absent)")
            continue
        scenario_path = replays_dir / f"replay_{name}.json"
        scenario_path.write_text(
            json.dumps({"events": events}, indent=2) + "\n", encoding="utf-8"
        )
        state_path = replays_dir / f"replay_{name}_state.json"
        log_path = replays_dir / f"replay_{name}.log"
        frame_path = replays_dir / f"replay_{name}_frame.png"
        run = run_sim_command(
            python_exe,
            workspace,
            env,
            rel_project,
            frames=frames_needed,
            state_path=state_path,
            scenario_path=scenario_path,
            log_path=log_path,
            timeout=args.host_timeout,
        )
        parsed = run["parsed"]
        frame_info = None
        if isinstance(parsed, dict):
            frame_value = parsed.get("frame")
            if isinstance(frame_value, str) and frame_value:
                src = Path(frame_value)
                if not src.is_absolute():
                    src = workspace / src
                if src.is_file():
                    shutil.copy2(src, frame_path)
                    dims = png_size(frame_path)
                    frame_info = {
                        "file": str(frame_path),
                        "width": dims[0] if dims else None,
                        "height": dims[1] if dims else None,
                        "bytes": frame_path.stat().st_size,
                        "sha256": sha256_file(frame_path),
                    }
        ok = (
            run["exit_code"] == 0
            and isinstance(parsed, dict)
            and frame_info is not None
            and frame_info.get("width") == 480
            and frame_info.get("height") == 480
        )
        failure = None if ok else f"exit={run['exit_code']} frame={bool(frame_info)} tail={excerpt(run['log_tail'], 350)}"
        entry = {
            "scenario": name,
            "status": "pass" if ok else "fail",
            "ok": ok,
            "exit_code": run["exit_code"],
            "elapsed_seconds": run["elapsed_seconds"],
            "frames": frames_needed,
            "scenario_file": str(scenario_path),
            "state_output": str(state_path) if state_path.is_file() else None,
            "log": str(log_path),
            "width": _parse_int(parsed.get("width")) if isinstance(parsed, dict) else None,
            "height": _parse_int(parsed.get("height")) if isinstance(parsed, dict) else None,
            "tick": _parse_int(parsed.get("tick")) if isinstance(parsed, dict) else None,
            "host_render_ms": _parse_float(parsed.get("host_render_ms")) if isinstance(parsed, dict) else None,
            "host_encode_ms": _parse_float(parsed.get("host_encode_ms")) if isinstance(parsed, dict) else None,
            "state_hash": parsed.get("state_hash") if isinstance(parsed, dict) else None,
            "frame": frame_info,
            "failure": failure,
        }
        result["replays"].append(entry)
        if ok:
            logger.ok(
                f"replay {name} PASS: state_hash={entry['state_hash']} frame_sha={frame_info['sha256'][:12]}"
            )
        else:
            result["failures"].append({"stage": f"replay-{name}", "fatal": False, "detail": failure})
            logger.fail(f"replay {name} failed (recorded, non-fatal): {failure}")

    main_ok = result["main"]["ok"]
    result["status"] = "pass" if main_ok and not any(r.get("status") == "fail" for r in result["replays"]) else "fail"
    result["finished_at"] = iso_now()
    _write_json(host_dir / "host_results.json", result)
    return result


# ---------------------------------------------------------------------------
# PNG decoding + image analysis (stdlib only)
# ---------------------------------------------------------------------------


class PngDecodeError(ValueError):
    pass


def decode_png_rgb(path: Path) -> tuple[int, int, bytes]:
    data = path.read_bytes()
    if len(data) < 33 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise PngDecodeError("not a PNG file")
    pos = 8
    width = height = bit_depth = color_type = interlace = 0
    idat: list[bytes] = []
    palette: bytes | None = None
    seen_ihdr = False
    while pos + 8 <= len(data):
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        pos += 8
        chunk = data[pos:pos + length]
        pos += length + 4
        if ctype == b"IHDR":
            if len(chunk) < 13:
                raise PngDecodeError("truncated IHDR")
            width, height, bit_depth, color_type, comp, flt, interlace = struct.unpack(">IIBBBBB", chunk[:13])
            seen_ihdr = True
        elif ctype == b"PLTE":
            palette = chunk
        elif ctype == b"IDAT":
            idat.append(chunk)
        elif ctype == b"IEND":
            break
    if not seen_ihdr or width <= 0 or height <= 0:
        raise PngDecodeError("missing IHDR")
    if bit_depth != 8 or interlace != 0:
        raise PngDecodeError(f"unsupported PNG bit_depth={bit_depth} interlace={interlace}")
    if color_type not in (0, 2, 3, 4, 6):
        raise PngDecodeError(f"unsupported PNG color_type={color_type}")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
    if not idat:
        raise PngDecodeError("missing IDAT")
    try:
        raw = zlib.decompress(b"".join(idat))
    except zlib.error as error:
        raise PngDecodeError(f"invalid zlib stream: {error}") from error
    stride = width * channels
    if len(raw) < (stride + 1) * height:
        raise PngDecodeError("truncated pixel data")
    out = bytearray(width * height * 3)
    prev = bytearray(stride)
    offset = 0
    out_offset = 0
    for _y in range(height):
        filter_type = raw[offset]
        offset += 1
        line = bytearray(raw[offset:offset + stride])
        offset += stride
        if filter_type == 1:
            for x in range(channels, stride):
                line[x] = (line[x] + line[x - channels]) & 0xFF
        elif filter_type == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif filter_type == 3:
            for x in range(stride):
                a = line[x - channels] if x >= channels else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 0xFF
        elif filter_type == 4:
            for x in range(stride):
                a = line[x - channels] if x >= channels else 0
                b = prev[x]
                c = prev[x - channels] if x >= channels else 0
                p = a + b - c
                pa = abs(p - a)
                pb = abs(p - b)
                pc = abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 0xFF
        elif filter_type != 0:
            raise PngDecodeError(f"unsupported PNG filter {filter_type}")
        prev = line
        if color_type == 2:
            out[out_offset:out_offset + stride] = line
            out_offset += stride
        elif color_type == 6:
            row = bytearray(width * 3)
            row[0::3] = line[0::4]
            row[1::3] = line[1::4]
            row[2::3] = line[2::4]
            out[out_offset:out_offset + width * 3] = row
            out_offset += width * 3
        elif color_type == 0:
            for x in range(width):
                v = line[x]
                idx = out_offset + x * 3
                out[idx] = out[idx + 1] = out[idx + 2] = v
            out_offset += width * 3
        elif color_type == 4:
            for x in range(width):
                v = line[x * 2]
                idx = out_offset + x * 3
                out[idx] = out[idx + 1] = out[idx + 2] = v
            out_offset += width * 3
        elif color_type == 3:
            if palette is None:
                raise PngDecodeError("indexed PNG missing PLTE")
            for x in range(width):
                idx = line[x] * 3
                if idx + 2 >= len(palette):
                    raise PngDecodeError("palette index out of range")
                o = out_offset + x * 3
                out[o] = palette[idx]
                out[o + 1] = palette[idx + 1]
                out[o + 2] = palette[idx + 2]
            out_offset += width * 3
    return width, height, bytes(out)


def analyze_rgb(width: int, height: int, rgb: bytes) -> dict[str, Any]:
    n = width * height
    unique_colors: set[int] = set()
    nonblack = 0
    lum_sum = 0
    # Fast slices via memoryview/zip.
    r_ch = rgb[0::3]
    g_ch = rgb[1::3]
    b_ch = rgb[2::3]
    for r, g, b in zip(r_ch, g_ch, b_ch):
        unique_colors.add((r << 16) | (g << 8) | b)
        if r > 8 or g > 8 or b > 8:
            nonblack += 1
        lum_sum += (r * 299 + g * 587 + b * 114) // 1000
    lum = [(r * 299 + g * 587 + b * 114) // 1000 for r, g, b in zip(r_ch, g_ch, b_ch)]
    hist_counts = [0, 0, 0, 0, 0, 0]  # 1-7, 8-15, 16-31, 32-63, 64-127, 128-255
    edge_count = 0
    edge_sum = 0

    def bucket(d: int) -> int:
        if d <= 7:
            return 0
        if d <= 15:
            return 1
        if d <= 31:
            return 2
        if d <= 63:
            return 3
        if d <= 127:
            return 4
        return 5

    for y in range(height):
        row = lum[y * width:(y + 1) * width]
        for a, b in zip(row, row[1:]):
            d = a - b
            if d < 0:
                d = -d
            if d:
                hist_counts[bucket(d)] += 1
                edge_count += 1
                edge_sum += d
    # vertical pairs
    for a, b in zip(lum, lum[width:]):
        d = a - b
        if d < 0:
            d = -d
        if d:
            hist_counts[bucket(d)] += 1
            edge_count += 1
            edge_sum += d
    total_pairs = 2 * width * height - width - height
    smooth = hist_counts[0]
    strong = sum(hist_counts[3:])
    return {
        "width": width,
        "height": height,
        "valid_square_480": width == 480 and height == 480,
        "nonblack_pixels": nonblack,
        "nonblack_ratio": round(nonblack / n, 6) if n else 0.0,
        "mean_luminance": round(lum_sum / n, 3) if n else 0.0,
        "unique_colors": len(unique_colors),
        "edge": {
            "adjacent_pairs": total_pairs,
            "edge_pairs": edge_count,
            "mean_diff_all_pairs": round(edge_sum / total_pairs, 4) if total_pairs else 0.0,
            "mean_diff_edge_pairs": round(edge_sum / edge_count, 3) if edge_count else 0.0,
            "smooth_1_7_pairs": hist_counts[0],
            "smooth_ratio_le7": round(smooth / edge_count, 6) if edge_count else 0.0,
            "strong_ge32_pairs": strong,
            "strong_ratio_ge32": round(strong / edge_count, 6) if edge_count else 0.0,
            "diff_histogram": {
                "1-7": hist_counts[0],
                "8-15": hist_counts[1],
                "16-31": hist_counts[2],
                "32-63": hist_counts[3],
                "64-127": hist_counts[4],
                "128-255": hist_counts[5],
            },
        },
    }


def compare_rgb(width: int, height: int, rgb: bytes, ref_rgb: bytes) -> dict[str, Any]:
    if len(rgb) != len(ref_rgb):
        return {"same_size": False}
    total_bytes = len(rgb)
    changed_channels = 0
    strong_channels = 0
    sum_abs = 0
    max_abs = 0
    changed_pixels = 0
    strong_pixels = 0
    # Iterate per pixel to report pixel ratios; 480*480*3 comparisons.
    for i in range(0, total_bytes, 3):
        dr = rgb[i] - ref_rgb[i]
        dg = rgb[i + 1] - ref_rgb[i + 1]
        db = rgb[i + 2] - ref_rgb[i + 2]
        if dr < 0:
            dr = -dr
        if dg < 0:
            dg = -dg
        if db < 0:
            db = -db
        m = dr if dr >= dg else dg
        if db > m:
            m = db
        if m:
            changed_pixels += 1
            if m > 8:
                strong_pixels += 1
        sum_abs += dr + dg + db
        if m > max_abs:
            max_abs = m
        if dr:
            changed_channels += 1
        if dg:
            changed_channels += 1
        if db:
            changed_channels += 1
        if dr > 8:
            strong_channels += 1
        if dg > 8:
            strong_channels += 1
        if db > 8:
            strong_channels += 1
    n = width * height
    return {
        "same_size": True,
        "changed_pixels": changed_pixels,
        "changed_pixel_ratio": round(changed_pixels / n, 6) if n else 0.0,
        "strong_changed_pixels_gt8": strong_pixels,
        "strong_changed_pixel_ratio_gt8": round(strong_pixels / n, 6) if n else 0.0,
        "changed_channel_ratio": round(changed_channels / total_bytes, 6) if total_bytes else 0.0,
        "strong_channel_ratio_gt8": round(strong_channels / total_bytes, 6) if total_bytes else 0.0,
        "mean_abs_channel_diff": round(sum_abs / total_bytes, 4) if total_bytes else 0.0,
        "max_channel_diff": max_abs,
    }


def classify_image(rel_path: str) -> str:
    lower = rel_path.lower()
    name = Path(rel_path).name.lower()
    if name.startswith("device_") or lower.startswith("v03"):
        return "device"
    if lower.startswith("host/") or name.startswith("host_") or name.startswith("replay_"):
        return "host"
    return "other"


def run_analysis(out: Path, reference_image: Path | None, logger: Logger) -> dict[str, Any]:
    pngs = sorted(
        p for p in out.rglob("*.png")
        if p.is_file() and "logs" not in p.relative_to(out).parts
    )
    reference_info: dict[str, Any] | None = None
    ref_pixels: bytes | None = None
    ref_size: tuple[int, int] | None = None
    if reference_image and reference_image.is_file():
        try:
            rw, rh, ref_pixels = decode_png_rgb(reference_image)
            ref_size = (rw, rh)
            reference_info = {
                "file": str(reference_image),
                "width": rw,
                "height": rh,
                "bytes": reference_image.stat().st_size,
                "sha256": sha256_file(reference_image),
            }
        except (OSError, PngDecodeError) as error:
            reference_info = {"file": str(reference_image), "error": str(error)}
            ref_pixels = None
    images: list[dict[str, Any]] = []
    for path in pngs:
        rel = path.relative_to(out).as_posix()
        item: dict[str, Any] = {
            "file": rel,
            "category": classify_image(rel),
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        try:
            w, h, rgb = decode_png_rgb(path)
            item.update(analyze_rgb(w, h, rgb))
            if ref_pixels is not None and ref_size == (w, h):
                item["baseline_diff"] = {
                    "reference": str(reference_image),
                    "reference_sha256": reference_info.get("sha256") if reference_info else None,
                    "sha_equal": item["sha256"] == (reference_info.get("sha256") if reference_info else None),
                    **compare_rgb(w, h, rgb, ref_pixels),
                }
            else:
                item["baseline_diff"] = None
        except (OSError, PngDecodeError) as error:
            item["error"] = str(error)
        images.append(item)
    analysis = {
        "schema": "token-dial-image-analysis/v1",
        "generated_at": iso_now(),
        "out": str(out),
        "reference_image": reference_info,
        "metric_notes": {
            "nonblack_ratio": "pixels with any channel > 8, divided by width*height",
            "unique_colors": "distinct 24-bit RGB values",
            "edge": "adjacent-pixel luminance differences (horizontal + vertical); "
                    "smooth_ratio_le7 = share of nonzero edge diffs 1..7; "
                    "strong_ratio_ge32 = share >= 32",
            "baseline_diff": "per-pixel/channel difference against the legacy device-current-review.png",
        },
        "images": images,
    }
    _write_json(out / "analysis.json", analysis)
    warnings = []
    for item in images:
        if item.get("error"):
            warnings.append(f"{item['file']}: {item['error']}")
            logger.warn(f"analysis {item['file']}: {item['error']}")
            continue
        if not item.get("valid_square_480"):
            warnings.append(f"{item['file']}: {item.get('width')}x{item.get('height')}")
        logger.info(
            f"analysis {item['file']}: {item.get('width')}x{item.get('height')} "
            f"nonblack={item.get('nonblack_ratio', 0):.3f} colors={item.get('unique_colors')} "
            f"smooth={item.get('edge', {}).get('smooth_ratio_le7', 0):.3f} "
            f"diff={item.get('baseline_diff', {}).get('changed_pixel_ratio', 0) if item.get('baseline_diff') else 0:.3f}"
        )
    analysis["warnings"] = warnings
    _write_json(out / "analysis.json", analysis)
    (out / "summary.md").write_text(build_summary_md(analysis), encoding="utf-8")
    return analysis


def build_summary_md(analysis: dict[str, Any]) -> str:
    lines = [
        "# Token Dial v0.3 QA 图像分析摘要",
        "",
        f"- 生成时间：{analysis['generated_at']}",
        f"- 输出目录：`{analysis['out']}`",
        f"- 参考旧基线：`{analysis.get('reference_image', {}).get('file') if analysis.get('reference_image') else '无'}`",
        f"- 分析图像数：{len(analysis['images'])}",
        "",
        "## 指标说明",
        "",
        "- `nonblack%`：任一通道 > 8 的像素占比。",
        "- `colors`：24-bit RGB 唯一颜色数。",
        "- `edge mean`：相邻像素亮度差（水平+垂直）非零边的平均差。",
        "- `smooth<=7%`：非零边中差值 1..7 的占比（抗锯齿边缘会提高该值）。",
        "- `strong>=32%`：非零边中差值 >= 32 的占比（硬边/位图锯齿通常偏高）。",
        "- `old diff%`：与旧 `device-current-review.png` 相比，最大通道差 > 8 的像素占比。",
        "",
        "## 设备截图",
        "",
    ]
    device = [i for i in analysis["images"] if i.get("category") == "device"]
    host = [i for i in analysis["images"] if i.get("category") == "host"]
    other = [i for i in analysis["images"] if i.get("category") not in ("device", "host")]

    def table(items: list[dict[str, Any]]) -> list[str]:
        out = [
            "| 文件 | 尺寸 | 非黑% | 颜色数 | edge mean | smooth≤7% | strong≥32% | old diff% | SHA-256 |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ]
        for item in items:
            if item.get("error"):
                out.append(f"| `{item['file']}` | — | — | — | — | — | — | — | ERROR: {item['error']} |")
                continue
            diff = item.get("baseline_diff") or {}
            edge = item.get("edge") or {}
            out.append(
                f"| `{item['file']}` | {item.get('width')}×{item.get('height')} | "
                f"{item.get('nonblack_ratio', 0) * 100:.2f} | {item.get('unique_colors', 0)} | "
                f"{edge.get('mean_diff_edge_pairs', 0):.2f} | "
                f"{edge.get('smooth_ratio_le7', 0) * 100:.2f} | "
                f"{edge.get('strong_ratio_ge32', 0) * 100:.2f} | "
                f"{diff.get('strong_changed_pixel_ratio_gt8', 0) * 100:.2f} | "
                f"`{item.get('sha256', '')[:12]}` |"
            )
        return out

    if device:
        lines += table(device)
    else:
        lines.append("- 无。")
    lines += ["", "## Host 仿真帧", ""]
    if host:
        lines += table(host)
    else:
        lines.append("- 无。")
    if other:
        lines += ["", "## 其他图像", ""] + table(other)
    warnings = analysis.get("warnings") or []
    lines += ["", "## 警告", ""]
    if warnings:
        lines += [f"- {w}" for w in warnings]
    else:
        lines.append("- 无。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Token Dial v0.3 QA harness: device matrix, host sim and image analysis.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  python tools/qa_v03.py --device --host --tag baseline\n"
               "  python tools/qa_v03.py --device --features v03 --tag v03\n"
               "  python tools/qa_v03.py --host --replay all --tag host-check\n"
               "  python tools/qa_v03.py --analyze --out evidence/firmware/v0.3/baseline\n",
    )
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--out", type=Path, default=None, help="output evidence directory")
    target.add_argument("--tag", default=None, help="output under evidence/firmware/v0.3/<tag>")
    parser.add_argument("--device", action="store_true", help="run device screenshot matrix (default if no mode flags)")
    parser.add_argument("--host", action="store_true", help="run host simulator (default if no mode flags)")
    parser.add_argument("--analyze", action="store_true", help="analyze PNGs in --out/--tag and write analysis.json + summary.md")
    parser.add_argument("--skip-device", action="store_true", help="skip device operations even if --device is implied/passed")
    parser.add_argument("--features", choices=["auto", "v03", "off"], default="auto",
                        help="v0.3 feature handling: auto detect source markers, v03 request/verify or skip expected-unsupported (default auto)")
    parser.add_argument("--force-v03", action="store_true",
                        help="run v0.3 device scenarios even when device app_version < 0.3.0 (source markers still required)")
    parser.add_argument("--device-id", default=None,
                        help=f"device id (default auto; known board: {DEFAULT_DEVICE_ID})")
    parser.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE, help="agent_vane_ws workspace dir")
    parser.add_argument("--project", default=DEFAULT_PROJECT_REL, help="project path relative to workspace (or absolute)")
    parser.add_argument("--iris-python", type=Path, default=None, help="ESP-Iris host venv python")
    parser.add_argument("--iris-script", type=Path, default=None, help="esp_iris.py tool path")
    parser.add_argument("--reference-image", type=Path, default=DEFAULT_REFERENCE_IMAGE,
                        help="legacy baseline PNG for analysis diff")
    parser.add_argument("--frames", type=int, default=120, help="host sim frames (default 120)")
    parser.add_argument("--replay", nargs="?", const="legacy", default=None,
                        help="host replay scenarios: legacy, all, or comma list "
                             "(tap,swipe_right,swipe_left,long_press,swipe_down,swipe_up)")
    parser.add_argument("--screenshot-method", choices=["ctl", "mosaico"], default="ctl",
                        help="device frame capture path: same-gateway ctl screenshot (fast, default) or mosaico.py iris screenshot")
    parser.add_argument("--gesture-wait", type=float, default=1.2, help="seconds to wait after each device gesture (default 1.2)")
    parser.add_argument("--gateway-timeout", type=float, default=45.0, help="seconds to wait for project Gateway URL")
    parser.add_argument("--device-timeout", type=float, default=25.0, help="seconds to wait for device acquisition")
    parser.add_argument("--cleanup-wait", type=float, default=42.0, help="seconds to wait for gateway idle shutdown")
    parser.add_argument("--host-timeout", type=float, default=300.0, help="seconds per host sim invocation")
    parser.add_argument("--long-press-hold", type=float, default=0.95,
                        help="wall-clock hold seconds between raw pointer down/up for device v0.3 long press (default 0.95)")
    parser.add_argument("--hold-settle", type=float, default=0.7,
                        help="seconds to wait after raw pointer up before PULSE screenshot (default 0.7)")
    parser.add_argument("--long-press-moves", type=int, default=160,
                        help="legacy gesture-replay long press moves count (not used for device; host replay uses frame holds)")
    parser.add_argument("--long-press-max-moves", type=int, default=640,
                        help="legacy option retained for compatibility (unused on device)")
    parser.add_argument("--long-press-min-ms", type=float, default=650.0,
                        help="legacy option retained for compatibility (unused on device)")
    return parser.parse_args(argv)


def resolve_output(args: argparse.Namespace) -> Path:
    if args.out is not None:
        return args.out.expanduser().resolve()
    if args.tag:
        return (DEFAULT_OUT_ROOT / args.tag).resolve()
    return (DEFAULT_OUT_ROOT / time.strftime("%Y%m%d-%H%M%S")).resolve()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    out = resolve_output(args)
    out.mkdir(parents=True, exist_ok=True)
    logger = Logger(out / "run.log")
    started_at = iso_now()
    started = time.monotonic()

    workspace = args.workspace.expanduser().resolve()
    project_arg = Path(args.project)
    project = project_arg if project_arg.is_absolute() else (workspace / project_arg)
    try:
        rel_project = project.resolve().relative_to(workspace).as_posix()
    except ValueError:
        rel_project = str(project)
    python_exe = find_python()
    iris_python = locate_iris_python(args.iris_python)
    iris_script = args.iris_script or (
        workspace / "submodule" / "esp-mosaico-utils" / "ESP-Iris" / "components"
        / "esp_iris" / "tools" / "esp_iris.py"
    )
    env, env_info = build_environment(workspace, include_cc=True)

    do_device = bool(args.device)
    do_host = bool(args.host)
    do_analyze = bool(args.analyze)
    if not do_device and not do_host and not do_analyze:
        do_device = True
        do_host = True
        do_analyze = True
    if args.skip_device:
        do_device = False

    logger.info(f"Token Dial v0.3 QA harness v1.0 -> {out}")
    logger.info(
        f"workspace={workspace} project={rel_project} modes="
        f"device={do_device} host={do_host} analyze={do_analyze} "
        f"features={args.features}"
    )
    logger.info(f"python={python_exe} iris_python={iris_python} iris_script={iris_script}")
    _write_json(out / "environment.json", {
        "generated_at": iso_now(),
        "platform": sys.platform,
        "python_version": sys.version.split()[0],
        "python_executable": sys.executable,
        "mosaico_python": python_exe,
        "iris_python": str(iris_python),
        "iris_script": str(iris_script),
        "workspace": str(workspace),
        "project": rel_project,
        "project_dir": str(project),
        "env": env_info,
    })

    device_result: dict[str, Any] | None = None
    host_result: dict[str, Any] | None = None
    analysis_result: dict[str, Any] | None = None
    fatal_failures: list[dict[str, Any]] = []
    try:
        if do_device:
            if not iris_python.is_file():
                msg = f"ESP-Iris python runtime not found: {iris_python}"
                logger.fail(msg)
                device_result = {
                    "mode": "device",
                    "status": "skipped-busy",
                    "skipped": True,
                    "reason": msg,
                    "failures": [],
                    "cleanup": {"started_by_us": False, "clean": True},
                }
                _write_json(out / "device_matrix.json", device_result)
            elif not iris_script.is_file():
                msg = f"esp_iris.py not found: {iris_script}"
                logger.fail(msg)
                device_result = {
                    "mode": "device",
                    "status": "skipped-busy",
                    "skipped": True,
                    "reason": msg,
                    "failures": [],
                    "cleanup": {"started_by_us": False, "clean": True},
                }
                _write_json(out / "device_matrix.json", device_result)
            else:
                device_result = run_device_matrix(
                    args, out, workspace, project, rel_project, env, python_exe,
                    iris_python, iris_script, logger,
                )
                if device_result.get("failures"):
                    fatal_failures.extend(device_result["failures"])
                cleanup = device_result.get("cleanup") or {}
                if cleanup.get("started_by_us") and not cleanup.get("clean"):
                    fatal_failures.append({"stage": "gateway-cleanup", "detail": "gateway cleanup not clean"})
                if device_result.get("status") in ("completed", "skipped-busy"):
                    logger.ok(
                        f"device result: status={device_result.get('status')} "
                        f"matrix={len(device_result.get('matrix', []))} "
                        f"v03={((device_result.get('v03') or {}).get('status'))}"
                    )
                else:
                    logger.fail(f"device result: status={device_result.get('status')}")
        if do_host:
            host_result = run_host_mode(args, out, workspace, project, rel_project, env, python_exe, logger)
            if host_result.get("status") != "pass":
                logger.warn(f"host result: status={host_result.get('status')} (recorded, non-fatal)")
            else:
                logger.ok("host result: pass")
        if do_analyze or do_device or do_host:
            analysis_result = run_analysis(out, args.reference_image, logger)
            logger.ok(f"analysis written: {out / 'analysis.json'} and {out / 'summary.md'}")
    finally:
        finished_at = iso_now()
        elapsed = round(time.monotonic() - started, 2)
        device_summary: dict[str, Any] | None = None
        if device_result is not None:
            device_summary = {
                "status": device_result.get("status"),
                "skipped": bool(device_result.get("skipped")),
                "reason": device_result.get("reason"),
                "device_id": device_result.get("device_id"),
                "matrix_count": len(device_result.get("matrix") or []),
                "v03_status": (device_result.get("v03") or {}).get("status")
                if isinstance(device_result.get("v03"), dict) else None,
                "failures": device_result.get("failures") or [],
                "cleanup_clean": (device_result.get("cleanup") or {}).get("clean"),
                "gateway_started": (device_result.get("cleanup") or {}).get("started_by_us"),
            }
        host_summary: dict[str, Any] | None = None
        if host_result is not None:
            main = host_result.get("main") or {}
            host_summary = {
                "status": host_result.get("status"),
                "fatal": False,
                "render_ms": main.get("host_render_ms"),
                "render_mean_ms": main.get("host_render_mean_ms"),
                "encode_ms": main.get("host_encode_ms"),
                "frames": main.get("frames"),
                "width": main.get("width"),
                "height": main.get("height"),
                "state_hash": main.get("state_hash"),
                "render_budget_ok": main.get("render_budget_ok"),
                "replays": [
                    {"scenario": r.get("scenario"), "status": r.get("status"), "state_hash": r.get("state_hash")}
                    for r in host_result.get("replays", [])
                ],
                "failures": host_result.get("failures") or [],
            }
        analysis_summary = None
        if analysis_result is not None:
            analysis_summary = {
                "images": len(analysis_result.get("images") or []),
                "device_images": sum(1 for i in analysis_result["images"] if i.get("category") == "device"),
                "host_images": sum(1 for i in analysis_result["images"] if i.get("category") == "host"),
                "warnings": analysis_result.get("warnings") or [],
                "analysis_json": str(out / "analysis.json"),
                "summary_md": str(out / "summary.md"),
            }
        rerun = (
            f'python "{SCRIPT_PATH}"'
            + (f' --out "{out}"' if args.out else (f' --tag "{args.tag}"' if args.tag else ""))
            + (" --device" if do_device else "")
            + (" --host" if do_host else "")
            + (" --analyze" if do_analyze and not do_device and not do_host else "")
            + (f" --features {args.features}" if args.features != "auto" else "")
            + (f" --replay {args.replay}" if args.replay else "")
        ).strip()
        run_report = {
            "tool": "token_dial/tools/qa_v03.py",
            "version": "1.0",
            "started_at": started_at,
            "finished_at": finished_at,
            "elapsed_seconds": elapsed,
            "out": str(out),
            "args": {
                "device": do_device,
                "host": do_host,
                "analyze": do_analyze,
                "skip_device": bool(args.skip_device),
                "features": args.features,
                "force_v03": bool(args.force_v03),
                "device_id": args.device_id,
                "replay": args.replay,
                "frames": args.frames,
                "gesture_wait": args.gesture_wait,
                "screenshot_method": args.screenshot_method,
                "long_press_hold": args.long_press_hold,
                "hold_settle": args.hold_settle,
                "tag": args.tag,
            },
            "ok": len(fatal_failures) == 0
            and (device_result or {}).get("status") != "failed",
            "fatal_failures": fatal_failures,
            "device": device_summary,
            "host": host_summary,
            "analysis": analysis_summary,
            "rerun": rerun,
        }
        _write_json(out / "run.json", run_report)
        logger.info(
            f"run finished in {elapsed}s ok={run_report['ok']} "
            f"device={(device_summary or {}).get('status')} host={(host_summary or {}).get('status')}"
        )
        logger.close()

    return 0 if run_report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
