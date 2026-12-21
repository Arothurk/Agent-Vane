# Token Dial · 配额罗盘 — Design Brief (shared source of truth)

> **一致性补丁**：最终裁定见 `docs/DECISIONS.md`（主屏顶栏不显示时钟、环内为 `CLAUDE CODE · 5H`、基准本地时间 20:25:52、ETA <60m 按 1 分钟取整、OVER 触感 260ms、警告档主数字颜色等）。后续段落中如有旧描述与 `DECISIONS.md` 冲突，以 `DECISIONS.md` 为准。
>
> Design direction: **RUNWAY // 余量开环**. Product: **Token Dial / 配额罗盘**.
> Tagline: `Know your runway. / 还剩多少，一眼知道。`
> Scope of this design round: design files, static mockups, interactive HTML prototype, technical + copy specs, brand assets. No firmware yet.

## Product in one line

A 480×480 desk instrument for developers that shows, at a glance, how much AI-agent quota is left, when it resets, and whether to ease off. Console data stays on the host; the device never stores cloud tokens or prompts.

## Physical and platform constraints (design assumptions)

- Screen: 480×480 square AMOLED, large rounded corners (R60); key content inside safe area, corners left empty.
- Inputs: single-finger touch (up to 2 contacts), one physical AI key, IMU face-down detection, vibration motor, 3W speaker. No keyboard. Boot key is not a runtime input.
- Host bridge holds credentials; device gets normalized read-only snapshots over USB Iris RPC (primary) / Wi-Fi TCP (backup).
- 65mAh battery; primary use is USB-powered on a desk. Normal brightness 50–60%; dim/sleep on idle; AOD ≤1fps.
- Rendering target: GSP scene + Canvas dial (primary), Raylib Lite fallback. 30fps ceiling for transitions only; steady state is static.
- Fonts are OFL: Rajdhani (display numbers/labels), JetBrains Mono (micro data/time), Noto Sans SC (Chinese).

## Aesthetic translation (not a clone)

| Reference | Take | Avoid |
|---|---|---|
| **Marathon** | pure black, giant data numerals, hard grid, single acid signal, hatch warnings, tiny dot-matrix details, controlled one-shot glitch | logos, proprietary fonts, characters, constant CRT scanlines/strobing, "fontslop" |
| **ARC Raiders** | bone/cream, amber-gold warmth, analog instrument feel, damped transitions, relay/click sound, paper-strip secondary data, warm analog vs cold digital contrast | logos, character/robot art, whole-screen bright paper by default |
| **Cyberpunk 2077** | yellow/cyan/red as functional semantic colors, tape/segmented readout, brief technical framing brackets, event-level glitch ≤100ms | Kiroshi/Relic/Braindance names, neon gradients, full yellow/black poster skin, permanent scanlines, magenta wash |

**Design principle:** every state is encoded by at least three channels: color + shape/texture + text. No color-only meaning. No unbroken animation. No fake precision. When data is missing/stale/offline, say so honestly; never show 0% for missing data.

## Palette

| Token | Hex | Use |
|---|---|---|
| `void` | `#000000` | full-screen background |
| `carbon` | `#14171A` | detail cards, decks |
| `panel` | `#1B1F23` | raised panels, input wells |
| `bone` | `#F0EEE4` | primary text, normal active arc |
| `ash` | `#8A8F98` | secondary labels, units |
| `track` | `#2A2E35` | dark ring track, separators, idle ticks |
| `signal` | `#C7FF3A` | live dot, CRUISE chip, focus outline, 8px arc end cap (small areas only) |
| `caution` | `#FFC400` | pace warning / 80% used |
| `critical` | `#FF6A00` | 95% used |
| `over` | `#FF2E4C` | 100%+/over limit |
| `sync` | `#4DE8FF` | bridge/pairing/DEMO status, tiny areas only |
| `paper` / `ink` / `gold` | `#ECE2D0` / `#130918` / `#F1AA1C` | optional phase-2 "FIELD SLIP" theme only |

