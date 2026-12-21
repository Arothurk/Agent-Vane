#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Token Dial / 配额罗盘 — static mockup generator (v0.2.0 feature-complete).

Renders the 480x480 "RUNWAY // 余量开环" design states with Pillow at 4x
supersampling (LANCZOS down to 480x480). v0.2.0 keeps the 12 original states
(01-11, 13) and adds the hardware-fused expansion screens (14-23, 17b studio):

  14 main large type       15 main low battery (on-battery glyph)
  16 AOD dim               17 sleep + DND (pure black)  + 17b studio study
  18 RUNWAY LOG 30D        19 COMMAND DECK hub         20 DISPLAY settings
  21 SOUND settings        22 SYSTEM / power           23 FOCUS settings

Composes a legacy 12-state board (1920x1760) and the full v0.2.0 overview
board 24_v2_feature_sheet.png (1920x3080, 23 tiles in 4 columns).
00_overview.png and contact-sheet.png are byte-identical copies of 24.

Every text draw is recorded and checked against the four font cmaps
(`MISSING GLYPHS = []`), and geometry/fit checks are appended to FIT_LOG.

Fonts are loaded relative to this file from ../assets/fonts (OFL):
  Rajdhani-Bold / Rajdhani-SemiBold / JetBrainsMono-Medium / NotoSansSC-VF

Usage (from any cwd):
    python token_dial/tools/generate_mockups.py
Outputs (../design/mockups/):
    01_main_normal_zh.png ... 13_main_unpaired_zh.png   (original 12)
    14_main_large_type_zh.png ... 23_settings_focus_haptics_zh.png
    17b_sleep_dnd_studio.png
    12_states_contact_sheet.png   (legacy 12-state board, v0.2.0 labels)
    24_v2_feature_sheet.png       (full v0.2.0 overview board)
    00_overview.png, contact-sheet.png (copies of 24)
"""
from __future__ import annotations

import math
import shutil
import sys
import time
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FONT_DIR = ROOT / "assets" / "fonts"
OUT_DIR = ROOT / "design" / "mockups"
EVID_DIR = ROOT / "evidence" / "mockups"

W = H = 480
S = 4  # supersample factor
WS, HS = W * S, H * S

PALETTE = {
    "void": "#000000",
    "carbon": "#14171A",
    "panel": "#1B1F23",
    "bone": "#F0EEE4",
    "ash": "#8A8F98",
    "track": "#2A2E35",
    "signal": "#C7FF3A",
    "caution": "#FFC400",
    "critical": "#FF6A00",
    "over": "#FF2E4C",
    "sync": "#4DE8FF",
    "paper": "#ECE2D0",
    "ink": "#130918",
    "gold": "#F1AA1C",
}


# --------------------------------------------------------------------------
# color helpers
# --------------------------------------------------------------------------
def C(c):
    """Return an RGB tuple from a palette name, '#rrggbb' or tuple."""
    if isinstance(c, tuple):
        return c
    if c.startswith("#"):
        h = c[1:]
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    return C(PALETTE[c])


def BL(bg, fg, a):
    """Opaque blend of fg over bg with alpha a (0..1)."""
    b, f = C(bg), C(fg)
    return tuple(int(round(b[i] * (1 - a) + f[i] * a)) for i in range(3))


def fade(c, a, bg="void"):
    return BL(bg, c, a)


# --------------------------------------------------------------------------
# fonts
# --------------------------------------------------------------------------
FONT_FILES = {
    "rajb": "Rajdhani-Bold.ttf",
    "rajs": "Rajdhani-SemiBold.ttf",
    "mono": "JetBrainsMono-Medium.ttf",
    "noto": "NotoSansSC-VF.ttf",
}


@lru_cache(maxsize=None)
def _font(key, px, weight):
    f = ImageFont.truetype(str(FONT_DIR / FONT_FILES[key]), px)
    if key == "noto":
        if weight == "SemiBold":
            f.set_variation_by_axes([600])
        elif weight == "Demi":
            f.set_variation_by_axes([450])
        else:
            f.set_variation_by_name(weight or "Medium")
    return f


def F(key, size, weight=None, scale=None):
    sc = S if scale is None else scale
    if key == "noto" and weight is None:
        weight = "Medium"
    px = max(1, int(round(size * sc)))
    return _font(key, px, weight)


# --------------------------------------------------------------------------
# glyph audit + rich-text runs
# --------------------------------------------------------------------------
AUDITED_TEXT = []  # (font_key, text, source)


def _audit_text(key, text, source="runs"):
    AUDITED_TEXT.append((key, text, source))


def _has_cjk(text):
    return any(
        0x2E80 <= ord(ch) <= 0x9FFF
        or 0xF900 <= ord(ch) <= 0xFAFF
        or 0xFF00 <= ord(ch) <= 0xFFEF
        for ch in text
    )


def R(text, key="mono", size=14, color="bone", weight=None, track=0.0):
    if key != "noto" and _has_cjk(text):
        raise ValueError(f"CJK text must use Noto Sans SC run: {text!r} ({key})")
    return ("text", text, key, size, color, weight, track)


def GAP(px):
    return ("gap", px)


def DOT(color="ash", r=1.5, gap=5.0, dy=-5.5):
    return ("dot", r, color, gap, dy)


def run_width(run, scale=None):
    sc = S if scale is None else scale
    kind = run[0]
    if kind == "gap":
        return run[1]
    if kind == "dot":
        return 2 * run[3] + 2 * run[1]
    _, text, key, size, color, weight, track = run
    f = F(key, size, weight, sc)
    if track:
        return f.getlength(text) / sc + track * size * (len(text) - 1)
    return f.getlength(text) / sc


def runs_width(runs, scale=None):
    return sum(run_width(r, scale) for r in runs)


def draw_runs(d, x, baseline, runs, align="left", alpha=None, bg="void",
              scale=None):
    """Draw rich runs on a common baseline. x/baseline in design space."""
    sc = S if scale is None else scale
    total = runs_width(runs, sc)
    if align == "center":
        x -= total / 2
    elif align == "right":
        x -= total
    for run in runs:
        kind = run[0]
        if kind == "gap":
            x += run[1]
            continue
        if kind == "dot":
            _, r, color, gap, dy = run
            cx = x + gap + r
            cy = baseline + dy
            cc = C(color)
            if alpha is not None:
                cc = fade(cc, alpha, bg)
            d.ellipse(
                [(cx - r) * sc, (cy - r) * sc, (cx + r) * sc, (cy + r) * sc],
                fill=cc,
            )
            x += 2 * gap + 2 * r
            continue
        _, text, key, size, color, weight, track = run
        _audit_text(key, text, "runs")
        f = F(key, size, weight, sc)
        cc = C(color)
        if alpha is not None:
            cc = fade(cc, alpha, bg)
        if track:
            for ch in text:
                d.text((x * sc, baseline * sc), ch, font=f, fill=cc, anchor="ls")
                x += f.getlength(ch) / sc + track * size
        else:
            d.text((x * sc, baseline * sc), text, font=f, fill=cc, anchor="ls")
            x += f.getlength(text) / sc
    return total


# --------------------------------------------------------------------------
# canvas + geometry helpers
# --------------------------------------------------------------------------
class Canvas:
    def __init__(self):
        self.img = Image.new("RGBA", (WS, HS), C("void") + (255,))
        self.d = ImageDraw.Draw(self.img)

    def save(self, path):
        out = self.img.convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
        out.save(path, "PNG", optimize=True)
        return out


def polar(cx, cy, r, deg):
    a = math.radians(deg)
    return (cx + r * math.cos(a), cy + r * math.sin(a))


def P(pt):
    return (pt[0] * S, pt[1] * S)


def draw_line(d, p0, p1, color, width):
    d.line([P(p0), P(p1)], fill=C(color), width=max(1, int(round(width * S))))


def draw_circle(d, cx, cy, r, color):
    d.ellipse(
        [(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=C(color)
    )


def draw_radial(d, cx, cy, r0, r1, deg, width, color):
    d.line(
        [P(polar(cx, cy, r0, deg)), P(polar(cx, cy, r1, deg))],
        fill=C(color),
        width=max(1, int(round(width * S))),
    )


def arc_poly(cx, cy, r, width, a0, a1, steps=None):
    """Annular sector polygon in output px."""
    if steps is None:
        steps = max(6, int(abs(a1 - a0) / 1.0) + 1)
    ro, ri = r + width / 2.0, r - width / 2.0
    outer = [P(polar(cx, cy, ro, a0 + (a1 - a0) * i / steps)) for i in range(steps + 1)]
    inner = [P(polar(cx, cy, ri, a1 + (a0 - a1) * i / steps)) for i in range(steps + 1)]
    return outer + inner


def draw_arc_stroke(d, cx, cy, r, width, a0, a1, color, cap_start=False, cap_end=False):
    if a1 - a0 <= 1e-6:
        return
    c = C(color)
    d.polygon(arc_poly(cx, cy, r, width, a0, a1), fill=c)
    if cap_start:
        p = polar(cx, cy, r, a0)
        d.ellipse(
            [(p[0] - width / 2) * S, (p[1] - width / 2) * S,
             (p[0] + width / 2) * S, (p[1] + width / 2) * S], fill=c
        )
    if cap_end:
        p = polar(cx, cy, r, a1)
        d.ellipse(
            [(p[0] - width / 2) * S, (p[1] - width / 2) * S,
             (p[0] + width / 2) * S, (p[1] + width / 2) * S], fill=c
        )


def make_arc_mask(cx, cy, r, width, a0, a1, cap_start=False, cap_end=False):
    m = Image.new("L", (WS, HS), 0)
    md = ImageDraw.Draw(m)
    md.polygon(arc_poly(cx, cy, r, width, a0, a1), fill=255)
    for flag, ang in ((cap_start, a0), (cap_end, a1)):
        if flag:
            p = polar(cx, cy, r, ang)
            md.ellipse(
                [(p[0] - width / 2) * S, (p[1] - width / 2) * S,
                 (p[0] + width / 2) * S, (p[1] + width / 2) * S], fill=255
            )
    return m


def hatch_overlay(cv, mask, color="void", alpha=0.78, pitch=8.6, stripe=3.2):
    """45-degree stripes clipped by a 480-space mask (L, output size)."""
    layer = Image.new("RGBA", (WS, HS), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    c = C(color) + (int(round(alpha * 255)),)
    step = max(2, int(round(pitch * S)))
    sw = max(1, int(round(stripe * S)))
    for x in range(-HS, WS + HS, step):
        ld.line([(x, HS), (x + HS, 0)], fill=c, width=sw)
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    cv.img.alpha_composite(layer)


def draw_dashed_arc(d, cx, cy, r, width, a0, total_px, core_px, gap_px, color_fn,
                    cap=True, start_px=0.0):
    deg_per_px = 180.0 / (math.pi * r)
    period = core_px + gap_px
    s = start_px
    while s < total_px - 0.5:
        s1 = min(s + core_px, total_px)
        if s1 - s > 0.4:
            ga = a0 + s * deg_per_px
            gb = a0 + s1 * deg_per_px
            col = color_fn(s, s1) if callable(color_fn) else color_fn
            draw_arc_stroke(d, cx, cy, r, width, ga, gb, col, cap_start=cap, cap_end=cap)
        s += period


def draw_rounded(d, x0, y0, x1, y1, r, fill=None, outline=None, width=1.0,
                 scale=None):
    sc = S if scale is None else scale
    d.rounded_rectangle(
        [x0 * sc, y0 * sc, x1 * sc, y1 * sc],
        radius=r * sc,
        fill=C(fill) if fill is not None else None,
        outline=C(outline) if outline is not None else None,
        width=max(1, int(round(width * sc))) if outline is not None else 1,
    )


def draw_hline(cv, x0, x1, y, color, width=1.0):
    cv.d.line([(x0 * S, y * S), (x1 * S, y * S)], fill=C(color),
              width=max(1, int(round(width * S))))


# --------------------------------------------------------------------------
# shared main-screen components
# --------------------------------------------------------------------------
PROV_C = BL(C("ash"), C("bone"), 0.5)


def live_dot(cv, cx, cy, color, halo=True, r=3.3):
    if halo:
        draw_circle(cv.d, cx, cy, r + 3.4, fade(color, 0.20))
    draw_circle(cv.d, cx, cy, r, color)


def battery_spec(soc, on_battery=True, charging=False):
    """Battery glyph policy (v0.2).

    The glyph is shown ONLY when running on battery (not USB / not charging).
    <=5% uses `over`, <=15% uses `caution`, otherwise `bone` (restrained).
    Returns (visible, color_token).
    """
    if not on_battery or charging:
        return (False, None)
    if soc <= 5:
        return (True, "over")
    if soc <= 15:
        return (True, "caution")
    return (True, "bone")


def draw_battery_glyph(cv, x, cy, soc, color="caution"):
    """Tiny 18x10 battery outline + nub + proportional fill. x = left edge."""
    d = cv.d
    col = C(color)
    # body outline (void inside so it sits cleanly on pure black)
    draw_rounded(d, x, cy - 5.0, x + 18.0, cy + 5.0, 1.8, fill=C("void"),
                 outline=col, width=1.25)
    # nub
    draw_rounded(d, x + 19.0, cy - 2.3, x + 21.4, cy + 2.3, 0.9, fill=col)
    # fill bar: 12.4px interior, proportional; min 1.2px for any soc > 0
    fill_w = 12.4 * max(0.0, min(100.0, soc)) / 100.0
    if soc > 0:
        fill_w = max(1.2, fill_w)
    if fill_w > 0.2:
        draw_rounded(d, x + 2.8, cy - 2.2, x + 2.8 + fill_w, cy + 2.2, 0.8, fill=col)


def top_bar(cv, right="live", dim=1.0, battery=None):
    """Single-row top bar: wordmark left, status right (no clock, no row 2).

    battery: optional dict {"soc": int, "on_battery": bool, "charging": bool}.
    When visible (on battery, not charging), a tiny battery glyph + "12%" sits
    immediately left of the LIVE dot, in `caution` (<=15%) or `over` (<=5%).
    LIVE itself never moves, and the dial/hero below are untouched.
    """
    d = cv.d
    f = lambda c: fade(c, dim) if dim < 1.0 else C(c)

    draw_runs(d, 56, 56, [R("TOKEN DIAL // 01", "mono", 14, f("ash"), track=0.02)])
    if right == "live":
        runs = [R("LIVE", "mono", 14, f("bone"), track=0.05)]
        w = runs_width(runs)
        x0 = 424 - w
        live_dot(cv, x0 - 12, 50.2, f("signal"))
        draw_runs(d, x0, 56, runs)
        if battery is not None:
            soc = int(battery.get("soc", 0))
            visible, bcol = battery_spec(
                soc,
                on_battery=battery.get("on_battery", True),
                charging=battery.get("charging", False),
            )
            if visible:
                txt_runs = [R(f"{soc}%", "mono", 13, C(bcol), track=0.04)]
                tw = runs_width(txt_runs)
                # clear the LIVE dot halo (live dot center x0-12, halo r 6.7)
                tx1 = x0 - 12 - 6.7 - 10.0
                draw_runs(d, tx1, 56, txt_runs, align="right")
                icon_x = tx1 - tw - 5.0 - 21.4
                draw_battery_glyph(cv, icon_x, 50.2, soc, bcol)
    elif right == "demo":
        runs = [R("DEMO", "mono", 14, C("sync"), track=0.08)]
        w = runs_width(runs)
        x0 = 424 - w
        live_dot(cv, x0 - 12, 50.2, C("sync"))
        draw_runs(d, x0, 56, runs)
    elif right == "pairing":
        runs = [R("PAIRING", "mono", 14, C("sync"), track=0.08)]
        w = runs_width(runs)
        x0 = 424 - w
        live_dot(cv, x0 - 12, 50.2, C("sync"))
        draw_runs(d, x0, 56, runs)
    elif right == "offline":
        draw_runs(d, 424, 56, [R("◌ OFFLINE", "mono", 14, f("ash"), track=0.05)],
                  align="right")
    elif right == "unpaired":
        draw_runs(d, 424, 56, [R("◌ UNPAIRED", "mono", 14, C("sync"), track=0.05)],
                  align="right")


def draw_ticks(cv, style="normal"):
    d = cv.d
    angles = [a for a in range(0, 360, 15) if not (60 <= a <= 120)]
    majors = {0, 180, 270}
    for a in angles:
        if style == "normal":
            if a in majors:
                draw_radial(d, 240, 212, 154.5, 165.5, a, 2.0, C("#7E848E"))
            else:
                draw_radial(d, 240, 212, 157.5, 163.0, a, 1.4, C("#454B54"))
        elif style == "double":
            if a in majors:
                draw_radial(d, 240, 212, 154.5, 161.0, a, 2.0, C("#7E848E"))
                draw_radial(d, 240, 212, 163.2, 168.0, a, 2.0, C("critical"))
            else:
                draw_radial(d, 240, 212, 156.8, 161.0, a, 1.4, C("#4A4F58"))
                draw_radial(d, 240, 212, 163.6, 168.0, a, 1.5, C("critical"))
        elif style == "offline":
            if a in majors:
                draw_radial(d, 240, 212, 155.0, 165.0, a, 2.0, C("#565B63"))
            else:
                draw_radial(d, 240, 212, 157.5, 163.0, a, 1.4, C("#343940"))


def pace_marker(cv):
    """Amber ETA notch pointing inward on the outer tick ring."""
    d = cv.d
    ang = 320.0
    apex = polar(240, 212, 157, ang)
    b1 = polar(240, 212, 171, ang - 2.4)
    b2 = polar(240, 212, 171, ang + 2.4)
    d.polygon([P(apex), P(b1), P(b2)], fill=C("caution"))
    draw_radial(d, 240, 212, 165.0, 171.0, ang, 1.6, C("caution"))


def draw_ring(cv, style, remaining, tip=None, hatch=False, rem_for_dash=None):
    """style: bone | caution | critical | over | offline | unpaired."""
    d = cv.d
    cx, cy, r, w = 240, 212, 146, 16
    a0 = 120.0
    if style == "over":
        draw_arc_stroke(d, cx, cy, r, w, a0, a0 + 300, C("over"))
        mask = make_arc_mask(cx, cy, r, w, a0, a0 + 300)
        hatch_overlay(cv, mask, color="void", alpha=0.80, pitch=8.8, stripe=3.4)
        return
    if style == "offline":
        draw_arc_stroke(d, cx, cy, r, w, a0, a0 + 300, C("#16191D"))
        total = 300.0 * math.pi * r / 180.0
        remf = (rem_for_dash if rem_for_dash is not None else remaining) / 100.0

        def colfn(s, s1):
            mid = (s + s1) * 0.5 / total
            return C("#7C828C") if mid <= remf else C("#3B4048")

        draw_dashed_arc(d, cx, cy, r, w, a0, total, 4.0, 27.0, colfn, cap=True)
        return
    if style == "unpaired":
        total = 300.0 * math.pi * r / 180.0
        draw_dashed_arc(d, cx, cy, r, 12, a0, total, 4.0, 26.0,
                        C("#6C6961"), cap=True)
        # gentle cyan placeholder sweep (4 pills)
        deg_per_px = 180.0 / (math.pi * r)
        for s in (6.0, 36.0, 66.0, 96.0):
            ga = a0 + s * deg_per_px
            gb = a0 + (s + 8.0) * deg_per_px
            draw_arc_stroke(d, cx, cy, r, 16, ga, gb, C("sync"),
                            cap_start=True, cap_end=True)
        return

    # track
    draw_arc_stroke(d, cx, cy, r, w, a0, a0 + 300, C("track"))
    sweep = max(0.0, min(100.0, remaining)) / 100.0 * 300.0
    if sweep <= 0.01:
        return
    end = a0 + sweep
    active = {"bone": C("bone"), "caution": C("caution"),
              "critical": C("critical")}[style]
    draw_arc_stroke(d, cx, cy, r, w, a0, end, active, cap_end=True)
    if hatch:
        mask = make_arc_mask(cx, cy, r, w, a0, end, cap_end=True)
        hatch_overlay(cv, mask, color="void", alpha=0.72, pitch=8.2, stripe=3.0)
    if tip:
        tip_deg = 8.0 / (math.pi * r) * 180.0
        draw_arc_stroke(d, cx, cy, r, w, end - tip_deg, end, C(tip), cap_end=True)


def draw_hero(cv, digits, pct_color, hero_color="bone", opacity=1.0, tilde=False,
              digits_size=104, suffix_size=36, baseline=210, cx=240):
    d = cv.d
    f_d = F("rajb", digits_size)
    f_p = F("rajb", suffix_size)
    w_d = f_d.getlength(digits) / S
    w_p = f_p.getlength("%") / S
    f_t = F("rajb", 58)
    w_t = (f_t.getlength("~") / S + 3) if tilde else 0.0
    gap = 4.0
    total = w_t + w_d + gap + w_p
    x = cx - total / 2

    def cc(name):
        c = C(name)
        return fade(c, opacity) if opacity < 1.0 else c

    _audit_text("rajb", digits, "hero")
    _audit_text("rajb", "%", "hero")
    if tilde:
        _audit_text("rajb", "~", "hero")
        d.text((x * S, (baseline - 19) * S), "~", font=f_t, fill=cc("bone"),
               anchor="ls")
        x += w_t
    d.text((x * S, baseline * S), digits, font=f_d, fill=cc(hero_color), anchor="ls")
    x += w_d + gap
    d.text((x * S, baseline * S), "%", font=f_p, fill=cc(pct_color), anchor="ls")


def window_label(cv, baseline=127, dim=1.0, size=18, provider="CLAUDE CODE", window="5H"):
    """Dial-top context label: provider · window (Claude Code / Codex / OpenCode)."""
    c_prov = fade("#BDBBB3", dim) if dim < 1 else C("#BDBBB3")
    c_dot = fade("#727880", dim) if dim < 1 else C("#727880")
    c_win = fade("#E7E4DA", dim) if dim < 1 else C("#E7E4DA")
    k = size / 18.0
    runs = [R(provider, "mono", size, c_prov, track=0.04),
            DOT(c_dot, r=1.7 * k, gap=6.0 * k, dy=-6.2 * k),
            R(window, "mono", size, c_win, track=0.08)]
    w = draw_runs(cv.d, 240, baseline, runs, align="center")
    return w, runs


def left_label(cv, baseline=236, lang="zh", dim=1.0, en_size=16, cn_size=20,
               dot=None):
    c_ash = fade("ash", dim) if dim < 1 else C("ash")
    c_bone = fade("#E7E4DA", dim) if dim < 1 else C("#E7E4DA")
    c_dot = fade("#727880", dim) if dim < 1 else C("#727880")
    dr, dg, ddy = dot if dot else (1.4, 5.0, -5.6)
    runs = [R("LEFT", "mono", en_size, c_ash, track=0.1),
            DOT(c_dot, r=dr, gap=dg, dy=ddy)]
    if lang == "zh":
        runs.append(R("剩余", "noto", cn_size, c_bone))
    else:
        runs.append(R("REMAINING", "mono", en_size - 1, c_bone, track=0.1))
    w = draw_runs(cv.d, 240, baseline, runs, align="center")
    return w, runs


def eta_line(cv, baseline=264, value="≈ 23m", color="bone", key="rajs", size=30,
             dim=1.0, label="OUT", label_size=15, gap=9):
    c_label = fade("ash", dim) if dim < 1 else C("ash")
    c_val = C(color)
    if dim < 1:
        c_val = fade(c_val, dim)
    runs = [R(label, "mono", label_size, c_label, track=0.12), GAP(gap),
            R(value, key, size, c_val)]
    w = draw_runs(cv.d, 240, baseline, runs, align="center")
    return w, runs


def subline(cv, baseline, text, color):
    draw_runs(cv.d, 240, baseline, [R(text, "noto", 19, C(color), "Medium")],
              align="center")


def reset_line(cv, baseline=373, size=24, countdown="02:14:08", clock="22:40",
               dim=1.0, gap=9):
    c_ash = fade("ash", dim) if dim < 1 else C("ash")
    c_bone = fade("bone", dim) if dim < 1 else C("bone")
    runs = [R("RESET", "mono", size, c_ash, track=0.05), GAP(gap),
            R(countdown, "mono", size, c_bone, track=0.02), GAP(gap),
            R("→", "mono", size, c_ash), GAP(gap),
            R(clock, "mono", size, c_bone, track=0.02)]
    w = draw_runs(cv.d, 240, baseline, runs, align="center")
    return w


def weekly_strip(cv, pct=41, tstr="3d04h", bar_y=401, baseline=411, dim=1.0,
                 fill="bone", tilde=False, label_size=15, value_size=16,
                 seg_w=13.0, seg_gap=3.0, bar_h=8.0, gap1=10.0, gap2=12.0,
                 dot=(1.4, 5.0, -5.3)):
    d = cv.d
    c_label = fade("ash", dim) if dim < 1 else C("ash")
    c_bone = fade("bone", dim) if dim < 1 else C("bone")
    c_ash = fade("ash", dim) if dim < 1 else C("ash")
    c_dot = fade("#727880", dim) if dim < 1 else C("#727880")
    c_fill = fade(fill, dim) if dim < 1 else C(fill)
    c_track = fade("#2A2E35", 0.85) if dim < 1 else C("track")
    dr, dg, ddy = dot

    left = [R("WK", "mono", label_size, c_label, track=0.08)]
    wl = runs_width(left)
    nseg = 10
    bar_w = nseg * seg_w + (nseg - 1) * seg_gap
    num_txt = ("~" if tilde else "") + f"{pct}%"
    right = [R(num_txt, "mono", value_size, c_bone, track=0.02),
             DOT(c_dot, r=dr, gap=dg, dy=ddy),
             R(tstr, "mono", value_size, c_ash, track=0.02)]
    wr = runs_width(right)
    total = wl + gap1 + bar_w + gap2 + wr
    x = 240 - total / 2
    x_start = x
    draw_runs(d, x, baseline, left)
    x += wl + gap1
    for i in range(nseg):
        sx = x + i * (seg_w + seg_gap)
        draw_rounded(d, sx, bar_y, sx + seg_w, bar_y + bar_h, 1.4, fill=c_track)
        frac = max(0.0, min(1.0, (pct - i * 10.0) / 10.0))
        if frac > 0.0:
            fw = seg_w * frac
            if fw >= 2.2:
                draw_rounded(d, sx, bar_y, sx + fw, bar_y + bar_h, 1.4, fill=c_fill)
            else:
                d.rectangle([sx * S, bar_y * S, (sx + fw) * S, (bar_y + bar_h) * S],
                            fill=c_fill)
    x += bar_w + gap2
    draw_runs(d, x, baseline, right)
    return total, x_start


def draw_chip(cv, cx, top, h, runs, fill, border=None, border_w=1.2, pad_x=13.0,
              text_dy=6.2, baseline=None):
    w = runs_width(runs) + 2 * pad_x
    x0, x1 = cx - w / 2, cx + w / 2
    draw_rounded(cv.d, x0, top, x1, top + h, h / 2, fill=fill,
                 outline=border, width=border_w)
    bl = baseline if baseline is not None else top + h / 2 + text_dy
    draw_runs(cv.d, cx, bl, runs, align="center")
    return w


# --------------------------------------------------------------------------
# MAIN SCREEN states
# --------------------------------------------------------------------------
def chip_cruise(cv, large=False, top=269):
    if not large:
        runs = [R("CRUISE", "mono", 16.5, C("signal"), track=0.08),
                DOT(BL(C("signal"), C("ash"), 0.35), r=1.5, gap=5.5, dy=-5.8),
                R("巡航", "noto", 19, C("bone"))]
        w = draw_chip(cv, 240, top, 35, runs,
                      fill=BL(C("void"), C("signal"), 0.07),
                      border=BL(C("void"), C("signal"), 0.55), border_w=1.2,
                      pad_x=14, text_dy=6.2)
        return w
    # large-type chip: EN 20 / CN 24, height 38, pad 12
    runs = [R("CRUISE", "mono", 20, C("signal"), track=0.08),
            DOT(BL(C("signal"), C("ash"), 0.35), r=1.8, gap=6.0, dy=-7.2),
            R("巡航", "noto", 24, C("bone"))]
    w = draw_chip(cv, 240, top, 38, runs,
                  fill=BL(C("void"), C("signal"), 0.07),
                  border=BL(C("void"), C("signal"), 0.55), border_w=1.3,
                  pad_x=12, text_dy=7.4)
    return w


def chip_pace(cv):
    runs = [R("▲", "mono", 15.5, C("caution")), GAP(4),
            R("EASE OFF", "mono", 16, C("caution"), track=0.04),
            DOT(BL(C("caution"), C("ash"), 0.25), r=1.5, gap=6, dy=-5.6),
            R("收油", "noto", 19, C("caution"))]
    w = draw_chip(cv, 240, 269, 35, runs,
                  fill=BL(C("void"), C("caution"), 0.08),
                  border=BL(C("void"), C("caution"), 0.82), border_w=1.2,
                  pad_x=13, text_dy=6.2)
    return w


def chip_80(cv):
    runs = [R("▲", "mono", 15.5, C("void")), GAP(4),
            R("EASE OFF", "mono", 16, C("void"), track=0.04),
            DOT(BL(C("void"), C("caution"), 0.35), r=1.5, gap=6, dy=-5.6),
            R("收油", "noto", 19, C("void"))]
    w = draw_chip(cv, 240, 269, 35, runs, fill=C("caution"), border=None,
                  pad_x=13, text_dy=6.2)
    return w


def chip_95(cv):
    runs = [R("▲▲", "mono", 15.5, C("void")), GAP(4),
            R("WRAP UP", "mono", 16, C("void"), track=0.04),
            DOT(BL(C("void"), C("critical"), 0.4), r=1.5, gap=6, dy=-5.6),
            R("收尾", "noto", 19, C("void"))]
    w = draw_chip(cv, 240, 269, 35, runs, fill=C("critical"), border=None,
                  pad_x=13, text_dy=6.2)
    return w


def chip_over(cv):
    runs = [R("✕", "mono", 15.5, C("void")), GAP(4),
            R("HOLD", "mono", 16, C("void"), track=0.04),
            DOT(BL(C("void"), C("over"), 0.4), r=1.5, gap=6, dy=-5.6),
            R("停火", "noto", 19, C("void"))]
    w = draw_chip(cv, 240, 269, 35, runs, fill=C("over"), border=None,
                  pad_x=14, text_dy=6.2)
    return w


FIT_LOG = []


def _fit(name, w, bottom, h=35):
    # allowed half width inside inner radius 138 (5px breathing room)
    half = math.sqrt(133**2 - (bottom - 212) ** 2)
    FIT_LOG.append((name, round(w, 1), round(half * 2, 1),
                    "OK" if w / 2 <= half else "OVERFLOW"))


def _gfit(name, w, y_far, r_inner=133.0, cy=212.0):
    """Chord fit inside the dial ring at the element's farthest vertical edge."""
    dy = abs(y_far - cy)
    half = math.sqrt(r_inner**2 - dy**2) if dy < r_inner else 0.0
    FIT_LOG.append((name, round(w, 1), round(half * 2, 1),
                    "OK" if w / 2 <= half else "OVERFLOW"))
    return half * 2


