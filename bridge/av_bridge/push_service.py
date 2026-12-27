"""Token Dial v0.7 resident live heartbeat push service.

Collects a fresh normalized schema-v2 snapshot, packs it into the 64-byte
``AVL1`` packet (``av_bridge.push_device``), and sends it through the official
workspace CLI (``mosaico.py iris rpc 0x2001 1 --payload-hex ...``). Designed
to run continuously so the device never hits its 15 s live freshness timeout.

Sources:
  opencode (default)  Collect real OpenCode Go official quota data by calling
                      ``av_bridge.opencode_live.collect_to_out_dir(out_dir)``
                      when importable, otherwise the module CLI
                      ``python -m av_bridge.opencode_live --out DIR``. On
                      failure nothing is pushed (no fabricated official data);
                      only explicit ``--allow-sample`` loads the demo-marked
                      sample fixture and marks ``sample=true``.
  claude | codex      Read an explicit valid v2 snapshot via ``--file`` or the
                      existing ``av_bridge.live`` convention files under
                      ``--input-dir`` (default: ``--out``).

Sequence:
  The service remembers the last allocated uint32 sequence in an atomically
  rewritten state file (default ``bridge/out/.push_sequence.json``). Each send
  takes ``max(last_state + 1, in_memory_last + 1, snapshot.sequence,
  current_epoch_seconds)`` so separate service processes/restarts never reuse
  a sequence. Every send attempt consumes its number (a failed/ambiguous send
  still advances the state), and sequences never wrap past ``0xFFFFFFFF``.
  Store state with the service; deleting it normally falls back to the
  snapshot sequence / epoch seconds floor, which is above prior epoch-based
  service packets, but a device that already accepted a higher sequence can
  reject with 0x01 until a larger sequence is used or the device reboots.

Logging / output:
  Console logs only carry time/source/seq/provider/state/hero/week/sent
  (plus ``sample=true`` and a fixed error code on failure). Raw collector
  output, raw RPC responses, payload bytes, paths and credentials are never
  printed. ``--json`` emits one JSON object per tick (NDJSON).
"""

from __future__ import annotations

import argparse
import base64
import binascii
import importlib
import inspect
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

try:  # package import (python -m av_bridge.push_service / tests)
    from . import live as live_mod
    from . import push_device
    from .agent_worker import AgentWorker
    from .gateway_raw_rpc import GatewayRawRpc
    from .opencode_agents import (
        OpenCodeAgentsError,
        OpenCodeSessions,
        state_file_exists as opencode_state_file_exists,
    )
    from .push_device import (
        DEFAULT_PROJECT,
        DEFAULT_WORKSPACE,
        PacketValueError,
        load_live_snapshot,
        pack_snapshot,
        reconcile_device,
        send_rpc,
        unpack_packet,
    )
except ImportError:  # pragma: no cover - direct script execution fallback
    import live as live_mod  # type: ignore[no-redef]
    import push_device  # type: ignore[no-redef]
    from agent_worker import AgentWorker  # type: ignore[no-redef]
    from gateway_raw_rpc import GatewayRawRpc  # type: ignore[no-redef]
    from opencode_agents import (  # type: ignore[no-redef]
        OpenCodeAgentsError,
        OpenCodeSessions,
        state_file_exists as opencode_state_file_exists,
    )
    from push_device import (  # type: ignore[no-redef]
        DEFAULT_PROJECT,
        DEFAULT_WORKSPACE,
        PacketValueError,
        load_live_snapshot,
        pack_snapshot,
        reconcile_device,
        send_rpc,
        unpack_packet,
    )

_DEFAULT_AGENT_WORKER_CLASS = AgentWorker
_DEFAULT_GATEWAY_RAW_RPC_CLASS = GatewayRawRpc
_DEFAULT_OPENCODE_SESSIONS_CLASS = OpenCodeSessions

DEFAULT_SOURCE = "opencode"
DEFAULT_OUT_DIR = push_device.DEFAULT_OUT_DIR
_ORIGINAL_PACK_SNAPSHOT = pack_snapshot
_ORIGINAL_SEND_RPC = send_rpc
_ORIGINAL_RECONCILE_DEVICE = reconcile_device
_ORIGINAL_LOAD_LIVE_SNAPSHOT = load_live_snapshot
RECONCILE_COOLDOWN_S = 30.0
DEFAULT_INTERVAL_S = 4.0
DEFAULT_RPC_TIMEOUT_S = 12.0
DEFAULT_COLLECT_TIMEOUT_S = 6.0
DEVICE_FRESHNESS_S = 15.0
SEQUENCE_MAX = 0xFFFFFFFF
DEFAULT_STATE_FILENAME = ".push_sequence.json"
DEFAULT_STATE_FILE = DEFAULT_OUT_DIR / DEFAULT_STATE_FILENAME
BRIDGE_DIR = Path(__file__).resolve().parents[1]
OPENCODE_MODULE = "av_bridge.opencode_live"

