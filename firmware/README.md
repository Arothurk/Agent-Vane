# Token Dial 固件首版（Agent Vane）

> 本目录是 `D:\Mosaico\agent_vane_ws\projects\token_dial` 的源码快照（独立官方 Vibe 工作区），
> 不代表量产固件或已刷机验证。当前里程碑：**Host 仿真 PASS + Iris `.irisfw` 构建 PASS**。

## 当前能力（ASCII 演示主屏）

- 480×480、30 Hz Raylib Lite 渲染；默认 `CLAUDE CODE / NORMAL`，`demo=true`，顶栏 `TOKEN DIAL // 01` + `● DEMO`。
- 3 来源：`CLAUDE CODE` / `CODEX` / `OPENCODE`；7 个演示 phase：`NORMAL → PACE → WARN80 → CRIT95 → OVER → STALE → OFFLINE → NORMAL`。
- 触摸：**tap** 切下一个 phase；**左右横滑** 切来源（右滑下一个、左滑上一个，循环）。
- 主环 300°（R146、16px、8px 信号帽）、颜色+形状+文字三通道区分状态；周条 `WK`、`RESET` 倒计时、`OUT` ETA。
- 样例数据在 `components/app_game/app_game.c` 静态表中（非实时数据；无声音/触觉/AOD/设置页/持久化/中文点阵）。

## 目录

```text
firmware/token_dial/
├─ IMPLEMENTATION.md                 实现契约、状态样例、验收与所有权
├─ components/app_game/              纯 C 状态模型（无 raylib/硬件依赖）+ tests/test_app_game.c
├─ components/app_game_runtime/      Raylib Lite 渲染器 + 触摸手势识别
├─ main/、CMakeLists.txt、game.sim.json、partitions.csv、sdkconfig*  官方模板工程配置
└─ tools/quality/                    模板自带质量配置
```

## 复现

在独立工作区 `D:\Mosaico\agent_vane_ws` 中运行（需先配置 ESP-IDF Python 环境）：

```powershell
$env:IDF_PATH='D:\Mosaico\esp-idf'; $env:IDF_TOOLS_PATH='D:\Mosaico\esp-idf-tools'
$env:PATH='D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts;' + $env:PATH
python -X utf8 mosaico.py game sim --project projects/token_dial --headless --frames 120
python -X utf8 mosaico.py game build --project projects/token_dial --target iris
```

若本机无 host C 编译器，可设置 `CC=D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd`（Zig 包装器，已忽略在工作区）。
QA/证据复核：`python D:\Mosaico\token_dial\tools\verify_firmware.py`（9 项检查：契约、模型测试、Host 仿真、手势回放、`.irisfw` 校验和）。

## 已验证证据

- `evidence/firmware/qa/verification.json`：**9/9 PASS**（模型 338 checks；host sim 120 帧；tap/右滑/左滑回放帧互异；`.irisfw` 存在并校验）。
- `evidence/firmware/build/token_dial-system-update.irisfw`：468,395 B，
  SHA-256 `5d913e58c8d66d2619d5ab42e7f8f2966f3a24dd6f263169cccc5a21b00554d4`。
- 构建日志与失败修复记录：`evidence/firmware/build/iris-build-attempt1*.log`（`DEG2RAD` 重定义）、`attempt2.log`（PASS）。
- **已安装到设备（2026-12-21）**：官方 `mosaico.py recover` 安装 Vibe Mode `0.5.1`，`iris system-update --bundle` 安装 Token Dial `0.1.0`；真机 480×480 截图确认默认 `CLAUDE CODE · 5H 64% CRUISE`，tap → `52% EASE OFF`，右滑 → `CODEX 59% EASE OFF`，再右滑 → `OPENCODE 45% EASE OFF`；重启后恢复默认截图。完整记录与备份说明见 `D:\Mosaico\token_dial\evidence\firmware\device\device-report.md`（本目录仅保留固件源码快照与入口说明）。
- 刷机记录详见 `evidence/firmware/device/device-report.md` 与 `evidence/firmware/platform-report.md`；刷前 NOR/NAND 备份位于 `D:\Mosaico\backup\agent-vane-preflash\`。

## 未验证 / 后续

- **未刷写设备**：真机显示、触摸、功耗、AOD、持久化、Host Bridge 传输均未验证；刷写需用户明确批准并先完成 NOR/NAND 备份与回滚验证。
- 中文点阵、AOD/DIM/SLEEP/DND、设置 Hub、Runway Log 本地持久化、电源/BQ27220、声音/触觉、实时三来源 Bridge 属于后续 Wave 0 / 真机阶段。
- 固件快照与 `D:\Mosaico\agent_vane_ws\projects\token_dial` 同步维护；后续改动以工作区为准并回写本目录。
