#!/usr/bin/env python3
"""Token Dial v0.4 (Instrument Grade) visual targets, audit + metrics.

Generates 480x480 1:1 target PNGs with Pillow + NumPy:
  - analytic-coverage SDF shapes (same semantics as firmware av_draw.c),
  - vertical gradient cards + top-edge hairline + soft radial glow
    (mirrors av_draw_round_rect_gradient_v / av_draw_circle_glow),
  - real OFL fonts rendered 1:1 with FreeType AA:
      Rajdhani SemiBold/Bold, JetBrains Mono Medium, Noto Sans SC VF (wght 600).

Only writes inside design/polish-v0.4/. No network access.
Usage: python design/polish-v0.4/render_targets_v04.py
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]  # token_dial/
FONT_DIR = ROOT / "assets" / "fonts"
EVIDENCE_V03 = ROOT / "evidence" / "firmware" / "v0.3" / "final"

# ---------------------------------------------------------------------------
# Palette / tokens (aligned with components/app_game_runtime/av_theme.h)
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
    "dim_bone": (132, 131, 125),
    "week_dim": (95, 101, 110),
}

# v0.4 material tokens (gradient endpoints; 1px top hairline; bar/misc)
MAT = {
    "card_top": (23, 27, 32),
    "card_bot": (12, 14, 17),
    "card_sel_top": (28, 34, 39),
    "card_sel_bot": (14, 16, 19),
    "strip_top": (19, 22, 26),
    "strip_bot": (11, 13, 16),
    "pill_top": (20, 23, 27),
    "pill_bot": (12, 14, 17),
    "hairline": (72, 80, 94),
    "bar_track": (35, 39, 46),
    "tab_active_top": (214, 255, 98),
    "tab_active_bot": (180, 236, 42),
    "chip_outline_top": (25, 29, 34),
    "chip_outline_bot": (13, 15, 18),
    "chip_caution_top": (255, 213, 58),
    "chip_caution_bot": (250, 184, 0),
    "chip_critical_top": (255, 128, 40),
    "chip_critical_bot": (250, 96, 0),
    "chip_over_top": (255, 70, 94),
    "chip_over_bot": (250, 36, 64),
    "lowbat_top": (32, 14, 18),
    "lowbat_bot": (12, 8, 9),
}

W = H = 480
CX, CY, RING_R, RING_W = 240.0, 212.0, 146.0, 16.0
ARC_START, ARC_SWEEP = 120.0, 300.0
CAP_R = 9.0

FONT_FILES = {
    "display": "Rajdhani-SemiBold.ttf",
    "bold": "Rajdhani-Bold.ttf",
    "mono": "JetBrainsMono-Medium.ttf",
}
CJK_FILE = "NotoSansSC-VF.ttf"
CJK_WEIGHT = 500  # matches S2 av_font_data_cjk.c (Noto Sans SC Medium, wght=500)

# Baked sizes (firmware av_font_data_* + v0.4 av_font_data_cjk)
ALLOWED_SIZES = {
    "display": {18, 20, 22, 24, 26, 28, 30, 32, 36, 40, 48, 64},
    "bold": {18, 20, 22, 24, 26, 28, 32, 36, 40, 48, 64, 88, 104, 112},
    "mono": {12, 13, 14, 16, 18, 20},
    "cjk": {12, 13, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36},
}

# Curated non-ASCII strings from av_ui_cjk_strings.txt (S1/S2 contract).
CJK_SOURCE_STRINGS = [
    "亮度", "大字模式", "减弱动效", "息屏显示", "声音", "音量", "提示音", "自适应提示",
    "触觉反馈", "强度", "轻", "标准", "免打扰", "面朝下免打扰", "时段", "语言", "中文",
    "演示电量", "插电", "电源模式", "常亮", "微光", "睡眠", "关于", "配对码", "状态",
    "等待配对", "显示", "触觉", "专注", "系统", "配对设备", "指令舱", "设置", "开", "关",
    "接力", "柔和", "详情", "窗口", "周窗口", "重置", "预计", "令牌", "估算费用", "官方",
    "本地估算", "近 7 天使用峰值", "最高", "次", "本地记录", "仅每日聚合 · 不存提示词",
    "标签", "返回", "剩余", "周", "最近", "峰值", "使用", "暂无记录", "总计", "数据过期",
    "离线", "分钟前", "等待新读数", "分", "周一", "留点余量。", "留把劲，等重置。", "超出",
    "低电量", "请插电", "点击状态", "横滑来源", "点击切换", "切换来源",
    "点击: 状态 · 横滑: 来源", "点击/横滑: 标签", "下滑: 返回", "横滑选择", "点击打开",
    "上滑返回", "上下滑动选行", "点击调整", "长按返回", "点击唤醒", "运行日志", "账本",
    "每日聚合", "不存提示词", "点击打开当前项", "选择来源", "切换标签", "切换行", "选择行",
    "打开当前项", "返回主屏", "调整数值", "等待配对中", "已配对", "演示模式", "官方窗口",
    "本地估算仅账簿", "窗口重置", "重置时间", "已用", "余量", "状态正常", "节奏偏快",
    "即将耗尽", "已触顶", "暂停更新", "当前来源", "清除记录", "设备信息", "版本",
    "关于本机", "隐私", "额度在这里，凭证留在主机。",
]
CJK_ALLOWED_CHARS = set("".join(CJK_SOURCE_STRINGS)) - set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 %:./-"
)
CJK_ALLOWED_CHARS |= set("·–—→←≈●•")  # curated symbol set baked into AV_FACE_CJK
CJK_RUN_RE = re.compile(r"[\u3400-\u9fff]+")

_fonts: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(face: str, px: int) -> ImageFont.FreeTypeFont:
    key = (face, px)
    if key not in _fonts:
        if face == "cjk":
            f = ImageFont.truetype(str(FONT_DIR / CJK_FILE), px)
            f.set_variation_by_axes([CJK_WEIGHT])
        else:
            f = ImageFont.truetype(str(FONT_DIR / FONT_FILES[face]), px)
        _fonts[key] = f
    return _fonts[key]


def char_advances(face: str, px: int, text: str) -> list[int]:
    f = font(face, px)
    return [int(round(f.getlength(ch))) for ch in text]


def text_width(face: str, px: int, text: str, tracking: int = 0) -> int:
    adv = char_advances(face, px, text)
    if not adv:
        return 0
    return sum(adv) + tracking * (len(adv) - 1)


_ink_cache: dict[tuple[str, int, str, int], tuple[int, int, int, int] | None] = {}


def ink_metrics(face: str, px: int, text: str, tracking: int = 0):
    """Ink bbox of text drawn at (0, y_top=0), relative to origin."""
    key = (face, px, text, tracking)
    if key in _ink_cache:
        return _ink_cache[key]
    w = text_width(face, px, text, tracking)
    pad_x, pad_y = 60, 40
    im = Image.new("L", (max(1, w) + 2 * pad_x, px * 3 + 2 * pad_y), 0)
    dr = ImageDraw.Draw(im)
    f = font(face, px)
    cur = pad_x
    adv = char_advances(face, px, text)
    for i, ch in enumerate(text):
        dr.text((cur, pad_y), ch, font=f, fill=255)
        cur += adv[i] + tracking
    bb = im.getbbox()
    if bb is None:
        res = None
    else:
        res = (bb[0] - pad_x, bb[1] - pad_y, bb[2] - pad_x, bb[3] - pad_y)
    _ink_cache[key] = res
    return res


def y_top_center(face: str, px: int, text: str, cy: float, tracking: int = 0) -> int:
    m = ink_metrics(face, px, text, tracking)
    if not m:
        return int(round(cy - px * 0.5))
    return int(round(cy - (m[1] + m[3]) / 2.0))


def y_top_ink_top(face: str, px: int, text: str, top: float, tracking: int = 0) -> int:
    m = ink_metrics(face, px, text, tracking)
    if not m:
        return int(round(top))
    return int(round(top - m[1]))


def y_top_ink_bottom(face: str, px: int, text: str, bottom: float, tracking: int = 0) -> int:
    m = ink_metrics(face, px, text, tracking)
    if not m:
        return int(round(bottom - px * 0.7))
    return int(round(bottom - m[3]))


# ---------------------------------------------------------------------------
# SDF coverage primitives (identical semantics to av_draw.c)
# ---------------------------------------------------------------------------
_X = (np.arange(W, dtype=np.float64) + 0.5)[None, :]
_Y = (np.arange(H, dtype=np.float64) + 0.5)[:, None]
_RR = np.hypot(_X - CX, _Y - CY)
_DEG = np.degrees(np.arctan2(_Y - CY, _X - CX)) % 360.0


def _clip_cov(d: np.ndarray) -> np.ndarray:
    return np.clip(0.5 - d, 0.0, 1.0)


def _sector_ang_cov(deg: np.ndarray, r: np.ndarray, start: float, sweep: float) -> np.ndarray:
    cw = (deg - start) % 360.0
    d_start = np.where(cw <= 180.0, r * np.radians(cw), r * np.radians(cw - 360.0))
    diff = (cw - sweep + 180.0) % 360.0 - 180.0
    d_end = r * np.radians(diff)
    return np.clip(0.5 + d_start, 0.0, 1.0) * np.clip(0.5 - d_end, 0.0, 1.0)


def arc_cov(cx: float, cy: float, radius: float, width: float, start: float, sweep: float) -> np.ndarray:
    if sweep <= 0.0:
        return np.zeros((H, W))
    rr = np.hypot(_X - cx, _Y - cy)
    deg = np.degrees(np.arctan2(_Y - cy, _X - cx)) % 360.0
    if sweep >= 360.0:
        cov_ang = np.ones((H, W))
    elif sweep <= 180.0:
        cov_ang = _sector_ang_cov(deg, rr, start % 360.0, sweep)
    else:
        gap_start = (start + sweep) % 360.0
        gap_sweep = 360.0 - sweep
        cov_ang = 1.0 - _sector_ang_cov(deg, rr, gap_start, gap_sweep)
    cov_rad = _clip_cov(np.abs(rr - radius) - width / 2.0)
    return cov_rad * cov_ang


def disc_cov(cx: float, cy: float, radius: float) -> np.ndarray:
    return _clip_cov(np.hypot(_X - cx, _Y - cy) - radius)


def capsule_cov(x0: float, y0: float, x1: float, y1: float, width: float) -> np.ndarray:
    dx, dy = x1 - x0, y1 - y0
    denom = dx * dx + dy * dy
    if denom <= 1e-12:
        return _clip_cov(np.hypot(_X - x0, _Y - y0) - width / 2.0)
    t = np.clip(((_X - x0) * dx + (_Y - y0) * dy) / denom, 0.0, 1.0)
    d = np.hypot(_X - (x0 + t * dx), _Y - (y0 + t * dy))
    return _clip_cov(d - width / 2.0)


def round_rect_sdf(x: float, y: float, w: float, h: float, r: float) -> np.ndarray:
    r = max(0.0, min(r, w / 2.0, h / 2.0))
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
    u = (_X + _Y) / math.sqrt(2.0)
    f = np.mod(u, spacing)
    d = np.minimum(f, spacing - f) - thickness / 2.0
    return _clip_cov(d)


def glow_cov(cx: float, cy: float, radius: float, halo_radius: float) -> np.ndarray:
    """Mirror av_draw_circle_glow: full inside radius, (1-u)^2 fade to halo."""
    d = np.hypot(_X - cx, _Y - cy)
    cov = np.zeros((H, W), dtype=np.float64)
    if halo_radius <= radius + 1e-4:
        return _clip_cov(d - radius)
    cov[d <= radius] = 1.0
    m = (d > radius) & (d < halo_radius)
    u = (d[m] - radius) / (halo_radius - radius)
    cov[m] = (1.0 - u) ** 2
    return cov


def rel_lum(col) -> float:
    c = np.asarray(col, dtype=np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return float(0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2])


def contrast_ratio(a, b) -> float:
    la, lb = rel_lum(a), rel_lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------------------
# Screen canvas: compositing + audit records
# ---------------------------------------------------------------------------
class Screen:
    def __init__(self, name: str, title: str):
        self.name = name
        self.title = title
        self.rgb = np.zeros((H, W, 3), dtype=np.float64)
        self.records: list[dict] = []
        self.marks: list[dict] = []
        self.boxes: dict[str, dict] = {}
        self.geometry: dict = {}
        self.checks: dict[str, bool] = {}
        self.meta: dict = {}
        self._text_cover = np.zeros((H, W), dtype=bool)
        self._all_glyph_cover = np.zeros((H, W), dtype=bool)

    # -- compositing ---------------------------------------------------------
    def blend(self, cov: np.ndarray, color, alpha: float = 1.0) -> None:
        col = np.asarray(color, dtype=np.float64)
        a = np.clip(cov * alpha, 0.0, 1.0)
        self.rgb += a[..., None] * (col - self.rgb)

    def fill_rr(self, x, y, w, h, r, color, alpha=1.0):
        self.blend(rr_fill_cov(x, y, w, h, r), color, alpha)

    def gradient_rr(self, x, y, w, h, r, top, bottom, alpha=1.0):
        cov = rr_fill_cov(x, y, w, h, r)
        t = np.clip((_Y - y) / h, 0.0, 1.0)
        top_a = np.asarray(top, dtype=np.float64)
        bot_a = np.asarray(bottom, dtype=np.float64)
        grad = top_a[None, None, :] * (1.0 - t[..., None]) + bot_a[None, None, :] * t[..., None]
        a = np.clip(cov * alpha, 0.0, 1.0)
        self.rgb += a[..., None] * (grad - self.rgb)

    def stroke_rr(self, x, y, w, h, r, thickness, color, alpha=1.0):
        self.blend(rr_stroke_cov(x, y, w, h, r, thickness), color, alpha)

    def hairline(self, x0, x1, y, color, alpha=0.55, width=1.0):
        self.blend(capsule_cov(x0, y, x1, y, width), color, alpha)

    def glow(self, cx, cy, radius, halo, color, alpha):
        self.blend(glow_cov(cx, cy, radius, halo), color, alpha)

    def card(self, x, y, w, h, r, top, bottom, stroke=None, stroke_w=1.0,
             hairline=True, name=None, selected=False, extra=None):
        """Vertical gradient card + optional 1px stroke + 1px top hairline."""
        self.gradient_rr(x, y, w, h, r, top, bottom)
        self.blend(rr_fill_cov(x, y, w, h, r), top, 0.0)  # no-op, keeps API symmetric
        if stroke is not None:
            self.stroke_rr(x, y, w, h, r, stroke_w, stroke)
        if hairline:
            inset = max(r + 2.0, 12.0)
            self.hairline(x + inset, x + w - inset, y + 1.5,
                          MAT["hairline"], alpha=0.55 if not selected else 0.7)
        if name:
            box = [x, y, x + w, y + h]
            self.boxes[name] = {"bbox": box, "radius": r}
            self.mark_bbox(name, "round_rect", box, radius=r,
                           fill="gradient", stroke=stroke, selected=selected, **(extra or {}))

    # -- glyph-like elements -------------------------------------------------
    def arrow(self, x0: float, x1: float, yc: float, width: float, color, name: str) -> None:
        w = x1 - x0
        tip = x1
        head_x = x1 - w * 0.32
        head_dy = w * 0.25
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
        sel = arr > 0.6
        bg_med = np.median(self.rgb[sel], axis=0) if np.any(sel) else np.zeros(3)
        cr = contrast_ratio(col, bg_med)
        self.blend(arr, col)
        self._text_cover |= arr > 0.02
        self._all_glyph_cover |= arr > 0.02
        bbox = mask.getbbox()
        self.records.append({
            "name": name,
            "kind": "text",
            "text": text,
            "face": face,
            "px": px,
            "tracking": tracking,
            "color": color if isinstance(color, str) else "#%02X%02X%02X" % tuple(col),
            "color_rgb": [int(round(v)) for v in col] if not isinstance(col, str) else list(C[color]),
            "align": align,
            "x": x,
            "y_top": y_top,
            "width": width,
            "ink_bbox": list(bbox) if bbox else None,
            "contrast": round(cr, 2),
            "bg_median_rgb": [int(round(v)) for v in bg_med],
        })
        return width

    def text_center_y(self, face: str, px: int, text: str, x: int, cy: float, color: str,
                      tracking: int = 0, align: str = "left", ref: float | int | None = None,
                      name: str = "text") -> int:
        y = y_top_center(face, px, text, cy, tracking)
        return self.text(face, px, text, x, y, color, tracking, align, ref, name)

    def _record_mask(self, cov: np.ndarray, name: str, kind: str, text, px, color) -> None:
        ys, xs = np.where(cov > 0.02)
        bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1] if len(xs) else None
        col = color if isinstance(color, str) else "#%02X%02X%02X" % tuple(color)
        col_rgb = list(C[color]) if isinstance(color, str) else [int(round(v)) for v in color]
        self.records.append({
            "name": name, "kind": kind, "text": text, "px": px,
            "color": col, "color_rgb": col_rgb, "ink_bbox": bbox,
        })

    def mark_bbox(self, name: str, kind: str, bbox: list[float], **extra) -> None:
        self.marks.append({"name": name, "kind": kind,
                           "bbox": [round(float(v), 2) for v in bbox], **extra})

    def rect_mark(self, name: str, x, y, w, h, **extra) -> None:
        self.mark_bbox(name, "rect", [x, y, x + w, y + h], **extra)

    def image(self) -> Image.Image:
        arr = np.clip(np.rint(self.rgb), 0, 255).astype(np.uint8)
        return Image.fromarray(arr, "RGB")


# ---------------------------------------------------------------------------
# Shared components
# ---------------------------------------------------------------------------
def draw_topbar(s: Screen, lang: str = "en", battery=None) -> None:
    """Top bar: brand Mono 16 tr1 at x=34 / y_top=38; DEMO right x=446."""
    y_top = 38
    s.text("mono", 16, "TOKEN DIAL // 01", 34, y_top, "bone", tracking=1, name="topbar_title")
    demo_w = text_width("mono", 16, "DEMO", 1)
    demo_x = 446 - demo_w
    s.text("mono", 16, "DEMO", demo_x, y_top, "sync", tracking=1, name="topbar_demo")
    m = ink_metrics("mono", 16, "DEMO", 1)
    cy = y_top + (m[1] + m[3]) / 2.0
    dot_cx = demo_x - 12.0
    s.blend(disc_cov(dot_cx, cy, 4.5), C["sync"])
    s.mark_bbox("topbar_dot", "disc", [dot_cx - 4.5, cy - 4.5, dot_cx + 4.5, cy + 4.5],
                r=4.5, color="sync")
    s.boxes["_topbar_meta"] = {"title_right": 34 + text_width("mono", 16, "TOKEN DIAL // 01", 1),
                              "dot_cx": dot_cx, "cy": cy, "demo_x": demo_x}
    if battery:
        soc = int(battery["soc"])
        cname = battery["color"]
        txt = f"{soc}%"
        pct_w = text_width("mono", 14, txt, 0)
        right_x = dot_cx - 4.5 - 14.0
        tx = int(round(right_x - pct_w))
        s.text_center_y("mono", 14, txt, tx, cy, cname, tracking=0, name="battery_pct")
        bx1 = tx - 9.0
        bw, bh = 18.0, 11.0
        bx0 = bx1 - bw
        by0 = round(cy - bh / 2.0)
        # body stroke, nub, and low fill (proportional with a 2px minimum nub)
        body = rr_stroke_cov(bx0, by0, bw, bh, 2.5, 1.5)
        s.blend(body, C[cname])
        s.blend(rr_fill_cov(bx0 + bw + 1.0, by0 + 3.0, 3.0, 5.0, 1.0), C[cname])
        inner_w = bw - 6.0
        fw = max(2.0, inner_w * min(100, max(0, soc)) / 100.0)
        s.blend(rr_fill_cov(bx0 + 3.0, by0 + 3.0, fw, bh - 6.0, 1.0), C[cname])
        s.mark_bbox("battery_glyph", "battery", [bx0, by0, bx0 + bw + 4.0, by0 + bh],
                    soc=soc, color=cname)
        s.boxes["_battery_meta"] = {"left": bx0, "right": right_x}


def draw_ticks(s: Screen, style: str = "normal") -> None:
    cols = {
        "normal": (C["tick_minor"], C["tick_major"], False),
        "warn": (C["tick_warn"], C["caution"], False),
        "crit": (C["tick_crit"], C["critical"], True),
        "over": (C["tick_over_minor"], C["tick_over_major"], False),
    }
    c_minor, c_major, double = cols[style]
    for deg in range(0, 360, 15):
        if 60 < deg < 120:
            continue
        major = deg in (0, 90, 180, 270)
        r0 = 155.5 if major else 157.5
        r1 = 165.0 if major else 164.0
        width = 2.4 if major else 2.0
        color = c_major if major else c_minor
        a = math.radians(deg)
        ux, uy = math.cos(a), math.sin(a)
        tx, ty = -uy, ux
        for off in ((-3.0, 3.0) if double else (0.0,)):
            p0 = (CX + ux * r0 + tx * off, CY + uy * r0 + ty * off)
            p1 = (CX + ux * r1 + tx * off, CY + uy * r1 + ty * off)
            s.blend(capsule_cov(p0[0], p0[1], p1[0], p1[1], width), color)


def draw_chip(s: Screen, cx: float, y: float, label: str, style: str, name: str = "chip",
              h: float = 36.0, px: int = 20, min_w: float = 124.0) -> tuple[int, int, int, int]:
    tracking = 1
    tw = text_width("bold", px, label, tracking)
    w = max(min_w, tw + 44.0)
    x = cx - w / 2.0
    r = h / 2.0
    if style == "outline_signal":
        s.gradient_rr(x, y, w, h, r, MAT["chip_outline_top"], MAT["chip_outline_bot"])
        s.stroke_rr(x, y, w, h, r, 2.0, C["signal"])
        s.hairline(x + r, x + w - r, y + 2.0, MAT["hairline"], alpha=0.5)
        tcol = "signal"
    elif style == "filled_caution":
        s.gradient_rr(x, y, w, h, r, MAT["chip_caution_top"], MAT["chip_caution_bot"])
        tcol = "void"
    elif style == "filled_critical":
        s.gradient_rr(x, y, w, h, r, MAT["chip_critical_top"], MAT["chip_critical_bot"])
        tcol = "void"
    elif style == "filled_over":
        s.gradient_rr(x, y, w, h, r, MAT["chip_over_top"], MAT["chip_over_bot"])
        tcol = "void"
    else:
        raise ValueError(style)
    ty = y_top_center("bold", px, label, y + h / 2.0, tracking)
    s.text("bold", px, label, int(round(cx)), ty, tcol, tracking=tracking,
           align="center", ref=cx, name=name)
    s.mark_bbox(name + "_box", "round_rect", [x, y, x + w, y + h], radius=r, style=style, label=label)
    return int(round(x)), int(round(y)), int(round(w)), int(round(h))


def row_mixed(s: Screen, parts: list[dict], name: str, cy: float | None = None,
              cx: float | None = None, x: float | None = None) -> tuple[int, int]:
    """Lay out a horizontal row of text/arrow/gap parts. Returns (x0, x1)."""
    widths = []
    for p in parts:
        if "gap" in p:
            widths.append(float(p["gap"]))
        elif "arrow" in p:
            widths.append(float(p["arrow"]))
        else:
            widths.append(float(text_width(p["face"], p["px"], p["text"], p.get("tracking", 0))))
    total = sum(widths)
    if x is None:
        assert cx is not None
        cur = float(cx) - total / 2.0
    else:
        cur = float(x)
    x0 = cur
    for p, wd in zip(parts, widths):
        if "gap" in p:
            cur += wd
            continue
        if "arrow" in p:
            yc = cy if cy is not None else p["yc"]
            s.arrow(cur, cur + wd, yc, p.get("width", max(2.0, wd * 0.095)),
                    C[p["color"]], p["name"])
            cur += wd
            continue
        yc = cy if cy is not None else p["cy"]
        ty = y_top_center(p["face"], p["px"], p["text"], yc, p.get("tracking", 0))
        s.text(p["face"], p["px"], p["text"], int(round(cur)), ty, p["color"],
               tracking=p.get("tracking", 0), name=p["name"])
        cur += wd
    return int(round(x0)), int(round(x0 + total))


def draw_hint(s: Screen, text: str, lang: str = "en", y_top: int = 442) -> None:
    if lang == "zh":
        s.text("cjk", 13, text, 0, y_top, "ash", tracking=0, align="center", ref=240, name="hint")
    else:
        s.text("mono", 12, text, 0, y_top, "ash", tracking=1, align="center", ref=240, name="hint")


def draw_tabbar(s: Screen, active: int) -> None:
    """PULSE / LEDGER / LOG segmented pill: container x=28..452 y=106..146."""
    x, y, w, h, r = 28, 106, 424, 40, 20
    s.gradient_rr(x, y, w, h, r, MAT["pill_top"], MAT["pill_bot"])
    s.stroke_rr(x, y, w, h, r, 1.0, C["track"])
    pad = 3.0
    seg_w = (w - 2 * pad) / 3.0
    labels = ["PULSE", "LEDGER", "LOG"]
    names = ["tab_pulse", "tab_ledger", "tab_log"]
    for i, label in enumerate(labels):
        sx = x + pad + i * seg_w
        if i == active:
            s.gradient_rr(sx, y + pad, seg_w, h - 2 * pad, (h - 2 * pad) / 2.0,
                          MAT["tab_active_top"], MAT["tab_active_bot"])
            s.hairline(sx + 16, sx + seg_w - 16, y + pad + 2.0, (255, 255, 255), alpha=0.32)
            tcol = "void"
        else:
            tcol = "ash"
        s.text_center_y("bold", 18, label, 0, y + h / 2.0, tcol, tracking=1,
                        align="center", ref=sx + seg_w / 2.0, name=names[i])
    s.boxes["tabbar"] = {"bbox": [x, y, x + w, y + h], "radius": r}
    s.mark_bbox("tabbar", "round_rect", [x, y, x + w, y + h], radius=r, active=active,
                labels=labels)
    s.geometry["tabs"] = {"x": x, "y": y, "w": w, "h": h, "active": active}


def draw_title_row(s: Screen, title: str, lang: str = "en", title_x: int = 28,
                   subtitle: str | None = None, counter: str | None = None) -> None:
    """Title row: ink top ~71, bottom ~95 (Rajdhani Bold 36 / CJK 28)."""
    if lang == "zh":
        y_top = y_top_ink_top("cjk", 28, title, 70.0)
        s.text("cjk", 28, title, title_x, y_top, "bone", tracking=0, name="title")
        m = ink_metrics("cjk", 28, title)
    else:
        y_top = y_top_ink_top("bold", 36, title, 70.0)
        s.text("bold", 36, title, title_x, y_top, "bone", tracking=0, name="title")
        m = ink_metrics("bold", 36, title)
    title_ink_cy = 70.0 + ((m[1] + m[3]) / 2.0 if m else 12.0)
    cur_x = title_x + text_width("cjk" if lang == "zh" else "bold", 28 if lang == "zh" else 36, title)
    if subtitle:
        cur_x += 10
        s.text_center_y("mono", 14, "//", cur_x, title_ink_cy, "ash", tracking=1, name="title_slash")
        cur_x += text_width("mono", 14, "//", 1) + 7
        wsub = s.text_center_y("mono", 14, subtitle, cur_x, title_ink_cy, "ash", tracking=1,
                               name="title_sub")
        cur_x += wsub
    if counter:
        s.text_center_y("mono", 14, counter, 446, title_ink_cy, "ash", tracking=1,
                        align="right", ref=446, name="title_counter")
    s.geometry["title"] = {"text": title, "x": title_x, "ink_cy": round(title_ink_cy, 2),
                           "width": cur_x - title_x}


# ---------------------------------------------------------------------------
# MAIN (ZH / low battery / large type)
# ---------------------------------------------------------------------------
def draw_ring(s: Screen, pct: int, arc_color: str = "bone", style: str = "normal",
              cap: bool = True, glow: bool = True) -> dict:
    draw_ticks(s, style)
    s.blend(arc_cov(CX, CY, RING_R, RING_W, ARC_START, ARC_SWEEP), C["track"])
    sweep = max(0, min(100, pct)) * ARC_SWEEP / 100.0
    if sweep > 0:
        s.blend(arc_cov(CX, CY, RING_R, RING_W, ARC_START, sweep), C[arc_color])
    cap_c = None
    if cap and sweep > 0.5:
        a = math.radians(ARC_START + sweep)
        cap_c = (CX + math.cos(a) * RING_R, CY + math.sin(a) * RING_R)
        if glow:
            s.glow(cap_c[0], cap_c[1], CAP_R, 26.0, C["signal"], 0.30)
            s.mark_bbox("cap_glow", "glow", [cap_c[0] - 26, cap_c[1] - 26, cap_c[0] + 26, cap_c[1] + 26],
                        halo=26, color="signal", alpha=0.30)
        s.blend(disc_cov(cap_c[0], cap_c[1], CAP_R), C["signal"])
        s.mark_bbox("cap", "disc", [cap_c[0] - CAP_R, cap_c[1] - CAP_R,
                                    cap_c[0] + CAP_R, cap_c[1] + CAP_R], r=CAP_R, color="signal")
    ring_band = arc_cov(CX, CY, RING_R, RING_W, ARC_START, ARC_SWEEP) > 0.02
    s.geometry["ring"] = {
        "cx": CX, "cy": CY, "r": RING_R, "width": RING_W,
        "start_deg": ARC_START, "sweep_deg": ARC_SWEEP,
        "active_sweep_deg": sweep, "active_end_deg": (ARC_START + sweep) % 360.0,
        "arc_color": arc_color, "cap": None if cap_c is None else
        {"x": round(cap_c[0], 2), "y": round(cap_c[1], 2), "r": CAP_R},
    }
    return {"ring_band": ring_band}


def draw_main(variant: str) -> Screen:
    names = {"zh": "main_zh", "low_battery": "main_low_battery", "large_type": "main_large_type"}
    s = Screen(names[variant], f"MAIN ({variant})")
    large = variant == "large_type"
    lowbat = variant == "low_battery"
    battery = {"soc": 4, "color": "over"} if lowbat else None
    draw_topbar(s, "zh", battery=battery)

    # ---- Dial ring (unchanged geometry, cap glow added) ----
    ring = draw_ring(s, 64, arc_color="bone", style="normal", cap=True, glow=True)

    # ---- Inside ring ----
    s.text_center_y("mono", 16, "CLAUDE CODE · 5H", 0, 117.5, "ash", tracking=1,
                    align="center", ref=240, name="provider")

    hero_px, pct_px = 112, 40
    num_text = "64"
    num_w = text_width("bold", hero_px, num_text)
    pct_w = text_width("bold", pct_px, "%")
    gap = 8
    total = num_w + gap + pct_w
    hx = int(round(240 - total / 2.0))
    hero_top, hero_bot = 144.0, 217.0
    y_num = y_top_ink_top("bold", hero_px, num_text, hero_top)
    s.text("bold", hero_px, num_text, hx, y_num, "bone", name="hero_digits")
    y_pct = y_top_ink_bottom("bold", pct_px, "%", hero_bot)
    s.text("bold", pct_px, "%", hx + num_w + gap, y_pct, "signal", name="hero_percent")

    # LEFT -> 剩余 (CJK 14)
    s.text_center_y("cjk", 14, "剩余", 0, 230.5, "ash", tracking=2,
                    align="center", ref=240, name="left_label")

    # ETA row: 预计 + ≈ 23 + 分 (mixed faces, ink-center aligned)
    if large:
        eta_parts = [
            {"face": "cjk", "px": 20, "text": "预计", "color": "ash", "tracking": 0, "name": "eta_prefix"},
            {"gap": 8},
            {"face": "display", "px": 36, "text": "≈ 23", "color": "bone", "tracking": 0, "name": "eta_value"},
            {"gap": 3},
            {"face": "cjk", "px": 24, "text": "分", "color": "bone", "tracking": 0, "name": "eta_unit"},
        ]
        row_mixed(s, eta_parts, "eta", cy=258.0, cx=240.0)
        chip_y, chip_h, chip_px, chip_style = 276, 42, 22, "outline_signal"
    else:
        eta_parts = [
            {"face": "cjk", "px": 18, "text": "预计", "color": "ash", "tracking": 0, "name": "eta_prefix"},
            {"gap": 8},
            {"face": "display", "px": 30, "text": "≈ 23", "color": "bone", "tracking": 0, "name": "eta_value"},
            {"gap": 3},
            {"face": "cjk", "px": 20, "text": "分", "color": "bone", "tracking": 0, "name": "eta_unit"},
        ]
        row_mixed(s, eta_parts, "eta", cy=256.5, cx=240.0)
        chip_y, chip_h, chip_px, chip_style = 273, 36, 20, "outline_signal"

    chip_box = draw_chip(s, 240.0, chip_y, "CRUISE", chip_style, name="chip",
                         h=chip_h, px=chip_px)
    s.geometry["chip"] = {"x": chip_box[0], "y": chip_box[1], "w": chip_box[2], "h": chip_box[3],
                          "style": chip_style, "label": "CRUISE"}

    # ---- Reset row: 重置 02:14:08 -> 22:40 (cap center 362) ----
    reset_px = 28 if large else 24
    reset_label_px = 22 if large else 20
    arrow_w = 24 if large else 22
    arrow_wd = 2.4 if large else 2.2
    parts = [
        {"face": "cjk", "px": reset_label_px, "text": "重置", "color": "ash", "tracking": 0,
         "name": "reset_label"},
        {"gap": 8},
        {"face": "display", "px": reset_px, "text": "02:14:08", "color": "bone", "tracking": 0,
         "name": "reset_clock"},
        {"gap": 10},
        {"arrow": arrow_w, "color": "bone", "name": "reset_arrow", "width": arrow_wd},
        {"gap": 10},
        {"face": "display", "px": reset_px, "text": "22:40", "color": "bone", "tracking": 0,
         "name": "reset_target"},
    ]
    rx0, rx1 = row_mixed(s, parts, "reset", cy=362.0, cx=240.0)
    s.geometry["reset_row"] = {"x0": rx0, "x1": rx1, "cy": 362.0, "px": reset_px,
                               "label_px": reset_label_px}

    # ---- Week row ----
    if large:
        wk_cy = 404.0
        seg_w, seg_h, seg_gap, seg_r = 19.0, 16.0, 4.0, 3.0
        wk_label = {"face": "cjk", "px": 16, "text": "周", "color": "ash", "tracking": 0, "name": "wk_label"}
        val_px = 18
        val_tr = 1
        zh_week_px = 16
        gap1, gap2 = 6, 6
        hint_visible = False
    else:
        wk_cy = 400.0
        seg_w, seg_h, seg_gap, seg_r = 18.0, 14.0, 4.0, 2.5
        wk_label = {"face": "cjk", "px": 14, "text": "周", "color": "ash", "tracking": 0, "name": "wk_label"}
        val_px = 16
        val_tr = 1
        zh_week_px = 14
        gap1, gap2 = 10, 12
        hint_visible = not lowbat
    wk_pct = 41
    bar_w = 10 * seg_w + 9 * seg_gap
    lw = text_width(wk_label["face"], wk_label["px"], wk_label["text"], wk_label["tracking"])
    pct_txt = f"{wk_pct}%"
    w_pct = text_width("mono", val_px, pct_txt, val_tr)
    w_dot = text_width("mono", val_px, " · ", val_tr)
    w_zh = text_width("cjk", zh_week_px, "周一", 0)
    w_clock = text_width("mono", val_px, "00:00", val_tr)
    small_gap = 4 if not large else 3
    w_val = w_pct + w_dot + w_zh + small_gap + w_clock
    total_w = lw + gap1 + bar_w + gap2 + w_val
    x0 = 240 - total_w / 2.0
    s.text_center_y(wk_label["face"], wk_label["px"], wk_label["text"], int(round(x0)), wk_cy,
                    wk_label["color"], tracking=wk_label["tracking"], name="wk_label")
    bx = x0 + lw + gap1
    by = wk_cy - seg_h / 2.0
    pitch = seg_w + seg_gap
    track_mask = np.zeros((H, W))
    for i in range(10):
        track_mask = np.maximum(track_mask, rr_fill_cov(bx + i * pitch, by, seg_w, seg_h, seg_r))
    s.blend(track_mask, MAT["bar_track"])
    scaled = wk_pct * 10 / 100.0
    full = int(scaled)
    frac = scaled - full
    fill_mask = np.zeros((H, W))
    for i in range(full):
        fill_mask = np.maximum(fill_mask, rr_fill_cov(bx + i * pitch, by, seg_w, seg_h, seg_r))
    if full < 10 and frac > 0:
        nub_w = max(2.0, round(seg_w * frac))
        fill_mask = np.maximum(fill_mask, rr_fill_cov(bx + full * pitch, by, nub_w, seg_h,
                                                      min(seg_r, nub_w / 2.0)))
    s.blend(fill_mask, C["bone"])
    s.mark_bbox("week_bar", "segments", [bx, by, bx + bar_w, by + seg_h], segs=10,
                seg_w=seg_w, seg_h=seg_h, gap=seg_gap, filled_pct=wk_pct)
    vx = bx + bar_w + gap2
    s.text_center_y("mono", val_px, pct_txt, int(round(vx)), wk_cy, "bone", tracking=val_tr,
                    name="wk_pct")
    vx += w_pct
    s.text_center_y("mono", val_px, " · ", int(round(vx)), wk_cy, "ash", tracking=val_tr,
                    name="wk_dot")
    vx += w_dot
    s.text_center_y("cjk", zh_week_px, "周一", int(round(vx)), wk_cy, "bone", tracking=0,
                    name="wk_weekday")
    vx += w_zh + small_gap
    s.text_center_y("mono", val_px, "00:00", int(round(vx)), wk_cy, "bone", tracking=val_tr,
                    name="wk_clock")
    s.geometry["week_row"] = {"x0": round(x0, 1), "x1": round(240 + total_w / 2.0, 1),
                              "width": round(total_w, 1), "cy": wk_cy, "bar_x": round(bx, 1),
                              "bar_w": bar_w, "seg_w": seg_w, "seg_h": seg_h}

    # ---- Low battery pill replaces the hint (ZH) ----
    if lowbat:
        py, ph = 430.0, 24.0
        pieces = [
            {"face": "cjk", "px": 14, "text": "低电量", "color": "over", "tracking": 0, "name": "lowbat_label"},
            {"gap": 3},
            {"face": "mono", "px": 13, "text": "·", "color": "ash", "tracking": 0, "name": "lowbat_dot1"},
            {"gap": 4},
            {"face": "mono", "px": 14, "text": "4%", "color": "over", "tracking": 0, "name": "lowbat_pct"},
            {"gap": 4},
            {"face": "mono", "px": 13, "text": "·", "color": "ash", "tracking": 0, "name": "lowbat_dot2"},
            {"gap": 3},
            {"face": "cjk", "px": 14, "text": "请插电", "color": "over", "tracking": 0, "name": "lowbat_plug"},
        ]
        content_w = sum(
            text_width(p["face"], p["px"], p["text"], p.get("tracking", 0)) if "text" in p else p["gap"]
            for p in pieces
        )
        pill_w = content_w + 36.0
        px0 = 240.0 - pill_w / 2.0
        s.gradient_rr(px0, py, pill_w, ph, ph / 2.0, MAT["lowbat_top"], MAT["lowbat_bot"])
        s.stroke_rr(px0, py, pill_w, ph, ph / 2.0, 1.2, C["over"], alpha=0.9)
        px0_r, px1_r = row_mixed(s, pieces, "lowbat", cy=py + ph / 2.0, cx=240.0)
        s.boxes["lowbat_pill"] = {"bbox": [px0, py, px0 + pill_w, py + ph], "radius": ph / 2.0}
        s.mark_bbox("lowbat_pill", "round_rect", [px0, py, px0 + pill_w, py + ph],
                    radius=ph / 2.0, stroke="over")
        s.geometry["low_battery"] = {"pill": [round(px0, 1), py, round(px0 + pill_w, 1), py + ph],
                                     "content": [px0_r, px1_r], "soc": 4, "color": "over"}
    if hint_visible:
        draw_hint(s, "点击状态 · 横滑来源", lang="zh", y_top=442)

    # ---- Audit: text clears the ring band, safe area ----
    overlap_px = int(np.sum(s._text_cover & ring["ring_band"]))
    s.checks["text_clears_ring_band"] = overlap_px == 0
    s.geometry["text_ring_overlap_px"] = overlap_px
    s.meta.update({"variant": variant, "lang": "zh", "battery": battery,
                   "hint_visible": hint_visible, "large_type": large})
    return s


# ---------------------------------------------------------------------------
# DETAIL screens (PULSE / LEDGER / LOG)
# ---------------------------------------------------------------------------
def draw_detail_shell(s: Screen, title: str, active_tab: int, lang: str = "en") -> None:
    draw_topbar(s, lang)
    draw_title_row(s, title, "en", title_x=28, counter=None)
    # provider right aligned to 446, vertically centered on title ink
    title_cy = s.geometry["title"]["ink_cy"]
    s.text_center_y("mono", 14, "CLAUDE CODE", 0, title_cy, "ash", tracking=2,
                    align="right", ref=446, name="provider")
    draw_tabbar(s, active_tab)


def draw_card_reset_line(s: Screen, x: int, cy: float, px: int, label: str, clock: str,
                         target: str | None, zh: bool = False, name: str = "reset",
                         arrow_w: int = 18, gap: int = 8) -> tuple[int, int]:
    parts: list[dict] = []
    if zh:
        lab_px = 18 if px == 20 else 16
        parts.append({"face": "cjk", "px": lab_px, "text": "重置", "color": "ash", "tracking": 0,
                      "name": name + "_label"})
        parts.append({"gap": 6})
        if clock == "MON 00:00":
            parts.append({"face": "cjk", "px": lab_px, "text": "周一", "color": "bone",
                          "tracking": 0, "name": name + "_weekday"})
            parts.append({"gap": 4})
            parts.append({"face": "display", "px": px, "text": "00:00", "color": "bone",
                          "tracking": 0, "name": name + "_clock"})
            return row_mixed(s, parts, name, cy=cy, x=x)
        parts.append({"face": "display", "px": px, "text": clock, "color": "bone",
                      "tracking": 0, "name": name + "_clock"})
        if target:
            parts += [
                {"gap": gap},
                {"arrow": arrow_w, "color": "bone", "name": name + "_arrow",
                 "width": max(2.0, arrow_w * 0.11)},
                {"gap": gap},
                {"face": "display", "px": px, "text": target, "color": "bone",
                 "tracking": 0, "name": name + "_target"},
            ]
        return row_mixed(s, parts, name, cy=cy, x=x)
    lab_w = text_width("display", px, label)
    parts.append({"face": "display", "px": px, "text": label, "color": "ash", "tracking": 0,
                  "name": name + "_label"})
    parts.append({"gap": text_width("display", px, " ")})
    parts.append({"face": "display", "px": px, "text": clock, "color": "bone", "tracking": 0,
                  "name": name + "_clock"})
    if target:
        parts += [
            {"gap": gap},
            {"arrow": arrow_w, "color": "bone", "name": name + "_arrow",
             "width": max(2.0, arrow_w * 0.11)},
            {"gap": gap},
            {"face": "display", "px": px, "text": target, "color": "bone",
             "tracking": 0, "name": name + "_target"},
        ]
    return row_mixed(s, parts, name, cy=cy, x=x)


def draw_detail_pulse(zh: bool = False) -> Screen:
    s = Screen("detail_pulse_zh" if zh else "detail_pulse",
               "DETAIL PULSE (ZH)" if zh else "DETAIL PULSE")
    draw_detail_shell(s, "PULSE", 0, "zh" if zh else "en")
    lang = "zh" if zh else "en"

    # ---- Hero block (left) ----
    left_label = "剩余" if zh else "LEFT"
    if zh:
        s.text("cjk", 14, left_label, 34, y_top_center("cjk", 14, left_label, 164.0), "ash",
               tracking=2, name="left_label")
    else:
        s.text("mono", 13, left_label, 34, y_top_center("mono", 13, left_label, 164.0), "ash",
               tracking=2, name="left_label")
    hero_px, pct_px = 88, 32
    hero_top = 181.0
    y_num = y_top_ink_top("bold", hero_px, "64", hero_top)
    num_w = text_width("bold", hero_px, "64")
    s.text("bold", hero_px, "64", 34, y_num, "bone", name="hero_digits")
    m64 = ink_metrics("bold", hero_px, "64")
    hero_bot = hero_top + (m64[3] - m64[1])
    pct_w = text_width("bold", pct_px, "%")
    y_pct = y_top_ink_bottom("bold", pct_px, "%", hero_bot)
    s.text("bold", pct_px, "%", 34 + num_w + 6, y_pct, "signal", name="hero_percent")
    s.geometry["hero"] = {"x": 34, "ink_top": hero_top, "ink_bottom": round(hero_bot, 1),
                          "digit_px": hero_px, "pct_px": pct_px}

    # ---- Right column: chip + ETA ----
    chip_w = max(116.0, text_width("bold", 18, "CRUISE", 1) + 40.0)
    chip_cx = 446.0 - chip_w / 2.0
    chip = draw_chip(s, chip_cx, 150.0, "CRUISE", "outline_signal", name="chip",
                     h=36.0, px=18, min_w=116.0)
    s.geometry["chip"] = {"x": chip[0], "y": chip[1], "w": chip[2], "h": chip[3],
                          "style": "outline_signal", "label": "CRUISE"}
    eta_cy = 213.0
    if zh:
        parts = [
            {"face": "cjk", "px": 18, "text": "预计", "color": "ash", "tracking": 0, "name": "eta_prefix"},
            {"gap": 8},
            {"face": "display", "px": 28, "text": "≈ 23", "color": "bone", "tracking": 0, "name": "eta_value"},
            {"gap": 3},
            {"face": "cjk", "px": 20, "text": "分", "color": "bone", "tracking": 0, "name": "eta_unit"},
        ]
        # right-aligned row
        total = sum(text_width(p["face"], p["px"], p["text"], p.get("tracking", 0))
                    if "text" in p else p["gap"] for p in parts)
        row_mixed(s, parts, "eta", cy=eta_cy, x=446 - total)
    else:
        parts = [
            {"face": "display", "px": 28, "text": "OUT", "color": "ash", "tracking": 0, "name": "eta_prefix"},
            {"gap": text_width("display", 28, " ")},
            {"face": "display", "px": 28, "text": "≈ 23m", "color": "bone", "tracking": 0, "name": "eta_value"},
        ]
        total = sum(text_width(p["face"], p["px"], p["text"], p.get("tracking", 0))
                    if "text" in p else p["gap"] for p in parts)
        row_mixed(s, parts, "eta", cy=eta_cy, x=446 - total)

    # ---- Two window cards: y=252..338 and 346..432 (h=86, gap 8) ----
    cards = [
        {"key": "card5h", "y": 252.0, "label": "5H WINDOW" if not zh else "5H 窗口",
         "pct": 64, "clock": "02:14:08", "target": "22:40", "bar_frac": 0.64},
        {"key": "cardwk", "y": 346.0, "label": "WK WINDOW" if not zh else "周窗口",
         "pct": 41, "clock": "MON 00:00", "target": None, "bar_frac": 0.41},
    ]
    for c in cards:
        x, y, w, h = 28.0, c["y"], 424.0, 86.0
        s.card(x, y, w, h, 12.0, MAT["card_top"], MAT["card_bot"], stroke=C["track"],
               stroke_w=1.0, name=c["key"])
        # label
        label_cy = y + 20.5
        if zh:
            if c["key"] == "card5h":
                parts = [
                    {"face": "mono", "px": 13, "text": "5H", "color": "ash", "tracking": 1, "name": "card5h_label_tag"},
                    {"gap": 5},
                    {"face": "cjk", "px": 14, "text": "窗口", "color": "ash", "tracking": 0, "name": "card5h_label"},
                ]
                row_mixed(s, parts, "card5h_labelrow", cy=label_cy, x=44)
            else:
                s.text_center_y("cjk", 14, "周窗口", 44, label_cy, "ash", tracking=1, name="cardwk_label")
        else:
            s.text_center_y("mono", 13, c["label"], 44, label_cy, "ash", tracking=1,
                            name=c["key"] + "_label")
        # percentage right aligned to 436
        pct_txt = str(c["pct"])
        num_w = text_width("bold", 32, pct_txt)
        pct_w = text_width("bold", 18, "%")
        gap = 2
        x_num = 436 - (pct_w + gap + num_w)
        digits_bot = y + 37.0
        y_num = y_top_ink_bottom("bold", 32, pct_txt, digits_bot)
        s.text("bold", 32, pct_txt, x_num, y_num, "bone", name=c["key"] + "_pct")
        y_pct = y_top_ink_bottom("bold", 18, "%", digits_bot)
        s.text("bold", 18, "%", x_num + num_w + gap, y_pct, "signal", name=c["key"] + "_pctsign")
        # progress bar (remaining %) y..+6
        bar_x, bar_w, bar_h = 44.0, 392.0, 6.0
        bar_y = y + 47.0
        s.blend(rr_fill_cov(bar_x, bar_y, bar_w, bar_h, 3.0), MAT["bar_track"])
        fill_w = bar_w * c["bar_frac"]
        # fill with subtle signal gradient, clipped to a pill
        cov = rr_fill_cov(bar_x, bar_y, fill_w, bar_h, 3.0)
        t = np.clip((_Y - bar_y) / bar_h, 0.0, 1.0)
        top, bot = np.asarray(MAT["tab_active_top"], float), np.asarray(MAT["tab_active_bot"], float)
        grad = top[None, None, :] * (1.0 - t[..., None]) + bot[None, None, :] * t[..., None]
        s.rgb += cov[..., None] * (grad - s.rgb)
        s.mark_bbox(c["key"] + "_bar", "bar", [bar_x, bar_y, bar_x + bar_w, bar_y + bar_h],
                    radius=3.0, track="bar_track", fill="signal", remaining_frac=c["bar_frac"],
                    fill_bbox=[bar_x, bar_y, bar_x + fill_w, bar_y + bar_h])
        # reset line
        reset_cy = y + 67.5
        draw_card_reset_line(s, 44, reset_cy, 20, "RESET", c["clock"], c["target"], zh=zh,
                             name=c["key"] + "_reset")
        s.geometry.setdefault("cards", []).append(
            {"name": c["key"], "bbox": [x, y, x + w, y + h], "pct": c["pct"],
             "bar_frac": c["bar_frac"]})

    if lang == "zh":
        draw_hint(s, "点击/横滑: 标签 · 下滑: 返回", lang="zh", y_top=442)
    else:
        draw_hint(s, "TAP/SWIPE: TAB · DOWN: BACK", lang="en", y_top=442)
    s.meta.update({"tab": "PULSE", "lang": lang})
    return s


def draw_detail_ledger() -> Screen:
    s = Screen("detail_ledger", "DETAIL LEDGER")
    draw_detail_shell(s, "LEDGER", 1, "en")

    # ---- DEMO ledger summary card ----
    sx, sy, sw, sh = 28.0, 154.0, 424.0, 88.0
    s.card(sx, sy, sw, sh, 12.0, MAT["card_top"], MAT["card_bot"], stroke=C["track"],
           name="ledger_summary")
    s.text_center_y("mono", 12, "DEMO LEDGER", 44, sy + 18.0, "sync", tracking=1,
                    name="summary_tag")
    s.text_center_y("mono", 12, "LOCAL ESTIMATE", 436, sy + 18.0, "ash", tracking=1,
                    align="right", ref=436, name="summary_nature")
    s.text_center_y("mono", 12, "TOKENS · 5H + WK", 44, sy + 37.5, "ash", tracking=1,
                    name="tokens_label")
    s.text_center_y("mono", 12, "EST. COST", 436, sy + 37.5, "ash", tracking=1,
                    align="right", ref=436, name="cost_label")
    val_bot = sy + 75.0
    s.text("bold", 40, "612k", 44, y_top_ink_bottom("bold", 40, "612k", val_bot), "bone",
           name="tokens_value")
    cost_txt = "$1.86"
    s.text("bold", 36, cost_txt, 436 - text_width("bold", 36, cost_txt),
           y_top_ink_bottom("bold", 36, cost_txt, val_bot), "bone", name="cost_value")
    s.geometry["summary"] = {"tokens": "612k", "cost": "$1.86", "nature": "DEMO / LOCAL ESTIMATE"}

    # ---- 5H / WK window cards (side by side) ----
    wc_y, wc_h = 250.0, 126.0
    specs = [
        {"key": "win5h", "x": 28.0, "label": "5H WINDOW", "pct": 64, "used": 36,
         "clock": "RESET 22:40"},
        {"key": "winwk", "x": 250.0, "label": "WK WINDOW", "pct": 41, "used": 59,
         "clock": "RESET MON 00:00"},
    ]
    for c in specs:
        x, y, w, h = c["x"], wc_y, 202.0, wc_h
        s.card(x, y, w, h, 12.0, MAT["card_top"], MAT["card_bot"], stroke=C["track"],
               stroke_w=1.0, name=c["key"])
        ix0, ix1 = x + 14.0, x + w - 14.0
        s.text_center_y("mono", 12, c["label"], int(ix0), y + 18.0, "ash", tracking=1,
                        name=c["key"] + "_label")
        # OFFICIAL tag with sync dot
        tag = "OFFICIAL"
        tag_w = text_width("mono", 12, tag, 1)
        tag_x = int(ix1 - tag_w)
        s.text_center_y("mono", 12, tag, tag_x, y + 18.0, "sync", tracking=1,
                        name=c["key"] + "_source")
        dot_cx = tag_x - 8.0
        s.blend(disc_cov(dot_cx, y + 18.0, 3.0), C["sync"])
        # big remaining %
        pct_txt = str(c["pct"])
        nw = text_width("bold", 40, pct_txt)
        pw = text_width("bold", 20, "%")
        pct_bot = y + 58.0
        s.text("bold", 40, pct_txt, int(ix0), y_top_ink_bottom("bold", 40, pct_txt, pct_bot),
               "bone", name=c["key"] + "_pct")
        s.text("bold", 20, "%", int(ix0 + nw + 3),
               y_top_ink_bottom("bold", 20, "%", pct_bot), "signal", name=c["key"] + "_pctsign")
        # used bar
        bx, bw, bh = ix0, ix1 - ix0, 6.0
        by = y + 68.0
        s.blend(rr_fill_cov(bx, by, bw, bh, 3.0), MAT["bar_track"])
        used_w = bw * c["used"] / 100.0
        s.blend(rr_fill_cov(bx, by, used_w, bh, 3.0), C["bone"])
        s.mark_bbox(c["key"] + "_bar", "bar", [bx, by, bx + bw, by + bh], radius=3.0,
                    track="bar_track", fill="bone", used_frac=c["used"] / 100.0,
                    fill_bbox=[bx, by, bx + used_w, by + bh])
        s.text_center_y("mono", 12, f"USED {c['used']}%", int(ix0), y + 89.0, "ash",
                        tracking=1, name=c["key"] + "_used")
        # reset line
        lab = "RESET"
        clock_txt = c["clock"].split(" ", 1)[1]
        lab_w = text_width("display", 18, lab)
        sp_w = text_width("display", 18, " ")
        parts = [
            {"face": "display", "px": 18, "text": lab, "color": "ash", "tracking": 0,
             "name": c["key"] + "_reset_label"},
            {"gap": sp_w},
            {"face": "display", "px": 18, "text": clock_txt, "color": "bone", "tracking": 0,
             "name": c["key"] + "_reset_clock"},
        ]
        row_mixed(s, parts, c["key"] + "_reset", cy=y + 106.5, x=ix0)
        s.geometry.setdefault("window_cards", []).append(
            {"name": c["key"], "bbox": [x, y, x + w, y + h], "remaining_pct": c["pct"],
             "used_pct": c["used"]})

    # ---- 4th region: source / disclaimer strip ----
    fx, fy, fw, fh = 28.0, 382.0, 424.0, 50.0
    s.card(fx, fy, fw, fh, 12.0, MAT["strip_top"], MAT["strip_bot"], stroke=C["track"],
           hairline=True, name="ledger_strip")
    s.text_center_y("mono", 12, "OFFICIAL: 5H / WK WINDOWS", 44, fy + 16.0, "bone",
                    tracking=1, name="strip_source")
    s.text_center_y("mono", 12, "TOKENS & COST: LOCAL ESTIMATE · DEMO ONLY", 44, fy + 33.0,
                    "ash", tracking=1, name="strip_note")

    draw_hint(s, "TAP/SWIPE: TAB · DOWN: BACK", lang="en", y_top=442)
    s.meta.update({"tab": "LEDGER", "lang": "en", "data_kind": "demo/sample"})
    return s


def draw_detail_log() -> Screen:
    s = Screen("detail_log", "DETAIL LOG")
    draw_detail_shell(s, "LOG", 2, "en")

    # ---- 7-day chart card ----
    cx0, cy0, cw, ch = 28.0, 154.0, 424.0, 218.0
    s.card(cx0, cy0, cw, ch, 12.0, MAT["card_top"], MAT["card_bot"], stroke=C["track"],
           name="log_chart")
    s.text_center_y("mono", 13, "7-DAY PEAK USED %", 44, cy0 + 20.0, "ash", tracking=1,
                    name="chart_title")
    s.text_center_y("mono", 12, "7 SAMPLES", 436, cy0 + 20.0, "ash", tracking=1,
                    align="right", ref=436, name="chart_samples")

    plot_x0, plot_x1 = 84.0, 436.0
    y_base, plot_h = 310.0, 104.0
    y100 = y_base - plot_h
    y50 = y_base - plot_h / 2.0
    # grid lines
    for gy, lab in ((y100, "100"), (y50, "50"), (y_base, "0")):
        col = C["divider"] if gy != y_base else C["track"]
        s.blend(rect_cov(plot_x0, gy - 0.5, plot_x1, gy + 0.5), col)
        s.text_center_y("mono", 12, lab, 0, gy, "ash", tracking=0, align="right", ref=76,
                        name=f"axis_{lab}")
    s.mark_bbox("plot_area", "chart_plot", [plot_x0, y100, plot_x1, y_base],
                y_100=100.0, y_0=0.0)

    values = [42, 58, 71, 95, 64, 38, 64]
    day_labels = ["D-6", "D-5", "D-4", "D-3", "D-2", "D-1", "NOW"]
    slot = (plot_x1 - plot_x0) / 7.0
    bar_w = 28.0
    bars_rects = []
    stripes = stripe_cov(6.0, 2.0)
    for i, (val, dl) in enumerate(zip(values, day_labels)):
        center = plot_x0 + slot * (i + 0.5)
        bx = center - bar_w / 2.0
        bh = plot_h * val / 100.0
        by = y_base - bh
        peak = val > 80
        rect = [bx, by, bx + bar_w, y_base]
        bars_rects.append({"index": i, "day": dl, "value": val, "bbox": rect, "peak": peak})
        if peak:
            cov = rr_fill_cov(bx, by, bar_w, bh, 3.0)
            t = np.clip((_Y - by) / bh, 0.0, 1.0)
            top, bot = np.asarray(MAT["chip_caution_top"], float), np.asarray(MAT["chip_caution_bot"], float)
            grad = top[None, None, :] * (1.0 - t[..., None]) + bot[None, None, :] * t[..., None]
            s.rgb += cov[..., None] * (grad - s.rgb)
            hatch = cov * stripes
            s.blend(hatch, C["void"])
            s.mark_bbox(f"bar_{i}", "bar_chart", rect, value=val, fill="caution+hatch",
                        peak=True)
        else:
            cov = rr_fill_cov(bx, by, bar_w, bh, 3.0)
            t = np.clip((_Y - by) / bh, 0.0, 1.0)
            top, bot = np.asarray(C["bone"], float), np.asarray((196, 193, 182), float)
            grad = top[None, None, :] * (1.0 - t[..., None]) + bot[None, None, :] * t[..., None]
            s.rgb += cov[..., None] * (grad - s.rgb)
            s.mark_bbox(f"bar_{i}", "bar_chart", rect, value=val, fill="bone_gradient", peak=False)
        # value label above bar
        vcol = "caution" if peak else "ash"
        s.text_center_y("mono", 12, str(val), 0, by - 9.0, vcol, tracking=0, align="center",
                        ref=center, name=f"bar_value_{i}")
        # day label below baseline
        dcol = "bone" if dl == "NOW" else "ash"
        s.text_center_y("mono", 12, dl, 0, 327.0, dcol, tracking=0, align="center",
                        ref=center, name=f"bar_day_{i}")

    # divider + summary row
    s.hairline(60, 420, 338.5, C["divider"], alpha=0.9, width=1.0)
    summary_parts = [
        {"face": "mono", "px": 12, "text": "RESETS 4", "color": "bone", "tracking": 1, "name": "summary_resets"},
        {"gap": 8},
        {"face": "mono", "px": 12, "text": "·", "color": "ash", "tracking": 0, "name": "summary_dot1"},
        {"gap": 8},
        {"face": "mono", "px": 12, "text": "WORST", "color": "ash", "tracking": 1, "name": "summary_worst"},
        {"gap": 5},
        {"face": "mono", "px": 12, "text": "95%", "color": "caution", "tracking": 1, "name": "summary_worst_val"},
        {"gap": 8},
        {"face": "mono", "px": 12, "text": "·", "color": "ash", "tracking": 0, "name": "summary_dot2"},
        {"gap": 8},
        {"face": "mono", "px": 12, "text": "LOCAL", "color": "ash", "tracking": 1, "name": "summary_local"},
    ]
    row_mixed(s, summary_parts, "summary", cy=351.0, cx=240.0)
    s.geometry["chart"] = {"values": values, "days": day_labels, "worst": 95, "resets": 4,
                           "plot": [plot_x0, y100, plot_x1, y_base], "peak_index": 3}

    # ---- Privacy footer panel ----
    px0, py0, pw, ph = 28.0, 380.0, 424.0, 50.0
    s.card(px0, py0, pw, ph, 12.0, MAT["strip_top"], MAT["strip_bot"], stroke=C["track"],
           hairline=True, name="privacy_panel")
    priv_text = "DAILY AGGREGATES ONLY · NO PROMPTS"
    tw = text_width("mono", 13, priv_text, 1)
    icon_gap = 12.0
    icon_w = 16.0
    group_w = icon_w + icon_gap + tw
    gx = 240.0 - group_w / 2.0
    icx = gx + icon_w / 2.0
    icy = py0 + ph / 2.0
    # lock icon: body 13x10 stroke + shackle half-ring
    body_cov = rr_stroke_cov(icx - 6.5, icy - 1.0, 13.0, 10.5, 2.5, 1.5)
    shackle_center = (icx, icy - 1.0)
    shackle = arc_cov(shackle_center[0], shackle_center[1], 4.0, 1.5, 180.0, 180.0)
    lock_cov = np.maximum(body_cov, shackle)
    s.blend(lock_cov, C["ash"])
    s.mark_bbox("privacy_lock", "icon_lock", [icx - 8, icy - 8, icx + 8, icy + 10], color="ash")
    s.text_center_y("mono", 13, priv_text, int(round(gx + icon_w + icon_gap)), icy, "bone",
                    tracking=1, name="privacy_text")

    draw_hint(s, "TAP/SWIPE: TAB · DOWN: BACK", lang="en", y_top=442)
    s.meta.update({"tab": "LOG", "lang": "en", "privacy": "daily aggregates only"})
    return s


# ---------------------------------------------------------------------------
# HUB
# ---------------------------------------------------------------------------
HUB_ROWS_EN = [
    ("01", "DISPLAY", "BRIGHT 60%"),
    ("02", "SOUND", "OFF"),
    ("03", "HAPTICS", "STANDARD"),
    ("04", "FOCUS", "DND 22-08"),
    ("05", "SYSTEM", "EN"),
    ("06", "PAIR DEVICE", "WAITING"),
]


def draw_hub() -> Screen:
    s = Screen("hub", "HUB (EN)")
    draw_topbar(s, "en")
    draw_title_row(s, "COMMAND DECK", "en", title_x=28, subtitle="SETTINGS", counter=None)

    row_x, row_w, row_h, gap = 28.0, 424.0, 52.0, 4.0
    first_y = 108.0
    selected = 0
    rows = []
    for i, (idx, label, summary) in enumerate(HUB_ROWS_EN):
        y = first_y + i * (row_h + gap)
        sel = i == selected
        if sel:
            s.card(row_x, y, row_w, row_h, 10.0, MAT["card_sel_top"], MAT["card_sel_bot"],
                   stroke=C["signal"], stroke_w=2.0, hairline=True, name=f"row{i+1}", selected=True)
            s.glow(38.0, y + row_h / 2.0, 2.5, 17.0, C["signal"], 0.26)
            s.blend(rr_fill_cov(34.0, y + 12.0, 4.0, 28.0, 2.0), C["signal"])
            s.mark_bbox(f"row{i+1}_bar", "round_rect", [34.0, y + 12.0, 38.0, y + 40.0],
                        radius=2.0, color="signal")
        else:
            s.card(row_x, y, row_w, row_h, 10.0, MAT["card_top"], MAT["card_bot"],
                   stroke=C["track"], stroke_w=1.0, hairline=True, name=f"row{i+1}", selected=False)
        cy = y + row_h / 2.0
        s.text_center_y("mono", 14, idx, 52, cy, "signal" if sel else "ash", tracking=1,
                        name=f"row{i+1}_index")
        s.text_center_y("display", 24, label, 78, cy, "bone", tracking=0,
                        name=f"row{i+1}_label")
        s.text_center_y("mono", 14, summary, 0, cy, "bone" if sel else "ash", tracking=1,
                        align="right", ref=436, name=f"row{i+1}_summary")
        rows.append({"i": i + 1, "index": idx, "label": label, "summary": summary,
                     "selected": sel, "bbox": [row_x, y, row_x + row_w, y + row_h]})
    s.geometry["rows"] = rows
    s.geometry["row_geometry"] = {"x": row_x, "w": row_w, "h": row_h, "gap": gap,
                                  "first_y": first_y, "pitch": row_h + gap,
                                  "radius": 10.0, "selected": selected}
    s.geometry["selection_breathing"] = {"period_ms": 2400, "alpha_min": 0.55,
                                         "alpha_max": 1.0, "reduce_motion": "static 1.0"}
    draw_hint(s, "SWIPE: SELECT · TAP: OPEN · UP: BACK", lang="en", y_top=442)
    s.meta.update({"lang": "en", "hub_row": selected})
    return s


# ---------------------------------------------------------------------------
# SUBPAGES
# ---------------------------------------------------------------------------
SUBPAGE_ROWS_EN = [
    ("Brightness", "60%"),
    ("Large type", "OFF"),
    ("Reduce motion", "OFF"),
    ("AOD", "OFF"),
]
SUBPAGE_ROWS_ZH_SYSTEM = [
    ("语言", "中文"),
    ("演示电量", "插电"),
    ("电源模式", "常亮"),
    ("关于", "TOKEN DIAL v0.4"),
]


def draw_subpage(kind: str) -> Screen:
    zh = kind == "system"
    name = "subpage_system" if zh else "subpage_display"
    s = Screen(name, "SUBPAGE SYSTEM (ZH)" if zh else "SUBPAGE DISPLAY (EN)")
    draw_topbar(s, "zh" if zh else "en")
    draw_title_row(s, "系统" if zh else "DISPLAY", "zh" if zh else "en",
                   title_x=28, counter=("05 / 06" if zh else "01 / 06"))

    labels = [r[0] for r in (SUBPAGE_ROWS_ZH_SYSTEM if zh else SUBPAGE_ROWS_EN)]
    values = [r[1] for r in (SUBPAGE_ROWS_ZH_SYSTEM if zh else SUBPAGE_ROWS_EN)]
    row_x, row_w, row_h, gap = 28.0, 424.0, 68.0, 8.0
    first_y = 116.0
    selected = 0
    rows = []
    for i, (label, value) in enumerate(zip(labels, values)):
        y = first_y + i * (row_h + gap)
        sel = i == selected
        if sel:
            s.card(row_x, y, row_w, row_h, 12.0, MAT["card_sel_top"], MAT["card_sel_bot"],
                   stroke=C["signal"], stroke_w=2.0, hairline=True, name=f"row{i+1}", selected=True)
            s.glow(42.0, y + row_h / 2.0, 2.5, 18.0, C["signal"], 0.26)
            s.blend(rr_fill_cov(38.0, y + 16.0, 4.0, 36.0, 2.0), C["signal"])
            s.mark_bbox(f"row{i+1}_bar", "round_rect", [38.0, y + 16.0, 42.0, y + 52.0],
                        radius=2.0, color="signal")
        else:
            s.card(row_x, y, row_w, row_h, 12.0, MAT["card_top"], MAT["card_bot"],
                   stroke=C["track"], stroke_w=1.0, hairline=True, name=f"row{i+1}", selected=False)
        cy = y + row_h / 2.0
        if zh:
            s.text_center_y("cjk", 22, label, 58, cy, "bone", tracking=0, name=f"row{i+1}_label")
            s.text_center_y("cjk", 18, value, 436, cy, "bone" if sel else "ash", tracking=0,
                            align="right", ref=436, name=f"row{i+1}_value")
        else:
            s.text_center_y("display", 26, label, 58, cy, "bone", tracking=0,
                            name=f"row{i+1}_label")
            s.text_center_y("mono", 18, value, 436, cy, "bone" if sel else "ash", tracking=1,
                            align="right", ref=436, name=f"row{i+1}_value")
        rows.append({"i": i + 1, "label": label, "value": value, "selected": sel,
                     "bbox": [row_x, y, row_x + row_w, y + row_h]})
    s.geometry["rows"] = rows
    s.geometry["row_geometry"] = {"x": row_x, "w": row_w, "h": row_h, "gap": gap,
                                  "first_y": first_y, "pitch": row_h + gap,
                                  "radius": 12.0, "selected": selected,
                                  "subpage": "SYSTEM" if zh else "DISPLAY"}
    if zh:
        draw_hint(s, "上下滑动选行 · 点击调整 · 长按返回", lang="zh", y_top=442)
    else:
        draw_hint(s, "UP/DOWN: ROW · TAP/SWIPE: CHANGE · HOLD: BACK", lang="en", y_top=442)
    s.meta.update({"lang": "zh" if zh else "en", "subpage": "SYSTEM" if zh else "DISPLAY",
                   "sub_row": selected})
    return s


# ---------------------------------------------------------------------------
# AOD (minimal always-on display)
# ---------------------------------------------------------------------------
def draw_aod() -> Screen:
    s = Screen("aod", "AOD (NORMAL 64%)")
    cx, cy, r, w = 240.0, 240.0, 84.0, 8.0
    track_col = (29, 33, 39)
    arc_col = C["dim_bone"]
    s.blend(arc_cov(cx, cy, r, w, ARC_START, ARC_SWEEP), track_col)
    sweep = 64.0 * ARC_SWEEP / 100.0
    s.blend(arc_cov(cx, cy, r, w, ARC_START, sweep), arc_col)
    a = math.radians(ARC_START + sweep)
    cap_c = (cx + math.cos(a) * r, cy + math.sin(a) * r)
    s.blend(disc_cov(cap_c[0], cap_c[1], 4.0), C["signal"])
    s.mark_bbox("aod_ring", "ring", [cx - r - w / 2, cy - r - w / 2, cx + r + w / 2, cy + r + w / 2],
                cx=cx, cy=cy, radius=r, width=w, start_deg=ARC_START, sweep_deg=ARC_SWEEP,
                active_sweep_deg=sweep, arc_color="dim_bone", track_rgb=list(track_col))
    s.mark_bbox("aod_cap", "disc", [cap_c[0] - 4, cap_c[1] - 4, cap_c[0] + 4, cap_c[1] + 4],
                r=4.0, color="signal")
    # text block centered around (240, 240): 5H ink 218..228, 64% ink 238..262
    s.text("mono", 14, "5H", 0, y_top_ink_top("mono", 14, "5H", 218.0), "ash", tracking=1,
           align="center", ref=240, name="aod_tag")
    pct_txt = "64%"
    s.text("bold", 36, pct_txt, 0, y_top_ink_top("bold", 36, pct_txt, 238.0), "bone",
           align="center", ref=240, name="aod_pct")
    # geometry & inner-hole clearance
    inner_clear = r - w / 2.0  # 80
    s.geometry.update({
        "ring": {"cx": cx, "cy": cy, "r": r, "w": w, "start_deg": ARC_START,
                 "sweep_deg": ARC_SWEEP, "active_sweep_deg": sweep, "arc_color": "dim_bone",
                 "track_rgb": list(track_col), "inner_clear_radius": inner_clear},
        "minimal": True,
    })
    s.meta.update({"power": "AOD", "phase": "NORMAL", "pct": 64,
                   "forbidden_elements": ["topbar", "ticks", "eta", "reset", "week_bar", "hint"]})
    # keep the ring mask for the inner-hole audit
    s.meta["_ring_band"] = (track_col, arc_cov(cx, cy, r, w, ARC_START, ARC_SWEEP) > 0.02)
    return s


# ---------------------------------------------------------------------------
# Audit helpers
# ---------------------------------------------------------------------------
def check_text_in_box(s: Screen, box_name: str, prefixes: tuple[str, ...],
                      pads: tuple[float, float, float, float]) -> bool:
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


def audit_screen(s: Screen) -> dict:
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
    # CJK validation against curated string list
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
    # font faces must not mix CJK glyphs into Latin faces
    cjk_in_latin = [r["name"] for r in texts
                    if r["face"] != "cjk" and any(ord(ch) > 0x7F and ch not in "·≈→–—●•" for ch in r["text"])]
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
    # Screen-specific checks
    for k, v in s.checks.items():
        checks[k] = v
    if "lowbat_pill" in s.boxes:
        checks["low_battery_text_inside_pill"] = check_text_in_box(
            s, "lowbat_pill", ("lowbat_",), (8, 4, 8, 4))
    if s.name in ("main_zh", "main_low_battery", "main_large_type"):
        if "_battery_meta" in s.boxes:
            bm = s.boxes["_battery_meta"]
            tm = s.boxes["_topbar_meta"]
            checks["battery_clears_title_and_demo"] = (
                bm["left"] >= tm["title_right"] + 20 and bm["right"] <= tm["dot_cx"] - 4.5 - 8)
        row = s.boxes.get("row_dummy")
    if s.name == "detail_pulse" or s.name == "detail_pulse_zh":
        checks["card_text_inside_cards"] = (
            check_text_in_box(s, "card5h", ("card5h_label", "card5h_pct", "card5h_reset"), (10, 6, 10, 6)) and
            check_text_in_box(s, "cardwk", ("cardwk_label", "cardwk_pct", "cardwk_reset"), (10, 6, 10, 6))
        )
    if s.name == "detail_ledger":
        ok = (
            check_text_in_box(s, "ledger_summary", ("summary_", "tokens_", "cost_"), (10, 6, 10, 6)) and
            check_text_in_box(s, "win5h", ("win5h_",), (8, 6, 8, 6)) and
            check_text_in_box(s, "winwk", ("winwk_",), (8, 6, 8, 6)) and
            check_text_in_box(s, "ledger_strip", ("strip_",), (10, 6, 10, 6))
        )
        checks["ledger_card_text_inside_cards"] = ok
    if s.name == "detail_log":
        ok = (
            check_text_in_box(s, "log_chart", ("chart_", "axis_", "bar_value_", "bar_day_", "summary_"), (9, 6, 9, 9)) and
            check_text_in_box(s, "privacy_panel", ("privacy_text",), (10, 6, 10, 6))
        )
        checks["log_text_inside_cards"] = ok
        # value labels must not intersect their bars
        bar_rects = [b["bbox"] for b in s.marks if b["kind"] == "bar_chart"]
        hit = []
        for r in texts:
            if not r["name"].startswith("bar_value_"):
                continue
            ib = r["ink_bbox"]
            for br in bar_rects:
                if ib[0] < br[2] and ib[2] > br[0] and ib[1] < br[3] and ib[3] > br[1]:
                    hit.append([r["name"], br])
        checks["log_value_labels_clear_bars"] = len(hit) == 0
    if s.name == "hub":
        ok = True
        for i in range(1, 7):
            ok = ok and check_text_in_box(s, f"row{i}", (f"row{i}_",), (8, 6, 8, 6))
        checks["hub_row_text_inside_rows"] = ok
    if s.name in ("subpage_display", "subpage_system"):
        ok = True
        for i in range(1, 5):
            ok = ok and check_text_in_box(s, f"row{i}", (f"row{i}_",), (8, 6, 8, 6))
        checks["subpage_row_text_inside_rows"] = ok
    if s.name == "aod":
        # every text pixel must stay inside the ring inner hole (r <= 80)
        ys, xs = np.where(s._text_cover)
        if len(xs):
            d = np.hypot(xs + 0.5 - 240.0, ys + 0.5 - 240.0)
            checks["aod_text_inside_ring_hole"] = bool(d.max() <= 80.0 - 8.0)
        else:
            checks["aod_text_inside_ring_hole"] = False
        ring_col, ring_band = s.meta["_ring_band"]
        checks["aod_no_text_ring_overlap"] = int(np.sum(s._text_cover & ring_band)) == 0
        checks["aod_minimal_texts_only"] = sorted(r["name"] for r in texts) == ["aod_pct", "aod_tag"]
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
# Metrics
# ---------------------------------------------------------------------------
PALETTE_FOR_METRICS = np.array([
    C["void"], C["carbon"], C["card"], C["track"], C["bone"], C["ash"],
    C["signal"], C["caution"], C["critical"], C["over"], C["sync"],
    C["divider"], C["tick_minor"], C["tick_major"], C["dim_bone"], C["week_dim"],
    MAT["card_top"], MAT["card_bot"], MAT["card_sel_top"], MAT["card_sel_bot"],
    MAT["strip_top"], MAT["strip_bot"], MAT["pill_top"], MAT["pill_bot"],
    MAT["bar_track"], MAT["chip_outline_top"], MAT["chip_outline_bot"],
    MAT["tab_active_top"], MAT["tab_active_bot"], MAT["lowbat_top"], MAT["lowbat_bot"],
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
    # neighbor edge-difference stats (same convention as qa_v03 analysis)
    dx = np.abs(np.diff(luma, axis=1))
    dy = np.abs(np.diff(luma, axis=0))
    diffs = np.concatenate([dx.ravel(), dy.ravel()])
    nonzero = diffs[diffs > 0.5]
    smooth_ratio = float(np.mean(nonzero <= 7.0)) if nonzero.size else 0.0
    strong_ratio = float(np.mean(nonzero >= 32.0)) if nonzero.size else 0.0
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
        "edge_smooth_ratio_le7": round(smooth_ratio, 5),
        "edge_strong_ratio_ge32": round(strong_ratio, 5),
        "off_palette_blend_ratio": round(float((dist > 24.0).mean()), 5),
        "max_palette_distance": round(float(dist.max()), 1),
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main() -> None:
    HERE.mkdir(parents=True, exist_ok=True)
    builders = [
        ("target_detail_pulse_480.png", lambda: draw_detail_pulse(zh=False)),
        ("target_detail_pulse_zh_480.png", lambda: draw_detail_pulse(zh=True)),
        ("target_detail_ledger_480.png", draw_detail_ledger),
        ("target_detail_log_480.png", draw_detail_log),
        ("target_hub_480.png", draw_hub),
        ("target_subpage_display_480.png", lambda: draw_subpage("display")),
        ("target_subpage_system_480.png", lambda: draw_subpage("system")),
        ("target_main_zh_480.png", lambda: draw_main("zh")),
        ("target_main_low_battery_480.png", lambda: draw_main("low_battery")),
        ("target_main_large_type_480.png", lambda: draw_main("large_type")),
        ("target_aod_480.png", draw_aod),
    ]
    built: list[tuple[str, Screen]] = []
    for filename, fn in builders:
        built.append((filename, fn()))

    audits = {}
    metrics = {
        "generated_by": "design/polish-v0.4/render_targets_v04.py",
        "description": "480x480 v0.4 targets vs v0.3 actual device screenshots (color richness / smooth-edge ratios)",
        "device_v03": {},
        "targets": {},
        "comparison": {},
    }
    v03_shots = {
        "device_claude_normal": "device_claude_normal.png",
        "device_claude_over": "device_claude_over.png",
        "device_pulse": "device_pulse.png",
        "device_hub": "device_hub.png",
    }
    for key, fn in v03_shots.items():
        p = EVIDENCE_V03 / fn
        if p.exists():
            metrics["device_v03"][key] = image_metrics(p)
        else:
            metrics["device_v03"][key] = {"file": str(p), "error": "not found"}

    for filename, screen in built:
        out = HERE / filename
        screen.image().save(out, "PNG", optimize=True)
        audits[screen.name] = audit_screen(screen)
        metrics["targets"][screen.name] = image_metrics(out)

    comparisons = [
        ("pulse_v03_vs_v04", "device_pulse", "detail_pulse"),
        ("hub_v03_vs_v04", "device_hub", "hub"),
        ("main_normal_v03_vs_main_zh_v04", "device_claude_normal", "main_zh"),
        ("main_normal_v03_vs_main_low_battery_v04", "device_claude_normal", "main_low_battery"),
    ]
    keys = ("unique_colors", "nonblack_ratio", "luma_mean", "edge_gradient_mean",
            "edge_smooth_ratio_le7", "edge_strong_ratio_ge32",
            "edge_gradient_p95", "edge_gradient_p99", "off_palette_blend_ratio")
    for cname, dev_key, tgt_key in comparisons:
        dev = metrics["device_v03"].get(dev_key, {})
        tgt = metrics["targets"].get(tgt_key, {})
        if "unique_colors" in dev and "unique_colors" in tgt:
            metrics["comparison"][cname] = {
                k: {"v03_device": dev[k], "v04_target": tgt[k],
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
        "min_contrast": min(a["min_contrast"] for a in audits.values() if a["min_contrast"] is not None),
        "cjk_weight_variation": CJK_WEIGHT,
        "safe_area": {"x_min": 24, "x_max": 456, "y_min": 20, "y_max": 460},
        "font_size_contract": {k: sorted(v) for k, v in ALLOWED_SIZES.items()},
    }
    audit_doc = {
        "generated_by": "design/polish-v0.4/render_targets_v04.py",
        "summary": audit_summary,
        "screens": audits,
    }
    (HERE / "layout-audit.json").write_text(json.dumps(audit_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "current-vs-target.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("Generated", len(built), "targets in", HERE)
    for filename, screen in built:
        a = audits[screen.name]
        print(f" - {filename:36s} px_min={a['min_font_px']:>2} contrast_min={a['min_contrast']:>5} "
              f"checks={'PASS' if all(a['checks'].values()) else 'FAIL'}")
    print("audit summary:", json.dumps(audit_summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
