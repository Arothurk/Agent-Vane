# Token Dial 真机刷机记录（2026-12-21）

> **结论：未写入设备；`recover` 两次在 `mosaico-recover-flash` 的自动复位阶段失败（`write_completed=false`）。设备现运行原有 Homing 固件（COM8 / VID 303A PID 1001，HTTP 200）。备份已完成，Token Dial `.irisfw` 已构建。**

## 1. 设备与前置备份（已完成）

| 项 | 值 |
| --- | --- |
| MAC | `30:ed:a0:f4:60:9e` |
| 下载态 | COM7（303A:0020），由 `D:\Mosaico\tools\usb_enter_download.py --port COM8` 进入 |
| 运行态（刷机尝试后） | COM8（303A:1001），Homing HTTP `192.168.50.106/api/status` → 200 |
| NOR 备份 | `D:\Mosaico\backup\agent-vane-preflash\nor-16mb-preflash.bin`，**16,777,216 B**，SHA-256 `c35ca83e186dc2597a2bd68e7590f4ad78513abb0970fb084c396a73e99882a8` |
| NOR 备份日志 | `flash-id.log`（c8/4018/16MB）、`read-mac.log`、`read-flash.log`（303.5 s） |
| NAND 备份 | `D:\Mosaico\backup\agent-vane-preflash\nand\`，80 个文件 / 2,616,287 B；`router_rules/router_rules.json`、`desk/**`、`apps/desk_clock/**`、`homing/**` 均在 |
| NAND 备份异常 | 1 个文件 404：`/music/HAPPY MUSIC - Simon More - Happy Vibes.mp3`；其余 80 文件成功 |
| 清单 | `D:\Mosaico\backup\agent-vane-preflash\preflash-manifest.json`（副本：`evidence/firmware/device/preflash-manifest.json`） |
| 既有冻结包 | `D:\Mosaico\backup\20261221-freeze\` 未改动 |
| 写入操作 | **无**（仅只读备份、进入下载态复位、官方 `recover` 尝试） |

`doctor --json` 已通过（esp-iris 环境就绪）；`recover --dry-run --json` 通过（reviewed bundle `0.5.1` 已验证，Recovery ABI 兼容，`hardware_mac` 校验匹配）。

## 2. `recover` 尝试

### 尝试 1
- 命令：`python -X utf8 mosaico.py recover --project projects/token_dial --hardware-mac 30:ed:a0:f4:60:9e --json`
- 结果：`exit_code=5`，`error="operation_failed"`，`write_completed=false`
- operation_id：`aafb8cdf-3410-4093-ab46-205ff61e13e6`
- 证据：`recover.log`、`logs/recover-attempt1-raw.log`
- 过程：ROM 探测成功（读取 MAC 匹配）；`mosaico-recover-flash` 执行
  `esptool --chip esp32s31 -p COM7 --before=default-reset --after=hard-reset --no-stub write-flash ... --skip-flashed`
  时打开/连接 COM7 失败：`OSError(22, 'device does not exist')`；设备已重新枚举为 Homing 应用态 COM8。

### 尝试 2
- 重新执行 `usb_enter_download.py --port COM8` → COM7（303A:0020）后重试
- 结果：`exit_code=5`，`error="operation_failed"`，`write_completed=false`
- operation_id：`a4985a09-1475-4181-aa96-c5769c5cd8b2`
- 证据：`recover-attempt2.log`、`logs/recover-attempt2-raw.log`、`logs/recover-attempt2-flash-stderr.log`、`logs/recover-attempt2-flash-stdout.log`
- 过程：探测再次成功；`mosaico-recover-flash` 阶段 `ClearCommError failed (PermissionError(13, '设备不识别此命令'))`，同样在写入前失败；设备回到 COM8 / Homing HTTP 200。

## 3. 判断与未执行项

- 两次失败均发生在官方 CMake/esptool 目标的自动复位/连接阶段，**未进入写 flash 阶段**，`write_completed=false`；随后设备回到原 Homing 固件并正常提供 HTTP 200，NOR 备份为原始状态对照。
- 文档 `docs/mosaico-tech/software/native-app-and-flash.md:559` 已记录同类环境现象：本机 IDF CMake/esptool 的刷前自动复位会把设备踢出下载模式（与 Homing 工具链文档一致）。`recover` 的 `mosaico-recover-flash` 使用 `--before=default-reset --after=hard-reset`，对当前“有效 Homing 应用 + 软件进入下载态”的设备复位后回到 Homing，COM7 消失。
- 未采取绕过官方 CLI 的直接 esptool 写入（工具/AGENTS 规则禁止）；未执行 `erase-flash`、未格式化 NAND、未 `iris system-update`（前置 Vibe Mode 未建立）。
- **下一步需要**（任一）：
  1. 按官方手册在设备旁配合物理 BOOT 按键（GPIO61）保持/进入下载态后再跑 `mosaico.py recover`，或在 Gateway 允许手动恢复时按其提示完成物理步骤；
  2. 等待/更新官方工具对 Windows 软件下载态 `--before=no-reset` 的兼容修复后重试 `recover`；
  3. 若需先回到原本地 Homing 设备状态：当前已经在 Homing 运行态，无需恢复；如需使用冻结包重刷，按 `D:\Mosaico\backup\20261221-freeze\README.md`（另行明确授权）。

## 4. 后续安装命令（待 Vibe Mode 建立后）

```powershell
python -X utf8 mosaico.py iris system-update --project projects/token_dial `
  --bundle "D:\Mosaico\token_dial\evidence\firmware\build\token_dial-system-update.irisfw" --json
```

验收仍需：`iris device-status --json`、`iris logs`、`iris screenshot`，确认同一 Device ID 正常进入 Vibe Mode → 安装 Token Dial → 启动并截图，再人工验证 tap 切 7 阶段与左右滑切 3 来源。当前 `evidence/firmware/qa/verification.json` 为 Host 仿真 + `.irisfw` 校验，不含真机刷写。
