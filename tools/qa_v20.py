#!/usr/bin/env python3
"""Token Dial v2.0 Live Console QA (real device, local Web Console).

Runs against the resident supervisor/WebUI on http://127.0.0.1:8791 (override
with --base). It verifies the v2.0 improvements without touching any user
OpenCode session: no prompt and no STOP/interrupt action is sent. The voice
capture probe temporarily holds the resident push service so a recorded clip
cannot be consumed by the AgentWorker; the clip is cleared before the service
is released.

Evidence (screenshots + qa_v20.json + summary.md) is written under
evidence/firmware/v2.0/final/ by default.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import struct
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

SCRIPT_PATH = Path(__file__).resolve()
TOOLS_DIR = SCRIPT_PATH.parent
TOKEN_DIAL_ROOT = TOOLS_DIR.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import qa_v10 as q10  # noqa: E402

BRIDGE_DIR = TOKEN_DIAL_ROOT / "bridge"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))
from av_bridge.gateway_raw_rpc import GatewayRawRpc  # noqa: E402

TOOL_NAME = "token_dial/tools/qa_v20.py"
VERSION = "2.0"
DEFAULT_BASE = "http://127.0.0.1:8791"
DEFAULT_WORKSPACE = Path(r"D:\Mosaico\agent_vane_ws")
DEFAULT_PROJECT = "projects/token_dial"
DEFAULT_DEVICE_ID = "4553502d49524953010030eda0f4609e"
DEFAULT_OUT = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v2.0" / "final"
DEFAULT_BRIDGE_OUT = BRIDGE_DIR / "out"
SERVICE_ID = 0x2001

# Official RPC 0x2001/4 ACTION contract (av_remote.h / av_remote.c).
RPC_METHOD_ACTION = 4
ACTION_SET_LENS = 1
ACTION_MAIN = 2
ACTION_DETAIL = 3
ACTION_HUB = 4
ACTION_ABOUT = 5
ACTION_ACCEPTED = 0x00

# Voice PCM clipping rail (S16LE): -32768 / +32767 count as clipped.
CLIP_SAMPLE_ABS = 32767
LENS_LEFT_KEYS = ("5H", "WK", "30D")


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime())


def version_matches(value: Any, expected: str, *, allow_suffix: bool = True) -> bool:
    """Accept an exact version or ``expected`` plus ``.patch`` suffix."""
    if not isinstance(value, str):
        return False
    text = value.strip()
    if not text:
        return False
    return text == expected or (allow_suffix and text.startswith(expected + "."))


def major_version_matches(value: Any, major: str = "2") -> bool:
    return version_matches(value, major, allow_suffix=True)


def pack_action(action: int, arg: int = 0) -> bytes:
    """Pack the 4-byte RPC ACTION payload ``[action, arg, 0, 0]``."""
    if isinstance(action, bool) or isinstance(arg, bool):
        raise ValueError("action/arg must be ints")
    if not isinstance(action, int) or not isinstance(arg, int):
        raise ValueError("action/arg must be ints")
    if not (0 <= action <= 255 and 0 <= arg <= 255):
        raise ValueError(f"action/arg out of range: {action}/{arg}")
    return bytes([action, arg, 0, 0])


def action_accepted(resp: Any) -> bool:
    if not isinstance(resp, (bytes, bytearray, memoryview)):
        return False
    raw = bytes(resp)
    return len(raw) >= 1 and raw[0] == ACTION_ACCEPTED


def left_values_from_snapshot(snap: Mapping[str, Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    for win in snap.get("windows") or []:
        if not isinstance(win, Mapping):
            continue
        role = win.get("role") or win.get("id")
        try:
            if "left_pct" in win:
                val = int(win["left_pct"])
            elif "used_pct" in win:
                val = 100 - int(win["used_pct"])
            else:
                continue
        except (TypeError, ValueError):
            continue
        if role == "primary" or win.get("id") == "five_hour":
            out["5H"] = val
        elif role == "weekly" or win.get("id") == "seven_day":
            out["WK"] = val
        elif role in ("extra", "extra_monthly") or win.get("id") == "extra_monthly":
            out["30D"] = val
    return out


def expected_left_for_frame(left: Mapping[str, Any], frame: Mapping[str, Any]
                            ) -> tuple[str | None, float | None]:
    dots = frame.get("lens_dots") or {}
    idx = dots.get("active_index", -1)
    if isinstance(idx, bool) or not isinstance(idx, int) or not (0 <= idx < len(LENS_LEFT_KEYS)):
        return None, None
    key = LENS_LEFT_KEYS[idx]
    val = left.get(key)
    if val is None:
        return key, None
    try:
        return key, float(val)
    except (TypeError, ValueError):
        return key, None


def gesture_payload(points: Sequence[tuple[int, int]],
                    moves: Sequence[tuple[int, int]] | None = None) -> dict[str, Any]:
    src = list(moves if moves is not None else points)
    if not src:
        raise ValueError("gesture needs at least one point")
    pts = [{"x": round(x * 10000 / 480), "y": round(y * 10000 / 480)} for x, y in src]
    if moves is None and len(points) == 2 and points[0] == points[1]:
        return {"begin": pts[0], "moves": [], "end": pts[-1]}
    return {"begin": pts[0], "moves": pts[1:-1], "end": pts[-1]}


def reset_main_lens0(call_action: Callable[[int, int], bytes], *,
                     verify: Callable[[], tuple[bool, Any]] | None = None,
                     attempts: int = 4, action_gap_s: float = 0.5,
                     settle_s: float = 0.8,
                     sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Send ACTION MAIN then SET_LENS 0 via RPC 0x2001/4 with retries.

    ``call_action(action, arg)`` returns the raw 1-byte status response.
    With ``verify`` supplied, each attempt settles then probes the device
    (screenshot) to confirm the runtime actually applied the action.
    """
    log: list[dict[str, Any]] = []
    attempts = max(1, int(attempts))
    for attempt in range(1, attempts + 1):
        entry: dict[str, Any] = {"attempt": attempt, "actions": []}
        accepted_all = True
        for action, arg in ((ACTION_MAIN, 0), (ACTION_SET_LENS, 0)):
            try:
                raw = call_action(action, arg)
                ok = action_accepted(raw)
                status = (bytes(raw).hex() if isinstance(raw, (bytes, bytearray, memoryview))
                          else repr(raw)[:40])
                entry["actions"].append({"action": action, "arg": arg, "ok": ok, "status": status})
            except Exception as exc:
                ok = False
                entry["actions"].append({"action": action, "arg": arg, "ok": False,
                                         "error": str(exc)[:120]})
            accepted_all = accepted_all and ok
            sleep(action_gap_s)
        verified = True
        verify_detail: Any = None
        if verify is not None:
            sleep(settle_s)
            try:
                verified, verify_detail = verify()
            except Exception as exc:
                verified, verify_detail = False, {"error": str(exc)[:120]}
        entry["accepted"] = bool(accepted_all)
        entry["verified"] = bool(verified)
        if verify_detail is not None:
            entry["verify"] = verify_detail
        log.append(entry)
        ok_attempt = verified if verify is not None else accepted_all
        if ok_attempt:
            return {"ok": True, "attempts": attempt, "accepted": bool(accepted_all), "log": log}
        if attempt < attempts:
            sleep(settle_s)
    return {"ok": False, "attempts": attempts, "log": log}


