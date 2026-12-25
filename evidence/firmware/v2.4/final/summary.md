# Token Dial v2.4 Reboot-Persistence QA — WebUI 2.4 / app 2.4.0

- Time: 2026-12-25T16:55:26+0800 → 2026-12-25T16:56:22+0800
- Result: **PASS** (8/8)
- WebUI: 2.4 · device app 2.4.0
- Boot: 16368296913134934044 → 7828518493355811634
- Failed: []

## Checks

- [x] `webui_health_2_4`
- [x] `device_app_2_4_online`
- [x] `start_state_main_lens0`
- [x] `live_before_reboot`
- [x] `official_restart_command_ok`
- [x] `device_rebooted_new_boot_id`
- [x] `reboot_shows_stale_not_demo_from_nvs`
- [x] `live_recovers_after_reboot_stale`
