#!/usr/bin/env python3
"""Token Dial v2.7 interaction / rendering regression verification.

Compiles tools/v27_harness.c against the real firmware runtime and the pinned
Raylib Lite Engine host renderer. Exercises the v2.7 interaction/animation/
cache fixes with deterministic 30 Hz host ticks and asserts measurable
behaviour. Outputs JSON + logs under --out; never touches the device.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_WORKSPACE = Path(r"D:\Mosaico\agent_vane_ws")
DEFAULT_PROJECT = DEFAULT_WORKSPACE / "projects" / "token_dial"
DEFAULT_OUT = Path(r"D:\Mosaico\token_dial\evidence\firmware\v2.7\host\v27")
HOST_CC_BIN = DEFAULT_WORKSPACE / ".tools" / "host-cc" / "bin"
ENGINE_HOST_SOURCES = [
    "host/host_video_backend.c",
    "host/host_clock.c",
    "src/runtime/raylib_lite_raylib_port.c",
    "host/host_asset_runtime.c",
    "src/renderer/raylib_lite_renderer.c",
    "src/renderer/raylib_lite_renderer_raylib.c",
    "src/renderer/raylib_lite_rgb565.c",
    "src/renderer/raylib_lite_raylib_impl.c",
    "src/fx/raylib_lite_fx.c",
    "src/renderer/raylib_lite_tilemap.c",
]
SCENARIOS = [
    "breath_main",
    "breath_detail",
    "stuck_anim",
    "stuck_control",
    "gesture_hold",
    "preview_threshold",
    "preview_long",
    "preview_long24",
    "drift_adjust",
    "gutter_adjust",
    "frame_main",
    "swipe_settle",
    "transition_fade",
    "hub_swipe",
    "standby_touch_wake",
    "standby_ai_wake",
    "standby_auto_wake",
]


def find_engine(workspace: Path) -> Path:
    env = os.environ.get("RAYLIB_LITE_ENGINE_ROOT")
    if env and (Path(env) / "host" / "run_game.py").is_file():
        return Path(env)
    base = workspace / ".codex-runs" / "mosaico" / "toolchains" / "raylib-lite-engine"
    for cand in sorted(base.glob("*")):
        if (cand / "host" / "run_game.py").is_file():
            return cand
    raise RuntimeError(f"pinned Raylib Lite Engine not found under {base}")


def build_harness(workspace: Path, project: Path, out: Path) -> Path:
    engine = find_engine(workspace)
    manifest = json.loads((project / "game.sim.json").read_text(encoding="utf-8"))
    sources = [str(project / s) for s in manifest["sources"]]
    sources += [str(engine / s) for s in ENGINE_HOST_SOURCES]
    harness_c = Path(__file__).resolve().parent / "v27_harness.c"
    if not harness_c.is_file():
        raise RuntimeError(f"missing harness source: {harness_c}")
    sources.append(str(harness_c))
    includes = [
        engine / "host" / "include", engine / "host",
        engine / "examples" / "common_components" / "examples_common" / "include",
        engine / "include" / "raylib_lite", engine / "compat" / "raylib" / "include",
        project / "main", project / "assets" / "generated",
        engine / "third_party" / "raylib" / "src",
        project / "components" / "app_game_runtime",
        project / "components" / "app_game_runtime" / "include",
        project / "components" / "app_game" / "include",
    ]
    cc = os.environ.get("CC")
    if not cc:
        cand = HOST_CC_BIN / "cc.cmd"
        cc = str(cand) if cand.is_file() else (shutil.which("cc") or "cc")
    exe = out / ("v27_harness.exe" if os.name == "nt" else "v27_harness")
    cmd = [cc, "-std=c11", "-O1", "-DRAYLIB_LITE_HOST_SIMULATION=1", *sources]
    for inc in includes:
        cmd += ["-I", str(inc)]
    cmd += ["-lm", "-o", str(exe)]
    env = os.environ.copy()
    if HOST_CC_BIN.is_dir():
        env["PATH"] = str(HOST_CC_BIN) + os.pathsep + env.get("PATH", "")
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300)
    (out / "compile.log").write_text(
        f"command: {cmd}\nexit: {proc.returncode}\n--- stderr ---\n{proc.stderr}\n",
        encoding="utf-8")
    if proc.returncode != 0 or not exe.is_file():
        raise RuntimeError(f"harness compile failed ({proc.returncode}): {proc.stderr[-1000:]}")
    return exe


def parse_ev(stdout: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in stdout.splitlines():
        parts = line.split()
        if not parts or parts[0] != "EV":
            continue
        ev: dict[str, Any] = {}
        for tok in parts[1:]:
            if tok == "summary":
                ev["summary"] = 1
                continue
            if "=" not in tok:
                continue
            k, v = tok.split("=", 1)
            try:
                ev[k] = int(v)
            except ValueError:
                ev[k] = v
        events.append(ev)
    return events


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Token Dial v2.7 host regression verification")
    ap.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE)
    ap.add_argument("--project", type=Path, default=DEFAULT_PROJECT)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    checks: list[dict[str, Any]] = []
    data: dict[str, list[dict[str, Any]]] = {}

    def check(cid: str, ok: bool, detail: Any) -> None:
        checks.append({"id": cid, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {cid}: {detail}")

    exe = build_harness(args.workspace, args.project, args.out)
    for name in SCENARIOS:
        proc = subprocess.run([str(exe), name, str(args.out)], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=180)
        (args.out / f"{name}.log").write_text(
            f"exit: {proc.returncode}\n--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}\n",
            encoding="utf-8")
        if proc.returncode != 0:
            check(f"{name}_exit", False, f"exit {proc.returncode}: {proc.stderr[-300:]}")
            data[name] = []
        else:
            data[name] = parse_ev(proc.stdout)

    # 1. MAIN / DETAIL shared smooth breathing through cached frames.
    for name in ("main", "detail"):
        events = [e for e in data["breath_" + name] if e.get("name") == name]
        metrics = [int(e.get("metric", 0)) for e in events]
        distinct = len(set(metrics))
        changes = sum(1 for a, b in zip(metrics, metrics[1:]) if a != b)
        check(f"breath_{name}_smooth_10hz", distinct >= 10 and changes >= 24,
              {"distinct": distinct, "changes": changes, "samples": len(metrics)})

    # 2. MAIN arc animation cannot leak full-rate redraw into other screens.
    for name in ("stuck_anim", "stuck_control"):
        rows = [e for e in data[name] if e.get("name") in ("stuck", "control") and "i" in e]
        window = [int(e.get("drew", 0)) for e in rows if 10 <= int(e.get("i", -1)) < 70]
        drew = sum(window)
        check(f"{name}_bounded_idle_draws", 18 <= drew <= 24,
              {"drew_in_60_ticks": drew, "samples": len(window)})

    # 3. Gesture state machine: no 16/17-tick dead zone, preview beats tap,
    #    long press suppressed while previewing.
    holds = {int(e["N"]): e for e in data["gesture_hold"] if "N" in e}
    deadzone_ok = all(
        holds.get(n, {}).get("after_release") == 3 and
        holds.get(n, {}).get("before_release") == 2
        for n in (1, 14, 15, 16, 17)
    )
    long_ok = (holds.get(18, {}).get("before_release") == 0 and
               holds.get(18, {}).get("after_release") == 0 and
               holds.get(18, {}).get("changed_at") == 18)
    check("gesture_hold_no_deadzone", deadzone_ok, {k: holds.get(k) for k in sorted(holds)})
    check("gesture_longpress_unchanged", long_ok, holds.get(18))

    pt = data["preview_threshold"][-1] if data["preview_threshold"] else {}
    check("preview_threshold_is_drag_not_tap",
          pt.get("screen") == 0 and pt.get("pointer_down") == 0,
          pt)
    pl = [e for e in data["preview_long"] if e.get("event") == "long"]
    plr = [e for e in data["preview_long"] if e.get("event") == "long_release"]
    check("preview_long_suppresses_longpress",
          bool(pl) and pl[0].get("lp_clock") == -1 and pl[0].get("screen") == 0
          and bool(plr) and plr[0].get("screen") == 0,
          {"hold": pl[0] if pl else None, "release": plr[0] if plr else None})
    pl24 = [e for e in data["preview_long24"] if e.get("event") == "long24"]
    check("preview_dx24_no_longpress",
          bool(pl24) and pl24[0].get("screen_during_hold") == 0
          and pl24[0].get("lp_clock") == -1, pl24[0] if pl24 else None)

    drifts = {e.get("mode"): e for e in data["drift_adjust"] if "mode" in e}
    drift = drifts.get("drift", {})
    control = drifts.get("control", {})
    check("biased_button_uses_press_anchor",
          drift.get("b1") == control.get("b1") and drift.get("b1") == drift.get("b0", 0) - 10,
          {"drift": drift, "control": control})
    gut = data["gutter_adjust"][0] if data["gutter_adjust"] else {}
    check("adjust_gutter_neutral_band",
          gut.get("scr") == 3 and gut.get("b1") == gut.get("b0")
          and gut.get("b2") == gut.get("b0"),
          gut)

    # 4. Swipe settle stability within 7 frames (existing replay contract).
    settles: dict[int, dict[str, Any]] = {}
    for e in data["swipe_settle"]:
        if "dx" in e and "summary" in e:
            settles[int(e["dx"])] = e
    s47 = settles.get(-47, {})
    s48 = settles.get(-48, {})
    check("swipe_settle_stable_within_7",
          s47.get("final_eq_base") == 1 and s48.get("final_eq_base") == 0
          and s47.get("final_clock", 0) > 0 and s48.get("final_clock", 0) > 0,
          {"dx-47": s47, "dx-48": s48})

    # 5. Lighter 4-tick fade, no RGB565 tail bounce.
    rel = [e for e in data["transition_fade"] if e.get("event") == "release"]
    post = [e for e in data["transition_fade"] if e.get("event") == "post"]
    lumas = [int(e.get("luma", 0)) for e in post]
    final_luma = max(lumas) if lumas else 0
    first_luma = int(rel[0].get("luma", 0)) if rel else 0
    ratio = first_luma / final_luma if final_luma else 0.0
    check("transition_fade_soft_no_tail",
          ratio >= 0.50 and final_luma > 0,
          {"first_ratio": round(ratio, 3), "first_luma": first_luma,
           "final_luma": final_luma, "post_lumas": lumas})

    # 5b. MAIN lens indicator remains inside the qa_v09 probe contract and
    #     reads as a 9 px active capsule + 4 px quiet beads (v2.7 design P1).
    lens_probe: dict[str, Any] = {}
    try:
        from PIL import Image
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import qa_v09
        raw = (args.out / "main.rgb").read_bytes()
        img = Image.frombytes("RGB", (480, 480), raw, "raw", "BGR;16")
        lens_probe = qa_v09.lens_dots_probe(img.tobytes())
    except Exception as err:  # pragma: no cover - diagnostic detail
        lens_probe = {"error": str(err)}
    dots = lens_probe.get("dots") or []
    widths = [int(d.get("x1", 0)) - int(d.get("x0", 0)) + 1 for d in dots]
    peaks = [int(d.get("peak", 0)) for d in dots]
    check("main_lens_indicator_visible_reference",
          lens_probe.get("count") == 3 and lens_probe.get("active_index") == 0
          and lens_probe.get("active_class") == "signal"
          and len(widths) == 3 and widths[0] == 9
          and all(w >= 4 for w in widths[1:]) and all(p >= 100 for p in peaks[1:]),
          {"probe": lens_probe, "widths": widths, "peaks": peaks})

    # 6. Standby wake consistency.
    wpress = [e for e in data["standby_touch_wake"] if e.get("event") == "press"]
    check("standby_manual_sleep_wakes_on_press",
          bool(wpress) and wpress[0].get("drew") == 1 and wpress[0].get("power") == 0
          and wpress[0].get("pointer_down") == 0,
          wpress[0] if wpress else None)
    wai = [e for e in data["standby_ai_wake"] if e.get("event") == "release"]
    check("standby_ai_wake_consumed_no_record",
          bool(wai) and 1 <= wai[0].get("wake_after", -1) <= 3
          and wai[0].get("power") == 0 and wai[0].get("recording") == 0,
          wai[0] if wai else None)
    wauto = [e for e in data["standby_auto_wake"] if e.get("event") == "press"]
    check("standby_auto_wake_on_press",
          bool(wauto) and wauto[0].get("drew") == 1 and wauto[0].get("power") == 0
          and wauto[0].get("pointer_down") == 0,
          wauto[0] if wauto else None)

    ok = all(c["ok"] for c in checks)
    report = {"suite": "v27-host", "ok": ok, "checks": checks,
              "scenarios": {k: len(v) for k, v in data.items()}}
    (args.out / "verification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    passed = sum(1 for c in checks if c["ok"])
    print(f"v27 verification: {passed}/{len(checks)} checks passed")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
