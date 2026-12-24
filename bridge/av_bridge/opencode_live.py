"""Token Dial Host Bridge OpenCode official usage collector (v0.7 / OC1).

Fetches the real OpenCode Go usage limits over HTTP and normalizes them into a
schema-v2 snapshot (``provider="opencode"``, ``source="official"``,
``raw_source="opencode_go.usage"``):

  * Official endpoint (documented at https://opencode.ai/docs/console/go):
    ``GET https://opencode.ai/inference/go/v1/usage`` with
    ``Authorization: Bearer <Go/personal API key>``.
  * Response shape (D12): ``{"usage": {"rolling": {"status": "ok|rate-limited",
    "percent": used, "resetsAt": iso}, "weekly": ..., "monthly": ...}}``.
  * Local OpenAPI shape: ``{"go": {"rolling": {"percent": used,
    "limited": bool, "resetsAt": epoch_ms}, ...}}``.
  * Mapping (via ``av_bridge.adapters.adapt_opencode``):
    ``rolling`` -> five_hour/5H/primary/300,
    ``weekly`` -> seven_day/WK/weekly/10080,
    ``monthly`` -> extra_monthly/30D/extra/43200; ``percent`` is *used* %;
    ``status="rate-limited"`` / ``limited=true`` marks the window blocked while
    preserving its raw ``used_pct``. Snapshot ``state`` is derived by
    ``av_bridge.snapshot``.

Credential handling (host only; read-only; never printed or logged):
  * Default: ``~/.local/share/opencode/auth.json`` (provider ``opencode-go``,
    field ``key``; falls back to ``OPENCODE_API_KEY`` env var if the file is
    absent).
  * Explicit overrides (no default file is read when any override is given):
    ``--auth-file FILE`` (same auth.json format),
    ``--token-env NAME`` (env var holding a Bearer token),
    ``--cookie-env NAME`` / ``--cookie-file FILE`` (Cookie header value; for
    the local ``/api/experimental/usage/limits`` endpoint).
  * Credentials are only placed in request headers. Fixed error codes are
    raised/printed; upstream bodies, headers, tokens, cookies and paths never
    appear in snapshots, logs, exceptions or CLI output.

Failure policy: missing credentials, HTTP 401/403/420/429/other non-2xx,
timeouts, invalid JSON, missing fields, error envelopes, stats payloads and
prebuilt snapshots all raise/return a fixed error code and never write a
fabricated official snapshot. Existing snapshot files are left untouched on
failure. ``opencode stats --json`` is only available through
``collect_local_estimate()`` (delegates to
``live.collect_opencode_local_estimate``) and never yields official windows,
remaining %, a master window or a snapshot file.

CLI:
  python -m av_bridge.opencode_live --out DIR [--auth-file FILE]
      [--cookie-file FILE] [--cookie-env NAME] [--token-env NAME]
      [--base-url URL | --endpoint URL] [--timeout SECONDS] [--sample] [--json]

``--out`` defaults to ``bridge/out``. On success ``DIR/snapshot_opencode.json``
is written atomically with an incrementing ``sequence`` when an existing
snapshot is present. On failure the exit status is non-zero and stdout/stderr
contain only a fixed error code (or HTTP status code) / JSON error object.
``--sample`` reads the bundled ``mock/snapshot_opencode_normal.json`` fixture
and emits a demo-marked snapshot (``demo: true`` / ``source: "demo"`` /
``raw_source: "host_demo_fixture"``); it never contacts the network.

OC2 integration:
  ``collect_to_out_dir(out_dir, **kwargs) -> tuple[bool, dict | str]``
  returns ``(True, snapshot_dict)`` after writing ``snapshot_opencode.json`` or
  ``(False, fixed_error_code)`` without raising sensitive exceptions.
"""

from __future__ import annotations

import argparse
import base64
import http.client
import json
import math
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Mapping

try:  # package import (python -m av_bridge.opencode_live / tests)
    from . import adapters as adapters_mod
    from . import live as live_mod
    from . import snapshot as snapshot_mod
    from .adapters import AdapterError
    from .live import LiveError
except ImportError:  # pragma: no cover - direct script execution fallback
    import adapters as adapters_mod  # type: ignore[no-redef]
    import live as live_mod  # type: ignore[no-redef]
    import snapshot as snapshot_mod  # type: ignore[no-redef]
    from adapters import AdapterError  # type: ignore[no-redef]
    from live import LiveError  # type: ignore[no-redef]

