#!/usr/bin/env python3
"""Token Dial v0.4 QA harness (device feature matrix, host replays, analysis).

Python 3.12 standard library only.  Reuses ``qa_v03.py`` helpers for the
official Gateway lifecycle, ESP-Iris ctl gestures/screenshots, raw pointer
RPC long press, host simulator invocation and PNG analysis.

Modes
-----
* ``--device`` (default when no mode flag is given): starts the project
  Gateway through ``mosaico.py iris run --project projects/token_dial``,
  aligns the device to MAIN, injects ctl gestures/raw-pointer holds and
  captures the v0.4 matrix below.  A device older than 0.4.0 is skipped as
  ``expected-unsupported`` (``--force-v04`` overrides).  Cleanup always runs
  in ``finally``: iris release + taskkill of our own client tree + idle wait
  + reconcile if needed.  It never kills another Gateway, never restarts or
  flashes the device.
* ``--host``: runs ``mosaico.py game sim --project projects/token_dial
  --headless --frames 120`` and replays ``tap,swipe_right,swipe_left,
  long_press,swipe_down,swipe_up``; parses render/encode/hash metrics.
* ``--analyze`` is also run automatically after device/host mode: 480x480,
  nonblack%, unique colors, edge smooth%/strong%, and diff against the legacy
  reference image.  Writes ``analysis.json`` and ``summary.md``.

Device v0.4 flow (all steps fault-tolerant; failures are logged ``[FAIL]``
and the flow keeps going / cleans up):

  0. align MAIN via nonblack-ratio probe (dark power views are woken first)
     and align NORMAL phase via a 7-phase signal-green tap scan.
  1. MAIN EN: main_normal_en.png, tap -> main_pace_en.png, then
     main_warn80_en.png / main_crit95_en.png / main_over_en.png, wrap to NORMAL.
  2. swipe down -> hub.png; swipe right x2 -> hub_row2.png; swipe right x2 to
     SYSTEM, tap -> subpage_system.png; calibrate subpage up/down direction
     from the selected-row highlight centroid.
  3. SYSTEM row0 tap (EN->ZH) -> subpage_system_zh.png; raw-pointer long
     press -> HUB, swipe up -> MAIN -> main_zh.png.
  4. HUB -> DISPLAY -> subpage_display_zh.png; move to row1, tap large type
     -> subpage_display_large.png; long press -> HUB -> MAIN -> main_large.png.
  5. restore large type OFF and language EN via SYSTEM row0; SYSTEM row1
     battery demo tap x3 (USB->82->12->4) -> subpage_system_battery4.png;
     long press -> HUB -> MAIN -> main_lowbattery_4.png.
  6. SYSTEM row2 power preview: probe +/-1 adjust from ACTIVE (waking after
     each preview) -> capture aod.png + after_aod_wake.png (wake swallowed,
     must stay on SYSTEM), sleep.png + after_sleep_wake.png (all black),
     dim.png optional; restore battery demo to USB.
  7. DETAIL EN: swipe up -> detail_pulse.png, tap -> detail_ledger.png, tap ->
     detail_log.png; optional ZH LOG round-trip -> detail_log_zh.png and
     restore EN.
  8. tour all six subpages in EN (subpage_<name>_en.png), restore hub_row=0,
     final_main_en.png, verify boot_id unchanged.

Outputs under ``--out DIR`` or ``--tag NAME`` (default
``token_dial/evidence/firmware/v0.4/<timestamp>``): ``device_matrix.json``,
``host/host_results.json``, ``analysis.json``, ``summary.md``, ``run.json``,
``environment.json`` and ``logs/``.  ``--self-test`` runs static unit tests
without touching the device, Gateway or simulator.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import struct
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_PATH = Path(__file__).resolve()
TOOLS_DIR = SCRIPT_PATH.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import qa_v03 as q3  # noqa: E402  (shared helpers live next to this script)

TOKEN_DIAL_ROOT = SCRIPT_PATH.parents[1]
DEFAULT_OUT_ROOT = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.4"
VERSION = "1.0"

HUB_ROWS = ["display", "sound", "haptics", "focus", "system", "pair"]
SUBPAGE_COUNTS = {"display": 4, "sound": 4, "haptics": 2, "focus": 3, "system": 4, "pair": 2}
TABS = ["pulse", "ledger", "log"]
PHASE_NAMES = ["normal", "pace", "warn80", "crit95", "over", "stale", "offline"]
BATTERY_CYCLE = ["USB", "82", "12", "4"]
POWER_PREVIEW_CLASSES = ("aod", "sleep", "dim")

MAIN_SCREEN_MAX_NONBLACK_RATIO = 0.28
DARK_SCREEN_NONBLACK_RATIO = 0.06
DIM_MAIN_LUMINANCE_HINT = 8.0
POWER_WAKE_MAX_TAPS = 3
POWER_SAME_SCREEN_MAX_CHANGED_RATIO = 0.35
HIGHLIGHT_GREEN_MIN = 140
ACCENT_CENTROID_MIN_PIXELS = 30

REQUIRED_SCREENSHOTS = [
    "main_normal_en.png",
    "main_pace_en.png",
    "main_warn80_en.png",
    "main_crit95_en.png",
    "main_over_en.png",
    "hub.png",
    "hub_row2.png",
    "subpage_system.png",
    "subpage_system_zh.png",
    "main_zh.png",
    "subpage_display_zh.png",
    "subpage_display_large.png",
    "main_large.png",
    "main_lowbattery_4.png",
    "aod.png",
    "after_aod_wake.png",
    "sleep.png",
    "detail_pulse.png",
    "detail_ledger.png",
    "detail_log.png",
    "subpage_display_en.png",
    "subpage_sound_en.png",
    "subpage_haptics_en.png",
    "subpage_focus_en.png",
    "subpage_system_en.png",
    "subpage_pair_en.png",
    "final_main_en.png",
]
OPTIONAL_SCREENSHOTS = [
    "dim.png",
    "after_dim_wake.png",
    "after_sleep_wake.png",
    "subpage_system_battery4.png",
    "detail_log_zh.png",
]


# ---------------------------------------------------------------------------
# Pure helpers (unit-testable without device)
# ---------------------------------------------------------------------------


def probe_summary(probe: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "tag", "width", "height", "nonblack_ratio", "mean_luminance",
        "unique_colors", "green_pixels", "sha256",
    )
    return {key: probe.get(key) for key in keys if key in probe}


def detect_v04_source(project: Path) -> dict[str, Any]:
    """Detect v0.4 runtime markers / files (comments stripped)."""
    runtime = project / "components" / "app_game_runtime" / "app_game_runtime.c"
    code = q3.strip_c_comments(q3.read_text(runtime)) if runtime.is_file() else ""
    markers: list[str] = []
    for token in (
        "av_ui_state_init",
        "av_main_screen_draw_ui",
        "av_detail_draw",
        "av_hub_draw_ui",
        "av_subpage_draw_ui",
        "av_power_draw",
    ):
        if token in code:
            markers.append(f"app_game_runtime.c:{token}")
    expected_files = [
        "av_ui_state.c", "av_detail_screen.c", "av_hub_screen.c",
        "av_power_view.c", "av_font_data_cjk.c",
    ]
    present = {
        name: (project / "components" / "app_game_runtime" / name).is_file()
        for name in expected_files
    }
    return {
        "supported": bool(markers),
        "markers": markers,
        "expected_files_present": present,
        "files_checked": [str(runtime)],
        "method": "runtime source markers for v0.4 UI modules (comments stripped)",
    }


def phase_align_steps(best_sample_index: int, scanned_taps: int = 6, phase_count: int = 7) -> int:
    """Additional taps to reach the best sample after scanning the cycle."""
    return (int(best_sample_index) - int(scanned_taps)) % int(phase_count)


def highlight_centroid(
    rgb: bytes, width: int, height: int,
    *, y_min: int = 70, y_max: int = 430,
) -> tuple[float | None, int]:
    """Vertical centroid of signal-green highlight pixels in the content area.

    Used to detect whether a subpage up/down swipe moved the selected row down
    (next row) or up (previous row) without OCR.  Returns (centroid_y, pixels).
    """
    r_ch = rgb[0::3]
    g_ch = rgb[1::3]
    b_ch = rgb[2::3]
    total = 0
    ysum = 0
    lo = max(0, int(y_min))
    hi = min(height, int(y_max))
    for y in range(lo, hi):
        base = y * width
        row_r = r_ch[base:base + width]
        row_g = g_ch[base:base + width]
        row_b = b_ch[base:base + width]
        cnt = 0
        for r, g, b in zip(row_r, row_g, row_b):
            if g >= HIGHLIGHT_GREEN_MIN and g - r >= 25 and g - b >= 45:
                cnt += 1
        if cnt:
            total += cnt
            ysum += cnt * y
    if total < ACCENT_CENTROID_MIN_PIXELS:
        return None, total
    return round(ysum / total, 2), total


def classify_power_screen(metrics: dict[str, Any], base: dict[str, Any] | None) -> str:
    """Classify a probe as sleep / aod / dim / active using image metrics."""
    ratio = float(metrics.get("nonblack_ratio") or 0.0)
    lum = float(metrics.get("mean_luminance") or 0.0)
    if ratio < 0.004:
        return "sleep"
    if ratio < 0.09 and lum < 35.0:
        return "aod"
    if base:
        base_ratio = float(base.get("nonblack_ratio") or 0.0)
        base_lum = float(base.get("mean_luminance") or 0.0)
        if (
            ratio < 0.32
            and lum < max(4.0, base_lum * 0.80)
            and (base_ratio <= 0.0 or ratio <= base_ratio * 1.05)
        ):
            return "dim"
    return "active"


class NavTracker:
    """Expected v0.4 UI state driven by the navigation spec (POLISH_V0.4 §2)."""

    def __init__(self) -> None:
        self.screen = "MAIN"
        self.tab = "pulse"
        self.hub_row = 0
        self.subpage: str | None = None
        self.sub_row = 0
        self.phase_idx = 0
        self.provider_idx = 0
        self.lang = "en"
        self.large_type = False
        self.battery_demo = "USB"
        self.power = "ACTIVE"
        self.power_wake_pending = False
        self.sub_down_is_next: bool | None = None

    def phase_name(self) -> str:
        return PHASE_NAMES[self.phase_idx % len(PHASE_NAMES)]

    def snapshot(self) -> dict[str, Any]:
        return {
            "screen": self.screen,
            "tab": self.tab,
            "hub_row": self.hub_row,
            "subpage": self.subpage,
            "sub_row": self.sub_row,
            "phase": self.phase_name(),
            "phase_idx": self.phase_idx,
            "provider_idx": self.provider_idx,
            "lang": self.lang,
            "large_type": self.large_type,
            "battery_demo": self.battery_demo,
            "power": self.power,
            "power_wake_pending": self.power_wake_pending,
            "sub_down_is_next": self.sub_down_is_next,
        }

    def assume_main(self) -> None:
        self.screen = "MAIN"
        self.subpage = None
        self.sub_row = 0
        self.power_wake_pending = False
        if self.power != "ACTIVE":
            self.power = "ACTIVE"

    def _adjust(self, direction: int) -> None:
        page = self.subpage
        row = self.sub_row
        if page == "system":
            if row == 0:
                self.lang = "zh" if self.lang == "en" else "en"
            elif row == 1:
                idx = BATTERY_CYCLE.index(self.battery_demo)
                self.battery_demo = BATTERY_CYCLE[(idx + direction) % len(BATTERY_CYCLE)]
            elif row == 2:
                self.power = "PREVIEW"
                self.power_wake_pending = True
        elif page == "display" and row == 1:
            self.large_type = not self.large_type

    def apply(self, gesture_name: str) -> None:
        if self.power_wake_pending:
            # Pointer down on any screen while power != ACTIVE wakes and is swallowed.
            self.power_wake_pending = False
            self.power = "ACTIVE"
            return
        if self.screen == "MAIN":
            if gesture_name == "tap":
                self.phase_idx = (self.phase_idx + 1) % len(PHASE_NAMES)
            elif gesture_name == "swipe_right":
                self.provider_idx = (self.provider_idx + 1) % 3
            elif gesture_name == "swipe_left":
                self.provider_idx = (self.provider_idx - 1) % 3
            elif gesture_name == "swipe_down":
                self.screen = "HUB"
            elif gesture_name in ("swipe_up", "long_press"):
                self.screen = "DETAIL"
                self.tab = "pulse"
        elif self.screen == "DETAIL":
            if gesture_name in ("tap", "swipe_right"):
                self.tab = TABS[(TABS.index(self.tab) + 1) % len(TABS)]
            elif gesture_name == "swipe_left":
                self.tab = TABS[(TABS.index(self.tab) - 1) % len(TABS)]
            elif gesture_name in ("swipe_down", "long_press"):
                self.screen = "MAIN"
        elif self.screen == "HUB":
            if gesture_name == "swipe_right":
                self.hub_row = (self.hub_row + 1) % len(HUB_ROWS)
            elif gesture_name == "swipe_left":
                self.hub_row = (self.hub_row - 1) % len(HUB_ROWS)
            elif gesture_name == "tap":
                self.subpage = HUB_ROWS[self.hub_row]
                self.sub_row = 0
                self.screen = "SUBPAGE"
            elif gesture_name in ("swipe_up", "swipe_down", "long_press"):
                self.screen = "MAIN"
        elif self.screen == "SUBPAGE":
            page = self.subpage or "display"
            count = SUBPAGE_COUNTS[page]
            if gesture_name == "tap":
                self._adjust(1)
            elif gesture_name == "swipe_right":
                self._adjust(1)
            elif gesture_name == "swipe_left":
                self._adjust(-1)
            elif gesture_name == "swipe_down":
                sign = 1 if self.sub_down_is_next is not False else -1
                self.sub_row = (self.sub_row + sign) % count
            elif gesture_name == "swipe_up":
                sign = 1 if self.sub_down_is_next is not False else -1
                self.sub_row = (self.sub_row - sign) % count
            elif gesture_name == "long_press":
                self.screen = "HUB"
                self.subpage = None
                self.sub_row = 0


# ---------------------------------------------------------------------------
# Device flow wrapper
# ---------------------------------------------------------------------------


class DeviceFlow:
    def __init__(
        self,
        driver: q3.DeviceDriver,
        *,
        out: Path,
        logs_dir: Path,
        logger: q3.Logger,
        args: argparse.Namespace,
        result: dict[str, Any],
    ) -> None:
        self.driver = driver
        self.out = out
        self.logs_dir = logs_dir
        self.logger = logger
        self.args = args
        self.result = result
        self.tracker = NavTracker()
        self.current_step: dict[str, Any] | None = None
        self.power_base_metrics: dict[str, Any] | None = None
        self.power_base_rgb: bytes | None = None

    # -- low level ---------------------------------------------------------
    def gesture_raw(self, name: str, reason: str) -> dict[str, Any]:
        entry = self.driver.inject_gesture(name, reason)
        self.result["gesture_log"].append(entry)
        if self.current_step is not None:
            self.current_step.setdefault("gesture_operation_ids", []).append(entry.get("operation_id"))
        return entry

    def gesture(self, name: str, reason: str) -> dict[str, Any]:
        entry = self.gesture_raw(name, reason)
        self.tracker.apply(name)
        return entry

    def raw_long_press(self, reason: str) -> dict[str, Any]:
        """Wall-clock hold via raw pointer/v1 RPC (phase0 down, phase2 up)."""
        hold = max(0.0, float(self.args.long_press_hold))
        seq_down = int(time.monotonic_ns() & 0xFFFFFFFF)
        seq_up = (seq_down + 1) & 0xFFFFFFFF
        px, py = 239, 239
        t_down = time.monotonic()
        try:
            down = self.driver.raw_pointer(0, px, py, seq_down, reason=reason + " (down)")
        except Exception:
            try:
                self.driver.raw_pointer(
                    2, px, py, (seq_up + 1) & 0xFFFFFFFF,
                    reason="safety pointer release after down failure",
                )
            except Exception as safety_error:  # noqa: BLE001
                self.logger.warn(f"safety pointer release failed: {safety_error}")
            raise
        t_down_done = time.monotonic()
        try:
            time.sleep(hold)
            t_up = time.monotonic()
            up = self.driver.raw_pointer(2, px, py, seq_up, reason=reason + " (up)")
            t_up_done = time.monotonic()
        except Exception:
            try:
                self.driver.raw_pointer(
                    2, px, py, (seq_down + 2) & 0xFFFFFFFF,
                    reason="safety pointer release after failed hold",
                )
            except Exception as safety_error:  # noqa: BLE001
                self.logger.warn(f"safety pointer release failed: {safety_error}")
            raise
        time.sleep(max(0.0, float(self.args.hold_settle)))
        self.result["raw_pointer_log"].extend([down, up])
        gap_ms = round((t_up - t_down_done) * 1000.0, 2)
        total_wall_ms = round((t_up_done - t_down) * 1000.0, 2)
        rec = {
            "reason": reason,
            "method": "raw_pointer_rpc_hold",
            "ok": bool(down.get("ok") and up.get("ok")),
            "operation_id": down.get("operation_id"),
            "down_operation_id": down.get("operation_id"),
            "up_operation_id": up.get("operation_id"),
            "pointer": {"x": px, "y": py, "sequences": [seq_down, seq_up]},
            "hold_seconds_requested": hold,
            "gap_after_down_ms": gap_ms,
            "total_wall_ms": total_wall_ms,
            "down_wall_ms": down.get("wall_ms"),
            "up_wall_ms": up.get("wall_ms"),
            "down_duration_ms": down.get("duration_ms"),
            "up_duration_ms": up.get("duration_ms"),
            "steps": [
                {
                    "phase": down.get("pointer", {}).get("phase"),
                    "operation_id": down.get("operation_id"),
                    "wall_ms": down.get("wall_ms"),
                    "duration_ms": down.get("duration_ms"),
                    "status": down.get("status"),
                    "ok": down.get("ok"),
                },
                {
                    "phase": up.get("pointer", {}).get("phase"),
                    "operation_id": up.get("operation_id"),
                    "wall_ms": up.get("wall_ms"),
                    "duration_ms": up.get("duration_ms"),
                    "status": up.get("status"),
                    "ok": up.get("ok"),
                },
            ],
        }
        self.result["raw_long_presses"].append(rec)
        self.logger.info(
            f"raw long press ({reason}): down_op={down.get('operation_id')} "
            f"up_op={up.get('operation_id')} hold={hold}s gap_ms={gap_ms} total_wall_ms={total_wall_ms}"
        )
        self.tracker.apply("long_press")
        return rec

    def capture(self, out_name: str, gestures: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        entry = self.driver.capture(
            provider="token_dial",
            phase=self.tracker.phase_name(),
            out_name=out_name,
            gestures=gestures or [],
            kind="v04",
        )
        self.result["screenshots"].append(entry)
        if self.current_step is not None:
            self.current_step.setdefault("screenshots", []).append(entry.get("file"))
        return entry

    def probe(self, tag: str) -> dict[str, Any]:
        target = (self.logs_dir / f"{tag}.png").resolve()
        if target.exists():
            target.unlink()
        res = self.driver.ctl_screenshot(target)
        if not res["ok"]:
            raise q3.DeviceFlowError(
                f"probe screenshot {tag} failed: "
                + q3.excerpt(str(res.get("stderr_tail") or res.get("stdout_tail")), 300)
            )
        w, h, rgb = q3.decode_png_rgb(target)
        metrics = q3.analyze_rgb(w, h, rgb)
        green = q3.count_signal_green_pixels(rgb)
        info = {
            "tag": tag,
            "width": w,
            "height": h,
            "nonblack_ratio": metrics.get("nonblack_ratio"),
            "mean_luminance": metrics.get("mean_luminance"),
            "unique_colors": metrics.get("unique_colors"),
            "green_pixels": green,
            "sha256": q3.sha256_file(target),
        }
        self.result.setdefault("probes", []).append(info)
        self.logger.info(
            f"probe {tag}: {w}x{h} nonblack={info['nonblack_ratio']:.4f} "
            f"lum={info['mean_luminance']:.2f} colors={info['unique_colors']} green={green}"
        )
        return {**info, "rgb": rgb, "metrics": metrics, "path": str(target)}

    # -- navigation helpers ------------------------------------------------
    def next_row_gesture(self) -> str:
        return "swipe_down" if self.tracker.sub_down_is_next is not False else "swipe_up"

    def prev_row_gesture(self) -> str:
        return "swipe_up" if self.tracker.sub_down_is_next is not False else "swipe_down"

    def go_hub_row(self, target: int, reason: str = "HUB row") -> None:
        if self.tracker.screen != "HUB":
            raise q3.DeviceFlowError(f"cannot move hub row: screen={self.tracker.screen}")
        target = int(target) % len(HUB_ROWS)
        right = (target - self.tracker.hub_row) % len(HUB_ROWS)
        left = (self.tracker.hub_row - target) % len(HUB_ROWS)
        if right <= left:
            for _ in range(right):
                current = self.tracker.hub_row
                self.gesture("swipe_right", f"{reason}: hub_row {current}->{(current + 1) % len(HUB_ROWS)}")
        else:
            for _ in range(left):
                current = self.tracker.hub_row
                self.gesture("swipe_left", f"{reason}: hub_row {current}->{(current - 1) % len(HUB_ROWS)}")

    def move_sub_row_to(self, target: int, reason: str = "SUBPAGE row") -> None:
        if self.tracker.screen != "SUBPAGE" or not self.tracker.subpage:
            raise q3.DeviceFlowError(f"cannot move sub_row: screen={self.tracker.screen}")
        count = SUBPAGE_COUNTS[self.tracker.subpage]
        target = int(target) % count
        fwd = (target - self.tracker.sub_row) % count
        back = (self.tracker.sub_row - target) % count
        if fwd <= back:
            for _ in range(fwd):
                current = self.tracker.sub_row
                self.gesture(self.next_row_gesture(), f"{reason}: sub_row {current}->{(current + 1) % count}")
        else:
            for _ in range(back):
                current = self.tracker.sub_row
                self.gesture(self.prev_row_gesture(), f"{reason}: sub_row {current}->{(current - 1) % count}")

    def recover_to_main(self, reason: str, max_steps: int = 8) -> dict[str, Any]:
        """Heuristic return to MAIN using nonblack-ratio probes only."""
        last: dict[str, Any] | None = None
        for attempt in range(max_steps):
            probe = self.probe(f"recover_main_{self._probe_counter()}")
            last = probe
            ratio = float(probe["nonblack_ratio"])
            lum = float(probe["mean_luminance"])
            if ratio < DARK_SCREEN_NONBLACK_RATIO or (ratio < MAIN_SCREEN_MAX_NONBLACK_RATIO and lum < DIM_MAIN_LUMINANCE_HINT):
                self.gesture("tap", f"{reason}: wake dark power view attempt {attempt + 1}")
                continue
            if ratio < MAIN_SCREEN_MAX_NONBLACK_RATIO:
                self.tracker.assume_main()
                return {
                    "ok": True,
                    "attempt": attempt + 1,
                    "probe": probe_summary(probe),
                    "screen_guess": "main",
                }
            if attempt % 2 == 0:
                self.gesture("swipe_down", f"{reason}: non-main probe -> MAIN/HUB attempt {attempt + 1}")
            else:
                self.raw_long_press(f"{reason}: non-main probe -> HUB/MAIN attempt {attempt + 1}")
        return {
            "ok": False,
            "attempt": max_steps,
            "last_probe": probe_summary(last) if last else None,
            "reason": "could not confirm MAIN via nonblack ratio probe",
        }

    def _probe_counter(self) -> int:
        return len(self.result.get("probes") or [])


def run_step(
    flow: DeviceFlow,
    name: str,
    func: Any,
    *,
    required: bool = True,
) -> bool:
    logger = flow.logger
    step: dict[str, Any] = {
        "name": name,
        "required": bool(required),
        "started_at": q3.iso_now(),
        "ok": False,
        "status": "running",
    }
    flow.current_step = step
    g0 = len(flow.result["gesture_log"])
    r0 = len(flow.result["raw_long_presses"])
    s0 = len(flow.result["screenshots"])
    t0 = time.monotonic()
    logger.info(f"step {name}: start")
    detail: Any = None
    try:
        detail = func()
        step["ok"] = True
        step["status"] = "pass"
    except Exception as error:  # noqa: BLE001 - every step is fault-tolerant
        step["ok"] = False
        step["status"] = "fail"
        step["error"] = f"{type(error).__name__}: {error}"
        logger.fail(f"step {name}: {step['error']}")
        entry = {"step": name, "detail": str(error)}
        if required:
            flow.result["failures"].append(entry)
        else:
            flow.result["warnings"].append(entry)
    finally:
        flow.current_step = None
        step["elapsed_seconds"] = round(time.monotonic() - t0, 2)
        step["gestures"] = [
            {
                "seq": g.get("seq"),
                "name": g.get("name"),
                "reason": g.get("reason"),
                "operation_id": g.get("operation_id"),
                "ok": g.get("ok"),
                "wall_ms": g.get("wall_ms"),
                "duration_ms": g.get("duration_ms"),
            }
            for g in flow.result["gesture_log"][g0:]
        ]
        step["raw_long_presses"] = [
            {
                "reason": r.get("reason"),
                "down_operation_id": r.get("down_operation_id"),
                "up_operation_id": r.get("up_operation_id"),
                "ok": r.get("ok"),
                "hold_seconds_requested": r.get("hold_seconds_requested"),
                "gap_after_down_ms": r.get("gap_after_down_ms"),
                "total_wall_ms": r.get("total_wall_ms"),
            }
            for r in flow.result["raw_long_presses"][r0:]
        ]
        step["screenshots"] = [e.get("file") for e in flow.result["screenshots"][s0:]]
        if detail is not None:
            step["detail"] = detail
        flow.result["steps"].append(step)
    if step["ok"]:
        logger.ok(f"step {name}: PASS ({step['elapsed_seconds']}s)")
    return bool(step["ok"])


def decode_capture(flow: DeviceFlow, entry: dict[str, Any]) -> tuple[int, int, bytes, dict[str, Any]]:
    target = flow.out / entry["file"]
    w, h, rgb = q3.decode_png_rgb(target)
    return w, h, rgb, q3.analyze_rgb(w, h, rgb)


# ---------------------------------------------------------------------------
# Device v0.4 steps
# ---------------------------------------------------------------------------


def step_align_start(flow: DeviceFlow) -> dict[str, Any]:
    gestures = 0
    last: dict[str, Any] | None = None
    for attempt in range(8):
        probe = flow.probe(f"start_probe_{attempt}")
        last = probe
        ratio = float(probe["nonblack_ratio"])
        lum = float(probe["mean_luminance"])
        if ratio < DARK_SCREEN_NONBLACK_RATIO or (
            ratio < MAIN_SCREEN_MAX_NONBLACK_RATIO and lum < DIM_MAIN_LUMINANCE_HINT
        ):
            flow.gesture("tap", f"start alignment {attempt + 1}: wake dark power view")
            gestures += 1
            continue
        if ratio < MAIN_SCREEN_MAX_NONBLACK_RATIO:
            flow.tracker.assume_main()
            flow.tracker.hub_row = 0
            info = {
                "ok": True,
                "method": "nonblack ratio probe (MAIN < 0.28; dark power view woken first)",
                "attempt": attempt + 1,
                "probe": probe_summary(probe),
                "gestures_applied": gestures,
            }
            flow.result["start_alignment"] = info
            flow.logger.info(
                f"start alignment: MAIN assumed at probe {attempt + 1} "
                f"nonblack={ratio:.4f} lum={lum:.2f}"
            )
            return info
        if attempt % 2 == 0:
            flow.gesture("swipe_down", f"start alignment {attempt + 1}: non-main -> MAIN/HUB")
        else:
            flow.raw_long_press(f"start alignment {attempt + 1}: non-main -> HUB/MAIN")
        gestures += 1
    info = {
        "ok": False,
        "reason": "could not confirm MAIN via nonblack ratio probe in 8 attempts",
        "last_probe": probe_summary(last) if last else None,
        "gestures_applied": gestures,
    }
    flow.result["start_alignment"] = info
    raise q3.DeviceFlowError(info["reason"])


def step_align_phase_normal(flow: DeviceFlow) -> dict[str, Any]:
    green: list[int] = []
    first = flow.probe("phase_scan_0")
    green.append(int(first["green_pixels"]))
    for i in range(1, 7):
        flow.gesture("tap", f"phase scan {i}/6: sample next phase")
        probe = flow.probe(f"phase_scan_{i}")
        green.append(int(probe["green_pixels"]))
    best = max(range(len(green)), key=lambda idx: green[idx])
    steps = phase_align_steps(best, 6, 7)
    for k in range(steps):
        flow.gesture("tap", f"phase align NORMAL (best sample {best}) tap {k + 1}/{steps}")
    flow.tracker.phase_idx = 0
    verify = flow.probe("phase_verify_normal")
    max_green = max(green)
    verify_green = int(verify["green_pixels"])
    verify_ok = verify_green >= max(100, int(max_green * 0.5))
    info = {
        "ok": bool(verify_ok),
        "method": "7-sample tap cycle; NORMAL = argmax signal-green pixels",
        "green_pixels": green,
        "normal_sample_index": best,
        "taps_scanned": 6,
        "taps_align": steps,
        "verified_green_pixels": verify_green,
        "verify_ok": verify_ok,
        "verify_nonblack_ratio": verify["nonblack_ratio"],
    }
    flow.result["phase_alignment"] = info
    if not verify_ok:
        raise q3.DeviceFlowError(
            f"NORMAL phase verification failed: green={verify_green} max={max_green}"
        )
    return info


def step_main_phases(flow: DeviceFlow) -> dict[str, Any]:
    files: list[str] = []
    entry = flow.capture("main_normal_en.png")
    files.append(entry["file"])
    prev = "normal"
    for label, filename in (
        ("pace", "main_pace_en.png"),
        ("warn80", "main_warn80_en.png"),
        ("crit95", "main_crit95_en.png"),
        ("over", "main_over_en.png"),
    ):
        gesture = flow.gesture("tap", f"MAIN EN {prev} -> {label}")
        entry = flow.capture(filename, [gesture])
        files.append(entry["file"])
        prev = label
    for label in ("stale", "offline", "normal"):
        flow.gesture("tap", f"MAIN EN {prev} -> {label} (restore NORMAL wrap)")
        prev = label
    flow.tracker.phase_idx = 0
    return {"files": files, "restored_phase": flow.tracker.phase_name()}


def calibrate_subpage_direction(flow: DeviceFlow, entry: dict[str, Any]) -> dict[str, Any]:
    """Discover whether swipe_down selects the next or previous subpage row.

    Starting at sub_row=0, after one swipe_down the selection is row1 (next)
    or row3 (previous, wrap) and after two swipes it is row2 in both cases.
    Comparing highlight-centroid y after swipe 1 vs swipe 2 distinguishes the
    two directions.  Four consecutive swipe_down gestures wrap back to row 0.
    """
    forced = str(getattr(flow.args, "subpage_next_swipe", "auto"))
    if forced in ("down", "up"):
        down_next = forced == "down"
        flow.tracker.sub_down_is_next = down_next
        flow.tracker.sub_row = 0
        info = {
            "ok": True,
            "method": "cli_forced",
            "down_is_next": down_next,
            "swipe_down_selects": "next" if down_next else "previous",
            "centroid_y": [None, None, None, None],
            "centroid_pixels": [0, 0, 0, 0],
        }
        flow.logger.info(f"subpage row direction forced by CLI: {info['swipe_down_selects']}")
        return info

    target = flow.out / entry["file"]
    w, h, rgb = q3.decode_png_rgb(target)
    y0, c0 = highlight_centroid(rgb, w, h)
    ys: list[float | None] = [y0, None, None, None]
    counts: list[int] = [c0, 0, 0, 0]
    for k in (1, 2):
        flow.gesture_raw("swipe_down", f"subpage direction calibration swipe_down {k}/4")
        probe = flow.probe(f"subpage_cal_step{k}")
        y, c = highlight_centroid(probe["rgb"], probe["width"], probe["height"])
        ys[k] = y
        counts[k] = c
    # Two more swipe_down gestures wrap the 4-row page back to sub_row=0 for
    # both directions (+2 or -2 mod 4 == 2 -> from row2 wraps to row0).
    flow.gesture_raw("swipe_down", "subpage direction calibration swipe_down 3/4")
    flow.gesture_raw("swipe_down", "subpage direction calibration swipe_down 4/4 (wrap row0)")
    flow.tracker.sub_row = 0

    y1, y2 = ys[1], ys[2]
    if y1 is not None and y2 is not None and abs(y1 - y2) >= 2.0:
        down_next = y1 < y2
        method = "highlight_centroid"
    else:
        down_next = True
        method = "assumed_down_is_next (centroid unavailable)"
    flow.tracker.sub_down_is_next = down_next
    info = {
        "ok": method == "highlight_centroid",
        "method": method,
        "down_is_next": down_next,
        "swipe_down_selects": "next" if down_next else "previous",
        "centroid_y": ys,
        "centroid_pixels": counts,
    }
    flow.logger.info(
        f"subpage row direction calibration: {info['swipe_down_selects']} "
        f"(y1={y1} y2={y2} method={method})"
    )
    return info


def step_hub_system(flow: DeviceFlow) -> dict[str, Any]:
    flow.gesture("swipe_down", "MAIN EN -> HUB (row0 default)")
    hub = flow.capture("hub.png")
    flow.gesture("swipe_right", "HUB row0 -> row1 SOUND")
    flow.gesture("swipe_right", "HUB row1 -> row2 HAPTICS")
    row2 = flow.capture("hub_row2.png")
    flow.gesture("swipe_right", "HUB row2 -> row3 FOCUS")
    flow.gesture("swipe_right", "HUB row3 -> row4 SYSTEM")
    flow.gesture("tap", "HUB open SYSTEM subpage row0")
    sys_entry = flow.capture("subpage_system.png")
    calibration = calibrate_subpage_direction(flow, sys_entry)
    flow.result["subpage_calibration"] = calibration
    return {
        "files": [hub["file"], row2["file"], sys_entry["file"]],
        "hub_row": flow.tracker.hub_row,
        "sub_row": flow.tracker.sub_row,
        "calibration": calibration,
    }


def step_switch_zh(flow: DeviceFlow) -> dict[str, Any]:
    gesture = flow.gesture("tap", "SYSTEM row0 language EN -> ZH")
    zh_entry = flow.capture("subpage_system_zh.png", [gesture])
    long_press = flow.raw_long_press("SUBPAGE SYSTEM long press -> HUB (raw pointer hold)")
    flow.gesture("swipe_up", "HUB -> MAIN (ZH)")
    main_zh = flow.capture("main_zh.png")
    return {
        "files": [zh_entry["file"], main_zh["file"]],
        "lang": flow.tracker.lang,
        "long_press_operation_id": long_press.get("down_operation_id"),
    }


def step_display_large(flow: DeviceFlow) -> dict[str, Any]:
    flow.gesture("swipe_down", "MAIN ZH -> HUB (row4 SYSTEM retained)")
    flow.go_hub_row(0, "DISPLAY: HUB -> row0")
    flow.gesture("tap", "HUB open DISPLAY row0")
    disp0 = flow.capture("subpage_display_zh.png")
    g_row = flow.gesture(flow.next_row_gesture(), "DISPLAY row0 -> row1 (large type row)")
    g_toggle = flow.gesture("tap", "DISPLAY row1 toggle large_type ON")
    large = flow.capture("subpage_display_large.png", [g_row, g_toggle])
    flow.raw_long_press("SUBPAGE DISPLAY long press -> HUB")
    flow.gesture("swipe_up", "HUB -> MAIN (ZH large type)")
    main_large = flow.capture("main_large.png")
    return {
        "files": [disp0["file"], large["file"], main_large["file"]],
        "large_type": flow.tracker.large_type,
        "sub_row": flow.tracker.sub_row,
    }


def step_restore_lowbattery(flow: DeviceFlow) -> dict[str, Any]:
    # Restore large_type OFF (DISPLAY row1) while still ZH.
    flow.gesture("swipe_down", "MAIN ZH large -> HUB (row0 DISPLAY)")
    flow.gesture("tap", "HUB open DISPLAY row0")
    flow.move_sub_row_to(1, "DISPLAY restore: row0 -> row1")
    flow.gesture("tap", "DISPLAY row1 toggle large_type OFF")
    flow.raw_long_press("SUBPAGE DISPLAY long press -> HUB")
    flow.go_hub_row(4, "battery: HUB -> SYSTEM row4")
    flow.gesture("tap", "HUB open SYSTEM row0")
    flow.gesture("tap", "SYSTEM row0 language ZH -> EN")
    flow.move_sub_row_to(1, "battery: SYSTEM row0 -> row1 battery demo")
    steps = (BATTERY_CYCLE.index("4") - BATTERY_CYCLE.index(flow.tracker.battery_demo)) % len(BATTERY_CYCLE)
    for k in range(steps):
        flow.gesture("tap", f"SYSTEM row1 battery demo tap {k + 1}/{steps} -> 4%")
    b4 = flow.capture("subpage_system_battery4.png")
    flow.raw_long_press("SUBPAGE SYSTEM long press -> HUB (battery 4%)")
    flow.gesture("swipe_up", "HUB -> MAIN (EN, battery 4%)")
    low = flow.capture("main_lowbattery_4.png")
    return {
        "files": [b4["file"], low["file"]],
        "lang": flow.tracker.lang,
        "large_type": flow.tracker.large_type,
        "battery_demo": flow.tracker.battery_demo,
    }


def wake_from_preview(
    flow: DeviceFlow,
    base_metrics: dict[str, Any],
    tag: str,
    reason: str,
    max_taps: int = POWER_WAKE_MAX_TAPS,
) -> dict[str, Any]:
    taps: list[dict[str, Any]] = []
    probe: dict[str, Any] | None = None
    cls = None
    ok = False
    for attempt in range(max_taps):
        flow.tracker.power = "PREVIEW"
        flow.tracker.power_wake_pending = True
        gesture = flow.gesture("tap", f"{reason} attempt {attempt + 1}")
        taps.append({
            "seq": gesture.get("seq"),
            "operation_id": gesture.get("operation_id"),
            "wall_ms": gesture.get("wall_ms"),
            "duration_ms": gesture.get("duration_ms"),
        })
        probe = flow.probe(f"{tag}_{attempt + 1}")
        cls = classify_power_screen(probe["metrics"], base_metrics)
        if cls == "active":
            ok = True
            break
    flow.tracker.power = "ACTIVE" if ok else "PREVIEW"
    flow.tracker.power_wake_pending = not ok
    return {"ok": ok, "taps": taps, "probe": probe, "class": cls}


def ensure_power_active(
    flow: DeviceFlow,
    base_metrics: dict[str, Any],
    tag: str,
    reason: str,
) -> dict[str, Any]:
    probe = flow.probe(f"{tag}_check")
    cls = classify_power_screen(probe["metrics"], base_metrics)
    if cls == "active":
        flow.tracker.power = "ACTIVE"
        flow.tracker.power_wake_pending = False
        return {"ok": True, "initial_class": cls, "taps": [], "probe": probe_summary(probe)}
    wake = wake_from_preview(flow, base_metrics, tag, reason)
    return {
        "ok": wake["ok"],
        "initial_class": cls,
        "taps": wake["taps"],
        "probe": probe_summary(wake["probe"]) if wake.get("probe") else None,
        "class_after": wake["class"],
    }


def step_power_probe(flow: DeviceFlow) -> dict[str, Any]:
    flow.gesture("swipe_down", "MAIN EN -> HUB (row4 SYSTEM retained)")
    flow.go_hub_row(4, "power: HUB -> SYSTEM row4")
    flow.gesture("tap", "HUB open SYSTEM row0")
    flow.move_sub_row_to(2, "power: SYSTEM row0 -> row2 power mode")
    base = flow.probe("power_base_active")
    flow.power_base_metrics = base["metrics"]
    flow.power_base_rgb = base["rgb"]
    pp: dict[str, Any] = {
        "base": probe_summary(base),
        "probes": {},
        "directions": {},
        "captured": {},
    }
    flow.result["power_preview"] = pp
    probe_classes: dict[int, str] = {}
    for sign, gname in ((1, "tap"), (-1, "swipe_left")):
        label = "plus" if sign > 0 else "minus"
        gesture = flow.gesture(gname, f"SYSTEM row2 power mode probe direction {sign:+d}")
        probe = flow.probe(f"power_probe_{label}")
        cls = classify_power_screen(probe["metrics"], flow.power_base_metrics)
        probe_classes[sign] = cls
        info: dict[str, Any] = {
            "direction": sign,
            "gesture": gname,
            "gesture_seq": gesture.get("seq"),
            "gesture_operation_id": gesture.get("operation_id"),
            "preview_class": cls,
            "probe": probe_summary(probe),
        }
        if cls == "active":
            flow.tracker.power = "ACTIVE"
            flow.tracker.power_wake_pending = False
            info["wake_ok"] = True
            info["wake_taps"] = []
        else:
            flow.tracker.power = "PREVIEW"
            flow.tracker.power_wake_pending = True
            wake = wake_from_preview(
                flow, flow.power_base_metrics, f"power_wake_{label}",
                f"wake from {cls} preview after probe dir {sign:+d}",
            )
            info["wake_ok"] = bool(wake["ok"])
            info["wake_taps"] = wake["taps"]
            info["wake_class"] = wake["class"]
            info["wake_probe"] = probe_summary(wake["probe"]) if wake.get("probe") else None
            if wake["ok"] and wake.get("probe") and flow.power_base_rgb is not None:
                wake_probe = wake["probe"]
                diff = q3.compare_rgb(
                    wake_probe["width"], wake_probe["height"], wake_probe["rgb"], flow.power_base_rgb
                )
                info["wake_diff_vs_base_changed_ratio"] = diff.get("changed_pixel_ratio")
                info["wake_same_screen_estimate"] = (
                    diff.get("changed_pixel_ratio", 1.0) < POWER_SAME_SCREEN_MAX_CHANGED_RATIO
                )
            if not wake["ok"]:
                pp["probes"][str(sign)] = info
                flow.result["power_preview"] = pp
                raise q3.DeviceFlowError(
                    f"could not wake from {cls} preview after probe dir {sign:+d}"
                )
        pp["probes"][str(sign)] = info
        if cls in POWER_PREVIEW_CLASSES and cls not in pp["directions"]:
            pp["directions"][cls] = sign
    flow.result["power_preview"] = pp
    if not pp["directions"]:
        raise q3.DeviceFlowError(
            f"power mode adjust from ACTIVE entered no preview; probe classes={probe_classes}"
        )
    return {"directions": pp["directions"], "probe_classes": probe_classes}


def _capture_preview_reference(
    flow: DeviceFlow, target: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    pp = flow.result.get("power_preview") or {}
    base = flow.power_base_metrics
    if not base:
        raise q3.DeviceFlowError("power base metrics missing (probe step failed)")
    directions = pp.get("directions") or {}
    sign = directions.get(target)
    if sign not in (1, -1):
        return None, {
            "target": target,
            "available": dict(directions),
            "probe_classes": {
                key: (val or {}).get("preview_class") for key, val in (pp.get("probes") or {}).items()
            },
        }
    return {"sign": int(sign)}, None


def _wake_after_capture(
    flow: DeviceFlow,
    base_metrics: dict[str, Any],
    base_rgb: bytes | None,
    *,
    target: str,
    out_name: str,
    expected_active: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Capture a wake tap + post-wake screenshot and validate retention."""
    gesture = flow.gesture("tap", f"wake from {target.upper()} preview (pointer down swallowed)")
    entry = flow.capture(out_name, [gesture])
    w, h, rgb, metrics = decode_capture(flow, entry)
    cls = classify_power_screen(metrics, base_metrics)
    diff = q3.compare_rgb(w, h, rgb, base_rgb) if (base_rgb is not None and (w, h) == (480, 480)) else {}
    changed = diff.get("changed_pixel_ratio", 1.0 if base_rgb is not None else None)
    same_screen = bool(changed is not None and changed < POWER_SAME_SCREEN_MAX_CHANGED_RATIO)
    rec = {
        "file": entry["file"],
        "classified": cls,
        "wake_ok": bool((cls == "active") == expected_active),
        "changed_pixel_ratio_vs_base": changed,
        "same_screen_estimate": same_screen if expected_active else None,
        "nonblack_ratio": metrics.get("nonblack_ratio"),
        "mean_luminance": metrics.get("mean_luminance"),
        "wake_tap_operation_id": gesture.get("operation_id"),
    }
    if cls != "active":
        flow.tracker.power = "PREVIEW"
        flow.tracker.power_wake_pending = True
    else:
        flow.tracker.power = "ACTIVE"
        flow.tracker.power_wake_pending = False
    return rec, metrics


