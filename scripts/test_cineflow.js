#!/usr/bin/env node
/**
 * Unit verification for CineFlow Engine v5.6 (cineflow.js + cineflow-layouts.js + cineflow-vectors.js + cineflow-director.js).
 */
const CF = require('../engine/cineflow.js');
const CFLayouts = require('../engine/cineflow-layouts.js');
const CFVectors = require('../engine/cineflow-vectors.js');
const CFDirector = require('../engine/cineflow-director.js');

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

// 7. C1 Continuous-Momentum Spline Camera (zero stutter at non-stop waypoints)
const sKeys = [
  { t: 0, x: 0, y: 540, zoom: 1 },
  { t: 1, x: 500, y: 540, zoom: 2 },
  { t: 2, x: 1000, y: 540, zoom: 4, stop: true },
];
const eps = 1e-4;
const vLeft = (CF.cameraSpline(1.0, sKeys).x - CF.cameraSpline(1.0 - eps, sKeys).x) / eps;
const vRight = (CF.cameraSpline(1.0 + eps, sKeys).x - CF.cameraSpline(1.0, sKeys).x) / eps;
check('cameraSpline maintains continuous non-zero velocity through waypoint', vLeft > 300 && Math.abs(vLeft - vRight) < 1.0, `vL=${vLeft.toFixed(1)} vR=${vRight.toFixed(1)}`);
const sRest = CF.cameraSplineAt(1.9, sKeys, { hits: [{ t: 1.85, amp: 25 }], restWindows: [[1.8, 2.0]] });
check('cameraSplineAt locks dead-still in restWindows', sRest.rot === 0);

// 8. Velocity-coupled defocus
const blurFast = CF.velocityDefocus(1.0, t => CF.cameraSpline(t, sKeys), { thresholdPx: 200 });
const blurRest = CF.velocityDefocus(1.9, t => CF.cameraSpline(t, sKeys), { thresholdPx: 200, restWindows: [[1.8, 2.0]] });
check('velocityDefocus blurs fast camera moves and zeros in rest', blurFast > 0 && blurRest === 0, `fast=${blurFast.toFixed(2)}px`);

// 9. Blender 3D sequence bridge & variable-tempo rhythmGrid
const mockManifest = {
  id: 'prism',
  basePath: 'blender/prism/frames',
  fps: 30,
  frames: 60,
  frameFiles: Array.from({ length: 60 }, (_, i) => String(i + 1).padStart(4, '0') + '.png'),
};
const bMid = CF.blenderSeq(2.0, mockManifest, { startT: 1.0, endT: 3.0 });
check('blenderSeq maps midpoint accurately', bMid.active && bMid.idx >= 29 && bMid.idx <= 30 && bMid.src.endsWith('.png'), `idx=${bMid.idx} src=${bMid.src}`);
const rg = CF.rhythmGrid([
  { id: 'hook', dur: 1.8, read: true },
  { id: 'surge', dur: 0.45 },
  { id: 'dive', dur: 3.2, read: true },
  { id: 'snap', dur: 0.35 },
  { id: 'seal', dur: 2.6, read: true },
]);
check('rhythmGrid produces non-metronomic cadence (CV >= 0.25, ratio >= 4)', rg.stats.cv >= 0.25 && rg.stats.ratio >= 4.0 && rg.read.length === 3, `CV=${rg.stats.cv} ratio=${rg.stats.ratio}`);

// 10. v3.5 BGM drivers (musicEnergyAt / musicPulseAt / musicSectionAt / snapToHit)
const mockMusic = {
  energy_curve: [{ sec: 0, db: -24 }, { sec: 5, db: -10 }, { sec: 10, db: -6 }],
  heavy_hits_sec: [1.0, 2.5, 4.0, 6.2],
  sections: [
    { index: 1, start_sec: 0, end_sec: 4, role: 'intro', energy: 0.2 },
    { index: 2, start_sec: 4, end_sec: 10, role: 'climax', energy: 0.9 },
  ],
};
const eMid = CF.musicEnergyAt(2.5, mockMusic);
check('musicEnergyAt interpolates normalized energy', eMid > 0.3 && eMid < 0.7, `e=${eMid.toFixed(3)}`);
check('musicPulseAt peaks on hit and decays smoothly', CF.musicPulseAt(2.5, mockMusic) > 0.99 && CF.musicPulseAt(2.78, mockMusic) < 0.5 && CF.musicPulseAt(0.2, mockMusic) === 0);
check('musicSectionAt resolves section role & u', CF.musicSectionAt(7.0, mockMusic).role === 'climax' && Math.abs(CF.musicSectionAt(7.0, mockMusic).u - 0.5) < 1e-4);
check('snapToHit snaps within tolerance and leaves distant timestamps', CF.snapToHit(2.42, mockMusic, 0.15) === 2.5 && CF.snapToHit(3.3, mockMusic, 0.15) === 3.3);