DEFAULT_ENDPOINT = "https://opencode.ai/inference/go/v1/usage"
GO_USAGE_PATH = "/inference/go/v1/usage"
DEFAULT_TIMEOUT_S = 6.0
MAX_TIMEOUT_S = 120.0
MAX_RESPONSE_BYTES = 1_048_576
SNAPSHOT_FILENAME = "snapshot_opencode.json"

_DEFAULT_TOKEN_ENV = "OPENCODE_API_KEY"
_LOCAL_USAGE_ENV = "TOKEN_DIAL_LOCAL_USAGE"
_LOCAL_STATE_ENV = "TOKEN_DIAL_OPENCODE_STATE"
_LOCAL_USAGE_PATH = "/api/experimental/usage/limits"
_LOCAL_STATE_REL = Path(".local") / "state" / "opencode" / "service.json"
_LOCAL_BASIC_USER = "opencode"
_LOCAL_USAGE_TIMEOUT_S = 2.0
_MIN_FALLBACK_BUDGET_S = 0.05
_AUTH_PROVIDERS = ("opencode-go", "opencode")
_AUTH_TOKEN_FIELDS = ("key", "api_key", "token", "access_token", "access")
_REQUIRED_METERS = ("rolling", "weekly", "monthly")
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_CODE_RE = re.compile(r"^[a-z0-9_]{1,40}$")
_MAX_SEQUENCE = 2**53 - 1


class OpenCodeLiveError(ValueError):
    """Fixed-code collector error (never carries payload/credentials/paths)."""

    def __init__(self, code: str) -> None:
        self.code = code if isinstance(code, str) and _CODE_RE.match(code) else "collect_failed"
        super().__init__(self.code)


# ---------------------------------------------------------------------------
# Credential helpers (read-only; values never logged or echoed)
# ---------------------------------------------------------------------------


def _default_auth_file() -> Path:
    return Path.home() / ".local" / "share" / "opencode" / "auth.json"


def _validate_token(value: Any) -> str:
    if not isinstance(value, str):
        raise OpenCodeLiveError("invalid_credentials")
    token = value.strip()
    if not token:
        raise OpenCodeLiveError("missing_credentials")
    if len(token) > 4096 or any(ch in token for ch in ("\r", "\n", "\x00")):
        raise OpenCodeLiveError("invalid_credentials")
    return token


def _extract_auth_token(data: Any) -> str | None:
    if not isinstance(data, Mapping):
        return None
    for provider in _AUTH_PROVIDERS:
        entry = data.get(provider)
        if not isinstance(entry, Mapping):
            continue
        for field in _AUTH_TOKEN_FIELDS:
            value = entry.get(field)
            if isinstance(value, str) and value.strip():
                return _validate_token(value)
    return None


def _read_auth_file(path: Path) -> str:
    if not path.is_file():
        raise OpenCodeLiveError("missing_credentials")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise OpenCodeLiveError("invalid_auth_file") from None
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        raise OpenCodeLiveError("invalid_auth_file") from None
    token = _extract_auth_token(data)
    if token is None:
        raise OpenCodeLiveError("missing_credentials")
    return token


def _normalize_cookie(value: Any, *, code_root_file: bool = False) -> str:
    if not isinstance(value, str):
        raise OpenCodeLiveError("invalid_credentials")
    text = value.strip()
    if not text:
        raise OpenCodeLiveError("missing_credentials")
    if text.startswith("{"):
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            raise OpenCodeLiveError(
                "invalid_cookie_file" if code_root_file else "invalid_credentials"
            ) from None
        if not isinstance(data, Mapping):
            raise OpenCodeLiveError(
                "invalid_cookie_file" if code_root_file else "invalid_credentials"
            )
        found = data.get("cookie") if "cookie" in data else data.get("Cookie")
        if not isinstance(found, str):
            raise OpenCodeLiveError(
                "invalid_cookie_file" if code_root_file else "invalid_credentials"
            )
        text = found.strip()
        if not text:
            raise OpenCodeLiveError("missing_credentials")
    if text.lower().startswith("cookie:"):
        text = text[7:].strip()
    if not text:
        raise OpenCodeLiveError("missing_credentials")
    if "\r" in text or "\n" in text or "\x00" in text or len(text) > 8192:
        raise OpenCodeLiveError("invalid_credentials")
    return text


