#!/usr/bin/env python3
"""Token Dial v1.0 QA harness: Prototype Parity + Agent Deck + Voice Link.

Reuses qa_v09 / qa_v08 / qa_v03 helpers (GatewaySession, DeviceDriver,
PushRunner, RpcClient, decode_frame, ring/lens/tab probes, snapshot_windows,
live helpers, cleanup).  v1.0 adds:

1. Version gate >= 1.0 (`version_gate_1_0`, `--force` overrides).
2. Initial MAIN DEMO lens 0 check (ring ~65.7, no chevron, DEMO topbar,
   3 lens dots active 0, AI capsule ink at (50,448) inside hot zone
   x=26..76,y=430..468).
3. AGENTS screen (RPC AGENT_POLL 0x2001/6 -> 32B AGP1, fields validated):
   tap AI capsule -> agents_v10.png (topbar/chevron/safety; row cards ink
   + STOP present when count>0, or empty state ink when count==0); row tap
   selection verified via AGP1 selected_index when count>=2; back chevron
   (40,53) -> MAIN.  STOP is never tapped on real sessions.
4. MAIN horizontal swipe direction fix:
   finger-right 100->380 = next lens: 0->1->2->0 (5H 65.7 -> WK 42.7 ->
   30D 72.7 -> 5H 65.7); finger-left 380->100 = prev lens: 0->2->1->0.
5. DETAIL PULSE prototype layout (tap dial): detail_pulse_v10.png checks
   safety, chevron, selected PULSE tab (capsule accent or prototype bone
   fill), 5H/WK big-card ink, BURN/ETA card ink, source/OBS row ink and
   back-pill ink (x=24..116,y=430..460).  5H card (240,164) -> MAIN lens0;
   WK card (240,272) -> MAIN lens1; back pill (70,444) -> MAIN (lens kept).
   A MAIN 30D chip click is not part of the v1.0 hit contract and is not
   clicked (30D is verified via swipe + RPC lens state; documented in README).
6. Voice capture probe over official RPC:
   VOICE_CMD 0x2001/9 `0100` start -> wait --voice-wait (~1.5s) -> `0200`
   stop -> AGENT_POLL voice_len/clip_ready -> VOICE_CHUNK 0x2001/7 offset
   u32 LE -> AUD1 chunks -> PCM stats; VOICE_STATUS 0x2001/8 state=1 (AVS1
   header, clears clip) -> poll confirm clip cleared -> state=0 (hides
   overlay) -> cancel probe (`0100` start, `0300` cancel).  Optional check
   `voice_capture_probe` / `voice_cancel_probe`: a rejected/empty/all-zero
   /too-short clip is recorded as an explicit warning (never a fake PASS);
   `--require-voice` turns those optional checks into hard failures.  The
   voice probe runs before the LIVE push_service so the host AgentWorker
   cannot consume the QA clip.
7. Real OpenCode LIVE smoke (own push_service --source opencode --interval 4
   --max-ticks 14): snapshot provenance, LIVE 5H/WK/30D ring match with
   finger-right swipes, >16s continuity, LIVE MAIN + AGENTS screen
   (agents_live_v10.png; real session rows/STOP or empty state recorded,
   empty LIVE state emits a warning instead of faking sessions), stop service
   -> DEMO fallback -> final_main_demo_v10.png.
8. Outputs under evidence/firmware/v1.0/<tag>/ (or --out): device_matrix.json
   (checks/screenshots/gestures/rpc_calls/rpc/swipes/pulse/voice_capture/
   agents/live/cleanup/warnings), summary.md, run.log, environment.json,
   snapshots/snapshot_opencode_t0.json + t1.json, logs/, service_out/.
   Preflight refuses to race an already-running project Gateway
   (skipped-busy); cleanup stops only this run's push_service and Gateway.
9. --self-test runs fully offline (no device/network/real subprocess/build)
   and covers protocols (AGP1 32B/AUD1/AVS1/AVC1), geometry tables, fake
   RPC, synthetic PNG frame probes, snapshot/live helpers, optional-check
   semantics, version gate, cleanup and a complete mock device flow.

No restart/flash/serial.  Physical AI key (GPIO7) press is not automated and
remains a manual verification item documented in evidence/firmware/v1.0/README.md.
"""
from __future__ import annotations

import argparse
import base64
import copy
import json
import math
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

SCRIPT_PATH = Path(__file__).resolve()
TOOLS_DIR = SCRIPT_PATH.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import qa_v09 as q9  # noqa: E402
import qa_v08 as q8  # noqa: E402
import qa_v07 as q7  # noqa: E402
import qa_v03 as q3  # noqa: E402

q5 = q8.q5
q6 = q8.q6

TOKEN_DIAL_ROOT = SCRIPT_PATH.parents[1]
DEFAULT_OUT_ROOT = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v1.0"
BRIDGE_DIR = TOKEN_DIAL_ROOT / "bridge"
if str(BRIDGE_DIR) not in sys.path:
    sys.path.insert(0, str(BRIDGE_DIR))
from av_bridge import device_gate  # noqa: E402
TOOL_NAME = "token_dial/tools/qa_v10.py"
VERSION = "1.0"
MIN_VERSION = (1, 0)

# ---------------------------------------------------------------------------
# Geometry (contract: V1.0_PLAN.md sections B/C/D and runtime layout)
# ---------------------------------------------------------------------------
TAP_DIAL = q8.TAP_DIAL              # (240, 240) MAIN tap dial -> DETAIL PULSE
TAP_BACK = q8.TAP_BACK              # (40, 53) topbar chevron back
TAP_AI = (50, 448)                  # MAIN AI capsule center (NOT y=548)
AI_PILL_HIT_RECT = (26, 430, 77, 468)  # half-open: x in [26,76], y in [430,468)
PULSE_CARD_5H = (240, 164)          # PULSE big-card 5H tap -> MAIN lens 0
PULSE_CARD_WK = (240, 272)          # PULSE big-card WK tap -> MAIN lens 1
PULSE_BACK_PILL = (70, 444)         # PULSE bottom-left back pill -> MAIN
PULSE_BACK_HIT = (24, 430, 117, 460)   # half-open: x in [24,116], y in [430,460)
SWIPE_RIGHT_BEGIN = (100, 240)      # finger moves right (dx>0) -> next lens
SWIPE_RIGHT_END = (380, 240)
SWIPE_LEFT_BEGIN = (380, 240)       # finger moves left (dx<0) -> previous lens
SWIPE_LEFT_END = (100, 240)

AGENTS_ROW_TOPS = (88, 170, 252, 334)
AGENTS_CARD_H = 76
AGENTS_CARD_GAP = 6
AGENTS_CARD_X0, AGENTS_CARD_X1 = 28, 452
AGENTS_HIT_PAD = 2
AGENTS_HIT_X0, AGENTS_HIT_X1 = 26, 454
AGENTS_ROW_CENTERS = ((240, 126), (240, 208), (240, 290), (240, 372))
AGENTS_STOP_RECT = (356, 424, 453, 455)   # half-open: x=356..452, y=424..454
AGENTS_STOP_HIT_PAD = 3
AGENTS_STOP_CENTER = (404, 439)
AGENTS_BACK_RECT = (24, 26, 85, 69)       # inclusive hot zone [24,84]x[26,68]
AGENTS_ROW_MIN_INK = 40
AGENTS_ROW_MIN_LEFT_INK = 10
AGENTS_STOP_MIN_INK = 25
AGENTS_EMPTY_RECT = (110, 120, 371, 381)
AGENTS_EMPTY_MIN_INK = 20
AGENTS_SELECTED_ACCENT_MIN = 150
AGENTS_HINT_RECT = (28, 440, 330, 459)

LENS_NAMES = ("5H", "WK", "30D")
DEMO_RING_PROBE = dict(q9.DEMO_RING_PROBE)  # {"5H": 65.7, "WK": 42.7, "30D": 72.7}
DEMO_LEFT_PCT = dict(q9.DEMO_LEFT_PCT)      # {"5H": 64.0, "WK": 41.0, "30D": 71.0}

# PULSE v1.0 prototype regions (half-open [x0,x1) x [y0,y1)).
PULSE_REGIONS: dict[str, tuple[int, int, int, int]] = {
    "tabs": (28, 72, 452, 106),        # capsule/legacy strip
    "card_5h": (30, 112, 450, 222),    # 5H big card (contains (240,164))
    "card_wk": (30, 224, 450, 330),    # WK big card (contains (240,272))
    "burn_eta": (30, 330, 450, 400),   # BURN/ETA strip card
    "source_obs": (30, 400, 450, 430),  # source + OBS row
    "back_pill": PULSE_BACK_HIT,       # x=24..116, y=430..460
}
PULSE_REGION_MIN_INK = {
    "tabs": 100, "card_5h": 60, "card_wk": 60,
    "burn_eta": 40, "source_obs": 20, "back_pill": 15,
}
# Two tab strip geometries the PULSE probe understands:
# - v0.9/firmware capsule: 3 equal segments x=28..452, y=72..106
# - prototype: 3 tabs 92px wide starting at x=48, y=76..114
PULSE_TAB_GEOMETRIES: dict[str, dict[str, Any]] = {
    "capsule": {"y": (72, 106), "segs": ((28, 169), (169, 311), (311, 452))},
    "prototype": {"y": (76, 114), "segs": ((48, 140), (140, 232), (232, 324))},
}

# ---------------------------------------------------------------------------
# Protocols (contract: V1.0_PLAN.md sections C/D)
# ---------------------------------------------------------------------------
RPC_SERVICE_ID = "0x2001"
RPC_METHOD_SET_PREFS = 2
RPC_METHOD_GET_PREFS = 3
RPC_METHOD_ACTION = 4
RPC_METHOD_AGENT_SYNC = 5
RPC_METHOD_AGENT_POLL = 6
RPC_METHOD_VOICE_CHUNK = 7
RPC_METHOD_VOICE_STATUS = 8
RPC_METHOD_VOICE_CMD = 9
RPC_METHOD_TABLE = {
    2: "SET_PREFS (AVC1 24B) -> 1B 0/1",
    3: "GET_PREFS () -> AVC1 24B",
    4: "ACTION (4B) -> 1B 0/1",
    5: "AGENT_SYNC (AGS1) -> 1B 0/1",
    6: "AGENT_POLL () -> AGP1 32B",
    7: "VOICE_CHUNK (u32 LE offset) -> AUD1 hdr 8B + PCM <=3500B",
    8: "VOICE_STATUS (AVS1) -> 1B 0/1",
    9: "VOICE_CMD (2B [cmd,0]) -> 1B 0/1",
}

AGP1_LEN = 32
AGP1_MAGIC = b"AGP1"
AGP1_VERSION = 1
VOICE_FLAG_RECORDING = 0x01
VOICE_FLAG_CLIP_READY = 0x02
VOICE_FLAG_FETCHING = 0x04
VOICE_FLAG_MASK = 0x07

AUD1_HEADER_LEN = 8
AUD1_MAX_CHUNK = 3500
AUD1_MAX_TOTAL = 3508
AUD1_MAGIC = b"AUD1"
AUD1_VERSION = 1
AUD1_STATUS_OK = 0
AUD1_STATUS_UNAVAILABLE = 1
AUD1_STATUS_ERROR = 2

AVS1_HEADER_LEN = 12
AVS1_MAX_LEN = 4000
AVS1_MAGIC = b"AVS1"
AVS1_VERSION = 1
AVS1_STRIP_MAX_W = 320
AVS1_STRIP_MAX_H = 20
VOICE_STATE_IDLE = 0
VOICE_STATE_TRANSCRIBING = 1
VOICE_STATE_SENDING = 2
VOICE_STATE_SENT = 3
VOICE_STATE_ERROR = 4

VOICE_CMD_START = 1
VOICE_CMD_STOP = 2
VOICE_CMD_CANCEL = 3
VOICE_CMD_INJECT_TAP = 4
VOICE_CMD_NAMES = {
    VOICE_CMD_START: "start",
    VOICE_CMD_STOP: "stop",
    VOICE_CMD_CANCEL: "cancel",
    VOICE_CMD_INJECT_TAP: "inject_short_tap",
}
VOICE_MAX_BYTES = 160000   # 5 s @ 16 kHz mono S16LE
VOICE_MIN_BYTES = 1000     # "length > 1000" acceptance floor
VOICE_CHUNK_LOOP_CAP = 64  # > ceil(160000 / 3500) = 46

STATUS_ACCEPTED = q9.STATUS_ACCEPTED
STATUS_REJECTED = q9.STATUS_REJECTED


# ---------------------------------------------------------------------------
# Protocol codecs
# ---------------------------------------------------------------------------
def pack_agp1(
    *,
    voice_flags: int = 0,
    selected_index: int = 0,
    count: int = 0,
    last_sync_seq: int = 0,
    action_seq: int = 0,
    action_code: int = 0,
    action_index: int = 0,
    voice_len: int = 0,
    voice_seq: int = 0,
    version: int = AGP1_VERSION,
) -> bytes:
    """Pack the fixed 32-byte AGP1 AGENT_POLL response."""
    blob = struct.pack(
        "<4sBBBBIIBBHIII",
        AGP1_MAGIC, int(version) & 0xFF, int(voice_flags) & 0xFF,
        int(selected_index) & 0xFF, int(count) & 0xFF,
        int(last_sync_seq) & 0xFFFFFFFF, int(action_seq) & 0xFFFFFFFF,
        int(action_code) & 0xFF, int(action_index) & 0xFF, 0,
        int(voice_len) & 0xFFFFFFFF, int(voice_seq) & 0xFFFFFFFF, 0,
    )
    assert len(blob) == AGP1_LEN
    return blob


def validate_agp1(data: bytes | bytearray | None) -> tuple[bool, list[str], dict[str, Any] | None]:
    """Strict AGP1 structural validation.  Returns (ok, errors, fields)."""
    if not isinstance(data, (bytes, bytearray)):
        return False, ["payload is not bytes"], None
    raw = bytes(data)
    errors: list[str] = []
    if len(raw) != AGP1_LEN:
        return False, [f"length {len(raw)} != {AGP1_LEN}"], None
    if raw[0:4] != AGP1_MAGIC:
        errors.append(f"bad magic {raw[0:4]!r}")
    if raw[4] != AGP1_VERSION:
        errors.append(f"bad version {raw[4]}")
    flags = raw[5]
    if flags & ~VOICE_FLAG_MASK:
        errors.append(f"voice_flags=0x{flags:02x} reserved bits set")
    selected = raw[6]
    count = raw[7]
    if count > 4:
        errors.append(f"count={count} > 4")
    if not (selected == 0xFF or 0 <= selected <= 3):
        errors.append(f"selected_index={selected} invalid")
    elif selected != 0xFF:
        if count == 0 and selected != 0:
            errors.append(f"selected_index={selected} with count=0")
        elif count > 0 and selected >= count:
            errors.append(f"selected_index={selected} >= count={count}")
    last_sync_seq, action_seq = struct.unpack_from("<II", raw, 8)
    action_code = raw[16]
    action_index = raw[17]
    if action_code not in (0, 1):
        errors.append(f"action_code={action_code} invalid")
    if action_index > 3:
        errors.append(f"action_index={action_index} > 3")
    if raw[18] != 0 or raw[19] != 0:
        errors.append(f"reserved[18..19]={raw[18]},{raw[19]} must be 0")
    voice_len, voice_seq = struct.unpack_from("<II", raw, 20)
    if raw[28:32] != b"\x00\x00\x00\x00":
        errors.append(f"reserved[28..31]={raw[28:32].hex()} must be 0")
    if errors:
        return False, errors, None
    fields: dict[str, Any] = {
        "magic": "AGP1", "version": raw[4], "voice_flags": flags,
        "recording": bool(flags & VOICE_FLAG_RECORDING),
        "clip_ready": bool(flags & VOICE_FLAG_CLIP_READY),
        "fetching": bool(flags & VOICE_FLAG_FETCHING),
        "selected_index": selected, "count": count,
        "last_sync_seq": last_sync_seq, "action_seq": action_seq,
        "action_code": action_code, "action_index": action_index,
        "voice_len": voice_len, "voice_seq": voice_seq,
    }
    return True, [], fields


def agp1_consistency_errors(fields: Mapping[str, Any] | None) -> list[str]:
    errors: list[str] = []
    if not isinstance(fields, Mapping):
        return ["no_fields"]
    flags = int(fields.get("voice_flags") or 0)
    if (flags & VOICE_FLAG_CLIP_READY) and int(fields.get("voice_len") or 0) == 0:
        errors.append("clip_ready_with_zero_voice_len")
    if (flags & VOICE_FLAG_FETCHING) and not (flags & VOICE_FLAG_CLIP_READY):
        errors.append("fetching_without_clip_ready")
    return errors


def pack_aud1(pcm: bytes = b"", *, status: int = AUD1_STATUS_OK, version: int = AUD1_VERSION) -> bytes:
    """Pack a VOICE_CHUNK response: AUD1 8B header + PCM bytes."""
    pcm = bytes(pcm)
    if status == AUD1_STATUS_OK:
        if len(pcm) > AUD1_MAX_CHUNK:
            raise ValueError(f"AUD1 chunk {len(pcm)} > {AUD1_MAX_CHUNK}")
    else:
        pcm = b""
    header = struct.pack("<4sBBH", AUD1_MAGIC, int(version) & 0xFF, int(status) & 0xFF, len(pcm))
    return header + pcm


def validate_aud1(data: bytes | bytearray | None) -> tuple[bool, list[str], dict[str, Any] | None]:
    if not isinstance(data, (bytes, bytearray)):
        return False, ["payload is not bytes"], None
    raw = bytes(data)
    if len(raw) < AUD1_HEADER_LEN:
        return False, [f"length {len(raw)} < {AUD1_HEADER_LEN}"], None
    errors: list[str] = []
    if raw[0:4] != AUD1_MAGIC:
        errors.append(f"bad magic {raw[0:4]!r}")
    if raw[4] != AUD1_VERSION:
        errors.append(f"bad version {raw[4]}")
    status = raw[5]
    if status not in (AUD1_STATUS_OK, AUD1_STATUS_UNAVAILABLE, AUD1_STATUS_ERROR):
        errors.append(f"status={status} invalid")
    length = struct.unpack_from("<H", raw, 6)[0]
    if length > AUD1_MAX_CHUNK:
        errors.append(f"len={length} > {AUD1_MAX_CHUNK}")
    if len(raw) != AUD1_HEADER_LEN + length:
        errors.append(f"length {len(raw)} != {AUD1_HEADER_LEN}+{length}")
    if status != AUD1_STATUS_OK and length != 0:
        errors.append(f"status={status} with len={length} (must be 0)")
    if status == AUD1_STATUS_OK and len(raw) != AUD1_HEADER_LEN + length:
        errors.append("ok chunk payload length mismatch")
    if errors:
        return False, errors, None
    return True, [], {
        "magic": "AUD1", "version": raw[4], "status": status,
        "len": length, "pcm": raw[AUD1_HEADER_LEN:],
    }


