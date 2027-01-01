#!/usr/bin/env python3
"""Build crisp OFL bitmap font tables for Token Dial (v0.3 faces + v0.4 CJK).

What this script does
---------------------
* Rasterizes every supported glyph 1:1 at each required pixel size with
  Pillow/FreeType into a tightly cropped 8-bit alpha mask (grayscale mode "L",
  anchored at left/baseline, no scaling afterwards).
* Uses the OFL fonts shipped in token_dial/assets/fonts:
    AV_FACE_DISPLAY      -> Rajdhani-SemiBold.ttf
    AV_FACE_DISPLAY_BOLD -> Rajdhani-Bold.ttf
    AV_FACE_MONO         -> JetBrainsMono-Medium.ttf
    AV_FACE_CJK          -> NotoSansSC-VF.ttf (wght=500 Medium; ASCII +
                            symbols + curated non-ASCII set from
                            av_ui_cjk_strings.txt)
  Legacy faces fall back to JetBrainsMono-Medium.ttf, then
  NotoSansSC-VF.ttf. The CJK face has no fallback: any missing character is
  reported as MISSING and fails the build. If a required character is still
  missing the script stops with a clear error (never bakes a blank or .notdef
  glyph).
* Losslessly packs each alpha mask with PackBits (same format decoded by
  av_font.c: ctrl < 128 -> literal run of ctrl+1 bytes; ctrl >= 128 -> repeat
  the next byte 257-ctrl times) and writes C tables to the Token Dial firmware
  component directory:
    av_font_data_display.c
    av_font_data_display_bold.c
    av_font_data_mono.c
    av_font_data_cjk.c (v0.4, AV_FACE_CJK)
  (the hand-written av_font_internal.h / av_font.c consume these tables).
* Renders a 480x480 typography preview to
  token_dial/evidence/polish-v0.3/fonts/font-preview.png (legacy) and
  token_dial/evidence/polish-v0.4/fonts/cjk-preview.png (CJK) using the very
  same generated glyph masks, metrics and integer pen/layout math as the C
  code.
* Writes font-report.json (legacy) and cjk-report.json (CJK) with covered
  sizes/characters, missing-glyph details, data sizes, hashes and the
  generation timestamp.

Requirements: Python 3.10+ and Pillow (FreeType). No other third-party
packages are required. The output is deterministic except for the timestamp
and the hashes/paths inside the report.

Usage:
    python token_dial/tools/build_firmware_fonts.py
    python token_dial/tools/build_firmware_fonts.py --only cjk
    python token_dial/tools/build_firmware_fonts.py --out-dir DIR --evidence-dir DIR
    python token_dial/tools/build_firmware_fonts.py --preview-only
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as exc:  # pragma: no cover - environment guard
    raise SystemExit("ERROR: Pillow is required (python -c 'import PIL')") from exc

# ---------------------------------------------------------------------------
# Paths and contract constants
# ---------------------------------------------------------------------------
SCRIPT_DIR = Path(__file__).resolve().parent
TOKEN_DIAL_ROOT = SCRIPT_DIR.parent
FONT_DIR = TOKEN_DIAL_ROOT / "assets" / "fonts"
DEFAULT_OUT_DIR = (
    TOKEN_DIAL_ROOT.parent
    / "agent_vane_ws"
    / "projects"
    / "token_dial"
    / "components"
    / "app_game_runtime"
)
DEFAULT_EVIDENCE_DIR = TOKEN_DIAL_ROOT / "evidence" / "polish-v0.3" / "fonts"
DEFAULT_CJK_EVIDENCE_DIR = TOKEN_DIAL_ROOT / "evidence" / "polish-v0.4" / "fonts"
DEFAULT_CJK_STRINGS_FILE = DEFAULT_OUT_DIR / "av_ui_cjk_strings.txt"

AV_FONT_GLYPH_COUNT = 103
ASCII_CODEPOINTS = list(range(0x20, 0x7F))  # 95 characters, space..tilde
EXTRA_CHARACTERS = [
    (0x00B7, "·", "MIDDLE DOT", "middle dot"),
    (0x2013, "–", "EN DASH", "en dash"),
    (0x2014, "—", "EM DASH", "em dash"),
    (0x2192, "→", "RIGHTWARDS ARROW", "right arrow"),
    (0x2190, "←", "LEFTWARDS ARROW", "left arrow"),
    (0x2248, "≈", "ALMOST EQUAL TO", "almost equal"),
    (0x25CF, "●", "BLACK CIRCLE", "black circle"),
    (0x2022, "•", "BULLET", "bullet"),
]
ALL_CHARACTERS = [
    (cp, chr(cp), f"U+{cp:04X}", None) for cp in ASCII_CODEPOINTS
] + [(cp, ch, f"U+{cp:04X}", note) for cp, ch, _name, note in EXTRA_CHARACTERS]
assert len(ALL_CHARACTERS) == AV_FONT_GLYPH_COUNT

# Glyph index order must match av_font_internal.h:
# ASCII 32..126 -> 0..94, then the eight EXTRA_CHARACTERS in the order above.
EXTRA_INDEX = {cp: 95 + i for i, (cp, _ch, _name, _note) in enumerate(EXTRA_CHARACTERS)}

FONTS = {
    "Rajdhani-SemiBold.ttf": "Rajdhani SemiBold",
    "Rajdhani-Bold.ttf": "Rajdhani Bold",
    "JetBrainsMono-Medium.ttf": "JetBrains Mono Medium",
    "NotoSansSC-VF.ttf": "Noto Sans SC VF",
}
FALLBACK_ORDER = ["JetBrainsMono-Medium.ttf", "NotoSansSC-VF.ttf"]

FACES = [
    {
        "key": "display",
        "prefix": "av_fdisp",
        "enum": "AV_FACE_DISPLAY",
        "label": "AV_FACE_DISPLAY (Rajdhani SemiBold)",
        "primary": "Rajdhani-SemiBold.ttf",
        "file": "av_font_data_display.c",
        "table": "av_font_data_display",
        "sizes": [18, 20, 22, 24, 26, 28, 30, 32, 36, 40, 48, 64],
    },
    {
        "key": "display_bold",
        "prefix": "av_fbold",
        "enum": "AV_FACE_DISPLAY_BOLD",
        "label": "AV_FACE_DISPLAY_BOLD (Rajdhani Bold)",
        "primary": "Rajdhani-Bold.ttf",
        "file": "av_font_data_display_bold.c",
        "table": "av_font_data_display_bold",
        "sizes": [18, 20, 22, 24, 26, 28, 32, 36, 40, 48, 64, 88, 104, 112],
    },
    {
        "key": "mono",
        "prefix": "av_fmono",
        "enum": "AV_FACE_MONO",
        "label": "AV_FACE_MONO (JetBrains Mono Medium)",
        "primary": "JetBrainsMono-Medium.ttf",
        "file": "av_font_data_mono.c",
        "table": "av_font_data_mono",
        "sizes": [12, 13, 14, 16, 18, 20],
    },
]

# v0.4 CJK face. NotoSansSC-VF default instance is Thin (wght=100); use Medium
# (wght=500) for readable 12-36px UI text. No fallback font: every character
# must exist in Noto Sans SC or the build fails with MISSING.
CJK_FACE = {
    "key": "cjk",
    "prefix": "av_fcjk",
    "enum": "AV_FACE_CJK",
    "label": "AV_FACE_CJK (Noto Sans SC Medium)",
    "primary": "NotoSansSC-VF.ttf",
    "variation": "Medium",
    "allow_fallback": False,
    "file": "av_font_data_cjk.c",
    "table": "av_font_data_cjk",
    "sizes": [12, 13, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36],
}

SENTINEL_CHAR = "\U0010FFFF"  # noncharacter: FreeType renders .notdef


class FontBuildError(RuntimeError):
    """Raised with an explicit message when glyph/coverage generation fails."""


# ---------------------------------------------------------------------------
# FreeType / Pillow helpers
# ---------------------------------------------------------------------------
_font_cache: dict[tuple[str, int, object], ImageFont.FreeTypeFont] = {}
_sentinel_cache: dict[tuple[str, int, object], tuple] = {}


def font_path(name: str) -> Path:
    path = FONT_DIR / name
    if not path.is_file():
        raise FontBuildError(f"required font file missing: {path}")
    return path


def get_font(name: str, px: int, variation=None) -> ImageFont.FreeTypeFont:
    """Load (and cache) a FreeType font, optionally selecting a VF instance.

    variation may be a named instance ("Medium") or a list of axis values.
    """
    key = (name, px, variation)
    font = _font_cache.get(key)
    if font is None:
        font = ImageFont.truetype(str(font_path(name)), px)
        if variation is not None:
            try:
                if isinstance(variation, str):
                    font.set_variation_by_name(variation)
                else:
                    font.set_variation_by_axes(list(variation))
            except Exception as exc:
                raise FontBuildError(
                    f"failed to apply variation {variation!r} to {name} {px}px: {exc}"
                ) from exc
        _font_cache[key] = font
    return font


def glyph_signature(font: ImageFont.FreeTypeFont, ch: str) -> tuple:
    """Signature used to detect FreeType's .notdef fallback box.

    Pillow does not expose the font cmap, so a guaranteed-unmapped noncharacter
    is rasterized with the same font/size and compared against the candidate.
    """
    mask, off = font.getmask2(ch, mode="L", anchor="ls")
    return (mask.size, tuple(off), bytes(mask))


def is_missing_in_font(font: ImageFont.FreeTypeFont, face_key: str, px: int,
                       filename: str, ch: str, variation=None) -> bool:
    key = (filename, px, variation)
    sentinel = _sentinel_cache.get(key)
    if sentinel is None:
        sentinel = glyph_signature(font, SENTINEL_CHAR)
        _sentinel_cache[key] = sentinel
    return glyph_signature(font, ch) == sentinel


def round_half_up(value: float) -> int:
    """Deterministic advance rounding (matches C round-half-away semantics)."""
    return int(value + 0.5) if value >= 0 else -int(-value + 0.5)


def packbits(data: bytes) -> bytes:
    """Lossless PackBits matching av_font.c's decoder."""
    out = bytearray()
    n = len(data)
    i = 0
    while i < n:
        run = 1
        while i + run < n and data[i + run] == data[i] and run < 129:
            run += 1
        if run >= 3:
            out.append(257 - run)  # 257 - count, count in 3..129 -> 254..128
            out.append(data[i])
            i += run
            continue
        start = i
        i += 1
        while i < n and i - start < 128:
            r = 1
            while i + r < n and data[i + r] == data[i] and r < 129:
                r += 1
            if r >= 3:
                break
            i += 1
        out.append(i - start - 1)  # literal count - 1, 0..127
        out.extend(data[start:i])
    return bytes(out)


