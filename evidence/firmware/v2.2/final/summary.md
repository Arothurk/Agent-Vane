# Token Dial v2.2 Reboot-Persistence QA — WebUI 2.2 / app 2.2.0

- Time: 2026-12-25T00:01:09+0800 → 2026-12-25T00:02:03+0800
- Result: **PASS** (8/8)
- WebUI: 2.2 · device app 2.2.0
- Boot: 4866340030771286367 → 9657428496868599492
- Failed: []

## Checks

- [x] `webui_health_2_2`
- [x] `device_app_2_2_online`
- [x] `start_state_main_lens0`
- [x] `live_before_reboot`
- [x] `official_restart_command_ok`
- [x] `device_rebooted_new_boot_id`
- [x] `reboot_shows_stale_not_demo_from_nvs`
- [x] `live_recovers_after_reboot_stale`