def step_power_capture_aod(flow: DeviceFlow) -> dict[str, Any]:
    base = flow.power_base_metrics
    if not base or flow.power_base_rgb is None:
        raise q3.DeviceFlowError("power base metrics missing (probe step failed)")
    pp = flow.result.get("power_preview") or {}
    mapped, missing = _capture_preview_reference(flow, "aod")
    if missing is not None or mapped is None:
        raise q3.DeviceFlowError(f"AOD preview unreachable from ACTIVE via +/-1 adjust: {missing}")
    ens = ensure_power_active(flow, base, "pre_aod", "wake before AOD capture")
    if not ens["ok"]:
        raise q3.DeviceFlowError(f"not ACTIVE before AOD capture: {ens}")
    sign = int(mapped["sign"])
    gname = "tap" if sign > 0 else "swipe_left"
    gesture = flow.gesture(gname, f"enter AOD power preview from ACTIVE (dir {sign:+d})")
    entry = flow.capture("aod.png", [gesture])
    w, h, rgb, metrics = decode_capture(flow, entry)
    cls = classify_power_screen(metrics, base)
    rec = {
        "sign": sign,
        "file": entry["file"],
        "classified": cls,
        "width": w,
        "height": h,
        "nonblack_ratio": metrics.get("nonblack_ratio"),
        "mean_luminance": metrics.get("mean_luminance"),
        "unique_colors": metrics.get("unique_colors"),
        "enter_operation_id": gesture.get("operation_id"),
    }
    pp.setdefault("captured", {})["aod"] = rec
    if cls != "aod":
        raise q3.DeviceFlowError(f"aod.png classified as {cls}, expected aod")
    wake_rec, _ = _wake_after_capture(
        flow, base, flow.power_base_rgb,
        target="aod", out_name="after_aod_wake.png", expected_active=True,
    )
    pp["after_aod_wake"] = wake_rec
    if wake_rec["classified"] != "active":
        raise q3.DeviceFlowError(
            f"after_aod_wake classified as {wake_rec['classified']}, expected active"
        )
    if not wake_rec["same_screen_estimate"]:
        raise q3.DeviceFlowError(
            "after AOD wake does not resemble SYSTEM subpage base "
            f"(changed_pixel_ratio={wake_rec['changed_pixel_ratio_vs_base']})"
        )
    return {"aod": rec, "after_aod_wake": wake_rec}


