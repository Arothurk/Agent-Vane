"""Unit tests for the cross-process screenshot quiet window (stdlib only)."""

from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from av_bridge import device_gate


class DeviceGateTests(unittest.TestCase):
    def test_path_override_and_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            custom = Path(tmp) / "quiet.lock"
            self.assertEqual(
                device_gate.quiet_lock_path({"TOKEN_DIAL_QUIET_LOCK": str(custom)}),
                custom,
            )
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                device_gate.quiet_lock_path(),
                device_gate.default_lock_path(),
            )

    def test_quiet_window_blocks_waiter_until_released(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "quiet.lock"
            self.assertTrue(device_gate.wait_quiet_window(lock, timeout=0.1))
            entered = threading.Event()
            done = threading.Event()

            def waiter():
                entered.set()
                ok = device_gate.wait_quiet_window(lock, timeout=1.0, poll=0.01)
                done.set()
                return ok

            result: list[bool] = []
            with device_gate.quiet_window(lock, settle=0.0):
                self.assertTrue(lock.exists())
                thread = threading.Thread(target=lambda: result.append(waiter()))
                thread.start()
                time.sleep(0.08)
                self.assertFalse(done.is_set())
            thread.join(timeout=2.0)
            self.assertTrue(done.is_set())
            self.assertEqual(result, [True])
            self.assertFalse(lock.exists())

    def test_stale_lock_ignored_and_not_removed_by_waiter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "quiet.lock"
            lock.write_text("old", encoding="ascii")
            old = time.time() - device_gate.STALE_SECONDS - 5.0
            os.utime(lock, (old, old))
            started = time.monotonic()
            self.assertTrue(device_gate.wait_quiet_window(lock, timeout=1.0))
            self.assertLess(time.monotonic() - started, 0.2)
            self.assertTrue(lock.exists())
            lock.unlink()

    def test_timeout_returns_false_while_fresh_lock_held(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "quiet.lock"
            with device_gate.quiet_window(lock, settle=0.0):
                self.assertFalse(device_gate.wait_quiet_window(lock, timeout=0.05, poll=0.01))


if __name__ == "__main__":
    unittest.main()
