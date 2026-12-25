"""Token Dial v2.0 local web console backend.

A localhost-only operator console for the Token Dial device:

* Serves a fully offline single-page UI (``bridge/webui/``) with no external
  resources, fonts, CDNs or network calls.
* Exposes trimmed OpenCode sessions through ``GET /api/agents`` and interrupt /
  prompt actions through ``POST /api/agents`` using the lazily created or
  injected ``av_bridge.opencode_agents.OpenCodeSessions`` client.
* Reads the normalized OpenCode snapshot (``<out>/snapshot_opencode.json``,
  falling back to ``bridge/out``) and exposes trimmed, whitelisted fields.
* Reads device identity via the official workspace CLI
  (``python mosaico.py iris device-status --project ... --json``).
* Reads / writes device preferences through the v0.9 remote configuration RPC
  (service ``0x2001`` methods 3 GET_PREFS / 2 SET_PREFS) using the 24-byte
  little-endian ``AVC1`` config block, and sends remote navigation / lens
  actions through method 4 (4-byte ``[action, arg, 0, 0]`` payloads).
* Captures a live device screenshot (``mosaico.py iris screenshot ...``).
* Starts / stops its **own** ``av_bridge.push_service`` child process (pid file
  ``<out>/webui_push_service.pid``, log ``<out>/webui_push_service.log``,
  state ``<out>/.push_sequence.json``) while detecting an external resident
  service (``<out>/push_service.pid``) and refusing to duplicate or stop it.

Security boundaries
-------------------
Python 3.12 standard library only.  Binds ``127.0.0.1`` by default; any
non-loopback host requires ``--allow-remote`` (and prints a warning).  The
console has no authentication, so remote binding is opt-in only.  All official
CLI invocations use an argument list and never a shell.  Paths are served from a
fixed whitelist; request JSON bodies are capped at 16 KiB.  Responses never
include raw request headers, CLI stdout/stderr bodies, environment variables or
credentials; error details are short, fixed, and pass through a secret redactor
that scrubs sensitive environment values.  ``Cache-Control: no-store`` is set on
every response.

Run via::

    python -m av_bridge.webui [--port 8765] [--host 127.0.0.1]
        [--workspace D:\\Mosaico\\agent_vane_ws]
        [--project projects/token_dial] [--device-id ID] [--out bridge/out]
        [--allow-remote] [--no-open]

The server can be created programmatically with :func:`create_console_server`
and a :class:`ConsoleContext` carrying injectable collaborators for tests
(``runner``, ``rpc_sender``, ``snapshot_loader``, ``device_loader``,
``popen``, ``pid_alive``, ``terminate_tree``).
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import math
import os
import re
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

try:  # package import (python -m av_bridge.webui / tests)
    from . import push_device
    from .device_gate import quiet_window
    from .push_device import DEFAULT_PROJECT, DEFAULT_WORKSPACE
except ImportError:  # pragma: no cover - direct script execution fallback
    import push_device  # type: ignore[no-redef]
    from device_gate import quiet_window  # type: ignore[no-redef]
    from push_device import DEFAULT_PROJECT, DEFAULT_WORKSPACE  # type: ignore[no-redef]

try:  # optional host module; tests inject fakes when it is absent
    from .opencode_agents import OpenCodeSessions, OpenCodeAgentsError
except Exception:  # pragma: no cover - fallback when run as a script
    try:
        from av_bridge.opencode_agents import (  # type: ignore[no-redef]
            OpenCodeSessions,
            OpenCodeAgentsError,
        )
    except Exception:
        OpenCodeSessions = None  # type: ignore[assignment]
        OpenCodeAgentsError = None  # type: ignore[assignment]

CONSOLE_VERSION = "2.5"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEFAULT_OUT_DIR = push_device.DEFAULT_OUT_DIR
BRIDGE_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = BRIDGE_ROOT / "webui"
MAX_BODY_BYTES = 16 * 1024
# Oversized bodies up to this size are drained before the 413 response so
# clients finish sending and can reliably read the JSON error; larger bodies
# are cut off immediately with the connection closed.
MAX_DRAIN_BODY_BYTES = 256 * 1024

RPC_SERVICE_ID = "0x2001"
RPC_METHOD_GET_PREFS = 3
RPC_METHOD_SET_PREFS = 2
RPC_METHOD_ACTION = 4
RPC_TIMEOUT_S = 20.0
DEVICE_TIMEOUT_S = 15.0
SCREENSHOT_TIMEOUT_S = 30.0

SERVICE_INTERVAL_MIN = 2
SERVICE_INTERVAL_MAX = 12
SERVICE_DEFAULT_INTERVAL = 4.0
SERVICE_SOURCES = ("opencode",)

# OpenCode Agents API (v1.0 local console)
AGENTS_MAX_SESSIONS = 20
AGENTS_ID_MAX = 128
AGENTS_TITLE_MAX = 160
AGENTS_AGENT_MAX = 64
AGENTS_MODEL_MAX = 96
AGENTS_DIRECTORY_MAX = 200
AGENT_PROMPT_MAX_CHARS = 2000
AGENT_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,80}$")
AGENT_ACTIONS = ("interrupt", "prompt")

SNAPSHOT_FILENAME = "snapshot_opencode.json"
SCREENSHOT_FILENAME = "webui_device_screenshot.png"
OWN_PID_FILENAME = "webui_push_service.pid"
OWN_LOG_FILENAME = "webui_push_service.log"
OWN_STATE_FILENAME = ".push_sequence.json"
EXTERNAL_PID_FILENAME = "push_service.pid"
EXTERNAL_LOG_FILENAME = "push_service.log"
LOG_TAIL_LINES = 40
LOG_TAIL_MAX_LINE = 240
LOG_TAIL_MAX_BYTES = 64 * 1024

# ---------------------------------------------------------------------------
# AVC1 preference block (24 bytes, little-endian, offsets match firmware)
# ---------------------------------------------------------------------------

AVC1_MAGIC = b"AVC1"
AVC1_VERSION = 1
AVC1_SIZE = 24

ACCENT_NAMES: tuple[str, ...] = ("SIGNAL", "CYAN", "AMBER", "VIOLET", "CORAL")

PREF_FIELDS: tuple[str, ...] = (
    "lang",
    "large_type",
    "reduce_motion",
    "aod_enabled",
    "brightness",
    "sound_on",
    "sound_volume",
    "sound_tone",
    "adaptive_chime",
    "haptics_on",
    "haptics_strength",
    "dnd",
    "face_dnd",
    "accent_theme",
    "show_30d",
    "default_lens",
)

PREF_DEFAULTS: dict[str, Any] = {
    "lang": 0,
    "large_type": False,
    "reduce_motion": False,
    "aod_enabled": False,
    "brightness": 60,
    "sound_on": False,
    "sound_volume": 35,
    "sound_tone": 0,
    "adaptive_chime": False,
    "haptics_on": True,
    "haptics_strength": 1,
    "dnd": True,
    "face_dnd": True,
    "accent_theme": 0,
    "show_30d": True,
    "default_lens": 0,
}

PREF_OFFSETS: dict[str, int] = {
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

BOOL_PREF_FIELDS = frozenset(
    {
        "large_type",
        "reduce_motion",
        "aod_enabled",
        "sound_on",
        "adaptive_chime",
        "haptics_on",
        "dnd",
        "face_dnd",
        "show_30d",
    }
)

INT_PREF_RANGES: dict[str, tuple[int, int]] = {
    "lang": (0, 1),
    "brightness": (20, 100),
    "sound_volume": (20, 100),
    "sound_tone": (0, 1),
    "haptics_strength": (0, 1),
    "accent_theme": (0, 4),
    "default_lens": (0, 2),
}

# Action RPC (method 4) action codes and payload: [action, arg, 0, 0]
ACTION_SET_LENS = 1
ACTION_MAIN = 2
ACTION_DETAIL = 3
ACTION_HUB = 4
ACTION_ABOUT = 5
ACTION_NAMES: dict[int, str] = {
    ACTION_SET_LENS: "lens",
    ACTION_MAIN: "main",
    ACTION_DETAIL: "detail",
    ACTION_HUB: "hub",
    ACTION_ABOUT: "about",
}


class PrefsError(ValueError):
    """Invalid preference patch or AVC1 block."""

    def __init__(
        self, message: str, *, field: str | None = None, code: str = "invalid_value"
    ) -> None:
        super().__init__(message)
        self.field = field
        self.code = code


class ActionError(ValueError):
    """Invalid remote action request body."""


class ApiError(Exception):
    """Structured HTTP API error (rendered as {ok:false,error,message,...})."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        detail: str | None = None,
        extra: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = int(status)
        self.code = code
        self.message = message
        self.detail = detail
        self.extra = dict(extra) if extra else None
        self.headers = dict(headers) if headers else None


class DeviceUnavailable(Exception):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or "device_unavailable")
        self.detail = detail


class ScreenshotError(Exception):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or "screenshot_failed")
        self.detail = detail


# ---------------------------------------------------------------------------
# Small validation / redaction helpers
# ---------------------------------------------------------------------------


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _safe_field_key(value: Any) -> str | None:
    if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_]{1,40}", value):
        return value
    return None


def _validate_project(project: Any) -> str:
    if not isinstance(project, str):
        raise ValueError("invalid_project")
    text = project.strip()
    if (
        not text
        or len(project) > 512
        or any(ch in project for ch in ("\x00", "\r", "\n"))
    ):
        raise ValueError("invalid_project")
    return project


def _validate_device_id(device_id: Any) -> str | None:
    if device_id is None:
        return None
    if not isinstance(device_id, str):
        raise ValueError("invalid_device_id")
    if not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", device_id):
        raise ValueError("invalid_device_id")
    return device_id


_SECRET_ENV_RE = re.compile(
    r"(TOKEN|KEY|SECRET|COOKIE|PASSWORD|PASSWD|CREDENTIAL|AUTH)", re.IGNORECASE
)


def redact_secrets(text: str) -> str:
    """Scrub values of sensitive environment variables from text."""
    if not isinstance(text, str) or not text:
        return text
    secrets: list[str] = []
    for name, value in os.environ.items():
        if not value or len(value) < 6:
            continue
        if _SECRET_ENV_RE.search(name or ""):
            secrets.append(value)
    if not secrets:
        return text
    secrets.sort(key=len, reverse=True)
    result = text
    for secret in secrets:
        if secret in result:
            result = result.replace(secret, "[redacted]")
    return result