def step_power_capture_sleep(flow: DeviceFlow) -> dict[str, Any]:
    base = flow.power_base_metrics
    if not base or flow.power_base_rgb is None:
        raise q3.DeviceFlowError("power base metrics missing (probe step failed)")
    pp = flow.result.get("power_preview") or {}
    mapped, missing = _capture_preview_reference(flow, "sleep")
    if missing is not None or mapped is None:
        raise q3.DeviceFlowError(f"SLEEP preview unreachable from ACTIVE via +/-1 adjust: {missing}")
    ens = ensure_power_active(flow, base, "pre_sleep", "wake before SLEEP capture")
    if not ens["ok"]:
        raise q3.DeviceFlowError(f"not ACTIVE before SLEEP capture: {ens}")
    sign = int(mapped["sign"])
    gname = "tap" if sign > 0 else "swipe_left"
    gesture = flow.gesture(gname, f"enter SLEEP power preview from ACTIVE (dir {sign:+d})")
    entry = flow.capture("sleep.png", [gesture])
    w, h, rgb, metrics = decode_capture(flow, entry)
    cls = classify_power_screen(metrics, base)
    rec = {
        "sign": sign,
        "file": entry["file"],
        "classified": cls,
        "width": w,
        "height": h,
        "nonblack_ratio": metrics.get("nonblack_ratio"),
        "mean_luminance": metrics.get("mean_luminance"),
        "unique_colors": metrics.get("unique_colors"),
        "enter_operation_id": gesture.get("operation_id"),
    }
    pp.setdefault("captured", {})["sleep"] = rec
    if cls != "sleep":
        raise q3.DeviceFlowError(f"sleep.png classified as {cls}, expected sleep (all black)")
    wake_rec, _ = _wake_after_capture(
        flow, base, flow.power_base_rgb,
        target="sleep", out_name="after_sleep_wake.png", expected_active=True,
    )
    pp["after_sleep_wake"] = wake_rec
    if wake_rec["classified"] != "active":
        raise q3.DeviceFlowError(
            f"after_sleep_wake classified as {wake_rec['classified']}, expected active"
        )
    return {"sleep": rec, "after_sleep_wake": wake_rec}