def ensure_main_lens0(ctx: "QaContext", shot_name: str, *, attempts: int = 4,
                      action_gap_s: float = 0.5, settle_s: float = 0.8,
                      sleep: Callable[[float], None] = time.sleep
                      ) -> tuple[dict[str, Any], dict[str, Any] | None, bytes | None]:
    """Reset the device to MAIN lens 0 (5H) via official RPC ACTION.

    Verification uses a screenshot probe: no back chevron and lens dot active
    index 0, so a queued-but-not-applied action cannot masquerade as success.
    """
    last: dict[str, Any] = {"frame": None, "rgb": None}

    def verify() -> tuple[bool, dict[str, Any]]:
        frame, rgb = ctx.shot(shot_name)
        last["frame"], last["rgb"] = frame, rgb
        dots = frame.get("lens_dots") or {}
        ok = (int(dots.get("active_index", -1)) == 0
              and int(frame.get("chevron_px") or 0) < 5)
        return ok, {"topbar": frame.get("topbar_mode"), "lens_dots": dots,
                    "chevron_px": frame.get("chevron_px"),
                    "safety_within": frame.get("safety_within")}

    def call_action(action: int, arg: int) -> bytes:
        return ctx.rpc_call(RPC_METHOD_ACTION, pack_action(action, arg), 3000)

    res = reset_main_lens0(call_action, verify=verify, attempts=attempts,
                           action_gap_s=action_gap_s, settle_s=settle_s, sleep=sleep)
    return res, last["frame"], last["rgb"]


def cleanup_hold(ctx: Any, held: bool, timeout_s: float = 25.0) -> None:
    """Never leave supervisor.hold behind; restart the push service if held."""
    if not held:
        return
    try:
        (ctx.bridge_out / "supervisor.hold").unlink(missing_ok=True)
    except OSError:
        pass
    try:
        ctx.wait_service(True, timeout_s=timeout_s)
    except Exception:
        pass


