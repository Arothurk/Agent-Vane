# Changelog

All notable changes to Token Dial / Agent Vane are documented here.

## v2.7.0 — 2027-01-01

Title: 交互、性能与设计修正

### Fixed
- **MAIN arc animation state leak**: `s_anim.animating` could stay true forever
  when switching away from MAIN during the 8-tick sweep, forcing 30 Hz full
  vector redraws and disabling the page cache on every other screen. The
  animation now uses a time-bounded predicate and finishes on the exact target
  frame; Host stuck-animation scenario drops from 60/60 to 20/60 submitted idle
  frames (matching the normal 10 Hz cache cadence).
- **MAIN / DETAIL breathing degraded to a ~1 Hz square wave**: static page
  cache snapshots froze the LIVE dot and arc end-cap glow in time. The cache now
  stores a static base without those dynamic layers; a lightweight overlay
  redraws the LIVE dot and end-cap (breathing + sweep flare) every frame.
  MAIN/DETAIL sample 12 distinct values and 50/51 visible changes over 150 ticks
  (v2.6: 4 values / 7 changes).
- **Touch gesture conflicts and dead zones**: preview (10 px) vs tap slop (24 px)
  vs long press (18 ticks) no longer fight. Preview is sticky (never becomes a
  tap), taps use the press anchor, long press is suppressed during drag preview,
  the 15-tick tap duration ceiling is removed (no 500–600 ms dead zone), diagonal
  swipes use axis dominance, and `−`/`+` adjust rows gain a 6 px neutral gutter.
- **Swipe settle jump**: replaced fixed 5-tick cubic ease-out (210 px first-frame
  jump for −48→−480) with distance-adaptive 4–7 tick velocity-aware cubic
  Hermite for commits and 4-tick smoothstep for bounces; first-frame motion is
  now ~24–53 px and still stable within the release+7-frame replay contract.
- **Transition/boot fade tail bounce**: unified 4-tick/alpha-100 transition and
  boot veils with a sub-12 alpha cutoff (no RGB565 1-LSB tail jump); first dark
  frame is lighter (39% vs 59% old).
- **Wake inconsistency**: SLEEP (auto, face-down or manual preview) now wakes on
  the touch press itself and swallows the gesture; AOD/DIM manual preview keeps
  its row semantics. Added a 2-tick/alpha-72 wake micro-fade (hard cut under
  `reduce_motion`).
- **Wrong/dead status texts**: SYSTEM About row now reads `TOKEN DIAL v2.7.0`
  matching ABOUT; PAIR subpage footer now says `配对: mosaico.ai · ←: 返回`
  instead of a misleading adjust hint; AGENTS footer is localized in Chinese and
  its STOP action uses the semantic danger color (`AV_COL_OVER`) instead of the
  positive selection accent.
- **Web console stale version strings**: replaced visible `v0.9` branding in the
  local console HTML/JS with `v2.7`.

### Changed
- **Design polish**:
  - MAIN lens indicator enlarged to a 9×5 px active capsule + 4 px quiet beads
    (pitch 10), still inside the qa_v09 lens-dots probe.
  - Status chip for NORMAL/PACE/STALE/UNPAIRED uses filled material instead of a
    button-like bright outline.
  - AI capsule enlarged from 36×22 to 48×24 at (34,432), 13 px label, still
    inside the existing touch target.
  - DETAIL PULSE/LOG bottom spacing: back pill moved down to y=432..460; LOG
    privacy panel reduced to 30 px height, leaving clear separation from the pill.
  - NIGHT DIAL DND glyph enlarged to 16×16 in BONE, still inside the
    `dnd_ink` probe box.
  - Plain-language and factual device copy: the LOG privacy panel now reads
    `不保存对话内容 · 只存设置和最近读数` (English `NO CHAT CONTENT · SETTINGS + LAST READING`);
    the LOG chart is explicitly marked `演示数据 · 非实时` / `SAMPLE DATA · NOT LIVE`
    with a `演示数据` / `DEMO` summary because the seven-day chart is still built-in
    sample data, not stored history; PULSE labels read `消耗速度` and `预计耗尽`;
    the critical subtext now reads `留点余量，等重置。`; the CJK subset was rebuilt
    (315 glyphs, 0 missing).
- **Long-press haptics** differentiated from tap: 72% / 70 ms vs 60% / 40 ms.
- **Performance instrumentation**: boot and standby now use separate frame
  accumulators and logs (`av_boot: perf frames=... avg_us=... max_us=...`,
  `av_standby: frame mode=... us=...`) and no longer pollute the 5 s ACTIVE
  `av_perf normal` windows.
- **Web console version** `CONSOLE_VERSION` 2.6 → 2.7; `/design` page updated to
  `FW v2.7 IMPLEMENTED` and `docs/polish-v2.7.md`.