Use black/dark surfaces by default. All essential text must be readable (≥4.5:1 contrast; verify). Use sprites/patterns, not color alone.

## Typography

- Display numerals / large status: **Rajdhani Bold** (OFL). Hero numeral 104px (tune 100–108px), `%` suffix 36px; status label ~20px.
- Micro data / labels / reset: **JetBrains Mono Medium** (OFL), 16–24px, uppercase labels with +0.06em tracking; reset line 24px.
- Chinese: **Noto Sans SC Medium/Regular** (OFL), critical labels 22px, body 20–22px; never below 18px for essential text. English-only micro-labels can be 16px.
- Font files live in `assets/fonts/` and are licensed OFL (keep OFL text). In the HTML prototype, use relative `@font-face` URLs with graceful system fallbacks.

## Main dial geometry (480×480 SVG/Canvas coordinates)

- Screen origin top-left, 480×480. All content inside x∈[56,424], y∈[44,424]; top bar baseline around y 44–64.
- Dial center `(240, 212)`; main ring radius `R=146`; stroke width `16`.
- Open ring arc: **300°**, starting at 7:30 direction (screen angle 120°) and sweeping clockwise to 4:30 (angle 60°); 60° gap at the bottom.
- Active arc = **remaining quota**, anchored at arc start (7:30), sweeping clockwise for `remaining/100 × 300°`; dark track = rest. The active arc's leading end has an 8px signal-lime cap (small accent); normal active arc is bone.
- Outer ticks: R 156–164, every 15°; longer at 0/90/180/270 around dial; omit ticks inside the bottom gap.
- Pace marker: small amber triangle on outer tick ring at predicted depletion position, only when ETA is reliable.
- 5H vs Weekly: main ring shows the **most constrained window** (over limit > earliest projected exhaustion > lowest remaining); top bar always names the current window; switch with 60s hysteresis. Secondary weekly strip at bottom.
- Hero readout inside dial: top small `5H WINDOW` (mono 18), hero `64%` (Rajdhani Bold 104 + 36 suffix), `LEFT · 剩余` (22), `OUT ≈ 23m` (Rajdhani SemiBold 30 or `—`), status chip (36px tall).
- Below dial, in/near bottom gap: `RESET 02:14:08 → 22:40` (JetBrains Mono 24). Bottom secondary strip: `WK` + 10-segment bar + `41% · 3d04h`.
- Top bar: left `TOKEN DIAL // 01` (mono 16 ash), right `● LIVE 14:02` (signal live dot + mono 16); provider + window line below left (`CLAUDE CODE · 5H` or similar) — keep total hierarchy uncluttered.
- Data display is intentionally sparse on L1: remaining %, ETA/pace, reset, secondary window. Burn rate, tokens, cost, source & age live on L2.

## States (canonical)

All percentages refer to **used**. Main window label must be visible. "Remaining" = 100 − used.