def _chk_max(name, value, limit):
    FIT_LOG.append((name, round(value, 1), round(limit, 1),
                    "OK" if value <= limit + 1e-6 else "OVERFLOW"))


def _chk_min(name, value, limit):
    FIT_LOG.append((name, round(value, 1), round(limit, 1),
                    "OK" if value + 1e-6 >= limit else "TIGHT"))


def _chk_eq(name, value, limit):
    FIT_LOG.append((name, round(value, 1), round(limit, 1),
                    "OK" if abs(value - limit) < 1e-6 else "MISMATCH"))


def _main_cruise(cv, battery=None, tag="01"):
    top_bar(cv, right="live", battery=battery)
    draw_ticks(cv, "normal")
    draw_ring(cv, "bone", 64, tip="signal")
    window_label(cv, 127)
    draw_hero(cv, "64", "signal")
    left_label(cv, 236)
    eta_line(cv, 264, "≈ 23m", "bone")
    w = chip_cruise(cv)
    _fit(f"{tag}_chip", w, 304)
    _chk_max(f"{tag}_chip_max192", w, 192)
    reset_line(cv, 373)
    weekly_strip(cv, 41, "3d04h")
    return w


def main_normal(cv):
    return _main_cruise(cv, battery=None, tag="01")


def main_opencode(cv):
    """25 · L1 CRUISE sample with OpenCode as a first-class source.

    OpenCode Go usage windows: 5H left 62% (master), WK left 70%, 30D left 76%.
    Only the 5H master is on L1; sample values mirror snapshot_opencode_normal.
    """
    top_bar(cv, right="live")
    draw_ticks(cv, "normal")
    draw_ring(cv, "bone", 62, tip="signal")
    ww, _ = window_label(cv, 127, provider="OPENCODE", window="5H")
    _fit("25_window_label", ww, 138)
    draw_hero(cv, "62", "signal")
    left_label(cv, 236)
    eta_line(cv, 264, "≈ 41m", "bone")
    w = chip_cruise(cv)
    _fit("25_chip", w, 304)
    _chk_max("25_chip_max192", w, 192)
    reset_line(cv, 373, countdown="03:05:08", clock="23:31")
    weekly_strip(cv, 70, "3d04h")
    return w


