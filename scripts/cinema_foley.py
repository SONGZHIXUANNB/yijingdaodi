#!/usr/bin/env python3
"""
cinema_foley.py — CineFlow v2.0 Event-Driven Cinema Foley & Precision Pulse / Real BGM Mixer.

Extracts window.__cineEvents() + 120 Hz camera zoom/velocity directly from comp.html via Playwright,
synthesizes physically modeled optical/titanium/ceramic acoustics in ONE shared stereo convolution room.
Supports optional --bgm <audio.mp3|wav> (e.g., Google Flow Music track): aligns BGM onto the primary drop,
applies sidechain ducking under crisp 220 Hz high-passed foley, and gates real silences on read rests.

Usage:
  python cinema_foley.py comp.html --out mix.wav
  python cinema_foley.py comp.html --bgm flowmusic.mp3 --bgm-start 3.90 --out mix.wav
"""
import argparse, asyncio, json, math, os, pathlib, subprocess, sys, tempfile, wave
import numpy as np
from scipy import signal
from playwright.async_api import async_playwright

SR = 48000


def _hp(x, fc, order=2):
    b, a = signal.butter(order, float(np.clip(fc, 20, SR / 2 - 100)) / (SR / 2), "high")
    return signal.lfilter(b, a, x)


def _lp(x, fc, order=2):
    b, a = signal.butter(order, float(np.clip(fc, 30, SR / 2 - 100)) / (SR / 2), "low")
    return signal.lfilter(b, a, x)


def _bp(x, fc, q=1.2):
    b, a = signal.iirpeak(float(np.clip(fc, 30, SR / 2 - 100)) / (SR / 2), q)
    return signal.lfilter(b, a, x)


def _sweep_bp(x, f0, f1, q=1.3, chunks=24):
    n = len(x)
    out = np.zeros(n, dtype=float)
    step = n // chunks + 1
    for i in range(chunks):
        a = i * step
        b = min(n, a + step)
        if a >= b:
            break
        f = f0 * (f1 / f0) ** (i / max(1, chunks - 1))
        seg = _bp(x[max(0, a - 400):b], f, q)
        out[a:b] = seg[-(b - a):]
    return out


def _soft_clip(x, drive=1.25):
    return np.tanh(x * drive) / np.tanh(drive)


def _shelf_air(x, fc=3500.0, db=3.5):
    return x + _hp(x, fc, order=2) * (10.0 ** (db / 20.0) - 1.0)


def _gate(x, t0, t1, fade=0.04, floor=0.0):
    y = np.array(x, dtype=float)
    n = len(y)
    g = np.ones(n, dtype=float)
    i0, i1 = max(0, int(t0 * SR)), min(n, int(t1 * SR))
    f = max(1, int(fade * SR))
    g[i0:i1] = floor
    if i0 > 0:
        a = max(0, i0 - f)
        g[a:i0] = np.linspace(1.0, floor, i0 - a)
    if i1 < n:
        b = min(n, i1 + f)
        g[i1:b] = np.linspace(floor, 1.0, b - i1)
    return y * (g[:, None] if y.ndim == 2 else g)


# ── Physically Modeled Acoustic Materials ────────────────────────────────────────────────────
def mat_ceramic_click(rng, pitch=1.0):
    """Short dry ceramic/titanium mechanical actuation click (keys, shutter, caliper)."""
    n = int(SR * 0.045)
    t = np.arange(n) / SR
    body = np.sin(2 * np.pi * (210 * pitch) * t * (1 + 0.35 * np.exp(-t * 110))) * np.exp(-t * 78)
    snap = _bp(rng.standard_normal(n), 3600 * pitch, 2.4) * np.exp(-t * 360)
    return (body * 0.8 + snap * 0.65)


def mat_modal_tick(rng, bright=1.0, body=0.25):
    """Inharmonic modal metal/glass contact (randomized modes per strike prevent buzz/croak)."""
    n = int(SR * 0.032)
    t = np.arange(n) / SR
    f0 = rng.uniform(2400, 3800) * bright
    y = np.zeros(n, dtype=float)
    for ratio, tau, amp in ((1.0, 0.0085, 1.0), (1.62, 0.0055, 0.78), (2.21, 0.0042, 0.62), (2.87, 0.0030, 0.48), (4.05, 0.0022, 0.35)):
        f = f0 * ratio * rng.uniform(0.95, 1.05)
        if f < SR / 2 - 800:
            y += amp * rng.uniform(0.6, 1.15) * np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) * np.exp(-t / tau)
    y += body * np.sin(2 * np.pi * rng.uniform(980, 1280) * t) * np.exp(-t / 0.004)
    nz = _hp(rng.standard_normal(int(0.0014 * SR)), 4200)
    y[:len(nz)] += 0.45 * nz / (np.abs(nz).max() + 1e-9)
    y = _hp(y, 720)
    return y / (np.abs(y).max() + 1e-9)