def step_power_capture_dim(flow: DeviceFlow) -> dict[str, Any]:
    base = flow.power_base_metrics
    if not base or flow.power_base_rgb is None:
        raise q3.DeviceFlowError("power base metrics missing (probe step failed)")
    pp = flow.result.get("power_preview") or {}
    mapped, missing = _capture_preview_reference(flow, "dim")
    if missing is not None or mapped is None:
        flow.logger.warn(
            f"dim preview optional and not reachable from ACTIVE via +/-1 adjust: {missing}"
        )
        return {"skipped": True, "reason": "dim not reachable", "missing": missing}
    ens = ensure_power_active(flow, base, "pre_dim", "wake before DIM capture")
    if not ens["ok"]:
        raise q3.DeviceFlowError(f"not ACTIVE before DIM capture: {ens}")
    sign = int(mapped["sign"])
    gname = "tap" if sign > 0 else "swipe_left"
    gesture = flow.gesture(gname, f"enter DIM power preview from ACTIVE (dir {sign:+d})")
    entry = flow.capture("dim.png", [gesture])
    w, h, rgb, metrics = decode_capture(flow, entry)
    cls = classify_power_screen(metrics, base)
    rec = {
        "sign": sign,
        "file": entry["file"],
        "classified": cls,
        "width": w,
        "height": h,
        "nonblack_ratio": metrics.get("nonblack_ratio"),
        "mean_luminance": metrics.get("mean_luminance"),
        "unique_colors": metrics.get("unique_colors"),
        "enter_operation_id": gesture.get("operation_id"),
    }
    pp.setdefault("captured", {})["dim"] = rec
    if cls != "dim":
        raise q3.DeviceFlowError(f"dim.png classified as {cls}, expected dim")
    wake_rec, _ = _wake_after_capture(
        flow, base, flow.power_base_rgb,
        target="dim", out_name="after_dim_wake.png", expected_active=True,
    )
    pp["after_dim_wake"] = wake_rec
    if wake_rec["classified"] != "active":
        raise q3.DeviceFlowError(
            f"after_dim_wake classified as {wake_rec['classified']}, expected active"
        )
    return {"dim": rec, "after_dim_wake": wake_rec}