def main_low_battery(cv):
    """15 · main CRUISE with on-battery SOC 12% glyph in the top bar.

    Quota content, ring, hero, labels, chip, reset and weekly strip are drawn
    by the exact same path as 01; only the top-bar battery glyph is added.
    """
    w = _main_cruise(cv, battery={"soc": 12, "on_battery": True, "charging": False},
                     tag="15")
    # geometry of the top-bar group (must not crowd the left wordmark)
    title_w = runs_width([R("TOKEN DIAL // 01", "mono", 14, C("ash"), track=0.02)])
    live_runs = [R("LIVE", "mono", 14, C("bone"), track=0.05)]
    x0 = 424 - runs_width(live_runs)
    txt_runs = [R("12%", "mono", 13, C("caution"), track=0.04)]
    tx1 = x0 - 12 - 6.7 - 10.0
    icon_x = tx1 - runs_width(txt_runs) - 5.0 - 21.4
    _chk_min("15_topbar_gap", icon_x - (56 + title_w), 24)
    _chk_max("15_topbar_icon_x", 56 + title_w + 24, icon_x)
    return w


def main_large_type(cv):
    """14 · L1 CRUISE, large-type accessibility mode (normal 64%).

    - No sub-copy; hero 112px / suffix 40px, same dial center.
    - CLAUDE CODE · 5H kept at 18px.
    - LEFT · 剩余 (19/24), chip (20/24, h38), ETA (34), reset (26), weekly
      (19/21, 10 segments 14x9) are enlarged; vertical gaps verified below.
    """
    top_bar(cv, right="live")
    draw_ticks(cv, "normal")
    draw_ring(cv, "bone", 64, tip="signal")

    ww, _ = window_label(cv, 124)
    _gfit("14_window_label", ww, 110.8)
    draw_hero(cv, "64", "signal", digits_size=112, suffix_size=40, baseline=207)
    _audit_text("rajb", "64", "hero14")
    w_hero = F("rajb", 112).getlength("64") / S + 4.0 + F("rajb", 40).getlength("%") / S
    _gfit("14_hero", w_hero, 134.8)
    lw, _ = left_label(cv, 239, en_size=20, cn_size=26, dot=(1.8, 5.6, -6.4))
    _gfit("14_left_label", lw, 219.0)
    ew, _ = eta_line(cv, 269, "≈ 23m", "bone", size=34, label_size=16, gap=10)
    _gfit("14_eta", ew, 247.0)
    w = chip_cruise(cv, large=True, top=275)
    _fit("14_chip", w, 313)
    rw = reset_line(cv, 372, size=26)
    _chk_max("14_reset_w", rw, 368)
    wtot, _ = weekly_strip(cv, 41, "3d04h", bar_y=402, baseline=414,
                           label_size=20, value_size=22, seg_w=14.0, seg_gap=3.0,
                           bar_h=9.0, gap1=10.0, gap2=12.0, dot=(1.8, 5.6, -6.8))
    _chk_max("14_weekly_w", wtot, 368)
    # vertical clearance checks (baselines & recorded glyph heights)
    _chk_min("14_gap_window_hero", (207 - 72.2) - 124.0, 8.0)   # 10.8
    _chk_min("14_gap_hero_left", (239 - 20.0) - 207.0, 8.0)     # 12.0
    _chk_min("14_gap_left_eta", (269 - 22.0) - 239.0, 6.0)      # 8.0
    _chk_min("14_gap_eta_chip", 275.0 - 269.0, 5.0)             # 6.0
    _chk_min("14_gap_chip_reset", (372 - 19.2) - 313.0, 4.0)    # 39.8
    _chk_min("14_gap_reset_weekly", (414 - 16.2) - 372.0, 12.0)  # 25.8
    _chk_max("14_weekly_bottom", 414.2, 424.0)


def main_pace(cv):
    top_bar(cv, right="live")
    draw_ticks(cv, "normal")
    draw_ring(cv, "bone", 52, tip="signal")
    pace_marker(cv)
    window_label(cv, 127)
    draw_hero(cv, "52", "bone")
    left_label(cv, 236)
    eta_line(cv, 264, "≈ 40m", "caution")
    w = chip_pace(cv)
    _fit("02_pace", w, 304)
    _chk_max("02_chip_max192", w, 192)
    reset_line(cv, 373)
    weekly_strip(cv, 41, "3d04h")


def main_80(cv):
    top_bar(cv, right="live")
    draw_ticks(cv, "normal")
    draw_ring(cv, "caution", 20, tip="bone", hatch=True)
    window_label(cv, 127)
    draw_hero(cv, "20", "caution")
    left_label(cv, 236)
    eta_line(cv, 264, "≈ 28m", "caution")
    w = chip_80(cv)
    _fit("03_80", w, 304)
    _chk_max("03_chip_max192", w, 192)
    subline(cv, 364, "收个尾，留点余量", "caution")
    reset_line(cv, 388, size=22)
    weekly_strip(cv, 41, "3d04h", bar_y=402, baseline=412)


def main_95(cv):
    top_bar(cv, right="live")
    draw_ticks(cv, "double")
    draw_ring(cv, "critical", 5, tip="bone")
    window_label(cv, 127)
    draw_hero(cv, "5", "critical")
    left_label(cv, 236)
    eta_line(cv, 264, "≈ 7m", "critical", key="rajb", size=30)
    w = chip_95(cv)
    _fit("04_95", w, 304)
    _chk_max("04_chip_max192", w, 192)
    subline(cv, 364, "留把劲，等重置", "critical")
    reset_line(cv, 388, size=22, countdown="00:18:00", clock="20:44")
    weekly_strip(cv, 41, "3d04h", bar_y=402, baseline=412)


def main_over(cv):
    top_bar(cv, right="live")
    draw_ticks(cv, "normal")
    draw_ring(cv, "over", 0, hatch=True)
    window_label(cv, 127)
    draw_hero(cv, "0", "over", hero_color="over")
    left_label(cv, 236)
    runs = [R("已触顶", "noto", 19, C("over"), "Medium"),
            DOT(BL(C("over"), C("ash"), 0.35), r=1.4, gap=5.5, dy=-6.2),
            R("22:40", "mono", 18, C("bone"), track=0.02), GAP(6),
            R("回满", "noto", 19, C("bone"), "Medium")]
    draw_runs(cv.d, 240, 263, runs, align="center")
    w = chip_over(cv)
    _fit("05_over", w, 304)
    _chk_max("05_chip_max192", w, 192)
    reset_line(cv, 373)
    weekly_strip(cv, 41, "3d04h")


def main_offline(cv):
    top_bar(cv, right="offline", dim=0.62)
    draw_ticks(cv, "offline")
    draw_ring(cv, "offline", 64, rem_for_dash=64)
    window_label(cv, 124, dim=0.62)
    draw_hero(cv, "64", "bone", opacity=0.55, tilde=True, baseline=203)
    left_label(cv, 227, dim=0.72)

    # two-line offline capsule (long copy wraps inside the dial)
    line1 = [R("◌", "mono", 15, fade("#A8ABB2", 0.95)), GAP(4),
             R("OFFLINE", "mono", 15, C("#BBB9B2"), track=0.06),
             DOT(fade("#7C828C", 0.95), r=1.4, gap=5, dy=-5.2),
             R("桥接离线", "noto", 17, C("#C4C2BA"))]
    line2 = [R("20:22", "mono", 15, C("#9A9EA5"), track=0.1)]
    top, h = 242, 54
    w = max(runs_width(line1), runs_width(line2)) + 2 * 15
    draw_rounded(cv.d, 240 - w / 2, top, 240 + w / 2, top + h, 8,
                 fill=C("carbon"), outline=fade("#7C828C", 0.55), width=1.1)
    draw_runs(cv.d, 240, top + 23, line1, align="center")
    draw_runs(cv.d, 240, top + 43, line2, align="center")
    _fit("06_offline_chip", w, top + h)
    FIT_LOG.append(("06_offline_chip_h", h, top, "OK" if top + h <= 306 else "LOW"))

    # age / sync line in reset slot
    runs = [R("桥接离线", "noto", 18, C("#D3D1C9")),
            DOT(fade("#7C828C", 0.95), r=1.4, gap=5.5, dy=-5.8),
            R("最后同步", "noto", 18, C("#9A9EA5")), GAP(7),
            R("20:22", "mono", 17, C("#C4C2BA"), track=0.02)]
    draw_runs(cv.d, 240, 373, runs, align="center")
    weekly_strip(cv, 41, "3d04h", dim=0.55, tilde=True)


def main_demo(cv):
    # thin cyan hatch marker along the top edge
    mask = Image.new("L", (WS, HS), 0)
    md = ImageDraw.Draw(mask)
    md.rectangle([0, 0, WS, 13 * S], fill=255)
    hatch_overlay(cv, mask, color="sync", alpha=0.42, pitch=6.4, stripe=1.7)
    draw_hline(cv, 0, 480, 14.2, BL(C("void"), C("sync"), 0.55), 1.0)

    top_bar(cv, right="demo")
    draw_ticks(cv, "normal")
    draw_ring(cv, "bone", 64, tip="sync")
    window_label(cv, 123)
    draw_hero(cv, "64", "sync", baseline=200)
    left_label(cv, 222, lang="en")
    eta_line(cv, 245, "≈ 23m", "bone")

    # two-line DEMO capsule
    line1 = [R("DEMO", "mono", 16, C("sync"), track=0.1),
             DOT(fade(C("sync"), 0.55), r=1.5, gap=5.5, dy=-5.8),
             R("64%", "mono", 16, C("bone"), track=0.04)]
    line2 = [R("sample data", "mono", 13, BL(C("sync"), C("bone"), 0.25), track=0.08)]
    top, h = 253, 48
    w = max(runs_width(line1), runs_width(line2)) + 2 * 16
    draw_rounded(cv.d, 240 - w / 2, top, 240 + w / 2, top + h, 9,
                 fill=BL(C("void"), C("sync"), 0.08),
                 outline=BL(C("void"), C("sync"), 0.68), width=1.2)
    draw_runs(cv.d, 240, top + 21, line1, align="center")
    draw_runs(cv.d, 240, top + 39, line2, align="center")
    _fit("07_demo_chip", w, top + h)
    FIT_LOG.append(("07_demo_chip_h", h, top, "OK" if top + h <= 306 else "LOW"))

    reset_line(cv, 373)
    weekly_strip(cv, 41, "3d04h")


def main_unpaired(cv):
    top_bar(cv, right="unpaired")
    draw_ring(cv, "unpaired", 0)

    # inside dial: pairing code
    draw_runs(cv.d, 240, 143,
              [R("PAIR CODE", "mono", 14, C("ash"), track=0.16)], align="center")
    code = "482 197"
    _audit_text("rajb", code, "unpaired")
    f_code = F("rajb", 68)
    wc = f_code.getlength(code) / S
    cv.d.text((240 * S, 202 * S), code, font=f_code, fill=C("bone"), anchor="ms")
    # countdown caption + thin timer bar
    runs = [R("两分钟内有效", "noto", 17, C("#D3D1C9")),
            DOT(fade(C("sync"), 0.55), r=1.4, gap=5, dy=-5.4),
            R("120s", "mono", 14, C("sync"), track=0.06)]
    draw_runs(cv.d, 240, 228, runs, align="center")
    bar_x0, bar_x1, bar_y = 186, 294, 238
    draw_rounded(cv.d, bar_x0, bar_y, bar_x1, bar_y + 4, 2, fill=C("track"))
    fill_w = (bar_x1 - bar_x0) * 0.985
    draw_rounded(cv.d, bar_x0, bar_y, bar_x0 + fill_w, bar_y + 4, 2, fill=C("sync"))

    # gap: unpaired status + instruction
    runs = [R("未配对", "noto", 20, C("sync"), "Medium"),
            DOT(fade(C("sync"), 0.5), r=1.5, gap=6, dy=-6),
            R("打开", "noto", 19, C("bone")), GAP(5),
            R("Token Dial Bridge", "mono", 16, C("bone"), track=0.02)]
    draw_runs(cv.d, 240, 364, runs, align="center")

    # footer hint
    runs = [R("轻点重新生成", "noto", 15, C("#A9ACB2")),
            DOT(fade("#7C828C", 0.95), r=1.3, gap=5, dy=-4.8),
            R("TAP TO REGENERATE", "mono", 12.5, C("#6F757E"), track=0.1)]
    draw_runs(cv.d, 240, 398, runs, align="center")
    _fit("13_unpaired_code", wc, 202)


# --------------------------------------------------------------------------
# registry / build
# --------------------------------------------------------------------------
MAIN_SCREENS = [
    ("01_main_normal_zh.png", main_normal, "main"),
    ("02_main_pace_pacewarn_zh.png", main_pace, "main"),
    ("03_main_80_zh.png", main_80, "main"),
    ("04_main_95_zh.png", main_95, "main"),
    ("05_main_over_zh.png", main_over, "main"),
    ("06_main_offline_zh.png", main_offline, "main"),
    ("07_main_demo_en.png", main_demo, "main"),
    ("13_main_unpaired_zh.png", main_unpaired, "main"),
]

# --------------------------------------------------------------------------
# DETAIL / SECONDARY SCREENS
# --------------------------------------------------------------------------
def detail_title(cv, runs, tag=None, baseline=97):
    draw_runs(cv.d, 56, baseline, runs)


def title_sep():
    return [GAP(9), R("//", "mono", 18, C("ash"), track=0.04), GAP(9)]


def card(cv, x0, y0, x1, y1, fill="carbon", outline="#2A2E35", radius=4.0,
         width=1.0):
    draw_rounded(cv.d, x0, y0, x1, y1, radius, fill=fill, outline=outline,
                 width=width)


def seg_bar(cv, x, y, w, h, nseg, filled, fill="bone", gap=2.0, radius=1.6,
            filled_color=None):
    sw = (w - (nseg - 1) * gap) / nseg
    for i in range(nseg):
        sx = x + i * (sw + gap)
        draw_rounded(cv.d, sx, y, sx + sw, y + h, radius, fill=C("track"))
        if i < filled:
            draw_rounded(cv.d, sx, y, sx + sw, y + h, radius,
                         fill=C(filled_color or fill))


TAB_NAMES = ("PULSE", "LEDGER", "LOG")


def tabs(cv, active="PULSE", top=378, names=TAB_NAMES):
    """v0.2 three-tab bar: PULSE / LEDGER / LOG across the full content width."""
    d = cv.d
    x0, x1, h = 56, 424, 38
    n = len(names)
    slot = (x1 - x0) / n
    draw_rounded(d, x0, top, x1, top + h, 4, fill=C("carbon"),
                 outline=C("track"), width=1.0)
    for i in range(1, n):
        tx = x0 + slot * i
        d.line([(tx * S, (top + 6) * S), (tx * S, (top + h - 6) * S)],
               fill=C("track"), width=max(1, int(round(1.0 * S))))
    baseline = top + h / 2 + 5.2
    for i, name in enumerate(names):
        sx0 = x0 + slot * i
        sx1 = sx0 + slot
        cx = (sx0 + sx1) / 2
        is_act = name == active
        if is_act:
            draw_rounded(d, sx0 + 3, top + 3, sx1 - 3, top + h - 3, 3.2,
                         fill=C("panel"))
            draw_rounded(d, cx - 24, top + h - 6.5, cx + 24, top + h - 4.5,
                         1.0, fill=C("signal"))
            runs = [DOT(C("signal"), r=1.5, gap=5, dy=-4.9),
                    R(name, "mono", 13, C("bone"), track=0.12)]
        else:
            runs = [R(name, "mono", 13, C("ash"), track=0.12)]
        draw_runs(d, cx, baseline, runs, align="center")


def source_pill(cv, top=344, h=24):
    d = cv.d
    runs = [DOT(C("sync"), r=2.5, gap=1.5, dy=-4.4), GAP(3),
            R("SOURCE", "mono", 12, C("ash"), track=0.12), GAP(6),
            R("OFFICIAL", "mono", 12, C("bone"), track=0.08),
            DOT(C("#727880"), r=1.2, gap=4.5, dy=-4.2),
            R("OBS", "mono", 12, C("ash"), track=0.1), GAP(5),
            R("20:25:52", "mono", 12, C("bone"), track=0.02)]
    w = runs_width(runs) + 2 * 14
    draw_rounded(d, 240 - w / 2, top, 240 + w / 2, top + h, h / 2,
                 fill=C("carbon"), outline=C("track"), width=1.0)
    draw_runs(d, 240, top + h / 2 + 4.4, runs, align="center")


