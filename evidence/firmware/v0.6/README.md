# Token Dial v0.6 静态契约与验收证据（D8）

> 日期：2026-12-22 · 维护：D8（Static Contracts & Evidence）
> 基线：v0.5.0 已安装（`evidence/firmware/v0.5/`，GitHub `3d9b623`）。
> 目标：核对 v0.6 共享契约（64B `AVL1` 实时包、ESP-Iris RPC `0x2001/1`、硬件触觉/IMU、四屏 LIVE/DEMO 顶栏、构建/模拟清单、CI 入口、CJK/安全区/对比度），并提供主代理最终验收的重跑命令清单。
>
> 本目录只包含静态检查工具输出与验收文档；**D8 未运行 host sim / iris build、未刷机、未重启、未触碰设备或 Gateway**。固件/工具/其他证据未被 D8 修改；不 git commit。

## 1. 本目录文件

| 文件 | 说明 |
| --- | --- |
| `README.md` | 本文件：验收清单、重跑命令、并行依赖、回滚说明 |
| `static-contract.json` | `tools/verify_v06_contracts.py` 生成的机器可读报告（**不要手改**） |
| `static-contract.md` | 同上，Markdown 摘要（**不要手改**） |
| `static-contract.log` | 同上，纯文本逐项日志（**不要手改**） |
| `build/`、`final/` 等 | 由主代理后续运行 host sim / iris build / qa_v06 产生，本目录当前不预创建 |

## 2. 静态契约检查工具

脚本：`D:\Mosaico\token_dial\tools\verify_v06_contracts.py`（Python 3.12 标准库；只读源码，不 build、不跑仿真、不触碰设备）。

```powershell
# 自检（临时目录构造合规/违规样本；不写真实 evidence）
python D:\Mosaico\token_dial\tools\verify_v06_contracts.py --self-test

# 当前源码运行（默认非严格：缺失的并行依赖记 PENDING，不阻断；存在 FAIL 仍退出 1）
python D:\Mosaico\token_dial\tools\verify_v06_contracts.py

# 主代理最终验收（缺失/PENDING 也算失败，必须 exit 0）
python D:\Mosaico\token_dial\tools\verify_v06_contracts.py --strict

# 机器可读输出到 stdout（同时仍写 evidence/firmware/v0.6/static-contract.*）
python D:\Mosaico\token_dial\tools\verify_v06_contracts.py --json

# 显式指定固件工程 / 仓库根 / 输出目录（可选）
python D:\Mosaico\token_dial\tools\verify_v06_contracts.py `
  --project D:\Mosaico\agent_vane_ws\projects\token_dial `
  --repo-root D:\Mosaico\token_dial `
  --out-dir D:\Mosaico\token_dial\evidence\firmware\v0.6 --strict