// 11. v3.5 Spatial carry primitives (livingDrift / typographicPortal / wipeMask / timelineTrack / kineticCounter)
const ld0 = CF.livingDrift(1.2, { weight: 0 });
const ld1 = CF.livingDrift(1.2, { weight: 1 });
check('livingDrift zeros at weight=0 and breathes at weight=1', ld0.dx === 0 && ld0.zoomMul === 1 && (Math.abs(ld1.dx) > 0 || Math.abs(ld1.dy) > 0));

const ptStart = CF.typographicPortal(0.0, 0.0, 1.0, { scaleFrom: 1, scaleTo: 20 });
const ptMid = CF.typographicPortal(0.56, 0.0, 1.0, { scaleFrom: 1, scaleTo: 20, invertAt: 0.56 });
const ptEnd = CF.typographicPortal(1.0, 0.0, 1.0, { scaleFrom: 1, scaleTo: 20 });
check('typographicPortal scales & flips polarity cleanly', ptStart.scale === 1 && ptMid.invertMix > 0.4 && ptMid.invertMix < 0.6 && ptEnd.invertMix === 1 && ptEnd.portalOp === 0);

const wm0 = CF.wipeMask(0.0, 0.0, 1.0, { dir: 'left' });
const wmM = CF.wipeMask(0.5, 0.0, 1.0, { dir: 'left' });
const wm1 = CF.wipeMask(1.0, 0.0, 1.0, { dir: 'left' });
check('wipeMask generates valid clip-path & barOp', wm0.barOp === 0 && wmM.barOp > 0.9 && wm1.clipPath === 'inset(0% 0% 0% 0%)' && wm1.done);

const tlNodes = [{ x: 0, year: '2008' }, { x: 800, year: '2016' }, { x: 1600, year: '2024' }];
const tlState = CF.timelineTrack(tlNodes, 810, { focusRadius: 500 });
check('timelineTrack focuses closest node and blurs peripheral nodes', tlState[1].active && tlState[1].blurPx < 0.1 && tlState[0].blurPx > 2.5 && tlState[0].passed);

const kcSteps = [
  { t: 0.0, value: 30000, title: '30kW' },
  { t: 1.0, value: 60000, title: '60kW' },
  { t: 2.0, value: 200000, title: '200kW' },
];
const kc1 = CF.kineticCounter(1.5, kcSteps);
const kc2 = CF.kineticCounter(2.5, kcSteps);
check('kineticCounter snaps to target steps & scales ratio', kc1.rounded === 60000 && kc2.rounded === 200000 && Math.abs(kc2.ratio - 1) < 1e-4);

// 12. v3.5 Live-action speed ramp & whip bridge
const ramp = CF.clipSpeedRamp(1.5, mockManifest, {
  startT: 1.0, endT: 3.0,
  keyframes: [[0, 0], [0.25, 0.48], [0.75, 0.52], [1, 1]],
});
const rampMid = CF.clipSpeedRamp(2.0, mockManifest, {
  startT: 1.0, endT: 3.0,
  keyframes: [[0, 0], [0.25, 0.48], [0.75, 0.52], [1, 1]],
});
check('clipSpeedRamp slows middle and speeds ends monotonically', ramp.u < rampMid.u && rampMid.speed < 0.25, `midSpeed=${rampMid.speed.toFixed(2)}`);

