/**
 * CineFlow Director Engine v5.5 (engine/cineflow-director.js)
 *
 * Topic-agnostic, 2D-to-3D ready Unified World Camera, True Pinhole 2.5D Multi-Plane Parallax,
 * Pure-Math 3D Perspective Primitives (Globe3D, Armored Shield3D, Sculptural BarrierTear,
 * Z-Tunnel Fly-Through, 3D Plane Flip, Foreground Occlusion Wipe, 180/360 Barrel Roll),
 * and Interactive World-Space Text-Motion Coupling Engine.
 *
 * Zero external dependencies, 100% deterministic f(t), CPU-fast 30fps, zero plastic WebGL shading,
 * 1:1 3D camera/coordinate bridge (`cam.to3D()`) for future RTX GPU Blender Cycles / Three.js upgrade.
 *
 * Exposes `window.CFDirector` (browser) / `module.exports` (Node).
 */
(function (root) {
  'use strict';

  const clamp = (v, lo = 0, hi = 1) => (v < lo ? lo : v > hi ? hi : v);
  const lerp = (a, b, u) => a + (b - a) * u;
  const invLerp = (a, b, v) => (b === a ? (v >= b ? 1 : 0) : clamp((v - a) / (b - a), 0, 1));
  const smooth = (a, b, x) => {
    const u = invLerp(a, b, x);
    return u * u * (3 - 2 * u);
  };
  const easeOutExpo = (x) => (x <= 0 ? 0 : x >= 1 ? 1 : 1 - Math.pow(2, -10 * x));
  const easeOutQuint = (x) => 1 - Math.pow(1 - clamp(x, 0, 1), 5);
  const easeInCubic = (x) => { const u = clamp(x, 0, 1); return u * u * u; };
  const easeInOutCubic = (x) => {
    const u = clamp(x, 0, 1);
    return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
  };
  const springOut = (tau, zeta = 0.62, omega = 22) => {
    if (tau <= 0) return 0;
    if (zeta < 1) {
      const wd = omega * Math.sqrt(1 - zeta * zeta);
      return 1 - Math.exp(-zeta * omega * tau) * (Math.cos(wd * tau) + (zeta * omega / wd) * Math.sin(wd * tau));
    }
    return 1 - Math.exp(-omega * tau) * (1 + omega * tau);
  };

  function mulberry32(seed = 20260550) {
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
   * Canonical 2.5D / 3D World Depth Planes (hero world sits at planeZ = 0).
   */
  const Z_PLANES = {
    FAR: -950,
    MID_BACK: -260,
    HERO: 0,
    MID_FRONT: 135,
    NEAR: 240
  };

  /**
   * Logarithmic zoom interpolation — perceptually constant optical dolly velocity.
   */
  function lerpZoom(z0, z1, u) {
    const a = Math.max(0.01, z0);
    const b = Math.max(0.01, z1);
    return a * Math.pow(b / a, clamp(u, 0, 1));
  }

  /**
   * Cubic Bezier position + analytical velocity derivative (for actor lead & camera banking).
   */
  function cubicBezier2D(p0, c1, c2, p1, u) {
    const t = clamp(u, 0, 1);
    const omt = 1 - t;
    const x = omt * omt * omt * p0.x + 3 * omt * omt * t * c1.x + 3 * omt * t * t * c2.x + t * t * t * p1.x;
    const y = omt * omt * omt * p0.y + 3 * omt * omt * t * c1.y + 3 * omt * t * t * c2.y + t * t * t * p1.y;
    const dx = 3 * omt * omt * (c1.x - p0.x) + 6 * omt * t * (c2.x - c1.x) + 3 * t * t * (p1.x - c2.x);
    const dy = 3 * omt * omt * (c1.y - p0.y) + 6 * omt * t * (c2.y - c1.y) + 3 * t * t * (p1.y - c2.y);
    return { x, y, dx, dy };
  }

  /**
   * Reusable Director Shot Primitive: Tight Macro Follow -> Logarithmic Wide Pull-Back Reveal.
   */
  function followToPullBack(t, {
    tStart = 0.0,
    tPull = 2.65,
    tEnd = 4.40,
    actorAt,
    macroZoom0 = 2.45,
    macroZoom1 = 2.10,
    wideZoom = 0.72,
    wideTarget = { x: 825, y: 35 },
    leadMaxPx = 110,
    maxVx = 1000,
    bankRad = -0.020
  }) {
    const act = actorAt(t);
    if (t < tPull) {
      const velNorm = clamp((act.vx || 0) / Math.max(1, maxVx), -1, 1);
      return {
        x: act.x + velNorm * leadMaxPx,
        y: act.y,
        zoom: lerpZoom(macroZoom0, macroZoom1, smooth(tStart + 0.12, tPull, t)),
        roll: bankRad * velNorm,
        focusZ: 0
      };
    }
    const endAct = actorAt(tPull);
    const u = easeOutQuint(invLerp(tPull, tEnd, t));
    return {
      x: lerp(endAct.x, wideTarget.x, u),
      y: lerp(endAct.y, wideTarget.y, u),
      zoom: lerpZoom(macroZoom1, wideZoom, u),
      roll: 0,
      focusZ: lerp(0, -40, u)
    };
  }

  /**
   * Damped harmonic micro-shake triggered by BGM heavy beats or physical impacts.
   */
  function impactShake(t, hits, { amp = 6.5, decay = 14.0, freq = 44 } = {}) {
    let sx = 0, sy = 0;
    if (!hits || !hits.length) return { x: 0, y: 0 };
    for (let i = 0; i < hits.length; i++) {
      const h = hits[i];
      const ht = typeof h === 'number' ? h : h.t;
      const gain = typeof h === 'number' ? 1 : (h.v || 1);
      const dt = t - ht;
      if (dt > 0 && dt < 0.45) {
        const env = Math.exp(-dt * decay) * amp * gain;
        sx += Math.sin(dt * freq + i * 1.7) * env * 0.65;
        sy += Math.cos(dt * freq * 1.13 + i * 2.3) * env;
      }
    }
    return { x: sx, y: sy };
  }

  // =========================================================================
  // PURE-MATH 3D PROJECTION ENGINE (CFDirector.Math3D — Zero WebGL Plasticity!)
  // =========================================================================
  function rotate3D(px, py, pz, yaw = 0, pitch = 0, roll = 0) {
    // Yaw around Y
    const cy = Math.cos(yaw), sy = Math.sin(yaw);
    let x1 = px * cy + pz * sy;
    let z1 = -px * sy + pz * cy;
    let y1 = py;
    // Pitch around X
    const cp = Math.cos(pitch), sp = Math.sin(pitch);
    let y2 = y1 * cp - z1 * sp;
    let z2 = y1 * sp + z1 * cp;
    let x2 = x1;
    // Roll around Z
    if (roll !== 0) {
      const cr = Math.cos(roll), sr = Math.sin(roll);
      const xr = x2 * cr - y2 * sr;
      const yr = x2 * sr + y2 * cr;
      x2 = xr; y2 = yr;
    }
    return { x: x2, y: y2, z: z2 };
  }

  function project3D(px, py, pz, { yaw = 0, pitch = 0, roll = 0, fov = 1150, cx = 0, cy = 0 } = {}) {
    const r = rotate3D(px, py, pz, yaw, pitch, roll);
    const denom = Math.max(90, fov - r.z);
    const scale = fov / denom;
    return {
      x: cx + r.x * scale,
      y: cy + r.y * scale,
      z: r.z,
      scale,
      front: r.z > 0
    };
  }

  function latLonTo3D(latDeg, lonDeg, radius = 320) {
    const phi = (latDeg * Math.PI) / 180;
    const lam = (lonDeg * Math.PI) / 180;
    // Right-handed sphere: +Z points toward viewer at lon=0, +X right (east), -Y up (north in screen coords)
    return {
      x: radius * Math.cos(phi) * Math.sin(lam),
      y: -radius * Math.sin(phi),
      z: radius * Math.cos(phi) * Math.cos(lam)
    };
  }

  /**
   * 3D Spherical Great-Circle Arc lifting gracefully above sphere surface (for global radiation nets!).
   */
  function sampleGreatCircle3D(latA, lonA, latB, lonB, u, { radius = 320, maxLift = 95 } = {}) {
    const pa = latLonTo3D(latA, lonA, 1);
    const pb = latLonTo3D(latB, lonB, 1);
    const dot = clamp(pa.x * pb.x + pa.y * pb.y + pa.z * pb.z, -0.9999, 0.9999);
    const omega = Math.acos(dot);
    let nx, ny, nz;
    if (omega < 1e-4) {
      nx = pa.x; ny = pa.y; nz = pa.z;
    } else {
      const sinO = Math.sin(omega);
      const wa = Math.sin((1 - u) * omega) / sinO;
      const wb = Math.sin(u * omega) / sinO;
      nx = wa * pa.x + wb * pb.x;
      ny = wa * pa.y + wb * pb.y;
      nz = wa * pa.z + wb * pb.z;
    }
    const lift = Math.sin(u * Math.PI) * maxLift * Math.min(1, omega / 1.4);
    const r = radius + lift;
    return { x: nx * r, y: ny * r, z: nz * r };
  }

  // =========================================================================
  // 3D HOLOGRAPHIC SWISS-INDUSTRIAL GLOBE ENGINE (CFDirector.Globe3D)
  // =========================================================================
  function isLandSimple(lat, lon) {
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

  /**
   * Build deterministic 3D point-cloud globe + 3D scatter cloud coordinates for seamless burst -> sphere morph!
   */
  function createGlobeModel({ radius = 325, stepLat = 3.2, stepLon = 3.4, seed = 200817 } = {}) {
    const rng = mulberry32(seed);
    const pts = [];
    for (let lat = -64; lat <= 76; lat += stepLat) {
      const cosLat = Math.max(0.22, Math.cos((lat * Math.PI) / 180));
      const lonStep = stepLon / cosLat;
      for (let lon = -180; lon < 180; lon += lonStep) {
        const land = isLandSimple(lat, lon);
        if (land || rng() > 0.92) {
          const sp = latLonTo3D(lat, lon, radius);
          // 3D spherical scatter cloud coordinate (for particle explosion -> helical sphere re-assembly!)
          const scR = radius * (1.55 + rng() * 1.45);
          const scA = rng() * Math.PI * 2;
          const scP = (rng() - 0.5) * Math.PI * 0.92;
          const scX = scR * Math.cos(scP) * Math.cos(scA);
          const scY = scR * Math.sin(scP);
          const scZ = scR * Math.cos(scP) * Math.sin(scA);
          pts.push({
            lat, lon, land,
            sx: sp.x, sy: sp.y, sz: sp.z,
            scX, scY, scZ,
            r: land ? (rng() > 0.80 ? 2.8 : 2.1) : 1.15,
            isAccent: land && rng() > 0.90,
            swirl: (rng() - 0.5) * 2.2
          });
        }
      }
    }
    return { radius, pts };
  }

  /**
   * Draw Swiss-Industrial 3D Holographic Dotted Globe + 1px Meridians + Fresnel Rim + 3D Spherical Radiation Arcs.
   * Zero plastic WebGL shading; crisp Z-depth dimming separates front & back hemispheres unmistakably.
   */
  function drawGlobe3D(ctx, globe, {
    cx = 0,
    cy = 0,
    yaw = 0,
    pitch = 0.24,
    roll = 0,
    fov = 1200,
    assembleU = 1, // 0 = 3D scattered stardust cloud, 1 = assembled 3D globe!
    originHub = null, // { lat, lon }
    targetHubs = [], // [{ lat, lon, accent }]
    arcProgress = 0, // 0..1 explosion progress of radiation web!
    pulse = 0,
    accentHex = '#e62b1e',
    alpha = 1,
    t = 0
  } = {}) {
    if (alpha <= 0.002) return;
    const R = globe.radius;
    const u = clamp(assembleU, 0, 1);
    const uEase = easeInOutCubic(u);

    ctx.save();
    ctx.globalAlpha *= alpha;

    // 1. Subtle Atmospheric Fresnel Rim + Velvet Sphere Silhouette Core (appears as globe assembles)
    if (uEase > 0.12) {
      const rimA = smooth(0.15, 0.92, uEase);
      // Exact perspective tangent silhouette radius so limb continent dots never poke outside Fresnel ring
      const rScreen = R * (fov / Math.sqrt(Math.max(100, fov * fov - R * R))) * (1 + pulse * 0.015);
      // Soft crimson atmospheric rim
      const atmo = ctx.createRadialGradient(cx, cy, rScreen * 0.72, cx, cy, rScreen * 1.24);
      atmo.addColorStop(0, 'rgba(10, 11, 13, 0)');
      atmo.addColorStop(0.68, `rgba(230, 43, 30, ${(0.12 * rimA + pulse * 0.08).toFixed(3)})`);
      atmo.addColorStop(0.84, `rgba(230, 43, 30, ${(0.24 * rimA + pulse * 0.14).toFixed(3)})`);
      atmo.addColorStop(1, 'rgba(230, 43, 30, 0)');
      ctx.fillStyle = atmo;
      ctx.beginPath(); ctx.arc(cx, cy, rScreen * 1.24, 0, Math.PI * 2); ctx.fill();

      // Deep obsidian translucent sphere body so back hemisphere reads recessed
      const body = ctx.createRadialGradient(cx - rScreen * 0.22, cy - rScreen * 0.22, rScreen * 0.1, cx, cy, rScreen);
      body.addColorStop(0, `rgba(28, 31, 38, ${(0.52 * rimA).toFixed(3)})`);
      body.addColorStop(0.75, `rgba(12, 13, 17, ${(0.76 * rimA).toFixed(3)})`);
      body.addColorStop(1, `rgba(230, 43, 30, ${(0.14 * rimA).toFixed(3)})`);
      ctx.fillStyle = body;
      ctx.beginPath(); ctx.arc(cx, cy, rScreen, 0, Math.PI * 2); ctx.fill();

      // Crisp 1.3px architectural meridian & latitude wireframe cage
      ctx.strokeStyle = `rgba(243, 242, 238, ${(0.085 * rimA).toFixed(3)})`;
      ctx.lineWidth = 0.95;
      for (let lat = -60; lat <= 60; lat += 30) {
        ctx.beginPath();
        for (let lon = -180; lon <= 180; lon += 10) {
          const p3 = latLonTo3D(lat, lon, R);
          const pr = project3D(p3.x, p3.y, p3.z, { yaw, pitch, roll, fov, cx, cy });
          if (lon === -180) ctx.moveTo(pr.x, pr.y); else ctx.lineTo(pr.x, pr.y);
        }
        ctx.stroke();
      }
      for (let lon = 0; lon < 180; lon += 30) {
        ctx.beginPath();
        for (let a = 0; a <= 360; a += 10) {
          const rad = (a * Math.PI) / 180;
          const lam = (lon * Math.PI) / 180;
          const px = R * Math.cos(rad) * Math.sin(lam);
          const py = -R * Math.sin(rad);
          const pz = R * Math.cos(rad) * Math.cos(lam);
          const pr = project3D(px, py, pz, { yaw, pitch, roll, fov, cx, cy });
          if (a === 0) ctx.moveTo(pr.x, pr.y); else ctx.lineTo(pr.x, pr.y);
        }
        ctx.stroke();
      }

      // Razor-thin Fresnel outer circle + subtle equatorial orbital track
      ctx.strokeStyle = `rgba(243, 242, 238, ${(0.28 * rimA).toFixed(3)})`;
      ctx.lineWidth = 1.25;
      ctx.beginPath(); ctx.arc(cx, cy, rScreen, 0, Math.PI * 2); ctx.stroke();

      // Tilted equatorial precision orbit ring outside sphere
      ctx.strokeStyle = `rgba(230, 43, 30, ${(0.34 * rimA).toFixed(3)})`;
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      for (let a = 0; a <= 360; a += 6) {
        const rad = (a * Math.PI) / 180;
        const pr = project3D(Math.cos(rad) * R * 1.22, 0, Math.sin(rad) * R * 1.22, { yaw: yaw * 0.4, pitch: pitch + 0.35, roll, fov, cx, cy });
        if (a === 0) ctx.moveTo(pr.x, pr.y); else ctx.lineTo(pr.x, pr.y);
      }
      ctx.stroke();
    }

    // 2. Render All 3D Particles (Helical Scatter -> Spherical Continents) with Back/Front Depth Dimming!
    const swirlAmt = Math.sin(uEase * Math.PI) * 1.15;
    const pts = globe.pts;
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i];
      let wx = lerp(p.scX, p.sx, uEase);
      let wy = lerp(p.scY, p.sy, uEase);
      let wz = lerp(p.scZ, p.sz, uEase);
      if (swirlAmt > 0.005) {
        const ang = swirlAmt * p.swirl;
        const c = Math.cos(ang), s = Math.sin(ang);
        const rx = wx * c - wz * s;
        const rz = wx * s + wz * c;
        wx = rx; wz = rz;
      }
      const pr = project3D(wx, wy, wz, { yaw, pitch, roll, fov, cx, cy });
      const depthNorm = clamp((pr.z + R * 1.1) / (R * 2.2), 0, 1); // 0 = far back, 1 = dead front
      const dotA = p.land
        ? lerp(0.14, 1.00, Math.pow(depthNorm, 1.45))
        : lerp(0.03, 0.20, depthNorm);

      if (p.isAccent && arcProgress > 0.05 && depthNorm > 0.38) {
        ctx.fillStyle = `rgba(230, 43, 30, ${clamp(dotA + pulse * 0.25, 0, 1).toFixed(3)})`;
      } else {
        ctx.fillStyle = `rgba(246, 245, 242, ${dotA.toFixed(3)})`;
      }
      const rad = Math.max(0.85, p.r * 1.18 * pr.scale * lerp(0.75, 1.24, depthNorm));
      ctx.beginPath();
      ctx.arc(pr.x, pr.y, rad, 0, Math.PI * 2);
      ctx.fill();
    }

    // 3. 3D Spherical Great-Circle Radiation Net erupting from Origin Hub across the entire Earth!
    if (originHub && uEase > 0.72) {
      const hubVis = smooth(0.72, 0.98, uEase);
      const o3 = latLonTo3D(originHub.lat, originHub.lon, R);
      const oPr = project3D(o3.x, o3.y, o3.z, { yaw, pitch, roll, fov, cx, cy });

      // Origin Beacon Pulse on 3D surface
      if (oPr.z > -R * 0.25) {
        const glowR = (26 + pulse * 18) * oPr.scale * hubVis;
        const hg = ctx.createRadialGradient(oPr.x, oPr.y, 0, oPr.x, oPr.y, glowR);
        hg.addColorStop(0, 'rgba(230, 43, 30, 0.85)');
        hg.addColorStop(0.45, 'rgba(230, 43, 30, 0.25)');
        hg.addColorStop(1, 'rgba(230, 43, 30, 0)');
        ctx.fillStyle = hg;
        ctx.beginPath(); ctx.arc(oPr.x, oPr.y, glowR, 0, Math.PI * 2); ctx.fill();

        ctx.strokeStyle = accentHex;
        ctx.lineWidth = 1.9;
        ctx.beginPath(); ctx.arc(oPr.x, oPr.y, (11 + pulse * 6) * oPr.scale, 0, Math.PI * 2); ctx.stroke();
        ctx.fillStyle = '#ffffff';
        ctx.beginPath(); ctx.arc(oPr.x, oPr.y, 4.2 * oPr.scale, 0, Math.PI * 2); ctx.fill();
      }

      // 3D Arching Radiation Arcs + Surface Shockwave Ripples on arrival!
      if (arcProgress > 0.005 && targetHubs && targetHubs.length) {
        targetHubs.forEach((th, idx) => {
          const delay = (idx / targetHubs.length) * 0.42;
          const uArc = easeOutExpo(invLerp(delay, Math.min(1, delay + 0.56), arcProgress));
          if (uArc <= 0.01) return;

          const segs = 28;
          let prev = null;
          for (let s = 0; s <= segs; s++) {
            const f = (s / segs) * uArc;
            const p3 = sampleGreatCircle3D(originHub.lat, originHub.lon, th.lat, th.lon, f, { radius: R, maxLift: 105 });
            const pr = project3D(p3.x, p3.y, p3.z, { yaw, pitch, roll, fov, cx, cy });
            if (prev) {
              const frontness = clamp(((pr.z + prev.z) * 0.5 + R * 0.8) / (R * 1.8), 0, 1);
              const segA = lerp(0.16, th.accent ? 0.92 : 0.62, frontness);
              ctx.strokeStyle = th.accent
                ? `rgba(230, 43, 30, ${segA.toFixed(3)})`
                : `rgba(243, 242, 238, ${segA.toFixed(3)})`;
              ctx.lineWidth = (th.accent ? 2.1 : 1.25) * pr.scale;
              ctx.beginPath();
              ctx.moveTo(prev.x, prev.y);
              ctx.lineTo(pr.x, pr.y);
              ctx.stroke();
            }
            prev = pr;
          }

          // Leading incandescent photon tip
          if (prev && uArc < 0.99 && prev.z > -R * 0.35) {
            ctx.fillStyle = '#ffffff';
            ctx.beginPath(); ctx.arc(prev.x, prev.y, 3.0 * prev.scale, 0, Math.PI * 2); ctx.fill();
          }

          // Target Node + Expanding Surface Ripple upon arrival!
          if (uArc > 0.82) {
            const t3 = latLonTo3D(th.lat, th.lon, R);
            const tPr = project3D(t3.x, t3.y, t3.z, { yaw, pitch, roll, fov, cx, cy });
            if (tPr.z > -R * 0.20) {
              const arrU = invLerp(0.82, 1.0, uArc);
              const ripPhase = ((t * 1.25 + idx * 0.37) % 1.0);
              ctx.fillStyle = th.accent ? accentHex : '#ffffff';
              ctx.beginPath(); ctx.arc(tPr.x, tPr.y, 3.2 * tPr.scale * arrU, 0, Math.PI * 2); ctx.fill();

              ctx.strokeStyle = `rgba(230, 43, 30, ${((1 - ripPhase) * 0.68 * arrU).toFixed(3)})`;
              ctx.lineWidth = 1.4;
              ctx.beginPath(); ctx.arc(tPr.x, tPr.y, (5 + ripPhase * 28) * tPr.scale, 0, Math.PI * 2); ctx.stroke();
            }
          }
        });
      }
    }

    ctx.restore();
  }

  // =========================================================================
  // 3D COAXIAL ARMORED FORCE-FIELD SHIELD + IMPACT DEFLECTION (CFDirector.Effects)
  // =========================================================================
  function drawShield3D(ctx, cx, cy, t, {
    enterT = 21.6,
    impactTimes = [25.74, 26.28, 26.82],
    yaw = -0.42,
    pitch = 0.16,
    fov = 1150,
    radius = 305,
    pulse = 0,
    accentHex = '#e62b1e',
    alpha = 1
  } = {}) {
    if (alpha <= 0.002) return;
    const enter = easeOutExpo(invLerp(enterT, enterT + 1.4, t));
    if (enter <= 0.01) return;

    ctx.save();
    ctx.globalAlpha *= alpha;

    // 3 Coaxial 3D-tilted mechanical armor rings at distinct Z depths (-55, 0, +55)
    const layers = [
      { z: -65, r: radius * 1.14, speed: -0.22, segs: 12, accent: false },
      { z: 0,   r: radius * 0.96, speed:  0.16, segs: 18, accent: true },
      { z: 58,  r: radius * 0.66, speed: -0.34, segs: 6,  accent: true }
    ];

    // Compute active deflection shockwaves from incoming bolts
    let maxImpact = 0;
    const waves = impactTimes.map((ht, idx) => {
      const dt = t - ht;
      const hitAngles = [-0.45, 0.35, -0.05];
      const ang = hitAngles[idx % hitAngles.length];
      const hx = Math.cos(ang) * radius * 0.38;
      const hy = Math.sin(ang) * radius * 0.38;
      if (dt >= 0 && dt < 1.2) {
        maxImpact = Math.max(maxImpact, Math.exp(-dt * 4.5));
      }
      return { ht, dt, hx, hy, ang };
    });

    // Draw 3D Hexagonal Force-Field Honeycomb Lattice on z = 0 plane with propagating ripple waves!
    const hexR = 38;
    const dx = hexR * 1.78, dy = hexR * 1.54;
    for (let q = -4; q <= 4; q++) {
      for (let r = -4; r <= 4; r++) {
        const lx = dx * (q + r * 0.5);
        const ly = dy * r;
        const d0 = Math.hypot(lx, ly);
        if (d0 > radius * 0.95) continue;

        const cellEnter = springOut(Math.max(0, t - (enterT + (d0 / radius) * 0.95)), 0.66, 17);
        if (cellEnter <= 0.02) continue;

        // Calculate honeycomb energy ripple excitation from each incoming impact!
        let excite = 0;
        waves.forEach((w) => {
          if (w.dt > 0 && w.dt < 1.35) {
            const distFromHit = Math.hypot(lx - w.hx, ly - w.hy);
            const waveFront = w.dt * 540;
            const ringDist = Math.abs(distFromHit - waveFront);
            if (ringDist < 95) {
              excite += (1 - ringDist / 95) * Math.exp(-w.dt * 2.2);
            }
          }
        });
        excite = clamp(excite, 0, 1.3);

        // Project 6 hex vertices through true 3D perspective matrix!
        const hr = hexR * 0.92 * clamp(cellEnter, 0, 1.05);
        ctx.beginPath();
        for (let k = 0; k < 6; k++) {
          const a = (k / 6) * Math.PI * 2 + Math.PI / 6;
          const pr = project3D(lx + Math.cos(a) * hr, ly + Math.sin(a) * hr, excite * 18, { yaw, pitch, fov, cx, cy });
          if (k === 0) ctx.moveTo(pr.x, pr.y); else ctx.lineTo(pr.x, pr.y);
        }
        ctx.closePath();

        if (excite > 0.08) {
          ctx.fillStyle = `rgba(230, 43, 30, ${(0.18 + excite * 0.45).toFixed(3)})`;
          ctx.fill();
          ctx.strokeStyle = excite > 0.55 ? '#ffffff' : accentHex;
          ctx.lineWidth = 1.4 + excite * 1.4;
        } else if (d0 < hexR * 2.1) {
          ctx.fillStyle = `rgba(230, 43, 30, ${(0.18 + pulse * 0.14).toFixed(3)})`;
          ctx.fill();
          ctx.strokeStyle = accentHex;
          ctx.lineWidth = 1.6;
        } else {
          ctx.fillStyle = 'rgba(243, 242, 238, 0.035)';
          ctx.fill();
          ctx.strokeStyle = 'rgba(243, 242, 238, 0.22)';
          ctx.lineWidth = 1.0;
        }
        ctx.stroke();
      }
    }

    // Draw the 3 Coaxial 3D Armored Mechanical Lock Rings
    layers.forEach((L, lIdx) => {
      const lEnter = easeOutQuint(invLerp(enterT + lIdx * 0.25, enterT + 1.2 + lIdx * 0.25, t));
      const rCur = L.r * lEnter * (1 + maxImpact * (lIdx === 2 ? 0.07 : 0.03));
      const rotBase = t * L.speed + maxImpact * (lIdx % 2 === 0 ? 0.12 : -0.18);

      // Segmented heavy armor arcs
      for (let s = 0; s < L.segs; s++) {
        const a0 = rotBase + (s / L.segs) * Math.PI * 2 + 0.05;
        const a1 = rotBase + ((s + 0.72) / L.segs) * Math.PI * 2;
        ctx.beginPath();
        for (let k = 0; k <= 8; k++) {
          const a = lerp(a0, a1, k / 8);
          const pr = project3D(Math.cos(a) * rCur, Math.sin(a) * rCur, L.z, { yaw, pitch, fov, cx, cy });
          if (k === 0) ctx.moveTo(pr.x, pr.y); else ctx.lineTo(pr.x, pr.y);
        }
        ctx.strokeStyle = L.accent && s % 3 === 0
          ? `rgba(230, 43, 30, ${(0.68 + maxImpact * 0.32).toFixed(3)})`
          : `rgba(243, 242, 238, ${(0.28 + maxImpact * 0.35).toFixed(3)})`;
        ctx.lineWidth = L.accent && s % 3 === 0 ? 3.2 : 1.4;
        ctx.stroke();
      }
    });

    // Draw High-Speed Incoming Kinetic Bolts + Explosive Deflection Sparks & Dual Shockwaves!
    waves.forEach((w, idx) => {
      const impactPt = project3D(w.hx, w.hy, 35, { yaw, pitch, fov, cx, cy });
      // Incoming bolt approaching from upper-left / lower-left right before ht (+ brief luminous afterglow)!
      if (w.dt >= -0.34 && w.dt <= 0.18) {
        const uIn = invLerp(-0.34, 0.0, Math.min(0.0, w.dt));
        const fadeAfter = w.dt > 0 ? (1 - w.dt / 0.18) : 1;
        const startX = impactPt.x - 740;
        const startY = impactPt.y + (idx === 0 ? -240 : idx === 1 ? 210 : -40);
        const headX = lerp(startX, impactPt.x, easeInCubic(uIn));
        const headY = lerp(startY, impactPt.y, easeInCubic(uIn));
        const tailU = clamp(uIn - 0.42, 0, 1);
        const tailX = lerp(startX, impactPt.x, easeInCubic(tailU));
        const tailY = lerp(startY, impactPt.y, easeInCubic(tailU));

        ctx.save();
        ctx.globalAlpha *= fadeAfter;
        const g = ctx.createLinearGradient(tailX, tailY, headX, headY);
        g.addColorStop(0, 'rgba(255, 255, 255, 0)');
        g.addColorStop(0.62, 'rgba(230, 43, 30, 0.90)');
        g.addColorStop(1, '#ffffff');
        ctx.strokeStyle = g;
        ctx.lineWidth = 4.2;
        ctx.beginPath(); ctx.moveTo(tailX, tailY); ctx.lineTo(headX, headY); ctx.stroke();
        ctx.restore();
      }

      // Deflection Explosion + Rebounding Sparks + Dual 3D Shield Shockwave!
      if (w.dt > 0 && w.dt < 1.15) {
        const p = w.dt / 1.15;
        const fade = clamp(1 - p, 0, 1);

        // Blinding white/red flash at exact contact point
        if (w.dt < 0.24) {
          const fa = 1 - w.dt / 0.24;
          const fg = ctx.createRadialGradient(impactPt.x, impactPt.y, 0, impactPt.x, impactPt.y, 130 * (1 - fa * 0.4));
          fg.addColorStop(0, `rgba(255, 255, 255, ${(fa * 0.92).toFixed(3)})`);
          fg.addColorStop(0.35, `rgba(230, 43, 30, ${(fa * 0.65).toFixed(3)})`);
          fg.addColorStop(1, 'rgba(230, 43, 30, 0)');
          ctx.fillStyle = fg;
          ctx.beginPath(); ctx.arc(impactPt.x, impactPt.y, 130, 0, Math.PI * 2); ctx.fill();
        }

        // Expanding 3D elliptical shockwave ring along shield face
        const sr = 24 + p * 380;
        ctx.strokeStyle = `rgba(255, 255, 255, ${(fade * 0.78).toFixed(3)})`;
        ctx.lineWidth = 2.2;
        ctx.beginPath();
        for (let k = 0; k <= 36; k++) {
          const a = (k / 36) * Math.PI * 2;
          const pr = project3D(w.hx + Math.cos(a) * sr, w.hy + Math.sin(a) * sr, 42, { yaw, pitch, fov, cx, cy });
          if (k === 0) ctx.moveTo(pr.x, pr.y); else ctx.lineTo(pr.x, pr.y);
        }
        ctx.stroke();

        // 10 crisp deflected ricochet spark streaks bouncing OFF the shield face!
        for (let s = 0; s < 10; s++) {
          const sa = Math.PI * 0.68 + (s - 4.5) * 0.28;
          const dist = 36 + easeOutExpo(p) * (210 + (s % 3) * 90);
          const len = (0.35 + (1 - p) * 0.65) * (64 + (s % 3) * 26);
          const sx0 = impactPt.x + Math.cos(sa) * dist;
          const sy0 = impactPt.y + Math.sin(sa) * dist;
          const sx1 = impactPt.x + Math.cos(sa) * Math.max(0, dist - len);
          const sy1 = impactPt.y + Math.sin(sa) * Math.max(0, dist - len);
          ctx.strokeStyle = s % 2 === 0 ? `rgba(255,255,255,${(fade * 0.92).toFixed(3)})` : `rgba(230,43,30,${(fade * 0.94).toFixed(3)})`;
          ctx.lineWidth = s % 2 === 0 ? 2.4 : 1.9;
          ctx.beginPath(); ctx.moveTo(sx1, sy1); ctx.lineTo(sx0, sy0); ctx.stroke();
        }
      }
    });

    ctx.restore();
  }

  // =========================================================================
  // REALISTIC FROM-INSIDE-OUT BARRIER TEAR (CFDirector.Effects.drawBarrierTear)
  // Stage 1: Sealed obsidian barrier splits down center -> ONLY curled translucent
  //          light-outline fingertips emerge from inside the razor crack to grip edges.
  // Stage 2: Straining fingers yank the jagged metallic edges apart in a bowed/lens tear
  //          with curled bevel lips, snapping tension filaments, stress fractures,
  //          and backlit translucent inner palms progressively revealed inside the rift.
  // Stage 3: Full-screen tear flings both jagged barrier halves off-screen, seamlessly
  //          unveiling the bright world underneath!
  // =========================================================================
  function drawCurledGrippingFingers(ctx, side, lipX, cy, scale, strain, accentHex, fingerLeadU = 1) {
    // Draws ONLY the 4 curled translucent light-outline fingertips gripping OVER the front
    // of the torn barrier lip (emerging from inside the crack at local x = 0 and hooking outward!).
    // side = -1 -> fingers hook LEFT onto left barrier half; side = +1 -> hook RIGHT onto right half.
    // Anatomically distinct left vs right spreads + staggered per-finger emergence break mirror symmetry!
    ctx.save();
    ctx.translate(lipX, cy);
    const wristTilt = side === -1 ? (-0.095 + strain * 0.045) : (0.085 - strain * 0.055);
    ctx.rotate(wristTilt);
    ctx.scale(side * scale, scale);

    // Distinct left vs right finger spreads & reach (no sterile mirror copy!)
    const fingers = side === -1 ? [
      { y: -66, len: 54, h: 17.0, ang: -0.20, d0: 0.08, d1: 0.56 }, // Index (leads early)
      { y: -24, len: 68, h: 19.2, ang: -0.06, d0: 0.00, d1: 0.48 }, // Middle (first contact!)
      { y:  20, len: 58, h: 18.0, ang:  0.05, d0: 0.22, d1: 0.72 }, // Ring
      { y:  62, len: 43, h: 15.2, ang:  0.17, d0: 0.38, d1: 0.92 }  // Pinky (trails slightly)
    ] : [
      { y: -57, len: 58, h: 17.8, ang: -0.09, d0: 0.14, d1: 0.62 }, // Index
      { y: -14, len: 65, h: 18.8, ang:  0.03, d0: 0.02, d1: 0.50 }, // Middle (anchor pull)
      { y:  29, len: 61, h: 18.2, ang:  0.14, d0: 0.28, d1: 0.78 }, // Ring
      { y:  69, len: 47, h: 15.6, ang:  0.26, d0: 0.44, d1: 0.96 }  // Pinky
    ];

    // Subtle energy bloom right along the gripping ridge where fingers clamp the torn lip
    const ridgeGlow = ctx.createRadialGradient(18, 0, 10, 18, 0, 125);
    ridgeGlow.addColorStop(0, `rgba(230, 43, 30, ${(0.24 + strain * 0.38).toFixed(3)})`);
    ridgeGlow.addColorStop(0.55, `rgba(255, 255, 255, ${(0.08 + strain * 0.14).toFixed(3)})`);
    ridgeGlow.addColorStop(1, 'rgba(230, 43, 30, 0)');
    ctx.fillStyle = ridgeGlow;
    ctx.beginPath(); ctx.arc(18, 0, 125, 0, Math.PI * 2); ctx.fill();

    fingers.forEach((f) => {
      const fAppear = easeOutQuint(invLerp(f.d0, f.d1, fingerLeadU));
      if (fAppear <= 0.02) return;
      const pullStretch = f.len * (0.42 + 0.58 * fAppear) * (1 + strain * 0.14);
      const hh = f.h * 0.5;
      ctx.save();
      ctx.globalAlpha *= smooth(0.0, 0.32, fAppear);
      ctx.translate(-4, f.y);
      ctx.rotate(f.ang + (1 - fAppear) * -0.09);

      // Sleek tapered curled finger silhouette emerging from behind the crack lip (x = 0 -> +pullStretch)
      const fingerPath = () => {
        ctx.beginPath();
        ctx.moveTo(0, -hh * 1.06);
        ctx.bezierCurveTo(pullStretch * 0.35, -hh * 1.12, pullStretch * 0.78, -hh * 0.96, pullStretch, -hh * 0.36);
        ctx.quadraticCurveTo(pullStretch + hh * 0.55, 0, pullStretch, hh * 0.42);
        ctx.bezierCurveTo(pullStretch * 0.76, hh * 0.98, pullStretch * 0.34, hh * 1.08, 0, hh * 1.02);
        ctx.closePath();
      };

      // 1. Ultra-sheer translucent optical glass fill (wall texture & cracks show right through!)
      fingerPath();
      const gf = ctx.createLinearGradient(0, 0, pullStretch, 0);
      gf.addColorStop(0, `rgba(255, 252, 248, ${(0.08 + strain * 0.08).toFixed(3)})`);
      gf.addColorStop(0.55, `rgba(248, 245, 240, ${(0.04 + strain * 0.05).toFixed(3)})`);
      gf.addColorStop(1, `rgba(230, 43, 30, ${(0.12 + strain * 0.14).toFixed(3)})`);
      ctx.fillStyle = gf;
      ctx.fill();

      // 2. Soft crimson outer laser glow
      fingerPath();
      ctx.strokeStyle = `rgba(230, 43, 30, ${(0.34 + strain * 0.42).toFixed(3)})`;
      ctx.lineWidth = 4.8;
      ctx.lineJoin = 'round';
      ctx.stroke();

      // 3. Secondary warm-white luminous halo
      fingerPath();
      ctx.strokeStyle = `rgba(255, 248, 242, ${(0.42 + strain * 0.25).toFixed(3)})`;
      ctx.lineWidth = 2.3;
      ctx.stroke();

      // 4. Razor-sharp white primary optical outline
      fingerPath();
      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 1.25;
      ctx.stroke();

      // 5. Anatomical knuckle crease & distal fingertip contour arcs (translucent wireframe detail)
      ctx.strokeStyle = `rgba(255, 255, 255, ${(0.34 + strain * 0.25).toFixed(3)})`;
      ctx.lineWidth = 0.85;
      ctx.beginPath();
      // Proximal knuckle arc near crack lip
      ctx.moveTo(pullStretch * 0.28, -hh * 0.72);
      ctx.quadraticCurveTo(pullStretch * 0.36, 0, pullStretch * 0.28, hh * 0.72);
      // Distal joint / nail arc near fingertip pad
      ctx.moveTo(pullStretch * 0.72, -hh * 0.56);
      ctx.quadraticCurveTo(pullStretch * 0.82, 0, pullStretch * 0.72, hh * 0.56);
      ctx.stroke();

      // Fine crimson force-vector line inside finger pulling outward
      ctx.strokeStyle = `rgba(230, 43, 30, ${(0.48 + strain * 0.45).toFixed(3)})`;
      ctx.lineWidth = 1.0;
      ctx.beginPath();
      ctx.moveTo(3, 0); ctx.lineTo(pullStretch * 0.86, 0);
      ctx.stroke();

      // Incandescent fingertip grip pressure node digging into the dark metal surface!
      ctx.fillStyle = `rgba(230, 43, 30, ${(0.42 + strain * 0.44).toFixed(3)})`;
      ctx.beginPath(); ctx.arc(pullStretch * 0.90, 0, 6.2 + strain * 4.2, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#ffffff';
      ctx.beginPath(); ctx.arc(pullStretch * 0.90, 0, 2.0 + strain * 1.3, 0, Math.PI * 2); ctx.fill();

      ctx.restore();
    });

    ctx.restore();
  }

  function drawBacklitInnerPalm(ctx, side, lipX, cy, scale, strain, accentHex) {
    // Clipped strictly INSIDE the blazing warm-white rift behind the wall:
    // invisible when crack is narrow (only front fingertips show!), gradually revealed as
    // backlit translucent crystal/obsidian-crimson contours tapering organically into blinding backlight!
    ctx.save();
    ctx.translate(lipX, cy);
    ctx.rotate(side === -1 ? (-0.095 + strain * 0.045) : (0.085 - strain * 0.055));
    ctx.scale(side * scale, scale);

    // Open-ended palm contour fading smoothly into the backlight (ZERO hard vertical wrist cutoff!)
    const gFill = ctx.createLinearGradient(4, 0, -135, 0);
    gFill.addColorStop(0, `rgba(17, 18, 21, ${(0.18 + strain * 0.08).toFixed(3)})`);
    gFill.addColorStop(0.50, 'rgba(17, 18, 21, 0.07)');
    gFill.addColorStop(1, 'rgba(17, 18, 21, 0)');
    ctx.beginPath();
    ctx.moveTo(4, -76);
    ctx.lineTo(-42, -68);
    ctx.quadraticCurveTo(-78, -54, -98, -32);
    ctx.lineTo(-138, -32);
    ctx.lineTo(-138, 36);
    ctx.lineTo(-96, 38);
    ctx.quadraticCurveTo(-68, 66, -32, 74);
    ctx.lineTo(4, 78);
    ctx.closePath();
    ctx.fillStyle = gFill;
    ctx.fill();

    // Gradient-faded backlit contour strokes (upper & lower edges dissolve seamlessly into white light!)
    const gRed = ctx.createLinearGradient(4, 0, -132, 0);
    gRed.addColorStop(0, `rgba(230, 43, 30, ${(0.62 + strain * 0.34).toFixed(3)})`);
    gRed.addColorStop(0.65, `rgba(230, 43, 30, ${(0.28 + strain * 0.22).toFixed(3)})`);
    gRed.addColorStop(1, 'rgba(230, 43, 30, 0)');

    const gInk = ctx.createLinearGradient(4, 0, -125, 0);
    gInk.addColorStop(0, `rgba(17, 18, 21, ${(0.55 + strain * 0.20).toFixed(3)})`);
    gInk.addColorStop(0.65, 'rgba(17, 18, 21, 0.18)');
    gInk.addColorStop(1, 'rgba(17, 18, 21, 0)');

    const drawOpenEdges = () => {
      ctx.beginPath();
      ctx.moveTo(4, -76);
      ctx.lineTo(-42, -68);
      ctx.quadraticCurveTo(-78, -54, -98, -32);
      ctx.lineTo(-132, -32);
      ctx.moveTo(4, 78);
      ctx.lineTo(-32, 74);
      ctx.quadraticCurveTo(-68, 66, -96, 38);
      ctx.lineTo(-132, 36);
    };
    drawOpenEdges();
    ctx.strokeStyle = gRed; ctx.lineWidth = 2.6; ctx.stroke();
    drawOpenEdges();
    ctx.strokeStyle = gInk; ctx.lineWidth = 1.05; ctx.stroke();

    // Internal glowing skeletal tension rays fading smoothly inward
    ctx.strokeStyle = gRed;
    ctx.lineWidth = 1.1;
    ctx.beginPath();
    [-62, -20, 24, 64].forEach((fy) => {
      ctx.moveTo(-118, fy * 0.22);
      ctx.quadraticCurveTo(-50, fy * 0.72, 2, fy);
    });
    ctx.stroke();

    // Inner thumb knuckle bracing cleanly behind the torn lip
    ctx.beginPath();
    ctx.moveTo(-46, -66);
    ctx.quadraticCurveTo(-18, -106, 2, -92);
    ctx.quadraticCurveTo(8, -80, -16, -66);
    ctx.closePath();
    ctx.fillStyle = 'rgba(17, 18, 21, 0.12)';
    ctx.fill();
    ctx.strokeStyle = accentHex;
    ctx.lineWidth = 1.4;
    ctx.stroke();

    ctx.restore();
  }

  function drawBarrierTear(ctx, cx, cy, t, {
    enterT = 30.85,
    tearT = 34.25,
    accentHex = '#e62b1e',
    lightBg = '#f3f1ec',
    revealUnderneath = false,
    alpha = 1
  } = {}) {
    if (alpha <= 0.002) return;
    const enterU = easeOutQuint(invLerp(enterT, enterT + 0.55, t));
    if (enterU <= 0.005) return;

    // 3 cinematic tearing phases:
    // Phase 1 (enterT..enterT+1.1s): Razor crack pierces center -> ONLY curled fingertips poke out & hook edges!
    // Phase 2 (enterT+1.1s..tearT):  Fingers yank outward -> bowed jagged rift widens, sparks & snapping filaments!
    // Phase 3 (tearT..tearT+0.55s):  Full-screen tear rips top-to-bottom & flings torn walls off screen!
    const crackZipU = easeOutExpo(invLerp(enterT + 0.08, enterT + 0.82, t));
    const fingerLeftU = easeOutQuint(invLerp(enterT + 0.22, enterT + 1.04, t));
    const fingerRightU = easeOutQuint(invLerp(enterT + 0.36, enterT + 1.18, t));
    const fingerHookU = Math.max(fingerLeftU, fingerRightU);
    const strainU = smooth(enterT + 0.85, tearT - 0.03, t);
    const tearRaw = invLerp(tearT - 0.02, tearT + 0.46, t);
    const tearU = 1 - Math.pow(1 - tearRaw, 2.4);
    const fullOpen = easeOutQuint(invLerp(tearT - 0.05, tearT + 0.30, t));

    // High-frequency physical ripping tremor during strain!
    const tremor = (t < tearT && strainU > 0.08) ? Math.sin(t * 82) * (1.8 + strainU * 3.8) : 0;

    // Bowed lens-shaped tear opening: starts razor narrow (10px half-width -> ONLY fingers visible!)
    // pulls progressively wider at center (up to ~245px half-width before snap), then flings completely off-screen!
    const maxCenterHalf = lerp(10, 245, Math.pow(strainU, 1.35)) + tearU * 980;
    const ripHalfH = lerp(110, 620, crackZipU) + strainU * 380 + tearU * 900;
    const jagScale = lerp(0.18, 1.0, smooth(0.05, 0.75, strainU)) + tearU * 0.45;

    // Build deterministic asymmetric jagged left & right tear contours spanning full height (+-920px)
    const SEGS = 48;
    const yTop = cy - 920, yBot = cy + 920;
    const leftPts = new Array(SEGS + 1);
    const rightPts = new Array(SEGS + 1);
    const asymGrow = smooth(0.04, 0.55, strainU);

    for (let k = 0; k <= SEGS; k++) {
      const f = k / SEGS;
      const y = lerp(yTop, yBot, f);
      const dy = Math.abs(y - cy);
      // Slight diagonal organic shear lean instead of a sterile vertical ruler line!
      const shearX = (y - cy) * -0.052 * (1 - fullOpen * 0.85);
      // Bowed lens profile: widest near y=cy where hands torque apart, pinching sharply at top/bottom tips
      let bow = 0;
      if (dy < ripHalfH) {
        const nr = dy / ripHalfH;
        bow = Math.pow(Math.max(0, 1 - Math.pow(nr, 1.65)), 0.72);
      }
      const profile = lerp(bow, 1.0, fullOpen);

      // Shared interlocking crack spine + genuinely independent left/right fracture teeth
      const jBase = (Math.sin(k * 2.31 + 0.55) * 14 + Math.sin(k * 5.71 + 0.2) * 6.5) * (0.30 + 0.70 * jagScale) * Math.min(1, profile * 1.6 + 0.20);
      const dTooth = (Math.sin(k * 4.07 + 1.1) * 11 + Math.cos(k * 10.9 + 2.0) * 5.0) * asymGrow * Math.min(1, profile * 1.8);
      const asymL = (Math.cos(k * 3.13 + 0.3) * 7.5) * asymGrow * Math.min(1, profile * 1.8);

      const halfGap = maxCenterHalf * profile;
      const halfL = Math.max(2, halfGap + dTooth * 0.5 + asymL);
      const halfR = Math.max(2, halfGap - dTooth * 0.5);
      const tr = (dy < 260) ? tremor * (1 - dy / 260) : 0;

      leftPts[k]  = { x: cx + shearX - halfL + jBase - tr, y, profile };
      rightPts[k] = { x: cx + shearX + halfR + jBase + tr, y, profile };
    }

    const midIdx = SEGS >> 1;
    // Vertically staggered asymmetric grip anchors (left claws higher, right pulls lower!)
    const leftGripIdx = Math.round(SEGS * (0.481 + tearU * 0.014));
    const rightGripIdx = Math.round(SEGS * (0.519 - tearU * 0.012));
    const leftGripX = leftPts[leftGripIdx].x;
    const leftGripY = leftPts[leftGripIdx].y;
    const rightGripX = rightPts[rightGripIdx].x;
    const rightGripY = rightPts[rightGripIdx].y;

    ctx.save();
    ctx.globalAlpha *= alpha * enterU;

    // -----------------------------------------------------------------------
    // 1. INSIDE THE RIPPED OPENING (Clipped strictly to the jagged bowed rift!)
    // -----------------------------------------------------------------------
    if (crackZipU > 0.02) {
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(leftPts[0].x, leftPts[0].y);
      for (let k = 1; k <= SEGS; k++) ctx.lineTo(leftPts[k].x, leftPts[k].y);
      for (let k = SEGS; k >= 0; k--) ctx.lineTo(rightPts[k].x, rightPts[k].y);
      ctx.closePath();
      ctx.clip();

      // If not revealing live gallery underneath yet, fill rift with pure luminous warm archival light!
      if (!revealUnderneath) {
        ctx.fillStyle = lightBg;
        ctx.fillRect(cx - 2400, yTop, 4800, yBot - yTop);

        // Pure incandescent studio core glow (zero muddy pink interior wash!)
        const cav = ctx.createRadialGradient(cx, cy, 8, cx, cy, Math.max(90, maxCenterHalf * 1.45));
        cav.addColorStop(0, '#ffffff');
        cav.addColorStop(0.65, lightBg);
        cav.addColorStop(1, lightBg);
        ctx.fillStyle = cav;
        ctx.fillRect(cx - 2400, yTop, 4800, yBot - yTop);

        // Subtle warm architectural volumetric light rays
        ctx.save();
        ctx.globalAlpha = 0.16 * (1 - tearU);
        for (let r = -3; r <= 3; r++) {
          const ang = r * 0.16;
          ctx.strokeStyle = '#ffffff';
          ctx.lineWidth = r === 0 ? 22 : 8;
          ctx.beginPath();
          ctx.moveTo(cx, cy);
          ctx.lineTo(cx + Math.cos(ang) * 900, cy + Math.sin(ang) * 900);
          ctx.moveTo(cx, cy);
          ctx.lineTo(cx - Math.cos(ang) * 900, cy - Math.sin(ang) * 900);
          ctx.stroke();
        }
        ctx.restore();
      }

      // Backlit inner translucent palms & forearms — HIDDEN while crack is narrow,
      // emerging naturally inside the glowing gap as the hands rip the barrier wide!
      const innerPalmFade = fingerHookU * smooth(24, 95, maxCenterHalf) * (1 - smooth(tearT - 0.01, tearT + 0.16, t));
      if (innerPalmFade > 0.01) {
        const pScale = lerp(0.96, 1.16, strainU);
        ctx.save();
        ctx.globalAlpha *= innerPalmFade;
        drawBacklitInnerPalm(ctx, -1, leftGripX, leftGripY, pScale, strainU, accentHex);
        drawBacklitInnerPalm(ctx,  1, rightGripX, rightGripY, pScale, strainU, accentHex);
        ctx.restore();
      }

      ctx.restore();
    }

    // -----------------------------------------------------------------------
    // 2. SEALED / TORN DARK TITANIUM BARRIER WALLS (Left & Right Halves with 12 Structural Ribs!)
    // -----------------------------------------------------------------------
    const wallExtent = 2600;
    for (let side of [-1, 1]) {
      const pts = side === -1 ? leftPts : rightPts;
      const outerX = cx + side * wallExtent;

      ctx.save();
      ctx.beginPath();
      ctx.moveTo(outerX, yTop);
      ctx.lineTo(pts[0].x, pts[0].y);
      for (let k = 1; k <= SEGS; k++) ctx.lineTo(pts[k].x, pts[k].y);
      ctx.lineTo(outerX, yBot);
      ctx.closePath();

      // Matte architectural dark obsidian-graphite metallic surface
      const wg = ctx.createLinearGradient(pts[midIdx].x, cy, pts[midIdx].x + side * 850, cy);
      wg.addColorStop(0, '#1c202a');
      wg.addColorStop(0.18, '#13161d');
      wg.addColorStop(0.65, '#0c0e13');
      wg.addColorStop(1, '#090a0e');
      ctx.fillStyle = wg;
      ctx.fill();

      // Clip interior architectural barrier ribs (6 on each side = 12 structural walls!) & stress fractures!
      ctx.save();
      ctx.clip();

      const ribW = 115;
      for (let r = 0; r < 6; r++) {
        const rx = pts[midIdx].x + side * (r * ribW + 38);
        ctx.strokeStyle = r === 0 ? 'rgba(243, 242, 238, 0.14)' : 'rgba(243, 242, 238, 0.065)';
        ctx.lineWidth = r === 0 ? 1.5 : 1.0;
        ctx.beginPath(); ctx.moveTo(rx, yTop); ctx.lineTo(rx, yBot); ctx.stroke();

        // Subtle dark metallic panel bevel shade
        ctx.fillStyle = r % 2 === 0 ? 'rgba(255,255,255,0.018)' : 'rgba(0,0,0,0.16)';
        ctx.fillRect(Math.min(rx, rx + side * ribW * 0.5), yTop, ribW * 0.5, yBot - yTop);
      }

      // Horizontal crimson structural lock-seam ripping apart cleanly across both halves!
      ctx.fillStyle = `rgba(230, 43, 30, ${(0.52 * (1 - tearU * 0.5)).toFixed(3)})`;
      ctx.fillRect(Math.min(pts[midIdx].x, outerX), cy - 3, wallExtent, 6);

      // Taut diagonal stress-wrinkle & fracture webs radiating from each side's actual gripping hand!
      if (strainU > 0.06) {
        const gripY = side === -1 ? leftGripY : rightGripY;
        ctx.strokeStyle = `rgba(243, 242, 238, ${(0.18 + strainU * 0.45).toFixed(3)})`;
        ctx.lineWidth = 1.25;
        for (let c = -3; c <= 3; c++) {
          const sy = gripY + c * 52;
          const kIdx = clamp(Math.round(((sy - yTop) / (yBot - yTop)) * SEGS), 1, SEGS - 1);
          const bx = pts[kIdx].x;
          ctx.beginPath();
          ctx.moveTo(bx, sy);
          ctx.lineTo(bx + side * (46 + strainU * 65), sy + c * 14);
          ctx.lineTo(bx + side * (95 + strainU * 110), sy + c * 24 + (c % 2 === 0 ? -12 : 12));
          ctx.stroke();
        }
      }

      // Curled metallic peeled-back bevel highlight hugging the jagged torn edge!
      ctx.strokeStyle = `rgba(210, 218, 232, ${(0.28 + strainU * 0.34).toFixed(3)})`;
      ctx.lineWidth = 7.5;
      ctx.beginPath();
      for (let k = 0; k <= SEGS; k++) {
        const px = pts[k].x + side * 4.5;
        if (k === 0) ctx.moveTo(px, pts[k].y); else ctx.lineTo(px, pts[k].y);
      }
      ctx.stroke();

      ctx.restore(); // end clip

      // Razor-bright incandescent fractured tear lip edge (white-hot inner core + crimson heat halo!)
      ctx.strokeStyle = `rgba(230, 43, 30, ${(0.65 + strainU * 0.35).toFixed(3)})`;
      ctx.lineWidth = 4.6;
      ctx.beginPath();
      for (let k = 0; k <= SEGS; k++) {
        if (k === 0) ctx.moveTo(pts[k].x, pts[k].y); else ctx.lineTo(pts[k].x, pts[k].y);
      }
      ctx.stroke();

      ctx.strokeStyle = '#ffffff';
      ctx.lineWidth = 1.75;
      ctx.beginPath();
      for (let k = 0; k <= SEGS; k++) {
        if (k === 0) ctx.moveTo(pts[k].x, pts[k].y); else ctx.lineTo(pts[k].x, pts[k].y);
      }
      ctx.stroke();

      ctx.restore();
    }

    // -----------------------------------------------------------------------
    // 3. SNAPPING TENSION FILAMENTS & RIP-TIP SPARKS (Real Material Tearing Physics!)
    // -----------------------------------------------------------------------
    if (strainU > 0.04 && tearU < 0.45) {
      ctx.save();
      ctx.globalAlpha *= (1 - tearU * 2.2);
      for (let k = 6; k <= SEGS - 6; k += 3) {
        const L = leftPts[k], R = rightPts[k];
        const span = R.x - L.x;
        // Filaments stretch taut while gap < 210px, then snap into recoiling broken whiskers!
        if (span > 10 && span < 220) {
          const taut = 1 - span / 220;
          ctx.strokeStyle = k % 2 === 0
            ? `rgba(255, 255, 255, ${(taut * 0.85).toFixed(3)})`
            : `rgba(230, 43, 30, ${(taut * 0.90).toFixed(3)})`;
          ctx.lineWidth = 0.8 + taut * 1.1;
          ctx.beginPath();
          ctx.moveTo(L.x, L.y);
          ctx.quadraticCurveTo((L.x + R.x) * 0.5, L.y + Math.sin(k * 3.1) * 6 * taut, R.x, R.y);
          ctx.stroke();
        }
      }

      // Flying jagged dark-metallic tear shards & glowing ember splinters ejected along the ripping seam!
      const shardU = smooth(0.35, 1.0, strainU) + tearU * 1.2;
      if (shardU > 0.05) {
        for (let s = 0; s < 14; s++) {
          const side = s % 2 === 0 ? -1 : 1;
          const kIdx = clamp(10 + ((s * 5) % (SEGS - 20)), 4, SEGS - 4);
          const basePt = side === -1 ? leftPts[kIdx] : rightPts[kIdx];
          const ph = ((t * 1.6 + s * 0.29) % 1.0);
          const dx = side * (14 + ph * (95 + tearU * 260)) + Math.sin(s * 2.1) * 18;
          const dy = Math.cos(s * 3.7) * (32 + ph * 85);
          const sx = basePt.x + dx;
          const sy = basePt.y + dy;
          const sz = (3.5 + (s % 4) * 2.4) * (1 - ph * 0.55);
          ctx.save();
          ctx.translate(sx, sy);
          ctx.rotate(s * 1.2 + ph * 4.0 * side);
          ctx.fillStyle = s % 3 === 0 ? accentHex : '#1b1f29';
          ctx.strokeStyle = 'rgba(255,255,255,0.68)';
          ctx.lineWidth = 0.85;
          ctx.beginPath();
          ctx.moveTo(-sz, -sz * 0.4); ctx.lineTo(sz * 1.2, 0); ctx.lineTo(-sz * 0.4, sz * 0.7);
          ctx.closePath();
          ctx.fill(); ctx.stroke();
          ctx.restore();
        }
      }

      // Sharp energy sparks erupting from the upper & lower actively-ripping crack tips!
      if (ripHalfH < 720) {
        [-1, 1].forEach((dir) => {
          const tipY = cy + dir * ripHalfH * 0.92;
          const tg = ctx.createRadialGradient(cx, tipY, 0, cx, tipY, 44);
          tg.addColorStop(0, 'rgba(255, 255, 255, 0.92)');
          tg.addColorStop(0.4, 'rgba(230, 43, 30, 0.55)');
          tg.addColorStop(1, 'rgba(230, 43, 30, 0)');
          ctx.fillStyle = tg;
          ctx.beginPath(); ctx.arc(cx, tipY, 44, 0, Math.PI * 2); ctx.fill();
        });
      }
      ctx.restore();
    }

    // -----------------------------------------------------------------------
    // 4. FRONT LAYER: ONLY CURLED TRANSLUCENT LIGHT-OUTLINE FINGERTIPS GRIPPING THE LIPS!
    //    Stage 1 (31.2s): ONLY fingers visible emerging from razor-thin crack!
    //    Stage 2 (32.5..34.2s): Fingers dig in & rip the barrier wide apart!
    //    Stage 3 (34.25s+): Swift vanish inside the full-screen breakthrough!
    // -----------------------------------------------------------------------
    const gripExit = 1 - smooth(tearT - 0.01, tearT + 0.14, t);
    if (fingerHookU * gripExit > 0.01) {
      const fScale = lerp(0.86, 1.18, strainU);
      if (fingerLeftU > 0.01) {
        ctx.save();
        ctx.globalAlpha *= smooth(0.0, 0.25, fingerLeftU) * gripExit;
        drawCurledGrippingFingers(ctx, -1, leftGripX, leftGripY, fScale * lerp(0.62, 1.0, fingerLeftU), strainU, accentHex, fingerLeftU);
        ctx.restore();
      }
      if (fingerRightU > 0.01) {
        ctx.save();
        ctx.globalAlpha *= smooth(0.0, 0.25, fingerRightU) * gripExit;
        drawCurledGrippingFingers(ctx,  1, rightGripX, rightGripY, fScale * lerp(0.62, 1.0, fingerRightU), strainU, accentHex, fingerRightU);
        ctx.restore();
      }
    }

    ctx.restore();
  }

  // =========================================================================
  // Z-TUNNEL FLY-THROUGH, 3D PLANE FLIP & OCCLUSION WIPE (Universal Spatial Primitives)
  // =========================================================================
  function drawTunnelFrames(ctx, cx, cy, t, {
    count = 10,
    speed = 2.6,
    baseSize = 240,
    shape = 'rect', // 'rect' | 'circle' | 'hex'
    accentEvery = 3,
    accentHex = '#e62b1e',
    alpha = 1
  } = {}) {
    if (alpha <= 0.002) return;
    ctx.save();
    ctx.globalAlpha *= alpha;
    for (let i = 0; i < count; i++) {
      // Continuous looping depth u in [0..1] rushing toward camera!
      const u = ((i / count) + t * speed * 0.18) % 1.0;
      const scale = Math.pow(7.5, u) * 0.35;
      const fade = smooth(0.0, 0.18, u) * (1 - smooth(0.76, 1.0, u));
      const isAcc = i % accentEvery === 0;
      const r = baseSize * scale;

      ctx.strokeStyle = isAcc
        ? `rgba(230, 43, 30, ${(fade * 0.72).toFixed(3)})`
        : `rgba(243, 242, 238, ${(fade * 0.28).toFixed(3)})`;
      ctx.lineWidth = isAcc ? 2.0 : 1.1;

      if (shape === 'circle') {
        ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.stroke();
      } else if (shape === 'hex') {
        ctx.beginPath();
        for (let k = 0; k < 6; k++) {
          const a = (k / 6) * Math.PI * 2 + u * 0.35;
          const px = cx + Math.cos(a) * r, py = cy + Math.sin(a) * r;
          if (k === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
        ctx.closePath(); ctx.stroke();
      } else {
        ctx.strokeRect(cx - r * 1.4, cy - r * 0.8, r * 2.8, r * 1.6);
      }
    }
    ctx.restore();
  }

  /**
   * Museum-grade 3D Translucent Architectural Optical Portal Corridor (zero solid chunky fan blades!).
   * Draws receding sheer-glass wireframe portals along Z-axis with perspective vanishing rails,
   * corner optical calipers, optional accent lintels, and a central obsidian aperture core.
   */
  function drawOpticalCorridor(ctx, cx, cy, progressU, {
    portals = 11,
    aspect = 1.48,
    baseRadius = 155,
    accentPredicate = (i) => i >= 6,
    labels = null,
    isLightBg = true,
    accentHex = '#e62b1e',
    coreRadius = 0,
    alpha = 1
  } = {}) {
    const p = clamp(progressU, 0, 1);
    if (alpha <= 0.002 || p <= 0.002) return;

    ctx.save();
    ctx.globalAlpha *= alpha;

    // 1. Subtle 4-corner perspective vanishing rails receding straight into center infinity
    const railLen = baseRadius * 9.5;
    const railStroke = isLightBg ? 'rgba(17, 18, 21, 0.14)' : 'rgba(243, 242, 238, 0.14)';
    ctx.strokeStyle = railStroke;
    ctx.lineWidth = 1.0;
    [[-aspect, -1], [aspect, -1], [aspect, 1], [-aspect, 1]].forEach(([dx, dy]) => {
      const len = Math.hypot(dx, dy);
      ctx.beginPath();
      ctx.moveTo(cx + (dx / len) * Math.max(12, coreRadius * 0.92), cy + (dy / len) * Math.max(12, coreRadius * 0.92));
      ctx.lineTo(cx + (dx / len) * railLen, cy + (dy / len) * railLen);
      ctx.stroke();
    });

    // 2. Receding Translucent Wireframe Portals rushing FULL-BLEED past camera (drawn BEFORE core so tiny back portals tuck cleanly behind the eclipse!)
    const items = [];
    for (let i = 0; i < portals; i++) {
      const u = ((i / portals) + p * 1.45) % 1.0;
      items.push({ i, u });
    }
    items.sort((a, b) => a.u - b.u);

    items.forEach(({ i, u }) => {
      const sc = Math.pow(12.5, u) * 0.24;
      const hw = baseRadius * aspect * sc;
      const hh = baseRadius * sc;
      // Skip inner portals already eclipsed by the central obsidian core
      if (coreRadius > 2 && hh < coreRadius * 0.98) return;
      const fade = smooth(0.0, 0.14, u) * (1 - smooth(0.86, 1.0, u));
      if (fade <= 0.01) return;

      const isAcc = typeof accentPredicate === 'function' ? accentPredicate(i) : false;
      const ch = Math.min(hw, hh) * 0.14;

      const drawChamfer = () => {
        ctx.beginPath();
        ctx.moveTo(cx - hw + ch, cy - hh);
        ctx.lineTo(cx + hw - ch, cy - hh);
        ctx.lineTo(cx + hw, cy - hh + ch);
        ctx.lineTo(cx + hw, cy + hh - ch);
        ctx.lineTo(cx + hw - ch, cy + hh);
        ctx.lineTo(cx - hw + ch, cy + hh);
        ctx.lineTo(cx - hw, cy + hh - ch);
        ctx.lineTo(cx - hw, cy - hh + ch);
        ctx.closePath();
      };

      ctx.save();
      ctx.globalAlpha *= fade;

      drawChamfer();
      ctx.fillStyle = isLightBg
        ? (isAcc ? 'rgba(230, 43, 30, 0.024)' : 'rgba(17, 18, 21, 0.020)')
        : (isAcc ? 'rgba(230, 43, 30, 0.04)' : 'rgba(243, 242, 238, 0.025)');
      ctx.fill();

      drawChamfer();
      ctx.strokeStyle = isAcc
        ? `rgba(230, 43, 30, ${(0.58 + u * 0.38).toFixed(3)})`
        : (isLightBg ? `rgba(17, 18, 21, ${(0.34 + u * 0.44).toFixed(3)})` : `rgba(243, 242, 238, ${(0.30 + u * 0.45).toFixed(3)})`);
      ctx.lineWidth = isAcc ? 2.0 : 1.2;
      ctx.stroke();

      if (isAcc) {
        const lintelW = hw * 0.48;
        ctx.fillStyle = accentHex;
        ctx.fillRect(cx - lintelW, cy - hh - 1.5, lintelW * 2, 3.2);
        ctx.fillRect(cx - lintelW, cy + hh - 1.5, lintelW * 2, 3.2);
      }

      const tk = Math.min(22, ch * 0.85);
      ctx.strokeStyle = isAcc ? accentHex : (isLightBg ? 'rgba(17, 18, 21, 0.55)' : 'rgba(243, 242, 238, 0.55)');
      ctx.lineWidth = 1.65;
      ctx.beginPath();
      ctx.moveTo(cx - hw, cy - hh + ch + tk); ctx.lineTo(cx - hw, cy - hh + ch); ctx.lineTo(cx - hw + ch, cy - hh);
      ctx.moveTo(cx + hw - ch, cy - hh); ctx.lineTo(cx + hw, cy - hh + ch); ctx.lineTo(cx + hw, cy - hh + ch + tk);
      ctx.moveTo(cx + hw, cy + hh - ch - tk); ctx.lineTo(cx + hw, cy + hh - ch); ctx.lineTo(cx + hw - ch, cy + hh);
      ctx.moveTo(cx - hw + ch, cy + hh); ctx.lineTo(cx - hw, cy + hh - ch); ctx.lineTo(cx - hw, cy + hh - ch - tk);
      ctx.stroke();

      if (labels && labels[i] && u > 0.28 && u < 0.78) {
        ctx.font = '600 12px "JetBrains Mono", monospace';
        ctx.fillStyle = isAcc ? accentHex : (isLightBg ? 'rgba(17, 18, 21, 0.55)' : 'rgba(243, 242, 238, 0.55)');
        ctx.textAlign = 'right'; ctx.textBaseline = 'bottom';
        ctx.fillText(labels[i], cx + hw - ch - 8, cy - hh - 6);
      }

      ctx.restore();
    });

    // 3. Central Velvet Obsidian Aperture + Precision Leica Reticle Ring (cleanly on top, zero interior clutter!)
    if (coreRadius > 2) {
      ctx.fillStyle = '#08090c';
      ctx.beginPath(); ctx.arc(cx, cy, coreRadius, 0, Math.PI * 2); ctx.fill();

      ctx.strokeStyle = 'rgba(243, 242, 238, 0.20)';
      ctx.lineWidth = 0.9;
      ctx.beginPath(); ctx.arc(cx, cy, coreRadius * 0.78, 0, Math.PI * 2); ctx.stroke();
      ctx.strokeStyle = 'rgba(230, 43, 30, 0.44)';
      ctx.beginPath(); ctx.arc(cx, cy, coreRadius * 0.52, 0, Math.PI * 2); ctx.stroke();

      ctx.strokeStyle = accentHex;
      ctx.lineWidth = 2.2;
      ctx.beginPath(); ctx.arc(cx, cy, coreRadius, 0, Math.PI * 2); ctx.stroke();

      ctx.strokeStyle = 'rgba(243, 242, 238, 0.34)';
      ctx.lineWidth = 0.95;
      for (let k = 0; k < 36; k++) {
        const a = (k / 36) * Math.PI * 2 + p * 0.6;
        const maj = k % 3 === 0;
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(a) * (coreRadius - (maj ? 10 : 5)), cy + Math.sin(a) * (coreRadius - (maj ? 10 : 5)));
        ctx.lineTo(cx + Math.cos(a) * coreRadius, cy + Math.sin(a) * coreRadius);
        ctx.stroke();
      }
    }

    ctx.restore();
  }

  function drawPlaneFlip(ctx, cx, cy, flipRad, drawFront, drawBack) {
    const c = Math.cos(flipRad);
    const sx = Math.abs(c);
    if (sx < 0.004) return;
    ctx.save();
    ctx.translate(cx, cy);
    ctx.scale(sx, 1);
    ctx.translate(-cx, -cy);
    if (c >= 0) {
      if (typeof drawFront === 'function') drawFront(ctx, sx);
    } else {
      if (typeof drawBack === 'function') drawBack(ctx, sx);
    }
    ctx.restore();
  }

  function drawOcclusionWipe(ctx, W, H, u, {
    color = '#0a0b0d',
    accentEdge = '#e62b1e',
    barWidthRatio = 0.28
  } = {}) {
    const p = clamp(u, 0, 1);
    if (p <= 0.002 || p >= 0.998) return;
    const bw = W * barWidthRatio;
    const x = lerp(-bw, W + bw, easeInOutCubic(p));
    ctx.save();
    ctx.fillStyle = color;
    ctx.fillRect(x - bw * 0.5, 0, bw, H);
    ctx.fillStyle = accentEdge;
    ctx.fillRect(x - bw * 0.5, 0, 3, H);
    ctx.fillRect(x + bw * 0.5 - 3, 0, 3, H);
    ctx.restore();
  }

  // =========================================================================
  // UNIFIED 3D-READY PINHOLE CAMERA STATE
  // =========================================================================
  function makeCameraState({
    x = 0,
    y = 0,
    zoom = 1,
    roll = 0,
    focusZ = 0,
    focalLen = 1000,
    shakeX = 0,
    shakeY = 0,
    dofSpan = 280
  } = {}) {
    const safeZoom = Math.max(0.02, zoom);
    const camZ = focalLen / safeZoom;

    function planeInfo(planeZ = 0) {
      const dz = camZ - planeZ;
      if (dz <= 90) {
        return { visible: false, scale: 0, dz, proximityFade: 0, defocus: 1 };
      }
      const scale = focalLen / dz;
      const proximityFade = planeZ > 0 ? smooth(150, 340, dz) : 1;
      const defocus = clamp(Math.abs(planeZ - focusZ) / Math.max(1, dofSpan), 0, 1);
      return { visible: true, scale, dz, proximityFade, defocus };
    }

    function applyPlane(ctx, viewW, viewH, planeZ = 0) {
      const info = planeInfo(planeZ);
      if (!info.visible) return info;
      ctx.translate(viewW * 0.5 + shakeX, viewH * 0.5 + shakeY);
      if (roll !== 0) ctx.rotate(roll);
      ctx.scale(info.scale, info.scale);
      ctx.translate(-x, -y);
      return info;
    }

    function projectPoint(wx, wy, planeZ = 0, viewW = 1920, viewH = 1080) {
      const info = planeInfo(planeZ);
      if (!info.visible) return null;
      const rx = (wx - x) * info.scale;
      const ry = (wy - y) * info.scale;
      const c = Math.cos(roll), s = Math.sin(roll);
      return {
        sx: viewW * 0.5 + shakeX + rx * c - ry * s,
        sy: viewH * 0.5 + shakeY + rx * s + ry * c,
        scale: info.scale,
        proximityFade: info.proximityFade
      };
    }

    function toCineCam() {
      return { x, y, z: camZ, zoom: safeZoom, rot: roll };
    }

    function to3D(viewH = 1080) {
      const fovY = (2 * Math.atan((viewH * 0.5) / focalLen) * 180) / Math.PI;
      return {
        position: [x, -y, camZ],
        lookAt: [x, -y, 0],
        fovY,
        roll,
        focusDist: Math.max(10, camZ - focusZ)
      };
    }

    return {
      x, y, z: camZ, zoom: safeZoom, roll, focusZ, focalLen, shakeX, shakeY,
      planeInfo, applyPlane, projectPoint, toCineCam, to3D
    };
  }

  // =========================================================================
  // INTERACTIVE WORLD-SPACE TYPOGRAPHY PRIMITIVES (CFDirector.Text)
  // =========================================================================
  function drawBeamWipeText(ctx, text, x, y, actorX, {
    font = '600 58px "Noto Sans SC", "Space Grotesk", sans-serif',
    litColor = '#f3f2ee',
    ghostColor = 'rgba(243, 242, 238, 0.14)',
    accentColor = '#e62b1e',
    letterSpacing = 12,
    align = 'left',
    baseline = 'middle',
    glintWidth = 96,
    alpha = 1
  } = {}) {
    if (alpha <= 0.002) return null;
    ctx.save();
    ctx.globalAlpha *= alpha;
    ctx.font = font;
    ctx.textBaseline = baseline;
    ctx.textAlign = 'left';

    const chars = Array.from(text);
    const widths = chars.map((ch) => ctx.measureText(ch).width);
    const totalW = widths.reduce((a, b) => a + b, 0) + Math.max(0, chars.length - 1) * letterSpacing;
    const startX = align === 'center' ? x - totalW * 0.5 : align === 'right' ? x - totalW : x;

    let cx = startX;
    ctx.fillStyle = ghostColor;
    for (let i = 0; i < chars.length; i++) {
      ctx.fillText(chars[i], cx, y);
      cx += widths[i] + letterSpacing;
    }

    if (actorX > startX - 4) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(startX - 28, y - 110, Math.max(0, actorX - (startX - 28)), 220);
      ctx.clip();

      cx = startX;
      ctx.fillStyle = litColor;
      for (let i = 0; i < chars.length; i++) {
        ctx.fillText(chars[i], cx, y);
        cx += widths[i] + letterSpacing;
      }

      if (actorX >= startX - 10 && actorX <= startX + totalW + glintWidth) {
        const g = ctx.createLinearGradient(actorX - glintWidth, y, actorX + 4, y);
        g.addColorStop(0, 'rgba(230, 43, 30, 0)');
        g.addColorStop(0.72, 'rgba(230, 43, 30, 0.55)');
        g.addColorStop(1, 'rgba(255, 255, 255, 0.95)');
        ctx.fillStyle = g;
        cx = startX;
        for (let i = 0; i < chars.length; i++) {
          if (cx + widths[i] >= actorX - glintWidth && cx <= actorX + 6) {
            ctx.fillText(chars[i], cx, y);
          }
          cx += widths[i] + letterSpacing;
        }
      }
      ctx.restore();

      if (actorX >= startX && actorX <= startX + totalW) {
        ctx.strokeStyle = accentColor;
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.moveTo(actorX, y - 32);
        ctx.lineTo(actorX, y + 32);
        ctx.stroke();
      }
    }

    ctx.restore();
    return { startX, endX: startX + totalW, totalW };
  }

  function drawApertureText(ctx, text, x, y, u, {
    font = '500 54px "Noto Sans SC", "Space Grotesk", sans-serif',
    color = '#f3f2ee',
    lineColor = 'rgba(243, 242, 238, 0.28)',
    accentColor = '#e62b1e',
    slotHeight = 76,
    letterSpacing = 5,
    showRules = true,
    ruleExtraW = 64,
    align = 'center',
    alpha = 1
  } = {}) {
    const p = clamp(u, 0, 1);
    if (p <= 0.002 || alpha <= 0.002) return;

    const lineDraw = easeOutExpo(invLerp(0, 0.35, p));
    const openU = easeOutQuint(invLerp(0.10, 0.85, p));
    const textSlide = easeOutExpo(invLerp(0.16, 1.0, p));

    ctx.save();
    ctx.globalAlpha *= alpha;
    ctx.font = font;
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';

    const chars = Array.from(text);
    const widths = chars.map((ch) => ctx.measureText(ch).width);
    const totalW = widths.reduce((a, b) => a + b, 0) + Math.max(0, chars.length - 1) * letterSpacing;
    const halfSlot = (slotHeight * 0.5) * openU;

    const leftX = align === 'left' ? x : align === 'right' ? x - totalW : x - totalW * 0.5;
    const centerX = leftX + totalW * 0.5;
    const ruleHalfW = (totalW * 0.5 + ruleExtraW) * lineDraw;

    if (showRules) {
      ctx.strokeStyle = lineColor;
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      if (align === 'left') {
        const rw = (totalW + ruleExtraW) * lineDraw;
        ctx.moveTo(leftX, y - halfSlot); ctx.lineTo(leftX + rw, y - halfSlot);
        ctx.moveTo(leftX, y + halfSlot); ctx.lineTo(leftX + rw, y + halfSlot);
      } else if (align === 'right') {
        const rw = (totalW + ruleExtraW) * lineDraw;
        ctx.moveTo(leftX + totalW - rw, y - halfSlot); ctx.lineTo(leftX + totalW, y - halfSlot);
        ctx.moveTo(leftX + totalW - rw, y + halfSlot); ctx.lineTo(leftX + totalW, y + halfSlot);
      } else {
        ctx.moveTo(centerX - ruleHalfW, y - halfSlot); ctx.lineTo(centerX + ruleHalfW, y - halfSlot);
        ctx.moveTo(centerX - ruleHalfW, y + halfSlot); ctx.lineTo(centerX + ruleHalfW, y + halfSlot);
      }
      ctx.stroke();

      if (lineDraw > 0.2) {
        const tickX = align === 'left' ? leftX : align === 'right' ? leftX + totalW - 14 * lineDraw : centerX - ruleHalfW;
        ctx.fillStyle = accentColor;
        ctx.fillRect(tickX, y - halfSlot - 2.5, 14 * lineDraw, 2.5);
      }
    }

    if (halfSlot > 1) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(leftX - 24, y - halfSlot, totalW + 48, halfSlot * 2);
      ctx.clip();

      const dy = (1 - textSlide) * (slotHeight * 0.55);
      ctx.fillStyle = color;
      let cx = leftX;
      for (let i = 0; i < chars.length; i++) {
        ctx.fillText(chars[i], cx, y + dy);
        cx += widths[i] + letterSpacing;
      }
      ctx.restore();
    }

    ctx.restore();
  }

  function drawNodeCallout(ctx, indexLabel, title, nodeX, nodeY, triggerTau, {
    side = 'right',
    offsetX = 82,
    offsetY = -48,
    inkColor = '#f3f2ee',
    accentColor = '#e62b1e',
    titleFont = '600 40px "Noto Sans SC", sans-serif',
    idxFont = '500 15px "JetBrains Mono", monospace',
    subText = '',
    subFont = '400 20px "Noto Sans SC", sans-serif',
    subColor = 'rgba(243, 242, 238, 0.65)',
    alpha = 1
  } = {}) {
    if (alpha <= 0.002) return;
    const active = triggerTau > 0;
    const sp = active ? springOut(triggerTau, 0.66, 17) : 0;
    const lineU = active ? easeOutExpo(clamp(triggerTau / 0.32, 0, 1)) : 0;
    const textU = active ? easeOutExpo(clamp((triggerTau - 0.08) / 0.42, 0, 1)) : 0;

    ctx.save();
    ctx.globalAlpha *= alpha;

    ctx.strokeStyle = active ? accentColor : 'rgba(243, 242, 238, 0.28)';
    ctx.lineWidth = active ? 1.8 : 1.0;
    ctx.beginPath();
    ctx.arc(nodeX, nodeY, active ? 10 * clamp(sp, 0.4, 1.25) : 5.5, 0, Math.PI * 2);
    ctx.stroke();

    ctx.fillStyle = active ? '#ffffff' : 'rgba(243, 242, 238, 0.45)';
    ctx.beginPath();
    ctx.arc(nodeX, nodeY, active ? 3.5 : 2.2, 0, Math.PI * 2);
    ctx.fill();

    if (active && triggerTau < 1.1) {
      const rp = triggerTau / 1.1;
      ctx.strokeStyle = `rgba(230, 43, 30, ${(1 - rp) * 0.72})`;
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.arc(nodeX, nodeY, 10 + rp * 54, 0, Math.PI * 2);
      ctx.stroke();
    }

    if (lineU > 0.01) {
      const dir = side === 'left' ? -1 : 1;
      const elbowX = nodeX + dir * offsetX * 0.45;
      const elbowY = nodeY + offsetY;
      const endX = nodeX + dir * offsetX;

      ctx.strokeStyle = 'rgba(243, 242, 238, 0.42)';
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(nodeX, nodeY);
      const midU = clamp(lineU * 1.8, 0, 1);
      ctx.lineTo(lerp(nodeX, elbowX, midU), lerp(nodeY, elbowY, midU));
      if (lineU > 0.5) {
        const seg2 = clamp((lineU - 0.5) * 2, 0, 1);
        ctx.lineTo(lerp(elbowX, endX, seg2), elbowY);
      }
      ctx.stroke();

      if (textU > 0.01) {
        const tx = endX + dir * 16 + dir * (1 - textU) * 18;
        ctx.globalAlpha *= textU;
        ctx.textAlign = side === 'left' ? 'right' : 'left';
        ctx.textBaseline = 'alphabetic';
        ctx.font = idxFont;
        ctx.fillStyle = accentColor;
        ctx.fillText(indexLabel, tx, elbowY - 12);

        ctx.font = titleFont;
        ctx.fillStyle = inkColor;
        ctx.fillText(title, tx, elbowY + 32);

        if (subText) {
          ctx.font = subFont;
          ctx.fillStyle = subColor;
          ctx.fillText(subText, tx, elbowY + 64);
        }
      }
    }

    ctx.restore();
  }

  function drawPartingHeadline(ctx, leftText, rightText, cx, cy, splitTau, {
    maxSplit = 230,
    baseGap = 32,
    font = '700 124px "Noto Sans SC", "Space Grotesk", sans-serif',
    color = '#111215',
    alpha = 1
  } = {}) {
    if (alpha <= 0.002) return 0;
    const sp = splitTau > 0 ? springOut(splitTau, 0.56, 13.5) : 0;
    const offset = baseGap + maxSplit * sp;

    ctx.save();
    ctx.globalAlpha *= alpha;
    ctx.font = font;
    ctx.fillStyle = color;
    ctx.textBaseline = 'middle';

    ctx.textAlign = 'right';
    ctx.fillText(leftText, cx - offset, cy);

    ctx.textAlign = 'left';
    ctx.fillText(rightText, cx + offset, cy);
    ctx.restore();
    return offset;
  }

  function drawEditorialBlock(ctx, {
    x = 0,
    y = 0,
    align = 'left',
    kicker = '',
    hero = '',
    heroAccent = '',
    body = '',
    body2 = '',
    u = 1,
    isLight = false,
    accentColor = '#e62b1e',
    heroSize = 96,
    bodySize = 30,
    alpha = 1
  }) {
    const p = clamp(u, 0, 1);
    if (p <= 0.002 || alpha <= 0.002) return;

    const uK = easeOutExpo(invLerp(0.00, 0.45, p));
    const uH = easeOutQuint(invLerp(0.06, 0.72, p));
    const uR = easeOutExpo(invLerp(0.14, 0.65, p));
    const uB = easeOutExpo(invLerp(0.22, 0.92, p));

    const ink = isLight ? '#111215' : '#f3f2ee';
    const dim = isLight ? 'rgba(17, 18, 21, 0.72)' : 'rgba(243, 242, 238, 0.76)';

    ctx.save();
    ctx.globalAlpha *= alpha;
    ctx.textAlign = align;
    ctx.textBaseline = 'alphabetic';

    if (kicker && uK > 0.01) {
      ctx.save();
      ctx.globalAlpha *= uK;
      ctx.font = '600 16px "JetBrains Mono", "Noto Sans SC", monospace';
      ctx.fillStyle = accentColor;
      ctx.fillText(kicker, x, y - heroSize * 0.88 + (1 - uK) * 14);
      ctx.restore();
    }

    if ((hero || heroAccent) && uH > 0.01) {
      ctx.save();
      const clipH = heroSize * 1.35;
      ctx.beginPath();
      ctx.rect(x - 1200, y - heroSize * 1.05, 2400, clipH);
      ctx.clip();

      const dy = (1 - uH) * (heroSize * 0.72);
      ctx.font = `700 ${heroSize}px "Space Grotesk", "Noto Sans SC", sans-serif`;

      if (heroAccent) {
        const wMain = ctx.measureText(hero).width;
        const wAcc = ctx.measureText(heroAccent).width;
        if (align === 'left') {
          ctx.textAlign = 'left';
          ctx.fillStyle = ink; ctx.fillText(hero, x, y + dy);
          ctx.fillStyle = accentColor; ctx.fillText(heroAccent, x + wMain + 4, y + dy);
        } else if (align === 'right') {
          ctx.textAlign = 'right';
          ctx.fillStyle = accentColor; ctx.fillText(heroAccent, x, y + dy);
          ctx.fillStyle = ink; ctx.fillText(hero, x - wAcc - 4, y + dy);
        } else {
          const sx = x - (wMain + wAcc + 4) * 0.5;
          ctx.textAlign = 'left';
          ctx.fillStyle = ink; ctx.fillText(hero, sx, y + dy);
          ctx.fillStyle = accentColor; ctx.fillText(heroAccent, sx + wMain + 4, y + dy);
        }
      } else {
        ctx.fillStyle = ink;
        ctx.fillText(hero, x, y + dy);
      }
      ctx.restore();
    }

    const ruleW = 68 * uR;
    if (ruleW > 1) {
      ctx.fillStyle = accentColor;
      const rx = align === 'left' ? x : align === 'right' ? x - ruleW : x - ruleW * 0.5;
      ctx.fillRect(rx, y + 26, ruleW, 2.5);
    }

    if (body && uB > 0.01) {
      ctx.save();
      ctx.globalAlpha *= uB;
      ctx.textAlign = align;
      ctx.font = `500 ${bodySize}px "Noto Sans SC", sans-serif`;
      ctx.fillStyle = dim;
      ctx.fillText(body, x, y + 72 + (1 - uB) * 16);
      if (body2) {
        ctx.fillText(body2, x, y + 72 + bodySize * 1.45 + (1 - uB) * 20);
      }
      ctx.restore();
    }

    ctx.restore();
  }

  function createRackFocusSprite(text, {
    font = '700 360px "Space Grotesk", "Noto Sans SC", sans-serif',
    color = 'rgba(243, 242, 238, 0.14)',
    blurPx = 14,
    pad = 64
  } = {}) {
    if (typeof root.document === 'undefined') {
      return { text, w: 400, h: 200, sharp: null, soft: null };
    }
    const probe = root.document.createElement('canvas').getContext('2d');
    probe.font = font;
    const m = probe.measureText(text);
    const w = Math.ceil(m.width + pad * 2);
    const h = Math.ceil(460 + pad * 2);

    function bake(blur) {
      const c = root.document.createElement('canvas');
      c.width = w;
      c.height = h;
      const g = c.getContext('2d');
      if (blur > 0) g.filter = `blur(${blur}px)`;
      g.font = font;
      g.fillStyle = color;
      g.textAlign = 'center';
      g.textBaseline = 'middle';
      g.fillText(text, w * 0.5, h * 0.5);
      return c;
    }

    return { text, w, h, sharp: bake(0), soft: bake(blurPx) };
  }

  function drawRackFocusSprite(ctx, sprite, x, y, defocus = 0, alpha = 1) {
    if (!sprite || !sprite.sharp || alpha <= 0.002) return;
    const d = clamp(defocus, 0, 1);
    ctx.save();
    if (1 - d > 0.01) {
      ctx.globalAlpha = alpha * (1 - d);
      ctx.drawImage(sprite.sharp, x - sprite.w * 0.5, y - sprite.h * 0.5);
    }
    if (d > 0.01) {
      ctx.globalAlpha = alpha * d;
      ctx.drawImage(sprite.soft, x - sprite.w * 0.5, y - sprite.h * 0.5);
    }
    ctx.restore();
  }

  // =========================================================================
  // 2.5D MULTI-PLANE ARCHITECTURAL ATMOSPHERE
  // =========================================================================
  function drawFarGrid(ctx, cam, W, H, {
    planeZ = Z_PLANES.FAR,
    step = 260,
    isLight = false,
    alpha = 1
  } = {}) {
    if (alpha <= 0.002) return;
    ctx.save();
    const info = cam.applyPlane(ctx, W, H, planeZ);
    if (!info.visible) { ctx.restore(); return; }

    ctx.globalAlpha = alpha;
    const halfW = (W / info.scale) * 0.85;
    const halfH = (H / info.scale) * 0.85;
    const x0 = Math.floor((cam.x - halfW) / step) * step;
    const x1 = Math.ceil((cam.x + halfW) / step) * step;
    const y0 = Math.floor((cam.y - halfH) / step) * step;
    const y1 = Math.ceil((cam.y + halfH) / step) * step;

    ctx.strokeStyle = isLight ? 'rgba(17, 18, 21, 0.052)' : 'rgba(243, 242, 238, 0.046)';
    ctx.lineWidth = 1.0 / info.scale;
    ctx.beginPath();
    for (let gx = x0; gx <= x1; gx += step) { ctx.moveTo(gx, y0); ctx.lineTo(gx, y1); }
    for (let gy = y0; gy <= y1; gy += step) { ctx.moveTo(x0, gy); ctx.lineTo(x1, gy); }
    ctx.stroke();

    ctx.strokeStyle = isLight ? 'rgba(17, 18, 21, 0.13)' : 'rgba(243, 242, 238, 0.12)';
    const cr = 7 / info.scale;
    ctx.beginPath();
    for (let gx = x0; gx <= x1; gx += step * 2) {
      for (let gy = y0; gy <= y1; gy += step * 2) {
        ctx.moveTo(gx - cr, gy); ctx.lineTo(gx + cr, gy);
        ctx.moveTo(gx, gy - cr); ctx.lineTo(gx, gy + cr);
      }
    }
    ctx.stroke();
    ctx.restore();
  }

  function drawNearParallaxTicks(ctx, cam, W, H, markers, {
    planeZ = Z_PLANES.NEAR,
    isLight = false,
    alpha = 1
  } = {}) {
    if (alpha <= 0.002 || !markers || !markers.length) return;
    ctx.save();
    const info = cam.applyPlane(ctx, W, H, planeZ);
    if (!info.visible || info.proximityFade <= 0.01) { ctx.restore(); return; }

    ctx.globalAlpha = alpha * info.proximityFade;
    const strokeMain = isLight ? 'rgba(17, 18, 21, 0.15)' : 'rgba(243, 242, 238, 0.15)';
    const accent = 'rgba(230, 43, 30, 0.42)';

    for (let i = 0; i < markers.length; i++) {
      const m = markers[i];
      ctx.strokeStyle = m.accent ? accent : strokeMain;
      ctx.lineWidth = (m.accent ? 1.5 : 1.0) / info.scale;
      const half = (m.len * 0.5) / Math.max(1, info.scale * 0.45);
      ctx.beginPath();
      if (m.kind === 'vline') {
        ctx.moveTo(m.x, m.y - half); ctx.lineTo(m.x, m.y + half);
      } else {
        ctx.moveTo(m.x - half, m.y); ctx.lineTo(m.x + half, m.y);
        ctx.moveTo(m.x, m.y - half); ctx.lineTo(m.x, m.y + half);
      }
      ctx.stroke();

      if (m.label && info.scale < 2.2) {
        ctx.fillStyle = isLight ? 'rgba(17, 18, 21, 0.22)' : 'rgba(243, 242, 238, 0.22)';
        ctx.font = '500 10px "JetBrains Mono", monospace';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(m.label, m.x + 8 / info.scale, m.y);
      }
    }
    ctx.restore();
  }

  const CFDirector = {
    version: '5.5',
    Z_PLANES,
    clamp,
    lerp,
    invLerp,
    smooth,
    easeOutExpo,
    easeOutQuint,
    easeInCubic,
    easeInOutCubic,
    springOut,
    lerpZoom,
    cubicBezier2D,
    followToPullBack,
    impactShake,
    makeCameraState,
    Math3D: {
      rotate3D,
      project3D,
      latLonTo3D,
      sampleGreatCircle3D
    },
    Globe3D: {
      createGlobeModel,
      drawGlobe3D
    },
    Effects: {
      drawShield3D,
      drawBarrierTear,
      drawTunnelFrames,
      drawOpticalCorridor,
      drawPlaneFlip,
      drawOcclusionWipe
    },
    Text: {
      drawBeamWipeText,
      drawApertureText,
      drawNodeCallout,
      drawPartingHeadline,
      drawEditorialBlock,
      createRackFocusSprite,
      drawRackFocusSprite
    },
    Atmosphere: {
      drawFarGrid,
      drawNearParallaxTicks
    }
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = CFDirector;
  } else {
    root.CFDirector = CFDirector;
  }
})(typeof window !== 'undefined' ? window : globalThis);
