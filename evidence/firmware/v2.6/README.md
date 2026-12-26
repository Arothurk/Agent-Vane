# Token Dial v2.6 证据索引（ZERO SWEEP 启动动画 + NIGHT DIAL 待机画面）

设备 `4553502d49524953010030eda0f4609e` · app `2.6.0` · 安装后 boot `6619294014440398376` · `crash_count=0` · WebUI 2.6（`http://127.0.0.1:8791`）

> 设计依据：`docs/research-boot-animation.md`（ZERO SWEEP）与 `docs/research-standby-screen.md`（NIGHT DIAL）；实现说明 `docs/polish-v2.6.md`。

## 构建与安装

| 项 | 值 |
| --- | --- |
| 构建命令 | `python mosaico.py game build --project projects/token_dial --target iris`（workspace `D:\Mosaico\agent_vane_ws`；版本变更后删除生成的 `project/build/sdkconfig` 做完整 reconfigure，随后增量复构建） |
| 构建结果 | exit 0，firmware **2.54 MiB**；最终增量 build warnings=1（既有组件/CMake 校验 warning，无 C 编译错误） |
| 构建日志 | `build/iris-build-v2.6.log` |
| Bundle | `build/token_dial-system-update.irisfw`，**1,572,158 B**，SHA-256 `0D8AFA25818DD6C0243CCAFC4EE0BE47CE894D8E6151224B4CB0378F06F762C7` |
| 目标应用 | `token_dial.bin` **2,663,136 B**，SHA-256 `4DCFD81758709CEBA599C465FD8EB96971E88D85B2B5FFFDBB145F4AAE76C0AA`，version `2.6.0` |
| ELF | **17,021,260 B**，SHA-256 `C6DA36ACE2A52851C91A654AD545DBC219AC57804921E330DE9D8781D0C0587A` |
| 安装 | 官方 `mosaico.py iris system-update --bundle ... --device-id 4553502d49524953010030eda0f4609e` → `iris system-update: succeeded`（validation healthy）；日志 `../install-v26.json`；boot `12892907472418291575 → 6619294014440398376`，app 2.6.0 / crash 0 / online |
| WebUI | 重启 `host_supervisor` 子进程后 `/api/health` version `2.6`、`/api/device` app `2.6.0` online、push service running |

## Host / 静态验证（2026-12-26 实际运行）

- **`build/verify_firmware-final.log` + `build/verify/`**：**9/9 PASS**；`model_test` **460 checks**（boot 曲线/时序 + standby 时钟外推/回绕/120s/30min/夜间/亮度/相位/自动状态机）；`host_sim` 120 frames exit 0；gesture replay（boot 后第 34 帧起）：`tap=e77a29e78d20`、`swipe_right=2f95b89dd6cb`、`swipe_left=1eebcb608198`（互异且异于基线）。
- **`build/host_boot-run.log` + `build/host_boot/`**：`tools/verify_boot_standby.py` → **20/20 PASS**（23 次官方 `mosaico.py game sim` headless）；覆盖 boot 基帧/安全区/右上状态角为空、轨道刻度描出、铭牌进出、accent 探针中段、p=30 交接、触摸跳过吞按释放、下一次 tap 正常、reset 不重播、手动 AOD/DIM/SLEEP DEMO 预览、SLEEP 纯黑+点击唤醒保留 SYSTEM、面朝下 IMU 0.8s→SLEEP、触摸唤醒吞 tap、无数据 idle tick 1828 vs 1829→SLEEP、触摸重置倒计时。
- **`build/host_standby-run.log` + `build/host_standby/`**：`tools/verify_standby_frames.py` + `tools/standby_harness.c` → **15/15 PASS**（14 个真实 runtime 模块场景）：LIVE FULL/LITE 日/夜亮度 30/20/20/15、DND glyph、STALE 45s/130s、UNPAIRED、自动 60s→DIM、自动 300s→LITE（`aod_enabled=true`）/SLEEP（off）、AI 键 boot 跳过/待机唤醒只消费/长按 30+ tick 不录音/释放后再按进 AGENTS、帧门控（重复帧 0 提交、60s 内数值延后、分钟边界 1 帧、SLEEP 1 黑帧后 0 帧且忽略数据）、STATIC PLATE 与 5 档 accent 颜色。
- **`build/verify_v06_contracts-final.log` + `build/contracts/`**：`--strict --skip-ui-assets` **22/22 PASS**（NVS/AVL1/AVC1 布局未变；runtime 无 LIVE 字面量；CMake/game.sim 清单含 `av_boot.c`）。
- **`build/verify_ui_assets-final.log` + `build/ui_assets/`**：**PASS_WITH_WARNINGS**（exit 0，errors=0 warnings=5，与 v2.5 既有 warning 相同；新代码仅用 theme token，无新 hex/字体）。
- **`build/bridge-tests-final.log`**：**316 tests OK**（WebUI health 期望 2.6；设计页本地/CSP 测试保持）。
- **`qa_v20 --self-test` 24/24、`qa_v21 --self-test` 10/10**。
- 产物 `build/token_dial.bin` / `token_dial.elf` 不入库（仅记录大小与 SHA-256）。