const wbBefore = CF.whipBridge(1.0, 2.0, { dur: 0.4 });
const wbOut = CF.whipBridge(1.98, 2.0, { dur: 0.4, dir: 'left' });
const wbIn = CF.whipBridge(2.02, 2.0, { dur: 0.4, dir: 'left' });
const wbAfter = CF.whipBridge(3.0, 2.0, { dur: 0.4 });
check('whipBridge switches phase cleanly across tCut with peak blur', !wbBefore.active && wbOut.phase === 'out' && wbOut.blurPx > 12 && wbIn.phase === 'in' && wbIn.blurPx > 12 && !wbAfter.active && wbAfter.inX === 0);

// 13. v4.0 Curved 2D Arc Camera, Motion Banking, Infinite Canvas Planner, Viewport Culling & 2D Anchor Tracking
const arcKeys = [
  { t: 0, x: 0, y: 0, zoom: 1 },
  { t: 1, x: 1600, y: 0, zoom: 1 },
  { t: 2, x: 1600, y: 1200, zoom: 0.5 },
  { t: 3, x: 3200, y: 1200, zoom: 1, stop: true },
];
const aCornerL = CF.cameraArc(0.999, arcKeys);
const aCornerM = CF.cameraArc(1.0, arcKeys);
const aCornerR = CF.cameraArc(1.001, arcKeys);
const arcSpd = Math.hypot(aCornerR.x - aCornerL.x, aCornerR.y - aCornerL.y) / 0.002;
check('cameraArc preserves non-zero curved momentum around 90-deg 2D corner', arcSpd > 900, `cornerSpeed=${arcSpd.toFixed(0)}px/s`);
const aBank = CF.cameraArcAt(1.0, arcKeys, { bankStrength: 0.00003, maxBankRad: 0.05 });
const aBankRest = CF.cameraArcAt(1.0, arcKeys, { bankStrength: 0.00003, restWindows: [[0.8, 1.2]] });
check('cameraArcAt banks into curves and zeroes rot inside restWindows', Math.abs(aBank.rot) > 0.003 && aBankRest.rot === 0, `bank=${aBank.rot.toFixed(4)}rad`);

const panelsMock = [
  { bounds: { x: 0, y: 0, w: 1920, h: 1080 } },
  { bounds: { x: 2400, y: 1400, w: 1920, h: 1080 } },
];
const overview = CF.fitBounds(panelsMock, { W: 1920, H: 1080, pad: 0.06 });
check('fitBounds computes overview center & zoom covering all panels', Math.abs(overview.x - 2160) < 1 && overview.zoom > 0.35 && overview.zoom < 0.45, `zoom=${overview.zoom.toFixed(3)}`);

const tour = CF.worldTour([
  { t: 0, bounds: panelsMock[0].bounds, hold: 1.0 },
  { t: 2.5, bounds: panelsMock, stop: true },
]);
check('worldTour expands hold stops and overview targets cleanly', tour.length === 3 && tour[1].t === 1.0 && tour[2].zoom < 0.5);

const viewRect = CF.viewportBounds({ x: 960, y: 540, zoom: 1, rot: 0 }, { W: 1920, H: 1080, margin: 0.1 });
check('viewportBounds & isVisible cull far offscreen panels accurately', CF.isVisible(panelsMock[0], viewRect) && !CF.isVisible(panelsMock[1], viewRect));

const mockTrack = { fps: 30, points: [[100, 200, 1.0, 1.0], [130, 210, 1.05, 0.95], [160, 220, 1.1, 0.9]] };
const trMid = CF.trackAnchorAt(0.5 / 30, mockTrack);
check('trackAnchorAt interpolates x/y/scale/dx cleanly', trMid.active && Math.abs(trMid.x - 115) < 0.1 && Math.abs(trMid.dx - 15) < 0.1 && Math.abs(trMid.scale - 1.025) < 1e-3);

// 14. v4.0 CFLayouts export & catalog integrity
check('CFLayouts v4.0 exposes all 6 layouts + mediaStage + canvasSpine + cullPanels',
  CFLayouts && CFLayouts.version === '4.0.0' &&
  ['monumentalType', 'swissAsymmetric', 'continuousTimeline', 'metricKineticTicker', 'typographicPortal', 'editorialMatrix', 'mediaStage', 'canvasSpine', 'cullPanels']
    .every(fn => typeof CFLayouts[fn] === 'function')
);

