"""v2.5 brightness stress: 120 rapid AVC1 SET_PREFS brightness toggles.

Restores the original prefs snapshot (including the user's brightness) after
the burst and reports the readback. Run after v2.5 install; save device logs
with official `mosaico.py iris logs --snapshot`.
"""
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, r"D:\Mosaico\token_dial\bridge")
from av_bridge.gateway_raw_rpc import GatewayRawRpc
from av_bridge.webui import pack_avc1

with urllib.request.urlopen("http://127.0.0.1:8791/api/prefs", timeout=10) as r:
    prefs = json.loads(r.read())["prefs"]
prefs.pop("accent_name", None)
orig = dict(prefs)
orig_brightness = orig["brightness"]
rpc = GatewayRawRpc(
    workspace=Path(r"D:\Mosaico\agent_vane_ws"),
    project="projects/token_dial",
    python=sys.executable,
    device_id="4553502d49524953010030eda0f4609e",
)
ok = 0
err = None
t0 = time.time()
values = [60, 80]
for i in range(120):
    prefs["brightness"] = values[i % 2]
    try:
        r = rpc.call(0x2001, 2, pack_avc1(prefs), 3000)
        raw = r if isinstance(r, (bytes, bytearray)) else (
            bytes.fromhex(r.get("payload_hex", "")) if isinstance(r, dict) else b""
        )
        if raw and raw[0] == 0:
            ok += 1
        else:
            err = f"resp {type(r)} {str(r)[:80]}"
            break
    except Exception as e:
        err = f"{type(e).__name__}: {e}"
        break
    time.sleep(0.02)
print("ok", ok, "err", err, "elapsed", round(time.time() - t0, 2),
      "orig_brightness", orig_brightness)

restore_ok = False
try:
    rr = rpc.call(0x2001, 2, pack_avc1(orig), 3000)
    raw = rr if isinstance(rr, (bytes, bytearray)) else (
        bytes.fromhex(rr.get("payload_hex", "")) if isinstance(rr, dict) else b""
    )
    restore_ok = bool(raw and raw[0] == 0)
except Exception as e:
    print("restore send err", e)
time.sleep(0.6)
with urllib.request.urlopen("http://127.0.0.1:8791/api/prefs", timeout=10) as r:
    after = json.loads(r.read())["prefs"]
after.pop("accent_name", None)
print("restore_ok", restore_ok, "brightness_after", after.get("brightness"),
      "prefs_match", after == orig)
