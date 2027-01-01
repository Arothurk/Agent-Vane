#!/usr/bin/env python3
"""Generate prebuilt device display bundles (display/1 + MIFF/1 fonts + icon).

The official generated mode needs freetype-py + host libraqm. On hosts without
that runtime, the publishing protocol also supports prebuilt display bundles;
this script produces valid MIFF/1 fonts and display.json for both device locales
using Pillow's bundled FreeType (simple Latin/CJK names and descriptions).

Run from token_dial repo root:
    python -X utf8 tools/build_device_display.py
"""
from __future__ import annotations

import json
import re
import shutil
import struct
from pathlib import Path

from PIL import Image, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_PATH = ROOT / "assets" / "fonts" / "NotoSansSC-VF.ttf"
ICON_PATH = ROOT / "design" / "brand" / "icon-64.png"
OUT = ROOT / "release" / "device"
PRESENTATIONS = {
    "zh-CN": {
        "name": "Token Dial · 配额罗盘",
        "description": "放在桌边的 AI 编程配额小仪表：显示 Claude Code、Codex、OpenCode 还剩多少额度、何时重置。超过 15 秒没有新数据时，会保留上次读数并标明多久没更新；API 密钥只留在电脑上。",
    },
    "en": {
        "name": "Token Dial · Quota Compass",
        "description": "A desk-side quota gauge for AI coding tools: shows how much Claude Code, Codex and OpenCode have left and when they reset. If data stops for 15 seconds, it keeps the last reading and shows its age; API keys stay on your computer.",
    },
}
BLOCKS = (("name", 328, 84, 28, 600), ("description", 416, 176, 20, 500))


def pil_font(px: int, weight: int) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONT_PATH), px)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


class FontBuilder:
    def __init__(self, px: int, weight: int):
        self.px = px
        self.font = pil_font(px, weight)
        self.ascender, self.descender = self.font.getmetrics()
        self.line_height = max(1, self.ascender + self.descender)
        self.glyphs: dict[str, tuple[int, int, int, int, int, int, bytes]] = {}

    def glyph(self, ch: str):
        if ch in self.glyphs:
            return self.glyphs[ch]
        advance = int(round(self.font.getlength(ch) * 64))
        mask, (ox, oy) = self.font.getmask2(ch, mode="L")
        w, h = mask.size
        alpha = bytes(mask)
        if w <= 0 or h <= 0 or not alpha:
            w = h = 0
            left = top = 0
            alpha = b""
        else:
            left = int(ox)
            top = int(self.ascender - oy)
        gid = len(self.glyphs) + 1
        self.glyphs[ch] = (gid, left, top, w, h, advance, alpha)
        return self.glyphs[ch]

    @staticmethod
    def tokens(text: str):
        return re.findall(r"[A-Za-z0-9_./:+%=-]+|\s+|.", text)

    def layout(self, text: str, width: int, height: int):
        max_adv = (width - 12) * 64
        lines: list[str] = []
        for para in text.split("\n"):
            cur = ""
            for tok in self.tokens(para):
                if tok.isspace() and not cur:
                    continue
                cand = cur + tok
                if cur and self.font.getlength(cand) * 64 > max_adv:
                    lines.append(cur.rstrip())
                    cur = tok.lstrip()
                else:
                    cur = cand
            lines.append(cur.rstrip())
        runs: list[list[int]] = []
        for li, line in enumerate(lines):
            if not line:
                continue
            base_x = 4
            # Reserve room for a possible negative left bearing.
            min_left = min(self.glyph(ch)[1] for ch in line)
            if min_left < 0:
                base_x -= min_left
            baseline = li * self.line_height + self.ascender
            pen = 0.0
            for ch in line:
                gid, left, top, w, h, advance, _ = self.glyph(ch)
                x = base_x + int(round(pen))
                run_x = x
                if w and h:
                    if not (0 <= run_x + left and run_x + left + w <= width):
                        raise ValueError(f"glyph horizontal overflow in {text!r}")
                    if not (0 <= baseline - top and baseline - top + h <= height):
                        raise ValueError(f"glyph vertical overflow in {text!r}: {ch!r} line {li}")
                runs.append([gid, run_x, baseline])
                pen += advance / 64.0
        if text and not runs:
            raise ValueError("empty run list")
        return {"text": text, "width": width, "height": height, "glyphs": runs}

    def encode(self) -> bytes:
        if not self.glyphs:
            self.glyph(" ")
        items = sorted(self.glyphs.values(), key=lambda g: g[0])
        count = len(items)
        offset = 24 + 20 * count
        table = bytearray()
        data = bytearray()
        for gid, left, top, w, h, advance, alpha in items:
            if not (0 < gid <= 512 and w <= 192 and h <= 192 and
                    abs(left) <= 192 and abs(top) <= 192 and abs(advance) <= 192 * 64):
                raise ValueError("font metric exceeds MIFF limits")
            table += struct.pack("<IIHHhhi", gid, offset, w, h, left, top, advance)
            data += alpha
            offset += len(alpha)
        if not (0 < count <= 512 and 0 < self.px <= 96 and
                0 < self.line_height <= 192 and offset <= 1024 * 1024):
            raise ValueError("font exceeds MIFF limits")
        header = struct.pack("<4sHHIHHHHI", b"MIFF", 1, 24, offset, count,
                             self.px, self.line_height, 0, 24)
        return header + bytes(table) + bytes(data)


def build_locale(locale: str, spec: dict[str, str]) -> None:
    d = OUT / locale
    d.mkdir(parents=True, exist_ok=True)
    doc: dict = {"schema": "mosaico-ideas/display/1", "locale": locale,
                 "icon": "icon.png"}
    for field, width, height, px, weight in BLOCKS:
        fb = FontBuilder(px, weight)
        block = fb.layout(spec[field], width, height)
        fname = "title.mif" if field == "name" else "body.mif"
        block["font"] = fname
        (d / fname).write_bytes(fb.encode())
        doc[field] = block
    shutil.copy2(ICON_PATH, d / "icon.png")
    raw = (json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    if len(raw) > 32768:
        raise ValueError("display.json exceeds 32 KiB")
    (d / "display.json").write_bytes(raw)
    total = sum(p.stat().st_size for p in d.iterdir() if p.is_file())
    if total > 1024 * 1024:
        raise ValueError("locale display exceeds 1 MiB")
    print(locale, "display.json", len(raw), "files", sorted(p.name for p in d.iterdir()),
          "total", total)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for locale, spec in PRESENTATIONS.items():
        build_locale(locale, spec)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