def voice_pcm_stats(pcm: bytes) -> dict[str, Any]:
    """PCM stats for S16LE mono (never logs raw audio), incl. clipping."""
    even = len(pcm) - (len(pcm) % 2)
    samples = struct.unpack("<" + str(even // 2) + "h", pcm[:even]) if even >= 2 else ()
    n = len(samples)
    peak = max((abs(v) for v in samples), default=0)
    rms = math.sqrt(sum(v * v for v in samples) / n) if n else 0.0
    nz = sum(1 for b in pcm if b != 0)
    clipped = sum(1 for v in samples if abs(v) >= CLIP_SAMPLE_ABS)
    return {
        "bytes": len(pcm),
        "nonzero_bytes": nz,
        "nonzero_ratio": round(nz / len(pcm), 4) if pcm else 0.0,
        "peak": int(peak),
        "peak_dbfs": round(20 * math.log10(max(peak, 1) / 32768), 1),
        "rms": round(rms, 2),
        "clipped": int(clipped),
        "clipped_ratio": round(clipped / n, 4) if n else 0.0,
    }


def wait_live_recovery(ctx: "QaContext", shot_name: str, *,
                       require_lens_zero: bool = True,
                       timeout_s: float = 15.0, poll_s: float = 1.5
                       ) -> tuple[bool, dict[str, Any]]:
    """Poll snapshot + screenshot until LIVE MAIN returns with matching ring."""
    deadline = time.time() + timeout_s
    attempts = 0
    last: dict[str, Any] = {}
    while True:
        attempts += 1
        snap = ctx.snapshot()
        left = ctx.left_values(snap)
        frame, rgb = ctx.shot(shot_name)
        colors = _topbar_color_counts(rgb)
        dots = frame.get("lens_dots") or {}
        active = dots.get("active_index", -1)
        if require_lens_zero:
            lens_name, expected = "5H", left.get("5H")
        else:
            lens_name, expected = expected_left_for_frame(left, frame)
        ring_ok = expected is not None and q10.q8.ring_matches(frame, float(expected))
        main_ok = int(frame.get("chevron_px") or 0) < 5
        if require_lens_zero:
            lens_ok = (isinstance(active, int) and not isinstance(active, bool)
                       and active == 0)
        else:
            lens_ok = expected is not None
        ok = bool(colors["green"] >= 20 and ring_ok and main_ok and lens_ok)
        last = {
            "colors": colors, "topbar": frame.get("topbar_mode"),
            "ring": frame.get("ring_sweep_pct"), "expected_lens": lens_name,
            "expected_left": expected, "lens_dots": dots,
            "chevron_px": frame.get("chevron_px"), "attempts": attempts,
        }
        if ok or time.time() >= deadline:
            return ok, last
        time.sleep(poll_s)


def http_json(base: str, path: str, timeout: float = 30.0) -> dict[str, Any]:
    with urllib.request.urlopen(base + path, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise RuntimeError(f"{path}: expected JSON object")
    return data


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _topbar_color_counts(rgb: bytes) -> dict[str, int]:
    green = cyan = caution = 0
    if len(rgb) != 480 * 480 * 3:
        return {"green": 0, "cyan": 0, "caution": 0}
    for y in range(30, 64):
        for x in range(330, 452):
            off = (y * 480 + x) * 3
            r, g, b = rgb[off], rgb[off + 1], rgb[off + 2]
            if g >= 150 and g >= r + 15 and g >= b + 55:
                green += 1
            elif r >= 150 and g >= 110 and b <= 100 and r >= g + 15:
                caution += 1
            elif b >= 150 and g >= 150 and r <= 160:
                cyan += 1
    return {"green": green, "cyan": cyan, "caution": caution}


def _region_bright(rgb: bytes, x0: int, y0: int, x1: int, y1: int, threshold: int = 100) -> int:
    if len(rgb) != 480 * 480 * 3:
        return 0
    n = 0
    for y in range(max(0, y0), min(480, y1)):
        for x in range(max(0, x0), min(480, x1)):
            off = (y * 480 + x) * 3
            if max(rgb[off], rgb[off + 1], rgb[off + 2]) >= threshold:
                n += 1
    return n


def _strip_diff(a: bytes, b: bytes, x0: int = 24, y0: int = 410, x1: int = 456, y1: int = 460,
                threshold: int = 16) -> int:
    if len(a) != 480 * 480 * 3 or len(b) != 480 * 480 * 3:
        return 0
    changed = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            off = (y * 480 + x) * 3
            if max(abs(a[off] - b[off]), abs(a[off + 1] - b[off + 1]),
                   abs(a[off + 2] - b[off + 2])) >= threshold:
                changed += 1
    return changed


class QaContext:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.base = args.base.rstrip("/")
        self.out = Path(args.out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.bridge_out = Path(args.bridge_out)
        self.workspace = Path(args.workspace)
        self.project = args.project
        self.device_id = args.device_id
        self.checks: dict[str, dict[str, Any]] = {}
        self.notes: list[str] = []
        self.rpc = GatewayRawRpc(
            workspace=self.workspace,
            project=self.project,
            python=sys.executable,
            device_id=self.device_id,
        )
        self.iris_py, self.iris_script = self._find_iris_cli()
        self._frames: dict[str, dict[str, Any]] = {}

    def _find_iris_cli(self) -> tuple[Path, Path]:
        local = Path(os.environ.get("LOCALAPPDATA", r"C:\Users\16super\AppData\Local"))
        candidates = sorted((local / "esp-mosaico" / "runtimes" / "esp-iris").glob("*/py3.12/Scripts/python.exe"))
        if not candidates:
            raise RuntimeError("ESP-Iris runtime python not found")
        script = self.workspace / "submodule/esp-mosaico-utils/ESP-Iris/components/esp_iris/tools/esp_iris.py"
        if not script.is_file():
            raise RuntimeError(f"ESP-Iris CLI script not found: {script}")
        return candidates[0], script

    def check(self, name: str, ok: bool, detail: Any) -> bool:
        self.checks[name] = {"ok": bool(ok), "detail": detail}
        print(("PASS " if ok else "FAIL ") + name + " " + json.dumps(detail, ensure_ascii=False)[:240], flush=True)
        return bool(ok)

    def rpc_call(self, method: int, payload: bytes = b"", deadline_ms: int = 3000) -> bytes:
        result = self.rpc.call(SERVICE_ID, method, payload, deadline_ms)
        if isinstance(result, (bytes, bytearray, memoryview)):
            return bytes(result)
        if isinstance(result, dict):
            for key in ("payload_base64", "response_base64"):
                if result.get(key):
                    import base64
                    return base64.b64decode(result[key])
        raise RuntimeError(f"unexpected rpc result type: {type(result)!r}")

    def agp1(self) -> dict[str, Any]:
        raw = self.rpc_call(6, b"")
        if len(raw) != 32 or raw[:4] != b"AGP1":
            raise RuntimeError(f"bad AGP1: {raw[:12]!r}")
        return {
            "voice_flags": raw[5],
            "selected": raw[6],
            "count": raw[7],
            "sync_seq": int.from_bytes(raw[8:12], "little"),
            "action_seq": int.from_bytes(raw[12:16], "little"),
            "action_code": raw[16],
            "action_index": raw[17],
            "voice_len": int.from_bytes(raw[20:24], "little"),
            "voice_seq": int.from_bytes(raw[24:28], "little"),
        }

    def _gateway_url(self) -> str:
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", "mosaico.py", "iris", "status",
             "--project", self.project, "--json"],
            cwd=str(self.workspace), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=20,
        )
        data = json.loads((proc.stdout or "").strip().splitlines()[-1])
        url = (data.get("session") or {}).get("url")
        if not url:
            raise RuntimeError("gateway url unavailable")
        return str(url)

    def gesture(self, points: list[tuple[int, int]], moves: list[tuple[int, int]] | None = None,
                hold_s: float = 0.0) -> dict[str, Any]:
        url = self._gateway_url()
        gesture = gesture_payload(points, moves)
        src_len = len(moves if moves is not None else points)
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        proc = subprocess.run(
            [str(self.iris_py), "-X", "utf8", str(self.iris_script), "ctl", "--url", url,
             "--json", "input", self.device_id, "--gesture", json.dumps(gesture, separators=(",", ":"))],
            cwd=str(self.workspace), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=30, env=env,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"gesture failed: {(proc.stderr or proc.stdout)[-200:]}")
        if hold_s > 0:
            time.sleep(hold_s)
        time.sleep(0.8)
        return {"ok": True, "points": src_len}

    def tap(self, x: int, y: int) -> None:
        self.gesture([(x, y)])

    def swipe(self, x0: int, y0: int, x1: int, y1: int) -> None:
        pts = [(x0, y0)]
        for i in range(1, 4):
            pts.append((round(x0 + (x1 - x0) * i / 3), round(y0 + (y1 - y0) * i / 3)))
        self.gesture([pts[0], pts[-1]], moves=pts)

    def shot(self, name: str) -> tuple[dict[str, Any], bytes]:
        t = time.time()
        with urllib.request.urlopen(self.base + "/api/screenshot", timeout=60) as resp:
            raw = resp.read()
        path = self.out / name
        path.write_bytes(raw)
        w, h, rgb = q10.q3.decode_png_rgb(path)
        frame = q10.decode_frame_v10(path)
        frame["seconds"] = round(time.time() - t, 2)
        self._frames[name] = frame
        print(f"shot {name}: {w}x{h} {len(raw)}B {frame['seconds']}s top={frame.get('topbar_mode')} "
              f"ring={frame.get('ring_sweep_pct')} dots={frame.get('lens_dots')}", flush=True)
        if (w, h) != (480, 480):
            raise RuntimeError(f"unexpected screenshot size {w}x{h}")
        return frame, rgb

    def snapshot(self) -> dict[str, Any]:
        data = http_json(self.base, "/api/snapshot")
        snap = data.get("snapshot")
        if not isinstance(snap, dict):
            raise RuntimeError("snapshot missing")
        return snap

    def left_values(self, snap: dict[str, Any]) -> dict[str, int]:
        return left_values_from_snapshot(snap)

    def wait_service(self, running: bool, timeout_s: float = 25.0) -> dict[str, Any]:
        deadline = time.time() + timeout_s
        last: dict[str, Any] = {}
        while time.time() < deadline:
            try:
                last = http_json(self.base, "/api/service")
            except Exception:
                last = {}
            if bool(last.get("running")) == running:
                return last
            time.sleep(0.5)
        raise RuntimeError(f"service running={running} timeout, last={last}")

    def _push_service_pid(self) -> int | None:
        pid_file = self.bridge_out / "push_service.pid"
        try:
            return int(pid_file.read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            pass
        try:
            data = http_json(self.base, "/api/service")
            pid = data.get("pid")
            if isinstance(pid, int) and not isinstance(pid, bool) and pid > 0:
                return pid
        except Exception:
            pass
        return None

    def hold_push_service(self, reason: str = "qa_v20 voice capture") -> None:
        self.bridge_out.mkdir(parents=True, exist_ok=True)
        hold_file = self.bridge_out / "supervisor.hold"
        hold_file.write_text(reason + "\n", encoding="utf-8")
        try:
            pid = self._push_service_pid()
            if pid is not None:
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                               capture_output=True, timeout=20)
            self.wait_service(False, timeout_s=12.0)
            time.sleep(1.0)
        except Exception:
            try:
                hold_file.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    def release_push_service(self) -> None:
        (self.bridge_out / "supervisor.hold").unlink(missing_ok=True)
        self.wait_service(True, timeout_s=25.0)
        time.sleep(4.5)

    def send_voice_status(self, state: int) -> None:
        payload = b"AVS1" + bytes([1, state, 0, 0]) + b"\x00\x00\x00\x00"
        self.rpc_call(8, payload)

    def voice_cmd(self, cmd: int) -> None:
        self.rpc_call(9, bytes([cmd, 0]))

    def capture_voice(self) -> dict[str, Any]:
        before = self.agp1()
        if before["voice_flags"] & 2:
            self.send_voice_status(1)
            self.send_voice_status(0)
            time.sleep(0.3)
        self.voice_cmd(1)
        time.sleep(1.5)
        self.voice_cmd(2)
        deadline = time.time() + 8.0
        poll = self.agp1()
        while time.time() < deadline and not (poll["voice_flags"] & 2 and poll["voice_len"] > 0):
            time.sleep(0.25)
            poll = self.agp1()
        n = poll["voice_len"]
        if not (poll["voice_flags"] & 2) or n <= 0:
            raise RuntimeError(f"voice clip not ready: {poll}")
        chunks: list[bytes] = []
        offset = 0
        while offset < n:
            raw = self.rpc_call(7, struct.pack("<I", offset), 4000)
            if len(raw) < 8 or raw[:4] != b"AUD1":
                raise RuntimeError(f"bad AUD1 at {offset}: {raw[:12]!r}")
            status = raw[5]
            ln = int.from_bytes(raw[6:8], "little")
            data = raw[8:8 + ln]
            if status != 0 or not data:
                raise RuntimeError(f"AUD1 error status={status} len={ln} at {offset}")
            chunks.append(data)
            offset += len(data)
        pcm = b"".join(chunks)
        stats: dict[str, Any] = {"bytes": len(pcm), "chunks": len(chunks)}
        stats.update(voice_pcm_stats(pcm))
        stats.update({
            "reported_len": n,
            "voice_seq": poll["voice_seq"],
            "gain_db": 24,
        })
        self.send_voice_status(1)
        self.send_voice_status(0)
        time.sleep(0.4)
        after = self.agp1()
        stats["cleared"] = (after["voice_flags"] & 2) == 0 and after["voice_len"] == 0
        return stats


def run_device(args: argparse.Namespace) -> int:
    ctx = QaContext(args)
    started = now_iso()
    held = False
    try:
        health = http_json(ctx.base, "/api/health")
        device = http_json(ctx.base, "/api/device")
        service = http_json(ctx.base, "/api/service")
        snap = ctx.snapshot()
        left = ctx.left_values(snap)
        webui_version = health.get("version")
        app_version = device.get("app_version")
        ctx.check("webui_health_v2", bool(health.get("ok")) and major_version_matches(webui_version, "2"),
                  {"version": webui_version})
        ctx.check("device_app_v2_crash0_online",
                  major_version_matches(app_version, "2")
                  and device.get("online") is True
                  and int(device.get("crash_count") or 0) == 0,
                  {k: device.get(k) for k in ("app_version", "boot_id", "crash_count", "online", "firmware_mode")})
        ctx.check("resident_service_running", bool(service.get("running")), {"pid": service.get("pid")})
        ctx.check("live_snapshot_opencode",
                  snap.get("provider") == "opencode" and bool(left.get("5H") is not None),
                  {"provider": snap.get("provider"), "observed_at": snap.get("observed_at"),
                   "left": left, "sequence": snap.get("sequence")})

        # --- Reset screen to MAIN lens 0 (5H) via official RPC ACTION -------
        # Earlier runs/manual use can leave MAIN lens 2 (30D) or DETAIL/AGENTS.
        reset_res, reset_frame, _reset_rgb = ensure_main_lens0(ctx, "v2_start_state.png")
        last_reset = reset_res["log"][-1] if reset_res.get("log") else {}
        ctx.check("start_state_main_lens0", bool(reset_res.get("ok")),
                  {"attempts": reset_res.get("attempts"),
                   "accepted": last_reset.get("accepted"),
                   "actions": last_reset.get("actions"),
                   "verify": last_reset.get("verify"),
                   "topbar": (reset_frame or {}).get("topbar_mode")})

        # --- LIVE MAIN (5H) -------------------------------------------------
        frame, rgb = ctx.shot("v2_main_live_5h.png")
        colors = _topbar_color_counts(rgb)
        ring_ok = q10.q8.ring_matches(frame, float(left.get("5H", 0)))
        ai_pill_px = q10.count_accent_pixels(rgb, 24, 432, 94, 464)
        ctx.check("main_live_5h_ring_and_live_topbar",
                  frame.get("topbar_mode") == "live" and colors["green"] >= 20 and ring_ok,
                  {"topbar": frame.get("topbar_mode"), "colors": colors,
                   "ring": frame.get("ring_sweep_pct"), "expected_left": left.get("5H")})
        ctx.check("main_ai_pill_shows_running_agents", ai_pill_px >= 30,
                  {"accent_px_in_ai_pill": ai_pill_px})

        # --- Swipe direction: left=next, right=previous ---------------------
        ctx.swipe(360, 240, 110, 240)
        f_wk, _ = ctx.shot("v2_swipe_left_wk.png")
        ok_wk = (q10.q8.ring_matches(f_wk, float(left.get("WK", 0)))
                 and int(f_wk.get("lens_dots", {}).get("active_index", -1)) == 1)
        ctx.check("swipe_left_advances_to_wk", ok_wk,
                  {"ring": f_wk.get("ring_sweep_pct"), "expected_left": left.get("WK"),
                   "lens_dots": f_wk.get("lens_dots")})
        ctx.swipe(360, 240, 110, 240)
        f_30d, _ = ctx.shot("v2_swipe_left_30d.png")
        has_30d = left.get("30D") is not None
        if has_30d:
            ok_30d = (q10.q8.ring_matches(f_30d, float(left.get("30D", 0)))
                      and int(f_30d.get("lens_dots", {}).get("active_index", -1)) == 2)
            ctx.check("swipe_left_advances_to_30d", ok_30d,
                      {"ring": f_30d.get("ring_sweep_pct"), "expected_left": left.get("30D"),
                       "lens_dots": f_30d.get("lens_dots")})
            ctx.swipe(120, 240, 370, 240)
            f_back_wk, _ = ctx.shot("v2_swipe_right_wk.png")
            ok_back1 = (q10.q8.ring_matches(f_back_wk, float(left.get("WK", 0)))
                        and int(f_back_wk.get("lens_dots", {}).get("active_index", -1)) == 1)
            ctx.check("swipe_right_returns_to_wk", ok_back1,
                      {"ring": f_back_wk.get("ring_sweep_pct"), "lens_dots": f_back_wk.get("lens_dots")})
        ctx.swipe(120, 240, 370, 240)
        f_5h, _ = ctx.shot("v2_swipe_right_5h.png")
        ok_5h = (q10.q8.ring_matches(f_5h, float(left.get("5H", 0)))
                 and int(f_5h.get("lens_dots", {}).get("active_index", -1)) == 0)
        ctx.check("swipe_right_returns_to_5h", ok_5h,
                  {"ring": f_5h.get("ring_sweep_pct"), "lens_dots": f_5h.get("lens_dots")})

        # --- DETAIL PULSE ---------------------------------------------------
        ctx.swipe(240, 360, 240, 120)
        f_pulse, _ = ctx.shot("v2_detail_pulse.png")
        pulse = f_pulse.get("pulse_probe") or {}
        ctx.check("pulse_detail_live_regions",
                  bool(pulse.get("all_region_ok")) and f_pulse.get("topbar_mode") == "live",
                  {"topbar": f_pulse.get("topbar_mode"), "all_region_ok": pulse.get("all_region_ok"),
                   "source": (pulse.get("regions") or {}).get("source_obs")})
        ctx.tap(70, 444)
        time.sleep(0.6)
        f_back, _ = ctx.shot("v2_main_after_pulse.png")
        ctx.check("pulse_back_pill_returns_main",
                  f_back.get("topbar_mode") == "live" and f_back.get("chevron_px", 0) == 0,
                  {"topbar": f_back.get("topbar_mode"), "chevron_px": f_back.get("chevron_px")})

        # --- AGENTS (no row select / STOP; never interrupts) ----------------
        agp = ctx.agp1()
        ctx.tap(50, 448)
        f_agents, _ = ctx.shot("v2_agents_live.png")
        ap = q10.agents_screen_probe(q10.q3.decode_png_rgb(ctx.out / "v2_agents_live.png")[2])
        content_ok, content_detail = q10.agents_content_ok(ap, agp.get("count"))
        ctx.check("agents_live_rows_and_stop", content_ok,
                  {"agp_count": agp.get("count"), "selected": agp.get("selected"),
                   "rows_inked": ap.get("rows_inked"), "stop_present": ap.get("stop_present")})
        ctx.tap(40, 53)
        time.sleep(0.6)
        f_after_agents, _ = ctx.shot("v2_main_after_agents.png")
        ctx.check("agents_back_returns_main_live",
                  f_after_agents.get("topbar_mode") == "live" and f_after_agents.get("chevron_px", 0) == 0,
                  {"topbar": f_after_agents.get("topbar_mode")})

        # --- STALE retention ------------------------------------------------
        last_snap = ctx.snapshot()
        last_left = ctx.left_values(last_snap)
        held = True
        ctx.hold_push_service()
        time.sleep(18.5)
        f_stale, rgb_stale = ctx.shot("v2_stale_retention.png")
        colors_stale = _topbar_color_counts(rgb_stale)
        hero_ink = _region_bright(rgb_stale, 120, 130, 360, 222)
        demo_ring = float(q10.DEMO_RING_PROBE["5H"])
        stale_style_ok = (colors_stale["caution"] >= 20 and colors_stale["green"] == 0
                          and colors_stale["cyan"] == 0)
        # The stale ring is dashed/dotted, so ring_sweep_pct intentionally
        # differs from the solid live ring. The hero still must carry the
        # retained last reading (host unit test proves the exact value).
        ctx.check("stale_topbar_retained_reading_not_demo",
                  stale_style_ok and hero_ink >= 1200 and f_stale.get("topbar_mode") != "demo",
                  {"colors": colors_stale, "hero_ink": hero_ink,
                   "ring_probe": f_stale.get("ring_sweep_pct"),
                   "last_real_left": last_left.get("5H"), "demo_ring_probe": demo_ring,
                   "topbar_mode": f_stale.get("topbar_mode")})
        ctx.release_push_service()
        held = False
        time.sleep(4.5)
        recovered_ok, recovered_detail = wait_live_recovery(
            ctx, "v2_live_recovered.png", require_lens_zero=True, timeout_s=15.0)
        ctx.check("live_recovers_after_stale", recovered_ok, recovered_detail)

        # --- Voice gain + auto-hide overlay ---------------------------------
        if not args.skip_voice:
            held = True
            ctx.hold_push_service()
            voice = ctx.capture_voice()
            ctx.check("voice_capture_gain_v2",
                      voice["cleared"] and voice["bytes"] >= 20000 and voice["peak"] >= 300
                      and voice["rms"] >= 50 and voice["nonzero_ratio"] >= 0.3,
                      voice)
            ctx.release_push_service()
            held = False
            time.sleep(2.5)
            # Overlay demo needs a LIVE screen; push service is running again.
            _base_frame, baseline_rgb = ctx.shot("v2_overlay_baseline.png")
            ctx.send_voice_status(3)
            sent_frame, sent_rgb = ctx.shot("v2_voice_overlay_sent.png")
            time.sleep(9.5)
            hidden_frame, hidden_rgb = ctx.shot("v2_voice_overlay_autohide.png")
            strip_rect = (24, 410, 456, 460)
            sent_diff = _strip_diff(sent_rgb, baseline_rgb, *strip_rect)
            hidden_diff = _strip_diff(hidden_rgb, baseline_rgb, *strip_rect)
            ctx.check("voice_overlay_sent_auto_hides",
                      sent_diff >= 500 and hidden_diff <= 250,
                      {"sent_strip_diff_px": sent_diff, "hidden_strip_diff_px": hidden_diff,
                       "sent_seconds": sent_frame.get("seconds"),
                       "hidden_topbar": hidden_frame.get("topbar_mode")})
            ctx.send_voice_status(0)
            time.sleep(0.6)

        # --- final resident state ------------------------------------------
        final_service = http_json(ctx.base, "/api/service")
        final_device = http_json(ctx.base, "/api/device")
        final_agp = ctx.agp1()
        ctx.check("final_service_live_and_no_pending_clip",
                  bool(final_service.get("running")) and (final_agp["voice_flags"] & 2) == 0,
                  {"service_pid": final_service.get("pid"), "voice_flags": final_agp["voice_flags"],
                   "action_seq": final_agp["action_seq"]})

        failed = [name for name, item in ctx.checks.items() if not item.get("ok")]
        result = {
            "tool": TOOL_NAME,
            "version": VERSION,
            "started_at": started,
            "finished_at": now_iso(),
            "ok": len(failed) == 0,
            "checks_total": len(ctx.checks),
            "checks_passed": len(ctx.checks) - len(failed),
            "failed_checks": failed,
            "webui_version": webui_version,
            "app_version": app_version,
            "device": {k: device.get(k) for k in ("app_version", "boot_id", "crash_count", "online", "firmware_mode")},
            "snapshot_initial": {"provider": snap.get("provider"), "left": left,
                                 "observed_at": snap.get("observed_at"), "sequence": snap.get("sequence")},
            "checks": ctx.checks,
            "frames": {k: q10.frame_brief_v10(v) for k, v in ctx._frames.items()},
            "notes": [
                "No OpenCode prompt or STOP/interrupt was sent by this QA.",
                "Start state is reset to MAIN lens 0 via official RPC ACTION 0x2001/4.",
                "Voice capture runs with the resident push service held; clip is cleared before release.",
                "Voice stats include clipped sample count/ratio (+24 dB gain, tuned against S16 clipping).",
            ],
        }
        write_json(ctx.out / "qa_v20.json", result)
        lines = [
            f"# Token Dial Live Console QA — WebUI {webui_version} / app {app_version}",
            "",
            f"- Time: {started} → {result['finished_at']}",
            f"- Result: **{'PASS' if result['ok'] else 'FAIL'}** ({result['checks_passed']}/{result['checks_total']})",
            f"- WebUI: {webui_version} · device app {app_version} boot {result['device'].get('boot_id')} "
            f"online={result['device'].get('online')} crash={result['device'].get('crash_count')}",
            f"- Failed: {failed}",
            "",
            "## Checks",
            "",
        ]
        for name, item in ctx.checks.items():
            lines.append(f"- [{'x' if item['ok'] else ' '}] `{name}`")
        (ctx.out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"QA finished (WebUI {webui_version}, app {app_version}): ok={result['ok']} "
              f"checks={result['checks_passed']}/{result['checks_total']} failed={failed}", flush=True)
        return 0 if result["ok"] else 1
    finally:
        # Cleanup: never leave the service held or a clip pending.
        if held:
            try:
                ctx.send_voice_status(1)
                ctx.send_voice_status(0)
                time.sleep(0.3)
            except Exception:
                pass
        cleanup_hold(ctx, held)
        try:
            ctx.rpc.close()
        except Exception:
            pass


def self_test() -> int:
    """Offline helper self-test (no device, network or real subprocess)."""
    failures: list[str] = []
    count = 0

    def ck(name: str, cond: bool, detail: Any = "") -> None:
        nonlocal count
        count += 1
        if not cond:
            failures.append(f"{name}: {detail}")
        print(f"[{'OK' if cond else 'FAIL'}] {name}" + (f" — {detail}" if (not cond and detail != "") else ""))

    def set_px(buf: bytearray, x: int, y: int, color: tuple[int, int, int]) -> None:
        off = (y * 480 + x) * 3
        buf[off:off + 3] = bytes(color)

    # ---- Topbar color classification -------------------------------------
    rgb = bytearray(480 * 480 * 3)
    for y in range(32, 40):
        for x in range(340, 350):
            set_px(rgb, x, y, (10, 180, 10))
    for y in range(42, 48):
        for x in range(360, 372):
            set_px(rgb, x, y, (190, 130, 20))
    for y in range(50, 58):
        for x in range(380, 390):
            set_px(rgb, x, y, (20, 200, 220))
    counts = _topbar_color_counts(bytes(rgb))
    ck("topbar colors classify green/caution/cyan in probe rect",
       counts == {"green": 80, "cyan": 80, "caution": 72}, counts)
    ck("topbar colors reject non-480x480 buffer",
       _topbar_color_counts(b"") == {"green": 0, "cyan": 0, "caution": 0})

    # ---- Region brightness / strip diff ----------------------------------
    bright = bytearray(480 * 480 * 3)
    for y in range(132, 136):
        for x in range(150, 170):
            set_px(bright, x, y, (150, 90, 20))
    ink = _region_bright(bytes(bright), 120, 130, 360, 222)
    ck("region_bright counts pixels at/above threshold inside rect",
       ink == 80 and _region_bright(b"", 0, 0, 1, 1) == 0, ink)

    base = bytes(480 * 480 * 3)
    changed = bytearray(base)
    for x in range(30, 35):
        for y in range(415, 420):
            set_px(changed, x, y, (50, 50, 50))
    ck("strip_diff counts changed pixels >= threshold in bottom strip",
       _strip_diff(base, bytes(changed)) == 25, _strip_diff(base, bytes(changed)))
    subtle = bytearray(base)
    set_px(subtle, 30, 415, (10, 10, 10))
    ck("strip_diff ignores sub-threshold delta and wrong length",
       _strip_diff(base, bytes(subtle)) == 0 and _strip_diff(base, b"") == 0)

    # ---- Snapshot left values --------------------------------------------
    snap = {"windows": [
        {"id": "five_hour", "role": "primary", "left_pct": 62},
        {"id": "seven_day", "role": "weekly", "used_pct": 57},
        {"id": "extra_monthly", "role": "extra", "used_pct": 29},
        {"id": "other", "left_pct": 50},
    ]}
    lv = left_values_from_snapshot(snap)
    ck("left_values maps 5H/WK/30D from left_pct/used_pct", lv == {"5H": 62, "WK": 43, "30D": 71}, lv)
    lv_id = left_values_from_snapshot({"windows": [
        {"id": "five_hour", "left_pct": 10},
        {"id": "seven_day", "left_pct": 20},
        {"id": "extra_monthly", "left_pct": 30},
    ]})
    ck("left_values maps by window id fallback", lv_id == {"5H": 10, "WK": 20, "30D": 30}, lv_id)
    ck("left_values tolerates missing/bad windows",
       left_values_from_snapshot({}) == {}
       and left_values_from_snapshot({"windows": [None, {"role": "primary"}, {"role": "weekly", "used_pct": "x"}]}) == {})

    # ---- Version checks ---------------------------------------------------
    ck("version check accepts 2.x / 2.1.x and rejects 1.x/None",
       major_version_matches("2.0") and major_version_matches("2.1")
       and major_version_matches("2.1.0") and version_matches("2.1.0", "2.1")
       and version_matches("2.1", "2.1")
       and not major_version_matches("1.9") and not major_version_matches(None)
       and not major_version_matches("") and not version_matches("2.1.0", "2.2"))

    # ---- Gesture payload shapes ------------------------------------------
    tap = gesture_payload([(240, 240)])
    ck("tap gesture payload has begin=end normalized and no moves",
       tap["begin"] == {"x": 5000, "y": 5000} and tap["end"] == tap["begin"] and tap["moves"] == [], tap)
    swipe = gesture_payload(
        [(0, 0), (480, 480)],
        moves=[(0, 0), (160, 160), (320, 320), (480, 480)],
    )
    ck("swipe gesture payload begin/moves/end normalized 0..10000",
       swipe["begin"] == {"x": 0, "y": 0}
       and swipe["end"] == {"x": 10000, "y": 10000}
       and swipe["moves"] == [{"x": round(160 * 10000 / 480), "y": round(160 * 10000 / 480)},
                              {"x": round(320 * 10000 / 480), "y": round(320 * 10000 / 480)}],
       swipe)

    # ---- ACTION payload / status -----------------------------------------
    ck("ACTION payload shapes: MAIN=2, SET_LENS=1",
       pack_action(ACTION_MAIN, 0) == b"\x02\x00\x00\x00"
       and pack_action(ACTION_SET_LENS, 0) == b"\x01\x00\x00\x00"
       and pack_action(ACTION_SET_LENS, 2) == b"\x01\x02\x00\x00"
       and pack_action(ACTION_DETAIL, 1) == b"\x03\x01\x00\x00"
       and pack_action(ACTION_HUB, 0) == b"\x04\x00\x00\x00"
       and pack_action(ACTION_ABOUT, 0) == b"\x05\x00\x00\x00")
    raised = 0
    for bad in ((True, 0), (1, -1), (1, 256), ("2", 0), (256, 0)):
        try:
            pack_action(*bad)
        except ValueError:
            raised += 1
    ck("ACTION pack rejects bool/non-int/out-of-range", raised == 5, raised)
    ck("ACTION accepted only status byte 0x00",
       action_accepted(b"\x00") and action_accepted(b"\x00\xff")
       and not action_accepted(b"\x01") and not action_accepted(b"")
       and not action_accepted(None))

    # ---- Reset helper with mocks -----------------------------------------
    calls: list[tuple[int, int]] = []

    def make_call(responses: list[Any]) -> Callable[[int, int], bytes]:
        items = list(responses)

        def call(action: int, arg: int) -> bytes:
            calls.append((action, arg))
            item = items.pop(0)
            if isinstance(item, Exception):
                raise item
            return item
        return call

    res = reset_main_lens0(make_call([b"\x00", b"\x00"]), attempts=3,
                           action_gap_s=0, settle_s=0, sleep=lambda _s: None)
    ck("reset helper sends MAIN then SET_LENS 0 and succeeds first try",
       res["ok"] and res["attempts"] == 1 and res["accepted"]
       and calls == [(ACTION_MAIN, 0), (ACTION_SET_LENS, 0)], (res, calls))

    calls.clear()
    res = reset_main_lens0(make_call([b"\x01", b"\x00", b"\x00", b"\x00"]), attempts=3,
                           action_gap_s=0, settle_s=0, sleep=lambda _s: None)
    ck("reset helper retries after rejected RPC status",
       res["ok"] and res["attempts"] == 2 and len(res["log"]) == 2
       and res["log"][0]["accepted"] is False and res["log"][1]["accepted"] is True
       and calls == [(ACTION_MAIN, 0), (ACTION_SET_LENS, 0)] * 2, (res, calls))

    calls.clear()
    res = reset_main_lens0(make_call([RuntimeError("timeout"), b"\x00", b"\x00", b"\x00"]),
                           attempts=3, action_gap_s=0, settle_s=0, sleep=lambda _s: None)
    ck("reset helper retries after RPC exception",
       res["ok"] and res["attempts"] == 2
       and "error" in res["log"][0]["actions"][0]
       and calls == [(ACTION_MAIN, 0), (ACTION_SET_LENS, 0)] * 2, (res, calls))

    calls.clear()
    res = reset_main_lens0(make_call([b"\x01", b"\x01", b"\x01", b"\x01"]), attempts=2,
                           action_gap_s=0, settle_s=0, sleep=lambda _s: None)
    ck("reset helper reports failure after all attempts rejected",
       res["ok"] is False and res["attempts"] == 2 and len(res["log"]) == 2
       and len(calls) == 4, (res, calls))

    verify_results = iter([(False, {"lens_index": 2}), (True, {"lens_index": 0})])
    verify_calls: list[int] = []

    def fake_verify() -> tuple[bool, dict[str, Any]]:
        verify_calls.append(1)
        return next(verify_results)

    res = reset_main_lens0(make_call([b"\x00"] * 4), verify=fake_verify, attempts=3,
                           action_gap_s=0, settle_s=0, sleep=lambda _s: None)
    ck("reset helper retries until screenshot verify passes",
       res["ok"] and res["attempts"] == 2 and len(verify_calls) == 2
       and res["log"][0]["verified"] is False and res["log"][1]["verified"] is True, res)

    class FakeDeviceCtx:
        def __init__(self, frames: list[dict[str, Any]], responses: list[Any]) -> None:
            self._frames = list(frames)
            self._responses = list(responses)
            self.action_calls: list[tuple[int, bytes]] = []

        def rpc_call(self, method: int, payload: bytes = b"", deadline_ms: int = 3000) -> bytes:
            del deadline_ms
            self.action_calls.append((method, payload))
            item = self._responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

        def shot(self, name: str) -> tuple[dict[str, Any], bytes]:
            del name
            frame = self._frames.pop(0) if len(self._frames) > 1 else self._frames[0]
            return frame, b""

    fake_ctx = FakeDeviceCtx(
        [
            {"lens_dots": {"active_index": 2}, "chevron_px": 0, "topbar_mode": "live"},
            {"lens_dots": {"active_index": 0}, "chevron_px": 0, "topbar_mode": "live"},
        ],
        [b"\x00", b"\x00", b"\x00", b"\x00"],
    )
    res, frame, _rgb = ensure_main_lens0(fake_ctx, "fake.png", attempts=2,
                                         action_gap_s=0, settle_s=0, sleep=lambda _s: None)
    ck("ensure_main_lens0 verifies via screenshot and retries wrong lens",
       res["ok"] and res["attempts"] == 2 and len(fake_ctx.action_calls) == 4
       and all(m == RPC_METHOD_ACTION and len(p) == 4 for m, p in fake_ctx.action_calls)
       and frame is not None and frame["lens_dots"]["active_index"] == 0,
       (res, fake_ctx.action_calls))

    # ---- PCM clipping stats ----------------------------------------------
    pcm = struct.pack("<4h", 0, 1000, -32768, 32767)
    st = voice_pcm_stats(pcm)
    ck("voice_pcm_stats records clipped count/ratio at S16 rails",
       st["bytes"] == 8 and st["peak"] == 32768 and st["peak_dbfs"] == 0.0
       and st["clipped"] == 2 and st["clipped_ratio"] == 0.5
       and st["nonzero_bytes"] == 5 and st["nonzero_ratio"] == 0.625, st)
    empty_st = voice_pcm_stats(b"")
    ck("voice_pcm_stats empty PCM is zeroed",
       empty_st["bytes"] == 0 and empty_st["clipped"] == 0
       and empty_st["clipped_ratio"] == 0.0 and empty_st["peak"] == 0, empty_st)

    # ---- Active-lens left mapping ----------------------------------------
    left_map = {"5H": 64, "WK": 41, "30D": 71}
    ck("expected_left_for_frame follows active lens dot index",
       expected_left_for_frame(left_map, {"lens_dots": {"active_index": 0}}) == ("5H", 64.0)
       and expected_left_for_frame(left_map, {"lens_dots": {"active_index": 1}}) == ("WK", 41.0)
       and expected_left_for_frame(left_map, {"lens_dots": {"active_index": 2}}) == ("30D", 71.0)
       and expected_left_for_frame(left_map, {"lens_dots": {"active_index": -1}}) == (None, None))

    # ---- Hold cleanup -----------------------------------------------------
    import tempfile
    with tempfile.TemporaryDirectory(prefix="qa_v20_selftest_") as tmp:
        tmp_path = Path(tmp)
        hold = tmp_path / "supervisor.hold"
        hold.write_text("selftest\n", encoding="utf-8")

        class CleanupCtx:
            def __init__(self, out: Path) -> None:
                self.bridge_out = out
                self.calls: list[tuple[bool, float]] = []

            def wait_service(self, running: bool, timeout_s: float = 25.0) -> dict[str, Any]:
                self.calls.append((running, timeout_s))
                return {"running": running}

        cctx = CleanupCtx(tmp_path)
        cleanup_hold(cctx, False)
        still_there = hold.exists()
        cleanup_hold(cctx, True)
        ck("cleanup_hold removes supervisor.hold and waits service restart",
           still_there and not hold.exists() and cctx.calls == [(True, 25.0)],
           (still_there, hold.exists(), cctx.calls))

    print(f"qa_v20 self-test: {'PASS' if not failures else 'FAIL'} ({count - len(failures)}/{count})")
    for item in failures:
        print("  FAILED: " + item)
    return 0 if not failures else 1


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Token Dial v2.0 Live Console device QA")
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    ap.add_argument("--project", default=DEFAULT_PROJECT)
    ap.add_argument("--device-id", default=DEFAULT_DEVICE_ID)
    ap.add_argument("--bridge-out", default=str(DEFAULT_BRIDGE_OUT))
    ap.add_argument("--skip-voice", action="store_true")
    ap.add_argument("--self-test", action="store_true", help="run offline helper self-tests and exit")
    return ap.parse_args(argv)


if __name__ == "__main__":
    _args = parse_args()
    raise SystemExit(self_test() if _args.self_test else run_device(_args))
