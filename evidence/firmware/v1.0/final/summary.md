# Token Dial v1.0 QA（PULSE 原型 + AGENTS 屏 + 语音 RPC + 横滑修复 + LIVE）

- 时间：2026-12-23T00:10:49+08:00 → 2026-12-23T00:15:15+08:00
- 状态：`completed`，ok=`True`，checks=39/39（failed=0，warnings=0）
- 设备：`4553502d49524953010030eda0f4609e` app=1.0.0 boot=15957335065013823957
- 截图：23，手势：22，RPC：66

## Checks

- **PASS** `version_gate_1_0` — {"app_version": "1.0.0", "min_version": "1.0", "boot_id": 15957335065013823957, "forced": false}
- **PASS** `initial_main_demo_lens0_5h_65_7` — {"frame": {"file": "main_demo_v10_initial.png", "sha256": "5b65f84b495d8fed", "topbar_mode": "demo", "ring_sweep_pct": 65.7, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 353, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent"
- **PASS** `initial_main_demo_lens_dots_3_active0` — {"frame": {"file": "main_demo_v10_initial.png", "sha256": "5b65f84b495d8fed", "topbar_mode": "demo", "ring_sweep_pct": 65.7, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 353, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent"
- **PASS** `initial_main_ai_capsule_ink` — {"ai_pill_ink": {"rect": [26, 430, 77, 468], "ink": 140, "peak": 247, "nonblack": 252, "pixels": 1938}, "hit_rect_half_open": [26, 430, 77, 468], "tap_point": [50, 448]}
- **PASS** `rpc_agent_poll_agp1` — {"fields": {"magic": "AGP1", "version": 1, "voice_flags": 0, "recording": false, "clip_ready": false, "fetching": false, "selected_index": 0, "count": 4, "last_sync_seq": 114, "action_seq": 1, "action_code": 1, "action_index": 0, "voice_len": 0, "voice_seq": 5}, "consistency_errors": [], "rpc": {"seq": 1, "label": "rpc_agent_poll_initial", "method": 6, "payload_hex": "", "response_hex": "4147503101000004720000000100000001000000000000000500000000000000", "r
- **PASS** `agents_demo_screen_open` — {"frame": {"file": "agents_v10.png", "sha256": "89c5b2f75f0e178e", "topbar_mode": "demo", "ring_sweep_pct": 3.7, "provider_bw": 140, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 624, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 5, "active_index": -1, "active_class": null}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent": {"signal"
- **PASS** `agents_demo_content_matches_poll` — {"expected_count": 4, "state": "rows", "rows_inked": 4, "stop_present": true, "stop_ink": 611, "empty_ink": 6014, "selected_row_guess": 0, "expected_rows": 4}
- **PASS** `agents_row_tap_selects_session` — {"phase": "demo", "target_row": 1, "tap": [240, 208], "selected_after": 1, "count_after": 4, "pixel_selected_guess": 1, "rpc": {"seq": 2, "label": "demo_agent_poll_after_row_tap", "method": 6, "payload_hex": "", "response_hex": "4147503101000104720000000100000001000000000000000500000000000000", "response_bytes": 32, "ok": true, "error": null, "agp1_valid": true, "elapsed_seconds": 2.01, "transport_ok": true}}
- **PASS** `agents_demo_back_to_main` — {"frame": {"file": "main_demo_after_agents.png", "sha256": "389bf36ccc514d08", "topbar_mode": "demo", "ring_sweep_pct": 65.3, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 352, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent
- **PASS** `swipe_right_1_lens1_wk` — {"frame": {"file": "main_swipe_right_1_wk.png", "sha256": "36e26db70f8ba167", "topbar_mode": "demo", "ring_sweep_pct": 42.7, "provider_bw": 127, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 357, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 1, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent"
- **PASS** `swipe_right_2_lens2_30d` — {"frame": {"file": "main_swipe_right_2_30d.png", "sha256": "4ee79e2d9c356ee6", "topbar_mode": "demo", "ring_sweep_pct": 72.3, "provider_bw": 134, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 355, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 2, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent
- **PASS** `swipe_right_3_lens0_5h` — {"frame": {"file": "main_swipe_right_3_5h.png", "sha256": "6d58260e3e252f1d", "topbar_mode": "demo", "ring_sweep_pct": 65.7, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 353, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent"
- **PASS** `swipe_left_1_lens2_30d` — {"frame": {"file": "main_swipe_left_1_30d.png", "sha256": "204129dc88835943", "topbar_mode": "demo", "ring_sweep_pct": 72.7, "provider_bw": 134, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 357, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 2, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent"
- **PASS** `swipe_left_2_lens1_wk` — {"frame": {"file": "main_swipe_left_2_wk.png", "sha256": "7e59b907b8cb383e", "topbar_mode": "demo", "ring_sweep_pct": 42.7, "provider_bw": 127, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 355, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 1, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent":
- **PASS** `swipe_left_3_lens0_5h` — {"frame": {"file": "main_swipe_left_3_5h.png", "sha256": "84a51bafee5eec09", "topbar_mode": "demo", "ring_sweep_pct": 65.7, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 355, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent":
- **PASS** `detail_pulse_v10_open_tab0` — {"frame": {"file": "detail_pulse_v10.png", "sha256": "c37159e128b99c9d", "topbar_mode": "demo", "ring_sweep_pct": 12.3, "provider_bw": 140, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 1528, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 0, "active_index": -1, "active_class": null}, "selected_tab_accent": 0, "selected_tab_accent_class": "signal", "selected_tab_green": 0, "content_accent":
- **PASS** `detail_pulse_v10_cards_ink` — {"card_5h": {"rect": [30, 112, 450, 222], "ink": 6882, "peak": 255, "nonblack": 41907, "pixels": 46200, "ink_ok": true, "min_ink": 60}, "card_wk": {"rect": [30, 224, 450, 330], "ink": 3330, "peak": 255, "nonblack": 41128, "pixels": 44520, "ink_ok": true, "min_ink": 60}, "min_ink": {"card_5h": 60, "card_wk": 60}, "tap_5h": [240, 164], "tap_wk": [240, 272]}
- **PASS** `detail_pulse_v10_burn_src_backpill_ink` — {"regions": {"burn_eta": {"rect": [30, 330, 450, 400], "ink": 2593, "peak": 255, "nonblack": 29374, "pixels": 29400, "ink_ok": true, "min_ink": 40}, "source_obs": {"rect": [30, 400, 450, 430], "ink": 1092, "peak": 255, "nonblack": 8839, "pixels": 12600, "ink_ok": true, "min_ink": 20}, "back_pill": {"rect": [24, 430, 117, 460], "ink": 135, "peak": 247, "nonblack": 2328, "pixels": 2790, "ink_ok": true, "min_ink": 15}}, "min_ink": {"burn_eta": 40, "source_obs
- **PASS** `detail_pulse_tap_5h_returns_main_lens0` — {"frame": {"file": "main_after_pulse_5h.png", "sha256": "3f6ab141affbc240", "topbar_mode": "demo", "ring_sweep_pct": 65.7, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 353, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent": 
- **PASS** `detail_pulse_tap_wk_returns_main_lens1` — {"frame": {"file": "main_after_pulse_wk.png", "sha256": "7e59b907b8cb383e", "topbar_mode": "demo", "ring_sweep_pct": 42.7, "provider_bw": 127, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 355, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 1, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent": 
- **PASS** `detail_pulse_back_pill_returns_main` — {"frame": {"file": "main_after_pulse_backpill.png", "sha256": "4c81cdf7fcfdc41d", "topbar_mode": "demo", "ring_sweep_pct": 42.7, "provider_bw": 127, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 355, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 1, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_acc
- **PASS** `swipe_left_after_backpill_lens1_to_lens0` — {"frame": {"file": "main_pulse_restored_lens0.png", "sha256": "a08bc3c8028d47ce", "topbar_mode": "demo", "ring_sweep_pct": 65.7, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 355, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_acc
- **PASS** `voice_cancel_probe` (optional) — {"start_status": 0, "cancel_status": 0, "flags_after": 0, "clip_ready_after": false, "recording_after": false, "ok": true, "rpc": {"start": {"seq": 63, "label": "voice_cancel_probe_start", "method": 9, "payload_hex": "0100", "response_hex": "00", "response_bytes": 1, "ok": true, "error": null, "status_byte": 0, "accepted": true, "elapsed_seconds": 2.05, "transport_ok": true}, "cancel": {"seq": 64, "label": "voice_cancel_probe_cancel", "method": 9, "payload
- **PASS** `voice_capture_probe` (optional) — {"state": "ok", "reason": null, "bytes": 107264, "nonzero_bytes": 78486, "nonzero_ratio": 0.7317, "peak": 62, "peak_byte": 255, "rms": 14.05, "chunks": 53, "reported_len": 107264, "voice_len": 107264, "voice_seq": 6, "voice_flags": 2, "clip_ready": true, "status_clear_sent": true, "clip_cleared_after_status": true, "status_idle_sent": true, "wait_seconds": 1.5}
- **PASS** `live_snapshot_provenance` — {"snapshot": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v1.0\\final\\snapshots\\snapshot_opencode_t0.json", "errors": []}
- **PASS** `live_main_v10_open_code_5h` — {"frame": {"file": "live_main_v10.png", "sha256": "26c9e7974f670a72", "topbar_mode": "live", "ring_sweep_pct": 96.7, "provider_bw": 139, "week_segments": 3, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 357, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent": {"sign
- **PASS** `live_lens_wk_v10_matches_weekly` — {"frame": {"file": "live_main_wk_v10.png", "sha256": "5002c7c2e15f9d28", "topbar_mode": "live", "ring_sweep_pct": 26.7, "provider_bw": 140, "week_segments": 3, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 355, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 1, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent": {"s
- **PASS** `live_lens_30d_v10_matches_extra` — {"frame": {"file": "live_main_30d_v10.png", "sha256": "d721d146b54d393b", "topbar_mode": "live", "ring_sweep_pct": 53.7, "provider_bw": 137, "week_segments": 3, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 341, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 2, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent": {"
- **PASS** `live_lens_cycle_back_5h` — {"frame": {"file": "live_main_lens0_back_v10.png", "sha256": "da25c7a0219128c9", "topbar_mode": "live", "ring_sweep_pct": 96.7, "provider_bw": 139, "week_segments": 3, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 355, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_acce
- **PASS** `live_continuous_gt_16s` — {"gap": 17.02, "ok_events": 3, "service_alive": true, "t0_observed": "2026-12-22T16:14:18Z", "t1_observed": "2026-12-22T16:14:32Z", "t0_seq": 1, "t1_seq": 3, "refreshed": true}
- **PASS** `live_t1_open_code_hero` — {"frame": {"file": "live_main_t1_v10.png", "sha256": "f956cf1ec4c18bcf", "topbar_mode": "live", "ring_sweep_pct": 96.7, "provider_bw": 139, "week_segments": 3, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 357, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent": {"s
- **PASS** `live_agents_screen_open` — {"frame": {"file": "agents_live_v10.png", "sha256": "2952cb2bf871b962", "topbar_mode": "live", "ring_sweep_pct": 3.7, "provider_bw": 140, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 624, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 5, "active_index": -1, "active_class": null}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent": {"si
- **PASS** `live_agents_content_matches_poll` — {"expected_count": 4, "state": "rows", "rows_inked": 4, "stop_present": true, "stop_ink": 611, "empty_ink": 6009, "selected_row_guess": 0, "expected_rows": 4}
- **PASS** `live_agents_back_to_main_live` — {"frame": {"file": "main_live_after_agents.png", "sha256": "253fc6f68629a597", "topbar_mode": "live", "ring_sweep_pct": 96.7, "provider_bw": 139, "week_segments": 3, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 354, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent
- **PASS** `stop_fallback_demo` — {"frame": {"file": "after_stop_demo.png", "sha256": "cf28ddcd9f93d862", "topbar_mode": "demo", "ring_sweep_pct": 65.3, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 352, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent": {"si
- **PASS** `final_main_demo_v10` — {"frame": {"file": "final_main_demo_v10.png", "sha256": "a5277ea08bb1e380", "topbar_mode": "demo", "ring_sweep_pct": 65.3, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 352, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_green": -1, "content_accent": 
- **PASS** `no_reboot_and_no_crash` — {"boot_before": 15957335065013823957, "boot_after": 15957335065013823957, "crash_count": null}
- **PASS** `all_screenshots_480x480_safe_zone` — {"count": 23, "violations": []}
- **PASS** `cleanup_clean_gateway_and_service` — {"gateway_clean": true, "runner_stop": {"pid": null, "killed": true, "method": "no_process", "exit_code": null}, "reason": null}

## Agent Poll (AGP1)

```json
{
  "initial": {
    "fields": {
      "magic": "AGP1",
      "version": 1,
      "voice_flags": 0,
      "recording": false,
      "clip_ready": false,
      "fetching": false,
      "selected_index": 0,
      "count": 4,
      "last_sync_seq": 114,
      "action_seq": 1,
      "action_code": 1,
      "action_index": 0,
      "voice_len": 0,
      "voice_seq": 5
    },
    "rpc": {
      "seq": 1,
      "label": "rpc_agent_poll_initial",
      "method": 6,
      "payload_hex": "",
      "response_hex": "4147503101000004720000000100000001000000000000000500000000000000",
      "response_bytes": 32,
      "ok": true,
      "error": null,
      "agp1_valid": true,
      "elapsed_seconds": 2.12,
      "transport_ok": true
    },
    "consistency_errors": []
  },
  "live": {
    "fields": {
      "magic": "AGP1",
      "version": 1,
      "voice_flags": 0,
      "recording": false,
      "clip_ready": false,
      "fetching": false,
      "selected_index": 0,
      "count": 4,
      "last_sync_seq": 115,
      "action_seq": 1,
      "action_code": 1,
      "action_index": 0,
      "voice_len": 0,
      "voice_seq": 6
    },
    "rpc": {
      "seq": 66,
      "label": "live_agent_poll_in_agents",
      "method": 6,
      "payload_hex": "",
      "response_hex": "4147503101000004730000000100000001000000000000000600000000000000",
      "response_bytes": 32,
      "ok": true,
      "error": null,
      "agp1_valid": true,
      "elapsed_seconds": 2.06,
      "transport_ok": true
    },
    "consistency_errors": []
  }
}
```

## Swipe direction sequence

```json
{
  "right": [
    {
      "step": 1,
      "expected_lens": 1,
      "name": "WK",
      "ring_sweep_pct": 42.7,
      "lens_dots": {
        "count": 3,
        "active_index": 1,
        "active_class": "signal"
      },
      "file": "main_swipe_right_1_wk.png"
    },
    {
      "step": 2,
      "expected_lens": 2,
      "name": "30D",
      "ring_sweep_pct": 72.3,
      "lens_dots": {
        "count": 3,
        "active_index": 2,
        "active_class": "signal"
      },
      "file": "main_swipe_right_2_30d.png"
    },
    {
      "step": 3,
      "expected_lens": 0,
      "name": "5H",
      "ring_sweep_pct": 65.7,
      "lens_dots": {
        "count": 3,
        "active_index": 0,
        "active_class": "signal"
      },
      "file": "main_swipe_right_3_5h.png"
    }
  ],
  "left": [
    {
      "step": 1,
      "expected_lens": 2,
      "name": "30D",
      "ring_sweep_pct": 72.7,
      "lens_dots": {
        "count": 3,
        "active_index": 2,
        "active_class": "signal"
      },
      "file": "main_swipe_left_1_30d.png"
    },
    {
      "step": 2,
      "expected_lens": 1,
      "name": "WK",
      "ring_sweep_pct": 42.7,
      "lens_dots": {
        "count": 3,
        "active_index": 1,
        "active_class": "signal"
      },
      "file": "main_swipe_left_2_wk.png"
    },
    {
      "step": 3,
      "expected_lens": 0,
      "name": "5H",
      "ring_sweep_pct": 65.7,
      "lens_dots": {
        "count": 3,
        "active_index": 0,
        "active_class": "signal"
      },
      "file": "main_swipe_left_3_5h.png"
    }
  ]
}
```

## PULSE layout probe

```json
{
  "demo": {
    "frame": {
      "file": "detail_pulse_v10.png",
      "sha256": "c37159e128b99c9d",
      "topbar_mode": "demo",
      "ring_sweep_pct": 12.3,
      "provider_bw": 140,
      "week_segments": null,
      "chevron_px": 30,
      "safety_within": true,
      "cap_accent": {
        "signal": 1528,
        "cyan": 0,
        "amber": 0,
        "violet": 0,
        "coral": 0
      },
      "lens_dots": {
        "count": 0,
        "active_index": -1,
        "active_class": null
      },
      "selected_tab_accent": 0,
      "selected_tab_accent_class": "signal",
      "selected_tab_green": 0,
      "content_accent": {
        "signal": 6317,
        "cyan": 197,
        "amber": 0,
        "violet": 0,
        "coral": 0
      },
      "agents_state": "rows",
      "agents_rows_inked": 4,
      "agents_stop_present": true,
      "agents_selected_guess": 0,
      "pulse_all_region_ok": true,
      "pulse_cards_ok": true,
      "pulse_lower_ok": true,
      "pulse_tab_selected": 0,
      "pulse_tab_method": "fill_capsule",
      "ai_pill_ink": 77
    },
    "tab": {
      "pulse_tab_fill_selected": 0,
      "pulse_tab_method": "fill_capsule",
      "selected_tab_accent": 0,
      "selected_tab_green_legacy": 0,
      "tab_geometries": {
        "capsule": {
          "scores": [
            0.7105,
            0.0632,
            0.03
          ],
          "selected": 0,
          "margin": 0.6473,
          "clear": true
        },
        "prototype": {
          "scores": [
            0.645,
            0.2137,
            0.0575
          ],
          "selected": 0,
          "margin": 0.4313,
          "clear": true
        }
      }
    },
    "pulse_probe": {
      "regions": {
        "tabs": {
          "rect": [
            28,
            72,
            452,
            106
          ],
          "ink": 3882,
          "peak": 255,
          "nonblack": 14059,
          "pixels": 14416,
          "ink_ok": true,
          "min_ink": 100
        },
        "card_5h": {
          "rect": [
            30,
            112,
            450,
            222
          ],
          "ink": 6882,
          "peak": 255,
          "nonblack": 41907,
          "pixels": 46200,
          "ink_ok": true,
          "min_ink": 60
        },
        "card_wk": {
          "rect": [
            30,
            224,
            450,
            330
          ],
          "ink": 3330,
          "peak": 255,
          "nonblack": 41128,
          "pixels": 44520,
          "ink_ok": true,
          "min_ink": 60
        },
        "burn_eta": {
          "rect": [
            30,
            330,
            450,
            400
          ],
          "ink": 2593,
          "peak": 255,
          "nonblack": 29374,
          "pixels": 29400,
          "ink_ok": true,
          "min_ink": 40
        },
        "source_obs": {
          "rect": [
            30,
            400,
            450,
            430
          ],
          "ink": 1092,
          "peak": 255,
          "nonblack": 8839,
          "pixels": 12600,
          "ink_ok": true,
          "min_ink": 20
        },
        "back_pill": {
          "rect": [
            24,
            430,
            117,
            460
          ],
          "ink": 135,
          "peak": 247,
          "nonblack": 2328,
          "pixels": 2790,
          "ink_ok": true,
          "min_ink": 15
        }
      },
      "region_ok": {
        "tabs": true,
        "card_5h": true,
        "card_wk": true,
        "burn_eta": true,
        "source_obs": true,
        "back_pill": true
      },
      "all_region_ok": true,
      "cards_ok": true,
      "lower_ok": true
    },
    "pulse_tabs": {
      "geometries": {
        "capsule": {
          "scores": [
            0.7105,
            0.0632,
            0.03
          ],
          "selected": 0,
          "margin": 0.6473,
          "clear": true
        },
        "prototype": {
          "scores": [
         
```

## Voice capture

```json
{
  "attempted": true,
  "ok": true,
  "state": "ok",
  "reason": null,
  "required": true,
  "wait_seconds": 1.5,
  "bytes": 107264,
  "nonzero_bytes": 78486,
  "nonzero_ratio": 0.7317,
  "peak": 62,
  "peak_byte": 255,
  "rms": 14.05,
  "sample_alignment_ok": true,
  "chunks": 53,
  "chunk_lengths": [
    {
      "offset": 0,
      "len": 2040
    },
    {
      "offset": 2040,
      "len": 2040
    },
    {
      "offset": 4080,
      "len": 2040
    },
    {
      "offset": 6120,
      "len": 2040
    },
    {
      "offset": 8160,
      "len": 2040
    },
    {
      "offset": 10200,
      "len": 2040
    },
    {
      "offset": 12240,
      "len": 2040
    },
    {
      "offset": 14280,
      "len": 2040
    },
    {
      "offset": 16320,
      "len": 2040
    },
    {
      "offset": 18360,
      "len": 2040
    },
    {
      "offset": 20400,
      "len": 2040
    },
    {
      "offset": 22440,
      "len": 2040
    },
    {
      "offset": 24480,
      "len": 2040
    },
    {
      "offset": 26520,
      "len": 2040
    },
    {
      "offset": 28560,
      "len": 2040
    },
    {
      "offset": 30600,
      "len": 2040
    },
    {
      "offset": 32640,
      "len": 2040
    },
    {
      "offset": 34680,
      "len": 2040
    },
    {
      "offset": 36720,
      "len": 2040
    },
    {
      "offset": 38760,
      "len": 2040
    },
    {
      "offset": 40800,
      "len": 2040
    },
    {
      "offset": 42840,
      "len": 2040
    },
    {
      "offset": 44880,
      "len": 2040
    },
    {
      "offset": 46920,
      "len": 2040
    },
    {
      "offset": 48960,
      "len": 2040
    },
    {
      "offset": 51000,
      "len": 2040
    },
    {
      "offset": 53040,
      "len": 2040
    },
    {
      "offset": 55080,
      "len": 2040
    },
    {
      "offset": 57120,
      "len": 2040
    },
    {
      "offset": 59160,
      "len": 2040
    },
    {
      "offset": 61200,
      "len": 2040
    },
    {
      "offset": 63240,
      "len": 2040
    },
    {
      "offset": 65280,
      "len": 2040
    },
    {
      "offset": 67320,
      "len": 2040
    },
    {
      "offset": 69360,
      "len": 2040
    },
    {
      "offset": 71400,
      "len": 2040
    },
    {
      "offset": 73440,
      "len": 2040
    },
    {
      "offset": 75480,
      "len": 2040
    },
    {
      "offset": 77520,
      "len": 2040
    },
    {
      "offset": 79560,
      "len": 2040
    },
    {
      "offset": 81600,
      "len": 2040
    },
    {
      "offset": 83640,
      "len": 2040
    },
    {
      "offset": 85680,
      "len": 2040
    },
    {
      "offset": 87720,
      "len": 2040
    },
    {
      "offset": 89760,
      "len": 2040
    },
    {
      "offset": 91800,
      "len": 2040
    },
    {
      "offset": 93840,
      "len": 2040
    },
    {
      "offset": 95880,
      "len": 2040
    },
    {
      "offset": 97920,
      "len": 2040
    },
    {
      "offset": 99960,
      "len": 2040
    },
    {
      "offset": 102000,
      "len": 2040
    },
    {
      "offset": 104040,
      "len": 2040
    },
    {
      "offset": 106080,
      "len": 1184
    }
  ],
  "reported_len": 107264,
  "voice_len": 107264,
  "voice_seq": 6,
  "voice_flags": 2,
  "clip_ready": true,
  "recording_after_stop": false,
  "status_clear_sent": true,
  "status_clear_status": 0,
  "clip_cleared_after_status": true,
  "status_idle_sent": true,
  "cancel_probe": {
    "start_status": 0,
    "cancel_status": 0,
    "flags_after": 0,
    "clip_ready_after": false,
    "recording_after": false,
    "ok": true,
    "rpc": {
      "start": {
        "seq": 63,
        "label": "voice_cancel_probe_start",
        "method": 9,
        "payload_hex": "0100",
        "response_hex": "00",
        "response_bytes": 1,
        "ok": true,
        "error": null,
        "status_byte": 0,
        "accepted": true,
        "elapsed_seconds": 2.05,
        "transport_ok": true
      },
      "cancel": {
        "seq": 64,
        "label": "voice_cancel_probe_cancel",
        "method": 9,
        "payload_hex": "0300",
        "response_hex": "00",
        "response_bytes": 1,
        "ok": true,
        "error": null,
        "status_byte": 0,
        "accepted": true,
        "elapsed_seconds": 2.08,
        "transport_ok": true
      },
      "poll": {
        "seq": 65,
        "label": "voice_cancel_probe_poll",
        "method": 6,
        "payload_hex": "",
        "response_hex": "4147503101000004720000000100000001000000000000000600000000000000",
        "response_bytes": 32,
        "ok": true,
        "error": null,
        "agp1_valid": true,
        "elapsed_seconds": 2.11,
        "transport_ok": true
      }
    }
  },
  "errors": [],
  "warnings": [],
  "polls": [
    {
      "seq": 6,
      "label": "voice_poll_after_stop",
      "method": 6,
      "payload_hex": "",
      "response_hex": "414750310102000472000000010000000100000000a301000600000000000000",
      "response_bytes": 32,
      "ok": true,
      "error": null,
      "agp1_valid": true,
      "elapsed_seconds": 2.05,
      "transport_ok": true
    },
    {
      "seq": 61,
      "label": "voice_poll_after_clear",
      "method": 6,
      "payload_hex": "",
      "response_hex": "4147503101000004720000000100000001000000000000000600000000000000",
      "response_bytes": 32,
      "ok": true,
      "error": null,
      "agp1_valid": true,
      "elapsed_seconds": 2.09,
      "transport_ok": true
    }
  ],
  "voice_flags_before": 0,
  "poll_before": {
    "seq": 3,
    "label": "voice_pre_poll",
    "method": 6,
    "payload_hex": "",
    "response_hex": "4147503101000004720000000100000001000000000000000500000000000000",
    "response_bytes": 32,
    "ok": true,
    "error": null,
    "agp1_valid": true,
    "elapsed_seconds": 2.05,
    "transport_ok": true
  },
  "start_rpc": {
    "seq": 4,
    "label": "voice_cmd_start_record",
    "method": 9,
    "payload_hex": "0100",
    "response_hex": "00",
    "res
```

## Agents

```json
{
  "demo": {
    "count": 4,
    "state": "rows",
    "probe": {
      "rows": [
        {
          "row": 0,
          "x0": 28,
          "y0": 88,
          "x1": 452,
          "y1": 163,
          "center": [
            240,
            126
          ],
          "ink": 4524,
          "nonblack": 32132,
          "left_ink": 1234,
          "peak": 255,
          "accent_px": 2284,
          "ink_ok": true
        },
        {
          "row": 1,
          "x0": 28,
          "y0": 170,
          "x1": 452,
          "y1": 245,
          "center": [
            240,
            208
          ],
          "ink": 2361,
          "nonblack": 32116,
          "left_ink": 654,
          "peak": 247,
          "accent_px": 0,
          "ink_ok": true
        },
        {
          "row": 2,
          "x0": 28,
          "y0": 252,
          "x1": 452,
          "y1": 327,
          "center": [
            240,
            290
          ],
          "ink": 2663,
          "nonblack": 32116,
          "left_ink": 795,
          "peak": 247,
          "accent_px": 0,
          "ink_ok": true
        },
        {
          "row": 3,
          "x0": 28,
          "y0": 334,
          "x1": 452,
          "y1": 409,
          "center": [
            240,
            372
          ],
          "ink": 2298,
          "nonblack": 32116,
          "left_ink": 666,
          "peak": 247,
          "accent_px": 0,
          "ink_ok": true
        }
      ],
      "rows_inked": 4,
      "state": "rows",
      "empty_ink": 6014,
      "empty_nonblack": 63423,
      "empty_rect": [
        110,
        120,
        371,
        381
      ],
      "stop_ink": 611,
      "stop_present": true,
      "stop_rect": [
        356,
        424,
        453,
        455
      ],
      "hint_ink": 361,
      "selected_row_guess": 0
    },
    "content_ok": true,
    "detail": {
      "expected_count": 4,
      "state": "rows",
      "rows_inked": 4,
      "stop_present": true,
      "stop_ink": 611,
      "empty_ink": 6014,
      "selected_row_guess": 0,
      "expected_rows": 4
    },
    "selection": {
      "phase": "demo",
      "target_row": 1,
      "tap": [
        240,
        208
      ],
      "selected_after": 1,
      "count_after": 4,
      "pixel_selected_guess": 1,
      "rpc": {
        "seq": 2,
        "label": "demo_agent_poll_after_row_tap",
        "method": 6,
        "payload_hex": "",
        "response_hex": "4147503101000104720000000100000001000000000000000500000000000000",
        "response_bytes": 32,
        "ok": true,
        "error": null,
        "agp1_valid": true,
        "elapsed_seconds": 2.01,
        "transport_ok": true
      }
    }
  },
  "live": {
    "count": 4,
    "state": "rows",
    "probe": {
      "rows": [
        {
          "row": 0,
          "x0": 28,
          "y0": 88,
          "x1": 452,
          "y1": 163,
          "center": [
            240,
            126
          ],
          "ink": 4519,
          "nonblack": 32132,
          "left_ink": 1234,
          "peak": 255,
          "accent_px": 2284,
          "ink_ok": true
        },
        {
          "row": 1,
          "x0": 28,
          "y0": 170,
          "x1": 452,
          "y1": 245,
          "center": [
            240,
            208
          ],
          "ink": 2361,
          "nonblack": 32116,
          "left_ink": 654,
          "peak": 247,
          "accent_px": 0,
          "ink_ok": true
        },
        {
          "row": 2,
          "x0": 28,
          "y0": 252,
          "x1": 452,
          "y1": 327,
          "center": [
            240,
            290
          ],
          "ink": 2663,
          "nonblack": 32116,
          "left_ink": 795,
          "peak": 247,
          "accent_px": 0,
          "ink_ok": true
        },
        {
          "row": 3,
          "x0": 28,
          "y0": 334,
          "x1": 452,
          "y1": 409,
          "center": [
            240,
            372
          ],
          "ink": 2298,
          "nonblack": 32116,
          "left_ink": 666,
          "peak": 247,
          "accent_px": 0,
          "ink_ok": true
        }
      ],
      "rows_inked": 4,
      "state": "rows",
      "empty_ink": 6009,
      "empty_nonblack": 63423,
      "empty_rect": [
        110,
        120,
        371,
        381
      ],
      "stop_ink": 611,
      "stop_present": true,
      "stop_rect": [
        356,
        424,
        453,
        455
      ],
      "hint_ink": 361,
      "selected_row_guess": 0
    },
    "content_ok": true,
    "detail": {
      "expected_count": 4,
      "state": "rows",
      "rows_inked": 4,
      "stop_present": true,
      "stop_ink": 611,
      "empty_ink": 6009,
      "selected_row_guess": 0,
      "expected_rows": 4
    }
  }
}
```

## Live

```json
{
  "source": "opencode",
  "sample": false,
  "real": true,
  "blocked": false,
  "errors": [],
  "agent_deck_env": null,
  "service_start": {
    "ok": true,
    "error": null,
    "command": [
      "D:\\Mosaico\\esp-idf-tools\\python_env\\idf6.2_py3.12_env\\Scripts\\python.EXE",
      "-X",
      "utf8",
      "-m",
      "av_bridge.push_service",
      "--source",
      "opencode",
      "--interval",
      "4",
      "--max-ticks",
      "14",
      "--json",
      "--workspace",
      "D:\\Mosaico\\agent_vane_ws",
      "--project",
      "projects/token_dial",
      "--device-id",
      "4553502d49524953010030eda0f4609e",
      "--out",
      "D:\\Mosaico\\token_dial\\evidence\\firmware\\v1.0\\final\\service_out",
      "--state-file",
      "D:\\Mosaico\\token_dial\\evidence\\firmware\\v1.0\\final\\service_state.json"
    ],
    "pid": 18828,
    "log_path": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v1.0\\final\\logs\\push_service.log"
  },
  "first_tick_seconds": 3.62,
  "provenance_errors": [],
  "snapshot_t0": {
    "windows": {
      "hero_left": 95.0,
      "week_left": 25.0,
      "extra_left": 52.0,
      "master_id": "five_hour"
    },
    "state": "normal",
    "provider": "opencode",
    "source": "official",
    "raw_source": "opencode_go.usage",
    "observed_at": "2026-12-22T16:14:18Z",
    "sequence": 1,
    "path": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v1.0\\final\\snapshots\\snapshot_opencode_t0.json"
  },
  "events_at_t1": [
    {
      "tick": 1,
      "ts": "2026-12-22T16:14:18Z",
      "ok": true,
      "sent": true,
      "source": "opencode",
      "sequence": 1797956058,
      "provider": "opencode",
      "state": "normal",
      "hero_left_pct": 95,
      "week_left_pct": 25,
      "sample": false,
      "origin": "opencode_live_module",
      "status": 0,
      "error": null,
      "observed_unix": 1797956058,
      "final": false,
      "state_saved": true
    },
    {
      "tick": 2,
      "ts": "2026-12-22T16:14:25Z",
      "ok": true,
      "sent": true,
      "source": "opencode",
      "sequence": 1797956065,
      "provider": "opencode",
      "state": "normal",
      "hero_left_pct": 95,
      "week_left_pct": 25,
      "sample": false,
      "origin": "opencode_live_module",
      "status": 0,
      "error": null,
      "observed_unix": 1797956065,
      "final": false,
      "state_saved": true
    },
    {
      "tick": 3,
      "ts": "2026-12-22T16:14:32Z",
      "ok": true,
      "sent": true,
      "source": "opencode",
      "sequence": 1797956072,
      "provider": "opencode",
      "state": "normal",
      "hero_left_pct": 95,
      "week_left_pct": 25,
      "sample": false,
      "origin": "opencode_live_module",
      "status": 0,
      "error": null,
      "observed_unix": 1797956072,
      "final": false,
      "state_saved": true
    }
  ],
  "rounds_ok": 3,
  "snapshot_t1": {
    "windows": {
      "hero_left": 95.0,
      "week_left": 25.0,
      "extra_left": 52.0,
      "master_id": "five_hour"
    },
    "observed_at": "2026-12-22T16:14:32Z",
    "sequence": 3,
    "path": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v1.0\\final\\snapshots\\snapshot_opencode_t1.json"
  },
  "gap_seconds": 17.02,
  "service_stop": {
    "pid": 18828,
    "killed": true,
    "method": "taskkill /PID <our-pid> /T /F",
    "exit_code": 1,
    "taskkill_exit": 0,
    "taskkill_output": "�ɹ�: ����ֹ PID 39876 (���� PID 2952 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 2952 (���� PID 36144 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 36144 (���� PID 35996 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 35996 (���� PID 32116 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 32116 (���� PID 18828 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 18828 (���� PID 36068 �ӽ���)�Ľ��̡�"
  },
  "service_stop_final": {
    "pid": null,
    "killed": true,
    "method": "no_process",
    "exit_code": null
  }
}
```

| # | label | method | payload hex | response hex | status | ok | elapsed |
| ---: | --- | ---: | --- | --- | ---: | --- | ---: |
| 1 | `rpc_agent_poll_initial` | 6 | `` | `41475031010000047200000001000000…` | None | True | 2.12 |
| 2 | `demo_agent_poll_after_row_tap` | 6 | `` | `41475031010001047200000001000000…` | None | True | 2.01 |
| 3 | `voice_pre_poll` | 6 | `` | `41475031010000047200000001000000…` | None | True | 2.05 |
| 4 | `voice_cmd_start_record` | 9 | `0100` | `00` | 0 | True | 1.97 |
| 5 | `voice_cmd_stop_record` | 9 | `0200` | `00` | 0 | True | 1.98 |
| 6 | `voice_poll_after_stop` | 6 | `` | `41475031010200047200000001000000…` | None | True | 2.05 |
| 7 | `voice_chunk_00_off0` | 7 | `00000000` | `415544310100f8071100fafff8fffbff…` | None | True | 2.08 |
| 8 | `voice_chunk_01_off2040` | 7 | `f8070000` | `415544310100f807e2ffe3fff5ff0100…` | None | True | 2.02 |
| 9 | `voice_chunk_02_off4080` | 7 | `f00f0000` | `415544310100f8070200040017001900…` | None | True | 1.98 |
| 10 | `voice_chunk_03_off6120` | 7 | `e8170000` | `415544310100f8070200050007000b00…` | None | True | 1.98 |
| 11 | `voice_chunk_04_off8160` | 7 | `e01f0000` | `415544310100f80708000a000b000600…` | None | True | 2.0 |
| 12 | `voice_chunk_05_off10200` | 7 | `d8270000` | `415544310100f80716000d00f8fff7ff…` | None | True | 2.06 |
| 13 | `voice_chunk_06_off12240` | 7 | `d02f0000` | `415544310100f807190014000a00f6ff…` | None | True | 2.03 |
| 14 | `voice_chunk_07_off14280` | 7 | `c8370000` | `415544310100f8070000f3ffecfff3ff…` | None | True | 2.08 |
| 15 | `voice_chunk_08_off16320` | 7 | `c03f0000` | `415544310100f807dfffedff03000c00…` | None | True | 1.98 |
| 16 | `voice_chunk_09_off18360` | 7 | `b8470000` | `415544310100f80702000d000700f2ff…` | None | True | 2.06 |
| 17 | `voice_chunk_10_off20400` | 7 | `b04f0000` | `415544310100f807030007000900fdff…` | None | True | 2.22 |
| 18 | `voice_chunk_11_off22440` | 7 | `a8570000` | `415544310100f807ffff040007000700…` | None | True | 2.03 |
| 19 | `voice_chunk_12_off24480` | 7 | `a05f0000` | `415544310100f80712000a00f8fffbff…` | None | True | 2.05 |
| 20 | `voice_chunk_13_off26520` | 7 | `98670000` | `415544310100f8071100efffedff0000…` | None | True | 2.03 |
| 21 | `voice_chunk_14_off28560` | 7 | `906f0000` | `415544310100f8070e0013000700ffff…` | None | True | 2.06 |
| 22 | `voice_chunk_15_off30600` | 7 | `88770000` | `415544310100f8070800f8fff5ffe6ff…` | None | True | 2.05 |
| 23 | `voice_chunk_16_off32640` | 7 | `807f0000` | `415544310100f8071000f8fff7fffeff…` | None | True | 2.03 |
| 24 | `voice_chunk_17_off34680` | 7 | `78870000` | `415544310100f807f8ffffff14001300…` | None | True | 2.0 |
| 25 | `voice_chunk_18_off36720` | 7 | `708f0000` | `415544310100f807f4ffeffff1ffefff…` | None | True | 2.03 |
| 26 | `voice_chunk_19_off38760` | 7 | `68970000` | `415544310100f807fbfff7ffe9fff1ff…` | None | True | 2.06 |
| 27 | `voice_chunk_20_off40800` | 7 | `609f0000` | `415544310100f807f1ffebffecfffaff…` | None | True | 2.05 |
| 28 | `voice_chunk_21_off42840` | 7 | `58a70000` | `415544310100f807edfff7fff9fffaff…` | None | True | 2.11 |
| 29 | `voice_chunk_22_off44880` | 7 | `50af0000` | `415544310100f807fbfff0fff2fffaff…` | None | True | 2.06 |
| 30 | `voice_chunk_23_off46920` | 7 | `48b70000` | `415544310100f807faffefffe8ffedff…` | None | True | 2.05 |
| 31 | `voice_chunk_24_off48960` | 7 | `40bf0000` | `415544310100f8071b000300f1ffe7ff…` | None | True | 2.03 |
| 32 | `voice_chunk_25_off51000` | 7 | `38c70000` | `415544310100f807080009000300f4ff…` | None | True | 2.0 |
| 33 | `voice_chunk_26_off53040` | 7 | `30cf0000` | `415544310100f80704000800fbffebff…` | None | True | 2.02 |
| 34 | `voice_chunk_27_off55080` | 7 | `28d70000` | `415544310100f80706000a001c001800…` | None | True | 2.05 |
| 35 | `voice_chunk_28_off57120` | 7 | `20df0000` | `415544310100f807defff1ff00000500…` | None | True | 2.03 |
| 36 | `voice_chunk_29_off59160` | 7 | `18e70000` | `415544310100f807f1fff2fffaff0800…` | None | True | 2.12 |
| 37 | `voice_chunk_30_off61200` | 7 | `10ef0000` | `415544310100f807160010000300f1ff…` | None | True | 2.25 |
| 38 | `voice_chunk_31_off63240` | 7 | `08f70000` | `415544310100f807f9ff0000f6fff0ff…` | None | True | 2.17 |
| 39 | `voice_chunk_32_off65280` | 7 | `00ff0000` | `415544310100f807f4fff7fff7ff0600…` | None | True | 2.19 |
| 40 | `voice_chunk_33_off67320` | 7 | `f8060100` | `415544310100f807fcff0f0014001b00…` | None | True | 2.14 |
| 41 | `voice_chunk_34_off69360` | 7 | `f00e0100` | `415544310100f8071300180015000600…` | None | True | 2.0 |
| 42 | `voice_chunk_35_off71400` | 7 | `e8160100` | `415544310100f80707000f0015000a00…` | None | True | 2.08 |
| 43 | `voice_chunk_36_off73440` | 7 | `e01e0100` | `415544310100f807f9ff0c000d00ffff…` | None | True | 2.02 |
| 44 | `voice_chunk_37_off75480` | 7 | `d8260100` | `415544310100f807f7ff030008001400…` | None | True | 2.08 |
| 45 | `voice_chunk_38_off77520` | 7 | `d02e0100` | `415544310100f807fffff4fff2fff9ff…` | None | True | 2.11 |
| 46 | `voice_chunk_39_off79560` | 7 | `c8360100` | `415544310100f8070000ffff06000200…` | None | True | 2.09 |
| 47 | `voice_chunk_40_off81600` | 7 | `c03e0100` | `415544310100f807e3fffaff04000400…` | None | True | 2.02 |
| 48 | `voice_chunk_41_off83640` | 7 | `b8460100` | `415544310100f807ddffe5ffeffff8ff…` | None | True | 2.03 |
| 49 | `voice_chunk_42_off85680` | 7 | `b04e0100` | `415544310100f807feff000003000000…` | None | True | 2.03 |
| 50 | `voice_chunk_43_off87720` | 7 | `a8560100` | `415544310100f807e8fff2ff06000400…` | None | True | 1.97 |
| 51 | `voice_chunk_44_off89760` | 7 | `a05e0100` | `415544310100f8071b0025001b001200…` | None | True | 2.01 |
| 52 | `voice_chunk_45_off91800` | 7 | `98660100` | `415544310100f8070100f0fff7ff0b00…` | None | True | 2.02 |
| 53 | `voice_chunk_46_off93840` | 7 | `906e0100` | `415544310100f807fbfffeff13002800…` | None | True | 2.06 |
| 54 | `voice_chunk_47_off95880` | 7 | `88760100` | `415544310100f8071e000e00f8ff0500…` | None | True | 2.03 |
| 55 | `voice_chunk_48_off97920` | 7 | `807e0100` | `415544310100f8070f0008000e001f00…` | None | True | 1.98 |
| 56 | `voice_chunk_49_off99960` | 7 | `78860100` | `415544310100f807f7fff6fff1ffebff…` | None | True | 2.03 |
| 57 | `voice_chunk_50_off102000` | 7 | `708e0100` | `415544310100f807e7fff7fff2ffefff…` | None | True | 2.03 |
| 58 | `voice_chunk_51_off104040` | 7 | `68960100` | `415544310100f8070700fdfff1fff6ff…` | None | True | 1.98 |
| 59 | `voice_chunk_52_off106080` | 7 | `609e0100` | `415544310100a004f3ffe5ffd9ffd9ff…` | None | True | 2.03 |
| 60 | `voice_status_state1_clear_clip` | 8 | `415653310101000000000000` | `00` | 0 | True | 2.02 |
| 61 | `voice_poll_after_clear` | 6 | `` | `41475031010000047200000001000000…` | None | True | 2.09 |
| 62 | `voice_status_state0_idle` | 8 | `415653310100000000000000` | `00` | 0 | True | 2.08 |
| 63 | `voice_cancel_probe_start` | 9 | `0100` | `00` | 0 | True | 2.05 |
| 64 | `voice_cancel_probe_cancel` | 9 | `0300` | `00` | 0 | True | 2.08 |
| 65 | `voice_cancel_probe_poll` | 6 | `` | `41475031010000047200000001000000…` | None | True | 2.11 |
| 66 | `live_agent_poll_in_agents` | 6 | `` | `41475031010000047300000001000000…` | None | True | 2.06 |

## Screenshots

| file | topbar | ring% | prov bw | week seg | cap accent | lens dots | tab accent | chevron | safety | agents | pulse ok | sha256 |
| --- | --- | ---: | ---: | ---: | --- | --- | ---: | ---: | --- | --- | --- | --- |
| `main_demo_v10_initial.png` | demo | 65.7 | 126 | 5 | signal:353 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `5b65f84b495d` |
| `agents_v10.png` | demo | 3.7 | 140 | None | signal:624 | 5/-1/None | -1 | 30 | ok | rows:4/stop=True | True | `89c5b2f75f0e` |
| `main_demo_after_agents.png` | demo | 65.3 | 126 | 5 | signal:352 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `389bf36ccc51` |
| `main_swipe_right_1_wk.png` | demo | 42.7 | 127 | 5 | signal:357 | 3/1/signal | -1 | 0 | ok | rows:4/stop=True | True | `36e26db70f8b` |
| `main_swipe_right_2_30d.png` | demo | 72.3 | 134 | 5 | signal:355 | 3/2/signal | -1 | 0 | ok | rows:4/stop=True | True | `4ee79e2d9c35` |
| `main_swipe_right_3_5h.png` | demo | 65.7 | 126 | 5 | signal:353 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `6d58260e3e25` |
| `main_swipe_left_1_30d.png` | demo | 72.7 | 134 | 5 | signal:357 | 3/2/signal | -1 | 0 | ok | rows:4/stop=True | True | `204129dc8883` |
| `main_swipe_left_2_wk.png` | demo | 42.7 | 127 | 5 | signal:355 | 3/1/signal | -1 | 0 | ok | rows:4/stop=True | True | `7e59b907b8cb` |
| `main_swipe_left_3_5h.png` | demo | 65.7 | 126 | 5 | signal:355 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `84a51bafee5e` |
| `detail_pulse_v10.png` | demo | 12.3 | 140 | None | signal:1528 | 0/-1/None | 0 | 30 | ok | rows:4/stop=True | True | `c37159e128b9` |
| `main_after_pulse_5h.png` | demo | 65.7 | 126 | 5 | signal:353 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `3f6ab141affb` |
| `main_after_pulse_wk.png` | demo | 42.7 | 127 | 5 | signal:355 | 3/1/signal | -1 | 0 | ok | rows:4/stop=True | True | `7e59b907b8cb` |
| `main_after_pulse_backpill.png` | demo | 42.7 | 127 | 5 | signal:355 | 3/1/signal | -1 | 0 | ok | rows:4/stop=True | True | `4c81cdf7fcfd` |
| `main_pulse_restored_lens0.png` | demo | 65.7 | 126 | 5 | signal:355 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `a08bc3c8028d` |
| `live_main_v10.png` | live | 96.7 | 139 | 3 | signal:357 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `26c9e7974f67` |
| `live_main_wk_v10.png` | live | 26.7 | 140 | 3 | signal:355 | 3/1/signal | -1 | 0 | ok | rows:4/stop=True | False | `5002c7c2e15f` |
| `live_main_30d_v10.png` | live | 53.7 | 137 | 3 | signal:341 | 3/2/signal | -1 | 0 | ok | rows:4/stop=True | True | `d721d146b54d` |
| `live_main_lens0_back_v10.png` | live | 96.7 | 139 | 3 | signal:355 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `da25c7a02191` |
| `live_main_t1_v10.png` | live | 96.7 | 139 | 3 | signal:357 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `f956cf1ec4c1` |
| `agents_live_v10.png` | live | 3.7 | 140 | None | signal:624 | 5/-1/None | -1 | 30 | ok | rows:4/stop=True | True | `2952cb2bf871` |
| `main_live_after_agents.png` | live | 96.7 | 139 | 3 | signal:354 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `253fc6f68629` |
| `after_stop_demo.png` | demo | 65.3 | 126 | 5 | signal:352 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `cf28ddcd9f93` |
| `final_main_demo_v10.png` | demo | 65.3 | 126 | 5 | signal:352 | 3/0/signal | -1 | 0 | ok | rows:4/stop=True | True | `a5277ea08bb1` |

## Cleanup

```json
{
  "started_by_us": true,
  "pid": 10844,
  "url": "http://127.0.0.1:58183",
  "session_id": null,
  "steps": [
    {
      "step": "release_device",
      "device_id": "4553502d49524953010030eda0f4609e",
      "ok": true,
      "exit_code": 0,
      "elapsed_seconds": 0.53,
      "json": {
        "released": "device:4553502d49524953010030eda0f4609e"
      },
      "stderr_tail": ""
    },
    {
      "step": "kill_our_client_tree",
      "pid": 10844,
      "killed": true,
      "method": "taskkill /PID <our-pid> /T /F",
      "exit_code": 1,
      "taskkill_exit": 0,
      "taskkill_output": "�ɹ�: ����ֹ PID 25960 (���� PID 11096 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 11096 (���� PID 42856 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 42856 (���� PID 10056 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 10056 (���� PID 10844 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 10844 (���� PID 36068 �ӽ���)�Ľ��̡�"
    }
  ],
  "clean": true,
  "idle_wait_seconds": 0.0,
  "status_after_idle_wait": {
    "running": false,
    "session": null,
    "orphaned_sessions": null
  },
  "final_status": {
    "running": false,
    "session": null,
    "orphaned_sessions": null
  }
}
```