def _read_cookie_file(path: Path) -> str:
    if not path.is_file():
        raise OpenCodeLiveError("missing_credentials")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise OpenCodeLiveError("invalid_cookie_file") from None
    return _normalize_cookie(text, code_root_file=True)


def resolve_credentials(
    *,
    auth_file: str | os.PathLike[str] | None = None,
    cookie_file: str | os.PathLike[str] | None = None,
    cookie_env: str | None = None,
    token_env: str | None = None,
    environ: Mapping[str, str] | None = None,
) -> tuple[str | None, str | None]:
    """Resolve (bearer_token, cookie_header) without exposing any value.

    Explicit overrides (any of the four options) disable default auth-file /
    default env lookup so callers can safely target a mock endpoint. Returns a
    tuple of optional strings; raises ``OpenCodeLiveError`` with a fixed code.
    """
    env = os.environ if environ is None else environ
    explicit = any(
        value is not None for value in (auth_file, cookie_file, cookie_env, token_env)
    )
    token: str | None = None
    cookie: str | None = None

    if explicit:
        if token_env is not None:
            if not isinstance(token_env, str) or not token_env.strip():
                raise OpenCodeLiveError("invalid_credentials")
            value = env.get(token_env)
            if value is None or not str(value).strip():
                raise OpenCodeLiveError("missing_credentials")
            token = _validate_token(value)
        if cookie_env is not None:
            if not isinstance(cookie_env, str) or not cookie_env.strip():
                raise OpenCodeLiveError("invalid_credentials")
            value = env.get(cookie_env)
            if value is None or not str(value).strip():
                raise OpenCodeLiveError("missing_credentials")
            cookie = _normalize_cookie(value)
        if cookie_file is not None:
            cookie = _read_cookie_file(Path(cookie_file).expanduser())
        if auth_file is not None and token is None:
            token = _read_auth_file(Path(auth_file).expanduser())
    else:
        default_auth = _default_auth_file()
        if default_auth.is_file():
            token = _read_auth_file(default_auth)
        else:
            env_value = env.get(_DEFAULT_TOKEN_ENV)
            if env_value is not None and str(env_value).strip():
                token = _validate_token(env_value)

    if token is None and cookie is None:
        raise OpenCodeLiveError("missing_credentials")
    return token, cookie


# ---------------------------------------------------------------------------
# Endpoint / HTTP helpers
# ---------------------------------------------------------------------------


def _validate_endpoint_url(url: Any) -> str:
    if not isinstance(url, str):
        raise OpenCodeLiveError("invalid_endpoint")
    text = url.strip()
    if not text or any(ord(ch) < 0x20 or ch.isspace() for ch in text):
        raise OpenCodeLiveError("invalid_endpoint")
    try:
        parts = urllib.parse.urlsplit(text)
    except ValueError:
        raise OpenCodeLiveError("invalid_endpoint") from None
    if parts.scheme not in ("http", "https"):
        raise OpenCodeLiveError("invalid_endpoint")
    if not parts.netloc or not parts.hostname:
        raise OpenCodeLiveError("invalid_endpoint")
    if parts.username is not None or parts.password is not None:
        raise OpenCodeLiveError("invalid_endpoint")
    if parts.scheme == "http" and parts.hostname.lower() not in _LOOPBACK_HOSTS:
        raise OpenCodeLiveError("insecure_endpoint")
    clean = urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, parts.path or "/", parts.query, "")
    )
    return clean


def resolve_endpoint(base_url: str | None = None, endpoint: str | None = None) -> str:
    """Resolve the usage endpoint URL.

    ``endpoint`` is a full URL; ``base_url`` is a base origin (path
    ``/inference/go/v1/usage`` is appended) or a full path URL (used as-is,
    e.g. ``http://127.0.0.1:4096/api/experimental/usage/limits``). Plain HTTP
    is only allowed for loopback hosts to avoid leaking credentials on LAN/WAN.
    """
    if endpoint is not None and base_url is not None:
        raise OpenCodeLiveError("invalid_endpoint")
    if endpoint is not None:
        return _validate_endpoint_url(endpoint)
    if base_url is not None:
        validated = _validate_endpoint_url(base_url)
        parts = urllib.parse.urlsplit(validated)
        if parts.path in ("", "/"):
            return urllib.parse.urlunsplit(
                (parts.scheme, parts.netloc, GO_USAGE_PATH, parts.query, "")
            )
        return validated
    return DEFAULT_ENDPOINT