// 15. v4.5 CFVectors Swiss-Industrial Vector Morphing & Climax Engine
const vRing = CFVectors.makeConstellationStage(120, { cx: 1240, cy: 530, spokes: 18 });
const vLat = CFVectors.makeDiamondLatticeStage(120, { cx: 700, cy: 560 });
const vDome = CFVectors.makeHorizonDomeStage(120, { cx: 960, cy: 1235 });
const morpher = CFVectors.createParticleMorpher(120, { ring: vRing, lat: vLat, dome: vDome }, [
  { t: 4.2, stage: 'ring' },
  { t: 9.6, dur: 0.9, stage: 'lat' },
  { t: 12.4, dur: 0.9, stage: 'dome' },
]);
const p0 = morpher.posAt(10, 5.0);
const p1 = morpher.posAt(10, 11.0);
const p2 = morpher.posAt(10, 14.0);
check('CFVectors createParticleMorpher smoothly transitions ring -> diamondLattice -> horizonDome',
  Math.hypot(p1.x - vLat[10].x, p1.y - vLat[10].y) < 1e-4 &&
  Math.hypot(p0.x - p1.x, p0.y - p1.y) > 50 &&
  Math.hypot(p1.x - p2.x, p1.y - p2.y) > 50
);

const worldPts = CFVectors.makeWorldMapPoints({ ox: 1070, oy: 635, w: 1340, h: 620 });
const hexCells = CFVectors.makeHexShieldCells({ hexR: 36 });
check('CFVectors generates non-empty dotted world map & architectural hex shield',
  worldPts.length > 400 && hexCells.length > 60, `mapPts=${worldPts.length} hex=${hexCells.length}`
);

const srtCues = CFVectors.parseSRT("1\n00:00:00,000 --> 00:00:04,250\n邦德激光正式创立于2008年。\n\n2\n00:00:04,250 --> 00:00:09,600\n汇聚全球18国员工。\n");
const subMid = CFVectors.subtitleAt(srtCues, 2.0);
const subEnd = CFVectors.subtitleAt(srtCues, 12.0);
check('CFVectors parseSRT & subtitleAt resolve exact cues & fades',
  srtCues.length === 2 && subMid.text === '邦德激光正式创立于2008年。' && subMid.opacity === 1 && subEnd.opacity === 0
);

const pk = CFVectors.extractPeakClimax({
  energy_curve: [
    { sec: 5, db: -14 }, { sec: 18.5, db: -6.8 }, { sec: 35.5, db: -6.7 }, { sec: 44.5, db: -6.5 }
  ],
  sections: [{ index: 3, start_sec: 40, end_sec: 50, role: 'climax' }],
}, 66);
check('CFVectors extractPeakClimax pinpoints loudest climax peak & 3 separated peaks',
  pk.peakSec === 44.5 && pk.topPeaks.length === 3 && pk.climaxSections.length === 1, `peak=${pk.peakSec}s`
);

// 16. v5.0 CFDirector Unified Pinhole Camera, 2.5D Multi-Plane Parallax & 3D Bridge
const lzMid = CFDirector.lerpZoom(1.0, 4.0, 0.5);
check('CFDirector lerpZoom uses true logarithmic geometric mean', Math.abs(lzMid - 2.0) < 1e-6, `mid=${lzMid.toFixed(4)}`);

const cam = CFDirector.makeCameraState({ x: 800, y: 200, zoom: 1.0, roll: 0, focusZ: 0 });
const pFar = cam.planeInfo(CFDirector.Z_PLANES.FAR);
const pHero = cam.planeInfo(CFDirector.Z_PLANES.HERO);
const pNear = cam.planeInfo(CFDirector.Z_PLANES.NEAR);
check('CFDirector pinhole Z-planes project with true perspective parallax (far < hero < near)',
  pFar.visible && pHero.visible && pNear.visible &&
  pFar.scale < pHero.scale && pHero.scale < pNear.scale &&
  Math.abs(pHero.scale - 1.0) < 1e-6,
  `far=${pFar.scale.toFixed(3)} hero=${pHero.scale.toFixed(3)} near=${pNear.scale.toFixed(3)}`
);

