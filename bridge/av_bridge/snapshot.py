"""Token Dial v2 snapshot normalization and derivation helpers.

Pure functions only: no I/O (except the optional jsonschema helper reading the
bundled schema), no network, no credential access, no logging of payloads.
Everything here is stdlib-only; ``jsonschema`` is optional and used only by
``validate_snapshot`` (tests / callers that want an explicit check).

Protocol reference: docs/bridge-protocol-v2.md, mock/schema.json.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = 2
PROTOCOL_VERSION = "2.0"
SNAPSHOT_TTL_S = 1800
DEFAULT_UTC_OFFSET_MINUTES = 480
DEFAULT_BRIDGE_ID = "bridge-01"
DEFAULT_HEARTBEAT_INTERVAL_S = 5
DEFAULT_CLOCK_SOURCE = "host_bridge"

MOCK_DIR = Path(__file__).resolve().parents[2] / "mock"
SCHEMA_PATH = MOCK_DIR / "schema.json"

# Epoch values at or above this magnitude are treated as milliseconds.
_EPOCH_MS_THRESHOLD = 1e11

VALID_STATES = frozenset(
    {
        "normal",
        "pace",
        "warn80",
        "crit95",
        "over",
        "stale",
        "offline",
        "demo",
    }
)
VALID_PROVIDERS = frozenset({"claude_code", "codex", "local_jsonl", "opencode"})
VALID_AGENT_LABELS = frozenset(
    {"CLAUDE CODE", "CODEX", "AGENT 2", "AGENT 3", "AGENT 4", "OPENCODE"}
)
VALID_TOP_SOURCES = frozenset({"official", "local_estimate", "cached", "demo"})
VALID_WINDOW_SOURCES = frozenset({"official", "local_estimate", "cached", "demo"})
VALID_RAW_SOURCES = frozenset(
    {
        "claude_statusline.rate_limits",
        "codex_rollout.token_count.rate_limits",
        "local_jsonl_estimate",
        "host_demo_fixture",
        "opencode_go.usage",
        "opencode_stats.local_estimate",
    }
)
VALID_ROLES = frozenset({"primary", "weekly", "extra"})
ROLE_ORDER = {"primary": 0, "weekly": 1, "extra": 2}
VALID_PACE_STATUSES = frozenset({"cruise", "ease_off", "hold", "unknown"})
VALID_LEDGER_PERIODS = frozenset({"five_hour", "seven_day", "session"})
VALID_CLOCK_SOURCES = frozenset(
    {"iris_time_sync", "ntp", "host_bridge", "demo", "none"}
)
VALID_TRANSPORTS = frozenset({"usb", "tcp", "demo"})
VALID_STALE_REASONS = frozenset(
    {"snapshot_age", "missed_heartbeats", "reset_passed"}
)
VALID_ALERT_REASONS = frozenset(
    {
        "stale",
        "offline",
        "demo",
        "clock_untrusted",
        "quiet_hours",
        "haptics_off",
        "face_down",
        "user_disabled",
        "none",
    }
)
VALID_DERIVED_THEMES = VALID_STATES

DERIVED_KEYS = (
    "provider_label",
    "window_label",
    "hero_window_label",
    "left_label",
    "left_pct",
    "eta_label",
    "overage_label",
    "status_chip",
    "status_line_en",
    "status_line_zh",
    "subline_en",
    "subline_zh",
    "reset_countdown",
    "reset_local",
    "reset_in_copy",
    "reset_line",
    "week_left_pct",
    "week_countdown",
    "week_line",
    "live_time",
    "obs_time",
    "theme",
)

# Fixed metadata for each provider / preset source key.
PROVIDER_META: dict[str, dict[str, str]] = {
    "claude_code": {
        "slug": "claude",
        "agent_label": "CLAUDE CODE",
        "source_id": "claude-code-main",
        "raw_source": "claude_statusline.rate_limits",
    },
    "codex": {
        "slug": "codex",
        "agent_label": "CODEX",
        "source_id": "codex-main",
        "raw_source": "codex_rollout.token_count.rate_limits",
    },
    "opencode": {
        "slug": "opencode",
        "agent_label": "OPENCODE",
        "source_id": "opencode-main",
        "raw_source": "opencode_go.usage",
    },
    "local_jsonl": {
        "slug": "local",
        "agent_label": "AGENT 3",
        "source_id": "agent-3-local",
        "raw_source": "local_jsonl_estimate",
    },
}

# Source-key aliases accepted by helpers (CLI/source config vocabulary).
SOURCE_KEY_TO_PROVIDER = {
    "claude": "claude_code",
    "claude_code": "claude_code",
    "claude-code": "claude_code",
    "codex": "codex",
    "opencode": "opencode",
    "local_jsonl": "local_jsonl",
}

WINDOW_PRESETS: dict[str, dict[str, Any]] = {
    "five_hour": {"role": "primary", "label": "5H", "minutes": 300},
    "seven_day": {"role": "weekly", "label": "WK", "minutes": 10080},
    "extra_monthly": {"role": "extra", "label": "30D", "minutes": 43200},
}

_WINDOW_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_WINDOW_LABEL_RE = re.compile(r"^[A-Z0-9]{1,8}$")
_SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_BRIDGE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_SNAPSHOT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_DEMO_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def parse_datetime(value: Any) -> datetime:
    """Parse an ISO-8601 string, datetime, or epoch seconds/ms into UTC.

    Raises ValueError for naive datetimes, booleans, non-finite numbers and
    malformed strings. Never invents a "current time" fallback.
    """
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, bool):
        raise ValueError("invalid datetime")
    elif isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise ValueError("invalid datetime")
        number = float(value)
        if abs(number) >= _EPOCH_MS_THRESHOLD:
            number /= 1000.0
        try:
            dt = datetime.fromtimestamp(number, tz=timezone.utc)
        except (OverflowError, OSError, ValueError) as exc:
            raise ValueError("invalid datetime") from exc
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise ValueError("invalid datetime")
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        if "T" not in text and "t" not in text:
            raise ValueError("invalid datetime")
        try:
            dt = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ValueError("invalid datetime") from exc
        if dt.tzinfo is None:
            raise ValueError("invalid datetime")
    else:
        raise ValueError("invalid datetime")
    return dt.astimezone(timezone.utc)


def iso_z(value: Any | None = None) -> str:
    """Format a datetime/ISO/epoch value as canonical UTC ``YYYY-MM-DDTHH:MM:SSZ``.

    With no argument uses the current UTC instant.
    """
    dt = parse_datetime(utc_now() if value is None else value)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def epoch_s_to_iso_z(value: int | float) -> str:
    """Convert Unix epoch seconds to canonical UTC ISO-8601."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("invalid epoch seconds")
    if not math.isfinite(value):
        raise ValueError("invalid epoch seconds")
    return iso_z(float(value))