def _safe_excerpt(value: Any, limit: int = 200) -> str | None:
    """Collapse text to a short, single-line, secret-free detail string."""
    if not isinstance(value, str):
        return None
    cleaned = redact_secrets(value)
    cleaned = "".join(
        ch if (ord(ch) >= 0x20 and ch != "\x7f") or ch == " " else " "
        for ch in cleaned
    )
    cleaned = " ".join(cleaned.split())
    if not cleaned:
        return None
    if len(cleaned) > limit:
        return cleaned[: limit - 3] + "..."
    return cleaned


def _safe_exception_detail(exc: BaseException) -> str:
    text = _safe_excerpt(str(exc))
    if text:
        return text
    return type(exc).__name__


# ---------------------------------------------------------------------------
# OpenCode Agents helpers (v1.0 WebUI)
# ---------------------------------------------------------------------------


def _agents_unavailable() -> ApiError:
    return ApiError(503, "opencode_unavailable", "OpenCode is not reachable")


def _agents_clean_text(value: Any, limit: int) -> str | None:
    """Redact, collapse control characters and cap one agent string field."""
    if not isinstance(value, str):
        return None
    cleaned = redact_secrets(value)
    cleaned = "".join(
        ch if (ord(ch) >= 0x20 and ch != 0x7F) else " " for ch in cleaned
    )
    cleaned = " ".join(cleaned.split())
    if not cleaned:
        return None
    if len(cleaned) > limit:
        if limit <= 1:
            return cleaned[:limit]
        cleaned = cleaned[: limit - 1] + "…"
    return cleaned


def _agents_normalize_session(raw: Any) -> dict[str, Any] | None:
    """Whitelist and trim one OpenCode session mapping for API output."""
    if not isinstance(raw, Mapping):
        return None
    session_id = _agents_clean_text(raw.get("id"), AGENTS_ID_MAX)
    if not session_id:
        return None
    raw_status = raw.get("status")
    status = (
        "running"
        if isinstance(raw_status, str) and raw_status.strip().lower() == "running"
        else "idle"
    )
    updated_ms = raw.get("updated_ms")
    if _is_int(updated_ms) and updated_ms >= 0:
        updated_ms = min(int(updated_ms), (1 << 53) - 1)
    else:
        updated_ms = None
    children_running = raw.get("children_running")
    if not _is_int(children_running) or children_running < 0:
        children_running = 0
    else:
        children_running = min(int(children_running), 9999)
    children_total = raw.get("children_total")
    if not _is_int(children_total) or children_total < 0:
        children_total = 0
    else:
        children_total = min(int(children_total), 9999)
    return {
        "id": session_id,
        "title": _agents_clean_text(raw.get("title"), AGENTS_TITLE_MAX),
        "parent_id": _agents_clean_text(raw.get("parent_id"), AGENTS_ID_MAX),
        "status": status,
        "agent": _agents_clean_text(raw.get("agent"), AGENTS_AGENT_MAX),
        "model": _agents_clean_text(raw.get("model"), AGENTS_MODEL_MAX),
        "updated_ms": updated_ms,
        "directory": _agents_clean_text(raw.get("directory"), AGENTS_DIRECTORY_MAX),
        "children_running": children_running,
        "children_total": children_total,
    }


def _load_opencode_sessions_classes() -> tuple[Any, Any]:
    """Resolve the OpenCode client classes, honoring monkeypatched globals."""
    if OpenCodeSessions is not None:
        return OpenCodeSessions, OpenCodeAgentsError
    try:
        from . import opencode_agents as _module
    except Exception:
        try:
            import opencode_agents as _module  # type: ignore[no-redef]
        except Exception:
            return None, None
    sessions_cls = getattr(_module, "OpenCodeSessions", None)
    if sessions_cls is None:
        return None, None
    error_cls = getattr(_module, "OpenCodeAgentsError", None)
    globals()["OpenCodeSessions"] = sessions_cls
    globals()["OpenCodeAgentsError"] = error_cls
    return sessions_cls, error_cls


def _sessions_client(ctx: "ConsoleContext") -> Any:
    """Return the injected or lazily created OpenCode sessions client."""
    if ctx.sessions_client is not None:
        return ctx.sessions_client
    with ctx.lock:
        cached = ctx.sessions_client_cache
        if cached is not None:
            return cached
        factory = ctx.sessions_factory
        if factory is None:
            factory = _load_opencode_sessions_classes()[0]
            if factory is None:
                raise _agents_unavailable()
        try:
            client = factory()
        except Exception:
            raise _agents_unavailable()
        if client is None:
            raise _agents_unavailable()
        ctx.sessions_client_cache = client
        return client


def _validate_agent_request(body: Any) -> tuple[str, str, str | None]:
    if not isinstance(body, Mapping):
        raise ApiError(400, "invalid_request", "request body must be a JSON object")
    action = body.get("action")
    if (
        not isinstance(action, str)
        or action not in AGENT_ACTIONS
    ):
        raise ApiError(
            400,
            "invalid_request",
            'action must be "interrupt" or "prompt"',
            extra={"field": "action"},
        )
    session_id = body.get("session_id")
    if (
        not isinstance(session_id, str)
        or AGENT_SESSION_ID_RE.fullmatch(session_id) is None
    ):
        raise ApiError(
            400,
            "invalid_request",
            "session_id must match [A-Za-z0-9_-]{3,80}",
            extra={"field": "session_id"},
        )
    text: str | None = None
    if action == "prompt":
        raw_text = body.get("text")
        if not isinstance(raw_text, str):
            raise ApiError(
                400,
                "invalid_request",
                f"text must be a non-empty string of at most {AGENT_PROMPT_MAX_CHARS} characters",
                extra={"field": "text"},
            )
        trimmed = raw_text.strip()
        if not trimmed or len(trimmed) > AGENT_PROMPT_MAX_CHARS:
            raise ApiError(
                400,
                "invalid_request",
                f"text must be a non-empty string of at most {AGENT_PROMPT_MAX_CHARS} characters",
                extra={"field": "text"},
            )
        text = trimmed
    return action, session_id, text


def api_agents_get(ctx: "ConsoleContext") -> dict[str, Any]:
    """List trimmed OpenCode sessions from the local service."""
    client = _sessions_client(ctx)
    try:
        raw_sessions = client.list_sessions()
    except Exception:
        raise _agents_unavailable()
    if not isinstance(raw_sessions, (list, tuple)):
        raise _agents_unavailable()
    sessions: list[dict[str, Any]] = []
    for raw in raw_sessions[:AGENTS_MAX_SESSIONS]:
        normalized = _agents_normalize_session(raw)
        if normalized is not None:
            sessions.append(normalized)
    return {"ok": True, "connected": True, "sessions": sessions}


def api_voice(ctx: "ConsoleContext") -> dict[str, Any]:
    """Return the Agent Deck worker's last voice-target status (read-only).

    Reads the worker-owned status file under the console out dir and
    whitelists every field. Transcripts, audio and credentials are never
    included; missing or malformed files simply report ``available: false``.
    """
    path = ctx.out_dir / "agent_worker_state.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {"ok": True, "available": False, "voice_target": None}
    if not isinstance(raw, Mapping):
        return {"ok": True, "available": False, "voice_target": None}
    updated_at = raw.get("updated_at")
    if isinstance(updated_at, bool) or not isinstance(updated_at, (int, float)):
        updated_at = None
    selected = raw.get("selected")
    if isinstance(selected, bool) or not isinstance(selected, int):
        selected = None
    target_raw = raw.get("voice_target")
    target: dict[str, Any] | None = None
    if isinstance(target_raw, Mapping):
        slot = target_raw.get("slot")
        if isinstance(slot, bool) or not isinstance(slot, int) or not (1 <= slot <= 4):
            slot = None
        state = target_raw.get("state")
        if state not in ("transcribing", "sending", "sent", "error"):
            state = None
        error = target_raw.get("error")
        if not isinstance(error, str) or not re.fullmatch(r"[a-z0-9_]{1,48}", error):
            error = None
        session_id = _agents_clean_text(target_raw.get("session_id"), AGENTS_ID_MAX)
        title = _agents_clean_text(target_raw.get("title"), AGENTS_TITLE_MAX)
        if slot is not None and session_id is not None:
            target = {
                "slot": slot,
                "session_id": session_id,
                "title": title,
                "state": state,
                "error": error,
            }
    return {
        "ok": True,
        "available": True,
        "updated_at": int(updated_at) if updated_at is not None else None,
        "selected": selected,
        "last_event": _agents_clean_text(raw.get("last_event"), 48),
        "voice_target": target,
    }


def api_agents_post(ctx: "ConsoleContext", body: Any) -> dict[str, Any]:
    """Interrupt a running session or send a prompt to a selected session."""
    action, session_id, text = _validate_agent_request(body)
    client = _sessions_client(ctx)
    try:
        if action == "interrupt":
            result = client.interrupt(session_id)
        else:
            result = client.prompt(session_id, text)
    except Exception:
        raise _agents_unavailable()
    if result is False:
        raise _agents_unavailable()
    return {"ok": True}


# ---------------------------------------------------------------------------
# AVC1 pack / unpack / validation
# ---------------------------------------------------------------------------


def _normalize_pref_value(name: str, value: Any) -> Any:
    if name in BOOL_PREF_FIELDS:
        if isinstance(value, bool):
            return value
        if _is_int(value) and value in (0, 1):
            return bool(value)
        raise PrefsError(
            f"{name} must be a boolean (true/false)", field=name, code="invalid_value"
        )
    low, high = INT_PREF_RANGES[name]
    if not _is_int(value) or value < low or value > high:
        raise PrefsError(
            f"{name} must be an integer in {low}..{high}",
            field=name,
            code="invalid_value",
        )
    return int(value)


