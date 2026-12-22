"""Agent Vane / Token Dial Host Bridge local package.

Public helpers:
  - :func:`create_server` builds the local read-only HTTP server.
  - :func:`serve` runs it until interrupted.
  - :func:`collect_live_snapshot` reads local Claude/Codex/OpenCode payloads
    into normalized v2 snapshots (live or explicitly demo-marked sample mode).
  - :func:`collect_opencode_local_estimate` reads ``opencode stats --json``
    for LEDGER-only local estimates (never official quota).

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


def __getattr__(name: str):
    """Lazily expose live helpers without preloading ``av_bridge.live``.

    Keeping the submodule unloaded on package import avoids runpy's
    "found in sys.modules" warning for ``python -m av_bridge.live``.
    """
    if name in _LIVE_EXPORTS:
        from . import live

        return getattr(live, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "create_server",
    "serve",
    "collect_live_snapshot",
    "collect_opencode_local_estimate",
    "LiveError",
]
__version__ = "0.2.0"
