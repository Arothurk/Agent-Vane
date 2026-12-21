# Token Dial 固件平台/构建/刷机预检报告（S1）

- 日期：2026-12-21（Asia/Shanghai）
- 工作区：`D:\Mosaico\agent_vane_ws`（独立 git 工作区；未提交、未推送）
- 项目：`projects/token_dial`
- 证据目录：`D:\Mosaico\token_dial\evidence\firmware\build\`
- 设备操作：**未执行**。本次没有打开 COM7/COM8，没有运行任何 esptool 写入/复位/擦除命令，没有刷机、没有运行 `iris system-update` / `recover`，没有修改 `D:\Mosaico\homing`、`desk_clock`、`esp-mosaico-claw`、`tools`、`docs/mosaico-tech`。
- 构建产物边界：仅在工作区 `D:\Mosaico\agent_vane_ws` 内（`.codex-runs/`、`.tools/`、`projects/token_dial/build-host/`）。

## 0. 结论摘要

| 项目 | 结果 | 说明 |
| --- | --- | --- |
| Host 仿真链路 | **PASS** | 已解决主机 C 编译器缺失；`--headless --frames 120` 退出码 0，输出 480×480 帧与 JSON 状态（见 §2）。 |
| Host 编译器问题 | **已解决** | 环境无 `cc/gcc/clang`；用 workspace 内 Zig 0.17.1（`zig cc`）+ `cc.cmd` 包装器解决，并规避引擎源码的 clang `-Wmisleading-indentation` `-Werror` 问题；未修改引擎缓存。 |
| Iris 固件构建 | **BLOCKED（源码错误，非平台错误）** | 平台/依赖/配置/板和 Registry 运行时均已就绪，编译进行到 `[1408/1515]` 时 S3 源码 `components/app_game_runtime/app_game_runtime.c:96` 因 `DEG2RAD` 与 raylib 宏重定义在 `-Werror` 下失败。**S1 未代改 S3 源码**，因此本次未产出 `.irisfw`。详见 §3。 |
| `.irisfw` 产物 | **尚未生成** | 阻塞解除后重跑增量构建即可（见 §6）。 |
| 刷机/恢复预检 | 已准备（未执行） | 详细步骤与风险见 §5。 |

## 1. 环境与可用命令

构建环境（全部命令在 `D:\Mosaico\agent_vane_ws` 下运行）：

```powershell
$env:IDF_PATH='D:\Mosaico\esp-idf'
$env:IDF_TOOLS_PATH='D:\Mosaico\esp-idf-tools'
$env:PATH='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin;D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts;' + $env:PATH
```

| 组件 | 实际值 |
| --- | --- |
| ESP-IDF | `D:\Mosaico\esp-idf`，revision `7b9cc1ac79f8`，version 6.2.0，target `esp32s31` 可用 |
| IDF Python | `D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts\python.exe`（Python 3.12.13，pip 25.0.1，Pillow 12.3.0，pyserial 3.5，esptool 5.4.0；无 numpy） |
| utils / BSP | `submodule/esp-mosaico-utils` = `6dd96954673960832a04c0d0b315a72cff4a69e6`；`submodule/esp-mosaico-bsp` = `92216013548b15d39ee760a7fe7cd3d86a55f2f3` |
| Raylib Lite Engine | `0.1.1`，revision `040b84e75640c325bca45515a4135f4b1640fd82`；Host/工具缓存位于 `.codex-runs/mosaico/toolchains/raylib-lite-engine/040b84e...` |
| 主机 C 编译器 | 环境原本无 `cc/gcc/clang`；S1 在 gitignored 的 `.tools/host-cc/` 安装 Zig 0.17.1（`ziglang` Python wheel，经 `uv pip install --target`），`cc.cmd` 作为 `cc` 包装器（见 §4） |
| 网络/代理 | 全局 `HTTP_PROXY/HTTPS_PROXY=http://127.0.0.1:7892` 可用；Registry/IDF 组件下载成功。GitHub 直连如需可设 `GIT_CONFIG_GLOBAL=C:\Windows\Temp\opencode\empty.gitconfig` |
| `doctor` | 退出码 3：`esp-iris` 主机运行时不存在的告警，详见 §4.3（不影响固件编译，但影响设备操作） |

可用命令：

```powershell
# Host 仿真（headless，默认 300 帧；--frames 可指定帧数；--state-output 保存状态 JSON；--scenario/--replay 回放输入）
python mosaico.py game sim --project projects/token_dial --headless --frames 120 --state-output <state.json>
python mosaico.py game sim --project projects/token_dial --headless --frames 8 --scenario <replay.json>
python mosaico.py game sim --project projects/token_dial   # 交互式，默认 http://127.0.0.1:8460/

# Host 工具缓存准备（可离线复用；--json 报告缓存路径与 pin）
python mosaico.py game prepare --json

# Iris System Update 固件构建（产物为 wrapper 工程 build/ 下的 .irisfw；不改设备）
python mosaico.py game build --project projects/token_dial --target iris

# 帮助
python mosaico.py game sim --help
python mosaico.py game build --help
```