def sparkline(cv, x0, y0, w, h, values, color="bone", end_color="signal"):
    d = cv.d
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    pts = []
    n = len(values)
    for i, v in enumerate(values):
        px = x0 + w * i / (n - 1)
        py = y0 + h - (v - lo) / span * h
        pts.append((px, py))
    fg = C(color)
    d.line([P(p) for p in pts], fill=fg, width=max(1, int(round(1.8 * S))),
           joint="curve")
    draw_circle(d, pts[-1][0], pts[-1][1], 2.6, C(end_color))


def detail_pulse(cv):
    d = cv.d
    top_bar(cv, right="live")
    runs = [R("PULSE", "rajb", 36, C("bone"))] + title_sep() + \
           [R("CLAUDE CODE", "rajb", 36, C("bone"))]
    detail_title(cv, runs)

    # ---------------- 5H card ----------------
    card(cv, 56, 110, 424, 242)
    draw_runs(d, 70, 144, [R("5H", "rajb", 24, C("bone")), GAP(7),
                           R("WINDOW", "mono", 12.5, C("ash"), track=0.14)])
    draw_runs(d, 410, 144, [R("LEFT", "mono", 12.5, C("ash"), track=0.14),
                            GAP(8), R("64%", "rajb", 28, C("bone"))],
              align="right")
    draw_runs(d, 70, 165, [R("RESET", "mono", 14, C("ash"), track=0.1),
                           GAP(8), R("02:14:08", "mono", 14, C("bone"), track=0.02),
                           GAP(6), R("→", "mono", 14, C("ash")), GAP(6),
                           R("22:40", "mono", 14, C("bone"), track=0.02)])
    seg_bar(cv, 70, 176, 340, 12, 20, 13)
    draw_runs(d, 70, 226, [R("BURN", "mono", 12.5, C("ash"), track=0.12), GAP(6),
                           R("14.2k/m", "mono", 14, C("bone"), track=0.02),
                           DOT(C("#727880"), r=1.3, gap=5, dy=-5.0),
                           R("ETA", "mono", 12.5, C("ash"), track=0.12), GAP(6),
                           R("≈ 23m", "rajb", 24, C("bone"))])
    sparkline(cv, 324, 207, 84, 20,
              [3.2, 3.6, 3.1, 4.0, 4.4, 4.1, 4.8, 4.6, 5.2, 4.9, 5.5, 5.3],
              color="bone", end_color="signal")

    # ---------------- WK card ----------------
    card(cv, 56, 250, 424, 336)
    draw_runs(d, 70, 280, [R("WK", "rajb", 24, C("bone")), GAP(7),
                           R("WEEKLY", "mono", 12.5, C("ash"), track=0.14)])
    draw_runs(d, 410, 280, [R("LEFT", "mono", 12.5, C("ash"), track=0.14),
                            GAP(8), R("41%", "rajb", 28, C("bone"))],
              align="right")
    draw_runs(d, 70, 300, [R("RESET", "mono", 14, C("ash"), track=0.1),
                           GAP(8), R("3d04h", "mono", 14, C("bone"), track=0.02),
                           GAP(6), R("→", "mono", 14, C("ash")), GAP(6),
                           R("MON 00:00", "mono", 14, C("bone"), track=0.02)])
    seg_bar(cv, 70, 309, 340, 10, 20, 8)

    source_pill(cv, top=344, h=24)
    tabs(cv, active="PULSE", top=378)


def ledger_row(cv, top, window, tokens, cost, age="<1m"):
    d = cv.d
    card(cv, 56, top, 424, top + 52)
    # row 1: window label + source + obs
    draw_runs(d, 68, top + 19,
              [R(window, "mono", 12.5, C("ash"), track=0.14)])
    runs = [DOT(C("sync"), r=2.4, gap=1.5, dy=-4.4), GAP(2),
            R("OFFICIAL", "mono", 12, BL(C("void"), C("sync"), 0.82),
              track=0.08),
            DOT(C("#666C75"), r=1.2, gap=4.5, dy=-4.2),
            R("OBS", "mono", 12, C("ash"), track=0.1), GAP(5),
            R("20:25:52", "mono", 12, C("#C9C7BF"), track=0.02)]
    draw_runs(d, 412, top + 19, runs, align="right")
    # row 2: tokens + est cost, age
    draw_runs(d, 68, top + 39,
              [R(tokens, "rajs", 23, C("bone")), GAP(5),
               R("tokens", "mono", 11.5, C("ash"), track=0.06),
               DOT(C("#727880"), r=1.2, gap=5, dy=-4.8),
               R("EST.", "mono", 11.5, C("ash"), track=0.1), GAP(5),
               R(cost, "mono", 13, C("caution"), track=0.02)])
    draw_runs(d, 412, top + 39,
              [R("AGE", "mono", 11.5, C("ash"), track=0.14), GAP(6),
               R(age, "mono", 12.5, C("#C9C7BF"), track=0.02)], align="right")


def detail_ledger(cv):
    d = cv.d
    top_bar(cv, right="live")
    runs = [R("LEDGER", "rajb", 36, C("bone"))] + title_sep() + \
           [R("估算用量", "noto", 23, C("bone"), "Bold")]
    detail_title(cv, runs)

    # main totals card
    card(cv, 56, 110, 424, 252)
    draw_runs(d, 72, 137, [R("TOKENS", "mono", 12.5, C("ash"), track=0.14),
                           DOT(C("#727880"), r=1.2, gap=5, dy=-4.8),
                           R("5H + WK", "mono", 12.5, C("#6F757E"), track=0.08)])
    draw_runs(d, 408, 137, [R("EST. COST", "mono", 12.5, C("ash"), track=0.14)],
              align="right")
    draw_runs(d, 72, 195, [R("612k", "rajb", 68, C("bone"))])
    draw_runs(d, 408, 195, [R("$1.86", "rajb", 50, C("caution"))], align="right")
    draw_runs(d, 72, 227, [R("local log estimate", "mono", 11.5, C("ash"),
                             track=0.04)])
    # 非账单 tag + not a bill
    tag_runs = [R("非账单", "noto", 13, C("caution"), "Medium")]
    tw = runs_width(tag_runs) + 2 * 9
    tx0, tx1 = 408 - tw, 408
    draw_rounded(d, tx0, 214, tx1, 238, 4, fill=BL(C("carbon"), C("caution"), 0.10),
                 outline=BL(C("carbon"), C("caution"), 0.55), width=1.0)
    draw_runs(d, (tx0 + tx1) / 2, 231, tag_runs, align="center")
    draw_runs(d, tx0 - 10, 227, [R("not a bill", "mono", 11.5, C("ash"),
                                   track=0.04)], align="right")

    ledger_row(cv, 258, "5H WINDOW", "148k", "$0.44")
    ledger_row(cv, 316, "WK WINDOW", "464k", "$1.42")
    tabs(cv, active="LEDGER", top=378)


def tile_base(cv, x0, y0, x1, y1):
    draw_rounded(cv.d, x0, y0, x1, y1, 4, fill=C("carbon"),
                 outline=C("#2A2E35"), width=1.0)


def detail_deck(cv):
    d = cv.d
    top_bar(cv, right="live")
    runs = [R("COMMAND DECK", "rajb", 36, C("bone"))] + title_sep() + \
           [R("设置", "noto", 23, C("bone"), "Bold")]
    detail_title(cv, runs)

    # brightness card
    card(cv, 56, 108, 424, 172)
    draw_runs(d, 72, 128, [R("BRIGHTNESS", "mono", 12, C("ash"), track=0.14),
                           DOT(C("#727880"), r=1.2, gap=5, dy=-4.6),
                           R("亮度", "noto", 13.5, C("ash"))])
    draw_runs(d, 408, 131, [R("60%", "rajb", 26, C("bone"))], align="right")
    # slider
    sx0, sx1, sy = 72, 408, 149
    draw_rounded(d, sx0, sy - 2, sx1, sy + 2, 2, fill=C("track"))
    kx = sx0 + (sx1 - sx0) * 0.60
    draw_rounded(d, sx0, sy - 2, kx, sy + 2, 2, fill=C("bone"))
    for i in range(11):
        tx = sx0 + (sx1 - sx0) * i / 10.0
        hh = 3.2 if i % 5 == 0 else 2.0
        col = C("#4A505A") if i % 5 == 0 else C("#343A42")
        d.line([(tx * S, 155 * S), (tx * S, (155 + hh) * S)], fill=col,
               width=max(1, int(round(1.1 * S))))
    draw_circle(d, kx, sy, 8.5, C("bone"))
    draw_circle(d, kx, sy, 3.1, C("void"))

    # ---------------- 2x2 tiles ----------------
    # LANGUAGE
    tile_base(cv, 56, 180, 236, 250)
    draw_runs(d, 68, 201, [R("LANGUAGE", "mono", 11.5, C("ash"), track=0.13),
                           DOT(C("#727880"), r=1.2, gap=4.5, dy=-4.4),
                           R("语言", "noto", 12.5, C("ash"))])
    draw_rounded(d, 68, 214, 228, 242, 5, fill=C("#0F1215"),
                 outline=C("#2A2E35"), width=1.0)
    draw_rounded(d, 71, 217, 150, 239, 4, fill=C("bone"))
    draw_runs(d, 110.5, 233.5, [R("中文", "noto", 14.5, C("void"), "Medium")],
              align="center")
    draw_runs(d, 189.5, 233.0, [R("EN", "mono", 13, C("ash"), track=0.12)],
              align="center")

    # SOUND (OFF)
    tile_base(cv, 244, 180, 424, 250)
    draw_runs(d, 256, 201, [R("SOUND", "mono", 11.5, C("ash"), track=0.13),
                            DOT(C("#727880"), r=1.2, gap=4.5, dy=-4.4),
                            R("提示音", "noto", 12.5, C("ash"))])
    draw_runs(d, 256, 234, [R("OFF", "mono", 15, C("#989CA4"), track=0.12)])
    draw_rounded(d, 370, 217, 412, 239, 11, fill=C("#2F343B"))
    draw_circle(d, 381, 228, 8, C("ash"))

    # HAPTICS (ON)
    tile_base(cv, 56, 258, 236, 328)
    draw_runs(d, 68, 279, [R("HAPTICS", "mono", 11.5, C("ash"), track=0.13),
                           DOT(C("#727880"), r=1.2, gap=4.5, dy=-4.4),
                           R("触觉", "noto", 12.5, C("ash"))])
    draw_runs(d, 68, 312, [R("ON", "mono", 15, C("signal"), track=0.12)])
    draw_rounded(d, 182, 295, 224, 317, 11, fill=C("signal"))
    draw_circle(d, 213, 306, 8, C("#0C0F08"))

    # QUIET HOURS (22:00–08:00)
    tile_base(cv, 244, 258, 424, 328)
    draw_runs(d, 256, 279, [R("QUIET HOURS", "mono", 11.5, C("ash"), track=0.1),
                            DOT(C("#727880"), r=1.2, gap=4.5, dy=-4.4),
                            R("免打扰", "noto", 12.5, C("ash"))])
    draw_runs(d, 256, 301, [R("22:00–08:00", "mono", 16, C("bone"), track=0.02)])
    qx0, qx1, qy = 256, 412, 309
    draw_rounded(d, qx0, qy, qx1, qy + 5, 2.5, fill=C("#2A2E35"))
    wq = qx1 - qx0
    draw_rounded(d, qx0, qy, qx0 + wq * (8 / 24.0), qy + 5, 2.5, fill=C("sync"))
    draw_rounded(d, qx0 + wq * (22 / 24.0), qy, qx1, qy + 5, 2.5, fill=C("sync"))
    for hh in (6, 12, 18):
        tx = qx0 + wq * hh / 24.0
        d.line([(tx * S, (qy + 8) * S), (tx * S, (qy + 11) * S)],
               fill=C("#4A505A"), width=max(1, int(round(1.0 * S))))

    # ---------------- action buttons ----------------
    bw = (368 - 2 * 8) / 3.0
    specs = [
        ("DEMO", "sample data", C("sync"), BL(C("void"), C("sync"), 0.42),
         BL(C("void"), C("sync"), 0.07)),
        ("PAIR", "482 197", C("bone"), C("#2A2E35"), C("carbon")),
        ("ABOUT", "v0.2.0", C("#C9C7BF"), C("#2A2E35"), C("carbon")),
    ]
    for i, (label, sub, main_c, border_c, fill_c) in enumerate(specs):
        x0 = 56 + i * (bw + 8)
        x1 = x0 + bw
        draw_rounded(d, x0, 338, x1, 396, 4, fill=fill_c, outline=border_c,
                     width=1.1)
        cx = (x0 + x1) / 2
        draw_runs(d, cx, 366, [R(label, "mono", 15, main_c, track=0.16)],
                  align="center")
        draw_runs(d, cx, 382, [R(sub, "mono", 10.5, C("#7F8894"), track=0.08)],
                  align="center")

    # footer hint
    draw_runs(d, 240, 413,
              [R("↓", "mono", 12, C("#6F757E")), GAP(6),
               R("SWIPE DOWN", "mono", 11, C("#7C828C"), track=0.16),
               DOT(C("#5E646D"), r=1.2, gap=5, dy=-4.2),
               R("CLOSE", "mono", 11, C("#7C828C"), track=0.16)],
              align="center")


def refresh_icon(d, cx, cy, r, color, width=1.7):
    draw_arc_stroke(d, cx, cy, r, width, 35, 325, C(color), cap_start=True)
    ang = 325.0
    p = polar(cx, cy, r, ang)
    rad = math.radians(ang)
    tang = (-math.sin(rad), math.cos(rad))
    nrm = (math.cos(rad), math.sin(rad))
    tip = (p[0] + tang[0] * 6.8, p[1] + tang[1] * 6.8)
    b1 = (p[0] - tang[0] * 0.5 + nrm[0] * 4.4, p[1] - tang[1] * 0.5 + nrm[1] * 4.4)
    b2 = (p[0] - tang[0] * 0.5 - nrm[0] * 4.4, p[1] - tang[1] * 0.5 - nrm[1] * 4.4)
    d.polygon([P(tip), P(b1), P(b2)], fill=C(color))


def detail_pairing(cv):
    d = cv.d
    top_bar(cv, right="pairing")
    runs = [R("PAIR DEVICE", "rajb", 36, C("bone"))] + title_sep() + \
           [R("配对", "noto", 23, C("bone"), "Bold")]
    detail_title(cv, runs)

    # code card
    draw_rounded(d, 56, 108, 424, 292, 4, fill=C("carbon"),
                 outline=C("#2A2E35"), width=1.0)
    # cyan corner brackets
    bc = BL(C("carbon"), C("sync"), 0.85)
    for (cx, cy, sx, sy) in ((64, 116, 1, 1), (416, 116, -1, 1),
                             (64, 284, 1, -1), (416, 284, -1, -1)):
        d.line([P((cx, cy + 10 * sy)), P((cx, cy)), P((cx + 10 * sx, cy))],
               fill=bc, width=max(1, int(round(1.7 * S))), joint="curve")
    draw_runs(d, 240, 137,
              [R("PAIRING CODE", "mono", 12.5, C("ash"), track=0.24),
               DOT(C("#727880"), r=1.3, gap=5, dy=-5.0),
               R("配对码", "noto", 13.5, C("ash"), "Medium")],
              align="center")
    code = "482 197"
    _audit_text("rajb", code, "pairing")
    f_code = F("rajb", 92)
    d.text((240 * S, 222 * S), code, font=f_code, fill=C("bone"), anchor="ms")
    draw_runs(d, 80, 258,
              [R("两分钟内有效", "noto", 16, C("#D6D3CB"), "Medium")])
    draw_runs(d, 400, 258,
              [R("01:58", "mono", 16, C("sync"), track=0.06)], align="right")
    draw_rounded(d, 80, 268, 400, 272, 2, fill=C("track"))
    draw_rounded(d, 80, 268, 80 + 320 * 0.985, 272, 2, fill=C("sync"))

    # instructions
    draw_runs(d, 56, 322,
              [R("01", "mono", 12, C("sync"), track=0.12), GAP(10),
               R("打开主机上的", "noto", 17, C("#D5D2CA")), GAP(5),
               R("Token Dial Bridge", "mono", 15, C("bone"), track=0.02)])
    draw_runs(d, 56, 347,
              [R("02", "mono", 12, C("sync"), track=0.12), GAP(10),
               R("输入", "noto", 16, C("#9EA2A9")), GAP(4),
               R("6", "mono", 15, C("#9EA2A9")), GAP(4),
               R("位配对码", "noto", 16, C("#9EA2A9")),
               DOT(C("#666C75"), r=1.3, gap=5.5, dy=-5.0),
               R("凭证留在主机", "noto", 16, C("#C9C7BF"))])

    # buttons
    btn_top, btn_bot = 360, 416
    # primary: regenerate
    draw_rounded(d, 56, btn_top, 234, btn_bot, 4,
                 fill=BL(C("void"), C("sync"), 0.08),
                 outline=BL(C("void"), C("sync"), 0.7), width=1.2)
    label_runs = [R("重新生成", "noto", 20, C("bone"), "Medium")]
    lw = runs_width(label_runs)
    icon_d = 18
    gap_il = 9
    total = icon_d + gap_il + lw
    x_start = 56 + (178 - total) / 2
    refresh_icon(d, x_start + icon_d / 2, 388, 6.6, C("sync"), 1.7)
    draw_runs(d, x_start + icon_d + gap_il, 396, label_runs)
    # secondary: back
    draw_rounded(d, 246, btn_top, 424, btn_bot, 4, fill=C("carbon"),
                 outline=C("#2A2E35"), width=1.1)
    draw_runs(d, 335, 395.5,
              [R("←", "mono", 16, C("ash")), GAP(8),
               R("返回", "noto", 19, C("#D0CEC6"), "Medium"), GAP(8),
               R("BACK", "mono", 11.5, C("ash"), track=0.14)],
              align="center")


