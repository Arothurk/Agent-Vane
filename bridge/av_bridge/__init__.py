"""Agent Vane / Token Dial Host Bridge local package.

Public helpers:
  - :func:`create_server` builds the local read-only HTTP server.
  - :func:`serve` runs it until interrupted.

The daemon uses only the Python 3.12 standard library and never stores or
prints Claude Code, Codex, or OpenCode credentials.
"""

from __future__ import annotations

from .daemon import create_server, serve

__all__ = ["create_server", "serve"]
__version__ = "0.2.0"
