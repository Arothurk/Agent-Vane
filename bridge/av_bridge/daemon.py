"""Agent Vane / Token Dial local, read-only Host Bridge daemon.

Python 3.12 stdlib only.

The daemon serves normalized Token Dial v2 snapshots from ``bridge/out``.
Those files are produced by the S4 adapter CLI (``av_bridge.adapters``);
the daemon can best-effort refresh them on startup, but it never fabricates
official data, never copies ``mock/`` into the live output directory, and
never stores or logs credentials, prompts, or raw upstream payloads.

Endpoints (GET only):
  /health              service liveness + available source keys
  /snapshots           whitelisted summaries of available snapshots
  /snapshot/<source>   normalized v2 snapshot (claude|codex|opencode)
  /                    small human-readable status page
"""

from __future__ import annotations

import argparse
import html
import importlib
import inspect
import ipaddress
import json
import os
import socket
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

SERVICE_NAME = "agent-vane-bridge"
PROTOCOL_VERSION = "2.0"
SCHEMA_VERSION = 2

# Source keys are a strict whitelist. They are also the only user-controlled
# component that influences a filename; never interpolate arbitrary paths.
SOURCES: tuple[str, ...] = ("claude", "codex", "opencode")
SNAPSHOT_TTL_S = 1800
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
ADAPTER_TIMEOUT_S = 20.0

# .../token_dial/bridge/av_bridge/daemon.py -> .../token_dial/bridge/out
DEFAULT_OUT_DIR = Path(__file__).resolve().parent.parent / "out"
BRIDGE_ROOT = Path(__file__).resolve().parent.parent


def source_filename(source: str) -> str:
    """Return the fixed snapshot filename for a whitelisted source key."""
    if source not in SOURCES:
        raise ValueError("unknown source")
    return f"snapshot_{source}.json"


def resolve_out_dir(out_dir: str | os.PathLike[str] | None = None) -> Path:
    """Resolve the snapshot output directory (default: bridge/out)."""
    if out_dir is None:
        return DEFAULT_OUT_DIR
    return Path(out_dir).expanduser().resolve()


def _snapshot_file(out_dir: Path, source: str) -> Path:
    # source_filename() enforces the whitelist before any path is formed.
    return out_dir / source_filename(source)


def _any_missing(out_dir: Path) -> bool:
    return any(not _snapshot_file(out_dir, source).is_file() for source in SOURCES)


def _has_any_snapshot(out_dir: Path) -> bool:
    return any(_snapshot_file(out_dir, source).is_file() for source in SOURCES)


# ---------------------------------------------------------------------------
# Snapshot generation compatibility with S4 av_bridge.adapters
# ---------------------------------------------------------------------------


def _run_adapter_cli(
    out_dir: Path, timeout: float = ADAPTER_TIMEOUT_S
) -> bool:
    """Best-effort run of ``python -m av_bridge.adapters --source all --out ...``.

    Output is discarded so no upstream payload, path, or credential can leak
    into daemon logs. Never uses a shell and never raises.
    """
    adapters_file = BRIDGE_ROOT / "av_bridge" / "adapters.py"
    if not adapters_file.is_file():
        return False

    cmd = [
        sys.executable,
        "-m",
        "av_bridge.adapters",
        "--source",
        "all",
        "--out",
        str(out_dir),
    ]
    env = os.environ.copy()
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        str(BRIDGE_ROOT) + (os.pathsep + existing if existing else "")
    )
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(BRIDGE_ROOT),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    if proc.returncode != 0:
        return False
    return _has_any_snapshot(out_dir)


def _looks_like_snapshot(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and isinstance(value.get("schema_version"), int)
        and isinstance(value.get("windows"), list)
    )


