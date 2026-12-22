# Token Dial v0.8 QA（Direct Touch + 5H/WK/30D Lens）

- 时间：2026-12-22T19:55:37+08:00 → 2026-12-22T19:57:43+08:00
- 状态：`completed`，ok=`True`
- 设备：`4553502d49524953010030eda0f4609e` app=0.8.0 boot=13934412557926924560
- 截图：30，手势：31，检查：37

## Checks

- **PASS** `version_gate_0_8` — {"app_version": "0.8.0", "boot_id": 13934412557926924560}
- **PASS** `initial_main_demo_claude_normal` — {"file": "_normalize_0.png", "width": 480, "height": 480, "sha256": "72f4a852142d6ac4414d5b99faae8415817e0778cb6e05ccdaed089a2148fec9", "nonblack_ratio": 0.161128, "green_pixels": 357, "green_content": 357, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 65.3, "ring_gaps": 0, "provider_bw": 126, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "safety_within":
- **PASS** `demo_main_week_bar_41` — 5
- **PASS** `demo_main_provider_claude_bw` — 126
- **PASS** `demo_lens_swipe_to_wk` — {"file": "main_demo_lens_wk.png", "width": 480, "height": 480, "sha256": "01bc61c154d59af43ed71aa3721bcdeb2f533feb94f12487bd73aa400bb19a6b", "nonblack_ratio": 0.149588, "green_pixels": 360, "green_content": 360, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 42.7, "ring_gaps": 0, "provider_bw": 127, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "safety_wit
- **PASS** `demo_lens_swipe_to_30d` — {"file": "main_demo_lens_30d.png", "width": 480, "height": 480, "sha256": "00ec62a4548f013b507c010e9e32431cbc44a97bff69f16a1103fb80b9a298d0", "nonblack_ratio": 0.148229, "green_pixels": 363, "green_content": 363, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 72.7, "ring_gaps": 0, "provider_bw": 134, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "safety_wi
- **PASS** `demo_lens_cycle_back_5h` — {"file": "main_demo_lens_5h_after_cycle.png", "width": 480, "height": 480, "sha256": "d0f2ce584057fc3b2460fca01548c2ffb1ac8bd2e80e5ba3f8b808a4bad230ec", "nonblack_ratio": 0.16145, "green_pixels": 360, "green_content": 360, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 65.7, "ring_gaps": 0, "provider_bw": 126, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, 
- **PASS** `detail_open_by_tap_dial` — {"file": "detail_pulse_demo.png", "width": 480, "height": 480, "sha256": "10484bcd51b8cae2ad649c5ba3be6236c74184f3268cc1c798c31410e00ee9b5", "nonblack_ratio": 0.418759, "green_pixels": 7621, "green_content": 7621, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 10.3, "ring_gaps": 7, "provider_bw": null, "provider_bh": null, "week_segments": null, "chevron_px": 30, "s
- **PASS** `detail_direct_tap_log_tab` — {"file": "detail_log_demo.png", "width": 480, "height": 480, "sha256": "2f749668415cc168810b07f2eab9a28a107919fce210c1de399b84a5327f42af", "nonblack_ratio": 0.277075, "green_pixels": 3458, "green_content": 3458, "yellow_pixels": 1596, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 16.0, "ring_gaps": 5, "provider_bw": 139, "provider_bh": 12, "week_segments": null, "chevron_px": 30, "saf
- **PASS** `detail_direct_tap_pulse_tab` — {"file": "detail_pulse_demo_back.png", "width": 480, "height": 480, "sha256": "1b960bc7f7fd5d24b46757f88aca07e381a89ecd37f778d8da3a73478c47b6e1", "nonblack_ratio": 0.418759, "green_pixels": 7621, "green_content": 7621, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 10.3, "ring_gaps": 7, "provider_bw": null, "provider_bh": null, "week_segments": null, "chevron_px": 3
- **PASS** `detail_window_card_tap_returns_main_wk` — {"file": "main_demo_from_detail_wk.png", "width": 480, "height": 480, "sha256": "a56a2645f717b6ba0a87bad2f94e186483865408136cc1f03085b1ceb6fd7231", "nonblack_ratio": 0.149844, "green_pixels": 363, "green_content": 363, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 42.7, "ring_gaps": 0, "provider_bw": 127, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "saf
- **PASS** `detail_reopen_for_back` — {"file": "detail_pulse_for_back.png", "width": 480, "height": 480, "sha256": "5dc998aa3885e3824a924c6a787133fce14222913325699b7c87f1bb716023a3", "nonblack_ratio": 0.418759, "green_pixels": 7622, "green_content": 7622, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 9.3, "ring_gaps": 6, "provider_bw": null, "provider_bh": null, "week_segments": null, "chevron_px": 30,
- **PASS** `back_chevron_detail_to_main` — {"file": "main_demo_after_back_wk.png", "width": 480, "height": 480, "sha256": "41e2021f92bc8d72ed71583c4f2fe62a7cb399cba85719aa3a2c9dfed1972939", "nonblack_ratio": 0.149449, "green_pixels": 360, "green_content": 360, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 42.7, "ring_gaps": 0, "provider_bw": 127, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "safe
- **PASS** `lens_restore_5h` — {"file": "main_demo_restored_5h.png", "width": 480, "height": 480, "sha256": "c83eeb614e2470603c594b17356de724ce9001bcbd40b7887ad7ceb95ff471ac", "nonblack_ratio": 0.160907, "green_pixels": 359, "green_content": 359, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 65.7, "ring_gaps": 0, "provider_bw": 126, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "safety
- **PASS** `hub_enter_swipe_down` — {"file": "hub_demo.png", "width": 480, "height": 480, "sha256": "2d59a196a7a27f1ea43994ad78f192e634507e25ed06efdaa51c69b86a6b0601", "nonblack_ratio": 0.533103, "green_pixels": 1789, "green_content": 1789, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 8.0, "ring_gaps": 4, "provider_bw": 58, "provider_bh": 16, "week_segments": null, "chevron_px": 30, "safety_within":
- **PASS** `hub_direct_tap_system_tile` — {"file": "subpage_system_demo.png", "width": 480, "height": 480, "sha256": "a160a8570219d7636267ca72e2a1eea986e897542d8fccbec24480bed36aaa88", "nonblack_ratio": 0.53053, "green_pixels": 2072, "green_content": 2072, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 4.3, "ring_gaps": 5, "provider_bw": 140, "provider_bh": 2, "week_segments": null, "chevron_px": 30, "safet
- **PASS** `subpage_direct_tap_about_row` — {"file": "about_demo.png", "width": 480, "height": 480, "sha256": "c8d9fd6af3314e06e14a781b63e2a495091f798c336824d844f42f1518d76a62", "nonblack_ratio": 0.597569, "green_pixels": 204, "green_content": 204, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 3.0, "ring_gaps": 4, "provider_bw": 24, "provider_bh": 2, "week_segments": null, "chevron_px": 30, "safety_within": 
- **PASS** `about_back_to_subpage` — {"file": "subpage_system_back.png", "width": 480, "height": 480, "sha256": "9bab1dbbb7abd84ffd6da543d9cd2923ce52f6d385f136e1024970142af9d457", "nonblack_ratio": 0.53053, "green_pixels": 2072, "green_content": 2072, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 3.7, "ring_gaps": 3, "provider_bw": null, "provider_bh": null, "week_segments": null, "chevron_px": 30, "s
- **PASS** `subpage_back_to_hub` — {"file": "hub_back.png", "width": 480, "height": 480, "sha256": "0da6aea58d23275a11e2a53d075718e70c2c7031d9ea7fa5224ff3870518ed03", "nonblack_ratio": 0.533155, "green_pixels": 1886, "green_content": 1886, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 7.7, "ring_gaps": 3, "provider_bw": 24, "provider_bh": 1, "week_segments": null, "chevron_px": 30, "safety_within": 
- **PASS** `hub_back_to_main` — {"file": "main_demo_after_screens.png", "width": 480, "height": 480, "sha256": "904cf1ff046a48123be5afc4013a12e5a750fdd2746a21e961c57d44739bf5f7", "nonblack_ratio": 0.161246, "green_pixels": 359, "green_content": 359, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 65.7, "ring_gaps": 0, "provider_bw": 126, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "safe
- **PASS** `demo_debug_tap_phase_pace` — {"file": "main_demo_phase_pace.png", "width": 480, "height": 480, "sha256": "58b8aa15a19c457c50f6ff88e3094ef81fe6b7e0b55aa634c48c4c1634cc446f", "nonblack_ratio": 0.155234, "green_pixels": 357, "green_content": 357, "yellow_pixels": 2232, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 53.3, "ring_gaps": 0, "provider_bw": 126, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "safe
- **PASS** `demo_phase_cycle_back_normal` — {"file": "main_demo_phase_back_normal.png", "width": 480, "height": 480, "sha256": "37e38fbef5b456caa8e6cdb8ed86d0786bc1daed40b9ecf14e478cd74e837090", "nonblack_ratio": 0.161094, "green_pixels": 358, "green_content": 358, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 65.7, "ring_gaps": 0, "provider_bw": 126, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "
- **PASS** `demo_provider_tap_codex` — {"file": "main_demo_provider_codex.png", "width": 480, "height": 480, "sha256": "49a5c7d77a2b01d29b95d3dd399484743c44c76f6b1107e097720ca9f88d66e1", "nonblack_ratio": 0.15957, "green_pixels": 359, "green_content": 359, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 79.7, "ring_gaps": 0, "provider_bw": 105, "provider_bh": 12, "week_segments": 7, "chevron_px": 0, "safe
- **PASS** `demo_provider_tap_opencode` — {"file": "main_demo_provider_opencode.png", "width": 480, "height": 480, "sha256": "75f14b9ce2a52d82c878155e3392bd4643e80ee90d8ea3ff20fa656e4539e645", "nonblack_ratio": 0.161094, "green_pixels": 362, "green_content": 362, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 63.7, "ring_gaps": 0, "provider_bw": 139, "provider_bh": 12, "week_segments": 7, "chevron_px": 0, "
- **PASS** `demo_provider_restore_claude` — {"file": "main_demo_restored_claude.png", "width": 480, "height": 480, "sha256": "978a44a0d92400b40decc8830b36c1c7b070993356f7518f3fdbf7c110c6f942", "nonblack_ratio": 0.161063, "green_pixels": 358, "green_content": 358, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 65.3, "ring_gaps": 0, "provider_bw": 126, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "sa
- **PASS** `live_snapshot_provenance` — {"snapshot": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.8\\final\\service_out\\snapshot_opencode.json", "errors": []}
- **PASS** `live_lens0_open_code_hero` — {"frame": {"file": "live_opencode_lens0_t0.png", "width": 480, "height": 480, "sha256": "9280557318b051883a45ec6a9fed84195f907ed7f08c595b310b67045cbb5ade", "nonblack_ratio": 0.154392, "green_pixels": 456, "green_content": 368, "yellow_pixels": 0, "topbar_mode": "live", "topbar_green": 88, "topbar_cyan": 0, "ring_sweep_pct": 73.7, "ring_gaps": 0, "provider_bw": 139, "provider_bh": 12, "week_segments": 4, "chevron_px":
- **PASS** `live_lens_wk_ring` — {"frame": {"file": "live_opencode_lens_wk.png", "width": 480, "height": 480, "sha256": "f320dd6352c988f339b40b6da58cd53e5d6dfdb9ade08e6272c6d7eb06c348f6", "nonblack_ratio": 0.153815, "green_pixels": 455, "green_content": 367, "yellow_pixels": 0, "topbar_mode": "live", "topbar_green": 88, "topbar_cyan": 0, "ring_sweep_pct": 36.7, "ring_gaps": 0, "provider_bw": 140, "provider_bh": 12, "week_segments": 4, "chevron_px": 
- **PASS** `live_lens_30d_ring` — {"frame": {"file": "live_opencode_lens_30d.png", "width": 480, "height": 480, "sha256": "968e59ae1f8810ab3b5b18c77ea4fe6f3eb9f42936506124cd5d615b6fd34c9a", "nonblack_ratio": 0.152279, "green_pixels": 447, "green_content": 359, "yellow_pixels": 0, "topbar_mode": "live", "topbar_green": 88, "topbar_cyan": 0, "ring_sweep_pct": 58.3, "ring_gaps": 0, "provider_bw": 137, "provider_bh": 12, "week_segments": 4, "chevron_px":
- **PASS** `live_lens_cycle_back_5h` — {"frame": {"file": "live_opencode_lens0_back.png", "width": 480, "height": 480, "sha256": "24e5544cb442d72875381defe56869c9984f65769ce0768a2c88f53779cc44e0", "nonblack_ratio": 0.154319, "green_pixels": 456, "green_content": 368, "yellow_pixels": 0, "topbar_mode": "live", "topbar_green": 88, "topbar_cyan": 0, "ring_sweep_pct": 73.7, "ring_gaps": 0, "provider_bw": 139, "provider_bh": 12, "week_segments": 4, "chevron_px
- **PASS** `live_detail_pulse_tap` — {"file": "live_detail_pulse.png", "width": 480, "height": 480, "sha256": "24345eaef5efda9c8ed67b8f1825beda3660c0f6f158cd25121efc0e3dbc2987", "nonblack_ratio": 0.413615, "green_pixels": 7627, "green_content": 7539, "yellow_pixels": 0, "topbar_mode": "live", "topbar_green": 88, "topbar_cyan": 0, "ring_sweep_pct": 12.0, "ring_gaps": 8, "provider_bw": null, "provider_bh": null, "week_segments": null, "chevron_px": 30, "s
- **PASS** `live_detail_card_tap_main_5h` — {"frame": {"file": "live_main_after_card.png", "width": 480, "height": 480, "sha256": "0d12d20540cf418e955d80d962ebfdbe455285277d6becab367b347fbc37b0e0", "nonblack_ratio": 0.154071, "green_pixels": 453, "green_content": 365, "yellow_pixels": 0, "topbar_mode": "live", "topbar_green": 88, "topbar_cyan": 0, "ring_sweep_pct": 73.3, "ring_gaps": 0, "provider_bw": 139, "provider_bh": 12, "week_segments": 4, "chevron_px": 0
- **PASS** `live_continuous_gt_16s` — {"gap": 17.55, "ok_events": 3, "service_alive": true, "t0_observed": "2026-12-22T11:56:57Z", "t1_observed": "2026-12-22T11:57:12Z", "t0_seq": 1, "t1_seq": 3}
- **PASS** `live_t1_open_code_hero` — {"frame": {"file": "live_opencode_lens0_t1.png", "width": 480, "height": 480, "sha256": "48b17f803425fe605d1781b8e2cc5e7f5a176287f94c94500959cb8502f7a843", "nonblack_ratio": 0.154032, "green_pixels": 456, "green_content": 368, "yellow_pixels": 0, "topbar_mode": "live", "topbar_green": 88, "topbar_cyan": 0, "ring_sweep_pct": 73.7, "ring_gaps": 0, "provider_bw": 139, "provider_bh": 12, "week_segments": 4, "chevron_px":
- **PASS** `stop_fallback_demo` — {"file": "after_stop_demo.png", "width": 480, "height": 480, "sha256": "e43330477f6576b76a1f01969eb249063d1c143a6238923d363eef63d8693978", "nonblack_ratio": 0.16151, "green_pixels": 361, "green_content": 361, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 65.7, "ring_gaps": 0, "provider_bw": 126, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "safety_within
- **PASS** `final_main_demo_claude_64` — {"file": "final_main_demo.png", "width": 480, "height": 480, "sha256": "99fb025d01a24a0c8c0446a009399b83b46c85f57db868f8aa080449ae1447c5", "nonblack_ratio": 0.161302, "green_pixels": 359, "green_content": 359, "yellow_pixels": 0, "topbar_mode": "demo", "topbar_green": 0, "topbar_cyan": 88, "ring_sweep_pct": 65.7, "ring_gaps": 0, "provider_bw": 126, "provider_bh": 10, "week_segments": 5, "chevron_px": 0, "safety_withi
- **PASS** `no_reboot_and_no_crash` — {"boot_before": 13934412557926924560, "boot_after": 13934412557926924560, "crash_count": null}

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
      "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.8\\final\\service_out",
      "--state-file",
      "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.8\\final\\service_state.json"
    ],
    "pid": 46568,
    "log_path": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.8\\final\\logs\\push_service.log"
  },
  "first_tick_seconds": 3.61,
  "snapshot_t0": {
    "windows": {
      "hero_left": 72.0,
      "week_left": 35.0,
      "extra_left": 57.0,
      "master_id": "five_hour"
    },
    "state": "normal",
    "provider": "opencode",
    "source": "official",
    "raw_source": "opencode_go.usage",
    "observed_at": "2026-12-22T11:56:57Z",
    "path": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.8\\final\\snapshots\\snapshot_opencode_t0.json"
  },
  "events_at_t1": [
    {
      "tick": 1,
      "ts": "2026-12-22T11:56:57Z",
      "ok": true,
      "sent": true,
      "source": "opencode",
      "sequence": 1797940617,
      "provider": "opencode",
      "state": "normal",
      "hero_left_pct": 72,
      "week_left_pct": 35,
      "sample": false,
      "origin": "opencode_live_module",
      "status": 0,
      "error": null,
      "observed_unix": 1797940617,
      "final": false,
      "state_saved": true
    },
    {
      "tick": 2,
      "ts": "2026-12-22T11:57:04Z",
      "ok": true,
      "sent": true,
      "source": "opencode",
      "sequence": 1797940624,
      "provider": "opencode",
      "state": "normal",
      "hero_left_pct": 72,
      "week_left_pct": 35,
      "sample": false,
      "origin": "opencode_live_module",
      "status": 0,
      "error": null,
      "observed_unix": 1797940624,
      "final": false,
      "state_saved": true
    },
    {
      "tick": 3,
      "ts": "2026-12-22T11:57:12Z",
      "ok": true,
      "sent": true,
      "source": "opencode",
      "sequence": 1797940632,
      "provider": "opencode",
      "state": "normal",
      "hero_left_pct": 72,
      "week_left_pct": 35,
      "sample": false,
      "origin": "opencode_live_module",
      "status": 0,
      "error": null,
      "observed_unix": 1797940632,
      "final": false,
      "state_saved": true
    }
  ],
  "rounds_ok": 3,
  "gap_seconds": 17.55,
  "snapshot_t1": {
    "windows": {
      "hero_left": 72.0,
      "week_left": 35.0,
      "extra_left": 57.0,
      "master_id": "five_hour"
    },
    "observed_at": "2026-12-22T11:57:12Z",
    "sequence": 3,
    "path": "D:\\Mosaico\\token_dial\\evidence\\firmware\\v0.8\\final\\snapshots\\snapshot_opencode_t1.json"
  },
  "service_stop": {
    "pid": 46568,
    "killed": true,
    "method": "taskkill /PID <our-pid> /T /F",
    "exit_code": 1,
    "taskkill_exit": 0,
    "taskkill_output": "�ɹ�: ����ֹ PID 45940 (���� PID 38332 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 38332 (���� PID 42348 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 42348 (���� PID 46568 �ӽ���)�Ľ��̡�\n�ɹ�: ����ֹ PID 46568 (���� PID 44376 �ӽ���)�Ľ��̡�"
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

| file | topbar | ring% | provider bw | week seg | chevron | tab | safety | sha256 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `main_demo_lens_wk.png` | demo | 42.7 | 127 | 5 | 0 | -1 | ok | `01bc61c154d5` |
| `main_demo_lens_30d.png` | demo | 72.7 | 134 | 5 | 0 | -1 | ok | `00ec62a4548f` |
| `main_demo_lens_5h_after_cycle.png` | demo | 65.7 | 126 | 5 | 0 | -1 | ok | `d0f2ce584057` |
| `detail_pulse_demo.png` | demo | 10.3 | None | None | 30 | 0 | ok | `10484bcd51b8` |
| `detail_log_demo.png` | demo | 16.0 | 139 | None | 30 | 2 | ok | `2f749668415c` |
| `detail_pulse_demo_back.png` | demo | 10.3 | None | None | 30 | 0 | ok | `1b960bc7f7fd` |
| `main_demo_from_detail_wk.png` | demo | 42.7 | 127 | 5 | 0 | -1 | ok | `a56a2645f717` |
| `detail_pulse_for_back.png` | demo | 9.3 | None | None | 30 | 0 | ok | `5dc998aa3885` |
| `main_demo_after_back_wk.png` | demo | 42.7 | 127 | 5 | 0 | -1 | ok | `41e2021f92bc` |
| `main_demo_restored_5h.png` | demo | 65.7 | 126 | 5 | 0 | -1 | ok | `c83eeb614e24` |
| `hub_demo.png` | demo | 8.0 | 58 | None | 30 | -1 | ok | `2d59a196a7a2` |
| `subpage_system_demo.png` | demo | 4.3 | 140 | None | 30 | -1 | ok | `a160a8570219` |
| `about_demo.png` | demo | 3.0 | 24 | None | 30 | -1 | ok | `c8d9fd6af331` |
| `subpage_system_back.png` | demo | 3.7 | None | None | 30 | -1 | ok | `9bab1dbbb7ab` |
| `hub_back.png` | demo | 7.7 | 24 | None | 30 | -1 | ok | `0da6aea58d23` |
| `main_demo_after_screens.png` | demo | 65.7 | 126 | 5 | 0 | -1 | ok | `904cf1ff046a` |
| `main_demo_phase_pace.png` | demo | 53.3 | 126 | 5 | 0 | -1 | ok | `58b8aa15a19c` |
| `main_demo_phase_back_normal.png` | demo | 65.7 | 126 | 5 | 0 | -1 | ok | `37e38fbef5b4` |
| `main_demo_provider_codex.png` | demo | 79.7 | 105 | 7 | 0 | -1 | ok | `49a5c7d77a2b` |
| `main_demo_provider_opencode.png` | demo | 63.7 | 139 | 7 | 0 | -1 | ok | `75f14b9ce2a5` |
| `main_demo_restored_claude.png` | demo | 65.3 | 126 | 5 | 0 | -1 | ok | `978a44a0d924` |
| `live_opencode_lens0_t0.png` | live | 73.7 | 139 | 4 | 0 | -1 | ok | `9280557318b0` |
| `live_opencode_lens_wk.png` | live | 36.7 | 140 | 4 | 0 | -1 | ok | `f320dd6352c9` |
| `live_opencode_lens_30d.png` | live | 58.3 | 137 | 4 | 0 | -1 | ok | `968e59ae1f88` |
| `live_opencode_lens0_back.png` | live | 73.7 | 139 | 4 | 0 | -1 | ok | `24e5544cb442` |
| `live_detail_pulse.png` | live | 12.0 | None | None | 30 | 0 | ok | `24345eaef5ef` |
| `live_main_after_card.png` | live | 73.3 | 139 | 4 | 0 | -1 | ok | `0d12d20540cf` |
| `live_opencode_lens0_t1.png` | live | 73.7 | 139 | 4 | 0 | -1 | ok | `48b17f803425` |
| `after_stop_demo.png` | demo | 65.7 | 126 | 5 | 0 | -1 | ok | `e43330477f65` |
| `final_main_demo.png` | demo | 65.7 | 126 | 5 | 0 | -1 | ok | `99fb025d01a2` |