def unpackbits(packed: bytes, expected: int) -> bytes:
    """Inverse of packbits; used to self-check every generated glyph."""
    out = bytearray()
    i = 0
    n = len(packed)
    while len(out) < expected:
        if i >= n:
            raise FontBuildError("truncated PackBits stream during self-check")
        ctrl = packed[i]
        i += 1
        if ctrl < 128:
            count = ctrl + 1
            if i + count > n:
                raise FontBuildError("truncated literal run during self-check")
            out.extend(packed[i:i + count])
            i += count
        else:
            count = 257 - ctrl
            if i >= n:
                raise FontBuildError("truncated repeat run during self-check")
            out.extend(bytes([packed[i]]) * count)
            i += 1
    if i != n or len(out) != expected:
        raise FontBuildError(
            f"PackBits stream mismatch: consumed {i}/{n} bytes, "
            f"produced {len(out)}/{expected} pixels"
        )
    return bytes(out)


def glyph_comment(cp: int) -> str:
    """ASCII-only C comment label for a glyph table row."""
    if cp == 0x20:
        return "U+0020 space"
    for ecp, _ch, _name, note in EXTRA_CHARACTERS:
        if cp == ecp:
            return f"U+{cp:04X} {note}"
    if cp > 0x7E:
        return f"U+{cp:04X} CJK"
    ch = chr(cp)
    if ch == "\\":
        shown = "backslash"
    elif ch == "/":
        shown = "slash"
    else:
        shown = f"'{ch}'"
    return f"U+{cp:04X} {shown}"


def load_cjk_glyph_list(strings_path: Path) -> dict:
    """Read av_ui_cjk_strings.txt and build the CJK glyph order.

    Order matches av_font.c: ASCII 32..126 (0..94), the eight fixed extra
    symbols (95..102), then every remaining non-ASCII codepoint from the
    strings file in ascending order (103..N).
    """
    if not strings_path.is_file():
        raise FontBuildError(f"CJK strings file missing: {strings_path}")
    raw = strings_path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FontBuildError(f"CJK strings file is not valid UTF-8: {strings_path}: {exc}") from exc
    non_ascii_cps = sorted({ord(ch) for ch in text if ord(ch) > 0x7E})
    fixed_extras = {cp for cp, _ch, _name, _note in EXTRA_CHARACTERS}
    additional_cps = [cp for cp in non_ascii_cps if cp not in fixed_extras]
    additional = [
        (cp, chr(cp), f"U+{cp:04X}", "cjk") for cp in additional_cps
    ]
    glyph_list = list(ALL_CHARACTERS) + additional
    return {
        "strings_path": strings_path,
        "strings_bytes": raw,
        "strings_sha256": hashlib.sha256(raw).hexdigest(),
        "non_ascii_codepoints": non_ascii_cps,
        "additional_codepoints": additional_cps,
        "glyph_list": glyph_list,
    }


def check_cjk_coverage(face: dict, glyph_list: list) -> None:
    """Verify every CJK glyph exists in the primary font at every size.

    Prints one MISSING line per absent glyph/size and raises FontBuildError so
    the build fails loudly instead of baking .notdef boxes.
    """
    primary = face["primary"]
    variation = face.get("variation")
    missing = []
    for px in face["sizes"]:
        font = get_font(primary, px, variation)
        for cp, ch, _label, _note in glyph_list:
            if cp == 0x20:
                continue
            if is_missing_in_font(font, face["key"], px, primary, ch, variation):
                missing.append(
                    f"MISSING: {face['key']} ({primary}, variation={variation}) "
                    f"{px}px char U+{cp:04X} has no glyph"
                )
    if missing:
        raise FontBuildError("\n".join(missing))


