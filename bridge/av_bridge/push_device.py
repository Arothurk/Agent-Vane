"""Token Dial v0.6 Host -> device live snapshot pusher (64-byte ``AVL1``).

Packs a normalized schema-v2 snapshot (``mock/schema.json``) into the exact
``av_live_packet_t`` little-endian 64-byte packet defined by
``components/app_game_runtime/av_live.h`` and sends it to the device through
the official workspace CLI as an ESP-Iris raw RPC:

    python <workspace>/mosaico.py iris rpc 0x2001 1 \\
        --payload-hex <128 hex chars> --project projects/token_dial --json

Standard library only. No network access of its own, no credential access or
logging, no firmware changes. ``--dry-run`` never invokes the CLI.

Packet layout (little-endian, 64 bytes; offsets match ``av_live.h``):

    0   magic[4]            "AVL1"
    4   uint16 version      1
    6   uint8 provider      0 claude_code, 1 codex, 2 opencode
    7   uint8 phase         state -> 0..6 / 8 (7 unpaired is device-local)
    8   int16 hero_left_pct -1 (no data) or 0..100
    10  int16 week_left_pct 0..100 (0 when no weekly window)
    12  int16 eta_minutes   -1 (none) or >= 0
    14  int16 overage_pct   0..100
    16  int16 age_minutes   0 (device derives live age from its own tick)
    18  uint16 flags        bit0=1 snapshot-live; bit1=0x0002 LOCAL_SECOND marker;
                           bits2..10=(sec>>8)&0x1FF when marker set; bits11..15=0
    20  int32 reset_seconds master resets_at - observed_at, >= 0
    24  uint8 battery_soc   0..100 (default 82)
    25  uint8 reserved0     0 (v1.0: sec&0xFF when flags bit1 marker is set)
    26  char reset_clock[8] local "HH:MM" (or "--:--"), NUL padded
    34  char week_reset_clock[16] weekly countdown "3d03h" (or "--:--"), NUL padded
    50  uint32 sequence
    54  uint32 observed_unix
    58  uint8 reserved[6]   v0.8 extension (legacy v0.6 packets = all zero):
        58  extra_left_pct   0..100 or 0xFF = no 30D/extra window
        59  ext marker       0x80 = new layout (old packets 0x00 / other)
        60  extra_reset_hours u16 little-endian (floor hours, 0 when no extra)
        62  week_reset_hours  u16 little-endian (floor hours, 0 when unknown)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import struct
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

try:  # package import (python -m av_bridge.push_device / tests)
    from . import adapters as adapters_mod
    from . import snapshot as snapshot_mod
    from .device_gate import quiet_lock_path, wait_quiet_window
except ImportError:  # pragma: no cover - direct script execution fallback
    import adapters as adapters_mod  # type: ignore[no-redef]
    import snapshot as snapshot_mod  # type: ignore[no-redef]
    from device_gate import quiet_lock_path, wait_quiet_window  # type: ignore[no-redef]

PACKET_SIZE = 64
MAGIC = b"AVL1"
PACKET_VERSION = 1
FLAG_SNAPSHOT_LIVE = 0x0001
FLAG_LOCAL_SECOND = 0x0002
LOCAL_SECOND_HIGH_SHIFT = 2
LOCAL_SECOND_HIGH_MASK = 0x1FF
FLAGS_RESERVED_HIGH_MASK = 0xF800  # bits 11..15 must stay 0
MAX_LOCAL_SECOND_OF_DAY = 86399
DEFAULT_BATTERY_SOC = 82
DEFAULT_UTC_OFFSET_MINUTES = 480
RESERVED_EXT_MARKER = 0x80
RESERVED_EXTRA_NONE = 0xFF
MAX_RESET_HOURS = 0xFFFF
DEFAULT_PROJECT = "projects/token_dial"
DEFAULT_INTERVAL_S = 2.0
DEFAULT_RPC_TIMEOUT_S = 20.0
DEFAULT_RECONCILE_TIMEOUT_S = 30.0

SERVICE_ID = "0x2001"
METHOD_ID = "1"
AV_LIVE_SERVICE_ID = 0x2001
AV_LIVE_METHOD_ID = 1
AV_LIVE_STALE_TICKS = 450  # 15 s at 30 Hz

PROVIDER_TO_CODE: dict[str, int] = {
    "claude_code": 0,
    "codex": 1,
    "opencode": 2,
}
STATE_TO_PHASE: dict[str, int] = {
    "normal": 0,
    "pace": 1,
    "warn80": 2,
    "crit95": 3,
    "over": 4,
    "stale": 5,
    "offline": 6,
    "demo": 8,
}

_SAMPLE_FILENAMES: dict[str, tuple[str, ...]] = {
    "claude": ("snapshot_claude_normal.json",),
    "codex": ("snapshot_codex_normal.json", "snapshot_codex_pace.json"),
    "opencode": ("snapshot_opencode_normal.json",),
}
_WEEKDAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")

DEFAULT_OUT_DIR = adapters_mod.DEFAULT_OUT_DIR  # bridge/out next to package parent
MOCK_DIR = snapshot_mod.MOCK_DIR

# Little-endian, packed (no alignment padding); total 64 bytes.
_PACKET_STRUCT = struct.Struct("<4sHBBhhhhhHiBB8s16sII6s")
if _PACKET_STRUCT.size != PACKET_SIZE:  # pragma: no cover - import-time invariant
    raise AssertionError("AVL1 packet struct must be exactly 64 bytes")

_REQUIRED_SNAPSHOT_FIELDS = (
    "schema_version",
    "protocol_version",
    "snapshot_id",
    "sequence",
    "state",
    "provider",
    "agent_label",
    "source_id",
    "source",
    "raw_source",
    "observed_at",
    "expires_at",
    "utc_offset_minutes",
    "clock_trust",
    "master_window_id",
    "overage_pct",
    "windows",
    "pace",
    "ledger",
    "bridge",
)
_WINDOW_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_WINDOW_LABEL_RE = re.compile(r"^[A-Z0-9]{1,8}$")


def _default_workspace() -> Path:
    env = os.environ.get("MOSAICO_WORKSPACE")
    if env:
        return Path(env).expanduser()
    # token_dial/bridge/av_bridge/push_device.py -> Mosaico/agent_vane_ws
    return Path(__file__).resolve().parents[3] / "agent_vane_ws"


DEFAULT_WORKSPACE = _default_workspace()


class PacketValueError(ValueError):
    """Fixed-code pack/load error (never echoes payload contents)."""


@dataclass(frozen=True)
class LoadedSnapshot:
    """Result of :func:`load_live_snapshot`; marks fixture/sample fallback."""

    snapshot: dict[str, Any]
    source: str
    path: Path
    sample: bool
    origin: str  # "out" | "input_dir" | "file" | "mock"

    @property
    def demo_marked(self) -> bool:
        return _is_demo_snapshot(self.snapshot)


# ---------------------------------------------------------------------------
# Numeric / time helpers
# ---------------------------------------------------------------------------


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _clamp_int(value: float, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, int(round(value))))


def _observed_datetime(snapshot: Mapping[str, Any]) -> Any | None:
    raw = snapshot.get("observed_at")
    if raw is None:
        return None
    try:
        return snapshot_mod.parse_datetime(raw)
    except ValueError:
        return None


def _utc_offset(snapshot: Mapping[str, Any]) -> int:
    raw = snapshot.get("utc_offset_minutes", DEFAULT_UTC_OFFSET_MINUTES)
    if isinstance(raw, bool) or not isinstance(raw, int):
        return DEFAULT_UTC_OFFSET_MINUTES
    if raw < -720 or raw > 840:
        return DEFAULT_UTC_OFFSET_MINUTES
    return raw


def _local_datetime(resets_at: Any, offset_minutes: int) -> Any | None:
    if resets_at is None:
        return None
    try:
        utc_dt = snapshot_mod.parse_datetime(resets_at)
    except ValueError:
        return None
    return utc_dt + timedelta(minutes=offset_minutes)


def _format_clock(resets_at: Any, offset_minutes: int) -> str:
    local = _local_datetime(resets_at, offset_minutes)
    if local is None:
        return "--:--"
    return f"{local.hour:02d}:{local.minute:02d}"


def _format_week_countdown(resets_at: Any, observed_at: Any) -> str:
    """Compact weekly reset countdown for the v0.7 main WK row, e.g. ``3d03h``."""
    if resets_at is None or observed_at is None:
        return "--:--"
    try:
        reset_dt = snapshot_mod.parse_datetime(resets_at)
        obs_dt = snapshot_mod.parse_datetime(observed_at)
    except ValueError:
        return "--:--"
    delta = (reset_dt - obs_dt).total_seconds()
    if delta <= 0:
        return "0h00m"
    total_minutes = int(delta // 60)
    days, rem_minutes = divmod(total_minutes, 24 * 60)
    hours, minutes = divmod(rem_minutes, 60)
    if days > 0:
        return f"{days}d{hours:02d}h"
    if hours > 0:
        return f"{hours}h{minutes:02d}m"
    return f"{minutes}m"


def _ascii_field(text: str, size: int) -> bytes:
    raw = text.encode("ascii", "replace")
    if len(raw) >= size:
        return raw[:size]
    return raw + b"\x00" * (size - len(raw))


def _windows(snapshot: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    raw = snapshot.get("windows")
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise PacketValueError("invalid_windows")
    return [w for w in raw if isinstance(w, Mapping)]


def _find_master_window(snapshot: Mapping[str, Any]) -> Mapping[str, Any] | None:
    master_id = snapshot.get("master_window_id")
    if not isinstance(master_id, str) or not master_id:
        return None
    for window in _windows(snapshot):
        if window.get("id") == master_id:
            return window
    return None


def _find_weekly_window(snapshot: Mapping[str, Any]) -> Mapping[str, Any] | None:
    windows = _windows(snapshot)
    for window in windows:
        if window.get("role") == "weekly":
            return window
    for window in windows:
        if window.get("id") == "seven_day":
            return window
    return None


def _find_extra_window(snapshot: Mapping[str, Any]) -> Mapping[str, Any] | None:
    windows = _windows(snapshot)
    for window in windows:
        if window.get("role") == "extra":
            return window
    for window in windows:
        if window.get("id") == "extra_monthly":
            return window
    return None


def _reset_hours(resets_at: Any, observed_at: Any) -> int:
    """Whole hours until reset (floor, >=0, clamp 65535); 0 when unknown."""
    if resets_at is None or observed_at is None:
        return 0
    try:
        reset_dt = snapshot_mod.parse_datetime(resets_at)
        delta = (reset_dt - observed_at).total_seconds()
    except (ValueError, TypeError, OverflowError):
        return 0
    if delta <= 0:
        return 0
    return min(MAX_RESET_HOURS, int(delta // 3600))


def _remaining_pct(window: Mapping[str, Any] | None) -> int | None:
    if window is None:
        return None
    raw_left = window.get("left_pct")
    if _is_number(raw_left):
        return _clamp_int(float(raw_left), 0, 100)
    used = window.get("used_pct")
    if not _is_number(used):
        return None
    return _clamp_int(100.0 - float(used), 0, 100)


# ---------------------------------------------------------------------------
# Packet pack / unpack
# ---------------------------------------------------------------------------


def pack_snapshot(
    snapshot: Mapping[str, Any],
    *,
    sequence: int,
    observed_unix: int | None = None,
    local_second_of_day: int | None = None,
) -> bytes:
    """Pack a schema-v2 snapshot dict into a 64-byte ``AVL1`` packet.

    ``observed_unix`` defaults to the snapshot's ``observed_at`` epoch seconds;
    the CLI passes the current host time (refreshed on every heartbeat).
    Raises ``ValueError`` for unsupported provider/state, an out-of-range
    sequence/timestamp, or malformed container fields.
    """
    if not isinstance(snapshot, Mapping):
        raise PacketValueError("invalid_snapshot")

    provider_name = snapshot.get("provider")
    if not isinstance(provider_name, str) or provider_name not in PROVIDER_TO_CODE:
        raise PacketValueError("unsupported_provider")
    provider = PROVIDER_TO_CODE[provider_name]

    state = snapshot.get("state")
    if not isinstance(state, str) or state not in STATE_TO_PHASE:
        raise PacketValueError("unsupported_state")
    phase = STATE_TO_PHASE[state]

    if isinstance(sequence, bool) or not isinstance(sequence, int):
        raise PacketValueError("invalid_sequence")
    if sequence < 1 or sequence > 0xFFFFFFFF:
        raise PacketValueError("invalid_sequence")

    observed_at = _observed_datetime(snapshot)
    if observed_unix is None:
        if observed_at is None:
            raise PacketValueError("missing_observed_at")
        observed_value = int(observed_at.timestamp())
    else:
        if isinstance(observed_unix, bool) or not isinstance(observed_unix, int):
            raise PacketValueError("invalid_observed_unix")
        observed_value = observed_unix
    if observed_value < 0 or observed_value > 0xFFFFFFFF:
        raise PacketValueError("invalid_observed_unix")

    # v1.0 AVL1 local time-of-day metadata (flags bit1 marker, bits2..10 high
    # 9 bits of seconds, reserved0 low 8 bits; 0..86399). Default derives local
    # seconds-of-day from snapshot observed_at converted to the host timezone.
    if local_second_of_day is None:
        source_dt = observed_at
        if source_dt is None:
            try:
                source_dt = datetime.fromtimestamp(observed_value, tz=timezone.utc)
            except (OverflowError, OSError, ValueError):
                raise PacketValueError("invalid_local_second_of_day") from None
        try:
            local_dt = source_dt.astimezone()
        except (OverflowError, OSError, ValueError):
            raise PacketValueError("invalid_local_second_of_day") from None
        local_sec = (
            local_dt.hour * 3600 + local_dt.minute * 60 + local_dt.second
        )
    else:
        if isinstance(local_second_of_day, bool) or not isinstance(
            local_second_of_day, int
        ):
            raise PacketValueError("invalid_local_second_of_day")
        if (
            local_second_of_day < 0
            or local_second_of_day > MAX_LOCAL_SECOND_OF_DAY
        ):
            raise PacketValueError("invalid_local_second_of_day")
        local_sec = int(local_second_of_day)
    flags_value = (
        FLAG_SNAPSHOT_LIVE
        | FLAG_LOCAL_SECOND
        | (
            ((local_sec >> 8) & LOCAL_SECOND_HIGH_MASK)
            << LOCAL_SECOND_HIGH_SHIFT
        )
    )
    if flags_value & FLAGS_RESERVED_HIGH_MASK:  # pragma: no cover - defensive
        raise PacketValueError("invalid_local_second_of_day")
    reserved0_value = local_sec & 0xFF

    master = _find_master_window(snapshot)
    weekly = _find_weekly_window(snapshot)
    extra = _find_extra_window(snapshot)

    hero_left = _remaining_pct(master)
    if hero_left is None:
        hero_left = -1

    week_left = _remaining_pct(weekly)
    if week_left is None:
        week_left = 0

    pace = snapshot.get("pace")
    eta_value: Any = pace.get("eta_minutes") if isinstance(pace, Mapping) else None
    if _is_number(eta_value):
        eta = max(-1, min(32767, int(round(float(eta_value)))))
    else:
        eta = -1

    raw_overage = snapshot.get("overage_pct")
    overage = _clamp_int(float(raw_overage), 0, 100) if _is_number(raw_overage) else 0

    offset = _utc_offset(snapshot)
    master_resets = master.get("resets_at") if master is not None else None
    weekly_resets = weekly.get("resets_at") if weekly is not None else None

    reset_seconds = 0
    if master_resets is not None and observed_at is not None:
        try:
            reset_dt = snapshot_mod.parse_datetime(master_resets)
            delta = (reset_dt - observed_at).total_seconds()
            if delta > 0:
                reset_seconds = min(0x7FFFFFFF, int(delta))
        except ValueError:
            reset_seconds = 0

    raw_battery = snapshot.get("battery_soc")
    if (
        isinstance(raw_battery, int)
        and not isinstance(raw_battery, bool)
        and 0 <= raw_battery <= 100
    ):
        battery_soc = raw_battery
    else:
        battery_soc = DEFAULT_BATTERY_SOC

    reset_clock = _format_clock(master_resets, offset)
    week_reset_clock = _format_week_countdown(weekly_resets, observed_at)

    # v0.8 reserved[6] extension: extra/30D remaining + floor-hour resets.
    week_reset_hours = _reset_hours(weekly_resets, observed_at)
    extra_left = _remaining_pct(extra)
    if extra_left is None:
        extra_left_byte = RESERVED_EXTRA_NONE
        extra_reset_hours = 0
    else:
        extra_left_byte = extra_left
        extra_resets = extra.get("resets_at") if extra is not None else None
        extra_reset_hours = _reset_hours(extra_resets, observed_at)
    reserved = bytes(
        (
            extra_left_byte,
            RESERVED_EXT_MARKER,
            extra_reset_hours & 0xFF,
            (extra_reset_hours >> 8) & 0xFF,
            week_reset_hours & 0xFF,
            (week_reset_hours >> 8) & 0xFF,
        )
    )

    packet = _PACKET_STRUCT.pack(
        MAGIC,
        PACKET_VERSION,
        provider,
        phase,
        hero_left,
        week_left,
        eta,
        overage,
        0,  # age_minutes: device computes live age from its own tick
        flags_value,
        reset_seconds,
        battery_soc,
        reserved0_value,
        _ascii_field(reset_clock, 8),
        _ascii_field(week_reset_clock, 16),
        sequence,
        observed_value,
        reserved,
    )
    if len(packet) != PACKET_SIZE:  # pragma: no cover - defensive
        raise AssertionError("packed packet must be 64 bytes")
    return packet


def unpack_packet(packet: bytes) -> dict[str, Any]:
    """Decode a 64-byte ``AVL1`` packet into field values.

    Validates the v1.0 local-second metadata when ``flags`` bit1 is set
    (decoded seconds 0..86399, flags bits11..15 zero) raising
    ``PacketValueError`` otherwise. Legacy packets (bit1 clear) decode with
    ``observed_second_of_day = -1``.
    """
    if not isinstance(packet, (bytes, bytearray, memoryview)):
        raise ValueError("invalid_packet")
    raw = bytes(packet)
    if len(raw) != PACKET_SIZE:
        raise ValueError("invalid_packet_size")
    (
        magic,
        version,
        provider,
        phase,
        hero_left_pct,
        week_left_pct,
        eta_minutes,
        overage_pct,
        age_minutes,
        flags,
        reset_seconds,
        battery_soc,
        reserved0,
        reset_clock,
        week_reset_clock,
        sequence,
        observed_unix,
        reserved,
    ) = _PACKET_STRUCT.unpack(raw)
    if flags & FLAG_LOCAL_SECOND:
        if flags & FLAGS_RESERVED_HIGH_MASK:
            raise PacketValueError("invalid_local_second")
        observed_second_of_day = (
            ((flags >> LOCAL_SECOND_HIGH_SHIFT) & LOCAL_SECOND_HIGH_MASK) << 8
        ) | reserved0
        if observed_second_of_day > MAX_LOCAL_SECOND_OF_DAY:
            raise PacketValueError("invalid_local_second")
    else:
        observed_second_of_day = -1
    reserved_hex = reserved.hex()
    has_extra = False
    extra_left_pct = -1
    extra_reset_hours = 0
    week_reset_hours = 0
    if reserved[1] == RESERVED_EXT_MARKER:
        week_reset_hours = reserved[4] | (reserved[5] << 8)
        if reserved[0] != RESERVED_EXTRA_NONE:
            has_extra = True
            extra_left_pct = reserved[0]
            extra_reset_hours = reserved[2] | (reserved[3] << 8)
    return {
        "magic": magic.decode("ascii", "replace"),
        "version": version,
        "provider": provider,
        "phase": phase,
        "hero_left_pct": hero_left_pct,
        "week_left_pct": week_left_pct,
        "eta_minutes": eta_minutes,
        "overage_pct": overage_pct,
        "age_minutes": age_minutes,
        "flags": flags,
        "observed_second_of_day": observed_second_of_day,
        "reset_seconds": reset_seconds,
        "battery_soc": battery_soc,
        "reserved0": reserved0,
        "reset_clock": reset_clock.split(b"\x00", 1)[0].decode("ascii", "replace"),
        "week_reset_clock": week_reset_clock.split(b"\x00", 1)[0].decode(
            "ascii", "replace"
        ),
        "sequence": sequence,
        "observed_unix": observed_unix,
        "reserved_hex": reserved_hex,
        "has_extra": has_extra,
        "extra_left_pct": extra_left_pct,
        "extra_reset_hours": extra_reset_hours,
        "week_reset_hours": week_reset_hours,
    }


# ---------------------------------------------------------------------------
# Snapshot loading + validation
# ---------------------------------------------------------------------------


def _is_demo_snapshot(snapshot: Mapping[str, Any]) -> bool:
    return snapshot.get("demo") is True or snapshot.get("source") == "demo"


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise PacketValueError(f"invalid_snapshot:{code}")


def _validate_datetime(value: Any, field: str) -> None:
    _require(isinstance(value, str) and bool(value.strip()), field)
    try:
        snapshot_mod.parse_datetime(value)
    except ValueError as exc:
        raise PacketValueError(f"invalid_snapshot:{field}") from exc


def _validate_snapshot(snapshot: Any) -> dict[str, Any]:
    """Validate the basic v2 schema fields (stdlib-only, fixed error codes)."""
    _require(isinstance(snapshot, Mapping), "object")
    data = dict(snapshot)
    for field in _REQUIRED_SNAPSHOT_FIELDS:
        _require(field in data, f"missing:{field}")

    _require(
        isinstance(data["schema_version"], int)
        and not isinstance(data["schema_version"], bool)
        and data["schema_version"] == 2,
        "schema_version",
    )
    _require(data["protocol_version"] == "2.0", "protocol_version")
    _require(
        isinstance(data["snapshot_id"], str) and 1 <= len(data["snapshot_id"]) <= 64,
        "snapshot_id",
    )
    _require(
        isinstance(data["sequence"], int)
        and not isinstance(data["sequence"], bool)
        and data["sequence"] >= 1,
        "sequence",
    )
    _require(data["state"] in snapshot_mod.VALID_STATES, "state")
    _require(data["provider"] in snapshot_mod.VALID_PROVIDERS, "provider")
    _require(data["agent_label"] in snapshot_mod.VALID_AGENT_LABELS, "agent_label")
    _require(
        isinstance(data["source_id"], str) and 1 <= len(data["source_id"]) <= 32,
        "source_id",
    )
    _require(data["source"] in snapshot_mod.VALID_TOP_SOURCES, "source")
    _require(data["raw_source"] in snapshot_mod.VALID_RAW_SOURCES, "raw_source")
    _validate_datetime(data["observed_at"], "observed_at")
    _validate_datetime(data["expires_at"], "expires_at")

    offset = data["utc_offset_minutes"]
    _require(
        isinstance(offset, int)
        and not isinstance(offset, bool)
        and -720 <= offset <= 840,
        "utc_offset_minutes",
    )

    clock_trust = data["clock_trust"]
    _require(isinstance(clock_trust, Mapping), "clock_trust")
    _require(isinstance(clock_trust.get("trusted"), bool), "clock_trust.trusted")
    _require(
        clock_trust.get("source") in snapshot_mod.VALID_CLOCK_SOURCES,
        "clock_trust.source",
    )

    windows = data["windows"]
    _require(isinstance(windows, list) and 1 <= len(windows) <= 3, "windows")
    seen_ids: set[str] = set()
    for index, window in enumerate(windows):
        prefix = f"windows[{index}]"
        _require(isinstance(window, Mapping), prefix)
        wid = window.get("id")
        _require(
            isinstance(wid, str)
            and 1 <= len(wid) <= 32
            and bool(_WINDOW_ID_RE.match(wid)),
            f"{prefix}.id",
        )
        _require(wid not in seen_ids, f"{prefix}.duplicate_id")
        seen_ids.add(wid)
        _require(window.get("role") in snapshot_mod.VALID_ROLES, f"{prefix}.role")
        label = window.get("label")
        _require(
            isinstance(label, str) and bool(_WINDOW_LABEL_RE.match(label)),
            f"{prefix}.label",
        )
        minutes = window.get("minutes")
        _require(
            isinstance(minutes, int)
            and not isinstance(minutes, bool)
            and 1 <= minutes <= 44640,
            f"{prefix}.minutes",
        )
        used = window.get("used_pct")
        _require(_is_number(used) and 0 <= float(used) <= 200, f"{prefix}.used_pct")
        _validate_datetime(window.get("resets_at"), f"{prefix}.resets_at")
        _require(
            window.get("source") in snapshot_mod.VALID_WINDOW_SOURCES,
            f"{prefix}.source",
        )
        if "blocked" in window:
            _require(isinstance(window.get("blocked"), bool), f"{prefix}.blocked")

    master_id = data["master_window_id"]
    _require(isinstance(master_id, str) and master_id in seen_ids, "master_window_id")

    overage = data["overage_pct"]
    _require(
        _is_number(overage) and 0 <= float(overage) <= 100, "overage_pct"
    )

    pace = data["pace"]
    _require(isinstance(pace, Mapping), "pace")
    _require(pace.get("status") in snapshot_mod.VALID_PACE_STATUSES, "pace.status")
    _require(isinstance(pace.get("reliable"), bool), "pace.reliable")
    eta = pace.get("eta_minutes")
    _require(
        eta is None
        or (
            isinstance(eta, int)
            and not isinstance(eta, bool)
            and 0 <= eta <= 10080
        ),
        "pace.eta_minutes",
    )
    _require(isinstance(data["ledger"], Mapping), "ledger")
    _require(isinstance(data["bridge"], Mapping), "bridge")
    return data


def _read_snapshot_file(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise PacketValueError("invalid_snapshot_json") from exc
    except OSError as exc:
        raise PacketValueError("snapshot_unreadable") from exc
    try:
        parsed = json.loads(text)
    except (json.JSONDecodeError, ValueError) as exc:
        raise PacketValueError("invalid_snapshot_json") from exc
    if not isinstance(parsed, Mapping):
        raise PacketValueError("invalid_snapshot:object")
    return dict(parsed)


def _normalize_source(source: str) -> str:
    if not isinstance(source, str):
        raise PacketValueError("unknown_source")
    key = adapters_mod.SOURCE_ALIASES.get(source.strip().lower())
    if key is None or key not in adapters_mod.SOURCE_KEYS:
        raise PacketValueError("unknown_source")
    return key


def load_live_snapshot(
    source: str,
    path: str | os.PathLike[str] | None = None,
    input_dir: str | os.PathLike[str] | None = None,
    sample: bool = True,
) -> LoadedSnapshot:
    """Load and validate a v2 snapshot for ``source``.

    Default lookup is ``bridge/out/snapshot_<source>.json`` (or ``input_dir``
    when given). When that file is missing and ``sample`` is true, fall back
    to the bundled ``mock/snapshot_*`` fixture and mark ``sample=True`` /
    ``origin="mock"``. An explicit ``path`` never falls back. Invalid JSON or
    schema fields raise ``ValueError``; missing files raise ``ValueError``.
    """
    source_key = _normalize_source(source)

    if path is not None:
        target = Path(path).expanduser()
        if not target.is_file():
            raise PacketValueError("snapshot_missing")
        data = _validate_snapshot(_read_snapshot_file(target))
        try:
            in_mock = target.resolve().is_relative_to(MOCK_DIR.resolve())
        except (OSError, ValueError):
            in_mock = False
        origin = "mock" if in_mock else "file"
        return LoadedSnapshot(
            snapshot=data,
            source=source_key,
            path=target,
            sample=in_mock or _is_demo_snapshot(data),
            origin=origin,
        )

    if input_dir is not None:
        directory = Path(input_dir).expanduser()
        origin = "input_dir"
    else:
        directory = DEFAULT_OUT_DIR
        origin = "out"
    target = directory / f"snapshot_{source_key}.json"

    if not target.is_file():
        if not sample:
            raise PacketValueError("snapshot_missing")
        for name in _SAMPLE_FILENAMES[source_key]:
            mock_path = MOCK_DIR / name
            if mock_path.is_file():
                data = _validate_snapshot(_read_snapshot_file(mock_path))
                return LoadedSnapshot(
                    snapshot=data,
                    source=source_key,
                    path=mock_path,
                    sample=True,
                    origin="mock",
                )
        raise PacketValueError("snapshot_missing")

    data = _validate_snapshot(_read_snapshot_file(target))
    return LoadedSnapshot(
        snapshot=data,
        source=source_key,
        path=target,
        sample=_is_demo_snapshot(data),
        origin=origin,
    )


# ---------------------------------------------------------------------------
# Official workspace CLI invocation (mosaico.py iris rpc)
# ---------------------------------------------------------------------------


def _workspace_path(workspace: str | os.PathLike[str] | None) -> Path:
    return (
        Path(workspace).expanduser() if workspace is not None else DEFAULT_WORKSPACE
    )


def build_rpc_command(
    payload_hex: str,
    *,
    workspace: str | os.PathLike[str] | None = None,
    project: str = DEFAULT_PROJECT,
    device_id: str | None = None,
    python: str | None = None,
) -> list[str]:
    """Build the argv for ``mosaico.py iris rpc 0x2001 1 --payload-hex ...``."""
    ws = _workspace_path(workspace)
    script = ws / "mosaico.py"
    command = [
        python or sys.executable,
        str(script),
        "iris",
        "rpc",
        SERVICE_ID,
        METHOD_ID,
        "--payload-hex",
        payload_hex,
        "--project",
        project,
        "--json",
    ]
    if device_id:
        command.extend(("--device-id", str(device_id)))
    return command


def _short_detail(text: str, limit: int = 300) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) > limit:
        return cleaned[: limit - 3] + "..."
    return cleaned


def send_rpc(
    payload_hex: str,
    *,
    workspace: str | os.PathLike[str] | None = None,
    project: str = DEFAULT_PROJECT,
    device_id: str | None = None,
    timeout: float = DEFAULT_RPC_TIMEOUT_S,
    python: str | None = None,
) -> dict[str, Any]:
    """Send one packet via ``mosaico.py iris rpc``; returns a result dict.

    Never raises for subprocess failures/timeouts; check ``result["ok"]``.
    """
    ws = _workspace_path(workspace)
    wait_quiet_window(quiet_lock_path(), timeout=5.0)
    command = build_rpc_command(
        payload_hex,
        workspace=ws,
        project=project,
        device_id=device_id,
        python=python,
    )
    try:
        proc = subprocess.run(
            command,
            cwd=str(ws),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "error": "timeout",
            "returncode": None,
            "response": None,
            "detail": None,
        }
    except OSError:
        return {
            "ok": False,
            "error": "spawn_failed",
            "returncode": None,
            "response": None,
            "detail": None,
        }

    stdout = (proc.stdout or "").strip()
    stderr = (proc.stderr or "").strip()
    if proc.returncode != 0:
        return {
            "ok": False,
            "error": "rpc_failed",
            "returncode": proc.returncode,
            "response": None,
            "detail": _short_detail(stderr or stdout) or None,
        }

    lines = [line for line in stdout.splitlines() if line.strip()]
    response: Any = None
    if lines:
        try:
            response = json.loads(lines[-1])
        except (json.JSONDecodeError, ValueError):
            response = None
    if not isinstance(response, dict):
        return {
            "ok": False,
            "error": "invalid_response",
            "returncode": 0,
            "response": None,
            "detail": _short_detail(stderr or stdout) or None,
        }
    if response.get("ok") is False:
        return {
            "ok": False,
            "error": "rpc_rejected",
            "returncode": 0,
            "response": response,
            "detail": _short_detail(stderr) or None,
        }
    return {
        "ok": True,
        "error": None,
        "returncode": 0,
        "response": response,
        "detail": None,
    }


def build_reconcile_command(
    *,
    workspace: str | os.PathLike[str] | None = None,
    project: str = DEFAULT_PROJECT,
    device_id: str | None = None,
    python: str | None = None,
) -> list[str]:
    """Build the argv for ``mosaico.py iris reconcile`` (clear a dead claim)."""
    ws = _workspace_path(workspace)
    command = [
        python or sys.executable,
        str(ws / "mosaico.py"),
        "iris",
        "reconcile",
        "--project",
        project,
        "--json",
    ]
    if device_id:
        command.extend(("--device-id", str(device_id)))
    return command


def reconcile_device(
    *,
    workspace: str | os.PathLike[str] | None = None,
    project: str = DEFAULT_PROJECT,
    device_id: str | None = None,
    python: str | None = None,
    timeout: float = DEFAULT_RECONCILE_TIMEOUT_S,
) -> dict[str, Any]:
    """Explicitly clear a dead Gateway session's device claim.

    An abrupt host shutdown (or killed Gateway) leaves the device claimed by
    a session that no longer exists. Every later RPC is then rejected with
    HTTP 409 until the official ``iris reconcile`` command releases it. This
    wrapper never raises for subprocess failures; check ``result["ok"]``. The
    CLI child is spawned without a console window on Windows.
    """
    command = build_reconcile_command(
        workspace=workspace,
        project=project,
        device_id=device_id,
        python=python,
    )
    kwargs: dict[str, Any] = {
        "cwd": str(_workspace_path(workspace)),
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "check": False,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    wait_quiet_window(quiet_lock_path(), timeout=5.0)
    try:
        proc = subprocess.run(command, **kwargs)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout"}
    except (OSError, subprocess.SubprocessError):
        return {"ok": False, "error": "spawn_failed"}
    if proc.returncode != 0:
        return {"ok": False, "error": "reconcile_failed"}
    return {"ok": True, "error": None}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _now_unix() -> int:
    return int(time.time())


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="av_bridge.push_device",
        description=(
            "Token Dial v0.6 Host -> device live pusher: pack a schema-v2 "
            "snapshot into a 64-byte AVL1 packet and send it via "
            "mosaico.py iris rpc 0x2001 1 --payload-hex."
        ),
    )
    parser.add_argument(
        "--source",
        choices=("claude", "codex", "opencode"),
        default="claude",
        help="snapshot source key (default: claude)",
    )
    parser.add_argument(
        "--file",
        dest="file",
        metavar="PATH",
        default=None,
        help="explicit valid v2 snapshot JSON (no mock fallback)",
    )
    parser.add_argument(
        "--input-dir",
        dest="input_dir",
        metavar="DIR",
        default=None,
        help="directory containing snapshot_<source>.json (default: bridge/out)",
    )
    parser.add_argument(
        "--no-sample",
        dest="sample",
        action="store_false",
        default=True,
        help="fail instead of falling back to mock/snapshot_* when missing",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="pack and print only; never invoke the device CLI",
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument(
        "--hex",
        action="store_true",
        help="print only lowercase hex of each 64-byte packet (128 chars)",
    )
    output.add_argument(
        "--json",
        action="store_true",
        help="emit one JSON object per packet (NDJSON)",
    )
    repeat = parser.add_mutually_exclusive_group()
    repeat.add_argument(
        "--once",
        action="store_true",
        help="send a single packet (default when --repeat is omitted)",
    )
    repeat.add_argument(
        "--repeat",
        type=int,
        metavar="N",
        default=None,
        help="number of packets; 0 repeats until Ctrl-C",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=DEFAULT_INTERVAL_S,
        metavar="S",
        help="seconds between repeated packets (default: 2.0)",
    )
    parser.add_argument(
        "--project",
        default=DEFAULT_PROJECT,
        help="workspace --project argument (default: projects/token_dial)",
    )
    parser.add_argument(
        "--device-id",
        default=None,
        help="optional target device id forwarded to mosaico.py",
    )
    parser.add_argument(
        "--workspace",
        default=str(DEFAULT_WORKSPACE),
        help="ESP-Mosaico workspace containing mosaico.py",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_RPC_TIMEOUT_S,
        metavar="S",
        help="subprocess timeout per packet in seconds (default: 20)",
    )
    return parser


def _emit_record(
    args: argparse.Namespace,
    loaded: LoadedSnapshot,
    packet: bytes,
    *,
    dry_run: bool,
    send_result: dict[str, Any] | None,
) -> bool:
    fields = unpack_packet(packet)
    sent = (not dry_run) and send_result is not None and bool(send_result.get("ok"))
    ok = dry_run or sent
    payload_hex = packet.hex()

    if args.json:
        record = {
            "ok": ok,
            "dry_run": dry_run,
            "sent": sent,
            "source": loaded.source,
            "provider_name": loaded.snapshot.get("provider"),
            "state": loaded.snapshot.get("state"),
            "sample": loaded.sample,
            "origin": loaded.origin,
            "snapshot_path": str(loaded.path),
            "hex": payload_hex,
            "fields": fields,
            "send": send_result,
        }
        print(json.dumps(record, ensure_ascii=False, sort_keys=True), flush=True)
    elif args.hex:
        print(payload_hex, flush=True)
    elif dry_run:
        print(
            "dry-run: "
            f"source={loaded.source} sample={str(loaded.sample).lower()} "
            f"origin={loaded.origin} seq={fields['sequence']} "
            f"observed_unix={fields['observed_unix']} "
            f"provider={fields['provider']} phase={fields['phase']} "
            f"hero_left={fields['hero_left_pct']} "
            f"week_left={fields['week_left_pct']} eta={fields['eta_minutes']} "
            f"overage={fields['overage_pct']} "
            f"reset_s={fields['reset_seconds']} "
            f"reset_clock={fields['reset_clock']} "
            f"week_reset_clock={fields['week_reset_clock'] or '--:--'} "
            f"battery={fields['battery_soc']}",
            flush=True,
        )
    elif ok:
        print(
            "sent: "
            f"source={loaded.source} sample={str(loaded.sample).lower()} "
            f"seq={fields['sequence']} observed_unix={fields['observed_unix']} "
            f"(0x2001/1 ok)",
            flush=True,
        )
    else:
        code = (send_result or {}).get("error") or "rpc_failed"
        returncode = (send_result or {}).get("returncode")
        detail = (send_result or {}).get("detail")
        suffix = f" exit={returncode}" if returncode is not None else ""
        extra = f" ({detail})" if detail else ""
        print(f"error: send_failed: {code}{suffix}{extra}", file=sys.stderr)
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.repeat is not None and args.repeat < 0:
        parser.error("--repeat must be >= 0")
    if args.interval < 0 or not math.isfinite(args.interval):
        parser.error("--interval must be a finite number >= 0")
    if args.timeout <= 0 or not math.isfinite(args.timeout):
        parser.error("--timeout must be > 0")

    try:
        loaded = load_live_snapshot(
            args.source,
            path=args.file,
            input_dir=args.input_dir,
            sample=args.sample,
        )
    except ValueError as exc:
        code = str(exc)
        if args.json:
            print(
                json.dumps(
                    {"ok": False, "error": code, "source": args.source},
                    ensure_ascii=False,
                    sort_keys=True,
                ),
                flush=True,
            )
        print(f"error: {code}", file=sys.stderr)
        return 1

    raw_sequence = loaded.snapshot.get("sequence")
    base_sequence = (
        raw_sequence
        if isinstance(raw_sequence, int)
        and not isinstance(raw_sequence, bool)
        and 1 <= raw_sequence <= 0xFFFFFFFF
        else 1
    )
    total = 1 if args.repeat is None else args.repeat
    unlimited = total == 0
    interval = float(args.interval)
    last_observed = 0
    index = 0
    exit_code = 0

    try:
        while unlimited or index < total:
            sequence = base_sequence + index
            if sequence > 0xFFFFFFFF:
                print("error: sequence_exhausted", file=sys.stderr)
                return 1
            observed_unix = _now_unix()
            if observed_unix < last_observed:
                observed_unix = last_observed
            last_observed = observed_unix
            try:
                packet = pack_snapshot(
                    loaded.snapshot,
                    sequence=sequence,
                    observed_unix=observed_unix,
                )
            except (ValueError, struct.error) as exc:
                print(f"error: pack_failed: {exc}", file=sys.stderr)
                return 1

            send_result: dict[str, Any] | None = None
            if not args.dry_run:
                send_result = send_rpc(
                    packet.hex(),
                    workspace=args.workspace,
                    project=args.project,
                    device_id=args.device_id,
                    timeout=args.timeout,
                )

            ok = _emit_record(
                args,
                loaded,
                packet,
                dry_run=bool(args.dry_run),
                send_result=send_result,
            )
            index += 1
            if not ok:
                exit_code = 1
                break
            if unlimited or index < total:
                if interval > 0:
                    time.sleep(interval)
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 0
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
