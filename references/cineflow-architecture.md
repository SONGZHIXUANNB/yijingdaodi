# CineFlow v3.5 Optical Architecture & Craft Notes

## 1. Trapezoidal Rotary Shutter Integration (`scripts/cineflow_render.py`)
A standard 30 fps frame capture freezes an infinitesimal instant (`0°` shutter), turning any movement above `80 px/frame` into strobing discrete ghost steps.
CineFlow integrates `S ∈ [4, 48]` sub-frames centered around frame time `t` across `±(shutter / 720) / fps`:
1. Each sub-frame is converted from sRGB to floating-point **Linear RGB** (`IEC 61966-2-1`) so bright highlights streak with realistic photographic energy rather than dark gamma-collapsed trails.
2. Sub-frames are weighted by a **trapezoidal rotary shutter kernel** (`[0.55, 0.85, 1.0, ..., 1.0, 0.85, 0.55]`), eliminating hard leading/trailing boxcar steps on fast streaks.
3. **Cut preservation**: if any adjacent pair inside the shutter window has `>= 3.2×` larger downsampled luma delta than every other pair, integration drops the far side of the edit so intentional hard cuts never bleed into 1-frame dissolves.
4. **Still-frame short-circuit & Living Read Windows**: identical endpoints skip interior captures automatically. By default, CineFlow v3.5 allows gentle living background/camera drift (`LIVING`) during reading windows while foreground typography stays steady (pass `--strict-read-freeze` only when 100% pixel-frozen holds are explicitly desired).

## 2. Continuous-Momentum Spline Camera & Editorial Layout Kit (`engine/cineflow.js` + `engine/cineflow-layouts.js`)
- **C¹ Velocity Continuity (`CF.cameraSplineAt`)**: Fritsch-Carlson monotonic cubic Hermite tangents in log-zoom space preserve momentum across chapters without inter-beat stutter.
- **Low-`t80` Asymmetric Motion**: reserve `CF.curve.cinemaInOut` for camera departures/arrivals; drive foreground snaps, container morphs, and number ascensions with `CF.curve.snap` (`t80 = 0.23`), `CF.curve.whip`, or `CF.spring(tau, zeta, omega)`.
- **BGM-Driven Reactivity**: consume `window.CF_MUSIC` directly via `CF.musicEnergyAt(t, CF_MUSIC)`, `CF.musicPulseAt(t, CF_MUSIC)`, `CF.musicSectionAt(t, CF_MUSIC)`, and `CF.snapToHit(t, CF_MUSIC)`.
- **Spatial Carry & Living Atmosphere**: compose chapters inside ONE unified world using `CFLayouts` (`monumentalType`, `swissAsymmetric`, `continuousTimeline`, `metricKineticTicker`, `typographicPortal`, `editorialMatrix`, `mediaStage`) plus `CF.livingDrift`, `CF.typographicPortal`, `CF.wipeMask`, `CF.clipSpeedRamp`, and `CF.whipBridge`.

## 3. Native SVG Optical Material Pipeline & Crisp Typography
- **Blackbody Thermal Mapping & Luminance Cooling**: `CF.buildSvgThermalTable(CF.spectrum.blackbody)` + SVG `luminanceToAlpha` filters for crisp photographic cooling reveals.
- **Traveling Optical Focus Rack (`CF.opticalFocusBlur` & `CF.timelineTrack`)**: apply distance-based optical defocus (`0..4.2 px`) to peripheral cards/timeline nodes while keeping the camera-targeted element at exact `0.0 px` razor focus.
- **No 3D Transforms on Crisp Reading Text/UI**: keep world motion in crisp 2D affine matrices (`CF.depthMatrix`) and avoid `will-change` on scaled text to prevent Chromium raster softness.

## 4. Live-Action Stitching & Clean Audio (`scripts/footage_stitch.py` + `scripts/cinema_foley.py`)
- **Route C/D Live-Action Continuity**: `footage_stitch.py` executes deterministic monotonic speed ramps plus `whip_pan` (1D directional blur), `zoom_dive` (radial streak blur), `luma_wipe`, and `occlude_wipe` seams snapped to `music-grid.json`.
- **BGM-First Clean Audio (`cinema_foley.py`)**: default `--bgm-mode pure` preserves full musical continuity and dynamics without punching artificial silence holes or adding synthetic tonal beeps. Optional `--bgm-mode accent` layers restrained 220 Hz high-passed non-tonal transitions; `--voiceover` applies smooth auto-ducking. Master output is safety-limited below `-1.0 dBFS` with zero clipped samples.