| State | Trigger | Ring / number | Chip + copy (zh / en) | Feedback | Motion |
|---|---|---|---|---|---|
| Normal / cruise | used<80%, pace G≤+5pp | bone arc + signal end cap; bone number | `CRUISE · 巡航`; `LEFT 64% · RESET 2h14m` / `64% left · resets in 2h 14m` | none | static; live dot 0.5Hz ±15%; data changes ease 360ms |
| Pace warning | G>+5pp or ETA earlier than reset | bone arc, amber ETA notch; ETA line amber | `▲ EASE OFF · 收油`; `52% left · out in ≈40m` / `剩余 52% · 约 40 分钟后用尽` | optional single soft tone; 1×60ms light haptic on entry | notch eases 200ms; no full redraw |
| 80% warning | used≥80% | ring→`#FFC400`, 45° hatch overlay on active arc | `▲ EASE OFF · 收油`; `20% left · resets 22:40` / `余量 20% · 22:40 重置`; subline "收个尾，留点余量 / Wrap it up." | default silent; optional 2 short tones; 1×60ms haptic | one-shot 900ms ring self-check, then still |
| 95% critical | used≥95% | ring→`#FF6A00`; double outer ticks; ETA bold | `▲▲ WRAP UP · 收尾`; `5% left · resets in 18m` / `余量 5% · 18 分钟后重置`; "Save the big push for reset." | default silent; optional 3 short + 1 long; 2×60ms haptics | only 8px status dot 0.5Hz for 30s, then still |
| Over limit | used≥100% / blocked | ring→`#FF2E4C`; full hatch; center `0%`; ETA line shows `+x%` if overage known | `✕ HOLD · 停火`; `Limit reached · back at 22:40` / `已触顶 · 22:40 回满` | default silent; optional one low thud; 1×280ms haptic | one-shot 100ms ±3px horizontal slice/glitch, then still |
| Stale / offline | hard expiry / snapshot >30min / missed 3 heartbeats | dashed grey ring; numbers 55% opacity, `~`; preserve last values with age | `◌ STALE · 快照过期 14:02` or `◌ OFFLINE · 桥接离线 14:05`; hard expiry: `窗口已重置 · 等新读数` | fully silent | 300ms fade to dashed; recovery cyan brackets once |
| Unpaired | no host pairing | cyan/bone dashed open ring, hidden value/ticks | `未配对 · 打开 Token Dial Bridge`; 6-digit code `482 197`, valid 120s | silent | gentle placeholder arc; tap regenerate |
| Demo | host-injected sample | cyan `DEMO` chip, thin cyan hatching at top edge; sample values | `DEMO · 64% · sample data · 轻点退出` | silent, no alerts, isolated cache | same as normal, never escalates |

Do not show: negative remaining, 0 for missing data, cost on L1, token counts, emails/project names/prompts, fake precision, constant tickers.

## Screens & flows

- **L1 Main**: described above. Tap ring → L2 PULSE. Swipe left/right → switch agent / window. Swipe down → L3 Command Deck. Face-down 0.8s → screen off + silence; touch/AI wake.
- **L2 PULSE**: header `PULSE // CLAUDE CODE`; rows for 5H and WK: `LEFT %`, `RESET x → local time`, segmented/bar, burn sparkline + `BURN 14.2k/m · ETA ≈ 23m`; footer source pill `SOURCE OFFICIAL · OBS 14:02:11`; tabs `[PULSE] [LEDGER]`; back via swipe down / AI. `LEDGER`: aggregate tokens, `EST.` cost with "非账单" disclaimers, source labels. No raw logs.
- **L3 Command Deck**: rows/toggles for brightness slider, language 中文/EN, sound on/off, haptics on/off, quiet hours 22:00–08:00, Demo, Pair, About. 72px rows, 64px+ hit targets. Use `panel` cards, ≤2px radii, mono captions.
- **Pairing**: 6-digit code, 120s validity, instructions to open Token Dial Bridge, regenerate/back buttons.
- **Demo mode**: injected by host or prototype controls; never pollutes real cache; cyan marker always visible.

## Interaction summary

| Input | L1 main | L2 detail | L3 deck |
|---|---|---|---|
| Tap | ring → PULSE; sync dot → force refresh | switch tab / toggle | toggle/select |
| Horizontal drag/swipe | switch agent; single agent → switch 5H/WEEK lead | switch page/agent | adjust slider |
| Down swipe | open Command Deck | back | close |
| AI key single press | open PULSE | next tab | confirm |
| AI key double press | switch agent / lead window | toggle tab | — |
| AI key long press 1.2s | open Command Deck | back | exit |
| Face down ≥0.8s | dim/off + silence + suspend alerts | same | same |

## Motion / audio / haptics rules

