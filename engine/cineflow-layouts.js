/**
 * CineFlow Editorial Layouts & Infinite-Canvas Stage Kit v4.0 (engine/cineflow-layouts.js)
 *
 * Zero-dependency, file:// compatible factory library implementing:
 * - 6 mandatory editorial kinetic-typography compositions + live-action mediaStage
 * - True multi-scale logarithmic infinite zoom grid (auto-blending macro/mid/micro scales across 0.02x..50x)
 * - Live-growing SVG vector canvasSpine (with branching & glowing camera-synced head dot)
 * - Automatic infinite-canvas viewport culling (`CFLayouts.cullPanels`)
 * - Film-grade optical atmosphere decoupled from text layers (zero subpixel text shimmer)
 *
 * Works natively in both 16:9 (1920x1080) and 9:16 (1080x1920).
 * Requires engine/cineflow.js loaded first (`window.CF`). Exposes `window.CFLayouts`.
 */
(function (root) {
  'use strict';

  const CF = root.CF || (typeof require === 'function' ? require('./cineflow.js') : null);

  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function makeEl(tag, cls, html) {
    const el = root.document.createElement(tag);
    if (cls) el.className = cls;
    if (html != null) el.innerHTML = html;
    return el;
  }

  function fmtNumber(val, opts = {}) {
    const n = Math.round(Number(val) || 0);
    const sep = opts.sep === false ? String(n) : n.toLocaleString('en-US');
    return `${opts.prefix || ''}${sep}${opts.suffix || ''}`;
  }

  function injectBaseStyles({ W = 1920, H = 1080, grainOpacity = 0.032 } = {}) {
    if (typeof root.document === 'undefined') return null;
    const id = 'cf-layouts-base-css';
    let style = root.document.getElementById(id);
    if (style) return style;
    const isPortrait = H > W;
    style = root.document.createElement('style');
    style.id = id;
    style.textContent = `
      :root {
        --cf-w: ${W}px;
        --cf-h: ${H}px;
        --cf-ground: var(--ground, #0f1014);
        --cf-deep: var(--deep, #07080a);
        --cf-surface: var(--surface, #181a21);
        --cf-hairline: var(--hairline, rgba(255,255,255,0.12));
        --cf-mute: var(--mute, #8c90a0);
        --cf-ink: var(--ink, #f4f2ed);
        --cf-accent: var(--accent, #e83828);
        --cf-accent2: var(--accent2, #38bdf8);
        --cf-display: var(--font-display, 'Space Grotesk', 'Noto Sans SC', system-ui, sans-serif);
        --cf-body: var(--font-body, 'Plus Jakarta Sans', 'Noto Sans SC', system-ui, sans-serif);
        --cf-mono: var(--font-mono, 'JetBrains Mono', ui-monospace, monospace);
      }
      * { box-sizing: border-box; margin: 0; padding: 0; }
      html, body {
        width: ${W}px; height: ${H}px; overflow: hidden;
        background: var(--cf-deep); color: var(--cf-ink);
        font-family: var(--cf-body);
        -webkit-font-smoothing: antialiased;
        text-rendering: geometricPrecision;
      }
      .cf-stage {
        position: relative; width: ${W}px; height: ${H}px; overflow: hidden;
        background: var(--cf-ground);
      }
      .cf-world {
        position: absolute; left: 0; top: 0; width: 0; height: 0;
        transform-origin: 0 0;
      }
      .cf-atmo-grid {
        position: absolute; inset: 0; pointer-events: none;
        background-image:
          linear-gradient(to right, var(--cf-hairline) 1px, transparent 1px),
          linear-gradient(to bottom, var(--cf-hairline) 1px, transparent 1px);
        background-size: 120px 120px;
        opacity: 0;
      }
      .cf-spine-svg {
        position: absolute; left: 0; top: 0; overflow: visible; pointer-events: none;
      }
      .cf-atmo-glow {
        position: absolute; inset: -15%; pointer-events: none;
        background:
          radial-gradient(62% 52% at 24% 28%, color-mix(in srgb, var(--cf-accent) 16%, transparent), transparent 68%),
          radial-gradient(54% 48% at 78% 72%, color-mix(in srgb, var(--cf-accent2) 10%, transparent), transparent 70%);
        opacity: 0.72;
      }
      .cf-atmo-grain {
        position: absolute; inset: 0; pointer-events: none; z-index: 90;
        opacity: ${grainOpacity}; mix-blend-mode: overlay;
      }
      .cf-atmo-crosshair {
        position: absolute; inset: ${isPortrait ? 44 : 36}px; pointer-events: none; z-index: 80;
        border: 1px solid color-mix(in srgb, var(--cf-ink) 8%, transparent);
      }
      .cf-invert-veil {
        position: absolute; inset: 0; pointer-events: none; z-index: 75;
        background: #f2f0ec; mix-blend-mode: difference; opacity: 0;
      }
      .cf-panel {
        position: absolute; left: 0; top: 0;
        padding: ${isPortrait ? '88px 64px' : '72px 96px'};
      }
      .cf-tabular { font-variant-numeric: tabular-nums; font-feature-settings: "tnum" 1; }
      .cf-index {
        font-family: var(--cf-mono); font-size: ${isPortrait ? 18 : 16}px;
        letter-spacing: 0.18em; text-transform: uppercase;
        color: var(--cf-mute); display: flex; align-items: center; gap: 14px;
      }
      .cf-index-dot {
        width: 8px; height: 8px; border-radius: 99px; background: var(--cf-accent); display: inline-block;
      }
      .cf-mono-rule {
        height: 1px; background: var(--cf-hairline); width: 100%; transform-origin: left center;
      }

      /* 1. Monumental Type */
      .cf-monumental { display: flex; flex-direction: column; justify-content: center; gap: 26px; }
      .cf-monumental-headline {
        font-family: var(--cf-display);
        font-size: ${isPortrait ? 116 : 164}px;
        font-weight: 700; line-height: 0.96; letter-spacing: -0.03em;
        color: var(--cf-ink);
      }
      .cf-monumental-line { display: block; overflow: hidden; }
      .cf-monumental-line > span { display: inline-block; }
      .cf-monumental-sub {
        font-size: ${isPortrait ? 32 : 34}px; line-height: 1.42;
        color: var(--cf-mute); max-width: ${isPortrait ? '96%' : '70%'};
      }
      .cf-monumental-accent { color: var(--cf-accent); }

      /* 2. Swiss Asymmetric */
      .cf-swiss {
        display: grid;
        grid-template-columns: ${isPortrait ? '1fr' : '5fr 7fr'};
        gap: ${isPortrait ? '36px' : '64px'};
        align-items: center;
      }
      .cf-swiss-left {
        border-right: ${isPortrait ? 'none' : '1px solid var(--cf-hairline)'};
        border-bottom: ${isPortrait ? '1px solid var(--cf-hairline)' : 'none'};
        padding-right: ${isPortrait ? '0' : '48px'};
        padding-bottom: ${isPortrait ? '32px' : '0'};
      }
      .cf-swiss-hero {
        font-family: var(--cf-display);
        font-size: ${isPortrait ? 124 : 152}px;
        font-weight: 700; line-height: 0.94; letter-spacing: -0.035em;
        margin-top: 18px;
      }
      .cf-swiss-caption {
        font-size: ${isPortrait ? 28 : 30}px; color: var(--cf-mute); margin-top: 18px; line-height: 1.38;
      }
      .cf-swiss-rows { display: flex; flex-direction: column; gap: 22px; }
      .cf-swiss-row {
        padding-top: 18px; border-top: 1px solid var(--cf-hairline);
        display: grid; grid-template-columns: 112px 1fr; gap: 20px; align-items: baseline;
      }
      .cf-swiss-row-k {
        font-family: var(--cf-mono); font-size: 18px; font-weight: 600; letter-spacing: 0.14em; color: var(--cf-accent);
      }
      .cf-swiss-row-t { font-size: ${isPortrait ? 32 : 34}px; font-weight: 600; color: var(--cf-ink); line-height: 1.28; }
      .cf-swiss-row-d { font-size: ${isPortrait ? 24 : 24}px; color: var(--cf-mute); margin-top: 6px; line-height: 1.45; }

      /* 3. Continuous Timeline */
      .cf-timeline { position: absolute; left: 0; top: 0; }
      .cf-tl-rail {
        position: absolute; left: 0; right: 0; top: 54%; height: 1px;
        background: var(--cf-hairline);
      }
      .cf-tl-progress {
        position: absolute; left: 0; top: 54%; height: 2px;
        background: var(--cf-accent); transform-origin: left center;
      }
      .cf-tl-node {
        position: absolute; top: 54%; width: 520px; transform: translate(-50%, -50%);
      }
      .cf-tl-dot {
        width: 14px; height: 14px; border-radius: 99px; margin: 0 auto;
        background: var(--cf-ground); border: 2px solid var(--cf-ink);
      }
      .cf-tl-node.is-active .cf-tl-dot {
        background: var(--cf-accent); border-color: var(--cf-accent);
        box-shadow: 0 0 0 8px color-mix(in srgb, var(--cf-accent) 20%, transparent);
      }
      .cf-tl-year {
        position: absolute; bottom: 34px; left: 0; right: 0; text-align: center;
        font-family: var(--cf-display); font-size: 112px; font-weight: 700;
        letter-spacing: -0.03em; line-height: 0.95;
      }
      .cf-tl-card {
        position: absolute; top: 36px; left: 16px; right: 16px;
        padding: 24px 28px; border-top: 2px solid var(--cf-accent);
        background: color-mix(in srgb, var(--cf-surface) 88%, transparent);
      }
      .cf-tl-tag { font-family: var(--cf-mono); font-size: 14px; letter-spacing: 0.16em; color: var(--cf-accent); }
      .cf-tl-title { font-size: 32px; font-weight: 600; margin-top: 8px; color: var(--cf-ink); line-height: 1.25; }
      .cf-tl-detail { font-size: 22px; color: var(--cf-mute); margin-top: 8px; line-height: 1.45; }

      /* 4. Metric Kinetic Ticker */
      .cf-ticker { display: flex; flex-direction: column; justify-content: center; gap: 26px; }
      .cf-ticker-value {
        font-family: var(--cf-display);
        font-size: ${isPortrait ? 132 : 210}px;
        font-weight: 700; line-height: 0.92; letter-spacing: -0.04em;
      }
      .cf-ticker-unit { font-size: 0.42em; color: var(--cf-accent); margin-left: 10px; }
      .cf-ticker-bar-wrap { width: 100%; height: 10px; background: var(--cf-hairline); overflow: hidden; }
      .cf-ticker-bar { height: 100%; width: 100%; background: var(--cf-accent); transform-origin: left center; }
      .cf-ticker-meta { display: flex; justify-content: space-between; align-items: baseline; gap: 24px; }
      .cf-ticker-title { font-size: ${isPortrait ? 34 : 38}px; font-weight: 600; color: var(--cf-ink); }
      .cf-ticker-badge {
        font-family: var(--cf-mono); font-size: 18px; letter-spacing: 0.14em; color: var(--cf-accent);
      }

      /* 5. Typographic Portal */
      .cf-portal {
        display: flex; align-items: center; justify-content: center; flex-direction: column; gap: 18px;
      }
      .cf-portal-glyph {
        font-family: var(--cf-display); font-size: ${isPortrait ? 260 : 340}px;
        font-weight: 700; line-height: 0.88; letter-spacing: -0.04em; color: var(--cf-ink);
      }
      .cf-portal-sub {
        font-family: var(--cf-mono); font-size: 18px; letter-spacing: 0.2em; color: var(--cf-mute);
      }

      /* 6. Editorial Matrix */
      .cf-matrix { display: flex; flex-direction: column; justify-content: center; gap: 36px; }
      .cf-matrix-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 24px; }
      .cf-matrix-title {
        font-family: var(--cf-display); font-size: ${isPortrait ? 64 : 74}px;
        font-weight: 700; letter-spacing: -0.025em; line-height: 1.04;
      }
      .cf-matrix-grid {
        display: grid; gap: 24px;
        grid-template-columns: repeat(var(--cf-cols, ${isPortrait ? 1 : 2}), 1fr);
      }
      .cf-matrix-cell {
        padding: 28px 30px; border: 1px solid var(--cf-hairline);
        background: color-mix(in srgb, var(--cf-surface) 72%, transparent);
        position: relative;
      }
      .cf-matrix-cell::before {
        content: ''; position: absolute; left: 0; top: 0; width: 42px; height: 2px;
        background: var(--cf-accent);
      }
      .cf-matrix-idx { font-family: var(--cf-mono); font-size: 16px; letter-spacing: 0.16em; color: var(--cf-mute); }
      .cf-matrix-metric {
        font-family: var(--cf-display); font-size: ${isPortrait ? 58 : 66}px;
        font-weight: 700; letter-spacing: -0.03em; margin-top: 10px; line-height: 1.0;
      }
      .cf-matrix-ctitle { font-size: 26px; font-weight: 600; margin-top: 12px; color: var(--cf-ink); }
      .cf-matrix-detail { font-size: 20px; color: var(--cf-mute); margin-top: 6px; line-height: 1.42; }

      /* 7. Architectural Media Stage (Photos & Live-Action Video Sequences) */
      .cf-media-stage {
        position: absolute; overflow: hidden; border: 1px solid var(--cf-hairline);
        background: var(--cf-deep);
      }
      .cf-media-img {
        width: 100%; height: 100%; object-fit: cover; display: block;
      }
      .cf-media-wipebar {
        position: absolute; pointer-events: none;
        background: linear-gradient(90deg, transparent, color-mix(in srgb, var(--cf-accent) 55%, var(--cf-deep)), transparent);
      }
      .cf-media-caption {
        position: absolute; left: 28px; bottom: 24px; right: 28px;
        display: flex; justify-content: space-between; align-items: baseline;
        font-family: var(--cf-mono); font-size: 15px; letter-spacing: 0.14em;
        color: #f4f2ed; text-shadow: 0 2px 12px rgba(0,0,0,0.65);
      }
    `;
    root.document.head.appendChild(style);
    return style;
  }

  // Living film-grade atmosphere layer with 3-octave logarithmic infinite zoom grid (0.02x .. 50x)
  // Decoupled from text layers so background breathes smoothly with zero subpixel text shimmer.
  function createAtmosphere(stageEl, { W = 1920, H = 1080, baseCell = 120, gridRatio = 4, showCrosshairs = true } = {}) {
    const grids = [makeEl('div', 'cf-atmo-grid'), makeEl('div', 'cf-atmo-grid'), makeEl('div', 'cf-atmo-grid')];
    const glow = makeEl('div', 'cf-atmo-glow');
    const invertVeil = makeEl('div', 'cf-invert-veil');
    const grain = makeEl('div', 'cf-atmo-grain',
      `<svg width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">` +
      `<filter id="cfGrainFilter"><feTurbulence type="fractalNoise" baseFrequency="0.82" numOctaves="2" stitchTiles="stitch"/></filter>` +
      `<rect width="100%" height="100%" filter="url(#cfGrainFilter)"/></svg>`
    );
    grids.forEach(g => stageEl.appendChild(g));
    stageEl.appendChild(glow);
    if (showCrosshairs) stageEl.appendChild(makeEl('div', 'cf-atmo-crosshair'));
    stageEl.appendChild(invertVeil);
    stageEl.appendChild(grain);

    const logBase = Math.log(gridRatio);

    return {
      grid: grids[1], grids, glow, invertVeil, grain,
      update(t, cam, { energy = 0.25, pulse = 0, invertMix = 0 } = {}) {
        const zoom = Math.max(0.01, cam.zoom || 1);
        const drift = CF.livingDrift(t, { ampX: 16, ampY: 10, ampZoom: 0.02, speed: 0.22 });
        const logZ = Math.log(zoom) / logBase;
        const octave = Math.floor(logZ);
        const frac = logZ - octave;
        const baseOpacity = 0.22 + energy * 0.09 + pulse * 0.07;

        // 3 logarithmic octaves: fine subdiv emerges smoothly as zoom increases, coarse fades gracefully
        for (let k = -1; k <= 1; k++) {
          const el = grids[k + 1];
          const cellPx = baseCell * Math.pow(gridRatio, frac + k);
          // Smooth bell visibility window in [24px .. 540px]
          const op = CF.smoothstep(22, 84, cellPx) * (1 - CF.smoothstep(280, 560, cellPx)) * baseOpacity;
          if (op < 0.005) {
            el.style.opacity = '0';
            continue;
          }
          const ox = ((W * 0.5 - cam.x * zoom) % cellPx + cellPx) % cellPx;
          const oy = ((H * 0.5 - cam.y * zoom) % cellPx + cellPx) % cellPx;
          el.style.backgroundSize = `${cellPx.toFixed(2)}px ${cellPx.toFixed(2)}px`;
          el.style.backgroundPosition = `${ox.toFixed(2)}px ${oy.toFixed(2)}px`;
          el.style.opacity = op.toFixed(3);
        }

        const gs = (1 + energy * 0.08 + pulse * 0.05) * drift.zoomMul;
        glow.style.transform = `translate3d(${(drift.dx * 1.6).toFixed(1)}px, ${(drift.dy * 1.4).toFixed(1)}px, 0) scale(${gs.toFixed(4)})`;
        glow.style.opacity = (0.55 + energy * 0.25 + pulse * 0.18).toFixed(3);
        invertVeil.style.opacity = CF.clamp(invertMix, 0, 1).toFixed(3);
      },
    };
  }

  function placePanel(el, { x = 0, y = 0, w = 1920, h = 1080 }) {
    el.style.left = `${x}px`;
    el.style.top = `${y}px`;
    el.style.width = `${w}px`;
    el.style.height = `${h}px`;
    return { x, y, w, h };
  }

  // 1. Monumental Type
  function monumentalType(parent, cfg) {
    const {
      x = 0, y = 0, w = 1920, h = 1080,
      index = '01 / PROLOGUE', lines = ['一镜到底'], accentWord = null,
      sub = '', startT = 0, stagger = 0.09, align = 'left',
    } = cfg;
    const el = makeEl('section', 'cf-panel cf-monumental');
    const bounds = placePanel(el, { x, y, w, h });
    el.style.textAlign = align;
    if (align === 'center') el.style.alignItems = 'center';

    const idxEl = makeEl('div', 'cf-index', `<span class="cf-index-dot"></span><span>${esc(index)}</span>`);
    const headEl = makeEl('h1', 'cf-monumental-headline cf-tabular');
    const lineSpans = lines.map((ln) => {
      const wrap = makeEl('span', 'cf-monumental-line');
      let html = esc(ln);
      if (accentWord && ln.includes(accentWord)) {
        html = html.replace(esc(accentWord), `<span class="cf-monumental-accent">${esc(accentWord)}</span>`);
      }
      const inner = makeEl('span', '', html);
      wrap.appendChild(inner);
      headEl.appendChild(wrap);
      return inner;
    });
    const ruleEl = makeEl('div', 'cf-mono-rule');
    const subEl = sub ? makeEl('p', 'cf-monumental-sub', esc(sub)) : null;

    el.appendChild(idxEl);
    el.appendChild(headEl);
    el.appendChild(ruleEl);
    if (subEl) el.appendChild(subEl);
    parent.appendChild(el);

    return {
      el, bounds,
      update(t, { pulse = 0 } = {}) {
        const iIn = CF.riseIn(t, startT, { dist: 16, omega: 20 });
        idxEl.style.opacity = iIn.op.toFixed(3);
        idxEl.style.transform = `translate3d(0, ${iIn.y.toFixed(1)}px, 0)`;
        lineSpans.forEach((sp, i) => {
          const r = CF.riseIn(t, startT + 0.05 + i * stagger, { dist: 110, omega: 22, zeta: 0.72 });
          sp.style.opacity = r.op.toFixed(3);
          sp.style.transform = `translate3d(0, ${r.y.toFixed(1)}px, 0)`;
        });
        const rk = CF.curve.snap(CF.invLerp(t, startT + 0.14, startT + 0.62));
        ruleEl.style.transform = `scaleX(${rk.toFixed(4)})`;
        if (subEl) {
          const sr = CF.riseIn(t, startT + 0.16 + lines.length * stagger, { dist: 24, omega: 18 });
          subEl.style.opacity = sr.op.toFixed(3);
          subEl.style.transform = `translate3d(0, ${sr.y.toFixed(1)}px, 0)`;
        }
        if (pulse > 0.01) {
          el.style.filter = `brightness(${(1 + pulse * 0.08).toFixed(3)})`;
        } else {
          el.style.filter = '';
        }
      },
    };
  }

  // 2. Swiss Asymmetric 12-Col Grid
  function swissAsymmetric(parent, cfg) {
    const {
      x = 0, y = 0, w = 1920, h = 1080,
      index = '02 / ARCHITECTURE', hero = '2008', caption = '',
      rows = [], startT = 0, rowStagger = 0.12,
    } = cfg;
    const el = makeEl('section', 'cf-panel cf-swiss');
    const bounds = placePanel(el, { x, y, w, h });

    const left = makeEl('div', 'cf-swiss-left',
      `<div class="cf-index"><span class="cf-index-dot"></span><span>${esc(index)}</span></div>` +
      `<div class="cf-swiss-hero cf-tabular">${esc(hero)}</div>` +
      (caption ? `<p class="cf-swiss-caption">${esc(caption)}</p>` : '')
    );
    const right = makeEl('div', 'cf-swiss-rows');
    const rowEls = rows.map((r, i) => {
      const row = makeEl('div', 'cf-swiss-row',
        `<div class="cf-swiss-row-k cf-tabular">${esc(r.key || String(i + 1).padStart(2, '0'))}</div>` +
        `<div><div class="cf-swiss-row-t">${esc(r.title)}</div>` +
        (r.detail ? `<div class="cf-swiss-row-d">${esc(r.detail)}</div>` : '') +
        `</div>`
      );
      right.appendChild(row);
      return { el: row, hitAt: r.hitAt != null ? r.hitAt : (startT + 0.14 + i * rowStagger) };
    });

    el.appendChild(left);
    el.appendChild(right);
    parent.appendChild(el);

    return {
      el, bounds,
      update(t) {
        const lIn = CF.riseIn(t, startT, { dist: 34, omega: 20, zeta: 0.72 });
        left.style.opacity = lIn.op.toFixed(3);
        left.style.transform = `translate3d(0, ${lIn.y.toFixed(1)}px, 0)`;
        rowEls.forEach((item) => {
          const r = CF.riseIn(t, item.hitAt, { dist: 28, omega: 22, zeta: 0.72 });
          item.el.style.opacity = r.op.toFixed(3);
          item.el.style.transform = `translate3d(${(r.y * 0.6).toFixed(1)}px, 0, 0)`;
        });
      },
    };
  }

  // 3. Continuous Timeline Rail
  function continuousTimeline(parent, cfg) {
    const {
      x = 0, y = 0, w = 4800, h = 1080,
      nodes = [], focusRadius = 480,
    } = cfg;
    const el = makeEl('section', 'cf-timeline');
    const bounds = placePanel(el, { x, y, w, h });
    const rail = makeEl('div', 'cf-tl-rail');
    const prog = makeEl('div', 'cf-tl-progress');
    el.appendChild(rail);
    el.appendChild(prog);

    const nodeEls = nodes.map((n) => {
      const box = makeEl('div', 'cf-tl-node',
        `<div class="cf-tl-year cf-tabular">${esc(n.year)}</div>` +
        `<div class="cf-tl-dot"></div>` +
        `<div class="cf-tl-card">` +
          `<div class="cf-tl-tag">${esc(n.tag || 'MILESTONE')}</div>` +
          `<div class="cf-tl-title">${esc(n.title)}</div>` +
          (n.detail ? `<div class="cf-tl-detail">${esc(n.detail)}</div>` : '') +
        `</div>`
      );
      box.style.left = `${n.x}px`;
      el.appendChild(box);
      return { el: box, card: box.querySelector('.cf-tl-card'), x: n.x };
    });
    parent.appendChild(el);

    return {
      el, bounds,
      update(t, { camX = x } = {}) {
        const localX = camX - x;
        const pct = CF.clamp(localX / Math.max(1, w), 0, 1);
        prog.style.width = `${(pct * 100).toFixed(3)}%`;
        const states = CF.timelineTrack(nodes, localX, { focusRadius });
        states.forEach((st, i) => {
          const item = nodeEls[i];
          item.el.classList.toggle('is-active', st.active);
          item.el.style.opacity = st.op.toFixed(3);
          item.el.style.transform = `translate(-50%, -50%) scale(${st.scale.toFixed(4)})`;
          item.el.style.filter = st.blurPx > 0.15 ? `blur(${st.blurPx.toFixed(2)}px)` : '';
          item.card.style.opacity = (0.28 + 0.72 * st.expand).toFixed(3);
          item.card.style.transform = `translate3d(0, ${((1 - st.expand) * 18).toFixed(1)}px, 0)`;
        });
      },
    };
  }

  // 4. Metric Kinetic Ticker
  function metricKineticTicker(parent, cfg) {
    const {
      x = 0, y = 0, w = 1920, h = 1080,
      index = '04 / BREAKTHROUGH', unit = '', prefix = '', steps = [],
    } = cfg;
    const el = makeEl('section', 'cf-panel cf-ticker');
    const bounds = placePanel(el, { x, y, w, h });

    const idxEl = makeEl('div', 'cf-index', `<span class="cf-index-dot"></span><span>${esc(index)}</span>`);
    const valEl = makeEl('div', 'cf-ticker-value cf-tabular');
    const numSpan = makeEl('span', '', '0');
    const unitSpan = makeEl('span', 'cf-ticker-unit', esc(unit));
    valEl.appendChild(numSpan);
    valEl.appendChild(unitSpan);
    const barWrap = makeEl('div', 'cf-ticker-bar-wrap');
    const barEl = makeEl('div', 'cf-ticker-bar');
    barWrap.appendChild(barEl);
    const metaEl = makeEl('div', 'cf-ticker-meta');
    const titleEl = makeEl('div', 'cf-ticker-title');
    const badgeEl = makeEl('div', 'cf-ticker-badge');
    metaEl.appendChild(titleEl);
    metaEl.appendChild(badgeEl);

    el.appendChild(idxEl);
    el.appendChild(valEl);
    el.appendChild(barWrap);
    el.appendChild(metaEl);
    parent.appendChild(el);

    return {
      el, bounds,
      update(t) {
        const st = CF.kineticCounter(t, steps);
        numSpan.textContent = fmtNumber(st.rounded, { prefix });
        barEl.style.transform = `scaleX(${Math.max(0.02, st.ratio).toFixed(4)})`;
        if (st.step) {
          titleEl.textContent = st.step.title || '';
          badgeEl.textContent = st.step.badge || '';
        }
        const bump = 1 + st.hitPulse * 0.045;
        valEl.style.transform = `scale(${bump.toFixed(4)})`;
        valEl.style.transformOrigin = 'left center';
      },
    };
  }

  // 5. Typographic Portal Dive
  function typographicPortal(parent, cfg) {
    const {
      x = 0, y = 0, w = 1920, h = 1080,
      glyph = '01', sub = 'PORTAL TRANSITION',
      t0 = 0, t1 = 1.2, scaleTo = 22, invertAt = 0.56,
    } = cfg;
    const el = makeEl('section', 'cf-panel cf-portal');
    const bounds = placePanel(el, { x, y, w, h });
    const gEl = makeEl('div', 'cf-portal-glyph cf-tabular', esc(glyph));
    const sEl = makeEl('div', 'cf-portal-sub', esc(sub));
    el.appendChild(gEl);
    el.appendChild(sEl);
    parent.appendChild(el);

    return {
      el, bounds,
      update(t) {
        const p = CF.typographicPortal(t, t0, t1, { scaleTo, cx: w * 0.5, cy: h * 0.5, invertAt });
        gEl.style.transform = `scale(${p.scale.toFixed(4)})`;
        gEl.style.opacity = p.portalOp.toFixed(3);
        sEl.style.opacity = (1 - CF.smoothstep(0.05, 0.35, p.raw)).toFixed(3);
        return p;
      },
    };
  }

  // 6. Editorial Matrix
  function editorialMatrix(parent, cfg) {
    const {
      x = 0, y = 0, w = 1920, h = 1080,
      index = '06 / GLOBAL FOOTPRINT', title = '', cols = 2,
      items = [], startT = 0, stagger = 0.14,
    } = cfg;
    const el = makeEl('section', 'cf-panel cf-matrix');
    const bounds = placePanel(el, { x, y, w, h });

    const head = makeEl('div', 'cf-matrix-head',
      `<div><div class="cf-index"><span class="cf-index-dot"></span><span>${esc(index)}</span></div>` +
      (title ? `<h2 class="cf-matrix-title">${esc(title)}</h2>` : '') + `</div>`
    );
    const grid = makeEl('div', 'cf-matrix-grid');
    grid.style.setProperty('--cf-cols', String(cols));
    const cellEls = items.map((it, i) => {
      const c = makeEl('div', 'cf-matrix-cell',
        `<div class="cf-matrix-idx cf-tabular">${esc(it.index || String(i + 1).padStart(2, '0'))}</div>` +
        `<div class="cf-matrix-metric cf-tabular">${esc(it.metric)}</div>` +
        `<div class="cf-matrix-ctitle">${esc(it.title)}</div>` +
        (it.detail ? `<div class="cf-matrix-detail">${esc(it.detail)}</div>` : '')
      );
      grid.appendChild(c);
      return { el: c, hitAt: it.hitAt != null ? it.hitAt : (startT + 0.1 + i * stagger) };
    });

    el.appendChild(head);
    el.appendChild(grid);
    parent.appendChild(el);

    return {
      el, bounds,
      update(t) {
        const hIn = CF.riseIn(t, startT, { dist: 24, omega: 20 });
        head.style.opacity = hIn.op.toFixed(3);
        head.style.transform = `translate3d(0, ${hIn.y.toFixed(1)}px, 0)`;
        cellEls.forEach((cell) => {
          const r = CF.riseIn(t, cell.hitAt, { dist: 32, omega: 22, zeta: 0.7 });
          cell.el.style.opacity = r.op.toFixed(3);
          cell.el.style.transform = `translate3d(0, ${r.y.toFixed(1)}px, 0) scale(${r.s.toFixed(4)})`;
        });
      },
    };
  }

  // 7. Architectural Media Stage (for photos or frame-locked CF_ASSETS live-action inserts)
  function mediaStage(parent, cfg) {
    const {
      x = 0, y = 0, w = 1280, h = 720,
      src = '', manifest = null, startT = 0, endT = null,
      keyframes = null, mode = 'clamp',
      wipe = null, // e.g. { t0, t1, dir: 'left' }
      captionLeft = '', captionRight = '',
    } = cfg;
    const el = makeEl('div', 'cf-media-stage');
    const bounds = placePanel(el, { x, y, w, h });
    const img = makeEl('img', 'cf-media-img');
    if (src) img.src = src;
    el.appendChild(img);

    const wipeBar = wipe ? makeEl('div', 'cf-media-wipebar') : null;
    if (wipeBar) el.appendChild(wipeBar);

    if (captionLeft || captionRight) {
      el.appendChild(makeEl('div', 'cf-media-caption',
        `<span>${esc(captionLeft)}</span><span>${esc(captionRight)}</span>`
      ));
    }
    parent.appendChild(el);

    let lastSrc = src;
    return {
      el, img, bounds,
      update(t) {
        let speed = 1;
        if (manifest) {
          const seq = keyframes
            ? CF.clipSpeedRamp(t, manifest, { startT, endT, keyframes, mode })
            : CF.blenderSeq(t, manifest, { startT, endT, mode });
          if (seq.src && seq.src !== lastSrc) {
            img.src = seq.src;
            lastSrc = seq.src;
          }
          speed = seq.speed || 1;
          el.style.visibility = seq.visible ? 'visible' : 'hidden';
        }
        if (wipe) {
          const wm = CF.wipeMask(t, wipe.t0, wipe.t1, { dir: wipe.dir || 'left', W: w, H: h });
          el.style.clipPath = wm.clipPath;
          if (wipeBar) {
            wipeBar.style.left = `${wm.barX.toFixed(1)}px`;
            wipeBar.style.top = `${wm.barY.toFixed(1)}px`;
            wipeBar.style.width = `${wm.barW.toFixed(1)}px`;
            wipeBar.style.height = `${wm.barH.toFixed(1)}px`;
            wipeBar.style.opacity = wm.barOp.toFixed(3);
          }
        }
        return { speed };
      },
    };
  }

  // 8. Infinite-Canvas Live-Growing Vector Spine (connects spatial chapters + branches)
  function _catmullPathD(pts, tension = 0.2) {
    if (!pts || pts.length < 2) return '';
    let d = `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
    const k = (1 - tension) / 6;
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[Math.max(0, i - 1)];
      const p1 = pts[i];
      const p2 = pts[i + 1];
      const p3 = pts[Math.min(pts.length - 1, i + 2)];
      const c1x = p1.x + (p2.x - p0.x) * k;
      const c1y = p1.y + (p2.y - p0.y) * k;
      const c2x = p2.x - (p3.x - p1.x) * k;
      const c2y = p2.y - (p3.y - p1.y) * k;
      d += ` C ${c1x.toFixed(1)} ${c1y.toFixed(1)}, ${c2x.toFixed(1)} ${c2y.toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
    }
    return d;
  }

  function _pathCumLengths(pts) {
    const cum = [0];
    for (let i = 1; i < pts.length; i++) {
      cum.push(cum[i - 1] + Math.hypot(pts[i].x - pts[i - 1].x, pts[i].y - pts[i - 1].y));
    }
    return cum;
  }

  function canvasSpine(parent, cfg) {
    const {
      points = [], branches = [], strokeWidth = 3,
      color = 'var(--cf-accent)', ghostColor = 'var(--cf-hairline)',
      showNodes = true, showHead = true,
    } = cfg || {};
    const NS = 'http://www.w3.org/2000/svg';
    const svg = root.document.createElementNS(NS, 'svg');
    svg.setAttribute('class', 'cf-spine-svg');
    svg.setAttribute('width', '1');
    svg.setAttribute('height', '1');

    const mainD = _catmullPathD(points);
    const ghostPath = root.document.createElementNS(NS, 'path');
    ghostPath.setAttribute('d', mainD);
    ghostPath.setAttribute('fill', 'none');
    ghostPath.setAttribute('stroke', ghostColor);
    ghostPath.setAttribute('stroke-width', String(Math.max(1, strokeWidth * 0.55)));
    ghostPath.setAttribute('stroke-dasharray', '6 10');
    svg.appendChild(ghostPath);

    const activePath = root.document.createElementNS(NS, 'path');
    activePath.setAttribute('d', mainD);
    activePath.setAttribute('fill', 'none');
    activePath.setAttribute('stroke', color);
    activePath.setAttribute('stroke-width', String(strokeWidth));
    activePath.setAttribute('stroke-linecap', 'round');
    svg.appendChild(activePath);

    const branchEls = (branches || []).map((bPts) => {
      const bp = root.document.createElementNS(NS, 'path');
      bp.setAttribute('d', _catmullPathD(bPts));
      bp.setAttribute('fill', 'none');
      bp.setAttribute('stroke', color);
      bp.setAttribute('stroke-width', String(Math.max(1.5, strokeWidth * 0.72)));
      bp.setAttribute('stroke-linecap', 'round');
      bp.setAttribute('opacity', '0.78');
      svg.appendChild(bp);
      return { el: bp, pts: bPts, len: 0 };
    });

    const nodeEls = showNodes ? points.map((p) => {
      const c = root.document.createElementNS(NS, 'circle');
      c.setAttribute('cx', p.x.toFixed(1));
      c.setAttribute('cy', p.y.toFixed(1));
      c.setAttribute('r', String(Math.max(6, strokeWidth * 2.4)));
      c.setAttribute('fill', 'var(--cf-ground)');
      c.setAttribute('stroke', color);
      c.setAttribute('stroke-width', '2.5');
      svg.appendChild(c);
      return { el: c, t: p.t ?? 0 };
    }) : [];

    let headDot = null;
    if (showHead && points.length >= 2) {
      headDot = root.document.createElementNS(NS, 'circle');
      headDot.setAttribute('r', String(Math.max(7, strokeWidth * 2.8)));
      headDot.setAttribute('fill', color);
      svg.appendChild(headDot);
    }

    parent.appendChild(svg);

    const cum = _pathCumLengths(points);
    const approxTotal = Math.max(1, cum[cum.length - 1]);
    let measured = false;
    let totalLen = approxTotal;

    function ensureMeasured() {
      if (measured) return;
      try {
        const l = activePath.getTotalLength();
        if (l > 0) totalLen = l;
      } catch (_) {}
      activePath.style.strokeDasharray = `${totalLen.toFixed(1)} ${totalLen.toFixed(1)}`;
      branchEls.forEach((b) => {
        try { b.len = b.el.getTotalLength() || 1; } catch (_) { b.len = 1; }
        b.el.style.strokeDasharray = `${b.len.toFixed(1)} ${b.len.toFixed(1)}`;
      });
      measured = true;
    }

    const xs = points.map(p => p.x), ys = points.map(p => p.y);
    const bounds = points.length
      ? { x: Math.min(...xs) - 40, y: Math.min(...ys) - 40, w: Math.max(...xs) - Math.min(...xs) + 80, h: Math.max(...ys) - Math.min(...ys) + 80 }
      : { x: 0, y: 0, w: 0, h: 0 };

    return {
      el: svg, bounds, alwaysUpdate: true,
      update(t, { pulse = 0 } = {}) {
        ensureMeasured();
        if (points.length < 2) return;
        let frac = 0;
        if (t <= points[0].t) {
          frac = 0;
        } else if (t >= points[points.length - 1].t) {
          frac = 1;
        } else {
          let i = 0;
          while (i + 1 < points.length && points[i + 1].t < t) i++;
          const u = CF.invLerp(t, points[i].t, points[i + 1].t);
          const dist = CF.lerp(cum[i], cum[i + 1], u);
          frac = CF.clamp(dist / approxTotal, 0, 1);
        }
        const drawn = totalLen * frac;
        activePath.style.strokeDashoffset = (totalLen - drawn).toFixed(1);
        activePath.setAttribute('stroke-width', (strokeWidth * (1 + pulse * 0.45)).toFixed(2));

        if (headDot) {
          try {
            const pt = activePath.getPointAtLength(drawn);
            headDot.setAttribute('cx', pt.x.toFixed(1));
            headDot.setAttribute('cy', pt.y.toFixed(1));
            headDot.setAttribute('r', (Math.max(7, strokeWidth * 2.8) * (1 + pulse * 0.35)).toFixed(1));
            headDot.style.opacity = frac > 0.002 ? '1' : '0';
          } catch (_) {}
        }

        nodeEls.forEach((n) => {
          const lit = t >= n.t - 0.05;
          n.el.setAttribute('fill', lit ? color : 'var(--cf-ground)');
          n.el.style.opacity = lit ? '1' : '0.35';
        });

        branchEls.forEach((b) => {
          if (b.pts.length < 2) return;
          const bf = CF.invLerp(t, b.pts[0].t ?? 0, b.pts[b.pts.length - 1].t ?? 1);
          b.el.style.strokeDashoffset = (b.len * (1 - bf)).toFixed(1);
        });
      },
    };
  }

  // 9. Automatic Infinite-Canvas Viewport Culling
  function cullPanels(panels, cam, { W = 1920, H = 1080, margin = 0.32, t = 0, extra = {} } = {}) {
    const view = CF.viewportBounds(cam, { W, H, margin });
    let visibleCount = 0;
    for (const p of (panels || [])) {
      if (!p || !p.el) continue;
      const vis = p.alwaysUpdate || CF.isVisible(p.bounds, view);
      p.el.style.display = vis ? '' : 'none';
      if (vis) {
        visibleCount++;
        if (typeof p.update === 'function') p.update(t, { cam, camX: cam.x, camY: cam.y, ...extra });
      }
    }
    return { view, visibleCount, total: (panels || []).length };
  }

  const CFLayouts = {
    version: '4.0.0',
    CATALOG: [
      'monumentalType',
      'swissAsymmetric',
      'continuousTimeline',
      'metricKineticTicker',
      'typographicPortal',
      'editorialMatrix',
      'mediaStage',
      'canvasSpine',
    ],
    injectBaseStyles,
    createAtmosphere,
    monumentalType,
    swissAsymmetric,
    continuousTimeline,
    metricKineticTicker,
    typographicPortal,
    editorialMatrix,
    mediaStage,
    canvasSpine,
    cullPanels,
  };

  root.CFLayouts = CFLayouts;
  if (typeof module === 'object' && module.exports) module.exports = CFLayouts;
})(typeof window !== 'undefined' ? window : globalThis);
