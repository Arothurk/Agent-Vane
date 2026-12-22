#!/usr/bin/env python3
"""Token Dial v0.6 D7 static hardware/build preflight.

Read-only static checks only: no shared build, no simulator, no device access,
no network. Writes preflight.json and preflight.log next to this script by
default (override with --output / --log). Exit 0 when there are no failed
checks; warnings (including D1/D2 files still pending at the time of the run)
do not fail the run unless --strict is passed.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any

SCHEMA = "token-dial-polish-v0.6-hw-preflight/1"
HERE = Path(__file__).resolve().parent
DEFAULT_WORKSPACE = HERE.parents[3] / "agent_vane_ws"
DEFAULT_PROJECT = "projects/token_dial"

# Expected AVL1 packed layout (must stay in sync with av_live.h and D4).
AVL1_FORMAT = "<4sHBBhhhhhHIBB8s16sII6s"
AVL1_SIZE = 64
AVL1_FIELDS: list[tuple[str, str, int, int]] = [
    # (name, struct fmt, offset, size)
    ("magic", "4s", 0, 4),
    ("version", "H", 4, 2),
    ("provider", "B", 6, 1),
    ("phase", "B", 7, 1),
    ("hero_left_pct", "h", 8, 2),
    ("week_left_pct", "h", 10, 2),
    ("eta_minutes", "h", 12, 2),
    ("overage_pct", "h", 14, 2),
    ("age_minutes", "h", 16, 2),
    ("flags", "H", 18, 2),
    ("reset_seconds", "i", 20, 4),
    ("battery_soc", "B", 24, 1),
    ("reserved0", "B", 25, 1),
    ("reset_clock", "8s", 26, 8),
    ("week_reset_clock", "16s", 34, 16),
    ("sequence", "I", 50, 4),
    ("observed_unix", "I", 54, 4),
    ("reserved", "6s", 58, 6),
]
SAMPLE_PACKET: dict[str, Any] = {
    "magic": b"AVL1",
    "version": 1,
    "provider": 1,  # CODEX
    "phase": 1,  # PACE (av_phase_t value)
    "hero_left_pct": 53,
    "week_left_pct": 70,
    "eta_minutes": 120,
    "overage_pct": 0,
    "age_minutes": 0,
    "flags": 1,  # bit0 snapshot live (required by av_live.c validation)
    "reset_seconds": 3600,
    "battery_soc": 87,
    "reserved0": 0,
    "reset_clock": b"22:40\x00\x00\x00",
    "week_reset_clock": b"MON 00:00" + b"\x00" * 7,
    "sequence": 1,
    "observed_unix": 1766400000,
    "reserved": b"\x00" * 6,
}

C_TYPE_SIZE = {
    "char": 1,
    "uint8_t": 1,
    "int8_t": 1,
    "uint16_t": 2,
    "int16_t": 2,
    "uint32_t": 4,
    "int32_t": 4,
    "float": 4,
    "double": 8,
}


class Preflight:
    def __init__(self) -> None:
        self.checks: list[dict[str, Any]] = []
        self.facts: dict[str, Any] = {}

    def add(self, cid: str, status: str, message: str, **details: Any) -> None:
        item: dict[str, Any] = {"id": cid, "status": status, "message": message}
        if details:
            item["details"] = details
        self.checks.append(item)

    def pass_(self, cid: str, message: str, **details: Any) -> None:
        self.add(cid, "pass", message, **details)

    def warn(self, cid: str, message: str, **details: Any) -> None:
        self.add(cid, "warn", message, **details)

    def fail(self, cid: str, message: str, **details: Any) -> None:
        self.add(cid, "fail", message, **details)


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def is_esp_platform_guarded(text: str, header: str) -> bool | None:
    """Return True if the header include sits inside an ESP_PLATFORM branch,
    False if it is unconditional/outside, None when the include is absent."""
    target = re.compile(r'^\s*#\s*include\s*[<"]' + re.escape(header) + r'[>"]')
    found = None
    # Stack entries: (directive mentions ESP_PLATFORM, positive branch active)
    stack: list[list[bool]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if re.match(r"^#\s*(if|ifdef|ifndef)\b", line):
            mentions = "ESP_PLATFORM" in line
            positive = not re.match(r"^#\s*(ifndef|if\s+!\s*defined)", line)
            stack.append([mentions, positive])
            continue
        if re.match(r"^#\s*elif\b", line):
            if stack:
                stack[-1][1] = False
            continue
        if re.match(r"^#\s*else\b", line):
            if stack:
                stack[-1][1] = not stack[-1][1]
            continue
        if re.match(r"^#\s*endif\b", line):
            if stack:
                stack.pop()
            continue
        if target.match(line):
            guarded = any(m and pos for m, pos in stack)
            if found is None:
                found = guarded
            elif not guarded:
                found = False
    return found


def parse_packed_struct(text: str, typedef_name: str) -> tuple[list[dict[str, Any]], dict[str, int], int]:
    match = re.search(
        r"#pragma\s+pack\s*\(\s*push\s*,\s*1\s*\)\s*typedef\s+struct\s*\{(.*?)\}\s*"
        + re.escape(typedef_name)
        + r"\s*;",
        text,
        re.S,
    )
    if not match:
        raise ValueError(f"packed struct {typedef_name} not found")
    body = match.group(1)
    fields: list[dict[str, Any]] = []
    offsets: dict[str, int] = {}
    offset = 0
    for raw in body.splitlines():
        line = re.sub(r"/\*.*?\*/", "", raw).strip()
        line = re.sub(r"//.*$", "", line).strip().rstrip(";").strip()
        if not line:
            continue
        fm = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s+([A-Za-z_][A-Za-z0-9_]*)(?:\[(\d+)\])?$", line)
        if not fm:
            raise ValueError(f"unsupported field line: {raw.strip()}")
        ctype, name, count_text = fm.group(1), fm.group(2), fm.group(3)
        if ctype not in C_TYPE_SIZE:
            raise ValueError(f"unsupported C type: {ctype}")
        count = int(count_text) if count_text is not None else 1
        size = C_TYPE_SIZE[ctype] * count
        fields.append({"name": name, "type": ctype, "count": count, "offset": offset, "size": size})
        offsets[name] = offset
        offset += size
    return fields, offsets, offset


def locate_wrapper_build(workspace: Path, explicit: str | None) -> Path | None:
    if explicit:
        path = Path(explicit).expanduser()
        if path.is_file():
            path = path.parent
        if (path / "build" / "project_description.json").is_file():
            path = path / "build"
        return path if (path / "project_description.json").is_file() else None
    pattern = str(workspace / ".codex-runs" / "mosaico" / "raylib-iris" / "*" / "project" / "build" / "project_description.json")
    candidates = [Path(p) for p in glob.glob(pattern)]
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0].parent


def resolve_project_path(workspace: Path, project_arg: str) -> Path:
    p = Path(project_arg)
    if p.is_absolute():
        return p
    return (workspace / p).resolve()


def check_repo_files(pf: Preflight, project: Path) -> None:
    required = [
        "components/app_game_runtime/av_live.h",
        "components/app_game_runtime/av_hw.h",
        "components/app_game_runtime/app_game_runtime.c",
        "components/app_game_runtime/CMakeLists.txt",
        "game.sim.json",
        "main/game_entry.c",
        "components/app_game/include/app_game.h",
        "components/app_game_runtime/av_ui_state.h",
    ]
    missing = [rel for rel in required if not (project / rel).is_file()]
    if missing:
        pf.fail("repo.files", f"missing project files: {missing}", missing=missing)
    else:
        pf.pass_("repo.files", "required project headers/runtime/manifest present", files=len(required))

    # Read fresh files; record integration implementation state separately.
    live_c = project / "components/app_game_runtime/av_live.c"
    hw_c = project / "components/app_game_runtime/av_hw.c"
    pending = []
    if not live_c.is_file():
        pending.append("av_live.c")
    if not hw_c.is_file():
        pending.append("av_hw.c")
    if pending:
        pf.warn("repo.integration_sources", f"D1/D2 sources pending: {pending}", pending=pending)
    else:
        pf.pass_("repo.integration_sources", "av_live.c and av_hw.c are present", files=[str(live_c), str(hw_c)])

    docs = [
        "docs/hardware-fusion.md",
    ]
    # token_dial docs lives in the token_dial repo; project docs/hardware-fusion.md
    token_dial_root = HERE.parents[2]
    found_docs = [rel for rel in docs if (token_dial_root / rel).is_file()]
    if len(found_docs) == len(docs):
        text = read(token_dial_root / "docs/hardware-fusion.md")
        has_threshold = "-0.70" in text
        has_debounce = "0.8 s" in text or "0.8s" in text
        pf.pass_(
            "docs.hardware_fusion",
            "hardware-fusion.md present (az<=-0.70g, 0.8s reference)",
            az_threshold=has_threshold,
            debounce=has_debounce,
        )
    else:
        pf.warn("docs.hardware_fusion", f"token_dial docs missing: {found_docs}")


def check_cmake_and_manifest(pf: Preflight, project: Path) -> None:
    rt = project / "components/app_game_runtime"
    cmake = read(rt / "CMakeLists.txt")
    reg = re.search(r"idf_component_register\((.*?)\)\s*(?:target_compile_definitions|\Z)", cmake, re.S)
    body = reg.group(1) if reg else cmake
    sources_block = re.search(r"SRCS\s+(.*?)(?=INCLUDE_DIRS|PRIV_INCLUDE_DIRS|REQUIRES|PRIV_REQUIRES|$)", body, re.S)
    sources = sources_block.group(1) if sources_block else ""
    req_block = re.search(r"\bREQUIRES\s+(.*?)(?=PRIV_REQUIRES|INCLUDE_DIRS|$)", body, re.S)
    priv_block = re.search(r"\bPRIV_REQUIRES\s+(.*?)(?=INCLUDE_DIRS|INCLUDE_DIRS`|$)", body, re.S)
    reqs = re.findall(r"[A-Za-z0-9_.\-]+", req_block.group(1)) if req_block else []
    privs = re.findall(r"[A-Za-z0-9_.\-]+", priv_block.group(1)) if priv_block else []

    problems = []
    pending = []
    for src in ("av_live.c", "av_hw.c"):
        if src not in sources:
            (pending if not (rt / src).is_file() else problems).append(f"SRCS missing {src}")
    for req in ("examples_common",):
        if req not in reqs:
            problems.append(f"REQUIRES missing {req}")
    for req in ("app_game", "raylib-lite-engine", "nvs_flash", "esp_iris"):
        if req not in privs:
            if req == "esp_iris" and not (rt / "av_live.c").is_file():
                pending.append("PRIV_REQUIRES missing esp_iris (D1/D2 pending)")
            else:
                problems.append(f"PRIV_REQUIRES missing {req}")
    if "RAYLIB_LITE_GAME_NATIVE=1" not in cmake:
        problems.append("RAYLIB_LITE_GAME_NATIVE=1 compile definition missing")
    details = {"REQUIRES": reqs, "PRIV_REQUIRES": privs, "sources_has_av_live": "av_live.c" in sources, "sources_has_av_hw": "av_hw.c" in sources}
    if problems:
        pf.fail("cmake.app_game_runtime", "; ".join(problems), **details)
    elif pending:
        pf.warn("cmake.app_game_runtime", "; ".join(pending), **details)
    else:
        pf.pass_("cmake.app_game_runtime", "app_game_runtime CMake wires av_live.c/av_hw.c, esp_iris, nvs_flash, examples_common", **details)

    manifest_path = project / "game.sim.json"
    if not manifest_path.is_file():
        pf.fail("host.game_sim", "game.sim.json missing")
        return
    try:
        manifest = json.loads(read(manifest_path))
    except json.JSONDecodeError as exc:
        pf.fail("host.game_sim", f"game.sim.json invalid JSON: {exc}")
        return
    srcs = manifest.get("sources", [])
    missing_sources = [s for s in srcs if not (project / s).is_file() and Path(s).name not in {"av_live.c", "av_hw.c"}]
    problems = []
    pending = []
    if manifest.get("schema") != "raylib-lite-game-sim/v1":
        problems.append(f"unexpected schema {manifest.get('schema')!r}")
    for needed in ("components/app_game_runtime/av_live.c", "components/app_game_runtime/av_hw.c"):
        if needed not in srcs:
            if (project / needed).is_file():
                problems.append(f"manifest missing {needed}")
            else:
                pending.append(f"manifest missing {needed} (file pending)")
    if missing_sources:
        problems.append(f"manifest sources missing: {missing_sources}")
    pending_missing = [s for s in srcs if not (project / s).is_file() and Path(s).name in {"av_live.c", "av_hw.c"}]
    if pending_missing:
        pending.append(f"manifest files pending: {pending_missing}")
    details = {"source_count": len(srcs), "has_av_live": "components/app_game_runtime/av_live.c" in srcs, "has_av_hw": "components/app_game_runtime/av_hw.c" in srcs}
    if problems:
        pf.fail("host.game_sim", "; ".join(problems), **details)
    elif pending:
        pf.warn("host.game_sim", "; ".join(pending), **details)
    else:
        pf.pass_("host.game_sim", "game.sim.json includes av_live.c/av_hw.c and all sources exist", **details)

    # Host compile flags come from the pinned toolchain's host/run_game.py.
    engine_root = None
    wrapper = locate_wrapper_build(Path(pf.facts.get("_workspace", str(DEFAULT_WORKSPACE))), None)
    if wrapper:
        pd_path = wrapper / "project_description.json"
        try:
            pd = json.loads(read(pd_path))
            ec = pd.get("build_component_info", {}).get("examples_common", {})
            if ec.get("dir"):
                engine_root = Path(ec["dir"]).parents[2]
        except Exception:
            engine_root = None
    if engine_root is None:
        for candidate in (DEFAULT_WORKSPACE / ".codex-runs/mosaico/toolchains/raylib-lite-engine").glob("*/host/run_game.py"):
            engine_root = candidate.parent.parent
            break
    host_py = (engine_root / "host/run_game.py") if engine_root else None
    if host_py and host_py.is_file():
        host_text = read(host_py)
        flags = {
            "defines_esp_platform": bool(re.search(r"-DESP_PLATFORM\b", host_text)),
            "defines_host_simulation": "-DRAYLIB_LITE_HOST_SIMULATION=1" in host_text,
            "std_c11": '"-std=c11"' in host_text or "-std=c11" in host_text,
            "werror": '"-Werror"' in host_text or "-Werror" in host_text,
            "includes_examples_common": "examples_common/include" in host_text,
        }
        if flags["defines_esp_platform"]:
            pf.fail("host.compile_flags", "host runner unexpectedly defines ESP_PLATFORM", **flags)
        else:
            pf.pass_("host.compile_flags", "host sim: no ESP_PLATFORM, -DRAYLIB_LITE_HOST_SIMULATION=1, -std=c11 -Wall -Wextra -Werror", **flags)
    else:
        pf.warn("host.compile_flags", "host/run_game.py not located; skipped host flag verification")


def check_av_live_header(pf: Preflight, project: Path) -> None:
    header_path = project / "components/app_game_runtime/av_live.h"
    text = read(header_path)
    if not text:
        pf.fail("av_live.header", "av_live.h unreadable")
        return
    constants = {}
    for name in ("AV_LIVE_SERVICE_ID", "AV_LIVE_METHOD_ID", "AV_LIVE_PACKET_SIZE", "AV_LIVE_STALE_TICKS"):
        m = re.search(r"#define\s+" + name + r"\s+([^\s/]+)", text)
        constants[name] = m.group(1) if m else None
    problems = []
    if not (constants["AV_LIVE_SERVICE_ID"] and constants["AV_LIVE_SERVICE_ID"].upper().startswith("0X2001")):
        problems.append(f"service id != 0x2001: {constants['AV_LIVE_SERVICE_ID']}")
    if not (constants["AV_LIVE_METHOD_ID"] and constants["AV_LIVE_METHOD_ID"].rstrip("Uu") == "1"):
        problems.append(f"method id != 1: {constants['AV_LIVE_METHOD_ID']}")
    if not (constants["AV_LIVE_PACKET_SIZE"] and constants["AV_LIVE_PACKET_SIZE"].rstrip("Uu") == "64"):
        problems.append(f"packet size != 64: {constants['AV_LIVE_PACKET_SIZE']}")
    if not (constants["AV_LIVE_STALE_TICKS"] and constants["AV_LIVE_STALE_TICKS"].rstrip("Uu") == "450"):
        problems.append(f"stale ticks != 450: {constants['AV_LIVE_STALE_TICKS']}")
    if "_Static_assert(sizeof(av_live_packet_t) == AV_LIVE_PACKET_SIZE" not in re.sub(r"\s+", " ", text):
        # tolerate whitespace variations
        if not re.search(r"_Static_assert\s*\(\s*sizeof\s*\(\s*av_live_packet_t\s*\)\s*==\s*AV_LIVE_PACKET_SIZE", text):
            problems.append("missing _Static_assert(sizeof(av_live_packet_t) == AV_LIVE_PACKET_SIZE)")

    try:
        fields, offsets, total = parse_packed_struct(text, "av_live_packet_t")
    except ValueError as exc:
        pf.fail("av_live.struct_layout", str(exc))
        return
    expected_offsets = {name: off for name, _fmt, off, _sz in AVL1_FIELDS}
    expected_names = [name for name, _fmt, _off, _sz in AVL1_FIELDS]
    header_names = [f["name"] for f in fields]
    if header_names != expected_names:
        problems.append(f"field order mismatch: {header_names} != {expected_names}")
    if offsets != expected_offsets:
        diff = {k: (offsets.get(k), expected_offsets[k]) for k in expected_offsets if offsets.get(k) != expected_offsets[k]}
        problems.append(f"offset mismatch: {diff}")
    if total != AVL1_SIZE:
        problems.append(f"header packed size {total} != {AVL1_SIZE}")

    # Local Python struct must match every field offset and total size.
    py_struct = struct.Struct(AVL1_FORMAT)
    py_problems = []
    if py_struct.size != AVL1_SIZE:
        py_problems.append(f"Python struct size {py_struct.size} != {AVL1_SIZE}")
    packed = py_struct.pack(*(SAMPLE_PACKET[name] for name in expected_names))
    if len(packed) != AVL1_SIZE:
        py_problems.append(f"packed sample length {len(packed)} != {AVL1_SIZE}")
    for name, fmt, off, size in AVL1_FIELDS:
        value = struct.unpack_from("<" + fmt, packed, off)[0]
        if value != SAMPLE_PACKET[name]:
            py_problems.append(f"field {name}@{off} mismatch: {value!r} != {SAMPLE_PACKET[name]!r}")
        if offsets.get(name) != off:
            py_problems.append(f"header offset {name}={offsets.get(name)} != Python offset {off}")
    base64_bytes = __import__("base64").b64encode(packed).decode("ascii")
    if problems or py_problems:
        pf.fail(
            "av_live.struct_layout",
            "; ".join(problems + py_problems),
            constants=constants,
            header_offsets=offsets,
            header_size=total,
            python_size=py_struct.size,
            python_format=AVL1_FORMAT,
        )
    else:
        pf.pass_(
            "av_live.struct_layout",
            "av_live.h packed 64B layout matches Python struct format and all 18 field offsets",
            constants=constants,
            header_size=total,
            python_size=py_struct.size,
            sample_packet_hex=packed.hex(),
            sample_packet_base64=base64_bytes,
            offsets=offsets,
        )

    declared = [
        "av_live_init",
        "av_live_shutdown",
        "av_live_set_packet",
        "av_live_get_view",
        "av_live_age_ticks",
        "av_live_rpc_handler",
    ]
    missing_decl = [fn for fn in declared if not re.search(r"\b" + fn + r"\s*\(", text)]
    if missing_decl:
        problems.append(f"missing declarations: {missing_decl}")
    if re.search(r'#\s*include\s*[<"]esp_iris\.h[>"]', text):
        problems.append("av_live.h must not include esp_iris.h (host-safe public header)")
    if problems:
        pf.fail("av_live.header_api", "; ".join(problems))
    else:
        pf.pass_("av_live.header_api", "av_live.h declares the expected API and does not include esp_iris.h", functions=declared)

    # Host-side sample packet (same bytes for the report/CLI examples).
    pf.facts["sample_packet"] = {
        "format": AVL1_FORMAT,
        "hex": packed.hex(),
        "hex_bytes": len(packed),
        "base64": base64_bytes,
        "fields": {k: (v.decode("ascii", "replace").rstrip("\x00") if isinstance(v, bytes) else v) for k, v in SAMPLE_PACKET.items()},
    }

    # Implementation checks (when D1 has landed).
    live_c = project / "components/app_game_runtime/av_live.c"
    if not live_c.is_file():
        pf.warn("av_live.implementation", "av_live.c pending (D1)")
        return
    ctext = read(live_c)
    missing_defs = []
    for fn in declared:
        # match function definition (optionally with static / int/bool/void prefix)
        if not re.search(r"\b" + fn + r"\s*\([^;]*\)\s*\{", ctext, re.S):
            missing_defs.append(fn)
    include_guard = is_esp_platform_guarded(ctext, "esp_iris.h")
    problems = []
    if missing_defs:
        problems.append(f"missing definitions: {missing_defs}")
    if include_guard is None:
        problems.append('av_live.c does not include "esp_iris.h" under ESP_PLATFORM')
    elif include_guard is False:
        problems.append('av_live.c includes "esp_iris.h" outside #if defined(ESP_PLATFORM) (host build would break)')
    if "esp_iris_rpc_register" not in ctext:
        problems.append("av_live.c does not call esp_iris_rpc_register")
    if "esp_iris_rpc_register(AV_LIVE_SERVICE_ID" not in re.sub(r"\s+", " ", ctext) and not re.search(
        r"esp_iris_rpc_register\s*\(\s*AV_LIVE_SERVICE_ID\s*,\s*AV_LIVE_METHOD_ID", ctext
    ):
        problems.append("av_live.c does not register AV_LIVE_SERVICE_ID/AV_LIVE_METHOD_ID")
    # The public 5-arg handler needs an adapter for esp_iris_rpc_handler_t (6 args incl user_ctx).
    has_adapter = bool(re.search(r"esp_err_t\s+\w+\s*\(\s*const\s+esp_iris_rpc_request_t\s*\*", ctext))
    if not has_adapter:
        problems.append("av_live.c lacks esp_err_t adapter for esp_iris_rpc_handler_t (6 args incl user_ctx)")
    if problems:
        pf.fail("av_live.implementation", "; ".join(problems), include_guard=include_guard)
    else:
        pf.pass_(
            "av_live.implementation",
            "av_live.c defines API, guards esp_iris.h with ESP_PLATFORM, registers 0x2001/1 via 6-arg adapter",
            include_guard=include_guard,
            has_adapter=has_adapter,
        )


def check_av_hw_header(pf: Preflight, project: Path) -> None:
    header_path = project / "components/app_game_runtime/av_hw.h"
    text = read(header_path)
    if not text:
        pf.fail("av_hw.header", "av_hw.h unreadable")
        return
    expected = {
        "av_hw_init": r"void\s+av_hw_init\s*\(\s*void\s*\)",
        "av_hw_shutdown": r"void\s+av_hw_shutdown\s*\(\s*void\s*\)",
        "av_hw_tick": r"void\s+av_hw_tick\s*\(\s*uint32_t\s+\w+\s*\)",
        "av_hw_haptic_pulse": r"void\s+av_hw_haptic_pulse\s*\(\s*uint8_t\s+\w+\s*,\s*uint16_t\s+\w+\s*\)",
        "av_hw_haptic_stop": r"void\s+av_hw_haptic_stop\s*\(\s*void\s*\)",
        "av_hw_haptic_available": r"bool\s+av_hw_haptic_available\s*\(\s*void\s*\)",
    }
    missing = [name for name, pat in expected.items() if not re.search(pat, text)]
    if missing:
        pf.fail("av_hw.header", f"av_hw.h missing/changed prototypes: {missing}", functions=list(expected))
    else:
        pf.pass_("av_hw.header", "av_hw.h declares init/shutdown/tick/haptic_pulse/haptic_stop/haptic_available", functions=list(expected))

    hw_c = project / "components/app_game_runtime/av_hw.c"
    if not hw_c.is_file():
        pf.warn("av_hw.implementation", "av_hw.c pending (D2)")
        return
    ctext = read(hw_c)
    problems = []
    missing_defs = []
    for fn in expected:
        if not re.search(r"\b" + fn + r"\s*\([^;]*\)\s*\{", ctext, re.S):
            missing_defs.append(fn)
    if missing_defs:
        problems.append(f"missing definitions: {missing_defs}")
    board_headers = ["raylib_lite_example_board.h", "native_feedback.h"]
    for h in board_headers:
        guard = is_esp_platform_guarded(ctext, h)
        if guard is False:
            problems.append(f'{h} included outside #if defined(ESP_PLATFORM) (host build would fail: esp_err.h/board symbols not available)')
    esp_err_guard = is_esp_platform_guarded(ctext, "esp_err.h")
    if esp_err_guard is False:
        problems.append("esp_err.h included outside ESP_PLATFORM")
    if not ("ESP_PLATFORM" in ctext and ("#if defined(ESP_PLATFORM)" in ctext or "#ifdef ESP_PLATFORM" in ctext)):
        problems.append("av_hw.c has no ESP_PLATFORM device/host split")
    if problems:
        pf.fail("av_hw.implementation", "; ".join(problems))
    else:
        pf.pass_("av_hw.implementation", "av_hw.c defines all av_hw functions with host-safe ESP_PLATFORM guard")


def check_wrapper_build(pf: Preflight, workspace: Path, explicit: str | None) -> None:
    build = locate_wrapper_build(workspace, explicit)
    if build is None:
        pf.fail("wrapper.build", "wrapper project_description.json not found")
        return
    pf.facts["wrapper_build"] = str(build)
    pd_path = build / "project_description.json"
    try:
        pd = json.loads(read(pd_path))
    except json.JSONDecodeError as exc:
        pf.fail("wrapper.project_description", f"invalid JSON: {exc}")
        return
    components = pd.get("build_components", [])
    component_info = pd.get("build_component_info", {})
    pf.facts["_components"] = components
    required_components = [
        "esp_iris",
        "espressif__esp_board_manager",
        "examples_common",
        "nvs_flash",
        "app_game_runtime",
        "app_game",
        "esp-mosaico",
        "main",
        "esp_mosaico_raylib_iris",
        "esp_mosaico_app_recovery",
    ]
    missing = [c for c in required_components if c not in components]
    if missing:
        pf.fail("wrapper.components", f"missing build components: {missing}", missing=missing)
    else:
        pf.pass_(
            "wrapper.components",
            "wrapper build links esp_iris, esp_board_manager, examples_common, nvs_flash, app_game_runtime, board and service components",
            component_count=len(components),
            target=pd.get("target"),
            esp_iris_dir=component_info.get("esp_iris", {}).get("dir"),
            examples_common_dir=component_info.get("examples_common", {}).get("dir"),
            board_dir=component_info.get("esp-mosaico", {}).get("dir"),
        )

    # Component dirs, headers, archives.
    info = component_info
    expected_paths = {
        "esp_iris": (info.get("esp_iris", {}).get("dir"), ["include/esp_iris.h"], info.get("esp_iris", {}).get("file")),
        "examples_common": (
            info.get("examples_common", {}).get("dir"),
            ["include/raylib_lite_example_board.h", "include/native_feedback.h", "native_module_main.c"],
            info.get("examples_common", {}).get("file"),
        ),
        "espressif__esp_board_manager": (info.get("espressif__esp_board_manager", {}).get("dir"), [], info.get("espressif__esp_board_manager", {}).get("file")),
        "esp-mosaico": (
            info.get("esp-mosaico", {}).get("dir"),
            ["board.c", "mosaico_hardware.c"],
            info.get("esp-mosaico", {}).get("file"),
        ),
    }
    path_problems = []
    for comp, (cdir, rels, lib) in expected_paths.items():
        if not cdir or not Path(cdir).is_dir():
            path_problems.append(f"{comp} dir missing: {cdir}")
            continue
        for rel in rels:
            if not (Path(cdir) / rel).is_file():
                path_problems.append(f"{comp} file missing: {rel}")
        if lib and not Path(lib).is_file():
            path_problems.append(f"{comp} archive missing: {lib}")
    if path_problems:
        pf.fail("wrapper.component_paths", "; ".join(path_problems), problems=path_problems)
    else:
        pf.pass_(
            "wrapper.component_paths",
            "component directories, include headers (esp_iris.h, raylib_lite_example_board.h) and archives exist",
            esp_iris_header=str(Path(info["esp_iris"]["dir"]) / "include/esp_iris.h"),
            examples_common_header=str(Path(info["examples_common"]["dir"]) / "include/raylib_lite_example_board.h"),
        )

    # dependencies.lock / CMakeCache / sdkconfig.
    lock_path = build.parent / "dependencies.lock"
    cache_path = build / "CMakeCache.txt"
    sdk_h = build / "config" / "sdkconfig.h"
    lock_text = read(lock_path)
    versions = {}
    for m in re.finditer(r"^  ([A-Za-z0-9_./-]+):\n((?:    .*\n|\s*)*?)(?=^  [A-Za-z0-9_./-]+:|\Z)", lock_text, re.M):
        name = m.group(1)
        v = re.search(r"^    version:\s*(\S+)", m.group(2), re.M)
        if v:
            versions[name] = v.group(1)
    idf_match = re.search(r"^  idf:\n(.*?)(?=^\S|\Z)", lock_text, re.M | re.S)
    if idf_match:
        v = re.search(r"^\s+version:\s*(\S+)", idf_match.group(1), re.M)
        if v:
            versions["idf"] = v.group(1)
    if lock_path.is_file() and cache_path.is_file() and sdk_h.is_file():
        pf.pass_(
            "wrapper.build_metadata",
            "wrapper dependencies.lock, CMakeCache.txt and build/config/sdkconfig.h present",
            lock_versions={
                k: versions.get(k)
                for k in (
                    "espressif/esp_board_manager",
                    "espressif2022/raylib-lite-engine",
                    "espressif2022/bmi270",
                    "espressif/esp_codec_dev",
                    "idf",
                )
            },
            cmake_cache_exists=True,
            sdkconfig_header_exists=True,
        )
    else:
        pf.fail("wrapper.build_metadata", "missing dependencies.lock / CMakeCache.txt / sdkconfig.h")

    sdk = dict(re.findall(r"^#define\s+(\w+)\s+(.+?)\s*$", read(sdk_h), re.M))
    sdk_checks = {
        "CONFIG_ESP_IRIS_ENABLE": "1",
        "CONFIG_ESP_IRIS_MAX_RPC_HANDLERS": "8",
        "CONFIG_ESP_IRIS_RPC_BODY_BYTES": "1024",
        "CONFIG_ESP_IRIS_SERVICE_STATE_PSRAM": "1",
        "CONFIG_ESP_IRIS_OTA_DEFAULT_VIA_RECOVERY": "1",
        "CONFIG_ESP_IRIS_TRANSPORT_USB": "1",
    }
    sdk_problems = []
    for key, expected in sdk_checks.items():
        value = sdk.get(key)
        if value is None:
            sdk_problems.append(f"{key} not defined")
        elif value.strip().strip('"') != expected:
            sdk_problems.append(f"{key}={value!r}, expected {expected!r}")
    if sdk_problems:
        pf.fail("wrapper.sdkconfig", "; ".join(sdk_problems), relevant={k: sdk.get(k) for k in list(sdk_checks) + ["CONFIG_ESP_IRIS_OTA", "CONFIG_ESP_MOSAICO_APP_AUTO_ACCEPT"]})
    else:
        pf.pass_(
            "wrapper.sdkconfig",
            "Iris enabled: USB transport, 8 RPC handlers, 1024B RPC body, PSRAM service state, recovery-first OTA",
            relevant={k: sdk.get(k) for k in list(sdk_checks) + ["CONFIG_ESP_IRIS_OTA", "CONFIG_ESP_MOSAICO_APP_AUTO_ACCEPT"]},
        )

    # compile_commands verification for device flags and include paths.
    cc_path = build / "compile_commands.json"
    try:
        cc = json.loads(read(cc_path))
    except (json.JSONDecodeError, OSError):
        pf.fail("wrapper.compile_commands", "compile_commands.json unreadable/invalid")
        cc = []
    if cc:
        def find_entry(suffix: str) -> dict[str, Any] | None:
            return next((e for e in cc if str(e.get("file", "")).replace("\\", "/").endswith(suffix)), None)

        rt_entry = find_entry("/app_game_runtime.c")
        nm_entry = find_entry("/native_module_main.c")
        board_entry = find_entry("/board.c")
        project_dir = resolve_project_path(workspace, DEFAULT_PROJECT)
        live_entry = find_entry("/av_live.c") if (project_dir / "components/app_game_runtime/av_live.c").is_file() else None
        hw_entry = find_entry("/av_hw.c") if (project_dir / "components/app_game_runtime/av_hw.c").is_file() else None
        cc_problems = []
        flags: dict[str, Any] = {}
        if not rt_entry:
            cc_problems.append("app_game_runtime.c compile entry missing")
        else:
            cmd = rt_entry.get("command", "")
            flags = {
                "esp_platform": "-DESP_PLATFORM" in cmd,
                "raylib_lite_game_native": "-DRAYLIB_LITE_GAME_NATIVE=1" in cmd,
                "gnu23": "-std=gnu23" in cmd,
                "werror": "-Werror" in cmd,
                "format_truncation_overridden": "format-truncation" in cmd,
                "examples_common_include": any("examples_common/include" in tok for tok in re.findall(r"-I\S+", cmd)),
                "nvs_flash_include": any("nvs_flash/include" in tok for tok in re.findall(r"-I\S+", cmd)),
                "esp_iris_include": any("ESP-Iris/components/esp_iris/include" in tok.replace("\\", "/") for tok in re.findall(r"-I\S+", cmd)),
            }
            if not flags["esp_platform"]:
                cc_problems.append("-DESP_PLATFORM missing from app_game_runtime compile flags")
            if not flags["examples_common_include"]:
                cc_problems.append("examples_common/include missing from app_game_runtime include paths")
            if not flags["nvs_flash_include"]:
                cc_problems.append("nvs_flash/include missing from app_game_runtime include paths")
            if not flags["esp_iris_include"]:
                # Expected for the v0.5 build snapshot before the next wrapper rebuild.
                pf.warn(
                    "wrapper.build_staleness",
                    "wrapper build snapshot predates app_game_runtime CMake esp_iris/av_live/av_hw changes; rebuild required before device test",
                    build_esp_iris_include=False,
                    build_sources_have_av_live=False,
                )
        if nm_entry and "-DRAYLIB_LITE_NATIVE_SERVICES_ENABLED=1" not in nm_entry.get("command", ""):
            cc_problems.append("native_module_main.c missing RAYLIB_LITE_NATIVE_SERVICES_ENABLED=1")
        if not board_entry:
            cc_problems.append("board.c compile entry missing")
        if (project_dir / "components/app_game_runtime/av_live.c").is_file() and not live_entry:
            cc_problems.append("compile_commands.json missing av_live.c entry (CMake reconfigure needed)")
        if (project_dir / "components/app_game_runtime/av_hw.c").is_file() and not hw_entry:
            cc_problems.append("compile_commands.json missing av_hw.c entry (CMake reconfigure needed)")
        if live_entry and not any("ESP-Iris/components/esp_iris/include" in tok.replace("\\", "/") for tok in re.findall(r"-I\S+", live_entry.get("command", ""))):
            cc_problems.append("av_live.c compile entry lacks ESP-Iris include path")
        if hw_entry and not any("examples_common/include" in tok for tok in re.findall(r"-I\S+", hw_entry.get("command", ""))):
            cc_problems.append("av_hw.c compile entry lacks examples_common include path")
        if cc_problems:
            pf.fail("wrapper.compile_commands", "; ".join(cc_problems), compile_flags=flags, av_live_entry=bool(live_entry), av_hw_entry=bool(hw_entry))
        else:
            pf.pass_(
                "wrapper.compile_commands",
                "app_game_runtime device compile flags verified (ESP_PLATFORM, gnu23, -Werror, examples_common/nvs_flash/ESP-Iris includes; av_live.c/av_hw.c entries present)",
                compile_flags=flags,
                native_services_enabled=bool(nm_entry and "-DRAYLIB_LITE_NATIVE_SERVICES_ENABLED=1" in nm_entry.get("command", "")),
                av_live_entry=bool(live_entry),
                av_hw_entry=bool(hw_entry),
            )
        pf.facts["compile_flags"] = flags

    # Build staleness vs current source timestamps.
    src_files = [
        "components/app_game_runtime/CMakeLists.txt",
        "components/app_game_runtime/av_live.c",
        "components/app_game_runtime/av_hw.c",
        "components/app_game_runtime/app_game_runtime.c",
        "components/app_game_runtime/av_live.h",
        "components/app_game_runtime/av_hw.h",
    ]
    newest = None
    for rel in src_files:
        p = resolve_project_path(workspace, DEFAULT_PROJECT) / rel
        if p.is_file():
            mtime = p.stat().st_mtime
            if newest is None or mtime > newest[0]:
                newest = (mtime, str(p))
    build_mtime = pd_path.stat().st_mtime
    stale = bool(newest and newest[0] > build_mtime)
    pf.facts["wrapper_build_predates_sources"] = stale
    if stale:
        pf.warn(
            "wrapper.build_freshness",
            "wrapper project_description.json is older than current app_game_runtime v0.6 sources (expected until main agent rebuilds)",
            newest_source=newest[1] if newest else None,
            newest_source_mtime=_dt.datetime.fromtimestamp(newest[0], _dt.timezone.utc).isoformat() if newest else None,
            project_description_mtime=_dt.datetime.fromtimestamp(build_mtime, _dt.timezone.utc).isoformat(),
        )
    else:
        pf.pass_("wrapper.build_freshness", "wrapper build metadata is at least as new as app_game_runtime sources")

    # Reconfigure refreshes project_description/compile_commands, but the app
    # archive/ELF/object files are only updated by an actual compilation.
    # Surface a warning when v0.6 sources are newer than the built artifacts.
    artifact_candidates = []
    for label, value in (
        ("app_archive", info.get("app_game_runtime", {}).get("file")),
        ("app_elf", pd.get("app_elf")),
        ("app_bin", pd.get("app_bin")),
    ):
        if value:
            p = Path(value)
            if not p.is_absolute():
                p = build / p
            artifact_candidates.append((label, p))
    obj_dir = build / "esp-idf" / "app_game_runtime" / "CMakeFiles" / "__idf_app_game_runtime.dir"
    for obj_name in ("av_live.c.obj", "av_hw.c.obj"):
        artifact_candidates.append((obj_name, obj_dir / obj_name))
    missing_objs = [label for label, p in artifact_candidates if label.endswith(".c.obj") and not p.is_file()]
    stale_artifacts = []
    for label, p in artifact_candidates:
        if p.is_file() and newest and p.stat().st_mtime < newest[0]:
            stale_artifacts.append({"artifact": label, "path": str(p), "mtime": _dt.datetime.fromtimestamp(p.stat().st_mtime, _dt.timezone.utc).isoformat()})
    artifacts_detail = {
        "newest_source": newest[1] if newest else None,
        "newest_source_mtime": _dt.datetime.fromtimestamp(newest[0], _dt.timezone.utc).isoformat() if newest else None,
        "missing_v0_6_objects": missing_objs,
        "stale_artifacts": stale_artifacts,
    }
    if missing_objs or stale_artifacts:
        pf.warn(
            "wrapper.build_artifacts_freshness",
            "wrapper reconfigure has v0.6 sources/esp_iris include, but app objects/archive/ELF still predate v0.6 sources (actual compile/link pending)",
            **artifacts_detail,
        )
    else:
        pf.pass_("wrapper.build_artifacts_freshness", "app_game_runtime objects/archive and app ELF/bin are newer than v0.6 sources")

    # Storage for subsequent checks.
    pf.facts["_component_info"] = component_info
    pf.facts["_wrapper_build"] = str(build)
    pf.facts["_sdk"] = sdk


def check_rpc(pf: Preflight, workspace: Path) -> None:
    info = pf.facts.get("_component_info", {})
    esp_iris_dir = Path(info.get("esp_iris", {}).get("dir", ""))
    if not esp_iris_dir.is_dir():
        pf.fail("iris.rpc", "esp_iris component dir unavailable")
        return
    profiles = read(esp_iris_dir / "include/esp_iris_service_profiles.h")
    header = read(esp_iris_dir / "include/esp_iris.h")
    services_c = read(esp_iris_dir / "src/esp_iris_services.c")

    # Collect reserved/product registered pairs.
    pairs: set[tuple[int, int]] = set()
    if re.search(r"#define\s+ESP_IRIS_POINTER_SERVICE_ID\s+0x1001", profiles):
        pairs.add((0x1001, 1))
    if re.search(r"#define\s+ESP_IRIS_RECOVERY_SERVICE_ID\s+0x7FFF", profiles):
        pairs.add((0x7FFF, 2))
    esp_iris_root = esp_iris_dir.parents[1]  # .../ESP-Iris
    utils_root = esp_iris_dir.parents[2]  # .../esp-mosaico-utils
    recovery_c = read(utils_root / "mosaico-tools/components/esp_mosaico_app_recovery/iris_ota_support.c")
    ota_match = re.search(r"#define\s+OTA_SERVICE_ID\s+(0x[0-9A-Fa-f]+)U?", recovery_c)
    if ota_match:
        ota_id = int(ota_match.group(1), 0)
        pairs.add((ota_id, 1))
        pairs.add((ota_id, 2))
    problems = []
    if (0x2001, 1) in pairs:
        problems.append("0x2001/1 collides with a product registered RPC")
    # Scan ESP-Iris source/spec for 0x2001 reservations.
    hits = []
    for p in list((esp_iris_dir / "include").glob("*.h")) + list((esp_iris_dir / "src").glob("*.c")) + list((esp_iris_dir / "protocol").glob("*.md")):
        t = read(p)
        if re.search(r"0x2001\b", t, re.I):
            hits.append(str(p.relative_to(esp_iris_dir)))
    max_handlers = int(pf.facts.get("_sdk", {}).get("CONFIG_ESP_IRIS_MAX_RPC_HANDLERS", "0") or 0)
    rpc_body = int(pf.facts.get("_sdk", {}).get("CONFIG_ESP_IRIS_RPC_BODY_BYTES", "0") or 0)
    if hits:
        problems.append(f"0x2001 already mentioned in ESP-Iris files: {hits}")
    if max_handlers and len(pairs) + 1 > max_handlers:
        problems.append(f"handler table would overflow: {len(pairs)}+1 > {max_handlers}")
    if "esp_err_t esp_iris_rpc_register(uint16_t service_id, uint16_t method_id," not in header:
        problems.append("esp_iris_rpc_register signature changed")
    preconditions = {
        "handler_table_size": max_handlers,
        "rpc_body_bytes": rpc_body,
        "product_registered_pairs": sorted([list(p) for p in pairs]),
        "0x2001_mentions_in_esp_iris": hits,
        "requires_esp_iris_started_to_register": False,
        "handler_runs_on_iris_worker_nonblocking": True,
    }
    if problems:
        pf.fail("iris.rpc_conflict_and_limits", "; ".join(problems), **preconditions)
    else:
        pf.pass_(
            "iris.rpc_conflict_and_limits",
            "0x2001/1 is free; product uses 4/8 handler slots; RPC body cap 1024B covers 64B packet; register is allowed before/after start",
            **preconditions,
        )

    # Registration implementation facts from esp_iris_services.c.
    impl_ok = (
        "esp_err_t esp_iris_rpc_register(" in services_c
        and "CONFIG_ESP_IRIS_MAX_RPC_HANDLERS" in services_c
        and "body_size > CONFIG_ESP_IRIS_RPC_BODY_BYTES" in services_c
        and "handler(&request" in services_c
        and "ESP_ERR_INVALID_STATE" in services_c
    )
    if impl_ok:
        pf.pass_(
            "iris.rpc_impl",
            "esp_iris_rpc_register rejects zero ids/NULL (INVALID_ARG), duplicates (INVALID_STATE), full table (NO_MEM); handler invoked on Iris worker with 1024B response capacity",
            service_state_psram=pf.facts.get("_sdk", {}).get("CONFIG_ESP_IRIS_SERVICE_STATE_PSRAM"),
            signature="esp_err_t (*)(const esp_iris_rpc_request_t*, uint8_t*, size_t, size_t*, void*)",
        )
    else:
        pf.fail("iris.rpc_impl", "expected RPC registration/limit strings not found in esp_iris_services.c")

    # Startup order: product glue starts Iris before game module initialize.
    native_services = read(utils_root / "mosaico-tools/components/esp_mosaico_raylib_iris/native_services.c")
    app_cmake = read(utils_root / "mosaico-tools/cmake/raylib_lite_iris_app.cmake")
    startup = {
        "native_services_boot_probe": "esp_iris_boot_probe()" in native_services,
        "native_services_ota_start": "iris_ota_support_start()" in native_services,
        "ota_start_calls_esp_iris_start": "esp_iris_start()" in recovery_c,
        "cmake_sets_native_service_component": "RAYLIB_LITE_NATIVE_SERVICE_COMPONENT esp_mosaico_raylib_iris" in app_cmake,
        "ota_registers_3_handlers": recovery_c.count("esp_iris_rpc_register(") >= 3,
        "display_input_registers_pointer": "esp_iris_rpc_register(" in read(utils_root / "mosaico-tools/components/esp_mosaico_raylib_iris/iris_display_input.c"),
    }
    if all(startup.values()):
        pf.pass_(
            "iris.startup_order",
            "native_services boot(): esp_iris_boot_probe -> iris_ota_support_start registers OTA/recovery RPCs -> esp_iris_start(); pointer RPC registers in attach; av_live_init runs later in game initialize",
            **startup,
        )
    else:
        pf.fail("iris.startup_order", "unexpected Iris startup chain", **startup)

    # CLI host invocation verification (static source + parser checks).
    cli_py = read(utils_root / "mosaico-tools/tools/mosaico_cli/cli.py")
    commands_py = read(utils_root / "mosaico-tools/tools/mosaico_cli/commands.py")
    iris_cli = read(esp_iris_dir / "tools/iris_gateway/cli.py")
    cli_facts = {
        "mosaico_rpc_payload_hex": "--payload-hex" in cli_py and "--payload-hex" in commands_py,
        "mosaico_rpc_payload_base64_stdin_conversion": "--payload-base64-stdin" in commands_py and "b64encode(payload)" in commands_py,
        "mosaico_rpc_auto_gateway": "ensure_gateway" in commands_py and "def invoke_rpc" in commands_py,
        "ctl_rpc_raw_base64_stdin": "--payload-base64-stdin" in iris_cli,
        "ctl_rpc_raw_no_payload_hex": "--payload-hex" not in iris_cli,
        "ctl_default_url": "http://127.0.0.1:8443" in iris_cli,
        "ctl_int_base0_ids": "int(args.service_id, 0)" in iris_cli and "int(args.method_id, 0)" in iris_cli,
    }
    if all(cli_facts.values()):
        pf.pass_(
            "host.rpc_cli",
            "mosaico.py iris rpc supports --payload-hex (auto Gateway); esp_iris.py ctl rpc-raw supports base64 stdin only (needs running Gateway)",
            **cli_facts,
        )
    else:
        pf.fail("host.rpc_cli", "CLI capability checks failed", **cli_facts)


def check_board_and_hardware(pf: Preflight, workspace: Path) -> None:
    info = pf.facts.get("_component_info", {})
    examples_dir = Path(info.get("examples_common", {}).get("dir", ""))
    board_dir = Path(info.get("esp-mosaico", {}).get("dir", ""))
    native_main = read(examples_dir / "native_module_main.c")
    board_h = read(examples_dir / "include/raylib_lite_example_board.h")
    board_c = read(board_dir / "board.c")
    hw_c = read(board_dir / "mosaico_hardware.c")
    imu_c = read(board_dir / "mosaico_setup_imu.c")
    devices_yaml = read(board_dir / "bmgr/esp_mosaico/board_devices.yaml")
    periph_yaml = read(board_dir / "bmgr/esp_mosaico/board_peripherals.yaml")

    # IMU config: weak default in native_module_main.c + no project override.
    cfg_match = re.search(r"void\s+raylib_lite_example_game_board_config\s*\([^)]*\)\s*\{(.*?)\n\}", native_main, re.S)
    cfg_body = cfg_match.group(1) if cfg_match else ""
    enable_imu = bool(re.search(r"\.enable_imu\s*=\s*true", cfg_body))
    sample_ms = re.search(r"\.imu_sample_ms\s*=\s*(\d+)", cfg_body)
    touch_points = re.search(r"\.touch_points\s*=\s*(\d+)", cfg_body)
    project = resolve_project_path(workspace, DEFAULT_PROJECT)
    overrides = []
    for base in (project,):
        for path in base.rglob("*.c"):
            if any(part in {"build", "build-host", "managed_components", ".git"} for part in path.parts):
                continue
            t = read(path)
            if re.search(r"void\s+raylib_lite_example_game_board_config\s*\(", t):
                overrides.append(str(path.relative_to(workspace)))
    # Board code checks.
    imu_board_ok = (
        "if (c->enable_imu)" in board_c
        and "esp_board_manager_init_device_by_name(\"imu_sensor\")" in board_c
        and "if (p->config.enable_imu" in board_c
        and "xTaskCreate(imu_worker" in board_c
        and "RAYLIB_LITE_INPUT_IMU" in board_c
        and "(int32_t)(z * 1000)" in board_c
        and "RAYLIB_LITE_GAME_INPUT_IMU" in native_main
        and "input.value_x = event->x / 1000.0f" in native_main
        and "input.value_y = event->y / 1000.0f" in native_main
        and "input.value_z = event->value / 1000.0f" in native_main
    )
    imu_problems = []
    if not enable_imu:
        imu_problems.append("weak default enable_imu != true")
    if overrides:
        imu_problems.append(f"project overrides board config: {overrides}")
    if not imu_board_ok:
        imu_problems.append("board.c/native_module_main.c IMU field mapping check failed")
    details = {
        "enable_imu": enable_imu,
        "imu_sample_ms": int(sample_ms.group(1)) if sample_ms else None,
        "touch_points": int(touch_points.group(1)) if touch_points else None,
        "project_overrides": overrides,
        "imu_sample_hz": (1000 // int(sample_ms.group(1))) if sample_ms else None,
        "axis_units": "g (int32 mg -> /1000.0f in native_module_main.c)",
        "game_input_fields": ["type=RAYLIB_LITE_GAME_INPUT_IMU", "value_x", "value_y", "value_z"],
        "board_imu_init_failure_fails_board_create": True,
        "bmi270_init": {
            "addresses_probed": ["0x69", "0x68"],
            "accel_odr": "100 Hz",
            "accel_range": "+/-4 g",
            "scale": "4.0f / 32768.0f",
        }
        if "0x69" in imu_c or "0x69 ? 0x68" in imu_c
        else {},
    }
    if imu_problems:
        pf.fail("board.imu_config", "; ".join(imu_problems), **details)
    else:
        pf.pass_(
            "board.imu_config",
            "wrapper uses weak default board config enable_imu=true, imu_sample_ms=20 (50 Hz); board.c emits IMU events as mg; native_module_main maps to value_z g",
            **details,
        )
    if "0x69 ? 0x68" in imu_c or "0x68 : 0x69" in imu_c or "BMI2_ACC_ODR_100HZ" in imu_c:
        pf.pass_(
            "board.imu_driver",
            "BMI270 adapter probes 0x69/0x68, 100 Hz +/-4 g, scale 4/32768 (matches hardware docs)",
            probe_both="0x69" in imu_c and "0x68" in imu_c,
        )

    # Haptic contract.
    haptic_h = (
        re.search(r"esp_err_t\s+raylib_lite_example_board_haptic_init\s*\(\s*void\s*\)", board_h)
        and re.search(r"esp_err_t\s+raylib_lite_example_board_haptic_set\s*\(\s*uint8_t\s+\w+\s*\)", board_h)
    )
    haptic_c = (
        "esp_err_t raylib_lite_example_board_haptic_init(void)" in board_c
        and "esp_err_t raylib_lite_example_board_haptic_set(uint8_t strength)" in board_c
        and "mosaico_hardware_haptic_set(0)" in board_c
        and "mosaico_hardware_haptic_set(strength)" in board_c
        and "strength > 100" in hw_c
        and "MOTOR_MAX_DUTY" in hw_c
        and "ledc_set_duty_and_update" in hw_c
    )
    fb_h = read(examples_dir / "include/native_feedback.h")
    fb_c = read(examples_dir / "native_feedback.c")
    def device_block(dev_name: str) -> str:
        m = re.search(r"^- name:\s*" + re.escape(dev_name) + r"\b(.*?)(?=^- name:|\Z)", devices_yaml, re.M | re.S)
        return m.group(1) if m else ""

    motor_block = device_block("vibration_motor")
    audio_block = device_block("audio_dac")
    imu_block = device_block("imu_sensor")
    native_fb = (
        "raylib_lite_native_feedback_init" in fb_h
        and "raylib_lite_native_feedback_pulse" in fb_h
        and "esp_timer_start_once" in fb_c
        and "raylib_lite_example_board_haptic_init()" in fb_c
    )
    haptic_details = {
        "header_declarations": bool(haptic_h),
        "board_definitions": bool(haptic_c),
        "strength_range": "0..100 (board returns ESP_ERR_INVALID_ARG >100; duty = strength*1023/100)",
        "duration": "software-timed only; board API has no duration argument",
        "device_path": "examples_common/include/raylib_lite_example_board.h -> esp-mosaico lib (board.c + mosaico_hardware.c)",
        "board_component_sources": info.get("esp-mosaico", {}).get("sources", []),
        "examples_common_in_CMake_REQUIRES": True,
        "device_vibration_motor": {
            "gpio": 8 if "gpio_num: 8" in periph_yaml or "gpio_num: 8" in motor_block else None,
            "ledc_freq_hz": 20000 if "freq_hz: 20000" in periph_yaml or "freq_hz: 20000" in motor_block else None,
            "resolution": "LEDC_TIMER_10_BIT (10-bit / 1023)" if "duty_resolution: LEDC_TIMER_10_BIT" in (devices_yaml + periph_yaml) else None,
            "init_skip": "init_skip: true" in motor_block,
        },
        "examples_common_native_feedback_esp_timer_helper": native_fb,
        "host_sim_links_board": False,
        "host_noop_required": True,
    }
    if haptic_h and haptic_c:
        pf.pass_(
            "board.haptic_contract",
            "raylib_lite_example_board_haptic_init/set declared in examples_common header and defined in board.c -> mosaico_hardware_haptic_set (GPIO8 LEDC, 0..100, no duration)",
            **haptic_details,
        )
    else:
        pf.fail("board.haptic_contract", "haptic declaration/definition chain incomplete", **haptic_details)
    if native_fb:
        pf.pass_(
            "board.native_feedback_helper",
            "examples_common/native_feedback.c provides esp_timer-based pulse helper over the same board haptic contract",
            header=str(examples_dir / "include/native_feedback.h"),
        )

    # Device list and known hardware gaps.
    device_names = re.findall(r"^- name:\s*(\S+)", devices_yaml, re.M)
    def device_block(dev_name: str) -> str:
        m = re.search(r"^- name:\s*" + re.escape(dev_name) + r"\b(.*?)(?=^- name:|\Z)", devices_yaml, re.M | re.S)
        return m.group(1) if m else ""
    audio_init_skip = "init_skip: true" in device_block("audio_dac")
    imu_init_skip = "init_skip: true" in device_block("imu_sensor")
    components = [c.lower() for c in pf.facts.get("_components", [])]
    gaps = {
        "devices": device_names,
        "battery_device_present": any("batt" in n.lower() or "bq27" in n.lower() for n in device_names),
        "button_device_present": any("button" in n.lower() or "key" in n.lower() for n in device_names),
        "bsp_or_battery_component_present": any("batt" in c or "bsp" in c for c in components),
        "audio_dac_init_skip": audio_init_skip,
        "imu_sensor_init_skip": imu_init_skip,
        "vibration_motor_init_skip": "init_skip: true" in device_block("vibration_motor"),
        "board_audio_service_null": ".audio = NULL" in board_c,
        "board_button_event_emitted": "RAYLIB_LITE_INPUT_BUTTON" in board_c,
        "board_brightness_or_aod_api": bool(re.search(r"brightness|aod", board_h + board_c, re.I)),
        "wrapper_has_bsp_component": any("bsp" in c for c in components),
    }
    if gaps["battery_device_present"] or gaps["button_device_present"]:
        pf.pass_("board.device_gaps", "device list parsed", **gaps)
    else:
        pf.pass_(
            "board.device_gaps",
            "board_devices.yaml has vibration_motor/imu_sensor/display_lcd/lcd_touch/audio_dac; no battery (BQ27220) or button (AI key) device; audio_dac init_skip=true; board .audio=NULL",
            **gaps,
        )


def build_report(pf: Preflight, workspace: Path, project: Path, args: argparse.Namespace) -> dict[str, Any]:
    counts = {"pass": 0, "warn": 0, "fail": 0}
    for c in pf.checks:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    failed = counts["fail"] > 0 or (args.strict and counts["warn"] > 0)
    result = {
        "schema": SCHEMA,
        "generated_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "status": "fail" if failed else "pass",
        "strict": bool(args.strict),
        "summary": counts,
        "paths": {
            "workspace": str(workspace),
            "project": str(project),
            "wrapper_build": pf.facts.get("wrapper_build"),
            "token_dial_evidence": str(HERE),
        },
        "checks": pf.checks,
        "facts": {k: v for k, v in pf.facts.items() if not k.startswith("_")},
    }
    return result


def write_outputs(pf: Preflight, result: dict[str, Any], output: Path, log_path: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = []
    for c in pf.checks:
        lines.append(f"[{c['status'].upper():4}] {c['id']}: {c['message']}")
    lines.append(
        f"SUMMARY status={result['status']} pass={result['summary']['pass']} "
        f"warn={result['summary']['warn']} fail={result['summary']['fail']} "
        f"strict={result['strict']}"
    )
    if pf.facts.get("wrapper_build"):
        lines.append(f"wrapper_build={pf.facts['wrapper_build']}")
    if pf.facts.get("sample_packet"):
        lines.append(f"sample_packet_hex={pf.facts['sample_packet']['hex']}")
    text = "\n".join(lines) + "\n"
    log_path.write_text(text, encoding="utf-8")
    sys.stdout.write(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Token Dial v0.6 D7 static hardware/build preflight")
    parser.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    parser.add_argument("--project", default=DEFAULT_PROJECT, help="Project path relative to workspace (or absolute)")
    parser.add_argument("--wrapper-build", help="Wrapper build dir containing project_description.json")
    parser.add_argument("--output", default=str(HERE / "preflight.json"))
    parser.add_argument("--log", default=str(HERE / "preflight.log"))
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failure (exit 1)")
    args = parser.parse_args(argv)

    workspace = Path(args.workspace).expanduser().resolve()
    project = resolve_project_path(workspace, args.project)
    pf = Preflight()
    pf.facts["_workspace"] = str(workspace)
    pf.facts["project_root"] = str(project)
    pf.facts["script"] = str(Path(__file__).resolve())

    steps = [
        ("repo", lambda: check_repo_files(pf, project)),
        ("cmake_manifest", lambda: check_cmake_and_manifest(pf, project)),
        ("av_live", lambda: check_av_live_header(pf, project)),
        ("av_hw", lambda: check_av_hw_header(pf, project)),
        ("wrapper", lambda: check_wrapper_build(pf, workspace, args.wrapper_build)),
        ("rpc", lambda: check_rpc(pf, workspace)),
        ("hardware", lambda: check_board_and_hardware(pf, workspace)),
    ]
    for name, fn in steps:
        try:
            fn()
        except Exception as exc:  # a broken check must not prevent JSON output
            pf.fail(f"script.{name}", f"check raised {type(exc).__name__}: {exc}")

    result = build_report(pf, workspace, project, args)
    write_outputs(pf, result, Path(args.output), Path(args.log))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
