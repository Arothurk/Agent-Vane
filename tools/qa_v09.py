#!/usr/bin/env python3
"""Token Dial v0.9 QA harness: Refined Display + Control Settings + RPC + LIVE.

Reuses qa_v08 / qa_v03 helpers (GatewaySession, DeviceDriver, Logger,
PushRunner, decode_frame, chevron_pixels, selected_tab, snapshot_windows,
ring_matches, lens_ring_matches, snapshot_provenance).  v0.9 adds:

1. Initial MAIN DEMO CLAUDE NORMAL lens 0 check (ring 65.7, no chevron,
   demo topbar, 3 lens dots active index 0, SIGNAL accent cap, safety).
2. Settings UI direct-touch:
   - HUB -> DISPLAY subpage (6 rows), pixel row/ink probe, chevron, safety.
   - tap DISPLAY row1 (240,190): Large type 0->1 via RPC GET (0x2001/3),
     tap again back to 0.
   - tap DISPLAY row4 accent control right (400,352): GET confirms
     accent_theme 0->1 (CYAN); screenshot subpage; back to MAIN and verify
     cyan cap/active dot pixels (vs default SIGNAL); restore accent=0 via SET.
   - HUB -> SYSTEM subpage (5 rows) -> About row4 (240,395) -> ABOUT;
     back chevron 3x SYSTEM -> HUB -> MAIN checks.
3. RPC config/control over official `mosaico.py iris rpc 0x2001 ...`:
   - GET prefs (24B AVC1) defaults; SET accent=2 AMBER, show_30d=0,
     default_lens=1 -> 0x00; GET confirm; MAIN amber/two-dot screenshot;
     horizontal swipes cycle only 5H/WK rings (no 30D) and return to 5H.
   - illegal SET (brightness=5 / accent=9) -> 0x01 and GET unchanged.
   - SET show_30d=1 accent=2 -> ACTION lens 1/2 screenshots (ring 42.7/72.7),
     ACTION detail tab=1 (accent-aware selected tab), ACTION hub, ACTION main,
     illegal ACTION rejected; SET defaults -> GET; restore MAIN lens 0.
4. Real OpenCode LIVE smoke (own push_service, real credentials):
   - first tick must succeed or the run is explicitly blocked (never fake PASS).
   - live_main_v09 (5H ring matches snapshot hero), live_main_wk_v09,
     live_main_30d_v09 (if extra exists); live_main_t1 after >16s checks
     refreshed heartbeat/snapshot; stop own service -> after_stop_demo ->
     final_main_demo (DEMO CLAUDE 64%, safety).
5. Outputs: device_matrix.json (checks/screenshots/gestures/rpc_calls/rpc/live/
   cleanup), summary.md, run.log, environment.json, snapshots/t0+t1 PNGs.

No restart/flash/serial.  Does not touch other gateways/services; cleanup
stops only the push_service and GatewaySession started by this run.
--self-test runs fully offline (no device/network/build).
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Mapping

SCRIPT_PATH = Path(__file__).resolve()
TOOLS_DIR = SCRIPT_PATH.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import qa_v08 as q8  # noqa: E402

q3 = q8.q3
q5 = q8.q5
q6 = q8.q6

TOKEN_DIAL_ROOT = SCRIPT_PATH.parents[1]
DEFAULT_OUT_ROOT = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.9"
TOOL_NAME = "token_dial/tools/qa_v09.py"
VERSION = "1.0"
MIN_VERSION = (0, 9)

# ---------------------------------------------------------------------------
# Geometry (contract: av_hub_screen.c fixed layout / av_subpage_hit_*)
# ---------------------------------------------------------------------------
TAP_DIAL = q8.TAP_DIAL
TAP_BACK = q8.TAP_BACK
HUB_TILE_DISPLAY = (128, 159)   # tile 01 DISPLAY (top-left)
# v0.8/v0.9 HUB stays a 2x3 row-major grid (hs_hub_tile_rect: col=row%2,
# grid_row=row/2; AV_SUB_SYSTEM=4): tile 05 SYSTEM is bottom-left (128,371);
# (336,371) is tile 06 PAIR.
HUB_TILE_SYSTEM = (128, 371)
HUB_TILE_PAIR = (336, 371)
DISPLAY_CENTERS_6 = (
    (240, 136), (240, 190), (240, 244),
    (240, 298), (240, 352), (240, 406),
)
SYSTEM_CENTERS_5 = (
    (240, 147), (240, 209), (240, 271),
    (240, 333), (240, 395),
)
DISPLAY_LARGE_ROW_CENTER = (240, 190)   # row1 toggle (Large type)
DISPLAY_ACCENT_RIGHT = (400, 352)       # row4 Accent control, x>=300 -> +1
SYSTEM_ABOUT_CENTER = (240, 395)        # row4 About
# count -> (y0, row_h, gap)
ROW_LAYOUTS: dict[int, tuple[int, int, int]] = {
    6: (112, 48, 6),
    5: (120, 54, 8),
    4: (121, 70, 10),
    3: (136, 84, 18),
    2: (169, 98, 18),
}
RING_SWEEP_OFFSET = q8.RING_SWEEP_OFFSET  # 1.7
RING_TOL = q8.RING_TOL                    # 2.6
# DEMO ring-sweep probe readings (remaining pct + ~1.7 cap offset)
DEMO_RING_PROBE = {"5H": 65.7, "WK": 42.7, "30D": 72.7}
DEMO_LEFT_PCT = {"5H": 64.0, "WK": 41.0, "30D": 71.0}

# ---------------------------------------------------------------------------
# Accent palette (contract: av_theme.h av_accent_color)
# ---------------------------------------------------------------------------
ACCENT_THEMES: tuple[tuple[str, tuple[int, int, int]], ...] = (
    ("signal", (199, 255, 58)),
    ("cyan", (77, 232, 255)),
    ("amber", (255, 196, 0)),
    ("violet", (176, 140, 255)),
    ("coral", (255, 110, 100)),
)
ACCENT_CLASSES = tuple(name for name, _ in ACCENT_THEMES)

# ---------------------------------------------------------------------------
# AVC1 prefs / ACTION protocol (contract: av_remote.h)
# ---------------------------------------------------------------------------
RPC_SERVICE_ID = "0x2001"
RPC_METHOD_SET_PREFS = 2
RPC_METHOD_GET_PREFS = 3
RPC_METHOD_ACTION = 4
AVC1_LEN = 24
AVC1_MAGIC = b"AVC1"
AVC1_VERSION = 1

DEFAULT_PREFS: dict[str, int] = {
    "lang": 0,
    "large_type": 0,
    "reduce_motion": 0,
    "aod_enabled": 0,
    "brightness": 60,
    "sound_on": 0,
    "sound_volume": 35,
    "sound_tone": 0,
    "adaptive_chime": 0,
    "haptics_on": 1,
    "haptics_strength": 1,
    "dnd": 1,
    "face_dnd": 1,
    "accent_theme": 0,
    "show_30d": 1,
    "default_lens": 0,
}
AVC1_FIELD_OFFSETS: dict[str, int] = {
    "lang": 6,
    "large_type": 7,
    "reduce_motion": 8,
    "aod_enabled": 9,
    "brightness": 10,
    "sound_on": 11,
    "sound_volume": 12,
    "sound_tone": 13,
    "adaptive_chime": 14,
    "haptics_on": 15,
    "haptics_strength": 16,
    "dnd": 17,
    "face_dnd": 18,
    "accent_theme": 19,
    "show_30d": 20,
    "default_lens": 21,
}
AVC1_RANGES: dict[str, tuple[int, int]] = {
    "lang": (0, 1),
    "large_type": (0, 1),
    "reduce_motion": (0, 1),
    "aod_enabled": (0, 1),
    "brightness": (20, 100),
    "sound_on": (0, 1),
    "sound_volume": (20, 100),
    "sound_tone": (0, 1),
    "adaptive_chime": (0, 1),
    "haptics_on": (0, 1),
    "haptics_strength": (0, 1),
    "dnd": (0, 1),
    "face_dnd": (0, 1),
    "accent_theme": (0, 4),
    "show_30d": (0, 1),
    "default_lens": (0, 2),
}

ACTION_SET_LENS = 1
ACTION_MAIN = 2
ACTION_DETAIL = 3
ACTION_HUB = 4
ACTION_ABOUT = 5
ACTION_DESCRIPTIONS = {
    ACTION_SET_LENS: "set lens arg 0/1/2 (5H/WK/30D)",
    ACTION_MAIN: "go MAIN (arg 0)",
    ACTION_DETAIL: "go DETAIL arg 0/1/2 (PULSE/LEDGER/LOG)",
    ACTION_HUB: "go HUB (arg 0)",
    ACTION_ABOUT: "go ABOUT (arg 0)",
}
STATUS_ACCEPTED = 0x00
STATUS_REJECTED = 0x01


def now_iso() -> str:
    return q3.iso_now()


def merge_prefs(prefs: Mapping[str, Any] | None = None) -> dict[str, int]:
    merged: dict[str, Any] = dict(DEFAULT_PREFS)
    if prefs:
        merged.update(prefs)
    return merged  # type: ignore[return-value]


def validate_prefs(prefs: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    for field, (lo, hi) in AVC1_RANGES.items():
        if field not in prefs:
            errors.append(f"missing {field}")
            continue
        value = prefs[field]
        if isinstance(value, bool) or not isinstance(value, int):
            errors.append(f"{field} not int: {value!r}")
        elif not (lo <= value <= hi):
            errors.append(f"{field}={value} out of range {lo}..{hi}")
    return errors


def pack_avc1(prefs: Mapping[str, Any] | None = None, *, validate: bool = True) -> bytes:
    """Pack persisted prefs into the 24-byte AVC1 block (little-endian bytes).

    Partial dicts are merged over DEFAULT_PREFS.  ``validate=False`` is used
    only to build deliberate out-of-range request bytes for rejection tests.
    """
    values = merge_prefs(prefs)
    if validate:
        errors = validate_prefs(values)
        if errors:
            raise ValueError("invalid prefs: " + "; ".join(errors))
    out = bytearray(AVC1_LEN)
    out[0:4] = AVC1_MAGIC
    out[4] = AVC1_VERSION
    out[5] = 0
    for field, offset in AVC1_FIELD_OFFSETS.items():
        value = values.get(field, 0)
        if isinstance(value, bool) or not isinstance(value, int) or not (0 <= value <= 255):
            raise ValueError(f"{field} must be an integer byte 0..255")
        out[offset] = value
    out[22] = 0
    out[23] = 0
    return bytes(out)


def unpack_avc1(data: bytes | bytearray) -> dict[str, int]:
    if not isinstance(data, (bytes, bytearray)) or len(data) != AVC1_LEN:
        raise ValueError(f"AVC1 must be {AVC1_LEN} bytes, got {len(data) if data is not None else 'None'}")
    return {field: int(data[offset]) for field, offset in AVC1_FIELD_OFFSETS.items()}


def validate_avc1(data: bytes | bytearray | None) -> tuple[bool, list[str], dict[str, int] | None]:
    """Strictly validate a 24B AVC1 block per contract (magic/version/reserved/
    bools<=1/ranges).  Returns (ok, errors, fields-or-None)."""
    errors: list[str] = []
    if not isinstance(data, (bytes, bytearray)):
        return False, ["payload is not bytes"], None
    if len(data) != AVC1_LEN:
        return False, [f"length {len(data)} != {AVC1_LEN}"], None
    if bytes(data[0:4]) != AVC1_MAGIC:
        errors.append(f"bad magic {bytes(data[0:4])!r}")
    if data[4] != AVC1_VERSION:
        errors.append(f"bad version {data[4]}")
    if data[5] != 0:
        errors.append(f"reserved[5]={data[5]} must be 0")
    if data[22] != 0 or data[23] != 0:
        errors.append(f"reserved[22..23]={data[22]},{data[23]} must be 0")
    fields = unpack_avc1(data)
    for field, (lo, hi) in AVC1_RANGES.items():
        value = fields[field]
        if not (lo <= value <= hi):
            errors.append(f"{field}={value} out of range {lo}..{hi}")
    if errors:
        return False, errors, None
    return True, [], fields


def validate_action(action: int, arg: int) -> bool:
    if isinstance(action, bool) or isinstance(arg, bool):
        return False
    if not isinstance(action, int) or not isinstance(arg, int):
        return False
    if not (1 <= action <= 5) or not (0 <= arg <= 255):
        return False
    if action in (ACTION_SET_LENS, ACTION_DETAIL):
        return arg <= 2
    return arg == 0


def pack_action(action: int, arg: int = 0, *, validate: bool = True) -> bytes:
    if validate and not validate_action(action, arg):
        raise ValueError(f"invalid ACTION action={action} arg={arg}")
    if not (0 <= int(action) <= 255 and 0 <= int(arg) <= 255):
        raise ValueError("ACTION action/arg must be bytes")
    return bytes([int(action), int(arg), 0, 0])


def parse_status(data: bytes | bytearray | None) -> tuple[int | None, str | None]:
    if data is None:
        return None, "no response payload"
    if len(data) != 1:
        return None, f"expected 1 status byte, got {len(data)}"
    value = data[0]
    if value not in (STATUS_ACCEPTED, STATUS_REJECTED):
        return None, f"invalid status byte 0x{value:02x}"
    return value, None


# ---------------------------------------------------------------------------
# Generic official RPC helper: `mosaico.py iris rpc 0x2001 <method> ... --json`
# ---------------------------------------------------------------------------
def parse_rpc_payload(parsed: Any) -> tuple[bytes | None, str | None]:
    """Extract raw RPC response bytes from the official CLI JSON object.

    Primary field: ``response.payload_base64`` (base64).  Compatibility:
    ``response.bytes`` (list of ints / base64 string), ``response.payload_hex``
    and a top-level ``payload_base64``.
    """
    if not isinstance(parsed, Mapping):
        return None, "cli_output_not_json_object"
    if parsed.get("ok") is False:
        message = parsed.get("error") or parsed.get("message") or "cli_reported_not_ok"
        return None, str(message)[:240]
    candidates: list[Mapping[str, Any]] = []
    response = parsed.get("response")
    if isinstance(response, Mapping):
        candidates.append(response)
    candidates.append(parsed)

    for candidate in candidates:
        if candidate.get("error"):
            return None, f"rpc_error:{str(candidate.get('error'))[:200]}"
        b64 = candidate.get("payload_base64")
        if isinstance(b64, str):
            try:
                return base64.b64decode(b64, validate=True), None
            except Exception as exc:  # noqa: BLE001
                return None, f"invalid_payload_base64:{exc}"
        if "bytes" in candidate:
            raw = candidate.get("bytes")
            if isinstance(raw, (list, tuple)) and all(
                isinstance(item, int) and not isinstance(item, bool) and 0 <= item <= 255
                for item in raw
            ):
                return bytes(raw), None
            if isinstance(raw, str):
                try:
                    return base64.b64decode(raw, validate=True), None
                except Exception:  # noqa: BLE001
                    try:
                        return bytes.fromhex(raw), None
                    except ValueError:
                        pass
        hex_value = candidate.get("payload_hex")
        if isinstance(hex_value, str):
            try:
                return bytes.fromhex(hex_value), None
            except ValueError as exc:
                return None, f"invalid_payload_hex:{exc}"
    return None, "missing_response_payload"


def parse_status_envelope(parsed: Any) -> tuple[int | None, str | None, bytes | None]:
    data, err = parse_rpc_payload(parsed)
    if err is not None:
        return None, err, None
    status, serr = parse_status(data)
    return status, serr, data


class RpcClient:
    """Official CLI raw RPC client with call recording for evidence."""

    def __init__(
        self,
        *,
        python_exe: str,
        workspace: Path,
        rel_project: str,
        env: Mapping[str, str],
        device_id: str,
        timeout: float = 15.0,
        call: Callable[..., dict[str, Any]] | None = None,
        logger: Any = None,
    ) -> None:
        self.python_exe = python_exe
        self.workspace = Path(workspace)
        self.rel_project = rel_project
        self.env = dict(env)
        self.device_id = device_id
        self.timeout = float(timeout)
        self.call = call if call is not None else q3.mosaico_json
        self.logger = logger
        self.calls: list[dict[str, Any]] = []

    def rpc_arguments(self, method: int, payload: bytes = b"") -> list[str]:
        return [
            "iris", "rpc", RPC_SERVICE_ID, str(int(method)),
            "--payload-hex", bytes(payload).hex(),
            "--project", self.rel_project,
            "--device-id", self.device_id,
            "--json",
        ]

    def raw(self, method: int, payload: bytes = b"", *, label: str = "") -> dict[str, Any]:
        payload = bytes(payload)
        args = self.rpc_arguments(method, payload)
        started = time.monotonic()
        try:
            res = self.call(
                self.python_exe, self.workspace, self.env, args, timeout=self.timeout,
            )
        except Exception as exc:  # noqa: BLE001
            res = {
                "ok": False, "exit_code": -1, "json": None,
                "error": f"{type(exc).__name__}: {exc}",
                "elapsed_seconds": round(time.monotonic() - started, 2),
            }
        elapsed = res.get("elapsed_seconds") if isinstance(res, Mapping) else None
        transport_ok = bool(isinstance(res, Mapping) and res.get("ok") is True)
        parsed = res.get("json") if isinstance(res, Mapping) else None
        data: bytes | None = None
        error: str | None = None
        if transport_ok:
            data, error = parse_rpc_payload(parsed)
        else:
            detail = None
            if isinstance(parsed, Mapping):
                detail = parsed.get("error") or parsed.get("message")
            if detail is None and isinstance(res, Mapping):
                detail = res.get("error") or res.get("stderr_tail")
            exit_code = res.get("exit_code") if isinstance(res, Mapping) else "?"
            error = f"cli_failed:{str(detail)[:200]}" if detail else f"cli_failed:exit={exit_code}"
        ok = transport_ok and data is not None and error is None
        record: dict[str, Any] = {
            "seq": len(self.calls) + 1,
            "label": label,
            "service": RPC_SERVICE_ID,
            "method": int(method),
            "payload_hex": payload.hex(),
            "response_hex": data.hex() if data is not None else None,
            "response_bytes": len(data) if data is not None else 0,
            "transport_ok": transport_ok,
            "ok": ok,
            "error": error,
            "exit_code": res.get("exit_code") if isinstance(res, Mapping) else None,
            "elapsed_seconds": elapsed,
            "arguments": args,
        }
        if isinstance(parsed, Mapping):
            record["cli_status"] = parsed.get("status")
            record["gateway_started"] = parsed.get("gateway_started")
        if not ok and self.logger is not None:
            self.logger.warn(f"rpc {label or method} failed: {error}")
        self.calls.append(record)
        return record

    def get_prefs(self, label: str = "get_prefs") -> tuple[dict[str, int] | None, dict[str, Any]]:
        record = self.raw(RPC_METHOD_GET_PREFS, b"", label=label)
        if not record.get("ok"):
            return None, record
        data = bytes.fromhex(record["response_hex"]) if record.get("response_hex") is not None else None
        valid, errors, fields = validate_avc1(data)
        record["avc1_valid"] = bool(valid)
        if valid and fields is not None:
            return fields, record
        record["ok"] = False
        record["error"] = "invalid_avc1:" + "; ".join(errors)
        if self.logger is not None:
            self.logger.warn(f"rpc {label} invalid AVC1: {record['error']}")
        return None, record

    def get_prefs_until(
        self,
        predicate: Callable[[dict[str, int]], bool],
        *,
        label: str = "get_prefs",
        attempts: int = 3,
        delay: float = 0.25,
    ) -> tuple[dict[str, int] | None, dict[str, Any]]:
        prefs: dict[str, int] | None = None
        record: dict[str, Any] = {}
        attempts = max(1, int(attempts))
        for attempt in range(attempts):
            call_label = label if attempt == 0 else f"{label}#retry{attempt + 1}"
            prefs, record = self.get_prefs(call_label)
            if prefs is not None and predicate(prefs):
                return prefs, record
            if attempt + 1 < attempts and delay > 0:
                time.sleep(delay)
        return prefs, record

    def _send_status_request(
        self, method: int, payload: bytes, label: str,
    ) -> tuple[int | None, dict[str, Any]]:
        record = self.raw(method, payload, label=label)
        if not record.get("ok"):
            return None, record
        data = bytes.fromhex(record["response_hex"]) if record.get("response_hex") is not None else None
        status, err = parse_status(data)
        record["status_byte"] = status
        record["accepted"] = status == STATUS_ACCEPTED
        if err is not None:
            record["ok"] = False
            record["error"] = "status:" + err
        return status, record

    def set_prefs(
        self,
        prefs: Mapping[str, Any] | None = None,
        *,
        label: str = "set_prefs",
        validate: bool = True,
    ) -> tuple[int | None, dict[str, Any]]:
        try:
            payload = pack_avc1(prefs, validate=validate)
        except ValueError as exc:
            record = {
                "seq": len(self.calls) + 1, "label": label, "service": RPC_SERVICE_ID,
                "method": RPC_METHOD_SET_PREFS, "ok": False, "transport_ok": False,
                "error": f"pack_error:{exc}", "payload_hex": None, "response_hex": None,
                "response_bytes": 0,
            }
            self.calls.append(record)
            return None, record
        return self._send_status_request(RPC_METHOD_SET_PREFS, payload, label)

    def action(
        self, action: int, arg: int = 0, *, label: str = "action", validate: bool = True,
    ) -> tuple[int | None, dict[str, Any]]:
        try:
            payload = pack_action(action, arg, validate=validate)
        except ValueError as exc:
            record = {
                "seq": len(self.calls) + 1, "label": label, "service": RPC_SERVICE_ID,
                "method": RPC_METHOD_ACTION, "ok": False, "transport_ok": False,
                "error": f"pack_error:{exc}", "payload_hex": None, "response_hex": None,
                "response_bytes": 0,
            }
            self.calls.append(record)
            return None, record
        return self._send_status_request(RPC_METHOD_ACTION, payload, label)


# ---------------------------------------------------------------------------
# Pixel probes (accent classes, cap, lens dots, tab strip, subpage rows)
# ---------------------------------------------------------------------------
def accent_class(r: int, g: int, b: int) -> str | None:
    """Classify a pixel into one of the five contract accent families."""
    if g >= 170 and g - r >= 25 and g - b >= 90 and r >= 100:
        return "signal"
    if b >= 200 and g >= 160 and r <= 170 and b - r >= 50 and g - r >= 30:
        return "cyan"
    if r >= 190 and r - g >= 35 and g - b >= 80 and g >= 120:
        return "amber"
    if b >= 185 and r >= 110 and b - g >= 50 and b - r >= 15:
        return "violet"
    if r >= 190 and 50 <= g <= 150 and 50 <= b <= 150 and r - g >= 85 and r - b >= 85:
        return "coral"
    return None


_CAP_ZONE_OFFSETS: list[int] | None = None


def _cap_zone_offsets() -> list[int]:
    """Byte offsets of the ring annulus zone r=130..176, y=72..412 (excludes
    topbar DEMO/SYNC cyan and inner dial text/dots)."""
    global _CAP_ZONE_OFFSETS
    if _CAP_ZONE_OFFSETS is None:
        offsets: list[int] = []
        for y in range(72, 412):
            dy = y - 230.0
            for x in range(0, 480):
                dx = x - 239.5
                r2 = dx * dx + dy * dy
                if 130.0 * 130.0 <= r2 <= 176.0 * 176.0:
                    offsets.append((y * 480 + x) * 3)
        _CAP_ZONE_OFFSETS = offsets
    return _CAP_ZONE_OFFSETS


def _empty_accent_counts() -> dict[str, int]:
    return {name: 0 for name in ACCENT_CLASSES}


def cap_accent_probe(rgb: bytes) -> dict[str, int]:
    counts = _empty_accent_counts()
    if len(rgb) != 480 * 480 * 3:
        return counts
    for offset in _cap_zone_offsets():
        cls = accent_class(rgb[offset], rgb[offset + 1], rgb[offset + 2])
        if cls is not None:
            counts[cls] += 1
    return counts


def dominant_accent(counts: Mapping[str, int]) -> tuple[str | None, int]:
    best_name: str | None = None
    best_val = 0
    for name in ACCENT_CLASSES:
        value = int(counts.get(name, 0) or 0)
        if value > best_val:
            best_name, best_val = name, value
    return best_name, best_val


def content_accent_probe(rgb: bytes) -> dict[str, int]:
    counts = _empty_accent_counts()
    if len(rgb) != 480 * 480 * 3:
        return counts
    for y in range(70, 440):
        row = y * 480
        for x in range(0, 480):
            o = (row + x) * 3
            cls = accent_class(rgb[o], rgb[o + 1], rgb[o + 2])
            if cls is not None:
                counts[cls] += 1
    return counts


def lens_dots_probe(rgb: bytes) -> dict[str, Any]:
    """Probe the lens indicator row (y=133; 3 dots at x=232/240/248 or 2 dots
    at x=236/244 when show_30d=false).  Counts all dots via dim tick pixels and
    identifies the active accent-colored dot."""
    empty = {"count": 0, "dots": [], "active_index": -1, "active_class": None}
    if len(rgb) != 480 * 480 * 3:
        return empty
    cols: list[tuple[int, bool]] = []
    for x in range(215, 266):
        inked = False
        for y in range(128, 139):
            o = (y * 480 + x) * 3
            if max(rgb[o], rgb[o + 1], rgb[o + 2]) > 35:
                inked = True
                break
        cols.append((x, inked))
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for x, inked in cols:
        if inked and start is None:
            start = x
        elif not inked and start is not None:
            runs.append((start, x - 1))
            start = None
    if start is not None:
        runs.append((start, 215 + len(cols) - 1))
    dots: list[dict[str, Any]] = []
    for x0, x1 in runs:
        width = x1 - x0 + 1
        if not (2 <= width <= 9):
            continue
        counts = _empty_accent_counts()
        peak = 0
        for y in range(128, 139):
            for x in range(x0, x1 + 1):
                o = (y * 480 + x) * 3
                r, g, b = rgb[o], rgb[o + 1], rgb[o + 2]
                peak = max(peak, r, g, b)
                cls = accent_class(r, g, b)
                if cls is not None:
                    counts[cls] += 1
        cls, count = dominant_accent(counts)
        dots.append({
            "x0": x0, "x1": x1, "cx": round((x0 + x1) / 2.0, 1), "peak": peak,
            "accent_class": cls if count >= 4 else None,
            "accent_counts": counts,
        })
    active_index = -1
    active_class: str | None = None
    best = 0
    for index, dot in enumerate(dots):
        cls = dot.get("accent_class")
        if cls is not None:
            count = int(dot["accent_counts"][cls])
            if count > best:
                best = count
                active_index = index
                active_class = cls
    return {"count": len(dots), "dots": dots, "active_index": active_index, "active_class": active_class}


TAB_BOUNDS = ((28, 169), (169, 311), (311, 452))


def tab_accent_probe(rgb: bytes) -> dict[str, Any]:
    """Accent-aware tab strip probe (y=72..106).  The selected tab is the
    accent-filled pill even when accent_theme != 0 (amber/cyan/...)."""
    tab_counts = {name: [0, 0, 0] for name in ACCENT_CLASSES}
    totals = [0, 0, 0]
    if len(rgb) == 480 * 480 * 3:
        for tab_idx, (x0, x1) in enumerate(TAB_BOUNDS):
            for y in range(72, 106):
                row = y * 480
                for x in range(x0, x1):
                    o = (row + x) * 3
                    cls = accent_class(rgb[o], rgb[o + 1], rgb[o + 2])
                    if cls is not None:
                        tab_counts[cls][tab_idx] += 1
                        totals[tab_idx] += 1
    best = max(range(3), key=lambda i: totals[i]) if any(totals) else -1
    selected = best if best >= 0 and totals[best] >= 500 else -1
    selected_class = None
    if selected >= 0:
        selected_class, _ = dominant_accent({name: tab_counts[name][selected] for name in ACCENT_CLASSES})
    return {
        "tab_accent": tab_counts,
        "tab_accent_totals": totals,
        "selected_tab_accent": selected,
        "selected_tab_accent_class": selected_class,
    }


def analyze_v09_rgb(rgb: bytes) -> dict[str, Any]:
    cap_counts = cap_accent_probe(rgb)
    cap_dom, cap_dom_n = dominant_accent(cap_counts)
    content_counts = content_accent_probe(rgb)
    dots = lens_dots_probe(rgb)
    tabs = tab_accent_probe(rgb)
    return {
        "cap_accent": cap_counts,
        "cap_accent_dominant": cap_dom if cap_dom_n > 0 else None,
        "cap_accent_dominant_px": cap_dom_n,
        "content_accent": content_counts,
        "lens_dots": dots,
        "tab_accent": tabs["tab_accent"],
        "tab_accent_totals": tabs["tab_accent_totals"],
        "selected_tab_accent": tabs["selected_tab_accent"],
        "selected_tab_accent_class": tabs["selected_tab_accent_class"],
    }


def decode_frame_v09(path: Path) -> dict[str, Any]:
    frame = q8.decode_frame(path)
    width, height, rgb = q3.decode_png_rgb(path)
    if width == 480 and height == 480 and len(rgb) == 480 * 480 * 3:
        frame.update(analyze_v09_rgb(rgb))
    return frame


def accent_cap_ok(frame: Mapping[str, Any], class_name: str, min_px: int = 60) -> bool:
    counts = frame.get("cap_accent") or {}
    value = int(counts.get(class_name, 0) or 0)
    dom, dom_n = dominant_accent(counts)
    return value >= min_px and value == dom_n and dom == class_name


def lens_dots_ok(
    frame: Mapping[str, Any], count: int, active_index: int, active_class: str | None = None,
) -> bool:
    dots = frame.get("lens_dots") or {}
    if dots.get("count") != count or dots.get("active_index") != active_index:
        return False
    if active_class is not None and dots.get("active_class") != active_class:
        return False
    return True


def selected_tab_accent(frame: Mapping[str, Any]) -> int:
    return int(frame.get("selected_tab_accent", -1))


def ring_name_from_probe(probe_pct: Any, tol: float = RING_TOL) -> str | None:
    if probe_pct is None:
        return None
    try:
        value = float(probe_pct)
    except (TypeError, ValueError):
        return None
    for name, expected in DEMO_RING_PROBE.items():
        if abs(value - expected) <= tol:
            return name
    return None


def lens_ring_matches(frame: Mapping[str, Any], left_pct: float, tol: float = 3.2) -> bool:
    """Live MAIN ring sweep reads remaining_pct + ~1.5 (cap offset)."""
    value = frame.get("ring_sweep_pct")
    if value is None:
        return False
    return abs(float(value) - (float(left_pct) + 1.5)) <= tol


# ---------------------------------------------------------------------------
# Subpage layout / row ink probes
# ---------------------------------------------------------------------------
def row_rects(count: int) -> list[tuple[int, int]]:
    if count not in ROW_LAYOUTS:
        raise ValueError(f"unsupported row count {count}")
    y0, height, gap = ROW_LAYOUTS[count]
    return [(y0 + i * (height + gap), y0 + i * (height + gap) + height - 1) for i in range(count)]


def row_centers(count: int) -> tuple[tuple[int, int], ...]:
    y0, height, gap = ROW_LAYOUTS[count]
    return tuple((240, y0 + i * (height + gap) + height // 2) for i in range(count))


def adjust_zone(x: int) -> str:
    """Contract hit_adjust x zones: >=300 +1, 250..299 -1, <250 select-only."""
    if x >= 300:
        return "plus"
    if x >= 250:
        return "minus"
    return "select"


def row_ink_probe(rgb: bytes, count: int, *, min_row_ink: int = 80,
                  ink_threshold: int = 44) -> dict[str, Any]:
    """Measure ink inside each expected row rect plus scan y=112..430 for
    horizontal ink bands (contract row layout)."""
    if len(rgb) != 480 * 480 * 3:
        return {"count": count, "rows": [], "rows_inked": 0, "bands": [], "band_count": 0}
    rects = row_rects(count)
    rows: list[dict[str, Any]] = []
    for index, (y0, y1) in enumerate(rects):
        ink = 0
        peak = 0
        for y in range(y0, y1 + 1):
            row = y * 480
            for x in range(32, 448):
                o = (row + x) * 3
                mx = max(rgb[o], rgb[o + 1], rgb[o + 2])
                if mx > ink_threshold:
                    ink += 1
                if mx > peak:
                    peak = mx
        _, height, _ = ROW_LAYOUTS[count]
        rows.append({
            "row": index, "y0": y0, "y1": y1,
            "center_y": y0 + height // 2,
            "ink": ink, "peak": peak, "ink_ok": ink >= min_row_ink,
        })
    rows_inked = sum(1 for item in rows if item["ink_ok"])
    # Horizontal ink bands over y=112..430 (x=24..456).
    profiles: list[bool] = []
    for y in range(112, 431):
        row_ink = 0
        row = y * 480
        for x in range(24, 456):
            o = (row + x) * 3
            if max(rgb[o], rgb[o + 1], rgb[o + 2]) > ink_threshold:
                row_ink += 1
        profiles.append(row_ink >= 8)
    bands: list[list[int]] = []
    current: list[int] | None = None
    gap = 0
    for i, inked in enumerate(profiles):
        y = 112 + i
        if inked:
            if current is None:
                current = [y, y]
            else:
                current[1] = y
            gap = 0
        elif current is not None:
            gap += 1
            if gap > 2:
                bands.append(current)
                current = None
                gap = 0
    if current is not None:
        bands.append(current)
    return {
        "count": count,
        "rows": rows,
        "rows_inked": rows_inked,
        "bands": bands,
        "band_count": len(bands),
        "scan_y": [112, 430],
    }


def row_bands_ok(probe: Mapping[str, Any], min_bands: int) -> bool:
    if int(probe.get("count") or 0) <= 0:
        return False
    rows = probe.get("rows") or []
    return bool(rows) and all(bool(row.get("ink_ok")) for row in rows) and int(probe.get("band_count") or 0) >= min_bands


def row_probe_for(out: Path, frame: Mapping[str, Any], count: int) -> dict[str, Any]:
    width, height, rgb = q3.decode_png_rgb(out / str(frame["file"]))
    if width != 480 or height != 480:
        return {"count": count, "rows": [], "rows_inked": 0, "bands": [], "band_count": 0}
    return row_ink_probe(rgb, count)


# ---------------------------------------------------------------------------
# Device probe (reuse qa_v08.DeviceProbe gestures; v0.9 frame analysis)
# ---------------------------------------------------------------------------
class ProbeV09(q8.DeviceProbe):
    def shot(self, name: str, results: dict[str, Any]) -> dict[str, Any]:
        target = (self.out / name).resolve()
        if target.exists():
            target.unlink()
        res = self.driver.ctl_screenshot(target)
        if not res.get("ok"):
            raise q3.DeviceFlowError(
                f"screenshot {name} failed: {res.get('stderr_tail') or res.get('stdout_tail')}"
            )
        frame = decode_frame_v09(target)
        results.setdefault("screenshots", []).append(frame)
        dots = frame.get("lens_dots") or {}
        self.logger.info(
            f"shot {name}: top={frame.get('topbar_mode')} ring={frame.get('ring_sweep_pct')} "
            f"prov={frame.get('provider_bw')} week={frame.get('week_segments')} "
            f"cap={frame.get('cap_accent_dominant')}:{frame.get('cap_accent_dominant_px')} "
            f"dots={dots.get('count')}/{dots.get('active_index')}/{dots.get('active_class')} "
            f"tabA={frame.get('selected_tab_accent')} chev={frame.get('chevron_px')} "
            f"safety={frame.get('safety_within')} sha={str(frame.get('sha256'))[:12]}"
        )
        return frame

    def peek(self) -> dict[str, Any]:
        """Screenshot + decode without recording evidence or leaving a file."""
        target = (self.out / "_peek.png").resolve()
        if target.exists():
            target.unlink()
        res = self.driver.ctl_screenshot(target)
        if not res.get("ok"):
            target.unlink(missing_ok=True)
            raise q3.DeviceFlowError(
                f"probe screenshot failed: {res.get('stderr_tail') or res.get('stdout_tail')}"
            )
        try:
            return decode_frame_v09(target)
        finally:
            target.unlink(missing_ok=True)


def frame_brief(frame: Mapping[str, Any]) -> dict[str, Any]:
    dots = frame.get("lens_dots") or {}
    return {
        "file": frame.get("file"),
        "sha256": str(frame.get("sha256"))[:16],
        "topbar_mode": frame.get("topbar_mode"),
        "ring_sweep_pct": frame.get("ring_sweep_pct"),
        "provider_bw": frame.get("provider_bw"),
        "week_segments": frame.get("week_segments"),
        "chevron_px": frame.get("chevron_px"),
        "safety_within": frame.get("safety_within"),
        "cap_accent": frame.get("cap_accent"),
        "lens_dots": {
            "count": dots.get("count"),
            "active_index": dots.get("active_index"),
            "active_class": dots.get("active_class"),
        },
        "selected_tab_accent": frame.get("selected_tab_accent"),
        "selected_tab_accent_class": frame.get("selected_tab_accent_class"),
        "selected_tab_green": q8.selected_tab(frame),
        "content_accent": frame.get("content_accent"),
    }


# ---------------------------------------------------------------------------
# Flow helpers
# ---------------------------------------------------------------------------
def normalize_main(probe: ProbeV09, logger: Any) -> dict[str, Any]:
    for attempt in range(6):
        frame = probe.peek()
        if int(frame.get("chevron_px") or 0) < 5:
            return frame
        probe.tap(*TAP_BACK, f"normalize back to MAIN {attempt + 1}")
    raise q3.DeviceFlowError("could not normalize to MAIN (back chevron persisted after 6 taps)")


def about_metrics(out: Path, frame: Mapping[str, Any]) -> dict[str, Any]:
    try:
        width, height, rgb = q3.decode_png_rgb(out / str(frame["file"]))
        feats = q6.extract_features_v06(rgb, width, height, with_safety=True)
        return {
            "geometry_ok": bool(q6.is_about_geometry(feats)),
            "nonblack_ratio": float(feats.get("nonblack_ratio") or 0.0),
            "green_content": int(feats.get("green_content") or 0),
        }
    except Exception as exc:  # noqa: BLE001
        return {"geometry_ok": False, "error": f"{type(exc).__name__}: {exc}"}


def read_snapshot_now(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def read_snapshot_retry(path: Path, timeout: float = 5.0) -> dict[str, Any] | None:
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        data = read_snapshot_now(path)
        if data is not None:
            return data
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.25)


def live_left_candidates(
    service_out: Path,
    win_t0: Mapping[str, Any],
    key: str,
    extra_wins: tuple[Mapping[str, Any], ...] = (),
) -> list[float]:
    values: list[float] = []
    for win in (win_t0, *extra_wins):
        if isinstance(win, Mapping) and win.get(key) is not None:
            values.append(float(win[key]))
    fresh = read_snapshot_now(service_out / "snapshot_opencode.json")
    if fresh is not None:
        fresh_win = q8.snapshot_windows(fresh)
        if fresh_win.get(key) is not None:
            values.append(float(fresh_win[key]))
    out: list[float] = []
    for value in values:
        if value not in out:
            out.append(value)
    return out


def live_ring_matches(frame: Mapping[str, Any], candidates: list[float]) -> bool:
    return any(lens_ring_matches(frame, float(c)) for c in candidates)


def live_start_blocked(start_info: Any, first_ev: Any, *, require_tick: bool = True) -> tuple[bool, str | None]:
    """Blocked semantics: a failed service start or no successful tick must
    never be treated as a PASS."""
    if not isinstance(start_info, Mapping) or not start_info.get("ok"):
        detail = start_info.get("error") if isinstance(start_info, Mapping) else "no start info"
        return True, f"push_service start failed: {detail}"
    if require_tick and not first_ev:
        return True, "no successful push_service tick (real OpenCode collection/credentials failed)"
    return False, None


def cleanup_ok(cleanup_rec: Any, runner: Any) -> tuple[bool, str | None]:
    if not isinstance(cleanup_rec, Mapping) or not cleanup_rec.get("clean"):
        return False, "gateway_cleanup_not_clean"
    if runner is not None and getattr(runner, "proc", None) is not None:
        return False, "push_service_not_stopped"
    return True, None


def perform_cleanup(
    gateway: Any,
    runner: Any,
    *,
    device_id: str | None,
    release_owned: bool,
    wait_seconds: float,
    logger: Any,
) -> dict[str, Any]:
    runner_stop: dict[str, Any] | None = None
    stop_error: str | None = None
    if runner is not None:
        try:
            runner_stop = runner.stop()
        except Exception as exc:  # noqa: BLE001
            stop_error = f"{type(exc).__name__}: {exc}"
            runner_stop = {"pid": None, "killed": False, "method": "error", "error": stop_error}
    cleanup_rec = gateway.cleanup(
        device_id=device_id, release_owned=release_owned, wait_seconds=wait_seconds, logger=logger,
    )
    ok, reason = cleanup_ok(cleanup_rec, runner)
    if stop_error:
        ok = False
        reason = reason or f"runner_stop_error:{stop_error}"
    return {
        "cleanup": cleanup_rec,
        "runner_stop": runner_stop,
        "runner_stop_error": stop_error,
        "ok": ok,
        "reason": reason,
    }


def final_status(
    status: str,
    failures: list[Any],
    failed_checks: list[str],
    live: Mapping[str, Any] | None,
) -> str:
    if status in ("skipped-busy", "expected-unsupported"):
        return status
    if isinstance(live, Mapping) and live.get("blocked") is True:
        return "blocked"
    if failures or failed_checks:
        return "failed"
    if status in ("not-started", "incomplete"):
        return "completed"
    return status


# ---------------------------------------------------------------------------
# Device phases
# ---------------------------------------------------------------------------
def phase_initial(probe: ProbeV09, result: dict[str, Any], checks: dict[str, Any], logger: Any) -> dict[str, Any]:
    normalize_main(probe, logger)
    frame = probe.shot("main_demo_v09_initial.png", result)
    common = (
        int(frame.get("chevron_px") or 0) < 5
        and frame.get("topbar_mode") == "demo"
        and bool(frame.get("safety_within"))
    )
    q8.check(
        "initial_main_demo_claude_normal",
        common and q8.ring_matches(frame, 64.0)
        and 4 <= int(frame.get("week_segments") or 0) <= 6
        and int(frame.get("provider_bw") or 0) >= 115,
        {"frame": frame_brief(frame)},
        checks, logger,
    )
    q8.check(
        "initial_main_v09_accent_signal_lens0",
        common and q8.ring_matches(frame, 64.0)
        and accent_cap_ok(frame, "signal")
        and lens_dots_ok(frame, 3, 0, "signal"),
        {
            "frame": frame_brief(frame),
            "cap_signal": accent_cap_ok(frame, "signal"),
            "dots3_lens0_signal": lens_dots_ok(frame, 3, 0, "signal"),
        },
        checks, logger,
    )
    return frame


def phase_settings_ui(
    args: argparse.Namespace,
    probe: ProbeV09,
    rpc: RpcClient,
    out: Path,
    result: dict[str, Any],
    checks: dict[str, Any],
    logger: Any,
) -> None:
    # Baseline prefs for UI toggle comparisons (also validated).
    prefs_base, base_rec = rpc.get_prefs("settings_prefs_baseline")
    q8.check(
        "settings_prefs_baseline_get",
        prefs_base is not None and base_rec.get("ok") is True
        and prefs_base.get("accent_theme") == 0
        and prefs_base.get("show_30d") == 1
        and prefs_base.get("default_lens") == 0,
        {"prefs": prefs_base, "rpc": base_rec},
        checks, logger,
    )
    if prefs_base is None:
        raise q3.DeviceFlowError(f"GET prefs baseline failed: {base_rec.get('error')}")

    # MAIN -> HUB
    probe.swipe_down("MAIN swipe down -> HUB")
    f_hub = probe.shot("hub_v09_demo.png", result)
    q8.check(
        "settings_enter_hub",
        int(f_hub.get("chevron_px") or 0) >= 5
        and q8.selected_tab(f_hub) == -1
        and selected_tab_accent(f_hub) == -1
        and bool(f_hub.get("safety_within"))
        and f_hub.get("topbar_mode") == "demo",
        {"frame": frame_brief(f_hub)},
        checks, logger,
    )

    # HUB -> DISPLAY subpage (6 rows)
    probe.tap(*HUB_TILE_DISPLAY, "HUB tap DISPLAY tile")
    f_disp = probe.shot("settings_display_6rows.png", result)
    disp_rows = row_probe_for(out, f_disp, 6)
    f_disp["row_probe"] = disp_rows
    q8.check(
        "settings_display_6rows_layout",
        int(f_disp.get("chevron_px") or 0) >= 5
        and bool(f_disp.get("safety_within"))
        and q8.selected_tab(f_disp) == -1
        and selected_tab_accent(f_disp) == -1
        and disp_rows.get("rows_inked") == 6
        and row_bands_ok(disp_rows, 5),  # pixel bands > 4 rows
        {
            "frame": frame_brief(f_disp),
            "row_probe": disp_rows,
        },
        checks, logger,
    )

    # Tap DISPLAY row1 (240,190): Large type toggle 0->1 via RPC GET.
    probe.tap(*DISPLAY_LARGE_ROW_CENTER, "DISPLAY row1 tap Large type toggle ON")
    prefs_on, on_rec = rpc.get_prefs_until(
        lambda p: p.get("large_type") == 1, label="settings_large_type_on",
    )
    expected_on = {**prefs_base, "large_type": 1}
    q8.check(
        "settings_large_type_toggle_on",
        prefs_on == expected_on,
        {"prefs": prefs_on, "expected": expected_on, "rpc": on_rec},
        checks, logger,
    )
    probe.tap(*DISPLAY_LARGE_ROW_CENTER, "DISPLAY row1 tap Large type toggle OFF")
    prefs_off, off_rec = rpc.get_prefs_until(
        lambda p: p.get("large_type") == 0, label="settings_large_type_off",
    )
    q8.check(
        "settings_large_type_toggle_off",
        prefs_off == prefs_base,
        {"prefs": prefs_off, "expected": prefs_base, "rpc": off_rec},
        checks, logger,
    )

    # Tap DISPLAY row4 Accent control right (400,352): 0 -> 1 (CYAN).
    probe.tap(*DISPLAY_ACCENT_RIGHT, "DISPLAY row4 Accent control right (+1)")
    prefs_cy, cy_rec = rpc.get_prefs_until(
        lambda p: p.get("accent_theme") == 1, label="settings_accent_cyan",
    )
    expected_cy = {**prefs_base, "accent_theme": 1}
    q8.check(
        "settings_accent_toggle_0_to_1",
        prefs_cy == expected_cy,
        {"prefs": prefs_cy, "expected": expected_cy, "rpc": cy_rec},
        checks, logger,
    )
    f_acc = probe.shot("settings_display_accent_cyan.png", result)
    acc_content = f_acc.get("content_accent") or {}
    cy_count = int(acc_content.get("cyan", 0))
    sig_count = int(acc_content.get("signal", 0))
    q8.check(
        "settings_accent_cyan_subpage",
        int(f_acc.get("chevron_px") or 0) >= 5 and bool(f_acc.get("safety_within"))
        and cy_count >= 40 and cy_count >= sig_count,
        {"frame": frame_brief(f_acc), "cyan_content": cy_count, "signal_content": sig_count},
        checks, logger,
    )

    # DISPLAY back -> HUB, HUB back -> MAIN (cyan accent).
    probe.tap(*TAP_BACK, "DISPLAY back chevron -> HUB")
    f_hub2 = probe.shot("hub_v09_from_display.png", result)
    q8.check(
        "settings_display_back_to_hub",
        int(f_hub2.get("chevron_px") or 0) >= 5 and bool(f_hub2.get("safety_within"))
        and float(f_hub2.get("nonblack_ratio") or 0.0) >= 0.42
        and selected_tab_accent(f_hub2) == -1
        and q8.selected_tab(f_hub2) == -1,
        {"frame": frame_brief(f_hub2)},
        checks, logger,
    )
    probe.tap(*TAP_BACK, "HUB back chevron -> MAIN (accent cyan)")
    f_cyan = probe.shot("main_accent_cyan.png", result)
    q8.check(
        "main_accent_cyan_cap_and_dot",
        int(f_cyan.get("chevron_px") or 0) < 5
        and f_cyan.get("topbar_mode") == "demo"
        and bool(f_cyan.get("safety_within"))
        and q8.ring_matches(f_cyan, 64.0)
        and accent_cap_ok(f_cyan, "cyan")
        and lens_dots_ok(f_cyan, 3, 0, "cyan"),
        {
            "frame": frame_brief(f_cyan),
            "cap_cyan": accent_cap_ok(f_cyan, "cyan"),
            "cap_signal": accent_cap_ok(f_cyan, "signal"),
            "dots3_lens0_cyan": lens_dots_ok(f_cyan, 3, 0, "cyan"),
        },
        checks, logger,
    )

    # Restore accent=0 (SIGNAL) via RPC SET using current prefs.
    prefs_cur, cur_rec = rpc.get_prefs("settings_accent_before_restore")
    q8.check(
        "settings_accent_before_restore_is_cyan",
        prefs_cur is not None and prefs_cur.get("accent_theme") == 1,
        {"prefs": prefs_cur, "rpc": cur_rec},
        checks, logger,
    )
    restore = {**(prefs_cur or prefs_base), "accent_theme": 0}
    status, rec = rpc.set_prefs(restore, label="settings_accent_restore_set_signal")
    q8.check(
        "settings_accent_restore_set_accepted",
        status == STATUS_ACCEPTED and rec.get("accepted") is True,
        {"status": status, "rpc": rec, "prefs": restore},
        checks, logger,
    )
    expected_restored = {**prefs_base, "accent_theme": 0}
    prefs_rst, rst_rec = rpc.get_prefs_until(
        lambda p: p == expected_restored, label="settings_accent_restore_confirm",
    )
    q8.check(
        "settings_accent_restore_confirmed",
        prefs_rst == expected_restored,
        {"prefs": prefs_rst, "expected": expected_restored, "rpc": rst_rec},
        checks, logger,
    )
    time.sleep(max(0.0, float(args.action_wait)))

    # MAIN -> HUB -> SYSTEM subpage (5 rows) -> ABOUT.
    probe.swipe_down("MAIN swipe down -> HUB (to SYSTEM)")
    f_hub3 = probe.shot("hub_v09_before_system.png", result)
    q8.check(
        "settings_hub_before_system",
        int(f_hub3.get("chevron_px") or 0) >= 5 and bool(f_hub3.get("safety_within"))
        and float(f_hub3.get("nonblack_ratio") or 0.0) >= 0.42
        and selected_tab_accent(f_hub3) == -1,
        {"frame": frame_brief(f_hub3)},
        checks, logger,
    )
    probe.tap(*HUB_TILE_SYSTEM, "HUB tap SYSTEM tile")
    f_sys = probe.shot("settings_system_5rows.png", result)
    sys_rows = row_probe_for(out, f_sys, 5)
    f_sys["row_probe"] = sys_rows
    q8.check(
        "settings_system_5rows_layout",
        int(f_sys.get("chevron_px") or 0) >= 5
        and bool(f_sys.get("safety_within"))
        and q8.selected_tab(f_sys) == -1
        and selected_tab_accent(f_sys) == -1
        and sys_rows.get("rows_inked") == 5
        and row_bands_ok(sys_rows, 4),
        {"frame": frame_brief(f_sys), "row_probe": sys_rows},
        checks, logger,
    )
    probe.tap(*SYSTEM_ABOUT_CENTER, "SYSTEM row4 tap About")
    f_about = probe.shot("about_v09.png", result)
    q8.check(
        "about_v09_opened",
        int(f_about.get("chevron_px") or 0) >= 5
        and bool(f_about.get("safety_within"))
        and f_about.get("topbar_mode") == "demo",
        {"frame": frame_brief(f_about), "about_metrics": about_metrics(out, f_about)},
        checks, logger,
    )

    # Back x3: ABOUT -> SYSTEM -> HUB -> MAIN.
    probe.tap(*TAP_BACK, "ABOUT back chevron -> SYSTEM")
    f_back1 = probe.shot("settings_system_back.png", result)
    rows_back = row_probe_for(out, f_back1, 5)
    f_back1["row_probe"] = rows_back
    q8.check(
        "about_back_to_system",
        int(f_back1.get("chevron_px") or 0) >= 5 and bool(f_back1.get("safety_within"))
        and rows_back.get("rows_inked") == 5,
        {"frame": frame_brief(f_back1), "rows_inked": rows_back.get("rows_inked")},
        checks, logger,
    )
    probe.tap(*TAP_BACK, "SYSTEM back chevron -> HUB")
    f_back2 = probe.shot("hub_v09_after_system_back.png", result)
    q8.check(
        "system_back_to_hub",
        int(f_back2.get("chevron_px") or 0) >= 5 and bool(f_back2.get("safety_within"))
        and float(f_back2.get("nonblack_ratio") or 0.0) >= 0.42
        and q8.selected_tab(f_back2) == -1 and selected_tab_accent(f_back2) == -1,
        {"frame": frame_brief(f_back2)},
        checks, logger,
    )
    probe.tap(*TAP_BACK, "HUB back chevron -> MAIN")
    f_back3 = probe.shot("main_v09_after_settings.png", result)
    q8.check(
        "hub_back_to_main_after_settings",
        int(f_back3.get("chevron_px") or 0) < 5
        and f_back3.get("topbar_mode") == "demo"
        and bool(f_back3.get("safety_within"))
        and q8.ring_matches(f_back3, 64.0)
        and accent_cap_ok(f_back3, "signal")
        and lens_dots_ok(f_back3, 3, 0, "signal"),
        {"frame": frame_brief(f_back3)},
        checks, logger,
    )


def _check_main_dots_and_cap(
    name: str,
    frame: Mapping[str, Any],
    checks: dict[str, Any],
    logger: Any,
    *,
    left_pct: float,
    accent: str,
    dot_count: int,
    active_index: int,
) -> None:
    dots_ok = lens_dots_ok(frame, dot_count, active_index, accent)
    cap_ok = accent_cap_ok(frame, accent)
    common = (
        int(frame.get("chevron_px") or 0) < 5
        and frame.get("topbar_mode") == "demo"
        and bool(frame.get("safety_within"))
        and q8.ring_matches(frame, float(left_pct))
    )
    q8.check(
        name,
        common and dots_ok and cap_ok,
        {
            "frame": frame_brief(frame),
            "ring_ok": q8.ring_matches(frame, float(left_pct)),
            "cap_ok": cap_ok,
            "dots_ok": dots_ok,
        },
        checks, logger,
    )


def phase_rpc(
    args: argparse.Namespace,
    probe: ProbeV09,
    rpc: RpcClient,
    out: Path,
    result: dict[str, Any],
    checks: dict[str, Any],
    logger: Any,
) -> dict[str, Any]:
    summary: dict[str, Any] = {}

    # 1) GET prefs matches current defaults (AVC1 24B).
    prefs, get_rec = rpc.get_prefs("rpc_get_prefs_initial")
    q8.check(
        "rpc_get_prefs_avc1_valid",
        get_rec.get("ok") is True and get_rec.get("avc1_valid") is True
        and get_rec.get("response_bytes") == AVC1_LEN,
        {"rpc": get_rec},
        checks, logger,
    )
    q8.check(
        "rpc_get_prefs_initial_defaults",
        prefs == DEFAULT_PREFS,
        {"prefs": prefs, "expected": DEFAULT_PREFS},
        checks, logger,
    )
    summary["prefs_initial"] = prefs
    if prefs is None or get_rec.get("ok") is not True:
        raise q3.DeviceFlowError(f"GET prefs initial failed: {get_rec.get('error')}")

    # 2) SET accent=2 AMBER, show_30d=0, default_lens=1 (rest defaults).
    amber_no30d = {**DEFAULT_PREFS, "accent_theme": 2, "show_30d": 0, "default_lens": 1}
    status, rec = rpc.set_prefs(amber_no30d, label="rpc_set_prefs_amber_no30d_default_wk")
    q8.check(
        "rpc_set_prefs_amber_no30d_accepted",
        status == STATUS_ACCEPTED and rec.get("accepted") is True,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    if status != STATUS_ACCEPTED:
        raise q3.DeviceFlowError(f"SET prefs amber/no30d rejected: {rec.get('error')}")
    prefs_amber, get_rec = rpc.get_prefs_until(
        lambda p: p == amber_no30d, label="rpc_get_prefs_after_amber_no30d",
    )
    q8.check(
        "rpc_get_prefs_after_amber_no30d",
        prefs_amber == amber_no30d,
        {"prefs": prefs_amber, "expected": amber_no30d, "rpc": get_rec},
        checks, logger,
    )
    summary["prefs_amber_no30d"] = prefs_amber
    time.sleep(max(0.0, float(args.action_wait)))

    f_amber = probe.shot("main_rpc_amber_no30d.png", result)
    dots_amber = f_amber.get("lens_dots") or {}
    lens_idx = ring_name_from_probe(f_amber.get("ring_sweep_pct"))
    expected_active = 0 if lens_idx == "5H" else (1 if lens_idx == "WK" else -1)
    amber_ok = (
        int(f_amber.get("chevron_px") or 0) < 5
        and f_amber.get("topbar_mode") == "demo"
        and bool(f_amber.get("safety_within"))
        and lens_idx in ("5H", "WK")
        and accent_cap_ok(f_amber, "amber")
        and dots_amber.get("count") == 2
        and dots_amber.get("active_index") == expected_active
        and dots_amber.get("active_class") == "amber"
    )
    q8.check(
        "main_rpc_amber_no30d_two_dots",
        amber_ok,
        {
            "frame": frame_brief(f_amber),
            "ring_name": lens_idx,
            "cap_amber": accent_cap_ok(f_amber, "amber"),
            "expected_dots": {"count": 2, "active_index": expected_active, "class": "amber"},
        },
        checks, logger,
    )

    # 3) Swipe MAIN 3x: only 5H/WK rings (no 30D); return to 5H.
    def lens_from_frame(frame: Mapping[str, Any]) -> int | None:
        name = ring_name_from_probe(frame.get("ring_sweep_pct"))
        return {"5H": 0, "WK": 1, "30D": 2}.get(name) if name else None

    current = f_amber
    rings: list[dict[str, Any]] = [{
        "step": 0, "ring_sweep_pct": f_amber.get("ring_sweep_pct"),
        "name": ring_name_from_probe(f_amber.get("ring_sweep_pct")),
        "file": f_amber.get("file"),
    }]
    first3: list[dict[str, Any]] = []
    swipe_frames: list[dict[str, Any]] = []
    swipe_total = 0
    for index in range(3):
        swipe_total += 1
        probe.swipe_left(f"MAIN (show_30d=0) swipe left {index + 1}/3")
        frame = probe.shot(f"main_no30d_swipe{swipe_total}.png", result)
        entry = {
            "step": swipe_total, "ring_sweep_pct": frame.get("ring_sweep_pct"),
            "name": ring_name_from_probe(frame.get("ring_sweep_pct")),
            "file": frame.get("file"),
        }
        rings.append(entry)
        first3.append(entry)
        swipe_frames.append(frame)
        current = frame
    extra = 0
    while extra < 3 and not (
        ring_name_from_probe(current.get("ring_sweep_pct")) == "5H"
        and q8.ring_matches(current, 64.0)
    ):
        extra += 1
        swipe_total += 1
        probe.swipe_left(f"MAIN (show_30d=0) swipe left return to 5H {extra}")
        frame = probe.shot(f"main_no30d_swipe{swipe_total}.png", result)
        rings.append({
            "step": swipe_total, "ring_sweep_pct": frame.get("ring_sweep_pct"),
            "name": ring_name_from_probe(frame.get("ring_sweep_pct")),
            "file": frame.get("file"),
        })
        swipe_frames.append(frame)
        current = frame
    all_names = [entry["name"] for entry in rings]
    no_30d = all(name in ("5H", "WK") for name in all_names)
    names_after_initial = [entry["name"] for entry in rings[1:]]
    first3_ok = (
        len(first3) == 3
        and all(entry["name"] in ("5H", "WK") for entry in first3)
        and "5H" in (all_names[0], *names_after_initial)
        and "WK" in names_after_initial
        and all(entry["name"] != "30D" for entry in rings)
    )
    swipe_frames_ok = all(
        int(fr.get("chevron_px") or 0) < 5
        and fr.get("topbar_mode") == "demo"
        and bool(fr.get("safety_within"))
        and (fr.get("lens_dots") or {}).get("count") == 2
        and accent_cap_ok(fr, "amber")
        for fr in swipe_frames
    )
    q8.check(
        "rpc_no30d_swipe_rings_only_5h_wk",
        first3_ok and no_30d and swipe_frames_ok,
        {
            "ring_sequence": rings, "first3": first3, "all_no_30d": no_30d,
            "swipe_frames_two_dots_amber_safe": swipe_frames_ok,
        },
        checks, logger,
    )
    final_ring_ok = (
        int(current.get("chevron_px") or 0) < 5
        and current.get("topbar_mode") == "demo"
        and bool(current.get("safety_within"))
        and q8.ring_matches(current, 64.0)
        and accent_cap_ok(current, "amber")
        and lens_dots_ok(current, 2, 0, "amber")
    )
    q8.check(
        "rpc_no30d_swipe_final_5h",
        final_ring_ok,
        {"frame": frame_brief(current), "extra_swipes": extra, "ring_sequence": rings},
        checks, logger,
    )
    summary["no30d_ring_sequence"] = rings
    summary["no30d_first3"] = first3
    summary["no30d_extra_swipes"] = extra

    # 4) Illegal SET: brightness=5 and accent=9 -> 0x01, GET unchanged.
    bad_brightness = {**amber_no30d, "brightness": 5}
    status, rec = rpc.set_prefs(bad_brightness, label="rpc_invalid_set_brightness_5", validate=False)
    q8.check(
        "rpc_invalid_set_brightness_rejected",
        rec.get("ok") is True and status == STATUS_REJECTED and rec.get("accepted") is False,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    after_bad, get_rec = rpc.get_prefs("rpc_get_after_invalid_brightness")
    q8.check(
        "rpc_invalid_set_brightness_no_change",
        after_bad == amber_no30d,
        {"prefs": after_bad, "expected": amber_no30d, "rpc": get_rec},
        checks, logger,
    )
    bad_accent = {**amber_no30d, "accent_theme": 9}
    status, rec = rpc.set_prefs(bad_accent, label="rpc_invalid_set_accent_9", validate=False)
    q8.check(
        "rpc_invalid_set_accent_rejected",
        rec.get("ok") is True and status == STATUS_REJECTED and rec.get("accepted") is False,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    after_bad2, get_rec = rpc.get_prefs("rpc_get_after_invalid_accent")
    q8.check(
        "rpc_invalid_set_accent_no_change",
        after_bad2 == amber_no30d,
        {"prefs": after_bad2, "expected": amber_no30d, "rpc": get_rec},
        checks, logger,
    )

    # 5) SET show_30d=1 keeping accent=2 (default_lens=1), then ACTION controls.
    remote_prefs = {**DEFAULT_PREFS, "accent_theme": 2, "show_30d": 1, "default_lens": 1}
    status, rec = rpc.set_prefs(remote_prefs, label="rpc_set_show30d_on_amber")
    q8.check(
        "rpc_set_show30d_enabled_accepted",
        status == STATUS_ACCEPTED and rec.get("accepted") is True,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    if status != STATUS_ACCEPTED:
        raise q3.DeviceFlowError(f"SET prefs show_30d=1 rejected: {rec.get('error')}")
    prefs_remote, get_rec = rpc.get_prefs_until(
        lambda p: p == remote_prefs, label="rpc_get_prefs_show30d_on",
    )
    q8.check(
        "rpc_get_prefs_show30d_on_matches",
        prefs_remote == remote_prefs,
        {"prefs": prefs_remote, "expected": remote_prefs, "rpc": get_rec},
        checks, logger,
    )
    summary["prefs_show30d_on"] = prefs_remote
    time.sleep(max(0.0, float(args.action_wait)))

    # ACTION set lens 1 (WK): ring ~42.7.
    status, rec = rpc.action(ACTION_SET_LENS, 1, label="rpc_action_set_lens_1_wk")
    q8.check(
        "rpc_action_set_lens1_accepted",
        rec.get("ok") is True and status == STATUS_ACCEPTED and rec.get("accepted") is True,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    time.sleep(max(0.0, float(args.action_wait)))
    f_wk = probe.shot("main_remote_wk.png", result)
    _check_main_dots_and_cap(
        "main_remote_wk_ring_42_7_amber", f_wk, checks, logger,
        left_pct=DEMO_LEFT_PCT["WK"], accent="amber", dot_count=3, active_index=1,
    )

    # ACTION set lens 2 (30D): ring ~72.7.
    status, rec = rpc.action(ACTION_SET_LENS, 2, label="rpc_action_set_lens_2_30d")
    q8.check(
        "rpc_action_set_lens2_accepted",
        rec.get("ok") is True and status == STATUS_ACCEPTED and rec.get("accepted") is True,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    time.sleep(max(0.0, float(args.action_wait)))
    f_30d = probe.shot("main_remote_30d.png", result)
    _check_main_dots_and_cap(
        "main_remote_30d_ring_72_7_amber", f_30d, checks, logger,
        left_pct=DEMO_LEFT_PCT["30D"], accent="amber", dot_count=3, active_index=2,
    )

    # ACTION detail arg=1 (LEDGER): selected tab accent-aware == 1.
    status, rec = rpc.action(ACTION_DETAIL, 1, label="rpc_action_detail_ledger")
    q8.check(
        "rpc_action_detail_ledger_accepted",
        rec.get("ok") is True and status == STATUS_ACCEPTED and rec.get("accepted") is True,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    time.sleep(max(0.0, float(args.action_wait)))
    f_ledger = probe.shot("remote_detail_ledger.png", result)
    q8.check(
        "remote_detail_ledger_tab1_amber",
        int(f_ledger.get("chevron_px") or 0) >= 5
        and f_ledger.get("topbar_mode") == "demo"
        and bool(f_ledger.get("safety_within"))
        and selected_tab_accent(f_ledger) == 1
        and f_ledger.get("selected_tab_accent_class") == "amber",
        {
            "frame": frame_brief(f_ledger),
            "tab_accent_totals": f_ledger.get("tab_accent_totals"),
            "selected_tab_accent": f_ledger.get("selected_tab_accent"),
            "selected_tab_green_legacy": q8.selected_tab(f_ledger),
        },
        checks, logger,
    )

    # ACTION hub: HUB screenshot.
    status, rec = rpc.action(ACTION_HUB, 0, label="rpc_action_hub")
    q8.check(
        "rpc_action_hub_accepted",
        rec.get("ok") is True and status == STATUS_ACCEPTED and rec.get("accepted") is True,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    time.sleep(max(0.0, float(args.action_wait)))
    f_hub = probe.shot("remote_hub.png", result)
    hub_content = f_hub.get("content_accent") or {}
    q8.check(
        "remote_hub_screen",
        int(f_hub.get("chevron_px") or 0) >= 5
        and f_hub.get("topbar_mode") == "demo"
        and bool(f_hub.get("safety_within"))
        and float(f_hub.get("nonblack_ratio") or 0.0) >= 0.42
        and selected_tab_accent(f_hub) == -1
        and int(hub_content.get("amber", 0)) >= 20,
        {
            "frame": frame_brief(f_hub),
            "hub_amber_content": int(hub_content.get("amber", 0)),
        },
        checks, logger,
    )

    # ACTION main: MAIN keeps lens 2 (30D) per runtime (go MAIN only).
    status, rec = rpc.action(ACTION_MAIN, 0, label="rpc_action_main")
    q8.check(
        "rpc_action_main_accepted",
        rec.get("ok") is True and status == STATUS_ACCEPTED and rec.get("accepted") is True,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    time.sleep(max(0.0, float(args.action_wait)))
    f_main2 = probe.shot("main_remote_after_hub.png", result)
    _check_main_dots_and_cap(
        "main_remote_after_hub_keeps_30d", f_main2, checks, logger,
        left_pct=DEMO_LEFT_PCT["30D"], accent="amber", dot_count=3, active_index=2,
    )

    # Illegal ACTION (9) -> 0x01.
    status, rec = rpc.action(9, 0, label="rpc_invalid_action_9", validate=False)
    q8.check(
        "rpc_invalid_action_rejected",
        rec.get("ok") is True and status == STATUS_REJECTED and rec.get("accepted") is False,
        {"status": status, "rpc": rec},
        checks, logger,
    )

    # 6) SET restore defaults, GET confirm; ACTION main + lens 0 -> MAIN DEMO 5H.
    status, rec = rpc.set_prefs(DEFAULT_PREFS, label="rpc_restore_defaults")
    q8.check(
        "rpc_restore_defaults_accepted",
        status == STATUS_ACCEPTED and rec.get("accepted") is True,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    if status != STATUS_ACCEPTED:
        raise q3.DeviceFlowError(f"SET defaults rejected: {rec.get('error')}")
    prefs_rst, get_rec = rpc.get_prefs_until(
        lambda p: p == DEFAULT_PREFS, label="rpc_get_prefs_restored_defaults",
    )
    q8.check(
        "rpc_restore_defaults_confirmed",
        prefs_rst == DEFAULT_PREFS,
        {"prefs": prefs_rst, "expected": DEFAULT_PREFS, "rpc": get_rec},
        checks, logger,
    )
    summary["prefs_restored"] = prefs_rst
    time.sleep(max(0.0, float(args.action_wait)))

    status, rec = rpc.action(ACTION_MAIN, 0, label="rpc_restore_action_main")
    q8.check(
        "rpc_restore_action_main_accepted",
        rec.get("ok") is True and status == STATUS_ACCEPTED and rec.get("accepted") is True,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    status, rec = rpc.action(ACTION_SET_LENS, 0, label="rpc_restore_action_lens0")
    q8.check(
        "rpc_restore_action_lens0_accepted",
        rec.get("ok") is True and status == STATUS_ACCEPTED and rec.get("accepted") is True,
        {"status": status, "rpc": rec},
        checks, logger,
    )
    time.sleep(max(0.0, float(args.action_wait)))
    f_rst = probe.shot("main_restored_default.png", result)
    _check_main_dots_and_cap(
        "rpc_restore_main_demo_5h_signal", f_rst, checks, logger,
        left_pct=DEMO_LEFT_PCT["5H"], accent="signal", dot_count=3, active_index=0,
    )
    return summary


def phase_live(
    args: argparse.Namespace,
    probe: ProbeV09,
    runner: Any,
    driver: Any,
    *,
    out: Path,
    logs_dir: Path,
    service_out: Path,
    state_file: Path,
    result: dict[str, Any],
    checks: dict[str, Any],
    logger: Any,
    meta_initial: Mapping[str, Any],
) -> None:
    del logs_dir, state_file  # paths are owned by the runner created by the caller
    live: dict[str, Any] = result.setdefault("live", {})
    live.update({"source": "opencode", "sample": False, "real": False, "blocked": False, "errors": []})

    start_info = runner.start()
    live["service_start"] = start_info
    blocked, reason = live_start_blocked(start_info, None, require_tick=False)
    if blocked:
        live["blocked"] = True
        live["errors"].append(reason or "push_service start failed")
        raise q3.DeviceFlowError(f"live blocked: {reason}")

    first_ev, wait_s = runner.wait_first_ok(timeout=args.service_timeout)
    live["first_tick_seconds"] = wait_s
    blocked, reason = live_start_blocked(start_info, first_ev, require_tick=True)
    if blocked:
        live["blocked"] = True
        live["errors"].append(reason or "no successful push_service tick")
        live["partial_events"] = runner.events()[-3:]
        raise q3.DeviceFlowError(f"live blocked: {reason}")
    live["real"] = True

    snap_path = service_out / "snapshot_opencode.json"
    snap = read_snapshot_retry(snap_path, timeout=5.0)
    if snap is None:
        live["blocked"] = True
        live["errors"].append("snapshot_opencode.json missing/unreadable after successful tick")
        raise q3.DeviceFlowError("live blocked: snapshot_opencode.json missing after first tick")
    prov_errors = q8.snapshot_provenance(snap)
    live["provenance_errors"] = prov_errors
    snaps_dir = out / "snapshots"
    snaps_dir.mkdir(parents=True, exist_ok=True)
    snap_copy = snaps_dir / "snapshot_opencode_t0.json"
    snap_copy.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    win = q8.snapshot_windows(snap)
    live["snapshot_t0"] = {
        "windows": win, "state": snap.get("state"), "provider": snap.get("provider"),
        "source": snap.get("source"), "raw_source": snap.get("raw_source"),
        "observed_at": snap.get("observed_at"), "sequence": snap.get("sequence"),
        "path": str(snap_copy),
    }
    q8.check(
        "live_snapshot_provenance",
        not prov_errors,
        {"snapshot": str(snap_copy), "errors": prov_errors},
        checks, logger,
    )
    if win.get("hero_left") is None or win.get("week_left") is None:
        raise q3.DeviceFlowError(f"snapshot windows incomplete: {win}")
    has_extra = win.get("extra_left") is not None
    dot_count = 3 if has_extra else 2
    logger.info(f"real snapshot: state={snap.get('state')} windows={win} has_extra={has_extra}")

    t0_wall = time.monotonic()
    f_live0 = probe.shot("live_main_v09.png", result)
    cands = live_left_candidates(service_out, win, "hero_left")
    q8.check(
        "live_main_v09_open_code_5h",
        f_live0.get("topbar_mode") == "live"
        and int(f_live0.get("chevron_px") or 0) < 5
        and bool(f_live0.get("safety_within"))
        and 130 <= int(f_live0.get("provider_bw") or 0) <= 150
        and live_ring_matches(f_live0, cands)
        and lens_dots_ok(f_live0, dot_count, 0, "signal"),
        {"frame": frame_brief(f_live0), "hero_left_candidates": cands},
        checks, logger,
    )

    # Swipe 5H -> WK.
    probe.swipe_left("LIVE MAIN lens 5H -> WK")
    f_wk = probe.shot("live_main_wk_v09.png", result)
    cands_wk = live_left_candidates(service_out, win, "week_left")
    q8.check(
        "live_lens_wk_v09_matches_weekly",
        f_wk.get("topbar_mode") == "live"
        and int(f_wk.get("chevron_px") or 0) < 5
        and bool(f_wk.get("safety_within"))
        and live_ring_matches(f_wk, cands_wk)
        and lens_dots_ok(f_wk, dot_count, 1, "signal"),
        {"frame": frame_brief(f_wk), "week_left_candidates": cands_wk},
        checks, logger,
    )

    if has_extra:
        probe.swipe_left("LIVE MAIN lens WK -> 30D")
        f_30d = probe.shot("live_main_30d_v09.png", result)
        cands_extra = live_left_candidates(service_out, win, "extra_left")
        q8.check(
            "live_lens_30d_v09_matches_extra",
            f_30d.get("topbar_mode") == "live"
            and int(f_30d.get("chevron_px") or 0) < 5
            and bool(f_30d.get("safety_within"))
            and live_ring_matches(f_30d, cands_extra)
            and lens_dots_ok(f_30d, dot_count, 2, "signal"),
            {"frame": frame_brief(f_30d), "extra_left_candidates": cands_extra},
            checks, logger,
        )
        probe.swipe_left("LIVE MAIN lens 30D -> 5H")
    else:
        live["extra_unavailable"] = True
        probe.swipe_left("LIVE MAIN lens WK -> 5H (no extra window)")
    f_back = probe.shot("live_main_lens0_back.png", result)
    cands_back = live_left_candidates(service_out, win, "hero_left")
    q8.check(
        "live_lens_cycle_back_5h",
        f_back.get("topbar_mode") == "live"
        and int(f_back.get("chevron_px") or 0) < 5
        and bool(f_back.get("safety_within"))
        and live_ring_matches(f_back, cands_back)
        and lens_dots_ok(f_back, dot_count, 0, "signal"),
        {"frame": frame_brief(f_back), "hero_left_candidates": cands_back},
        checks, logger,
    )

    # Keep heartbeating until >16s after t0; verify refreshed snapshot.
    elapsed = time.monotonic() - t0_wall
    remain = max(0.0, float(args.live_gap_min) + 0.8 - elapsed)
    if remain > 0:
        logger.info(f"waiting {remain:.1f}s to cross freshness boundary before t1")
        time.sleep(remain)
    events_t1 = runner.events()
    ok_events = [e for e in events_t1 if e.get("ok") and e.get("sent")]
    live["events_at_t1"] = events_t1
    live["rounds_ok"] = len(ok_events)
    snap_t1 = read_snapshot_retry(snap_path, timeout=3.0) or snap
    win_t1 = q8.snapshot_windows(snap_t1)
    t1_wall = time.monotonic()
    gap = round(t1_wall - t0_wall, 2)
    snap_copy1 = snaps_dir / "snapshot_opencode_t1.json"
    snap_copy1.write_text(json.dumps(snap_t1, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    live["snapshot_t1"] = {
        "windows": win_t1, "observed_at": snap_t1.get("observed_at"),
        "sequence": snap_t1.get("sequence"), "path": str(snap_copy1),
    }
    live["gap_seconds"] = gap
    f_live1 = probe.shot("live_main_t1.png", result)
    cands_t1 = live_left_candidates(service_out, win, "hero_left", (win_t1,))
    refreshed = (
        snap_t1.get("observed_at") != snap.get("observed_at")
        or snap_t1.get("sequence") != snap.get("sequence")
    )
    q8.check(
        "live_continuous_gt_16s",
        gap >= float(args.live_gap_min)
        and f_live0.get("topbar_mode") == "live"
        and f_live1.get("topbar_mode") == "live"
        and len(ok_events) >= 2
        and runner.poll() is None
        and refreshed,
        {
            "gap": gap, "ok_events": len(ok_events),
            "service_alive": runner.poll() is None,
            "t0_observed": snap.get("observed_at"), "t1_observed": snap_t1.get("observed_at"),
            "t0_seq": snap.get("sequence"), "t1_seq": snap_t1.get("sequence"),
            "refreshed": refreshed,
        },
        checks, logger,
    )
    q8.check(
        "live_t1_open_code_hero",
        f_live1.get("topbar_mode") == "live"
        and int(f_live1.get("chevron_px") or 0) < 5
        and bool(f_live1.get("safety_within"))
        and 130 <= int(f_live1.get("provider_bw") or 0) <= 150
        and live_ring_matches(f_live1, cands_t1)
        and lens_dots_ok(f_live1, dot_count, 0, "signal"),
        {"frame": frame_brief(f_live1), "hero_left_candidates": cands_t1},
        checks, logger,
    )

    stop_info = runner.stop()
    live["service_stop"] = stop_info
    logger.info(f"stopped own push_service: {stop_info.get('method')} killed={stop_info.get('killed')}")

    time.sleep(max(0.0, float(args.expiry_wait)))
    deadline = time.monotonic() + 6.0
    while True:
        peek = probe.peek()
        if peek.get("topbar_mode") == "demo" or time.monotonic() >= deadline:
            break
        time.sleep(1.2)
    f_after = probe.shot("after_stop_demo.png", result)
    q8.check(
        "stop_fallback_demo",
        f_after.get("topbar_mode") == "demo"
        and int(f_after.get("chevron_px") or 0) < 5
        and bool(f_after.get("safety_within"))
        and q8.ring_matches(f_after, 64.0)
        and int(f_after.get("green_content") or 0) >= 80
        and accent_cap_ok(f_after, "signal")
        and lens_dots_ok(f_after, 3, 0, "signal"),
        {"frame": frame_brief(f_after)},
        checks, logger,
    )
    f_final = probe.shot("final_main_demo.png", result)
    q8.check(
        "final_main_demo_v09_claude_64",
        f_final.get("topbar_mode") == "demo"
        and int(f_final.get("chevron_px") or 0) < 5
        and bool(f_final.get("safety_within"))
        and q8.ring_matches(f_final, 64.0)
        and 4 <= int(f_final.get("week_segments") or 0) <= 6
        and int(f_final.get("provider_bw") or 0) >= 115
        and accent_cap_ok(f_final, "signal")
        and lens_dots_ok(f_final, 3, 0, "signal"),
        {"frame": frame_brief(f_final)},
        checks, logger,
    )


# ---------------------------------------------------------------------------
# Device flow orchestration
# ---------------------------------------------------------------------------
def _execute_flow(
    args: argparse.Namespace,
    out: Path,
    logs_dir: Path,
    workspace: Path,
    rel_project: str,
    env: dict[str, str],
    python_exe: str,
    iris_python: Path,
    iris_script: Path,
    logger: Any,
    result: dict[str, Any],
    checks: dict[str, Any],
    gateway: Any,
    ctx: dict[str, Any],
    rpc_call: Callable[..., dict[str, Any]] | None = None,
) -> None:
    preflight = gateway.preflight()
    result["preflight"] = preflight
    if preflight.get("running"):
        result["status"] = "skipped-busy"
        result["reason"] = "project gateway already running; stop resident service/gateway before QA"
        logger.warn(result["reason"])
        return
    if preflight.get("orphaned_sessions"):
        rec_device = args.device_id or q3.DEFAULT_DEVICE_ID
        q3.mosaico_json(
            python_exe, workspace, env,
            ["iris", "reconcile", "--device-id", rec_device, "--project", rel_project, "--json"],
            timeout=35,
        )
        time.sleep(2.0)
    url, session_id = gateway.start(timeout=args.gateway_timeout)
    result["gateway_url"] = url
    result["gateway_session_id"] = session_id
    selected_id, skip_reason = gateway.wait_device(timeout=args.device_timeout)
    if not selected_id:
        result["status"] = "skipped-busy"
        result["reason"] = skip_reason or "device not acquired"
        logger.warn(result["reason"])
        return
    ctx["device_id"] = selected_id
    ctx["release_owned"] = True
    result["device_id"] = selected_id

    driver = q3.DeviceDriver(
        iris_python=iris_python, iris_script=iris_script, mosaico_python=python_exe,
        workspace=workspace, rel_project=rel_project, env=env, url=url, device_id=selected_id,
        gesture_wait=0.15, logger=logger, out_dir=out, screenshot_method="ctl",
    )
    meta = driver.fetch_device_metadata()
    result["device_info"] = meta
    ctx["meta_initial"] = meta
    parsed_version = q3.parse_version_tuple(meta.get("app_version"))
    version_ok = bool(parsed_version and parsed_version >= MIN_VERSION)
    q8.check(
        "version_gate_0_9",
        version_ok or bool(args.force),
        {"app_version": meta.get("app_version"), "boot_id": meta.get("boot_id"), "forced": bool(args.force)},
        checks, logger,
    )
    if not version_ok and not args.force:
        result["status"] = "expected-unsupported"
        return
    logger.info(
        f"device app={meta.get('app_version')} boot_id={meta.get('boot_id')} "
        f"crash={meta.get('crash_count')}"
    )

    probe = ProbeV09(driver, out, logger, gesture_wait=0.25)
    ctx["probe"] = probe
    rpc = RpcClient(
        python_exe=python_exe, workspace=workspace, rel_project=rel_project, env=env,
        device_id=selected_id, timeout=float(args.rpc_timeout),
        call=rpc_call if rpc_call is not None else q3.mosaico_json, logger=logger,
    )
    result["rpc_calls"] = rpc.calls

    # 1) Initial MAIN DEMO CLAUDE NORMAL lens 0 check.
    phase_initial(probe, result, checks, logger)
    # 2) Settings UI new layout/controls + ABOUT.
    phase_settings_ui(args, probe, rpc, out, result, checks, logger)
    # 3) RPC prefs/control.
    result["rpc"] = phase_rpc(args, probe, rpc, out, result, checks, logger)

    # 4) Real OpenCode LIVE smoke.
    service_out = out / "service_out"
    state_file = out / "service_state.json"
    runner = q8.PushRunner(
        python=python_exe, workspace=workspace, rel_project=rel_project, env=env,
        device_id=selected_id, out_dir=service_out, state_file=state_file,
        log_path=logs_dir / "push_service.log", interval=args.interval,
        max_ticks=args.max_ticks, logger=logger,
    )
    ctx["runner"] = runner
    phase_live(
        args, probe, runner, driver, out=out, logs_dir=logs_dir,
        service_out=service_out, state_file=state_file, result=result, checks=checks,
        logger=logger, meta_initial=meta,
    )
    result["gestures"] = probe.gestures

    meta_final = driver.fetch_device_metadata()
    result["device_info_final"] = meta_final
    q8.check(
        "no_reboot_and_no_crash",
        meta_final.get("boot_id") == meta.get("boot_id")
        and int(meta_final.get("crash_count") or 0) == 0,
        {
            "boot_before": meta.get("boot_id"), "boot_after": meta_final.get("boot_id"),
            "crash_count": meta_final.get("crash_count"),
        },
        checks, logger,
    )


def run_device(
    args: argparse.Namespace,
    out: Path,
    workspace: Path,
    rel_project: str,
    env: dict[str, str],
    python_exe: str,
    iris_python: Path,
    iris_script: Path,
    logger: Any,
    rpc_call: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    logs_dir = out / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "status": "not-started",
        "started_at": now_iso(),
        "out": str(out),
        "screenshots": [],
        "gestures": [],
        "checks": {},
        "rpc_calls": [],
        "live": {},
        "failures": [],
        "warnings": [],
    }
    checks: dict[str, Any] = result["checks"]
    gateway = q3.GatewaySession(python_exe, workspace, rel_project, env, args.device_id, logs_dir, logger)
    ctx: dict[str, Any] = {
        "device_id": None, "release_owned": False, "probe": None, "runner": None, "meta_initial": {},
    }
    try:
        try:
            _execute_flow(
                args, out, logs_dir, workspace, rel_project, env, python_exe,
                iris_python, iris_script, logger, result, checks, gateway, ctx, rpc_call,
            )
        except q3.DeviceFlowError as exc:
            result["failures"].append({"step": "device", "detail": str(exc)})
            logger.fail(f"device flow error: {exc}")
        except Exception as exc:  # noqa: BLE001
            result["failures"].append({"step": "unexpected", "detail": f"{type(exc).__name__}: {exc}"})
            logger.fail(f"unexpected error: {type(exc).__name__}: {exc}")
    finally:
        bundle = perform_cleanup(
            gateway, ctx.get("runner"), device_id=ctx.get("device_id"),
            release_owned=bool(ctx.get("release_owned")), wait_seconds=float(args.cleanup_wait),
            logger=logger,
        )
        result["cleanup"] = bundle["cleanup"]
        if ctx.get("runner") is not None:
            result.setdefault("live", {})["service_stop_final"] = bundle["runner_stop"]
        if bundle.get("runner_stop_error"):
            result["warnings"].append(f"runner_stop_error: {bundle['runner_stop_error']}")
        q8.check(
            "cleanup_clean_gateway_and_service",
            bool(bundle["ok"]),
            {
                "gateway_clean": bool((bundle.get("cleanup") or {}).get("clean")),
                "runner_stop": bundle.get("runner_stop"),
                "reason": bundle.get("reason"),
            },
            checks, logger,
        )
        probe = ctx.get("probe")
        if probe is not None:
            result["gestures"] = probe.gestures
        result["finished_at"] = now_iso()
        failed_checks = [name for name, item in checks.items() if not item.get("ok")]
        result["failed_checks"] = failed_checks
        result["status"] = final_status(
            str(result.get("status") or "not-started"),
            result.get("failures") or [],
            failed_checks,
            result.get("live"),
        )
        result["ok"] = (
            result["status"] == "completed"
            and not failed_checks
            and not (result.get("failures") or [])
        )
        q3._write_json(out / "device_matrix.json", result)
    return result


def write_summary(out: Path, result: Mapping[str, Any]) -> None:
    checks = result.get("checks") or {}
    passed = sum(1 for item in checks.values() if item.get("ok"))
    lines = [
        "# Token Dial v0.9 QA（Refined Display + Control Settings + RPC + LIVE）",
        "",
        f"- 时间：{result.get('started_at')} → {result.get('finished_at')}",
        f"- 状态：`{result.get('status')}`，ok=`{result.get('ok')}`，checks={passed}/{len(checks)}",
        f"- 设备：`{result.get('device_id')}` app={(result.get('device_info') or {}).get('app_version')} "
        f"boot={(result.get('device_info') or {}).get('boot_id')}",
        f"- 截图：{len(result.get('screenshots') or [])}，手势：{len(result.get('gestures') or [])}，"
        f"RPC：{len(result.get('rpc_calls') or [])}",
        "",
    ]
    if result.get("reason"):
        lines += [f"- 原因：{result.get('reason')}", ""]
    lines += ["## Checks", ""]
    for name, item in checks.items():
        mark = "PASS" if item.get("ok") else "FAIL"
        detail = json.dumps(item.get("detail"), ensure_ascii=False)
        lines.append(f"- **{mark}** `{name}` — {detail[:420]}")
    lines += ["", "## RPC", "", "```json",
              json.dumps(result.get("rpc") or {}, ensure_ascii=False, indent=2)[:6000], "```", ""]
    calls = result.get("rpc_calls") or []
    if calls:
        lines += [
            "| # | label | method | payload hex | response hex | status | ok | elapsed |",
            "| ---: | --- | ---: | --- | --- | ---: | --- | ---: |",
        ]
        for call in calls:
            payload = str(call.get("payload_hex") or "")
            response = str(call.get("response_hex") or "")
            lines.append(
                f"| {call.get('seq')} | `{call.get('label')}` | {call.get('method')} | "
                f"`{payload[:32]}{'…' if len(payload) > 32 else ''}` | "
                f"`{response[:32]}{'…' if len(response) > 32 else ''}` | "
                f"{call.get('status_byte')} | {call.get('ok')} | {call.get('elapsed_seconds')} |"
            )
        lines.append("")
    lines += ["## Live", "", "```json", json.dumps(result.get("live") or {}, ensure_ascii=False, indent=2)[:8000], "```", ""]
    lines += [
        "## Screenshots", "",
        "| file | topbar | ring% | prov bw | week seg | cap accent | lens dots | tab accent | chevron | safety | sha256 |",
        "| --- | --- | ---: | ---: | ---: | --- | --- | ---: | ---: | --- | --- |",
    ]
    for shot in result.get("screenshots") or []:
        dots = shot.get("lens_dots") or {}
        cap = f"{shot.get('cap_accent_dominant')}:{shot.get('cap_accent_dominant_px')}"
        dot_txt = f"{dots.get('count')}/{dots.get('active_index')}/{dots.get('active_class')}"
        lines.append(
            f"| `{shot.get('file')}` | {shot.get('topbar_mode')} | {shot.get('ring_sweep_pct')} | "
            f"{shot.get('provider_bw')} | {shot.get('week_segments')} | {cap} | {dot_txt} | "
            f"{shot.get('selected_tab_accent')} | {shot.get('chevron_px')} | "
            f"{'ok' if shot.get('safety_within') else 'FAIL'} | `{str(shot.get('sha256'))[:12]}` |"
        )
    if result.get("failures"):
        lines += ["", "## Failures", ""] + [f"- {item}" for item in result["failures"]]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Offline self-test
# ---------------------------------------------------------------------------
def _synthetic_main_rgb(
    *, accent: int = 0, dot_count: int = 3, active_index: int = 0,
    left_pct: float = 64.0, topbar: str = "demo",
) -> bytes:
    rgb = bytearray(480 * 480 * 3)
    color = ACCENT_THEMES[accent][1]

    def fill(x0: int, y0: int, w: int, h: int, px: tuple[int, int, int]) -> None:
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                if 24 <= x < 456 and 20 <= y < 460:
                    o = (y * 480 + x) * 3
                    rgb[o], rgb[o + 1], rgb[o + 2] = px

    angle = math.radians(120.0 + left_pct * 3.0)
    cx = int(round(239.5 + 150.0 * math.cos(angle)))
    cy = int(round(230.0 + 150.0 * math.sin(angle)))
    fill(cx - 5, cy - 5, 11, 11, color)
    x0 = 239.5 - 8.0 * (dot_count - 1) / 2.0
    for index in range(dot_count):
        px = color if index == active_index else (69, 76, 86)
        fill(int(round(x0 + 8 * index)) - 2, 133 - 2, 5, 5, px)
    fill(350, 45, 50, 12, (199, 255, 58) if topbar == "live" else (77, 232, 255))
    return bytes(rgb)


def _synthetic_rows_rgb(count: int) -> bytes:
    rgb = bytearray(480 * 480 * 3)
    for (y0, y1) in row_rects(count):
        mid = (y0 + y1) // 2
        for (bx, bw) in ((60, 100), (330, 70)):
            for y in range(mid - 5, mid + 5):
                for x in range(bx, bx + bw):
                    o = (y * 480 + x) * 3
                    rgb[o], rgb[o + 1], rgb[o + 2] = (220, 220, 210)
    return bytes(rgb)


def _synthetic_tab_rgb(tab_index: int, color: tuple[int, int, int]) -> bytes:
    rgb = bytearray(480 * 480 * 3)
    x0, x1 = TAB_BOUNDS[tab_index]
    for y in range(75, 103):
        for x in range(x0 + 4, x1 - 4):
            o = (y * 480 + x) * 3
            rgb[o], rgb[o + 1], rgb[o + 2] = color
    return bytes(rgb)


def self_test() -> int:
    failures: list[str] = []
    count = 0

    def ck(name: str, cond: bool, detail: Any = "") -> None:
        nonlocal count
        count += 1
        if not cond:
            failures.append(f"{name}: {detail}")
        print(f"[{'OK' if cond else 'FAIL'}] {name}" + (f" — {detail}" if (not cond and detail != "") else ""))

    def mutate(data: bytes, offset: int, value: int) -> bytes:
        buf = bytearray(data)
        buf[offset] = value & 0xFF
        return bytes(buf)

    # ---- AVC1 defaults / layout / validation -----------------------------
    default_blob = pack_avc1(DEFAULT_PREFS)
    ck(
        "avc1 default pack 24B header",
        len(default_blob) == 24 and default_blob[:4] == b"AVC1" and default_blob[4] == 1
        and default_blob[5] == 0 and default_blob[22] == 0 and default_blob[23] == 0,
        default_blob.hex(),
    )
    ck(
        "defaults match contract",
        DEFAULT_PREFS == {
            "lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60,
            "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0,
            "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1,
            "accent_theme": 0, "show_30d": 1, "default_lens": 0,
        },
        DEFAULT_PREFS,
    )
    ck(
        "avc1 field offsets 6..21 match contract",
        list(AVC1_FIELD_OFFSETS.values()) == list(range(6, 22))
        and AVC1_FIELD_OFFSETS["accent_theme"] == 19
        and AVC1_FIELD_OFFSETS["show_30d"] == 20
        and AVC1_FIELD_OFFSETS["default_lens"] == 21,
        AVC1_FIELD_OFFSETS,
    )
    crafted = {
        "lang": 1, "large_type": 1, "reduce_motion": 1, "aod_enabled": 1,
        "brightness": 73, "sound_on": 1, "sound_volume": 58, "sound_tone": 1,
        "adaptive_chime": 1, "haptics_on": 1, "haptics_strength": 0, "dnd": 0,
        "face_dnd": 0, "accent_theme": 4, "show_30d": 0, "default_lens": 2,
    }
    crafted_blob = pack_avc1(crafted)
    offsets_ok = all(crafted_blob[AVC1_FIELD_OFFSETS[k]] == v for k, v in crafted.items())
    ck("avc1 crafted bytes at exact offsets", offsets_ok, crafted_blob.hex())
    ok, errs, fields = validate_avc1(crafted_blob)
    ck(
        "avc1 roundtrip validate/unpack",
        ok and errs == [] and fields == crafted and unpack_avc1(crafted_blob) == crafted,
        (ok, errs, fields),
    )
    boundary_prefs = {**DEFAULT_PREFS, "brightness": 20, "sound_volume": 20, "accent_theme": 0, "default_lens": 0}
    ok_lo, errs_lo, _ = validate_avc1(pack_avc1(boundary_prefs))
    boundary_hi = {**DEFAULT_PREFS, "brightness": 100, "sound_volume": 100, "accent_theme": 4, "default_lens": 2}
    ok_hi, errs_hi, _ = validate_avc1(pack_avc1(boundary_hi))
    ck("avc1 accepts boundary ranges", ok_lo and ok_hi, (errs_lo, errs_hi))
    ck("avc1 rejects wrong length", not validate_avc1(default_blob[:-1])[0] and not validate_avc1(default_blob + b"\x00")[0])
    ck("avc1 rejects bad magic/version/reserved", not validate_avc1(b"XVC1" + default_blob[4:])[0]
       and not validate_avc1(mutate(default_blob, 4, 2))[0]
       and not validate_avc1(mutate(default_blob, 5, 1))[0]
       and not validate_avc1(mutate(default_blob, 22, 1))[0]
       and not validate_avc1(mutate(default_blob, 23, 1))[0])
    bad_fields = [
        ("lang", 6, 2), ("large_type", 7, 2), ("reduce_motion", 8, 2), ("aod_enabled", 9, 2),
        ("brightness", 10, 19), ("brightness", 10, 101), ("sound_on", 11, 2),
        ("sound_volume", 12, 19), ("sound_volume", 12, 101), ("sound_tone", 13, 2),
        ("adaptive_chime", 14, 2), ("haptics_on", 15, 2), ("haptics_strength", 16, 2),
        ("dnd", 17, 2), ("face_dnd", 18, 2), ("accent_theme", 19, 5), ("show_30d", 20, 2),
        ("default_lens", 21, 3),
    ]
    bad_results = [(name, validate_avc1(mutate(default_blob, off, val))[0]) for name, off, val in bad_fields]
    ck("avc1 rejects every out-of-range/bool field", all(not ok for _, ok in bad_results), bad_results)
    raised = False
    try:
        pack_avc1({**DEFAULT_PREFS, "brightness": 5}, validate=True)
    except ValueError:
        raised = True
    unchecked = pack_avc1({**DEFAULT_PREFS, "brightness": 5}, validate=False)
    ck("pack_avc1 validate=True rejects / validate=False allows illegal test blob",
       raised and len(unchecked) == 24 and unchecked[10] == 5, unchecked.hex())
    partial = merge_prefs({"accent_theme": 2, "show_30d": 0})
    ck("merge_prefs partial over defaults",
       partial == {**DEFAULT_PREFS, "accent_theme": 2, "show_30d": 0}, partial)

    # ---- status byte / ACTION payload ------------------------------------
    ck("status bytes 0x00/0x01 parsed", parse_status(b"\x00") == (0, None) and parse_status(b"\x01") == (1, None))
    ck("status bytes invalid rejected",
       parse_status(b"")[0] is None and parse_status(b"\x00\x00")[0] is None
       and parse_status(b"\x02")[0] is None and parse_status(None)[0] is None)
    ck(
        "action 4B pack layout",
        pack_action(1, 1) == b"\x01\x01\x00\x00"
        and pack_action(1, 2) == b"\x01\x02\x00\x00"
        and pack_action(2) == b"\x02\x00\x00\x00"
        and pack_action(3, 1) == b"\x03\x01\x00\x00"
        and pack_action(4) == b"\x04\x00\x00\x00"
        and pack_action(5) == b"\x05\x00\x00\x00",
        [pack_action(1, 1).hex(), pack_action(3, 1).hex()],
    )
    ck(
        "action validation rules",
        validate_action(1, 0) and validate_action(1, 2) and validate_action(3, 2)
        and validate_action(2, 0) and validate_action(4, 0) and validate_action(5, 0)
        and not validate_action(1, 3) and not validate_action(3, 3)
        and not validate_action(2, 1) and not validate_action(4, 1) and not validate_action(5, 1)
        and not validate_action(0, 0) and not validate_action(6, 0) and not validate_action(9, 0),
    )
    action_raised = False
    try:
        pack_action(9, 0, validate=True)
    except ValueError:
        action_raised = True
    ck("action invalid pack raises / unchecked packs", action_raised and pack_action(9, 0, validate=False) == b"\x09\x00\x00\x00")

    # ---- RPC payload parsing ---------------------------------------------
    avc1_b64 = base64.b64encode(default_blob).decode("ascii")
    ck("rpc parse payload_base64 AA== -> 0x00", parse_rpc_payload({"ok": True, "response": {"payload_base64": "AA=="}}) == (b"\x00", None))
    ck("rpc parse payload_base64 AQ== -> 0x01", parse_rpc_payload({"ok": True, "response": {"payload_base64": "AQ=="}}) == (b"\x01", None))
    ck("rpc parse payload_base64 24B AVC1",
       parse_rpc_payload({"ok": True, "command": "rpc", "status": "succeeded", "response": {"payload_base64": avc1_b64}})[0] == default_blob)
    ck("rpc parse response.bytes compat list",
       parse_rpc_payload({"ok": True, "response": {"bytes": [0, 1, 2]}}) == (b"\x00\x01\x02", None))
    ck("rpc parse response.bytes compat base64 string",
       parse_rpc_payload({"ok": True, "response": {"bytes": "AA=="}}) == (b"\x00", None))
    ck("rpc parse missing/error payloads rejected",
       parse_rpc_payload({"ok": True, "response": {}})[0] is None
       and parse_rpc_payload({"ok": True})[0] is None
       and parse_rpc_payload({"ok": False, "error": "busy"})[0] is None
       and parse_rpc_payload({"ok": True, "response": {"payload_base64": "!!!"}})[0] is None
       and parse_rpc_payload({"ok": True, "response": {"error": "not_supported"}})[0] is None
       and parse_rpc_payload(None)[0] is None)

    # ---- Fake CLI call / RpcClient ---------------------------------------
    fake_calls: list[dict[str, Any]] = []

    def make_fake_call(responder: Callable[[int, str], dict[str, Any]]) -> Callable[..., dict[str, Any]]:
        def fake_call(python_exe: str, workspace: Path, env: Mapping[str, str], arguments: list[str], *, timeout: float) -> dict[str, Any]:
            record = {
                "python_exe": python_exe, "workspace": Path(workspace), "env": dict(env),
                "arguments": list(arguments), "timeout": timeout,
            }
            fake_calls.append(record)
            method = int(arguments[3])
            payload_hex = arguments[5]
            return responder(method, payload_hex)
        return fake_call

    def responder_get_ok(method: int, payload_hex: str) -> dict[str, Any]:
        return {"ok": True, "exit_code": 0, "elapsed_seconds": 0.05,
                "json": {"ok": True, "command": "rpc", "status": "succeeded", "gateway_started": False,
                         "response": {"payload_base64": avc1_b64, "response_bytes": 24}}}

    fake_calls.clear()
    rpc = RpcClient(
        python_exe="PY", workspace=Path("WS"), rel_project="projects/token_dial",
        env={"A": "1"}, device_id="dev123", timeout=9.5, call=make_fake_call(responder_get_ok),
    )
    prefs, rec = rpc.get_prefs("unit_get")
    expected_args = [
        "iris", "rpc", "0x2001", "3", "--payload-hex", "",
        "--project", "projects/token_dial", "--device-id", "dev123", "--json",
    ]
    ck("fake rpc GET args/cwd/env/timeout + parse",
       prefs == DEFAULT_PREFS and rec.get("ok") is True and rec.get("avc1_valid") is True
       and fake_calls and fake_calls[-1]["arguments"] == expected_args
       and fake_calls[-1]["workspace"] == Path("WS") and fake_calls[-1]["env"] == {"A": "1"}
       and fake_calls[-1]["timeout"] == 9.5 and fake_calls[-1]["python_exe"] == "PY",
       fake_calls[-1]["arguments"] if fake_calls else None)
    ck("rpc record payload/response hex + counts",
       rec.get("payload_hex") == "" and rec.get("response_hex") == default_blob.hex()
       and rec.get("response_bytes") == 24 and rec.get("method") == 3, rec)

    def responder_mixed(method: int, payload_hex: str) -> dict[str, Any]:
        if method == 2:
            status_b64 = base64.b64encode(b"\x01" if payload_hex != pack_avc1(DEFAULT_PREFS).hex() else b"\x00").decode()
            return {"ok": True, "exit_code": 0, "elapsed_seconds": 0.02,
                    "json": {"ok": True, "status": "succeeded", "response": {"payload_base64": status_b64}}}
        if method == 4:
            return {"ok": True, "exit_code": 0, "elapsed_seconds": 0.02,
                    "json": {"ok": True, "status": "succeeded", "response": {"payload_base64": "AA=="}}}
        return {"ok": True, "exit_code": 0, "elapsed_seconds": 0.02,
                "json": {"ok": True, "status": "succeeded", "response": {"payload_base64": avc1_b64}}}

    fake_calls.clear()
    rpc2 = RpcClient(
        python_exe="PY", workspace=Path("WS"), rel_project="projects/token_dial",
        env={}, device_id="dev123", timeout=5.0, call=make_fake_call(responder_mixed),
    )
    st_ok, rec_ok = rpc2.set_prefs(DEFAULT_PREFS, label="valid_set")
    bad_blob = pack_avc1({**DEFAULT_PREFS, "brightness": 5}, validate=False)
    st_bad, rec_bad = rpc2.set_prefs({**DEFAULT_PREFS, "brightness": 5}, label="bad_set", validate=False)
    st_act, rec_act = rpc2.action(ACTION_SET_LENS, 2, label="lens2")
    ck("fake rpc SET valid -> 0x00 accepted, invalid -> 0x01 rejected",
       st_ok == 0 and rec_ok.get("accepted") is True and st_bad == 1 and rec_bad.get("accepted") is False
       and rec_ok.get("payload_hex") == pack_avc1(DEFAULT_PREFS).hex()
       and rec_bad.get("payload_hex") == bad_blob.hex(),
       (st_ok, st_bad, rec_bad))
    ck("fake rpc ACTION payload hex 01020000 -> 0x00",
       st_act == 0 and rec_act.get("accepted") is True and rec_act.get("payload_hex") == "01020000"
       and fake_calls[-1]["arguments"][:6] == ["iris", "rpc", "0x2001", "4", "--payload-hex", "01020000"],
       fake_calls[-1]["arguments"])
    def responder_bad_get(method: int, payload_hex: str) -> dict[str, Any]:
        return {"ok": True, "exit_code": 0, "elapsed_seconds": 0.01,
                "json": {"ok": True, "response": {"payload_base64": "AA=="}}}

    rpc_bad = RpcClient(
        python_exe="PY", workspace=Path("WS"), rel_project="projects/token_dial",
        env={}, device_id="dev123", timeout=5.0, call=make_fake_call(responder_bad_get),
    )
    prefs_bad, rec_bad_get = rpc_bad.get_prefs("bad_get")
    ck("fake rpc get_prefs rejects non-24B AVC1",
       prefs_bad is None and rec_bad_get.get("ok") is False and rec_bad_get.get("avc1_valid") is False
       and "invalid_avc1" in str(rec_bad_get.get("error")), rec_bad_get)

    def responder_cli_fail(method: int, payload_hex: str) -> dict[str, Any]:
        return {"ok": False, "exit_code": 2, "elapsed_seconds": 0.01, "json": None,
                "stderr_tail": "gateway busy", "stdout_tail": ""}

    rpc_fail = RpcClient(python_exe="PY", workspace=Path("WS"), rel_project="projects/token_dial",
                         env={}, device_id="dev123", timeout=5.0, call=make_fake_call(responder_cli_fail))
    _, rec_fail = rpc_fail.get_prefs("fail_get")
    ck("fake rpc CLI failure recorded (no fake PASS)",
       rec_fail.get("ok") is False and rec_fail.get("transport_ok") is False
       and "gateway busy" in str(rec_fail.get("error")), rec_fail)

    def raising_call(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise OSError("spawn failed")

    rpc_raise = RpcClient(python_exe="PY", workspace=Path("WS"), rel_project="projects/token_dial",
                          env={}, device_id="dev123", timeout=5.0, call=raising_call)
    rec_exc = rpc_raise.raw(3, b"", label="raises")
    ck("fake rpc runner exception handled", rec_exc.get("ok") is False and "OSError" in str(rec_exc.get("error")), rec_exc)

    retry_calls = {"n": 0}

    def responder_retry(method: int, payload_hex: str) -> dict[str, Any]:
        retry_calls["n"] += 1
        p = dict(DEFAULT_PREFS)
        p["large_type"] = 0 if retry_calls["n"] == 1 else 1
        b64 = base64.b64encode(pack_avc1(p)).decode()
        return {"ok": True, "exit_code": 0, "elapsed_seconds": 0.01,
                "json": {"ok": True, "response": {"payload_base64": b64}}}

    rpc_retry = RpcClient(python_exe="PY", workspace=Path("WS"), rel_project="projects/token_dial",
                          env={}, device_id="dev123", timeout=5.0, call=make_fake_call(responder_retry))
    prefs_retry, rec_retry = rpc_retry.get_prefs_until(lambda p: p.get("large_type") == 1, label="retry", attempts=2, delay=0.0)
    ck("get_prefs_until retries stale snapshot",
       prefs_retry is not None and prefs_retry.get("large_type") == 1 and retry_calls["n"] == 2
       and len(rpc_retry.calls) == 2 and rec_retry.get("ok") is True,
       {"n": retry_calls["n"], "prefs": prefs_retry})

    # ---- Coordinates / adjust zones --------------------------------------
    ck("row layouts match contract table", ROW_LAYOUTS == {6: (112, 48, 6), 5: (120, 54, 8), 4: (121, 70, 10), 3: (136, 84, 18), 2: (169, 98, 18)}, ROW_LAYOUTS)
    ck("row centers 6/5 match contract", row_centers(6) == DISPLAY_CENTERS_6 and row_centers(5) == SYSTEM_CENTERS_5, (row_centers(6), row_centers(5)))
    ck("row centers 4/3/2 match contract",
       row_centers(4) == ((240, 156), (240, 236), (240, 316), (240, 396))
       and row_centers(3) == ((240, 178), (240, 280), (240, 382))
       and row_centers(2) == ((240, 218), (240, 334)),
       (row_centers(4), row_centers(3), row_centers(2)))
    ck("row rects 6/5 boundaries",
       row_rects(6)[0] == (112, 159) and row_rects(6)[5] == (382, 429)
       and row_rects(5)[0] == (120, 173) and row_rects(5)[4] == (368, 421), (row_rects(6), row_rects(5)))
    ck("adjust zones x thresholds",
       adjust_zone(400) == "plus" and adjust_zone(300) == "plus"
       and adjust_zone(299) == "minus" and adjust_zone(250) == "minus"
       and adjust_zone(249) == "select" and adjust_zone(240) == "select" and adjust_zone(0) == "select")
    ck("display/system control coordinates inside row rects",
       row_rects(6)[1][0] <= DISPLAY_LARGE_ROW_CENTER[1] <= row_rects(6)[1][1]
       and row_rects(6)[4][0] <= DISPLAY_ACCENT_RIGHT[1] <= row_rects(6)[4][1]
       and 28 <= DISPLAY_ACCENT_RIGHT[0] <= 452 and adjust_zone(DISPLAY_ACCENT_RIGHT[0]) == "plus"
       and row_rects(5)[4][0] <= SYSTEM_ABOUT_CENTER[1] <= row_rects(5)[4][1]
       and HUB_TILE_DISPLAY == (128, 159)
       and HUB_TILE_SYSTEM == q8.HUB_TILE_CENTERS[4] == (128, 371)
       and HUB_TILE_PAIR == q8.HUB_TILE_CENTERS[5] == (336, 371),
       (DISPLAY_LARGE_ROW_CENTER, DISPLAY_ACCENT_RIGHT, SYSTEM_ABOUT_CENTER))
    g_tap = q8.tap_gesture(*DISPLAY_LARGE_ROW_CENTER)
    g_swipe = q8.swipe_gesture(340, 240, 140, 240)
    ck("gesture normalization uses qa_v08 coords",
       g_tap["begin"] == {"x": 5000, "y": round(190 * 10000 / 480)}
       and g_swipe["begin"]["x"] > g_swipe["end"]["x"] and len(g_swipe["moves"]) == 3,
       (g_tap, g_swipe))
    ck("ring name / demo offsets",
       ring_name_from_probe(65.7) == "5H" and ring_name_from_probe(42.7) == "WK"
       and ring_name_from_probe(72.7) == "30D" and ring_name_from_probe(50.0) is None
       and q8.ring_matches({"ring_sweep_pct": 65.7}, 64.0)
       and lens_ring_matches({"ring_sweep_pct": 86.7}, 85.0)
       and not lens_ring_matches({"ring_sweep_pct": 65.7}, 85.0))

    # ---- Accent classes / pixel analysis ---------------------------------
    ck("accent palette matches contract",
       ACCENT_THEMES == (("signal", (199, 255, 58)), ("cyan", (77, 232, 255)),
                         ("amber", (255, 196, 0)), ("violet", (176, 140, 255)),
                         ("coral", (255, 110, 100))), ACCENT_THEMES)
    ck("accent_class palette mapping + neutral rejection",
       all(accent_class(*rgb) == name for name, rgb in ACCENT_THEMES)
       and accent_class(240, 238, 228) is None and accent_class(138, 143, 152) is None
       and accent_class(69, 76, 86) is None and accent_class(0, 0, 0) is None
       and accent_class(255, 110, 0) is None)
    ck("rpc headers/status constants",
       RPC_SERVICE_ID == "0x2001" and RPC_METHOD_SET_PREFS == 2 and RPC_METHOD_GET_PREFS == 3
       and RPC_METHOD_ACTION == 4 and STATUS_ACCEPTED == 0 and STATUS_REJECTED == 1)

    sig_rgb = _synthetic_main_rgb(accent=0, dot_count=3, active_index=0, left_pct=64.0)
    sig = analyze_v09_rgb(sig_rgb)
    ck("synthetic main SIGNAL: cap + 3 dots active0 signal",
       sig["cap_accent"]["signal"] >= 60 and sig["cap_accent_dominant"] == "signal"
       and sig["lens_dots"]["count"] == 3 and sig["lens_dots"]["active_index"] == 0
       and sig["lens_dots"]["active_class"] == "signal"
       and accent_cap_ok(sig, "signal") and not accent_cap_ok(sig, "cyan")
       and lens_dots_ok(sig, 3, 0, "signal") and not lens_dots_ok(sig, 3, 1, "signal"),
       {"cap": sig["cap_accent"], "dots": sig["lens_dots"]})
    amber2_rgb = _synthetic_main_rgb(accent=2, dot_count=2, active_index=0, left_pct=64.0)
    amber2 = analyze_v09_rgb(amber2_rgb)
    ck("synthetic main AMBER show_30d=off: 2 dots active0",
       amber2["lens_dots"]["count"] == 2 and amber2["lens_dots"]["active_index"] == 0
       and amber2["lens_dots"]["active_class"] == "amber"
       and amber2["cap_accent"]["amber"] >= 60 and amber2["cap_accent"]["signal"] == 0
       and accent_cap_ok(amber2, "amber") and not accent_cap_ok(amber2, "signal"),
       {"cap": amber2["cap_accent"], "dots": amber2["lens_dots"]})
    cyan1_rgb = _synthetic_main_rgb(accent=1, dot_count=3, active_index=1, left_pct=41.0)
    cyan1 = analyze_v09_rgb(cyan1_rgb)
    ck("synthetic main CYAN lens WK: 3 dots active1 + cyan cap",
       cyan1["lens_dots"]["count"] == 3 and cyan1["lens_dots"]["active_index"] == 1
       and cyan1["lens_dots"]["active_class"] == "cyan"
       and lens_dots_ok(cyan1, 3, 1, "cyan") and not lens_dots_ok(cyan1, 3, 0, "cyan")
       and accent_cap_ok(cyan1, "cyan") and not accent_cap_ok(cyan1, "signal"),
       {"cap": cyan1["cap_accent"], "dots": cyan1["lens_dots"]})
    amber3_rgb = _synthetic_main_rgb(accent=2, dot_count=3, active_index=2, left_pct=71.0)
    amber3 = analyze_v09_rgb(amber3_rgb)
    ck("synthetic main AMBER lens 30D: active2",
       lens_dots_ok(amber3, 3, 2, "amber") and accent_cap_ok(amber3, "amber"),
       {"dots": amber3["lens_dots"], "cap": amber3["cap_accent"]})

    tab_ok = True
    tab_detail: dict[str, Any] = {}
    for name, color in ACCENT_THEMES:
        probe_tab = tab_accent_probe(_synthetic_tab_rgb(1, color))
        tab_detail[name] = (probe_tab["selected_tab_accent"], probe_tab["selected_tab_accent_class"])
        if probe_tab["selected_tab_accent"] != 1 or probe_tab["selected_tab_accent_class"] != name:
            tab_ok = False
    ck("synthetic tab strip accent-aware selected tab (all 5 themes)", tab_ok, tab_detail)
    tab0 = tab_accent_probe(_synthetic_tab_rgb(0, (199, 255, 58)))
    bone_tab = tab_accent_probe(_synthetic_tab_rgb(1, (240, 238, 228)))
    ck("tab strip selected tab0 signal / neutral bone not selected",
       tab0["selected_tab_accent"] == 0 and tab0["selected_tab_accent_class"] == "signal"
       and bone_tab["selected_tab_accent"] == -1, (tab0, bone_tab))

    rows6 = row_ink_probe(_synthetic_rows_rgb(6), 6)
    rows5 = row_ink_probe(_synthetic_rows_rgb(5), 5)
    empty_rows = row_ink_probe(bytes(480 * 480 * 3), 6)
    ck("row probe 6 rows: all inked + >=5 bands",
       rows6["rows_inked"] == 6 and rows6["band_count"] >= 5 and row_bands_ok(rows6, 5)
       and all(row["center_y"] == center[1] for row, center in zip(rows6["rows"], DISPLAY_CENTERS_6)),
       rows6)
    ck("row probe 5 rows: all inked + >=4 bands",
       rows5["rows_inked"] == 5 and rows5["band_count"] >= 4 and row_bands_ok(rows5, 4),
       {"rows_inked": rows5["rows_inked"], "band_count": rows5["band_count"], "bands": rows5["bands"]})
    ck("row probe empty frame: no ink / not ok",
       empty_rows["rows_inked"] == 0 and empty_rows["band_count"] == 0 and not row_bands_ok(empty_rows, 4))

    temp_root = Path(r"C:\Windows\Temp\opencode")
    try:
        temp_root.mkdir(parents=True, exist_ok=True)
    except OSError:
        temp_root = Path(tempfile.gettempdir())
    temp_dir = Path(tempfile.mkdtemp(prefix="qa_v09_selftest_", dir=str(temp_root)))
    try:
        png_path = temp_dir / "synthetic_signal.png"
        q5.write_png_rgb(png_path, 480, 480, sig_rgb)
        decoded = decode_frame_v09(png_path)
        ck("decode_frame_v09 PNG synthesis: base + v0.9 probes",
           decoded.get("width") == 480 and decoded.get("height") == 480
           and bool(decoded.get("safety_within")) and decoded.get("topbar_mode") == "demo"
           and len(str(decoded.get("sha256"))) == 64
           and accent_cap_ok(decoded, "signal") and lens_dots_ok(decoded, 3, 0, "signal")
           and q8.chevron_pixels(sig_rgb) == 0,
           {k: decoded.get(k) for k in ("width", "height", "topbar_mode", "safety_within", "cap_accent_dominant")})
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    fixture = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v0.8" / "fixtures" / "main_demo_en.png"
    if fixture.is_file():
        fr = decode_frame_v09(fixture)
        ck("v0.8 fixture main demo decode: ring 65.7, cap signal, 3 dots, safety",
           q8.ring_matches(fr, 64.0) and int(fr["chevron_px"]) < 5 and bool(fr["safety_within"])
           and accent_cap_ok(fr, "signal") and (fr.get("lens_dots") or {}).get("count") == 3,
           {"ring": fr.get("ring_sweep_pct"), "cap": fr.get("cap_accent"), "dots": fr.get("lens_dots")})
    ck("qa_v08 reusable helpers present",
       all(hasattr(q8, name) for name in ("PushRunner", "decode_frame", "chevron_pixels", "selected_tab", "snapshot_windows"))
       and q8.selected_tab({"tab_green": [0, 3000, 0]}) == 1
       and q8.snapshot_windows({"master_window_id": "five_hour", "windows": [
           {"id": "five_hour", "role": "primary", "used_pct": 12},
           {"id": "seven_day", "role": "weekly", "used_pct": 41},
       ]})["hero_left"] == 88.0)

    # ---- Blocking / cleanup / status / CLI -------------------------------
    b1 = live_start_blocked({"ok": False, "error": "spawn_failed:missing"}, None, require_tick=False)
    b2 = live_start_blocked({"ok": True}, None, require_tick=True)
    b3 = live_start_blocked({"ok": True}, {"ok": True, "sent": True}, require_tick=True)
    ck("live start failure blocks",
       b1[0] is True and "spawn_failed" in str(b1[1])
       and b2[0] is True and "no successful" in str(b2[1]) and b3 == (False, None), (b1, b2, b3))
    ck("final status: blocked/failed/completed/skipped",
       final_status("not-started", [{"step": "x"}], [], {"blocked": True}) == "blocked"
       and final_status("not-started", [{"step": "x"}], [], {"blocked": False}) == "failed"
       and final_status("not-started", [], ["a"], {"blocked": False}) == "failed"
       and final_status("not-started", [], [], {"blocked": False}) == "completed"
       and final_status("skipped-busy", [], [], {}) == "skipped-busy"
       and final_status("expected-unsupported", [], [], {}) == "expected-unsupported")

    cleanup_log: list[str] = []

    class FakeGateway:
        def __init__(self, clean: bool) -> None:
            self.clean = clean

        def cleanup(self, **kwargs: Any) -> dict[str, Any]:
            cleanup_log.append("gateway")
            return {"clean": self.clean, "steps": []}

    class FakeRunner:
        def __init__(self, proc: Any = None, *, fail: bool = False, leave_open: bool = False) -> None:
            self.proc = proc
            self.fail = fail
            self.leave_open = leave_open

        def stop(self) -> dict[str, Any]:
            cleanup_log.append("runner")
            if self.fail:
                raise RuntimeError("stop boom")
            if not self.leave_open:
                self.proc = None
            return {"pid": 123, "killed": not self.leave_open, "method": "fake"}

    cleanup_log.clear()
    bundle = perform_cleanup(FakeGateway(True), FakeRunner(), device_id="d", release_owned=True, wait_seconds=0.0, logger=None)
    ck("cleanup stops runner then gateway, clean -> ok",
       bundle["ok"] is True and cleanup_log == ["runner", "gateway"] and bundle["cleanup"]["clean"] is True, bundle)
    bundle2 = perform_cleanup(FakeGateway(False), FakeRunner(), device_id="d", release_owned=True, wait_seconds=0.0, logger=None)
    ck("cleanup gateway not clean -> failed reason", bundle2["ok"] is False and bundle2["reason"] == "gateway_cleanup_not_clean", bundle2["reason"])
    bundle3 = perform_cleanup(FakeGateway(True), FakeRunner(proc=object(), leave_open=True), device_id="d", release_owned=True, wait_seconds=0.0, logger=None)
    ck("cleanup runner still open -> failed reason", bundle3["ok"] is False and bundle3["reason"] == "push_service_not_stopped", bundle3["reason"])
    cleanup_log.clear()
    bundle4 = perform_cleanup(FakeGateway(True), FakeRunner(fail=True), device_id="d", release_owned=True, wait_seconds=0.0, logger=None)
    ck("cleanup runner stop exception still cleans gateway",
       cleanup_log == ["runner", "gateway"] and bundle4["ok"] is False
       and "stop boom" in str(bundle4.get("runner_stop_error")), bundle4)

    args_default = parse_args([])
    ck("CLI defaults match contract",
       args_default.self_test is False and args_default.tag == "final" and args_default.out is None
       and args_default.interval == 4.0 and args_default.max_ticks == 14
       and args_default.live_gap_min == 16.2 and args_default.expiry_wait == 16.5
       and args_default.service_timeout == 30.0 and args_default.force is False
       and args_default.workspace == q3.DEFAULT_WORKSPACE
       and args_default.project == "projects/token_dial" and args_default.device_id == q3.DEFAULT_DEVICE_ID,
       vars(args_default))
    args_custom = parse_args([
        "--device", "--tag", "demo", "--out", "C:/tmp/out", "--device-id", "abc",
        "--interval", "3", "--max-ticks", "12", "--live-gap-min", "17.5",
        "--expiry-wait", "15", "--service-timeout", "25", "--force",
    ])
    ck("CLI custom flags parsed",
       args_custom.device is True and args_custom.tag == "demo" and Path(args_custom.out) == Path("C:/tmp/out")
       and args_custom.device_id == "abc" and args_custom.interval == 3.0 and args_custom.max_ticks == 12
       and args_custom.live_gap_min == 17.5 and args_custom.expiry_wait == 15.0
       and args_custom.service_timeout == 25.0 and args_custom.force is True)
    ck("resolve_out_dir default tag / override",
       resolve_out_dir(args_default) == DEFAULT_OUT_ROOT / "final"
       and resolve_out_dir(parse_args(["--tag", "nightly"])) == DEFAULT_OUT_ROOT / "nightly"
       and resolve_out_dir(parse_args(["--out", str(temp_root / "x")])) == (temp_root / "x").resolve())
    ck("validate_args ranges",
       validate_args(args_default) is None
       and validate_args(parse_args(["--interval", "0"])) is not None
       and validate_args(parse_args(["--interval", "15"])) is not None
       and validate_args(parse_args(["--max-ticks", "0"])) is not None
       and validate_args(parse_args(["--live-gap-min", "0"])) is not None
       and validate_args(parse_args(["--expiry-wait", "-1"])) is not None)
    ck("self-test result not ok when live blocked",
       final_status("not-started", [], [], {"blocked": True}) != "completed")

    print(f"\n{'[OK]' if not failures else '[FAIL]'} self-test: {count - len(failures)}/{count} passed")
    return 0 if not failures else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Token Dial v0.9 QA harness (display/settings/RPC/LIVE)")
    ap.add_argument("--self-test", action="store_true", help="Run offline logic self-test and exit")
    ap.add_argument("--device", action="store_true", help="Run device QA (default mode)")
    ap.add_argument("--tag", default="final", help="Output subdirectory under evidence/firmware/v0.9/")
    ap.add_argument("--out", type=Path, default=None, help="Explicit output directory")
    ap.add_argument("--workspace", type=Path, default=q3.DEFAULT_WORKSPACE)
    ap.add_argument("--project", default=q3.DEFAULT_PROJECT_REL)
    ap.add_argument("--device-id", default=q3.DEFAULT_DEVICE_ID)
    ap.add_argument("--iris-python", type=Path, default=None)
    ap.add_argument("--iris-script", type=Path, default=None)
    ap.add_argument("--gateway-timeout", type=float, default=45.0)
    ap.add_argument("--device-timeout", type=float, default=30.0)
    ap.add_argument("--cleanup-wait", type=float, default=42.0)
    ap.add_argument("--rpc-timeout", type=float, default=15.0)
    ap.add_argument("--action-wait", type=float, default=0.6)
    ap.add_argument("--interval", type=float, default=4.0)
    ap.add_argument("--max-ticks", type=int, default=14)
    ap.add_argument("--live-gap-min", type=float, default=16.2)
    ap.add_argument("--expiry-wait", type=float, default=16.5)
    ap.add_argument("--service-timeout", type=float, default=30.0)
    ap.add_argument("--force", action="store_true")
    return ap.parse_args(argv)


def validate_args(args: argparse.Namespace) -> str | None:
    if not (0.0 < float(args.interval) < 15.0):
        return "--interval must be >0 and <15"
    if int(args.max_ticks) < 1:
        return "--max-ticks must be >=1"
    if float(args.live_gap_min) <= 0.0:
        return "--live-gap-min must be >0"
    if float(args.expiry_wait) < 0.0:
        return "--expiry-wait must be >=0"
    if float(args.service_timeout) <= 0.0:
        return "--service-timeout must be >0"
    if float(args.rpc_timeout) <= 0.0:
        return "--rpc-timeout must be >0"
    if float(args.action_wait) < 0.0:
        return "--action-wait must be >=0"
    for name in ("gateway_timeout", "device_timeout", "cleanup_wait"):
        if float(getattr(args, name)) <= 0.0:
            return f"--{name.replace('_', '-')} must be >0"
    return None


def resolve_out_dir(args: argparse.Namespace) -> Path:
    if args.out:
        return Path(args.out).resolve()
    return (DEFAULT_OUT_ROOT / args.tag).resolve()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    if args.self_test:
        return self_test()
    error = validate_args(args)
    if error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    out = resolve_out_dir(args)
    out.mkdir(parents=True, exist_ok=True)
    logger = q3.Logger(out / "run.log")
    try:
        workspace = args.workspace.expanduser().resolve()
        project_arg = Path(args.project)
        project = project_arg if project_arg.is_absolute() else workspace / project_arg
        try:
            rel_project = project.resolve().relative_to(workspace).as_posix()
        except ValueError:
            rel_project = str(project)
        python_exe = q3.find_python()
        iris_python = q3.locate_iris_python(args.iris_python)
        iris_script = args.iris_script or (
            workspace / "submodule" / "esp-mosaico-utils" / "ESP-Iris" / "components"
            / "esp_iris" / "tools" / "esp_iris.py"
        )
        env, env_info = q3.build_environment(workspace, include_cc=False)
        logger.info(f"Token Dial v0.9 QA v{VERSION} -> {out}")
        q3._write_json(out / "environment.json", {
            "tool": TOOL_NAME,
            "version": VERSION,
            "generated_at": now_iso(),
            "platform": sys.platform,
            "python": sys.version.split()[0],
            "mosaico_python": python_exe,
            "iris_python": str(iris_python),
            "iris_script": str(iris_script),
            "workspace": str(workspace),
            "project": rel_project,
            "env": env_info,
        })
        if not iris_python.is_file() or not iris_script.is_file():
            logger.fail("ESP-Iris python/runtime not found")
            return 1
        result = run_device(
            args, out, workspace, rel_project, env, python_exe, iris_python, iris_script, logger,
        )
        write_summary(out, result)
        logger.info(
            f"v0.9 QA finished: status={result.get('status')} ok={result.get('ok')} "
            f"checks={sum(1 for item in (result.get('checks') or {}).values() if item.get('ok'))}/"
            f"{len(result.get('checks') or {})} screenshots={len(result.get('screenshots') or [])} "
            f"rpc_calls={len(result.get('rpc_calls') or [])}"
        )
        return 0 if result.get("ok") else 1
    finally:
        logger.close()


if __name__ == "__main__":
    raise SystemExit(main())