const macroCam = CFDirector.makeCameraState({ x: 0, y: 0, zoom: 2.55 });
const nearMacro = macroCam.planeInfo(CFDirector.Z_PLANES.NEAR);
check('CFDirector near-plane proximityFade attenuates softly during macro close-up (zero chunky stubs)',
  nearMacro.proximityFade >= 0 && nearMacro.proximityFade < 0.08, `fade=${nearMacro.proximityFade.toFixed(4)}`
);

const cineObj = cam.toCineCam();
const cam3d = cam.to3D(1080);
check('CFDirector toCineCam exposes numeric .zoom (zero foley NaN) and to3D exports valid 3D rig',
  typeof cineObj.zoom === 'number' && !Number.isNaN(cineObj.zoom) &&
  cam3d.position.length === 3 && cam3d.fovY > 40 && cam3d.fovY < 75,
  `zoom=${cineObj.zoom} fovY=${cam3d.fovY.toFixed(1)}deg`
);

const fpTrack = CFDirector.followToPullBack(1.2, {
  tStart: 0, tPull: 2.5, tEnd: 4.0,
  actorAt: (tt) => ({ x: tt * 500, y: 0, vx: 500 }),
  macroZoom0: 2.4, macroZoom1: 2.1, wideZoom: 0.7, wideTarget: { x: 800, y: 0 }
});
const fpWide = CFDirector.followToPullBack(4.0, {
  tStart: 0, tPull: 2.5, tEnd: 4.0,
  actorAt: (tt) => ({ x: tt * 500, y: 0, vx: 500 }),
  macroZoom0: 2.4, macroZoom1: 2.1, wideZoom: 0.7, wideTarget: { x: 800, y: 0 }
});
check('CFDirector followToPullBack tracks actor with lead then pulls back to wideTarget',
  fpTrack.x > 600 && fpTrack.zoom > 2.0 && Math.abs(fpWide.x - 800) < 1e-4 && Math.abs(fpWide.zoom - 0.7) < 1e-4
);

check('CFDirector exposes all 6 interactive text primitives + 2.5D atmosphere helpers',
  ['drawBeamWipeText', 'drawApertureText', 'drawNodeCallout', 'drawPartingHeadline', 'drawEditorialBlock', 'createRackFocusSprite', 'drawRackFocusSprite']
    .every(fn => typeof CFDirector.Text[fn] === 'function') &&
  typeof CFDirector.Atmosphere.drawFarGrid === 'function' &&
  typeof CFDirector.Atmosphere.drawNearParallaxTicks === 'function'
);

// 17. v5.5 Pure-Math 3D Projection, 3D Globe Model & Spatial Effect Primitives
const p3Front = CFDirector.Math3D.project3D(100, 0, 200, { yaw: 0, pitch: 0, fov: 1000 });
const p3Back = CFDirector.Math3D.project3D(100, 0, -200, { yaw: 0, pitch: 0, fov: 1000 });
check('CFDirector Math3D perspective scales near points larger than far points',
  p3Front.front && !p3Back.front && p3Front.scale > p3Back.scale && p3Front.x > p3Back.x,
  `front=${p3Front.scale.toFixed(3)} back=${p3Back.scale.toFixed(3)}`
);

const arcMid = CFDirector.Math3D.sampleGreatCircle3D(36.6, 117, 50.1, 8.7, 0.5, { radius: 320, maxLift: 100 });
const arcMidR = Math.hypot(arcMid.x, arcMid.y, arcMid.z);
check('CFDirector sampleGreatCircle3D lifts above sphere radius cleanly',
  arcMidR > 350 && arcMidR <= 425, `midR=${arcMidR.toFixed(1)}`
);

const globe = CFDirector.Globe3D.createGlobeModel({ radius: 320 });
const globeLand = globe.pts.filter(p => p.land).length;
check('CFDirector Globe3D builds deterministic land-weighted 3D sphere + scatter cloud',
  globe.pts.length > 900 && globeLand > 650 && typeof globe.pts[0].scZ === 'number',
  `pts=${globe.pts.length} land=${globeLand}`
);

