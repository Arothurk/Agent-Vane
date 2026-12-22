# Token Dial v0.7 QA 摘要（真实 OpenCode LIVE 持续验证）

- 生成时间：2026-12-22T18:32:11+08:00
- 输出目录：`D:\Mosaico\token_dial\evidence\firmware\v0.7\final`
- 运行结果：`ok=true`
- 验收性质：`REAL 真实 OpenCode 官方额度`
- 模式：device=True quick=False allow_sample=False skip_expiry=False live_seconds=22.0 interval=4.0
- 分析图像数：6

## 设备（v0.7）

- 状态：`completed`
- 设备：`4553502d49524953010030eda0f4609e` app_version=0.7.0 firmware_mode=normal boot_id=7509161318742250515
- 固件 SHA-256：`16546998a3999c7b18b746a464d1098a3e6ff74407449e3ac8149b40aa130828`
- 版本门：{'supported': True, 'app_version': '0.7.0', 'parsed': [0, 7, 0], 'min_version': '0.7', 'forced': False, 'naturally_supported': True}
- push_service 可用：True path=`D:\Mosaico\token_dial\bridge\av_bridge\push_service.py`；opencode_live 可用：True
- push_service 清理：started_by_us=True clean=True stop={'pid': 22088, 'killed': True, 'method': 'taskkill /PID <our-pid> /T /F', 'exit_code': 1, 'taskkill_exit': 0, 'taskkill_output': '�ɹ�: ����ֹ PID 6636 (���� PID 22088 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 22088 (���� PID 46056 �ӽ���)�Ľ��̡�', 'stopped': True}
- Gateway 清理：started_by_us=True clean=True
- 截图：6，手势：27，raw pointer 长按：2，探测：51

### OpenCode LIVE 持续验证

- sample=False real=True blocked=False blocked_reason=`None`
- service start：ok=True pid=22088 allow_sample_included=False out_dir=`D:\Mosaico\token_dial\evidence\firmware\v0.7\final\service_out` command=`D:\Mosaico\esp-idf-tools\python_env\idf6.2_py3.12_env\Scripts\python.EXE -X utf8 -m av_bridge.push_service --source opencode --interval 4 --max-ticks 7 --json --workspace D:\Mosaico\agent_vane_ws --project projects/token_dial --device-id 4553502d49524953010030eda0f4609e --out D:\Mosaico\token_dial\evidence\firmware\v0.7\final\service_out`
- service stop：{'pid': 22088, 'killed': True, 'method': 'taskkill /PID <our-pid> /T /F', 'exit_code': 1, 'taskkill_exit': 0, 'taskkill_output': '�ɹ�: ����ֹ PID 6636 (���� PID 22088 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 22088 (���� PID 46056 �ӽ���)�Ľ��̡�', 'stopped': True}
- events：total=3 ok=3 failed=0
- snapshot t0：origin=service_out_snapshot summary={'provider': 'opencode', 'state': 'normal', 'source': 'official', 'raw_source': 'opencode_go.usage', 'sample': False, 'sequence': 1, 'hero_left_pct': 85, 'weekly_left_pct': 40, 'eta_minutes': None, 'observed_at': '2026-12-22T10:29:50Z'}
- live_opencode_t0.png：topbar=live checks={'screen_main': True, 'topbar_live': True, 'topbar_not_cyan': True, 'provider_opencode': True, 'phase_matches_snapshot': True, 'snapshot_provider_opencode': True, 'snapshot_not_local_estimate': True, 'snapshot_provenance': True, 'phase_accent_normal': True, 'ring_sweep_matches_hero': True, 'week_bar_matches_snapshot': True, 'differs_from_demo_normal': True} errors=[]
- live_opencode_t1.png：topbar=live gap=18.093s checks={'screen_main': True, 'topbar_live': True, 'topbar_not_cyan': True, 'provider_opencode': True, 'phase_matches_snapshot': True, 'snapshot_provider_opencode': True, 'snapshot_not_local_estimate': True, 'snapshot_provenance': True, 'phase_accent_normal': True, 'ring_sweep_matches_hero': True, 'week_bar_matches_snapshot': True, 'differs_from_demo_normal': True} errors=[]
- snapshot t1：origin=service_out_snapshot summary={'provider': 'opencode', 'state': 'normal', 'source': 'official', 'raw_source': 'opencode_go.usage', 'sample': False, 'sequence': 3, 'hero_left_pct': 85, 'weekly_left_pct': 40, 'eta_minutes': None, 'observed_at': '2026-12-22T10:30:05Z'}
- t0 metrics：ring=86.3 (expected 86.7), provider_bw=139, week=4/10 (expected 4 seg)
- t1 metrics：ring=86.7 (expected 86.7), provider_bw=139, week=4/10 (expected 4 seg)
- 持续心跳：ok=True checks={'t0_ok': True, 't1_ok': True, 't0_topbar_live': True, 't1_topbar_live': True, 'gap_exceeds_min': True, 'service_alive_at_t1': True, 'heartbeat_evidence': True} metrics={'gap_seconds': 18.093, 'min_gap_seconds': 16.0, 'freshness_seconds': 15.0, 'new_success_ticks': 2, 'snapshot_refreshed': True, 'service_alive_at_t1': True, 'refresh_evidence': ['new_success_ticks', 'snapshot_observed_or_sequence_changed'], 'ok_events_at_t0': 1, 'ok_events_at_t1': 3}
- 停止回退：file=`after_stop_demo.png` topbar=demo restored_demo=True wait=1.5s checks={'screen_main': True, 'topbar_demo_cyan': True, 'phase_normal_demo': True, 'ring_sweep_64pct': True, 'provider_claude_code': True, 'differs_from_live': True, 'matches_demo_normal_baseline': True} errors=[]
- live errors：[]

