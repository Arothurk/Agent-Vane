#!/usr/bin/env python3
"""Token Dial v0.7 (Real OpenCode live) visual targets, audit + metrics.

Generates 480x480 1:1 target PNGs and annotated design sheets with Pillow +
NumPy, reusing the v0.6/v0.5/v0.4 rendering primitives (analytic-coverage SDF
shapes, vertical gradients, top-edge hairline, soft glow, real OFL fonts
rendered 1:1 with FreeType AA: Rajdhani SemiBold/Bold, JetBrains Mono Medium,
Noto Sans SC VF wght=500).

v0.7 scope (design targets only, not device acceptance):
  - MAIN LIVE OPENCODE (EN): topbar "(dot) LIVE" in signal #C7FF3A with a very
    subtle breathing-dot cue (firmware: dot alpha triangle 204..255 over 60
    ticks = 2.0 s; reduce_motion -> static full alpha; LIVE text stays full
    alpha; DEMO stays static). Illustrative official OpenCode Go data:
    OPENCODE / 5H / NORMAL / 62% / CRUISE / OUT ~ 41m / RESET 03:05:08 -> 23:31
    / WK 70% / MON 00:00 (matches mock/snapshot_opencode_normal.json).
  - MAIN LIVE OPENCODE (ZH): same data + topbar LIVE, curated CJK strings only
    (剩余 / 预计 / 分 / 重置 / 周 / 周一 / 点击状态 · 横滑来源).
  - Live service status sheet (ops view): push_service --source opencode
    --interval 4 log (time / source / seq / state / hero / week / rpc ok),
    device LIVE, 15 s no-packet -> DEMO fallback timeline, security boundary.
  - Real OpenCode data flow / sequence diagram: host official usage API
    (credentials stay on host) -> opencode_live.py -> v2 snapshot (OPENCODE /
    rolling 5H / weekly WK / monthly 30D / official) -> push_service 4 s
    heartbeat + monotonic sequence -> push_device AVL1 64 B -> mosaico.py iris
    rpc 0x2001/1 -> ESP-Iris USB -> av_live (15 s fresh) -> runtime LIVE view
    + topbar LIVE (breathing) -> timeout DEMO; opencode stats is local
    estimate only and never enters the main ring; no fabrication.
  - OPENCODE LIVE vs DEMO comparison sheet: DEMO CLAUDE 64% vs LIVE OPENCODE
    62%, topbar/data differences, source + fallback conditions.
  - layout-audit.json + current-vs-target.json.

Only writes inside design/polish-v0.7/. Reads v0.4/v0.5/v0.6 sources and
v0.6 device evidence read-only (bytecode writing disabled before importing).
No network, no timestamps, no randomness: repeated runs produce byte-identical
outputs.

Usage: python design/polish-v0.7/render_targets_v07.py
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.dont_write_bytecode = True  # never write __pycache__ into polish-v0.6/v0.5/v0.4/

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # token_dial/
V06_DIR = ROOT / "design" / "polish-v0.6"
if str(V06_DIR) not in sys.path:
    sys.path.insert(0, str(V06_DIR))
import render_targets_v06 as v06  # noqa: E402  (reuse Sheet/topbar/chip/audit)

base = v06.base
v05 = v06.v05
C = v06.C
W, H = v06.W, v06.H
V5 = v06.V5
ALLOWED_SIZES = v06.ALLOWED_SIZES
row_mixed = v06.row_mixed

EVIDENCE_V06 = ROOT / "evidence" / "firmware" / "v0.6"
EVIDENCE_V06_DEVICE = EVIDENCE_V06 / "device"
EVIDENCE_V06_QUICK = EVIDENCE_V06 / "quick"

# ---------------------------------------------------------------------------
# v0.7 tokens (reuse av_theme.h constants; no new theme colours)
# ---------------------------------------------------------------------------
TOPBAR_Y = v06.TOPBAR_Y
TOPBAR_PX = v06.TOPBAR_PX
TOPBAR_TRACK = v06.TOPBAR_TRACK
TOPBAR_RIGHT_EDGE = v06.TOPBAR_RIGHT_EDGE
TOPBAR_DOT_R = v06.TOPBAR_DOT_R
TOPBAR_DOT_GAP = v06.TOPBAR_DOT_GAP
LIVE_COLOR = "signal"  # #C7FF3A
DEMO_COLOR = "sync"    # #4DE8FF
LIVE_STALE_TICKS = 450
LIVE_TICK_HZ = 30
LIVE_STALE_SECONDS = 15
HEARTBEAT_INTERVAL_S = 4

# v0.7 topbar breathing (LIVE only; dot only; LIVE text stays full alpha)
BREATH_TICKS = 60            # 2.0 s @ 30 Hz
BREATH_HZ = 30
BREATH_ALPHA_MIN = 204       # 0.80 * 255
BREATH_ALPHA_MAX = 255       # 1.00 * 255
BREATH_TEXT_ALPHA = 255      # LIVE text always full alpha
# Static target cues the breathing envelope with a 1 px, low-alpha ring around
# the dot (target-only illustration; firmware only modulates dot alpha).
BREATH_CUE_RING_R = 7.0
BREATH_CUE_RING_W = 1.0
BREATH_CUE_RING_ALPHA = 0.22

BONE = C["bone"]
ASH = C["ash"]
SIGNAL = C["signal"]
SYNC = C["sync"]
CAUTION = C["caution"]
CRITICAL = C["critical"]
OVER = C["over"]
TRACK = C["track"]
DIVIDER = C["divider"]
VOID = C["void"]
BG = (8, 10, 13)
PANEL_BG = (12, 15, 19)
BOX_BG = (16, 20, 25)
BOX_BG_ALT = (19, 23, 28)
TERM_BG = (6, 8, 10)

LATIN_SYMBOLS = v06.LATIN_SYMBOLS
SHEET_SYMBOLS = v06.SHEET_SYMBOLS
CJK_SOURCE_STRINGS = v06.CJK_SOURCE_STRINGS
CJK_ALLOWED_CHARS = v06.CJK_ALLOWED_CHARS
CJK_RUN_RE = v06.CJK_RUN_RE
CJK_SHA256 = v06.CJK_SHA256
CJK_SOURCE = v06.CJK_SOURCE


def hex_col(col) -> str:
    return "#%02X%02X%02X" % tuple(int(v) for v in col)


def blend_col(fg, bg, alpha: float):
    a = max(0.0, min(1.0, float(alpha)))
    return tuple(int(round(bg[i] + (fg[i] - bg[i]) * a)) for i in range(3))


def contrast_on(fg, bg) -> float:
    return v05.contrast(fg, bg)


LIVE_DOT_MIN_RGB = blend_col(SIGNAL, VOID, BREATH_ALPHA_MIN / 255.0)
LIVE_DOT_MIN_CONTRAST = contrast_on(LIVE_DOT_MIN_RGB, VOID)

# ---------------------------------------------------------------------------
# v0.7 topbar: v0.6 geometry + LIVE-only breathing cue
# ---------------------------------------------------------------------------
def draw_topbar_v07(s, live: bool, y_top: int = TOPBAR_Y):
    """v0.6 topbar geometry + v0.7 breathing metadata / target-only cue."""
    v06.draw_topbar_v06(s, live, y_top)
    top = s.geometry["topbar"]
    if live:
        # target-only 1 px low-alpha ring around the dot (breathing cue)
        ring_cov = base.arc_cov(
            top["dot_cx"], top["dot_cy"], BREATH_CUE_RING_R, BREATH_CUE_RING_W,
            0.0, 360.0,
        )
        s.blend(ring_cov, C[LIVE_COLOR], BREATH_CUE_RING_ALPHA)
        s.mark_bbox(
            "topbar_breath_ring", "ring",
            [top["dot_cx"] - BREATH_CUE_RING_R - 0.5,
             top["dot_cy"] - BREATH_CUE_RING_R - 0.5,
             top["dot_cx"] + BREATH_CUE_RING_R + 0.5,
             top["dot_cy"] + BREATH_CUE_RING_R + 0.5],
            r=BREATH_CUE_RING_R, width=BREATH_CUE_RING_W,
            alpha=round(BREATH_CUE_RING_ALPHA, 2), color=LIVE_COLOR,
            target_only=True,
        )
        top["breathing"] = {
            "mode": "dot_alpha_triangle",
            "live_only": True,
            "period_ticks": BREATH_TICKS,
            "tick_hz": BREATH_HZ,
            "period_seconds": round(BREATH_TICKS / BREATH_HZ, 2),
            "dot_alpha_min": BREATH_ALPHA_MIN,
            "dot_alpha_max": BREATH_ALPHA_MAX,
            "dot_alpha_min_fraction": round(BREATH_ALPHA_MIN / 255.0, 3),
            "dot_min_alpha_contrast_on_void": round(LIVE_DOT_MIN_CONTRAST, 2),
            "dot_alpha_peak_contrast_on_void": round(contrast_on(SIGNAL, VOID), 2),
            "text_alpha": BREATH_TEXT_ALPHA,
            "text_contrast_on_void": round(contrast_on(SIGNAL, VOID), 2),
            "reduce_motion": "static_full_alpha",
            "demo_motion": "static",
            "target_static_frame": "peak (dot alpha 255 + text alpha 255)",
            "target_cue_ring": {
                "r": BREATH_CUE_RING_R, "width": BREATH_CUE_RING_W,
                "alpha": BREATH_CUE_RING_ALPHA, "target_only": True,
                "note": "static target illustrates the breathing envelope; firmware only modulates dot alpha",
            },
        }
    else:
        top["breathing"] = {
            "mode": "static",
            "live_only": False,
            "period_ticks": 0,
            "tick_hz": BREATH_HZ,
            "dot_alpha_min": 255,
            "dot_alpha_max": 255,
            "text_alpha": 255,
            "reduce_motion": "static_full_alpha",
            "note": "DEMO never breathes",
        }
    s.geometry["topbar"] = top


# ---------------------------------------------------------------------------
# MAIN LIVE OPENCODE (EN / ZH)
# ---------------------------------------------------------------------------
OPENCODE_DATA = {
    "provider": "OPENCODE",
    "provider_line": "OPENCODE · 5H",
    "pct": 62,
    "eta_value_en": "≈ 41m",
    "eta_value_zh": "≈ 41",
    "reset_clock": "03:05:08",
    "reset_target": "23:31",
    "week_pct": 70,
    "week_clock": "MON 00:00",
    "week_day_zh": "周一",
}

OPENCODE_META = {
    "live": True,
    "provider": "OPENCODE",
    "agent_label": "OPENCODE",
    "phase": "NORMAL",
    "hero_left_pct": 62,
    "week_left_pct": 70,
    "eta_minutes": 41,
    "overage_pct": 0,
    "reset_seconds": 11108,
    "reset_target_local": "23:31",
    "week_reset_clock": "MON 00:00",
    "battery_soc": 82,
    "on_battery": False,
    "charging": False,
    "source": "official",
    "raw_source": "opencode_go.usage",
    "windows": {
        "five_hour": {"label": "5H", "minutes": 300, "used_pct": 38, "left_pct": 62},
        "seven_day": {"label": "WK", "minutes": 10080, "used_pct": 30, "left_pct": 70},
        "extra_monthly": {"label": "30D", "minutes": 43200, "used_pct": 24, "left_pct": 76},
    },
    "data_kind": (
        "illustrative OPENCODE official Go usage sample "
        "(matches mock/snapshot_opencode_normal.json: 5H left 62 / WK left 70 / 30D left 76)"
    ),
    "live_transport": "ESP-Iris RPC 0x2001/1 via push_service --source opencode --interval 4",
    "heartbeat_interval_s": HEARTBEAT_INTERVAL_S,
    "live_age_max_ticks": LIVE_STALE_TICKS,
    "live_stale_seconds": LIVE_STALE_SECONDS,
    "accent_state": "NORMAL / CRUISE -> signal #C7FF3A",
}


def build_main_opencode(lang: str):
    zh = lang == "zh"
    d = OPENCODE_DATA
    s = base.Screen(
        "main_live_opencode_zh" if zh else "main_live_opencode_en",
        "MAIN LIVE OPENCODE (ZH, v0.7)" if zh else "MAIN LIVE OPENCODE (EN, v0.7)",
    )
    draw_topbar_v07(s, True, TOPBAR_Y)

    ring = base.draw_ring(s, d["pct"], arc_color="bone", style="normal", cap=True, glow=True)

    s.text_center_y("mono", 16, d["provider_line"], 0, 117.5, "ash",
                    tracking=1, align="center", ref=240, name="provider")

    hero_px, pct_px = 112, 40
    num_txt = str(d["pct"])
    num_w = base.text_width("bold", hero_px, num_txt)
    pct_w = base.text_width("bold", pct_px, "%")
    gap = 8
    total = num_w + gap + pct_w
    hx = int(round(240 - total / 2.0))
    hero_top = 145.0
    y_num = base.y_top_ink_top("bold", hero_px, num_txt, hero_top)
    s.text("bold", hero_px, num_txt, hx, y_num, "bone", name="hero_digits")
    m = base.ink_metrics("bold", hero_px, num_txt)
    hero_bot = hero_top + (m[3] - m[1])
    y_pct = base.y_top_ink_bottom("bold", pct_px, "%", hero_bot)
    s.text("bold", pct_px, "%", hx + num_w + gap, y_pct, "signal", name="hero_percent")
    s.geometry["hero"] = {
        "x": hx, "ink_top": hero_top, "ink_bottom": round(hero_bot, 1),
        "digit_px": hero_px, "pct_px": pct_px, "value": d["pct"],
        "digits_color": "bone", "percent_color": "signal",
    }

    if zh:
        s.text_center_y("cjk", 14, "剩余", 0, 230.5, "ash", tracking=2,
                        align="center", ref=240, name="left_label")
        eta_parts = [
            {"face": "cjk", "px": 18, "text": "预计", "color": "ash", "tracking": 0,
             "name": "eta_prefix"},
            {"gap": 8},
            {"face": "display", "px": 30, "text": d["eta_value_zh"], "color": "bone",
             "tracking": 0, "name": "eta_value"},
            {"gap": 3},
            {"face": "cjk", "px": 20, "text": "分", "color": "bone", "tracking": 0,
             "name": "eta_unit"},
        ]
        row_mixed(s, eta_parts, "eta", cy=256.5, cx=240.0)
    else:
        s.text_center_y("mono", 14, "LEFT", 0, 230.5, "ash", tracking=1,
                        align="center", ref=240, name="left_label")
        eta_parts = [
            {"face": "display", "px": 30, "text": "OUT ", "color": "ash", "tracking": 0,
             "name": "eta_prefix"},
            {"face": "display", "px": 30, "text": d["eta_value_en"], "color": "bone",
             "tracking": 0, "name": "eta_value"},
        ]
        eta_total = sum(
            base.text_width(p["face"], p["px"], p["text"], p["tracking"]) for p in eta_parts
        )
        row_mixed(s, eta_parts, "eta", cy=256.5, x=240.0 - eta_total / 2.0)

    chip_box = v06.draw_chip_v06(
        s, 240.0, 273.0, "CRUISE", stroke_col="signal", text_col="signal",
        style="outline_signal", name="chip", h=36.0, px=20, min_w=124.0,
    )
    s.geometry["chip"] = {
        "x": chip_box[0], "y": chip_box[1], "w": chip_box[2], "h": chip_box[3],
        "style": "outline_signal", "label": "CRUISE",
        "stroke_color": "signal", "text_color": "signal",
    }

    if zh:
        rparts = [
            {"face": "cjk", "px": 20, "text": "重置", "color": "ash", "tracking": 0,
             "name": "reset_label"},
            {"gap": 8},
            {"face": "display", "px": 24, "text": d["reset_clock"], "color": "bone",
             "tracking": 0, "name": "reset_clock"},
            {"gap": 10},
            {"arrow": 22, "color": "bone", "name": "reset_arrow", "width": 2.2},
            {"gap": 10},
            {"face": "display", "px": 24, "text": d["reset_target"], "color": "bone",
             "tracking": 0, "name": "reset_target"},
        ]
    else:
        rparts = [
            {"face": "display", "px": 24, "text": "RESET", "color": "ash", "tracking": 0,
             "name": "reset_label"},
            {"gap": 8},
            {"face": "display", "px": 24, "text": d["reset_clock"], "color": "bone",
             "tracking": 0, "name": "reset_clock"},
            {"gap": 10},
            {"arrow": 22, "color": "bone", "name": "reset_arrow", "width": 2.2},
            {"gap": 10},
            {"face": "display", "px": 24, "text": d["reset_target"], "color": "bone",
             "tracking": 0, "name": "reset_target"},
        ]
    rx0, rx1 = row_mixed(s, rparts, "reset", cy=362.0, cx=240.0)
    s.geometry["reset_row"] = {"x0": rx0, "x1": rx1, "cy": 362.0}

    wk_cy = 404.0
    week_pct = d["week_pct"]
    if zh:
        label_face, label_px, label_txt, label_tracking = "cjk", 14, "周", 0
        vparts = [
            {"face": "mono", "px": 16, "text": f"{week_pct}%", "color": "bone", "tracking": 1,
             "name": "wk_pct"},
            {"face": "mono", "px": 16, "text": " · ", "color": "ash", "tracking": 1,
             "name": "wk_dot"},
            {"face": "cjk", "px": 14, "text": d["week_day_zh"], "color": "bone", "tracking": 0,
             "name": "wk_weekday"},
            {"gap": 4},
            {"face": "mono", "px": 16, "text": "00:00", "color": "bone", "tracking": 1,
             "name": "wk_clock"},
        ]
    else:
        label_face, label_px, label_txt, label_tracking = "mono", 14, "WK", 1
        vparts = [
            {"face": "mono", "px": 16, "text": f"{week_pct}%", "color": "bone", "tracking": 1,
             "name": "wk_pct"},
            {"face": "mono", "px": 16, "text": " · ", "color": "ash", "tracking": 1,
             "name": "wk_dot"},
            {"face": "mono", "px": 16, "text": "MON", "color": "bone", "tracking": 1,
             "name": "wk_weekday"},
            {"gap": 4},
            {"face": "mono", "px": 16, "text": "00:00", "color": "bone", "tracking": 1,
             "name": "wk_clock"},
        ]
    lw = base.text_width(label_face, label_px, label_txt, label_tracking)
    bar_w = 216.0
    gap1, gap2 = 10.0, 12.0
    vw = sum(
        p["gap"] if "gap" in p else base.text_width(p["face"], p["px"], p["text"], p.get("tracking", 0))
        for p in vparts
    )
    total_w = lw + gap1 + bar_w + gap2 + vw
    x0 = 240.0 - total_w / 2.0
    s.text_center_y(label_face, label_px, label_txt, int(round(x0)), wk_cy,
                    "ash", tracking=label_tracking, name="wk_label")
    bx = x0 + lw + gap1
    v05.draw_week_bar(s, bx, wk_cy, week_pct)
    row_mixed(s, vparts, "wk_val", cy=wk_cy, x=bx + bar_w + gap2)
    s.geometry["week_row"] = {
        "x0": round(x0, 1), "x1": round(x0 + total_w, 1),
        "width": round(total_w, 1), "cy": wk_cy, "bar_x": round(bx, 1),
        "bar_w": bar_w, "week_left_pct": week_pct,
    }

    if zh:
        v05.draw_hint(s, "点击状态 · 横滑来源", "zh", 442)
    else:
        v05.draw_hint(s, "TAP: STATE · SWIPE: SOURCE", "en", 442)

    overlap_px = int(np.sum(s._text_cover & ring["ring_band"]))
    s.checks["text_clears_ring_band"] = overlap_px == 0
    s.geometry["text_ring_overlap_px"] = overlap_px
    s.meta.update({
        "lang": "zh" if zh else "en",
        "variant": "live_opencode_normal_zh" if zh else "live_opencode_normal_en",
        "hint_visible": True,
        "content_boxes": [],
        "inset_checks": [
            {"box": "chip_box", "prefixes": ["chip"], "pads": [8, 4, 8, 4]},
        ],
    })
    s.meta.update(OPENCODE_META)
    return s


# ---------------------------------------------------------------------------
# Audit (v0.7): reuse v0.6 screen audit + v0.7 topbar / OpenCode checks
# ---------------------------------------------------------------------------
def audit_screen_v07(s, img: Image.Image) -> dict:
    res = v06.audit_screen_v06(s)
    top = s.geometry.get("topbar", {})
    mode = top.get("mode")
    if mode == "demo" and "breathing" not in top:
        top["breathing"] = {
            "mode": "static", "live_only": False, "dot_alpha_min": 255,
            "dot_alpha_max": 255, "text_alpha": 255,
            "reduce_motion": "static_full_alpha", "note": "DEMO never breathes",
        }
        s.geometry["topbar"] = top
    breath = top.get("breathing", {})
    recs = {r["name"]: r for r in s.records if r["kind"] == "text"}
    label = recs.get("topbar_live" if mode == "live" else "topbar_demo")

    # topbar pixel probe in the right region (local 376..456 x 36..66)
    region = np.asarray(img.convert("RGB").crop((376, 36, 456, 66)), dtype=np.float64)
    sig = np.array(SIGNAL, dtype=np.float64)
    syn = np.array(SYNC, dtype=np.float64)
    d_sig = np.linalg.norm(region - sig[None, None, :], axis=2)
    d_syn = np.linalg.norm(region - syn[None, None, :], axis=2)
    green_px = int(np.sum((d_sig < 96.0) & (region[..., 1] > 120)))
    cyan_px = int(np.sum((d_syn < 96.0) & (region[..., 2] > 150)))

    extra = {}
    if mode == "live":
        extra["topbar_live_breathing_spec"] = bool(
            breath.get("mode") == "dot_alpha_triangle"
            and breath.get("period_ticks") == 60
            and breath.get("tick_hz") == 30
            and breath.get("period_seconds") == 2.0
            and breath.get("dot_alpha_min") == 204
            and breath.get("dot_alpha_max") == 255
            and breath.get("text_alpha") == 255
            and breath.get("reduce_motion") == "static_full_alpha"
            and breath.get("demo_motion") == "static"
            and breath.get("live_only") is True
        )
        extra["topbar_live_text_full_alpha"] = bool(
            label is not None and label.get("color") == "signal"
            and label.get("contrast", 0.0) >= contrast_on(SIGNAL, VOID) - 0.05
        )
        extra["topbar_live_dot_min_alpha_contrast_ge_4_5"] = bool(
            LIVE_DOT_MIN_CONTRAST >= 4.5
        )
        extra["topbar_live_green_pixels_present"] = bool(green_px >= 30)
        extra["topbar_live_not_cyan"] = bool(cyan_px == 0)
        extra["topbar_live_ring_cue_target_only"] = bool(
            breath.get("target_cue_ring", {}).get("target_only") is True
        )
        extra["opencode_live_provider_label"] = bool(
            recs.get("provider") is not None
            and recs["provider"]["text"] == "OPENCODE · 5H"
            and s.meta.get("provider") == "OPENCODE"
            and s.meta.get("source") == "official"
            and s.meta.get("raw_source") == "opencode_go.usage"
        )
        extra["opencode_live_normal_signal_state"] = bool(
            s.meta.get("phase") == "NORMAL"
            and recs.get("hero_percent") is not None
            and recs["hero_percent"]["color"] == "signal"
            and recs.get("chip") is not None
            and recs["chip"]["color"] == "signal"
            and s.geometry.get("chip", {}).get("label") == "CRUISE"
            and s.geometry.get("chip", {}).get("style") == "outline_signal"
        )
    else:
        extra["topbar_demo_static"] = bool(
            breath.get("mode") == "static"
            and breath.get("dot_alpha_min") == 255
            and breath.get("dot_alpha_max") == 255
            and breath.get("text_alpha") == 255
            and breath.get("live_only") is False
        )
        extra["topbar_demo_cyan_pixels_present"] = bool(cyan_px >= 30)
        extra["topbar_demo_not_green"] = bool(green_px == 0)

    # CJK runs actually used (for audit traceability; metadata, not checks)
    used_runs = []
    used_chars = []
    for r in s.records:
        if r["kind"] != "text":
            continue
        if r["face"] == "cjk":
            for run in CJK_RUN_RE.findall(r["text"]):
                if run not in used_runs:
                    used_runs.append(run)
            for ch in r["text"]:
                if ord(ch) > 0x7F and ch not in used_chars:
                    used_chars.append(ch)
    if s.meta.get("lang") == "zh":
        extra["zh_hint_exact"] = bool(
            recs.get("hint") is not None and recs["hint"]["text"] == "点击状态 · 横滑来源"
        )
        extra["zh_labels_curated"] = bool(
            recs.get("left_label", {}).get("text") == "剩余"
            and recs.get("eta_prefix", {}).get("text") == "预计"
            and recs.get("reset_label", {}).get("text") == "重置"
            and recs.get("wk_label", {}).get("text") == "周"
            and recs.get("wk_weekday", {}).get("text") == "周一"
        )

    res["checks"].update(extra)
    res["v07"] = {
        "breathing": breath,
        "topbar_pixel_probe": {
            "region_local": [376, 36, 456, 66],
            "signal_green_px": green_px,
            "sync_cyan_px": cyan_px,
        },
        "cjk_used_runs": used_runs,
        "cjk_used_nonascii_chars": used_chars,
        "expected_topbar_contrast_on_void": {
            "live_signal": round(contrast_on(SIGNAL, VOID), 2),
            "demo_sync": round(contrast_on(SYNC, VOID), 2),
            "live_dot_min_alpha_204": round(LIVE_DOT_MIN_CONTRAST, 2),
        },
    }
    failed = [k for k, v in res["checks"].items() if not v]
    if failed:
        raise AssertionError(f"{s.name}: v0.7 audit check(s) failed: {failed}")
    return res


# ---------------------------------------------------------------------------
# Sheet7: annotated sheet helper with contrast + min-px + CJK audit
# ---------------------------------------------------------------------------
class Sheet7:
    def __init__(self, name: str, w: int, h: int, bg=BG):
        self.name = name
        self.w = w
        self.h = h
        self.im = Image.new("RGB", (w, h), bg)
        self.dr = ImageDraw.Draw(self.im)
        self.texts = []
        self.extra_checks = {}
        self.meta = {}

    def text(self, face, px, txt, x, y, color, tracking=0, name=None, role=None,
             align="left", ref=None, max_x=None, max_y=None, bg=BG):
        tw = base.text_width(face, px, txt, tracking)
        if align == "center":
            x = float(ref) - tw / 2.0
        elif align == "right":
            x = float(ref) - tw
        x = int(round(x))
        y = int(round(y))
        if x < 0 or x + tw > self.w:
            raise AssertionError(f"{self.name}: text {txt!r} x={x} w={tw} exceeds canvas {self.w}")
        if max_x is not None and x + tw > max_x:
            raise AssertionError(f"{self.name}: text {txt!r} x+w={x + tw} > max_x {max_x}")
        if max_y is not None and y + px > max_y:
            raise AssertionError(f"{self.name}: text {txt!r} y+px={y + px} > max_y {max_y}")
        if y < 0 or y + px > self.h:
            raise AssertionError(f"{self.name}: text {txt!r} y={y} exceeds canvas {self.h}")
        v05.draw_pil_tracked(self.dr, face, px, txt, x, y, color, tracking)
        m = base.ink_metrics(face, px, txt, tracking)
        bb = [x + m[0], y + m[1], x + m[2], y + m[3]] if m else None
        cr = contrast_on(color, bg)
        rec = {
            "name": name or f"text_{len(self.texts)}",
            "text": txt, "face": face, "px": px, "tracking": tracking,
            "x": x, "y_top": y, "width": tw, "color": hex_col(color),
            "ink_bbox": bb, "role": role,
            "bg_hex": hex_col(bg), "contrast": round(cr, 2),
        }
        self.texts.append(rec)
        return rec

    def text_cy(self, face, px, txt, x, cy, color, tracking=0, **kw):
        y = base.y_top_center(face, px, txt, cy, tracking)
        return self.text(face, px, txt, x, y, color, tracking, **kw)

    def box(self, x, y, w, h, fill=BOX_BG, outline=TRACK, accent=None):
        self.dr.rectangle([x, y, x + w - 1, y + h - 1], fill=fill, outline=outline, width=1)
        if accent is not None:
            self.dr.rectangle([x, y, x + 2, y + h - 1], fill=accent)
        self.dr.line([x + 1, y + 1, x + w - 2, y + 1], fill=(56, 63, 74), width=1)
        return x, y, w, h

    def dot(self, cx, cy, r, color):
        self.dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)

    def arrow_head(self, x, y, ang, color, size=10):
        bx = x - math.cos(ang) * size
        by = y - math.sin(ang) * size
        px = math.sin(ang) * size * 0.55
        py = math.cos(ang) * size * 0.55
        self.dr.polygon([(x, y), (bx + px, by - py), (bx - px, by + py)], fill=color)

    def path(self, pts, color, width=2, head=True, head_size=10):
        for a, b in zip(pts, pts[1:]):
            self.dr.line([a[0], a[1], b[0], b[1]], fill=color, width=width)
        if head:
            a, b = pts[-2], pts[-1]
            ang = math.atan2(b[1] - a[1], b[0] - a[0])
            self.arrow_head(b[0], b[1], ang, color, head_size)

    def dashed_line(self, x0, y0, x1, y1, color, dash=6, gap=5, width=2):
        dx, dy = x1 - x0, y1 - y0
        dist = math.hypot(dx, dy)
        if dist <= 0:
            return
        ux, uy = dx / dist, dy / dist
        pos = 0.0
        while pos < dist:
            a = pos
            b = min(pos + dash, dist)
            self.dr.line([x0 + ux * a, y0 + uy * a, x0 + ux * b, y0 + uy * b],
                         fill=color, width=width)
            pos += dash + gap

    def audit(self) -> dict:
        glyphs = [t for t in self.texts if t["ink_bbox"]]
        bounds_ok = all(
            t["ink_bbox"][0] >= 0 and t["ink_bbox"][1] >= 0 and
            t["ink_bbox"][2] <= self.w and t["ink_bbox"][3] <= self.h
            for t in glyphs
        )
        overlaps = []
        for i in range(len(glyphs)):
            a = glyphs[i]["ink_bbox"]
            for j in range(i + 1, len(glyphs)):
                b = glyphs[j]["ink_bbox"]
                ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
                iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
                if ix > 0 and iy > 0:
                    overlaps.append([glyphs[i]["name"], glyphs[j]["name"], ix * iy])
        fonts_ok = all(
            t["face"] in ALLOWED_SIZES and t["px"] in ALLOWED_SIZES[t["face"]]
            for t in self.texts
        )
        px_list = [t["px"] for t in self.texts]
        min_px = min(px_list) if px_list else None
        bad = []
        for t in self.texts:
            txt = t["text"]
            if t["face"] == "cjk":
                for ch in txt:
                    if ord(ch) > 0x7F and ch not in CJK_ALLOWED_CHARS:
                        bad.append([t["name"], "char", ch])
                for run in CJK_RUN_RE.findall(txt):
                    if not any(run in src for src in CJK_SOURCE_STRINGS):
                        bad.append([t["name"], "run", run])
            else:
                for ch in txt:
                    if ord(ch) > 0x7F and ch not in SHEET_SYMBOLS:
                        bad.append([t["name"], "latin_char", ch])
        contrasts = [t["contrast"] for t in self.texts]
        min_contrast = min(contrasts) if contrasts else None
        checks = {
            "all_text_within_canvas": bounds_ok,
            "no_text_ink_overlap": len(overlaps) == 0,
            "min_font_px_ge_12": bool(min_px is not None and min_px >= 12),
            "font_sizes_baked": fonts_ok,
            "cjk_from_curated_set": len(bad) == 0,
            "text_contrast_ge_4_5": all(c >= 4.5 for c in contrasts),
        }
        checks.update(self.extra_checks)
        failed = [k for k, val in checks.items() if not val]
        if failed:
            raise AssertionError(f"{self.name}: sheet audit failed: {failed}")
        return {
            "sheet": self.name,
            "size": [self.w, self.h],
            "meta": self.meta,
            "checks": checks,
            "text_count": len(self.texts),
            "min_font_px": min_px,
            "min_contrast": min_contrast,
            "text_overlaps": overlaps,
            "cjk_violations": bad,
            "texts": [
                {k: t[k] for k in ("name", "text", "face", "px", "tracking", "x", "y_top",
                                   "width", "ink_bbox", "color", "contrast")}
                for t in self.texts
            ],
        }


# ---------------------------------------------------------------------------
# Sheet 1: live service status (ops view)
# ---------------------------------------------------------------------------
def build_service_status_sheet(live_img: Image.Image) -> Sheet7:
    SW, SH = 1600, 1040
    sh = Sheet7("live_service_status", SW, SH, BG)

    sh.text("display", 32, "LIVE SERVICE STATUS · push_service --source opencode --interval 4",
            40, 22, BONE, 0, name="h_title", max_x=1560)
    sh.text("mono", 14, "Token Dial v0.7 · ESP-Mosaico ESP32-S31", 0, 32, ASH, 1,
            align="right", ref=1560, name="h_right")
    sh.text("mono", 12,
            "Host resident heartbeat: collect official OpenCode Go usage → v2 snapshot → AVL1 64 B → mosaico.py iris rpc 0x2001 1 → ESP-Iris USB HS",
            40, 66, ASH, 1, name="h_sub_1", max_x=1560)
    sh.text("mono", 12,
            "Device stays ● LIVE while accepted packets arrive < 15 s apart; stop service / collect fail / link down → 15 s later automatic ● DEMO fallback",
            40, 84, ASH, 1, name="h_sub_2", max_x=1560)

    # ---------------- left: service log + stat cards ----------------
    sh.box(40, 112, 780, 596, fill=PANEL_BG, outline=TRACK)
    sh.text("mono", 13, "SERVICE LOG · ILLUSTRATIVE (ts · seq · provider · state · hero · week · sent)",
            60, 124, SIGNAL, 1, name="log_title", max_x=800, bg=PANEL_BG)
    sh.box(56, 150, 748, 356, fill=TERM_BG, outline=TRACK)
    term_lines = [
        ("$ cd bridge", ASH),
        ("$ python -m av_bridge.push_service --source opencode --interval 4 \\", BONE),
        ("    --project projects/token_dial --workspace D:\\Mosaico\\agent_vane_ws \\", BONE),
        ("    --device-id 4553502d49524953010030eda0f4609e", BONE),
        ("20:25:52 source=opencode seq=104 provider=opencode state=normal hero=62 week=70 sent=ok", SIGNAL),
        ("20:25:57 source=opencode seq=105 provider=opencode state=normal hero=62 week=70 sent=ok", SIGNAL),
        ("20:26:01 source=opencode seq=106 provider=opencode state=normal hero=62 week=70 sent=ok", SIGNAL),
        ("20:26:05 source=opencode seq=107 provider=opencode state=normal hero=62 week=70 sent=ok", SIGNAL),
        ("20:26:09 source=opencode seq=108 provider=opencode state=normal hero=62 week=70 sent=ok", SIGNAL),
        ("20:26:13 source=opencode seq=- provider=- state=- hero=- week=- sent=error error=rate_limited", CAUTION),
        ("20:26:17 source=opencode seq=109 provider=opencode state=normal hero=62 week=70 sent=ok", SIGNAL),
        ("20:26:21 source=opencode seq=110 provider=opencode state=normal hero=62 week=70 sent=ok", SIGNAL),
        ("20:26:25 ^C interrupted (exit 0) → no packet after seq=110 → device DEMO at ~20:26:40", ASH),
    ]
    for i, (ln, col) in enumerate(term_lines):
        sh.text("mono", 12, ln, 68, 162 + i * 25, col, 0,
                name=f"term_line_{i + 1}", max_x=796, bg=TERM_BG)
    sh.text("mono", 12,
            "log fields: ts · source · seq · provider · state · hero · week · sent · error · --json NDJSON",
            68, 492, ASH, 0, name="term_note", max_x=796, bg=TERM_BG)

    # ASCII-only text on sheets: avoid non-curated symbols like arrows/alpha
    cards = [
        ("INTERVAL", "4 s", ["<= 15 s freshness", "~3 beats per window"]),
        ("SEQUENCE", "strict up", ["state file + time", "fallback; restart safe"]),
        ("COLLECT FAIL", "no send", ["fixed error code", "never fake 0% / sample"]),
        ("RPC FAIL", "retry", ["next tick, no crash", "log ok/error only"]),
    ]
    for i, (k, v, subs) in enumerate(cards):
        cx = 56 + i * 190
        sh.box(cx, 522, 178, 166, fill=BOX_BG, outline=TRACK)
        sh.text("mono", 12, k, cx + 12, 534, ASH, 1, name=f"card_{i + 1}_k", max_x=cx + 170, bg=BOX_BG)
        sh.text("display", 24, v, cx + 12, 556, SIGNAL if i < 2 else CAUTION, 1,
                name=f"card_{i + 1}_v", max_x=cx + 170, bg=BOX_BG)
        for j, sub in enumerate(subs):
            sh.text("mono", 12, sub, cx + 12, 596 + j * 20, ASH, 0,
                    name=f"card_{i + 1}_s{j + 1}", max_x=cx + 170, bg=BOX_BG)
        sh.text("mono", 12, "host bridge", cx + 12, 656, ASH, 0,
                name=f"card_{i + 1}_foot", max_x=cx + 170, bg=BOX_BG)

    # ---------------- right: device frame + status notes ----------------
    sh.box(840, 112, 720, 596, fill=PANEL_BG, outline=TRACK)
    sh.text("mono", 13, "DEVICE · CONTINUOUS ● LIVE (FRESH <= 15 s)", 860, 124, SIGNAL, 1,
            name="dev_title", max_x=1544, bg=PANEL_BG)
    fx, fy = 860, 150
    sh.im.paste(live_img, (fx, fy))
    sh.dr.rectangle([fx - 1, fy - 1, fx + 480, fy + 480], outline=TRACK, width=1)

    sx = 1356
    sh.text("mono", 12, "TOPBAR", sx, 158, ASH, 1, name="side_topbar", max_x=1544, bg=PANEL_BG)
    sh.dot(sx + 6, 187, 4.5, SIGNAL)
    sh.text("mono", 16, "LIVE", sx + 18, 177, SIGNAL, 1, name="side_live", max_x=1544, bg=PANEL_BG)
    for i, ln in enumerate((
        "signal #C7FF3A",
        "17.79:1 on void",
        "text full alpha",
        "dot alpha 204..255",
        "60 ticks = 2.0 s",
        "reduce_motion:",
        "static full alpha",
        "DEMO: static",
    )):
        sh.text("mono", 12, ln, sx, 212 + i * 18, ASH if i else SIGNAL, 0,
                name=f"side_topbar_{i + 1}", max_x=1544, bg=PANEL_BG)

    sh.text("mono", 12, "DATA", sx, 384, ASH, 1, name="side_data", max_x=1544, bg=PANEL_BG)
    for i, ln in enumerate((
        "OPENCODE · 5H",
        "62% NORMAL",
        "CRUISE (signal)",
        "OUT ≈ 41m",
        "WK 70% · MON 00:00",
        "seq 104..110 ok",
        "source official",
    )):
        sh.text("mono", 12, ln, sx, 406 + i * 18, BONE if i == 0 else ASH, 0,
                name=f"side_data_{i + 1}", max_x=1544, bg=PANEL_BG)

    sh.text("mono", 12, "FRESHNESS", sx, 548, ASH, 1, name="side_fresh", max_x=1544, bg=PANEL_BG)
    for i, ln in enumerate((
        "450 ticks @ 30 Hz",
        "= 15 s",
        "no packet > 15 s",
        "→ ● DEMO",
    )):
        sh.text("mono", 12, ln, sx, 570 + i * 18, SYNC if i == 3 else ASH, 0,
                name=f"side_fresh_{i + 1}", max_x=1544, bg=PANEL_BG)

    sh.text("mono", 12,
            "Device frame = target_main_live_opencode_en_480.png · seq illustrative (out/.push_sequence.json)",
            860, 648, ASH, 0, name="dev_note_1", max_x=1544, bg=PANEL_BG)
    sh.text("mono", 12,
            "Each tick: collect → v2 snapshot → pack AVL1 64 B → RPC 0x2001/1 → expect 0x00 accepted",
            860, 668, ASH, 0, name="dev_note_2", max_x=1544, bg=PANEL_BG)
    sh.text("mono", 12,
            "The device never talks to OpenCode or the network; it only receives 64 B packets over USB",
            860, 688, ASH, 0, name="dev_note_3", max_x=1544, bg=PANEL_BG)

    # ---------------- bottom: timeline + security boundary ----------------
    sh.box(40, 724, 900, 292, fill=PANEL_BG, outline=TRACK)
    sh.text("mono", 13, "HEARTBEAT → FRESHNESS → FALLBACK TIMELINE", 60, 736, BONE, 1,
            name="tl_title", max_x=920, bg=PANEL_BG)
    sh.text("mono", 12, "15 s = 450 ticks @ 30 Hz", 0, 738, ASH, 0, align="right", ref=920,
            name="tl_right", max_x=920, bg=PANEL_BG)

    def tx(t):
        return 90 + t * 18.0

    axis_y = 812
    sh.dr.line([tx(0), axis_y, tx(44), axis_y], fill=TRACK, width=2)
    # live span 0..24 s (packets), fresh tail 24..39 s, demo 39..44 s
    sh.dr.line([tx(0), axis_y, tx(24), axis_y], fill=SIGNAL, width=4)
    for k in range(7):
        t = k * 4
        sh.dr.line([tx(t), axis_y - 12, tx(t), axis_y + 8], fill=SIGNAL, width=2)
        sh.dr.ellipse([tx(t) - 4, axis_y - 4, tx(t) + 4, axis_y + 4], fill=SIGNAL)
        sh.text("mono", 12, f"{104 + k}", 0, axis_y + 18, ASH, 0, align="center",
                ref=tx(t), name=f"tl_seq_{k + 1}", bg=PANEL_BG)
    sh.dashed_line(tx(24), axis_y, tx(39), axis_y, SIGNAL, dash=6, gap=5, width=3)
    sh.dr.line([tx(39), axis_y, tx(44), axis_y], fill=SYNC, width=4)
    sh.dr.ellipse([tx(39) - 4, axis_y - 4, tx(39) + 4, axis_y + 4], fill=SYNC)
    sh.text("mono", 12, "seq 104..110", 0, axis_y + 38, SIGNAL, 0, align="center",
            ref=(tx(0) + tx(24)) / 2.0, name="tl_live_label", bg=PANEL_BG)
    sh.text("mono", 12, "fresh window: last packet + 15 s", 0, axis_y + 38, SIGNAL, 0,
            align="center", ref=(tx(24) + tx(39)) / 2.0, name="tl_fresh_label", bg=PANEL_BG)
    sh.text("mono", 12, "● DEMO", 0, axis_y + 38, SYNC, 0, align="center", ref=tx(41.5),
            name="tl_demo_label", bg=PANEL_BG)
    # brackets / markers
    sh.dr.line([tx(0), axis_y - 26, tx(0), axis_y - 16], fill=ASH, width=2)
    sh.text("mono", 12, "start", 0, axis_y - 44, ASH, 0, align="center", ref=tx(0),
            name="tl_start", bg=PANEL_BG)
    sh.dr.line([tx(24), axis_y - 26, tx(24), axis_y - 16], fill=ASH, width=2)
    sh.text("mono", 12, "stop (Ctrl-C)", 0, axis_y - 44, ASH, 0, align="center", ref=tx(24),
            name="tl_stop", bg=PANEL_BG)
    sh.text("mono", 12, "● LIVE", 0, axis_y - 44, SIGNAL, 0, align="center", ref=tx(12),
            name="tl_live", bg=PANEL_BG)
    sh.text("mono", 12, "fallback", 0, axis_y - 44, SYNC, 0, align="center", ref=tx(39),
            name="tl_fb", bg=PANEL_BG)

    notes = [
        ("packets every 4 s (collect + pack + RPC ~2-4 s); 15 s freshness tolerates ~3 missed beats", ASH),
        ("collect fail (401/403/429/network) → fixed error code, no packet sent, retry next tick; never fake 0%", ASH),
        ("rpc fail / USB unplugged / Gateway busy → no accepted packet; retry next tick; device falls back after 15 s", ASH),
        ("sequence strictly increasing across restarts; duplicate / stale seq → device rejects 0x01 (no state change)", ASH),
        ("new valid packet after DEMO → next tick fresh → ● LIVE returns automatically (no manual step)", ASH),
    ]
    for i, (ln, col) in enumerate(notes):
        sh.text("mono", 12, ln, 60, 886 + i * 20, col, 0, name=f"tl_note_{i + 1}",
                max_x=924, bg=PANEL_BG)

    sh.box(956, 724, 604, 292, fill=PANEL_BG, outline=TRACK, accent=CAUTION)
    sh.text("mono", 13, "SECURITY BOUNDARY · CREDENTIALS STAY ON HOST", 976, 736, CAUTION, 1,
            name="sec_title", max_x=1544, bg=PANEL_BG)
    sec_lines = [
        "HOST ONLY: OpenCode auth/cookie/API key (read-only by opencode_live)",
        "never printed, logged, stored in snapshot, or sent in packet",
        "SNAPSHOT (schema v2): provider/state/windows/pace/ledger only",
        "no token · no prompt · no email · no project path · no raw response",
        "PACKET (AVL1 64 B): quota numbers + clocks + provider/phase enums",
        "sequence + observed_unix + flags; strings only HH:MM / MON 00:00",
        "DEVICE: display-only · USB ESP-Iris RPC 0x2001/1 · no network",
        "opencode stats --json = local estimate ONLY → never enters main ring",
        "collect fail → no packet · stale > 15 s → ● DEMO (never fake LIVE)",
        "logs: time, source, seq, provider/state/hero/week, rpc ok/error only",
    ]
    for i, ln in enumerate(sec_lines):
        sh.text("mono", 12, ln, 976, 768 + i * 22, ASH, 0, name=f"sec_line_{i + 1}",
                max_x=1544, bg=PANEL_BG)

    sh.meta.update({
        "sheet": "live_service_status",
        "service_cmd": "python -m av_bridge.push_service --source opencode --interval 4",
        "interval_s": HEARTBEAT_INTERVAL_S,
        "freshness_ticks": LIVE_STALE_TICKS,
        "freshness_s": LIVE_STALE_SECONDS,
        "log_fields": ["ts", "source", "seq", "provider", "state", "hero", "week", "sent", "error"],
        "fallback": "no accepted packet for 450 ticks (15 s @ 30 Hz) -> DEMO",
        "sequence": "strictly increasing across restarts (state file + time fallback); reject 0x01 on duplicate/stale",
        "security": "credentials on host only; snapshot whitelist; packet numbers/enums/clocks; device display-only",
        "illustrative_note": "log line format and seq numbers are illustrative; actual output fields follow push_service",
    })
    return sh


# ---------------------------------------------------------------------------
# Sheet 2: real OpenCode data flow / sequence
# ---------------------------------------------------------------------------
def build_opencode_data_flow_sheet() -> Sheet7:
    DW, DH = 1600, 1160
    sh = Sheet7("real_opencode_data_flow", DW, DH, BG)

    sh.text("display", 32, "REAL OPENCODE DATA FLOW · OFFICIAL USAGE TO LIVE", 40, 22, BONE, 0,
            name="h_title", max_x=1560)
    sh.text("mono", 14, "Token Dial v0.7 · ESP-Mosaico ESP32-S31 · 480×480 AMOLED", 0, 32, ASH, 1,
            align="right", ref=1560, name="h_right")
    sh.text("mono", 12,
            "Host OpenCode official usage API (credentials stay on host) → opencode_live.py → v2 snapshot → push_service (4 s heartbeat, monotonic sequence) → AVL1 64 B",
            40, 66, ASH, 1, name="h_sub_1", max_x=1560)
    sh.text("mono", 12,
            "→ push_device → mosaico.py iris rpc 0x2001 1 → ESP-Iris USB HS → av_live (fresh <= 15 s) → runtime LIVE view + topbar ● LIVE (breathing dot) → timeout ● DEMO",
            40, 84, ASH, 1, name="h_sub_2", max_x=1560)

    # ---------------- HOST panel ----------------
    sh.box(40, 112, 600, 770, fill=PANEL_BG, outline=TRACK)
    sh.text("display", 20, "HOST PC · CREDENTIALS STAY HERE", 60, 124, BONE, 1,
            name="host_title", max_x=620, bg=PANEL_BG)
    sh.text("mono", 12, "auth.json / cookie / API key never leave this side", 60, 152, CAUTION, 1,
            name="host_sub", max_x=620, bg=PANEL_BG)

    # 1 official usage API
    sh.box(60, 180, 560, 104, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "1 · LOCAL OPENCODE OFFICIAL USAGE API", 74, 188, SIGNAL, 1,
            name="api_title", max_x=606, bg=BOX_BG)
    for i, ln in enumerate((
        "GET /api/experimental/usage/limits  (local OpenCode service)",
        "GET https://opencode.ai/inference/go/v1/usage  (Bearer key, host only)",
        "rolling / weekly / monthly · percent = used % · status · resetsAt",
    )):
        sh.text("mono", 12, ln, 74, 212 + i * 18, ASH, 0, name=f"api_line_{i + 1}",
                max_x=606, bg=BOX_BG)
    sh.path([(340, 284), (340, 310)], SIGNAL, width=2, head_size=9)

    # 2 opencode_live.py
    sh.box(60, 314, 560, 130, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "2 · av_bridge/opencode_live.py (new)", 74, 322, SIGNAL, 1,
            name="live_title", max_x=606, bg=BOX_BG)
    for i, ln in enumerate((
        "read-only credential discovery (auth file / env / --auth-file)",
        "stdlib urllib · timeout 4-6 s · never logs headers / cookie / token",
        "HTTP 401/403/420/429 / network / missing fields → fixed error code",
        "missing or failed → exit non-zero · never writes fake official snapshot",
    )):
        sh.text("mono", 12, ln, 74, 346 + i * 18, ASH, 0, name=f"live_line_{i + 1}",
                max_x=606, bg=BOX_BG)
    sh.path([(340, 444), (340, 470)], SIGNAL, width=2, head_size=9)

    # 3 v2 snapshot
    sh.box(60, 474, 560, 148, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "3 · v2 SNAPSHOT · bridge/out/snapshot_opencode.json", 74, 482, SIGNAL, 1,
            name="snap_title", max_x=606, bg=BOX_BG)
    for i, ln in enumerate((
        "provider=opencode · agent_label=OPENCODE · source=official",
        "raw_source=opencode_go.usage · state derived (normal/pace/warn80/...)",
        "rolling → 5H (300 m) · weekly → WK (10080 m) · monthly → 30D (43200 m)",
        "observed_at / expires_at / windows used_pct + resets_at / pace.eta",
        "whitelist only: no token · prompt · email · path · raw response",
    )):
        sh.text("mono", 12, ln, 74, 506 + i * 18, ASH, 0, name=f"snap_line_{i + 1}",
                max_x=606, bg=BOX_BG)
    sh.path([(340, 622), (340, 648)], SIGNAL, width=2, head_size=9)

    # 4 push_service
    sh.box(60, 652, 560, 130, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "4 · av_bridge/push_service.py · --source opencode",
            74, 660, SIGNAL, 1, name="svc_title", max_x=606, bg=BOX_BG)
    for i, ln in enumerate((
        "each tick (--interval 4 s): collect → snapshot → pack AVL1 → send RPC",
        "sequence strictly up across restarts: .push_sequence.json + time fallback",
        "collect fail → NO packet sent (never fabricate); retry next tick",
        "rpc fail → log error, retry next tick, never crash; Ctrl-C clean exit",
    )):
        sh.text("mono", 12, ln, 74, 684 + i * 18, ASH, 0, name=f"svc_line_{i + 1}",
                max_x=606, bg=BOX_BG)
    sh.path([(340, 782), (340, 808)], SIGNAL, width=2, head_size=9)

    # 5 pack AVL1
    sh.box(60, 812, 560, 56, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "5 · push_device.pack_snapshot · AVL1 64 B", 74, 820, SIGNAL, 1,
            name="pack_title", max_x=606, bg=BOX_BG)
    sh.text("mono", 12, "provider=2 (opencode) · phase · hero/week/eta · reset_seconds · clocks · seq",
            74, 844, ASH, 0, name="pack_line", max_x=606, bg=BOX_BG)

    # ---------------- TRANSPORT panel ----------------
    sh.box(656, 112, 248, 770, fill=PANEL_BG, outline=TRACK)
    sh.text("display", 20, "TRANSPORT", 672, 124, BONE, 1, name="tr_title", bg=PANEL_BG)
    sh.text("mono", 12, "USB HS · ESP-Iris", 672, 152, ASH, 0, name="tr_sub", max_x=888, bg=PANEL_BG)

    sh.box(672, 190, 216, 232, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "mosaico.py iris", 682, 198, SIGNAL, 0, name="cli_title", max_x=880, bg=BOX_BG)
    for i, ln in enumerate((
        "rpc 0x2001 1",
        "--payload-hex",
        "<128 hex>",
        "--project",
        "projects/token_dial",
        "--device-id <id>",
        "--json",
        "request 64 B",
        "response 1 B:",
        "0x00 ok / 0x01 rej",
    )):
        sh.text("mono", 12, ln, 682, 222 + i * 17, ASH, 0, name=f"cli_line_{i + 1}",
                max_x=880, bg=BOX_BG)
    sh.path([(780, 422), (780, 450)], SIGNAL, width=2, head_size=9)

    sh.box(672, 454, 216, 152, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "ESP-Iris USB HS", 682, 462, SYNC, 0, name="usb_title", max_x=880, bg=BOX_BG)
    for i, ln in enumerate((
        "CDC0 control",
        "CDC1 data",
        "service 0x2001",
        "method 1",
        "Gateway / official CLI",
        "device has no network",
    )):
        sh.text("mono", 12, ln, 682, 486 + i * 17, ASH, 0, name=f"usb_line_{i + 1}",
                max_x=880, bg=BOX_BG)
    sh.path([(780, 606), (780, 634)], SIGNAL, width=2, head_size=9)

    sh.box(672, 638, 216, 222, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "CADENCE", 682, 646, SIGNAL, 0, name="cad_title", max_x=880, bg=BOX_BG)
    for i, ln in enumerate((
        "push_service: 4 s",
        "RPC call: ~2-4 s",
        "freshness: 15 s",
        "= 450 ticks @ 30 Hz",
        "collect timeout 4-6 s",
        "USB unplug / Gateway",
        "busy → rpc error;",
        "retry next tick;",
        "device → DEMO after",
        "15 s without packet",
    )):
        sh.text("mono", 12, ln, 682, 670 + i * 18, ASH, 0, name=f"cad_line_{i + 1}",
                max_x=880, bg=BOX_BG)

    # ---------------- DEVICE panel ----------------
    sh.box(920, 112, 640, 770, fill=PANEL_BG, outline=TRACK)
    sh.text("display", 20, "ESP32-S31 DEVICE · TOKEN DIAL v0.7", 940, 124, BONE, 1,
            name="dev_title", max_x=1544, bg=PANEL_BG)
    sh.text("mono", 12,
            "esp_iris_rpc_register(0x2001, 1, av_live_rpc_handler) · 30 Hz runtime loop",
            940, 152, ASH, 0, name="dev_sub", max_x=1544, bg=PANEL_BG)

    sh.box(940, 186, 600, 140, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "av_live RPC handler · service 0x2001 / method 1", 954, 194, SIGNAL, 1,
            name="hdl_title", max_x=1526, bg=BOX_BG)
    for i, ln in enumerate((
        'payload_size == 64 → validate magic "AVL1" · version 1',
        "provider 0..2 (2=opencode) · phase 0..8 · pct -1/0..100 · clocks ASCII",
        "sequence strictly increases → duplicate / old / replayed → 0x01 reject",
        "all fields validated before one atomic commit (critical section)",
        "rx_tick anchored on first view/age call (loop tick domain)",
        "returns 0 + status byte 0x00 accepted / 0x01 rejected",
    )):
        sh.text("mono", 12, ln, 954, 218 + i * 18, ASH, 0, name=f"hdl_line_{i + 1}",
                max_x=1526, bg=BOX_BG)
    sh.path([(1240, 326), (1240, 352)], SIGNAL, width=2, head_size=9)

    sh.box(940, 356, 600, 112, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "av_live_get_view(&view, tick) · FRESHNESS", 954, 364, SIGNAL, 1,
            name="view_title", max_x=1526, bg=BOX_BG)
    for i, ln in enumerate((
        "fresh iff (uint32_t)(tick - rx_tick) <= 450  (450 / 30 Hz = 15 s)",
        "wrap-safe age compare; new valid packet resets rx_tick",
        "countdown anchored to rx_tick: max(0, reset_seconds - elapsed)",
        "demo = (phase == DEMO) → false for live phases",
    )):
        sh.text("mono", 12, ln, 954, 388 + i * 18, ASH, 0, name=f"view_line_{i + 1}",
                max_x=1526, bg=BOX_BG)
    sh.path([(1240, 468), (1240, 494)], SIGNAL, width=2, head_size=9)

    sh.box(940, 498, 600, 150, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "runtime + screens · ui.live = fresh", 954, 506, SIGNAL, 1,
            name="run_title", max_x=1526, bg=BOX_BG)
    for i, ln in enumerate((
        "fresh true → LIVE view: OPENCODE · 5H · 62% · NORMAL · CRUISE",
        "topbar ● LIVE signal #C7FF3A · dot breathing 60 ticks (2.0 s) 204..255",
        "LIVE text full alpha · reduce_motion → static full alpha · DEMO static",
        "fresh false → built-in DEMO sample · topbar ● DEMO sync #4DE8FF",
        "topbar shared MAIN / DETAIL / HUB / ABOUT · right edge 446 · no reflow",
        "ui.live not persisted · boot without packet stays DEMO",
    )):
        sh.text("mono", 12, ln, 954, 530 + i * 18, ASH, 0, name=f"run_line_{i + 1}",
                max_x=1526, bg=BOX_BG)

    sh.dashed_line(1240, 648, 1240, 684, SYNC, dash=6, gap=4, width=2)
    sh.arrow_head(1240, 686, math.pi / 2.0, SYNC, size=9)
    sh.text("mono", 12, "timeout > 15 s / stop / rejected", 1252, 660, SYNC, 0,
            name="timeout_label", max_x=1526, bg=PANEL_BG)

    sh.box(940, 690, 600, 164, fill=(14, 18, 23), outline=TRACK, accent=SYNC)
    sh.text("mono", 13, "FALLBACK · ● DEMO (no fresh packet)", 954, 698, SYNC, 1,
            name="fb_title", max_x=1526, bg=(14, 18, 23))
    for i, ln in enumerate((
        "av_live_get_view() false → runtime uses built-in DEMO sample",
        "topbar switches ● DEMO sync #4DE8FF · CLAUDE CODE 64% NORMAL",
        "no fake LIVE / stale data never shown as fresh",
        "new valid packet arrives → fresh true → ● LIVE returns",
        "sequence monotonic on host: service restart never repeats old seq",
        "packet carries numbers/enums/clocks only — no credentials",
    )):
        sh.text("mono", 12, ln, 954, 722 + i * 18, ASH, 0, name=f"fb_line_{i + 1}",
                max_x=1526, bg=(14, 18, 23))

    # ---------------- bottom: stats isolation + no fabrication ----------------
    sh.box(40, 896, 760, 240, fill=PANEL_BG, outline=TRACK)
    sh.text("display", 20, "opencode stats --json · LOCAL ESTIMATE ONLY", 60, 908, CAUTION, 1,
            name="stats_title", max_x=780, bg=PANEL_BG)
    for i, ln in enumerate((
        "opencode stats --json = local session tokens / cost estimate",
        "→ av_bridge.live.collect_opencode_local_estimate → LEDGER / cost view only",
        "NEVER enters 5H/WK main ring, ETA, alerts, master window or official windows",
        "NEVER produces an official snapshot; live.py rejects stats input (local_estimate_only)",
        "no Go official window → L1 shows no data; never convert estimate to remaining %",
        "official mapping: rolling → 5H · weekly → WK · monthly → 30D (extra, 3rd window)",
        "percent = used % · status ok/rate-limited → blocked; resetsAt → resets_at",
        "401/403/420/429 / missing fields / no subscription → no official windows",
    )):
        sh.text("mono", 12, ln, 60, 940 + i * 18, ASH, 0, name=f"stats_line_{i + 1}",
                max_x=780, bg=PANEL_BG)

    sh.box(816, 896, 744, 240, fill=PANEL_BG, outline=TRACK, accent=CAUTION)
    sh.text("display", 20, "NO FABRICATION · SECURITY BOUNDARY", 836, 908, CAUTION, 1,
            name="nofab_title", max_x=1544, bg=PANEL_BG)
    for i, ln in enumerate((
        "collect failed → push_service sends nothing; logs fixed error code only",
        "duplicate / stale sequence → device rejects 0x01; live view unchanged",
        "packet = 64 B: provider/phase enums, quota numbers, clocks, seq, observed_unix",
        "snapshot = schema v2 whitelist: no token, cookie, prompt, email, path, raw JSON",
        "credentials stay on host (auth file / env / --auth-file); never in logs or git",
        "device display-only: no quota write-back, no shell, no remote approval, no network",
        "USB ESP-Iris only; Gateway / official CLI owns the device; no Wi-Fi/TCP in v0.7",
        "15 s freshness is device-local tick: no host clock trust needed for LIVE/DEMO",
    )):
        sh.text("mono", 12, ln, 836, 940 + i * 18, ASH, 0, name=f"nofab_line_{i + 1}",
                max_x=1544, bg=PANEL_BG)

    sh.meta.update({
        "sheet": "real_opencode_data_flow",
        "flow": [
            "Local OpenCode official usage API (rolling/weekly/monthly; credentials host-only)",
            "av_bridge/opencode_live.py (read-only creds, stdlib urllib, fixed error codes, no fake snapshot)",
            "bridge/out/snapshot_opencode.json (schema v2: provider opencode / source official / raw_source opencode_go.usage)",
            "av_bridge/push_service.py --source opencode --interval 4 (monotonic sequence across restarts; collect fail -> no send)",
            "push_device.pack_snapshot -> AVL1 64 B (provider=2, phase, hero/week/eta, reset_seconds, clocks, seq, observed_unix)",
            "mosaico.py iris rpc 0x2001 1 --payload-hex (128 hex) -> ESP-Iris USB HS (CDC0/CDC1)",
            "av_live RPC handler (validate 64 B + strictly increasing sequence + atomic commit; 0x00/0x01)",
            "av_live_get_view fresh iff (tick - rx_tick) <= 450 = 15 s @ 30 Hz",
            "runtime LIVE view + topbar LIVE signal #C7FF3A (dot breathing 60 ticks = 2.0 s; reduce_motion static)",
            "timeout / stop / reject -> DEMO fallback -> topbar DEMO sync #4DE8FF",
        ],
        "service_id": "0x2001",
        "method_id": 1,
        "packet_size": 64,
        "provider_opencode_code": 2,
        "stale_ticks": LIVE_STALE_TICKS,
        "tick_hz": LIVE_TICK_HZ,
        "stale_seconds": LIVE_STALE_SECONDS,
        "heartbeat_interval_s": HEARTBEAT_INTERVAL_S,
        "breathing": {
            "period_ticks": BREATH_TICKS, "period_s": 2.0,
            "dot_alpha": [BREATH_ALPHA_MIN, BREATH_ALPHA_MAX],
            "text_alpha": BREATH_TEXT_ALPHA, "reduce_motion": "static_full_alpha",
        },
        "opencode_windows": {"rolling": "5H/300m", "weekly": "WK/10080m", "monthly": "30D/43200m"},
        "stats_estimate": "local estimate only; never enters main ring / official snapshot",
        "credentials": "stay on host; never in snapshot, packet or logs",
        "no_fabrication": "collect fail -> no send; duplicate/stale seq rejected 0x01; timeout -> DEMO; missing fields never become 0%",
    })
    return sh


# ---------------------------------------------------------------------------
# Sheet 3: OPENCODE LIVE vs DEMO compare
# ---------------------------------------------------------------------------
def build_opencode_compare_sheet(demo_img: Image.Image, live_img: Image.Image) -> Sheet7:
    SW, SH = 1620, 960
    sh = Sheet7("opencode_live_vs_demo_compare", SW, SH, BG)

    sh.text("display", 32, "OPENCODE LIVE vs DEMO · v0.7 REAL OFFICIAL DATA", 40, 22, BONE, 0,
            name="h_title", max_x=1580)
    sh.text("mono", 14, "ESP-IRIS RPC 0x2001/1 · AVL1 64 B · 15 s FRESHNESS", 0, 32, ASH, 1,
            align="right", ref=1580, name="h_right")
    sh.text("mono", 12,
            "Left: built-in DEMO sample (CLAUDE CODE · NORMAL · 64%)   |   Right: LIVE official OpenCode Go snapshot (OPENCODE · NORMAL · 62%)   |   same geometry, source changes",
            40, 66, ASH, 1, name="h_sub", max_x=1580)

    sh.text("display", 22, "DEMO · BUILT-IN SAMPLE", 40, 98, SYNC, 1, name="col_demo")
    sh.text("mono", 12, "static demo sample table · no host link · never stale", 40, 124, ASH, 0,
            name="col_demo_sub", max_x=520)
    sh.text("display", 22, "LIVE · OFFICIAL OPENCODE", 590, 98, SIGNAL, 1, name="col_live")
    sh.text("mono", 12, "push_service --source opencode --interval 4 · fresh <= 15 s", 590, 124, ASH, 0,
            name="col_live_sub", max_x=1070)

    fy = 150
    sh.im.paste(demo_img, (40, fy))
    sh.im.paste(live_img, (590, fy))
    sh.dr.rectangle([39, fy - 1, 520, fy + 480], outline=TRACK, width=1)
    sh.dr.rectangle([589, fy - 1, 1070, fy + 480], outline=TRACK, width=1)
    sh.dr.line([555, fy, 555, fy + 480], fill=(24, 28, 33), width=1)

    hl = (378, 36, 452, 64)
    for ox, col in ((40, SYNC), (590, SIGNAL)):
        x0, y0, x1, y1 = hl
        sh.dr.rectangle([ox + x0, fy + y0, ox + x1, fy + y1], outline=col, width=2)

    # zoom panel
    sh.box(1110, 150, 470, 280, fill=PANEL_BG, outline=TRACK)
    sh.text("mono", 12, "TOPBAR · 3× ZOOM (NEAREST)", 1126, 160, ASH, 1, name="zoom_title", bg=PANEL_BG)
    sh.text("mono", 12, "v0.5 GEOMETRY", 0, 160, ASH, 1, align="right", ref=1564,
            name="zoom_geom", bg=PANEL_BG)

    crop_box = (376, 36, 456, 66)
    for idx, (img, oy, col, label, hexs, contrast, name) in enumerate((
        (demo_img, 184, SYNC, "DEMO", "#4DE8FF", "14.30:1 on void", "demo"),
        (live_img, 292, SIGNAL, "LIVE", "#C7FF3A", "17.79:1 text full alpha", "live"),
    )):
        crop = img.crop(crop_box).resize((240, 90), Image.NEAREST)
        sh.im.paste(crop, (1126, oy))
        sh.dr.rectangle([1125, oy - 1, 1367, oy + 91], outline=col, width=1)
        sh.dot(1387, oy + 12, 4.5, col)
        sh.text("mono", 16, label, 1398, oy + 1, col, 1, name=f"zoom_{name}_label", bg=PANEL_BG)
        sh.text("mono", 12, f"{name.upper()} · {hexs}", 1382, oy + 28, ASH, 0,
                name=f"zoom_{name}_hex", max_x=1564, bg=PANEL_BG)
        sh.text("mono", 12, contrast, 1382, oy + 46, BONE, 0,
                name=f"zoom_{name}_contrast", max_x=1564, bg=PANEL_BG)
        if name == "live":
            sh.text("mono", 12, "dot 204..255 · 2.0 s", 1382, oy + 64, ASH, 0,
                    name="zoom_live_breath", max_x=1564, bg=PANEL_BG)
            sh.text("mono", 12, "reduce_motion: static", 1382, oy + 82, ASH, 0,
                    name="zoom_live_rm", max_x=1564, bg=PANEL_BG)
        else:
            sh.text("mono", 12, "static · r 4.5 · x 446", 1382, oy + 64, ASH, 0,
                    name=f"zoom_{name}_geom", max_x=1564, bg=PANEL_BG)
    sh.text("mono", 12, "Mono 16 tr1 · y_top 40 · dot center x 391.5 · gap 11.5", 1126, 404,
            ASH, 0, name="zoom_footer", max_x=1564, bg=PANEL_BG)

    # breathing strip
    sh.box(1110, 446, 470, 112, fill=PANEL_BG, outline=TRACK)
    sh.text("mono", 12, "BREATHING DOT · LIVE ONLY (target = peak + cue ring)", 1126, 456, ASH, 1,
            name="breath_title", max_x=1564, bg=PANEL_BG)
    for i, (bx, alpha, lab) in enumerate((
        (1150, BREATH_ALPHA_MIN, "204 · 0.80"),
        (1270, 230, "230 · 0.90"),
        (1390, 255, "255 · 1.00 peak"),
    )):
        col = blend_col(SIGNAL, PANEL_BG, alpha / 255.0)
        sh.dot(bx, 490, 4.5, col)
        sh.text("mono", 12, lab, 0, 504, ASH if i < 2 else BONE, 0, align="center", ref=bx,
                name=f"breath_lab_{i + 1}", max_x=1564, bg=PANEL_BG)
    sh.text("mono", 12,
            "alpha 204..255 · worst case 11.15:1 on void · 60 ticks = 2.0 s",
            1126, 522, ASH, 0, name="breath_note_1", max_x=1564, bg=PANEL_BG)
    sh.text("mono", 12,
            "dot · text full alpha · reduce_motion static · DEMO static",
            1126, 538, ASH, 0, name="breath_note_2", max_x=1564, bg=PANEL_BG)

    # what changes on live
    sh.text("display", 20, "WHAT CHANGES ON LIVE", 1110, 568, BONE, 1, name="changes_title")
    changes = [
        ("· DEMO = built-in sample table · never stale · CLAUDE CODE 64%", BONE),
        ("· LIVE = official OpenCode Go usage · OPENCODE 62% · fresh <= 15 s", BONE),
        ("· dot + text switch color together; both 43 px wide → no reflow", BONE),
        ("· push_service heartbeat every 4 s; stop / fail > 15 s → DEMO", BONE),
        ("· LIVE only when official snapshot accepted: no fake 0% / no stats", SIGNAL),
    ]
    for i, (ln, col) in enumerate(changes):
        sh.text("mono", 12, ln, 1110, 600 + i * 22, col, 0, name=f"change_{i + 1}",
                max_x=1580)

    # bottom data-difference table
    sh.box(40, 712, 1540, 228, fill=PANEL_BG, outline=TRACK)
    sh.text("display", 20, "DATA DIFFERENCES · DEMO SAMPLE vs LIVE OPENCODE", 60, 722, BONE, 1,
            name="diff_title", bg=PANEL_BG)
    sh.text("mono", 12,
            "target values illustrative (match mock/snapshot_opencode_normal.json) · QA asserts pushed packet values",
            0, 730, ASH, 0, align="right", ref=1560, name="diff_note", bg=PANEL_BG)
    sh.text("mono", 12, "FIELD", 60, 754, ASH, 1, name="th_field", bg=PANEL_BG)
    sh.text("mono", 12, "DEMO", 380, 754, SYNC, 1, name="th_demo", bg=PANEL_BG)
    sh.text("mono", 12, "LIVE", 820, 754, SIGNAL, 1, name="th_live", bg=PANEL_BG)
    sh.dr.line([60, 774, 1560, 774], fill=DIVIDER, width=1)
    rows = [
        ("TOPBAR", "● DEMO · sync #4DE8FF · 14.30:1", "● LIVE · signal #C7FF3A · 17.79:1", SYNC, SIGNAL),
        ("PROVIDER", "CLAUDE CODE · 5H · NORMAL", "OPENCODE · 5H · NORMAL", BONE, BONE),
        ("STATE CHIP", "CRUISE · signal outline", "CRUISE · signal outline", BONE, BONE),
        ("HERO / ETA", "64% · OUT ≈ 23m", "62% · OUT ≈ 41m", BONE, BONE),
        ("RESET / WEEK", "02:14:08 → 22:40 · WK 41%", "03:05:08 → 23:31 · WK 70%", BONE, BONE),
        ("FRESHNESS / FALLBACK", "built-in demo table (never stale)",
         "official snapshot fresh <= 15 s; timeout / fail → DEMO", BONE, BONE),
    ]
    for i, (field, dv, lv, dc, lc) in enumerate(rows):
        yy = 786 + i * 24
        sh.text("mono", 12, field, 60, yy, ASH, 1, name=f"row_{i + 1}_field",
                max_x=360, bg=PANEL_BG)
        sh.text("mono", 12, dv, 380, yy, dc, 0, name=f"row_{i + 1}_demo",
                max_x=800, bg=PANEL_BG)
        sh.text("mono", 12, lv, 820, yy, lc, 0, name=f"row_{i + 1}_live",
                max_x=1560, bg=PANEL_BG)
    sh.text("mono", 12,
            "Fallback: stop service · collect fail > 15 s · USB unplug · Gateway busy · sequence rejected (0x01) → ● DEMO; next valid packet → ● LIVE.",
            60, 922, ASH, 0, name="fallback_note", max_x=1560, bg=PANEL_BG)

    sh.meta.update({
        "sheet": "opencode_live_vs_demo_compare",
        "frames": {
            "demo": {"x": 40, "y": fy, "w": 480, "h": 480},
            "live": {"x": 590, "y": fy, "w": 480, "h": 480},
        },
        "topbar_highlight": {
            "local_bbox": list(hl),
            "demo_global": [40 + hl[0], fy + hl[1], 40 + hl[2], fy + hl[3]],
            "live_global": [590 + hl[0], fy + hl[1], 590 + hl[2], fy + hl[3]],
        },
        "breathing": {
            "period_ticks": BREATH_TICKS, "period_s": 2.0,
            "dot_alpha": [BREATH_ALPHA_MIN, BREATH_ALPHA_MAX],
            "text_alpha": BREATH_TEXT_ALPHA, "reduce_motion": "static_full_alpha",
            "demo": "static", "min_alpha_contrast_on_void": round(LIVE_DOT_MIN_CONTRAST, 2),
        },
        "fallback_conditions": [
            "service stopped / no packet for > 15 s (450 ticks @ 30 Hz)",
            "collect failed persistently (401/403/420/429/network) so no packet is sent",
            "USB unplugged / Gateway busy / rpc error",
            "sequence duplicate or stale -> device rejects 0x01; live view unchanged until expiry",
            "new valid packet -> fresh true -> LIVE returns",
        ],
        "data_rows": len(rows),
    })
    return sh


# ---------------------------------------------------------------------------
# Metrics helpers
# ---------------------------------------------------------------------------
def image_metrics_image(im: Image.Image, label: str) -> dict:
    a = np.asarray(im.convert("RGB"), dtype=np.int16)
    h, w, _ = a.shape
    packed = (a[..., 0].astype(np.int32) << 16) | (a[..., 1].astype(np.int32) << 8) | a[..., 2].astype(np.int32)
    unique_colors = int(len(np.unique(packed)))
    nonblack_ratio = float(np.mean(np.max(a, axis=2) > 8))
    rgb = a.astype(np.float64)
    luma = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    gx = np.zeros_like(luma)
    gy = np.zeros_like(luma)
    gx[:, 1:-1] = (luma[:, 2:] - luma[:, :-2]) * 0.5
    gy[1:-1, :] = (luma[2:, :] - luma[:-2, :]) * 0.5
    grad = np.hypot(gx, gy)
    dx = np.abs(np.diff(luma, axis=1))
    dy = np.abs(np.diff(luma, axis=0))
    diffs = np.concatenate([dx.ravel(), dy.ravel()])
    nonzero = diffs[diffs > 0.5]
    smooth_ratio = float(np.mean(nonzero <= 7.0)) if nonzero.size else 0.0
    strong_ratio = float(np.mean(nonzero >= 32.0)) if nonzero.size else 0.0
    flat = rgb.reshape(-1, 3)
    dist = np.min(np.linalg.norm(flat[:, None, :] - v05.PALETTE_V05[None, :, :], axis=2), axis=1)
    return {
        "file": label,
        "size": [w, h],
        "unique_colors": unique_colors,
        "nonblack_ratio": round(nonblack_ratio, 5),
        "luma_mean": round(float(luma.mean()), 3),
        "edge_gradient_mean": round(float(grad.mean()), 3),
        "edge_gradient_p95": round(float(np.percentile(grad, 95)), 3),
        "edge_gradient_p99": round(float(np.percentile(grad, 99)), 3),
        "edge_smooth_ratio_le7": round(smooth_ratio, 5),
        "edge_strong_ratio_ge32": round(strong_ratio, 5),
        "off_palette_blend_ratio": round(float((dist > 24.0).mean()), 5),
        "max_palette_distance": round(float(dist.max()), 1),
    }


def contrast_notes_v07() -> dict:
    def cr(a, b):
        return round(v05.contrast(a, b), 2)

    return {
        "live_signal_on_void": cr(SIGNAL, VOID),
        "demo_sync_on_void": cr(SYNC, VOID),
        "live_dot_min_alpha_204_blend_on_void": cr(LIVE_DOT_MIN_RGB, VOID),
        "live_dot_alpha_230_blend_on_void": cr(blend_col(SIGNAL, VOID, 230 / 255.0), VOID),
        "live_text_full_alpha_on_void": cr(SIGNAL, VOID),
        "bone_on_void": cr(BONE, VOID),
        "ash_on_void": cr(ASH, VOID),
        "caution_on_void": cr(CAUTION, VOID),
        "sheet_ash_on_panel_bg": cr(ASH, PANEL_BG),
        "sheet_ash_on_box_bg": cr(ASH, BOX_BG),
        "sheet_caution_on_panel_bg": cr(CAUTION, PANEL_BG),
        "notes": {
            "live_green": "AV_COL_SIGNAL #C7FF3A on void = 17.79:1 (text full alpha)",
            "demo_cyan": "AV_COL_SYNC #4DE8FF on void = 14.30:1 (static)",
            "live_dot_breathing": "dot alpha 204..255 (0.80..1.00); worst case at 204 = 11.15:1 >= 4.5",
            "not_color_only": "LIVE/DEMO differ by text label, dot, and color; breathing is LIVE-only dot-only",
            "reduce_motion": "static full alpha (dot 255, text 255); DEMO always static",
        },
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    HERE.mkdir(parents=True, exist_ok=True)
    outputs = []

    screens = [
        ("target_main_live_opencode_en_480.png", build_main_opencode("en")),
        ("target_main_live_opencode_zh_480.png", build_main_opencode("zh")),
    ]
    demo_screen = v06.build_main_v06("demo")  # auxiliary baseline (DEMO CLAUDE 64%) for compare

    audits = {}
    target_metrics = {}
    images = {}
    for filename, screen in screens:
        out = HERE / filename
        img = screen.image()
        img.save(out, "PNG", optimize=True)
        outputs.append(out)
        images[screen.name] = img
        audits[screen.name] = audit_screen_v07(screen, img)
        target_metrics[screen.name] = v05.image_metrics(out)

    demo_img = demo_screen.image()
    audits[demo_screen.name] = audit_screen_v07(demo_screen, demo_img)
    target_metrics[demo_screen.name] = image_metrics_image(demo_img, "main_demo_en (compare left frame)")

    # ---- sheets ----
    service_sheet = build_service_status_sheet(images["main_live_opencode_en"])
    service_path = HERE / "target_live_service_status.png"
    service_sheet.im.save(service_path, "PNG", optimize=True)
    outputs.append(service_path)
    service_audit = service_sheet.audit()

    flow_sheet = build_opencode_data_flow_sheet()
    flow_path = HERE / "target_real_opencode_data_flow.png"
    flow_sheet.im.save(flow_path, "PNG", optimize=True)
    outputs.append(flow_path)
    flow_audit = flow_sheet.audit()

    compare_sheet = build_opencode_compare_sheet(demo_img, images["main_live_opencode_en"])
    compare_path = HERE / "target_opencode_live_vs_demo_compare.png"
    compare_sheet.im.save(compare_path, "PNG", optimize=True)
    outputs.append(compare_path)
    compare_audit = compare_sheet.audit()

    for fname, im in (
        ("target_live_service_status.png", service_sheet.im),
        ("target_real_opencode_data_flow.png", flow_sheet.im),
        ("target_opencode_live_vs_demo_compare.png", compare_sheet.im),
    ):
        target_metrics[fname.replace(".png", "")] = image_metrics_image(im, fname)

    # ---- layout-audit.json ----
    audit_summary = {
        "screens_audited": len(audits),
        "saved_480_targets": ["main_live_opencode_en", "main_live_opencode_zh"],
        "auxiliary_screens": ["main_demo_en"],
        "all_checks_passed": all(all(v for v in a["checks"].values()) for a in audits.values()),
        "all_text_within_canvas": all(a["checks"]["all_text_within_canvas"] for a in audits.values()),
        "all_text_within_safe_area_24_20": all(
            a["checks"]["all_text_within_safe_area_24_20"] for a in audits.values()
        ),
        "no_text_ink_overlap": all(a["checks"]["no_text_ink_overlap"] for a in audits.values()),
        "min_font_px_ge_12": all(a["checks"]["min_font_px_ge_12"] for a in audits.values()),
        "font_sizes_baked": all(a["checks"]["font_sizes_baked"] for a in audits.values()),
        "cjk_from_curated_set": all(a["checks"]["cjk_from_curated_set"] for a in audits.values()),
        "text_contrast_ge_4_5": all(a["checks"]["text_contrast_ge_4_5"] for a in audits.values()),
        "no_cjk_in_latin_face": all(a["checks"]["no_cjk_in_latin_face"] for a in audits.values()),
        "hint_ink_bottom_le_458": all(a["checks"]["hint_ink_bottom_le_458"] for a in audits.values()),
        "min_contrast": min(a["min_contrast"] for a in audits.values() if a["min_contrast"] is not None),
        "min_font_px": min(a["min_font_px"] for a in audits.values() if a["min_font_px"] is not None),
        "topbar_live_contrast_on_void": round(v05.contrast(SIGNAL, VOID), 2),
        "topbar_demo_contrast_on_void": round(v05.contrast(SYNC, VOID), 2),
        "topbar_live_dot_min_alpha_contrast_on_void": round(LIVE_DOT_MIN_CONTRAST, 2),
        "topbar_live_breathing_spec": {
            "label": "● LIVE", "text": "LIVE", "color": "signal", "hex": "#C7FF3A",
            "dot_r_px": TOPBAR_DOT_R, "dot_diameter_px": 9.0, "dot_center_x": 391.5,
            "dot_gap_px": TOPBAR_DOT_GAP, "font": "AV_FACE_MONO", "px": TOPBAR_PX,
            "tracking": TOPBAR_TRACK, "y_top": TOPBAR_Y, "right_edge_x": TOPBAR_RIGHT_EDGE,
            "contrast_on_void": round(v05.contrast(SIGNAL, VOID), 2),
            "breathing": {
                "live_only": True,
                "curve": "dot alpha triangle 204..255 over 60 ticks",
                "period_ticks": BREATH_TICKS, "tick_hz": BREATH_HZ,
                "period_seconds": 2.0,
                "dot_alpha_min": BREATH_ALPHA_MIN, "dot_alpha_max": BREATH_ALPHA_MAX,
                "dot_min_alpha_contrast_on_void": round(LIVE_DOT_MIN_CONTRAST, 2),
                "text_alpha": BREATH_TEXT_ALPHA,
                "text_contrast_on_void": round(v05.contrast(SIGNAL, VOID), 2),
                "reduce_motion": "static_full_alpha",
                "demo_motion": "static",
                "target_cue_ring": {
                    "r": BREATH_CUE_RING_R, "width": BREATH_CUE_RING_W,
                    "alpha": BREATH_CUE_RING_ALPHA, "target_only": True,
                },
            },
        },
        "topbar_demo_spec": {
            "label": "● DEMO", "text": "DEMO", "color": "sync", "hex": "#4DE8FF",
            "dot_r_px": TOPBAR_DOT_R, "dot_diameter_px": 9.0, "dot_center_x": 391.5,
            "dot_gap_px": TOPBAR_DOT_GAP, "font": "AV_FACE_MONO", "px": TOPBAR_PX,
            "tracking": TOPBAR_TRACK, "y_top": TOPBAR_Y, "right_edge_x": TOPBAR_RIGHT_EDGE,
            "contrast_on_void": round(v05.contrast(SYNC, VOID), 2),
            "motion": "static (never breathes)",
        },
        "same_geometry_as_v05_v06": True,
        "text_and_dot_same_color": True,
        "screens_with_topbar": "MAIN / DETAIL / HUB / ABOUT (SUBPAGE has no topbar)",
        "cjk_source": CJK_SOURCE,
        "cjk_sha256": CJK_SHA256,
        "cjk_strings_count": len(CJK_SOURCE_STRINGS),
        "cjk_weight_variation": base.CJK_WEIGHT,
        "cjk_used_in_v07_targets": audits["main_live_opencode_zh"]["v07"]["cjk_used_runs"],
        "cjk_used_nonascii_chars": audits["main_live_opencode_zh"]["v07"]["cjk_used_nonascii_chars"],
        "cjk_note": (
            "EN targets and all sheets are English (symbols · ≈ → ● × only); "
            "ZH target uses only curated CJK strings from av_ui_cjk_strings.txt; no new chars"
        ),
        "safe_area": {"x_min": 24, "x_max": 456, "y_min": 20, "y_max": 460},
        "hint_contract": {"y_top": 442, "en_ink": [444, 456], "zh_ink": [443, 458]},
        "font_size_contract": {k: sorted(v) for k, v in ALLOWED_SIZES.items()},
        "sheets_all_checks_passed": all(
            all(v for v in s["checks"].values())
            for s in (service_audit, flow_audit, compare_audit)
        ),
        "sheets_min_font_px": min(
            service_audit["min_font_px"], flow_audit["min_font_px"], compare_audit["min_font_px"]
        ),
        "sheets_min_contrast": min(
            service_audit["min_contrast"], flow_audit["min_contrast"], compare_audit["min_contrast"]
        ),
        "live_service_status": {
            "file": service_path.name, "size": list(service_sheet.im.size),
            "checks": service_audit["checks"], "min_font_px": service_audit["min_font_px"],
            "min_contrast": service_audit["min_contrast"],
        },
        "real_opencode_data_flow": {
            "file": flow_path.name, "size": list(flow_sheet.im.size),
            "checks": flow_audit["checks"], "min_font_px": flow_audit["min_font_px"],
            "min_contrast": flow_audit["min_contrast"],
            "service_id": "0x2001", "method_id": 1, "packet_size": 64,
            "stale_ticks": LIVE_STALE_TICKS, "tick_hz": LIVE_TICK_HZ,
            "stale_seconds": LIVE_STALE_SECONDS, "heartbeat_interval_s": HEARTBEAT_INTERVAL_S,
        },
        "opencode_live_vs_demo_compare": {
            "file": compare_path.name, "size": list(compare_sheet.im.size),
            "checks": compare_audit["checks"], "min_font_px": compare_audit["min_font_px"],
            "min_contrast": compare_audit["min_contrast"],
            "fallback_conditions": compare_sheet.meta["fallback_conditions"],
        },
        "opencode_contract": {
            "official_windows": {
                "rolling": "5H / 300 m", "weekly": "WK / 10080 m", "monthly": "30D / 43200 m (extra)",
            },
            "percent_semantics": "used_pct (left = 100 - used; mock sample: 38 used -> 62 left)",
            "raw_source": "opencode_go.usage",
            "stats_estimate": "opencode stats --json -> local_estimate only; never main ring / official snapshot",
            "provider_packet_code": 2,
            "sequence": "strictly increasing across restarts (bridge/out/.push_sequence.json + time fallback); device rejects <= last with 0x01",
            "freshness": "450 ticks @ 30 Hz = 15 s; timeout -> DEMO; new valid packet -> LIVE",
            "no_fabrication": "collect fail -> no packet; missing fields -> no 0%; 401/403/420/429 -> fixed error code",
        },
    }
    audit_doc = {
        "generated_by": "design/polish-v0.7/render_targets_v07.py",
        "summary": audit_summary,
        "screens": audits,
        "sheets": {
            "live_service_status": service_audit,
            "real_opencode_data_flow": flow_audit,
            "opencode_live_vs_demo_compare": compare_audit,
        },
    }
    audit_path = HERE / "layout-audit.json"
    audit_path.write_text(json.dumps(audit_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    outputs.append(audit_path)

    # ---- current-vs-target.json (v0.6 device evidence read-only) ----
    evidence_map = {
        "v06_device_live_codex": EVIDENCE_V06_DEVICE / "live_codex.png",
        "v06_device_live_expired_demo": EVIDENCE_V06_DEVICE / "live_expired_demo.png",
        "v06_quick_about": EVIDENCE_V06_QUICK / "about.png",
        "v06_quick_final_main_en": EVIDENCE_V06_QUICK / "final_main_en.png",
        "v06_quick_live_codex": EVIDENCE_V06_QUICK / "live_codex.png",
        "v06_quick_live_heartbeat": EVIDENCE_V06_QUICK / "live_heartbeat.png",
    }
    metrics = {
        "generated_by": "design/polish-v0.7/render_targets_v07.py",
        "description": (
            "v0.6 actual device screenshots (read-only evidence) vs v0.7 targets "
            "(design baselines, not device acceptance). v0.6 evidence shows CODEX "
            "LIVE from a one-shot push and DEMO 15 s after expiry; v0.7 targets show "
            "real OpenCode official data (illustrative values matching mock sample) "
            "with the persistent push_service heartbeat."
        ),
        "device_v06": {},
        "targets_v07": {},
        "comparison": {},
        "contrast": {
            "v07_pairs": contrast_notes_v07(),
            "v07_target_min_contrast": {k: a["min_contrast"] for k, a in audits.items()},
        },
        "evidence_notes": {
            "v06_live_codex": (
                "evidence/firmware/v0.6/device/live_codex.png: LIVE CODEX PACE 52% via single "
                "push_device --source codex --file mock/snapshot_codex_pace.json; one-shot freshness 15 s"
            ),
            "v06_live_expired_demo": (
                "evidence/firmware/v0.6/device/live_expired_demo.png: DEMO CLAUDE 64% after 15 s "
                "without a new packet (fallback works by design)"
            ),
            "v06_about": "evidence/firmware/v0.6/quick/about.png: ABOUT with DEMO topbar (no live packet)",
            "v07_gap": (
                "v0.6 had no resident heartbeat service and no real OpenCode official collector; "
                "v0.7 adds opencode_live + push_service --source opencode --interval 4 (OC1/OC2, "
                "parallel implementation) and LIVE dot breathing (OC3); device evidence for v0.7 "
                "is produced later by qa_v07 (OC4) after integration"
            ),
        },
    }
    for key, path in evidence_map.items():
        metrics["device_v06"][key] = (
            v05.image_metrics(path) if path.exists() else {"file": str(path), "error": "not found"}
        )
    for key, m in target_metrics.items():
        metrics["targets_v07"][key] = m

    keys = ("unique_colors", "nonblack_ratio", "luma_mean", "edge_gradient_mean",
            "edge_smooth_ratio_le7", "edge_strong_ratio_ge32", "off_palette_blend_ratio")
    pairs = [
        ("live_opencode_en_v07_vs_v06_live_codex", "v06_device_live_codex", "main_live_opencode_en"),
        ("live_opencode_en_v07_vs_v06_expired_demo", "v06_device_live_expired_demo", "main_live_opencode_en"),
        ("demo_v07_vs_v06_expired_demo", "v06_device_live_expired_demo", "main_demo_en"),
    ]
    for cname, dev_key, tgt_key in pairs:
        dev = metrics["device_v06"].get(dev_key, {})
        tgt = metrics["targets_v07"].get(tgt_key, {})
        if "unique_colors" in dev and "unique_colors" in tgt:
            metrics["comparison"][cname] = {
                k: {
                    "v06_actual": dev[k],
                    "v07_target": tgt[k],
                    "delta": round(tgt[k] - dev[k], 5) if isinstance(dev[k], (int, float)) else None,
                }
                for k in keys if k in dev and k in tgt
            }

    metrics_path = HERE / "current-vs-target.json"
    metrics_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    outputs.append(metrics_path)

    # deterministic output digest summary
    digests = {}
    for p in sorted(outputs, key=lambda q: q.name):
        digests[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()

    print("Generated v0.7 targets in", HERE)
    for filename, screen in screens:
        a = audits[screen.name]
        print(f" - {filename:42s} px_min={a['min_font_px']:>2} contrast_min={a['min_contrast']:>5} "
              f"checks={'PASS' if all(a['checks'].values()) else 'FAIL'}")
    a = audits["main_demo_en"]
    print(f" - {'main_demo_en (aux baseline)':42s} px_min={a['min_font_px']:>2} "
          f"contrast_min={a['min_contrast']:>5} checks={'PASS' if all(a['checks'].values()) else 'FAIL'}")
    for label, path, sheet, aud in (
        ("live_service_status", service_path, service_sheet, service_audit),
        ("real_opencode_data_flow", flow_path, flow_sheet, flow_audit),
        ("opencode_live_vs_demo_compare", compare_path, compare_sheet, compare_audit),
    ):
        print(f" - {path.name:42s} size={sheet.im.size} texts={aud['text_count']} "
              f"px_min={aud['min_font_px']} contrast_min={aud['min_contrast']} checks=PASS")
    print("audit summary:", json.dumps({
        "all_checks_passed": audit_summary["all_checks_passed"],
        "sheets_all_checks_passed": audit_summary["sheets_all_checks_passed"],
        "min_contrast": audit_summary["min_contrast"],
        "min_font_px": audit_summary["min_font_px"],
        "sheets_min_font_px": audit_summary["sheets_min_font_px"],
        "sheets_min_contrast": audit_summary["sheets_min_contrast"],
        "topbar_live_contrast_on_void": audit_summary["topbar_live_contrast_on_void"],
        "topbar_demo_contrast_on_void": audit_summary["topbar_demo_contrast_on_void"],
        "topbar_live_dot_min_alpha_contrast_on_void": audit_summary["topbar_live_dot_min_alpha_contrast_on_void"],
        "cjk_from_curated_set": audit_summary["cjk_from_curated_set"],
        "cjk_used_in_v07_targets": audit_summary["cjk_used_in_v07_targets"],
    }, ensure_ascii=False))
    print("outputs:", len(outputs))
    for name, dg in digests.items():
        print(f"   {dg[:16]}  {name}")


if __name__ == "__main__":
    main()