```

参数与约定：

- `--project` 默认按顺序解析：`D:\Mosaico\agent_vane_ws\projects\token_dial`（当前 D1-D3 工作工程，`verify_firmware.py`/`verify_ui_assets.py` 同源）→ `projects/token_dial` → `firmware/token_dial` → 仓库根；`--project` 可强制覆盖。
- `--repo-root` 默认为脚本上一级（`D:\Mosaico\token_dial`）；用于检查 `bridge/`、`tools/`、`docs/`、`design/` 与 `tools/verify_ui_assets.py`。
- 状态语义：**PASS** / **FAIL** / **PENDING**（`missing: true`）。缺失文件或并行尚未落盘的符号/条目记为 `PENDING`；**已存在但内容错误/冲突**（如 packet 缺字段、错误常量、runtime 出现 `"LIVE"` 字面量、host 分支 include `esp_iris`/引用 board 符号、CMake 只加了一半源文件等）记为 `FAIL`。
- 退出码：默认无 FAIL → 0（允许 PENDING）；`--strict` 无 FAIL 且无 PENDING → 0，否则 1。
- 脚本调用 `tools/verify_ui_assets.py --json` 时显式传入**临时 `--out` 目录**，不会覆盖 `evidence/polish-v0.5/assets/`；汇总其 `summary`（预期 `errors=0`；当前 v0.5/v0.6 基线为 `warnings=5, errors=0`）。若 exit != 0 或 errors > 0 记录为 FAIL 并保存摘要。
- 脚本**不会**运行 host sim、`verify_firmware.py` 的仿真、iris build、system-update 或任何设备命令。

### 2.1 检查项覆盖

| 类别 | 检查内容 |
| --- | --- |
| `av_live.h` | 文件存在；`AV_LIVE_PACKET_SIZE=64`、`AV_LIVE_SERVICE_ID=0x2001`、`AV_LIVE_METHOD_ID=1`、`AV_LIVE_STALE_TICKS=450`；`#pragma pack(1)`；`av_live_packet_t` 18 字段偏移/大小与 Python `<4sHBBhhhhhHiBB8s16sII6s`（64B）逐字段一致；`_Static_assert(sizeof(av_live_packet_t) == 64 / AV_LIVE_PACKET_SIZE)` 存在且数值正确 |
| `av_live.c` | 定义 `av_live_init/shutdown/set_packet/get_view/age_ticks/rpc_handler`；存在 `ESP_PLATFORM` 设备/host 分支；设备分支含 `esp_iris_rpc_register`；host 可见分支不 include/不引用 `esp_iris*` |
| `av_hw.c` | 定义 `av_hw_init/shutdown/tick/haptic_pulse/haptic_stop/haptic_available`；host 可见分支不引用 `raylib_lite_example_board*`/不 include board 头；设备分支使用 `raylib_lite_example_board_haptic_init/set` |
| `av_ui_state` | `av_ui_state_t` 含 `bool live;`；`av_ui_state_init` 设置 `ui->live = false` |
| `app_game_runtime.c` | 含 `av_live_init` / `av_live_get_view` / `av_hw_init` / `av_hw_tick` / `av_hw_haptic_pulse` / IMU 事件逻辑；**不出现**大写 `LIVE` 字符串字面量或代码独立词（注释与普通字符串内容不误报；`OLIVE`/`live` 不误报）；仍保留大写 `"DEMO"` 字面量（`verify_firmware.py` static contract） |
| `CMakeLists.txt` | `SRCS` 含 `av_live.c`、`av_hw.c`；`REQUIRES`/`PRIV_REQUIRES` 含 `esp_iris`、`nvs_flash`、`examples_common` |
| `game.sim.json` | 合法 JSON / schema `raylib-lite-game-sim/v1`；列有 `components/app_game_runtime/av_live.c` 与 `av_hw.c`；所有 `sources` 文件存在 |
| 四屏顶栏 | `av_main_screen.c`、`av_detail_screen.c`、`av_hub_screen.c`、`av_about_view.c` 均含 `"LIVE"` 字面量、`live` 状态逻辑（`ui->live` 或等价）与 `"DEMO"` 回退 |
| 并行入口 | `bridge/av_bridge/push_device.py`、`bridge/tests/test_push_device.py`、`tools/qa_v06.py`、`docs/polish-v0.6.md`、`design/polish-v0.6/layout-audit.json` 存在且非空 |
| UI 资产 | 调用 `verify_ui_assets.py --json`，汇总 CJK 白名单/字体覆盖/对比度/安全区结果（预期 0 ERROR） |

`--self-test` 自检 40 项断言，覆盖：合规样本全 PASS；runtime `"LIVE"` 字符串/独立大写词 FAIL、注释不误报；缺 packet 字段/错误 static assert/错误 stale ticks/错误 service id；`av_live.h`/`av_live.c`/`av_hw.c` 缺失 PENDING；host 分支 esp_iris/board 引用 FAIL；缺 CMake 源 FAIL、未改 CMake PENDING；game.sim 缺条目/缺文件/坏 JSON；四屏部分/全部缺失；并行入口缺失；UI 资产 exit!=0 记录；CLI 默认 vs `--strict` 退出码与 JSON/MD/log 输出。

## 3. 当前状态（D8 运行快照）

