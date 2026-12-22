"""Token Dial v1.0 Agent Deck wire protocol codecs (stdlib only).

Implements the exact host<->device binary payloads defined by the v1.0
contract for RPC service ``0x2001``:

  * method 5 ``AGENT_SYNC``: complete ``AGS1`` snapshot (<= 4000 bytes).
    ESP-Iris Gateway raw RPC accepts at most 1024 request bytes, so larger
    snapshots are sent as ordered ``AGC1`` chunks (<= 1024 bytes each) and
    reassembled by the device before the AGS1 snapshot is validated/applied.
  * method 6 ``AGENT_POLL``: ``AGP1`` (fixed 32 bytes)
  * method 7 ``VOICE_CHUNK`` response: ``AUD1`` (8 byte header + <= 3500 PCM)
  * method 8 ``VOICE_STATUS``: ``AVS1`` (12 byte header + optional 1bpp strip)

All values are little-endian. Fixed error codes only; no payload contents or
credentials are ever included in exceptions.
"""

from __future__ import annotations

import math
import re
from typing import Any, Callable, Iterable, Mapping, Sequence

AGENT_SERVICE_ID = 0x2001
AGENT_METHOD_SYNC = 5
AGENT_METHOD_POLL = 6
AGENT_METHOD_VOICE_CHUNK = 7
AGENT_METHOD_VOICE_STATUS = 8
AGENT_METHOD_VOICE_CMD = 9

AGS1_MAGIC = b"AGS1"
AGP1_MAGIC = b"AGP1"
AVS1_MAGIC = b"AVS1"
AUD1_MAGIC = b"AUD1"
AGENT_PROTOCOL_VERSION = 1

AGENT_MAX_SESSIONS = 4
AGENT_MAX_TOTAL_BYTES = 4000  # ESP-Iris device AV_AGENT_MAX_SYNC_SIZE
AGENT_MAX_TITLE_W = 320
AGENT_MAX_TITLE_H = 20
AGENT_RENDER_TITLE_W = 320
AGENT_RENDER_TITLE_H = 20
# ESP-Iris Gateway DeviceSession.rpc rejects payloads over 1024 bytes.
AGENT_RPC_MAX_BYTES = 1024
AGENT_SYNC_CHUNK_MAGIC = b"AGC1"
AGENT_SYNC_CHUNK_HEADER_SIZE = 12
AGENT_SYNC_CHUNK_DATA_MAX = AGENT_RPC_MAX_BYTES - AGENT_SYNC_CHUNK_HEADER_SIZE
ENTRY_SIZE = 16
AGS1_HEADER_SIZE = 16
AGS1_MAX_PAYLOAD = AGENT_MAX_TOTAL_BYTES
AGP1_SIZE = 32
AVS1_HEADER_SIZE = 12
AUD1_HEADER_SIZE = 8
AUD1_MAX_CHUNK = 3500

AGENT_FLAG_HOST_LIVE = 0x0001
AGENT_FLAG_DEMO = 0x0002

VOICE_STATE_IDLE = 0
VOICE_STATE_TRANSCRIBING = 1
VOICE_STATE_SENDING = 2
VOICE_STATE_SENT = 3
VOICE_STATE_ERROR = 4
VOICE_REPLY_ACCEPTED = 0x00
VOICE_REPLY_REJECTED = 0x01

VOICE_STATUS_CLEAR_CLIP = frozenset({VOICE_STATE_IDLE, VOICE_STATE_TRANSCRIBING})

STATUS_IDLE = 0
STATUS_RUNNING = 1
STATUS_ATTENTION = 2
STATUS_ERROR = 3

_STATUS_TO_CODE = {
    "idle": STATUS_IDLE,
    "running": STATUS_RUNNING,
    "attention": STATUS_ATTENTION,
    "error": STATUS_ERROR,
}
_STATUS_RANK = {
    "running": 0,
}

_CODE_RE = re.compile(r"^[a-z0-9_]{1,48}$")


class ProtocolError(ValueError):
    """Fixed-code protocol packing/parsing error."""

    def __init__(self, code: str = "invalid_protocol") -> None:
        self.code = code if isinstance(code, str) and _CODE_RE.match(code) else "invalid_protocol"
        super().__init__(self.code)


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _require_uint(value: Any, bits: int, code: str) -> int:
    if not _is_int(value) or value < 0 or value > (1 << bits) - 1:
        raise ProtocolError(code)
    return int(value)