# --------------------------------------------------------------------------
# v0.2 screens: AOD, SLEEP + DND, RUNWAY LOG, HUB, settings subpages
# --------------------------------------------------------------------------
def toggle_switch(cv, x1, cy, on, bg="carbon", dim=False):
    """Spec switch 56x28 R2: ON = bone track + void square knob (right);
    OFF = track + 1px ash edge + ash square knob (left). Dimmed = disabled."""
    d = cv.d
    x0, top = x1 - 56.0, cy - 14.0
    if on:
        track = BL(bg, "bone", 0.34) if dim else C("bone")
        draw_rounded(d, x0, top, x1, top + 28, 2.0, fill=track)
        knob = BL(bg, "void", 1.0)
        draw_rounded(d, x1 - 26, top + 2, x1 - 2, top + 26, 1.6, fill=knob)
    else:
        fill = BL(bg, "#262A30", 0.55) if dim else C("track")
        edge = BL(bg, "ash", 0.32) if dim else C("ash")
        draw_rounded(d, x0, top, x1, top + 28, 2.0, fill=fill, outline=edge,
                     width=1.0)
        knob = BL(bg, "ash", 0.36) if dim else C("ash")
        draw_rounded(d, x0 + 2, top + 2, x0 + 26, top + 26, 1.6, fill=knob)


def segmented(cv, x0, x1, top, h, options, sel, bg="carbon", dim=False):
    """Segmented control (hard 2px-ish radii). options: (label, key, size, track)."""
    d = cv.d
    fill_c = C("#101316") if not dim else BL(bg, "#101316", 0.7)
    edge = C("#2A2E35") if not dim else BL(bg, "track", 0.55)
    draw_rounded(d, x0, top, x1, top + h, 3.0, fill=fill_c, outline=edge, width=1.0)
    n = len(options)
    slot = (x1 - x0 - 6.0) / n
    base = top + h / 2.0 + 4.7
    for i, (label, key, size, track) in enumerate(options):
        sx0 = x0 + 3.0 + i * slot
        sx1 = sx0 + slot
        if i == sel:
            sel_fill = C("bone") if not dim else BL(bg, "bone", 0.18)
            txt = C("void") if not dim else BL(bg, "bone", 0.58)
            draw_rounded(d, sx0, top + 3, sx1, top + h - 3, 2.0, fill=sel_fill)
        else:
            txt = C("ash") if not dim else BL(bg, "ash", 0.45)
        draw_runs(d, (sx0 + sx1) / 2.0, base,
                  [R(label, key, size, txt, track=track)], align="center")