- 上次生成：`2026-12-22T14:11:54+08:00`（`static-contract.json` 为准，后续重跑会覆盖）。
- 固件工程：`D:\Mosaico\agent_vane_ws\projects\token_dial`；`strict=false` 时 **PASS_WITH_PENDING**，exit 0（17 PASS / 0 FAIL / 6 PENDING）。
- 当时 PENDING：`av_hw.c` 尚未落盘（`av_hw_c_file/functions/host_isolation`、`game_sim_sources` 因 av_hw.c 缺失）；`docs/polish-v0.6.md`、`design/polish-v0.6/layout-audit.json` 尚未落盘（D6 并行中）。
- 已 PASS：`av_live.h` 常量/64B packet 布局/静态断言、`av_live.c` 符号与设备/host 分割、`av_ui_state_t.live` 与 init false、runtime 集成符号/无 `LIVE` 字面量/保留 `DEMO`、CMake SRCS+依赖、四屏 LIVE/DEMO 顶栏、D4 `push_device.py` 与测试、D5 `qa_v06.py`、`verify_ui_assets.py`（exit 0，0 ERROR，5 WARN）。
- 说明：D1-D7 仍在并行落盘；默认运行允许 PENDING。**主代理在所有 D1-D7 落盘后必须重跑 `--strict`，预期 0 FAIL / 0 PENDING / exit 0**，并更新本目录 `static-contract.*`；若 `--strict` 仍报 PENDING，按条目补齐后再继续 host sim / iris build。

## 4. 主代理最终验收清单与重跑命令

> 以下命令由主代理在 D1-D7 全部落盘、静态契约 `--strict` 通过后按顺序执行；D8 未执行其中任何项。设备命令必须通过官方 `python mosaico.py`（工作区 `D:\Mosaico\agent_vane_ws`），不要直接调用 `idf.py flash`/`esptool`/串口写操作；不要改 Desk/`homing` 或分区布局。

### 4.1 静态检查

```powershell
# 1) 静态契约自检 + strict（必须 exit 0）
python D:\Mosaico\token_dial\tools\verify_v06_contracts.py --self-test
python D:\Mosaico\token_dial\tools\verify_v06_contracts.py --strict
python -m py_compile D:\Mosaico\token_dial\tools\verify_v06_contracts.py

# 2) UI 资产 / CJK / 对比度 / 安全区（预期 0 ERROR；写到临时目录避免覆盖 v0.5 证据）
python D:\Mosaico\token_dial\tools\verify_ui_assets.py `
  --root D:\Mosaico\token_dial `
  --runtime-dir D:\Mosaico\agent_vane_ws\projects\token_dial\components\app_game_runtime `
  --out C:\Windows\Temp\opencode\token-dial-v06-assets --json

# 3) bridge 推送工具自测（无设备 / 不联网；按 D4 实际 CLI 为准）
cd D:\Mosaico\token_dial\bridge
python -m unittest tests.test_push_device -v
```

### 4.2 Host 仿真与固件静态 QA

```powershell
cd D:\Mosaico\agent_vane_ws

# Host 仿真：120 帧 headless，保存 state/log/帧
python -X utf8 mosaico.py game sim --project projects/token_dial --headless --frames 120 `
  --state-output D:\Mosaico\token_dial\evidence\firmware\v0.6\build\host-sim-state.json `
  *> D:\Mosaico\token_dial\evidence\firmware\v0.6\build\host-sim-v0.6.log

# 可选：verify_firmware 静态 + 模型 C 测试 + host sim（--quick 跳过 host sim）
python D:\Mosaico\token_dial\tools\verify_firmware.py `
  --project D:\Mosaico\agent_vane_ws\projects\token_dial `
  --out D:\Mosaico\token_dial\evidence\firmware\v0.6\verify-firmware
```

预期：host sim exit 0，`width=480`、`height=480`、`frames=120`，`host_render_ms` 记录且可接受（v0.5 基线约 0.5ms）；`verify_firmware` 的 runtime 静态检查 `LIVE literal=false`、`DEMO literal=true`（本工具的 `runtime_live_literal` 已提前约束）。

### 4.3 ESP-Iris 构建与 system-update 安装

```powershell
cd D:\Mosaico\agent_vane_ws

# Iris 构建（生成 system-update bundle；保留日志并复制到 v0.6/build/）
python -X utf8 mosaico.py game build --project projects/token_dial --target iris `
  *> D:\Mosaico\token_dial\evidence\firmware\v0.6\build\iris-build-v0.6.log
# 从 .codex-runs/mosaico/raylib-iris/token_dial-*/project/build/token_dial-system-update.irisfw
# 复制到 evidence/firmware/v0.6/build/ 并记录 SHA-256；
# 确认 app_version=0.6.0（版本号由主代理统一改，D8 未改）。

# 设备安装（先确认网关/设备所有权与当前 device-id；仅用官方 mosaico.py）
python -X utf8 mosaico.py iris system-update `
  --project projects/token_dial `
  --device-id 4553502d49524953010030eda0f4609e `
  --bundle D:\Mosaico\token_dial\evidence\firmware\v0.6\build\token_dial-system-update.irisfw `
  --timeout 900 --json *> D:\Mosaico\token_dial\evidence\firmware\v0.6\device\system-update-v0.6.log

# 安装后身份校验（app_version 应为 0.6.0，健康、crash_count=0）
python -X utf8 mosaico.py iris device-status --project projects/token_dial `
  --device-id 4553502d49524953010030eda0f4609e --json
