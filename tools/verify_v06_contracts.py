#!/usr/bin/env python3
"""Token Dial v0.6 static contracts & evidence verifier (D8).

Static-only verifier for the v0.6 live/hardware/UI/bridge contracts. It NEVER
builds firmware, runs the host simulator, flashes, restarts or touches any
device or serial/Gateway endpoint. It only reads source files and (optionally)
invokes ``tools/verify_ui_assets.py --json`` with a temporary output directory.

Checks
------
1. ``av_live.h``: constants (64 / 0x2001 / 1 / 450), packed 64-byte packet
   layout matching Python ``<4sHBBhhhhhHiBB8s16sII6s`` field offsets, and the
   ``sizeof(av_live_packet_t) == 64`` static assertion.
2. ``av_live.c``: required functions, ESP_PLATFORM device branch with
   ``esp_iris_rpc_register`` and no host-visible ``esp_iris`` reference/include.
3. ``av_hw.c``: required functions, device-only ``raylib_lite_example_board``
   haptic hooks and no host-visible board symbols.
4. ``av_ui_state_t.live`` field and ``av_ui_state_init`` setting it false.
5. Runtime integration symbols, IMU hook, forbidden uppercase ``LIVE`` string
   literal / standalone word in ``app_game_runtime.c`` (comments ignored), and
   the preserved ``"DEMO"`` literal required by ``verify_firmware.py``.
6. ``CMakeLists.txt`` SRCS/deps, ``game.sim.json`` sources, four screen top
   bars carrying LIVE + live-state logic.
7. Parallel D4-D7 entry files (push_device, tests, qa_v06, docs, layout audit).
8. CJK/safe-area/contrast summary from ``verify_ui_assets.py --json``.

Missing files/symbols owned by still-running parallel agents are reported as
``PENDING`` (``missing: true``) instead of crashing or failing; ``--strict``
treats any PENDING item as a failure (exit 1). Malformed/conflicting content
(for example a wrong packet field or a ``"LIVE"`` literal in runtime) is always
``FAIL`` (exit 1).

Usage
-----
    python tools/verify_v06_contracts.py [--strict] [--json]
    python tools/verify_v06_contracts.py --self-test
    python tools/verify_v06_contracts.py --project <firmware project> \
        --repo-root <token_dial repo> --out-dir <evidence dir>

Outputs (default ``evidence/firmware/v0.6/``):
    static-contract.json, static-contract.md, static-contract.log

Exit codes: 0 (no FAIL; and no PENDING with --strict), 1 otherwise.
Python 3.12 standard library only.
"""

from __future__ import annotations

import argparse
import ast
import datetime as _dt
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

TOOL_NAME = "verify_v06_contracts.py"
TOOL_VERSION = "0.6.0"
REPORT_SCHEMA = "token-dial/v06-static-contract/v1"
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
DEFAULT_OUT_REL = Path("evidence") / "firmware" / "v0.6"

# ---------------------------------------------------------------------------
# Packet contract (must match av_live.h and bridge push_device.py)
# ---------------------------------------------------------------------------
PACKET_FORMAT = "<4sHBBhhhhhHiBB8s16sII6s"
PACKET_FORMAT_CODES = [
    "4s", "H", "B", "B",
    "h", "h", "h", "h", "h",
    "H", "i", "B", "B",
    "8s", "16s", "I", "I", "6s",
]
PACKET_FIELD_NAMES = [
    "magic", "version", "provider", "phase",
    "hero_left_pct", "week_left_pct", "eta_minutes", "overage_pct",
    "age_minutes", "flags", "reset_seconds", "battery_soc", "reserved0",
    "reset_clock", "week_reset_clock", "sequence", "observed_unix", "reserved",
]
PACKET_FIELD_TYPES = [
    "char", "uint16_t", "uint8_t", "uint8_t",
    "int16_t", "int16_t", "int16_t", "int16_t", "int16_t",
    "uint16_t", "int32_t", "uint8_t", "uint8_t",
    "char", "char", "uint32_t", "uint32_t", "uint8_t",
]
EXPECTED_PACKET_SIZE = 64

LIVE_CONSTANTS = {
    "AV_LIVE_PACKET_SIZE": 64,
    "AV_LIVE_SERVICE_ID": 0x2001,
    "AV_LIVE_METHOD_ID": 1,
    "AV_LIVE_STALE_TICKS": 450,
}
AV_LIVE_FUNCTIONS = [
    "av_live_init",
    "av_live_shutdown",
    "av_live_set_packet",
    "av_live_get_view",
    "av_live_age_ticks",
    "av_live_rpc_handler",
]
AV_HW_FUNCTIONS = [
    "av_hw_init",
    "av_hw_shutdown",
    "av_hw_tick",
    "av_hw_haptic_pulse",
    "av_hw_haptic_stop",
    "av_hw_haptic_available",
]
RUNTIME_REQUIRED_SYMBOLS = [
    "av_live_init",
    "av_live_get_view",
    "av_hw_init",
    "av_hw_tick",
    "av_hw_haptic_pulse",
]
RUNTIME_IMU_TOKENS = ["RAYLIB_LITE_GAME_INPUT_IMU", "IMU"]
CMAKELISTS_REQUIRED_SRCS = ["av_live.c", "av_hw.c"]
CMAKELISTS_REQUIRED_DEPS = ["esp_iris", "nvs_flash", "examples_common"]
GAME_SIM_REQUIRED_SOURCES = [
    "components/app_game_runtime/av_live.c",
    "components/app_game_runtime/av_hw.c",
]
SCREEN_FILES = [
    "av_main_screen.c",
    "av_detail_screen.c",
    "av_hub_screen.c",
    "av_about_view.c",
]
INTEGRATION_ENTRY_FILES = [
    ("entry_push_device", "bridge/av_bridge/push_device.py"),
    ("entry_push_device_test", "bridge/tests/test_push_device.py"),
    ("entry_qa_v06", "tools/qa_v06.py"),
    ("entry_docs_polish_v06", "docs/polish-v0.6.md"),
    ("entry_design_layout_audit", "design/polish-v0.6/layout-audit.json"),
]

TYPE_SIZES = {
    "char": 1,
    "int8_t": 1,
    "uint8_t": 1,
    "int16_t": 2,
    "uint16_t": 2,
    "int32_t": 4,
    "uint32_t": 4,
    "int64_t": 8,
    "uint64_t": 8,
}
SIMPLE_ESCAPES = {
    "a": 7, "b": 8, "f": 12, "n": 10, "r": 13, "t": 9, "v": 11,
    "\\": 92, "'": 39, '"': 34, "?": 63,
}
HEX_DIGITS = set("0123456789abcdefABCDEF")
OCT_DIGITS = set("01234567")
LIVE_WORD_RE = re.compile(r"(?<![A-Za-z0-9_])LIVE(?![A-Za-z0-9_])")
DEMO_WORD_RE = re.compile(r"(?<![A-Za-z0-9_])DEMO(?![A-Za-z0-9_])")


def _build_expected_packet_fields() -> tuple[list[dict[str, Any]], int]:
    fields: list[dict[str, Any]] = []
    offset = 0
    for code, name, ctype in zip(PACKET_FORMAT_CODES, PACKET_FIELD_NAMES, PACKET_FIELD_TYPES):
        count = int(code[:-1]) if code[:-1].isdigit() else 1
        size = struct.calcsize("<" + code)
        fields.append(
            {
                "name": name,
                "type": ctype,
                "count": count,
                "size": size,
                "offset": offset,
                "format_code": code,
            }
        )
        offset += size
    return fields, offset


EXPECTED_PACKET_FIELDS, EXPECTED_PACKET_TOTAL = _build_expected_packet_fields()


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------
def utc_now_iso() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def resolve_default_project(repo_root: Path) -> Path:
    """Resolve the active firmware project.

    D1-D3 edit the workspace project (D:\\Mosaico\\agent_vane_ws\\projects\\
    token_dial); the repo copy lives under firmware/token_dial. Prefer the
    workspace project when present (matching verify_firmware.py and
    verify_ui_assets.py), then the repo copy. ``--project`` overrides this.
    """
    repo_root = repo_root.resolve()
    candidates = [
        repo_root.parent / "agent_vane_ws" / "projects" / "token_dial",
        repo_root / "projects" / "token_dial",
        repo_root / "firmware" / "token_dial",
        repo_root,
    ]
    for candidate in candidates:
        if (candidate / "components" / "app_game_runtime").is_dir():
            return candidate.resolve()
    return (repo_root / "firmware" / "token_dial").resolve()


def make_temp_dir(prefix: str) -> Path:
    preferred = Path(r"C:\Windows\Temp\opencode")
    try:
        preferred.mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix=prefix, dir=str(preferred)))
    except OSError:
        return Path(tempfile.mkdtemp(prefix=prefix))


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None


def rel_path(path: Path, base: Path) -> str:
    try:
        return path.resolve().relative_to(base.resolve()).as_posix()
    except ValueError:
        return str(path)


def sha256_file(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# C source lexing / comment stripping / literal scanning
# ---------------------------------------------------------------------------
def strip_comments(text: str, blank_strings: bool = False) -> str:
    """Blank C comments (and optionally string/char literal contents).

    Preserves input length and newline positions so line numbers stay valid.
    """
    out = list(text)
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            j = text.find("\n", i + 2)
            if j < 0:
                j = n
            for k in range(i, j):
                out[k] = " "
            i = j
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            j = text.find("*/", i + 2)
            end = n if j < 0 else j + 2
            for k in range(i, end):
                if out[k] != "\n":
                    out[k] = " "
            i = end
            continue
        if ch in ('"', "'"):
            quote = ch
            if blank_strings:
                out[i] = " "
            i += 1
            while i < n:
                c = text[i]
                if c == "\\":
                    if blank_strings:
                        out[i] = " "
                    i += 1
                    if i < n:
                        if blank_strings and out[i] != "\n":
                            out[i] = " "
                        i += 1
                    continue
                if c == quote:
                    if blank_strings:
                        out[i] = " "
                    i += 1
                    break
                if c == "\n":
                    i += 1
                    break
                if blank_strings and out[i] != "\n":
                    out[i] = " "
                i += 1
            continue
        i += 1
    return "".join(out)


def scan_c_literals(text: str) -> list[dict[str, Any]]:
    """Extract C string/char literals (comments skipped, escapes decoded)."""
    tokens: list[dict[str, Any]] = []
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
                break
            line += text.count("\n", i, j + 2)
            i = j + 2
            continue
        if ch not in ('"', "'"):
            i += 1
            continue
        quote = ch
        kind = "string" if quote == '"' else "char"
        start = i
        start_line = line
        i += 1
        buf = bytearray()
        closed = False
        while i < n:
            c = text[i]
            if c == quote:
                i += 1
                closed = True
                break
            if c == "\n":
                break
            if c == "\\":
                i += 1
                if i >= n:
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
                    else:
                        i += 1
                    continue
                if e == "x":
                    i += 1
                    j = i
                    while j < n and text[j] in HEX_DIGITS:
                        j += 1
                    if j > i:
                        try:
                            buf.append(int(text[i:j], 16) & 0xFF)
                        except ValueError:
                            pass
                        i = j
                    else:
                        buf.append(ord("x"))
                    continue
                if e in ("u", "U"):
                    count = 4 if e == "u" else 8
                    i += 1
                    digits = text[i:i + count]
                    if len(digits) == count and all(d in HEX_DIGITS for d in digits):
                        try:
                            buf.extend(chr(int(digits, 16)).encode("utf-8"))
                        except Exception:
                            pass
                        i += count
                    else:
                        buf.extend(e.encode("utf-8"))
                    continue
                if e in OCT_DIGITS:
                    j = i
                    cnt = 0
                    while j < n and cnt < 3 and text[j] in OCT_DIGITS:
                        j += 1
                        cnt += 1
                    try:
                        buf.append(int(text[i:j], 8) & 0xFF)
                    except ValueError:
                        pass
                    i = j
                    continue
                if e in SIMPLE_ESCAPES:
                    buf.append(SIMPLE_ESCAPES[e])
                    i += 1
                    continue
                buf.extend(e.encode("utf-8"))
                i += 1
                continue
            if ord(c) < 128:
                buf.append(ord(c))
            else:
                buf.extend(c.encode("utf-8"))
            i += 1
        end = i
        try:
            value = bytes(buf).decode("utf-8")
        except UnicodeDecodeError:
            value = bytes(buf).decode("utf-8", errors="replace")
        tokens.append(
            {
                "kind": kind,
                "line": start_line,
                "start": start,
                "end": end,
                "value": value,
                "raw": text[start:min(end, start + 120)],
                "closed": closed,
            }
        )

    merged: list[dict[str, Any]] = []
    for tok in tokens:
        if merged and tok["kind"] == "string" and merged[-1]["kind"] == "string":
            prev = merged[-1]
            gap = text[prev["end"]:tok["start"]]
            if "\n" not in gap:
                cleaned = re.sub(r"/\*.*?\*/", " ", gap, flags=re.S)
                if re.fullmatch(r"\s*", cleaned):
                    prev["value"] = prev["value"] + tok["value"]
                    prev["raw"] = text[prev["start"]:min(tok["end"], prev["start"] + 120)]
                    prev["end"] = tok["end"]
                    continue
        merged.append(dict(tok))
    return merged


def has_token(code: str, token: str) -> bool:
    return re.search(r"(?<![A-Za-z0-9_])" + re.escape(token) + r"(?![A-Za-z0-9_])", code) is not None


def find_c_function_def(code: str, name: str) -> str | None:
    """Return the body of a C function definition (comments already stripped)."""
    for m in re.finditer(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"\s*\(", code):
        i = m.end() - 1
        depth = 0
        j = i
        while j < len(code):
            c = code[j]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    j += 1
                    break
            j += 1
        while j < len(code) and code[j] in " \t\r\n":
            j += 1
        if j >= len(code) or code[j] != "{":
            continue
        start = j
        depth = 0
        k = j
        while k < len(code):
            c = code[k]
            if c in ('"', "'"):
                quote = c
                k += 1
                while k < len(code):
                    if code[k] == "\\":
                        k += 2
                        continue
                    if code[k] == quote:
                        k += 1
                        break
                    k += 1
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return code[start:k + 1]
            k += 1
    return None


def parse_c_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    expr = raw.strip()
    if not expr:
        return None
    expr = re.sub(r"\b(0[xX][0-9A-Fa-f]+|\d+)[uUlL]+\b", r"\1", expr)
    while expr.startswith("(") and expr.endswith(")"):
        expr = expr[1:-1].strip()
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return None

    def ev(node: ast.AST) -> int | None:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.UnaryOp):
            val = ev(node.operand)
            if val is None:
                return None
            if isinstance(node.op, ast.USub):
                return -val
            if isinstance(node.op, ast.UAdd):
                return val
            if isinstance(node.op, ast.Invert):
                return ~val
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
                if isinstance(node.op, ast.LShift):
                    return left << right
                if isinstance(node.op, ast.RShift):
                    return left >> right
                if isinstance(node.op, ast.BitOr):
                    return left | right
                if isinstance(node.op, ast.BitAnd):
                    return left & right
                if isinstance(node.op, ast.BitXor):
                    return left ^ right
            except Exception:
                return None
        return None

    try:
        return ev(tree)
    except Exception:
        return None