check('CFDirector v5.5 exposes Shield3D, BarrierTear, TunnelFrames, OpticalCorridor, PlaneFlip, OcclusionWipe',
  ['drawShield3D', 'drawBarrierTear', 'drawTunnelFrames', 'drawOpticalCorridor', 'drawPlaneFlip', 'drawOcclusionWipe']
    .every(fn => typeof CFDirector.Effects[fn] === 'function')
);

// 18. v5.5 Asymmetric From-Inside-Out BarrierTear Smoke & Asymmetry Regression Test
{
  const translations = [];
  const mockGrad = () => ({ addColorStop() {} });
  const mockCtx = {
    globalAlpha: 1, fillStyle: '', strokeStyle: '', lineWidth: 1, lineJoin: '',
    save() {}, restore() {}, beginPath() {}, closePath() {}, clip() {},
    moveTo() {}, lineTo() {}, quadraticCurveTo() {}, bezierCurveTo() {},
    arc() {}, rect() {}, fillRect() {}, fill() {}, stroke() {},
    rotate() {}, scale() {},
    translate(tx, ty) { translations.push([tx, ty]); },
    createLinearGradient: mockGrad,
    createRadialGradient: mockGrad,
  };
  CFDirector.Effects.drawBarrierTear(mockCtx, 960, 540, 31.35, { enterT: 30.82, tearT: 34.249 });
  CFDirector.Effects.drawBarrierTear(mockCtx, 960, 540, 32.80, { enterT: 30.82, tearT: 34.249 });
  CFDirector.Effects.drawBarrierTear(mockCtx, 960, 540, 34.35, { enterT: 30.82, tearT: 34.249, revealUnderneath: true });
  const distinctYs = new Set(translations.filter(([x, y]) => Math.abs(y - 540) > 10 && Math.abs(y - 540) < 80).map(([, y]) => Math.round(y)));
  check('CFDirector drawBarrierTear renders all 3 phases cleanly with asymmetric staggered hand grip anchors',
    distinctYs.size >= 2, `gripYs=[${Array.from(distinctYs).join(',')}]`
  );
}

// 19. v5.6 Visual-Anticipation Transient Snapper (CF.beatAnticipate)
{
  const mockTransGrid = {
    heavy_hits_sec: [12.99, 14.59],
    hits: [
      { sec: 12.40, strength: 0.62 },
      { sec: 14.59, strength: 0.95 },
      { sec: 20.80, strength: 0.45 },
      { sec: 31.67, strength: 0.20 }, // below minStrength 0.35
    ],
  };
  const ba1 = CF.beatAnticipate(12.34, mockTransGrid, { leadSec: 0.08, maxDelta: 0.20 });
  const ba2 = CF.beatAnticipate(14.50, mockTransGrid, { leadSec: 0.10, maxDelta: 0.20 });
  const baSkipWeak = CF.beatAnticipate(31.65, mockTransGrid, { leadSec: 0.08, maxDelta: 0.20, minStrength: 0.35 });
  check('CF.beatAnticipate snaps to real transient & offsets launch earlier by leadSec',
    ba1.matched && Math.abs(ba1.hitSec - 12.40) < 1e-3 && Math.abs(ba1.launchSec - 12.32) < 1e-3 &&
    ba2.matched && Math.abs(ba2.launchSec - 14.49) < 1e-3 && !baSkipWeak.matched,
    `launch1=${ba1.launchSec}s launch2=${ba2.launchSec}s`
  );
}