```

预期：bundle 校验通过、`system-update` status succeeded / healthy=true、boot 后 `app_version=0.6.0`；v0.5 的 NVS 偏好保留（`live` 字段不持久化）。

### 4.4 全自动 QA（D5 `qa_v06.py` 落盘后）

```powershell
python D:\Mosaico\token_dial\tools\qa_v06.py --self-test
python D:\Mosaico\token_dial\tools\qa_v06.py --device --host --tag final
```

预期：ABOUT 导航修复（HUB→SYSTEM→row3→tap ABOUT，EN/ZH、横滑忽略、tap/long-press 返回）；LIVE 推送后顶栏 `● LIVE` 与 DEMO 像素可区分；停止心跳 >15s 后回退 `● DEMO`；host 6/6 回放与安全检查通过；Gateway 清理干净；最终设备停在默认 EN/NORMAL/MAIN/DEMO（或按 QA 约定恢复）。

### 4.5 Demo / LIVE 推送命令（D4 `push_device.py` 落盘后）

```powershell
# 快照来源：bridge/out/snapshot_<source>.json（或 --file 指定 mock/snapshot_*.json）
# 0) 干跑：只打印 128 hex / 校验 64B，不触碰设备
python D:\Mosaico\token_dial\bridge\av_bridge\push_device.py --once --source codex --dry-run --json

# 1) 单次推送（设备进入 LIVE，持续 15s = 450 ticks@30Hz）
python D:\Mosaico\token_dial\bridge\av_bridge\push_device.py --once --source codex `
  --project projects/token_dial --device-id 4553502d49524953010030eda0f4609e --json

# 2) 心跳重复推送（sequence 递增；测试结束 Ctrl+C 即停）
python D:\Mosaico\token_dial\bridge\av_bridge\push_device.py --source codex --repeat 6 --interval 5 `
  --project projects/token_dial --device-id 4553502d49524953010030eda0f4609e --json

# 3) 等价底层 RPC（64B = 128 hex；用于手工复核 service 0x2001 / method 1）
python -X utf8 mosaico.py iris rpc 0x2001 1 --project projects/token_dial `
  --device-id 4553502d49524953010030eda0f4609e --payload-hex <128位hex> --json
```

预期行为（手工/QA 验证）：

- 收到合法 `AVL1` v1 64B 包且 15s 内 fresh：顶栏右侧变 `● LIVE`（signal 绿点+文字），四屏（MAIN/DETAIL/HUB/ABOUT）一致；数据来自 packet（provider/phase/hero/week/eta/overage/age/reset_seconds/battery_soc/reset_clock/week_reset_clock），`demo=false`；倒计时按接收 tick 递减。
- 停止推送超过 15s（建议等待 ≥17s 以覆盖 tick 边界）：自动回退内置 DEMO（`● DEMO`，sync 青色）；再次收到合法新包（sequence 更高、字段合法）恢复 LIVE。
- 无效包（坏 magic/version/size/sequence 不回增/越界/非 ASCII clock）被拒绝且不破坏当前状态；重复/旧 sequence 拒绝。
- Demo 回退/复位：停止心跳等待超时即可观察 DEMO；或 `python -X utf8 mosaico.py iris restart --project projects/token_dial --device-id 4553502d49524953010030eda0f4609e --json`（清除 RAM 中 live 快照，重启后默认 DEMO；NVS 偏好保留）。
- 硬件触觉/IMU 不在自动脚本可观测范围：主代理可按需人工验证 tap/设置调整相位切换触觉脉冲（`haptics_on=false` 应无振动）、面朝下（accel z ≤ -0.70g 持续 0.8s）进入 SLEEP 预览、翻回（≥ +0.30g 持续 0.3s）或触摸唤醒。

### 4.6 回滚说明

