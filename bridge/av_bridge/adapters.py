"""Token Dial v2 data-source adapters (Claude Code / Codex / OpenCode).

Pure standard-library adapters that map upstream quota payloads to normalized
schema-v2 snapshots:

  - Claude Code statusline ``rate_limits.five_hour/seven_day``
  - Codex rollout ``token_count.rate_limits.primary/secondary[/extra]``
  - OpenCode Go official usage ``rolling/weekly/monthly`` (wrappers ``usage``
    or local OpenAPI ``go``)

Rules enforced here:
  - Only whitelisted fields are extracted; unknown upstream fields are ignored
    and never forwarded. Credentials/tokens/env vars are never read or logged.
  - Missing/invalid official data never results in a fabricated 0% window:
    absent data returns None, malformed/HTTP-error data raises ``AdapterError``
    with a fixed error code and no upstream body.
  - ``opencode stats --json`` is local statistics only and is exposed through
    ``opencode_local_estimate(stats)`` with ``source="local_estimate"`` and
    ``raw_source="opencode_stats.local_estimate"``; it never yields quota
    windows, remaining %, or a master window.
  - Sample fallback reads ``mock/snapshot_<source>_normal.json`` (Codex falls
    back to ``snapshot_codex_pace.json``) and preserves the fixture provider,
    ``evaluated_at`` and ``derived`` fixture-only blocks.

CLI:
  python -m av_bridge.adapters --source all --out bridge/out
  python -m av_bridge.adapters --source opencode --payload payload.json
  python -m av_bridge.adapters --source claude --sample --out <dir>
``--out`` defaults to ``bridge/out`` next to this package.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import tempfile
from datetime import timedelta
from pathlib import Path
from typing import Any, Mapping

try:  # package import (python -m av_bridge.adapters / tests)
    from .snapshot import (
        DEFAULT_UTC_OFFSET_MINUTES,
        MOCK_DIR,
        PROVIDER_META,
        SOURCE_KEY_TO_PROVIDER,
        build_snapshot,
        iso_z,
        label_for_minutes,
        make_window,
        parse_datetime,
        utc_now,
    )
except ImportError:  # pragma: no cover - direct script execution fallback
    from snapshot import (  # type: ignore[no-redef]
        DEFAULT_UTC_OFFSET_MINUTES,
        MOCK_DIR,
        PROVIDER_META,
        SOURCE_KEY_TO_PROVIDER,
        build_snapshot,
        iso_z,
        label_for_minutes,
        make_window,
        parse_datetime,
        utc_now,
    )

SOURCE_KEYS: tuple[str, ...] = ("claude", "codex", "opencode")
SOURCE_ALIASES = {
    "claude": "claude",
    "claude_code": "claude",
    "claude-code": "claude",
    "claude code": "claude",
    "codex": "codex",
    "opencode": "opencode",
    "open-code": "opencode",
    "open_code": "opencode",
}

# bridge/out next to this package's parent (bridge/av_bridge/adapters.py -> bridge/out)
DEFAULT_OUT_DIR = Path(__file__).resolve().parent.parent / "out"

_SAMPLE_FILENAMES = {
    "claude": ("snapshot_claude_normal.json",),
    "codex": ("snapshot_codex_normal.json", "snapshot_codex_pace.json"),
    "opencode": ("snapshot_opencode_normal.json",),
}

_EPOCH_MS_THRESHOLD = 1e11

_USED_KEYS = (
    "used_percentage",
    "used_percent",
    "usedPercent",
    "used_pct",
    "usedPct",
    "percent",
    "utilization",
)
_MINUTES_KEYS = ("window_minutes", "windowMinutes", "minutes")
_RESET_ABS_KEYS = ("resets_at", "resetsAt", "reset_at", "resetAt")
_RESET_REL_KEYS = (
    "resets_in_seconds",
    "resetsInSeconds",
    "reset_in_seconds",
    "resetInSeconds",
)
_BLOCKED_BOOL_KEYS = (
    "blocked",
    "limited",
    "limit_reached",
    "limitReached",
    "exceeded",
    "is_limited",
    "isLimited",
)
_BLOCKED_STATUS_VALUES = frozenset(
    {"rate-limited", "rate_limited", "limited", "exhausted", "blocked"}
)

_ERROR_STATUS_CODES = {
    401: "unauthorized",
    403: "forbidden",
    420: "rate_limited",
    429: "rate_limited",
}

_BUILD_OPTION_KEYS = frozenset(
    {
        "utc_offset_minutes",
        "clock_trust",
        "bridge",
        "ledger",
        "pace",
        "paces",
        "stale",
        "alerts",
        "derived",
        "evaluated_at",
        "demo",
        "isolated_cache_key",
        "preferred_master_window_id",
    }
)

_OPENCODE_WINDOWS = (
    ("rolling", "five_hour", "primary", "5H", 300),
    ("weekly", "seven_day", "weekly", "WK", 10080),
    ("monthly", "extra_monthly", "extra", "30D", 43200),
)

_UNSET = object()


class AdapterError(ValueError):
    """Normalized adapter failure with a fixed, payload-free error code."""

    def __init__(self, code: str, message: str | None = None) -> None:
        self.code = code
        super().__init__(message or code)


# ---------------------------------------------------------------------------
# Low-level extraction helpers (whitelist only, no raw-data echoing)
# ---------------------------------------------------------------------------


def _clean_number(value: Any) -> int | float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AdapterError("invalid_window")
    if not math.isfinite(value):
        raise AdapterError("invalid_window")
    return value


def _extract_used(obj: Mapping[str, Any]) -> int | float:
    for key in _USED_KEYS:
        if key in obj and obj[key] is not None:
            used = _clean_number(obj[key])
            if used < 0 or used > 200:
                raise AdapterError("invalid_window")
            return used
    raise AdapterError("missing_fields")


def _extract_minutes(obj: Mapping[str, Any]) -> int:
    for key in _MINUTES_KEYS:
        if key in obj and obj[key] is not None:
            raw = obj[key]
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                raise AdapterError("invalid_window")
            if isinstance(raw, float):
                if not math.isfinite(raw) or not raw.is_integer():
                    raise AdapterError("invalid_window")
                raw = int(raw)
            if raw < 1 or raw > 44640:
                raise AdapterError("invalid_window")
            return int(raw)
    raise AdapterError("missing_fields")


def _reset_to_iso(value: Any) -> str:
    if value is None:
        raise AdapterError("missing_fields")
    if isinstance(value, bool):
        raise AdapterError("invalid_window")
    if isinstance(value, (int, float)):
        if not math.isfinite(value) or value <= 0:
            raise AdapterError("invalid_window")
        number = float(value)
        if abs(number) >= _EPOCH_MS_THRESHOLD:
            number /= 1000.0
        try:
            return iso_z(number)
        except ValueError as exc:
            raise AdapterError("invalid_window") from exc
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise AdapterError("missing_fields")
        if re.fullmatch(r"\d+(?:\.\d+)?", text):
            try:
                number = float(text)
            except ValueError as exc:
                raise AdapterError("invalid_window") from exc
            if number <= 0 or not math.isfinite(number):
                raise AdapterError("invalid_window")
            if abs(number) >= _EPOCH_MS_THRESHOLD:
                number /= 1000.0
            try:
                return iso_z(number)
            except ValueError as exc:
                raise AdapterError("invalid_window") from exc
        try:
            return iso_z(text)
        except ValueError as exc:
            raise AdapterError("invalid_window") from exc
    raise AdapterError("invalid_window")


def _extract_reset(
    obj: Mapping[str, Any],
    observed_dt: Any,
    *,
    allow_relative: bool = False,
) -> str:
    for key in _RESET_ABS_KEYS:
        if key in obj and obj[key] is not None:
            return _reset_to_iso(obj[key])
    if allow_relative:
        for key in _RESET_REL_KEYS:
            if key in obj and obj[key] is not None:
                seconds = _clean_number(obj[key])
                if seconds < 0 or seconds > 10 * 365 * 24 * 3600:
                    raise AdapterError("invalid_window")
                try:
                    return iso_z(
                        parse_datetime(observed_dt)
                        + timedelta(seconds=float(seconds))
                    )
                except ValueError as exc:
                    raise AdapterError("invalid_window") from exc
    raise AdapterError("missing_fields")


def _is_blocked(obj: Mapping[str, Any]) -> bool:
    for key in _BLOCKED_BOOL_KEYS:
        value = obj.get(key)
        if value is True:
            return True
    status = obj.get("status")
    if isinstance(status, str) and status.strip().lower() in _BLOCKED_STATUS_VALUES:
        return True
    return False


def _detect_error_envelope(payload: Any, depth: int = 0) -> str | None:
    """Map HTTP/error envelopes to a fixed code without echoing upstream text."""
    if not isinstance(payload, Mapping) or depth > 2:
        return None
    for key in ("status_code", "statusCode", "http_status", "httpStatus", "code"):
        value = payload.get(key)
        if (
            isinstance(value, int)
            and not isinstance(value, bool)
            and value in _ERROR_STATUS_CODES
        ):
            return _ERROR_STATUS_CODES[value]
    status = payload.get("status")
    if (
        isinstance(status, int)
        and not isinstance(status, bool)
        and status in _ERROR_STATUS_CODES
    ):
        return _ERROR_STATUS_CODES[status]
    if isinstance(status, str):
        lowered = status.strip().lower()
        if lowered.isdigit() and int(lowered) in _ERROR_STATUS_CODES:
            return _ERROR_STATUS_CODES[int(lowered)]
        if lowered in ("rate_limited", "rate-limited"):
            return "rate_limited"
        if lowered == "unauthorized":
            return "unauthorized"
        if lowered == "forbidden":
            return "forbidden"
        if lowered in ("error", "upstream_error"):
            return "upstream_error"
    error = payload.get("error")
    if isinstance(error, Mapping):
        return _detect_error_envelope(error, depth + 1) or "upstream_error"
    if isinstance(error, str) and error.strip():
        text = error.strip().lower()
        if ("rate" in text and "limit" in text) or "429" in text or "420" in text:
            return "rate_limited"
        if "unauthor" in text or "401" in text:
            return "unauthorized"
        if "forbid" in text or "403" in text:
            return "forbidden"
        return "upstream_error"
    if isinstance(error, int) and not isinstance(error, bool):
        if error in _ERROR_STATUS_CODES:
            return _ERROR_STATUS_CODES[error]
        return "upstream_error"
    if "errors" in payload and payload.get("errors"):
        return "upstream_error"
    if payload.get("ok") is False:
        return "upstream_error"
    return None


def _normalize_source_key(source: str) -> str:
    if not isinstance(source, str):
        raise AdapterError("unknown_source")
    key = SOURCE_ALIASES.get(source.strip().lower())
    if key is None or key not in SOURCE_KEYS:
        raise AdapterError("unknown_source")
    return key


def _resolve_observed(
    payload: Mapping[str, Any], explicit: Any | None
) -> Any:
    """Resolve observation time: explicit kwarg, payload timestamp, else now."""
    if explicit is not None:
        try:
            return parse_datetime(explicit).replace(microsecond=0)
        except ValueError as exc:
            raise AdapterError("invalid_payload") from exc

    candidates: list[Any] = []
    for key in ("observed_at", "timestamp"):
        if payload.get(key) is not None:
            candidates.append(payload[key])
    inner = payload.get("payload")
    if isinstance(inner, Mapping) and inner.get("timestamp") is not None:
        candidates.append(inner["timestamp"])
    nested = payload.get("token_count")
    if isinstance(nested, Mapping) and nested.get("timestamp") is not None:
        candidates.append(nested["timestamp"])
    for value in candidates:
        try:
            return parse_datetime(value).replace(microsecond=0)
        except ValueError:
            continue
    return utc_now().replace(microsecond=0)


def _is_v2_snapshot(payload: Any) -> bool:
    return (
        isinstance(payload, Mapping)
        and payload.get("schema_version") == 2
        and isinstance(payload.get("windows"), list)
    )


def _slugify(value: Any, fallback: str) -> str:
    if isinstance(value, str):
        slug = re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")
        if slug and slug[0].isalpha():
            return slug[:28]
    return fallback


def _sanitize_label(value: Any) -> str | None:
    if isinstance(value, str):
        label = re.sub(r"[^A-Za-z0-9]+", "", value).upper()
        if 1 <= len(label) <= 8:
            return label
    return None


# ---------------------------------------------------------------------------
# Fixture rebuild (schema-v2 sample files)
# ---------------------------------------------------------------------------


def _snapshot_from_v2(
    source_key: str,
    fixture: Mapping[str, Any],
    *,
    observed_at: Any | None = None,
    sequence: int | None = None,
    snapshot_id: str | None = None,
    **options: Any,
) -> dict[str, Any]:
    """Rebuild a normalized snapshot from a v2 fixture, preserving provider.

    Fixture-only ``evaluated_at`` and ``derived`` are kept so sample outputs are
    marked as fixtures; live snapshots omit them. ``provider`` is preserved from
    the fixture (never rewritten to another source).
    """
    if not isinstance(fixture, Mapping):
        raise AdapterError("invalid_fixture")
    provider = fixture.get("provider") or SOURCE_KEY_TO_PROVIDER[source_key]
    windows = fixture.get("windows")
    if not isinstance(windows, list) or not windows:
        raise AdapterError("missing_fields")

    obs = observed_at if observed_at is not None else fixture.get("observed_at")
    if obs is None:
        obs = utc_now().replace(microsecond=0)

    resolved_sequence = (
        sequence if sequence is not None else fixture.get("sequence", 1)
    )
    resolved_snapshot_id = (
        snapshot_id if snapshot_id is not None else fixture.get("snapshot_id")
    )

    build_kwargs: dict[str, Any] = {
        "provider": provider,
        "windows": windows,
        "observed_at": obs,
        "sequence": resolved_sequence,
        "snapshot_id": resolved_snapshot_id,
        "utc_offset_minutes": fixture.get(
            "utc_offset_minutes", DEFAULT_UTC_OFFSET_MINUTES
        ),
        "source": fixture.get("source"),
        "raw_source": fixture.get("raw_source"),
        "agent_label": fixture.get("agent_label"),
        "source_id": fixture.get("source_id"),
        "clock_trust": fixture.get("clock_trust"),
        "bridge": fixture.get("bridge"),
        "ledger": fixture.get("ledger"),
        "pace": fixture.get("pace"),
        "stale": fixture.get("stale"),
        "alerts": fixture.get("alerts"),
        "derived": fixture.get("derived"),
        "demo": bool(fixture.get("demo", False)),
        "isolated_cache_key": fixture.get("isolated_cache_key"),
        "preferred_master_window_id": fixture.get("master_window_id"),
    }
    if fixture.get("evaluated_at") is not None:
        build_kwargs["evaluated_at"] = fixture["evaluated_at"]
    if fixture.get("pace") is not None and fixture.get("master_window_id"):
        build_kwargs["paces"] = {
            fixture["master_window_id"]: fixture["pace"]
        }

    for key, value in options.items():
        if key not in _BUILD_OPTION_KEYS:
            raise TypeError(f"unexpected option: {key}")
        build_kwargs[key] = value

    try:
        return build_snapshot(**build_kwargs)
    except ValueError as exc:
        raise AdapterError("invalid_fixture") from exc


# ---------------------------------------------------------------------------
# Generic snapshot finishing
# ---------------------------------------------------------------------------


def _finish_snapshot(
    source_key: str,
    windows: list[dict[str, Any]],
    *,
    observed_dt: Any,
    sequence: int | None,
    snapshot_id: str | None,
    options: Mapping[str, Any],
    ledger_hint: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    provider = SOURCE_KEY_TO_PROVIDER[source_key]
    meta = PROVIDER_META[provider]
    build_kwargs: dict[str, Any] = {
        "provider": provider,
        "windows": windows,
        "observed_at": observed_dt,
        "sequence": sequence if sequence is not None else 1,
        "snapshot_id": snapshot_id,
        "raw_source": meta["raw_source"],
        "agent_label": meta["agent_label"],
        "source_id": meta["source_id"],
        "source": "official",
    }
    if ledger_hint is not None:
        build_kwargs["ledger"] = dict(ledger_hint)
    for key, value in options.items():
        if key not in _BUILD_OPTION_KEYS:
            raise TypeError(f"unexpected option: {key}")
        build_kwargs[key] = value
    try:
        return build_snapshot(**build_kwargs)
    except ValueError as exc:
        raise AdapterError("invalid_window") from exc


# ---------------------------------------------------------------------------
# Claude Code adapter (statusline rate_limits)
# ---------------------------------------------------------------------------


def adapt_claude(
    payload: Mapping[str, Any] | None,
    *,
    observed_at: Any | None = None,
    sequence: int | None = None,
    snapshot_id: str | None = None,
    **options: Any,
) -> dict[str, Any] | None:
    """Adapt Claude Code official statusline ``rate_limits`` to a v2 snapshot.

    ``five_hour`` -> five_hour/primary/5H/300, ``seven_day`` ->
    seven_day/weekly/WK/10080. ``used_percentage`` (or ``used_pct``) is used %.
    Returns None when no official rate_limits data is present; raises
    AdapterError for malformed windows or error envelopes. Never fabricates
    official rows.
    """
    if payload is None:
        return None
    if not isinstance(payload, Mapping):
        raise AdapterError("invalid_payload")
    if _is_v2_snapshot(payload):
        return _snapshot_from_v2(
            "claude",
            payload,
            observed_at=observed_at,
            sequence=sequence,
            snapshot_id=snapshot_id,
            **options,
        )
    error = _detect_error_envelope(payload)
    if error is not None:
        raise AdapterError(error)

    rate = payload.get("rate_limits")
    if rate is None and any(k in payload for k in ("five_hour", "seven_day")):
        rate = payload
    if rate is None:
        return None
    if not isinstance(rate, Mapping):
        raise AdapterError("invalid_payload")
    if not any(rate.get(k) is not None for k in ("five_hour", "seven_day")):
        return None

    observed_dt = _resolve_observed(payload, observed_at)
    windows: list[dict[str, Any]] = []
    specs = (
        ("five_hour", "five_hour", "primary", "5H", 300),
        ("seven_day", "seven_day", "weekly", "WK", 10080),
    )
    for key, wid, role, label, minutes in specs:
        obj = rate.get(key)
        if obj is None:
            continue
        if not isinstance(obj, Mapping):
            raise AdapterError("invalid_payload")
        if not obj:
            # Empty placeholder object: treat as missing window, never 0%.
            continue
        used = _extract_used(obj)
        resets_at = _extract_reset(obj, observed_dt, allow_relative=False)
        blocked = _is_blocked(obj)
        try:
            windows.append(
                make_window(
                    wid,
                    used_pct=used,
                    resets_at=resets_at,
                    role=role,
                    label=label,
                    minutes=minutes,
                    source="official",
                    blocked=blocked,
                )
            )
        except ValueError as exc:
            raise AdapterError("invalid_window") from exc
    if not windows:
        return None

    ledger_hint = None
    cost = payload.get("cost")
    if isinstance(cost, Mapping) and isinstance(
        cost.get("total_cost_usd"), (int, float)
    ) and not isinstance(cost.get("total_cost_usd"), bool):
        val = cost.get("total_cost_usd")
        if math.isfinite(val) and val >= 0:
            ledger_hint = {
                "tokens": 0,
                "cost_usd_est": val,
                "estimated": True,
                "period": "session",
            }

    return _finish_snapshot(
        "claude",
        windows,
        observed_dt=observed_dt,
        sequence=sequence,
        snapshot_id=snapshot_id,
        options=options,
        ledger_hint=ledger_hint,
    )


# ---------------------------------------------------------------------------
# Codex adapter (rollout token_count.rate_limits)
# ---------------------------------------------------------------------------


def _codex_rate_limits(payload: Mapping[str, Any]) -> Mapping[str, Any] | None:
    direct = payload.get("rate_limits")
    if isinstance(direct, Mapping):
        return direct
    if direct is not None:
        raise AdapterError("invalid_payload")

    nested = payload.get("token_count")
    if isinstance(nested, Mapping):
        nested_rl = nested.get("rate_limits")
        if isinstance(nested_rl, Mapping):
            return nested_rl
        if nested_rl is not None:
            raise AdapterError("invalid_payload")

    inner = payload.get("payload")
    if isinstance(inner, Mapping):
        inner_rl = inner.get("rate_limits")
        if isinstance(inner_rl, Mapping):
            return inner_rl
        if inner_rl is not None:
            raise AdapterError("invalid_payload")
        info = inner.get("info")
        if isinstance(info, Mapping):
            info_rl = info.get("rate_limits")
            if isinstance(info_rl, Mapping):
                return info_rl
            if info_rl is not None:
                raise AdapterError("invalid_payload")
        inner_tc = inner.get("token_count")
        if isinstance(inner_tc, Mapping):
            tc_rl = inner_tc.get("rate_limits")
            if isinstance(tc_rl, Mapping):
                return tc_rl
            if tc_rl is not None:
                raise AdapterError("invalid_payload")

    if any(k in payload for k in ("primary", "secondary", "extra", "tertiary")):
        return payload
    return None


def _codex_extra_identity(
    obj: Mapping[str, Any], minutes: int
) -> tuple[str, str]:
    raw_id = obj.get("id") or obj.get("slug") or obj.get("name")
    fallback = "monthly" if minutes == 43200 else f"w{minutes}m"
    slug = _slugify(raw_id, fallback)
    wid = slug if slug.startswith("extra_") else f"extra_{slug}"
    wid = wid[:32].rstrip("_") or "extra_window"
    label = (
        _sanitize_label(obj.get("label"))
        or _sanitize_label(obj.get("name"))
        or label_for_minutes(minutes, "extra")
    )
    return wid, label


def adapt_codex(
    payload: Mapping[str, Any] | None,
    *,
    observed_at: Any | None = None,
    sequence: int | None = None,
    snapshot_id: str | None = None,
    **options: Any,
) -> dict[str, Any] | None:
    """Adapt Codex rollout ``token_count.rate_limits`` to a v2 snapshot.

    Accepts ``rate_limits`` at top level, under ``token_count.rate_limits``,
    or under an event envelope ``payload.rate_limits`` / ``payload.info``.
    ``primary``/``secondary``/``extra`` (or ``tertiary``) map through
    ``window_minutes`` -> ``minutes``; ``used_percent`` -> ``used_pct``;
    epoch/ISO resets or ``resets_in_seconds`` -> UTC ISO reset.
    Returns None when no official rate_limits data is present.
    """
    if payload is None:
        return None
    if not isinstance(payload, Mapping):
        raise AdapterError("invalid_payload")
    if _is_v2_snapshot(payload):
        return _snapshot_from_v2(
            "codex",
            payload,
            observed_at=observed_at,
            sequence=sequence,
            snapshot_id=snapshot_id,
            **options,
        )
    error = _detect_error_envelope(payload)
    if error is not None:
        raise AdapterError(error)

    rate = _codex_rate_limits(payload)
    if rate is None:
        return None
    if not rate:
        return None

    observed_dt = _resolve_observed(payload, observed_at)
    windows: list[dict[str, Any]] = []
    specs = (
        ("primary", "primary"),
        ("secondary", "weekly"),
        ("extra", "extra"),
        ("tertiary", "extra"),
    )
    for key, kind in specs:
        if key not in rate:
            continue
        obj = rate.get(key)
        if obj is None:
            continue
        if not isinstance(obj, Mapping):
            raise AdapterError("invalid_payload")
        if not obj:
            raise AdapterError("missing_fields")
        used = _extract_used(obj)
        minutes = _extract_minutes(obj)
        resets_at = _extract_reset(obj, observed_dt, allow_relative=True)
        blocked = _is_blocked(obj)
        if kind == "primary":
            wid = "five_hour"
            role = "primary"
            label = label_for_minutes(minutes, role)
        elif kind == "weekly":
            wid = "seven_day"
            role = "weekly"
            label = label_for_minutes(minutes, role)
        else:
            wid, label = _codex_extra_identity(obj, minutes)
            role = "extra"
        try:
            windows.append(
                make_window(
                    wid,
                    used_pct=used,
                    resets_at=resets_at,
                    role=role,
                    label=label,
                    minutes=minutes,
                    source="official",
                    blocked=blocked,
                )
            )
        except ValueError as exc:
            raise AdapterError("invalid_window") from exc
    if not windows:
        return None

    return _finish_snapshot(
        "codex",
        windows,
        observed_dt=observed_dt,
        sequence=sequence,
        snapshot_id=snapshot_id,
        options=options,
    )


# ---------------------------------------------------------------------------
# OpenCode adapter (official Go usage only; stats is estimate-only)
# ---------------------------------------------------------------------------


def _opencode_container(
    payload: Mapping[str, Any],
) -> Mapping[str, Any] | None:
    for wrapper in ("usage", "go"):
        if wrapper in payload:
            value = payload.get(wrapper)
            if value is None:
                return None
            if not isinstance(value, Mapping):
                raise AdapterError("invalid_payload")
            return value
    if any(k in payload for k in ("rolling", "weekly", "monthly")):
        return payload
    data = payload.get("data")
    if isinstance(data, Mapping):
        if (
            "usage" in data
            or "go" in data
            or any(k in data for k in ("rolling", "weekly", "monthly"))
        ):
            return _opencode_container(data)
    return None


def _looks_like_opencode_stats(payload: Mapping[str, Any]) -> bool:
    """Heuristic for `opencode stats --json` payloads (never official quota)."""
    if any(
        k in payload
        for k in ("usage", "go", "rolling", "weekly", "monthly", "data", "limits")
    ):
        return False
    stat_keys = (
        "tokens",
        "total_tokens",
        "totalTokens",
        "cost",
        "total_cost",
        "totalCost",
        "sessions",
        "totalSessions",
        "messages",
        "totalMessages",
    )
    return any(k in payload for k in stat_keys)


def adapt_opencode(
    payload: Mapping[str, Any] | None,
    *,
    observed_at: Any | None = None,
    sequence: int | None = None,
    snapshot_id: str | None = None,
    **options: Any,
) -> dict[str, Any] | None:
    """Adapt OpenCode Go official usage to a v2 snapshot.

    Accepts either the Go usage envelope
    ``{"usage": {"rolling": {"status": "ok|rate-limited", "percent": 30,
    "resetsAt": ...}, "weekly": ..., "monthly": ...}}`` or the local OpenAPI
    shape ``{"go": {"rolling": {"percent": 14, "limited": false,
    "resetsAt": epoch_ms}, ...}}`` (also flat rolling/weekly/monthly).

    Mapping: rolling -> five_hour (5H, 300), weekly -> seven_day (WK, 10080),
    monthly -> extra_monthly (30D, extra, 43200). ``percent`` is *used* pct.
    ``status="rate-limited"`` / ``limited=true`` marks the window blocked
    (preserving raw used_pct). HTTP 401/403/420/429 envelopes raise
    AdapterError with fixed codes. Missing required fields raise AdapterError;
    absent official data returns None. ``opencode stats`` payloads return None
    and must use ``opencode_local_estimate`` instead.
    """
    if payload is None:
        return None
    if not isinstance(payload, Mapping):
        raise AdapterError("invalid_payload")
    if _is_v2_snapshot(payload):
        return _snapshot_from_v2(
            "opencode",
            payload,
            observed_at=observed_at,
            sequence=sequence,
            snapshot_id=snapshot_id,
            **options,
        )
    error = _detect_error_envelope(payload)
    if error is not None:
        raise AdapterError(error)
    if _looks_like_opencode_stats(payload):
        return None

    container = _opencode_container(payload)
    if container is None or not container:
        return None
    container_error = _detect_error_envelope(container)
    if container_error is not None:
        raise AdapterError(container_error)

    observed_dt = _resolve_observed(payload, observed_at)
    windows: list[dict[str, Any]] = []
    for key, wid, role, label, minutes in _OPENCODE_WINDOWS:
        if key not in container:
            continue
        obj = container.get(key)
        if obj is None:
            continue
        if not isinstance(obj, Mapping):
            raise AdapterError("invalid_payload")
        if not obj:
            raise AdapterError("missing_fields")

        status_value = obj.get("status")
        if isinstance(status_value, str):
            status_lower = status_value.strip().lower()
            if status_lower in ("error", "unavailable"):
                raise AdapterError("upstream_error")
        used = _extract_used(obj)
        resets_at = _extract_reset(obj, observed_dt, allow_relative=False)
        blocked = _is_blocked(obj)
        try:
            windows.append(
                make_window(
                    wid,
                    used_pct=used,
                    resets_at=resets_at,
                    role=role,
                    label=label,
                    minutes=minutes,
                    source="official",
                    blocked=blocked,
                )
            )
        except ValueError as exc:
            raise AdapterError("invalid_window") from exc
    if not windows:
        return None

    return _finish_snapshot(
        "opencode",
        windows,
        observed_dt=observed_dt,
        sequence=sequence,
        snapshot_id=snapshot_id,
        options=options,
    )


# ---------------------------------------------------------------------------
# OpenCode local stats estimate (LEDGER-only, never quota/master)
# ---------------------------------------------------------------------------


def _find_metric(
    obj: Mapping[str, Any], keys: tuple[str, ...], depth: int = 0
) -> int | float | None:
    if depth > 3:
        return None
    for key in keys:
        if key in obj:
            value = obj[key]
            if (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(value)
            ):
                return value
    for container in (
        "totals",
        "total",
        "summary",
        "overall",
        "usage",
        "stats",
        "data",
        "metrics",
        "token_usage",
        "tokenUsage",
    ):
        sub = obj.get(container)
        if isinstance(sub, Mapping):
            found = _find_metric(sub, keys, depth + 1)
            if found is not None:
                return found
    return None


def _component_token_sum(obj: Mapping[str, Any], depth: int = 0) -> int | float | None:
    if depth > 3:
        return None
    component_groups = (
        ("input_tokens", "inputTokens", "input"),
        ("output_tokens", "outputTokens", "output"),
        ("reasoning_tokens", "reasoningTokens", "reasoning"),
        ("cache_read_tokens", "cacheReadTokens", "cacheRead", "cache_read"),
        ("cache_write_tokens", "cacheWriteTokens", "cacheWrite", "cache_write"),
    )
    total: int | float = 0
    found_any = False
    for group in component_groups:
        value = _find_metric(obj, group, depth)
        if value is None:
            continue
        if value < 0:
            raise AdapterError("invalid_window")
        total += value
        found_any = True
    if found_any:
        return total
    for container in (
        "totals",
        "total",
        "summary",
        "usage",
        "stats",
        "data",
        "tokens",
    ):
        sub = obj.get(container)
        if isinstance(sub, Mapping) and (
            container == "tokens"
            or any(key in sub for group in component_groups for key in group)
        ):
            result = _component_token_sum(sub, depth + 1)
            if result is not None:
                return result
    return None


def _load_jsonish(value: Any, *, missing_code: str = "payload_missing") -> Any:
    if isinstance(value, Mapping):
        return value
    if isinstance(value, Path):
        path = value
    elif isinstance(value, str):
        stripped = value.strip()
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                return json.loads(stripped)
            except json.JSONDecodeError as exc:
                raise AdapterError("invalid_json") from exc
        path = Path(value)
        if not path.is_file():
            raise AdapterError(missing_code)
    else:
        raise AdapterError("invalid_payload")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise AdapterError(missing_code) from exc
    except UnicodeDecodeError as exc:
        raise AdapterError("invalid_json") from exc
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise AdapterError("invalid_json") from exc


def opencode_local_estimate(
    stats: Mapping[str, Any] | str | Path,
    *,
    observed_at: Any | None = None,
) -> dict[str, Any]:
    """Return an LEDGER-only estimate from ``opencode stats --json``.

    The result is explicitly labelled ``source="local_estimate"`` and
    ``raw_source="opencode_stats.local_estimate"``. It contains no quota
    windows, no remaining/left percentage, and no master window; it never enters
    the L1 ring, ETA, alerts or master-window selection.
    """
    data = _load_jsonish(stats)
    if not isinstance(data, Mapping):
        raise AdapterError("invalid_payload")

    tokens_raw = _find_metric(
        data,
        (
            "total_tokens",
            "totalTokens",
            "tokens",
            "token_count",
            "tokenCount",
            "total_tokens_used",
        ),
    )
    if tokens_raw is None:
        tokens_field = data.get("tokens")
        if isinstance(tokens_field, Mapping):
            tokens_raw = _find_metric(
                tokens_field,
                ("total", "total_tokens", "totalTokens", "count", "tokens"),
            )
            if tokens_raw is None:
                tokens_raw = _component_token_sum(tokens_field)
    if tokens_raw is None:
        tokens_raw = _component_token_sum(data)
    if tokens_raw is None:
        raise AdapterError("missing_fields")
    if tokens_raw < 0:
        raise AdapterError("invalid_window")
    tokens = int(round(tokens_raw))

    cost_raw = _find_metric(
        data,
        (
            "total_cost_usd",
            "totalCostUsd",
            "total_cost",
            "totalCost",
            "cost_usd",
            "costUsd",
            "cost",
        ),
    )
    if cost_raw is None:
        cost_field = data.get("cost")
        if isinstance(cost_field, Mapping):
            cost_raw = _find_metric(
                cost_field, ("total", "total_usd", "totalUsd", "usd", "amount")
            )
    cost = 0.0
    if cost_raw is not None:
        if cost_raw < 0:
            raise AdapterError("invalid_window")
        cost = float(cost_raw)

    if observed_at is not None:
        obs_dt = _resolve_observed({}, observed_at)
    else:
        obs_dt = None
        for key in ("observed_at", "generated_at", "updated_at", "timestamp"):
            value = data.get(key)
            if value is not None:
                try:
                    obs_dt = parse_datetime(value).replace(microsecond=0)
                    break
                except ValueError:
                    continue
        if obs_dt is None:
            obs_dt = utc_now().replace(microsecond=0)

    return {
        "provider": "opencode",
        "agent_label": "OPENCODE",
        "source_id": "opencode-stats",
        "source": "local_estimate",
        "raw_source": "opencode_stats.local_estimate",
        "observed_at": iso_z(obs_dt),
        "estimate_only": True,
        "l1_eligible": False,
        "quota_eligible": False,
        "ledger": {
            "tokens": tokens,
            "cost_usd_est": cost,
            "estimated": True,
            "period": "session",
        },
    }


# ---------------------------------------------------------------------------
# Unified collection API
# ---------------------------------------------------------------------------


def _infer_source_key(payload: Mapping[str, Any]) -> str | None:
    """Best-effort source inference for ``--payload`` with ``--source all``."""
    if _is_v2_snapshot(payload):
        provider = payload.get("provider")
        if provider == "claude_code":
            return "claude"
        if provider in ("codex", "opencode"):
            return provider
        source_id = str(payload.get("source_id", "")).lower()
        for key in SOURCE_KEYS:
            if source_id.startswith(key):
                return key
        return None
    if any(k in payload for k in ("usage", "go", "rolling", "weekly", "monthly")):
        return "opencode"
    if _looks_like_opencode_stats(payload):
        return "opencode"
    rate = payload.get("rate_limits")
    if isinstance(rate, Mapping):
        if any(k in rate for k in ("primary", "secondary", "extra", "tertiary")):
            return "codex"
        if any(k in rate for k in ("five_hour", "seven_day")):
            return "claude"
        return None
    if any(k in payload for k in ("primary", "secondary", "extra", "tertiary")):
        return "codex"
    inner = payload.get("payload")
    if isinstance(inner, Mapping) and (
        "rate_limits" in inner
        or (isinstance(inner.get("type"), str) and inner.get("type") == "token_count")
    ):
        return "codex"
    if isinstance(payload.get("token_count"), Mapping):
        return "codex"
    if any(k in payload for k in ("five_hour", "seven_day")):
        return "claude"
    return None


def _load_sample_fixture(source_key: str) -> Mapping[str, Any]:
    for name in _SAMPLE_FILENAMES[source_key]:
        path = MOCK_DIR / name
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise AdapterError("sample_invalid") from exc
            if not isinstance(data, Mapping):
                raise AdapterError("sample_invalid")
            return data
    raise AdapterError("sample_missing")


def collect_snapshot(
    source: str,
    mode: str = "auto",
    **kwargs: Any,
) -> dict[str, Any] | None:
    """Collect one normalized v2 snapshot for ``source`` in ``auto|sample|payload``.

    ``source`` is one of ``claude``, ``codex``, ``opencode`` (aliases accepted).
    In ``auto`` mode a supplied ``payload`` (mapping, JSON string, or path) is
    adapted first; otherwise the bundled stable sample fixture
    ``mock/snapshot_<source>_normal.json`` is rebuilt (Codex falls back to
    ``snapshot_codex_pace.json``) with the fixture provider preserved.

    Supported kwargs: ``payload``, ``payload_path`` (``path``/``file_path``
    aliases), plus optional build overrides such as ``observed_at``,
    ``evaluated_at``, ``sequence``, ``snapshot_id``, ``utc_offset_minutes``,
    ``clock_trust``, ``bridge``, ``ledger``, ``pace``, ``paces``, ``derived``,
    ``stale``, ``alerts``, ``demo``, ``isolated_cache_key``.

    Returns a schema-v2 snapshot dict, or None when no official data exists.
    Malformed payloads/HTTP error envelopes raise AdapterError (fixed codes,
    never raw upstream content).
    """
    source_key = _normalize_source_key(source)
    if not isinstance(mode, str):
        raise ValueError("invalid mode")
    mode_key = mode.strip().lower()
    if mode_key == "live":
        mode_key = "payload"
    if mode_key not in ("auto", "sample", "payload"):
        raise ValueError("mode must be auto, sample, or payload")

    payload_arg = kwargs.pop("payload", _UNSET)
    payload_path = (
        kwargs.pop("payload_path", None)
        or kwargs.pop("path", None)
        or kwargs.pop("file_path", None)
    )
    sample_flag = kwargs.pop("sample", False)
    if sample_flag:
        mode_key = "sample"

    payload: Mapping[str, Any] | None = None
    if payload_path is not None:
        data = _load_jsonish(payload_path)
        if not isinstance(data, Mapping):
            raise AdapterError("invalid_payload")
        payload = data
    elif payload_arg is not _UNSET and payload_arg is not None:
        data = payload_arg if isinstance(payload_arg, Mapping) else _load_jsonish(payload_arg)
        if not isinstance(data, Mapping):
            raise AdapterError("invalid_payload")
        payload = data

    if mode_key == "sample":
        fixture = _load_sample_fixture(source_key)
        return _snapshot_from_v2(source_key, fixture, **kwargs)

    if mode_key == "payload":
        if payload is None:
            raise AdapterError("payload_missing")
    elif payload is None:
        # auto mode with no payload -> stable bundled sample fixture
        fixture = _load_sample_fixture(source_key)
        return _snapshot_from_v2(source_key, fixture, **kwargs)

    if source_key == "claude":
        return adapt_claude(payload, **kwargs)
    if source_key == "codex":
        return adapt_codex(payload, **kwargs)
    return adapt_opencode(payload, **kwargs)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _write_snapshot(out_dir: Path, source_key: str, snapshot: Mapping[str, Any]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = f"snapshot_{source_key}.json"
    path = out_dir / filename
    data = (
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n"
    ).encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(
        prefix=".snapshot-", suffix=".tmp", dir=str(out_dir)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise
    return path


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="av_bridge.adapters",
        description=(
            "Token Dial v2 host adapters: normalize Claude Code / Codex / "
            "OpenCode quota data into schema-v2 snapshots. No network or "
            "credential access; payloads are whitelisted."
        ),
    )
    parser.add_argument(
        "--source",
        choices=("claude", "codex", "opencode", "all"),
        default="all",
        help="source to emit (default: all three presets)",
    )
    parser.add_argument(
        "--out",
        default=None,
        help=(
            "output directory for snapshot_<source>.json "
            "(default: bridge/out next to the av_bridge package)"
        ),
    )
    parser.add_argument(
        "--payload",
        metavar="FILE.json",
        default=None,
        help="raw upstream payload JSON file (single source only)",
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="force bundled stable sample fixture (mock/snapshot_*_normal.json)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.sample and args.payload:
        parser.error("--sample and --payload are mutually exclusive")

    out_dir = Path(args.out) if args.out else DEFAULT_OUT_DIR
    if args.sample:
        mode = "sample"
    elif args.payload:
        mode = "payload"
    else:
        mode = "auto"

    payload_data: Mapping[str, Any] | None = None
    if args.payload:
        try:
            loaded = _load_jsonish(args.payload)
        except AdapterError as exc:
            print(f"error: payload: {exc.code}", file=sys.stderr)
            return 1
        if not isinstance(loaded, Mapping):
            print("error: payload: invalid_payload", file=sys.stderr)
            return 1
        payload_data = loaded

    if args.source == "all" and payload_data is not None:
        inferred = _infer_source_key(payload_data)
        if inferred is None:
            print("error: payload: unknown_source", file=sys.stderr)
            return 1
        sources: tuple[str, ...] = (inferred,)
    elif args.source == "all":
        sources = SOURCE_KEYS
    else:
        sources = (args.source,)

    failures = 0
    for source_key in sources:
        kwargs: dict[str, Any] = {}
        if payload_data is not None:
            kwargs["payload"] = payload_data
        try:
            snapshot = collect_snapshot(source_key, mode=mode, **kwargs)
        except AdapterError as exc:
            failures += 1
            print(f"error: {source_key}: {exc.code}", file=sys.stderr)
            continue
        except (ValueError, TypeError) as exc:
            failures += 1
            # Fixed category only; never echo payload content.
            print(
                f"error: {source_key}: {exc.__class__.__name__}",
                file=sys.stderr,
            )
            continue
        if snapshot is None:
            failures += 1
            print(
                f"error: {source_key}: no_official_data",
                file=sys.stderr,
            )
            continue
        try:
            path = _write_snapshot(out_dir, source_key, snapshot)
        except OSError:
            failures += 1
            print(f"error: {source_key}: write_failed", file=sys.stderr)
            continue
        print(f"wrote {path.name} ({snapshot['provider']}, state={snapshot['state']})")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
