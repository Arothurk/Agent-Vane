#!/usr/bin/env python3
"""Token Dial v0.5 UI assets & accessibility verifier (A10).

Checks
------
1. CJK / non-ASCII whitelist across ``components/app_game_runtime/*.c`` and
   ``*.h`` (including hex-escape decoding such as ``"\\xE5\\x89\\xA9..."``,
   adjacent string-literal splicing and ``\\u``/``\\U`` escapes).  Every
   non-ASCII character in a string/char literal must be in
   ``av_ui_cjk_strings.txt`` or the eight fixed symbols ``·–—→←≈●•``.
   Also sanity-checks literal/variable font sizes passed with ``AV_FACE_CJK``
   against the baked sizes {12,13,14,16,18,20,22,24,26,28,32,36}.
2. AV_FACE_CJK glyph coverage: parses ``av_font_data_cjk.c`` directly
   (codepoint index + every size's glyph rows) and verifies ASCII 32..126,
   the eight fixed symbols and every non-ASCII character from
   ``av_ui_cjk_strings.txt`` exist at all 12 sizes.
3. WCAG 2.1 contrast audit: parses ``av_theme.h`` macros and computes
   relative-luminance contrast for the required foreground/background pairs.
4. Hardcoded ``Color`` literals (review list, not errors), 480/safe-area/bottom
   hint constants, and ``av_ui_state.h/.c`` settings row/enum consistency.

Outputs (default ``evidence/polish-v0.5/assets/``):
    report.json, report.md, contrast.json

Exit codes
----------
* 0: no ERROR findings (WARN/INFO do not affect the exit code)
* 1: at least one ERROR finding.  ERROR is reserved for the contract items:
     - CJK/non-ASCII whitelist violations (out-of-table characters)
     - missing/empty AV_FACE_CJK glyph coverage
     - contrast below 4.5:1 for normal-size text pairs
* 2: command-line usage error (argparse)

Self-test: ``python verify_ui_assets.py --self-test`` (temporary dirs only;
no device, no firmware edits, no shared build).

Requires Python 3.10+ standard library only. Pillow is not required.
"""

from __future__ import annotations

import argparse
import ast
import bisect
import hashlib
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

TOOL_NAME = "verify_ui_assets.py"
TOOL_VERSION = "0.5.0"
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
DEFAULT_OUT_DIR = REPO_ROOT / "evidence" / "polish-v0.5" / "assets"

FIXED_SYMBOLS = "·–—→←≈●•"
FIXED_SYMBOL_CODEPOINTS = [0x00B7, 0x2013, 0x2014, 0x2192, 0x2190, 0x2248, 0x25CF, 0x2022]
CJK_ALLOWED_SIZES = [12, 13, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36]
CJK_ALLOWED_SET = set(CJK_ALLOWED_SIZES)
ASCII_CODEPOINTS = list(range(0x20, 0x7F))

SUBPAGE_EXPECTED_COUNTS = {
    "AV_SUB_DISPLAY": 6,
    "AV_SUB_SOUND": 4,
    "AV_SUB_HAPTICS": 2,
    "AV_SUB_FOCUS": 3,
    "AV_SUB_SYSTEM": 5,
    "AV_SUB_PAIR": 2,
}
SCREEN_SAFE = {"x_min": 24, "x_max": 456, "y_min": 20, "y_max": 460}
HINT_STRICT_Y = 444
HINT_FALLBACK_Y = 448
HINT_TARGET_RANGE = (442, 447)

HEX_DIGITS = set("0123456789abcdefABCDEF")
OCT_DIGITS = set("01234567")
SIMPLE_ESCAPES = {
    "a": 7,
    "b": 8,
    "f": 12,
    "n": 10,
    "r": 13,
    "t": 9,
    "v": 11,
    "\\": 92,
    "'": 39,
    '"': 34,
    "?": 63,
}


# ---------------------------------------------------------------------------
# Findings / paths / small utilities
# ---------------------------------------------------------------------------
class Findings:
    def __init__(self) -> None:
        self.errors: list[dict[str, Any]] = []
        self.warnings: list[dict[str, Any]] = []
        self.infos: list[dict[str, Any]] = []

    def add(self, severity: str, code: str, category: str, message: str, **extra: Any) -> dict[str, Any]:
        item: dict[str, Any] = {
            "severity": severity,
            "code": code,
            "category": category,
            "message": message,
        }
        for key, value in extra.items():
            if value is not None:
                item[key] = value
        if severity == "ERROR":
            self.errors.append(item)
        elif severity == "WARN":
            self.warnings.append(item)
        else:
            self.infos.append(item)
        return item

    def error(self, code: str, category: str, message: str, **extra: Any) -> dict[str, Any]:
        return self.add("ERROR", code, category, message, **extra)

    def warn(self, code: str, category: str, message: str, **extra: Any) -> dict[str, Any]:
        return self.add("WARN", code, category, message, **extra)

    def info(self, code: str, category: str, message: str, **extra: Any) -> dict[str, Any]:
        return self.add("INFO", code, category, message, **extra)


def find_runtime_dir(root: Path) -> Path | None:
    root = root.resolve()
    candidates = [
        root / "components" / "app_game_runtime",
        root / "projects" / "token_dial" / "components" / "app_game_runtime",
        root / "token_dial" / "components" / "app_game_runtime",
        root / "agent_vane_ws" / "projects" / "token_dial" / "components" / "app_game_runtime",
        root.parent / "agent_vane_ws" / "projects" / "token_dial" / "components" / "app_game_runtime",
        root.parent / "projects" / "token_dial" / "components" / "app_game_runtime",
        root.parent / "components" / "app_game_runtime",
    ]
    for candidate in candidates:
        if (candidate / "av_theme.h").is_file() or (candidate / "av_ui_cjk_strings.txt").is_file():
            return candidate.resolve()
    return None


def display_path(path: Path, runtime_dir: Path) -> str:
    try:
        return path.resolve().relative_to(runtime_dir.resolve()).as_posix()
    except ValueError:
        return path.name


def runtime_display_path(path: Path, runtime_dir: Path) -> str:
    name = display_path(path, runtime_dir)
    if name.startswith("..") or "/" in name:
        return name
    return f"components/app_game_runtime/{name}"


def read_text_lenient(path: Path) -> tuple[str, bool]:
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig"), True
    except UnicodeDecodeError:
        return data.decode("utf-8-sig", errors="replace"), False


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class LineIndex:
    def __init__(self, text: str) -> None:
        self.starts = [0]
        for m in re.finditer(r"\n", text):
            self.starts.append(m.end())

    def line_of(self, pos: int) -> int:
        return bisect.bisect_right(self.starts, pos)


def line_span(text: str, pos: int) -> tuple[int, int]:
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    if end < 0:
        end = len(text)
    return start, end


def snippet_at(text: str, pos: int, limit: int = 200) -> str:
    start, end = line_span(text, pos)
    s = text[start:end].strip()
    if len(s) > limit:
        s = s[: limit - 3] + "..."
    return s


# ---------------------------------------------------------------------------
# C source lexing / literal extraction / escape decoding
# ---------------------------------------------------------------------------
def scan_c_literals(text: str) -> list[dict[str, Any]]:
    """Extract string and char literals with C escape decoding.

    Handles ``//`` and ``/* */`` comments, backslash line continuations,
    ``\\xHH`` byte escapes (accumulated as bytes then decoded as UTF-8),
    ``\\uXXXX`` / ``\\UXXXXXXXX``, octal escapes, simple escapes, raw UTF-8
    source characters, and same-line adjacent string literal splicing.
    """
    literals: list[dict[str, Any]] = []
    n = len(text)
    i = 0
    line = 1

    while i < n:
        ch = text[i]
        if ch == "\n":
            line += 1
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i + 2)
            if j < 0:
                break
            line += 1
            i = j + 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            j = text.find("*/", i + 2)
            if j < 0:
                line += text.count("\n", i)
                break
            line += text.count("\n", i, j + 2)
            i = j + 2
            continue
        if ch not in ('"', "'"):
            i += 1
            continue

        quote = ch
        kind = "string" if quote == '"' else "char"
        start_i = i
        start_line = line
        i += 1
        buf = bytearray()
        malformed_escape = False
        closed = False

        while i < n:
            c = text[i]
            if c == quote:
                i += 1
                closed = True
                break
            if c == "\n":
                # Unterminated literal at raw newline.
                break
            if c == "\\":
                i += 1
                if i >= n:
                    malformed_escape = True
                    break
                e = text[i]
                if e == "\n":
                    line += 1
                    i += 1
                    continue
                if e == "\r":
                    if i + 1 < n and text[i + 1] == "\n":
                        line += 1
                        i += 2
                        continue
                    i += 1
                    continue
                if e == "x":
                    i += 1
                    j = i
                    while j < n and text[j] in HEX_DIGITS:
                        j += 1
                    if j == i:
                        buf.append(ord("x"))
                        malformed_escape = True
                    else:
                        try:
                            value = int(text[i:j], 16)
                        except ValueError:
                            value = 0
                            malformed_escape = True
                        if value > 0xFF:
                            malformed_escape = True
                        buf.append(value & 0xFF)
                        i = j
                    continue
                if e in ("u", "U"):
                    count = 4 if e == "u" else 8
                    i += 1
                    digits = text[i : i + count]
                    if len(digits) == count and all(d in HEX_DIGITS for d in digits):
                        cp = int(digits, 16)
                        i += count
                        try:
                            buf.extend(chr(cp).encode("utf-8"))
                        except (ValueError, OverflowError):
                            malformed_escape = True
                    else:
                        buf.extend(e.encode("utf-8"))
                        malformed_escape = True
                    continue
                if e in OCT_DIGITS:
                    j = i
                    cnt = 0
                    while j < n and cnt < 3 and text[j] in OCT_DIGITS:
                        j += 1
                        cnt += 1
                    value = int(text[i:j], 8) & 0xFF
                    i = j
                    buf.append(value)
                    continue
                if e in SIMPLE_ESCAPES:
                    buf.append(SIMPLE_ESCAPES[e])
                    i += 1
                    continue
                # Unknown escape: keep the escaped character.
                buf.extend(e.encode("utf-8"))
                i += 1
                malformed_escape = True
                continue
            if ord(c) < 128:
                buf.append(ord(c))
            else:
                buf.extend(c.encode("utf-8"))
            i += 1

        end_i = i
        raw_bytes = bytes(buf)
        try:
            value = raw_bytes.decode("utf-8")
            decode_ok = True
        except UnicodeDecodeError:
            value = raw_bytes.decode("utf-8", errors="replace")
            decode_ok = False

        literals.append(
            {
                "kind": kind,
                "line": start_line,
                "start": start_i,
                "end": end_i,
                "raw": text[start_i : min(end_i, start_i + 200)],
                "bytes": raw_bytes,
                "value": value,
                "closed": closed,
                "decode_ok": decode_ok,
                "malformed_escape": malformed_escape,
            }
        )

    return splice_adjacent_string_literals(text, literals)


def splice_adjacent_string_literals(text: str, literals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(literals) < 2:
        return literals
    merged: list[dict[str, Any]] = []
    for tok in literals:
        if (
            merged
            and tok["kind"] == "string"
            and merged[-1]["kind"] == "string"
            and merged[-1].get("closed", True)
            and tok.get("closed", True)
        ):
            gap = text[merged[-1]["end"] : tok["start"]]
            # Allow whitespace and comments, but not another token or a raw newline.
            stripped = re.sub(r"/\*.*?\*/", "", gap, flags=re.S)
            stripped = re.sub(r"//[^\n]*", "", stripped)
            if "\n" not in gap and re.fullmatch(r"\s*", stripped):
                prev = merged[-1]
                combined = prev["bytes"] + tok["bytes"]
                try:
                    value = combined.decode("utf-8")
                    decode_ok = True
                except UnicodeDecodeError:
                    value = combined.decode("utf-8", errors="replace")
                    decode_ok = False
                prev["bytes"] = combined
                prev["value"] = value
                prev["end"] = tok["end"]
                prev["decode_ok"] = prev.get("decode_ok", True) and tok.get("decode_ok", True) and decode_ok
                prev["raw"] = text[prev["start"] : min(tok["end"], prev["start"] + 200)]
                prev["malformed_escape"] = prev.get("malformed_escape", False) or tok.get("malformed_escape", False)
                continue
        merged.append(dict(tok))
    return merged


def code_only(text: str) -> str:
    """Blank comments and string/char literal contents, preserving length/lines."""
    out = list(text)
    n = len(text)
    i = 0
    while i < n:
        if text.startswith("//", i):
            j = text.find("\n", i)
            if j < 0:
                j = n
            for k in range(i, j):
                out[k] = " "
            i = j
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            end = n if j < 0 else j + 2
            for k in range(i, end):
                if out[k] != "\n":
                    out[k] = " "
            i = end
            continue
        ch = text[i]
        if ch in ('"', "'"):
            quote = ch
            out[i] = " "
            i += 1
            while i < n:
                c = text[i]
                if c == "\\":
                    out[i] = " "
                    i += 1
                    if i < n:
                        if out[i] != "\n":
                            out[i] = " "
                        i += 1
                    continue
                if c == quote:
                    out[i] = " "
                    i += 1
                    break
                if c == "\n":
                    i += 1
                    break
                out[i] = " "
                i += 1
            continue
        i += 1
    return "".join(out)


# ---------------------------------------------------------------------------
# Integer expression / symbol helpers
# ---------------------------------------------------------------------------
def eval_int_expr(expr: str, symbols: dict[str, int]) -> int | None:
    expr = (expr or "").strip()
    if not expr:
        return None
    expr = re.sub(r"\b(0[xX][0-9A-Fa-f]+|\d+)[uUlL]+\b", r"\1", expr)
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None

    def ev(node: ast.AST) -> int | None:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, int) and not isinstance(node.value, bool):
                return node.value
            return None
        if isinstance(node, ast.Name):
            return symbols.get(node.id)
        if isinstance(node, ast.UnaryOp):
            value = ev(node.operand)
            if value is None:
                return None
            if isinstance(node.op, ast.USub):
                return -value
            if isinstance(node.op, ast.UAdd):
                return value
            if isinstance(node.op, ast.Invert):
                return ~value
            return None
        if isinstance(node, ast.BinOp):
            left = ev(node.left)
            right = ev(node.right)
            if left is None or right is None:
                return None
            try:
                if isinstance(node.op, ast.Add):
                    return left + right
                if isinstance(node.op, ast.Sub):
                    return left - right
                if isinstance(node.op, ast.Mult):
                    return left * right
                if isinstance(node.op, ast.Div):
                    if right == 0 or left % right:
                        return None
                    return left // right
                if isinstance(node.op, ast.FloorDiv):
                    return left // right if right else None
                if isinstance(node.op, ast.Mod):
                    return left % right if right else None
                if isinstance(node.op, ast.BitOr):
                    return left | right
                if isinstance(node.op, ast.BitAnd):
                    return left & right
                if isinstance(node.op, ast.BitXor):
                    return left ^ right
                if isinstance(node.op, ast.LShift):
                    return left << right
                if isinstance(node.op, ast.RShift):
                    return left >> right
            except Exception:
                return None
            return None
        return None

    try:
        return ev(tree)
    except Exception:
        return None


def _split_commas_top(body: str) -> list[str]:
    parts: list[str] = []
    cur: list[str] = []
    depth = 0
    for ch in body:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if cur:
        parts.append("".join(cur))
    return parts


def build_int_symbols(code: str) -> dict[str, int]:
    """Collect integer enum entries, #defines and const ints (iteratively)."""
    symbols: dict[str, int] = {}

    enum_bodies: list[str] = []
    for m in re.finditer(r"\benum\s*(?:\w+\s*)?\{(.*?)\}\s*(?:\w+\s*)?;", code, re.S):
        enum_bodies.append(m.group(1))

    define_exprs: list[tuple[str, str]] = []
    for m in re.finditer(r"^\s*#\s*define\s+([A-Za-z_]\w*)\s+([^\n]+)$", code, re.M):
        expr = m.group(2).strip()
        if expr:
            define_exprs.append((m.group(1), expr))

    const_exprs: list[tuple[str, str]] = []
    for m in re.finditer(r"\bconst\s+int\s+([A-Za-z_]\w*)\s*=\s*([^;]+);", code):
        const_exprs.append((m.group(1), m.group(2).strip()))

    enum_entries: list[tuple[str, str | None]] = []
    for body in enum_bodies:
        next_val = 0
        for part in _split_commas_top(body):
            part = part.strip()
            if not part:
                continue
            mm = re.match(r"([A-Za-z_]\w*)\s*(?:=\s*(.+))?$", part, re.S)
            if not mm:
                continue
            name = mm.group(1)
            expr = mm.group(2).strip() if mm.group(2) is not None else None
            if expr is None:
                symbols[name] = next_val
                enum_entries.append((name, None))
                next_val += 1
            else:
                val = eval_int_expr(expr, symbols)
                if val is not None:
                    symbols[name] = val
                    enum_entries.append((name, expr))
                    next_val = val + 1
                else:
                    # Unknown value: leave it unresolved but do not break numbering.
                    enum_entries.append((name, expr))

    for _ in range(4):
        changed = False
        for name, expr in define_exprs:
            if name in symbols:
                continue
            val = eval_int_expr(expr, symbols)
            if val is not None:
                symbols[name] = val
                changed = True
        for name, expr in const_exprs:
            if name in symbols:
                continue
            val = eval_int_expr(expr, symbols)
            if val is not None:
                symbols[name] = val
                changed = True
        if not changed:
            break
    return symbols


def extract_int_constants(text: str) -> tuple[dict[str, int], dict[str, tuple[int, int]]]:
    """Return constants and first definition (line, char position) in text."""
    code = code_only(text)
    symbols = build_int_symbols(code)
    locations: dict[str, tuple[int, int]] = {}
    for name, value in symbols.items():
        patterns = [
            rf"\b{re.escape(name)}\s*=\s*[^,;}}\n]+",
            rf"^\s*#\s*define\s+{re.escape(name)}\s+[^\n]+",
            rf"\bconst\s+int\s+{re.escape(name)}\s*=\s*[^;]+;",
        ]
        for pat in patterns:
            m = re.search(pat, code, re.M)
            if m:
                # Prefer the position of the name itself.
                name_pos = code.find(name, m.start(), m.end())
                locations[name] = (0, name_pos if name_pos >= 0 else m.start())
                break
    return symbols, locations


def extract_int_arrays(code: str) -> list[dict[str, Any]]:
    arrays: list[dict[str, Any]] = []
    for m in re.finditer(
        r"\b(?:static\s+)?const\s+int\s+(\w+)\s*\[\s*\]\s*=\s*\{([^}]*)\}",
        code,
        re.S,
    ):
        values: list[int] = []
        ok = True
        for part in m.group(2).split(","):
            part = part.strip()
            if not part:
                continue
            val = eval_int_expr(part, {})
            if val is None:
                ok = False
                break
            values.append(val)
        if ok:
            arrays.append(
                {
                    "name": m.group(1),
                    "values": values,
                    "start": m.start(),
                    "end": m.end(),
                }
            )
    return arrays