## 真机验证

- **`device/boot_standby_device_check.json` + `device/verify_boot_standby_device.py` + `device/boot_standby_device.log`**：**24/24 PASS**：
  - 普通启动：`av_boot: start tick=0 mode=normal` → `av_boot: handoff tick=30 elapsed=30 mode=normal reason=handoff`（约 1003 ms），start→handoff 窗口 0 行（无音频/触觉/亮度/ES8311），交接后截图 `device/boot_after_handoff_main.png` 为 MAIN LIVE；
  - reduce_motion 启动：`start ... mode=reduce_motion` → `handoff tick=12 elapsed=12 ...`（约 422 ms），`device/boot_reduce_motion_after.png`；
  - 手动 NIGHT DIAL LIVE（真实 OpenCode 数据 97%）：LITE 日 20:25 `brightness=20 applied`、LITE 夜 23:00 `brightness=15 applied` + DND glyph、FULL 夜 `brightness=20 applied` + DND glyph、FULL 日 `brightness=30 applied` 无 glyph；截图 `device/standby_live_{lite_day,lite_night,full_night,full_day}.png`；
  - SLEEP：`enter mode=sleep auto=0` → `brightness=0 applied` → `frame mode=sleep` 恰 1 帧；`device/standby_sleep.png` 全黑；新数据到达后 sleep 帧数仍为 1；
  - AI 键（RPC TAP 注入）：SLEEP 中 `av_standby: wake` → `brightness=100 applied`，截图 `device/standby_ai_wake_system.png` 回到 SYSTEM 子页（非 AGENTS），唤醒窗口无 haptic/audio/ES8311；
  - STALE：LIVE 后 17.5 s 无新包 → `device/standby_stale_full.png` 珠链环 + STALE + `~97%` + 灰时钟 20:25，LIVE 绿色/cyan 像素 0；
  - 自动 idle 60 s：`av_standby: enter mode=full auto=1 tick=6272` → `brightness=30 applied` → `frame mode=full`，截图 `device/standby_auto_dim_stale.png`；触摸唤醒 `wake tick=6936` → `brightness=100 applied`，截图 `device/standby_auto_wake_main.png` 回 MAIN；
  - 恢复原偏好 readback 完全一致（brightness 100 / lang 1 / accent SIGNAL / 30D on / default 5H / sound off SOFT 35 / haptics on STANDARD / dnd true / face_dnd true）；结束设备 `2.6.0`、boot `9574722799223026291`、crash 0、online；push service 恢复 `sent=ok`。
  - 截图联系表 `device/device_contact.png`（同步 `design/polish-v2.6/device_boot_standby.png`）。
