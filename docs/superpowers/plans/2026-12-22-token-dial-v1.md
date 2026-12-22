# Token Dial v1.0 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship Token Dial v1.0 with prototype-faithful PULSE visuals, corrected swipe direction, a live OpenCode Agent Deck on device, and AI-key + microphone voice-to-OpenCode control.

**Architecture:** Keep the v0.9 game runtime and live AVL1 push; add local-time/burn fields (backward-compatible flags extension), a new AGENTS screen fed by host-rendered OpenCode session snapshots over ESP-Iris RPC `0x2001/5`, device state polling `0x2001/6`, voice clip retrieval `0x2001/7`, voice status push `0x2001/8`, and command/debug trigger `0x2001/9`. Host Bridge adds an OpenCode session client, a Gateway raw-RPC fast transport, and a background `AgentWorker` in `push_service`. Firmware hardware adds GPIO7 AI button scanning and ES8311/I2S microphone capture. WebUI adds an Agents panel. A new QA script and evidence set validate the whole chain.

**Tech Stack:** C11 (host + ESP-IDF device), ESP-Iris RPC/Gateway HTTP v2, Python 3.12 stdlib (+ optional Pillow for title strips), Raylib Lite host analysis, existing Token Dial asset/font/QA tooling.

**Spec:** `V1.0_PLAN.md` (firmware project) and `docs/polish-v1.0.md` (final documentation).

## Global Constraints

- Never touch `homing/`, `desk_clock/`, `esp-mosaico-claw/`, `managed_components/`, or outer repo unrelated changes.
- Firmware Lua <64KB not relevant; single Lua script not used. Use `system.millis()` in Lua (not relevant), integer display coords in any vector draws.
- AVL1 stays 64 bytes/version 1; legacy packets without bit1 must remain valid.
- RPC payload/response ≤4000 bytes; invalid packets reject atomically with `0x01`.
- No credentials in logs, packets, evidence, or tests; OpenCode Basic auth stays host-side.
- Device UI safe area `[24,456]×[20,460]`; LIVE/DEMO semantic topbar dots fixed; UI accents follow `ui->accent_theme`.
- Keep all existing 220 bridge tests + firmware host tests + `verify_ui_assets`/`verify_v06_contracts` passing (update expected counts/geometry only where contract changes).
- Version bump to 1.0.0 happens once in main integration; subagents do not change version strings except ABOUT/contract-required labels noted in tasks.
- Subagents must not commit/push, flash/restart device, use shared build, or call real OpenCode mutations; main agent integrates and verifies on host + device.

## Review Focus

- AI-button edge cases (bounce, short press vs hold, max-duration auto-stop, release after clip ready) must not leave recording latched or emit spurious taps.
- Microphone init failure or absent OpenCode/Gateway must degrade gracefully (UI still navigates, push_service live loop keeps running, no crash loop).
- RPC payloads with wrong lengths/reserved bits/oversized titles must be rejected without partial state changes; legacy AVL1 packets must decode as before.
- Host-rendered title bitmaps and agent metadata must always fit 4000 bytes and device memory limits; title text injection/credentials must not leak into packets/UI.
- Prototype PULSE screen must remain readable in EN/ZH and fit safe area at 480×480, preserving touch tab/card/back behavior and status color semantics.

---

### Task 1: Firmware core/view meta + swipe fix + runtime integration (V10-CORE)

**Files:** `components/app_game/**`, `av_live.c/.h`, `av_ui_state.c/.h`, `app_game_runtime.c`, `av_detail_screen.h`, `CMakeLists.txt`, `game.sim.json`, `app_game/README.md`.

**Interfaces:**
- Consumes: spec §A/§B; `av_agent.h`/`av_voice.h`/`av_agent_screen.h` contract signatures.
- Produces: updated `av_game_view_t`, AVL1 meta flags validation, burn/ETA derivation, `AV_UI_AGENTS` screen + `agent_selected`, swipe direction fix, runtime hooks to agent/voice/back pill, CMake new sources.

- [ ] Extend `av_game_view_t` + `app_game.c` DEMO samples + tests.
- [ ] Extend `av_live.c` flags/reserved0 local-second parse, burn/ETA/history state, tests.
- [ ] Fix `handle_horizontal_swipe` MAIN direction (`cycle_main_lens(state, dir)`), add directional test.
- [ ] Add AGENTS screen state/navigation taps/back pill/AI pill; call agent/voice/back/hook functions; add sources to CMake/game.sim.
- [ ] Host compile/tests + `verify_v06_contracts.py --strict --skip-ui-assets --no-write`; report interfaces/risks.

### Task 2: Prototype PULSE screen (V10-DETAIL)

**Files:** `av_detail_screen.c` (only).

**Interfaces:**
- Consumes: new `av_game_view_t` fields from Task 1; `av_detail_hit_back_pill` declared by CORE (DETAIL implements it, plus updated `av_detail_hit_window` geometry; `av_detail_hit_tab` unchanged).
- Produces: prototype PULSE layout (5H/WK cards, BURN/ETA card, source/OBS row, 30D chip, back pill), `av_detail_hit_window` mapping, `av_detail_hit_back_pill`, updated LEDGER/LOG compatibility with new view fields.