def extract_function_body(code: str, func_name: str) -> tuple[str, int] | None:
    for m in re.finditer(r"\b" + re.escape(func_name) + r"\s*\(", code):
        i = m.end() - 1
        depth = 0
        j = i
        while j < len(code):
            if code[j] == "(":
                depth += 1
            elif code[j] == ")":
                depth -= 1
                if depth == 0:
                    j += 1
                    break
            j += 1
        while j < len(code) and code[j].isspace():
            j += 1
        if j >= len(code) or code[j] != "{":
            continue
        start = j
        depth = 0
        k = j
        while k < len(code):
            if code[k] == "{":
                depth += 1
            elif code[k] == "}":
                depth -= 1
                if depth == 0:
                    return code[start : k + 1], start
            k += 1
    return None


# ---------------------------------------------------------------------------
# 1. CJK / non-ASCII whitelist + AV_FACE_CJK size check
# ---------------------------------------------------------------------------
def load_whitelist(strings_path: Path) -> tuple[set[str], list[str], str]:
    text, ok = read_text_lenient(strings_path)
    chars = {ch for ch in text if ord(ch) > 0x7E}
    whitelist = set(chars) | set(FIXED_SYMBOLS)
    return whitelist, sorted(chars), text


def check_cjk_whitelist(
    runtime_dir: Path,
    source_files: list[Path],
    strings_path: Path,
    findings: Findings,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "strings_file": runtime_display_path(strings_path, runtime_dir),
        "fixed_symbols": FIXED_SYMBOLS,
        "fixed_symbol_codepoints": [f"U+{cp:04X}" for cp in FIXED_SYMBOL_CODEPOINTS],
        "allowed_sizes": list(CJK_ALLOWED_SIZES),
        "files_scanned": [],
        "violations": [],
        "violation_count": 0,
        "cjk_size": {
            "callsites": 0,
            "resolved_literal": 0,
            "resolved_symbol_or_var": 0,
            "unresolved_calls": [],
            "warnings": [],
            "array_checks": [],
        },
    }

    if not strings_path.is_file():
        findings.error(
            "strings_file_missing",
            "cjk_whitelist",
            f"CJK strings whitelist file missing: {runtime_display_path(strings_path, runtime_dir)}",
            file=runtime_display_path(strings_path, runtime_dir),
        )
        whitelist = set(FIXED_SYMBOLS)
        strings_chars: list[str] = []
    else:
        whitelist, strings_chars, _ = load_whitelist(strings_path)

    result["whitelist_non_ascii_count"] = len(strings_chars)
    result["whitelist_non_ascii_chars"] = "".join(strings_chars)
    result["whitelist_effective_count"] = len(whitelist)

    all_literals = 0
    non_ascii_literals = 0
    used_non_ascii: set[str] = set()
    violations: list[dict[str, Any]] = []
    size_warnings: list[dict[str, Any]] = []
    unresolved_calls: list[dict[str, Any]] = []
    array_checks: list[dict[str, Any]] = []
    callsites = 0
    resolved_literal = 0
    resolved_other = 0

    for path in source_files:
        name = path.name
        try:
            data = path.read_bytes()
            text, decode_ok = read_text_lenient(path)
        except OSError as exc:  # pragma: no cover - defensive
            findings.warn("source_read_error", "cjk_whitelist", f"Could not read {name}: {exc}", file=name)
            continue

        if not decode_ok:
            findings.warn(
                "source_not_utf8",
                "cjk_whitelist",
                f"Source {name} is not valid UTF-8; decoded with replacement characters",
                file=runtime_display_path(path, runtime_dir),
            )

        has_high = any(b >= 0x80 for b in data)
        has_escape = (b"\\x" in data) or (b"\\u" in data) or (b"\\U" in data)
        file_literals: list[dict[str, Any]] = []
        if has_high or has_escape:
            file_literals = scan_c_literals(text)
        # else: pure-ASCII source without \x/\u escapes cannot contain non-ASCII literals.

        file_non_ascii = 0
        for tok in file_literals:
            all_literals += 1
            value = tok["value"]
            if any(ord(c) > 0x7E for c in value):
                file_non_ascii += 1
                non_ascii_literals += 1
            if not tok.get("decode_ok", True):
                findings.warn(
                    "literal_invalid_utf8",
                    "cjk_whitelist",
                    f"Literal at {name}:{tok['line']} contains invalid UTF-8 byte escape sequence",
                    file=runtime_display_path(path, runtime_dir),
                    line=tok["line"],
                    snippet=tok["raw"],
                )
            for ch in value:
                cp = ord(ch)
                if cp <= 0x7E:
                    continue
                used_non_ascii.add(ch)
                if ch not in whitelist:
                    violation = {
                        "char": ch,
                        "codepoint": f"U+{cp:04X}",
                        "name": _unicode_name(ch),
                        "file": runtime_display_path(path, runtime_dir),
                        "line": tok["line"],
                        "literal_kind": tok["kind"],
                        "literal_preview": tok["raw"][:100],
                        "category": "cjk_whitelist_violation",
                    }
                    violations.append(violation)
                    findings.error(
                        "cjk_whitelist_violation",
                        "cjk_whitelist",
                        (
                            f"{runtime_display_path(path, runtime_dir)}:{tok['line']}: "
                            f"non-ASCII character {ascii(ch)} (U+{cp:04X}) is not in "
                            "av_ui_cjk_strings.txt or the fixed symbols"
                        ),
                        file=runtime_display_path(path, runtime_dir),
                        line=tok["line"],
                        char=ch,
                        codepoint=f"U+{cp:04X}",
                        snippet=tok["raw"][:120],
                        fix=(
                            "Use only characters from av_ui_cjk_strings.txt / fixed symbols, "
                            "or get explicit approval to extend the CJK table and rebuild fonts."
                        ),
                    )

        result["files_scanned"].append(
            {
                "file": runtime_display_path(path, runtime_dir),
                "bytes": len(data),
                "literals": len(file_literals),
                "non_ascii_literals": file_non_ascii,
                "fast_path_ascii_only": not (has_high or has_escape),
            }
        )

        # --- AV_FACE_CJK size heuristic ------------------------------------
        cleaned = code_only(text)
        line_index = LineIndex(text)
        symbols = build_int_symbols(cleaned)
        arrays = extract_int_arrays(cleaned)

        # Validate integer ladders whose names clearly denote CJK sizes.
        for arr in arrays:
            if "cjk" in arr["name"].lower():
                bad = [v for v in arr["values"] if v not in CJK_ALLOWED_SET]
                check = {
                    "file": runtime_display_path(path, runtime_dir),
                    "line": line_index.line_of(arr["start"]),
                    "name": arr["name"],
                    "values": arr["values"],
                    "bad_values": bad,
                    "ok": not bad,
                }
                array_checks.append(check)
                if bad:
                    msg = (
                        f"{check['file']}:{check['line']}: size ladder {arr['name']} "
                        f"contains non-baked CJK size(s) {bad} (allowed: {CJK_ALLOWED_SIZES})"
                    )
                    size_warnings.append({**check, "message": msg})
                    findings.warn(
                        "cjk_size_ladder_not_baked",
                        "cjk_whitelist",
                        msg,
                        file=check["file"],
                        line=check["line"],
                        fix="Use only baked AV_FACE_CJK sizes 12,13,14,16,18,20,22,24,26,28,32,36.",
                    )

        for m in re.finditer(r"\bAV_FACE_CJK\b", cleaned):
            pos = m.start()
            n = len(cleaned)
            j = m.end()
            while j < n and cleaned[j].isspace():
                j += 1
            if j >= n or cleaned[j] != ",":
                continue
            k = pos - 1
            while k >= 0 and cleaned[k].isspace():
                k -= 1
            if k < 0 or cleaned[k] not in "(,":
                continue
            # Find the enclosing call's opening parenthesis.
            if cleaned[k] == "(":
                open_idx = k
                arg_index = 0
            else:
                depth = 0
                p = k
                open_idx = -1
                while p >= 0:
                    if cleaned[p] == ")":
                        depth += 1
                    elif cleaned[p] == "(":
                        if depth == 0:
                            open_idx = p
                            break
                        depth -= 1
                    p -= 1
                arg_index = -1
                if open_idx >= 0:
                    # Count top-level commas between '(' and AV_FACE_CJK.
                    depth = 0
                    arg_index = 0
                    for q in range(open_idx + 1, pos):
                        cq = cleaned[q]
                        if cq in "([{":
                            depth += 1
                        elif cq in ")]}":
                            depth = max(0, depth - 1)
                        elif cq == "," and depth == 0:
                            arg_index += 1
            if open_idx < 0 or arg_index != 0:
                # e.g. hs_pick_size(kSizeTitleCjk, n, AV_FACE_CJK, 0, ...)
                continue

            func_match = re.search(r"([A-Za-z_]\w*)\s*$", cleaned[:open_idx])
            func = func_match.group(1) if func_match else "<unknown>"
            # Extract the next argument (first argument after face).
            depth = 0
            q = j + 1
            while q < n:
                cq = cleaned[q]
                if cq in "([{":
                    depth += 1
                elif cq in ")]}":
                    if depth == 0:
                        break
                    depth -= 1
                elif cq == "," and depth == 0:
                    break
                q += 1
            arg_raw = cleaned[j + 1 : q].strip()
            arg = re.sub(r"\s+", " ", arg_raw)
            line_no = line_index.line_of(pos)
            callsites += 1
            call_info = {
                "file": runtime_display_path(path, runtime_dir),
                "line": line_no,
                "function": func,
                "size_arg": arg,
                "snippet": snippet_at(text, pos, 160),
            }
            if not arg:
                unresolved_calls.append({**call_info, "reason": "empty size argument"})
                continue

            # Direct integer literal.
            if re.fullmatch(r"\d+", arg):
                value = int(arg)
                resolved_literal += 1
                if value not in CJK_ALLOWED_SET:
                    msg = (
                        f"{call_info['file']}:{line_no}: {func}(AV_FACE_CJK, {value}) uses "
                        f"non-baked CJK size {value}px (allowed: {CJK_ALLOWED_SIZES})"
                    )
                    size_warnings.append({**call_info, "value": value, "message": msg})
                    findings.warn(
                        "cjk_size_not_baked",
                        "cjk_whitelist",
                        msg,
                        file=call_info["file"],
                        line=line_no,
                        fix="Use only baked AV_FACE_CJK sizes 12,13,14,16,18,20,22,24,26,28,32,36.",
                    )
                continue

            resolved_values = resolve_cjk_size_values(arg, cleaned, pos, symbols, arrays)
            if resolved_values:
                resolved_other += 1
                bad = sorted(v for v in resolved_values if v not in CJK_ALLOWED_SET)
                if bad:
                    msg = (
                        f"{call_info['file']}:{line_no}: {func}(AV_FACE_CJK, {arg}) resolves to "
                        f"non-baked CJK size(s) {bad} (allowed: {CJK_ALLOWED_SIZES})"
                    )
                    size_warnings.append(
                        {**call_info, "resolved_values": sorted(resolved_values), "bad_values": bad, "message": msg}
                    )
                    findings.warn(
                        "cjk_size_not_baked",
                        "cjk_whitelist",
                        msg,
                        file=call_info["file"],
                        line=line_no,
                        fix="Use only baked AV_FACE_CJK sizes 12,13,14,16,18,20,22,24,26,28,32,36.",
                    )
            else:
                unresolved_calls.append({**call_info, "reason": "could not statically resolve size expression"})

    result["literals_scanned"] = all_literals
    result["non_ascii_literals"] = non_ascii_literals
    result["used_non_ascii_unique_count"] = len(used_non_ascii)
    result["used_non_ascii_chars"] = "".join(sorted(used_non_ascii))
    result["violations"] = violations
    result["violation_count"] = len(violations)
    result["cjk_size"] = {
        "callsites": callsites,
        "resolved_literal": resolved_literal,
        "resolved_symbol_or_var": resolved_other,
        "unresolved_calls": unresolved_calls,
        "unresolved_count": len(unresolved_calls),
        "warnings": size_warnings,
        "warning_count": len(size_warnings),
        "array_checks": array_checks,
    }
    return result


def _unicode_name(ch: str) -> str:
    try:
        import unicodedata

        return unicodedata.name(ch)
    except Exception:
        return "UNKNOWN"