- 30fps ceiling, only on transitions; steady state draws only tiny live/status dot at ≤1Hz. Real app should update frames only on data/state change.
- Durations: arc ease-out 300–500ms; number roll 160ms; state self-check 900ms once; glitch/slice ≤100ms once; page transition 180–220ms; recovery brackets 160ms; none use spring/bounce.
- Flash safety: no flashing beyond 1Hz; one-shot only; default silent work mode; audio off by default; sound toggle in settings. Haptics obey Vibe `haptics=0`, quiet hours, face-down.
- Haptics: 20ms/30% ack; 60ms light on pace/80%; 2×60ms on 95%; 260ms on over. Motor supports intensity only.
- Do not vibrate/beep on normal data refresh, unpaired, stale, offline, demo.

## Technical architecture summary

- Host Bridge (PC): reads Claude Code statusline `rate_limits.five_hour/seven_day` (official snapshot when available; fields may be missing/expire) and Codex rollout `token_count.rate_limits` (`primary/secondary`, `window_minutes`, `used_percent` can exceed 100, `resets_at`). Local JSONL estimation is separate and never turned into remaining %. Keeps all credentials. Normalizes into read-only snapshot JSON.
- Transport: ESP-Iris USB RPC primary; Wi-Fi TCP 19772/19773 backup. No tokens/prompts/project names on device; logs/images must not leak them.
- Device render: GSP scene + Canvas dial primary; Raylib fallback. Not both presenters in one app. GSP reads Vibe settings (brightness/lang/timeout/haptics) read-only from NVS; never writes Vibe namespaces.
- Chinese text: GSP TTF/charset subset; dynamic titles restricted to ASCII unless TTF fallback validated. Bundled OFL fonts.
- Power/burn-in: mostly black, active pixels small, brightness defaults, 10s boost on touch, 30% dim after 60s idle, `timeout` sleep, AOD ≤1fps, 2px shift every 10min; target AOD ≤15mA. Always-plugged desk assumption.
- Packaging: `.irisfw` update bundle (`esp-iris-system-update/0.2`), `mosaico-ideas.json`, offline validate; Ideas total ≤100MiB, `.irisfw` ≤32MiB, icon 64×64 RGBA PNG ≤64KiB, zh-CN + en copy. Version floor subject to verification (docs drift 0.2 vs 0.3.0).

## Prototype deliverables (this round)

- `prototype/index.html` — self-contained interactive 480×480 prototype with inspector panel: state buttons (normal, pace, 80, 95, over, stale/offline, unpaired, demo), provider tabs, language toggle, screens (main, pulse, ledger, deck, pairing), AI key, face-down, reduced-motion toggle, legend/spec notes. Must run from `file://` and local HTTP; no CDN/external network; use bundled fonts.
- `design/mockups/*.svg|png` + `design/mockups/contact-sheet.png` — 480×480 static states.
- `design/brand/` — mark/wordmark SVG, 64×64 icon PNG.
- `docs/design-spec.md`, `docs/research-and-copy.md`, `docs/technical-spec.md`, `mock/*.json`.
- Evidence screenshots in `evidence/` (prototype states, console errors check, mobile/layout sanity).

## Copy rules

- Chinese-first, terse, calm, no anthropomorphic nagging, no exclamation marks, no fake emotional pressure. English micro-labels are uppercase mono; Chinese labels full-size sans. Never use "AI 太累/别让它难过" style guilt. No "OK" filler.
- Numbers: remaining as integer %; `ETA` rounded to 5 min, show `—` when unreliable; reset under 1h as `Xm`, over 1h as `XhYYm`, over 1 day as `XdHHh`; absolute local time on reset where space allows.
- Privacy line: `额度在这里，凭证留在主机。/ Quota here. Credentials stay home.`
- Disclaimers: estimated cost always `EST. 非账单 / estimate, not a bill`; ETA `≈` and only when sample threshold met.
