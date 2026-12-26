"""Device verification for v2.6 DND quiet-hours gating + sound synth + haptic scaling (restores current prefs)."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\Mosaico\token_dial")
WS = Path(r"D:\Mosaico\agent_vane_ws")
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "bridge"))
import qa_v20 as q20  # noqa: E402
from av_bridge.push_device import pack_snapshot  # noqa: E402
from av_bridge.push_service import write_sequence_state  # noqa: E402
from av_bridge.webui import pack_avc1  # noqa: E402

OUT = ROOT / "evidence" / "firmware" / "v2.6" / "device"
OUT.mkdir(parents=True, exist_ok=True)
DEVICE_ID = "4553502d49524953010030eda0f4609e"
TS_RE = re.compile(r"^[IWE] \((\d+)\) ")


def device_lines() -> list[tuple[int, str]]:
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "mosaico.py", "iris", "logs", "--snapshot",
         "--project", "projects/token_dial", "--device-id", DEVICE_ID],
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


def mark_ts() -> int:
    lines = device_lines()
    return lines[-1][0] if lines else -1


def since(ts: int) -> list[str]:
    return [line for t, line in device_lines() if t > ts]


def send_prefs(ctx, prefs: dict) -> str:
    return ctx.rpc_call(2, pack_avc1(prefs), 3000).hex()


def main() -> int:
    ns = argparse.Namespace(base="http://127.0.0.1:8791", out=str(OUT),
                            bridge_out=str(ROOT / "bridge" / "out"), workspace=str(WS),
                            project="projects/token_dial", device_id=DEVICE_ID)
    ctx = q20.QaContext(ns)
    prefs = q20.http_json(ctx.base, "/api/prefs")["prefs"]
    prefs.pop("accent_name", None)
    orig = dict(prefs)
    print("orig prefs:", json.dumps(orig, sort_keys=True))
    snap = ctx.snapshot()
    seq_state = ROOT / "bridge" / "out" / ".push_sequence.json"

    held = False
    checks: dict[str, bool] = {}
    try:
        ctx.hold_push_service("v2.6 DND/sound device test")
        held = True
        try:
            state_seq = int(json.loads(seq_state.read_text(encoding="utf-8"))["sequence"])
        except Exception:
            state_seq = 0
        now = int(time.time())
        base_seq = max(state_seq, now) + 5
        print("held; state_seq", state_seq, "now", now, "base_seq", base_seq)

        # ---- quiet hours: 23:00 local, dnd=True ----
        quiet_pkt = pack_snapshot(snap, sequence=base_seq + 1,
                                  observed_unix=now, local_second_of_day=23 * 3600)
        res = ctx.rpc_call(1, quiet_pkt, 3000)
        print("quiet packet resp:", res.hex())
        checks["quiet_packet_accepted"] = res == b"\x00"
        time.sleep(0.5)

        # haptics strength 1 -> 0 (would pulse 52 ms=80 if audible/allowed)
        mark = mark_ts()
        prefs["dnd"] = True
        prefs["haptics_on"] = True
        prefs["haptics_strength"] = 0
        prefs["sound_on"] = False
        prefs["sound_tone"] = 0
        prefs["sound_volume"] = 35
        r_hap = send_prefs(ctx, prefs)
        print("quiet set haptics LIGHT:", r_hap)
        time.sleep(0.6)
        # sound on in quiet hours (would play relay if allowed)
        prefs["sound_on"] = True
        r_snd = send_prefs(ctx, prefs)
        print("quiet set sound relay:", r_snd)
        time.sleep(0.9)
        quiet_new = since(mark)
        quiet_haptic = [l for l in quiet_new if "av_hw: haptic pulse" in l]
        quiet_audio = [l for l in quiet_new if "av_audio: tone=" in l
                       or "mosaico_audio:" in l or "ES8311: Work" in l]
        print("quiet new haptic pulses:", len(quiet_haptic), "audio events:", len(quiet_audio))
        for l in quiet_new:
            if any(k in l for k in ("av_hw:", "av_audio:", "mosaico_audio:", "ES8311:")):
                print("  Q", l[:220])
        checks["quiet_rejected_prefs"] = r_hap == "00" and r_snd == "00"
        checks["quiet_suppressed_haptics"] = len(quiet_haptic) == 0
        checks["quiet_suppressed_sound"] = len(quiet_audio) == 0

        # ---- quiet hours but dnd=False: outputs allowed again ----
        mark = mark_ts()
        prefs["dnd"] = False
        prefs["haptics_strength"] = 1      # 0 -> 1 preview => 80
        prefs["sound_on"] = False          # stop any chime; state stays quiet-time
        r_dnd = send_prefs(ctx, prefs)
        print("quiet set dnd off + haptics STANDARD:", r_dnd)
        time.sleep(0.6)
        quiet_dnd_new = since(mark)
        quiet_dnd_haptic = [l for l in quiet_dnd_new if "av_hw: haptic pulse" in l]
        print("quiet dnd=off haptic pulses:", quiet_dnd_haptic)
        checks["quiet_dnd_off_allows_haptics"] = (
            r_dnd == "00"
            and any("strength=80 ms=80" in l for l in quiet_dnd_haptic)
            and not any("av_audio: tone=" in l for l in quiet_dnd_new)
        )

        # ---- daytime 16:00 local, dnd=True: outputs allowed ----
        day_pkt = pack_snapshot(snap, sequence=base_seq + 2,
                                observed_unix=now + 1, local_second_of_day=16 * 3600)
        res2 = ctx.rpc_call(1, day_pkt, 3000)
        print("day packet resp:", res2.hex())
        checks["day_packet_accepted"] = res2 == b"\x00"
        time.sleep(0.5)
        mark = mark_ts()
        day_clean = dict(orig)
        day_clean.update({"dnd": True, "haptics_on": True, "haptics_strength": 0,
                          "sound_on": False, "sound_tone": 1, "sound_volume": 55})
        r1 = send_prefs(ctx, day_clean)   # 1 -> 0 => pulse 52
        print("day set haptics LIGHT:", r1)
        time.sleep(0.6)
        day_std = dict(day_clean)
        day_std["haptics_strength"] = 1  # 0 -> 1 => pulse 80
        r2 = send_prefs(ctx, day_std)
        print("day set haptics STANDARD:", r2)
        time.sleep(0.6)
        day_sound = dict(day_std)
        day_sound["sound_on"] = True     # soft vol 55 chime
        r3 = send_prefs(ctx, day_sound)
        print("day set sound soft 55:", r3)
        time.sleep(1.2)
        day_new = since(mark)
        haptic_lines = [l for l in day_new if "av_hw: haptic pulse" in l]
        audio_lines = [l for l in day_new if "av_audio: tone=" in l
                       or "mosaico_audio:" in l]
        print("day haptic pulses:")
        for l in haptic_lines:
            print("  H", l[:220])
        print("day audio lines:")
        for l in audio_lines:
            print("  A", l[:220])
        checks["day_lights_scaled"] = any("strength=52 ms=80" in l for l in haptic_lines)
        checks["day_standard_full"] = any("strength=80 ms=80" in l for l in haptic_lines)
        checks["day_soft_audio"] = (
            any("tone=soft vol=55 frames=2688" in l for l in audio_lines)
            and any("Non-silent PCM submitted to ES8311" in l for l in audio_lines)
            and any("tone=stopped" in l for l in audio_lines)
        )

        # ---- restore orig prefs and sequence state before releasing push ----
        r_restore = send_prefs(ctx, orig)
        print("restore prefs:", r_restore, "checks:", checks)
        time.sleep(0.5)
        write_sequence_state(seq_state, base_seq + 2)
        print("sequence state advanced to", base_seq + 2)
    finally:
        if held:
            ctx.release_push_service()
            time.sleep(6.0)
            try:
                log_tail = subprocess.run(
                    ["powershell", "-NoProfile", "-Command",
                     "Get-Content 'D:\\Mosaico\\token_dial\\bridge\\out\\push_service.log' -Tail 4 -Encoding UTF8"],
                    capture_output=True, timeout=20).stdout.decode("utf-8", errors="replace")
                print("push log tail:\n" + log_tail.strip())
                checks["push_resumed_ok"] = "sent=ok" in log_tail
            except Exception as exc:
                print("push log check error", exc)

    ok = bool(checks) and all(checks.values())
    print("checks:", json.dumps(checks, sort_keys=True))
    print("ok", ok)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
