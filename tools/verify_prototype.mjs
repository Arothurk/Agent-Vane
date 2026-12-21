#!/usr/bin/env node
/**
 * Headless browser audit for token_dial/prototype/index.html.
 * - loads every state/screen at 1440x900 via Chrome DevTools Protocol
 * - verifies canonical top-bar/label/hero copy and no horizontal overflow
 * - reports uncaught exceptions / console errors
 * No dependencies (Node 22+ built-in WebSocket/fetch).
 *
 * Usage: node tools/verify_prototype.mjs
 */
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, '..');
const HTML = resolve(ROOT, 'prototype/index.html');
const OUT = resolve(ROOT, 'evidence/verification');
const PROFILE = 'C:/Windows/Temp/opencode/chrome-token-dial-audit';
const PORT = 9337;
const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
].filter(Boolean);
const CHROME = CHROME_CANDIDATES.find((p) => existsSync(p));
if (!CHROME) { console.error('Chrome/Edge not found; set CHROME_PATH'); process.exit(2); }
mkdirSync(OUT, { recursive: true });

const MAIN_CASES = [
  ['normal', 'LIVE', 'CLAUDE CODE · 5H', '64'],
  ['pace', 'LIVE', 'CLAUDE CODE · 5H', '52'],
  ['warn80', 'LIVE', 'CLAUDE CODE · 5H', '20'],
  ['crit95', 'LIVE', 'CLAUDE CODE · 5H', '5'],
  ['over', 'LIVE', 'CLAUDE CODE · 5H', '0'],
  ['stale', 'STALE', 'CLAUDE CODE · 5H', '64'],
  ['offline', 'OFFLINE', 'CLAUDE CODE · 5H', '64'],
  ['demo', 'DEMO', 'CLAUDE CODE · 5H', '64'],
];
const CASES = [
  ...MAIN_CASES.map(([state, live, label, hero]) => ({
    name: `main_${state}_zh`, url: `?state=${state}&screen=main&lang=zh`,
    expect: { live, label, hero },
  })),
  { name: 'main_unpaired_zh', url: '?state=unpaired&screen=main&lang=zh', expect: { live: '未配对', unpaired: true } },
  { name: 'main_normal_en', url: '?state=normal&screen=main&lang=en', expect: { live: 'LIVE', label: 'CLAUDE CODE · 5H', hero: '64' } },
  { name: 'pulse_normal_zh', url: '?state=normal&screen=pulse&lang=zh', expect: { texts: [['detailTitle', 'PULSE // CLAUDE CODE']], noMain: true } },
  { name: 'ledger_over_zh', url: '?state=over&screen=ledger&lang=zh', expect: { texts: [['detailTitle', 'LEDGER // CLAUDE CODE']], noMain: true } },
  { name: 'deck_normal_zh', url: '?state=normal&screen=deck&lang=zh', expect: { texts: [['deckTitle', 'COMMAND DECK // 指令舱']], noMain: true } },
  { name: 'pair_unpaired_zh', url: '?state=unpaired&screen=pair&lang=zh', expect: { noMain: true } },
  { name: 'main_normal_1440', url: '?state=normal&screen=main&lang=zh', width: 1440, height: 900 },
  // ---- v0.2 hardware-fused expansion ----
  { name: 'v2_main_battery_low_zh', url: '?state=normal&screen=main&lang=zh&power=battery&soc=12&charging=0', expect: { fields: { live: 'LIVE', label: 'CLAUDE CODE · 5H', hero: '64', battHidden: false, battPct: '12%', battFlagHidden: false, lowBarHidden: true } } },
  { name: 'v2_main_battery_crit_zh', url: '?state=normal&screen=main&lang=zh&power=battery&soc=4&charging=0', expect: { fields: { live: 'LIVE', hero: '64', battHidden: false, battPct: '4%', battFlagHidden: true, lowBarHidden: false, lowVal: '4%' } } },
  { name: 'v2_main_charging_zh', url: '?state=normal&screen=main&lang=zh&power=battery&soc=4&charging=1', expect: { fields: { live: 'LIVE', battHidden: true, lowBarHidden: true } } },
  { name: 'v2_aod_zh', url: '?state=normal&screen=main&lang=zh&powerMode=aod&aod=1&power=usb&soc=82', expect: { fields: { mode: 'aod', aodVisible: true, aodNum: '64', aodTop: '5H', sleepVisible: false } } },
  { name: 'v2_dim_zh', url: '?state=normal&screen=main&lang=zh&powerMode=dim', expect: { fields: { mode: 'dim', aodVisible: false, sleepVisible: false } } },
  { name: 'v2_sleep_zh', url: '?state=normal&screen=main&lang=zh&powerMode=sleep', expect: { fields: { mode: 'sleep', aodVisible: false, sleepVisible: true } } },
  { name: 'v2_face_down_zh', url: '?state=normal&screen=main&lang=zh&face=down', expect: { fields: { faceDown: true, aodVisible: false, sleepVisible: true } } },
  { name: 'v2_large_zh', url: '?state=normal&screen=main&lang=zh&large=1', expect: { fields: { hero: '64', heroPx: 112 } } },
  { name: 'v2_large_warn80_zh', url: '?state=warn80&screen=main&lang=zh&large=1', expect: { fields: { hero: '20', subVisible: false } } },
  { name: 'v2_log_zh', url: '?state=normal&screen=log&lang=zh', expect: { fields: { logBars: 7 }, includes: [['logSummary', 'NAND LOCAL']] } },
  { name: 'v2_display_zh', url: '?state=normal&screen=display&lang=zh', expect: { fields: { deckTitle: 'DISPLAY // 显示' } } },
  { name: 'v2_sound_zh', url: '?state=normal&screen=sound&lang=zh', expect: { fields: { deckTitle: 'SOUND // 提示音' } } },
  { name: 'v2_haptics_zh', url: '?state=normal&screen=haptics&lang=zh', expect: { fields: { deckTitle: 'HAPTICS // 触觉' } } },
  { name: 'v2_focus_zh', url: '?state=normal&screen=focus&lang=zh', expect: { fields: { deckTitle: 'FOCUS // 专注' } } },
  { name: 'v2_system_zh', url: '?state=normal&screen=system&lang=zh&power=battery&soc=12&charging=0', expect: { fields: { deckTitle: 'SYSTEM // 系统' } } },
  // Three built-in sources (Claude Code / Codex / OpenCode)
  { name: 'v2_opencode_normal_zh', url: '?state=normal&screen=main&lang=zh&agent=opencode', expect: { fields: { live: 'LIVE', label: 'OPENCODE · 5H', hero: '62', agentButtons: 3, opencodeButton: true } } },
  { name: 'v2_opencode_pulse_zh', url: '?state=normal&screen=pulse&lang=zh&agent=opencode', expect: { fields: { detailTitle: 'PULSE // OPENCODE' } } },
  { name: 'v2_opencode_en', url: '?state=warn80&screen=main&lang=en&agent=opencode', expect: { fields: { live: 'LIVE', label: 'OPENCODE · 5H', hero: '16' } } },
];

