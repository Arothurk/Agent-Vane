#!/usr/bin/env python3
"""Token Dial v0.8 QA harness: Direct Touch, 5H/WK/30D lens, full-screen screens.

Reuses qa_v03 GatewaySession/DeviceDriver, qa_v06 feature extraction/topbar
probes and qa_v07 v0.7 main-screen probes (ring sweep, provider label, week
bar, safety).  v0.8 device flow:

1. Normalize back to MAIN (chevron is only drawn on non-MAIN screens).
2. DEMO interaction:
   - swipe left/right cycles MAIN lens 5H -> WK -> 30D (ring sweep verifies).
   - tap dial -> DETAIL PULSE (tab 0 green); tap LOG tab -> tab 2 green;
     tap PULSE tab; tap WK window card -> MAIN lens WK.
   - back chevron from DETAIL -> MAIN.
   - swipe down -> HUB (2x3 tiles, chevron); tap SYSTEM tile -> SUBPAGE;
     tap About row -> ABOUT; back chevron x3 -> SUBPAGE -> HUB -> MAIN.
   - hidden QA debug: tap topbar-left cycles DEMO phase; provider-row tap
     cycles DEMO provider (visible ring changes), restored to CLAUDE NORMAL.
3. Real OpenCode LIVE:
   - start own push_service (real credentials, --source opencode, interval 4,
     own state file under output dir); read NDJSON events + snapshot JSON.
   - verify lens0 ring matches 5H remaining, provider OPENCODE, topbar LIVE.
   - swipe left -> lens WK ring matches weekly remaining.
   - swipe left -> lens 30D ring matches extra monthly remaining.
   - swipe left -> lens 5H; tap dial -> DETAIL PULSE live; tap 5H card ->
     MAIN lens 5H.
   - wait > 16s from t0, verify continuous LIVE + refreshed heartbeat/snapshot.
   - stop own service; wait > 15s; verify DEMO fallback (CLAUDE 64%).
4. Save device_matrix.json / analysis.json / summary.md; strict cleanup of
   own push_service PID tree and own Gateway client.

No restart/flash/serial.  --self-test runs offline (no device/network).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Mapping

SCRIPT_PATH = Path(__file__).resolve()
TOOLS_DIR = SCRIPT_PATH.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import qa_v03 as q3  # noqa: E402
import qa_v05 as q5  # noqa: E402
import qa_v06 as q6  # noqa: E402
import qa_v07 as q7  # noqa: E402

TOKEN_DIAL_ROOT = SCRIPT_PATH.parents[1]
BRIDGE_DIR = TOKEN_DIAL_ROOT / "bridge"
DEFAULT_OUT_ROOT = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.8"
DEFAULT_PUSH_SERVICE = BRIDGE_DIR / "av_bridge" / "push_service.py"
VERSION = "1.0"
MIN_VERSION = (0, 8)
FRESHNESS_SECONDS = 15.0

# Geometry (must match app_game_runtime.c / screen hit-test implementations).
TAP_DIAL = (240, 240)
TAP_BACK = (40, 53)
TAP_TOPBAR_LEFT = (100, 53)
TAP_PROVIDER = (240, 120)
DETAIL_TAB_CENTERS = ((98, 89), (240, 89), (382, 89))
DETAIL_WINDOW_CENTERS = ((96, 340), (240, 340), (384, 340))
HUB_TILE_CENTERS = ((128, 159), (336, 159), (128, 265), (336, 265), (128, 371), (336, 371))
SUBPAGE_ROW4_CENTERS = ((240, 156), (240, 236), (240, 316), (240, 396))
RING_SWEEP_OFFSET = 1.7
RING_TOL = 2.6
DEMO_RINGS = {"5H": 65.7, "WK": 42.7, "30D": 72.7, "PACE": 53.7, "CODEX": 79.7}


def now_iso() -> str:
    return q3.iso_now()


def decode_frame(path: Path) -> dict[str, Any]:
    w, h, rgb = q3.decode_png_rgb(path)
    feats = q6.extract_features_v06(rgb, w, h, with_safety=True)
    top = q6.topbar_probe(feats)
    ring = q7.ring_sweep_probe_v07(rgb, w, h)
    prov = q7.provider_label_probe_v07(rgb, w, h)
    week = q7.week_fill_probe(rgb, w, h)
    green_content = int(feats.get("green_pixels") or 0) - int(top.get("green") or 0)
    return {
        "file": path.name,
        "width": w,
        "height": h,
        "sha256": q3.sha256_file(path),
        "nonblack_ratio": float(feats.get("nonblack_ratio") or 0.0),
        "green_pixels": int(feats.get("green_pixels") or 0),
        "green_content": green_content,
        "yellow_pixels": int(feats.get("yellow_pixels") or 0),
        "topbar_mode": top.get("mode"),
        "topbar_green": int(top.get("green") or 0),
        "topbar_cyan": int(top.get("cyan") or 0),
        "ring_sweep_pct": ring.get("sweep_pct") if ring.get("ok") else None,
        "ring_gaps": ring.get("gaps"),
        "provider_bw": prov.get("bw") if prov.get("ok") else None,
        "provider_bh": prov.get("bh") if prov.get("ok") else None,
        "week_segments": int(week.get("segments_bright") or 0) if week.get("ok") else None,
        "chevron_px": chevron_pixels(rgb),
        "safety_within": bool((feats.get("safety") or {}).get("within")),
        "safety": feats.get("safety"),
        "tab_green": tab_green_counts(rgb),
    }


def chevron_pixels(rgb: bytes) -> int:
    """Bright pixels in the chevron-only left strip x=32..38,y=44..62."""
    if len(rgb) != 480 * 480 * 3:
        return 0
    count = 0
    for y in range(44, 63):
        row = y * 480
        for x in range(32, 39):
            o = (row + x) * 3
            if max(rgb[o], rgb[o + 1], rgb[o + 2]) > 70:
                count += 1
    return count


def tab_green_counts(rgb: bytes) -> list[int]:
    if len(rgb) != 480 * 480 * 3:
        return [0, 0, 0]
    out = []
    for x0, x1 in ((28, 169), (169, 311), (311, 452)):
        c = 0
        for y in range(72, 106):
            row = y * 480
            for x in range(x0, x1):
                o = (row + x) * 3
                r, g, b = rgb[o], rgb[o + 1], rgb[o + 2]
                if g >= 140 and g - r >= 25 and g - b >= 45:
                    c += 1
        out.append(c)
    return out


def selected_tab(frame: Mapping[str, Any]) -> int:
    counts = frame.get("tab_green") or [0, 0, 0]
    best = max(range(3), key=lambda i: int(counts[i]))
    return best if int(counts[best]) >= 500 else -1


def ring_matches(frame: Mapping[str, Any], expected_pct: float, tol: float = RING_TOL) -> bool:
    val = frame.get("ring_sweep_pct")
    if val is None:
        return False
    return abs(float(val) - (float(expected_pct) + RING_SWEEP_OFFSET)) <= tol


def lens_ring_matches(frame: Mapping[str, Any], left_pct: float) -> bool:
    val = frame.get("ring_sweep_pct")
    if val is None:
        return False
    # Direct ring sweep should read left_pct + ~1.3..1.7 (cap adds a little).
    return abs(float(val) - (float(left_pct) + 1.5)) <= 2.8


def frame_ok(frame: Mapping[str, Any]) -> bool:
    return bool(frame.get("safety_within")) and frame.get("width") == 480 and frame.get("height") == 480


def normalize_points(x: float, y: float) -> dict[str, int]:
    return {
        "x": max(0, min(10000, int(round(float(x) * 10000.0 / 480.0)))),
        "y": max(0, min(10000, int(round(float(y) * 10000.0 / 480.0)))),
    }


def tap_gesture(x: float, y: float) -> dict[str, Any]:
    p = normalize_points(x, y)
    return {"begin": p, "moves": [], "end": dict(p)}


def swipe_gesture(x0: float, y0: float, x1: float, y1: float, steps: int = 4) -> dict[str, Any]:
    begin = normalize_points(x0, y0)
    end = normalize_points(x1, y1)
    moves = []
    for i in range(1, steps):
        t = i / float(steps)
        moves.append(normalize_points(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
    return {"begin": begin, "moves": moves, "end": end}


def snapshot_windows(snapshot: Mapping[str, Any]) -> dict[str, float | None]:
    windows = snapshot.get("windows") if isinstance(snapshot.get("windows"), list) else []
    master_id = snapshot.get("master_window_id")
    by_id = {w.get("id"): w for w in windows if isinstance(w, Mapping)}
    master = by_id.get(master_id)
    if master is None:
        master = next((w for w in windows if w.get("role") == "primary"), None)
    weekly = next((w for w in windows if w.get("role") == "weekly" or w.get("id") == "seven_day"), None)
    extra = next((w for w in windows if w.get("role") == "extra" or w.get("id") == "extra_monthly"), None)

    def left(w: Mapping[str, Any] | None) -> float | None:
        if not w or not isinstance(w.get("used_pct"), (int, float)):
            return None
        return round(100.0 - float(w["used_pct"]), 1)

    return {
        "hero_left": left(master),
        "week_left": left(weekly),
        "extra_left": left(extra),
        "master_id": master.get("id") if master else None,
    }


def snapshot_provenance(snapshot: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if snapshot.get("provider") != "opencode":
        errors.append("provider_not_opencode")
    if snapshot.get("source") != "official":
        errors.append("source_not_official")
    if snapshot.get("raw_source") != "opencode_go.usage":
        errors.append("raw_source_not_official_usage")
    if snapshot.get("demo") is True or snapshot.get("state") == "demo":
        errors.append("demo_snapshot")
    if snapshot.get("sample") is True:
        errors.append("sample_snapshot")
    return errors


def sanitize_event(record: Mapping[str, Any]) -> dict[str, Any]:
    keep = (
        "tick", "ts", "ok", "sent", "source", "sequence", "provider", "state",
        "hero_left_pct", "week_left_pct", "sample", "origin", "status", "error",
        "observed_unix", "final", "state_saved",
    )
    out = {k: record.get(k) for k in keep if k in record}
    if "error" in out and out["error"] is not None:
        out["error"] = str(out["error"])[:160]
    return out


def parse_events(text: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, Mapping):
            events.append(sanitize_event(obj))
    return events


class PushRunner:
    def __init__(
        self, *, python: str, workspace: Path, rel_project: str, env: Mapping[str, str],
        device_id: str, out_dir: Path, state_file: Path, log_path: Path,
        interval: float, max_ticks: int, logger: Any,
    ) -> None:
        self.python = python
        self.workspace = workspace
        self.rel_project = rel_project
        self.env = dict(env)
        self.device_id = device_id
        self.out_dir = out_dir
        self.state_file = state_file
        self.log_path = log_path
        self.interval = float(interval)
        self.max_ticks = int(max_ticks)
        self.logger = logger
        self.proc: subprocess.Popen[Any] | None = None
        self.command: list[str] = []
        self._log_fh: Any = None

    def start(self) -> dict[str, Any]:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        if self.log_path.exists():
            self.log_path.unlink()
        self.command = [
            self.python, "-X", "utf8", "-m", "av_bridge.push_service",
            "--source", "opencode", "--interval", f"{self.interval:g}",
            "--max-ticks", str(self.max_ticks), "--json",
            "--workspace", str(self.workspace), "--project", self.rel_project,
            "--device-id", self.device_id, "--out", str(self.out_dir),
            "--state-file", str(self.state_file),
        ]
        self._log_fh = self.log_path.open("w", encoding="utf-8")
        try:
            self.proc = subprocess.Popen(
                self.command, cwd=str(BRIDGE_DIR), env=self.env, stdin=subprocess.DEVNULL,
                stdout=self._log_fh, stderr=subprocess.STDOUT,
            )
        except OSError as exc:
            self._log_fh.close()
            self._log_fh = None
            return {"ok": False, "error": f"spawn_failed:{exc}", "command": self.command, "pid": None}
        self.logger.info(f"started push_service pid={self.proc.pid} max_ticks={self.max_ticks} interval={self.interval}")
        return {"ok": True, "error": None, "command": self.command, "pid": self.proc.pid, "log_path": str(self.log_path)}

    def events(self) -> list[dict[str, Any]]:
        try:
            return parse_events(self.log_path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            return []

    def wait_first_ok(self, timeout: float = 30.0) -> tuple[dict[str, Any] | None, float]:
        started = time.monotonic()
        deadline = started + timeout
        while time.monotonic() < deadline:
            for ev in self.events():
                if ev.get("ok") and ev.get("sent"):
                    return ev, round(time.monotonic() - started, 2)
            if self.proc is not None and self.proc.poll() is not None:
                break
            time.sleep(0.4)
        return None, round(time.monotonic() - started, 2)

    def poll(self) -> int | None:
        return None if self.proc is None else self.proc.poll()

    def stop(self, timeout: float = 10.0) -> dict[str, Any]:
        info = q7.terminate_process_tree(self.proc, timeout=timeout)
        if self._log_fh is not None:
            try:
                self._log_fh.close()
            except OSError:
                pass
            self._log_fh = None
        self.proc = None
        return info


class DeviceProbe:
    def __init__(self, driver: Any, out: Path, logger: Any, gesture_wait: float = 0.35) -> None:
        self.driver = driver
        self.out = out
        self.logger = logger
        self.gesture_wait = gesture_wait
        self.gestures: list[dict[str, Any]] = []

    def gesture(self, name: str, payload: dict[str, Any], reason: str) -> dict[str, Any]:
        g = self.driver.inject_gesture(name, reason, gesture=payload)
        time.sleep(self.gesture_wait)
        rec = {"name": name, "reason": reason, "operation_id": g.get("operation_id"), "ok": bool(g.get("ok"))}
        self.gestures.append(rec)
        return rec

    def tap(self, x: float, y: float, reason: str) -> dict[str, Any]:
        return self.gesture("tap", tap_gesture(x, y), reason)

    def swipe_left(self, reason: str) -> dict[str, Any]:
        return self.gesture("swipe_left", swipe_gesture(340, 240, 140, 240), reason)

    def swipe_right(self, reason: str) -> dict[str, Any]:
        return self.gesture("swipe_right", swipe_gesture(140, 240, 340, 240), reason)

    def swipe_down(self, reason: str) -> dict[str, Any]:
        return self.gesture("swipe_down", swipe_gesture(240, 150, 240, 350), reason)

    def swipe_up(self, reason: str) -> dict[str, Any]:
        return self.gesture("swipe_up", swipe_gesture(240, 350, 240, 150), reason)

    def shot(self, name: str, results: dict[str, Any]) -> dict[str, Any]:
        target = (self.out / name).resolve()
        if target.exists():
            target.unlink()
        res = self.driver.ctl_screenshot(target)
        if not res.get("ok"):
            raise q3.DeviceFlowError(f"screenshot {name} failed: {res.get('stderr_tail') or res.get('stdout_tail')}")
        frame = decode_frame(target)
        results.setdefault("screenshots", []).append(frame)
        self.logger.info(
            f"shot {name}: top={frame['topbar_mode']} ring={frame['ring_sweep_pct']} "
            f"prov={frame['provider_bw']} week={frame['week_segments']} chev={frame['chevron_px']} "
            f"tab={selected_tab(frame)} safety={frame['safety_within']} sha={frame['sha256'][:12]}"
        )
        return frame


def check(name: str, ok: bool, detail: Any, checks: dict[str, Any], logger: Any) -> bool:
    checks[name] = {"ok": bool(ok), "detail": detail}
    if ok:
        logger.info(f"CHECK PASS {name}: {detail}")
    else:
        logger.fail(f"CHECK FAIL {name}: {detail}")
    return bool(ok)


def ensure_main_demo(probe: DeviceProbe, results: dict[str, Any], checks: dict[str, Any], logger: Any) -> dict[str, Any]:
    """Back out of any non-MAIN screen using the chevron; assert MAIN DEMO 64%."""
    frame = None
    for i in range(6):
        frame = probe.shot(f"_normalize_{i}.png", results)
        if int(frame["chevron_px"]) < 5:
            break
        probe.tap(*TAP_BACK, f"normalize back {i + 1}")
    if frame is None:
        raise q3.DeviceFlowError("no frame in ensure_main_demo")
    # remove temp normalize screenshots from canonical list
    results["screenshots"] = [s for s in results.get("screenshots", []) if not s["file"].startswith("_normalize_")]
    for f in probe.out.glob("_normalize_*.png"):
        f.unlink(missing_ok=True)
    ok = (
        int(frame["chevron_px"]) < 5
        and frame["topbar_mode"] == "demo"
        and ring_matches(frame, 64.0)
    )
    check("initial_main_demo_claude_normal", ok, frame, checks, logger)
    return frame


def run_device(args: argparse.Namespace, out: Path, workspace: Path, rel_project: str,
               env: dict[str, str], python_exe: str, iris_python: Path, iris_script: Path,
               logger: Any) -> dict[str, Any]:
    logs_dir = out / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "tool": "token_dial/tools/qa_v08.py", "version": VERSION,
        "status": "not-started", "started_at": now_iso(), "out": str(out),
        "screenshots": [], "gestures": [], "checks": {}, "live": {}, "failures": [],
        "warnings": [],
    }
    checks: dict[str, Any] = result["checks"]
    gateway = q3.GatewaySession(python_exe, workspace, rel_project, env, args.device_id, logs_dir, logger)
    device_id: str | None = None
    release_owned = False
    runner: PushRunner | None = None
    try:
        preflight = gateway.preflight()
        result["preflight"] = preflight
        if preflight.get("running"):
            result["status"] = "skipped-busy"
            result["reason"] = "project gateway already running; stop resident service/gateway before QA"
            logger.warn(result["reason"])
            return result
        if preflight.get("orphaned_sessions"):
            rec_device = args.device_id or q3.DEFAULT_DEVICE_ID
            q3.mosaico_json(python_exe, workspace, env,
                            ["iris", "reconcile", "--device-id", rec_device, "--project", rel_project, "--json"],
                            timeout=35)
            time.sleep(2.0)
        url, session_id = gateway.start(timeout=args.gateway_timeout)
        result["gateway_url"] = url
        selected_id, skip_reason = gateway.wait_device(timeout=args.device_timeout)
        if not selected_id:
            result["status"] = "skipped-busy"
            result["reason"] = skip_reason or "device not acquired"
            return result
        device_id = selected_id
        result["device_id"] = device_id
        release_owned = True
        driver = q3.DeviceDriver(
            iris_python=iris_python, iris_script=iris_script, mosaico_python=python_exe,
            workspace=workspace, rel_project=rel_project, env=env, url=url, device_id=device_id,
            gesture_wait=0.15, logger=logger, out_dir=out, screenshot_method="ctl",
        )
        meta = driver.fetch_device_metadata()
        result["device_info"] = meta
        parsed_version = q3.parse_version_tuple(meta.get("app_version"))
        version_ok = bool(parsed_version and parsed_version >= MIN_VERSION)
        check("version_gate_0_8", version_ok or bool(args.force),
              {"app_version": meta.get("app_version"), "boot_id": meta.get("boot_id")}, checks, logger)
        if not version_ok and not args.force:
            result["status"] = "expected-unsupported"
            return result
        logger.info(f"device app={meta.get('app_version')} boot_id={meta.get('boot_id')} crash={meta.get('crash_count')}")
        probe = DeviceProbe(driver, out, logger, gesture_wait=0.25)

        # ---- DEMO interaction matrix ------------------------------------
        f0 = ensure_main_demo(probe, result, checks, logger)
        check("demo_main_week_bar_41", abs(int(f0.get("week_segments") or 0) - 5) <= 1, f0.get("week_segments"), checks, logger)
        check("demo_main_provider_claude_bw", int(f0.get("provider_bw") or 0) >= 115, f0.get("provider_bw"), checks, logger)

        probe.swipe_left("MAIN lens 5H -> WK")
        f_wk = probe.shot("main_demo_lens_wk.png", result)
        check("demo_lens_swipe_to_wk", ring_matches(f_wk, 41.0) and int(f_wk["chevron_px"]) < 5, f_wk, checks, logger)

        probe.swipe_left("MAIN lens WK -> 30D")
        f_30d = probe.shot("main_demo_lens_30d.png", result)
        check("demo_lens_swipe_to_30d", ring_matches(f_30d, 71.0) and int(f_30d["chevron_px"]) < 5, f_30d, checks, logger)

        probe.swipe_left("MAIN lens 30D -> 5H")
        f_back0 = probe.shot("main_demo_lens_5h_after_cycle.png", result)
        check("demo_lens_cycle_back_5h", ring_matches(f_back0, 64.0) and int(f_back0["chevron_px"]) < 5, f_back0, checks, logger)

        probe.tap(*TAP_DIAL, "MAIN tap dial -> DETAIL PULSE")
        f_pulse = probe.shot("detail_pulse_demo.png", result)
        check("detail_open_by_tap_dial", int(f_pulse["chevron_px"]) >= 5 and selected_tab(f_pulse) == 0, f_pulse, checks, logger)

        probe.tap(*DETAIL_TAB_CENTERS[2], "DETAIL tap LOG tab")
        f_log = probe.shot("detail_log_demo.png", result)
        check("detail_direct_tap_log_tab", selected_tab(f_log) == 2 and int(f_log["chevron_px"]) >= 5, f_log, checks, logger)

        probe.tap(*DETAIL_TAB_CENTERS[0], "DETAIL tap PULSE tab")
        f_pulse2 = probe.shot("detail_pulse_demo_back.png", result)
        check("detail_direct_tap_pulse_tab", selected_tab(f_pulse2) == 0, f_pulse2, checks, logger)

        probe.tap(*DETAIL_WINDOW_CENTERS[1], "DETAIL tap WK window card")
        f_detail_wk = probe.shot("main_demo_from_detail_wk.png", result)
        check("detail_window_card_tap_returns_main_wk",
              int(f_detail_wk["chevron_px"]) < 5 and ring_matches(f_detail_wk, 41.0), f_detail_wk, checks, logger)

        probe.tap(*TAP_DIAL, "MAIN tap dial -> DETAIL (chevron back test)")
        f_pulse3 = probe.shot("detail_pulse_for_back.png", result)
        check("detail_reopen_for_back", selected_tab(f_pulse3) == 0 and int(f_pulse3["chevron_px"]) >= 5, f_pulse3, checks, logger)
        probe.tap(*TAP_BACK, "DETAIL back chevron -> MAIN")
        f_main_wk = probe.shot("main_demo_after_back_wk.png", result)
        check("back_chevron_detail_to_main", int(f_main_wk["chevron_px"]) < 5 and ring_matches(f_main_wk, 41.0), f_main_wk, checks, logger)
        probe.swipe_right("MAIN lens WK -> 5H")
        f_restore = probe.shot("main_demo_restored_5h.png", result)
        check("lens_restore_5h", ring_matches(f_restore, 64.0), f_restore, checks, logger)

        probe.swipe_down("MAIN swipe down -> HUB")
        f_hub = probe.shot("hub_demo.png", result)
        check("hub_enter_swipe_down", int(f_hub["chevron_px"]) >= 5 and selected_tab(f_hub) == -1, f_hub, checks, logger)

        probe.tap(*HUB_TILE_CENTERS[4], "HUB tap SYSTEM tile (05)")
        f_sub = probe.shot("subpage_system_demo.png", result)
        check("hub_direct_tap_system_tile", int(f_sub["chevron_px"]) >= 5 and selected_tab(f_sub) == -1, f_sub, checks, logger)

        probe.tap(*SUBPAGE_ROW4_CENTERS[3], "SUBPAGE tap About row (3)")
        f_about = probe.shot("about_demo.png", result)
        check("subpage_direct_tap_about_row", int(f_about["chevron_px"]) >= 5 and selected_tab(f_about) == -1, f_about, checks, logger)

        probe.tap(*TAP_BACK, "ABOUT back chevron -> SYSTEM")
        f_sub_back = probe.shot("subpage_system_back.png", result)
        check("about_back_to_subpage", int(f_sub_back["chevron_px"]) >= 5, f_sub_back, checks, logger)
        probe.tap(*TAP_BACK, "SYSTEM back chevron -> HUB")
        f_hub_back = probe.shot("hub_back.png", result)
        check("subpage_back_to_hub", int(f_hub_back["chevron_px"]) >= 5, f_hub_back, checks, logger)
        probe.tap(*TAP_BACK, "HUB back chevron -> MAIN")
        f_main_back = probe.shot("main_demo_after_screens.png", result)
        check("hub_back_to_main", int(f_main_back["chevron_px"]) < 5 and ring_matches(f_main_back, 64.0), f_main_back, checks, logger)

        # Hidden QA gestures: topbar-left cycles DEMO phase; provider row cycles provider.
        probe.tap(*TAP_TOPBAR_LEFT, "DEMO topbar-left debug -> next phase")
        f_pace = probe.shot("main_demo_phase_pace.png", result)
        check("demo_debug_tap_phase_pace",
              ring_matches(f_pace, 52.0) and int(f_pace["yellow_pixels"]) >= 600, f_pace, checks, logger)
        for i in range(6):
            probe.tap(*TAP_TOPBAR_LEFT, f"DEMO phase cycle back {i + 1}/6")
        f_norm = probe.shot("main_demo_phase_back_normal.png", result)
        check("demo_phase_cycle_back_normal", ring_matches(f_norm, 64.0), f_norm, checks, logger)

        probe.tap(*TAP_PROVIDER, "DEMO provider row tap -> CODEX")
        f_codex = probe.shot("main_demo_provider_codex.png", result)
        check("demo_provider_tap_codex", ring_matches(f_codex, 78.0), f_codex, checks, logger)
        probe.tap(*TAP_PROVIDER, "DEMO provider tap -> OPENCODE")
        f_opencode = probe.shot("main_demo_provider_opencode.png", result)
        check("demo_provider_tap_opencode", ring_matches(f_opencode, 62.0), f_opencode, checks, logger)
        probe.tap(*TAP_PROVIDER, "DEMO provider tap -> CLAUDE")
        f_cl = probe.shot("main_demo_restored_claude.png", result)
        check("demo_provider_restore_claude", ring_matches(f_cl, 64.0), f_cl, checks, logger)

        # ---- Real OpenCode LIVE ----------------------------------------
        live: dict[str, Any] = result["live"]
        live.update({"source": "opencode", "sample": False, "real": False, "blocked": False, "errors": []})
        service_out = out / "service_out"
        runner = PushRunner(
            python=python_exe, workspace=workspace, rel_project=rel_project, env=env,
            device_id=device_id, out_dir=service_out, state_file=out / "service_state.json",
            log_path=logs_dir / "push_service.log", interval=args.interval,
            max_ticks=args.max_ticks, logger=logger,
        )
        start_info = runner.start()
        live["service_start"] = start_info
        if not start_info.get("ok"):
            live["blocked"] = True
            live["errors"].append(str(start_info.get("error")))
            raise q3.DeviceFlowError(f"push_service start failed: {start_info.get('error')}")
        first_ev, wait_s = runner.wait_first_ok(timeout=args.service_timeout)
        live["first_tick_seconds"] = wait_s
        if not first_ev:
            evs = runner.events()
            live["blocked"] = True
            live["errors"].append("no successful push_service tick")
            live["partial_events"] = evs[-3:]
            raise q3.DeviceFlowError("push_service produced no successful tick (real OpenCode collection failed)")
        live["real"] = True
        snap_path = service_out / "snapshot_opencode.json"
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
        prov_errors = snapshot_provenance(snap)
        check("live_snapshot_provenance", not prov_errors, {"snapshot": str(snap_path), "errors": prov_errors}, checks, logger)
        snap_copy = out / "snapshots" / "snapshot_opencode_t0.json"
        snap_copy.parent.mkdir(parents=True, exist_ok=True)
        snap_copy.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        win = snapshot_windows(snap)
        live["snapshot_t0"] = {"windows": win, "state": snap.get("state"), "provider": snap.get("provider"),
                               "source": snap.get("source"), "raw_source": snap.get("raw_source"),
                               "observed_at": snap.get("observed_at"), "path": str(snap_copy)}
        logger.info(f"real snapshot: state={snap.get('state')} windows={win}")
        if win["hero_left"] is None or win["week_left"] is None:
            raise q3.DeviceFlowError(f"snapshot windows incomplete: {win}")

        t0_wall = time.monotonic()
        f_live0 = probe.shot("live_opencode_lens0_t0.png", result)
        check("live_lens0_open_code_hero",
              f_live0["topbar_mode"] == "live" and int(f_live0["chevron_px"]) < 5
              and lens_ring_matches(f_live0, float(win["hero_left"]))
              and 130 <= int(f_live0["provider_bw"] or 0) <= 150
              and abs(int(f_live0["week_segments"] or 0) - int(round(float(win["week_left"]) / 10.0))) <= 1,
              {"frame": f_live0, "expected": win}, checks, logger)

        probe.swipe_left("LIVE MAIN lens 5H -> WK")
        f_live_wk = probe.shot("live_opencode_lens_wk.png", result)
        check("live_lens_wk_ring",
              f_live_wk["topbar_mode"] == "live" and int(f_live_wk["chevron_px"]) < 5
              and lens_ring_matches(f_live_wk, float(win["week_left"])),
              {"frame": f_live_wk, "expected": win["week_left"]}, checks, logger)

        has_extra = win["extra_left"] is not None
        if has_extra:
            probe.swipe_left("LIVE MAIN lens WK -> 30D")
            f_live_30d = probe.shot("live_opencode_lens_30d.png", result)
            check("live_lens_30d_ring",
                  f_live_30d["topbar_mode"] == "live" and int(f_live_30d["chevron_px"]) < 5
                  and lens_ring_matches(f_live_30d, float(win["extra_left"])),
                  {"frame": f_live_30d, "expected": win["extra_left"]}, checks, logger)
            probe.swipe_left("LIVE MAIN lens 30D -> 5H")
        else:
            probe.swipe_left("LIVE MAIN lens WK -> 5H (no extra window)")
        f_live_back = probe.shot("live_opencode_lens0_back.png", result)
        check("live_lens_cycle_back_5h",
              f_live_back["topbar_mode"] == "live" and lens_ring_matches(f_live_back, float(win["hero_left"])),
              {"frame": f_live_back, "expected": win["hero_left"]}, checks, logger)

        probe.tap(*TAP_DIAL, "LIVE MAIN tap dial -> DETAIL PULSE")
        f_live_pulse = probe.shot("live_detail_pulse.png", result)
        check("live_detail_pulse_tap",
              f_live_pulse["topbar_mode"] == "live" and int(f_live_pulse["chevron_px"]) >= 5
              and selected_tab(f_live_pulse) == 0, f_live_pulse, checks, logger)

        probe.tap(*DETAIL_WINDOW_CENTERS[0], "LIVE DETAIL tap 5H card -> MAIN")
        f_live_main = probe.shot("live_main_after_card.png", result)
        check("live_detail_card_tap_main_5h",
              f_live_main["topbar_mode"] == "live" and int(f_live_main["chevron_px"]) < 5
              and lens_ring_matches(f_live_main, float(win["hero_left"])),
              {"frame": f_live_main, "expected": win["hero_left"]}, checks, logger)

        # Keep heartbeating until >16s after t0; refresh snapshot for t1.
        elapsed = time.monotonic() - t0_wall
        remain = max(0.0, args.live_gap_min + 0.8 - elapsed)
        if remain > 0:
            logger.info(f"waiting {remain:.1f}s to cross freshness boundary before t1")
            time.sleep(remain)
        events_t1 = runner.events()
        ok_events = [e for e in events_t1 if e.get("ok") and e.get("sent")]
        live["events_at_t1"] = events_t1
        live["rounds_ok"] = len(ok_events)
        snap_t1 = json.loads(snap_path.read_text(encoding="utf-8"))
        win_t1 = snapshot_windows(snap_t1)
        t1_wall = time.monotonic()
        gap = round(t1_wall - t0_wall, 2)
        snap_copy1 = out / "snapshots" / "snapshot_opencode_t1.json"
        snap_copy1.write_text(json.dumps(snap_t1, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        f_live1 = probe.shot("live_opencode_lens0_t1.png", result)
        live["gap_seconds"] = gap
        live["snapshot_t1"] = {"windows": win_t1, "observed_at": snap_t1.get("observed_at"),
                               "sequence": snap_t1.get("sequence"), "path": str(snap_copy1)}
        check("live_continuous_gt_16s",
              gap >= args.live_gap_min and f_live0["topbar_mode"] == "live"
              and f_live1["topbar_mode"] == "live"
              and len(ok_events) >= 2 and runner.poll() is None
              and (snap_t1.get("observed_at") != snap.get("observed_at")
                   or snap_t1.get("sequence") != snap.get("sequence")),
              {"gap": gap, "ok_events": len(ok_events), "service_alive": runner.poll() is None,
               "t0_observed": snap.get("observed_at"), "t1_observed": snap_t1.get("observed_at"),
               "t0_seq": snap.get("sequence"), "t1_seq": snap_t1.get("sequence")}, checks, logger)
        check("live_t1_open_code_hero",
              ring_matches(f_live1, float(win_t1["hero_left"] or 0.0), tol=3.0)
              and int(f_live1["chevron_px"]) < 5
              and 130 <= int(f_live1["provider_bw"] or 0) <= 150,
              {"frame": f_live1, "expected": win_t1}, checks, logger)

        stop_info = runner.stop()
        live["service_stop"] = stop_info
        logger.info(f"stopped own push_service: {stop_info.get('method')} killed={stop_info.get('killed')}")
        time.sleep(args.expiry_wait)
        # poll up to 6s for DEMO topbar
        deadline = time.monotonic() + 6.0
        f_after = None
        while time.monotonic() < deadline:
            f_after = probe.shot("after_stop_demo.png", result)
            if f_after["topbar_mode"] == "demo":
                break
            time.sleep(1.5)
        check("stop_fallback_demo",
              f_after is not None and f_after["topbar_mode"] == "demo"
              and int(f_after["chevron_px"]) < 5 and ring_matches(f_after, 64.0)
              and int(f_after["green_content"]) >= 80,
              f_after, checks, logger)
        final = probe.shot("final_main_demo.png", result)
        check("final_main_demo_claude_64",
              final["topbar_mode"] == "demo" and int(final["chevron_px"]) < 5
              and ring_matches(final, 64.0) and abs(int(final["week_segments"] or 0) - 5) <= 1,
              final, checks, logger)
        result["gestures"] = probe.gestures
        meta_final = driver.fetch_device_metadata()
        result["device_info_final"] = meta_final
        check("no_reboot_and_no_crash",
              meta_final.get("boot_id") == meta.get("boot_id") and int(meta_final.get("crash_count") or 0) == 0,
              {"boot_before": meta.get("boot_id"), "boot_after": meta_final.get("boot_id"),
               "crash_count": meta_final.get("crash_count")}, checks, logger)
    except q3.DeviceFlowError as exc:
        result["failures"].append({"step": "device", "detail": str(exc)})
        logger.fail(f"device flow error: {exc}")
    except Exception as exc:  # noqa: BLE001
        result["failures"].append({"step": "unexpected", "detail": f"{type(exc).__name__}: {exc}"})
        logger.fail(f"unexpected error: {type(exc).__name__}: {exc}")
    finally:
        if runner is not None:
            stop_info = runner.stop()
            result.setdefault("live", {}).setdefault("service_stop_final", stop_info)
        result["cleanup"] = gateway.cleanup(
            device_id=device_id, release_owned=release_owned, wait_seconds=args.cleanup_wait, logger=logger,
        )
        result["finished_at"] = now_iso()
        failed_checks = [k for k, v in checks.items() if not v.get("ok")]
        result["failed_checks"] = failed_checks
        if result["failures"] or failed_checks or result.get("status") in ("skipped-busy", "expected-unsupported"):
            if result.get("status") == "not-started":
                result["status"] = "incomplete" if failed_checks or result["failures"] else "completed"
        else:
            result["status"] = "completed"
        result["ok"] = result["status"] == "completed" and not failed_checks and not result["failures"]
        q3._write_json(out / "device_matrix.json", result)
    return result


def write_summary(out: Path, result: Mapping[str, Any]) -> None:
    lines = [
        "# Token Dial v0.8 QA（Direct Touch + 5H/WK/30D Lens）",
        "",
        f"- 时间：{result.get('started_at')} → {result.get('finished_at')}",
        f"- 状态：`{result.get('status')}`，ok=`{result.get('ok')}`",
        f"- 设备：`{result.get('device_id')}` app={(result.get('device_info') or {}).get('app_version')} "
        f"boot={(result.get('device_info') or {}).get('boot_id')}",
        f"- 截图：{len(result.get('screenshots') or [])}，手势：{len(result.get('gestures') or [])}，检查：{len(result.get('checks') or {})}",
        "",
        "## Checks",
        "",
    ]
    for name, item in (result.get("checks") or {}).items():
        mark = "PASS" if item.get("ok") else "FAIL"
        detail = json.dumps(item.get("detail"), ensure_ascii=False)
        lines.append(f"- **{mark}** `{name}` — {detail[:420]}")
    lines += ["", "## Live", "", "```json", json.dumps(result.get("live") or {}, ensure_ascii=False, indent=2)[:6000], "```", ""]
    lines += ["## Screenshots", "", "| file | topbar | ring% | provider bw | week seg | chevron | tab | safety | sha256 |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |"]
    for s in result.get("screenshots") or []:
        lines.append(
            f"| `{s['file']}` | {s.get('topbar_mode')} | {s.get('ring_sweep_pct')} | {s.get('provider_bw')} | "
            f"{s.get('week_segments')} | {s.get('chevron_px')} | {selected_tab(s)} | "
            f"{'ok' if s.get('safety_within') else 'FAIL'} | `{str(s.get('sha256'))[:12]}` |"
        )
    if result.get("failures"):
        lines += ["", "## Failures", ""] + [f"- {f}" for f in result["failures"]]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def self_test() -> int:
    failures: list[str] = []
    count = 0

    def ck(name: str, cond: bool, detail: Any = "") -> None:
        nonlocal count
        count += 1
        if not cond:
            failures.append(f"{name}: {detail}")
        print(f"[{'OK' if cond else 'FAIL'}] {name}" + (f" — {detail}" if (not cond and detail != "") else ""))

    # gesture payload normalization
    g = tap_gesture(240, 240)
    ck("tap center normalizes to 5000", g["begin"] == {"x": 5000, "y": 5000} and g["end"] == {"x": 5000, "y": 5000})
    gb = tap_gesture(40, 53)
    ck("tap back normalizes within box", 800 <= gb["begin"]["x"] <= 900 and 1050 <= gb["begin"]["y"] <= 1150, gb)
    sw = swipe_gesture(340, 240, 140, 240)
    ck("swipe left has moves and decreases x", len(sw["moves"]) >= 2 and sw["begin"]["x"] > sw["end"]["x"])
    # snapshot window math
    snap = {"master_window_id": "five_hour", "windows": [
        {"id": "five_hour", "role": "primary", "used_pct": 12},
        {"id": "seven_day", "role": "weekly", "used_pct": 41},
        {"id": "extra_monthly", "role": "extra", "used_pct": 24},
    ]}
    w = snapshot_windows(snap)
    ck("snapshot remaining math", w["hero_left"] == 88.0 and w["week_left"] == 59.0 and w["extra_left"] == 76.0, w)
    snap2 = {"master_window_id": "five_hour", "windows": [{"id": "five_hour", "role": "primary", "used_pct": 10}]}
    ck("snapshot missing weekly/extra -> None", snapshot_windows(snap2)["week_left"] is None)
    p = snapshot_provenance({"provider": "opencode", "source": "official", "raw_source": "opencode_go.usage"})
    ck("provenance ok", p == [])
    ck("provenance rejects demo/sample", "sample_snapshot" in snapshot_provenance({"provider": "opencode", "source": "official", "raw_source": "opencode_go.usage", "sample": True}))
    ck("provenance rejects local estimate", "source_not_official" in snapshot_provenance({"provider": "opencode", "source": "local_estimate", "raw_source": "opencode_stats.local_estimate"}))
    # event parse / sanitize
    evs = parse_events('log line\n{"tick":1,"ok":true,"sent":true,"sequence":5,"provider":"opencode","state":"normal","hero_left_pct":88}\nnot json\n')
    ck("parse_events NDJSON", len(evs) == 1 and evs[0]["sequence"] == 5 and evs[0]["ok"] is True)
    # ring matching semantics
    ck("lens_ring_matches exact", lens_ring_matches({"ring_sweep_pct": 86.7}, 85.0))
    ck("lens_ring_matches tolerance rejects wrong window", not lens_ring_matches({"ring_sweep_pct": 65.7}, 85.0))
    ck("ring_matches demo 64", ring_matches({"ring_sweep_pct": 65.7}, 64.0))
    # selected tab
    ck("selected_tab peak", selected_tab({"tab_green": [0, 3200, 10]}) == 1)
    ck("selected_tab none", selected_tab({"tab_green": [0, 0, 0]}) == -1)
    # pytest-free live fixture probe if v0.8 fixtures exist
    fixture = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.8" / "fixtures" / "main_demo_en.png"
    if fixture.is_file():
        fr = decode_frame(fixture)
        ck("fixture main demo ring 65.7 + no chevron", ring_matches(fr, 64.0) and int(fr["chevron_px"]) < 5, fr)
    total = count
    print(f"\n{'[OK]' if not failures else '[FAIL]'} self-test: {total - len(failures)}/{total} passed")
    return 0 if not failures else 1


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Token Dial v0.8 QA harness")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--device", action="store_true")
    ap.add_argument("--tag", default="final")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--workspace", type=Path, default=q3.DEFAULT_WORKSPACE)
    ap.add_argument("--project", default=q3.DEFAULT_PROJECT_REL)
    ap.add_argument("--device-id", default=q3.DEFAULT_DEVICE_ID)
    ap.add_argument("--iris-python", type=Path, default=None)
    ap.add_argument("--iris-script", type=Path, default=None)
    ap.add_argument("--gateway-timeout", type=float, default=45.0)
    ap.add_argument("--device-timeout", type=float, default=30.0)
    ap.add_argument("--cleanup-wait", type=float, default=42.0)
    ap.add_argument("--interval", type=float, default=4.0)
    ap.add_argument("--max-ticks", type=int, default=14)
    ap.add_argument("--live-gap-min", type=float, default=16.2)
    ap.add_argument("--expiry-wait", type=float, default=16.5)
    ap.add_argument("--service-timeout", type=float, default=30.0)
    ap.add_argument("--force", action="store_true")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    if args.self_test:
        return self_test()
    if args.interval <= 0 or args.interval >= 15:
        print("error: --interval must be >0 and <15", file=sys.stderr)
        return 2
    out = args.out.resolve() if args.out else (DEFAULT_OUT_ROOT / args.tag).resolve()
    out.mkdir(parents=True, exist_ok=True)
    logger = q3.Logger(out / "run.log")
    workspace = args.workspace.expanduser().resolve()
    project_arg = Path(args.project)
    project = project_arg if project_arg.is_absolute() else workspace / project_arg
    try:
        rel_project = project.resolve().relative_to(workspace).as_posix()
    except ValueError:
        rel_project = str(project)
    python_exe = q3.find_python()
    iris_python = q3.locate_iris_python(args.iris_python)
    iris_script = args.iris_script or (
        workspace / "submodule" / "esp-mosaico-utils" / "ESP-Iris" / "components"
        / "esp_iris" / "tools" / "esp_iris.py"
    )
    env, env_info = q3.build_environment(workspace, include_cc=False)
    logger.info(f"Token Dial v0.8 QA v{VERSION} -> {out}")
    q3._write_json(out / "environment.json", {
        "generated_at": now_iso(), "platform": sys.platform, "python": sys.version.split()[0],
        "mosaico_python": python_exe, "iris_python": str(iris_python), "iris_script": str(iris_script),
        "workspace": str(workspace), "project": rel_project, "env": env_info,
    })
    if not iris_python.is_file() or not iris_script.is_file():
        logger.fail("ESP-Iris python/runtime not found")
        return 1
    result = run_device(args, out, workspace, rel_project, env, python_exe, iris_python, iris_script, logger)
    write_summary(out, result)
    logger.info(f"v0.8 QA finished: status={result.get('status')} ok={result.get('ok')} "
                f"checks={sum(1 for v in (result.get('checks') or {}).values() if v.get('ok'))}/"
                f"{len(result.get('checks') or {})} screenshots={len(result.get('screenshots') or [])}")
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
