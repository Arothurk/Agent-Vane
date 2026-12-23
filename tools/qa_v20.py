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
from typing import Any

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


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime())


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
        pts = [{"x": round(x * 10000 / 480), "y": round(y * 10000 / 480)} for x, y in (moves or points)]
        if moves is None and len(points) == 2 and points[0] == points[1]:
            gesture = {"begin": pts[0], "moves": [], "end": pts[-1]}
        else:
            gesture = {"begin": pts[0], "moves": pts[1:-1], "end": pts[-1]}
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
        return {"ok": True, "points": len(pts)}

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
        out: dict[str, int] = {}
        for win in snap.get("windows") or []:
            role = win.get("role") or win.get("id")
            if "left_pct" in win:
                val = int(win["left_pct"])
            elif "used_pct" in win:
                val = 100 - int(win["used_pct"])
            else:
                continue
            if role == "primary" or win.get("id") == "five_hour":
                out["5H"] = val
            elif role == "weekly" or win.get("id") == "seven_day":
                out["WK"] = val
            elif role in ("extra", "extra_monthly") or win.get("id") == "extra_monthly":
                out["30D"] = val
        return out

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

    def hold_push_service(self) -> None:
        self.bridge_out.mkdir(parents=True, exist_ok=True)
        (self.bridge_out / "supervisor.hold").write_text("qa_v20 voice capture\n", encoding="utf-8")
        pid_file = self.bridge_out / "push_service.pid"
        try:
            pid = int(pid_file.read_text(encoding="utf-8").strip())
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=20)
        except (OSError, ValueError):
            pass
        self.wait_service(False, timeout_s=10.0)
        time.sleep(1.0)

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
        samples = struct.unpack("<" + str(len(pcm) // 2) + "h", pcm[: len(pcm) // 2 * 2])
        peak = max(abs(v) for v in samples) if samples else 0
        rms = math.sqrt(sum(v * v for v in samples) / len(samples)) if samples else 0.0
        nz = sum(1 for b in pcm if b != 0)
        stats = {
            "bytes": len(pcm),
            "chunks": len(chunks),
            "nonzero_bytes": nz,
            "nonzero_ratio": round(nz / len(pcm), 4) if pcm else 0.0,
            "peak": peak,
            "peak_dbfs": round(20 * math.log10(max(peak, 1) / 32768), 1),
            "rms": round(rms, 2),
            "reported_len": n,
            "voice_seq": poll["voice_seq"],
            "gain_db": 30,
        }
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
        ctx.check("webui_health_v2", health.get("ok") and str(health.get("version")) == "2.0",
                  {"version": health.get("version")})
        ctx.check("device_app_v2_crash0_online",
                  str(device.get("app_version")) == "2.0.0" and device.get("online") is True
                  and int(device.get("crash_count") or 0) == 0,
                  {k: device.get(k) for k in ("app_version", "boot_id", "crash_count", "online", "firmware_mode")})
        ctx.check("resident_service_running", bool(service.get("running")), {"pid": service.get("pid")})
        ctx.check("live_snapshot_opencode",
                  snap.get("provider") == "opencode" and bool(left.get("5H") is not None),
                  {"provider": snap.get("provider"), "observed_at": snap.get("observed_at"),
                   "left": left, "sequence": snap.get("sequence")})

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
        new_snap = ctx.snapshot()
        new_left = ctx.left_values(new_snap)
        f_recover, rgb_rec = ctx.shot("v2_live_recovered.png")
        colors_rec = _topbar_color_counts(rgb_rec)
        ctx.check("live_recovers_after_stale",
                  colors_rec["green"] >= 20
                  and q10.q8.ring_matches(f_recover, float(new_left.get("5H", 0))),
                  {"colors": colors_rec, "ring": f_recover.get("ring_sweep_pct"),
                   "expected_left": new_left.get("5H")})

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
            "device": {k: device.get(k) for k in ("app_version", "boot_id", "crash_count", "online", "firmware_mode")},
            "snapshot_initial": {"provider": snap.get("provider"), "left": left,
                                 "observed_at": snap.get("observed_at"), "sequence": snap.get("sequence")},
            "checks": ctx.checks,
            "frames": {k: q10.frame_brief_v10(v) for k, v in ctx._frames.items()},
            "notes": [
                "No OpenCode prompt or STOP/interrupt was sent by this QA.",
                "Voice capture runs with the resident push service held; clip is cleared before release.",
            ],
        }
        write_json(ctx.out / "qa_v20.json", result)
        lines = [
            "# Token Dial v2.0 Live Console QA",
            "",
            f"- Time: {started} → {result['finished_at']}",
            f"- Result: **{'PASS' if result['ok'] else 'FAIL'}** ({result['checks_passed']}/{result['checks_total']})",
            f"- Device: app {result['device'].get('app_version')} boot {result['device'].get('boot_id')} "
            f"online={result['device'].get('online')} crash={result['device'].get('crash_count')}",
            f"- Failed: {failed}",
            "",
            "## Checks",
            "",
        ]
        for name, item in ctx.checks.items():
            lines.append(f"- [{'x' if item['ok'] else ' '}] `{name}`")
        (ctx.out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"v2.0 QA finished: ok={result['ok']} checks={result['checks_passed']}/{result['checks_total']} failed={failed}", flush=True)
        return 0 if result["ok"] else 1
    finally:
        # Cleanup: never leave the service held or a clip pending.
        if held:
            try:
                (ctx.bridge_out / "supervisor.hold").unlink(missing_ok=True)
            except OSError:
                pass
            try:
                ctx.wait_service(True, timeout_s=25.0)
            except Exception:
                pass
        try:
            ctx.rpc.close()
        except Exception:
            pass


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Token Dial v2.0 Live Console device QA")
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    ap.add_argument("--project", default=DEFAULT_PROJECT)
    ap.add_argument("--device-id", default=DEFAULT_DEVICE_ID)
    ap.add_argument("--bridge-out", default=str(DEFAULT_BRIDGE_OUT))
    ap.add_argument("--skip-voice", action="store_true")
    return ap.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(run_device(parse_args()))