- [ ] Implement PULSE layout per spec §C-geometry (see `V1.0_PLAN.md` §B/§C; exact coordinates recorded in header comment).
- [ ] Ensure EN/ZH labels use whitelist chars only (add no font file edits; request additions via main agent if truly required).
- [ ] Host render PNGs for DEMO/LIVE/burn unknown/30D off/EN/ZH; assert safe area, hit tests, no overlap, back pill.
- [ ] `verify_ui_assets.py --out temp` 0 ERROR; report PNG paths.

### Task 3: AGENTS screen + agent protocol (V10-AGENTUI)

**Files:** new `av_agent.c/.h`, `av_agent_screen.c/.h`; host tests temp.

**Interfaces:**
- Consumes: `av_ui_state_t` (`agent_selected`, `AV_UI_AGENTS`), `av_voice.h` getters (`av_voice_recording/clip_ready/clip_len/voice_seq`).
- Produces: RPC handlers 5/6, snapshot double buffer, selection/action queue, `av_agent_hit_row/hit_stop`, `av_agent_next`, `av_agent_request_action`, `av_agent_screen_draw_ui`, `av_agent_poll`, host-test handlers.

- [ ] Implement AGS1 validation/double-buffer/sequence/selection clamp.
- [ ] Implement AGP1 poll 32B with voice getters/action seq.
- [ ] Implement draw/hit tests per spec; host render 4-row/empty/selected accent.
- [ ] Host tests + `verify_ui_assets --out temp`; report.

### Task 4: Voice capture + AI button + voice RPC/overlay (V10-VOICE)

**Files:** new `av_voice.c/.h`; host tests temp.

**Interfaces:**
- Consumes: board manager I2C peripheral + I2S/ES8311; spec §D protocol; `av_ui_state_t`.
- Produces: `av_voice_init/shutdown/tick`, event enum, clip getters, RPC handlers 7/8/9, overlay draw, host test hooks (fake button/PCM injection).

- [ ] Implement non-blocking button state machine (debounce, 350ms hold threshold, 5s cap, TAP/RECORD events).
- [ ] Implement device ES8311/I2S capture 16kHz mono S16LE into PSRAM buffer (max 5s); host no-op/fake.
- [ ] Implement RPC AUD1/AVS1/VOICE_CMD handlers and overlay UI.
- [ ] Host unit/render tests; RISC-V syntax compile; report.

### Task 5: Host Bridge OpenCode sessions, title renderer, AgentWorker, Gateway raw RPC, push_device meta (V10-HOST)

**Files:** `bridge/av_bridge/opencode_agents.py`, `agent_worker.py`, `gateway_raw_rpc.py` (or combined clean modules), `push_device.py`, `push_service.py`, `bridge/tests/test_opencode_agents.py`, update affected tests.

**Interfaces:**
- Consumes: OpenCode local service `/api/session`, `/active`, `/interrupt`, `/prompt` (or CLI), `/experimental/generate/transcription`; SAPI zh-CN fallback; Gateway `/v2/devices/{id}/rpc/raw`; spec §E.
- Produces: AGS1 packet builder, AGP1/AVS1/AUD1 codecs, `AgentWorker` with injected transports, `GatewayRawRpc`, AVL1 local-second pack/unpack.

- [ ] Update `push_device.pack_snapshot` local second flags + tests; unpack field.
- [ ] Implement OpenCode client + title renderer + transcription fallback with tests/mocks (no real credentials/logging).
- [ ] Implement protocol codecs + `AgentWorker` tick logic + GatewayRawRpc HTTP mock tests.
- [ ] Integrate worker into `push_service.py` (safe default/flag, clean shutdown); full bridge unittest passes.
- [ ] Report.

### Task 6: WebUI Agents panel + API (V10-WEBUI)

**Files:** `bridge/av_bridge/webui.py`, `bridge/webui/index.html|style.css|app.js`, `bridge/tests/test_webui.py`, `docs/local-console.md`.

**Interfaces:**
- Consumes: `OpenCodeSessions` from Task 5 (lazy import/injection).
- Produces: `GET/POST /api/agents`, Agents UI panel with interrupt/prompt, tests.

- [ ] Add API routes with validation/redaction/mocks.
- [ ] Add offline Agents panel UI (textContent, no CDN) and activity log.
- [ ] Update tests/docs; full bridge tests pass.

### Task 7: QA script + docs (V10-QA / main)

**Files:** `tools/qa_v10.py`, `evidence/firmware/v1.0/README.md`, later `docs/polish-v1.0.md`, `docs/agent-deck.md`, design/evidence/release files.

- [ ] `qa_v10.py --self-test` >= 40 checks; device flow per `V1.0_PLAN.md` §G.
- [ ] Main integration: build host sim + Iris, install 1.0.0, run QA/device, real OpenCode session display and voice chain test, WebUI browser screenshot, commit/push, restore resident service/LIVE.