def _validate_timeout(timeout: Any) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise OpenCodeLiveError("invalid_timeout")
    value = float(timeout)
    if not math.isfinite(value) or value <= 0 or value > MAX_TIMEOUT_S:
        raise OpenCodeLiveError("invalid_timeout")
    return value


def _status_to_code(status: Any) -> str:
    if status == 401:
        return "unauthorized"
    if status == 403:
        return "forbidden"
    if status in (420, 429):
        return "rate_limited"
    if isinstance(status, int) and not isinstance(status, bool) and 100 <= status <= 599:
        return f"http_{status}"
    return "http_error"


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so Authorization/Cookie never follow to another URL."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


def _http_get_json(
    url: str,
    *,
    token: str | None,
    cookie: str | None,
    timeout: float,
    authorization: str | None = None,
    direct: bool = False,
) -> Mapping[str, Any]:
    headers = {
        "Accept": "application/json",
        "User-Agent": "token-dial-bridge/0.7 opencode_live",
    }
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    elif authorization is not None:
        headers["Authorization"] = authorization
    if cookie is not None:
        headers["Cookie"] = cookie
    request = urllib.request.Request(url, headers=headers, method="GET")
    if direct:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _NoRedirectHandler()
        )
    else:
        opener = urllib.request.build_opener(_NoRedirectHandler())
    try:
        with opener.open(request, timeout=timeout) as response:
            status = getattr(response, "status", None) or response.getcode()
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        status = getattr(exc, "code", None)
        try:
            exc.close()
        except Exception:  # pragma: no cover - best-effort close
            pass
        raise OpenCodeLiveError(_status_to_code(status)) from None
    except (socket.timeout, TimeoutError):
        raise OpenCodeLiveError("timeout") from None
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", None)
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise OpenCodeLiveError("timeout") from None
        text = str(reason).lower()
        if "timed out" in text or "timeout" in text:
            raise OpenCodeLiveError("timeout") from None
        raise OpenCodeLiveError("network_error") from None
    except http.client.HTTPException:
        raise OpenCodeLiveError("network_error") from None
    except OSError:
        raise OpenCodeLiveError("network_error") from None

    if not isinstance(status, int) or isinstance(status, bool) or not (200 <= status < 300):
        raise OpenCodeLiveError(_status_to_code(status))
    if len(raw) > MAX_RESPONSE_BYTES:
        raise OpenCodeLiveError("response_too_large")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise OpenCodeLiveError("invalid_json") from None
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        raise OpenCodeLiveError("invalid_json") from None
    if not isinstance(payload, Mapping):
        raise OpenCodeLiveError("invalid_payload")
    return payload


# ---------------------------------------------------------------------------
# Payload adaptation
# ---------------------------------------------------------------------------


def _adapt_official_payload(
    payload: Mapping[str, Any],
    *,
    observed_at: Any | None,
    sequence: int | None,
    snapshot_id: str | None,
    options: Mapping[str, Any],
) -> dict[str, Any]:
    if adapters_mod._is_v2_snapshot(payload):
        raise OpenCodeLiveError("prebuilt_snapshot")
    error_code = adapters_mod._detect_error_envelope(payload)
    if error_code is not None:
        raise OpenCodeLiveError(error_code)
    if adapters_mod._looks_like_opencode_stats(payload):
        raise OpenCodeLiveError("local_estimate_only")
    try:
        container = adapters_mod._opencode_container(payload)
    except AdapterError as exc:
        raise OpenCodeLiveError(exc.code) from None
    if not isinstance(container, Mapping) or not container:
        raise OpenCodeLiveError("no_official_data")
    for meter in _REQUIRED_METERS:
        if meter not in container or container.get(meter) is None:
            raise OpenCodeLiveError("missing_fields")

    options = dict(options)
    kwargs: dict[str, Any] = dict(options)
    # The Token Dial main ring is labelled "· 5H" and its WK row carries the
    # weekly window. Pin the hero window to the 5H primary so the main screen
    # remains truthful when the weekly percentage is more constrained than 5H
    # (unless a window is over/blocked, which build_snapshot always pre-empts).
    kwargs.setdefault("preferred_master_window_id", "five_hour")
    if observed_at is not None:
        kwargs["observed_at"] = observed_at
    if sequence is not None:
        kwargs["sequence"] = sequence
    if snapshot_id is not None:
        kwargs["snapshot_id"] = snapshot_id
    try:
        snapshot = adapters_mod.adapt_opencode(payload, **kwargs)
    except AdapterError as exc:
        raise OpenCodeLiveError(exc.code) from None
    except TypeError:
        raise OpenCodeLiveError("invalid_options") from None
    if snapshot is None:
        raise OpenCodeLiveError("no_official_data")
    return snapshot