# ---------------------------------------------------------------------------
# Glyph rasterization
# ---------------------------------------------------------------------------
def build_face(face: dict, characters: list | None = None) -> dict:
    characters = ALL_CHARACTERS if characters is None else characters
    expected_glyph_count = len(characters)
    primary = face["primary"]
    variation = face.get("variation")
    allow_fallback = face.get("allow_fallback", True)
    result_sizes = []
    fallback_map: dict[int, set[str]] = {}
    missing_primary: dict[int, str] = {}

    for px in face["sizes"]:
        primary_font = get_font(primary, px, variation)
        ascent, descent = primary_font.getmetrics()
        line_height = int(ascent) + int(descent)
        if line_height <= 0 or ascent <= 0:
            raise FontBuildError(
                f"{face['key']} {px}px: invalid line metrics ascent={ascent} descent={descent}"
            )
        cap_mask, _cap_off = primary_font.getmask2("H", mode="L", anchor="ls")
        cap_height = int(cap_mask.size[1])
        if cap_height <= 0:
            raise FontBuildError(f"{face['key']} {px}px: cap height measurement failed")

        glyphs = []
        for cp, ch, label, _note in characters:
            if cp == 0x20:
                adv = round_half_up(primary_font.getlength(" "))
                if adv <= 0:
                    raise FontBuildError(f"{face['key']} {px}px: space has non-positive advance")
                glyphs.append({
                    "advance": adv,
                    "width": 0,
                    "height": 0,
                    "x_off": 0,
                    "y_off": 0,
                    "raw": b"",
                    "packed": b"",
                })
                continue

            chosen_name = primary
            chosen_font = primary_font
            if is_missing_in_font(primary_font, face["key"], px, primary, ch, variation):
                missing_primary[cp] = label
                if not allow_fallback:
                    raise FontBuildError(
                        f"MISSING: {face['key']} ({primary}, variation={variation}) "
                        f"{px}px char U+{cp:04X} has no glyph in primary font"
                    )
                chosen_name = ""
                for fb in FALLBACK_ORDER:
                    if fb == primary:
                        continue
                    fb_font = get_font(fb, px)
                    if not is_missing_in_font(fb_font, face["key"], px, fb, ch):
                        chosen_name = fb
                        chosen_font = fb_font
                        break
                if not chosen_name:
                    raise FontBuildError(
                        f"MISSING GLYPH: {face['key']} ({primary}) {px}px "
                        f"char U+{cp:04X} has no glyph in primary or fallbacks "
                        f"{', '.join(FALLBACK_ORDER)}"
                    )
                fallback_map.setdefault(cp, set()).add(chosen_name)

            adv = round_half_up(chosen_font.getlength(ch))
            try:
                mask, off = chosen_font.getmask2(ch, mode="L", anchor="ls")
            except Exception as exc:  # pragma: no cover - defensive
                raise FontBuildError(
                    f"rasterization failed for {face['key']} {px}px U+{cp:04X}: {exc}"
                ) from exc
            full_w, full_h = int(mask.size[0]), int(mask.size[1])
            x_off, y_off = int(off[0]), int(off[1])
            full_raw = bytes(mask)
            if full_w <= 0 or full_h <= 0 or len(full_raw) != full_w * full_h:
                raise FontBuildError(
                    f"empty/invalid glyph mask for {face['key']} {px}px U+{cp:04X} "
                    f"({chosen_name}): size={mask.size} bytes={len(full_raw)}"
                )
            if not any(full_raw):
                raise FontBuildError(
                    f"blank glyph mask for {face['key']} {px}px U+{cp:04X} ({chosen_name})"
                )
            # getmask2 returns the layout cell, which can include transparent
            # side padding; crop to the true ink bounds (tight mask).
            min_x, max_x, min_y, max_y = full_w, -1, full_h, -1
            for yy in range(full_h):
                row = full_raw[yy * full_w:(yy + 1) * full_w]
                if not any(row):
                    continue
                if yy < min_y:
                    min_y = yy
                if yy > max_y:
                    max_y = yy
                for xx, value in enumerate(row):
                    if value:
                        if xx < min_x:
                            min_x = xx
                        if xx > max_x:
                            max_x = xx
            if max_x < min_x or max_y < min_y:
                raise FontBuildError(
                    f"tight crop failed for {face['key']} {px}px U+{cp:04X} ({chosen_name})"
                )
            x_off += min_x
            y_off += min_y
            width = max_x - min_x + 1
            height = max_y - min_y + 1
            cropped = bytearray()
            for yy in range(min_y, max_y + 1):
                row_start = yy * full_w
                cropped.extend(full_raw[row_start + min_x:row_start + max_x + 1])
            raw = bytes(cropped)
            if adv <= 0:
                raise FontBuildError(
                    f"non-positive advance for {face['key']} {px}px U+{cp:04X} ({chosen_name})"
                )
            for field_name, value, low, high in (
                ("advance", adv, 1, 255),
                ("width", width, 1, 255),
                ("height", height, 1, 255),
                ("x_off", x_off, -128, 127),
                ("y_off", y_off, -128, 127),
            ):
                if not (low <= value <= high):
                    raise FontBuildError(
                        f"{face['key']} {px}px U+{cp:04X} {field_name}={value} "
                        f"out of av_glyph_t range [{low},{high}]; widen the struct"
                    )
            packed = packbits(raw)
            if unpackbits(packed, width * height) != raw:
                raise FontBuildError(
                    f"PackBits round-trip failed for {face['key']} {px}px U+{cp:04X}"
                )
            glyphs.append({
                "advance": adv,
                "width": width,
                "height": height,
                "x_off": x_off,
                "y_off": y_off,
                "raw": raw,
                "packed": packed,
                "source": chosen_name,
            })

        if len(glyphs) != expected_glyph_count:
            raise FontBuildError(
                f"{face['key']} {px}px: built {len(glyphs)} glyphs, expected {expected_glyph_count}"
            )
        result_sizes.append({
            "px": px,
            "line_height": line_height,
            "ascent": int(ascent),
            "descent": int(descent),
            "cap_height": cap_height,
            "glyphs": glyphs,
        })

    fallback_events = []
    for cp in sorted(fallback_map):
        sources = fallback_map[cp]
        if len(sources) != 1:
            raise FontBuildError(
                f"{face['key']} U+{cp:04X}: inconsistent fallback across sizes: {sorted(sources)}"
            )
        src = next(iter(sources))
        entry = next(e for e in characters if e[0] == cp)
        fallback_events.append({
            "face": face["key"],
            "codepoint": f"U+{cp:04X}",
            "char": entry[1],
            "primary_font": primary,
            "fallback_font": src,
            "reason": "glyph absent from primary font (.notdef detected)",
        })

    return {
        "key": face["key"],
        "sizes": result_sizes,
        "fallback_events": fallback_events,
        "missing_primary": missing_primary,
    }


# ---------------------------------------------------------------------------
# C source emission
# ---------------------------------------------------------------------------
def emit_byte_array(name: str, data: bytes, out: list[str]) -> None:
    out.append(f"static const uint8_t {name}[{len(data)}] = {{")
    for i in range(0, len(data), 16):
        chunk = data[i:i + 16]
        out.append("    " + ", ".join(f"0x{b:02x}" for b in chunk) + ",")
    out.append("};")
    out.append("")


def emit_face_c_file(face: dict, built: dict) -> str:
    p = face["prefix"]
    out = [
        "// SPDX-License-Identifier: Apache-2.0",
        "/* AUTO-GENERATED by token_dial/tools/build_firmware_fonts.py. Do not edit.",
        f" * {face['label']}",
        f" * Primary font: {face['primary']} (OFL); glyphs rasterized 1:1 with FreeType.",
        " * Each glyph mask is tightly cropped 8-bit alpha stored as a lossless",
        " * PackBits stream (format documented in av_font_internal.h).",
        " */",
        "#include <stddef.h>",
        "#include <stdint.h>",
        '#include "av_font_internal.h"',
        "",
    ]
    size_struct_names = []
    for sz in built["sizes"]:
        px = sz["px"]
        base = f"{p}_{px}"
        packed_total = sum(len(g["packed"]) for g in sz["glyphs"])
        raw_total = sum(len(g["raw"]) for g in sz["glyphs"])
        out.append(
            f"/* {face['enum']} {px}px: line_height={sz['line_height']} "
            f"ascent={sz['ascent']} cap_height={sz['cap_height']} "
            f"glyphs={len(sz['glyphs'])} packed={packed_total}B raw={raw_total}B */"
        )
        # Concatenate all glyph streams of this size into one array; glyph rows
        # below address it by byte offset into that array.
        blob = bytearray()
        offsets = []
        for g in sz["glyphs"]:
            offsets.append(len(blob))
            blob.extend(g["packed"])
        emit_byte_array(f"{base}_data", bytes(blob), out)
        out.append(f"static const av_glyph_t {base}_glyphs[AV_FONT_GLYPH_COUNT] = {{")
        out.append("    /* bits, advance, width, height, x_off, y_off */")
        for idx, g in enumerate(sz["glyphs"]):
            cp = ALL_CHARACTERS[idx]
            if g["width"] == 0 or g["height"] == 0:
                ptr = "NULL"
            else:
                ptr = f"{base}_data + {offsets[idx]}"
            out.append(
                f"    {{ {ptr}, {g['advance']}, {g['width']}, {g['height']}, "
                f"{g['x_off']}, {g['y_off']} }}, /* {glyph_comment(cp[0])} */"
            )
        out.append("};")
        out.append("")
        out.append(f"static const av_font_size_t {base} = {{")
        out.append(
            f"    {px}, {sz['line_height']}, {sz['ascent']}, {sz['cap_height']}, "
            f"{base}_glyphs"
        )
        out.append("};")
        out.append("")
        size_struct_names.append((px, f"{base}"))

    out.append(f"static const av_font_size_t {p}_sizes[{len(size_struct_names)}] = {{")
    for _px, name in size_struct_names:
        out.append(f"    {name},")
    out.append("};")
    out.append("")
    out.append("const av_font_face_tables_t " + face["table"] + " = {")
    out.append(f"    {p}_sizes, {len(size_struct_names)}")
    out.append("};")
    out.append("")
    return "\n".join(out)


