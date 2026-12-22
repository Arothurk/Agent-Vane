# v0.5 真机复核（手动补充）

`../final/` 的 `qa_v05.py --device --host --tag final` 已执行 30+ 张截图、NVS 会话内测试、约 200 次手势；除 `about_en/about_zh` 两步外全部通过。ABOUT 失败原因是 QA 脚本导航时实际停在 PAIR 子页（2 行，row3 不存在），并非固件问题。

## 手工准确定位验证（本目录）

- `about_en.png`：从 MAIN → HUB row0 → SYSTEM row4 → 打开 SYSTEM row0 → 下滑到 row3 About → tap → ABOUT 正常显示（EN、版本 `TOKEN DIAL v0.5.0`、隐私卡、GESTURE GUIDE 四页动作、`TAP / SWIPE: BACK`）。
- `about_en_after_left.png`：ABOUT 内横滑被忽略，仍停留 ABOUT。
- `about-back-system.png`：tap 返回 SYSTEM row3（About 行高亮）。
- `main_zh_before_restart.png`：切换中文后返回主屏（`剩余`/`预计 ≈ 23分`/`重置`/`周`/`周一 00:00`/`点击状态 · 横滑来源`，新绝对方位与混排正常）。
- `after_restart_zh_persisted.png`：官方 `iris restart --device-id` 后（boot_id `4538751169715095099`）语言仍为中文 → **NVS 偏好跨重启持久化成功**；screen 复位 MAIN、phase 复位 NORMAL。
- `system-en-after-toggle.png`、`final_main_en.png`：通过 SYSTEM 语言行切回 EN；最终主屏 EN / CLAUDE CODE / NORMAL / 64% / CRUISE，持久化 EN；设备健康 `device-status-final.json`。

## QA 最终矩阵亮点（`../final/summary.md`）

- `app_version=0.5.0`、boot_id `4612524627226598672` 全程一致；Host 仿真 `render_ms=0.5114`（目标 ≤1ms），6/6 回放通过。
- AOD/SLEEP 预览与唤醒、中文主屏/大字/低电 4%、DETAIL 三标签、HUB、6 子页 tour（实际语言标注正确）、安全区检查全部通过；`about.png` 实际为 PAIR 子页（脚本误标，见上）。
- 设备最终停在 EN / NORMAL / MAIN。

## 已知待办

- 修复 `qa_v05.py` 的 `about_en/about_zh` 导航：从 HUB 探针选中 SYSTEM row4 并进入后，再从 sub_row0 定位到 row3（当前脚本误入 PAIR）；修复后重跑可得到 `ok=true` 的全自动证据。其他功能不受影响。
- NVS 跨重启仅手工验证了语言持久化；亮度/音量/开关的跨重启持久化由同一 blob 机制覆盖，未逐一重启复测。
- 仍为 DEMO 样例数据；LEDGER/LOG 数值静态；硬件电源/AOD/声音/触觉/持久化日志未接真实驱动。