def _infer_source(payload: Mapping[str, Any]) -> str | None:
    provider = str(payload.get("provider", "")).lower()
    if provider in ("claude_code", "claude"):
        return "claude"
    if provider == "codex":
        return "codex"
    if provider == "opencode":
        return "opencode"
    source_id = str(payload.get("source_id", "")).lower()
    for source in SOURCES:
        if source_id.startswith(source):
            return source
    return None


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> bool:
    tmp_path: Path | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = (
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        ).encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(
            prefix=".snapshot-", suffix=".tmp", dir=str(path.parent)
        )
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
        tmp_path = None
        return True
    except OSError:
        return False
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _call_collect_snapshot(
    collect: Callable[..., Any], source: str, out_dir: Path
) -> Any:
    """Call S4's ``collect_snapshot`` defensively if its signature allows it."""
    try:
        sig = inspect.signature(collect)
    except (TypeError, ValueError):
        return None
    params = sig.parameters
    kwargs: dict[str, Any] = {}

    source_param = next(
        (name for name in params if "source" in name.lower()), None
    )
    if source_param is not None:
        kwargs[source_param] = source
    out_param = next(
        (
            name
            for name in params
            if name.lower()
            in ("out_dir", "outdir", "out", "output_dir", "output")
        ),
        None,
    )
    if out_param is not None:
        kwargs[out_param] = str(out_dir)

    has_var_kw = any(
        p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()
    )
    if source_param is None and has_var_kw:
        kwargs["source"] = source

    # Do not call if a required positional/keyword argument is unsupported.
    for name, param in params.items():
        if param.kind in (
            inspect.Parameter.VAR_POSITIONAL,
            inspect.Parameter.VAR_KEYWORD,
            inspect.Parameter.POSITIONAL_ONLY,
        ):
            continue
        if param.default is inspect.Parameter.empty and name not in kwargs:
            return None

    try:
        return collect(**kwargs)
    except TypeError:
        # Signature mismatch or implementation did not accept our call.
        return None
    except Exception:
        return None


def _write_collect_result(
    result: Any, requested_source: str, out_dir: Path
) -> int:
    """Extract valid snapshot dicts from an adapter return value and write them."""
    found: dict[str, dict[str, Any]] = {}

    if isinstance(result, Mapping):
        maybe_snapshots = result.get("snapshots")
        candidate: Any = maybe_snapshots if isinstance(maybe_snapshots, Mapping) else result
        if _looks_like_snapshot(candidate):
            found[requested_source] = dict(candidate)
        else:
            for source in SOURCES:
                item = candidate.get(source)
                if _looks_like_snapshot(item):
                    found[source] = dict(item)
    elif isinstance(result, list):
        for item in result:
            if _looks_like_snapshot(item):
                inferred = _infer_source(item)
                if inferred is not None:
                    found[inferred] = dict(item)

    written = 0
    for source, payload in found.items():
        if _atomic_write_json(_snapshot_file(out_dir, source), payload):
            written += 1
    return written


def _collect_snapshot_direct(out_dir: Path) -> bool:
    """Fallback: try ``av_bridge.adapters.collect_snapshot`` directly."""
    adapters_file = BRIDGE_ROOT / "av_bridge" / "adapters.py"
    if not adapters_file.is_file():
        return False
    try:
        adapters = importlib.import_module("av_bridge.adapters")
        collect = getattr(adapters, "collect_snapshot", None)
    except Exception:
        return False
    if not callable(collect):
        return False

    written = 0
    for source in SOURCES:
        result = _call_collect_snapshot(collect, source, out_dir)
        if result is None:
            continue
        written += _write_collect_result(result, source, out_dir)
        # A function that already wrote files (or ignored return values) is
        # still considered successful if the expected file now exists.
    return written > 0 or _has_any_snapshot(out_dir)


def refresh_snapshots(
    out_dir: str | os.PathLike[str] | None = None,
    *,
    timeout: float = ADAPTER_TIMEOUT_S,
    runner: Callable[[Path, float], bool] | None = None,
) -> bool:
    """Best-effort snapshot regeneration. Never raises, never fabricates data.

    ``runner`` is an optional test hook with signature ``(out_dir, timeout)``.
    A failed refresh leaves any already-existing snapshot files untouched.
    """
    out_path = resolve_out_dir(out_dir)
    if runner is not None:
        try:
            return bool(runner(out_path, timeout))
        except Exception:
            return False

    try:
        if _run_adapter_cli(out_path, timeout=timeout):
            return True
    except Exception:
        pass
    try:
        return _collect_snapshot_direct(out_path)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Snapshot reading, summaries, freshness
