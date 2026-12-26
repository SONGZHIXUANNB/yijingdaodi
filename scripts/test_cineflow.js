#!/usr/bin/env node
/**
 * Unit verification for CineFlow Engine v2.0 (engine/cineflow.js).
 */
const assert = require('assert');
const CF = require('../engine/cineflow.js');

function check(name, cond, detail = '') {
  if (!cond) {
    console.error(`  FAIL  ${name} ${detail}`);
    process.exitCode = 1;
  } else {
    console.log(`  PASS  ${name}${detail ? ' · ' + detail : ''}`);
  }
}

// 1. Curve endpoints & low-t80 snap check
for (const [k, fn] of Object.entries(CF.curve)) {
  check(`curve.${k} endpoints`, Math.abs(fn(0)) < 1e-6 && Math.abs(fn(1) - 1) < 1e-6);
}
const t80Snap = CF.measureT80(CF.curve.snap);
const t80Smooth = CF.measureT80(CF.curve.smooth);
check('snap t80 is sharp (< 0.25)', t80Snap < 0.25, `t80=${t80Snap.toFixed(3)}`);
check('smooth t80 is soft (> 0.65)', t80Smooth > 0.65, `t80=${t80Smooth.toFixed(3)}`);

// 2. Analytical spring convergence & velocity derivative
for (const zeta of [0.4, 0.62, 1.0, 1.3]) {
  check(`spring settles (zeta=${zeta})`, Math.abs(CF.spring(4.0, zeta, 20) - 1) < 1e-4);
  const tau = 0.14, h = 1e-6;
  const numVel = (CF.spring(tau + h, zeta, 20) - CF.spring(tau - h, zeta, 20)) / (2 * h);
  const anaVel = CF.springVel(tau, zeta, 20);
  check(`springVel derivative (zeta=${zeta})`, Math.abs(numVel - anaVel) < 1e-4, `err=${Math.abs(numVel - anaVel).toExponential(1)}`);
}

// 3. Closed-form chase & staggerCorners
const cVal = CF.chase(5.0, [[0, 100], [1, 400], [2, 250]], { zeta: 0.6, omega: 24 });
check('chase lands on final target', Math.abs(cVal - 250) < 0.1, `val=${cVal.toFixed(3)}`);
const corners = CF.staggerCorners(5.0, [[0, { x: 100, y: 100, w: 200, h: 100 }], [1, { x: 400, y: 200, w: 600, h: 400 }]], { pad: 16 });
check('staggerCorners reaches final padded box', Math.abs(corners[0][0] - 384) < 0.5 && Math.abs(corners[3][0] - 1016) < 0.5);

// 4. Operated camera & log-space zoom & rest quantization
const keys = [{ t: 0, x: 960, y: 540, zoom: 1 }, { t: 2, x: 960, y: 540, zoom: 16, curve: CF.curve.linear }];
check('log-space zoom midpoint is geom mean (4x)', Math.abs(CF.camera(1, keys).zoom - 4) < 1e-4);
const cRest1 = CF.cameraAt(0.2, keys, { hits: [{ t: 0.1, amp: 20 }], restWindows: [[0, 0.5]] });
const cRest2 = CF.cameraAt(0.2, keys, { hits: [{ t: 0.1, amp: 20 }], restWindows: [[0, 0.5]] });
check('cameraAt suppresses shake inside rest window', cRest1.rot === 0 && cRest1.x === cRest2.x);

// 5. Projection roundtrip & counter exact end
const M = CF.depthMatrix({ x: 800, y: 500, zoom: 2.5, rot: 0.12 });
const [sx, sy] = CF.projectPoint(M, 1234, 678);
const [wx, wy] = CF.unprojectPoint(M, sx, sy);
check('projectPoint/unprojectPoint inverse', Math.hypot(wx - 1234, wy - 678) < 1e-6);
check('counterTick reaches exact target', CF.counterTick(2.0, 0.0, 2.0, 0, 200000) === 200000);

// 6. Optical DOF focus blur
check('opticalFocusBlur is 0 inside sharpBand', CF.opticalFocusBlur(960, 900, { sharpBand: 120 }) === 0);
check('opticalFocusBlur increases smoothly off-axis', CF.opticalFocusBlur(1500, 900, { sharpBand: 120, maxPx: 4.5 }) > 2.5);

if (!process.exitCode) console.log('\nALL CINEFLOW ENGINE TESTS PASSED');
