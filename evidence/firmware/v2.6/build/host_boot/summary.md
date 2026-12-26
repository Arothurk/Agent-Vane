# Token Dial v2.6 host boot/standby verification
PASS 20/20 · host sim runs 23

- PASS `boot_active_before_handoff` — {"0": [true, 0], "12": [true, 0], "29": [true, 0]}
- PASS `boot_handoff_tick_30` — {"tick30": 30, "boot30": false, "boot34": false}
- PASS `boot_p0_base_frame_only_topbar` — {"nonblack": 741, "below70": 0}
- PASS `boot_safe_area_and_no_status_corner` — "boot frames keep [24,456]x[20,460] and top-right status corner empty"
- PASS `boot_track_trace_and_ticks` — {"ink": {"0": 741, "4": 15026, "8": 22588, "12": 22612, "29": 22252}}
- PASS `boot_nameplate_enters_and_fades` — {"center_ink": {"0": 0, "4": 0, "8": 2894, "12": 2918, "20": 2918, "29": 2868}}
- PASS `boot_probe_accent_only_mid_sequence` — {"accent_pixels": {"0": 0, "4": 0, "8": 297, "12": 578, "16": 576, "24": 575, "29": 507}}
- PASS `boot_frames_all_distinct` — {"0": "6c6054147cb2", "8": "dd354e2e9fd6", "16": "8b0c567e7bf2", "24": "ba3a94cdf6d0", "29": "f8e99cc497da"}
- PASS `handoff_renders_main` — {"ink34": 38948, "boot34": false}
- PASS `boot_touch_skip_enters_main_and_swallows` — {"boot": false, "screen": 0, "pointer": [0, false], "ink": 38855}
- PASS `boot_skip_release_does_not_leak_and_next_tap_works` — {"screen": 1, "pointer_x": 240}
- PASS `boot_reset_skips_without_replay` — {"boot": false, "screen": 0, "ink": 39495}
- PASS `standby_manual_aod_demo_marker` — {"power": 1, "auto": false, "ink": 6288, "cyan": 1424}
- PASS `standby_manual_dim_brighter_than_aod` — {"power": 2, "ink_dim": 6842, "ink_aod": 6288}
- PASS `standby_manual_sleep_black` — {"power": 3, "ink": 0}
- PASS `standby_manual_sleep_tap_wakes_to_previous_screen` — {"power": 0, "screen": 3, "ink": 117783}
- PASS `face_down_enters_sleep` — {"power": 3, "ink": 0}
- PASS `face_down_touch_wake_swallows_tap` — {"power": 0, "screen": 0, "ink": 39476}
- PASS `idle_60s_boundary_demo_goes_sleep` — {"tick1828": 0, "tick1829": 3, "auto": true, "ink": 0}
- PASS `idle_touch_resets_countdown` — {"power": 0, "screen": 1}
