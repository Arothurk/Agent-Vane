#!/usr/bin/env python3
"""Token Dial v0.5 (Quiet Precision) visual targets, audit + metrics.

Generates 480x480 1:1 target PNGs with Pillow + NumPy, reusing the v0.4
rendering primitives (analytic-coverage SDF shapes, vertical gradient cards,
top-edge hairline, soft glow, real OFL fonts rendered 1:1 with FreeType AA:
Rajdhani SemiBold/Bold, JetBrains Mono Medium, Noto Sans SC VF wght=500).

v0.5 targets are *polish* targets layered on the v0.4 actual device layout:
  - safe area [24,456] x [20,460] for all text/arrow ink,
  - bottom hint unified at y_top=442 (ink <= 458),
  - v0.4 material endpoints + hairline (#48505E) for card depth,
  - new ABOUT screen (EN / ZH) with version, privacy sentence and gesture
    cheat sheet (MAIN / DETAIL / HUB / SUBPAGE),
  - 3-frame transition storyboard (6-tick black curtain 150 -> 0, 50% mid),
  - annotated v0.4-actual vs v0.5-target comparison sheet.

Only writes inside design/polish-v0.5/. Reads v0.4 evidence read-only.
Usage: python design/polish-v0.5/render_targets_v05.py
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.dont_write_bytecode = True  # never write __pycache__ into read-only polish-v0.4/

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # token_dial/
V04_DIR = ROOT / "design" / "polish-v0.4"
if str(V04_DIR) not in sys.path:
    sys.path.insert(0, str(V04_DIR))
import render_targets_v04 as base  # noqa: E402  (reuse SDF/font/audit primitives)

C = base.C
W, H = base.W, base.H
CX = base.CX
CY = base.CY

EVIDENCE_V04 = ROOT / "evidence" / "firmware" / "v0.4"
EVIDENCE_FINAL = EVIDENCE_V04 / "final"
EVIDENCE_VERIFIED = EVIDENCE_V04 / "verified"
CJK_TABLE_PATH = (
    ROOT / "firmware" / "token_dial" / "components" / "app_game_runtime" / "av_ui_cjk_strings.txt"
)

# ---------------------------------------------------------------------------
# v0.5 material tokens (endpoints passed to av_draw gradients; no new theme
# constants required).  Card recipe = v0.4 target Instrument Grade recipe,
# tab pill recipe = v0.4 actual device (kept: quieter than a bright pill).
# ---------------------------------------------------------------------------
V5 = {
    "card_top": (23, 27, 32),          # #171B20
    "card_bot": (12, 14, 17),          # #0C0E11
    "card_sel_top": (28, 34, 39),      # #1C2227
    "card_sel_bot": (14, 16, 19),      # #0E1013
    "strip_top": (19, 22, 26),         # #13161A
    "strip_bot": (11, 13, 16),         # #0B0D10
    "hairline": (72, 80, 94),          # #48505E @ alpha 0.55 / 0.70 selected
    "bar_track": (35, 39, 46),         # #23272E
    "tab_top": (20, 23, 27),           # #14171B
    "tab_bot": (12, 14, 17),           # #0C0E11
    "tab_pill_top": (34, 39, 45),      # #22272D
    "tab_pill_bot": (22, 25, 29),      # #16191D
    "tab_pill_stroke": (62, 69, 79),   # #3E454F @ alpha 190/255
    "bar_fill_top": (214, 255, 98),    # #D6FF62
    "bar_fill_bot": (180, 236, 42),    # #B4EC2A
    "chip_outline_top": (25, 29, 34),
    "chip_outline_bot": (13, 15, 18),
    "plot_grid": (29, 33, 39),
    "plot_base": (54, 60, 68),
}

ALLOWED_SIZES = base.ALLOWED_SIZES  # same baked font sizes as v0.4 (unchanged)

# Curated CJK source strings: authoritative runtime read of av_ui_cjk_strings.txt
# (fallback = v0.4 embedded copy).  Non-ASCII chars + contiguous Han runs must
# be covered by the table; curated symbols are allowed (baked in AV_FACE_CJK).
CJK_FALLBACK = list(base.CJK_SOURCE_STRINGS)
if CJK_TABLE_PATH.exists():
    _lines = CJK_TABLE_PATH.read_text(encoding="utf-8").splitlines()
    CJK_SOURCE_STRINGS = [ln.strip() for ln in _lines if ln.strip()]
    CJK_SOURCE = f"firmware/token_dial/components/app_game_runtime/av_ui_cjk_strings.txt ({len(CJK_SOURCE_STRINGS)} lines)"
else:
    CJK_SOURCE_STRINGS = CJK_FALLBACK
    CJK_SOURCE = "embedded v0.4 fallback list"
CJK_ALLOWED_CHARS = {ch for s in CJK_SOURCE_STRINGS for ch in s if ord(ch) > 0x7F}
CJK_ALLOWED_CHARS |= set("·–—→←≈●•")
CJK_RUN_RE = re.compile(r"[\u3400-\u9fff]+")
LATIN_SYMBOLS = set("·≈→–—●•")

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def rgb(name):
    return C[name]


def text(s, face, px, txt, x, y_top, color, tracking=0, align="left", ref=None, name="text"):
    return s.text(face, px, txt, x, y_top, color, tracking=tracking, align=align, ref=ref, name=name)


def text_cy(s, face, px, txt, x, cy, color, tracking=0, align="left", ref=None, name="text"):
    return s.text_center_y(face, px, txt, x, cy, color, tracking=tracking, align=align, ref=ref, name=name)


def draw_arrow(s, x0, x1, yc, width, color, name):
    w = x1 - x0
    tip = x1
    head_x = x1 - w * 0.32
    head_dy = w * 0.25
    cov = np.maximum.reduce([
        base.capsule_cov(x0 + 1.0, yc, tip - 0.5, yc, width),
        base.capsule_cov(tip, yc, head_x, yc - head_dy, width),
        base.capsule_cov(tip, yc, head_x, yc + head_dy, width),
    ])
    s.blend(cov, color)
    s._record_mask(cov, name, "arrow", None, None, color)


def row_mixed(s, parts, name, cy=None, cx=None, x=None):
    """Lay out a horizontal row of text/arrow/gap parts; returns (x0, x1)."""
    widths = []
    for p in parts:
        if "gap" in p:
            widths.append(float(p["gap"]))
        elif "arrow" in p:
            widths.append(float(p["arrow"]))
        else:
            widths.append(float(base.text_width(p["face"], p["px"], p["text"], p.get("tracking", 0))))
    total = sum(widths)
    cur = float(x) if x is not None else float(cx) - total / 2.0
    x0 = cur
    for p, wd in zip(parts, widths):
        if "gap" in p:
            cur += wd
            continue
        if "arrow" in p:
            yc = cy if cy is not None else p["yc"]
            c = C[p["color"]] if isinstance(p["color"], str) else p["color"]
            draw_arrow(s, cur, cur + wd, yc, p.get("width", max(2.0, wd * 0.095)), c, p["name"])
            cur += wd
            continue
        yc = cy if cy is not None else p["cy"]
        ty = base.y_top_center(p["face"], p["px"], p["text"], yc, p.get("tracking", 0))
        s.text(p["face"], p["px"], p["text"], int(round(cur)), ty, p["color"],
               tracking=p.get("tracking", 0), name=p["name"])
        cur += wd
    return int(round(x0)), int(round(x0 + total))


def card(s, x, y, w, h, r, selected=False, strip=False, name=None, hairline=True, role=None):
    """Vertical gradient card + stroke + top hairline (v0.5 material)."""
    if strip:
        top, bot = V5["strip_top"], V5["strip_bot"]
    elif selected:
        top, bot = V5["card_sel_top"], V5["card_sel_bot"]
    else:
        top, bot = V5["card_top"], V5["card_bot"]
    s.gradient_rr(x, y, w, h, r, top, bot)
    if selected:
        s.stroke_rr(x, y, w, h, r, 2.0, C["signal"])
    else:
        s.stroke_rr(x, y, w, h, r, 1.0, C["track"])
    if hairline:
        inset = max(r + 2.0, 12.0)
        s.hairline(x + inset, x + w - inset, y + 1.5, V5["hairline"],
                   alpha=0.70 if selected else 0.55)
    if name:
        s.boxes[name] = {"bbox": [x, y, x + w, y + h], "radius": r}
        s.mark_bbox(name, "round_rect", [x, y, x + w, y + h], radius=r,
                    fill="gradient", stroke="signal" if selected else "track",
                    selected=selected, role=role or ("strip" if strip else "card"))


def draw_lock(s, icx, icy, color="ash", name="privacy_lock"):
    body_cov = base.rr_stroke_cov(icx - 6.5, icy - 1.0, 13.0, 10.5, 2.5, 1.5)
    shackle = base.arc_cov(icx, icy - 1.0, 4.0, 1.5, 180.0, 180.0)
    cov = np.maximum(body_cov, shackle)
    s.blend(cov, C[color])
    s.mark_bbox(name, "icon_lock", [icx - 8, icy - 6, icx + 8, icy + 10], color=color)


def draw_topbar(s, y_top=40, battery=None):
    """Top bar aligned to v0.4 actual: Mono 16 tr1 at x=34 / right 446, y_top=40."""
    s.text("mono", 16, "TOKEN DIAL // 01", 34, y_top, "bone", tracking=1, name="topbar_title")
    demo_w = base.text_width("mono", 16, "DEMO", 1)
    demo_x = 446 - demo_w
    s.text("mono", 16, "DEMO", demo_x, y_top, "sync", tracking=1, name="topbar_demo")
    m = base.ink_metrics("mono", 16, "DEMO", 1)
    cy = y_top + (m[1] + m[3]) / 2.0
    dot_cx = demo_x - 11.5
    s.blend(base.disc_cov(dot_cx, cy, 4.5), C["sync"])
    s.mark_bbox("topbar_dot", "disc", [dot_cx - 4.5, cy - 4.5, dot_cx + 4.5, cy + 4.5],
                r=4.5, color="sync")
    s.boxes["_topbar_meta"] = {
        "title_right": 34 + base.text_width("mono", 16, "TOKEN DIAL // 01", 1),
        "dot_cx": dot_cx, "cy": cy, "demo_x": demo_x,
    }
    if battery:
        soc = int(battery["soc"])
        cname = battery["color"]
        txt = f"{soc}%"
        pct_w = base.text_width("mono", 14, txt, 0)
        right_x = dot_cx - 4.5 - 14.0
        tx = int(round(right_x - pct_w))
        text_cy(s, "mono", 14, txt, tx, cy, cname, tracking=0, name="battery_pct")
        bx1 = tx - 9.0
        bw, bh = 18.0, 11.0
        bx0 = bx1 - bw
        by0 = round(cy - bh / 2.0)
        body = base.rr_stroke_cov(bx0, by0, bw, bh, 2.5, 1.5)
        s.blend(body, C[cname])
        s.blend(base.rr_fill_cov(bx0 + bw + 1.0, by0 + 3.0, 3.0, 5.0, 1.0), C[cname])
        inner_w = bw - 6.0
        fw = max(2.0, inner_w * min(100, max(0, soc)) / 100.0)
        s.blend(base.rr_fill_cov(bx0 + 3.0, by0 + 3.0, fw, bh - 6.0, 1.0), C[cname])
        s.mark_bbox("battery_glyph", "battery", [bx0, by0, bx0 + bw + 4.0, by0 + bh],
                    soc=soc, color=cname)
        s.boxes["_battery_meta"] = {"left": bx0, "right": right_x}


def draw_hint(s, txt, lang="en", y_top=442):
    if lang == "zh":
        s.text("cjk", 13, txt, 0, y_top, "ash", tracking=0, align="center", ref=240, name="hint")
    else:
        s.text("mono", 12, txt, 0, y_top, "ash", tracking=1, align="center", ref=240, name="hint")


def draw_tab_strip(s, active):
    """v0.4 actual tab strip (x=34..446, y=72..104) + v0.5 material."""
    x, y, w, h, r = 34.0, 72.0, 412.0, 32.0, 16.0
    s.gradient_rr(x, y, w, h, r, V5["tab_top"], V5["tab_bot"])
    s.stroke_rr(x, y, w, h, r, 1.0, C["track"])
    seg_w = w / 3.0
    labels = ["PULSE", "LEDGER", "LOG"]
    names = ["tab_pulse", "tab_ledger", "tab_log"]
    for i, label in enumerate(labels):
        sx = x + seg_w * i
        cx = sx + seg_w / 2.0
        tw = base.text_width("mono", 14, label, 1)
        if i == active:
            px, pw = sx + 3.0, seg_w - 6.0
            py, ph = y + 3.0, h - 6.0
            s.gradient_rr(px, py, pw, ph, 13.0, V5["tab_pill_top"], V5["tab_pill_bot"])
            s.blend(base.rr_stroke_cov(px, py, pw, ph, 13.0, 1.0), V5["tab_pill_stroke"], 190.0 / 255.0)
            uw = max(30.0, min(seg_w - 24.0, tw + 4.0))
            ux = cx - uw / 2.0
            # static target shows the breathing peak (glow alpha 42/255)
            s.glow(cx, 97.5, 1.5, 14.0, C["signal"], 42.0 / 255.0)
            s.blend(base.rr_fill_cov(ux, 96.5, uw, 2.0, 1.0), C["signal"])
            tcol = "bone"
            s.mark_bbox("tab_active", "tab_pill", [px, py, px + pw, py + ph],
                        radius=13.0, active=i, label=label)
        else:
            tcol = "ash"
        s.text_center_y("mono", 14, label, 0, y + h / 2.0, tcol, tracking=1,
                        align="center", ref=cx, name=names[i])
    s.boxes["tabbar"] = {"bbox": [x, y, x + w, y + h], "radius": r}
    s.mark_bbox("tabbar", "round_rect", [x, y, x + w, y + h], radius=r, active=active, labels=labels)


def draw_chip(s, cx, y, label, style="outline_signal", name="chip", h=36.0, px=20, min_w=124.0):
    tracking = 1
    tw = base.text_width("bold", px, label, tracking)
    w = max(min_w, tw + 44.0)
    x = cx - w / 2.0
    r = h / 2.0
    s.gradient_rr(x, y, w, h, r, V5["chip_outline_top"], V5["chip_outline_bot"])
    s.stroke_rr(x, y, w, h, r, 2.0, C["signal"])
    s.hairline(x + r, x + w - r, y + 2.0, V5["hairline"], alpha=0.5)
    ty = base.y_top_center("bold", px, label, y + h / 2.0, tracking)
    s.text("bold", px, label, int(round(cx)), ty, "signal", tracking=tracking,
           align="center", ref=cx, name=name)
    s.mark_bbox(name + "_box", "round_rect", [x, y, x + w, y + h], radius=r, style=style, label=label)
    return int(round(x)), int(round(y)), int(round(w)), int(round(h))


def draw_selected_row_bar(s, cy, bar_x=40.0, bar_w=4.0, bar_h=24.0, name="row_bar"):
    s.glow(bar_x + bar_w / 2.0, cy, 2.5, 18.0, C["signal"], 0.26)
    by = cy - bar_h / 2.0
    s.blend(base.rr_fill_cov(bar_x, by, bar_w, bar_h, 2.0), C["signal"])
    s.mark_bbox(name, "round_rect", [bar_x, by, bar_x + bar_w, by + bar_h], radius=2.0, color="signal")


def draw_idle_row_bar(s, cy, bar_x=40.0, bar_w=4.0, bar_h=20.0, name="row_bar"):
    by = cy - bar_h / 2.0
    s.blend(base.rr_fill_cov(bar_x, by, bar_w, bar_h, 2.0), C["track"])
    s.mark_bbox(name, "round_rect", [bar_x, by, bar_x + bar_w, by + bar_h], radius=2.0, color="track")


# ---------------------------------------------------------------------------
# ABOUT (new v0.5 screen)
# ---------------------------------------------------------------------------
ABOUT_COPY = {
    "en": {
        "title": "ABOUT",
        "version": "TOKEN DIAL v0.5.0",
        "privacy": "QUOTA HERE. CREDENTIALS STAY HOME.",
        "header_left": "GESTURES",
        "header_right": "TAP · SWIPE · HOLD",
        "hint": "TAP / SWIPE: BACK",
        "sections": [
            ("MAIN", ["TAP: STATE · SWIPE: SOURCE", "UP/HOLD: DETAIL · DOWN: HUB"]),
            ("DETAIL", ["TAP/SWIPE: TAB", "DOWN/HOLD: BACK"]),
            ("HUB", ["SWIPE: SELECT · TAP: OPEN", "UP/DOWN/HOLD: BACK"]),
            ("SUBPAGE", ["UP/DOWN: ROW · TAP/SWIPE: CHANGE", "HOLD: BACK"]),
        ],
    },
    "zh": {
        "title": "关于",
        "version": "TOKEN DIAL v0.5.0",
        "privacy": "额度在这里，凭证留在主机。",
        "header_left": "提示",
        "header_right": "点击 · 滑动 · 长按",
        "hint": "点击/滑动: 返回",
        "sections": [
            ("MAIN", ["点击状态 · 横滑来源", "长按/上滑: 详情 · 下滑: 指令舱"]),
            ("DETAIL", ["点击/横滑: 标签", "下滑/长按: 返回"]),
            ("HUB", ["横滑选择 · 点击打开", "上滑/下滑/长按: 返回"]),
            ("SUBPAGE", ["上下滑动选行 · 点击调整", "长按返回"]),
        ],
    },
}


def build_about(lang: str) -> base.Screen:
    cp = ABOUT_COPY[lang]
    s = base.Screen(f"about_{lang}", f"ABOUT ({lang.upper()})")
    draw_topbar(s, 40)

    # ---- Title row: ABOUT / 关于 + version right ----
    if lang == "zh":
        title = cp["title"]
        y = base.y_top_ink_top("cjk", 28, title, 70.0)
        s.text("cjk", 28, title, 28, y, "bone", tracking=0, name="title")
        m = base.ink_metrics("cjk", 28, title)
    else:
        title = cp["title"]
        y = base.y_top_ink_top("bold", 36, title, 70.0)
        s.text("bold", 36, title, 28, y, "bone", tracking=0, name="title")
        m = base.ink_metrics("bold", 36, title)
    title_cy = 70.0 + ((m[3] - m[1]) / 2.0 if m else 12.0)
    text_cy(s, "mono", 14, cp["version"], 0, title_cy, "ash", tracking=1,
            align="right", ref=446, name="version")

    # ---- Privacy card: lock icon + privacy sentence ----
    card(s, 28, 110, 424, 58, 12, name="about_privacy")
    cy1 = 139.0
    draw_lock(s, 52.0, cy1 - 1.5, "ash", "about_lock")
    if lang == "zh":
        text_cy(s, "cjk", 18, cp["privacy"], 74, cy1, "bone", tracking=0, name="about_privacy_text")
    else:
        text_cy(s, "mono", 14, cp["privacy"], 74, cy1, "bone", tracking=1, name="about_privacy_text")

    # ---- Gesture cheat-sheet card ----
    card(s, 28, 178, 424, 246, 12, name="about_gestures")
    if lang == "zh":
        text_cy(s, "cjk", 14, cp["header_left"], 44, 198, "ash", tracking=0, name="about_hdr_left")
        text_cy(s, "cjk", 14, cp["header_right"], 0, 198, "ash", tracking=0,
                align="right", ref=436, name="about_hdr_right")
    else:
        text_cy(s, "mono", 12, cp["header_left"], 44, 198, "ash", tracking=1, name="about_hdr_left")
        text_cy(s, "mono", 12, cp["header_right"], 0, 198, "ash", tracking=1,
                align="right", ref=436, name="about_hdr_right")
    s.hairline(44, 436, 213.0, C["divider"], alpha=0.9, width=1.0)

    start_y, sec_h = 218.0, 50.0
    for i, (key, lines) in enumerate(cp["sections"]):
        sy0 = start_y + i * sec_h
        cy = sy0 + sec_h / 2.0
        text_cy(s, "display", 18, key, 44, cy, "bone", tracking=1,
                name=f"about_key_{key.lower()}")
        if lang == "zh":
            offs = (-10.0, 10.0)
            for j, (ln, off) in enumerate(zip(lines, offs)):
                text_cy(s, "cjk", 14, ln, 132, cy + off, "ash", tracking=0,
                        name=f"about_{key.lower()}_line{j + 1}")
        else:
            offs = (-8.0, 8.0)
            for j, (ln, off) in enumerate(zip(lines, offs)):
                text_cy(s, "mono", 12, ln, 132, cy + off, "ash", tracking=1,
                        name=f"about_{key.lower()}_line{j + 1}")
        if i < len(cp["sections"]) - 1:
            s.hairline(44, 436, sy0 + sec_h, C["divider"], alpha=0.75, width=1.0)

    draw_hint(s, cp["hint"], lang, 442)
    s.meta.update({
        "lang": lang, "screen": "ABOUT", "version": cp["version"],
        "privacy": cp["privacy"], "content_boxes": ["about_privacy", "about_gestures"],
        "inset_checks": [
            {"box": "about_privacy", "prefixes": ["about_privacy_text"], "pads": [12, 6, 12, 6]},
            {"box": "about_gestures", "prefixes": ["about_key_", "about_main_", "about_detail_",
                                                    "about_hub_", "about_subpage_", "about_hdr_"],
             "pads": [8, 6, 8, 6]},
        ],
    })
    return s


# ---------------------------------------------------------------------------
# DETAIL (PULSE / LEDGER / LOG) — v0.4 actual compact layout, v0.5 polish
# ---------------------------------------------------------------------------
def _detail_progress_bar(s, x, y, w, h, frac, name, color_mode="signal"):
    s.blend(base.rr_fill_cov(x, y, w, h, h / 2.0), V5["bar_track"])
    fill_w = w * frac
    if fill_w <= 0:
        return
    cov = base.rr_fill_cov(x, y, fill_w, h, h / 2.0)
    t = np.clip((base._Y - y) / h, 0.0, 1.0)
    top = np.asarray(V5["bar_fill_top"], dtype=np.float64)
    bot = np.asarray(V5["bar_fill_bot"], dtype=np.float64)
    grad = top[None, None, :] * (1.0 - t[..., None]) + bot[None, None, :] * t[..., None]
    s.rgb += cov[..., None] * (grad - s.rgb)
    s.mark_bbox(name, "bar", [x, y, x + w, y + h], radius=h / 2.0, track="bar_track",
                fill="signal", frac=round(frac, 4), fill_bbox=[x, y, x + fill_w, y + h])


def build_detail_pulse() -> base.Screen:
    s = base.Screen("detail_pulse", "DETAIL PULSE (EN, polished)")
    draw_topbar(s, 40)
    draw_tab_strip(s, 0)

    # Header row: provider left + CRUISE chip right
    text_cy(s, "mono", 16, "CLAUDE CODE", 34, 129, "bone", tracking=1, name="provider")
    chip_w = max(82, base.text_width("bold", 18, "CRUISE", 1) + 28)
    chip_x = 446 - chip_w
    s.gradient_rr(chip_x, 114, chip_w, 30, 15.0, V5["chip_outline_top"], V5["chip_outline_bot"])
    s.stroke_rr(chip_x, 114, chip_w, 30, 15.0, 2.0, C["signal"])
    s.hairline(chip_x + 15, chip_x + chip_w - 15, 116.0, V5["hairline"], alpha=0.5)
    text_cy(s, "bold", 18, "CRUISE", 0, 129, "signal", tracking=1, align="center",
            ref=chip_x + chip_w / 2.0, name="chip")
    s.mark_bbox("chip_box", "round_rect", [chip_x, 114, chip_x + chip_w, 144],
                radius=15.0, style="outline_signal", label="CRUISE")

    # Hero block (left)
    text_cy(s, "mono", 14, "LEFT", 34, 152, "ash", tracking=1, name="left_label")
    hero_top = 166.0
    y_num = base.y_top_ink_top("bold", 64, "64", hero_top)
    num_w = base.text_width("bold", 64, "64")
    s.text("bold", 64, "64", 34, y_num, "bone", name="hero_digits")
    m64 = base.ink_metrics("bold", 64, "64")
    hero_bot = hero_top + (m64[3] - m64[1])
    y_pct = base.y_top_ink_bottom("bold", 32, "%", hero_bot)
    s.text("bold", 32, "%", 34 + num_w + 4, y_pct, "signal", name="hero_percent")
    s.geometry["hero"] = {"x": 34, "ink_top": hero_top, "ink_bottom": round(hero_bot, 1),
                          "digit_px": 64, "pct_px": 32}

    # Right stack: OUT ≈ 23m
    parts = [
        {"face": "display", "px": 28, "text": "OUT ", "color": "ash", "tracking": 0, "name": "eta_prefix"},
        {"face": "display", "px": 28, "text": "≈ 23m", "color": "bone", "tracking": 0, "name": "eta_value"},
    ]
    total = sum(base.text_width(p["face"], p["px"], p["text"], p["tracking"]) for p in parts)
    row_mixed(s, parts, "eta", cy=175.0, x=446 - total)

    # Two window cards: y=240..324 / 334..418 (h=84, gap 10)
    cards = [
        {"key": "card5h", "y": 240.0, "tag": "5H", "sub": "WINDOW", "pct": 64, "clock": "22:40"},
        {"key": "cardwk", "y": 334.0, "tag": "WK", "sub": "WINDOW", "pct": 41, "clock": "MON 00:00"},
    ]
    for c in cards:
        x, y, w, h = 34.0, c["y"], 412.0, 84.0
        card(s, x, y, w, h, 12.0, name=c["key"], role="card")
        # tag row
        tag_cy = y + 23.0
        tag_w = text_cy(s, "bold", 20, c["tag"], 52, tag_cy, "signal", tracking=1,
                        name=c["key"] + "_tag")
        text_cy(s, "mono", 12, c["sub"], 52 + tag_w + 7, tag_cy, "ash", tracking=1,
                name=c["key"] + "_label")
        # percentage right aligned to 428
        pct_txt = str(c["pct"])
        num_w = base.text_width("bold", 32, pct_txt)
        pct_w = base.text_width("bold", 20, "%")
        x_pct = 428 - pct_w
        x_num = x_pct - 2 - num_w
        digits_bot = y + 34.0
        s.text("bold", 32, pct_txt, x_num, base.y_top_ink_bottom("bold", 32, pct_txt, digits_bot),
               "bone", name=c["key"] + "_pct")
        s.text("bold", 20, "%", x_pct, base.y_top_ink_bottom("bold", 20, "%", digits_bot),
               "signal", name=c["key"] + "_pctsign")
        # progress bar
        _detail_progress_bar(s, 52.0, y + 46.0, 376.0, 6.0, c["pct"] / 100.0, c["key"] + "_bar")
        # reset line
        rparts = [
            {"face": "mono", "px": 12, "text": "RESET", "color": "ash", "tracking": 1,
             "name": c["key"] + "_reset_label"},
            {"gap": 6},
            {"face": "mono", "px": 12, "text": c["clock"], "color": "bone", "tracking": 1,
             "name": c["key"] + "_reset_clock"},
        ]
        row_mixed(s, rparts, c["key"] + "_reset", cy=y + 68.0, x=52)
        s.geometry.setdefault("cards", []).append(
            {"name": c["key"], "bbox": [x, y, x + w, y + h], "pct": c["pct"]})

    draw_hint(s, "TAP/SWIPE: TAB · DOWN: BACK", "en", 442)
    s.meta.update({
        "tab": "PULSE", "lang": "en", "content_boxes": ["card5h", "cardwk"],
        "inset_checks": [
            {"box": "card5h", "prefixes": ["card5h_"], "pads": [10, 6, 10, 6]},
            {"box": "cardwk", "prefixes": ["cardwk_"], "pads": [10, 6, 10, 6]},
        ],
    })
    return s


def build_detail_ledger() -> base.Screen:
    s = base.Screen("detail_ledger", "DETAIL LEDGER (EN, polished)")
    draw_topbar(s, 40)
    draw_tab_strip(s, 1)

    y_title = base.y_top_ink_top("bold", 28, "LEDGER", 116.0)
    s.text("bold", 28, "LEDGER", 34, y_title, "bone", name="title")
    text_cy(s, "mono", 12, "DEMO LEDGER", 0, 125, "ash", tracking=1,
            align="right", ref=446, name="subtitle")

    def window_card(key, y, tag, pct, used, clock):
        card(s, 34, y, 412, 84, 12.0, name=key, role="card")
        tag_cy = y + 23.0
        tag_w = text_cy(s, "bold", 20, tag, 52, tag_cy, "signal", tracking=1,
                        name=key + "_tag")
        text_cy(s, "mono", 12, "WINDOW", 52 + tag_w + 7, tag_cy, "ash", tracking=1,
                name=key + "_label")
        pct_txt = str(pct)
        num_w = base.text_width("bold", 28, pct_txt)
        pct_w = base.text_width("bold", 20, "%")
        x_pct = 428 - pct_w
        x_num = x_pct - 2 - num_w
        digits_bot = y + 34.0
        s.text("bold", 28, pct_txt, x_num, base.y_top_ink_bottom("bold", 28, pct_txt, digits_bot),
               "bone", name=key + "_pct")
        s.text("bold", 20, "%", x_pct, base.y_top_ink_bottom("bold", 20, "%", digits_bot),
               "signal", name=key + "_pctsign")
        text_cy(s, "mono", 12, "LEFT", 0, tag_cy, "ash", tracking=1, align="right",
                ref=x_num - 8, name=key + "_left_label")
        _detail_progress_bar(s, 52.0, y + 46.0, 376.0, 6.0, used / 100.0, key + "_bar")
        rparts = [
            {"face": "mono", "px": 12, "text": "RESET", "color": "ash", "tracking": 1,
             "name": key + "_reset_label"},
            {"gap": 6},
            {"face": "mono", "px": 12, "text": clock, "color": "bone", "tracking": 1,
             "name": key + "_reset_clock"},
        ]
        row_mixed(s, rparts, key + "_reset", cy=y + 68.0, x=52)
        used_txt = f"{used}%"
        wv = base.text_width("mono", 12, used_txt, 1)
        wl = base.text_width("mono", 12, "USED", 1)
        uparts = [
            {"face": "mono", "px": 12, "text": "USED", "color": "ash", "tracking": 1,
             "name": key + "_used_label"},
            {"gap": 6},
            {"face": "mono", "px": 12, "text": used_txt, "color": "bone", "tracking": 1,
             "name": key + "_used"},
        ]
        row_mixed(s, uparts, key + "_used_row", cy=y + 68.0, x=428 - (wl + 6 + wv))
        s.geometry.setdefault("window_cards", []).append(
            {"name": key, "bbox": [34, y, 446, y + 84], "remaining_pct": pct, "used_pct": used})

    window_card("ledger_5h", 146.0, "5H", 64, 36, "22:40")
    window_card("ledger_wk", 240.0, "WK", 41, 59, "MON 00:00")

    # Estimate / source card (h=90): y=334..424
    ex, ey, ew, eh = 34.0, 334.0, 412.0, 90.0
    card(s, ex, ey, ew, eh, 12.0, name="ledger_est", role="card")
    rows = [
        ("TOKENS", "1.28M", ey + 20.0, "est_tokens_label", "est_tokens_value"),
        ("EST COST", "$4.20", ey + 47.0, "est_cost_label", "est_cost_value"),
    ]
    for label, value, cy, lname, vname in rows:
        text_cy(s, "mono", 12, label, 52, cy, "ash", tracking=1, name=lname)
        text_cy(s, "bold", 28, value, 0, cy, "bone", tracking=0, align="right", ref=428, name=vname)
    s.blend(base.rect_cov(52, ey + 63.5, 428, ey + 64.5), C["divider"])
    cy3 = ey + 76.0
    text_cy(s, "mono", 12, "SOURCE", 52, cy3, "ash", tracking=1, name="est_source_label")
    src_val = "OFFICIAL · DEMO"
    wv = base.text_width("mono", 12, src_val, 1)
    text_cy(s, "mono", 12, src_val, 0, cy3, "bone", tracking=1, align="right", ref=428,
            name="est_source_value")
    dot_cx = 428 - wv - 9.5
    s.blend(base.disc_cov(dot_cx, cy3, 3.0), C["sync"])
    s.mark_bbox("est_source_dot", "disc", [dot_cx - 3, cy3 - 3, dot_cx + 3, cy3 + 3],
                r=3.0, color="sync")

    draw_hint(s, "TAP/SWIPE: TAB · DOWN: BACK", "en", 442)
    s.meta.update({
        "tab": "LEDGER", "lang": "en", "data_kind": "demo/sample",
        "content_boxes": ["ledger_5h", "ledger_wk", "ledger_est"],
        "inset_checks": [
            {"box": "ledger_5h", "prefixes": ["ledger_5h_"], "pads": [8, 6, 8, 6]},
            {"box": "ledger_wk", "prefixes": ["ledger_wk_"], "pads": [8, 6, 8, 6]},
            {"box": "ledger_est", "prefixes": ["est_"], "pads": [10, 6, 10, 6]},
        ],
    })
    return s


def build_detail_log() -> base.Screen:
    s = base.Screen("detail_log", "DETAIL LOG (EN, polished)")
    draw_topbar(s, 40)
    draw_tab_strip(s, 2)

    y_title = base.y_top_ink_top("bold", 28, "7-DAY PEAK USED %", 116.0)
    s.text("bold", 28, "7-DAY PEAK USED %", 34, y_title, "bone", name="title")

    x0, x1 = 48.0, 432.0
    base_y, top_y = 320.0, 152.0
    plot_h = base_y - top_y
    for k in range(1, 5):
        gy = base_y - int(plot_h * k / 4.0 + 0.5)
        col = C["divider"] if k == 2 else V5["plot_grid"]
        s.blend(base.rect_cov(x0, gy - 0.5, x1, gy + 0.5), col)
    # 80% dashed caution threshold
    ty = base_y - int(plot_h * 0.8 + 0.5)
    for dx in range(int(x0), int(x1), 9):
        dw = min(4, int(x1) - dx)
        s.blend(base.rect_cov(dx, ty - 0.5, dx + dw, ty + 0.5), C["caution"], 96.0 / 255.0)
    s.blend(base.rect_cov(x0, base_y, x1, base_y + 2.0), V5["plot_base"])
    s.mark_bbox("plot_area", "chart_plot", [x0, top_y, x1, base_y], y_100=100.0, y_0=0.0)

    values = [42, 55, 78, 40, 95, 64, 52]
    day_labels = ["M", "T", "W", "T", "F", "S", "S"]
    bar_w, pitch = 36.0, 58.0
    stripes = base.stripe_cov(6.0, 2.0)
    bars = []
    for i, (val, dl) in enumerate(zip(values, day_labels)):
        bx = x0 + pitch * i
        center = bx + bar_w / 2.0
        bh = plot_h * val / 100.0
        by = base_y - bh
        high = val > 80
        cov = base.rr_fill_cov(bx, by, bar_w, bh, 6.0)
        t = np.clip((base._Y - by) / bh, 0.0, 1.0)
        if high:
            top = np.asarray(C["caution"], dtype=np.float64)
            bot = np.asarray((122, 100, 32), dtype=np.float64)
        else:
            top = np.asarray(C["bone"], dtype=np.float64)
            bot = np.asarray(C["ash"], dtype=np.float64)
        grad = top[None, None, :] * (1.0 - t[..., None]) + bot[None, None, :] * t[..., None]
        s.rgb += cov[..., None] * (grad - s.rgb)
        if high:
            s.blend(cov * stripes, C["void"])
        bars.append({"index": i, "day": dl, "value": val, "bbox": [bx, by, bx + bar_w, base_y],
                     "peak": high})
        s.mark_bbox(f"bar_{i}", "bar_chart", [bx, by, bx + bar_w, base_y], value=val,
                    fill="caution+hatch" if high else "bone_gradient", peak=high)
        # value label above bar
        vcol = "caution" if high else "bone"
        text_cy(s, "mono", 13, str(val), 0, by - 6.0 - 5.0, vcol, tracking=1,
                align="center", ref=center, name=f"bar_value_{i}")
        # day label below baseline
        dcol = "caution" if high else "ash"
        text_cy(s, "mono", 13, dl, 0, 336.0, dcol, tracking=1, align="center",
                ref=center, name=f"bar_day_{i}")

    s.hairline(48, 432, 350.0, C["divider"], alpha=0.9, width=1.0)
    summary_parts = [
        {"face": "display", "px": 22, "text": "RESETS ", "color": "ash", "tracking": 0, "name": "summary_resets"},
        {"face": "display", "px": 22, "text": "4", "color": "bone", "tracking": 0, "name": "summary_resets_n"},
        {"face": "display", "px": 22, "text": " · ", "color": "ash", "tracking": 0, "name": "summary_dot1"},
        {"face": "display", "px": 22, "text": "WORST ", "color": "ash", "tracking": 0, "name": "summary_worst"},
        {"face": "display", "px": 22, "text": "95%", "color": "caution", "tracking": 0, "name": "summary_worst_val"},
        {"face": "display", "px": 22, "text": " · ", "color": "ash", "tracking": 0, "name": "summary_dot2"},
        {"face": "display", "px": 22, "text": "LOCAL", "color": "bone", "tracking": 0, "name": "summary_local"},
    ]
    row_mixed(s, summary_parts, "summary", cy=365.0, cx=240.0)
    s.geometry["chart"] = {"values": values, "days": day_labels, "worst": 95, "resets": 4,
                           "plot": [x0, top_y, x1, base_y], "peak_index": 4}

    # Privacy panel (strip card + lock icon)
    px0, py0, pw, ph = 34.0, 378.0, 412.0, 42.0
    card(s, px0, py0, pw, ph, 10.0, strip=True, name="log_privacy", role="strip")
    priv_text = "DAILY AGGREGATES ONLY · NO PROMPTS"
    tw = base.text_width("mono", 13, priv_text, 1)
    icon_w, icon_gap = 16.0, 10.0
    group_w = icon_w + icon_gap + tw
    gx = 240.0 - group_w / 2.0
    icy = py0 + ph / 2.0 - 1.5
    draw_lock(s, gx + icon_w / 2.0, icy, "ash", "privacy_lock")
    text_cy(s, "mono", 13, priv_text, int(round(gx + icon_w + icon_gap)), py0 + ph / 2.0,
            "bone", tracking=1, name="privacy_text")

    draw_hint(s, "TAP/SWIPE: TAB · DOWN: BACK", "en", 442)
    s.meta.update({
        "tab": "LOG", "lang": "en", "privacy": "daily aggregates only",
        "content_boxes": ["log_privacy"], "bars": bars,
        "inset_checks": [
            {"box": "log_privacy", "prefixes": ["privacy_text"], "pads": [10, 6, 10, 6]},
        ],
    })
    return s


# ---------------------------------------------------------------------------
# HUB
# ---------------------------------------------------------------------------
HUB_ROWS = [
    ("01", "DISPLAY", "BRIGHT 60%"),
    ("02", "SOUND", "OFF"),
    ("03", "HAPTICS", "STANDARD"),
    ("04", "FOCUS", "DND 22-08"),
    ("05", "SYSTEM", "EN"),
    ("06", "PAIR DEVICE", "WAITING"),
]


def build_hub() -> base.Screen:
    s = base.Screen("hub", "HUB (EN, polished)")
    draw_topbar(s, 40)

    y_title = base.y_top_ink_top("bold", 28, "COMMAND DECK", 76.0)
    s.text("bold", 28, "COMMAND DECK", 28, y_title, "bone", name="title")
    tw = base.text_width("bold", 28, "COMMAND DECK")
    m = base.ink_metrics("bold", 28, "COMMAND DECK")
    title_cy = 76.0 + (m[3] - m[1]) / 2.0
    sx = 28 + tw + 12
    sw = text_cy(s, "mono", 12, "//", sx, title_cy, "ash", tracking=1, name="title_slash")
    text_cy(s, "mono", 12, "SETTINGS", sx + sw + 7, title_cy, "ash", tracking=1, name="title_sub")
    text_cy(s, "mono", 12, "01 / 06", 0, title_cy, "ash", tracking=1, align="right",
            ref=452, name="page_count")

    row_x, row_w, row_h, gap, first_y = 28.0, 424.0, 48.0, 6.0, 108.0
    rows = []
    for i, (idx, label, summary) in enumerate(HUB_ROWS):
        y = first_y + i * (row_h + gap)
        cy = y + row_h / 2.0
        sel = i == 0
        card(s, row_x, y, row_w, row_h, 10.0, selected=sel, name=f"row{i+1}", role="row")
        if sel:
            draw_selected_row_bar(s, cy, 40.0, 4.0, 24.0, f"row{i+1}_bar")
        else:
            draw_idle_row_bar(s, cy, 40.0, 4.0, 20.0, f"row{i+1}_bar")
        text_cy(s, "mono", 12, idx, 56, cy, "signal" if sel else "ash", tracking=1,
                name=f"row{i+1}_index")
        text_cy(s, "display", 22, label, 84, cy, "bone" if sel else "ash", tracking=1,
                name=f"row{i+1}_label")
        text_cy(s, "mono", 13, summary, 0, cy, "bone" if sel else "ash", tracking=1,
                align="right", ref=434, name=f"row{i+1}_summary")
        rows.append({"i": i + 1, "index": idx, "label": label, "summary": summary,
                     "selected": sel, "bbox": [row_x, y, row_x + row_w, y + row_h]})
    s.geometry["rows"] = rows
    s.geometry["row_geometry"] = {"x": row_x, "w": row_w, "h": row_h, "gap": gap,
                                  "first_y": first_y, "pitch": row_h + gap,
                                  "radius": 10.0, "selected": 0}
    s.geometry["selection_breathing"] = {
        "period_ticks": 60, "period_ms": 2000,
        "stroke_alpha": [204, 255], "bar_alpha": [176, 255], "glow_alpha": [22, 48],
        "reduce_motion": "static midpoint p=15 (stroke 230, bar 216, glow 35)",
        "target_static_peak": True,
    }
    draw_hint(s, "SWIPE: SELECT · TAP: OPEN · UP: BACK", "en", 442)
    s.meta.update({
        "lang": "en", "hub_row": 0,
        "content_boxes": [f"row{i+1}" for i in range(6)],
        "inset_checks": [
            {"box": f"row{i+1}", "prefixes": [f"row{i+1}_"], "pads": [8, 6, 8, 6]}
            for i in range(6)
        ],
    })
    return s


# ---------------------------------------------------------------------------
# SUBPAGE (DISPLAY EN / SYSTEM ZH)
# ---------------------------------------------------------------------------
SUBPAGE_DISPLAY = [("Brightness", "60%"), ("Large type", "OFF"),
                   ("Reduce motion", "OFF"), ("AOD", "OFF")]
SUBPAGE_SYSTEM_ZH = [("语言", "中文"), ("演示电量", "插电"), ("电源模式", "常亮"),
                     ("关于", "TOKEN DIAL v0.5")]


def build_subpage(kind: str) -> base.Screen:
    zh = kind == "system"
    name = "subpage_system_zh" if zh else "subpage_display"
    s = base.Screen(name, "SUBPAGE SYSTEM (ZH, polished)" if zh else "SUBPAGE DISPLAY (EN, polished)")
    draw_topbar(s, 40)

    if zh:
        y_title = base.y_top_ink_top("cjk", 32, "系统", 70.0)
        s.text("cjk", 32, "系统", 28, y_title, "bone", tracking=0, name="title")
        m = base.ink_metrics("cjk", 32, "系统")
    else:
        y_title = base.y_top_ink_top("bold", 28, "DISPLAY", 76.0)
        s.text("bold", 28, "DISPLAY", 28, y_title, "bone", name="title")
        m = base.ink_metrics("bold", 28, "DISPLAY")
    title_top = 70.0 if zh else 76.0
    title_cy = title_top + (m[3] - m[1]) / 2.0
    text_cy(s, "mono", 12, "05 / 06" if zh else "01 / 06", 0, title_cy, "ash", tracking=1,
            align="right", ref=452, name="page_count")

    rows_data = SUBPAGE_SYSTEM_ZH if zh else SUBPAGE_DISPLAY
    row_x, row_w, row_h, gap, first_y = 28.0, 424.0, 62.0, 10.0, 132.0
    rows = []
    for i, (label, value) in enumerate(rows_data):
        y = first_y + i * (row_h + gap)
        cy = y + row_h / 2.0
        sel = i == 0
        card(s, row_x, y, row_w, row_h, 10.0, selected=sel, name=f"row{i+1}", role="row")
        if sel:
            draw_selected_row_bar(s, cy, 40.0, 4.0, 26.0, f"row{i+1}_bar")
        else:
            draw_idle_row_bar(s, cy, 40.0, 4.0, 20.0, f"row{i+1}_bar")
        if zh:
            text_cy(s, "cjk", 20, label, 56, cy, "bone" if sel else "ash", tracking=0,
                    name=f"row{i+1}_label")
            if i == 3:
                text_cy(s, "mono", 18, value, 0, cy, "ash", tracking=0, align="right",
                        ref=434, name=f"row{i+1}_value")
            else:
                text_cy(s, "cjk", 18, value, 0, cy, "signal" if sel else "ash", tracking=0,
                        align="right", ref=434, name=f"row{i+1}_value")
        else:
            text_cy(s, "display", 22, label, 56, cy, "bone" if sel else "ash", tracking=1,
                    name=f"row{i+1}_label")
            text_cy(s, "mono", 18, value, 0, cy, "signal" if sel else "ash", tracking=1,
                    align="right", ref=434, name=f"row{i+1}_value")
        rows.append({"i": i + 1, "label": label, "value": value, "selected": sel,
                     "bbox": [row_x, y, row_x + row_w, y + row_h]})
    s.geometry["rows"] = rows
    s.geometry["row_geometry"] = {"x": row_x, "w": row_w, "h": row_h, "gap": gap,
                                  "first_y": first_y, "pitch": row_h + gap,
                                  "radius": 10.0, "selected": 0,
                                  "subpage": "SYSTEM" if zh else "DISPLAY"}
    if zh:
        draw_hint(s, "上下滑动选行 · 点击调整 · 长按返回", "zh", 442)
    else:
        draw_hint(s, "UP/DOWN: ROW · TAP/SWIPE: CHANGE · HOLD: BACK", "en", 442)
    s.meta.update({
        "lang": "zh" if zh else "en", "subpage": "SYSTEM" if zh else "DISPLAY", "sub_row": 0,
        "content_boxes": [f"row{i+1}" for i in range(4)],
        "inset_checks": [
            {"box": f"row{i+1}", "prefixes": [f"row{i+1}_"], "pads": [8, 6, 8, 6]}
            for i in range(4)
        ],
    })
    return s


# ---------------------------------------------------------------------------
# MAIN (EN / ZH, NORMAL) — v0.4 actual geometry + v0.5 polish
# ---------------------------------------------------------------------------
def draw_week_bar(s, bx, cy, pct=41):
    seg_w, seg_h, seg_gap, seg_r = 18.0, 14.0, 4.0, 2.5
    by = cy - seg_h / 2.0
    pitch = seg_w + seg_gap
    bar_w = 10 * seg_w + 9 * seg_gap
    track_mask = np.zeros((H, W))
    for i in range(10):
        track_mask = np.maximum(track_mask, base.rr_fill_cov(bx + i * pitch, by, seg_w, seg_h, seg_r))
    s.blend(track_mask, V5["bar_track"])
    scaled = pct * 10 / 100.0
    full = int(scaled)
    frac = scaled - full
    fill_mask = np.zeros((H, W))
    for i in range(full):
        fill_mask = np.maximum(fill_mask, base.rr_fill_cov(bx + i * pitch, by, seg_w, seg_h, seg_r))
    if full < 10 and frac > 0:
        nub_w = max(2.0, round(seg_w * frac))
        fill_mask = np.maximum(fill_mask, base.rr_fill_cov(bx + full * pitch, by, nub_w, seg_h,
                                                          min(seg_r, nub_w / 2.0)))
    s.blend(fill_mask, C["bone"])
    s.mark_bbox("week_bar", "segments", [bx, by, bx + bar_w, by + seg_h], segs=10,
                seg_w=seg_w, seg_h=seg_h, gap=seg_gap, filled_pct=pct)
    return bar_w


def build_main(lang: str = "en") -> base.Screen:
    zh = lang == "zh"
    s = base.Screen("main_zh" if zh else "main_en", f"MAIN ({lang.upper()}, polished)")
    draw_topbar(s, 40)
    ring = base.draw_ring(s, 64, arc_color="bone", style="normal", cap=True, glow=True)

    text_cy(s, "mono", 16, "CLAUDE CODE · 5H", 0, 117.5, "ash", tracking=1,
            align="center", ref=240, name="provider")

    hero_px, pct_px = 112, 40
    num_w = base.text_width("bold", hero_px, "64")
    pct_w = base.text_width("bold", pct_px, "%")
    gap = 8
    total = num_w + gap + pct_w
    hx = int(round(240 - total / 2.0))
    hero_top = 145.0
    y_num = base.y_top_ink_top("bold", hero_px, "64", hero_top)
    s.text("bold", hero_px, "64", hx, y_num, "bone", name="hero_digits")
    m64 = base.ink_metrics("bold", hero_px, "64")
    hero_bot = hero_top + (m64[3] - m64[1])
    y_pct = base.y_top_ink_bottom("bold", pct_px, "%", hero_bot)
    s.text("bold", pct_px, "%", hx + num_w + gap, y_pct, "signal", name="hero_percent")
    s.geometry["hero"] = {"ink_top": hero_top, "ink_bottom": round(hero_bot, 1),
                          "digit_px": hero_px, "pct_px": pct_px}

    if zh:
        text_cy(s, "cjk", 14, "剩余", 0, 230.5, "ash", tracking=2, align="center",
                ref=240, name="left_label")
        eta_parts = [
            {"face": "cjk", "px": 18, "text": "预计", "color": "ash", "tracking": 0, "name": "eta_prefix"},
            {"gap": 8},
            {"face": "display", "px": 30, "text": "≈ 23", "color": "bone", "tracking": 0, "name": "eta_value"},
            {"gap": 3},
            {"face": "cjk", "px": 20, "text": "分", "color": "bone", "tracking": 0, "name": "eta_unit"},
        ]
        row_mixed(s, eta_parts, "eta", cy=256.5, cx=240.0)
    else:
        text_cy(s, "mono", 14, "LEFT", 0, 230.5, "ash", tracking=1, align="center",
                ref=240, name="left_label")
        eta_parts = [
            {"face": "display", "px": 30, "text": "OUT ", "color": "ash", "tracking": 0, "name": "eta_prefix"},
            {"face": "display", "px": 30, "text": "≈ 23m", "color": "bone", "tracking": 0, "name": "eta_value"},
        ]
        total = sum(base.text_width(p["face"], p["px"], p["text"], p["tracking"]) for p in eta_parts)
        row_mixed(s, eta_parts, "eta", cy=256.5, x=240.0 - total / 2.0)

    chip_box = draw_chip(s, 240.0, 273.0, "CRUISE", "outline_signal", name="chip",
                         h=36.0, px=20, min_w=124.0)
    s.geometry["chip"] = {"x": chip_box[0], "y": chip_box[1], "w": chip_box[2], "h": chip_box[3],
                          "style": "outline_signal", "label": "CRUISE"}

    # Reset row (cy=362)
    if zh:
        rparts = [
            {"face": "cjk", "px": 20, "text": "重置", "color": "ash", "tracking": 0, "name": "reset_label"},
            {"gap": 8},
            {"face": "display", "px": 24, "text": "02:14:08", "color": "bone", "tracking": 0, "name": "reset_clock"},
            {"gap": 10},
            {"arrow": 22, "color": "bone", "name": "reset_arrow", "width": 2.2},
            {"gap": 10},
            {"face": "display", "px": 24, "text": "22:40", "color": "bone", "tracking": 0, "name": "reset_target"},
        ]
    else:
        rparts = [
            {"face": "display", "px": 24, "text": "RESET", "color": "ash", "tracking": 0, "name": "reset_label"},
            {"gap": 8},
            {"face": "display", "px": 24, "text": "02:14:08", "color": "bone", "tracking": 0, "name": "reset_clock"},
            {"gap": 10},
            {"arrow": 22, "color": "bone", "name": "reset_arrow", "width": 2.2},
            {"gap": 10},
            {"face": "display", "px": 24, "text": "22:40", "color": "bone", "tracking": 0, "name": "reset_target"},
        ]
    rx0, rx1 = row_mixed(s, rparts, "reset", cy=362.0, cx=240.0)
    s.geometry["reset_row"] = {"x0": rx0, "x1": rx1, "cy": 362.0}

    # Week row (cy=404)
    wk_cy = 404.0
    if zh:
        label_parts = {"face": "cjk", "px": 14, "text": "周", "color": "ash", "tracking": 0, "name": "wk_label"}
        vparts = [
            {"face": "mono", "px": 16, "text": "41%", "color": "bone", "tracking": 1, "name": "wk_pct"},
            {"face": "mono", "px": 16, "text": " · ", "color": "ash", "tracking": 1, "name": "wk_dot"},
            {"face": "cjk", "px": 14, "text": "周一", "color": "bone", "tracking": 0, "name": "wk_weekday"},
            {"gap": 4},
            {"face": "mono", "px": 16, "text": "00:00", "color": "bone", "tracking": 1, "name": "wk_clock"},
        ]
    else:
        label_parts = {"face": "mono", "px": 14, "text": "WK", "color": "ash", "tracking": 1, "name": "wk_label"}
        vparts = [
            {"face": "mono", "px": 16, "text": "41%", "color": "bone", "tracking": 1, "name": "wk_pct"},
            {"face": "mono", "px": 16, "text": " · ", "color": "ash", "tracking": 1, "name": "wk_dot"},
            {"face": "mono", "px": 16, "text": "MON", "color": "bone", "tracking": 1, "name": "wk_weekday"},
            {"gap": 4},
            {"face": "mono", "px": 16, "text": "00:00", "color": "bone", "tracking": 1, "name": "wk_clock"},
        ]
    lw = base.text_width(label_parts["face"], label_parts["px"], label_parts["text"], label_parts["tracking"])
    bar_w = 216.0
    gap1, gap2 = 10.0, 12.0
    vw = sum(p["gap"] if "gap" in p else base.text_width(p["face"], p["px"], p["text"], p.get("tracking", 0))
             for p in vparts)
    total_w = lw + gap1 + bar_w + gap2 + vw
    x0 = 240.0 - total_w / 2.0
    text_cy(s, label_parts["face"], label_parts["px"], label_parts["text"], int(round(x0)), wk_cy,
            label_parts["color"], tracking=label_parts["tracking"], name=label_parts["name"])
    bx = x0 + lw + gap1
    draw_week_bar(s, bx, wk_cy, 41)
    row_mixed(s, vparts, "wk_val", cy=wk_cy, x=bx + bar_w + gap2)
    s.geometry["week_row"] = {"x0": round(x0, 1), "x1": round(x0 + total_w, 1), "width": round(total_w, 1),
                              "cy": wk_cy, "bar_x": round(bx, 1), "bar_w": bar_w}

    draw_hint(s, "点击状态 · 横滑来源" if zh else "TAP: STATE · SWIPE: SOURCE", lang, 442)

    overlap_px = int(np.sum(s._text_cover & ring["ring_band"]))
    s.checks["text_clears_ring_band"] = overlap_px == 0
    s.geometry["text_ring_overlap_px"] = overlap_px
    s.meta.update({"lang": lang, "variant": "normal", "hint_visible": True,
                   "content_boxes": [], "inset_checks": []})
    return s


# ---------------------------------------------------------------------------
# Audit (v0.5): reuse v0.4 logic + v0.5 hint / content / ABOUT checks
# ---------------------------------------------------------------------------
def check_text_in_box(s, box_name, prefixes, pads):
    bx = s.boxes[box_name]["bbox"]
    pl, pt, pr, pb = pads
    ok = True
    found = False
    for r in s.records:
        if r["kind"] != "text" or not r["ink_bbox"]:
            continue
        if not any(r["name"] == p or r["name"].startswith(p) for p in prefixes):
            continue
        found = True
        ib = r["ink_bbox"]
        if not (ib[0] >= bx[0] + pl and ib[1] >= bx[1] + pt and
                ib[2] <= bx[2] - pr and ib[3] <= bx[3] - pb):
            ok = False
    return ok and found


def audit_screen(s) -> dict:
    glyphs = [r for r in s.records if r["kind"] in ("text", "arrow") and r["ink_bbox"]]
    texts = [r for r in s.records if r["kind"] == "text" and r["ink_bbox"]]
    bounds_ok = all(
        r["ink_bbox"][0] >= 0 and r["ink_bbox"][1] >= 0 and r["ink_bbox"][2] <= W and r["ink_bbox"][3] <= H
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
    # CJK validation against curated string list (chars + contiguous Han runs)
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
    cjk_in_latin = [r["name"] for r in texts
                    if r["face"] != "cjk" and any(ord(ch) > 0x7F and ch not in LATIN_SYMBOLS for ch in r["text"])]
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
    for k, v in s.checks.items():
        checks[k] = v

    # Hint placement: y_top=442, ink <= 458, and >= 20px bottom safe margin
    hint = next((r for r in texts if r["name"] == "hint"), None)
    if hint is not None:
        hb = hint["ink_bbox"]
        checks["hint_present"] = True
        checks["hint_ink_bottom_le_458"] = bool(hb[3] <= 458)
        checks["hint_ink_inside_safe_area"] = bool(hb[1] >= 20 and hb[3] <= 460 and hb[0] >= 24 and hb[2] <= 456)
    else:
        checks["hint_present"] = False
        checks["hint_ink_bottom_le_458"] = False
        checks["hint_ink_inside_safe_area"] = False

    # Content boxes vs hint gap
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

    # Inset checks
    inset_checks = s.meta.get("inset_checks") or []
    if inset_checks:
        ok = True
        for ic in inset_checks:
            ok = ok and check_text_in_box(s, ic["box"], tuple(ic["prefixes"]), tuple(ic["pads"]))
        checks["text_inside_containers"] = ok

    # LOG: value labels clear bars
    if s.meta.get("bars"):
        bars = s.meta["bars"]
        hit = []
        for r in texts:
            if not r["name"].startswith("bar_value_"):
                continue
            ib = r["ink_bbox"]
            for br in bars:
                bb = br["bbox"]
                if ib[0] < bb[2] and ib[2] > bb[0] and ib[1] < bb[3] and ib[3] > bb[1]:
                    hit.append([r["name"], br["day"]])
        checks["log_value_labels_clear_bars"] = len(hit) == 0

    # ABOUT required content
    if s.name.startswith("about_"):
        names = {r["name"] for r in texts}
        required = {"title", "version", "about_privacy_text", "hint",
                    "about_key_main", "about_key_detail", "about_key_hub", "about_key_subpage",
                    "about_main_line1", "about_main_line2", "about_detail_line1",
                    "about_detail_line2", "about_hub_line1", "about_hub_line2",
                    "about_subpage_line1", "about_subpage_line2"}
        checks["about_required_texts_present"] = required.issubset(names)
        version_txt = next((r["text"] for r in texts if r["name"] == "version"), "")
        checks["about_version_v050"] = version_txt == "TOKEN DIAL v0.5.0"
        privacy_txt = next((r["text"] for r in texts if r["name"] == "about_privacy_text"), "")
        expect_priv = ABOUT_COPY["en"]["privacy"] if s.name.endswith("en") else ABOUT_COPY["zh"]["privacy"]
        checks["about_privacy_sentence_exact"] = privacy_txt == expect_priv
        hint_txt = hint["text"] if hint else ""
        checks["about_back_hint_exact"] = hint_txt == ("TAP / SWIPE: BACK" if s.name.endswith("en") else "点击/滑动: 返回")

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
# Metrics (same convention as v0.4 current-vs-target.json)
# ---------------------------------------------------------------------------
def palette_for_metrics():
    cols = [
        C["void"], C["carbon"], C["card"], C["track"], C["bone"], C["ash"],
        C["signal"], C["caution"], C["critical"], C["over"], C["sync"],
        C["divider"], C["tick_minor"], C["tick_major"], C["dim_bone"], C["week_dim"],
        V5["card_top"], V5["card_bot"], V5["card_sel_top"], V5["card_sel_bot"],
        V5["strip_top"], V5["strip_bot"], V5["tab_top"], V5["tab_bot"],
        V5["tab_pill_top"], V5["tab_pill_bot"], V5["tab_pill_stroke"],
        V5["bar_track"], V5["bar_fill_top"], V5["bar_fill_bot"],
        V5["chip_outline_top"], V5["chip_outline_bot"], V5["hairline"],
    ]
    return np.array(cols, dtype=np.float64)


PALETTE_V05 = palette_for_metrics()


def image_metrics(path: Path) -> dict:
    im = Image.open(path).convert("RGB")
    arr = np.asarray(im, dtype=np.int16)
    h, w, _ = arr.shape
    packed = (arr[..., 0].astype(np.int32) << 16) | (arr[..., 1].astype(np.int32) << 8) | arr[..., 2].astype(np.int32)
    unique_colors = int(len(np.unique(packed)))
    nonblack_ratio = float(np.mean(np.max(arr, axis=2) > 8))
    rgb = arr.astype(np.float64)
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
    dist = np.min(np.linalg.norm(flat[:, None, :] - PALETTE_V05[None, :, :], axis=2), axis=1)
    return {
        "file": path.name,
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


def contrast(a, b) -> float:
    return round(base.contrast_ratio(a, b), 2)


def actual_contrast_notes() -> dict:
    """Contrast pairs measured from v0.4 actual theme/material values."""
    card_top = (20, 23, 26)     # AV_COL_CARBON
    card_bot = (15, 17, 20)     # AV_COL_CARD
    sel_top = (31, 35, 37)      # hub selected top
    sel_bot = (21, 24, 27)
    return {
        "ash_on_void": contrast(C["ash"], C["void"]),
        "ash_on_card_top": contrast(C["ash"], card_top),
        "ash_on_card_bot": contrast(C["ash"], card_bot),
        "ash_on_sel_top": contrast(C["ash"], sel_top),
        "dim_bone_on_card_top": contrast(C["dim_bone"], card_top),
        "dim_bone_on_card_bot": contrast(C["dim_bone"], card_bot),
        "dim_bone_on_sel_top": contrast(C["dim_bone"], sel_top),
        "week_dim_on_card_top": contrast(C["week_dim"], card_top),
        "week_dim_on_card_bot": contrast(C["week_dim"], card_bot),
        "bone_on_void": contrast(C["bone"], C["void"]),
        "signal_on_void": contrast(C["signal"], C["void"]),
        "over_on_void": contrast(C["over"], C["void"]),
        "caution_on_void": contrast(C["caution"], C["void"]),
        "sync_on_void": contrast(C["sync"], C["void"]),
        "notes": {
            "hub_idle_index": "AV_COL_WEEK_DIM on unselected card gradient -> "
                              f"{contrast(C['week_dim'], card_top)}-{contrast(C['week_dim'], card_bot)}:1 "
                              "(fails 4.5:1 at 12px)",
            "hub_idle_label": "AV_COL_DIM_BONE on unselected card -> "
                              f"{contrast(C['dim_bone'], card_top)}-{contrast(C['dim_bone'], card_bot)}:1 "
                              "(passes only barely at card top)",
            "dim_bone_on_selected_top": f"{contrast(C['dim_bone'], sel_top)}:1 if dim_bone were used on "
                                        "selected card (not used in v0.4 HUB selected rows)",
        },
    }


# ---------------------------------------------------------------------------
# Storyboard: 3-frame transition (screen A -> 50% curtain -> screen B)
# ---------------------------------------------------------------------------
def draw_pil_tracked(draw, face, px, txt, x, y, fill, tracking=0):
    f = base.font(face, px)
    cur = float(x)
    for ch in txt:
        draw.text((cur, y), ch, font=f, fill=fill)
        cur += int(round(f.getlength(ch))) + tracking


def build_storyboard(img_a: Image.Image, img_b: Image.Image) -> Image.Image:
    SW, SH = 1600, 806
    im = Image.new("RGB", (SW, SH), (8, 10, 13))
    dr = ImageDraw.Draw(im)
    bone, ash, signal, sync = C["bone"], C["ash"], C["signal"], C["sync"]
    # header
    draw_pil_tracked(dr, "display", 32, "TRANSITION · 6 TICKS ≈ 200 ms", 40, 26, bone, 0)
    hdr = "480×480 · 30 Hz · black curtain α 150 → 0"
    hw = base.text_width("mono", 14, hdr, 1)
    draw_pil_tracked(dr, "mono", 14, hdr, SW - 40 - hw, 36, ash, 1)
    sub = ("On screen/tab/subpage change the new screen is drawn immediately; a black curtain fades "
           "linearly from α=150 to 0 over 6 ticks (~200 ms). reduce_motion=true skips the curtain (instant cut).")
    draw_pil_tracked(dr, "mono", 12, sub, 40, 76, ash, 1)

    frames = [img_a, None, img_b]
    # mid frame: screen B + black overlay alpha 75/255 (50% of 150 -> 0 fade)
    b_arr = np.asarray(img_b, dtype=np.float64)
    mid_arr = np.clip(np.rint(b_arr * (1.0 - 75.0 / 255.0)), 0, 255).astype(np.uint8)
    frames[1] = Image.fromarray(mid_arr, "RGB")

    fy = 122
    xs = [40, 560, 1080]
    titles = ["1 · SCREEN A", "2 · MID-FADE (50%)", "3 · SCREEN B"]
    subs = [
        "t = 0 · MAIN (EN) · last frame before navigation",
        "tick 3 ≈ 100 ms · HUB + black α 75/255 (29% black)",
        "tick 6 ≈ 200 ms · HUB final · curtain α = 0",
    ]
    for i, (fx, fr) in enumerate(zip(xs, frames)):
        im.paste(fr, (fx, fy))
        dr.rectangle([fx - 1, fy - 1, fx + 480, fy + 480], outline=C["track"], width=1)
        draw_pil_tracked(dr, "display", 22, titles[i], fx, fy + 490, bone if i != 1 else signal, 1)
        draw_pil_tracked(dr, "mono", 12, subs[i], fx, fy + 520, ash, 1)

    # alpha ramp footer
    ry = 676
    draw_pil_tracked(dr, "mono", 12, "CURTAIN ALPHA (6 ticks, linear 150 → 0)", 40, ry, ash, 1)
    alphas = [150, 125, 100, 75, 50, 25, 0]
    bx0, by0, bw, gapw, maxh = 40, ry + 22, 46, 10, 56
    for i, a in enumerate(alphas):
        x = bx0 + i * (bw + gapw)
        h = int(round(maxh * a / 150.0))
        col = signal if i == 3 else (72, 80, 94)
        if h > 0:
            dr.rectangle([x, by0 + maxh - h, x + bw, by0 + maxh], fill=col)
        dr.rectangle([x, by0, x + bw, by0 + maxh], outline=C["track"], width=1)
        lbl = f"t{i} α{a}"
        lw = base.text_width("mono", 12, lbl, 0)
        draw_pil_tracked(dr, "mono", 12, lbl, x + (bw - lw) / 2.0, by0 + maxh + 8,
                         signal if i == 3 else ash, 0)
    draw_pil_tracked(dr, "mono", 12, "↑ 50% of fade (storyboard mid-frame)", bx0 + 3 * (bw + gapw) - 24, by0 + maxh + 30, signal, 1)
    nx = 460
    notes = [
        "· 6 ticks × 33.3 ms = 200 ms @ 30 Hz; alpha = round(150 × (1 − k/6))",
        "· Static screenshots capture the final frame (α = 0): transition never alters steady pixels",
        "· reduce_motion = true → 0 ticks, no overlay, no extra redraw (instant cut)",
        "· New screen fully drawn before fade → no half-rendered frame / no heap allocation",
    ]
    for i, ln in enumerate(notes):
        draw_pil_tracked(dr, "mono", 13, ln, nx, ry + 14 + i * 24, bone if i == 2 else ash, 1)
    return im


# ---------------------------------------------------------------------------
# Annotated comparison sheet: v0.4 actual vs v0.5 target (DETAIL + HUB)
# ---------------------------------------------------------------------------
def build_compare_sheet(actual_detail: Path, target_detail: Path,
                        actual_hub: Path, target_hub: Path) -> Image.Image:
    PW, PH = 1560, 1240
    im = Image.new("RGB", (PW, PH), (8, 10, 13))
    dr = ImageDraw.Draw(im)
    bone, ash, signal, sync, over, caution = C["bone"], C["ash"], C["signal"], C["sync"], C["over"], C["caution"]
    draw_pil_tracked(dr, "display", 32, "v0.4 ACTUAL vs v0.5 POLISH · DETAIL PULSE & HUB", 40, 24, bone, 0)
    draw_pil_tracked(dr, "mono", 12, "480×480 · 1:1 device screenshots (evidence/firmware/v0.4/final) vs design targets (design/polish-v0.5)",
                     40, 66, ash, 1)
    rows = [
        {
            "y": 104, "label": "DETAIL · PULSE (EN)",
            "actual": actual_detail, "target": target_detail,
            "notes": [
                ("HINT INK", "y 458..470 → 444..456", over, signal),
                ("BOTTOM MARGIN", "10 px → 24 px (safe ≥20)", over, signal),
                ("CARDS", "y 232/322 · h 80 → y 240/334 · h 84", ash, bone),
                ("CARD BOTTOM → HINT", "56 px → 26 px", ash, bone),
                ("CARD FILL", "#14171A→#0F1114 → #171B20→#0C0E11", ash, bone),
                ("HAIRLINE", "white 5.5% → #48505E 55%", ash, bone),
                ("TAB STRIP", "kept 34..446 · y 72..104 · underline pill", ash, bone),
                ("PROGRESS BAR", "flat fill → clipped signal gradient", ash, bone),
            ],
        },
        {
            "y": 650, "label": "HUB · COMMAND DECK (EN)",
            "actual": actual_hub, "target": target_hub,
            "notes": [
                ("HINT INK", "y 460..469 → 446..455", over, signal),
                ("BOTTOM MARGIN", "11 px → 25 px (safe ≥20)", over, signal),
                ("ROWS", "y 114..432 → y 108..426 (h 48 · gap 6 kept)", ash, bone),
                ("IDLE INDEX", "#5F656E ~3.1:1 → #8A8F98 ~5.3:1+", over, signal),
                ("IDLE LABEL", "#84837D 4.7:1 → #8A8F98 5.3:1+", ash, bone),
                ("SELECTED ROW", "1.5 px → 2 px + hairline 70% + glow", ash, bone),
                ("CARD FILL", "#14171A→#0F1114 → #171B20→#0C0E11", ash, bone),
                ("HINT → LAST ROW", "28 px → 20 px", ash, bone),
            ],
        },
    ]
    for row in rows:
        y = row["y"]
        draw_pil_tracked(dr, "display", 22, row["label"], 40, y, bone, 1)
        # column labels
        draw_pil_tracked(dr, "mono", 12, "v0.4 ACTUAL", 40, y + 30, ash, 1)
        draw_pil_tracked(dr, "mono", 12, "v0.5 TARGET", 580, y + 30, signal, 1)
        im.paste(Image.open(row["actual"]).convert("RGB"), (40, y + 50))
        im.paste(Image.open(row["target"]).convert("RGB"), (580, y + 50))
        dr.rectangle([39, y + 49, 520, y + 530], outline=C["track"], width=1)
        dr.rectangle([579, y + 49, 1060, y + 530], outline=C["track"], width=1)
        # arrow between
        ax0, ax1, ay = 532, 568, y + 290
        dr.line([ax0, ay, ax1 - 10, ay], fill=signal, width=3)
        dr.polygon([(ax1, ay), (ax1 - 12, ay - 8), (ax1 - 12, ay + 8)], fill=signal)
        # annotation column
        nx, ny = 1080, y + 52
        for k, (k_lbl, v_txt, kc, vc) in enumerate(row["notes"]):
            yy = ny + k * 54
            draw_pil_tracked(dr, "mono", 12, k_lbl, nx, yy, kc, 1)
            draw_pil_tracked(dr, "mono", 13, v_txt, nx, yy + 18, vc, 0)
            dr.line([nx, yy + 42, PW - 36, yy + 42], fill=(24, 28, 33), width=1)
    return im


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    HERE.mkdir(parents=True, exist_ok=True)
    builders = [
        ("target_about_en_480.png", lambda: build_about("en")),
        ("target_about_zh_480.png", lambda: build_about("zh")),
        ("target_detail_polish_480.png", build_detail_pulse),
        ("target_detail_ledger_polish_480.png", build_detail_ledger),
        ("target_detail_log_polish_480.png", build_detail_log),
        ("target_hub_polish_480.png", build_hub),
        ("target_subpage_polish_480.png", lambda: build_subpage("display")),
        ("target_subpage_system_zh_polish_480.png", lambda: build_subpage("system")),
        ("target_main_polish_480.png", lambda: build_main("en")),
        ("target_main_zh_polish_480.png", lambda: build_main("zh")),
    ]
    built = []
    for filename, fn in builders:
        built.append((filename, fn()))

    audits = {}
    target_metrics = {}
    images = {}
    for filename, screen in built:
        out = HERE / filename
        img = screen.image()
        img.save(out, "PNG", optimize=True)
        images[screen.name] = img
        audits[screen.name] = audit_screen(screen)
        target_metrics[screen.name] = image_metrics(out)

    # Storyboard (uses MAIN EN + HUB target frames)
    storyboard = build_storyboard(images["main_en"], images["hub"])
    sb_path = HERE / "target_transition_storyboard.png"
    storyboard.save(sb_path, "PNG", optimize=True)

    # Annotated v0.4 actual vs v0.5 target comparison sheet
    compare = build_compare_sheet(
        EVIDENCE_FINAL / "detail_pulse.png", HERE / "target_detail_polish_480.png",
        EVIDENCE_FINAL / "hub.png", HERE / "target_hub_polish_480.png",
    )
    compare_path = HERE / "compare_v04_vs_v05_detail_hub.png"
    compare.save(compare_path, "PNG", optimize=True)

    # ---- Metrics: v0.4 actual vs v0.5 targets ----
    actual_map = {
        "main_en": EVIDENCE_VERIFIED / "main_default_en.png",
        "main_zh": EVIDENCE_FINAL / "main_zh.png",
        "detail_pulse": EVIDENCE_FINAL / "detail_pulse.png",
        "detail_ledger": EVIDENCE_FINAL / "detail_ledger.png",
        "detail_log": EVIDENCE_FINAL / "detail_log.png",
        "hub": EVIDENCE_FINAL / "hub.png",
        "subpage_system_zh": EVIDENCE_FINAL / "subpage_system_zh.png",
        "subpage_display_actual": EVIDENCE_FINAL / "subpage_display_en.png",
        "main_large_actual": EVIDENCE_FINAL / "main_large.png",
        "main_lowbattery_actual": EVIDENCE_FINAL / "main_lowbattery_4.png",
        "aod_actual": EVIDENCE_FINAL / "aod.png",
        "detail_log_zh_actual": EVIDENCE_FINAL / "detail_log_zh.png",
    }
    metrics = {
        "generated_by": "design/polish-v0.5/render_targets_v05.py",
        "description": ("v0.4 actual device screenshots vs v0.5 polish targets "
                        "(color richness / smooth-edge ratios / nonblack / contrast notes)"),
        "device_v04": {},
        "targets_v05": {},
        "comparison": {},
        "contrast": {
            "v04_actual_theme_pairs": actual_contrast_notes(),
            "v05_target_min_contrast": {
                k: a["min_contrast"] for k, a in audits.items()
            },
        },
    }
    for key, path in actual_map.items():
        metrics["device_v04"][key] = image_metrics(path) if path.exists() else {"file": str(path), "error": "not found"}
    for key, m in target_metrics.items():
        metrics["targets_v05"][key] = m

    pairs = [
        ("main_en_v04_vs_v05", "main_en", "main_en"),
        ("main_zh_v04_vs_v05", "main_zh", "main_zh"),
        ("detail_pulse_v04_vs_v05", "detail_pulse", "detail_pulse"),
        ("detail_ledger_v04_vs_v05", "detail_ledger", "detail_ledger"),
        ("detail_log_v04_vs_v05", "detail_log", "detail_log"),
        ("hub_v04_vs_v05", "hub", "hub"),
        ("subpage_system_zh_v04_vs_v05", "subpage_system_zh", "subpage_system_zh"),
        ("subpage_display_v04zh_vs_v05en", "subpage_display_actual", "subpage_display"),
    ]
    keys = ("unique_colors", "nonblack_ratio", "luma_mean", "edge_gradient_mean",
            "edge_smooth_ratio_le7", "edge_strong_ratio_ge32",
            "edge_gradient_p95", "edge_gradient_p99", "off_palette_blend_ratio")
    for cname, dev_key, tgt_key in pairs:
        dev = metrics["device_v04"].get(dev_key, {})
        tgt = metrics["targets_v05"].get(tgt_key, {})
        if "unique_colors" in dev and "unique_colors" in tgt:
            metrics["comparison"][cname] = {
                k: {"v04_actual": dev[k], "v05_target": tgt[k],
                    "delta": round(tgt[k] - dev[k], 5) if isinstance(dev[k], (int, float)) else None}
                for k in keys if k in dev and k in tgt
            }

    audit_summary = {
        "screens": len(audits),
        "all_checks_passed": all(all(v for v in a["checks"].values()) for a in audits.values()),
        "all_text_within_canvas": all(a["checks"]["all_text_within_canvas"] for a in audits.values()),
        "all_text_within_safe_area_24_20": all(a["checks"]["all_text_within_safe_area_24_20"] for a in audits.values()),
        "no_text_ink_overlap": all(a["checks"]["no_text_ink_overlap"] for a in audits.values()),
        "min_font_px_ge_12": all(a["checks"]["min_font_px_ge_12"] for a in audits.values()),
        "font_sizes_baked": all(a["checks"]["font_sizes_baked"] for a in audits.values()),
        "cjk_from_curated_set": all(a["checks"]["cjk_from_curated_set"] for a in audits.values()),
        "text_contrast_ge_4_5": all(a["checks"]["text_contrast_ge_4_5"] for a in audits.values()),
        "hint_ink_bottom_le_458": all(a["checks"]["hint_ink_bottom_le_458"] for a in audits.values()),
        "min_contrast": min(a["min_contrast"] for a in audits.values() if a["min_contrast"] is not None),
        "min_font_px": min(a["min_font_px"] for a in audits.values() if a["min_font_px"] is not None),
        "cjk_source": CJK_SOURCE,
        "cjk_weight_variation": base.CJK_WEIGHT,
        "safe_area": {"x_min": 24, "x_max": 456, "y_min": 20, "y_max": 460},
        "hint_contract": {"y_top": 442, "en_ink": [444, 456], "zh_ink": [443, 458]},
        "font_size_contract": {k: sorted(v) for k, v in ALLOWED_SIZES.items()},
        "storyboard": {
            "file": sb_path.name, "size": list(storyboard.size),
            "frames": 3, "ticks": 6, "tick_ms_at_30hz": 33.3, "fade_ms": 200,
            "curtain_alpha": [150, 0], "mid_frame_tick": 3, "mid_frame_alpha": 75,
            "reduce_motion": "skip curtain (0 ticks, instant cut)",
        },
        "comparison_sheet": {"file": compare_path.name, "size": list(compare.size)},
    }
    audit_doc = {
        "generated_by": "design/polish-v0.5/render_targets_v05.py",
        "summary": audit_summary,
        "screens": audits,
    }
    (HERE / "layout-audit.json").write_text(json.dumps(audit_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "current-vs-target.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("Generated", len(built), "targets + storyboard + compare sheet in", HERE)
    for filename, screen in built:
        a = audits[screen.name]
        print(f" - {filename:42s} px_min={a['min_font_px']:>2} contrast_min={a['min_contrast']:>5} "
              f"checks={'PASS' if all(a['checks'].values()) else 'FAIL'}")
    print("audit summary:", json.dumps(audit_summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
