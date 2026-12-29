/**
 * CineFlow v4.5 Swiss-Industrial Vector Morphing & Climax Engine (engine/cineflow-vectors.js)
 *
 * Zero-dependency, file:// & Node.js compatible library built to eliminate both
 * "text-only PPT slides" and "plastic low-poly 3D CG".
 *
 * Provides:
 * - Deterministic PRNG + pre-baked static canvas film grain (`bakeFilmGrain`, zero SVG feTurbulence CPU lag)
 * - Unified multi-stage particle morphing (`createParticleMorpher`) for continuous 2.5-3.5s visual evolution
 * - Built-in Swiss-industrial vector stage generators:
 *     makeConstellationStage, makeDiamondLatticeStage, makeHorizonDomeStage,
 *     makeWorldMapPoints + llToMap, makeHexShieldCells
 * - Museum-grade drawing primitives (3-tone obsidian / archival paper / single brand accent):
 *     drawPhoton, drawMicrometerDial, drawPolarityWipe, drawEclipseMonument, drawGreatCircleArc
 * - Exact SRT subtitle parser + smooth borderless subtitle sampler (`parseSRT`, `subtitleAt`)
 * - Automatic BGM loudness peak & 4-bar climax locator (`extractPeakClimax`)
 *
 * Exposes `window.CFVectors` in browsers and `module.exports` in Node.js.
 */
