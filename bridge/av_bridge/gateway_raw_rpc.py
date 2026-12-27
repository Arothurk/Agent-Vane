"""Fast host -> Gateway raw RPC transport for Token Dial v1.0 Agent Deck.

Discovers the local project Gateway URL (``TOKEN_DIAL_GATEWAY_URL`` override,
otherwise the official ``mosaico.py iris status --project ... --json`` query),
then sends keep-alive HTTP POSTs to::

    /v2/devices/{device_id}/rpc/raw

with JSON body ``{service_id, method_id, deadline_ms, payload_base64}`` and an
``X-Operation-ID`` UUID header. Responses are decoded from
``response.payload_base64`` (compatible with ``payload_hex``, ``bytes`` and
top-level fields).

Standard library only (``http.client`` keep-alive). Never logs requests,
responses, status CLI output, payloads or credentials; failures raise
``RawRpcError`` with a fixed code such as ``network_error`` / ``http_500``.
"""

from __future__ import annotations

import base64
import binascii
import http.client
import json
import math
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Any, Callable, Mapping

try:  # package import
    from .device_gate import quiet_lock_path, wait_quiet_window
    from .push_device import DEFAULT_PROJECT, DEFAULT_WORKSPACE
except ImportError:  # pragma: no cover - direct script execution fallback
    from device_gate import quiet_lock_path, wait_quiet_window  # type: ignore[no-redef]
    from push_device import DEFAULT_PROJECT, DEFAULT_WORKSPACE  # type: ignore[no-redef]

GATEWAY_URL_ENV = "TOKEN_DIAL_GATEWAY_URL"
RPC_SERVICE_ID = 0x2001
RPC_PATH_TEMPLATE = "/v2/devices/{device_id}/rpc/raw"
DEFAULT_RPC_DEADLINE_MS = 1300
DEFAULT_HTTP_TIMEOUT_S = 5.0
DEFAULT_STATUS_TIMEOUT_S = 10.0
DEFAULT_DISCOVERY_COOLDOWN_S = 1.0
MAX_RPC_RESPONSE_BYTES = 1_048_576

_CODE_RE = re.compile(r"^[a-z0-9_]{1,48}$")
_HEX_RE = re.compile(r"^(?:[0-9a-fA-F]{2})+$")
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)


class RawRpcError(RuntimeError):
    """Fixed-code raw RPC/Gateway error (no payload/credentials/body text)."""

    def __init__(self, code: str = "raw_rpc_failed") -> None:
        if not isinstance(code, str) or not _CODE_RE.match(code):
            code = "raw_rpc_failed"
        self.code = code
        super().__init__(code)


def _validate_base_url(value: Any) -> str:
    if not isinstance(value, str):
        raise RawRpcError("invalid_gateway_url")
    text = value.strip()
    if not text or any(ord(ch) < 0x20 or ch.isspace() for ch in text):
        raise RawRpcError("invalid_gateway_url")
    try:
        parts = urllib.parse.urlsplit(text)
    except ValueError:
        raise RawRpcError("invalid_gateway_url") from None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise RawRpcError("invalid_gateway_url")
    if parts.username is not None or parts.password is not None:
        raise RawRpcError("invalid_gateway_url")
    path = parts.path.rstrip("/")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def _decode_b64(value: Any) -> bytes:
    if not isinstance(value, str):
        raise RawRpcError("invalid_payload")
    try:
        return base64.b64decode(value.encode("ascii"), validate=True)
    except (binascii.Error, ValueError, UnicodeEncodeError):
        raise RawRpcError("invalid_payload") from None


def _decode_hex(value: Any) -> bytes:
    if not isinstance(value, str):
        raise RawRpcError("invalid_payload")
    text = value.strip()
    if text.startswith("0x") or text.startswith("0X"):
        text = text[2:]
    if not text or not _HEX_RE.match(text):
        raise RawRpcError("invalid_payload")
    try:
        return bytes.fromhex(text)
    except ValueError:
        raise RawRpcError("invalid_payload") from None


def _decode_bytes_field(value: Any) -> bytes:
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    if isinstance(value, list):
        out = bytearray()
        for item in value:
            if isinstance(item, bool) or not isinstance(item, int) or not 0 <= item <= 255:
                raise RawRpcError("invalid_payload")
            out.append(item)
        return bytes(out)
    if isinstance(value, str):
        return _decode_hex(value)
    raise RawRpcError("invalid_payload")