- **首选（官方 system-update 回装 v0.5）**：v0.5 bundle 保留在 `evidence/firmware/v0.5/build/token_dial-system-update.irisfw`：
  ```powershell
  cd D:\Mosaico\agent_vane_ws
  python -X utf8 mosaico.py iris system-update --project projects/token_dial `
    --device-id 4553502d49524953010030eda0f4609e `
    --bundle D:\Mosaico\token_dial\evidence\firmware\v0.5\build\token_dial-system-update.irisfw `
    --timeout 900 --json
  ```
  NVS 偏好 blob 兼容（`live` 不持久化），无需清空 NVS/整片擦除。
- **仅清除 LIVE**：停止推送等待 >15s，或官方 `mosaico.py iris restart --project projects/token_dial --device-id <id> --json`；固件仍为 v0.6，重启后 `ui.live=false` 显示 `● DEMO`。
- **禁止**：整片擦除 flash、手工修改/重排分区、绕过兼容性检查、直接 `idf.py flash`/`esptool` 写设备、修改 Desk/`homing` 脚本或启动规则、触碰他人 Gateway/串口。若设备异常，先保留 `iris device-status`/日志/截图证据并走 `mosaico.py` 官方恢复流程。

## 5. 已知并行依赖与风险

- **D1**：`av_live.c`、`av_hw.c` 与 `av_live.h`（host stub 无 esp_iris；设备 `esp_iris_rpc_register`；`av_hw` 用 `raylib_lite_example_board_haptic_init/set`）。
- **D2**：`app_game_runtime.c`、`CMakeLists.txt`、`game.sim.json`（runtime 不出现大写 `LIVE` 字面量/独立词，保留 `"DEMO"`；CMake 加 `av_live.c`/`av_hw.c` 与 `esp_iris`；game.sim 加两文件）。
- **D3**：四屏顶栏 `LIVE`/`live`/`DEMO` 逻辑（已落盘）。
- **D4**：`bridge/av_bridge/push_device.py` + `bridge/tests/test_push_device.py`（已落盘；命令参数以 `--help` 为准）。
- **D5**：`tools/qa_v06.py`（ABOUT 导航修复 + LIVE 推送/回退验证；仅脚本+自测，主代理刷机后运行）。
- **D6**：`docs/polish-v0.6.md` + `design/polish-v0.6/**`（含 `layout-audit.json`、≥4 PNG、审计）。
- **D7**：`evidence/polish-v0.6/hw/README.md` + `report.md`（esp_iris/examples_common/IMU/haptic 静态预检）。
- **D8（本目录）**：`tools/verify_v06_contracts.py` + `evidence/firmware/v0.6/**`；并行期间默认运行记录 PENDING，主代理最终必须 `--strict` 全绿。
- 风险提醒：`verify_firmware.py` 仍会检查 runtime 的 `LIVE literal`（必须 false）与 `DEMO literal`（必须 true）；设备端编译注意 `esp_iris` 头路径/符号依赖与 `format-truncation` 告警（D7 预检）；`verify_ui_assets.py` 对新增中文/字号/对比度须保持 0 ERROR；host sim/iris build 若需改源码，改完重跑本脚本 `--strict` 与 `--self-test` 并更新 `static-contract.*`。

---

## 6. D5 QA v0.6 工具（`tools/qa_v06.py`）

> 维护：D5（QA v0.6）· 文件：`D:\Mosaico\token_dial\tools\qa_v06.py`（Python 3.12 标准库，import 复用 `qa_v03/qa_v04/qa_v05`）
> 状态：**仅脚本 + 自检完成，未运行设备 / 共享 build / 刷机 / 重启**；当前设备仍为 v0.5.0，主代理刷 v0.6 后执行最终命令。

### 6.1 命令

```powershell
# 静态自检（不碰设备 / Gateway / host build）
python D:\Mosaico\token_dial\tools\qa_v06.py --self-test

# 最终全流程（当前 v0.5 设备会以 expected-unsupported 跳过设备流程）
python D:\Mosaico\token_dial\tools\qa_v06.py --device --host --tag final

# 快速：仅对齐 + MAIN 基线 + ABOUT(EN/ZH) + LIVE + 关键屏 + final
python D:\Mosaico\token_dial\tools\qa_v06.py --device --quick --tag quick

# 跳过专门等待 >16s 的 live_expired_demo.png 截图（final 仍会等待/确认 DEMO）
python D:\Mosaico\token_dial\tools\qa_v06.py --device --skip-live-expiry --tag fast

# 仅分析已有截图，或仅 Host 6 replay
python D:\Mosaico\token_dial\tools\qa_v06.py --analyze --out evidence\firmware\v0.6\final
python D:\Mosaico\token_dial\tools\qa_v06.py --host --replay all --tag host-check
```

默认输出 `evidence/firmware/v0.6/<tag>/`：`device_matrix.json`、`host/host_results.json`、`analysis.json`、`summary.md`、`run.json`、`environment.json`、`run.log`、`logs/`（每次 probe 截图、`gateway.log`、`cleanup.json`）。设备截图含全部 v0.5 回归矩阵 + `about.png`/`about_zh.png` + `live_codex.png`/`live_heartbeat.png`/`live_expired_demo.png` + `final_main_en.png`。

### 6.2 关键参数

- `--device` / `--host` / `--analyze`（都不给时等同三者）；`--skip-device`。
- `--quick`：跳过完整 v0.5 矩阵（MAIN phases / ZH / large / 低电 / AOD·SLEEP / DETAIL / subpage tour / NVS / 中文 DETAIL），只做 `start_align_main → align_language_en → align_phase_normal → main_baseline(main_normal_en.png) → about_en → about_zh → restore_language_en_final → live_codex → live_expiry → final_main_capture`。
- `--skip-live-expiry`：跳过 `live_expired_demo.png` 的专门等待与判定；`final_main_capture` 仍会在必要时等待过期并验证 DEMO（不会以 LIVE 状态结束）。
- `--live-expiry-wait` 默认 `16.5` 秒（必须 > 15s = `AV_LIVE_STALE_TICKS=450@30Hz`）；`--live-settle` 默认 `1.0`；`--live-heartbeat-count` 默认 `3`；`--live-heartbeat-interval` 默认 `1.0`；`--live-source` 默认 `codex`。
- `--no-about-zh`、`--zh-detail`、`--skip-nvs`、`--force-v06`（绕过 `app_version >= 0.6` 检查，仅调试用）、`--device-id`、`--workspace`、`--project`、`--iris-python`、`--iris-script`、`--screenshot-method`、`--gesture-wait`、`--long-press-hold`、`--hold-settle`、`--cleanup-wait` 等沿用 qa_v05 语义。

### 6.3 相较 v0.5 的修复 / 新增

1. **ABOUT 根本修复**
   - v0.5 的失败根因是 `qa_v05.extract_features` 把 ABOUT 屏的隐私卡/指南卡当成 2 个左侧行 cluster，且只有 cyan topbar 分支，导致真实 ABOUT 被误判为 `subpage rows=2`（证据日志 `about_108` 实际已是 ABOUT 屏）；同时 ABOUT 导航没有显式的 SYSTEM 4 行校验。
   - v0.6 新增专用 `is_about_geometry` / `about_probe`：验证顶栏 accent（DEMO cyan / LIVE green）、非黑比例 `0.45..0.80`、标题 ink `250..1700` 且 bbox 高度 >=12、内容 signal 绿约 `60..750`（隐私卡 accent bar）、2 个卡片 cluster（首 cluster y0<=125 且绿>=60，次 cluster y1>=300）、selected_row=0、无表盘环/非 DETAIL、版本标签 box（ink<=320, bh<=12），并在 `classify_screen_v06` 中先于 subpage 判定 ABOUT。
   - 导航 `enter_system_row4_v06`：从 MAIN 进入 HUB 后每一步都读取真实截图的 `selected_row`/cluster 几何/绿色像素确认 SYSTEM row4；tap 后若 `screen != subpage` 或 `rows != 4` 则发送 raw-pointer 长按回 HUB（必要时回 MAIN 重进 HUB）并最多重试 3 次，绝不依赖内存 tracker。
   - `move_system_row_to_v06`：从任意 SYSTEM sub_row 用 `swipe_up/swipe_down` + 每步 probe 校验到 row3；从 row0 时优先 `swipe_down` 一步 wrap 到 row3，其他情况由首步 probe 标定方向后逐步验证 `(cur±1) mod 4`。
   - `about_en`：验证 EN、转场后 ABOUT probe、截 `about.png`、`swipe_left` 与 `swipe_right` 均被忽略仍为 ABOUT、tap 返回 SYSTEM rows=4 sel=3、再次进入后 raw-pointer 长按返回 SYSTEM sel=3。
   - `about_zh`（可选，默认执行）：经 SYSTEM row0 的 value-bbox 语言探针切到 ZH，重进 SYSTEM row3 → ABOUT，截 `about_zh.png` 并验证语言/返回；随后由 `restore_language_en_final` 恢复 EN。
2. **LIVE/DEMO 感知探针**
   - 顶栏右下区域同时统计 cyan（`DEMO`/SYNC）与 signal green（`LIVE`）像素，输出 `topbar_mode = live|demo|unknown`；`classify_screen_v06` 接受 cyan 或 green accent（修复 LIVE 时 topbar 无 cyan 导致 MAIN 被判 `unknown_ui`）。
   - `green_content = green_pixels - topbar_green`，避免 LIVE 顶栏绿点/文字干扰内容 accent 判定。
3. **LIVE 验收（D4 `push_device.py`）**
   - 通过 `python -m av_bridge.push_device --source codex --once`（cwd=`bridge/`，`--help` 动态探测并只在支持时追加 `--workspace/--project/--device-id/--json`）；缺失或失败记录 FAIL 并继续清理，不崩溃。
   - 等 1s 后截 `live_codex.png`；像素检查：顶栏必须 LIVE 绿（cyan<=40）、MAIN 屏、PACE 黄色 caution（yellow 600..4000、内容绿<=700）、表盘 52% 扫弧（实测校准 `~53.3%`，驱除 DEMO CODEX PACE 59% `~60.3%` 与 NORMAL 64% `~65.3%`）、provider 文本宽度 <=140（`CODEX · 5H` 短于 `CLAUDE CODE · 5H` 的 ~156px）、与 `main_normal_en.png` 内容差异 >=2000 像素（>=2%）、与 DEMO CLAUDE PACE 参考的 provider 区/周条区/内容区均有差异（验证 packet 的 provider=codex、week=67%、hero=52% 而非 DEMO CLAUDE 41%/clock 23:36）。
   - 心跳：`--help` 支持 `--repeat` 时发 `--repeat 3 --interval 1`，否则 `--once` 3 次间隔 1s；截 `live_heartbeat.png` 并再次确认 LIVE+PACE+52%+相同画面。D4 的 `--source` 路径每次从快照 `sequence=102` 起发，若设备已有更高 sequence 会静默返回状态字节 1；脚本检测未变 LIVE 时会用 `--file` 指向系统临时目录中的快照副本（仅把传输 `sequence` 提升到当前 Unix 秒，其他 packet 数据不变）重试，心跳沿用该副本，结束后删除临时文件。D4 `--dry-run` 已核对 mock codex 字段：provider=1/phase=1/hero=52/week=67/eta=40/reset_seconds=11528/reset_clock=23:38/week_reset_clock=MON 00:00。
   - 过期回退：默认停止推送并等待 >15s（默认 16.5s，探测最多再等 6s），截 `live_expired_demo.png`，验证顶栏回 DEMO cyan（green<=30）、视图回 DEMO CLAUDE NORMAL（绿内容>=800、yellow<600、64% 扫弧、provider 宽>=145），与 `live_codex.png` 明显不同且与开始时的 `main_normal_en.png` 内容差异 <=5%。
   - 最终 `final_main_capture` 再次保证 DEMO、EN、NORMAL、ACTIVE、USB、large_type=false、hub_row=0（必要时经 HUB 探针重置并记录），截 `final_main_en.png` 并对保存图复跑全部判定。
4. **v0.5 回归矩阵复用**
   - 默认全流程直接调用 `qa_v05` 的步骤函数（MAIN 5 相态+回绕、HUB/中文 main_zh、DISPLAY 大字开/关、低电 4%、SYSTEM 电源预览 AOD/SLEEP/DIM 唤醒、DETAIL 三标签、subpage tour 6 页、in-session NVS reduce_motion、DETAIL 中文可选），宿主共享 v0.5 的 probe/SYSTEM row 语言/电池/`step_*` helper；所有 probe/capture 使用 v0.6 抽取与分类器。
   - Host 复用 `qa_v04.run_host_mode_v04` 的 120 帧 + 6 replay，并附加 v0.6 ≤1ms render 目标记录；分析器 `run_analysis_v06` 使用 v0.6 解释（ABOUT 正确识别、解释中包含 topbar_mode/live/green_content）。
   - Gateway 清理完全沿用 qa_v03 的严格顺序：release owned device → taskkill 自己的 `mosaico.py iris run` PID 树 → 被动 `iris status` 等空闲关闭 → 仅在需要时 `iris reconcile`；**从不 restart/刷机/直接串口**，不抢占他人的 Gateway（preflight 见 running 即 skipped-busy）。
   - 设备版本 <0.6.0 跳过为 `expected-unsupported`（不跑旧设备矩阵）；`--force-v06` 可覆盖。

### 6.4 自检结果（D5 本地，2026-12-22）

- `python -m py_compile tools/qa_v06.py`：通过。
- `python tools/qa_v06.py --self-test`：**32/32 通过**，覆盖：DEMO/LIVE 顶栏判定、LIVE 主屏分类（cyan_topbar=0）、基于 v0.5 真实图的环扫弧 64%/52% 校准、provider 宽度探针、LIVE codex 验收正例/反例（仅换 LIVE 徽标但 provider 仍为 CLAUDE CODE 的拒绝；DEMO NORMAL 换 LIVE 徽标拒绝）、心跳验收、过期 DEMO 回退验收与仍 LIVE 拒绝、真实 `about_en/about_zh` 通过而 PAIR 2 行失败、带 LIVE 顶栏的 ABOUT 仍可识别、合成 ABOUT EN/ZH、D4 帮助解析/once/repeat/--file 命令构造与缺失工具诚实 FAIL、递增 sequence 临时快照副本、CLI 解析、Mock 驱动 ABOUT EN/ZH 端到端（验证 SYSTEM row4→row3→ABOUT→横滑忽略→tap/长按返回）、2 行 PAIR 帧拒绝。
- 另在 C:\Windows\Temp\opencode 临时 mock 验证（非仓库文件）：完整 20 步 v0.5 核心流程（30 张图）与 LIVE→过期→final 流程在 mock 下通过，证明 step 集成无签名/键名错误；**未运行真机与 host build**。

### 6.5 待实机验证风险

- **LIVE 视觉阈值**：颜色/几何阈值来自 v0.5 真实截图与 D3 已落盘的 `AV_COL_SIGNAL` 顶栏代码；若 D3 文字/点像素数或字体渲染差异导致 `topbar_green < 60` 需微调 `TOPBAR_ACCENT_MIN`。环扫弧判定按 480×480、中心 (239.5,212)、半径 136..154 采样，依赖 v0.6 不改变表盘几何。
- **D4 行为**：脚本按 D4 实际 `--help` 探测参数并适配 `--repeat/--file`；若主代理改动 D4 CLI 选项名或 `--repeat` 语义，需同步核对 `build_push_command`。D4 默认 `--source codex` 读 `bridge/out/snapshot_codex.json`（当前与 `mock/snapshot_codex_pace.json` 内容一致）；若 bridge/out 被真实采集覆盖为其他 provider/state，LIVE 像素验收会诚实失败（不伪造）。
- **序列号跨次运行**：已加 `--file` 临时快照提升 sequence 的回退；若 D4 未来拒绝 `--file` 或设备不按 `sequence > last` 接受，需主代理核对。D1 对重复 sequence 返回状态字节 1（RPC 仍 OK），`--repeat 3` 首次重发 102 会被静默忽略，后两个递增包会刷新；脚本通过实际 LIVE 截图判定，不依赖 D4 退出码单独下结论。
- **过期时间边界**：设备 30Hz tick 可能轻微漂移；默认等 16.5s 并在之后最多轮询 6s，若真实 tick 偏差大需加大 `--live-expiry-wait`。`--skip-live-expiry` 只省专门截图等待，final 仍等待 DEMO。
- **动画/倒计时**：expiry 与 baseline 比较允许内容变化 <=5%（覆盖倒计时秒数变化、cap glow 呼吸）；若屏幕存在更大面积动画可能需放宽。
- **硬件触觉/IMU、BQ27220/CO5300**：自动脚本无法观测振动、翻面 SLEEP/唤醒与真实电量；仅覆盖 UI/像素与实际 RPC 包链路，硬件项需主代理按 D8 清单人工验证。
- **设备状态**：脚本不 restart/刷机；若前次中断遗留非默认界面，由 probe 驱动导航恢复；如设备异常请先用 `mosaico.py iris device-status` 留存证据并按官方流程处理（勿直接串口/擦片）。