| 轮次 | ok | seq | provider/state | hero/week/eta | observed | sample | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | True | — | opencode/normal | 85/40/None | None | False |  |
| 2 | True | — | opencode/normal | 85/40/None | None | False |  |
| 3 | True | — | opencode/normal | 85/40/None | None | False |  |

- about_en：file=`about.png` screen_probe=True lang=en swipe_left_ignored=True swipe_right_ignored=True tap_back_sel=3 long_press_back_sel=3 errors=[]

- final：file=final_main_en.png checks={'screen': True, 'phase_normal': True, 'language_en': True, 'active': True, 'topbar_demo': True, 'large_type_false': True, 'not_low_battery': True, 'battery_usb': True, 'hub_row_0': True} saved_checks={'screen_main': True, 'phase_normal': True, 'language_en': True, 'active': True, 'topbar_demo': True, 'large_type_false': True, 'battery_indicator_absent': True, 'not_low_battery': True, 'safety_zone': True}
  - detected：screen=main kind=main phase=normal green=361 topbar=demo live=False lang=en (v07_bilingual_left) large=main_label_bw=117 large=False battery_ink=0 hub_row=0

### 步骤

| 步骤 | 必选 | 状态 | 耗时(s) | 手势数 | 长按数 | 截图 | 错误 |
| --- | --- | --- | ---: | ---: | ---: | --- | --- |
| `start_align_main` | True | pass | 2.78 | 0 | 0 | — |  |
| `align_language_en` | True | pass | 1.55 | 0 | 0 | — |  |
| `align_phase_normal` | True | pass | 33.92 | 10 | 0 | — |  |
| `main_baseline` | True | pass | 3.33 | 0 | 0 | `main_normal_en.png` |  |
| `live_opencode` | True | pass | 30.72 | 0 | 0 | `live_opencode_t0.png`, `live_opencode_t1.png` |  |
| `live_stop_fallback` | True | pass | 20.17 | 0 | 0 | `after_stop_demo.png` |  |
| `about_en` | True | pass | 59.95 | 12 | 1 | `about.png` |  |
| `restore_language_en_final` | True | pass | 9.55 | 1 | 1 | — |  |
| `final_main_capture` | True | pass | 21.09 | 4 | 0 | `final_main_en.png` |  |

### 设备失败 / 警告

- 失败：无。
- 警告：无。

### 视觉安全区（[24,456]×[20,460]，像素阈值>40）

- 全部设备截图安全区通过。

## 设备截图

| 文件 | 尺寸 | 非黑% | 颜色数 | 屏幕/语言/phase | 顶栏 | safety | ring% | provider宽 | WK段 | SHA-256 |
| --- | --- | ---: | ---: | --- | --- | --- | ---: | ---: | ---: | --- |
| `about.png` | 480×480 | 58.59 | 233 | about/en/ | demo | ok | 4.0 | 16 | 0/10 | `2e6657c6d08e` |
| `after_stop_demo.png` | 480×480 | 16.08 | 365 | main/en/normal | demo | ok | 65.7 | 126 | 5/10 | `b67d45a72599` |
| `final_main_en.png` | 480×480 | 16.10 | 369 | main/en/normal | demo | ok | 65.7 | 126 | 5/10 | `d48ee716e103` |
| `live_opencode_t0.png` | 480×480 | 15.93 | 361 | main/en/normal | live | ok | 86.3 | 139 | 4/10 | `a73f4145e43f` |
| `live_opencode_t1.png` | 480×480 | 15.95 | 380 | main/en/normal | live | ok | 86.7 | 139 | 4/10 | `adde8f1cb730` |
| `main_normal_en.png` | 480×480 | 16.10 | 356 | main/en/normal | demo | ok | 65.3 | 126 | 5/10 | `2899f425a0e9` |

## 分析警告

- 无。
