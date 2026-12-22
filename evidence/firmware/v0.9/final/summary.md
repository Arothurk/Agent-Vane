# Token Dial v0.9 QA（Refined Display + Control Settings + RPC + LIVE）

- 时间：2026-12-22T21:05:54+08:00 → 2026-12-22T21:09:17+08:00
- 状态：`completed`，ok=`True`，checks=61/61
- 设备：`4553502d49524953010030eda0f4609e` app=0.9.0 boot=498187941501973576
- 截图：30，手势：20，RPC：26

## Checks

- **PASS** `version_gate_0_9` — {"app_version": "0.9.0", "boot_id": 498187941501973576, "forced": false}
- **PASS** `initial_main_demo_claude_normal` — {"frame": {"file": "main_demo_v09_initial.png", "sha256": "0b8c6947dc45cea2", "topbar_mode": "demo", "ring_sweep_pct": 65.3, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 352, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "s
- **PASS** `initial_main_v09_accent_signal_lens0` — {"frame": {"file": "main_demo_v09_initial.png", "sha256": "0b8c6947dc45cea2", "topbar_mode": "demo", "ring_sweep_pct": 65.3, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 352, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "s
- **PASS** `settings_prefs_baseline_get` — {"prefs": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 0, "show_30d": 1, "default_lens": 0}, "rpc": {"seq": 1, "label": "settings_prefs_baseline", "service": "0x2001", "method": 3, "payload_hex": "", "response_hex": "415643310
- **PASS** `settings_enter_hub` — {"frame": {"file": "hub_v09_demo.png", "sha256": "932f2146774e2737", "topbar_mode": "demo", "ring_sweep_pct": 8.0, "provider_bw": 58, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 249, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 2, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected
- **PASS** `settings_display_6rows_layout` — {"frame": {"file": "settings_display_6rows.png", "sha256": "2a636902bac2cf86", "topbar_mode": "demo", "ring_sweep_pct": 2.7, "provider_bw": 140, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 551, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 1, "active_index": -1, "active_class": null}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "
- **PASS** `settings_large_type_toggle_on` — {"prefs": {"lang": 0, "large_type": 1, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 0, "show_30d": 1, "default_lens": 0}, "expected": {"lang": 0, "large_type": 1, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "
- **PASS** `settings_large_type_toggle_off` — {"prefs": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 0, "show_30d": 1, "default_lens": 0}, "expected": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "
- **PASS** `settings_accent_toggle_0_to_1` — {"prefs": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 1, "show_30d": 1, "default_lens": 0}, "expected": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "
- **PASS** `settings_accent_cyan_subpage` — {"frame": {"file": "settings_display_accent_cyan.png", "sha256": "63e1854da7c818f9", "topbar_mode": "demo", "ring_sweep_pct": 3.0, "provider_bw": null, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 0, "cyan": 689, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 1, "active_index": -1, "active_class": null}, "selected_tab_accent": -1, "selected_tab_accent_class": 
- **PASS** `settings_display_back_to_hub` — {"frame": {"file": "hub_v09_from_display.png", "sha256": "aea93c25ec687867", "topbar_mode": "demo", "ring_sweep_pct": 8.0, "provider_bw": 58, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 0, "cyan": 249, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 2, "active_index": 0, "active_class": "cyan"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "se
- **PASS** `main_accent_cyan_cap_and_dot` — {"frame": {"file": "main_accent_cyan.png", "sha256": "bd0fdc384f763193", "topbar_mode": "demo", "ring_sweep_pct": 65.7, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 0, "cyan": 351, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "cyan"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected
- **PASS** `settings_accent_before_restore_is_cyan` — {"prefs": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 1, "show_30d": 1, "default_lens": 0}, "rpc": {"seq": 5, "label": "settings_accent_before_restore", "service": "0x2001", "method": 3, "payload_hex": "", "response_hex": "41
- **PASS** `settings_accent_restore_set_accepted` — {"status": 0, "rpc": {"seq": 6, "label": "settings_accent_restore_set_signal", "service": "0x2001", "method": 2, "payload_hex": "415643310100000000003c00230000010101010001000000", "response_hex": "00", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 3.2, "arguments": ["iris", "rpc", "0x2001", "2", "--payload-hex", "415643310100000000003c002300000101010100010000
- **PASS** `settings_accent_restore_confirmed` — {"prefs": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 0, "show_30d": 1, "default_lens": 0}, "expected": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "
- **PASS** `settings_hub_before_system` — {"frame": {"file": "hub_v09_before_system.png", "sha256": "2749d75dcd503b3a", "topbar_mode": "demo", "ring_sweep_pct": 8.0, "provider_bw": 58, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 249, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 2, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, 
- **PASS** `settings_system_5rows_layout` — {"frame": {"file": "settings_system_5rows.png", "sha256": "b48ac89116c41771", "topbar_mode": "demo", "ring_sweep_pct": 3.3, "provider_bw": 140, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 495, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 1, "active_index": -1, "active_class": null}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "s
- **PASS** `about_v09_opened` — {"frame": {"file": "about_v09.png", "sha256": "6398c563b27d0921", "topbar_mode": "demo", "ring_sweep_pct": 3.0, "provider_bw": 24, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 0, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 0, "active_index": -1, "active_class": null}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_gre
- **PASS** `about_back_to_system` — {"frame": {"file": "settings_system_back.png", "sha256": "298c74e364c53445", "topbar_mode": "demo", "ring_sweep_pct": 3.3, "provider_bw": null, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 434, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 1, "active_index": -1, "active_class": null}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "s
- **PASS** `system_back_to_hub` — {"frame": {"file": "hub_v09_after_system_back.png", "sha256": "bd6a6c3e4db6a836", "topbar_mode": "demo", "ring_sweep_pct": 7.7, "provider_bw": 24, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 282, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 1, "active_index": -1, "active_class": null}, "selected_tab_accent": -1, "selected_tab_accent_class": null,
- **PASS** `hub_back_to_main_after_settings` — {"frame": {"file": "main_v09_after_settings.png", "sha256": "223d6102b4875ce3", "topbar_mode": "demo", "ring_sweep_pct": 65.7, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 353, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, 
- **PASS** `rpc_get_prefs_avc1_valid` — {"rpc": {"seq": 8, "label": "rpc_get_prefs_initial", "service": "0x2001", "method": 3, "payload_hex": "", "response_hex": "415643310100000000003c00230000010101010001000000", "response_bytes": 24, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 3.28, "arguments": ["iris", "rpc", "0x2001", "3", "--payload-hex", "", "--project", "projects/token_dial", "--device-id", "4553502d495249530
- **PASS** `rpc_get_prefs_initial_defaults` — {"prefs": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 0, "show_30d": 1, "default_lens": 0}, "expected": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "
- **PASS** `rpc_set_prefs_amber_no30d_accepted` — {"status": 0, "rpc": {"seq": 9, "label": "rpc_set_prefs_amber_no30d_default_wk", "service": "0x2001", "method": 2, "payload_hex": "415643310100000000003c00230000010101010200010000", "response_hex": "00", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 3.0, "arguments": ["iris", "rpc", "0x2001", "2", "--payload-hex", "415643310100000000003c0023000001010101020001
- **PASS** `rpc_get_prefs_after_amber_no30d` — {"prefs": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 2, "show_30d": 0, "default_lens": 1}, "expected": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "
- **PASS** `main_rpc_amber_no30d_two_dots` — {"frame": {"file": "main_rpc_amber_no30d.png", "sha256": "852908fccb312d8a", "topbar_mode": "demo", "ring_sweep_pct": 65.3, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 0, "cyan": 0, "amber": 347, "violet": 0, "coral": 0}, "lens_dots": {"count": 2, "active_index": 0, "active_class": "amber"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "sel
- **PASS** `rpc_no30d_swipe_rings_only_5h_wk` — {"ring_sequence": [{"step": 0, "ring_sweep_pct": 65.3, "name": "5H", "file": "main_rpc_amber_no30d.png"}, {"step": 1, "ring_sweep_pct": 42.7, "name": "WK", "file": "main_no30d_swipe1.png"}, {"step": 2, "ring_sweep_pct": 65.7, "name": "5H", "file": "main_no30d_swipe2.png"}, {"step": 3, "ring_sweep_pct": 42.7, "name": "WK", "file": "main_no30d_swipe3.png"}, {"step": 4, "ring_sweep_pct": 65.7, "name": "5H", "file": "mai
- **PASS** `rpc_no30d_swipe_final_5h` — {"frame": {"file": "main_no30d_swipe4.png", "sha256": "6bd8023397846ab9", "topbar_mode": "demo", "ring_sweep_pct": 65.7, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 0, "cyan": 0, "amber": 349, "violet": 0, "coral": 0}, "lens_dots": {"count": 2, "active_index": 0, "active_class": "amber"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "select
- **PASS** `rpc_invalid_set_brightness_rejected` — {"status": 1, "rpc": {"seq": 11, "label": "rpc_invalid_set_brightness_5", "service": "0x2001", "method": 2, "payload_hex": "415643310100000000000500230000010101010200010000", "response_hex": "01", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 3.06, "arguments": ["iris", "rpc", "0x2001", "2", "--payload-hex", "415643310100000000000500230000010101010200010000",
- **PASS** `rpc_invalid_set_brightness_no_change` — {"prefs": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 2, "show_30d": 0, "default_lens": 1}, "expected": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "
- **PASS** `rpc_invalid_set_accent_rejected` — {"status": 1, "rpc": {"seq": 13, "label": "rpc_invalid_set_accent_9", "service": "0x2001", "method": 2, "payload_hex": "415643310100000000003c00230000010101010900010000", "response_hex": "01", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 3.19, "arguments": ["iris", "rpc", "0x2001", "2", "--payload-hex", "415643310100000000003c00230000010101010900010000", "--
- **PASS** `rpc_invalid_set_accent_no_change` — {"prefs": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 2, "show_30d": 0, "default_lens": 1}, "expected": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "
- **PASS** `rpc_set_show30d_enabled_accepted` — {"status": 0, "rpc": {"seq": 15, "label": "rpc_set_show30d_on_amber", "service": "0x2001", "method": 2, "payload_hex": "415643310100000000003c00230000010101010201010000", "response_hex": "00", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 2.34, "arguments": ["iris", "rpc", "0x2001", "2", "--payload-hex", "415643310100000000003c00230000010101010201010000", "--
- **PASS** `rpc_get_prefs_show30d_on_matches` — {"prefs": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 2, "show_30d": 1, "default_lens": 1}, "expected": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "
- **PASS** `rpc_action_set_lens1_accepted` — {"status": 0, "rpc": {"seq": 17, "label": "rpc_action_set_lens_1_wk", "service": "0x2001", "method": 4, "payload_hex": "01010000", "response_hex": "00", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 2.23, "arguments": ["iris", "rpc", "0x2001", "4", "--payload-hex", "01010000", "--project", "projects/token_dial", "--device-id", "4553502d49524953010030eda0f4609
- **PASS** `main_remote_wk_ring_42_7_amber` — {"frame": {"file": "main_remote_wk.png", "sha256": "5218cff8932537a1", "topbar_mode": "demo", "ring_sweep_pct": 42.7, "provider_bw": 127, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 0, "cyan": 0, "amber": 348, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 1, "active_class": "amber"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_
- **PASS** `rpc_action_set_lens2_accepted` — {"status": 0, "rpc": {"seq": 18, "label": "rpc_action_set_lens_2_30d", "service": "0x2001", "method": 4, "payload_hex": "01020000", "response_hex": "00", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 2.3, "arguments": ["iris", "rpc", "0x2001", "4", "--payload-hex", "01020000", "--project", "projects/token_dial", "--device-id", "4553502d49524953010030eda0f4609
- **PASS** `main_remote_30d_ring_72_7_amber` — {"frame": {"file": "main_remote_30d.png", "sha256": "6a1fa9700bdaaa1a", "topbar_mode": "demo", "ring_sweep_pct": 72.7, "provider_bw": 134, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 0, "cyan": 0, "amber": 348, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 2, "active_class": "amber"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected
- **PASS** `rpc_action_detail_ledger_accepted` — {"status": 0, "rpc": {"seq": 19, "label": "rpc_action_detail_ledger", "service": "0x2001", "method": 4, "payload_hex": "03010000", "response_hex": "00", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 2.31, "arguments": ["iris", "rpc", "0x2001", "4", "--payload-hex", "03010000", "--project", "projects/token_dial", "--device-id", "4553502d49524953010030eda0f4609
- **PASS** `remote_detail_ledger_tab1_amber` — {"frame": {"file": "remote_detail_ledger.png", "sha256": "0fdd60ad9169bdf6", "topbar_mode": "demo", "ring_sweep_pct": 25.7, "provider_bw": null, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 0, "cyan": 0, "amber": 3336, "violet": 0, "coral": 0}, "lens_dots": {"count": 0, "active_index": -1, "active_class": null}, "selected_tab_accent": 1, "selected_tab_accent_class": "amber"
- **PASS** `rpc_action_hub_accepted` — {"status": 0, "rpc": {"seq": 20, "label": "rpc_action_hub", "service": "0x2001", "method": 4, "payload_hex": "04000000", "response_hex": "00", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 2.42, "arguments": ["iris", "rpc", "0x2001", "4", "--payload-hex", "04000000", "--project", "projects/token_dial", "--device-id", "4553502d49524953010030eda0f4609e", "--jso
- **PASS** `remote_hub_screen` — {"frame": {"file": "remote_hub.png", "sha256": "5f29ff3b8f5df186", "topbar_mode": "demo", "ring_sweep_pct": 7.7, "provider_bw": 24, "week_segments": null, "chevron_px": 30, "safety_within": true, "cap_accent": {"signal": 0, "cyan": 0, "amber": 282, "violet": 0, "coral": 0}, "lens_dots": {"count": 1, "active_index": -1, "active_class": null}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_tab_
- **PASS** `rpc_action_main_accepted` — {"status": 0, "rpc": {"seq": 21, "label": "rpc_action_main", "service": "0x2001", "method": 4, "payload_hex": "02000000", "response_hex": "00", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 2.55, "arguments": ["iris", "rpc", "0x2001", "4", "--payload-hex", "02000000", "--project", "projects/token_dial", "--device-id", "4553502d49524953010030eda0f4609e", "--js
- **PASS** `main_remote_after_hub_keeps_30d` — {"frame": {"file": "main_remote_after_hub.png", "sha256": "96932702613685e8", "topbar_mode": "demo", "ring_sweep_pct": 72.7, "provider_bw": 134, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 0, "cyan": 0, "amber": 347, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 2, "active_class": "amber"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "se
- **PASS** `rpc_invalid_action_rejected` — {"status": 1, "rpc": {"seq": 22, "label": "rpc_invalid_action_9", "service": "0x2001", "method": 4, "payload_hex": "09000000", "response_hex": "01", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 2.3, "arguments": ["iris", "rpc", "0x2001", "4", "--payload-hex", "09000000", "--project", "projects/token_dial", "--device-id", "4553502d49524953010030eda0f4609e", "
- **PASS** `rpc_restore_defaults_accepted` — {"status": 0, "rpc": {"seq": 23, "label": "rpc_restore_defaults", "service": "0x2001", "method": 2, "payload_hex": "415643310100000000003c00230000010101010001000000", "response_hex": "00", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 2.26, "arguments": ["iris", "rpc", "0x2001", "2", "--payload-hex", "415643310100000000003c00230000010101010001000000", "--proj
- **PASS** `rpc_restore_defaults_confirmed` — {"prefs": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "sound_tone": 0, "adaptive_chime": 0, "haptics_on": 1, "haptics_strength": 1, "dnd": 1, "face_dnd": 1, "accent_theme": 0, "show_30d": 1, "default_lens": 0}, "expected": {"lang": 0, "large_type": 0, "reduce_motion": 0, "aod_enabled": 0, "brightness": 60, "sound_on": 0, "sound_volume": 35, "
- **PASS** `rpc_restore_action_main_accepted` — {"status": 0, "rpc": {"seq": 25, "label": "rpc_restore_action_main", "service": "0x2001", "method": 4, "payload_hex": "02000000", "response_hex": "00", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 2.28, "arguments": ["iris", "rpc", "0x2001", "4", "--payload-hex", "02000000", "--project", "projects/token_dial", "--device-id", "4553502d49524953010030eda0f4609e
- **PASS** `rpc_restore_action_lens0_accepted` — {"status": 0, "rpc": {"seq": 26, "label": "rpc_restore_action_lens0", "service": "0x2001", "method": 4, "payload_hex": "01000000", "response_hex": "00", "response_bytes": 1, "transport_ok": true, "ok": true, "error": null, "exit_code": 0, "elapsed_seconds": 2.36, "arguments": ["iris", "rpc", "0x2001", "4", "--payload-hex", "01000000", "--project", "projects/token_dial", "--device-id", "4553502d49524953010030eda0f4609
- **PASS** `rpc_restore_main_demo_5h_signal` — {"frame": {"file": "main_restored_default.png", "sha256": "0edf489f1d14b74d", "topbar_mode": "demo", "ring_sweep_pct": 65.7, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 354, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "s
- **PASS** `live_snapshot_provenance` — {"snapshot": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.9\\final\\snapshots\\snapshot_opencode_t0.json", "errors": []}
- **PASS** `live_main_v09_open_code_5h` — {"frame": {"file": "live_main_v09.png", "sha256": "465bceefa325df6b", "topbar_mode": "live", "ring_sweep_pct": 66.7, "provider_bw": 139, "week_segments": 4, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 357, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_
- **PASS** `live_lens_wk_v09_matches_weekly` — {"frame": {"file": "live_main_wk_v09.png", "sha256": "9f9f140183623e69", "topbar_mode": "live", "ring_sweep_pct": 34.7, "provider_bw": 140, "week_segments": 4, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 355, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 1, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "select
- **PASS** `live_lens_30d_v09_matches_extra` — {"frame": {"file": "live_main_30d_v09.png", "sha256": "878097b8a5311ddd", "topbar_mode": "live", "ring_sweep_pct": 56.7, "provider_bw": 137, "week_segments": 4, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 354, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 2, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selec
- **PASS** `live_lens_cycle_back_5h` — {"frame": {"file": "live_main_lens0_back.png", "sha256": "5b1f5637de8e8614", "topbar_mode": "live", "ring_sweep_pct": 66.7, "provider_bw": 139, "week_segments": 4, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 357, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "se
- **PASS** `live_continuous_gt_16s` — {"gap": 17.03, "ok_events": 3, "service_alive": true, "t0_observed": "2026-12-22T13:08:30Z", "t1_observed": "2026-12-22T13:08:45Z", "t0_seq": 1, "t1_seq": 3, "refreshed": true}
- **PASS** `live_t1_open_code_hero` — {"frame": {"file": "live_main_t1.png", "sha256": "f899b742a7236406", "topbar_mode": "live", "ring_sweep_pct": 66.7, "provider_bw": 139, "week_segments": 4, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 355, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selected_t
- **PASS** `stop_fallback_demo` — {"frame": {"file": "after_stop_demo.png", "sha256": "317bb66bb5940556", "topbar_mode": "demo", "ring_sweep_pct": 65.3, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 352, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selecte
- **PASS** `final_main_demo_v09_claude_64` — {"frame": {"file": "final_main_demo.png", "sha256": "2a68b96e5579d34d", "topbar_mode": "demo", "ring_sweep_pct": 65.7, "provider_bw": 126, "week_segments": 5, "chevron_px": 0, "safety_within": true, "cap_accent": {"signal": 352, "cyan": 0, "amber": 0, "violet": 0, "coral": 0}, "lens_dots": {"count": 3, "active_index": 0, "active_class": "signal"}, "selected_tab_accent": -1, "selected_tab_accent_class": null, "selecte
- **PASS** `no_reboot_and_no_crash` — {"boot_before": 498187941501973576, "boot_after": 498187941501973576, "crash_count": null}
- **PASS** `cleanup_clean_gateway_and_service` — {"gateway_clean": true, "runner_stop": {"pid": null, "killed": true, "method": "no_process", "exit_code": null}, "reason": null}

## RPC

```json
{
  "prefs_initial": {
    "lang": 0,
    "large_type": 0,
    "reduce_motion": 0,
    "aod_enabled": 0,
    "brightness": 60,
    "sound_on": 0,
    "sound_volume": 35,
    "sound_tone": 0,
    "adaptive_chime": 0,
    "haptics_on": 1,
    "haptics_strength": 1,
    "dnd": 1,
    "face_dnd": 1,
    "accent_theme": 0,
    "show_30d": 1,
    "default_lens": 0
  },
  "prefs_amber_no30d": {
    "lang": 0,
    "large_type": 0,
    "reduce_motion": 0,
    "aod_enabled": 0,
    "brightness": 60,
    "sound_on": 0,
    "sound_volume": 35,
    "sound_tone": 0,
    "adaptive_chime": 0,
    "haptics_on": 1,
    "haptics_strength": 1,
    "dnd": 1,
    "face_dnd": 1,
    "accent_theme": 2,
    "show_30d": 0,
    "default_lens": 1
  },
  "no30d_ring_sequence": [
    {
      "step": 0,
      "ring_sweep_pct": 65.3,
      "name": "5H",
      "file": "main_rpc_amber_no30d.png"
    },
    {
      "step": 1,
      "ring_sweep_pct": 42.7,
      "name": "WK",
      "file": "main_no30d_swipe1.png"
    },
    {
      "step": 2,
      "ring_sweep_pct": 65.7,
      "name": "5H",
      "file": "main_no30d_swipe2.png"
    },
    {
      "step": 3,
      "ring_sweep_pct": 42.7,
      "name": "WK",
      "file": "main_no30d_swipe3.png"
    },
    {
      "step": 4,
      "ring_sweep_pct": 65.7,
      "name": "5H",
      "file": "main_no30d_swipe4.png"
    }
  ],
  "no30d_first3": [
    {
      "step": 1,
      "ring_sweep_pct": 42.7,
      "name": "WK",
      "file": "main_no30d_swipe1.png"
    },
    {
      "step": 2,
      "ring_sweep_pct": 65.7,
      "name": "5H",
      "file": "main_no30d_swipe2.png"
    },
    {
      "step": 3,
      "ring_sweep_pct": 42.7,
      "name": "WK",
      "file": "main_no30d_swipe3.png"
    }
  ],
  "no30d_extra_swipes": 1,
  "prefs_show30d_on": {
    "lang": 0,
    "large_type": 0,
    "reduce_motion": 0,
    "aod_enabled": 0,
    "brightness": 60,
    "sound_on": 0,
    "sound_volume": 35,
    "sound_tone": 0,
    "adaptive_chime": 0,
    "haptics_on": 1,
    "haptics_strength": 1,
    "dnd": 1,
    "face_dnd": 1,
    "accent_theme": 2,
    "show_30d": 1,
    "default_lens": 1
  },
  "prefs_restored": {
    "lang": 0,
    "large_type": 0,
    "reduce_motion": 0,
    "aod_enabled": 0,
    "brightness": 60,
    "sound_on": 0,
    "sound_volume": 35,
    "sound_tone": 0,
    "adaptive_chime": 0,
    "haptics_on": 1,
    "haptics_strength": 1,
    "dnd": 1,
    "face_dnd": 1,
    "accent_theme": 0,
    "show_30d": 1,
    "default_lens": 0
  }
}
```

| # | label | method | payload hex | response hex | status | ok | elapsed |
| ---: | --- | ---: | --- | --- | ---: | --- | ---: |
| 1 | `settings_prefs_baseline` | 3 | `` | `415643310100000000003c0023000001…` | None | True | 3.02 |
| 2 | `settings_large_type_on` | 3 | `` | `415643310100000100003c0023000001…` | None | True | 2.69 |
| 3 | `settings_large_type_off` | 3 | `` | `415643310100000000003c0023000001…` | None | True | 3.2 |
| 4 | `settings_accent_cyan` | 3 | `` | `415643310100000000003c0023000001…` | None | True | 2.69 |
| 5 | `settings_accent_before_restore` | 3 | `` | `415643310100000000003c0023000001…` | None | True | 2.91 |
| 6 | `settings_accent_restore_set_signal` | 2 | `415643310100000000003c0023000001…` | `00` | 0 | True | 3.2 |
| 7 | `settings_accent_restore_confirm` | 3 | `` | `415643310100000000003c0023000001…` | None | True | 3.16 |
| 8 | `rpc_get_prefs_initial` | 3 | `` | `415643310100000000003c0023000001…` | None | True | 3.28 |
| 9 | `rpc_set_prefs_amber_no30d_default_wk` | 2 | `415643310100000000003c0023000001…` | `00` | 0 | True | 3.0 |
| 10 | `rpc_get_prefs_after_amber_no30d` | 3 | `` | `415643310100000000003c0023000001…` | None | True | 3.17 |
| 11 | `rpc_invalid_set_brightness_5` | 2 | `41564331010000000000050023000001…` | `01` | 1 | True | 3.06 |
| 12 | `rpc_get_after_invalid_brightness` | 3 | `` | `415643310100000000003c0023000001…` | None | True | 3.49 |
| 13 | `rpc_invalid_set_accent_9` | 2 | `415643310100000000003c0023000001…` | `01` | 1 | True | 3.19 |
| 14 | `rpc_get_after_invalid_accent` | 3 | `` | `415643310100000000003c0023000001…` | None | True | 2.38 |
| 15 | `rpc_set_show30d_on_amber` | 2 | `415643310100000000003c0023000001…` | `00` | 0 | True | 2.34 |
| 16 | `rpc_get_prefs_show30d_on` | 3 | `` | `415643310100000000003c0023000001…` | None | True | 2.26 |
| 17 | `rpc_action_set_lens_1_wk` | 4 | `01010000` | `00` | 0 | True | 2.23 |
| 18 | `rpc_action_set_lens_2_30d` | 4 | `01020000` | `00` | 0 | True | 2.3 |
| 19 | `rpc_action_detail_ledger` | 4 | `03010000` | `00` | 0 | True | 2.31 |
| 20 | `rpc_action_hub` | 4 | `04000000` | `00` | 0 | True | 2.42 |
| 21 | `rpc_action_main` | 4 | `02000000` | `00` | 0 | True | 2.55 |
| 22 | `rpc_invalid_action_9` | 4 | `09000000` | `01` | 1 | True | 2.3 |
| 23 | `rpc_restore_defaults` | 2 | `415643310100000000003c0023000001…` | `00` | 0 | True | 2.26 |
| 24 | `rpc_get_prefs_restored_defaults` | 3 | `` | `415643310100000000003c0023000001…` | None | True | 2.27 |
| 25 | `rpc_restore_action_main` | 4 | `02000000` | `00` | 0 | True | 2.28 |
| 26 | `rpc_restore_action_lens0` | 4 | `01000000` | `00` | 0 | True | 2.36 |

## Live

```json
{
  "source": "opencode",
  "sample": false,
  "real": true,
  "blocked": false,
  "errors": [],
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
      "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.9\\final\\service_out",
      "--state-file",
      "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.9\\final\\service_state.json"
    ],
    "pid": 48912,
    "log_path": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.9\\final\\logs\\push_service.log"
  },
  "first_tick_seconds": 4.02,
  "provenance_errors": [],
  "snapshot_t0": {
    "windows": {
      "hero_left": 65.0,
      "week_left": 33.0,
      "extra_left": 55.0,
      "master_id": "five_hour"
    },
    "state": "normal",
    "provider": "opencode",
    "source": "official",
    "raw_source": "opencode_go.usage",
    "observed_at": "2026-12-22T13:08:30Z",
    "sequence": 1,
    "path": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.9\\final\\snapshots\\snapshot_opencode_t0.json"
  },
  "events_at_t1": [
    {
      "tick": 1,
      "ts": "2026-12-22T13:08:30Z",
      "ok": true,
      "sent": true,
      "source": "opencode",
      "sequence": 1797944910,
      "provider": "opencode",
      "state": "normal",
      "hero_left_pct": 65,
      "week_left_pct": 33,
      "sample": false,
      "origin": "opencode_live_module",
      "status": 0,
      "error": null,
      "observed_unix": 1797944910,
      "final": false,
      "state_saved": true
    },
    {
      "tick": 2,
      "ts": "2026-12-22T13:08:38Z",
      "ok": true,
      "sent": true,
      "source": "opencode",
      "sequence": 1797944918,
      "provider": "opencode",
      "state": "normal",
      "hero_left_pct": 65,
      "week_left_pct": 33,
      "sample": false,
      "origin": "opencode_live_module",
      "status": 0,
      "error": null,
      "observed_unix": 1797944918,
      "final": false,
      "state_saved": true
    },
    {
      "tick": 3,
      "ts": "2026-12-22T13:08:45Z",
      "ok": true,
      "sent": true,
      "source": "opencode",
      "sequence": 1797944925,
      "provider": "opencode",
      "state": "normal",
      "hero_left_pct": 65,
      "week_left_pct": 33,
      "sample": false,
      "origin": "opencode_live_module",
      "status": 0,
      "error": null,
      "observed_unix": 1797944925,
      "final": false,
      "state_saved": true
    }
  ],
  "rounds_ok": 3,
  "snapshot_t1": {
    "windows": {
      "hero_left": 65.0,
      "week_left": 33.0,
      "extra_left": 55.0,
      "master_id": "five_hour"
    },
    "observed_at": "2026-12-22T13:08:45Z",
    "sequence": 3,
    "path": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.9\\final\\snapshots\\snapshot_opencode_t1.json"
  },
  "gap_seconds": 17.03,
  "service_stop": {
    "pid": 48912,
    "killed": true,
    "method": "taskkill /PID <our-pid> /T /F",
    "exit_code": 1,
    "taskkill_exit": 0,
    "taskkill_output": "�ɹ�: ����ֹ PID 35664 (���� PID 48912 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 48912 (���� PID 33120 �ӽ���)�Ľ��̡�"
  },
  "service_stop_final": {
    "pid": null,
    "killed": true,
    "method": "no_process",
    "exit_code": null
  }
}
```

## Screenshots

| file | topbar | ring% | prov bw | week seg | cap accent | lens dots | tab accent | chevron | safety | sha256 |
| --- | --- | ---: | ---: | ---: | --- | --- | ---: | ---: | --- | --- |
| `main_demo_v09_initial.png` | demo | 65.3 | 126 | 5 | signal:352 | 3/0/signal | -1 | 0 | ok | `0b8c6947dc45` |
| `hub_v09_demo.png` | demo | 8.0 | 58 | None | signal:249 | 2/0/signal | -1 | 30 | ok | `932f2146774e` |
| `settings_display_6rows.png` | demo | 2.7 | 140 | None | signal:551 | 1/-1/None | -1 | 30 | ok | `2a636902bac2` |
| `settings_display_accent_cyan.png` | demo | 3.0 | None | None | cyan:689 | 1/-1/None | -1 | 30 | ok | `63e1854da7c8` |
| `hub_v09_from_display.png` | demo | 8.0 | 58 | None | cyan:249 | 2/0/cyan | -1 | 30 | ok | `aea93c25ec68` |
| `main_accent_cyan.png` | demo | 65.7 | 126 | 5 | cyan:351 | 3/0/cyan | -1 | 0 | ok | `bd0fdc384f76` |
| `hub_v09_before_system.png` | demo | 8.0 | 58 | None | signal:249 | 2/0/signal | -1 | 30 | ok | `2749d75dcd50` |
| `settings_system_5rows.png` | demo | 3.3 | 140 | None | signal:495 | 1/-1/None | -1 | 30 | ok | `b48ac89116c4` |
| `about_v09.png` | demo | 3.0 | 24 | None | None:0 | 0/-1/None | -1 | 30 | ok | `6398c563b27d` |
| `settings_system_back.png` | demo | 3.3 | None | None | signal:434 | 1/-1/None | -1 | 30 | ok | `298c74e364c5` |
| `hub_v09_after_system_back.png` | demo | 7.7 | 24 | None | signal:282 | 1/-1/None | -1 | 30 | ok | `bd6a6c3e4db6` |
| `main_v09_after_settings.png` | demo | 65.7 | 126 | 5 | signal:353 | 3/0/signal | -1 | 0 | ok | `223d6102b487` |
| `main_rpc_amber_no30d.png` | demo | 65.3 | 126 | 5 | amber:347 | 2/0/amber | -1 | 0 | ok | `852908fccb31` |
| `main_no30d_swipe1.png` | demo | 42.7 | 127 | 5 | amber:348 | 2/1/amber | -1 | 0 | ok | `bd4a2fb96c0f` |
| `main_no30d_swipe2.png` | demo | 65.7 | 126 | 5 | amber:349 | 2/0/amber | -1 | 0 | ok | `429980bf5321` |
| `main_no30d_swipe3.png` | demo | 42.7 | 127 | 5 | amber:343 | 2/1/amber | -1 | 0 | ok | `4445be785693` |
| `main_no30d_swipe4.png` | demo | 65.7 | 126 | 5 | amber:349 | 2/0/amber | -1 | 0 | ok | `6bd802339784` |
| `main_remote_wk.png` | demo | 42.7 | 127 | 5 | amber:348 | 3/1/amber | -1 | 0 | ok | `5218cff89325` |
| `main_remote_30d.png` | demo | 72.7 | 134 | 5 | amber:348 | 3/2/amber | -1 | 0 | ok | `6a1fa9700bda` |
| `remote_detail_ledger.png` | demo | 25.7 | None | None | amber:3336 | 0/-1/None | 1 | 30 | ok | `0fdd60ad9169` |
| `remote_hub.png` | demo | 7.7 | 24 | None | amber:282 | 1/-1/None | -1 | 30 | ok | `5f29ff3b8f5d` |
| `main_remote_after_hub.png` | demo | 72.7 | 134 | 5 | amber:347 | 3/2/amber | -1 | 0 | ok | `969327026136` |
| `main_restored_default.png` | demo | 65.7 | 126 | 5 | signal:354 | 3/0/signal | -1 | 0 | ok | `0edf489f1d14` |
| `live_main_v09.png` | live | 66.7 | 139 | 4 | signal:357 | 3/0/signal | -1 | 0 | ok | `465bceefa325` |
| `live_main_wk_v09.png` | live | 34.7 | 140 | 4 | signal:355 | 3/1/signal | -1 | 0 | ok | `9f9f14018362` |
| `live_main_30d_v09.png` | live | 56.7 | 137 | 4 | signal:354 | 3/2/signal | -1 | 0 | ok | `878097b8a531` |
| `live_main_lens0_back.png` | live | 66.7 | 139 | 4 | signal:357 | 3/0/signal | -1 | 0 | ok | `5b1f5637de8e` |
| `live_main_t1.png` | live | 66.7 | 139 | 4 | signal:355 | 3/0/signal | -1 | 0 | ok | `f899b742a723` |
| `after_stop_demo.png` | demo | 65.3 | 126 | 5 | signal:352 | 3/0/signal | -1 | 0 | ok | `317bb66bb594` |
| `final_main_demo.png` | demo | 65.7 | 126 | 5 | signal:352 | 3/0/signal | -1 | 0 | ok | `2a68b96e5579` |