# ---------------------------------------------------------------------------
# Public collector API
# ---------------------------------------------------------------------------


def _local_usage_target(
    environ: Mapping[str, str] | None = None,
) -> tuple[str, str] | None:
    """Return (usage URL, Basic auth header) for the local OpenCode server.

    Enabled only when ``TOKEN_DIAL_LOCAL_USAGE`` is truthy. Reads the local
    service descriptor (same file as ``OpenCodeSessions``) and only accepts a
    plain-HTTP loopback service URL; credentials are never returned/logged.
    """
    env = os.environ if environ is None else environ
    flag = str(env.get(_LOCAL_USAGE_ENV, "")).strip().lower()
    if flag not in ("1", "true", "yes", "on"):
        return None
    raw_state = env.get(_LOCAL_STATE_ENV)
    try:
        path = Path(raw_state).expanduser() if raw_state else (Path.home() / _LOCAL_STATE_REL)
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(data, Mapping):
        return None
    url = data.get("url")
    password = data.get("password")
    if not isinstance(url, str) or not isinstance(password, str) or not password:
        return None
    if any(ch in password for ch in ("\r", "\n", "\x00")):
        return None
    try:
        parts = urllib.parse.urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme != "http" or not parts.hostname or parts.username or parts.password:
        return None
    if parts.hostname not in _LOOPBACK_HOSTS:
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    if port is None or not (1 <= port <= 65535):
        return None
    endpoint = urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, _LOCAL_USAGE_PATH, "", "")
    )
    token = base64.b64encode(f"{_LOCAL_BASIC_USER}:{password}".encode("utf-8")).decode("ascii")
    return endpoint, "Basic " + token


def collect_opencode_official(
    *,
    auth_file: str | os.PathLike[str] | None = None,
    cookie_file: str | os.PathLike[str] | None = None,
    cookie_env: str | None = None,
    token_env: str | None = None,
    base_url: str | None = None,
    endpoint: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_S,
    observed_at: Any | None = None,
    sequence: int | None = None,
    snapshot_id: str | None = None,
    environ: Mapping[str, str] | None = None,
    **options: Any,
) -> dict[str, Any]:
    """Fetch real OpenCode Go official usage and return a schema-v2 snapshot.

    Reads credentials safely (see module docstring), performs one GET with a
    bounded timeout (redirects refused; HTTP only allowed on loopback), and
    normalizes either the D12 ``usage.{rolling,weekly,monthly}`` shape or the
    local OpenAPI ``go.{rolling,weekly,monthly}`` shape. All three meters are
    required; missing fields/empty data raise ``OpenCodeLiveError``. Never
    returns a fabricated 0% window and never echoes credentials/bodies.
    """
    timeout_value = _validate_timeout(timeout)
    resolved_url = resolve_endpoint(base_url=base_url, endpoint=endpoint)
    token, cookie = resolve_credentials(
        auth_file=auth_file,
        cookie_file=cookie_file,
        cookie_env=cookie_env,
        token_env=token_env,
        environ=environ,
    )
    obs = (
        observed_at
        if observed_at is not None
        else snapshot_mod.utc_now().replace(microsecond=0)
    )
    payload = _http_get_json(
        resolved_url,
        token=token,
        cookie=cookie,
        timeout=timeout_value,
    )
    return _adapt_official_payload(
        payload,
        observed_at=obs,
        sequence=sequence,
        snapshot_id=snapshot_id,
        options=options,
    )