def fader(cv, x0, x1, cy, pct, pct_min=0.0, pct_max=100.0, nticks=11,
          dim=False, bg="carbon"):
    """Hard fader: 4px track, filled bone, 16x22 R2 cap with dark slot, ticks."""
    d = cv.d
    tr = C("track") if not dim else BL(bg, "#262A30", 0.6)
    fl = C("bone") if not dim else BL(bg, "bone", 0.36)
    cap = C("bone") if not dim else BL(bg, "bone", 0.42)
    slotc = C("void") if not dim else BL(bg, "void", 1.0)
    frac = max(0.0, min(1.0, (pct - pct_min) / (pct_max - pct_min)))
    kx = x0 + (x1 - x0) * frac
    draw_rounded(d, x0, cy - 2.0, x1, cy + 2.0, 2.0, fill=tr)
    if kx > x0 + 0.5:
        draw_rounded(d, x0, cy - 2.0, kx, cy + 2.0, 2.0, fill=fl)
    draw_rounded(d, kx - 8.0, cy - 11.0, kx + 8.0, cy + 11.0, 2.0, fill=cap)
    draw_rounded(d, kx - 1.3, cy - 5.0, kx + 1.3, cy + 5.0, 1.0, fill=slotc)
    for i in range(nticks):
        t = i / float(nticks - 1)
        tx = x0 + (x1 - x0) * t
        major = (i == 0 or i == nticks - 1 or i == (nticks - 1) // 2)
        hh = 4.2 if major else 2.4
        col = (C("#4A505A") if major else C("#343A42")) if not dim else \
              (BL(bg, "#4A505A", 0.5) if major else BL(bg, "#343A42", 0.5))
        d.line([(tx * S, (cy + 14.0) * S), (tx * S, (cy + 14.0 + hh) * S)],
               fill=col, width=max(1, int(round(1.1 * S))))
    return kx


def toggle_row(cv, top, h, en, zh, on, note, tag="row", dim=False,
               on_col="bone"):
    """54px-high toggle row card: mono EN + dot + Noto ZH, note, state, switch."""
    d = cv.d
    bg = C("carbon")
    card(cv, 56, top, 424, top + h, fill="carbon", outline="#2A2E35", radius=4.0,
         width=1.0)
    c_en = C("ash")
    c_zh = C("bone")
    c_note = C("#9A9FA8")
    if dim:
        c_en = BL(bg, "ash", 0.45)
        c_zh = BL(bg, "bone", 0.45)
        c_note = BL(bg, "#9A9FA8", 0.45)
    dot_c = BL(bg, "#727880", 0.45) if dim else C("#727880")
    title_runs = [R(en, "mono", 11.5, c_en, track=0.13),
                  DOT(dot_c, r=1.2, gap=4.8, dy=-4.4),
                  R(zh, "noto", 18, c_zh)]
    tw = draw_runs(d, 72, top + 22, title_runs)
    nw = draw_runs(d, 72, top + 41, [R(note, "noto", 12.5, c_note)])
    state = "ON" if on else "OFF"
    if dim:
        c_state = BL(bg, "ash", 0.45)
    elif on:
        c_state = C(on_col)
    else:
        c_state = C("#A9ACB2")
    draw_runs(d, 340, top + 31.5, [R(state, "mono", 13.5, c_state, track=0.1)],
              align="right")
    toggle_switch(cv, 408, top + h / 2.0, on, bg="carbon", dim=dim)
    _chk_max(f"{tag}_{en.split()[0].lower()}_title_w", tw, 256.0)
    _chk_max(f"{tag}_{en.split()[0].lower()}_note_w", nw, 256.0)
    return tw, nw


def footer_back(cv, tag, baseline=418.5):
    runs = [R("‹", "mono", 15, C("ash")), GAP(6),
            R("返回", "noto", 14.5, C("#D5D2CA"), "Medium"), GAP(9),
            R("/", "mono", 11, C("#5E646D")), GAP(9),
            R("SWIPE", "mono", 10.5, C("ash"), track=0.16)]
    w = draw_runs(cv.d, 240, baseline, runs, align="center")
    _chk_max(f"{tag}_footer_w", w, 368.0)
    _chk_max(f"{tag}_footer_bottom", baseline + 3.2, 424.0)
    return w


def chevron_right(d, cx, cy, color="#8A8F98", w=4.6, h=9.0, lw=1.7):
    half = h / 2.0
    d.line([P((cx - w / 2.0, cy - half)), P((cx + w / 2.0, cy)),
            P((cx - w / 2.0, cy + half))],
           fill=C(color), width=max(1, int(round(lw * S))), joint="curve")


# ---------------- 16 · AOD dim ----------------
def screen_aod(cv):
    """AOD low-power state: black 480x480, thin 8px ring R84 at screen center,
    300 deg open, low-brightness bone/ash, tiny 5H + 64%, 4 faint dots.
    No ETA / weekly strip / ticks; low luminance vs main screen."""
    d = cv.d
    cx, cy, r, w = 240.0, 240.0, 84.0, 8.0
    a0 = 120.0
    # very dim track ring
    draw_arc_stroke(d, cx, cy, r, w, a0, a0 + 300.0, C("#14171B"))
    # active arc = remaining 64% -> 192 deg, low-brightness bone
    sweep = 64.0 / 100.0 * 300.0
    end = a0 + sweep
    arc_col = BL(C("void"), C("bone"), 0.58)
    draw_arc_stroke(d, cx, cy, r, w, a0, end, arc_col, cap_end=True)
    # tiny dim signal cap (5px diameter only; no large signal area)
    p = polar(cx, cy, r, end)
    draw_circle(d, p[0], p[1], 2.6, BL(C("void"), C("signal"), 0.58))
    # four very faint registration dots (no outer ticks)
    for ang in (0, 90, 180, 270):
        px, py = polar(cx, cy, 104.0, ang)
        draw_circle(d, px, py, 1.5, C("#23272E"))
    # minimal inner readout: tiny 5H above small 64%
    c_dim = BL(C("void"), C("bone"), 0.62)
    c_dim2 = BL(C("void"), C("ash"), 0.86)
    w1 = draw_runs(d, cx, 222.0, [R("5H", "mono", 13.5, c_dim2, track=0.16)],
                   align="center")
    w2 = draw_runs(d, cx, 267.0,
                   [R("64", "rajs", 36, c_dim), GAP(1),
                    R("%", "rajs", 19, c_dim)], align="center")
    _chk_max("16_aod_ring_outer_r", r + w / 2.0, 168.0)
    _chk_max("16_aod_dots_r", 104.0 + 1.5, 168.0)
    _chk_max("16_aod_pct_w", w2, 2 * math.sqrt(80.0**2 - 27.0**2))
    _chk_max("16_aod_5h_w", w1, 2 * math.sqrt(80.0**2 - 27.0**2))


# ---------------- 17 · SLEEP + DND (pure black) ----------------
def screen_sleep(cv):
    """Sleep + DND: display fully off (expected pure-black 480x480, no AOD).
    Intentionally draws nothing; verified by pixel check in main()."""
    return None


def render_sleep_studio(black_img):
    """17b · studio study sheet for the pure-black SLEEP + DND state (480x480).
    Black screen device on a faint studio grid, LED off, labels outside screen."""
    Q = 4
    SW = SH = 480
    ws = SW * Q
    bg = C("#0C0E10")
    img = Image.new("RGBA", (ws, ws), bg + (255,))
    d = ImageDraw.Draw(img)
    for x in range(0, SW + 1, 40):
        major = x % 200 == 0
        d.line([(x * Q, 0), (x * Q, ws)], fill=C("#1A1E23") if major else C("#13161A"),
               width=Q if major else 1)
    for y in range(0, SW + 1, 40):
        major = y % 200 == 0
        d.line([(0, y * Q), (ws, y * Q)], fill=C("#1A1E23") if major else C("#13161A"),
               width=Q if major else 1)
    sc = Q
    # micro header
    draw_runs(d, 40, 48,
              [DOT(C("signal"), r=2.6, gap=1.4, dy=-4.2), GAP(7),
               R("STUDIO STUDY // 17b", "mono", 11.5, C("#9A9FA8"), track=0.16)],
              scale=sc)
    draw_runs(d, 440, 48,
              [R("TOKEN DIAL · v0.2.0", "mono", 11, C("#6F757E"), track=0.12)],
              align="right", scale=sc)

    # device: 252x252 black screen, R32, soft shadow, hairline outline
    dev = 252
    dx, dy = (SW - dev) // 2, 62
    padp = 46
    patch = Image.new("RGBA", ((dev + padp * 2) * Q, (dev + padp * 2) * Q), (0, 0, 0, 0))
    pd = ImageDraw.Draw(patch)
    pd.rounded_rectangle([padp * Q, (padp + 9) * Q, (padp + dev) * Q,
                          (padp + dev + 9) * Q], radius=32 * Q, fill=(0, 0, 0, 200))
    patch = patch.filter(ImageFilter.GaussianBlur(13 * Q))
    img.alpha_composite(patch, ((dx - padp) * Q, (dy - padp) * Q))
    d = ImageDraw.Draw(img)
    # pure black screen (sample the actual 17 PNG, downsample 480 -> 252)
    scr = black_img.convert("RGB").resize((dev * Q, dev * Q), Image.Resampling.LANCZOS) \
        .convert("RGBA")
    m4 = Image.new("L", (dev * 4, dev * 4), 0)
    ImageDraw.Draw(m4).rounded_rectangle([0, 0, dev * 4 - 1, dev * 4 - 1],
                                         radius=32 * 4, fill=255)
    mask = m4.resize((dev * Q, dev * Q), Image.Resampling.LANCZOS)
    scr.putalpha(mask)
    img.alpha_composite(scr, (dx * Q, dy * Q))
    d = ImageDraw.Draw(img)
    draw_rounded(d, dx, dy, dx + dev, dy + dev, 32, outline=C("#353C45"),
                 width=1.4, scale=sc)
    # tiny LED bead (off) near device lower-right corner, outside the screen
    lx, ly = dx + dev + 14, dy + dev - 16
    draw_circle(d, lx, ly, 3.2, C("#15181C"))
    d.ellipse([(lx - 3.2) * S, (ly - 3.2) * S, (lx + 3.2) * S, (ly + 3.2) * S],
              outline=C("#2F353D"), width=max(1, int(round(1.1 * S))))
    draw_runs(d, lx, ly - 8, [R("LED", "mono", 7.5, C("#6F757E"), track=0.12)],
              align="center", scale=sc)

    # status chips row
    chips = [("SCREEN · OFF", "bone"), ("AOD · NONE", "ash"), ("LED · OFF", "ash")]
    widths = [runs_width([R(t, "mono", 9.5, C(c), track=0.1)], sc) + 2 * 9.0
              for t, c in chips]
    gap = 7.0
    total = sum(widths) + gap * (len(chips) - 1)
    x = (SW - total) / 2.0
    cy0, ch = 332.0, 24.0
    for (t, c), w in zip(chips, widths):
        col = C(c)
        draw_rounded(d, x, cy0, x + w, cy0 + ch, ch / 2.0, fill=C("carbon"),
                     outline=BL(C("#0C0E10"), col, 0.45), width=1.0, scale=sc)
        draw_runs(d, x + w / 2.0, cy0 + ch / 2.0 + 3.4,
                  [R(t, "mono", 9.5, col if c == "bone" else C("#B9BBC0"),
                     track=0.1)], align="center", scale=sc)
        x += w + gap

    # annotations (outside the device screen)
    w1 = draw_runs(d, 240, 402, [R("SLEEP + DND", "rajb", 46, C("bone"))],
                   align="center", scale=sc)
    w2 = draw_runs(d, 240, 427, [R("DISPLAY OFF", "mono", 14, C("#C9C7BF"),
                                     track=0.22)], align="center", scale=sc)
    w3 = draw_runs(d, 240, 453,
                   [R("屏幕熄灭 · 无 AOD · 免打扰与静音生效", "noto", 13.5,
                      C("#9A9FA8"), "Medium")], align="center", scale=sc)
    _chk_max("17b_studio_title_w", w1, 412.0)
    _chk_max("17b_studio_caption_w", w3, 412.0)
    return img.convert("RGB").resize((SW, SH), Image.Resampling.LANCZOS)


# ---------------- 18 · RUNWAY LOG 30D ----------------
def detail_runway_log(cv):
    d = cv.d
    top_bar(cv, right="live")
    runs = [R("RUNWAY LOG", "rajb", 36, C("bone"))] + title_sep() + \
           [R("30D", "rajb", 36, C("bone"))]
    tw = draw_runs(d, 56, 97, runs)
    _chk_max("18_title_w", tw, 368.0)

    # chart card
    card(cv, 56, 108, 424, 316)
    draw_runs(d, 72, 132,
              [R("DAILY PEAK", "mono", 11.5, C("ash"), track=0.14),
               DOT(C("#727880"), r=1.2, gap=5, dy=-4.6),
               R("USED %", "mono", 11.5, C("#6F757E"), track=0.1)])
    draw_runs(d, 408, 132,
              [R("7 SAMPLES", "mono", 11.5, C("ash"), track=0.14)], align="right")

    vals = [42, 58, 71, 92, 64, 38, 64]
    labels_x = ["D-6", "D-5", "D-4", "D-3", "D-2", "D-1", "NOW"]
    xs = [118.0, 160.0, 202.0, 244.0, 286.0, 328.0, 370.0]
    axis_y, top_y, bar_w = 260.0, 166.0, 24.0

    # axis labels (left) + thin baseline + very faint 50/100 dotted guides
    for val, yy in ((100, 166), (50, 213), (0, 260)):
        draw_runs(d, 90, yy + 3.5,
                  [R(str(val), "mono", 9.5, C("#6F757E"), track=0.02)],
                  align="right")
    draw_hline(cv, 96, 396, axis_y, "#30363E", 1.0)
    for yy in (166.0, 213.0):
        xg = 96.0
        while xg < 395.0:
            draw_hline(cv, xg, min(xg + 3.0, 396.0), yy, "#1F2329", 1.0)
            xg += 9.0

    min_top = axis_y
    for v, x, lab in zip(vals, xs, labels_x):
        h = v / 100.0 * (axis_y - top_y)
        y0 = axis_y - h
        min_top = min(min_top, y0)
        is_max = (v == 92)
        col = C("caution") if is_max else C("bone")
        d.rectangle([(x - bar_w / 2.0) * S, y0 * S, (x + bar_w / 2.0) * S,
                     (axis_y - 0.8) * S], fill=col)
        if is_max:
            bm = Image.new("L", (WS, HS), 0)
            bd = ImageDraw.Draw(bm)
            bd.rectangle([(x - bar_w / 2.0) * S, y0 * S, (x + bar_w / 2.0) * S,
                          (axis_y - 0.8) * S], fill=255)
            hatch_overlay(cv, bm, color="void", alpha=0.74, pitch=6.2, stripe=2.2)
        draw_runs(d, x, y0 - 6.0,
                  [R(str(v), "mono", 11.5, C("caution") if is_max else C("#C9C7BF"),
                     track=0.02)], align="center")
        draw_runs(d, x, 277.0,
                  [R(lab, "mono", 9.5, C("#C9C7BF") if lab == "NOW" else C("#6F757E"),
                     track=0.06)], align="center")

    # divider + summary row
    draw_hline(cv, 72, 408, 288.0, "#242A31", 1.0)
    sep = [DOT(C("#5E646D"), r=1.2, gap=5.0, dy=-4.6)]
    sum_runs = [R("RESETS", "mono", 11.5, C("ash"), track=0.14), GAP(6),
                R("4", "mono", 13, C("bone"), track=0.02)] + sep + \
               [R("WORST", "mono", 11.5, C("ash"), track=0.14), GAP(6),
                R("95%", "mono", 13, C("caution"), track=0.02)] + sep + \
               [R("NAND LOCAL", "mono", 11.5, C("bone"), track=0.1)]
    sw = draw_runs(d, 240, 304, sum_runs, align="center")
    _chk_max("18_summary_w", sw, 336.0)
    _chk_min("18_bar_top_clear", (min_top - 15.0) - 132.0, 8.0)  # value labels below header
    _chk_max("18_bars_right", xs[-1] + bar_w / 2.0, 410.0)
    _chk_min("18_bars_left", xs[0] - bar_w / 2.0, 70.0)

    # privacy / aggregation note (two lines)
    n1 = draw_runs(d, 240, 338,
                   [R("仅每日聚合 · 不存提示词", "noto", 14.5, C("#D0CEC6"),
                      "Medium")], align="center")
    n2 = draw_runs(d, 240, 356,
                   [R("Daily aggregates only · no prompts", "mono", 11,
                      C("ash"), track=0.08)], align="center")
    _chk_max("18_note_zh_w", n1, 368.0)
    _chk_max("18_note_en_w", n2, 368.0)

    tabs(cv, active="LOG", top=378)


# ---------------- 19 · COMMAND DECK hub ----------------
def detail_hub(cv):
    d = cv.d
    top_bar(cv, right="live")
    title_runs = [R("COMMAND DECK", "rajb", 27, C("bone")), GAP(8),
                  R("//", "mono", 14, C("ash"), track=0.04), GAP(8),
                  R("指令舱", "noto", 18, C("bone"), "Bold")]
    tw = draw_runs(d, 56, 83, title_runs)
    _chk_max("19_title_w", tw, 368.0)

    lbl = "#C9C7BF"   # quiet description text
    val = "#F0EEE4"   # active values
    off = "#A9AEB6"   # off values
    sep = "#5E646D"

    def N(t, c=lbl):
        return R(t, "noto", 12.5, C(c))

    def M(t, c=val, tr=0.04):
        return R(t, "mono", 11.5, C(c), track=tr)

    def S():
        return [GAP(5), R("/", "mono", 10.5, C(sep)), GAP(5)]

    rows = [
        ("01", "DISPLAY",
         [N("亮度"), GAP(3), M("60%")] + S() +
         [N("大字"), GAP(3), M("OFF", off)] + S() +
         [M("AOD", lbl), GAP(3), M("ON")]),
        ("02", "SOUND",
         [N("提示音"), GAP(3), M("OFF", off)] + S() +
         [N("自适应"), GAP(3), M("OFF", off)]),
        ("03", "HAPTICS",
         [M("ON", "signal", 0.02)] + S() + [M("STANDARD")]),
        ("04", "FOCUS",
         [N("免打扰"), GAP(3), M("22–08")]),
        ("05", "SYSTEM",
         [M("USB", lbl), GAP(3), N("供电")] + S() +
         [N("日志"), GAP(3), M("30D")]),
        ("06", "PAIR DEVICE",
         [M("6", val, 0.0), GAP(4), N("位码配对")]),
    ]
    row_h, gap, y0 = 52.0, 1.8, 86.0
    _chk_min("19_row_h", row_h, 52.0)
    _chk_eq("19_row_count", len(rows), 6)
    _chk_min("19_gap_title_rows", y0 - 83.0, 2.5)
    for i, (idx, cat, summary) in enumerate(rows):
        y = y0 + i * (row_h + gap)
        card(cv, 56, y, 424, y + row_h, fill="carbon", outline="#2A2E35",
             radius=4.0, width=1.0)
        draw_runs(d, 70, y + 31.5,
                  [R(idx, "mono", 10.5, C("#6F757E"), track=0.08)])
        cw = draw_runs(d, 92, y + 34, [R(cat, "rajb", 22, C("bone"))])
        sw = draw_runs(d, 398, y + 30.5, summary, align="right")
        chevron_right(d, 407.5, y + 26.0, color="#8A8F98", w=4.6, h=9.0, lw=1.7)
        gap_w = 398.0 - sw - (92.0 + cw)
        _chk_min(f"19_row_gap_{idx}", gap_w, 8.0)
    last_bottom = y0 + 5 * (row_h + gap) + row_h
    _chk_max("19_rows_bottom", last_bottom, 409.0)

    foot = [R("轻点进入子页", "noto", 11, C("#9A9FA8")), DOT(C("#5E646D"), r=1.1, gap=4.8, dy=-3.8),
            R("TAP TO OPEN", "mono", 9.2, C("#7C828C"), track=0.14),
            DOT(C("#5E646D"), r=1.1, gap=4.8, dy=-3.8),
            R("上下滑动", "noto", 11, C("#9A9FA8")), DOT(C("#5E646D"), r=1.1, gap=4.8, dy=-3.8),
            R("SWIPE", "mono", 9.2, C("#7C828C"), track=0.14)]
    fw = draw_runs(d, 240, 421.5, foot, align="center")
    _chk_max("19_footer_w", fw, 368.0)
    _chk_max("19_footer_bottom", 421.5 + 2.5, 424.0)
    _chk_min("19_gap_rows_footer", (421.5 - 11.5) - last_bottom, 3.0)


# ---------------- 20 · DISPLAY settings ----------------
def settings_display(cv):
    d = cv.d
    top_bar(cv, right="live")
    runs = [R("DISPLAY", "rajb", 36, C("bone"))] + title_sep() + \
           [R("显示", "noto", 23, C("bone"), "Bold")]
    tw = draw_runs(d, 56, 97, runs)
    _chk_max("20_title_w", tw, 368.0)

    # Brightness card
    card(cv, 56, 108, 424, 180)
    draw_runs(d, 72, 131,
              [R("BRIGHTNESS", "mono", 11.5, C("ash"), track=0.14),
               DOT(C("#727880"), r=1.2, gap=4.8, dy=-4.4),
               R("亮度", "noto", 18, C("bone"))])
    draw_runs(d, 408, 135, [R("60%", "rajb", 28, C("bone"))], align="right")
    kx = fader(cv, 72, 408, 154, 60, pct_min=20, pct_max=100, nticks=9)
    _chk_max("20_fader_knob_right", kx + 8, 408.0)
    _chk_min("20_fader_knob_left", kx - 8, 72.0)

    # Large type / AOD / Reduce motion
    toggle_row(cv, 188, 54, "LARGE TYPE", "大字模式", False,
               "主屏主数字 112px · 隐藏短副文", tag="20")
    toggle_row(cv, 248, 54, "AOD", "息屏常亮", True,
               "1 fps · 20% 亮度 · 位置微移", tag="20")
    toggle_row(cv, 308, 54, "REDUCE MOTION", "减少动态", False,
               "关闭过渡与切片动效", tag="20")

    # DIM AFTER · read-only
    card(cv, 56, 368, 424, 398, fill="carbon", outline="#23272C", radius=4.0,
         width=1.0)
    dw = draw_runs(d, 72, 387,
                   [R("DIM AFTER", "mono", 10.5, C("ash"), track=0.14),
                    DOT(C("#666C75"), r=1.1, gap=4.6, dy=-4.2),
                    R("自动变暗", "noto", 13.5, C("#C9C7BF"))])
    runs_r = [R("60s", "mono", 13, C("#D5D2CA"), track=0.04), GAP(7),
              R("只读", "noto", 11, C("ash")), GAP(4),
              R("READ-ONLY", "mono", 9.5, C("#6F757E"), track=0.12)]
    rw = draw_runs(d, 408, 386.5, runs_r, align="right")
    _chk_min("20_dim_row_gap", 408.0 - rw - (72.0 + dw), 8.0)
    _chk_max("20_dim_row_bottom", 398.0, 412.0)

    footer_back(cv, "20")


# ---------------- 21 · SOUND settings ----------------
def settings_sound(cv):
    d = cv.d
    top_bar(cv, right="live")
    runs = [R("SOUND", "rajb", 36, C("bone"))] + title_sep() + \
           [R("提示音", "noto", 23, C("bone"), "Bold")]
    tw = draw_runs(d, 56, 97, runs)
    _chk_max("21_title_w", tw, 368.0)

    bg = C("carbon")
    # Sound OFF (default)
    card(cv, 56, 108, 424, 174)
    draw_runs(d, 72, 131,
              [R("SOUND", "mono", 11.5, C("ash"), track=0.14),
               DOT(C("#727880"), r=1.2, gap=4.8, dy=-4.4),
               R("提示音", "noto", 18, C("bone"))])
    n1 = draw_runs(d, 72, 150,
                   [R("默认 OFF · 仅告警与配对确认音", "noto", 12.5, C("#9A9FA8"))])
    draw_runs(d, 340, 146.5, [R("OFF", "mono", 13.5, C("#A9ACB2"), track=0.1)],
              align="right")
    toggle_switch(cv, 408, 141, False, bg="carbon")
    _chk_max("21_sound_note_w", n1, 256.0)

    # Volume 35% (dimmed / disabled while sound is OFF)
    card(cv, 56, 182, 424, 250, fill="carbon", outline="#23272C", radius=4.0,
         width=1.0)
    draw_runs(d, 72, 205,
              [R("VOLUME", "mono", 11.5, BL(bg, "ash", 0.5), track=0.14),
               DOT(BL(bg, "#727880", 0.5), r=1.2, gap=4.8, dy=-4.4),
               R("音量", "noto", 18, BL(bg, "bone", 0.46))])
    draw_runs(d, 408, 208,
              [R("35%", "rajb", 26, BL(bg, "bone", 0.48))], align="right")
    kx = fader(cv, 72, 408, 226, 35, pct_min=0, pct_max=100, nticks=11,
               dim=True, bg="carbon")
    _chk_max("21_volume_knob_right", kx + 8, 408.0)
    _chk_min("21_volume_knob_left", kx - 8, 72.0)

    # Tone + Adaptive chime card
    card(cv, 56, 258, 424, 364)
    draw_runs(d, 72, 290,
              [R("TONE", "mono", 11.5, BL(bg, "ash", 0.6), track=0.14),
               DOT(BL(bg, "#727880", 0.55), r=1.2, gap=4.8, dy=-4.4),
               R("音色", "noto", 17, BL(bg, "bone", 0.55))])
    seg_opts = [("RELAY", "mono", 12, 0.12), ("SOFT", "mono", 12, 0.12)]
    segmented(cv, 250, 408, 270, 32, seg_opts, 0, bg="carbon", dim=True)
    draw_hline(cv, 72, 408, 318.0, "#242A31", 1.0)

    draw_runs(d, 72, 338,
              [R("ADAPTIVE CHIME", "mono", 11.5, C("ash"), track=0.12),
               DOT(C("#727880"), r=1.2, gap=4.8, dy=-4.4),
               R("自适应", "noto", 17, C("bone"))])
    na = draw_runs(d, 72, 355,
                   [R("仅事件时采样 · 不录音", "noto", 12.5, C("#A9ACB2"))])
    draw_runs(d, 340, 344, [R("OFF", "mono", 13.5, C("#A9ACB2"), track=0.1)],
              align="right")
    toggle_switch(cv, 408, 340.5, False, bg="carbon")
    _chk_max("21_adaptive_note_w", na, 256.0)
    # ensure adaptive title does not touch its state label
    atw = runs_width([R("ADAPTIVE CHIME", "mono", 11.5, C("ash"), track=0.12),
                      DOT(C("#727880"), r=1.2, gap=4.8, dy=-4.4),
                      R("自适应", "noto", 17, C("bone"))])
    off_w = runs_width([R("OFF", "mono", 13.5, C("#A9ACB2"), track=0.1)])
    _chk_min("21_adaptive_title_gap", (340.0 - off_w) - (72.0 + atw), 8.0)

    # TEST button (disabled while sound OFF, explicit reason)
    draw_rounded(d, 56, 370, 424, 404, 4.0, fill=C("carbon"),
                 outline="#2A2E35", width=1.0)
    tl = draw_runs(d, 72, 392,
                   [R("TEST", "mono", 13, BL(bg, "bone", 0.52), track=0.14),
                    DOT(BL(bg, "#727880", 0.7), r=1.2, gap=5, dy=-4.4),
                    R("试听", "noto", 13.5, BL(bg, "bone", 0.52))])
    tr = draw_runs(d, 408, 391.5,
                   [R("SOUND OFF · ENABLE TO TEST", "mono", 9.5,
                      BL(bg, "ash", 0.75), track=0.1)], align="right")
    _chk_min("21_test_gap", 408.0 - tr - (72.0 + tl), 8.0)
    footer_back(cv, "21")


# ---------------- 22 · SYSTEM / power ----------------
def settings_system(cv):
    d = cv.d
    top_bar(cv, right="live")
    runs = [R("SYSTEM", "rajb", 36, C("bone"))] + title_sep() + \
           [R("系统", "noto", 23, C("bone"), "Bold")]
    tw = draw_runs(d, 56, 97, runs)
    _chk_max("22_title_w", tw, 368.0)

    bg = C("carbon")
    # Power card: Battery 12% caution, not charging (one value per screen)
    # copy tokens: LOW POWER · 插电 / PWR · 电池 12% / 插电后恢复正常
    card(cv, 56, 108, 424, 190)
    pl = draw_runs(d, 72, 130,
                   [R("POWER", "mono", 11.5, C("ash"), track=0.14),
                    DOT(C("#727880"), r=1.2, gap=4.8, dy=-4.4),
                    R("电源", "noto", 17, C("bone"))])
    pr = draw_runs(d, 408, 130,
                   [R("LOW POWER", "mono", 10.5, C("caution"), track=0.12),
                    GAP(5), R("·", "mono", 12, BL(C("carbon"), C("caution"), 0.6)),
                    GAP(5), R("插电", "noto", 12, C("caution"), "Medium")],
                   align="right")
    _chk_min("22_power_label_gap", 408.0 - pr - (72.0 + pl), 16.0)
    pw = draw_runs(d, 72, 177, [R("12%", "rajb", 44, C("caution"))])
    draw_battery_glyph(cv, 72 + pw + 10, 166.0, 12, "caution")
    l1w = draw_runs(d, 196, 158,
                    [R("PWR", "mono", 10.5, C("ash"), track=0.12), GAP(5),
                     R("·", "mono", 12, C("#727880")), GAP(5),
                     R("电池 12%", "noto", 14.5, C("#E7E4DA"), "Medium"), GAP(6),
                     R("·", "mono", 12, C("#727880")), GAP(6),
                     R("未充电", "noto", 14.5, C("#C9C7BF"))])
    l2w = draw_runs(d, 196, 178,
                    [DOT(C("caution"), r=1.5, gap=5.0, dy=-4.8),
                     R("插电后恢复正常", "noto", 13.5, C("#A9ACB2"))])
    _chk_max("22_power_value_right", 72 + pw + 10 + 21.4, 190.0)
    _chk_min("22_power_right_gap", 196.0 - (72 + pw + 10 + 21.4), 8.0)
    _chk_max("22_power_line1_w", l1w, 212.0)
    _chk_max("22_power_line2_w", l2w, 212.0)

    # Language row
    card(cv, 56, 198, 424, 244, fill="carbon", outline="#2A2E35", radius=4.0,
         width=1.0)
    draw_runs(d, 72, 225,
              [R("LANGUAGE", "mono", 11.5, C("ash"), track=0.14),
               DOT(C("#727880"), r=1.2, gap=4.8, dy=-4.4),
               R("语言", "noto", 17, C("bone"))])
    lang_opts = [("中文", "noto", 13.5, 0.02), ("EN", "mono", 12, 0.14)]
    segmented(cv, 276, 408, 205, 32, lang_opts, 0, bg="carbon", dim=False)
    _chk_max("22_lang_left_w", runs_width([R("LANGUAGE", "mono", 11.5, C("ash"), track=0.14),
                                           DOT(C("#727880"), r=1.2, gap=4.8, dy=-4.4),
                                           R("语言", "noto", 17, C("bone"))]), 180.0)

    # RUNWAY LOG row + clear (hold 2s)
    card(cv, 56, 250, 424, 302)
    draw_runs(d, 72, 272,
              [R("RUNWAY LOG", "rajb", 19, C("bone")), GAP(7),
               R("·", "mono", 12, C("#727880")), GAP(7),
               R("30D", "mono", 12.5, C("#C9C7BF"), track=0.1)])
    nl = draw_runs(d, 72, 290,
                   [R("仅每日聚合 · 不存提示词", "noto", 12.5, C("#9A9FA8"))])
    # clear button (two-line, long-press hint)
    draw_rounded(d, 316, 258, 408, 294, 3.0, fill=C("#101316"),
                 outline=BL(C("carbon"), C("caution"), 0.5), width=1.0)
    draw_runs(d, 362, 274, [R("清除", "noto", 13.5, C("#D5D2CA"), "Medium")],
              align="center")
    draw_runs(d, 362, 287.5,
              [R("长按 2s", "noto", 10, BL(C("#101316"), C("caution"), 0.78),
                 "Medium")], align="center")
    _chk_min("22_log_gap", 316.0 - (72.0 + nl), 16.0)

    # Privacy statement
    card(cv, 56, 308, 424, 348, fill="carbon", outline="#23272C", radius=4.0,
         width=1.0)
    p1 = draw_runs(d, 240, 324,
                   [R("额度在这里，凭证留在主机。", "noto", 14.5, C("#E3E0D7"),
                      "Medium")], align="center")
    p2 = draw_runs(d, 240, 339.5,
                   [R("QUOTA HERE · CREDENTIALS STAY HOME", "mono", 9,
                      C("ash"), track=0.12)], align="center")
    _chk_max("22_privacy_zh_w", p1, 336.0)
    _chk_max("22_privacy_en_w", p2, 336.0)

    # Danger buttons: thin over-tinted edge, tiny over micro label
    edge = BL(C("carbon"), C("over"), 0.78)
    micro = BL(C("carbon"), C("over"), 0.95)
    for (bx0, bx1, zh, en) in ((56, 236, "解除配对", "UNPAIR"),
                               (244, 424, "恢复出厂", "FACTORY RESET")):
        draw_rounded(d, bx0, 354, bx1, 398, 4.0, fill=C("carbon"),
                     outline=edge, width=1.1)
        cx = (bx0 + bx1) / 2.0
        draw_runs(d, cx, 374, [R(zh, "noto", 14.5, C("#E7E4DA"), "Medium")],
                  align="center")
        draw_runs(d, cx, 390, [R(en, "mono", 9.5, micro, track=0.14)],
                  align="center")
    _chk_max("22_danger_bottom", 398.0, 410.0)

    footer_back(cv, "22")


# ---------------- 23 · FOCUS settings ----------------
def settings_focus(cv):
    d = cv.d
    top_bar(cv, right="live")
    runs = [R("FOCUS", "rajb", 36, C("bone"))] + title_sep() + \
           [R("专注", "noto", 23, C("bone"), "Bold")]
    tw = draw_runs(d, 56, 97, runs)
    _chk_max("23_title_w", tw, 368.0)

    # Quiet hours card
    card(cv, 56, 108, 424, 212)
    draw_runs(d, 72, 132,
              [R("QUIET HOURS", "mono", 11.5, C("ash"), track=0.12),
               DOT(C("#727880"), r=1.2, gap=4.8, dy=-4.4),
               R("免打扰", "noto", 18, C("bone"))])
    draw_runs(d, 340, 133, [R("ON", "mono", 13.5, C("bone"), track=0.1)],
              align="right")
    toggle_switch(cv, 408, 128, True, bg="carbon")
    draw_runs(d, 72, 174, [R("22:00–08:00", "rajb", 34, C("bone"))])
    draw_runs(d, 408, 171, [R("固定时段", "noto", 12.5, C("#A9ACB2"))],
              align="right")
    # 24h window bar (bone = quiet window 00-08 + 22-24)
    bx0, bx1, by = 72.0, 408.0, 186.0
    bw = bx1 - bx0
    draw_rounded(d, bx0, by, bx1, by + 6.0, 2.0, fill=C("#23272C"))
    draw_rounded(d, bx0, by, bx0 + bw * (8.0 / 24.0), by + 6.0, 2.0, fill=C("bone"))
    draw_rounded(d, bx0 + bw * (22.0 / 24.0), by, bx1, by + 6.0, 2.0, fill=C("bone"))
    for hh in (0, 6, 12, 18, 24):
        tx = bx0 + bw * hh / 24.0
        lab = f"{hh:02d}"
        align = "left" if hh == 0 else ("right" if hh == 24 else "center")
        draw_runs(d, tx, 205, [R(lab, "mono", 8.5, C("#6F757E"), track=0.06)],
                  align=align)
    _chk_max("23_quiet_bar_right", bx1, 408.0)

    # Face-down DND
    toggle_row(cv, 220, 54, "FACE-DOWN DND", "面朝下免打扰", True,
               "面朝下 0.8s → 熄屏静音 · 触摸 / AI 唤醒", tag="23")

    # Alert budget
    card(cv, 56, 280, 424, 334)
    draw_runs(d, 72, 302,
              [R("ALERT BUDGET", "mono", 11.5, C("ash"), track=0.14),
               DOT(C("#727880"), r=1.2, gap=4.8, dy=-4.4),
               R("提醒预算", "noto", 18, C("bone"))])
    nb = draw_runs(d, 72, 321,
                   [R("同级每周期仅一次 · 回差 +2pp", "noto", 12.5, C("#9A9FA8"))])
    budget_runs = [R("ONCE", "rajs", 19, C("bone"), track=0.02), GAP(6),
                   R("/ WINDOW", "mono", 10.5, C("ash"), track=0.1)]
    bw_r = draw_runs(d, 408, 314, budget_runs, align="right")
    _chk_min("23_budget_gap", 408.0 - bw_r - (72.0 + nb), 8.0)

    # ACK current alert button
    draw_rounded(d, 56, 342, 424, 396, 4.0,
                 fill=BL(C("void"), C("signal"), 0.06),
                 outline=BL(C("void"), C("signal"), 0.52), width=1.2)
    a1 = draw_runs(d, 72, 365,
                   [R("ACK", "rajb", 21, C("signal"), track=0.04), GAP(8),
                    R("当前提醒", "noto", 16.5, C("bone"), "Medium")])
    a2 = draw_runs(d, 408, 364,
                   [R("SILENCE CURRENT", "mono", 9.5, C("#7C828C"), track=0.12)],
                   align="right")
    a3 = draw_runs(d, 72, 384,
                   [R("静音本次 · 不重播", "noto", 12.5, C("#A9ACB2"))])
    _chk_min("23_ack_gap", 408.0 - a2 - (72.0 + a1), 8.0)
    _chk_max("23_ack_note_w", a3, 256.0)

    footer_back(cv, "23")


DETAIL_SCREENS = [
    ("08_pulse_detail_zh.png", detail_pulse, "detail"),
    ("09_ledger_zh.png", detail_ledger, "detail"),
    ("10_command_deck_zh.png", detail_deck, "detail"),
    ("11_pairing_zh.png", detail_pairing, "detail"),
]

V2_SCREENS = [
    ("14_main_large_type_zh.png", main_large_type, "main"),
    ("15_main_low_battery_zh.png", main_low_battery, "main"),
    ("16_aod_dim_zh.png", screen_aod, "power"),
    ("17_sleep_dnd_zh.png", screen_sleep, "power"),
    ("18_ledger_log_zh.png", detail_runway_log, "detail"),
    ("19_command_deck_hub_zh.png", detail_hub, "detail"),
    ("20_settings_display_zh.png", settings_display, "detail"),
    ("21_settings_sound_zh.png", settings_sound, "detail"),
    ("22_settings_system_power_zh.png", settings_system, "detail"),
    ("23_settings_focus_haptics_zh.png", settings_focus, "detail"),
]


# --------------------------------------------------------------------------
# CONTACT SHEET (1920 x 1760)
# --------------------------------------------------------------------------
SHEET_TILES = [
    ("01_main_normal_zh.png", "01", "NORMAL · CRUISE", "bone", "L1 · MAIN",
     "主屏 · 剩余 64% · ETA ≈ 23m · signal 端帽"),
    ("02_main_pace_pacewarn_zh.png", "02", "PACE WARNING", "caution", "L1 · MAIN",
     "主屏 · 剩余 52% · 琥珀 ETA 刻点 · 描边章"),
    ("03_main_80_zh.png", "03", "80% WARNING", "caution", "L1 · MAIN",
     "主屏 · 余量 20% · 45° 斜纹环 · 实心章"),
    ("04_main_95_zh.png", "04", "95% CRITICAL", "critical", "L1 · MAIN",
     "主屏 · 余量 5% · 双外刻度 · WRAP UP"),
    ("05_main_over_zh.png", "05", "OVER LIMIT", "over", "L1 · MAIN",
     "主屏 · 0% · 满环斜纹 · HOLD 停火"),
    ("06_main_offline_zh.png", "06", "STALE / OFFLINE", "ash", "L1 · MAIN",
     "主屏 · 虚线灰环 · ~64% 55% 透明 · 离线"),
    ("07_main_demo_en.png", "07", "DEMO MODE", "sync", "L1 · MAIN",
     "主屏 · 顶部细斜纹 · sample data · 无告警"),
    ("13_main_unpaired_zh.png", "13", "UNPAIRED", "sync", "L1 · MAIN",
     "主屏 · 虚线占位环 · 配对码 482 197"),
    ("08_pulse_detail_zh.png", "08", "PULSE", "bone", "L2 · DETAIL",
     "L2 详情 · 5H / WK · BURN 14.2k/m · SOURCE"),
    ("09_ledger_zh.png", "09", "LEDGER", "caution", "L2 · DETAIL",
     "L2 详情 · 612k tokens · EST. $1.86 · 非账单"),
    ("10_command_deck_zh.png", "10", "COMMAND DECK", "bone", "L3 · SETTINGS",
     "L3 设置 · 亮度 60% · 语言 / 声音 / 触觉 / 免打扰"),
    ("11_pairing_zh.png", "11", "PAIR DEVICE", "sync", "L3 · PAIRING",
     "L3 配对 · 482 197 · 两分钟内有效"),
]

# v0.2 additions shown on the full overview board (24_v2_feature_sheet.png)
NEW_TILES = [
    ("14_main_large_type_zh.png", "14", "LARGE TYPE", "bone", "L1 · A11Y",
     "主屏 · 大字模式 64% · 112px 主数字 · 字号提升"),
    ("15_main_low_battery_zh.png", "15", "LOW BATTERY", "caution", "L1 · POWER",
     "主屏 · 电池 12% caution 小标 · CRUISE 章不变"),
    ("16_aod_dim_zh.png", "16", "AOD DIM", "ash", "POWER · AOD",
     "AOD · 1 fps · 20% luminance · shift ±2px/10min"),
    ("17_sleep_dnd_zh.png", "17", "SLEEP + DND", "ash", "POWER · SLEEP",
     "SLEEP + DND · screen off; no AOD · 黑屏为预期"),
    ("17b_sleep_dnd_studio.png", "17b", "SLEEP STUDIO", "ash", "STUDIO · STUDY",
     "示意 · SLEEP + DND · DISPLAY OFF · LED 熄灭"),
    ("18_ledger_log_zh.png", "18", "RUNWAY LOG", "caution", "L2 · LOG",
     "LEDGER · RUNWAY LOG 30D · 7 柱 · 仅每日聚合"),
    ("19_command_deck_hub_zh.png", "19", "COMMAND DECK HUB", "bone", "L3 · HUB",
     "L3 指令舱 · 6 行 · 显示 / 声音 / 触感 / 专注 / 系统 / 配对"),
    ("20_settings_display_zh.png", "20", "DISPLAY", "bone", "L3 · DISPLAY",
     "显示 · 亮度 60% · 大字 OFF · AOD ON · 减少动态"),
    ("21_settings_sound_zh.png", "21", "SOUND", "ash", "L3 · SOUND",
     "声音 · 默认 OFF · 音量 35% 置灰 · 仅事件采样不录音"),
    ("22_settings_system_power_zh.png", "22", "SYSTEM / POWER", "caution",
     "L3 · SYSTEM", "系统 · 电池 12% 未充电 · 语言 · 日志 · 隐私句"),
    ("23_settings_focus_haptics_zh.png", "23", "FOCUS", "bone", "L3 · FOCUS",
     "专注 · 免打扰 22–08 · 面朝下 DND · ACK 当前提醒"),
]

V2_TILES = SHEET_TILES + NEW_TILES


def render_board(rendered, tiles, *, sh, rowpitch, v2=False):
    """Compose a dark studio contact board (4 columns, 360px rounded thumbs)."""
    Q = 2
    SW, SH = 1920, sh
    img = Image.new("RGBA", (SW * Q, SH * Q), C("#0C0E10") + (255,))
    d = ImageDraw.Draw(img)

    # studio grid
    for x in range(0, SW + 1, 40):
        major = x % 200 == 0
        d.line([(x * Q, 0), (x * Q, SH * Q)],
               fill=C("#1A1E23") if major else C("#13161A"),
               width=Q if major else 1)
    for y in range(0, SH + 1, 40):
        major = y % 200 == 0
        d.line([(0, y * Q), (SW * Q, y * Q)],
               fill=C("#1A1E23") if major else C("#13161A"),
               width=Q if major else 1)

    sc = Q
    # ---------------- header ----------------
    draw_runs(d, 72, 64,
              [DOT(C("signal"), r=3.0, gap=1.5, dy=-4.8), GAP(9),
               R("TOKEN DIAL // DESIGN SPECIMEN", "mono", 14, C("#9A9FA8"),
                 track=0.16)], scale=sc)
    draw_runs(d, 1848, 64,
              [R("RUNWAY // ", "mono", 14, C("#9A9FA8"), track=0.12),
               R("余量开环", "noto", 15, C("#9A9FA8"), "Medium"),
               R(" · v0.2.0 OVERVIEW" if v2 else " · ROUND 0.2.0",
                 "mono", 14, C("#9A9FA8"), track=0.12)],
              align="right", scale=sc)

    draw_runs(d, 72, 162,
              [R("TOKEN DIAL", "rajb", 100, C("bone")), GAP(28),
               R("配额罗盘", "noto", 46, C("bone"), "Bold")], scale=sc)
    draw_runs(d, 72, 206,
              [R("Know your runway.", "rajs", 30, C("#D8D5CB")), GAP(18),
               R("还剩多少，一眼知道。", "noto", 21, C("ash"), "Regular")],
              scale=sc)

    # header right: direction/version capsule + meta
    if v2:
        cap_runs = [DOT(C("signal"), r=2.3, gap=2, dy=-4.5), GAP(3),
                    R("v0.2.0 · Hardware-fused expansion", "mono", 14,
                      C("signal"), track=0.1)]
        metas = [
            ("23 SCREENS · 480×480 AMOLED · R60 SAFE AREA · 30FPS TRANSITIONS ONLY",
             "#9A9FA8", 0.1),
            ("RAJDHANI · JETBRAINS MONO · NOTO SANS SC · OFL", "#6F757E", 0.1),
            ("v0.2 NEW · 14 LARGE TYPE · 15 LOW-BATTERY GLYPH · 16 AOD · 17 SLEEP+DND · 17b STUDIO",
             "#9A9FA8", 0.08),
            ("18 RUNWAY LOG 30D · 19 HUB · 20 DISPLAY · 21 SOUND · 22 SYSTEM · 23 FOCUS",
             "#7E858E", 0.08),
        ]
        meta_y = [182, 200, 222, 240]
    else:
        cap_runs = [DOT(C("signal"), r=2.3, gap=2, dy=-4.5), GAP(3),
                    R("RUNWAY // ", "mono", 14, C("signal"), track=0.14),
                    R("余量开环", "noto", 15, C("signal"), "Medium")]
        metas = [
            ("480×480 AMOLED · R60 SAFE AREA · 30FPS TRANSITIONS ONLY",
             "#9A9FA8", 0.1),
            ("RAJDHANI · JETBRAINS MONO · NOTO SANS SC · OFL", "#6F757E", 0.1),
            ("OPEN 300° RUNWAY RING · REMAINING QUOTA = ACTIVE ARC",
             "#9A9FA8", 0.1),
            ("BONE READOUTS · HAZARD HATCH FOR LIMITS · CYAN FOR BRIDGE / DEMO",
             "#7E858E", 0.08),
        ]
        meta_y = [182, 200, 225, 243]
    cw = runs_width(cap_runs, sc) + 2 * 20
    cx1, cy0, ch = 1848, 118, 36
    cx0 = cx1 - cw
    draw_rounded(d, cx0, cy0, cx1, cy0 + ch, ch / 2,
                 fill=BL(C("#0C0E10"), C("signal"), 0.07),
                 outline=BL(C("#0C0E10"), C("signal"), 0.42), width=1.1, scale=sc)
    draw_runs(d, (cx0 + cx1) / 2, cy0 + ch / 2 + 5.1, cap_runs, align="center",
              scale=sc)
    for (txt, col, tr), yy in zip(metas, meta_y):
        draw_runs(d, 1848, yy, [R(txt, "mono", 11.5, C(col), track=tr)],
                  align="right", scale=sc)

    # palette swatches
    px = 72
    for name in ("void", "carbon", "panel", "bone", "ash", "track", "signal",
                 "caution", "critical", "over", "sync"):
        draw_rounded(d, px, 236, px + 24, 260, 4, fill=C(name),
                     outline=C("#2A3038"), width=1.0, scale=sc)
        draw_runs(d, px, 277, [R(name, "mono", 10.5, C("#8A8F98"), track=0.04)],
                  scale=sc)
        px += 68
    draw_runs(d, 1848, 258,
              [R("COLOR + SHAPE / TEXTURE + TEXT · NEVER COLOR ALONE",
                 "mono", 11.5, C("#6F757E"), track=0.14)], align="right", scale=sc)

    d.line([(72 * Q, 298 * Q), (1848 * Q, 298 * Q)], fill=C("#242A31"), width=2)

    # ---------------- grid of thumbnails ----------------
    COLS, X0, COLW, COLGAP = 4, 72, 420, 32
    THUMB = 360
    ROW0 = 322
    pref = "v2" if v2 else "sheet"
    for i, (fname, idx, title, accent, tag, desc) in enumerate(tiles):
        col, row = i % COLS, i // COLS
        x = X0 + col * (COLW + COLGAP) + (COLW - THUMB) // 2
        y = ROW0 + row * rowpitch
        src = rendered[fname].convert("RGB")

        # shadow patch
        padp = 44
        patch = Image.new("RGBA", ((THUMB + padp * 2) * Q, (THUMB + padp * 2) * Q),
                          (0, 0, 0, 0))
        pd = ImageDraw.Draw(patch)
        pd.rounded_rectangle(
            [padp * Q, (padp + 10) * Q, (padp + THUMB) * Q, (padp + THUMB + 10) * Q],
            radius=45 * Q, fill=(0, 0, 0, 190))
        patch = patch.filter(ImageFilter.GaussianBlur(14 * Q))
        img.alpha_composite(patch, ((x - padp) * Q, (y - padp) * Q))

        # rounded thumbnail
        tpx = THUMB * Q
        thumb = src.resize((tpx, tpx), Image.Resampling.LANCZOS).convert("RGBA")
        m4 = Image.new("L", (THUMB * 4, THUMB * 4), 0)
        ImageDraw.Draw(m4).rounded_rectangle(
            [0, 0, THUMB * 4 - 1, THUMB * 4 - 1], radius=45 * 4, fill=255)
        mask = m4.resize((tpx, tpx), Image.Resampling.LANCZOS)
        thumb.putalpha(mask)
        img.alpha_composite(thumb, (x * Q, y * Q))

        d = ImageDraw.Draw(img)
        draw_rounded(d, x, y, x + THUMB, y + THUMB, 45,
                     outline=C("#353C45"), width=1.2, scale=sc)

        # label row 1 (index + title left, tag right; collision checked)
        b1 = y + THUMB + 31
        lw = draw_runs(d, x, b1,
                       [DOT(C(accent), r=3.3, gap=2, dy=-6.0), GAP(8),
                        R(idx, "mono", 12.5, C("#8A8F98"), track=0.08), GAP(10),
                        R(title, "rajb", 24, C("bone"), track=0.02)], scale=sc)
        tw = draw_runs(d, x + THUMB, b1 - 1,
                       [R(tag, "mono", 10.5, C("#6F757E"), track=0.16)],
                       align="right", scale=sc)
        FIT_LOG.append((f"{pref}_title_{idx}", round(lw, 1),
                        round(THUMB - tw - 10, 1),
                        "OK" if lw <= THUMB - tw - 10 else "WIDE"))
        # label row 2 (description; must fit the 360px thumb width)
        b2 = y + THUMB + 53
        desc_runs = [R(desc, "noto", 13.5, C("#8A8F98"), "Regular")]
        wdesc = runs_width(desc_runs, sc)
        FIT_LOG.append((f"{pref}_desc_{idx}", round(wdesc, 1), THUMB,
                        "OK" if wdesc <= THUMB else "WIDE"))
        draw_runs(d, x, b2, desc_runs, scale=sc)

    # ---------------- footer ----------------
    fdiv = SH - 72
    fbase = SH - 44
    d.line([(72 * Q, fdiv * Q), (1848 * Q, fdiv * Q)], fill=C("#242A31"), width=2)
    if v2:
        foot_left = (" · 23 SCREENS · 480×480 · STATIC MOCKUPS v0.2.0 · "
                     "HARDWARE-FUSED EXPANSION")
    else:
        foot_left = " · 12 STATES + SCREENS · 480×480 · STATIC MOCKUPS v0.2.0"
    draw_runs(d, 72, fbase,
              [R("TOKEN DIAL / ", "mono", 12.5, C("#9A9FA8"), track=0.1),
               R("配额罗盘", "noto", 14, C("#9A9FA8"), "Medium"),
               R(foot_left, "mono", 12.5, C("#9A9FA8"), track=0.1)], scale=sc)
    draw_runs(d, 1848, fbase,
              [R("RUNWAY // ", "mono", 12, C("#6F757E"), track=0.1),
               R("余量开环", "noto", 13.5, C("#6F757E"), "Medium"),
               R(" · COLOR + SHAPE/TEXTURE + TEXT", "mono", 12,
                 C("#6F757E"), track=0.1)], align="right", scale=sc)

    out = img.convert("RGB").resize((SW, SH), Image.Resampling.LANCZOS)
    return out


# --------------------------------------------------------------------------
# registry / build
# --------------------------------------------------------------------------
MAIN_SCREENS = [
    ("01_main_normal_zh.png", main_normal, "main"),
    ("02_main_pace_pacewarn_zh.png", main_pace, "main"),
    ("03_main_80_zh.png", main_80, "main"),
    ("04_main_95_zh.png", main_95, "main"),
    ("05_main_over_zh.png", main_over, "main"),
    ("06_main_offline_zh.png", main_offline, "main"),
    ("07_main_demo_en.png", main_demo, "main"),
    ("13_main_unpaired_zh.png", main_unpaired, "main"),
    ("25_main_opencode_zh.png", main_opencode, "main"),
]


def _luma_mean(img):
    """Mean 0-255 luma of an RGB image (for AOD dimness evidence)."""
    im = img.convert("L")
    hist = im.histogram()
    total = float(sum(hist)) or 1.0
    return sum(i * c for i, c in enumerate(hist)) / total


def _find_missing_glyphs():
    """Check every audited text draw against the actual font cmaps."""
    from fontTools.ttLib import TTFont

    cmaps = {}
    for key, fname in FONT_FILES.items():
        tt = TTFont(str(FONT_DIR / fname))
        cmaps[key] = set(tt.getBestCmap().keys())
    missing = []
    seen = set()
    for key, text, source in AUDITED_TEXT:
        for ch in text:
            if ch in "\n\r\t":
                continue
            if ord(ch) not in cmaps[key]:
                k = (key, ch)
                if k not in seen:
                    seen.add(k)
                    missing.append((key, ch, hex(ord(ch)), source, text))
    return missing


def main():
    t0 = time.time()
    AUDITED_TEXT.clear()
    FIT_LOG.clear()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    EVID_DIR.mkdir(parents=True, exist_ok=True)
    rendered = {}
    all_specs = MAIN_SCREENS + DETAIL_SCREENS + V2_SCREENS
    for name, fn, kind in all_specs:
        cv = Canvas()
        fn(cv)
        out = cv.save(OUT_DIR / name)
        rendered[name] = out
        print(f"  wrote {name} ({out.size[0]}x{out.size[1]})")

    # 17b · studio study for the pure-black sleep state
    studio = render_sleep_studio(rendered["17_sleep_dnd_zh.png"])
    studio.save(OUT_DIR / "17b_sleep_dnd_studio.png", "PNG", optimize=True)
    rendered["17b_sleep_dnd_studio.png"] = studio
    print(f"  wrote 17b_sleep_dnd_studio.png ({studio.size[0]}x{studio.size[1]})")

    # ---- post-render checks: 17 pure black, 16 dimness, battery policy ----
    black = rendered["17_sleep_dnd_zh.png"].convert("RGB")
    nonblack = sum(1 for px in black.getdata() if px != (0, 0, 0))
    FIT_LOG.append(("17_sleep_pure_black", float(nonblack), 0.0,
                    "OK" if nonblack == 0 else "NOT_BLACK"))
    l01 = _luma_mean(rendered["01_main_normal_zh.png"])
    l16 = _luma_mean(rendered["16_aod_dim_zh.png"])
    ratio = l16 / l01 if l01 > 0 else 0.0
    FIT_LOG.append(("16_aod_luma_ratio_vs_01", round(ratio, 3), 0.5,
                    "OK" if ratio < 0.5 else "BRIGHT"))

    p_specs = [
        ("off_battery_hidden", battery_spec(12, on_battery=False, charging=False), (False, None)),
        ("charging_hidden", battery_spec(12, on_battery=True, charging=True), (False, None)),
        ("12pct_caution", battery_spec(12, on_battery=True, charging=False), (True, "caution")),
        ("5pct_over", battery_spec(5, on_battery=True, charging=False), (True, "over")),
    ]
    pol_ok = all(a == b for _, a, b in p_specs) and battery_spec(16, True, False)[1] != "caution"
    FIT_LOG.append(("battery_policy_checks", float(sum(1 for _, a, b in p_specs if a == b)),
                    float(len(p_specs)), "OK" if pol_ok else "FAIL"))

    # 15 vs 01: quota content / ring / hero must be pixel-identical; the only
    # difference is the top-bar battery glyph between title and LIVE dot.
    diff151 = ImageChops.difference(rendered["01_main_normal_zh.png"].convert("RGB"),
                                    rendered["15_main_low_battery_zh.png"].convert("RGB"))
    bbox151 = diff151.getbbox()
    ok151 = (bbox151 is not None and 296 <= bbox151[0] and bbox151[2] <= 368
             and 40 <= bbox151[1] and bbox151[3] <= 64)
    FIT_LOG.append(("15_vs_01_diff_topbar_only", 1.0 if ok151 else 0.0, 1.0,
                    "OK" if ok151 else "DIFF"))

    # ---- boards ----
    legacy = render_board(rendered, SHEET_TILES, sh=1760, rowpitch=454, v2=False)
    legacy.save(OUT_DIR / "12_states_contact_sheet.png", "PNG", optimize=True)
    v2 = render_board(rendered, V2_TILES, sh=3080, rowpitch=446, v2=True)
    v2.save(OUT_DIR / "24_v2_feature_sheet.png", "PNG", optimize=True)
    v2.save(OUT_DIR / "00_overview.png", "PNG", optimize=True)
    v2.save(OUT_DIR / "contact-sheet.png", "PNG", optimize=True)
    print(f"  wrote 12_states_contact_sheet.png ({legacy.size[0]}x{legacy.size[1]})")
    print(f"  wrote 24_v2_feature_sheet.png + 00_overview.png + contact-sheet.png "
          f"({v2.size[0]}x{v2.size[1]})")

    # ---- glyph audit (all screens + studio + both boards) ----
    missing = _find_missing_glyphs()
    glyph_pairs = set()
    for key, text, _src in AUDITED_TEXT:
        for ch in text:
            if ch not in "\n\r\t":
                glyph_pairs.add((key, ch))
    FIT_LOG.append(("glyph_missing", float(len(missing)), 0.0,
                    "OK" if not missing else "MISSING"))

    # ---- dimension checks ----
    dims_bad = [n for n, im in rendered.items()
                if not n.startswith("_") and im.size != (480, 480)]
    FIT_LOG.append(("dims_480_all_pngs", float(len([n for n in rendered if not n.startswith("_")])
                                               - len(dims_bad)),
                    float(len([n for n in rendered if not n.startswith("_")])),
                    "OK" if not dims_bad else "BAD"))
    FIT_LOG.append(("sheet_12_dims", float(legacy.size[0]), 1920.0,
                    "OK" if legacy.size == (1920, 1760) else "BAD"))
    FIT_LOG.append(("sheet_24_dims_h", float(v2.size[1]), 3080.0,
                    "OK" if v2.size == (1920, 3080) else "BAD"))

    # ---- report ----
    errs = 0
    for row in FIT_LOG:
        print("  fit:", row)
        if row[3] != "OK":
            errs += 1
    miss_str = "[" + ", ".join(f"{k}:{ch!r}:{hx}" for k, ch, hx, _s, _t in missing) + "]"
    print(f"MISSING GLYPHS = {miss_str}")
    n_pngs = len([n for n in rendered if not n.startswith("_")])
    dt = time.time() - t0
    print(f"  {n_pngs} PNGs @480x480 + 2 boards | {len(FIT_LOG)} fit checks, {errs} non-OK | "
          f"audited {len(AUDITED_TEXT)} text draws, {len(glyph_pairs)} unique (font,glyph) pairs")
    print(f"  luma(16 AOD)={l16:.2f} vs luma(01 main)={l01:.2f} -> ratio {ratio:.3f}")
    print(f"done in {dt:.1f}s")
    if errs or missing:
        print(f"WARN: {errs} checks need review")

    # evidence log (inside evidence/mockups)
    log = [
        f"generated {n_pngs} PNGs (480x480) + 12_states_contact_sheet.png (1920x1760) "
        f"+ 24_v2_feature_sheet.png / 00_overview.png / contact-sheet.png (1920x3080) "
        f"in {dt:.1f}s",
        f"MISSING GLYPHS = {miss_str}",
        f"glyph audit: {len(AUDITED_TEXT)} text draws, {len(glyph_pairs)} unique (font, glyph) pairs "
        f"checked against Rajdhani-Bold/SemiBold, JetBrainsMono-Medium, NotoSansSC-VF cmaps",
        f"17_sleep_dnd_zh.png non-black pixels = {nonblack} (expected 0; pure black is the spec)",
        f"luma: 16 AOD = {l16:.2f} / 01 main = {l01:.2f} = {ratio:.3f} (< 0.5 required)",
        "battery glyph policy: shown only when on battery & not charging; "
        "<=15% caution; <=5% over (12% -> caution; 5% -> over; off-battery/charging -> hidden)",
        f"15 vs 01 pixel diff bbox = {bbox151} (only top-bar battery glyph region; "
        f"quota ring/hero/chip identical = {ok151})",
    ]
    for row in FIT_LOG:
        log.append(f"fit {row}")
    (EVID_DIR / "render_log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
