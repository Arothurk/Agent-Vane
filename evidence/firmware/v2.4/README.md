# Token Dial v2.4 证据索引

设备 `4553502d49524953010030eda0f4609e` · app `2.4.0` · 最终 boot `7828518493355811634` · `crash_count=0`
WebUI 2.4（`127.0.0.1:8791`）

## 构建与安装

| 项 | 值 |
| --- | --- |
| 构建命令 | `python -X utf8 mosaico.py game build --project projects/token_dial --target iris`（工作区 `D:\Mosaico\agent_vane_ws`，需 ESP-IDF 6.2 环境） |
| 构建结果 | exit 0，firmware 2.53 MiB，warnings 4（既有 ESP-IDF/wpa_supplicant CMake 包含目录校验警告，无 C 编译错误） |
| 构建日志 | `build/iris-build-v2.4.log`（同 `build-fix-pre/iris-build-v2.4-pre.log`） |
| Bundle | `build/token_dial-system-update.irisfw`，**1,564,441 B**，SHA-256 `DD6A08CB1F165A67D7A819AE4881435B3169D7D837CD07AC79D5DDD9EC796A23` |
| 目标应用 | **2,651,744 B**，SHA-256 `CDDF9696476978B8E4F5F781F2CF063014931476B30E9A6C8093EA506F2C4A5C`，version `2.4.0` |
| ELF SHA-256 | `93F1264DFECC9ADBE43B04E497F1C29B56813366227A51E687D25EA92DB13346` |
| 安装 | `install-final.json`：官方 `mosaico.py iris system-update`，`ok=true`，`status=succeeded`；operation `f7f86137-5c4e-4dae-b0b1-f6aea486f3fe`；healthy=true；boot `3230715032445559437 → 4053877956201711313` |
| 后续重启 | 硬件测试前官方 restart → boot `16368296913134934044`；`qa_v21` 重启持久性测试 → boot `7828518493355811634` |

## 真机 QA 与行为验证

- **`final/qa_v20.json`**（控制台 `qa_v20-console.log`）：**20/20 PASS**，2026-12-25 16:52:37–16:55:18 +08。
  WebUI 2.4 / app 2.4.0；MAIN LIVE 5H 88% / ring 89.7%、WK 15%、30D 46%；PULSE、AGENTS、STALE 保留与
  LIVE 恢复、语音采集（`bytes=42112, chunks=21, nonzero_ratio=0.826, peak_dbfs=-0.0, clipped=56`，强音输入）、
  发送叠层自动隐藏（`sent_strip_diff_px=19873, hidden_strip_diff_px=0`）全部 PASS；最终无待发送片段。
- **`final/qa_v21.json`**（控制台 `qa_v21-console.log`）：**8/8 PASS**，16:55:26–16:56:22 +08；
  官方 `iris restart` 使 boot `16368296913134934044 → 7828518493355811634`；hold push 后重启显示 NVS
  STALE（caution 88、hero ink 4773、非 DEMO），release 后恢复 LIVE 5H 88%。
- **`device/hw_feedback_check.json`**（`verify_hw_feedback.py`，控制台 `hw_feedback_console.log`）：
  **21/21 PASS**。覆盖：boot `haptic=ready (ledc ch=1)` 与 `brightness=70 applied`；HAPTICS LIGHT 52%×80 ms、
  STANDARD 80%×80 ms、关闭静默、关闭时改强度无脉冲、重新开启按当前强度预览；本地 SOUND 页 ON → SOFT 35%
  （ES8311 启动 + Non-silent PCM）、切 RELAY 35%、音量 + → RELAY 40%、OFF 后改音色无 tone；DISPLAY + → 80%
  （CO5300 硬件值 204）、− → 70%（硬件值 178）；返回 MAIN；恢复原始 prefs 并读回一致。
- **`device/dnd_sound_test.py` / `dnd_sound_test.log`**：**10/10 checks True**。用官方 RPC `0x2001/1`（AVL1）
  注入 23:00 与 16:00 时间并保持 push 序列单调：23:00 + DND 开启时改 LIGHT/开声音完全静默；23:00 + DND
  关闭允许脉冲（80%×80 ms）；16:00 允许 LIGHT 52%×80 ms、STANDARD 80%×80 ms 与 SOFT 55% 提示音；恢复
  push 后恢复 `sent=ok`。