def extract_defines(comment_stripped: str) -> dict[str, str]:
    defines: dict[str, str] = {}
    for m in re.finditer(r"^\s*#\s*define\s+([A-Za-z_]\w*)\s+(.+?)\s*$", comment_stripped, re.M):
        defines[m.group(1)] = m.group(2).strip()
    return defines


def strip_cmake_comments(text: str) -> str:
    out_lines: list[str] = []
    for line in text.splitlines():
        cleaned = []
        in_quote = False
        i = 0
        while i < len(line):
            c = line[i]
            if c == "\\" and i + 1 < len(line):
                cleaned.append(c)
                cleaned.append(line[i + 1])
                i += 2
                continue
            if c == '"':
                in_quote = not in_quote
                cleaned.append(c)
                i += 1
                continue
            if c == "#" and not in_quote:
                break
            cleaned.append(c)
            i += 1
        out_lines.append("".join(cleaned))
    return "\n".join(out_lines)


def parse_cmake(path: Path) -> tuple[dict[str, list[str]] | None, list[str]]:
    text = read_text(path)
    if text is None:
        return None, ["unreadable CMakeLists.txt"]
    code = strip_cmake_comments(text)
    m = re.search(r"\bidf_component_register\s*\(", code)
    if not m:
        return None, ["idf_component_register(...) not found"]
    i = m.end() - 1
    depth = 0
    j = i
    in_quote = False
    while j < len(code):
        c = code[j]
        if c == '"' and (j == 0 or code[j - 1] != "\\"):
            in_quote = not in_quote
        elif not in_quote:
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    j += 1
                    break
        j += 1
    if depth != 0:
        return None, ["unbalanced idf_component_register(...) parentheses"]
    body = code[i + 1:j - 1]

    tokens: list[str] = []
    k = 0
    n = len(body)
    while k < n:
        c = body[k]
        if c.isspace():
            k += 1
            continue
        if c == '"':
            k += 1
            buf: list[str] = []
            while k < n:
                if body[k] == "\\" and k + 1 < n:
                    buf.append(body[k + 1])
                    k += 2
                    continue
                if body[k] == '"':
                    k += 1
                    break
                buf.append(body[k])
                k += 1
            tokens.append("".join(buf))
            continue
        start = k
        while k < n and not body[k].isspace() and body[k] not in '()#"':
            k += 1
        tokens.append(body[start:k])

    keywords = {
        "SRCS", "INCLUDE_DIRS", "PRIV_INCLUDE_DIRS", "REQUIRES", "PRIV_REQUIRES",
        "EMBED_FILES", "EMBED_TXTFILES", "LDFRAGMENTS", "KCONFIG", "KCONFIG_PROJBUILD",
        "WHOLE_ARCHIVE",
    }
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for tok in tokens:
        if tok in keywords:
            current = tok
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(tok)
    return sections, []


# ---------------------------------------------------------------------------
# ESP_PLATFORM preprocessor branch classification
# ---------------------------------------------------------------------------
HOST_VISIBLE_STATES = {"host", "both", "unknown"}
DEVICE_VISIBLE_STATES = {"device", "both", "unknown"}


def classify_esp_condition(directive: str, parent_state: str) -> tuple[str, str]:
    line = re.sub(r"\s+", " ", directive.strip())
    if not re.search(r"\bESP_PLATFORM\b", line):
        return parent_state, parent_state
    negated = False
    if re.match(r"#\s*ifndef\b", line):
        negated = True
    elif re.match(r"#\s*ifdef\b", line):
        negated = False
    else:
        if re.search(r"!\s*defined\s*(?:\(\s*ESP_PLATFORM\s*\)|\s+ESP_PLATFORM\b)", line):
            negated = True
        elif re.search(r"#\s*if\s*\(*\s*!\s*ESP_PLATFORM\b", line):
            negated = True
    if negated:
        return "host", "device"
    return "device", "host"


def analyze_esp_platform(text: str) -> dict[str, Any]:
    comment_code = strip_comments(text, blank_strings=False)
    code_only = strip_comments(text, blank_strings=True)
    comment_lines = comment_code.splitlines()
    code_lines = code_only.splitlines()
    n_lines = max(len(comment_lines), len(code_lines))

    def get_line(lines: list[str], idx: int) -> str:
        return lines[idx] if idx < len(lines) else ""

    stack: list[dict[str, Any]] = []
    current = "both"
    states: list[str] = []
    has_platform_directive = False

    for idx in range(n_lines):
        c_line = get_line(comment_lines, idx)
        stripped = c_line.strip()
        if stripped.startswith("#"):
            m = re.match(r"#\s*(if|ifdef|ifndef|elif|else|endif)\b(.*)$", stripped)
            if m:
                kw, rest = m.group(1), m.group(2)
                if kw in ("if", "ifdef", "ifndef"):
                    if re.search(r"\bESP_PLATFORM\b", stripped):
                        has_platform_directive = True
                    then_state, else_state = classify_esp_condition("#" + kw + rest, current)
                    stack.append({"parent": current, "then": then_state, "else": else_state})
                    current = then_state
                elif kw == "elif":
                    if stack:
                        frame = stack[-1]
                        if re.search(r"\bESP_PLATFORM\b", stripped):
                            has_platform_directive = True
                        then_state, else_state = classify_esp_condition("#" + kw + rest, frame["parent"])
                        frame["then"] = then_state
                        frame["else"] = else_state
                        current = then_state
                elif kw == "else":
                    if stack:
                        current = stack[-1]["else"]
                elif kw == "endif":
                    if stack:
                        current = stack.pop()["parent"]
            states.append(current)
            continue
        states.append(current)

    host_lines: list[str] = []
    device_lines: list[str] = []
    host_code_lines: list[str] = []
    device_code_lines: list[str] = []
    include_lines: list[dict[str, Any]] = []
    for idx in range(n_lines):
        state = states[idx] if idx < len(states) else "both"
        cl = get_line(comment_lines, idx)
        col = get_line(code_lines, idx)
        if state in HOST_VISIBLE_STATES:
            host_lines.append(cl)
            host_code_lines.append(col)
        else:
            host_lines.append("")
            host_code_lines.append("")
        if state in DEVICE_VISIBLE_STATES:
            device_lines.append(cl)
            device_code_lines.append(col)
        else:
            device_lines.append("")
            device_code_lines.append("")
        if re.match(r"\s*#\s*include\b", cl):
            include_lines.append({"line": idx + 1, "text": cl.strip(), "state": state})

    return {
        "has_platform_directive": has_platform_directive,
        "states": states,
        "host_text": "\n".join(host_lines),
        "device_text": "\n".join(device_lines),
        "host_code": "\n".join(host_code_lines),
        "device_code": "\n".join(device_code_lines),
        "include_lines": include_lines,
    }


# ---------------------------------------------------------------------------
# Packet layout parsing
# ---------------------------------------------------------------------------
def canonical_c_type(raw: str) -> str:
    t = re.sub(r"\s+", " ", raw.strip())
    aliases = {
        "unsigned char": "uint8_t",
        "signed char": "int8_t",
        "unsigned short": "uint16_t",
        "unsigned short int": "uint16_t",
        "short": "int16_t",
        "short int": "int16_t",
        "unsigned": "uint32_t",
        "unsigned int": "uint32_t",
        "int": "int32_t",
        "signed int": "int32_t",
        "char": "char",
        "int8_t": "int8_t",
        "uint8_t": "uint8_t",
        "int16_t": "int16_t",
        "uint16_t": "uint16_t",
        "int32_t": "int32_t",
        "uint32_t": "uint32_t",
        "int64_t": "int64_t",
        "uint64_t": "uint64_t",
    }
    return aliases.get(t, t)


