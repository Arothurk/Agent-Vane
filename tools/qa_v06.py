#!/usr/bin/env python3
"""Token Dial v0.6 QA harness (ABOUT fix, LIVE acceptance, v0.5 regression).

Python 3.12 standard library only.  Reuses ``qa_v03.py`` device/Gateway/PNG
helpers, ``qa_v04.py`` host/step helpers and ``qa_v05.py`` probe-driven device
matrix, while fixing the two v0.5 ABOUT defects and adding Host-Bridge LIVE
verification:

* v0.5 ABOUT: the real ABOUT screen (two cards + privacy accent bar) was
  classified as a 2-row subpage because the classifier had no ABOUT-card
  feature set (it only checked the cyan topbar and generic row clusters).
  v0.6 adds a dedicated ``about_probe`` / ``is_about_geometry`` (title ink,
  2-card cluster geometry, non-black ratio, content signal-green accent,
  version-tag box) and classifies ABOUT before subpages.  The ABOUT flow now
  also re-verifies SYSTEM row4 via HUB pixel probes, verifies the opened
  subpage has exactly 4 rows (long-press back to HUB and re-align otherwise),
  walks SYSTEM rows to row3 with up/down pixel probes (row0 -> swipe_down wrap
  to row3 when possible), and checks horizontal-swipe ignore, tap-return and
  long-press-return against SYSTEM row3.
* v0.6 LIVE/DEMO topbar: D3 renders ``LIVE`` in signal green instead of the
  cyan ``DEMO``.  v0.5 probes required cyan pixels in the topbar and would
  classify a LIVE screen as ``unknown_ui``; v0.6 extracts both cyan and green
  topbar counts and accepts either accent for UI screens, while a dedicated
  topbar probe decides LIVE vs DEMO.
* v0.6 LIVE acceptance: invokes ``python -m av_bridge.push_device --source
  codex --once`` from ``bridge/`` (D4 tool; if missing/failing the step is
  recorded as FAIL, never crashes the run), waits 1 s, captures
  ``live_codex.png`` and verifies with pixels: signal-green LIVE topbar,
  PACE caution-yellow phase, 52% ring sweep (not DEMO CODEX PACE 59% / NORMAL
  64%), short CODEX provider label, diff vs DEMO CLAUDE NORMAL and vs DEMO
  CLAUDE PACE.  Heartbeats are then sent (``--repeat N --interval S`` when the
  D4 CLI exposes it, else ``--once`` calls 1 s apart), ``live_heartbeat.png``
  must remain LIVE, and after >15 s of silence ``live_expired_demo.png`` must
  show cyan DEMO topbar + DEMO NORMAL view.  No restart/flash/serial access is
  used; cleanup releases the device, kills only our own Gateway client PID
  tree, waits for idle shutdown and reconciles only when necessary.
* ``--quick`` runs only start alignment + MAIN baseline + ABOUT(EN/ZH) + LIVE +
  key captures + final DEMO MAIN; default runs the full v0.5 regression matrix
  (MAIN phases, ZH, large type, low battery, power AOD/SLEEP wake, DETAIL tabs,
  subpage tour, in-session NVS) + six host replays.

Only ``--device`` touches hardware, and devices with app_version < 0.6 are
skipped as ``expected-unsupported`` (``--force-v06`` overrides).  Outputs go
under ``evidence/firmware/v0.6/<tag>/`` (or ``--out``):
``device_matrix.json``, ``host/host_results.json``, ``analysis.json``,
``summary.md``, ``run.json``, ``environment.json``, ``run.log`` and ``logs/``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

SCRIPT_PATH = Path(__file__).resolve()
TOOLS_DIR = SCRIPT_PATH.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import qa_v03 as q3  # noqa: E402
import qa_v04 as q4  # noqa: E402
import qa_v05 as q5  # noqa: E402

TOKEN_DIAL_ROOT = SCRIPT_PATH.parents[1]
BRIDGE_DIR = TOKEN_DIAL_ROOT / "bridge"
DEFAULT_OUT_ROOT = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.6"
DEFAULT_PUSH_SCRIPT = BRIDGE_DIR / "av_bridge" / "push_device.py"
DEFAULT_DEMO_PACE_REFERENCE = (
    TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.5" / "final" / "main_pace_en.png"
)
VERSION = "1.0"

HUB_ROWS = q5.HUB_ROWS
SUBPAGE_COUNTS = q5.SUBPAGE_COUNTS
TABS = q5.TABS
PHASE_NAMES = q5.PHASE_NAMES

# Topbar right accent region (same box used by qa_v05 cyan_topbar).
TOPBAR_X0, TOPBAR_X1, TOPBAR_Y0, TOPBAR_Y1 = 290, 470, 25, 65
TOPBAR_ACCENT_MIN = 60
TOPBAR_DOMINANCE = 2.0

# ABOUT geometry / feature thresholds derived from v0.5 device captures:
#   about_en/about_zh : nonblack ~0.585, title ink 601..729, content green 188,
#                       2 card clusters (y0~110 h64; y1~334 h135), version tag
#                       box 69x9 ink 142, ring_ratio 0.408, tabstrip 0.089.
#   pair subpage      : nonblack 0.300, content green 2068, clusters y0=191.
ABOUT_NB_MIN, ABOUT_NB_MAX = 0.45, 0.80
ABOUT_TITLE_INK_MIN, ABOUT_TITLE_INK_MAX = 250, 1700
ABOUT_TITLE_BH_MIN, ABOUT_TITLE_BW_MIN = 12, 35
ABOUT_GREEN_MIN, ABOUT_GREEN_MAX = 60, 750
ABOUT_RING_MAX = 0.55
ABOUT_TABSTRIP_MAX = 0.55
ABOUT_PC_INK_MAX, ABOUT_PC_BH_MAX = 320, 12

# LIVE / DEMO probes.
LIVE_RING_SWEEP_MIN, LIVE_RING_SWEEP_MAX = 48.0, 57.0  # packet hero_left_pct=52 -> ~53.3
DEMO_NORMAL_SWEEP_MIN, DEMO_NORMAL_SWEEP_MAX = 60.0, 69.0  # DEMO NORMAL 64% -> ~65.3
LIVE_YELLOW_MIN, LIVE_YELLOW_MAX = 600, 4000
LIVE_GREEN_CONTENT_MAX = 700
LIVE_PROVIDER_BW_MAX = 140  # "CODEX · 5H" ~105 px; "CLAUDE CODE · 5H" ~156 px
DEMO_PROVIDER_BW_MIN = 145
EXPIRY_CONTENT_DIFF_MAX_RATIO = 0.05
LIVE_DIFF_VS_NORMAL_MIN_PIXELS = 2000
LIVE_DIFF_VS_NORMAL_MIN_RATIO = 0.02
LIVE_DIFF_VS_DEMO_PACE_MIN_PIXELS = 250
LIVE_PROVIDER_DIFF_MIN = 40
LIVE_WEEK_DIFF_MIN = 100

REQUIRED_SCREENSHOTS_FULL = list(q5.REQUIRED_SCREENSHOTS) + [
    "live_codex.png", "live_heartbeat.png", "live_expired_demo.png",
]
REQUIRED_SCREENSHOTS_QUICK = [
    "main_normal_en.png", "about.png", "live_codex.png", "live_heartbeat.png",
    "live_expired_demo.png", "final_main_en.png",
]


# ---------------------------------------------------------------------------
# v0.6 feature extraction and screen/language/ABOUT/LIVE probes
# ---------------------------------------------------------------------------


def _is_cyan(r: int, g: int, b: int) -> bool:
    return b >= 150 and g >= 120 and b > r + 40 and g > r + 30


def _is_green(r: int, g: int, b: int) -> bool:
    return g >= 140 and g - r >= 25 and g - b >= 45


def extract_features_v06(
    rgb: bytes, width: int = 480, height: int = 480, *, with_safety: bool = False,
) -> dict[str, Any]:
    """qa_v05 feature superset with green/cyan topbar and content accent."""
    features = q5.extract_features(rgb, width, height, with_safety=with_safety)
    top_green = 0
    top_cyan = 0
    x0 = max(0, min(width, TOPBAR_X0))
    x1 = max(0, min(width, TOPBAR_X1))
    y0 = max(0, min(height, TOPBAR_Y0))
    y1 = max(0, min(height, TOPBAR_Y1))
    for y in range(y0, y1):
        row = y * width
        for x in range(x0, x1):
            o = (row + x) * 3
            r, g, b = rgb[o], rgb[o + 1], rgb[o + 2]
            if _is_green(r, g, b):
                top_green += 1
            elif _is_cyan(r, g, b):
                top_cyan += 1
    features["topbar_green"] = top_green
    features["topbar_cyan"] = max(int(features.get("cyan_topbar") or 0), top_cyan)
    features["topbar_accent"] = features["topbar_green"] + features["topbar_cyan"]
    if (
        features["topbar_green"] >= TOPBAR_ACCENT_MIN
        and features["topbar_green"] >= TOPBAR_DOMINANCE * max(features["topbar_cyan"], 1)
    ):
        mode = "live"
    elif (
        features["topbar_cyan"] >= TOPBAR_ACCENT_MIN
        and features["topbar_cyan"] >= TOPBAR_DOMINANCE * max(features["topbar_green"], 1)
    ):
        mode = "demo"
    else:
        mode = "unknown"
    features["topbar_mode"] = mode
    features["green_content"] = max(
        0, int(features.get("green_pixels") or 0) - features["topbar_green"]
    )
    return features


def topbar_probe(features: dict[str, Any]) -> dict[str, Any]:
    green = int(features.get("topbar_green") or 0)
    cyan = int(features.get("topbar_cyan") or features.get("cyan_topbar") or 0)
    accent = green + cyan
    mode = features.get("topbar_mode")
    if mode is None:
        if green >= TOPBAR_ACCENT_MIN and green >= TOPBAR_DOMINANCE * max(cyan, 1):
            mode = "live"
        elif cyan >= TOPBAR_ACCENT_MIN and cyan >= TOPBAR_DOMINANCE * max(green, 1):
            mode = "demo"
        else:
            mode = "unknown"
    return {
        "mode": mode,
        "live": mode == "live",
        "demo": mode == "demo",
        "green": green,
        "cyan": cyan,
        "accent": accent,
        "threshold": TOPBAR_ACCENT_MIN,
        "ok": mode in ("live", "demo"),
    }


def is_about_geometry(features: dict[str, Any]) -> bool:
    accent = int(features.get("topbar_accent") or (
        int(features.get("cyan_topbar") or 0) + int(features.get("topbar_green") or 0)
    ))
    if accent < TOPBAR_ACCENT_MIN:
        return False
    nb = float(features.get("nonblack_ratio") or 0.0)
    if not (ABOUT_NB_MIN <= nb <= ABOUT_NB_MAX):
        return False
    if float(features.get("ring_ratio") or 0.0) >= ABOUT_RING_MAX:
        return False
    if float(features.get("tabstrip_ratio") or 0.0) >= ABOUT_TABSTRIP_MAX:
        return False
    title = features.get("title") or {}
    if not (ABOUT_TITLE_INK_MIN <= int(title.get("ink") or 0) <= ABOUT_TITLE_INK_MAX):
        return False
    if int(title.get("bh") or 0) < ABOUT_TITLE_BH_MIN or int(title.get("bw") or 0) < ABOUT_TITLE_BW_MIN:
        return False
    green_content = int(features.get("green_content") or 0)
    if not (ABOUT_GREEN_MIN <= green_content <= ABOUT_GREEN_MAX):
        return False
    clusters = features.get("bar_clusters") or []
    if len(clusters) != 2:
        return False
    c0, c1 = clusters[0], clusters[1]
    if int(c0.get("y0", 999)) > 125 or int(c0.get("green") or 0) < 60:
        return False
    if int(c1.get("y1", 0)) < 300:
        return False
    if features.get("selected_row") != 0:
        return False
    pc = features.get("page_count") or {}
    if int(pc.get("ink") or 0) > ABOUT_PC_INK_MAX or int(pc.get("bh") or 0) > ABOUT_PC_BH_MAX:
        return False
    return True


def about_probe(
    features: dict[str, Any], *, expect_lang: str | None = None,
    expect_topbar: str | None = None,
) -> dict[str, Any]:
    """Dedicated ABOUT verification (title ink, 2-card geometry, ratio, topbar)."""
    top = topbar_probe(features)
    title = features.get("title") or {}
    clusters = features.get("bar_clusters") or []
    pc = features.get("page_count") or {}
    nb = float(features.get("nonblack_ratio") or 0.0)
    green_content = int(features.get("green_content") or 0)
    checks: dict[str, bool] = {
        "topbar_accent": int(top["accent"]) >= TOPBAR_ACCENT_MIN,
        "topbar_known": top["ok"],
        "nonblack_ratio_range": ABOUT_NB_MIN <= nb <= ABOUT_NB_MAX,
        "title_ink_range": ABOUT_TITLE_INK_MIN <= int(title.get("ink") or 0) <= ABOUT_TITLE_INK_MAX,
        "title_bbox": int(title.get("bh") or 0) >= ABOUT_TITLE_BH_MIN
        and int(title.get("bw") or 0) >= ABOUT_TITLE_BW_MIN,
        "content_green_accent": ABOUT_GREEN_MIN <= green_content <= ABOUT_GREEN_MAX,
        "two_card_clusters": len(clusters) == 2
        and len(clusters) == 2
        and int(clusters[0].get("y0", 999)) <= 125
        and int(clusters[0].get("green") or 0) >= 60
        and int(clusters[1].get("y1", 0)) >= 300,
        "selected_row_0": features.get("selected_row") == 0,
        "no_dial_ring": float(features.get("ring_ratio") or 0.0) < ABOUT_RING_MAX,
        "not_detail_tabstrip": float(features.get("tabstrip_ratio") or 0.0) < ABOUT_TABSTRIP_MAX,
        "version_tag_box": int(pc.get("ink") or 0) <= ABOUT_PC_INK_MAX
        and int(pc.get("bh") or 0) <= ABOUT_PC_BH_MAX,
    }
    lang_probe = q5.language_from_hint(features)
    if expect_lang is not None:
        checks["language_matches"] = lang_probe.get("lang") == expect_lang
    if expect_topbar is not None:
        checks[f"topbar_{expect_topbar}"] = top["mode"] == expect_topbar
    errors = [name for name, ok in checks.items() if not ok]
    return {
        "ok": not errors,
        "checks": checks,
        "errors": errors,
        "lang": lang_probe.get("lang"),
        "lang_probe": lang_probe,
        "topbar": top,
        "metrics": {
            "nonblack_ratio": nb,
            "title_ink": int(title.get("ink") or 0),
            "title_bbox": [title.get("bw"), title.get("bh")],
            "green_content": green_content,
            "green_pixels": int(features.get("green_pixels") or 0),
            "topbar_green": top["green"],
            "topbar_cyan": top["cyan"],
            "n_clusters": len(clusters),
            "clusters": [
                {"y0": c.get("y0"), "y1": c.get("y1"), "green": c.get("green")}
                for c in clusters
            ],
            "page_count_ink": int(pc.get("ink") or 0),
            "page_count_bbox": [pc.get("bw"), pc.get("bh")],
            "ring_ratio": float(features.get("ring_ratio") or 0.0),
            "tabstrip_ratio": float(features.get("tabstrip_ratio") or 0.0),
        },
    }


def classify_screen_v06(features: dict[str, Any]) -> str:
    """LIVE/DEMO aware screen classifier (topbar accent cyan OR green)."""
    if not features.get("valid_square_480"):
        return "invalid"
    ratio = float(features.get("nonblack_ratio") or 0.0)
    lum = float(features.get("mean_luminance") or 0.0)
    if ratio < 0.004:
        return "sleep"
    if ratio < 0.09 and lum < 35.0:
        return "aod"
    if ratio < 0.06:
        return "dark_other"
    accent = int(features.get("topbar_accent") or (
        int(features.get("cyan_topbar") or 0) + int(features.get("topbar_green") or 0)
    ))
    if accent >= TOPBAR_ACCENT_MIN:
        if float(features.get("tabstrip_ratio") or 0.0) >= 0.55:
            return "detail"
        if is_about_geometry(features):
            return "about"
        clusters = features.get("bar_clusters") or []
        if len(clusters) == 6 and features.get("selected_row") is not None:
            return "hub"
        if (
            2 <= len(clusters) <= 4
            and q5._page_count_like(features.get("page_count") or {})
            and features.get("selected_row") is not None
        ):
            return "subpage"
        if float(features.get("ring_ratio") or 0.0) >= 0.55 and ratio < 0.32:
            return "main"
        if ratio < 0.30 and float(features.get("ring_ratio") or 0.0) >= 0.45:
            return "main"
        if int((features.get("title") or {}).get("ink") or 0) >= 60:
            return "about"
        return "unknown_ui"
    return "dark_other"


def observe_kind_v06(features: dict[str, Any], base: dict[str, Any] | None = None) -> str:
    screen = classify_screen_v06(features)
    if screen in ("main", "detail", "hub", "subpage", "about", "sleep", "aod"):
        return screen
    if screen == "dark_other":
        if base is not None:
            cls = q4.classify_power_screen(features, base)
            if cls != "active":
                return cls
        if (
            0.06 <= float(features.get("nonblack_ratio") or 0.0) < 0.32
            and float(features.get("mean_luminance") or 0.0) < 8.0
        ):
            return "dim_guess"
        return "dark"
    return screen


def build_observation_v06(
    features: dict[str, Any], base: dict[str, Any] | None = None,
) -> dict[str, Any]:
    screen = classify_screen_v06(features)
    kind = observe_kind_v06(features, base)
    phase = q5.classify_phase(features) if screen == "main" else None
    tab_idx = q5.detect_detail_tab(features) if screen == "detail" else None
    lang_probe = q5.detect_language(features, screen)
    top = topbar_probe(features)
    return {
        "screen": screen,
        "kind": kind,
        "phase": phase,
        "detail_tab": tab_idx,
        "detail_tab_name": TABS[tab_idx] if tab_idx is not None else None,
        "selected_row": features.get("selected_row"),
        "n_rows": len(features.get("bar_clusters") or []),
        "lang": lang_probe["lang"],
        "lang_probe": lang_probe,
        "topbar": top,
        "topbar_mode": top["mode"],
        "live": top["mode"] == "live",
        "features": features,
    }


def feature_summary_v06(probe: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "tag", "width", "height", "nonblack_ratio", "mean_luminance",
        "green_pixels", "yellow_pixels", "orange_pixels", "red_pixels",
        "cyan_topbar", "topbar_mode", "topbar_green", "topbar_cyan",
        "topbar_accent", "green_content", "live", "battery_indicator_ink",
        "ring_ratio", "ring_strong_ratio", "tabstrip_ratio", "tab_green",
        "selected_row", "screen", "kind", "phase", "detail_tab",
        "detail_tab_name", "lang", "lang_method", "n_bar_clusters",
        "page_count_ink", "title_ink", "hint_kind", "hint_ink", "hint_bw",
        "hint_bh", "hint_ratio", "main_label_ratio", "sha256",
    )
    return {k: probe.get(k) for k in keys if k in probe}


def ring_sweep_probe(rgb: bytes, width: int = 480, height: int = 480) -> dict[str, Any]:
    """Estimate dial arc sweep percent from ring pixels (calibrated on v0.5).

    v0.5/v0.6 geometry: center (239.5, 212), radius 146, width 16, ring starts
    at 120 deg and sweeps clockwise over 300 deg.  Returns ~53.3 for 52%,
    ~60.3 for 59%, ~65.3 for 64% (cap disc adds ~1.3 deg).
    """
    if width != 480 or height != 480:
        return {"ok": False, "reason": f"unexpected size {width}x{height}"}
    cx = (width - 1) / 2.0
    cy = 212.0
    present: list[int] = []
    for deg in range(0, 360):
        a = math.radians(deg)
        cnt = 0
        for rad in range(136, 156, 2):
            x = int(round(cx + rad * math.cos(a)))
            y = int(round(cy + rad * math.sin(a)))
            if not (0 <= x < width and 0 <= y < height):
                continue
            o = (y * width + x) * 3
            r, g, b = rgb[o], rgb[o + 1], rgb[o + 2]
            mx = max(r, g, b)
            mn = min(r, g, b)
            if mx > 90 and not (abs(r - g) < 25 and abs(g - b) < 25 and mx < 130):
                cnt += 1
        if cnt >= 4:
            present.append(deg)
    sweep_coords = sorted(t for t in ((d - 120) % 360 for d in present) if t <= 302)
    degrees = len(sweep_coords)
    pct = round(degrees / 3.0, 1)  # 300 degrees == 100 %
    gaps = 0
    if sweep_coords:
        if sweep_coords[0] > 4:
            gaps += 1
        for a, b in zip(sweep_coords, sweep_coords[1:]):
            if b - a > 6:
                gaps += 1
    return {
        "ok": bool(sweep_coords),
        "sweep_degrees": degrees,
        "sweep_pct": pct,
        "max_coord": sweep_coords[-1] if sweep_coords else None,
        "gaps": gaps,
    }


def provider_label_probe(rgb: bytes, width: int = 480, height: int = 480) -> dict[str, Any]:
    """Ink bbox/width of the centered provider row y=100..126 (ring excluded)."""
    if width != 480 or height != 480:
        return {"ok": False, "reason": f"unexpected size {width}x{height}"}
    x0, x1, y0, y1 = 160, 320, 100, 126
    ink = 0
    minx, maxx, miny, maxy = width, -1, height, -1
    for y in range(y0, y1):
        row = y * width
        for x in range(x0, x1):
            o = (row + x) * 3
            if max(rgb[o], rgb[o + 1], rgb[o + 2]) > 90:
                ink += 1
                if x < minx:
                    minx = x
                if x > maxx:
                    maxx = x
                if y < miny:
                    miny = y
                if y > maxy:
                    maxy = y
    if ink == 0:
        return {"ok": False, "ink": 0, "bw": 0, "bh": 0, "reason": "no provider ink"}
    return {
        "ok": True,
        "ink": ink,
        "bw": maxx - minx + 1,
        "bh": maxy - miny + 1,
        "x0": minx,
        "x1": maxx,
        "y0": miny,
        "y1": maxy,
    }


def region_diff_metrics(rgb_a: bytes, rgb_b: bytes) -> dict[str, Any]:
    if len(rgb_a) != len(rgb_b) or len(rgb_a) != 480 * 480 * 3:
        return {"ok": False, "reason": "rgb size mismatch"}
    boxes = {
        "topbar": (TOPBAR_X0, TOPBAR_X1, TOPBAR_Y0, TOPBAR_Y1),
        "provider": (160, 320, 100, 126),
        "week": (28, 452, 382, 426),
        "reset": (28, 452, 340, 382),
        "content": (0, 480, 65, 480),
    }
    out: dict[str, Any] = {"ok": True, "regions": {}}
    for name, box in boxes.items():
        changed = q5.region_changed_pixels(rgb_a, rgb_b, 480, *box, thr=8)
        total = max(1, (min(480, box[3]) - max(0, box[2])) * (min(480, box[1]) - max(0, box[0])))
        out["regions"][name] = {
            "changed_pixels": changed,
            "total_pixels": total,
            "changed_ratio": round(changed / total, 6),
        }
    whole = q3.compare_rgb(480, 480, rgb_a, rgb_b)
    out["whole_changed_pixels"] = whole.get("changed_pixels")
    out["whole_changed_pixel_ratio"] = whole.get("changed_pixel_ratio")
    return out


def _evaluation_result(checks: dict[str, bool], metrics: dict[str, Any], extra_errors: list[str] | None = None) -> dict[str, Any]:
    errors = [name for name, ok in checks.items() if not ok]
    if extra_errors:
        errors.extend(extra_errors)
    return {"ok": not errors, "checks": checks, "errors": errors, "metrics": metrics}


def evaluate_live_codex(
    rgb: bytes, features: dict[str, Any], *,
    baseline_normal_rgb: bytes | None = None,
    baseline_normal_features: dict[str, Any] | None = None,
    demo_pace_rgb: bytes | None = None,
) -> dict[str, Any]:
    """Pixel decision logic for live_codex.png (CODEX / PACE / 52% / LIVE)."""
    top = topbar_probe(features)
    screen = classify_screen_v06(features)
    phase_class = q5.classify_phase(features)
    ring = ring_sweep_probe(rgb)
    provider = provider_label_probe(rgb)
    yellow = int(features.get("yellow_pixels") or 0)
    orange = int(features.get("orange_pixels") or 0)
    red = int(features.get("red_pixels") or 0)
    green_content = int(features.get("green_content") or 0)
    checks: dict[str, bool] = {
        "screen_main": screen == "main",
        "topbar_live": top["mode"] == "live"
        and top["green"] >= TOPBAR_ACCENT_MIN
        and top["green"] >= TOPBAR_DOMINANCE * max(top["cyan"], 1),
        "topbar_not_cyan": top["cyan"] <= 40,
        "phase_pace": (
            phase_class == "pace"
            and LIVE_YELLOW_MIN <= yellow <= LIVE_YELLOW_MAX
            and orange < 500
            and red < 500
            and 40 <= green_content <= LIVE_GREEN_CONTENT_MAX
        ),
        "dial_ring": float(features.get("ring_ratio") or 0.0) >= 0.80,
        "ring_sweep_52pct": bool(ring.get("ok"))
        and LIVE_RING_SWEEP_MIN <= float(ring.get("sweep_pct") or -1) <= LIVE_RING_SWEEP_MAX,
        "provider_codex": bool(provider.get("ok"))
        and provider.get("ink", 0) >= 80
        and 40 <= int(provider.get("bw") or 0) <= LIVE_PROVIDER_BW_MAX,
    }
    diffs: dict[str, Any] = {}
    if baseline_normal_rgb is not None:
        diff_n = region_diff_metrics(baseline_normal_rgb, rgb)
        diffs["vs_demo_normal"] = diff_n
        content = diff_n["regions"]["content"]
        checks["differs_from_demo_normal"] = (
            diff_n.get("ok") is True
            and content["changed_pixels"] >= LIVE_DIFF_VS_NORMAL_MIN_PIXELS
            and content["changed_ratio"] >= LIVE_DIFF_VS_NORMAL_MIN_RATIO
            and diff_n["regions"]["topbar"]["changed_pixels"] >= 40
        )
    else:
        checks["differs_from_demo_normal"] = False
        diffs["vs_demo_normal"] = {"ok": False, "reason": "baseline_normal_missing"}
    if demo_pace_rgb is not None:
        diff_p = region_diff_metrics(demo_pace_rgb, rgb)
        diffs["vs_demo_pace"] = diff_p
        if diff_p.get("ok"):
            checks["differs_from_demo_pace_provider"] = (
                diff_p["regions"]["provider"]["changed_pixels"] >= LIVE_PROVIDER_DIFF_MIN
            )
            checks["differs_from_demo_pace_week"] = (
                diff_p["regions"]["week"]["changed_pixels"] >= LIVE_WEEK_DIFF_MIN
            )
            checks["differs_from_demo_pace_content"] = (
                diff_p["regions"]["content"]["changed_pixels"] >= LIVE_DIFF_VS_DEMO_PACE_MIN_PIXELS
            )
        else:
            checks["differs_from_demo_pace_provider"] = False
            checks["differs_from_demo_pace_week"] = False
            checks["differs_from_demo_pace_content"] = False
    else:
        diffs["vs_demo_pace"] = {"ok": False, "reason": "demo_pace_missing"}
        checks["differs_from_demo_pace_provider"] = False
        checks["differs_from_demo_pace_week"] = False
        checks["differs_from_demo_pace_content"] = False
    if baseline_normal_rgb is not None:
        base_provider = provider_label_probe(baseline_normal_rgb)
        checks["provider_shorter_than_claude_code"] = (
            bool(base_provider.get("ok"))
            and int(provider.get("bw") or 0) <= int(base_provider.get("bw") or 0) - 15
        )
    else:
        base_provider = None
        checks["provider_shorter_than_claude_code"] = False
    metrics = {
        "screen": screen,
        "phase_class": phase_class,
        "topbar": top,
        "green_content": green_content,
        "yellow_pixels": yellow,
        "orange_pixels": orange,
        "red_pixels": red,
        "ring_sweep": ring,
        "provider_label": provider,
        "baseline_provider_label": base_provider,
        "diffs": diffs,
    }
    return _evaluation_result(checks, metrics)


def evaluate_live_heartbeat(
    rgb: bytes, features: dict[str, Any], *,
    live_codex_rgb: bytes | None = None,
) -> dict[str, Any]:
    top = topbar_probe(features)
    screen = classify_screen_v06(features)
    ring = ring_sweep_probe(rgb)
    provider = provider_label_probe(rgb)
    yellow = int(features.get("yellow_pixels") or 0)
    checks: dict[str, bool] = {
        "screen_main": screen == "main",
        "topbar_live": top["mode"] == "live" and top["cyan"] <= 40,
        "phase_pace": q5.classify_phase(features) == "pace"
        and LIVE_YELLOW_MIN <= yellow <= LIVE_YELLOW_MAX,
        "ring_sweep_52pct": bool(ring.get("ok"))
        and LIVE_RING_SWEEP_MIN <= float(ring.get("sweep_pct") or -1) <= LIVE_RING_SWEEP_MAX,
        "provider_codex": bool(provider.get("ok"))
        and 40 <= int(provider.get("bw") or 0) <= LIVE_PROVIDER_BW_MAX,
    }
    diffs: dict[str, Any] = {}
    if live_codex_rgb is not None:
        diff = region_diff_metrics(live_codex_rgb, rgb)
        diffs["vs_live_codex"] = diff
        checks["still_same_live_view"] = (
            diff.get("ok") is True
            and diff["regions"]["content"]["changed_ratio"] <= 0.05
            and diff["regions"]["topbar"]["changed_pixels"] <= 80
        )
    else:
        checks["still_same_live_view"] = False
        diffs["vs_live_codex"] = {"ok": False, "reason": "live_codex_missing"}
    metrics = {
        "screen": screen,
        "topbar": top,
        "yellow_pixels": yellow,
        "ring_sweep": ring,
        "provider_label": provider,
        "diffs": diffs,
    }
    return _evaluation_result(checks, metrics)


def evaluate_live_expiry(
    rgb: bytes, features: dict[str, Any], *,
    live_rgb: bytes | None = None,
    baseline_normal_rgb: bytes | None = None,
) -> dict[str, Any]:
    top = topbar_probe(features)
    screen = classify_screen_v06(features)
    phase_class = q5.classify_phase(features)
    ring = ring_sweep_probe(rgb)
    provider = provider_label_probe(rgb)
    green_content = int(features.get("green_content") or 0)
    yellow = int(features.get("yellow_pixels") or 0)
    checks: dict[str, bool] = {
        "screen_main": screen == "main",
        "topbar_demo_cyan": top["mode"] == "demo"
        and top["cyan"] >= TOPBAR_ACCENT_MIN
        and top["green"] <= 30,
        "phase_normal_demo": phase_class == "normal"
        and green_content >= 800
        and yellow < 600,
        "ring_sweep_64pct": bool(ring.get("ok"))
        and DEMO_NORMAL_SWEEP_MIN <= float(ring.get("sweep_pct") or -1) <= DEMO_NORMAL_SWEEP_MAX,
        "provider_claude_code": bool(provider.get("ok"))
        and int(provider.get("bw") or 0) >= DEMO_PROVIDER_BW_MIN,
    }
    diffs: dict[str, Any] = {}
    if live_rgb is not None:
        diff_l = region_diff_metrics(live_rgb, rgb)
        diffs["vs_live_codex"] = diff_l
        checks["differs_from_live_codex"] = (
            diff_l.get("ok") is True
            and diff_l["regions"]["content"]["changed_pixels"] >= LIVE_DIFF_VS_NORMAL_MIN_PIXELS
            and diff_l["regions"]["content"]["changed_ratio"] >= LIVE_DIFF_VS_NORMAL_MIN_RATIO
            and diff_l["regions"]["topbar"]["changed_pixels"] >= 40
        )
    else:
        diffs["vs_live_codex"] = {"ok": False, "reason": "live_rgb_missing"}
        checks["differs_from_live_codex"] = False
    if baseline_normal_rgb is not None:
        diff_n = region_diff_metrics(baseline_normal_rgb, rgb)
        diffs["vs_demo_normal_baseline"] = diff_n
        checks["matches_demo_normal_baseline"] = (
            diff_n.get("ok") is True
            and diff_n["regions"]["content"]["changed_ratio"] <= EXPIRY_CONTENT_DIFF_MAX_RATIO
        )
    else:
        diffs["vs_demo_normal_baseline"] = {"ok": False, "reason": "baseline_missing"}
        checks["matches_demo_normal_baseline"] = False
    metrics = {
        "screen": screen,
        "phase_class": phase_class,
        "topbar": top,
        "green_content": green_content,
        "yellow_pixels": yellow,
        "ring_sweep": ring,
        "provider_label": provider,
        "diffs": diffs,
    }
    return _evaluation_result(checks, metrics)


# ---------------------------------------------------------------------------
# D4 push_device integration (called through subprocess; missing/failure -> FAIL)
# ---------------------------------------------------------------------------


def parse_push_options(help_text: str) -> list[str]:
    """Extract long option names from ``push_device --help`` text."""
    return sorted(set(re.findall(r"--[A-Za-z0-9][A-Za-z0-9-]*", help_text or "")))


def build_push_command(
    python_exe: str, options: list[str], *,
    source: str = "codex", mode: str = "once", count: int = 1,
    interval: float = 1.0, workspace: Path | None = None,
    rel_project: str | None = None, device_id: str | None = None,
    file: Path | None = None, json_output: bool = True,
) -> list[str]:
    """Build a D4 push_device command using only options reported by --help."""
    opt = set(options or [])
    cmd = [python_exe, "-X", "utf8", "-m", "av_bridge.push_device", "--source", source]
    if mode == "repeat":
        cmd += ["--repeat", str(int(count))]
        if "--interval" in opt:
            cmd += ["--interval", str(interval)]
    else:
        cmd.append("--once")
    if json_output and "--json" in opt:
        cmd.append("--json")
    if workspace is not None and "--workspace" in opt:
        cmd += ["--workspace", str(workspace)]
    if rel_project and "--project" in opt:
        cmd += ["--project", rel_project]
    if device_id and "--device-id" in opt:
        cmd += ["--device-id", device_id]
    if file is not None and "--file" in opt:
        cmd += ["--file", str(file)]
    return cmd


class PushDeviceRunner:
    """Subprocess wrapper around D4 ``bridge/av_bridge/push_device.py``."""

    def __init__(
        self, *, python_exe: str, workspace: Path, rel_project: str,
        env: dict[str, str], logger: q3.Logger, device_id: str | None = None,
        script: Path | None = None, bridge_dir: Path | None = None,
    ) -> None:
        self.python_exe = python_exe
        self.workspace = workspace
        self.rel_project = rel_project
        self.env = env
        self.logger = logger
        self.device_id = device_id
        self.script = Path(script) if script is not None else DEFAULT_PUSH_SCRIPT
        self.bridge_dir = Path(bridge_dir) if bridge_dir is not None else BRIDGE_DIR
        self._options: list[str] | None = None
        self._help_text: str = ""
        self._help_error: str | None = None

    def available(self) -> bool:
        return self.script.is_file()

    def discover_options(self, timeout: float = 20.0) -> list[str]:
        if self._options is not None:
            return self._options
        if not self.available():
            self._options = []
            self._help_error = f"push_device.py missing: {self.script}"
            return self._options
        cmd = [self.python_exe, "-X", "utf8", "-m", "av_bridge.push_device", "--help"]
        try:
            proc = subprocess.run(
                cmd, cwd=str(self.bridge_dir), env=self.env, capture_output=True,
                text=True, encoding="utf-8", errors="replace", timeout=timeout,
            )
            text = (proc.stdout or "") + "\n" + (proc.stderr or "")
            self._help_text = q3.excerpt(text, 4000)
            self._options = parse_push_options(text)
            if proc.returncode != 0 and not self._options:
                self._help_error = f"--help exit={proc.returncode}: {q3.excerpt(text, 300)}"
        except (OSError, subprocess.TimeoutExpired) as error:
            self._options = []
            self._help_error = f"push_device --help failed: {error}"
        return self._options

    def _run(self, cmd: list[str], timeout: float) -> dict[str, Any]:
        started = time.monotonic()
        try:
            proc = subprocess.run(
                cmd, cwd=str(self.bridge_dir), env=self.env, capture_output=True,
                text=True, encoding="utf-8", errors="replace", timeout=timeout,
            )
            rc, stdout, stderr = proc.returncode, proc.stdout or "", proc.stderr or ""
        except subprocess.TimeoutExpired as error:
            stdout = error.stdout if isinstance(error.stdout, str) else (error.stdout or b"").decode("utf-8", "replace")
            stderr = error.stderr if isinstance(error.stderr, str) else (error.stderr or b"").decode("utf-8", "replace")
            rc = -1
            stderr += f"\n[timeout after {timeout}s]"
        except OSError as error:
            rc, stdout, stderr = -1, "", f"failed to start: {error}"
        elapsed = round(time.monotonic() - started, 2)
        parsed = q3.parse_json_output(stdout)
        return {
            "ok": rc == 0,
            "exit_code": rc,
            "elapsed_seconds": elapsed,
            "command": cmd,
            "stdout_tail": q3.excerpt(stdout, 600),
            "stderr_tail": q3.excerpt(stderr, 600),
            "parsed": parsed if isinstance(parsed, dict) else None,
        }

    def push_once(
        self, source: str = "codex", *, file: Path | None = None,
        file_supported: bool = True, timeout: float = 45.0,
    ) -> dict[str, Any]:
        if not self.available():
            return {
                "ok": False, "method": "once", "source": source,
                "error": f"push_device_missing ({self.script})",
                "command": None, "exit_code": None, "elapsed_seconds": 0.0,
                "stdout_tail": "", "stderr_tail": "", "parsed": None,
            }
        opts = self.discover_options()
        cmd = build_push_command(
            self.python_exe, opts, source=source, mode="once",
            workspace=self.workspace, rel_project=self.rel_project,
            device_id=self.device_id, file=file if file_supported else None,
            json_output=True,
        )
        rec = self._run(cmd, timeout)
        rec.update({"method": "once", "source": source, "supported_options": opts})
        self.logger.info(
            f"push_device once source={source}: ok={rec['ok']} rc={rec['exit_code']} "
            f"elapsed={rec['elapsed_seconds']}s"
            + (f" stderr={rec['stderr_tail'][:160]}" if not rec["ok"] else "")
        )
        return rec

    def heartbeat(
        self, source: str = "codex", *, count: int = 3, interval: float = 1.0,
        timeout: float = 60.0, file: Path | None = None,
    ) -> dict[str, Any]:
        """Send heartbeats via --repeat when supported, else repeated --once."""
        count = max(1, int(count))
        interval = max(0.0, float(interval))
        if not self.available():
            return {
                "ok": False, "method": "unavailable", "source": source,
                "error": f"push_device_missing ({self.script})", "attempts": [],
                "supported_options": [],
            }
        opts = self.discover_options()
        attempts: list[dict[str, Any]] = []
        if "--repeat" in set(opts):
            cmd = build_push_command(
                self.python_exe, opts, source=source, mode="repeat",
                count=count, interval=interval, workspace=self.workspace,
                rel_project=self.rel_project, device_id=self.device_id,
                file=file, json_output=True,
            )
            rec = self._run(cmd, timeout)
            rec.update({"method": "repeat", "source": source, "count": count})
            attempts.append(rec)
            self.logger.info(
                f"push_device heartbeat repeat={count} interval={interval}: "
                f"ok={rec['ok']} rc={rec['exit_code']} elapsed={rec['elapsed_seconds']}s"
            )
            if rec["ok"]:
                return {
                    "ok": True, "method": "repeat", "source": source,
                    "count": count, "interval": interval, "attempts": attempts,
                    "supported_options": opts,
                }
        # Fallback: call --once count times, sleeping interval between calls.
        loop_attempts: list[dict[str, Any]] = []
        for i in range(count):
            rec = self.push_once(source, file=file, timeout=45.0)
            loop_attempts.append(rec)
            if not rec["ok"]:
                break
            if i < count - 1 and interval > 0:
                time.sleep(interval)
        ok = len(loop_attempts) == count and all(r["ok"] for r in loop_attempts)
        attempts.extend(loop_attempts)
        return {
            "ok": ok, "method": "once_loop", "source": source,
            "count": count, "interval": interval, "attempts": attempts,
            "supported_options": opts,
        }


_SAMPLE_SNAPSHOT_FOR_SOURCE = {
    "claude": "snapshot_claude_normal.json",
    "codex": "snapshot_codex_pace.json",
    "opencode": "snapshot_opencode_normal.json",
}


def write_bumped_snapshot_file(
    source: str, sequence: int, *, directory: Path | None = None,
) -> Path | None:
    """Copy the snapshot used for ``source`` into a temp file with new sequence.

    The device rejects duplicate/older packet sequences.  D4's ``--source``
    path derives the sequence from the snapshot file, so a second QA run
    without a device restart would replay the same sequence (102).  This
    helper only changes the transport ``sequence`` field in an OS temp copy
    (all payload values stay identical) and returns its path for ``--file``.
    Returns None if neither snapshot path is readable.
    """
    candidates = [
        BRIDGE_DIR / "out" / f"snapshot_{source}.json",
        TOKEN_DIAL_ROOT / "mock" / _SAMPLE_SNAPSHOT_FOR_SOURCE.get(source, ""),
    ]
    src_path = next((p for p in candidates if p.is_file()), None)
    if src_path is None:
        return None
    try:
        data = json.loads(src_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    data["sequence"] = int(sequence)
    if directory is not None:
        target_dir = Path(directory)
    else:
        preferred = Path(r"C:\Windows\Temp\opencode")
        target_dir = preferred if preferred.is_dir() else Path(tempfile.gettempdir())
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(
            prefix=f"token_dial_qa_v06_{source}_", suffix=".snapshot.json", dir=str(target_dir)
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        return Path(name)
    except OSError:
        return None


# ---------------------------------------------------------------------------
# Device flow (extends qa_v05 probe-verified flow with LIVE/DEMO awareness)
# ---------------------------------------------------------------------------


class V06DeviceFlow(q5.V05DeviceFlow):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.live_last_push_monotonic: float | None = None
        self.push_runner: PushDeviceRunner | None = None

    def probe(
        self, tag: str, *, base: dict[str, Any] | None = None,
        with_safety: bool = False,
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
        features = extract_features_v06(rgb, w, h, with_safety=with_safety)
        obs = build_observation_v06(features, base)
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
            "topbar_green": features["topbar_green"],
            "topbar_cyan": features["topbar_cyan"],
            "topbar_accent": features["topbar_accent"],
            "topbar_mode": features["topbar_mode"],
            "green_content": features["green_content"],
            "live": features["topbar_mode"] == "live",
            "battery_indicator_ink": features["battery_indicator_ink"],
            "ring_ratio": features["ring_ratio"],
            "ring_strong_ratio": features["ring_strong_ratio"],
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
            f"topbar={features['topbar_mode']}(g={features['topbar_green']},c={features['topbar_cyan']}) "
            f"nb={features['nonblack_ratio']:.4f} lum={features['mean_luminance']:.2f} "
            f"green={features['green_pixels']} yellow={features['yellow_pixels']} "
            f"hint={features['hint']['kind']}"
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
        phase: str = "v06",
    ) -> dict[str, Any]:
        entry = self.driver.capture(
            provider="token_dial",
            phase=phase,
            out_name=out_name,
            gestures=gestures or [],
            kind="v06",
        )
        self.result["screenshots"].append(entry)
        if self.current_step is not None:
            self.current_step.setdefault("screenshots", []).append(entry.get("file"))
        return entry

    def capture_observed(
        self, out_name: str, gestures: list[dict[str, Any]] | None = None,
        base: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        entry = self.capture(out_name, gestures, phase="v06")
        target = self.out / out_name
        w, h, rgb = q3.decode_png_rgb(target)
        features = extract_features_v06(rgb, w, h, with_safety=True)
        obs = build_observation_v06(features, base)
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
            "topbar_mode": obs["topbar_mode"],
            "live": obs["live"],
            "topbar_green": obs["topbar"]["green"],
            "topbar_cyan": obs["topbar"]["cyan"],
            "green_content": features["green_content"],
            "hint_kind": features["hint"]["kind"],
            "battery_indicator_ink": features["battery_indicator_ink"],
            "safety": features.get("safety"),
            "sha256": entry.get("sha256"),
        }
        self.result["capture_checks"][out_name] = summary
        self.logger.info(
            f"capture {out_name}: screen={obs['screen']} kind={obs['kind']} "
            f"lang={obs['lang']} phase={obs['phase']} tab={obs['detail_tab']} "
            f"sel_row={obs['selected_row']} topbar={obs['topbar_mode']} "
            f"safety={((features.get('safety') or {}).get('within'))}"
        )
        return entry, obs

    def wait_for_demo(
        self, reason: str, *, poll_timeout: float | None = None,
    ) -> dict[str, Any]:
        wait_sec = max(0.0, float(getattr(self.args, "live_expiry_wait", 16.5)))
        last = self.live_last_push_monotonic
        if last is not None:
            remaining = (last + wait_sec) - time.monotonic()
            if remaining > 0:
                self.logger.info(
                    f"{reason}: waiting {remaining:.1f}s for LIVE expiry "
                    f"(>{wait_sec:.1f}s since last push)"
                )
                time.sleep(remaining)
        if poll_timeout is not None:
            deadline = time.monotonic() + max(0.0, poll_timeout)
        elif last is None:
            deadline = time.monotonic() + max(6.0, wait_sec + 4.0)
        else:
            deadline = time.monotonic() + 6.0
        last_probe: dict[str, Any] | None = None
        while True:
            p = self.probe(self._tag("wait_demo"))
            last_probe = p
            if p["topbar_mode"] == "demo":
                self.logger.info(
                    f"{reason}: DEMO topbar confirmed (cyan={p['topbar_cyan']} green={p['topbar_green']})"
                )
                return p
            if time.monotonic() >= deadline:
                mode = last_probe.get("topbar_mode") if last_probe else None
                raise q3.DeviceFlowError(
                    f"{reason}: topbar did not return to DEMO (mode={mode} "
                    f"green={(last_probe or {}).get('topbar_green')} "
                    f"cyan={(last_probe or {}).get('topbar_cyan')})"
                )
            time.sleep(1.0)

    def ensure_demo_topbar(self, reason: str) -> dict[str, Any]:
        p = self.probe(self._tag("demo_check"))
        if p["topbar_mode"] == "demo":
            return p
        if p["topbar_mode"] == "live":
            self.logger.warn(f"{reason}: LIVE topbar active; waiting for expiry to DEMO")
            return self.wait_for_demo(reason)
        raise q3.DeviceFlowError(
            f"{reason}: topbar mode unknown (green={p['topbar_green']} cyan={p['topbar_cyan']})"
        )


# ---------------------------------------------------------------------------
# v0.6 device steps: start guard, ABOUT (fixed), LIVE, final
# ---------------------------------------------------------------------------


def step_start_align_v06(flow: V06DeviceFlow) -> dict[str, Any]:
    p = flow.probe(flow._tag("start_guard"))
    if p["topbar_mode"] == "live":
        flow.logger.warn("start alignment: device is LIVE; waiting for stale fallback to DEMO")
        flow.wait_for_demo("start alignment: LIVE -> DEMO")
    return q5.step_align_start(flow)


def step_main_baseline_v06(flow: V06DeviceFlow) -> dict[str, Any]:
    rec = flow.ensure_main("main baseline")
    p = rec["probe"]
    if q5.language_from_main(p["features"])["lang"] != "en":
        flow.ensure_language_en("main baseline: EN")
        rec = flow.ensure_main("main baseline: ensure MAIN")
        p = rec["probe"]
    if p["phase"] != "normal" or p["green_pixels"] < q5.NORMAL_GREEN_MIN:
        flow.ensure_phase_normal("main baseline: NORMAL")
        rec = flow.ensure_main("main baseline: ensure MAIN")
        p = rec["probe"]
    if p["topbar_mode"] == "live":
        p = flow.wait_for_demo("main baseline: DEMO")
        rec = flow.ensure_main("main baseline: ensure MAIN")
        p = rec["probe"]
    entry, obs = flow.capture_observed("main_normal_en.png")
    errors = q5._require_obs(obs, file="main_normal_en.png", screen="main", lang="en", phase="normal")
    if obs["topbar_mode"] != "demo":
        errors.append(f"main_normal_en.png topbar={obs['topbar_mode']} expected demo")
    info = {
        "file": "main_normal_en.png",
        "pre_probe": feature_summary_v06(p),
        "lang_probe": obs["lang_probe"],
        "topbar_mode": obs["topbar_mode"],
        "errors": errors,
    }
    flow.result["main_baseline"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def _require_rows(
    probe: dict[str, Any], rows: int, *, selected_row: int | None = None,
    reason: str = "",
) -> list[str]:
    errors: list[str] = []
    if probe["screen"] != "subpage":
        errors.append(
            f"{reason}: screen={probe['screen']} kind={probe['kind']} expected subpage"
        )
        return errors
    n = len(probe["features"]["bar_clusters"])
    if n != rows:
        errors.append(f"{reason}: subpage rows={n} expected {rows}")
    if selected_row is not None and probe["features"]["selected_row"] != selected_row:
        errors.append(
            f"{reason}: selected_row={probe['features']['selected_row']} expected {selected_row}"
        )
    return errors


def enter_system_row4_v06(flow: V06DeviceFlow, reason: str, max_attempts: int = 3) -> dict[str, Any]:
    """Enter HUB -> probe-verified SYSTEM row4 -> verify 4-row SYSTEM subpage.

    Every row selection is confirmed from the screenshot's signal-green
    selected-bar cluster; if the opened subpage is not SYSTEM (rows != 4) the
    flow long-presses back to HUB and re-aligns instead of trusting a tracker.
    """
    flow.ensure_main(reason)
    flow.gesture("swipe_down", f"{reason}: MAIN -> HUB")
    hp = flow.probe(flow._tag("about_hub_enter"))
    if hp["screen"] != "hub":
        raise q3.DeviceFlowError(
            f"{reason}: swipe_down did not reach HUB (screen={hp['screen']} kind={hp['kind']})"
        )
    attempts: list[dict[str, Any]] = []
    trail: list[dict[str, Any]] = []
    for attempt in range(1, max_attempts + 1):
        align_rec, _ = flow.align_hub_row(4, f"{reason}: HUB -> SYSTEM row4 (attempt {attempt})")
        hp_row = flow.probe(flow._tag("about_hub_row4"))
        clusters = hp_row["features"]["bar_clusters"]
        row4_checks = {
            "screen_hub": hp_row["screen"] == "hub",
            "six_rows": len(clusters) == 6,
            "selected_row_4": hp_row["features"]["selected_row"] == 4,
            "row4_geometry": len(clusters) == 6
            and 300 <= int((int(clusters[4]["y0"]) + int(clusters[4]["y1"])) / 2) <= 385,
            "row4_green_bar": len(clusters) == 6 and int(clusters[4].get("green") or 0) >= 30,
        }
        if not all(row4_checks.values()):
            attempts.append({"attempt": attempt, "stage": "hub_row4_probe", "checks": row4_checks})
            # Re-open HUB cleanly and retry alignment.
            if hp_row["screen"] == "hub":
                continue
            flow.ensure_main(f"{reason}: HUB probe lost")
            flow.gesture("swipe_down", f"{reason}: MAIN -> HUB retry")
            hp2 = flow.probe(flow._tag("about_hub_enter"))
            if hp2["screen"] != "hub":
                raise q3.DeviceFlowError(f"{reason}: could not re-enter HUB")
            continue
        trail.append({
            "attempt": attempt, "stage": "hub_row4", "probe": hp_row["tag"],
            "selected_row": hp_row["features"]["selected_row"],
            "row4_center_y": round(
                (int(clusters[4]["y0"]) + int(clusters[4]["y1"])) / 2.0, 1
            ),
            "align_swipes": align_rec.get("swipes"),
        })
        g = flow.gesture("tap", f"{reason}: tap HUB SYSTEM row4 (attempt {attempt})")
        sp = flow.probe(flow._tag("system_enter"))
        sp_errors = _require_rows(sp, 4, reason=f"{reason}: SYSTEM entry attempt {attempt}")
        if not sp_errors:
            rec = {
                "ok": True,
                "attempts": attempt,
                "hub_align": align_rec,
                "hub_row4_probe": feature_summary_v06(hp_row),
                "hub_row4_checks": row4_checks,
                "system_probe": feature_summary_v06(sp),
                "system_selected_row": sp["features"]["selected_row"],
                "gesture_seq": g.get("seq"),
                "trail": trail,
                "failed_attempts": attempts,
            }
            flow.result.setdefault("about_nav", []).append({
                "phase": "enter_system_row4", "reason": reason, **rec,
            })
            return {"rec": rec, "probe": sp, "tap": g}
        attempts.append({
            "attempt": attempt, "stage": "system_entry",
            "screen": sp["screen"], "kind": sp["kind"],
            "rows": len(sp["features"]["bar_clusters"]),
            "selected_row": sp["features"]["selected_row"],
            "errors": sp_errors,
        })
        flow.logger.warn(
            f"{reason}: attempt {attempt} opened screen={sp['screen']} rows="
            f"{len(sp['features']['bar_clusters'])} (expected SYSTEM 4 rows); recovering"
        )
        if sp["screen"] == "subpage":
            flow.raw_long_press(f"{reason}: wrong subpage rows={len(sp['features']['bar_clusters'])} -> HUB")
            bp = flow.probe(flow._tag("about_wrong_subpage_back"))
            if bp["screen"] != "hub":
                flow.ensure_main(f"{reason}: recover after wrong subpage")
                flow.gesture("swipe_down", f"{reason}: MAIN -> HUB (recover)")
                hp3 = flow.probe(flow._tag("about_hub_enter"))
                if hp3["screen"] != "hub":
                    raise q3.DeviceFlowError(f"{reason}: HUB not reachable after wrong subpage")
        elif sp["screen"] != "hub":
            flow.ensure_main(f"{reason}: recover non-HUB/non-subpage")
            flow.gesture("swipe_down", f"{reason}: MAIN -> HUB (recover)")
            hp3 = flow.probe(flow._tag("about_hub_enter"))
            if hp3["screen"] != "hub":
                raise q3.DeviceFlowError(f"{reason}: HUB not reachable after screen={sp['screen']}")
    flow.result.setdefault("about_nav", []).append({
        "phase": "enter_system_row4", "reason": reason, "ok": False, "failed_attempts": attempts,
    })
    raise q3.DeviceFlowError(
        f"{reason}: could not enter SYSTEM subpage with 4 rows after {max_attempts} attempts: {attempts}"
    )


def move_system_row_to_v06(
    flow: V06DeviceFlow, target: int, reason: str,
) -> dict[str, Any]:
    """Probe-move any SYSTEM sub_row to ``target`` using up/down swipes.

    From row0 targeting row3 (About), tries ``swipe_down`` first (wrap to row3
    in one gesture on the v0.5/v0.6 row order).  Otherwise calibrates the
    up/down direction from the observed selected-row change and verifies every
    step against the expected (cur +/- 1) mod 4 row.
    """
    p = flow.probe(flow._tag("about_subrow_probe"))
    errors = _require_rows(p, 4, reason=f"{reason}: initial")
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    cur = p["features"]["selected_row"]
    if cur is None:
        raise q3.DeviceFlowError(f"{reason}: selected_row probe unknown on SYSTEM")
    trail: list[dict[str, Any]] = [{"step": 0, "row": cur, "probe": p["tag"]}]
    step_dir: dict[str, int] = {}  # gesture name -> row delta (+1 or -1 mod 4)
    guard = 0
    while cur != target:
        guard += 1
        if guard > 6:
            raise q3.DeviceFlowError(f"{reason}: row move did not converge: {trail}")
        if not step_dir:
            gname = "swipe_down" if (cur == 0 and target == 3) else "swipe_up"
        else:
            up_step = step_dir.get("swipe_up")
            if up_step is None:
                up_step = -step_dir["swipe_down"]
            fwd = (target - cur) % 4
            back = (cur - target) % 4
            wanted = 1 if fwd <= back else -1
            gname = "swipe_up" if up_step == wanted else "swipe_down"
        flow.gesture(gname, f"{reason}: SYSTEM row {cur} -> target {target} ({gname})")
        p2 = flow.probe(flow._tag("about_subrow_probe"))
        errs = _require_rows(p2, 4, reason=f"{reason}: after {gname}")
        if errs:
            raise q3.DeviceFlowError("; ".join(errs))
        new = p2["features"]["selected_row"]
        if new is None:
            raise q3.DeviceFlowError(f"{reason}: selected_row lost after {gname}")
        moved = (new - cur) % 4
        if moved == 1:
            delta = 1
        elif moved == 3:
            delta = -1
        else:
            trail.append({"step": guard, "gesture": gname, "row": new, "probe": p2["tag"]})
            raise q3.DeviceFlowError(
                f"{reason}: {gname} did not move SYSTEM row {cur}->{new} (trail={trail})"
            )
        if gname in step_dir and step_dir[gname] != delta:
            raise q3.DeviceFlowError(
                f"{reason}: inconsistent {gname} direction ({step_dir[gname]} vs {delta})"
            )
        step_dir[gname] = delta
        expected = (cur + delta) % 4
        trail.append({
            "step": guard, "gesture": gname, "row": new, "expected": expected,
            "probe": p2["tag"],
        })
        if new != expected:
            raise q3.DeviceFlowError(f"{reason}: row {cur} --{gname}--> {new}, expected {expected}")
        cur = new
    if cur != target:
        raise q3.DeviceFlowError(f"{reason}: final row {cur} != {target}")
    rec = {
        "ok": True,
        "target": target,
        "gesture_delta": step_dir,
        "trail": trail,
        "probe": feature_summary_v06(p),
    }
    flow.result.setdefault("about_nav", []).append({"phase": "move_system_row", "reason": reason, **rec})
    return {"rec": rec, "probe": p}


def _about_eval_from_probe(
    probe: dict[str, Any], *, expect_lang: str, expect_topbar: str = "demo",
) -> dict[str, Any]:
    ev = about_probe(
        probe["features"], expect_lang=expect_lang, expect_topbar=expect_topbar
    )
    errors = list(ev["errors"])
    if probe["screen"] != "about":
        errors.append(f"screen={probe['screen']} expected about")
    if probe["kind"] != "about":
        errors.append(f"kind={probe['kind']} expected about")
    return {**ev, "ok": not errors, "errors": errors}


def step_about_en_v06(flow: V06DeviceFlow) -> dict[str, Any]:
    errors: list[str] = []
    flow.ensure_main("ABOUT EN: ensure MAIN")
    mp = flow.probe(flow._tag("about_en_main"))
    if q5.language_from_main(mp["features"])["lang"] != "en":
        flow.ensure_language_en("ABOUT EN: ensure EN")
    flow.ensure_demo_topbar("ABOUT EN: ensure DEMO topbar")
    enter = enter_system_row4_v06(flow, "ABOUT EN")
    sp_enter = enter["probe"]
    move = move_system_row_to_v06(flow, 3, "ABOUT EN")
    sp = flow.probe(flow._tag("about_pre"))
    errors += _require_rows(sp, 4, selected_row=3, reason="ABOUT EN pre-tap")
    hint_lang = q5.language_from_hint(sp["features"])
    if hint_lang["lang"] != "en":
        errors.append(f"ABOUT EN precondition SYSTEM language={hint_lang}")
    g = flow.gesture("tap", "SYSTEM row3 About -> ABOUT")
    ap = flow.probe(flow._tag("about"))
    ev_ap = _about_eval_from_probe(ap, expect_lang="en", expect_topbar="demo")
    errors += ev_ap["errors"]
    entry, obs = flow.capture_observed("about.png", [g])
    errors += q5._require_obs(obs, file="about.png", screen="about", lang="en")
    ev_cap = about_probe(
        obs["features"], expect_lang="en", expect_topbar="demo"
    )
    if not ev_cap["ok"]:
        errors += [f"about.png: {e}" for e in ev_cap["errors"]]
    # Horizontal swipe — both directions must be ignored and stay ABOUT.
    g_left = flow.gesture("swipe_left", "ABOUT horizontal swipe_left (must be ignored)")
    after_left = flow.probe(flow._tag("about_after_left"))
    ev_left = _about_eval_from_probe(after_left, expect_lang="en", expect_topbar="demo")
    if not ev_left["ok"]:
        errors += [f"after swipe_left: {e}" for e in ev_left["errors"]]
    g_right = flow.gesture("swipe_right", "ABOUT horizontal swipe_right (must be ignored)")
    after_right = flow.probe(flow._tag("about_after_right"))
    ev_right = _about_eval_from_probe(after_right, expect_lang="en", expect_topbar="demo")
    if not ev_right["ok"]:
        errors += [f"after swipe_right: {e}" for e in ev_right["errors"]]
    # Tap returns to SYSTEM row3.
    g_tap = flow.gesture("tap", "ABOUT tap -> SYSTEM row3")
    ret1 = flow.probe(flow._tag("about_back_tap"))
    errors += _require_rows(ret1, 4, selected_row=3, reason="ABOUT tap return")
    # Re-enter and return via long press.
    g_tap2 = flow.gesture("tap", "SYSTEM row3 About -> ABOUT (long-press return test)")
    ap2 = flow.probe(flow._tag("about_reenter"))
    ev2 = _about_eval_from_probe(ap2, expect_lang="en", expect_topbar="demo")
    if not ev2["ok"]:
        errors += [f"second ABOUT entry: {e}" for e in ev2["errors"]]
    lp = flow.raw_long_press("ABOUT long press -> SYSTEM row3")
    ret2 = flow.probe(flow._tag("about_back_long"))
    errors += _require_rows(ret2, 4, selected_row=3, reason="ABOUT long press return")
    diff_left = region_diff_metrics(obs["rgb"], after_left["rgb"])
    diff_right = region_diff_metrics(obs["rgb"], after_right["rgb"])
    info = {
        "file": "about.png",
        "enter_system": enter["rec"],
        "move_row3": move["rec"],
        "pre_system_probe": feature_summary_v06(sp),
        "about_probe": ev_ap,
        "capture_probe": ev_cap,
        "about_lang_probe": obs["lang_probe"],
        "swipe_left_still_about": ev_left["ok"],
        "swipe_right_still_about": ev_right["ok"],
        "swipe_left_diff": diff_left.get("regions", {}).get("content"),
        "swipe_right_diff": diff_right.get("regions", {}).get("content"),
        "tap_return_probe": feature_summary_v06(ret1),
        "tap_return_selected_row": ret1["features"]["selected_row"],
        "long_press_return_probe": feature_summary_v06(ret2),
        "long_press_return_selected_row": ret2["features"]["selected_row"],
        "long_press_down_op": lp.get("down_operation_id"),
        "gesture_seqs": {
            "enter": g.get("seq"), "swipe_left": g_left.get("seq"),
            "swipe_right": g_right.get("seq"), "tap_back": g_tap.get("seq"),
            "enter_again": g_tap2.get("seq"),
        },
        "errors": errors,
    }
    flow.result["about"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def step_about_zh_v06(flow: V06DeviceFlow) -> dict[str, Any]:
    errors: list[str] = []
    flow.ensure_main("ABOUT ZH: ensure MAIN")
    flow.ensure_demo_topbar("ABOUT ZH: ensure DEMO topbar")
    enter = enter_system_row4_v06(flow, "ABOUT ZH")
    move0 = move_system_row_to_v06(flow, 0, "ABOUT ZH: SYSTEM row0")
    sp0 = flow.probe(flow._tag("about_zh_row0"))
    errors += _require_rows(sp0, 4, selected_row=0, reason="ABOUT ZH SYSTEM row0")
    before = q5.system_row0_language(sp0["rgb"], sp0["width"], sp0["height"], sp0["features"])
    if before["lang"] == "en":
        flow.gesture("tap", "ABOUT ZH: SYSTEM row0 EN -> ZH")
        sp0b = flow.probe(flow._tag("about_zh_row0"))
        after = q5.system_row0_language(sp0b["rgb"], sp0b["width"], sp0b["height"], sp0b["features"])
        if after["lang"] != "zh":
            raise q3.DeviceFlowError(f"ABOUT ZH: SYSTEM row0 not ZH after toggle: {after}")
    elif before["lang"] == "zh":
        after = before
    else:
        raise q3.DeviceFlowError(f"ABOUT ZH: SYSTEM row0 language probe unknown: {before}")
    move3 = move_system_row_to_v06(flow, 3, "ABOUT ZH: SYSTEM row3")
    sp3 = flow.probe(flow._tag("about_zh_pre"))
    errors += _require_rows(sp3, 4, selected_row=3, reason="ABOUT ZH pre-tap")
    g = flow.gesture("tap", "SYSTEM row3 About -> ABOUT (ZH)")
    ap = flow.probe(flow._tag("about_zh"))
    ev_ap = _about_eval_from_probe(ap, expect_lang="zh", expect_topbar="demo")
    errors += ev_ap["errors"]
    entry, obs = flow.capture_observed("about_zh.png", [g])
    errors += q5._require_obs(obs, file="about_zh.png", screen="about", lang="zh")
    ev_cap = about_probe(obs["features"], expect_lang="zh", expect_topbar="demo")
    if not ev_cap["ok"]:
        errors += [f"about_zh.png: {e}" for e in ev_cap["errors"]]
    flow.gesture("tap", "ABOUT ZH tap -> SYSTEM row3")
    ret = flow.probe(flow._tag("about_zh_back"))
    errors += _require_rows(ret, 4, selected_row=3, reason="ABOUT ZH return")
    info = {
        "file": "about_zh.png",
        "enter_system": enter["rec"],
        "move_row0": move0["rec"],
        "move_row3": move3["rec"],
        "pre_language": before,
        "after_language": after,
        "about_probe": ev_ap,
        "capture_probe": ev_cap,
        "about_lang_probe": obs["lang_probe"],
        "return_probe": feature_summary_v06(ret),
        "return_selected_row": ret["features"]["selected_row"],
        "errors": errors,
    }
    flow.result["about_zh"] = info
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def _decode_out(out: Path, name: str) -> tuple[bytes, dict[str, Any]] | None:
    path = out / name
    if not path.is_file():
        return None
    try:
        w, h, rgb = q3.decode_png_rgb(path)
    except (OSError, q3.PngDecodeError):
        return None
    return rgb, extract_features_v06(rgb, w, h)


def _decode_file(path: Path) -> tuple[bytes, dict[str, Any]] | None:
    if not path.is_file():
        return None
    try:
        w, h, rgb = q3.decode_png_rgb(path)
    except (OSError, q3.PngDecodeError):
        return None
    return rgb, extract_features_v06(rgb, w, h)


def _public_push_record(rec: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in rec.items() if k != "attempts"}
    if "attempts" in rec:
        out["attempts"] = [
            {k: v for k, v in a.items() if k != "supported_options"}
            for a in rec["attempts"]
        ]
    return out


def step_live_codex(flow: V06DeviceFlow) -> dict[str, Any]:
    args = flow.args
    live = flow.result.setdefault("live", {})
    errors: list[str] = []
    # 1) Ensure MAIN / EN / NORMAL / DEMO before pushing.
    flow.ensure_main("LIVE: ensure MAIN")
    flow.ensure_demo_topbar("LIVE: ensure DEMO before push")
    mp = flow.probe(flow._tag("live_pre_main"))
    if q5.language_from_main(mp["features"])["lang"] != "en":
        flow.ensure_language_en("LIVE: ensure EN")
        flow.ensure_main("LIVE: ensure MAIN")
        mp = flow.probe(flow._tag("live_pre_main"))
    if mp["phase"] != "normal" or mp["green_pixels"] < q5.NORMAL_GREEN_MIN:
        flow.ensure_phase_normal("LIVE: ensure NORMAL baseline")
        flow.ensure_main("LIVE: ensure MAIN")
        mp = flow.probe(flow._tag("live_pre_main"))
    if mp["screen"] != "main" or mp["topbar_mode"] != "demo":
        raise q3.DeviceFlowError(
            f"LIVE precondition failed: screen={mp['screen']} topbar={mp['topbar_mode']} "
            f"lang={mp['lang']} phase={mp['phase']}"
        )
    # 2) DEMO baseline (main_normal_en.png) must exist and be DEMO MAIN EN NORMAL.
    base_rgb: bytes | None = None
    base_feat: dict[str, Any] | None = None
    baseline_ok = False
    baseline = _decode_out(flow.out, "main_normal_en.png")
    if baseline is not None:
        cand_rgb, cand_feat = baseline
        if (
            classify_screen_v06(cand_feat) == "main"
            and cand_feat.get("topbar_mode") == "demo"
            and q5.classify_phase(cand_feat) == "normal"
            and q5.language_from_main(cand_feat).get("lang") == "en"
        ):
            base_rgb, base_feat = cand_rgb, cand_feat
            baseline_ok = True
    if not baseline_ok:
        entry_b, obs_b = flow.capture_observed("main_normal_en.png")
        base_rgb, base_feat = obs_b["rgb"], obs_b["features"]
        baseline_ok = (
            obs_b["screen"] == "main" and obs_b["topbar_mode"] == "demo"
            and obs_b["phase"] == "normal" and obs_b["lang"] == "en"
        )
    if not baseline_ok or base_rgb is None or base_feat is None:
        raise q3.DeviceFlowError("LIVE: could not establish DEMO main_normal_en.png baseline")
    live["baseline_normal_sha256"] = hashlib.sha256(base_rgb).hexdigest()
    # 3) DEMO CLAUDE PACE reference for packet-data diff (same 52% / 40m arc,
    #    but DEMO CLAUDE week 41% / clock 23:36 vs packet CODEX week 67% / 23:38).
    demo_pace = _decode_out(flow.out, "main_pace_en.png")
    demo_pace_source = "run/main_pace_en.png"
    if demo_pace is None:
        demo_pace = _decode_file(DEFAULT_DEMO_PACE_REFERENCE)
        demo_pace_source = str(DEFAULT_DEMO_PACE_REFERENCE)
    if demo_pace is None:
        raise q3.DeviceFlowError("LIVE: no DEMO PACE reference available (main_pace_en.png or v0.5 fallback)")
    demo_pace_rgb, _ = demo_pace
    live["demo_pace_reference"] = demo_pace_source
    pre = flow.probe(flow._tag("live_pre_probe"))
    live["pre_probe"] = feature_summary_v06(pre)
    # 4) Initial push via D4 tool.
    if flow.push_runner is None:
        flow.push_runner = PushDeviceRunner(
            python_exe=flow.driver.mosaico_python if hasattr(flow.driver, "mosaico_python") else q3.find_python(),
            workspace=Path(getattr(args, "workspace", q3.DEFAULT_WORKSPACE)),
            rel_project=getattr(args, "rel_project", q3.DEFAULT_PROJECT_REL),
            env=getattr(flow.driver, "env", os.environ.copy()),
            logger=flow.logger,
            device_id=flow.driver.device_id,
        )
    runner = flow.push_runner
    source = str(getattr(args, "live_source", "codex"))
    settle = max(0.0, float(getattr(args, "live_settle", 1.0)))

    def _wait_live_check(prefix: str) -> dict[str, Any]:
        last: dict[str, Any] | None = None
        for _attempt in range(4):
            last = flow.probe(flow._tag(prefix))
            if last["topbar_mode"] == "live":
                return last
            time.sleep(0.5)
        assert last is not None
        return last

    res = runner.push_once(source)
    live["initial_push"] = _public_push_record(res)
    if not res.get("ok"):
        errors.append(
            f"push_device initial push failed: {res.get('error') or res.get('stderr_tail') or res.get('exit_code')}"
        )
        live["errors"] = errors
        live["activated"] = False
        raise q3.DeviceFlowError("; ".join(errors))
    flow.live_last_push_monotonic = time.monotonic()
    time.sleep(settle)
    check = _wait_live_check("live_check")
    temp_snapshot: Path | None = None
    try:
        if check["topbar_mode"] != "live":
            # A previous run may have left a higher device sequence; D4 --source
            # derives the sequence from the snapshot file, so the device can
            # silently reject the packet (status byte 1).  Retry with a temp
            # snapshot copy whose transport sequence is newer, via --file.
            opts = runner.discover_options() if hasattr(runner, "discover_options") else []
            if "--file" in opts:
                floor = max(int(time.time()), 103)
                for bump_attempt in range(2):
                    new_temp = write_bumped_snapshot_file(source, floor + bump_attempt * 1000)
                    if new_temp is None:
                        break
                    if temp_snapshot is not None:
                        try:
                            temp_snapshot.unlink(missing_ok=True)
                        except OSError:
                            pass
                    temp_snapshot = new_temp
                    retry = runner.push_once(source, file=temp_snapshot)
                    live["initial_push_retry_bumped_sequence"] = _public_push_record(retry)
                    if retry.get("ok"):
                        flow.live_last_push_monotonic = time.monotonic()
                        time.sleep(settle)
                        check = _wait_live_check("live_check_retry")
                        if check["topbar_mode"] == "live":
                            break
            if check["topbar_mode"] != "live":
                # Fallback when --file is unavailable: repeated --repeat sends
                # ascending sequences from the snapshot base.
                burst = runner.heartbeat(
                    source,
                    count=max(6, int(getattr(args, "live_heartbeat_count", 3)) + 4),
                    interval=0.2,
                )
                live["initial_push_retry_repeat"] = _public_push_record(burst)
                if burst.get("ok"):
                    flow.live_last_push_monotonic = time.monotonic()
                    time.sleep(settle)
                    check = _wait_live_check("live_check_retry_repeat")
        live["activation_probe"] = feature_summary_v06(check)
        entry, obs = flow.capture_observed("live_codex.png")
        live["codex_file"] = "live_codex.png"
        live["codex_sha256"] = entry.get("sha256")
        live["codex_topbar_mode"] = obs["topbar_mode"]
        ev = evaluate_live_codex(
            obs["rgb"], obs["features"],
            baseline_normal_rgb=base_rgb,
            baseline_normal_features=base_feat,
            demo_pace_rgb=demo_pace_rgb,
        )
        live["codex_eval"] = ev
        if not ev["ok"]:
            errors += [f"live_codex.png: {e}" for e in ev["errors"]]
        # 5) Heartbeats: --repeat N --interval S when D4 exposes it, else --once loop.
        hb = runner.heartbeat(
            source,
            count=int(getattr(args, "live_heartbeat_count", 3)),
            interval=float(getattr(args, "live_heartbeat_interval", 1.0)),
            file=temp_snapshot,
        )
        live["heartbeat_push"] = _public_push_record(hb)
        flow.live_last_push_monotonic = time.monotonic()
        if not hb.get("ok"):
            errors.append(
                f"push_device heartbeat failed (method={hb.get('method')}): "
                f"{hb.get('error') or hb.get('stderr_tail') or 'nonzero/failed attempts'}"
            )
        time.sleep(0.6)
        entry_hb, obs_hb = flow.capture_observed("live_heartbeat.png")
        live["heartbeat_file"] = "live_heartbeat.png"
        live["heartbeat_sha256"] = entry_hb.get("sha256")
        live["heartbeat_topbar_mode"] = obs_hb["topbar_mode"]
        ev_hb = evaluate_live_heartbeat(
            obs_hb["rgb"], obs_hb["features"], live_codex_rgb=obs["rgb"]
        )
        live["heartbeat_eval"] = ev_hb
        if not ev_hb["ok"]:
            errors += [f"live_heartbeat.png: {e}" for e in ev_hb["errors"]]
        live["activated"] = bool(
            obs["topbar_mode"] == "live" or obs_hb["topbar_mode"] == "live"
        )
        live["last_push_at"] = q3.iso_now()
        live["errors"] = errors
        live["ok"] = not errors
        flow.result["live"] = live
        if errors:
            raise q3.DeviceFlowError("; ".join(errors))
        return live
    finally:
        if temp_snapshot is not None:
            try:
                temp_snapshot.unlink(missing_ok=True)
            except OSError:
                pass


def step_live_expiry(flow: V06DeviceFlow) -> dict[str, Any]:
    live = flow.result.setdefault("live", {})
    if not live.get("activated"):
        raise q3.DeviceFlowError("LIVE was not activated; cannot verify expiry fallback")
    if flow.live_last_push_monotonic is None:
        flow.live_last_push_monotonic = time.monotonic()
    wait_started = time.monotonic()
    wait_probe = flow.wait_for_demo("LIVE expiry")
    wait_seconds = round(time.monotonic() - wait_started, 2)
    entry, obs = flow.capture_observed("live_expired_demo.png")
    live_rgb = None
    live_path = flow.out / "live_codex.png"
    if live_path.is_file():
        try:
            _, _, live_rgb = q3.decode_png_rgb(live_path)
        except (OSError, q3.PngDecodeError):
            live_rgb = None
    base_path = flow.out / "main_normal_en.png"
    base_rgb = None
    if base_path.is_file():
        try:
            _, _, base_rgb = q3.decode_png_rgb(base_path)
        except (OSError, q3.PngDecodeError):
            base_rgb = None
    ev = evaluate_live_expiry(
        obs["rgb"], obs["features"], live_rgb=live_rgb, baseline_normal_rgb=base_rgb
    )
    live["expired_file"] = "live_expired_demo.png"
    live["expired_sha256"] = entry.get("sha256")
    live["expired_topbar_mode"] = obs["topbar_mode"]
    live["expiry_wait_seconds"] = wait_seconds
    live["expiry_wait_probe"] = feature_summary_v06(wait_probe)
    live["expiry_eval"] = ev
    live["restored_demo"] = bool(ev["ok"] and obs["topbar_mode"] == "demo")
    if not ev["ok"]:
        live["ok"] = False
        flow.result["live"] = live
        raise q3.DeviceFlowError(
            "live_expired_demo.png: " + "; ".join(ev["errors"])
        )
    flow.result["live"] = live
    flow.logger.ok(
        f"LIVE expiry fallback PASS: DEMO cyan topbar + NORMAL 64% after {wait_seconds}s"
    )
    return ev


def step_final_main_v06(flow: V06DeviceFlow) -> dict[str, Any]:
    args = flow.args
    # Guarantee DEMO restored (wait for stale expiry if skip-live-expiry was used).
    pre = flow.probe(flow._tag("final_pre_probe"))
    if pre["topbar_mode"] == "live":
        flow.logger.warn("final: LIVE topbar still active; waiting for expiry to DEMO")
        flow.wait_for_demo("final: LIVE -> DEMO")
    elif pre["topbar_mode"] != "demo":
        raise q3.DeviceFlowError(
            f"final: topbar mode unknown (green={pre['topbar_green']} cyan={pre['topbar_cyan']})"
        )
    rec = flow.ensure_main("final: ensure MAIN")
    p = rec["probe"]
    errors: list[str] = []
    checks: dict[str, Any] = {}
    # hub_row=0 must be verified by probes before leaving HUB.
    hub_verified = flow.result.get("hub_row_before_main_exit")
    tour = flow.result.get("subpage_tour") or {}
    if hub_verified is None:
        hub_verified = tour.get("hub_row_before_main_exit")
    if hub_verified != 0:
        flow.gesture("swipe_down", "final: MAIN -> HUB (verify hub_row=0)")
        hp = flow.probe(flow._tag("final_hub"))
        if hp["screen"] != "hub":
            raise q3.DeviceFlowError(f"final: HUB not reached (screen={hp['screen']})")
        flow.align_hub_row(0, "final: align HUB row0")
        hp0 = flow.probe(flow._tag("final_hub_row0"))
        if hp0["screen"] != "hub" or hp0["features"]["selected_row"] != 0:
            raise q3.DeviceFlowError(
                f"final: hub_row0 probe failed (sel={hp0['features']['selected_row']})"
            )
        flow.result["hub_row_verified_probe"] = feature_summary_v06(hp0)
        hub_verified = 0
        flow.result["hub_row_before_main_exit"] = 0
        flow.gesture("swipe_up", "final: HUB row0 -> MAIN")
        rec = flow.ensure_main("final: ensure MAIN after HUB reset")
        p = rec["probe"]
    # Language EN.
    main_lang = q5.language_from_main(p["features"])
    if main_lang["lang"] != "en":
        flow.ensure_language_en("final: ensure EN")
        rec = flow.ensure_main("final: ensure MAIN EN")
        p = rec["probe"]
        main_lang = q5.language_from_main(p["features"])
    # Phase NORMAL.
    phase_corrected = False
    if p["phase"] != "normal" or p["green_pixels"] < q5.NORMAL_GREEN_MIN:
        flow.result["final_phase_alignment"] = flow.ensure_phase_normal("final: align NORMAL")
        phase_corrected = True
        rec = flow.ensure_main("final: ensure MAIN NORMAL")
        p = rec["probe"]
        main_lang = q5.language_from_main(p["features"])
    checks["screen"] = p["screen"] == "main" and p["obs"]["kind"] == "main"
    checks["phase_normal"] = p["phase"] == "normal" and p["green_pixels"] >= q5.NORMAL_GREEN_MIN
    checks["language_en"] = main_lang["lang"] == "en"
    checks["active"] = p["obs"]["kind"] == "main"
    checks["topbar_demo"] = p["topbar_mode"] == "demo" and not p["live"]
    hint = p["features"]["hint"]
    checks["large_type_false"] = hint["kind"] == "text"
    checks["not_low_battery"] = (
        hint["kind"] != "low_power_bar" and p["features"]["battery_indicator_ink"] < 30
    )
    checks["battery_usb"] = p["features"]["battery_indicator_ink"] < 30 and hint["kind"] == "text"
    checks["hub_row_0"] = hub_verified == 0
    for name, ok in checks.items():
        if not ok:
            errors.append(f"final check failed: {name}")
    entry, obs = flow.capture_observed("final_main_en.png")
    cap_lang = q5.language_from_main(obs["features"])
    cap_hint = obs["features"]["hint"]
    saved_checks = {
        "screen_main": obs["screen"] == "main",
        "phase_normal": obs["phase"] == "normal" and obs["features"]["green_pixels"] >= q5.NORMAL_GREEN_MIN,
        "language_en": cap_lang["lang"] == "en",
        "active": obs["kind"] == "main",
        "topbar_demo": obs["topbar_mode"] == "demo" and not obs["live"],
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
        "pre_capture_probe": feature_summary_v06(p),
        "pre_language_probe": main_lang,
        "checks": checks,
        "saved_screenshot_checks": saved_checks,
        "capture_language_probe": cap_lang,
        "final_state_detected": {
            "screen": obs["screen"],
            "kind": obs["kind"],
            "phase": obs["phase"],
            "green_pixels": obs["features"]["green_pixels"],
            "topbar_mode": obs["topbar_mode"],
            "live": obs["live"],
            "lang": cap_lang["lang"],
            "lang_method": cap_lang.get("method"),
            "large_type_evidence": f"hint_kind={cap_hint['kind']}",
            "battery_indicator_ink": obs["features"]["battery_indicator_ink"],
            "hub_row_last_verified": hub_verified,
            "safety": obs.get("safety"),
        },
        "errors": errors,
    }
    flow.result["final_checks"] = info
    flow.result["final_state"] = info["final_state_detected"]
    live_info = flow.result.get("live")
    if isinstance(live_info, dict) and obs["topbar_mode"] == "demo":
        live_info["restored_demo_final"] = True
    if errors:
        raise q3.DeviceFlowError("; ".join(errors))
    return info


def run_device_flow_steps_v06(flow: V06DeviceFlow) -> None:
    args = flow.args
    run_step = q4.run_step
    quick = bool(getattr(args, "quick", False))
    run_step(flow, "start_align_main", lambda: step_start_align_v06(flow), required=True)
    run_step(flow, "align_language_en", lambda: q5.step_align_language_en(flow), required=True)
    run_step(flow, "align_phase_normal", lambda: q5.step_align_phase_normal(flow), required=True)
    if not quick:
        run_step(flow, "main_en_phases", lambda: q5.step_main_en_phases(flow), required=True)
        run_step(flow, "hub_system_zh", lambda: q5.step_hub_system_zh(flow), required=True)
        run_step(flow, "display_large", lambda: q5.step_display_large(flow), required=True)
        run_step(flow, "restore_large_off", lambda: q5.step_restore_large_off(flow), required=True)
        run_step(flow, "restore_language_en",
                 lambda: q5.step_restore_language_en(flow, "restore_language"), required=True)
        run_step(flow, "lowbattery_4", lambda: q5.step_lowbattery_4(flow), required=True)
        run_step(flow, "power_probe", lambda: q5.step_power_probe(flow), required=True)
        run_step(flow, "power_capture_aod", lambda: q5.step_power_capture_aod(flow), required=True)
        run_step(flow, "power_capture_sleep", lambda: q5.step_power_capture_sleep(flow), required=True)
        run_step(flow, "power_capture_dim", lambda: q5.step_power_capture_dim(flow), required=False)
        run_step(flow, "power_restore", lambda: q5.step_power_restore(flow), required=True)
        run_step(flow, "detail_en_tabs", lambda: q5.step_detail_en_tabs(flow), required=True)
        if getattr(args, "zh_detail", False):
            run_step(flow, "detail_log_zh", lambda: q5.step_detail_log_zh_optional(flow), required=False)
    else:
        run_step(flow, "main_baseline", lambda: step_main_baseline_v06(flow), required=True)
    run_step(flow, "about_en", lambda: step_about_en_v06(flow), required=True)
    if not getattr(args, "no_about_zh", False):
        run_step(flow, "about_zh", lambda: step_about_zh_v06(flow), required=False)
    run_step(flow, "restore_language_en_final",
             lambda: q5.step_restore_language_en(flow, "restore_language_final"), required=True)
    if not quick:
        run_step(flow, "subpage_tour", lambda: q5.step_subpage_tour(flow), required=True)
        if not getattr(args, "skip_nvs", False):
            run_step(flow, "nvs_persistence", lambda: q5.step_nvs_persistence(flow), required=False)
    run_step(flow, "live_codex", lambda: step_live_codex(flow), required=True)
    if not getattr(args, "skip_live_expiry", False):
        run_step(flow, "live_expiry", lambda: step_live_expiry(flow), required=True)
    run_step(flow, "final_main_capture", lambda: step_final_main_v06(flow), required=True)


# ---------------------------------------------------------------------------
# Source detection v0.6
# ---------------------------------------------------------------------------


def detect_v06_source(project: Path) -> dict[str, Any]:
    comp = project / "components" / "app_game_runtime"
    runtime = comp / "app_game_runtime.c"
    code = q3.strip_c_comments(q3.read_text(runtime)) if runtime.is_file() else ""
    markers: list[str] = []
    for token in (
        "av_live_init", "av_live_get_view", "av_hw_init", "ui.live",
        "AV_UI_ABOUT", "av_about_draw",
    ):
        if token in code:
            markers.append(f"app_game_runtime.c:{token}")
    state_h = comp / "av_ui_state.h"
    state_code = q3.strip_c_comments(q3.read_text(state_h)) if state_h.is_file() else ""
    if "bool live" in state_code:
        markers.append("av_ui_state.h:bool live")
    if "AV_UI_ABOUT" in state_code:
        markers.append("av_ui_state.h:AV_UI_ABOUT")
    for header in ("av_live.h", "av_hw.h", "av_about_view.h"):
        if (comp / header).is_file():
            markers.append(header)
    cmake = comp / "CMakeLists.txt"
    cmake_text = q3.read_text(cmake) if cmake.is_file() else ""
    for src in ("av_live.c", "av_hw.c", "av_about_view.c"):
        if src in cmake_text:
            markers.append(f"CMakeLists.txt:{src}")
    push_markers: list[str] = []
    if (TOKEN_DIAL_ROOT / "bridge" / "av_bridge" / "push_device.py").is_file():
        push_markers.append("bridge/av_bridge/push_device.py")
    if (TOKEN_DIAL_ROOT / "bridge" / "av_bridge" / "daemon.py").is_file():
        push_markers.append("bridge/av_bridge/daemon.py")
    required = {"av_live.h", "av_ui_state.h:bool live"}
    return {
        "supported": required.issubset(set(markers)),
        "markers": markers,
        "push_markers": push_markers,
        "files_checked": [str(runtime), str(state_h), str(cmake)],
        "method": "v0.6 runtime/header markers (comments stripped) + file presence",
    }


# ---------------------------------------------------------------------------
# Device run orchestration
# ---------------------------------------------------------------------------


def _new_device_result_v06(args: argparse.Namespace, project: Path) -> dict[str, Any]:
    return {
        "mode": "device",
        "status": "not-started",
        "skipped": False,
        "reason": None,
        "started_at": q3.iso_now(),
        "device_id": args.device_id,
        "quick": bool(getattr(args, "quick", False)),
        "skip_live_expiry": bool(getattr(args, "skip_live_expiry", False)),
        "feature_detection_v05": q5.detect_v05_source(project),
        "feature_detection_v06": detect_v06_source(project),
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
        "live": {},
        "about_nav": [],
        "cleanup": None,
    }


def run_device_v06(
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
    result = _new_device_result_v06(args, project)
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
            logger.warn("device not acquired; skipping v0.6 device flow: " + result["reason"])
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
        version_supported = version_tuple is not None and version_tuple >= (0, 6)
        result["v06_version_supported"] = version_supported
        if not version_supported and not getattr(args, "force_v06", False):
            result["status"] = "expected-unsupported"
            result["skipped"] = True
            result["reason"] = (
                f"device app_version={device_meta.get('app_version')} is pre-v0.6; "
                "v0.6 device flow skipped (use --force-v06 to override)"
            )
            logger.warn(result["reason"])
            return result

        flow = V06DeviceFlow(
            driver, out=out, logs_dir=logs_dir, logger=logger, args=args, result=result
        )
        flow.push_runner = PushDeviceRunner(
            python_exe=python_exe, workspace=workspace, rel_project=rel_project,
            env=env, logger=logger, device_id=device_id,
        )
        flow.result["push_device_available"] = flow.push_runner.available()
        flow.result["push_device_path"] = str(flow.push_runner.script)
        run_device_flow_steps_v06(flow)

        captured_files = {entry.get("file") for entry in result["screenshots"]}
        if getattr(args, "quick", False):
            required = [
                name for name in REQUIRED_SCREENSHOTS_QUICK
                if not (name == "live_expired_demo.png" and getattr(args, "skip_live_expiry", False))
            ]
        else:
            required = [
                name for name in REQUIRED_SCREENSHOTS_FULL
                if not (name == "live_expired_demo.png" and getattr(args, "skip_live_expiry", False))
            ]
        missing = [name for name in required if name not in captured_files]
        if getattr(args, "skip_live_expiry", False):
            optional_expiry = "live_expired_demo.png"
            if optional_expiry in captured_files:
                result.setdefault("optional_screenshots_present", []).append(optional_expiry)
        if not getattr(args, "quick", False):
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
            logger.fail("missing required v0.6 screenshots: " + ", ".join(missing))
        result["optional_screenshots_present"] = sorted(set(
            result.get("optional_screenshots_present", [])
            + [name for name in q5.OPTIONAL_SCREENSHOTS if name in captured_files]
        ))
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
                f"v0.6 device flow completed: {len(result['screenshots'])} screenshots, "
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
# Analysis and summary v0.6
# ---------------------------------------------------------------------------


def run_analysis_v06(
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
            features = extract_features_v06(rgb, w, h, with_safety=True)
            obs = build_observation_v06(features)
            about = about_probe(features) if obs["screen"] == "about" else None
            item["interpretation"] = {
                "screen": obs["screen"],
                "kind": obs["kind"],
                "lang": obs["lang"],
                "lang_method": obs["lang_probe"].get("method"),
                "phase": obs["phase"],
                "detail_tab": obs["detail_tab_name"],
                "selected_row": obs["selected_row"],
                "n_rows": obs["n_rows"],
                "topbar_mode": obs["topbar_mode"],
                "live": obs["live"],
                "topbar_green": obs["topbar"]["green"],
                "topbar_cyan": obs["topbar"]["cyan"],
                "green_content": features["green_content"],
                "hint_kind": features["hint"]["kind"],
                "hint_ratio": features["hint"]["ink_per_w"],
                "main_label_ratio": features["main_label"]["ink_per_w"],
                "green_pixels": features["green_pixels"],
                "yellow_pixels": features["yellow_pixels"],
                "cyan_topbar": features["cyan_topbar"],
                "about_ok": about.get("ok") if about else None,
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
            f"phase={interp.get('phase')} topbar={interp.get('topbar_mode')} "
            f"safety={((item.get('safety_zone') or {}).get('within'))}"
        )
    analysis: dict[str, Any] = {
        "schema": "token-dial-image-analysis/v0.6",
        "generated_at": q3.iso_now(),
        "out": str(out),
        "reference_image": reference_info,
        "safety_zone_box": {"x": [q5.SAFE_X0, q5.SAFE_X1], "y": [q5.SAFE_Y0, q5.SAFE_Y1],
                            "bright_threshold": q5.SAFE_LUM_THRESHOLD},
        "metric_notes": {
            "nonblack_ratio": "pixels with any channel > 8, divided by width*height",
            "unique_colors": "distinct 24-bit RGB values",
            "edge": "adjacent-pixel luminance differences (horizontal + vertical)",
            "safety_zone": "bbox of pixels with any channel > 40; must lie within [24,456]x[20,460]",
            "interpretation": "v0.6 screen/language/phase/row/topbar LIVE-DEMO probes from pixel features",
        },
        "safety_zone_violations": safety_violations,
        "images": images,
        "warnings": warnings,
    }
    q3._write_json(out / "analysis.json", analysis)
    return analysis


def _image_table_v06(items: list[dict[str, Any]]) -> list[str]:
    lines = [
        "| 文件 | 尺寸 | 非黑% | 颜色数 | 屏幕/语言/phase | 顶栏 | safety | SHA-256 |",
        "| --- | --- | ---: | ---: | --- | --- | --- | --- |",
    ]
    for item in items:
        if item.get("error"):
            lines.append(f"| `{item['file']}` | — | — | — | — | — | — | ERROR: {item['error']} |")
            continue
        interp = item.get("interpretation") or {}
        safety = item.get("safety_zone") or {}
        safe_txt = "ok" if safety.get("within") else f"FAIL {safety.get('violations')}"
        label = f"{interp.get('screen')}/{interp.get('lang')}/{interp.get('phase') or interp.get('detail_tab') or ''}"
        lines.append(
            f"| `{item['file']}` | {item.get('width')}×{item.get('height')} | "
            f"{(item.get('nonblack_ratio') or 0) * 100:.2f} | {item.get('unique_colors', 0)} | "
            f"{label} | {interp.get('topbar_mode')} | {safe_txt} | "
            f"`{item.get('sha256', '')[:12]}` |"
        )
    return lines


def build_summary_md_v06(
    analysis: dict[str, Any] | None,
    device_result: dict[str, Any] | None,
    host_result: dict[str, Any] | None,
    run_report: dict[str, Any],
) -> str:
    lines: list[str] = [
        "# Token Dial v0.6 QA 摘要",
        "",
        f"- 生成时间：{q3.iso_now()}",
        f"- 输出目录：`{run_report.get('out')}`",
        f"- 运行结果：`ok={str(run_report.get('ok')).lower()}`",
        f"- 模式：device={run_report.get('args', {}).get('device')} "
        f"host={run_report.get('args', {}).get('host')} analyze={run_report.get('args', {}).get('analyze')} "
        f"quick={run_report.get('args', {}).get('quick')} "
        f"skip_live_expiry={run_report.get('args', {}).get('skip_live_expiry')}",
        f"- 分析图像数：{len((analysis or {}).get('images') or [])}",
        "",
    ]
    if device_result is not None:
        cleanup = device_result.get("cleanup") or {}
        info = device_result.get("device_info") or {}
        lines += [
            "## 设备（v0.6）",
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
            f"- source markers v0.6：{', '.join((device_result.get('feature_detection_v06') or {}).get('markers') or []) or '无'}",
            f"- push_device 可用：{device_result.get('push_device_available')} "
            f"path=`{device_result.get('push_device_path')}`",
            "",
        ]
        about = device_result.get("about") or {}
        if about:
            ap = about.get("about_probe") or {}
            lines.append(
                f"- about_en：file=`{about.get('file')}` screen_probe={ap.get('ok')} "
                f"checks={ap.get('checks')} lang={((about.get('about_lang_probe') or {}).get('lang'))} "
                f"swipe_left_ignored={about.get('swipe_left_still_about')} "
                f"swipe_right_ignored={about.get('swipe_right_still_about')} "
                f"tap_back_sel={about.get('tap_return_selected_row')} "
                f"long_press_back_sel={about.get('long_press_return_selected_row')} "
                f"errors={about.get('errors')}"
            )
        about_zh = device_result.get("about_zh") or {}
        if about_zh:
            apz = about_zh.get("about_probe") or {}
            lines.append(
                f"- about_zh：file=`{about_zh.get('file')}` checks={apz.get('checks')} "
                f"lang={((about_zh.get('about_lang_probe') or {}).get('lang'))} "
                f"pre_lang={((about_zh.get('pre_language') or {}).get('lang'))} "
                f"after_lang={((about_zh.get('after_language') or {}).get('lang'))} "
                f"errors={about_zh.get('errors')}"
            )
        live = device_result.get("live") or {}
        if live:
            push = live.get("initial_push") or {}
            hb = live.get("heartbeat_push") or {}
            codex_ev = live.get("codex_eval") or {}
            hb_ev = live.get("heartbeat_eval") or {}
            ex_ev = live.get("expiry_eval") or {}
            lines += [
                "",
                "### LIVE 模式验收",
                "",
                f"- push initial：ok={push.get('ok')} rc={push.get('exit_code')} "
                f"method={push.get('method')} elapsed={push.get('elapsed_seconds')}s",
                f"- live_codex.png：topbar={live.get('codex_topbar_mode')} "
                f"checks={codex_ev.get('checks')} errors={codex_ev.get('errors')}",
                f"  - metrics：ring={((codex_ev.get('metrics') or {}).get('ring_sweep'))} "
                f"provider={((codex_ev.get('metrics') or {}).get('provider_label'))} "
                f"yellow={(codex_ev.get('metrics') or {}).get('yellow_pixels')} "
                f"green_content={(codex_ev.get('metrics') or {}).get('green_content')}",
                f"- heartbeat：ok={hb.get('ok')} method={hb.get('method')} "
                f"live_heartbeat.png topbar={live.get('heartbeat_topbar_mode')} "
                f"checks={hb_ev.get('checks')} errors={hb_ev.get('errors')}",
                f"- expiry：restored_demo={live.get('restored_demo')} "
                f"wait={live.get('expiry_wait_seconds')}s topbar={live.get('expired_topbar_mode')} "
                f"checks={ex_ev.get('checks')} errors={ex_ev.get('errors')}",
                f"- live errors：{live.get('errors')}",
            ]
        fin = device_result.get("final_checks") or {}
        if fin:
            det = fin.get("final_state_detected") or {}
            lines += [
                "",
                f"- final：file={fin.get('file')} checks={fin.get('checks')} "
                f"saved_checks={fin.get('saved_screenshot_checks')}",
                f"  - detected：screen={det.get('screen')} kind={det.get('kind')} phase={det.get('phase')} "
                f"green={det.get('green_pixels')} topbar={det.get('topbar_mode')} live={det.get('live')} "
                f"lang={det.get('lang')} ({det.get('lang_method')}) "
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
            "## Host 仿真（v0.6）",
            "",
            f"- 状态：`{host_result.get('status')}`",
            f"- 主仿真：{main.get('width')}×{main.get('height')} frames={main.get('frames')} "
            f"render_ms={main.get('host_render_ms')} mean_ms={main.get('host_render_mean_ms')} "
            f"encode_ms={main.get('host_encode_ms')} state_hash={main.get('state_hash')} "
            f"budget_ok={main.get('render_budget_ok')}",
            f"- v0.6 ≤1ms 目标：target_ok={host_result.get('v06_render_target_ok')} "
            f"warnings={host_result.get('v06_warnings') or []}",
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
        lines += _image_table_v06(device_images) if device_images else ["- 无。"]
        lines += ["", "## Host 仿真帧", ""]
        lines += _image_table_v06(host_images) if host_images else ["- 无。"]
        lines += ["", "## 分析警告", ""]
        aw = analysis.get("warnings") or []
        lines += [f"- {w}" for w in aw] if aw else ["- 无。"]
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Self-test synthetic frames / mock driver (no device / Gateway / build)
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


def synthetic_about_frame_v06(
    lang: str = "en", live: bool = False, width: int = 480, height: int = 480,
) -> bytes:
    """Realistic ABOUT frame matching v0.5 measured feature geometry."""
    w, h = width, height
    buf = bytearray(w * h * 3)
    accent = q5._SIGNAL if live else q5._SYNC
    q5._draw_ink_block(buf, w, 34, 44, 170, 12, 450, q5._BONE)
    q5._draw_ink_block(buf, w, 396, 46, 44, 9, 200, accent)
    # Card interiors are non-black (10,11,12) but below the row-cluster
    # threshold (>18) away from the left rail, so ring_ratio stays low while
    # the left-rail strips still form the two weighty card clusters.
    q5._fill_rect(buf, w, 28, 110, 424, 80, (10, 11, 12))
    q5._fill_rect(buf, w, 34, 110, 20, 64, (21, 24, 27))
    q5._fill_rect(buf, w, 28, 200, 424, 232, (10, 11, 12))
    q5._fill_rect(buf, w, 34, 200, 20, 135, (21, 24, 27))
    q5._draw_ink_block(buf, w, 34, 70, 75, 18, 729, q5._BONE)
    q5._draw_ink_block(buf, w, 380, 82, 69, 9, 142, q5._ASH)
    q5._fill_rect(buf, w, 40, 126, 4, 48, q5._SIGNAL)
    q5._draw_hint(buf, w, lang)
    return bytes(buf)


class MockTokenDialDriverV06(q5.MockTokenDialDriver):
    """qa_v05 mock driver whose ABOUT screen renders the v0.6 frame."""

    def _render_rgb(self) -> bytes:
        s = self.state
        power = q5.POWER_CYCLE[s["power"] % 4].lower() if "power" in s else "active"
        if power != "active":
            return q5.synthetic_frame(power=power)
        screen = s["screen"]
        if screen == "about":
            return synthetic_about_frame_v06(lang=s["lang"], live=bool(s.get("live", False)))
        if screen == "main" and s.get("live_frame") is not None:
            return s["live_frame"]
        if screen == "main":
            return q5.synthetic_frame(
                screen="main", lang=s["lang"], phase=self._phase_name(),
                large_type=bool(s["large_type"]), battery=s["battery"],
            )
        if screen == "hub":
            return q5.synthetic_frame(screen="hub", lang=s["lang"], hub_row=int(s["hub_row"]))
        if screen == "subpage":
            page = s["subpage"]
            return q5.synthetic_frame(
                screen="subpage", lang=s["lang"], subpage=page,
                sub_rows=q5.SUBPAGE_COUNTS[page], sub_row=int(s["sub_row"]),
                large_type=bool(s["large_type"]), reduce_motion=bool(s["reduce_motion"]),
                battery=s["battery"],
            )
        if screen == "detail":
            return q5.synthetic_frame(screen="detail", lang=s["lang"], tab=int(s["tab"]))
        return q5.synthetic_frame(screen="main", lang=s["lang"], phase="normal")


def _mock_args_v06() -> argparse.Namespace:
    return argparse.Namespace(
        long_press_hold=0.0, hold_settle=0.0, gesture_wait=0.0,
        zh_detail=False, no_about_zh=False, skip_nvs=False, quick=True,
        skip_live_expiry=False, live_settle=0.0, live_expiry_wait=0.0,
        live_heartbeat_count=3, live_heartbeat_interval=0.0, live_source="codex",
        force_v06=False, workspace=q3.DEFAULT_WORKSPACE,
    )


def _mock_result_v06() -> dict[str, Any]:
    return {
        "mode": "device", "status": "not-started", "steps": [],
        "screenshots": [], "gesture_log": [], "raw_pointer_log": [],
        "raw_long_presses": [], "probes": [], "capture_checks": {},
        "hub_alignments": [], "subpage_row_moves": [], "failures": [],
        "warnings": [], "about_nav": [], "live": {},
    }


def _recolor_topbar_green(rgb: bytes, width: int = 480, height: int = 480) -> bytes:
    buf = bytearray(rgb)
    for y in range(TOPBAR_Y0, min(TOPBAR_Y1, height)):
        for x in range(TOPBAR_X0, min(TOPBAR_X1, width)):
            o = (y * width + x) * 3
            r, g, b = buf[o], buf[o + 1], buf[o + 2]
            if _is_cyan(r, g, b):
                buf[o], buf[o + 1], buf[o + 2] = q5._SIGNAL
    return bytes(buf)


def _make_synthetic_live_frame(pace_rgb: bytes) -> bytes:
    """Edit real DEMO CLAUDE PACE into a live-looking CODEX PACE 52% frame."""
    buf = bytearray(pace_rgb)
    w = 480
    # Recolor DEMO cyan topbar to LIVE signal green.
    buf = bytearray(_recolor_topbar_green(bytes(buf), w, 480))
    # Replace provider label (CLAUDE CODE -> short CODEX-like label).
    for y in range(100, 126):
        for x in range(160, 320):
            o = (y * w + x) * 3
            buf[o], buf[o + 1], buf[o + 2] = 0, 0, 0
    q5._draw_ink_block(buf, w, 187, 109, 106, 12, 420, q5._BONE)
    # Change week bar fill (DEMO 41% -> packet 67%).
    q5._fill_rect(buf, w, 150, 390, 18, 14, q5._BONE)
    q5._fill_rect(buf, w, 172, 390, 18, 14, q5._BONE)
    return bytes(buf)


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------


def run_self_test() -> int:
    results: list[tuple[str, bool, str]] = []

    def check(name: str, condition: bool, detail: str = "") -> None:
        results.append((name, bool(condition), detail))
        print(f"[{'OK' if condition else 'FAIL'}] {name}" + (f" ({detail})" if detail and not condition else ""))

    # 1) Helpers / imports.
    check("qa_v03/v04/v05 helpers importable", all(callable(getattr(q5, n, None)) for n in (
        "V05DeviceFlow", "extract_features", "classify_screen", "synthetic_frame",
        "step_about_en", "step_hub_system_zh", "step_final_main",
    )) and callable(getattr(q4, "run_host_mode_v04", None)) and callable(getattr(q3, "GatewaySession", None)))

    v5_final = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.5" / "final"
    v5_logs = v5_final / "logs"
    normal_ref = v5_final / "main_normal_en.png"
    pace_ref = v5_final / "main_pace_en.png"
    about_en_ref = v5_final / "device" / "about_en.png"
    if not about_en_ref.is_file():
        about_en_ref = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.5" / "device" / "about_en.png"
    about_zh_ref = v5_logs / "about_zh_123.png"
    pair_ref = v5_final / "subpage_pair_en.png"

    # 2) Topbar LIVE/DEMO classification and LIVE-aware screen classifier.
    if normal_ref.is_file() and pace_ref.is_file():
        _, _, normal_rgb = q3.decode_png_rgb(normal_ref)
        _, _, pace_rgb = q3.decode_png_rgb(pace_ref)
        f_n = extract_features_v06(normal_rgb, 480, 480)
        check("DEMO topbar cyan detected", f_n["topbar_mode"] == "demo"
              and f_n["topbar_cyan"] >= 60 and f_n["topbar_green"] == 0,
              f"{f_n['topbar_mode']} g={f_n['topbar_green']} c={f_n['topbar_cyan']}")
        check("DEMO main classification", classify_screen_v06(f_n) == "main"
              and q5.classify_phase(f_n) == "normal"
              and q5.language_from_main(f_n)["lang"] == "en")
        live_rgb = _make_synthetic_live_frame(pace_rgb)
        f_live = extract_features_v06(live_rgb, 480, 480)
        f_pace = extract_features_v06(pace_rgb, 480, 480)
        check("synthetic LIVE topbar green detected", f_live["topbar_mode"] == "live"
              and f_live["topbar_green"] >= 60 and f_live["topbar_cyan"] <= 40,
              f"{f_live['topbar_mode']} g={f_live['topbar_green']} c={f_live['topbar_cyan']}")
        check("LIVE main classification (cyan_topbar=0 tolerant)",
              classify_screen_v06(f_live) == "main" and f_live["topbar_cyan"] < 60,
              f"{classify_screen_v06(f_live)} cyan={f_live['topbar_cyan']}")
        check("ring sweep calibration 64/52/59",
              abs(float(ring_sweep_probe(normal_rgb)["sweep_pct"]) - 65.3) <= 1.5
              and abs(float(ring_sweep_probe(pace_rgb)["sweep_pct"]) - 53.3) <= 1.5
              and abs(float(ring_sweep_probe(live_rgb)["sweep_pct"]) - 53.3) <= 1.5,
              f"{ring_sweep_probe(normal_rgb)} {ring_sweep_probe(pace_rgb)}")
        prov_normal = provider_label_probe(normal_rgb)
        prov_live = provider_label_probe(live_rgb)
        check("provider label probe CLAUDE vs CODEX-like",
              prov_normal.get("ok") and prov_normal.get("bw", 0) >= 145
              and prov_live.get("ok") and prov_live.get("bw", 0) <= 140,
              f"{prov_normal} {prov_live}")

        ev_live = evaluate_live_codex(
            live_rgb, f_live, baseline_normal_rgb=normal_rgb,
            baseline_normal_features=f_n, demo_pace_rgb=pace_rgb,
        )
        check("LIVE codex evaluation accepts CODEX/PACE/52%/LIVE",
              ev_live["ok"], f"{ev_live['errors']} {ev_live['metrics'].get('ring_sweep')}")
        bad_badge_only = _recolor_topbar_green(pace_rgb)
        f_bad = extract_features_v06(bad_badge_only, 480, 480)
        ev_bad1 = evaluate_live_codex(
            bad_badge_only, f_bad, baseline_normal_rgb=normal_rgb,
            baseline_normal_features=f_n, demo_pace_rgb=pace_rgb,
        )
        check("LIVE evaluation rejects LIVE badge on DEMO CLAUDE PACE (provider wrong)",
              not ev_bad1["ok"] and ev_bad1["checks"].get("provider_codex") is False
              and ev_bad1["checks"].get("provider_shorter_than_claude_code") is False,
              f"{ev_bad1['errors']}")
        bad_normal_live = _recolor_topbar_green(normal_rgb)
        f_badn = extract_features_v06(bad_normal_live, 480, 480)
        ev_bad2 = evaluate_live_codex(
            bad_normal_live, f_badn, baseline_normal_rgb=normal_rgb,
            baseline_normal_features=f_n, demo_pace_rgb=pace_rgb,
        )
        check("LIVE evaluation rejects DEMO NORMAL with LIVE badge (ring/phase)",
              not ev_bad2["ok"] and ev_bad2["checks"].get("ring_sweep_52pct") is False
              and ev_bad2["checks"].get("phase_pace") is False,
              f"{ev_bad2['errors']}")
        ev_hb = evaluate_live_heartbeat(live_rgb, f_live, live_codex_rgb=live_rgb)
        check("LIVE heartbeat evaluation accepts identical LIVE frame",
              ev_hb["ok"], f"{ev_hb['errors']}")
        ev_exp = evaluate_live_expiry(
            normal_rgb, f_n, live_rgb=live_rgb, baseline_normal_rgb=normal_rgb
        )
        check("LIVE expiry evaluation accepts DEMO NORMAL fallback",
              ev_exp["ok"], f"{ev_exp['errors']}")
        ev_exp_bad = evaluate_live_expiry(
            live_rgb, f_live, live_rgb=live_rgb, baseline_normal_rgb=normal_rgb
        )
        check("LIVE expiry evaluation rejects still-LIVE frame",
              not ev_exp_bad["ok"] and ev_exp_bad["checks"].get("topbar_demo_cyan") is False,
              f"{ev_exp_bad['errors']}")
        check("LIVE metrics expose packet/phase/diff evidence",
              f_live["yellow_pixels"] >= 600 and f_live["green_content"] <= 700
              and ev_live["metrics"]["diffs"]["vs_demo_pace"]["regions"]["provider"]["changed_pixels"] >= 40
              and ev_live["metrics"]["diffs"]["vs_demo_pace"]["regions"]["week"]["changed_pixels"] >= 100)
    else:
        check("v0.5 reference screenshots present for LIVE self-test", False, "missing main refs")

    # 3) ABOUT probe: real v0.5 about_en/about_zh must pass, PAIR must fail.
    if about_en_ref.is_file() and about_zh_ref.is_file() and pair_ref.is_file():
        _, _, a_en = q3.decode_png_rgb(about_en_ref)
        _, _, a_zh = q3.decode_png_rgb(about_zh_ref)
        _, _, a_pair = q3.decode_png_rgb(pair_ref)
        f_ae = extract_features_v06(a_en, 480, 480)
        f_az = extract_features_v06(a_zh, 480, 480)
        f_ap = extract_features_v06(a_pair, 480, 480)
        ev_ae = about_probe(f_ae, expect_lang="en", expect_topbar="demo")
        ev_az = about_probe(f_az, expect_lang="zh", expect_topbar="demo")
        ev_ap = about_probe(f_ap, expect_lang="en", expect_topbar="demo")
        check("ABOUT classifier: real about_en/about_zh -> about",
              classify_screen_v06(f_ae) == "about" and classify_screen_v06(f_az) == "about",
              f"{classify_screen_v06(f_ae)} {classify_screen_v06(f_az)}")
        check("ABOUT probe accepts EN/ZH",
              ev_ae["ok"] and ev_az["ok"], f"{ev_ae['errors']} {ev_az['errors']}")
        check("ABOUT probe rejects PAIR subpage and pair stays subpage",
              not ev_ap["ok"] and classify_screen_v06(f_ap) == "subpage",
              f"{ev_ap['errors']} {classify_screen_v06(f_ap)}")
        live_about = _recolor_topbar_green(a_en)
        f_la = extract_features_v06(live_about, 480, 480)
        check("ABOUT geometry remains valid with LIVE green topbar",
              classify_screen_v06(f_la) == "about"
              and about_probe(f_la, expect_lang="en", expect_topbar="live")["ok"])
        syn_en = synthetic_about_frame_v06("en")
        f_se = extract_features_v06(syn_en, 480, 480)
        syn_zh = synthetic_about_frame_v06("zh")
        f_sz = extract_features_v06(syn_zh, 480, 480)
        check("synthetic ABOUT frame EN/ZH probes",
              classify_screen_v06(f_se) == "about"
              and about_probe(f_se, expect_lang="en", expect_topbar="demo")["ok"]
              and classify_screen_v06(f_sz) == "about"
              and about_probe(f_sz, expect_lang="zh", expect_topbar="demo")["ok"],
              f"{about_probe(f_se, expect_lang='en', expect_topbar='demo')['errors']}")
    else:
        syn_en = synthetic_about_frame_v06("en")
        f_se = extract_features_v06(syn_en, 480, 480)
        check("synthetic ABOUT frame fallback probe",
              classify_screen_v06(f_se) == "about"
              and about_probe(f_se, expect_lang="en", expect_topbar="demo")["ok"])

    # 4) D4 push_device parsing / command construction / missing-tool honesty.
    help_sample = (
        "usage: push_device [-h] --source {claude,codex,opencode} [--file FILE] "
        "[--once] [--repeat N] [--interval S] [--dry-run] [--json] "
        "[--workspace DIR] [--project PROJECT] [--device-id ID]\n"
    )
    opts = parse_push_options(help_sample)
    cmd = build_push_command(
        "python", opts, source="codex", mode="once", workspace=Path(r"D:\Mosaico\agent_vane_ws"),
        rel_project="projects/token_dial", device_id="dev123",
    )
    check("push command once uses supported options",
          "--once" in cmd and "--source" in cmd and "codex" in cmd
          and "--json" in cmd and "--workspace" in cmd and "--project" in cmd
          and "--device-id" in cmd and "--repeat" not in cmd,
          str(cmd))
    cmd_rep = build_push_command(
        "python", opts, source="codex", mode="repeat", count=3, interval=1.0,
        workspace=Path(r"D:\Mosaico\agent_vane_ws"),
    )
    check("push command repeat includes --repeat/--interval",
          "--repeat" in cmd_rep and "3" in cmd_rep and "--interval" in cmd_rep
          and "--once" not in cmd_rep, str(cmd_rep))
    minimal_opts = parse_push_options("usage: push_device --source codex --once --dry-run\n")
    cmd_min = build_push_command(
        "python", minimal_opts, source="codex", mode="once",
        workspace=Path(r"D:\Mosaico\agent_vane_ws"), device_id="dev123",
    )
    check("push command omits unsupported flags",
          "--workspace" not in cmd_min and "--device-id" not in cmd_min and "--json" not in cmd_min,
          str(cmd_min))
    missing_runner = PushDeviceRunner(
        python_exe="python", workspace=q3.DEFAULT_WORKSPACE,
        rel_project="projects/token_dial", env=os.environ.copy(),
        logger=_NullLogger(), script=Path(r"C:\nonexistent\push_device.py"),
    )
    miss = missing_runner.push_once("codex")
    check("missing push_device returns structured FAIL (no exception)",
          missing_runner.available() is False and miss.get("ok") is False
          and "push_device_missing" in str(miss.get("error")),
          str(miss))
    with tempfile.TemporaryDirectory(prefix="qa_v06_snap_") as stmp:
        bumped = write_bumped_snapshot_file("codex", 123456789, directory=Path(stmp))
        ok_bump = False
        if bumped is not None and bumped.is_file():
            payload = json.loads(bumped.read_text(encoding="utf-8"))
            ok_bump = (
                payload.get("sequence") == 123456789
                and payload.get("provider") == "codex"
                and payload.get("state") == "pace"
                and payload.get("snapshot_id") == "codex-pace-01"
            )
        check("bumped snapshot temp copy preserves payload and changes sequence", ok_bump)
    cmd_file = build_push_command(
        "python", opts, source="codex", mode="once",
        file=Path(r"C:\temp\snap.json"),
    )
    check("push command passes --file when supported",
          "--file" in cmd_file and "snap.json" in " ".join(cmd_file), str(cmd_file))

    # 5) CLI parse / output paths / source detection.
    args_st = parse_args(["--self-test"])
    check("parse --self-test", args_st.self_test is True and args_st.live_expiry_wait > 15.0)
    args_q = parse_args(["--quick", "--device", "--skip-live-expiry", "--tag", "unit"])
    check("parse --quick --skip-live-expiry", args_q.quick is True and args_q.skip_live_expiry is True)
    check("default output root v0.6", DEFAULT_OUT_ROOT.name == "v0.6"
          and DEFAULT_OUT_ROOT.parent.name == "firmware"
          and resolve_output(argparse.Namespace(out=None, tag="unit")) == (DEFAULT_OUT_ROOT / "unit").resolve())
    det = detect_v06_source(Path(r"C:\nonexistent-token-dial-project"))
    check("detect_v06_source missing project", det["supported"] is False and det["markers"] == [])

    # 6) Mock ABOUT E2E navigation (probe-verified, fixed classifier).
    with tempfile.TemporaryDirectory(prefix="qa_v06_selftest_") as tmp:
        tmp_path = Path(tmp)
        d = MockTokenDialDriverV06(tmp_path / "about", initial={
            "screen": "main", "lang": "en", "hub_row": 0, "phase_idx": 0,
        })
        flow = V06DeviceFlow(
            d, out=tmp_path / "about", logs_dir=tmp_path / "about" / "logs",
            logger=_NullLogger(), args=_mock_args_v06(), result=_mock_result_v06(),
        )
        info = step_about_en_v06(flow)
        check("mock ABOUT EN E2E (fixed nav + probe classifier)",
              info.get("errors") == [] and d.state["screen"] == "subpage"
              and d.state["subpage"] == "system" and d.state["sub_row"] == 3
              and (tmp_path / "about" / "about.png").is_file()
              and flow.result["capture_checks"]["about.png"]["screen"] == "about"
              and flow.result["capture_checks"]["about.png"]["lang"] == "en"
              and flow.result.get("about", {}).get("enter_system", {}).get("ok") is True
              and len(info.get("enter_system", {}).get("hub_row4_probe", {})) > 0,
              str(info.get("errors")))
        info_zh = step_about_zh_v06(flow)
        check("mock ABOUT ZH E2E (row0 language toggle -> ABOUT ZH)",
              info_zh.get("errors") == [] and d.state["lang"] == "zh"
              and flow.result["capture_checks"]["about_zh.png"]["screen"] == "about"
              and flow.result["capture_checks"]["about_zh.png"]["lang"] == "zh"
              and d.state["screen"] == "subpage" and d.state["sub_row"] == 3,
              str(info_zh.get("errors")))

        # Mock: pre-v0.6 about classifier would have failed; verify failure honesty
        # when a wrong 2-row subpage is shown (pair frame probe rejected).
        bad_probe = {
            "screen": "subpage", "kind": "subpage", "features": f_ap if 'f_ap' in locals() else {},
            "rgb": a_pair if 'a_pair' in locals() else b"",
        }
        if 'f_ap' in locals():
            bad_ev = _about_eval_from_probe(bad_probe, expect_lang="en", expect_topbar="demo")
            check("ABOUT step evaluation rejects 2-row PAIR frame",
                  not bad_ev["ok"] and any("screen=subpage" in e for e in bad_ev["errors"]),
                  str(bad_ev["errors"]))

    failed_results = [r for r in results if not r[1]]
    print(f"\n[{'OK' if not failed_results else 'FAIL'}] self-test: "
          f"{len(results) - len(failed_results)}/{len(results)} passed")
    return 0 if not failed_results else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Token Dial v0.6 QA harness: fixed ABOUT navigation, LIVE "
                    "acceptance via D4 push_device, v0.5 regression matrix, host "
                    "replays and image analysis.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  python tools/qa_v06.py --self-test\n"
               "  python tools/qa_v06.py --device --host --tag final\n"
               "  python tools/qa_v06.py --device --quick --tag quick\n"
               "  python tools/qa_v06.py --device --skip-live-expiry --tag fast\n"
               "  python tools/qa_v06.py --host --replay all --tag host-check\n"
               "  python tools/qa_v06.py --analyze --out evidence/firmware/v0.6/final\n"
               "\nDevices with app_version < 0.6 are skipped as expected-unsupported\n"
               "unless --force-v06 is passed. No restart, flash or direct serial access\n"
               "is performed; cleanup only stops this run's own Gateway client PID tree.\n",
    )
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--out", type=Path, default=None, help="output evidence directory")
    target.add_argument("--tag", default=None, help="output under evidence/firmware/v0.6/<tag>")
    parser.add_argument("--device", action="store_true", help="run v0.6 device flow")
    parser.add_argument("--host", action="store_true", help="run host simulator + six replays")
    parser.add_argument("--analyze", action="store_true", help="analyze PNGs and write analysis.json + summary.md")
    parser.add_argument("--self-test", action="store_true", help="run static + mock unit tests only")
    parser.add_argument("--skip-device", action="store_true", help="skip device operations even if implied")
    parser.add_argument("--quick", action="store_true",
                        help="device: only start align + MAIN baseline + ABOUT + LIVE + final (skip full v0.5 matrix)")
    parser.add_argument("--force-v06", action="store_true",
                        help="run v0.6 device flow even if app_version < 0.6.0")
    parser.add_argument("--no-about-zh", action="store_true", help="skip optional Chinese ABOUT capture")
    parser.add_argument("--zh-detail", action="store_true", help="also capture optional detail_log_zh.png")
    parser.add_argument("--skip-nvs", action="store_true", help="skip optional in-session prefs persistence check")
    parser.add_argument("--skip-live-expiry", action="store_true",
                        help="skip dedicated live_expired_demo.png wait/capture (final step still waits for DEMO)")
    parser.add_argument("--live-expiry-wait", type=float, default=16.5,
                        help="seconds to wait after last push before checking DEMO fallback (default 16.5; must exceed 15s)")
    parser.add_argument("--live-settle", type=float, default=1.0,
                        help="seconds to wait after initial push before live_codex.png (default 1.0)")
    parser.add_argument("--live-heartbeat-count", type=int, default=3,
                        help="heartbeat pushes after initial packet (default 3)")
    parser.add_argument("--live-heartbeat-interval", type=float, default=1.0,
                        help="seconds between heartbeat pushes (default 1.0)")
    parser.add_argument("--live-source", choices=["codex", "claude", "opencode"], default="codex",
                        help="D4 push_device --source for LIVE acceptance (default codex)")
    parser.add_argument("--subpage-next-swipe", choices=["auto", "down", "up"], default="auto",
                        help=argparse.SUPPRESS)
    parser.add_argument("--force-v05", action="store_true", help=argparse.SUPPRESS)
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
                        help="seconds after each gesture (default 1.2)")
    parser.add_argument("--gateway-timeout", type=float, default=45.0)
    parser.add_argument("--device-timeout", type=float, default=25.0)
    parser.add_argument("--cleanup-wait", type=float, default=42.0)
    parser.add_argument("--host-timeout", type=float, default=300.0)
    parser.add_argument("--long-press-hold", type=float, default=0.95,
                        help="wall-clock hold between raw pointer phase0 down/phase2 up")
    parser.add_argument("--hold-settle", type=float, default=0.7,
                        help="seconds after raw pointer up before next probe/capture")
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
    args.workspace = workspace
    args.rel_project = rel_project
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

    logger.info(f"Token Dial v0.6 QA harness v{VERSION} -> {out}")
    logger.info(
        f"workspace={workspace} project={rel_project} modes="
        f"device={do_device} host={do_host} analyze={do_analyze} quick={args.quick} "
        f"skip_live_expiry={args.skip_live_expiry}"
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
        "push_device_script": str(DEFAULT_PUSH_SCRIPT),
        "push_device_present": DEFAULT_PUSH_SCRIPT.is_file(),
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
                device_result = run_device_v06(
                    args, out, workspace, project, rel_project, env, python_exe,
                    iris_python, iris_script, logger,
                )
        if do_host:
            try:
                host_result = q4.run_host_mode_v04(
                    args, out, workspace, project, rel_project, env, python_exe, logger
                )
                host_result["feature_detection_v06"] = detect_v06_source(project)
                main_rec = host_result.get("main") or {}
                render_ms = main_rec.get("host_render_ms")
                target_ok = render_ms is not None and render_ms <= 1.0
                host_result["v06_render_target_ms"] = 1.0
                host_result["v06_render_target_ok"] = target_ok
                v06_warnings: list[str] = []
                if not target_ok:
                    v06_warnings.append(
                        f"host_render_ms={render_ms} exceeds v0.6 target 1.0ms (recorded, non-fatal)"
                    )
                    logger.warn(v06_warnings[-1])
                host_result["v06_warnings"] = v06_warnings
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
                analysis_result = run_analysis_v06(out, args.reference_image, logger)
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
                "quick": bool(device_result.get("quick")),
                "screenshots": len(device_result.get("screenshots") or []),
                "missing_required_screenshots": device_result.get("missing_required_screenshots") or [],
                "steps": len(device_result.get("steps") or []),
                "failed_steps": [s.get("name") for s in (device_result.get("steps") or []) if not s.get("ok")],
                "gestures": len(device_result.get("gesture_log") or []),
                "raw_long_presses": len(device_result.get("raw_long_presses") or []),
                "probes": len(device_result.get("probes") or []),
                "failures": device_result.get("failures") or [],
                "warnings": device_result.get("warnings") or [],
                "safety_zone_violations": device_result.get("safety_zone_violations") or [],
                "about": {
                    "ok": (device_result.get("about") or {}).get("errors") == [],
                    "errors": (device_result.get("about") or {}).get("errors") or [],
                } if device_result.get("about") else None,
                "about_zh": {
                    "ok": (device_result.get("about_zh") or {}).get("errors") == [],
                    "errors": (device_result.get("about_zh") or {}).get("errors") or [],
                } if device_result.get("about_zh") else None,
                "live": {
                    "activated": (device_result.get("live") or {}).get("activated"),
                    "restored_demo": (device_result.get("live") or {}).get("restored_demo"),
                    "ok": (device_result.get("live") or {}).get("ok"),
                    "errors": (device_result.get("live") or {}).get("errors") or [],
                    "codex_checks": ((device_result.get("live") or {}).get("codex_eval") or {}).get("checks"),
                    "heartbeat_checks": ((device_result.get("live") or {}).get("heartbeat_eval") or {}).get("checks"),
                    "expiry_checks": ((device_result.get("live") or {}).get("expiry_eval") or {}).get("checks"),
                } if device_result.get("live") else None,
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
                "v06_render_target_ok": host_result.get("v06_render_target_ok"),
                "v06_warnings": host_result.get("v06_warnings") or [],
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
            + (" --quick" if args.quick else "")
            + (" --skip-live-expiry" if args.skip_live_expiry else "")
            + (f" --replay {args.replay}" if args.replay and args.replay != "all" else "")
            + (" --force-v06" if args.force_v06 else "")
        ).strip()
        run_report = {
            "tool": "token_dial/tools/qa_v06.py",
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
                "quick": bool(args.quick),
                "skip_live_expiry": bool(args.skip_live_expiry),
                "live_expiry_wait": args.live_expiry_wait,
                "live_settle": args.live_settle,
                "live_heartbeat_count": args.live_heartbeat_count,
                "live_heartbeat_interval": args.live_heartbeat_interval,
                "live_source": args.live_source,
                "force_v06": bool(args.force_v06),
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
        summary = build_summary_md_v06(analysis_result, device_result, host_result, run_report)
        (out / "summary.md").write_text(summary, encoding="utf-8")
        logger.info(
            f"run finished in {elapsed}s ok={run_ok} "
            f"device={(device_summary or {}).get('status')} host={(host_summary or {}).get('status')}"
        )
        logger.close()
    return 0 if run_report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
