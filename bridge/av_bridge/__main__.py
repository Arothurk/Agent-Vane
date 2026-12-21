"""Entry point for ``python -m av_bridge``."""

from __future__ import annotations

from .daemon import main

if __name__ == "__main__":
    raise SystemExit(main())