def _split_ternary(expr: str) -> tuple[str, str] | None:
    depth = 0
    q = -1
    for i, ch in enumerate(expr):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif ch == "?" and depth == 0:
            q = i
            break
    if q < 0:
        return None
    depth = 0
    colon = -1
    nested_q = 0
    for i in range(q + 1, len(expr)):
        ch = expr[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif depth == 0:
            if ch == "?":
                nested_q += 1
            elif ch == ":":
                if nested_q == 0:
                    colon = i
                    break
                nested_q -= 1
    if colon < 0:
        return None
    return expr[:q].strip(), expr[q + 1 : colon].strip(), expr[colon + 1 :].strip()


def resolve_cjk_size_values(
    arg: str,
    code: str,
    pos: int,
    symbols: dict[str, int],
    arrays: list[dict[str, Any]],
) -> set[int] | None:
    arg = arg.strip()
    while arg.startswith("(") and arg.endswith(")"):
        arg = arg[1:-1].strip()

    direct = eval_int_expr(arg, symbols)
    if direct is not None:
        return {direct}

    # Expression with integer literals only, e.g. "large ? 16 : 14".
    if re.fullmatch(r"[\w\s?:+\-*/<>!=&|()]+", arg) and re.search(r"\b\d+\b", arg):
        tri = _split_ternary(arg)
        if tri:
            _cond, a, b = tri
            vals: set[int] = set()
            for branch in (a, b):
                v = eval_int_expr(branch, symbols)
                if v is None:
                    tri2 = _split_ternary(branch)
                    if tri2:
                        v1 = eval_int_expr(tri2[1], symbols)
                        v2 = eval_int_expr(tri2[2], symbols)
                        if v1 is not None:
                            vals.add(v1)
                        if v2 is not None:
                            vals.add(v2)
                        continue
                    return None
                vals.add(v)
            return vals or None

    # Resolve a variable / struct field name from local assignments or symbols.
    mm = re.search(r"([A-Za-z_]\w*)\s*$", arg)
    if not mm:
        return None
    var = mm.group(1)
    if var in symbols and re.fullmatch(r"[A-Za-z_]\w*", arg):
        return {symbols[var]}

    prefix = code[max(0, pos - 4000) : pos]
    # Find simple declaration/assignment, including struct fields (L.left_px / L->left_px).
    assign_re = re.compile(
        rf"(?:[A-Za-z_]\w*\s*(?:->|\.)\s*)?\b{re.escape(var)}\s*=(?!=)\s*([^;]+);"
    )
    matches = list(assign_re.finditer(prefix))
    values: set[int] = set()
    any_resolved = False
    all_resolved = True
    for am in matches[-12:]:
        rhs = am.group(1).strip()
        resolved_rhs = _resolve_rhs(rhs, prefix[: am.start()], symbols, arrays)
        if resolved_rhs:
            values.update(resolved_rhs)
            any_resolved = True
        else:
            all_resolved = False
    if any_resolved:
        # Keep heuristic behavior: if some branch is unresolved, still return known
        # baked values (but do not hide out-of-set values).
        return values
    return None


def _resolve_rhs(
    rhs: str,
    prefix: str,
    symbols: dict[str, int],
    arrays: list[dict[str, Any]],
) -> set[int] | None:
    rhs = rhs.strip()
    if not rhs:
        return None
    tri = _split_ternary(rhs)
    if tri:
        _cond, a, b = tri
        result: set[int] = set()
        for branch in (a, b):
            branch_vals = _resolve_rhs(branch, prefix, symbols, arrays)
            if branch_vals is None:
                return None
            result.update(branch_vals)
        return result or None
    val = eval_int_expr(rhs, symbols)
    if val is not None:
        return {val}
    # Array subscript: sizes[i], or direct array name.
    am = re.match(r"([A-Za-z_]\w*)\s*(?:\[[^\]]*\])?$", rhs)
    if am:
        base = am.group(1)
        if base in symbols:
            return {symbols[base]}
        candidate_arrays = [arr for arr in arrays if arr["name"] == base]
        # nearest declaration before the assignment (prefix text) if available;
        # arrays are positions in the same code string, try last declared before use.
        if candidate_arrays:
            # choose the last array whose declaration start is before prefix end
            # (we only have local prefix length, not absolute; use last in file
            # if unique, else last candidate).
            arr = candidate_arrays[-1]
            if arr["values"]:
                return set(arr["values"])
    return None


# ---------------------------------------------------------------------------
# 2. AV_FACE_CJK glyph coverage
# ---------------------------------------------------------------------------
def parse_font_coverage_text(
    font_text: str,
    strings_text: str,
    strings_file: Path | None = None,
) -> dict[str, Any]:
    non_ascii_cps = sorted({ord(ch) for ch in strings_text if ord(ch) > 0x7E})
    additional_cps = [cp for cp in non_ascii_cps if cp not in FIXED_SYMBOL_CODEPOINTS]
    expected_cps: list[int] = list(ASCII_CODEPOINTS) + list(FIXED_SYMBOL_CODEPOINTS) + additional_cps
    expected_set = set(expected_cps)
    source_by_cp: dict[int, list[str]] = {}
    for cp in ASCII_CODEPOINTS:
        source_by_cp.setdefault(cp, []).append("ascii")
    for cp in FIXED_SYMBOL_CODEPOINTS:
        source_by_cp.setdefault(cp, []).append("fixed_symbol")
    for cp in non_ascii_cps:
        if cp not in FIXED_SYMBOL_CODEPOINTS:
            source_by_cp.setdefault(cp, []).append("strings_non_ascii")
        else:
            source_by_cp.setdefault(cp, []).append("strings_non_ascii")

    result: dict[str, Any] = {
        "schema": "token-dial/ui-assets-font-coverage/v1",
        "font_file": "components/app_game_runtime/av_font_data_cjk.c",
        "strings_file": strings_file.name if strings_file else "av_ui_cjk_strings.txt",
        "required": {
            "ascii": len(ASCII_CODEPOINTS),
            "fixed_symbols": len(FIXED_SYMBOL_CODEPOINTS),
            "fixed_symbol_codepoints": [f"U+{cp:04X}" for cp in FIXED_SYMBOL_CODEPOINTS],
            "strings_non_ascii": len(non_ascii_cps),
            "additional_beyond_fixed_symbols": len(additional_cps),
            "total_unique_codepoints": len(expected_cps),
        },
        "expected_sizes": list(CJK_ALLOWED_SIZES),
        "parsed_sizes": [],
        "missing_sizes": [],
        "codepoint_index": {
            "declared_count": None,
            "parsed_count": 0,
            "count_symbol": None,
            "matches_expected_additional": False,
            "sorted_ascending": None,
            "unique": None,
            "unexpected_codepoints": [],
            "missing_codepoints_in_index": [],
        },
        "rows_per_size": {},
        "missing": [],
        "missing_count": 0,
        "covered_count": 0,
        "warnings": [],
        "fonts_report_comparison": None,
    }
    warnings: list[str] = []

    # --- codepoint index table --------------------------------------------
    cp_index: list[int] = []
    m = re.search(
        r"const\s+uint32_t\s+av_font_cjk_codepoints\s*\[\s*(\d+)\s*\]\s*=\s*\{(.*?)\}\s*;",
        font_text,
        re.S,
    )
    if not m:
        warnings.append("av_font_cjk_codepoints[] table not found in av_font_data_cjk.c")
    else:
        declared = int(m.group(1))
        cp_index = [int(x, 16) for x in re.findall(r"0[xX]([0-9A-Fa-f]+)[uUlL]*", m.group(2))]
        result["codepoint_index"]["declared_count"] = declared
        result["codepoint_index"]["parsed_count"] = len(cp_index)
        if declared != len(cp_index):
            warnings.append(
                f"av_font_cjk_codepoints declared [{declared}] but parsed {len(cp_index)} entries"
            )
    m_count = re.search(r"const\s+uint16_t\s+av_font_cjk_codepoint_count\s*=\s*(\d+)\s*;", font_text)
    if m_count:
        count_symbol = int(m_count.group(1))
        result["codepoint_index"]["count_symbol"] = count_symbol
        if count_symbol != len(cp_index):
            warnings.append(
                f"av_font_cjk_codepoint_count={count_symbol} differs from codepoint table length {len(cp_index)}"
            )
    else:
        warnings.append("av_font_cjk_codepoint_count symbol not found")
    result["codepoint_index"]["sorted_ascending"] = all(
        cp_index[i] < cp_index[i + 1] for i in range(len(cp_index) - 1)
    )
    result["codepoint_index"]["unique"] = len(cp_index) == len(set(cp_index))
    result["codepoint_index"]["matches_expected_additional"] = cp_index == additional_cps
    unexpected = sorted(set(cp_index) - set(additional_cps))
    missing_in_index = sorted(set(additional_cps) - set(cp_index))
    result["codepoint_index"]["unexpected_codepoints"] = [f"U+{cp:04X}" for cp in unexpected]
    result["codepoint_index"]["missing_codepoints_in_index"] = [f"U+{cp:04X}" for cp in missing_in_index]
    if not result["codepoint_index"]["sorted_ascending"]:
        warnings.append("av_font_cjk_codepoints[] is not strictly ascending")
    if not result["codepoint_index"]["unique"]:
        warnings.append("av_font_cjk_codepoints[] contains duplicate codepoints")
    if cp_index != additional_cps:
        warnings.append(
            "av_font_cjk_codepoints[] does not match the current av_ui_cjk_strings.txt non-ASCII set "
            f"(table {len(cp_index)} vs expected {len(additional_cps)})"
        )
    if missing_in_index:
        warnings.append(
            "non-ASCII codepoints missing from av_font_cjk_codepoints[]: "
            + ", ".join(f"U+{cp:04X}" for cp in missing_in_index[:20])
        )

    # --- per-size glyph tables --------------------------------------------
    row_re = re.compile(
        r"\{\s*(NULL|[A-Za-z_]\w*\s*\+\s*\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,"
        r"\s*(-?\d+)\s*,\s*(-?\d+)\s*\}\s*,\s*/\*\s*(U\+[0-9A-Fa-f]{4,6})\b"
    )
    blocks: dict[int, dict[str, Any]] = {}
    for bm in re.finditer(
        r"static\s+const\s+av_glyph_t\s+av_fcjk_(\d+)_glyphs\s*\[\s*(\d+)\s*\]\s*=\s*\{(.*?)\n\}\s*;",
        font_text,
        re.S,
    ):
        px = int(bm.group(1))
        declared = int(bm.group(2))
        body = bm.group(3)
        rows: dict[int, dict[str, Any]] = {}
        row_count = 0
        duplicate = False
        order_cps: list[int] = []
        for rm in row_re.finditer(body):
            row_count += 1
            ptr = rm.group(1)
            advance, width, height = int(rm.group(2)), int(rm.group(3)), int(rm.group(4))
            x_off, y_off = int(rm.group(5)), int(rm.group(6))
            cp = int(rm.group(7)[2:], 16)
            order_cps.append(cp)
            if cp in rows:
                duplicate = True
            rows[cp] = {
                "ptr": ptr,
                "advance": advance,
                "width": width,
                "height": height,
                "x_off": x_off,
                "y_off": y_off,
                "empty": ptr.upper() == "NULL" or width <= 0 or height <= 0 or advance <= 0,
            }
        blocks[px] = {
            "declared": declared,
            "row_count": row_count,
            "rows": rows,
            "duplicate": duplicate,
            "order_cps": order_cps,
        }
        result["rows_per_size"][str(px)] = {
            "declared": declared,
            "parsed": row_count,
            "duplicate_codepoints": duplicate,
        }
        if row_count != declared:
            warnings.append(
                f"av_fcjk_{px}_glyphs declared [{declared}] but parsed {row_count} glyph rows"
            )
        if duplicate:
            warnings.append(f"av_fcjk_{px}_glyphs contains duplicate codepoint rows")
        if row_count != len(expected_cps):
            warnings.append(
                f"av_fcjk_{px}_glyphs has {row_count} rows, expected {len(expected_cps)}"
            )

    # --- size table --------------------------------------------------------
    sizes: list[int] = []
    sm = re.search(
        r"static\s+const\s+av_font_size_t\s+av_fcjk_sizes\s*\[\s*(\d+)\s*\]\s*=\s*\{(.*?)\}\s*;",
        font_text,
        re.S,
    )
    if not sm:
        warnings.append("av_fcjk_sizes[] table not found in av_font_data_cjk.c")
    else:
        declared_sizes = int(sm.group(1))
        sizes = [int(x) for x in re.findall(r"av_fcjk_(\d+)\b", sm.group(2))]
        if declared_sizes != len(sizes):
            warnings.append(
                f"av_fcjk_sizes declared [{declared_sizes}] but parsed {len(sizes)} entries"
            )
    result["parsed_sizes"] = sizes
    if sizes != list(CJK_ALLOWED_SIZES):
        result["missing_sizes"] = [px for px in CJK_ALLOWED_SIZES if px not in sizes]
        warnings.append(
            f"av_fcjk_sizes[] = {sizes} differs from required baked sizes {CJK_ALLOWED_SIZES}"
        )
    elif not sm:
        result["missing_sizes"] = list(CJK_ALLOWED_SIZES)

    # --- coverage check ----------------------------------------------------
    missing_entries: list[dict[str, Any]] = []
    covered_count = 0
    all_sizes = list(CJK_ALLOWED_SIZES)
    for px in all_sizes:
        block = blocks.get(px)
        if block is None:
            for cp in expected_cps:
                missing_entries.append(
                    {
                        "codepoint": f"U+{cp:04X}",
                        "char": chr(cp),
                        "sources": source_by_cp.get(cp, []),
                        "size": px,
                        "reason": "missing size table (av_fcjk_<px>_glyphs not found or size not listed)",
                    }
                )
            continue
        rows = block["rows"]
        for cp in expected_cps:
            row = rows.get(cp)
            if row is None:
                missing_entries.append(
                    {
                        "codepoint": f"U+{cp:04X}",
                        "char": chr(cp),
                        "sources": source_by_cp.get(cp, []),
                        "size": px,
                        "reason": "missing glyph row",
                    }
                )
                continue
            if cp == 0x20:
                # Space is intentionally NULL/empty with a positive advance.
                if row["advance"] <= 0:
                    missing_entries.append(
                        {
                            "codepoint": f"U+{cp:04X}",
                            "char": " ",
                            "sources": source_by_cp.get(cp, []),
                            "size": px,
                            "reason": "space glyph has non-positive advance",
                        }
                    )
                else:
                    covered_count += 1
                continue
            if row["empty"]:
                missing_entries.append(
                    {
                        "codepoint": f"U+{cp:04X}",
                        "char": chr(cp),
                        "sources": source_by_cp.get(cp, []),
                        "size": px,
                        "reason": "NULL pointer or empty/zero-size glyph mask",
                    }
                )
            else:
                covered_count += 1

    result["missing"] = missing_entries
    result["missing_count"] = len(missing_entries)
    result["covered_count"] = covered_count
    result["expected_entries_total"] = len(expected_cps) * len(all_sizes)
    result["warnings"] = warnings
    return result


def check_font_coverage(
    runtime_dir: Path,
    strings_path: Path,
    findings: Findings,
) -> dict[str, Any]:
    font_path = runtime_dir / "av_font_data_cjk.c"
    empty = {
        "font_file": runtime_display_path(font_path, runtime_dir),
        "strings_file": runtime_display_path(strings_path, runtime_dir),
        "missing": [],
        "missing_count": 0,
        "warnings": [],
    }
    if not strings_path.is_file():
        # Already reported by whitelist check.
        empty["warnings"] = ["CJK strings file missing; coverage could not be computed"]
        return empty
    if not font_path.is_file():
        findings.error(
            "font_data_missing",
            "font_coverage",
            f"AV_FACE_CJK data file missing: {runtime_display_path(font_path, runtime_dir)}",
            file=runtime_display_path(font_path, runtime_dir),
        )
        empty["warnings"] = ["av_font_data_cjk.c missing"]
        return empty

    try:
        font_text, font_ok = read_text_lenient(font_path)
        strings_text, _ = read_text_lenient(strings_path)
    except OSError as exc:  # pragma: no cover - defensive
        findings.error("font_data_read_error", "font_coverage", f"Could not read font data: {exc}")
        empty["warnings"] = [f"read error: {exc}"]
        return empty
    if not font_ok:
        findings.warn(
            "font_data_not_ascii_utf8",
            "font_coverage",
            "av_font_data_cjk.c is not valid UTF-8",
            file=runtime_display_path(font_path, runtime_dir),
        )

    coverage = parse_font_coverage_text(font_text, strings_text, strings_path)
    coverage["font_file"] = runtime_display_path(font_path, runtime_dir)
    coverage["strings_file"] = runtime_display_path(strings_path, runtime_dir)

    for warning in coverage["warnings"]:
        findings.warn(
            "font_table_warning",
            "font_coverage",
            warning,
            file=runtime_display_path(font_path, runtime_dir),
        )

    if coverage["missing_count"]:
        # Group for concise findings while keeping full missing list in JSON.
        by_cp: dict[str, list[int]] = {}
        for item in coverage["missing"]:
            by_cp.setdefault(item["codepoint"], []).append(item["size"])
        for cp, sizes in sorted(by_cp.items())[:80]:
            char = next((m["char"] for m in coverage["missing"] if m["codepoint"] == cp), "?")
            findings.error(
                "font_coverage_missing",
                "font_coverage",
                (
                    f"AV_FACE_CJK missing glyph for {cp} ({ascii(char)}) at size(s) "
                    f"{sorted(set(sizes))}"
                ),
                file=coverage["font_file"],
                codepoint=cp,
                char=char,
                sizes=sorted(set(sizes)),
                fix=(
                    "Add the character to av_ui_cjk_strings.txt only if approved, then "
                    "regenerate av_font_data_cjk.c with tools/build_firmware_fonts.py."
                ),
            )
        if len(by_cp) > 80:
            findings.error(
                "font_coverage_missing_more",
                "font_coverage",
                f"... and {len(by_cp) - 80} more missing codepoints (see report.json)",
                file=coverage["font_file"],
            )

    # Compare against the optional generation report.
    report_path = REPO_ROOT / "evidence" / "polish-v0.4" / "fonts" / "cjk-report.json"
    comparison: dict[str, Any] = {
        "report_path": str(report_path),
        "present": report_path.is_file(),
    }
    if report_path.is_file():
        try:
            report_data = json.loads(report_path.read_text(encoding="utf-8"))
            report_font_sha = None
            for item in report_data.get("data_bytes", {}).get("generated_files", []):
                if item.get("file") == "av_font_data_cjk.c":
                    report_font_sha = item.get("sha256")
                    break
            current_font_sha = sha256_file(font_path)
            current_strings_sha = sha256_file(strings_path)
            comparison.update(
                {
                    "report_generated_at": report_data.get("generated_at"),
                    "report_missing_count": report_data.get("coverage", {}).get("missing_count"),
                    "report_glyphs_per_size": report_data.get("characters", {}).get("glyphs_per_face_size"),
                    "report_font_sha256": report_font_sha,
                    "current_font_sha256": current_font_sha,
                    "font_matches_report": report_font_sha == current_font_sha,
                    "report_strings_sha256": report_data.get("source_strings", {}).get("sha256"),
                    "current_strings_sha256": current_strings_sha,
                    "strings_matches_report": report_data.get("source_strings", {}).get("sha256")
                    == current_strings_sha,
                }
            )
            if report_font_sha and report_font_sha != current_font_sha:
                findings.warn(
                    "font_report_stale",
                    "font_coverage",
                    "av_font_data_cjk.c SHA-256 differs from cjk-report.json (font data changed after report generation; direct C-table check is authoritative)",
                    file=coverage["font_file"],
                    report=str(report_path),
                )
            if report_data.get("source_strings", {}).get("sha256") != current_strings_sha:
                findings.warn(
                    "strings_report_stale",
                    "font_coverage",
                    "av_ui_cjk_strings.txt SHA-256 differs from cjk-report.json",
                    file=coverage["strings_file"],
                    report=str(report_path),
                )
        except Exception as exc:  # pragma: no cover - defensive
            comparison["error"] = str(exc)
            findings.warn(
                "font_report_unreadable",
                "font_coverage",
                f"Could not parse cjk-report.json: {exc}",
                report=str(report_path),
            )
    coverage["fonts_report_comparison"] = comparison
    return coverage


# ---------------------------------------------------------------------------
# 3. WCAG 2.1 contrast audit
# ---------------------------------------------------------------------------
def srgb_channel_to_linear(value: int) -> float:
    c = value / 255.0
    if c <= 0.04045:
        return c / 12.92
    return ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb: Iterable[int]) -> float:
    r, g, b = list(rgb)[:3]
    return 0.2126 * srgb_channel_to_linear(r) + 0.7152 * srgb_channel_to_linear(g) + 0.0722 * srgb_channel_to_linear(b)


def contrast_ratio(rgb_a: Iterable[int], rgb_b: Iterable[int]) -> float:
    la = relative_luminance(rgb_a)
    lb = relative_luminance(rgb_b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def rgb_to_hex(rgb: Iterable[int]) -> str:
    r, g, b = list(rgb)[:3]
    return f"#{r:02X}{g:02X}{b:02X}"


def parse_theme_colors(theme_text: str) -> dict[str, dict[str, Any]]:
    colors: dict[str, dict[str, Any]] = {}
    pattern = re.compile(
        r"#\s*define\s+(AV_COL_\w+)\s+\(\(\s*Color\s*\)\s*\{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}\)"
    )
    for m in pattern.finditer(theme_text):
        name = m.group(1)
        r, g, b, a = int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))
        colors[name] = {
            "rgb": [r, g, b],
            "rgba": [r, g, b, a],
            "hex": rgb_to_hex((r, g, b)),
            "alpha": a,
            "luminance": relative_luminance((r, g, b)),
        }
    return colors


def _fix_for_failed_pair(
    fg: str,
    bg: str,
    colors: dict[str, dict[str, Any]],
    fallback: str,
) -> str:
    if bg == "AV_COL_TRACK" and fg == "AV_COL_ASH":
        return (
            "Do not draw ASH text on TRACK (4.19:1 < 4.5:1); darken the track surface, "
            "or use AV_COL_BONE (11.72:1 on TRACK). If TRACK is only a bar/ruler fill, no text fix is needed."
        )
    if bg == "AV_COL_TRACK" and fg == "AV_COL_DIM_BONE":
        return (
            "TRACK is a bar/ruler surface, not a text surface; DIM_BONE on TRACK is 3.59:1 "
            "(passes 3.0:1 non-text threshold, fails 4.5:1 text). Do not place dimmed text on TRACK; "
            "use AV_COL_BONE (11.72:1) if text is required."
        )
    if bg == "AV_COL_TRACK" and fg == "AV_COL_WEEK_DIM":
        return (
            "WEEK_DIM on TRACK is 2.32:1, below even the 3.0:1 non-text graphic threshold. "
            "Brighten WEEK_DIM for bar fills, or use AV_COL_ASH / AV_COL_BONE and darken TRACK."
        )
    if fg == "AV_COL_WEEK_DIM" and bg in ("AV_COL_VOID", "AV_COL_CARBON", "AV_COL_CARD"):
        ash = colors.get("AV_COL_ASH", {}).get("rgb")
        b = colors.get(bg, {}).get("rgb")
        if ash and b:
            ash_ratio = contrast_ratio(ash, b)
            alt = f"AV_COL_ASH ({ash_ratio:.2f}:1 on {bg})"
        else:
            alt = "AV_COL_ASH"
        return (
            f"Use {alt} for the small row-index / '//' text (observed in av_hub_screen.c and "
            "av_secondary.c), or brighten AV_COL_WEEK_DIM to meet >=4.5:1 on VOID/CARBON/CARD. "
            "Keep WEEK_DIM only for non-text graphics if brightened to >=3.0:1."
        )
    f = colors.get(fg, {}).get("rgb")
    b = colors.get(bg, {}).get("rgb")
    if f and b:
        return (
            f"Increase contrast between {fg} and {bg} (current {contrast_ratio(f, b):.2f}:1) "
            "by brightening the foreground or darkening the background to meet the threshold."
        )
    return fallback


def _pair(
    fg: str,
    bg: str,
    colors: dict[str, dict[str, Any]],
    *,
    category: str,
    usage: str,
    threshold: float,
    threshold_kind: str,
    severity_if_fail: str,
    fix: str,
    notes: str = "",
    graphic_threshold: float | None = 3.0,
) -> dict[str, Any] | None:
    f = colors.get(fg)
    b = colors.get(bg)
    if not f or not b:
        return None
    ratio = contrast_ratio(f["rgb"], b["rgb"])
    passes = ratio + 1e-9 >= threshold
    item: dict[str, Any] = {
        "id": f"{fg}_on_{bg}",
        "fg": fg,
        "bg": bg,
        "fg_rgb": f["rgb"],
        "fg_hex": f["hex"],
        "bg_rgb": b["rgb"],
        "bg_hex": b["hex"],
        "ratio": round(ratio, 4),
        "ratio_rounded": round(ratio, 2),
        "category": category,
        "usage": usage,
        "threshold": threshold,
        "threshold_kind": threshold_kind,
        "passes_threshold": passes,
        "severity": "pass" if passes else severity_if_fail,
        "notes": notes,
        "fix": _fix_for_failed_pair(fg, bg, colors, fix) if not passes else "",
    }
    if graphic_threshold is not None:
        item["non_text_threshold"] = graphic_threshold
        item["passes_non_text_3_0"] = ratio + 1e-9 >= graphic_threshold
    return item