def step_power_restore(flow: DeviceFlow) -> dict[str, Any]:
    errors: list[str] = []
    if flow.power_base_metrics is not None:
        ens = ensure_power_active(flow, flow.power_base_metrics, "power_restore", "wake before restore")
        if not ens["ok"]:
            errors.append("could not reach ACTIVE before restoring battery")
    if flow.tracker.screen != "SUBPAGE":
        errors.append(f"expected SUBPAGE SYSTEM, tracker screen={flow.tracker.screen}")
    else:
        flow.move_sub_row_to(1, "power restore: SYSTEM row -> row1 battery demo")
        for attempt in range(len(BATTERY_CYCLE)):
            if flow.tracker.battery_demo == "USB":
                break
            flow.gesture("tap", f"SYSTEM row1 battery demo restore -> USB attempt {attempt + 1}")
        if flow.tracker.battery_demo != "USB":
            errors.append(f"battery demo not restored (tracker={flow.tracker.battery_demo})")
    if flow.tracker.screen == "SUBPAGE":
        flow.raw_long_press("SUBPAGE SYSTEM long press -> HUB (power restore)")
    if flow.tracker.screen == "HUB":
        flow.gesture("swipe_up", "HUB -> MAIN (after power restore)")
    info = {
        "ok": not errors,
        "battery_demo": flow.tracker.battery_demo,
        "screen": flow.tracker.screen,
        "errors": errors,
    }
    flow.result.setdefault("power_preview", {})["restore"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def step_detail_en(flow: DeviceFlow) -> dict[str, Any]:
    g = flow.gesture("swipe_up", "MAIN EN -> DETAIL PULSE")
    pulse = flow.capture("detail_pulse.png", [g])
    g = flow.gesture("tap", "DETAIL PULSE -> LEDGER")
    ledger = flow.capture("detail_ledger.png", [g])
    g = flow.gesture("tap", "DETAIL LEDGER -> LOG")
    log = flow.capture("detail_log.png", [g])
    return {"files": [pulse["file"], ledger["file"], log["file"]], "tab": flow.tracker.tab}


def step_detail_log_zh(flow: DeviceFlow) -> dict[str, Any]:
    if flow.tracker.screen != "DETAIL" or flow.tracker.tab != "log":
        raise q3.DeviceFlowError(
            f"not on DETAIL LOG (screen={flow.tracker.screen} tab={flow.tracker.tab})"
        )
    flow.gesture("swipe_down", "DETAIL LOG EN -> MAIN")
    flow.gesture("swipe_down", "MAIN EN -> HUB")
    flow.go_hub_row(4, "zh log: HUB -> SYSTEM row4")
    flow.gesture("tap", "HUB open SYSTEM row0 (zh log)")
    flow.gesture("tap", "SYSTEM row0 language EN -> ZH")
    flow.raw_long_press("SUBPAGE SYSTEM long press -> HUB (zh log)")
    flow.gesture("swipe_up", "HUB -> MAIN (ZH)")
    flow.gesture("swipe_up", "MAIN ZH -> DETAIL PULSE")
    flow.gesture("tap", "DETAIL PULSE -> LEDGER")
    flow.gesture("tap", "DETAIL LEDGER -> LOG")
    entry = flow.capture("detail_log_zh.png")
    return {"file": entry["file"], "lang": flow.tracker.lang, "tab": flow.tracker.tab}


def step_restore_language_en(flow: DeviceFlow) -> dict[str, Any]:
    recovery = flow.recover_to_main("restore EN: return MAIN")
    flow.result["restore_language_recovery"] = recovery
    if not recovery["ok"]:
        raise q3.DeviceFlowError(f"could not confirm MAIN before restoring EN: {recovery}")
    if flow.tracker.lang != "zh":
        info = {"lang": flow.tracker.lang, "toggled": False, "screen": flow.tracker.screen}
        flow.result["restore_language"] = info
        return info
    flow.gesture("swipe_down", "MAIN -> HUB (language restore)")
    flow.go_hub_row(4, "language restore: HUB -> SYSTEM row4")
    flow.gesture("tap", "HUB open SYSTEM row0")
    flow.gesture("tap", "SYSTEM row0 language ZH -> EN")
    flow.raw_long_press("SUBPAGE SYSTEM long press -> HUB (language restore)")
    flow.gesture("swipe_up", "HUB -> MAIN (EN restored)")
    info = {
        "lang": flow.tracker.lang,
        "toggled": True,
        "screen": flow.tracker.screen,
        "hub_row": flow.tracker.hub_row,
    }
    flow.result["restore_language"] = info
    if flow.tracker.lang != "en":
        raise q3.DeviceFlowError(f"language restore failed (lang={flow.tracker.lang})")
    return info


def step_subpage_tour_en(flow: DeviceFlow) -> dict[str, Any]:
    recovery = flow.recover_to_main("tour: ensure MAIN")
    if not recovery["ok"]:
        raise q3.DeviceFlowError(f"could not confirm MAIN before subpage tour: {recovery}")
    if flow.tracker.lang != "en":
        raise q3.DeviceFlowError(f"subpage tour requires EN, tracker lang={flow.tracker.lang}")
    flow.gesture("swipe_down", "MAIN EN -> HUB (subpage tour)")
    flow.go_hub_row(0, "tour: HUB -> DISPLAY row0")
    files: list[str] = []
    for index, row in enumerate(HUB_ROWS):
        if index > 0:
            flow.gesture("swipe_right", f"tour: HUB row {index - 1} -> row {index} ({row})")
        flow.gesture("tap", f"tour: HUB open {row}")
        entry = flow.capture(f"subpage_{row}_en.png")
        files.append(entry["file"])
        flow.raw_long_press(f"tour: SUBPAGE {row} long press -> HUB")
    flow.gesture("swipe_right", "tour: HUB row5 -> row0 (restore default hub_row)")
    flow.gesture("swipe_up", "tour: HUB -> MAIN")
    return {"files": files, "hub_row": flow.tracker.hub_row, "screen": flow.tracker.screen}


def step_final_main(flow: DeviceFlow) -> dict[str, Any]:
    recovery = flow.recover_to_main("final: ensure MAIN")
    flow.result["final_recovery"] = recovery
    if not recovery["ok"]:
        raise q3.DeviceFlowError(f"could not confirm MAIN at end: {recovery}")
    entry = flow.capture("final_main_en.png")
    w, h, rgb, metrics = decode_capture(flow, entry)
    info = {
        "file": entry["file"],
        "width": w,
        "height": h,
        "nonblack_ratio": metrics.get("nonblack_ratio"),
        "mean_luminance": metrics.get("mean_luminance"),
        "unique_colors": metrics.get("unique_colors"),
        "lang": flow.tracker.lang,
        "large_type": flow.tracker.large_type,
        "battery_demo": flow.tracker.battery_demo,
        "power": flow.tracker.power,
        "phase": flow.tracker.phase_name(),
        "hub_row": flow.tracker.hub_row,
        "tracker": flow.tracker.snapshot(),
    }
    flow.result["final_state"] = info
    if w != 480 or h != 480:
        raise q3.DeviceFlowError(f"final screenshot is {w}x{h}, expected 480x480")
    if float(metrics.get("nonblack_ratio") or 0.0) >= MAIN_SCREEN_MAX_NONBLACK_RATIO:
        raise q3.DeviceFlowError(
            f"final screenshot nonblack={metrics.get('nonblack_ratio')} does not look like MAIN"
        )
    return info


# ---------------------------------------------------------------------------
# Device run orchestration
# ---------------------------------------------------------------------------


def run_device_v04(
    args: argparse.Namespace,
    out: Path,
    workspace: Path,
    project: Path,
    rel_project: str,
    env: dict[str, str],
    python_exe: str,
    iris_python: Path,
    iris_script: Path,
    logger: q3.Logger,
) -> dict[str, Any]:
    logs_dir = out / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "mode": "device",
        "status": "not-started",
        "skipped": False,
        "reason": None,
        "started_at": q3.iso_now(),
        "device_id": args.device_id,
        "feature_detection": detect_v04_source(project),
        "steps": [],
        "screenshots": [],
        "gesture_log": [],
        "raw_pointer_log": [],
        "raw_long_presses": [],
        "probes": [],
        "failures": [],
        "warnings": [],
        "cleanup": None,
    }
    gateway = q3.GatewaySession(
        python_exe, workspace, rel_project, env, args.device_id, logs_dir, logger
    )
    device_id: str | None = None
    release_owned = False
    try:
        preflight = gateway.preflight()
        result["preflight"] = preflight
        q3._write_json(logs_dir / "preflight_status.json", preflight)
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
            rec_device = args.device_id or q3.DEFAULT_DEVICE_ID
            rec = q3.mosaico_json(
                python_exe, workspace, env,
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
            deadline = time.monotonic() + 14.0
            status = gateway.status_passive()
            while status.get("running") and time.monotonic() < deadline:
                time.sleep(1.0)
                status = gateway.status_passive()

        url, session_id = gateway.start(timeout=args.gateway_timeout)
        result["gateway_url"] = url
        result["gateway_session_id"] = session_id
        selected_id, skip_reason = gateway.wait_device(timeout=args.device_timeout)
        if not selected_id:
            result["status"] = "skipped-busy"
            result["skipped"] = True
            result["reason"] = skip_reason or "device was not acquired by our Gateway"
            logger.warn("device not acquired; skipping v0.4 device flow: " + result["reason"])
            return result
        device_id = selected_id
        result["device_id"] = device_id
        release_owned = True
        logger.ok(f"gateway owns device {device_id}")

        driver = q3.DeviceDriver(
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
            f"project={device_meta.get('project_name')} sha={device_meta.get('firmware_sha256')}"
        )
        version_tuple = q3.parse_version_tuple(device_meta.get("app_version"))
        version_supported = version_tuple is not None and version_tuple >= (0, 4)
        result["v04_version_supported"] = version_supported
        if not version_supported and not args.force_v04:
            result["status"] = "expected-unsupported"
            result["skipped"] = True
            result["reason"] = (
                f"device app_version={device_meta.get('app_version')} is pre-v0.4; "
                "v0.4 device matrix skipped (use --force-v04 to override)"
            )
            logger.warn(result["reason"])
            return result

        flow = DeviceFlow(driver, out=out, logs_dir=logs_dir, logger=logger, args=args, result=result)
        flow_ok = run_step(flow, "start_align_main", lambda: step_align_start(flow), required=True)
        if not flow_ok or not (result.get("start_alignment") or {}).get("ok"):
            result["status"] = "skipped-unrecognized"
            result["skipped"] = True
            result["reason"] = "could not recognize MAIN via nonblack ratio probe; v0.4 flow skipped"
            logger.warn(result["reason"])
            return result

        run_step(flow, "align_phase_normal", lambda: step_align_phase_normal(flow), required=True)
        run_step(flow, "main_en_phases", lambda: step_main_phases(flow), required=True)
        run_step(flow, "hub_system_enter", lambda: step_hub_system(flow), required=True)
        run_step(flow, "switch_zh_main", lambda: step_switch_zh(flow), required=True)
        run_step(flow, "display_large_main", lambda: step_display_large(flow), required=True)
        run_step(flow, "restore_lowbattery", lambda: step_restore_lowbattery(flow), required=True)
        run_step(flow, "power_probe", lambda: step_power_probe(flow), required=True)
        run_step(flow, "power_capture_aod", lambda: step_power_capture_aod(flow), required=True)
        run_step(flow, "power_capture_sleep", lambda: step_power_capture_sleep(flow), required=True)
        run_step(flow, "power_capture_dim", lambda: step_power_capture_dim(flow), required=False)
        run_step(flow, "power_restore_battery", lambda: step_power_restore(flow), required=True)
        run_step(flow, "detail_en_tabs", lambda: step_detail_en(flow), required=True)
        run_step(flow, "detail_log_zh", lambda: step_detail_log_zh(flow), required=False)
        run_step(flow, "restore_language_en", lambda: step_restore_language_en(flow), required=True)
        run_step(flow, "subpage_tour_en", lambda: step_subpage_tour_en(flow), required=True)
        run_step(flow, "final_main_capture", lambda: step_final_main(flow), required=True)

        captured_files = {entry.get("file") for entry in result["screenshots"]}
        missing = [name for name in REQUIRED_SCREENSHOTS if name not in captured_files]
        if missing:
            result["missing_required_screenshots"] = missing
            result["failures"].append({
                "step": "required_screenshots",
                "detail": "missing: " + ", ".join(missing),
            })
            logger.fail("missing required v0.4 screenshots: " + ", ".join(missing))
        result["optional_screenshots_present"] = [
            name for name in OPTIONAL_SCREENSHOTS if name in captured_files
        ]
        result["tracker_final"] = flow.tracker.snapshot()

        try:
            final_meta = driver.fetch_device_metadata()
            result["device_info_final"] = final_meta
            if final_meta.get("boot_id") != device_meta.get("boot_id"):
                result["failures"].append({
                    "step": "identity",
                    "detail": (
                        f"device boot_id changed during capture: "
                        f"{device_meta.get('boot_id')} -> {final_meta.get('boot_id')}"
                    ),
                })
        except q3.DeviceFlowError as error:
            result["device_info_final_error"] = str(error)
            logger.warn(f"could not re-read device metadata after captures: {error}")

        result["status"] = "completed" if not result["failures"] else "incomplete"
        if result["status"] == "completed":
            logger.ok(
                f"v0.4 device flow completed: {len(result['screenshots'])} screenshots, "
                f"{len(result['gesture_log'])} gestures, "
                f"{len(result['raw_long_presses'])} raw-pointer long presses"
            )
    except q3.DeviceFlowError as error:
        result["status"] = "failed"
        result["failures"].append({"step": "device", "detail": str(error)})
        logger.fail(f"device flow failed: {error}")
    except Exception as error:  # noqa: BLE001 - cleanup still runs in finally
        result["status"] = "failed"
        result["failures"].append({
            "step": "device-unexpected",
            "detail": f"{type(error).__name__}: {error}",
        })
        logger.fail(f"unexpected device flow error: {type(error).__name__}: {error}")
    finally:
        result["cleanup"] = gateway.cleanup(
            device_id=device_id,
            release_owned=release_owned,
            wait_seconds=args.cleanup_wait,
            logger=logger,
        )
        result["finished_at"] = q3.iso_now()
        q3._write_json(out / "device_matrix.json", result)
        q3._write_json(logs_dir / "cleanup.json", result["cleanup"])
    return result


# ---------------------------------------------------------------------------
# Host simulator (v0.4: all six replays)
# ---------------------------------------------------------------------------


def _host_frame_info(parsed: dict[str, Any] | None, workspace: Path, target: Path) -> dict[str, Any] | None:
    if not isinstance(parsed, dict):
        return None
    frame_value = parsed.get("frame")
    if not isinstance(frame_value, str) or not frame_value:
        return None
    src = Path(frame_value)
    if not src.is_absolute():
        src = workspace / src
    if not src.is_file():
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, target)
    dims = q3.png_size(target)
    return {
        "file": str(target),
        "width": dims[0] if dims else None,
        "height": dims[1] if dims else None,
        "bytes": target.stat().st_size,
        "sha256": q3.sha256_file(target),
    }


