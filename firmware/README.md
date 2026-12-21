# Token Dial 固件 v0.3「Crisp Instrument」（Agent Vane）

> 本目录是 `D:\Mosaico\agent_vane_ws\projects\token_dial` 的源码快照（独立官方 Vibe 工作区）。
> 设备已安装 **Token Dial `0.3.0`**（Vibe Mode `0.5.1`）。当前仍为演示固件（`demo=true`），非量产。

## v0.3 能力

- **480×480 / 30 Hz Raylib Lite**；默认 `CLAUDE CODE / NORMAL / 64% / CRUISE`，顶栏 `TOKEN DIAL // 01` + `● DEMO`。
- **真实 OFL 抗锯齿字形**：Rajdhani SemiBold/Bold + JetBrains Mono Medium，32 组字号、103 字形（ASCII + `· – — → ← ≈ ● •`），由 `tools/build_firmware_fonts.py` 离线光栅化为内嵌 alpha 蒙版；1:1 像素渲染，支持 `→ ≈ ●`。
- **解析 AA 矢量图元**：`av_draw.c`（SDF 覆盖率 + alpha 混合）绘制 300° 主环、刻度、圆头信号帽、胶囊状态章、斜纹、虚线珠链、圆角矩形。
- **主屏状态**：NORMAL / PACE / WARN80 / CRIT95 / OVER / STALE / OFFLINE / UNPAIRED / DEMO；WARN/CRIT 斜纹+副文、OVER 满环斜纹、STALE/OFFLINE 虚线环与 dim、UNPAIRED 配对提示。
- **动效**：切换 phase/provider 时弧长与信号帽在 8 tick（约 267ms）内 cubic ease-out 过渡；`RESET` 倒计时每秒递减（runtime 衍生，不改模型）。
- **功能屏**：
  - **PULSE**（长按 ≥18 tick / 主屏上滑）：provider、64% Hero、5H/WK 窗口卡片（进度条、剩余%、重置时刻）。
  - **COMMAND DECK Hub**（主屏下滑）：6 行 `DISPLAY / SOUND / HAPTICS / FOCUS / SYSTEM / PAIR DEVICE`，`tap` 移动选中行，上滑或长按返回。
  - 手势：主屏 tap 切 phase；左右滑切 provider；上滑/长按进 PULSE；下滑进 HUB。
- 三来源样例表：`CLAUDE CODE` / `CODEX` / `OPENCODE`（数据在 `components/app_game/app_game.c` 静态表）。

## 目录

```text
firmware/token_dial/
├─ POLISH_V0.3.md                      v0.3 打磨契约、模块契约与验收
├─ IMPLEMENTATION.md                    早期实现契约
├─ components/app_game/                 纯 C 状态模型（3 provider × 7 phase 样例表）+ tests/test_app_game.c
├─ components/app_game_runtime/
│  ├─ app_game_runtime.c                ABI 胶水、屏幕状态机、手势、倒计时
│  ├─ av_font.[ch] + av_font_data_*.c   OFL 抗锯齿字形渲染与数据（display/bold/mono）
│  ├─ av_draw.[ch]                      解析 AA 矢量图元
│  ├─ av_theme.h                        颜色/几何 token
│  ├─ av_main_screen.c                  主盘渲染 + 弧过渡动画
│  └─ av_secondary.c                    PULSE 与 COMMAND DECK Hub
├─ main/、CMakeLists.txt、game.sim.json、partitions.csv、sdkconfig*  官方工程配置
└─ tools/quality/                       模板质量配置
```

## 复现与验证

```powershell
$env:IDF_PATH='D:\Mosaico\esp-idf'; $env:IDF_TOOLS_PATH='D:\Mosaico\esp-idf-tools'
$env:PATH='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin;D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts;' + $env:PATH
python -X utf8 mosaico.py game sim --project projects/token_dial --headless --frames 120
python -X utf8 mosaico.py game build --project projects/token_dial --target iris
python D:\Mosaico\token_dial\tools\build_firmware_fonts.py     # 可选：重生成字形数据（会重写 av_font_data_*.c）
```

QA：`python D:\Mosaico\token_dial\tools\qa_v03.py --device --host --features v03 --replay all --tag final`
（需要设备连接与 Vibe Mode/Iris；设备端使用官方 `mosaico.py` + ESP-Iris `ctl`，含 raw pointer 真机长按；自动清理 Gateway）。
`verify_firmware.py` 仍可复跑模型/主机契约检查（注意其 `build_artifact` 指向 v0.1 evidence 目录）。

## v0.3 已验证证据（2026-12-22）

- 构建：`evidence/firmware/v0.3/build/token_dial-system-update.irisfw` 846,370 B，
  SHA-256 `2465470b19360b5b2d86da7b9e99f5a080fb65fc465854db63942703ad03f15b`；固件 1.47 MiB，0 warnings。
- 安装：`system-update` operation `b408c530-7803-47b7-aee3-5a92875ba0d0`，`app_version=0.3.0`，boot_id `16423612950335912255`（当时）。
- QA `final`：**ok=true**（143.1s）——设备 `app_version=0.3.0`、21 张 480×480（3 provider × 7 phase）+ `device_hub.png` + `device_pulse.png` + 倒计时双帧；raw pointer 长按 phase0/2 成功；Host sim `host_render_ms=0.6379`、6/6 回放 PASS；全部 PNG 480×480、0 失败；Gateway 清理干净，设备归位 CLAUDE/NORMAL MAIN。证据：`evidence/firmware/v0.3/final/`。
- 旧色/清晰度对比：v0.1 设备截图 9–10 色、混合像素 0%；v0.3 设备帧 240–398 色、平滑边缘占比 7–9%；Host 帧平滑边缘 4.75–8.41%。

## 未验证 / 后续（v0.4 与 Wave 0）

- **v0.4 计划**：完整演示界面 parity（PULSE/LEDGER/LOG、COMMAND DECK 6 子页、大字模式、低电条、DIM/AOD/SLEEP 预览、中英双语、质感/图标/转场），详见 `POLISH_V0.4.md`（待建）。
- 仍未实现：真实 Host Bridge 数据接入、NVS/NAND 持久化、中文点阵、声音/触觉、AOD 硬件融合（Wave 0）；物理手指触摸、功耗、烧屏/温度尚未实测。
- 刷机备份/回滚：见 `evidence/firmware/device/device-report.md` 与 `platform-report.md`；`recover` 应省略 `--hardware-mac`。
