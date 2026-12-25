# Token Dial v2.3 Reboot-Persistence QA — WebUI 2.3 / app 2.3.0

- Time: 2026-12-25T14:19:44+0800 → 2026-12-25T14:20:42+0800
- Result: **PASS** (8/8)
- WebUI: 2.3 · device app 2.3.0
- Boot: 233524221112801572 → 3470670065237014461
- Failed: []

## Checks

- [x] `webui_health_2_3`
- [x] `device_app_2_3_online`
- [x] `start_state_main_lens0`
- [x] `live_before_reboot`
- [x] `official_restart_command_ok`
- [x] `device_rebooted_new_boot_id`
- [x] `reboot_shows_stale_not_demo_from_nvs`
- [x] `live_recovers_after_reboot_stale`