def normalize_pref_patch(patch: Any) -> dict[str, Any]:
    """Validate a partial preferences mapping strictly.

    Only the 16 protocol fields are accepted; unknown keys, wrong types and
    out-of-range values raise :class:`PrefsError`.
    """
    if not isinstance(patch, Mapping):
        raise PrefsError("preferences must be a JSON object", code="invalid_body")
    normalized: dict[str, Any] = {}
    for key, value in patch.items():
        if not isinstance(key, str) or key not in PREF_FIELDS:
            field = _safe_field_key(key)
            label = field if field is not None else "field"
            raise PrefsError(
                f"unknown preference field: {label}",
                field=field,
                code="invalid_field",
            )
        normalized[key] = _normalize_pref_value(key, value)
    return normalized


def merge_prefs(
    current: Mapping[str, Any] | None = None,
    patch: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Merge defaults <- current <- patch into a complete normalized dict."""
    base: dict[str, Any] = dict(PREF_DEFAULTS)
    if current is not None:
        base.update(normalize_pref_patch(current))
    if patch is not None:
        base.update(normalize_pref_patch(patch))
    return {name: base[name] for name in PREF_FIELDS}


def pack_avc1(prefs: Mapping[str, Any]) -> bytes:
    """Pack preferences into the 24-byte little-endian ``AVC1`` block.

    Missing fields fall back to defaults; present fields are strictly
    validated with the same rules as the device.
    """
    data = merge_prefs(None, prefs)
    buf = bytearray(AVC1_SIZE)
    buf[0:4] = AVC1_MAGIC
    buf[4] = AVC1_VERSION
    buf[5] = 0
    for name in PREF_FIELDS:
        value = data[name]
        offset = PREF_OFFSETS[name]
        buf[offset] = 1 if value is True else 0 if value is False else int(value)
    buf[22] = 0
    buf[23] = 0
    if len(buf) != AVC1_SIZE:  # pragma: no cover - invariant
        raise AssertionError("AVC1 block must be 24 bytes")
    return bytes(buf)


def unpack_avc1(block: bytes | bytearray | memoryview) -> dict[str, Any]:
    """Validate and decode a 24-byte ``AVC1`` block into preference fields."""
    if not isinstance(block, (bytes, bytearray, memoryview)):
        raise PrefsError("AVC1 block must be bytes", code="invalid_layout")
    raw = bytes(block)
    if len(raw) != AVC1_SIZE:
        raise PrefsError("AVC1 block must be exactly 24 bytes", code="invalid_layout")
    if raw[0:4] != AVC1_MAGIC:
        raise PrefsError("AVC1 magic mismatch", code="invalid_layout")
    if raw[4] != AVC1_VERSION:
        raise PrefsError("unsupported AVC1 version", code="invalid_layout")
    if raw[5] != 0 or raw[22] != 0 or raw[23] != 0:
        raise PrefsError("AVC1 reserved bytes must be zero", code="invalid_layout")
    prefs: dict[str, Any] = {}
    for name in PREF_FIELDS:
        raw_value = raw[PREF_OFFSETS[name]]
        if name in BOOL_PREF_FIELDS:
            if raw_value not in (0, 1):
                raise PrefsError(
                    f"{name} must be 0 or 1", field=name, code="invalid_value"
                )
            prefs[name] = bool(raw_value)
        else:
            low, high = INT_PREF_RANGES[name]
            if raw_value < low or raw_value > high:
                raise PrefsError(
                    f"{name} out of range {low}..{high}",
                    field=name,
                    code="invalid_value",
                )
            prefs[name] = int(raw_value)
    return prefs


def prefs_public(prefs: Mapping[str, Any]) -> dict[str, Any]:
    """Complete preference dict plus ``accent_name`` for API responses."""
    complete = merge_prefs(None, prefs)
    complete["accent_name"] = ACCENT_NAMES[complete["accent_theme"]]
    return complete


# ---------------------------------------------------------------------------
# Remote action payload (method 4)
# ---------------------------------------------------------------------------


def build_action_payload(body: Any) -> bytes:
    """Build the 4-byte ``[action, arg, 0, 0]`` payload from a request body."""
    if not isinstance(body, Mapping):
        raise ActionError("request body must be a JSON object")
    action = body.get("action")
    if action == "lens":
        lens = body.get("lens")
        if not _is_int(lens) or not 0 <= lens <= 2:
            raise ActionError("lens must be an integer 0..2")
        return bytes((ACTION_SET_LENS, lens, 0, 0))
    if action == "screen":
        screen = body.get("screen")
        if screen == "detail":
            if "tab" in body:
                tab = body.get("tab")
            else:
                tab = 0
            if not _is_int(tab) or not 0 <= tab <= 2:
                raise ActionError("tab must be an integer 0..2")
            return bytes((ACTION_DETAIL, tab, 0, 0))
        static_screens = {
            "main": ACTION_MAIN,
            "hub": ACTION_HUB,
            "about": ACTION_ABOUT,
        }
        if screen in static_screens:
            if "tab" in body and body.get("tab") is not None:
                tab = body.get("tab")
                if not _is_int(tab) or not 0 <= tab <= 2:
                    raise ActionError("tab must be an integer 0..2")
            return bytes((static_screens[screen], 0, 0, 0))
        raise ActionError("screen must be one of main, detail, hub, about")
    raise ActionError('action must be "lens" or "screen"')


# ---------------------------------------------------------------------------
# Console context and collaborators
# ---------------------------------------------------------------------------


def _default_workspace_path() -> Path:
    return Path(DEFAULT_WORKSPACE)


def _is_loopback_host(host: Any) -> bool:
    """Return True for loopback binds (127.0.0.0/8, ::1, localhost)."""
    if not isinstance(host, str) or not host.strip():
        return False
    text = host.strip().lower()
    if text == "localhost":
        return True
    text = text.strip("[]")
    try:
        import ipaddress

        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    return bool(address.is_loopback)


@dataclass
class ConsoleContext:
    """State and injectable collaborators for one console instance.

    ``runner`` mimics ``subprocess.run`` (keyword args as used in
    :func:`_run_command`); ``popen`` mimics ``subprocess.Popen``; ``rpc_sender``
    is called as ``rpc_sender(method=..., payload_hex=..., timeout=...)`` and
    returns a ``push_device.send_rpc``-shaped dict; ``snapshot_loader(ctx)``
    returns a raw snapshot mapping (or ``None``); ``device_loader(ctx)`` returns
    trimmed device fields; ``pid_alive(pid)`` returns a bool; ``terminate_tree``
    stops a managed service process tree; ``now()`` returns epoch seconds.
    ``sessions_client`` injects a ready OpenCode sessions client;
    ``sessions_factory()`` lazily creates one when ``sessions_client`` is None.
    """

    workspace: Path
    project: str = DEFAULT_PROJECT
    device_id: str | None = None
    out_dir: Path = field(default=DEFAULT_OUT_DIR)
    fallback_out_dir: Path = field(default=DEFAULT_OUT_DIR)
    python: str | None = None
    runner: Callable[..., Any] | None = None
    popen: Callable[..., Any] | None = None
    rpc_sender: Callable[..., dict[str, Any]] | None = None
    snapshot_loader: Callable[["ConsoleContext"], Mapping[str, Any] | None] | None = None
    device_loader: Callable[["ConsoleContext"], Mapping[str, Any]] | None = None
    pid_alive: Callable[[int], bool] | None = None
    terminate_tree: Callable[[int, Any], Any] | None = None
    now: Callable[[], float] | None = None
    lock: threading.RLock = field(default_factory=threading.RLock)
    service_proc: Any = None
    service_interval: float | None = None
    service_source: str | None = None
    prefs_cache: dict[str, Any] | None = None
    sessions_client: Any = None
    sessions_factory: Callable[[], Any] | None = None
    sessions_client_cache: Any = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self.workspace = Path(self.workspace).expanduser()
        self.out_dir = Path(self.out_dir).expanduser()
        self.fallback_out_dir = Path(self.fallback_out_dir).expanduser()


def _now_epoch(ctx: ConsoleContext) -> float:
    fn = ctx.now or time.time
    try:
        return float(fn())
    except Exception:
        return time.time()


def _now_iso(ctx: ConsoleContext) -> str:
    return (
        datetime.fromtimestamp(_now_epoch(ctx), tz=timezone.utc)
        .replace(microsecond=0)
        .strftime("%Y-%m-%dT%H:%M:%SZ")
    )


def _python_executable(ctx: ConsoleContext) -> str:
    return ctx.python or sys.executable


@dataclass(frozen=True)
class CommandOutcome:
    ok: bool
    returncode: int | None
    stdout: str
    stderr: str
    error: str | None  # "timeout" | "spawn_failed" | None


def _run_command(
    ctx: ConsoleContext, argv: list[str], timeout: float
) -> CommandOutcome:
    runner = ctx.runner or subprocess.run
    try:
        proc = runner(
            argv,
            cwd=str(ctx.workspace),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return CommandOutcome(False, None, "", "", "timeout")
    except OSError:
        return CommandOutcome(False, None, "", "", "spawn_failed")
    except Exception:
        return CommandOutcome(False, None, "", "", "spawn_failed")
    stdout = getattr(proc, "stdout", "") or ""
    stderr = getattr(proc, "stderr", "") or ""
    if not isinstance(stdout, str):
        stdout = str(stdout)
    if not isinstance(stderr, str):
        stderr = str(stderr)
    returncode = getattr(proc, "returncode", None)
    if not _is_int(returncode):
        returncode = None
    ok = returncode == 0
    if not ok and returncode is None:
        return CommandOutcome(False, None, stdout, stderr, "spawn_failed")
    return CommandOutcome(ok, returncode, stdout, stderr, None)


def _parse_json_output(stdout: str) -> dict[str, Any] | None:
    text = (stdout or "").strip()
    if not text:
        return None
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    candidates: list[str] = []
    if lines:
        candidates.append(lines[-1])
    candidates.append(text)
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


# ---------------------------------------------------------------------------
# Official workspace CLI commands
# ---------------------------------------------------------------------------


def build_rpc_command(
    ctx: ConsoleContext,
    method: int,
    payload_hex: str,
    *,
    python: str | None = None,
) -> list[str]:
    """Build ``mosaico.py iris rpc 0x2001 <method> --payload-hex <hex> ...``."""
    project = _validate_project(ctx.project)
    device_id = _validate_device_id(ctx.device_id)
    if not _is_int(method) or not 0 <= method <= 255:
        raise ValueError("invalid_rpc_method")
    if (
        not isinstance(payload_hex, str)
        or len(payload_hex) % 2 != 0
        or re.fullmatch(r"[0-9a-f]*", payload_hex) is None
    ):
        raise ValueError("invalid_payload_hex")
    command = [
        python or _python_executable(ctx),
        str(ctx.workspace / "mosaico.py"),
        "iris",
        "rpc",
        RPC_SERVICE_ID,
        str(method),
        "--payload-hex",
        payload_hex,
        "--project",
        project,
    ]
    if device_id:
        command.extend(("--device-id", device_id))
    command.append("--json")
    return command


def build_device_command(
    ctx: ConsoleContext, *, python: str | None = None
) -> list[str]:
    project = _validate_project(ctx.project)
    device_id = _validate_device_id(ctx.device_id)
    command = [
        python or _python_executable(ctx),
        str(ctx.workspace / "mosaico.py"),
        "iris",
        "device-status",
        "--project",
        project,
    ]
    if device_id:
        command.extend(("--device-id", device_id))
    command.append("--json")
    return command


def build_screenshot_command(
    ctx: ConsoleContext,
    output_path: str | os.PathLike[str],
    *,
    python: str | None = None,
) -> list[str]:
    project = _validate_project(ctx.project)
    device_id = _validate_device_id(ctx.device_id)
    command = [
        python or _python_executable(ctx),
        str(ctx.workspace / "mosaico.py"),
        "iris",
        "screenshot",
        str(output_path),
        "--project",
        project,
    ]
    if device_id:
        command.extend(("--device-id", device_id))
    command.append("--json")
    return command


def build_push_service_command(
    ctx: ConsoleContext, interval: float, source: str
) -> list[str]:
    project = _validate_project(ctx.project)
    device_id = _validate_device_id(ctx.device_id)
    command = [
        _python_executable(ctx),
        "-m",
        "av_bridge.push_service",
        "--source",
        source,
        "--interval",
        f"{float(interval):g}",
        "--project",
        project,
        "--workspace",
        str(ctx.workspace),
    ]
    if device_id:
        command.extend(("--device-id", device_id))
    command.extend(
        (
            "--out",
            str(ctx.out_dir),
            "--state-file",
            str(ctx.out_dir / OWN_STATE_FILENAME),
        )
    )
    return command


# ---------------------------------------------------------------------------
# RPC result parsing
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class RpcResult:
    ok: bool
    data: bytes | None = None
    error: str | None = None
    detail: str | None = None


_RPC_CODE_RE = re.compile(r"^rpc_[a-z0-9_]{1,40}$")
_HEX_RE = re.compile(r"^[0-9a-fA-F]+$")


def _decode_base64(value: Any) -> bytes | None:
    if not isinstance(value, str):
        return None
    compact = "".join(value.split())
    if not compact:
        return None
    try:
        return base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError):
        return None


def _decode_hex(value: Any) -> bytes | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or len(text) % 2 != 0 or _HEX_RE.fullmatch(text) is None:
        return None
    try:
        return bytes.fromhex(text)
    except ValueError:
        return None


def _find_response_bytes(obj: Any, depth: int = 0) -> bytes | None:
    """Locate response payload bytes in a CLI JSON envelope.

    Supports ``response.payload_base64`` (preferred), ``response.bytes`` and
    nested ``response`` / ``result`` / ``data`` / ``payload`` containers.
    """
    if depth > 6 or obj is None:
        return None
    if isinstance(obj, Mapping):
        for key in ("payload_base64", "response_base64"):
            if key in obj:
                decoded = _decode_base64(obj.get(key))
                if decoded:
                    return decoded
        raw = obj.get("bytes")
        if isinstance(raw, (list, tuple)):
            if raw and all(
                _is_int(item) and 0 <= item <= 255 for item in raw
            ):
                return bytes(raw)
        elif isinstance(raw, str):
            decoded = _decode_hex(raw)
            if decoded:
                return decoded
        for key in ("payload_hex", "response_hex"):
            decoded = _decode_hex(obj.get(key))
            if decoded:
                return decoded
        for key in ("response", "result", "data", "payload"):
            child = obj.get(key)
            if isinstance(child, (Mapping, list, tuple)):
                found = _find_response_bytes(child, depth + 1)
                if found is not None:
                    return found
        return None
    if isinstance(obj, (list, tuple)):
        if obj and all(_is_int(item) and 0 <= item <= 255 for item in obj):
            return bytes(obj)
    return None


def _default_rpc_sender(
    ctx: ConsoleContext,
    *,
    method: int,
    payload_hex: str,
    timeout: float,
) -> dict[str, Any]:
    try:
        argv = build_rpc_command(ctx, method, payload_hex)
    except ValueError as exc:
        return {
            "ok": False,
            "error": "rpc_failed",
            "returncode": None,
            "response": None,
            "detail": str(exc),
        }
    outcome = _run_command(ctx, argv, timeout)
    if outcome.error == "timeout":
        return {
            "ok": False,
            "error": "timeout",
            "returncode": None,
            "response": None,
            "detail": "timeout",
        }
    if outcome.error is not None:
        return {
            "ok": False,
            "error": "spawn_failed",
            "returncode": None,
            "response": None,
            "detail": outcome.error,
        }
    if not outcome.ok:
        return {
            "ok": False,
            "error": "rpc_failed",
            "returncode": outcome.returncode,
            "response": None,
            "detail": _safe_excerpt(outcome.stderr or outcome.stdout)
            or "rpc_failed",
        }
    parsed = _parse_json_output(outcome.stdout)
    if parsed is None:
        return {
            "ok": False,
            "error": "invalid_response",
            "returncode": 0,
            "response": None,
            "detail": _safe_excerpt(outcome.stderr or outcome.stdout)
            or "invalid_json",
        }
    if parsed.get("ok") is False:
        return {
            "ok": False,
            "error": "rpc_failed",
            "returncode": 0,
            "response": parsed,
            "detail": _safe_excerpt(outcome.stderr) or "cli_error",
        }
    return {
        "ok": True,
        "error": None,
        "returncode": 0,
        "response": parsed,
        "detail": None,
    }


def call_rpc(
    ctx: ConsoleContext,
    method: int,
    payload: bytes,
    *,
    timeout: float = RPC_TIMEOUT_S,
) -> RpcResult:
    """Invoke an RPC through the injected sender or official CLI."""
    if not _is_int(method) or not 0 <= method <= 255:
        return RpcResult(False, error="rpc_failed", detail="invalid_rpc_method")
    if not isinstance(payload, (bytes, bytearray, memoryview)):
        return RpcResult(False, error="rpc_failed", detail="invalid_payload")
    payload_hex = bytes(payload).hex()
    try:
        if ctx.rpc_sender is not None:
            result = ctx.rpc_sender(
                method=method, payload_hex=payload_hex, timeout=timeout
            )
        else:
            result = _default_rpc_sender(
                ctx, method=method, payload_hex=payload_hex, timeout=timeout
            )
    except subprocess.TimeoutExpired:
        return RpcResult(False, error="rpc_timeout", detail="timeout")
    except OSError:
        return RpcResult(False, error="rpc_spawn_failed", detail="spawn_failed")
    except Exception:
        return RpcResult(
            False, error="rpc_invalid_response", detail="sender_exception"
        )
    if not isinstance(result, Mapping):
        return RpcResult(
            False, error="rpc_invalid_response", detail="invalid_rpc_result"
        )
    if not result.get("ok"):
        raw_error = result.get("error")
        raw_text = str(raw_error) if isinstance(raw_error, str) else ""
        if raw_text == "timeout":
            code = "rpc_timeout"
        elif raw_text == "spawn_failed":
            code = "rpc_spawn_failed"
        elif raw_text == "invalid_response":
            code = "rpc_invalid_response"
        elif _RPC_CODE_RE.fullmatch(raw_text):
            code = raw_text
        else:
            code = "rpc_failed"
        detail = _safe_excerpt(result.get("detail")) or _safe_excerpt(raw_text)
        return RpcResult(False, error=code, detail=detail)
    data = _find_response_bytes(result.get("response"))
    if data is None:
        data = _find_response_bytes(result)
    if data is None:
        return RpcResult(
            False, error="rpc_invalid_response", detail="missing_response_bytes"
        )
    return RpcResult(True, data=data)


# ---------------------------------------------------------------------------
# Snapshot / device / screenshot helpers
# ---------------------------------------------------------------------------


def _parse_iso_epoch(value: Any) -> float | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    try:
        return parsed.timestamp()
    except (OverflowError, OSError, ValueError):
        return None


def _clamp_int(value: float, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, int(round(value))))


def _trim_snapshot(
    raw: Mapping[str, Any], ctx: ConsoleContext
) -> tuple[dict[str, Any], int | None]:
    windows_raw = raw.get("windows")
    if not isinstance(windows_raw, list):
        raise ValueError("snapshot_missing")
    windows: list[dict[str, Any]] = []
    for item in windows_raw:
        if not isinstance(item, Mapping):
            continue
        window_id = item.get("id")
        if not isinstance(window_id, str) or not window_id:
            continue
        used = item.get("used_pct")
        left: int | None
        if _is_number(used):
            used_value: Any = int(used) if isinstance(used, int) else float(used)
            left = _clamp_int(100.0 - float(used), 0, 100)
        else:
            used_value = None
            left_raw = item.get("left_pct")
            if _is_number(left_raw):
                left = _clamp_int(float(left_raw), 0, 100)
            else:
                left = None
        resets_at = item.get("resets_at")
        windows.append(
            {
                "id": window_id,
                "role": item.get("role") if isinstance(item.get("role"), str) else None,
                "label": item.get("label")
                if isinstance(item.get("label"), str)
                else None,
                "used_pct": used_value,
                "left_pct": left,
                "resets_at": resets_at if isinstance(resets_at, str) else None,
            }
        )
    pace_raw = raw.get("pace")
    pace: dict[str, Any] | None = None
    if isinstance(pace_raw, Mapping):
        pace = {}
        for key in (
            "status",
            "eta_minutes",
            "reliable",
            "burn_pp_per_h",
            "gap_pp",
        ):
            if key in pace_raw:
                pace[key] = pace_raw[key]
    ledger_raw = raw.get("ledger")
    ledger: dict[str, Any] | None = None
    if isinstance(ledger_raw, Mapping):
        ledger = {}
        for key in ("tokens", "cost_usd_est", "estimated", "period"):
            if key in ledger_raw:
                ledger[key] = ledger_raw[key]
    snapshot: dict[str, Any] = {
        "provider": raw.get("provider"),
        "agent_label": raw.get("agent_label"),
        "state": raw.get("state"),
        "source": raw.get("source"),
        "raw_source": raw.get("raw_source"),
        "master_window_id": raw.get("master_window_id"),
        "observed_at": raw.get("observed_at"),
        "sequence": raw.get("sequence"),
        "windows": windows,
    }
    if pace is not None:
        snapshot["pace"] = pace
    if ledger is not None:
        snapshot["ledger"] = ledger
    observed_epoch = _parse_iso_epoch(raw.get("observed_at"))
    age_seconds: int | None = None
    if observed_epoch is not None:
        age_seconds = max(0, int(_now_epoch(ctx) - observed_epoch))
    return snapshot, age_seconds


def _snapshot_candidate_paths(ctx: ConsoleContext) -> list[Path]:
    candidates: list[Path] = [ctx.out_dir / SNAPSHOT_FILENAME]
    fallback = ctx.fallback_out_dir / SNAPSHOT_FILENAME
    if fallback != candidates[0]:
        candidates.append(fallback)
    return candidates


def _read_snapshot_file(path: Path) -> Mapping[str, Any]:
    try:
        with open(path, "rb") as handle:
            data = handle.read(2 * 1024 * 1024 + 1)
    except OSError:
        raise ValueError("snapshot_missing")
    if len(data) > 2 * 1024 * 1024:
        raise ValueError("snapshot_missing")
    try:
        parsed = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        raise ValueError("snapshot_missing")
    if not isinstance(parsed, Mapping):
        raise ValueError("snapshot_missing")
    return parsed


def api_snapshot(ctx: ConsoleContext) -> dict[str, Any]:
    raw: Mapping[str, Any] | None = None
    if ctx.snapshot_loader is not None:
        try:
            loaded = ctx.snapshot_loader(ctx)
        except Exception:
            loaded = None
        if isinstance(loaded, Mapping):
            raw = loaded
    else:
        for path in _snapshot_candidate_paths(ctx):
            try:
                raw = _read_snapshot_file(path)
                break
            except ValueError:
                continue
    if raw is None:
        raise ApiError(
            503,
            "snapshot_missing",
            "snapshot is missing or unreadable; start the push service or run opencode_live",
        )
    try:
        snapshot, age_seconds = _trim_snapshot(raw, ctx)
    except (ValueError, TypeError):
        raise ApiError(
            503,
            "snapshot_missing",
            "snapshot is missing or unreadable; start the push service or run opencode_live",
        )
    return {"ok": True, "snapshot": snapshot, "age_seconds": age_seconds}


def _pick_device_value(
    device: Mapping[str, Any], envelope: Mapping[str, Any], key: str
) -> Any:
    if key in device and device.get(key) is not None:
        return device.get(key)
    if key in envelope and envelope.get(key) is not None:
        return envelope.get(key)
    return None


def _extract_device_fields(
    envelope: Mapping[str, Any], ctx: ConsoleContext
) -> dict[str, Any]:
    device_raw = envelope.get("device")
    device = device_raw if isinstance(device_raw, Mapping) else {}
    raw_online = device.get("online")
    if isinstance(raw_online, bool):
        online = raw_online
    else:
        connected = device.get("connected")
        stale = device.get("stale")
        if isinstance(connected, bool):
            online = connected
        elif isinstance(stale, bool):
            online = not stale
        else:
            online = True
    crash_count = _pick_device_value(device, envelope, "crash_count")
    if not _is_int(crash_count):
        crash_count = None
    device_id = _pick_device_value(device, envelope, "device_id")
    if not isinstance(device_id, str) or not device_id:
        device_id = ctx.device_id
    app_version = _pick_device_value(device, envelope, "app_version")
    boot_id = _pick_device_value(device, envelope, "boot_id")
    firmware_mode = _pick_device_value(device, envelope, "firmware_mode")
    return {
        "app_version": app_version if isinstance(app_version, str) else None,
        "boot_id": boot_id if isinstance(boot_id, str) else (
            str(boot_id) if _is_int(boot_id) else None
        ),
        "crash_count": crash_count,
        "firmware_mode": firmware_mode if isinstance(firmware_mode, str) else None,
        "device_id": device_id,
        "online": online,
    }


def _fetch_device(ctx: ConsoleContext) -> dict[str, Any]:
    if ctx.device_loader is not None:
        try:
            raw = ctx.device_loader(ctx)
        except Exception as exc:
            raise DeviceUnavailable(_safe_exception_detail(exc))
        if not isinstance(raw, Mapping):
            raise DeviceUnavailable("invalid_device_result")
        if raw.get("ok") is False:
            raise DeviceUnavailable(
                _safe_excerpt(raw.get("detail") or raw.get("message")) or "unavailable"
            )
        source = raw.get("device") if isinstance(raw.get("device"), Mapping) else raw
        result: dict[str, Any] = {}
        for key in (
            "app_version",
            "boot_id",
            "crash_count",
            "firmware_mode",
            "device_id",
            "online",
        ):
            value = source.get(key)
            result[key] = value
        if not isinstance(result.get("online"), bool):
            result["online"] = True
        if not isinstance(result.get("crash_count"), int) or isinstance(
            result.get("crash_count"), bool
        ):
            result["crash_count"] = None
        return result
    argv = build_device_command(ctx)
    outcome = _run_command(ctx, argv, DEVICE_TIMEOUT_S)
    if outcome.error == "timeout":
        raise DeviceUnavailable("timeout")
    if outcome.error is not None:
        raise DeviceUnavailable(outcome.error)
    if not outcome.ok:
        raise DeviceUnavailable(
            _safe_excerpt(outcome.stderr or outcome.stdout)
            or f"exit_{outcome.returncode}"
        )
    parsed = _parse_json_output(outcome.stdout)
    if parsed is None:
        raise DeviceUnavailable(
            _safe_excerpt(outcome.stderr or outcome.stdout) or "invalid_response"
        )
    if parsed.get("ok") is False:
        raise DeviceUnavailable(_safe_excerpt(outcome.stderr) or "device_status_failed")
    return _extract_device_fields(parsed, ctx)


def api_device(ctx: ConsoleContext) -> dict[str, Any]:
    try:
        fields = _fetch_device(ctx)
    except DeviceUnavailable as exc:
        raise ApiError(
            503,
            "device_unavailable",
            "device status is unavailable",
            detail=exc.detail,
        )
    payload: dict[str, Any] = {"ok": True}
    for key in (
        "app_version",
        "boot_id",
        "crash_count",
        "firmware_mode",
        "device_id",
        "online",
    ):
        payload[key] = fields.get(key)
    return payload


def _capture_screenshot(ctx: ConsoleContext) -> bytes:
    try:
        ctx.out_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise ScreenshotError("out_dir_unavailable")
    target = (ctx.out_dir / SCREENSHOT_FILENAME).resolve()
    try:
        if target.exists():
            target.unlink()
    except OSError:
        pass
    try:
        argv = build_screenshot_command(ctx, target)
    except ValueError as exc:
        raise ScreenshotError(str(exc))
    last_error: ScreenshotError | None = None
    for attempt in range(3):
        with quiet_window(settle=0.12):
            outcome = _run_command(ctx, argv, SCREENSHOT_TIMEOUT_S)
            if outcome.error == "timeout":
                raise ScreenshotError("timeout")
            if outcome.error is not None:
                raise ScreenshotError(outcome.error)
            text = _safe_excerpt(outcome.stderr or outcome.stdout)
            if not outcome.ok:
                error = ScreenshotError(text or f"exit_{outcome.returncode}")
                if attempt < 2 and "0x00000103" in (text or ""):
                    last_error = error
                    time.sleep(0.12)
                    continue
                raise error
            parsed = _parse_json_output(outcome.stdout)
            text = _safe_excerpt(outcome.stderr or outcome.stdout)
            if parsed is None or parsed.get("ok") is False:
                error = ScreenshotError(text or "invalid_response")
                if attempt < 2 and "0x00000103" in (text or ""):
                    last_error = error
                    time.sleep(0.12)
                    continue
                raise error
            try:
                data = target.read_bytes()
            except OSError:
                raise ScreenshotError("screenshot_file_missing")
            if not data:
                raise ScreenshotError("screenshot_empty")
            if not data.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ScreenshotError("invalid_png")
            capture = parsed.get("capture")
            if isinstance(capture, Mapping):
                expected = capture.get("bytes")
                if _is_int(expected) and expected != len(data):
                    raise ScreenshotError("screenshot_incomplete")
            return data
    raise last_error or ScreenshotError("screenshot_failed")


def api_screenshot(ctx: ConsoleContext) -> bytes:
    try:
        return _capture_screenshot(ctx)
    except ScreenshotError as exc:
        raise ApiError(
            503,
            "screenshot_failed",
            "device screenshot failed",
            detail=exc.detail,
        )


# ---------------------------------------------------------------------------
# Preferences / remote APIs
# ---------------------------------------------------------------------------


def api_prefs_get(ctx: ConsoleContext) -> dict[str, Any]:
    result = call_rpc(ctx, RPC_METHOD_GET_PREFS, b"")
    if not result.ok:
        raise ApiError(
            502,
            result.error or "rpc_failed",
            "failed to read preferences from device",
            detail=result.detail,
        )
    data = result.data or b""
    try:
        prefs = unpack_avc1(data)
    except PrefsError as exc:
        detail = (
            f"expected 24-byte AVC1, got {len(data)} bytes"
            if len(data) != AVC1_SIZE
            else str(exc)
        )
        raise ApiError(
            502,
            "rpc_invalid_payload",
            "device returned an invalid AVC1 preferences block",
            detail=detail,
        )
    with ctx.lock:
        ctx.prefs_cache = dict(prefs)
    return {"ok": True, "prefs": prefs_public(prefs)}


def api_prefs_post(ctx: ConsoleContext, body: Any) -> dict[str, Any]:
    if not isinstance(body, Mapping):
        raise ApiError(400, "invalid_json", "request body must be a JSON object")
    try:
        patch = normalize_pref_patch(body)
    except PrefsError as exc:
        extra = {"field": exc.field} if exc.field else None
        raise ApiError(400, "invalid_prefs", str(exc), extra=extra)
    with ctx.lock:
        cached = dict(ctx.prefs_cache) if ctx.prefs_cache else None
    base = cached
    if base is None:
        result = call_rpc(ctx, RPC_METHOD_GET_PREFS, b"")
        if result.ok and result.data is not None:
            try:
                current = unpack_avc1(result.data)
            except PrefsError:
                current = None
            if current is not None:
                base = current
                with ctx.lock:
                    ctx.prefs_cache = dict(current)
    if base is None:
        base = dict(PREF_DEFAULTS)
    merged = merge_prefs(base, patch)
    payload = pack_avc1(merged)
    result = call_rpc(ctx, RPC_METHOD_SET_PREFS, payload)
    if not result.ok:
        raise ApiError(
            502,
            result.error or "rpc_failed",
            "failed to send preferences to device",
            detail=result.detail,
        )
    if not result.data:
        raise ApiError(
            502,
            "rpc_invalid_response",
            "device returned an empty response",
            detail="missing_status",
        )
    status_byte = result.data[0]
    if status_byte == 0x00:
        with ctx.lock:
            ctx.prefs_cache = dict(merged)
        return {"ok": True, "prefs": prefs_public(merged)}
    raise ApiError(
        409,
        "rpc_rejected",
        "device rejected preferences",
        detail=f"status_0x{status_byte:02x}",
        extra={"status": status_byte},
    )


def api_remote_post(ctx: ConsoleContext, body: Any) -> dict[str, Any]:
    try:
        payload = build_action_payload(body)
    except ActionError as exc:
        raise ApiError(400, "invalid_action", str(exc))
    result = call_rpc(ctx, RPC_METHOD_ACTION, payload)
    if not result.ok:
        raise ApiError(
            502,
            result.error or "rpc_failed",
            "failed to send action to device",
            detail=result.detail,
        )
    if not result.data:
        raise ApiError(
            502,
            "rpc_invalid_response",
            "device returned an empty response",
            detail="missing_status",
        )
    status_byte = result.data[0]
    if status_byte == 0x00:
        return {"ok": True, "accepted": True}
    raise ApiError(
        409,
        "rpc_rejected",
        "device rejected action",
        detail=f"status_0x{status_byte:02x}",
        extra={"status": status_byte},
    )


# ---------------------------------------------------------------------------
# Push service management (own child process only)
# ---------------------------------------------------------------------------


def _service_paths(ctx: ConsoleContext) -> dict[str, Path]:
    out = ctx.out_dir
    return {
        "own_pid": out / OWN_PID_FILENAME,
        "own_log": out / OWN_LOG_FILENAME,
        "state": out / OWN_STATE_FILENAME,
        "ext_pid": out / EXTERNAL_PID_FILENAME,
        "ext_log": out / EXTERNAL_LOG_FILENAME,
    }


def _read_pid_file(path: Path) -> int | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None
    if re.fullmatch(r"\d{1,10}", text) is None:
        return None
    try:
        pid = int(text)
    except ValueError:
        return None
    if pid <= 0 or pid > 0xFFFFFFFF:
        return None
    return pid


def _write_pid_file(path: Path, pid: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{int(pid)}\n", encoding="utf-8")


def _remove_file_quiet(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def _pid_alive(pid: int) -> bool:
    """Cross-platform process liveness check (ctypes on Windows, kill 0 on POSIX)."""
    if not _is_int(pid) or pid <= 0 or pid > 0xFFFFFFFF:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            process_query_limited_information = 0x1000
            still_active = 259
            kernel32 = ctypes.windll.kernel32
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.OpenProcess.argtypes = (
                wintypes.DWORD,
                wintypes.BOOL,
                wintypes.DWORD,
            )
            kernel32.GetExitCodeProcess.argtypes = (
                wintypes.HANDLE,
                ctypes.POINTER(wintypes.DWORD),
            )
            kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
            handle = kernel32.OpenProcess(
                process_query_limited_information, False, pid
            )
            if not handle:
                return False
            try:
                code = wintypes.DWORD()
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                    return False
                return code.value == still_active
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _check_alive(ctx: ConsoleContext, pid: int) -> bool:
    if not _is_int(pid) or pid <= 0:
        return False
    checker = ctx.pid_alive or _pid_alive
    try:
        return bool(checker(pid))
    except Exception:
        return False


def _terminate_process_tree(pid: int, proc: Any = None) -> None:
    """Best-effort process-tree termination (taskkill /T on Windows)."""
    if not _is_int(pid) or pid <= 0:
        return
    if os.name == "nt":
        try:
            kwargs: dict[str, Any] = {
                "capture_output": True,
                "text": True,
                "timeout": 10,
                "check": False,
            }
            if hasattr(subprocess, "CREATE_NO_WINDOW"):
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"], **kwargs
            )
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
            except Exception:
                pass
        return
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
    except (OSError, ProcessLookupError, PermissionError):
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass


def _read_log_tail(path: Path | None) -> list[str]:
    if path is None:
        return []
    try:
        with open(path, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            chunk_size = min(size, LOG_TAIL_MAX_BYTES)
            handle.seek(size - chunk_size)
            raw = handle.read(chunk_size)
    except OSError:
        return []
    text = raw.decode("utf-8", errors="replace")
    lines = text.splitlines()
    if size > len(raw) and lines:
        lines = lines[1:]
    lines = lines[-LOG_TAIL_LINES:]
    cleaned_lines: list[str] = []
    for line in lines:
        cleaned = redact_secrets(line)
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned)
        cleaned = cleaned.rstrip()
        if len(cleaned) > LOG_TAIL_MAX_LINE:
            cleaned = cleaned[: LOG_TAIL_MAX_LINE - 1] + "…"
        cleaned_lines.append(cleaned)
    return cleaned_lines


def _managed_status_locked(ctx: ConsoleContext) -> tuple[bool, int | None, Any]:
    """Return (alive, pid, proc_handle) for the webui-managed child."""
    paths = _service_paths(ctx)
    proc = ctx.service_proc
    if proc is not None:
        pid = getattr(proc, "pid", None)
        try:
            code = proc.poll()
        except Exception:
            code = 0
        if code is None and _is_int(pid) and pid > 0:
            return True, pid, proc
        ctx.service_proc = None
        if _is_int(pid) and _read_pid_file(paths["own_pid"]) == pid:
            _remove_file_quiet(paths["own_pid"])
    own_pid = _read_pid_file(paths["own_pid"])
    if own_pid is not None:
        if _check_alive(ctx, own_pid):
            return True, own_pid, None
        _remove_file_quiet(paths["own_pid"])
    return False, None, None


def _external_pid_locked(ctx: ConsoleContext) -> int | None:
    pid = _read_pid_file(_service_paths(ctx)["ext_pid"])
    if pid is not None and _check_alive(ctx, pid):
        return pid
    return None


def service_state(ctx: ConsoleContext) -> dict[str, Any]:
    with ctx.lock:
        managed_alive, managed_pid, _ = _managed_status_locked(ctx)
        ext_pid = None if managed_alive else _external_pid_locked(ctx)
        if managed_alive:
            running, pid, managed = True, managed_pid, True
        elif ext_pid is not None:
            running, pid, managed = True, ext_pid, False
        else:
            running, pid, managed = False, None, False
        paths = _service_paths(ctx)
        if managed_alive or (not running and paths["own_log"].is_file()):
            log_path: Path | None = paths["own_log"]
        elif ext_pid is not None and paths["ext_log"].is_file():
            log_path = paths["ext_log"]
        elif paths["own_log"].is_file():
            log_path = paths["own_log"]
        elif paths["ext_log"].is_file():
            log_path = paths["ext_log"]
        else:
            log_path = None
        log_tail = _read_log_tail(log_path)
        return {
            "ok": True,
            "running": running,
            "pid": pid,
            "interval": ctx.service_interval,
            "source": ctx.service_source,
            "managed_by_webui": managed,
            "log_tail": log_tail,
        }


def _validate_service_interval(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ApiError(
            400,
            "invalid_interval",
            "interval must be a number between 2 and 12 seconds",
        )
    interval = float(value)
    if (
        not math.isfinite(interval)
        or interval < SERVICE_INTERVAL_MIN
        or interval > SERVICE_INTERVAL_MAX
    ):
        raise ApiError(
            400,
            "invalid_interval",
            "interval must be between 2 and 12 seconds",
        )
    return interval


def api_service_start(ctx: ConsoleContext, body: Any) -> dict[str, Any]:
    if not isinstance(body, Mapping):
        raise ApiError(400, "invalid_json", "request body must be a JSON object")
    interval = _validate_service_interval(
        body.get("interval", SERVICE_DEFAULT_INTERVAL)
    )
    source = body.get("source", "opencode")
    if source not in SERVICE_SOURCES:
        raise ApiError(400, "invalid_source", 'source must be "opencode"')
    with ctx.lock:
        managed_alive, managed_pid, _ = _managed_status_locked(ctx)
        if managed_alive:
            raise ApiError(
                409,
                "service_already_running",
                "push service is already running",
                extra={"pid": managed_pid},
            )
        ext_pid = _external_pid_locked(ctx)
        if ext_pid is not None:
            raise ApiError(
                409,
                "external_service_running",
                "an external push_service is already running and is not managed by this web console",
                extra={"pid": ext_pid},
            )
        paths = _service_paths(ctx)
        try:
            ctx.out_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise ApiError(
                503,
                "service_start_failed",
                "could not create output directory",
                detail="out_dir_failed",
            )
        try:
            argv = build_push_service_command(ctx, interval, source)
        except ValueError as exc:
            raise ApiError(400, "invalid_service_config", str(exc))
        env = dict(os.environ)
        bridge_str = str(BRIDGE_ROOT)
        existing = env.get("PYTHONPATH")
        env["PYTHONPATH"] = (
            f"{bridge_str}{os.pathsep}{existing}" if existing else bridge_str
        )
        popen_factory = ctx.popen or subprocess.Popen
        platform_kwargs: dict[str, Any] = {}
        if os.name == "nt":
            if hasattr(subprocess, "CREATE_NO_WINDOW"):
                platform_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        else:
            platform_kwargs["start_new_session"] = True
        try:
            log_handle = open(paths["own_log"], "ab")
        except OSError:
            raise ApiError(
                503,
                "service_start_failed",
                "could not open service log file",
                detail="log_open_failed",
            )
        proc: Any = None
        try:
            try:
                proc = popen_factory(
                    argv,
                    cwd=str(BRIDGE_ROOT),
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log_handle,
                    stderr=subprocess.STDOUT,
                    **platform_kwargs,
                )
            except OSError:
                raise ApiError(
                    503,
                    "service_start_failed",
                    "failed to spawn push service",
                    detail="spawn_failed",
                )
        finally:
            try:
                log_handle.close()
            except OSError:
                pass
        pid = getattr(proc, "pid", None)
        if not _is_int(pid) or pid <= 0:
            try:
                proc.kill()
            except Exception:
                pass
            raise ApiError(
                503,
                "service_start_failed",
                "push service did not report a valid pid",
                detail="invalid_pid",
            )
        try:
            _write_pid_file(paths["own_pid"], pid)
        except OSError:
            try:
                (ctx.terminate_tree or _terminate_process_tree)(pid, proc)
            except Exception:
                pass
            raise ApiError(
                503,
                "service_start_failed",
                "could not write service pid file",
                detail="pid_write_failed",
            )
        ctx.service_proc = proc
        ctx.service_interval = interval
        ctx.service_source = source
        return service_state(ctx)


def api_service_stop(ctx: ConsoleContext, body: Any) -> dict[str, Any]:
    if not isinstance(body, Mapping):
        raise ApiError(400, "invalid_json", "request body must be a JSON object")
    if body.get("action") != "stop":
        raise ApiError(400, "invalid_action", 'action must be "start" or "stop"')
    with ctx.lock:
        managed_alive, managed_pid, proc = _managed_status_locked(ctx)
        stopped = False
        if managed_alive and managed_pid is not None:
            terminator = ctx.terminate_tree or _terminate_process_tree
            try:
                terminator(managed_pid, proc)
            except Exception:
                pass
            if proc is not None:
                try:
                    proc.wait(timeout=3)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    try:
                        proc.wait(timeout=1)
                    except Exception:
                        pass
            ctx.service_proc = None
            paths = _service_paths(ctx)
            if _read_pid_file(paths["own_pid"]) == managed_pid:
                _remove_file_quiet(paths["own_pid"])
            stopped = True
        else:
            ctx.service_proc = None
            ext_pid = _external_pid_locked(ctx)
            if ext_pid is not None:
                raise ApiError(
                    409,
                    "external_service_running",
                    "external push_service is not managed by this console and was not stopped",
                    extra={"pid": ext_pid},
                )
            paths = _service_paths(ctx)
            if paths["own_pid"].exists() and _read_pid_file(paths["own_pid"]) is None:
                _remove_file_quiet(paths["own_pid"])
        state = service_state(ctx)
        state["stopped"] = stopped
        return state


def api_service_post(ctx: ConsoleContext, body: Any) -> dict[str, Any]:
    if not isinstance(body, Mapping):
        raise ApiError(400, "invalid_json", "request body must be a JSON object")
    action = body.get("action")
    if action == "start":
        return api_service_start(ctx, body)
    if action == "stop":
        return api_service_stop(ctx, body)
    raise ApiError(400, "invalid_action", 'action must be "start" or "stop"')


def _cleanup_managed_child(ctx: ConsoleContext | None) -> None:
    """Stop only a child started by this process (used on CLI shutdown)."""
    if ctx is None:
        return
    with ctx.lock:
        proc = ctx.service_proc
        if proc is None:
            return
        pid = getattr(proc, "pid", None)
        ctx.service_proc = None
        try:
            code = proc.poll()
        except Exception:
            code = 0
        if code is None and _is_int(pid) and pid > 0:
            try:
                (ctx.terminate_tree or _terminate_process_tree)(pid, proc)
            except Exception:
                pass
            try:
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        paths = _service_paths(ctx)
        if _is_int(pid) and _read_pid_file(paths["own_pid"]) == pid:
            _remove_file_quiet(paths["own_pid"])


# ---------------------------------------------------------------------------
# Static assets + HTTP handler
# ---------------------------------------------------------------------------

_STATIC_ROUTES: dict[str, tuple[str, str]] = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/design": ("design.html", "text/html; charset=utf-8"),
    "/design.html": ("design.html", "text/html; charset=utf-8"),
    "/design.css": ("design.css", "text/css; charset=utf-8"),
    "/design.js": ("design.js", "application/javascript; charset=utf-8"),
}
_GET_API_PATHS = frozenset(
    {
        "/api/health",
        "/api/snapshot",
        "/api/device",
        "/api/prefs",
        "/api/service",
        "/api/screenshot",
        "/api/agents",
        "/api/voice",
    }
)
_POST_API_PATHS = frozenset({"/api/prefs", "/api/remote", "/api/service", "/api/agents"})
_GET_ONLY_API_PATHS = _GET_API_PATHS - _POST_API_PATHS
_POST_ONLY_API_PATHS = _POST_API_PATHS - _GET_API_PATHS
_KNOWN_PATHS = frozenset(
    set(_STATIC_ROUTES) | {"/favicon.ico"} | _GET_API_PATHS | _POST_API_PATHS
)
_CSP_POLICY = (
    "default-src 'self'; "
    "img-src 'self' data: blob:; "
    "style-src 'self'; "
    "script-src 'self'; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'; "
    "form-action 'self'"
)


def api_health(ctx: ConsoleContext) -> dict[str, Any]:
    return {
        "ok": True,
        "version": CONSOLE_VERSION,
        "device_id": ctx.device_id,
        "workspace": str(ctx.workspace),
        "project": ctx.project,
        "now": _now_iso(ctx),
    }


class ConsoleRequestHandler(BaseHTTPRequestHandler):
    """HTTP/1.1 handler for the local console (no request logging)."""

    server_version = "TokenDialConsole/2.5"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    @property
    def ctx(self) -> ConsoleContext:
        return self.server.context  # type: ignore[attr-defined]

    # Never log request lines/headers/bodies or exception text (secrets safety).
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def log_error(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    # -- low-level sending --------------------------------------------------

    def _send_response_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str | None,
        *,
        extra_headers: Mapping[str, str] | None = None,
        no_body: bool = False,
    ) -> None:
        self.send_response(status)
        if content_type:
            self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Pragma", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        if not no_body:
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not no_body and body:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

    def _send_json(
        self,
        status: int,
        payload: Mapping[str, Any],
        *,
        extra_headers: Mapping[str, str] | None = None,
    ) -> None:
        data = dict(payload)
        if data.get("ok") is False:
            for key in ("message", "detail"):
                value = data.get(key)
                if isinstance(value, str):
                    data[key] = redact_secrets(value)
        raw = json.dumps(
            data, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        self._send_response_bytes(
            status,
            raw,
            "application/json; charset=utf-8",
            extra_headers=extra_headers,
        )

    def _send_api_error(self, error: ApiError) -> None:
        payload: dict[str, Any] = {
            "ok": False,
            "error": error.code,
            "message": error.message,
        }
        if error.detail:
            payload["detail"] = error.detail
        if error.extra:
            payload.update(error.extra)
        headers = dict(error.headers) if error.headers else None
        if error.status == 413:
            self.close_connection = True
            headers = {**(headers or {}), "Connection": "close"}
        self._send_json(error.status, payload, extra_headers=headers)

    def _method_not_allowed(self, allow: str) -> None:
        self._send_json(
            405,
            {
                "ok": False,
                "error": "method_not_allowed",
                "message": "method not allowed",
            },
            extra_headers={"Allow": allow},
        )

    def _read_json_body(self) -> dict[str, Any]:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise ApiError(400, "invalid_body", "missing Content-Length header")
        try:
            length = int(str(raw_length).strip())
        except ValueError:
            raise ApiError(400, "invalid_body", "invalid Content-Length header")
        if length < 0:
            raise ApiError(400, "invalid_body", "invalid Content-Length header")
        if length > MAX_BODY_BYTES:
            if length <= MAX_DRAIN_BODY_BYTES:
                remaining = length
                try:
                    while remaining > 0:
                        chunk = self.rfile.read(min(remaining, 65536))
                        if not chunk:
                            break
                        remaining -= len(chunk)
                except OSError:
                    pass
            self.close_connection = True
            raise ApiError(
                413,
                "payload_too_large",
                f"request body exceeds {MAX_BODY_BYTES} bytes",
                headers={"Connection": "close"},
            )
        remaining = length
        chunks: list[bytes] = []
        try:
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 8192))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
        except OSError:
            raise ApiError(400, "invalid_body", "could not read request body")
        if remaining != 0:
            raise ApiError(400, "invalid_body", "request body was truncated")
        if not chunks:
            raise ApiError(400, "invalid_json", "request body must be a JSON object")
        try:
            text = b"".join(chunks).decode("utf-8")
            parsed = json.loads(text)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise ApiError(400, "invalid_json", "request body must be valid JSON")
        if not isinstance(parsed, dict):
            raise ApiError(400, "invalid_json", "request body must be a JSON object")
        return parsed

    def _path(self) -> str:
        path = urlsplit(self.path).path
        if (
            "\\" in path
            or "\x00" in path
            or ".." in path
            or "%2e" in path.lower()
            or "%5c" in path.lower()
            or "%00" in path.lower()
            or "//" in path
        ):
            return ""
        return path

    # -- routing ------------------------------------------------------------

    def _serve_static(self, path: str) -> None:
        filename, content_type = _STATIC_ROUTES[path]
        target = STATIC_DIR / filename
        try:
            data = target.read_bytes()
        except OSError:
            raise ApiError(404, "not_found", "static file not found")
        headers: dict[str, str] = {}
        if content_type.startswith(("text/html", "text/css", "application/javascript")):
            headers["Content-Security-Policy"] = _CSP_POLICY
        self._send_response_bytes(
            200, data, content_type, extra_headers=headers or None
        )

    def _handle_get(self) -> None:
        path = self._path()
        if path in _STATIC_ROUTES:
            self._serve_static(path)
            return
        if path == "/favicon.ico":
            self._send_response_bytes(204, b"", None, no_body=True)
            return
        if path == "/api/health":
            self._send_json(200, api_health(self.ctx))
            return
        if path == "/api/snapshot":
            self._send_json(200, api_snapshot(self.ctx))
            return
        if path == "/api/device":
            self._send_json(200, api_device(self.ctx))
            return
        if path == "/api/agents":
            self._send_json(200, api_agents_get(self.ctx))
            return
        if path == "/api/voice":
            self._send_json(200, api_voice(self.ctx))
            return
        if path == "/api/prefs":
            self._send_json(200, api_prefs_get(self.ctx))
            return
        if path == "/api/service":
            self._send_json(200, service_state(self.ctx))
            return
        if path == "/api/screenshot":
            data = api_screenshot(self.ctx)
            self._send_response_bytes(200, data, "image/png")
            return
        if path in _POST_ONLY_API_PATHS:
            self._method_not_allowed("POST")
            return
        if path in _KNOWN_PATHS:
            self._method_not_allowed("GET")
            return
        if path == "":
            raise ApiError(404, "not_found", "unknown path")
        self._send_json(
            404, {"ok": False, "error": "not_found", "message": "unknown path"}
        )

    def _handle_post(self) -> None:
        path = self._path()
        if path == "/api/prefs":
            body = self._read_json_body()
            self._send_json(200, api_prefs_post(self.ctx, body))
            return
        if path == "/api/remote":
            body = self._read_json_body()
            self._send_json(200, api_remote_post(self.ctx, body))
            return
        if path == "/api/service":
            body = self._read_json_body()
            self._send_json(200, api_service_post(self.ctx, body))
            return
        if path == "/api/agents":
            body = self._read_json_body()
            self._send_json(200, api_agents_post(self.ctx, body))
            return
        if path in _GET_ONLY_API_PATHS or path in _STATIC_ROUTES or path == "/favicon.ico":
            self._method_not_allowed("GET")
            return
        if path in _KNOWN_PATHS:
            self._method_not_allowed("GET, POST")
            return
        self._send_json(
            404, {"ok": False, "error": "not_found", "message": "unknown path"}
        )

    def do_GET(self) -> None:  # noqa: N802
        try:
            self._handle_get()
        except ApiError as error:
            self._send_api_error(error)
        except Exception:
            self._send_json(
                500,
                {
                    "ok": False,
                    "error": "internal_error",
                    "message": "internal error",
                },
            )

    def do_POST(self) -> None:  # noqa: N802
        try:
            self._handle_post()
        except ApiError as error:
            self._send_api_error(error)
        except Exception:
            self._send_json(
                500,
                {
                    "ok": False,
                    "error": "internal_error",
                    "message": "internal error",
                },
            )

    def _unsupported_method(self) -> None:
        path = self._path()
        if path in _GET_ONLY_API_PATHS or path in _STATIC_ROUTES or path == "/favicon.ico":
            allow = "GET"
        elif path in _POST_ONLY_API_PATHS:
            allow = "POST"
        elif path in _GET_API_PATHS and path in _POST_API_PATHS:
            allow = "GET, POST"
        elif path in _KNOWN_PATHS:
            allow = "GET"
        else:
            self._send_json(
                404,
                {"ok": False, "error": "not_found", "message": "unknown path"},
            )
            return
        self._method_not_allowed(allow)

    do_PUT = _unsupported_method  # noqa: N815
    do_PATCH = _unsupported_method  # noqa: N815
    do_DELETE = _unsupported_method  # noqa: N815
    do_OPTIONS = _unsupported_method  # noqa: N815
    do_HEAD = _unsupported_method  # noqa: N815


class ConsoleServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    context: ConsoleContext


def create_console_server(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    workspace: str | os.PathLike[str] | None = None,
    project: str = DEFAULT_PROJECT,
    device_id: str | None = None,
    out_dir: str | os.PathLike[str] | None = None,
    python: str | None = None,
    allow_remote: bool = False,
    fallback_out_dir: str | os.PathLike[str] | None = None,
    context: ConsoleContext | None = None,
    sessions_client: Any = None,
    sessions_factory: Callable[[], Any] | None = None,
) -> ConsoleServer:
    """Create (but do not start) the local console HTTP server."""
    if not _is_loopback_host(host) and not allow_remote:
        raise ValueError("non_loopback_host_requires_allow_remote")
    if not _is_int(port) or not 0 <= port <= 65535:
        raise ValueError("invalid_port")
    if context is None:
        ws = (
            Path(workspace).expanduser()
            if workspace is not None
            else _default_workspace_path()
        )
        out = (
            Path(out_dir).expanduser()
            if out_dir is not None
            else DEFAULT_OUT_DIR
        )
        fallback = (
            Path(fallback_out_dir).expanduser()
            if fallback_out_dir is not None
            else DEFAULT_OUT_DIR
        )
        try:
            _validate_project(project)
            _validate_device_id(device_id)
        except ValueError:
            raise
        context = ConsoleContext(
            workspace=ws,
            project=project,
            device_id=device_id,
            out_dir=out,
            fallback_out_dir=fallback,
            python=python,
            sessions_client=sessions_client,
            sessions_factory=sessions_factory,
        )
    else:
        _validate_project(context.project)
        _validate_device_id(context.device_id)
        if sessions_client is not None:
            context.sessions_client = sessions_client
        if sessions_factory is not None:
            context.sessions_factory = sessions_factory
    server = ConsoleServer((host, port), ConsoleRequestHandler)
    server.context = context
    return server


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="av_bridge.webui",
        description=(
            "Token Dial v0.9 local web console: offline control panel for "
            "snapshots, device preferences (RPC 0x2001/2/3), remote actions "
            "(0x2001/4), screenshots and the resident push service. Binds "
            "127.0.0.1 by default."
        ),
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"TCP port (0 picks a free port; default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help="bind address (default: 127.0.0.1; non-loopback requires --allow-remote)",
    )
    parser.add_argument(
        "--workspace",
        default=str(DEFAULT_WORKSPACE),
        help="ESP-Mosaico workspace containing mosaico.py",
    )
    parser.add_argument(
        "--project",
        default=DEFAULT_PROJECT,
        help=f"workspace --project argument (default: {DEFAULT_PROJECT})",
    )
    parser.add_argument(
        "--device-id",
        default=None,
        help="optional target device id forwarded to mosaico.py",
    )
    parser.add_argument(
        "--out",
        default=None,
        metavar="DIR",
        help="snapshot/service output directory (default: bridge/out)",
    )
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="allow binding a non-loopback host (no authentication; use with care)",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="do not open the default browser on startup",
    )
    return parser


def serve_console(
    server: ConsoleServer,
    *,
    url: str,
    open_browser: bool = False,
) -> int:
    """Print the URL, optionally open the browser, serve until Ctrl-C."""
    print(f"Token Dial local console: {url}", flush=True)
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        _cleanup_managed_child(getattr(server, "context", None))
        try:
            server.server_close()
        except Exception:
            pass
    return 0


def _format_bind_url(host: str, bound_port: int) -> str:
    display_host = host
    if host in ("0.0.0.0", ""):
        display_host = "127.0.0.1"
    elif host == "::":
        display_host = "::1"
    if ":" in display_host and not display_host.startswith("["):
        display_host = f"[{display_host}]"
    return f"http://{display_host}:{bound_port}"


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not _is_int(args.port) or not 0 <= args.port <= 65535:
        parser.error("--port must be an integer between 0 and 65535")
    if not _is_loopback_host(args.host) and not args.allow_remote:
        print(
            f"error: --host {args.host} is not a loopback address; "
            "pass --allow-remote to bind a non-loopback interface",
            file=sys.stderr,
        )
        return 2
    if not _is_loopback_host(args.host):
        print(
            f"warning: binding non-loopback host {args.host}; "
            "this console has no authentication",
            file=sys.stderr,
            flush=True,
        )
    try:
        workspace = Path(args.workspace).expanduser().resolve()
        out_dir = (
            Path(args.out).expanduser().resolve()
            if args.out
            else DEFAULT_OUT_DIR
        )
        server = create_console_server(
            host=args.host,
            port=args.port,
            workspace=workspace,
            project=args.project,
            device_id=args.device_id,
            out_dir=out_dir,
            allow_remote=bool(args.allow_remote),
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        reason = getattr(exc, "strerror", None) or type(exc).__name__
        print(
            f"error: could not bind {args.host}:{args.port}: {reason}",
            file=sys.stderr,
        )
        return 1
    bound = server.server_address
    bound_port = int(bound[1]) if isinstance(bound, tuple) and len(bound) > 1 else args.port
    url = _format_bind_url(args.host, bound_port)
    return serve_console(
        server, url=url, open_browser=not bool(args.no_open)
    )


__all__ = [
    "ACCENT_NAMES",
    "AVC1_MAGIC",
    "AVC1_SIZE",
    "AVC1_VERSION",
    "ACTION_ABOUT",
    "ACTION_DETAIL",
    "ACTION_HUB",
    "ACTION_MAIN",
    "ACTION_SET_LENS",
    "AGENTS_MAX_SESSIONS",
    "AGENT_PROMPT_MAX_CHARS",
    "CONSOLE_VERSION",
    "ConsoleContext",
    "ConsoleServer",
    "DEFAULT_HOST",
    "DEFAULT_PORT",
    "MAX_BODY_BYTES",
    "PREF_DEFAULTS",
    "PREF_FIELDS",
    "PREF_OFFSETS",
    "api_agents_get",
    "api_agents_post",
    "api_voice",
    "build_action_payload",
    "build_device_command",
    "build_push_service_command",
    "build_rpc_command",
    "build_screenshot_command",
    "call_rpc",
    "create_console_server",
    "main",
    "merge_prefs",
    "normalize_pref_patch",
    "pack_avc1",
    "prefs_public",
    "redact_secrets",
    "serve_console",
    "service_state",
    "unpack_avc1",
]


if __name__ == "__main__":
    raise SystemExit(main())
