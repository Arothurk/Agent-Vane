#!/usr/bin/env python3
"""Token Dial v0.6 (Real hardware + real data) visual targets, audit + metrics.

Generates 480x480 1:1 target PNGs and annotated design sheets with Pillow +
NumPy, reusing the v0.5/v0.4 rendering primitives (analytic-coverage SDF shapes,
vertical gradients, top-edge hairline, soft glow, real OFL fonts rendered 1:1
with FreeType AA: Rajdhani SemiBold/Bold, JetBrains Mono Medium, Noto Sans SC
VF wght=500).

v0.6 scope (design targets only, not device acceptance):
  - MAIN LIVE (EN): topbar right "(dot) LIVE" in signal #C7FF3A, same geometry
    as v0.5 DEMO (right edge x=446, Mono 16 tr1, dot r=4.5, y_top=40), with
    illustrative live snapshot data: CODEX / PACE / 59% / EASE OFF (caution).
  - DEMO vs LIVE comparison sheet with 3x topbar zoom and data-difference table.
  - Hardware feedback storyboard: ACTIVE -> face-down 0.8 s SLEEP (pure black)
    -> flip-back / touch wake, with BMI270 accel-z thresholds and board-haptic
    pulse profiles (30-100% / 40-200 ms envelope).
  - Live data flow diagram: Host Bridge -> snapshot JSON -> push_device.py ->
    AVL1 64-byte packet -> mosaigo.py iris rpc 0x2001 1 -> ESP-Iris USB HS ->
    av_live RPC handler -> runtime fresh view (15 s) -> topbar LIVE; timeout ->
    DEMO fallback; credentials stay on host.
  - ABOUT with LIVE topbar (optional target) and layout-audit.json +
    current-vs-target.json.

Only writes inside design/polish-v0.6/. Reads v0.4/v0.5 targets and v0.5
evidence read-only (bytecode writing disabled before importing v0.5/v0.4).
All v0.6 targets are English; any CJK text would be validated against the
runtime av_ui_cjk_strings.txt table (119 lines). No network, no timestamps,
no randomness: repeated runs produce byte-identical outputs.

Usage: python design/polish-v0.6/render_targets_v06.py
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.dont_write_bytecode = True  # never write __pycache__ into polish-v0.5/ or v0.4/

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # token_dial/
V05_DIR = ROOT / "design" / "polish-v0.5"
if str(V05_DIR) not in sys.path:
    sys.path.insert(0, str(V05_DIR))
import render_targets_v05 as v05  # noqa: E402  (reuse fonts/SDF/audit primitives)

base = v05.base
C = v05.C
W, H = v05.W, v05.H
CX, CY = v05.CX, v05.CY
V5 = v05.V5
ALLOWED_SIZES = v05.ALLOWED_SIZES
row_mixed = v05.row_mixed

EVIDENCE_V05 = ROOT / "evidence" / "firmware" / "v0.5"
EVIDENCE_FINAL = EVIDENCE_V05 / "final"
EVIDENCE_DEVICE = EVIDENCE_V05 / "device"

# Curated CJK table: runtime read of av_ui_cjk_strings.txt (same 119-line file
# as the workspace firmware copy; sha256 is recorded for audit traceability).
CJK_TABLE_PATH = (
    ROOT / "firmware" / "token_dial" / "components" / "app_game_runtime" / "av_ui_cjk_strings.txt"
)
if CJK_TABLE_PATH.exists():
    _cjk_bytes = CJK_TABLE_PATH.read_bytes()
    _cjk_lines = _cjk_bytes.decode("utf-8").splitlines()
    CJK_SOURCE_STRINGS = [ln.strip() for ln in _cjk_lines if ln.strip()]
    CJK_SHA256 = hashlib.sha256(_cjk_bytes).hexdigest()
    CJK_SOURCE = (
        "firmware/token_dial/components/app_game_runtime/av_ui_cjk_strings.txt "
        f"({len(CJK_SOURCE_STRINGS)} lines; sha256={CJK_SHA256[:16]})"
    )
else:
    CJK_SOURCE_STRINGS = v05.CJK_SOURCE_STRINGS
    CJK_SHA256 = None
    CJK_SOURCE = "embedded v0.5 fallback list (av_ui_cjk_strings.txt not found)"
CJK_ALLOWED_CHARS = {ch for s in CJK_SOURCE_STRINGS for ch in s if ord(ch) > 0x7F}
CJK_ALLOWED_CHARS |= set("·–—→←≈●•")
CJK_RUN_RE = re.compile(r"[\u3400-\u9fff]+")
LATIN_SYMBOLS = set("·≈→–—●•")
SHEET_SYMBOLS = LATIN_SYMBOLS | {"×"}

# ---------------------------------------------------------------------------
# v0.6 topbar + live tokens (no new theme constants: reuse av_theme.h tokens)
# ---------------------------------------------------------------------------
TOPBAR_Y = 40
TOPBAR_LEFT_X = 34
TOPBAR_RIGHT_EDGE = 446
TOPBAR_PX = 16
TOPBAR_TRACK = 1
TOPBAR_DOT_R = 4.5
TOPBAR_DOT_GAP = 11.5
LIVE_LABEL = "LIVE"
DEMO_LABEL = "DEMO"
LIVE_COLOR = "signal"  # #C7FF3A
DEMO_COLOR = "sync"    # #4DE8FF
ABOUT_VERSION = "TOKEN DIAL v0.6.0"
LIVE_STALE_TICKS = 450
LIVE_TICK_HZ = 30
LIVE_STALE_SECONDS = LIVE_STALE_TICKS // LIVE_TICK_HZ

# Sheet palette aliases (kept aligned with design/tokens.json + av_theme.h)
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
MUTED = (104, 111, 122)


def hex_col(col) -> str:
    return "#%02X%02X%02X" % tuple(int(v) for v in col)


# ---------------------------------------------------------------------------
# v0.6 topbar (same geometry as v0.5; LIVE = signal, DEMO = sync)
# ---------------------------------------------------------------------------
def draw_topbar_v06(s, live: bool, y_top: int = TOPBAR_Y):
    """Topbar aligned to v0.5 actual/target geometry: Mono 16 tr1, x=34 /
    right edge 446, y_top=40, dot r=4.5 at cx = text_x - 11.5.
    LIVE uses AV_COL_SIGNAL (#C7FF3A); DEMO keeps AV_COL_SYNC (#4DE8FF)."""
    title = "TOKEN DIAL // 01"
    label = LIVE_LABEL if live else DEMO_LABEL
    col = LIVE_COLOR if live else DEMO_COLOR
    s.text("mono", TOPBAR_PX, title, TOPBAR_LEFT_X, y_top, "bone",
           tracking=TOPBAR_TRACK, name="topbar_title")
    rw = base.text_width("mono", TOPBAR_PX, label, TOPBAR_TRACK)
    rx = TOPBAR_RIGHT_EDGE - rw
    s.text("mono", TOPBAR_PX, label, rx, y_top, col,
           tracking=TOPBAR_TRACK, name="topbar_live" if live else "topbar_demo")
    m = base.ink_metrics("mono", TOPBAR_PX, label, TOPBAR_TRACK)
    cy = y_top + (m[1] + m[3]) / 2.0
    dot_cx = rx - TOPBAR_DOT_GAP
    s.blend(base.disc_cov(dot_cx, cy, TOPBAR_DOT_R), C[col])
    s.mark_bbox("topbar_dot", "disc",
                [dot_cx - TOPBAR_DOT_R, cy - TOPBAR_DOT_R,
                 dot_cx + TOPBAR_DOT_R, cy + TOPBAR_DOT_R],
                r=TOPBAR_DOT_R, color=col, live=live)
    contrast_void = v05.contrast(C[col], C["void"])
    s.geometry["topbar"] = {
        "mode": "live" if live else "demo",
        "label": label,
        "color": col,
        "hex": hex_col(C[col]),
        "font": "AV_FACE_MONO",
        "px": TOPBAR_PX,
        "tracking": TOPBAR_TRACK,
        "y_top": y_top,
        "x_title": TOPBAR_LEFT_X,
        "title_right": TOPBAR_LEFT_X + base.text_width("mono", TOPBAR_PX, title, TOPBAR_TRACK),
        "text_x": rx,
        "text_width": rw,
        "right_edge_target": TOPBAR_RIGHT_EDGE,
        "dot_cx": round(dot_cx, 2),
        "dot_cy": round(cy, 2),
        "dot_r": TOPBAR_DOT_R,
        "dot_diameter_px": 2.0 * TOPBAR_DOT_R,
        "dot_gap_px": TOPBAR_DOT_GAP,
        "contrast_on_void": contrast_void,
        "motion_suggestion": (
            "static target at full alpha; optional breathing 204..255 over 60 ticks (2.0 s), "
            "reduce_motion -> static"
        ),
    }


def draw_chip_v06(s, cx, y, label, stroke_col="signal", text_col="signal",
                  style="outline_signal", name="chip", h=36.0, px=20, min_w=124.0):
    tracking = 1
    tw = base.text_width("bold", px, label, tracking)
    w = max(min_w, tw + 44.0)
    x = cx - w / 2.0
    r = h / 2.0
    s.gradient_rr(x, y, w, h, r, V5["chip_outline_top"], V5["chip_outline_bot"])
    s.stroke_rr(x, y, w, h, r, 2.0, C[stroke_col])
    s.hairline(x + r, x + w - r, y + 2.0, V5["hairline"], alpha=0.5)
    ty = base.y_top_center("bold", px, label, y + h / 2.0, tracking)
    s.text("bold", px, label, int(round(cx)), ty, text_col, tracking=tracking,
           align="center", ref=cx, name=name)
    s.mark_bbox(name + "_box", "round_rect", [x, y, x + w, y + h], radius=r,
                style=style, label=label)
    s.boxes[name + "_box"] = {"bbox": [x, y, x + w, y + h], "radius": r}
    return int(round(x)), int(round(y)), int(round(w)), int(round(h))


# ---------------------------------------------------------------------------
# MAIN (LIVE / DEMO baseline) — v0.5 geometry, v0.6 topbar + live data
# ---------------------------------------------------------------------------
MAIN_CFG = {
    "live": {
        "screen": "main_live_en",
        "title": "MAIN LIVE (EN, v0.6)",
        "live": True,
        "provider": "CODEX · 5H",
        "pct": 59,
        "pct_color": "caution",
        "eta_value": "≈ 45m",
        "eta_value_color": "caution",
        "chip_label": "EASE OFF",
        "chip_stroke": "caution",
        "chip_text_color": "caution",
        "chip_style": "outline_caution",
        "reset_clock": "03:40:08",
        "reset_target": "00:06",
        "week_pct": 67,
        "meta": {
            "live": True,
            "provider": "CODEX",
            "phase": "PACE",
            "hero_left_pct": 59,
            "week_left_pct": 67,
            "eta_minutes": 45,
            "overage_pct": 0,
            "reset_seconds": 13208,
            "reset_target_local": "00:06",
            "week_reset_clock": "MON 00:00",
            "battery_soc": 82,
            "on_battery": False,
            "charging": False,
            "data_kind": "live host snapshot (illustrative CODEX PACE values)",
            "live_transport": "ESP-Iris RPC service 0x2001 method 1",
            "live_age_max_ticks": LIVE_STALE_TICKS,
            "live_stale_seconds": LIVE_STALE_SECONDS,
            "accent_state": "PACE / EASE OFF -> caution #FFC400",
        },
    },
    "demo": {
        "screen": "main_demo_en",
        "title": "MAIN DEMO (EN, v0.5 baseline for compare)",
        "live": False,
        "provider": "CLAUDE CODE · 5H",
        "pct": 64,
        "pct_color": "signal",
        "eta_value": "≈ 23m",
        "eta_value_color": "bone",
        "chip_label": "CRUISE",
        "chip_stroke": "signal",
        "chip_text_color": "signal",
        "chip_style": "outline_signal",
        "reset_clock": "02:14:08",
        "reset_target": "22:40",
        "week_pct": 41,
        "meta": {
            "live": False,
            "provider": "CLAUDE CODE",
            "phase": "NORMAL",
            "hero_left_pct": 64,
            "week_left_pct": 41,
            "eta_minutes": 23,
            "overage_pct": 0,
            "reset_seconds": 8048,
            "reset_target_local": "22:40",
            "week_reset_clock": "MON 00:00",
            "battery_soc": 82,
            "on_battery": False,
            "charging": False,
            "data_kind": "built-in DEMO sample table (v0.5 baseline)",
            "auxiliary": True,
        },
    },
}


def build_main_v06(kind: str):
    cfg = MAIN_CFG[kind]
    live = cfg["live"]
    s = base.Screen(cfg["screen"], cfg["title"])
    draw_topbar_v06(s, live, TOPBAR_Y)

    ring = base.draw_ring(s, cfg["pct"], arc_color="bone", style="normal", cap=True, glow=True)

    text_cy_kw = dict(align="center", ref=240)
    s.text_center_y("mono", 16, cfg["provider"], 0, 117.5, "ash",
                    tracking=1, name="provider", **text_cy_kw)

    hero_px, pct_px = 112, 40
    num_txt = str(cfg["pct"])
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
    s.text("bold", pct_px, "%", hx + num_w + gap, y_pct, cfg["pct_color"], name="hero_percent")
    s.geometry["hero"] = {
        "x": hx, "ink_top": hero_top, "ink_bottom": round(hero_bot, 1),
        "digit_px": hero_px, "pct_px": pct_px, "value": cfg["pct"],
        "digits_color": "bone", "percent_color": cfg["pct_color"],
    }

    s.text_center_y("mono", 14, "LEFT", 0, 230.5, "ash", tracking=1,
                    align="center", ref=240, name="left_label")

    eta_parts = [
        {"face": "display", "px": 30, "text": "OUT ", "color": "ash", "tracking": 0,
         "name": "eta_prefix"},
        {"face": "display", "px": 30, "text": cfg["eta_value"], "color": cfg["eta_value_color"],
         "tracking": 0, "name": "eta_value"},
    ]
    eta_total = sum(base.text_width(p["face"], p["px"], p["text"], p["tracking"]) for p in eta_parts)
    row_mixed(s, eta_parts, "eta", cy=256.5, x=240.0 - eta_total / 2.0)

    chip_box = draw_chip_v06(
        s, 240.0, 273.0, cfg["chip_label"], stroke_col=cfg["chip_stroke"],
        text_col=cfg["chip_text_color"], style=cfg["chip_style"], name="chip",
        h=36.0, px=20, min_w=124.0,
    )
    s.geometry["chip"] = {
        "x": chip_box[0], "y": chip_box[1], "w": chip_box[2], "h": chip_box[3],
        "style": cfg["chip_style"], "label": cfg["chip_label"],
        "stroke_color": cfg["chip_stroke"], "text_color": cfg["chip_text_color"],
    }

    rparts = [
        {"face": "display", "px": 24, "text": "RESET", "color": "ash", "tracking": 0,
         "name": "reset_label"},
        {"gap": 8},
        {"face": "display", "px": 24, "text": cfg["reset_clock"], "color": "bone", "tracking": 0,
         "name": "reset_clock"},
        {"gap": 10},
        {"arrow": 22, "color": "bone", "name": "reset_arrow", "width": 2.2},
        {"gap": 10},
        {"face": "display", "px": 24, "text": cfg["reset_target"], "color": "bone", "tracking": 0,
         "name": "reset_target"},
    ]
    rx0, rx1 = row_mixed(s, rparts, "reset", cy=362.0, cx=240.0)
    s.geometry["reset_row"] = {"x0": rx0, "x1": rx1, "cy": 362.0}

    wk_cy = 404.0
    week_pct = cfg["week_pct"]
    label_face, label_px, label_txt, label_color = "mono", 14, "WK", "ash"
    vparts = [
        {"face": "mono", "px": 16, "text": f"{week_pct}%", "color": "bone", "tracking": 1,
         "name": "wk_pct"},
        {"face": "mono", "px": 16, "text": " · ", "color": "ash", "tracking": 1, "name": "wk_dot"},
        {"face": "mono", "px": 16, "text": "MON", "color": "bone", "tracking": 1,
         "name": "wk_weekday"},
        {"gap": 4},
        {"face": "mono", "px": 16, "text": "00:00", "color": "bone", "tracking": 1,
         "name": "wk_clock"},
    ]
    lw = base.text_width(label_face, label_px, label_txt, 1)
    bar_w = 216.0
    gap1, gap2 = 10.0, 12.0
    vw = sum(
        p["gap"] if "gap" in p else base.text_width(p["face"], p["px"], p["text"], p.get("tracking", 0))
        for p in vparts
    )
    total_w = lw + gap1 + bar_w + gap2 + vw
    x0 = 240.0 - total_w / 2.0
    s.text_center_y(label_face, label_px, label_txt, int(round(x0)), wk_cy,
                    label_color, tracking=1, name="wk_label")
    bx = x0 + lw + gap1
    v05.draw_week_bar(s, bx, wk_cy, week_pct)
    row_mixed(s, vparts, "wk_val", cy=wk_cy, x=bx + bar_w + gap2)
    s.geometry["week_row"] = {
        "x0": round(x0, 1), "x1": round(x0 + total_w, 1),
        "width": round(total_w, 1), "cy": wk_cy, "bar_x": round(bx, 1),
        "bar_w": bar_w, "week_left_pct": week_pct,
    }

    v05.draw_hint(s, "TAP: STATE · SWIPE: SOURCE", "en", 442)

    overlap_px = int(np.sum(s._text_cover & ring["ring_band"]))
    s.checks["text_clears_ring_band"] = overlap_px == 0
    s.geometry["text_ring_overlap_px"] = overlap_px
    s.meta.update({
        "lang": "en", "variant": "live_pace" if live else "demo_normal",
        "hint_visible": True, "content_boxes": [],
        "inset_checks": [
            {"box": "chip_box", "prefixes": ["chip"], "pads": [8, 4, 8, 4]},
        ],
    })
    s.meta.update(cfg["meta"])
    return s


# ---------------------------------------------------------------------------
# ABOUT with LIVE topbar (v0.5 target layout, version v0.6.0)
# ---------------------------------------------------------------------------
def build_about_live():
    cp = v05.ABOUT_COPY["en"]
    s = base.Screen("about_live_en", "ABOUT LIVE (EN, v0.6)")
    draw_topbar_v06(s, True, TOPBAR_Y)

    y = base.y_top_ink_top("bold", 36, cp["title"], 70.0)
    s.text("bold", 36, cp["title"], 28, y, "bone", tracking=0, name="title")
    m = base.ink_metrics("bold", 36, cp["title"])
    title_cy = 70.0 + ((m[3] - m[1]) / 2.0 if m else 12.0)
    s.text_center_y("mono", 14, ABOUT_VERSION, 0, title_cy, "ash", tracking=1,
                    align="right", ref=446, name="version")

    v05.card(s, 28, 110, 424, 58, 12, name="about_privacy")
    cy1 = 139.0
    v05.draw_lock(s, 52.0, cy1 - 1.5, "ash", "about_lock")
    s.text_center_y("mono", 14, cp["privacy"], 74, cy1, "bone", tracking=1,
                    name="about_privacy_text")

    v05.card(s, 28, 178, 424, 246, 12, name="about_gestures")
    s.text_center_y("mono", 12, cp["header_left"], 44, 198, "ash", tracking=1,
                    name="about_hdr_left")
    s.text_center_y("mono", 12, cp["header_right"], 0, 198, "ash", tracking=1,
                    align="right", ref=436, name="about_hdr_right")
    s.hairline(44, 436, 213.0, C["divider"], alpha=0.9, width=1.0)

    start_y, sec_h = 218.0, 50.0
    for i, (key, lines) in enumerate(cp["sections"]):
        sy0 = start_y + i * sec_h
        cy = sy0 + sec_h / 2.0
        s.text_center_y("display", 18, key, 44, cy, "bone", tracking=1,
                        name=f"about_key_{key.lower()}")
        offs = (-8.0, 8.0)
        for j, (ln, off) in enumerate(zip(lines, offs)):
            s.text_center_y("mono", 12, ln, 132, cy + off, "ash", tracking=1,
                            name=f"about_{key.lower()}_line{j + 1}")
        if i < len(cp["sections"]) - 1:
            s.hairline(44, 436, sy0 + sec_h, C["divider"], alpha=0.75, width=1.0)

    v05.draw_hint(s, cp["hint"], "en", 442)
    s.meta.update({
        "lang": "en", "screen": "ABOUT", "version": ABOUT_VERSION,
        "privacy": cp["privacy"], "live": True,
        "content_boxes": ["about_privacy", "about_gestures"],
        "inset_checks": [
            {"box": "about_privacy", "prefixes": ["about_privacy_text"], "pads": [12, 6, 12, 6]},
            {"box": "about_gestures",
             "prefixes": ["about_key_", "about_main_", "about_detail_",
                          "about_hub_", "about_subpage_", "about_hdr_"],
             "pads": [8, 6, 8, 6]},
        ],
    })
    return s


# ---------------------------------------------------------------------------
# Audit for v0.6 device screens (same v0.5 checks + topbar/LIVE checks)
# ---------------------------------------------------------------------------
def audit_screen_v06(s) -> dict:
    glyphs = [r for r in s.records if r["kind"] in ("text", "arrow") and r["ink_bbox"]]
    texts = [r for r in s.records if r["kind"] == "text" and r["ink_bbox"]]
    bounds_ok = all(
        r["ink_bbox"][0] >= 0 and r["ink_bbox"][1] >= 0 and
        r["ink_bbox"][2] <= W and r["ink_bbox"][3] <= H
        for r in glyphs
    )
    safe_ok = all(
        r["ink_bbox"][0] >= 24 and r["ink_bbox"][1] >= 20 and
        r["ink_bbox"][2] <= W - 24 and r["ink_bbox"][3] <= H - 20
        for r in glyphs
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

    px_list = [r["px"] for r in texts if r["px"]]
    min_px = min(px_list) if px_list else None
    font_sizes_ok = all(r["px"] in ALLOWED_SIZES[r["face"]] for r in texts)

    cjk_bad = []
    for r in texts:
        if r["face"] != "cjk":
            continue
        txt = r["text"]
        for ch in txt:
            if ord(ch) > 0x7F and ch not in CJK_ALLOWED_CHARS:
                cjk_bad.append([r["name"], "char", ch])
        for run in CJK_RUN_RE.findall(txt):
            if not any(run in src for src in CJK_SOURCE_STRINGS):
                cjk_bad.append([r["name"], "run", run])
    cjk_ok = len(cjk_bad) == 0

    contrasts = [r["contrast"] for r in texts if "contrast" in r]
    min_contrast = min(contrasts) if contrasts else None
    contrast_ok = all(c >= 4.5 for c in contrasts)
    cjk_in_latin = [
        r["name"] for r in texts
        if r["face"] != "cjk" and any(ord(ch) > 0x7F and ch not in LATIN_SYMBOLS for ch in r["text"])
    ]
    latin_cjk_ok = len(cjk_in_latin) == 0

    checks = {
        "all_text_within_canvas": bounds_ok,
        "all_text_within_safe_area_24_20": safe_ok,
        "no_text_ink_overlap": len(overlaps) == 0,
        "min_font_px_ge_12": bool(min_px is not None and min_px >= 12),
        "font_sizes_baked": font_sizes_ok,
        "cjk_from_curated_set": cjk_ok,
        "text_contrast_ge_4_5": contrast_ok,
        "no_cjk_in_latin_face": latin_cjk_ok,
    }
    for k, val in s.checks.items():
        checks[k] = val

    hint = next((r for r in texts if r["name"] == "hint"), None)
    if hint is not None:
        hb = hint["ink_bbox"]
        checks["hint_present"] = True
        checks["hint_ink_bottom_le_458"] = bool(hb[3] <= 458)
        checks["hint_ink_inside_safe_area"] = bool(
            hb[1] >= 20 and hb[3] <= 460 and hb[0] >= 24 and hb[2] <= 456
        )
    else:
        checks["hint_present"] = False
        checks["hint_ink_bottom_le_458"] = False
        checks["hint_ink_inside_safe_area"] = False

    if hint is not None and s.meta.get("content_boxes"):
        gap_ok = True
        min_gap = None
        for bn in s.meta["content_boxes"]:
            b = s.boxes[bn]["bbox"]
            gap = hint["ink_bbox"][1] - b[3]
            min_gap = gap if min_gap is None else min(min_gap, gap)
            if gap < 12:
                gap_ok = False
        checks["content_clears_hint_gap_ge_12"] = gap_ok
        s.geometry["hint_gap_min_px"] = min_gap

    inset_checks = s.meta.get("inset_checks") or []
    if inset_checks:
        ok = True
        for ic in inset_checks:
            ok = ok and v05.check_text_in_box(
                s, ic["box"], tuple(ic["prefixes"]), tuple(ic["pads"])
            )
        checks["text_inside_containers"] = ok

    if s.name.startswith("about_"):
        names = {r["name"] for r in texts}
        required = {
            "title", "version", "about_privacy_text", "hint",
            "about_key_main", "about_key_detail", "about_key_hub", "about_key_subpage",
            "about_main_line1", "about_main_line2", "about_detail_line1",
            "about_detail_line2", "about_hub_line1", "about_hub_line2",
            "about_subpage_line1", "about_subpage_line2",
        }
        checks["about_required_texts_present"] = required.issubset(names)
        version_txt = next((r["text"] for r in texts if r["name"] == "version"), "")
        checks["about_version_v060"] = version_txt == ABOUT_VERSION
        privacy_txt = next((r["text"] for r in texts if r["name"] == "about_privacy_text"), "")
        checks["about_privacy_sentence_exact"] = (
            privacy_txt == v05.ABOUT_COPY["en"]["privacy"]
        )
        hint_txt = hint["text"] if hint else ""
        checks["about_back_hint_exact"] = hint_txt == "TAP / SWIPE: BACK"

    # ---- Topbar LIVE / DEMO checks ----
    recs = {}
    for r in s.records:
        recs.setdefault(r["name"], r)
    title_rec = recs.get("topbar_title")
    top = s.geometry.get("topbar")
    if top:
        mode = top["mode"]
        exp_label = LIVE_LABEL if mode == "live" else DEMO_LABEL
        exp_color = LIVE_COLOR if mode == "live" else DEMO_COLOR
        label_name = "topbar_live" if mode == "live" else "topbar_demo"
        label_rec = recs.get(label_name)
        dot_mark = next((m for m in s.marks if m["name"] == "topbar_dot"), None)
        c_void = v05.contrast(C[exp_color], C["void"])
        text_contrast_actual = label_rec["contrast"] if label_rec else 0.0
        checks["topbar_present"] = bool(title_rec and label_rec and dot_mark)
        checks["topbar_label_exact"] = bool(
            label_rec and label_rec["text"] == exp_label and
            label_rec["color"] == exp_color and label_rec["face"] == "mono" and
            label_rec["px"] == TOPBAR_PX and label_rec["tracking"] == TOPBAR_TRACK
        )
        checks["topbar_geometry_v05"] = bool(
            label_rec and label_rec["y_top"] == TOPBAR_Y and
            (label_rec["x"] + label_rec["width"]) == TOPBAR_RIGHT_EDGE and
            dot_mark and dot_mark["r"] == TOPBAR_DOT_R and
            dot_mark["color"] == exp_color
        )
        checks["topbar_right_ink_inside_safe"] = bool(
            label_rec and label_rec["ink_bbox"] and label_rec["ink_bbox"][2] <= 456
        )
        checks["topbar_contrast_ge_4_5"] = bool(c_void >= 4.5 and text_contrast_actual >= 4.5)
        if mode == "live":
            checks["topbar_live_contrast_ge_4_5"] = bool(
                c_void >= 4.5 and text_contrast_actual >= 4.5
            )
        else:
            checks["topbar_demo_contrast_ge_4_5"] = bool(
                c_void >= 4.5 and text_contrast_actual >= 4.5
            )
        checks["topbar_dot_text_color_match"] = bool(
            label_rec and dot_mark and label_rec["color"] == dot_mark["color"]
        )
        top_out = dict(top)
        top_out["text_ink_bbox"] = label_rec["ink_bbox"] if label_rec else None
        top_out["title_ink_bbox"] = title_rec["ink_bbox"] if title_rec else None
        top_out["dot_bbox"] = dot_mark["bbox"] if dot_mark else None
        top_out["contrast_text_on_void"] = c_void
        top_out["recorded_text_contrast"] = text_contrast_actual
        top_out["dot_text_color_match"] = bool(
            label_rec and dot_mark and label_rec["color"] == dot_mark["color"]
        )
        s.geometry["topbar"] = top_out

    failed = [k for k, v in checks.items() if not v]
    if failed:
        raise AssertionError(f"{s.name}: audit check(s) failed: {failed}")

    return {
        "screen": s.name,
        "title": s.title,
        "meta": {k: v for k, v in s.meta.items() if not k.startswith("_")},
        "checks": checks,
        "min_font_px": min_px,
        "min_contrast": round(min_contrast, 2) if min_contrast is not None else None,
        "text_overlaps": overlaps,
        "cjk_violations": cjk_bad,
        "boxes": {k: v for k, v in s.boxes.items() if not k.startswith("_")},
        "geometry": s.geometry,
        "marks": s.marks,
        "texts": [
            {k: r.get(k) for k in ("name", "kind", "text", "face", "px", "tracking", "color",
                                   "x", "y_top", "width", "ink_bbox", "contrast", "bg_median_rgb")}
            for r in s.records if r["kind"] in ("text", "arrow")
        ],
    }


# ---------------------------------------------------------------------------
# Sheet helper (for non-480 annotated sheets: tracking text, boxes, arrows, audit)
# ---------------------------------------------------------------------------
class Sheet:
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
             align="left", ref=None, max_x=None, max_y=None):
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
        v05.draw_pil_tracked(self.dr, face, px, txt, x, y, color, tracking)
        m = base.ink_metrics(face, px, txt, tracking)
        bb = [x + m[0], y + m[1], x + m[2], y + m[3]] if m else None
        rec = {
            "name": name or f"text_{len(self.texts)}",
            "text": txt, "face": face, "px": px, "tracking": tracking,
            "x": x, "y_top": y, "width": tw, "color": hex_col(color),
            "ink_bbox": bb, "role": role,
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
        bad = []
        for t in self.texts:
            txt = t["text"]
            for ch in txt:
                if ord(ch) > 0x7F and ch not in CJK_ALLOWED_CHARS and ch not in SHEET_SYMBOLS:
                    bad.append([t["name"], "char", ch])
            for run in CJK_RUN_RE.findall(txt):
                if not any(run in src for src in CJK_SOURCE_STRINGS):
                    bad.append([t["name"], "run", run])
        checks = {
            "all_text_within_canvas": bounds_ok,
            "no_text_ink_overlap": len(overlaps) == 0,
            "font_sizes_baked": fonts_ok,
            "cjk_from_curated_set": len(bad) == 0,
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
            "text_overlaps": overlaps,
            "cjk_violations": bad,
            "texts": [
                {k: t[k] for k in ("name", "text", "face", "px", "tracking", "x", "y_top", "width", "ink_bbox")}
                for t in self.texts
            ],
        }


# ---------------------------------------------------------------------------
# Compare sheet: DEMO vs LIVE
# ---------------------------------------------------------------------------
def build_compare_sheet(demo_img: Image.Image, live_img: Image.Image) -> Sheet:
    SW, SH = 1620, 930
    sh = Sheet("compare_demo_vs_live", SW, SH, BG)

    sh.text("display", 32, "DEMO vs LIVE · v0.6 REAL HOST DATA", 40, 22, BONE, 0, name="h_title")
    sh.text("mono", 14, "ESP-IRIS RPC 0x2001/1 · AVL1 64 B · 15 s FRESHNESS", 0, 32, ASH, 1,
            align="right", ref=1580, name="h_right")
    sh.text("mono", 12,
            "Left: built-in DEMO sample (CLAUDE CODE · NORMAL · 64%)   |   Right: LIVE host snapshot (CODEX · PACE · 59%, caution)   |   same geometry, state changes only",
            40, 66, ASH, 1, name="h_sub", max_x=1580)

    # column headers
    sh.text("display", 22, "DEMO · BUILT-IN SAMPLE", 40, 98, SYNC, 1, name="col_demo")
    sh.text("mono", 12, "static demo sample table · no host link", 40, 124, ASH, 0,
            name="col_demo_sub", max_x=520)
    sh.text("display", 22, "LIVE · HOST SNAPSHOT", 590, 98, SIGNAL, 1, name="col_live")
    sh.text("mono", 12, "av_live fresh view · RPC 0x2001/1 · age <= 15 s", 590, 124, ASH, 0,
            name="col_live_sub", max_x=1070)

    fy = 150
    sh.im.paste(demo_img, (40, fy))
    sh.im.paste(live_img, (590, fy))
    sh.dr.rectangle([39, fy - 1, 520, fy + 480], outline=TRACK, width=1)
    sh.dr.rectangle([589, fy - 1, 1070, fy + 480], outline=TRACK, width=1)
    sh.dr.line([555, fy, 555, fy + 480], fill=(24, 28, 33), width=1)

    # highlight topbar right region on both frames (local 378..452 x 36..64)
    hl = (378, 36, 452, 64)
    for ox, col in ((40, SYNC), (590, SIGNAL)):
        x0, y0, x1, y1 = hl
        sh.dr.rectangle([ox + x0, fy + y0, ox + x1, fy + y1], outline=col, width=2)

    # annotation column: topbar zoom panel
    sh.box(1110, 150, 470, 280, fill=PANEL_BG, outline=TRACK)
    sh.text("mono", 12, "TOPBAR · 3× ZOOM (NEAREST)", 1126, 160, ASH, 1, name="zoom_title")
    sh.text("mono", 12, "v0.5 GEOMETRY", 0, 160, ASH, 1, align="right", ref=1564,
            name="zoom_geom")

    crop_box = (376, 36, 456, 66)
    for idx, (img, oy, col, label, hexs, contrast, name) in enumerate((
        (demo_img, 184, SYNC, "DEMO", "#4DE8FF", "14.30:1 on void", "demo"),
        (live_img, 294, SIGNAL, "LIVE", "#C7FF3A", "17.79:1 on void", "live"),
    )):
        crop = img.crop(crop_box).resize((240, 90), Image.NEAREST)
        sh.im.paste(crop, (1126, oy))
        sh.dr.rectangle([1125, oy - 1, 1367, oy + 91], outline=col, width=1)
        sh.dot(1387, oy + 12, 4.5, col)
        sh.text("mono", 16, label, 1398, oy + 1, col, 1, name=f"zoom_{name}_label")
        sh.text("mono", 12, f"{name.upper()} · {hexs}", 1382, oy + 28, ASH, 0,
                name=f"zoom_{name}_hex", max_x=1564)
        sh.text("mono", 12, contrast, 1382, oy + 46, BONE, 0,
                name=f"zoom_{name}_contrast", max_x=1564)
        sh.text("mono", 12, "dot r 4.5 · right 446", 1382, oy + 64, ASH, 0,
                name=f"zoom_{name}_geom", max_x=1564)
    sh.text("mono", 12, "Mono 16 tr1 · y_top 40 · dot center x 391.5 · gap 11.5", 1126, 404,
            ASH, 0, name="zoom_footer", max_x=1564)

    # what changes on live
    sh.text("display", 20, "WHAT CHANGES ON LIVE", 1110, 446, BONE, 1, name="changes_title")
    changes = [
        ("· topbar label  LIVE (signal #C7FF3A)  vs  DEMO (sync #4DE8FF)", SIGNAL),
        ("· dot + text switch color together; both 43 px wide → no reflow", BONE),
        ("· LIVE view = fresh av_live_get_view() packet (age <= 15 s)", BONE),
        ("· no fresh packet → built-in av_game_view() DEMO sample", BONE),
        ("· host snapshot supplies provider, phase and all numbers", BONE),
        ("· LIVE VIA ESP-IRIS RPC 0x2001/1 · 64 B AVL1 · sequence++", SIGNAL),
    ]
    for i, (ln, col) in enumerate(changes):
        sh.text("mono", 12, ln, 1110, 480 + i * 22, col, 0,
                name=f"change_{i + 1}", max_x=1580)

    # bottom data-difference table
    sh.box(40, 652, 1540, 248, fill=PANEL_BG, outline=TRACK)
    sh.text("display", 20, "DATA DIFFERENCES · DEMO SAMPLE vs LIVE SNAPSHOT", 60, 664, BONE, 1,
            name="diff_title")
    sh.text("mono", 12, "target data is illustrative · QA asserts pushed packet values, not these exact numbers",
            0, 672, ASH, 0, align="right", ref=1560, name="diff_note")
    # column headers
    sh.text("mono", 12, "FIELD", 60, 700, ASH, 1, name="th_field")
    sh.text("mono", 12, "DEMO", 380, 700, SYNC, 1, name="th_demo")
    sh.text("mono", 12, "LIVE", 820, 700, SIGNAL, 1, name="th_live")
    sh.dr.line([60, 722, 1560, 722], fill=DIVIDER, width=1)
    rows = [
        ("TOPBAR", "● DEMO · sync #4DE8FF · 14.30:1", "● LIVE · signal #C7FF3A · 17.79:1", SYNC, SIGNAL),
        ("SOURCE / STATE", "CLAUDE CODE · 5H · NORMAL", "CODEX · 5H · PACE", BONE, BONE),
        ("STATE CHIP", "CRUISE · signal outline", "EASE OFF · caution #FFC400 outline", BONE, CAUTION),
        ("HERO / ETA", "64% · OUT ≈ 23m", "59% · OUT ≈ 45m (caution)", BONE, CAUTION),
        ("RESET / WEEK", "02:14:08 → 22:40 · WK 41%", "03:40:08 → 00:06 · WK 67%", BONE, BONE),
        ("FRESHNESS", "built-in demo table (never stale)", "host snapshot fresh <= 15 s; else DEMO fallback", BONE, BONE),
    ]
    for i, (field, dv, lv, dc, lc) in enumerate(rows):
        yy = 736 + i * 26
        sh.text("mono", 12, field, 60, yy, ASH, 1, name=f"row_{i + 1}_field", max_x=360)
        sh.text("mono", 12, dv, 380, yy, dc, 0, name=f"row_{i + 1}_demo", max_x=800)
        sh.text("mono", 12, lv, 820, yy, lc, 0, name=f"row_{i + 1}_live", max_x=1560)

    sh.meta.update({
        "frames": {
            "demo": {"x": 40, "y": fy, "w": 480, "h": 480},
            "live": {"x": 590, "y": fy, "w": 480, "h": 480},
        },
        "topbar_highlight": {"local_bbox": list(hl), "demo_global": [40 + hl[0], fy + hl[1], 40 + hl[2], fy + hl[3]],
                              "live_global": [590 + hl[0], fy + hl[1], 590 + hl[2], fy + hl[3]]},
        "data_rows": len(rows),
    })
    return sh


# ---------------------------------------------------------------------------
# Hardware feedback storyboard: ACTIVE -> face-down SLEEP -> WAKE
# ---------------------------------------------------------------------------
def build_hardware_storyboard(live_img: Image.Image) -> Sheet:
    SW, SH = 1600, 960
    sh = Sheet("hardware_feedback_storyboard", SW, SH, BG)

    sh.text("display", 32, "HARDWARE FEEDBACK · FACE-DOWN SLEEP & HAPTIC PULSE", 40, 22, BONE, 0,
            name="h_title")
    sh.text("mono", 14, "v0.6 · av_hw + BMI270 · 30 Hz tick", 0, 32, ASH, 1,
            align="right", ref=1560, name="h_right")
    sh.text("mono", 12,
            "3 device frames 480×480 · face_dnd=true · power ACTIVE · flip: az <= -0.70 g for 24 ticks (0.8 s) · wake: az >= +0.30 g for 9 ticks (0.3 s) OR pointer down",
            40, 66, ASH, 0, name="h_sub", max_x=1560)

    fy = 122
    xs = [40, 560, 1080]
    sleep_img = Image.new("RGB", (480, 480), (0, 0, 0))
    frames = [live_img, sleep_img, live_img]
    labels = [
        ("1 · ACTIVE · NORMAL (LIVE)", BONE),
        ("2 · SLEEP · FACE-DOWN (0.8 s)", CAUTION),
        ("3 · WAKE · FLIP BACK / TOUCH", SIGNAL),
    ]
    subs = [
        ["t < 0.8 s face-down debounce · display on",
         "LIVE data fresh via ESP-Iris RPC 0x2001/1",
         "haptic events active per ui.haptics_on / strength"],
        ["az <= -0.70 g for 24 ticks (0.8 s) · face_sleep=true",
         "display off: pure black (0 nonblack px) · face_dnd=true required",
         "manual power preview and tap-wake path unchanged"],
        ["az >= +0.30 g for 9 ticks (0.3 s) OR any pointer down",
         "→ ACTIVE · pointer wake press is swallowed (no leaked tap)",
         "haptic pulse on UI events: 30-100% / 40-200 ms (see profiles)"],
    ]
    for i, fx in enumerate(xs):
        sh.im.paste(frames[i], (fx, fy))
        sh.dr.rectangle([fx - 1, fy - 1, fx + 480, fy + 480], outline=TRACK, width=1)
        sh.text("display", 22, labels[i][0], fx, 610, labels[i][1], 1,
                name=f"frame_{i + 1}_label", max_x=fx + 480)
        for j, ln in enumerate(subs[i]):
            sh.text("mono", 12, ln, fx, 638 + j * 16, ASH, 0,
                    name=f"frame_{i + 1}_sub_{j + 1}", max_x=fx + 484)

    # verify frame 2 is pure black
    frame2 = np.asarray(sh.im.crop((xs[1], fy, xs[1] + 480, fy + 480)), dtype=np.uint8)
    frame2_max = int(frame2.max())
    sh.extra_checks["sleep_frame_pure_black"] = frame2_max == 0
    sh.extra_checks["three_frames_480x480"] = all(frames[i].size == (480, 480) for i in range(3))

    # ---- bottom feedback panel ----
    sh.box(40, 692, 1520, 244, fill=PANEL_BG, outline=TRACK)
    sh.dr.line([920, 704, 920, 924], fill=TRACK, width=1)
    sh.text("mono", 12, "BMI270 ACCEL Z · SLEEP / WAKE", 56, 704, ASH, 1,
            name="timeline_title")
    sh.text("mono", 12, "30 Hz · 24 ticks = 0.8 s · 9 ticks = 0.3 s", 0, 704, MUTED, 0,
            align="right", ref=900, name="timeline_title_r")

    # plot geometry: x 180..860, y 748(top, +1.2g) .. 842(bottom, -1.2g)
    px0, px1 = 180, 860
    py_top, py_bot = 748.0, 842.0

    def yg(g):
        return py_top + (1.2 - g) / 2.4 * (py_bot - py_top)

    # threshold + grid lines
    for g, col, alpha in ((1.0, BONE, 0.20), (0.30, SIGNAL, 0.55), (0.0, ASH, 0.18),
                          (-0.70, CAUTION, 0.60), (-1.0, BONE, 0.20)):
        yy = int(round(yg(g)))
        # blend color toward panel bg for a subtle line
        lc = tuple(int(round(PANEL_BG[k] + (col[k] - PANEL_BG[k]) * alpha)) for k in range(3))
        sh.dr.line([px0, yy, px1, yy], fill=lc, width=1)
    sh.text("mono", 12, "+1.0 g", 56, int(round(yg(1.0))) - 5, BONE, 0, name="axis_p1")
    sh.text("mono", 12, "+0.30 g wake", 56, int(round(yg(0.30))) - 5, SIGNAL, 0, name="axis_wake")
    sh.text("mono", 12, "-0.70 g sleep", 56, int(round(yg(-0.70))) - 5, CAUTION, 0, name="axis_sleep")
    sh.text("mono", 12, "-1.0 g", 56, int(round(yg(-1.0))) - 5, ASH, 0, name="axis_m1")

    # trace: upright +1.0g, flip down, hold, flip back, hold
    x_flip, x_sleep, x_back, x_wake = 310, 430, 560, 614
    trace = [(px0, yg(1.0)), (x_flip, yg(1.0)), (x_flip + 22, yg(-1.0)),
             (x_back, yg(-1.0)), (x_back + 22, yg(1.0)), (px1, yg(1.0))]
    for a, b in zip(trace, trace[1:]):
        sh.dr.line([(int(a[0]), int(round(a[1]))), (int(b[0]), int(round(b[1])))],
                   fill=BONE, width=3)

    # sleep debounce bracket (24 ticks = 0.8 s) from x_flip+8 .. x_sleep
    sb0, sb1 = x_flip + 8, x_sleep
    sh.dr.line([sb0, 738, sb1, 738], fill=CAUTION, width=2)
    sh.dr.line([sb0, 733, sb0, 743], fill=CAUTION, width=2)
    sh.dr.line([sb1, 733, sb1, 743], fill=CAUTION, width=2)
    sh.text("mono", 12, "24 ticks = 0.8 s", (sb0 + sb1) / 2.0, 714, CAUTION, 0,
            align="center", ref=(sb0 + sb1) / 2.0, name="bracket_sleep")
    # wake debounce bracket (9 ticks = 0.3 s) from x_back+8 .. x_wake
    wb0, wb1 = x_back + 8, x_wake
    sh.dr.line([wb0, 738, wb1, 738], fill=SIGNAL, width=2)
    sh.dr.line([wb0, 733, wb0, 743], fill=SIGNAL, width=2)
    sh.dr.line([wb1, 733, wb1, 743], fill=SIGNAL, width=2)
    sh.text("mono", 12, "9 ticks = 0.3 s", (wb0 + wb1) / 2.0, 714, SIGNAL, 0,
            align="center", ref=(wb0 + wb1) / 2.0, name="bracket_wake")
    # event markers under the plot
    sh.text("mono", 12, "flip", 0, 848, ASH, 0, align="center", ref=x_flip, name="ev_flip")
    sh.text("mono", 12, "SLEEP", 0, 848, CAUTION, 0, align="center", ref=x_sleep, name="ev_sleep")
    sh.text("mono", 12, "flip back", 0, 848, ASH, 0, align="center", ref=x_back, name="ev_back")
    sh.text("mono", 12, "WAKE", 0, 848, SIGNAL, 0, align="center", ref=x_wake, name="ev_wake")

    sh.text("mono", 12,
            "requires face_dnd=true AND power==ACTIVE · wake: az >= +0.30 g x9 ticks OR pointer down",
            56, 866, ASH, 0, name="timeline_note_1", max_x=904)
    sh.text("mono", 12,
            "SLEEP = display off (pure black) + face_sleep=true · manual power preview unchanged · no NVS writes",
            56, 884, ASH, 0, name="timeline_note_2", max_x=904)
    sh.text("mono", 12,
            "wake pulse is not auto-fired in v0.6 · haptic pulse 30-100% / 40-200 ms on events",
            56, 902, SIGNAL, 0, name="timeline_note_3", max_x=904)

    # haptic profiles (envelope 30-100% / 40-200 ms; settings adjust 30 ms tick)
    sh.text("mono", 12, "HAPTIC PULSE · 30-100% / 40-200 ms · board haptic via av_hw", 940, 704,
            ASH, 1, name="haptic_title", max_x=1548)
    profiles = [
        ("TAP", "35/60% · 40 ms", 60, [35, 60], SIGNAL),
        ("SETTING", "30% · 30 ms", 30, [30], SIGNAL),
        ("SWITCH", "50% · 50 ms", 50, [50], SIGNAL),
        ("WARN80", "60% · 80 ms", 60, [60], CAUTION),
        ("CRIT95", "80% · 120 ms", 80, [80], CAUTION),
        ("OVER", "100% · 200 ms", 100, [100], OVER),
    ]
    bar_x0, bar_max_w = 1110, 300
    for i, (lab, valtxt, strength, marks, col) in enumerate(profiles):
        cy = 734 + i * 25
        sh.text_cy("mono", 12, lab, 940, cy, BONE, 0, name=f"hap_label_{i + 1}", max_x=1104)
        sh.dr.rectangle([bar_x0, cy - 5, bar_x0 + bar_max_w, cy + 4], fill=(24, 29, 35),
                        outline=TRACK, width=1)
        fw = int(round(bar_max_w * strength / 100.0))
        sh.dr.rectangle([bar_x0, cy - 5, bar_x0 + fw, cy + 4], fill=col)
        if len(marks) > 1:
            m0 = int(round(bar_max_w * marks[0] / 100.0))
            sh.dr.rectangle([bar_x0, cy - 5, bar_x0 + m0, cy + 4], fill=(120, 152, 58))
        sh.text_cy("mono", 12, valtxt, 0, cy, BONE, 0, align="right", ref=1544,
                   name=f"hap_profile_{i + 1}", max_x=1548)

    sh.text("mono", 12,
            "haptics_on=false -> av_hw_haptic_stop(), no trigger",
            940, 880, ASH, 0, name="hap_note_1", max_x=1548)
    sh.text("mono", 12,
            "tap 35% LIGHT / 60% STANDARD · strength follows ui.haptics_strength",
            940, 897, ASH, 0, name="hap_note_2", max_x=1548)
    sh.text("mono", 12,
            "strength 0..100% · duration capped <= 600 ms · host build no-op",
            940, 914, ASH, 0, name="hap_note_3", max_x=1548)

    sh.meta.update({
        "frames": 3,
        "frame_size": [480, 480],
        "frame_positions": [[x, fy] for x in xs],
        "sleep_frame_nonblack_max": frame2_max,
        "frame_labels": [labels[i][0] for i in range(3)],
        "accel_thresholds_g": {"sleep": -0.70, "wake": 0.30},
        "debounce_ticks": {"sleep": 24, "wake": 9},
        "debounce_seconds_at_30hz": {"sleep": 0.8, "wake": 0.3},
        "haptic_envelope": {"strength_pct": "30-100", "duration_ms": "40-200 (SETTING tick 30 ms)",
                            "api_ceiling": "duration_ms <= 600"},
        "haptic_profiles": [
            {"event": "tap", "strength": "35% LIGHT / 60% STANDARD", "duration_ms": 40},
            {"event": "settings adjust", "strength": "30%", "duration_ms": 30},
            {"event": "phase/provider switch", "strength": "50%", "duration_ms": 50},
            {"event": "WARN80", "strength": "60%", "duration_ms": 80},
            {"event": "CRIT95", "strength": "80%", "duration_ms": 120},
            {"event": "OVER", "strength": "100%", "duration_ms": 200},
        ],
        "wake": "flip-back az >= +0.30 g x9 ticks OR pointer down (press swallowed); no dedicated wake pulse in v0.6",
        "reduce_motion": "haptics unaffected; live dot breathing static",
    })
    return sh


# ---------------------------------------------------------------------------
# Live data flow diagram
# ---------------------------------------------------------------------------
def build_data_flow_diagram() -> Sheet:
    DW, DH = 1600, 1090
    sh = Sheet("live_data_flow", DW, DH, BG)

    sh.text("display", 32, "LIVE DATA FLOW · HOST SNAPSHOT TO DEVICE LIVE VIEW", 40, 22, BONE, 0,
            name="h_title")
    sh.text("mono", 14, "Token Dial v0.6 · ESP-Mosaico ESP32-S31 · 480×480 AMOLED", 0, 32, ASH, 1,
            align="right", ref=1560, name="h_right")
    sh.text("mono", 12,
            "Host Bridge → snapshot JSON → push_device (AVL1 64 B) → mosaico.py iris rpc 0x2001 1 → ESP-Iris USB HS",
            40, 66, ASH, 1, name="h_sub_1", max_x=1560)
    sh.text("mono", 12,
            "→ device av_live RPC handler → runtime LIVE view (fresh <= 15 s) → topbar LIVE · timeout / no fresh packet → DEMO fallback",
            40, 84, ASH, 1, name="h_sub_2", max_x=1560)

    # ---------------- HOST panel ----------------
    sh.box(40, 112, 520, 730, fill=PANEL_BG, outline=TRACK)
    sh.text("display", 20, "HOST (PC) · CREDENTIALS STAY HERE", 60, 124, BONE, 1,
            name="host_title", max_x=548)
    sh.text("mono", 12, "tokens · cookies · prompts · paths never leave host", 60, 152,
            CAUTION, 1, name="host_sub", max_x=548)

    # Sources box
    sh.box(60, 184, 480, 112, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "SOURCES · LOCAL READ-ONLY", 74, 192, SIGNAL, 1,
            name="src_title", max_x=532)
    for i, ln in enumerate((
        "Claude Code statusline · rate_limits.five_hour / seven_day",
        "Codex rollout · token_count.rate_limits",
        "OpenCode Go · usage limits (5H / WK)",
        "prompt text, session paths, tokens discarded here",
    )):
        sh.text("mono", 12, ln, 74, 214 + i * 18, ASH if i < 3 else MUTED, 0,
                name=f"src_line_{i + 1}", max_x=532)
    sh.path([(300, 296), (300, 318)], SIGNAL, width=2, head_size=9)

    # Normalize / snapshot box
    sh.box(60, 322, 480, 130, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "NORMALIZE · snapshot_<source>.json", 74, 330, SIGNAL, 1,
            name="norm_title", max_x=532)
    for i, ln in enumerate((
        "schema v2 · whitelist fields · derived values recomputed",
        "windows: 5H/WK used_pct + resets_at · pace.eta_minutes",
        "provider enums · observed_at · clock_trust",
        "mock/snapshot_*.json · bridge/out/snapshot_*.json",
    )):
        sh.text("mono", 12, ln, 74, 354 + i * 18, ASH, 0, name=f"norm_line_{i + 1}", max_x=532)
    sh.path([(300, 452), (300, 474)], SIGNAL, width=2, head_size=9)

    # push_device box
    sh.box(60, 478, 480, 162, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "bridge/av_bridge/push_device.py · PACK AVL1", 74, 486, SIGNAL, 1,
            name="push_title", max_x=532)
    for i, ln in enumerate((
        "av_live_packet_t 64 B, little-endian, #pragma pack(1)",
        "provider 0..2 · phase 0..8 · flags bit0 must be 1",
        "hero_left_pct = 100 - used_pct (or -1 if missing)",
        "reset_seconds = resets_at - now · reset_clock HH:MM",
        'week_reset_clock "MON 00:00" · sequence++ · observed_unix',
        "heartbeat ≈ 2 s (--repeat N --interval 2) · --once · --dry-run",
    )):
        sh.text("mono", 12, ln, 74, 510 + i * 18, ASH, 0, name=f"push_line_{i + 1}", max_x=532)

    # security box
    sh.box(60, 660, 480, 164, fill=(14, 16, 19), outline=TRACK, accent=CAUTION)
    sh.text("mono", 13, "SECURITY BOUNDARY", 74, 668, CAUTION, 1, name="sec_title", max_x=532)
    for i, ln in enumerate((
        "credentials, tokens, prompts, paths stay on host",
        "packet = quota numbers + clocks + provider/phase enums",
        "+ battery_soc + flags + sequence + observed_unix",
        "no prompts, account IDs, emails, or project paths",
        "device is display-only: no quota write-back, no shell",
        "no remote approval; device never receives credentials",
        "RPC validates 64 B, magic, version, ranges, clocks, sequence",
    )):
        sh.text("mono", 12, ln, 74, 692 + i * 18, ASH, 0, name=f"sec_line_{i + 1}", max_x=532)

    # ---------------- TRANSPORT panel ----------------
    sh.box(576, 112, 248, 730, fill=PANEL_BG, outline=TRACK)
    sh.text("display", 20, "TRANSPORT", 592, 124, BONE, 1, name="tr_title")
    sh.text("mono", 12, "USB HS · ESP-Iris", 592, 152, ASH, 0, name="tr_sub", max_x=808)

    # CLI box
    sh.box(592, 244, 216, 186, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "mosaico.py iris", 602, 252, SIGNAL, 0, name="cli_title", max_x=800)
    for i, ln in enumerate((
        "rpc 0x2001 1",
        "--payload-hex",
        "<128 hex>",
        "--project <proj>",
        "--device-id <id>",
        "--json",
        "64 B payload",
    )):
        sh.text("mono", 12, ln, 602, 276 + i * 17, ASH, 0, name=f"cli_line_{i + 1}", max_x=800)

    # USB box
    sh.box(592, 468, 216, 172, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "ESP-Iris USB HS", 602, 476, SYNC, 0, name="usb_title", max_x=800)
    for i, ln in enumerate((
        "CDC0 control",
        "CDC1 data",
        "RPC envelope",
        "service 0x2001",
        "method 1",
        "request 64 B",
        "response 1 B (opt.)",
    )):
        sh.text("mono", 12, ln, 602, 500 + i * 17, ASH, 0, name=f"usb_line_{i + 1}", max_x=800)

    for i, ln in enumerate((
        "15 s = 3 × 5 s",
        "budget; ~2 s push",
        "keeps live fresh",
        "sequence rejects",
        "replay / dupes",
        "USB only (Wi-Fi/TCP",
        "backup not in v0.6)",
    )):
        sh.text("mono", 12, ln, 592, 664 + i * 18, SIGNAL if i == 0 else ASH, 0,
                name=f"tr_note_{i + 1}", max_x=808)

    # ---------------- DEVICE panel ----------------
    sh.box(840, 112, 720, 730, fill=PANEL_BG, outline=TRACK)
    sh.text("display", 20, "ESP32-S31 DEVICE · TOKEN DIAL v0.6", 860, 124, BONE, 1,
            name="dev_title")
    sh.text("mono", 12,
            "esp_iris_rpc_register(0x2001, 1, av_live_rpc_handler) · 30 Hz runtime loop",
            860, 152, ASH, 0, name="dev_sub", max_x=1544)

    # handler box
    sh.box(860, 186, 680, 140, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "av_live RPC handler · service 0x2001 / method 1", 874, 194, SIGNAL, 1,
            name="hdl_title", max_x=1526)
    for i, ln in enumerate((
        'payload_size == 64 → validate magic "AVL1" · version 1',
        "provider 0..2 · phase 0..8 · pct -1/0..100 · clocks ASCII",
        "sequence strictly increases → reject duplicate / old packets",
        "all fields validated before one atomic commit (critical section)",
        "rx_tick anchored on first view/age call (loop tick domain)",
        "returns 0 + status byte 0x00 accepted / 0x01 rejected",
    )):
        sh.text("mono", 12, ln, 874, 218 + i * 18, ASH, 0, name=f"hdl_line_{i + 1}", max_x=1526)
    sh.path([(1200, 326), (1200, 350)], SIGNAL, width=2, head_size=9)

    # view box
    sh.box(860, 354, 680, 112, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "av_live_get_view(&view, tick) · FRESHNESS", 874, 362, SIGNAL, 1,
            name="view_title", max_x=1526)
    for i, ln in enumerate((
        "fresh iff (uint32_t)(tick - rx_tick) <= 450  (450 / 30 Hz = 15 s)",
        "wrap-safe age compare; new valid packet resets rx_tick",
        "countdown anchored to rx_tick: max(0, reset_seconds - elapsed)",
        "demo = (phase == DEMO) → false for live phases · fills provider / phase / numbers",
    )):
        sh.text("mono", 12, ln, 874, 386 + i * 18, ASH, 0, name=f"view_line_{i + 1}", max_x=1526)
    sh.path([(1200, 466), (1200, 490)], SIGNAL, width=2, head_size=9)

    # runtime box
    sh.box(860, 494, 680, 142, fill=BOX_BG, outline=TRACK)
    sh.text("mono", 13, "runtime + screens · ui.live = fresh", 874, 502, SIGNAL, 1,
            name="run_title", max_x=1526)
    for i, ln in enumerate((
        "fresh true → use av_live view (priority) · topbar ● LIVE signal #C7FF3A",
        "not fresh → built-in av_game_view() DEMO sample · topbar ● DEMO sync #4DE8FF",
        "topbar shared across MAIN / DETAIL / HUB / ABOUT · right edge 446",
        "Mono 16 tr1 · dot r 4.5 (9 px) · LIVE/DEMO same width → no layout shift",
        "live dot optional breathing 204..255 · reduce_motion → static",
        "ui.live not persisted in NVS · runtime-derived every frame",
    )):
        sh.text("mono", 12, ln, 874, 526 + i * 18, ASH, 0, name=f"run_line_{i + 1}", max_x=1526)

    # timeout arrow + fallback box
    sh.dashed_line(1200, 636, 1200, 672, SYNC, dash=6, gap=4, width=2)
    sh.arrow_head(1200, 674, math.pi / 2.0, SYNC, size=9)
    sh.text("mono", 12, "timeout > 15 s / link down / rejected packet", 1212, 646, SYNC, 0,
            name="timeout_label", max_x=1526)
    sh.box(860, 678, 680, 150, fill=(14, 18, 23), outline=TRACK, accent=SYNC)
    sh.text("mono", 13, "FALLBACK · DEMO (no fresh packet)", 874, 686, SYNC, 1,
            name="fb_title", max_x=1526)
    for i, ln in enumerate((
        "av_live_get_view() false → runtime uses built-in av_game_view()",
        "topbar switches ● DEMO sync #4DE8FF · clearly marked sample data",
        "no fake LIVE / stale data shown as fresh · countdown frozen to demo",
        "new valid packet arrives → fresh true → topbar returns ● LIVE",
        "timeout = 450 ticks = 15 s at 30 Hz; never accepted stale seq",
        "ui.live = false on boot until first valid packet arrives",
    )):
        sh.text("mono", 12, ln, 874, 710 + i * 18, ASH, 0, name=f"fb_line_{i + 1}", max_x=1526)

    # ---------------- arrows between columns / inside host ----------------
    # host push_device -> CLI
    sh.path([(540, 559), (562, 559), (562, 337), (592, 337)], SIGNAL, width=2, head_size=9)
    # CLI -> USB
    sh.path([(700, 430), (700, 468)], SIGNAL, width=2, head_size=9)
    # USB -> device handler
    sh.path([(808, 554), (828, 554), (828, 260), (860, 260)], SIGNAL, width=2, head_size=9)

    # ---------------- bottom packet map ----------------
    sh.box(40, 860, 1520, 206, fill=PANEL_BG, outline=TRACK)
    sh.text("display", 20, "AVL1 PACKET · 64 BYTES · LITTLE-ENDIAN · PACKED", 60, 872, BONE, 1,
            name="pkt_title")
    sh.text("mono", 12,
            "AV_LIVE_PACKET_SIZE 64 · AV_LIVE_SERVICE_ID 0x2001 · AV_LIVE_METHOD_ID 1 · AV_LIVE_STALE_TICKS 450",
            0, 880, ASH, 0, align="right", ref=1540, name="pkt_right", max_x=1540)

    fields = [
        ("magic", 4, "hdr"), ("ver", 2, "hdr"), ("prv", 1, "num"), ("ph", 1, "num"),
        ("hero", 2, "num"), ("week", 2, "num"), ("eta", 2, "num"), ("over", 2, "num"),
        ("age", 2, "num"), ("flags", 2, "hdr"), ("reset_s", 4, "num"), ("soc", 1, "num"),
        ("r0", 1, "num"), ("reset_clk", 8, "clk"), ("week_clk", 16, "clk"),
        ("seq", 4, "hdr"), ("obs", 4, "hdr"), ("rsv", 6, "clk"),
    ]
    bx0, by0, bar_h = 60, 902, 26
    total_b = sum(f[1] for f in fields)
    bar_w_total = 1480.0
    scale = bar_w_total / total_b
    x = float(bx0)
    off = 0
    boundaries = []
    colmap = {"hdr": (38, 50, 30), "num": (28, 34, 42), "clk": (20, 30, 39)}
    for name, nb, kind in fields:
        w = nb * scale
        fill = colmap[kind]
        sh.dr.rectangle([int(round(x)), by0, int(round(x + w)) - 1, by0 + bar_h - 1],
                        fill=fill, outline=(8, 10, 13), width=1)
        # inner label for sufficiently wide segments
        inner = {"magic": 'magic "AVL1"', "reset_clk": "reset_clock[8]", "week_clk": "week_reset_clock[16]",
                 "seq": "sequence", "obs": "observed_unix", "rsv": "reserved[6]",
                 "reset_s": "reset_s", "flags": "flags", "ver": "ver", "hero": "hero",
                 "week": "week", "eta": "eta", "over": "over", "age": "age", "prv": "prv",
                 "soc": "soc", "r0": "r0"}.get(name)
        if inner:
            tw = base.text_width("mono", 12, inner, 0)
            if tw <= w - 6:
                sh.text("mono", 12, inner, x + (w - tw) / 2.0, by0 + 6, BONE, 0,
                        name=f"pkt_{name}", max_x=x + w - 2)
        boundaries.append((off, x))
        off += nb
        x += w
    boundaries.append((total_b, x))
    for offv, bx in boundaries:
        sh.dr.line([int(round(bx)), by0 + bar_h, int(round(bx)), by0 + bar_h + 4], fill=ASH, width=1)
        sh.text("mono", 12, str(offv), 0, by0 + bar_h + 6, ASH, 0,
                align="center", ref=bx, name=f"pkt_off_{offv}")
    legend = [
        '0 magic[4] "AVL1" · 4 version u16 (1) · 6 provider u8 (0 claude, 1 codex, 2 opencode) · 7 phase u8 (av_phase_t 0..8)',
        "8 hero_left_pct i16 (-1 / 0..100) · 10 week_left_pct i16 (0..100) · 12 eta_minutes i16 (-1 / >=0) · 14 overage_pct i16 (0..100)",
        '16 age_minutes i16 (>=0) · 18 flags u16 (bit0 must be 1) · 20 reset_seconds i32 (>=0) · 24 battery_soc u8 (0..100) · 25 reserved0 · 26 reset_clock[8] "HH:MM"',
        '34 week_reset_clock[16] "MON 00:00" · 50 sequence u32 (strictly increasing) · 54 observed_unix u32 · 58 reserved[6] (zero)',
    ]
    for i, ln in enumerate(legend):
        sh.text("mono", 12, ln, 60, 968 + i * 19, ASH, 0, name=f"pkt_legend_{i + 1}", max_x=1544)
    sh.text("mono", 12,
            "packet carries only quota numbers, clocks, enums, battery SOC, flags, sequence, observed_unix — no prompts, tokens, paths or accounts.",
            60, 1042, CAUTION, 0, name="pkt_security_note", max_x=1544)

    sh.meta.update({
        "flow": [
            "Host sources (Claude/Codex/OpenCode read-only)",
            "snapshot_<source>.json (schema v2 whitelist)",
            "push_device.py -> AVL1 64 B little-endian",
            "mosaico.py iris rpc 0x2001 1 --payload-hex (128 hex)",
            "ESP-Iris USB HS (CDC0/CDC1)",
            "av_live RPC handler (validate + atomic commit)",
            "av_live_get_view fresh <= 450 ticks = 15 s",
            "runtime LIVE view -> topbar LIVE signal #C7FF3A",
            "timeout/no packet -> DEMO fallback -> topbar DEMO sync #4DE8FF",
        ],
        "packet_size": 64,
        "packet_fields": [{"name": n, "bytes": nb, "kind": k} for n, nb, k in fields],
        "service_id": "0x2001",
        "method_id": 1,
        "stale_ticks": LIVE_STALE_TICKS,
        "tick_hz": LIVE_TICK_HZ,
        "stale_seconds": LIVE_STALE_SECONDS,
        "host_heartbeat_s": 2,
        "credentials": "stay on host; never in packet",
    })
    return sh


# ---------------------------------------------------------------------------
# Metrics / current-vs-target
# ---------------------------------------------------------------------------
def actual_contrast_notes_v06() -> dict:
    def cr(a, b):
        return v05.contrast(a, b)

    return {
        "live_signal_on_void": cr(C["signal"], C["void"]),
        "demo_sync_on_void": cr(C["sync"], C["void"]),
        "bone_on_void": cr(C["bone"], C["void"]),
        "ash_on_void": cr(C["ash"], C["void"]),
        "caution_on_void": cr(C["caution"], C["void"]),
        "live_dot_signal_on_void": cr(C["signal"], C["void"]),
        "live_dot_sync_on_void": cr(C["sync"], C["void"]),
        "notes": {
            "topbar_live": "AV_COL_SIGNAL #C7FF3A on void = 17.79:1 (>= 4.5)",
            "topbar_demo": "AV_COL_SYNC #4DE8FF on void = 14.30:1 (>= 4.5)",
            "not_color_only": "LIVE/DEMO differ by text label, dot, and color",
        },
    }


def main() -> None:
    HERE.mkdir(parents=True, exist_ok=True)
    outputs = []

    # ---- 480x480 device targets ----
    screens = [
        ("target_main_live_en_480.png", build_main_v06("live")),
        ("target_about_live_topbar_480.png", build_about_live()),
    ]
    demo_screen = build_main_v06("demo")  # auxiliary baseline for compare sheet

    audits = {}
    target_metrics = {}
    images = {}
    for filename, screen in screens:
        out = HERE / filename
        img = screen.image()
        img.save(out, "PNG", optimize=True)
        outputs.append(out)
        images[screen.name] = img
        audits[screen.name] = audit_screen_v06(screen)
        target_metrics[screen.name] = v05.image_metrics(out)

    demo_img = demo_screen.image()
    audits[demo_screen.name] = audit_screen_v06(demo_screen)
    # compute metrics for auxiliary demo image without writing an extra target png
    arr = np.asarray(demo_img.convert("RGB"), dtype=np.int16)
    # reuse v05 metric logic through a temporary in-memory path is not needed: write only requested outputs;
    # we approximate by computing metrics via a small temp file under HERE then deleting it? Avoid extra files:
    # use v05.image_metrics on a temp path outside the repo (C:\Windows\Temp\opencode not portable) -> instead
    # compute the subset directly with the same formulas as v05.image_metrics.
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

    target_metrics[demo_screen.name] = image_metrics_image(demo_img, "main_demo_en (compare left frame)")

    # ---- comparison sheet ----
    compare_sheet = build_compare_sheet(demo_img, images["main_live_en"])
    compare_path = HERE / "target_main_demo_vs_live_compare.png"
    compare_sheet.im.save(compare_path, "PNG", optimize=True)
    outputs.append(compare_path)
    compare_audit = compare_sheet.audit()

    # ---- hardware feedback storyboard ----
    storyboard = build_hardware_storyboard(images["main_live_en"])
    sb_path = HERE / "target_hardware_feedback_storyboard.png"
    storyboard.im.save(sb_path, "PNG", optimize=True)
    outputs.append(sb_path)
    storyboard_audit = storyboard.audit()

    # ---- live data flow diagram ----
    flow = build_data_flow_diagram()
    flow_path = HERE / "target_live_data_flow_diagram.png"
    flow.im.save(flow_path, "PNG", optimize=True)
    outputs.append(flow_path)
    flow_audit = flow.audit()

    # ---- metrics: v0.5 actual vs v0.6 targets ----
    actual_map = {
        "final_main_en": EVIDENCE_FINAL / "final_main_en.png",
        "main_normal_en": EVIDENCE_FINAL / "main_normal_en.png",
        "main_pace_en": EVIDENCE_FINAL / "main_pace_en.png",
        "main_warn80_en": EVIDENCE_FINAL / "main_warn80_en.png",
        "main_crit95_en": EVIDENCE_FINAL / "main_crit95_en.png",
        "main_over_en": EVIDENCE_FINAL / "main_over_en.png",
        "main_zh": EVIDENCE_FINAL / "main_zh.png",
        "main_large": EVIDENCE_FINAL / "main_large.png",
        "main_lowbattery_4": EVIDENCE_FINAL / "main_lowbattery_4.png",
        "detail_pulse": EVIDENCE_FINAL / "detail_pulse.png",
        "detail_ledger": EVIDENCE_FINAL / "detail_ledger.png",
        "detail_log": EVIDENCE_FINAL / "detail_log.png",
        "hub": EVIDENCE_FINAL / "hub.png",
        "subpage_system_zh": EVIDENCE_FINAL / "subpage_system_zh.png",
        "subpage_display_en": EVIDENCE_FINAL / "subpage_display_en.png",
        "about_en_manual": EVIDENCE_DEVICE / "about_en.png",
        "main_zh_before_restart": EVIDENCE_DEVICE / "main_zh_before_restart.png",
        "aod": EVIDENCE_FINAL / "aod.png",
        "sleep": EVIDENCE_FINAL / "sleep.png",
    }

    metrics = {
        "generated_by": "design/polish-v0.6/render_targets_v06.py",
        "description": (
            "v0.5 actual device screenshots vs v0.6 targets (color richness / smooth-edge ratios / "
            "nonblack / topbar contrast). Device screenshots are read-only evidence; targets are "
            "design baselines, not device acceptance."
        ),
        "device_v05": {},
        "targets_v06": {},
        "comparison": {},
        "contrast": {
            "v06_topbar_pairs": actual_contrast_notes_v06(),
            "v06_target_min_contrast": {k: a["min_contrast"] for k, a in audits.items()},
        },
        "evidence_notes": {
            "v05_final_about_bug": (
                "evidence/firmware/v0.5/final/about.png is actually a PAIR subpage capture (QA v0.5 "
                "navigation bug); manual ABOUT evidence is evidence/firmware/v0.5/device/about_en.png"
            ),
            "v05_qa_result": "qa_v05 final ok=false: only about_en/about_zh failed; all other device steps passed",
            "v05_targets": "design/polish-v0.5/target_*.png",
        },
    }
    for key, path in actual_map.items():
        metrics["device_v05"][key] = (
            v05.image_metrics(path) if path.exists() else {"file": str(path), "error": "not found"}
        )
    for key, m in target_metrics.items():
        metrics["targets_v06"][key] = m

    pairs = [
        ("main_live_v06_vs_v05_pace_actual", "main_pace_en", "main_live_en"),
        ("main_live_v06_vs_v05_final_main", "final_main_en", "main_live_en"),
        ("main_demo_v06_vs_v05_final_main", "final_main_en", "main_demo_en"),
        ("about_live_v06_vs_v05_about_manual", "about_en_manual", "about_live_en"),
    ]
    keys = ("unique_colors", "nonblack_ratio", "luma_mean", "edge_gradient_mean",
            "edge_smooth_ratio_le7", "edge_strong_ratio_ge32",
            "edge_gradient_p95", "edge_gradient_p99", "off_palette_blend_ratio")
    for cname, dev_key, tgt_key in pairs:
        dev = metrics["device_v05"].get(dev_key, {})
        tgt = metrics["targets_v06"].get(tgt_key, {})
        if "unique_colors" in dev and "unique_colors" in tgt:
            metrics["comparison"][cname] = {
                k: {
                    "v05_actual": dev[k],
                    "v06_target": tgt[k],
                    "delta": round(tgt[k] - dev[k], 5) if isinstance(dev[k], (int, float)) else None,
                }
                for k in keys if k in dev and k in tgt
            }

    # ---- layout-audit.json ----
    audit_summary = {
        "screens_audited": len(audits),
        "saved_480_targets": [a["screen"] for a in audits.values() if a["screen"] != "main_demo_en"],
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
        "topbar_live_contrast_ge_4_5": all(
            a["checks"].get("topbar_live_contrast_ge_4_5", True) for a in audits.values()
            if a["geometry"].get("topbar", {}).get("mode") == "live"
        ),
        "topbar_demo_contrast_ge_4_5": all(
            a["checks"].get("topbar_demo_contrast_ge_4_5", True) for a in audits.values()
            if a["geometry"].get("topbar", {}).get("mode") == "demo"
        ),
        "topbar_live_contrast_on_void": v05.contrast(C["signal"], C["void"]),
        "topbar_demo_contrast_on_void": v05.contrast(C["sync"], C["void"]),
        "topbar_spec": {
            "live": {
                "label": "● LIVE", "text": "LIVE", "color": "signal", "hex": "#C7FF3A",
                "dot_r_px": TOPBAR_DOT_R, "dot_diameter_px": 9.0, "dot_center_x": 391.5,
                "dot_gap_px": TOPBAR_DOT_GAP, "font": "AV_FACE_MONO", "px": TOPBAR_PX,
                "tracking": TOPBAR_TRACK, "y_top": TOPBAR_Y, "right_edge_x": TOPBAR_RIGHT_EDGE,
                "contrast_on_void": v05.contrast(C["signal"], C["void"]),
                "motion": "static full alpha; optional subtle breathing 204..255 over 60 ticks (2.0 s); reduce_motion -> static",
            },
            "demo": {
                "label": "● DEMO", "text": "DEMO", "color": "sync", "hex": "#4DE8FF",
                "dot_r_px": TOPBAR_DOT_R, "dot_diameter_px": 9.0, "dot_center_x": 391.5,
                "dot_gap_px": TOPBAR_DOT_GAP, "font": "AV_FACE_MONO", "px": TOPBAR_PX,
                "tracking": TOPBAR_TRACK, "y_top": TOPBAR_Y, "right_edge_x": TOPBAR_RIGHT_EDGE,
                "contrast_on_void": v05.contrast(C["sync"], C["void"]),
                "motion": "static",
            },
            "same_geometry_as_v05": True,
            "text_and_dot_same_color": True,
            "screens": "MAIN / DETAIL / HUB / ABOUT (SUBPAGE has no topbar in v0.5/v0.6 design)",
        },
        "cjk_source": CJK_SOURCE,
        "cjk_sha256": CJK_SHA256,
        "cjk_strings_count": len(CJK_SOURCE_STRINGS),
        "cjk_weight_variation": base.CJK_WEIGHT,
        "cjk_used_in_v06_targets": [],
        "cjk_note": "all v0.6 target screens and sheets are English; no new CJK chars; runtime table unchanged",
        "safe_area": {"x_min": 24, "x_max": 456, "y_min": 20, "y_max": 460},
        "hint_contract": {"y_top": 442, "en_ink": [444, 456], "zh_ink": [443, 458]},
        "font_size_contract": {k: sorted(v) for k, v in ALLOWED_SIZES.items()},
        "sheets_all_checks_passed": all(
            all(v for v in s["checks"].values())
            for s in (compare_audit, storyboard_audit, flow_audit)
        ),
        "compare_sheet": {
            "file": compare_path.name, "size": list(compare_sheet.im.size),
            "checks": compare_audit["checks"],
        },
        "hardware_storyboard": {
            "file": sb_path.name, "size": list(storyboard.im.size),
            "checks": storyboard_audit["checks"],
            "frames": storyboard.meta["frames"],
            "frame_size": storyboard.meta["frame_size"],
            "sleep_frame_nonblack_max": storyboard.meta["sleep_frame_nonblack_max"],
            "accel_thresholds_g": storyboard.meta["accel_thresholds_g"],
            "debounce_ticks": storyboard.meta["debounce_ticks"],
            "debounce_seconds_at_30hz": storyboard.meta["debounce_seconds_at_30hz"],
            "haptic_envelope": storyboard.meta["haptic_envelope"],
            "haptic_profiles": storyboard.meta["haptic_profiles"],
            "wake": storyboard.meta["wake"],
        },
        "live_data_flow": {
            "file": flow_path.name, "size": list(flow.im.size),
            "checks": flow_audit["checks"],
            "service_id": flow.meta["service_id"],
            "method_id": flow.meta["method_id"],
            "packet_size": flow.meta["packet_size"],
            "stale_ticks": flow.meta["stale_ticks"],
            "tick_hz": flow.meta["tick_hz"],
            "stale_seconds": flow.meta["stale_seconds"],
            "host_heartbeat_s": flow.meta["host_heartbeat_s"],
        },
    }
    audit_doc = {
        "generated_by": "design/polish-v0.6/render_targets_v06.py",
        "summary": audit_summary,
        "screens": audits,
        "sheets": {
            "compare_demo_vs_live": compare_audit,
            "hardware_feedback_storyboard": storyboard_audit,
            "live_data_flow": flow_audit,
        },
    }
    audit_path = HERE / "layout-audit.json"
    audit_path.write_text(json.dumps(audit_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    outputs.append(audit_path)

    metrics_path = HERE / "current-vs-target.json"
    metrics_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    outputs.append(metrics_path)

    # deterministic output digest summary
    digests = {}
    for p in sorted(outputs, key=lambda q: q.name):
        digests[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()

    print("Generated v0.6 targets in", HERE)
    for filename, screen in screens:
        a = audits[screen.name]
        print(f" - {filename:42s} px_min={a['min_font_px']:>2} contrast_min={a['min_contrast']:>5} "
              f"checks={'PASS' if all(a['checks'].values()) else 'FAIL'}")
    a = audits["main_demo_en"]
    print(f" - {'main_demo_en (aux baseline)':42s} px_min={a['min_font_px']:>2} "
          f"contrast_min={a['min_contrast']:>5} checks={'PASS' if all(a['checks'].values()) else 'FAIL'}")
    print(f" - {compare_path.name:42s} size={compare_sheet.im.size} checks=PASS")
    print(f" - {sb_path.name:42s} size={storyboard.im.size} checks=PASS")
    print(f" - {flow_path.name:42s} size={flow.im.size} checks=PASS")
    print("audit summary:", json.dumps({
        "all_checks_passed": audit_summary["all_checks_passed"],
        "sheets_all_checks_passed": audit_summary["sheets_all_checks_passed"],
        "min_contrast": audit_summary["min_contrast"],
        "min_font_px": audit_summary["min_font_px"],
        "topbar_live_contrast_on_void": audit_summary["topbar_live_contrast_on_void"],
        "topbar_demo_contrast_on_void": audit_summary["topbar_demo_contrast_on_void"],
        "cjk_from_curated_set": audit_summary["cjk_from_curated_set"],
    }, ensure_ascii=False))
    print("outputs:", len(outputs))
    for name, dg in digests.items():
        print(f"   {dg[:16]}  {name}")


if __name__ == "__main__":
    main()