# ---------------------------------------------------------------------------


def _parse_iso8601(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _freshness(
    payload: Mapping[str, Any], *, now: datetime | None = None
) -> tuple[str, int | None]:
    current = now or datetime.now(timezone.utc)
    observed = _parse_iso8601(payload.get("observed_at"))
    if observed is None:
        return "unknown", None
    age_s = max(0, int((current - observed).total_seconds()))
    freshness = "fresh" if age_s <= SNAPSHOT_TTL_S else "stale"
    return freshness, age_s


def _is_fixture(payload: Mapping[str, Any]) -> bool:
    return (
        payload.get("demo") is True
        or payload.get("source") == "demo"
        or payload.get("fixture") is True
    )


def read_snapshot(
    out_dir: Path, source: str
) -> tuple[tuple[bytes, dict[str, Any]] | None, str | None]:
    """Read and JSON-parse one whitelisted snapshot.

    Returns ``((raw_bytes, payload), None)`` on success or
    ``(None, error_code)`` on failure.
    """
    if source not in SOURCES:
        return None, "unknown_source"
    path = _snapshot_file(out_dir, source)
    try:
        raw = path.read_bytes()
    except OSError:
        return None, "snapshot_unavailable"
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, "snapshot_invalid"
    if not isinstance(payload, dict):
        return None, "snapshot_invalid"
    return (raw, payload), None


def summarize_snapshot(
    source: str,
    payload: Mapping[str, Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Whitelisted, token-free summary for /snapshots and /."""
    freshness, age_s = _freshness(payload, now=now)
    return {
        "source": source,
        "available": True,
        "snapshot_id": payload.get("snapshot_id"),
        "source_id": payload.get("source_id"),
        "provider": payload.get("provider"),
        "agent_label": payload.get("agent_label"),
        "state": payload.get("state"),
        "observed_at": payload.get("observed_at"),
        "expires_at": payload.get("expires_at"),
        "freshness": freshness,
        "age_s": age_s,
        "fixture": _is_fixture(payload),
    }


def build_listing(
    out_dir: str | os.PathLike[str] | None = None,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    out_path = resolve_out_dir(out_dir)
    snapshots: list[dict[str, Any]] = []
    for source in SOURCES:
        loaded, _error = read_snapshot(out_path, source)
        if loaded is None:
            continue
        _raw, payload = loaded
        snapshots.append(summarize_snapshot(source, payload, now=now))
    sources = [item["source"] for item in snapshots]
    return {
        "ok": True,
        "service": SERVICE_NAME,
        "sources": sources,
        "snapshots": snapshots,
    }


def health_payload(
    out_dir: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    listing = build_listing(out_dir)
    return {
        "ok": True,
        "service": SERVICE_NAME,
        "snapshots": listing["sources"],
    }


# ---------------------------------------------------------------------------
# HTTP handler & server
# ---------------------------------------------------------------------------


def _extract_source(raw_candidate: str) -> str | None:
    """Validate the raw path component before any lookup.

    Only exact whitelisted ASCII source keys are accepted. Percent-encoding,
    separators, backslashes, NULs and traversal sequences are rejected.
    """
    if not raw_candidate or len(raw_candidate) > 32:
        return None
    if any(
        ch in raw_candidate for ch in ("/", "\\", "\x00", "%", ".", "?")
    ):
        return None
    if raw_candidate not in SOURCES:
        return None
    return raw_candidate


def _status_page(out_dir: Path) -> str:
    listing = build_listing(out_dir)
    rows: list[str] = []
    for item in listing["snapshots"]:
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(item.get('source', '')))}</td>"
            f"<td>{html.escape(str(item.get('source_id') or '—'))}</td>"
            f"<td>{html.escape(str(item.get('state') or '—'))}</td>"
            f"<td>{html.escape(str(item.get('observed_at') or '—'))}</td>"
            f"<td>{html.escape(str(item.get('freshness') or 'unknown'))}</td>"
            "</tr>"
        )
    if not rows:
        rows.append('<tr><td colspan="5">no snapshots available</td></tr>')
    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8">'
        "<title>Agent Vane Host Bridge</title>"
        "<style>body{font-family:monospace;margin:2rem;line-height:1.5}"
        "table{border-collapse:collapse}td,th{border:1px solid #888;"
        "padding:.25rem .6rem;text-align:left}</style></head><body>"
        "<h1>Agent Vane · Token Dial Host Bridge</h1>"
        f"<p>Service: <code>{SERVICE_NAME}</code> — "
        "local read-only snapshot daemon. "
        "Quota here. Credentials stay home.</p>"
        "<p>Endpoints: <code>GET /health</code>, "
        "<code>GET /snapshots</code>, "
        "<code>GET /snapshot/&lt;claude|codex|opencode&gt;</code></p>"
        "<table><thead><tr><th>source</th><th>source_id</th>"
        "<th>state</th><th>observed_at</th><th>freshness</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
        "</body></html>\n"
    )


class BridgeRequestHandler(BaseHTTPRequestHandler):
    """Read-only GET handler with minimal logging."""

    server_version = "AgentVaneBridge/0.2"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Deliberately silent: never log request payloads or upstream data.
        return

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: Mapping[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Pragma", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_json(
        self,
        status: int,
        payload: Any,
        extra_headers: Mapping[str, str] | None = None,
    ) -> None:
        body = (
            json.dumps(payload, ensure_ascii=False) + "\n"
        ).encode("utf-8")
        self._send_bytes(
            status,
            body,
            "application/json; charset=utf-8",
            extra_headers,
        )

    def _drain_request_body(self) -> None:
        """Consume a bounded request body before replying to a rejected method.

        Closing a socket with unread request bytes makes Windows send TCP RST,
        so the client can see ConnectionAbortedError instead of the 405.
        """
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except (TypeError, ValueError):
            length = 0
        remaining = max(0, min(length, 1 << 20))
        try:
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 65536))
                if not chunk:
                    break
                remaining -= len(chunk)
        except OSError:
            pass

    def _method_not_allowed(self) -> None:
        self._drain_request_body()
        self._send_json(
            HTTPStatus.METHOD_NOT_ALLOWED,
            {"error": "method_not_allowed"},
            {"Allow": "GET"},
        )

    do_POST = _method_not_allowed
    do_PUT = _method_not_allowed
    do_PATCH = _method_not_allowed
    do_DELETE = _method_not_allowed
    do_OPTIONS = _method_not_allowed

    def do_GET(self) -> None:  # noqa: N802
        try:
            self._handle_get()
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            try:
                self._send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": "internal_error"},
                )
            except Exception:
                pass

    def _handle_get(self) -> None:
        out_dir = getattr(self.server, "out_dir", DEFAULT_OUT_DIR)
        try:
            parsed = urlsplit(self.path)
            path = parsed.path
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "bad_request"})
            return

        if path == "/health":
            listing = build_listing(out_dir)
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "service": SERVICE_NAME,
                    "snapshots": listing["sources"],
                },
            )
            return

        if path == "/snapshots":
            self._send_json(HTTPStatus.OK, build_listing(out_dir))
            return

        if path in ("/", ""):
            body = _status_page(out_dir).encode("utf-8")
            self._send_bytes(
                HTTPStatus.OK, body, "text/html; charset=utf-8"
            )
            return

        if path.startswith("/snapshot/"):
            raw_candidate = path[len("/snapshot/") :]
            source = _extract_source(raw_candidate)
            if source is None:
                self._send_json(
                    HTTPStatus.NOT_FOUND, {"error": "unknown_source"}
                )
                return
            loaded, error = read_snapshot(out_dir, source)
            if loaded is None:
                if error == "snapshot_invalid":
                    self._send_json(
                        HTTPStatus.SERVICE_UNAVAILABLE,
                        {"error": "snapshot_invalid", "source": source},
                    )
                else:
                    self._send_json(
                        HTTPStatus.SERVICE_UNAVAILABLE,
                        {"error": "snapshot_unavailable", "source": source},
                    )
                return
            raw, payload = loaded
            extra_headers: dict[str, str] = {}
            if _is_fixture(payload):
                extra_headers["X-Token-Dial-Fixture"] = "true"
            self._send_bytes(
                HTTPStatus.OK,
                raw,
                "application/json; charset=utf-8",
                extra_headers,
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})


class BridgeHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        request_handler: type[BaseHTTPRequestHandler] = BridgeRequestHandler,
        *,
        out_dir: Path | None = None,
    ) -> None:
        self.out_dir = resolve_out_dir(out_dir)
        self.refresh_ok: bool | None = None
        super().__init__(server_address, request_handler)


def _validate_host(host: str) -> str:
    if not isinstance(host, str) or not host.strip():
        raise ValueError("host must be a loopback address")
    candidate = host.strip()
    if candidate == "localhost":
        return candidate
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError as exc:
        raise ValueError("host must be a loopback address") from exc
    if not address.is_loopback:
        raise ValueError("host must be a loopback address")
    return str(address)


def create_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    out_dir: str | os.PathLike[str] | None = None,
    *,
    refresh: bool = False,
    runner: Callable[[Path, float], bool] | None = None,
) -> BridgeHTTPServer:
    """Create (but do not start) the local read-only HTTP server.

    ``port=0`` asks the OS for a free ephemeral port (useful in tests).
    ``refresh=True`` best-effort regenerates snapshots before serving;
    failures are recorded in ``server.refresh_ok`` and never fabricate data.
    """
    bind_host = _validate_host(host)
    if not isinstance(port, int) or isinstance(port, bool) or not (
        0 <= port <= 65535
    ):
        raise ValueError("port must be an integer between 0 and 65535")

    out_path = resolve_out_dir(out_dir)
    refresh_ok: bool | None = None
    if refresh:
        refresh_ok = refresh_snapshots(out_path, runner=runner)

    server_cls: type[BridgeHTTPServer] = BridgeHTTPServer
    if ":" in bind_host:
        class _IPv6BridgeHTTPServer(BridgeHTTPServer):
            address_family = socket.AF_INET6

        server_cls = _IPv6BridgeHTTPServer

    server = server_cls(
        (bind_host, port), BridgeRequestHandler, out_dir=out_path
    )
    server.refresh_ok = refresh_ok
    return server


def serve(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    out_dir: str | os.PathLike[str] | None = None,
    *,
    refresh: bool = False,
    runner: Callable[[Path, float], bool] | None = None,
) -> None:
    """Run the read-only HTTP daemon until interrupted."""
    server = create_server(
        host=host, port=port, out_dir=out_dir, refresh=refresh, runner=runner
    )
    bound_host, bound_port = server.server_address[0], server.server_address[1]
    display_host = f"[{bound_host}]" if ":" in str(bound_host) else bound_host
    print(
        f"{SERVICE_NAME} listening on http://{display_host}:{bound_port} "
        "(read-only; loopback only)",
        file=sys.stderr,
        flush=True,
    )
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="av_bridge",
        description=(
            "Agent Vane / Token Dial local read-only Host Bridge daemon"
        ),
    )
    parser.add_argument(
        "--serve",
        action="store_true",
        help="serve the HTTP API (default unless --once is used)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="print available snapshot summaries as JSON and exit",
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help=f"loopback bind host (default: {DEFAULT_HOST})",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"bind port (default: {DEFAULT_PORT}; 0 picks a free port)",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="snapshot directory (default: bridge/out next to the package)",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help=(
            "attempt snapshot regeneration through av_bridge.adapters "
            "before serving / --once"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.port < 0 or args.port > 65535:
        parser.error("--port must be between 0 and 65535")

    out_path = resolve_out_dir(args.out)
    should_refresh = bool(args.refresh or _any_missing(out_path))

    if args.once:
        if should_refresh:
            refresh_snapshots(out_path)
        listing = build_listing(out_path)
        print(json.dumps(listing, ensure_ascii=False, indent=2))
        return 0

    try:
        serve(
            host=args.host,
            port=args.port,
            out_dir=out_path,
            refresh=should_refresh,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(
            f"error: cannot bind server ({exc.__class__.__name__})",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