_SAFE_CODE_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
_ERROR_PREFIXED_RE = re.compile(
    r"^error:\s*[A-Za-z0-9_.-]+:\s*([a-z][a-z0-9_]{0,39})$"
)
_ERROR_PLAIN_RE = re.compile(r"^error:\s*([a-z][a-z0-9_]{0,39})$")
_HEX_RE = re.compile(r"^(?:[0-9a-fA-F]{2})+$")


class SequenceExhausted(RuntimeError):
    """Raised when no strictly increasing uint32 sequence remains."""


@dataclass
class CollectResult:
    """Result of one snapshot collection attempt."""

    ok: bool
    snapshot: dict[str, Any] | None = None
    sample: bool = False
    origin: str | None = None
    error: str | None = None
    fallback_error: str | None = None


def _now_unix() -> int:
    return int(time.time())


def _iso_time(now: int) -> str:
    try:
        return datetime.fromtimestamp(now, tz=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
    except (OverflowError, OSError, ValueError):
        return "1970-01-01T00:00:00Z"


def _safe_code(value: Any, fallback: str) -> str:
    """Reduce an error value to a fixed/safe short token (never raw detail)."""
    if isinstance(value, BaseException):
        code = getattr(value, "code", None)
        if isinstance(code, str) and _SAFE_CODE_RE.match(code):
            return code
        text = str(value).strip()
        if _SAFE_CODE_RE.match(text):
            return text
        name = type(value).__name__
        return name if _SAFE_CODE_RE.match(name) else fallback
    if isinstance(value, Mapping):
        for key in ("error", "code", "error_code"):
            if key in value:
                return _safe_code(value[key], fallback)
        return fallback
    if isinstance(value, str):
        text = value.strip()
        if _SAFE_CODE_RE.match(text):
            return text
        code = _extract_error_code_from_output(text)
        if code is not None:
            return code
        return fallback
    return fallback


def _extract_error_code_from_output(text: str) -> str | None:
    """Extract only fixed-code lines (strict lowercase codes; never raw text)."""
    if not isinstance(text, str) or not text:
        return None
    for line in reversed(text.splitlines()):
        stripped = line.strip()
        match = _ERROR_PREFIXED_RE.match(stripped)
        if match:
            return match.group(1)
        match = _ERROR_PLAIN_RE.match(stripped)
        if match:
            return match.group(1)
    return None


def _is_sample_snapshot(snapshot: Mapping[str, Any]) -> bool:
    return snapshot.get("demo") is True or snapshot.get("source") == "demo"


_AGENT_DECK_DISABLED_VALUES = frozenset({"0", "false", "off", "no"})


def _resolve_agent_deck(
    agent_deck: bool | None,
    source: str,
    environ: Mapping[str, str] | None = None,
) -> bool:
    """Resolve Agent Deck default: enabled for opencode unless disabled.

    Explicit ``--agent-deck`` / ``--no-agent-deck`` wins; otherwise
    ``--source opencode`` enables it unless ``TOKEN_DIAL_AGENT_DECK`` is one of
    ``0/false/off/no``. Other snapshot sources default to disabled.
    """
    if agent_deck is not None:
        return bool(agent_deck)
    if source != "opencode":
        return False
    env = os.environ if environ is None else environ
    raw = env.get("TOKEN_DIAL_AGENT_DECK")
    if isinstance(raw, str) and raw.strip().lower() in _AGENT_DECK_DISABLED_VALUES:
        return False
    return True


def _validate_snapshot_dict(snapshot: Mapping[str, Any]) -> dict[str, Any]:
    validator = getattr(push_device, "_validate_snapshot", None)
    if callable(validator):
        return validator(dict(snapshot))
    if not isinstance(snapshot, Mapping):
        raise PacketValueError("invalid_snapshot:object")
    return dict(snapshot)


def _looks_like_snapshot(value: Any) -> bool:
    if not isinstance(value, Mapping):
        return False
    return "schema_version" in value or (
        "provider" in value and "windows" in value
    )


def _hook(local_fn: Any, original_fn: Any, module: Any, name: str) -> Any:
    """Resolve a collaborator, honoring mocks on either this module or push_device."""
    if local_fn is not original_fn:
        return local_fn
    return getattr(module, name)


def _load_snapshot_validated(source: str, **kwargs: Any) -> Any:
    loader = _hook(
        load_live_snapshot,
        _ORIGINAL_LOAD_LIVE_SNAPSHOT,
        push_device,
        "load_live_snapshot",
    )
    return loader(source, **kwargs)


# ---------------------------------------------------------------------------
# Sequence state (cross-process, atomic)
# ---------------------------------------------------------------------------


def read_sequence_state(path: str | os.PathLike[str]) -> int | None:
    """Read the last allocated sequence; corrupt/missing state returns None."""
    target = Path(path).expanduser()
    try:
        text = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None
    if isinstance(data, Mapping):
        raw = data.get("sequence")
    elif isinstance(data, int) and not isinstance(data, bool):
        raw = data
    else:
        return None
    if isinstance(raw, bool) or not isinstance(raw, int):
        return None
    if raw < 1 or raw > SEQUENCE_MAX:
        return None
    return raw


def write_sequence_state(path: str | os.PathLike[str], sequence: int) -> None:
    """Atomically write ``{"sequence": sequence}`` via temp file + os.replace."""
    if (
        isinstance(sequence, bool)
        or not isinstance(sequence, int)
        or sequence < 1
        or sequence > SEQUENCE_MAX
    ):
        raise ValueError("invalid_sequence")
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = (
        json.dumps({"sequence": sequence}, ensure_ascii=False, sort_keys=True) + "\n"
    ).encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(
        prefix=".push_sequence-", suffix=".tmp", dir=str(target.parent)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise


# ---------------------------------------------------------------------------
# Response status parsing
# ---------------------------------------------------------------------------


def _find_response_bytes(obj: Any, depth: int = 0) -> list[int] | None:
    if depth > 6:
        return None
    if isinstance(obj, Mapping):
        raw = obj.get("bytes")
        if isinstance(raw, (list, tuple)) and len(raw) > 0:
            return list(raw)
        if isinstance(raw, str) and _HEX_RE.match(raw):
            return [int(raw[i : i + 2], 16) for i in range(0, len(raw), 2)]
        for key in ("response_hex", "payload_hex"):
            value = obj.get(key)
            if isinstance(value, str) and _HEX_RE.match(value):
                return [int(value[i : i + 2], 16) for i in range(0, len(value), 2)]
        for key in ("payload_base64", "response_base64"):
            value = obj.get(key)
            if isinstance(value, str) and value:
                try:
                    decoded = base64.b64decode(value, validate=True)
                except (binascii.Error, ValueError):
                    decoded = b""
                if decoded:
                    return list(decoded)
        for key in ("response", "result", "data", "payload"):
            if key in obj and obj[key] is not obj:
                found = _find_response_bytes(obj[key], depth + 1)
                if found is not None:
                    return found
        return None
    if isinstance(obj, (list, tuple)):
        if obj and all(
            isinstance(item, int) and not isinstance(item, bool)
            for item in obj
        ):
            return list(obj)
    return None


def _interpret_send_result(result: Any) -> tuple[bool, int | None, str | None]:
    """Return ``(ok, status_byte, error_code)`` from a push_device.send_rpc result."""
    if not isinstance(result, Mapping):
        return False, None, "invalid_response"
    if not result.get("ok"):
        raw_error = result.get("error")
        code = (
            _safe_code(raw_error, "rpc_failed")
            if raw_error is not None
            else "rpc_failed"
        )
        return False, None, code
    raw_bytes = _find_response_bytes(result.get("response"))
    if raw_bytes is None:
        return False, None, "missing_status"
    first = raw_bytes[0]
    if isinstance(first, bool) or not isinstance(first, int) or not 0 <= first <= 255:
        return False, None, "invalid_status"
    if first == 0x00:
        return True, 0, None
    return False, first, f"status_0x{first:02x}"


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class PushService:
    """One resident push service instance; supports once/bounded/loop runs."""

    def __init__(
        self,
        *,
        source: str = DEFAULT_SOURCE,
        interval: float = DEFAULT_INTERVAL_S,
        workspace: str | os.PathLike[str] | None = None,
        project: str = DEFAULT_PROJECT,
        device_id: str | None = None,
        file: str | os.PathLike[str] | None = None,
        input_dir: str | os.PathLike[str] | None = None,
        out_dir: str | os.PathLike[str] | None = None,
        state_file: str | os.PathLike[str] | None = None,
        allow_sample: bool = False,
        rpc_timeout: float = DEFAULT_RPC_TIMEOUT_S,
        collect_timeout: float = DEFAULT_COLLECT_TIMEOUT_S,
        json_mode: bool = False,
        python: str | None = None,
        agent_deck: bool | None = None,
        agent_worker_factory: Callable[[], Any] | None = None,
        raw_rpc: bool = False,
    ) -> None:
        self.source = source
        self.interval = float(interval)
        self.workspace = (
            Path(workspace).expanduser()
            if workspace is not None
            else Path(DEFAULT_WORKSPACE)
        )
        self.project = project
        self.device_id = device_id
        self.file = Path(file).expanduser() if file is not None else None
        self.input_dir = (
            Path(input_dir).expanduser() if input_dir is not None else None
        )
        self.out_dir = (
            Path(out_dir).expanduser() if out_dir is not None else Path(DEFAULT_OUT_DIR)
        )
        self.state_file = (
            Path(state_file).expanduser()
            if state_file is not None
            else Path(DEFAULT_STATE_FILE)
        )
        self.allow_sample = bool(allow_sample)
        self.rpc_timeout = float(rpc_timeout)
        self.collect_timeout = float(collect_timeout)
        self.json_mode = bool(json_mode)
        self.python = python
        self.agent_deck = _resolve_agent_deck(agent_deck, source)
        self.agent_worker_factory = agent_worker_factory
        self.agent_deck_status = "disabled" if not self.agent_deck else "not_started"
        self._agent_worker: Any = None
        self._agent_deck_warned = False
        self._last_sequence: int | None = None
        self.raw_rpc = bool(raw_rpc)
        self._raw_gateway: Any = None
        self._last_reconcile_unix: int | None = None

    # -- collection ---------------------------------------------------------

    def collect_snapshot(self) -> CollectResult:
        if self.source == "opencode":
            result = self._collect_opencode()
        else:
            result = self._collect_file_or_live(self.source)
        if not result.ok and self.allow_sample:
            sample_result = self._load_sample_snapshot(self.source)
            if sample_result.ok:
                sample_result.fallback_error = result.error
                return sample_result
        return result

    def _load_opencode_snapshot(self, out_dir: Path) -> CollectResult:
        try:
            loaded = _load_snapshot_validated(
                "opencode", input_dir=out_dir, sample=False
            )
        except (ValueError, OSError) as exc:
            return CollectResult(False, error=_safe_code(exc, "invalid_snapshot"))
        snapshot = loaded.snapshot
        return CollectResult(
            True,
            snapshot=snapshot,
            sample=bool(loaded.sample or _is_sample_snapshot(snapshot)),
            origin="opencode_live",
        )

    def _call_opencode_module(self, fn: Any, out_dir: Path) -> Any:
        try:
            signature = inspect.signature(fn)
        except (TypeError, ValueError):
            return fn(out_dir)
        parameters = signature.parameters
        kwargs: dict[str, Any] = {}
        timeout_param = parameters.get("timeout")
        has_var_keyword = any(
            param.kind == inspect.Parameter.VAR_KEYWORD
            for param in parameters.values()
        )
        if has_var_keyword or (
            timeout_param is not None
            and timeout_param.kind
            in (
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                inspect.Parameter.KEYWORD_ONLY,
            )
        ):
            kwargs["timeout"] = self.collect_timeout
        positional = [
            param
            for param in parameters.values()
            if param.kind
            in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            )
        ]
        has_var_positional = any(
            param.kind == inspect.Parameter.VAR_POSITIONAL
            for param in parameters.values()
        )
        if positional or has_var_positional:
            return fn(out_dir, **kwargs)
        if "out_dir" in parameters:
            return fn(out_dir=out_dir, **kwargs)
        return fn(out_dir, **kwargs)

    @staticmethod
    def _normalize_collector_return(value: Any) -> tuple[bool, Any]:
        if isinstance(value, (tuple, list)):
            if not value:
                return False, "empty_collector_result"
            ok = bool(value[0])
            payload = value[1] if len(value) > 1 else None
            return ok, payload
        if isinstance(value, Mapping):
            if "ok" in value and isinstance(value["ok"], bool):
                if value["ok"]:
                    return True, value.get("snapshot")
                return False, value.get("error", value.get("code"))
            return True, value
        if value is None:
            return False, None
        if isinstance(value, bool):
            return value, None
        return bool(value), None

    def _collect_opencode(self) -> CollectResult:
        out_dir = self.out_dir
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return CollectResult(False, error="out_dir_failed")

        module_error: str | None = None
        module: Any = None
        try:
            module = importlib.import_module(OPENCODE_MODULE)
        except Exception:
            module_error = "opencode_live_unavailable"
        if module is not None:
            fn = getattr(module, "collect_to_out_dir", None)
            if callable(fn):
                try:
                    raw = self._call_opencode_module(fn, out_dir)
                except Exception:
                    module_error = "opencode_live_error"
                else:
                    ok, payload = self._normalize_collector_return(raw)
                    if not ok:
                        return CollectResult(
                            False,
                            error=_safe_code(payload, "opencode_live_failed"),
                        )
                    if _looks_like_snapshot(payload):
                        try:
                            snapshot = _validate_snapshot_dict(payload)
                        except (ValueError, TypeError) as exc:
                            return CollectResult(
                                False,
                                error=_safe_code(exc, "invalid_snapshot"),
                            )
                        return CollectResult(
                            True,
                            snapshot=snapshot,
                            sample=_is_sample_snapshot(snapshot),
                            origin="opencode_live_module",
                        )
                    result = self._load_opencode_snapshot(out_dir)
                    if result.ok:
                        result.origin = "opencode_live_module"
                    return result
            else:
                module_error = "opencode_live_unavailable"

        cli_result = self._collect_opencode_cli(out_dir)
        if cli_result.ok:
            return cli_result
        return CollectResult(
            False,
            error=cli_result.error or module_error or "opencode_live_failed",
        )

    def _collect_opencode_cli(self, out_dir: Path) -> CollectResult:
        command = [
            self.python or sys.executable,
            "-m",
            "av_bridge.opencode_live",
            "--out",
            str(out_dir),
        ]
        env = dict(os.environ)
        bridge_str = str(BRIDGE_DIR)
        existing = env.get("PYTHONPATH")
        env["PYTHONPATH"] = (
            f"{bridge_str}{os.pathsep}{existing}" if existing else bridge_str
        )
        try:
            proc = subprocess.run(
                command,
                cwd=str(BRIDGE_DIR),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.collect_timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return CollectResult(False, error="opencode_live_timeout")
        except OSError:
            return CollectResult(False, error="opencode_live_spawn_failed")
        if proc.returncode != 0:
            code = _extract_error_code_from_output(
                f"{proc.stderr or ''}\n{proc.stdout or ''}"
            )
            error = (
                f"opencode_live_failed:{code}"
                if code
                else "opencode_live_failed"
            )
            return CollectResult(False, error=error)
        result = self._load_opencode_snapshot(out_dir)
        if result.ok:
            result.origin = "opencode_live_cli"
        return result

    def _collect_file_or_live(self, source: str) -> CollectResult:
        if self.file is not None:
            try:
                loaded = _load_snapshot_validated(
                    source, path=self.file, sample=False
                )
            except (ValueError, OSError) as exc:
                return CollectResult(
                    False, error=_safe_code(exc, "invalid_snapshot")
                )
            snapshot = loaded.snapshot
            return CollectResult(
                True,
                snapshot=snapshot,
                sample=bool(loaded.sample or _is_sample_snapshot(snapshot)),
                origin="file",
            )
        input_dir = self.input_dir if self.input_dir is not None else self.out_dir
        try:
            snapshot = live_mod.collect_live_snapshot(
                source, input_dir=str(input_dir), mode="live"
            )
        except Exception as exc:
            return CollectResult(False, error=_safe_code(exc, "collect_failed"))
        if snapshot is None:
            return CollectResult(False, error="no_official_data")
        try:
            snapshot = _validate_snapshot_dict(snapshot)
        except (ValueError, TypeError) as exc:
            return CollectResult(False, error=_safe_code(exc, "invalid_snapshot"))
        return CollectResult(
            True,
            snapshot=snapshot,
            sample=_is_sample_snapshot(snapshot),
            origin="live",
        )

    def _load_sample_snapshot(self, source: str) -> CollectResult:
        try:
            snapshot = live_mod.collect_live_snapshot(source, mode="sample")
        except Exception:
            snapshot = None
        if snapshot is not None:
            try:
                validated = _validate_snapshot_dict(snapshot)
            except (ValueError, TypeError):
                validated = None
            if validated is not None:
                return CollectResult(
                    True,
                    snapshot=validated,
                    sample=True,
                    origin="sample",
                )
        try:
            loaded = _load_snapshot_validated(source, sample=True)
        except (ValueError, OSError) as exc:
            return CollectResult(
                False, error=_safe_code(exc, "sample_unavailable")
            )
        return CollectResult(
            True, snapshot=loaded.snapshot, sample=True, origin="sample"
        )

    # -- sequence -----------------------------------------------------------

    def next_sequence(self, snapshot_sequence: Any, now: int) -> int:
        last_state = read_sequence_state(self.state_file)
        candidates: list[int] = []
        if last_state is not None:
            if last_state >= SEQUENCE_MAX:
                raise SequenceExhausted("sequence_exhausted")
            candidates.append(last_state + 1)
        if self._last_sequence is not None:
            if self._last_sequence >= SEQUENCE_MAX:
                raise SequenceExhausted("sequence_exhausted")
            candidates.append(self._last_sequence + 1)
        if isinstance(snapshot_sequence, int) and not isinstance(
            snapshot_sequence, bool
        ):
            if 1 <= snapshot_sequence <= SEQUENCE_MAX:
                candidates.append(snapshot_sequence)
        if isinstance(now, int) and not isinstance(now, bool):
            if 1 <= now <= SEQUENCE_MAX:
                candidates.append(now)
        if not candidates:
            return 1
        sequence = max(candidates)
        if sequence > SEQUENCE_MAX:
            raise SequenceExhausted("sequence_exhausted")
        return sequence

    # -- one tick -----------------------------------------------------------

    def _base_record(self, tick: int, now: int) -> dict[str, Any]:
        return {
            "tick": tick,
            "ts": _iso_time(now),
            "ok": False,
            "sent": False,
            "source": self.source,
            "sequence": None,
            "provider": None,
            "state": None,
            "hero_left_pct": None,
            "week_left_pct": None,
            "sample": False,
            "origin": None,
            "status": None,
            "error": None,
            "observed_unix": None,
            "fallback_error": None,
            "state_saved": None,
            "final": False,
        }

    def _get_raw_gateway(self) -> Any:
        """Return the process-wide raw Gateway client for this service.

        Push heartbeats and the Agent Deck worker share one client so the
        Gateway URL/device discovery (``mosaico.py iris status``) and the
        keep-alive HTTP connection are reused instead of duplicated.
        """
        if self._raw_gateway is None:
            self._raw_gateway = GatewayRawRpc(
                workspace=self.workspace,
                project=self.project,
                python=self.python,
                device_id=self.device_id,
            )
        return self._raw_gateway

    def _send_via_raw_gateway(self, payload_hex: str, **_kwargs: Any) -> dict[str, Any]:
        """Send one AVL1 packet with a persistent Gateway HTTP connection.

        This avoids spawning ``mosaico.py iris rpc`` (and possibly a fresh
        project Gateway session) every 4 s. Any transport error resets the
        cached client so the next call rediscovers the Gateway, while keeping
        the shared client object alive for the Agent Deck worker.
        """
        try:
            payload = bytes.fromhex(payload_hex)
            if not payload:
                return {"ok": False, "error": "invalid_payload"}
        except ValueError:
            return {"ok": False, "error": "invalid_payload"}
        try:
            gateway = self._get_raw_gateway()
            deadline_ms = max(1000, int(float(self.rpc_timeout) * 1000.0))
            response = gateway.call(0x2001, 1, payload, deadline_ms)
        except Exception as exc:
            code = getattr(exc, "code", None)
            if not isinstance(code, str) or not code:
                code = "network_error"
            gateway = self._raw_gateway
            if gateway is not None:
                try:
                    reset = getattr(gateway, "reset", None)
                    if callable(reset):
                        reset()
                    else:
                        gateway.close()
                except Exception:
                    pass
            if code in ("gateway_unavailable", "gateway_timeout", "network_error",
                        "timeout"):
                # On a fresh host boot no project Gateway exists yet. The
                # official CLI below starts it (the supervisor hides its
                # console window); following ticks use the raw connection.
                try:
                    cli_sender = _hook(
                        send_rpc,
                        _ORIGINAL_SEND_RPC,
                        push_device,
                        "send_rpc",
                    )
                    return cli_sender(
                        payload_hex,
                        workspace=self.workspace,
                        project=self.project,
                        device_id=self.device_id,
                        timeout=self.rpc_timeout,
                        python=self.python,
                    )
                except Exception:
                    pass
            return {"ok": False, "error": code}
        raw = bytes(response) if isinstance(response, (bytes, bytearray, memoryview)) else b""
        if not raw:
            return {"ok": False, "error": "invalid_response"}
        if raw[0] == 0x00:
            return {"ok": True, "response": list(raw)}
        return {"ok": False, "error": "rpc_rejected", "response": list(raw)}

    def _reconcile_stale_ownership(self) -> bool:
        """Release a dead Gateway session's claim after an HTTP 409 failure.

        ``iris status`` is checked first so a live owner is never contested;
        only an orphaned claim (``owner_alive=False``) is reconciled through
        the official CLI. Attempts are throttled to one per cooldown.
        """
        gateway = self._raw_gateway
        if gateway is None:
            return False
        now = _now_unix()
        last = self._last_reconcile_unix
        if last is not None and 0 <= now - last < RECONCILE_COOLDOWN_S:
            return False
        self._last_reconcile_unix = now
        try:
            orphaned = bool(gateway.has_orphaned_claim())
        except Exception:
            return False
        if not orphaned:
            return False
        reconciler = _hook(
            reconcile_device,
            _ORIGINAL_RECONCILE_DEVICE,
            push_device,
            "reconcile_device",
        )
        try:
            result = reconciler(
                workspace=self.workspace,
                project=self.project,
                device_id=self.device_id,
                python=self.python,
            )
        except Exception:
            return False
        if not (isinstance(result, Mapping) and result.get("ok")):
            return False
        try:
            gateway.reset()
        except Exception:
            pass
        return True

    def run_tick(self, tick: int = 1) -> dict[str, Any]:
        now = _now_unix()
        record = self._base_record(tick, now)
        collect = self.collect_snapshot()
        if not collect.ok or collect.snapshot is None:
            record["error"] = collect.error or "collect_failed"
            record["fallback_error"] = collect.fallback_error
            return record

        snapshot = collect.snapshot
        record["provider"] = (
            snapshot.get("provider")
            if isinstance(snapshot.get("provider"), str)
            else None
        )
        record["state"] = (
            snapshot.get("state")
            if isinstance(snapshot.get("state"), str)
            else None
        )
        record["sample"] = bool(
            collect.sample or _is_sample_snapshot(snapshot)
        )
        record["origin"] = collect.origin
        record["fallback_error"] = collect.fallback_error

        try:
            sequence = self.next_sequence(snapshot.get("sequence"), now)
        except SequenceExhausted:
            record["error"] = "sequence_exhausted"
            return record

        if now < 0 or now > SEQUENCE_MAX:
            record["error"] = "invalid_observed_unix"
            return record

        try:
            packer = _hook(
                pack_snapshot,
                _ORIGINAL_PACK_SNAPSHOT,
                push_device,
                "pack_snapshot",
            )
            packet = packer(
                snapshot, sequence=sequence, observed_unix=now
            )
        except Exception as exc:
            code = _safe_code(exc, "pack_failed")
            record["error"] = (
                code if code.startswith("pack_failed") else f"pack_failed:{code}"
            )
            return record

        record["sequence"] = sequence
        record["observed_unix"] = now
        try:
            fields = unpack_packet(packet)
        except Exception:
            fields = {}
        record["hero_left_pct"] = fields.get("hero_left_pct")
        record["week_left_pct"] = fields.get("week_left_pct")

        try:
            if self.raw_rpc:
                sender = self._send_via_raw_gateway
            else:
                sender = _hook(
                    send_rpc,
                    _ORIGINAL_SEND_RPC,
                    push_device,
                    "send_rpc",
                )
            result = sender(
                packet.hex(),
                workspace=self.workspace,
                project=self.project,
                device_id=self.device_id,
                timeout=self.rpc_timeout,
            )
        except Exception:
            result = {"ok": False, "error": "send_exception"}

        self._last_sequence = sequence
        try:
            write_sequence_state(self.state_file, sequence)
            record["state_saved"] = True
        except (OSError, ValueError):
            record["state_saved"] = False

        ok, status, error = _interpret_send_result(result)
        record["ok"] = ok
        record["sent"] = ok
        record["status"] = status
        record["error"] = error if not ok else None
        if not ok and error in ("http_409", "rpc_failed"):
            # A dead Gateway owner blocks every RPC with 409; clear the
            # orphaned claim so the next tick can send again.
            self._reconcile_stale_ownership()
        return record

    # -- Agent Deck worker lifecycle ---------------------------------------

    def _create_agent_worker(self) -> Any:
        if self.agent_worker_factory is not None:
            return self.agent_worker_factory()
        default_classes = (
            AgentWorker is _DEFAULT_AGENT_WORKER_CLASS
            and GatewayRawRpc is _DEFAULT_GATEWAY_RAW_RPC_CLASS
            and OpenCodeSessions is _DEFAULT_OPENCODE_SESSIONS_CLASS
        )
        if default_classes:
            try:
                available = bool(opencode_state_file_exists())
            except Exception:
                available = False
            if not available:
                raise OpenCodeAgentsError("state_unavailable")
        gateway = self._get_raw_gateway()
        sessions = OpenCodeSessions()
        return AgentWorker(
            rpc=gateway.call,
            sessions_client=sessions,
            status_path=self.out_dir / "agent_worker_state.json",
        )

    def _start_agent_deck(self, err_stream: Any) -> Any:
        if not self.agent_deck:
            self.agent_deck_status = "disabled"
            return None
        if self._agent_worker is not None:
            return self._agent_worker
        try:
            worker = self._create_agent_worker()
            if worker is None:
                raise RuntimeError("no_worker")
            start = getattr(worker, "start", None)
            if callable(start):
                start()
            self._agent_worker = worker
            self.agent_deck_status = "started"
            return worker
        except Exception as exc:
            code = _safe_code(exc, "init_failed")
            self.agent_deck_status = f"unavailable:{code}"
            if not self._agent_deck_warned:
                try:
                    print(f"warning: agent_deck: {code}", file=err_stream, flush=True)
                except Exception:
                    pass
                self._agent_deck_warned = True
            return None

    def _stop_agent_deck(self) -> None:
        worker = self._agent_worker
        self._agent_worker = None
        if worker is None:
            return
        try:
            stop = getattr(worker, "stop", None)
            if callable(stop):
                stop(timeout=2.0)
        except Exception:
            pass
        if self.agent_deck_status == "started":
            self.agent_deck_status = "stopped"

    # -- loop ---------------------------------------------------------------

    def run(
        self,
        *,
        once: bool = False,
        max_ticks: int | None = None,
        out_stream: Any = None,
        err_stream: Any = None,
    ) -> int:
        out = out_stream if out_stream is not None else sys.stdout
        err = err_stream if err_stream is not None else sys.stderr
        if once:
            total: int | None = 1
        elif max_ticks is not None:
            total = int(max_ticks)
            if total < 1:
                raise ValueError("max_ticks must be >= 1")
        else:
            total = None
        bounded = total is not None
        ticks = 0
        failures = 0

        self._start_agent_deck(err)
        try:
            try:
                while total is None or ticks < total:
                    ticks += 1
                    is_final = bounded and ticks == total
                    try:
                        record = self.run_tick(tick=ticks)
                    except KeyboardInterrupt:
                        raise
                    except Exception:
                        now = _now_unix()
                        record = self._base_record(ticks, now)
                        record["error"] = "internal_error"
                    record["final"] = is_final
                    if not record["ok"]:
                        failures += 1
                    if self.json_mode:
                        print(
                            json.dumps(
                                record, ensure_ascii=False, sort_keys=True
                            ),
                            file=out,
                            flush=True,
                        )
                    else:
                        print(format_log_line(record), file=out, flush=True)
                    if bounded and ticks >= total:
                        break
                    if self.interval > 0:
                        time.sleep(self.interval)
            except KeyboardInterrupt:
                print("interrupted", file=err, flush=True)
                return 0
            if bounded:
                return 1 if failures else 0
            return 0
        finally:
            self._stop_agent_deck()
            if self._raw_gateway is not None:
                try:
                    self._raw_gateway.close()
                except Exception:
                    pass
                self._raw_gateway = None


def format_log_line(record: Mapping[str, Any]) -> str:
    """Minimal one-line log: time/source/seq/provider/state/hero/week/sent."""
    sequence = record.get("sequence")
    hero = record.get("hero_left_pct")
    week = record.get("week_left_pct")
    sent = "ok" if record.get("sent") else "error"
    parts = [
        str(record.get("ts") or "-"),
        f"source={record.get('source') or '-'}",
        f"seq={sequence if sequence is not None else '-'}",
        f"provider={record.get('provider') or '-'}",
        f"state={record.get('state') or '-'}",
        f"hero={hero if hero is not None else '-'}",
        f"week={week if week is not None else '-'}",
    ]
    if record.get("sample"):
        parts.append("sample=true")
    parts.append(f"sent={sent}")
    if not record.get("sent") and record.get("error"):
        parts.append(f"error={record.get('error')}")
    return " ".join(parts)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="av_bridge.push_service",
        description=(
            "Token Dial v0.7 resident live heartbeat: collect a real snapshot "
            "(OpenCode official usage / Claude / Codex), pack the 64-byte AVL1 "
            "packet, and send it via mosaico.py iris rpc 0x2001 1 with a "
            "cross-process monotonically increasing sequence."
        ),
    )
    parser.add_argument(
        "--source",
        choices=("opencode", "claude", "codex"),
        default=DEFAULT_SOURCE,
        help="snapshot source (default: opencode)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=DEFAULT_INTERVAL_S,
        metavar="S",
        help="seconds between ticks, >=0 and <15 (default: 4.0)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="run one tick; exit nonzero if collection/send fails",
    )
    parser.add_argument(
        "--max-ticks",
        type=int,
        default=None,
        metavar="N",
        help="run N ticks then exit (nonzero if any tick failed)",
    )
    parser.add_argument(
        "--project",
        default=DEFAULT_PROJECT,
        help="workspace --project argument (default: projects/token_dial)",
    )
    parser.add_argument(
        "--workspace",
        default=str(DEFAULT_WORKSPACE),
        help="ESP-Mosaico workspace containing mosaico.py",
    )
    parser.add_argument(
        "--device-id",
        default=None,
        help="optional target device id forwarded to mosaico.py",
    )
    parser.add_argument(
        "--file",
        default=None,
        metavar="PATH",
        help="valid v2 snapshot JSON for --source claude|codex (no fallback)",
    )
    parser.add_argument(
        "--input-dir",
        default=None,
        metavar="DIR",
        help=(
            "input dir for claude_statusline.json / codex_rollout.jsonl "
            "(default: --out dir)"
        ),
    )
    parser.add_argument(
        "--out",
        default=None,
        metavar="DIR",
        help="collector output directory (default: bridge/out)",
    )
    parser.add_argument(
        "--state-file",
        default=None,
        metavar="PATH",
        help=(
            "sequence state file "
            "(default: bridge/out/.push_sequence.json)"
        ),
    )
    parser.add_argument(
        "--allow-sample",
        action="store_true",
        help=(
            "explicitly allow demo-marked sample fallback when real collection "
            "fails (logged as sample=true; never default)"
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="emit one machine-readable JSON object per tick (NDJSON)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_RPC_TIMEOUT_S,
        metavar="S",
        help="RPC subprocess timeout per packet in seconds (default: 12)",
    )
    parser.add_argument(
        "--collect-timeout",
        type=float,
        default=DEFAULT_COLLECT_TIMEOUT_S,
        metavar="S",
        help="collector timeout in seconds (default: 6)",
    )
    parser.add_argument(
        "--raw-rpc",
        action="store_true",
        help=(
            "send AVL1 packets through a persistent Gateway raw HTTP RPC "
            "connection instead of spawning mosaico.py per tick"
        ),
    )
    parser.add_argument(
        "--agent-deck",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "enable/disable the local OpenCode Agent Deck worker "
            "(default: enabled with --source opencode unless "
            "TOKEN_DIAL_AGENT_DECK=0)"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if (
        not math.isfinite(args.interval)
        or args.interval < 0
        or args.interval >= DEVICE_FRESHNESS_S
    ):
        parser.error(
            "--interval must be a finite number >= 0 and < 15 "
            "(device live freshness is 15s)"
        )
    if args.once and args.max_ticks is not None:
        parser.error("--once and --max-ticks are mutually exclusive")
    if args.max_ticks is not None and args.max_ticks < 1:
        parser.error("--max-ticks must be >= 1")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be a finite number > 0")
    if not math.isfinite(args.collect_timeout) or args.collect_timeout <= 0:
        parser.error("--collect-timeout must be a finite number > 0")
    if args.source == "opencode" and args.file:
        parser.error("--file is only supported with --source claude or codex")

    service = PushService(
        source=args.source,
        interval=args.interval,
        workspace=args.workspace,
        project=args.project,
        device_id=args.device_id,
        file=args.file,
        input_dir=args.input_dir,
        out_dir=args.out,
        state_file=args.state_file,
        allow_sample=args.allow_sample,
        rpc_timeout=args.timeout,
        collect_timeout=args.collect_timeout,
        json_mode=args.json,
        agent_deck=args.agent_deck,
        raw_rpc=args.raw_rpc,
    )
    return service.run(once=args.once, max_ticks=args.max_ticks)


if __name__ == "__main__":
    raise SystemExit(main())
