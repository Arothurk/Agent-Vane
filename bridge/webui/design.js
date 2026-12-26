/* Token Dial Design Study — offline canvas visualizations.
 * Design simulation matching firmware v2.6 (no network, no storage, no dependencies).
 */
(() => {
  'use strict';

  const THEMES = [
    { name: 'SIGNAL', hex: '#C7FF3A', ink: '#0C1006' },
    { name: 'CYAN', hex: '#4DE8FF', ink: '#031216' },
    { name: 'AMBER', hex: '#FFC400', ink: '#1A1300' },
    { name: 'VIOLET', hex: '#B08CFF', ink: '#110A1E' },
    { name: 'CORAL', hex: '#FF6E64', ink: '#1C0807' },
  ];

  const C = {
    void: '#000000',
    bone: '#F0EEE4',
    ash: '#8A8F98',
    ash2: '#AAB0B8',
    dimBone: '#84837D',
    track: '#2A2E35',
    signal: '#C7FF3A',
    caution: '#FFC400',
    critical: '#FF6A00',
    over: '#FF2E4C',
    sync: '#4DE8FF',
    bevelLight: '#30353D',
    bevelDeep: '#14171B',
    tickMinor: '#454C56',
    tickMajor: '#6B737D',
    hairline: '#272B32',
  };

  const AV = { CX: 240, CY: 230, RING_R: 150, RING_W: 20, START: 120, SWEEP: 300 };

  const BOOT = {
    bootEnd: 30,
    handoffEnd: 34,
    reduceEnd: 12,
    reduceHoldEnd: 16,
    tickMs: 1000 / 30,
  };

  const SHIFT_PHASES = [
    [0, 0],
    [2, 0],
    [2, 2],
    [0, 2],
  ];

  const HANDOFF_NOTES = {
    live: 'LIVE：交接后顶栏点亮 ● LIVE 与真实读数；启动期间不提前显示任何数据。',
    stale: 'STALE：NVS 保留快照在 tick 1 已加载；交接后显示 ◌ STALE 与 `~` 读数，不误显示 DEMO。',
    demo: 'DEMO：从未收到 LIVE 快照；启动期间不冒充在线，交接后明确标记 ● DEMO 与样例值。',
  };

  const MONO = '"Cascadia Mono","Consolas","Microsoft YaHei","PingFang SC",monospace';
  const DISPLAY = '"Bahnschrift","DIN Alternate","Arial Narrow","Segoe UI",sans-serif';
  const CJK = '"Microsoft YaHei","PingFang SC","Noto Sans SC","Segoe UI",sans-serif';

  const state = {
    tab: 'boot',
    theme: 0,
    boot: {
      tick: 0,
      playing: true,
      loop: true,
      reduce: false,
      handoff: 'live',
      accum: 0,
      hold: 0,
      lastTs: 0,
    },
    stand: {
      mode: 'full',
      status: 'live',
      staleAge: 720,
      minute: 20 * 60 + 25,
      dnd: true,
      show30: true,
      shift: 0,
    },
  };

  const $ = (id) => document.getElementById(id);
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const clamp01 = (v) => clamp(v, 0, 1);

  function easeOutCubic(t) {
    const x = clamp01(t);
    return 1 - Math.pow(1 - x, 3);
  }

  function easeInOutCubic(t) {
    const x = clamp01(t);
    return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  }

  function hexToRgb(hex) {
    const n = parseInt(hex.slice(1), 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }

  function rgba(hex, alpha) {
    const c = hexToRgb(hex);
    return 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + alpha + ')';
  }

  function mixHex(a, b, t) {
    const ca = hexToRgb(a);
    const cb = hexToRgb(b);
    const x = clamp01(t);
    const c = ca.map((v, i) => Math.round(v + (cb[i] - v) * x));
    return 'rgb(' + c[0] + ',' + c[1] + ',' + c[2] + ')';
  }

  const accentHex = () => THEMES[state.theme].hex;

  function polar(cx, cy, radius, deg) {
    const rad = (deg * Math.PI) / 180;
    return [cx + Math.cos(rad) * radius, cy + Math.sin(rad) * radius];
  }

  function setFont(ctx, size, weight, family) {
    ctx.font = weight + ' ' + size + 'px ' + family;
  }

  function textWidth(ctx, text, opt) {
    const size = opt.size || 12;
    const weight = opt.weight || 600;
    const family = opt.family || MONO;
    const tracking = opt.tracking || 0;
    ctx.save();
    setFont(ctx, size, weight, family);
    const chars = Array.from(String(text));
    let w = 0;
    for (let i = 0; i < chars.length; i += 1) {
      w += ctx.measureText(chars[i]).width;
      if (i < chars.length - 1) w += tracking;
    }
    ctx.restore();
    return w;
  }

  function drawText(ctx, text, x, baseline, opt) {
    if (text === null || text === undefined || text === '') return;
    const o = opt || {};
    const size = o.size || 12;
    const weight = o.weight || 600;
    const family = o.family || MONO;
    const color = o.color || C.bone;
    const align = o.align || 'left';
    const tracking = o.tracking || 0;
    const alpha = o.alpha === undefined ? 1 : o.alpha;
    if (alpha <= 0) return;
    const str = String(text);
    const chars = Array.from(str);
    ctx.save();
    setFont(ctx, size, weight, family);
    ctx.fillStyle = color;
    ctx.globalAlpha = ctx.globalAlpha * alpha;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'alphabetic';
    let total = 0;
    const widths = [];
    for (let i = 0; i < chars.length; i += 1) {
      const w = ctx.measureText(chars[i]).width;
      widths.push(w);
      total += w;
      if (i < chars.length - 1) total += tracking;
    }
    let cx = align === 'center' ? x - total / 2 : align === 'right' ? x - total : x;
    for (let i = 0; i < chars.length; i += 1) {
      ctx.fillText(chars[i], cx, baseline);
      cx += widths[i] + tracking;
    }
    ctx.restore();
  }

  function drawSegmentsCentered(ctx, segments, centerX, baseline, baseOpt) {
    const widths = segments.map((seg) => textWidth(ctx, seg.text, {
      size: seg.size || baseOpt.size,
      weight: seg.weight || baseOpt.weight,
      family: seg.family || baseOpt.family,
      tracking: seg.tracking === undefined ? baseOpt.tracking : seg.tracking,
    }));
    const total = widths.reduce((a, b) => a + b, 0);
    let x = centerX - total / 2;
    segments.forEach((seg, i) => {
      drawText(ctx, seg.text, x, baseline, {
        size: seg.size || baseOpt.size,
        weight: seg.weight || baseOpt.weight,
        family: seg.family || baseOpt.family,
        color: seg.color || baseOpt.color,
        tracking: seg.tracking === undefined ? baseOpt.tracking : seg.tracking,
        alpha: seg.alpha === undefined ? 1 : seg.alpha,
      });
      x += widths[i];
    });
    return total;
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    const rr = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  }

  function strokeArc(ctx, cx, cy, r, startDeg, sweepDeg, width, color, cap, alpha, dash) {
    if (sweepDeg <= 0) return;
    ctx.save();
    if (alpha !== undefined) ctx.globalAlpha = ctx.globalAlpha * alpha;
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineCap = cap || 'butt';
    if (dash) ctx.setLineDash(dash);
    ctx.beginPath();
    ctx.arc(cx, cy, r, (startDeg * Math.PI) / 180,
            ((startDeg + sweepDeg) * Math.PI) / 180, false);
    ctx.stroke();
    ctx.restore();
  }

  function drawTrack(ctx, startDeg, sweepDeg) {
    if (sweepDeg <= 0) return;
    strokeArc(ctx, AV.CX, AV.CY, AV.RING_R, startDeg, sweepDeg,
              AV.RING_W, 'rgb(37,40,47)', 'butt');
    strokeArc(ctx, AV.CX, AV.CY, AV.RING_R + AV.RING_W / 2 - 1.5, startDeg,
              sweepDeg, 2.6, C.bevelLight, 'butt');
    strokeArc(ctx, AV.CX, AV.CY, AV.RING_R - AV.RING_W / 2 + 2.8, startDeg,
              sweepDeg, 3.8, 'rgb(24,27,31)', 'butt');
    strokeArc(ctx, AV.CX, AV.CY, AV.RING_R - AV.RING_W / 2 + 0.8, startDeg,
              sweepDeg, 1.2, C.bevelDeep, 'butt');
  }

  function buildTicks() {
    const list = [];
    const outer = AV.RING_R + AV.RING_W / 2;
    const relOf = (deg) => ((deg - AV.START) % 360 + 360) % 360;
    for (let hd = 15; hd < 720; hd += 15) {
      const deg = hd * 0.5;
      if (deg > 60 && deg < 120) continue;
      const rel = relOf(deg);
      if (rel > 300.001) continue;
      list.push({
        deg,
        rel,
        r0: outer + 5.2,
        r1: outer + 8.8,
        width: 1.2,
        color: '#30353C',
        cross: crossTickFor(rel),
      });
    }
    for (let deg = 0; deg < 360; deg += 15) {
      if (deg > 60 && deg < 120) continue;
      const rel = relOf(deg);
      if (rel > 300.001) continue;
      const major = deg === 0 || deg === 180 || deg === 270;
      const mid = !major && deg % 90 === 45;
      let r0;
      let r1;
      let width;
      let color;
      if (major) {
        r0 = outer + 1.8;
        r1 = outer + 15.0;
        width = 2.4;
        color = C.tickMajor;
      } else if (mid) {
        r0 = outer + 2.6;
        r1 = outer + 13.2;
        width = 2.0;
        color = '#5C636D';
      } else {
        r0 = outer + 4.0;
        r1 = outer + 12.0;
        width = 1.6;
        color = C.tickMinor;
      }
      list.push({ deg, rel, r0, r1, width, color,
                  cross: crossTickFor(rel) });
    }
    return list;
  }

  function crossTickFor(rel) {
    for (let p = 2; p <= 12; p += 1) {
      const wipe = AV.SWEEP * easeOutCubic(clamp01((p - 2) / 10));
      if (wipe >= rel - 0.001) return p;
    }
    return 12;
  }

  const TICKS = buildTicks();

  function tickAlphaAt(tick, item) {
    if (tick >= 12) return 1;
    if (tick < item.cross) return 0;
    return Math.min(1, 0.5 + (tick - item.cross) * 0.5);
  }

  function drawTicks(ctx, tick, animateReveal) {
    ctx.save();
    ctx.lineCap = 'butt';
    for (let i = 0; i < TICKS.length; i += 1) {
      const t = TICKS[i];
      const a = animateReveal ? tickAlphaAt(tick, t) : 1;
      if (a <= 0) continue;
      const p0 = polar(AV.CX, AV.CY, t.r0, t.deg);
      const p1 = polar(AV.CX, AV.CY, t.r1, t.deg);
      ctx.globalAlpha = a;
      ctx.strokeStyle = t.color;
      ctx.lineWidth = t.width;
      ctx.beginPath();
      ctx.moveTo(p0[0], p0[1]);
      ctx.lineTo(p1[0], p1[1]);
      ctx.stroke();
    }
    ctx.restore();
  }

  function beginFrame(ctx) {
    ctx.setTransform(2, 0, 0, 2, 0, 0);
    ctx.globalAlpha = 1;
    ctx.setLineDash([]);
    ctx.clearRect(0, 0, 480, 480);
    ctx.fillStyle = C.void;
    ctx.fillRect(0, 0, 480, 480);
  }

  function drawBootTopBar(ctx) {
    drawText(ctx, 'TOKEN DIAL // 01', 40, 58, {
      size: 16,
      weight: 600,
      family: MONO,
      color: C.bone,
      tracking: 1,
    });
  }

  function nameplateFontSize(ctx) {
    const opts = [48, 40, 36];
    for (let i = 0; i < opts.length; i += 1) {
      const w = textWidth(ctx, 'TOKEN DIAL', {
        size: opts[i], weight: 700, family: DISPLAY, tracking: 2,
      });
      if (w <= 224 || i === opts.length - 1) return opts[i];
    }
    return 36;
  }

  function drawNameplate(ctx, mainAlpha, yOffset, subAlpha) {
    if (mainAlpha > 0.001) {
      const size = nameplateFontSize(ctx);
      drawText(ctx, 'TOKEN DIAL', 240, 233 + yOffset, {
        size,
        weight: 700,
        family: DISPLAY,
        color: C.bone,
        align: 'center',
        tracking: 2,
        alpha: mainAlpha,
      });
      ctx.save();
      ctx.globalAlpha = mainAlpha * 0.78;
      ctx.strokeStyle = C.hairline;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(212, 267);
      ctx.lineTo(268, 267);
      ctx.stroke();
      ctx.restore();
    }
    if (subAlpha > 0.001) {
      drawText(ctx, 'QUOTA COMPASS', 240, 257, {
        size: 12,
        weight: 500,
        family: MONO,
        color: C.ash,
        align: 'center',
        tracking: 2,
        alpha: subAlpha,
      });
    }
  }

  function drawBootPlate(ctx) {
    drawBootTopBar(ctx);
    drawTrack(ctx, AV.START, AV.SWEEP);
    drawTicks(ctx, 12, false);
    drawNameplate(ctx, 1, 0, 1);
    ctx.save();
    ctx.fillStyle = accentHex();
    roundRectPath(ctx, 212, 267.5, 56, 2.4, 1.2);
    ctx.fill();
    ctx.restore();
  }

  function drawProbe(ctx, angle, alpha, trailDeg, accent) {
    if (alpha <= 0.001) return;
    ctx.save();
    ctx.globalAlpha = 1;
    if (trailDeg > 0.01) {
      strokeArc(ctx, AV.CX, AV.CY, AV.RING_R, angle, trailDeg, AV.RING_W,
                accent, 'butt', alpha * (70 / 255));
      const inner = Math.min(6, trailDeg * 0.45);
      strokeArc(ctx, AV.CX, AV.CY, AV.RING_R, angle, inner, AV.RING_W,
                accent, 'butt', alpha * (130 / 255));
    }
    const pos = polar(AV.CX, AV.CY, AV.RING_R, angle);
    ctx.globalAlpha = alpha;
    const grad = ctx.createRadialGradient(pos[0], pos[1], 10.5, pos[0], pos[1], 28);
    grad.addColorStop(0, rgba(accent, 0.25));
    grad.addColorStop(1, rgba(accent, 0));
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(pos[0], pos[1], 28, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = accent;
    ctx.beginPath();
    ctx.arc(pos[0], pos[1], 10.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = mixHex(accent, C.bone, 0.42);
    ctx.beginPath();
    ctx.arc(pos[0], pos[1], 3.9, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = mixHex(accent, C.bone, 0.88);
    ctx.beginPath();
    ctx.arc(pos[0] - 1.7, pos[1] - 1.7, 1.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  function renderBoot() {
    const canvas = $('boot-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const reduce = state.boot.reduce;
    const maxTick = reduce ? BOOT.reduceHoldEnd : BOOT.handoffEnd;
    const tick = clamp(state.boot.tick, 0, maxTick);
    beginFrame(ctx);

    if (reduce) {
      if (tick < BOOT.reduceEnd) {
        drawBootPlate(ctx);
      } else {
        drawMainScreen(ctx, state.boot.handoff);
      }
      return;
    }

    if (tick >= BOOT.bootEnd) {
      drawMainScreen(ctx, state.boot.handoff);
      if (tick < BOOT.handoffEnd) {
        const a = 1 - (tick - BOOT.bootEnd) / (BOOT.handoffEnd - BOOT.bootEnd);
        if (a > 0) {
          ctx.fillStyle = 'rgba(0,0,0,' + a.toFixed(4) + ')';
          ctx.fillRect(0, 0, 480, 480);
        }
      }
      return;
    }

    drawBootTopBar(ctx);
    const trackSweep = AV.SWEEP * easeOutCubic(clamp01(tick / 9));
    drawTrack(ctx, AV.START, trackSweep);
    if (tick >= 2) drawTicks(ctx, tick, true);

    const mainIn = easeOutCubic(clamp01((tick - 5) / 5));
    const subIn = easeOutCubic(clamp01((tick - 7) / 5));
    const out = tick <= 27 ? 1 : clamp01((30 - tick) / 3);
    drawNameplate(ctx, mainIn * out, (1 - mainIn) * 6, subIn * out);

    if (tick >= 6) {
      let angle = 420;
      if (tick > 8) {
        angle = 420 - 300 * easeInOutCubic(clamp01((tick - 8) / 18));
      }
      if (tick >= 26) angle = 120;
      let pAlpha = 1;
      if (tick < 8) pAlpha = clamp01((tick - 6) / 2);
      if (tick > 26) pAlpha = clamp01((30 - tick) / 3);
      let trail = 0;
      if (tick > 8) {
        if (tick < 26) {
          trail = Math.min(18, Math.max(0, 420 - angle));
        } else {
          trail = 18 * clamp01((30 - tick) / 3);
        }
      }
      drawProbe(ctx, angle, pAlpha, trail, accentHex());
    }
  }

  /* ---- Simplified MAIN handoff view (concept simulation) ---- */

  function drawMainCap(ctx, angle, color) {
    const pos = polar(AV.CX, AV.CY, AV.RING_R, angle);
    ctx.save();
    const grad = ctx.createRadialGradient(pos[0], pos[1], 10, pos[0], pos[1], 28);
    grad.addColorStop(0, rgba(color, 0.22));
    grad.addColorStop(1, rgba(color, 0));
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(pos[0], pos[1], 28, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(pos[0], pos[1], 10.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = mixHex(color, C.bone, 0.42);
    ctx.beginPath();
    ctx.arc(pos[0], pos[1], 3.9, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = mixHex(color, C.bone, 0.88);
    ctx.beginPath();
    ctx.arc(pos[0] - 1.7, pos[1] - 1.7, 1.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  function drawHero(ctx, numText, suffix, color) {
    const numSize = 104;
    const pctSize = 48;
    ctx.save();
    setFont(ctx, numSize, 700, DISPLAY);
    const numW = ctx.measureText(numText).width;
    setFont(ctx, pctSize, 600, DISPLAY);
    const pctW = ctx.measureText(suffix).width;
    const gap = 7;
    const total = numW + gap + pctW;
    let x = AV.CX - total / 2;
    ctx.fillStyle = color;
    ctx.textBaseline = 'alphabetic';
    ctx.textAlign = 'left';
    setFont(ctx, numSize, 700, DISPLAY);
    ctx.fillText(numText, x, 204);
    x += numW + gap;
    setFont(ctx, pctSize, 600, DISPLAY);
    ctx.fillText(suffix, x, 204);
    ctx.restore();
  }

  function drawMainScreen(ctx, handoff) {
    const accent = accentHex();
    drawTopbarMain(ctx, handoff);
    drawTrack(ctx, AV.START, AV.SWEEP);
    drawTicks(ctx, 12, false);

    const stale = handoff === 'stale';
    const demo = handoff === 'demo';
    const arcColor = stale ? C.dimBone : (demo ? C.sync : C.bone);
    const pct = 68;
    const sweep = (pct / 100) * AV.SWEEP;
    ctx.save();
    if (stale) {
      strokeArc(ctx, AV.CX, AV.CY, AV.RING_R, AV.START, sweep, 9,
                C.dimBone, 'butt', 0.9, [3, 9]);
    } else if (demo) {
      strokeArc(ctx, AV.CX, AV.CY, AV.RING_R, AV.START, sweep, AV.RING_W,
                C.track, 'butt');
      strokeArc(ctx, AV.CX, AV.CY, AV.RING_R, AV.START, sweep, 9,
                C.sync, 'butt', 0.75, [10, 8]);
    } else {
      strokeArc(ctx, AV.CX, AV.CY, AV.RING_R, AV.START, sweep, AV.RING_W,
                arcColor, 'butt');
    }
    ctx.restore();
    if (!stale) {
      drawMainCap(ctx, AV.START + sweep, demo ? C.sync : accent);
    }

    drawText(ctx, 'CLAUDE CODE · 5H', AV.CX, 112, {
      size: 15,
      weight: 600,
      family: MONO,
      color: '#B4B5AF',
      align: 'center',
      tracking: 1,
    });
    /* lens dots */
    const dotY = 133;
    const xs = [AV.CX - 9, AV.CX, AV.CX + 9];
    for (let i = 0; i < 3; i += 1) {
      if (i === 0) {
        ctx.save();
        ctx.fillStyle = accent;
        roundRectPath(ctx, xs[i] - 4, dotY - 1.5, 8, 3, 1.5);
        ctx.fill();
        ctx.restore();
      } else {
        ctx.save();
        ctx.fillStyle = '#4B5360';
        ctx.beginPath();
        ctx.arc(xs[i], dotY, 2, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
    }

    drawHero(ctx, stale ? '~68' : '68', '%', stale ? C.dimBone : C.bone);

    drawText(ctx, 'LEFT · 剩余', AV.CX, 238, {
      size: 15,
      weight: 500,
      family: CJK,
      color: C.ash,
      align: 'center',
      tracking: 0,
    });
    drawText(ctx, stale ? 'OUT —' : 'OUT —', AV.CX, 272, {
      size: 18,
      weight: 500,
      family: MONO,
      color: stale ? C.dimBone : '#C9C8BE',
      align: 'center',
      tracking: 1,
    });

    ctx.save();
    ctx.strokeStyle = rgba(C.bone, 0.5);
    ctx.lineWidth = 1.5;
    roundRectPath(ctx, 156, 282, 168, 42, 21);
    ctx.stroke();
    ctx.restore();
    const chip = stale ? 'STALE · 12m' : (demo ? 'DEMO' : 'CRUISE · 巡航');
    drawText(ctx, chip, AV.CX, 309, {
      size: 13,
      weight: 600,
      family: MONO,
      color: stale ? C.dimBone : C.bone,
      align: 'center',
      tracking: 1,
    });

    drawText(ctx, stale ? 'RESET —' : (demo ? 'RESET --:--:-- → --:--' : 'RESET 01:18:40 → 23:54'),
             AV.CX, 388, {
      size: 14,
      weight: 500,
      family: MONO,
      color: stale ? C.dimBone : '#C9C8BE',
      align: 'center',
      tracking: 0.5,
    });

    /* week row */
    drawText(ctx, 'WK', 42, 423, {
      size: 12, weight: 600, family: MONO, color: C.ash, tracking: 1,
    });
    const segW = 18;
    const segGap = 4;
    const segY = 412;
    const segX0 = 88;
    const filled = 1.3;
    for (let i = 0; i < 10; i += 1) {
      const x = segX0 + i * (segW + segGap);
      ctx.save();
      const frac = clamp01(filled - i);
      ctx.fillStyle = C.track;
      roundRectPath(ctx, x, segY, segW, 10, 2.5);
      ctx.fill();
      if (frac > 0) {
        ctx.fillStyle = stale ? C.dimBone : C.bone;
        roundRectPath(ctx, x, segY, Math.max(3, segW * frac), 10, 2.5);
        ctx.fill();
      }
      ctx.restore();
    }
    drawText(ctx, stale ? '~13% · 2d' : '13% · 2d09h', 446, 423, {
      size: 12, weight: 600, family: MONO,
      color: stale ? C.dimBone : C.bone, align: 'right', tracking: 1,
    });

    /* AI pill */
    ctx.save();
    const pillX = 32;
    const pillY = 436;
    const pillW = 36;
    const pillH = 22;
    const grad = ctx.createLinearGradient(0, pillY, 0, pillY + pillH);
    grad.addColorStop(0, '#1B1F25');
    grad.addColorStop(1, '#0B0D10');
    ctx.fillStyle = grad;
    roundRectPath(ctx, pillX, pillY, pillW, pillH, 7);
    ctx.fill();
    ctx.strokeStyle = C.tickMajor;
    ctx.lineWidth = 1.2;
    roundRectPath(ctx, pillX, pillY, pillW, pillH, 7);
    ctx.stroke();
    ctx.restore();
    drawText(ctx, 'AI', pillX + pillW / 2, pillY + 15, {
      size: 10, weight: 600, family: MONO, color: C.bone,
      align: 'center', tracking: 1,
    });
  }

  function drawTopbarMain(ctx, handoff) {
    drawText(ctx, 'TOKEN DIAL // 01', 40, 58, {
      size: 16, weight: 600, family: MONO, color: C.bone, tracking: 1,
    });
    const stale = handoff === 'stale';
    const demo = handoff === 'demo';
    const text = stale ? 'STALE' : (demo ? 'DEMO' : 'LIVE');
    const color = stale ? C.caution : (demo ? C.sync : C.signal);
    const w = textWidth(ctx, text, { size: 16, weight: 600, family: MONO, tracking: 1 });
    const rx = 440 - w;
    drawText(ctx, text, 440, 58, {
      size: 16, weight: 600, family: MONO, color: C.bone,
      align: 'right', tracking: 1,
    });
    const dotX = rx - 14;
    ctx.save();
    if (stale) {
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      ctx.arc(dotX, 51, 4.5, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      ctx.fillStyle = rgba(color, 0.2);
      ctx.beginPath();
      ctx.arc(dotX, 51, 11, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(dotX, 51, 5.5, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  /* ---- Standby: NIGHT DIAL ---- */

  function formatMinute(minute) {
    const m = ((minute % 1440) + 1440) % 1440;
    const hh = Math.floor(m / 60);
    const mm = m % 60;
    return String(hh).padStart(2, '0') + ':' + String(mm).padStart(2, '0');
  }

  function isQuietMinute(minute) {
    const m = ((minute % 1440) + 1440) % 1440;
    return m >= 22 * 60 || m < 8 * 60;
  }

  function standbyAutoSleep() {
    return state.stand.mode === 'sleep' ||
      (state.stand.status === 'stale' && state.stand.staleAge > 1800);
  }

  function standbyBrightnessPct() {
    const s = state.stand;
    const autoSleep = standbyAutoSleep();
    if (autoSleep) return 0;
    const night = s.dnd && isQuietMinute(s.minute);
    if (s.mode === 'full') return night ? 20 : 30;
    if (s.mode === 'lite') return night ? 15 : 20;
    return 0;
  }

  function drawDndGlyph(ctx, x, y, color) {
    ctx.save();
    ctx.translate(x, y);
    ctx.fillStyle = color;
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.moveTo(1, 4);
    ctx.lineTo(4.5, 4);
    ctx.lineTo(8.5, 0.6);
    ctx.lineTo(8.5, 11.4);
    ctx.lineTo(4.5, 8);
    ctx.lineTo(1, 8);
    ctx.closePath();
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(10.4, 2.2);
    ctx.lineTo(13.8, 9.8);
    ctx.stroke();
    ctx.restore();
  }

  function drawHatchStripe(ctx, x, y, w, h, color) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(x, y, w, h);
    ctx.clip();
    ctx.fillStyle = color;
    ctx.fillRect(x, y, w, h);
    ctx.strokeStyle = '#000000';
    ctx.lineWidth = 1.8;
    for (let sx = x - h - 6; sx < x + w + h; sx += 7) {
      ctx.beginPath();
      ctx.moveTo(sx, y + h + 1);
      ctx.lineTo(sx + h + 2, y - 1);
      ctx.stroke();
    }
    ctx.restore();
  }

  function drawStandbyTop(ctx, status, staleAge, quiet, mode) {
    /* top stripe only for manual DEMO preview */
    if (status === 'demo') {
      drawHatchStripe(ctx, 64, 76, 352, 4, C.sync);
    }
    const provider = status === 'unpaired' ? 'NO SOURCE · —'
      : status === 'demo' ? 'SAMPLE DATA · 5H'
      : 'CLAUDE CODE · 5H';
    drawText(ctx, provider, 104, 97, {
      size: 12, weight: 600, family: MONO, color: C.ash, tracking: 1,
    });

    let statusText;
    let statusColor;
    let icon = 'none';
    if (status === 'live') {
      statusText = 'LIVE';
      statusColor = C.bone;
      icon = 'live';
    } else if (status === 'stale') {
      const ageLabel = staleAge < 60 ? staleAge + 's'
        : Math.round(staleAge / 60) + 'm';
      statusText = 'STALE ' + ageLabel;
      statusColor = C.ash;
      icon = 'stale';
    } else if (status === 'demo') {
      statusText = 'DEMO';
      statusColor = C.sync;
      icon = 'none';
    } else {
      statusText = 'UNPAIRED';
      statusColor = C.sync;
      icon = 'none';
    }
    const tw = textWidth(ctx, statusText, {
      size: 12, weight: 600, family: MONO, tracking: 1,
    });
    const tx = 376 - tw;
    drawText(ctx, statusText, 376, 97, {
      size: 12, weight: 600, family: MONO, color: statusColor,
      align: 'right', tracking: 1,
    });

    let statusLeft = tx;
    if (icon === 'live' || icon === 'stale') {
      const cx = tx - 8;
      ctx.save();
      if (icon === 'live') {
        ctx.fillStyle = C.signal;
        ctx.beginPath();
        ctx.arc(cx, 94, 3, 0, Math.PI * 2);
        ctx.fill();
      } else {
        ctx.strokeStyle = C.ash;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(cx, 94, 2.6, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.restore();
      statusLeft = cx - 6;
    }

    const showDnd = state.stand.dnd && quiet &&
      (status === 'live' || status === 'stale');
    if (showDnd) {
      drawDndGlyph(ctx, statusLeft - 10 - 14, 88, C.ash);
    }
  }

  function renderStandby() {
    const canvas = $('standby-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    beginFrame(ctx);

    const s = state.stand;
    const autoSleep = standbyAutoSleep();
    if (autoSleep) return;

    const accent = accentHex();
    const quiet = isQuietMinute(s.minute);
    const shift = SHIFT_PHASES[s.shift % SHIFT_PHASES.length];
    const lite = s.mode === 'lite';
    const ringW = lite ? 5 : 6;
    const ringR = 96;
    const ringCy = 236;
    const stale = s.status === 'stale';
    const demo = s.status === 'demo';
    const unpaired = s.status === 'unpaired';
    const showClock = s.status === 'live' || (stale && s.staleAge <= 120);

    ctx.save();
    ctx.translate(shift[0], shift[1]);

    drawStandbyTop(ctx, s.status, s.staleAge, quiet, s.mode);

    /* ring track */
    const trackAlpha = lite ? 140 / 255 : 200 / 255;
    strokeArc(ctx, 240, ringCy, ringR, 120, 300, ringW,
              rgba(C.track, trackAlpha), 'butt');

    if (s.status === 'live') {
      const sweep = (68 / 100) * 300;
      strokeArc(ctx, 240, ringCy, ringR, 120, sweep, ringW, C.bone, 'butt');
      const end = polar(240, ringCy, ringR, 120 + sweep);
      ctx.save();
      ctx.fillStyle = accent;
      ctx.beginPath();
      ctx.arc(end[0], end[1], 3.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    } else if (stale || unpaired) {
      const color = stale ? C.ash : C.sync;
      strokeArc(ctx, 240, ringCy, ringR, 120, 300, 4, color, 'round',
                1, stale ? [0.1, 12] : [2, 8]);
    }

    if (!unpaired) {
      drawText(ctx, '5H', 240, 177, {
        size: 12, weight: 500, family: MONO, color: C.ash,
        align: 'center', tracking: 2,
      });
    }

    if (s.status === 'live' || stale) {
      if (showClock) {
        drawText(ctx, formatMinute(s.minute), 240, 240, {
          size: 64, weight: 700, family: DISPLAY,
          color: stale ? C.dimBone : C.bone,
          align: 'center', tracking: 0,
        });
        drawText(ctx, (stale ? '~' : '') + '68%', 240, 270, {
          size: 32, weight: 700, family: DISPLAY,
          color: stale ? C.dimBone : C.bone,
          align: 'center', tracking: 0,
        });
      } else {
        drawText(ctx, '~68%', 240, 244, {
          size: 48, weight: 700, family: DISPLAY,
          color: C.dimBone, align: 'center', tracking: 0,
        });
      }
    } else if (demo) {
      drawText(ctx, 'SAMPLE', 240, 216, {
        size: 12, weight: 500, family: MONO, color: C.ash,
        align: 'center', tracking: 2,
      });
      drawText(ctx, '64%', 240, 258, {
        size: 48, weight: 700, family: DISPLAY, color: C.bone,
        align: 'center', tracking: 0,
      });
    } else if (unpaired) {
      drawText(ctx, 'NO DATA', 240, 244, {
        size: 16, weight: 500, family: MONO, color: C.ash,
        align: 'center', tracking: 1,
      });
    }

    if (!lite && (s.status === 'live' || stale)) {
      const segs = [
        { text: 'WK ', color: C.ash },
        { text: (stale ? '~' : '') + '41%', color: stale ? C.dimBone : C.bone },
      ];
      if (s.show30) {
        segs.push({ text: '  ·  ', color: C.ash });
        segs.push({ text: '30D ', color: C.ash });
        segs.push({ text: (stale ? '~' : '') + '52%', color: stale ? C.dimBone : C.bone });
      }
      drawSegmentsCentered(ctx, segs, 240, 368, {
        size: 16, weight: 600, family: MONO, color: C.bone, tracking: 1,
      });
      drawText(ctx, 'RESET 22:40', 240, 395, {
        size: 12, weight: 500, family: MONO, color: C.ash,
        align: 'center', tracking: 1,
      });
    }

    ctx.restore();
  }

  /* ---- UI glue ---- */

  function setSegActive(container, dataKey, value) {
    if (!container) return;
    container.querySelectorAll('button[' + dataKey + ']').forEach((btn) => {
      const on = btn.getAttribute(dataKey) === String(value);
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  function updateRangeFill(input) {
    if (!input) return;
    const min = Number(input.min);
    const max = Number(input.max);
    const val = Number(input.value);
    if (!Number.isFinite(min) || !Number.isFinite(max) || max <= min) return;
    const pct = clamp01((val - min) / (max - min)) * 100;
    input.style.setProperty('--fill', pct.toFixed(1) + '%');
  }

  function applyTheme() {
    const theme = THEMES[state.theme] || THEMES[0];
    document.documentElement.style.setProperty('--accent', theme.hex);
    document.documentElement.style.setProperty('--accent-ink', theme.ink);
    const rgb = hexToRgb(theme.hex);
    document.documentElement.style.setProperty('--accent-rgb',
      rgb[0] + ', ' + rgb[1] + ', ' + rgb[2]);
    const sw = $('theme-swatches');
    if (sw) {
      sw.querySelectorAll('button[data-theme]').forEach((btn) => {
        const on = Number(btn.getAttribute('data-theme')) === state.theme;
        btn.classList.toggle('is-active', on);
        btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
    }
  }

  function bootMaxTick() {
    return state.boot.reduce ? BOOT.reduceHoldEnd : BOOT.handoffEnd;
  }

  function bootPhaseLabel(tick) {
    if (state.boot.reduce) {
      if (tick < BOOT.reduceEnd) {
        return 'p=' + tick + ' · REDUCE MOTION · 静态铭牌（400 ms 后硬切）';
      }
      return 'p=' + tick + ' · 硬切 MAIN（无 fade）';
    }
    if (tick === 0) return 'p=0 · 基帧（纯黑 + 顶栏）';
    if (tick < 9) return 'p=' + tick + ' · 轨道描出（ease-out）';
    if (tick < 12) return 'p=' + tick + ' · 刻度擦亮 / 铭牌进入 / 探针就位';
    if (tick < 26) return 'p=' + tick + ' · 归零扫针（ease-in-out）';
    if (tick < 30) return 'p=' + tick + ' · 归零收束';
    if (tick < 34) {
      const veil = Math.round(100 * (1 - (tick - 30) / 4));
      return 'p=' + tick + ' · 交接 MAIN · 黑纱 ' + veil + '%';
    }
    return 'p=' + tick + ' · MAIN 稳态';
  }

  function updateBootUI() {
    const b = state.boot;
    const max = bootMaxTick();
    const tick = clamp(b.tick, 0, max);
    const slider = $('boot-slider');
    if (slider) {
      slider.max = String(max);
      slider.value = String(tick);
      updateRangeFill(slider);
    }
    const out = $('boot-slider-out');
    if (out) out.textContent = 'p=' + tick + ' / ' + max + ' tick';
    const phase = $('boot-phase');
    if (phase) {
      phase.textContent = bootPhaseLabel(tick);
      phase.classList.toggle('is-handoff', tick >= (b.reduce ? BOOT.reduceEnd : BOOT.bootEnd));
    }
    const playBtn = $('boot-play');
    if (playBtn) playBtn.textContent = b.playing ? '暂停' : '播放';
    const badge = $('boot-badge');
    if (badge) {
      if (b.reduce) {
        badge.textContent = tick < BOOT.reduceEnd
          ? 'CONCEPT B · STATIC PLATE'
          : 'HANDOFF → ' + b.handoff.toUpperCase();
      } else {
        badge.textContent = tick < BOOT.bootEnd
          ? 'CONCEPT A · ZERO SWEEP'
          : 'HANDOFF → ' + b.handoff.toUpperCase();
      }
    }
    const readout = $('boot-tick-readout');
    if (readout) {
      readout.textContent = 'p=' + tick + ' · ' + Math.round(tick * BOOT.tickMs) + ' ms';
    }
    const duration = $('boot-duration-label');
    if (duration) {
      duration.textContent = b.reduce
        ? '12 tick / 400 ms · STATIC PLATE'
        : '30 tick / 1000 ms';
    }
    const list = $('boot-phases');
    if (list) {
      list.querySelectorAll('li').forEach((li) => {
        const key = li.getAttribute('data-phase');
        let active = false;
        if (b.reduce) {
          if (key === 'plate') active = tick < BOOT.reduceEnd;
          if (key === 'handoff') active = tick >= BOOT.reduceEnd;
        } else {
          if (key === 'track') active = tick >= 0 && tick <= 9;
          if (key === 'ticks') active = tick >= 2 && tick <= 12;
          if (key === 'plate') active = tick >= 5 && tick <= 12;
          if (key === 'probe') active = tick >= 6 && tick <= 26;
          if (key === 'settle') active = tick >= 26 && tick < 30;
          if (key === 'handoff') active = tick >= BOOT.bootEnd;
        }
        li.classList.toggle('is-current', active);
      });
    }
  }

  function restartBoot() {
    state.boot.tick = 0;
    state.boot.accum = 0;
    state.boot.hold = 0;
    state.boot.playing = true;
    renderBoot();
    updateBootUI();
  }

  function skipBoot() {
    state.boot.tick = bootMaxTick();
    state.boot.accum = 0;
    state.boot.hold = 0;
    state.boot.playing = false;
    renderBoot();
    updateBootUI();
  }

  function updateStandbyUI() {
    const s = state.stand;
    const autoSleep = standbyAutoSleep();
    const night = s.dnd && isQuietMinute(s.minute);
    const pct = standbyBrightnessPct();
    const badge = $('standby-badge');
    if (badge) {
      if (autoSleep) {
        badge.textContent = s.mode === 'sleep'
          ? 'NIGHT DIAL · SLEEP'
          : 'NIGHT DIAL · SLEEP · AUTO >30m';
      } else {
        badge.textContent = 'NIGHT DIAL · ' + (s.mode === 'full' ? 'FULL / DIM' : 'LITE / AOD') +
          ' · ' + s.status.toUpperCase();
      }
    }
    const bright = $('standby-brightness');
    if (bright) {
      bright.textContent = autoSleep
        ? '0x51 · 0% / 无提交'
        : '0x51 · ' + pct + '%' + (night ? ' · 夜间' : '');
    }
    const device = $('standby-device');
    if (device) {
      let sim = 1;
      if (!autoSleep) {
        if (s.mode === 'full') sim = night ? 0.76 : 0.88;
        else sim = night ? 0.62 : 0.76;
      }
      device.style.setProperty('--sim-brightness', sim.toFixed(2));
    }
    const timeOut = $('standby-time-out');
    if (timeOut) timeOut.textContent = formatMinute(s.minute);
    const timeInput = $('standby-time');
    if (timeInput) {
      timeInput.value = String(s.minute);
      updateRangeFill(timeInput);
    }
    const shiftLabel = $('shift-label');
    if (shiftLabel) {
      const dx = SHIFT_PHASES[s.shift][0];
      const dy = SHIFT_PHASES[s.shift][1];
      shiftLabel.textContent = 'phase ' + s.shift + ' (+' + dx + ',+' + dy + ')';
    }
    const ageSelect = $('standby-stale-age');
    if (ageSelect) {
      ageSelect.disabled = s.status !== 'stale';
      ageSelect.value = String(s.staleAge);
    }
    const wrap = $('stale-age-wrap');
    if (wrap) wrap.classList.toggle('is-disabled', s.status !== 'stale');
    const show30 = $('standby-show30');
    if (show30) show30.checked = s.show30;
    const dnd = $('standby-dnd');
    if (dnd) dnd.checked = s.dnd;
  }

  function refreshStandby() {
    renderStandby();
    updateStandbyUI();
  }

  function setTab(tab) {
    state.tab = tab === 'standby' ? 'standby' : 'boot';
    document.querySelectorAll('.lab-tab').forEach((btn) => {
      const on = btn.getAttribute('data-tab') === state.tab;
      btn.classList.toggle('is-active', on);
      btn.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    const bootPanel = $('panel-boot');
    const standPanel = $('panel-standby');
    if (bootPanel) {
      bootPanel.classList.toggle('is-active', state.tab === 'boot');
      bootPanel.hidden = state.tab !== 'boot';
    }
    if (standPanel) {
      standPanel.classList.toggle('is-active', state.tab === 'standby');
      standPanel.hidden = state.tab !== 'standby';
    }
    if (state.tab === 'boot') {
      state.boot.lastTs = 0;
      renderBoot();
      updateBootUI();
    } else {
      refreshStandby();
    }
  }

  function handleBootTick(dt) {
    const b = state.boot;
    b.accum += dt;
    let changed = false;
    while (b.accum >= BOOT.tickMs) {
      b.accum -= BOOT.tickMs;
      const max = bootMaxTick();
      if (b.tick < max) {
        b.tick += 1;
        changed = true;
      } else {
        b.hold += BOOT.tickMs;
        if (b.loop && b.hold >= 1400) {
          b.tick = 0;
          b.hold = 0;
          changed = true;
        } else if (!b.loop) {
          b.playing = false;
          changed = true;
          break;
        }
      }
    }
    if (changed) {
      renderBoot();
      updateBootUI();
    }
  }

  function loop(ts) {
    if (state.tab === 'boot' && state.boot.playing) {
      const b = state.boot;
      if (!b.lastTs) b.lastTs = ts;
      let dt = ts - b.lastTs;
      b.lastTs = ts;
      if (dt > 120) dt = 120;
      if (dt > 0) handleBootTick(dt);
    }
    requestAnimationFrame(loop);
  }

  function wireEvents() {
    /* tabs */
    document.querySelectorAll('.lab-tab').forEach((btn) => {
      btn.addEventListener('click', () => setTab(btn.getAttribute('data-tab')));
      btn.addEventListener('keydown', (ev) => {
        if (ev.key !== 'ArrowLeft' && ev.key !== 'ArrowRight') return;
        ev.preventDefault();
        const next = state.tab === 'boot' ? 'standby' : 'boot';
        setTab(next);
        const nextBtn = next === 'boot' ? $('tab-boot') : $('tab-standby');
        if (nextBtn) nextBtn.focus();
      });
    });

    /* themes */
    const sw = $('theme-swatches');
    if (sw) {
      sw.addEventListener('click', (ev) => {
        const btn = ev.target.closest('button[data-theme]');
        if (!btn) return;
        state.theme = clamp(Number(btn.getAttribute('data-theme')) || 0, 0, THEMES.length - 1);
        applyTheme();
        if (state.tab === 'boot') renderBoot();
        else renderStandby();
      });
    }

    /* boot controls */
    const playBtn = $('boot-play');
    if (playBtn) {
      playBtn.addEventListener('click', () => {
        const b = state.boot;
        if (!b.playing && b.tick >= bootMaxTick()) {
          b.tick = 0;
          b.hold = 0;
        }
        b.playing = !b.playing;
        b.accum = 0;
        b.lastTs = 0;
        updateBootUI();
      });
    }
    const replay = $('boot-replay');
    if (replay) replay.addEventListener('click', restartBoot);
    const skip = $('boot-skip');
    if (skip) skip.addEventListener('click', skipBoot);
    const loopBox = $('boot-loop');
    if (loopBox) {
      loopBox.addEventListener('change', () => {
        state.boot.loop = !!loopBox.checked;
        if (!state.boot.loop && state.boot.hold > 0 && state.boot.tick >= bootMaxTick()) {
          state.boot.playing = false;
          updateBootUI();
        }
      });
    }
    const reduceBox = $('boot-reduce');
    if (reduceBox) {
      reduceBox.addEventListener('change', () => {
        state.boot.reduce = !!reduceBox.checked;
        state.boot.tick = 0;
        state.boot.hold = 0;
        state.boot.accum = 0;
        state.boot.playing = true;
        renderBoot();
        updateBootUI();
      });
    }
    const jump = $('boot-slider');
    if (jump) {
      jump.addEventListener('input', () => {
        state.boot.playing = false;
        state.boot.tick = clamp(Number(jump.value) || 0, 0, bootMaxTick());
        state.boot.accum = 0;
        state.boot.hold = 0;
        renderBoot();
        updateBootUI();
      });
    }
    const bootCanvas = $('boot-canvas');
    if (bootCanvas) {
      bootCanvas.addEventListener('click', () => {
        const end = state.boot.reduce ? BOOT.reduceEnd : BOOT.bootEnd;
        if (state.boot.tick < end) skipBoot();
      });
    }
    const handoff = $('boot-handoff');
    if (handoff) {
      handoff.addEventListener('click', (ev) => {
        const btn = ev.target.closest('button[data-handoff]');
        if (!btn) return;
        state.boot.handoff = btn.getAttribute('data-handoff');
        setSegActive(handoff, 'data-handoff', state.boot.handoff);
        const note = $('boot-handoff-note');
        if (note) note.textContent = HANDOFF_NOTES[state.boot.handoff] || '';
        renderBoot();
        updateBootUI();
      });
    }

    /* standby controls */
    const mode = $('standby-mode');
    if (mode) {
      mode.addEventListener('click', (ev) => {
        const btn = ev.target.closest('button[data-mode]');
        if (!btn) return;
        state.stand.mode = btn.getAttribute('data-mode');
        setSegActive(mode, 'data-mode', state.stand.mode);
        refreshStandby();
      });
    }
    const status = $('standby-status');
    if (status) {
      status.addEventListener('click', (ev) => {
        const btn = ev.target.closest('button[data-status]');
        if (!btn) return;
        state.stand.status = btn.getAttribute('data-status');
        setSegActive(status, 'data-status', state.stand.status);
        refreshStandby();
      });
    }
    const timeInput = $('standby-time');
    if (timeInput) {
      timeInput.addEventListener('input', () => {
        state.stand.minute = ((Math.round(Number(timeInput.value) || 0) % 1440) + 1440) % 1440;
        refreshStandby();
      });
    }
    document.querySelectorAll('.chip-btn[data-time]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.stand.minute = Number(btn.getAttribute('data-time')) || 0;
        refreshStandby();
      });
    });
    const dnd = $('standby-dnd');
    if (dnd) {
      dnd.addEventListener('change', () => {
        state.stand.dnd = !!dnd.checked;
        refreshStandby();
      });
    }
    const show30 = $('standby-show30');
    if (show30) {
      show30.addEventListener('change', () => {
        state.stand.show30 = !!show30.checked;
        refreshStandby();
      });
    }
    const age = $('standby-stale-age');
    if (age) {
      age.addEventListener('change', () => {
        state.stand.staleAge = Number(age.value) || 720;
        refreshStandby();
      });
    }
    const shift = $('standby-shift');
    if (shift) {
      shift.addEventListener('click', () => {
        state.stand.shift = (state.stand.shift + 1) % SHIFT_PHASES.length;
        refreshStandby();
      });
    }
  }

  function init() {
    const select = $('standby-stale-age');
    if (select) state.stand.staleAge = Number(select.value) || 720;
    applyTheme();
    setSegActive($('boot-handoff'), 'data-handoff', state.boot.handoff);
    setSegActive($('standby-mode'), 'data-mode', state.stand.mode);
    setSegActive($('standby-status'), 'data-status', state.stand.status);
    wireEvents();
    renderBoot();
    updateBootUI();
    refreshStandby();
    requestAnimationFrame(loop);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
