"""Device verification for v2.6 hardware feedback + local settings paths (restores current prefs).

Checks:
  1. Boot/latest log shows haptic motor ready and current brightness applied.
  2. HAPTICS strength rows emit scaled preview pulses (LIGHT 52% vs STANDARD 80%)
     with the v2.4 global LIGHT scale (80% base * 65%).
  3. Turning haptics OFF suppresses pulses; turning it ON previews selected strength.
  4. Local UI SOUND page toggles/tone/volume trigger real ES8311 tone logs; OFF
     suppresses further tone output.
  5. DISPLAY brightness +/- adjusts emit CO5300 brightness apply logs.
  6. Settings are restored to the original /api/prefs snapshot at the end.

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
sys.path.insert(0, str(TOKEN_DIAL_ROOT / "bridge"))
import qa_v20 as q20  # noqa: E402
from av_bridge.webui import pack_avc1  # noqa: E402

DEVICE_ID = "4553502d49524953010030eda0f4609e"
PROJECT = "projects/token_dial"
OUT_DIR = TOKEN_DIAL_ROOT / "evidence" / "firmware" / "v2.6" / "device"
OUT_DIR.mkdir(parents=True, exist_ok=True)

KEYWORDS = ("av_hw:", "av_audio:", "mosaico_audio:", "co5300_spi: set brightness", "ledc:")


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
    orig = q20.http_json(ctx.base, "/api/prefs")["prefs"]
    orig.pop("accent_name", None)
    orig = {k: orig[k] for k in sorted(orig)}

    # Deterministic test start; restored to orig at the end.
    start = dict(orig)
    start.update({
        "brightness": 70,
        "sound_on": False,
        "sound_volume": 35,
        "sound_tone": 1,
        "haptics_on": True,
        "haptics_strength": 1,
        # local feedback tests run even inside 22:00-08:00 quiet hours; restored to orig afterwards
        "dnd": False,
    })
    start_payload = {k: v for k, v in start.items()}
    r_start = ctx.rpc_call(2, pack_avc1(start_payload), 3000)
    time.sleep(0.8)

    results: dict[str, object] = {"steps": [], "checks": {}, "orig_prefs": orig,
                                  "test_start_prefs": start}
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

    check("test_start_prefs_applied", r_start.hex() == "00", {"resp": r_start.hex()})

    # Bring the device to MAIN lens 0 so navigation is deterministic.
    reset_res, frame, _rgb = q20.ensure_main_lens0(ctx, "hw_start_main.png")
    check("start_main_lens0", bool(reset_res.get("ok")),
          {"attempts": reset_res.get("attempts"), "topbar": frame.get("topbar_mode")})

    boot = log_lines()
    transcript.append("=== boot / latest relevant lines retained ===")
    transcript.extend(boot[-30:])
    has_ledc_ready = any("haptic=ready (ledc ch=1)" in l for l in boot)
    latest_bright = [l for l in boot if "brightness=" in l and "applied" in l]
    has_boot_brightness = bool(latest_bright) and "brightness=70 applied" in latest_bright[-1]
    check("boot_haptic_ready_ledc", has_ledc_ready,
          [l for l in boot if "haptic=ready" in l][-2:])
    check("start_brightness_70_applied", has_boot_brightness, latest_bright[-2:])

    # MAIN -> HUB requires a downward swipe (y grows from top to bottom).
    ctx.swipe(240, 120, 240, 360)
    ctx.shot("hw_hub.png")
    # HUB tile 3 (HAPTICS): row index 2 -> col 0, row 1 => (128, 265).
    ctx.tap(128, 265)
    ctx.shot("hw_haptics_standard.png")

    # Strength row (row 1, center y=334) + zone at x>=300:
    # STANDARD(1) -> LIGHT(0) preview pulse: v2.4 LIGHT scale 80% * 65% => 52%.
    before = log_lines()
    ctx.tap(350, 334)
    after = log_lines()
    fresh = step("haptics_strength_standard_to_light", before, after)
    check("strength_light_preview_52pct_80ms",
          any("haptic pulse strength=52 ms=80" in l for l in fresh), fresh)
    ctx.shot("hw_haptics_light.png")

    # LIGHT(0) -> STANDARD(1) preview pulse: 80%.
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

    # Toggle Haptics ON: previews selected LIGHT strength (52%).
    before = log_lines()
    ctx.tap(350, 218)
    after = log_lines()
    fresh = step("haptics_toggle_on_preview_light", before, after)
    check("haptics_on_previews_light_52",
          any("haptic pulse strength=52 ms=80" in l for l in fresh), fresh)

    # Restore STANDARD strength: previews 80%.
    before = log_lines()
    ctx.tap(350, 334)
    after = log_lines()
    fresh = step("haptics_strength_light_to_standard_again", before, after)
    check("strength_standard_preview_again",
          any("haptic pulse strength=80 ms=80" in l for l in fresh), fresh)

    # Back to HUB, then SOUND tile (row 0 col 1 => center 336,159).
    ctx.tap(40, 53)
    time.sleep(0.4)
    ctx.tap(336, 159)
    ctx.shot("hw_sound_off_start.png")

    # Since test start had sound_on false, tapping row 0 toggles ON and plays
    # the selected SOFT tone at volume 35.
    before = log_lines()
    ctx.tap(350, 156)
    after = log_lines()
    fresh = step("sound_toggle_on_soft_35", before, after)
    check("sound_on_soft_preview",
          any("av_audio: tone=soft vol=35 frames=2688" in l for l in fresh)
          and any("mosaico_audio: ES8311 playback started" in l for l in fresh)
          and any("mosaico_audio: Non-silent PCM submitted to ES8311" in l for l in fresh)
          and any("av_audio: tone=stopped" in l for l in fresh), fresh)
    ctx.shot("hw_sound_on_soft.png")

    # Tone row (row 2, center y=316) + zone: SOFT -> RELAY, plays relay.
    before = log_lines()
    ctx.tap(350, 316)
    after = log_lines()
    fresh = step("sound_tone_soft_to_relay", before, after)
    check("sound_tone_relay_preview",
          any("av_audio: tone=relay vol=35 frames=2304" in l for l in fresh), fresh)
    ctx.shot("hw_sound_relay.png")

    # Volume row (row 1, center y=236) + zone: 35 -> 40, plays relay at 40.
    before = log_lines()
    ctx.tap(350, 236)
    after = log_lines()
    fresh = step("sound_volume_plus_35_to_40", before, after)
    check("sound_volume_plus_relay_40",
          any("av_audio: tone=relay vol=40 frames=2304" in l for l in fresh), fresh)

    # Toggle Sound OFF (row 0, y=156), then adjust tone while OFF: no tone.
    before = log_lines()
    ctx.tap(350, 156)
    off_fresh = step("sound_toggle_off", before, log_lines())
    check("sound_off_toggle_no_tone",
          not any("av_audio: tone=" in l or "mosaico_audio:" in l for l in off_fresh), off_fresh)
    time.sleep(0.4)
    before = log_lines()
    ctx.tap(350, 316)
    after = log_lines()
    fresh = step("sound_tone_while_off", before, after)
    check("sound_off_suppresses_tone",
          not any("av_audio: tone=" in l or "mosaico_audio:" in l for l in fresh), fresh)
    ctx.shot("hw_sound_off.png")

    # Back to HUB, then DISPLAY tile (row 0 col 0 => center 128,159).
    ctx.tap(40, 53)
    time.sleep(0.4)
    ctx.tap(128, 159)
    ctx.shot("hw_display_before.png")

    # Brightness row 0 center y=136: + zone x>=300, - zone x in [250,300).
    # Deterministic start brightness is 70 -> + gives 80 (hw 204) -> - gives 70 (hw 178).
    before = log_lines()
    ctx.tap(350, 136)
    after = log_lines()
    fresh = step("display_brightness_plus_70_to_80", before, after)
    check("brightness_plus_applied_80",
          any("brightness=80 applied" in l for l in fresh), fresh)
    check("panel_brightness_command_80",
          any("set brightness to 80% (hardware value: 204)" in l for l in fresh), fresh)
    ctx.shot("hw_display_brightness_80.png")

    before = log_lines()
    ctx.tap(270, 136)
    after = log_lines()
    fresh = step("display_brightness_minus_80_to_70", before, after)
    check("brightness_minus_applied_70",
          any("brightness=70 applied" in l for l in fresh), fresh)
    check("panel_brightness_command_70",
          any("set brightness to 70% (hardware value: 178)" in l for l in fresh), fresh)

    # Back to HUB -> MAIN.
    ctx.tap(40, 53)
    time.sleep(0.4)
    ctx.tap(40, 53)
    f_end, _ = ctx.shot("hw_end_main.png")
    check("returned_to_main", int((f_end.get("chevron_px") or 0)) < 5,
          {"topbar": f_end.get("topbar_mode"), "chevron_px": f_end.get("chevron_px")})

    # Restore original preferences and verify readback.
    r_restore = ctx.rpc_call(2, pack_avc1(orig), 3000)
    time.sleep(0.8)
    after_prefs = q20.http_json(ctx.base, "/api/prefs")["prefs"]
    after_prefs.pop("accent_name", None)
    check("restored_orig_prefs",
          r_restore.hex() == "00" and after_prefs == orig,
          {"resp": r_restore.hex(), "readback": after_prefs})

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