def emit_cjk_c_file(face: dict, built: dict, characters: list) -> str:
    """Emit the AV_FACE_CJK table with the extra sorted codepoint index."""
    p = face["prefix"]
    glyph_count = len(characters)
    additional_cps = [entry[0] for entry in characters[AV_FONT_GLYPH_COUNT:]]
    out = [
        "// SPDX-License-Identifier: Apache-2.0",
        "/* AUTO-GENERATED by token_dial/tools/build_firmware_fonts.py. Do not edit.",
        f" * {face['label']}",
        f" * Primary font: {face['primary']} (OFL, variation {face.get('variation')});",
        " * glyphs rasterized 1:1 with FreeType.",
        " * Glyph indices: 0..94 ASCII U+0020..U+007E, 95..102 fixed extra symbols,",
        f" * 103..{glyph_count - 1} sorted non-ASCII codepoints from av_ui_cjk_strings.txt",
        " * (binary-searched via av_font_cjk_codepoints[]).",
        " * Each glyph mask is tightly cropped 8-bit alpha stored as a lossless",
        " * PackBits stream (format documented in av_font_internal.h).",
        " */",
        "#include <stddef.h>",
        "#include <stdint.h>",
        '#include "av_font_internal.h"',
        "",
        "/* Sorted additional non-ASCII codepoints; glyph index = AV_FONT_GLYPH_COUNT + i. */",
        f"const uint32_t av_font_cjk_codepoints[{len(additional_cps)}] = {{",
    ]
    for i in range(0, len(additional_cps), 8):
        chunk = additional_cps[i:i + 8]
        out.append("    " + ", ".join(f"0x{cp:04x}u" for cp in chunk) + ",")
    out.append("};")
    out.append("")
    out.append(f"const uint16_t av_font_cjk_codepoint_count = {len(additional_cps)};")
    out.append("")
    size_struct_names = []
    for sz in built["sizes"]:
        px = sz["px"]
        base = f"{p}_{px}"
        packed_total = sum(len(g["packed"]) for g in sz["glyphs"])
        raw_total = sum(len(g["raw"]) for g in sz["glyphs"])
        out.append(
            f"/* {face['enum']} {px}px: line_height={sz['line_height']} "
            f"ascent={sz['ascent']} cap_height={sz['cap_height']} "
            f"glyphs={len(sz['glyphs'])} packed={packed_total}B raw={raw_total}B */"
        )
        blob = bytearray()
        offsets = []
        for g in sz["glyphs"]:
            offsets.append(len(blob))
            blob.extend(g["packed"])
        emit_byte_array(f"{base}_data", bytes(blob), out)
        out.append(f"static const av_glyph_t {base}_glyphs[{glyph_count}] = {{")
        out.append("    /* bits, advance, width, height, x_off, y_off */")
        for idx, g in enumerate(sz["glyphs"]):
            cp = characters[idx]
            if g["width"] == 0 or g["height"] == 0:
                ptr = "NULL"
            else:
                ptr = f"{base}_data + {offsets[idx]}"
            out.append(
                f"    {{ {ptr}, {g['advance']}, {g['width']}, {g['height']}, "
                f"{g['x_off']}, {g['y_off']} }}, /* {glyph_comment(cp[0])} */"
            )
        out.append("};")
        out.append("")
        out.append(f"static const av_font_size_t {base} = {{")
        out.append(
            f"    {px}, {sz['line_height']}, {sz['ascent']}, {sz['cap_height']}, "
            f"{base}_glyphs"
        )
        out.append("};")
        out.append("")
        size_struct_names.append((px, f"{base}"))

    out.append(f"static const av_font_size_t {p}_sizes[{len(size_struct_names)}] = {{")
    for _px, name in size_struct_names:
        out.append(f"    {name},")
    out.append("};")
    out.append("")
    out.append("const av_font_face_tables_t " + face["table"] + " = {")
    out.append(f"    {p}_sizes, {len(size_struct_names)}")
    out.append("};")
    out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Preview renderer (same metrics/placement as av_font.c, decoded packed data)
# ---------------------------------------------------------------------------
def glyph_index_for_char(ch: str, face_data: dict | None = None) -> int:
    cp = ord(ch)
    if 0x20 <= cp <= 0x7E:
        return cp - 0x20
    idx = EXTRA_INDEX.get(cp)
    if idx is not None:
        return idx
    if face_data:
        mapping = face_data.get("codepoint_index")
        if mapping is not None:
            return mapping.get(cp, -1)
    return -1


class TextRenderer:
    """Pillow-side mirror of av_text_measure / av_text_draw on a preview image."""

    def __init__(self, faces: dict[str, dict], image: Image.Image):
        self.faces = faces
        self.image = image
        self.drawn_samples: list[dict] = []

    def _size(self, face_key: str, px: int) -> dict:
        for size in self.faces[face_key]["sizes"]:
            if size["px"] == px:
                return size
        raise KeyError(f"unsupported {face_key} {px}")

    def _glyph_index(self, face_key: str, ch: str) -> int:
        return glyph_index_for_char(ch, self.faces[face_key])

    def measure(self, face_key: str, px: int, tracking: int, text: str) -> int:
        size = self._size(face_key, px)
        width = 0
        glyphs = 0
        for ch in text:
            idx = self._glyph_index(face_key, ch)
            if idx < 0 or idx >= len(size["glyphs"]):
                continue
            if glyphs > 0:
                width += tracking
            width += size["glyphs"][idx]["advance"]
            glyphs += 1
        return width

    def draw(self, face_key: str, px: int, tracking: int, text: str,
             x: int, y_top: int, color: tuple[int, int, int, int],
             label: str = "") -> None:
        size = self._size(face_key, px)
        baseline = y_top + size["ascent"]
        pen = x
        for ch in text:
            idx = self._glyph_index(face_key, ch)
            if idx < 0 or idx >= len(size["glyphs"]):
                continue
            g = size["glyphs"][idx]
            if g["width"] and g["height"]:
                raw = unpackbits(g["packed"], g["width"] * g["height"])
                mask = Image.frombytes("L", (g["width"], g["height"]), raw)
                alpha_scale = color[3]
                if alpha_scale != 255:
                    mask = mask.point(
                        lambda v, a=alpha_scale: (v * a + 127) // 255
                    )
                gx = pen + g["x_off"]
                gy = baseline + g["y_off"]
                self.image.paste(color[:3], (gx, gy), mask)
            pen += g["advance"] + tracking
        if label:
            self.drawn_samples.append({
                "label": label, "face": face_key, "px": px,
                "tracking": tracking, "text": text, "x": x, "y_top": y_top,
            })

    def draw_centered(self, face_key: str, px: int, tracking: int, text: str,
                      center_x: int, y_top: int,
                      color: tuple[int, int, int, int], label: str = "") -> int:
        width = self.measure(face_key, px, tracking, text)
        x = center_x - width // 2
        self.draw(face_key, px, tracking, text, x, y_top, color, label)
        return x

    def draw_right(self, face_key: str, px: int, tracking: int, text: str,
                   right_x: int, y_top: int,
                   color: tuple[int, int, int, int], label: str = "") -> int:
        width = self.measure(face_key, px, tracking, text)
        x = right_x - width
        self.draw(face_key, px, tracking, text, x, y_top, color, label)
        return x


