#!/usr/bin/env python3
"""Build final v2.7.0 release media (covers + gallery) from verified device shots.

All gallery tiles are byte-identical copies of real v2.7 device captures stored
under evidence/firmware/v2.7/. Only the 16:9 and 1:1 covers are composed graphics
using those captures (no device pixels are modified in the gallery).

Run from the token_dial repo root:
    python -X utf8 tools/build_release_assets.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "evidence" / "firmware" / "v2.7"
OUT = ROOT / "release" / "media"
FONTS = ROOT / "assets" / "fonts"

BG = (5, 6, 5)
TRACK = (44, 49, 43)
BONE = (237, 234, 224)
ASH = (142, 147, 138)
ACCENT = (165, 207, 41)

RAJ_B = FONTS / "Rajdhani-Bold.ttf"
RAJ_SB = FONTS / "Rajdhani-SemiBold.ttf"
MONO = FONTS / "JetBrainsMono-Medium.ttf"
NOTO = FONTS / "NotoSansSC-VF.ttf"


def font(path: Path, size: int, weight: int | None = None):
    f = ImageFont.truetype(str(path), size)
    if weight is not None and path == NOTO:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def paste_round(im: Image.Image, tile_path: Path, x: int, y: int, size: int,
                border=TRACK, bw: int = 2):
    im.paste(_rounded(tile_path, size, border, bw), (x, y), _rounded_mask(size))


def _rounded_mask(size: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=18, fill=255)
    return mask


def _rounded(tile_path: Path, size: int, border, bw: int) -> Image.Image:
    tile = Image.open(tile_path).convert("RGB").resize((size, size), Image.LANCZOS)
    canvas = Image.new("RGB", (size, size), border)
    canvas.paste(tile.resize((size - 2 * bw, size - 2 * bw), Image.LANCZOS), (bw, bw))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=18, outline=border, width=bw)
    out = Image.new("RGB", (size, size), BG)
    out.paste(canvas, (0, 0), _rounded_mask(size))
    return out


def ring_emblem(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int, width: int, color):
    import math
    box = [cx - r, cy - r, cx + r, cy + r]
    d.arc(box, 120, 60, fill=TRACK, width=width)
    d.arc(box, 120, 60, fill=color, width=width)
    a = math.radians(60)
    px = cx + (r - width / 2) * math.cos(a)
    py = cy + (r - width / 2) * math.sin(a)
    rad = width * 0.62
    d.ellipse([px - rad, py - rad, px + rad, py + rad], fill=color)


def cover_16x9(main: Path, hub: Path, night: Path, out: Path):
    W, H = 1920, 1080
    im = Image.new("RGB", (W, H), BG)
    grad = Image.new("RGB", (W, H), (0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(H):
        v = int(6 + 10 * (y / H))
        gd.line([(0, y), (W, y)], fill=(v, v + 2, v))
    im = Image.blend(im, grad, 0.55)
    d = ImageDraw.Draw(im)

    ring_emblem(d, 112, 112, 36, 7, ACCENT)
    d.text((168, 88), "AGENT VANE", font=font(RAJ_B, 30), fill=BONE)
    d.text((168, 122), "DESKTOP QUOTA GAUGE // 桌面配额仪表", font=font(NOTO, 16, 500), fill=ASH)

    d.text((96, 232), "TOKEN DIAL", font=font(RAJ_B, 164), fill=BONE)
    d.text((102, 402), "配额罗盘", font=font(NOTO, 74, 800), fill=BONE)
    d.line([(102, 520), (760, 520)], fill=TRACK, width=2)

    d.text((102, 560), "还剩多少，一眼知道。", font=font(NOTO, 40, 600), fill=BONE)
    d.text((102, 622), "Know your runway.", font=font(RAJ_SB, 46), fill=ACCENT)

    d.text((102, 730), "Claude Code · Codex · OpenCode", font=font(RAJ_SB, 32), fill=BONE)
    d.text((102, 782), "5H / WK / 30D 窗口 · LIVE / STALE / DEMO 状态提示",
           font=font(NOTO, 23, 500), fill=ASH)
    d.text((102, 830), "电脑端 Host Bridge 通过 USB 发送数据",
           font=font(NOTO, 22, 400), fill=ASH)
    d.text((102, 870), "API 密钥只留电脑 · 固件离线运行 · 本地 Web 控制台",
           font=font(NOTO, 22, 400), fill=ASH)

    d.line([(96, 974), (1824, 974)], fill=TRACK, width=1)
    d.text((96, 998), "ESP-Mosaico · ESP32-S31 · 480×480 AMOLED",
           font=font(MONO, 18), fill=ASH)
    d.text((96, 1030), "v2.7.0 · 2027-01-01 · 真机截图 · Agent Vane / Token Dial",
           font=font(NOTO, 18, 400), fill=ASH)

    paste_round(im, main, 1036, 246, 520)
    d.text((1040, 778), "主屏：剩余额度与重置倒计时",
           font=font(NOTO, 18, 500), fill=BONE)
    d.text((1040, 808), "5H / WK / 30D 窗口，一眼看到还剩多少",
           font=font(NOTO, 15, 400), fill=ASH)

    paste_round(im, hub, 1584, 130, 270)
    d.text((1588, 412), "设置：六个常用入口",
           font=font(NOTO, 17, 500), fill=BONE)

    paste_round(im, night, 1584, 500, 270)
    d.text((1588, 782), "待机：时间与剩余额度",
           font=font(NOTO, 17, 500), fill=BONE)

    d.line([(1036, 842), (1854, 842)], fill=TRACK, width=1)
    d.text((1036, 858), "480×480 AMOLED 真机画面，无外部素材",
           font=font(NOTO, 17, 400), fill=ASH)
    im.save(out, optimize=True)


def cover_1x1(main: Path, detail: Path, night: Path, about: Path, out: Path):
    W = H = 1600
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    ring_emblem(d, 118, 112, 34, 7, ACCENT)
    d.text((172, 86), "AGENT VANE", font=font(RAJ_B, 30), fill=BONE)
    d.text((172, 120), "DESKTOP QUOTA GAUGE // 桌面配额仪表", font=font(NOTO, 16, 500), fill=ASH)
    d.text((96, 176), "TOKEN DIAL", font=font(RAJ_B, 122), fill=BONE)
    d.text((800, 206), "配额罗盘", font=font(NOTO, 58, 800), fill=BONE)
    d.text((100, 306), "还剩多少，一眼知道。 / Know your runway.",
           font=font(NOTO, 28, 500), fill=ASH)
    d.line([(96, 352), (1504, 352)], fill=TRACK, width=2)

    tiles = [
        (main, "主屏 · 剩余额度与重置时间"),
        (detail, "详情 · 消耗速度与预计耗尽"),
        (about, "关于 · 隐私说明与手势"),
        (night, "NIGHT DIAL · 夜间免打扰"),
    ]
    size = 456
    gap_x = 40
    row_gap = 76
    x0 = (W - (2 * size + gap_x)) // 2
    y0 = 372
    for i, (path, cap) in enumerate(tiles):
        r, c = divmod(i, 2)
        x = x0 + c * (size + gap_x)
        y = y0 + r * (size + row_gap)
        paste_round(im, path, x, y, size)
        cf = font(NOTO, 17, 500)
        bb = d.textbbox((0, 0), cap, font=cf)
        cw = bb[2] - bb[0]
        d.text((x + (size - cw) // 2, y + size + 10), cap, font=cf, fill=ASH)

    d.line([(96, 1476), (1504, 1476)], fill=TRACK, width=1)
    d.text((96, 1496), "ESP-Mosaico · ESP32-S31 · 480×480 AMOLED · 真机截图 v2.7.0",
           font=font(NOTO, 21, 500), fill=ASH)
    d.text((96, 1530), "v2.7.0 · 2027-01-01 · Agent Vane · Token Dial / 配额罗盘",
           font=font(NOTO, 19, 400), fill=ASH)
    im.save(out, optimize=True)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    sources = {
        "01_main_live_5h.png": EV / "release-shots" / "v27_main_live_5h.png",
        "02_detail_pulse.png": EV / "release-shots" / "v27_detail_pulse.png",
        "03_hub.png": EV / "release-shots" / "v27_hub.png",
        "04_night_dial_full_day.png": EV / "device" / "standby_live_full_day.png",
        "05_night_dial_lite_night.png": EV / "device" / "standby_live_lite_night.png",
        "06_stale_retention.png": EV / "final" / "v2_stale_retention.png",
        "07_about.png": EV / "release-shots" / "v27_about.png",
        "08_system.png": EV / "release-shots" / "v27_system.png",
        "09_week.png": EV / "release-shots" / "v27_week.png",
    }
    missing = [str(p) for p in sources.values() if not p.is_file()]
    if missing:
        raise SystemExit("missing source screenshots: " + ", ".join(missing))
    manifest = {"schema": "token-dial/release-media/1", "version": "2.7.0",
                "generated_from": "evidence/firmware/v2.7", "gallery": [], "covers": []}
    for name, src in sources.items():
        dst = OUT / name
        shutil.copy2(src, dst)
        im = Image.open(dst)
        manifest["gallery"].append({
            "path": f"media/{name}", "source": str(src.relative_to(ROOT)).replace("\\", "/"),
            "bytes": dst.stat().st_size, "sha256": sha256(dst),
            "size": list(im.size), "kind": "real_device_v2.7",
        })
    main_shot = OUT / "01_main_live_5h.png"
    detail = OUT / "02_detail_pulse.png"
    hub = OUT / "03_hub.png"
    night = OUT / "05_night_dial_lite_night.png"
    about = OUT / "07_about.png"
    cover16 = OUT / "00_cover_16x9.png"
    cover11 = OUT / "00_cover_1x1.png"
    cover_16x9(main_shot, hub, night, cover16)
    cover_1x1(main_shot, detail, night, about, cover11)
    manifest["covers"] = [
        {"path": "media/00_cover_16x9.png", "bytes": cover16.stat().st_size,
         "sha256": sha256(cover16), "size": [1920, 1080], "kind": "composed_from_v2.7_device_shots"},
        {"path": "media/00_cover_1x1.png", "bytes": cover11.stat().st_size,
         "sha256": sha256(cover11), "size": [1600, 1600], "kind": "composed_from_v2.7_device_shots"},
    ]
    (ROOT / "release" / "media-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"gallery": len(manifest["gallery"]), "covers": len(manifest["covers"]),
                      "out": str(OUT)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