// 20. v5.6 Elegant Portals, Semantic Kinetic Text & Pure-Math 3D UI Stage (CFDirector v5.6)
{
  let textDrawCount = 0;
  let strokeCount = 0;
  let fillCount = 0;
  const mockGrad = () => ({ addColorStop() {} });
  const mockCtx = {
    globalAlpha: 1, fillStyle: '', strokeStyle: '', lineWidth: 1, lineJoin: '',
    font: '', textAlign: 'left', textBaseline: 'middle', lineDashOffset: 0,
    save() {}, restore() {}, beginPath() {}, closePath() {}, clip() {},
    moveTo() {}, lineTo() {}, quadraticCurveTo() {}, bezierCurveTo() {},
    arc() {}, rect() {}, fillRect() {},
    fill() { fillCount++; },
    stroke() { strokeCount++; },
    fillText() { textDrawCount++; },
    measureText(s) { return { width: String(s || '').length * 24 }; },
    setLineDash() {},
    rotate() {}, scale() {}, translate() {}, transform() {},
    createLinearGradient: mockGrad,
    createRadialGradient: mockGrad,
  };

  check('CFDirector v5.6 exports all new portal, semantic text & Stage3D APIs',
    CFDirector.version === '5.6' &&
    ['drawPageCurl', 'drawMotifPortal', 'drawTextToRing'].every(fn => typeof CFDirector.Effects[fn] === 'function') &&
    ['drawChromaticText', 'drawStreamReveal', 'drawKineticPhrase'].every(fn => typeof CFDirector.Text[fn] === 'function') &&
    ['drawAuroraBorder', 'obliqueUITour', 'phoneTabletopHandoff', 'drawUIFrame3D', 'drawCylinderTextWall', 'drawOrbitalIcons']
      .every(fn => typeof CFDirector.Stage3D[fn] === 'function')
  );

  // PageCurl progression & completion
  const pc0 = CFDirector.Effects.drawPageCurl(mockCtx, 1920, 1080, 0.10);
  const pcM = CFDirector.Effects.drawPageCurl(mockCtx, 1920, 1080, 0.55);
  const pc1 = CFDirector.Effects.drawPageCurl(mockCtx, 1920, 1080, 0.99);
  check('drawPageCurl sweeps foldX right-to-left and marks peeled at end',
    pc0.foldX > pcM.foldX && pcM.foldX > pc1.foldX && !pc0.peeled && pc1.peeled,
    `foldX=[${Math.round(pc0.foldX)}, ${Math.round(pcM.foldX)}, ${Math.round(pc1.foldX)}]`
  );

  // MotifPortal dive & outline_shrink
  const mpStart = CFDirector.Effects.drawMotifPortal(mockCtx, 960, 540, 0.10, { shape: 'star4', mode: 'dive' });
  const mpCover = CFDirector.Effects.drawMotifPortal(mockCtx, 960, 540, 0.95, { shape: 'star4', mode: 'dive' });
  const mpShrink = CFDirector.Effects.drawMotifPortal(mockCtx, 960, 540, 0.50, { shape: 'star4', mode: 'outline_shrink' });
  check('drawMotifPortal dive covers viewport exponentially & outline_shrink contracts smoothly',
    !mpStart.covered && mpCover.covered && mpShrink.radius > 20 && mpShrink.alpha > 0.5
  );

  // TextToRing 3-phase continuity
  const tr1 = CFDirector.Effects.drawTextToRing(mockCtx, 960, 540, 0.20, { inText: 'With access to', heroText: 'Ultra 1.0' });
  const tr2 = CFDirector.Effects.drawTextToRing(mockCtx, 960, 540, 0.55, { inText: 'With access to', heroText: 'Ultra 1.0' });
  const tr3 = CFDirector.Effects.drawTextToRing(mockCtx, 960, 540, 0.90, { inText: 'With access to', heroText: 'Ultra 1.0' });
  check('drawTextToRing transitions bend -> halo -> flythrough with expanding ring',
    tr1.phase === 'bend' && tr2.phase === 'halo' && tr2.heroAlpha > 0.9 && tr3.phase === 'flythrough' && tr3.ringScale > 1.5,
    `ringScale3=${tr3.ringScale.toFixed(2)}`
  );

  // Velocity-coupled chromatic echo text (0 echo at rest, strong echo at speed)
  const chStill = CFDirector.Text.drawChromaticText(mockCtx, 'Crisp', 960, 540, 0, 20);
  const chFast = CFDirector.Text.drawChromaticText(mockCtx, 'Fast', 960, 540, 1200, 0);
  check('drawChromaticText stays 0-echo when still and activates proportionally at speed',
    chStill.intensity === 0 && chFast.intensity > 0.5, `fastInt=${chFast.intensity.toFixed(2)}`
  );

  // StreamReveal & all 5 KineticPhrase modes
  const sr = CFDirector.Text.drawStreamReveal(mockCtx, ['Line one streaming', 'Line two follows'], 200, 300, 0.65);
  const kpWave = CFDirector.Text.drawKineticPhrase(mockCtx, { mode: 'wave', text: 'experimenting', u: 0.35 });
  const kpSel = CFDirector.Text.drawKineticPhrase(mockCtx, { mode: 'selectBox', prefix: 'Write ', highlight: 'emails', u: 0.68 });
  const kpPuzA = CFDirector.Text.drawKineticPhrase(mockCtx, { mode: 'puzzleSwap', fromText: 'Write emails', toText: 'Solve problems', u: 0.20 });
  const kpPuzB = CFDirector.Text.drawKineticPhrase(mockCtx, { mode: 'puzzleSwap', fromText: 'Write emails', toText: 'Solve problems', u: 0.72 });
  const kpElas = CFDirector.Text.drawKineticPhrase(mockCtx, { mode: 'elasticStretch', text: 'And more', stretchChar: 'o', maxCopies: 12, u: 0.70 });
  const kpCode = CFDirector.Text.drawKineticPhrase(mockCtx, { mode: 'codeCompile', text: 'coding', u: 0.75 });
  check('drawStreamReveal & all 5 drawKineticPhrase modes execute cleanly',
    sr.linesCount === 2 && kpWave.totalW > 0 && kpSel.selected &&
    !kpPuzA.swapped && kpPuzB.swapped && kpElas.copies >= 4 && kpElas.shiftX < 0 && kpCode.shown.startsWith('coding'),
    `copies=${kpElas.copies} shown="${kpCode.shown}"`
  );

  // Stage3D: obliqueUITour, phoneTabletopHandoff, drawUIFrame3D, drawCylinderTextWall, drawOrbitalIcons
  const tour0 = CFDirector.Stage3D.obliqueUITour(0.2, { tStart: 0, tEnd: 4.0 });
  const tourEnd = CFDirector.Stage3D.obliqueUITour(4.0, { tStart: 0, tEnd: 4.0 });
  const handoff = CFDirector.Stage3D.phoneTabletopHandoff(1.1, { tStart: 0, tEnd: 1.6 });
  const webBox = CFDirector.Stage3D.drawUIFrame3D(mockCtx, {
    kind: 'web', yaw: tour0.yaw, pitch: tour0.pitch, dark: true, t: 1.2,
    cards: ['Reasoning', 'Coding', 'Imaging', 'Storytelling'], focusCardIdx: 1
  });
  const phoneBox = CFDirector.Stage3D.drawUIFrame3D(mockCtx, {
    kind: 'phone', yaw: handoff.phoneYaw, pitch: handoff.phonePitch, dark: false, t: 1.2
  });
  CFDirector.Stage3D.drawCylinderTextWall(mockCtx, 960, 540, 1.5, { text: "It's everything" });
  const orb = CFDirector.Stage3D.drawOrbitalIcons(mockCtx, 960, 540, 1.2, [
    { label: 'M', color: '#ea4335' }, { label: 'D', color: '#34a853' }, { label: 'C', color: '#4285f4' }, { label: 'Y', color: '#ff0000' }
  ]);
  check('Stage3D obliqueUITour straightens to 0deg Hero, phoneTabletopHandoff lifts horizon text, UIFrame3D/CylinderWall/OrbitalIcons render cleanly',
    Math.abs(tour0.yaw) > 0.2 && Math.abs(tourEnd.yaw) < 1e-4 && Math.abs(tourEnd.pitch) < 1e-4 &&
    handoff.phonePitch > 1.0 && handoff.horizonTextAlpha > 0.8 &&
    webBox && phoneBox && orb.length === 4 && orb[0].pr.z <= orb[3].pr.z && textDrawCount > 30 && strokeCount > 10 && fillCount > 10,
    `orbZ=[${Math.round(orb[0].pr.z)}..${Math.round(orb[3].pr.z)}] draws=${textDrawCount}`
  );
}

if (!process.exitCode) console.log('\nALL CINEFLOW v5.6 3D-SPATIAL DIRECTOR, LAUNCH UI STAGE, VECTOR-MORPH & INFINITE-CANVAS TESTS PASSED');
