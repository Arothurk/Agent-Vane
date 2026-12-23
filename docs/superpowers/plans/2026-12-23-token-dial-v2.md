# Token Dial v2.0 Implementation Plan

> Design: `docs/superpowers/specs/2026-12-23-token-dial-v2-live-console-design.md`

1. **Host supervisor + autostart**
   - Add `bridge/av_bridge/host_supervisor.py` (supervises WebUI 8791 + push_service; pid/state/log; restart on exit).
   - Add `bridge/scripts/register_startup.ps1` to register a current-user Startup shortcut to supervisor (`pythonw.json` / `pythonw.exe`).
   - Unit tests for supervisor command construction/pid logic; run supervisor and verify `/api/health`, `/api/device`, `/api/service`, push log ticks.
2. **Bridge voice pending clip**
   - `AgentWorker._tick_poll` first-poll baseline: baseline action seq only; if pending clip (`voice_len>0 && voice_flags & 2`) keep `_last_voice_seq = voice_seq - 1` and continue processing; otherwise baseline voice seq.
   - Add test for pending clip at startup (no new voice_seq growth).
   - Clear current stale silent clip on device via RPC state 1/0 before restarting service (record in evidence).
   - Publish agent worker events to push_service log for observability? Optional logger; add minimal event logger if safe.
3. **Firmware live stale retention + content**
   - `av_live`: add `av_live_get_last_view(out, tick)` returning last valid packet with `AV_PHASE_STALE`, age min/sec; keep old API semantics.
   - `av_ui_state`: add `stale`, `agent_count`, `agent_running` transient fields; update init.
   - `app_game_runtime`: `resolve_view` prefers fresh live, then last live stale, else demo; set ui flags; update agent counts; update swipes direction (`left=next`, `right=prev`) for MAIN/DETAIL; tighten axis lock.
   - Top bars: MAIN/DETAIL/AGENT/HUB/SUBPAGE/ABOUT show `STALE` amber; top-left provider (`TOKEN DIAL // OPENCODE` main); DETAIL source row `STALE · xs`; AI pill shows count + running dot.
   - Main ETA missing shows `USED n%` (EN/ZH).
4. **Firmware drag preview + performance**
   - Main/Detail layer draw APIs without clear; drag preview via `BeginMode2D`/scissor with neighbor lens/tab; natural carousel direction; read-only anim for neighbor.
   - Idle redraw budget: 30 Hz while gesture/transition/arc/voice active, else 10 Hz; ensure input/state still 30 Hz.
   - Optional AGP1 reserved[0..1] render time (if simple).
5. **Firmware voice**
   - ES8311 input gain +30 dB after open; overlay shows elapsed recording time and state, improved right label; auto-dismiss SENT (8 s) / ERROR (5 s).
   - Add duration helper; update voice tests in `av_voice` / host C.
6. **Validation**
   - Host: build env, `verify_firmware.py`, model tests, UI assets/contracts as applicable; bridge unittest; new tests.
   - Build + official install via `mosaico.py iris system-update`; device QA (updated `qa_v10`/new v2 checks) with screenshots:
     - LIVE provider/topbar, AI pill count;
     - stop service >17 s => last values retained + STALE (not DEMO);
     - swipe left/right new direction; drag preview via host sim (and device mid-drag if injectable);
     - voice capture gain stats (peak/rms up), pending clip processed, overlay auto-hide;
     - existing PULSE/AGENTS/OpenCode/STOP flow.
   - Sync source + docs/evidence/design; commit/push public repo; leave supervisor/WebUI running.