def _decode_payload_from_container(container: Mapping[str, Any]) -> bytes | None:
    if "payload_base64" in container and container["payload_base64"] is not None:
        return _decode_b64(container["payload_base64"])
    if "payload_hex" in container and container["payload_hex"] is not None:
        return _decode_hex(container["payload_hex"])
    if "bytes" in container and container["bytes"] is not None:
        return _decode_bytes_field(container["bytes"])
    return None


def parse_raw_rpc_response(raw: bytes | str | Mapping[str, Any]) -> bytes:
    """Decode a Gateway raw-RPC HTTP response body into response bytes."""
    if isinstance(raw, Mapping):
        obj: Any = raw
    else:
        if isinstance(raw, str):
            raw_bytes = raw.encode("utf-8", "replace")
        elif isinstance(raw, (bytes, bytearray, memoryview)):
            raw_bytes = bytes(raw)
        else:
            raise RawRpcError("invalid_response")
        if not raw_bytes or not raw_bytes.strip():
            raise RawRpcError("invalid_response")
        try:
            obj = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
            raise RawRpcError("invalid_response") from None
    if not isinstance(obj, Mapping):
        raise RawRpcError("invalid_response")
    if obj.get("ok") is False:
        raise RawRpcError("rpc_rejected")
    candidates: list[Mapping[str, Any]] = []
    response = obj.get("response")
    if isinstance(response, Mapping):
        nested = response.get("response")
        if isinstance(nested, Mapping):
            candidates.append(nested)
        candidates.append(response)
    for key in ("result", "data"):
        value = obj.get(key)
        if isinstance(value, Mapping):
            candidates.append(value)
    candidates.append(obj)
    for container in candidates:
        payload = _decode_payload_from_container(container)
        if payload is not None:
            return payload
    raise RawRpcError("missing_payload")


def _collect_device_ids(obj: Any, found: list[str], depth: int = 0) -> None:
    if depth > 8:
        return
    if isinstance(obj, Mapping):
        for key in ("device_id", "deviceId"):
            value = obj.get(key)
            if isinstance(value, str) and value.strip():
                found.append(value.strip())
        for key in ("device_ids", "deviceIds"):
            value = obj.get(key)
            if isinstance(value, (list, tuple)):
                for item in value:
                    if isinstance(item, str) and item.strip():
                        found.append(item.strip())
        claims = obj.get("claims")
        if isinstance(claims, list):
            for claim in claims:
                if isinstance(claim, Mapping):
                    value = claim.get("device_id")
                    if isinstance(value, str) and value.strip():
                        found.append(value.strip())
        session = obj.get("session")
        if isinstance(session, Mapping):
            _collect_device_ids(session, found, depth + 1)
        gateway_list = obj.get("gateways")
        if isinstance(gateway_list, list):
            for gateway in gateway_list:
                if isinstance(gateway, Mapping):
                    _collect_device_ids(gateway, found, depth + 1)
    elif isinstance(obj, list):
        for item in obj:
            _collect_device_ids(item, found, depth + 1)


def _status_url_and_devices(data: Any) -> tuple[str | None, list[str]]:
    found_devices: list[str] = []
    if isinstance(data, Mapping):
        if data.get("ok") is False:
            raise RawRpcError("gateway_status_failed")
        gateways = data.get("gateways")
        if isinstance(gateways, list):
            # Pick the first live/reachable gateway session, if any.
            for gateway in gateways:
                if not isinstance(gateway, Mapping):
                    continue
                if gateway.get("running") is False or gateway.get("reachable") is False:
                    continue
                url, devices = _status_url_and_devices(gateway)
                if url:
                    return url, devices or found_devices
            return None, []
        if data.get("running") is False or data.get("reachable") is False:
            return None, []
        state = data.get("state")
        if isinstance(state, str) and state in ("unreachable", "orphaned"):
            return None, []
        url: str | None = None
        direct = data.get("url")
        if isinstance(direct, str) and direct.strip():
            url = direct.strip()
        session = data.get("session")
        if isinstance(session, Mapping):
            session_url = session.get("url")
            if isinstance(session_url, str) and session_url.strip():
                url = session_url.strip()
            if session.get("alive") is False and data.get("running") is True:
                # Registry says alive; trust the URL only if explicitly live.
                pass
        _collect_device_ids(data, found_devices)
        # Deduplicate preserving order.
        seen: set[str] = set()
        unique = []
        for item in found_devices:
            if item not in seen:
                seen.add(item)
                unique.append(item)
        return url, unique
    if data is None:
        return None, []
    raise RawRpcError("gateway_status_invalid")