def run_host_mode_v04(
    args: argparse.Namespace,
    out: Path,
    workspace: Path,
    project: Path,
    rel_project: str,
    env: dict[str, str],
    python_exe: str,
    logger: q3.Logger,
) -> dict[str, Any]:
    host_dir = out / "host"
    replays_dir = host_dir / "replays"
    host_dir.mkdir(parents=True, exist_ok=True)
    replays_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "mode": "host",
        "started_at": q3.iso_now(),
        "status": "not-started",
        "fatal": False,
        "feature_detection": detect_v04_source(project),
        "frames": args.frames,
        "render_budget_ms": q3.RENDER_BUDGET_MS,
        "legacy_render_reference_ms": q3.LEGACY_RENDER_REFERENCE_MS,
        "main": None,
        "replays": [],
        "failures": [],
    }
    logger.info(
        f"host sim v0.4: frames={args.frames} project={rel_project} "
        f"cc={env.get('CC')} cwd={workspace}"
    )
    state_path = host_dir / "host_sim_state.json"
    run = q3.run_sim_command(
        python_exe, workspace, env, rel_project,
        frames=args.frames, state_path=state_path, scenario_path=None,
        log_path=host_dir / "host_sim.log", timeout=args.host_timeout,
    )
    parsed = run["parsed"]
    frame_info = _host_frame_info(parsed, workspace, host_dir / "host_sim_frame.png")
    width = q3._parse_int(parsed.get("width")) if isinstance(parsed, dict) else None
    height = q3._parse_int(parsed.get("height")) if isinstance(parsed, dict) else None
    frames = q3._parse_int(parsed.get("frames")) if isinstance(parsed, dict) else None
    render_ms = q3._parse_float(parsed.get("host_render_ms")) if isinstance(parsed, dict) else None
    render_mean_ms = q3._parse_float(parsed.get("host_render_mean_ms")) if isinstance(parsed, dict) else None
    encode_ms = q3._parse_float(parsed.get("host_encode_ms")) if isinstance(parsed, dict) else None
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
            failure = f"host sim exited {run['exit_code']}: {q3.excerpt(run['log_tail'], 500)}"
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
    budget_ok = render_ms is not None and render_ms <= q3.RENDER_BUDGET_MS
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
        "tick": q3._parse_int(parsed.get("tick")) if isinstance(parsed, dict) else None,
        "tick_hz": q3._parse_int(parsed.get("tick_hz")) if isinstance(parsed, dict) else None,
        "host_render_ms": render_ms,
        "host_render_mean_ms": render_mean_ms,
        "host_encode_ms": encode_ms,
        "state_hash": state_hash,
        "game_id": parsed.get("game_id") if isinstance(parsed, dict) else None,
        "render_budget_ms": q3.RENDER_BUDGET_MS,
        "render_budget_ok": budget_ok,
        "vs_legacy_0_6ms_ratio": round(render_ms / q3.LEGACY_RENDER_REFERENCE_MS, 3)
        if render_ms is not None else None,
        "frame": frame_info,
        "failure": failure,
    }
    if ok:
        logger.ok(
            f"host sim v0.4 PASS: {width}x{height} frames={frames} render_ms={render_ms} "
            f"mean_ms={render_mean_ms} encode_ms={encode_ms} state_hash={state_hash} "
            f"budget_ok={budget_ok}"
        )
        if not budget_ok:
            logger.warn(
                f"host_render_ms={render_ms} exceeds {q3.RENDER_BUDGET_MS}ms budget (recorded, non-fatal)"
            )
    else:
        result["failures"].append({"stage": "host-main", "fatal": True, "detail": failure})
        logger.fail(f"host sim v0.4 failed: {failure}")

    replay_names = q3.parse_replay_names(args.replay or "all")
    for name in replay_names:
        try:
            events, frames_needed = q3.scenario_events(name)
        except ValueError as error:
            result["replays"].append({
                "scenario": name, "status": "fail", "ok": False, "failure": str(error),
            })
            result["failures"].append({"stage": f"replay-{name}", "fatal": True, "detail": str(error)})
            logger.fail(f"replay {name}: {error}")
            continue
        scenario_path = replays_dir / f"replay_{name}.json"
        scenario_path.write_text(json.dumps({"events": events}, indent=2) + "\n", encoding="utf-8")
        state_path = replays_dir / f"replay_{name}_state.json"
        log_path = replays_dir / f"replay_{name}.log"
        frame_path = replays_dir / f"replay_{name}_frame.png"
        run = q3.run_sim_command(
            python_exe, workspace, env, rel_project,
            frames=frames_needed, state_path=state_path, scenario_path=scenario_path,
            log_path=log_path, timeout=args.host_timeout,
        )
        parsed = run["parsed"]
        frame_info = _host_frame_info(parsed, workspace, frame_path)
        width = q3._parse_int(parsed.get("width")) if isinstance(parsed, dict) else None
        height = q3._parse_int(parsed.get("height")) if isinstance(parsed, dict) else None
        ok = (
            run["exit_code"] == 0
            and isinstance(parsed, dict)
            and width == 480
            and height == 480
            and frame_info is not None
            and frame_info.get("width") == 480
            and frame_info.get("height") == 480
        )
        failure = None if ok else (
            f"exit={run['exit_code']} surface={width}x{height} "
            f"frame={bool(frame_info)} tail={q3.excerpt(run['log_tail'], 350)}"
        )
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
            "width": width,
            "height": height,
            "tick": q3._parse_int(parsed.get("tick")) if isinstance(parsed, dict) else None,
            "tick_hz": q3._parse_int(parsed.get("tick_hz")) if isinstance(parsed, dict) else None,
            "host_render_ms": q3._parse_float(parsed.get("host_render_ms")) if isinstance(parsed, dict) else None,
            "host_render_mean_ms": q3._parse_float(parsed.get("host_render_mean_ms")) if isinstance(parsed, dict) else None,
            "host_encode_ms": q3._parse_float(parsed.get("host_encode_ms")) if isinstance(parsed, dict) else None,
            "state_hash": parsed.get("state_hash") if isinstance(parsed, dict) else None,
            "frame": frame_info,
            "failure": failure,
        }
        result["replays"].append(entry)
        if ok:
            logger.ok(
                f"replay {name} PASS: state_hash={entry['state_hash']} "
                f"frame_sha={frame_info['sha256'][:12]}"
            )
        else:
            result["failures"].append({"stage": f"replay-{name}", "fatal": True, "detail": failure})
            logger.fail(f"replay {name} failed: {failure}")

    main_ok = bool(result["main"]["ok"])
    replays_ok = all(r.get("status") == "pass" for r in result["replays"])
    wants_all = (args.replay or "all").strip().lower() in ("all", "legacy", "default", "")
    result["expected_replays"] = ["tap", "swipe_right", "swipe_left", "long_press", "swipe_down", "swipe_up"]
    result["status"] = "pass" if (
        main_ok and replays_ok and (not wants_all or len(result["replays"]) == 6)
    ) else "fail"
    result["finished_at"] = q3.iso_now()
    q3._write_json(host_dir / "host_results.json", result)
    return result


# ---------------------------------------------------------------------------
# Analysis v0.4
# ---------------------------------------------------------------------------


