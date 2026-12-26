# CineFlow v2.0 Optical Architecture & Craft Notes

## 1. Trapezoidal Rotary Shutter Integration (`cineflow_render.py`)
A standard 30 fps frame capture freezes an infinitesimal instant (`0°` shutter), turning any movement above `80 px/frame` into strobing discrete ghost steps.
CineFlow v2.0 integrates `S ∈ [4, 48]` sub-frames centered around frame time `t` across `±(shutter / 720) / fps`:
1. Each sub-frame is converted from sRGB to floating-point **Linear RGB** (`IEC 61966-2-1`) so bright highlights (e.g., incandescent blackbody gold `#fff9e2` or laser hotspots) streak with realistic photographic energy rather than dark gamma-collapsed trails.
2. Sub-frames are weighted by a **trapezoidal rotary shutter kernel** (`[0.55, 0.85, 1.0, ..., 1.0, 0.85, 0.55]`), eliminating hard leading/trailing boxcar steps on fast streaks.
3. **Cut preservation**: if any adjacent pair inside the shutter window has `>= 3.2×` larger downsampled luma delta than every other pair, integration drops the far side of the edit so hard cuts never bleed into 1-frame dissolves.
4. **Still-frame short-circuit**: endpoints `(t0, t1)` are captured first; byte-identical endpoints skip interior captures completely.

## 2. Second-Order Physics & Low-`t80` Asymmetric Motion (`engine/cineflow.js`)
- Symmetric S-curves (`smoothstep`, `cubicInOut`) spend ~70% of duration reaching 80% distance (`t80 ≈ 0.67–0.71`), making UI transitions feel sluggish and web-like.
- Reserve `CF.curve.cinemaInOut` for whole-camera departures/arrivals; drive foreground snaps, container morphs, and caliper locks with `CF.curve.snap` (`t80 = 0.23`), `CF.curve.whip`, or `CF.spring(tau, zeta, omega)`.
- Break rigid brick movement with `CF.staggerCorners` (`ω = [14.0, 18.5, 12.5, 20.5]`, `delays = [0, 32, 58, 18] ms`): the four corners accelerate, overshoot, and lock asynchronously like live optical hardware.

## 3. Native SVG Optical Material Pipeline (Zero Fake Canvas 3D)
- **Blackbody Thermal Mapping**: luminance `feColorMatrix` → 48-step `feComponentTransfer` (`CF.buildSvgThermalTable(CF.spectrum.blackbody)`).
- **Pixel-Accurate Luminance Cooling**: `feColorMatrix type="luminanceToAlpha"` → `feComponentTransfer` linear `feFuncA` (`slope = -9, intercept = 9 * thr`) → `feGaussianBlur stdDeviation="3.5" edgeMode="duplicate"` → `feComposite operator="in"`. Shadows cool into razor-sharp true photography first; bright glowing structures cool last. Switch directly to `filter: none` once `thr >= 1.12` so settled photography renders at native sharpness.
- **Traveling Optical Focus Rack (`CF.opticalFocusBlur`)**: during lateral gallery sweeps, apply subtle distance-based optical defocus (`0..4.2 px`) to peripheral cards while keeping the camera-targeted card at exact `0.0 px` razor focus.
- **No 3D Transforms on DOM Text/Photos**: keep all world motion in crisp 2D affine matrices (`CF.depthMatrix`) and omit `will-change` on scaled text/photos to prevent Chromium raster softness.

## 4. Clean Acoustic Separation (`cinema_foley.py`)
- Reserve sub-100 Hz weight for **at most ONE primary sub-ignition impact**.
- High-pass the foley bus at `220 Hz` (4th-order Butterworth) with a `+3.5 dB` presence air shelf above `3.5 kHz`.
- Pair every declared `read` window with a genuine silence gate (`quiet_ratio >= 0.25`) so peak transients feel dramatically louder without pushing master peak above `-4.2 dBFS`.