# Palette mirrors av_theme.h.
COL_VOID = (0, 0, 0, 255)
COL_BONE = (240, 238, 228, 255)
COL_ASH = (138, 143, 152, 255)
COL_SIGNAL = (199, 255, 58, 255)
COL_SYNC = (77, 232, 255, 255)
COL_DIM_BONE = (132, 131, 125, 255)


def draw_aa_round_rect_outline(image: Image.Image, x: int, y: int, w: int, h: int,
                               radius: int, thickness: int,
                               color: tuple[int, int, int, int]) -> None:
    """Supersampled pill outline for preview context only (not font data)."""
    scale = 4
    mask = Image.new("L", (image.width * scale, image.height * scale), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle(
        [x * scale, y * scale, (x + w) * scale - 1, (y + h) * scale - 1],
        radius=radius * scale, outline=255, width=thickness * scale,
    )
    mask = mask.resize(image.size, Image.Resampling.LANCZOS)
    if color[3] != 255:
        mask = mask.point(lambda v, a=color[3]: (v * a + 127) // 255)
    solid = Image.new("RGB", image.size, color[:3])
    image.paste(solid, (0, 0), mask)


def render_preview(faces: dict[str, dict], out_path: Path) -> list[dict]:
    """Draw main-screen sample strings at final 480x480 positions.

    Pure typography preview on the void background; the rounded capsule outline
    is only layout context for the status label. All glyphs come from the exact
    generated tables and PackBits streams.
    """
    image = Image.new("RGB", (480, 480), COL_VOID[:3])
    tr = TextRenderer(faces, image)

    # Top bar: TOKEN DIAL // 01 (left) and sync-dot + DEMO (right).
    tr.draw("mono", 18, 1, "TOKEN DIAL // 01", 28, 28, COL_BONE, "topbar-left")
    total_right = tr.measure("mono", 18, 1, "● DEMO")
    right_start = 452 - total_right
    dot_w = tr.measure("mono", 18, 1, "●")
    tr.draw("mono", 18, 1, "●", right_start, 28, COL_SYNC, "topbar-dot")
    tr.draw("mono", 18, 1, " DEMO", right_start + dot_w + 1, 28, COL_BONE, "topbar-demo")

    # Provider line: Mono 16, wide tracking, ash.
    tr.draw_centered("mono", 16, 1, "CLAUDE CODE · 5H", 240, 78, COL_ASH, "provider")

    # Hero: Rajdhani Bold 112 bone + % Rajdhani Bold 40 signal, shared baseline.
    hero_baseline = 204
    y_hero = hero_baseline - faces["display_bold"]["sizes"][
        [s["px"] for s in faces["display_bold"]["sizes"]].index(112)
    ]["ascent"]
    y_pct = hero_baseline - faces["display_bold"]["sizes"][
        [s["px"] for s in faces["display_bold"]["sizes"]].index(40)
    ]["ascent"]
    w_hero = tr.measure("display_bold", 112, 0, "64")
    w_pct = tr.measure("display_bold", 40, 0, "%")
    gap = 6
    hero_x = 240 - (w_hero + gap + w_pct) // 2
    tr.draw("display_bold", 112, 0, "64", hero_x, y_hero, COL_BONE, "hero-digits")
    tr.draw("display_bold", 40, 0, "%", hero_x + w_hero + gap, y_pct,
            COL_SIGNAL, "hero-percent")

    # Labels inside the ring.
    tr.draw_centered("mono", 14, 2, "LEFT", 240, 209, COL_ASH, "left-label")
    tr.draw_centered("display", 30, 0, "02:14:08", 240, 230, COL_BONE, "eta")

    # Status chip: capsule outline + Rajdhani SemiBold 20 label.
    chip_text = "CRUISE"
    chip_tracking = 2
    chip_w = tr.measure("display", 20, chip_tracking, chip_text)
    pill_w = chip_w + 32
    pill_h = 38
    pill_x = (480 - pill_w) // 2
    pill_y = 263
    draw_aa_round_rect_outline(image, pill_x, pill_y, pill_w, pill_h,
                               radius=19, thickness=2, color=COL_SIGNAL)
    chip_lh = next(s for s in faces["display"]["sizes"] if s["px"] == 20)["line_height"]
    tr.draw_centered("display", 20, chip_tracking, chip_text, 240,
                     pill_y + (pill_h - chip_lh) // 2, COL_SIGNAL, "status-chip")

    # WARN/CRIT reserve copy, Mono 12 ash (inside lower ring gap).
    tr.draw_centered("mono", 12, 0, "Keep some in reserve.", 240, 306,
                     COL_ASH, "subtext")

    # Reset line: RESET 02:14:08 -> 22:40 (Rajdhani SemiBold 24).
    reset_parts = [
        ("RESET", COL_ASH), (" ", COL_ASH), ("02:14:08", COL_BONE),
        (" ", COL_BONE), ("→", COL_BONE), (" ", COL_BONE), ("22:40", COL_BONE),
    ]
    reset_text = "".join(p[0] for p in reset_parts)
    reset_width = tr.measure("display", 24, 0, reset_text)
    pen_x = 240 - reset_width // 2
    for idx, (part, col) in enumerate(reset_parts):
        tr.draw("display", 24, 0, part, pen_x, 350, col,
                "reset-line" if idx == 0 else "")
        pen_x += tr.measure("display", 24, 0, part)

    # Week summary: 41% · MON 00:00 (Mono 16).
    week_width = tr.measure("mono", 16, 0, "41% · MON 00:00")
    week_x = 240 - week_width // 2
    tr.draw("mono", 16, 0, "41%", week_x, 391, COL_BONE, "week-percent")
    week_rest_x = week_x + tr.measure("mono", 16, 0, "41%")
    tr.draw("mono", 16, 0, " · MON 00:00", week_rest_x, 391, COL_ASH, "week-rest")

    # Full symbol coverage strip (all eight extra glyphs).
    tr.draw_centered("mono", 14, 1, "· – — → ← ≈ ● •", 240, 422,
                     COL_DIM_BONE, "symbol-strip")

    # Bottom hint: Mono 12 ash, lower brightness.
    tr.draw_centered("mono", 12, 0, "TAP: STATE · SWIPE: SOURCE", 240, 455,
                     COL_ASH, "hint")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path, format="PNG", optimize=False)
    return tr.drawn_samples


def render_cjk_preview(cjk_data: dict, out_path: Path) -> list[dict]:
    """Render v0.4 CJK sample strings at 480x480 with generated glyph data.

    Every glyph comes from the exact emitted PackBits streams and metrics used
    by av_font.c. The bottom "size ladder" draws digits at all twelve supported
    pixel sizes on a shared baseline; the other rows show the curated Chinese
    strings, ASCII/symbols and mixed CJK+ASCII layout.
    """
    image = Image.new("RGB", (480, 480), COL_VOID[:3])
    tr = TextRenderer({"cjk": cjk_data}, image)
    face = "cjk"

    # Top bar: ASCII + symbol from the CJK face (right aligned).
    tr.draw(face, 16, 1, "TOKEN DIAL // 01", 24, 20, COL_BONE, "topbar-left")
    tr.draw_right(face, 16, 1, "● DEMO", 456, 20, COL_SYNC, "topbar-right")

    # Hero title 36px.
    tr.draw_centered(face, 36, 1, "大字模式", 240, 50, COL_BONE, "title-36")

    # Three 28px labels, centered as a group.
    parts = [("剩余", COL_SIGNAL), ("预计", COL_BONE), ("重置", COL_ASH)]
    gap = 32
    widths = [tr.measure(face, 28, 0, text) for text, _col in parts]
    total = sum(widths) + gap * (len(parts) - 1)
    x = (480 - total) // 2
    for idx, ((text, color), w) in enumerate(zip(parts, widths)):
        tr.draw(face, 28, 0, text, x, 108, color, f"label-28-{idx}")
        x += w + gap

    # 24px label, left aligned.
    tr.draw(face, 24, 0, "息屏显示", 40, 152, COL_BONE, "label-24")

    # 18px privacy copy (CJK + middle dot + spaces).
    tr.draw(face, 18, 0, "不保存对话内容 · 只存设置和最近读数", 40, 188, COL_ASH, "privacy-18")

    # 16px mixed CJK/ASCII hint, centered.
    tr.draw_centered(face, 16, 0, "点击/横滑: 标签 · 下滑: 返回", 240, 222,
                     COL_BONE, "hint-16")

    # 20px mixed CJK + ASCII/digits, left aligned.
    tr.draw(face, 20, 0, "剩余 64% · 预计 02:14", 40, 258, COL_SYNC, "mixed-20")

    # 14px status pair: left + right aligned.
    tr.draw(face, 14, 0, "等待配对中 · 演示模式", 40, 294, COL_ASH, "status-14")
    tr.draw_right(face, 14, 0, "点击唤醒", 440, 294, COL_ASH, "wake-14")

    # All eight extra symbols at 18px.
    tr.draw_centered(face, 18, 1, "· – — → ← ≈ ● •", 240, 322,
                     COL_DIM_BONE, "symbols-18")

    # Size ladder: "12".."36" rendered at each supported pixel size on one
    # shared baseline (proves all twelve CJK sizes are baked).
    ladder_sizes = [12, 13, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36]
    pieces = [(str(px), px) for px in ladder_sizes]
    gap2 = 7
    widths2 = [tr.measure(face, px, 0, text) for text, px in pieces]
    total2 = sum(widths2) + gap2 * (len(pieces) - 1)
    if total2 > 432:
        raise FontBuildError(f"CJK preview size ladder too wide: {total2}px")
    x = (480 - total2) // 2
    baseline = 398
    for (text, px), w in zip(pieces, widths2):
        size_info = tr._size(face, px)
        y_top = baseline - size_info["ascent"]
        tr.draw(face, px, 0, text, x, y_top, COL_DIM_BONE, f"size-{px}")
        x += w + gap2

    # Bottom 12px hint.
    tr.draw_centered(face, 12, 0, "点击: 状态 · 横滑: 来源", 240, 438,
                     COL_ASH, "hint-12")

    # Guard: every sample must fit inside the 480px width (and 0..480 y).
    for sample in tr.drawn_samples:
        width = tr.measure(sample["face"], sample["px"], sample["tracking"],
                           sample["text"])
        if sample["x"] < 0 or sample["x"] + width > 480:
            raise FontBuildError(
                f"CJK preview sample {sample['label']} out of bounds: "
                f"x={sample['x']} width={width}"
            )
        size_info = tr._size(sample["face"], sample["px"])
        if sample["y_top"] < 0 or sample["y_top"] + size_info["line_height"] > 480:
            raise FontBuildError(
                f"CJK preview sample {sample['label']} out of vertical bounds: "
                f"y_top={sample['y_top']} line_height={size_info['line_height']}"
            )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path, format="PNG", optimize=False)
    return tr.drawn_samples


# ---------------------------------------------------------------------------
# JSON report
# ---------------------------------------------------------------------------
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def freetype_version() -> str:
    try:
        ver = ImageFont.core.freetype2_version
        if isinstance(ver, tuple):
            return ".".join(str(x) for x in ver)
        return str(ver)
    except Exception:  # pragma: no cover
        return "unknown"


def write_report(report_path: Path, built_faces: list[dict], written_files: list[dict],
                 preview_path: Path, preview_samples: list[dict],
                 elapsed_seconds: float) -> dict:
    face_key_by_name = {f["key"]: f for f in FACES}
    sizes_report = []
    for built in built_faces:
        face = face_key_by_name[built["key"]]
        for sz in built["sizes"]:
            packed_bytes = sum(len(g["packed"]) for g in sz["glyphs"])
            raw_bytes = sum(len(g["raw"]) for g in sz["glyphs"])
            used_fallbacks = sorted({
                g.get("source") for g in sz["glyphs"]
                if g.get("source") and g["source"] != face["primary"]
            })
            sizes_report.append({
                "face": built["key"],
                "face_enum": face["enum"],
                "px": sz["px"],
                "line_height": sz["line_height"],
                "ascent": sz["ascent"],
                "descent": sz["descent"],
                "cap_height": sz["cap_height"],
                "glyph_count": len(sz["glyphs"]),
                "packed_alpha_bytes": packed_bytes,
                "raw_alpha_bytes": raw_bytes,
                "fallback_fonts_used": used_fallbacks,
            })

    total_packed = sum(s["packed_alpha_bytes"] for s in sizes_report)
    total_raw = sum(s["raw_alpha_bytes"] for s in sizes_report)
    packed_by_face = {}
    raw_by_face = {}
    for face_key in (f["key"] for f in FACES):
        packed_by_face[face_key] = sum(
            s["packed_alpha_bytes"] for s in sizes_report if s["face"] == face_key
        )
        raw_by_face[face_key] = sum(
            s["raw_alpha_bytes"] for s in sizes_report if s["face"] == face_key
        )

    fallback_events = []
    missing_unresolved = []
    missing_in_primary = {}
    for built in built_faces:
        fallback_events.extend(built["fallback_events"])
        if built["missing_primary"]:
            missing_in_primary[built["key"]] = [
                {
                    "codepoint": f"U+{cp:04X}",
                    "char": chr(cp),
                    "name": next((n for ecp, _c, n, _note in EXTRA_CHARACTERS if ecp == cp),
                                 None),
                }
                for cp in sorted(built["missing_primary"])
            ]
        else:
            missing_in_primary[built["key"]] = []

    total_glyph_entries = sum(s["glyph_count"] for s in sizes_report)
    num_sizes = len(sizes_report)
    # Target is 32-bit: av_glyph_t = 4-byte pointer + 5 bytes padded to 12;
    # av_font_size_t = 4*2 + 4-byte pointer = 12.
    rodata_estimate = total_packed + total_glyph_entries * 12 + num_sizes * 12 + 36
    source_files = []
    for fname, label in FONTS.items():
        path = font_path(fname)
        source_files.append({
            "file": fname, "name": label,
            "bytes": path.stat().st_size, "sha256": sha256_file(path),
        })

    report = {
        "schema": "token-dial/font-report/v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generator": {
            "script": str(Path(__file__).resolve()),
            "version": 1,
            "elapsed_seconds": round(elapsed_seconds, 3),
            "pillow": Image.__version__,
            "freetype": freetype_version(),
            "rasterization": (
                "Pillow ImageFont.getmask2(mode='L', anchor='ls') at exact px; "
                "tightly cropped 8-bit alpha; no runtime scaling"
            ),
            "storage": (
                "lossless PackBits per glyph mask; decoded on the fly by av_font.c "
                "with DrawPixel alpha blending"
            ),
        },
        "source_fonts": source_files,
        "supported_sizes": {
            f["key"]: list(f["sizes"]) for f in FACES
        },
        "supported_faces": {
            f["key"]: {"enum": f["enum"], "primary_font": f["primary"]}
            for f in FACES
        },
        "characters": {
            "ascii": "U+0020..U+007E (95 characters)",
            "extras": [
                {"codepoint": f"U+{cp:04X}", "char": ch, "name": name}
                for cp, ch, name, _note in EXTRA_CHARACTERS
            ],
            "total_codepoints": AV_FONT_GLYPH_COUNT,
            "glyphs_per_face_size": AV_FONT_GLYPH_COUNT,
        },
        "coverage": {
            "missing_glyphs": missing_unresolved,
            "missing_in_primary_font": missing_in_primary,
            "fallbacks_used": fallback_events,
        },
        "font_sizes": sizes_report,
        "data_bytes": {
            "packed_alpha_bytes_total": total_packed,
            "raw_alpha_bytes_total": total_raw,
            "compression_ratio": round(total_packed / total_raw, 4) if total_raw else 0,
            "packed_alpha_bytes_by_face": packed_by_face,
            "raw_alpha_bytes_by_face": raw_by_face,
            "glyph_entries": total_glyph_entries,
            "size_tables": num_sizes,
            "estimated_target_rodata_bytes": rodata_estimate,
            "estimated_target_rodata_note": (
                "packed alpha + 12 B/av_glyph_t on 32-bit target + size/face tables"
            ),
            "generated_files": written_files,
            "generated_c_files_total_bytes": sum(f["bytes"] for f in written_files),
        },
        "preview": {
            "file": "font-preview.png",
            "path": str(preview_path),
            "width": 480,
            "height": 480,
            "bytes": preview_path.stat().st_size,
            "sha256": sha256_file(preview_path),
            "note": (
                "Font-only main-screen typography sample drawn with the same generated "
                "glyph masks/metrics and integer layout math as av_font.c; not a firmware screenshot."
            ),
            "samples": preview_samples,
        },
        "limitations": [
            "Kerning pairs are not applied; advances are integer-rounded per glyph.",
            "NotoSansSC-VF.ttf is the last-resort fallback and was not needed for this glyph set.",
            "Preview image composites in 8-bit RGB with Pillow; firmware blends via DrawPixel.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def write_cjk_report(report_path: Path, face: dict, built: dict, chars_info: dict,
                     written_files: list[dict], preview_path: Path,
                     preview_samples: list[dict], elapsed_seconds: float,
                     total_elapsed_seconds: float) -> dict:
    glyph_list = chars_info["glyph_list"]
    glyph_count = len(glyph_list)
    additional_cps = chars_info["additional_codepoints"]
    non_ascii_cps = chars_info["non_ascii_codepoints"]
    sizes_report = []
    for sz in built["sizes"]:
        packed_bytes = sum(len(g["packed"]) for g in sz["glyphs"])
        raw_bytes = sum(len(g["raw"]) for g in sz["glyphs"])
        sizes_report.append({
            "face": face["key"],
            "face_enum": face["enum"],
            "px": sz["px"],
            "line_height": sz["line_height"],
            "ascent": sz["ascent"],
            "descent": sz["descent"],
            "cap_height": sz["cap_height"],
            "glyph_count": len(sz["glyphs"]),
            "packed_alpha_bytes": packed_bytes,
            "raw_alpha_bytes": raw_bytes,
            "compression_ratio": round(packed_bytes / raw_bytes, 4) if raw_bytes else 0,
            "fallback_fonts_used": sorted({
                g.get("source") for g in sz["glyphs"]
                if g.get("source") and g["source"] != face["primary"]
            }),
        })

    total_packed = sum(s["packed_alpha_bytes"] for s in sizes_report)
    total_raw = sum(s["raw_alpha_bytes"] for s in sizes_report)
    total_glyph_entries = sum(s["glyph_count"] for s in sizes_report)
    num_sizes = len(sizes_report)
    # 32-bit target: av_glyph_t = 12 B, av_font_size_t = 12 B, face table = 8 B,
    # sorted codepoint table = 4 B/entry + 2 B count.
    rodata_estimate = (
        total_packed
        + total_glyph_entries * 12
        + num_sizes * 12
        + 8
        + len(additional_cps) * 4
        + 2
    )
    font_file = font_path(face["primary"])
    source_fonts = [{
        "file": face["primary"],
        "name": FONTS[face["primary"]],
        "bytes": font_file.stat().st_size,
        "sha256": sha256_file(font_file),
    }]
    missing_unresolved = []
    for built_size in built["sizes"]:
        for g in built_size["glyphs"]:
            if g.get("width", 0) == 0 and g.get("height", 0) == 0:
                continue
            if not g.get("packed"):
                missing_unresolved.append(f"{built_size['px']}px empty glyph")

    report = {
        "schema": "token-dial/cjk-font-report/v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generator": {
            "script": str(Path(__file__).resolve()),
            "version": 2,
            "elapsed_seconds": round(elapsed_seconds, 3),
            "total_script_elapsed_seconds": round(total_elapsed_seconds, 3),
            "pillow": Image.__version__,
            "freetype": freetype_version(),
            "variation": (
                f"{face.get('variation')} (wght=500; Noto Sans SC VF default instance is Thin wght=100)"
            ),
            "rasterization": (
                "Pillow ImageFont.getmask2(mode='L', anchor='ls') at exact px with "
                "set_variation_by_name('Medium'); tightly cropped 8-bit alpha; no runtime scaling"
            ),
            "storage": (
                "lossless PackBits per glyph mask; decoded on the fly by av_font.c "
                "with DrawPixel alpha blending"
            ),
        },
        "source_fonts": source_fonts,
        "source_strings": {
            "file": chars_info["strings_path"].name,
            "path": str(chars_info["strings_path"]),
            "bytes": len(chars_info["strings_bytes"]),
            "sha256": chars_info["strings_sha256"],
            "utf8_non_ascii_unique_codepoints": len(non_ascii_cps),
            "additional_beyond_fixed_extras": len(additional_cps),
        },
        "supported_sizes": {
            face["key"]: list(face["sizes"]),
        },
        "supported_faces": {
            face["key"]: {
                "enum": face["enum"],
                "primary_font": face["primary"],
                "variation": face.get("variation"),
                "glyphs_per_size": glyph_count,
            }
        },
        "characters": {
            "ascii": "U+0020..U+007E (95 characters)",
            "extras": [
                {"codepoint": f"U+{cp:04X}", "char": ch, "name": name}
                for cp, ch, name, _note in EXTRA_CHARACTERS
            ],
            "cjk_from_strings": {
                "source_file": str(chars_info["strings_path"]),
                "non_ascii_unique_count": len(non_ascii_cps),
                "non_ascii_codepoints": [f"U+{cp:04X}" for cp in non_ascii_cps],
                "non_ascii_chars": "".join(chr(cp) for cp in non_ascii_cps),
                "additional_beyond_fixed_extras_count": len(additional_cps),
                "additional_codepoints": [f"U+{cp:04X}" for cp in additional_cps],
            },
            "total_codepoints": glyph_count,
            "glyphs_per_face_size": glyph_count,
        },
        "coverage": {
            "missing_glyphs": missing_unresolved,
            "missing_count": len(missing_unresolved),
            "missing_in_primary_font": [],
            "fallbacks_used": built["fallback_events"],
            "note": (
                "No fallback font: every character is rasterized from "
                f"{face['primary']} at every supported size; any missing glyph fails the build."
            ),
        },
        "font_sizes": sizes_report,
        "data_bytes": {
            "packed_alpha_bytes_total": total_packed,
            "raw_alpha_bytes_total": total_raw,
            "compression_ratio": round(total_packed / total_raw, 4) if total_raw else 0,
            "packed_alpha_bytes_by_face": {face["key"]: total_packed},
            "raw_alpha_bytes_by_face": {face["key"]: total_raw},
            "glyph_entries": total_glyph_entries,
            "size_tables": num_sizes,
            "codepoint_index_entries": len(additional_cps),
            "estimated_target_rodata_bytes": rodata_estimate,
            "estimated_target_rodata_note": (
                "packed alpha + 12 B/av_glyph_t on 32-bit target + size/face tables "
                "+ 4 B/codepoint index entry"
            ),
            "generated_files": written_files,
            "generated_c_files_total_bytes": sum(f["bytes"] for f in written_files),
        },
        "preview": {
            "file": "cjk-preview.png",
            "path": str(preview_path),
            "width": 480,
            "height": 480,
            "bytes": preview_path.stat().st_size,
            "sha256": sha256_file(preview_path),
            "note": (
                "Font-only CJK typography sample drawn with the same generated glyph "
                "masks/metrics and integer layout math as av_font.c; not a firmware screenshot."
            ),
            "samples": preview_samples,
        },
        "limitations": [
            "Kerning pairs are not applied; advances are integer-rounded per glyph.",
            "Noto Sans SC ASCII/symbol advances are proportional and differ from AV_FACE_MONO.",
            "No fallback font for AV_FACE_CJK; unsupported characters are skipped at runtime.",
            "Preview image composites in 8-bit RGB with Pillow; firmware blends via DrawPixel.",
        ],
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Generate Token Dial OFL font tables (legacy v0.3 faces + v0.4 CJK), "
            "previews and reports."
        )
    )
    parser.add_argument(
        "--only",
        choices=("all", "legacy", "cjk", "display", "display_bold", "mono"),
        default="all",
        help="restrict generation to one face/group (default: all = legacy 3 + cjk)",
    )
    parser.add_argument(
        "--out-dir", type=Path, default=DEFAULT_OUT_DIR,
        help=f"C directory for av_font_data_*.c (default: {DEFAULT_OUT_DIR})",
    )
    parser.add_argument(
        "--evidence-dir", type=Path, default=DEFAULT_EVIDENCE_DIR,
        help=f"legacy evidence directory for font-preview.png/font-report.json "
             f"(default: {DEFAULT_EVIDENCE_DIR})",
    )
    parser.add_argument(
        "--cjk-evidence-dir", type=Path, default=DEFAULT_CJK_EVIDENCE_DIR,
        help=f"CJK evidence directory for cjk-preview.png/cjk-report.json "
             f"(default: {DEFAULT_CJK_EVIDENCE_DIR})",
    )
    parser.add_argument(
        "--cjk-strings", type=Path, default=DEFAULT_CJK_STRINGS_FILE,
        help=f"UTF-8 CJK character source file (default: {DEFAULT_CJK_STRINGS_FILE})",
    )
    parser.add_argument(
        "--preview-only", action="store_true",
        help="rebuild preview + report without rewriting av_font_data_*.c",
    )
    return parser.parse_args(argv)


def _write_or_read_legacy(face: dict, built: dict, out_dir: Path,
                          preview_only: bool) -> dict:
    path = out_dir / face["file"]
    if not preview_only:
        out_dir.mkdir(parents=True, exist_ok=True)
        c_text = emit_face_c_file(face, built)
        path.write_text(c_text, encoding="ascii", newline="\n")
        data = c_text.encode("ascii")
        print(f"[font] wrote {path} ({len(data)} B)")
    elif path.is_file():
        data = path.read_bytes()
    else:
        data = b""
    return {
        "file": face["file"],
        "path": str(path),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    start_time = time.perf_counter()
    out_dir: Path = args.out_dir
    only: str = args.only
    legacy_faces: list[dict]
    build_cjk: bool
    if only in ("all", "legacy"):
        legacy_faces = list(FACES)
        build_cjk = only == "all"
    elif only == "cjk":
        legacy_faces = []
        build_cjk = True
    else:
        legacy_faces = [f for f in FACES if f["key"] == only]
        build_cjk = False

    try:
        if legacy_faces:
            built_faces = []
            for face in legacy_faces:
                built = build_face(face)
                built_faces.append(built)
                print(f"[font] built {face['key']}: {len(built['sizes'])} sizes x "
                      f"{AV_FONT_GLYPH_COUNT} glyphs, "
                      f"{sum(len(g['packed']) for s in built['sizes'] for g in s['glyphs'])} B packed")

            faces_data = {
                built["key"]: {"sizes": built["sizes"]} for built in built_faces
            }

            written_files = [
                _write_or_read_legacy(face, built, out_dir, args.preview_only)
                for face, built in zip(legacy_faces, built_faces)
            ]

            evidence_dir: Path = args.evidence_dir
            preview_path = evidence_dir / "font-preview.png"
            samples = render_preview(faces_data, preview_path)
            print(f"[font] wrote {preview_path} (480x480)")

            elapsed = time.perf_counter() - start_time
            report = write_report(
                evidence_dir / "font-report.json", built_faces, written_files,
                preview_path, samples, elapsed,
            )
            print(f"[font] wrote {evidence_dir / 'font-report.json'}")
            print(f"[font] total packed alpha: "
                  f"{report['data_bytes']['packed_alpha_bytes_total']} B "
                  f"(raw {report['data_bytes']['raw_alpha_bytes_total']} B, "
                  f"ratio {report['data_bytes']['compression_ratio']})")
            print(f"[font] missing glyphs: {len(report['coverage']['missing_glyphs'])}; "
                  f"fallbacks: {len(report['coverage']['fallbacks_used'])}")

        if build_cjk:
            cjk_start = time.perf_counter()
            chars_info = load_cjk_glyph_list(args.cjk_strings)
            glyph_list = chars_info["glyph_list"]
            check_cjk_coverage(CJK_FACE, glyph_list)
            built_cjk = build_face(CJK_FACE, glyph_list)
            packed_total = sum(
                len(g["packed"]) for s in built_cjk["sizes"] for g in s["glyphs"]
            )
            print(f"[cjk] built cjk: {len(built_cjk['sizes'])} sizes x "
                  f"{len(glyph_list)} glyphs "
                  f"({len(chars_info['non_ascii_codepoints'])} non-ASCII from strings), "
                  f"{packed_total} B packed")

            additional_cps = chars_info["additional_codepoints"]
            cjk_data = {
                "sizes": built_cjk["sizes"],
                "codepoint_index": {
                    cp: AV_FONT_GLYPH_COUNT + i
                    for i, cp in enumerate(additional_cps)
                },
            }

            cjk_file = CJK_FACE["file"]
            cjk_path = out_dir / cjk_file
            if not args.preview_only:
                out_dir.mkdir(parents=True, exist_ok=True)
                c_text = emit_cjk_c_file(CJK_FACE, built_cjk, glyph_list)
                cjk_path.write_text(c_text, encoding="ascii", newline="\n")
                cjk_bytes = c_text.encode("ascii")
                print(f"[cjk] wrote {cjk_path} ({len(cjk_bytes)} B)")
            elif cjk_path.is_file():
                cjk_bytes = cjk_path.read_bytes()
            else:
                cjk_bytes = b""
            written_files = [{
                "file": cjk_file,
                "path": str(cjk_path),
                "bytes": len(cjk_bytes),
                "sha256": hashlib.sha256(cjk_bytes).hexdigest(),
            }]

            cjk_evidence_dir: Path = args.cjk_evidence_dir
            preview_path = cjk_evidence_dir / "cjk-preview.png"
            samples = render_cjk_preview(cjk_data, preview_path)
            print(f"[cjk] wrote {preview_path} (480x480)")

            cjk_elapsed = time.perf_counter() - cjk_start
            total_elapsed = time.perf_counter() - start_time
            report = write_cjk_report(
                cjk_evidence_dir / "cjk-report.json", CJK_FACE, built_cjk,
                chars_info, written_files, preview_path, samples,
                cjk_elapsed, total_elapsed,
            )
            print(f"[cjk] wrote {cjk_evidence_dir / 'cjk-report.json'}")
            print(f"[cjk] total packed alpha: "
                  f"{report['data_bytes']['packed_alpha_bytes_total']} B "
                  f"(raw {report['data_bytes']['raw_alpha_bytes_total']} B, "
                  f"ratio {report['data_bytes']['compression_ratio']})")
            print(f"[cjk] missing glyphs: {report['coverage']['missing_count']}; "
                  f"generation: {report['generator']['elapsed_seconds']} s")
    except FontBuildError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