def _clean_text(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    cleaned = " ".join(value.replace("\x00", " ").split())
    return cleaned


def _int_or_zero(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    if not math.isfinite(value):
        return 0
    return max(0, int(value))


def _clamp_byte(value: Any) -> int:
    return max(0, min(255, _int_or_zero(value)))


def normalize_agent_session(raw: Any) -> dict[str, Any] | None:
    """Normalize one session mapping into the worker/sync shape.

    Accepts both ``OpenCodeSessions.list_sessions`` output and raw/partial
    mappings (missing fields default safely). Returns ``None`` for non-maps
    or entries without a usable string id.
    """
    if not isinstance(raw, Mapping):
        return None
    session_id = raw.get("id")
    if not isinstance(session_id, str) or not session_id.strip():
        return None
    session_id = session_id.strip()
    if len(session_id) > 128 or any(ord(ch) < 0x20 for ch in session_id):
        return None
    parent_id = raw.get("parent_id")
    if parent_id is None:
        parent_id = raw.get("parentID")
    if isinstance(parent_id, str):
        parent_id = parent_id.strip() or None
    else:
        parent_id = None
    status = raw.get("status")
    if not isinstance(status, str):
        status = "idle"
    status = status.strip().lower()
    if status not in _STATUS_TO_CODE:
        status = "idle"
    updated_ms = raw.get("updated_ms")
    if updated_ms is None:
        time_map = raw.get("time")
        if isinstance(time_map, Mapping):
            updated_ms = time_map.get("updated")
    model = raw.get("model")
    if isinstance(model, Mapping):
        provider = model.get("providerID") or model.get("provider_id") or ""
        model_id = model.get("id") or ""
        variant = model.get("variant") or ""
        if isinstance(provider, str) and isinstance(model_id, str) and provider and model_id:
            model_text = f"{provider}/{model_id}"
            if isinstance(variant, str) and variant:
                model_text += f"#{variant}"
        else:
            model_text = str(model_id or provider or "")
    elif isinstance(model, str):
        model_text = model
    else:
        model_text = ""
    directory = raw.get("directory")
    if not isinstance(directory, str):
        location = raw.get("location")
        if isinstance(location, Mapping):
            directory = location.get("directory")
    if not isinstance(directory, str):
        directory = ""
    return {
        "id": session_id,
        "title": _clean_text(raw.get("title"))[:300],
        "parent_id": parent_id,
        "status": status,
        "agent": raw.get("agent") if isinstance(raw.get("agent"), str) else "",
        "model": model_text,
        "updated_ms": _int_or_zero(updated_ms),
        "directory": directory,
        "children_running": _clamp_byte(raw.get("children_running")),
        "children_total": _clamp_byte(raw.get("children_total")),
    }


def select_agent_sessions(
    sessions: Iterable[Mapping[str, Any]] | None,
    max_count: int = AGENT_MAX_SESSIONS,
) -> list[dict[str, Any]]:
    """Pick top-level sessions: running first, then updated_ms descending."""
    if not isinstance(max_count, int) or isinstance(max_count, bool):
        max_count = AGENT_MAX_SESSIONS
    max_count = max(0, min(AGENT_MAX_SESSIONS, max_count))
    if sessions is None:
        return []
    roots: list[dict[str, Any]] = []
    for raw in sessions:
        item = normalize_agent_session(raw)
        if item is None or item["parent_id"]:
            continue
        roots.append(item)
    roots.sort(
        key=lambda s: (
            _STATUS_RANK.get(s["status"], 1),
            -int(s["updated_ms"]),
            s["id"],
        )
    )
    return roots[:max_count]


def _normalize_strip(
    strip: Any, max_w: int = AGENT_MAX_TITLE_W, max_h: int = AGENT_MAX_TITLE_H
) -> tuple[int, int, bytes] | None:
    if strip is None:
        return None
    if not isinstance(strip, (tuple, list)) or len(strip) != 3:
        return None
    width, height, data = strip
    if not _is_int(width) or not _is_int(height):
        return None
    if width <= 0 or height <= 0 or width > max_w or height > max_h:
        return None
    if not isinstance(data, (bytes, bytearray, memoryview)):
        return None
    payload = bytes(data)
    expected = ((width + 7) // 8) * height
    if len(payload) != expected:
        return None
    return width, height, payload


def _call_renderer(
    renderer: Callable[..., Any] | None, title: str
) -> tuple[int, int, bytes] | None:
    if not title:
        return None
    if renderer is None:
        try:
            from .opencode_agents import render_title_strip
        except Exception:
            return None
        renderer = render_title_strip
    if not callable(renderer):
        return None
    try:
        try:
            result = renderer(title, max_w=AGENT_RENDER_TITLE_W, h=AGENT_RENDER_TITLE_H)
        except TypeError:
            result = renderer(title)
    except Exception:
        return None
    return _normalize_strip(result)


# ---------------------------------------------------------------------------
# AGS1 (method 5 AGENT_SYNC)
# ---------------------------------------------------------------------------


def _entry_header(
    status_code: int,
    children_running: int,
    children_total: int,
    updated_unix: int,
    strip: tuple[int, int, bytes] | None,
) -> bytes:
    eflags = 0x01 if strip is not None else 0x00
    width = strip[0] if strip is not None else 0
    height = strip[1] if strip is not None else 0
    return (
        bytes(
            (
                status_code & 0xFF,
                eflags,
                children_running & 0xFF,
                children_total & 0xFF,
            )
        )
        + updated_unix.to_bytes(4, "little")
        + width.to_bytes(2, "little")
        + height.to_bytes(2, "little")
        + b"\x00\x00\x00\x00"
    )


def pack_agent_sync(
    sessions: Sequence[Mapping[str, Any]] | None,
    sync_seq: int,
    updated_unix: int,
    renderer: Callable[..., Any] | None = None,
    *,
    demo: bool = False,
) -> bytes:
    """Pack up to four top-level sessions into an exact ``AGS1`` payload."""
    seq = _require_uint(sync_seq, 32, "invalid_sync_seq")
    if seq < 1:
        raise ProtocolError("invalid_sync_seq")
    updated = _require_uint(updated_unix, 32, "invalid_updated_unix")

    selected = select_agent_sessions(sessions, AGENT_MAX_SESSIONS)
    entries: list[dict[str, Any]] = []
    for item in selected:
        title = item.get("title", "")
        strip = _call_renderer(renderer, title)
        entries.append(
            {
                "status_code": _STATUS_TO_CODE.get(item.get("status", "idle"), STATUS_IDLE),
                "children_running": _clamp_byte(item.get("children_running")),
                "children_total": _clamp_byte(item.get("children_total")),
                "updated_unix": min(0xFFFFFFFF, max(0, int(item.get("updated_ms", 0)) // 1000)),
                "strip": strip,
            }
        )

    def assemble() -> bytes:
        flags = AGENT_FLAG_HOST_LIVE | (AGENT_FLAG_DEMO if demo else 0)
        header = (
            AGS1_MAGIC
            + bytes((AGENT_PROTOCOL_VERSION, len(entries), flags, 0))
            + seq.to_bytes(4, "little")
            + updated.to_bytes(4, "little")
        )
        headers = []
        bitmaps = []
        for entry in entries:
            strip = entry["strip"]
            headers.append(
                _entry_header(
                    entry["status_code"],
                    entry["children_running"],
                    entry["children_total"],
                    entry["updated_unix"],
                    strip,
                )
            )
            if strip is not None:
                bitmaps.append(strip[2])
        return header + b"".join(headers) + b"".join(bitmaps)

    payload = assemble()
    while len(payload) > AGENT_MAX_TOTAL_BYTES:
        dropped = False
        for index in range(len(entries) - 1, -1, -1):
            if entries[index]["strip"] is not None:
                entries[index]["strip"] = None
                dropped = True
                break
        if not dropped:
            raise ProtocolError("ags1_too_large")
        payload = assemble()
    return payload


def split_sync_request(
    payload: Any, max_rpc_bytes: int = AGENT_RPC_MAX_BYTES
) -> list[bytes]:
    """Return one or more method-5 RPC payloads for a complete AGS1 packet.

    A snapshot that fits in ``max_rpc_bytes`` (the Gateway limit is 1024) is
    sent as one raw AGS1 request. Larger snapshots are split into ordered
    ``AGC1`` chunks:

      0..3  "AGC1"; 4 version=1; 5 reserved=0;
      6..7  total AGS1 length u16 LE;
      8..9  chunk offset u16 LE;
      10..11 reserved=0;
      12..  chunk bytes (<= max_rpc_bytes - 12).
    """
    if not isinstance(payload, (bytes, bytearray, memoryview)):
        raise ProtocolError("invalid_sync_payload")
    raw = bytes(payload)
    if not raw or len(raw) > AGENT_MAX_TOTAL_BYTES:
        raise ProtocolError("invalid_sync_payload")
    if not _is_int(max_rpc_bytes) or not (
        AGENT_SYNC_CHUNK_HEADER_SIZE + 1 <= max_rpc_bytes <= 0xFFFF
    ):
        raise ProtocolError("invalid_max_rpc_bytes")
    if len(raw) <= max_rpc_bytes:
        return [raw]
    data_max = max_rpc_bytes - AGENT_SYNC_CHUNK_HEADER_SIZE
    if len(raw) > 0xFFFF:
        raise ProtocolError("ags1_too_large")
    chunks: list[bytes] = []
    for offset in range(0, len(raw), data_max):
        part = raw[offset : offset + data_max]
        header = (
            AGENT_SYNC_CHUNK_MAGIC
            + bytes((AGENT_PROTOCOL_VERSION, 0))
            + len(raw).to_bytes(2, "little")
            + offset.to_bytes(2, "little")
            + b"\x00\x00"
        )
        chunks.append(header + part)
    return chunks


# ---------------------------------------------------------------------------
# AGP1 (method 6 AGENT_POLL, fixed 32 bytes)
# ---------------------------------------------------------------------------


def _parse_u32(payload: bytes, offset: int) -> int:
    return int.from_bytes(payload[offset : offset + 4], "little")


def parse_poll(payload: Any) -> dict[str, Any]:
    """Parse a 32-byte ``AGP1`` device poll response."""
    if not isinstance(payload, (bytes, bytearray, memoryview)):
        raise ProtocolError("invalid_poll_type")
    raw = bytes(payload)
    if len(raw) != AGP1_SIZE:
        raise ProtocolError("invalid_poll_size")
    if raw[0:4] != AGP1_MAGIC:
        raise ProtocolError("invalid_poll_magic")
    version = raw[4]
    if version != AGENT_PROTOCOL_VERSION:
        raise ProtocolError("invalid_poll_version")
    voice_flags = raw[5]
    selected_index = raw[6]
    count = raw[7]
    if count > AGENT_MAX_SESSIONS:
        raise ProtocolError("invalid_poll_count")
    if not (selected_index == 0xFF or selected_index <= 3):
        raise ProtocolError("invalid_poll_selected")
    if raw[18] != 0 or raw[19] != 0 or raw[28] != 0 or raw[29] != 0 or raw[30] != 0 or raw[31] != 0:
        raise ProtocolError("invalid_poll_reserved")
    return {
        "version": version,
        "voice_flags": voice_flags,
        "recording": bool(voice_flags & 0x01),
        "clip_ready": bool(voice_flags & 0x02),
        "fetching": bool(voice_flags & 0x04),
        "selected_index": selected_index,
        "count": count,
        "last_sync_seq": _parse_u32(raw, 8),
        "action_seq": _parse_u32(raw, 12),
        "action_code": raw[16],
        "action_index": raw[17],
        "voice_len": _parse_u32(raw, 20),
        "voice_seq": _parse_u32(raw, 24),
    }


def build_poll(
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
) -> bytes:
    """Build a 32-byte ``AGP1`` payload (device/test helper)."""
    vf = _require_uint(voice_flags, 8, "invalid_voice_flags")
    sel = _require_uint(selected_index, 8, "invalid_selected")
    if not (sel == 0xFF or sel <= 3):
        raise ProtocolError("invalid_selected")
    cnt = _require_uint(count, 8, "invalid_count")
    if cnt > AGENT_MAX_SESSIONS:
        raise ProtocolError("invalid_count")
    lss = _require_uint(last_sync_seq, 32, "invalid_sync_seq")
    aseq = _require_uint(action_seq, 32, "invalid_action_seq")
    acode = _require_uint(action_code, 8, "invalid_action_code")
    aidx = _require_uint(action_index, 8, "invalid_action_index")
    vlen = _require_uint(voice_len, 32, "invalid_voice_len")
    vseq = _require_uint(voice_seq, 32, "invalid_voice_seq")
    return (
        AGP1_MAGIC
        + bytes((AGENT_PROTOCOL_VERSION, vf, sel, cnt))
        + lss.to_bytes(4, "little")
        + aseq.to_bytes(4, "little")
        + bytes((acode, aidx, 0, 0))
        + vlen.to_bytes(4, "little")
        + vseq.to_bytes(4, "little")
        + b"\x00\x00\x00\x00"
    )


# ---------------------------------------------------------------------------
# AVS1 (method 8 VOICE_STATUS push)
# ---------------------------------------------------------------------------


def build_voice_status(state: int, strip: Any = None) -> bytes:
    """Build an ``AVS1`` payload for voice state 0..4 with optional strip."""
    if not _is_int(state) or state < VOICE_STATE_IDLE or state > VOICE_STATE_ERROR:
        raise ProtocolError("invalid_voice_state")
    valid_strip = _normalize_strip(strip, AGENT_MAX_TITLE_W, AGENT_MAX_TITLE_H)
    flags = 0x01 if valid_strip is not None else 0x00
    width = valid_strip[0] if valid_strip is not None else 0
    height = valid_strip[1] if valid_strip is not None else 0
    header = (
        AVS1_MAGIC
        + bytes((AGENT_PROTOCOL_VERSION, state, flags, 0))
        + width.to_bytes(2, "little")
        + height.to_bytes(2, "little")
    )
    bitmap = valid_strip[2] if valid_strip is not None else b""
    if len(header) + len(bitmap) > AGENT_MAX_TOTAL_BYTES:
        raise ProtocolError("avs1_too_large")
    return header + bitmap


# ---------------------------------------------------------------------------
# AUD1 (method 7 VOICE_CHUNK response)
# ---------------------------------------------------------------------------


def parse_voice_chunk(payload: Any) -> tuple[bytes, str | None]:
    """Parse an ``AUD1`` chunk response -> ``(pcm_bytes, error_code|None)``."""
    if not isinstance(payload, (bytes, bytearray, memoryview)):
        return b"", "invalid_chunk"
    raw = bytes(payload)
    if len(raw) < AUD1_HEADER_SIZE:
        return b"", "invalid_length"
    if raw[0:4] != AUD1_MAGIC:
        return b"", "invalid_magic"
    if raw[4] != AGENT_PROTOCOL_VERSION:
        return b"", "invalid_version"
    status = raw[5]
    length = raw[6] | (raw[7] << 8)
    if length > AUD1_MAX_CHUNK:
        return b"", "chunk_too_large"
    if len(raw) != AUD1_HEADER_SIZE + length:
        return b"", "length_mismatch"
    if status == 0:
        return raw[AUD1_HEADER_SIZE : AUD1_HEADER_SIZE + length], None
    if status == 1:
        return b"", "unavailable"
    if status == 2:
        return b"", "error"
    return b"", "invalid_status"


def build_voice_chunk(data: bytes, status: int = 0) -> bytes:
    """Build an ``AUD1`` payload (device/test helper)."""
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise ProtocolError("invalid_chunk_data")
    raw = bytes(data)
    if len(raw) > AUD1_MAX_CHUNK:
        raise ProtocolError("chunk_too_large")
    if not _is_int(status) or status < 0 or status > 255:
        raise ProtocolError("invalid_chunk_status")
    return (
        AUD1_MAGIC
        + bytes((AGENT_PROTOCOL_VERSION, status))
        + len(raw).to_bytes(2, "little")
        + (raw if status == 0 else b"")
    )


__all__ = [
    "AGENT_SERVICE_ID",
    "AGENT_METHOD_SYNC",
    "AGENT_METHOD_POLL",
    "AGENT_METHOD_VOICE_CHUNK",
    "AGENT_METHOD_VOICE_STATUS",
    "AGENT_METHOD_VOICE_CMD",
    "AGS1_MAGIC",
    "AGP1_MAGIC",
    "AVS1_MAGIC",
    "AUD1_MAGIC",
    "AGENT_PROTOCOL_VERSION",
    "AGENT_MAX_SESSIONS",
    "AGENT_MAX_TOTAL_BYTES",
    "AGENT_MAX_TITLE_W",
    "AGENT_MAX_TITLE_H",
    "AGENT_RPC_MAX_BYTES",
    "AGENT_SYNC_CHUNK_MAGIC",
    "AGENT_SYNC_CHUNK_HEADER_SIZE",
    "AGENT_SYNC_CHUNK_DATA_MAX",
    "ENTRY_SIZE",
    "AGS1_HEADER_SIZE",
    "AGS1_MAX_PAYLOAD",
    "AGP1_SIZE",
    "AVS1_HEADER_SIZE",
    "AUD1_HEADER_SIZE",
    "AUD1_MAX_CHUNK",
    "AGENT_FLAG_HOST_LIVE",
    "AGENT_FLAG_DEMO",
    "VOICE_STATE_IDLE",
    "VOICE_STATE_TRANSCRIBING",
    "VOICE_STATE_SENDING",
    "VOICE_STATE_SENT",
    "VOICE_STATE_ERROR",
    "VOICE_REPLY_ACCEPTED",
    "VOICE_REPLY_REJECTED",
    "STATUS_IDLE",
    "STATUS_RUNNING",
    "STATUS_ATTENTION",
    "STATUS_ERROR",
    "ProtocolError",
    "normalize_agent_session",
    "select_agent_sessions",
    "pack_agent_sync",
    "split_sync_request",
    "parse_poll",
    "build_poll",
    "build_voice_status",
    "parse_voice_chunk",
    "build_voice_chunk",
]
