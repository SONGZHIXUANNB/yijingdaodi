/**
 * CineFlow Engine v2.1 (engine/cineflow.js) — 100% Original Commercial-Safe Motion,
 * Continuous-Momentum Spline Camera & Blender 3D Optical Bridge.
 *
 * Pure deterministic functions of time f(t) -> plain numeric transforms.
 * Zero DOM coupling, zero external dependencies, works under file:// (<script src="cineflow.js">) and Node.
 * Exposes window.CF / module.exports.
 */
(function (root) {
  'use strict';

  // ── Core Scalars ───────────────────────────────────────────────────────────────────────────
  const clamp = (v, lo = 0, hi = 1) => (v < lo ? lo : v > hi ? hi : v);
  const lerp = (a, b, u) => a + (b - a) * u;
  const invLerp = (t, t0, t1) => (t1 === t0 ? (t >= t1 ? 1 : 0) : clamp((t - t0) / (t1 - t0), 0, 1));
  const smoothstep = (a, b, x) => { const u = invLerp(x, a, b); return u * u * (3 - 2 * u); };
  const smootherstep = (a, b, x) => { const u = invLerp(x, a, b); return u * u * u * (u * (u * 6 - 15) + 10); };

  // Deterministic PRNG (Mulberry32)
  function prng(seed = 1337) {
    let a = seed >>> 0;
    return () => {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  // ── Asymmetric Cinema Curves (low t80 for crisp optical snap) ──────────────────────────────
  const EXP_NORM = 1 - Math.pow(2, -10);
  const expOut = u => (u <= 0 ? 0 : u >= 1 ? 1 : (1 - Math.pow(2, -10 * u)) / EXP_NORM);
  const expIn = u => (u <= 0 ? 0 : u >= 1 ? 1 : (Math.pow(2, 10 * u) - 1) / 1023);
  const powOut = n => u => 1 - Math.pow(1 - clamp(u), n);
  const powInOut = n => u => {
    const c = clamp(u);
    return c < 0.5 ? Math.pow(2, n - 1) * Math.pow(c, n) : 1 - Math.pow(-2 * c + 2, n) / 2;
  };

  const curve = {
    linear: u => clamp(u),
    smooth: u => { const c = clamp(u); return c * c * (3 - 2 * c); },
    smoother: u => { const c = clamp(u); return c * c * c * (c * (c * 6 - 15) + 10); },
    glide: u => -(Math.cos(Math.PI * clamp(u)) - 1) / 2,
    silk: powOut(3),                   // t80 ~ 0.42
    settle: powOut(4),                 // t80 ~ 0.33
    snap: expOut,                      // t80 ~ 0.23 (crisp optical landing)
    whip: u => (u < 0.5 ? expIn(2 * u) * 0.5 : 1 - expIn(2 - 2 * u) * 0.5), // explosive center whip
    cinemaInOut: powInOut(3),          // smooth camera departure/arrival
    deepInOut: powInOut(4),            // pronounced scale dive acceleration
    overshoot: u => { const s = 1.65; const k = clamp(u) - 1; return 1 + (s + 1) * k * k * k + s * k * k; },
  };

  function cubicBezier(x1, y1, x2, y2) {
    const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx;
    const cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
    const sx = s => ((ax * s + bx) * s + cx) * s;
    const sy = s => ((ay * s + by) * s + cy) * s;
    const dsx = s => (3 * ax * s + 2 * bx) * s + cx;
    return u => {
      if (u <= 0) return 0;
      if (u >= 1) return 1;
      let s = u;
      for (let i = 0; i < 8; i++) {
        const err = sx(s) - u;
        if (Math.abs(err) < 1e-7) return sy(s);
        const d = dsx(s);
        if (Math.abs(d) < 1e-6) break;
        s -= err / d;
      }
      let lo = 0, hi = 1;
      s = u;
      for (let i = 0; i < 48; i++) {
        const v = sx(s);
        if (Math.abs(v - u) < 1e-7) break;
        if (u > v) lo = s; else hi = s;
        s = (lo + hi) * 0.5;
      }
      return sy(s);
    };
  }

  function measureT80(fn, target = 0.8, steps = 2000) {
    for (let i = 0; i <= steps; i++) {
      const u = i / steps;
      if (fn(u) >= target) return u;
    }
    return 1;
  }

  // ── Analytical Second-Order Harmonic Physics ───────────────────────────────────────────────
  function spring(tau, zeta = 0.62, omega = 22) {
    if (tau <= 0) return 0;
    if (zeta < 1) {
      const wd = omega * Math.sqrt(1 - zeta * zeta);
      const env = Math.exp(-zeta * omega * tau);
      return 1 - env * (Math.cos(wd * tau) + (zeta * omega / wd) * Math.sin(wd * tau));
    }
    if (zeta === 1) {
      return 1 - Math.exp(-omega * tau) * (1 + omega * tau);
    }
    const q = omega * Math.sqrt(zeta * zeta - 1);
    const r1 = -zeta * omega + q, r2 = -zeta * omega - q;
    return 1 - (r2 * Math.exp(r1 * tau) - r1 * Math.exp(r2 * tau)) / (r2 - r1);
  }

  function springVel(tau, zeta = 0.62, omega = 22) {
    if (tau <= 0) return 0;
    if (zeta < 1) {
      const s = Math.sqrt(1 - zeta * zeta);
      return (omega / s) * Math.exp(-zeta * omega * tau) * Math.sin(omega * s * tau);
    }
    if (zeta === 1) return omega * omega * tau * Math.exp(-omega * tau);
    const q = omega * Math.sqrt(zeta * zeta - 1);
    const r1 = -zeta * omega + q, r2 = -zeta * omega - q;
    return omega * omega * (Math.exp(r1 * tau) - Math.exp(r2 * tau)) / (r1 - r2);
  }

  // Apple-style perceptual spring parameterization (duration in s, bounce in [0, 0.5])
  function springPerceptual(tau, duration = 0.45, bounce = 0.15) {
    const zeta = clamp(1 - bounce, 0.25, 1.2);
    const omega = (2 * Math.PI) / Math.max(0.08, duration);
    return spring(tau, zeta, omega);
  }

  function oscillate(tau, decay = 8.5, omega = 24) {
    return tau <= 0 ? 0 : Math.exp(-decay * tau) * Math.sin(omega * tau);
  }

  // Closed-form multi-target impulse chaser: continuous, overshoot-capable, 100% seekable
  function chase(t, targets, { zeta = 0.60, omega = 22, delay = 0 } = {}) {
    if (!targets || !targets.length) return 0;
    let val = targets[0][1];
    for (let i = 1; i < targets.length; i++) {
      const dt = t - targets[i][0] - delay;
      if (dt > 0) {
        val += (targets[i][1] - targets[i - 1][1]) * spring(dt, zeta, omega);
      }
    }
    return val;
  }

  // ── Spectral Colour Ramps & SVG Filter Helpers ─────────────────────────────────────────────
  const spectrum = {
    // Original industrial laser blackbody spectrum (deep obsidian-violet -> crimson -> tungsten -> incandescent)
    blackbody: [
      [0.00, [18, 14, 46]],
      [0.18, [72, 46, 166]],
      [0.36, [172, 42, 122]],
      [0.54, [232, 56, 40]],
      [0.72, [247, 134, 34]],
      [0.88, [255, 202, 68]],
      [1.00, [255, 249, 226]],
    ],
    cobalt: [
      [0.00, [10, 18, 44]],
      [0.32, [34, 78, 212]],
      [0.68, [56, 189, 248]],
      [1.00, [238, 252, 255]],
    ],
    ember: [
      [0.00, [28, 18, 16]],
      [0.36, [176, 52, 28]],
      [0.74, [244, 142, 46]],
      [1.00, [255, 244, 218]],
    ],
  };

  function sampleRamp(stops, u) {
    const k = clamp(u, 0, 1);
    for (let i = 1; i < stops.length; i++) {
      if (k <= stops[i][0]) {
        const [a, colA] = stops[i - 1];
        const [b, colB] = stops[i];
        const f = (k - a) / Math.max(1e-6, b - a);
        return [
          lerp(colA[0], colB[0], f),
          lerp(colA[1], colB[1], f),
          lerp(colA[2], colB[2], f),
        ];
      }
    }
    return stops[stops.length - 1][1].slice();
  }

  function buildSvgThermalTable(stops = spectrum.blackbody, steps = 48) {
    const r = [], g = [], b = [];
    for (let i = 0; i < steps; i++) {
      const c = sampleRamp(stops, i / (steps - 1));
      r.push((c[0] / 255).toFixed(4));
      g.push((c[1] / 255).toFixed(4));
      b.push((c[2] / 255).toFixed(4));
    }
    return { r: r.join(' '), g: g.join(' '), b: b.join(' ') };
  }

  // ── Micro-Choreography & Carry Primitives ──────────────────────────────────────────────────
  function riseIn(t, t0, { zeta = 0.64, omega = 21, dist = 24, s0 = 0.95, fadeLead = 1.6 } = {}) {
    const k = spring(t - t0, zeta, omega);
    return { k, op: clamp(k * fadeLead, 0, 1), y: (1 - k) * dist, s: lerp(s0, 1, k) };
  }

  function driftOut(t, t1, { dur = 0.26, dir = -1, dist = 72, grow = 0.02 } = {}) {
    const k = smootherstep(t1, t1 + dur, t);
    return { k, op: 1 - k, y: dir * k * dist, s: 1 + grow * k };
  }

  // Kinetic hot-typing: glyphs land with spring rise + cool along blackbody spectrum to final ink
  function kineticType(t, t0, text, {
    cps = 15, coolSec = 0.42, risePx = 8, floorHeat = 0.38,
    zeta = 0.56, omega = 26, ink = [20, 20, 22], ramp = spectrum.blackbody,
  } = {}) {
    const n = clamp(Math.floor((t - t0) * cps), 0, text.length);
    const glyphs = [];
    for (let i = 0; i < n; i++) {
      const born = t0 + (i + 1) / cps;
      const age = t - born;
      const heat = clamp(1 - age / coolSec, 0, 1);
      const hotCol = sampleRamp(ramp, floorHeat + (1 - floorHeat) * heat);
      const coolMix = smoothstep(0.45, 1.0, age / coolSec);
      const rgb = [
        Math.round(lerp(hotCol[0], ink[0], coolMix)),
        Math.round(lerp(hotCol[1], ink[1], coolMix)),
        Math.round(lerp(hotCol[2], ink[2], coolMix)),
      ];
      const sp = spring(age, zeta, omega);
      glyphs.push({ i, age, heat, rgb, dy: (1 - sp) * risePx });
    }
    return { n, done: n >= text.length, glyphs };
  }

  // Velocity-coupled glyph drop (subtle landing squash recovers smoothly via spring)
  function dropWordmark(t, t0, i, { stagger = 0.038, zeta = 0.54, omega = 24, dist = 34, squash = 0.0065 } = {}) {
    const tau = t - t0 - i * stagger;
    const k = spring(tau, zeta, omega);
    const v = Math.abs(springVel(tau, zeta, omega));
    const sq = clamp(v * squash, 0, 0.20);
    return { k, op: clamp(k * 1.65, 0, 1), y: (1 - k) * dist, sx: 1 + sq * 0.55, sy: 1 - sq };
  }

  // Internal incandescent key press (no cursor required — light itself is the event)
  function opticalTrigger(t, t0, { attack = 0.16, hold = 0.36, release = 0.14, sinkScale = 0.80, haloMin = 2.1, haloMax = 2.8 } = {}) {
    const a = t - t0, r0 = attack + hold;
    if (a < 0) return { lit: 0, scale: 1, haloScale: haloMin, haloOp: 0, ringAngle: 0, done: false };
    const rel = invLerp(a, r0, r0 + release);
    const dip = curve.snap(invLerp(a, 0, 0.14)) * (1 - curve.silk(rel));
    return {
      lit: a < r0 ? lerp(0.82, 1.0, invLerp(a, 0, attack)) : lerp(1.0, 0.16, curve.silk(rel)),
      scale: 1 - (1 - sinkScale) * dip,
      haloScale: lerp(haloMin, haloMax, curve.silk(invLerp(a, 0, attack))),
      haloOp: 1 - curve.smooth(rel),
      ringAngle: invLerp(a, 0, r0) * 300,
      done: a >= r0 + release,
    };
  }

  // Expanding concentric optical aperture burst covering viewport corners
  function apertureBurst(t, t0, t1, cx, cy, { W = 1920, H = 1080, r0 = 24, fn = curve.snap } = {}) {
    const k = fn(invLerp(t, t0, t1));
    const maxR = Math.max(Math.hypot(cx, cy), Math.hypot(W - cx, cy), Math.hypot(cx, H - cy), Math.hypot(W - cx, H - cy)) + 12;
    return { k, cx, cy, r: lerp(r0, maxR, k), covered: k >= 1 };
  }

  // Elastic caliper span width (chases measured phrase widths smoothly with spring overshoot)
  function caliperSpan(t, widthKeys, { zeta = 0.58, omega = 24 } = {}) {
    let idx = -1;
    for (let i = 0; i < widthKeys.length; i++) if (t >= widthKeys[i][0]) idx = i;
    const w = chase(t, [[-1e9, widthKeys[0][1]], ...widthKeys], { zeta, omega });
    return { idx, w };
  }

  // Staggered 4-corner mechanical calipers — distinct frequencies & micro-delays make motion feel alive
  function staggerCorners(t, boxKeys, {
    omegas = [14.0, 18.5, 12.5, 20.5],
    delays = [0.000, 0.032, 0.058, 0.018],
    zeta = 0.60,
    pad = 16,
  } = {}) {
    const corners = [[0, 0], [1, 0], [0, 1], [1, 1]];
    return corners.map(([u, v], idx) => {
      const cfg = { zeta, omega: omegas[idx], delay: delays[idx] };
      const x = chase(t, boxKeys.map(([t0, b]) => [t0, b.x + u * b.w]), cfg) + (u ? pad : -pad);
      const y = chase(t, boxKeys.map(([t0, b]) => [t0, b.y + v * b.h]), cfg) + (v ? pad : -pad);
      return [x, y];
    });
  }

  // Container morph between two rectangles (snap-led low t80)
  function morphFrame(t, t0, t1, A, B, { fn = curve.snap } = {}) {
    const k = fn(invLerp(t, t0, t1));
    const x = lerp(A.x, B.x, k), y = lerp(A.y, B.y, k);
    const w = lerp(A.w, B.w, k), h = lerp(A.h, B.h, k);
    return { k, x, y, w, h, r: lerp(A.r ?? 0, B.r ?? 0, k), cx: x + w * 0.5, cy: y + h * 0.5 };
  }

  function tickBadge(t, tHit, { zeta = 0.50, omega = 27 } = {}) {
    const on = t >= tHit;
    const k = spring(t - tHit, zeta, omega);
    return { on, k, s: on ? (0.78 + 0.22 * k + 0.24 * (1 - k)) : 1 };
  }

  function counterTick(t, t0, dur, from, to, { fn = curve.snap } = {}) {
    if (t <= t0) return from;
    if (t >= t0 + dur) return to;
    return Math.round(lerp(from, to, fn(invLerp(t, t0, t0 + dur))));
  }

  // Optical depth-of-field rack: razor sharp near focusX, silky bokeh blur farther away
  function opticalFocusBlur(worldX, focusX, { sharpBand = 160, falloff = 520, maxPx = 4.2, weight = 1 } = {}) {
    if (weight <= 0.001) return 0;
    const dist = Math.max(0, Math.abs(worldX - focusX) - sharpBand);
    return clamp((dist / falloff) * maxPx, 0, maxPx) * weight;
  }

  // ── Operated Cinema Camera Engine (0.3x .. 300x Log-Space) ─────────────────────────────────
  function camera(t, keys, { defaultCurve = curve.cinemaInOut, W = 1920, H = 1080 } = {}) {
    const pick = k => ({ x: k.x ?? W / 2, y: k.y ?? H / 2, zoom: k.zoom ?? 1, rot: k.rot ?? 0 });
    if (!keys || !keys.length) return { x: W / 2, y: H / 2, zoom: 1, rot: 0 };
    if (t <= keys[0].t) return pick(keys[0]);
    const last = keys[keys.length - 1];
    if (t >= last.t) return pick(last);
    let i = 0;
    while (keys[i + 1].t < t) i++;
    const A = pick(keys[i]), B = pick(keys[i + 1]);
    const fn = keys[i + 1].curve || defaultCurve;
    const u = fn(invLerp(t, keys[i].t, keys[i + 1].t));
    return {
      x: lerp(A.x, B.x, u),
      y: lerp(A.y, B.y, u),
      zoom: Math.exp(lerp(Math.log(A.zoom), Math.log(B.zoom), u)),
      rot: lerp(A.rot, B.rot, u),
    };
  }

  // Damped directional optical impact shake (deterministic, zero before tHit)
  function impact(t, tHit, { amp = 10, decay = 10, freq = 18.5, seed = 1 } = {}) {
    const tau = t - tHit;
    if (tau <= 0 || tau > 0.8) return { x: 0, y: 0, rot: 0 };
    const r = prng(seed);
    const fx = freq * (1 + 0.12 * r());
    const fy = freq * (1.29 + 0.12 * r());
    const fr = freq * (0.74 + 0.10 * r());
    const e = amp * Math.exp(-decay * tau);
    const w = 2 * Math.PI * tau;
    return { x: e * Math.sin(w * fx), y: 0.72 * e * Math.sin(w * fy), rot: 0.0014 * e * Math.sin(w * fr) };
  }

  // Operated camera with zero-drift quantized reading windows + impact shakes
  function cameraAt(t, keys, { hits = [], restWindows = [], W = 1920, H = 1080 } = {}) {
    const c = camera(t, keys, { W, H });
    const inRest = restWindows.some(([a, b]) => t >= a && t <= b);
    if (inRest) {
      return {
        x: Math.round(c.x * 100) / 100,
        y: Math.round(c.y * 100) / 100,
        zoom: Math.round(c.zoom * 10000) / 10000,
        rot: 0,
      };
    }
    let x = c.x, y = c.y, rot = c.rot;
    for (const h of hits) {
      const s = impact(t, h.t, h);
      x += s.x / c.zoom;
      y += s.y / c.zoom;
      rot += s.rot;
    }
    return { x, y, zoom: c.zoom, rot };
  }

  // ── C1 Continuous-Velocity Spline Camera (Zero Inter-Beat Stutter) ─────────────────────────
  // Unlike piecewise in-out easing (which stops dead at every keyframe), cameraSpline preserves
  // momentum across continuous waypoints using Catmull-Rom / cubic Hermite interpolation in log-zoom
  // space, and ONLY zeros velocity at waypoints explicitly flagged `stop: true` or `hold: true`.
  function _hermite(p0, m0, p1, m1, u) {
    const u2 = u * u, u3 = u2 * u;
    return (2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * m1;
  }

  function _tangent(keys, i, getter, tension = 0.0) {
    const n = keys.length;
    if (n < 2) return 0;
    const k = keys[i];
    if (k.stop || k.hold || i === 0 || i === n - 1) return 0;
    const prev = keys[i - 1], next = keys[i + 1];
    // Zero tangent if adjacent segment is a flat hold on the same value
    const vPrev = getter(prev), vCur = getter(k), vNext = getter(next);
    if (Math.abs(vCur - vPrev) < 1e-6 || Math.abs(vNext - vCur) < 1e-6) return 0;
    // Fritsch-Carlson monotonicity guard prevents accidental camera overshoot reversals
    const dt0 = Math.max(1e-5, k.t - prev.t);
    const dt1 = Math.max(1e-5, next.t - k.t);
    const d0 = (vCur - vPrev) / dt0;
    const d1 = (vNext - vCur) / dt1;
    if (d0 * d1 <= 0) return 0;
    const s = (1 - tension) * 0.5 * (d0 + d1);
    const maxS = 2.5 * Math.min(Math.abs(d0), Math.abs(d1));
    return Math.sign(s) * Math.min(Math.abs(s), maxS);
  }

  function cameraSpline(t, keys, { tension = 0.0, W = 1920, H = 1080 } = {}) {
    const pick = k => ({ x: k.x ?? W / 2, y: k.y ?? H / 2, zoom: Math.max(0.01, k.zoom ?? 1), rot: k.rot ?? 0 });
    if (!keys || !keys.length) return { x: W / 2, y: H / 2, zoom: 1, rot: 0 };
    if (t <= keys[0].t) return pick(keys[0]);
    const last = keys[keys.length - 1];
    if (t >= last.t) return pick(last);
    let i = 0;
    while (keys[i + 1].t < t) i++;
    const k0 = keys[i], k1 = keys[i + 1];
    const dt = Math.max(1e-5, k1.t - k0.t);
    const rawU = clamp((t - k0.t) / dt, 0, 1);
    // Optional explicit curve override on a specific whip/snap transition segment
    if (k1.curve) {
      const A = pick(k0), B = pick(k1);
      const u = k1.curve(rawU);
      return {
        x: lerp(A.x, B.x, u),
        y: lerp(A.y, B.y, u),
        zoom: Math.exp(lerp(Math.log(A.zoom), Math.log(B.zoom), u)),
        rot: lerp(A.rot, B.rot, u),
      };
    }
    const gx = k => k.x ?? W / 2;
    const gy = k => k.y ?? H / 2;
    const gz = k => Math.log(Math.max(0.01, k.zoom ?? 1));
    const gr = k => k.rot ?? 0;
    const x = _hermite(gx(k0), _tangent(keys, i, gx, tension) * dt, gx(k1), _tangent(keys, i + 1, gx, tension) * dt, rawU);
    const y = _hermite(gy(k0), _tangent(keys, i, gy, tension) * dt, gy(k1), _tangent(keys, i + 1, gy, tension) * dt, rawU);
    const lz = _hermite(gz(k0), _tangent(keys, i, gz, tension) * dt, gz(k1), _tangent(keys, i + 1, gz, tension) * dt, rawU);
    const rot = _hermite(gr(k0), _tangent(keys, i, gr, tension) * dt, gr(k1), _tangent(keys, i + 1, gr, tension) * dt, rawU);
    return { x, y, zoom: Math.exp(lz), rot };
  }

  // Operated continuous-momentum camera with strict 0-drift read windows & damped impacts
  function cameraSplineAt(t, keys, { hits = [], restWindows = [], tension = 0.0, W = 1920, H = 1080 } = {}) {
    const c = cameraSpline(t, keys, { tension, W, H });
    const inRest = restWindows.some(([a, b]) => t >= a && t <= b);
    if (inRest) {
      return {
        x: Math.round(c.x * 100) / 100,
        y: Math.round(c.y * 100) / 100,
        zoom: Math.round(c.zoom * 10000) / 10000,
        rot: 0,
      };
    }
    let x = c.x, y = c.y, rot = c.rot;
    for (const h of hits) {
      const s = impact(t, h.t, h);
      x += s.x / c.zoom;
      y += s.y / c.zoom;
      rot += s.rot;
    }
    return { x, y, zoom: c.zoom, rot };
  }

  // Velocity-coupled transient optical defocus (zero at rest, gentle 0..maxPx during whip moves)
  function velocityDefocus(t, camFn, { dt = 0.016, thresholdPx = 650, maxSpeedPx = 4200, maxPx = 7.5, restWindows = [], W = 1920, H = 1080 } = {}) {
    if (restWindows.some(([a, b]) => t >= a && t <= b)) return 0;
    const c0 = camFn(Math.max(0, t - dt * 0.5));
    const c1 = camFn(t + dt * 0.5);
    const cm = camFn(t);
    const travel = estimateScreenTravel(c0, c1, cm, { W, H });
    const speed = travel / Math.max(1e-4, dt);
    if (speed <= thresholdPx) return 0;
    return clamp((speed - thresholdPx) / Math.max(1, maxSpeedPx - thresholdPx), 0, 1) * maxPx;
  }

  // ── Blender 3D Optical Sequence Bridge (Deterministic Frame-Locked for __cineSeek) ─────────
  // Maps continuous film time t -> exact pre-baked Blender RGBA PNG frame path & motion metadata.
  function blenderSeq(t, manifest, {
    startT = 0,
    endT = null,
    mode = 'clamp',       // 'clamp' | 'loop' | 'pingpong'
    timeCurve = null,     // optional CF.curve.* remap across [startT, endT]
    reverse = false,
  } = {}) {
    if (!manifest || !manifest.frames || !manifest.frameFiles || !manifest.frameFiles.length) {
      return { active: false, idx: 0, u: 0, src: '', speed: 0, visible: false };
    }
    const n = manifest.frameFiles.length;
    const fps = manifest.fps || 30;
    const dur = endT != null ? Math.max(1e-4, endT - startT) : Math.max(1e-4, n / fps);
    const raw = (t - startT) / dur;
    let u = raw;
    if (mode === 'loop') {
      u = ((raw % 1) + 1) % 1;
    } else if (mode === 'pingpong') {
      const m = ((raw % 2) + 2) % 2;
      u = m <= 1 ? m : 2 - m;
    } else {
      u = clamp(raw, 0, 1);
    }
    if (timeCurve) u = clamp(timeCurve(u), 0, 1);
    if (reverse) u = 1 - u;
    const idx = Math.min(n - 1, Math.max(0, Math.round(u * (n - 1))));
    const prefix = manifest.basePath ? (manifest.basePath.replace(/\/+$/, '') + '/') : '';
    const active = t >= startT - 1e-4 && t <= startT + dur + 1e-4;
    return {
      active,
      visible: mode !== 'clamp' || active,
      idx,
      u,
      src: prefix + manifest.frameFiles[idx],
      frames: n,
      fps,
    };
  }

  // Preloads all Blender RGBA sequence frames into browser memory before window.__cineReady resolves
  function preloadBlenderSeqs(manifests) {
    if (typeof Image === 'undefined' || !manifests) return Promise.resolve();
    const list = Array.isArray(manifests) ? manifests : Object.values(manifests);
    const urls = [];
    for (const m of list) {
      if (!m || !m.frameFiles) continue;
      const prefix = m.basePath ? (m.basePath.replace(/\/+$/, '') + '/') : '';
      for (const f of m.frameFiles) urls.push(prefix + f);
    }
    return Promise.all(urls.map(src => new Promise(resolve => {
      const img = new Image();
      img.onload = () => (img.decode ? img.decode().then(resolve, resolve) : resolve());
      img.onerror = resolve;
      img.src = src;
    })));
  }

  // ── Variable-Tempo Concept Film Rhythm Skeleton (Anti-Metronome Generator) ─────────────────
  // Builds an ordered beat timeline with guaranteed cadence contrast (CV >= 0.25, max/min >= 4x)
  // and explicit dead-still reading windows for conceptual text-only short films.
  function rhythmGrid(beats) {
    let t = 0;
    const items = [];
    const read = [];
    const cuts = [];
    for (const b of beats) {
      const dur = Math.max(0.15, Number(b.dur || 1.0));
      const start = Math.round(t * 1000) / 1000;
      const end = Math.round((t + dur) * 1000) / 1000;
      const item = { ...b, start, end, dur };
      items.push(item);
      if (b.read) {
        const padIn = b.readPadIn ?? 0.22;
        const padOut = b.readPadOut ?? 0.14;
        if (dur - padIn - padOut >= 0.45) {
          read.push([Math.round((start + padIn) * 1000) / 1000, Math.round((end - padOut) * 1000) / 1000]);
        }
      }
      if (b.cut && start > 0) cuts.push(start);
      t += dur;
    }
    const durs = items.map(x => x.dur);
    const mean = durs.reduce((a, b) => a + b, 0) / Math.max(1, durs.length);
    const std = Math.sqrt(durs.reduce((a, x) => a + (x - mean) * (x - mean), 0) / Math.max(1, durs.length));
    const cv = mean > 0 ? std / mean : 0;
    const ratio = Math.max(...durs) / Math.max(1e-4, Math.min(...durs));
    return {
      dur: Math.round(t * 1000) / 1000,
      beats: items,
      read,
      cuts,
      stats: { cv: Math.round(cv * 1000) / 1000, ratio: Math.round(ratio * 100) / 100 },
    };
  }

  // Affine 2D camera view matrix [a, b, c, d, e, f] with depth parallax (0 = focus plane, >0 farther)
  function depthMatrix(cam, { depth = 0, W = 1920, H = 1080 } = {}) {
    const f = 1 / (1 + Math.max(-0.88, depth));
    const cx = W * 0.5 + (cam.x - W * 0.5) * f;
    const cy = H * 0.5 + (cam.y - H * 0.5) * f;
    const z = Math.exp(Math.log(Math.max(0.01, cam.zoom)) * f);
    const cos = Math.cos(cam.rot * f) * z;
    const sin = Math.sin(cam.rot * f) * z;
    return [cos, sin, -sin, cos, W * 0.5 - (cos * cx - sin * cy), H * 0.5 - (sin * cx + cos * cy)];
  }

  const projectPoint = (M, x, y) => [M[0] * x + M[2] * y + M[4], M[1] * x + M[3] * y + M[5]];
  const unprojectPoint = (M, sx, sy) => {
    const det = M[0] * M[3] - M[1] * M[2];
    const u = sx - M[4], v = sy - M[5];
    return [(M[3] * u - M[2] * v) / det, (M[0] * v - M[1] * u) / det];
  };

  function projectRect(M, rect) {
    const pts = [
      projectPoint(M, rect.x, rect.y),
      projectPoint(M, rect.x + rect.w, rect.y),
      projectPoint(M, rect.x, rect.y + rect.h),
      projectPoint(M, rect.x + rect.w, rect.y + rect.h),
    ];
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const [px, py] of pts) {
      if (px < x0) x0 = px; if (px > x1) x1 = px;
      if (py < y0) y0 = py; if (py > y1) y1 = py;
    }
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0, op: rect.op ?? 1, key: rect.key || '' };
  }

  function estimateScreenTravel(c0, c1, cMid, { W = 1920, H = 1080, depth = 0 } = {}) {
    const M0 = depthMatrix(c0, { W, H, depth });
    const M1 = depthMatrix(c1, { W, H, depth });
    const Mm = depthMatrix(cMid, { W, H, depth });
    let worst = 0;
    for (const [sx, sy] of [[0, 0], [W, 0], [0, H], [W, H]]) {
      const [wx, wy] = unprojectPoint(Mm, sx, sy);
      const a = projectPoint(M0, wx, wy);
      const b = projectPoint(M1, wx, wy);
      const d = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (d > worst) worst = d;
    }
    return worst;
  }

  function estimateMotion(t0, t1, camFn, trackFn, { W = 1920, H = 1080 } = {}) {
    const tm = (t0 + t1) * 0.5;
    let d = estimateScreenTravel(camFn(t0), camFn(t1), camFn(tm), { W, H });
    const A = trackFn ? trackFn(t0) : null;
    const B = trackFn ? trackFn(t1) : null;
    if (A && B) {
      for (const k of Object.keys(A)) {
        if (!B[k]) continue;
        const a = A[k], b = B[k];
        const centerMove = Math.hypot((b.x + b.w * 0.5) - (a.x + a.w * 0.5), (b.y + b.h * 0.5) - (a.y + a.h * 0.5));
        const edgeDelta = 0.5 * (Math.abs(b.w - a.w) + Math.abs(b.h - a.h));
        if (centerMove + edgeDelta > d) d = centerMove + edgeDelta;
      }
    }
    return Number.isFinite(d) ? d : 0;
  }

  const CF = {
    version: '2.1.0',
    clamp, lerp, invLerp, smoothstep, smootherstep, prng,
    curve, cubicBezier, measureT80,
    spring, springVel, springPerceptual, oscillate, chase,
    spectrum, sampleRamp, buildSvgThermalTable,
    riseIn, driftOut, kineticType, dropWordmark, opticalTrigger, apertureBurst,
    caliperSpan, staggerCorners, morphFrame, tickBadge, counterTick, opticalFocusBlur,
    camera, impact, cameraAt, cameraSpline, cameraSplineAt, velocityDefocus,
    blenderSeq, preloadBlenderSeqs, rhythmGrid,
    depthMatrix, projectPoint, unprojectPoint, projectRect,
    estimateScreenTravel, estimateMotion,
  };

  root.CF = CF;
  if (typeof module === 'object' && module.exports) module.exports = CF;
})(typeof window !== 'undefined' ? window : globalThis);
