# v0.4 真机复核（verified）

> QA final（`../final/`）已完成 30 张 480×480 设备截图、93 次手势、13 次 raw-pointer 长按与 Host 仿真。自动脚本最后几步的状态跟踪存在漂移：`final_main_en.png` 与部分 `subpage_*_en.png` 实际是中文 / WARN80 状态，不能作为最终状态证据。

## 已逐图目检确认正常的关键画面（`../final/`）

- 英文 MAIN 系列：`main_normal_en.png`、`main_pace_en.png`、`main_warn80_en.png`、`main_crit95_en.png`、`main_over_en.png`
- 中文主屏：`main_zh.png`
- 中文大字：`main_large.png`（隐藏副文/hint，ETA/RESET/周条/章放大）
- 低电 4%：`main_lowbattery_4.png`（顶栏红色电池+4%，底部 `LOW POWER · 4% · PLUG IN`）
- DETAIL：`detail_pulse.png`、`detail_ledger.png`、`detail_log.png`、`detail_log_zh.png`
- COMMAND DECK：`hub.png`、`hub_row2.png`
- 子页（本批为中文界面，布局/双语均正常）：`subpage_system_zh.png`、`subpage_display_en.png`、`subpage_pair_en.png`、`subpage_display_large.png` 等
- 电源预览：`aod.png`（中心 R84 环 + 5H + 64%）、`sleep.png`（纯黑 0 非黑像素）、`after_aod_wake.png`、`after_sleep_wake.png`（唤醒被吞、停留原 SYSTEM 页）
- AOD/SLEEP 可达性：SYSTEM 电源模式行从 ACTIVE tap(+1) → AOD；swipe_left(-1) → SLEEP；预览中 tap 唤醒；横向滑动循环 AOD→DIM→SLEEP→ACTIVE（QA probe 记录 `aod: 1, sleep: -1`）

## 复核纠正（本目录）

QA 结束后设备停在中文 WARN80 MAIN；使用官方 `mosaico.py iris restart --project projects/token_dial --device-id 4553502d49524953010030eda0f4609e --json` 重启复位（新 boot_id `2760518056946819676`），随后只读截图 `main_default_en.png` 与 `device-status-final.json`：
- 画面：EN、`CLAUDE CODE · 5H`、**64%**、`CRUISE`、`RESET 02:13:58 → 22:40`、`WK 41% · MON 00:00`、倒计时运行中
- 设备：`app_version=0.4.0`、`firmware_mode=normal`、`crash_count=0`、`free_spiram≈12.5 MB`、同一 Device ID

## 说明

- `iris restart --project` 偶发 device_unavailable，带 `--device-id` 可成功。
- 自动 QA 仅用于批量抓图；最终状态以本目录复核为准。后续如需全自动最终状态校验，需修复 `qa_v04.py` 的 `restore_language_en`/`subpage_tour_en` tracker 同步（应为每次返回 HUB 后按真实 `hub_row` 重新对齐，且在最终截图前用图像检测确认 EN/NORMAL）。
- 本次仍为 DEMO 样例数据；LEDGER/LOG 数值为静态演示；电源/低电/设置仅 UI 预览，无真实硬件驱动或持久化。
