#!/usr/bin/env python3
"""Generate Token Dial brand vector sources and supersampled PNG assets.

Design: RUNWAY // 余量开环 — a 300-degree open dial ring (gap at the bottom,
120 deg -> 420 deg clockwise) with a signal-lime bead resting in the opening,
plus three minimal compass ticks (W / N / E). Colours: void #000000, bone
#F0EEE4, ash #8A8F98, track #2A2E35, signal #C7FF3A.

Outputs
  design/brand/mark.svg, wordmark.svg, lockup.svg, lockup-horizontal.svg,
  lockup-vertical.svg, icon.svg, icon-64.png, icon-512.png
  evidence/brand/preview-sheet.png, icon-64-zoom4x.png, checks.json

Notes
  * SVG wordmarks use live <text> with font-family fallbacks because Pillow
    cannot convert fonts to outlines. PNG previews are rendered from the same
    geometry with the bundled OFL fonts and are the portable visual reference.
  * Use design/brand/icon-64.png for the Ideas package icon: 64x64, 8-bit
    RGBA (PNG colour type 6), non-interlaced, <= 64 KiB.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = ROOT / "assets" / "fonts"
BRAND_DIR = ROOT / "design" / "brand"
EVIDENCE_DIR = ROOT / "evidence" / "brand"

VOID = "#000000"
CARBON = "#14171A"
PANEL = "#1B1F23"
BONE = "#F0EEE4"
ASH = "#8A8F98"
TRACK = "#2A2E35"
SIGNAL = "#C7FF3A"

# Mark geometry in a 512x512 viewBox.
CENTER = 256.0
RING_R = 150.0
RING_W = 44.0
ARC_START = 120.0
ARC_SWEEP = 300.0
ARC_END = ARC_START + ARC_SWEEP  # 420 -> 60 deg (gap 60..120 at the bottom)
GAP_ANGLE = 90.0
DOT_R = 16.0
TICKS = [
    # (angle, inner radius, outer radius, width, colour)
    (270.0, 190.0, 208.0, 9.0, BONE),
    (180.0, 192.0, 206.0, 7.0, ASH),
    (0.0, 192.0, 206.0, 7.0, ASH),
]
ICON_MARK_SCALE = 0.92


def polar(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    a = math.radians(deg)
    return cx + r * math.cos(a), cy + r * math.sin(a)


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def hex_rgba(h: str, a: int = 255) -> tuple[int, int, int, int]:
    return (*hex_rgb(h), a)


def fmt(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def arc_svg_path(cx: float, cy: float, r: float, a0: float, sweep: float) -> str:
    x0, y0 = polar(cx, cy, r, a0)
    x1, y1 = polar(cx, cy, r, a0 + sweep)
    large = 1 if sweep > 180 else 0
    return (
        f"M {fmt(x0)} {fmt(y0)} A {fmt(r)} {fmt(r)} 0 {large} 1 "
        f"{fmt(x1)} {fmt(y1)}"
    )


def mark_svg_group(cx: float, cy: float, scale: float, include_ticks: bool = True) -> str:
    """Return SVG elements for the mark, centred at (cx, cy) in viewBox units."""
    scale_txt = f"{scale:.4f}".rstrip("0").rstrip(".")
    tx = f"translate({fmt(cx)} {fmt(cy)}) scale({scale_txt}) translate({fmt(-CENTER)} {fmt(-CENTER)})"
    dx, dy = polar(CENTER, CENTER, RING_R, GAP_ANGLE)
    parts = [f'<g transform="{tx}">']
    parts.append(
        f'  <path d="{arc_svg_path(CENTER, CENTER, RING_R, ARC_START, ARC_SWEEP)}" '
        f'fill="none" stroke="{BONE}" stroke-width="{fmt(RING_W)}" stroke-linecap="butt"/>'
    )
    if include_ticks:
        for ang, r0, r1, w, col in TICKS:
            x0, y0 = polar(CENTER, CENTER, r0, ang)
            x1, y1 = polar(CENTER, CENTER, r1, ang)
            parts.append(
                f'  <line x1="{fmt(x0)}" y1="{fmt(y0)}" x2="{fmt(x1)}" y2="{fmt(y1)}" '
                f'stroke="{col}" stroke-width="{fmt(w)}" stroke-linecap="butt"/>'
            )
    parts.append(f'  <circle cx="{fmt(dx)}" cy="{fmt(dy)}" r="{fmt(DOT_R)}" fill="{SIGNAL}"/>')
    parts.append("</g>")
    return "\n".join(parts)


def svg_header(w: int, h: int, label: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        f'width="{w}" height="{h}" role="img" aria-label="{label}">'
    )


def write_mark_svgs() -> None:
    mark = "\n".join(
        [
            svg_header(512, 512, "Token Dial mark: 300-degree open dial ring with signal bead"),
            "  <title>Token Dial — 余量开环 mark</title>",
            "  <desc>300-degree open ring, gap at bottom, signal #C7FF3A bead in the gap, minimal W/N/E ticks.</desc>",
            mark_svg_group(CENTER, CENTER, 1.0),
            "</svg>",
            "",
        ]
    )
    (BRAND_DIR / "mark.svg").write_text(mark, encoding="utf-8")

    icon = "\n".join(
        [
            svg_header(512, 512, "Token Dial app icon"),
            "  <title>Token Dial icon</title>",
            f'  <rect x="0" y="0" width="512" height="512" rx="112" fill="{VOID}"/>',
            mark_svg_group(CENTER, CENTER, ICON_MARK_SCALE * 0.94),
            "</svg>",
            "",
        ]
    )
    (BRAND_DIR / "icon.svg").write_text(icon, encoding="utf-8")


# ---------------------------------------------------------------- SVG wordmarks
FONT_DISPLAY = "Rajdhani, 'Arial Narrow', 'Helvetica Neue', Arial, sans-serif"
FONT_MONO = "'JetBrains Mono', 'Cascadia Mono', Consolas, 'Courier New', monospace"
FONT_CJK = "'Noto Sans SC', 'Source Han Sans SC', 'Microsoft YaHei', 'PingFang SC', sans-serif"


def wordmark_svg_group(x: float, y: float, title_size: float = 104.0, sub_size: float = 38.0) -> str:
    """Horizontal wordmark with its top-left at (x, y)."""
    title_ls = title_size * 0.05
    sub_ls = sub_size * 0.14
    title_y = y + title_size * 0.82
    sub_y = title_y + sub_size * 1.48
    return "\n".join(
        [
            f'<g transform="translate({fmt(x)} {fmt(y)})">',
            f'  <text x="0" y="{fmt(title_y)}" font-family="{FONT_DISPLAY}" font-weight="700" '
            f'font-size="{fmt(title_size)}" letter-spacing="{fmt(title_ls)}" fill="{BONE}">TOKEN DIAL</text>',
            f'  <text x="4" y="{fmt(sub_y)}" font-size="{fmt(sub_size)}" letter-spacing="{fmt(sub_ls)}">'
            f'<tspan font-family="{FONT_MONO}" font-weight="500" fill="{SIGNAL}">//</tspan>'
            f'<tspan dx="{fmt(sub_size * 0.42)}" font-family="{FONT_CJK}" font-weight="600" fill="{BONE}">配额罗盘</tspan>'
            "</text>",
            "</g>",
        ]
    )


def vertical_lockup_svg_group(cx: float, top: float, width: float = 620.0) -> str:
    mark_size = width * 0.44
    mark_x = cx - mark_size / 2
    title_size = width * 0.142
    sub_size = width * 0.060
    title_y = top + mark_size + title_size * 1.18
    sub_y = title_y + sub_size * 1.7
    parts = [
        f'<g transform="translate({fmt(mark_x)} {fmt(top)}) scale({fmt(mark_size / 512.0)})">',
        mark_svg_group(CENTER, CENTER, 1.0),
        "</g>",
        f'<text x="{fmt(cx)}" y="{fmt(title_y)}" text-anchor="middle" font-family="{FONT_DISPLAY}" '
        f'font-weight="700" font-size="{fmt(title_size)}" letter-spacing="{fmt(title_size * 0.05)}" '
        f'fill="{BONE}">TOKEN DIAL</text>',
        f'<text x="{fmt(cx)}" y="{fmt(sub_y)}" text-anchor="middle" font-size="{fmt(sub_size)}" '
        f'letter-spacing="{fmt(sub_size * 0.14)}">'
        f'<tspan font-family="{FONT_MONO}" font-weight="500" fill="{SIGNAL}">//</tspan>'
        f'<tspan dx="{fmt(sub_size * 0.42)}" font-family="{FONT_CJK}" font-weight="600" fill="{BONE}">配额罗盘</tspan>'
        "</text>",
    ]
    return "\n".join(parts)


def write_wordmark_svgs() -> None:
    # Wordmark only (no mark).
    wordmark = "\n".join(
        [
            svg_header(900, 230, "Token Dial // 配额罗盘 wordmark"),
            "  <title>Token Dial // 配额罗盘</title>",
            "  <desc>Live text wordmark. Fonts: Rajdhani Bold, JetBrains Mono Medium, Noto Sans SC SemiBold (OFL). "
            "Fallbacks are declared in font-family; see docs/technical-spec.md for portability notes.</desc>",
            wordmark_svg_group(24.0, 18.0, 104.0, 38.0),
            "</svg>",
            "",
        ]
    )
    (BRAND_DIR / "wordmark.svg").write_text(wordmark, encoding="utf-8")

    # Horizontal lockup: mark left, wordmark right.
    lock_h = "\n".join(
        [
            svg_header(1000, 260, "Token Dial horizontal lockup"),
            "  <title>Token Dial — horizontal lockup</title>",
            "  <desc>Mark at left, TOKEN DIAL // 配额罗盘 wordmark at right.</desc>",
            f'<g transform="translate(24 24) scale(0.4140625)">',
            mark_svg_group(CENTER, CENTER, 1.0),
            "</g>",
            wordmark_svg_group(270.0, 37.0, 104.0, 38.0),
            "</svg>",
            "",
        ]
    )
    (BRAND_DIR / "lockup-horizontal.svg").write_text(lock_h, encoding="utf-8")

    # Vertical lockup.
    lock_v = "\n".join(
        [
            svg_header(620, 570, "Token Dial vertical lockup"),
            "  <title>Token Dial — vertical lockup</title>",
            "  <desc>Mark centred above TOKEN DIAL // 配额罗盘.</desc>",
            vertical_lockup_svg_group(310.0, 30.0, 560.0),
            "</svg>",
            "",
        ]
    )
    (BRAND_DIR / "lockup-vertical.svg").write_text(lock_v, encoding="utf-8")

    # Combined lockup sheet (horizontal + vertical, labelled).
    sheet_text = "\n".join(
        [
            svg_header(1120, 740, "Token Dial lockup sheet"),
            "  <title>Token Dial — lockup sheet</title>",
            f'  <rect x="0" y="0" width="1120" height="740" fill="{VOID}"/>',
            f'  <text x="64" y="50" font-family="{FONT_MONO}" font-size="16" letter-spacing="2" fill="{ASH}">LOCKUP // 01 HORIZONTAL</text>',
            '<g transform="translate(60 76)">',
            '  <g transform="translate(24 24) scale(0.4140625)">',
            mark_svg_group(CENTER, CENTER, 1.0),
            "  </g>",
            wordmark_svg_group(270.0, 37.0, 104.0, 38.0),
            "</g>",
            f'  <line x1="64" y1="384" x2="1056" y2="384" stroke="{TRACK}" stroke-width="2"/>',
            f'  <text x="64" y="428" font-family="{FONT_MONO}" font-size="16" letter-spacing="2" fill="{ASH}">LOCKUP // 02 VERTICAL</text>',
            '<g transform="translate(386 438) scale(0.62)">',
            vertical_lockup_svg_group(310.0, 0.0, 560.0),
            "</g>",
            "</svg>",
            "",
        ]
    )
    (BRAND_DIR / "lockup.svg").write_text(sheet_text, encoding="utf-8")


# ---------------------------------------------------------------- Pillow raster
SS = 4  # supersampling factor


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONT_DIR / name
    f = ImageFont.truetype(str(path), size)
    if name == "NotoSansSC-VF.ttf":
        try:
            f.set_variation_by_axes([600])
        except Exception:
            pass
    return f


def draw_arc_polygon(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    width: float,
    start: float,
    sweep: float,
    fill: tuple[int, int, int, int],
    step: float = 0.5,
) -> None:
    n = max(8, int(sweep / step))
    outer: list[tuple[float, float]] = []
    inner: list[tuple[float, float]] = []
    ro = r + width / 2.0
    ri = r - width / 2.0
    for i in range(n + 1):
        a = start + sweep * i / n
        outer.append(polar(cx, cy, ro, a))
        inner.append(polar(cx, cy, ri, a))
    draw.polygon(outer + inner[::-1], fill=fill)


def render_mark(
    width: int,
    height: int,
    size: float,
    cx: float | None = None,
    cy: float | None = None,
    ss: int = SS,
) -> Image.Image:
    """Render the mark RGBA at (width, height); size = outer box of the 512 mark."""
    cx = width / 2.0 if cx is None else cx
    cy = height / 2.0 if cy is None else cy
    s = size / 512.0
    W, H = width * ss, height * ss
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ccx, ccy = cx * ss, cy * ss
    draw_arc_polygon(
        d,
        ccx,
        ccy,
        RING_R * s * ss,
        RING_W * s * ss,
        ARC_START,
        ARC_SWEEP,
        hex_rgba(BONE),
    )
    for ang, r0, r1, w, col in TICKS:
        a = math.radians(ang)
        ux, uy = math.cos(a), math.sin(a)
        px, py = -uy, ux
        half = w * s * ss / 2.0
        p0 = (ccx + ux * r0 * s * ss, ccy + uy * r0 * s * ss)
        p1 = (ccx + ux * r1 * s * ss, ccy + uy * r1 * s * ss)
        pts = [
            (p0[0] + px * half, p0[1] + py * half),
            (p1[0] + px * half, p1[1] + py * half),
            (p1[0] - px * half, p1[1] - py * half),
            (p0[0] - px * half, p0[1] - py * half),
        ]
        d.polygon(pts, fill=hex_rgba(col))
    dx, dy = polar(ccx, ccy, RING_R * s * ss, GAP_ANGLE)
    rr = DOT_R * s * ss
    d.ellipse([dx - rr, dy - rr, dx + rr, dy + rr], fill=hex_rgba(SIGNAL))
    return img.resize((width, height), Image.Resampling.LANCZOS)


def render_icon(size: int, ss: int = SS) -> Image.Image:
    W = size * ss
    icon = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(icon)
    radius = 112.0 * ss * size / 512.0
    d.rounded_rectangle([0, 0, W - 1, W - 1], radius=radius, fill=hex_rgba(VOID))
    # Render mark directly at high resolution inside the icon canvas.
    s = ICON_MARK_SCALE * 0.94 * ss * size / 512.0
    cx = cy = W / 2.0
    draw_arc_polygon(
        d, cx, cy, RING_R * s, RING_W * s, ARC_START, ARC_SWEEP, hex_rgba(BONE)
    )
    for ang, r0, r1, w, col in TICKS:
        a = math.radians(ang)
        ux, uy = math.cos(a), math.sin(a)
        px, py = -uy, ux
        half = w * s / 2.0
        p0 = (cx + ux * r0 * s, cy + uy * r0 * s)
        p1 = (cx + ux * r1 * s, cy + uy * r1 * s)
        d.polygon(
            [
                (p0[0] + px * half, p0[1] + py * half),
                (p1[0] + px * half, p1[1] + py * half),
                (p1[0] - px * half, p1[1] - py * half),
                (p0[0] - px * half, p0[1] - py * half),
            ],
            fill=hex_rgba(col),
        )
    dx, dy = polar(cx, cy, RING_R * s, GAP_ANGLE)
    rr = DOT_R * s * 1.08
    d.ellipse([dx - rr, dy - rr, dx + rr, dy + rr], fill=hex_rgba(SIGNAL))
    return icon.resize((size, size), Image.Resampling.LANCZOS)


def tracked_width(text: str, fnt: ImageFont.FreeTypeFont, tracking: float) -> float:
    if not text:
        return 0.0
    return sum(fnt.getlength(ch) for ch in text) + tracking * max(0, len(text) - 1)


def draw_tracked(
    draw: ImageDraw.ImageDraw,
    x: float,
    baseline_y: float,
    text: str,
    fnt: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    tracking: float = 0.0,
) -> float:
    cx = x
    for ch in text:
        draw.text((cx, baseline_y), ch, font=fnt, fill=fill, anchor="ls")
        cx += fnt.getlength(ch) + tracking
    return cx


def render_wordmark_block(
    scale: int = 2, title_px: int = 104, sub_px: int = 38, align: str = "left"
) -> Image.Image:
    """Return RGBA horizontal wordmark image (without mark)."""
    S = scale
    f_title = font("Rajdhani-Bold.ttf", title_px * S)
    f_mono = font("JetBrainsMono-Medium.ttf", sub_px * S)
    f_cjk = font("NotoSansSC-VF.ttf", sub_px * S)
    t_ls = title_px * 0.05 * S
    s_ls = sub_px * 0.14 * S
    title_w = tracked_width("TOKEN DIAL", f_title, t_ls)
    mono_w = tracked_width("//", f_mono, s_ls)
    cjk_w = tracked_width("配额罗盘", f_cjk, s_ls)
    gap = sub_px * 0.42 * S
    sub_w = mono_w + gap + cjk_w
    pad = 8 * S
    w = int(math.ceil(max(title_w, sub_w) + pad * 2))
    h = int(math.ceil((title_px * 0.92 + sub_px * 1.55 + 8) * S))
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x_title = pad
    x_sub = pad + 4 * S
    title_base = int(title_px * 0.82 * S) + pad
    sub_base = int(title_base + sub_px * 1.48 * S)
    draw_tracked(d, x_title, title_base, "TOKEN DIAL", f_title, hex_rgba(BONE), t_ls)
    end = draw_tracked(d, x_sub, sub_base, "//", f_mono, hex_rgba(SIGNAL), s_ls)
    draw_tracked(d, end + gap, sub_base, "配额罗盘", f_cjk, hex_rgba(BONE), s_ls)
    return img.resize((img.width // S, img.height // S), Image.Resampling.LANCZOS)


def render_vertical_block(scale: int = 2, width: int = 560) -> Image.Image:
    """Return RGBA vertical lockup (mark above wordmark)."""
    S = scale
    W = width * S
    mark_size = int(width * 0.44 * S)
    title_px = int(width * 0.142 * S)
    sub_px = int(width * 0.060 * S)
    f_title = font("Rajdhani-Bold.ttf", title_px)
    f_mono = font("JetBrainsMono-Medium.ttf", sub_px)
    f_cjk = font("NotoSansSC-VF.ttf", sub_px)
    t_ls = title_px * 0.05
    s_ls = sub_px * 0.14
    title_w = tracked_width("TOKEN DIAL", f_title, t_ls)
    mono_w = tracked_width("//", f_mono, s_ls)
    cjk_w = tracked_width("配额罗盘", f_cjk, s_ls)
    gap = sub_px * 0.42
    sub_w = mono_w + gap + cjk_w
    title_base = mark_size + int(title_px * 1.18)
    sub_base = title_base + int(sub_px * 1.7)
    H = sub_base + int(sub_px * 0.6)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    mark = render_mark(mark_size, mark_size, mark_size, ss=SS)
    img.alpha_composite(mark, ((W - mark_size) // 2, 0))
    d = ImageDraw.Draw(img)
    draw_tracked(
        d, (W - title_w) / 2, title_base, "TOKEN DIAL", f_title, hex_rgba(BONE), t_ls
    )
    sx = (W - sub_w) / 2
    end = draw_tracked(d, sx, sub_base, "//", f_mono, hex_rgba(SIGNAL), s_ls)
    draw_tracked(d, end + gap, sub_base, "配额罗盘", f_cjk, hex_rgba(BONE), s_ls)
    return img.resize((width, int(round(H / S))), Image.Resampling.LANCZOS)


def png_ihdr(path: Path) -> dict:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"not png: {path}"
    length = struct.unpack(">I", data[8:12])[0]
    ctype = data[12:16]
    assert ctype == b"IHDR" and length == 13, f"bad IHDR: {path}"
    w, h, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", data[16:29])
    return {
        "width": w,
        "height": h,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "color_model": {6: "RGBA", 2: "RGB", 0: "L", 3: "P", 4: "LA"}.get(color_type, str(color_type)),
        "interlace": interlace,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def build_assets() -> None:
    BRAND_DIR.mkdir(parents=True, exist_ok=True)
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

    write_mark_svgs()
    write_wordmark_svgs()

    # 512 preview master, then downsample for the 64x64 Ideas icon.
    icon512 = render_icon(512)
    icon512.save(BRAND_DIR / "icon-512.png", format="PNG", optimize=True)

    # Downsample from the supersampled 2048 master for crisp 64px edges.
    icon64_master = render_icon(64, ss=8)
    icon64 = icon64_master.resize((64, 64), Image.Resampling.LANCZOS)
    icon64.save(BRAND_DIR / "icon-64.png", format="PNG", optimize=True)

    # Extra design/brand previews (not required by Ideas, handy for docs).
    render_mark(512, 512, 512).save(BRAND_DIR / "mark-512.png", format="PNG", optimize=True)
    render_wordmark_block(scale=2).save(BRAND_DIR / "wordmark.png", format="PNG", optimize=True)

    # Evidence: zoomed 64px icon (nearest neighbour, 4x) and full brand sheet.
    zoom = icon64.resize((256, 256), Image.Resampling.NEAREST)
    bg = Image.new("RGBA", (256 + 64, 256 + 64), hex_rgba(PANEL))
    bg.alpha_composite(zoom, (32, 32))
    bg.save(EVIDENCE_DIR / "icon-64-zoom4x.png", format="PNG", optimize=True)

    # Brand sheet.
    W, H = 1400, 1190
    sheet = Image.new("RGBA", (W, H), hex_rgba(VOID))
    d = ImageDraw.Draw(sheet)
    f_mono14 = font("JetBrainsMono-Medium.ttf", 14)
    f_mono16 = font("JetBrainsMono-Medium.ttf", 16)
    f_mono20 = font("JetBrainsMono-Medium.ttf", 20)
    f_cjk16 = font("NotoSansSC-VF.ttf", 16)
    f_cjk20 = font("NotoSansSC-VF.ttf", 20)

    # Header (CJK must use the CJK face; JetBrains Mono has no Han glyphs).
    end = draw_tracked(d, 56, 58, "TOKEN DIAL // ", f_mono20, hex_rgba(BONE), 2.0)
    draw_tracked(d, end, 58, "配额罗盘", f_cjk20, hex_rgba(BONE), 1.6)
    end = draw_tracked(d, 56, 88, "RUNWAY // ", f_mono16, hex_rgba(ASH), 1.6)
    draw_tracked(d, end, 88, "余量开环", f_cjk16, hex_rgba(ASH), 1.6)
    draw_tracked(d, 1030, 58, "v0.1 // 2026-12-21", f_mono16, hex_rgba(ASH), 1.2)
    d.line([(56, 112), (1344, 112)], fill=hex_rgba(TRACK), width=2)

    # Row 1: icon 176 + mark 212 + horizontal lockup (fitted to 690 px wide).
    icon_small = icon512.resize((176, 176), Image.Resampling.LANCZOS)
    sheet.alpha_composite(icon_small, (64, 152))
    sheet.alpha_composite(render_mark(212, 212, 212), (292, 134))
    wm = render_wordmark_block(scale=3)
    target_w = 690
    wm_s = wm.resize((target_w, int(round(wm.height * target_w / wm.width))), Image.Resampling.LANCZOS)
    sheet.alpha_composite(wm_s, (540, 150))
    draw_tracked(d, 64, 366, "ICON 64 SOURCE // 176 px preview", f_mono14, hex_rgba(ASH), 1.2)
    draw_tracked(d, 540, 366, "LOCKUP HORIZONTAL // mark + wordmark", f_mono14, hex_rgba(ASH), 1.2)
    d.line([(56, 398), (1344, 398)], fill=hex_rgba(TRACK), width=2)

    # Row 2: mark 256, app icons on carbon, small sizes.
    y0 = 430
    draw_tracked(d, 64, y0 + 18, "MARK // 256 px", f_mono14, hex_rgba(ASH), 1.2)
    sheet.alpha_composite(render_mark(256, 256, 256), (64, y0 + 36))
    draw_tracked(d, 372, y0 + 18, "APP ICON // 160 / 96 / 64 / 32", f_mono14, hex_rgba(ASH), 1.2)
    d.rounded_rectangle([372, y0 + 34, 372 + 316, y0 + 34 + 236], radius=4, fill=hex_rgba(CARBON))
    sheet.alpha_composite(icon512.resize((160, 160), Image.Resampling.LANCZOS), (390, y0 + 72))
    sheet.alpha_composite(icon64.resize((96, 96), Image.Resampling.LANCZOS), (572, y0 + 72))
    sheet.alpha_composite(icon64, (572, y0 + 182))
    sheet.alpha_composite(icon64.resize((32, 32), Image.Resampling.LANCZOS), (652, y0 + 212))
    draw_tracked(d, 730, y0 + 64, "64 × 64 RGBA PNG", f_mono16, hex_rgba(BONE), 1.0)
    draw_tracked(d, 730, y0 + 92, "color type 6 · bit depth 8", f_mono14, hex_rgba(ASH), 0.8)
    draw_tracked(d, 730, y0 + 116, "non-interlaced · ≤ 64 KiB", f_mono14, hex_rgba(ASH), 0.8)
    draw_tracked(d, 730, y0 + 140, "actual: %s bytes" % (BRAND_DIR.joinpath("icon-64.png").stat().st_size if (BRAND_DIR / "icon-64.png").exists() else "pending"), f_mono14, hex_rgba(SIGNAL), 0.8)
    draw_tracked(d, 730, y0 + 190, "small sizes // 24 · 32 · 48", f_mono14, hex_rgba(ASH), 0.8)
    for i, s in enumerate((24, 32, 48)):
        sheet.alpha_composite(icon64.resize((s, s), Image.Resampling.LANCZOS), (1012 + i * 60, y0 + 212 - s))
    d.line([(56, 728), (1344, 728)], fill=hex_rgba(TRACK), width=2)

    # Row 3: vertical lockup + palette.
    draw_tracked(d, 64, 770, "LOCKUP VERTICAL", f_mono14, hex_rgba(ASH), 1.2)
    vert = render_vertical_block(scale=2, width=430)
    sheet.alpha_composite(vert, (64, 792))
    draw_tracked(d, 700, 770, "PALETTE // CORE + SIGNAL", f_mono14, hex_rgba(ASH), 1.2)
    swatches = [
        ("void", VOID, "#000000"),
        ("carbon", CARBON, "#14171A"),
        ("bone", BONE, "#F0EEE4"),
        ("ash", ASH, "#8A8F98"),
        ("track", TRACK, "#2A2E35"),
        ("signal", SIGNAL, "#C7FF3A"),
    ]
    for i, (name, col, hx) in enumerate(swatches):
        y = 796 + i * 50
        d.rounded_rectangle([700, y, 760, y + 34], radius=2, fill=hex_rgba(col), outline=hex_rgba(TRACK))
        draw_tracked(d, 782, y + 15, name.upper(), f_mono16, hex_rgba(BONE), 1.2)
        draw_tracked(d, 916, y + 15, hx, f_mono16, hex_rgba(ASH), 1.0)
    draw_tracked(d, 700, 1132, "余量开环 // RUNWAY", f_cjk20, hex_rgba(ASH), 1.0)

    sheet.convert("RGB").save(EVIDENCE_DIR / "preview-sheet.png", format="PNG", optimize=True)

    # Checks.
    files = {}
    for p in sorted(list(BRAND_DIR.glob("*")) + list(EVIDENCE_DIR.glob("*.png"))):
        if p.suffix.lower() == ".png":
            info = png_ihdr(p)
            info["relative_path"] = p.relative_to(ROOT).as_posix()
            files[info["relative_path"]] = info
    icon64_info = png_ihdr(BRAND_DIR / "icon-64.png")
    icon512_info = png_ihdr(BRAND_DIR / "icon-512.png")
    icon_ok = (
        icon64_info["width"] == 64
        and icon64_info["height"] == 64
        and icon64_info["bit_depth"] == 8
        and icon64_info["color_type"] == 6
        and icon64_info["interlace"] == 0
        and 1 <= icon64_info["bytes"] <= 65536
    )
    checks = {
        "generated_by": "tools/make_brand_assets.py",
        "mark": {
            "name": "余量开环 / RUNWAY open dial",
            "geometry": {
                "viewBox": [0, 0, 512, 512],
                "center": [CENTER, CENTER],
                "ring_radius": RING_R,
                "ring_stroke": RING_W,
                "arc_degrees": ARC_SWEEP,
                "arc_start_deg": ARC_START,
                "arc_end_deg": ARC_END % 360,
                "gap_center_deg": GAP_ANGLE,
                "signal_dot_radius": DOT_R,
                "ticks": [
                    {"angle_deg": a, "r_inner": r0, "r_outer": r1, "width": w, "color": c}
                    for a, r0, r1, w, c in TICKS
                ],
                "icon_mark_scale": ICON_MARK_SCALE * 0.94,
            },
            "palette": {
                "void": VOID,
                "carbon": CARBON,
                "bone": BONE,
                "ash": ASH,
                "track": TRACK,
                "signal": SIGNAL,
            },
            "originality_notes": [
                "300-degree open ring with a single 60-degree bottom gap and a signal bead inside the gap.",
                "No vertical legs, no letters, no monogram; three minimal compass ticks (W/N/E) only.",
                "Not derived from Marathon, ARC Raiders or Cyberpunk logos; lime signal #C7FF3A is used only on the bead and wordmark slashes.",
            ],
        },
        "icon_64": {
            **icon64_info,
            "requirements": {
                "width": 64,
                "height": 64,
                "png_bit_depth": 8,
                "png_color_type": 6,
                "interlace": 0,
                "max_bytes": 65536,
            },
            "pass": icon_ok,
        },
        "icon_512_preview": icon512_info,
        "files": files,
        "wordmark": {
            "text": ["TOKEN DIAL", "// 配额罗盘"],
            "fonts": [
                "Rajdhani Bold (OFL) — TOKEN DIAL",
                "JetBrains Mono Medium (OFL) — //",
                "Noto Sans SC SemiBold via VF weight 600 (OFL) — 配额罗盘",
            ],
            "svg_text_note": "SVG wordmarks use live <text> with font-family fallbacks; PNG previews use bundled fonts and are the portable visual reference.",
        },
    }
    (EVIDENCE_DIR / "checks.json").write_text(
        json.dumps(checks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("icon-64:", icon64_info["bytes"], "bytes,", icon64_info["width"], "x", icon64_info["height"],
          "color_type", icon64_info["color_type"], "OK" if icon_ok else "FAIL")
    print("icon-512:", icon512_info["bytes"], "bytes")
    print("preview-sheet:", (EVIDENCE_DIR / "preview-sheet.png").stat().st_size, "bytes")


if __name__ == "__main__":
    build_assets()