def epoch_ms_to_iso_z(value: int | float) -> str:
    """Convert Unix epoch milliseconds to canonical UTC ISO-8601."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("invalid epoch milliseconds")
    if not math.isfinite(value):
        raise ValueError("invalid epoch milliseconds")
    return iso_z(float(value) / 1000.0)


def add_seconds(value: Any, seconds: int) -> datetime:
    """Return parsed UTC datetime shifted by ``seconds``."""
    return parse_datetime(value) + timedelta(seconds=seconds)


def expires_at_for(observed_at: Any) -> str:
    """``expires_at = observed_at + SNAPSHOT_TTL_S (1800 s)``."""
    return iso_z(add_seconds(observed_at, SNAPSHOT_TTL_S))


def _tidy_number(value: float) -> int | float:
    if value == 0:
        return 0
    if float(value).is_integer():
        return int(value)
    return value


# ---------------------------------------------------------------------------
# Numeric validation and derived helpers
# ---------------------------------------------------------------------------


def _require_number(value: Any, field: str) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a number")
    if not math.isfinite(value):
        raise ValueError(f"{field} must be finite")
    return value


def _require_int(value: Any, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be an integer")
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            raise ValueError(f"{field} must be an integer")
        value = int(value)
    if value < minimum or value > maximum:
        raise ValueError(f"{field} out of range")
    return int(value)


def _require_pattern(value: Any, pattern: re.Pattern[str], field: str) -> str:
    if not isinstance(value, str) or not pattern.match(value):
        raise ValueError(f"invalid {field}")
    return value


def left_pct(used_pct: int | float) -> int | float:
    """Remaining percentage for display: ``max(0, 100 - used_pct)``."""
    used = float(_require_number(used_pct, "used_pct"))
    return _tidy_number(max(0.0, 100.0 - used))


def compute_overage_pct(used_pct: int | float) -> int:
    """``max(0, round(used_pct) - 100)`` clamped to schema max 100."""
    used = float(_require_number(used_pct, "used_pct"))
    over = max(0, int(round(used)) - 100)
    return min(100, over)


# Backwards-friendly alias used by tests/callers.
overage_pct = compute_overage_pct


def label_for_minutes(minutes: int, role: str | None = None) -> str:
    """Choose a short uppercase ASCII window label for a raw window length."""
    m = int(minutes)
    if m == 300:
        return "5H"
    if m == 10080:
        return "WK"
    if m == 43200:
        return "30D"
    if m % 1440 == 0:
        return f"{m // 1440}D"[:8]
    if m % 60 == 0:
        return f"{m // 60}H"[:8]
    return f"{m}M"[:8]


def compute_gap_pp(
    used_pct: int | float,
    resets_at: Any,
    minutes: int,
    at: Any,
) -> int | float | None:
    """``G = U - 100 * (1 - C / L)`` rounded to 2 decimals.

    Returns None when the reset time is at/behind ``at`` or data is invalid
    (clock untrusted is handled by the caller).
    """
    try:
        used = float(_require_number(used_pct, "used_pct"))
        length = float(_require_int(minutes, "minutes", 1, 44640))
        reset_dt = parse_datetime(resets_at)
        at_dt = parse_datetime(at)
    except ValueError:
        return None
    c_minutes = (reset_dt - at_dt).total_seconds() / 60.0
    if c_minutes <= 0 or c_minutes > length:
        # Reset must lie within the current window cycle; otherwise the
        # clock/observation pairing is not trustworthy for a pace gap.
        return None
    expected = 100.0 * (1.0 - c_minutes / length)
    return _tidy_number(round(used - expected, 2))


# ---------------------------------------------------------------------------
# Window / pace / state / master selection
# ---------------------------------------------------------------------------


def normalize_window(
    window: Mapping[str, Any], *, default_source: str = "official"
) -> dict[str, Any]:
    """Validate and normalize one quota window to the schema v2 shape."""
    if not isinstance(window, Mapping):
        raise ValueError("window must be an object")
    preset = WINDOW_PRESETS.get(window.get("id"), {})

    window_id = window.get("id")
    if not isinstance(window_id, str) or not (1 <= len(window_id) <= 32):
        raise ValueError("invalid window id")
    _require_pattern(window_id, _WINDOW_ID_RE, "window id")

    role = window.get("role", preset.get("role"))
    if role not in VALID_ROLES:
        raise ValueError("invalid window role")

    raw_minutes = window.get("minutes", preset.get("minutes"))
    minutes = _require_int(raw_minutes, "minutes", 1, 44640)

    label = window.get("label", preset.get("label") or label_for_minutes(minutes, role))
    if not isinstance(label, str) or not _WINDOW_LABEL_RE.match(label):
        raise ValueError("invalid window label")

    used = _require_number(window.get("used_pct"), "used_pct")
    if used < 0 or used > 200:
        raise ValueError("used_pct out of range")

    resets_raw = window.get("resets_at")
    if resets_raw is None:
        raise ValueError("resets_at is required")
    resets_at = iso_z(resets_raw)

    source = window.get("source", default_source)
    if source not in VALID_WINDOW_SOURCES:
        raise ValueError("invalid window source")

    blocked = window.get("blocked", False)
    if not isinstance(blocked, bool):
        raise ValueError("blocked must be a boolean")

    return {
        "id": window_id,
        "role": role,
        "label": label,
        "minutes": minutes,
        "used_pct": used,
        "resets_at": resets_at,
        "source": source,
        "blocked": blocked,
    }


def make_window(
    window_id: str,
    *,
    used_pct: int | float,
    resets_at: Any,
    role: str | None = None,
    label: str | None = None,
    minutes: int | None = None,
    source: str = "official",
    blocked: bool = False,
) -> dict[str, Any]:
    """Construct a normalized window dict, filling standard presets."""
    preset = WINDOW_PRESETS.get(window_id, {})
    resolved_role = role if role is not None else preset.get("role", "extra")
    resolved_minutes = (
        minutes
        if minutes is not None
        else preset.get("minutes", 300)
    )
    resolved_label = (
        label
        if label is not None
        else preset.get("label") or label_for_minutes(resolved_minutes, resolved_role)
    )
    return normalize_window(
        {
            "id": window_id,
            "role": resolved_role,
            "label": resolved_label,
            "minutes": resolved_minutes,
            "used_pct": used_pct,
            "resets_at": resets_at,
            "source": source,
            "blocked": blocked,
        }
    )


def select_master_window(
    windows: Sequence[Mapping[str, Any]],
    *,
    paces: Mapping[str, Mapping[str, Any]] | None = None,
    trusted: bool = True,
    now: Any | None = None,
) -> str:
    """Select the most constrained eligible window id.

    Priority: over/blocked (used>=100 or blocked) > earliest reliable ETA >
    lowest remaining. Ties break by role order primary > weekly > extra, then
    input order. ``local_estimate`` windows never participate; cached/demo
    windows are only considered when no official window exists.

    The 60 s master hysteresis is a stateful runtime/device concern and is
    deliberately omitted here; this function is a pure stateless selector.
    """
    if not windows:
        raise ValueError("at least one window is required")

    eligible = [
        w for w in windows if w.get("source") != "local_estimate"
    ]
    if not eligible:
        raise ValueError("local_estimate never enters master selection")
    for preferred in ("official", "cached", "demo"):
        subset = [w for w in eligible if w.get("source") == preferred]
        if subset:
            eligible = subset
            break

    if now is not None:
        now_dt = parse_datetime(now)
        unexpired = [
            w
            for w in eligible
            if parse_datetime(w.get("resets_at")) > now_dt
        ]
        if unexpired:
            eligible = unexpired

    def role_rank(w: Mapping[str, Any]) -> int:
        return ROLE_ORDER.get(w.get("role"), 99)

    indexed = list(enumerate(eligible))

    # 1) Over / blocked windows win immediately.
    over = [
        (idx, w)
        for idx, w in indexed
        if w.get("blocked") is True or float(w.get("used_pct", 0)) >= 100
    ]
    if over:
        _idx, chosen = min(
            over, key=lambda pair: (role_rank(pair[1]), pair[0])
        )
        return str(chosen["id"])

    # 2) Earliest reliable ETA among unblocked windows with trusted clock.
    if trusted and paces:
        eta_candidates: list[tuple[float, int, int, Mapping[str, Any]]] = []
        for idx, w in indexed:
            pace = paces.get(w.get("id"))
            if not isinstance(pace, Mapping):
                continue
            eta = pace.get("eta_minutes")
            if pace.get("reliable") is True and eta is not None:
                eta_candidates.append((float(eta), role_rank(w), idx, w))
        if eta_candidates:
            _eta, _rank, _idx, chosen = min(
                eta_candidates, key=lambda item: (item[0], item[1], item[2])
            )
            return str(chosen["id"])

    # 3) Lowest remaining percentage (highest used) wins.
    def remaining_key(pair: tuple[int, Mapping[str, Any]]) -> tuple[float, int, int]:
        idx, w = pair
        remaining = max(0.0, 100.0 - float(w.get("used_pct", 0)))
        return (remaining, role_rank(w), idx)

    _idx, chosen = min(indexed, key=remaining_key)
    return str(chosen["id"])


def derive_state(
    used_pct: int | float,
    *,
    blocked: bool = False,
    pace_status: str | None = None,
    trusted: bool = True,
    demo: bool = False,
    stale: Mapping[str, Any] | None = None,
    offline: bool = False,
) -> str:
    """Derive the expected L1 state from canonical fields.

    Priority (protocol 5.1): over/blocked > crit95 (>=95) > warn80 (>=80) >
    pace (EASE OFF with trusted clock) > normal. Demo/stale/offline override.
    """
    if demo:
        return "demo"
    if offline:
        return "offline"
    if stale is not None:
        return "stale"
    used = float(_require_number(used_pct, "used_pct"))
    if blocked or used >= 100:
        return "over"
    if used >= 95:
        return "crit95"
    if used >= 80:
        return "warn80"
    if trusted and pace_status == "ease_off":
        return "pace"
    return "normal"


def normalize_pace(
    pace: Mapping[str, Any] | None,
    *,
    master_window: Mapping[str, Any] | None,
    gap_pp: int | float | None,
    trusted: bool,
    allow_gap_default: bool = True,
) -> dict[str, Any]:
    """Normalize the pace block and enforce over/blocked/untrusted invariants."""
    hold = bool(
        master_window
        and (
            master_window.get("blocked") is True
            or float(master_window.get("used_pct", 0)) >= 100
        )
    )
    computed_gap: int | float | None
    if not trusted or not allow_gap_default:
        computed_gap = None
    else:
        computed_gap = gap_pp

    if pace is None:
        if hold:
            status = "hold"
        elif computed_gap is None:
            status = "unknown"
        elif computed_gap > 5:
            # EASE OFF entry threshold; the 2..5 pp band retains the prior
            # state at runtime, while a stateless build defaults to cruise.
            status = "ease_off"
        else:
            status = "cruise"
        return {
            "status": status,
            "burn_pp_per_h": 0.0,
            "eta_minutes": None,
            "reliable": False,
            "gap_pp": computed_gap,
            "sample_count": 0,
            "sample_span_min": 0,
        }

    if not isinstance(pace, Mapping):
        raise ValueError("pace must be an object")

    status = pace.get("status", "hold" if hold else "unknown")
    if status not in VALID_PACE_STATUSES:
        raise ValueError("invalid pace status")

    burn = _require_number(pace.get("burn_pp_per_h", 0), "burn_pp_per_h")
    if burn < 0 or burn > 1000:
        raise ValueError("burn_pp_per_h out of range")

    eta_raw = pace.get("eta_minutes")
    eta: int | None
    if eta_raw is None:
        eta = None
    else:
        eta = _require_int(eta_raw, "eta_minutes", 0, 10080)

    reliable = pace.get("reliable", False)
    if not isinstance(reliable, bool):
        raise ValueError("reliable must be a boolean")

    if "gap_pp" in pace:
        gap_raw = pace.get("gap_pp")
        gap_val = (
            None
            if gap_raw is None
            else _require_number(gap_raw, "gap_pp")
        )
    else:
        gap_val = computed_gap

    sample_count = _require_int(
        pace.get("sample_count", 0), "sample_count", 0, 2**31 - 1
    )
    sample_span = _require_number(
        pace.get("sample_span_min", 0), "sample_span_min"
    )
    if sample_span < 0:
        raise ValueError("sample_span_min must be >= 0")

    if not trusted:
        gap_val = None

    # Over / blocked windows always hold: no ETA, unreliable, status hold.
    if hold:
        status = "hold"
        eta = None
        reliable = False
    else:
        if not reliable:
            eta = None
        elif eta is None:
            reliable = False

    return {
        "status": status,
        "burn_pp_per_h": burn,
        "eta_minutes": eta,
        "reliable": reliable,
        "gap_pp": gap_val,
        "sample_count": sample_count,
        "sample_span_min": sample_span,
    }


# ---------------------------------------------------------------------------
# Snapshot sub-object normalization
# ---------------------------------------------------------------------------


def normalize_clock_trust(
    clock_trust: Mapping[str, Any] | None,
    *,
    observed_at: str,
    demo: bool = False,
) -> dict[str, Any]:
    """Normalize ``clock_trust`` to the schema whitelist."""
    if clock_trust is None:
        if demo:
            return {
                "trusted": True,
                "source": "demo",
                "synced_at": observed_at,
                "max_error_ms": 0,
            }
        return {
            "trusted": True,
            "source": DEFAULT_CLOCK_SOURCE,
            "synced_at": observed_at,
            "max_error_ms": 50,
        }
    if not isinstance(clock_trust, Mapping):
        raise ValueError("clock_trust must be an object")
    trusted = clock_trust.get("trusted", True)
    if not isinstance(trusted, bool):
        raise ValueError("clock_trust.trusted must be a boolean")
    source = clock_trust.get("source", "none" if not trusted else DEFAULT_CLOCK_SOURCE)
    if source not in VALID_CLOCK_SOURCES:
        raise ValueError("invalid clock_trust source")
    out: dict[str, Any] = {"trusted": trusted, "source": source}
    if "synced_at" in clock_trust:
        raw_synced = clock_trust.get("synced_at")
        out["synced_at"] = None if raw_synced is None else iso_z(raw_synced)
    if "max_error_ms" in clock_trust:
        raw_err = clock_trust.get("max_error_ms")
        out["max_error_ms"] = (
            None
            if raw_err is None
            else _require_int(raw_err, "clock_trust.max_error_ms", 0, 60000)
        )
    return out


def normalize_bridge(
    bridge: Mapping[str, Any] | None,
    *,
    observed_at: str,
    demo: bool = False,
) -> dict[str, Any]:
    """Normalize the bridge link block."""
    if bridge is None:
        return {
            "bridge_id": "bridge-demo" if demo else DEFAULT_BRIDGE_ID,
            "transport": "demo" if demo else "usb",
            "heartbeat_interval_s": DEFAULT_HEARTBEAT_INTERVAL_S,
            "last_heartbeat_at": observed_at,
            "missed_heartbeats": 0,
            "online": True,
        }
    if not isinstance(bridge, Mapping):
        raise ValueError("bridge must be an object")
    bridge_id = bridge.get("bridge_id", "bridge-demo" if demo else DEFAULT_BRIDGE_ID)
    _require_pattern(bridge_id, _BRIDGE_ID_RE, "bridge_id")
    if len(bridge_id) > 64:
        raise ValueError("bridge_id too long")
    transport = bridge.get("transport", "demo" if demo else "usb")
    if transport not in VALID_TRANSPORTS:
        raise ValueError("invalid bridge transport")
    interval = _require_int(
        bridge.get("heartbeat_interval_s", DEFAULT_HEARTBEAT_INTERVAL_S),
        "heartbeat_interval_s",
        5,
        5,
    )
    last_hb = bridge.get("last_heartbeat_at", observed_at)
    last_heartbeat_at = iso_z(last_hb)
    missed = _require_int(
        bridge.get("missed_heartbeats", 0), "missed_heartbeats", 0, 3
    )
    online = bridge.get("online", True)
    if not isinstance(online, bool):
        raise ValueError("bridge.online must be a boolean")
    return {
        "bridge_id": bridge_id,
        "transport": transport,
        "heartbeat_interval_s": interval,
        "last_heartbeat_at": last_heartbeat_at,
        "missed_heartbeats": missed,
        "online": online,
    }


def normalize_ledger(
    ledger: Mapping[str, Any] | None, *, default_period: str = "five_hour"
) -> dict[str, Any]:
    """Normalize the ledger aggregate block; cost is always an estimate."""
    if ledger is None:
        return {
            "tokens": 0,
            "cost_usd_est": 0.0,
            "estimated": True,
            "period": default_period,
        }
    if not isinstance(ledger, Mapping):
        raise ValueError("ledger must be an object")
    tokens = _require_int(ledger.get("tokens", 0), "tokens", 0, 2**63 - 1)
    cost = _require_number(ledger.get("cost_usd_est", 0.0), "cost_usd_est")
    if cost < 0:
        raise ValueError("cost_usd_est must be >= 0")
    estimated = ledger.get("estimated", True)
    if estimated is not True:
        raise ValueError("ledger.estimated must be true")
    period = ledger.get("period", default_period)
    if period not in VALID_LEDGER_PERIODS:
        raise ValueError("invalid ledger period")
    return {
        "tokens": tokens,
        "cost_usd_est": cost,
        "estimated": True,
        "period": period,
    }


def normalize_stale(stale: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if stale is None:
        return None
    if not isinstance(stale, Mapping):
        raise ValueError("stale must be an object")
    reason = stale.get("reason")
    if reason not in VALID_STALE_REASONS:
        raise ValueError("invalid stale reason")
    age_s = _require_int(stale.get("age_s"), "stale.age_s", 0, 2**31 - 1)
    ttl = _require_int(
        stale.get("snapshot_ttl_s", SNAPSHOT_TTL_S),
        "snapshot_ttl_s",
        SNAPSHOT_TTL_S,
        SNAPSHOT_TTL_S,
    )
    out: dict[str, Any] = {
        "reason": reason,
        "age_s": age_s,
        "snapshot_ttl_s": ttl,
    }
    if "missed_heartbeats" in stale:
        out["missed_heartbeats"] = _require_int(
            stale.get("missed_heartbeats"), "missed_heartbeats", 0, 3
        )
    return out


def normalize_alerts(alerts: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if alerts is None:
        return None
    if not isinstance(alerts, Mapping):
        raise ValueError("alerts must be an object")
    enabled = alerts.get("enabled", False)
    if not isinstance(enabled, bool):
        raise ValueError("alerts.enabled must be a boolean")
    out: dict[str, Any] = {"enabled": enabled}
    if "reason" in alerts and alerts.get("reason") is not None:
        reason = alerts.get("reason")
        if reason not in VALID_ALERT_REASONS:
            raise ValueError("invalid alerts reason")
        out["reason"] = reason
    return out


def normalize_derived(derived: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Whitelist fixture-only derived display strings."""
    if derived is None:
        return None
    if not isinstance(derived, Mapping):
        raise ValueError("derived must be an object")
    out: dict[str, Any] = {}
    for key in DERIVED_KEYS:
        if key not in derived:
            continue
        value = derived.get(key)
        if not isinstance(value, str):
            continue
        if key == "theme" and value not in VALID_DERIVED_THEMES:
            continue
        out[key] = value
    return out or None