def collect_local_estimate(
    *,
    input_dir: str | os.PathLike[str] | None = None,
    input_path: str | os.PathLike[str] | None = None,
    stats_path: str | os.PathLike[str] | None = None,
    stdin_text: str | None = None,
    observed_at: Any | None = None,
) -> dict[str, Any]:
    """Return the LEDGER-only estimate from ``opencode stats --json``.

    Thin wrapper around ``live.collect_opencode_local_estimate``. Result is
    ``source="local_estimate"`` / ``raw_source="opencode_stats.local_estimate"``
    with no windows, no remaining %, no master window; it is never written into
    an official snapshot and never enters L1/ETA/alerts/master selection.
    """
    if stats_path is not None and input_path is not None:
        raise OpenCodeLiveError("invalid_input")
    resolved_path = stats_path if stats_path is not None else input_path
    try:
        estimate = live_mod.collect_opencode_local_estimate(
            input_dir=input_dir if resolved_path is None else None,
            input_path=resolved_path,
            stdin_text=stdin_text,
            observed_at=observed_at,
        )
    except (LiveError, AdapterError) as exc:
        raise OpenCodeLiveError(getattr(exc, "code", "estimate_failed")) from None
    except (TypeError, ValueError):
        raise OpenCodeLiveError("invalid_input") from None
    if (
        not isinstance(estimate, Mapping)
        or estimate.get("source") != "local_estimate"
        or "windows" in estimate
        or "master_window_id" in estimate
    ):
        raise OpenCodeLiveError("estimate_failed")
    return dict(estimate)


def collect_opencode_sample(
    *,
    observed_at: Any | None = None,
    sequence: int | None = None,
    snapshot_id: str | None = None,
) -> dict[str, Any]:
    """Return the explicit demo-marked OpenCode sample fixture (no network)."""
    try:
        snapshot = live_mod.collect_live_snapshot(
            "opencode",
            mode=live_mod.MODE_SAMPLE,
            observed_at=observed_at,
            sequence=sequence,
            snapshot_id=snapshot_id,
        )
    except (LiveError, AdapterError) as exc:
        raise OpenCodeLiveError(getattr(exc, "code", "sample_missing")) from None
    except (TypeError, ValueError):
        raise OpenCodeLiveError("invalid_options") from None
    if snapshot is None:
        raise OpenCodeLiveError("sample_missing")
    return snapshot


