#!/usr/bin/env python3
"""Token Dial v0.3 (Crisp Instrument) visual targets + metrics.

Generates 480x480 target PNGs with analytic-coverage shapes (SDF, identical
semantics to the firmware's av_draw primitives) and real OFL fonts
(Rajdhani SemiBold/Bold, JetBrains Mono Medium) rendered 1:1 with FreeType AA.

Only writes inside design/polish-v0.3/. No network access.
Usage: python design/polish-v0.3/render_targets.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # token_dial/
FONT_DIR = ROOT / "assets" / "fonts"
CURRENT_SHOT = ROOT / "evidence" / "firmware" / "device" / "device-current-review.png"

# ---------------------------------------------------------------------------
# Palette / tokens (must match components/app_game_runtime/av_theme.h)
# ---------------------------------------------------------------------------
C = {
    "void": (0, 0, 0),
    "carbon": (20, 23, 26),
    "card": (15, 17, 20),
    "bone": (240, 238, 228),
    "ash": (138, 143, 152),
    "track": (42, 46, 53),
    "signal": (199, 255, 58),
    "caution": (255, 196, 0),
    "critical": (255, 106, 0),
    "over": (255, 46, 76),
    "sync": (77, 232, 255),
    "divider": (39, 43, 50),
    "tick_minor": (69, 76, 86),
    "tick_major": (107, 115, 125),
    "tick_warn": (122, 100, 32),
    "tick_crit": (184, 80, 0),
    "tick_over_minor": (60, 26, 33),
    "tick_over_major": (122, 30, 43),
}

W = H = 480
SAFE = (56, 44, 424, 424)  # x_min, y_min, x_max, y_max (exclusive right/bottom)
CX, CY, RING_R, RING_W = 240.0, 212.0, 146.0, 16.0
ARC_START, ARC_SWEEP = 120.0, 300.0
TICK_R_MINOR, TICK_R_MAJOR, TICK_R_OUT = 156.0, 152.0, 164.0
CAP_R = 8.0  # matches existing firmware CAP_RADIUS=8 (16 px diameter)

FONT_FILES = {
    "display": "Rajdhani-SemiBold.ttf",
    "bold": "Rajdhani-Bold.ttf",
    "mono": "JetBrainsMono-Medium.ttf",
}
_fonts: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}

_X = (np.arange(W, dtype=np.float64) + 0.5)[None, :]
_Y = (np.arange(H, dtype=np.float64) + 0.5)[:, None]
_RR = np.hypot(_X - CX, _Y - CY)
_DEG = np.degrees(np.arctan2(_Y - CY, _X - CX)) % 360.0


def font(face: str, px: int) -> ImageFont.FreeTypeFont:
    key = (face, px)
    if key not in _fonts:
        _fonts[key] = ImageFont.truetype(str(FONT_DIR / FONT_FILES[face]), px)
    return _fonts[key]


def char_advances(face: str, px: int, text: str) -> list[int]:
    f = font(face, px)
    return [int(round(f.getlength(ch))) for ch in text]


def text_width(face: str, px: int, text: str, tracking: int = 0) -> int:
    adv = char_advances(face, px, text)
    if not adv:
        return 0
    return sum(adv) + tracking * (len(adv) - 1)


# ---------------------------------------------------------------------------
# SDF coverage primitives
# ---------------------------------------------------------------------------
def _clip_cov(d: np.ndarray) -> np.ndarray:
    return np.clip(0.5 - d, 0.0, 1.0)


def _sector_ang_cov(deg: np.ndarray, r: np.ndarray, start: float, sweep: float) -> np.ndarray:
    """Convex sector (sweep <= 180) angular coverage with AA edges."""
    cw = (deg - start) % 360.0
    d_start = np.where(cw <= 180.0, r * np.radians(cw), r * np.radians(cw - 360.0))
    diff = (cw - sweep + 180.0) % 360.0 - 180.0
    d_end = r * np.radians(diff)
    return np.clip(0.5 + d_start, 0.0, 1.0) * np.clip(0.5 - d_end, 0.0, 1.0)


def arc_cov(radius: float, width: float, start: float, sweep: float) -> np.ndarray:
    if sweep <= 0.0:
        return np.zeros((H, W))
    if sweep >= 360.0:
        cov_ang = np.ones((H, W))
    elif sweep <= 180.0:
        cov_ang = _sector_ang_cov(_DEG, _RR, start % 360.0, sweep)
    else:
        gap_start = (start + sweep) % 360.0
        gap_sweep = 360.0 - sweep
        cov_ang = 1.0 - _sector_ang_cov(_DEG, _RR, gap_start, gap_sweep)
    cov_rad = _clip_cov(np.abs(_RR - radius) - width / 2.0)
    return cov_rad * cov_ang


def disc_cov(cx: float, cy: float, radius: float) -> np.ndarray:
    r = np.hypot(_X - cx, _Y - cy)
    return _clip_cov(r - radius)


def capsule_cov(x0: float, y0: float, x1: float, y1: float, width: float) -> np.ndarray:
    dx, dy = x1 - x0, y1 - y0
    denom = dx * dx + dy * dy
    if denom <= 1e-12:
        r = np.hypot(_X - x0, _Y - y0)
        return _clip_cov(r - width / 2.0)
    t = np.clip(((_X - x0) * dx + (_Y - y0) * dy) / denom, 0.0, 1.0)
    d = np.hypot(_X - (x0 + t * dx), _Y - (y0 + t * dy))
    return _clip_cov(d - width / 2.0)


def round_rect_sdf(x: float, y: float, w: float, h: float, r: float) -> np.ndarray:
    r = min(r, w / 2.0, h / 2.0)
    qx = np.abs(_X - (x + w / 2.0)) - (w / 2.0 - r)
    qy = np.abs(_Y - (y + h / 2.0)) - (h / 2.0 - r)
    outside = np.hypot(np.maximum(qx, 0.0), np.maximum(qy, 0.0))
    inside = np.minimum(np.maximum(qx, qy), 0.0)
    return outside + inside - r


def rr_fill_cov(x: float, y: float, w: float, h: float, r: float) -> np.ndarray:
    return _clip_cov(round_rect_sdf(x, y, w, h, r))


def rr_stroke_cov(x: float, y: float, w: float, h: float, r: float, thickness: float) -> np.ndarray:
    d = round_rect_sdf(x, y, w, h, r)
    outer = np.clip(0.5 - d, 0.0, 1.0)
    inner = np.clip(0.5 - (d + thickness), 0.0, 1.0)
    return np.clip(outer - inner, 0.0, 1.0)


def rect_cov(x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    return ((_X >= x0) & (_X <= x1) & (_Y >= y0) & (_Y <= y1)).astype(np.float64)


def stripe_cov(spacing: float = 8.0, thickness: float = 2.5) -> np.ndarray:
    """/ direction 45-degree diagonal stripes (x + y = const)."""
    u = (_X + _Y) / math.sqrt(2.0)
    f = np.mod(u, spacing)
    d = np.minimum(f, spacing - f) - thickness / 2.0
    return _clip_cov(d)


# ---------------------------------------------------------------------------
# Screen canvas: compositing + audit records
# ---------------------------------------------------------------------------
class Screen:
    def __init__(self, name: str):
        self.name = name
        self.rgb = np.zeros((H, W, 3), dtype=np.float64)
        self.records: list[dict] = []
        self.marks: list[dict] = []  # non-text shapes of interest
        self.geometry: dict = {}
        self.checks: dict[str, bool] = {}
        self.exceptions: list[str] = []
        self._text_cover = np.zeros((H, W), dtype=bool)

    def blend(self, cov: np.ndarray, color: tuple[int, int, int]) -> None:
        col = np.asarray(color, dtype=np.float64)
        self.rgb += cov[..., None] * (col - self.rgb)

    def rect(self, x: float, y: float, w: float, h: float, r: float, fill, stroke=None, stroke_w: float = 1.0):
        if fill is not None:
            self.blend(rr_fill_cov(x, y, w, h, r), fill)
        if stroke is not None:
            self.blend(rr_stroke_cov(x, y, w, h, r, stroke_w), stroke)

    def arrow(self, x0: float, x1: float, yc: float, width: float, color, name: str = "arrow") -> None:
        tip = x1
        head_x = x1 - 7.0
        head_dy = 5.5
        cov = np.maximum.reduce([
            capsule_cov(x0 + 1.0, yc, tip - 0.5, yc, width),
            capsule_cov(tip, yc, head_x, yc - head_dy, width),
            capsule_cov(tip, yc, head_x, yc + head_dy, width),
        ])
        self.blend(cov, color)
        self._record_mask(cov, name, "arrow", None, None, color)

    def text(self, face: str, px: int, text: str, x: int, y_top: int, color: str,
             tracking: int = 0, align: str = "left", ref: float | int | None = None,
             name: str = "text") -> int:
        """Draw text at y_top line-box top (FreeType AA 1:1). Returns logical width."""
        adv = char_advances(face, px, text)
        width = sum(adv) + tracking * max(0, len(adv) - 1)
        if align == "center":
            assert ref is not None
            x = int(round(float(ref) - width / 2.0))
        elif align == "right":
            assert ref is not None
            x = int(ref) - width
        mask = Image.new("L", (W, H), 0)
        draw = ImageDraw.Draw(mask)
        f = font(face, px)
        cursor = x
        for i, ch in enumerate(text):
            draw.text((cursor, y_top), ch, font=f, fill=255)
            cursor += adv[i] + tracking
        arr = np.asarray(mask, dtype=np.float64) / 255.0
        col = C[color] if isinstance(color, str) else color
        self.blend(arr, col)
        self._text_cover |= arr > 0.02
        bbox = mask.getbbox()
        line_h = f.getbbox("Hg")[3] - min(0, f.getbbox("Hg")[1])
        self.records.append({
            "name": name,
            "kind": "text",
            "text": text,
            "face": face,
            "px": px,
            "tracking": tracking,
            "color": color if isinstance(color, str) else "#%02X%02X%02X" % col,
            "align": align,
            "x": x,
            "y_top": y_top,
            "width": width,
            "line_box": [x, y_top, x + width, y_top + line_h],
            "ink_bbox": list(bbox) if bbox else None,
        })
        return width

    def _record_mask(self, cov: np.ndarray, name: str, kind: str, text, px, color) -> None:
        ys, xs = np.where(cov > 0.02)
        if len(xs):
            bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
        else:
            bbox = None
        self.records.append({
            "name": name, "kind": kind, "text": text, "px": px,
            "color": color if isinstance(color, str) else "#%02X%02X%02X" % color,
            "ink_bbox": bbox,
        })

    def mark_bbox(self, name: str, kind: str, bbox: list[float], **extra) -> None:
        self.marks.append({"name": name, "kind": kind, "bbox": [round(float(v), 1) for v in bbox], **extra})

    def image(self) -> Image.Image:
        arr = np.clip(np.rint(self.rgb), 0, 255).astype(np.uint8)
        return Image.fromarray(arr, "RGB")


# ---------------------------------------------------------------------------
# Shared components
# ---------------------------------------------------------------------------
def draw_topbar(s: Screen) -> None:
    # y_top=38 -> Mono 18 letters ink y 44..57 (baseline 57); slashes dip 42..59.
    # Digits end at x<=232; ring outer top nearby is y>=60.8 at x=211..232,
    # so the topbar keeps >=3.8 px clearance from the ring band.
    s.text("mono", 18, "TOKEN DIAL // 01", 56, 38, "bone", tracking=0, name="topbar_title")
    w = s.text("mono", 18, "DEMO", 0, 38, "sync", tracking=0, align="right", ref=424, name="topbar_demo")
    demo_x = 424 - w
    dot_x, dot_y = demo_x - 12.0, 51.0
    s.blend(disc_cov(dot_x, dot_y, 4.0), C["sync"])
    s.mark_bbox("topbar_dot", "disc", [dot_x - 4, dot_y - 4, dot_x + 4, dot_y + 4], color="sync", r=4)


def draw_ticks(s: Screen, style: str) -> None:
    if style == "normal":
        c_minor, c_major, double = C["tick_minor"], C["tick_major"], False
    elif style == "warn":
        c_minor, c_major, double = C["tick_warn"], C["caution"], False
    elif style == "crit":
        c_minor, c_major, double = C["tick_crit"], C["critical"], True
    elif style == "over":
        c_minor, c_major, double = C["tick_over_minor"], C["tick_over_major"], False
    else:
        raise ValueError(style)
    for deg in range(0, 360, 15):
        if 60 <= deg <= 120 or deg in (255, 285):
            continue
        major = deg in (0, 90, 180, 270)
        r0 = TICK_R_MAJOR if major else TICK_R_MINOR
        color = c_major if major else c_minor
        a = math.radians(deg)
        ux, uy = math.cos(a), math.sin(a)
        tx, ty = -uy, ux
        for off in ((-2.0, 2.0) if double else (0.0,)):
            p0 = (CX + ux * r0 + tx * off, CY + uy * r0 + ty * off)
            p1 = (CX + ux * TICK_R_OUT + tx * off, CY + uy * TICK_R_OUT + ty * off)
            s.blend(capsule_cov(p0[0], p0[1], p1[0], p1[1], 2.0), color)


def draw_chip(s: Screen, cx: float, y0: float, label: str, style: str, name: str = "chip") -> tuple[int, int, int, int]:
    """Status capsule: height 40, R20, Rajdhani SemiBold 20 / tracking 1."""
    h = 40
    text_w = text_width("display", 20, label, tracking=1)
    w = max(124, text_w + 2 * 22)
    x = int(round(cx - w / 2.0))
    if style == "outline_signal":
        s.rect(x, y0, w, h, 20, C["carbon"], stroke=C["signal"], stroke_w=2.0)
        tcol = "signal"
    elif style == "filled_caution":
        s.rect(x, y0, w, h, 20, C["caution"])
        tcol = "void"
    elif style == "filled_critical":
        s.rect(x, y0, w, h, 20, C["critical"])
        tcol = "void"
    elif style == "filled_over":
        s.rect(x, y0, w, h, 20, C["over"])
        tcol = "void"
    else:
        raise ValueError(style)
    text_y = int(round(y0 + h / 2.0 - 12.5))  # Rajdhani 20 ink bbox y 6..19
    s.text("display", 20, label, int(round(cx)), text_y, tcol, tracking=1, align="center", ref=cx, name=name)
    s.mark_bbox(name + "_box", "round_rect", [x, y0, x + w, y0 + h], radius=20, style=style, label=label)
    return x, int(y0), w, h


def draw_reset_line(s: Screen, x: int, y_top: int, px: int, label: str, clock: str,
                    target: str | None, arrow_w: int, gap: int, name: str) -> int:
    """RESET label (ash) + countdown + vector arrow + target clock (bone)."""
    left_txt = f"{label} {clock}"
    w_left = text_width("display", px, left_txt)
    w_label = text_width("display", px, label)
    w_target = text_width("display", px, target) if target else 0
    total = w_left + ((gap + arrow_w + gap + w_target) if target else 0)
    s.text("display", px, label, x, y_top, "ash", name=name + "_label")
    s.text("display", px, " " + clock, x + w_label, y_top, "bone", name=name + "_clock")
    if target:
        ax0 = x + w_left + gap
        ax1 = ax0 + arrow_w
        yc = y_top + (px * 0.5 + 2.5)  # optical middle of Rajdhani digits
        s.arrow(ax0, ax1, yc, max(2.0, px * 0.092), C["bone"], name=name + "_arrow")
        s.text("display", px, target, x + w_left + gap + arrow_w + gap, y_top, "bone",
               name=name + "_target")
    s.mark_bbox(name + "_segment", "reset_line", [x, y_top, x + total, y_top + px], px=px)
    return total


# ---------------------------------------------------------------------------
# Main screen
# ---------------------------------------------------------------------------
MAIN_STATES = {
    "normal": dict(
        digits="64", pct=64, pct_color="signal", digit_color="bone",
        eta="OUT ≈ 23m", eta_color="bone",
        chip="CRUISE", chip_style="outline_signal",
        subtext=None, subtext_color=None,
        arc_color="bone", hatch_mode=False, ticks="normal", cap=True,
        clock="02:14:08", target="22:40",
    ),
    "warn80": dict(
        digits="20", pct=20, pct_color="caution", digit_color="bone",
        eta="OUT ≈ 28m", eta_color="caution",
        chip="EASE OFF", chip_style="filled_caution",
        subtext="Keep some in reserve.", subtext_color="caution",
        arc_color="caution", hatch_mode=True, ticks="warn", cap=True,
        clock="02:14:08", target="22:40",
    ),
    "crit95": dict(
        digits="5", pct=5, pct_color="critical", digit_color="bone",
        eta="OUT ≈ 7m", eta_color="critical",
        chip="WRAP UP", chip_style="filled_critical",
        subtext="Hold the big push.", subtext_color="critical",
        arc_color="critical", hatch_mode=True, ticks="crit", cap=True,
        clock="00:18:08", target="20:44",
    ),
    "over": dict(
        digits="0", pct=0, pct_color="over", digit_color="over",
        eta="OVER +4%", eta_color="over",
        chip="HOLD", chip_style="filled_over",
        subtext=None, subtext_color=None,
        arc_color="over", hatch_mode="full", ticks="over", cap=False,
        clock="02:14:08", target="22:40",
    ),
}


def draw_main(state_key: str) -> Screen:
    cfg = MAIN_STATES[state_key]
    s = Screen(f"main_{state_key}")

    # ---- Ring: ticks -> track -> active arc (+ hatch) -> signal cap ----
    draw_ticks(s, cfg["ticks"])
    s.blend(arc_cov(RING_R, RING_W, ARC_START, ARC_SWEEP), C["track"])

    sweep_deg = cfg["pct"] * (ARC_SWEEP / 100.0)
    arc_color = C[cfg["arc_color"]]
    stripes = stripe_cov(8.0, 2.5)
    if cfg["hatch_mode"] == "full":
        cov_arc = arc_cov(RING_R, RING_W, ARC_START, ARC_SWEEP)
        cov_hatch = cov_arc * stripes
        s.blend(cov_hatch, C["void"])
        s.blend(np.clip(cov_arc - cov_hatch, 0.0, 1.0), arc_color)
    else:
        cov_arc = arc_cov(RING_R, RING_W, ARC_START, sweep_deg)
        if cfg["hatch_mode"]:
            cov_hatch = cov_arc * stripes
            s.blend(cov_hatch, C["void"])
            s.blend(np.clip(cov_arc - cov_hatch, 0.0, 1.0), arc_color)
        else:
            s.blend(cov_arc, arc_color)

    ring_band = arc_cov(RING_R, RING_W, ARC_START, ARC_SWEEP)
    cap_center = None
    if cfg["cap"] and sweep_deg > 0.5:
        end_a = math.radians(ARC_START + sweep_deg)
        cap_center = (CX + math.cos(end_a) * RING_R, CY + math.sin(end_a) * RING_R)
        s.blend(disc_cov(cap_center[0], cap_center[1], CAP_R), C["signal"])
    s.geometry.update({
        "ring": {"cx": CX, "cy": CY, "r": RING_R, "width": RING_W,
                 "start_deg": ARC_START, "sweep_deg": ARC_SWEEP,
                 "active_start_deg": ARC_START, "active_sweep_deg": sweep_deg,
                 "active_end_deg": (ARC_START + sweep_deg) % 360.0,
                 "arc_color": cfg["arc_color"], "hatch": cfg["hatch_mode"]},
        "cap": ({"x": round(cap_center[0], 2), "y": round(cap_center[1], 2), "r": CAP_R, "color": "signal"}
                if cap_center else None),
    })

    # ---- Top bar ----
    draw_topbar(s)

    # ---- Inside ring ----
    s.text("mono", 16, "CLAUDE CODE · 5H", 240, 106, "ash", tracking=1,
           align="center", ref=240, name="provider")

    # Hero digits + % on shared bottom (ink bottom y=213)
    num_w = text_width("bold", 112, cfg["digits"])
    pct_w = text_width("bold", 40, "%")
    gap = 8
    total = num_w + gap + pct_w
    hx = int(round(240 - total / 2.0))
    s.text("bold", 112, cfg["digits"], hx, 108, cfg["digit_color"], name="hero_digits")
    s.text("bold", 40, "%", hx + num_w + gap, 175, cfg["pct_color"], name="hero_percent")

    s.text("mono", 14, "LEFT", 240, 218, "ash", tracking=2, align="center", ref=240, name="left_label")
    s.text("display", 30, cfg["eta"], 240, 235, cfg["eta_color"], align="center", ref=240, name="eta")

    chip_box = draw_chip(s, 240.0, 267.0, cfg["chip"], cfg["chip_style"])

    if cfg["subtext"]:
        s.text("mono", 13, cfg["subtext"], 240, 348, cfg["subtext_color"],
               align="center", ref=240, name="subtext")

    # ---- Reset row (below ring, clear of arc ends y=345.4) ----
    px_reset = 24
    label = "RESET"
    w_left = text_width("display", px_reset, f"{label} {cfg['clock']}")
    w_target = text_width("display", px_reset, cfg["target"])
    arrow_w, a_gap = 22, 10
    total = w_left + a_gap + arrow_w + a_gap + w_target
    rx = int(round(240 - total / 2.0))
    draw_reset_line(s, rx, 364, px_reset, label, cfg["clock"], cfg["target"], arrow_w, a_gap, "reset")

    # ---- WK row: 10 x (18x14, R2, gap 4) ----
    seg_w, seg_h, seg_gap, nseg = 18, 14, 4, 10
    wk_w = text_width("mono", 16, "WK")
    bar_w = nseg * seg_w + (nseg - 1) * seg_gap
    val_txt = "41% · MON 00:00"
    val_w = text_width("mono", 16, val_txt)
    g1, g2 = 10, 12
    row_w = wk_w + g1 + bar_w + g2 + val_w
    x0 = int(round(240 - row_w / 2.0))
    wk_y_text = 396
    bar_y = 400  # text ink 401..413 (center 407), bar center 407
    s.text("mono", 16, "WK", x0, wk_y_text, "ash", name="wk_label")
    bx = x0 + wk_w + g1
    pct = 41
    bar_track = np.zeros((H, W))
    bar_fill = np.zeros((H, W))
    for i in range(nseg):
        sx = bx + i * (seg_w + seg_gap)
        bar_track = np.maximum(bar_track, rr_fill_cov(sx, bar_y, seg_w, seg_h, 2.0))
        bar_fill = np.maximum(bar_fill, rr_fill_cov(sx, bar_y, seg_w, seg_h, 2.0))
    # clip fill to remaining fraction (4 full + 10% of 5th segment)
    scaled = pct * nseg / 100.0
    full = int(scaled)
    frac = scaled - full
    fill_mask = np.zeros((H, W))
    for i in range(full):
        sx = bx + i * (seg_w + seg_gap)
        fill_mask = np.maximum(fill_mask, rect_cov(sx, bar_y, sx + seg_w, bar_y + seg_h))
    if full < nseg and frac > 0:
        nub_w = max(2.0, round(seg_w * frac))
        sx = bx + full * (seg_w + seg_gap)
        nub = rr_fill_cov(sx, bar_y, nub_w, seg_h, min(2.0, nub_w / 2.0))
        fill_mask = np.maximum(fill_mask, nub * (rr_fill_cov(sx, bar_y, seg_w, seg_h, 2.0) > 0.5))
    bar_fill = np.minimum(bar_fill, fill_mask)
    s.blend(bar_track, C["track"])
    s.blend(bar_fill, C["bone"])
    s.mark_bbox("week_bar", "segments", [bx, bar_y, bx + bar_w, bar_y + seg_h],
                segs=nseg, seg_w=seg_w, seg_h=seg_h, gap=seg_gap, filled_pct=pct)
    s.text("mono", 16, val_txt, bx + bar_w + g2, wk_y_text, "bone", name="wk_value")

    # ---- Hint ----
    s.text("mono", 12, "TAP: STATE  ·  SWIPE: SOURCE", 240, 440, "ash", tracking=1,
           align="center", ref=240, name="hint")

    # ---- Audit ----
    overlaps = int(np.sum(s._text_cover & (ring_band > 0.5)))
    s.checks["text_clears_ring_band"] = overlaps == 0
    s.geometry.update({
        "text_ring_overlap_px": overlaps,
        "chip": {"x": chip_box[0], "y": chip_box[1], "w": chip_box[2], "h": chip_box[3],
                 "style": cfg["chip_style"], "label": cfg["chip"]},
        "week_row": {"x0": x0, "x1": x0 + row_w, "width": row_w, "bar_x": bx,
                     "bar_w": bar_w, "value_x": bx + bar_w + g2},
        "reset_row": {"x0": rx, "width": total, "y_top": 364, "px": 24},
        "hero": {"x": hx, "num_w": num_w, "pct_x": hx + num_w + gap, "pct_w": pct_w,
                 "y_top": 108, "ink_top": 140, "ink_bottom": 213},
        "hint": {"y_top": 440, "y_ink": [444, 453]},
    })
    s.exceptions.append("WK row x=36..444 exceeds 56..424 safe area by 20 px/side (brief: 10x 18x14 segments + Mono 16)")
    s.exceptions.append("Bottom hint ink y=444..453 sits below y=424 safe content area (non-interactive caption)")
    s.exceptions.append("Topbar '//' slashes ink y=42..59 (letters y=44..57, baseline 57); 2 px above y_min=44 is decorative only and clears ring by >=3.8 px")
    return s


# ---------------------------------------------------------------------------
# PULSE detail screen
# ---------------------------------------------------------------------------
def draw_pulse() -> Screen:
    s = Screen("pulse")
    draw_topbar(s)

    # Title + provider
    s.text("bold", 48, "PULSE", 56, 76, "bone", name="title")
    s.text("mono", 16, "CLAUDE CODE", 424, 94, "ash", tracking=2, align="right", ref=424, name="provider")
    # Divider hairline
    s.blend(rect_cov(56, 137, 424, 138), C["divider"])
    s.mark_bbox("divider", "rect", [56, 137, 424, 138], color="divider")

    # Hero: LEFT 64% + chip + ETA
    s.text("mono", 14, "LEFT", 56, 146, "ash", tracking=2, name="left_label")
    num_w = text_width("bold", 104, "64")
    pct_w = text_width("bold", 36, "%")
    gap = 8
    hx = 56
    s.text("bold", 104, "64", hx, 144, "bone", name="hero_digits")
    s.text("bold", 36, "%", hx + num_w + gap, 207, "signal", name="hero_percent")

    # Right column: chip + ETA right-aligned at 408 (card inner edge)
    chip_w = max(124, text_width("display", 20, "CRUISE", tracking=1) + 44)
    chip_x = 408 - chip_w
    s.rect(chip_x, 158, chip_w, 40, 20, C["carbon"], stroke=C["signal"], stroke_w=2.0)
    s.text("display", 20, "CRUISE", int(round(chip_x + chip_w / 2.0)), 165, "signal",
           tracking=1, align="center", ref=chip_x + chip_w / 2.0, name="chip")
    s.mark_bbox("chip_box", "round_rect", [chip_x, 158, 408, 198], radius=20,
                style="outline_signal", label="CRUISE")
    s.text("display", 30, "OUT ≈ 23m", 408, 207, "bone", align="right", ref=408, name="eta")

    # Cards
    cards = [
        dict(name="card_5h", x=56, y=258, w=368, h=64,
             label="5H WINDOW", clock="02:14:08", target="22:40", pct="64",
             line1_y=269, line2_y=292, pct_y=265, pctsign_y=282),
        dict(name="card_wk", x=56, y=330, w=368, h=64,
             label="WK WINDOW", clock="MON 00:00", target=None, pct="41",
             line1_y=341, line2_y=364, pct_y=337, pctsign_y=354),
    ]
    card_boxes = []
    for c in cards:
        s.rect(c["x"], c["y"], c["w"], c["h"], 8, C["card"], stroke=C["track"], stroke_w=1.0)
        s.text("mono", 16, c["label"], 74, c["line1_y"], "ash", tracking=1, name=c["name"] + "_label")
        if c["target"]:
            draw_reset_line(s, 74, c["line2_y"], 22, "RESET", c["clock"], c["target"], 18, 7, c["name"] + "_reset")
        else:
            w = text_width("display", 22, f"RESET {c['clock']}")
            s.text("display", 22, "RESET", 74, c["line2_y"], "ash", name=c["name"] + "_reset_label")
            w_lab = text_width("display", 22, "RESET")
            s.text("display", 22, " " + c["clock"], 74 + w_lab, c["line2_y"], "bone", name=c["name"] + "_reset_clock")
            s.mark_bbox(c["name"] + "_reset_segment", "reset_line", [74, c["line2_y"], 74 + w, c["line2_y"] + 22], px=22)
        w_num = text_width("bold", 40, c["pct"])
        w_sign = text_width("bold", 22, "%")
        g = 3
        total = w_num + g + w_sign
        px0 = 408 - total
        s.text("bold", 40, c["pct"], px0, c["pct_y"], "bone", name=c["name"] + "_pct")
        s.text("bold", 22, "%", px0 + w_num + g, c["pctsign_y"], "signal", name=c["name"] + "_pctsign")
        bbox = [c["x"], c["y"], c["x"] + c["w"], c["y"] + c["h"]]
        card_boxes.append(bbox)
        s.mark_bbox(c["name"], "round_rect", bbox, radius=8, fill="card", stroke="track")
    s.geometry.update({
        "header": {"title": "PULSE", "title_y_top": 76, "provider_right": 424},
        "divider": {"y": 137, "x": [56, 424]},
        "hero": {"hx": hx, "num_w": num_w, "pct_x": hx + num_w + gap, "pct_w": pct_w,
                 "ink_top": 174, "ink_bottom": 241},
        "chip": {"x": chip_x, "y": 158, "w": chip_w, "h": 40},
        "cards": cards,
        "hint": {"y_top": 440, "y_ink": [444, 453]},
    })
    # Footer hint
    s.text("mono", 12, "LONG PRESS: BACK", 240, 440, "ash", tracking=1,
           align="center", ref=240, name="hint")

    # Audit: text inside cards
    ok_cards = True
    for r in s.records:
        if r["kind"] != "text" or not r["ink_bbox"]:
            continue
        nm = r["name"]
        if nm.startswith("card_5h_"):
            b = card_boxes[0]
        elif nm.startswith("card_wk_"):
            b = card_boxes[1]
        else:
            continue
        ib = r["ink_bbox"]
        if not (ib[0] >= b[0] + 8 and ib[1] >= b[1] + 6 and ib[2] <= b[2] - 8 and ib[3] <= b[3] - 4):
            ok_cards = False
    s.checks["card_text_inside_cards"] = ok_cards
    s.exceptions.append("Bottom hint ink y=444..453 sits below y=424 safe content area (non-interactive caption)")
    s.exceptions.append("Topbar '//' slashes ink y=42..59 (letters y=44..57, baseline 57); 2 px above y_min=44 is decorative only")
    return s


# ---------------------------------------------------------------------------
# COMMAND DECK hub screen
# ---------------------------------------------------------------------------
HUB_ROWS = [
    ("01", "DISPLAY", "AUTO 60s"),
    ("02", "SOUND", "OFF"),
    ("03", "HAPTICS", "STD"),
    ("04", "FOCUS", "DND 22-08"),
    ("05", "SYSTEM", "LANG EN"),
    ("06", "PAIR DEVICE", "UNPAIRED"),
]


def draw_hub(selected: int = 0) -> Screen:
    s = Screen("hub")
    s.text("bold", 36, "COMMAND DECK", 28, 42, "bone", name="title")
    s.text("mono", 14, "01 / 06", 452, 52, "ash", tracking=1, align="right", ref=452, name="page_counter")
    row_x, row_w, row_h, gap = 28, 424, 52, 8
    y = 92
    row_boxes = []
    for i, (idx, label, summary) in enumerate(HUB_ROWS):
        sel = i == selected
        s.rect(row_x, y, row_w, row_h, 8, C["carbon"],
               stroke=C["signal"] if sel else C["track"], stroke_w=2.0 if sel else 1.0)
        if sel:
            s.rect(40, y + 12, 4, 28, 2, C["bone"])
        s.text("mono", 14, idx, 56, y + 16, "signal" if sel else "ash", name=f"row{i+1}_index")
        s.text("display", 24, label, 86, y + 10, "signal" if sel else "bone", name=f"row{i+1}_label")
        s.text("mono", 14, summary, 436, y + 16, "bone" if sel else "ash",
               align="right", ref=436, name=f"row{i+1}_summary")
        bbox = [row_x, y, row_x + row_w, y + row_h]
        row_boxes.append(bbox)
        s.mark_bbox(f"row{i+1}", "round_rect", bbox, radius=8, selected=sel,
                    stroke="signal" if sel else "track")
        y += row_h + gap
    s.text("mono", 12, "TAP: SELECT · SWIPE UP: BACK", 240, 450, "ash", tracking=1,
           align="center", ref=240, name="hint")
    s.geometry.update({
        "title": {"x": 28, "y_top": 42, "ink_y": [53, 76]},
        "rows": [{"i": i + 1, "index": r[0], "label": r[1], "summary": r[2], "box": row_boxes[i]}
                 for i, r in enumerate(HUB_ROWS)],
        "row_geometry": {"x": row_x, "w": row_w, "h": row_h, "gap": gap, "radius": 8,
                         "first_y": 92, "pitch": row_h + gap},
        "selected": selected,
        "hint": {"y_top": 450, "y_ink": [454, 463]},
    })
    # Audit: text inside rows
    ok_rows = True
    for r in s.records:
        if r["kind"] != "text" or not r["ink_bbox"] or not r["name"].startswith("row"):
            continue
        idx = int(r["name"].split("_")[0][3:]) - 1
        b = row_boxes[idx]
        ib = r["ink_bbox"]
        if not (ib[0] >= b[0] + 8 and ib[1] >= b[1] + 6 and ib[2] <= b[2] - 8 and ib[3] <= b[3] - 6):
            ok_rows = False
    s.checks["row_text_inside_rows"] = ok_rows
    s.exceptions.append("HUB rows use x=28..452 (28 px margins) per POLISH_V0.3 contract, wider than 56..424 safe area")
    s.exceptions.append("Bottom hint ink y=454..463 sits below y=424 safe content area (non-interactive caption)")
    s.exceptions.append("Topbar not drawn on HUB: title COMMAND DECK at x=28..264 replaces it (saves vertical space for 6x52 px rows)")
    return s


# ---------------------------------------------------------------------------
# Metrics + audit + main
# ---------------------------------------------------------------------------
PALETTE_FOR_METRICS = np.array([
    C["void"], C["carbon"], C["card"], C["track"], C["bone"], C["ash"],
    C["signal"], C["caution"], C["critical"], C["over"], C["sync"],
    C["divider"], C["tick_minor"], C["tick_major"], C["tick_warn"], C["tick_crit"],
    C["tick_over_minor"], C["tick_over_major"], (132, 131, 125), (95, 101, 110),
    (36, 41, 48), (52, 58, 66),
], dtype=np.float64)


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
    flat = rgb.reshape(-1, 3)
    dist = np.min(np.linalg.norm(flat[:, None, :] - PALETTE_FOR_METRICS[None, :, :], axis=2), axis=1)
    return {
        "file": path.name,
        "size": [w, h],
        "unique_colors": unique_colors,
        "nonblack_ratio": round(nonblack_ratio, 5),
        "luma_mean": round(float(luma.mean()), 3),
        "edge_gradient_mean": round(float(grad.mean()), 3),
        "edge_gradient_p95": round(float(np.percentile(grad, 95)), 3),
        "edge_gradient_p99": round(float(np.percentile(grad, 99)), 3),
        # Pixels farther than 24 RGB units from every flat palette color are
        # alpha/AA coverage blends (0.0 = fully hard-edged 1-bit/palette art).
        "off_palette_blend_ratio": round(float((dist > 24.0).mean()), 5),
        "max_palette_distance": round(float(dist.max()), 1),
    }


def audit_screen(s: Screen) -> dict:
    texts = [r for r in s.records if r["ink_bbox"]]
    bounds_ok = all(
        r["ink_bbox"][0] >= 0 and r["ink_bbox"][1] >= 0 and r["ink_bbox"][2] <= W and r["ink_bbox"][3] <= H
        for r in texts
    )
    overlaps = []
    for i in range(len(texts)):
        a = texts[i]["ink_bbox"]
        for j in range(i + 1, len(texts)):
            b = texts[j]["ink_bbox"]
            ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
            iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
            if ix > 0 and iy > 0:
                overlaps.append([texts[i]["name"], texts[j]["name"], ix * iy])
    px_list = [r["px"] for r in texts if r["kind"] == "text" and r["px"]]
    min_px = min(px_list) if px_list else None
    s.checks["all_text_within_canvas"] = bounds_ok
    s.checks["no_text_ink_overlap"] = len(overlaps) == 0
    s.checks["min_font_px_ge_12"] = bool(min_px is not None and min_px >= 12)
    for k, v in s.checks.items():
        if not v:
            raise AssertionError(f"{s.name}: audit check failed: {k}")
    return {
        "screen": s.name,
        "checks": s.checks,
        "min_font_px": min_px,
        "text_overlaps": overlaps,
        "safe_area_exceptions": s.exceptions,
        "geometry": s.geometry,
        "marks": s.marks,
        "texts": [
            {k: r.get(k) for k in ("name", "kind", "text", "face", "px", "tracking", "color", "align", "x", "y_top", "width", "ink_bbox")}
            for r in s.records
        ],
    }


def main() -> None:
    HERE.mkdir(parents=True, exist_ok=True)
    built: list[tuple[str, Screen]] = []
    for key in ("normal", "warn80", "crit95", "over"):
        built.append((f"target_main_{key}_480.png", draw_main(key)))
    built.append(("target_pulse_480.png", draw_pulse()))
    built.append(("target_hub_480.png", draw_hub(0)))

    audits = {}
    metrics = {"generated_by": "design/polish-v0.3/render_targets.py",
               "description": "480x480 design targets vs current device screenshot metrics",
               "device_current": None, "targets": {}}
    if CURRENT_SHOT.exists():
        metrics["device_current"] = image_metrics(CURRENT_SHOT)
    else:
        metrics["device_current"] = {"file": str(CURRENT_SHOT), "error": "not found"}

    for filename, screen in built:
        out = HERE / filename
        screen.image().save(out, "PNG", optimize=True)
        audits[screen.name] = audit_screen(screen)
        metrics["targets"][screen.name] = image_metrics(out)

    metrics["comparison_normal"] = {}
    cur = metrics["device_current"]
    tgt = metrics["targets"].get("main_normal")
    if tgt and "unique_colors" in cur:
        for k in ("unique_colors", "nonblack_ratio", "luma_mean", "edge_gradient_mean",
                  "edge_gradient_p95", "edge_gradient_p99", "off_palette_blend_ratio"):
            metrics["comparison_normal"][k] = {
                "current": cur[k],
                "target": tgt[k],
                "ratio_target_over_current": (round(tgt[k] / cur[k], 3) if cur[k] else None),
            }

    (HERE / "current-metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "layout-audit.json").write_text(json.dumps(audits, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("Generated targets in", HERE)
    for filename, screen in built:
        print(" -", filename, screen.checks)
    print("current:", {k: cur.get(k) for k in ("unique_colors", "nonblack_ratio", "edge_gradient_mean", "edge_gradient_p95")})
    print("normal :", {k: tgt.get(k) for k in ("unique_colors", "nonblack_ratio", "edge_gradient_mean", "edge_gradient_p95")})


if __name__ == "__main__":
    main()
