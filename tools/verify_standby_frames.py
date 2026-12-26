#!/usr/bin/env python3
"""Token Dial v2.6 NIGHT DIAL host frame + state verification.

Compiles tools/standby_harness.c against the workspace firmware sources and
the pinned Raylib Lite Engine host renderer, runs scripted module scenarios
(live full/lite day+night, stale 45 s/130 s, unpaired, automatic idle
DIM/LITE/SLEEP, AI-key skip/wake consume, frame gating) and checks resulting
state JSON + RGB565 frames. Outputs PNG frames + verification.json.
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

from PIL import Image

DEFAULT_WORKSPACE = Path(r"D:\Mosaico\agent_vane_ws")
DEFAULT_PROJECT = DEFAULT_WORKSPACE / "projects" / "token_dial"
DEFAULT_OUT = Path(r"D:\Mosaico\token_dial\evidence\firmware\v2.6\host\frames")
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
    "live_full", "live_lite", "live_full_night", "live_lite_night",
    "stale_45", "stale_130", "unpaired_full",
    "auto_dim_live", "auto_lite_live", "auto_sleep_no_aod",
    "ai_boot_skip", "ai_wake_lite", "ai_wake_sleep", "gating", "boot_plate",
]
BOOT_ACCENTS = [
    (199, 255, 58),   # SIGNAL
    (77, 232, 255),   # CYAN
    (255, 196, 0),    # AMBER
    (176, 140, 255),  # VIOLET
    (255, 110, 100),  # CORAL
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
    harness_c = Path(__file__).resolve().parent / "standby_harness.c"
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
    exe = out / ("standby_harness.exe" if os.name == "nt" else "standby_harness")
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


def nonblack(rgb: bytes, x0: int = 0, y0: int = 0, x1: int = 480, y1: int = 480) -> int:
    n = 0
    for y in range(y0, y1):
        row = y * 480 * 3
        for x in range(x0, x1):
            i = row + x * 3
            if rgb[i] or rgb[i + 1] or rgb[i + 2]:
                n += 1
    return n


def color_count(rgb: bytes, pred) -> int:
    n = 0
    for i in range(0, len(rgb), 3):
        if pred(rgb[i], rgb[i + 1], rgb[i + 2]):
            n += 1
    return n


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Token Dial v2.6 standby frame verification")
    ap.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE)
    ap.add_argument("--project", type=Path, default=DEFAULT_PROJECT)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    checks: list[dict[str, Any]] = []
    frames: dict[str, dict[str, Any]] = {}

    def check(cid: str, ok: bool, detail: Any) -> None:
        checks.append({"id": cid, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {cid}")

    try:
        exe = build_harness(args.workspace, args.project, args.out)
        raw_states: dict[str, dict[str, Any]] = {}
        harness_checks: dict[str, list[tuple[str, bool, str]]] = {}
        failures: list[str] = []
        for name in SCENARIOS:
            proc = subprocess.run([str(exe), str(args.out), name], capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", timeout=120)
            (args.out / f"{name}.log").write_text(
                f"exit: {proc.returncode}\n--- stdout ---\n{proc.stdout}\n--- stderr ---\n{proc.stderr}\n",
                encoding="utf-8")
            if proc.returncode != 0:
                failures.append(f"{name}: exit {proc.returncode}: {proc.stderr[-300:]}")
            for line in proc.stdout.splitlines():
                parts = line.split(" ", 3)
                if len(parts) >= 3 and parts[0] == "STATE":
                    try:
                        raw_states[parts[1]] = json.loads(parts[2])
                    except ValueError as err:
                        failures.append(f"{name}: bad STATE JSON: {err}")
                elif len(parts) >= 3 and parts[0] == "CHECK":
                    hc = (parts[1], parts[2] == "PASS", parts[3] if len(parts) > 3 else "")
                    harness_checks.setdefault(name, []).append(hc)
                    if not hc[1]:
                        failures.append(f"{name}: harness check {hc[0]} failed")
        check("harness_runs_clean", not failures, failures or f"{len(SCENARIOS)} scenarios exit 0")
        # Convert RGB565 outputs + metadata
        for rgb_path in sorted(args.out.glob("*.rgb")):
            png = rgb_path.with_suffix(".png")
            img = Image.frombytes("RGB", (480, 480), rgb_path.read_bytes(), "raw", "BGR;16")
            img.save(png)
            frames[rgb_path.stem] = {"png": str(png), "rgb": img.tobytes(),
                                     "img": img}
        def state(name: str) -> dict[str, Any]:
            return raw_states.get(name, {})
        def rgb(name: str) -> bytes:
            return frames.get(name, {}).get("rgb", b"")
        def ink(name: str, *region: int) -> int:
            return nonblack(rgb(name), *region) if len(region) == 4 else nonblack(rgb(name))
        def dnd_ink(name: str) -> int:
            return nonblack(rgb(name), 305, 82, 328, 102)

        night_glyph_ok = dnd_ink("live_full_night") > 10 and dnd_ink("live_lite_night") > 10
        check("live_full_state",
              state("live_full").get("power") == 2 and state("live_full").get("brightness") == 30
              and state("live_full").get("standby_auto") is False
              and 2500 < ink("live_full") < 15000,
              {"state": state("live_full"), "ink": ink("live_full")})
        check("live_lite_state",
              state("live_lite").get("power") == 1 and state("live_lite").get("brightness") == 20
              and 1500 < ink("live_lite") < ink("live_full"),
              {"state": state("live_lite"), "ink": ink("live_lite"), "full_ink": ink("live_full")})
        check("live_night_brightness_and_dnd_glyph",
              state("live_full_night").get("brightness") == 20
              and state("live_lite_night").get("brightness") == 15
              and night_glyph_ok and dnd_ink("live_full") == 0,
              {"full": state("live_full_night").get("brightness"),
               "lite": state("live_lite_night").get("brightness"),
               "glyph_ink": [dnd_ink("live_full"), dnd_ink("live_full_night")]})
        live_imgs = {frames[n]["rgb"] for n in ("live_full", "live_lite", "live_full_night",
                                                "live_lite_night") if n in frames}
        check("live_frames_distinct", len(live_imgs) == 4,
              "full/lite day/night frames all distinct")
        check("stale_45_and_130_distinct",
              state("stale_45").get("power") == 2 and state("stale_130").get("power") == 2
              and ink("stale_45") > 1500 and ink("stale_130") > 1000
              and frames["stale_45"]["rgb"] != frames["stale_130"]["rgb"]
              and frames["stale_45"]["rgb"] != frames["live_full"]["rgb"],
              {"ink45": ink("stale_45"), "ink130": ink("stale_130")})
        cyan = color_count(rgb("unpaired_full"),
                           lambda r, g, b: g > 150 and b > 150 and r < 150 and b > r + 60)
        check("unpaired_full_shows_sync_marker",
              state("unpaired_full").get("power") == 2 and cyan > 200
              and ink("unpaired_full") > 800,
              {"cyan_pixels": cyan, "ink": ink("unpaired_full")})
        check("auto_dim_live_enters_full",
              state("auto_dim_live").get("power") == 2
              and state("auto_dim_live").get("standby_auto") is True
              and state("auto_dim_live").get("brightness") == 30
              and ink("auto_dim_live") > 2500,
              state("auto_dim_live"))
        check("auto_lite_live_enters_lite_with_aod_enabled",
              state("auto_lite_live").get("power") == 1
              and state("auto_lite_live").get("standby_auto") is True
              and state("auto_lite_live").get("brightness") == 20
              and frames["auto_lite_live"]["rgb"] != frames["auto_dim_live"]["rgb"],
              {k: state("auto_lite_live").get(k) for k in
               ("tick", "power", "standby_auto", "brightness")})
        check("auto_sleep_no_aod_black_zero_brightness",
              state("auto_sleep_no_aod").get("power") == 3
              and state("auto_sleep_no_aod").get("standby_auto") is True
              and state("auto_sleep_no_aod").get("brightness") == 0
              and ink("auto_sleep_no_aod") == 0,
              {k: state("auto_sleep_no_aod").get(k) for k in
               ("tick", "power", "standby_auto", "brightness")})
        early = state("ai_boot_skip_early")
        final = state("ai_boot_skip_final")
        cks = [c for c in harness_checks.get("ai_boot_skip", []) if c[1]]
        check("ai_key_skips_boot_swallow_and_hold",
              early.get("boot") is False and early.get("screen") == 0
              and final.get("screen") == 5 and len(cks) >= 2,
              {"early": {k: early.get(k) for k in ("tick", "boot", "screen")},
               "final": {k: final.get(k) for k in ("tick", "screen")},
               "harness_checks": [c[0] for c in cks]})
        check("ai_key_wakes_standby_consumed_no_recording",
              state("ai_wake_lite").get("power") == 0
              and state("ai_wake_lite").get("screen") == 3
              and state("ai_wake_lite").get("brightness") == 60
              and state("ai_wake_sleep").get("power") == 0
              and state("ai_wake_sleep").get("screen") == 3
              and state("ai_wake_sleep").get("brightness") == 60
              and all(c[1] for c in harness_checks.get("ai_wake_lite", []))
              and all(c[1] for c in harness_checks.get("ai_wake_sleep", [])),
              {"lite": state("ai_wake_lite"), "sleep": state("ai_wake_sleep")})
        gchecks = harness_checks.get("gating", [])
        check("frame_gating_and_sleep_zero_submissions",
              len(gchecks) >= 7 and all(c[1] for c in gchecks)
              and state("gating").get("power") == 3 and state("gating").get("brightness") == 0,
              {"checks": [c[0] for c in gchecks if c[1]], "state": state("gating")})
        plate_ok = (
            "boot_static_plate" in frames and "boot_static_plate_end" in frames
            and frames["boot_static_plate"]["rgb"] == frames["boot_static_plate_end"]["rgb"]
            and ink("boot_static_plate") > 8000
            and ink("boot_static_plate") < ink("live_full") + 25000
        )
        check("boot_reduce_motion_static_plate",
              plate_ok,
              {"ink": ink("boot_static_plate") if "boot_static_plate" in frames else None,
               "identical_p0_p11": ("boot_static_plate" in frames and
                                    frames["boot_static_plate"]["rgb"] ==
                                    frames.get("boot_static_plate_end", {}).get("rgb"))})
        accent_ok = True
        accent_detail = []
        accent_imgs = set()
        for theme, col in enumerate(BOOT_ACCENTS):
            name = f"boot_accent_{theme}"
            if name not in frames:
                accent_ok = False
                accent_detail.append({"theme": theme, "missing": True})
                continue
            rgb = frames[name]["rgb"]
            accent_imgs.add(rgb)
            exact = color_count(
                rgb,
                lambda r, g, b, c=col: abs(r - c[0]) <= 6 and abs(g - c[1]) <= 6
                and abs(b - c[2]) <= 6)
            accent_detail.append({"theme": theme, "matched": exact})
            if exact < 150:
                accent_ok = False
        check("boot_five_accents_use_theme_color",
              accent_ok and len(accent_imgs) == 5,
              accent_detail)
    except Exception as error:  # noqa: BLE001
        check("runner_exception", False, str(error))

    failed = [c for c in checks if not c["ok"]]
    summary = {
        "schema": "token-dial-standby-frames/v1",
        "ok": not failed,
        "passed": len(checks) - len(failed),
        "total": len(checks),
        "scenarios": SCENARIOS,
        "states": raw_states if "raw_states" in locals() else {},
        "checks": checks,
    }
    (args.out / "verification.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# Token Dial v2.6 NIGHT DIAL host frames verification",
             f"PASS {summary['passed']}/{summary['total']}", ""]
    for c in checks:
        lines.append(f"- {'PASS' if c['ok'] else 'FAIL'} `{c['id']}` — "
                     f"{json.dumps(c['detail'], ensure_ascii=False)[:320]}")
    (args.out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"RESULT: {'PASS' if not failed else 'FAIL'} {summary['passed']}/{summary['total']}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