def parse_packet_layout(header_text: str, constants: dict[str, int | None]) -> dict[str, Any]:
    code = strip_comments(header_text)
    errors: list[str] = []

    pack_ok = bool(re.search(r"#\s*pragma\s+pack\s*\(\s*push\s*,\s*1\s*\)", code)) or bool(
        re.search(r"__attribute__\s*\(\s*\(\s*packed\s*\)\s*\)", code)
    )
    if not pack_ok:
        errors.append("missing #pragma pack(push, 1) / __attribute__((packed)) for av_live_packet_t")

    static_assert_ok = False
    sa_matches = list(
        re.finditer(
            r"(?:_Static_assert|static_assert)\s*\(\s*sizeof\s*\(\s*av_live_packet_t\s*\)\s*==\s*([^,\)]+)",
            code,
        )
    )
    static_assert_rhs: list[str] = []
    if not sa_matches:
        errors.append("missing _Static_assert(sizeof(av_live_packet_t) == 64 / AV_LIVE_PACKET_SIZE)")
    else:
        for sm in sa_matches:
            rhs = sm.group(1).strip()
            static_assert_rhs.append(rhs)
            val = parse_c_int(rhs)
            if val is None and re.fullmatch(r"[A-Za-z_]\w*", rhs):
                val = constants.get(rhs)
            if val == EXPECTED_PACKET_SIZE:
                static_assert_ok = True
            else:
                errors.append(
                    f"static assertion sizeof(av_live_packet_t) == {rhs!r} resolves to {val}, expected 64"
                )

    parsed_fields: list[dict[str, Any]] = []
    total_size = 0
    struct_match = re.search(
        r"typedef\s+struct\s*(?:\w+\s*)?\{(.*?)\}\s*av_live_packet_t\s*;",
        code,
        re.S,
    )
    if not struct_match:
        errors.append("typedef struct { ... } av_live_packet_t not found in av_live.h")
    else:
        body = struct_match.group(1)
        body = re.sub(r"^\s*#.*$", "", body, flags=re.M)
        raw_fields: list[dict[str, Any]] = []
        for decl in body.split(";"):
            d = decl.strip()
            if not d:
                continue
            mm = re.match(
                r"^(?P<type>[A-Za-z_][A-Za-z0-9_\s]*?)\s+(?P<name>[A-Za-z_]\w*)\s*(?:\[\s*(?P<count>\d+)\s*\])?$",
                d,
            )
            if not mm:
                errors.append(f"unparsed packet field declaration: {d!r}")
                continue
            raw_type = mm.group("type").strip()
            ctype = canonical_c_type(raw_type)
            name = mm.group("name")
            count = int(mm.group("count")) if mm.group("count") else 1
            if ctype not in TYPE_SIZES:
                errors.append(f"unsupported packet field type {raw_type!r} for {name}")
                continue
            raw_fields.append(
                {
                    "name": name,
                    "type": ctype,
                    "raw_type": raw_type,
                    "count": count,
                    "size": TYPE_SIZES[ctype] * count,
                }
            )
        offset = 0
        for field in raw_fields:
            item = dict(field)
            item["offset"] = offset
            parsed_fields.append(item)
            offset += item["size"]
        total_size = offset

        if len(parsed_fields) != len(EXPECTED_PACKET_FIELDS):
            errors.append(
                f"packet field count {len(parsed_fields)} != expected {len(EXPECTED_PACKET_FIELDS)}"
            )
        for idx in range(max(len(parsed_fields), len(EXPECTED_PACKET_FIELDS))):
            got = parsed_fields[idx] if idx < len(parsed_fields) else None
            exp = EXPECTED_PACKET_FIELDS[idx] if idx < len(EXPECTED_PACKET_FIELDS) else None
            if got is None and exp is not None:
                errors.append(f"missing packet field {exp['name']!r} (expected offset {exp['offset']})")
                continue
            if exp is None and got is not None:
                errors.append(f"unexpected extra packet field {got['name']!r} at offset {got['offset']}")
                continue
            assert got is not None and exp is not None
            if got["name"] != exp["name"] or got["type"] != exp["type"] or got["count"] != exp["count"]:
                errors.append(
                    f"packet field #{idx} mismatch: got {got['name']} {got['type']}[{got['count']}], "
                    f"expected {exp['name']} {exp['type']}[{exp['count']}]"
                )
            if got["offset"] != exp["offset"] or got["size"] != exp["size"]:
                errors.append(
                    f"packet field {got['name']} offset/size {got['offset']}/{got['size']} != "
                    f"expected {exp['offset']}/{exp['size']}"
                )
        if total_size != EXPECTED_PACKET_TOTAL or total_size != EXPECTED_PACKET_SIZE:
            errors.append(
                f"av_live_packet_t total size {total_size} != {EXPECTED_PACKET_TOTAL} (Python format)"
            )

    python_size = struct.calcsize(PACKET_FORMAT)
    if python_size != EXPECTED_PACKET_SIZE:
        errors.append(f"Python packet format {PACKET_FORMAT} size {python_size} != 64")

    fields_match = not errors or all(
        e.startswith("missing #pragma") or e.startswith("missing _Static_assert") or e.startswith("static assertion")
        for e in errors
    )
    layout_errors = [e for e in errors if "field" in e.lower() or "size" in e.lower() or "offset" in e.lower() or "struct" in e.lower()]
    fields_match = not layout_errors and total_size == EXPECTED_PACKET_SIZE

    return {
        "python_format": PACKET_FORMAT,
        "python_size": python_size,
        "expected_total_size": EXPECTED_PACKET_SIZE,
        "total_size": total_size,
        "fields_match": fields_match,
        "pack_ok": pack_ok,
        "static_assert_ok": static_assert_ok,
        "static_assert_rhs": static_assert_rhs,
        "parsed_fields": parsed_fields,
        "expected_fields": EXPECTED_PACKET_FIELDS,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
def make_check(
    check_id: str,
    category: str,
    status: str,
    detail: str,
    *,
    missing: bool | None = None,
    **extra: Any,
) -> dict[str, Any]:
    status = status.upper()
    if missing is None:
        missing = status == "PENDING"
    item: dict[str, Any] = {
        "id": check_id,
        "category": category,
        "status": status,
        "ok": status == "PASS",
        "missing": bool(missing),
        "detail": detail,
    }
    item.update(extra)
    return item


def check_av_live_h(project: Path, runtime: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    hdr = runtime / "av_live.h"
    display = rel_path(hdr, project)
    packet_info: dict[str, Any] = {
        "python_format": PACKET_FORMAT,
        "python_size": struct.calcsize(PACKET_FORMAT),
        "expected_total_size": EXPECTED_PACKET_SIZE,
        "total_size": None,
        "fields_match": False,
        "pack_ok": False,
        "static_assert_ok": False,
        "parsed_fields": [],
        "expected_fields": EXPECTED_PACKET_FIELDS,
        "errors": [],
    }
    if not hdr.is_file():
        missing_detail = f"MISSING: {display}"
        checks.append(make_check("av_live_h_file", "live_contract", "PENDING", missing_detail))
        checks.append(make_check("av_live_h_constants", "live_contract", "PENDING", missing_detail))
        checks.append(make_check("av_live_h_packet_layout", "live_contract", "PENDING", missing_detail))
        return checks, packet_info

    checks.append(make_check("av_live_h_file", "live_contract", "PASS", f"{display} present"))

    text = read_text(hdr)
    if text is None:
        detail = f"{display} exists but could not be read"
        checks.append(make_check("av_live_h_constants", "live_contract", "FAIL", detail, missing=False))
        checks.append(make_check("av_live_h_packet_layout", "live_contract", "FAIL", detail, missing=False))
        return checks, packet_info

    code = strip_comments(text)
    defines = extract_defines(code)
    constants_report: dict[str, Any] = {}
    missing_defs: list[str] = []
    wrong_defs: list[str] = []
    constants_values: dict[str, int | None] = {}
    for name, expected in LIVE_CONSTANTS.items():
        raw = defines.get(name)
        value = parse_c_int(raw) if raw is not None else None
        constants_values[name] = value
        constants_report[name] = {
            "expected": expected,
            "raw": raw,
            "value": value,
            "ok": value == expected,
        }
        if raw is None:
            missing_defs.append(name)
        elif value != expected:
            wrong_defs.append(f"{name}={raw!r} -> {value} (expected {expected})")
    if missing_defs or wrong_defs:
        parts = []
        if missing_defs:
            parts.append("missing defines: " + ", ".join(missing_defs))
        if wrong_defs:
            parts.append("wrong values: " + "; ".join(wrong_defs))
        checks.append(
            make_check(
                "av_live_h_constants",
                "live_contract",
                "FAIL",
                f"{display}: " + " | ".join(parts),
                missing=False,
                constants=constants_report,
            )
        )
    else:
        checks.append(
            make_check(
                "av_live_h_constants",
                "live_contract",
                "PASS",
                f"{display}: AV_LIVE_PACKET_SIZE=64, AV_LIVE_SERVICE_ID=0x2001, "
                "AV_LIVE_METHOD_ID=1, AV_LIVE_STALE_TICKS=450",
                constants=constants_report,
            )
        )

    layout = parse_packet_layout(text, constants_values)
    packet_info.update(layout)
    if layout["errors"]:
        checks.append(
            make_check(
                "av_live_h_packet_layout",
                "live_contract",
                "FAIL",
                f"{display}: " + "; ".join(layout["errors"]),
                missing=False,
                total_size=layout["total_size"],
                errors=layout["errors"],
            )
        )
    else:
        checks.append(
            make_check(
                "av_live_h_packet_layout",
                "live_contract",
                "PASS",
                f"{display}: packed av_live_packet_t={layout['total_size']} bytes, "
                f"{len(layout['parsed_fields'])} fields/offsets match Python {PACKET_FORMAT} "
                f"({struct.calcsize(PACKET_FORMAT)} bytes), _Static_assert sizeof==64 present",
                total_size=layout["total_size"],
            )
        )
    return checks, packet_info


def check_av_live_c(project: Path, runtime: Path) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    path = runtime / "av_live.c"
    display = rel_path(path, project)
    if not path.is_file():
        detail = f"MISSING: {display}"
        checks.append(make_check("av_live_c_file", "live_contract", "PENDING", detail))
        checks.append(make_check("av_live_c_functions", "live_contract", "PENDING", detail))
        checks.append(make_check("av_live_c_device_host_split", "live_contract", "PENDING", detail))
        return checks
    checks.append(make_check("av_live_c_file", "live_contract", "PASS", f"{display} present"))

    text = read_text(path)
    if text is None:
        detail = f"{display} exists but could not be read"
        checks.append(make_check("av_live_c_functions", "live_contract", "FAIL", detail, missing=False))
        checks.append(make_check("av_live_c_device_host_split", "live_contract", "FAIL", detail, missing=False))
        return checks

    code = strip_comments(text)
    missing_fns = [name for name in AV_LIVE_FUNCTIONS if find_c_function_def(code, name) is None]
    if missing_fns:
        checks.append(
            make_check(
                "av_live_c_functions",
                "live_contract",
                "FAIL",
                f"{display}: missing function definition(s): {', '.join(missing_fns)}",
                missing=False,
                missing_functions=missing_fns,
            )
        )
    else:
        checks.append(
            make_check(
                "av_live_c_functions",
                "live_contract",
                "PASS",
                f"{display}: defines {', '.join(AV_LIVE_FUNCTIONS)}",
            )
        )

    analysis = analyze_esp_platform(text)
    issues: list[str] = []
    if not analysis["has_platform_directive"]:
        issues.append("missing #if defined(ESP_PLATFORM) device/host split")
    reg_device = has_token(analysis["device_code"], "esp_iris_rpc_register")
    reg_host = has_token(analysis["host_code"], "esp_iris_rpc_register")
    if not reg_device:
        issues.append("esp_iris_rpc_register not found in ESP_PLATFORM device branch")
    if reg_host:
        issues.append("esp_iris_rpc_register referenced in host-visible code")
    bad_includes = [
        inc
        for inc in analysis["include_lines"]
        if "esp_iris" in inc["text"] and inc["state"] in HOST_VISIBLE_STATES
    ]
    if bad_includes:
        issues.append(
            "host-visible code includes esp_iris (line(s) "
            + ", ".join(str(i["line"]) for i in bad_includes)
            + ")"
        )
    host_esp_tokens = sorted(set(re.findall(r"\besp_iris\w*", analysis["host_code"])))
    if host_esp_tokens:
        issues.append("host-visible code references esp_iris token(s): " + ", ".join(host_esp_tokens))

    if issues:
        checks.append(
            make_check(
                "av_live_c_device_host_split",
                "live_contract",
                "FAIL",
                f"{display}: " + "; ".join(issues),
                missing=False,
                issues=issues,
            )
        )
    else:
        checks.append(
            make_check(
                "av_live_c_device_host_split",
                "live_contract",
                "PASS",
                f"{display}: ESP_PLATFORM device branch registers esp_iris_rpc_register; "
                "host-visible branch has no esp_iris include/reference",
            )
        )
    return checks


def check_av_hw_c(project: Path, runtime: Path) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    path = runtime / "av_hw.c"
    display = rel_path(path, project)
    if not path.is_file():
        detail = f"MISSING: {display}"
        checks.append(make_check("av_hw_c_file", "live_contract", "PENDING", detail))
        checks.append(make_check("av_hw_c_functions", "live_contract", "PENDING", detail))
        checks.append(make_check("av_hw_c_host_isolation", "live_contract", "PENDING", detail))
        return checks
    checks.append(make_check("av_hw_c_file", "live_contract", "PASS", f"{display} present"))

    text = read_text(path)
    if text is None:
        detail = f"{display} exists but could not be read"
        checks.append(make_check("av_hw_c_functions", "live_contract", "FAIL", detail, missing=False))
        checks.append(make_check("av_hw_c_host_isolation", "live_contract", "FAIL", detail, missing=False))
        return checks

    code = strip_comments(text)
    missing_fns = [name for name in AV_HW_FUNCTIONS if find_c_function_def(code, name) is None]
    if missing_fns:
        checks.append(
            make_check(
                "av_hw_c_functions",
                "live_contract",
                "FAIL",
                f"{display}: missing function definition(s): {', '.join(missing_fns)}",
                missing=False,
                missing_functions=missing_fns,
            )
        )
    else:
        checks.append(
            make_check(
                "av_hw_c_functions",
                "live_contract",
                "PASS",
                f"{display}: defines {', '.join(AV_HW_FUNCTIONS)}",
            )
        )

    analysis = analyze_esp_platform(text)
    issues: list[str] = []
    host_board_tokens = sorted(set(re.findall(r"\braylib_lite_example_board\w*", analysis["host_code"])))
    bad_includes = [
        inc
        for inc in analysis["include_lines"]
        if "raylib_lite_example_board" in inc["text"] and inc["state"] in HOST_VISIBLE_STATES
    ]
    if host_board_tokens:
        issues.append("host-visible code references board symbol(s): " + ", ".join(host_board_tokens))
    if bad_includes:
        issues.append(
            "host-visible code includes board header (line(s) "
            + ", ".join(str(i["line"]) for i in bad_includes)
            + ")"
        )
    device_board_tokens = sorted(set(re.findall(r"\braylib_lite_example_board\w*", analysis["device_code"])))
    missing_device_hooks = [
        name
        for name in ("raylib_lite_example_board_haptic_init", "raylib_lite_example_board_haptic_set")
        if name not in device_board_tokens
    ]
    if missing_device_hooks:
        issues.append(
            "device branch missing board haptic hook(s): " + ", ".join(missing_device_hooks)
        )

    if issues:
        checks.append(
            make_check(
                "av_hw_c_host_isolation",
                "live_contract",
                "FAIL",
                f"{display}: " + "; ".join(issues),
                missing=False,
                issues=issues,
            )
        )
    else:
        checks.append(
            make_check(
                "av_hw_c_host_isolation",
                "live_contract",
                "PASS",
                f"{display}: host-visible code has no raylib_lite_example_board symbols; "
                "device branch uses raylib_lite_example_board_haptic_init/set",
            )
        )
    return checks


def check_ui_state(project: Path, runtime: Path) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    hdr = runtime / "av_ui_state.h"
    src = runtime / "av_ui_state.c"
    hdr_display = rel_path(hdr, project)
    src_display = rel_path(src, project)

    if not hdr.is_file():
        checks.append(
            make_check(
                "av_ui_state_live_field",
                "live_contract",
                "PENDING",
                f"MISSING: {hdr_display}",
            )
        )
    else:
        text = read_text(hdr)
        if text is None:
            checks.append(
                make_check("av_ui_state_live_field", "live_contract", "FAIL", f"{hdr_display} unreadable", missing=False)
            )
        else:
            code = strip_comments(text)
            sm = re.search(r"typedef\s+struct\s*(?:\w+\s*)?\{(.*?)\}\s*av_ui_state_t\s*;", code, re.S)
            has_live = bool(sm and re.search(r"\bbool\s+live\s*;", sm.group(1)))
            if has_live:
                checks.append(
                    make_check(
                        "av_ui_state_live_field",
                        "live_contract",
                        "PASS",
                        f"{hdr_display}: av_ui_state_t contains `bool live;`",
                    )
                )
            else:
                detail = (
                    f"{hdr_display}: `bool live;` missing from av_ui_state_t"
                    if sm
                    else f"{hdr_display}: typedef struct ... av_ui_state_t not found"
                )
                checks.append(
                    make_check("av_ui_state_live_field", "live_contract", "FAIL", detail, missing=False)
                )

    if not src.is_file():
        checks.append(
            make_check(
                "av_ui_state_live_init",
                "live_contract",
                "PENDING",
                f"MISSING: {src_display}",
            )
        )
    else:
        text = read_text(src)
        if text is None:
            checks.append(
                make_check("av_ui_state_live_init", "live_contract", "FAIL", f"{src_display} unreadable", missing=False)
            )
        else:
            code = strip_comments(text)
            body = find_c_function_def(code, "av_ui_state_init")
            if body is None:
                checks.append(
                    make_check(
                        "av_ui_state_live_init",
                        "live_contract",
                        "FAIL",
                        f"{src_display}: av_ui_state_init definition not found",
                        missing=False,
                    )
                )
            else:
                sets_false = bool(re.search(r"(?:->|\.)?\s*\blive\s*=\s*false\s*;", body))
                sets_true = bool(re.search(r"(?:->|\.)?\s*\blive\s*=\s*true\s*;", body))
                if sets_false and not sets_true:
                    checks.append(
                        make_check(
                            "av_ui_state_live_init",
                            "live_contract",
                            "PASS",
                            f"{src_display}: av_ui_state_init sets ui->live = false",
                        )
                    )
                else:
                    checks.append(
                        make_check(
                            "av_ui_state_live_init",
                            "live_contract",
                            "FAIL",
                            f"{src_display}: av_ui_state_init must set ui->live = false "
                            f"(found false={sets_false}, true={sets_true})",
                            missing=False,
                        )
                    )
    return checks


def check_runtime(project: Path, runtime: Path) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    path = runtime / "app_game_runtime.c"
    display = rel_path(path, project)
    missing_detail = f"MISSING: {display}"
    if not path.is_file():
        for cid in ("runtime_symbols", "runtime_live_literal", "runtime_demo_literal"):
            checks.append(make_check(cid, "runtime", "PENDING", missing_detail))
        return checks

    text = read_text(path)
    if text is None:
        for cid in ("runtime_symbols", "runtime_live_literal", "runtime_demo_literal"):
            checks.append(make_check(cid, "runtime", "FAIL", f"{display} unreadable", missing=False))
        return checks

    code_only = strip_comments(text, blank_strings=True)
    found_symbols: dict[str, bool] = {}
    for name in RUNTIME_REQUIRED_SYMBOLS:
        found_symbols[name] = has_token(code_only, name)
    imu_found = any(has_token(code_only, tok) for tok in RUNTIME_IMU_TOKENS) or ("IMU" in code_only)
    found_symbols["IMU"] = imu_found
    missing_symbols = [name for name, ok in found_symbols.items() if not ok]
    present_count = sum(1 for ok in found_symbols.values() if ok)
    total_required = len(found_symbols)
    if present_count == 0:
        checks.append(
            make_check(
                "runtime_symbols",
                "runtime",
                "PENDING",
                f"MISSING: {display} has none of the v0.6 integration symbols "
                f"({', '.join(found_symbols)})",
                symbols=found_symbols,
            )
        )
    elif missing_symbols:
        checks.append(
            make_check(
                "runtime_symbols",
                "runtime",
                "FAIL",
                f"{display}: partial v0.6 integration; missing symbols: {', '.join(missing_symbols)}",
                missing=False,
                symbols=found_symbols,
            )
        )
    else:
        checks.append(
            make_check(
                "runtime_symbols",
                "runtime",
                "PASS",
                f"{display}: contains {', '.join(found_symbols)}",
                symbols=found_symbols,
            )
        )

    violations: list[dict[str, Any]] = []
    for lit in scan_c_literals(text):
        if lit["kind"] == "string" and LIVE_WORD_RE.search(lit["value"]):
            violations.append(
                {
                    "kind": "string_literal",
                    "line": lit["line"],
                    "snippet": lit["raw"],
                }
            )
    for m in re.finditer(r"(?<![A-Za-z0-9_])LIVE(?![A-Za-z0-9_])", code_only):
        line_no = code_only.count("\n", 0, m.start()) + 1
        line_start = code_only.rfind("\n", 0, m.start()) + 1
        line_end = code_only.find("\n", m.start())
        snippet = code_only[line_start:line_end if line_end >= 0 else len(code_only)].strip()
        violations.append(
            {
                "kind": "code_token",
                "line": line_no,
                "snippet": snippet[:120],
            }
        )
    if violations:
        desc = "; ".join(
            f"{v['kind']} line {v['line']}: {v['snippet']}" for v in violations[:8]
        )
        checks.append(
            make_check(
                "runtime_live_literal",
                "runtime",
                "FAIL",
                f"{display}: forbidden uppercase LIVE literal/standalone word found "
                f"(verify_firmware.py LIVE literal risk): {desc}",
                missing=False,
                violations=violations,
            )
        )
    else:
        checks.append(
            make_check(
                "runtime_live_literal",
                "runtime",
                "PASS",
                f"{display}: no uppercase LIVE string literal or standalone word in code "
                "(comments and string contents excluded as appropriate)",
            )
        )

    demo_found = any(
        lit["kind"] == "string" and DEMO_WORD_RE.search(lit["value"])
        for lit in scan_c_literals(text)
    )
    if demo_found:
        checks.append(
            make_check(
                "runtime_demo_literal",
                "runtime",
                "PASS",
                f"{display}: preserves uppercase DEMO string literal (verify_firmware.py contract)",
            )
        )
    else:
        checks.append(
            make_check(
                "runtime_demo_literal",
                "runtime",
                "FAIL",
                f"{display}: uppercase DEMO string literal missing (verify_firmware.py runtime_contract would fail)",
                missing=False,
            )
        )
    return checks


def check_cmake(project: Path, runtime: Path) -> list[dict[str, Any]]:
    path = runtime / "CMakeLists.txt"
    display = rel_path(path, project)
    if not path.is_file():
        return [make_check("cmake_srcs_deps", "build_manifest", "PENDING", f"MISSING: {display}")]
    sections, errors = parse_cmake(path)
    if sections is None:
        return [
            make_check(
                "cmake_srcs_deps",
                "build_manifest",
                "FAIL",
                f"{display}: " + "; ".join(errors),
                missing=False,
            )
        ]
    srcs = sections.get("SRCS", [])
    deps = sections.get("REQUIRES", []) + sections.get("PRIV_REQUIRES", [])
    missing_srcs = [name for name in CMAKELISTS_REQUIRED_SRCS if name not in srcs]
    missing_deps = [name for name in CMAKELISTS_REQUIRED_DEPS if name not in deps]
    new_present = (
        sum(1 for name in CMAKELISTS_REQUIRED_SRCS if name in srcs)
        + (1 if "esp_iris" in deps else 0)
    )
    missing_all = [f"SRCS {s}" for s in missing_srcs] + [f"dep {d}" for d in missing_deps]
    info = {
        "srcs_present": [s for s in CMAKELISTS_REQUIRED_SRCS if s in srcs],
        "deps_present": [d for d in CMAKELISTS_REQUIRED_DEPS if d in deps],
        "missing_srcs": missing_srcs,
        "missing_deps": missing_deps,
    }
    if not missing_srcs and not missing_deps:
        return [
            make_check(
                "cmake_srcs_deps",
                "build_manifest",
                "PASS",
                f"{display}: SRCS has av_live.c, av_hw.c; deps include esp_iris, nvs_flash, examples_common",
                **info,
            )
        ]
    if new_present == 0:
        return [
            make_check(
                "cmake_srcs_deps",
                "build_manifest",
                "PENDING",
                f"MISSING: {display} has none of the v0.6 SRCS/deps additions "
                f"({', '.join(missing_all)})",
                **info,
            )
        ]
    return [
        make_check(
            "cmake_srcs_deps",
            "build_manifest",
            "FAIL",
            f"{display}: partial v0.6 CMake update; missing {', '.join(missing_all)}",
            missing=False,
            **info,
        )
    ]


def check_game_sim(project: Path, runtime: Path) -> list[dict[str, Any]]:
    path = project / "game.sim.json"
    display = rel_path(path, project)
    if not path.is_file():
        return [make_check("game_sim_sources", "build_manifest", "PENDING", f"MISSING: {display}")]
    text = read_text(path)
    if text is None:
        return [
            make_check("game_sim_sources", "build_manifest", "FAIL", f"{display} unreadable", missing=False)
        ]
    try:
        data = json.loads(text)
    except ValueError as exc:
        return [
            make_check("game_sim_sources", "build_manifest", "FAIL", f"{display}: invalid JSON: {exc}", missing=False)
        ]
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        return [
            make_check(
                "game_sim_sources",
                "build_manifest",
                "FAIL",
                f"{display}: expected object with a sources list",
                missing=False,
            )
        ]
    if data.get("schema") != "raylib-lite-game-sim/v1":
        return [
            make_check(
                "game_sim_sources",
                "build_manifest",
                "FAIL",
                f"{display}: schema={data.get('schema')!r}, expected 'raylib-lite-game-sim/v1'",
                missing=False,
            )
        ]
    sources = []
    for item in data["sources"]:
        if isinstance(item, str):
            sources.append(item.replace("\\", "/").lstrip("./"))
    missing_required = [s for s in GAME_SIM_REQUIRED_SOURCES if s not in sources]
    missing_files = [s for s in sources if not (project / s).is_file()]
    known_new = {Path(s).name for s in GAME_SIM_REQUIRED_SOURCES}
    missing_new_sources = [s for s in missing_files if Path(s).name in known_new]
    other_missing_sources = [s for s in missing_files if s not in missing_new_sources]

    info = {
        "sources": sources,
        "missing_required": missing_required,
        "missing_source_files": missing_files,
    }
    if missing_required:
        if len(missing_required) == len(GAME_SIM_REQUIRED_SOURCES):
            return [
                make_check(
                    "game_sim_sources",
                    "build_manifest",
                    "PENDING",
                    f"MISSING: {display} does not list "
                    + ", ".join(GAME_SIM_REQUIRED_SOURCES),
                    **info,
                )
            ]
        return [
            make_check(
                "game_sim_sources",
                "build_manifest",
                "FAIL",
                f"{display}: partial v0.6 sources list; missing " + ", ".join(missing_required),
                missing=False,
                **info,
            )
        ]
    if other_missing_sources:
        return [
            make_check(
                "game_sim_sources",
                "build_manifest",
                "FAIL",
                f"{display}: referenced source file(s) missing on disk: "
                + ", ".join(other_missing_sources),
                missing=False,
                **info,
            )
        ]
    if missing_new_sources:
        return [
            make_check(
                "game_sim_sources",
                "build_manifest",
                "PENDING",
                f"MISSING: source file(s) listed in {display} not landed yet: "
                + ", ".join(missing_new_sources),
                **info,
            )
        ]
    return [
        make_check(
            "game_sim_sources",
            "build_manifest",
            "PASS",
            f"{display}: lists av_live.c and av_hw.c; all {len(sources)} sources exist",
            **info,
        )
    ]


def check_screens(project: Path, runtime: Path) -> list[dict[str, Any]]:
    per_screen: dict[str, Any] = {}
    all_complete = True
    any_landed = False
    issues: list[str] = []
    for name in SCREEN_FILES:
        path = runtime / name
        if not path.is_file():
            per_screen[name] = {"state": "missing", "file": False}
            all_complete = False
            issues.append(f"{name}: MISSING file")
            continue
        text = read_text(path)
        if text is None:
            per_screen[name] = {"state": "missing", "file": True, "error": "unreadable"}
            all_complete = False
            issues.append(f"{name}: unreadable")
            continue
        literals = scan_c_literals(text)
        has_live_literal = any(
            lit["kind"] == "string" and LIVE_WORD_RE.search(lit["value"]) for lit in literals
        )
        has_demo_literal = any(
            lit["kind"] == "string" and DEMO_WORD_RE.search(lit["value"]) for lit in literals
        )
        code_only = strip_comments(text, blank_strings=True)
        has_live_logic = bool(re.search(r"(?<![A-Za-z0-9_])live(?![A-Za-z0-9_])", code_only))
        has_live_field_access = bool(re.search(r"(?:->|\.)\s*live\b", code_only))
        if has_live_literal or has_live_logic:
            any_landed = True
        entry = {
            "file": True,
            "has_live_literal": has_live_literal,
            "has_live_logic": has_live_logic,
            "has_live_field_access": has_live_field_access,
            "has_demo_literal": has_demo_literal,
        }
        if has_live_literal and has_live_logic and has_demo_literal:
            entry["state"] = "complete"
        elif not has_live_literal and not has_live_logic:
            entry["state"] = "absent"
            all_complete = False
            issues.append(f"{name}: no LIVE literal / live logic yet")
        else:
            entry["state"] = "partial"
            all_complete = False
            missing_bits = []
            if not has_live_literal:
                missing_bits.append('"LIVE" literal')
            if not has_live_logic:
                missing_bits.append("ui->live/live logic")
            if not has_demo_literal:
                missing_bits.append('"DEMO" fallback literal')
            issues.append(f"{name}: partial topbar update (missing {', '.join(missing_bits)})")
        per_screen[name] = entry

    if all_complete:
        return [
            make_check(
                "screens_topbar_live",
                "ui_topbar",
                "PASS",
                "all 4 screens contain LIVE literal + live-state logic + DEMO fallback: "
                + ", ".join(SCREEN_FILES),
                screens=per_screen,
            )
        ]
    if not any_landed:
        return [
            make_check(
                "screens_topbar_live",
                "ui_topbar",
                "PENDING",
                "MISSING: none of the 4 screen files have D3 LIVE topbar logic yet",
                screens=per_screen,
            )
        ]
    return [
        make_check(
            "screens_topbar_live",
            "ui_topbar",
            "FAIL",
            "partial/incomplete D3 topbar update: " + "; ".join(issues),
            missing=False,
            screens=per_screen,
        )
    ]


def check_entries(repo_root: Path) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    for check_id, rel in INTEGRATION_ENTRY_FILES:
        path = repo_root / rel
        if not path.is_file():
            checks.append(
                make_check(check_id, "integration_entries", "PENDING", f"MISSING: {rel}", path=rel)
            )
        else:
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            if size <= 0:
                checks.append(
                    make_check(
                        check_id,
                        "integration_entries",
                        "PENDING",
                        f"MISSING: {rel} exists but is empty",
                        path=rel,
                    )
                )
            else:
                checks.append(
                    make_check(
                        check_id,
                        "integration_entries",
                        "PASS",
                        f"{rel} present ({size} bytes)",
                        path=rel,
                    )
                )
    return checks


def check_ui_assets(repo_root: Path, project: Path, timeout: float) -> tuple[dict[str, Any], dict[str, Any]]:
    script = repo_root / "tools" / "verify_ui_assets.py"
    runtime_dir = project / "components" / "app_game_runtime"
    info: dict[str, Any] = {
        "script": str(script),
        "script_present": script.is_file(),
        "runtime_dir": str(runtime_dir),
        "exit_code": None,
        "summary": None,
    }
    if not script.is_file():
        return (
            make_check(
                "ui_assets_audit",
                "ui_assets",
                "PENDING",
                f"MISSING: {rel_path(script, repo_root)}",
            ),
            info,
        )
    if not runtime_dir.is_dir():
        return (
            make_check(
                "ui_assets_audit",
                "ui_assets",
                "PENDING",
                f"MISSING: runtime dir {runtime_dir}",
            ),
            info,
        )
    tmp_out = make_temp_dir("verify_v06_uia_")
    cmd = [
        sys.executable,
        str(script),
        "--root", str(repo_root),
        "--runtime-dir", str(runtime_dir),
        "--out", str(tmp_out),
        "--json",
    ]
    info["command"] = cmd
    info["out_dir_temp"] = str(tmp_out)
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    try:
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(repo_root),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=max(1.0, float(timeout)),
            )
        except subprocess.TimeoutExpired:
            return (
                make_check(
                    "ui_assets_audit",
                    "ui_assets",
                    "FAIL",
                    f"verify_ui_assets.py timed out after {timeout}s",
                    missing=False,
                ),
                info,
            )
        except OSError as exc:
            return (
                make_check(
                    "ui_assets_audit",
                    "ui_assets",
                    "FAIL",
                    f"verify_ui_assets.py failed to start: {exc}",
                    missing=False,
                ),
                info,
            )
        rc = proc.returncode
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        info["exit_code"] = rc
        parsed: dict[str, Any] | None = None
        try:
            loaded = json.loads(stdout)
            if isinstance(loaded, dict):
                parsed = loaded
        except ValueError:
            left = stdout.find("{")
            right = stdout.rfind("}")
            if left >= 0 and right > left:
                try:
                    loaded = json.loads(stdout[left:right + 1])
                    if isinstance(loaded, dict):
                        parsed = loaded
                except ValueError:
                    parsed = None
        if parsed is not None:
            summary = parsed.get("summary")
            if isinstance(summary, dict):
                info["summary"] = {
                    key: summary.get(key)
                    for key in (
                        "status",
                        "exit_code",
                        "errors",
                        "warnings",
                        "infos",
                        "whitelist_violations",
                        "font_missing",
                        "contrast_error_pairs",
                        "contrast_warn_pairs",
                        "cjk_size_warnings",
                        "settings_consistency_ok",
                    )
                    if key in summary
                }
                info["error_categories"] = summary.get("error_categories")
            errors_list = parsed.get("errors")
            if isinstance(errors_list, list):
                info["error_count_from_list"] = len(errors_list)
                info["first_errors"] = [
                    {
                        "code": e.get("code"),
                        "severity": e.get("severity"),
                        "category": e.get("category"),
                        "message": e.get("message"),
                    }
                    for e in errors_list[:8]
                    if isinstance(e, dict)
                ]
        summary = info.get("summary") or {}
        errors_count = summary.get("errors")
        if errors_count is None:
            errors_count = info.get("error_count_from_list")
        info["errors_count"] = errors_count
        if rc != 0:
            detail = (
                f"verify_ui_assets.py exit={rc}, errors={errors_count}, "
                f"status={summary.get('status')}; "
                f"stderr tail={stderr.strip()[-300:] or '(none)'}"
            )
            return (
                make_check(
                    "ui_assets_audit",
                    "ui_assets",
                    "FAIL",
                    detail,
                    missing=False,
                    exit_code=rc,
                    summary=summary,
                ),
                info,
            )
        if parsed is None:
            return (
                make_check(
                    "ui_assets_audit",
                    "ui_assets",
                    "FAIL",
                    f"verify_ui_assets.py exit=0 but JSON output unparseable; "
                    f"stdout tail={stdout.strip()[-300:] or '(empty)'}",
                    missing=False,
                    exit_code=rc,
                ),
                info,
            )
        if errors_count != 0:
            return (
                make_check(
                    "ui_assets_audit",
                    "ui_assets",
                    "FAIL",
                    f"verify_ui_assets.py exit=0 but errors={errors_count} (expected 0 ERROR); "
                    f"status={summary.get('status')}",
                    missing=False,
                    exit_code=rc,
                    summary=summary,
                ),
                info,
            )
        return (
            make_check(
                "ui_assets_audit",
                "ui_assets",
                "PASS",
                f"verify_ui_assets.py exit=0, errors=0, warnings={summary.get('warnings')}, "
                f"whitelist_violations={summary.get('whitelist_violations')}, "
                f"font_missing={summary.get('font_missing')}, "
                f"contrast_error_pairs={summary.get('contrast_error_pairs')} "
                "(output written to temp dir only)",
                exit_code=rc,
                summary=summary,
            ),
            info,
        )
    finally:
        shutil.rmtree(tmp_out, ignore_errors=True)


# ---------------------------------------------------------------------------
# Report assembly / outputs
# ---------------------------------------------------------------------------
def write_outputs(report: dict[str, Any], out_dir: Path) -> dict[str, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "static-contract.json"
    md_path = out_dir / "static-contract.md"
    log_path = out_dir / "static-contract.log"
    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    md_path.write_text(build_markdown(report), encoding="utf-8", newline="\n")
    log_path.write_text(build_log(report), encoding="utf-8", newline="\n")
    return {"json": str(json_path), "md": str(md_path), "log": str(log_path)}


def build_log(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        f"generated_at: {report['generated_at']}",
        f"tool: {report['tool']} v{report['tool_version']}",
        f"repo_root: {report['paths']['repo_root']}",
        f"project: {report['paths']['project']}",
        f"runtime_dir: {report['paths']['runtime_dir']}",
        f"strict: {str(report['mode']['strict']).lower()}",
        f"status: {s['status']} ok={str(s['ok']).lower()} strict_ok={str(s['strict_ok']).lower()} "
        f"exit_code={s['exit_code']} passed={s['passed']} failed={s['failed']} pending={s['pending']} total={s['total']}",
        "",
    ]
    for c in report["checks"]:
        lines.append(f"[{c['status']}] {c['id']} ({c['category']}): {c['detail']}")
    lines.append("")
    if report.get("pending"):
        lines.append("PENDING:")
        for c in report["pending"]:
            lines.append(f"  - {c['id']}: {c['detail']}")
    if report.get("failures"):
        lines.append("FAILURES:")
        for c in report["failures"]:
            lines.append(f"  - {c['id']}: {c['detail']}")
    lines.append("")
    lines.append("Note: static-only; no build/host-sim/device/flash/restart operations performed.")
    return "\n".join(lines) + "\n"


def build_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    paths = report["paths"]
    lines = [
        "# Token Dial v0.6 Static Contracts Report",
        "",
        f"- Generated: `{report['generated_at']}`",
        f"- Tool: `{report['tool']}` v{report['tool_version']} (Python stdlib only; static-only)",
        f"- Repo root: `{paths['repo_root']}`",
        f"- Firmware project: `{paths['project']}`",
        f"- Runtime dir: `{paths['runtime_dir']}`",
        f"- Strict mode: `{str(report['mode']['strict']).lower()}`",
        f"- Overall: **{s['status'].upper()}** "
        f"(ok={str(s['ok']).lower()}, strict_ok={str(s['strict_ok']).lower()}, exit_code={s['exit_code']})",
        f"- Checks: PASS={s['passed']}, FAIL={s['failed']}, PENDING={s['pending']}, total={s['total']}",
        "",
        "## Checks",
        "",
        "| ID | Category | Status | Detail |",
        "| --- | --- | --- | --- |",
    ]
    for c in report["checks"]:
        detail = str(c.get("detail", "")).replace("|", "\\|").replace("\n", " ")
        if len(detail) > 520:
            detail = detail[:520] + "…"
        lines.append(f"| `{c['id']}` | {c['category']} | **{c['status']}** | {detail} |")

    packet = report.get("live_packet") or {}
    if packet.get("parsed_fields"):
        lines += [
            "",
            "## Live packet layout",
            "",
            f"- Python format: `{packet.get('python_format')}` "
            f"(calcsize={packet.get('python_size')}, expected total={packet.get('expected_total_size')})",
            f"- Parsed C struct total: `{packet.get('total_size')}`, fields_match=`{packet.get('fields_match')}`, "
            f"pack_ok=`{packet.get('pack_ok')}`, static_assert_ok=`{packet.get('static_assert_ok')}`",
            "",
            "| Field | C type | Count | Offset | Expected offset |",
            "| --- | --- | --- | --- | --- |",
        ]
        expected_by_name = {f["name"]: f for f in packet.get("expected_fields", [])}
        for f in packet.get("parsed_fields", []):
            exp = expected_by_name.get(f["name"], {})
            lines.append(
                f"| `{f['name']}` | `{f['type']}` | {f.get('count', 1)} | "
                f"{f.get('offset')} | {exp.get('offset', 'n/a')} |"
            )

    lines += ["", "## Pending (missing / parallel dependencies)", ""]
    if report.get("pending"):
        for c in report["pending"]:
            lines.append(f"- `{c['id']}`: {c.get('detail', '')}")
    else:
        lines.append("- 无。")

    lines += ["", "## Failures", ""]
    if report.get("failures"):
        for c in report["failures"]:
            lines.append(f"- `{c['id']}`: {c.get('detail', '')}")
    else:
        lines.append("- 无。")

    ui = report.get("ui_assets") or {}
    if ui:
        lines += [
            "",
            "## UI assets audit (verify_ui_assets.py --json)",
            "",
            f"- Script present: `{ui.get('script_present')}`; exit_code: `{ui.get('exit_code')}`",
            f"- Summary: `{json.dumps(ui.get('summary'), ensure_ascii=False)}`",
            f"- Invocation uses a temporary `--out` directory (does not overwrite `evidence/polish-v0.5/assets/`).",
        ]

    lines += [
        "",
        "## Scope / safety",
        "",
        "- Static source contract checks only; this script never builds firmware, runs the host",
        "  simulator, flashes, restarts, opens serial ports or touches any device/Gateway state.",
        "- Host sim, Iris build, system-update, qa_v06 and live/demo push are executed separately",
        "  by the main agent (see `evidence/firmware/v0.6/README.md`).",
        "- PENDING items are allowed in default mode (exit 0 unless a FAIL exists); `--strict`",
        "  treats missing items as failures (exit 1).",
        "",
        "## Rerun",
        "",
        "```powershell",
        r"python D:\Mosaico\token_dial\tools\verify_v06_contracts.py",
        r"python D:\Mosaico\token_dial\tools\verify_v06_contracts.py --strict",
        r"python D:\Mosaico\token_dial\tools\verify_v06_contracts.py --self-test",
        r"python D:\Mosaico\token_dial\tools\verify_v06_contracts.py --json",
        "```",
        "",
    ]
    return "\n".join(lines)


def run_audit(
    repo_root: Path,
    project: Path,
    *,
    strict: bool = False,
    run_ui_assets: bool = True,
    ui_assets_timeout: float = 120.0,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    project = project.resolve()
    runtime = project / "components" / "app_game_runtime"
    checks: list[dict[str, Any]] = []

    live_checks, packet_info = check_av_live_h(project, runtime)
    checks.extend(live_checks)
    checks.extend(check_av_live_c(project, runtime))
    checks.extend(check_av_hw_c(project, runtime))
    checks.extend(check_ui_state(project, runtime))
    checks.extend(check_runtime(project, runtime))
    checks.extend(check_cmake(project, runtime))
    checks.extend(check_game_sim(project, runtime))
    checks.extend(check_screens(project, runtime))
    checks.extend(check_entries(repo_root))

    ui_info: dict[str, Any] = {}
    if run_ui_assets:
        ui_check, ui_info = check_ui_assets(repo_root, project, ui_assets_timeout)
        checks.append(ui_check)

    passed = sum(1 for c in checks if c["status"] == "PASS")
    failed = sum(1 for c in checks if c["status"] == "FAIL")
    pending_items = [c for c in checks if c["status"] == "PENDING"]
    failures = [c for c in checks if c["status"] == "FAIL"]
    pending = len(pending_items)
    ok = failed == 0
    strict_ok = ok and pending == 0
    if failed:
        status = "fail"
    elif pending:
        status = "pass_with_pending"
    else:
        status = "pass"
    exit_code = 0 if (ok and (not strict or pending == 0)) else 1

    category_counts: dict[str, dict[str, int]] = {}
    for c in checks:
        cat = category_counts.setdefault(c["category"], {"PASS": 0, "FAIL": 0, "PENDING": 0, "total": 0})
        cat[c["status"]] = cat.get(c["status"], 0) + 1
        cat["total"] += 1

    artifacts: dict[str, str] = {}
    if out_dir is not None:
        artifacts = {
            "json": str(out_dir / "static-contract.json"),
            "md": str(out_dir / "static-contract.md"),
            "log": str(out_dir / "static-contract.log"),
        }

    report: dict[str, Any] = {
        "schema": REPORT_SCHEMA,
        "generated_at": utc_now_iso(),
        "tool": TOOL_NAME,
        "tool_version": TOOL_VERSION,
        "paths": {
            "repo_root": str(repo_root),
            "project": str(project),
            "runtime_dir": str(runtime),
            "out_dir": str(out_dir) if out_dir is not None else None,
        },
        "mode": {
            "strict": bool(strict),
            "self_test": False,
            "ui_assets_ran": bool(run_ui_assets),
        },
        "summary": {
            "status": status,
            "ok": ok,
            "strict_ok": strict_ok,
            "exit_code": exit_code,
            "passed": passed,
            "failed": failed,
            "pending": pending,
            "total": len(checks),
            "by_category": category_counts,
        },
        "checks": checks,
        "pending": [
            {"id": c["id"], "category": c["category"], "detail": c["detail"]}
            for c in pending_items
        ],
        "failures": [
            {"id": c["id"], "category": c["category"], "detail": c["detail"]}
            for c in failures
        ],
        "live_packet": packet_info,
        "ui_assets": ui_info,
        "artifacts": artifacts,
    }
    return report


# ---------------------------------------------------------------------------
# Self-test fixture
# ---------------------------------------------------------------------------
FIXTURE_AV_LIVE_H = r'''// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define AV_LIVE_SERVICE_ID 0x2001U
#define AV_LIVE_METHOD_ID 1U
#define AV_LIVE_PACKET_SIZE 64U
#define AV_LIVE_STALE_TICKS 450U

#pragma pack(push, 1)
typedef struct {
    char magic[4];
    uint16_t version;
    uint8_t provider;
    uint8_t phase;
    int16_t hero_left_pct;
    int16_t week_left_pct;
    int16_t eta_minutes;
    int16_t overage_pct;
    int16_t age_minutes;
    uint16_t flags;
    int32_t reset_seconds;
    uint8_t battery_soc;
    uint8_t reserved0;
    char reset_clock[8];
    char week_reset_clock[16];
    uint32_t sequence;
    uint32_t observed_unix;
    uint8_t reserved[6];
} av_live_packet_t;
#pragma pack(pop)

_Static_assert(sizeof(av_live_packet_t) == AV_LIVE_PACKET_SIZE, "AVL1 packet size must be 64");

void av_live_init(void);
void av_live_shutdown(void);
bool av_live_set_packet(const void *data, size_t len, uint32_t tick);
bool av_live_get_view(void *out, uint32_t tick);
uint32_t av_live_age_ticks(uint32_t tick);
int av_live_rpc_handler(const void *request, uint8_t *response, size_t cap, size_t *out);
'''

FIXTURE_AV_LIVE_C = r'''// SPDX-License-Identifier: Apache-2.0
#include "av_live.h"

#if defined(ESP_PLATFORM)
#include "esp_iris.h"
void av_live_init(void)
{
    esp_iris_rpc_register(AV_LIVE_SERVICE_ID, AV_LIVE_METHOD_ID, av_live_rpc_handler);
}
void av_live_shutdown(void) {}
bool av_live_set_packet(const void *data, size_t len, uint32_t tick)
{
    (void)data; (void)len; (void)tick;
    return true;
}
bool av_live_get_view(void *out, uint32_t tick)
{
    (void)out; (void)tick;
    return false;
}
uint32_t av_live_age_ticks(uint32_t tick)
{
    (void)tick;
    return 0xFFFFFFFFu;
}
int av_live_rpc_handler(const void *request, uint8_t *response, size_t cap, size_t *out)
{
    (void)request; (void)response; (void)cap; (void)out;
    return 0;
}
#else
void av_live_init(void) {}
void av_live_shutdown(void) {}
bool av_live_set_packet(const void *data, size_t len, uint32_t tick)
{
    (void)data; (void)len; (void)tick;
    return false;
}
bool av_live_get_view(void *out, uint32_t tick)
{
    (void)out; (void)tick;
    return false;
}
uint32_t av_live_age_ticks(uint32_t tick)
{
    (void)tick;
    return 0xFFFFFFFFu;
}
int av_live_rpc_handler(const void *request, uint8_t *response, size_t cap, size_t *out)
{
    (void)request; (void)response; (void)cap; (void)out;
    return -1;
}
#endif
'''

FIXTURE_AV_HW_C = r'''// SPDX-License-Identifier: Apache-2.0
#include "av_hw.h"

#if defined(ESP_PLATFORM)
#include "raylib_lite_example_board.h"
void av_hw_init(void)
{
    raylib_lite_example_board_haptic_init();
}
void av_hw_shutdown(void)
{
    raylib_lite_example_board_haptic_set(0);
}
void av_hw_tick(uint32_t tick) { (void)tick; }
void av_hw_haptic_pulse(uint8_t strength_pct, uint16_t duration_ms)
{
    raylib_lite_example_board_haptic_set(strength_pct);
    (void)duration_ms;
}
void av_hw_haptic_stop(void)
{
    raylib_lite_example_board_haptic_set(0);
}
bool av_hw_haptic_available(void) { return true; }
#else
void av_hw_init(void) {}
void av_hw_shutdown(void) {}
void av_hw_tick(uint32_t tick) { (void)tick; }
void av_hw_haptic_pulse(uint8_t strength_pct, uint16_t duration_ms)
{
    (void)strength_pct; (void)duration_ms;
}
void av_hw_haptic_stop(void) {}
bool av_hw_haptic_available(void) { return false; }
#endif
'''

FIXTURE_UI_STATE_H = r'''// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <stdbool.h>
typedef struct {
    int screen;
    bool live;
} av_ui_state_t;
void av_ui_state_init(av_ui_state_t *ui);
'''

FIXTURE_UI_STATE_C = r'''// SPDX-License-Identifier: Apache-2.0
#include "av_ui_state.h"
void av_ui_state_init(av_ui_state_t *ui)
{
    if (!ui) {
        return;
    }
    ui->screen = 0;
    ui->live = false;
}
'''

FIXTURE_RUNTIME_C = r'''// SPDX-License-Identifier: Apache-2.0
#include <stdint.h>
#include "av_live.h"
#include "av_hw.h"

/* A comment may mention the word LIVE or "LIVE"; neither is code. */
static const char *label = "DEMO";
static const char *other = "OLIVE";
static const char *lower = "live";

static void boot(void)
{
    av_live_init();
    av_hw_init();
    av_hw_tick(1u);
    av_hw_haptic_pulse(35, 40);
    (void)av_live_get_view(0, 1u);
}

static void on_input(int type)
{
    if (type == RAYLIB_LITE_GAME_INPUT_IMU) {
        (void)label; (void)other; (void)lower;
    }
}
'''

FIXTURE_CMAKE = r'''idf_component_register(SRCS "app_game_runtime.c"
    "av_live.c"
    "av_hw.c"
    INCLUDE_DIRS "include"
    PRIV_INCLUDE_DIRS "private"
    REQUIRES examples_common
    PRIV_REQUIRES app_game raylib-lite-engine nvs_flash esp_iris)
target_compile_definitions(${COMPONENT_LIB} PRIVATE RAYLIB_LITE_GAME_NATIVE=1)
'''

FIXTURE_SCREEN = r'''// SPDX-License-Identifier: Apache-2.0
#include "av_ui_state.h"
void draw_top_bar(const av_ui_state_t *ui)
{
    const char *right = ui->live ? "LIVE" : "DEMO";
    (void)right;
}
'''

FIXTURE_UIA_STUB_OK = r'''import json
import sys
print(json.dumps({"summary": {
    "status": "pass", "exit_code": 0, "errors": 0, "warnings": 0, "infos": 0,
    "whitelist_violations": 0, "font_missing": 0, "contrast_error_pairs": 0,
    "contrast_warn_pairs": 0, "cjk_size_warnings": 0, "settings_consistency_ok": True
}}))
'''

FIXTURE_UIA_STUB_FAIL = r'''import json
import sys
print(json.dumps({"summary": {
    "status": "fail", "exit_code": 1, "errors": 2, "warnings": 0, "infos": 0
}}))
sys.exit(1)
'''


def create_fixture(base: Path) -> tuple[Path, Path]:
    repo = base / "repo"
    project = base / "project"
    rt = project / "components" / "app_game_runtime"
    rt.mkdir(parents=True, exist_ok=True)

    files = {
        rt / "av_live.h": FIXTURE_AV_LIVE_H,
        rt / "av_live.c": FIXTURE_AV_LIVE_C,
        rt / "av_hw.c": FIXTURE_AV_HW_C,
        rt / "av_ui_state.h": FIXTURE_UI_STATE_H,
        rt / "av_ui_state.c": FIXTURE_UI_STATE_C,
        rt / "app_game_runtime.c": FIXTURE_RUNTIME_C,
        rt / "CMakeLists.txt": FIXTURE_CMAKE,
        rt / "av_main_screen.c": FIXTURE_SCREEN,
        rt / "av_detail_screen.c": FIXTURE_SCREEN,
        rt / "av_hub_screen.c": FIXTURE_SCREEN,
        rt / "av_about_view.c": FIXTURE_SCREEN,
    }
    for path, content in files.items():
        path.write_text(content, encoding="utf-8", newline="\n")

    sources = [
        "main/game_entry.c",
        "components/app_game/app_game.c",
        "components/app_game_runtime/app_game_runtime.c",
        "components/app_game_runtime/av_live.c",
        "components/app_game_runtime/av_hw.c",
        "components/app_game_runtime/av_ui_state.c",
        "components/app_game_runtime/av_main_screen.c",
        "components/app_game_runtime/av_detail_screen.c",
        "components/app_game_runtime/av_hub_screen.c",
        "components/app_game_runtime/av_about_view.c",
    ]
    for source in sources:
        p = project / source
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("/* fixture */\n", encoding="utf-8", newline="\n")
    (project / "game.sim.json").write_text(
        json.dumps({"schema": "raylib-lite-game-sim/v1", "sources": sources}, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    for _, rel in INTEGRATION_ENTRY_FILES:
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("fixture entry\n", encoding="utf-8", newline="\n")
    uia = repo / "tools" / "verify_ui_assets.py"
    uia.parent.mkdir(parents=True, exist_ok=True)
    uia.write_text(FIXTURE_UIA_STUB_OK, encoding="utf-8", newline="\n")
    return repo, project


def _replace_once(path: Path, old: str, new: str, count: int = 1) -> None:
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise AssertionError(f"fixture text {old!r} not found in {path}")
    path.write_text(text.replace(old, new, count), encoding="utf-8", newline="\n")


def _replace_all(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise AssertionError(f"fixture text {old!r} not found in {path}")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def _remove_line_containing(path: Path, needle: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    kept = [line for line in lines if needle not in line]
    if len(kept) == len(lines):
        raise AssertionError(f"fixture line containing {needle!r} not found in {path}")
    path.write_text("".join(kept), encoding="utf-8", newline="\n")


def run_self_test() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    root = make_temp_dir("verify_v06_self_test_")
    results = {"passed": 0, "failed": 0}
    try:
        clean = root / "clean"
        create_fixture(clean)

        def fresh_case(name: str) -> tuple[Path, Path]:
            dest = root / name
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(clean, dest)
            return dest / "repo", dest / "project"

        def expect(cond: bool, label: str, detail: Any = "") -> None:
            if cond:
                results["passed"] += 1
                print(f"PASS {label}")
            else:
                results["failed"] += 1
                print(f"FAIL {label}: {detail}")

        def audit(repo: Path, project: Path, *, ui: bool = False, strict: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
            report = run_audit(
                repo,
                project,
                strict=strict,
                run_ui_assets=ui,
                ui_assets_timeout=30.0,
                out_dir=None,
            )
            return report, {c["id"]: c for c in report["checks"]}

        expected_total = struct.calcsize(PACKET_FORMAT)
        expect(
            expected_total == 64
            and "".join(PACKET_FORMAT_CODES) == PACKET_FORMAT[1:]
            and EXPECTED_PACKET_TOTAL == 64,
            "python packet format <4sHBBhhhhhHiBB8s16sII6s> is 64 bytes / aligned with expected table",
            {"size": expected_total, "total": EXPECTED_PACKET_TOTAL},
        )

        # 1. Compliant fixture (with UI assets stub).
        repo, project = fresh_case("compliant")
        report, by = audit(repo, project, ui=True, strict=True)
        expect(
            report["summary"]["failed"] == 0 and report["summary"]["pending"] == 0 and report["summary"]["strict_ok"],
            "compliant fixture: all checks PASS (0 FAIL / 0 PENDING, strict_ok)",
            report["summary"],
        )
        packet = report.get("live_packet", {})
        expect(
            packet.get("total_size") == 64 and packet.get("fields_match") and packet.get("static_assert_ok"),
            "compliant fixture: packet layout 64 bytes / fields match / static assert ok",
            packet.get("errors"),
        )
        expect(
            by.get("runtime_live_literal", {}).get("status") == "PASS",
            "runtime comment mentioning LIVE and strings OLIVE/live do not false-positive",
            by.get("runtime_live_literal"),
        )
        expect(
            by.get("ui_assets_audit", {}).get("status") == "PASS"
            and report.get("ui_assets", {}).get("exit_code") == 0,
            "ui assets stub exit 0 / 0 ERROR summarized as PASS",
            report.get("ui_assets"),
        )
        cmd = report.get("ui_assets", {}).get("command", [])
        expect(
            "--out" in cmd and "--json" in cmd
            and not str(report.get("ui_assets", {}).get("out_dir_temp", "")).lower().startswith(str(repo).lower()),
            "ui assets invocation uses --json and an external temp --out directory",
            {"command": cmd, "out": report.get("ui_assets", {}).get("out_dir_temp")},
        )

        # 2. Runtime "LIVE" string literal must FAIL (non-strict).
        repo, project = fresh_case("runtime_live_str")
        with (project / "components/app_game_runtime/app_game_runtime.c").open("a", encoding="utf-8") as fh:
            fh.write('\nstatic const char *bad = "LIVE";\n')
        report, by = audit(repo, project)
        expect(
            by["runtime_live_literal"]["status"] == "FAIL" and report["summary"]["exit_code"] == 1,
            'runtime `"LIVE"` string literal -> FAIL / exit 1',
            by["runtime_live_literal"],
        )

        # 3. Runtime standalone LIVE word must FAIL.
        repo, project = fresh_case("runtime_live_word")
        with (project / "components/app_game_runtime/app_game_runtime.c").open("a", encoding="utf-8") as fh:
            fh.write("\nenum { LIVE = 1 };\n")
        _, by = audit(repo, project)
        expect(
            by["runtime_live_literal"]["status"] == "FAIL",
            "runtime standalone uppercase LIVE word -> FAIL",
            by["runtime_live_literal"],
        )

        # 4. Runtime comment-only LIVE stays PASS.
        repo, project = fresh_case("runtime_live_comment")
        with (project / "components/app_game_runtime/app_game_runtime.c").open("a", encoding="utf-8") as fh:
            fh.write('\n/* "LIVE" LIVE word in comment only */\n')
        _, by = audit(repo, project)
        expect(
            by["runtime_live_literal"]["status"] == "PASS",
            "runtime LIVE only in comment -> PASS (no false positive)",
            by["runtime_live_literal"],
        )

        # 5. Runtime partial integration (missing IMU) -> FAIL; untouched -> PENDING.
        repo, project = fresh_case("runtime_missing_imu")
        _replace_all(
            project / "components/app_game_runtime/app_game_runtime.c",
            "RAYLIB_LITE_GAME_INPUT_IMU",
            "RAYLIB_LITE_GAME_INPUT_OTHER",
        )
        _, by = audit(repo, project)
        expect(
            by["runtime_symbols"]["status"] == "FAIL",
            "runtime partial integration missing IMU -> FAIL",
            by["runtime_symbols"],
        )

        repo, project = fresh_case("runtime_untouched")
        (project / "components/app_game_runtime/app_game_runtime.c").write_text(
            'static const char *label = "DEMO";\n', encoding="utf-8", newline="\n"
        )
        report, by = audit(repo, project)
        expect(
            by["runtime_symbols"]["status"] == "PENDING"
            and by["runtime_symbols"]["missing"] is True
            and report["summary"]["ok"] is True
            and report["summary"]["strict_ok"] is False,
            "runtime without any v0.6 symbols -> PENDING (ok non-strict, fails strict)",
            {"check": by["runtime_symbols"], "summary": report["summary"]},
        )

        repo, project = fresh_case("runtime_missing_demo")
        _replace_all(
            project / "components/app_game_runtime/app_game_runtime.c",
            '"DEMO"',
            '"SAMPLE"',
        )
        _, by = audit(repo, project)
        expect(
            by["runtime_demo_literal"]["status"] == "FAIL",
            "runtime missing uppercase DEMO literal -> FAIL",
            by["runtime_demo_literal"],
        )

        # 6. Packet layout / constant mutations.
        repo, project = fresh_case("packet_missing_field")
        _remove_line_containing(project / "components/app_game_runtime/av_live.h", "uint8_t reserved[6];")
        _, by = audit(repo, project)
        expect(
            by["av_live_h_packet_layout"]["status"] == "FAIL",
            "av_live.h missing packet field -> FAIL",
            by["av_live_h_packet_layout"],
        )

        repo, project = fresh_case("packet_wrong_static_assert")
        _replace_once(project / "components/app_game_runtime/av_live.h", "== AV_LIVE_PACKET_SIZE", "== 63")
        _, by = audit(repo, project)
        expect(
            by["av_live_h_packet_layout"]["status"] == "FAIL",
            "av_live.h wrong sizeof static assertion -> FAIL",
            by["av_live_h_packet_layout"],
        )

        repo, project = fresh_case("packet_wrong_stale")
        _replace_once(project / "components/app_game_runtime/av_live.h", "450U", "451U")
        _, by = audit(repo, project)
        expect(
            by["av_live_h_constants"]["status"] == "FAIL",
            "av_live.h wrong AV_LIVE_STALE_TICKS -> FAIL",
            by["av_live_h_constants"],
        )

        repo, project = fresh_case("packet_wrong_service_id")
        _replace_once(project / "components/app_game_runtime/av_live.h", "0x2001U", "0x2002U")
        _, by = audit(repo, project)
        expect(
            by["av_live_h_constants"]["status"] == "FAIL",
            "av_live.h wrong AV_LIVE_SERVICE_ID -> FAIL",
            by["av_live_h_constants"],
        )

        repo, project = fresh_case("av_live_h_missing")
        (project / "components/app_game_runtime/av_live.h").unlink()
        report, by = audit(repo, project)
        expect(
            all(by[k]["status"] == "PENDING" and by[k]["missing"] for k in
                ("av_live_h_file", "av_live_h_constants", "av_live_h_packet_layout"))
            and report["summary"]["failed"] == 0
            and report["summary"]["strict_ok"] is False,
            "av_live.h missing -> PENDING (not crash; strict would fail)",
            {k: by[k]["status"] for k in ("av_live_h_file", "av_live_h_constants", "av_live_h_packet_layout")},
        )

        # 7. av_live.c mutations.
        repo, project = fresh_case("live_c_missing_fn")
        _replace_all(
            project / "components/app_game_runtime/av_live.c",
            "av_live_get_view(",
            "av_live_get_view_renamed(",
        )
        _, by = audit(repo, project)
        expect(
            by["av_live_c_functions"]["status"] == "FAIL",
            "av_live.c missing av_live_get_view definition -> FAIL",
            by["av_live_c_functions"],
        )

        repo, project = fresh_case("live_c_host_include")
        p = project / "components/app_game_runtime/av_live.c"
        p.write_text('#include "esp_iris.h"\n' + p.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        _, by = audit(repo, project)
        expect(
            by["av_live_c_device_host_split"]["status"] == "FAIL",
            "av_live.c host-visible esp_iris include -> FAIL",
            by["av_live_c_device_host_split"],
        )

        repo, project = fresh_case("live_c_no_rpc_register")
        _replace_all(
            project / "components/app_game_runtime/av_live.c",
            "esp_iris_rpc_register(AV_LIVE_SERVICE_ID, AV_LIVE_METHOD_ID, av_live_rpc_handler);",
            "/* no registration */",
        )
        _, by = audit(repo, project)
        expect(
            by["av_live_c_device_host_split"]["status"] == "FAIL",
            "av_live.c device branch missing esp_iris_rpc_register -> FAIL",
            by["av_live_c_device_host_split"],
        )

        repo, project = fresh_case("live_c_missing_file")
        (project / "components/app_game_runtime/av_live.c").unlink()
        report, by = audit(repo, project)
        expect(
            all(by[k]["status"] == "PENDING" for k in
                ("av_live_c_file", "av_live_c_functions", "av_live_c_device_host_split"))
            and by["game_sim_sources"]["status"] == "PENDING"
            and report["summary"]["failed"] == 0
            and report["summary"]["strict_ok"] is False,
            "av_live.c missing -> PENDING files/functions/game.sim source; strict fails",
            {k: by[k]["status"] for k in ("av_live_c_file", "av_live_c_functions", "av_live_c_device_host_split", "game_sim_sources")},
        )

        # 8. av_hw.c mutations.
        repo, project = fresh_case("hw_c_host_board")
        p = project / "components/app_game_runtime/av_hw.c"
        p.write_text('#include "raylib_lite_example_board.h"\n' + p.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
        _, by = audit(repo, project)
        expect(
            by["av_hw_c_host_isolation"]["status"] == "FAIL",
            "av_hw.c host-visible board include/symbol -> FAIL",
            by["av_hw_c_host_isolation"],
        )

        repo, project = fresh_case("hw_c_missing_fn")
        _replace_all(project / "components/app_game_runtime/av_hw.c", "av_hw_haptic_stop", "av_hw_haptic_stop_renamed")
        _, by = audit(repo, project)
        expect(
            by["av_hw_c_functions"]["status"] == "FAIL",
            "av_hw.c missing av_hw_haptic_stop -> FAIL",
            by["av_hw_c_functions"],
        )

        repo, project = fresh_case("hw_c_missing_device_hooks")
        _replace_all(
            project / "components/app_game_runtime/av_hw.c",
            "raylib_lite_example_board_haptic_set",
            "fixture_no_board_set",
        )
        _, by = audit(repo, project)
        expect(
            by["av_hw_c_host_isolation"]["status"] == "FAIL",
            "av_hw.c device branch missing board haptic set hook -> FAIL",
            by["av_hw_c_host_isolation"],
        )

        repo, project = fresh_case("hw_c_missing_file")
        (project / "components/app_game_runtime/av_hw.c").unlink()
        report, by = audit(repo, project)
        expect(
            all(by[k]["status"] == "PENDING" for k in
                ("av_hw_c_file", "av_hw_c_functions", "av_hw_c_host_isolation"))
            and by["game_sim_sources"]["status"] == "PENDING"
            and report["summary"]["failed"] == 0,
            "av_hw.c missing -> PENDING (strict would fail)",
            {k: by[k]["status"] for k in ("av_hw_c_file", "av_hw_c_functions", "av_hw_c_host_isolation", "game_sim_sources")},
        )

        # 9. UI state live field / init false.
        repo, project = fresh_case("ui_state_missing_live")
        _remove_line_containing(project / "components/app_game_runtime/av_ui_state.h", "bool live;")
        _, by = audit(repo, project)
        expect(
            by["av_ui_state_live_field"]["status"] == "FAIL",
            "av_ui_state_t missing bool live -> FAIL",
            by["av_ui_state_live_field"],
        )

        repo, project = fresh_case("ui_state_init_true")
        _replace_once(project / "components/app_game_runtime/av_ui_state.c", "ui->live = false;", "ui->live = true;")
        _, by = audit(repo, project)
        expect(
            by["av_ui_state_live_init"]["status"] == "FAIL",
            "av_ui_state_init live=true -> FAIL",
            by["av_ui_state_live_init"],
        )

        # 10. CMake checks.
        repo, project = fresh_case("cmake_missing_live_src")
        _remove_line_containing(project / "components/app_game_runtime/CMakeLists.txt", '"av_live.c"')
        _, by = audit(repo, project)
        expect(
            by["cmake_srcs_deps"]["status"] == "FAIL",
            "CMakeLists missing av_live.c source -> FAIL",
            by["cmake_srcs_deps"],
        )

        repo, project = fresh_case("cmake_untouched")
        cmake = project / "components/app_game_runtime/CMakeLists.txt"
        text = cmake.read_text(encoding="utf-8")
        text = text.replace('    "av_live.c"\n', "").replace('    "av_hw.c"\n', "")
        text = text.replace(" nvs_flash esp_iris", " nvs_flash")
        cmake.write_text(text, encoding="utf-8", newline="\n")
        report, by = audit(repo, project)
        expect(
            by["cmake_srcs_deps"]["status"] == "PENDING"
            and by["cmake_srcs_deps"]["missing"] is True
            and report["summary"]["failed"] == 0
            and report["summary"]["strict_ok"] is False,
            "CMakeLists without any v0.6 SRCS/deps -> PENDING (strict fails)",
            by["cmake_srcs_deps"],
        )

        # 11. game.sim.json checks.
        repo, project = fresh_case("game_sim_missing_live_entry")
        gs = project / "game.sim.json"
        data = json.loads(gs.read_text(encoding="utf-8"))
        data["sources"] = [s for s in data["sources"] if not s.endswith("av_live.c")]
        gs.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
        _, by = audit(repo, project)
        expect(
            by["game_sim_sources"]["status"] == "FAIL",
            "game.sim.json missing av_live.c (partial sources) -> FAIL",
            by["game_sim_sources"],
        )

        repo, project = fresh_case("game_sim_untouched")
        gs = project / "game.sim.json"
        data = json.loads(gs.read_text(encoding="utf-8"))
        data["sources"] = [
            s for s in data["sources"]
            if not (s.endswith("av_live.c") or s.endswith("av_hw.c"))
        ]
        gs.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
        report, by = audit(repo, project)
        expect(
            by["game_sim_sources"]["status"] == "PENDING"
            and report["summary"]["failed"] == 0
            and report["summary"]["strict_ok"] is False,
            "game.sim.json without v0.6 sources -> PENDING (strict fails)",
            by["game_sim_sources"],
        )

        repo, project = fresh_case("game_sim_missing_other_source")
        gs = project / "game.sim.json"
        data = json.loads(gs.read_text(encoding="utf-8"))
        data["sources"].append("components/app_game_runtime/ghost.c")
        gs.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
        _, by = audit(repo, project)
        expect(
            by["game_sim_sources"]["status"] == "FAIL",
            "game.sim.json referencing missing non-v0.6 source -> FAIL",
            by["game_sim_sources"],
        )

        repo, project = fresh_case("game_sim_invalid_json")
        (project / "game.sim.json").write_text("{not json", encoding="utf-8", newline="\n")
        _, by = audit(repo, project)
        expect(
            by["game_sim_sources"]["status"] == "FAIL",
            "game.sim.json invalid JSON -> FAIL (no crash)",
            by["game_sim_sources"],
        )

        # 12. Screen topbar LIVE/DEMO checks.
        repo, project = fresh_case("screen_partial")
        (project / "components/app_game_runtime/av_about_view.c").write_text(
            'static const char *x = "DEMO";\n', encoding="utf-8", newline="\n"
        )
        _, by = audit(repo, project)
        expect(
            by["screens_topbar_live"]["status"] == "FAIL",
            "one screen missing LIVE topbar while others have it -> FAIL",
            by["screens_topbar_live"],
        )

        repo, project = fresh_case("screens_untouched")
        for name in SCREEN_FILES:
            (project / "components/app_game_runtime" / name).write_text(
                'static const char *x = "DEMO";\n', encoding="utf-8", newline="\n"
            )
        report, by = audit(repo, project)
        expect(
            by["screens_topbar_live"]["status"] == "PENDING"
            and report["summary"]["failed"] == 0
            and report["summary"]["strict_ok"] is False,
            "all 4 screens without D3 LIVE logic -> PENDING (strict fails)",
            by["screens_topbar_live"],
        )

        # 13. Entry files.
        repo, project = fresh_case("entry_missing")
        (repo / "docs/polish-v0.6.md").unlink()
        report, by = audit(repo, project)
        expect(
            by["entry_docs_polish_v06"]["status"] == "PENDING"
            and by["entry_docs_polish_v06"]["missing"] is True
            and report["summary"]["failed"] == 0
            and report["summary"]["strict_ok"] is False,
            "missing docs/polish-v0.6.md -> PENDING (strict fails)",
            by["entry_docs_polish_v06"],
        )

        # 14. UI assets error / missing script.
        repo, project = fresh_case("ui_assets_error")
        (repo / "tools/verify_ui_assets.py").write_text(FIXTURE_UIA_STUB_FAIL, encoding="utf-8", newline="\n")
        report, by = audit(repo, project, ui=True)
        expect(
            by["ui_assets_audit"]["status"] == "FAIL"
            and report.get("ui_assets", {}).get("exit_code") == 1
            and report.get("ui_assets", {}).get("summary", {}).get("errors") == 2,
            "verify_ui_assets exit != 0 / errors > 0 -> FAIL recorded",
            {"check": by["ui_assets_audit"], "ui": report.get("ui_assets")},
        )

        repo, project = fresh_case("ui_assets_missing")
        (repo / "tools/verify_ui_assets.py").unlink()
        _, by = audit(repo, project, ui=True)
        expect(
            by["ui_assets_audit"]["status"] == "PENDING" and by["ui_assets_audit"]["missing"] is True,
            "missing verify_ui_assets.py -> PENDING",
            by["ui_assets_audit"],
        )

        # 15. CLI end-to-end: default vs --strict exit codes and output files.
        repo, project = fresh_case("cli_ok")
        out_ok = root / "cli_ok_out"
        proc = subprocess.run(
            [
                sys.executable, str(Path(__file__).resolve()),
                "--repo-root", str(repo),
                "--project", str(project),
                "--out-dir", str(out_ok),
                "--json",
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        ok_json = None
        try:
            ok_json = json.loads(proc.stdout or "")
        except ValueError:
            ok_json = None
        expect(
            proc.returncode == 0
            and ok_json is not None
            and ok_json["summary"]["failed"] == 0
            and ok_json["summary"]["pending"] == 0
            and (out_ok / "static-contract.json").is_file()
            and (out_ok / "static-contract.md").is_file()
            and (out_ok / "static-contract.log").is_file(),
            "CLI compliant fixture: exit 0, JSON+MD+log written",
            {"rc": proc.returncode, "stderr": (proc.stderr or "")[-300:], "summary": (ok_json or {}).get("summary")},
        )

        repo, project = fresh_case("cli_pending")
        (project / "components/app_game_runtime/av_live.c").unlink()
        proc_default = subprocess.run(
            [
                sys.executable, str(Path(__file__).resolve()),
                "--repo-root", str(repo),
                "--project", str(project),
                "--out-dir", str(root / "cli_pending_default"),
                "--json",
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        proc_strict = subprocess.run(
            [
                sys.executable, str(Path(__file__).resolve()),
                "--repo-root", str(repo),
                "--project", str(project),
                "--out-dir", str(root / "cli_pending_strict"),
                "--json", "--strict",
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
        try:
            pending_json = json.loads(proc_default.stdout or "")
        except ValueError:
            pending_json = None
        expect(
            proc_default.returncode == 0
            and pending_json is not None
            and pending_json["summary"]["failed"] == 0
            and pending_json["summary"]["pending"] > 0
            and proc_strict.returncode == 1,
            "CLI pending-only fixture: default exit 0 (records pending), --strict exit 1",
            {
                "default_rc": proc_default.returncode,
                "strict_rc": proc_strict.returncode,
                "default_summary": (pending_json or {}).get("summary"),
            },
        )

        total = results["passed"] + results["failed"]
        if results["failed"] == 0:
            print(f"SELF-TEST PASS ({results['passed']}/{total})")
            return 0
        print(f"SELF-TEST FAIL ({results['failed']} failed / {total} checks)")
        return 1
    except Exception as exc:  # pragma: no cover - self-test safety net
        print(f"SELF-TEST ERROR: {type(exc).__name__}: {exc}")
        return 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ---------------------------------------------------------------------------
# CLI / main
# ---------------------------------------------------------------------------
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Token Dial v0.6 static contracts verifier (v0.6 files/symbols/packet layout/CMake/game.sim/"
            "screens/entries/UI assets summary). Static-only: never builds, flashes or touches devices."
        )
    )
    parser.add_argument(
        "--project",
        type=Path,
        default=None,
        help=(
            "Firmware project directory (default: active workspace project "
            "D:\\Mosaico\\agent_vane_ws\\projects\\token_dial, else repo firmware/token_dial)"
        ),
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help=f"token_dial repo root (default: {REPO_ROOT})",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Evidence output dir for static-contract.json/.md/.log (default: <repo>/evidence/firmware/v0.6)",
    )
    parser.add_argument("--json", action="store_true", help="Print the report JSON to stdout")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat PENDING/missing items as failures (exit 1 when any PENDING remains)",
    )
    parser.add_argument("--self-test", action="store_true", help="Run built-in fixture/rule self-tests and exit")
    parser.add_argument("--no-write", action="store_true", help="Do not write static-contract.json/.md/.log")
    parser.add_argument(
        "--skip-ui-assets",
        action="store_true",
        help="Do not invoke tools/verify_ui_assets.py (omits the ui_assets check)",
    )
    parser.add_argument(
        "--ui-assets-timeout",
        type=float,
        default=120.0,
        help="Timeout in seconds for tools/verify_ui_assets.py (default: 120)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    args = parse_args(argv)
    if args.self_test:
        return run_self_test()

    repo_root = args.repo_root.resolve() if args.repo_root else REPO_ROOT
    project = args.project.resolve() if args.project else resolve_default_project(repo_root)
    out_dir = args.out_dir.resolve() if args.out_dir else (repo_root / DEFAULT_OUT_REL)
    report = run_audit(
        repo_root,
        project,
        strict=args.strict,
        run_ui_assets=not args.skip_ui_assets,
        ui_assets_timeout=args.ui_assets_timeout,
        out_dir=None if args.no_write else out_dir,
    )
    if not args.no_write:
        artifacts = write_outputs(report, out_dir)
        report["artifacts"] = artifacts
        # rewrite JSON so it contains the final artifact paths
        (out_dir / "static-contract.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(build_markdown(report), end="")
    return int(report["summary"]["exit_code"])


if __name__ == "__main__":
    raise SystemExit(main())