### Verified (v2.7.0, device + host)
- Real device: app `2.7.0`, `crash_count=0`, WebUI 2.7; boot/standby 24/24,
  `qa_v20` 20/20, `qa_v21` 8/8, hardware feedback 21/21, DND/sound 10/10,
  brightness stress 120/120 (prefs restored).
- Device boot timing: 30 frames avg 25.7 ms, max 29.1 ms (33.3 ms budget).
- Host/static: `verify_v27` 17/17, `verify_firmware` 9/9 (495 model checks),
  `verify_boot_standby` 20/20, `verify_standby_frames` 15/15, contracts 22/22,
  UI assets 0 errors / 5 existing warnings, Bridge 322 tests OK.
- Artifacts (final copy-refined v2.7.0 build): `.irisfw` 1,559,034 B SHA-256
  `6FE3C9FEE4EA5E46320345FC0F3E4E3A3A06F888A8867E2B2628971D6EC241F2`;
  app bin 2,649,072 B SHA-256
  `8D27973846946A2607308A04FE5B5A64AD23B44B1C07277790161F0F7F1AE093`.
- Copy-refined rebuild re-verified on device: app `2.7.0`, WebUI 2.7,
  `crash_count=0`, preferences restored, updated PULSE/LOG screenshots checked;
  host/static checks re-run (`verify_v27` 17/17, `verify_firmware` 9/9 with
  495 checks, contracts 22/22, UI assets 0 errors / 5 existing warnings).

### Known limits (unchanged)
- NIGHT DIAL is software standby; panel-level CO5300 AOD (`0x39`), partial
  refresh, `0x28+0x10` display-off and MCU sleep are not integrated/verified.
- Physical AI-key presses, real ASR end-to-end, BQ27220 battery, pairing flow and
  real-account Claude Code/Codex end-to-end live data are not verified.
- Reset-countdown per-second full vector refresh, HUB/SUBPAGE/ABOUT/AGENTS page
  caching, arc-sweep partial ring redraw, prewarm peak reduction, and
  asynchronous 0x51 brightness write remain v2.8 candidates.

## v2.6.0 — 2026-12-26

Title: ZERO SWEEP 启动动画 + NIGHT DIAL 待机画面

- ZERO SWEEP 30-tick (1000 ms) post-first-present boot wake sequence; no data,
  status, time or fake progress; any touch/AI key skips within one tick and is
  swallowed; `reduce_motion` = 12-tick static plate; no audio/haptic/brightness/
  NVS writes during boot.
- NIGHT DIAL software standby family FULL / LITE / SLEEP: pure black 300° ring
  with 64 px local clock and remaining percentage, WK/30D/RESET in FULL; idle
  60 s → FULL, +240 s → LITE if `aod_enabled` else SLEEP; face-down 0.8 s →
  SLEEP; verified `0x51` brightness 30/20/15/0; frame gated ≤1 frame/min and
  1 black frame then 0 in SLEEP; touch/AI wake is consumed and silent; honest
  STALE beads/`~`/age and no auto-standby for DEMO/UNPAIRED/>30 min stale.
- Verified on device: boot/standby 24/24, `qa_v20` 20/20, `qa_v21` 8/8, hardware
  feedback 21/21, DND/sound 10/10, brightness stress 120/120; host:
  `verify_firmware` 9/9 (460 model checks), boot 20/20, standby frames 15/15,
  contracts 22/22, Bridge 316 tests OK.

## v2.5.0 — 2026-12-23

- Unified 2 s smoothstep breathing across MAIN/DETAIL/HUB/voice; 8-tick arc
  sweep with end-cap flare; settings panel Chinese localization; `.irisfw`
  2.5.x verified on device.

## v2.4.0 — 2026-12-20

- Fix stuck-capsule/animation deadlock; adaptive haptic strength (LIGHT scale),
  DND quiet-hours gating for sound/haptics, ES8311 synthesized tones (RELAY/SOFT,
  default OFF), real 0x51 brightness + flush-250 ms deadlock protection.

## Earlier versions (v1.0–v2.3)

- v1.0: ESP-Iris RPC 0x2001/1 64-byte AVL1 snapshot; LIVE/STALE/DEMO honesty;
  MAIN/DETAIL/HUB/SUBPAGE/AGENTS/ABOUT screens; NVS preferences; ES8311 tone,
  haptic feedback.
- v2.0: live snapshot retention, Web console (`av_bridge.webui`), swipe page
  carousel with direct finger-following and local cache.
- v2.1: remote configuration RPC (AVC1 0x2001/2–4), host supervisor, Agents
  panel, NVS reboot-retention QA.
- v2.2: PSRAM page cache for swipe pairs; v2.3: whole-second cache timing,
  device `av_perf` instrumentation and perf logs.