def mat_chime(freq, dur=0.75, bright=0.65, rng=None):
    """Crisp crystalline harmonic chime with controlled decay (no muddy tail)."""
    r = rng or np.random.default_rng(1)
    n = int(SR * dur)
    t = np.arange(n) / SR
    s = (
        np.sin(2 * np.pi * freq * t) * np.exp(-t * 6.5)
        + 0.32 * bright * np.sin(2 * np.pi * freq * 2.756 * t) * np.exp(-t * 15.0)
        + 0.14 * bright * np.sin(2 * np.pi * freq * 5.404 * t) * np.exp(-t * 26.0)
    )
    attack = _lp(_hp(r.standard_normal(n), 2200), 9200) * np.exp(-t * 240) * 0.42
    return (s * 0.72 + attack) / 1.15


def mat_lens_whoosh(dur, f0, f1, peak_pos=0.42, q=1.35, rng=None):
    r = rng or np.random.default_rng(2)
    n = int(SR * dur)
    t = np.arange(n) / (SR * dur)
    x = _lp(_sweep_bp(r.standard_normal(n), f0, f1, q), 6200)
    env = (np.sin(np.pi * np.clip(t, 0, 1)) ** 1.35) * np.where(t < peak_pos, t / max(peak_pos, 1e-3), 1.0)
    y = x * env
    return y / (np.abs(y).max() + 1e-9)


def mat_thermal_hiss(dur, f0=2200, f1=7600, seed=77):
    r = np.random.default_rng(seed)
    n = int(SR * dur)
    t = np.arange(n) / (SR * dur)
    y = _hp(_lp(r.standard_normal(n), f1), f0) * (np.sin(np.pi * np.clip(t, 0, 1)) ** 1.1)
    return y / (np.abs(y).max() + 1e-9)


def mat_sub_ignition(f=56.0, dur=0.90, rng=None):
    """Single calibrated cinema sub drop with subtle second harmonic for laptop/phone audibility."""
    r = rng or np.random.default_rng(5)
    n = int(SR * dur)
    t = np.arange(n) / SR
    inst_f = f * (1.0 + 2.1 * np.exp(-t * 26.0))
    ph = np.cumsum(2 * np.pi * inst_f / SR)
    s = (np.sin(ph) + 0.22 * np.sin(2 * ph)) * np.exp(-t * 5.2)
    thump = _lp(r.standard_normal(n), 420) * np.exp(-t * 85.0) * 0.65
    return _soft_clip(s * 1.05 + thump * 0.45, 1.65)


def make_room_ir(T60=1.05, seed=99):
    r = np.random.default_rng(seed)
    n = int(SR * T60 * 1.25)
    t = np.arange(n) / SR
    ir = r.standard_normal((n, 2)) * np.exp(-6.9 * t / T60)[:, None]
    ir = np.stack([_lp(ir[:, 0], 4000), _lp(ir[:, 1], 3600)], axis=1)
    ir[:int(SR * 0.011)] = 0.0
    for d, g in ((0.016, 0.48), (0.027, 0.34), (0.041, 0.22)):
        idx = int(d * SR)
        ir[idx:idx + 2] += g * r.uniform(0.5, 1.0, (2, 2))
    return ir / (np.abs(ir).sum(axis=0).max() + 1e-9) * 3.8


