/* Token Dial v0.9 local console frontend — vanilla JS, offline, no external resources. */
(() => {
  'use strict';

  const ACCENTS = {
    0: { name: 'SIGNAL', hex: '#C7FF3A', rgb: '199, 255, 58', ink: '#0C1006' },
    1: { name: 'CYAN', hex: '#4DE8FF', rgb: '77, 232, 255', ink: '#031216' },
    2: { name: 'AMBER', hex: '#FFC400', rgb: '255, 196, 0', ink: '#1A1300' },
    3: { name: 'VIOLET', hex: '#B08CFF', rgb: '176, 140, 255', ink: '#110A1E' },
    4: { name: 'CORAL', hex: '#FF6E64', rgb: '255, 110, 100', ink: '#1C0807' },
  };

  /* Chinese copy for the Custom settings panel. The HTML keeps the English
   * source strings; applyPanelLanguage swaps textContent and aria labels
   * only (no HTML injection) when the device language field is 中文. */
  const PANEL_ZH = {
    'prefs.eyebrow': 'AVC1 · 24 字节',
    'prefs.title': '自定义设置',
    'prefs.group.display': '显示',
    'prefs.group.sound': '声音与触感',
    'prefs.group.focus': '专注与系统',
    'prefs.lang': '语言',
    'prefs.lang.hint': '英语 / 中文',
    'prefs.large_type': '大号字体',
    'prefs.large_type.hint': '仅 MAIN 主数字',
    'prefs.reduce_motion': '减弱动效',
    'prefs.reduce_motion.hint': '静态强调与光晕',
    'prefs.aod': '息屏显示',
    'prefs.aod.hint': '仅保存偏好 · 面板 AOD 未接入',
    'prefs.show_30d': '30D 窗口',
    'prefs.show_30d.hint': '额外月度镜头',
    'prefs.brightness': '亮度',
    'prefs.brightness.hint': '20–100 步进 10',
    'prefs.accent': '强调色',
    'prefs.accent.hint': '仪表主题',
    'prefs.sound': '声音',
    'prefs.sound.hint': '总开关',
    'prefs.volume': '音量',
    'prefs.volume.hint': '20–100 步进 5',
    'prefs.tone': '提示音',
    'prefs.tone.relay': '接力',
    'prefs.tone.soft': '柔和',
    'prefs.adaptive_chime': '自适应提示音',
    'prefs.adaptive_chime.hint': '仅保存偏好 · 无麦克风分析',
    'prefs.haptics': '触觉反馈',
    'prefs.haptics.hint': '触控反馈',
    'prefs.haptics_strength': '触觉强度',
    'prefs.haptics.light': '轻',
    'prefs.haptics.standard': '标准',
    'prefs.dnd': '免打扰',
    'prefs.dnd.hint': '静音时段',
    'prefs.face_dnd': '面朝下免打扰',
    'prefs.face_dnd.hint': '自动静音',
    'prefs.default_window': '默认窗口',
    'prefs.default_window.hint': '启动 / 重置时应用',
    'prefs.note': '亮度、大号字体、语言、强调色、30D 与动效在预览中即时更新；应用会通过 0x2001/2 向 Mosaico 发送 24 字节 AVC1。AOD 与自适应提示音仅保存偏好；电源 / 电池状态仍为 UI 演示。',
    'prefs.presets': '预设',
    'prefs.preset.focus': '专注',
    'prefs.preset.showcase': '展示',
    'prefs.preset.night': '夜间',
    'prefs.apply': '应用',
    'prefs.reload': '重新读取',
    'prefs.reset_defaults': '恢复默认',
    'prefs.aria.language': '语言',
    'prefs.aria.accent': '强调色主题',
    'prefs.aria.tone': '提示音音色',
    'prefs.aria.haptics_strength': '触觉强度',
    'prefs.aria.default_window': '默认窗口',
    'prefs.aria.brightness_dec': '降低亮度',
    'prefs.aria.brightness_inc': '提高亮度',
    'prefs.aria.volume_dec': '降低音量',
    'prefs.aria.volume_inc': '提高音量',
  };

  const DEFAULT_PREFS = {
    lang: 0,
    large_type: false,
    reduce_motion: false,
    aod_enabled: false,
    brightness: 60,
    sound_on: false,
    sound_volume: 35,
    sound_tone: 0,
    adaptive_chime: false,
    haptics_on: true,
    haptics_strength: 1,
    dnd: true,
    face_dnd: true,
    accent_theme: 0,
    show_30d: true,
    default_lens: 0,
  };

  const PRESETS = {
    focus: {
      large_type: false,
      reduce_motion: true,
      aod_enabled: false,
      brightness: 40,
      sound_on: false,
      sound_volume: 25,
      sound_tone: 0,
      adaptive_chime: false,
      haptics_on: true,
      haptics_strength: 0,
      dnd: true,
      face_dnd: true,
      accent_theme: 0,
      show_30d: false,
      default_lens: 0,
    },
    showcase: {
      large_type: true,
      reduce_motion: false,
      aod_enabled: true,
      brightness: 90,
      sound_on: true,
      sound_volume: 70,
      sound_tone: 1,
      adaptive_chime: true,
      haptics_on: true,
      haptics_strength: 1,
      dnd: false,
      face_dnd: true,
      accent_theme: 1,
      show_30d: true,
      default_lens: 1,
    },
    night: {
      large_type: false,
      reduce_motion: true,
      aod_enabled: true,
      brightness: 20,
      sound_on: false,
      sound_volume: 20,
      sound_tone: 1,
      adaptive_chime: false,
      haptics_on: false,
      haptics_strength: 0,
      dnd: true,
      face_dnd: true,
      accent_theme: 3,
      show_30d: false,
      default_lens: 0,
    },
  };

  const LENS_LABELS = ['5H', 'WK', '30D'];
  const BOOL_CONTROLS = {
    'pref-large-type': 'large_type',
    'pref-reduce-motion': 'reduce_motion',
    'pref-aod': 'aod_enabled',
    'pref-sound-on': 'sound_on',
    'pref-adaptive-chime': 'adaptive_chime',
    'pref-haptics-on': 'haptics_on',
    'pref-dnd': 'dnd',
    'pref-face-dnd': 'face_dnd',
    'pref-show-30d': 'show_30d',
  };

  const state = {
    snapshotOk: false,
    snapshot: null,
    ageSeconds: null,
    snapshotFetchedAt: 0,
    snapshotError: null,
    snapshotMissingLogged: false,
    service: null,
    serviceBusy: false,
    device: null,
    deviceLogged: false,
    prefs: null,
    prefsLoaded: false,
    uiLang: 0,
    formPrefs: { ...DEFAULT_PREFS },
    previewLens: 0,
    show30d: true,
    accent: 0,
    screenshotUrl: null,
    screenshotBusy: false,
    applying: false,
    pollTimer: null,
    clockTimer: null,
    agentsConnected: false,
    agentsLoaded: false,
    agentsSessions: [],
    agentsSelectedId: null,
    agentsFetching: false,
    agentsInterruptBusyId: null,
    agentsPromptBusy: false,
    agentsOfflineLogged: false,
    voice: null,
  };

  const $ = (id) => document.getElementById(id);

  function setText(id, text) {
    const el = $(id);
    if (el) el.textContent = text;
  }

  let i18nDefaultsCaptured = false;

  function captureI18nDefaults() {
    if (i18nDefaultsCaptured) return;
    i18nDefaultsCaptured = true;
    document.querySelectorAll('[data-i18n]').forEach((el) => {
      el.dataset.i18nDefault = el.textContent;
    });
    document.querySelectorAll('[data-i18n-aria]').forEach((el) => {
      el.dataset.i18nAriaDefault = el.getAttribute('aria-label') || '';
    });
  }

  function panelZh() {
    return Number(state.uiLang) === 1;
  }

  function panelText(en, zh) {
    return panelZh() ? zh : en;
  }

  /* Localize the Custom settings panel itself from the language preference
   * (draft while editing, applied value after load/apply). Uses textContent
   * and aria-label updates only; no HTML injection. */
  function applyPanelLanguage(lang) {
    captureI18nDefaults();
    const zh = Number(lang) === 1;
    state.uiLang = zh ? 1 : 0;
    document.documentElement.lang = zh ? 'zh-CN' : 'en';
    document.querySelectorAll('[data-i18n]').forEach((el) => {
      const key = el.dataset.i18n;
      const translated = PANEL_ZH[key];
      el.textContent = zh && translated ? translated : (el.dataset.i18nDefault || el.textContent);
    });
    document.querySelectorAll('[data-i18n-aria]').forEach((el) => {
      const key = el.dataset.i18nAria;
      const translated = PANEL_ZH[key];
      el.setAttribute(
        'aria-label',
        zh && translated ? translated : (el.dataset.i18nAriaDefault || el.getAttribute('aria-label') || '')
      );
    });
  }

  function setStatus(el, text, kind) {
    if (!el) return;
    el.textContent = text;
    el.classList.remove('is-ok', 'is-error', 'is-warn', 'is-busy');
    if (kind) el.classList.add('is-' + kind);
  }

  function pad2(value) {
    return String(value).padStart(2, '0');
  }

  // ------------------------------------------------------------------
  // Activity log (textContent only)
  // ------------------------------------------------------------------

  function logActivity(message, kind = 'info') {
    const list = $('activity-log');
    if (!list) return;
    const empty = list.querySelector('.is-empty');
    if (empty) empty.remove();
    const li = document.createElement('li');
    if (kind && kind !== 'info') li.classList.add('is-' + kind);
    const time = document.createElement('time');
    time.textContent = new Date().toLocaleTimeString('en-GB', { hour12: false });
    const text = document.createElement('span');
    text.textContent = String(message).slice(0, 300);
    li.appendChild(time);
    li.appendChild(text);
    list.appendChild(li);
    while (list.children.length > 60) list.removeChild(list.firstElementChild);
    list.scrollTop = list.scrollHeight;
  }

  // ------------------------------------------------------------------
  // API client
  // ------------------------------------------------------------------

  function apiErrorText(data) {
    const code = data && typeof data.error === 'string' ? data.error : 'error';
    const message = data && typeof data.message === 'string' ? data.message : '';
    const detail = data && typeof data.detail === 'string' ? data.detail : '';
    let text = code;
    if (message) text += ' — ' + message;
    if (detail && detail !== message) text += ' (' + detail + ')';
    return text;
  }

  async function requestJson(path, options = {}) {
    const init = {
      method: options.method || 'GET',
      cache: 'no-store',
      headers: { Accept: 'application/json' },
    };
    if (options.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = typeof options.body === 'string' ? options.body : JSON.stringify(options.body);
    }
    let response;
    try {
      response = await fetch(path, init);
    } catch (err) {
      return {
        status: 0,
        data: { ok: false, error: 'network_error', message: 'Console server is not reachable.' },
      };
    }
    let data = null;
    try {
      data = await response.json();
    } catch (err) {
      data = null;
    }
    if (!data || typeof data !== 'object' || Array.isArray(data)) {
      data = {
        ok: false,
        error: 'invalid_response',
        message: 'Server returned an unexpected response.',
      };
    }
    return { status: response.status, data };
  }

  // ------------------------------------------------------------------
  // Theme + SVG setup
  // ------------------------------------------------------------------

  function applyAccentTheme(theme) {
    const key = ACCENTS[theme] ? theme : 0;
    const accent = ACCENTS[key];
    document.documentElement.style.setProperty('--accent', accent.hex);
    document.documentElement.style.setProperty('--accent-rgb', accent.rgb);
    document.documentElement.style.setProperty('--accent-ink', accent.ink);
    state.accent = key;
  }

  function setupTicks() {
    const container = $('ticks');
    const template = $('tick-src');
    if (!container || !template) return;
    for (let i = 0; i < 36; i += 1) {
      const deg = i * 10;
      if (deg > 120 && deg < 240) continue; // keep the bottom open for RESET / WK rows
      const line = template.cloneNode(true);
      line.removeAttribute('id');
      line.setAttribute('opacity', i % 3 === 0 ? '0.8' : '0.35');
      line.setAttribute('transform', 'rotate(' + deg + ' 240 230)');
      container.appendChild(line);
    }
  }

  // ------------------------------------------------------------------
  // Time + window helpers
  // ------------------------------------------------------------------

  function parseTime(iso) {
    if (typeof iso !== 'string' || !iso) return null;
    const value = Date.parse(iso);
    return Number.isFinite(value) ? value : null;
  }

  function formatClock(ts) {
    if (ts == null) return '--:--';
    const d = new Date(ts);
    return pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }

  function formatDateTime(ts) {
    if (ts == null) return '';
    const d = new Date(ts);
    return (
      pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' +
      pad2(d.getHours()) + ':' + pad2(d.getMinutes())
    );
  }

  function formatObserved(iso) {
    const ts = parseTime(iso);
    if (ts == null) return typeof iso === 'string' && iso ? iso : '—';
    const d = new Date(ts);
    return (
      d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' +
      pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds())
    );
  }

  function formatHMS(ms) {
    const total = Math.max(0, Math.floor(ms / 1000));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const seconds = total % 60;
    return pad2(hours) + ':' + pad2(minutes) + ':' + pad2(seconds);
  }

  function formatCompact(ms) {
    if (ms <= 0) return '0m';
    const totalMinutes = Math.floor(ms / 60000);
    const days = Math.floor(totalMinutes / 1440);
    const hours = Math.floor((totalMinutes % 1440) / 60);
    const minutes = totalMinutes % 60;
    if (days > 0) return days + 'd' + pad2(hours) + 'h';
    if (hours > 0) return hours + 'h' + pad2(minutes) + 'm';
    return minutes + 'm';
  }

  function normalizeWindows(snapshot) {
    const result = [null, null, null];
    if (!snapshot || !Array.isArray(snapshot.windows)) return result;
    const wins = snapshot.windows.filter((item) => item && typeof item === 'object');
    const masterId = snapshot.master_window_id;
    result[0] =
      (masterId && wins.find((w) => w.id === masterId)) ||
      wins.find((w) => w.role === 'primary') ||
      wins.find((w) => w.id === 'five_hour') ||
      null;
    result[1] =
      wins.find((w) => w.role === 'weekly') ||
      wins.find((w) => w.id === 'seven_day') ||
      null;
    result[2] =
      wins.find((w) => w.role === 'extra') ||
      wins.find((w) => w.id === 'extra_monthly') ||
      null;
    return result;
  }

  function windowLeft(win) {
    if (!win) return null;
    if (typeof win.left_pct === 'number' && Number.isFinite(win.left_pct)) {
      return Math.max(0, Math.min(100, Math.round(win.left_pct)));
    }
    if (typeof win.used_pct === 'number' && Number.isFinite(win.used_pct)) {
      return Math.max(0, Math.min(100, Math.round(100 - win.used_pct)));
    }
    return null;
  }

  function windowUsed(win) {
    if (!win || typeof win.used_pct !== 'number' || !Number.isFinite(win.used_pct)) {
      return null;
    }
    return Math.round(win.used_pct);
  }

  function formatPreviewReset(win, lens) {
    if (!win) return lens === 0 ? '--:--:-- → --:--' : '--';
    const ts = parseTime(win.resets_at);
    if (ts == null) return '--';
    const delta = ts - Date.now();
    if (lens === 0) {
      return (delta > 0 ? formatHMS(delta) : '00:00:00') + ' → ' + formatClock(ts);
    }
    return delta > 0 ? formatCompact(delta) : '0m';
  }

  function formatCardReset(win, lens) {
    if (!win) return '—';
    const ts = parseTime(win.resets_at);
    if (ts == null) return '—';
    const delta = ts - Date.now();
    if (lens === 0) {
      return (delta > 0 ? formatHMS(delta) : '00:00:00') + ' → ' + formatClock(ts);
    }
    return (delta > 0 ? formatCompact(delta) : '0m') + ' → ' + formatDateTime(ts);
  }

  function currentAgeSeconds() {
    if (state.ageSeconds == null) return null;
    const elapsed = Math.max(0, Math.floor((Date.now() - state.snapshotFetchedAt) / 1000));
    return state.ageSeconds + elapsed;
  }

  function isSnapshotFresh() {
    if (!state.snapshotOk || !state.snapshot) return false;
    const snap = state.snapshot;
    if (snap.source === 'demo' || snap.state === 'demo') return false;
    const age = currentAgeSeconds();
    return age != null && age <= 15;
  }

  // ------------------------------------------------------------------
  // Status pills
  // ------------------------------------------------------------------

  function updateSnapshotPill() {
    const container = $('pill-snapshot');
    const text = $('pill-snapshot-text');
    let cls = 'is-idle';
    let label = 'NO DATA';
    if (state.snapshotOk && state.snapshot) {
      const snap = state.snapshot;
      const age = currentAgeSeconds();
      if (snap.source === 'demo' || snap.state === 'demo') {
        cls = 'is-demo';
        label = 'DEMO';
      } else if (age != null && age <= 15) {
        cls = 'is-live';
        label = 'LIVE · ' + age + 's';
      } else {
        cls = 'is-warn';
        label = age != null ? 'STALE · ' + age + 's' : 'STALE';
      }
    }
    if (text) text.textContent = label;
    if (container) {
      container.classList.remove('is-live', 'is-demo', 'is-warn', 'is-bad', 'is-busy', 'is-ok', 'is-idle');
      container.classList.add(cls);
    }
  }

  function updateDevicePill() {
    const value = $('pill-device');
    const pill = value ? value.closest('.pill') : null;
    let cls = 'is-idle';
    let label = 'UNKNOWN';
    if (state.device && state.device.ok) {
      if (state.device.online === false) {
        cls = 'is-bad';
        label = 'OFFLINE';
      } else {
        cls = 'is-ok';
        label = 'ONLINE';
      }
    } else if (state.device && state.device.ok === false) {
      cls = 'is-bad';
      label = 'OFFLINE';
    }
    if (value) value.textContent = label;
    if (pill) {
      pill.classList.remove('is-ok', 'is-bad', 'is-busy', 'is-idle', 'is-warn', 'is-live', 'is-demo');
      pill.classList.add(cls);
    }
  }

  function updateServicePill() {
    const container = $('pill-service');
    const text = $('pill-service-text');
    const svc = state.service;
    let cls = 'is-idle';
    let label = 'UNKNOWN';
    if (svc && svc.ok) {
      if (svc.running && svc.managed_by_webui) {
        cls = 'is-live';
        label = 'RUNNING';
      } else if (svc.running) {
        cls = 'is-warn';
        label = 'EXTERNAL';
      } else {
        cls = 'is-idle';
        label = 'STOPPED';
      }
    }
    if (text) text.textContent = label;
    if (container) {
      container.classList.remove('is-live', 'is-demo', 'is-warn', 'is-bad', 'is-busy', 'is-ok', 'is-idle');
      container.classList.add(cls);
    }
  }

  // ------------------------------------------------------------------
  // Preview rendering
  // ------------------------------------------------------------------

  function polar(cx, cy, radius, angleDeg) {
    const rad = (angleDeg * Math.PI) / 180;
    return [cx + radius * Math.cos(rad), cy + radius * Math.sin(rad)];
  }

  function updateDialArc(leftPct) {
    const progress = $('dial-ring-progress');
    const cap = $('dial-ring-cap');
    if (!progress || !cap) return;
    if (leftPct == null) {
      progress.setAttribute('visibility', 'hidden');
      cap.setAttribute('visibility', 'hidden');
      return;
    }
    const clamped = Math.max(0, Math.min(100, leftPct));
    const start = 135;
    const sweep = (270 * clamped) / 100;
    if (sweep < 0.5) {
      progress.setAttribute('visibility', 'hidden');
      cap.setAttribute('visibility', 'hidden');
      return;
    }
    const end = start + sweep;
    const [sx, sy] = polar(240, 230, 150, start);
    const [ex, ey] = polar(240, 230, 150, end);
    const largeArc = sweep > 180 ? 1 : 0;
    const d =
      'M ' + sx.toFixed(2) + ' ' + sy.toFixed(2) +
      ' A 150 150 0 ' + largeArc + ' 1 ' + ex.toFixed(2) + ' ' + ey.toFixed(2);
    progress.setAttribute('visibility', 'visible');
    progress.setAttribute('d', d);
    cap.setAttribute('visibility', 'visible');
    cap.setAttribute('cx', ex.toFixed(2));
    cap.setAttribute('cy', ey.toFixed(2));
  }

  function statusCapsule(snapshot) {
    if (!snapshot) return 'DEMO';
    const rawState = typeof snapshot.state === 'string' ? snapshot.state : '';
    const stateLabels = {
      warn80: 'WARN 80',
      crit95: 'CRIT 95',
      over: 'OVER',
      stale: 'STALE',
      offline: 'OFFLINE',
      demo: 'DEMO',
    };
    if (stateLabels[rawState]) return stateLabels[rawState];
    const paceStatus =
      snapshot.pace && typeof snapshot.pace === 'object' && typeof snapshot.pace.status === 'string'
        ? snapshot.pace.status
        : '';
    if (paceStatus) {
      const zh = {
        cruise: '巡航',
        pace: '节奏',
        behind: '落后',
        steady: '平稳',
        over: '超支',
      };
      const key = paceStatus.toLowerCase();
      const upper = paceStatus.toUpperCase();
      return zh[key] ? upper + ' · ' + zh[key] : upper;
    }
    if (rawState) return rawState.toUpperCase();
    return 'LIVE';
  }

  function renderPreview() {
    const prefs = state.formPrefs || state.prefs || DEFAULT_PREFS;
    const zh = Number(prefs.lang) === 1;
    const largeType = !!prefs.large_type;
    const brightness = Math.max(20, Math.min(100, Number(prefs.brightness) || DEFAULT_PREFS.brightness));
    const stage = $('dial-preview');
    if (stage) {
      /* Simulate the CO5300 panel brightness on the live SVG preview. */
      const factor = 0.40 + 0.60 * (brightness / 100);
      stage.style.setProperty('--preview-brightness', factor.toFixed(3));
      stage.classList.toggle('is-large-type', largeType);
    }
    const heroEl = $('dial-hero');
    if (heroEl) heroEl.setAttribute('font-size', largeType ? '122' : '104');
    const unitEl = $('dial-hero-unit');
    if (unitEl) unitEl.setAttribute('font-size', largeType ? '44' : '36');
    const resetLabel = $('dial-reset-label');
    if (resetLabel) resetLabel.textContent = zh ? '重置 ' : 'RESET ';
    const lens = state.previewLens;
    const lensDisabled = lens === 2 && !state.show30d;
    const snapshot = state.snapshotOk ? state.snapshot : null;
    const wins = normalizeWindows(snapshot);
    const win = lensDisabled ? null : wins[lens];

    document.querySelectorAll('[data-preview-lens]').forEach((btn) => {
      const idx = Number(btn.dataset.previewLens);
      const disabled = idx === 2 && !state.show30d;
      btn.disabled = disabled;
      const active = idx === lens && !disabled;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });

    const fresh = isSnapshotFresh();
    const liveGroup = $('dial-live');
    if (liveGroup) {
      liveGroup.classList.toggle('is-live', fresh);
      liveGroup.classList.toggle('is-demo', !fresh);
    }
    setText('dial-live-text', fresh ? 'LIVE' : 'DEMO');

    let provider = 'DEMO';
    if (snapshot) {
      if (typeof snapshot.agent_label === 'string' && snapshot.agent_label) {
        provider = snapshot.agent_label;
      } else if (typeof snapshot.provider === 'string' && snapshot.provider) {
        provider = snapshot.provider.toUpperCase();
      }
    }
    setText('dial-provider', provider + ' · ' + LENS_LABELS[lens]);

    for (let i = 0; i < 3; i += 1) {
      const dot = $('dial-dot-' + i);
      if (!dot) continue;
      const available = i !== 2 || state.show30d;
      dot.setAttribute('visibility', available ? 'visible' : 'hidden');
      dot.classList.toggle('is-active', available && i === lens);
    }

    const left = windowLeft(win);
    const leftEl = $('dial-hero');
    if (leftEl) leftEl.textContent = left == null ? '--' : String(left);
    const unit = $('dial-hero-unit');
    if (unit) unit.setAttribute('visibility', left == null ? 'hidden' : 'visible');
    updateDialArc(left);

    if (lensDisabled) {
      setText('dial-state', '30D OFF');
      setText('dial-out', zh ? '预计 —' : 'OUT —');
    } else {
      const capsule = statusCapsule(snapshot);
      let stateLabel = capsule;
      if (zh) {
        const zhState = {
          CRUISE: 'CRUISE · 巡航',
          PACE: 'PACE · 节奏',
          NORMAL: 'NORMAL · 正常',
          DEMO: 'DEMO · 演示',
          LIVE: 'LIVE · 实时',
        };
        stateLabel = zhState[capsule] || capsule;
      }
      setText('dial-state', stateLabel);
      const eta =
        snapshot && snapshot.pace && typeof snapshot.pace === 'object'
          ? snapshot.pace.eta_minutes
          : null;
      if (typeof eta === 'number' && Number.isFinite(eta) && eta >= 0) {
        setText('dial-out', (zh ? '预计 ≈ ' : 'OUT ≈ ') + Math.round(eta) + 'm');
      } else {
        setText('dial-out', zh ? '预计 —' : 'OUT —');
      }
    }

    const resetEl = $('dial-reset');
    if (resetEl) {
      resetEl.textContent = lensDisabled ? '--' : formatPreviewReset(win, lens);
    }

    const weekly = wins[1];
    const wkLeft = windowLeft(weekly);
    const segs = document.querySelectorAll('#dial-wk-bar .wk-seg');
    const onCount = wkLeft == null ? 0 : Math.round((wkLeft / 100) * segs.length);
    segs.forEach((seg, index) => {
      seg.classList.toggle('is-on', index < onCount);
    });
    const weeklyTs = weekly ? parseTime(weekly.resets_at) : null;
    const weeklyDelta = weeklyTs != null ? weeklyTs - Date.now() : null;
    const wkCompact = weeklyDelta != null && weeklyDelta > 0 ? formatCompact(weeklyDelta) : '--';
    setText('dial-wk-text', (wkLeft == null ? '--' : wkLeft) + '% · ' + wkCompact);
  }

  // ------------------------------------------------------------------
  // Window cards + metadata
  // ------------------------------------------------------------------

  function renderWindows() {
    const snapshot = state.snapshotOk ? state.snapshot : null;
    const wins = normalizeWindows(snapshot);
    const keys = ['5h', 'wk', '30d'];
    const fallbackRoles = ['PRIMARY', 'WEEKLY', 'EXTRA'];
    const fallbackIds = ['five_hour', 'seven_day', 'extra_monthly'];

    keys.forEach((key, idx) => {
      const card = $('window-' + key);
      const win = wins[idx];
      const left = windowLeft(win);
      const used = windowUsed(win);
      const disabled = idx === 2 && !state.show30d;
      if (card) {
        card.classList.toggle('is-disabled', disabled);
        card.classList.toggle('is-active', idx === state.previewLens && !disabled);
      }
      setText('win-' + key + '-left', disabled || left == null ? '--' : String(left));
      setText('win-' + key + '-used', disabled || used == null ? '--' : String(used));
      const fill = $('win-' + key + '-fill');
      if (fill) fill.style.setProperty('--fill', (disabled || left == null ? 0 : left) + '%');
      setText(
        'win-' + key + '-role',
        win && typeof win.role === 'string' && win.role ? win.role.toUpperCase() : fallbackRoles[idx]
      );
      setText(
        'win-' + key + '-id',
        win && typeof win.id === 'string' && win.id ? win.id : fallbackIds[idx]
      );
      const resetEl = $('win-' + key + '-reset');
      if (resetEl) {
        if (disabled) resetEl.textContent = 'disabled';
        else if (!win) resetEl.textContent = '—';
        else resetEl.textContent = formatCardReset(win, idx);
      }
    });
    const note = $('win-30d-note');
    if (note) note.hidden = state.show30d;

    if (snapshot) {
      const providerBits = [snapshot.provider, snapshot.agent_label].filter(
        (v) => typeof v === 'string' && v
      );
      setText('meta-provider', providerBits.length ? providerBits.join(' · ') : '—');
      setText('meta-state', typeof snapshot.state === 'string' && snapshot.state ? snapshot.state : '—');
      const sourceBits = [snapshot.source, snapshot.raw_source].filter(
        (v) => typeof v === 'string' && v
      );
      setText('meta-source', sourceBits.length ? sourceBits.join(' · ') : '—');
      setText('meta-observed', snapshot.observed_at ? formatObserved(snapshot.observed_at) : '—');
      setText(
        'meta-sequence',
        snapshot.sequence != null ? String(snapshot.sequence) : '—'
      );
      const age = currentAgeSeconds();
      setText('meta-age', age != null ? age + 's' : '—');
    } else {
      ['meta-provider', 'meta-state', 'meta-source', 'meta-observed', 'meta-sequence', 'meta-age'].forEach(
        (id) => setText(id, '—')
      );
    }

    const device = state.device;
    if (device && device.ok) {
      const version = device.app_version ? 'v' + device.app_version : 'v?';
      const online = device.online === false ? 'OFFLINE' : 'ONLINE';
      const id = typeof device.device_id === 'string' && device.device_id ? device.device_id.slice(0, 10) : '—';
      setText('meta-device', online + ' · ' + version + ' · ' + id);
    } else {
      setText('meta-device', '—');
    }

    const errorEl = $('snapshot-error');
    if (errorEl) {
      if (state.snapshotOk) {
        setStatus(errorEl, '', null);
      } else {
        const errorText = state.snapshotError
          ? apiErrorText(state.snapshotError)
          : 'snapshot_missing';

        setStatus(
          errorEl,
          'Snapshot unavailable (' + errorText + '). Start the push service or run opencode_live to write bridge/out/snapshot_opencode.json.',
          'warn'
        );
      }
    }
  }

  // ------------------------------------------------------------------
  // Refresh: health / snapshot / device / service
  // ------------------------------------------------------------------

  async function refreshHealth() {
    const { data } = await requestJson('/api/health');
    const meta = $('health-meta');
    if (data.ok && meta) {
      const deviceText = data.device_id ? 'device ' + data.device_id : 'auto device';
      meta.textContent =
        'v' + (data.version || '0.9') + ' · ' + deviceText + ' · ' +
        (data.project || 'projects/token_dial') + ' · local';
    }
  }

  async function refreshSnapshot(manual) {
    const { data } = await requestJson('/api/snapshot');
    if (data.ok && data.snapshot && typeof data.snapshot === 'object') {
      state.snapshotOk = true;
      state.snapshot = data.snapshot;
      state.ageSeconds = typeof data.age_seconds === 'number' ? data.age_seconds : null;
      state.snapshotFetchedAt = Date.now();
      state.snapshotError = null;
      state.snapshotMissingLogged = false;
      if (manual) {
        logActivity(
          'Snapshot refreshed (seq ' + (data.snapshot.sequence != null ? data.snapshot.sequence : '—') +
            ', age ' + (state.ageSeconds != null ? state.ageSeconds : '?') + 's).',
          'ok'
        );
      }
    } else {
      const wasOk = state.snapshotOk;
      state.snapshotOk = false;
      state.snapshot = null;
      state.ageSeconds = null;
      state.snapshotError = data;
      if (manual) {
        logActivity('Snapshot refresh failed: ' + apiErrorText(data), 'error');
      } else if (wasOk) {
        logActivity('Snapshot became unavailable: ' + apiErrorText(data), 'warn');
      } else if (!state.snapshotMissingLogged) {
        logActivity('Snapshot unavailable — waiting for the push service.', 'warn');
        state.snapshotMissingLogged = true;
      }
    }
    updateSnapshotPill();
    renderPreview();
    renderWindows();
    return data;
  }

  async function refreshDevice(manual) {
    if (manual) logActivity('Refreshing device status…', 'busy');
    const { data } = await requestJson('/api/device');
    if (data.ok) {
      state.device = data;
      state.deviceLogged = false;
      if (manual) {
        const version = data.app_version ? 'v' + data.app_version : 'v?';
        logActivity('Device status refreshed: ' + version + ' (' + (data.online === false ? 'offline' : 'online') + ').', 'ok');
      }
    } else {
      state.device = { ok: false, error: data.error, message: data.message, detail: data.detail };
      if (manual) {
        logActivity('Device unavailable: ' + apiErrorText(data), 'error');
      } else if (!state.deviceLogged) {
        logActivity('Device unavailable: ' + apiErrorText(data), 'warn');
        state.deviceLogged = true;
      }
    }
    updateDevicePill();
    renderWindows();
    return data;
  }

  async function refreshService(manual) {
    const { data } = await requestJson('/api/service');
    if (data.ok) {
      state.service = data;
      if (manual) logActivity('Service status refreshed.', 'ok');
    } else {
      state.service = null;
      if (manual) logActivity('Service status failed: ' + apiErrorText(data), 'error');
    }
    updateServicePill();
    renderService();
    return data;
  }

  // ------------------------------------------------------------------
  // OpenCode agents
  // ------------------------------------------------------------------

  const AGENT_ROW_LIMIT = 8;

  function truncateText(value, max) {
    const text = String(value == null ? '' : value);
    if (text.length <= max) return text;
    return text.slice(0, Math.max(0, max - 1)) + '…';
  }

  function agentLabel(session) {
    if (!session || typeof session !== 'object') return 'session';
    const title = typeof session.title === 'string' ? session.title.trim() : '';
    if (title) return truncateText(title, 160);
    const id = typeof session.id === 'string' ? session.id : '';
    return id ? truncateText(id, 160) : 'session';
  }

  function formatAgentUpdated(ms) {
    if (typeof ms !== 'number' || !Number.isFinite(ms)) return '—';
    const d = new Date(ms);
    if (Number.isNaN(d.getTime())) return '—';
    return pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }

  function visibleAgentSessions() {
    if (!state.agentsConnected || !Array.isArray(state.agentsSessions)) return [];
    return state.agentsSessions.slice(0, AGENT_ROW_LIMIT);
  }

  function selectedAgentSession() {
    const sessions = visibleAgentSessions();
    for (let i = 0; i < sessions.length; i += 1) {
      if (sessions[i] && sessions[i].id === state.agentsSelectedId) return sessions[i];
    }
    return null;
  }

  function voiceTargetInfo() {
    const info = state.voice;
    const target = info && info.available ? info.voice_target : null;
    if (!target || typeof target !== 'object') return null;
    return target;
  }

  function renderAgents() {
    const statusEl = $('agents-status');
    const listEl = $('agents-list');
    const emptyEl = $('agents-empty');
    const selectedEl = $('agents-selected');
    const inputEl = $('agents-prompt-input');
    const sendBtn = $('agents-prompt-send');
    const refreshBtn = $('agents-refresh');
    const voiceTarget = voiceTargetInfo();
    const voiceSessionId = voiceTarget && typeof voiceTarget.session_id === 'string'
      ? voiceTarget.session_id
      : null;
    const voiceSlot = voiceTarget && typeof voiceTarget.slot === 'number' ? voiceTarget.slot : null;

    if (statusEl) {
      if (state.agentsConnected) {
        statusEl.textContent = 'CONNECTED · ' + visibleAgentSessions().length + ' SESSIONS';
        statusEl.className = 'badge agents-badge is-connected';
      } else {
        statusEl.textContent = 'OFFLINE';
        statusEl.className = 'badge agents-badge is-offline';
      }
    }
    if (refreshBtn) {
      refreshBtn.disabled = state.agentsFetching;
      refreshBtn.textContent = state.agentsFetching ? 'REFRESHING…' : 'REFRESH';
    }

    const sessions = visibleAgentSessions();
    const selected = selectedAgentSession();
    if (state.agentsSelectedId && !selected) state.agentsSelectedId = null;

    if (listEl) {
      while (listEl.firstChild) listEl.removeChild(listEl.firstChild);
      sessions.forEach((session) => {
        const row = document.createElement('li');
        const isSelected = session.id === state.agentsSelectedId;
        const isVoiceTarget = !!(voiceSessionId && session.id === voiceSessionId);
        row.className =
          'agent-row is-' +
          (session.status === 'running' ? 'running' : 'idle') +
          (isSelected ? ' is-selected' : '') +
          (isVoiceTarget ? ' is-voice-target' : '');
        row.dataset.sessionId = session.id;

        const selectBtn = document.createElement('button');
        selectBtn.type = 'button';
        selectBtn.className = 'agent-select';
        selectBtn.setAttribute('aria-pressed', isSelected ? 'true' : 'false');

        const dot = document.createElement('span');
        dot.className = 'agent-dot';
        dot.setAttribute('aria-hidden', 'true');

        const body = document.createElement('span');
        body.className = 'agent-body';

        const title = document.createElement('span');
        title.className = 'agent-title';
        title.textContent = agentLabel(session);

        const agentName =
          typeof session.agent === 'string' && session.agent ? session.agent : 'opencode';
        const childrenTotal =
          typeof session.children_total === 'number' && Number.isFinite(session.children_total)
            ? Math.max(0, Math.round(session.children_total))
            : 0;
        const meta = document.createElement('span');
        meta.className = 'agent-meta';
        meta.textContent =
          agentName.toUpperCase() + ' · ' + childrenTotal + ' SUB · UPD ' +
          formatAgentUpdated(session.updated_ms);

        body.appendChild(title);
        body.appendChild(meta);

        const directory =
          typeof session.directory === 'string' && session.directory ? session.directory : '';
        if (directory) {
          const dir = document.createElement('span');
          dir.className = 'agent-dir';
          dir.textContent = truncateText(directory, 72);
          body.appendChild(dir);
        }

        if (isVoiceTarget) {
          const tag = document.createElement('span');
          tag.className = 'agent-voice-tag';
          tag.textContent = voiceSlot != null ? 'VOICE S' + voiceSlot : 'VOICE TARGET';
          body.appendChild(tag);
        }

        selectBtn.appendChild(dot);
        selectBtn.appendChild(body);
        row.appendChild(selectBtn);

        if (session.status === 'running') {
          const busy = state.agentsInterruptBusyId === session.id;
          const interruptBtn = document.createElement('button');
          interruptBtn.type = 'button';
          interruptBtn.className = 'btn btn-small btn-danger agent-interrupt';
          interruptBtn.disabled = !!state.agentsInterruptBusyId;
          interruptBtn.textContent = busy ? 'INTERRUPTING…' : 'INTERRUPT';
          interruptBtn.addEventListener('click', (event) => {
            event.stopPropagation();
            interruptSession(session);
          });
          row.appendChild(interruptBtn);
        }

        row.addEventListener('click', (event) => {
          const target = event.target;
          if (
            target &&
            typeof target.closest === 'function' &&
            target.closest('.agent-interrupt')
          ) {
            return;
          }
          state.agentsSelectedId = session.id;
          renderAgents();
        });
        listEl.appendChild(row);
      });
    }

    if (emptyEl) {
      if (!state.agentsConnected) {
        emptyEl.hidden = false;
        emptyEl.textContent = 'OPENCODE OFFLINE';
      } else if (!sessions.length) {
        emptyEl.hidden = false;
        emptyEl.textContent = 'NO SESSIONS REPORTED';
      } else {
        emptyEl.hidden = true;
        emptyEl.textContent = '';
      }
    }

    if (selectedEl) {
      selectedEl.textContent = selected
        ? 'Selected · ' + agentLabel(selected) +
          (selected.status === 'running' ? ' · running' : ' · idle')
        : 'No session selected';
      selectedEl.classList.toggle('has-selection', !!selected);
    }
    renderVoiceTarget();

    const canPrompt = !!(state.agentsConnected && selected) && !state.agentsPromptBusy;
    if (inputEl) inputEl.disabled = !canPrompt;
    if (sendBtn) {
      sendBtn.disabled = !canPrompt;
      sendBtn.textContent = state.agentsPromptBusy ? 'SENDING…' : 'SEND PROMPT';
    }
  }

  function formatVoiceUpdated(seconds) {
    if (typeof seconds !== 'number' || !Number.isFinite(seconds)) return '';
    const d = new Date(seconds * 1000);
    if (Number.isNaN(d.getTime())) return '';
    return pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
  }

  function voiceStateKey(target) {
    const raw = target && typeof target.state === 'string' ? target.state : '';
    if (raw === 'sending' || raw === 'sent' || raw === 'error' || raw === 'transcribing') {
      return raw;
    }
    return 'transcribing';
  }

  function renderVoiceTarget() {
    const el = $('agents-voice-target');
    const box = $('agents-voice');
    const slotEl = $('agents-voice-slot');
    const stateEl = $('agents-voice-state');
    const metaEl = $('agents-voice-meta');
    if (!el || !box) return;
    const info = state.voice;
    const target = voiceTargetInfo();
    ['is-empty', 'is-transcribing', 'is-sending', 'is-sent', 'is-error'].forEach((cls) => {
      box.classList.remove(cls);
    });
    box.classList.toggle('is-empty', !target);
    if (!target) {
      el.textContent = 'No dial voice prompt yet';
      el.removeAttribute('title');
      if (slotEl) {
        slotEl.hidden = true;
        slotEl.textContent = '';
      }
      if (stateEl) {
        stateEl.hidden = true;
        stateEl.textContent = '';
        stateEl.className = 'voice-state';
      }
      if (metaEl) {
        metaEl.textContent = 'Dial voice prompts follow the AGENT DECK selection on the device (S1–S4).';
      }
      return;
    }

    const stateKey = voiceStateKey(target);
    const stateLabel = stateKey.toUpperCase();
    const slot =
      typeof target.slot === 'number' && target.slot >= 1 && target.slot <= 4
        ? target.slot
        : null;
    const rawTitle =
      typeof target.title === 'string' && target.title
        ? target.title
        : typeof target.session_id === 'string'
          ? target.session_id
          : 'session';
    el.textContent = rawTitle;
    el.setAttribute('title', rawTitle);

    if (slotEl) {
      slotEl.hidden = slot == null;
      slotEl.textContent = slot != null ? 'S' + slot : '';
    }
    if (stateEl) {
      stateEl.hidden = false;
      stateEl.textContent = stateLabel;
      stateEl.className = 'voice-state voice-state-' + stateKey;
    }
    box.classList.add('is-' + stateKey);

    if (metaEl) {
      const parts = [];
      if (stateKey === 'error' && typeof target.error === 'string' && target.error) {
        parts.push('Error code ' + truncateText(target.error, 48));
      }
      const updated = formatVoiceUpdated(info && info.updated_at);
      if (updated) parts.push('Updated ' + updated);
      parts.push('Follows AGENT DECK selection (S1–S4).');
      metaEl.textContent = parts.join(' · ');
    }
  }

  async function fetchAgents(manual) {
    if (state.agentsFetching) return null;
    state.agentsFetching = true;
    const refreshBtn = $('agents-refresh');
    if (refreshBtn) {
      refreshBtn.disabled = true;
      refreshBtn.textContent = 'REFRESHING…';
    }
    if (manual) logActivity('Refreshing OpenCode agents…', 'busy');
    const [agentsRes, voiceRes] = await Promise.all([
      requestJson('/api/agents'),
      requestJson('/api/voice'),
    ]);
    const data = agentsRes ? agentsRes.data : null;
    if (voiceRes && voiceRes.data && voiceRes.data.ok) {
      state.voice = voiceRes.data;
    }
    state.agentsFetching = false;
    if (data && data.ok && data.connected === true && Array.isArray(data.sessions)) {
      state.agentsConnected = true;
      state.agentsLoaded = true;
      state.agentsSessions = data.sessions.filter(
        (item) => item && typeof item === 'object' && typeof item.id === 'string' && item.id
      );
      if (!state.agentsSessions.some((item) => item.id === state.agentsSelectedId)) {
        state.agentsSelectedId = null;
      }
      state.agentsOfflineLogged = false;
      setStatus(
        $('agents-message'),
        state.agentsSessions.length
          ? 'OpenCode connected — ' + state.agentsSessions.length + ' sessions.'
          : 'OpenCode connected — no sessions reported.',
        'ok'
      );
      if (manual) logActivity('Agents refreshed: ' + state.agentsSessions.length + ' sessions.', 'ok');
    } else {
      const msg = apiErrorText(data || {});
      state.agentsConnected = false;
      state.agentsLoaded = true;
      state.agentsSessions = [];
      state.agentsSelectedId = null;
      setStatus($('agents-message'), 'OpenCode is not reachable (' + msg + ').', 'warn');
      if (manual) {
        logActivity('Agents refresh failed: ' + msg, 'error');
      } else if (!state.agentsOfflineLogged) {
        logActivity('OpenCode agents offline — waiting for the local service.', 'warn');
        state.agentsOfflineLogged = true;
      }
    }
    renderAgents();
    return data;
  }

  async function sendAgentAction(body) {
    if (!body || typeof body !== 'object') {
      return {
        status: 0,
        data: { ok: false, error: 'invalid_request', message: 'Invalid agent request.' },
      };
    }
    return requestJson('/api/agents', { method: 'POST', body });
  }

  async function interruptSession(session) {
    if (!session || typeof session.id !== 'string' || !session.id) return;
    if (state.agentsInterruptBusyId) return;
    const label = truncateText(agentLabel(session), 60);
    state.agentsInterruptBusyId = session.id;
    renderAgents();
    setStatus($('agents-message'), 'Sending interrupt · ' + label + '…', 'busy');
    const result = await sendAgentAction({ action: 'interrupt', session_id: session.id });
    const data = result && result.data ? result.data : { ok: false, error: 'network_error' };
    state.agentsInterruptBusyId = null;
    if (data.ok) {
      logActivity('Agent interrupt accepted · ' + label, 'ok');
      await fetchAgents(false);
      setStatus($('agents-message'), 'Interrupt accepted · ' + label + '.', 'ok');
    } else {
      const msg = apiErrorText(data);
      setStatus($('agents-message'), 'Interrupt failed: ' + msg, 'error');
      logActivity('Agent interrupt failed · ' + label + ': ' + msg, 'error');
    }
    renderAgents();
  }

  async function sendAgentPrompt() {
    if (state.agentsPromptBusy) return;
    const inputEl = $('agents-prompt-input');
    const session = selectedAgentSession();
    if (!inputEl || !session) {
      setStatus($('agents-message'), 'Select a session before sending a prompt.', 'warn');
      return;
    }
    const text = typeof inputEl.value === 'string' ? inputEl.value.trim() : '';
    if (!text) {
      setStatus($('agents-message'), 'Prompt text must not be empty.', 'error');
      return;
    }
    if (text.length > 2000) {
      setStatus($('agents-message'), 'Prompt text must be at most 2000 characters.', 'error');
      return;
    }
    const label = truncateText(agentLabel(session), 60);
    state.agentsPromptBusy = true;
    renderAgents();
    setStatus($('agents-message'), 'Sending prompt · ' + label + '…', 'busy');
    const result = await sendAgentAction({ action: 'prompt', session_id: session.id, text });
    const data = result && result.data ? result.data : { ok: false, error: 'network_error' };
    state.agentsPromptBusy = false;
    if (data.ok) {
      if (inputEl) inputEl.value = '';
      logActivity('Prompt sent · ' + label, 'ok');
      await fetchAgents(false);
      setStatus($('agents-message'), 'Prompt sent · ' + label + '.', 'ok');
    } else {
      const msg = apiErrorText(data);
      setStatus($('agents-message'), 'Prompt failed: ' + msg, 'error');
      logActivity('Prompt failed · ' + label + ': ' + msg, 'error');
    }
    renderAgents();
  }

  // ------------------------------------------------------------------
  // Push service controls
  // ------------------------------------------------------------------

  function renderService() {
    const svc = state.service;
    const statusEl = $('service-status');
    const startBtn = $('btn-service-start');
    const stopBtn = $('btn-service-stop');
    const hint = $('service-hint');
    if (!svc) {
      if (statusEl) {
        statusEl.textContent = 'UNKNOWN';
        statusEl.className = 'badge is-stopped';
      }
      setText('service-pid', '—');
      setText('service-interval-current', '—');
      setText('service-source-current', '—');
      setText('service-managed', '—');
      if (startBtn) startBtn.disabled = state.serviceBusy;
      if (stopBtn) stopBtn.disabled = true;
      return;
    }
    const running = !!svc.running;
    const managed = !!svc.managed_by_webui;
    if (statusEl) {
      statusEl.textContent = running ? (managed ? 'RUNNING' : 'EXTERNAL') : 'STOPPED';
      statusEl.className =
        'badge ' + (running ? (managed ? 'is-run' : 'is-external') : 'is-stopped');
    }
    setText('service-pid', svc.pid != null ? String(svc.pid) : '—');
    setText(
      'service-interval-current',
      svc.interval != null ? String(svc.interval) + 's' : '—'
    );
    setText(
      'service-source-current',
      svc.source || (running && !managed ? 'external' : '—')
    );
    setText('service-managed', running ? (managed ? 'webui' : 'external') : '—');
    if (startBtn) startBtn.disabled = running || state.serviceBusy;
    if (stopBtn) stopBtn.disabled = !(running && managed) || state.serviceBusy;
    if (hint) {
      if (running && !managed) {
        hint.textContent =
          'An external push_service is running (not managed by this console). WebUI will not start a duplicate or stop an external process.';
      } else if (running && managed) {
        hint.textContent =
          'Managed by this console. Stop service ends the child process tree; the device falls back to DEMO about 15 seconds after the last heartbeat.';
      } else {
        hint.textContent =
          'WebUI manages only its own child process (pid file webui_push_service.pid). External resident services are detected and never duplicated or stopped. Stopping the service lets the device fall back to DEMO after about 15 seconds.';
      }
    }
    const logEl = $('service-log');
    if (logEl) {
      const lines = Array.isArray(svc.log_tail) ? svc.log_tail : [];
      const text = lines.length ? lines.join('\n') : 'No service log lines yet.';
      if (logEl.textContent !== text) logEl.textContent = text;
      logEl.scrollTop = logEl.scrollHeight;
    }
  }

  async function startService() {
    if (state.serviceBusy) return;
    const input = $('service-interval');
    const interval = input ? Number(input.value) : 4;
    if (!Number.isFinite(interval) || interval < 2 || interval > 12) {
      setStatus($('service-message'), 'Interval must be a number between 2 and 12 seconds.', 'error');
      logActivity('Service start blocked: interval must be 2–12 s.', 'error');
      return;
    }
    const sourceSelect = $('service-source');
    const source = sourceSelect ? sourceSelect.value : 'opencode';
    state.serviceBusy = true;
    renderService();
    setStatus($('service-message'), 'Starting push service…', 'busy');
    const { data } = await requestJson('/api/service', {
      method: 'POST',
      body: { action: 'start', interval, source },
    });
    state.serviceBusy = false;
    if (data.ok) {
      state.service = data;
      setStatus(
        $('service-message'),
        'Push service started (pid ' + (data.pid != null ? data.pid : '?') + ').',
        'ok'
      );
      logActivity(
        'Push service started (pid ' + (data.pid != null ? data.pid : '?') +
          ', interval ' + (data.interval != null ? data.interval : interval) + 's).',
        'ok'
      );
    } else {
      const msg = apiErrorText(data);
      setStatus(
        $('service-message'),
        'Start failed: ' + msg,
        data.error === 'external_service_running' ? 'warn' : 'error'
      );
      logActivity('Service start failed: ' + msg, 'error');
      await refreshService(false);
    }
    updateServicePill();
    renderService();
  }

  async function stopService() {
    if (state.serviceBusy) return;
    state.serviceBusy = true;
    renderService();
    setStatus($('service-message'), 'Stopping push service…', 'busy');
    const { data } = await requestJson('/api/service', {
      method: 'POST',
      body: { action: 'stop' },
    });
    state.serviceBusy = false;
    if (data.ok) {
      state.service = data;
      setStatus(
        $('service-message'),
        data.stopped
          ? 'Push service stopped. Device falls back to DEMO after ~15 s.'
          : 'No WebUI-managed service was running.',
        'ok'
      );
      logActivity(data.stopped ? 'Push service stopped.' : 'Service stop: nothing managed was running.', 'ok');
    } else {
      const msg = apiErrorText(data);
      setStatus($('service-message'), 'Stop failed: ' + msg, 'error');
      logActivity('Service stop failed: ' + msg, 'error');
      await refreshService(false);
    }
    updateServicePill();
    renderService();
  }

  // ------------------------------------------------------------------
  // Screenshot
  // ------------------------------------------------------------------

  function setScreenshotButton(disabled, labelText) {
    const button = $('btn-screenshot');
    const label = $('btn-screenshot-label');
    if (button) button.disabled = disabled;
    if (label) label.textContent = labelText;
    else if (button) button.textContent = labelText;
  }

  async function captureScreenshot() {
    if (state.screenshotBusy) return;
    state.screenshotBusy = true;
    setScreenshotButton(true, 'Capturing…');
    setStatus($('screenshot-status'), 'Capturing device screenshot via mosaico.py…', 'busy');
    try {
      const response = await fetch('/api/screenshot?t=' + Date.now(), {
        cache: 'no-store',
        headers: { Accept: 'image/png, application/json' },
      });
      const contentType = (response.headers.get('content-type') || '').toLowerCase();
      if (response.ok && contentType.indexOf('image/png') === 0) {
        const blob = await response.blob();
        if (state.screenshotUrl) {
          try {
            URL.revokeObjectURL(state.screenshotUrl);
          } catch (err) {
            /* ignore */
          }
        }
        state.screenshotUrl = URL.createObjectURL(blob);
        const img = $('device-shot');
        const empty = $('screenshot-empty');
        const box = $('shot-box');
        if (img) {
          img.src = state.screenshotUrl;
          img.hidden = false;
        }
        if (empty) empty.hidden = true;
        if (box) box.classList.add('has-shot');
        setStatus(
          $('screenshot-status'),
          'Captured at ' + new Date().toLocaleTimeString('en-GB', { hour12: false }) + '.',
          'ok'
        );
        logActivity('Device screenshot captured.', 'ok');
      } else {
        let data = null;
        try {
          data = await response.json();
        } catch (err) {
          data = null;
        }
        const msg = data ? apiErrorText(data) : 'HTTP ' + response.status;
        setStatus($('screenshot-status'), 'Screenshot failed: ' + msg, 'error');
        logActivity('Screenshot failed: ' + msg, 'error');
      }
    } catch (err) {
      setStatus($('screenshot-status'), 'Screenshot failed: console server unreachable.', 'error');
      logActivity('Screenshot request failed: network error.', 'error');
    } finally {
      state.screenshotBusy = false;
      setScreenshotButton(false, 'Capture screenshot');
    }
  }

  // ------------------------------------------------------------------
  // Preferences form
  // ------------------------------------------------------------------

  function setSegmented(group, value) {
    const target = Number(value);
    document.querySelectorAll('.seg-btn[data-pref-group="' + group + '"]').forEach((btn) => {
      const active = Number(btn.dataset.value) === target;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
  }

  function readSegmented(group) {
    const active = document.querySelector(
      '.seg-btn.is-active[data-pref-group="' + group + '"]'
    );
    return active ? Number(active.dataset.value) : 0;
  }

  function updateRangeFill(input) {
    if (!input) return;
    const min = Number(input.min);
    const max = Number(input.max);
    const value = Number(input.value);
    if (!Number.isFinite(min) || !Number.isFinite(max) || !Number.isFinite(value) || max <= min) {
      return;
    }
    const pct = Math.max(0, Math.min(100, ((value - min) / (max - min)) * 100));
    input.style.setProperty('--range-fill', pct.toFixed(1) + '%');
  }

  function setRangeValue(id, outId, value) {
    const input = $(id);
    if (input) {
      input.value = String(value);
      updateRangeFill(input);
    }
    const out = $(outId);
    if (out) out.textContent = String(value) + '%';
  }

  function readNumber(id, fallback) {
    const el = $(id);
    if (!el) return fallback;
    const value = Number(el.value);
    return Number.isFinite(value) ? value : fallback;
  }

  function prefsToForm(prefs) {
    Object.keys(BOOL_CONTROLS).forEach((id) => {
      const el = $(id);
      if (el) el.checked = !!prefs[BOOL_CONTROLS[id]];
    });
    setRangeValue('pref-brightness', 'pref-brightness-val', prefs.brightness);
    setRangeValue('pref-volume', 'pref-volume-val', prefs.sound_volume);
    setSegmented('lang', prefs.lang);
    setSegmented('sound_tone', prefs.sound_tone);
    setSegmented('haptics_strength', prefs.haptics_strength);
    setSegmented('accent_theme', prefs.accent_theme);
    setSegmented('default_lens', prefs.default_lens);
  }

  function readPrefsForm() {
    const form = {};
    Object.keys(BOOL_CONTROLS).forEach((id) => {
      const el = $(id);
      form[BOOL_CONTROLS[id]] = !!(el && el.checked);
    });
    form.lang = readSegmented('lang');
    form.brightness = readNumber('pref-brightness', DEFAULT_PREFS.brightness);
    form.sound_volume = readNumber('pref-volume', DEFAULT_PREFS.sound_volume);
    form.sound_tone = readSegmented('sound_tone');
    form.haptics_strength = readSegmented('haptics_strength');
    form.accent_theme = readSegmented('accent_theme');
    form.default_lens = readSegmented('default_lens');
    return {
      lang: form.lang,
      large_type: form.large_type,
      reduce_motion: form.reduce_motion,
      aod_enabled: form.aod_enabled,
      brightness: form.brightness,
      sound_on: form.sound_on,
      sound_volume: form.sound_volume,
      sound_tone: form.sound_tone,
      adaptive_chime: form.adaptive_chime,
      haptics_on: form.haptics_on,
      haptics_strength: form.haptics_strength,
      dnd: form.dnd,
      face_dnd: form.face_dnd,
      accent_theme: form.accent_theme,
      show_30d: form.show_30d,
      default_lens: form.default_lens,
    };
  }

  function updatePrefsSummary(prefs) {
    const accentName =
      typeof prefs.accent_name === 'string' && prefs.accent_name
        ? prefs.accent_name
        : (ACCENTS[prefs.accent_theme] || ACCENTS[0]).name;
    const lens = LENS_LABELS[prefs.default_lens] || '5H';
    const summary = panelZh()
      ? '设备：强调色 ' + accentName +
        ' · 30D ' + (prefs.show_30d ? '开' : '关') +
        ' · 默认 ' + lens +
        ' · 亮度 ' + prefs.brightness + '%' +
        ' · 音量 ' + prefs.sound_volume + '%' +
        ' · 设备语言 ' + (prefs.lang === 1 ? '中文' : 'EN')
      : 'Device: accent ' + accentName +
        ' · 30D ' + (prefs.show_30d ? 'ON' : 'OFF') +
        ' · default ' + lens +
        ' · brightness ' + prefs.brightness + '%' +
        ' · volume ' + prefs.sound_volume + '%' +
        ' · ' + (prefs.lang === 1 ? '中文' : 'EN');
    setText('prefs-current', summary);
  }

  function syncFormDerived() {
    const prefs = readPrefsForm();
    state.formPrefs = prefs;
    applyPanelLanguage(prefs.lang);
    state.show30d = !!prefs.show_30d;
    applyAccentTheme(prefs.accent_theme);
    document.body.classList.toggle('reduce-motion', !!prefs.reduce_motion);
    if (!state.show30d && state.previewLens === 2) state.previewLens = 0;
    const remote30 = $('remote-lens-30d');
    if (remote30) remote30.disabled = !state.show30d;
    if (state.prefsLoaded) updatePrefsSummary(state.prefs || prefs);
    renderPreview();
    renderWindows();
    if (state.prefsLoaded && !state.applying) {
      setStatus($('prefs-status'), panelText(
        'Unsaved changes — preview updated; press Apply to send.',
        '未应用更改 — 预览已更新；点击“应用”发送。'
      ), 'warn');
    }
  }

  function applyPrefsToUI(prefs, options = {}) {
    const merged = { ...DEFAULT_PREFS, ...prefs };
    prefsToForm(merged);
    state.formPrefs = { ...merged };
    applyPanelLanguage(merged.lang);
    state.show30d = !!merged.show_30d;
    applyAccentTheme(Number(merged.accent_theme) || 0);
    document.body.classList.toggle('reduce-motion', !!merged.reduce_motion);
    if (!state.show30d && state.previewLens === 2) state.previewLens = 0;
    const remote30 = $('remote-lens-30d');
    if (remote30) remote30.disabled = !state.show30d;
    if (options.devicePrefs !== false) {
      state.prefs = { ...merged };
      state.prefsLoaded = true;
      updatePrefsSummary(merged);
    }
    renderPreview();
    renderWindows();
  }

  async function loadPrefs(manual) {
    if (manual) setStatus($('prefs-status'), panelText('Reloading device preferences…', '正在重新读取设备偏好…'), 'busy');
    const { data } = await requestJson('/api/prefs');
    if (data.ok && data.prefs && typeof data.prefs === 'object') {
      applyPrefsToUI(data.prefs, { devicePrefs: true });
      setStatus($('prefs-status'), panelText(
        'Loaded device preferences (AVC1 · 0x2001/3).',
        '已读取设备偏好（AVC1 · 0x2001/3）。'
      ), 'ok');
      if (manual) logActivity(panelText('Preferences reloaded from device.', '已从设备重新读取偏好。'), 'ok');
    } else {
      const msg = apiErrorText(data);
      setStatus($('prefs-status'), panelText('Device prefs unavailable: ', '设备偏好不可用：') + msg, 'error');
      if (manual) {
        logActivity(panelText('Reload prefs failed: ', '重新读取偏好失败：') + msg, 'error');
      } else if (!state.prefsLoaded) {
        logActivity(panelText(
          'Device prefs unavailable — form keeps local defaults until Apply/Reload.',
          '设备偏好不可用 — 表单在应用 / 重新读取前保留本地默认值。'
        ), 'warn');
      }
    }
    return data;
  }

  async function applyPrefs() {
    if (state.applying) return;
    state.applying = true;
    const button = $('btn-apply-prefs');
    if (button) button.disabled = true;
    const body = readPrefsForm();
    setStatus($('prefs-status'), panelText(
      'Applying preferences via RPC 0x2001/2…',
      '正在通过 RPC 0x2001/2 应用偏好…'
    ), 'busy');
    const { data } = await requestJson('/api/prefs', { method: 'POST', body });
    state.applying = false;
    if (button) button.disabled = false;
    if (data.ok && data.prefs && typeof data.prefs === 'object') {
      applyPrefsToUI(data.prefs, { devicePrefs: true });
      const accentName = data.prefs.accent_name || (ACCENTS[data.prefs.accent_theme] || ACCENTS[0]).name;
      setStatus($('prefs-status'), panelText(
        'Applied — device accepted accent ' + accentName + '.',
        '已应用 — 设备已接受强调色 ' + accentName + '。'
      ), 'ok');
      logActivity(panelText(
        'Preferences applied (device status 0x00).',
        '偏好已应用（设备状态 0x00）。'
      ), 'ok');
      /* Show the real device settings effect in the capture card shortly
       * after the main loop applies the config and redraws. */
      window.setTimeout(() => {
        if (!state.screenshotBusy) captureScreenshot();
      }, 350);
    } else {
      const msg = apiErrorText(data);
      setStatus($('prefs-status'), panelText('Apply failed: ', '应用失败：') + msg, 'error');
      logActivity(panelText('Apply prefs failed: ', '应用偏好失败：') + msg, 'error');
    }
  }

  function applyPreset(name) {
    const preset = PRESETS[name];
    if (!preset) return;
    const merged = { ...readPrefsForm(), ...preset };
    applyPrefsToUI(merged, { devicePrefs: false });
    const labelsZh = { focus: '专注', showcase: '展示', night: '夜间' };
    const label = panelZh()
      ? (labelsZh[name] || name)
      : (name.charAt(0).toUpperCase() + name.slice(1));
    setStatus($('prefs-status'), panelText(
      'Preset ' + label + ' loaded into the form — press Apply to send.',
      '预设“' + label + '”已载入表单 — 按“应用”发送。'
    ), 'warn');
    logActivity(panelText(
      'Preset ' + label + ' loaded (not yet sent).',
      '预设“' + label + '”已载入（尚未发送）。'
    ), 'info');
  }

  function resetDefaults() {
    applyPrefsToUI({ ...DEFAULT_PREFS }, { devicePrefs: false });
    setStatus($('prefs-status'), panelText(
      'Defaults loaded into the form — press Apply to send.',
      '默认值已载入表单 — 按“应用”发送。'
    ), 'warn');
    logActivity(panelText(
      'Defaults loaded into form (not yet sent).',
      '默认值已载入表单（尚未发送）。'
    ), 'info');
  }

  // ------------------------------------------------------------------
  // Remote control
  // ------------------------------------------------------------------

  async function sendRemote(body, label) {
    setStatus($('remote-status'), 'Sending ' + label + '…', 'busy');
    logActivity('Remote → ' + label, 'busy');
    const { data } = await requestJson('/api/remote', { method: 'POST', body });
    if (data.ok && data.accepted) {
      setStatus($('remote-status'), label + ' accepted (0x00).', 'ok');
      logActivity('Remote ' + label + ' accepted.', 'ok');
    } else {
      const msg = apiErrorText(data);
      setStatus($('remote-status'), label + ' failed: ' + msg, 'error');
      logActivity('Remote ' + label + ' failed: ' + msg, 'error');
    }
  }

  function remoteLabel(button) {
    const kind = button.dataset.remoteKind;
    if (kind === 'lens') {
      const lens = Number(button.dataset.lens);
      return 'lens ' + (LENS_LABELS[lens] || String(lens));
    }
    const screen = button.dataset.screen;
    if (screen === 'detail') {
      const tab = Number(button.dataset.tab);
      const tabs = ['PULSE', 'LEDGER', 'LOG'];
      return 'detail ' + (tabs[tab] || String(tab));
    }
    return 'screen ' + String(screen || '?');
  }

  function remoteBody(button) {
    const kind = button.dataset.remoteKind;
    if (kind === 'lens') {
      return { action: 'lens', lens: Number(button.dataset.lens) };
    }
    const screen = button.dataset.screen;
    if (screen === 'detail') {
      return { action: 'screen', screen: 'detail', tab: Number(button.dataset.tab) };
    }
    return { action: 'screen', screen };
  }

  // ------------------------------------------------------------------
  // Event wiring
  // ------------------------------------------------------------------

  function bindStepper(inputId, outId, decId, incId, onChange) {
    const input = $(inputId);
    if (!input) return;
    const step = Number(input.step) || 1;
    const min = Number(input.min);
    const max = Number(input.max);
    const updateOutput = () => {
      const out = $(outId);
      if (out) out.textContent = input.value + '%';
      updateRangeFill(input);
      if (onChange) onChange();
    };
    const change = (direction) => {
      const current = Number(input.value);
      if (!Number.isFinite(current)) return;
      const next = Math.max(min, Math.min(max, current + direction * step));
      input.value = String(next);
      updateOutput();
    };
    input.addEventListener('input', updateOutput);
    input.addEventListener('change', updateOutput);
    const dec = $(decId);
    const inc = $(incId);
    if (dec) dec.addEventListener('click', () => change(-1));
    if (inc) inc.addEventListener('click', () => change(1));
    updateRangeFill(input);
  }

  function setupListeners() {
    document.querySelectorAll('[data-preview-lens]').forEach((button) => {
      button.addEventListener('click', () => {
        const lens = Number(button.dataset.previewLens);
        if (lens === 2 && !state.show30d) return;
        state.previewLens = lens;
        renderPreview();
        renderWindows();
      });
    });

    const refreshSnapshotBtn = $('btn-refresh-snapshot');
    if (refreshSnapshotBtn) {
      refreshSnapshotBtn.addEventListener('click', () => {
        refreshSnapshot(true);
      });
    }
    const deviceBtn = $('btn-device-refresh');
    if (deviceBtn) {
      deviceBtn.addEventListener('click', () => {
        refreshDevice(true);
      });
    }
    const screenshotBtn = $('btn-screenshot');
    if (screenshotBtn) {
      screenshotBtn.addEventListener('click', captureScreenshot);
    }

    const agentsRefreshBtn = $('agents-refresh');
    if (agentsRefreshBtn) {
      agentsRefreshBtn.addEventListener('click', () => fetchAgents(true));
    }
    const agentsSendBtn = $('agents-prompt-send');
    if (agentsSendBtn) {
      agentsSendBtn.addEventListener('click', sendAgentPrompt);
    }
    const agentsPromptInput = $('agents-prompt-input');
    if (agentsPromptInput) {
      agentsPromptInput.addEventListener('keydown', (event) => {
        if (event.key === 'Enter') {
          event.preventDefault();
          sendAgentPrompt();
        }
      });
    }

    document.querySelectorAll('[data-remote-kind]').forEach((button) => {
      button.addEventListener('click', () => {
        if (button.disabled) return;
        sendRemote(remoteBody(button), remoteLabel(button));
      });
    });

    const startBtn = $('btn-service-start');
    if (startBtn) startBtn.addEventListener('click', startService);
    const stopBtn = $('btn-service-stop');
    if (stopBtn) stopBtn.addEventListener('click', stopService);

    const form = $('prefs-form');
    if (form) {
      form.addEventListener('submit', (event) => event.preventDefault());
    }
    Object.keys(BOOL_CONTROLS).forEach((id) => {
      const input = $(id);
      if (input) input.addEventListener('change', syncFormDerived);
    });
    bindStepper('pref-brightness', 'pref-brightness-val', 'pref-brightness-dec', 'pref-brightness-inc', syncFormDerived);
    bindStepper('pref-volume', 'pref-volume-val', 'pref-volume-dec', 'pref-volume-inc', syncFormDerived);

    document.querySelectorAll('.seg-btn[data-pref-group]').forEach((button) => {
      button.addEventListener('click', () => {
        const group = button.dataset.prefGroup;
        setSegmented(group, button.dataset.value);
        syncFormDerived();
      });
    });

    const applyBtn = $('btn-apply-prefs');
    if (applyBtn) applyBtn.addEventListener('click', applyPrefs);
    const reloadBtn = $('btn-reload-prefs');
    if (reloadBtn) reloadBtn.addEventListener('click', () => loadPrefs(true));
    const resetBtn = $('btn-reset-defaults');
    if (resetBtn) resetBtn.addEventListener('click', resetDefaults);
    const presetFocus = $('btn-preset-focus');
    if (presetFocus) presetFocus.addEventListener('click', () => applyPreset('focus'));
    const presetShowcase = $('btn-preset-showcase');
    if (presetShowcase) presetShowcase.addEventListener('click', () => applyPreset('showcase'));
    const presetNight = $('btn-preset-night');
    if (presetNight) presetNight.addEventListener('click', () => applyPreset('night'));
  }

  // ------------------------------------------------------------------
  // Polling + boot
  // ------------------------------------------------------------------

  function schedulePoll() {
    if (state.pollTimer) clearTimeout(state.pollTimer);
    const delay = document.hidden ? 15000 : 4000;
    state.pollTimer = setTimeout(pollOnce, delay);
  }

  async function pollOnce() {
    state.pollTimer = null;
    await Promise.allSettled([
      refreshSnapshot(false),
      refreshService(false),
      fetchAgents(false),
    ]);
    schedulePoll();
  }

  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) {
      refreshSnapshot(false);
      refreshService(false);
      fetchAgents(false);
    }
    schedulePoll();
  });

  function boot() {
    setupTicks();
    setupListeners();
    applyAccentTheme(0);
    renderPreview();
    renderWindows();
    renderService();
    renderAgents();
    updateDevicePill();
    updateSnapshotPill();
    updateServicePill();
    logActivity('Console ready — loading snapshot, device and preferences.', 'info');

    Promise.allSettled([
      refreshHealth(),
      refreshDevice(false),
      refreshSnapshot(false),
      refreshService(false),
      fetchAgents(false),
      loadPrefs(false),
    ]).then(() => {
      schedulePoll();
    });

    state.clockTimer = setInterval(() => {
      updateSnapshotPill();
      if (state.snapshotOk) {
        renderPreview();
        renderWindows();
      }
    }, 1000);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
