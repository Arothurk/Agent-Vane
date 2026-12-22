# Token Dial v0.6 · D7 Hardware & Build Preflight (`evidence/polish-v0.6/hw/`)

Static, read-only preflight for the v0.6 hardware/build contract. No firmware,
build directory, simulator, tool or device was modified or exercised from here.

| File | Purpose |
| --- | --- |
| `report.md` | Full findings and recommendations (Chinese with English identifiers): build dependencies, ESP-Iris RPC, haptics, IMU, unwired hardware, risks, current preflight result. |
| `static_preflight.py` | Runnable static checker. Writes `preflight.json` + `preflight.log` and exits 0 on pass / 1 on failure. `--strict` also fails on warnings. |
| `preflight.json` | Machine-readable check results and captured facts (sample 64B packet hex/base64, offsets, build metadata). |
| `preflight.log` | Human-readable run log. |

Run:

```powershell
cd D:\Mosaico\token_dial\evidence\polish-v0.6\hw
python static_preflight.py
# after the main agent rebuilds the Iris wrapper, re-run to verify the esp_iris include path:
python static_preflight.py
# optionally fail on warnings:
python static_preflight.py --strict
```

Default paths: workspace `D:\Mosaico\agent_vane_ws`, project `projects/token_dial`,
wrapper build auto-detected under `.codex-runs/mosaico/raylib-iris/*/project/build/`.
Override with `--workspace`, `--project`, `--wrapper-build`, `--output`, `--log`.