def build_zoom_air(zoom_arr, hz, dur):
    n_out = int(SR * dur)
    lz = np.log(np.maximum(np.asarray(zoom_arr, float), 0.1))
    vel = np.abs(np.diff(lz, prepend=lz[0])) * hz
    win = max(3, int(hz * 0.08))
    vel = np.convolve(vel, np.ones(win) / win, mode="same")
    t_z = np.arange(len(vel)) / hz
    t_a = np.arange(n_out) / SR
    v_a = np.interp(t_a, t_z, vel)
    z_a = np.interp(t_a, t_z, np.clip(lz / math.log(7.5), 0.0, 1.0))

    drive = np.clip((v_a - 0.16) / 2.2, 0.0, 1.0) ** 1.3
    r = np.random.default_rng(404)
    nl, nr = r.standard_normal(n_out), r.standard_normal(n_out)
    lo = np.stack([_hp(_lp(nl, 720), 220), _hp(_lp(nr, 720), 220)], axis=1)
    md = np.stack([_hp(_lp(nl, 2800), 680), _hp(_lp(nr, 2800), 680)], axis=1)
    hi = np.stack([_hp(_lp(nl, 9000), 2500), _hp(_lp(nr, 9000), 2500)], axis=1)
    w_lo = np.clip(1.0 - 1.5 * z_a, 0.0, 1.0)[:, None]
    w_hi = np.clip(1.5 * z_a - 0.25, 0.0, 1.0)[:, None]
    w_md = np.clip(1.0 - 0.5 * w_lo - 0.5 * w_hi, 0.25, 1.0)
    air_st = (lo * w_lo + md * w_md + hi * w_hi) * drive[:, None]
    mx = np.abs(air_st).max()
    return (air_st / mx * 0.25) if mx > 1e-6 else air_st