def _parse_status_output(raw: Any) -> Any:
    if isinstance(raw, Mapping):
        return raw
    if isinstance(raw, (bytes, bytearray)):
        try:
            raw = bytes(raw).decode("utf-8")
        except UnicodeDecodeError:
            raise RawRpcError("gateway_status_invalid") from None
    if not isinstance(raw, str):
        raise RawRpcError("gateway_status_invalid")
    text = raw.strip()
    if not text:
        raise RawRpcError("gateway_status_invalid")
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        pass
    for line in reversed(text.splitlines()):
        candidate = line.strip()
        if not candidate.startswith("{"):
            continue
        try:
            parsed = json.loads(candidate)
        except (json.JSONDecodeError, ValueError):
            continue
        return parsed
    raise RawRpcError("gateway_status_invalid")


class GatewayRawRpc:
    """Keep-alive HTTP raw RPC client for the local Mosaico Gateway."""

    def __init__(
        self,
        *,
        workspace: str | os.PathLike[str] | None = None,
        project: str = DEFAULT_PROJECT,
        python: str | None = None,
        device_id: str | None = None,
        status_runner: Callable[[], Any] | None = None,
        timeout: float = DEFAULT_HTTP_TIMEOUT_S,
        status_timeout: float = DEFAULT_STATUS_TIMEOUT_S,
        environ: Mapping[str, str] | None = None,
        connection_factory: Callable[..., http.client.HTTPConnection] | None = None,
        clock: Callable[[], float] | None = None,
        discovery_cooldown: float = DEFAULT_DISCOVERY_COOLDOWN_S,
    ) -> None:
        self.workspace = (
            Path(workspace).expanduser() if workspace is not None else Path(DEFAULT_WORKSPACE)
        )
        self.project = project
        self.python = python
        self.device_id = (
            device_id.strip() if isinstance(device_id, str) and device_id.strip() else None
        )
        self._status_runner = status_runner
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise RawRpcError("invalid_timeout")
        if not math.isfinite(timeout) or timeout <= 0:
            raise RawRpcError("invalid_timeout")
        self.timeout = float(timeout)
        if isinstance(status_timeout, bool) or not isinstance(status_timeout, (int, float)):
            raise RawRpcError("invalid_timeout")
        if not math.isfinite(status_timeout) or status_timeout <= 0:
            raise RawRpcError("invalid_timeout")
        self.status_timeout = float(status_timeout)
        if isinstance(discovery_cooldown, bool) or not isinstance(
            discovery_cooldown, (int, float)
        ):
            raise RawRpcError("invalid_cooldown")
        if not math.isfinite(discovery_cooldown) or discovery_cooldown < 0:
            raise RawRpcError("invalid_cooldown")
        self.discovery_cooldown = float(discovery_cooldown)
        self._clock = clock if callable(clock) else time.monotonic
        self._environ = environ
        self._connection_factory = connection_factory
        self._lock = threading.Lock()
        self._target: tuple[str, str] | None = None
        self._conn: http.client.HTTPConnection | None = None
        self._conn_key: tuple[str, str, int | None] | None = None
        self._discovery_failed_at: float | None = None
        self._discovery_error_code: str | None = None

    # -- discovery ---------------------------------------------------------

    def _env(self) -> Mapping[str, str]:
        return os.environ if self._environ is None else self._environ

    def _run_status_cli(self) -> str:
        script = self.workspace / "mosaico.py"
        command = [
            self.python or sys.executable,
            str(script),
            "iris",
            "status",
            "--project",
            self.project,
            "--json",
        ]
        env = dict(os.environ)
        env.setdefault("PYTHONUTF8", "1")
        try:
            proc = subprocess.run(
                command,
                cwd=str(self.workspace),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.status_timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise RawRpcError("gateway_timeout") from None
        except OSError:
            raise RawRpcError("gateway_unavailable") from None
        if proc.returncode != 0:
            raise RawRpcError("gateway_unavailable")
        return proc.stdout

    def _query_status(self) -> Any:
        if self._status_runner is not None:
            try:
                raw = self._status_runner()
            except RawRpcError:
                raise
            except Exception:
                raise RawRpcError("gateway_unavailable") from None
        else:
            raw = self._run_status_cli()
        return _parse_status_output(raw)

    def has_orphaned_claim(self) -> bool:
        """True when ``iris status`` shows our device owned by a dead session.

        After an ungraceful host/Gateway shutdown the device claim stays in the
        shared project registry with ``owner_alive=False``. The official CLI
        refuses RPC in that state (HTTP 409) until an explicit reconcile.
        Raises ``RawRpcError`` when status cannot be read.
        """
        device_id = self.device_id
        if not isinstance(device_id, str) or not device_id:
            return False
        status = self._query_status()
        claims = status.get("claims") if isinstance(status, Mapping) else None
        if not isinstance(claims, list):
            return False
        return any(
            isinstance(claim, Mapping)
            and claim.get("device_id") == device_id
            and claim.get("state") == "owned"
            and claim.get("owner_alive") is False
            for claim in claims
        )

    def _discover(self) -> tuple[str, str]:
        env = self._env()
        env_url = env.get(GATEWAY_URL_ENV) if isinstance(env, Mapping) else None
        device_id = self.device_id
        base_url: str | None = None
        if isinstance(env_url, str) and env_url.strip():
            base_url = _validate_base_url(env_url)
        status_payload: Any = None
        if base_url is None:
            status_payload = self._query_status()
            url, devices = _status_url_and_devices(status_payload)
            if not url:
                raise RawRpcError("gateway_unavailable")
            base_url = _validate_base_url(url)
            if device_id is None:
                if len(devices) == 1:
                    device_id = devices[0]
                elif len(devices) > 1:
                    raise RawRpcError("device_ambiguous")
        elif device_id is None:
            status_payload = self._query_status()
            _, devices = _status_url_and_devices(status_payload)
            if len(devices) == 1:
                device_id = devices[0]
            elif len(devices) > 1:
                raise RawRpcError("device_ambiguous")
        if not device_id:
            raise RawRpcError("device_unavailable")
        return base_url, device_id

    def _now(self) -> float:
        try:
            value = float(self._clock())
        except Exception:
            return 0.0
        return value if math.isfinite(value) else 0.0

    def _get_target(self) -> tuple[str, str]:
        if self._target is not None:
            return self._target
        if (
            self.discovery_cooldown > 0
            and self._discovery_error_code is not None
            and self._discovery_failed_at is not None
            and (self._now() - self._discovery_failed_at) < self.discovery_cooldown
        ):
            # Collapse repeated status-CLI spawns while the Gateway is down.
            raise RawRpcError(self._discovery_error_code)
        try:
            target = self._discover()
        except RawRpcError as exc:
            self._discovery_failed_at = self._now()
            self._discovery_error_code = exc.code
            raise
        self._target = target
        self._discovery_failed_at = None
        self._discovery_error_code = None
        return target

    # -- HTTP keep-alive ---------------------------------------------------

    def _get_connection(self, base_url: str) -> tuple[http.client.HTTPConnection, str]:
        parts = urllib.parse.urlsplit(base_url)
        scheme = parts.scheme
        host = parts.hostname or ""
        port = parts.port
        key = (scheme, host, port)
        if self._conn is not None and self._conn_key == key:
            return self._conn, parts.path.rstrip("/")
        self._close_connection()
        if self._connection_factory is not None:
            conn = self._connection_factory(scheme, host, port, self.timeout)
        elif scheme == "https":
            conn = http.client.HTTPSConnection(host, port, timeout=self.timeout)
        else:
            conn = http.client.HTTPConnection(host, port, timeout=self.timeout)
        self._conn = conn
        self._conn_key = key
        return conn, parts.path.rstrip("/")

    def _close_connection(self) -> None:
        conn = self._conn
        self._conn = None
        self._conn_key = None
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    def _reset_transport(self, *, clear_target: bool) -> None:
        self._close_connection()
        if clear_target:
            self._target = None
            self._discovery_failed_at = None
            self._discovery_error_code = None

    def close(self) -> None:
        with self._lock:
            self._close_connection()

    def reset(self) -> None:
        with self._lock:
            self._reset_transport(clear_target=True)

    # -- RPC call ----------------------------------------------------------

    def call(
        self,
        service_id: int,
        method_id: int,
        payload: bytes,
        deadline_ms: int = DEFAULT_RPC_DEADLINE_MS,
    ) -> bytes:
        if isinstance(service_id, str):
            try:
                service_id = int(service_id, 0)
            except ValueError:
                raise RawRpcError("invalid_service_id") from None
        if isinstance(service_id, bool) or not isinstance(service_id, int) or not 0 <= service_id <= 0xFFFF:
            raise RawRpcError("invalid_service_id")
        if isinstance(method_id, bool) or not isinstance(method_id, int) or not 0 <= method_id <= 0xFFFF:
            raise RawRpcError("invalid_method_id")
        if not isinstance(payload, (bytes, bytearray, memoryview)):
            raise RawRpcError("invalid_payload")
        if isinstance(deadline_ms, bool) or not isinstance(deadline_ms, (int, float)):
            raise RawRpcError("invalid_deadline")
        if not math.isfinite(deadline_ms) or deadline_ms <= 0:
            raise RawRpcError("invalid_deadline")
        deadline = int(deadline_ms)
        payload_bytes = bytes(payload)
        body = json.dumps(
            {
                "service_id": service_id,
                "method_id": method_id,
                "deadline_ms": deadline,
                "payload_base64": base64.b64encode(payload_bytes).decode("ascii"),
            },
            ensure_ascii=True,
            separators=(",", ":"),
        ).encode("utf-8")
        operation_id = str(uuid.uuid4())
        wait_quiet_window(quiet_lock_path(self._environ), timeout=5.0)

        with self._lock:
            last_error = RawRpcError("network_error")
            # Attempt 0 uses the cached target; a stale keep-alive drop retries
            # the same target once on a fresh socket (attempt 1). If that also
            # fails, clear the target and let attempt 2 rediscover a Gateway
            # that restarted on a new port, all within this call.
            for attempt in range(3):
                try:
                    base_url, device_id = self._get_target()
                    conn, path_prefix = self._get_connection(base_url)
                    quoted = urllib.parse.quote(device_id, safe="")
                    path = f"{path_prefix}{RPC_PATH_TEMPLATE.format(device_id=quoted)}"
                    headers = {
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                        "X-Operation-ID": operation_id,
                        "Connection": "keep-alive",
                    }
                    conn.request("POST", path, body=body, headers=headers)
                    response = conn.getresponse()
                    status = response.status
                    raw = response.read(MAX_RPC_RESPONSE_BYTES + 1)
                    if len(raw) > MAX_RPC_RESPONSE_BYTES:
                        self._reset_transport(clear_target=True)
                        raise RawRpcError("invalid_response")
                    if not (200 <= status < 300):
                        self._reset_transport(clear_target=True)
                        last_error = RawRpcError(f"http_{status}")
                        if attempt == 0:
                            continue
                        raise last_error from None
                    try:
                        return parse_raw_rpc_response(raw)
                    except RawRpcError:
                        raise
                except RawRpcError as exc:
                    # Retry only transport/HTTP status failures; payload/schema
                    # errors are deterministic responses from the Gateway.
                    if exc.code.startswith("http_") and attempt == 0:
                        last_error = exc
                        continue
                    raise
                except (http.client.HTTPException, OSError, TimeoutError, socket.timeout) as exc:
                    if isinstance(exc, (TimeoutError, socket.timeout)):
                        last_error = RawRpcError("timeout")
                    else:
                        last_error = RawRpcError("network_error")
                    if attempt == 0:
                        # A closed keep-alive socket does not mean the
                        # Gateway moved; drop only the dead socket and retry
                        # the cached target before paying for rediscovery.
                        self._reset_transport(clear_target=False)
                        continue
                    if attempt == 1:
                        # Second transport failure: assume the Gateway moved
                        # (e.g. restarted on a new port) and rediscover once.
                        self._reset_transport(clear_target=True)
                        continue
                    self._reset_transport(clear_target=True)
                    raise last_error from None
            raise last_error

    __call__ = call

    def rpc(
        self,
        service_id: int,
        method_id: int,
        payload: bytes,
        deadline_ms: int = DEFAULT_RPC_DEADLINE_MS,
    ) -> bytes:
        return self.call(service_id, method_id, payload, deadline_ms)


def build_status_command(
    *,
    workspace: str | os.PathLike[str] | None = None,
    project: str = DEFAULT_PROJECT,
    python: str | None = None,
) -> list[str]:
    ws = Path(workspace).expanduser() if workspace is not None else Path(DEFAULT_WORKSPACE)
    return [
        python or sys.executable,
        str(ws / "mosaico.py"),
        "iris",
        "status",
        "--project",
        project,
        "--json",
    ]


__all__ = [
    "GatewayRawRpc",
    "RawRpcError",
    "GATEWAY_URL_ENV",
    "RPC_SERVICE_ID",
    "DEFAULT_RPC_DEADLINE_MS",
    "parse_raw_rpc_response",
    "build_status_command",
]
