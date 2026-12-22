"""Agent Vane / Token Dial Host Bridge local package.

Public helpers:
  - :func:`create_server` builds the local read-only HTTP server.
  - :func:`serve` runs it until interrupted.
  - :func:`collect_live_snapshot` reads local Claude/Codex/OpenCode payloads
    into normalized v2 snapshots (live or explicitly demo-marked sample mode).
  - :func:`collect_opencode_local_estimate` reads ``opencode stats --json``
    for LEDGER-only local estimates (never official quota).
  - :func:`collect_opencode_official` / :func:`collect_to_out_dir` fetch the
    real OpenCode Go usage endpoint with safe host-side credential handling
    and write ``snapshot_opencode.json``; :func:`collect_local_estimate` keeps
    ``opencode stats --json`` estimate-only (never official windows).
  - :func:`pack_snapshot` / :func:`unpack_packet` build and decode the 64-byte
    ``AVL1`` live host-to-device packet (``av_bridge.push_device``).
  - :func:`load_live_snapshot` loads/validates ``snapshot_<source>.json`` with
    explicit mock/sample fallback marking.
  - :class:`PushService` runs the resident v0.7 live heartbeat service
    (``av_bridge.push_service``): collect -> pack -> send with monotonic
    sequence state. Console/JSON logs never include credentials or raw
    responses.
  - :class:`ConsoleContext` / :func:`create_console_server` /
    :func:`serve_console` lazily expose the v0.9 local web console
    (``av_bridge.webui``) without preloading the module on package import.

The daemon uses only the Python 3.12 standard library and never stores or
prints Claude Code, Codex, or OpenCode credentials.
"""

from __future__ import annotations

from .daemon import create_server, serve

_LIVE_EXPORTS = frozenset(
    {
        "LiveError",
        "collect_live_snapshot",
        "collect_opencode_local_estimate",
    }
)
_OPENCODE_LIVE_EXPORTS = frozenset(
    {
        "OpenCodeLiveError",
        "collect_opencode_official",
        "collect_opencode_sample",
        "collect_local_estimate",
        "collect_to_out_dir",
    }
)
_PUSH_EXPORTS = frozenset(
    {
        "LoadedSnapshot",
        "PACKET_SIZE",
        "pack_snapshot",
        "unpack_packet",
        "load_live_snapshot",
        "build_rpc_command",
        "send_rpc",
    }
)
_SERVICE_EXPORTS = frozenset({"PushService"})
_WEBUI_EXPORTS = frozenset(
    {
        "ConsoleContext",
        "create_console_server",
        "serve_console",
    }
)


def __getattr__(name: str):
    """Lazily expose live/push/service helpers without preloading submodules.

    Keeping the submodules unloaded on package import avoids runpy's
    "found in sys.modules" warning for ``python -m av_bridge.live`` /
    ``python -m av_bridge.push_device`` / ``python -m av_bridge.push_service``.
    """
    if name in _LIVE_EXPORTS:
        from . import live

        return getattr(live, name)
    if name in _OPENCODE_LIVE_EXPORTS:
        from . import opencode_live

        return getattr(opencode_live, name)
    if name in _PUSH_EXPORTS:
        from . import push_device

        return getattr(push_device, name)
    if name in _SERVICE_EXPORTS:
        from . import push_service

        return getattr(push_service, name)
    if name in _WEBUI_EXPORTS:
        from . import webui

        return getattr(webui, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "create_server",
    "serve",
    "collect_live_snapshot",
    "collect_opencode_local_estimate",
    "LiveError",
    "OpenCodeLiveError",
    "collect_opencode_official",
    "collect_opencode_sample",
    "collect_local_estimate",
    "collect_to_out_dir",
    "LoadedSnapshot",
    "PACKET_SIZE",
    "pack_snapshot",
    "unpack_packet",
    "load_live_snapshot",
    "build_rpc_command",
    "send_rpc",
    "PushService",
    "ConsoleContext",
    "create_console_server",
    "serve_console",
]
__version__ = "0.2.0"
