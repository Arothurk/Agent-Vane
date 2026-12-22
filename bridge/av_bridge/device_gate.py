"""Cross-process quiet window for ESP-Iris screen screenshots.

ESP-Iris rejects snapshot SCREEN frames with ``ESP_ERR_INVALID_STATE``
(device error ``0x00000103``) whenever its single service executor is busy
with an RPC. A full 480x480 RGB565 screenshot issues ~118 screen READ
requests, so continuous Agent Deck polling (5 Hz) can collide with most
captures even though the device UI itself is unaffected.

WebUI and the QA harness hold this file lock while invoking the official
screenshot path; bridge RPC callers wait for the lock to clear before issuing
their next request. Stale locks older than ``STALE_SECONDS`` are ignored so a
crashed helper cannot block RPC traffic. Stdlib only.
"""

from __future__ import annotations

import contextlib
import os
import time
import uuid
from pathlib import Path
from typing import Iterator, Mapping

QUIET_LOCK_ENV = "TOKEN_DIAL_QUIET_LOCK"
STALE_SECONDS = 12.0
DEFAULT_SETTLE_SECONDS = 0.12
DEFAULT_WAIT_SECONDS = 3.0


def default_lock_path() -> Path:
    return Path(__file__).resolve().parents[1] / "out" / "device_quiet.lock"


def quiet_lock_path(environ: Mapping[str, str] | None = None) -> Path:
    source = os.environ if environ is None else environ
    raw = source.get(QUIET_LOCK_ENV)
    if isinstance(raw, str) and raw.strip():
        return Path(raw.strip()).expanduser()
    return default_lock_path()


def _is_fresh(path: Path, *, now: float | None = None, stale_s: float = STALE_SECONDS) -> bool:
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return False
    current = time.time() if now is None else float(now)
    # File timestamps can round a few milliseconds into the future on Windows.
    return (current - mtime) < float(stale_s)


def wait_quiet_window(
    path: str | os.PathLike[str] | None = None,
    *,
    timeout: float = DEFAULT_WAIT_SECONDS,
    poll: float = 0.02,
    environ: Mapping[str, str] | None = None,
    stale_s: float = STALE_SECONDS,
) -> bool:
    """Block while a fresh quiet lock exists; return False on timeout."""
    target = Path(path) if path is not None else quiet_lock_path(environ)
    limit = max(0.0, float(timeout))
    step = max(0.005, float(poll))
    deadline = time.monotonic() + limit
    while _is_fresh(target, stale_s=stale_s):
        remaining = deadline - time.monotonic()
        if remaining <= 0.0:
            return False
        time.sleep(min(step, remaining))
    return True


@contextlib.contextmanager
def quiet_window(
    path: str | os.PathLike[str] | None = None,
    *,
    settle: float = DEFAULT_SETTLE_SECONDS,
    stale_s: float = STALE_SECONDS,
    environ: Mapping[str, str] | None = None,
) -> Iterator[Path]:
    """Hold the quiet lock and let an already in-flight RPC finish."""
    target = Path(path) if path is not None else quiet_lock_path(environ)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    token = uuid.uuid4().hex
    wrote = False
    try:
        target.write_text(token, encoding="ascii")
        wrote = True
    except OSError:
        pass
    if settle > 0:
        time.sleep(float(settle))
    try:
        yield target
    finally:
        if wrote:
            try:
                if target.read_text(encoding="ascii").strip() == token:
                    target.unlink(missing_ok=True)
            except OSError:
                pass
