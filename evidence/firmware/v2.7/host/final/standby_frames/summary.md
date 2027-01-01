# Token Dial v2.7 NIGHT DIAL host frames verification
PASS 15/15

- PASS `harness_runs_clean` — "15 scenarios exit 0"
- PASS `live_full_state` — {"state": {"phase": "running", "tick": 49, "pointer_x": 360, "pointer_y": 271, "pointer_down": false, "boot": false, "power": 2, "screen": 3, "standby_auto": false, "brightness": 30, "state_hash": "035a1e98"}, "ink": 9396}
- PASS `live_lite_state` — {"state": {"phase": "running", "tick": 45, "pointer_x": 360, "pointer_y": 271, "pointer_down": false, "boot": false, "power": 1, "screen": 3, "standby_auto": false, "brightness": 20, "state_hash": "0321c094"}, "ink": 7745, "full_ink": 9396}
- PASS `live_night_brightness_and_dnd_glyph` — {"full": 20, "lite": 15, "glyph_ink": [0, 118]}
- PASS `live_frames_distinct` — "full/lite day/night frames all distinct"
- PASS `stale_45_and_130_distinct` — {"ink45": 9446, "ink130": 7110}
- PASS `unpaired_full_shows_sync_marker` — {"cyan_pixels": 1605, "ink": 5594}
- PASS `auto_dim_live_enters_full` — {"phase": "running", "tick": 1830, "pointer_x": 0, "pointer_y": 0, "pointer_down": false, "boot": false, "power": 2, "screen": 0, "standby_auto": true, "brightness": 30, "state_hash": "64bc0426"}
- PASS `auto_lite_live_enters_lite_with_aod_enabled` — {"tick": 9046, "power": 1, "standby_auto": true, "brightness": 20}
- PASS `auto_sleep_no_aod_black_zero_brightness` — {"tick": 9032, "power": 3, "standby_auto": true, "brightness": 0}
- PASS `ai_key_skips_boot_swallow_and_hold` — {"early": {"tick": 4, "boot": false, "screen": 0}, "final": {"tick": 46, "screen": 5}, "harness_checks": ["ai_boot_hold_no_recording", "ai_boot_release_then_press_enters_agents"]}
- PASS `ai_key_wakes_standby_consumed_no_recording` — {"lite": {"phase": "running", "tick": 82, "pointer_x": 360, "pointer_y": 271, "pointer_down": false, "boot": false, "power": 0, "screen": 3, "standby_auto": false, "brightness": 60, "state_hash": "052b2639"}, "sleep": {"phase": "running", "tick": 90, "pointer_x": 360, "pointer_y": 271, "pointer_down": false, "boot": fa
- PASS `frame_gating_and_sleep_zero_submissions` — {"checks": ["gating_first_standby_draws", "gating_duplicate_skipped", "gating_numeric_deferred", "gating_minute_boundary_draws", "gating_sleep_entry_black", "gating_sleep_zero_frames", "gating_sleep_ignores_data"], "state": {"phase": "running", "tick": 56, "pointer_x": 360, "pointer_y": 271, "pointer_down": false, "boo
- PASS `boot_reduce_motion_static_plate` — {"ink": 21637, "identical_p0_p11": true}
- PASS `boot_five_accents_use_theme_color` — [{"theme": 0, "matched": 259}, {"theme": 1, "matched": 254}, {"theme": 2, "matched": 259}, {"theme": 3, "matched": 254}, {"theme": 4, "matched": 261}]
