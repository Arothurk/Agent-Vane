# Token Dial v2.7 证据索引

设备 `4553502d49524953010030eda0f4609e` · app **2.7.0** · WebUI **2.7** · crash 0
最终真机 boot（qa_v21 重启后）：`17909987019975627274`；最终页面：ACTIVE MAIN 5H LIVE；
偏好恢复：brightness 100 / lang 1（中文）/ accent 0 SIGNAL / sound off / haptics on STANDARD /
dnd true / face_dnd true / aod_enabled false / show_30d true / default_lens 0 / reduce_motion false。

> 实现说明：`docs/polish-v2.7.md`；发布准备说明：`docs/release-v2.7.md`；
> 五份子智能体审计报告：`audits/`（发布要求、性能、交互/动画、真机设计、发布文案素材）。

## 构建与产物（`build/`）

| 项 | 值 |
| --- | --- |
| 构建命令 | `python mosaico.py game build --project projects/token_dial --target iris`（workspace `D:\Mosaico\agent_vane_ws`；先删除生成的 `project/build/sdkconfig` 强制完整 reconfigure） |
| 结果 | exit 0；firmware 2.54 MiB；warnings 4（均在第三方 raylib rtextures.c / 既有 CMake 校验），无 C 编译错误 |
| 构建日志 | `build/iris-build-v2.7.log` |
| `.irisfw` | **1,574,567 B**，SHA-256 `2420E15CA64FF8A19EE2AB45C929AAF26B19EBC5DE7103172B2C11B2BA5D85B2`，manifest `release: 2.7.0` |
| 目标应用 | `token_dial.bin` **2,666,368 B**，SHA-256 `8387491E39BC96B1574247B7885B07C7ADFF54E2CBA2DA4CEF257F16F3250B0C` |
| ELF | `token_dial.elf` **17,051,272 B**，SHA-256 `93CA3B9F6A6C505C7D19518EE4041FEA70030977945B688A72254BFBEA3DEE30`（不入库，仅记录） |
| 哈希清单 | `build/hashes.json` |
| 安装 | 官方 `mosaico.py iris system-update --device-id ... --bundle ...` → `iris system-update: succeeded`，boot `14916567469155335944`，验证安装日志 `device/install-v2.7.log` |

## Host / 静态验证（`host/final/`）

- `verify_v27_final.log` → **17/17 PASS**（呼吸 12 值/50–51 变化；动画泄漏 20/60；手势无死区；预览不 tap；按锚点；中性带；settle；fade；lens probe 9/4/4；待机唤醒）。
- `verify_firmware_final.log` → **9/9 PASS**；模型契约 **495 checks**；gesture replay `tap=c2f5c1db58d9` / `swipe_right=f9086fcd821e` / `swipe_left=461f0ab061c0`。
- `verify_boot_standby_final.log` → **20/20 PASS**（23 次官方 headless sim）。
- `verify_standby_frames_final.log` → **15/15 PASS**。
- `verify_v06_contracts_final.log` + `contracts/` → **22/22 PASS**；`contracts_selftest.log` → 40/40。
- `verify_ui_assets_final.log` + `ui_assets/` → **PASS_WITH_WARNINGS**（0 errors；5 既有警告类别；CJK 0 violations / 0 missing）。
- `bridge-tests.log`（`../bridge-tests.log`）→ **322 tests OK**；`qa_v20_selftest.log` 24/24、`qa_v21_selftest.log` 10/10。

## 真机验证（`device/`、`final/`）

- **boot/standby 24/24**：`device/boot_standby_device_check.json`、`device/boot_standby_device.log`（`boot_standby_device_console.log` 为运行控制台输出）；`boot_after_handoff_main.png`、`standby_live_{lite_day,lite_night,full_night,full_day}.png`、`standby_sleep.png`、`standby_ai_wake_system.png`、`standby_stale_full.png`、`standby_auto_dim_stale.png`、`standby_auto_wake_main.png`。
- **`qa_v20` 20/20**：`final/qa_v20.json`、`final/v2_main_live_5h.png`、`v2_detail_pulse.png`、`v2_agents_live.png`、`v2_stale_retention.png`、`v2_live_recovered.png`、各滑动/语音叠层帧（注意：`v2_agents_live.png`、`v2_voice_overlay_sent.png` 含真实会话标题，不用于公开素材）。
- **`qa_v21` 8/8**：`final/qa_v21.json`、`final/v21_*.png`（重启前 LIVE → 重启后 STALE → 推流恢复 LIVE，app 2.7.0）。
- **硬件反馈 21/21**：`device/hw_feedback_check.json`、`device/hw_*` 截图、`device/hw_feedback_console.log`。
- **DND/声音 10/10**：`device/dnd_sound_test.log`、`device/dnd_sound_console.log`。
- **亮度压力 120/120**：`device/brightness_stress_console.log`，`brightness_after=100`、`prefs_match=True`。
- **性能**：`device/install_boot_logs.txt`、`device/final_boot_logs.txt`、`device/final_boot_perf_lines.txt`：
  - `av_boot: perf frames=30 avg_us=25687 max_us=29149`（另一次 25694/28887）；
  - `av_standby: frame mode=sleep ... us=4059`、`mode=lite ... us=10147`、`mode=full ... us=11628`；
  - ACTIVE 正常窗口 avg 12–23 ms（prewarm=0 时 12.05 ms / max 53 ms）；prewarm 仍造成偶发 69–84 ms 峰值（v2.8 候选）。

## 设计/发布素材

- `release-shots/`：v2.7 真机重截（`v27_main_live_5h.png`、`v27_detail_pulse.png`、`v27_hub.png`、`v27_system.png`、`v27_about.png`、`v27_main_restored.png`）。
- `../release/media/`：最终发布素材（16:9/1:1 封面 + 8 张真机截图；`media-manifest.json` 记录来源与 SHA-256）。
- `../release/token-dial-v2.7.0-release.zip`：官方 `project package` 产物，**2,014,845 B**，SHA-256 `8c97883045323a6a7da7f2363989c3957a1a28de613b02f020452e2d31e67f3e`，27 个文件（含 5 个本地 SVG 徽章 `docs/assets/badges/`）；`project validate` 通过（`../release/validation.json`）。
- `../release/device/{zh-CN,en}/`：prebuilt `display.json` + MIFF/1 `title.mif`/`body.mif` + 64×64 `icon.png`（因主机缺少 libraqm/FreeType 绑定，使用自生成 prebuilt 模式，已通过官方校验）。
- 网站发布页人工草稿已创建：`id=1072`、`public_id=VxC8ELVvND57`、`status=draft`（详见 `docs/release-v2.7.md`）；两项授权/审核规则勾选与最终提交审核留给用户。