## 2. Host 仿真

### 2.1 用法与输出格式

- 入口：`mosaico.py game sim`（`game/run` 与 `sim` 等价；参数：`--project`、`--headless`、`--frames N` 默认 300、`--listen {127.0.0.1,0.0.0.0}`、`--port` 默认 8460、`--scenario/--replay FILE`、`--state-output FILE`、位置参数 `project_path`）。
- 实现：`run_game.py` 将 `game.sim.json` 中的源文件（`main/game_entry.c`、`components/app_game/app_game.c`、`components/app_game_runtime/app_game_runtime.c`）与引擎 Host 渲染器编成临时共享库（Windows 为 `.dll`），每帧输出 RGB565 帧；不经过 ESP-IDF/Iris/GSP。
- `--headless`：跑完 N 帧后退出码 0，向 stdout 打印**单行 JSON**；同时将最后一帧写入 `projects/token_dial/build-host/frame.png`。`--state-output` 会把同一结果（缩进排序）写入指定 JSON 文件。
- 观察到的输出字段：
  `phase`（`paused`/`running`，不是 DEMO 阶段）、`tick`（120）、`pointer_x/pointer_y/pointer_down`、`state_hash`、`frames`（120）、`abi`（1）、`game_id`（`token_dial`）、`title`、`width/height`（480×480）、`tick_hz`（30）、`max_pointers`（1）、`host_render_ms`、`host_render_mean_ms`、`host_encode_ms`、`raster{...}`（绘制统计，如 `clear_pixels:230400`、`primitive_pixels:61157`）、`frame`（帧 PNG 绝对路径）。
- 注意：Host 的 `state_json/state_hash` 是引擎 ABI 的通用字段，`state_hash` 只哈希 `tick/pointer_x/pointer_y/pointer_down/paused`，**不包含 DEMO 阶段/供应商/各窗口剩余%**；因此验证 tap 切阶段、swipe 切 provider 需使用 `--scenario` 回放后的帧对比/帧哈希，以及模型单元测试（`components/app_game/tests/test_app_game.c`，S6 QA 已覆盖）。交互模式会额外打印 `preview_url` 并提供 `/api/v1/info|state|frame|input|control|recording` 本机 HTTP 接口。
- 缺少主机编译器时的原始报错：`RuntimeError: no C compiler found (tried cc, gcc, and clang)`。

### 2.2 本次运行结果

- 空白模板基线与当前 S2/S3 源码（`app_game.c` 22:26:04、9193 B；`app_game_runtime.c` 22:46:07、35005 B）均通过：

```powershell
python mosaico.py game sim --project projects/token_dial --headless --frames 120 `
  --state-output D:\Mosaico\token_dial\evidence\firmware\build\host-sim-state.json