def _make_snapshot_id(
    provider: str,
    windows: Sequence[Mapping[str, Any]],
    observed_at: str,
    source: str,
) -> str:
    material = {
        "provider": provider,
        "observed_at": observed_at,
        "source": source,
        "windows": [
            {
                "id": w["id"],
                "minutes": w["minutes"],
                "used_pct": w["used_pct"],
                "resets_at": w["resets_at"],
                "source": w["source"],
                "blocked": w["blocked"],
            }
            for w in windows
        ],
    }
    blob = json.dumps(material, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]
    slug = PROVIDER_META.get(provider, {}).get("slug", "snapshot")
    return f"{slug}-{digest}"


# ---------------------------------------------------------------------------
# Snapshot builder
# ---------------------------------------------------------------------------


def build_snapshot(
    provider: str,
    windows: Sequence[Mapping[str, Any]],
    *,
    observed_at: Any | None = None,
    evaluated_at: Any | None = None,
    utc_offset_minutes: int = DEFAULT_UTC_OFFSET_MINUTES,
    source: str | None = None,
    raw_source: str | None = None,
    agent_label: str | None = None,
    source_id: str | None = None,
    snapshot_id: str | None = None,
    sequence: int = 1,
    clock_trust: Mapping[str, Any] | None = None,
    bridge: Mapping[str, Any] | None = None,
    ledger: Mapping[str, Any] | None = None,
    pace: Mapping[str, Any] | None = None,
    paces: Mapping[str, Mapping[str, Any]] | None = None,
    stale: Mapping[str, Any] | None = None,
    alerts: Mapping[str, Any] | None = None,
    derived: Mapping[str, Any] | None = None,
    demo: bool = False,
    isolated_cache_key: str | None = None,
    preferred_master_window_id: str | None = None,
) -> dict[str, Any]:
    """Build a schema-v2 normalized Token Dial snapshot.

    - ``expires_at`` is always ``observed_at + 1800 s``.
    - ``overage_pct = max(0, round(master.used_pct) - 100)``.
    - ``master_window_id`` is derived with ``select_master_window``.
    - ``state`` is derived from thresholds / pace / clock / fresh flags.
    - Sample fixtures may pass ``evaluated_at`` and ``derived`` (fixture-only
      fields); live snapshots should omit them.
    - The 60 s master hysteresis is intentionally not modeled as a timer here
      (pure stateless builder). ``preferred_master_window_id`` optionally
      models the retained-master hint: it is kept unless a window is
      over/blocked (or resets_at expired under the caller's clock).
    """
    if not isinstance(demo, bool):
        raise ValueError("demo must be a boolean")

    # Resolve provider aliases such as "claude" -> "claude_code".
    resolved_provider = SOURCE_KEY_TO_PROVIDER.get(provider, provider)
    if resolved_provider not in VALID_PROVIDERS:
        raise ValueError("invalid provider")
    meta = PROVIDER_META[resolved_provider]

    observed_raw = observed_at if observed_at is not None else utc_now()
    observed = iso_z(observed_raw)
    expires = expires_at_for(observed)

    if not isinstance(windows, Sequence) or isinstance(windows, (str, bytes)):
        raise ValueError("windows must be a sequence")
    if not (1 <= len(windows) <= 3):
        raise ValueError("windows must contain 1-3 entries")
    norm_windows = [normalize_window(w) for w in windows]
    seen_ids: set[str] = set()
    for w in norm_windows:
        if w["id"] in seen_ids:
            raise ValueError("duplicate window id")
        seen_ids.add(w["id"])

    if demo:
        top_source = "demo"
        for w in norm_windows:
            w["source"] = "demo"
    else:
        top_source = source if source is not None else "official"
        if top_source == "demo":
            raise ValueError("source=demo is only allowed with demo=true")
        if top_source not in {"official", "local_estimate", "cached"}:
            raise ValueError("invalid source")
        if any(w["source"] == "demo" for w in norm_windows):
            raise ValueError("window source=demo requires demo=true")

    if isolated_cache_key is not None:
        if not demo:
            raise ValueError("isolated_cache_key is demo-only")
        if (
            not isinstance(isolated_cache_key, str)
            or not (1 <= len(isolated_cache_key) <= 64)
            or not _DEMO_KEY_RE.match(isolated_cache_key)
        ):
            raise ValueError("invalid isolated_cache_key")
    elif demo:
        isolated_cache_key = f"token-dial-demo-{meta['slug']}"

    resolved_raw_source = raw_source
    if resolved_raw_source is None:
        resolved_raw_source = (
            "host_demo_fixture" if demo else meta["raw_source"]
        )
    if resolved_raw_source not in VALID_RAW_SOURCES:
        raise ValueError("invalid raw_source")

    resolved_agent_label = agent_label if agent_label is not None else meta["agent_label"]
    if resolved_agent_label not in VALID_AGENT_LABELS:
        raise ValueError("invalid agent_label")

    resolved_source_id = source_id if source_id is not None else meta["source_id"]
    if not isinstance(resolved_source_id, str) or not (1 <= len(resolved_source_id) <= 32):
        raise ValueError("invalid source_id")
    _require_pattern(resolved_source_id, _SOURCE_ID_RE, "source_id")

    offset = _require_int(utc_offset_minutes, "utc_offset_minutes", -720, 840)
    seq = _require_int(sequence, "sequence", 1, 2**53)

    clock_norm = normalize_clock_trust(
        clock_trust, observed_at=observed, demo=demo
    )
    trusted = bool(clock_norm["trusted"])

    bridge_norm = normalize_bridge(bridge, observed_at=observed, demo=demo)
    offline = (not bridge_norm["online"]) or bridge_norm["missed_heartbeats"] >= 3

    stale_norm = normalize_stale(stale)

    eval_dt = parse_datetime(evaluated_at) if evaluated_at is not None else parse_datetime(observed)
    evaluated_norm = iso_z(eval_dt) if evaluated_at is not None else None

    # Selection paces: if a single pace is supplied without a per-window map,
    # associate it with the primary/five_hour window (the mock convention).
    selection_paces: dict[str, Mapping[str, Any]] = {}
    if paces:
        for wid, p in paces.items():
            if isinstance(p, Mapping):
                selection_paces[wid] = p
    elif pace is not None:
        target = next(
            (w for w in norm_windows if w["id"] == "five_hour"), None
        ) or next(
            (w for w in norm_windows if w["role"] == "primary"), norm_windows[0]
        )
        selection_paces[target["id"]] = pace

    master_id = select_master_window(
        norm_windows,
        paces=selection_paces,
        trusted=trusted,
    )
    if preferred_master_window_id is not None:
        preferred = next(
            (w for w in norm_windows if w["id"] == preferred_master_window_id),
            None,
        )
        if preferred is not None and preferred.get("source") != "local_estimate":
            over_or_blocked = any(
                w.get("source") != "local_estimate"
                and (
                    w.get("blocked") is True
                    or float(w.get("used_pct", 0)) >= 100
                )
                for w in norm_windows
            )
            # Retained-master hysteresis hint: keep the previous master unless
            # a window is over/blocked (immediate pre-emption).
            if not over_or_blocked:
                master_id = preferred_master_window_id
    master_window = next(w for w in norm_windows if w["id"] == master_id)

    # Effective pace belongs to the selected master window.
    effective_pace: Mapping[str, Any] | None = selection_paces.get(master_id)
    if effective_pace is None and pace is not None and not paces:
        # Auto-assigned pace was for a different window; do not misattribute it.
        effective_pace = None

    gap = (
        compute_gap_pp(
            master_window["used_pct"],
            master_window["resets_at"],
            master_window["minutes"],
            eval_dt,
        )
        if trusted
        else None
    )
    pace_norm = normalize_pace(
        effective_pace,
        master_window=master_window,
        gap_pp=gap,
        trusted=trusted,
        allow_gap_default=not offline and stale_norm is None,
    )

    overage = compute_overage_pct(master_window["used_pct"])
    state = derive_state(
        master_window["used_pct"],
        blocked=bool(master_window.get("blocked")),
        pace_status=pace_norm["status"],
        trusted=trusted,
        demo=demo,
        stale=stale_norm,
        offline=offline,
    )

    default_period = {
        "five_hour": "five_hour",
        "seven_day": "seven_day",
    }.get(master_id, "session")
    ledger_norm = normalize_ledger(ledger, default_period=default_period)

    alerts_norm: dict[str, Any] | None
    if demo:
        alerts_norm = {"enabled": False, "reason": "demo"}
    elif offline:
        supplied = normalize_alerts(alerts)
        alerts_norm = {
            "enabled": False,
            "reason": (supplied or {}).get("reason", "offline"),
        }
    elif stale_norm is not None:
        supplied = normalize_alerts(alerts)
        alerts_norm = {
            "enabled": False,
            "reason": (supplied or {}).get("reason", "stale"),
        }
    elif not trusted:
        supplied = normalize_alerts(alerts)
        alerts_norm = {
            "enabled": False,
            "reason": (supplied or {}).get("reason", "clock_untrusted"),
        }
    else:
        alerts_norm = normalize_alerts(alerts)

    derived_norm = normalize_derived(derived)

    resolved_snapshot_id = snapshot_id
    if resolved_snapshot_id is None:
        resolved_snapshot_id = _make_snapshot_id(
            resolved_provider, norm_windows, observed, top_source
        )
    if (
        not isinstance(resolved_snapshot_id, str)
        or not (1 <= len(resolved_snapshot_id) <= 64)
        or not _SNAPSHOT_ID_RE.match(resolved_snapshot_id)
    ):
        raise ValueError("invalid snapshot_id")

    snapshot: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "snapshot_id": resolved_snapshot_id,
        "sequence": seq,
        "state": state,
        "provider": resolved_provider,
        "agent_label": resolved_agent_label,
        "source_id": resolved_source_id,
        "source": top_source,
        "raw_source": resolved_raw_source,
        "observed_at": observed,
        "expires_at": expires,
    }
    if evaluated_norm is not None:
        snapshot["evaluated_at"] = evaluated_norm
    snapshot.update(
        {
            "utc_offset_minutes": offset,
            "clock_trust": clock_norm,
            "master_window_id": master_id,
            "overage_pct": overage,
            "windows": norm_windows,
            "pace": pace_norm,
            "ledger": ledger_norm,
            "bridge": bridge_norm,
        }
    )
    if stale_norm is not None:
        snapshot["stale"] = stale_norm
    if demo:
        snapshot["demo"] = True
        snapshot["isolated_cache_key"] = isolated_cache_key
    if alerts_norm is not None:
        snapshot["alerts"] = alerts_norm
    if derived_norm is not None:
        snapshot["derived"] = derived_norm
    return snapshot


# ---------------------------------------------------------------------------
# Optional schema validation (requires jsonschema when called)
# ---------------------------------------------------------------------------


def load_schema(schema_path: str | Path | None = None) -> dict[str, Any]:
    path = Path(schema_path) if schema_path is not None else SCHEMA_PATH
    return json.loads(path.read_text(encoding="utf-8"))


def validate_snapshot(
    snapshot: Mapping[str, Any],
    schema: Mapping[str, Any] | None = None,
) -> None:
    """Validate a snapshot against mock/schema.json (Draft 2020-12).

    Raises RuntimeError if jsonschema is not installed, ValueError/ValidationError
    on schema violation. Only used by callers/tests; build_snapshot itself has
    no third-party dependency.
    """
    try:
        from jsonschema import Draft202012Validator, FormatChecker
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("jsonschema is not installed") from exc
    schema_obj = schema if schema is not None else load_schema()
    validator = Draft202012Validator(schema_obj, format_checker=FormatChecker())
    validator.validate(dict(snapshot))