- **既有门禁回归**（全部 exit 0 / 恢复原偏好，详细见 `final/device-status-final.json`）：
  - `device/verify_hw_feedback.py` → `device/hw_feedback_check.json`：**21/21 PASS**（触觉 LIGHT 52%×80ms / STANDARD 80%×80ms、关闭静默、ES8311 提示音 soft/relay/音量、DISPLAY 70↔80 真实 `0x51` 亮度（hardware value 178/204）、恢复原偏好 readback 一致）；
  - `device/test_dnd_sound.py` → `device/dnd_sound_test.log`：**10/10 checks True**（23:00 静默、dnd off 放行、16:00 LIGHT/STANDARD/SOFT 放行、push 恢复 `sent=ok`）；
  - `device/stress_brightness.py` → `device/brightness_stress_console.log` + `device/brightness_stress_logs.txt`：**120/120 ok，err None，6.13 s**，`restore_ok=True brightness_after=100 prefs_match=True`，无死锁；
  - `final/qa_v20.json`（`qa_v20-console.log`）：**20/20 PASS**，WebUI 2.6 / app 2.6.0，boot `9574722799223026291`；
  - `final/qa_v21.json`（`qa_v21-console.log`）：**8/8 PASS**，官方 `iris restart` 后 boot `9574722799223026291 → 14919280185361410216`，app 2.6.0 / crash 0，hold push 重启显示 NVS STALE 后恢复 LIVE；
  - 最终状态：`final/device-status-final.json`（device `2.6.0` boot `14919280185361410216` online crash 0；`supervisor.hold` 不存在；push 最新 `sent=ok`；prefs brightness 100 / lang 1 中文 / accent SIGNAL / 30D on / default 5H / reduce_motion off / sound off SOFT 35 / haptics on STANDARD / dnd true / face_dnd true / aod_enabled false）。

## 文档 / 设计 / 发布

- 说明：`../../../docs/polish-v2.6.md`；设计可视化注记：`../../../docs/design-visualization.md`（页面 `/design` 状态更新为 `FW v2.6 IMPLEMENTED`）
- Host 联系表：`../../../design/polish-v2.6/host_boot_zero_sweep.png`、`host_boot_static_accents.png`、`host_night_dial.png`、`device_boot_standby.png`
- 发布记录：`../../release/v2.6-boot-standby.json`
- 计划：`../../../docs/superpowers/plans/2026-12-26-token-dial-v2.6-boot-standby.md`

## 复现命令

```powershell
# Host/静态（workspace 需 CC/PATH 含 .tools\host-cc\bin）
python -X utf8 tools\verify_firmware.py --project firmware\token_dial --out <abs-out>
python -X utf8 tools\verify_boot_standby.py --out <abs-out>
python -X utf8 tools\verify_standby_frames.py --out <abs-out>
python -X utf8 tools\verify_v06_contracts.py --strict --skip-ui-assets --out-dir <abs-out>
python -X utf8 tools\verify_ui_assets.py --out <abs-out>
cd bridge; python -X utf8 -m unittest discover -s tests
# 真机（官方 Gateway/CLI + WebUI 127.0.0.1:8791）
python -X utf8 evidence\firmware\v2.6\device\verify_boot_standby_device.py
python -X utf8 evidence\firmware\v2.6\device\verify_hw_feedback.py
python -X utf8 evidence\firmware\v2.6\device\test_dnd_sound.py
python -X utf8 evidence\firmware\v2.6\device\stress_brightness.py
python -X utf8 tools\qa_v20.py --out evidence\firmware\v2.6\final
python -X utf8 tools\qa_v21.py --out evidence\firmware\v2.6\final
```

## 边界

- 真实 CO5300 AOD（`0x39`）/局部刷新/`0x28+0x10` 熄屏/MCU 睡眠仍未验证且未接入；本版为软件 FULL/LITE/SLEEP + 已验证 `0x51`（30/20/15/0% 与夜间 20/15/20/0%）+ 帧门控。
- 自动 300 s→LITE/SLEEP、STALE >30 min 回退、面朝下锁存与物理 AI 长按由纯模型 + Host harness 覆盖；真机覆盖 boot 普通/reduce_motion 日志、FULL/LITE/SLEEP LIVE 日夜 + STALE 18 s + AI TAP 唤醒 + 60 s 自动 DIM + 触摸唤醒恢复亮度；未做真实 5 分钟等待、8h 烧屏、电流/功率计测量。
- 物理 AI 键尚未人工按压验证；`0x51=0%` 与面板熄屏的等价性/功耗不宣称；BQ27220 电量/充电、Vibe `timeout`、真实 ASR 仍属后续。
- 未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/`、NVS 布局/协议或主用户 OpenCode 会话。