# EXIT=0
```

- 结果摘要：`game_id=token_dial`、`width=480`、`height=480`、`tick_hz=30`、`frames=120`、`tick=120`、`phase=running`、`state_hash=069b0478`、`host_render_ms=0.6002`、`host_render_mean_ms=0.6002`、`host_encode_ms=34.9861`、`raster.primitive_pixels=61157`、`raster.clear_pixels=230400`、帧：`projects/token_dial/build-host/frame.png`（12918 字节）。（Host 耗时为单次运行采样，随机器负载波动，不代表真机 FPS；同一默认场景多次运行帧 SHA-256 相同。）
- 证据（已复制到 `D:\Mosaico\token_dial\evidence\firmware\build\`）：
  - `host-sim.log`：完整 stdout 单行 JSON
  - `host-sim-state.json`：`--state-output` 结果
  - `host-sim-frame.png`：最后一帧，12918 字节，SHA-256 `3d051e7a31a8353e99334c58524c15e3f5d95216a36c6a9bcc961ea1d21283e6`
- 说明：S6 的 QA 目录（`evidence/firmware/qa/`）另有 3 个回放场景（tap / swipe_left / swipe_right）帧与模型测试证据；本报告的 Host 运行证明链路与当前源码可编译/出帧 PASS。

## 3. Iris 固件构建（`--target iris`）

### 3.1 构建方式与包装工程

```powershell
python mosaico.py game build --project projects/token_dial --target iris
```

- CLI 在 `D:\Mosaico\agent_vane_ws\.codex-runs\mosaico\raylib-iris\token_dial-bmgr-e2412caf0226\project` 生成隔离的 Iris wrapper 工程（引用 `projects/token_dial/main`、`components/*` 与 `partitions.csv`/`sdkconfig.defaults`），Board Manager bootstrap 与 Registry 依赖（`managed_components/`）均落在该 wrapper 内（未写入 `projects/token_dial`）。
- 首次配置耗时约 415 s（下载 Registry 依赖、BSP、Engine 组件与生成 Board 配置），随后编译 1515 个目标；产物约定路径为 wrapper 的 `build/token_dial-system-update.irisfw`（由 `system-update-bundle` 目标在完整编译/链接后生成）。
- 编译工具链为 IDF 自带 `riscv32-esp-elf-gcc`（`esp-16.1.0_20260609`）+ ccache + ninja。

### 3.2 尝试记录

| 尝试 | 结果 | 日志 |
| --- | --- | --- |
| attempt 1（2026-12-21 22:26–22:43） | **FAILED**（exit 2，970.1 s，到 `[1408/1515]`） | `evidence/firmware/build/iris-build-attempt1.log`、`iris-build-attempt1-raw.log`、`iris-build-attempt1-result.json` |

尝试 1 的精确错误（源码错误，非平台错误）：

```text
D:/Mosaico/agent_vane_ws/projects/token_dial/components/app_game_runtime/app_game_runtime.c:96:9: error: 'DEG2RAD' redefined [-Werror]
   96 | #define DEG2RAD 0.017453292519943295f
      |         ^~~~~~~
In file included from .../compat/raylib/include/raylib_lite_raylib_impl.h:10,
                 from .../compat/raylib/include/raylib_lite_raylib.h:15,
                 from .../components/app_game_runtime/app_game_runtime.c:18:
.../third_party/raylib/src/raylib.h:123:13: note: this is the location of the previous definition
  123 |     #define DEG2RAD (PI/180.0f)
```

- 错误位于 **S3 拥有的** `components/app_game_runtime/app_game_runtime.c` 第 96 行（S1 未修改）。
- 说明：尝试 1 编译该文件时的版本为 22:32:40（34299 B）；S3 随后在 22:45–22:46 更新了该文件（最新 22:46:07，35005 B）。S1 于 22:47 用同一套固件 `riscv32-esp-elf-gcc` flags 对最新源码做只读 `-fsyntax-only` 复核：**仍只有第 96 行 `DEG2RAD` 重定义错误**；在临时副本上给第 96 行加 `#ifndef DEG2RAD` 保护后 `-fsyntax-only` 退出码 0（无其他固件编译告警/错误）。最新源码的 Host 仿真已重新运行 PASS（见 §2.2）。
- 平台侧已完成/通过：wrapper 生成、组件发现（`app_game`、`app_game_runtime`、`main` 均正确加入）、依赖下载、Board Manager 配置、cmake 配置、其余 1407/1515 个目标编译（其中 `components/app_game/app_game.c` 在 `[1359/1515]` 编译成功）。
- 链接、`system-update-bundle` 与首次 ESP-Iris 主机环境准备尚未走到，仍待源码修复后实测；上述只读诊断仅证明当前无其他已知编译错误，不代替实际构建结果。
- 建议 S3 处理：删除该重复宏并直接使用 `raylib.h` 的 `DEG2RAD`（或改名如 `AV_DEG2RAD` / 加 `#ifndef DEG2RAD` 保护）。修复后重跑同一 `game build` 命令（增量构建，无需重新配置/全量编译）并记录产物。

### 3.3 `.irisfw` 产物清单

- 当前状态：**无 `.irisfw`**（被 §3.2 源码错误阻塞；S6 QA 的 `build_artifact` 仍为 pending）。
- 阻塞解除后的产物路径应为：
  - 工作区：`D:\Mosaico\agent_vane_ws\.codex-runs\mosaico\raylib-iris\token_dial-bmgr-e2412caf0226\project\build\token_dial-system-update.irisfw`
  - 证据副本：`D:\Mosaico\token_dial\evidence\firmware\build\token_dial-system-update.irisfw`（构建成功后复制并记录 size/SHA-256 到 `checksums.json`）。

## 4. 构建问题、解决与修改清单

### 4.1 主机 C 编译器缺失（已解决）

- 现象：`game sim` 报 `RuntimeError: no C compiler found (tried cc, gcc, and clang)`；系统 PATH 无 `gcc/clang`，VS 的 `cl.exe` 不兼容 `run_game.py` 的 gcc 风格参数。
- 解决（仅在工作区 gitignored 的 `.tools/` 内，未改引擎缓存/源码）：
  1. 用现有 `uv` 安装 `ziglang==0.17.1` 到 `D:\Mosaico\agent_vane_ws\.tools\host-cc\site`：
     ```powershell
     & C:\Users\16super\.local\bin\uv.exe pip install --python D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts\python.exe --target D:\Mosaico\agent_vane_ws\.tools\host-cc\site ziglang
     ```
  2. 创建 `D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd`：
     ```bat
     @echo off
     set "ZIG_GLOBAL_CACHE_DIR=D:\Mosaico\agent_vane_ws\.tools\host-cc\cache\global"
     set "ZIG_LOCAL_CACHE_DIR=D:\Mosaico\agent_vane_ws\.tools\host-cc\cache\local"
     "D:\Mosaico\agent_vane_ws\.tools\host-cc\site\ziglang\zig.exe" cc %* -Wno-error=misleading-indentation
     ```
  3. 运行时把 `.tools\host-cc\bin` 放到 PATH 最前（见 §1 环境命令）。
- 说明：`.tools/` 已在工作区 `.gitignore` 中，不会进入发布快照；S6 QA 脚本另有自己的临时 shim `C:\Windows\Temp\opencode\zigbin\gcc.cmd`（同样调用 Zig），二者互不依赖。

### 4.2 引擎源码触发 clang `-Werror`（已规避，未改引擎）

- `host/run_game.py` 以 `-Wall -Wextra -Werror -std=c11` 调用主机编译器，并固定传入 `-funroll-loops` 等 GCC 风格参数。
- Zig 0.17.1（clang 前端）编译引擎缓存 `src/renderer/raylib_lite_renderer.c:1685-1688` 时触发 `-Wmisleading-indentation`，在 `-Werror` 下失败。
- 解决：在 `cc.cmd` 包装器参数末尾追加 `-Wno-error=misleading-indentation`（仅对本次主机编译调用生效，未修改引擎源码或缓存）。Host 编译随后通过（S2/S3 源码无告警错误）。

### 4.3 `doctor` / ESP-Iris 主机运行时（平台告警，待设备前处理）

- `python mosaico.py doctor --json`（已保存到 `evidence/firmware/build/doctor.json`）退出码 3：
  - 通过：Python、平台、状态目录、IDF Python（3.10+）、IDF 版本（6.2.0 >= 6.2.0）、`esp32s31` target、IDF revision `7b9cc1ac79f8`。
  - 失败：`esp-iris` 主机环境不存在：`C:\Users\16super\AppData\Local\esp-mosaico\runtimes\esp-iris\cf153d9cefa30290\py3.12\Scripts\python.exe`。
- 该运行时不参与 Host 仿真；`game build --target iris` 末尾 `system-update-bundle` 与所有 `iris`/`recover` 设备命令会经官方 CLI `ensure_iris_tools` 按需创建（`sys.executable -m venv` + `pip install -r requirements.lock`，需要网络与可写 `%LOCALAPPDATA%\esp-mosaico`）。因本次构建在链接前被源码错误拦截，尚未走到这一步；设备操作前必须先用官方 CLI 准备成功并复查 `doctor --json` 通过（不要手改 utils/managed_components）。

### 4.4 本次修改/新增文件清单（S1）

- **未修改**：`projects/token_dial` 的根文件、`main/*`、`components/app_game/**`、`components/app_game_runtime/**`、`CMakeLists.txt` 均保持原样（S2/S3 源码由各自代理修改；S1 未代改）。
- **新增（gitignored 工作区工具）**：
  - `D:\Mosaico\agent_vane_ws\.tools\host-cc\site\ziglang\**`（Zig 0.17.1）
  - `D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd`
  - `D:\Mosaico\agent_vane_ws\.tools\host-cc\cache\**`
- **新增（证据，均在允许范围）**：
  - `D:\Mosaico\token_dial\evidence\firmware\build\doctor.json`
  - `D:\Mosaico\token_dial\evidence\firmware\build\host-sim.log`
  - `D:\Mosaico\token_dial\evidence\firmware\build\host-sim-state.json`
  - `D:\Mosaico\token_dial\evidence\firmware\build\host-sim-frame.png`
  - `D:\Mosaico\token_dial\evidence\firmware\build\iris-build-attempt1.log`
  - `D:\Mosaico\token_dial\evidence\firmware\build\iris-build-attempt1-raw.log`
  - `D:\Mosaico\token_dial\evidence\firmware\build\iris-build-attempt1-result.json`
  - `D:\Mosaico\token_dial\evidence\firmware\build\checksums.json`
  - `D:\Mosaico\token_dial\evidence\firmware\platform-report.md`（本文件）
- 未改动 `D:\Mosaico` 外层 git 状态、`homing`、`desk_clock`、`esp-mosaico-claw`、`tools`、`docs/mosaico-tech`、引擎缓存；未提交/推送。

## 5. 刷机 / 恢复预检方案（仅准备，**未执行**）

> **禁止擅自执行**：以下涉及设备写入/复位的步骤必须得到用户明确批准后由有权限的代理执行；S1 本次没有触碰 COM7/COM8，没有运行 `usb_enter_download.py`、esptool、`recover`、`iris system-update`。
> 当前设备事实（来自项目简报/既有记录，未现场探测）：运行用户 Homing 固件，应用 CDC 为 **COM8（VID 303A / PID 1001）**；ROM 下载态为 COM7（VID 303A / PID 0020）；SoC ESP32-S31，16 MB SPI NOR（GD25Q128E）+ 128 MB SPI NAND；当前 NOR 上是 Homing 分区布局（app 从 0x20000 起），**不是** Mosaico Vibe Mode 布局，因此必须先装 Vibe Mode 基线，不能直接 `iris system-update`。
> 官方约束：设备写入只通过 `python mosaico.py`（`recover` / `iris system-update`）；不用 `idf.py flash` / 直接 esptool 写入（回滚章节的整片恢复为应急例外，必须单独批准）；**绝不** `erase-flash` 整片或格式化 NAND。

### 5.1 步骤 0：授权与只读前置检查

1. 向用户确认：本流程会**替换当前 Homing 固件/引导与分区布局**（见 §5.5 风险表），确认已接受并同意备份/恢复方案；确认没有正在进行的 Homing soak/写操作。
2. 检查 Gateway/占用（被动，不连接设备）：
   ```powershell
   python mosaico.py iris status --project projects/token_dial --json
   python mosaico.py iris status --all --json
   ```
   确认没有其它客户端/写入占用 COM7/COM8；不要杀掉他人 Gateway。
3. 检查主机准备：
   ```powershell
   python mosaico.py doctor --json   # 需 esp-iris 环境可用（见 §4.3）
   ```
4. 保留/补齐既有备份（此时设备还在运行 Homing，HTTP 可能可用）：
   - 既有冻结包保留不动：`D:\Mosaico\backup\20261221-freeze\`（含 `candidate\edge_agent-2ce6908.bin` 6484064 B、`ui_apps-1b639dc.bin` 2946320 B、`homing-preview-09c514c.gspb` 613776 B、`source.zip`、`tracked.patch`、`README.md` 恢复步骤）。
   - 若 Homing HTTP（`http://192.168.50.106`）可达，在进下载态前把 `/nand`（含 `/router_rules`、Desk 脚本 `/nand/desk/**`、`/homing/**` 等）拉到 `D:\Mosaico\backup\agent-vane-preflash\nand`：
     ```powershell
     cd D:\Mosaico
     python D:\Mosaico\tools\backup_device.py D:\Mosaico\backup\agent-vane-preflash\nand
     ```
     并检查 `_backup_report.json` 的 `errors` 为空、关键文件（router_rules / desk / homing）存在且 SHA 记录。若 HTTP 不可达，不要把 NAND 纳入本次写入（本流程不写 NAND），但需向用户说明 NAND 文件级备份缺失。

### 5.2 步骤 1：从 Homing 应用态（COM8 PID 1001）进入 ROM 下载态

```powershell
$py = 'D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts\python.exe'
$port = & $py D:\Mosaico\tools\usb_enter_download.py --port COM8
# 期望：退出码 0；stdout 最后一行是 COM7（或新枚举的 COMx）；进度在 stderr
"EXIT=$LASTEXITCODE PORT=$port"
```

- 依赖：IDF python 已装 pyserial 3.5（已确认）。
- 退出码含义：`0` 下载口已出现（或已在下载态）；`2` 指定端口不存在或不是 Mosaico 应用 CDC/下载口；`3` DTR/RTS 复位发送失败（端口被占用/掉线）；`4` 已发送复位但 25 s 内未出现 PID 0020。
- 该工具会读取当前脚本的 **先降 RTS 再操作 DTR** 的 USB-Serial/JTAG 复位序列（见 `.learnings/2026-11-24-usb-cdc-reset-order.md`），只做 DTR/RTS 复位，不写 flash。
- 兜底手动进入（仅当自动复位失败/提示时）：拔掉 USB-C → 按住左侧 BOOT（GPIO61）→ 插上 USB-C → 松开 BOOT；确认 PnP 出现 `VID_303A&PID_0020`（COM7）。走 Type-C OTG 不需要拆摄像头（只有左侧 USB Serial/JTAG 路径才可能需拔摄像头）。
- 验证下载态（只读）：`Get-PnpDevice -Class Ports -PresentOnly` 中 `VID_303A&PID_0020`，或 `& $py -m esptool --chip esp32s31 --port $port --before no-reset --after no-reset flash-id`（写日志，见下一步）。

### 5.3 步骤 2：备份 16 MB NOR flash（只读）到 `D:\Mosaico\backup\agent-vane-preflash\`

```powershell
New-Item -ItemType Directory -Force D:\Mosaico\backup\agent-vane-preflash | Out-Null
# 记录芯片/Flash/MAC（只读）
& $py -m esptool --chip esp32s31 --port $port --baud 460800 --before no-reset --after no-reset flash-id 2>&1 |
  Tee-Object D:\Mosaico\backup\agent-vane-preflash\flash-id.log
& $py -m esptool --chip esp32s31 --port $port --baud 460800 --before no-reset --after no-reset read-mac 2>&1 |
  Tee-Object D:\Mosaico\backup\agent-vane-preflash\read-mac.log
# 整片 16 MiB 读取（esptool v5.4.0 语法；--before/--after no-reset 保持下载态供后续 recover 使用）
& $py -m esptool --chip esp32s31 --port $port --baud 460800 --before no-reset --after no-reset `
  read-flash 0 0x1000000 D:\Mosaico\backup\agent-vane-preflash\nor-16mb-preflash.bin 2>&1 |
  Tee-Object D:\Mosaico\backup\agent-vane-preflash\read-flash.log
# 校验与清单
Get-Item D:\Mosaico\backup\agent-vane-preflash\nor-16mb-preflash.bin | Select-Object Length
# 期望 Length = 16777216；再计算 SHA256 并写入 preflash-manifest.json
Get-FileHash D:\Mosaico\backup\agent-vane-preflash\nor-16mb-preflash.bin -Algorithm SHA256
```

- 预期耗时：460800 baud 下 16 MiB 约需数分钟，勿中断；此前同板备份（`backup\20261028-device-native-preview\nor-before.bin`）即 16,777,216 字节。
- 建议清单 `preflash-manifest.json` 记录：日期、`flash-id.log`/`read-mac.log` 提取的 MAC 与 flash ID、备份文件字节数 16777216、SHA-256、esptool 版本 5.4.0、命令原文、`preflash` 目录路径。**不要**用 `erase-flash`，不要写任何数据。
- 若读完后设备意外重启回 Homing（未加 no-reset 或超时），重新执行 §5.2 进入下载态即可。

### 5.4 步骤 3：安装 Vibe Mode 基线（官方 `recover`）

设备当前为 Homing 分区布局（Homing app 0x20000 起，非 Mosaico 布局），必须使用官方 `recover` 写入受审 Vibe Mode 基线（**此步会重写 NOR 引导/分区区域，替换 Homing 固件**）：

```powershell
cd D:\Mosaico\agent_vane_ws
$env:IDF_PATH='D:\Mosaico\esp-idf'; $env:IDF_TOOLS_PATH='D:\Mosaico\esp-idf-tools'
$env:PATH='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin;D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts;' + $env:PATH

# 可选：只检查不写入
python mosaico.py recover --project projects/token_dial --dry-run --json

# 正式恢复（设备保持在 ROM 下载态；<MAC> 用 read-mac.log 中读到的 30:ed:a0:xx:xx:xx 替换；单一 ROM 口时可省略）
python mosaico.py recover --project projects/token_dial --hardware-mac <MAC> --json
```

- CLI 行为（据 `docs/mosaico-cli.md`、`mosaico-tools/docs/recovery.md`）：从多源 Recovery API 获取 ABI 兼容 Vibe Mode bundle（默认 `--source reviewed`），校验 SHA-256，缓存于 `%IDF_TOOLS_PATH%\esp-mosaico\vibe-mode-firmware\...`（或 `~/.espressif`）；经 local Gateway 在 ROM 下载态执行单次写入（bundle 含必须的 `bootloader`、`partition_table`、`ota_data`、`vibe_mode` 四个镜像），随后校验 Vibe Mode 就绪。网络/代理异常时可用 `--recovery-version`、`--offline`（复用缓存）、`--recovery-bundle-dir <本地bundle目录>`、`--recovery-api-url <url>`。
- 依据 `product_contract.json`（Recovery ABI 2、layout `mosaico-retained-test-2m-v2`）与 wrapper `partitions.csv`：本次写入会覆盖/替换 NOR 的 bootloader 区域、分区表（`partition_table_offset=0x8000`，4 KiB）、`otadata`（0x9000）、`vibe_mode`（0x20000–0x1e0000），并在 `sysmeta`（0xc000–0x20000）记录 Vibe Mode 引导意图；这些区域与当前 Homing 的 app（起点 0x20000）重叠，**Homing 固件/引导不再完整**。之后 `main_app`（0x210000）由下一步写入。
- 成功后验收（同一 Device ID、Vibe Mode 新 Boot ID）：`python mosaico.py iris device-status --project projects/token_dial --json`、必要时 `iris logs --snapshot`。

### 5.5 步骤 4：安装 Token Dial `.irisfw`（官方 `iris system-update`，待 §3 构建产物生成后）

```powershell
python mosaico.py iris system-update --project projects/token_dial `
  --bundle "D:\Mosaico\agent_vane_ws\.codex-runs\mosaico\raylib-iris\token_dial-bmgr-e2412caf0226\project\build\token_dial-system-update.irisfw" --json
# 或使用 evidence 副本：--bundle "D:\Mosaico\token_dial\evidence\firmware\build\token_dial-system-update.irisfw"
```

- 前置：上一步 Vibe Mode 已就绪，`esp-iris` 主机环境准备成功（`doctor --json` 通过），设备状态健康；`system-update` 从 Vibe Mode（USB 或已配对 TCP 数据链路）按 bundle manifest 写入应用/分区表/声明的资源镜像，保留固定 Vibe Mode 前缀与引导；本项目当前无 NAND 资源，不涉及 NAND 写入。
- 验收（必须真机证据）：`iris device-status --json`、`iris logs`、`iris screenshot <png> --json` 确认同一 Device ID 正常→Vibe→应用切换与新 Boot ID、应用健康；肉眼/截图确认为 Token Dial `RUNWAY` DEMO 主屏（顶栏 `TOKEN DIAL // 01` + `● DEMO`），并人工验证单击切 7 个 DEMO 阶段、左右滑动切 3 个 provider（物理触摸/显示/性能只能在真机验收）。
- 如有失败/超时：按文档用 `iris operation-status <id> --json` / `iris operation-reconcile <id> --project projects/token_dial --json`，不要重复重放写入。

### 5.6 风险表：哪些步骤会替换/触碰 Homing 固件、规则或数据

| 步骤 | 是否写设备 | 影响的区域/数据 | 对 Homing 的影响 |
| --- | --- | --- | --- |
| §5.1 `/nand` HTTP 备份 | 否（只读 HTTP） | 读取 `/nand`（含 router_rules、desk 脚本、homing 数据）到本机 | 无 |
| §5.2 `usb_enter_download.py --port COM8` | 仅 DTR/RTS 复位 | 让芯片复位进入 ROM 下载态，不写 flash/NAND | 暂离 Homing 运行态；重新上电可恢复 |
| §5.3 esptool `flash-id`/`read-mac`/`read-flash` | 否（只读） | 读取 16 MB NOR | 无 |
| §5.4 `mosaico.py recover` | **是（写入/替换）** | 重写 bootloader、分区表（0x8000）、otadata（0x9000）、vibe_mode（0x20000–0x1e0000）、sysmeta 引导意图；**替换当前 Homing 固件与分区布局**；不主动整片擦除、不写 NAND 文件（但 Vibe Mode 运行后共享 NAND 卷） | **Homing 被替换，无法再启动，直到回滚**；/nand 数据不在写入范围但必须已备份并避免任何格式化 |
| §5.5 `iris system-update` | **是（写入）** | 按 Token Dial bundle manifest 写入 `main_app`（0x210000 起）及必要资源/分区表元数据；保留固定 Vibe Mode 前缀与 bootloader；不声明 NAND 资源 | 进一步覆盖 NOR 中原 Homing app 残留区域；/router_rules、desk 等 /nand 文件不应被触及，但须以已备份为准 |
| 回滚（§5.7） | **是（写入）** | esptool 写回整片 16 MB NOR 备份（或重刷 Homing 冻结候选）；按需恢复 /nand 文件 | 恢复 Homing 引导/分区/应用；需用户明确批准并先在下载态 |

禁止事项：不得对整片 flash 执行 `erase-flash`；不得格式化/擦除 NAND（除非用户明确批准且不可避免）；不得覆盖 `backup\20261221-freeze`；不得在未备份前执行 §5.4/§5.5。

### 5.7 步骤 5：回滚到 Homing（仅应急，需单独明确批准；未执行）

1. 进入下载态：若当前应用/Vibe Mode 提供应用 CDC（PID 1001），用 `usb_enter_download.py --port <COM>`；否则手动 BOOT 进入 PID 0020。
2. 整片写回 NOR 备份（应急原始写回；常规 `mosaico.py` 不提供整片恢复 Homing 布局的接口，必须获得用户对 esptool 写入的明确批准）：
   ```powershell
   & $py -m esptool --chip esp32s31 --port <下载口> --baud 460800 write-flash 0x0 `
     D:\Mosaico\backup\agent-vane-preflash\nor-16mb-preflash.bin
   ```
   或按 `backup\20261221-freeze\README.md` 使用既有 `tools/flash.ps1 -AppOnly -WithUiApps` 刷回冻结候选并将 bundle 上传到 `/nand/homing/v3/motion-20261029-02.gspb`。
3. 若 /nand 有变化，用 §5.1 的备份恢复相应文件并核对 SHA；保留设备凭据/NVS 不随意擦除。
4. 恢复后用 Homing 既有 preflight（如 `homing/tools/p2_device_preflight.py`）与真机画面验证。

## 6. 剩余阻塞与可执行下一步

1. **阻塞（源码归属 S3）**：`projects/token_dial/components/app_game_runtime/app_game_runtime.c:96` 的 `#define DEG2RAD ...` 与 `raylib.h` 冲突（`-Werror` 报错）；最新源码（22:46:07）仍存在。请 S3 修复（去掉该宏/改名/加 `#ifndef` 保护）；S1 已验证仅此一处导致固件编译失败（临时副本加保护后 `-fsyntax-only` 通过）。修复后执行：
   ```powershell
   $env:IDF_PATH='D:\Mosaico\esp-idf'; $env:IDF_TOOLS_PATH='D:\Mosaico\esp-idf-tools'
   $env:PATH='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin;D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts;' + $env:PATH
   cd D:\Mosaico\agent_vane_ws
   python mosaico.py game build --project projects/token_dial --target iris
   ```
   预期增量构建直接完成链接并生成 `build/token_dial-system-update.irisfw`；随后复制到 `D:\Mosaico\token_dial\evidence\firmware\build\` 并记录 size/SHA-256。注意首次生成 bundle 会触发 `ensure_iris_tools` 创建 ESP-Iris 主机 venv（§4.3），若网络/代理失败需按官方 CLI 提示处理。
2. **设备前置**：`doctor` 的 `esp-iris` 运行时缺失，需要在有网络的官方 CLI 流程中准备完成；否则 `recover` / `iris system-update` 无法执行。
3. **设备刷机**：本次未执行；等待用户明确批准后按 §5 步骤执行，先完成 16 MB NOR 备份与（如可达）/nand 文件备份，再装 Vibe 基线，再装 Token Dial `.irisfw`，并用真机证据验收。

---

## 执行补记（2026-12-21 23:10，主代理追加）

- 已执行 §5.1–§5.3：NAND HTTP 备份（80 文件；1 个音乐文件 404）、`usb_enter_download.py` 进入 COM7、只读 `flash-id`/`read-mac`/`read-flash` 全片 16 MiB 备份并写清单（`D:\Mosaico\backup\agent-vane-preflash\preflash-manifest.json`，副本 `evidence/firmware/device/preflash-manifest.json`）。
- 已执行 `doctor --json`（通过，esp-iris 就绪）与 `recover --dry-run --json`（通过，reviewed `0.5.1`）。
- §5.4 `mosaico.py recover` 尝试 2 次：均在 `mosaico-recover-flash` 的 `esptool --before=default-reset --after=hard-reset` 自动复位/连接阶段失败（`exit 5`、`write_completed=false`；先 `OSError 22` 后 `ClearCommError PermissionError 13`），设备均自动回到 Homing 应用态 COM8（HTTP 200），**未写入 flash**。§5.5 未执行。
- 详细记录：`evidence/firmware/device/device-report.md` 与 `evidence/firmware/device/logs/`。

## 执行补记 2（2026-12-21 23:26，最终成功）

- 用户在手动 ROM 下载态再次配合后，`recover` 带 `--hardware-mac` 仍失败一次（`operation_id=a3f37717-e8ca-4de0-814f-c128591b41fe`，`write_completed=false`）。根因定位为：带 `--hardware-mac` 会触发独立 `esptool read-mac` 探测，而关闭该会话会把 S31 复位出 ROM 下载态（ESP-Iris `iris_usb_flash/ports.py:193` 注释）。
- **省略 `--hardware-mac`** 重跑 `python mosaico.py recover --project projects/token_dial --json` **成功**：Vibe Mode `0.5.1`，`operation_id=952fd935-ba91-4bf4-b9b9-34081678762d`，`boot_id=12983791668097764639`。
- `python mosaico.py iris system-update --bundle "D:\Mosaico\token_dial\evidence\firmware\build\token_dial-system-update.irisfw" --json` 成功（`--bundle` 不能与 `--project` 同用）：Token Dial `0.1.0`，`operation_id=082fb2d8-94d8-4dea-abf6-9d54857ffe5b`，应用 839,120 B，bundle SHA 与 `.irisfw` 一致，`boot_id=7486431823420515508`。
- 真机 `iris device-status` 确认同一 Device ID、normal app、`crash_count=0`；三张真机交互截图确认 tap（52% EASE OFF）与两次右滑（CODEX 59%、OPENCODE 45%）；`iris restart` 后截图与初始基线字节相同（默认 CLAUDE CODE 64% CRUISE）。
- 完整证据：`evidence/firmware/device/device-report.md`、`device-main.png`、`device-after-tap.png`、`device-after-swipe-right*.png`、`device-after-restart.png`、`device-status*.json`、`logs/`。
