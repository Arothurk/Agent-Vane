# Token Dial 真机安装与验证记录（2026-12-21）

> **最终结论：成功。** 官方 `mosaico.py recover` 安装 Vibe Mode `0.5.1` 基线，`iris system-update --bundle` 安装 Token Dial `0.1.0`；真机运行正常，三张交互截图与重启恢复截图验证通过。设备当前运行 Token Dial 默认主屏（`CLAUDE CODE · 5H / NORMAL / 64%`）。

## 1. 设备与刷前备份

| 项 | 值 |
| --- | --- |
| Device ID | `4553502d49524953010030eda0f4609e` |
| 硬件 MAC | `30:ed:a0:f4:60:9e` |
| 初次下载态 | COM7（303A:0020），由手动进入下载模式（后续失败排查见 §3） |
| NOR 备份（刷前） | `D:\Mosaico\backup\agent-vane-preflash\nor-16mb-preflash.bin`，16,777,216 B，SHA-256 `c35ca83e186dc2597a2bd68e7590f4ad78513abb0970fb084c396a73e99882a8` |
| NAND 备份（刷前） | `D:\Mosaico\backup\agent-vane-preflash\nand\`，80 文件 / 2,616,287 B；含 `router_rules/router_rules.json`、`desk/**`、`apps/desk_clock/**`、`homing/**`；1 个音乐文件 404 |
| 清单 | `preflash-manifest.json`（`D:\Mosaico\backup\agent-vane-preflash\` 与 `evidence/firmware/device/` 各一份） |
| 既有冻结包 | `D:\Mosaico\backup\20261221-freeze\` 未改动 |
| 环境 | `doctor --json` 通过（ESP-IDF 7b9cc1ac / esp32s31 / ESP-Iris host 依赖 ready） |

## 2. 安装结果

### 2.1 Vibe Mode 基线（官方 `recover`）
- 命令：`python -X utf8 mosaico.py recover --project projects/token_dial --json`（**不传 `--hardware-mac`**，见 §3）
- 结果：`exit 0`, `ok=true`, `status=succeeded`, `recovery_version=0.5.1`, `source=reviewed`, `bundle_verified=true`
- operation_id：`952fd935-ba91-4bf4-b9b9-34081678762d`
- 写入前 Vibe Mode boot_id：`12983791668097764639`
- 证据：`recover-attempt4.log`（此前失败尝试日志 `recover.log` / `recover-attempt2.log` / `recover-attempt3.log` 仍保留）

### 2.2 Token Dial 应用（官方 `iris system-update`）
- 命令：`python -X utf8 mosaico.py iris system-update --bundle "D:\Mosaico\token_dial\evidence\firmware\build\token_dial-system-update.irisfw" --json`
  - 注意：`iris system-update` 的 `--bundle` 不能与 `--project`/`--skip-build` 同用；首次带 `--project` 被 `selection_error` 拒绝（未写设备），去掉后成功。
- 结果：`exit 0`, `ok=true`, `status=succeeded`，应用 `token_dial` `0.1.0`
- operation_id：`082fb2d8-94d8-4dea-abf6-9d54857ffe5b`
- bundle：`partition-table.bin`（4096 B，sha256 `8d28cdde…59a6`）+ `ota_0.bin`（839,120 B，sha256 `7cd2835a…8ab9`）；bundle archive sha256 `5d913e58…54d4`（与 `.irisfw` 一致）；Application validation 通过（ELF sha256 `f6f57996…f6e3`）
- 安装后 boot_id：`7486431823420515508`（新于 Vibe Mode boot_id）
- 证据：`system-update-attempt2.log`、`logs/system-update-attempt2-raw.log`

### 2.3 设备状态（`iris device-status --json`）
- 同一 Device ID `4553502d49524953010030eda0f4609e`，`firmware_mode=normal`，`project_name=token_dial`，`app_version=0.1.0`，`firmware_sha256=f6f57996f0ebc72698c6b08a3d90598173945269efbbd92ed04ac3a53264f6e3`
- `chip_target=esp32s31`，`layout_id=mosaico-retained-test-2m-v2`，`recovery_abi=2`，`crash_count=0`，`free_spiram≈14.6 MB`，`state=idle`
- 证据：`device-status.json`、`device-status-final.json`

## 3. 失败排查（为何前三次 `recover` 失败）

- 尝试 1–3（均带 `--hardware-mac 30:ed:a0:f4:60:9e`，其中前两次用 `usb_enter_download.py` 软件进入下载态、第三次手动下载态）：
  - 均在 `mosaico-recover-flash` 阶段失败（`exit 5`、`operation_failed`、`write_completed=false`），错误先为 `OSError(22, device does not exist)`，后为 `ClearCommError failed (PermissionError(13, …))`；未写入 flash。
  - operation_id：`aafb8cdf-3410-4093-ab46-205ff61e13e6`、`a4985a09-1475-4181-aa96-c5769c5cd8b2`、`a3f37717-e8ca-4de0-814f-c128591b41fe`。
  - 根因：带 `--hardware-mac` 会触发一次独立的 `esptool read-mac` 探测；ESP-Iris 文档注释（`components/esp_iris/tools/iris_usb_flash/ports.py:193`）明确说明 **关闭独立的 esptool read-mac 会话会把 S31 从 ROM 下载态复位出去**（即使 `--after=no-reset`），随后写入目标无法再打开 COM7。
- 尝试 4（手动下载态 + **省略 `--hardware-mac`**，由工具自动识别单一 ROM 口）：跳过独立 read-mac 探测，直接进入写入目标，`recover` 成功。
- 结论：在此环境/固件下，`mosaico.py recover` 应**省略 `--hardware-mac`**，避免额外的 esptool 探测复位下载态。

## 4. 真机交互验证（ESP-Iris pointer RPC → 应用触摸输入）

通过本地 Gateway `ctl input` 注入标准化 begin/moves/end 手势（与真实触摸共用 pointer RPC 路径），并逐次用 `iris screenshot` 抓取 480×480 设备帧：

| 操作 | 设备画面结果 | 证据文件 |
| --- | --- | --- |
| 初始/基线 | `TOKEN DIAL // 01`、`● DEMO`、`CLAUDE CODE · 5H`、**64%**、`OUT ≈ 23m`、`CRUISE`、`RESET 02:14:08 -> 22:40`、`WK 41% · MON 00:00` | `device-main.png`（5,150 B，SHA-256 `19f5d17e…4689`） |
| tap（中心） | `CLAUDE CODE · 5H`、**52%**、`OUT ≈ 40m`、`EASE OFF`、`RESET 03:10:08 -> 23:36` | `device-after-tap.png`、`gesture-tap.json` |
| 右滑 | `CODEX · 5H`、**59%**、`OUT ≈ 45m`、`EASE OFF`、`RESET 03:40:08 -> 00:06`、`WK 67%` | `device-after-swipe-right.png`、`gesture-swipe-right.json` |
| 再右滑 | `OPENCODE · 5H`、**45%**、`OUT ≈ 33m`、`EASE OFF`、`RESET 02:40:08 -> 23:06`、`WK 70%` | `device-after-swipe-right-2.png`、`gesture-swipe-right-2.json` |

- 三来源 + 阶段切换均在真实 480×480 屏幕帧中确认；`.irisfw` 内的样例表与渲染结果一致。
- 测试过程中因测试脚本强制结束了自建 `iris run` Gateway，留下 orphaned ownership；已用官方 `mosaico.py iris reconcile --device-id 4553502d49524953010030eda0f4609e --project projects/token_dial --json` 清理（`{"reconciled":"device:4553502d49524953010030eda0f4609e"}`），随后 `screenshot` 正常；证据 `reconcile.json`、`device-after-reconcile.png`。未触碰其他项目 Gateway。

## 5. 重启恢复默认状态

- 命令：`mosaico.py iris restart --project projects/token_dial --json`
- 结果：`exit 0`, `status=succeeded`, `reconnected=true`，boot_id `7486431823420515508` → `12210142247374010710`
- 重启后截图 `device-after-restart.png` 与初始基线 `device-main.png` 字节级相同（同 SHA-256 `19f5d17e…4689`，均为 5,150 B），确认应用重新启动、模型恢复默认 `CLAUDE CODE / NORMAL / 64%`；`device-status-final.json` 确认同一 Device ID、应用健康、`crash_count=0`。
- 证据：`restart.json`、`screenshot-after-restart.json`、`logs/restart-raw.log`

## 6. 当前设备状态与限制

- 设备当前运行 **Token Dial `0.1.0`**（normal app），Vibe Mode `0.5.1` 保留在 `vibe_mode`；原 Homing 固件/分区已按预检说明被替换，可在需要时用 NOR 备份或 `backup\20261221-freeze` 回滚（另行明确批准）。
- 刷机流程未执行整片擦除、未主动格式化/写入 NAND 文件；NAND 备份保留。
- 已验证范围：固件启动/渲染、tap 切 phase、横滑切来源（右滑两次覆盖三来源）、重启恢复默认、截图/状态/重启日志。
- 仍属后续阶段（未实现或未验证）：实时 Host Bridge 数据输入（当前为固件演示样例表）、中文点阵、AOD/DIM/SLEEP/DND、设置 Hub、Runway Log 持久化、BQ27220 电量/低电条、声音/触觉、物理手指触摸与功耗/烧屏/温度等 Wave 0 项目。触摸验证走 ESP-Iris pointer RPC 注入，未替代物理触摸/面板实测。
