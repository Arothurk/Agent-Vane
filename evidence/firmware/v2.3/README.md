# Token Dial v2.3 证据索引

设备 `4553502d49524953010030eda0f4609e` · app `2.3.0` · 最终 boot `3470670065237014461` · `crash_count=0`
WebUI 2.3（`127.0.0.1:8791`）

## 构建与安装

| 项 | 值 |
| --- | --- |
| 构建命令 | `python -X utf8 mosaico.py game build --project projects/token_dial --target iris` |
| 构建结果 | exit 0，warnings 1，firmware 2.52 MiB（`build/iris-build-v2.3-final.log`） |
| Bundle | `build/token_dial-system-update.irisfw` 1,559,221 B，SHA-256 `DD44F86FC0A93BFE15A10B26D5DFE69F605D8CCD1A666BD3314C8465A348AC98` |
| `ota_0.bin`（bundle 内组件） | 2,643,600 B，SHA-256 `FBC4A1351FD3426C6B695D49CDCBEE3844369896DE24C02B283BA38C33070465` |
| ELF（构建产物，不入库） | 16,858,400 B，SHA-256 `88ACE51480AEFE8E30E4207065177DD364B5D30C34A68C86FA9FC8354B738E0D` |
| 安装 | `install-final.json`（官方 `iris system-update`，ok=true，op `33e430a4-c21b-423b-b40d-3ffb2ee90c44`，healthy=true，release `2.3.0`） |
| Boot 链 | install 后 `233524221112801572` → `qa_v21` 官方重启后 `3470670065237014461` |
| 最终状态 | `final/device-status-final.json`：app 2.3.0，online true，crash 0，firmware sha256 `88ace514…` |

说明：v2.3 首次安装（`14556810382016328681`）暴露了 board haptic hook 初始化失败；
应用层回退修复后重新构建并再次安装；两次构建产物的最终 bundle 与当前源码一致（重新构建校验 hash 相同）。

## 真机 QA

- `final/qa_v20.json` / `qa_v20-console.log`：**20/20 PASS**（2026-12-25 14:16:49→14:19:36 +08）。
  覆盖 LIVE 主屏、左右滑动（5H 94 / WK 17 / 30D 47）、PULSE/AGENTS、STALE 保留与恢复、
  语音采集（bytes=42112，peak 8722 = -11.5 dBFS，rms 657.3，clipped=0，+24 dB）与叠加层自动隐藏。
- `final/qa_v21.json` / `qa_v21-console.log`：**8/8 PASS**（14:19:44→14:20:42 +08）。
  官方重启 `233524221112801572 → 3470670065237014461`；重启后离线显示 NVS STALE 94%，恢复 LIVE。
- 硬件反馈测试：`device/verify_hw_feedback.py`（官方手势 + 官方日志）→
  `device/hw_feedback_check.json` **14/14 PASS**；控制台 `device/hw_feedback_console.log`。
  - 启动：`haptic=ready (ledc ch=1)`、`brightness=80 applied`
  - HAPTICS 切换：`strength=50 ms=80 ticks=3`（LIGHT）与 `strength=80 ms=80 ticks=3`（STANDARD）
  - 关闭触觉时不产生脉冲；重新打开按当前强度预览
  - DISPLAY 亮度 +：`set brightness to 90% (hardware value: 229)`、`brightness=90 applied`；
    亮度 −：回到 80%（硬件值 204）
- 设备日志（最终 boot，已裁剪）：
  - `device/cache_logs.txt`：`swipe_cache=ready bytes=1382400`；拖动
    `frames=4 avg_us=7815–8490 max_us=7949–9016 cached=4 fallback=0`；normal 5 s 窗口 avg 11.4–18.1 ms。
  - `device/perf_timing.txt`：最终 boot 完整 `av_perf` 行。
  - `device/av_hw_logs.txt`：最终 boot LEDC / CO5300 亮度 / 触觉日志。
  - `device/hw_feedback_logs.txt`：按测试步骤整理的 `av_hw` / 亮度日志；`device/hw_*.png` 为对应设备截图。

## 主机验证

- `build/verify_firmware-final.log` / `build/verify/`：**9/9 PASS**（model_test 338 checks；
  host_sim 120 帧；gesture replay tap `4270293c874e` / swipe_right `dd79fa56cf84` / swipe_left `acefefe4529d`）。
- `build/verify_v06_contracts-final.log` / `build/contracts/`：`--strict --skip-ui-assets` **22/22 PASS**。
- `build/verify_ui_assets-final.log` / `build/ui_assets/`：exit 0，**errors=0，warnings=5**。
- `build/bridge-tests-final.log`：`python -X utf8 -m unittest discover -s tests` → **313 tests OK**。
- `build/swipe_cache_host_measure.log`：normal cold 0.4989 ms；pointer-down 0.015 ms；
  drag 0.015–0.017 ms（primitive=0，clear=0）；settle 0.004–0.019 ms（含一帧 0.515 ms 矢量刷新）。
- `qa_v20.py --self-test` 24/24；`qa_v21.py --self-test` 10/10。

## 文档与设计

- 说明：`docs/polish-v2.3.md`（含根因、设置项真实状态审计、验证、边界）
- 预览：`design/polish-v2.3/`（18 张最终屏、11 张放大、WebUI 侧栏截图 `webui_local_console.png`）
- 发布记录：`evidence/release/v2.3-instrument-hwfix.json`

## 复现命令（注意环境）

```powershell
# 构建/主机 sim 需要 ESP-IDF 与主机编译器环境
$env:IDF_PATH='D:\Mosaico\esp-idf'
$env:IDF_TOOLS_PATH='D:\Mosaico\esp-idf-tools'
$env:IDF_PYTHON_ENV_PATH='D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env'
$env:CC='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd'
$env:Path='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin;D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts;D:\Mosaico\esp-idf\tools;' + $env:Path

cd D:\Mosaico\agent_vane_ws
python -X utf8 mosaico.py game build --project projects/token_dial --target iris

cd D:\Mosaico\token_dial
python -X utf8 tools\verify_firmware.py --out evidence\firmware\v2.3\build\verify
python -X utf8 tools\qa_v20.py --out evidence\firmware\v2.3\final
python -X utf8 tools\qa_v21.py --out evidence\firmware\v2.3\final
```

## 边界

- 设备日志证明 LEDC duty 更新与 CO5300 `0x51` 命令已下发；物理振动强弱与面板视觉亮度仍需用户体感确认。
- 设置项中 SOUND、DND、AOD、PAIR DEVICE 等仍为偏好保存/UI 演示，详见 `docs/polish-v2.3.md` §2。
- Host 毫秒为相对测量，不是设备绝对 FPS；设备绝对帧率未用仪表测量。
- 物理 AI 键、真实声学→ASR、Windows 注销/登录自启、BURN/ETA 估算同前版边界。