(function (root) {
  'use strict';

  const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
  const lerp = (a, b, t) => a + (b - a) * t;
  const invLerp = (a, b, v) => (b === a ? 0 : clamp((v - a) / (b - a), 0, 1));
  const smooth = (a, b, x) => {
    const t = invLerp(a, b, x);
    return t * t * (3 - 2 * t);
  };
  const easeOutExpo = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : 1 - Math.pow(2, -10 * x));
  const easeInOutCubic = (x) => {
    const t = clamp(x, 0, 1);
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  };
  const easeOutQuint = (x) => 1 - Math.pow(1 - clamp(x, 0, 1), 5);

  function mulberry32(seed = 20081118) {
    let a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  /**
   * Pre-bake a lightweight monochrome film-print grain PNG data URL once on startup.
   * Replaces per-frame SVG feTurbulence filters that throttle headless Chromium rendering by 5x-10x.
   */
  function bakeFilmGrain(targetEl, { size = 128, seed = 99173, opacity = 0.032, bgSize = 160 } = {}) {
    if (typeof root.document === 'undefined') return null;
    const c = root.document.createElement('canvas');
    c.width = size;
    c.height = size;
    const ctx = c.getContext('2d');
    const img = ctx.createImageData(size, size);
    const rng = mulberry32(seed);
    for (let i = 0; i < img.data.length; i += 4) {
      const v = (rng() * 255) | 0;
      img.data[i] = v;
      img.data[i + 1] = v;
      img.data[i + 2] = v;
      img.data[i + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    const url = c.toDataURL('image/png');
    if (targetEl && targetEl.style) {
      targetEl.style.backgroundImage = `url(${url})`;
      targetEl.style.backgroundSize = `${bgSize}px ${bgSize}px`;
      targetEl.style.opacity = String(opacity);
    }
    return url;
  }

  /**
   * Minimalist continent silhouette test for equirectangular dotted world maps.
   */
  function isLand(lat, lon) {
    const shapes = [
      [58, -125, 13, 28], [46, -102, 14, 24], [34, -98, 10, 18], [22, -101, 7, 7], [63, -150, 7, 14], [70, -40, 8, 14],
      [2, -68, 10, 12], [-10, -56, 13, 15], [-26, -61, 12, 9], [-44, -69, 10, 4],
      [54, 15, 10, 18], [44, 6, 7, 13], [63, 18, 7, 11], [54, -2, 4, 4],
      [21, 14, 14, 26], [4, 24, 12, 18], [-15, 25, 14, 12], [-29, 24, 6, 6], [-19, 47, 5, 2],
      [61, 86, 13, 52], [44, 72, 13, 30], [34, 106, 13, 19], [23, 79, 11, 10], [24, 46, 8, 10], [16, 102, 8, 7], [36, 138, 6, 4], [-2, 114, 5, 12],
      [-25, 134, 10, 17], [-41, 173, 4, 3]
    ];
    for (let i = 0; i < shapes.length; i++) {
      const [la, lo, rla, rlo] = shapes[i];
      if (((lat - la) / rla) ** 2 + ((lon - lo) / rlo) ** 2 <= 1.0) return true;
    }
    return false;
  }

  function llToMap(lat, lon, { ox = 1070, oy = 635, w = 1340, h = 620 } = {}) {
    return {
      x: ox + ((lon / 180) * 0.5) * w,
      y: oy - ((lat / 85) * 0.5) * h
    };
  }

  function makeWorldMapPoints({ ox = 1070, oy = 635, w = 1340, h = 620, stepLat = 3.6, stepLon = 3.8, seed = 2008 } = {}) {
    const rng = mulberry32(seed);
    const pts = [];
    for (let lat = -58; lat <= 74; lat += stepLat) {
      for (let lon = -168; lon <= 176; lon += stepLon) {
        if (isLand(lat, lon)) {
          const p = llToMap(lat, lon, { ox, oy, w, h });
          pts.push({ x: p.x, y: p.y, lat, lon, r: 2.0 + (rng() > 0.82 ? 1.1 : 0), isAccent: rng() > 0.92 });
        }
      }
    }
    return pts;
  }

  /**
   * Stage Generator A: N-Spoke Radial Constellation (Apple Intention aesthetic)
   */
  function makeConstellationStage(count, { cx = 1240, cy = 530, spokes = 18, innerR = 44, outerR = 390, seed = 101 } = {}) {
    const rng = mulberry32(seed);
    const out = new Array(count);
    for (let i = 0; i < count; i++) {
      const spoke = i % spokes;
      const isCore = i < Math.floor(count * 0.28);
      const ang = (spoke / spokes) * Math.PI * 2 + (rng() - 0.5) * 0.22;
      const rad = isCore ? innerR + rng() * (outerR * 0.32) : (innerR + outerR * 0.34) + rng() * (outerR * 0.56);
      out[i] = {
        x: cx + Math.cos(ang) * rad,
        y: cy + Math.sin(ang) * rad,
        cx, cy, ang, rad, spoke, isCore,
        speed: (isCore ? 0.24 : 0.09) * (0.7 + rng() * 0.6)
      };
    }
    return out;
  }

  /**
   * Stage Generator B: Isometric Optical Diamond Refraction Lattice (breaks static holds cleanly)
   */
  function makeDiamondLatticeStage(count, { cx = 700, cy = 560, cols = 30, dx = 24, dy = 14.5 } = {}) {
    const rows = Math.ceil(count / cols);
    const out = new Array(count);
    for (let i = 0; i < count; i++) {
      const gx = (i % cols) - (cols - 1) * 0.5;
      const gy = Math.floor(i / cols) - (rows - 1) * 0.5;
      out[i] = {
        x: cx + (gx - gy) * dx,
        y: cy + (gx + gy) * dy
      };
    }
    return out;
  }

  /**
   * Stage Generator C: Full-Width Multi-Tier Protective Horizon Dome
   */
  function makeHorizonDomeStage(count, { cx = 960, cy = 1235, baseR = 760, tiers = 5, tierGap = 58, startAng = -Math.PI * 0.80, endAng = -Math.PI * 0.20 } = {}) {
    const perTier = Math.max(1, count / tiers);
    const out = new Array(count);
    for (let i = 0; i < count; i++) {
      const tier = i % tiers;
      const frac = (Math.floor(i / tiers) + 0.5) / perTier;
      const ang = lerp(startAng, endAng, frac);
      const rad = baseR + tier * tierGap;
      out[i] = {
        x: cx + Math.cos(ang) * rad,
        y: cy + Math.sin(ang) * rad,
        cx, cy, tier, ang, rad
      };
    }
    return out;
  }

  /**
   * Sculpted Architectural Hexagonal Shield Cells
   */
  function makeHexShieldCells({ hexR = 36, maxHalfW = 340, yMin = -310, yMax = 350, seed = 404 } = {}) {
    const rng = mulberry32(seed);
    const hx = hexR * 1.78;
    const hy = hexR * 1.54;
    const cells = [];
    for (let q = -6; q <= 6; q++) {
      for (let r = -6; r <= 6; r++) {
        const x = hx * (q + r * 0.5);
        const y = hy * r;
        const normY = y / maxHalfW;
        const maxW = maxHalfW * (1 - Math.max(0, normY) * 0.62) * (normY < -0.5 ? 0.85 : 1.0);
        if (Math.abs(x) <= maxW && y >= yMin && y <= yMax) {
          const dist = Math.hypot(x, y);
          cells.push({
            x, y, dist, ang: Math.atan2(y, x),
            filled: (Math.abs(q + r) % 3 === 0) || dist < hexR * 2.5,
            tone: rng(),
            isCenter: dist < hexR * 2.3
          });
        }
      }
    }
    return cells;
  }

  /**
   * Unified Multi-Stage Particle Morpher: chains arbitrary named stages smoothly along timeline `t`.
   * Example keyframes:
   *   [{ t: 4.2, stage: 'ring' }, { t: 9.6, dur: 0.9, stage: 'lattice' }, { t: 12.4, dur: 0.9, stage: 'dome' }]
   */
  function createParticleMorpher(count, stageMap, keyframes) {
    const keys = (keyframes || []).slice().sort((a, b) => a.t - b.t);
    function sampleStage(name, idx, t) {
      const arr = stageMap[name];
      if (!arr || !arr.length) return { x: 0, y: 0 };
      const pt = arr[idx % arr.length];
      if (typeof pt.speed === 'number' && typeof pt.cx === 'number') {
        const a = pt.ang + t * pt.speed;
        return { x: pt.cx + Math.cos(a) * pt.rad, y: pt.cy + Math.sin(a) * pt.rad };
      }
      if (typeof pt.tier === 'number' && typeof pt.cx === 'number') {
        const a = pt.ang + Math.sin(t * 0.7 + pt.tier) * 0.04;
        return { x: pt.cx + Math.cos(a) * pt.rad, y: pt.cy + Math.sin(a) * pt.rad };
      }
      return { x: pt.x, y: pt.y };
    }

    return {
      count,
      posAt(idx, t) {
        if (!keys.length) return { x: 0, y: 0 };
        let cur = sampleStage(keys[0].stage, idx, t);
        for (let k = 1; k < keys.length; k++) {
          const kf = keys[k];
          const dur = kf.dur || 0.85;
          if (t <= kf.t) break;
          const u = easeInOutCubic(invLerp(kf.t, kf.t + dur, t));
          const nxt = sampleStage(kf.stage, idx, t);
          cur = { x: lerp(cur.x, nxt.x, u), y: lerp(cur.y, nxt.y, u) };
        }
        return cur;
      }
    };
  }

  /**
   * Draw signature Hero Seed Photon (restrained single accent core + pure white center).
   */
  function drawPhoton(ctx, x, y, r = 6.5, pulse = 0, accentHex = '#e62b1e') {
    const haloR = r * (4.2 + pulse * 2.2);
    const g = ctx.createRadialGradient(x, y, 0, x, y, haloR);
    g.addColorStop(0, 'rgba(230, 43, 30, 0.58)');
    g.addColorStop(0.45, 'rgba(230, 43, 30, 0.14)');
    g.addColorStop(1, 'rgba(230, 43, 30, 0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(x, y, haloR, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = accentHex;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = '#ffffff';
    ctx.beginPath();
    ctx.arc(x, y, r * 0.38, 0, Math.PI * 2);
    ctx.fill();
  }

  /**
   * Draw partial quadratic Bezier great-circle arc with leading white photon tip.
   */
  function drawGreatCircleArc(ctx, pa, pb, u, { accent = true, accentColor = 'rgba(230,43,30,0.88)', neutralColor = 'rgba(243,242,238,0.48)', liftMax = 215 } = {}) {
    if (u <= 0.005) return;
    const dist = Math.hypot(pb.x - pa.x, pb.y - pa.y);
    const cx = (pa.x + pb.x) * 0.5;
    const cy = (pa.y + pb.y) * 0.5 - Math.min(liftMax, dist * 0.28);
    const steps = 28;
    ctx.strokeStyle = accent ? accentColor : neutralColor;
    ctx.lineWidth = accent ? 1.75 : 1.1;
    ctx.beginPath();
    for (let s = 0; s <= steps; s++) {
      const f = (s / steps) * u;
      const omt = 1 - f;
      const px = omt * omt * pa.x + 2 * omt * f * cx + f * f * pb.x;
      const py = omt * omt * pa.y + 2 * omt * f * cy + f * f * pb.y;
      if (s === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.stroke();
    if (u > 0.05 && u < 0.99) {
      const omt = 1 - u;
      const tx = omt * omt * pa.x + 2 * omt * u * cx + u * u * pb.x;
      const ty = omt * omt * pa.y + 2 * omt * u * cy + u * u * pb.y;
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      ctx.arc(tx, ty, 2.8, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  /**
   * Draw Laser-Unzip Vertical Polarity Wipe (Dark Obsidian <-> Warm Archival Paper White).
   */
  function drawPolarityWipe(ctx, w, h, cx, u, fillColor = '#f3f1ec', seamColor = '#e62b1e') {
    if (u <= 0.002) return;
    const halfW = easeInOutCubic(clamp(u, 0, 1)) * w * 0.65;
    ctx.fillStyle = fillColor;
    ctx.fillRect(cx - halfW, 0, halfW * 2, h);
    if (u < 0.96) {
      ctx.strokeStyle = seamColor;
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      ctx.moveTo(cx - halfW, 0); ctx.lineTo(cx - halfW, h);
      ctx.moveTo(cx + halfW, 0); ctx.lineTo(cx + halfW, h);
      ctx.stroke();
    }
  }

  /**
   * Draw BGM Peak Climax Solar Eclipse Monument (the #1 visual climax anchor of a symphony-paced film).
   */
  function drawEclipseMonument(ctx, cx, cy, t, {
    startT = 41.16,
    endT = 47.95,
    peakHits = [41.16, 43.56, 45.14],
    radius = 306,
    rays = 72,
    orbitals = 11,
    pulse = 0,
    accentHex = '#e62b1e'
  } = {}) {
    const enterU = easeOutExpo(invLerp(startT, startT + 1.2, t));
    const collapseU = easeInOutCubic(invLerp(endT - 1.0, endT, t));
    const scaleAll = 1 - collapseU * 0.94;
    if (scaleAll <= 0.01 || enterU <= 0.005) return;

    let punch = 0;
    for (let i = 0; i < peakHits.length; i++) {
      const dt = t - peakHits[i];
      if (dt >= 0 && dt < 1.1) punch += Math.exp(-dt * 5.3) * (i === 0 ? 0.14 : 0.10);
    }

    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(1 + punch, 1 + punch);

    const coronaR = (radius * 1.9 + pulse * 64 + punch * 400) * enterU * scaleAll;
    const corona = ctx.createRadialGradient(0, 0, radius * 0.68 * scaleAll, 0, 0, Math.max(2, coronaR));
    corona.addColorStop(0, 'rgba(230, 43, 30, 0.68)');
    corona.addColorStop(0.32, 'rgba(230, 43, 30, 0.25)');
    corona.addColorStop(0.68, 'rgba(230, 43, 30, 0.05)');
    corona.addColorStop(1, 'rgba(230, 43, 30, 0)');
    ctx.fillStyle = corona;
    ctx.beginPath();
    ctx.arc(0, 0, Math.max(1, coronaR), 0, Math.PI * 2);
    ctx.fill();

    // Precision architectural corona rays
    for (let i = 0; i < rays; i++) {
      const a = (i / rays) * Math.PI * 2 + (t - startT) * 0.05;
      const major = i % 6 === 0;
      const mid = i % 3 === 0;
      const r0 = (radius + 9) * enterU * scaleAll;
      const len = (major ? radius * 1.04 : mid ? radius * 0.55 : radius * 0.25) * enterU * (0.85 + pulse * 0.25 + punch * 1.5) * scaleAll;
      ctx.strokeStyle = major ? 'rgba(230,43,30,0.85)' : mid ? 'rgba(243,242,238,0.38)' : 'rgba(243,242,238,0.15)';
      ctx.lineWidth = major ? 2.0 : 0.95;
      ctx.beginPath();
      ctx.moveTo(Math.cos(a) * r0, Math.sin(a) * r0);
      ctx.lineTo(Math.cos(a) * (r0 + len), Math.sin(a) * (r0 + len));
      ctx.stroke();
    }

    // Full-bleed cathedral orbital ellipses
    for (let i = 0; i < orbitals; i++) {
      const ang = (i / orbitals) * Math.PI + (t - startT) * (0.075 + (i % 3) * 0.02);
      const rx = (radius * 1.7 + (i % 4) * 95) * enterU * scaleAll;
      const ry = (radius * 0.68 + (i % 5) * 44) * enterU * scaleAll;
      ctx.save();
      ctx.rotate(ang);
      ctx.strokeStyle = i % 3 === 0 ? 'rgba(230,43,30,0.48)' : 'rgba(243,242,238,0.18)';
      ctx.lineWidth = i % 3 === 0 ? 1.4 : 0.9;
      ctx.beginPath();
      ctx.ellipse(0, 0, Math.max(1, rx), Math.max(1, ry), 0, 0, Math.PI * 2);
      ctx.stroke();
      const pa = t * (0.85 + i * 0.09) + i * 1.4;
      ctx.fillStyle = i % 2 === 0 ? '#ffffff' : accentHex;
      ctx.beginPath();
      ctx.arc(Math.cos(pa) * rx, Math.sin(pa) * ry, 3.0 * scaleAll, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    // Velvet-black eclipse core + luminous rim + incandescent crescent
    const R = (radius + pulse * 8) * enterU * scaleAll;
    ctx.fillStyle = '#08090c';
    ctx.beginPath(); ctx.arc(0, 0, Math.max(1, R - 4), 0, Math.PI * 2); ctx.fill();

    ctx.strokeStyle = 'rgba(230,43,30,0.42)';
    ctx.lineWidth = 18 * scaleAll;
    ctx.beginPath(); ctx.arc(0, 0, Math.max(1, R), 0, Math.PI * 2); ctx.stroke();

    ctx.strokeStyle = accentHex;
    ctx.lineWidth = 4.5 * scaleAll;
    ctx.beginPath(); ctx.arc(0, 0, Math.max(1, R), 0, Math.PI * 2); ctx.stroke();

    ctx.save();
    ctx.rotate(-Math.PI * 0.5 + (t - startT) * 0.22);
    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 2.6 * scaleAll;
    ctx.beginPath(); ctx.arc(0, 0, Math.max(1, R), -0.68, 0.68); ctx.stroke();
    ctx.beginPath(); ctx.arc(0, 0, Math.max(1, R), Math.PI - 0.42, Math.PI + 0.42); ctx.stroke();
    ctx.restore();

    ctx.strokeStyle = 'rgba(243,242,238,0.22)';
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.arc(0, 0, Math.max(1, R * 0.88), 0, Math.PI * 2); ctx.stroke();

    // Dual expanding shockwaves on climax hits
    peakHits.forEach((ht) => {
      const dt = t - ht;
      if (dt > 0 && dt < 1.65) {
        const wR = R + dt * 520;
        const wa = clamp(1 - dt / 1.65, 0, 1);
        ctx.strokeStyle = `rgba(255,255,255,${(wa * 0.68).toFixed(3)})`;
        ctx.lineWidth = 1.8;
        ctx.beginPath(); ctx.arc(0, 0, wR, 0, Math.PI * 2); ctx.stroke();
        ctx.strokeStyle = `rgba(230,43,30,${(wa * 0.85).toFixed(3)})`;
        ctx.lineWidth = 1.2;
        ctx.beginPath(); ctx.arc(0, 0, wR * 0.94, 0, Math.PI * 2); ctx.stroke();
      }
    });

    ctx.restore();
  }

  /**
   * Parse standard .srt subtitle text into deterministic [[t0, t1, text], ...] tuples.
   */
  function parseSRT(srtText) {
    if (!srtText) return [];
    const blocks = String(srtText).replace(/\r\n/g, '\n').trim().split(/\n\s*\n/);
    const cues = [];
    const tsRe = /(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})/;
    for (let i = 0; i < blocks.length; i++) {
      const lines = blocks[i].split('\n').map((l) => l.trim()).filter(Boolean);
      const tLineIdx = lines.findIndex((l) => tsRe.test(l));
      if (tLineIdx < 0) continue;
      const m = lines[tLineIdx].match(tsRe);
      const t0 = (+m[1]) * 3600 + (+m[2]) * 60 + (+m[3]) + (+m[4]) / 1000;
      const t1 = (+m[5]) * 3600 + (+m[6]) * 60 + (+m[7]) + (+m[8]) / 1000;
      const text = lines.slice(tLineIdx + 1).join(' ');
      if (text) cues.push([t0, t1, text]);
    }
    return cues;
  }

  function subtitleAt(cues, t, { fadeIn = 0.14, fadeOut = 0.12 } = {}) {
    if (!cues || !cues.length) return { text: '', opacity: 0 };
    for (let i = 0; i < cues.length; i++) {
      const [t0, t1, text] = cues[i];
      if (t >= t0 && t < t1) {
        const aIn = smooth(t0, t0 + fadeIn, t);
        const aOut = 1 - smooth(t1 - fadeOut, t1, t);
        return { text, opacity: aIn * aOut };
      }
    }
    return { text: '', opacity: 0 };
  }

  /**
   * Locate the exact BGM loudness peak window and top non-overlapping energy climaxes
   * inside a film duration, so the storyboard reserves its #1 monumental frame for the true musical climax.
   */
  function extractPeakClimax(musicGrid, maxDur = 66.0, minGapSec = 6.0) {
    if (!musicGrid || !Array.isArray(musicGrid.energy_curve) || !musicGrid.energy_curve.length) {
      return { peakSec: maxDur * 0.68, peakDb: -6, topPeaks: [], climaxSections: [] };
    }
    const ec = musicGrid.energy_curve.filter((pt) => pt.sec >= 4.0 && pt.sec <= maxDur);
    const sorted = ec.slice().sort((a, b) => b.db - a.db);
    const topPeaks = [];
    for (let i = 0; i < sorted.length && topPeaks.length < 3; i++) {
      const cand = sorted[i];
      if (topPeaks.every((p) => Math.abs(p.sec - cand.sec) >= minGapSec)) {
        topPeaks.push({ sec: cand.sec, db: cand.db });
      }
    }
    topPeaks.sort((a, b) => a.sec - b.sec);
    const climaxSections = (musicGrid.sections || []).filter((s) => s.start_sec < maxDur && s.role === 'climax');
    const strongest = sorted[0] || { sec: maxDur * 0.68, db: -6 };
    return {
      peakSec: strongest.sec,
      peakDb: strongest.db,
      topPeaks,
      climaxSections
    };
  }

  const CFVectors = {
    version: '4.5',
    mulberry32,
    bakeFilmGrain,
    isLand,
    llToMap,
    makeWorldMapPoints,
    makeConstellationStage,
    makeDiamondLatticeStage,
    makeHorizonDomeStage,
    makeHexShieldCells,
    createParticleMorpher,
    drawPhoton,
    drawGreatCircleArc,
    drawPolarityWipe,
    drawEclipseMonument,
    parseSRT,
    subtitleAt,
    extractPeakClimax
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = CFVectors;
  } else {
    root.CFVectors = CFVectors;
  }
})(typeof window !== 'undefined' ? window : globalThis);
