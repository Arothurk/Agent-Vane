#!/usr/bin/env python3
"""Token Dial v0.5 QA harness (probe-verified device matrix, host replays, analysis).

Python 3.12 standard library only.  Reuses ``qa_v03.py`` device/Gateway/PNG
helpers and ``qa_v04.py`` host/analysis/step helpers.  Unlike ``qa_v04.py``
this harness never trusts an in-memory navigation tracker for critical steps:
every screen, language, selected row, phase and final state is confirmed from
the actual screenshot pixels (feature probes) before and after gestures.

Modes
-----
* ``--device`` (default when no mode flag is given): starts the project
  Gateway through ``mosaico.py iris run --project projects/token_dial`` and
  captures the v0.5 matrix.  Devices reporting ``app_version < 0.5`` are
  skipped as ``expected-unsupported`` (``--force-v05`` overrides, e.g. when
  v0.5 keeps the 0.4.0 version string).  Cleanup mirrors qa_v04: release the
  owned device, taskkill only our own client PID tree, wait for idle shutdown
  and reconcile if needed.  It never restarts, flashes or opens serial.
* ``--host``: runs the host simulator plus all six gesture replays through
  ``qa_v04.run_host_mode_v04`` and records the v0.5 <=1 ms render target.
* ``--analyze`` is also run automatically: 480x480, nonblack%, colors, edge
  metrics, baseline diff, per-image screen/language/phase interpretation and
  the v0.5 visual safety-zone check ([24,456] x [20,460]).
* ``--self-test`` runs static unit tests (detection, synthetic frames,
  parsing, mock navigation) without touching the device, Gateway or build.

v0.5 device flow (all navigation probe-verified; failures are recorded, not
hidden):

  0. start alignment: classify the real screen (power views are woken first),
     return to MAIN via classified back gestures, ensure EN by probing MAIN
     language and, only if not EN, entering HUB -> SYSTEM row4 via repeated
     probe-verified swipe_right steps, confirming sub_row=0, toggling at row0
     and verifying the SYSTEM value + MAIN probe return to EN.
  1. phase alignment: 7-sample tap scan with phase-accent classification and
     signal-green verification; MAIN EN captures NORMAL/PACE/WARN80/CRIT95/
     OVER then wraps back to verified NORMAL.
  2. HUB (reset row0 via probe/<=6 swipes) -> hub.png, row2 -> hub_row2.png,
     SYSTEM -> subpage_system.png, toggle ZH -> subpage_system_zh.png, long
     press -> HUB -> MAIN -> main_zh.png (probe-confirmed language/phase).
  3. DISPLAY (row0) -> subpage_display_zh.png, row1 large ON ->
     subpage_display_large.png (value-region diff verified), MAIN ->
     main_large.png; restore large OFF with verified diff.
  4. restore EN through HUB -> SYSTEM row4 repeated swipe_right probes ->
     SYSTEM row0 value toggle -> MAIN probe.
  5. low battery: SYSTEM row1 probed by value width until 4%, capture
     subpage_system_battery4.png, MAIN -> main_lowbattery_4.png.
  6. power previews from verified SYSTEM row2: probe +/-1 directions
     (ACTIVE -> AOD/SLEEP/DIM), wake with swallowed taps + probe + base diff,
     capture aod.png/after_aod_wake.png/sleep.png/after_sleep_wake.png and
     optional dim.png; restore battery demo to USB (probed), back to MAIN.
  7. DETAIL: verified PULSE/LEDGER/LOG captures by active-tab underline probe.
  8. ABOUT: SYSTEM row3 tap -> ABOUT probe, about.png (probed EN), horizontal
     swipe ignored probe, tap back to SYSTEM row3, re-enter + raw long press
     back to SYSTEM row3; optional about_zh.png.
  9. restore EN again (robust path) then subpage tour: from HUB reset to row0
     by probe, advance row by row with probes, open each subpage, capture
     ``subpage_<row>_<actual_lang>.png`` using the detected language (never
     mislabeled), return to HUB via long press and verify retained row.
 10. optional in-session NVS/prefs check (no restart): toggle DISPLAY row2
     reduce_motion, verify value region changed, leave/re-enter, verify it
     persisted in-session, toggle back and verify baseline restored; scope is
     recorded as in-session only because restart is forbidden.
 11. final: recover MAIN via probes, verify EN by probe, phase NORMAL by
     green probe, ACTIVE, hint present (large=false), battery indicator absent
     (USB), hub_row=0 verified before leaving HUB; capture final_main_en.png
     and re-run the probes on the saved file.  Any failed/unknown detection
     fails the step instead of producing a false PASS.

Outputs under ``--out DIR`` or ``--tag NAME`` (default
``token_dial/evidence/firmware/v0.5/<timestamp>``): ``device_matrix.json``,
``host/host_results.json``, ``analysis.json``, ``summary.md``, ``run.json``,
``environment.json``, ``run.log`` and ``logs/``.  No restart/flash/serial
access is performed; manual fallback is the official ``mosaico.py iris
restart`` only if a previous interrupted run left the UI mid-flow.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import struct
import sys
import tempfile
import time
import zlib
from pathlib import Path
from typing import Any, Callable

SCRIPT_PATH = Path(__file__).resolve()
TOOLS_DIR = SCRIPT_PATH.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import qa_v03 as q3  # noqa: E402
import qa_v04 as q4  # noqa: E402

TOKEN_DIAL_ROOT = SCRIPT_PATH.parents[1]
DEFAULT_OUT_ROOT = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.5"
VERSION = "1.0"

HUB_ROWS = ["display", "sound", "haptics", "focus", "system", "pair"]
SUBPAGE_COUNTS = {"display": 4, "sound": 4, "haptics": 2, "focus": 3, "system": 4, "pair": 2}
TABS = ["pulse", "ledger", "log"]
PHASE_NAMES = ["normal", "pace", "warn80", "crit95", "over", "stale", "offline"]
BATTERY_CYCLE = ["USB", "82", "12", "4"]
POWER_PREVIEW_CLASSES = ("aod", "sleep", "dim")
POWER_CYCLE = ["ACTIVE", "AOD", "DIM", "SLEEP"]

SAFE_X0, SAFE_X1, SAFE_Y0, SAFE_Y1 = 24, 456, 20, 460
SAFE_LUM_THRESHOLD = 40
MAIN_HINT_BAND = (20, 460, 434, 470)
MAIN_LABEL_BOX = (170, 310, 217, 241)
HINT_BOX = (20, 460, 434, 470)
TITLE_BOX = (28, 300, 64, 108)
PAGE_COUNT_BOX = (380, 454, 64, 108)
RING_R_MIN, RING_R_MAX = 138, 154

POWER_WAKE_MAX_TAPS = 3
POWER_SAME_SCREEN_MAX_CHANGED_RATIO = 0.35
HIGHLIGHT_GREEN_MIN = 140
ACCENT_CENTROID_MIN_PIXELS = 30
NORMAL_GREEN_MIN = 600
STEP_GREEN_RATIO = 0.5

REQUIRED_SCREENSHOTS = [
    "main_normal_en.png",
    "main_pace_en.png",
    "main_warn80_en.png",
    "main_crit95_en.png",
    "main_over_en.png",
    "main_zh.png",
    "main_large.png",
    "main_lowbattery_4.png",
    "hub.png",
    "hub_row2.png",
    "subpage_system.png",
    "subpage_system_zh.png",
    "subpage_display_zh.png",
    "subpage_display_large.png",
    "subpage_system_battery4.png",
    "aod.png",
    "after_aod_wake.png",
    "sleep.png",
    "after_sleep_wake.png",
    "detail_pulse.png",
    "detail_ledger.png",
    "detail_log.png",
    "about.png",
    "final_main_en.png",
]
OPTIONAL_SCREENSHOTS = [
    "dim.png",
    "after_dim_wake.png",
    "detail_log_zh.png",
    "about_zh.png",
]


# ---------------------------------------------------------------------------
# Pixel feature extraction and screen/language/phase probes
# ---------------------------------------------------------------------------


def _empty_region() -> dict[str, Any]:
    return {
        "ink": 0, "x0": None, "x1": None, "y0": None, "y1": None,
        "bw": 0, "bh": 0, "ink_per_w": 0.0, "colcov": 0.0,
    }


def measure_region(
    rgb: bytes, width: int, height: int,
    x0: int, x1: int, y0: int, y1: int, *, thr: int = 60,
) -> dict[str, Any]:
    """Ink pixels (max channel > thr) inside a rectangle with bbox metrics."""
    x0 = max(0, int(x0)); x1 = min(width, int(x1))
    y0 = max(0, int(y0)); y1 = min(height, int(y1))
    if x1 <= x0 or y1 <= y0:
        return _empty_region()
    cols = bytearray(width)
    ink = 0
    minx, miny = width, height
    maxx, maxy = -1, -1
    for y in range(y0, y1):
        row = y * width
        for x in range(x0, x1):
            o = (row + x) * 3
            if rgb[o] > thr or rgb[o + 1] > thr or rgb[o + 2] > thr:
                ink += 1
                cols[x] = 1
                if x < minx:
                    minx = x
                if x > maxx:
                    maxx = x
                if y < miny:
                    miny = y
                if y > maxy:
                    maxy = y
    if ink == 0:
        return _empty_region()
    bw = maxx - minx + 1
    bh = maxy - miny + 1
    return {
        "ink": ink,
        "x0": minx, "x1": maxx, "y0": miny, "y1": maxy,
        "bw": bw, "bh": bh,
        "ink_per_w": round(ink / bw, 3),
        "colcov": round(sum(cols[x0:x1]) / bw, 3),
    }


def _build_ring_points(width: int, height: int) -> list[tuple[int, int]]:
    cx = (width - 1) / 2.0
    cy = 212.0
    pts: list[tuple[int, int]] = []
    seen: set[tuple[int, int]] = set()
    for deg in range(0, 360, 2):
        if 62 <= deg <= 118:
            continue
        a = math.radians(deg)
        for rad in range(RING_R_MIN, RING_R_MAX + 1, 2):
            x = int(round(cx + rad * math.cos(a)))
            y = int(round(cy + rad * math.sin(a)))
            if 0 <= x < width and 0 <= y < height and (x, y) not in seen:
                seen.add((x, y))
                pts.append((x, y))
    return pts


_RING_POINTS_CACHE: dict[tuple[int, int], list[tuple[int, int]]] = {}


def _hint_kind(h: dict[str, Any]) -> str:
    if h["ink"] < 80:
        return "absent"
    if h["bh"] >= 18 or (h["ink"] >= 900 and h["bh"] >= 16 and h["bw"] >= 200):
        return "low_power_bar"
    return "text"


def extract_features(
    rgb: bytes, width: int = 480, height: int = 480, *, with_safety: bool = False,
) -> dict[str, Any]:
    """Single-screenshot feature bundle used by all v0.5 screen probes."""
    n = width * height
    r_ch = rgb[0::3]
    g_ch = rgb[1::3]
    b_ch = rgb[2::3]
    nonblack = 0
    lum_sum = 0
    green = yellow = orange = red = 0
    for r, g, b in zip(r_ch, g_ch, b_ch):
        if r > 8 or g > 8 or b > 8:
            nonblack += 1
        lum_sum += (r * 299 + g * 587 + b * 114) // 1000
        if g >= 140 and g - r >= 25 and g - b >= 45:
            green += 1
        if r >= 190 and g >= 140 and b <= 110 and r - g >= 20 and g - b >= 80:
            yellow += 1
        if r >= 200 and 60 <= g <= 150 and b <= 80 and r - g >= 70:
            orange += 1
        if r >= 170 and g <= 90 and b <= 130 and r - g >= 100:
            red += 1
    ratio = round(nonblack / n, 6) if n else 0.0
    mean_lum = round(lum_sum / n, 3) if n else 0.0

    cyan_topbar = 0
    for y in range(25, min(65, height)):
        for x in range(290, min(470, width)):
            o = (y * width + x) * 3
            r, g, b = rgb[o], rgb[o + 1], rgb[o + 2]
            if b >= 150 and g >= 120 and b > r + 40 and g > r + 30:
                cyan_topbar += 1

    battery_ink = measure_region(rgb, width, height, 300, 386, 28, 60, thr=60)["ink"]

    key = (width, height)
    if key not in _RING_POINTS_CACHE:
        _RING_POINTS_CACHE[key] = _build_ring_points(width, height)
    ring_total = len(_RING_POINTS_CACHE[key])
    ring_cov = ring_strong = 0
    for x, y in _RING_POINTS_CACHE[key]:
        o = (y * width + x) * 3
        v = max(rgb[o], rgb[o + 1], rgb[o + 2])
        if v > 20:
            ring_cov += 1
        if v > 100:
            ring_strong += 1
    ring_ratio = round(ring_cov / ring_total, 4) if ring_total else 0.0
    ring_strong_ratio = round(ring_strong / ring_total, 4) if ring_total else 0.0

    ts_x0, ts_x1, ts_y0, ts_y1 = 34, 446, 72, 105
    ts_ink = ts_total = 0
    for y in range(ts_y0, min(ts_y1, height)):
        row = y * width
        for x in range(ts_x0, min(ts_x1, width)):
            o = (row + x) * 3
            if rgb[o] > 14 or rgb[o + 1] > 14 or rgb[o + 2] > 14:
                ts_ink += 1
            ts_total += 1
    tabstrip_ratio = round(ts_ink / ts_total, 4) if ts_total else 0.0

    seg_x = [34, 171, 308, 446]
    tab_green = [0, 0, 0]
    for seg in range(3):
        c = 0
        for y in range(70, min(110, height)):
            row = y * width
            for x in range(seg_x[seg], min(seg_x[seg + 1], width)):
                o = (row + x) * 3
                r, g, b = rgb[o], rgb[o + 1], rgb[o + 2]
                if g >= HIGHLIGHT_GREEN_MIN and g - r >= 25 and g - b >= 45:
                    c += 1
        tab_green[seg] = c

    # Vertical card/bar clusters at the left rail (x ~40..44 in v0.4/v0.5).
    ys: list[int] = []
    for y in range(105, min(440, height)):
        row = y * width
        cnt = 0
        for x in range(36, min(51, width)):
            o = (row + x) * 3
            if rgb[o] > 18 or rgb[o + 1] > 18 or rgb[o + 2] > 18:
                cnt += 1
        if cnt >= 3:
            ys.append(y)
    raw_clusters: list[list[int]] = []
    for y in ys:
        if raw_clusters and y <= raw_clusters[-1][-1] + 1:
            raw_clusters[-1].append(y)
        else:
            raw_clusters.append([y])
    clusters: list[dict[str, Any]] = []
    for group in raw_clusters:
        if len(group) < 6:
            continue
        y0, y1 = group[0], group[-1]
        gcnt = 0
        gysum = 0
        for y in range(y0, y1 + 1):
            row = y * width
            for x in range(34, min(54, width)):
                o = (row + x) * 3
                r, g, b = rgb[o], rgb[o + 1], rgb[o + 2]
                if g >= HIGHLIGHT_GREEN_MIN and g - r >= 25 and g - b >= 45:
                    gcnt += 1
                    gysum += y
        clusters.append({
            "index": len(clusters),
            "y0": y0,
            "y1": y1,
            "green": gcnt,
            "green_cy": round(gysum / gcnt, 2) if gcnt else None,
            "cy": round((y0 + y1) / 2.0, 2),
        })
    selected_row = None
    if clusters:
        best = max(clusters, key=lambda c: c["green"])
        if best["green"] >= ACCENT_CENTROID_MIN_PIXELS:
            selected_row = best["index"]

    hint = measure_region(rgb, width, height, *HINT_BOX)
    hint["kind"] = _hint_kind(hint)
    main_label = measure_region(rgb, width, height, *MAIN_LABEL_BOX)
    title = measure_region(rgb, width, height, *TITLE_BOX)
    page_count = measure_region(rgb, width, height, *PAGE_COUNT_BOX)

    bright_bbox = None
    safety = None
    if with_safety:
        minx, miny, maxx, maxy = width, height, -1, -1
        for y in range(height):
            row = y * width
            for x in range(width):
                o = (row + x) * 3
                if (
                    rgb[o] > SAFE_LUM_THRESHOLD
                    or rgb[o + 1] > SAFE_LUM_THRESHOLD
                    or rgb[o + 2] > SAFE_LUM_THRESHOLD
                ):
                    if x < minx:
                        minx = x
                    if x > maxx:
                        maxx = x
                    if y < miny:
                        miny = y
                    if y > maxy:
                        maxy = y
        if maxx >= 0:
            bright_bbox = {"x0": minx, "x1": maxx, "y0": miny, "y1": maxy}
            violations = []
            if minx < SAFE_X0:
                violations.append(f"x_min={minx}<{SAFE_X0}")
            if maxx > SAFE_X1:
                violations.append(f"x_max={maxx}>{SAFE_X1}")
            if miny < SAFE_Y0:
                violations.append(f"y_min={miny}<{SAFE_Y0}")
            if maxy > SAFE_Y1:
                violations.append(f"y_max={maxy}>{SAFE_Y1}")
            safety = {"within": not violations, "bbox": bright_bbox, "violations": violations}
        else:
            safety = {"within": True, "bbox": None, "violations": []}

    return {
        "width": width,
        "height": height,
        "valid_square_480": width == 480 and height == 480,
        "nonblack_ratio": ratio,
        "mean_luminance": mean_lum,
        "green_pixels": green,
        "yellow_pixels": yellow,
        "orange_pixels": orange,
        "red_pixels": red,
        "cyan_topbar": cyan_topbar,
        "battery_indicator_ink": battery_ink,
        "ring_ratio": ring_ratio,
        "ring_strong_ratio": ring_strong_ratio,
        "tabstrip_ratio": tabstrip_ratio,
        "tab_green": tab_green,
        "bar_clusters": clusters,
        "selected_row": selected_row,
        "page_count": page_count,
        "title": title,
        "hint": hint,
        "main_label": main_label,
        "bright_bbox": bright_bbox,
        "safety": safety,
    }


def _page_count_like(pc: dict[str, Any]) -> bool:
    return (
        20 <= pc["ink"] <= 260
        and 25 <= pc["bw"] <= 90
        and 5 <= pc["bh"] <= 24
    )


def classify_screen(f: dict[str, Any]) -> str:
    """Classify one active UI / power frame using pixel features only."""
    if not f.get("valid_square_480"):
        return "invalid"
    ratio = float(f["nonblack_ratio"])
    lum = float(f["mean_luminance"])
    if ratio < 0.004:
        return "sleep"
    if ratio < 0.09 and lum < 35.0:
        return "aod"
    if ratio < 0.06:
        return "dark_other"
    if f["cyan_topbar"] >= 60:
        if f["tabstrip_ratio"] >= 0.55:
            return "detail"
        clusters = f["bar_clusters"]
        if len(clusters) == 6 and f["selected_row"] is not None:
            return "hub"
        if (
            2 <= len(clusters) <= 4
            and _page_count_like(f["page_count"])
            and f["selected_row"] is not None
        ):
            return "subpage"
        if f["ring_ratio"] >= 0.55 and ratio < 0.32:
            return "main"
        if ratio < 0.30 and f["ring_ratio"] >= 0.45:
            return "main"
        if f["title"]["ink"] >= 60:
            return "about"
        return "unknown_ui"
    return "dark_other"


def classify_phase(f: dict[str, Any]) -> str:
    g = int(f["green_pixels"])
    y = int(f["yellow_pixels"])
    o = int(f["orange_pixels"])
    rd = int(f["red_pixels"])
    if g >= NORMAL_GREEN_MIN and y < 600:
        return "normal"
    if o >= 800:
        return "crit95"
    if rd >= 1500:
        return "over"
    if y >= 2500:
        return "warn80"
    if y >= 600 and g >= 100:
        return "pace"
    if g < 500 and y < 400 and o < 400 and rd < 400:
        return "neutral"
    return "other"


def detect_detail_tab(f: dict[str, Any]) -> int | None:
    counts = f["tab_green"]
    idx = max(range(3), key=lambda i: counts[i])
    return idx if counts[idx] >= 20 else None


def _lang_result(lang: str, method: str, **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"lang": lang, "method": method}
    out.update(extra)
    return out


def language_from_hint(f: dict[str, Any]) -> dict[str, Any]:
    h = f["hint"]
    if h["kind"] != "text":
        return _lang_result("unknown", "hint", reason=f"hint_kind={h['kind']}", ink=h["ink"])
    if h["ink"] < 120 or h["bw"] < 40:
        return _lang_result("unknown", "hint", reason="hint ink too small", ink=h["ink"])
    r = float(h["ink_per_w"])
    extra = {"ink": h["ink"], "bw": h["bw"], "bh": h["bh"], "ratio": r}
    if r <= 2.75:
        return _lang_result("en", "hint", **extra)
    if r >= 3.0:
        return _lang_result("zh", "hint", **extra)
    return _lang_result("unknown", "hint", reason="ratio gap", **extra)


def language_from_main(f: dict[str, Any]) -> dict[str, Any]:
    hint_res = language_from_hint(f)
    ml = f["main_label"]
    label_res: dict[str, Any] = _lang_result("unknown", "main_label", ink=ml["ink"])
    if ml["ink"] >= 40 and 15 <= ml["bw"] <= 80 and 6 <= ml["bh"] <= 18:
        r = float(ml["ink_per_w"])
        extra = {"ink": ml["ink"], "bw": ml["bw"], "bh": ml["bh"], "ratio": r}
        if r <= 3.6:
            label_res = _lang_result("en", "main_label", **extra)
        elif r >= 4.3:
            label_res = _lang_result("zh", "main_label", **extra)
        else:
            label_res = _lang_result("unknown", "main_label", reason="ratio gap", **extra)
    hl = hint_res["lang"]
    ll = label_res["lang"]
    if hl != "unknown" and ll != "unknown":
        if hl == ll:
            return _lang_result(hl, "hint+main_label", hint=hint_res, main_label=label_res)
        return _lang_result(
            "unknown", "hint+main_label", reason="hint/label conflict",
            hint=hint_res, main_label=label_res,
        )
    if hl != "unknown":
        return _lang_result(hl, hint_res["method"], hint=hint_res, main_label=label_res)
    if ll != "unknown":
        return _lang_result(ll, label_res["method"], hint=hint_res, main_label=label_res)
    return _lang_result("unknown", "hint+main_label", hint=hint_res, main_label=label_res)


def detect_language(
    f: dict[str, Any], screen: str,
) -> dict[str, Any]:
    if screen == "main":
        return language_from_main(f)
    if screen in ("subpage", "hub", "detail", "about"):
        return language_from_hint(f)
    return _lang_result("unknown", "screen", reason=f"screen={screen}")


def safety_zone(f: dict[str, Any]) -> dict[str, Any]:
    inspection = f.get("safety")
    if not isinstance(inspection, dict):
        return {"within": False, "bbox": f.get("bright_bbox"), "violations": ["safety_not_computed"]}
    return inspection


def system_value_probe(
    rgb: bytes, width: int, height: int, features: dict[str, Any], row: int,
) -> dict[str, Any]:
    """Ink bbox of the right-aligned value on a SYSTEM subpage row.

    Requires the row to be the selected row so its card bounds are complete
    (selected card has a full-height outline/cluster).
    """
    clusters = features["bar_clusters"]
    if row < 0 or row >= len(clusters):
        return {"ok": False, "reason": f"row {row} not present (clusters={len(clusters)})"}
    if features.get("selected_row") != row:
        return {
            "ok": False,
            "reason": f"row {row} not selected (selected_row={features.get('selected_row')})",
        }
    c = clusters[row]
    y0, y1 = int(c["y0"]), int(c["y1"])
    card_h = y1 - y0 + 1
    cy = (y0 + y1) / 2.0
    half = 16 if card_h < 40 else max(8, min(16, card_h // 2 - 4))
    box = (320, 446, int(cy - half), int(cy + half) + 1)
    region = measure_region(rgb, width, height, *box, thr=60)
    return {
        "ok": True,
        "row": row,
        "card_h": card_h,
        "center_y": round(cy, 1),
        "box": box,
        **region,
    }


def system_row0_language(
    rgb: bytes, width: int, height: int, features: dict[str, Any],
) -> dict[str, Any]:
    probe = system_value_probe(rgb, width, height, features, 0)
    if not probe.get("ok"):
        return {"lang": "unknown", "probe": probe}
    bw = probe["bw"]
    ink = probe["ink"]
    if bw <= 25 and ink >= 30:
        lang = "en"
    elif bw >= 29 and ink >= 50:
        lang = "zh"
    else:
        lang = "unknown"
    return {
        "lang": lang,
        "method": "system_row0_value_bbox",
        "ratio": round(ink / bw, 3) if bw else 0.0,
        "probe": probe,
    }


def system_row1_battery(
    rgb: bytes, width: int, height: int, features: dict[str, Any],
) -> dict[str, Any]:
    probe = system_value_probe(rgb, width, height, features, 1)
    if not probe.get("ok"):
        return {"value": "unknown", "probe": probe}
    bw = probe["bw"]
    ink = probe["ink"]
    if bw <= 25 and ink >= 30:
        value = "4"
    elif bw >= 55 and ink >= 60:
        value = "usb"
    elif bw > 25:
        value = "mid"
    else:
        value = "unknown"
    return {
        "value": value,
        "method": "system_row1_value_bbox",
        "ink_per_w": round(ink / bw, 3) if bw else 0.0,
        "probe": probe,
    }


def observe_kind(f: dict[str, Any], base: dict[str, Any] | None = None) -> str:
    screen = classify_screen(f)
    if screen in ("main", "detail", "hub", "subpage", "about", "sleep", "aod"):
        return screen
    if screen == "dark_other":
        if base is not None:
            cls = q4.classify_power_screen(f, base)
            if cls != "active":
                return cls
        if 0.06 <= float(f["nonblack_ratio"]) < 0.32 and float(f["mean_luminance"]) < 8.0:
            return "dim_guess"
        return "dark"
    return screen


def build_observation(
    features: dict[str, Any], base: dict[str, Any] | None = None,
) -> dict[str, Any]:
    screen = classify_screen(features)
    kind = observe_kind(features, base)
    phase = classify_phase(features) if screen == "main" else None
    tab_idx = detect_detail_tab(features) if screen == "detail" else None
    lang_probe = detect_language(features, screen)
    return {
        "screen": screen,
        "kind": kind,
        "phase": phase,
        "detail_tab": tab_idx,
        "detail_tab_name": TABS[tab_idx] if tab_idx is not None else None,
        "selected_row": features.get("selected_row"),
        "n_rows": len(features["bar_clusters"]),
        "lang": lang_probe["lang"],
        "lang_probe": lang_probe,
        "features": features,
    }


def feature_summary(probe: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "tag", "width", "height", "nonblack_ratio", "mean_luminance",
        "green_pixels", "yellow_pixels", "orange_pixels", "red_pixels",
        "cyan_topbar", "battery_indicator_ink", "ring_ratio", "tabstrip_ratio",
        "tab_green", "selected_row", "screen", "kind", "phase", "detail_tab",
        "detail_tab_name", "lang", "lang_method", "n_bar_clusters", "page_count_ink", "title_ink",
        "hint_kind", "hint_ink", "hint_bw", "hint_bh", "hint_ratio",
        "main_label_ratio", "sha256",
    )
    out = {k: probe.get(k) for k in keys if k in probe}
    return out


def region_changed_pixels(
    rgb_a: bytes, rgb_b: bytes, width: int,
    x0: int, x1: int, y0: int, y1: int, *, thr: int = 8,
) -> int:
    if len(rgb_a) != len(rgb_b):
        return -1
    changed = 0
    for y in range(max(0, y0), min(480, y1)):
        row = y * width
        for x in range(max(0, x0), min(width, x1)):
            o = (row + x) * 3
            if (
                abs(rgb_a[o] - rgb_b[o]) > thr
                or abs(rgb_a[o + 1] - rgb_b[o + 1]) > thr
                or abs(rgb_a[o + 2] - rgb_b[o + 2]) > thr
            ):
                changed += 1
    return changed


def region_sha256(rgb: bytes, width: int, x0: int, x1: int, y0: int, y1: int) -> str:
    h = hashlib.sha256()
    for y in range(max(0, y0), min(480, y1)):
        start = (y * width + max(0, x0)) * 3
        end = (y * width + min(width, x1)) * 3
        h.update(rgb[start:end])
    return h.hexdigest()[:16]


# ---------------------------------------------------------------------------
# Minimal PNG writer + synthetic frames (self-test and mock driver only)
# ---------------------------------------------------------------------------


def write_png_rgb(path: Path, width: int, height: int, rgb: bytes) -> None:
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw.extend(rgb[y * stride:(y + 1) * stride])

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 1))
        + chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


_BONE = (240, 238, 228)
_ASH = (138, 143, 152)
_SIGNAL = (199, 255, 58)
_CAUTION = (255, 196, 0)
_CRITICAL = (255, 106, 0)
_OVER = (255, 46, 76)
_SYNC = (77, 232, 255)
_CARD = (21, 24, 27)


def _set_px(buf: bytearray, w: int, x: int, y: int, color: tuple[int, int, int]) -> None:
    if 0 <= x < w and 0 <= y < 480:
        o = (y * w + x) * 3
        buf[o] = color[0]
        buf[o + 1] = color[1]
        buf[o + 2] = color[2]


def _fill_rect(
    buf: bytearray, w: int, x0: int, y0: int, bw: int, bh: int,
    color: tuple[int, int, int],
) -> None:
    for y in range(max(0, y0), min(480, y0 + bh)):
        for x in range(max(0, x0), min(w, x0 + bw)):
            _set_px(buf, w, x, y, color)


def _draw_ink_block(
    buf: bytearray, w: int, x0: int, y0: int, bw: int, bh: int, ink: int,
    color: tuple[int, int, int],
) -> None:
    if bw <= 0 or bh <= 0 or ink <= 0:
        return
    total = bw * bh
    ink = min(int(ink), total)
    for i in range(ink):
        cell = (i * total) // ink
        yy, xx = cell // bw, cell % bw
        _set_px(buf, w, x0 + xx, y0 + yy, color)


def _draw_hint(buf: bytearray, w: int, lang: str) -> None:
    if lang == "zh":
        _draw_ink_block(buf, w, 170, 442, 140, 13, 590, _ASH)
    else:
        _draw_ink_block(buf, w, 140, 444, 200, 9, 420, _ASH)


def _draw_topbar(buf: bytearray, w: int) -> None:
    _draw_ink_block(buf, w, 34, 44, 170, 12, 450, _BONE)
    _draw_ink_block(buf, w, 396, 46, 44, 9, 200, _SYNC)


def _sub_layout(count: int) -> tuple[int, int, int]:
    if count == 2:
        return 191, 76, 14
    if count == 3:
        return 163, 66, 12
    return 135, 62, 10


def synthetic_frame(
    *,
    screen: str = "main",
    lang: str = "en",
    phase: str = "normal",
    hub_row: int = 0,
    subpage: str = "display",
    sub_rows: int = 4,
    sub_row: int = 0,
    tab: int = 0,
    power: str = "active",
    large_type: bool = False,
    reduce_motion: bool = False,
    battery: str = "USB",
    low_battery: bool | None = None,
    width: int = 480,
    height: int = 480,
) -> bytes:
    """Test-only synthetic 480x480 RGB frame that exercises the probe logic."""
    w, h = width, height
    buf = bytearray(w * h * 3)
    if power == "sleep":
        return bytes(buf)
    if power == "aod":
        for deg in range(0, 360, 2):
            a = math.radians(deg)
            for rad in (80, 82, 84, 86, 88):
                x = int(round(240 + rad * math.cos(a)))
                y = int(round(240 + rad * math.sin(a)))
                _set_px(buf, w, x, y, (105, 108, 104))
        _draw_ink_block(buf, w, 210, 220, 60, 40, 900, (110, 112, 108))
        return bytes(buf)
    if power == "dim":
        _fill_rect(buf, w, 150, 150, 170, 176, (35, 35, 35))
        return bytes(buf)

    if screen == "main":
        # Dense dark ring band keeps nonblack ratio in [0.09, 0.32] like the dial.
        cx, cy = 240, 212
        for y in range(cy - 165, cy + 166):
            for x in range(cx - 165, cx + 166):
                dx, dy = x - cx, y - cy
                rr = dx * dx + dy * dy
                if 120 * 120 <= rr <= 165 * 165:
                    _set_px(buf, w, x, y, (50, 56, 66))
        _draw_topbar(buf, w)
        if battery != "USB":
            _draw_ink_block(buf, w, 333, 45, 42, 12, 200, _OVER)
        is_low = (battery == "4") if low_battery is None else low_battery
        accent = {
            "normal": [(_SIGNAL, 1450)],
            "pace": [(_CAUTION, 1447), (_SIGNAL, 264)],
            "warn80": [(_CAUTION, 5100)],
            "crit95": [(_CRITICAL, 4444), (_OVER, 383)],
            "over": [(_OVER, 10800)],
        }.get(phase)
        if accent:
            for idx, (color, count) in enumerate(accent):
                _draw_ink_block(buf, w, 60 + idx * 190, 130, 170, 70, count, color)
        else:
            _draw_ink_block(buf, w, 190, 170, 50, 30, 500, (110, 110, 110))
        if large_type:
            # Enlarged ETA/reset typography (keeps probes outside label/hint boxes).
            _draw_ink_block(buf, w, 120, 252, 240, 50, 7500, _ASH)
            if lang == "zh":
                _draw_ink_block(buf, w, 225, 222, 31, 15, 201, _ASH)
            else:
                _draw_ink_block(buf, w, 222, 224, 34, 11, 108, _ASH)
        else:
            if lang == "zh":
                _draw_ink_block(buf, w, 226, 224, 29, 13, 147, _ASH)
            else:
                _draw_ink_block(buf, w, 225, 226, 33, 10, 100, _ASH)
        if is_low:
            _fill_rect(buf, w, 100, 434, 284, 22, (90, 95, 100))
        elif not large_type:
            _draw_hint(buf, w, lang)
        return bytes(buf)

    _draw_topbar(buf, w)
    if screen == "hub":
        _draw_ink_block(buf, w, 28, 72, 190, 20, 800, _BONE)
        _draw_ink_block(buf, w, 398, 83, 54, 12, 105, _ASH)
        for i in range(6):
            y0 = 114 + i * 54
            _fill_rect(buf, w, 28, y0, 424, 48, _CARD)
            if i == hub_row:
                _fill_rect(buf, w, 40, y0 + 12, 4, 24, _SIGNAL)
        _draw_hint(buf, w, lang)
        return bytes(buf)

    if screen == "subpage":
        count = int(sub_rows)
        y0, row_h, gap = _sub_layout(count)
        _draw_ink_block(buf, w, 28, 72, 180, 20, 700, _BONE)
        _draw_ink_block(buf, w, 398, 83, 54, 12, 105, _ASH)
        for i in range(count):
            ry = y0 + i * (row_h + gap)
            _fill_rect(buf, w, 28, ry, 424, row_h, _CARD)
            if i == sub_row:
                _fill_rect(buf, w, 40, ry + row_h // 2 - 13, 4, 26, _SIGNAL)
            cy = ry + row_h // 2
            if subpage == "system":
                if i == 0:
                    if lang == "zh":
                        _draw_ink_block(buf, w, 399, cy - 8, 35, 17, 226, _SIGNAL)
                    else:
                        _draw_ink_block(buf, w, 414, cy - 6, 20, 13, 170, _SIGNAL)
                elif i == 1:
                    if battery == "USB":
                        if lang == "zh":
                            _draw_ink_block(buf, w, 399, cy - 8, 35, 16, 301, _ASH)
                        else:
                            _draw_ink_block(buf, w, 360, cy - 6, 74, 13, 420, _ASH)
                    elif battery == "4":
                        _draw_ink_block(buf, w, 413, cy - 6, 21, 13, 132, _ASH)
                    else:
                        _draw_ink_block(buf, w, 402, cy - 6, 32, 13, 240, _ASH)
                elif i == 2:
                    _draw_ink_block(buf, w, 370, cy - 6, 64, 13, 302, _ASH)
                elif i == 3:
                    _draw_ink_block(buf, w, 270, cy - 6, 162, 13, 676, _ASH)
            elif subpage == "display":
                if i == 1:
                    if large_type:
                        _draw_ink_block(buf, w, 414, cy - 6, 20, 13, 120, _SIGNAL)
                    else:
                        _draw_ink_block(buf, w, 410, cy - 6, 24, 13, 140, _ASH)
                elif i == 2:
                    if reduce_motion:
                        _draw_ink_block(buf, w, 414, cy - 6, 20, 13, 120, _SIGNAL)
                    else:
                        _draw_ink_block(buf, w, 404, cy - 6, 30, 13, 150, _ASH)
        _draw_hint(buf, w, lang)
        return bytes(buf)

    if screen == "detail":
        # Dark content cards keep nonblack ratio realistic for the classifier.
        _fill_rect(buf, w, 34, 72, 412, 33, (26, 28, 32))
        _fill_rect(buf, w, 34, 130, 412, 140, (22, 25, 28))
        _fill_rect(buf, w, 34, 282, 412, 140, (22, 25, 28))
        seg_centers = [102, 240, 378]
        _fill_rect(buf, w, seg_centers[tab] - 12, 100, 24, 4, _SIGNAL)
        _draw_ink_block(buf, w, 34, 140, 200, 20, 600, _BONE)
        _draw_hint(buf, w, lang)
        return bytes(buf)

    if screen == "about":
        _draw_ink_block(buf, w, 28, 72, 150, 20, 600, _BONE)
        for i in range(3):
            _fill_rect(buf, w, 28, 150 + i * 60, 424, 50, _CARD)
        _draw_ink_block(buf, w, 60, 160, 220, 14, 380, _ASH)
        _draw_ink_block(buf, w, 60, 280, 180, 14, 300, _ASH)
        _draw_hint(buf, w, lang)
        return bytes(buf)

    return bytes(buf)


# ---------------------------------------------------------------------------
# Source detection (v0.5 markers)
# ---------------------------------------------------------------------------


def detect_v05_source(project: Path) -> dict[str, Any]:
    comp = project / "components" / "app_game_runtime"
    runtime = comp / "app_game_runtime.c"
    code = q3.strip_c_comments(q3.read_text(runtime)) if runtime.is_file() else ""
    markers: list[str] = []
    for token in (
        "AV_UI_ABOUT", "av_about_draw", "av_prefs_load", "av_prefs_save",
        "av_about_view.h", "av_prefs.h",
    ):
        if token in code:
            markers.append(f"app_game_runtime.c:{token}")
    state_h = comp / "av_ui_state.h"
    state_code = q3.strip_c_comments(q3.read_text(state_h)) if state_h.is_file() else ""
    if "AV_UI_ABOUT" in state_code:
        markers.append("av_ui_state.h:AV_UI_ABOUT")
    about_h = comp / "av_about_view.h"
    prefs_h = comp / "av_prefs.h"
    if about_h.is_file():
        markers.append("av_about_view.h")
    if prefs_h.is_file():
        markers.append("av_prefs.h")
    cmake = comp / "CMakeLists.txt"
    cmake_text = q3.read_text(cmake) if cmake.is_file() else ""
    if "av_about_view.c" in cmake_text:
        markers.append("CMakeLists.txt:av_about_view.c")
    if "av_prefs.c" in cmake_text:
        markers.append("CMakeLists.txt:av_prefs.c")
    expected_files = {
        name: (comp / name).is_file()
        for name in (
            "av_about_view.h", "av_about_view.c", "av_prefs.h", "av_prefs.c",
            "av_ui_state.h", "app_game_runtime.c",
        )
    }
    required = {
        "AV_UI_ABOUT in av_ui_state.h",
        "av_about_view.h",
        "av_prefs.h",
    }
    supported = required.issubset(set(markers))
    return {
        "supported": supported,
        "markers": markers,
        "expected_files_present": expected_files,
        "files_checked": [str(runtime), str(state_h), str(cmake)],
        "method": "v0.5 runtime/header markers (comments stripped) + file presence",
    }


# ---------------------------------------------------------------------------
# Probe-driven device flow
# ---------------------------------------------------------------------------


def _public_recovery(rec: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in rec.items() if k != "probe"}
    probe = rec.get("probe")
    if isinstance(probe, dict):
        out["probe"] = feature_summary(probe)
    return out


class V05DeviceFlow:
    def __init__(
        self, driver: Any, *, out: Path, logs_dir: Path, logger: q3.Logger,
        args: argparse.Namespace, result: dict[str, Any],
    ) -> None:
        self.driver = driver
        self.out = out
        self.logs_dir = logs_dir
        self.logger = logger
        self.args = args
        self.result = result
        self.current_step: dict[str, Any] | None = None
        self.probe_seq = 0
        self.sub_up_step: int | None = None  # calibrated from actual probes
        self.result.setdefault("probes", [])
        self.result.setdefault("capture_checks", {})
        self.result.setdefault("hub_alignments", [])
        self.result.setdefault("subpage_row_moves", [])

    # -- low level ---------------------------------------------------------
    def _tag(self, prefix: str) -> str:
        self.probe_seq += 1
        return f"{prefix}_{self.probe_seq}"

    def gesture_raw(self, name: str, reason: str) -> dict[str, Any]:
        entry = self.driver.inject_gesture(name, reason)
        self.result["gesture_log"].append(entry)
        if self.current_step is not None:
            self.current_step.setdefault("gesture_operation_ids", []).append(entry.get("operation_id"))
        return entry

    def gesture(self, name: str, reason: str) -> dict[str, Any]:
        return self.gesture_raw(name, reason)

    def raw_long_press(self, reason: str) -> dict[str, Any]:
        hold = max(0.0, float(getattr(self.args, "long_press_hold", 0.95)))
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
        settle = max(0.0, float(getattr(self.args, "hold_settle", 0.7)))
        time.sleep(settle)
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
        if self.current_step is not None:
            self.current_step.setdefault("raw_long_press_reasons", []).append(reason)
        self.logger.info(
            f"raw long press ({reason}): down_op={down.get('operation_id')} "
            f"up_op={up.get('operation_id')} hold={hold}s total_wall_ms={total_wall_ms}"
        )
        return rec

    def probe(
        self, tag: str, *, base: dict[str, Any] | None = None, with_safety: bool = False,
    ) -> dict[str, Any]:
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
        features = extract_features(rgb, w, h, with_safety=with_safety)
        obs = build_observation(features, base)
        digest = q3.sha256_file(target)
        info = {
            "tag": tag,
            "width": w,
            "height": h,
            "nonblack_ratio": features["nonblack_ratio"],
            "mean_luminance": features["mean_luminance"],
            "green_pixels": features["green_pixels"],
            "yellow_pixels": features["yellow_pixels"],
            "orange_pixels": features["orange_pixels"],
            "red_pixels": features["red_pixels"],
            "cyan_topbar": features["cyan_topbar"],
            "battery_indicator_ink": features["battery_indicator_ink"],
            "ring_ratio": features["ring_ratio"],
            "tabstrip_ratio": features["tabstrip_ratio"],
            "tab_green": features["tab_green"],
            "selected_row": obs["selected_row"],
            "n_bar_clusters": obs["n_rows"],
            "page_count_ink": features["page_count"]["ink"],
            "title_ink": features["title"]["ink"],
            "hint_kind": features["hint"]["kind"],
            "hint_ink": features["hint"]["ink"],
            "hint_bw": features["hint"]["bw"],
            "hint_bh": features["hint"]["bh"],
            "hint_ratio": features["hint"]["ink_per_w"],
            "main_label_ratio": features["main_label"]["ink_per_w"],
            "screen": obs["screen"],
            "kind": obs["kind"],
            "phase": obs["phase"],
            "detail_tab": obs["detail_tab"],
            "detail_tab_name": obs["detail_tab_name"],
            "lang": obs["lang"],
            "lang_method": obs["lang_probe"].get("method"),
            "sha256": digest,
        }
        self.result["probes"].append(info)
        self.logger.info(
            f"probe {tag}: screen={obs['screen']} kind={obs['kind']} lang={obs['lang']} "
            f"phase={obs['phase']} sel_row={obs['selected_row']} rows={obs['n_rows']} "
            f"nb={features['nonblack_ratio']:.4f} lum={features['mean_luminance']:.2f} "
            f"green={features['green_pixels']} cyan={features['cyan_topbar']} "
            f"ring={features['ring_ratio']} hint={features['hint']['kind']}"
        )
        return {
            **info,
            "path": str(target),
            "rgb": rgb,
            "features": features,
            "obs": obs,
        }

    def capture(
        self, out_name: str, gestures: list[dict[str, Any]] | None = None,
        phase: str = "v05",
    ) -> dict[str, Any]:
        entry = self.driver.capture(
            provider="token_dial",
            phase=phase,
            out_name=out_name,
            gestures=gestures or [],
            kind="v05",
        )
        self.result["screenshots"].append(entry)
        if self.current_step is not None:
            self.current_step.setdefault("screenshots", []).append(entry.get("file"))
        return entry

    def capture_observed(
        self, out_name: str, gestures: list[dict[str, Any]] | None = None,
        base: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        entry = self.capture(out_name, gestures, phase="v05")
        target = self.out / out_name
        w, h, rgb = q3.decode_png_rgb(target)
        features = extract_features(rgb, w, h, with_safety=True)
        obs = build_observation(features, base)
        obs.update({
            "file": out_name, "width": w, "height": h, "rgb": rgb,
            "sha256": entry.get("sha256"), "safety": features.get("safety"),
        })
        summary = {
            "file": out_name,
            "screen": obs["screen"],
            "kind": obs["kind"],
            "phase": obs["phase"],
            "detail_tab": obs["detail_tab"],
            "detail_tab_name": obs["detail_tab_name"],
            "lang": obs["lang"],
            "lang_method": obs["lang_probe"].get("method"),
            "selected_row": obs["selected_row"],
            "n_rows": obs["n_rows"],
            "hint_kind": features["hint"]["kind"],
            "battery_indicator_ink": features["battery_indicator_ink"],
            "safety": features.get("safety"),
            "sha256": entry.get("sha256"),
        }
        self.result["capture_checks"][out_name] = summary
        self.logger.info(
            f"capture {out_name}: screen={obs['screen']} kind={obs['kind']} "
            f"lang={obs['lang']} phase={obs['phase']} tab={obs['detail_tab']} "
            f"sel_row={obs['selected_row']} safety={((features.get('safety') or {}).get('within'))}"
        )
        return entry, obs

    # -- probe-verified navigation ----------------------------------------
    def recover_to_main(self, reason: str, max_steps: int = 14) -> dict[str, Any]:
        trail: list[dict[str, Any]] = []
        waits = 0
        last: dict[str, Any] | None = None
        for attempt in range(1, max_steps + 1):
            p = self.probe(self._tag("recover"))
            last = p
            kind = p["obs"]["kind"]
            trail.append({
                "attempt": attempt, "screen": p["screen"], "kind": kind,
                "probe": p["tag"], "nonblack_ratio": p["nonblack_ratio"],
            })
            if kind == "main":
                return {"ok": True, "attempt": attempt, "trail": trail, "probe": p}
            if kind in ("sleep", "aod", "dim", "dim_guess"):
                self.gesture("tap", f"{reason}: wake {kind} preview (swallowed)")
            elif kind == "detail":
                self.gesture("swipe_down", f"{reason}: DETAIL -> MAIN")
            elif kind == "hub":
                self.gesture("swipe_up", f"{reason}: HUB -> MAIN")
            elif kind == "subpage":
                self.raw_long_press(f"{reason}: SUBPAGE -> HUB")
            elif kind == "about":
                self.gesture("tap", f"{reason}: ABOUT -> SYSTEM")
            elif waits < 2:
                waits += 1
                trail[-1]["waited_seconds"] = 0.4
                time.sleep(0.4)
            else:
                return {
                    "ok": False, "attempt": attempt, "trail": trail, "probe": p,
                    "reason": f"unrecognized screen kind={kind}",
                }
        return {
            "ok": False, "attempt": max_steps, "trail": trail, "probe": last,
            "reason": f"could not reach MAIN within {max_steps} probe-verified steps",
        }

    def ensure_main(self, reason: str) -> dict[str, Any]:
        rec = self.recover_to_main(reason)
        if not rec["ok"]:
            self.result.setdefault("recovery_failures", []).append(_public_recovery(rec))
            raise q3.DeviceFlowError(f"{reason}: {rec.get('reason')}")
        return rec

    def align_hub_row(
        self, target: int, reason: str, max_right: int = 6,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if not (0 <= target < len(HUB_ROWS)):
            raise q3.DeviceFlowError(f"invalid HUB target row {target}")
        p = self.probe(self._tag("hub_probe"))
        if p["screen"] != "hub":
            raise q3.DeviceFlowError(f"{reason}: expected HUB, probe screen={p['screen']} kind={p['kind']}")
        cur = p["features"]["selected_row"]
        trail = [{"step": 0, "row": cur, "probe": p["tag"],
                  "clusters": len(p["features"]["bar_clusters"])}]
        rec: dict[str, Any] = {
            "reason": reason, "target": target, "ok": False, "trail": trail,
        }
        if cur is None:
            rec["error"] = "HUB selected row probe failed (no signal-green selected bar)"
            self.result["hub_alignments"].append(rec)
            raise q3.DeviceFlowError(f"{reason}: {rec['error']}")
        for attempt in range(1, max_right + 1):
            if cur == target:
                break
            expected = (cur + 1) % len(HUB_ROWS)
            self.gesture(
                "swipe_right",
                f"{reason}: HUB swipe_right {attempt}/{max_right} row {cur} -> {expected}",
            )
            p = self.probe(self._tag("hub_probe"))
            if p["screen"] != "hub":
                rec["error"] = f"HUB probe after swipe_right saw screen={p['screen']} kind={p['kind']}"
                self.result["hub_alignments"].append(rec)
                raise q3.DeviceFlowError(f"{reason}: {rec['error']}")
            new = p["features"]["selected_row"]
            cy = None
            if new is not None:
                cluster = p["features"]["bar_clusters"][new]
                cy = cluster.get("green_cy")
            trail.append({
                "step": attempt, "row": new, "expected": expected,
                "probe": p["tag"], "green_centroid_y": cy,
            })
            if new is None:
                rec["error"] = "HUB selected row probe lost after swipe_right"
                self.result["hub_alignments"].append(rec)
                raise q3.DeviceFlowError(f"{reason}: {rec['error']}")
            if new == cur:
                continue
            cur = new
        if cur != target:
            rec["error"] = f"could not select HUB row {target} within {max_right} swipe_right steps (at {cur})"
            self.result["hub_alignments"].append(rec)
            raise q3.DeviceFlowError(f"{reason}: {rec['error']} trail={trail}")
        rec.update({
            "ok": True, "swipes": len(trail) - 1,
            "last_probe": feature_summary(p),
        })
        self.result["hub_alignments"].append(rec)
        return rec, p

    def move_subpage_row(
        self, target: int, reason: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        p = self.probe(self._tag("subrow_probe"))
        if p["screen"] != "subpage":
            raise q3.DeviceFlowError(f"{reason}: expected SUBPAGE, probe screen={p['screen']} kind={p['kind']}")
        n = len(p["features"]["bar_clusters"])
        cur = p["features"]["selected_row"]
        if n < 2 or cur is None:
            raise q3.DeviceFlowError(f"{reason}: subpage row probe failed n={n} selected={cur}")
        if not (0 <= target < n):
            raise q3.DeviceFlowError(f"{reason}: invalid sub_row target {target} for n={n}")
        trail = [{"step": 0, "row": cur, "probe": p["tag"]}]
        rec: dict[str, Any] = {"reason": reason, "target": target, "rows": n, "ok": False, "trail": trail}
        if cur != target and self.sub_up_step is None and n > 2:
            self.gesture("swipe_up", f"{reason}: calibrate swipe_up row direction")
            p2 = self.probe(self._tag("subrow_probe"))
            if p2["screen"] != "subpage" or len(p2["features"]["bar_clusters"]) != n:
                raise q3.DeviceFlowError(f"{reason}: calibration probe lost subpage")
            new = p2["features"]["selected_row"]
            if new is None:
                raise q3.DeviceFlowError(f"{reason}: calibration probe selected row unknown")
            delta = (new - cur) % n
            if delta == 1:
                self.sub_up_step = 1
            elif delta == n - 1:
                self.sub_up_step = -1
            else:
                raise q3.DeviceFlowError(
                    f"{reason}: calibration swipe_up moved row {cur}->{new} unexpectedly (delta={delta})"
                )
            self.result["subpage_direction_calibration"] = {
                "n_rows": n, "from_row": cur, "to_row": new,
                "swipe_up_delta": delta, "swipe_up_step": self.sub_up_step,
            }
            trail.append({"step": 1, "row": new, "gesture": "swipe_up", "probe": p2["tag"]})
            cur = new
            p = p2
        if self.sub_up_step is None:
            fwd = (target - cur) % n
            back = (cur - target) % n
            use_delta = 1 if fwd <= back else -1
        else:
            fwd = (target - cur) % n
            back = (cur - target) % n
            use_delta = 1 if fwd <= back else -1
        guard = 0
        while cur != target:
            guard += 1
            if guard > n + 1:
                rec["error"] = "subpage row loop did not converge"
                self.result["subpage_row_moves"].append(rec)
                raise q3.DeviceFlowError(f"{reason}: {rec['error']}")
            if self.sub_up_step is None:
                gname = "swipe_up"
                step_eff = 1 if n == 2 else use_delta
            else:
                gname = "swipe_up" if use_delta == self.sub_up_step else "swipe_down"
                step_eff = use_delta
            self.gesture(
                gname,
                f"{reason}: SUBPAGE row {cur} -> target {target} (delta {use_delta:+d})",
            )
            p = self.probe(self._tag("subrow_probe"))
            if p["screen"] != "subpage":
                rec["error"] = f"left subpage after row swipe: screen={p['screen']} kind={p['kind']}"
                self.result["subpage_row_moves"].append(rec)
                raise q3.DeviceFlowError(f"{reason}: {rec['error']}")
            if len(p["features"]["bar_clusters"]) != n:
                rec["error"] = f"subpage row count changed {n} -> {len(p['features']['bar_clusters'])}"
                self.result["subpage_row_moves"].append(rec)
                raise q3.DeviceFlowError(f"{reason}: {rec['error']}")
            new = p["features"]["selected_row"]
            if new is None:
                rec["error"] = "selected row probe lost after vertical swipe"
                self.result["subpage_row_moves"].append(rec)
                raise q3.DeviceFlowError(f"{reason}: {rec['error']}")
            expected = (cur + step_eff) % n
            trail.append({
                "step": guard, "row": new, "expected": expected,
                "gesture": gname, "probe": p["tag"],
            })
            if new != expected:
                rec["error"] = (
                    f"row swipe moved {cur}->{new}, expected {expected} "
                    f"(calibrated swipe_up_step={self.sub_up_step})"
                )
                self.result["subpage_row_moves"].append(rec)
                raise q3.DeviceFlowError(f"{reason}: {rec['error']}")
            cur = new
        rec.update({"ok": True, "last_probe": feature_summary(p)})
        self.result["subpage_row_moves"].append(rec)
        return rec, p

    def enter_hub_row(self, row: int, reason: str) -> dict[str, Any]:
        rec_main = self.ensure_main(reason)
        self.gesture("swipe_down", f"{reason}: MAIN -> HUB")
        hp = self.probe(self._tag("hub_enter"))
        if hp["screen"] != "hub":
            raise q3.DeviceFlowError(f"{reason}: swipe_down did not reach HUB (screen={hp['screen']} kind={hp['kind']})")
        align_rec, _ = self.align_hub_row(row, reason)
        self.gesture("tap", f"{reason}: HUB row {row} ({HUB_ROWS[row]}) -> subpage")
        sp = self.probe(self._tag("subpage_enter"))
        if sp["screen"] != "subpage":
            raise q3.DeviceFlowError(f"{reason}: tap did not open subpage (screen={sp['screen']} kind={sp['kind']})")
        expected_count = SUBPAGE_COUNTS[HUB_ROWS[row]]
        got_count = len(sp["features"]["bar_clusters"])
        if got_count != expected_count:
            raise q3.DeviceFlowError(
                f"{reason}: opened subpage row count {got_count}, expected {expected_count} for {HUB_ROWS[row]}"
            )
        row_rec: dict[str, Any] = {"requested_sub_row": 0}
        if sp["features"]["selected_row"] != 0:
            row_rec, sp = self.move_subpage_row(0, f"{reason}: reset sub_row 0")
        return {
            "main_recovery": _public_recovery(rec_main),
            "hub_align": align_rec,
            "subpage_probe": feature_summary(sp),
            "sub_row_reset": row_rec,
            "probe": sp,
        }

    def ensure_language_en(self, reason: str) -> dict[str, Any]:
        rec_main = self.ensure_main(reason)
        p0 = rec_main["probe"]
        main_lang = language_from_main(p0["features"])
        record: dict[str, Any] = {
            "reason": reason,
            "main_probe": feature_summary(p0),
            "main_language": main_lang,
        }
        if main_lang["lang"] == "en":
            record.update({"ok": True, "toggled": False, "skipped": True, "why": "main probe EN"})
            self.logger.info(f"{reason}: already EN (skipped language toggle)")
            return record

        self.gesture("swipe_down", f"{reason}: MAIN -> HUB")
        hp = self.probe(self._tag("lang_hub"))
        if hp["screen"] != "hub":
            raise q3.DeviceFlowError(f"{reason}: swipe_down did not reach HUB (screen={hp['screen']})")
        align_rec, _ = self.align_hub_row(4, f"{reason}: HUB -> SYSTEM row4")
        self.gesture("tap", f"{reason}: open SYSTEM subpage")
        sp = self.probe(self._tag("lang_system"))
        if sp["screen"] != "subpage" or len(sp["features"]["bar_clusters"]) != 4:
            raise q3.DeviceFlowError(
                f"{reason}: expected SYSTEM subpage (4 rows), screen={sp['screen']} "
                f"rows={len(sp['features']['bar_clusters'])}"
            )
        if sp["features"]["selected_row"] != 0:
            _, sp = self.move_subpage_row(0, f"{reason}: SYSTEM sub_row -> 0")
            sp = self.probe(self._tag("lang_system"))
        if sp["features"]["selected_row"] != 0:
            raise q3.DeviceFlowError(f"{reason}: SYSTEM sub_row is not 0 after alignment")
        before = system_row0_language(sp["rgb"], sp["width"], sp["height"], sp["features"])
        record["hub_align"] = align_rec
        record["system_before"] = before
        toggled = False
        if before["lang"] == "zh":
            g = self.gesture("tap", f"{reason}: SYSTEM row0 language ZH -> EN")
            sp2 = self.probe(self._tag("lang_system"))
            if sp2["screen"] != "subpage" or len(sp2["features"]["bar_clusters"]) != 4:
                raise q3.DeviceFlowError(f"{reason}: left SYSTEM after language tap")
            if sp2["features"]["selected_row"] != 0:
                raise q3.DeviceFlowError(f"{reason}: SYSTEM row selection changed after language tap")
            after = system_row0_language(sp2["rgb"], sp2["width"], sp2["height"], sp2["features"])
            record["toggle_gesture_seq"] = g.get("seq")
            record["system_after"] = after
            record["system_after_probe"] = feature_summary(sp2)
            if after["lang"] != "en":
                raise q3.DeviceFlowError(f"{reason}: SYSTEM row0 still not EN after toggle: {after}")
            toggled = True
        elif before["lang"] == "en":
            record["system_after"] = before
        else:
            raise q3.DeviceFlowError(f"{reason}: SYSTEM row0 language probe unknown: {before}")

        self.raw_long_press(f"{reason}: SYSTEM long press -> HUB")
        hp2 = self.probe(self._tag("lang_hub"))
        if hp2["screen"] != "hub":
            raise q3.DeviceFlowError(f"{reason}: long press did not return to HUB (screen={hp2['screen']})")
        self.gesture("swipe_up", f"{reason}: HUB -> MAIN")
        mp = self.probe(self._tag("lang_main"))
        if mp["screen"] != "main":
            raise q3.DeviceFlowError(f"{reason}: swipe_up did not return MAIN (screen={mp['screen']})")
        after_main = language_from_main(mp["features"])
        record["main_after"] = after_main
        record["main_probe_after"] = feature_summary(mp)
        if after_main["lang"] != "en":
            raise q3.DeviceFlowError(f"{reason}: MAIN language probe not EN after restore: {after_main}")
        record.update({"ok": True, "toggled": toggled, "skipped": False})
        return record

    def ensure_phase_normal(self, reason: str) -> dict[str, Any]:
        # Sample the deterministic 7-phase cycle and classify every sample.
        samples: list[dict[str, Any]] = []
        first = self.probe(self._tag("phase_scan"))
        if first["screen"] != "main":
            raise q3.DeviceFlowError(f"{reason}: phase scan not on MAIN (screen={first['screen']})")
        samples.append({
            "sample": 0, "probe": first["tag"],
            "green_pixels": first["green_pixels"],
            "phase_class": first["phase"],
            "nonblack_ratio": first["nonblack_ratio"],
        })
        for i in range(1, 7):
            self.gesture("tap", f"{reason}: phase scan {i}/6 sample next phase")
            p = self.probe(self._tag("phase_scan"))
            if p["screen"] != "main":
                raise q3.DeviceFlowError(f"{reason}: phase scan left MAIN at sample {i} (screen={p['screen']})")
            samples.append({
                "sample": i, "probe": p["tag"],
                "green_pixels": p["green_pixels"],
                "phase_class": p["phase"],
                "nonblack_ratio": p["nonblack_ratio"],
            })
        max_green = max(s["green_pixels"] for s in samples)
        candidates = [
            s for s in samples
            if s["phase_class"] == "normal" and s["green_pixels"] >= NORMAL_GREEN_MIN
        ]
        if candidates:
            best = max(candidates, key=lambda s: s["green_pixels"])
        else:
            best = max(samples, key=lambda s: s["green_pixels"])
        if best["green_pixels"] < NORMAL_GREEN_MIN:
            raise q3.DeviceFlowError(
                f"{reason}: no NORMAL phase sample found (max green={max_green}, samples={samples})"
            )
        steps = q4.phase_align_steps(best["sample"], 6, 7)
        for k in range(steps):
            self.gesture(
                "tap",
                f"{reason}: align NORMAL (best sample {best['sample']}) tap {k + 1}/{steps}",
            )
        verify = self.probe(self._tag("phase_verify"))
        threshold = max(NORMAL_GREEN_MIN, int(max_green * STEP_GREEN_RATIO))
        verify_ok = (
            verify["screen"] == "main"
            and verify["phase"] == "normal"
            and verify["green_pixels"] >= threshold
        )
        info = {
            "ok": bool(verify_ok),
            "method": "7-sample tap scan + phase accent class + signal-green threshold",
            "samples": samples,
            "normal_sample_index": best["sample"],
            "taps_scanned": 6,
            "taps_align": steps,
            "max_green_pixels": max_green,
            "verify_green_pixels": verify["green_pixels"],
            "verify_threshold": threshold,
            "verify_phase_class": verify["phase"],
            "verify_probe": feature_summary(verify),
            "normal_candidates": [s["sample"] for s in candidates],
        }
        if not verify_ok:
            raise q3.DeviceFlowError(
                f"{reason}: NORMAL verification failed: phase={verify['phase']} "
                f"green={verify['green_pixels']} threshold={threshold}"
            )
        return info


# ---------------------------------------------------------------------------
# Device v0.5 steps
# ---------------------------------------------------------------------------


def _require_obs(
    obs: dict[str, Any], *, file: str, screen: str | None = None,
    lang: str | None = None, phase: str | None = None,
    tab: str | None = None, kind: str | None = None,
    selected_row: int | None = None, n_rows: int | None = None,
) -> list[str]:
    errors: list[str] = []
    if screen is not None and obs.get("screen") != screen:
        errors.append(f"{file}: screen={obs.get('screen')} expected {screen}")
    if kind is not None and obs.get("kind") != kind:
        errors.append(f"{file}: kind={obs.get('kind')} expected {kind}")
    if lang is not None and obs.get("lang") != lang:
        errors.append(f"{file}: lang={obs.get('lang')} expected {lang} ({obs.get('lang_probe')})")
    if phase is not None and obs.get("phase") != phase:
        errors.append(f"{file}: phase={obs.get('phase')} expected {phase}")
    if tab is not None and obs.get("detail_tab_name") != tab:
        errors.append(f"{file}: tab={obs.get('detail_tab_name')} expected {tab}")
    if selected_row is not None and obs.get("selected_row") != selected_row:
        errors.append(f"{file}: selected_row={obs.get('selected_row')} expected {selected_row}")
    if n_rows is not None and obs.get("n_rows") != n_rows:
        errors.append(f"{file}: n_rows={obs.get('n_rows')} expected {n_rows}")
    return errors


def step_align_start(flow: V05DeviceFlow) -> dict[str, Any]:
    rec = flow.ensure_main("start alignment")
    p = rec["probe"]
    info = {
        "ok": True,
        "recovery": _public_recovery(rec),
        "main_probe": feature_summary(p),
        "main_screen": p["screen"],
        "main_lang": language_from_main(p["features"]),
        "main_phase": p["phase"],
        "main_sel_row": p["features"]["selected_row"],
    }
    flow.result["start_alignment"] = info
    return info


def step_align_language_en(flow: V05DeviceFlow) -> dict[str, Any]:
    info = flow.ensure_language_en("initial EN alignment")
    flow.result["initial_language"] = info
    return info


def step_align_phase_normal(flow: V05DeviceFlow) -> dict[str, Any]:
    rec = flow.ensure_main("phase align: ensure MAIN")
    p = rec["probe"]
    lang = language_from_main(p["features"])
    if lang["lang"] != "en":
        raise q3.DeviceFlowError(f"phase align requires EN at start, probe={lang}")
    info = flow.ensure_phase_normal("phase align")
    flow.result["phase_alignment"] = info
    return info


def step_main_en_phases(flow: V05DeviceFlow) -> dict[str, Any]:
    check = flow.probe(flow._tag("main_pre"), base=None)
    if check["screen"] != "main" or check["phase"] != "normal":
        raise q3.DeviceFlowError(
            f"main_en_phases precondition failed: screen={check['screen']} phase={check['phase']}"
        )
    if language_from_main(check["features"])["lang"] != "en":
        raise q3.DeviceFlowError("main_en_phases precondition language not EN")
    errors: list[str] = []
    files: list[str] = []
    hashes: dict[str, str] = {}
    entry, obs = flow.capture_observed("main_normal_en.png")
    errors += _require_obs(obs, file="main_normal_en.png", screen="main", lang="en", phase="normal")
    files.append(entry["file"]); hashes["main_normal_en.png"] = entry["sha256"]
    prev = "normal"
    for label, filename in (
        ("pace", "main_pace_en.png"),
        ("warn80", "main_warn80_en.png"),
        ("crit95", "main_crit95_en.png"),
        ("over", "main_over_en.png"),
    ):
        g = flow.gesture("tap", f"MAIN EN {prev} -> {label}")
        entry, obs = flow.capture_observed(filename, [g])
        errors += _require_obs(obs, file=filename, screen="main", lang="en", phase=label)
        files.append(entry["file"]); hashes[filename] = entry["sha256"]
        prev = label
    for label in ("stale", "offline", "normal"):
        flow.gesture("tap", f"MAIN EN {prev} -> {label} (wrap to NORMAL)")
        prev = label
    wrap = flow.probe(flow._tag("main_wrap"))
    wrap_ok = (
        wrap["screen"] == "main"
        and wrap["phase"] == "normal"
        and wrap["green_pixels"] >= NORMAL_GREEN_MIN
    )
    if not wrap_ok:
        errors.append(
            f"wrap to NORMAL failed: screen={wrap['screen']} phase={wrap['phase']} "
            f"green={wrap['green_pixels']}"
        )
    if len(set(hashes.values())) != len(hashes):
        errors.append("MAIN phase captures are not all pixel-distinct")
    info = {
        "files": files,
        "hashes": hashes,
        "wrap_probe": feature_summary(wrap),
        "wrap_ok": wrap_ok,
        "errors": errors,
    }
    flow.result["main_phases"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def _main_state_probe(flow: V05DeviceFlow, tag_prefix: str, *, expect_lang: str | None = None) -> dict[str, Any]:
    rec = flow.ensure_main(tag_prefix)
    p = rec["probe"]
    lang = language_from_main(p["features"])
    if expect_lang is not None and lang["lang"] != expect_lang:
        raise q3.DeviceFlowError(
            f"{tag_prefix}: expected MAIN lang {expect_lang}, probe={lang}"
        )
    return p


def step_hub_system_zh(flow: V05DeviceFlow) -> dict[str, Any]:
    p = _main_state_probe(flow, "hub/sys", expect_lang="en")
    if p["phase"] != "normal":
        raise q3.DeviceFlowError(f"HUB step requires MAIN NORMAL, phase={p['phase']}")
    flow.gesture("swipe_down", "MAIN EN -> HUB")
    hp = flow.probe(flow._tag("hub_enter"))
    if hp["screen"] != "hub":
        raise q3.DeviceFlowError(f"swipe_down did not reach HUB (screen={hp['screen']})")
    align0, hp0 = flow.align_hub_row(0, "HUB reset row0")
    entry, obs = flow.capture_observed("hub.png")
    errors = _require_obs(obs, file="hub.png", screen="hub", lang="en", selected_row=0, n_rows=6)
    flow.gesture("swipe_right", "HUB row0 -> row1")
    hp1 = flow.probe(flow._tag("hub_row"))
    if hp1["screen"] != "hub" or hp1["features"]["selected_row"] != 1:
        raise q3.DeviceFlowError(
            f"HUB row1 probe failed: screen={hp1['screen']} sel={hp1['features']['selected_row']}"
        )
    flow.gesture("swipe_right", "HUB row1 -> row2")
    hp2 = flow.probe(flow._tag("hub_row"))
    if hp2["screen"] != "hub" or hp2["features"]["selected_row"] != 2:
        raise q3.DeviceFlowError(
            f"HUB row2 probe failed: screen={hp2['screen']} sel={hp2['features']['selected_row']}"
        )
    entry2, obs2 = flow.capture_observed("hub_row2.png")
    errors += _require_obs(obs2, file="hub_row2.png", screen="hub", lang="en", selected_row=2, n_rows=6)
    align4, hp4 = flow.align_hub_row(4, "HUB -> SYSTEM row4")
    flow.gesture("tap", "HUB SYSTEM row4 -> SYSTEM subpage")
    sp = flow.probe(flow._tag("system_enter"))
    if sp["screen"] != "subpage" or len(sp["features"]["bar_clusters"]) != 4:
        raise q3.DeviceFlowError(
            f"SYSTEM subpage entry failed: screen={sp['screen']} rows={len(sp['features']['bar_clusters'])}"
        )
    if sp["features"]["selected_row"] != 0:
        _, sp = flow.move_subpage_row(0, "SYSTEM reset sub_row0")
        sp = flow.probe(flow._tag("system_row0"))
    if sp["features"]["selected_row"] != 0:
        raise q3.DeviceFlowError("SYSTEM sub_row is not 0")
    sys_lang = system_row0_language(sp["rgb"], sp["width"], sp["height"], sp["features"])
    entry3, obs3 = flow.capture_observed("subpage_system.png")
    errors += _require_obs(
        obs3, file="subpage_system.png", screen="subpage", lang="en", selected_row=0, n_rows=4
    )
    if sys_lang["lang"] != "en":
        errors.append(f"subpage_system.png system value language={sys_lang}")
    g = flow.gesture("tap", "SYSTEM row0 language EN -> ZH")
    sp2 = flow.probe(flow._tag("system_zh"))
    if sp2["screen"] != "subpage" or len(sp2["features"]["bar_clusters"]) != 4:
        raise q3.DeviceFlowError("SYSTEM subpage lost after language toggle")
    sys_lang_zh = system_row0_language(sp2["rgb"], sp2["width"], sp2["height"], sp2["features"])
    entry4, obs4 = flow.capture_observed("subpage_system_zh.png", [g])
    errors += _require_obs(
        obs4, file="subpage_system_zh.png", screen="subpage", lang="zh", selected_row=0, n_rows=4
    )
    if sys_lang_zh["lang"] != "zh":
        errors.append(f"subpage_system_zh.png system value language={sys_lang_zh}")
    lp = flow.raw_long_press("SUBPAGE SYSTEM long press -> HUB")
    hp_back = flow.probe(flow._tag("hub_back"))
    if hp_back["screen"] != "hub":
        raise q3.DeviceFlowError(
            f"long press from SYSTEM did not return HUB (screen={hp_back['screen']} kind={hp_back['kind']})"
        )
    hub_row_retained = hp_back["features"]["selected_row"]
    flow.gesture("swipe_up", "HUB -> MAIN (ZH)")
    mp = flow.probe(flow._tag("main_zh"))
    entry5, obs5 = flow.capture_observed("main_zh.png")
    errors += _require_obs(obs5, file="main_zh.png", screen="main", lang="zh", phase="normal")
    flow.result["zh_main_observation"] = obs5["lang_probe"]
    info = {
        "files": ["hub.png", "hub_row2.png", "subpage_system.png", "subpage_system_zh.png", "main_zh.png"],
        "hub_align_row0": align0,
        "hub_align_row4": align4,
        "hub_row_retained_after_subpage_long_press": hub_row_retained,
        "system_language_before": sys_lang,
        "system_language_after": sys_lang_zh,
        "long_press_down_op": lp.get("down_operation_id"),
        "main_zh_probe": feature_summary(mp),
        "errors": errors,
    }
    flow.result["hub_system_zh"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def _value_box_for_row(features: dict[str, Any], row: int) -> list[int] | None:
    clusters = features["bar_clusters"]
    if row < 0 or row >= len(clusters):
        return None
    c = clusters[row]
    y0, y1 = int(c["y0"]), int(c["y1"])
    cy = (y0 + y1) / 2.0
    card_h = y1 - y0 + 1
    half = 16 if card_h < 40 else max(8, min(16, card_h // 2 - 4))
    return [340, 446, int(cy - half), int(cy + half) + 1]


def step_display_large(flow: V05DeviceFlow) -> dict[str, Any]:
    p = _main_state_probe(flow, "display_large", expect_lang="zh")
    if p["phase"] != "normal":
        raise q3.DeviceFlowError(f"DISPLAY step requires MAIN NORMAL, phase={p['phase']}")
    flow.gesture("swipe_down", "MAIN ZH -> HUB")
    hp = flow.probe(flow._tag("hub_enter"))
    if hp["screen"] != "hub":
        raise q3.DeviceFlowError(f"swipe_down did not reach HUB (screen={hp['screen']})")
    align0, _ = flow.align_hub_row(0, "DISPLAY: HUB -> row0")
    flow.gesture("tap", "HUB DISPLAY row0 -> DISPLAY subpage")
    sp = flow.probe(flow._tag("display_enter"))
    if sp["screen"] != "subpage" or len(sp["features"]["bar_clusters"]) != 4:
        raise q3.DeviceFlowError(
            f"DISPLAY subpage entry failed: screen={sp['screen']} rows={len(sp['features']['bar_clusters'])}"
        )
    if sp["features"]["selected_row"] != 0:
        _, sp = flow.move_subpage_row(0, "DISPLAY reset sub_row0")
        sp = flow.probe(flow._tag("display_row0"))
    entry, obs = flow.capture_observed("subpage_display_zh.png")
    errors = _require_obs(
        obs, file="subpage_display_zh.png", screen="subpage", lang="zh", selected_row=0, n_rows=4
    )
    _, sp1 = flow.move_subpage_row(1, "DISPLAY row0 -> row1 (large type)")
    pre = flow.probe(flow._tag("display_row1_pre"))
    if pre["features"]["selected_row"] != 1:
        raise q3.DeviceFlowError("DISPLAY row1 not selected before large toggle")
    box = _value_box_for_row(pre["features"], 1)
    g = flow.gesture("tap", "DISPLAY row1 toggle large_type ON")
    post = flow.probe(flow._tag("display_row1_post"))
    if post["screen"] != "subpage" or post["features"]["selected_row"] != 1:
        raise q3.DeviceFlowError("DISPLAY row1 lost after large toggle")
    changed = region_changed_pixels(pre["rgb"], post["rgb"], pre["width"], *box) if box else -1
    if changed <= 5:
        errors.append(f"DISPLAY row1 value did not change on large_type ON (changed={changed} box={box})")
    entry2, obs2 = flow.capture_observed("subpage_display_large.png", [g])
    errors += _require_obs(
        obs2, file="subpage_display_large.png", screen="subpage", lang="zh", selected_row=1, n_rows=4
    )
    lp = flow.raw_long_press("SUBPAGE DISPLAY long press -> HUB")
    hp2 = flow.probe(flow._tag("hub_back"))
    if hp2["screen"] != "hub":
        raise q3.DeviceFlowError(f"DISPLAY long press did not return HUB (screen={hp2['screen']})")
    if hp2["features"]["selected_row"] != 0:
        flow.align_hub_row(0, "DISPLAY back: HUB -> row0")
    flow.gesture("swipe_up", "HUB -> MAIN (ZH large)")
    mp = flow.probe(flow._tag("main_large"))
    entry3, obs3 = flow.capture_observed("main_large.png")
    errors += _require_obs(obs3, file="main_large.png", screen="main", phase="normal")
    main_zh_rgb = None
    main_zh_path = flow.out / "main_zh.png"
    if main_zh_path.is_file():
        _, _, main_zh_rgb = q3.decode_png_rgb(main_zh_path)
    diff = (
        q3.compare_rgb(480, 480, obs3["rgb"], main_zh_rgb)
        if main_zh_rgb is not None else {}
    )
    changed_ratio = diff.get("changed_pixel_ratio")
    if changed_ratio is None or changed_ratio < 0.03:
        errors.append(f"main_large.png does not differ enough from main_zh.png (ratio={changed_ratio})")
    if obs3["lang"] != "zh":
        errors.append(f"main_large.png language probe={obs3['lang']} ({obs3['lang_probe']}) expected zh")
    info = {
        "files": ["subpage_display_zh.png", "subpage_display_large.png", "main_large.png"],
        "hub_align_row0": align0,
        "large_toggle_value_changed_pixels": changed,
        "large_toggle_box": box,
        "main_large_vs_zh_changed_ratio": changed_ratio,
        "main_large_hint_kind": obs3["features"]["hint"]["kind"],
        "main_large_lang_probe": obs3["lang_probe"],
        "long_press_down_op": lp.get("down_operation_id"),
        "errors": errors,
    }
    flow.result["display_large"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def step_restore_large_off(flow: V05DeviceFlow) -> dict[str, Any]:
    p = _main_state_probe(flow, "restore_large")
    if p["phase"] != "normal":
        raise q3.DeviceFlowError(f"restore_large: MAIN phase={p['phase']}, expected normal")
    flow.gesture("swipe_down", "MAIN -> HUB (restore large OFF)")
    hp = flow.probe(flow._tag("hub_enter"))
    if hp["screen"] != "hub":
        raise q3.DeviceFlowError(f"restore_large: swipe_down did not reach HUB (screen={hp['screen']})")
    flow.align_hub_row(0, "restore_large: HUB -> DISPLAY row0")
    flow.gesture("tap", "HUB DISPLAY row0 -> DISPLAY subpage")
    sp = flow.probe(flow._tag("display_enter"))
    if sp["screen"] != "subpage" or len(sp["features"]["bar_clusters"]) != 4:
        raise q3.DeviceFlowError("restore_large: DISPLAY subpage entry failed")
    _, sp1 = flow.move_subpage_row(1, "restore_large: row0 -> row1")
    pre = flow.probe(flow._tag("display_row1_pre"))
    if pre["features"]["selected_row"] != 1:
        raise q3.DeviceFlowError("restore_large: DISPLAY row1 not selected")
    box = _value_box_for_row(pre["features"], 1)
    g = flow.gesture("tap", "DISPLAY row1 toggle large_type OFF")
    post = flow.probe(flow._tag("display_row1_post"))
    if post["screen"] != "subpage" or post["features"]["selected_row"] != 1:
        raise q3.DeviceFlowError("restore_large: DISPLAY row1 lost after toggle")
    changed = region_changed_pixels(pre["rgb"], post["rgb"], pre["width"], *box) if box else -1
    if changed <= 5:
        raise q3.DeviceFlowError(f"restore_large: value did not change on large_type OFF (changed={changed})")
    flow.raw_long_press("SUBPAGE DISPLAY long press -> HUB (restore large)")
    hp2 = flow.probe(flow._tag("hub_back"))
    if hp2["screen"] != "hub":
        raise q3.DeviceFlowError(f"restore_large: long press did not return HUB (screen={hp2['screen']})")
    flow.align_hub_row(0, "restore_large: HUB cleanup row0")
    flow.gesture("swipe_up", "HUB -> MAIN (ZH normal)")
    mp = flow.probe(flow._tag("main_restored"))
    if mp["screen"] != "main":
        raise q3.DeviceFlowError(f"restore_large: not on MAIN (screen={mp['screen']})")
    info = {
        "ok": True,
        "display_row1_toggle_changed_pixels": changed,
        "main_lang_after": language_from_main(mp["features"]),
        "main_phase_after": mp["phase"],
    }
    flow.result["restore_large"] = info
    return info


def step_lowbattery_4(flow: V05DeviceFlow) -> dict[str, Any]:
    p = _main_state_probe(flow, "lowbattery", expect_lang="en")
    flow.gesture("swipe_down", "MAIN EN -> HUB (low battery)")
    hp = flow.probe(flow._tag("hub_enter"))
    if hp["screen"] != "hub":
        raise q3.DeviceFlowError(f"lowbattery: swipe_down did not reach HUB (screen={hp['screen']})")
    flow.align_hub_row(4, "lowbattery: HUB -> SYSTEM row4")
    flow.gesture("tap", "HUB SYSTEM row4 -> SYSTEM subpage")
    sp = flow.probe(flow._tag("system_enter"))
    if sp["screen"] != "subpage" or len(sp["features"]["bar_clusters"]) != 4:
        raise q3.DeviceFlowError("lowbattery: SYSTEM subpage entry failed")
    _, sp = flow.move_subpage_row(1, "lowbattery: SYSTEM row0 -> row1")
    trail: list[dict[str, Any]] = []
    found = False
    for attempt in range(0, 6):
        probe = flow.probe(flow._tag("battery_probe"))
        if probe["features"]["selected_row"] != 1:
            raise q3.DeviceFlowError("lowbattery: SYSTEM row1 not selected during battery cycle")
        val = system_row1_battery(probe["rgb"], probe["width"], probe["height"], probe["features"])
        trail.append({"attempt": attempt, "value": val["value"], "probe": probe["tag"],
                      "bw": (val.get("probe") or {}).get("bw"), "ink": (val.get("probe") or {}).get("ink")})
        if val["value"] == "4":
            found = True
            break
        if attempt == 5:
            break
        flow.gesture("tap", f"SYSTEM row1 battery demo -> next (attempt {attempt + 1})")
    if not found:
        raise q3.DeviceFlowError(f"lowbattery: could not reach battery demo 4% by probe: {trail}")
    entry, obs = flow.capture_observed("subpage_system_battery4.png")
    errors = _require_obs(
        obs, file="subpage_system_battery4.png", screen="subpage", lang="en", selected_row=1, n_rows=4
    )
    sp_final = flow.probe(flow._tag("battery_final"))
    val_final = system_row1_battery(sp_final["rgb"], sp_final["width"], sp_final["height"], sp_final["features"])
    if val_final["value"] != "4":
        errors.append(f"battery value re-probe after capture = {val_final}")
    flow.raw_long_press("SUBPAGE SYSTEM long press -> HUB (battery 4%)")
    hp2 = flow.probe(flow._tag("hub_back"))
    if hp2["screen"] != "hub":
        raise q3.DeviceFlowError(f"lowbattery: long press did not return HUB (screen={hp2['screen']})")
    flow.gesture("swipe_up", "HUB -> MAIN (EN, battery 4%)")
    mp = flow.probe(flow._tag("main_lowbattery"))
    entry2, obs2 = flow.capture_observed("main_lowbattery_4.png")
    errors += _require_obs(obs2, file="main_lowbattery_4.png", screen="main", lang="en", phase="normal")
    if obs2["features"]["battery_indicator_ink"] < 30:
        errors.append("main_lowbattery_4.png battery indicator not visible in topbar")
    if obs2["features"]["hint"]["kind"] != "low_power_bar":
        errors.append(
            f"main_lowbattery_4.png hint kind={obs2['features']['hint']['kind']} expected low_power_bar"
        )
    info = {
        "files": ["subpage_system_battery4.png", "main_lowbattery_4.png"],
        "battery_cycle_trail": trail,
        "battery_final_reprobe": val_final,
        "main_lowbattery_probe": feature_summary(mp),
        "errors": errors,
    }
    flow.result["lowbattery"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def _wake_from_preview(
    flow: V05DeviceFlow, base_features: dict[str, Any], tag_prefix: str, reason: str,
    max_taps: int = POWER_WAKE_MAX_TAPS,
) -> dict[str, Any]:
    taps: list[dict[str, Any]] = []
    last: dict[str, Any] | None = None
    kind = None
    ok = False
    for attempt in range(max_taps):
        g = flow.gesture("tap", f"{reason} attempt {attempt + 1}")
        taps.append({
            "seq": g.get("seq"), "operation_id": g.get("operation_id"),
            "wall_ms": g.get("wall_ms"), "duration_ms": g.get("duration_ms"),
        })
        last = flow.probe(flow._tag(tag_prefix), base=base_features)
        kind = last["obs"]["kind"]
        if kind == "subpage":
            ok = True
            break
    return {"ok": ok, "taps": taps, "probe": last, "kind": kind}


def _ensure_active_system_row(
    flow: V05DeviceFlow, base_features: dict[str, Any], tag_prefix: str, reason: str,
) -> dict[str, Any]:
    p = flow.probe(flow._tag(tag_prefix), base=base_features)
    if p["obs"]["kind"] == "subpage" and p["features"]["selected_row"] == 2:
        return {"ok": True, "initial_kind": "subpage", "taps": [], "probe": p}
    if p["obs"]["kind"] in ("aod", "sleep", "dim"):
        wake = _wake_from_preview(flow, base_features, tag_prefix, reason)
        return {
            "ok": wake["ok"],
            "initial_kind": p["obs"]["kind"],
            "taps": wake["taps"],
            "probe": wake["probe"],
            "kind_after": wake["kind"],
        }
    return {"ok": False, "initial_kind": p["obs"]["kind"], "probe": p,
            "reason": f"{reason}: unexpected observation kind={p['obs']['kind']}"}


def _capture_power_preview(
    flow: V05DeviceFlow, base_features: dict[str, Any], base_rgb: bytes,
    *, target: str, out_name: str, wake_name: str, direction_sign: int,
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    ens = _ensure_active_system_row(flow, base_features, f"pre_{target}", f"wake before {target}")
    if not ens["ok"]:
        raise q3.DeviceFlowError(f"not ACTIVE SYSTEM row2 before {target} capture: {ens.get('reason')}")
    gname = "tap" if direction_sign > 0 else "swipe_left"
    g = flow.gesture(gname, f"enter {target.upper()} preview from ACTIVE SYSTEM row2 (dir {direction_sign:+d})")
    entry, obs = flow.capture_observed(out_name, [g], base=base_features)
    if obs["kind"] != target:
        errors.append(f"{out_name}: kind={obs['kind']} expected {target}")
    rec: dict[str, Any] = {
        "sign": direction_sign, "gesture": gname, "file": out_name,
        "classified": obs["kind"],
        "nonblack_ratio": obs["features"]["nonblack_ratio"],
        "mean_luminance": obs["features"]["mean_luminance"],
        "unique_colors": obs["features"].get("unique_colors"),
        "enter_operation_id": g.get("operation_id"),
    }
    if obs["kind"] == "sleep" and obs["features"]["nonblack_ratio"] >= 0.004:
        errors.append(f"{out_name}: sleep nonblack_ratio={obs['features']['nonblack_ratio']}")
    wake_g = flow.gesture("tap", f"wake from {target.upper()} preview (pointer down swallowed)")
    w_entry, w_obs = flow.capture_observed(wake_name, [wake_g], base=base_features)
    if w_obs["kind"] != "subpage":
        errors.append(f"{wake_name}: kind={w_obs['kind']} expected active subpage (wake swallowed)")
    if w_obs["features"]["selected_row"] != 2:
        errors.append(f"{wake_name}: selected_row={w_obs['features']['selected_row']} expected 2")
    diff = q3.compare_rgb(480, 480, w_obs["rgb"], base_rgb) if len(w_obs["rgb"]) == len(base_rgb) else {}
    changed = diff.get("changed_pixel_ratio")
    same = bool(changed is not None and changed < POWER_SAME_SCREEN_MAX_CHANGED_RATIO)
    if not same:
        errors.append(f"{wake_name}: changed vs base = {changed}, expected same SYSTEM screen")
    rec["wake"] = {
        "file": wake_name, "classified": w_obs["kind"],
        "changed_pixel_ratio_vs_base": changed, "same_screen_estimate": same,
        "selected_row": w_obs["features"]["selected_row"],
        "wake_tap_operation_id": wake_g.get("operation_id"),
    }
    return rec, errors


def step_power_probe(flow: V05DeviceFlow) -> dict[str, Any]:
    p = _main_state_probe(flow, "power_probe", expect_lang="en")
    flow.gesture("swipe_down", "MAIN EN -> HUB (power probe)")
    hp = flow.probe(flow._tag("hub_enter"))
    if hp["screen"] != "hub":
        raise q3.DeviceFlowError(f"power_probe: swipe_down did not reach HUB (screen={hp['screen']})")
    flow.align_hub_row(4, "power_probe: HUB -> SYSTEM row4")
    flow.gesture("tap", "HUB SYSTEM row4 -> SYSTEM subpage")
    sp = flow.probe(flow._tag("system_enter"))
    if sp["screen"] != "subpage" or len(sp["features"]["bar_clusters"]) != 4:
        raise q3.DeviceFlowError("power_probe: SYSTEM subpage entry failed")
    _, sp2 = flow.move_subpage_row(2, "power_probe: SYSTEM row0 -> row2 power mode")
    base = flow.probe(flow._tag("power_base_active"))
    if base["screen"] != "subpage" or base["features"]["selected_row"] != 2:
        raise q3.DeviceFlowError(
            f"power_probe: base not SYSTEM row2 (screen={base['screen']} sel={base['features']['selected_row']})"
        )
    base_features = base["features"]
    flow.result["power_base_probe"] = feature_summary(base)
    pp: dict[str, Any] = {
        "base": feature_summary(base),
        "probes": {},
        "directions": {},
        "captured": {},
        "base_rgb_sha256": hashlib.sha256(base["rgb"]).hexdigest(),
    }
    flow.result["power_preview"] = pp
    probe_classes: dict[str, str] = {}
    for sign, gname in ((1, "tap"), (-1, "swipe_left")):
        label = "plus" if sign > 0 else "minus"
        ens = _ensure_active_system_row(flow, base_features, f"pre_probe_{label}", "power probe pre-active")
        if not ens["ok"]:
            raise q3.DeviceFlowError(f"power_probe: not active before probe {sign:+d}: {ens.get('reason')}")
        g = flow.gesture(gname, f"SYSTEM row2 power mode probe direction {sign:+d}")
        probe = flow.probe(flow._tag(f"power_probe_{label}"), base=base_features)
        cls = probe["obs"]["kind"]
        probe_classes[str(sign)] = cls
        info: dict[str, Any] = {
            "direction": sign, "gesture": gname,
            "gesture_seq": g.get("seq"), "gesture_operation_id": g.get("operation_id"),
            "preview_class": cls, "probe": feature_summary(probe),
        }
        if cls in ("aod", "sleep", "dim"):
            if cls not in pp["directions"]:
                pp["directions"][cls] = sign
            wake = _wake_from_preview(
                flow, base_features, f"power_wake_{label}",
                f"wake from {cls} preview after probe dir {sign:+d}",
            )
            info["wake_ok"] = bool(wake["ok"])
            info["wake_taps"] = wake["taps"]
            info["wake_kind"] = wake["kind"]
            if wake["ok"] and wake.get("probe") is not None:
                wp = wake["probe"]
                diff = q3.compare_rgb(480, 480, wp["rgb"], base["rgb"])
                info["wake_diff_vs_base_changed_ratio"] = diff.get("changed_pixel_ratio")
                info["wake_same_screen_estimate"] = (
                    diff.get("changed_pixel_ratio", 1.0) < POWER_SAME_SCREEN_MAX_CHANGED_RATIO
                )
                if wp["features"]["selected_row"] != 2:
                    info["error"] = "wake landed on wrong sub_row"
            if not wake["ok"]:
                pp["probes"][str(sign)] = info
                raise q3.DeviceFlowError(
                    f"could not wake from {cls} preview after probe dir {sign:+d}: wake_kind={wake['kind']}"
                )
        elif cls == "subpage":
            info["wake_ok"] = True
            info["note"] = "adjust stayed ACTIVE"
            if probe["features"]["selected_row"] != 2:
                info["error"] = f"selected_row={probe['features']['selected_row']} after adjust"
        else:
            pp["probes"][str(sign)] = info
            raise q3.DeviceFlowError(f"power_probe dir {sign:+d} produced unexpected kind={cls}")
        pp["probes"][str(sign)] = info
    flow.result["power_preview"] = pp
    if not pp["directions"]:
        raise q3.DeviceFlowError(
            f"power mode adjust from ACTIVE entered no preview; probe kinds={probe_classes}"
        )
    return {"directions": pp["directions"], "probe_classes": probe_classes}


def step_power_capture_aod(flow: V05DeviceFlow) -> dict[str, Any]:
    pp = flow.result.get("power_preview") or {}
    base = flow.result.get("power_base_probe")
    if not base or not pp.get("directions", {}).get("aod"):
        raise q3.DeviceFlowError(f"AOD preview not reachable from ACTIVE via +/-1: {pp.get('directions')}")
    # Re-read base RGB from the logged probe PNG.
    base_path = flow.logs_dir / f"{base['tag']}.png"
    w, h, base_rgb = q3.decode_png_rgb(base_path)
    base_features = extract_features(base_rgb, w, h)
    sign = int(pp["directions"]["aod"])
    rec, errors = _capture_power_preview(
        flow, base_features, base_rgb, target="aod", out_name="aod.png",
        wake_name="after_aod_wake.png", direction_sign=sign,
    )
    pp.setdefault("captured", {})["aod"] = rec
    flow.result["power_preview"] = pp
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return rec


def step_power_capture_sleep(flow: V05DeviceFlow) -> dict[str, Any]:
    pp = flow.result.get("power_preview") or {}
    base = flow.result.get("power_base_probe")
    if not base or not pp.get("directions", {}).get("sleep"):
        raise q3.DeviceFlowError(f"SLEEP preview not reachable from ACTIVE via +/-1: {pp.get('directions')}")
    base_path = flow.logs_dir / f"{base['tag']}.png"
    w, h, base_rgb = q3.decode_png_rgb(base_path)
    base_features = extract_features(base_rgb, w, h)
    sign = int(pp["directions"]["sleep"])
    rec, errors = _capture_power_preview(
        flow, base_features, base_rgb, target="sleep", out_name="sleep.png",
        wake_name="after_sleep_wake.png", direction_sign=sign,
    )
    pp.setdefault("captured", {})["sleep"] = rec
    flow.result["power_preview"] = pp
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return rec


def step_power_capture_dim(flow: V05DeviceFlow) -> dict[str, Any]:
    pp = flow.result.get("power_preview") or {}
    base = flow.result.get("power_base_probe")
    if not base or not pp.get("directions", {}).get("dim"):
        flow.logger.warn(
            f"dim preview optional and not reachable from ACTIVE via +/-1: {pp.get('directions')}"
        )
        return {"skipped": True, "reason": "dim not reachable", "directions": pp.get("directions")}
    base_path = flow.logs_dir / f"{base['tag']}.png"
    w, h, base_rgb = q3.decode_png_rgb(base_path)
    base_features = extract_features(base_rgb, w, h)
    sign = int(pp["directions"]["dim"])
    rec, errors = _capture_power_preview(
        flow, base_features, base_rgb, target="dim", out_name="dim.png",
        wake_name="after_dim_wake.png", direction_sign=sign,
    )
    pp.setdefault("captured", {})["dim"] = rec
    flow.result["power_preview"] = pp
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return rec


def step_power_restore(flow: V05DeviceFlow) -> dict[str, Any]:
    pp = flow.result.get("power_preview") or {}
    base = flow.result.get("power_base_probe")
    base_features = None
    if base:
        bp = flow.logs_dir / f"{base['tag']}.png"
        if bp.is_file():
            w, h, rgb = q3.decode_png_rgb(bp)
            base_features = extract_features(rgb, w, h)
    p = flow.probe(flow._tag("power_restore_check"), base=base_features)
    if base_features is not None and p["obs"]["kind"] in ("aod", "sleep", "dim"):
        wake = _wake_from_preview(flow, base_features, "power_restore_wake", "wake before restore")
        p = wake.get("probe") or flow.probe(flow._tag("power_restore_check"), base=base_features)
    if p["screen"] != "subpage" or len(p["features"]["bar_clusters"]) != 4:
        # fall back to classified re-entry
        rec_main = flow.ensure_main("power restore: classify MAIN")
        flow.gesture("swipe_down", "power restore: MAIN -> HUB")
        if flow.probe(flow._tag("hub_enter"))["screen"] != "hub":
            raise q3.DeviceFlowError("power restore: HUB not reached")
        flow.align_hub_row(4, "power restore: HUB -> SYSTEM row4")
        flow.gesture("tap", "power restore: HUB SYSTEM -> subpage")
        p = flow.probe(flow._tag("system_enter"))
        if p["screen"] != "subpage" or len(p["features"]["bar_clusters"]) != 4:
            raise q3.DeviceFlowError("power restore: SYSTEM subpage not reached")
    if p["features"]["selected_row"] != 1:
        _, p = flow.move_subpage_row(1, "power restore: SYSTEM row -> row1 battery")
    trail: list[dict[str, Any]] = []
    for attempt in range(0, 6):
        probe = flow.probe(flow._tag("battery_restore"))
        if probe["features"]["selected_row"] != 1:
            raise q3.DeviceFlowError("power restore: row1 not selected")
        val = system_row1_battery(probe["rgb"], probe["width"], probe["height"], probe["features"])
        trail.append({"attempt": attempt, "value": val["value"], "probe": probe["tag"],
                      "bw": (val.get("probe") or {}).get("bw"), "ink": (val.get("probe") or {}).get("ink")})
        if val["value"] == "usb":
            break
        if attempt == 5:
            raise q3.DeviceFlowError(f"power restore: could not restore battery USB by probe: {trail}")
        flow.gesture("tap", f"SYSTEM row1 battery demo -> next (restore attempt {attempt + 1})")
    flow.raw_long_press("SUBPAGE SYSTEM long press -> HUB (power restore)")
    hp = flow.probe(flow._tag("hub_back"))
    if hp["screen"] != "hub":
        raise q3.DeviceFlowError(f"power restore: long press did not return HUB (screen={hp['screen']})")
    flow.gesture("swipe_up", "HUB -> MAIN (after power restore)")
    mp = flow.probe(flow._tag("main_restored"))
    if mp["screen"] != "main":
        raise q3.DeviceFlowError(f"power restore: not on MAIN (screen={mp['screen']})")
    info = {
        "ok": True,
        "battery_restore_trail": trail,
        "main_lang_after": language_from_main(mp["features"]),
        "main_phase_after": mp["phase"],
        "battery_indicator_ink": mp["features"]["battery_indicator_ink"],
    }
    pp["restore"] = info
    flow.result["power_preview"] = pp
    return info


def step_detail_en_tabs(flow: V05DeviceFlow) -> dict[str, Any]:
    p = _main_state_probe(flow, "detail", expect_lang="en")
    if p["phase"] != "normal":
        raise q3.DeviceFlowError(f"detail step requires MAIN NORMAL, phase={p['phase']}")
    errors: list[str] = []
    g = flow.gesture("swipe_up", "MAIN EN -> DETAIL PULSE")
    dp = flow.probe(flow._tag("detail_enter"))
    if dp["screen"] != "detail":
        raise q3.DeviceFlowError(f"swipe_up did not reach DETAIL (screen={dp['screen']})")
    entry, obs = flow.capture_observed("detail_pulse.png", [g])
    errors += _require_obs(obs, file="detail_pulse.png", screen="detail", lang="en", tab="pulse")
    g = flow.gesture("tap", "DETAIL PULSE -> LEDGER")
    lp = flow.probe(flow._tag("detail_tab"))
    if lp["screen"] != "detail" or lp["detail_tab_name"] != "ledger":
        errors.append(f"after tap DETAIL tab probe = {lp['detail_tab_name']} expected ledger")
    entry2, obs2 = flow.capture_observed("detail_ledger.png", [g])
    errors += _require_obs(obs2, file="detail_ledger.png", screen="detail", lang="en", tab="ledger")
    g = flow.gesture("tap", "DETAIL LEDGER -> LOG")
    lp2 = flow.probe(flow._tag("detail_tab"))
    if lp2["screen"] != "detail" or lp2["detail_tab_name"] != "log":
        errors.append(f"after tap DETAIL tab probe = {lp2['detail_tab_name']} expected log")
    entry3, obs3 = flow.capture_observed("detail_log.png", [g])
    errors += _require_obs(obs3, file="detail_log.png", screen="detail", lang="en", tab="log")
    info = {
        "files": ["detail_pulse.png", "detail_ledger.png", "detail_log.png"],
        "tab_probes": {"pulse": feature_summary(dp), "ledger": feature_summary(lp), "log": feature_summary(lp2)},
        "errors": errors,
    }
    flow.result["detail"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def step_detail_log_zh_optional(flow: V05DeviceFlow) -> dict[str, Any]:
    # Optional: switch to ZH via verified SYSTEM row0, capture DETAIL LOG ZH, restore EN.
    rec = flow.ensure_main("zh detail: ensure MAIN")
    p = rec["probe"]
    if language_from_main(p["features"])["lang"] == "zh":
        raise q3.DeviceFlowError("zh detail: MAIN already ZH before optional setup")
    flow.gesture("swipe_down", "zh detail: MAIN -> HUB")
    if flow.probe(flow._tag("hub_enter"))["screen"] != "hub":
        raise q3.DeviceFlowError("zh detail: HUB not reached")
    flow.align_hub_row(4, "zh detail: HUB -> SYSTEM row4")
    flow.gesture("tap", "zh detail: open SYSTEM")
    sp = flow.probe(flow._tag("system_enter"))
    if sp["screen"] != "subpage" or len(sp["features"]["bar_clusters"]) != 4:
        raise q3.DeviceFlowError("zh detail: SYSTEM subpage not reached")
    if sp["features"]["selected_row"] != 0:
        _, sp = flow.move_subpage_row(0, "zh detail: SYSTEM row0")
        sp = flow.probe(flow._tag("system_row0"))
    before = system_row0_language(sp["rgb"], sp["width"], sp["height"], sp["features"])
    if before["lang"] != "en":
        raise q3.DeviceFlowError(f"zh detail: SYSTEM row0 not EN before toggle: {before}")
    flow.gesture("tap", "zh detail: SYSTEM row0 EN -> ZH")
    sp2 = flow.probe(flow._tag("system_row0"))
    after = system_row0_language(sp2["rgb"], sp2["width"], sp2["height"], sp2["features"])
    if after["lang"] != "zh":
        raise q3.DeviceFlowError(f"zh detail: SYSTEM row0 not ZH after toggle: {after}")
    flow.raw_long_press("zh detail: SYSTEM -> HUB")
    if flow.probe(flow._tag("hub_back"))["screen"] != "hub":
        raise q3.DeviceFlowError("zh detail: HUB not reached after long press")
    flow.gesture("swipe_up", "zh detail: HUB -> MAIN")
    mp = flow.probe(flow._tag("main_zh"))
    if mp["screen"] != "main":
        raise q3.DeviceFlowError("zh detail: MAIN not reached")
    flow.gesture("swipe_up", "zh detail: MAIN -> DETAIL PULSE")
    if flow.probe(flow._tag("detail_enter"))["screen"] != "detail":
        raise q3.DeviceFlowError("zh detail: DETAIL not reached")
    flow.gesture("tap", "zh detail: PULSE -> LEDGER")
    flow.gesture("tap", "zh detail: LEDGER -> LOG")
    lp = flow.probe(flow._tag("detail_log_zh"))
    entry, obs = flow.capture_observed("detail_log_zh.png")
    errors = _require_obs(obs, file="detail_log_zh.png", screen="detail", lang="zh", tab="log")
    # Restore EN through the robust path.
    restore = flow.ensure_language_en("zh detail: restore EN")
    info = {
        "file": "detail_log_zh.png",
        "probe": feature_summary(lp),
        "restore_language": restore,
        "errors": errors,
    }
    flow.result["detail_log_zh"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def _enter_system_row3(flow: V05DeviceFlow, reason: str) -> dict[str, Any]:
    rec = flow.enter_hub_row(4, reason)
    p = rec["probe"]
    if p["features"]["selected_row"] != 0:
        _, p = flow.move_subpage_row(0, f"{reason}: SYSTEM row0")
        p = flow.probe(flow._tag("system_row0"))
    _, p3 = flow.move_subpage_row(3, f"{reason}: SYSTEM row3 (About)")
    p3 = flow.probe(flow._tag("about_pre"))
    if p3["screen"] != "subpage" or p3["features"]["selected_row"] != 3:
        raise q3.DeviceFlowError(
            f"{reason}: SYSTEM row3 not selected (screen={p3['screen']} sel={p3['features']['selected_row']})"
        )
    return {"enter": {k: v for k, v in rec.items() if k != "probe"}, "probe": p3}


def step_about_en(flow: V05DeviceFlow) -> dict[str, Any]:
    errors: list[str] = []
    pre = _enter_system_row3(flow, "ABOUT EN")
    sp = pre["probe"]
    # selected row is 3; system_row0_language requires selected row 0, so check via hint.
    hint_lang = language_from_hint(sp["features"])
    if hint_lang["lang"] != "en":
        errors.append(f"ABOUT EN precondition SYSTEM hint language={hint_lang}")
    g = flow.gesture("tap", "SYSTEM row3 About -> ABOUT")
    ap = flow.probe(flow._tag("about"))
    if ap["screen"] != "about":
        errors.append(
            f"tap on SYSTEM row3 did not produce ABOUT (screen={ap['screen']} kind={ap['kind']} "
            f"rows={len(ap['features']['bar_clusters'])} sel={ap['features']['selected_row']})"
        )
    entry, obs = flow.capture_observed("about.png", [g])
    errors += _require_obs(obs, file="about.png", screen="about", lang="en")
    g_left = flow.gesture("swipe_left", "ABOUT horizontal swipe (must be ignored)")
    after_left = flow.probe(flow._tag("about_after_left"))
    if after_left["screen"] != "about":
        errors.append(f"horizontal swipe left ABOUT (screen={after_left['screen']} kind={after_left['kind']})")
    g_tap = flow.gesture("tap", "ABOUT tap -> SYSTEM row3")
    ret1 = flow.probe(flow._tag("about_back_tap"))
    if ret1["screen"] != "subpage" or len(ret1["features"]["bar_clusters"]) != 4:
        errors.append(f"ABOUT tap return not SYSTEM subpage (screen={ret1['screen']} kind={ret1['kind']})")
    if ret1["features"]["selected_row"] != 3:
        errors.append(
            f"ABOUT tap return selected_row={ret1['features']['selected_row']} expected 3"
        )
    g_tap2 = flow.gesture("tap", "SYSTEM row3 About -> ABOUT (long-press return test)")
    ap2 = flow.probe(flow._tag("about"))
    if ap2["screen"] != "about":
        errors.append(f"second ABOUT entry failed (screen={ap2['screen']} kind={ap2['kind']})")
    lp = flow.raw_long_press("ABOUT long press -> SYSTEM row3")
    ret2 = flow.probe(flow._tag("about_back_long"))
    if ret2["screen"] != "subpage" or len(ret2["features"]["bar_clusters"]) != 4:
        errors.append(f"ABOUT long press return not SYSTEM subpage (screen={ret2['screen']} kind={ret2['kind']})")
    if ret2["features"]["selected_row"] != 3:
        errors.append(
            f"ABOUT long press return selected_row={ret2['features']['selected_row']} expected 3"
        )
    info = {
        "file": "about.png",
        "pre_system_probe": feature_summary(sp),
        "about_probe": feature_summary(ap),
        "about_lang_probe": obs["lang_probe"],
        "swipe_left_still_about": after_left["screen"] == "about",
        "tap_return_probe": feature_summary(ret1),
        "long_press_return_probe": feature_summary(ret2),
        "long_press_down_op": lp.get("down_operation_id"),
        "gesture_seqs": {"enter": g.get("seq"), "swipe_left": g_left.get("seq"),
                         "tap_back": g_tap.get("seq"), "enter_again": g_tap2.get("seq")},
        "errors": errors,
    }
    flow.result["about"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def step_about_zh(flow: V05DeviceFlow) -> dict[str, Any]:
    # Enter SYSTEM row0, ensure language ZH, then row3 -> ABOUT ZH.
    rec = flow.enter_hub_row(4, "ABOUT ZH")
    p = rec["probe"]
    if p["features"]["selected_row"] != 0:
        _, p = flow.move_subpage_row(0, "ABOUT ZH: SYSTEM row0")
        p = flow.probe(flow._tag("system_row0"))
    if p["features"]["selected_row"] != 0:
        raise q3.DeviceFlowError("ABOUT ZH: SYSTEM row0 not selected")
    before = system_row0_language(p["rgb"], p["width"], p["height"], p["features"])
    if before["lang"] == "en":
        flow.gesture("tap", "ABOUT ZH: SYSTEM row0 EN -> ZH")
        p = flow.probe(flow._tag("system_row0"))
        after = system_row0_language(p["rgb"], p["width"], p["height"], p["features"])
        if after["lang"] != "zh":
            raise q3.DeviceFlowError(f"ABOUT ZH: system language not ZH after toggle: {after}")
    elif before["lang"] != "zh":
        raise q3.DeviceFlowError(f"ABOUT ZH: system language unknown: {before}")
    _, p3 = flow.move_subpage_row(3, "ABOUT ZH: SYSTEM row3")
    p3 = flow.probe(flow._tag("about_zh_pre"))
    if p3["features"]["selected_row"] != 3:
        raise q3.DeviceFlowError("ABOUT ZH: SYSTEM row3 not selected")
    g = flow.gesture("tap", "SYSTEM row3 About -> ABOUT (ZH)")
    ap = flow.probe(flow._tag("about_zh"))
    if ap["screen"] != "about":
        raise q3.DeviceFlowError(f"ABOUT ZH entry failed (screen={ap['screen']} kind={ap['kind']})")
    entry, obs = flow.capture_observed("about_zh.png", [g])
    errors = _require_obs(obs, file="about_zh.png", screen="about", lang="zh")
    flow.gesture("tap", "ABOUT ZH tap -> SYSTEM row3")
    ret = flow.probe(flow._tag("about_zh_back"))
    if ret["screen"] != "subpage" or ret["features"]["selected_row"] != 3:
        errors.append(
            f"ABOUT ZH return failed (screen={ret['screen']} sel={ret['features']['selected_row']})"
        )
    info = {
        "file": "about_zh.png",
        "pre_language": before,
        "about_probe": feature_summary(ap),
        "about_lang_probe": obs["lang_probe"],
        "return_probe": feature_summary(ret),
        "errors": errors,
    }
    flow.result["about_zh"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def step_restore_language_en(flow: V05DeviceFlow, key: str = "restore_language") -> dict[str, Any]:
    info = flow.ensure_language_en("restore EN")
    flow.result[key] = info
    return info


def step_subpage_tour(flow: V05DeviceFlow) -> dict[str, Any]:
    rec = flow.ensure_main("subpage tour: ensure MAIN")
    p = rec["probe"]
    main_lang = language_from_main(p["features"])
    flow.gesture("swipe_down", "subpage tour: MAIN -> HUB")
    hp = flow.probe(flow._tag("tour_hub"))
    if hp["screen"] != "hub":
        raise q3.DeviceFlowError(f"subpage tour: MAI N swipe_down did not reach HUB (screen={hp['screen']})")
    align0, hp0 = flow.align_hub_row(0, "subpage tour: reset HUB row0")
    captures: list[dict[str, Any]] = []
    errors: list[str] = []
    trail: list[dict[str, Any]] = []
    cur_row = 0
    for index, row in enumerate(HUB_ROWS):
        if index == 0:
            probe = flow.probe(flow._tag("tour_hub_row"))
        else:
            flow.gesture("swipe_right", f"subpage tour: HUB row {index - 1} -> row {index} ({row})")
            probe = flow.probe(flow._tag("tour_hub_row"))
            if probe["screen"] != "hub":
                raise q3.DeviceFlowError(f"subpage tour: HUB lost at row {index} (screen={probe['screen']})")
            actual = probe["features"]["selected_row"]
            if actual != index:
                errors.append(f"subpage tour: HUB row probe after swipe_right={actual} expected {index}")
                align_rec, probe = flow.align_hub_row(index, f"subpage tour: recover HUB row {index}")
                trail.append({"row": row, "realign": align_rec})
        if probe["screen"] != "hub" or probe["features"]["selected_row"] != index:
            raise q3.DeviceFlowError(
                f"subpage tour: HUB row {index} not selected (screen={probe['screen']} "
                f"sel={probe['features']['selected_row']})"
            )
        g = flow.gesture("tap", f"subpage tour: open HUB row {index} ({row})")
        sp = flow.probe(flow._tag("tour_subpage"))
        if sp["screen"] != "subpage":
            raise q3.DeviceFlowError(
                f"subpage tour: tap row {index} ({row}) did not open subpage (screen={sp['screen']} kind={sp['kind']})"
            )
        expected_rows = SUBPAGE_COUNTS[row]
        got_rows = len(sp["features"]["bar_clusters"])
        if got_rows != expected_rows:
            errors.append(f"subpage {row}: row count {got_rows} expected {expected_rows}")
        if sp["features"]["selected_row"] != 0:
            _, sp = flow.move_subpage_row(0, f"subpage tour {row}: reset sub_row0")
            sp = flow.probe(flow._tag("tour_subpage"))
        if sp["features"]["selected_row"] != 0:
            errors.append(f"subpage {row}: selected_row reset failed")
        hint_lang = language_from_hint(sp["features"])
        if row == "system":
            sys_lang = system_row0_language(sp["rgb"], sp["width"], sp["height"], sp["features"])
            if sys_lang["lang"] != "unknown":
                lang = sys_lang["lang"]
                lang_method = "system_row0_value_bbox+hint"
            else:
                lang = hint_lang["lang"]
                lang_method = "hint"
            lang_probe = {"system": sys_lang, "hint": hint_lang, "lang": lang}
        else:
            lang = hint_lang["lang"]
            lang_method = hint_lang.get("method")
            lang_probe = hint_lang
        if lang not in ("en", "zh"):
            raise q3.DeviceFlowError(
                f"subpage tour {row}: language probe unknown ({hint_lang}); cannot name capture truthfully"
            )
        filename = f"subpage_{row}_{lang}.png"
        entry, obs = flow.capture_observed(filename, [g])
        # Re-evaluate language on the saved capture too.
        cap_lang = detect_language(obs["features"], "subpage")
        cap_lang_name = cap_lang["lang"]
        cap_sys = None
        if row == "system":
            cap_sys = system_row0_language(obs["rgb"], obs["width"], obs["height"], obs["features"])
            if cap_sys["lang"] != "unknown":
                cap_lang_name = cap_sys["lang"]
        cap_errors = _require_obs(
            obs, file=filename, screen="subpage", lang=cap_lang_name,
            selected_row=0, n_rows=expected_rows,
        )
        errors += cap_errors
        if cap_lang_name != lang:
            errors.append(f"{filename}: probe language changed between probe and capture ({lang}->{cap_lang_name})")
        captures.append({
            "row": row, "hub_index": index, "language": lang,
            "language_method": lang_method, "language_probe": lang_probe,
            "capture_language_probe": cap_lang, "capture_system_probe": cap_sys,
            "file": filename, "sha256": entry.get("sha256"),
            "rows": got_rows, "selected_row": obs["selected_row"],
        })
        lp = flow.raw_long_press(f"subpage tour {row}: long press -> HUB")
        hp_back = flow.probe(flow._tag("tour_hub_back"))
        if hp_back["screen"] != "hub":
            raise q3.DeviceFlowError(
                f"subpage tour {row}: long press did not return HUB (screen={hp_back['screen']} kind={hp_back['kind']})"
            )
        retained = hp_back["features"]["selected_row"]
        trail.append({"row": row, "file": filename, "long_press_retained_row": retained})
        if retained != index:
            errors.append(f"subpage tour {row}: long press retained HUB row {retained} expected {index}")
            flow.align_hub_row(index, f"subpage tour {row}: realign HUB row {index}")
    # After pair: HUB row 5 retained (or realigned); reset to row0 while still on HUB.
    align_final, hub0 = flow.align_hub_row(0, "subpage tour: restore hub_row=0")
    if hub0["screen"] != "hub" or hub0["features"]["selected_row"] != 0:
        raise q3.DeviceFlowError("subpage tour: could not confirm hub_row=0 before leaving HUB")
    hub_row_before_exit = hub0["features"]["selected_row"]
    flow.gesture("swipe_up", "subpage tour: HUB row0 -> MAIN")
    mp = flow.probe(flow._tag("tour_main"))
    if mp["screen"] != "main":
        raise q3.DeviceFlowError(f"subpage tour: swipe_up did not return MAIN (screen={mp['screen']})")
    langs = [c["language"] for c in captures]
    files = [c["file"] for c in captures]
    info = {
        "captures": captures,
        "files": files,
        "languages": langs,
        "all_en": all(l == "en" for l in langs),
        "hub_rows_covered": [c["row"] for c in captures],
        "hub_align_row0": align0,
        "hub_align_final_row0": align_final,
        "hub_row_before_main_exit": hub_row_before_exit,
        "main_before_tour_language": main_lang,
        "main_after_tour_probe": feature_summary(mp),
        "trail": trail,
        "errors": errors,
    }
    flow.result["subpage_tour"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    if not info["all_en"]:
        flow.result["warnings"].append({
            "step": "subpage_tour",
            "detail": f"subpage tour detected non-EN languages: {dict(zip(HUB_ROWS, langs))}",
        })
    return info


def step_nvs_persistence(flow: V05DeviceFlow) -> dict[str, Any]:
    # No restart is allowed: verify in-session preference change survives
    # leaving and re-entering DISPLAY, then restore the baseline value.
    rec = flow.ensure_main("nvs test: ensure MAIN")
    flow.gesture("swipe_down", "nvs test: MAIN -> HUB")
    if flow.probe(flow._tag("hub_enter"))["screen"] != "hub":
        raise q3.DeviceFlowError("nvs test: HUB not reached")
    flow.align_hub_row(0, "nvs test: HUB -> DISPLAY row0")
    flow.gesture("tap", "nvs test: open DISPLAY row0")
    sp = flow.probe(flow._tag("display_enter"))
    if sp["screen"] != "subpage" or len(sp["features"]["bar_clusters"]) != 4:
        raise q3.DeviceFlowError("nvs test: DISPLAY subpage not reached")
    if sp["features"]["selected_row"] != 0:
        _, sp = flow.move_subpage_row(0, "nvs test: reset row0")
        sp = flow.probe(flow._tag("display_row0"))
    _, sp2 = flow.move_subpage_row(2, "nvs test: DISPLAY row2 reduce motion")
    base_probe = flow.probe(flow._tag("nvs_row2_base"))
    if base_probe["features"]["selected_row"] != 2:
        raise q3.DeviceFlowError("nvs test: DISPLAY row2 not selected")
    box = _value_box_for_row(base_probe["features"], 2)
    base_hash = region_sha256(base_probe["rgb"], base_probe["width"], *box)
    g_on = flow.gesture("tap", "nvs test: DISPLAY row2 toggle reduce_motion ON")
    on_probe = flow.probe(flow._tag("nvs_row2_on"))
    if on_probe["features"]["selected_row"] != 2:
        raise q3.DeviceFlowError("nvs test: row2 lost after first toggle")
    on_hash = region_sha256(on_probe["rgb"], on_probe["width"], *box)
    if on_hash == base_hash:
        raise q3.DeviceFlowError("nvs test: reduce_motion toggle did not change value region")
    # Leave to MAIN and come back to DISPLAY row2.
    flow.raw_long_press("nvs test: DISPLAY -> HUB")
    if flow.probe(flow._tag("hub_back"))["screen"] != "hub":
        raise q3.DeviceFlowError("nvs test: HUB not reached after long press")
    flow.align_hub_row(0, "nvs test: HUB row0 after leave")
    flow.gesture("swipe_up", "nvs test: HUB -> MAIN (leave subpage)")
    mp = flow.probe(flow._tag("nvs_main"))
    if mp["screen"] != "main":
        raise q3.DeviceFlowError("nvs test: MAIN not reached after leave")
    flow.gesture("swipe_down", "nvs test: MAIN -> HUB (return)")
    if flow.probe(flow._tag("hub_return"))["screen"] != "hub":
        raise q3.DeviceFlowError("nvs test: HUB not reached on return")
    flow.align_hub_row(0, "nvs test: HUB -> DISPLAY row0 (return)")
    flow.gesture("tap", "nvs test: reopen DISPLAY")
    sp3 = flow.probe(flow._tag("display_return"))
    if sp3["screen"] != "subpage" or len(sp3["features"]["bar_clusters"]) != 4:
        raise q3.DeviceFlowError("nvs test: DISPLAY not reached on return")
    if sp3["features"]["selected_row"] != 0:
        _, sp3 = flow.move_subpage_row(0, "nvs test: reset row0 on return")
        sp3 = flow.probe(flow._tag("display_return"))
    _, sp4 = flow.move_subpage_row(2, "nvs test: row2 on return")
    ret_probe = flow.probe(flow._tag("nvs_row2_return"))
    if ret_probe["features"]["selected_row"] != 2:
        raise q3.DeviceFlowError("nvs test: row2 not selected on return")
    ret_hash = region_sha256(ret_probe["rgb"], ret_probe["width"], *box)
    if ret_hash != on_hash:
        raise q3.DeviceFlowError(
            f"nvs test: value region changed after leaving/re-entering ({on_hash} -> {ret_hash})"
        )
    g_off = flow.gesture("tap", "nvs test: DISPLAY row2 toggle reduce_motion OFF (restore)")
    off_probe = flow.probe(flow._tag("nvs_row2_off"))
    if off_probe["features"]["selected_row"] != 2:
        raise q3.DeviceFlowError("nvs test: row2 lost after restore toggle")
    off_hash = region_sha256(off_probe["rgb"], off_probe["width"], *box)
    if off_hash != base_hash:
        raise q3.DeviceFlowError(
            f"nvs test: baseline value region not restored ({base_hash} -> {off_hash})"
        )
    flow.raw_long_press("nvs test: DISPLAY -> HUB (done)")
    if flow.probe(flow._tag("hub_back"))["screen"] != "hub":
        raise q3.DeviceFlowError("nvs test: HUB not reached at end")
    flow.align_hub_row(0, "nvs test: HUB row0 at end")
    flow.gesture("swipe_up", "nvs test: HUB -> MAIN")
    end_main = flow.probe(flow._tag("nvs_main_end"))
    if end_main["screen"] != "main":
        raise q3.DeviceFlowError("nvs test: MAIN not reached at end")
    info = {
        "ok": True,
        "row": "display row2 reduce_motion",
        "value_box": box,
        "baseline_region_sha256": base_hash,
        "toggled_region_sha256": on_hash,
        "return_region_sha256": ret_hash,
        "restored_region_sha256": off_hash,
        "persisted_in_session": ret_hash == on_hash,
        "baseline_restored": off_hash == base_hash,
        "toggle_on_gesture": g_on.get("seq"),
        "toggle_off_gesture": g_off.get("seq"),
        "scope": "in-session UI/prefs-save path only; cross-restart NVS reload NOT tested (restart forbidden)",
    }
    flow.result["nvs_persistence"] = info
    return info


def step_final_main(flow: V05DeviceFlow) -> dict[str, Any]:
    rec = flow.ensure_main("final: ensure MAIN")
    p = rec["probe"]
    errors: list[str] = []
    checks: dict[str, Any] = {}
    # Phase NORMAL: honesty check; if not NORMAL try classified alignment once.
    phase_corrected = False
    if p["phase"] != "normal" or p["green_pixels"] < NORMAL_GREEN_MIN:
        alignment = flow.ensure_phase_normal("final: align NORMAL")
        flow.result["final_phase_alignment"] = alignment
        phase_corrected = True
        p = flow.probe(flow._tag("final_main_pre"))
    checks["screen"] = p["screen"] == "main" and p["obs"]["kind"] == "main"
    checks["phase_normal"] = p["phase"] == "normal" and p["green_pixels"] >= NORMAL_GREEN_MIN
    main_lang = language_from_main(p["features"])
    checks["language_en"] = main_lang["lang"] == "en"
    checks["active"] = p["obs"]["kind"] == "main"
    hint = p["features"]["hint"]
    checks["large_type_false"] = hint["kind"] == "text"
    checks["not_low_battery"] = hint["kind"] != "low_power_bar" and p["features"]["battery_indicator_ink"] < 30
    checks["battery_usb"] = p["features"]["battery_indicator_ink"] < 30 and hint["kind"] == "text"
    tour = flow.result.get("subpage_tour") or {}
    hub_row_verified = tour.get("hub_row_before_main_exit")
    checks["hub_row_0"] = hub_row_verified == 0
    for name, ok in checks.items():
        if not ok:
            errors.append(f"final check failed: {name}")
    entry, obs = flow.capture_observed("final_main_en.png")
    # Re-run the same checks against the saved final screenshot itself.
    cap_lang = language_from_main(obs["features"])
    cap_hint = obs["features"]["hint"]
    saved_checks = {
        "screen_main": obs["screen"] == "main",
        "phase_normal": obs["phase"] == "normal" and obs["features"]["green_pixels"] >= NORMAL_GREEN_MIN,
        "language_en": cap_lang["lang"] == "en",
        "active": obs["kind"] == "main",
        "large_type_false": cap_hint["kind"] == "text",
        "battery_indicator_absent": obs["features"]["battery_indicator_ink"] < 30,
        "not_low_battery": cap_hint["kind"] == "text",
        "safety_zone": bool((obs.get("safety") or {}).get("within")),
    }
    for name, ok in saved_checks.items():
        if not ok:
            errors.append(f"final saved screenshot check failed: {name}")
    info = {
        "file": "final_main_en.png",
        "width": obs["width"],
        "height": obs["height"],
        "sha256": entry.get("sha256"),
        "phase_corrected": phase_corrected,
        "pre_capture_probe": feature_summary(p),
        "pre_language_probe": main_lang,
        "checks": checks,
        "saved_screenshot_checks": saved_checks,
        "capture_language_probe": cap_lang,
        "final_state_detected": {
            "screen": obs["screen"],
            "kind": obs["kind"],
            "phase": obs["phase"],
            "green_pixels": obs["features"]["green_pixels"],
            "lang": cap_lang["lang"],
            "lang_method": cap_lang.get("method"),
            "large_type_evidence": f"hint_kind={cap_hint['kind']}",
            "battery_indicator_ink": obs["features"]["battery_indicator_ink"],
            "hub_row_last_verified": hub_row_verified,
            "battery_demo_last_verified": (flow.result.get("power_preview", {}).get("restore") or {}).get("battery_restore_trail"),
            "safety": obs.get("safety"),
        },
        "errors": errors,
    }
    flow.result["final_checks"] = info
    flow.result["final_state"] = info["final_state_detected"]
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def run_device_flow_steps(flow: V05DeviceFlow) -> None:
    args = flow.args
    run_step = q4.run_step
    run_step(flow, "start_align_main", lambda: step_align_start(flow), required=True)
    run_step(flow, "align_language_en", lambda: step_align_language_en(flow), required=True)
    run_step(flow, "align_phase_normal", lambda: step_align_phase_normal(flow), required=True)
    run_step(flow, "main_en_phases", lambda: step_main_en_phases(flow), required=True)
    run_step(flow, "hub_system_zh", lambda: step_hub_system_zh(flow), required=True)
    run_step(flow, "display_large", lambda: step_display_large(flow), required=True)
    run_step(flow, "restore_large_off", lambda: step_restore_large_off(flow), required=True)
    run_step(flow, "restore_language_en", lambda: step_restore_language_en(flow, "restore_language"), required=True)
    run_step(flow, "lowbattery_4", lambda: step_lowbattery_4(flow), required=True)
    run_step(flow, "power_probe", lambda: step_power_probe(flow), required=True)
    run_step(flow, "power_capture_aod", lambda: step_power_capture_aod(flow), required=True)
    run_step(flow, "power_capture_sleep", lambda: step_power_capture_sleep(flow), required=True)
    run_step(flow, "power_capture_dim", lambda: step_power_capture_dim(flow), required=False)
    run_step(flow, "power_restore", lambda: step_power_restore(flow), required=True)
    run_step(flow, "detail_en_tabs", lambda: step_detail_en_tabs(flow), required=True)
    if getattr(args, "zh_detail", False):
        run_step(flow, "detail_log_zh", lambda: step_detail_log_zh_optional(flow), required=False)
    run_step(flow, "about_en", lambda: step_about_en(flow), required=True)
    if not getattr(args, "no_about_zh", False):
        run_step(flow, "about_zh", lambda: step_about_zh(flow), required=False)
    run_step(flow, "restore_language_en_final", lambda: step_restore_language_en(flow, "restore_language_final"), required=True)
    run_step(flow, "subpage_tour", lambda: step_subpage_tour(flow), required=True)
    if not getattr(args, "skip_nvs", False):
        run_step(flow, "nvs_persistence", lambda: step_nvs_persistence(flow), required=False)
    run_step(flow, "final_main_capture", lambda: step_final_main(flow), required=True)


# ---------------------------------------------------------------------------
# Device run orchestration
# ---------------------------------------------------------------------------


def _new_device_result(args: argparse.Namespace, project: Path) -> dict[str, Any]:
    return {
        "mode": "device",
        "status": "not-started",
        "skipped": False,
        "reason": None,
        "started_at": q3.iso_now(),
        "device_id": args.device_id,
        "feature_detection_v05": detect_v05_source(project),
        "steps": [],
        "screenshots": [],
        "gesture_log": [],
        "raw_pointer_log": [],
        "raw_long_presses": [],
        "probes": [],
        "capture_checks": {},
        "hub_alignments": [],
        "subpage_row_moves": [],
        "failures": [],
        "warnings": [],
        "cleanup": None,
    }


def run_device_v05(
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
    result = _new_device_result(args, project)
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
            logger.warn("device not acquired; skipping v0.5 device flow: " + result["reason"])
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
        version_supported = version_tuple is not None and version_tuple >= (0, 5)
        result["v05_version_supported"] = version_supported
        if not version_supported and not args.force_v05:
            result["status"] = "expected-unsupported"
            result["skipped"] = True
            result["reason"] = (
                f"device app_version={device_meta.get('app_version')} is pre-v0.5; "
                "v0.5 device matrix skipped (use --force-v05 if v0.5 keeps the 0.4.0 version string)"
            )
            logger.warn(result["reason"])
            return result

        flow = V05DeviceFlow(
            driver, out=out, logs_dir=logs_dir, logger=logger, args=args, result=result
        )
        run_device_flow_steps(flow)

        captured_files = {entry.get("file") for entry in result["screenshots"]}
        missing = [name for name in REQUIRED_SCREENSHOTS if name not in captured_files]
        tour = result.get("subpage_tour") or {}
        tour_rows = {c.get("row") for c in (tour.get("captures") or [])}
        for row in HUB_ROWS:
            if row not in tour_rows:
                missing.append(f"subpage_{row}_<lang>.png")
        if missing:
            result["missing_required_screenshots"] = missing
            result["failures"].append({
                "step": "required_screenshots",
                "detail": "missing: " + ", ".join(missing),
            })
            logger.fail("missing required v0.5 screenshots: " + ", ".join(missing))
        result["optional_screenshots_present"] = [
            name for name in OPTIONAL_SCREENSHOTS if name in captured_files
        ]
        # Visual safety-zone audit from saved captures ([24,456] x [20,460]).
        safety_violations: list[dict[str, Any]] = []
        for name, check in (result.get("capture_checks") or {}).items():
            safety = check.get("safety")
            if isinstance(safety, dict) and not safety.get("within", True):
                safety_violations.append({
                    "file": name, "bbox": safety.get("bbox"),
                    "violations": safety.get("violations"),
                })
        result["safety_zone_violations"] = safety_violations
        if safety_violations:
            result["failures"].append({
                "step": "safety_zone",
                "detail": json.dumps(safety_violations, ensure_ascii=False),
            })
            logger.fail(f"safety-zone violations in device captures: {safety_violations}")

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
                f"v0.5 device flow completed: {len(result['screenshots'])} screenshots, "
                f"{len(result['gesture_log'])} gestures, "
                f"{len(result['raw_long_presses'])} raw-pointer long presses, "
                f"{len(result['probes'])} probes"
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
# Analysis v0.5 (metrics + interpretation + safety zone)
# ---------------------------------------------------------------------------


def run_analysis_v05(
    out: Path, reference_image: Path | None, logger: q3.Logger,
) -> dict[str, Any]:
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
    warnings: list[str] = []
    safety_violations: list[dict[str, Any]] = []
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
            features = extract_features(rgb, w, h, with_safety=True)
            obs = build_observation(features)
            item["interpretation"] = {
                "screen": obs["screen"],
                "kind": obs["kind"],
                "lang": obs["lang"],
                "lang_method": obs["lang_probe"].get("method"),
                "phase": obs["phase"],
                "detail_tab": obs["detail_tab_name"],
                "selected_row": obs["selected_row"],
                "n_rows": obs["n_rows"],
                "hint_kind": features["hint"]["kind"],
                "hint_ratio": features["hint"]["ink_per_w"],
                "main_label_ratio": features["main_label"]["ink_per_w"],
                "green_pixels": features["green_pixels"],
                "cyan_topbar": features["cyan_topbar"],
            }
            item["safety_zone"] = features["safety"]
            if category == "device" and features["safety"] and not features["safety"]["within"]:
                viol = {"file": rel, "bbox": features["safety"]["bbox"],
                        "violations": features["safety"]["violations"]}
                safety_violations.append(viol)
                warnings.append(f"{rel}: safety zone violation {viol['violations']} bbox={viol['bbox']}")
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
    for item in images:
        if item.get("error"):
            warnings.append(f"{item['file']}: {item['error']}")
            logger.warn(f"analysis {item['file']}: {item['error']}")
            continue
        if not item.get("valid_square_480"):
            warnings.append(f"{item['file']}: {item.get('width')}x{item.get('height')}")
            logger.warn(f"analysis {item['file']}: non-480 dimensions")
        interp = item.get("interpretation") or {}
        logger.info(
            f"analysis {item['file']}: {item.get('width')}x{item.get('height')} "
            f"nonblack={(item.get('nonblack_ratio') or 0):.4f} colors={item.get('unique_colors')} "
            f"screen={interp.get('screen')} lang={interp.get('lang')} "
            f"phase={interp.get('phase')} safety={((item.get('safety_zone') or {}).get('within'))}"
        )
    analysis: dict[str, Any] = {
        "schema": "token-dial-image-analysis/v0.5",
        "generated_at": q3.iso_now(),
        "out": str(out),
        "reference_image": reference_info,
        "safety_zone_box": {"x": [SAFE_X0, SAFE_X1], "y": [SAFE_Y0, SAFE_Y1],
                            "bright_threshold": SAFE_LUM_THRESHOLD},
        "metric_notes": {
            "nonblack_ratio": "pixels with any channel > 8, divided by width*height",
            "unique_colors": "distinct 24-bit RGB values",
            "edge": "adjacent-pixel luminance differences (horizontal + vertical)",
            "safety_zone": "bbox of pixels with any channel > 40; must lie within [24,456]x[20,460]",
            "interpretation": "screen/language/phase/row probes derived from pixel features",
        },
        "safety_zone_violations": safety_violations,
        "images": images,
        "warnings": warnings,
    }
    q3._write_json(out / "analysis.json", analysis)
    return analysis


def _image_table_v05(items: list[dict[str, Any]]) -> list[str]:
    lines = [
        "| 文件 | 尺寸 | 非黑% | 颜色数 | edge mean | smooth≤7% | strong≥32% | 屏幕/语言/phase | safety | old diff% | SHA-256 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: | --- |",
    ]
    for item in items:
        if item.get("error"):
            lines.append(f"| `{item['file']}` | — | — | — | — | — | — | — | — | — | ERROR: {item['error']} |")
            continue
        edge = item.get("edge") or {}
        diff = item.get("baseline_diff") or {}
        interp = item.get("interpretation") or {}
        safety = item.get("safety_zone") or {}
        safe_txt = "ok" if safety.get("within") else f"FAIL {safety.get('violations')}"
        label = f"{interp.get('screen')}/{interp.get('lang')}/{interp.get('phase') or interp.get('detail_tab') or ''}"
        lines.append(
            f"| `{item['file']}` | {item.get('width')}×{item.get('height')} | "
            f"{(item.get('nonblack_ratio') or 0) * 100:.2f} | {item.get('unique_colors', 0)} | "
            f"{edge.get('mean_diff_edge_pairs', 0):.2f} | "
            f"{(edge.get('smooth_ratio_le7') or 0) * 100:.2f} | "
            f"{(edge.get('strong_ratio_ge32') or 0) * 100:.2f} | {label} | {safe_txt} | "
            f"{(diff.get('strong_changed_pixel_ratio_gt8') or 0) * 100:.2f} | "
            f"`{item.get('sha256', '')[:12]}` |"
        )
    return lines


def build_summary_md_v05(
    analysis: dict[str, Any] | None,
    device_result: dict[str, Any] | None,
    host_result: dict[str, Any] | None,
    run_report: dict[str, Any],
) -> str:
    lines: list[str] = [
        "# Token Dial v0.5 QA 摘要",
        "",
        f"- 生成时间：{q3.iso_now()}",
        f"- 输出目录：`{run_report.get('out')}`",
        f"- 运行结果：`ok={str(run_report.get('ok')).lower()}`",
        f"- 模式：device={run_report.get('args', {}).get('device')} "
        f"host={run_report.get('args', {}).get('host')} analyze={run_report.get('args', {}).get('analyze')}",
        f"- 分析图像数：{len((analysis or {}).get('images') or [])}",
        "",
    ]
    if device_result is not None:
        cleanup = device_result.get("cleanup") or {}
        info = device_result.get("device_info") or {}
        lines += [
            "## 设备（v0.5，探测驱动导航）",
            "",
            f"- 状态：`{device_result.get('status')}`"
            + (f"（{device_result.get('reason')}）" if device_result.get("reason") else ""),
            f"- 设备：`{device_result.get('device_id')}` app_version={info.get('app_version')} "
            f"firmware_mode={info.get('firmware_mode')} boot_id={info.get('boot_id')}",
            f"- 固件 SHA-256：`{info.get('firmware_sha256')}`",
            f"- Gateway 清理：started_by_us={cleanup.get('started_by_us')} clean={cleanup.get('clean')}",
            f"- 截图：{len(device_result.get('screenshots') or [])}，"
            f"手势：{len(device_result.get('gesture_log') or [])}，"
            f"raw pointer 长按：{len(device_result.get('raw_long_presses') or [])}，"
            f"探测：{len(device_result.get('probes') or [])}",
            f"- source markers：{', '.join((device_result.get('feature_detection_v05') or {}).get('markers') or []) or '无'}",
            "",
        ]
        start = device_result.get("start_alignment") or {}
        if start:
            lines.append(
                f"- start alignment：ok={start.get('ok')} main={start.get('main_screen')} "
                f"lang={((start.get('main_lang') or {}).get('lang'))} phase={start.get('main_phase')}"
            )
        init_lang = device_result.get("initial_language") or {}
        if init_lang:
            lines.append(
                f"- initial language：toggled={init_lang.get('toggled')} skipped={init_lang.get('skipped')} "
                f"main_before={((init_lang.get('main_language') or {}).get('lang'))}"
            )
        phase = device_result.get("phase_alignment") or {}
        if phase:
            lines.append(
                f"- phase alignment：ok={phase.get('ok')} best_sample={phase.get('normal_sample_index')} "
                f"verify_green={phase.get('verify_green_pixels')} threshold={phase.get('verify_threshold')} "
                f"taps={phase.get('taps_scanned')}+{phase.get('taps_align')}"
            )
        rl = device_result.get("restore_language") or {}
        if rl:
            lines.append(
                f"- restore_language_en：ok={rl.get('ok')} toggled={rl.get('toggled')} "
                f"skipped={rl.get('skipped')} after={((rl.get('main_after') or {}).get('lang'))}"
            )
        rlf = device_result.get("restore_language_final") or {}
        if rlf:
            lines.append(
                f"- restore_language_en_final：ok={rlf.get('ok')} toggled={rlf.get('toggled')} "
                f"skipped={rlf.get('skipped')} after={((rlf.get('main_after') or {}).get('lang'))}"
            )
        low = device_result.get("lowbattery") or {}
        if low:
            lines.append(
                f"- lowbattery 4%：battery_trail={[(t.get('attempt'), t.get('value')) for t in (low.get('battery_cycle_trail') or [])]}"
            )
        power = device_result.get("power_preview") or {}
        if power:
            lines.append(
                f"- power preview：base nonblack={(power.get('base') or {}).get('nonblack_ratio')} "
                f"directions={power.get('directions')}"
            )
            for key in ("aod", "sleep", "dim"):
                rec = (power.get("captured") or {}).get(key)
                if rec:
                    wake = rec.get("wake") or {}
                    lines.append(
                        f"  - {key}: classified={rec.get('classified')} wake={wake.get('classified')} "
                        f"same_screen={wake.get('same_screen_estimate')} changed={wake.get('changed_pixel_ratio_vs_base')}"
                    )
            restore = power.get("restore")
            if restore:
                lines.append(
                    f"  - restore battery：ok={restore.get('ok')} trail={[(t.get('attempt'), t.get('value')) for t in (restore.get('battery_restore_trail') or [])]}"
                )
        about = device_result.get("about") or {}
        if about:
            lines.append(
                f"- about：file={about.get('file')} lang={((about.get('about_lang_probe') or {}).get('lang'))} "
                f"swipe_left_ignored={about.get('swipe_left_still_about')} "
                f"tap_back={((about.get('tap_return_probe') or {}).get('selected_row'))} "
                f"long_press_back={((about.get('long_press_return_probe') or {}).get('selected_row'))} "
                f"errors={about.get('errors')}"
            )
        about_zh = device_result.get("about_zh") or {}
        if about_zh:
            lines.append(
                f"- about_zh：file={about_zh.get('file')} lang={((about_zh.get('about_lang_probe') or {}).get('lang'))} "
                f"errors={about_zh.get('errors')}"
            )
        tour = device_result.get("subpage_tour") or {}
        if tour:
            lines += [
                "",
                "### 子页 tour（实际语言由像素探针判定）",
                "",
                "| HUB row | 文件 | 探测语言 | 方法 | rows | selected_row | SHA-256 |",
                "| --- | --- | --- | --- | ---: | ---: | --- |",
            ]
            for cap in tour.get("captures") or []:
                lines.append(
                    f"| `{cap.get('row')}` | `{cap.get('file')}` | `{cap.get('language')}` | "
                    f"{cap.get('language_method')} | {cap.get('rows')} | {cap.get('selected_row')} | "
                    f"`{str(cap.get('sha256') or '')[:12]}` |"
                )
            lines.append(
                f"- all_en={tour.get('all_en')} hub_row_before_main_exit={tour.get('hub_row_before_main_exit')} "
                f"errors={tour.get('errors')}"
            )
        nvs = device_result.get("nvs_persistence") or {}
        if nvs:
            lines.append(
                f"- nvs_persistence：ok={nvs.get('ok')} persisted_in_session={nvs.get('persisted_in_session')} "
                f"baseline_restored={nvs.get('baseline_restored')} scope={nvs.get('scope')}"
            )
        fin = device_result.get("final_checks") or {}
        if fin:
            det = fin.get("final_state_detected") or {}
            lines += [
                "",
                f"- final：file={fin.get('file')} checks={fin.get('checks')} "
                f"saved_checks={fin.get('saved_screenshot_checks')}",
                f"  - detected：screen={det.get('screen')} kind={det.get('kind')} phase={det.get('phase')} "
                f"green={det.get('green_pixels')} lang={det.get('lang')} ({det.get('lang_method')}) "
                f"large={det.get('large_type_evidence')} battery_ink={det.get('battery_indicator_ink')} "
                f"hub_row={det.get('hub_row_last_verified')}",
            ]
        lines += ["", "### 步骤", ""]
        steps = device_result.get("steps") or []
        if steps:
            lines += [
                "| 步骤 | 必选 | 状态 | 耗时(s) | 手势数 | 长按数 | 截图 | 错误 |",
                "| --- | --- | --- | ---: | ---: | ---: | --- | --- |",
            ]
            for step in steps:
                shots = ", ".join(f"`{s}`" for s in (step.get("screenshots") or [])) or "—"
                err = step.get("error") or ""
                if len(err) > 220:
                    err = err[:220] + "…"
                lines.append(
                    f"| `{step.get('name')}` | {step.get('required')} | {step.get('status')} | "
                    f"{step.get('elapsed_seconds')} | {len(step.get('gestures') or [])} | "
                    f"{len(step.get('raw_long_presses') or [])} | {shots} | {err} |"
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
        safety_viol = device_result.get("safety_zone_violations") or []
        lines += ["", "### 视觉安全区（[24,456]×[20,460]，像素阈值>40）", ""]
        if safety_viol:
            lines += [f"- FAIL: `{v.get('file')}` {v.get('violations')} bbox={v.get('bbox')}" for v in safety_viol]
        else:
            lines.append("- 全部设备截图安全区通过。")
        lines.append("")
    if host_result is not None:
        main = host_result.get("main") or {}
        lines += [
            "## Host 仿真（v0.5）",
            "",
            f"- 状态：`{host_result.get('status')}`",
            f"- 主仿真：{main.get('width')}×{main.get('height')} frames={main.get('frames')} "
            f"render_ms={main.get('host_render_ms')} mean_ms={main.get('host_render_mean_ms')} "
            f"encode_ms={main.get('host_encode_ms')} state_hash={main.get('state_hash')} "
            f"budget_ok={main.get('render_budget_ok')}",
            f"- v0.5 ≤1ms 目标：target_ok={host_result.get('v05_render_target_ok')} "
            f"warnings={host_result.get('v05_warnings') or []}",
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
    if analysis is not None:
        images = analysis.get("images") or []
        device_images = [i for i in images if i.get("category") == "device"]
        host_images = [i for i in images if i.get("category") == "host"]
        lines += ["## 设备截图", ""]
        lines += _image_table_v05(device_images) if device_images else ["- 无。"]
        lines += ["", "## Host 仿真帧", ""]
        lines += _image_table_v05(host_images) if host_images else ["- 无。"]
        lines += ["", "## 分析警告", ""]
        aw = analysis.get("warnings") or []
        lines += [f"- {w}" for w in aw] if aw else ["- 无。"]
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Mock Token Dial v0.5 driver (self-test and temp full-flow tests only)
# ---------------------------------------------------------------------------


class _NullLogger:
    def log(self, level: str, message: str) -> None:
        pass

    def info(self, message: str) -> None:
        pass

    def ok(self, message: str) -> None:
        pass

    def warn(self, message: str) -> None:
        pass

    def fail(self, message: str) -> None:
        pass

    def close(self) -> None:
        pass


class MockTokenDialDriver:
    """In-memory v0.5 UI state machine rendering synthetic probe frames."""

    def __init__(
        self, out_dir: Path, *, initial: dict[str, Any] | None = None,
        capture_hook: Callable[[str, "MockTokenDialDriver"], None] | None = None,
        device_id: str = "mock-device-0001", app_version: str = "0.5.0",
    ) -> None:
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.state: dict[str, Any] = {
            "screen": "main", "tab": 0, "hub_row": 0, "subpage": "display",
            "sub_row": 0, "lang": "en", "phase_idx": 0, "provider_idx": 0,
            "power": 0, "battery": "USB", "large_type": False,
            "reduce_motion": False, "aod_enabled": False,
        }
        if initial:
            self.state.update(initial)
        self.capture_hook = capture_hook
        self.device_id = device_id
        self.app_version = app_version
        self.seq = 0
        self.op = 0
        self.raw_down = False

    def _opid(self) -> str:
        self.op += 1
        return f"mock-op-{self.op}"

    def _phase_name(self) -> str:
        return PHASE_NAMES[self.state["phase_idx"] % len(PHASE_NAMES)]

    def _render_rgb(self) -> bytes:
        s = self.state
        power = POWER_CYCLE[s["power"] % 4].lower()
        if power != "active":
            return synthetic_frame(power=power)
        screen = s["screen"]
        if screen == "main":
            return synthetic_frame(
                screen="main", lang=s["lang"], phase=self._phase_name(),
                large_type=bool(s["large_type"]), battery=s["battery"],
            )
        if screen == "hub":
            return synthetic_frame(screen="hub", lang=s["lang"], hub_row=int(s["hub_row"]))
        if screen == "subpage":
            page = s["subpage"]
            return synthetic_frame(
                screen="subpage", lang=s["lang"], subpage=page,
                sub_rows=SUBPAGE_COUNTS[page], sub_row=int(s["sub_row"]),
                large_type=bool(s["large_type"]), reduce_motion=bool(s["reduce_motion"]),
                battery=s["battery"],
            )
        if screen == "detail":
            return synthetic_frame(screen="detail", lang=s["lang"], tab=int(s["tab"]))
        if screen == "about":
            return synthetic_frame(screen="about", lang=s["lang"])
        return synthetic_frame(screen="main", lang=s["lang"], phase="normal")

    def _adjust(self, direction: int) -> None:
        s = self.state
        if s["screen"] != "subpage":
            return
        page = s["subpage"]
        row = int(s["sub_row"])
        if page == "system":
            if row == 0:
                s["lang"] = "zh" if s["lang"] == "en" else "en"
            elif row == 1:
                idx = BATTERY_CYCLE.index(s["battery"])
                s["battery"] = BATTERY_CYCLE[(idx + direction) % len(BATTERY_CYCLE)]
            elif row == 2:
                s["power"] = (int(s["power"]) + direction) % 4
        elif page == "display":
            if row == 1:
                s["large_type"] = not bool(s["large_type"])
            elif row == 2:
                s["reduce_motion"] = not bool(s["reduce_motion"])

    def _apply(self, name: str) -> None:
        s = self.state
        if s["power"] != 0:
            power_row = (
                s["screen"] == "subpage" and s["subpage"] == "system"
                and int(s["sub_row"]) == 2
            )
            if power_row:
                if name == "tap":
                    s["power"] = 0
                    return
                if name == "swipe_right":
                    s["power"] = (int(s["power"]) + 1) % 4
                    return
                if name == "swipe_left":
                    s["power"] = (int(s["power"]) - 1) % 4
                    return
            s["power"] = 0
            return
        screen = s["screen"]
        if screen == "main":
            if name == "tap":
                s["phase_idx"] = (int(s["phase_idx"]) + 1) % len(PHASE_NAMES)
            elif name == "swipe_right":
                s["provider_idx"] = (int(s["provider_idx"]) + 1) % 3
            elif name == "swipe_left":
                s["provider_idx"] = (int(s["provider_idx"]) - 1) % 3
            elif name == "swipe_down":
                s["screen"] = "hub"
            elif name in ("swipe_up", "long_press"):
                s["screen"] = "detail"
                s["tab"] = 0
        elif screen == "detail":
            if name in ("tap", "swipe_right"):
                s["tab"] = (int(s["tab"]) + 1) % 3
            elif name == "swipe_left":
                s["tab"] = (int(s["tab"]) - 1) % 3
            elif name in ("swipe_down", "long_press"):
                s["screen"] = "main"
        elif screen == "hub":
            if name == "swipe_right":
                s["hub_row"] = (int(s["hub_row"]) + 1) % 6
            elif name == "swipe_left":
                s["hub_row"] = (int(s["hub_row"]) - 1) % 6
            elif name == "tap":
                s["subpage"] = HUB_ROWS[int(s["hub_row"]) % 6]
                s["sub_row"] = 0
                s["screen"] = "subpage"
            elif name in ("swipe_up", "swipe_down", "long_press"):
                s["screen"] = "main"
        elif screen == "subpage":
            page = s["subpage"]
            count = SUBPAGE_COUNTS[page]
            row = int(s["sub_row"])
            if name == "tap":
                if page == "system" and row == 3:
                    s["screen"] = "about"
                else:
                    self._adjust(1)
            elif name == "swipe_right":
                if not (page == "system" and row == 3):
                    self._adjust(1)
            elif name == "swipe_left":
                if not (page == "system" and row == 3):
                    self._adjust(-1)
            elif name == "swipe_up":
                s["sub_row"] = (row + 1) % count
            elif name == "swipe_down":
                s["sub_row"] = (row - 1) % count
            elif name == "long_press":
                s["screen"] = "hub"
        elif screen == "about":
            if name in ("tap", "long_press", "swipe_up", "swipe_down"):
                s["screen"] = "subpage"
                s["subpage"] = "system"
                s["sub_row"] = 3

    def inject_gesture(self, name: str, reason: str, **_: Any) -> dict[str, Any]:
        self.seq += 1
        self._apply(name)
        return {
            "seq": self.seq, "name": name, "reason": reason,
            "operation_id": self._opid(), "status": "succeeded", "ok": True,
            "accepted": True, "points": 1, "wall_ms": 1.0, "duration_ms": 1.0,
        }

    def raw_pointer(
        self, phase: int, x: int, y: int, sequence: int, *, reason: str,
        deadline_ms: int = 3000,
    ) -> dict[str, Any]:
        op = self._opid()
        if phase == 0:
            self.raw_down = True
        elif phase == 2:
            if self.raw_down:
                self.raw_down = False
                self._apply("long_press")
        return {
            "ok": True, "operation_id": op, "status": "succeeded",
            "pointer": {"phase": phase, "track": 0, "x": x, "y": y, "sequence": sequence},
            "wall_ms": 0.1, "duration_ms": 0.1, "reason": reason,
        }

    def ctl_screenshot(self, target: Path) -> dict[str, Any]:
        target = Path(target)
        write_png_rgb(target, 480, 480, self._render_rgb())
        return {
            "ok": True, "exit_code": 0, "elapsed_seconds": 0.0,
            "parsed": {"operation_id": self._opid(), "device_id": self.device_id,
                       "content_type": "image/png", "path": str(target)},
            "stderr_tail": "", "stdout_tail": "",
        }

    def capture(
        self, *, provider: str, phase: str, out_name: str,
        gestures: list[dict[str, Any]], kind: str = "matrix",
    ) -> dict[str, Any]:
        if self.capture_hook is not None:
            self.capture_hook(out_name, self)
        target = (self.out_dir / out_name).resolve()
        write_png_rgb(target, 480, 480, self._render_rgb())
        return {
            "name": out_name.removesuffix(".png"), "kind": kind,
            "provider": provider, "phase": phase, "file": out_name,
            "width": 480, "height": 480, "size": target.stat().st_size,
            "sha256": q3.sha256_file(target), "device_id": self.device_id,
            "boot_id": "mock-boot-1", "operation_id": self._opid(),
            "captured_at": q3.iso_now(), "gesture_log": gestures,
        }

    def fetch_device_metadata(self) -> dict[str, Any]:
        return {
            "device_id": self.device_id, "boot_id": "mock-boot-1",
            "firmware_mode": "normal", "app_version": self.app_version,
            "project_name": "token_dial", "firmware_sha256": "mock-sha",
        }


# ---------------------------------------------------------------------------
# Self-test (static, no device / Gateway / simulator / shared build)
# ---------------------------------------------------------------------------


def _mock_result() -> dict[str, Any]:
    return {
        "mode": "device", "status": "not-started", "steps": [],
        "screenshots": [], "gesture_log": [], "raw_pointer_log": [],
        "raw_long_presses": [], "probes": [], "capture_checks": {},
        "hub_alignments": [], "subpage_row_moves": [], "failures": [],
        "warnings": [],
    }


def _mock_args() -> argparse.Namespace:
    return argparse.Namespace(
        long_press_hold=0.0, hold_settle=0.0, gesture_wait=0.0,
        zh_detail=False, no_about_zh=False, skip_nvs=False,
    )


def run_self_test() -> int:
    results: list[tuple[str, bool, str]] = []

    def check(name: str, condition: bool, detail: str = "") -> None:
        results.append((name, bool(condition), detail))
        print(f"[{'OK' if condition else 'FAIL'}] {name}" + (f" ({detail})" if detail and not condition else ""))

    def feat(frame: bytes, safety: bool = False) -> dict[str, Any]:
        return extract_features(frame, 480, 480, with_safety=safety)

    # 1) qa_v03 / qa_v04 helpers importable & gesture payloads valid.
    check("qa_v03 helpers", all(callable(getattr(q3, n, None)) for n in (
        "GatewaySession", "DeviceDriver", "run_sim_command", "decode_png_rgb",
        "analyze_rgb", "sha256_file",
    )))
    check("qa_v04 helpers", all(callable(getattr(q4, n, None)) for n in (
        "run_host_mode_v04", "run_step", "classify_power_screen", "phase_align_steps",
    )))
    for gname in ("tap", "swipe_right", "swipe_left", "swipe_down", "swipe_up"):
        payload = q3.gesture_payload(gname)
        check(f"gesture payload {gname}",
              isinstance(payload.get("begin"), dict) and isinstance(payload.get("end"), dict))
    lp = q3.gesture_payload("long_press")
    check("legacy long_press payload", len(lp.get("moves") or []) == 160)
    raw = struct.pack("<BBhhHI", 0, 0, 239, 239, 0, 123)
    check("raw pointer payload layout", len(raw) == 12 and raw[0] == 0 and raw[1] == 0)

    # 2) phase alignment math.
    for best in range(7):
        steps = q4.phase_align_steps(best, 6, 7)
        check(f"phase align best={best}", (6 + steps) % 7 == best and 0 <= steps <= 6)

    # 3) synthetic frame detection.
    f = feat(synthetic_frame(screen="main", lang="en", phase="normal"))
    check("detect main EN normal",
          classify_screen(f) == "main" and language_from_main(f)["lang"] == "en"
          and classify_phase(f) == "normal" and f["green_pixels"] >= NORMAL_GREEN_MIN,
          f"{classify_screen(f)} {language_from_main(f)} {classify_phase(f)}")
    f = feat(synthetic_frame(screen="main", lang="zh", phase="normal"))
    check("detect main ZH",
          classify_screen(f) == "main" and language_from_main(f)["lang"] == "zh"
          and classify_phase(f) == "normal")
    f = feat(synthetic_frame(screen="main", lang="zh", phase="normal", large_type=True))
    check("detect main ZH large (hint absent)",
          classify_screen(f) == "main" and f["hint"]["kind"] == "absent"
          and language_from_main(f)["lang"] == "zh")
    f = feat(synthetic_frame(screen="main", lang="en", phase="normal", battery="4"))
    check("detect main EN low battery 4%",
          classify_screen(f) == "main" and language_from_main(f)["lang"] == "en"
          and f["hint"]["kind"] == "low_power_bar"
          and f["battery_indicator_ink"] >= 30 and classify_phase(f) == "normal")
    for ph in ("pace", "warn80", "crit95", "over"):
        fp = feat(synthetic_frame(screen="main", lang="en", phase=ph))
        check(f"detect main phase {ph}", classify_phase(fp) == ph, f"{classify_phase(fp)}")
    fp = feat(synthetic_frame(screen="main", lang="en", phase="stale"))
    check("detect main stale/offline neutral", classify_phase(fp) == "neutral", f"{classify_phase(fp)}")

    f = feat(synthetic_frame(screen="hub", lang="en", hub_row=2))
    check("detect hub row2 EN",
          classify_screen(f) == "hub" and f["selected_row"] == 2
          and len(f["bar_clusters"]) == 6 and language_from_hint(f)["lang"] == "en")
    f = feat(synthetic_frame(screen="hub", lang="zh", hub_row=4))
    check("detect hub row4 ZH",
          classify_screen(f) == "hub" and f["selected_row"] == 4
          and language_from_hint(f)["lang"] == "zh")

    f0 = feat(synthetic_frame(screen="subpage", subpage="system", sub_rows=4, sub_row=0, lang="en"))
    r0 = system_row0_language(synthetic_frame(screen="subpage", subpage="system", sub_rows=4, sub_row=0, lang="en"), 480, 480, f0)
    check("detect SYSTEM row0 EN",
          classify_screen(f0) == "subpage" and f0["selected_row"] == 0
          and len(f0["bar_clusters"]) == 4 and r0["lang"] == "en"
          and language_from_hint(f0)["lang"] == "en", f"{r0}")
    zh_frame = synthetic_frame(screen="subpage", subpage="system", sub_rows=4, sub_row=0, lang="zh")
    fz = feat(zh_frame)
    rz = system_row0_language(zh_frame, 480, 480, fz)
    check("detect SYSTEM row0 ZH",
          classify_screen(fz) == "subpage" and rz["lang"] == "zh"
          and language_from_hint(fz)["lang"] == "zh", f"{rz}")

    for bat, expect in (("USB", "usb"), ("4", "4"), ("82", "mid"), ("12", "mid")):
        frame = synthetic_frame(screen="subpage", subpage="system", sub_rows=4, sub_row=1,
                                lang="en", battery=bat)
        fb = feat(frame)
        vb = system_row1_battery(frame, 480, 480, fb)
        check(f"detect SYSTEM row1 battery {bat}", fb["selected_row"] == 1 and vb["value"] == expect,
              f"{vb}")

    a = synthetic_frame(screen="subpage", subpage="display", sub_rows=4, sub_row=1, lang="en", large_type=False)
    b = synthetic_frame(screen="subpage", subpage="display", sub_rows=4, sub_row=1, lang="en", large_type=True)
    fa = feat(a); box = _value_box_for_row(fa, 1)
    check("detect DISPLAY large toggle value diff",
          fa["selected_row"] == 1 and box is not None and region_changed_pixels(a, b, 480, *box) > 5)
    a2 = synthetic_frame(screen="subpage", subpage="display", sub_rows=4, sub_row=2, lang="en", reduce_motion=False)
    b2 = synthetic_frame(screen="subpage", subpage="display", sub_rows=4, sub_row=2, lang="en", reduce_motion=True)
    fa2 = feat(a2); box2 = _value_box_for_row(fa2, 2)
    check("detect DISPLAY reduce-motion value diff",
          fa2["selected_row"] == 2 and box2 is not None and region_changed_pixels(a2, b2, 480, *box2) > 5)

    for tab_idx, tab_name in enumerate(TABS):
        ft = feat(synthetic_frame(screen="detail", lang="en", tab=tab_idx))
        check(f"detect detail tab {tab_name}",
              classify_screen(ft) == "detail" and detect_detail_tab(ft) == tab_idx)
    for lang in ("en", "zh"):
        fb = feat(synthetic_frame(screen="about", lang=lang))
        check(f"detect about {lang}",
              classify_screen(fb) == "about" and language_from_hint(fb)["lang"] == lang,
              f"{classify_screen(fb)} {language_from_hint(fb)}")

    fs = feat(synthetic_frame(power="sleep"))
    faod = feat(synthetic_frame(power="aod"))
    base_feat = feat(synthetic_frame(screen="subpage", subpage="system", sub_row=2))
    fdim = feat(synthetic_frame(power="dim"))
    check("detect power sleep", classify_screen(fs) == "sleep" and fs["nonblack_ratio"] == 0.0)
    check("detect power aod", classify_screen(faod) == "aod", f"{classify_screen(faod)} {faod['nonblack_ratio']} {faod['mean_luminance']}")
    check("detect power dim vs base", observe_kind(fdim, base_feat) == "dim", str(observe_kind(fdim, base_feat)))
    check("detect active subpage with base", observe_kind(base_feat, base_feat) == "subpage")

    safe_main = feat(synthetic_frame(screen="main", lang="en"), safety=True)
    check("safety zone synthetic main within", safety_zone(safe_main)["within"] is True,
          str(safety_zone(safe_main)))
    bad = bytearray(synthetic_frame(screen="main", lang="en"))
    o = (10 * 480 + 10) * 3
    bad[o:o + 3] = bytes((255, 255, 255))
    bad_feat = feat(bytes(bad), safety=True)
    check("safety zone detects out-of-box ink", safety_zone(bad_feat)["within"] is False)

    # 4) parsing / output paths / source detection.
    args = parse_args(["--self-test"])
    check("parse --self-test", args.self_test is True and args.gesture_wait >= 1.0)
    check("default output root v0.5", DEFAULT_OUT_ROOT.name == "v0.5"
          and DEFAULT_OUT_ROOT.parent.name == "firmware")
    tag_path = resolve_output(argparse.Namespace(out=None, tag="unit"))
    check("resolve tag output", tag_path == (DEFAULT_OUT_ROOT / "unit").resolve())
    det = detect_v05_source(Path(r"C:\nonexistent-token-dial-project"))
    check("detect_v05_source missing project", det["supported"] is False and det["markers"] == [])

    # 5) mock navigation / roundtrip / failure honesty.
    with tempfile.TemporaryDirectory(prefix="qa_v05_selftest_") as tmp:
        tmp_path = Path(tmp)
        # 5a. uncertain hub_row start -> reset/aligned by probes only.
        d = MockTokenDialDriver(tmp_path / "hub", initial={"screen": "hub", "hub_row": 3})
        flow = V05DeviceFlow(d, out=tmp_path / "hub", logs_dir=tmp_path / "hub" / "logs",
                             logger=_NullLogger(), args=_mock_args(), result=_mock_result())
        rec, p = flow.align_hub_row(0, "selftest hub")
        check("mock HUB align row3 -> row0 by probes",
              rec["ok"] and p["features"]["selected_row"] == 0 and d.state["hub_row"] == 0
              and rec["swipes"] == 3 and len(flow.result["probes"]) == 4,
              f"{rec.get('swipes')} probes={len(flow.result['probes'])}")

        # 5b. initial language ZH -> restored EN via probe-verified SYSTEM path.
        d = MockTokenDialDriver(tmp_path / "zh", initial={"screen": "main", "lang": "zh"})
        flow = V05DeviceFlow(d, out=tmp_path / "zh", logs_dir=tmp_path / "zh" / "logs",
                             logger=_NullLogger(), args=_mock_args(), result=_mock_result())
        rec = flow.ensure_language_en("selftest zh->en")
        check("mock ZH start -> EN restored",
              rec.get("ok") and rec.get("toggled") is True and d.state["lang"] == "en"
              and rec["main_after"]["lang"] == "en", str(rec.get("main_after")))
        # already EN -> skip with zero gestures.
        d2 = MockTokenDialDriver(tmp_path / "en", initial={"screen": "main", "lang": "en"})
        flow2 = V05DeviceFlow(d2, out=tmp_path / "en", logs_dir=tmp_path / "en" / "logs",
                              logger=_NullLogger(), args=_mock_args(), result=_mock_result())
        rec2 = flow2.ensure_language_en("selftest already en")
        check("mock already EN skips toggle",
              rec2.get("skipped") is True and rec2.get("toggled") is False
              and len(flow2.result["gesture_log"]) == 0)

        # 5c. ABOUT round trip (tap + horizontal ignored + tap/long-press back).
        d = MockTokenDialDriver(tmp_path / "about", initial={
            "screen": "subpage", "subpage": "system", "sub_row": 3, "lang": "en",
        })
        flow = V05DeviceFlow(d, out=tmp_path / "about", logs_dir=tmp_path / "about" / "logs",
                             logger=_NullLogger(), args=_mock_args(), result=_mock_result())
        info = step_about_en(flow)
        check("mock ABOUT round trip",
              info.get("errors") == [] and d.state["screen"] == "subpage"
              and d.state["subpage"] == "system" and d.state["sub_row"] == 3
              and (tmp_path / "about" / "about.png").is_file()
              and flow.result["capture_checks"]["about.png"]["lang"] == "en",
              str(info.get("errors")))

        # 5d. final verification must FAIL (not fake PASS) when saved frame is ZH.
        def force_zh_on_final(out_name: str, drv: MockTokenDialDriver) -> None:
            if out_name == "final_main_en.png":
                drv.state["lang"] = "zh"

        d = MockTokenDialDriver(tmp_path / "final_bad", capture_hook=force_zh_on_final,
                                initial={"screen": "main", "lang": "en", "phase_idx": 0})
        flow = V05DeviceFlow(d, out=tmp_path / "final_bad",
                             logs_dir=tmp_path / "final_bad" / "logs",
                             logger=_NullLogger(), args=_mock_args(), result=_mock_result())
        flow.result["subpage_tour"] = {"hub_row_before_main_exit": 0}
        failed = False
        try:
            step_final_main(flow)
        except q3.DeviceFlowError:
            failed = True
        fc = flow.result.get("final_checks") or {}
        check("mock final failure is FAIL (not fake PASS)",
              failed and fc.get("saved_screenshot_checks", {}).get("language_en") is False
              and bool(fc.get("errors")), str(fc.get("errors")))

        # 5e. final verification succeeds on real EN/NORMAL/ACTIVE/USB/large=false.
        d = MockTokenDialDriver(tmp_path / "final_ok", initial={"screen": "main", "lang": "en"})
        flow = V05DeviceFlow(d, out=tmp_path / "final_ok",
                             logs_dir=tmp_path / "final_ok" / "logs",
                             logger=_NullLogger(), args=_mock_args(), result=_mock_result())
        flow.result["subpage_tour"] = {"hub_row_before_main_exit": 0}
        info = step_final_main(flow)
        check("mock final success verified by probes",
              info.get("errors") == [] and all(info["checks"].values())
              and all(info["saved_screenshot_checks"].values())
              and flow.result["final_state"]["lang"] == "en"
              and flow.result["final_state"]["phase"] == "normal",
              str(info.get("errors")))

    failed_results = [r for r in results if not r[1]]
    print(f"\n[{'OK' if not failed_results else 'FAIL'}] self-test: "
          f"{len(results) - len(failed_results)}/{len(results)} passed")
    return 0 if not failed_results else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Token Dial v0.5 QA harness: probe-verified device matrix, "
                    "host simulator replays and image/safety analysis.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  python tools/qa_v05.py --self-test\n"
               "  python tools/qa_v05.py --device --host --tag final\n"
               "  python tools/qa_v05.py --host --replay all --tag host-check\n"
               "  python tools/qa_v05.py --analyze --out evidence/firmware/v0.5/final\n"
               "\nDo not run --device on pre-v0.5 firmware (devices <0.5 are skipped\n"
               "unless --force-v05 is passed). The harness never restarts or flashes;\n"
               "manual fallback after an interrupted run is the official\n"
               "'mosaico.py iris restart --project projects/token_dial --device-id ...'.\n",
    )
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--out", type=Path, default=None, help="output evidence directory")
    target.add_argument("--tag", default=None, help="output under evidence/firmware/v0.5/<tag>")
    parser.add_argument("--device", action="store_true", help="run probe-verified device v0.5 matrix")
    parser.add_argument("--host", action="store_true", help="run host simulator + six replays")
    parser.add_argument("--analyze", action="store_true", help="analyze PNGs and write analysis.json + summary.md")
    parser.add_argument("--self-test", action="store_true", help="run static + mock unit tests only")
    parser.add_argument("--skip-device", action="store_true", help="skip device operations even if --device is implied")
    parser.add_argument("--force-v05", action="store_true",
                        help="run v0.5 device flow even if app_version < 0.5.0 (e.g. version string kept at 0.4.0)")
    parser.add_argument("--force-v04", action="store_true", help=argparse.SUPPRESS)  # compat no-op
    parser.add_argument("--subpage-next-swipe", choices=["auto", "down", "up"], default="auto",
                        help=argparse.SUPPRESS)  # compatibility placeholder; v0.5 calibrates from probes
    parser.add_argument("--no-about-zh", action="store_true", help="skip the optional Chinese ABOUT capture")
    parser.add_argument("--zh-detail", action="store_true", help="also capture optional detail_log_zh.png")
    parser.add_argument("--skip-nvs", action="store_true", help="skip optional in-session prefs persistence check")
    parser.add_argument("--device-id", default=None,
                        help=f"device id (default auto; known board: {q3.DEFAULT_DEVICE_ID})")
    parser.add_argument("--workspace", type=Path, default=q3.DEFAULT_WORKSPACE, help="agent_vane_ws workspace dir")
    parser.add_argument("--project", default=q3.DEFAULT_PROJECT_REL,
                        help="project path relative to workspace (or absolute)")
    parser.add_argument("--iris-python", type=Path, default=None, help="ESP-Iris host venv python")
    parser.add_argument("--iris-script", type=Path, default=None, help="esp_iris.py tool path")
    parser.add_argument("--reference-image", type=Path, default=q3.DEFAULT_REFERENCE_IMAGE,
                        help="legacy baseline PNG for analysis diff")
    parser.add_argument("--frames", type=int, default=120, help="host sim frames (default 120)")
    parser.add_argument("--replay", nargs="?", const="all", default="all",
                        help="host replay scenarios: all or comma list "
                             "(tap,swipe_right,swipe_left,long_press,swipe_down,swipe_up)")
    parser.add_argument("--screenshot-method", choices=["ctl", "mosaico"], default="ctl",
                        help="device frame capture path (default ctl)")
    parser.add_argument("--gesture-wait", type=float, default=1.2,
                        help="seconds after each gesture (default 1.2; keep >=0.4 so the ~200ms v0.5 fade completes)")
    parser.add_argument("--gateway-timeout", type=float, default=45.0)
    parser.add_argument("--device-timeout", type=float, default=25.0)
    parser.add_argument("--cleanup-wait", type=float, default=42.0)
    parser.add_argument("--host-timeout", type=float, default=300.0)
    parser.add_argument("--long-press-hold", type=float, default=0.95,
                        help="wall-clock hold between raw pointer phase0 down/phase2 up")
    parser.add_argument("--hold-settle", type=float, default=0.7,
                        help="seconds to wait after raw pointer up before next probe/capture")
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

    logger.info(f"Token Dial v0.5 QA harness v{VERSION} -> {out}")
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
                    "mode": "device", "status": "failed", "skipped": True,
                    "reason": msg, "failures": [{"step": "preflight", "detail": msg}],
                    "cleanup": {"started_by_us": False, "clean": True},
                }
                q3._write_json(out / "device_matrix.json", device_result)
            elif not iris_script.is_file():
                msg = f"esp_iris.py not found: {iris_script}"
                logger.fail(msg)
                device_result = {
                    "mode": "device", "status": "failed", "skipped": True,
                    "reason": msg, "failures": [{"step": "preflight", "detail": msg}],
                    "cleanup": {"started_by_us": False, "clean": True},
                }
                q3._write_json(out / "device_matrix.json", device_result)
            else:
                device_result = run_device_v05(
                    args, out, workspace, project, rel_project, env, python_exe,
                    iris_python, iris_script, logger,
                )
        if do_host:
            try:
                host_result = q4.run_host_mode_v04(
                    args, out, workspace, project, rel_project, env, python_exe, logger
                )
                host_result["feature_detection_v05"] = detect_v05_source(project)
                main_rec = host_result.get("main") or {}
                render_ms = main_rec.get("host_render_ms")
                target_ok = render_ms is not None and render_ms <= 1.0
                host_result["v05_render_target_ms"] = 1.0
                host_result["v05_render_target_ok"] = target_ok
                v05_warnings: list[str] = []
                if not target_ok:
                    v05_warnings.append(
                        f"host_render_ms={render_ms} exceeds v0.5 target 1.0ms (recorded, non-fatal)"
                    )
                    logger.warn(v05_warnings[-1])
                host_result["v05_warnings"] = v05_warnings
                q3._write_json(out / "host" / "host_results.json", host_result)
            except Exception as error:  # noqa: BLE001 - keep run report / analysis alive
                logger.fail(f"host mode unexpected error: {type(error).__name__}: {error}")
                host_result = {
                    "mode": "host", "status": "fail", "fatal": True,
                    "failures": [{"stage": "host-unexpected",
                                  "detail": f"{type(error).__name__}: {error}"}],
                    "replays": [], "main": None,
                }
        if do_analyze or do_device or do_host:
            try:
                analysis_result = run_analysis_v05(out, args.reference_image, logger)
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
                    fatal_failures.append({"stage": "host-status",
                                           "detail": f"status={host_result.get('status')}"})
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
                "probes": len(device_result.get("probes") or []),
                "failures": device_result.get("failures") or [],
                "warnings": device_result.get("warnings") or [],
                "safety_zone_violations": device_result.get("safety_zone_violations") or [],
                "final_state": device_result.get("final_state"),
                "subpage_languages": {
                    c.get("row"): c.get("language")
                    for c in ((device_result.get("subpage_tour") or {}).get("captures") or [])
                },
                "cleanup_clean": (device_result.get("cleanup") or {}).get("clean"),
                "gateway_started": (device_result.get("cleanup") or {}).get("started_by_us"),
            }
        host_summary = None
        if host_result is not None:
            hm = host_result.get("main") or {}
            host_summary = {
                "status": host_result.get("status"),
                "fatal": False,
                "render_ms": hm.get("host_render_ms"),
                "render_mean_ms": hm.get("host_render_mean_ms"),
                "encode_ms": hm.get("host_encode_ms"),
                "frames": hm.get("frames"),
                "width": hm.get("width"),
                "height": hm.get("height"),
                "state_hash": hm.get("state_hash"),
                "render_budget_ok": hm.get("render_budget_ok"),
                "v05_render_target_ok": host_result.get("v05_render_target_ok"),
                "v05_warnings": host_result.get("v05_warnings") or [],
                "replays": [
                    {"scenario": r.get("scenario"), "status": r.get("status"),
                     "state_hash": r.get("state_hash"), "render_ms": r.get("host_render_ms")}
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
                "safety_zone_violations": analysis_result.get("safety_zone_violations") or [],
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
            + (" --force-v05" if args.force_v05 else "")
        ).strip()
        run_report = {
            "tool": "token_dial/tools/qa_v05.py",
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
                "force_v05": bool(args.force_v05),
                "force_v04": bool(args.force_v04),
                "subpage_next_swipe": args.subpage_next_swipe,
                "device_id": args.device_id,
                "replay": args.replay,
                "frames": args.frames,
                "gesture_wait": args.gesture_wait,
                "screenshot_method": args.screenshot_method,
                "long_press_hold": args.long_press_hold,
                "hold_settle": args.hold_settle,
                "no_about_zh": bool(args.no_about_zh),
                "zh_detail": bool(args.zh_detail),
                "skip_nvs": bool(args.skip_nvs),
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
        summary = build_summary_md_v05(analysis_result, device_result, host_result, run_report)
        (out / "summary.md").write_text(summary, encoding="utf-8")
        logger.info(
            f"run finished in {elapsed}s ok={run_ok} "
            f"device={(device_summary or {}).get('status')} host={(host_summary or {}).get('status')}"
        )
        logger.close()
    return 0 if run_report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