def collect_to_out_dir(
    out_dir: str | os.PathLike[str] | None = None,
    **kwargs: Any,
) -> tuple[bool, dict[str, Any] | str]:
    """Collect and write ``<out_dir>/snapshot_opencode.json`` (OC2 entrypoint).

    Returns ``(True, snapshot_dict)`` on success or ``(False, error_code)``
    with a fixed code string on failure. Never raises credential/network or
    other sensitive exceptions and never prints credentials. ``sample=True``
    emits the explicit demo-marked fixture; real mode never falls back to it.
    If an existing snapshot is present, its sequence is incremented unless an
    explicit ``sequence`` was supplied. On failure the existing file is kept.
    """
    try:
        resolved_out = (
            Path(out_dir) if out_dir is not None else adapters_mod.DEFAULT_OUT_DIR
        )
        options = dict(kwargs)
        sample = bool(options.pop("sample", False))
        sequence = options.pop("sequence", None)
        if sequence is None:
            existing = live_mod._existing_sequence(resolved_out / SNAPSHOT_FILENAME)
            if existing is not None:
                if existing >= _MAX_SEQUENCE:
                    raise OpenCodeLiveError("sequence_overflow")
                sequence = existing + 1
        if sequence is not None:
            options["sequence"] = sequence

        if sample:
            snapshot = collect_opencode_sample(
                observed_at=options.get("observed_at"),
                sequence=options.get("sequence"),
                snapshot_id=options.get("snapshot_id"),
            )
        else:
            snapshot = None
            explicit_transport = any(
                options.get(key) is not None
                for key in ("auth_file", "cookie_file", "cookie_env", "token_env",
                            "base_url", "endpoint")
            )
            if not explicit_transport:
                target = _local_usage_target(options.get("environ"))
                if target is not None:
                    budget = _validate_timeout(
                        options.get("timeout", DEFAULT_TIMEOUT_S)
                    )
                    local_timeout = min(_LOCAL_USAGE_TIMEOUT_S, budget)
                    started = time.monotonic()
                    local_error = "collect_failed"
                    try:
                        payload = _http_get_json(
                            target[0],
                            token=None,
                            cookie=None,
                            timeout=local_timeout,
                            authorization=target[1],
                            direct=True,
                        )
                        local_options = {
                            k: v for k, v in options.items()
                            if k not in ("observed_at", "sequence", "snapshot_id",
                                         "timeout", "environ")
                        }
                        snapshot = _adapt_official_payload(
                            payload,
                            observed_at=options.get("observed_at"),
                            sequence=options.get("sequence"),
                            snapshot_id=options.get("snapshot_id"),
                            options=local_options,
                        )
                    except OpenCodeLiveError as exc:
                        local_error = exc.code
                        snapshot = None
                    except Exception:
                        local_error = "collect_failed"
                        snapshot = None
                    if snapshot is None:
                        remaining = budget - (time.monotonic() - started)
                        if remaining < _MIN_FALLBACK_BUDGET_S:
                            raise OpenCodeLiveError(local_error)
                        # Keep local probe + remote fallback inside the
                        # caller's single-attempt timeout budget.
                        options["timeout"] = min(budget, remaining)
            if snapshot is None:
                snapshot = collect_opencode_official(**options)

        try:
            live_mod._write_snapshot(resolved_out, "opencode", snapshot)
        except OSError:
            raise OpenCodeLiveError("write_failed") from None
        return True, snapshot
    except OpenCodeLiveError as exc:
        return False, exc.code
    except (AdapterError, LiveError) as exc:
        code = getattr(exc, "code", None)
        return False, code if isinstance(code, str) and _CODE_RE.match(code) else "collect_failed"
    except TypeError:
        return False, "invalid_options"
    except Exception:
        # Never surface exception text (may contain upstream/path details).
        return False, "collect_failed"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="av_bridge.opencode_live",
        description=(
            "Token Dial v0.7 OpenCode official usage collector. Reads host "
            "OpenCode credentials safely, GETs the OpenCode Go usage endpoint, "
            "and writes a schema-v2 snapshot. Never prints credentials or raw "
            "upstream bodies. Failure writes no snapshot and exits non-zero."
        ),
    )
    parser.add_argument(
        "--out",
        default=None,
        help=(
            "output directory for snapshot_opencode.json "
            "(default: bridge/out next to the av_bridge package)"
        ),
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="write the bundled demo-marked sample fixture (no network)",
    )
    parser.add_argument(
        "--auth-file",
        default=None,
        metavar="FILE",
        help=(
            "OpenCode auth.json path (default: "
            "~/.local/share/opencode/auth.json, provider opencode-go)"
        ),
    )
    parser.add_argument(
        "--cookie-file",
        default=None,
        metavar="FILE",
        help="file containing a Cookie header value (or {\"cookie\": \"...\"})",
    )
    parser.add_argument(
        "--cookie-env",
        default=None,
        metavar="NAME",
        help="environment variable holding a Cookie header value",
    )
    parser.add_argument(
        "--token-env",
        default=None,
        metavar="NAME",
        help="environment variable holding a Bearer API key",
    )
    endpoint_group = parser.add_mutually_exclusive_group()
    endpoint_group.add_argument(
        "--base-url",
        default=None,
        metavar="URL",
        help=(
            "base URL or full endpoint URL (e.g. http://127.0.0.1:PORT for "
            "tests; /inference/go/v1/usage is appended to a bare origin)"
        ),
    )
    endpoint_group.add_argument(
        "--endpoint",
        default=None,
        metavar="URL",
        help="full usage endpoint URL (overrides the default official URL)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_S,
        metavar="SECONDS",
        help=f"HTTP timeout in seconds (default: {DEFAULT_TIMEOUT_S:g})",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print a single fixed-field JSON result line",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    ok, result = collect_to_out_dir(
        args.out,
        sample=args.sample,
        auth_file=args.auth_file,
        cookie_file=args.cookie_file,
        cookie_env=args.cookie_env,
        token_env=args.token_env,
        base_url=args.base_url,
        endpoint=args.endpoint,
        timeout=args.timeout,
    )

    if ok:
        snapshot = result if isinstance(result, Mapping) else {}
        is_demo = (
            snapshot.get("demo") is True or snapshot.get("source") == "demo"
        )
        if args.json:
            print(
                json.dumps(
                    {
                        "ok": True,
                        "file": SNAPSHOT_FILENAME,
                        "provider": snapshot.get("provider"),
                        "state": snapshot.get("state"),
                        "sequence": snapshot.get("sequence"),
                        "sample": is_demo,
                    },
                    ensure_ascii=False,
                )
            )
        else:
            suffix = ", fixture=demo" if is_demo else ""
            print(
                f"wrote {SNAPSHOT_FILENAME} "
                f"({snapshot.get('provider')}, state={snapshot.get('state')}{suffix})"
            )
        return 0

    code = result if isinstance(result, str) and _CODE_RE.match(result) else "collect_failed"
    if args.json:
        print(json.dumps({"ok": False, "error": code}, ensure_ascii=False))
    print(f"error: opencode: {code}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
