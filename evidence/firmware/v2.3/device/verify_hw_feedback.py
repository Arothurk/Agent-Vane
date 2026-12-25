"""Device verification for v2.3 hardware feedback fixes.

Checks:
  1. Boot log shows haptic motor ready and applied brightness.
  2. HAPTICS strength row emits distinct preview pulses (LIGHT 50% vs STANDARD 80%).
  3. Turning haptics OFF suppresses pulses; turning it ON previews selected strength.
  4. DISPLAY brightness +/- adjusts emit CO5300 brightness apply logs.

Uses only official ESP-Iris input/gesture + log snapshot commands.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

TOKEN_DIAL_ROOT = Path(r"D:\Mosaico\token_dial")
WORKSPACE = Path(r"D:\Mosaico\agent_vane_ws")
TOOLS = TOKEN_DIAL_ROOT / "tools"
sys.path.insert(0, str(TOOLS))
import qa_v20 as q20  # noqa: E402

DEVICE_ID = "4553502d49524953010030eda0f4609e"
PROJECT = "projects/token_dial"
OUT_DIR = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v2.3" / "device"
OUT_DIR.mkdir(parents=True, exist_ok=True)

KEYWORDS = ("av_hw:", "co5300_spi: set brightness", "ledc:")


def log_lines() -> list[str]:
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "mosaico.py", "iris", "logs", "--snapshot",
         "--project", PROJECT, "--device-id", DEVICE_ID],
        cwd=str(WORKSPACE), capture_output=True, timeout=40,
    )
    raw = proc.stdout
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16", errors="replace")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    lines = [line.strip() for line in text.replace("\r", "").split("\n") if line.strip()]
    return [line for line in lines if any(k in line for k in KEYWORDS)]


def new_lines(before: list[str], after: list[str]) -> list[str]:
    if len(after) >= len(before) and after[:len(before)] == before:
        return after[len(before):]
    if before:
        last = before[-1]
        for i in range(len(after) - 1, -1, -1):
            if after[i] == last:
                return after[i + 1:]
    return after


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8791")
    args = ap.parse_args()
    ns = argparse.Namespace(
        base=args.base, out=str(OUT_DIR), bridge_out=str(TOKEN_DIAL_ROOT / "bridge" / "out"),
        workspace=str(WORKSPACE), project=PROJECT, device_id=DEVICE_ID,
    )
    ctx = q20.QaContext(ns)
    results: dict[str, object] = {"steps": [], "checks": {}}
    transcript: list[str] = []

    def step(name: str, before: list[str], after: list[str]) -> list[str]:
        fresh = new_lines(before, after)
        results["steps"].append({"step": name, "new_logs": fresh})
        transcript.append(f"=== {name} ===")
        transcript.extend(fresh if fresh else ["(no new matching log lines)"])
        return fresh

    def check(name: str, ok: bool, detail: object) -> None:
        results["checks"][name] = {"ok": bool(ok), "detail": detail}
        print(("PASS " if ok else "FAIL ") + name + " " + json.dumps(detail, ensure_ascii=False)[:220],
              flush=True)

    # Bring the device to MAIN lens 0 so navigation is deterministic.
    reset_res, frame, _rgb = q20.ensure_main_lens0(ctx, "hw_start_main.png")
    check("start_main_lens0", bool(reset_res.get("ok")),
          {"attempts": reset_res.get("attempts"), "topbar": frame.get("topbar_mode")})

    boot = log_lines()
    transcript.append("=== boot (matching lines retained) ===")
    transcript.extend(boot[:20])
    has_ledc_ready = any("haptic=ready (ledc ch=1)" in l for l in boot)
    latest_bright = [l for l in boot if "brightness=" in l and "applied" in l]
    has_boot_brightness = bool(latest_bright) and "brightness=80 applied" in latest_bright[-1]
    check("boot_haptic_ready_ledc", has_ledc_ready,
          [l for l in boot if "haptic=ready" in l][-2:])
    check("boot_brightness_applied", has_boot_brightness, latest_bright[-2:])

    # MAIN -> HUB requires a downward swipe (y grows from top to bottom).
    ctx.swipe(240, 120, 240, 360)
    ctx.shot("hw_hub.png")
    # HUB tile 3 (HAPTICS): row index 2 -> col 0, row 1 => (128, 265)
    ctx.tap(128, 265)
    ctx.shot("hw_haptics_standard.png")

    # Strength row (row 1, center y=334) + zone at x>=300:
    # STANDARD(1) -> LIGHT(0) preview pulse.
    before = log_lines()
    ctx.tap(350, 334)
    after = log_lines()
    fresh = step("haptics_strength_standard_to_light", before, after)
    check("strength_light_preview_50pct_80ms",
          any("haptic pulse strength=50 ms=80" in l for l in fresh), fresh)
    ctx.shot("hw_haptics_light.png")

    # LIGHT(0) -> STANDARD(1) preview pulse.
    before = log_lines()
    ctx.tap(350, 334)
    after = log_lines()
    fresh = step("haptics_strength_light_to_standard", before, after)
    check("strength_standard_preview_80pct_80ms",
          any("haptic pulse strength=80 ms=80" in l for l in fresh), fresh)

    # Toggle Haptics OFF (row 0 center y=218): no pulse must be emitted.
    before = log_lines()
    ctx.tap(350, 218)
    after = log_lines()
    fresh = step("haptics_toggle_off", before, after)
    check("haptics_off_suppresses_pulse",
          not any("haptic pulse" in l for l in fresh), fresh)

    # Adjust strength while OFF: value changes but no pulse.
    before = log_lines()
    ctx.tap(350, 334)
    after = log_lines()
    fresh = step("haptics_strength_while_off", before, after)
    check("haptics_off_strength_adjust_suppresses_pulse",
          not any("haptic pulse" in l for l in fresh), fresh)
    ctx.shot("hw_haptics_off_light.png")

    # Toggle Haptics ON: previews selected LIGHT strength (50%).
    before = log_lines()
    ctx.tap(350, 218)
    after = log_lines()
    fresh = step("haptics_toggle_on_preview_light", before, after)
    check("haptics_on_previews_light",
          any("haptic pulse strength=50 ms=80" in l for l in fresh), fresh)

    # Restore STANDARD strength: previews 80%.
    before = log_lines()
    ctx.tap(350, 334)
    after = log_lines()
    fresh = step("haptics_strength_light_to_standard_again", before, after)
    check("strength_standard_preview_again",
          any("haptic pulse strength=80 ms=80" in l for l in fresh), fresh)

    # Back to HUB, then DISPLAY tile (row 0 col 0 -> center 128,159).
    ctx.tap(40, 53)
    time.sleep(0.4)
    ctx.tap(128, 159)
    ctx.shot("hw_display_before.png")

    # Brightness row 0 center y=136: + zone x>=300, - zone x in [250,300).
    before = log_lines()
    ctx.tap(350, 136)
    after = log_lines()
    fresh = step("display_brightness_plus_80_to_90", before, after)
    check("brightness_plus_applied_90",
          any("brightness=90 applied" in l for l in fresh), fresh)
    check("panel_brightness_command_90",
          any("set brightness to 90% (hardware value: 229)" in l for l in fresh), fresh)
    ctx.shot("hw_display_brightness_90.png")

    before = log_lines()
    ctx.tap(270, 136)
    after = log_lines()
    fresh = step("display_brightness_minus_90_to_80", before, after)
    check("brightness_minus_applied_80",
          any("brightness=80 applied" in l for l in fresh), fresh)
    check("panel_brightness_command_80",
          any("set brightness to 80% (hardware value: 204)" in l for l in fresh), fresh)

    # Back to HUB -> MAIN.
    ctx.tap(40, 53)
    time.sleep(0.4)
    ctx.tap(40, 53)
    f_end, _ = ctx.shot("hw_end_main.png")
    check("returned_to_main", int((f_end.get("chevron_px") or 0)) < 5,
          {"topbar": f_end.get("topbar_mode"), "chevron_px": f_end.get("chevron_px")})

    ok = all(v["ok"] for v in results["checks"].values())
    results["ok"] = ok
    (OUT_DIR / "hw_feedback_check.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT_DIR / "hw_feedback_logs.txt").write_text(
        "\n".join(transcript) + "\n", encoding="utf-8")
    print(f"HW_FEEDBACK_CHECK ok={ok} checks={sum(v['ok'] for v in results['checks'].values())}"
          f"/{len(results['checks'])}", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
