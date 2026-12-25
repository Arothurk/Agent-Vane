#!/usr/bin/env python3
"""Token Dial v2.4 reboot-persistence QA (real device).

Purpose: prove that after the device has seen real LIVE data once, a device
reboot while the host push service is offline restores the last real AVL1
packet from device NVS and shows STALE (not DEMO) immediately. Then release
the held push service and verify LIVE recovers.

Requires the resident supervisor/WebUI at http://127.0.0.1:8791 (same
environment as qa_v20.py). Uses official `mosaico.py iris restart` for the
reboot. Does not prompt/interrupt any OpenCode session.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

SCRIPT_PATH = Path(__file__).resolve()
TOOLS_DIR = SCRIPT_PATH.parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import qa_v20 as q20  # noqa: E402

TOOL_NAME = "token_dial/tools/qa_v21.py"
VERSION = "2.4"
DEFAULT_OUT = q20.TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v2.4" / "final"
DEFAULT_WORKSPACE = Path(r"D:\Mosaico\agent_vane_ws")
DEFAULT_PROJECT = "projects/token_dial"
DEFAULT_DEVICE_ID = "4553502d49524953010030eda0f4609e"


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime())


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def stale_after_reboot_ok(colors: dict[str, int], hero_ink: int, topbar_mode: Any) -> bool:
    """STALE after reboot: caution dot only, no LIVE green/cyan, hero ink, not DEMO."""
    return (int(colors.get("caution", 0)) >= 20
            and int(colors.get("green", 0)) == 0
            and int(colors.get("cyan", 0)) == 0
            and int(hero_ink) >= 1200
            and topbar_mode != "demo")


def wait_device_online(base: str, timeout_s: float = 120.0, *,
                       boot_before: str | None = None,
                       fetch: Callable[[str, str, float], dict[str, Any]] | None = None,
                       sleep: Callable[[float], None] = time.sleep,
                       clock: Callable[[], float] = time.time,
                       poll_s: float = 2.0) -> dict[str, Any]:
    """Poll /api/device until online and (when given) a new boot_id appears."""
    fetch_fn = fetch or (lambda b, path, timeout: q20.http_json(b, path, timeout=timeout))
    deadline = clock() + timeout_s
    last: dict[str, Any] = {}
    while True:
        try:
            last = fetch_fn(base, "/api/device", 25.0)
            if last.get("online") is True:
                boot = last.get("boot_id")
                if boot_before is None or (boot is not None and str(boot) != str(boot_before)):
                    return last
        except Exception:
            pass
        if clock() >= deadline:
            break
        sleep(poll_s)
    raise RuntimeError(f"device did not come online with a new boot_id: {last}")


def run_restart(workspace: Path, project: str, device_id: str, *,
                run: Callable[..., Any] = subprocess.run) -> dict[str, Any]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    proc = run(
        [sys.executable, "-X", "utf8", "mosaico.py", "iris", "restart",
         "--project", project, "--device-id", device_id, "--json"],
        cwd=str(workspace), env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=180,
    )
    out = (getattr(proc, "stdout", "") or "").strip()
    data: Any = None
    if out:
        try:
            data = json.loads(out.splitlines()[-1])
        except Exception:
            data = None
    ok_json = not isinstance(data, dict) or bool(data.get("ok", True))
    return {
        "returncode": proc.returncode,
        "ok": bool(proc.returncode == 0 and ok_json),
        "stdout_tail": out[-500:],
        "stderr_tail": (getattr(proc, "stderr", "") or "")[-300:],
        "result": data,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Token Dial v2.1 reboot-persistence QA")
    ap.add_argument("--base", default=q20.DEFAULT_BASE)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--workspace", default=str(DEFAULT_WORKSPACE))
    ap.add_argument("--project", default=DEFAULT_PROJECT)
    ap.add_argument("--device-id", default=DEFAULT_DEVICE_ID)
    ap.add_argument("--bridge-out", default=str(q20.DEFAULT_BRIDGE_OUT))
    ap.add_argument("--self-test", action="store_true", help="run offline mock self-tests and exit")
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()
    ns = argparse.Namespace(
        base=args.base, out=args.out, workspace=args.workspace,
        project=args.project, device_id=args.device_id,
        bridge_out=args.bridge_out, skip_voice=True,
    )
    ctx = q20.QaContext(ns)
    started = now_iso()
    held = False
    try:
        health = q20.http_json(ctx.base, "/api/health")
        device_before = q20.http_json(ctx.base, "/api/device")
        webui_version = health.get("version")
        app_version = device_before.get("app_version")
        ctx.check("webui_health_2_4",
                  health.get("ok") is True and q20.version_matches(webui_version, "2.4"),
                  {"version": webui_version})
        ctx.check("device_app_2_4_online",
                  q20.version_matches(app_version, "2.4")
                  and device_before.get("online") is True
                  and int(device_before.get("crash_count") or 0) == 0,
                  {k: device_before.get(k) for k in ("app_version", "boot_id", "crash_count", "online")})

        # Reset to MAIN lens 0 so the pre/post-reboot ring probe is deterministic.
        reset_res, reset_frame, _reset_rgb = q20.ensure_main_lens0(ctx, "v21_start_state.png")
        last_reset = reset_res["log"][-1] if reset_res.get("log") else {}
        ctx.check("start_state_main_lens0", bool(reset_res.get("ok")),
                  {"attempts": reset_res.get("attempts"),
                   "verify": last_reset.get("verify"),
                   "topbar": (reset_frame or {}).get("topbar_mode")})

        snap = ctx.snapshot()
        left = ctx.left_values(snap)
        f_live, rgb_live = ctx.shot("v21_live_before_reboot.png")
        colors_live = q20._topbar_color_counts(rgb_live)
        expected_5h = left.get("5H")
        live_ring_ok = (expected_5h is not None
                        and q20.q10.q8.ring_matches(f_live, float(expected_5h)))
        ctx.check("live_before_reboot",
                  f_live.get("topbar_mode") == "live" and colors_live["green"] >= 20
                  and live_ring_ok,
                  {"topbar": f_live.get("topbar_mode"), "colors": colors_live,
                   "left": left, "observed_at": snap.get("observed_at"),
                   "ring": f_live.get("ring_sweep_pct"),
                   "lens_dots": f_live.get("lens_dots")})

        # First live packet after boot is persisted immediately; allow a
        # couple of 4 s ticks to make sure a recent packet is in NVS.
        time.sleep(8.0)

        boot_before = str(device_before.get("boot_id"))
        held = True
        ctx.hold_push_service("qa_v21 reboot persistence")
        print("push_service held; restarting device via official CLI", flush=True)
        restart = run_restart(ctx.workspace, ctx.project, ctx.device_id)
        ctx.check("official_restart_command_ok", bool(restart["ok"]), restart)

        device_after = wait_device_online(ctx.base, timeout_s=120.0, boot_before=boot_before)
        boot_after = str(device_after.get("boot_id"))
        ctx.check("device_rebooted_new_boot_id",
                  device_after.get("online") is True and boot_after != boot_before
                  and q20.version_matches(device_after.get("app_version"), "2.4")
                  and int(device_after.get("crash_count") or 0) == 0,
                  {"boot_before": boot_before, "boot_after": boot_after,
                   "app_version": device_after.get("app_version"),
                   "crash_count": device_after.get("crash_count")})

        time.sleep(2.5)
        f_boot, rgb_boot = ctx.shot("v21_stale_after_reboot.png")
        colors_boot = q20._topbar_color_counts(rgb_boot)
        hero_ink = q20._region_bright(rgb_boot, 120, 130, 360, 222)
        # After a reboot with no host packets, the restored NVS packet must
        # render STALE immediately (caution dot, no LIVE green/cyan, hero ink
        # present, not the demo ring layout).
        ctx.check("reboot_shows_stale_not_demo_from_nvs",
                  stale_after_reboot_ok(colors_boot, hero_ink, f_boot.get("topbar_mode")),
                  {"colors": colors_boot, "hero_ink": hero_ink,
                   "topbar_mode": f_boot.get("topbar_mode"),
                   "last_live_left": left.get("5H"),
                   "lens_dots": f_boot.get("lens_dots")})

        ctx.release_push_service()
        held = False
        time.sleep(4.5)
        rec_ok, rec_detail = q20.wait_live_recovery(
            ctx, "v21_live_after_reboot.png", require_lens_zero=False, timeout_s=30.0)
        snap2 = ctx.snapshot()
        left2 = ctx.left_values(snap2)
        ctx.check("live_recovers_after_reboot_stale", rec_ok, rec_detail)

        final_service = q20.http_json(ctx.base, "/api/service")
        failed = [name for name, item in ctx.checks.items() if not item.get("ok")]
        result = {
            "tool": TOOL_NAME, "version": VERSION,
            "started_at": started, "finished_at": now_iso(),
            "ok": len(failed) == 0,
            "checks_total": len(ctx.checks),
            "checks_passed": len(ctx.checks) - len(failed),
            "failed_checks": failed,
            "webui_version": webui_version,
            "app_version_before": app_version,
            "device_before": {k: device_before.get(k) for k in ("app_version", "boot_id", "crash_count", "online")},
            "device_after": {k: device_after.get(k) for k in ("app_version", "boot_id", "crash_count", "online")},
            "snapshot_before": {"left": left, "observed_at": snap.get("observed_at"), "sequence": snap.get("sequence")},
            "snapshot_after": {"left": left2, "observed_at": snap2.get("observed_at"), "sequence": snap2.get("sequence")},
            "checks": ctx.checks,
            "frames": {k: q20.q10.frame_brief_v10(v) for k, v in ctx._frames.items()},
            "notes": [
                "Start state is reset to MAIN lens 0 via official RPC ACTION 0x2001/4.",
                "Push service is held during the reboot so the device must restore STALE from its own NVS.",
                "After release, LIVE recovery matches the active lens (default_lens may change lens after boot).",
                "No OpenCode prompt/interrupt/STOP was sent.",
            ],
        }
        write_json(ctx.out / "qa_v21.json", result)
        lines = [
            f"# Token Dial v2.4 Reboot-Persistence QA — WebUI {webui_version} / app {app_version}",
            "",
            f"- Time: {started} → {result['finished_at']}",
            f"- Result: **{'PASS' if result['ok'] else 'FAIL'}** ({result['checks_passed']}/{result['checks_total']})",
            f"- WebUI: {webui_version} · device app {app_version}",
            f"- Boot: {boot_before} → {boot_after}",
            f"- Failed: {failed}",
            "",
            "## Checks",
            "",
        ]
        for name, item in ctx.checks.items():
            lines.append(f"- [{'x' if item['ok'] else ' '}] `{name}`")
        (ctx.out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"v2.4 reboot QA finished (WebUI {webui_version}, app {app_version}): "
              f"ok={result['ok']} checks={result['checks_passed']}/{result['checks_total']} failed={failed}",
              flush=True)
        return 0 if result["ok"] else 1
    finally:
        q20.cleanup_hold(ctx, held)
        try:
            ctx.rpc.close()
        except Exception:
            pass


def self_test() -> int:
    """Offline mock self-test (no device, network or real subprocess)."""
    failures: list[str] = []
    count = 0

    def ck(name: str, cond: bool, detail: Any = "") -> None:
        nonlocal count
        count += 1
        if not cond:
            failures.append(f"{name}: {detail}")
        print(f"[{'OK' if cond else 'FAIL'}] {name}" + (f" — {detail}" if (not cond and detail != "") else ""))

    # ---- Version gate -----------------------------------------------------
    ck("v2.4 gate accepts 2.4 and 2.4.x, rejects 2.3/None",
       q20.version_matches("2.4", "2.4") and q20.version_matches("2.4.0", "2.4")
       and q20.version_matches("2.4.1", "2.4")
       and not q20.version_matches("2.3.0", "2.4")
       and not q20.version_matches(None, "2.4"))

    # ---- STALE-after-reboot predicate ------------------------------------
    good = {"green": 0, "cyan": 0, "caution": 40}
    ck("stale predicate accepts caution-only hero frame",
       stale_after_reboot_ok(good, 1500, "stale"))
    ck("stale predicate rejects green/cyan/demo/no-hero",
       not stale_after_reboot_ok({"green": 1, "cyan": 0, "caution": 40}, 1500, "stale")
       and not stale_after_reboot_ok({"green": 0, "cyan": 1, "caution": 40}, 1500, "stale")
       and not stale_after_reboot_ok(good, 100, "stale")
       and not stale_after_reboot_ok(good, 1500, "demo")
       and not stale_after_reboot_ok({"green": 0, "cyan": 0, "caution": 5}, 1500, "stale"))

    # ---- wait_device_online ----------------------------------------------
    now = {"t": 0.0}

    def fake_clock() -> float:
        return now["t"]

    def fake_sleep(dt: float) -> None:
        now["t"] += dt

    seq: list[Any] = [
        {"online": False},
        RuntimeError("http_503"),
        {"online": True, "boot_id": "old", "app_version": "2.4.0"},
        {"online": True, "boot_id": "new", "app_version": "2.4.0"},
    ]
    seen: list[str] = []

    def fake_fetch(base: str, path: str, timeout: float) -> dict[str, Any]:
        del base, timeout
        seen.append(path)
        item = seq.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    dev = wait_device_online("http://x", timeout_s=20, boot_before="old",
                             fetch=fake_fetch, sleep=fake_sleep, clock=fake_clock)
    ck("wait_device_online retries errors and waits for a new boot_id",
       dev.get("boot_id") == "new" and len(seen) == 4 and seen[0] == "/api/device",
       (dev, seen))

    now["t"] = 0.0
    polls = {"n": 0}

    def stale_fetch(base: str, path: str, timeout: float) -> dict[str, Any]:
        del base, path, timeout
        polls["n"] += 1
        return {"online": True, "boot_id": "old"}

    timed_out = False
    try:
        wait_device_online("http://x", timeout_s=5, boot_before="old",
                           fetch=stale_fetch, sleep=fake_sleep, clock=fake_clock)
    except RuntimeError:
        timed_out = True
    ck("wait_device_online times out when boot_id never changes",
       timed_out and polls["n"] >= 3, (timed_out, polls["n"]))

    # ---- run_restart ------------------------------------------------------
    class FakeProc:
        def __init__(self, rc: int, stdout: str = "", stderr: str = "") -> None:
            self.returncode = rc
            self.stdout = stdout
            self.stderr = stderr

    captured: dict[str, Any] = {}

    def ok_run(args: list[str], **kwargs: Any) -> FakeProc:
        captured["args"] = list(args)
        captured["kwargs"] = kwargs
        return FakeProc(0, 'log\n{"ok": true, "boot_id": "new"}\n', "")

    r = run_restart(Path("."), "proj", "dev", run=ok_run)
    args = captured.get("args") or []
    ck("run_restart success parses last JSON line and passes restart --json",
       r["ok"] and r["result"] == {"ok": True, "boot_id": "new"}
       and args[:4] == [sys.executable, "-X", "utf8", "mosaico.py"]
       and "iris" in args and "restart" in args and "--json" in args
       and args[args.index("--project") + 1] == "proj"
       and args[args.index("--device-id") + 1] == "dev",
       (r, args))
    r_rc = run_restart(Path("."), "p", "d", run=lambda *a, **k: FakeProc(1, "", "boom"))
    ck("run_restart non-zero returncode fails",
       not r_rc["ok"] and r_rc["returncode"] == 1 and r_rc["stderr_tail"] == "boom", r_rc)
    r_false = run_restart(Path("."), "p", "d", run=lambda *a, **k: FakeProc(0, '{"ok": false}\n'))
    ck("run_restart JSON ok=false fails", not r_false["ok"] and r_false["result"] == {"ok": False}, r_false)
    r_nojson = run_restart(Path("."), "p", "d", run=lambda *a, **k: FakeProc(0, "plain text\n"))
    ck("run_restart tolerates non-JSON stdout",
       r_nojson["ok"] and r_nojson["result"] is None, r_nojson)

    # ---- Hold cleanup on exception ---------------------------------------
    import tempfile
    with tempfile.TemporaryDirectory(prefix="qa_v21_selftest_") as tmp:
        tmp_path = Path(tmp)
        hold = tmp_path / "supervisor.hold"
        hold.write_text("selftest\n", encoding="utf-8")

        class Ctx:
            def __init__(self, out: Path) -> None:
                self.bridge_out = out
                self.waited: list[bool] = []

            def wait_service(self, running: bool, timeout_s: float = 25.0) -> dict[str, Any]:
                del timeout_s
                self.waited.append(running)
                raise RuntimeError("simulated service wait failure")

        c = Ctx(tmp_path)
        q20.cleanup_hold(c, True)
        ck("cleanup removes supervisor.hold even if wait_service fails",
           not hold.exists() and c.waited == [True], (hold.exists(), c.waited))

    print(f"qa_v21 self-test: {'PASS' if not failures else 'FAIL'} ({count - len(failures)}/{count})")
    for item in failures:
        print("  FAILED: " + item)
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