def build_pulse_bed(dur, bpm, active_windows, burst_window):
    n = int(SR * (dur + 1.0))
    bed = np.zeros((n, 2), float)
    beat = 60.0 / bpm
    r = np.random.default_rng(2026)

    def place(sig, t, gain, pan=0.0):
        i0 = int(t * SR)
        m = min(len(sig), n - i0)
        if m <= 0 or i0 < 0:
            return
        L, R = math.sqrt(0.5 * (1.0 - pan)), math.sqrt(0.5 * (1.0 + pan))
        bed[i0:i0 + m, 0] += sig[:m] * gain * L
        bed[i0:i0 + m, 1] += sig[:m] * gain * R

    # Airy F-minor / D-minor architectural pulse (E4/A4/B4/D5/E5)
    notes = [329.63, 440.00, 493.88, 587.33, 659.25, 493.88, 440.00, 587.33]
    steps = int(dur / (beat * 0.5))
    for k in range(steps):
        t = k * (beat * 0.5)
        if not any(a <= t <= b for a, b in active_windows):
            continue
        in_burst = burst_window is not None and (burst_window[0] <= t < burst_window[1])

        if k % 2 == 0:
            g = 0.22 if in_burst else 0.13
            w = mat_ceramic_click(r, pitch=0.82 if (k % 4 == 0) else 1.08)
            place(_hp(w, 125), t, g, pan=0.0)

        # Ultra-clean high air tick on eighths
        hn = int(SR * (0.028 if k % 2 == 1 else 0.018))
        hh = _hp(r.standard_normal(hn), 6600, order=2) * np.exp(-np.arange(hn) / (SR * 0.008))
        hh = hh / (np.abs(hh).max() + 1e-9)
        place(hh, t, (0.11 if in_burst else 0.062) * (1.0 if k % 2 == 1 else 0.55), pan=0.20 if k % 2 else -0.20)

        if k % 2 == 0 and not in_burst:
            f = notes[(k // 2) % len(notes)]
            ch = mat_chime(f, 0.30, bright=0.35, rng=r) * np.exp(-np.arange(int(SR * 0.30)) / (SR * 0.12))
            place(ch, t, 0.072, pan=0.24 * math.sin(k * 0.7))

    ir = make_room_ir(0.82, seed=55)
    wet = np.stack([signal.fftconvolve(bed[:, c], ir[:, c])[:n] for c in (0, 1)], axis=1)
    out = bed * 0.86 + wet * 0.24
    out = np.stack([_hp(out[:, c], 115, order=2) for c in (0, 1)], axis=1)
    return out[:int(SR * dur)]


def check_periodicity(x, lo=0.02, hi=0.08):
    m = x.mean(axis=1) if x.ndim == 2 else x
    env = np.abs(signal.hilbert(_hp(m, 1500)))
    env = signal.resample_poly(env, 1, 48)
    env = env - env.mean()
    ac = np.correlate(env, env, "full")[len(env) - 1:]
    ac = ac / (ac[0] + 1e-12)
    lag = np.arange(len(ac)) / (SR / 48)
    mask = (lag > lo) & (lag < hi)
    if not mask.any():
        return 0.0, 0.0
    k = int(np.argmax(ac[mask]))
    return float(ac[mask][k]), float(lag[mask][k])


async def extract_comp_audio_spec(comp_path):
    uri = pathlib.Path(comp_path).resolve().as_uri()
    async with async_playwright() as pw:
        br = await pw.chromium.launch()
        pg = await br.new_page(viewport={"width": 1920, "height": 1080})
        await pg.goto(uri)
        await pg.evaluate("window.__cineReady")
        spec = await pg.evaluate("window.__cineEvents()")
        meta = await pg.evaluate("window.__cineMeta || {}")
        dur = float(spec.get("T") or spec.get("dur") or meta.get("dur") or 20.0)
        spec["T"] = dur
        if not spec.get("silence_gates") and (spec.get("read") or meta.get("read")):
            spec["silence_gates"] = [[float(w[0]), float(w[1]), 0.08] for w in (spec.get("read") or meta.get("read"))]
        hz = 120
        n = int(round(dur * hz)) + 1
        zooms = await pg.evaluate(f"(() => {{ const z=[]; for (let i=0;i<{n};i++) z.push(window.__cineCam(i/{hz}).zoom); return z; }})()")
        await br.close()
    spec["zoom_hz"] = hz
    spec["zoom"] = zooms
    return spec


def build_ambient_pad(dur, mood="dark"):
    """Subtle filmic evolving harmonic drone for text-only conceptual films (auto-ducked & gated in rests)."""
    n_out = int(SR * dur)
    if not mood or mood == "none" or n_out <= 0:
        return np.zeros((max(1, n_out), 2), dtype=float)
    t = np.arange(n_out, dtype=float) / SR
    rng = np.random.default_rng(707)
    if mood == "ceramic":
        freqs = [(146.83, 0.35), (220.0, 0.28), (293.66, 0.22), (440.0, 0.12), (659.25, 0.06)]
        lpf_fc = 1400.0
    elif mood == "minimal":
        freqs = [(110.0, 0.40), (220.0, 0.26), (329.63, 0.16)]
        lpf_fc = 950.0
    else:  # dark / obsidian cinema
        freqs = [(73.42, 0.45), (110.0, 0.34), (146.83, 0.24), (220.0, 0.15), (329.63, 0.07)]
        lpf_fc = 1100.0

    L = np.zeros(n_out, dtype=float)
    R = np.zeros(n_out, dtype=float)
    for idx, (f, amp) in enumerate(freqs):
        detune = 0.0028 * (1 + idx * 0.35)
        lfo = 0.78 + 0.22 * np.sin(2 * np.pi * (0.11 + idx * 0.037) * t + idx * 1.1)
        L += amp * lfo * np.sin(2 * np.pi * f * (1.0 - detune) * t + idx * 0.7)
        R += amp * lfo * np.sin(2 * np.pi * f * (1.0 + detune) * t + idx * 1.9)

    # Gentle stereo air whisper
    air = _bp(rng.standard_normal(n_out), 420.0 if mood == "dark" else 680.0, 0.7) * 0.04
    L = _lp(L + air, lpf_fc, order=2)
    R = _lp(R - air * 0.7, lpf_fc, order=2)
    pad = np.stack([L, R], axis=1)
    # Smooth fade in/out
    fi = min(int(SR * 0.6), n_out // 4)
    fo = min(int(SR * 1.0), n_out // 3)
    if fi > 1:
        pad[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    if fo > 1:
        pad[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]
    rms = float(np.sqrt((pad ** 2).mean()) + 1e-9)
    return pad * (0.068 / rms)


def load_voiceover_track(vo_path, dur):
    """Decode optional voiceover audio to 48kHz stereo centered float, normalized cleanly."""
    tmp = tempfile.mkdtemp()
    wav_tmp = os.path.join(tmp, "vo48.wav")
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-i", str(vo_path),
        "-vn", "-ac", "1", "-ar", str(SR), "-sample_fmt", "s16", wav_tmp,
    ], check=True)
    with wave.open(wav_tmp, "rb") as w:
        mono = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64) / 32767.0
    n_out = int(SR * dur)
    out = np.zeros(n_out, dtype=float)
    m = min(len(mono), n_out)
    if m > 0:
        seg = _hp(mono[:m], 75.0, order=2)
        rms = float(np.sqrt((seg ** 2).mean()) + 1e-9)
        seg = _soft_clip(seg * (0.19 / rms), 1.15)
        out[:m] = seg
    return np.stack([out, out], axis=1)


def load_bgm_track(bgm_path, dur, enter_sec=3.90, src_offset=0.0):
    """Decode any MP3/WAV/M4A via ffmpeg to 48kHz stereo float, trim/fade cleanly into the film timeline."""
    tmp = tempfile.mkdtemp()
    wav_tmp = os.path.join(tmp, "bgm48.wav")
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-ss", f"{src_offset:.3f}", "-i", str(bgm_path),
        "-vn", "-ac", "2", "-ar", str(SR), "-sample_fmt", "s16", wav_tmp,
    ], check=True)
    with wave.open(wav_tmp, "rb") as w:
        raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, 2).astype(np.float64) / 32767.0
    n_out = int(SR * dur)
    bed = np.zeros((n_out, 2), dtype=float)
    i0 = max(0, int(enter_sec * SR))
    need = n_out - i0
    if len(raw) == 0 or need <= 0:
        return bed
    # Tile gently only if source track is shorter than remaining film
    if len(raw) < need:
        reps = (need // len(raw)) + 1
        raw = np.tile(raw, (reps, 1))
    seg = raw[:need].copy()
    # Clean 60ms fade-in on entry + 1.4s smooth musical fade-out before final dead-still rest
    fi = min(int(SR * 0.06), len(seg))
    seg[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    # Normalize BGM RMS cleanly so it blends harmoniously with foley
    rms = float(np.sqrt((seg ** 2).mean()) + 1e-9)
    seg = seg * (0.14 / rms)
    bed[i0:i0 + len(seg)] = seg
    return bed


def synthesize_mix(spec, out_wav, bgm_path=None, bgm_start=3.90, bgm_offset=0.0, mood="none", voiceover_path=None):
    dur = float(spec.get("T") or spec.get("dur") or 20.0)
    bpm = float(spec.get("bpm", 120.0))
    events = spec["events"]
    rng = np.random.default_rng(2026)

    n_buf = int(SR * (dur + 2.0))
    n_out = int(SR * dur)
    dry = np.zeros((n_buf, 2), float)
    wet = np.zeros((n_buf, 2), float)
    sub_bus = np.zeros((n_buf, 2), float)

    def place(sig, t, gain=1.0, pan=0.0, send=0.25, pan_to=None):
        sig = np.asarray(sig, float)
        i0 = int(t * SR)
        m = min(len(sig), n_buf - i0)
        if m <= 0 or i0 < 0:
            return
        p = np.linspace(pan, pan if pan_to is None else pan_to, m)
        L = np.sqrt(0.5 * (1.0 - p))
        R = np.sqrt(0.5 * (1.0 + p))
        dry[i0:i0 + m, 0] += sig[:m] * gain * L
        dry[i0:i0 + m, 1] += sig[:m] * gain * R
        wet[i0:i0 + m, 0] += sig[:m] * gain * send * L
        wet[i0:i0 + m, 1] += sig[:m] * gain * send * R

    caliper_notes = [440.0, 523.25, 587.33, 880.0]
    tick_notes = [523.25, 587.33, 659.25, 783.99, 880.0]
    wave_notes = [440.0, 523.25, 587.33, 659.25, 783.99, 880.0, 1046.5]

    for ev in events:
        t = float(ev["t"])
        k = ev["kind"]
        pan = float(ev.get("pan", 0.0))
        v = float(ev.get("v", 1.0))

        if k == "vapor":
            place(mat_thermal_hiss(0.72, 2400, 7800, seed=19), t, 0.20, 0.35, 0.45, pan_to=-0.35)
        elif k == "key":
            place(mat_ceramic_click(rng, pitch=0.95 + rng.uniform(-0.1, 0.12)), t, 0.22 * v, pan, 0.14)
        elif k == "key_soft":
            place(mat_ceramic_click(rng, pitch=1.12 + rng.uniform(-0.08, 0.08)), t, 0.14 * v, pan, 0.18)
        elif k == "trigger":
            place(mat_ceramic_click(rng, pitch=1.25), t, 0.36, pan, 0.20)
            place(mat_chime(1174.66, 0.48, 0.65, rng), t + 0.015, 0.16, pan, 0.42)
        elif k == "aperture_sub":
            sh = mat_sub_ignition(56.0, 0.90, rng)
            i0 = int(t * SR)
            m = min(len(sh), n_buf - i0)
            sub_bus[i0:i0 + m, 0] += sh[:m] * 0.44
            sub_bus[i0:i0 + m, 1] += sh[:m] * 0.44
            place(mat_lens_whoosh(0.58, 300, 4400, 0.36, 1.3, rng), t - 0.02, 0.48, 0.22, 0.55, pan_to=0.0)
            place(mat_chime(880.0, 1.05, 0.72, rng), t + 0.02, 0.24, 0.0, 0.58)
        elif k.startswith("caliper_"):
            idx = int(k.split("_")[1])
            place(mat_chime(caliper_notes[idx % len(caliper_notes)], 0.55, 0.65, rng), t, 0.21 if idx < 3 else 0.30, pan, 0.40)
            place(mat_modal_tick(rng, bright=1.05 + idx * 0.08, body=0.22), t, 0.22, pan, 0.12)
        elif k.startswith("mosaic_"):
            if k == "mosaic_lock":
                place(mat_chime(1046.5, 0.90, 0.75, rng), t, 0.28, 0.0, 0.48)
                place(mat_chime(1567.98, 0.90, 0.60, rng), t + 0.014, 0.19, 0.08, 0.52)
                place(mat_ceramic_click(rng, pitch=0.75), t, 0.32, 0.0, 0.20)
            else:
                idx = int(k.split("_")[1])
                place(mat_modal_tick(rng, bright=0.92 + idx * 0.14, body=0.30), t, 0.26 + idx * 0.04, pan, 0.15)
                place(mat_chime(587.33 * (1.12 ** idx), 0.36, 0.55, rng), t, 0.14, pan, 0.28)
        elif k == "whoosh_left":
            place(mat_lens_whoosh(0.42, 460, 2800, 0.40, 1.4, rng), t, 0.32, 0.15, 0.45, pan_to=-0.35)
        elif k == "cool_hiss":
            place(mat_thermal_hiss(2.5, 2500, 7800, seed=41), t, 0.11, -0.25, 0.36, pan_to=-0.12)
        elif k.startswith("tick_"):
            if k == "tick_pass":
                place(mat_chime(1046.5, 1.0, 0.65, rng), t, 0.27, 0.25, 0.52)
                place(mat_chime(1318.5, 1.1, 0.55, rng), t + 0.025, 0.21, 0.32, 0.55)
            else:
                idx = int(k.split("_")[1])
                place(mat_chime(tick_notes[idx % len(tick_notes)], 0.44, 0.65, rng), t, 0.18, pan, 0.32)
                place(mat_modal_tick(rng, bright=1.18, body=0.20), t, 0.16, pan, 0.10)
        elif k == "whoosh_slot":
            place(mat_lens_whoosh(0.45, 360, 3100, 0.42, 1.4, rng), t, 0.34, -0.28, 0.45, pan_to=0.0)
        elif k == "slot_land":
            place(mat_ceramic_click(rng, pitch=0.72), t, 0.36, 0.0, 0.22)
            place(mat_chime(523.25, 0.68, 0.52, rng), t, 0.19, 0.0, 0.44)
        elif k == "glitch":
            place(mat_modal_tick(rng, bright=1.38, body=0.16), t, 0.31, rng.uniform(-0.18, 0.18), 0.12)
        elif k == "flash":
            place(mat_modal_tick(rng, bright=1.05 + rng.uniform(-0.15, 0.25), body=0.28), t, 0.35 * v, pan, 0.14)
        elif k == "fan_open":
            place(mat_lens_whoosh(0.55, 2400, 380, 0.35, 1.3, rng), t, 0.38, 0.0, 0.50)
        elif k.startswith("wave_"):
            idx = int(k.split("_")[1])
            place(mat_chime(wave_notes[idx % len(wave_notes)], 0.58, 0.58, rng), t, 0.18, pan, 0.44)
        elif k == "dive_air":
            place(mat_lens_whoosh(1.75, 320, 5200, 0.68, 1.25, rng), t, 0.40, 0.0, 0.55)
        elif k == "end_resolve" or k == "end_chord":
            place(mat_lens_whoosh(0.48, 1700, 400, 0.35, 1.2, rng), t - 0.04, 0.22 * v, 0.0, 0.45)
            place(mat_chime(523.25, 1.55, 0.48, rng), t + 0.04, 0.25 * v, -0.06, 0.60)
            place(mat_chime(783.99, 1.65, 0.42, rng), t + 0.07, 0.19 * v, 0.06, 0.62)
        # ── Generic CineFlow v2.1 Concept-Film Sound Vocabulary ──
        elif k == "whoosh":
            place(mat_lens_whoosh(0.46, 380, 3200, 0.42, 1.35, rng), t, 0.36 * v, pan - 0.18, 0.48, pan_to=pan + 0.18)
        elif k == "whip":
            place(mat_lens_whoosh(0.26, 260, 4800, 0.30, 1.55, rng), t, 0.44 * v, pan - 0.28, 0.44, pan_to=pan + 0.28)
        elif k in ("sub_drop", "impact"):
            sh = mat_sub_ignition(54.0, 0.85, rng)
            i0 = int(t * SR)
            m = min(len(sh), n_buf - i0)
            if i0 >= 0 and m > 0:
                sub_bus[i0:i0 + m, 0] += sh[:m] * 0.42 * v
                sub_bus[i0:i0 + m, 1] += sh[:m] * 0.42 * v
            place(mat_ceramic_click(rng, pitch=0.72), t, 0.36 * v, pan, 0.25)
            place(mat_lens_whoosh(0.40, 320, 3600, 0.32, 1.3, rng), t - 0.02, 0.34 * v, pan, 0.50)
        elif k in ("crystal", "prism_chime"):
            place(mat_chime(880.0 * rng.uniform(0.95, 1.18), 0.95, 0.72, rng), t, 0.24 * v, pan, 0.56)
            place(mat_modal_tick(rng, bright=1.22, body=0.18), t, 0.18 * v, pan, 0.22)
        elif k in ("tick", "text_snap"):
            place(mat_ceramic_click(rng, pitch=1.08 + rng.uniform(-0.08, 0.1)), t, 0.24 * v, pan, 0.16)
            place(mat_modal_tick(rng, bright=1.12, body=0.20), t, 0.16 * v, pan, 0.12)
        elif k in ("mechanical_lock", "lock"):
            place(mat_ceramic_click(rng, pitch=0.78), t, 0.36 * v, pan, 0.22)
            place(mat_chime(659.25, 0.62, 0.58, rng), t + 0.01, 0.20 * v, pan, 0.42)
        elif k in ("portal_dive", "portal_pass"):
            place(mat_lens_whoosh(0.85 if k == "portal_dive" else 0.36, 280, 4600, 0.52, 1.3, rng), t, 0.40 * v, pan - 0.12, 0.55, pan_to=pan + 0.12)
            place(mat_chime(587.33, 0.75, 0.50, rng), t + 0.04, 0.16 * v, pan, 0.50)
        elif k == "ambient_swell":
            place(mat_lens_whoosh(1.25, 240, 1800, 0.65, 1.1, rng), t, 0.26 * v, 0.0, 0.62)

    ir = make_room_ir(1.05, seed=99)
    rev = np.stack([signal.fftconvolve(wet[:, c], ir[:, c])[:n_buf] for c in (0, 1)], axis=1)
    foley = (dry + rev * 0.84)[:n_out]
    # Strict low-end clarity: 4th-order 220 Hz HPF + 3.5 kHz presence lift on foley bus
    foley = np.stack([_shelf_air(_hp(foley[:, c], 220.0, order=4), 3500.0, 3.5) for c in (0, 1)], axis=1)
    foley += build_zoom_air(spec["zoom"], spec["zoom_hz"], dur)

    active_windows = spec.get("pulse_windows") or [(min(1.5, dur * 0.15), max(dur * 0.25, dur - 1.5))]
    burst_window = spec.get("burst_window")
    pad_bed = build_ambient_pad(dur, mood=mood)
    if bgm_path:
        print(f"Mixing real BGM track: {bgm_path} (enter={bgm_start:.2f}s, src_offset={bgm_offset:.2f}s)")
        bed = load_bgm_track(bgm_path, dur, enter_sec=bgm_start, src_offset=bgm_offset)
        # Keep BGM cleanly separated in sub/mid while foley cuts through 1-6 kHz
        env = np.convolve(np.abs(foley).mean(axis=1), np.ones(int(SR * 0.055)) / int(SR * 0.055), mode="same")
        duck = 1.0 / (1.0 + 2.8 * np.clip(env / (np.percentile(env, 98) + 1e-6), 0.0, 1.4))
        mix = foley * 0.96 + (bed * duck[:, None]) * 0.92 + pad_bed * 0.35 + sub_bus[:n_out] * 0.82
    else:
        bed = build_pulse_bed(dur, bpm, active_windows, burst_window)
        # Dynamic sidechain ducking of pulse bed under prominent foley transients
        env = np.convolve(np.abs(foley).mean(axis=1), np.ones(int(SR * 0.06)) / int(SR * 0.06), mode="same")
        duck = 1.0 / (1.0 + 3.4 * np.clip(env / (np.percentile(env, 98) + 1e-6), 0.0, 1.5))
        mix = foley * 0.92 + (bed * duck[:, None]) * 0.72 + (pad_bed * duck[:, None]) * 0.85 + sub_bus[:n_out] * 0.96

    # Deliberate silence gates (earned rests & dramatic drop-outs)
    for g in spec.get("silence_gates") or []:
        # With real BGM, fade smoothly out/in on long breaths and hard-cut the dramatic pre-tagline stop
        fade_s = g[2] if len(g) > 2 else 0.05
        if (bgm_path or mood != "none") and (g[1] - g[0]) > 0.6 and g[0] > 1.0 and g[1] < dur - 0.5:
            fade_s = max(fade_s, 0.14)
        mix = _gate(mix, g[0], g[1], fade=fade_s, floor=0.0)

    # Optional voiceover track with smooth auto-ducking of music/foley underneath
    if voiceover_path:
        print(f"Mixing voiceover track with auto-ducking: {voiceover_path}")
        vo = load_voiceover_track(voiceover_path, dur)
        vo_env = np.convolve(np.abs(vo).mean(axis=1), np.ones(int(SR * 0.14)) / int(SR * 0.14), mode="same")
        vo_duck = 1.0 / (1.0 + 5.5 * np.clip(vo_env / (np.percentile(vo_env, 96) + 1e-6), 0.0, 1.5))
        mix = mix * vo_duck[:, None] + vo * 1.05

    mix = np.stack([_hp(mix[:, c], 36.0, order=2) for c in (0, 1)], axis=1)
    mx = np.abs(mix).max() + 1e-9
    mix = _soft_clip(mix / mx * 0.90, 1.25)
    mix = mix / (np.abs(mix).max() + 1e-9) * (10.0 ** (-4.2 / 20.0))

    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.clip(np.rint(mix * 32767.0), -32768, 32767).astype(np.int16).tobytes())

    n_win = 4000
    rms = np.array([np.sqrt((mix[i:i + n_win] ** 2).mean()) for i in range(0, len(mix) - n_win, n_win)])
    quiet_ratio = float((20.0 * np.log10(rms + 1e-9) < -40.0).mean())
    peak_db = float(20.0 * np.log10(np.abs(mix).max() + 1e-9))

    mono = mix.mean(axis=1)
    X = np.abs(np.fft.rfft(mono)) ** 2
    freqs = np.fft.rfftfreq(len(mono), 1.0 / SR)
    tot = X.sum() + 1e-12
    print(f"wrote {out_wav} ({len(events)} events, dur={dur:.1f}s)")
    print(f"  peak={peak_db:.2f} dBFS | quiet={quiet_ratio:.3f} (need >=0.15) | clipped={(np.abs(mix) >= 0.999).sum()}")
    print(
        f"  bands: <100Hz {X[freqs<100].sum()/tot*100:.1f}% | "
        f"100-300Hz {X[(freqs>=100)&(freqs<300)].sum()/tot*100:.1f}% | "
        f"300-2k {X[(freqs>=300)&(freqs<2000)].sum()/tot*100:.1f}% | "
        f"2-8k {X[(freqs>=2000)&(freqs<8000)].sum()/tot*100:.1f}% | "
        f">8k {X[freqs>=8000].sum()/tot*100:.1f}%"
    )
    if burst_window:
        ac, lag = check_periodicity(mix[int(burst_window[0] * SR):int(burst_window[1] * SR)])
        print(f"  burst periodicity: ac={ac:.2f}, lag={lag*1000:.1f}ms")


def main():
    ap = argparse.ArgumentParser(description="CineFlow v2.1 Event-Driven Cinema Foley, Ambient Pad, BGM & Voiceover Mixer")
    ap.add_argument("comp", help="Path to comp.html")
    ap.add_argument("--out", default="mix.wav")
    ap.add_argument("--bgm", default=None, help="Optional real BGM track (MP3/WAV/M4A)")
    ap.add_argument("--bgm-start", type=float, default=3.90, help="Film timestamp (s) where BGM enters")
    ap.add_argument("--bgm-offset", type=float, default=0.0, help="Start offset (s) inside source BGM file")
    ap.add_argument("--mood", default="dark", choices=["dark", "ceramic", "minimal", "none"], help="Built-in cinema ambient pad mood")
    ap.add_argument("--voiceover", default=None, help="Optional voiceover WAV/MP3 track (auto-ducks music & foley)")
    ap.add_argument("--save-events", default=None, help="Optional path to save events.json")
    args = ap.parse_args()
    spec = asyncio.run(extract_comp_audio_spec(args.comp))
    if args.save_events:
        pathlib.Path(args.save_events).write_text(json.dumps(spec, indent=1, ensure_ascii=False), encoding="utf-8")
    synthesize_mix(spec, args.out, bgm_path=args.bgm, bgm_start=args.bgm_start, bgm_offset=args.bgm_offset, mood=args.mood, voiceover_path=args.voiceover)


if __name__ == "__main__":
    main()