def build_contrast_report(
    colors: dict[str, dict[str, Any]],
    theme_file: str,
    token_usage: dict[str, Any] | None = None,
    supplementary: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    pairs: list[dict[str, Any]] = []
    missing_pairs: list[dict[str, Any]] = []

    def add(fg: str, bg: str, **kwargs: Any) -> None:
        item = _pair(fg, bg, colors, **kwargs)
        if item is None:
            missing_pairs.append({"fg": fg, "bg": bg, "reason": "color token missing from av_theme.h"})
        else:
            pairs.append(item)

    # Text / auxiliary text tokens against all four background tokens.
    for fg in ("AV_COL_BONE", "AV_COL_ASH", "AV_COL_DIM_BONE", "AV_COL_WEEK_DIM"):
        for bg in ("AV_COL_VOID", "AV_COL_CARBON", "AV_COL_CARD", "AV_COL_TRACK"):
            if fg == "AV_COL_BONE":
                category = "body_text"
                usage = "Primary/body text and large numbers"
                sev = "error"
                notes = "Primary text token; normal-size body threshold 4.5:1."
            elif fg == "AV_COL_ASH":
                category = "aux_text"
                usage = "Secondary/auxiliary labels, hints, axes, unit text"
                if bg == "AV_COL_TRACK":
                    sev = "warn"
                    notes = (
                        "TRACK is a progress-bar/ruler surface, not a text background in current "
                        "sources; if used as text surface it fails normal-text 4.5:1."
                    )
                else:
                    sev = "error"
                    notes = "Auxiliary text token; normal-size text threshold 4.5:1."
            elif fg == "AV_COL_DIM_BONE":
                category = "dim_text"
                usage = "Dimmed/stale/unselected secondary text and AOD dim digit"
                if bg == "AV_COL_TRACK":
                    sev = "warn"
                    notes = (
                        "TRACK is a non-text bar/ruler surface; dimmed text is not drawn on it. "
                        "Passes 3.0:1 non-text threshold, fails 4.5:1 text threshold."
                    )
                else:
                    sev = "error"
                    notes = "Dimmed secondary text token; normal-size text threshold 4.5:1."
            else:  # AV_COL_WEEK_DIM
                category = "dim_text_plus_graphic"
                usage = (
                    "Unselected HUB row index (01..06) and '//' separators (small text), "
                    "plus week/bar graphic fill in stale/over states"
                )
                if bg == "AV_COL_TRACK":
                    sev = "warn"
                    notes = (
                        "TRACK is a non-text bar/ruler surface; fails even the 3.0:1 non-text "
                        "graphic threshold."
                    )
                else:
                    sev = "error"
                    notes = (
                        "Actual normal-size small text usage exists (HUB unselected row index "
                        "and '//' separators in av_hub_screen.c / av_secondary.c); WCAG AA "
                        "normal text requires 4.5:1."
                    )
            add(
                fg,
                bg,
                category=category,
                usage=usage,
                threshold=4.5,
                threshold_kind="normal_text",
                severity_if_fail=sev,
                notes=notes,
                fix=(
                    f"Use AV_COL_ASH for text on {bg} (higher contrast) or brighten {fg}; "
                    "do not use this pairing for small normal text."
                ),
            )

    # Status colors against VOID / CARBON / CARD.
    for fg in ("AV_COL_SIGNAL", "AV_COL_CAUTION", "AV_COL_CRITICAL", "AV_COL_OVER", "AV_COL_SYNC"):
        for bg in ("AV_COL_VOID", "AV_COL_CARBON", "AV_COL_CARD"):
            add(
                fg,
                bg,
                category="status_text_or_graphic",
                usage="Status text (labels/chips/ETA/percent) and status graphics (arc, cap, ring, ticks)",
                threshold=4.5,
                threshold_kind="normal_text",
                severity_if_fail="error",
                notes="Status token is used for both text and non-text graphics; 4.5:1 text threshold applied.",
                fix=f"Darken/lighten {fg} or move the element to a darker surface; non-text minimum is 3.0:1.",
            )

    # Inverse black text on filled badges/pills.
    for bg in ("AV_COL_CAUTION", "AV_COL_CRITICAL", "AV_COL_OVER", "AV_COL_SIGNAL"):
        add(
            "AV_COL_VOID",
            bg,
            category="inverse_text_on_fill",
            usage="Black text on filled status badge / selected tab pill",
            threshold=4.5,
            threshold_kind="normal_text",
            severity_if_fail="error",
            notes="Filled badge/pill text; tested at 4.5:1 (also exceeds 3.0:1 large-text threshold).",
            fix=f"Increase fill brightness or keep black text only on fills with >=4.5:1 contrast.",
        )

    # Low-battery pill text.
    for bg in ("AV_COL_CARBON", "AV_COL_CARD"):
        add(
            "AV_COL_OVER",
            bg,
            category="low_battery_text",
            usage="Low-battery pill text (OVER) over dark surfaces",
            threshold=4.5,
            threshold_kind="normal_text",
            severity_if_fail="error",
            notes="Low-battery pill text pairing requested explicitly; actual pill gradient is checked in supplementary pairs.",
            fix="Use a brighter text color or darker pill gradient so contrast is >=4.5:1.",
        )

    if token_usage:
        for p in pairs:
            sites = token_usage.get(p["fg"], {}).get("sites_sample", [])
            if sites:
                p["fg_usage_sites"] = list(sites[:12])

    violations = [p for p in pairs if not p["passes_threshold"]]
    errors = [p for p in violations if p["severity"] == "error"]
    warns = [p for p in violations if p["severity"] == "warn"]
    text_pairs = [p for p in pairs if p["threshold_kind"] == "normal_text"]
    min_text_pair = min(text_pairs, key=lambda p: p["ratio"]) if text_pairs else None

    theme_tokens_expected = [
        "AV_COL_VOID",
        "AV_COL_CARBON",
        "AV_COL_BONE",
        "AV_COL_ASH",
        "AV_COL_TRACK",
        "AV_COL_SIGNAL",
        "AV_COL_CAUTION",
        "AV_COL_CRITICAL",
        "AV_COL_OVER",
        "AV_COL_SYNC",
        "AV_COL_DIM_BONE",
        "AV_COL_WEEK_DIM",
        "AV_COL_CARD",
    ]
    missing_tokens = [name for name in theme_tokens_expected if name not in colors]

    report = {
        "schema": "token-dial/ui-assets-contrast/v1",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "standard": "WCAG 2.1 relative luminance / contrast ratio",
        "thresholds": {
            "normal_text": 4.5,
            "large_text_or_non_text": 3.0,
            "notes": (
                "Normal-size text requires >=4.5:1; large text (>=24px regular or >=18.66px bold) "
                "and non-text UI graphics require >=3.0:1. The verifier applies 4.5:1 to all "
                "requested text/status token pairs and also records passes_non_text_3_0. "
                "ERROR exit status is triggered only by text pairs with severity_if_fail=error "
                "that fall below 4.5:1."
            ),
        },
        "formula": {
            "channel_linear": "c<=0.04045 ? c/12.92 : ((c+0.055)/1.055)^2.4 (c=channel/255)",
            "luminance": "L = 0.2126*R_lin + 0.7152*G_lin + 0.0722*B_lin",
            "contrast_ratio": "(L_lighter + 0.05) / (L_darker + 0.05)",
        },
        "theme_file": theme_file,
        "theme_colors": colors,
        "missing_theme_tokens": missing_tokens,
        "pairs": pairs,
        "violations": violations,
        "errors": errors,
        "warnings": warns,
        "missing_pairs": missing_pairs,
        "supplementary_pairs": supplementary or [],
        "token_usage": token_usage or {},
        "summary": {
            "pairs_total": len(pairs),
            "pairs_passing_threshold": sum(1 for p in pairs if p["passes_threshold"]),
            "pairs_low_error": len(errors),
            "pairs_low_warn": len(warns),
            "pairs_below_non_text_3_0": sum(
                1 for p in pairs if p.get("passes_non_text_3_0") is False
            ),
            "min_text_pair": (
                {
                    "id": min_text_pair["id"],
                    "ratio": min_text_pair["ratio_rounded"],
                    "severity": min_text_pair["severity"],
                }
                if min_text_pair
                else None
            ),
        },
    }
    return report


def check_contrast(
    runtime_dir: Path,
    source_files: list[Path],
    findings: Findings,
) -> dict[str, Any]:
    theme_path = runtime_dir / "av_theme.h"
    empty = {
        "schema": "token-dial/ui-assets-contrast/v1",
        "theme_file": runtime_display_path(theme_path, runtime_dir),
        "theme_colors": {},
        "pairs": [],
        "violations": [],
        "errors": [],
        "warnings": [],
        "summary": {"pairs_total": 0, "pairs_low_error": 0, "pairs_low_warn": 0},
    }
    if not theme_path.is_file():
        findings.warn(
            "theme_file_missing",
            "contrast",
            f"av_theme.h missing: {runtime_display_path(theme_path, runtime_dir)}",
            file=runtime_display_path(theme_path, runtime_dir),
        )
        return empty

    theme_text, _ = read_text_lenient(theme_path)
    colors = parse_theme_colors(theme_text)
    theme_lines: dict[str, int] = {}
    for line_no, line in enumerate(theme_text.splitlines(), 1):
        mm = re.search(r"#\s*define\s+(AV_COL_\w+)\b", line)
        if mm:
            theme_lines.setdefault(mm.group(1), line_no)
    required_tokens = [
        "AV_COL_VOID",
        "AV_COL_CARBON",
        "AV_COL_BONE",
        "AV_COL_ASH",
        "AV_COL_TRACK",
        "AV_COL_SIGNAL",
        "AV_COL_CAUTION",
        "AV_COL_CRITICAL",
        "AV_COL_OVER",
        "AV_COL_SYNC",
        "AV_COL_DIM_BONE",
        "AV_COL_WEEK_DIM",
        "AV_COL_CARD",
    ]
    for token in required_tokens:
        if token not in colors:
            findings.warn(
                "theme_token_missing",
                "contrast",
                f"Theme color token {token} missing from av_theme.h",
                file=runtime_display_path(theme_path, runtime_dir),
            )

    # Token usage sites across non-generated sources (for review notes).
    token_usage: dict[str, Any] = {}
    scan_tokens = required_tokens
    for token in scan_tokens:
        sites: list[str] = []
        count = 0
        for path in source_files:
            if path.name.startswith("av_font_data_") or path.name == "av_theme.h":
                continue
            try:
                text, _ = read_text_lenient(path)
            except OSError:
                continue
            for line_no, line in enumerate(text.splitlines(), 1):
                if re.search(r"\b" + re.escape(token) + r"\b", line):
                    count += 1
                    if len(sites) < 24:
                        sites.append(f"{runtime_display_path(path, runtime_dir)}:{line_no}")
        if count:
            token_usage[token] = {"count": count, "sites_sample": sites}

    # Supplementary: actual low-battery pill gradient in av_main_screen.c.
    supplementary: list[dict[str, Any]] = []
    main_path = runtime_dir / "av_main_screen.c"
    if main_path.is_file() and "AV_COL_OVER" in colors:
        main_text, _ = read_text_lenient(main_path)
        main_code = code_only(main_text)
        fb = extract_function_body(main_code, "draw_low_battery_bar")
        if fb:
            body, start = fb
            line_idx = LineIndex(main_text)
            for label, key in (("top", "top"), ("bottom", "bottom")):
                gm = re.search(
                    rf"\bColor\s+{key}\s*=\s*\{{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}}",
                    body,
                )
                if not gm:
                    continue
                rgb = [int(gm.group(1)), int(gm.group(2)), int(gm.group(3))]
                ratio = contrast_ratio(colors["AV_COL_OVER"]["rgb"], rgb)
                line_no = line_idx.line_of(start + gm.start())
                supplementary.append(
                    {
                        "id": f"AV_COL_OVER_on_low_battery_pill_{label}_gradient",
                        "fg": "AV_COL_OVER",
                        "bg_description": f"actual low-battery pill {label} gradient",
                        "bg_rgb": rgb,
                        "bg_hex": rgb_to_hex(rgb),
                        "ratio": round(ratio, 4),
                        "ratio_rounded": round(ratio, 2),
                        "threshold": 4.5,
                        "passes_threshold": ratio + 1e-9 >= 4.5,
                        "severity": "pass" if ratio + 1e-9 >= 4.5 else "warn",
                        "source": f"{runtime_display_path(main_path, runtime_dir)}:{line_no}",
                        "notes": (
                            "Source uses hardcoded pill gradient colors instead of av_theme tokens; "
                            "computed against actual v0.4 gradient endpoints."
                        ),
                    }
                )

    report = build_contrast_report(
        colors,
        runtime_display_path(theme_path, runtime_dir),
        token_usage=token_usage,
        supplementary=supplementary,
    )

    for item in report["missing_pairs"]:
        findings.warn(
            "contrast_pair_skipped",
            "contrast",
            f"Contrast pair skipped: {item['fg']} on {item['bg']} ({item['reason']})",
        )

    for pair in report["errors"]:
        sites = pair.get("fg_usage_sites", [])
        site_txt = f"; observed sites: {', '.join(sites[:8])}" if sites else ""
        findings.error(
            "contrast_text_below_4_5",
            "contrast",
            (
                f"{pair['fg']} on {pair['bg']}: {pair['ratio_rounded']:.2f}:1 "
                f"< 4.5:1 ({pair['category']}; {pair['usage']}){site_txt}"
            ),
            file=report["theme_file"],
            line=theme_lines.get(pair["fg"]),
            fg=pair["fg"],
            bg=pair["bg"],
            ratio=pair["ratio_rounded"],
            threshold=4.5,
            usage_sites=sites,
            notes=pair["notes"],
            fix=pair["fix"],
        )
    for pair in report["warnings"]:
        sites = pair.get("fg_usage_sites", [])
        site_txt = f"; observed sites: {', '.join(sites[:8])}" if sites else ""
        findings.warn(
            "contrast_pair_below_threshold",
            "contrast",
            (
                f"{pair['fg']} on {pair['bg']}: {pair['ratio_rounded']:.2f}:1 "
                f"below {pair['threshold']}:1 threshold ({pair['category']}; {pair['notes']}){site_txt}"
            ),
            file=report["theme_file"],
            line=theme_lines.get(pair["fg"]),
            fg=pair["fg"],
            bg=pair["bg"],
            ratio=pair["ratio_rounded"],
            threshold=pair["threshold"],
            usage_sites=sites,
            notes=pair["notes"],
            fix=pair["fix"],
        )
    for sp in supplementary:
        if not sp["passes_threshold"]:
            findings.warn(
                "contrast_supplementary_below_threshold",
                "contrast",
                (
                    f"{sp['fg']} on {sp['bg_description']} {sp['bg_hex']}: "
                    f"{sp['ratio_rounded']:.2f}:1 < 4.5:1 ({sp['source']})"
                ),
                file=sp["source"].split(":")[0],
                fg=sp["fg"],
                ratio=sp["ratio_rounded"],
                threshold=4.5,
                notes=sp["notes"],
            )
    return report


# ---------------------------------------------------------------------------
# 4a. Hardcoded Color literals
# ---------------------------------------------------------------------------
def check_hardcoded_colors(
    runtime_dir: Path,
    source_files: list[Path],
    findings: Findings,
) -> dict[str, Any]:
    literals: list[dict[str, Any]] = []
    cast_re = re.compile(r"\(\s*Color\s*\)\s*\{\s*([^{}]*?)\s*\}", re.S)
    decl_re = re.compile(r"\bColor\s+([A-Za-z_]\w*)\s*=\s*\{\s*([^{}]*?)\s*\}", re.S)

    for path in source_files:
        if path.name == "av_theme.h" or path.name.startswith("av_font_data_"):
            continue
        try:
            text, _ = read_text_lenient(path)
        except OSError:
            continue
        cleaned = code_only(text)
        line_idx = LineIndex(text)
        rel = runtime_display_path(path, runtime_dir)

        def add_literal(kind: str, pos: int, content: str, var_name: str | None = None) -> None:
            parts = [p.strip() for p in content.split(",")]
            if len(parts) < 3:
                return
            nums: list[int] = []
            for part in parts[:3]:
                val = eval_int_expr(part, {})
                if val is None:
                    return
                nums.append(val)
            alpha_raw = parts[3] if len(parts) > 3 else "255"
            alpha_val = eval_int_expr(alpha_raw, {})
            status = "review"
            note = "Hardcoded RGB literal; prefer av_theme.h token when applicable."
            rgb = tuple(nums[:3])
            if path.name == "av_power_view.c" and rgb == (0, 0, 0):
                status = "known_special"
                note = "DIM 35% black overlay (PW_DIM_OVERLAY_ALPHA) — explicit task exception."
            elif path.name == "app_game_runtime.c" and rgb == (0, 0, 0) and alpha_val is None:
                status = "review"
                note = "Screen-transfer black fade overlay with dynamic alpha (review; v0.5 transition)."
            elif path.name == "av_detail_screen.c" and rgb == (255, 255, 255) and alpha_val is not None and alpha_val <= 30:
                note = "1px top-edge white highlight at low alpha (review)."
            item: dict[str, Any] = {
                "file": rel,
                "line": line_idx.line_of(pos),
                "kind": kind,
                "var": var_name,
                "rgb": list(rgb),
                "hex": rgb_to_hex(rgb),
                "alpha": alpha_val if alpha_val is not None else alpha_raw,
                "alpha_raw": alpha_raw,
                "raw_literal": re.sub(r"\s+", " ", content.strip())[:120],
                "status": status,
                "note": note,
                "snippet": snippet_at(text, pos, 180),
            }
            literals.append(item)

        for m in cast_re.finditer(cleaned):
            add_literal("cast_literal", m.start(), m.group(1))
        for m in decl_re.finditer(cleaned):
            add_literal("color_declaration", m.start(), m.group(2), m.group(1))

    literals.sort(key=lambda x: (x["file"], x["line"], x["kind"]))
    review = [x for x in literals if x["status"] == "review"]
    specials = [x for x in literals if x["status"] == "known_special"]
    result = {
        "total_count": len(literals),
        "review_count": len(review),
        "known_special_count": len(specials),
        "literals": literals,
        "review": review,
        "known_special": specials,
        "excluded_sources": ["av_theme.h (token definitions)"],
        "note": (
            "Report-only list for review; hardcoded Color literals do not fail the audit. "
            "av_power_view.c black DIM overlay is an explicitly allowed special case."
        ),
    }
    if review:
        files = sorted({f"{x['file']}:{x['line']}" for x in review})
        findings.warn(
            "hardcoded_color_literals_review",
            "hardcoded_colors",
            (
                f"{len(review)} hardcoded Color literal(s) outside av_theme.h need review "
                f"(see report list): {', '.join(files[:8])}"
                + (" ..." if len(files) > 8 else "")
            ),
            file=", ".join(sorted({x["file"] for x in review})),
            count=len(review),
            fix="Prefer named av_theme.h tokens or document intentional gradient endpoints; not an error.",
        )
    return result


# ---------------------------------------------------------------------------
# 4b. 480 / safe-area / hint constants
# ---------------------------------------------------------------------------
def check_safe_area(
    runtime_dir: Path,
    source_files: list[Path],
    findings: Findings,
) -> dict[str, Any]:
    all_consts: dict[str, dict[str, Any]] = {}
    local_hint_y: list[dict[str, Any]] = []
    literal_480: list[dict[str, Any]] = []
    hint_func_names: list[str] = []

    for path in source_files:
        if path.name == "av_theme.h":
            # Still scan screen dimension constants from av_theme.h.
            pass
        if path.name.startswith("av_font_data_"):
            continue
        try:
            text, _ = read_text_lenient(path)
        except OSError:
            continue
        cleaned = code_only(text)
        line_idx = LineIndex(text)
        rel = runtime_display_path(path, runtime_dir)
        symbols, locations = extract_int_constants(text)
        for name, value in symbols.items():
            if name in all_consts:
                continue
            line_no = None
            if name in locations:
                _zero, pos = locations[name]
                line_no = line_idx.line_of(pos)
            all_consts[name] = {"value": value, "file": rel, "line": line_no}

        if not path.name.startswith("av_font_data_"):
            # Function-local numeric y assignments inside hint-drawing functions.
            for fm in re.finditer(r"\b(?:static\s+)?(?:void|int)\s+(\w*hint\w*)\s*\(", cleaned, re.I):
                fname = fm.group(1)
                fb = extract_function_body(cleaned, fname)
                if not fb:
                    continue
                body, start = fb
                hint_func_names.append(f"{rel}:{fname}")
                for ym in re.finditer(r"\b(?:int\s+)?(?:y|y_top|hint_y)\s*=(?!=)\s*(\d+)\s*;", body):
                    value = int(ym.group(1))
                    line_no = line_idx.line_of(start + ym.start())
                    item = {
                        "file": rel,
                        "function": fname,
                        "line": line_no,
                        "value": value,
                        "le_444": value <= HINT_STRICT_Y,
                        "le_448": value <= HINT_FALLBACK_Y,
                        "snippet": snippet_at(text, start + ym.start(), 140),
                    }
                    local_hint_y.append(item)
                    if value > HINT_FALLBACK_Y:
                        findings.warn(
                            "hint_local_y_safe_area_exceeded",
                            "safe_area",
                            (
                                f"{rel}:{line_no}: hint function {fname} local y={value} exceeds "
                                f"444/448 limit (ink risks crossing y=460)"
                            ),
                            file=rel,
                            line=line_no,
                            value=value,
                            fix="Use y_top 442-447 so bottom hint ink stays within y<=460.",
                        )
            for m48 in re.finditer(r"\b480\b", cleaned):
                literal_480.append({"file": rel, "line": line_idx.line_of(m48.start()), "snippet": snippet_at(text, m48.start(), 100)})

    def pick(name: str) -> dict[str, Any] | None:
        entry = all_consts.get(name)
        if not entry:
            return None
        return {"name": name, **entry}

    # Bottom hint constants.
    hint_names = sorted(
        name
        for name in all_consts
        if re.search(r"(?:^|_)HINT(?:_[A-Z0-9]+)*_Y$", name)
    )
    hint_constants: list[dict[str, Any]] = []
    for name in hint_names:
        entry = all_consts[name]
        value = int(entry["value"])
        le444 = value <= HINT_STRICT_Y
        le448 = value <= HINT_FALLBACK_Y
        status = "ok" if le444 else ("note_gt444_le448" if le448 else "warn_gt448")
        item = {
            "name": name,
            "file": entry["file"],
            "line": entry["line"],
            "value": value,
            "le_444": le444,
            "le_448": le448,
            "in_target_442_447": HINT_TARGET_RANGE[0] <= value <= HINT_TARGET_RANGE[1],
            "status": status,
            "note": "",
        }
        if value > HINT_FALLBACK_Y:
            item["note"] = (
                "Exceeds 444/448 limit; bottom hint ink likely crosses y=460 safe zone. "
                "Move y_top to 442-447 (e.g. 444)."
            )
            findings.warn(
                "hint_y_safe_area_exceeded",
                "safe_area",
                (
                    f"{entry['file']}:{entry['line']}: {name}={value} exceeds 444/448 limit "
                    f"(le_444=False, le_448=False); target y_top 442-447 and ink <=458/460"
                ),
                file=entry["file"],
                line=entry["line"],
                constant=name,
                value=value,
                fix=f"Change {name} from {value} to 442-447 (e.g. 444) and re-check ink bottom <=458/460.",
            )
        elif not le444:
            item["note"] = (
                "Passes <=448 fallback but exceeds strict <=444; within v0.5 approximate 442-447 "
                "target, verify ink bottom <=458/460."
            )
            findings.info(
                "hint_y_gt444_le448",
                "safe_area",
                (
                    f"{entry['file']}:{entry['line']}: {name}={value} (<=448 but >444; "
                    "within 442-447 target band)"
                ),
                file=entry["file"],
                line=entry["line"],
                constant=name,
                value=value,
            )
        else:
            item["note"] = "Meets <=444 strict and <=448 limits."
        hint_constants.append(item)

    expected_hints = {
        "MS_HINT_Y": "av_main_screen.c",
        "DT_HINT_Y": "av_detail_screen.c",
        "HS_HINT_Y": "av_hub_screen.c",
        "HINT_Y": "av_secondary.c",
    }
    missing_hint_constants = []
    for name, fname in expected_hints.items():
        if name not in all_consts:
            missing_hint_constants.append(
                {"constant": name, "expected_file": f"components/app_game_runtime/{fname}", "reason": "constant not found"}
            )

    # Screen dimensions / curated safety constants.
    screen_consts = {}
    for name in ("AV_SCREEN_W", "AV_SCREEN_H"):
        entry = pick(name)
        screen_consts[name] = entry
        if entry and entry["value"] != 480:
            findings.warn(
                "screen_dimension_not_480",
                "safe_area",
                f"{entry['file']}:{entry['line']}: {name}={entry['value']} (expected 480)",
                file=entry["file"],
                line=entry["line"],
                value=entry["value"],
            )

    safety_checks = [
        ("MS_SAFE_SIDE", "min", 24, "left/right safe margin"),
        ("DT_SAFE_X0", "min", 24, "detail left safe x"),
        ("DT_SAFE_X1", "max", 456, "detail right safe x"),
        ("DT_TOPBAR_Y", "min", 20, "detail top bar y"),
        ("HS_TOPBAR_X", "min", 24, "hub top bar left x"),
        ("HS_TOPBAR_RIGHT", "max", 456, "hub top bar right x"),
        ("HS_TOPBAR_Y", "min", 20, "hub top bar y"),
        ("HS_MARGIN", "min", 24, "hub card left x"),
        ("HS_CARD_RIGHT", "max", 456, "hub card right x"),
        ("HS_HUB_SUMMARY_RIGHT", "max", 456, "hub summary right x"),
        ("HS_SUB_RIGHT", "max", 456, "subpage value right x"),
        ("HS_SUB_REGION_BOTTOM", "max", 460, "subpage region bottom y"),
        ("HS_HINT_MAX_W", "max", 432, "hint max width (480-2*24)"),
        ("MS_TOPBAR_Y", "min", 20, "main top bar y"),
        ("TOPBAR_X", "min", 24, "secondary top bar left x"),
        ("TOPBAR_RIGHT", "max", 456, "secondary top bar right x"),
        ("TOPBAR_Y", "min", 20, "secondary top bar y"),
        ("PULSE_MARGIN", "min", 24, "legacy pulse left margin"),
        ("HUB_MARGIN", "min", 24, "legacy hub left margin"),
        ("AB_TOPBAR_X", "min", 24, "about top bar left x"),
        ("AB_TOPBAR_RIGHT", "max", 456, "about top bar right x"),
        ("AB_TOPBAR_Y", "min", 20, "about top bar y"),
        ("AB_MARGIN", "min", 24, "about card left x"),
        ("AB_CARD_RIGHT", "max", 456, "about card right x"),
        ("AB_TEXT_X", "min", 24, "about inner text left x"),
        ("AB_TEXT_RIGHT", "max", 456, "about inner text right x"),
    ]
    safety_constants: list[dict[str, Any]] = []
    for name, bound_kind, bound, desc in safety_checks:
        entry = pick(name)
        if not entry:
            safety_constants.append(
                {"name": name, "found": False, "bound_kind": bound_kind, "bound": bound, "description": desc}
            )
            continue
        value = int(entry["value"])
        ok = value >= bound if bound_kind == "min" else value <= bound
        item = {
            "name": name,
            "found": True,
            "file": entry["file"],
            "line": entry["line"],
            "value": value,
            "bound_kind": bound_kind,
            "bound": bound,
            "ok": ok,
            "description": desc,
        }
        safety_constants.append(item)
        if not ok:
            findings.warn(
                "safe_area_constant_violation",
                "safe_area",
                (
                    f"{entry['file']}:{entry['line']}: {name}={value} violates "
                    f"{bound_kind} {bound} ({desc})"
                ),
                file=entry["file"],
                line=entry["line"],
                constant=name,
                value=value,
                fix=f"Keep {name} {'>=' if bound_kind == 'min' else '<='} {bound} per [24,456]x[20,460] safe zone.",
            )

    low_batt: dict[str, Any] | None = None
    y0 = all_consts.get("MS_LOW_BATT_Y", {}).get("value")
    hh = all_consts.get("MS_LOW_BATT_H", {}).get("value")
    if y0 is not None and hh is not None:
        bottom = int(y0) + int(hh)
        low_batt = {
            "y": int(y0),
            "height": int(hh),
            "bottom": bottom,
            "within_y_max_460": bottom <= 460,
        }
        if bottom > 460:
            findings.warn(
                "low_battery_bar_safe_area",
                "safe_area",
                f"MS_LOW_BATT_Y + MS_LOW_BATT_H = {bottom} exceeds y=460 safe zone",
                value=bottom,
                fix="Raise low-battery pill so bottom <=460.",
            )

    result = {
        "safe_zone": SCREEN_SAFE,
        "screen_constants": screen_consts,
        "hint_constants": hint_constants,
        "expected_hint_constants": expected_hints,
        "missing_hint_constants": missing_hint_constants,
        "local_hint_y_assignments": local_hint_y,
        "hint_functions": hint_func_names,
        "safety_constants": safety_constants,
        "low_battery_bar": low_batt,
        "literal_480_count": len(literal_480),
        "literal_480_sites": literal_480[:40],
        "note": (
            "Checks bottom-hint y_top constants against <=444 (strict) and <=448 (fallback) "
            "with v0.5 target band 442-447 and ink <=458/460."
        ),
    }
    return result


# ---------------------------------------------------------------------------
# 4c. av_ui_state settings row / enum consistency
# ---------------------------------------------------------------------------
def _parse_enum_body(code: str, typedef_name: str) -> list[tuple[str, int | None]]:
    m = re.search(
        r"typedef\s+enum\s*\{([^{}]*)\}\s*" + re.escape(typedef_name) + r"\s*;",
        code,
        re.S,
    )
    if not m:
        return []
    out: list[tuple[str, int | None]] = []
    next_val = 0
    for part in _split_commas_top(m.group(1)):
        part = part.strip()
        if not part:
            continue
        mm = re.match(r"([A-Za-z_]\w*)\s*(?:=\s*(.+))?$", part, re.S)
        if not mm:
            continue
        name = mm.group(1)
        expr = mm.group(2).strip() if mm.group(2) is not None else None
        if expr is None:
            out.append((name, next_val))
            next_val += 1
        else:
            val = eval_int_expr(expr, {})
            if val is None:
                out.append((name, None))
            else:
                out.append((name, val))
                next_val = val + 1
    return out


def _page_rows_from_body(body: str) -> dict[str, list[int]]:
    matches = list(re.finditer(r"\bcase\s+(AV_SUB_[A-Z0-9_]+)\s*:", body))
    result: dict[str, list[int]] = {}
    for idx, m in enumerate(matches):
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(body)
        seg = body[m.end() : end]
        rows = [int(x) for x in re.findall(r"\bcase\s+(\d+)\s*:", seg)]
        result.setdefault(m.group(1), [])
        for row in rows:
            if row not in result[m.group(1)]:
                result[m.group(1)].append(row)
    for key in result:
        result[key].sort()
    return result


def check_settings_consistency(
    runtime_dir: Path,
    findings: Findings,
) -> dict[str, Any]:
    header_path = runtime_dir / "av_ui_state.h"
    source_path = runtime_dir / "av_ui_state.c"
    result: dict[str, Any] = {
        "header": runtime_display_path(header_path, runtime_dir),
        "source": runtime_display_path(source_path, runtime_dir),
        "header_present": header_path.is_file(),
        "source_present": source_path.is_file(),
        "pages": [],
        "counts": {},
        "expected_counts": dict(SUBPAGE_EXPECTED_COUNTS),
        "text_rows": {},
        "adjust_rows": {},
        "title_array_counts": {},
        "checks": [],
        "warnings": [],
    }
    if not header_path.is_file() or not source_path.is_file():
        missing = [p.name for p in (header_path, source_path) if not p.is_file()]
        msg = f"Settings consistency skipped; missing file(s): {', '.join(missing)}"
        result["checks"].append({"check": "files_present", "ok": False, "message": msg})
        result["warnings"].append(msg)
        findings.info(
            "settings_consistency_skipped",
            "settings_consistency",
            msg,
            file="components/app_game_runtime/av_ui_state.c",
        )
        return result

    header_text, _ = read_text_lenient(header_path)
    source_text, _ = read_text_lenient(source_path)
    header_code = code_only(header_text)
    source_code = code_only(source_text)

    sub_enum = _parse_enum_body(header_code, "av_ui_subpage_t")
    pages = [(n, v) for n, v in sub_enum if n != "AV_SUB_COUNT"]
    count_entry = next((v for n, v in sub_enum if n == "AV_SUB_COUNT"), None)
    result["pages"] = [{"name": n, "value": v} for n, v in pages]

    def add_check(name: str, ok: bool, message: str) -> None:
        result["checks"].append({"check": name, "ok": ok, "message": message})
        if not ok:
            result["warnings"].append(message)
            findings.warn(
                "settings_consistency_mismatch",
                "settings_consistency",
                message,
                file=runtime_display_path(source_path, runtime_dir),
                fix="Keep av_ui_subpage_t, av_ui_setting_count, av_ui_setting_text and av_ui_setting_adjust rows consistent.",
            )

    add_check(
        "subpage enum present",
        bool(pages) and count_entry is not None,
        f"av_ui_subpage_t pages={len(pages)}, AV_SUB_COUNT={count_entry}",
    )
    if pages and count_entry is not None:
        expected_values = list(range(len(pages) + 1))
        actual_values = [v for _n, v in sub_enum]
        add_check(
            "subpage enum contiguous 0..AV_SUB_COUNT",
            actual_values == expected_values and count_entry == len(pages),
            f"enum values {actual_values} expected contiguous 0..{len(pages)}",
        )
    missing_pages = [name for name in SUBPAGE_EXPECTED_COUNTS if name not in [n for n, _ in pages]]
    add_check("expected six subpage enum values", not missing_pages, f"missing enum values: {missing_pages}")

    # Screen enum / v0.5 ABOUT contract.
    screen_enum = _parse_enum_body(header_code, "av_ui_screen_t")
    screen_names = [n for n, _ in screen_enum]
    result["screen_enum"] = [{"name": n, "value": v} for n, v in screen_enum]
    if "AV_UI_ABOUT" not in screen_names:
        add_check("AV_UI_ABOUT screen enum", False, "av_ui_screen_t is missing AV_UI_ABOUT (v0.5 contract)")
    else:
        add_check("AV_UI_ABOUT screen enum", True, "av_ui_screen_t defines AV_UI_ABOUT")

    # av_ui_setting_count
    counts: dict[str, int] = {}
    count_body = extract_function_body(source_code, "av_ui_setting_count")
    if count_body:
        for m in re.finditer(r"case\s+(AV_SUB_[A-Z0-9_]+)\s*:\s*return\s+(\d+)\s*;", count_body[0]):
            counts[m.group(1)] = int(m.group(2))
    result["counts"] = counts
    for name, expected in SUBPAGE_EXPECTED_COUNTS.items():
        actual = counts.get(name)
        if actual is None:
            add_check(f"count {name}", False, f"av_ui_setting_count missing case {name}")
        elif actual != expected:
            add_check(
                f"count {name}",
                False,
                f"av_ui_setting_count({name})={actual}, expected {expected}",
            )
    if counts:
        add_check(
            "setting count cases",
            set(counts.keys()) == set(SUBPAGE_EXPECTED_COUNTS.keys()),
            f"av_ui_setting_count cases {sorted(counts.keys())} expected {sorted(SUBPAGE_EXPECTED_COUNTS.keys())}",
        )

    # av_ui_setting_text rows
    text_body = extract_function_body(source_code, "av_ui_setting_text")
    text_rows = _page_rows_from_body(text_body[0]) if text_body else {}
    text_rows.pop("AV_SUB_COUNT", None)
    result["text_rows"] = text_rows
    for name, expected in SUBPAGE_EXPECTED_COUNTS.items():
        actual = text_rows.get(name, [])
        if actual != list(range(expected)):
            add_check(
                f"text rows {name}",
                False,
                f"av_ui_setting_text({name}) rows {actual}, expected {list(range(expected))}",
            )

    # av_ui_setting_adjust rows
    adjust_body = extract_function_body(source_code, "av_ui_setting_adjust")
    adjust_rows = _page_rows_from_body(adjust_body[0]) if adjust_body else {}
    adjust_rows.pop("AV_SUB_COUNT", None)
    result["adjust_rows"] = adjust_rows
    for name, expected in SUBPAGE_EXPECTED_COUNTS.items():
        actual = adjust_rows.get(name, [])
        if name == "AV_SUB_PAIR":
            # Both pair rows are read-only; empty adjust cases are expected.
            if actual and actual != list(range(expected)):
                add_check(
                    f"adjust rows {name}",
                    False,
                    f"av_ui_setting_adjust({name}) rows {actual}, expected [] (read-only)",
                )
            continue
        if actual != list(range(expected)):
            add_check(
                f"adjust rows {name}",
                False,
                f"av_ui_setting_adjust({name}) rows {actual}, expected {list(range(expected))}",
            )

    # av_ui_subpage_title arrays lengths.
    title_body = extract_function_body(source_code, "av_ui_subpage_title")
    if title_body:
        tb = title_body[0]
        for lang in ("en", "zh"):
            am = re.search(
                r"titles_" + lang + r"\s*\[[^\]]*\]\s*=\s*\{(.*?)\}\s*;",
                source_text,
                re.S,
            )
            count_strings = 0
            if am:
                count_strings = len(re.findall(r'"(?:[^"\\]|\\.)*"', am.group(1)))
            result["title_array_counts"][f"titles_{lang}"] = count_strings
            if count_strings != len(SUBPAGE_EXPECTED_COUNTS):
                add_check(
                    f"title array titles_{lang}",
                    False,
                    f"titles_{lang} has {count_strings} entries, expected {len(SUBPAGE_EXPECTED_COUNTS)}",
                )
    result["ok"] = not result["warnings"]
    return result


# ---------------------------------------------------------------------------
# Audit orchestration
# ---------------------------------------------------------------------------
def run_audit(
    root: Path | None = None,
    runtime_dir: Path | None = None,
    out_dir: Path | None = None,
    write_outputs: bool = True,
    root_was_explicit: bool = False,
) -> tuple[dict[str, Any], dict[str, Any], int]:
    root_path = (root or REPO_ROOT).resolve()
    if runtime_dir is not None:
        runtime_path = runtime_dir.resolve()
    else:
        found = find_runtime_dir(root_path)
        if found is None:
            raise FileNotFoundError(
                f"Could not locate components/app_game_runtime under root {root_path} "
                f"(or sibling agent_vane_ws/projects/token_dial)."
            )
        runtime_path = found

    if not runtime_path.is_dir():
        raise FileNotFoundError(f"Runtime directory does not exist: {runtime_path}")

    findings = Findings()

    # Inventory -------------------------------------------------------------
    all_paths = sorted(
        [p for p in runtime_path.iterdir() if p.is_file() and p.suffix in (".c", ".h")],
        key=lambda p: p.name,
    )
    source_files = all_paths
    file_records = []
    for path in source_files:
        file_records.append(
            {
                "name": path.name,
                "path": runtime_display_path(path, runtime_path),
                "bytes": path.stat().st_size,
                "generated": path.name.startswith("av_font_data_"),
            }
        )

    missing_files: list[dict[str, Any]] = []
    explicit_status: list[dict[str, Any]] = []
    expected_explicit = ["av_ui_state.c", "av_about_view.c"]
    for name in expected_explicit:
        p = runtime_path / name
        present = p.is_file()
        explicit_status.append(
            {
                "file": name,
                "path": f"components/app_game_runtime/{name}",
                "present": present,
                "skipped": not present,
            }
        )
        if not present:
            missing_files.append(
                {
                    "file": name,
                    "path": f"components/app_game_runtime/{name}",
                    "skipped": True,
                    "reason": (
                        "optional v0.5 ABOUT view not yet present (parallel A7); skipped per spec"
                        if name == "av_about_view.c"
                        else "required source missing; skipped"
                    ),
                }
            )
            findings.info(
                "missing_optional_file",
                "inventory",
                f"{name} not present at scan time; skipped and recorded",
                file=f"components/app_game_runtime/{name}",
            )
    for name in ("av_theme.h", "av_ui_cjk_strings.txt", "av_font_data_cjk.c", "av_power_view.c", "av_main_screen.c", "av_detail_screen.c", "av_hub_screen.c"):
        p = runtime_path / name
        if not p.is_file():
            missing_files.append(
                {
                    "file": name,
                    "path": f"components/app_game_runtime/{name}",
                    "skipped": True,
                    "reason": "expected asset/screen file missing",
                }
            )
            findings.warn(
                "expected_file_missing",
                "inventory",
                f"Expected file missing: components/app_game_runtime/{name}",
                file=f"components/app_game_runtime/{name}",
            )

    for path in source_files:
        if path.name.startswith("av_font_data_"):
            continue
        try:
            _txt, ok = read_text_lenient(path)
        except OSError:
            ok = False
        if not ok:
            # Warning already added by whitelist scan; avoid duplicate.
            pass

    # Checks ---------------------------------------------------------------
    strings_path = runtime_path / "av_ui_cjk_strings.txt"
    whitelist_check = check_cjk_whitelist(runtime_path, source_files, strings_path, findings)
    font_check = check_font_coverage(runtime_path, strings_path, findings)
    contrast_report = check_contrast(runtime_path, source_files, findings)
    colors_check = check_hardcoded_colors(runtime_path, source_files, findings)
    safe_area_check = check_safe_area(runtime_path, source_files, findings)
    settings_check = check_settings_consistency(runtime_path, findings)

    # Fix suggestion summary derived from findings.
    fix_suggestions: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for collection in (findings.errors, findings.warnings):
        for item in collection:
            fix = item.get("fix")
            if not fix:
                continue
            key = f"{item['code']}|{item.get('file')}|{item.get('line')}|{fix}"
            if key in seen_keys:
                continue
            seen_keys.add(key)
            fix_suggestions.append(
                {
                    "severity": item["severity"],
                    "code": item["code"],
                    "file": item.get("file"),
                    "line": item.get("line"),
                    "fix": fix,
                }
            )

    exit_code = 1 if findings.errors else 0
    status = "fail" if findings.errors else ("pass_with_warnings" if findings.warnings else "pass")

    report: dict[str, Any] = {
        "schema": "token-dial/ui-assets-report/v1",
        "tool": {
            "name": TOOL_NAME,
            "version": TOOL_VERSION,
            "script": str(Path(__file__).resolve()),
            "python": sys.version.split()[0],
            "stdout_encoding": getattr(sys.stdout, "encoding", None),
        },
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "paths": {
            "root": str(root_path),
            "root_explicit": root_was_explicit,
            "runtime_dir": str(runtime_path),
            "runtime_display": "components/app_game_runtime",
            "out_dir": str((out_dir or DEFAULT_OUT_DIR).resolve()),
        },
        "exit_code_policy": {
            "exit_0": "no ERROR findings (WARN and INFO do not change the exit code)",
            "exit_1": "one or more ERROR findings",
            "error_scope": [
                "cjk_whitelist_violation (non-ASCII character outside av_ui_cjk_strings.txt + fixed symbols)",
                "font_coverage_missing / font_data_missing (AV_FACE_CJK glyph coverage gap)",
                "contrast_text_below_4_5 (text contrast pair below 4.5:1)",
            ],
            "non_fatal": [
                "AV_FACE_CJK font-size heuristic findings (WARN)",
                "contrast pairs classified as decorative/non-text surface or warn-only (WARN)",
                "hardcoded Color literal review list (WARN/INFO, never ERROR)",
                "safe-area / hint constant issues (WARN/INFO)",
                "settings consistency mismatches (WARN)",
                "missing optional files such as av_about_view.c (INFO)",
            ],
        },
        "self_test": {
            "command": "python tools/verify_ui_assets.py --self-test",
            "checks": [
                "literal/escape decoding (\\x UTF-8, \\u/\\U, adjacency, comments skipped)",
                "good strings pass vs out-of-table CJK fails",
                "bad font missing glyph/size detection",
                "contrast formula (black/white 21:1, gray/black, known palette ratios)",
                "CJK size warn-only behavior, hint safe-area warn, settings mismatch detection",
            ],
        },
        "inventory": {
            "runtime_dir": str(runtime_path),
            "files_scanned": file_records,
            "file_count": len(file_records),
            "missing_files": missing_files,
            "explicit_scan_files": expected_explicit,
            "explicit_scan_status": explicit_status,
        },
        "checks": {
            "cjk_whitelist": whitelist_check,
            "font_coverage": font_check,
            "contrast": {
                "summary": contrast_report.get("summary", {}),
                "errors": contrast_report.get("errors", []),
                "warnings": contrast_report.get("warnings", []),
                "violations": contrast_report.get("violations", []),
                "supplementary_pairs": contrast_report.get("supplementary_pairs", []),
                "theme_colors": contrast_report.get("theme_colors", {}),
                "contrast_json": "contrast.json",
            },
            "hardcoded_colors": colors_check,
            "safe_area": safe_area_check,
            "settings_consistency": settings_check,
        },
        "errors": findings.errors,
        "warnings": findings.warnings,
        "infos": findings.infos,
        "fix_suggestions": fix_suggestions,
        "summary": {
            "status": status,
            "exit_code": exit_code,
            "errors": len(findings.errors),
            "warnings": len(findings.warnings),
            "infos": len(findings.infos),
            "error_categories": _count_by_category(findings.errors),
            "warning_categories": _count_by_category(findings.warnings),
            "whitelist_violations": whitelist_check.get("violation_count", 0),
            "font_missing": font_check.get("missing_count", 0),
            "contrast_error_pairs": len(contrast_report.get("errors", [])),
            "contrast_warn_pairs": len(contrast_report.get("warnings", [])),
            "cjk_size_warnings": whitelist_check.get("cjk_size", {}).get("warning_count", 0),
            "hardcoded_color_review_count": colors_check.get("review_count", 0),
            "hint_warn_count": sum(
                1 for h in safe_area_check.get("hint_constants", []) if h.get("status") == "warn_gt448"
            ),
            "settings_consistency_ok": settings_check.get("ok"),
        },
    }

    if write_outputs:
        target_dir = (out_dir or DEFAULT_OUT_DIR).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)
        report_json_path = target_dir / "report.json"
        contrast_json_path = target_dir / "contrast.json"
        report_md_path = target_dir / "report.md"
        report["artifacts"] = {
            "report_json": str(report_json_path),
            "report_md": str(report_md_path),
            "contrast_json": str(contrast_json_path),
        }
        contrast_report["generated_at"] = report["generated_at"]
        report_json_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        contrast_json_path.write_text(
            json.dumps(contrast_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        report_md_path.write_text(
            render_report_markdown(report, contrast_report), encoding="utf-8", newline="\n"
        )
    return report, contrast_report, exit_code


def _count_by_category(items: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for item in items:
        cat = item.get("category", "unknown")
        out[cat] = out.get(cat, 0) + 1
    return dict(sorted(out.items()))


# ---------------------------------------------------------------------------
# Markdown report
# ---------------------------------------------------------------------------
def _md_escape(text: Any) -> str:
    s = str(text)
    s = s.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")
    return s


def _fmt_ratio(value: Any) -> str:
    try:
        return f"{float(value):.2f}:1"
    except Exception:
        return str(value)


def _pair_ratio(p: dict[str, Any]) -> str:
    return _fmt_ratio(p.get("ratio_rounded", p.get("ratio")))


def _fmt_file_line(item: dict[str, Any]) -> str:
    f = item.get("file") or "-"
    l = item.get("line")
    return f"{f}:{l}" if l is not None else f


def render_report_markdown(report: dict[str, Any], contrast: dict[str, Any]) -> str:
    L: list[str] = []
    s = report["summary"]
    paths = report["paths"]
    L.append("# Token Dial · UI Assets & Accessibility Audit (A10 · v0.5)")
    L.append("")
    L.append(f"- 生成时间：`{report['generated_at']}`")
    L.append(f"- 工具：`tools/verify_ui_assets.py` v{report['tool']['version']}（Python 标准库；无 Pillow 依赖）")
    L.append(f"- Root：`{paths['root']}`")
    L.append(f"- Runtime dir：`{paths['runtime_dir']}`")
    L.append(f"- 结论：**{s['status'].upper()}** · exit code = `{s['exit_code']}`")
    L.append(f"- 统计：ERROR **{s['errors']}** · WARN **{s['warnings']}** · INFO **{s['infos']}**")
    L.append("- 产物：`report.json`、`report.md`、`contrast.json`（均在本目录）")
    L.append("")
    L.append("## 用法、退出码与自检")
    L.append("")
    L.append("```powershell")
    L.append("python D:\\Mosaico\\token_dial\\tools\\verify_ui_assets.py")
    L.append("python D:\\Mosaico\\token_dial\\tools\\verify_ui_assets.py --self-test")
    L.append("python D:\\Mosaico\\token_dial\\tools\\verify_ui_assets.py --root D:\\Mosaico\\agent_vane_ws --json")
    L.append("python -m py_compile D:\\Mosaico\\token_dial\\tools\\verify_ui_assets.py")
    L.append("```")
    L.append("")
    L.append("- `--root` 默认指向脚本所在 repo（`D:\\Mosaico\\token_dial`），会自动解析 sibling `agent_vane_ws/projects/token_dial/components/app_game_runtime`；也可显式传 repo/workspace 根。`--out` 可改输出目录，`--json` 把报告 JSON 打到 stdout。")
    L.append("- **退出码**：`0` = 无 ERROR（WARN/INFO 不影响）；`1` = 存在 ERROR；`2` = 命令行用法错误。")
    L.append("- **ERROR 范围**（契约项）：① CJK/非 ASCII 白名单表外字符；② AV_FACE_CJK 字库缺字（表外/缺失/空字形/缺字号）；③ 正文/辅助/状态文本对对比度 < 4.5:1。")
    L.append("- **非致命（WARN/INFO）**：`AV_FACE_CJK` 字号启发式（误报按 WARN）、非文本/装饰/禁用态低对比、硬编码 Color 清单（仅供审阅，永不判错）、安全区/hint 常量、设置行数一致性、缺失可选文件（如 `av_about_view.c`）。")
    L.append("- `--self-test` 用临时目录/内置坏样本验证：转义解码（`\\x` UTF-8、`\\u`/`\\U`、相邻字面量拼接、注释忽略）、合规字符串通过、表外 CJK 失败、坏字库缺失检测、对比度公式（黑/白 21:1、灰/黑及已知 token 比值）、字号/安全区/设置一致性启发式；不触碰固件/设备/共享 build。")
    L.append("")
    L.append("## 0. 扫描清单与缺失文件")
    L.append("")
    L.append(f"- 扫描 `components/app_game_runtime/*.c` + `*.h` 共 **{report['inventory']['file_count']}** 个文件（含生成字库表）。")
    L.append("")
    L.append("| 文件 | 字节 | 生成文件 |")
    L.append("| --- | ---: | --- |")
    for f in report["inventory"]["files_scanned"]:
        L.append(f"| `{_md_escape(f['path'])}` | {f['bytes']} | {'yes' if f['generated'] else 'no'} |")
    L.append("")
    exp_status = report["inventory"].get("explicit_scan_status", [])
    if exp_status:
        L.append(
            "显式检查文件："
            + "；".join(
                f"`{e['file']}`={'present/scanned' if e['present'] else 'MISSING/skipped'}" for e in exp_status
            )
            + "。"
        )
        L.append("")
    L.append("缺失/跳过文件（已记录，不阻断）：")
    if report["inventory"]["missing_files"]:
        L.append("")
        L.append("| 文件 | 说明 |")
        L.append("| --- | --- |")
        for m in report["inventory"]["missing_files"]:
            L.append(f"| `{_md_escape(m['path'])}` | {_md_escape(m['reason'])} |")
    else:
        L.append("- 无。")
    L.append("")

    wl = report["checks"]["cjk_whitelist"]
    L.append("## 1. CJK / 非 ASCII 白名单与 AV_FACE_CJK 字号")
    L.append("")
    L.append(
        f"- 白名单来源 `{wl.get('strings_file')}`：非 ASCII 唯一字符 **{wl.get('whitelist_non_ascii_count', 0)}** 个；"
        f"固定符号 `{wl.get('fixed_symbols')}`（{', '.join(wl.get('fixed_symbol_codepoints', []))}）；"
        f"白名单有效合计 {wl.get('whitelist_effective_count', 0)}。"
    )
    L.append(
        f"- 扫描字面量 **{wl.get('literals_scanned', 0)}** 个（其中含非 ASCII 的字面量 {wl.get('non_ascii_literals', 0)} 个）；"
        f"源码实际使用非 ASCII 唯一字符 {wl.get('used_non_ascii_unique_count', 0)} 个。"
    )
    L.append(f"- 表外字符违规：**{wl.get('violation_count', 0)}**")
    if wl.get("violations"):
        L.append("")
        L.append("| 文件:行 | 字符 | 码点 | Unicode 名 | 字面量预览 |")
        L.append("| --- | --- | --- | --- | --- |")
        for v in wl["violations"]:
            L.append(
                f"| `{_md_escape(v['file'])}:{v['line']}` | `{_md_escape(ascii(v['char']))}` | "
                f"`{v['codepoint']}` | {_md_escape(v.get('name', ''))} | `{_md_escape(v.get('literal_preview', ''))}` |"
            )
    else:
        L.append("- 未发现表外非 ASCII 字符。")
    L.append("")
    cjk_size = wl.get("cjk_size", {})
    L.append("### AV_FACE_CJK 字号检查（启发式，违规仅 WARN）")
    L.append("")
    L.append(
        f"- 允许烘焙字号：`{wl.get('allowed_sizes')}`；检测到调用点 **{cjk_size.get('callsites', 0)}** 个，"
        f"数字字面量已校验 {cjk_size.get('resolved_literal', 0)} 个，变量/符号解析 {cjk_size.get('resolved_symbol_or_var', 0)} 个，"
        f"无法静态解析 {cjk_size.get('unresolved_count', 0)} 个（已列入 `report.json`，不计 WARN）。"
    )
    L.append(f"- 字号警告：**{cjk_size.get('warning_count', 0)}**")
    if cjk_size.get("warnings"):
        L.append("")
        L.append("| 文件:行 | 调用 | 字号 | 说明 |")
        L.append("| --- | --- | --- | --- |")
        for w in cjk_size["warnings"]:
            L.append(
                f"| `{_md_escape(w.get('file', ''))}:{w.get('line', '')}` | `{_md_escape(w.get('function', ''))}` | "
                f"`{_md_escape(w.get('value', w.get('bad_values', '')))}` | {_md_escape(w.get('message', ''))} |"
            )
    else:
        L.append("- 未发现字号违规或数组 ladder 违约（未解析调用见 JSON `cjk_size.unresolved_calls`）。")
    if cjk_size.get("array_checks"):
        L.append("")
        L.append("CJK 字号 ladder 数组：" + "；".join(
            f"`{a['file']}:{a['line']}` {a['name']}={a['values']} -> {'OK' if a['ok'] else 'BAD ' + str(a['bad_values'])}"
            for a in cjk_size["array_checks"]
        ))
    L.append("")

    fc = report["checks"]["font_coverage"]
    L.append("## 2. AV_FACE_CJK 字库覆盖")
    L.append("")
    if "required" in fc:
        req = fc["required"]
        ci = fc.get("codepoint_index", {})
        L.append(
            f"- 字库文件 `{fc.get('font_file')}`；来源 `{fc.get('strings_file')}`；"
            f"必需字符 = ASCII **{req['ascii']}** + 固定符号 **{req['fixed_symbols']}** + 字符串表非 ASCII **{req['strings_non_ascii']}** "
            f"→ 去重总计 **{req['total_unique_codepoints']}**。"
        )
        L.append(
            f"- 字号表：期望 `{fc.get('expected_sizes')}`；解析得到 `{fc.get('parsed_sizes')}`；"
            f"缺失字号 `{fc.get('missing_sizes', [])}`。"
        )
        L.append(
            f"- 码点索引表：声明 `{ci.get('declared_count')}` / 解析 `{ci.get('parsed_count')}` / count 符号 `{ci.get('count_symbol')}`；"
            f"升序={ci.get('sorted_ascending')}；唯一={ci.get('unique')}；与字符串表额外码点一致={ci.get('matches_expected_additional')}。"
        )
        L.append(
            f"- 覆盖：**{fc.get('covered_count', 0)} / {fc.get('expected_entries_total', 0)}** 个 (字符×字号) 条目存在有效字形；"
            f"缺失 **{fc.get('missing_count', 0)}**（应为空）。"
        )
        if fc.get("missing"):
            L.append("")
            L.append("| 码点 | 字符 | 字号 | 原因 |")
            L.append("| --- | --- | --- | --- |")
            for m in fc["missing"][:80]:
                L.append(
                    f"| `{m['codepoint']}` | `{_md_escape(ascii(m['char']))}` | {m['size']} | {_md_escape(m['reason'])} |"
                )
            if len(fc["missing"]) > 80:
                L.append(f"| ... | | | 共 {len(fc['missing'])} 项，完整列表见 report.json |")
        else:
            L.append("- 缺失列表为空 ✅。")
        if fc.get("warnings"):
            L.append("")
            L.append("字库表警告：")
            for w in fc["warnings"]:
                L.append(f"- {_md_escape(w)}")
        comp = fc.get("fonts_report_comparison") or {}
        if comp.get("present"):
            L.append(
                f"- 生成报告对照：`{comp.get('report_path')}`；font SHA 一致={comp.get('font_matches_report')}；"
                f"strings SHA 一致={comp.get('strings_matches_report')}；演练缺失数={comp.get('report_missing_count')}。"
            )
        else:
            L.append(f"- 生成报告对照：`{comp.get('report_path', 'cjk-report.json')}` 未找到（以直接解析 C 表为准）。")
    else:
        L.append(f"- 无法完成覆盖检查：{_md_escape(fc.get('warnings', []))}")
    L.append("")

    L.append("## 3. 对比度审计（WCAG 2.1）")
    L.append("")
    L.append(f"- 主题文件：`{contrast.get('theme_file')}`；公式见 `contrast.json`；阈值：正文 **4.5:1**，大字/非文本图形 **3.0:1**。")
    L.append(
        f"- 配对数 **{contrast.get('summary', {}).get('pairs_total', 0)}**；"
        f"低于阈值 ERROR **{contrast.get('summary', {}).get('pairs_low_error', 0)}**，"
        f"WARN **{contrast.get('summary', {}).get('pairs_low_warn', 0)}**；"
        f"最低文本配对：`{(contrast.get('summary', {}).get('min_text_pair') or {}).get('id')}` = "
        f"{_fmt_ratio((contrast.get('summary', {}).get('min_text_pair') or {}).get('ratio'))}。"
    )
    L.append(
        f"- 缺失主题 token：`{contrast.get('missing_theme_tokens', [])}`；"
        f"无法计算的配对：`{len(contrast.get('missing_pairs', []))}`。"
    )
    L.append("")
    L.append("### 低于阈值的配对（区分实际文本 / 装饰 / 禁用态 / 非文本表面）")
    L.append("")
    low = contrast.get("violations", [])
    if low:
        L.append("| 严重度 | 配对 | 比值 | 阈值 | 类别 | 用途与说明 | 修复建议 |")
        L.append("| --- | --- | ---: | ---: | --- | --- | --- |")
        for p in low:
            L.append(
                f"| **{p['severity'].upper()}** | `{p['fg']}` on `{p['bg']}` | {_pair_ratio(p)} | "
                f"{p['threshold']:.1f} | {_md_escape(p['category'])} | {_md_escape(p['usage'])}；{_md_escape(p['notes'])} | "
                f"{_md_escape(p['fix'])} |"
            )
    else:
        L.append("- 无低于阈值的配对。")
    L.append("")
    sp = contrast.get("supplementary_pairs", [])
    if sp:
        L.append("### 补充：源码实际硬编码渐变表面")
        L.append("")
        L.append("| 配对/表面 | RGB | 比值 | 阈值 | 结果 | 来源 |")
        L.append("| --- | --- | ---: | ---: | --- | --- |")
        for p in sp:
            L.append(
                f"| `{p['fg']}` on {_md_escape(p['bg_description'])} | `{p['bg_hex']}` | {_fmt_ratio(p['ratio'])} | "
                f"{p['threshold']:.1f} | {'PASS' if p['passes_threshold'] else 'WARN'} | `{p['source']}` |"
            )
        L.append("")
    L.append("### 完整配对矩阵")
    L.append("")
    L.append("| 配对 | 前景/背景 hex | 比值 | 阈值 | 结果 | 非文本≥3.0 | 类别/用途 |")
    L.append("| --- | --- | ---: | ---: | --- | --- | --- |")
    for p in contrast.get("pairs", []):
        result_txt = "PASS" if p["passes_threshold"] else p["severity"].upper()
        L.append(
            f"| `{p['fg']}` on `{p['bg']}` | `{p['fg_hex']}` / `{p['bg_hex']}` | {_pair_ratio(p)} | "
            f"{p['threshold']:.1f} | {result_txt} | {'yes' if p.get('passes_non_text_3_0') else 'NO'} | "
            f"{_md_escape(p['category'])} · {_md_escape(p['usage'])} |"
        )
    L.append("")

    hc = report["checks"]["hardcoded_colors"]
    sa = report["checks"]["safe_area"]
    st = report["checks"]["settings_consistency"]
    L.append("## 4. 硬编码颜色 / 安全区 / 尺寸 / 设置一致性")
    L.append("")
    L.append("### 4.1 硬编码 Color 字面量（清单供审阅；不直接判错）")
    L.append("")
    L.append(
        f"- 共 **{hc.get('total_count', 0)}** 条：`known_special` {hc.get('known_special_count', 0)} 条（允许特例，如 `av_power_view.c` DIM 黑遮罩），"
        f"待审阅 `review` **{hc.get('review_count', 0)}** 条。"
    )
    if hc.get("literals"):
        L.append("")
        L.append("| 文件:行 | 类型 | RGB / hex | alpha | 状态 | 说明 |")
        L.append("| --- | --- | --- | --- | --- | --- |")
        for item in hc["literals"]:
            L.append(
                f"| `{item['file']}:{item['line']}` | {item['kind']} | {item['rgb']} `{item['hex']}` | "
                f"{_md_escape(item['alpha'])} | {item['status']} | {_md_escape(item['note'])} |"
            )
    else:
        L.append("- 未发现硬编码 Color 字面量。")
    L.append("")
    L.append("### 4.2 480 / 安全区 / 底部 hint 常量")
    L.append("")
    L.append(f"- 安全区口径：`x∈[24,456]`、`y∈[20,460]`；画布 480×480；hint 目标 `y_top≈442–447`，ink ≤458/460；报告同时给出 `≤444`（严格）与 `≤448`（回退）标记。")
    sc = sa.get("screen_constants", {})
    L.append(
        "- 屏幕常量："
        + "；".join(
            f"`{name}`=" + (f"`{entry['value']}` ({entry['file']}:{entry['line']})" if entry else "**missing**")
            for name, entry in sc.items()
        )
        + f"；代码字面量 `480` 出现 {sa.get('literal_480_count', 0)} 处。"
    )
    L.append("")
    L.append("底部 hint 常量：")
    L.append("")
    L.append("| 常量 | 文件:行 | 值 | ≤444 | ≤448 | 442–447 目标 | 状态 | 说明 |")
    L.append("| --- | --- | ---: | --- | --- | --- | --- | --- |")
    for h in sa.get("hint_constants", []):
        L.append(
            f"| `{h['name']}` | `{h['file']}:{h['line']}` | {h['value']} | "
            f"{'yes' if h['le_444'] else 'NO'} | {'yes' if h['le_448'] else 'NO'} | "
            f"{'yes' if h['in_target_442_447'] else 'no'} | {h['status']} | {_md_escape(h['note'])} |"
        )
    if not sa.get("hint_constants"):
        L.append("| - | - | - | - | - | - | - | 未找到 hint 常量 |")
    L.append("")
    if sa.get("missing_hint_constants"):
        L.append(
            "期望但未找到的 hint 常量："
            + "；".join(f"`{m['constant']}` ({m['expected_file']})" for m in sa["missing_hint_constants"])
        )
        L.append("")
    if sa.get("local_hint_y_assignments"):
        L.append("hint 函数内数字 y 赋值：")
        for loc in sa["local_hint_y_assignments"]:
            L.append(
                f"- `{loc['file']}:{loc['line']}` `{loc['function']}` y={loc['value']} "
                f"(≤444={'yes' if loc['le_444'] else 'NO'}, ≤448={'yes' if loc['le_448'] else 'NO'})"
            )
        L.append("")
    L.append("安全区常量抽查：")
    L.append("")
    L.append("| 常量 | 文件:行 | 值 | 约束 | 结果 | 说明 |")
    L.append("| --- | --- | ---: | --- | --- | --- |")
    for c in sa.get("safety_constants", []):
        if c.get("found"):
            bound_txt = f"{'≥' if c['bound_kind'] == 'min' else '≤'} {c['bound']}"
            L.append(
                f"| `{c['name']}` | `{c['file']}:{c['line']}` | {c['value']} | {bound_txt} | "
                f"{'OK' if c['ok'] else 'WARN'} | {_md_escape(c['description'])} |"
            )
        else:
            bound_txt = f"{'≥' if c['bound_kind'] == 'min' else '≤'} {c['bound']}"
            L.append(f"| `{c['name']}` | - | - | {bound_txt} | missing | {_md_escape(c['description'])} |")
    L.append("")
    lb = sa.get("low_battery_bar")
    if lb:
        L.append(
            f"- 低电 pill 几何：`MS_LOW_BATT_Y={lb['y']}` + `MS_LOW_BATT_H={lb['height']}` → bottom={lb['bottom']} "
            f"({'≤460 OK' if lb['within_y_max_460'] else '>460 WARN'})。"
        )
    L.append("")
    L.append("### 4.3 av_ui_state 设置行数 / 枚举一致性")
    L.append("")
    if st.get("pages"):
        page_pairs = ", ".join("{}={}".format(p["name"], p["value"]) for p in st["pages"])
        has_about = any(x["name"] == "AV_UI_ABOUT" for x in st.get("screen_enum", []))
        L.append(
            f"- `av_ui_subpage_t`：{page_pairs}；"
            f"屏幕枚举含 `AV_UI_ABOUT`={'yes' if has_about else 'no'}。"
        )
        L.append("")
        L.append("| 子页 | av_ui_setting_count | text 行 | adjust 行 | 期望行数 0..n-1 | 结果 |")
        L.append("| --- | ---: | --- | --- | --- | --- |")
        for name, expected in st["expected_counts"].items():
            count = st["counts"].get(name)
            rows_text = st["text_rows"].get(name, [])
            rows_adj = st["adjust_rows"].get(name, [])
            ok = count == expected and rows_text == list(range(expected)) and (
                rows_adj == list(range(expected)) or (name == "AV_SUB_PAIR" and not rows_adj)
            )
            L.append(
                f"| `{name}` | {count if count is not None else 'missing'} | `{rows_text}` | `{rows_adj}` | "
                f"{expected} | {'OK' if ok else 'CHECK'} |"
            )
        L.append("")
    bad_checks = [c for c in st.get("checks", []) if not c.get("ok")]
    if bad_checks:
        L.append("一致性问题：")
        for c in bad_checks:
            L.append(f"- `{c['check']}`: {_md_escape(c['message'])}")
    else:
        L.append("- 枚举、setting_count、setting_text 行、setting_adjust 行（PAIR 只读 no-op）与标题数组长度均一致。")
    if st.get("title_array_counts"):
        L.append("- 标题数组字符串计数：" + ", ".join(f"`{k}`={v}" for k, v in st["title_array_counts"].items()))
    L.append("")

    L.append("## 5. 发现与修复建议")
    L.append("")
    def render_finding_rows(items: list[dict[str, Any]]) -> list[str]:
        rows = [
            "| 代码 | 位置 | 说明 | 修复建议 |",
            "| --- | --- | --- | --- |",
        ]
        for item in items:
            msg = item["message"]
            sites = item.get("usage_sites") or []
            if sites and all(s not in msg for s in sites[:1]):
                msg += "；使用位置：" + ", ".join(sites[:12])
            rows.append(
                f"| `{item['code']}` | `{_md_escape(_fmt_file_line(item))}` | {_md_escape(msg)} | "
                f"{_md_escape(item.get('fix', ''))} |"
            )
        return rows

    if report["errors"]:
        L.append("### ERROR")
        L.append("")
        L.extend(render_finding_rows(report["errors"]))
        L.append("")
    else:
        L.append("### ERROR\n- 无。\n")
    if report["warnings"]:
        L.append("### WARN")
        L.append("")
        L.extend(render_finding_rows(report["warnings"]))
        L.append("")
    else:
        L.append("### WARN\n- 无。\n")
    if report["infos"]:
        L.append("### INFO")
        L.append("")
        for info in report["infos"]:
            L.append(f"- `{info['code']}` ({_md_escape(_fmt_file_line(info))}): {_md_escape(info['message'])}")
        L.append("")

    L.append("## 6. 修复建议汇总与复现")
    L.append("")
    if report.get("fix_suggestions"):
        L.append("| 严重度 | 代码 | 位置 | 建议 |")
        L.append("| --- | --- | --- | --- |")
        for fs in report["fix_suggestions"]:
            L.append(
                f"| {fs['severity']} | `{fs['code']}` | `{_md_escape(_fmt_file_line(fs))}` | "
                f"{_md_escape(fs['fix'])} |"
            )
    else:
        L.append("- 无需修复项。")
    L.append("")
    L.append("- 本工具不修改固件/文本表/其他工具；发现违规只报告并给出修复建议。")
    L.append("- 复现：`python D:\\Mosaico\\token_dial\\tools\\verify_ui_assets.py`（或 `--root ... --out ...`）。")
    L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def _temp_root_parent() -> str | None:
    preferred = Path(r"C:\Windows\Temp\opencode")
    if preferred.is_dir() and os.access(preferred, os.W_OK):
        return str(preferred)
    return None


def _fake_theme_text() -> str:
    lines = [
        "// SPDX-License-Identifier: Apache-2.0",
        "#pragma once",
        "#define AV_COL_VOID        ((Color){ 0, 0, 0, 255 })",
        "#define AV_COL_CARBON      ((Color){ 20, 23, 26, 255 })",
        "#define AV_COL_BONE        ((Color){ 240, 238, 228, 255 })",
        "#define AV_COL_ASH         ((Color){ 138, 143, 152, 255 })",
        "#define AV_COL_TRACK       ((Color){ 42, 46, 53, 255 })",
        "#define AV_COL_SIGNAL      ((Color){ 199, 255, 58, 255 })",
        "#define AV_COL_CAUTION     ((Color){ 255, 196, 0, 255 })",
        "#define AV_COL_CRITICAL    ((Color){ 255, 106, 0, 255 })",
        "#define AV_COL_OVER        ((Color){ 255, 46, 76, 255 })",
        "#define AV_COL_SYNC        ((Color){ 77, 232, 255, 255 })",
        "#define AV_COL_DIM_BONE    ((Color){ 132, 131, 125, 255 })",
        "#define AV_COL_WEEK_DIM    ((Color){ 190, 195, 205, 255 })",
        "#define AV_COL_CARD        ((Color){ 15, 17, 20, 255 })",
        "enum { AV_SCREEN_W = 480, AV_SCREEN_H = 480 };",
    ]
    return "\n".join(lines) + "\n"


def _fake_font_c(
    additional_cps: list[int],
    *,
    missing_row: tuple[int, int] | None = None,
    null_cp: int | None = None,
    missing_size: int | None = None,
    bad_order: bool = False,
) -> str:
    all_cps = list(ASCII_CODEPOINTS) + list(FIXED_SYMBOL_CODEPOINTS) + list(additional_cps)
    if bad_order:
        all_cps = all_cps[::-1]
    lines = ["/* AUTO-GENERATED fake font table for self-test */"]
    lines.append(f"const uint32_t av_font_cjk_codepoints[{len(additional_cps)}] = {{")
    for i in range(0, len(additional_cps), 8):
        chunk = additional_cps[i : i + 8]
        lines.append("    " + ", ".join(f"0x{cp:04x}u" for cp in chunk) + ",")
    lines.append("};")
    lines.append(f"const uint16_t av_font_cjk_codepoint_count = {len(additional_cps)};")
    size_ids: list[int] = []
    for px in CJK_ALLOWED_SIZES:
        if missing_size == px:
            continue
        lines.append(f"/* AV_FACE_CJK {px}px: fake */")
        lines.append(f"static const uint8_t av_fcjk_{px}_data[1] = {{ 0x00 }};")
        rows: list[str] = []
        for cp in all_cps:
            if missing_row == (px, cp):
                continue
            if cp == 0x20:
                rows.append("    { NULL, 6, 0, 0, 0, 0 }, /* U+0020 space */")
            elif null_cp == cp:
                rows.append(f"    {{ NULL, 7, 0, 0, 0, -7 }}, /* U+{cp:04X} CJK */")
            else:
                rows.append(f"    {{ av_fcjk_{px}_data + 0, 7, 5, 7, 0, -7 }}, /* U+{cp:04X} CJK */")
        lines.append(f"static const av_glyph_t av_fcjk_{px}_glyphs[{len(rows)}] = {{")
        lines.extend(rows)
        lines.append("};")
        lines.append(f"static const av_font_size_t av_fcjk_{px} = {{ {px}, 16, 13, 9, av_fcjk_{px}_glyphs }};")
        size_ids.append(px)
    lines.append(f"static const av_font_size_t av_fcjk_sizes[{len(size_ids)}] = {{")
    for px in size_ids:
        lines.append(f"    av_fcjk_{px},")
    lines.append("};")
    lines.append(f"const av_font_face_tables_t av_font_data_cjk = {{ av_fcjk_sizes, {len(size_ids)} }};")
    return "\n".join(lines) + "\n"


def _fake_state_h() -> str:
    return """// fake state header
typedef enum {
    AV_UI_MAIN = 0,
    AV_UI_DETAIL = 1,
    AV_UI_HUB = 2,
    AV_UI_SUBPAGE = 3,
    AV_UI_ABOUT = 4
} av_ui_screen_t;

typedef enum {
    AV_SUB_DISPLAY = 0,
    AV_SUB_SOUND = 1,
    AV_SUB_HAPTICS = 2,
    AV_SUB_FOCUS = 3,
    AV_SUB_SYSTEM = 4,
    AV_SUB_PAIR = 5,
    AV_SUB_COUNT = 6
} av_ui_subpage_t;

typedef enum { AV_LANG_EN = 0, AV_LANG_ZH = 1 } av_ui_lang_t;
typedef struct { int dummy; } av_ui_state_t;
int av_ui_setting_count(av_ui_subpage_t page);
void av_ui_setting_adjust(av_ui_state_t *ui, av_ui_subpage_t page, int row, int direction);
void av_ui_setting_text(const av_ui_state_t *ui, av_ui_subpage_t page, int row,
                        char *label, char *value);
const char *av_ui_subpage_title(av_ui_lang_t lang, av_ui_subpage_t page);
"""


def _fake_state_c(display_count: int = 6) -> str:
    def row_cases(n: int) -> str:
        return " ".join(f"case {i}: break;" for i in range(n))

    return f"""// fake state source
#include "av_ui_state.h"
int av_ui_setting_count(av_ui_subpage_t page)
{{
    switch (page) {{
    case AV_SUB_DISPLAY: return {display_count};
    case AV_SUB_SOUND: return 4;
    case AV_SUB_HAPTICS: return 2;
    case AV_SUB_FOCUS: return 3;
    case AV_SUB_SYSTEM: return 5;
    case AV_SUB_PAIR: return 2;
    default: return 0;
    }}
}}
void av_ui_setting_adjust(av_ui_state_t *ui, av_ui_subpage_t page, int row, int direction)
{{
    switch (page) {{
    case AV_SUB_DISPLAY:
        switch (row) {{ {row_cases(display_count)} default: break; }}
        break;
    case AV_SUB_SOUND:
        switch (row) {{ {row_cases(4)} default: break; }}
        break;
    case AV_SUB_HAPTICS:
        switch (row) {{ {row_cases(2)} default: break; }}
        break;
    case AV_SUB_FOCUS:
        switch (row) {{ {row_cases(3)} default: break; }}
        break;
    case AV_SUB_SYSTEM:
        switch (row) {{ {row_cases(5)} default: break; }}
        break;
    case AV_SUB_PAIR:
    default:
        break;
    }}
}}
void av_ui_setting_text(const av_ui_state_t *ui, av_ui_subpage_t page, int row,
                        char *label, char *value)
{{
    switch (page) {{
    case AV_SUB_DISPLAY: switch (row) {{ {row_cases(display_count)} default: break; }} break;
    case AV_SUB_SOUND: switch (row) {{ {row_cases(4)} default: break; }} break;
    case AV_SUB_HAPTICS: switch (row) {{ {row_cases(2)} default: break; }} break;
    case AV_SUB_FOCUS: switch (row) {{ {row_cases(3)} default: break; }} break;
    case AV_SUB_SYSTEM: switch (row) {{ {row_cases(5)} default: break; }} break;
    case AV_SUB_PAIR: switch (row) {{ {row_cases(2)} default: break; }} break;
    default: break;
    }}
}}
const char *av_ui_subpage_title(av_ui_lang_t lang, av_ui_subpage_t page)
{{
    static const char *const titles_en[AV_SUB_COUNT] = {{ "D", "S", "H", "F", "Y", "P" }};
    static const char *const titles_zh[AV_SUB_COUNT] = {{ "D", "S", "H", "F", "Y", "P" }};
    return (lang == AV_LANG_ZH) ? titles_zh[page] : titles_en[page];
}}
"""


def _fake_good_files() -> dict[str, str]:
    strings = "剩余\n分\n"
    additional = sorted({ord(ch) for ch in strings if ord(ch) > 0x7E})
    main_c = (
        '#include "av_theme.h"\n'
        "enum { MS_HINT_Y = 444, MS_SAFE_SIDE = 24, MS_LOW_BATT_Y = 431, MS_LOW_BATT_H = 24, MS_TOPBAR_Y = 40 };\n"
        '/* comment with an out-of-table char 額 must be ignored */\n'
        'static const char *zh = "剩余 · → ← ≈ ● – — •";\n'
        'static const char *esc = "\\xE5\\x88\\x86";\n'
        "static void draw_hint(void) {\n"
        "    int y = 444;\n"
        "    av_text_draw(AV_FACE_CJK, 14, 0, zh, 24, 24, AV_COL_BONE);\n"
        "    av_text_draw(AV_FACE_CJK, 13, 0, esc, 24, 40, AV_COL_BONE);\n"
        "    av_text_draw(AV_FACE_CJK, 12, 0, zh, 240, y, AV_COL_ASH);\n"
        "}\n"
    )
    detail_c = (
        '#include "av_theme.h"\n'
        "enum { DT_HINT_Y = 442, DT_SAFE_X0 = 34, DT_SAFE_X1 = 446, DT_TOPBAR_Y = 40 };\n"
        "static void dt_draw_hint(void) { av_text_draw(AV_FACE_CJK, 12, 0, \"剩\", 24, DT_HINT_Y, AV_COL_ASH); }\n"
    )
    hub_c = (
        '#include "av_theme.h"\n'
        "enum { HS_HINT_Y = 444, HS_TOPBAR_X = 34, HS_TOPBAR_RIGHT = 446, HS_TOPBAR_Y = 40, HS_MARGIN = 28, "
        "HS_CARD_RIGHT = 452, HS_HUB_SUMMARY_RIGHT = 434, HS_SUB_RIGHT = 434, HS_SUB_REGION_BOTTOM = 430, HS_HINT_MAX_W = 432 };\n"
        "static const int kSizeTitleCjk[] = { 32, 28, 24, 22, 20, 18 };\n"
        "static void hs_draw_hint(void) { av_text_draw(AV_FACE_CJK, kSizeTitleCjk[0], 0, \"分\", 28, 40, AV_COL_BONE); }\n"
    )
    power_c = (
        "enum { PW_DIM_OVERLAY_ALPHA = 165 };\n"
        "static void pw_overlay(void) { DrawRectangle(0, 0, 480, 480, (Color){ 0, 0, 0, PW_DIM_OVERLAY_ALPHA }); }\n"
    )
    return {
        "av_ui_cjk_strings.txt": strings,
        "av_font_data_cjk.c": _fake_font_c(additional),
        "av_theme.h": _fake_theme_text(),
        "av_ui_state.h": _fake_state_h(),
        "av_ui_state.c": _fake_state_c(),
        "av_main_screen.c": main_c,
        "av_detail_screen.c": detail_c,
        "av_hub_screen.c": hub_c,
        "av_power_view.c": power_c,
    }


def _write_fake_repo(tmp_parent: Path, files: dict[str, str], tag: str) -> Path:
    root = Path(tempfile.mkdtemp(prefix=f"{tag}_", dir=str(tmp_parent)))
    runtime = root / "projects" / "token_dial" / "components" / "app_game_runtime"
    runtime.mkdir(parents=True)
    for name, content in files.items():
        (runtime / name).write_text(content, encoding="utf-8", newline="\n")
    return root


def _run_fake_audit(tmp_parent: Path, files: dict[str, str], tag: str) -> tuple[dict[str, Any], dict[str, Any], int]:
    root = _write_fake_repo(tmp_parent, files, tag)
    return run_audit(root=root, runtime_dir=None, out_dir=None, write_outputs=False)


def self_test() -> int:
    tmp_base = _temp_root_parent()
    results: list[tuple[str, bool, str]] = []

    def run_case(name: str, fn) -> None:
        try:
            fn()
            results.append((name, True, "ok"))
            print(f"[self-test] PASS {name}")
        except Exception as exc:  # noqa: BLE001
            results.append((name, False, f"{type(exc).__name__}: {exc}"))
            print(f"[self-test] FAIL {name}: {type(exc).__name__}: {exc}")

    def ensure(cond: bool, msg: str) -> None:
        if not cond:
            raise AssertionError(msg)

    with tempfile.TemporaryDirectory(prefix="verify_ui_assets_selftest_", dir=tmp_base) as td:
        tmp = Path(td)

        def test_decode_literals() -> None:
            src = (
                '// "額" in comment ignored\n'
                '/* "測" block comment */\n'
                '#define A "\\xE5\\x89\\xA9\\xE4\\xBD\\x99"\n'
                '#define B "剩余"\n'
                'static const char *c = "·–—→←≈●•";\n'
                'static const char *d = "\\xE5\\x88\\x86";\n'
                'static const char *e = "\\u5269\\U00004F59\\xE5\\x88\\x86";\n'
                'static const char *f = "a\\"b\\\\c\\n";\n'
                'static const char *g = "\\xE5" "\\x89\\xA9";\n'
            )
            lits = scan_c_literals(src)
            values = [t["value"] for t in lits]
            ensure("剩余" in values, f"hex UTF-8 decode failed: {values!r}")
            ensure("剩余" in values[1:], "raw UTF-8 literal missing")
            ensure("分" in values, "escaped 分 missing")
            ensure("剩余分" in values, "\\u/\\U decode failed")
            ensure('a"b\\c\n' in values, "simple escapes failed")
            ensure(values.count("剩余") == 2 and "剩" in values, f"adjacent literal splicing failed: {values!r}")
            ensure(values.count("·–—→←≈●•") == 1, "fixed symbols literal missing")
            ensure("額" not in values and "測" not in values, "comment text leaked into literals")
            ensure(any(t["line"] == 3 for t in lits), "line numbers not preserved")
            ensure(all(t["kind"] == "string" for t in lits), "literal kinds wrong")

        def test_contrast_formula() -> None:
            ensure(abs(contrast_ratio((0, 0, 0), (255, 255, 255)) - 21.0) < 1e-6, "black/white != 21:1")
            ensure(abs(contrast_ratio((255, 255, 255), (0, 0, 0)) - 21.0) < 1e-6, "symmetry failed")
            ensure(abs(contrast_ratio((118, 118, 118), (255, 255, 255)) - 4.54) < 0.02, "gray #767676/white reference failed")
            ensure(abs(contrast_ratio((128, 128, 128), (0, 0, 0)) - 5.32) < 0.02, "gray 128/black failed")
            ensure(abs(contrast_ratio((138, 143, 152), (0, 0, 0)) - 6.46) < 0.02, "ASH/void reference failed")
            ensure(abs(contrast_ratio((240, 238, 228), (0, 0, 0)) - 18.06) < 0.02, "BONE/void reference failed")
            ensure(abs(contrast_ratio((255, 46, 76), (20, 23, 26)) - 4.92) < 0.02, "OVER/carbon reference failed")

        def test_good_audit() -> None:
            files = _fake_good_files()
            report, contrast, code = _run_fake_audit(tmp, files, "good")
            ensure(code == 0, f"good audit exit={code}, errors={report['errors']}")
            ensure(report["summary"]["errors"] == 0, f"good audit errors={report['errors']}")
            ensure(report["checks"]["cjk_whitelist"]["violation_count"] == 0, "good audit whitelist violations")
            ensure(report["checks"]["font_coverage"]["missing_count"] == 0, "good audit font missing")
            ensure(contrast["summary"]["pairs_low_error"] == 0, f"good audit contrast errors: {contrast['errors']}")
            missing_names = [m["file"] for m in report["inventory"]["missing_files"]]
            ensure("av_about_view.c" in missing_names, "av_about_view.c missing should be recorded")
            hc = report["checks"]["hardcoded_colors"]
            ensure(hc["known_special_count"] == 1 and hc["review_count"] == 0, f"special overlay classification failed: {hc}")
            ensure(report["checks"]["settings_consistency"]["ok"] is True, "fake settings consistency should pass")
            hints = {h["name"]: h for h in report["checks"]["safe_area"]["hint_constants"]}
            ensure(hints["MS_HINT_Y"]["le_444"] and hints["MS_HINT_Y"]["le_448"], "hint flags wrong")
            ensure(report["checks"]["safe_area"]["screen_constants"]["AV_SCREEN_W"]["value"] == 480, "screen const missing")

        def test_bad_cjk() -> None:
            files = _fake_good_files()
            files["av_about_view.c"] = (
                'static const char *bad_raw = "测";\n'
                'static const char *bad_esc = "\\xE9\\xA2\\x9D";\n'
                'static const char *ok = "剩余";\n'
            )
            report, _contrast, code = _run_fake_audit(tmp, files, "badcjk")
            wl = report["checks"]["cjk_whitelist"]
            cps = {v["codepoint"] for v in wl["violations"]}
            ensure(code == 1, f"bad CJK should exit 1, got {code}")
            ensure("U+6D4B" in cps, f"raw out-of-table CJK 测 not detected: {cps}")
            ensure("U+989D" in cps, f"hex-escaped out-of-table CJK 额 not detected: {cps}")
            ensure(any(v["file"].endswith("av_about_view.c") and v["line"] == 2 for v in wl["violations"]), "about view line/file missing")
            ensure(all(v["category"] == "cjk_whitelist_violation" for v in wl["violations"]), "violation category wrong")

        def test_bad_font_missing() -> None:
            files = _fake_good_files()
            strings = files["av_ui_cjk_strings.txt"]
            additional = sorted({ord(ch) for ch in strings if ord(ch) > 0x7E})
            files["av_font_data_cjk.c"] = _fake_font_c(additional, missing_row=(12, 0x5269))
            report, _contrast, code = _run_fake_audit(tmp, files, "badfont")
            fc = report["checks"]["font_coverage"]
            ensure(code == 1, f"bad font should exit 1, got {code}")
            ensure(fc["missing_count"] >= 1, "missing row not detected")
            ensure(any(m["codepoint"] == "U+5269" and m["size"] == 12 for m in fc["missing"]), "specific missing glyph not reported")
            files2 = _fake_good_files()
            files2["av_font_data_cjk.c"] = _fake_font_c(additional, null_cp=0x5206)
            report2, _c2, code2 = _run_fake_audit(tmp, files2, "badfontnull")
            fc2 = report2["checks"]["font_coverage"]
            ensure(code2 == 1 and any(m["codepoint"] == "U+5206" for m in fc2["missing"]), "NULL glyph not detected")
            files3 = _fake_good_files()
            files3["av_font_data_cjk.c"] = _fake_font_c(additional, missing_size=14)
            report3, _c3, code3 = _run_fake_audit(tmp, files3, "badfontsize")
            fc3 = report3["checks"]["font_coverage"]
            ensure(code3 == 1 and 14 in fc3["missing_sizes"], "missing size table not detected")
            ensure(any(m["size"] == 14 for m in fc3["missing"]), "missing size glyph entries not reported")

        def test_bad_contrast() -> None:
            files = _fake_good_files()
            files["av_theme.h"] = files["av_theme.h"].replace(
                "#define AV_COL_BONE        ((Color){ 240, 238, 228, 255 })",
                "#define AV_COL_BONE        ((Color){ 40, 40, 40, 255 })",
            )
            report, contrast, code = _run_fake_audit(tmp, files, "badcontrast")
            ensure(code == 1, f"bad body contrast should exit 1, got {code}")
            ensure(contrast["summary"]["pairs_low_error"] >= 1, "contrast error pair not recorded")
            ensure(any(e["fg"] == "AV_COL_BONE" and e["severity"] == "error" for e in contrast["violations"]), "BONE error pair missing")
            ensure(any(w["code"] == "contrast_text_below_4_5" for w in report["errors"]), "contrast error finding missing")

        def test_cjk_size_warn_only() -> None:
            files = _fake_good_files()
            files["av_bad_size.c"] = (
                'static void f(void) {\n'
                '    av_text_draw(AV_FACE_CJK, 15, 0, "剩", 0, 0, AV_COL_BONE);\n'
                '    const int px = 17;\n'
                '    av_text_draw(AV_FACE_CJK, px, 0, "剩", 0, 0, AV_COL_BONE);\n'
                '    hs_pick_size(kSizeTitleCjk, 6, AV_FACE_CJK, 0, "剩", 100);\n'
                '}\n'
            )
            report, _contrast, code = _run_fake_audit(tmp, files, "badcsize")
            cjk_size = report["checks"]["cjk_whitelist"]["cjk_size"]
            ensure(code == 0, f"size warn should not fail exit code, got {code}")
            ensure(cjk_size["warning_count"] >= 2, f"expected >=2 size warnings, got {cjk_size}")
            vals = {w.get("value") for w in cjk_size["warnings"]} | {
                v for w in cjk_size["warnings"] for v in w.get("bad_values", [])
            }
            ensure(15 in vals and 17 in vals, f"out-of-set sizes not detected: {vals}")
            ensure(all(w["severity"] == "WARN" for w in report["warnings"] if w["code"] == "cjk_size_not_baked"), "size warnings should be WARN")

        def test_hint_safe_area() -> None:
            files = _fake_good_files()
            files["av_detail_screen.c"] = files["av_detail_screen.c"].replace("DT_HINT_Y = 442", "DT_HINT_Y = 456")
            report, _contrast, code = _run_fake_audit(tmp, files, "badhint")
            ensure(code == 0, f"hint warning should not change exit code, got {code}")
            hints = {h["name"]: h for h in report["checks"]["safe_area"]["hint_constants"]}
            ensure(hints["DT_HINT_Y"]["le_444"] is False and hints["DT_HINT_Y"]["le_448"] is False, "456 flags wrong")
            ensure(hints["DT_HINT_Y"]["status"] == "warn_gt448", "456 status wrong")
            ensure(any(w["code"] == "hint_y_safe_area_exceeded" and w.get("constant") == "DT_HINT_Y" for w in report["warnings"]), "hint warning missing")

        def test_settings_mismatch() -> None:
            files = _fake_good_files()
            files["av_ui_state.c"] = _fake_state_c(display_count=5)
            report, _contrast, code = _run_fake_audit(tmp, files, "badsettings")
            ensure(code == 0, f"settings mismatch should be WARN only, got {code}")
            st = report["checks"]["settings_consistency"]
            ensure(st["ok"] is False, "settings mismatch not detected")
            ensure(any("AV_SUB_DISPLAY" in c["message"] for c in st["checks"] if not c["ok"]), "display count mismatch missing")

        run_case("decode_literals", test_decode_literals)
        run_case("contrast_formula", test_contrast_formula)
        run_case("good_audit", test_good_audit)
        run_case("bad_cjk", test_bad_cjk)
        run_case("bad_font_missing", test_bad_font_missing)
        run_case("bad_contrast", test_bad_contrast)
        run_case("cjk_size_warn_only", test_cjk_size_warn_only)
        run_case("hint_safe_area", test_hint_safe_area)
        run_case("settings_mismatch", test_settings_mismatch)

    failed = [r for r in results if not r[1]]
    print(f"[self-test] {len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def print_human_summary(report: dict[str, Any]) -> None:
    s = report["summary"]
    print(f"Token Dial UI assets audit: {s['status'].upper()} (exit {s['exit_code']})")
    print(f"  errors={s['errors']} warnings={s['warnings']} infos={s['infos']}")
    print(
        "  whitelist violations={} font missing={} contrast errors={} contrast warn pairs={}".format(
            s["whitelist_violations"], s["font_missing"], s["contrast_error_pairs"], s["contrast_warn_pairs"]
        )
    )
    print(
        "  cjk size warnings={} hardcoded color review={} hint warnings={} settings_ok={}".format(
            s["cjk_size_warnings"],
            s["hardcoded_color_review_count"],
            s["hint_warn_count"],
            s["settings_consistency_ok"],
        )
    )
    if report.get("errors"):
        print("  ERROR findings:")
        for e in report["errors"]:
            loc = e.get("file", "-")
            if e.get("line") is not None:
                loc += f":{e['line']}"
            extra = ""
            sites = e.get("usage_sites") or []
            if sites:
                extra = f" [sites: {', '.join(sites[:8])}]"
            print(f"    - [{e['code']}] {loc}: {e['message']}{extra}")
    if report.get("warnings"):
        print("  WARN findings:")
        for w in report["warnings"]:
            loc = w.get("file", "-")
            if w.get("line") is not None:
                loc += f":{w['line']}"
            extra = ""
            sites = w.get("usage_sites") or []
            if sites:
                extra = f" [sites: {', '.join(sites[:8])}]"
            print(f"    - [{w['code']}] {loc}: {w['message']}{extra}")
    if report.get("artifacts"):
        print("  artifacts:")
        for label, path in report["artifacts"].items():
            print(f"    - {label}: {path}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Token Dial v0.5 UI assets & accessibility verifier: CJK whitelist, "
            "AV_FACE_CJK coverage, WCAG contrast, hardcoded colors/safe area/settings consistency."
        )
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help=(
            "Repository/workspace root (default: token_dial repo root; auto-resolves sibling "
            "agent_vane_ws/projects/token_dial/components/app_game_runtime)"
        ),
    )
    parser.add_argument(
        "--runtime-dir",
        type=Path,
        default=None,
        help="Explicit components/app_game_runtime directory (overrides --root discovery)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help=f"Output directory for report.json/report.md/contrast.json (default: {DEFAULT_OUT_DIR})",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the report JSON to stdout (instead of the human summary)",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run built-in detection/self-test cases in temporary directories and exit",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    args = parse_args(argv)
    if args.self_test:
        return self_test()

    root = args.root.resolve() if args.root else REPO_ROOT
    root_was_explicit = args.root is not None
    runtime_dir = args.runtime_dir.resolve() if args.runtime_dir else None
    out_dir = args.out.resolve() if args.out else DEFAULT_OUT_DIR
    try:
        report, _contrast, exit_code = run_audit(
            root=root,
            runtime_dir=runtime_dir,
            out_dir=out_dir,
            write_outputs=True,
            root_was_explicit=root_was_explicit,
        )
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # pragma: no cover - defensive
        print(f"ERROR: audit failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print_human_summary(report)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