def run_analysis_v04(out: Path, reference_image: Path | None, logger: q3.Logger) -> dict[str, Any]:
    pngs = sorted(
        p for p in out.rglob("*.png")
        if p.is_file() and "logs" not in p.relative_to(out).parts
    )
    reference_info: dict[str, Any] | None = None
    ref_pixels: bytes | None = None
    ref_size: tuple[int, int] | None = None
    if reference_image and reference_image.is_file():
        try:
            rw, rh, ref_pixels = q3.decode_png_rgb(reference_image)
            ref_size = (rw, rh)
            reference_info = {
                "file": str(reference_image),
                "width": rw,
                "height": rh,
                "bytes": reference_image.stat().st_size,
                "sha256": q3.sha256_file(reference_image),
            }
        except (OSError, q3.PngDecodeError) as error:
            reference_info = {"file": str(reference_image), "error": str(error)}
            ref_pixels = None
    images: list[dict[str, Any]] = []
    for path in pngs:
        rel = path.relative_to(out).as_posix()
        category = "host" if rel.startswith("host/") else "device"
        item: dict[str, Any] = {
            "file": rel,
            "category": category,
            "bytes": path.stat().st_size,
            "sha256": q3.sha256_file(path),
        }
        try:
            w, h, rgb = q3.decode_png_rgb(path)
            item.update(q3.analyze_rgb(w, h, rgb))
            if ref_pixels is not None and ref_size == (w, h):
                item["baseline_diff"] = {
                    "reference": str(reference_image),
                    "reference_sha256": reference_info.get("sha256") if reference_info else None,
                    "sha_equal": item["sha256"] == (reference_info.get("sha256") if reference_info else None),
                    **q3.compare_rgb(w, h, rgb, ref_pixels),
                }
            else:
                item["baseline_diff"] = None
        except (OSError, q3.PngDecodeError) as error:
            item["error"] = str(error)
        images.append(item)
    analysis: dict[str, Any] = {
        "schema": "token-dial-image-analysis/v0.4",
        "generated_at": q3.iso_now(),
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
    warnings: list[str] = []
    for item in images:
        if item.get("error"):
            warnings.append(f"{item['file']}: {item['error']}")
            logger.warn(f"analysis {item['file']}: {item['error']}")
            continue
        if not item.get("valid_square_480"):
            warnings.append(f"{item['file']}: {item.get('width')}x{item.get('height')}")
            logger.warn(f"analysis {item['file']}: non-480 dimensions")
        edge = item.get("edge") or {}
        logger.info(
            f"analysis {item['file']}: {item.get('width')}x{item.get('height')} "
            f"nonblack={item.get('nonblack_ratio', 0):.4f} colors={item.get('unique_colors')} "
            f"smooth={edge.get('smooth_ratio_le7', 0):.3f} "
            f"strong={edge.get('strong_ratio_ge32', 0):.3f}"
        )
    analysis["warnings"] = warnings
    q3._write_json(out / "analysis.json", analysis)
    return analysis


def _image_table(items: list[dict[str, Any]]) -> list[str]:
    lines = [
        "| 文件 | 尺寸 | 非黑% | 颜色数 | edge mean | smooth≤7% | strong≥32% | old diff% | SHA-256 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for item in items:
        if item.get("error"):
            lines.append(
                f"| `{item['file']}` | — | — | — | — | — | — | — | ERROR: {item['error']} |"
            )
            continue
        edge = item.get("edge") or {}
        diff = item.get("baseline_diff") or {}
        lines.append(
            f"| `{item['file']}` | {item.get('width')}×{item.get('height')} | "
            f"{item.get('nonblack_ratio', 0) * 100:.2f} | {item.get('unique_colors', 0)} | "
            f"{edge.get('mean_diff_edge_pairs', 0):.2f} | "
            f"{edge.get('smooth_ratio_le7', 0) * 100:.2f} | "
            f"{edge.get('strong_ratio_ge32', 0) * 100:.2f} | "
            f"{diff.get('strong_changed_pixel_ratio_gt8', 0) * 100:.2f} | "
            f"`{item.get('sha256', '')[:12]}` |"
        )
    return lines


def build_summary_md(
    analysis: dict[str, Any],
    device_result: dict[str, Any] | None,
    host_result: dict[str, Any] | None,
    run_report: dict[str, Any],
) -> str:
    lines: list[str] = [
        "# Token Dial v0.4 QA 摘要",
        "",
        f"- 生成时间：{q3.iso_now()}",
        f"- 输出目录：`{run_report.get('out')}`",
        f"- 运行结果：`ok={str(run_report.get('ok')).lower()}`",
        f"- 模式：device={run_report.get('args', {}).get('device')} "
        f"host={run_report.get('args', {}).get('host')} analyze={run_report.get('args', {}).get('analyze')}",
        f"- 分析图像数：{len(analysis.get('images') or [])}",
        "",
    ]
    if device_result is not None:
        cleanup = device_result.get("cleanup") or {}
        info = device_result.get("device_info") or {}
        lines += [
            "## 设备（v0.4）",
            "",
            f"- 状态：`{device_result.get('status')}`"
            + (f"（{device_result.get('reason')}）" if device_result.get("reason") else ""),
            f"- 设备：`{device_result.get('device_id')}` app_version={info.get('app_version')} "
            f"firmware_mode={info.get('firmware_mode')} boot_id={info.get('boot_id')}",
            f"- 固件 SHA-256：`{info.get('firmware_sha256')}`",
            f"- Gateway 清理：started_by_us={cleanup.get('started_by_us')} clean={cleanup.get('clean')}",
            f"- 截图：{len(device_result.get('screenshots') or [])}，"
            f"手势：{len(device_result.get('gesture_log') or [])}，"
            f"raw pointer 长按：{len(device_result.get('raw_long_presses') or [])}",
            f"- source markers：{', '.join((device_result.get('feature_detection') or {}).get('markers') or []) or '无'}",
            "",
        ]
        start = device_result.get("start_alignment") or {}
        phase = device_result.get("phase_alignment") or {}
        calib = device_result.get("subpage_calibration") or {}
        if start:
            lines.append(
                f"- start alignment：ok={start.get('ok')} attempt={start.get('attempt')} "
                f"nonblack={(start.get('probe') or {}).get('nonblack_ratio')}"
            )
        if phase:
            lines.append(
                f"- phase alignment：best_sample={phase.get('normal_sample_index')} "
                f"green={phase.get('green_pixels')} verify_green={phase.get('verified_green_pixels')} "
                f"taps={phase.get('taps_scanned')}+{phase.get('taps_align')}"
            )
        if calib:
            lines.append(
                f"- subpage row direction：{calib.get('swipe_down_selects')} "
                f"method={calib.get('method')} centroid_y={calib.get('centroid_y')}"
            )
        power = device_result.get("power_preview") or {}
        if power:
            lines.append(
                f"- power preview：base nonblack={(power.get('base') or {}).get('nonblack_ratio')} "
                f"directions={power.get('directions')}"
            )
            for key in ("after_aod_wake", "after_sleep_wake", "after_dim_wake"):
                rec = power.get(key)
                if rec:
                    lines.append(
                        f"  - {key}: classified={rec.get('classified')} "
                        f"same_screen={rec.get('same_screen_estimate')} "
                        f"changed_ratio={rec.get('changed_pixel_ratio_vs_base')}"
                    )
            restore = power.get("restore")
            if restore:
                lines.append(
                    f"  - restore: ok={restore.get('ok')} battery_demo={restore.get('battery_demo')}"
                )
        final_state = device_result.get("final_state") or {}
        if final_state:
            lines.append(
                f"- final：screen/phase={final_state.get('phase')} lang={final_state.get('lang')} "
                f"large_type={final_state.get('large_type')} battery_demo={final_state.get('battery_demo')} "
                f"power={final_state.get('power')} hub_row={final_state.get('hub_row')}"
            )
        lines += ["", "### 步骤", ""]
        steps = device_result.get("steps") or []
        if steps:
            lines += [
                "| 步骤 | 必选 | 状态 | 耗时(s) | 手势数 | 长按数 | 截图 |",
                "| --- | --- | --- | ---: | ---: | ---: | --- |",
            ]
            for step in steps:
                shots = ", ".join(f"`{s}`" for s in (step.get("screenshots") or [])) or "—"
                lines.append(
                    f"| `{step.get('name')}` | {step.get('required')} | {step.get('status')} | "
                    f"{step.get('elapsed_seconds')} | {len(step.get('gestures') or [])} | "
                    f"{len(step.get('raw_long_presses') or [])} | {shots} |"
                )
        else:
            lines.append("- 无。")
        failures = device_result.get("failures") or []
        warnings = device_result.get("warnings") or []
        lines += ["", "### 设备失败 / 警告", ""]
        if failures:
            lines += [f"- FAIL: `{f.get('step')}` {f.get('detail')}" for f in failures]
        else:
            lines.append("- 失败：无。")
        if warnings:
            lines += [f"- WARN: `{w.get('step')}` {w.get('detail')}" for w in warnings]
        else:
            lines.append("- 警告：无。")
        lines.append("")

    if host_result is not None:
        main = host_result.get("main") or {}
        lines += [
            "## Host 仿真（v0.4）",
            "",
            f"- 状态：`{host_result.get('status')}`",
            f"- 主仿真：{main.get('width')}×{main.get('height')} frames={main.get('frames')} "
            f"render_ms={main.get('host_render_ms')} mean_ms={main.get('host_render_mean_ms')} "
            f"encode_ms={main.get('host_encode_ms')} state_hash={main.get('state_hash')} "
            f"budget_ok={main.get('render_budget_ok')}",
            "",
            "| Replay | 状态 | 尺寸 | frames | render_ms | encode_ms | state_hash | frame |",
            "| --- | --- | --- | ---: | ---: | ---: | --- | --- |",
        ]
        for replay in host_result.get("replays") or []:
            frame = replay.get("frame") or {}
            frame_name = Path(frame.get("file", "")).name if frame.get("file") else "—"
            lines.append(
                f"| `{replay.get('scenario')}` | {replay.get('status')} | "
                f"{replay.get('width')}×{replay.get('height')} | {replay.get('frames')} | "
                f"{replay.get('host_render_ms')} | {replay.get('host_encode_ms')} | "
                f"`{replay.get('state_hash')}` | {frame_name} |"
            )
        host_failures = host_result.get("failures") or []
        lines += ["", "### Host 失败", ""]
        if host_failures:
            lines += [f"- `{f.get('stage')}`: {f.get('detail')}" for f in host_failures]
        else:
            lines.append("- 无。")
        lines.append("")

    lines += [
        "## 图像分析指标说明",
        "",
        "- `nonblack%`：任一通道 > 8 的像素占比。",
        "- `colors`：24-bit RGB 唯一颜色数。",
        "- `edge mean`：相邻像素亮度差（水平+垂直）非零边的平均差。",
        "- `smooth<=7%`：非零边中差值 1..7 的占比（抗锯齿边缘会提高该值）。",
        "- `strong>=32%`：非零边中差值 >= 32 的占比（硬边/位图锯齿通常偏高）。",
        "- `old diff%`：与旧 `device-current-review.png` 相比，最大通道差 > 8 的像素占比。",
        "",
    ]
    images = analysis.get("images") or []
    device_images = [i for i in images if i.get("category") == "device"]
    host_images = [i for i in images if i.get("category") == "host"]
    lines += ["## 设备截图", ""]
    lines += _image_table(device_images) if device_images else ["- 无。"]
    lines += ["", "## Host 仿真帧", ""]
    lines += _image_table(host_images) if host_images else ["- 无。"]
    lines += ["", "## 分析警告", ""]
    analysis_warnings = analysis.get("warnings") or []
    if analysis_warnings:
        lines += [f"- {w}" for w in analysis_warnings]
    else:
        lines.append("- 无。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Self-test (static, no device / Gateway / simulator)
# ---------------------------------------------------------------------------


def run_self_test() -> int:
    results: list[tuple[str, bool, str]] = []

    def check(name: str, condition: bool, detail: str = "") -> None:
        results.append((name, bool(condition), detail))
        print(f"[{'OK' if condition else 'FAIL'}] {name}" + (f" ({detail})" if detail and not condition else ""))

    # 1) qa_v03 helpers importable and gesture payloads valid.
    check("qa_v03 helpers", all(callable(getattr(q3, n, None)) for n in (
        "GatewaySession", "DeviceDriver", "run_sim_command", "decode_png_rgb", "analyze_rgb",
    )))
    for gname in ("tap", "swipe_right", "swipe_left", "swipe_down", "swipe_up"):
        payload = q3.gesture_payload(gname)
        check(f"gesture payload {gname}", isinstance(payload.get("begin"), dict) and isinstance(payload.get("end"), dict))
    lp = q3.gesture_payload("long_press")
    check("legacy long_press payload", len(lp.get("moves") or []) == 160)
    raw = struct.pack("<BBhhHI", 0, 0, 239, 239, 0, 123)
    check("raw pointer payload layout", len(raw) == 12 and raw[0] == 0 and raw[1] == 0)

    # 2) host scenario events / replay list.
    expected_replays = ["tap", "swipe_right", "swipe_left", "long_press", "swipe_down", "swipe_up"]
    check("parse_replay_names all", q3.parse_replay_names("all") == expected_replays)
    for sname in expected_replays:
        events, frames_needed = q3.scenario_events(sname)
        check(f"scenario {sname}", bool(events) and frames_needed >= 2 and events[0].get("pressed") is True)

    # 3) NavTracker core navigation.
    t = NavTracker()
    for _ in range(7):
        t.apply("tap")
    check("MAIN 7 taps wrap phase", t.phase_idx == 0 and t.screen == "MAIN")
    t.apply("swipe_right")
    t.apply("swipe_left")
    check("MAIN provider swipe", t.provider_idx == 0)
    t.apply("swipe_down")
    check("MAIN swipe_down -> HUB", t.screen == "HUB" and t.hub_row == 0)
    t.apply("swipe_right"); t.apply("swipe_right")
    check("HUB right x2 -> row2", t.hub_row == 2)
    t.apply("swipe_left")
    check("HUB left -> row1", t.hub_row == 1)
    for _ in range(3):
        t.apply("swipe_right")
    check("HUB wrap -> SYSTEM row4", t.hub_row == 4)
    t.apply("tap")
    check("HUB tap -> SUBPAGE system row0", t.screen == "SUBPAGE" and t.subpage == "system" and t.sub_row == 0)
    t.sub_down_is_next = True
    t.apply("swipe_down")
    check("SUBPAGE down(next) row0->1", t.sub_row == 1)
    t.apply("swipe_up")
    check("SUBPAGE up row1->0", t.sub_row == 0)
    t.apply("tap")
    check("SYSTEM row0 tap toggles EN->ZH", t.lang == "zh")
    t.apply("tap")
    check("SYSTEM row0 tap toggles ZH->EN", t.lang == "en")
    t.sub_down_is_next = False
    t.sub_row = 0
    t.apply("swipe_down")
    check("SUBPAGE down(prev) row0->3", t.sub_row == 3)
    t.apply("swipe_up")
    check("SUBPAGE up(prev) row3->0", t.sub_row == 0)
    t.sub_down_is_next = True
    t.apply("long_press")
    check("SUBPAGE long_press -> HUB row retained", t.screen == "HUB" and t.hub_row == 4)
    t.apply("swipe_up")
    check("HUB swipe_up -> MAIN", t.screen == "MAIN")
    t.apply("swipe_up")
    check("MAIN swipe_up -> DETAIL PULSE", t.screen == "DETAIL" and t.tab == "pulse")
    t.apply("tap"); t.apply("tap"); t.apply("tap")
    check("DETAIL 3 taps cycle PULSE->LOG->PULSE", t.tab == "pulse")
    t.apply("swipe_left")
    check("DETAIL swipe_left -> LOG", t.tab == "log")
    t.apply("swipe_up")
    check("DETAIL swipe_up ignored", t.screen == "DETAIL" and t.tab == "log")
    t.apply("swipe_down")
    check("DETAIL swipe_down -> MAIN", t.screen == "MAIN")
    t.apply("long_press")
    check("MAIN long_press -> DETAIL PULSE", t.screen == "DETAIL" and t.tab == "pulse")

    # 4) Settings adjust model.
    t = NavTracker()
    t.screen = "SUBPAGE"; t.subpage = "system"; t.sub_row = 1
    for _ in range(3):
        t.apply("tap")
    check("SYSTEM battery USB +3 taps -> 4", t.battery_demo == "4")
    t.apply("tap")
    check("SYSTEM battery 4 +1 wraps USB", t.battery_demo == "USB")
    t.apply("swipe_left")
    check("SYSTEM battery USB left(-1) -> 4", t.battery_demo == "4")
    t.sub_row = 3
    before = t.snapshot()
    t.apply("tap")
    after = t.snapshot()
    check("SYSTEM row3 about read-only", before["battery_demo"] == after["battery_demo"] and before["power"] == after["power"])
    t.subpage = "display"; t.sub_row = 1
    t.apply("tap")
    check("DISPLAY row1 toggles large_type", t.large_type is True)
    t.apply("swipe_right")
    check("DISPLAY row1 right toggles large_type back", t.large_type is False)
    t.subpage = "system"; t.sub_row = 2
    t.apply("tap")
    check("SYSTEM power adjust enters wake-pending", t.power_wake_pending is True and t.sub_row == 2)
    t.apply("tap")
    check("wake gesture swallowed (no nav/adjust)", t.power_wake_pending is False and t.power == "ACTIVE" and t.sub_row == 2)
    check("subpage counts match av_ui_state.h", SUBPAGE_COUNTS == {
        "display": 4, "sound": 4, "haptics": 2, "focus": 3, "system": 4, "pair": 2,
    })
    check("required screenshot list unique", len(REQUIRED_SCREENSHOTS) == len(set(REQUIRED_SCREENSHOTS)))

    # 5) Phase alignment math.
    for best in range(7):
        steps = phase_align_steps(best, 6, 7)
        check(f"phase align best={best}", (6 + steps) % 7 == best and 0 <= steps <= 6)

    # 6) Power classification heuristics.
    base = {"nonblack_ratio": 0.35, "mean_luminance": 18.0}
    check("power classify sleep", classify_power_screen({"nonblack_ratio": 0.0005, "mean_luminance": 0.1}, base) == "sleep")
    check("power classify aod", classify_power_screen({"nonblack_ratio": 0.03, "mean_luminance": 6.0}, base) == "aod")
    check("power classify dim", classify_power_screen({"nonblack_ratio": 0.13, "mean_luminance": 7.5}, base) == "dim")
    check("power classify active", classify_power_screen({"nonblack_ratio": 0.35, "mean_luminance": 18.0}, base) == "active")
    check("power classify active-lowratio-base", classify_power_screen({"nonblack_ratio": 0.18, "mean_luminance": 12.0}, {"nonblack_ratio": 0.18, "mean_luminance": 12.0}) == "active")

    # 7) Highlight centroid synthetic image.
    w = h = 480
    buf = bytearray(w * h * 3)
    for y in range(150, 160):
        for x in range(20, 30):
            idx = (y * w + x) * 3
            buf[idx:idx + 3] = bytes((199, 255, 58))
    yc, px = highlight_centroid(bytes(buf), w, h)
    check("highlight centroid synthetic", yc is not None and 154.0 <= yc <= 155.5 and px == 100, f"yc={yc} px={px}")
    ynone, pxn = highlight_centroid(bytes(w * h * 3), w, h)
    check("highlight centroid empty", ynone is None and pxn == 0)

    # 8) v0.4 source detection on missing dir (graceful) and required markers.
    det = detect_v04_source(Path(r"C:\nonexistent-token-dial-project"))
    check("detect_v04_source missing project", det["supported"] is False and det["markers"] == [])

    failed = [r for r in results if not r[1]]
    print(f"\n[{'OK' if not failed else 'FAIL'}] self-test: {len(results) - len(failed)}/{len(results)} passed")
    return 0 if not failed else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Token Dial v0.4 QA harness: device matrix, host sim replays and image analysis.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  python tools/qa_v04.py --self-test\n"
               "  python tools/qa_v04.py --device --host --tag final\n"
               "  python tools/qa_v04.py --host --replay all --tag host-check\n"
               "  python tools/qa_v04.py --analyze --out evidence/firmware/v0.4/final\n",
    )
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--out", type=Path, default=None, help="output evidence directory")
    target.add_argument("--tag", default=None, help="output under evidence/firmware/v0.4/<tag>")
    parser.add_argument("--device", action="store_true", help="run device v0.4 matrix (default if no mode flags)")
    parser.add_argument("--host", action="store_true", help="run host simulator + six replays (default if no mode flags)")
    parser.add_argument("--analyze", action="store_true", help="analyze PNGs and write analysis.json + summary.md")
    parser.add_argument("--self-test", action="store_true", help="run static unit tests only (no device/host)")
    parser.add_argument("--skip-device", action="store_true", help="skip device operations even if --device is implied")
    parser.add_argument("--force-v04", action="store_true", help="run v0.4 device flow even if app_version < 0.4.0")
    parser.add_argument("--subpage-next-swipe", choices=["auto", "down", "up"], default="auto",
                        help="subpage row direction: auto calibrate from highlight centroid (default), or force down/up as next row")
    parser.add_argument("--device-id", default=None,
                        help=f"device id (default auto; known board: {q3.DEFAULT_DEVICE_ID})")
    parser.add_argument("--workspace", type=Path, default=q3.DEFAULT_WORKSPACE, help="agent_vane_ws workspace dir")
    parser.add_argument("--project", default=q3.DEFAULT_PROJECT_REL, help="project path relative to workspace (or absolute)")
    parser.add_argument("--iris-python", type=Path, default=None, help="ESP-Iris host venv python")
    parser.add_argument("--iris-script", type=Path, default=None, help="esp_iris.py tool path")
    parser.add_argument("--reference-image", type=Path, default=q3.DEFAULT_REFERENCE_IMAGE,
                        help="legacy baseline PNG for analysis diff")
    parser.add_argument("--frames", type=int, default=120, help="host sim frames (default 120)")
    parser.add_argument("--replay", nargs="?", const="all", default="all",
                        help="host replay scenarios: all or comma list "
                             "(tap,swipe_right,swipe_left,long_press,swipe_down,swipe_up)")
    parser.add_argument("--screenshot-method", choices=["ctl", "mosaico"], default="ctl",
                        help="device frame capture path: ctl screenshot (default, fast) or mosaico.py iris screenshot")
    parser.add_argument("--gesture-wait", type=float, default=1.2, help="seconds to wait after each device gesture (default 1.2)")
    parser.add_argument("--gateway-timeout", type=float, default=45.0, help="seconds to wait for project Gateway URL")
    parser.add_argument("--device-timeout", type=float, default=25.0, help="seconds to wait for device acquisition")
    parser.add_argument("--cleanup-wait", type=float, default=42.0, help="seconds to wait for gateway idle shutdown")
    parser.add_argument("--host-timeout", type=float, default=300.0, help="seconds per host sim invocation")
    parser.add_argument("--long-press-hold", type=float, default=0.95,
                        help="wall-clock hold seconds between raw pointer phase0 down/phase2 up (default 0.95)")
    parser.add_argument("--hold-settle", type=float, default=0.7,
                        help="seconds to wait after raw pointer up before next capture (default 0.7)")
    return parser.parse_args(argv)


def resolve_output(args: argparse.Namespace) -> Path:
    if args.out is not None:
        return args.out.expanduser().resolve()
    if args.tag:
        return (DEFAULT_OUT_ROOT / args.tag).resolve()
    return (DEFAULT_OUT_ROOT / time.strftime("%Y%m%d-%H%M%S")).resolve()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    if args.self_test:
        return run_self_test()

    out = resolve_output(args)
    out.mkdir(parents=True, exist_ok=True)
    logger = q3.Logger(out / "run.log")
    started_at = q3.iso_now()
    started = time.monotonic()

    workspace = args.workspace.expanduser().resolve()
    project_arg = Path(args.project)
    project = project_arg if project_arg.is_absolute() else (workspace / project_arg)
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
    env, env_info = q3.build_environment(workspace, include_cc=True)

    do_device = bool(args.device)
    do_host = bool(args.host)
    do_analyze = bool(args.analyze)
    if not do_device and not do_host and not do_analyze:
        do_device = True
        do_host = True
        do_analyze = True
    if args.skip_device:
        do_device = False

    logger.info(f"Token Dial v0.4 QA harness v{VERSION} -> {out}")
    logger.info(
        f"workspace={workspace} project={rel_project} modes="
        f"device={do_device} host={do_host} analyze={do_analyze}"
    )
    logger.info(f"python={python_exe} iris_python={iris_python} iris_script={iris_script}")
    q3._write_json(out / "environment.json", {
        "generated_at": q3.iso_now(),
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
    run_report: dict[str, Any] = {}
    try:
        if do_device:
            if not iris_python.is_file():
                msg = f"ESP-Iris python runtime not found: {iris_python}"
                logger.fail(msg)
                device_result = {
                    "mode": "device",
                    "status": "failed",
                    "skipped": True,
                    "reason": msg,
                    "failures": [{"step": "preflight", "detail": msg}],
                    "cleanup": {"started_by_us": False, "clean": True},
                }
                q3._write_json(out / "device_matrix.json", device_result)
            elif not iris_script.is_file():
                msg = f"esp_iris.py not found: {iris_script}"
                logger.fail(msg)
                device_result = {
                    "mode": "device",
                    "status": "failed",
                    "skipped": True,
                    "reason": msg,
                    "failures": [{"step": "preflight", "detail": msg}],
                    "cleanup": {"started_by_us": False, "clean": True},
                }
                q3._write_json(out / "device_matrix.json", device_result)
            else:
                device_result = run_device_v04(
                    args, out, workspace, project, rel_project, env, python_exe,
                    iris_python, iris_script, logger,
                )
        if do_host:
            try:
                host_result = run_host_mode_v04(
                    args, out, workspace, project, rel_project, env, python_exe, logger
                )
            except Exception as error:  # noqa: BLE001 - keep run report / analysis alive
                logger.fail(f"host mode unexpected error: {type(error).__name__}: {error}")
                host_result = {
                    "mode": "host",
                    "status": "fail",
                    "fatal": True,
                    "failures": [{
                        "stage": "host-unexpected",
                        "detail": f"{type(error).__name__}: {error}",
                    }],
                    "replays": [],
                    "main": None,
                }
        if do_analyze or do_device or do_host:
            try:
                analysis_result = run_analysis_v04(out, args.reference_image, logger)
                logger.ok(f"analysis written: {out / 'analysis.json'}")
            except Exception as error:  # noqa: BLE001 - keep cleanup / run report alive
                logger.fail(f"analysis failed: {type(error).__name__}: {error}")
                analysis_result = None
    finally:
        if device_result is not None:
            for failure in device_result.get("failures") or []:
                fatal_failures.append({"stage": "device", **failure})
            cleanup = device_result.get("cleanup") or {}
            if cleanup.get("started_by_us") and not cleanup.get("clean"):
                fatal_failures.append({"stage": "gateway-cleanup", "detail": "gateway cleanup not clean"})
            if device_result.get("status") != "completed":
                fatal_failures.append({
                    "stage": "device-status",
                    "detail": f"status={device_result.get('status')} "
                              f"reason={device_result.get('reason')}",
                })
        if host_result is not None:
            if host_result.get("status") != "pass":
                for failure in host_result.get("failures") or []:
                    fatal_failures.append({"stage": "host", **failure})
                if not host_result.get("failures"):
                    fatal_failures.append({"stage": "host-status", "detail": f"status={host_result.get('status')}"})

        device_summary = None
        if device_result is not None:
            device_summary = {
                "status": device_result.get("status"),
                "skipped": bool(device_result.get("skipped")),
                "reason": device_result.get("reason"),
                "device_id": device_result.get("device_id"),
                "app_version": (device_result.get("device_info") or {}).get("app_version"),
                "firmware_sha256": (device_result.get("device_info") or {}).get("firmware_sha256"),
                "screenshots": len(device_result.get("screenshots") or []),
                "required_screenshots": len(REQUIRED_SCREENSHOTS),
                "missing_required_screenshots": device_result.get("missing_required_screenshots") or [],
                "steps": len(device_result.get("steps") or []),
                "failed_steps": [s.get("name") for s in (device_result.get("steps") or []) if not s.get("ok")],
                "gestures": len(device_result.get("gesture_log") or []),
                "raw_long_presses": len(device_result.get("raw_long_presses") or []),
                "failures": device_result.get("failures") or [],
                "warnings": device_result.get("warnings") or [],
                "cleanup_clean": (device_result.get("cleanup") or {}).get("clean"),
                "gateway_started": (device_result.get("cleanup") or {}).get("started_by_us"),
            }
        host_summary = None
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
                    {
                        "scenario": r.get("scenario"),
                        "status": r.get("status"),
                        "state_hash": r.get("state_hash"),
                        "render_ms": r.get("host_render_ms"),
                    }
                    for r in host_result.get("replays") or []
                ],
                "failures": host_result.get("failures") or [],
            }
        analysis_summary = None
        if analysis_result is not None:
            images = analysis_result.get("images") or []
            analysis_summary = {
                "images": len(images),
                "device_images": sum(1 for i in images if i.get("category") == "device"),
                "host_images": sum(1 for i in images if i.get("category") == "host"),
                "warnings": analysis_result.get("warnings") or [],
                "analysis_json": str(out / "analysis.json"),
                "summary_md": str(out / "summary.md"),
            }
        run_ok = len(fatal_failures) == 0
        finished_at = q3.iso_now()
        elapsed = round(time.monotonic() - started, 2)
        rerun = (
            f'python "{SCRIPT_PATH}"'
            + (f' --out "{out}"' if args.out else (f' --tag "{args.tag}"' if args.tag else ""))
            + (" --device" if do_device else "")
            + (" --host" if do_host else "")
            + (" --analyze" if do_analyze and not do_device and not do_host else "")
            + (f" --replay {args.replay}" if args.replay and args.replay != "all" else "")
        ).strip()
        run_report = {
            "tool": "token_dial/tools/qa_v04.py",
            "version": VERSION,
            "started_at": started_at,
            "finished_at": finished_at,
            "elapsed_seconds": elapsed,
            "out": str(out),
            "args": {
                "device": do_device,
                "host": do_host,
                "analyze": do_analyze,
                "skip_device": bool(args.skip_device),
                "force_v04": bool(args.force_v04),
                "subpage_next_swipe": args.subpage_next_swipe,
                "device_id": args.device_id,
                "replay": args.replay,
                "frames": args.frames,
                "gesture_wait": args.gesture_wait,
                "screenshot_method": args.screenshot_method,
                "long_press_hold": args.long_press_hold,
                "hold_settle": args.hold_settle,
                "tag": args.tag,
            },
            "ok": run_ok,
            "fatal_failures": fatal_failures,
            "device": device_summary,
            "host": host_summary,
            "analysis": analysis_summary,
            "rerun": rerun,
        }
        q3._write_json(out / "run.json", run_report)
        if analysis_result is not None:
            summary = build_summary_md(analysis_result, device_result, host_result, run_report)
            (out / "summary.md").write_text(summary, encoding="utf-8")
        logger.info(
            f"run finished in {elapsed}s ok={run_ok} "
            f"device={(device_summary or {}).get('status')} host={(host_summary or {}).get('status')}"
        )
        logger.close()
    return 0 if run_report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