- **亮度压力 / 卡死修复**（`device/brightness_stress_console.log`、`brightness_stress_logs.txt`）：
  120/120 次 RPC ACK（`err None`，7.21 s），94 次 brightness applied + 94 次 CO5300 命令，日志继续输出
  `video_present: frames=900`，设备在线无崩溃。修复前同压力在旧固件复现卡死，证据在
  `../v2.3/device/hang_before_fix_logs.txt`、`hang_before_fix_screen.png`、`hang_repro_stress_logs.txt`；
  修复后压力日志另见 `../v2.3/device/hangfix_stress_logs.txt`（v2.3 boot 上 hangfix 版本）。
- **`final/device-status-final.json`**：最终 `/api/health`、`/api/device`、`/api/service`、`/api/prefs`、
  push 日志尾、supervisor 状态、bundle hash 与安装结果；`hold` 不存在，push 最新 `sent=ok`，偏好恢复为
  SIGNAL / 70% / 30D ON / 5H / sound off / SOFT / 35% / haptics on / STANDARD / 中文 / DND on。
- **`final/summary.md`** 与设备截图（`final/v2_*.png`、`v21_*.png`）由 QA 工具生成。

## 静态 / Host 验证

- **`build/verify_firmware-final.log` / `build/verify/`**：**9/9 PASS**；model_test 338 checks；host_sim
  120 帧 exit 0；gesture replay `tap=4270293c874e` / `swipe_right=dd79fa56cf84` /
  `swipe_left=acefefe4529d`。
- **`build/verify_v06_contracts-final.log` / `build/contracts/`**：`--strict --skip-ui-assets` **22/22 PASS**。
- **`build/verify_ui_assets-final.log` / `build/ui_assets/`**：exit 0，`PASS_WITH_WARNINGS`，
  **errors=0 warnings=5**（既有 CJK 10px、3 组对比度提示、硬编码颜色复核）。
- **`bridge-tests-final.log`**：`cd bridge; python -X utf8 -m unittest discover -s tests` → **314 tests OK**。
- **自检**：`qa_v20.py --self-test` 24/24；`qa_v21.py --self-test` 10/10。

## 设备屏幕截图

`device/` 中包含由官方 `verify_hw_feedback.py` 抓取的 480×480 真实设备画面：

- `hw_start_main.png`、`hw_hub.png`、`hw_end_main.png`
- `hw_haptics_standard.png`、`hw_haptics_light.png`、`hw_haptics_off_light.png`
- `hw_sound_off_start.png`、`hw_sound_on_soft.png`、`hw_sound_relay.png`、`hw_sound_off.png`
- `hw_display_before.png`、`hw_display_brightness_80.png`

WebUI 预览截图见 `../../design/polish-v2.4/webui_local_console.png` 与 `webui_live_preview.png`。

## 复现命令

```powershell
# 设备侧（需要常驻 supervisor/WebUI 127.0.0.1:8791 与 workspace env）
cd D:\Mosaico\token_dial
python -X utf8 evidence\firmware\v2.4\device\verify_hw_feedback.py
python -X utf8 evidence\firmware\v2.4\device\test_dnd_sound.py   # 会短暂 hold push，结束恢复
python -X utf8 tools\qa_v20.py --out evidence\firmware\v2.4\final
python -X utf8 tools\qa_v21.py --out evidence\firmware\v2.4\final

# 静态 / host（ESP-IDF 环境）
$env:IDF_PATH='D:\Mosaico\esp-idf'
$env:IDF_TOOLS_PATH='D:\Mosaico\esp-idf-tools'
$env:IDF_PYTHON_ENV_PATH='D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env'
$env:CC='D:\Mosaico\agent_vane_ws\.tools\host-cc\bin\cc.cmd'
python -X utf8 tools\verify_firmware.py --out D:\Mosaico\token_dial\evidence\firmware\v2.4\build\verify
python -X utf8 tools\verify_v06_contracts.py --strict --skip-ui-assets --out-dir evidence\firmware\v2.4\build\contracts
python -X utf8 tools\verify_ui_assets.py --out evidence\firmware\v2.4\build\ui_assets
cd bridge; python -X utf8 -m unittest discover -s tests
```

## 文档与边界

- 说明与设置审计：`../../docs/polish-v2.4.md`
- 发布记录：`../release/v2.4-runtime-sound-dnd.json`
- 边界：真机日志证明 LEDC 占空比、CO5300 `0x51` 亮度命令与 ES8311 PCM 提交路径执行，但物理振感强弱、
  面板视觉明暗与提示音听感仍需用户体感确认；AOD/adaptive chime 声学分析/电源硬件/真实电池与配对/物理 AI
  键/ASR/Windows 登录等边界同 `docs/polish-v2.4.md` §7。
- 未改 `homing/`、`desk_clock/`、`esp-mosaico-claw/`、`submodule/esp-mosaico-utils/` 或 NVS 布局。
