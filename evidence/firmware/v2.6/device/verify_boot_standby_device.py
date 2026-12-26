"""Token Dial v2.6 real-device verification: ZERO SWEEP boot + NIGHT DIAL standby.

Official Gateway/CLI flows only (via qa_v20/qa_v21 helpers):
  - two official restarts: normal boot logs (start/handoff tick 30, silent,
    no brightness/haptic/audio inside boot window) and reduce_motion boot
    (400 ms static plate -> handoff tick 12);
  - NIGHT DIAL manual preview FULL/LITE/SLEEP with injected LIVE packets:
    day/night brightness targets (0x51), DND glyph, STALE beads after 18 s,
    SLEEP black + zero extra frames + data ignored, AI-key TAP wake consumed
    (returns to SYSTEM, no AGENTS / haptics / audio), brightness restored;
  - automatic idle: 60 s untouched -> DIM (enter mode=full auto=1), stale clock
    still honest, touch wakes back to ACTIVE + user brightness;
  - restores original preferences and push service/sequence state.

Run with the device online and WebUI 2.6 at 127.0.0.1:8791.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image

ROOT = Path(r"D:\Mosaico\token_dial")
WS = Path(r"D:\Mosaico\agent_vane_ws")
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "bridge"))
import qa_v20 as q20  # noqa: E402
import qa_v21 as q21  # noqa: E402
from av_bridge.push_device import pack_snapshot  # noqa: E402
from av_bridge.push_service import write_sequence_state  # noqa: E402
from av_bridge.webui import pack_avc1  # noqa: E402

OUT = ROOT / "evidence" / "firmware" / "v2.6" / "device"
DEVICE_ID = "4553502d49524953010030eda0f4609e"
PROJECT = "projects/token_dial"
TS_RE = re.compile(r"^[IWE] \((\d+)\) ")


def device_lines() -> list[tuple[int, str]]:
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "mosaico.py", "iris", "logs", "--snapshot",
         "--project", PROJECT, "--device-id", DEVICE_ID],
        cwd=str(WS), capture_output=True, timeout=40,
    )
    raw = proc.stdout
    text = (raw.decode("utf-16", errors="replace")
            if raw[:2] in (b"\xff\xfe", b"\xfe\xff")
            else raw.decode("utf-8-sig", errors="replace"))
    out: list[tuple[int, str]] = []
    for line in text.replace("\r", "").split("\n"):
        m = TS_RE.match(line.strip())
        if m:
            out.append((int(m.group(1)), line.strip()))
    return out


def current_boot_lines() -> list[tuple[int, str]]:
    """Only the newest boot's log segment (snapshot concatenates boots with
    resettable ms timestamps; old-boot lines can have larger uptime values)."""
    lines = device_lines()
    last_start = None
    for i, (_t, line) in enumerate(lines):
        if "av_boot: start" in line:
            last_start = i
    if last_start is not None:
        return lines[last_start:]
    return lines


def all_lines() -> list[str]:
    return [line for _ts, line in current_boot_lines()]


def mark_ts() -> int:
    lines = current_boot_lines()
    return lines[-1][0] if lines else -1


def since(mark: int) -> list[str]:
    return [line for t, line in current_boot_lines() if t > mark]


def rgb_of(path: Path) -> bytes:
    return Image.open(path).convert("RGB").tobytes()


def nonblack(rgb: bytes, x0: int = 0, y0: int = 0, x1: int = 480, y1: int = 480) -> int:
    n = 0
    for y in range(y0, y1):
        row = y * 480 * 3
        for x in range(x0, x1):
            i = row + x * 3
            if rgb[i] or rgb[i + 1] or rgb[i + 2]:
                n += 1
    return n


def signal_pixels(rgb: bytes) -> int:
    n = 0
    for i in range(0, len(rgb), 3):
        r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
        if g > 170 and r > 120 and b < 110 and g > b + 80:
            n += 1
    return n


def cyan_pixels(rgb: bytes) -> int:
    n = 0
    for i in range(0, len(rgb), 3):
        r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
        if g > 150 and b > 150 and r < 150 and b > r + 60:
            n += 1
    return n


def dnd_ink(rgb: bytes) -> int:
    # Covers the four 2px shift phases around the 14x12 glyph.
    return nonblack(rgb, 300, 80, 336, 108)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Token Dial v2.6 device boot/standby QA")
    ap.add_argument("--base", default="http://127.0.0.1:8791")
    args = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    ns = argparse.Namespace(
        base=args.base, out=str(OUT), bridge_out=str(ROOT / "bridge" / "out"),
        workspace=str(WS), project=PROJECT, device_id=DEVICE_ID,
    )
    ctx = q20.QaContext(ns)
    results: dict[str, Any] = {"checks": {}}
    checks: dict[str, bool] = {}

    def check(name: str, ok: bool, detail: Any) -> bool:
        checks[name] = bool(ok)
        results["checks"][name] = {"ok": bool(ok), "detail": detail}
        print(("PASS " if ok else "FAIL ") + name + " " +
              json.dumps(detail, ensure_ascii=False)[:260], flush=True)
        return bool(ok)

    def send_prefs(prefs: dict[str, Any]) -> str:
        return ctx.rpc_call(2, pack_avc1(prefs), 3000).hex()

    def boot_window() -> tuple[list[str], list[str], list[str]]:
        lines = all_lines()
        starts = [i for i, l in enumerate(lines) if "av_boot: start" in l]
        if not starts:
            return [], [], []
        s = starts[-1]
        h = next((i for i in range(s + 1, len(lines)) if "av_boot: handoff" in lines[i]), None)
        if h is None:
            return [lines[s]], [], lines[s + 1:]
        return [lines[s]], [lines[h]], lines[s + 1:h]

    orig: dict[str, Any] = {}
    held = False
    seq_state = ROOT / "bridge" / "out" / ".push_sequence.json"
    try:
        health = q20.http_json(ctx.base, "/api/health")
        device = q20.http_json(ctx.base, "/api/device")
        check("webui_online_version_2_6",
              health.get("ok") is True and q20.version_matches(health.get("version"), "2.6"),
              health)
        check("device_app_2_6_online",
              q20.version_matches(device.get("app_version"), "2.6")
              and device.get("online") is True
              and int(device.get("crash_count") or 0) == 0,
              {k: device.get(k) for k in ("app_version", "boot_id", "crash_count", "online")})

        orig_raw = q20.http_json(ctx.base, "/api/prefs")["prefs"]
        orig_raw.pop("accent_name", None)
        orig = dict(orig_raw)
        results["orig_prefs"] = orig
        user_brightness = int(orig.get("brightness", 100))
        test_prefs = dict(orig)
        test_prefs.update({
            "brightness": 100,
            "dnd": True,
            "reduce_motion": False,
            "aod_enabled": False,
            "sound_on": False,
            "accent_theme": 0,
        })

        # ---- 1. Normal official restart: ZERO SWEEP boot logs ----
        boot_before = str(device.get("boot_id"))
        restart1 = q21.run_restart(ctx.workspace, ctx.project, ctx.device_id)
        check("official_restart_normal_ok", bool(restart1["ok"]), restart1)
        dev1 = q21.wait_device_online(ctx.base, timeout_s=120.0, boot_before=boot_before)
        time.sleep(1.2)
        starts, handoffs, window = boot_window()
        forbidden = [l for l in window if any(k in l for k in (
            "av_audio: tone=", "mosaico_audio:", "ES8311",
            "av_hw: haptic pulse", "av_hw: brightness=", "co5300_spi: set brightness"))]
        check("boot_normal_tick_30_logs",
              any("av_boot: start tick=0 mode=normal" in l for l in starts)
              and any("av_boot: handoff tick=30 elapsed=30 mode=normal reason=handoff" in l
                      for l in handoffs),
              {"starts": starts, "handoffs": handoffs})
        # A silent boot window legitimately has zero non-boot log lines; the
        # assertion is that nothing audio/haptic/brightness is emitted between
        # av_boot: start and handoff.
        check("boot_window_silent_no_brightness_haptic_audio",
              not forbidden and bool(handoffs),
              {"window_lines": len(window), "forbidden": forbidden,
               "sample": [l for l in window if "av_" in l or "swipe_cache" in l][:10]})
        f_boot, _rgb_boot = ctx.shot("boot_after_handoff_main.png")
        check("boot_handoff_screen_is_main",
              f_boot.get("topbar_mode") in ("demo", "live", "stale")
              and int(f_boot.get("chevron_px") or 0) < 5,
              {k: f_boot.get(k) for k in ("topbar_mode", "chevron_px")})
        results["boot_normal"] = {
            "boot_before": boot_before, "boot_after": str(dev1.get("boot_id")),
            "starts": starts, "handoffs": handoffs, "window": window,
        }

        # ---- 2. reduce_motion restart: static plate -> hard cut tick 12 ----
        r_rm = send_prefs({**test_prefs, "reduce_motion": True})
        time.sleep(0.5)
        boot_before2 = str(dev1.get("boot_id"))
        restart2 = q21.run_restart(ctx.workspace, ctx.project, ctx.device_id)
        dev2 = q21.wait_device_online(ctx.base, timeout_s=120.0, boot_before=boot_before2)
        time.sleep(1.0)
        starts2, handoffs2, window2 = boot_window()
        check("boot_reduce_motion_tick_12_logs",
              r_rm == "00"
              and any("av_boot: start tick=0 mode=reduce_motion" in l for l in starts2)
              and any("av_boot: handoff tick=12 elapsed=12 mode=reduce_motion reason=handoff" in l
                      for l in handoffs2),
              {"prefs_resp": r_rm, "starts": starts2, "handoffs": handoffs2, "window": window2[:8]})
        results["boot_reduce_motion"] = {"starts": starts2, "handoffs": handoffs2}
        ctx.shot("boot_reduce_motion_after.png")

        r_test = send_prefs(test_prefs)
        time.sleep(0.5)
        check("test_prefs_applied", r_test == "00", r_test)

        # ---- 3. Controlled LIVE/STALE standby screenshots ----
        ctx.hold_push_service("v2.26 boot/standby device verification")
        held = True
        try:
            state_seq = int(json.loads(seq_state.read_text(encoding="utf-8"))["sequence"])
        except Exception:
            state_seq = 0
        now = int(time.time())
        base_seq = max(state_seq, now) + 20
        results["sequence_base"] = base_seq
        seq = [base_seq]

        def push_live(sod: int) -> str:
            seq[0] += 1
            snap = ctx.snapshot()
            pkt = pack_snapshot(snap, sequence=seq[0], observed_unix=int(time.time()),
                                local_second_of_day=sod)
            resp = ctx.rpc_call(1, pkt, 3000)
            return resp.hex()

        q20.ensure_main_lens0(ctx, "standby_start_main.png")
        resp = push_live(20 * 3600 + 25 * 60)
        check("inject_live_day_packet", resp == "00", resp)

        # MAIN -> HUB -> SYSTEM -> power row + => AOD (LITE manual preview)
        ctx.swipe(240, 120, 240, 360)
        ctx.tap(128, 371)
        m = mark_ts()
        ctx.tap(360, 271)
        time.sleep(0.6)
        push_live(20 * 3600 + 25 * 60)
        time.sleep(0.4)
        f_lite, rgb_lite = ctx.shot("standby_live_lite_day.png")
        lite_new = [l for _t, l in current_boot_lines() if _t > m]
        check("manual_lite_day_enter_brightness_20",
              any("av_standby: enter mode=lite auto=0" in l for l in lite_new)
              and any("av_hw: brightness=20 applied" in l for l in lite_new),
              [l for l in lite_new if "av_standby" in l or "brightness=" in l][-6:])
        ink_lite = nonblack(rgb_lite)
        check("manual_lite_day_frame",
              1200 < ink_lite < 20000 and signal_pixels(rgb_lite) > 15
              and dnd_ink(rgb_lite) < 8,
              {"ink": ink_lite, "signal": signal_pixels(rgb_lite),
               "dnd_ink": dnd_ink(rgb_lite)})

        # night LIVE on LITE: DND glyph + brightness 15
        m = mark_ts()
        resp = push_live(23 * 3600)
        check("inject_live_night_packet", resp == "00", resp)
        time.sleep(0.6)
        f_ln, rgb_ln = ctx.shot("standby_live_lite_night.png")
        night_new = [l for _t, l in current_boot_lines() if _t > m]
        check("manual_lite_night_glyph_brightness_15",
              any("av_hw: brightness=15 applied" in l for l in night_new)
              and dnd_ink(rgb_ln) >= 8 and signal_pixels(rgb_ln) > 15,
              {"brightness_logs": [l for l in night_new if "brightness=" in l][-3:],
               "dnd_ink": dnd_ink(rgb_ln), "signal": signal_pixels(rgb_ln)})

        # swipe right on power row: LITE -> FULL (DIM) night brightness 20
        m = mark_ts()
        ctx.swipe(180, 271, 360, 271)
        time.sleep(0.5)
        push_live(23 * 3600)
        time.sleep(0.4)
        f_fn, rgb_fn = ctx.shot("standby_live_full_night.png")
        full_new = [l for _t, l in current_boot_lines() if _t > m]
        ink_full_night = nonblack(rgb_fn)
        check("manual_full_night_glyph_brightness_20",
              any("av_standby: enter mode=full auto=0" in l for l in full_new)
              and any("av_hw: brightness=20 applied" in l for l in full_new)
              and ink_full_night > ink_lite and dnd_ink(rgb_fn) >= 8,
              {"ink": ink_full_night, "lite_ink": ink_lite, "dnd_ink": dnd_ink(rgb_fn),
               "logs": [l for l in full_new if "av_standby" in l or "brightness=" in l][-5:]})

        # day FULL: brightness 30, no glyph, secondary rows visible
        m = mark_ts()
        push_live(20 * 3600 + 25 * 60)
        time.sleep(0.5)
        f_fd, rgb_fd = ctx.shot("standby_live_full_day.png")
        day_new = [l for _t, l in current_boot_lines() if _t > m]
        ink_full_day = nonblack(rgb_fd)
        check("manual_full_day_brightness_30_no_glyph",
              any("av_hw: brightness=30 applied" in l for l in day_new)
              and ink_full_day >= ink_full_night - 200 and dnd_ink(rgb_fd) < 8,
              {"ink": ink_full_day, "dnd_ink": dnd_ink(rgb_fd),
               "logs": [l for l in day_new if "brightness=" in l][-3:]})

        # swipe right: FULL -> SLEEP; one black frame, brightness 0
        m = mark_ts()
        ctx.swipe(180, 271, 360, 271)
        time.sleep(0.8)
        f_sl, rgb_sl = ctx.shot("standby_sleep.png")
        sleep_lines = [l for t, l in current_boot_lines() if t > m]
        sleep_frames_1 = len([l for l in sleep_lines if "av_standby: frame mode=sleep" in l])
        check("manual_sleep_black_brightness_0_one_frame",
              nonblack(rgb_sl) == 0
              and any("av_standby: enter mode=sleep auto=0" in l for l in sleep_lines)
              and any("av_hw: brightness=0 applied" in l for l in sleep_lines)
              and sleep_frames_1 == 1,
              {"ink": nonblack(rgb_sl), "frames": sleep_frames_1,
               "logs": [l for l in sleep_lines if "av_standby" in l or "brightness=" in l][-6:]})
        # data + time while asleep must not submit more sleep frames
        push_live(20 * 3600 + 40 * 60)
        time.sleep(1.6)
        sleep_lines2 = [l for t, l in current_boot_lines() if t > m]
        sleep_frames_2 = len([l for l in sleep_lines2 if "av_standby: frame mode=sleep" in l])
        check("sleep_zero_additional_frames_while_data_arrives",
              sleep_frames_2 == sleep_frames_1,
              {"frames_before": sleep_frames_1, "frames_after": sleep_frames_2})

        # injected AI-key TAP wakes SLEEP, consumed (stays SYSTEM), no haptic/audio
        m = mark_ts()
        ctx.voice_cmd(4)
        time.sleep(0.9)
        wake_lines = [l for t, l in current_boot_lines() if t > m]
        f_wk, rgb_wk = ctx.shot("standby_ai_wake_system.png")
        wake_bad = [l for l in wake_lines if any(k in l for k in (
            "av_hw: haptic pulse", "av_audio: tone=", "mosaico_audio:", "ES8311"))]
        check("ai_tap_wakes_sleep_consumed_silent_brightness_restored",
              any("av_standby: wake" in l for l in wake_lines)
              and any(f"av_hw: brightness={user_brightness} applied" in l for l in wake_lines)
              and nonblack(rgb_wk) > 30000 and not wake_bad,
              {"bad": wake_bad, "ink": nonblack(rgb_wk),
               "logs": [l for l in wake_lines if "av_standby" in l or "brightness=" in l][-5:]})

        # ---- 4. STALE manual FULL (push service held; no packets for 18 s) ----
        ctx.tap(40, 53)
        ctx.tap(40, 53)
        ctx.swipe(240, 120, 240, 360)
        ctx.tap(128, 371)
        ctx.tap(360, 271)  # AOD
        ctx.swipe(180, 271, 360, 271)  # FULL
        push_live(20 * 3600 + 25 * 60)
        time.sleep(17.5)
        f_st, rgb_st = ctx.shot("standby_stale_full.png")
        ink_stale = nonblack(rgb_st)
        check("manual_full_stale_after_timeout",
              1200 < ink_stale < 22000 and signal_pixels(rgb_st) < 40,
              {"ink": ink_stale, "signal": signal_pixels(rgb_st), "cyan": cyan_pixels(rgb_st)})

        # ---- 5. Automatic idle 60 s -> DIM with stale data; touch wake ----
        # Return to MAIN -> wake ACTIVE cleanly via back + power-row tap if needed.
        ctx.swipe(180, 271, 360, 271)  # FULL -> SLEEP
        time.sleep(0.5)
        ctx.tap(240, 240)              # wake to SYSTEM preview page
        time.sleep(0.5)
        ctx.tap(40, 53)
        ctx.tap(40, 53)
        m = mark_ts()
        push_live(20 * 3600 + 25 * 60)
        # Poll the retained log while waiting idle so the 32 KB device log
        # ring cannot drop the auto-DIM entry lines; log reads are not input.
        auto_lines: list[str] = []
        seen: set[str] = set()
        wait_start = time.time()
        while time.time() - wait_start < 66.0:
            time.sleep(5.0)
            for t, l in current_boot_lines():
                if t > m and l not in seen:
                    seen.add(l)
                    auto_lines.append(l)
        f_ad, rgb_ad = ctx.shot("standby_auto_dim_stale.png")
        ink_auto = nonblack(rgb_ad)
        check("auto_idle_60s_enters_dim",
              any("av_standby: enter mode=full auto=1" in l for l in auto_lines)
              and any("av_hw: brightness=30 applied" in l for l in auto_lines)
              and 1200 < ink_auto < 22000,
              {"ink": ink_auto,
               "logs": [l for l in auto_lines if "av_standby" in l or "brightness=" in l][-8:]})
        m2 = mark_ts()
        ctx.tap(240, 240)
        time.sleep(0.9)
        wake2 = [l for t, l in current_boot_lines() if t > m2]
        f_aw, rgb_aw = ctx.shot("standby_auto_wake_main.png")
        check("auto_dim_touch_wakes_active_restores_brightness",
              any("av_standby: wake" in l for l in wake2)
              and any(f"av_hw: brightness={user_brightness} applied" in l for l in wake2)
              and nonblack(rgb_aw) > 30000,
              {"ink": nonblack(rgb_aw),
               "logs": [l for l in wake2 if "av_standby" in l or "brightness=" in l][-5:]})
        results["auto_dim_wait_s"] = 66.0

        # ---- restore prefs, release push service, advance sequence state ----
        r_restore = send_prefs(orig)
        time.sleep(0.5)
        after_prefs = q20.http_json(ctx.base, "/api/prefs")["prefs"]
        after_prefs.pop("accent_name", None)
        check("restored_orig_prefs",
              r_restore == "00" and after_prefs == orig,
              {"resp": r_restore, "readback": after_prefs})
        write_sequence_state(seq_state, seq[0] + 20)
        ctx.release_push_service()
        held = False
        time.sleep(4.0)
        device_end = q20.http_json(ctx.base, "/api/device")
        check("device_end_online_crash0",
              device_end.get("online") is True and int(device_end.get("crash_count") or 0) == 0
              and q20.version_matches(device_end.get("app_version"), "2.6"),
              {k: device_end.get(k) for k in ("app_version", "boot_id", "crash_count", "online")})
        results["device_end"] = device_end
        try:
            results["push_log_tail"] = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f"Get-Content '{ROOT / 'bridge' / 'out' / 'push_service.log'}' -Tail 4 -Encoding UTF8"],
                capture_output=True, timeout=20).stdout.decode("utf-8", errors="replace").strip()
        except Exception as exc:  # noqa: BLE001
            results["push_log_tail"] = f"error: {exc}"
        check("push_service_resumed",
              "sent=ok" in str(results.get("push_log_tail", "")),
              results.get("push_log_tail", "")[-300:])
    except Exception as exc:  # noqa: BLE001
        check("device_runner_exception", False, repr(exc))
        try:
            if orig:
                send_prefs(orig)
        except Exception:
            pass
    finally:
        if held:
            try:
                ctx.release_push_service()
            except Exception:
                pass
    ok = all(checks.values()) and bool(checks)
    results["ok"] = ok
    results["passed"] = sum(1 for v in checks.values() if v)
    results["total"] = len(checks)
    (OUT / "boot_standby_device_check.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"BOOT_STANDBY_DEVICE_CHECK ok={ok} {results['passed']}/{results['total']}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