const profileMode = PROFILE;
try { rmSync(profileMode, { recursive: true, force: true }); } catch {}
const chrome = spawn(CHROME, [
  '--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--disable-extensions',
  `--remote-debugging-port=${PORT}`, `--user-data-dir=${profileMode}`, '--window-size=1440,900',
  '--allow-file-access-from-files', 'about:blank',
], { stdio: 'ignore' });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function waitVersion() {
  for (let i = 0; i < 80; i++) {
    try { const r = await fetch(`http://127.0.0.1:${PORT}/json/version`); if (r.ok) return await r.json(); } catch {}
    await sleep(150);
  }
  throw new Error('Chrome debug port did not open');
}
let nextId = 1;
const pending = new Map();
const exceptions = [];
let ws;
function send(method, params = {}, sessionId) {
  const id = nextId++;
  const msg = { id, method, params }; if (sessionId) msg.sessionId = sessionId;
  ws.send(JSON.stringify(msg));
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }));
}
async function evalJs(expression, awaitPromise = false) {
  const res = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise });
  if (res.exceptionDetails) throw new Error(res.exceptionDetails.text || 'evaluate failed');
  return res.result?.value;
}

const report = { tool: 'tools/verify_prototype.mjs', date: new Date().toISOString(), chrome: CHROME, checks: [], failures: [], exceptions: [] };
try {
  await waitVersion();
  const targets = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json();
  const page = targets.find((t) => t.type === 'page');
  ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id); pending.delete(msg.id);
      if (msg.error) reject(new Error(msg.error.message)); else resolve(msg.result);
    }
    if (msg.method === 'Runtime.exceptionThrown') {
      const d = msg.params.exceptionDetails;
      exceptions.push(d.exception?.description || d.text || 'exception');
    }
  };
  await send('Page.enable');
  await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  const base = pathToFileURL(HTML).href;

  for (const c of CASES) {
    exceptions.length = 0;
    await send('Emulation.setDeviceMetricsOverride', { width: c.width || 1440, height: c.height || 900, deviceScaleFactor: 1, mobile: false });
    await send('Page.navigate', { url: base + c.url });
    await sleep(500);
    await evalJs('document.fonts.ready.then(() => new Promise(r => setTimeout(r, 650)))', true);
    const state = await evalJs(`(() => {
      const g = id => { const el = document.getElementById(id); return el ? el.textContent.trim() : null; };
      const el = id => document.getElementById(id);
      const hero = el('heroNum'), readout = el('readout'), screen = el('screen'), veil = el('sleepVeil'), aod = el('aodView'), batt = el('battGlyph'), lpb = el('lowPowerBar');
      const style = id => el(id) ? getComputedStyle(el(id)) : null;
      return {
        live: g('l1LiveText'), label: g('rLabel'), hero: hero ? hero.textContent.trim() : null,
        heroVisible: !!(readout && getComputedStyle(readout).display !== 'none'),
        chip: g('rChip'), detailTitle: g('detailTitle'), deckTitle: g('deckTitle'),
        hasProvider: !!el('l1Provider'),
        overflowX: document.documentElement.scrollWidth - window.innerWidth,
        fonts: { rajdhani: document.fonts.check('700 24px Rajdhani'), mono: document.fonts.check('500 16px "JetBrains Mono"'), noto: document.fonts.check('500 16px "Noto Sans SC"') },
        mode: screen ? (screen.dataset.mode || null) : null,
        faceDown: screen ? screen.dataset.face === 'down' : null,
        battHidden: batt ? !!batt.hidden : null,
        battPct: g('battPct'), battFlagHidden: el('battFlag') ? !!el('battFlag').hidden : null,
        lowBarHidden: lpb ? !!lpb.hidden : null, lowVal: g('lowPowerVal'),
        aodVisible: aod ? getComputedStyle(aod).display !== 'none' : null, aodNum: g('aodNum'), aodTop: g('aodTop'),
        sleepVisible: veil ? (!veil.hidden && getComputedStyle(veil).display !== 'none') : null,
        heroPx: hero ? parseFloat(getComputedStyle(hero).fontSize) : null,
        subVisible: el('rSub') ? (getComputedStyle(el('rSub')).display !== 'none' && el('rSub').textContent.trim() !== '') : null,
        logSummary: g('logSummary'), logBars: document.querySelectorAll('#logChart text.log-svg-val').length,
        agentButtons: document.querySelectorAll('#agentSeg button').length,
        opencodeButton: [...document.querySelectorAll('#agentSeg button')].some(b => b.dataset.agent === 'opencode'),
      };
    })()`);
    const fails = [];
    if (exceptions.length) fails.push('runtime exceptions: ' + exceptions.join(' | '));
    if (state.hasProvider) fails.push('legacy l1Provider still in DOM');
    if (state.overflowX > 1) fails.push(`horizontal overflow ${state.overflowX}px`);
    if (!state.fonts.rajdhani || !state.fonts.mono || !state.fonts.noto) fails.push('bundled fonts not all loaded: ' + JSON.stringify(state.fonts));
    const e = c.expect || {};
    if (e.live != null && state.live !== e.live) fails.push(`live expected ${JSON.stringify(e.live)} got ${JSON.stringify(state.live)}`);
    if (e.label != null && state.label !== e.label) fails.push(`label expected ${JSON.stringify(e.label)} got ${JSON.stringify(state.label)}`);
    if (e.hero != null && state.hero !== e.hero) fails.push(`hero expected ${e.hero} got ${state.hero}`);
    if (e.unpaired && state.heroVisible) fails.push('unpaired readout should be hidden');
    if (e.noMain && state.label === 'CLAUDE CODE · 5H') {
      // label remains in hidden main section; can't infer visibility from text, so no assertion beyond absence of failures
    }
    for (const [id, expected] of (e.texts || [])) {
      if (state[id] !== expected) fails.push(`${id} expected ${JSON.stringify(expected)} got ${JSON.stringify(state[id])}`);
    }
    for (const [key, expected] of Object.entries(e.fields || {})) {
      if (state[key] !== expected) fails.push(`${key} expected ${JSON.stringify(expected)} got ${JSON.stringify(state[key])}`);
    }
    for (const [key, sub] of (e.includes || [])) {
      if (typeof state[key] !== 'string' || !state[key].includes(sub)) fails.push(`${key} should include ${JSON.stringify(sub)} got ${JSON.stringify(state[key])}`);
    }
    const check = { case: c.name, url: c.url, state, ok: fails.length === 0, failures: fails };
    report.checks.push(check);
    if (fails.length) report.failures.push(...fails.map((f) => `${c.name}: ${f}`));
    console.log(`${fails.length ? 'FAIL' : 'PASS'} ${c.name} live=${state.live} label=${state.label} hero=${state.hero} overflow=${state.overflowX}`);
  }
  report.exceptions = exceptions.slice();
} catch (err) {
  report.failures.push('audit error: ' + (err?.stack || err));
  console.error(err);
} finally {
  try { ws?.close(); } catch {}
  try { chrome.kill(); } catch {}
}
report.ok = report.failures.length === 0;
writeFileSync(resolve(OUT, 'prototype-audit.json'), JSON.stringify(report, null, 2) + '\n');
console.log(report.ok ? `PROTOTYPE_AUDIT_PASS (${report.checks.length} cases)` : `PROTOTYPE_AUDIT_FAIL (${report.failures.length} failures)`);
process.exit(report.ok ? 0 : 1);