def pack_voice_status(
    state: int, *, strip: tuple[int, int, bytes] | None = None,
) -> bytes:
    """Pack an AVS1 VOICE_STATUS payload (method 8)."""
    if isinstance(state, bool) or not isinstance(state, int) or not (0 <= state <= 4):
        raise ValueError(f"invalid VOICE_STATUS state {state!r}")
    if strip is None:
        flags, w, h, bitmap = 0, 0, 0, b""
    else:
        w, h, bitmap = strip
        if isinstance(w, bool) or isinstance(h, bool) or not isinstance(w, int) or not isinstance(h, int):
            raise ValueError("strip w/h must be ints")
        if not (1 <= w <= AVS1_STRIP_MAX_W) or not (1 <= h <= AVS1_STRIP_MAX_H):
            raise ValueError(f"strip {w}x{h} out of range 1..320 x 1..20")
        bitmap = bytes(bitmap)
        expected = ((w + 7) // 8) * h
        if len(bitmap) != expected:
            raise ValueError(f"strip bitmap {len(bitmap)} != {expected}")
        flags = 1
    blob = struct.pack("<4sBBBBHH", AVS1_MAGIC, AVS1_VERSION, state, flags, 0, w, h) + bitmap
    if len(blob) > AVS1_MAX_LEN:
        raise ValueError(f"AVS1 length {len(blob)} > {AVS1_MAX_LEN}")
    return blob


def validate_avs1(data: bytes | bytearray | None) -> tuple[bool, list[str], dict[str, Any] | None]:
    if not isinstance(data, (bytes, bytearray)):
        return False, ["payload is not bytes"], None
    raw = bytes(data)
    if len(raw) < AVS1_HEADER_LEN:
        return False, [f"length {len(raw)} < {AVS1_HEADER_LEN}"], None
    errors: list[str] = []
    if len(raw) > AVS1_MAX_LEN:
        errors.append(f"length {len(raw)} > {AVS1_MAX_LEN}")
    if raw[0:4] != AVS1_MAGIC:
        errors.append(f"bad magic {raw[0:4]!r}")
    if raw[4] != AVS1_VERSION:
        errors.append(f"bad version {raw[4]}")
    state = raw[5]
    if state > VOICE_STATE_ERROR:
        errors.append(f"state={state} invalid")
    flags = raw[6]
    if flags & ~0x01:
        errors.append(f"flags=0x{flags:02x} reserved bits set")
    if raw[7] != 0:
        errors.append(f"reserved[7]={raw[7]} must be 0")
    w, h = struct.unpack_from("<HH", raw, 8)
    has_strip = bool(flags & 0x01)
    if has_strip:
        if not (1 <= w <= AVS1_STRIP_MAX_W):
            errors.append(f"strip_w={w} out of 1..{AVS1_STRIP_MAX_W}")
        if not (1 <= h <= AVS1_STRIP_MAX_H):
            errors.append(f"strip_h={h} out of 1..{AVS1_STRIP_MAX_H}")
        else:
            expected = ((w + 7) // 8) * h if w >= 1 else 0
            if len(raw) != AVS1_HEADER_LEN + expected:
                errors.append(f"length {len(raw)} != {AVS1_HEADER_LEN}+{expected}")
    else:
        if w != 0 or h != 0:
            errors.append(f"no-strip w/h={w},{h} must be 0")
        if len(raw) != AVS1_HEADER_LEN:
            errors.append(f"no-strip length {len(raw)} != {AVS1_HEADER_LEN}")
    if errors:
        return False, errors, None
    return True, [], {
        "magic": "AVS1", "version": raw[4], "state": state, "flags": flags,
        "has_strip": has_strip, "strip_w": w, "strip_h": h,
        "bitmap": raw[AVS1_HEADER_LEN:],
    }


def parse_rpc_bytes(record: Mapping[str, Any] | None) -> bytes | None:
    if not isinstance(record, Mapping):
        return None
    hex_value = record.get("response_hex")
    if not isinstance(hex_value, str):
        return None
    try:
        return bytes.fromhex(hex_value)
    except ValueError:
        return None


def brief_rpc(record: Mapping[str, Any] | None) -> dict[str, Any]:
    if not isinstance(record, Mapping):
        return {}
    keep = ("seq", "label", "method", "payload_hex", "response_hex", "response_bytes",
            "ok", "error", "status_byte", "accepted", "agp1_valid", "aud1_valid",
            "elapsed_seconds", "transport_ok")
    return {key: record.get(key) for key in keep if key in record}


def pcm_stats(pcm: bytes) -> dict[str, Any]:
    """Stats for 16 kHz mono S16LE PCM (never logs raw audio)."""
    n = len(pcm)
    if n == 0:
        return {
            "bytes": 0, "nonzero_bytes": 0, "nonzero_ratio": 0.0,
            "peak": 0, "peak_byte": 0, "rms": 0.0, "sample_alignment_ok": True,
        }
    nonzero = sum(1 for b in pcm if b != 0)
    peak_byte = max(pcm)
    even = n - (n % 2)
    if even >= 2:
        samples = struct.unpack("<%dh" % (even // 2), pcm[:even])
        peak_abs = max(abs(s) for s in samples)
        rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    else:
        peak_abs = 0
        rms = 0.0
    return {
        "bytes": n,
        "nonzero_bytes": nonzero,
        "nonzero_ratio": round(nonzero / n, 4),
        "peak": int(peak_abs),
        "peak_byte": int(peak_byte),
        "rms": round(rms, 2),
        "sample_alignment_ok": (n % 2 == 0),
    }


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------
def ai_pill_hit(x: int, y: int) -> bool:
    """MAIN AI capsule hot zone: x in [26,76], y in [430,468)."""
    x0, y0, x1, y1 = AI_PILL_HIT_RECT
    return x0 <= x < x1 and y0 <= y < y1


def pulse_back_pill_hit(x: int, y: int) -> bool:
    """DETAIL back pill hot zone: x in [24,116], y in [430,460)."""
    x0, y0, x1, y1 = PULSE_BACK_HIT
    return x0 <= x < x1 and y0 <= y < y1


def agents_back_hit(x: int, y: int) -> bool:
    """AGENTS topbar back chevron hot zone [24,84]x[26,68]."""
    return 24 <= x <= 84 and 26 <= y <= 68


def agents_card_rect(index: int) -> tuple[int, int, int, int]:
    """Half-open card rect x=28..452, y=top..top+75 (h=76)."""
    top = AGENTS_ROW_TOPS[index]
    return (AGENTS_CARD_X0, top, AGENTS_CARD_X1 + 1, top + AGENTS_CARD_H)


def agents_hit_row(x: int, y: int) -> int:
    """Mirror av_agent_hit_row: card rects expanded 2 px, 2 px dead zone."""
    if not (AGENTS_HIT_X0 <= x <= AGENTS_HIT_X1):
        return -1
    for index, top in enumerate(AGENTS_ROW_TOPS):
        if (top - AGENTS_HIT_PAD) <= y <= (top + AGENTS_CARD_H - 1 + AGENTS_HIT_PAD):
            return index
    return -1


def agents_hit_stop(x: int, y: int, count: int = 1) -> bool:
    """Mirror av_agent_hit_stop: STOP rect x=356..452,y=424..454 +3px."""
    if int(count) <= 0:
        return False
    pad = AGENTS_STOP_HIT_PAD
    return (356 - pad) <= x <= (452 + pad) and (424 - pad) <= y <= (454 + pad)


def agents_row_center(index: int) -> tuple[int, int]:
    return AGENTS_ROW_CENTERS[index]


def expected_lens_sequence(direction: int, start: int = 0, steps: int = 3, count: int = 3) -> list[int]:
    """v1.0 swipe contract: dx>0 (finger right) = next lens (+1), dx<0 = prev."""
    step = 1 if direction > 0 else -1
    cur = int(start) % count
    out: list[int] = []
    for _ in range(steps):
        cur = (cur + step) % count
        out.append(cur)
    return out


def swipe_next_gesture() -> dict[str, Any]:
    return q8.swipe_gesture(*SWIPE_RIGHT_BEGIN, *SWIPE_RIGHT_END, steps=4)


def swipe_prev_gesture() -> dict[str, Any]:
    return q8.swipe_gesture(*SWIPE_LEFT_BEGIN, *SWIPE_LEFT_END, steps=4)


def version_ok(app_version: Any) -> bool:
    parsed = q3.parse_version_tuple(app_version)
    return bool(parsed and parsed >= MIN_VERSION)


# ---------------------------------------------------------------------------
# Pixel probes
# ---------------------------------------------------------------------------
def region_stats(
    rgb: bytes, x0: int, y0: int, x1: int, y1: int, *, threshold: int = 80,
) -> dict[str, Any]:
    """Half-open region stats: ink = pixels with max(r,g,b) > threshold."""
    x0c, x1c = max(0, int(x0)), min(480, int(x1))
    y0c, y1c = max(0, int(y0)), min(480, int(y1))
    ink = 0
    nonblack = 0
    peak = 0
    pixels = 0
    if len(rgb) == 480 * 480 * 3 and x1c > x0c and y1c > y0c:
        for y in range(y0c, y1c):
            row = y * 480
            for x in range(x0c, x1c):
                o = (row + x) * 3
                r, g, b = rgb[o], rgb[o + 1], rgb[o + 2]
                mx = max(r, g, b)
                if mx > 8:
                    nonblack += 1
                if mx > threshold:
                    ink += 1
                if mx > peak:
                    peak = mx
        pixels = (x1c - x0c) * (y1c - y0c)
    return {
        "rect": [int(x0), int(y0), int(x1), int(y1)],
        "ink": ink, "peak": peak, "nonblack": nonblack, "pixels": pixels,
    }


def count_accent_pixels(rgb: bytes, x0: int, y0: int, x1: int, y1: int) -> int:
    if len(rgb) != 480 * 480 * 3:
        return 0
    count = 0
    for y in range(max(0, int(y0)), min(480, int(y1))):
        row = y * 480
        for x in range(max(0, int(x0)), min(480, int(x1))):
            o = (row + x) * 3
            if q9.accent_class(rgb[o], rgb[o + 1], rgb[o + 2]) is not None:
                count += 1
    return count


def pulse_tabs_probe(rgb: bytes) -> dict[str, Any]:
    """Identify the selected DETAIL tab robustly for both capsule (accent
    pill, v0.9) and prototype (bone-filled left-aligned) tab styles."""
    out: dict[str, Any] = {"geometries": {}, "selected": -1, "method": "none"}
    if len(rgb) != 480 * 480 * 3:
        out.update({"accent_selected": -1, "green_selected": -1, "accent_totals": [0, 0, 0]})
        return out
    accent = q9.tab_accent_probe(rgb)
    green_counts = q8.tab_green_counts(rgb)
    green_sel = q8.selected_tab({"tab_green": green_counts})
    candidates: list[tuple[str, dict[str, Any]]] = []
    for name, geom in PULSE_TAB_GEOMETRIES.items():
        y0, y1 = geom["y"]
        scores: list[float] = []
        for sx0, sx1 in geom["segs"]:
            total = 0
            bright = 0
            for y in range(y0, y1):
                row = y * 480
                for x in range(sx0, sx1):
                    o = (row + x) * 3
                    total += 1
                    if max(rgb[o], rgb[o + 1], rgb[o + 2]) > 90:
                        bright += 1
            scores.append(round(bright / total, 4) if total else 0.0)
        order = sorted(range(3), key=lambda i: scores[i], reverse=True)
        best, second = order[0], order[1]
        margin = round(scores[best] - scores[second], 4)
        clear = scores[best] >= 0.35 and margin >= 0.20
        info = {"scores": scores, "selected": best if clear else -1, "margin": margin, "clear": clear}
        out["geometries"][name] = info
        if clear:
            candidates.append((name, info))
    accent_sel = int(accent.get("selected_tab_accent", -1))
    if candidates:
        name, info = max(candidates, key=lambda item: item[1]["margin"])
        out["selected"] = int(info["selected"])
        out["method"] = f"fill_{name}"
    elif accent_sel >= 0:
        out["selected"] = accent_sel
        out["method"] = "accent"
    elif green_sel >= 0:
        out["selected"] = int(green_sel)
        out["method"] = "green"
    out["accent_selected"] = accent_sel
    out["green_selected"] = int(green_sel)
    out["accent_totals"] = accent.get("tab_accent_totals")
    return out


def pulse_probe(rgb: bytes) -> dict[str, Any]:
    """Measure PULSE v1.0 prototype regions (cards / burn / source / back pill)."""
    regions: dict[str, Any] = {}
    region_ok: dict[str, bool] = {}
    for name, (x0, y0, x1, y1) in PULSE_REGIONS.items():
        stats = region_stats(rgb, x0, y0, x1, y1, threshold=80)
        stats["ink_ok"] = stats["ink"] >= int(PULSE_REGION_MIN_INK[name])
        stats["min_ink"] = int(PULSE_REGION_MIN_INK[name])
        regions[name] = stats
        region_ok[name] = bool(stats["ink_ok"])
    cards_ok = region_ok.get("card_5h", False) and region_ok.get("card_wk", False)
    lower_ok = all(region_ok.get(k, False) for k in ("burn_eta", "source_obs", "back_pill"))
    return {
        "regions": regions,
        "region_ok": region_ok,
        "all_region_ok": all(region_ok.values()),
        "cards_ok": cards_ok,
        "lower_ok": lower_ok,
    }


def _empty_agents_probe() -> dict[str, Any]:
    return {
        "rows": [], "rows_inked": 0, "state": "unknown", "stop_ink": 0,
        "stop_present": False, "empty_ink": 0, "empty_rect": list(AGENTS_EMPTY_RECT),
        "hint_ink": 0, "selected_row_guess": -1,
    }


def agents_screen_probe(rgb: bytes) -> dict[str, Any]:
    """AGENTS screen probe: 4 row cards (left ink anchor so centered empty
    text is not mistaken for a row), STOP button ink, empty-state ink."""
    if len(rgb) != 480 * 480 * 3:
        return _empty_agents_probe()
    rows: list[dict[str, Any]] = []
    for index in range(4):
        top = AGENTS_ROW_TOPS[index]
        rect = agents_card_rect(index)
        stats = region_stats(rgb, rect[0], rect[1], rect[2], rect[3], threshold=80)
        left = region_stats(rgb, 32, top, 130, top + AGENTS_CARD_H, threshold=80)
        accent_px = count_accent_pixels(rgb, rect[0], rect[1], rect[2], rect[3])
        ink_ok = stats["ink"] >= AGENTS_ROW_MIN_INK and left["ink"] >= AGENTS_ROW_MIN_LEFT_INK
        rows.append({
            "row": index, "x0": rect[0], "y0": rect[1], "x1": rect[2] - 1, "y1": rect[3] - 1,
            "center": list(AGENTS_ROW_CENTERS[index]),
            "ink": stats["ink"], "nonblack": stats["nonblack"],
            "left_ink": left["ink"], "peak": stats["peak"],
            "accent_px": accent_px, "ink_ok": bool(ink_ok),
        })
    rows_inked = sum(1 for item in rows if item["ink_ok"])
    empty = region_stats(rgb, *AGENTS_EMPTY_RECT, threshold=80)
    stop = region_stats(rgb, *AGENTS_STOP_RECT, threshold=80)
    hint = region_stats(rgb, *AGENTS_HINT_RECT, threshold=80)
    stop_present = stop["ink"] >= AGENTS_STOP_MIN_INK
    if rows_inked > 0:
        state = "rows"
    elif empty["ink"] >= AGENTS_EMPTY_MIN_INK:
        state = "empty"
    else:
        state = "unknown"
    best_row = max(range(4), key=lambda i: int(rows[i]["accent_px"]))
    selected_guess = best_row if int(rows[best_row]["accent_px"]) >= AGENTS_SELECTED_ACCENT_MIN else -1
    return {
        "rows": rows,
        "rows_inked": rows_inked,
        "state": state,
        "empty_ink": empty["ink"],
        "empty_nonblack": empty["nonblack"],
        "empty_rect": list(AGENTS_EMPTY_RECT),
        "stop_ink": stop["ink"],
        "stop_present": bool(stop_present),
        "stop_rect": list(AGENTS_STOP_RECT),
        "hint_ink": hint["ink"],
        "selected_row_guess": selected_guess,
    }


def agents_content_ok(probe: Mapping[str, Any] | None, count: int | None) -> tuple[bool, dict[str, Any]]:
    """Compare AGENTS pixel probe with authoritative AGP1 count."""
    ap = probe if isinstance(probe, Mapping) else {}
    state = ap.get("state")
    rows_inked = int(ap.get("rows_inked") or 0)
    stop_present = bool(ap.get("stop_present"))
    detail: dict[str, Any] = {
        "expected_count": count, "state": state, "rows_inked": rows_inked,
        "stop_present": stop_present, "stop_ink": ap.get("stop_ink"),
        "empty_ink": ap.get("empty_ink"),
        "selected_row_guess": ap.get("selected_row_guess"),
    }
    if count is None:
        ok = state in ("rows", "empty") and (
            (state == "rows" and stop_present) or (state == "empty" and not stop_present)
        )
        detail["reason"] = "agent_poll_unavailable_fallback_pixel_classification"
        return bool(ok), detail
    expected = min(max(int(count), 0), 4)
    if expected > 0:
        ok = state == "rows" and rows_inked == expected and stop_present
        detail["expected_rows"] = expected
        return bool(ok), detail
    ok = state == "empty" and rows_inked == 0 and not stop_present
    detail["expected_rows"] = 0
    return bool(ok), detail


# ---------------------------------------------------------------------------
# Frame decoding / probe / RPC client
# ---------------------------------------------------------------------------
_FRAME_CACHE: dict[str, dict[str, Any]] = {}
_FRAME_CACHE_ORDER: list[str] = []
_FRAME_CACHE_MAX = 64


def _decode_frame_uncached(path: Path, sha256: str) -> dict[str, Any]:
    """Single PNG decode feeding qa_v08 probes + qa_v09 probes + v1.0 probes."""
    w, h, rgb = q3.decode_png_rgb(path)
    feats = q6.extract_features_v06(rgb, w, h, with_safety=True)
    top = q6.topbar_probe(feats)
    ring = q7.ring_sweep_probe_v07(rgb, w, h)
    prov = q7.provider_label_probe_v07(rgb, w, h)
    week = q7.week_fill_probe(rgb, w, h)
    green_content = int(feats.get("green_pixels") or 0) - int(top.get("green") or 0)
    frame: dict[str, Any] = {
        "file": path.name,
        "width": w,
        "height": h,
        "sha256": sha256,
        "nonblack_ratio": float(feats.get("nonblack_ratio") or 0.0),
        "green_pixels": int(feats.get("green_pixels") or 0),
        "green_content": green_content,
        "yellow_pixels": int(feats.get("yellow_pixels") or 0),
        "topbar_mode": top.get("mode"),
        "topbar_green": int(top.get("green") or 0),
        "topbar_cyan": int(top.get("cyan") or 0),
        "ring_sweep_pct": ring.get("sweep_pct") if ring.get("ok") else None,
        "ring_gaps": ring.get("gaps"),
        "provider_bw": prov.get("bw") if prov.get("ok") else None,
        "provider_bh": prov.get("bh") if prov.get("ok") else None,
        "week_segments": int(week.get("segments_bright") or 0) if week.get("ok") else None,
        "chevron_px": q8.chevron_pixels(rgb),
        "safety_within": bool((feats.get("safety") or {}).get("within")),
        "safety": feats.get("safety"),
        "tab_green": q8.tab_green_counts(rgb),
    }
    if w == 480 and h == 480 and len(rgb) == 480 * 480 * 3:
        frame.update(q9.analyze_v09_rgb(rgb))
        frame["pulse_probe"] = pulse_probe(rgb)
        frame["pulse_tabs"] = pulse_tabs_probe(rgb)
        frame["pulse_tab_selected"] = int((frame["pulse_tabs"] or {}).get("selected", -1))
        frame["agents_probe"] = agents_screen_probe(rgb)
        frame["ai_pill_ink"] = region_stats(rgb, *AI_PILL_HIT_RECT, threshold=80)
        proto_back = region_stats(rgb, 46, 36, 80, 68, threshold=140)
        frame["detail_back_probe"] = {
            "chevron_px": int(frame.get("chevron_px") or 0),
            "proto_back_ink": int(proto_back["ink"]),
            "proto_rect": list(proto_back["rect"]),
            "ok": int(frame.get("chevron_px") or 0) >= 5 or int(proto_back["ink"]) >= 15,
        }
    return frame


def decode_frame_v10(path: Path) -> dict[str, Any]:
    """v1.0 frame decode with a small content-addressed cache (used across
    repeated synthetic/mock frames in self-test; device screenshots are unique)."""
    sha = q3.sha256_file(path)
    cached = _FRAME_CACHE.get(sha)
    if cached is not None:
        frame = copy.deepcopy(cached)
        frame["file"] = path.name
        return frame
    frame = _decode_frame_uncached(path, sha)
    _FRAME_CACHE[sha] = frame
    _FRAME_CACHE_ORDER.append(sha)
    while len(_FRAME_CACHE_ORDER) > _FRAME_CACHE_MAX:
        old = _FRAME_CACHE_ORDER.pop(0)
        _FRAME_CACHE.pop(old, None)
    return copy.deepcopy(frame)


def frame_brief_v10(frame: Mapping[str, Any]) -> dict[str, Any]:
    brief = q9.frame_brief(frame)
    pp = frame.get("pulse_probe") or {}
    ap = frame.get("agents_probe") or {}
    tabs = frame.get("pulse_tabs") or {}
    brief.update({
        "agents_state": ap.get("state"),
        "agents_rows_inked": ap.get("rows_inked"),
        "agents_stop_present": ap.get("stop_present"),
        "agents_selected_guess": ap.get("selected_row_guess"),
        "pulse_all_region_ok": pp.get("all_region_ok"),
        "pulse_cards_ok": pp.get("cards_ok"),
        "pulse_lower_ok": pp.get("lower_ok"),
        "pulse_tab_selected": frame.get("pulse_tab_selected"),
        "pulse_tab_method": tabs.get("method"),
        "ai_pill_ink": (frame.get("ai_pill_ink") or {}).get("ink"),
    })
    return brief


class ProbeV10(q9.ProbeV09):
    """qa_v09 probe with v1.0 frame decoding and explicit lens gestures."""

    def _gated_screenshot(self, target: Path, label: str) -> dict[str, Any]:
        # ESP-Iris rejects SCREEN frames with ESP_ERR_INVALID_STATE (0x103)
        # while an RPC holds the device service executor. Hold the shared
        # quiet lock so bridge AgentWorker/live RPC callers pause; retry a
        # transient 0x103 while still holding the lock so an in-flight RPC
        # can finish. Any other error is returned unchanged (no fake PASS).
        with device_gate.quiet_window(settle=0.12):
            res: dict[str, Any] = {}
            for attempt in range(3):
                res = self.driver.ctl_screenshot(target)
                if res.get("ok"):
                    return res
                tail = str(res.get("stderr_tail") or res.get("stdout_tail") or "")
                if attempt < 2 and "0x00000103" in tail:
                    self.logger.info(
                        f"screenshot {label} hit transient device 0x103 "
                        f"(attempt {attempt + 1}); retrying under quiet window"
                    )
                    time.sleep(0.12)
                    continue
                return res
            return res

    def shot(self, name: str, results: dict[str, Any]) -> dict[str, Any]:
        target = (self.out / name).resolve()
        if target.exists():
            target.unlink()
        res = self._gated_screenshot(target, name)
        if not res.get("ok"):
            raise q3.DeviceFlowError(
                f"screenshot {name} failed: {res.get('stderr_tail') or res.get('stdout_tail')}"
            )
        frame = decode_frame_v10(target)
        results.setdefault("screenshots", []).append(frame)
        dots = frame.get("lens_dots") or {}
        ap = frame.get("agents_probe") or {}
        pp = frame.get("pulse_probe") or {}
        self.logger.info(
            f"shot {name}: top={frame.get('topbar_mode')} ring={frame.get('ring_sweep_pct')} "
            f"prov={frame.get('provider_bw')} week={frame.get('week_segments')} "
            f"cap={frame.get('cap_accent_dominant')}:{frame.get('cap_accent_dominant_px')} "
            f"dots={dots.get('count')}/{dots.get('active_index')}/{dots.get('active_class')} "
            f"tab={frame.get('pulse_tab_selected')} chev={frame.get('chevron_px')} "
            f"agents={ap.get('state')}:{ap.get('rows_inked')}/stop={ap.get('stop_present')} "
            f"pulse_ok={pp.get('all_region_ok')} safety={frame.get('safety_within')} "
            f"sha={str(frame.get('sha256'))[:12]}"
        )
        return frame

    def peek(self) -> dict[str, Any]:
        target = (self.out / "_peek.png").resolve()
        if target.exists():
            target.unlink()
        res = self._gated_screenshot(target, "_peek")
        if not res.get("ok"):
            target.unlink(missing_ok=True)
            raise q3.DeviceFlowError(
                f"probe screenshot failed: {res.get('stderr_tail') or res.get('stdout_tail')}"
            )
        try:
            return decode_frame_v10(target)
        finally:
            target.unlink(missing_ok=True)

    def swipe_next_lens(self, reason: str) -> dict[str, Any]:
        return self.gesture("swipe_right_lens_next", swipe_next_gesture(), reason)

    def swipe_prev_lens(self, reason: str) -> dict[str, Any]:
        return self.gesture("swipe_left_lens_prev", swipe_prev_gesture(), reason)


class RpcClientV10(q9.RpcClient):
    """Official CLI raw RPC client with v1.0 AGP1/AUD1/AVS1 codecs."""

    def agent_poll(self, label: str = "agent_poll") -> tuple[dict[str, Any] | None, dict[str, Any]]:
        record = self.raw(RPC_METHOD_AGENT_POLL, b"", label=label)
        fields: dict[str, Any] | None = None
        if record.get("ok"):
            data = parse_rpc_bytes(record)
            ok, errs, parsed = validate_agp1(data)
            record["agp1_valid"] = bool(ok)
            if ok and parsed is not None:
                cons = agp1_consistency_errors(parsed)
                record["agp1_consistency_errors"] = cons
                record["agp1"] = parsed
                fields = parsed
            else:
                record["ok"] = False
                record["error"] = "invalid_agp1:" + "; ".join(errs)
        else:
            record["agp1_valid"] = False
        return fields, record

    def voice_cmd(self, cmd: int, label: str = "voice_cmd") -> tuple[int | None, dict[str, Any]]:
        payload = bytes([int(cmd) & 0xFF, 0])
        record = self.raw(RPC_METHOD_VOICE_CMD, payload, label=label)
        status: int | None = None
        if record.get("ok"):
            data = parse_rpc_bytes(record)
            status, err = q9.parse_status(data)
            record["status_byte"] = status
            record["accepted"] = status == STATUS_ACCEPTED
            if err is not None:
                record["ok"] = False
                record["error"] = "status:" + err
        return status, record

    def voice_chunk(self, offset: int, label: str = "voice_chunk") -> tuple[dict[str, Any] | None, dict[str, Any]]:
        payload = struct.pack("<I", int(offset) & 0xFFFFFFFF)
        record = self.raw(RPC_METHOD_VOICE_CHUNK, payload, label=label)
        parsed: dict[str, Any] | None = None
        if record.get("ok"):
            data = parse_rpc_bytes(record)
            ok, errs, chunk = validate_aud1(data)
            record["aud1_valid"] = bool(ok)
            if ok and chunk is not None:
                record["aud1"] = {"status": chunk["status"], "len": chunk["len"]}
                parsed = chunk
            else:
                record["ok"] = False
                record["error"] = "invalid_aud1:" + "; ".join(errs)
        else:
            record["aud1_valid"] = False
        return parsed, record

    def voice_status(
        self, state: int, *, strip: tuple[int, int, bytes] | None = None,
        label: str = "voice_status",
    ) -> tuple[int | None, dict[str, Any]]:
        try:
            payload = pack_voice_status(state, strip=strip)
        except ValueError as exc:
            record = {
                "seq": len(self.calls) + 1, "label": label, "service": RPC_SERVICE_ID,
                "method": RPC_METHOD_VOICE_STATUS, "ok": False, "transport_ok": False,
                "error": f"pack_error:{exc}", "payload_hex": None,
                "response_hex": None, "response_bytes": 0,
            }
            self.calls.append(record)
            return None, record
        record = self.raw(RPC_METHOD_VOICE_STATUS, payload, label=label)
        status: int | None = None
        if record.get("ok"):
            data = parse_rpc_bytes(record)
            status, err = q9.parse_status(data)
            record["status_byte"] = status
            record["accepted"] = status == STATUS_ACCEPTED
            if err is not None:
                record["ok"] = False
                record["error"] = "status:" + err
        return status, record


# ---------------------------------------------------------------------------
# Check / warning helpers
# ---------------------------------------------------------------------------
def add_warning(result: dict[str, Any], message: str, logger: Any) -> None:
    warnings = result.setdefault("warnings", [])
    if message not in warnings:
        warnings.append(message)
        if logger is not None:
            logger.warn(message)


def add_optional_check(
    name: str, ok: bool, detail: Any, checks: dict[str, Any], logger: Any,
    warnings: list[str], *, required: bool,
) -> bool:
    checks[name] = {"ok": bool(ok), "optional": True, "required": bool(required), "detail": detail}
    if ok:
        if logger is not None:
            logger.info(f"CHECK PASS (optional) {name}")
    else:
        msg = f"optional_check_failed:{name}"
        if msg not in warnings:
            warnings.append(msg)
        if required:
            if logger is not None:
                logger.fail(f"CHECK FAIL (required optional) {name}: {detail}")
        else:
            if logger is not None:
                logger.warn(f"CHECK WARN (optional) {name}: {detail}")
    return bool(ok)


def failed_check_names(checks: Mapping[str, Any], *, require_optional: bool = False) -> list[str]:
    failed: list[str] = []
    for name, item in checks.items():
        if not isinstance(item, Mapping) or item.get("ok"):
            continue
        if item.get("optional") and not require_optional and not item.get("required"):
            continue
        failed.append(name)
    return failed


def final_status(
    status: str, failures: list[Any], failed_checks: list[str],
    live: Mapping[str, Any] | None,
) -> str:
    """Explicit non-PASS semantics:
    - skipped-busy / expected-unsupported are preserved (gate/preflight).
    - live blocked + no failed checks -> blocked.
    - any failed check or failure -> failed (never fake completed).
    - clean -> completed.
    """
    if status in ("skipped-busy", "expected-unsupported"):
        return status
    if isinstance(live, Mapping) and live.get("blocked") is True:
        if failed_checks:
            return "failed"
        return "blocked"
    if failures or failed_checks:
        return "failed"
    if status in ("not-started", "incomplete"):
        return "completed"
    return status


def _lens_frame_ok(
    frame: Mapping[str, Any], *, lens_index: int, dot_count: int = 3,
    require_topbar: str = "demo",
) -> tuple[bool, dict[str, Any]]:
    name = LENS_NAMES[lens_index]
    ring_ok = q8.ring_matches(frame, DEMO_LEFT_PCT[name])
    dots_ok = accent_consistent(frame, dot_count, lens_index)
    common = (
        int(frame.get("chevron_px") or 0) < 5
        and frame.get("topbar_mode") == require_topbar
        and bool(frame.get("safety_within"))
    )
    detail = {
        "frame": frame_brief_v10(frame),
        "expected_lens": lens_index,
        "expected_name": name,
        "expected_ring_probe": DEMO_RING_PROBE[name],
        "ring_ok": ring_ok,
        "dots_cap_consistent": dots_ok,
    }
    return bool(common and ring_ok and dots_ok), detail


def accent_consistent(frame: Mapping[str, Any], dot_count: int, active_index: int) -> bool:
    """Lens dots + active accent class + cap dominant accent must agree."""
    dom, dom_n = q9.dominant_accent(frame.get("cap_accent") or {})
    dots = frame.get("lens_dots") or {}
    if dots.get("count") != dot_count or dots.get("active_index") != active_index:
        return False
    if dom is None or dom_n < 60:
        return False
    return dots.get("active_class") == dom and q9.accent_cap_ok(frame, dom)


def _detail_back_ok(frame: Mapping[str, Any]) -> bool:
    """DETAIL topbar back affordance: v0.9 chevron strip (x=32..38,y=44..62)
    or prototype 28px back button around x=48..76,y=40..64."""
    if int(frame.get("chevron_px") or 0) >= 5:
        return True
    return bool((frame.get("detail_back_probe") or {}).get("ok"))


def _pulse_tab_ok(frame: Mapping[str, Any]) -> tuple[bool, dict[str, Any]]:
    tabs = frame.get("pulse_tabs") or {}
    tab_sel = int(tabs.get("selected", -1))
    accent_sel = int(frame.get("selected_tab_accent", -1))
    legacy = int(q8.selected_tab(frame))
    if tab_sel != -1:
        ok = tab_sel == 0
    else:
        ok = accent_sel == 0 or legacy == 0
    detail = {
        "pulse_tab_fill_selected": tab_sel,
        "pulse_tab_method": tabs.get("method"),
        "selected_tab_accent": accent_sel,
        "selected_tab_green_legacy": legacy,
        "tab_geometries": tabs.get("geometries"),
    }
    return bool(ok), detail


# ---------------------------------------------------------------------------
# Device phases
# ---------------------------------------------------------------------------
def phase_initial(
    probe: ProbeV10, out: Path, result: dict[str, Any], checks: dict[str, Any], logger: Any,
) -> dict[str, Any]:
    q9.normalize_main(probe, logger)
    frame = probe.shot("main_demo_v10_initial.png", result)
    common = (
        int(frame.get("chevron_px") or 0) < 5
        and frame.get("topbar_mode") == "demo"
        and bool(frame.get("safety_within"))
        and q8.ring_matches(frame, DEMO_LEFT_PCT["5H"])
        and 4 <= int(frame.get("week_segments") or 0) <= 6
        and int(frame.get("provider_bw") or 0) >= 115
    )
    q8.check(
        "initial_main_demo_lens0_5h_65_7", common,
        {"frame": frame_brief_v10(frame), "expected_ring_probe": DEMO_RING_PROBE["5H"]},
        checks, logger,
    )
    dots_cap_ok = accent_consistent(frame, 3, 0)
    q8.check(
        "initial_main_demo_lens_dots_3_active0", dots_cap_ok,
        {
            "frame": frame_brief_v10(frame),
            "lens_dots": frame.get("lens_dots"),
            "cap_accent": frame.get("cap_accent"),
        },
        checks, logger,
    )
    ai_ink = int((frame.get("ai_pill_ink") or {}).get("ink") or 0)
    q8.check(
        "initial_main_ai_capsule_ink", ai_ink >= 8,
        {
            "ai_pill_ink": frame.get("ai_pill_ink"),
            "hit_rect_half_open": list(AI_PILL_HIT_RECT),
            "tap_point": list(TAP_AI),
        },
        checks, logger,
    )
    if (frame.get("lens_dots") or {}).get("active_class") != "signal":
        add_warning(
            result,
            f"initial_accent_is_{(frame.get('lens_dots') or {}).get('active_class')}_not_default_signal",
            logger,
        )
    return frame


def _agents_row_select_probe(
    probe: ProbeV10, rpc: RpcClientV10, result: dict[str, Any],
    checks: dict[str, Any], logger: Any, *, count: int, phase: str,
    agent_state: dict[str, Any], restore: bool = True,
) -> dict[str, Any]:
    target = 1
    probe.tap(*AGENTS_ROW_CENTERS[target], f"AGENTS tap row {target} center (select session) [{phase}]")
    peek = probe.peek()
    ap = peek.get("agents_probe") or {}
    fields, rec = rpc.agent_poll(f"{phase}_agent_poll_after_row_tap")
    after_sel = fields.get("selected_index") if fields else None
    after_count = fields.get("count") if fields else None
    ok = fields is not None and after_sel == target and after_count == count
    detail = {
        "phase": phase, "target_row": target,
        "tap": list(AGENTS_ROW_CENTERS[target]),
        "selected_after": after_sel, "count_after": after_count,
        "pixel_selected_guess": ap.get("selected_row_guess"),
        "rpc": brief_rpc(rec),
    }
    q8.check("agents_row_tap_selects_session", ok, detail, checks, logger)
    agent_state["selection_checked"] = True
    agent_state["selection_detail"] = detail
    result.setdefault("agents", {}).setdefault(phase, {})["selection"] = detail
    if restore:
        probe.tap(*AGENTS_ROW_CENTERS[0], f"AGENTS tap row 0 center (restore selection) [{phase}]")
    return detail


def phase_agents_demo(
    probe: ProbeV10, rpc: RpcClientV10, out: Path, result: dict[str, Any],
    checks: dict[str, Any], logger: Any, agent_state: dict[str, Any],
) -> None:
    # ---- RPC AGENT_POLL (0x2001/6) --------------------------------------
    fields, rec = rpc.agent_poll("rpc_agent_poll_initial")
    cons = agp1_consistency_errors(fields) if fields is not None else ["no_fields"]
    poll_ok = (
        fields is not None and rec.get("ok") is True and rec.get("agp1_valid") is True
        and rec.get("response_bytes") == AGP1_LEN and not cons
    )
    q8.check(
        "rpc_agent_poll_agp1", poll_ok,
        {
            "fields": fields, "consistency_errors": cons, "rpc": brief_rpc(rec),
            "response_hex": rec.get("response_hex"),
        },
        checks, logger,
    )
    result.setdefault("agent_poll", {})["initial"] = {
        "fields": fields, "rpc": brief_rpc(rec), "consistency_errors": cons,
    }
    count = int(fields["count"]) if fields is not None else None
    logger.info(
        f"AGENT_POLL initial: count={count} selected={fields.get('selected_index') if fields else None} "
        f"action_seq={fields.get('action_seq') if fields else None} "
        f"voice_flags={fields.get('voice_flags') if fields else None} "
        f"voice_len={fields.get('voice_len') if fields else None}"
    )

    # ---- Tap AI capsule -> AGENTS (DEMO) --------------------------------
    probe.tap(*TAP_AI, "MAIN tap AI capsule (50,448) -> AGENTS")
    frame = probe.shot("agents_v10.png", result)
    ap = frame.get("agents_probe") or {}
    open_ok = (
        int(frame.get("chevron_px") or 0) >= 5
        and bool(frame.get("safety_within"))
        and frame.get("topbar_mode") == "demo"
        and ap.get("state") in ("rows", "empty")
    )
    q8.check(
        "agents_demo_screen_open", open_ok,
        {"frame": frame_brief_v10(frame), "agents_probe": ap, "agp1_count": count},
        checks, logger,
    )
    content_ok, content_detail = agents_content_ok(ap, count)
    q8.check("agents_demo_content_matches_poll", content_ok, content_detail, checks, logger)
    result.setdefault("agents", {})["demo"] = {
        "count": count, "state": ap.get("state"), "probe": ap,
        "content_ok": content_ok, "detail": content_detail,
    }

    if count is not None and count >= 2:
        _agents_row_select_probe(
            probe, rpc, result, checks, logger, count=count, phase="demo",
            agent_state=agent_state,
        )
    elif count == 1:
        add_warning(result, "agents_row_select_skipped: only 1 pushed session; tap-selection not provable", logger)
    else:
        add_warning(result, "agents_row_select_skipped: no sessions pushed in DEMO (empty state)", logger)

    probe.tap(*TAP_BACK, "AGENTS tap back chevron (40,53) -> MAIN")
    frame_main = probe.shot("main_demo_after_agents.png", result)
    ok, det = _lens_frame_ok(frame_main, lens_index=0)
    q8.check("agents_demo_back_to_main", ok, det, checks, logger)


def phase_swipes(
    probe: ProbeV10, result: dict[str, Any], checks: dict[str, Any], logger: Any,
) -> dict[str, Any]:
    summary: dict[str, Any] = {"right": [], "left": []}
    right_expected = expected_lens_sequence(+1, start=0, steps=3)
    for step, lens_index in enumerate(right_expected, start=1):
        name = LENS_NAMES[lens_index]
        probe.swipe_next_lens(f"MAIN finger-right (100->380) #{step}: next lens -> {name}")
        frame = probe.shot(f"main_swipe_right_{step}_{name.lower()}.png", result)
        ok, det = _lens_frame_ok(frame, lens_index=lens_index)
        q8.check(f"swipe_right_{step}_lens{lens_index}_{name.lower()}", ok, det, checks, logger)
        summary["right"].append({
            "step": step, "expected_lens": lens_index, "name": name,
            "ring_sweep_pct": frame.get("ring_sweep_pct"),
            "lens_dots": {
                "count": (frame.get("lens_dots") or {}).get("count"),
                "active_index": (frame.get("lens_dots") or {}).get("active_index"),
                "active_class": (frame.get("lens_dots") or {}).get("active_class"),
            },
            "file": frame.get("file"),
        })
    left_expected = expected_lens_sequence(-1, start=0, steps=3)
    for step, lens_index in enumerate(left_expected, start=1):
        name = LENS_NAMES[lens_index]
        probe.swipe_prev_lens(f"MAIN finger-left (380->100) #{step}: previous lens -> {name}")
        frame = probe.shot(f"main_swipe_left_{step}_{name.lower()}.png", result)
        ok, det = _lens_frame_ok(frame, lens_index=lens_index)
        q8.check(f"swipe_left_{step}_lens{lens_index}_{name.lower()}", ok, det, checks, logger)
        summary["left"].append({
            "step": step, "expected_lens": lens_index, "name": name,
            "ring_sweep_pct": frame.get("ring_sweep_pct"),
            "lens_dots": {
                "count": (frame.get("lens_dots") or {}).get("count"),
                "active_index": (frame.get("lens_dots") or {}).get("active_index"),
                "active_class": (frame.get("lens_dots") or {}).get("active_class"),
            },
            "file": frame.get("file"),
        })
    result["swipes"] = summary
    return summary


def phase_pulse(
    probe: ProbeV10, out: Path, result: dict[str, Any], checks: dict[str, Any], logger: Any,
) -> None:
    # 1) MAIN -> DETAIL PULSE via tap dial center
    probe.tap(*TAP_DIAL, "MAIN tap dial (240,240) -> DETAIL PULSE")
    f_pulse = probe.shot("detail_pulse_v10.png", result)
    tab_ok, tab_detail = _pulse_tab_ok(f_pulse)
    open_ok = (
        _detail_back_ok(f_pulse)
        and bool(f_pulse.get("safety_within"))
        and f_pulse.get("topbar_mode") == "demo"
        and tab_ok
    )
    q8.check(
        "detail_pulse_v10_open_tab0", open_ok,
        {
            "frame": frame_brief_v10(f_pulse),
            "tab": tab_detail,
            "chrome": {
                "chevron_px": f_pulse.get("chevron_px"),
                "detail_back_probe": f_pulse.get("detail_back_probe"),
                "safety_within": f_pulse.get("safety_within"),
                "topbar_mode": f_pulse.get("topbar_mode"),
            },
        },
        checks, logger,
    )
    pp = f_pulse.get("pulse_probe") or {}
    region_ok = pp.get("region_ok") or {}
    cards_ok = bool(region_ok.get("card_5h")) and bool(region_ok.get("card_wk"))
    q8.check(
        "detail_pulse_v10_cards_ink", cards_ok,
        {
            "card_5h": (pp.get("regions") or {}).get("card_5h"),
            "card_wk": (pp.get("regions") or {}).get("card_wk"),
            "min_ink": {k: PULSE_REGION_MIN_INK[k] for k in ("card_5h", "card_wk")},
            "tap_5h": list(PULSE_CARD_5H), "tap_wk": list(PULSE_CARD_WK),
        },
        checks, logger,
    )
    lower_ok = all(region_ok.get(k) for k in ("burn_eta", "source_obs", "back_pill"))
    q8.check(
        "detail_pulse_v10_burn_src_backpill_ink", bool(lower_ok),
        {
            "regions": {k: (pp.get("regions") or {}).get(k) for k in ("burn_eta", "source_obs", "back_pill")},
            "min_ink": {k: PULSE_REGION_MIN_INK[k] for k in ("burn_eta", "source_obs", "back_pill")},
            "back_pill_hit_half_open": list(PULSE_BACK_HIT),
            "back_pill_tap": list(PULSE_BACK_PILL),
        },
        checks, logger,
    )
    result["pulse"] = {
        "demo": {
            "frame": frame_brief_v10(f_pulse), "tab": tab_detail,
            "pulse_probe": pp, "pulse_tabs": f_pulse.get("pulse_tabs"),
        }
    }

    # 2) Tap 5H big card center (240,164) -> MAIN lens 0
    probe.tap(*PULSE_CARD_5H, "DETAIL PULSE tap 5H card center (240,164) -> MAIN lens 0")
    f_5h = probe.shot("main_after_pulse_5h.png", result)
    ok, det = _lens_frame_ok(f_5h, lens_index=0)
    q8.check("detail_pulse_tap_5h_returns_main_lens0", ok, det, checks, logger)

    # 3) Re-enter PULSE (peek verify tab0), tap WK big card (240,272) -> MAIN lens 1
    probe.tap(*TAP_DIAL, "MAIN tap dial (240,240) -> DETAIL PULSE (for WK card tap)")
    pk = probe.peek()
    reenter_ok = (
        _detail_back_ok(pk)
        and bool(pk.get("safety_within"))
        and _pulse_tab_ok(pk)[0]
    )
    if not reenter_ok:
        add_warning(result, "detail_pulse_reenter_not_confirmed_tab0_before_wk_tap", logger)
    probe.tap(*PULSE_CARD_WK, "DETAIL PULSE tap WK card center (240,272) -> MAIN lens 1")
    f_wk = probe.shot("main_after_pulse_wk.png", result)
    ok, det = _lens_frame_ok(f_wk, lens_index=1)
    q8.check("detail_pulse_tap_wk_returns_main_lens1", ok, det, checks, logger)

    # 4) Re-enter PULSE, tap bottom-left back pill (70,444) -> MAIN (lens stays 1)
    probe.tap(*TAP_DIAL, "MAIN tap dial (240,240) -> DETAIL PULSE (for back pill tap)")
    pk2 = probe.peek()
    if not (_detail_back_ok(pk2) and _pulse_tab_ok(pk2)[0]):
        add_warning(result, "detail_pulse_reenter_not_confirmed_tab0_before_backpill_tap", logger)
    probe.tap(*PULSE_BACK_PILL, "DETAIL PULSE tap back pill (70,444) -> MAIN")
    f_back = probe.shot("main_after_pulse_backpill.png", result)
    ok, det = _lens_frame_ok(f_back, lens_index=1)
    q8.check("detail_pulse_back_pill_returns_main", ok, det, checks, logger)

    # 5) Restore lens 0 with finger-left (prev: lens 1 -> 0)
    probe.swipe_prev_lens("MAIN finger-left (380->100): lens 1 -> 0 after back pill")
    f_rst = probe.shot("main_pulse_restored_lens0.png", result)
    ok, det = _lens_frame_ok(f_rst, lens_index=0)
    q8.check("swipe_left_after_backpill_lens1_to_lens0", ok, det, checks, logger)


def _voice_fail(
    vc: dict[str, Any], result: dict[str, Any], checks: dict[str, Any], logger: Any,
    *, ok: bool, state: str, reason: str | None, warnings: Sequence[str],
    required: bool, wait_s: float,
) -> dict[str, Any]:
    vc["ok"] = bool(ok)
    vc["state"] = state
    vc["reason"] = reason
    for message in warnings:
        if message not in vc["warnings"]:
            vc["warnings"].append(message)
    for message in vc["warnings"]:
        add_warning(result, f"voice_capture: {message}", logger)
    keys = (
        "bytes", "nonzero_bytes", "nonzero_ratio", "peak", "peak_byte", "rms",
        "chunks", "reported_len", "voice_len", "voice_seq", "voice_flags",
        "clip_ready", "status_clear_sent", "clip_cleared_after_status",
        "status_idle_sent", "wait_seconds",
    )
    detail = {"state": state, "reason": reason, **{k: vc.get(k) for k in keys}}
    add_optional_check("voice_capture_probe", ok, detail, checks, logger, result["warnings"], required=required)
    return vc


def phase_voice(
    args: argparse.Namespace, rpc: RpcClientV10, result: dict[str, Any],
    checks: dict[str, Any], logger: Any,
) -> dict[str, Any]:
    """VOICE_CMD start/stop -> AGENT_POLL -> VOICE_CHUNK PCM -> VOICE_STATUS
    state=1 clear -> confirm -> state=0 idle -> cancel probe."""
    vc: dict[str, Any] = result.setdefault("voice_capture", {})
    vc.clear()
    required = bool(getattr(args, "require_voice", False))
    wait_s = max(0.0, float(getattr(args, "voice_wait", 1.5)))
    vc.update({
        "attempted": True, "ok": False, "state": "not_run", "reason": None,
        "required": required, "wait_seconds": wait_s,
        "bytes": 0, "nonzero_bytes": 0, "nonzero_ratio": 0.0,
        "peak": 0, "peak_byte": 0, "rms": 0.0, "sample_alignment_ok": False,
        "chunks": 0, "chunk_lengths": [], "reported_len": 0, "voice_len": 0,
        "voice_seq": None, "voice_flags": None, "clip_ready": False,
        "recording_after_stop": None,
        "status_clear_sent": False, "status_clear_status": None,
        "clip_cleared_after_status": None, "status_idle_sent": False,
        "cancel_probe": None, "errors": [], "warnings": [], "polls": [],
    })

    def warn_list() -> list[str]:
        return list(vc["warnings"])

    def add_local_warning(message: str) -> None:
        if message not in vc["warnings"]:
            vc["warnings"].append(message)

    # Pre-poll: clear stale recording/clip only if present (best effort).
    pre, pre_rec = rpc.agent_poll("voice_pre_poll")
    vc["voice_flags_before"] = pre.get("voice_flags") if pre else None
    vc["poll_before"] = brief_rpc(pre_rec)
    if pre is not None and (int(pre.get("voice_flags") or 0) & VOICE_FLAG_CLIP_READY):
        add_local_warning("stale_clip_present_before_voice_probe_cleared")
        rpc.voice_status(VOICE_STATE_TRANSCRIBING, label="voice_stale_clear_state1")
        rpc.voice_status(VOICE_STATE_IDLE, label="voice_stale_clear_state0")
    if pre is not None and (int(pre.get("voice_flags") or 0) & VOICE_FLAG_RECORDING):
        add_local_warning("stale_recording_present_before_voice_probe_cancelled")
        rpc.voice_cmd(VOICE_CMD_CANCEL, "voice_stale_cancel")

    # 1) start record
    st_start, rec_start = rpc.voice_cmd(VOICE_CMD_START, "voice_cmd_start_record")
    vc["start_rpc"] = brief_rpc(rec_start)
    if st_start != STATUS_ACCEPTED:
        state = "rejected_start" if st_start == STATUS_REJECTED else "transport_error"
        reason = (f"VOICE_CMD 0100 returned status {st_start}" if st_start is not None
                  else f"VOICE_CMD start failed: {rec_start.get('error')}")
        add_local_warning(f"start_not_accepted:{state}")
        return _voice_fail(
            vc, result, checks, logger, ok=False, state=state, reason=reason,
            warnings=warn_list(), required=required, wait_s=wait_s,
        )

    # 2) wait ~1.5s (record)
    if wait_s > 0:
        time.sleep(wait_s)

    # 3) stop record
    st_stop, rec_stop = rpc.voice_cmd(VOICE_CMD_STOP, "voice_cmd_stop_record")
    vc["stop_rpc"] = brief_rpc(rec_stop)
    if st_stop != STATUS_ACCEPTED:
        st_c, rec_c = rpc.voice_cmd(VOICE_CMD_CANCEL, "voice_cmd_cancel_after_stop_fail")
        vc["cancel_after_stop_fail"] = {"status": st_c, "accepted": st_c == STATUS_ACCEPTED, "rpc": brief_rpc(rec_c)}
        state = "rejected_stop" if st_stop == STATUS_REJECTED else "transport_error"
        reason = (f"VOICE_CMD 0200 returned status {st_stop}" if st_stop is not None
                  else f"VOICE_CMD stop failed: {rec_stop.get('error')}")
        add_local_warning(f"stop_not_accepted:{state}")
        if st_c != STATUS_ACCEPTED:
            add_local_warning("cancel_after_stop_fail_not_accepted")
        return _voice_fail(
            vc, result, checks, logger, ok=False, state=state, reason=reason,
            warnings=warn_list(), required=required, wait_s=wait_s,
        )

    # 4) poll AGENT_POLL for clip_ready + voice_len (short bounded retries)
    fields: dict[str, Any] | None = None
    for attempt in range(3):
        label = "voice_poll_after_stop" if attempt == 0 else f"voice_poll_after_stop_retry{attempt + 1}"
        poll_fields, poll_rec = rpc.agent_poll(label)
        vc["polls"].append(brief_rpc(poll_rec))
        if poll_fields is not None:
            fields = poll_fields
        if (
            poll_fields is not None
            and (int(poll_fields.get("voice_flags") or 0) & VOICE_FLAG_CLIP_READY)
            and int(poll_fields.get("voice_len") or 0) > 0
        ):
            break
        if attempt < 2:
            time.sleep(0.25)
    if fields is not None:
        flags = int(fields.get("voice_flags") or 0)
        vc["voice_flags"] = flags
        vc["recording_after_stop"] = bool(flags & VOICE_FLAG_RECORDING)
        vc["clip_ready"] = bool(flags & VOICE_FLAG_CLIP_READY)
        vc["reported_len"] = int(fields.get("voice_len") or 0)
        vc["voice_len"] = vc["reported_len"]
        vc["voice_seq"] = int(fields.get("voice_seq") or 0)
        vc["voice_fields_after_stop"] = fields

    # 5) download AUD1 chunks (offset u32 LE) while clip is ready
    pcm = bytearray()
    chunk_errors: list[str] = []
    if fields is not None and vc["clip_ready"] and vc["reported_len"] > 0:
        reported = int(vc["reported_len"])
        if reported > VOICE_MAX_BYTES:
            chunk_errors.append(f"reported_len_{reported}_exceeds_{VOICE_MAX_BYTES}")
        else:
            offset = 0
            while offset < reported and len(vc["chunk_lengths"]) < VOICE_CHUNK_LOOP_CAP:
                chunk, rec = rpc.voice_chunk(offset, f"voice_chunk_{len(vc['chunk_lengths']):02d}_off{offset}")
                if chunk is None:
                    chunk_errors.append(f"chunk_rpc_failed_at_offset_{offset}:{rec.get('error')}")
                    break
                if int(chunk["status"]) != AUD1_STATUS_OK:
                    chunk_errors.append(f"chunk_status_{chunk['status']}_at_offset_{offset}")
                    break
                data = bytes(chunk["pcm"])
                if not data:
                    chunk_errors.append(f"empty_chunk_at_offset_{offset}_before_len_{reported}")
                    break
                vc["chunk_lengths"].append({"offset": offset, "len": len(data)})
                pcm.extend(data)
                offset += len(data)
                if offset > reported:
                    break
            if offset < reported and not chunk_errors:
                chunk_errors.append(f"chunks_stopped_at_{offset}_of_{reported}")
            vc["download_errors"] = chunk_errors

    # 6) VOICE_STATUS state=1 (AVS1) clears clip; poll confirm; state=0 hides overlay
    st_clr, rec_clr = rpc.voice_status(VOICE_STATE_TRANSCRIBING, label="voice_status_state1_clear_clip")
    vc["status_clear_sent"] = bool(st_clr == STATUS_ACCEPTED)
    vc["status_clear_status"] = st_clr
    vc["status_clear_rpc"] = brief_rpc(rec_clr)
    cleared: bool | None = None
    flags_after_clear: int | None = None
    if vc["status_clear_sent"]:
        for attempt in range(2):
            label = "voice_poll_after_clear" if attempt == 0 else "voice_poll_after_clear_retry2"
            f2, rec2 = rpc.agent_poll(label)
            vc["polls"].append(brief_rpc(rec2))
            if f2 is not None:
                flags_after_clear = int(f2.get("voice_flags") or 0)
                cleared = (not (flags_after_clear & VOICE_FLAG_CLIP_READY)) and int(f2.get("voice_len") or 0) == 0
                if cleared:
                    break
            if attempt == 0:
                time.sleep(0.15)
    vc["flags_after_clear"] = flags_after_clear
    vc["clip_cleared_after_status"] = cleared
    st_idle, rec_idle = rpc.voice_status(VOICE_STATE_IDLE, label="voice_status_state0_idle")
    vc["status_idle_sent"] = bool(st_idle == STATUS_ACCEPTED)
    vc["status_idle_status"] = st_idle
    vc["status_idle_rpc"] = brief_rpc(rec_idle)

    # 7) evaluate capture
    stats = pcm_stats(bytes(pcm))
    vc.update(stats)
    vc["bytes"] = stats["bytes"]
    vc["chunks"] = len(vc["chunk_lengths"])
    state = "ok"
    reason: str | None = None
    if fields is None:
        state, reason = "transport_error", "AGENT_POLL failed after stop"
    elif not vc["clip_ready"]:
        state, reason = "no_clip", "AGP1 clip_ready bit not set after stop"
    elif int(vc["reported_len"]) <= 0:
        state, reason = "no_clip", "AGP1 voice_len == 0 after stop"
    elif int(vc["reported_len"]) > VOICE_MAX_BYTES:
        state, reason = "chunk_error", f"reported voice_len {vc['reported_len']} > {VOICE_MAX_BYTES}"
    elif chunk_errors:
        state, reason = "chunk_error", "; ".join(chunk_errors)[:240]
    elif stats["bytes"] != int(vc["reported_len"]):
        state, reason = "length_mismatch", f"downloaded {stats['bytes']} != reported {vc['reported_len']}"
    elif not stats["sample_alignment_ok"]:
        state, reason = "invalid_pcm", f"odd PCM length {stats['bytes']} (expected S16LE)"
    elif stats["bytes"] <= VOICE_MIN_BYTES:
        state, reason = "too_short", f"PCM bytes {stats['bytes']} <= {VOICE_MIN_BYTES}"
    elif stats["nonzero_bytes"] == 0 or stats["peak"] == 0:
        state, reason = "all_zero", "PCM is all zero / silent (mic muted, hardware or sample-rate init failure)"
    warnings_final: list[str] = []
    if vc.get("recording_after_stop"):
        warnings_final.append("recording_flag_still_set_after_stop")
    if fields is None:
        warnings_final.append("voice_poll_transport_failed")
    if not vc["status_clear_sent"]:
        warnings_final.append("voice_status_state1_clear_not_accepted")
    if cleared is False:
        warnings_final.append("clip_not_cleared_after_state1")
    elif cleared is None:
        warnings_final.append("clip_clear_not_confirmed_poll_failed")
    if not vc["status_idle_sent"]:
        warnings_final.append("voice_status_state0_not_accepted")
    ok = state == "ok" and vc["status_clear_sent"] and cleared is not False
    if state == "ok" and not ok:
        state = "clip_clear_failed"
        reason = "capture ok but clip clear (state=1) was rejected or clip remained"
    if state != "ok" and state != "clip_clear_failed":
        warnings_final.append(f"capture_state={state}")

    # 8) cancel probe: start -> short wait -> cancel -> poll confirms no clip/recording
    cancel: dict[str, Any] | None = None
    if st_stop == STATUS_ACCEPTED:
        st_cs, rec_cs = rpc.voice_cmd(VOICE_CMD_START, "voice_cancel_probe_start")
        if st_cs == STATUS_ACCEPTED:
            short_wait = min(0.5, max(0.05, wait_s / 3.0))
            time.sleep(short_wait)
            st_cc, rec_cc = rpc.voice_cmd(VOICE_CMD_CANCEL, "voice_cancel_probe_cancel")
            f3, rec3 = rpc.agent_poll("voice_cancel_probe_poll")
            flags3 = int(f3.get("voice_flags") or 0) if f3 is not None else None
            clip_after = bool(flags3 & VOICE_FLAG_CLIP_READY) if flags3 is not None else None
            rec_after = bool(flags3 & VOICE_FLAG_RECORDING) if flags3 is not None else None
            cancel_ok = (
                st_cc == STATUS_ACCEPTED and f3 is not None
                and clip_after is False and rec_after is False
            )
            cancel = {
                "start_status": st_cs, "cancel_status": st_cc,
                "flags_after": flags3, "clip_ready_after": clip_after,
                "recording_after": rec_after, "ok": bool(cancel_ok),
                "rpc": {"start": brief_rpc(rec_cs), "cancel": brief_rpc(rec_cc), "poll": brief_rpc(rec3)},
            }
            if not cancel_ok and rec_after:
                st_c2, _ = rpc.voice_cmd(VOICE_CMD_CANCEL, "voice_cancel_probe_cancel_retry")
                cancel["cancel_retry_status"] = st_c2
        else:
            cancel = {
                "start_status": st_cs, "ok": False,
                "reason": "cancel_probe_start_rejected", "rpc": {"start": brief_rpc(rec_cs)},
            }
        vc["cancel_probe"] = cancel
        add_optional_check(
            "voice_cancel_probe", bool(cancel.get("ok")), cancel, checks, logger,
            result["warnings"], required=required,
        )

    return _voice_fail(
        vc, result, checks, logger, ok=ok, state=state, reason=reason,
        warnings=warnings_final, required=required, wait_s=wait_s,
    )


def _live_agents_visit(
    probe: ProbeV10, rpc: RpcClientV10, out: Path, result: dict[str, Any],
    checks: dict[str, Any], logger: Any, agent_state: dict[str, Any],
    *, service_out: Path, win: Mapping[str, Any], win_t1: Mapping[str, Any],
) -> None:
    """While LIVE: MAIN -> AI capsule -> AGENTS -> agents_live_v10.png ->
    AGENT_POLL content check -> optional row select -> back -> MAIN LIVE."""
    probe.tap(*TAP_AI, "LIVE MAIN tap AI capsule (50,448) -> AGENTS")
    frame = probe.shot("agents_live_v10.png", result)
    ap = frame.get("agents_probe") or {}
    open_ok = (
        int(frame.get("chevron_px") or 0) >= 5
        and bool(frame.get("safety_within"))
        and frame.get("topbar_mode") == "live"
        and ap.get("state") in ("rows", "empty")
    )
    q8.check(
        "live_agents_screen_open", open_ok,
        {"frame": frame_brief_v10(frame), "agents_probe": ap},
        checks, logger,
    )
    fields, rec = rpc.agent_poll("live_agent_poll_in_agents")
    count = int(fields["count"]) if fields is not None else None
    if fields is not None:
        cons = agp1_consistency_errors(fields)
        result.setdefault("agent_poll", {})["live"] = {
            "fields": fields, "rpc": brief_rpc(rec), "consistency_errors": cons,
        }
    else:
        result.setdefault("agent_poll", {})["live"] = {"fields": None, "rpc": brief_rpc(rec)}
    content_ok, content_detail = agents_content_ok(ap, count)
    if count == 0:
        add_warning(
            result,
            "live_agents_empty_state: AGP1 count=0 (no OpenCode session pushed or OpenCode has no sessions); "
            "AGENTS screen rendered empty state; real-session parity not claimed",
            logger,
        )
    if fields is None:
        add_warning(result, "live_agent_poll_failed: AGP1 poll in LIVE failed; pixel fallback used", logger)
    q8.check("live_agents_content_matches_poll", content_ok, content_detail, checks, logger)
    result.setdefault("agents", {})["live"] = {
        "count": count, "state": ap.get("state"), "probe": ap,
        "content_ok": content_ok, "detail": content_detail,
    }
    if count is not None and count >= 2 and not agent_state.get("selection_checked"):
        _agents_row_select_probe(
            probe, rpc, result, checks, logger, count=count, phase="live",
            agent_state=agent_state,
        )
    elif count is not None and count == 1 and not agent_state.get("selection_checked"):
        add_warning(result, "agents_row_select_skipped: only 1 session pushed in LIVE", logger)

    probe.tap(*TAP_BACK, "AGENTS tap back chevron (40,53) -> LIVE MAIN")
    frame_main = probe.shot("main_live_after_agents.png", result)
    cands = q9.live_left_candidates(service_out, win, "hero_left", (win_t1,))
    dots_count = 3 if win.get("extra_left") is not None else 2
    lens_ok = (
        int(frame_main.get("chevron_px") or 0) < 5
        and bool(frame_main.get("safety_within"))
        and frame_main.get("topbar_mode") == "live"
        and q9.live_ring_matches(frame_main, cands)
        and accent_consistent(frame_main, dots_count, 0)
    )
    q8.check(
        "live_agents_back_to_main_live", bool(lens_ok),
        {"frame": frame_brief_v10(frame_main), "hero_left_candidates": cands, "dot_count": dots_count},
        checks, logger,
    )


def phase_live(
    args: argparse.Namespace, probe: ProbeV10, runner: Any, rpc: RpcClientV10,
    *, out: Path, logs_dir: Path, service_out: Path, state_file: Path,
    result: dict[str, Any], checks: dict[str, Any], logger: Any,
    meta_initial: Mapping[str, Any], agent_state: dict[str, Any],
) -> None:
    del logs_dir, state_file
    live: dict[str, Any] = result.setdefault("live", {})
    live.update({
        "source": "opencode", "sample": False, "real": False, "blocked": False,
        "errors": [], "agent_deck_env": getattr(args, "_agent_deck_env", None),
    })

    start_info = runner.start()
    live["service_start"] = start_info
    blocked, reason = q9.live_start_blocked(start_info, None, require_tick=False)
    if blocked:
        live["blocked"] = True
        live["errors"].append(reason or "push_service start failed")
        raise q3.DeviceFlowError(f"live blocked: {reason}")

    first_ev, wait_s = runner.wait_first_ok(timeout=args.service_timeout)
    live["first_tick_seconds"] = wait_s
    blocked, reason = q9.live_start_blocked(start_info, first_ev, require_tick=True)
    if blocked:
        live["blocked"] = True
        live["errors"].append(reason or "no successful push_service tick")
        live["partial_events"] = runner.events()[-3:]
        raise q3.DeviceFlowError(f"live blocked: {reason}")
    live["real"] = True

    snap_path = service_out / "snapshot_opencode.json"
    snap = q9.read_snapshot_retry(snap_path, timeout=5.0)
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
        "live_snapshot_provenance", not prov_errors,
        {"snapshot": str(snap_copy), "errors": prov_errors}, checks, logger,
    )
    if win.get("hero_left") is None or win.get("week_left") is None:
        raise q3.DeviceFlowError(f"snapshot windows incomplete: {win}")
    has_extra = win.get("extra_left") is not None
    dot_count = 3 if has_extra else 2
    logger.info(f"real snapshot: state={snap.get('state')} windows={win} has_extra={has_extra}")

    t0_wall = time.monotonic()
    f_live0 = probe.shot("live_main_v10.png", result)
    cands = q9.live_left_candidates(service_out, win, "hero_left")
    q8.check(
        "live_main_v10_open_code_5h",
        f_live0.get("topbar_mode") == "live"
        and int(f_live0.get("chevron_px") or 0) < 5
        and bool(f_live0.get("safety_within"))
        and 130 <= int(f_live0.get("provider_bw") or 0) <= 150
        and q9.live_ring_matches(f_live0, cands)
        and accent_consistent(f_live0, dot_count, 0),
        {"frame": frame_brief_v10(f_live0), "hero_left_candidates": cands, "dot_count": dot_count},
        checks, logger,
    )

    # LIVE lens cycling with finger-right (v1.0: dx>0 -> next lens)
    probe.swipe_next_lens("LIVE MAIN finger-right (100->380): lens 5H -> WK")
    f_wk = probe.shot("live_main_wk_v10.png", result)
    cands_wk = q9.live_left_candidates(service_out, win, "week_left")
    q8.check(
        "live_lens_wk_v10_matches_weekly",
        f_wk.get("topbar_mode") == "live"
        and int(f_wk.get("chevron_px") or 0) < 5
        and bool(f_wk.get("safety_within"))
        and q9.live_ring_matches(f_wk, cands_wk)
        and accent_consistent(f_wk, dot_count, 1),
        {"frame": frame_brief_v10(f_wk), "week_left_candidates": cands_wk, "dot_count": dot_count},
        checks, logger,
    )
    if has_extra:
        probe.swipe_next_lens("LIVE MAIN finger-right (100->380): lens WK -> 30D")
        f_30d = probe.shot("live_main_30d_v10.png", result)
        cands_extra = q9.live_left_candidates(service_out, win, "extra_left")
        q8.check(
            "live_lens_30d_v10_matches_extra",
            f_30d.get("topbar_mode") == "live"
            and int(f_30d.get("chevron_px") or 0) < 5
            and bool(f_30d.get("safety_within"))
            and q9.live_ring_matches(f_30d, cands_extra)
            and accent_consistent(f_30d, dot_count, 2),
            {"frame": frame_brief_v10(f_30d), "extra_left_candidates": cands_extra, "dot_count": dot_count},
            checks, logger,
        )
        probe.swipe_next_lens("LIVE MAIN finger-right (100->380): lens 30D -> 5H")
    else:
        live["extra_unavailable"] = True
        probe.swipe_next_lens("LIVE MAIN finger-right (100->380): lens WK -> 5H (no extra window)")
    f_back = probe.shot("live_main_lens0_back_v10.png", result)
    cands_back = q9.live_left_candidates(service_out, win, "hero_left")
    q8.check(
        "live_lens_cycle_back_5h",
        f_back.get("topbar_mode") == "live"
        and int(f_back.get("chevron_px") or 0) < 5
        and bool(f_back.get("safety_within"))
        and q9.live_ring_matches(f_back, cands_back)
        and accent_consistent(f_back, dot_count, 0),
        {"frame": frame_brief_v10(f_back), "hero_left_candidates": cands_back, "dot_count": dot_count},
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
    snap_t1 = q9.read_snapshot_retry(snap_path, timeout=3.0) or snap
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
    f_live1 = probe.shot("live_main_t1_v10.png", result)
    cands_t1 = q9.live_left_candidates(service_out, win, "hero_left", (win_t1,))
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
        and q9.live_ring_matches(f_live1, cands_t1)
        and accent_consistent(f_live1, dot_count, 0),
        {"frame": frame_brief_v10(f_live1), "hero_left_candidates": cands_t1, "dot_count": dot_count},
        checks, logger,
    )

    # LIVE AGENTS screen (while push_service is alive and LIVE)
    if runner.poll() is not None:
        add_warning(result, "push_service_exited_before_live_agents_visit (max_ticks reached?)", logger)
    _live_agents_visit(
        probe, rpc, out, result, checks, logger, agent_state,
        service_out=service_out, win=win, win_t1=win_t1,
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
        and q8.ring_matches(f_after, DEMO_LEFT_PCT["5H"])
        and int(f_after.get("green_content") or 0) >= 80
        and accent_consistent(f_after, 3, 0),
        {"frame": frame_brief_v10(f_after)},
        checks, logger,
    )
    f_final = probe.shot("final_main_demo_v10.png", result)
    q8.check(
        "final_main_demo_v10",
        f_final.get("topbar_mode") == "demo"
        and int(f_final.get("chevron_px") or 0) < 5
        and bool(f_final.get("safety_within"))
        and q8.ring_matches(f_final, DEMO_LEFT_PCT["5H"])
        and 4 <= int(f_final.get("week_segments") or 0) <= 6
        and int(f_final.get("provider_bw") or 0) >= 115
        and accent_consistent(f_final, 3, 0)
        and int((f_final.get("ai_pill_ink") or {}).get("ink") or 0) >= 8,
        {"frame": frame_brief_v10(f_final)},
        checks, logger,
    )


# ---------------------------------------------------------------------------
# Device flow orchestration
# ---------------------------------------------------------------------------
def _execute_flow(
    args: argparse.Namespace, out: Path, logs_dir: Path, workspace: Path,
    rel_project: str, env: dict[str, str], python_exe: str,
    iris_python: Path, iris_script: Path, logger: Any, result: dict[str, Any],
    checks: dict[str, Any], gateway: Any, ctx: dict[str, Any], *,
    rpc_call: Callable[..., dict[str, Any]] | None = None,
    driver_factory: Callable[..., Any] | None = None,
    runner_factory: Callable[..., Any] | None = None,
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

    if driver_factory is not None:
        driver = driver_factory(
            iris_python=iris_python, iris_script=iris_script, mosaico_python=python_exe,
            workspace=workspace, rel_project=rel_project, env=env, url=url,
            device_id=selected_id, gesture_wait=0.15, logger=logger, out_dir=out,
            screenshot_method="ctl",
        )
    else:
        driver = q3.DeviceDriver(
            iris_python=iris_python, iris_script=iris_script, mosaico_python=python_exe,
            workspace=workspace, rel_project=rel_project, env=env, url=url,
            device_id=selected_id, gesture_wait=0.15, logger=logger, out_dir=out,
            screenshot_method="ctl",
        )
    meta = driver.fetch_device_metadata()
    result["device_info"] = meta
    ctx["meta_initial"] = meta
    v_ok = version_ok(meta.get("app_version"))
    q8.check(
        "version_gate_1_0", v_ok or bool(args.force),
        {"app_version": meta.get("app_version"), "min_version": "1.0",
         "boot_id": meta.get("boot_id"), "forced": bool(args.force)},
        checks, logger,
    )
    if not v_ok and not args.force:
        result["status"] = "expected-unsupported"
        result["reason"] = f"device app_version {meta.get('app_version')!r} < 1.0 (use --force to override)"
        logger.warn(result["reason"])
        return
    logger.info(
        f"device app={meta.get('app_version')} boot_id={meta.get('boot_id')} "
        f"crash={meta.get('crash_count')}"
    )

    probe = ProbeV10(driver, out, logger, gesture_wait=0.25)
    ctx["probe"] = probe
    rpc = RpcClientV10(
        python_exe=python_exe, workspace=workspace, rel_project=rel_project, env=env,
        device_id=selected_id, timeout=float(args.rpc_timeout),
        call=rpc_call if rpc_call is not None else q3.mosaico_json, logger=logger,
    )
    result["rpc_calls"] = rpc.calls
    agent_state: dict[str, Any] = {"selection_checked": False, "notes": []}

    phase_initial(probe, out, result, checks, logger)
    phase_agents_demo(probe, rpc, out, result, checks, logger, agent_state)
    phase_swipes(probe, result, checks, logger)
    phase_pulse(probe, out, result, checks, logger)
    phase_voice(args, rpc, result, checks, logger)

    service_out = out / "service_out"
    state_file = out / "service_state.json"
    if runner_factory is not None:
        runner = runner_factory(
            probe=probe, driver=driver, python_exe=python_exe, workspace=workspace,
            rel_project=rel_project, env=env, device_id=selected_id,
            out_dir=service_out, state_file=state_file,
            log_path=logs_dir / "push_service.log", interval=args.interval,
            max_ticks=args.max_ticks, logger=logger,
        )
    else:
        env_for_push = dict(env)
        args._agent_deck_env = env_for_push.get("TOKEN_DIAL_AGENT_DECK")
        runner = q8.PushRunner(
            python=python_exe, workspace=workspace, rel_project=rel_project, env=env_for_push,
            device_id=selected_id, out_dir=service_out, state_file=state_file,
            log_path=logs_dir / "push_service.log", interval=args.interval,
            max_ticks=args.max_ticks, logger=logger,
        )
        deck_raw = str(env_for_push.get("TOKEN_DIAL_AGENT_DECK") or "").strip().lower()
        if deck_raw in ("0", "false", "off", "no"):
            add_warning(
                result,
                f"TOKEN_DIAL_AGENT_DECK={deck_raw} in environment: push_service agent worker disabled",
                logger,
            )
    ctx["runner"] = runner
    phase_live(
        args, probe, runner, rpc, out=out, logs_dir=logs_dir, service_out=service_out,
        state_file=state_file, result=result, checks=checks, logger=logger,
        meta_initial=meta, agent_state=agent_state,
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
    args: argparse.Namespace, out: Path, workspace: Path, rel_project: str,
    env: dict[str, str], python_exe: str, iris_python: Path, iris_script: Path,
    logger: Any, *, rpc_call: Callable[..., dict[str, Any]] | None = None,
    gateway_factory: Callable[..., Any] | None = None,
    driver_factory: Callable[..., Any] | None = None,
    runner_factory: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    logs_dir = out / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {
        "tool": TOOL_NAME, "version": VERSION, "status": "not-started",
        "started_at": now_iso(), "out": str(out),
        "screenshots": [], "gestures": [], "checks": {}, "rpc_calls": [],
        "rpc": {}, "swipes": {}, "pulse": {}, "voice_capture": {},
        "agent_poll": {}, "agents": {}, "live": {},
        "failures": [], "warnings": [],
    }
    checks: dict[str, Any] = result["checks"]
    if gateway_factory is not None:
        gateway = gateway_factory(
            python_exe, workspace, rel_project, env, args.device_id, logs_dir, logger,
        )
    else:
        gateway = q3.GatewaySession(python_exe, workspace, rel_project, env, args.device_id, logs_dir, logger)
    ctx: dict[str, Any] = {
        "device_id": None, "release_owned": False, "probe": None,
        "runner": None, "meta_initial": {},
    }
    try:
        try:
            _execute_flow(
                args, out, logs_dir, workspace, rel_project, env, python_exe,
                iris_python, iris_script, logger, result, checks, gateway, ctx,
                rpc_call=rpc_call, driver_factory=driver_factory, runner_factory=runner_factory,
            )
        except q3.DeviceFlowError as exc:
            result["failures"].append({"step": "device", "detail": str(exc)})
            logger.fail(f"device flow error: {exc}")
        except Exception as exc:  # noqa: BLE001
            result["failures"].append({"step": "unexpected", "detail": f"{type(exc).__name__}: {exc}"})
            logger.fail(f"unexpected error: {type(exc).__name__}: {exc}")
    finally:
        bundle = q9.perform_cleanup(
            gateway, ctx.get("runner"), device_id=ctx.get("device_id"),
            release_owned=bool(ctx.get("release_owned")),
            wait_seconds=float(args.cleanup_wait), logger=logger,
        )
        shots = result.get("screenshots") or []
        bad_shots = [
            shot.get("file") for shot in shots
            if not (
                shot.get("width") == 480 and shot.get("height") == 480
                and bool(shot.get("safety_within"))
            )
        ]
        q8.check(
            "all_screenshots_480x480_safe_zone", not bad_shots,
            {"count": len(shots), "violations": bad_shots}, checks, logger,
        )
        result["cleanup"] = bundle["cleanup"]
        if ctx.get("runner") is not None:
            result.setdefault("live", {})["service_stop_final"] = bundle["runner_stop"]
        if bundle.get("runner_stop_error"):
            result["warnings"].append(f"runner_stop_error: {bundle['runner_stop_error']}")
        q8.check(
            "cleanup_clean_gateway_and_service", bool(bundle["ok"]),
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
        failed_checks = failed_check_names(checks)
        result["failed_checks"] = failed_checks
        result["status"] = final_status(
            str(result.get("status") or "not-started"),
            result.get("failures") or [], failed_checks, result.get("live"),
        )
        result["ok"] = (
            result["status"] == "completed"
            and not failed_checks
            and not (result.get("failures") or [])
        )
        q3._write_json(out / "device_matrix.json", result)
    return result


# ---------------------------------------------------------------------------
# Summary writer
# ---------------------------------------------------------------------------
def write_summary(out: Path, result: Mapping[str, Any]) -> None:
    checks = result.get("checks") or {}
    passed = sum(1 for item in checks.values() if item.get("ok"))
    warnings = result.get("warnings") or []
    lines = [
        "# Token Dial v1.0 QA（PULSE 原型 + AGENTS 屏 + 语音 RPC + 横滑修复 + LIVE）",
        "",
        f"- 时间：{result.get('started_at')} → {result.get('finished_at')}",
        f"- 状态：`{result.get('status')}`，ok=`{result.get('ok')}`，"
        f"checks={passed}/{len(checks)}（failed={len(result.get('failed_checks') or [])}，"
        f"warnings={len(warnings)}）",
        f"- 设备：`{result.get('device_id')}` "
        f"app={(result.get('device_info') or {}).get('app_version')} "
        f"boot={(result.get('device_info') or {}).get('boot_id')}",
        f"- 截图：{len(result.get('screenshots') or [])}，手势：{len(result.get('gestures') or [])}，"
        f"RPC：{len(result.get('rpc_calls') or [])}",
        "",
    ]
    if result.get("reason"):
        lines += [f"- 原因：{result.get('reason')}", ""]
    lines += ["## Checks", ""]
    for name, item in checks.items():
        if not isinstance(item, Mapping):
            continue
        if item.get("ok"):
            mark = "PASS"
        elif item.get("optional") and not item.get("required"):
            mark = "WARN"
        else:
            mark = "FAIL"
        detail = json.dumps(item.get("detail"), ensure_ascii=False)
        tag = " (optional)" if item.get("optional") else ""
        lines.append(f"- **{mark}** `{name}`{tag} — {detail[:460]}")
    lines += ["", "## Agent Poll (AGP1)", "", "```json",
              json.dumps(result.get("agent_poll") or {}, ensure_ascii=False, indent=2)[:4000],
              "```", ""]
    lines += ["## Swipe direction sequence", "", "```json",
              json.dumps(result.get("swipes") or {}, ensure_ascii=False, indent=2)[:4000],
              "```", ""]
    lines += ["## PULSE layout probe", "", "```json",
              json.dumps(result.get("pulse") or {}, ensure_ascii=False, indent=2)[:4000],
              "```", ""]
    lines += ["## Voice capture", "", "```json",
              json.dumps(result.get("voice_capture") or {}, ensure_ascii=False, indent=2)[:6000],
              "```", ""]
    lines += ["## Agents", "", "```json",
              json.dumps(result.get("agents") or {}, ensure_ascii=False, indent=2)[:5000],
              "```", ""]
    lines += ["## Live", "", "```json",
              json.dumps(result.get("live") or {}, ensure_ascii=False, indent=2)[:8000],
              "```", ""]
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
    lines += [
        "## Screenshots", "",
        "| file | topbar | ring% | prov bw | week seg | cap accent | lens dots | tab accent | chevron | safety | agents | pulse ok | sha256 |",
        "| --- | --- | ---: | ---: | ---: | --- | --- | ---: | ---: | --- | --- | --- | --- |",
    ]
    for shot in result.get("screenshots") or []:
        dots = shot.get("lens_dots") or {}
        cap = f"{shot.get('cap_accent_dominant')}:{shot.get('cap_accent_dominant_px')}"
        dot_txt = f"{dots.get('count')}/{dots.get('active_index')}/{dots.get('active_class')}"
        ap = shot.get("agents_probe") or {}
        pp = shot.get("pulse_probe") or {}
        agents_txt = f"{ap.get('state')}:{ap.get('rows_inked')}/stop={ap.get('stop_present')}"
        lines.append(
            f"| `{shot.get('file')}` | {shot.get('topbar_mode')} | {shot.get('ring_sweep_pct')} | "
            f"{shot.get('provider_bw')} | {shot.get('week_segments')} | {cap} | {dot_txt} | "
            f"{shot.get('selected_tab_accent')} | {shot.get('chevron_px')} | "
            f"{'ok' if shot.get('safety_within') else 'FAIL'} | {agents_txt} | "
            f"{pp.get('all_region_ok')} | `{str(shot.get('sha256'))[:12]}` |"
        )
    if warnings:
        lines += ["", "## Warnings", ""] + [f"- {item}" for item in warnings]
    if result.get("failures"):
        lines += ["", "## Failures", ""] + [f"- {item}" for item in result["failures"]]
    lines += ["", "## Cleanup", "", "```json",
              json.dumps(result.get("cleanup") or {}, ensure_ascii=False, indent=2)[:3000],
              "```", ""]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Synthetic frame builders (offline self-test + mock driver only)
# ---------------------------------------------------------------------------
def _fill_rect(buf: bytearray, x0: int, y0: int, x1: int, y1: int, color: Sequence[int]) -> None:
    x0c, x1c = max(0, int(x0)), min(480, int(x1))
    y0c, y1c = max(0, int(y0)), min(480, int(y1))
    if x1c <= x0c or y1c <= y0c:
        return
    row = bytes(color) * (x1c - x0c)
    for y in range(y0c, y1c):
        o = (y * 480 + x0c) * 3
        buf[o:o + len(row)] = row


def _draw_ring_arc(buf: bytearray, sweep_pct: float, color: Sequence[int]) -> None:
    start = 120.0
    for degree_offset in range(0, int(round(float(sweep_pct) * 3.0))):
        angle = math.radians(start + degree_offset)
        cx = int(round(239.5 + 150.0 * math.cos(angle)))
        cy = int(round(230.0 + 150.0 * math.sin(angle)))
        _fill_rect(buf, cx - 4, cy - 4, cx + 5, cy + 5, color)


def _synthetic_main_rgb(
    *, lens: int = 0, accent: int = 0, dot_count: int = 3, topbar: str = "demo",
    live_windows: Mapping[str, float] | None = None, ai_pill: bool = True,
    chevron: bool = False, out_of_safe: bool = False,
) -> bytes:
    buf = bytearray(480 * 480 * 3)
    color = q9.ACCENT_THEMES[accent % len(q9.ACCENT_THEMES)][1]
    if live_windows is not None:
        left_values = [
            float(live_windows.get("hero_left", 65.0)),
            float(live_windows.get("week_left", 42.0)),
            float(live_windows.get("extra_left", 71.0)),
        ]
        sweep = left_values[lens] + 1.5
    else:
        sweep = DEMO_RING_PROBE[LENS_NAMES[lens]]
    _draw_ring_arc(buf, sweep, color)
    x0 = 239.5 - 8.0 * (dot_count - 1) / 2.0
    for index in range(dot_count):
        px = color if index == lens else (69, 76, 86)
        cx = int(round(x0 + 8 * index))
        _fill_rect(buf, cx - 2, 131, cx + 3, 136, px)
    _fill_rect(buf, 350, 45, 400, 57, (199, 255, 58) if topbar == "live" else (77, 232, 255))
    if topbar == "live":
        _fill_rect(buf, 171, 114, 310, 123, (235, 235, 225))  # OPENCODE ~139px
    else:
        _fill_rect(buf, 177, 114, 303, 123, (235, 235, 225))  # CLAUDE ~126px
    for i in range(10):
        sx = 132 + 22 * i
        px = (240, 238, 228) if i < 5 else (40, 46, 54)
        _fill_rect(buf, sx, 419, sx + 18, 429, px)
    if ai_pill:
        _fill_rect(buf, 38, 442, 62, 454, (240, 238, 220))
    if chevron:
        _fill_rect(buf, 34, 46, 37, 60, (240, 238, 228))
    if out_of_safe:
        _fill_rect(buf, 4, 4, 16, 16, (255, 255, 255))
    return bytes(buf)


def _synthetic_pulse_rgb(
    *, tab_style: str = "capsule", selected_tab: int = 0, topbar: str = "demo",
    with_back_pill: bool = True, out_of_safe: bool = False,
    detail_back: str = "narrow",
) -> bytes:
    buf = bytearray(480 * 480 * 3)
    accent = (199, 255, 58)
    bone = (240, 238, 228)
    if detail_back == "prototype":
        _fill_rect(buf, 48, 40, 76, 42, bone)
        _fill_rect(buf, 48, 62, 76, 64, bone)
        _fill_rect(buf, 48, 40, 50, 64, bone)
        _fill_rect(buf, 74, 40, 76, 64, bone)
        _fill_rect(buf, 58, 46, 66, 58, bone)
    else:
        _fill_rect(buf, 34, 46, 37, 60, bone)
        _fill_rect(buf, 35, 46, 39, 49, bone)
    _fill_rect(buf, 350, 45, 400, 57, (199, 255, 58) if topbar == "live" else (77, 232, 255))
    _fill_rect(buf, 56, 40, 260, 54, bone)
    if tab_style == "capsule":
        for index, (sx0, sx1) in enumerate(q9.TAB_BOUNDS):
            if index == selected_tab:
                _fill_rect(buf, sx0 + 2, 75, sx1 - 2, 104, accent)
            else:
                _fill_rect(buf, sx0 + 30, 84, sx1 - 30, 95, (120, 126, 134))
    else:
        for index in range(3):
            sx0 = 48 + 92 * index
            if index == selected_tab:
                _fill_rect(buf, sx0, 76, sx0 + 92, 114, bone)
            else:
                _fill_rect(buf, sx0 + 16, 88, sx0 + 76, 100, (150, 156, 164))
    blocks = [
        (56, 132, 150, 144), (56, 150, 220, 172), (56, 198, 420, 206),
        (56, 240, 150, 252), (56, 258, 200, 280), (56, 306, 420, 314),
        (56, 342, 180, 354), (56, 360, 210, 382), (250, 352, 330, 384),
        (350, 342, 420, 354), (350, 360, 410, 382),
        (48, 408, 170, 422), (360, 408, 432, 422),
    ]
    if with_back_pill:
        blocks.append((32, 438, 108, 454))
    for (bx0, by0, bx1, by1) in blocks:
        _fill_rect(buf, bx0, by0, bx1, by1, bone)
    if out_of_safe:
        _fill_rect(buf, 4, 4, 16, 16, (255, 255, 255))
    return bytes(buf)


def _synthetic_agents_rgb(
    *, row_count: int = 3, selected: int = 0, topbar: str = "demo",
    out_of_safe: bool = False,
) -> bytes:
    buf = bytearray(480 * 480 * 3)
    accent = (199, 255, 58)
    bone = (240, 238, 228)
    ash = (150, 156, 164)
    _fill_rect(buf, 34, 46, 39, 60, bone)
    _fill_rect(buf, 350, 45, 400, 57, (199, 255, 58) if topbar == "live" else (77, 232, 255))
    _fill_rect(buf, 56, 40, 300, 54, bone)
    _fill_rect(buf, 56, 62, 250, 72, ash)
    if row_count > 0:
        count = min(max(int(row_count), 1), 4)
        for index in range(count):
            top = AGENTS_ROW_TOPS[index]
            _fill_rect(buf, 28, top, 453, top + AGENTS_CARD_H, (16, 19, 22))
            if index == selected:
                _fill_rect(buf, 28, top, 454, top + 2, accent)
                _fill_rect(buf, 28, top + AGENTS_CARD_H - 2, 454, top + AGENTS_CARD_H, accent)
                _fill_rect(buf, 28, top, 30, top + AGENTS_CARD_H, accent)
                _fill_rect(buf, 452, top, 454, top + AGENTS_CARD_H, accent)
                _fill_rect(buf, 28, top, 32, top + AGENTS_CARD_H, accent)
            _fill_rect(buf, 38, top + 30, 48, top + 40, accent if index == 0 else ash)
            _fill_rect(buf, 48, top + 10, 168, top + 26, bone)
            _fill_rect(buf, 48, top + 48, 140, top + 56, ash)
            _fill_rect(buf, 372, top + 22, 430, top + 34, bone)
        _fill_rect(buf, 358, 426, 451, 453, accent)
        _fill_rect(buf, 362, 430, 447, 450, (10, 12, 16))
        _fill_rect(buf, 380, 434, 430, 446, accent)
    else:
        _fill_rect(buf, 170, 228, 310, 246, bone)
        _fill_rect(buf, 190, 262, 290, 274, ash)
    _fill_rect(buf, 28, 444, 250, 454, ash)
    if out_of_safe:
        _fill_rect(buf, 4, 4, 16, 16, (255, 255, 255))
    return bytes(buf)


def now_iso() -> str:
    return q3.iso_now()


# ---------------------------------------------------------------------------
# Offline self-test
# ---------------------------------------------------------------------------
class _NullLogger:
    def log(self, level: str, message: str) -> None:
        del level, message

    def info(self, message: str) -> None:
        del message

    def ok(self, message: str) -> None:
        del message

    def warn(self, message: str) -> None:
        del message

    def fail(self, message: str) -> None:
        del message

    def close(self) -> None:
        pass


class _MockState:
    """Shared fake device state for mock flow tests (driver + RPC + runner)."""

    def __init__(self, *, voice_reject: bool = False) -> None:
        self.screen = "main"
        self.lens = 0
        self.tab = 0
        self.agents_count = 2
        self.agents_selected = 0
        self.live = False
        self.live_windows = {"hero_left": 65.0, "week_left": 42.0, "extra_left": 71.0}
        self.voice_recording = False
        self.voice_clip_ready = False
        self.voice_clip = b""
        self.voice_seq = 0
        self.host_voice_state = 0
        self.voice_reject = bool(voice_reject)
        self.action_seq = 0
        self.action_code = 0
        self.action_index = 0
        self.voice_len_seen = 0

    def make_pcm(self) -> bytes:
        return bytes([0x11, 0x22]) * 2048  # 4096 B, nonzero S16LE


class _FakeProc:
    def __init__(self) -> None:
        self.pid = 43210

    def poll(self) -> int | None:
        return None


class _FakeGateway:
    def __init__(self) -> None:
        self.started = False
        self.cleaned = False

    def preflight(self) -> dict[str, Any]:
        return {"ok": True, "running": False, "session": None, "orphaned_sessions": None}

    def start(self, timeout: float = 45.0) -> tuple[str, str]:
        del timeout
        self.started = True
        return "http://127.0.0.1:65530", "fake-session"

    def wait_device(self, timeout: float = 30.0) -> tuple[str | None, str | None]:
        del timeout
        return q3.DEFAULT_DEVICE_ID, None

    def cleanup(self, **kwargs: Any) -> dict[str, Any]:
        del kwargs
        self.cleaned = True
        return {"clean": True, "started_by_us": self.started, "steps": [], "reason": "fake"}


class _FakeDriver:
    def __init__(
        self, state: _MockState, *, cache_dir: Path, app_version: str = "1.0.0",
    ) -> None:
        self.state = state
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.app_version = app_version
        self.gesture_seq = 0
        self.gestures: list[dict[str, Any]] = []
        self._cache: dict[tuple[Any, ...], bytes] = {}

    def fetch_device_metadata(self) -> dict[str, Any]:
        return {
            "device_id": q3.DEFAULT_DEVICE_ID, "boot_id": "boot-mock-1",
            "boot_id_text": "boot-mock-1", "firmware_mode": "application",
            "app_version": self.app_version, "project_name": "token_dial",
            "firmware_sha256": "0" * 64, "chip_target": "esp32s31",
            "layout_id": "mock", "stale": False, "state": "ready", "crash_count": 0,
        }

    def _render(self, key: tuple[Any, ...]) -> bytes:
        screen, lens, live, agents_count, agents_selected = key
        if screen == "main":
            return _synthetic_main_rgb(
                lens=lens, accent=0, dot_count=3,
                topbar="live" if live else "demo",
                live_windows=self.state.live_windows if live else None,
            )
        if screen == "detail":
            return _synthetic_pulse_rgb(
                tab_style="capsule", selected_tab=0,
                topbar="live" if live else "demo", with_back_pill=True,
            )
        return _synthetic_agents_rgb(
            row_count=agents_count, selected=agents_selected,
            topbar="live" if live else "demo",
        )

    def ctl_screenshot(self, target: Path) -> dict[str, Any]:
        key = (
            self.state.screen, self.state.lens, self.state.live,
            self.state.agents_count, self.state.agents_selected,
        )
        if key not in self._cache:
            rgb = self._render(key)
            tmp = self.cache_dir / f"frame_{len(self._cache)}.png"
            q5.write_png_rgb(tmp, 480, 480, rgb)
            self._cache[key] = tmp.read_bytes()
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self._cache[key])
        return {"ok": True, "exit_code": 0, "elapsed_seconds": 0.0, "parsed": {}, "stderr_tail": "", "stdout_tail": ""}

    @staticmethod
    def _px(point: Mapping[str, Any]) -> tuple[int, int]:
        return (
            int(round(float(point.get("x", 0)) * 480.0 / 10000.0)),
            int(round(float(point.get("y", 0)) * 480.0 / 10000.0)),
        )

    def inject_gesture(
        self, name: str, reason: str, *, gesture: dict[str, Any] | None = None,
        moves_count: int | None = None,
    ) -> dict[str, Any]:
        del moves_count
        self.gesture_seq += 1
        payload = gesture or {}
        if name == "tap":
            x, y = self._px(payload.get("begin", {}))
            self._handle_tap(x, y)
        elif name in ("swipe_right_lens_next", "swipe_left_lens_prev") or "swipe" in name:
            begin = payload.get("begin", {})
            end = payload.get("end", {})
            dx = float(end.get("x", 0)) - float(begin.get("x", 0))
            if self.state.screen == "main" and abs(dx) >= 100:
                step = 1 if dx > 0 else -1
                self.state.lens = (self.state.lens + step) % 3
        rec = {
            "seq": self.gesture_seq, "name": name, "reason": reason,
            "ok": True, "operation_id": f"fake-gesture-{self.gesture_seq}",
            "status": "succeeded", "accepted": True, "points": 2, "duration_ms": 1.0,
        }
        self.gestures.append(rec)
        return rec

    def _handle_tap(self, x: int, y: int) -> None:
        st = self.state
        if st.screen == "main":
            if ai_pill_hit(x, y):
                st.screen = "agents"
            elif abs(x - TAP_DIAL[0]) <= 24 and abs(y - TAP_DIAL[1]) <= 24:
                st.screen = "detail"
                st.tab = 0
        elif st.screen == "detail":
            if pulse_back_pill_hit(x, y):
                st.screen = "main"
            elif agents_back_hit(x, y):
                st.screen = "main"
            elif 30 <= x < 450 and 112 <= y < 222:
                st.screen = "main"
                st.lens = 0
            elif 30 <= x < 450 and 224 <= y < 330:
                st.screen = "main"
                st.lens = 1
        elif st.screen == "agents":
            row = agents_hit_row(x, y)
            if agents_back_hit(x, y):
                st.screen = "main"
            elif row >= 0 and row < st.agents_count:
                st.agents_selected = row
            elif agents_hit_stop(x, y, st.agents_count):
                st.action_seq += 1
                st.action_code = 1
                st.action_index = st.agents_selected


class _FakeRunner:
    def __init__(
        self, state: _MockState, *, driver: _FakeDriver, mode: str = "ok",
        out_dir: Path, log_path: Path, **kwargs: Any,
    ) -> None:
        del kwargs
        self.state = state
        self.driver = driver
        self.mode = mode
        self.out_dir = Path(out_dir)
        self.log_path = Path(log_path)
        self.proc: Any = None
        self.started = False
        self.stopped = False
        self.event_list: list[dict[str, Any]] = []
        self._snapshot_seq = 0
        self._wrote_t1 = False

    def _snapshot(self, sequence: int, observed_at: str) -> dict[str, Any]:
        windows = self.state.live_windows
        return {
            "provider": "opencode", "source": "official", "raw_source": "opencode_go.usage",
            "state": "normal", "demo": False, "sample": False,
            "master_window_id": "five_hour",
            "windows": [
                {"id": "five_hour", "role": "primary", "used_pct": round(100.0 - windows["hero_left"], 1)},
                {"id": "seven_day", "role": "weekly", "used_pct": round(100.0 - windows["week_left"], 1)},
                {"id": "extra_monthly", "role": "extra", "used_pct": round(100.0 - windows["extra_left"], 1)},
            ],
            "observed_at": observed_at, "sequence": sequence,
        }

    def _write_snapshot(self, sequence: int, observed_at: str) -> None:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        (self.out_dir / "snapshot_opencode.json").write_text(
            json.dumps(self._snapshot(sequence, observed_at), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def start(self) -> dict[str, Any]:
        if self.mode == "start_fail":
            return {"ok": False, "error": "fake_spawn_failed", "pid": None, "command": ["fake"]}
        self.started = True
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.proc = _FakeProc()
        if self.mode == "no_tick":
            self.log_path.write_text("", encoding="utf-8")
            return {"ok": True, "error": None, "pid": self.proc.pid, "command": ["fake"]}
        self.state.live = True
        self._snapshot_seq = 1
        self._write_snapshot(1, "2026-12-22T00:00:00Z")
        self.event_list = [{
            "tick": 1, "ok": True, "sent": True, "source": "opencode", "sequence": 1,
            "provider": "opencode", "state": "normal", "hero_left_pct": 65.0,
        }]
        self.log_path.write_text(json.dumps(self.event_list[0]) + "\n", encoding="utf-8")
        return {"ok": True, "error": None, "pid": self.proc.pid, "command": ["fake"], "log_path": str(self.log_path)}

    def wait_first_ok(self, timeout: float = 30.0) -> tuple[dict[str, Any] | None, float]:
        del timeout
        if self.mode == "no_tick":
            return None, 0.0
        return (self.event_list[0] if self.event_list else None), 0.0

    def events(self) -> list[dict[str, Any]]:
        if self.mode == "ok" and self.started and not self.stopped and not self._wrote_t1:
            self._wrote_t1 = True
            self._snapshot_seq += 1
            self._write_snapshot(self._snapshot_seq, "2026-12-22T00:00:02Z")
            self.event_list.append({
                "tick": 2, "ok": True, "sent": True, "source": "opencode",
                "sequence": self._snapshot_seq, "provider": "opencode",
                "state": "normal", "hero_left_pct": 65.0,
            })
        return list(self.event_list)

    def poll(self) -> int | None:
        if not self.started or self.stopped:
            return 0
        if self.proc is None:
            return 0
        return self.proc.poll()

    def stop(self) -> dict[str, Any]:
        self.state.live = False
        if not self.started:
            self.proc = None
            return {"pid": None, "killed": True, "method": "not_started"}
        if self.stopped:
            self.proc = None
            return {"pid": None, "killed": True, "method": "no_process"}
        self.stopped = True
        self.proc = None
        return {"pid": 43210, "killed": True, "method": "fake"}


def _fake_rpc_result(response: bytes) -> dict[str, Any]:
    return {
        "ok": True, "exit_code": 0, "elapsed_seconds": 0.0,
        "json": {
            "ok": True, "command": "rpc", "status": "succeeded", "gateway_started": False,
            "response": {"payload_base64": base64.b64encode(response).decode("ascii")},
        },
    }


def _fake_rpc_response(state: _MockState, arguments: list[str]) -> dict[str, Any]:
    method = int(arguments[3])
    payload_hex = arguments[5] if len(arguments) > 5 else ""
    payload = bytes.fromhex(payload_hex) if payload_hex else b""
    if method == RPC_METHOD_AGENT_POLL:
        flags = (VOICE_FLAG_RECORDING if state.voice_recording else 0) | (
            VOICE_FLAG_CLIP_READY if state.voice_clip_ready else 0
        )
        selected = 0xFF if state.agents_count == 0 else state.agents_selected
        voice_len = len(state.voice_clip) if state.voice_clip_ready else 0
        return _fake_rpc_result(pack_agp1(
            voice_flags=flags, selected_index=selected,
            count=min(state.agents_count, 4), last_sync_seq=1,
            action_seq=state.action_seq, action_code=state.action_code,
            action_index=state.action_index, voice_len=voice_len,
            voice_seq=state.voice_seq,
        ))
    if method == RPC_METHOD_VOICE_CMD:
        if len(payload) != 2:
            return _fake_rpc_result(b"\x01")
        cmd = payload[0]
        if cmd == VOICE_CMD_START:
            if state.voice_reject:
                return _fake_rpc_result(b"\x01")
            if state.voice_recording or state.voice_clip_ready:
                return _fake_rpc_result(b"\x01")
            state.voice_recording = True
            return _fake_rpc_result(b"\x00")
        if cmd == VOICE_CMD_STOP:
            if not state.voice_recording:
                return _fake_rpc_result(b"\x01")
            state.voice_recording = False
            state.voice_clip = state.make_pcm()
            state.voice_clip_ready = True
            state.voice_seq += 1
            return _fake_rpc_result(b"\x00")
        if cmd == VOICE_CMD_CANCEL:
            state.voice_recording = False
            state.voice_clip_ready = False
            state.voice_clip = b""
            return _fake_rpc_result(b"\x00")
        return _fake_rpc_result(b"\x01")
    if method == RPC_METHOD_VOICE_CHUNK:
        offset = int.from_bytes(payload[:4], "little") if len(payload) >= 4 else 0
        if not state.voice_clip_ready:
            return _fake_rpc_result(pack_aud1(b"", status=AUD1_STATUS_UNAVAILABLE))
        clip = state.voice_clip
        if offset > len(clip):
            return _fake_rpc_result(pack_aud1(b"", status=AUD1_STATUS_UNAVAILABLE))
        chunk = clip[offset:offset + AUD1_MAX_CHUNK]
        return _fake_rpc_result(pack_aud1(chunk))
    if method == RPC_METHOD_VOICE_STATUS:
        ok, errs, fields = validate_avs1(payload)
        if not ok or fields is None:
            return _fake_rpc_result(b"\x01")
        state.host_voice_state = int(fields["state"])
        if fields["state"] in (VOICE_STATE_IDLE, VOICE_STATE_TRANSCRIBING):
            state.voice_clip_ready = False
            state.voice_clip = b""
        return _fake_rpc_result(b"\x00")
    return _fake_rpc_result(b"\x01")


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

    # ---- Protocol: AGP1 --------------------------------------------------
    agp_bytes = pack_agp1(
        voice_flags=VOICE_FLAG_CLIP_READY, selected_index=1, count=2,
        last_sync_seq=7, action_seq=3, action_code=1, action_index=0,
        voice_len=4096, voice_seq=5,
    )
    ck(
        "agp1 pack 32B fixed offsets",
        len(agp_bytes) == 32 and agp_bytes[0:4] == b"AGP1" and agp_bytes[4] == 1
        and agp_bytes[5] == 2 and agp_bytes[6] == 1 and agp_bytes[7] == 2
        and struct.unpack_from("<II", agp_bytes, 8) == (7, 3)
        and agp_bytes[16] == 1 and agp_bytes[17] == 0 and agp_bytes[18:20] == b"\x00\x00"
        and struct.unpack_from("<II", agp_bytes, 20) == (4096, 5)
        and agp_bytes[28:32] == b"\x00\x00\x00\x00",
        agp_bytes.hex(),
    )
    ok, errs, fields = validate_agp1(agp_bytes)
    ck(
        "agp1 validate/unpack roundtrip fields",
        ok and errs == [] and fields is not None and fields["selected_index"] == 1
        and fields["count"] == 2 and fields["clip_ready"] is True and fields["recording"] is False
        and fields["action_code"] == 1 and fields["voice_len"] == 4096 and fields["last_sync_seq"] == 7
        and agp1_consistency_errors(fields) == [],
        (ok, errs, fields),
    )
    ck("agp1 rejects wrong length", not validate_agp1(agp_bytes[:-1])[0] and not validate_agp1(agp_bytes + b"\x00")[0] and not validate_agp1(None)[0])
    ck(
        "agp1 rejects bad magic/version",
        not validate_agp1(b"XGP1" + agp_bytes[4:])[0] and not validate_agp1(mutate(agp_bytes, 4, 2))[0],
    )
    ck(
        "agp1 rejects reserved bytes 18,19,28..31",
        not validate_agp1(mutate(agp_bytes, 18, 1))[0] and not validate_agp1(mutate(agp_bytes, 19, 1))[0]
        and not validate_agp1(mutate(agp_bytes, 28, 1))[0] and not validate_agp1(mutate(agp_bytes, 31, 1))[0],
    )
    ck(
        "agp1 rejects count>4 / selected out of range / selected>=count",
        not validate_agp1(mutate(agp_bytes, 7, 5))[0]
        and not validate_agp1(mutate(agp_bytes, 6, 4))[0]
        and not validate_agp1(pack_agp1(selected_index=2, count=2))[0]
        and not validate_agp1(pack_agp1(selected_index=1, count=0))[0],
    )
    none_sel = pack_agp1(selected_index=0xFF, count=0, voice_flags=0)
    zero_poll = pack_agp1(selected_index=0, count=0)
    ok_none, _, fields_none = validate_agp1(none_sel)
    ok_zero, _, fields_zero = validate_agp1(zero_poll)
    ck(
        "agp1 accepts selected 0xFF and count=0 selection 0",
        ok_none and fields_none is not None and fields_none["selected_index"] == 0xFF
        and ok_zero and fields_zero is not None and fields_zero["selected_index"] == 0,
        (ok_none, ok_zero),
    )
    ck(
        "agp1 rejects voice_flags high bits / invalid action_code / action_index>3",
        not validate_agp1(mutate(agp_bytes, 5, 0x08))[0]
        and not validate_agp1(mutate(agp_bytes, 16, 2))[0]
        and not validate_agp1(mutate(agp_bytes, 17, 4))[0],
    )
    clip_zero_cons = agp1_consistency_errors(validate_agp1(pack_agp1(voice_flags=VOICE_FLAG_CLIP_READY, voice_len=0))[2])
    ck(
        "agp1 consistency: clip_ready with zero voice_len flagged",
        clip_zero_cons == ["clip_ready_with_zero_voice_len"], clip_zero_cons,
    )

    # ---- Protocol: AUD1 --------------------------------------------------
    chunk = pack_aud1(bytes(range(32)))
    ok_a, errs_a, fields_a = validate_aud1(chunk)
    ck(
        "aud1 header 8B + pcm roundtrip",
        len(chunk) == 40 and chunk[:4] == b"AUD1" and chunk[4] == 1 and chunk[5] == 0
        and struct.unpack_from("<H", chunk, 6)[0] == 32 and ok_a and errs_a == []
        and fields_a is not None and fields_a["status"] == 0 and fields_a["len"] == 32
        and fields_a["pcm"] == bytes(range(32)),
        chunk[:8].hex(),
    )
    err_chunk = pack_aud1(b"", status=AUD1_STATUS_UNAVAILABLE)
    ok_e, _, fields_e = validate_aud1(err_chunk)
    ck(
        "aud1 status=1 len=0 valid unavailable response",
        len(err_chunk) == 8 and ok_e and fields_e is not None and fields_e["status"] == 1 and fields_e["len"] == 0,
        err_chunk.hex(),
    )
    ck(
        "aud1 rejects bad magic/version/status/len mismatch/oversize",
        not validate_aud1(b"XUD1" + chunk[4:])[0]
        and not validate_aud1(mutate(chunk, 4, 2))[0]
        and not validate_aud1(mutate(chunk, 5, 3))[0]
        and not validate_aud1(mutate(chunk, 6, 33))[0]
        and not validate_aud1(chunk[:-1])[0]
        and not validate_aud1(b"AUD1\x01\x00" + struct.pack("<H", 3501) + bytes(3501))[0]
        and not validate_aud1(b"AUD1\x01\x01" + struct.pack("<H", 1) + b"\x00")[0],
    )
    raised = False
    try:
        pack_aud1(bytes(AUD1_MAX_CHUNK + 1))
    except ValueError:
        raised = True
    ck("aud1 pack enforces <=3500B chunk", raised and len(pack_aud1(bytes(AUD1_MAX_CHUNK))) == AUD1_MAX_TOTAL)

    # ---- Protocol: AVS1 --------------------------------------------------
    clr = pack_voice_status(1)
    ck(
        "avs1 state=1 clear payload exact 12B header",
        clr == bytes.fromhex("415653310101000000000000") and len(clr) == 12, clr.hex(),
    )
    strip = (12, 2, bytes([0b10101010, 0b01010101, 0xAA, 0x55]))
    avs_strip = pack_voice_status(3, strip=strip)
    ok_s, errs_s, fields_s = validate_avs1(avs_strip)
    ck(
        "avs1 with 1bpp strip bitmap roundtrip",
        ok_s and errs_s == [] and fields_s is not None and fields_s["state"] == 3
        and fields_s["has_strip"] is True and fields_s["strip_w"] == 12 and fields_s["strip_h"] == 2
        and len(avs_strip) == 12 + 4 and fields_s["bitmap"] == strip[2],
        avs_strip.hex(),
    )
    raised_avs = 0
    for bad in (
        lambda: pack_voice_status(5),
        lambda: pack_voice_status(1, strip=(321, 1, bytes(41))),
        lambda: pack_voice_status(1, strip=(8, 21, bytes(21))),
        lambda: pack_voice_status(1, strip=(8, 2, bytes(1))),
    ):
        try:
            bad()
        except ValueError:
            raised_avs += 1
    ck("avs1 pack rejects invalid state/w/h/bitmap size", raised_avs == 4, raised_avs)
    ck(
        "avs1 validate rejects magic/version/state/flags/reserved/length/no-strip w",
        not validate_avs1(b"XVS1" + clr[4:])[0]
        and not validate_avs1(mutate(clr, 4, 2))[0]
        and not validate_avs1(mutate(clr, 5, 5))[0]
        and not validate_avs1(mutate(clr, 6, 2))[0]
        and not validate_avs1(mutate(clr, 7, 1))[0]
        and not validate_avs1(clr + b"\x00")[0]
        and not validate_avs1(mutate(clr, 8, 4))[0]
        and not validate_avs1(b"AVS1\x01\x03\x01\x00" + struct.pack("<HH", 12, 2) + b"\x00\x00")[0],
    )
    # ---- Protocol: AVC1 still usable via qa_v09 --------------------------
    avc_blob = q9.pack_avc1(q9.DEFAULT_PREFS)
    ok_avc, errs_avc, fields_avc = q9.validate_avc1(avc_blob)
    ck(
        "avc1 24B prefs codec still valid via qa_v09 helpers",
        len(avc_blob) == 24 and avc_blob[:4] == b"AVC1" and ok_avc and errs_avc == []
        and fields_avc == q9.DEFAULT_PREFS and q9.unpack_avc1(avc_blob) == q9.DEFAULT_PREFS,
        avc_blob[:8].hex(),
    )
    ck(
        "rpc method table 0x2001 methods 2..9",
        RPC_METHOD_TABLE[5].startswith("AGENT_SYNC") and RPC_METHOD_TABLE[6].startswith("AGENT_POLL")
        and RPC_METHOD_TABLE[7].startswith("VOICE_CHUNK") and RPC_METHOD_TABLE[8].startswith("VOICE_STATUS")
        and RPC_METHOD_TABLE[9].startswith("VOICE_CMD") and sorted(RPC_METHOD_TABLE) == [2, 3, 4, 5, 6, 7, 8, 9],
    )

    # ---- Geometry tables -------------------------------------------------
    ck(
        "lens direction table: right 0->1->2->0, left 0->2->1->0",
        expected_lens_sequence(+1, 0, 3) == [1, 2, 0] and expected_lens_sequence(-1, 0, 3) == [2, 1, 0],
        (expected_lens_sequence(+1, 0, 3), expected_lens_sequence(-1, 0, 3)),
    )
    ck(
        "demo ring probe table 5H 65.7 / WK 42.7 / 30D 72.7",
        DEMO_RING_PROBE == {"5H": 65.7, "WK": 42.7, "30D": 72.7}
        and DEMO_LEFT_PCT == {"5H": 64.0, "WK": 41.0, "30D": 71.0}
        and q8.ring_matches({"ring_sweep_pct": 65.7}, 64.0)
        and q8.ring_matches({"ring_sweep_pct": 42.7}, 41.0)
        and q8.ring_matches({"ring_sweep_pct": 72.7}, 71.0),
    )
    ck(
        "AI capsule hit rect (26..76,430..468) + center (50,448)",
        ai_pill_hit(*TAP_AI) and ai_pill_hit(26, 430) and ai_pill_hit(76, 467)
        and not ai_pill_hit(25, 448) and not ai_pill_hit(77, 448)
        and not ai_pill_hit(50, 429) and not ai_pill_hit(50, 468),
    )
    ck(
        "AGENTS row rects/hit table: 4 rows y=88/170/252/334 h=76, +-2 px",
        [agents_card_rect(i) for i in range(4)] == [
            (28, 88, 453, 164), (28, 170, 453, 246), (28, 252, 453, 328), (28, 334, 453, 410),
        ]
        and [agents_hit_row(*c) for c in AGENTS_ROW_CENTERS] == [0, 1, 2, 3]
        and agents_hit_row(26, 86) == 0 and agents_hit_row(454, 165) == 0
        and agents_hit_row(25, 126) == -1 and agents_hit_row(455, 126) == -1
        and agents_hit_row(240, 84) == -1 and agents_hit_row(240, 166) == -1
        and agents_hit_row(240, 168) == 1 and agents_hit_row(240, 248) == -1
        and agents_hit_row(240, 250) == 2 and agents_hit_row(240, 330) == -1
        and agents_hit_row(240, 332) == 3,
        ([agents_card_rect(i) for i in range(4)], agents_hit_row(240, 165), agents_hit_row(240, 168)),
    )
    ck(
        "AGENTS STOP rect x=356..452,y=424..454 +3 px, requires count>0",
        agents_hit_stop(*AGENTS_STOP_CENTER, 1) and agents_hit_stop(353, 421, 1) and agents_hit_stop(455, 457, 1)
        and not agents_hit_stop(352, 439, 1) and not agents_hit_stop(456, 439, 1)
        and not agents_hit_stop(404, 420, 1) and not agents_hit_stop(404, 458, 1)
        and not agents_hit_stop(*AGENTS_STOP_CENTER, 0),
    )
    ck(
        "AGENTS back chevron hot zone [24,84]x[26,68] contains TAP_BACK",
        agents_back_hit(*TAP_BACK) and agents_back_hit(24, 26) and agents_back_hit(84, 68)
        and not agents_back_hit(23, 53) and not agents_back_hit(85, 53),
    )
    ck(
        "PULSE card tap centers inside regions; back pill hit center (70,444)",
        all(
            PULSE_REGIONS[name][0] <= px < PULSE_REGIONS[name][2]
            and PULSE_REGIONS[name][1] <= py < PULSE_REGIONS[name][3]
            for name, (px, py) in (("card_5h", PULSE_CARD_5H), ("card_wk", PULSE_CARD_WK), ("back_pill", PULSE_BACK_PILL))
        )
        and pulse_back_pill_hit(70, 444) and pulse_back_pill_hit(24, 430) and pulse_back_pill_hit(116, 459)
        and not pulse_back_pill_hit(23, 444) and not pulse_back_pill_hit(117, 444) and not pulse_back_pill_hit(70, 460),
    )
    ck(
        "PULSE regions inside safe zone and non-overlapping bands",
        all(r[0] >= 24 and r[2] <= 456 and r[1] >= 20 and r[3] <= 460 for r in PULSE_REGIONS.values())
        and PULSE_REGIONS["card_5h"][3] <= PULSE_REGIONS["card_wk"][1]
        and PULSE_REGIONS["card_wk"][3] <= PULSE_REGIONS["burn_eta"][1]
        and PULSE_REGIONS["burn_eta"][3] <= PULSE_REGIONS["source_obs"][1]
        and PULSE_REGIONS["source_obs"][3] <= PULSE_REGIONS["back_pill"][1],
        PULSE_REGIONS,
    )
    g_next = swipe_next_gesture()
    g_prev = swipe_prev_gesture()
    ck(
        "swipe gestures: next dx>0 (100->380), prev dx<0 (380->100), 3 moves",
        g_next["begin"]["x"] < g_next["end"]["x"] and len(g_next["moves"]) == 3
        and g_prev["begin"]["x"] > g_prev["end"]["x"] and len(g_prev["moves"]) == 3
        and g_next["begin"] == q8.normalize_points(*SWIPE_RIGHT_BEGIN)
        and g_next["end"] == q8.normalize_points(*SWIPE_RIGHT_END),
        (g_next["begin"], g_next["end"]),
    )

    # ---- Fake RPC client tests ------------------------------------------
    fake_calls: list[list[str]] = []

    def make_fake_call(responder: Callable[[int, str], dict[str, Any]]) -> Callable[..., dict[str, Any]]:
        def fake_call(python_exe: str, workspace: Path, env: Mapping[str, str], arguments: list[str], *, timeout: float) -> dict[str, Any]:
            del python_exe, workspace, env, timeout
            fake_calls.append(list(arguments))
            method = int(arguments[3])
            payload_hex = arguments[5]
            return responder(method, payload_hex)
        return fake_call

    agp_ok_b64 = base64.b64encode(pack_agp1(selected_index=0, count=2, voice_flags=0)).decode()

    def responder_poll(method: int, payload_hex: str) -> dict[str, Any]:
        del method, payload_hex
        return {"ok": True, "exit_code": 0, "elapsed_seconds": 0.01,
                "json": {"ok": True, "status": "succeeded", "response": {"payload_base64": agp_ok_b64}}}

    fake_calls.clear()
    rpc = RpcClientV10(python_exe="PY", workspace=Path("WS"), rel_project="projects/token_dial",
                       env={"A": "1"}, device_id="dev1", timeout=7.5, call=make_fake_call(responder_poll))
    p_fields, p_rec = rpc.agent_poll("unit_poll")
    ck(
        "fake rpc AGENT_POLL args method 6 empty payload + AGP1 parsed",
        p_fields is not None and p_fields["count"] == 2 and p_rec.get("ok") is True
        and p_rec.get("agp1_valid") is True and p_rec.get("response_bytes") == 32
        and fake_calls[-1] == ["iris", "rpc", "0x2001", "6", "--payload-hex", "",
                               "--project", "projects/token_dial", "--device-id", "dev1", "--json"],
        fake_calls[-1],
    )
    rpc_bad_poll = RpcClientV10(
        python_exe="PY", workspace=Path("WS"), rel_project="projects/token_dial", env={},
        device_id="dev1", timeout=5.0,
        call=make_fake_call(lambda m, p: {"ok": True, "exit_code": 0, "elapsed_seconds": 0.0,
                                          "json": {"ok": True, "response": {"payload_base64": base64.b64encode(b"AGP1short").decode()}}}),
    )
    b_fields, b_rec = rpc_bad_poll.agent_poll("bad_poll")
    ck(
        "fake rpc AGENT_POLL rejects non-32B payload (no fake PASS)",
        b_fields is None and b_rec.get("ok") is False and b_rec.get("agp1_valid") is False
        and "invalid_agp1" in str(b_rec.get("error")), b_rec,
    )

    def responder_voice(method: int, payload_hex: str) -> dict[str, Any]:
        if method == RPC_METHOD_VOICE_CMD:
            status = 0x00 if payload_hex in ("0100", "0200", "0300") else 0x01
            b64 = base64.b64encode(bytes([status])).decode()
            return {"ok": True, "exit_code": 0, "elapsed_seconds": 0.01,
                    "json": {"ok": True, "status": "succeeded", "response": {"payload_base64": b64}}}
        if method == RPC_METHOD_VOICE_CHUNK:
            offset = int.from_bytes(bytes.fromhex(payload_hex), "little")
            if offset == 0:
                return _fake_rpc_result(pack_aud1(bytes([1, 2, 3, 4]) * 10))
            if offset == 40:
                return _fake_rpc_result(pack_aud1(b""))
            return _fake_rpc_result(pack_aud1(b"", status=AUD1_STATUS_UNAVAILABLE))
        if method == RPC_METHOD_VOICE_STATUS:
            return _fake_rpc_result(b"\x00")
        return _fake_rpc_result(b"\x01")

    rpc_v = RpcClientV10(python_exe="PY", workspace=Path("WS"), rel_project="projects/token_dial",
                         env={}, device_id="dev1", timeout=5.0, call=make_fake_call(responder_voice))
    st_s, rec_s = rpc_v.voice_cmd(VOICE_CMD_START, "unit_start")
    st_x, rec_x = rpc_v.voice_cmd(7, "unit_bad_cmd")
    ck(
        "fake rpc VOICE_CMD payload 0100 accepted / invalid cmd 0x01 rejected",
        st_s == 0 and rec_s.get("accepted") is True and rec_s.get("payload_hex") == "0100"
        and fake_calls[-2][:6] == ["iris", "rpc", "0x2001", "9", "--payload-hex", "0100"]
        and st_x == 1 and rec_x.get("accepted") is False and rec_x.get("payload_hex") == "0700",
        (rec_s.get("payload_hex"), rec_x.get("payload_hex")),
    )
    ch0, ch0_rec = rpc_v.voice_chunk(0, "unit_chunk0")
    ch40, ch40_rec = rpc_v.voice_chunk(40, "unit_chunk40")
    ch_bad, ch_bad_rec = rpc_v.voice_chunk(41, "unit_chunk_bad")
    ck(
        "fake rpc VOICE_CHUNK offset u32 LE + AUD1 parse (ok / len0 end / status1)",
        ch0 is not None and ch0["len"] == 40 and ch0["pcm"] == bytes([1, 2, 3, 4]) * 10
        and fake_calls[-3][:6] == ["iris", "rpc", "0x2001", "7", "--payload-hex", "00000000"]
        and ch40 is not None and ch40["len"] == 0 and ch40["pcm"] == b""
        and ch_bad is not None and ch_bad["status"] == 1 and ch_bad["len"] == 0
        and ch0_rec.get("aud1_valid") is True and ch_bad_rec.get("aud1_valid") is True,
        (ch0.get("len") if ch0 else None, ch_bad.get("status") if ch_bad else None),
    )
    st_vs, rec_vs = rpc_v.voice_status(1, label="unit_vs")
    ck(
        "fake rpc VOICE_STATUS AVS1 state=1 hex 415653310101000000000000 -> 0x00",
        st_vs == 0 and rec_vs.get("accepted") is True
        and rec_vs.get("payload_hex") == "415653310101000000000000"
        and fake_calls[-1][:6] == ["iris", "rpc", "0x2001", "8", "--payload-hex", "415653310101000000000000"],
        rec_vs.get("payload_hex"),
    )

    # ---- Synthetic frame probes + PNG synthesis in temp dir -------------
    temp_root = Path(r"C:\Windows\Temp\opencode\v10_qa")
    try:
        temp_root.mkdir(parents=True, exist_ok=True)
    except OSError:
        temp_root = Path(tempfile.gettempdir()) / "v10_qa"
        temp_root.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix="selftest_", dir=str(temp_root)))
    try:
        # MAIN synthetic via PNG + decode_frame_v10
        for lens_index, name in enumerate(LENS_NAMES):
            rgb = _synthetic_main_rgb(lens=lens_index, accent=0, dot_count=3, topbar="demo")
            png = temp_dir / f"synth_main_{name.lower()}.png"
            q5.write_png_rgb(png, 480, 480, rgb)
            fr = decode_frame_v10(png)
            ok_l, det_l = _lens_frame_ok(fr, lens_index=lens_index)
            ck(
                f"synthetic MAIN PNG {name}: ring~{DEMO_RING_PROBE[name]}, dots active{lens_index}, safety, no chevron",
                ok_l and bool(fr.get("safety_within")) and abs(float(fr.get("ring_sweep_pct") or 0) - DEMO_RING_PROBE[name]) <= 1.2
                and int(fr.get("chevron_px") or 0) < 5 and int((fr.get("ai_pill_ink") or {}).get("ink") or 0) >= 8,
                {"ring": fr.get("ring_sweep_pct"), "dots": fr.get("lens_dots"), "ok": ok_l},
            )
        bad_safe_rgb = _synthetic_main_rgb(lens=0, out_of_safe=True)
        png_bad = temp_dir / "synth_main_outsafe.png"
        q5.write_png_rgb(png_bad, 480, 480, bad_safe_rgb)
        fr_bad = decode_frame_v10(png_bad)
        png_chev = temp_dir / "synth_main_chevron.png"
        q5.write_png_rgb(png_chev, 480, 480, _synthetic_main_rgb(lens=0, chevron=True))
        fr_chev = decode_frame_v10(png_chev)
        ck(
            "synthetic MAIN safety probe flags out-of-safe ink; chevron probe detects chevron",
            fr_bad.get("safety_within") is False and int(fr_chev.get("chevron_px") or 0) >= 5,
            {"bad_safety": fr_bad.get("safety_within"), "chev": fr_chev.get("chevron_px")},
        )
        live_rgb = _synthetic_main_rgb(lens=0, topbar="live", live_windows={"hero_left": 65.0, "week_left": 42.0, "extra_left": 71.0})
        png_live = temp_dir / "synth_main_live.png"
        q5.write_png_rgb(png_live, 480, 480, live_rgb)
        fr_live = decode_frame_v10(png_live)
        ck(
            "synthetic LIVE MAIN: topbar live, provider bw 130..150, ring matches hero_left+1.5",
            fr_live.get("topbar_mode") == "live" and 130 <= int(fr_live.get("provider_bw") or 0) <= 150
            and q9.live_ring_matches(fr_live, [65.0]) and accent_consistent(fr_live, 3, 0),
            {"top": fr_live.get("topbar_mode"), "bw": fr_live.get("provider_bw"), "ring": fr_live.get("ring_sweep_pct")},
        )

        # PULSE synthetic frames (capsule accent tab + prototype bone tab)
        for style, sel, expect_ok in (("capsule", 0, True), ("prototype", 0, True)):
            rgb = _synthetic_pulse_rgb(tab_style=style, selected_tab=sel)
            png = temp_dir / f"synth_pulse_{style}.png"
            q5.write_png_rgb(png, 480, 480, rgb)
            fr = decode_frame_v10(png)
            pp = fr.get("pulse_probe") or {}
            tab_ok, tab_det = _pulse_tab_ok(fr)
            ck(
                f"synthetic PULSE PNG ({style} tabs): chevron/safety/tab0 + cards/burn/src/backpill ink",
                tab_ok and tab_det.get("pulse_tab_fill_selected") == 0
                and int(fr.get("chevron_px") or 0) >= 5 and bool(fr.get("safety_within"))
                and fr.get("topbar_mode") == "demo" and pp.get("all_region_ok") is True
                and pp.get("cards_ok") is True and pp.get("lower_ok") is True,
                {"tab": tab_det, "region_ok": pp.get("region_ok"), "chev": fr.get("chevron_px")},
            )
        rgb_nb = _synthetic_pulse_rgb(tab_style="capsule", selected_tab=0, with_back_pill=False)
        png_nb = temp_dir / "synth_pulse_noback.png"
        q5.write_png_rgb(png_nb, 480, 480, rgb_nb)
        fr_nb = decode_frame_v10(png_nb)
        rgn_nb = (fr_nb.get("pulse_probe") or {}).get("region_ok") or {}
        ck(
            "synthetic PULSE missing back pill fails back_pill ink only",
            rgn_nb.get("back_pill") is False and rgn_nb.get("card_5h") is True
            and rgn_nb.get("card_wk") is True and (fr_nb.get("pulse_probe") or {}).get("all_region_ok") is False,
            rgn_nb,
        )
        rgb_t1 = _synthetic_pulse_rgb(tab_style="capsule", selected_tab=1)
        png_t1 = temp_dir / "synth_pulse_tab1.png"
        q5.write_png_rgb(png_t1, 480, 480, rgb_t1)
        fr_t1 = decode_frame_v10(png_t1)
        tab1_ok, tab1_det = _pulse_tab_ok(fr_t1)
        ck(
            "synthetic PULSE selected tab1 detected (not PULSE) -> tab0 check fails",
            tab1_det.get("pulse_tab_fill_selected") == 1 and not tab1_ok, tab1_det,
        )
        rgb_os = _synthetic_pulse_rgb(out_of_safe=True)
        png_os = temp_dir / "synth_pulse_outsafe.png"
        q5.write_png_rgb(png_os, 480, 480, rgb_os)
        ck("synthetic PULSE out-of-safe ink fails safety", decode_frame_v10(png_os).get("safety_within") is False)
        rgb_pb = _synthetic_pulse_rgb(tab_style="prototype", detail_back="prototype")
        png_pb = temp_dir / "synth_pulse_proto_back.png"
        q5.write_png_rgb(png_pb, 480, 480, rgb_pb)
        fr_pb = decode_frame_v10(png_pb)
        ck(
            "synthetic PULSE prototype back button (no v0.9 chevron strip) accepted by detail back probe",
            int(fr_pb.get("chevron_px") or 0) < 5
            and (fr_pb.get("detail_back_probe") or {}).get("ok") is True and _detail_back_ok(fr_pb),
            {"chev": fr_pb.get("chevron_px"), "probe": fr_pb.get("detail_back_probe")},
        )

        # AGENTS synthetic frames
        for rows, sel, topbar in ((2, 0, "live"), (4, 2, "live"), (3, 1, "demo")):
            rgb = _synthetic_agents_rgb(row_count=rows, selected=sel, topbar=topbar)
            png = temp_dir / f"synth_agents_{rows}_{sel}_{topbar}.png"
            q5.write_png_rgb(png, 480, 480, rgb)
            fr = decode_frame_v10(png)
            ap = fr.get("agents_probe") or {}
            ok_content, det_content = agents_content_ok(ap, rows)
            ck(
                f"synthetic AGENTS {rows} rows selected{sel} {topbar}: state/rows/STOP/selected guess/topbar",
                ok_content and ap.get("state") == "rows" and ap.get("rows_inked") == rows
                and ap.get("stop_present") is True and ap.get("selected_row_guess") == sel
                and fr.get("topbar_mode") == topbar and bool(fr.get("safety_within"))
                and int(fr.get("chevron_px") or 0) >= 5,
                {"agents": ap, "content": det_content, "top": fr.get("topbar_mode")},
            )
        rgb_empty = _synthetic_agents_rgb(row_count=0, topbar="demo")
        png_empty = temp_dir / "synth_agents_empty.png"
        q5.write_png_rgb(png_empty, 480, 480, rgb_empty)
        fr_empty = decode_frame_v10(png_empty)
        ap_empty = fr_empty.get("agents_probe") or {}
        ok_empty0, det_empty0 = agents_content_ok(ap_empty, 0)
        ok_empty1, det_empty1 = agents_content_ok(ap_empty, 1)
        ck(
            "synthetic AGENTS empty state PNG: state empty, rows 0, STOP hidden, count0 ok / count1 fails",
            ap_empty.get("state") == "empty" and ap_empty.get("rows_inked") == 0
            and ap_empty.get("stop_present") is False and ap_empty.get("empty_ink", 0) >= AGENTS_EMPTY_MIN_INK
            and ok_empty0 and not ok_empty1 and fr_empty.get("topbar_mode") == "demo",
            {"agents": ap_empty, "ok0": ok_empty0, "ok1": ok_empty1},
        )
        rgb_agents_bad = _synthetic_agents_rgb(row_count=2, selected=0, out_of_safe=True)
        png_ab = temp_dir / "synth_agents_outsafe.png"
        q5.write_png_rgb(png_ab, 480, 480, rgb_agents_bad)
        ck("synthetic AGENTS out-of-safe ink fails safety", decode_frame_v10(png_ab).get("safety_within") is False)
        ck(
            "region_stats on black frame returns zero ink/peak",
            region_stats(bytes(480 * 480 * 3), 0, 0, 480, 480)["ink"] == 0
            and region_stats(bytes(480 * 480 * 3), 0, 0, 480, 480)["peak"] == 0,
        )
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

    # ---- pcm stats -------------------------------------------------------
    st_sil = pcm_stats(bytes(4000))
    st_tone = pcm_stats(struct.pack("<3h", 1000, -1000, 0) + b"\x00\x00")
    ck(
        "pcm_stats: zero buffer -> all_zero; tone -> nonzero/peak/rms",
        st_sil["bytes"] == 4000 and st_sil["nonzero_bytes"] == 0 and st_sil["peak"] == 0
        and st_tone["bytes"] == 8 and st_tone["nonzero_bytes"] == 4 and st_tone["peak"] == 1000
        and st_tone["sample_alignment_ok"] is True and st_tone["rms"] > 0,
        (st_sil, st_tone),
    )
    ck("pcm_stats odd length flagged", pcm_stats(b"\x01\x02\x03")["sample_alignment_ok"] is False)

    # ---- Snapshot / live helpers ----------------------------------------
    snap = {"master_window_id": "five_hour", "windows": [
        {"id": "five_hour", "role": "primary", "used_pct": 12},
        {"id": "seven_day", "role": "weekly", "used_pct": 41},
        {"id": "extra_monthly", "role": "extra", "used_pct": 24},
    ]}
    win = q8.snapshot_windows(snap)
    ck(
        "snapshot_windows math hero/week/extra via qa_v08",
        win["hero_left"] == 88.0 and win["week_left"] == 59.0 and win["extra_left"] == 76.0,
        win,
    )
    ck(
        "snapshot provenance + live_ring_matches helpers present",
        q8.snapshot_provenance({"provider": "opencode", "source": "official", "raw_source": "opencode_go.usage"}) == []
        and q9.live_ring_matches({"ring_sweep_pct": 66.7}, [65.0])
        and not q9.live_ring_matches({"ring_sweep_pct": 66.7}, [40.0])
        and hasattr(q8, "PushRunner") and hasattr(q9, "RpcClient") and hasattr(q3, "GatewaySession")
        and hasattr(q3, "DeviceDriver"),
    )
    b1 = q9.live_start_blocked({"ok": False, "error": "spawn_failed:missing"}, None, require_tick=False)
    b2 = q9.live_start_blocked({"ok": True}, None, require_tick=True)
    b3 = q9.live_start_blocked({"ok": True}, {"ok": True, "sent": True}, require_tick=True)
    ck(
        "live start blocked semantics (start fail / no tick / ok)",
        b1[0] is True and "spawn_failed" in str(b1[1]) and b2[0] is True
        and "no successful" in str(b2[1]) and b3 == (False, None), (b1, b2, b3),
    )
    ck(
        "final_status semantics: blocked / failed / failed+blocked / completed / gated",
        final_status("not-started", [{"step": "live"}], [], {"blocked": True}) == "blocked"
        and final_status("not-started", [], ["x"], {"blocked": False}) == "failed"
        and final_status("not-started", [], ["voice_capture_probe"], {"blocked": True}) == "failed"
        and final_status("not-started", [], [], {"blocked": False}) == "completed"
        and final_status("skipped-busy", [], [], {}) == "skipped-busy"
        and final_status("expected-unsupported", [], ["version_gate_1_0"], {}) == "expected-unsupported",
    )
    ck(
        "failed_check_names: optional failures excluded unless required",
        failed_check_names({
            "a": {"ok": True},
            "voice_capture_probe": {"ok": False, "optional": True, "required": False},
            "x": {"ok": False, "optional": False},
        }) == ["x"]
        and failed_check_names({
            "voice_capture_probe": {"ok": False, "optional": True, "required": True},
        }) == ["voice_capture_probe"],
    )
    opt_checks: dict[str, Any] = {}
    opt_result: dict[str, Any] = {"warnings": []}
    add_optional_check("voice_capture_probe", False, {"state": "rejected_start"}, opt_checks,
                       _NullLogger(), opt_result["warnings"], required=False)
    ck(
        "add_optional_check failure records ok=False + warning (no fake PASS)",
        opt_checks["voice_capture_probe"]["ok"] is False
        and "optional_check_failed:voice_capture_probe" in opt_result["warnings"]
        and failed_check_names(opt_checks) == [],
    )
    ck(
        "version gate >=1.0 parsing",
        version_ok("1.0.0") and version_ok("1.0") and version_ok("v1.2.3")
        and not version_ok("0.9.9") and not version_ok("0.9.0") and not version_ok(None) and not version_ok("dev"),
    )

    # ---- Cleanup helpers (fake gateway / runner) ------------------------
    cleanup_log: list[str] = []

    class _CleanupGateway:
        def __init__(self, clean: bool) -> None:
            self.clean = clean

        def cleanup(self, **kwargs: Any) -> dict[str, Any]:
            del kwargs
            cleanup_log.append("gateway")
            return {"clean": self.clean, "steps": []}

    class _CleanupRunner:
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
            return {"pid": 1, "killed": not self.leave_open, "method": "fake"}

    cleanup_log.clear()
    b_ok = q9.perform_cleanup(_CleanupGateway(True), _CleanupRunner(), device_id="d", release_owned=True, wait_seconds=0.0, logger=None)
    ck("cleanup runner then gateway: clean -> ok", b_ok["ok"] is True and cleanup_log == ["runner", "gateway"], b_ok)
    b_gw = q9.perform_cleanup(_CleanupGateway(False), _CleanupRunner(), device_id="d", release_owned=True, wait_seconds=0.0, logger=None)
    ck("cleanup gateway not clean -> failed reason", b_gw["ok"] is False and b_gw["reason"] == "gateway_cleanup_not_clean")
    b_open = q9.perform_cleanup(_CleanupGateway(True), _CleanupRunner(proc=object(), leave_open=True), device_id="d", release_owned=True, wait_seconds=0.0, logger=None)
    ck("cleanup runner still open -> failed reason", b_open["ok"] is False and b_open["reason"] == "push_service_not_stopped")
    cleanup_log.clear()
    b_exc = q9.perform_cleanup(_CleanupGateway(True), _CleanupRunner(fail=True), device_id="d", release_owned=True, wait_seconds=0.0, logger=None)
    ck(
        "cleanup runner stop exception still cleans gateway and reports failure",
        cleanup_log == ["runner", "gateway"] and b_exc["ok"] is False and "stop boom" in str(b_exc.get("runner_stop_error")),
        b_exc,
    )

    # ---- CLI defaults / validation --------------------------------------
    args_default = parse_args([])
    ck(
        "CLI defaults match contract (--tag final, v1.0 out root, interval 4, max-ticks 14)",
        args_default.self_test is False and args_default.device is False and args_default.tag == "final"
        and args_default.out is None and args_default.interval == 4.0 and args_default.max_ticks == 14
        and args_default.live_gap_min == 16.2 and args_default.expiry_wait == 16.5
        and args_default.service_timeout == 30.0 and args_default.voice_wait == 1.5
        and args_default.require_voice is False and args_default.force is False
        and args_default.workspace == q3.DEFAULT_WORKSPACE
        and args_default.project == "projects/token_dial" and args_default.device_id == q3.DEFAULT_DEVICE_ID,
        vars(args_default),
    )
    args_custom = parse_args([
        "--self-test", "--device", "--tag", "demo", "--out", "C:/tmp/out", "--device-id", "abc",
        "--workspace", "C:/ws", "--project", "p", "--iris-python", "C:/py.exe", "--iris-script", "C:/iris.py",
        "--interval", "3", "--max-ticks", "12", "--live-gap-min", "17.5", "--expiry-wait", "15",
        "--service-timeout", "25", "--voice-wait", "2", "--require-voice", "--force",
    ])
    ck(
        "CLI custom flags parsed",
        args_custom.self_test is True and args_custom.device is True and args_custom.tag == "demo"
        and Path(args_custom.out) == Path("C:/tmp/out") and args_custom.device_id == "abc"
        and Path(args_custom.workspace) == Path("C:/ws") and args_custom.project == "p"
        and Path(args_custom.iris_python) == Path("C:/py.exe") and Path(args_custom.iris_script) == Path("C:/iris.py")
        and args_custom.interval == 3.0 and args_custom.max_ticks == 12 and args_custom.live_gap_min == 17.5
        and args_custom.expiry_wait == 15.0 and args_custom.service_timeout == 25.0
        and args_custom.voice_wait == 2.0 and args_custom.require_voice is True and args_custom.force is True,
    )
    ck(
        "resolve_out_dir default tag final / tag override / --out override",
        resolve_out_dir(args_default) == DEFAULT_OUT_ROOT / "final"
        and resolve_out_dir(parse_args(["--tag", "nightly"])) == DEFAULT_OUT_ROOT / "nightly"
        and resolve_out_dir(parse_args(["--out", str(temp_root / "x")])) == (temp_root / "x").resolve(),
    )
    ck(
        "validate_args rejects out-of-range values",
        validate_args(args_default) is None
        and validate_args(parse_args(["--interval", "0"])) is not None
        and validate_args(parse_args(["--interval", "15"])) is not None
        and validate_args(parse_args(["--max-ticks", "0"])) is not None
        and validate_args(parse_args(["--live-gap-min", "0"])) is not None
        and validate_args(parse_args(["--expiry-wait", "-1"])) is not None
        and validate_args(parse_args(["--voice-wait", "-0.1"])) is not None
        and validate_args(parse_args(["--voice-wait", "5"])) is not None
        and validate_args(parse_args(["--rpc-timeout", "0"])) is not None
        and validate_args(parse_args(["--action-wait", "-1"])) is not None,
    )

    # ---- Mock device flow (fake driver / RPC / voice / gateway / runner) --
    mock_root = Path(tempfile.mkdtemp(prefix="mock_flow_", dir=str(temp_root)))
    try:
        def run_mock_flow(
            name: str, *, app_version: str = "1.0.0", runner_mode: str = "ok",
            voice_reject: bool = False, force: bool = False, require_voice: bool = False,
        ) -> tuple[dict[str, Any], Path, _MockState]:
            out = mock_root / name
            out.mkdir(parents=True, exist_ok=True)
            cache_dir = mock_root / f"{name}_cache"
            state = _MockState(voice_reject=voice_reject)
            gateway_holder: dict[str, Any] = {}
            driver_holder: dict[str, Any] = {}

            def gateway_factory(*a: Any, **k: Any) -> _FakeGateway:
                del a, k
                gw = _FakeGateway()
                gateway_holder["gw"] = gw
                return gw

            def driver_factory(**k: Any) -> _FakeDriver:
                del k
                drv = _FakeDriver(state, cache_dir=cache_dir, app_version=app_version)
                driver_holder["drv"] = drv
                return drv

            def runner_factory(**k: Any) -> _FakeRunner:
                return _FakeRunner(
                    state, driver=driver_holder["drv"], mode=runner_mode,
                    out_dir=k["out_dir"], log_path=k["log_path"],
                )

            def fake_call(python_exe: str, workspace: Path, env: Mapping[str, str], arguments: list[str], *, timeout: float) -> dict[str, Any]:
                del python_exe, workspace, env, timeout
                return _fake_rpc_response(state, arguments)

            argv = [
                "--device", "--out", str(out), "--live-gap-min", "0.01", "--expiry-wait", "0",
                "--action-wait", "0", "--voice-wait", "0", "--cleanup-wait", "0.1",
                "--gateway-timeout", "1", "--device-timeout", "1",
            ]
            if force:
                argv.append("--force")
            if require_voice:
                argv.append("--require-voice")
            args = parse_args(argv)
            result = run_device(
                args, out, Path("WS"), "projects/token_dial", {"FAKE": "1"}, "PY",
                Path("iris_py"), Path("iris.py"), _NullLogger(),
                rpc_call=fake_call, gateway_factory=gateway_factory,
                driver_factory=driver_factory, runner_factory=runner_factory,
            )
            return result, out, state

        res_ok, out_ok, state_ok = run_mock_flow("ok")
        failed_ok = res_ok.get("failed_checks") or []
        ck(
            "mock flow OK: status completed, ok True, all checks pass, cleanup clean",
            res_ok.get("status") == "completed" and res_ok.get("ok") is True
            and failed_ok == [] and (res_ok.get("failures") or []) == []
            and (res_ok.get("cleanup") or {}).get("clean") is True
            and res_ok.get("checks", {}).get("cleanup_clean_gateway_and_service", {}).get("ok") is True,
            {"status": res_ok.get("status"), "failed": failed_ok, "failures": res_ok.get("failures")},
        )
        sw_right = [e["expected_lens"] for e in (res_ok.get("swipes") or {}).get("right", [])]
        sw_left = [e["expected_lens"] for e in (res_ok.get("swipes") or {}).get("left", [])]
        shot_names = [str(s.get("file")) for s in res_ok.get("screenshots", [])]
        ck(
            "mock flow OK: screenshots/gestures/swipes sequence 0->1->2->0 and 0->2->1->0",
            sw_right == [1, 2, 0] and sw_left == [2, 1, 0]
            and all(n in shot_names for n in (
                "main_demo_v10_initial.png", "agents_v10.png", "agents_live_v10.png",
                "detail_pulse_v10.png", "main_after_pulse_5h.png", "main_after_pulse_wk.png",
                "main_after_pulse_backpill.png", "live_main_v10.png", "live_main_t1_v10.png",
                "after_stop_demo.png", "final_main_demo_v10.png",
            ))
            and len(res_ok.get("gestures") or []) >= 18
            and "agents_row_tap_selects_session" in (res_ok.get("checks") or {}),
            {"right": sw_right, "left": sw_left, "shots": len(shot_names),
             "gestures": len(res_ok.get("gestures") or []),
             "missing": [n for n in (
                 "main_demo_v10_initial.png", "agents_v10.png", "agents_live_v10.png",
                 "detail_pulse_v10.png", "main_after_pulse_5h.png", "main_after_pulse_wk.png",
                 "main_after_pulse_backpill.png", "live_main_v10.png", "live_main_t1_v10.png",
                 "after_stop_demo.png", "final_main_demo_v10.png",
             ) if n not in shot_names]},
        )
        vc_ok = res_ok.get("voice_capture") or {}
        ck(
            "mock flow OK: voice capture 4096B nonzero, state=1 clear confirmed, cancel probe ok",
            vc_ok.get("state") == "ok" and vc_ok.get("bytes") == 4096
            and vc_ok.get("nonzero_bytes") == 4096 and vc_ok.get("peak") == 0x2211
            and vc_ok.get("chunks") == 2 and vc_ok.get("clip_cleared_after_status") is True
            and vc_ok.get("status_clear_sent") is True and vc_ok.get("status_idle_sent") is True
            and (vc_ok.get("cancel_probe") or {}).get("ok") is True
            and res_ok.get("checks", {}).get("voice_capture_probe", {}).get("ok") is True
            and res_ok.get("checks", {}).get("voice_cancel_probe", {}).get("ok") is True,
            {k: vc_ok.get(k) for k in ("state", "bytes", "nonzero_bytes", "peak", "chunks", "clip_cleared_after_status")},
        )
        ck(
            "mock flow OK: AGP1 poll + agents rows/STOP + live agents screen exercised",
            res_ok.get("checks", {}).get("rpc_agent_poll_agp1", {}).get("ok") is True
            and res_ok.get("checks", {}).get("agents_demo_content_matches_poll", {}).get("ok") is True
            and res_ok.get("checks", {}).get("live_agents_content_matches_poll", {}).get("ok") is True
            and (res_ok.get("live") or {}).get("rounds_ok", 0) >= 2
            and bool((res_ok.get("live") or {}).get("gap_seconds", 0) >= 0.01)
            and res_ok.get("checks", {}).get("live_continuous_gt_16s", {}).get("ok") is True,
            {"agent_poll": (res_ok.get("agent_poll") or {}).get("initial", {}).get("fields"),
             "live_gap": (res_ok.get("live") or {}).get("gap_seconds")},
        )
        write_summary(out_ok, res_ok)
        summary_text = (out_ok / "summary.md").read_text(encoding="utf-8")
        ck(
            "mock flow OK: device_matrix.json + summary.md written with v1.0 sections",
            (out_ok / "device_matrix.json").is_file() and "Token Dial v1.0 QA" in summary_text
            and "Voice capture" in summary_text and "Swipe direction sequence" in summary_text
            and "415653310101000000000000" in summary_text
            and "main_demo_v10_initial.png" in summary_text,
            {
                "matrix": (out_ok / "device_matrix.json").is_file(),
                "title": "Token Dial v1.0 QA" in summary_text,
                "voice_sec": "Voice capture" in summary_text,
                "swipe_sec": "Swipe direction sequence" in summary_text,
                "avs1_hex": "415653310101000000000000" in summary_text,
                "shot": "main_demo_v10_initial.png" in summary_text,
                "len": len(summary_text),
            },
        )

        # Blocked live variant
        res_blk, _out_blk, _state_blk = run_mock_flow("blocked", runner_mode="start_fail")
        ck(
            "mock flow live start_fail -> blocked (not PASS), failure recorded, cleanup still clean",
            res_blk.get("status") == "blocked" and res_blk.get("ok") is False
            and (res_blk.get("live") or {}).get("blocked") is True
            and any("live blocked" in str(f.get("detail")) for f in (res_blk.get("failures") or []))
            and res_blk.get("checks", {}).get("cleanup_clean_gateway_and_service", {}).get("ok") is True,
            {"status": res_blk.get("status"), "live": res_blk.get("live"), "failures": res_blk.get("failures")},
        )

        # Voice optional failure variant (start rejected 0x01)
        res_vo, _out_vo, _state_vo = run_mock_flow("voice_reject", voice_reject=True)
        vc_bad = res_vo.get("voice_capture") or {}
        ck(
            "mock flow voice rejected 0x01: optional check ok=False + warning, status still completed",
            res_vo.get("status") == "completed" and res_vo.get("ok") is True
            and vc_bad.get("state") == "rejected_start" and vc_bad.get("ok") is False
            and res_vo.get("checks", {}).get("voice_capture_probe", {}).get("ok") is False
            and res_vo.get("checks", {}).get("voice_capture_probe", {}).get("optional") is True
            and "optional_check_failed:voice_capture_probe" in (res_vo.get("warnings") or [])
            and "voice_capture_probe" not in (res_vo.get("failed_checks") or []),
            {"status": res_vo.get("status"), "voice": vc_bad.get("state"), "warnings": res_vo.get("warnings")},
        )

        # --require-voice turns the same rejection into a failed check
        res_rv, _out_rv, _state_rv = run_mock_flow("voice_required", voice_reject=True, require_voice=True)
        ck(
            "mock flow --require-voice rejection -> status failed, voice_capture_probe in failed_checks",
            res_rv.get("status") == "failed" and res_rv.get("ok") is False
            and "voice_capture_probe" in (res_rv.get("failed_checks") or [])
            and res_rv.get("checks", {}).get("voice_capture_probe", {}).get("required") is True,
            {"status": res_rv.get("status"), "failed": res_rv.get("failed_checks")},
        )

        # Version gate variant (0.9.0 unsupported without --force)
        res_ver, _out_ver, _state_ver = run_mock_flow("version_gate", app_version="0.9.0")
        ck(
            "mock flow version gate: 0.9.0 -> expected-unsupported, version_gate_1_0 fail, no live run",
            res_ver.get("status") == "expected-unsupported" and res_ver.get("ok") is False
            and res_ver.get("checks", {}).get("version_gate_1_0", {}).get("ok") is False
            and (res_ver.get("live") or {}) == {}
            and res_ver.get("checks", {}).get("cleanup_clean_gateway_and_service", {}).get("ok") is True,
            {"status": res_ver.get("status"), "failed": res_ver.get("failed_checks")},
        )
    finally:
        shutil.rmtree(mock_root, ignore_errors=True)

    print(f"\n{'[OK]' if not failures else '[FAIL]'} self-test: {count - len(failures)}/{count} passed")
    return 0 if not failures else 1


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Token Dial v1.0 QA harness (PULSE parity / AGENTS deck / voice RPC / swipe fix / LIVE)",
    )
    ap.add_argument("--self-test", action="store_true", help="Run offline logic self-test and exit")
    ap.add_argument("--device", action="store_true", help="Run device QA (default mode)")
    ap.add_argument("--tag", default="final", help="Output subdirectory under evidence/firmware/v1.0/")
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
    ap.add_argument("--voice-wait", type=float, default=1.5,
                    help="Recording seconds between VOICE_CMD start/stop (0..4, default 1.5)")
    ap.add_argument("--require-voice", action="store_true",
                    help="Treat voice_capture_probe / voice_cancel_probe failures as hard failures")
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
    if not (0.0 <= float(args.voice_wait) <= 4.0):
        return "--voice-wait must be >=0 and <=4 (5s clips auto-freeze; stop would be rejected)"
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
        logger.info(f"Token Dial v1.0 QA v{VERSION} -> {out}")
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
            "require_voice": bool(args.require_voice),
            "voice_wait": float(args.voice_wait),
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
            f"v1.0 QA finished: status={result.get('status')} ok={result.get('ok')} "
            f"checks={sum(1 for item in (result.get('checks') or {}).values() if item.get('ok'))}/"
            f"{len(result.get('checks') or {})} screenshots={len(result.get('screenshots') or [])} "
            f"rpc_calls={len(result.get('rpc_calls') or [])} warnings={len(result.get('warnings') or [])}"
        )
        return 0 if result.get("ok") else 1
    finally:
        logger.close()


if __name__ == "__main__":
    raise SystemExit(main())
