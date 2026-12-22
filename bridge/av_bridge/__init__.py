"""Agent Vane / Token Dial Host Bridge local package.

Public helpers:
  - :func:`create_server` builds the local read-only HTTP server.
  - :func:`serve` runs it until interrupted.
  - :func:`collect_live_snapshot` reads local Claude/Codex/OpenCode payloads
    into normalized v2 snapshots (live or explicitly demo-marked sample mode).
  - :func:`collect_opencode_local_estimate` reads ``opencode stats --json``
    for LEDGER-only local estimates (never official quota).
  - :func:`pack_snapshot` / :func:`unpack_packet` build and decode the 64-byte
    ``AVL1`` live host-to-device packet (``av_bridge.push_device``).
  - :func:`load_live_snapshot` loads/validates ``snapshot_<source>.json`` with
    explicit mock/sample fallback marking.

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


def __getattr__(name: str):
    """Lazily expose live/push helpers without preloading their submodules.

    Keeping the submodules unloaded on package import avoids runpy's
    "found in sys.modules" warning for ``python -m av_bridge.live`` /
    ``python -m av_bridge.push_device``.
    """
    if name in _LIVE_EXPORTS:
        from . import live

        return getattr(live, name)
    if name in _PUSH_EXPORTS:
        from . import push_device

        return getattr(push_device, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "create_server",
    "serve",
    "collect_live_snapshot",
    "collect_opencode_local_estimate",
    "LiveError",
    "LoadedSnapshot",
    "PACKET_SIZE",
    "pack_snapshot",
    "unpack_packet",
    "load_live_snapshot",
    "build_rpc_command",
    "send_rpc",
]
__version__ = "0.2.0"
