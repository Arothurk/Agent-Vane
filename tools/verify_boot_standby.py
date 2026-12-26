#!/usr/bin/env python3
"""Token Dial v2.6 host verification: ZERO SWEEP boot + NIGHT DIAL standby.

Runs deterministic headless Host frames through the official workspace CLI
(`python mosaico.py game sim ...`) and asserts boot timing, skip/swallow,
handoff, reset skip, manual standby previews, SLEEP black frame, IMU
face-down sleep/wake and automatic idle entry. Pure model rules (clock,
brightness, auto-transition, shift) are covered by verify_firmware.py's
model_test; real panel brightness/NVS/device timing live in device tests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image

DEFAULT_WORKSPACE = Path(r"D:\Mosaico\agent_vane_ws")
DEFAULT_PROJECT = DEFAULT_WORKSPACE / "projects" / "token_dial"
DEFAULT_OUT = Path(r"D:\Mosaico\token_dial\evidence\firmware\v2.6\host")
HOST_CC_BIN = DEFAULT_WORKSPACE / ".tools" / "host-cc" / "bin"
NO_RESET_EVENT = {"frame": 0, "type": "action", "code": "left", "pressed": False}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class HostRunner:
    def __init__(self, workspace: Path, project: Path, out: Path) -> None:
        self.workspace = workspace
        self.project = project
        self.out = out
        self.out.mkdir(parents=True, exist_ok=True)
        self.env = os.environ.copy()
        if HOST_CC_BIN.is_dir():
            cc = HOST_CC_BIN / "cc.cmd"
            self.env["PATH"] = str(HOST_CC_BIN) + os.pathsep + self.env.get("PATH", "")
            if cc.is_file() and not self.env.get("CC"):
                self.env["CC"] = str(cc)
        self.env["PYTHONIOENCODING"] = "utf-8"
        try:
            self.rel_project = project.resolve().relative_to(workspace.resolve()).as_posix()
        except ValueError:
            self.rel_project = str(project)
        self.runs = 0

    def run(self, name: str, frames: int, events: list[dict[str, Any]] | None) -> dict[str, Any]:
        state_path = self.out / f"{name}_state.json"
        if state_path.exists():
            state_path.unlink()
        cmd = [sys.executable, "-X", "utf8", "mosaico.py", "game", "sim",
               "--project", self.rel_project, "--headless", "--frames", str(frames),
               "--state-output", str(state_path)]
        if events is not None:
            scenario = self.out / f"{name}_scenario.json"
            scenario.write_text(json.dumps({"events": events}, indent=2) + "\n", encoding="utf-8")
            cmd.extend(["--scenario", str(scenario)])
        started = time.monotonic()
        proc = subprocess.run(cmd, cwd=str(self.workspace), env=self.env,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=240)
        elapsed = round(time.monotonic() - started, 2)
        self.runs += 1
        log_path = self.out / f"{name}.log"
        log_path.write_text(
            f"command: {cmd}\nexit_code: {proc.returncode}\nelapsed: {elapsed}\n"
            f"--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}\n",
            encoding="utf-8")
        if proc.returncode != 0:
            raise RuntimeError(f"{name}: host sim exit {proc.returncode}: "
                               f"{(proc.stderr or proc.stdout)[-800:]}")
        if not state_path.is_file():
            raise RuntimeError(f"{name}: missing state output")
        state = json.loads(state_path.read_text(encoding="utf-8"))
        src = self.project / "build-host" / "frame.png"
        if not src.is_file():
            raise RuntimeError(f"{name}: missing build-host/frame.png")
        frame_path = self.out / f"{name}.png"
        shutil.copy2(src, frame_path)
        img = Image.open(frame_path).convert("RGB")
        if img.size != (480, 480):
            raise RuntimeError(f"{name}: unexpected surface {img.size}")
        state["_frame_path"] = str(frame_path)
        state["_frame_sha256"] = sha256_file(frame_path)
        state["_rgb"] = img.tobytes()
        state["_elapsed"] = elapsed
        return state


def nonblack(rgb: bytes, x0: int = 0, y0: int = 0, x1: int = 480, y1: int = 480) -> int:
    count = 0
    for y in range(y0, y1):
        row = y * 480 * 3
        for x in range(x0, x1):
            i = row + x * 3
            if rgb[i] or rgb[i + 1] or rgb[i + 2]:
                count += 1
    return count


def accent_count(rgb: bytes) -> int:
    """SIGNAL accent-ish saturated pixels (probe cap/trail/highlights)."""
    count = 0
    for i in range(0, len(rgb), 3):
        r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
        if g > 170 and r > 120 and b < 110 and g > b + 80:
            count += 1
    return count


def cyan_count(rgb: bytes) -> int:
    count = 0
    for i in range(0, len(rgb), 3):
        r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
        if g > 150 and b > 150 and r < 150 and b > r + 60:
            count += 1
    return count


def swipe_down(frame: int) -> list[dict[str, Any]]:
    return [
        {"frame": frame, "type": "pointer", "track": 0, "x": 240, "y": 170, "pressed": True},
        {"frame": frame + 1, "type": "pointer", "track": 0, "x": 240, "y": 250, "pressed": True},
        {"frame": frame + 2, "type": "pointer", "track": 0, "x": 240, "y": 330, "pressed": True},
        {"frame": frame + 3, "type": "pointer", "track": 0, "x": 240, "y": 340, "pressed": False},
    ]


def tap(frame: int, x: int, y: int) -> list[dict[str, Any]]:
    return [
        {"frame": frame, "type": "pointer", "track": 0, "x": x, "y": y, "pressed": True},
        {"frame": frame + 1, "type": "pointer", "track": 0, "x": x, "y": y, "pressed": False},
    ]


def swipe_right(frame: int, y: int = 271) -> list[dict[str, Any]]:
    return [
        {"frame": frame, "type": "pointer", "track": 0, "x": 180, "y": y, "pressed": True},
        {"frame": frame + 1, "type": "pointer", "track": 0, "x": 260, "y": y, "pressed": True},
        {"frame": frame + 2, "type": "pointer", "track": 0, "x": 340, "y": y, "pressed": True},
        {"frame": frame + 3, "type": "pointer", "track": 0, "x": 360, "y": y, "pressed": False},
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Token Dial v2.6 host boot/standby verification")
    ap.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE)
    ap.add_argument("--project", type=Path, default=DEFAULT_PROJECT)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    runner = HostRunner(args.workspace, args.project, args.out)
    checks: list[dict[str, Any]] = []

    def check(cid: str, ok: bool, detail: Any) -> None:
        checks.append({"id": cid, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {cid}: {detail}")

    try:
        # 1) Boot timeline p=0..29, handoff at 30, settled MAIN at 34.
        boot: dict[int, dict[str, Any]] = {}
        for p in (0, 4, 8, 12, 16, 20, 24, 26, 29, 30, 34):
            boot[p] = runner.run(f"boot_p{p:02d}", p, [NO_RESET_EVENT])
        state = {p: boot[p] for p in boot}
        check("boot_active_before_handoff",
              all(state[p].get("boot") is True and int(state[p].get("power", -1)) == 0
                  for p in (0, 4, 8, 12, 16, 20, 24, 26, 29)),
              {p: (state[p].get("boot"), state[p].get("power")) for p in (0, 12, 29)})
        check("boot_handoff_tick_30",
              state[30].get("boot") is False and state[34].get("boot") is False
              and int(state[30].get("tick", -1)) == 30,
              {"tick30": state[30].get("tick"), "boot30": state[30].get("boot"),
               "boot34": state[34].get("boot")})
        rgb0 = boot[0]["_rgb"]
        check("boot_p0_base_frame_only_topbar",
              nonblack(rgb0) > 200 and nonblack(rgb0, 0, 70, 480, 480) == 0
              and nonblack(rgb0, 300, 0, 480, 70) == 0,
              {"nonblack": nonblack(rgb0), "below70": nonblack(rgb0, 0, 70, 480, 480)})
        check("boot_safe_area_and_no_status_corner",
              all(nonblack(boot[p]["_rgb"], 0, 0, 480, 20) == 0 and
                  nonblack(boot[p]["_rgb"], 0, 460, 480, 480) == 0 and
                  nonblack(boot[p]["_rgb"], 0, 0, 24, 480) == 0 and
                  nonblack(boot[p]["_rgb"], 456, 0, 480, 480) == 0 and
                  nonblack(boot[p]["_rgb"], 300, 0, 480, 70) == 0
                  for p in (0, 4, 8, 12, 16, 20, 24, 26, 29)),
              "boot frames keep [24,456]x[20,460] and top-right status corner empty")
        ink = {p: nonblack(boot[p]["_rgb"]) for p in boot}
        center = {p: nonblack(boot[p]["_rgb"], 150, 180, 330, 262)
                  for p in (0, 4, 8, 12, 20, 29)}
        acc = {p: accent_count(boot[p]["_rgb"]) for p in (0, 4, 8, 12, 16, 24, 29)}
        check("boot_track_trace_and_ticks",
              ink[4] > ink[0] and ink[8] > ink[4] and
              nonblack(boot[8]["_rgb"], 225, 76, 255, 100) > 30,
              {"ink": {p: ink[p] for p in (0, 4, 8, 12, 29)}})
        check("boot_nameplate_enters_and_fades",
              center[4] == 0 and center[12] > 1500 and
              center[29] < center[20] and center[29] > 0,
              {"center_ink": center})
        check("boot_probe_accent_only_mid_sequence",
              acc[0] == 0 and acc[4] == 0 and acc[16] > 40 and acc[24] > 20,
              {"accent_pixels": acc})
        check("boot_frames_all_distinct",
              len({boot[p]["_frame_sha256"] for p in (0, 8, 16, 24, 29)}) == 5,
              {p: boot[p]["_frame_sha256"][:12] for p in (0, 8, 16, 24, 29)})
        check("handoff_renders_main",
              nonblack(boot[34]["_rgb"]) > 30000 and
              boot[34]["_frame_sha256"] != boot[29]["_frame_sha256"],
              {"ink34": nonblack(boot[34]["_rgb"]), "boot34": boot[34]["boot"]})

        # 2) Touch skip + swallowed press/release + next tap works.
        skip_events = [
            {"frame": 8, "type": "pointer", "track": 0, "x": 120, "y": 250, "pressed": True},
            {"frame": 10, "type": "pointer", "track": 0, "x": 140, "y": 270, "pressed": False},
        ]
        skip = runner.run("boot_skip_touch", 12, skip_events)
        check("boot_touch_skip_enters_main_and_swallows",
              skip.get("boot") is False and int(skip.get("screen", -1)) == 0 and
              int(skip.get("pointer_x", -1)) == 0 and skip.get("pointer_down") is False and
              nonblack(skip["_rgb"]) > 30000 and
              skip["_frame_sha256"] != boot[12]["_frame_sha256"],
              {"boot": skip.get("boot"), "screen": skip.get("screen"),
               "pointer": (skip.get("pointer_x"), skip.get("pointer_down")),
               "ink": nonblack(skip["_rgb"])})
        after_events = skip_events + [
            {"frame": 14, "type": "pointer", "track": 0, "x": 240, "y": 240, "pressed": True},
            {"frame": 15, "type": "pointer", "track": 0, "x": 240, "y": 240, "pressed": False},
        ]
        after = runner.run("boot_skip_then_tap_detail", 20, after_events)
        check("boot_skip_release_does_not_leak_and_next_tap_works",
              int(after.get("screen", -1)) == 1 and after.get("pointer_down") is False,
              {"screen": after.get("screen"), "pointer_x": after.get("pointer_x")})

        # 3) CONTROL/ACTION reset skips boot (default host sim injects reset).
        reset = runner.run("boot_reset_skips", 12, None)
        check("boot_reset_skips_without_replay",
              reset.get("boot") is False and int(reset.get("screen", -1)) == 0 and
              nonblack(reset["_rgb"]) > 30000,
              {"boot": reset.get("boot"), "screen": reset.get("screen"),
               "ink": nonblack(reset["_rgb"])})

        # 4) Manual NIGHT DIAL previews via SYSTEM > Power mode row.
        nav = swipe_down(34) + tap(40, 128, 371)
        aod_ev = nav + tap(45, 360, 271)
        aod = runner.run("standby_manual_aod", 50, aod_ev)
        r_aod = aod["_rgb"]
        check("standby_manual_aod_demo_marker",
              int(aod.get("power", -1)) == 1 and int(aod.get("screen", -1)) == 3 and
              aod.get("standby_auto") is False and 2000 < nonblack(r_aod) < 15000 and
              cyan_count(r_aod) > 200,
              {"power": aod.get("power"), "auto": aod.get("standby_auto"),
               "ink": nonblack(r_aod), "cyan": cyan_count(r_aod)})
        dim_ev = aod_ev + swipe_right(50)
        dim = runner.run("standby_manual_dim", 58, dim_ev)
        check("standby_manual_dim_brighter_than_aod",
              int(dim.get("power", -1)) == 2 and
              nonblack(dim["_rgb"]) > nonblack(r_aod) and
              dim["_frame_sha256"] != aod["_frame_sha256"],
              {"power": dim.get("power"), "ink_dim": nonblack(dim["_rgb"]),
               "ink_aod": nonblack(r_aod)})
        sleep_ev = dim_ev + swipe_right(56)
        sleep = runner.run("standby_manual_sleep", 64, sleep_ev)
        check("standby_manual_sleep_black",
              int(sleep.get("power", -1)) == 3 and nonblack(sleep["_rgb"]) == 0,
              {"power": sleep.get("power"), "ink": nonblack(sleep["_rgb"])})
        wake_ev = sleep_ev + tap(66, 240, 240)
        wake = runner.run("standby_manual_sleep_wake", 72, wake_ev)
        check("standby_manual_sleep_tap_wakes_to_previous_screen",
              int(wake.get("power", -1)) == 0 and int(wake.get("screen", -1)) == 3 and
              nonblack(wake["_rgb"]) > 30000,
              {"power": wake.get("power"), "screen": wake.get("screen"),
               "ink": nonblack(wake["_rgb"])})

        # 5) IMU face-down 0.8 s -> SLEEP; touch wakes and swallows the tap.
        imu_events = [{"frame": f, "type": "imu", "x": 0.0, "y": 0.0, "z": -0.9}
                      for f in range(34, 59)]
        face = runner.run("face_down_sleep", 64, imu_events)
        check("face_down_enters_sleep",
              int(face.get("power", -1)) == 3 and nonblack(face["_rgb"]) == 0 and
              face.get("boot") is False,
              {"power": face.get("power"), "ink": nonblack(face["_rgb"])})
        face_wake_events = imu_events + tap(64, 240, 240)
        face_wake = runner.run("face_down_touch_wake", 70, face_wake_events)
        check("face_down_touch_wake_swallows_tap",
              int(face_wake.get("power", -1)) == 0 and
              int(face_wake.get("screen", -1)) == 0 and
              nonblack(face_wake["_rgb"]) > 30000,
              {"power": face_wake.get("power"), "screen": face_wake.get("screen"),
               "ink": nonblack(face_wake["_rgb"])})

        # 6) Automatic idle: demo (no real data) must go straight to SLEEP at
        #    60 s (1800 ticks) idle; a touch resets the countdown.
        idle_before = runner.run("idle_1828", 1828, [NO_RESET_EVENT])
        idle_after = runner.run("idle_1829", 1829, [NO_RESET_EVENT])
        check("idle_60s_boundary_demo_goes_sleep",
              int(idle_before.get("power", -1)) == 0 and
              int(idle_after.get("power", -1)) == 3 and
              idle_after.get("standby_auto") is True and
              nonblack(idle_after["_rgb"]) == 0,
              {"tick1828": idle_before.get("power"), "tick1829": idle_after.get("power"),
               "auto": idle_after.get("standby_auto"), "ink": nonblack(idle_after["_rgb"])})
        touch_idle_events = [NO_RESET_EVENT] + tap(500, 240, 240)
        idle_touch = runner.run("idle_touch_extends", 1829, touch_idle_events)
        check("idle_touch_resets_countdown",
              int(idle_touch.get("power", -1)) == 0 and
              int(idle_touch.get("screen", -1)) == 1,
              {"power": idle_touch.get("power"), "screen": idle_touch.get("screen")})

    except Exception as error:  # noqa: BLE001
        check("runner_exception", False, str(error))

    failed = [c for c in checks if not c["ok"]]
    summary = {
        "schema": "token-dial-boot-standby-host/v1",
        "ok": not failed,
        "passed": len(checks) - len(failed),
        "total": len(checks),
        "host_sim_runs": runner.runs,
        "checks": checks,
    }
    (args.out / "verification.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [f"# Token Dial v2.6 host boot/standby verification",
             f"PASS {summary['passed']}/{summary['total']} · host sim runs {runner.runs}", ""]
    for c in checks:
        lines.append(f"- {'PASS' if c['ok'] else 'FAIL'} `{c['id']}` — {json.dumps(c['detail'], ensure_ascii=False)[:300]}")
    (args.out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"RESULT: {'PASS' if not failed else 'FAIL'} {summary['passed']}/{summary['total']} "
          f"(runs={runner.runs})")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
