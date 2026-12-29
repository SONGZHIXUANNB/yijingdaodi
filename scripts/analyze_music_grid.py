#!/usr/bin/env python3
"""
analyze_music_grid.py — CineFlow v4.0 BGM 节拍、真实瞬态重击点与多维频谱乐句分段分析器。
同时支持稳定 BPM 曲目、强压缩商业母带配乐与自由节奏电影配乐：
- 输出真实鼓点/重击瞬态峰值 (hits: heavy/medium/light + 频段特征)
- 融合 8 频段频谱结构新颖度 + 相对能量对比 + 鼓点密度变化 + 小节对齐，精准切分乐句段落
  (sections: intro/build/verse/climax/break/groove/outro)，彻底解决响度平坦商业曲切不开段的问题
- 保留 BPM、小节网格 (bars/beats)、空拍窗口 (drop_outs_sec) 与最强 4 小节 (heaviest_4bar)
- 支持 --start / --dur 截取片段分析，支持 --js 导出 window.CF_MUSIC 供 comp.html 直接踩点

依赖：Python 标准库 + numpy + scipy + ffmpeg。

用法：
  python scripts/analyze_music_grid.py bgm.mp3 --out music-grid.json --js music_grid.js
  python scripts/analyze_music_grid.py bgm.mp3 --start 12.0 --dur 60.0 --out music-grid.json
"""
import argparse
import json
import math
import os
import subprocess
import tempfile
import wave

import numpy as np
from scipy import signal


def decode_mono_wav(audio_path: str, sr: int = 22050, start: float = 0.0, dur: float | None = None) -> np.ndarray:
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = os.path.join(tmp, "mono.wav")
        cmd = ["ffmpeg", "-v", "error", "-y"]
        if start > 0:
            cmd += ["-ss", f"{start:.3f}"]
        cmd += ["-i", audio_path]
        if dur is not None and dur > 0:
            cmd += ["-t", f"{dur:.3f}"]
        cmd += ["-vn", "-ac", "1", "-ar", str(sr), "-sample_fmt", "s16", wav_path]
        r = subprocess.run(cmd, capture_output=True)
        if r.returncode != 0 or not os.path.exists(wav_path):
            raise RuntimeError(f"ffmpeg 解码音频失败: {audio_path}")
        with wave.open(wav_path, "rb") as w:
            raw = w.readframes(w.getnframes())
        return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32767.0


def _detect_transient_hits(mag: np.ndarray, freqs: np.ndarray, env_fps: float, duration: float):
    """Detect real musical onset hits independent of constant-BPM assumptions."""
    log_mag = np.log1p(10.0 * mag)
    flux_full = np.maximum(0.0, np.diff(log_mag, axis=1, prepend=log_mag[:, :1])).mean(axis=0)

    sub_mask = freqs <= 180.0
    mid_mask = (freqs > 180.0) & (freqs <= 2500.0)
    hi_mask = freqs > 2500.0

    flux_sub = np.maximum(0.0, np.diff(log_mag[sub_mask, :], axis=1, prepend=log_mag[sub_mask, :1])).mean(axis=0) if np.any(sub_mask) else np.zeros_like(flux_full)
    flux_mid = np.maximum(0.0, np.diff(log_mag[mid_mask, :], axis=1, prepend=log_mag[mid_mask, :1])).mean(axis=0) if np.any(mid_mask) else np.zeros_like(flux_full)
    flux_hi = np.maximum(0.0, np.diff(log_mag[hi_mask, :], axis=1, prepend=log_mag[hi_mask, :1])).mean(axis=0) if np.any(hi_mask) else np.zeros_like(flux_full)

    # Weighted onset envelope emphasizing percussive & musical impacts
    onset = flux_full * 0.50 + flux_sub * 0.35 + flux_hi * 0.15
    # Local adaptive baseline (~1.2s window) so quiet intros & loud choruses both detect real hits
    win = max(9, int(round(env_fps * 1.2)) | 1)
    pad = win // 2
    padded = np.pad(onset, (pad, pad), mode="reflect")
    local_med = np.array([np.median(padded[i : i + win]) for i in range(len(onset))], dtype=np.float32)
    diff = np.maximum(0.0, onset - local_med)
    mad = float(np.median(np.abs(diff - np.median(diff)))) + 1e-6
    norm_strength = diff / (mad * 4.5 + 1e-6)

    min_dist = max(1, int(round(0.22 * env_fps)))
    peaks, props = signal.find_peaks(norm_strength, height=0.85, distance=min_dist, prominence=0.45)

    if len(peaks) == 0:
        return [], flux_full

    # Normalize relative strength to 0..1 across top hits
    p95 = float(np.percentile(norm_strength[peaks], 95)) + 1e-6
    hits = []
    for idx in peaks:
        t = round(float(idx / env_fps), 3)
        if t < 0.05 or t > duration - 0.05:
            continue
        s = float(np.clip(norm_strength[idx] / p95, 0.0, 1.5))
        s_sub = float(flux_sub[idx])
        s_mid = float(flux_mid[idx])
        s_hi = float(flux_hi[idx])
        tot = s_sub + s_mid + s_hi + 1e-9
        if s_sub / tot >= 0.40:
            band = "sub_hit"
        elif s_hi / tot >= 0.40:
            band = "bright_hit"
        else:
            band = "mid_hit"
        level = "heavy" if s >= 0.72 else ("medium" if s >= 0.42 else "light")
        hits.append({
            "sec": t,
            "strength": round(s, 3),
            "level": level,
            "band": band,
        })
    return hits, flux_full


def _segment_energy_sections(
    y: np.ndarray,
    sr: int,
    duration: float,
    hits: list[dict],
    mag: np.ndarray,
    freqs: np.ndarray,
    env_fps: float,
    bar_sec: float = 2.0,
):
    """Segment track into true musical phrases using 8-band spectral novelty + adaptive RMS + hit density."""
    step_sec = 0.5
    win_sec = 1.0
    n_steps = max(1, int(math.floor(duration / step_sec)))
    times = []
    dbs = []

    # 8 log-spaced perceptual frequency bands for spectral texture fingerprinting
    band_edges = [40.0, 110.0, 250.0, 550.0, 1200.0, 2600.0, 5200.0, 9500.0]
    band_masks = []
    for k in range(len(band_edges) - 1):
        m = (freqs >= band_edges[k]) & (freqs < band_edges[k + 1])
        band_masks.append(m)
    band_masks.append(freqs >= band_edges[-1])

    spec_vecs = np.zeros((n_steps, len(band_masks)), dtype=np.float32)
    hit_density = np.zeros(n_steps, dtype=np.float32)
    heavy_times = [h["sec"] for h in hits if h["level"] in ("heavy", "medium")]

    for i in range(n_steps):
        t0 = i * step_sec
        t1 = min(duration, t0 + win_sec)
        seg = y[int(t0 * sr) : int(t1 * sr)]
        rms = float(np.sqrt(np.mean(seg ** 2) + 1e-12)) if len(seg) else 1e-6
        times.append(round(t0, 2))
        dbs.append(round(20.0 * math.log10(rms + 1e-9), 2))

        f0 = max(0, int(round(t0 * env_fps)))
        f1 = min(mag.shape[1], max(f0 + 1, int(round(t1 * env_fps))))
        seg_m = mag[:, f0:f1]
        for b_idx, mask in enumerate(band_masks):
            if np.any(mask):
                spec_vecs[i, b_idx] = float(np.log1p(12.0 * np.mean(seg_m[mask, :])))
        norm = float(np.linalg.norm(spec_vecs[i])) + 1e-6
        spec_vecs[i] /= norm

        # Local hit count inside +/- 1.5s
        hit_density[i] = sum(1.0 for ht in heavy_times if abs(ht - (t0 + 0.5 * step_sec)) <= 1.5)

    dbs_arr = np.array(dbs, dtype=np.float32)
    k_sm = min(len(dbs_arr), 5)
    smooth = np.convolve(dbs_arr, np.ones(k_sm) / k_sm, mode="same") if k_sm > 1 else dbs_arr

    active_dbs = smooth[smooth > -50.0]
    p15 = float(np.percentile(active_dbs, 15)) if len(active_dbs) else -30.0
    p85 = float(np.percentile(active_dbs, 85)) if len(active_dbs) else -10.0
    dyn_span = max(2.0, p85 - p15)

    # Multi-cue structural novelty curve across a 3.5-4.0s half-window
    half = max(3, min(8, len(smooth) // 8))
    nov_rms = np.zeros(n_steps, dtype=np.float32)
    nov_spec = np.zeros(n_steps, dtype=np.float32)
    nov_hit = np.zeros(n_steps, dtype=np.float32)
    for i in range(half, n_steps - half):
        nov_rms[i] = abs(float(smooth[i : i + half].mean() - smooth[i - half : i].mean())) / dyn_span
        v_prev = spec_vecs[i - half : i].mean(axis=0)
        v_next = spec_vecs[i : i + half].mean(axis=0)
        cos_sim = float(np.dot(v_prev, v_next) / ((np.linalg.norm(v_prev) * np.linalg.norm(v_next)) + 1e-6))
        nov_spec[i] = max(0.0, 1.0 - cos_sim)
        nov_hit[i] = abs(float(hit_density[i : i + half].mean() - hit_density[i - half : i].mean()))

    def _norm01(arr):
        p95 = float(np.percentile(arr, 95)) + 1e-6
        return np.clip(arr / p95, 0.0, 2.0)

    novelty = _norm01(nov_spec) * 0.48 + _norm01(nov_rms) * 0.34 + _norm01(nov_hit) * 0.18

    # Adaptive phrase spacing: ~4 bars for long tracks, >= 4.5s for short tracks
    bar_phrase = max(5.5, min(14.0, bar_sec * 4.0)) if duration >= 40.0 else 4.5
    min_sec_gap = max(6, int(round(bar_phrase / step_sec)))
    b_peaks, _ = signal.find_peaks(novelty, height=0.42, distance=min_sec_gap, prominence=0.18)

    def _snap_boundary(raw_t):
        if heavy_times:
            nearest = min(heavy_times, key=lambda ht: abs(ht - raw_t))
            if abs(nearest - raw_t) <= 0.65:
                return round(nearest, 3)
        return round(raw_t, 3)

    bounds = [0.0]
    for p in b_peaks:
        raw_t = p * step_sec
        if raw_t < 3.0 or raw_t > duration - 3.0:
            continue
        snapped = _snap_boundary(raw_t)
        if snapped - bounds[-1] >= max(3.5, bar_phrase * 0.65):
            bounds.append(snapped)
    bounds.append(round(duration, 3))

    # Guard against giant monolithic sections on flat-mastered commercial tracks (> 22s or > 8 bars)
    max_phrase = max(16.0, min(24.0, bar_sec * 8.0))
    refined = [bounds[0]]
    for idx in range(len(bounds) - 1):
        a, b = bounds[idx], bounds[idx + 1]
        cur_a = a
        while b - cur_a > max_phrase * 1.15:
            target_lo = cur_a + max_phrase * 0.55
            target_hi = min(b - max_phrase * 0.40, cur_a + max_phrase)
            if target_hi <= target_lo + 1.0:
                break
            i_lo = max(0, int(round(target_lo / step_sec)))
            i_hi = min(n_steps - 1, int(round(target_hi / step_sec)))
            if i_hi <= i_lo:
                break
            best_i = i_lo + int(np.argmax(novelty[i_lo : i_hi + 1]))
            split_t = _snap_boundary(best_i * step_sec)
            if split_t - cur_a < 4.5 or b - split_t < 4.5:
                split_t = _snap_boundary((target_lo + target_hi) * 0.5)
            refined.append(split_t)
            cur_a = split_t
        refined.append(b)
    bounds = sorted(set(refined))

    # Build section descriptors with relative energy & musical role classification
    sec_means = []
    for idx in range(len(bounds) - 1):
        i0 = max(0, int(round(bounds[idx] / step_sec)))
        i1 = min(len(dbs_arr), max(i0 + 1, int(round(bounds[idx + 1] / step_sec))))
        sec_means.append(float(dbs_arr[i0:i1].mean()))
    active_means = [m for m in sec_means if m > -45.0]
    s_lo = float(np.percentile(active_means, 15)) if active_means else p15
    s_hi = float(np.percentile(active_means, 85)) if active_means else p85
    s_span = max(1.8, s_hi - s_lo)

    sections = []
    for idx in range(len(bounds) - 1):
        a, b = bounds[idx], bounds[idx + 1]
        i0 = max(0, int(round(a / step_sec)))
        i1 = min(len(dbs_arr), max(i0 + 1, int(round(b / step_sec))))
        mean_db = sec_means[idx]
        en = float(np.clip((mean_db - s_lo) / s_span, 0.0, 1.0))
        sec_hits = [h for h in hits if a <= h["sec"] < b and h["level"] == "heavy"]
        hit_rate = len(sec_hits) / max(1.0, b - a)
        slope = float(smooth[min(len(smooth) - 1, i1 - 1)] - smooth[min(len(smooth) - 1, i0)])

        if idx == 0 and en < 0.62:
            role, pace = "intro", "slow_drift"
        elif idx == len(bounds) - 2 and (en < 0.48 or slope < -2.5):
            role, pace = "outro", "slow_resolve"
        elif en >= 0.80 or (en >= 0.68 and hit_rate >= 0.55):
            role, pace = "climax", "fast_kinetic"
        elif slope >= 1.8:
            role, pace = "build", "accelerating"
        elif en <= 0.32:
            role, pace = "break", "breath_hold"
        else:
            role, pace = "groove", "steady_flow"

        sections.append({
            "index": idx + 1,
            "start_sec": round(a, 3),
            "end_sec": round(b, 3),
            "dur_sec": round(b - a, 3),
            "mean_db": round(mean_db, 2),
            "energy": round(en, 2),
            "heavy_hits": len(sec_hits),
            "role": role,
            "suggested_pace": pace,
        })

    energy_curve = [{"sec": t, "db": d} for t, d in zip(times, dbs)]
    return sections, energy_curve


def estimate_bpm_and_grid(y: np.ndarray, sr: int):
    duration = len(y) / float(sr)
    nperseg = 1024
    hop = 256
    freqs, _, Zxx = signal.stft(y, fs=sr, nperseg=nperseg, noverlap=nperseg - hop)
    mag = np.abs(Zxx)
    env_fps = sr / float(hop)

    hits, flux_full = _detect_transient_hits(mag, freqs, env_fps, duration)
    onset_env = flux_full - np.mean(flux_full)

    # Autocorrelation within 70..175 BPM
    ac = signal.correlate(onset_env, onset_env, mode="full")[len(onset_env) - 1 :]
    min_lag = max(1, int(round(env_fps * 60.0 / 175.0)))
    max_lag = min(len(ac) - 1, int(round(env_fps * 60.0 / 70.0)))
    if max_lag <= min_lag:
        bpm = 120.0
    else:
        best_lag = min_lag + int(np.argmax(ac[min_lag : max_lag + 1]))
        bpm = 60.0 * env_fps / float(best_lag)

    beat_sec = 60.0 / bpm
    grid_steps = 40
    best_score = -1e18
    best_offset = 0.0
    for k in range(grid_steps):
        off = (k / float(grid_steps)) * beat_sec
        bt_idx = np.round((np.arange(off, duration, beat_sec)) * env_fps).astype(int)
        bt_idx = bt_idx[(bt_idx >= 0) & (bt_idx < len(onset_env))]
        sc = float(np.mean(onset_env[bt_idx])) if len(bt_idx) else -1e9
        if sc > best_score:
            best_score = sc
            best_offset = off

    sub_mask = freqs <= 180.0
    high_mask = freqs >= 4000.0
    beats = []
    t = best_offset
    beat_idx = 0
    while t < duration - 0.05:
        t_end = min(duration, t + beat_sec)
        i0 = max(0, int(round(t * env_fps)))
        i1 = min(mag.shape[1], max(i0 + 1, int(round(t_end * env_fps))))
        seg_mag = mag[:, i0:i1]
        rms = float(np.sqrt(np.mean(y[int(t * sr) : int(t_end * sr)] ** 2) + 1e-12))
        db = round(20.0 * math.log10(rms + 1e-9), 2)
        sub_e = float(np.mean(seg_mag[sub_mask, :])) if np.any(sub_mask) else 0.0
        high_e = float(np.mean(seg_mag[high_mask, :])) if np.any(high_mask) else 0.0
        beats.append({
            "beat": beat_idx,
            "bar": beat_idx // 4,
            "beat_in_bar": (beat_idx % 4) + 1,
            "sec": round(t, 3),
            "db": db,
            "sub": round(sub_e, 4),
            "high": round(high_e, 4),
        })
        t += beat_sec
        beat_idx += 1

    dbs = np.array([b["db"] for b in beats], dtype=np.float32) if beats else np.array([-60.0])
    med_db = float(np.median(dbs))
    drop_outs = []
    in_drop = False
    d_start = 0.0
    for b in beats:
        is_quiet = b["db"] < med_db - 9.0
        if is_quiet and not in_drop:
            in_drop = True
            d_start = b["sec"]
        elif not is_quiet and in_drop:
            in_drop = False
            if b["sec"] - d_start >= beat_sec * 0.8:
                drop_outs.append([round(d_start, 2), round(b["sec"], 2)])
    if in_drop and duration - d_start >= beat_sec * 0.8:
        drop_outs.append([round(d_start, 2), round(duration, 2)])

    bars = []
    for k in range(0, len(beats), 4):
        grp = beats[k : k + 4]
        if not grp:
            continue
        bars.append({
            "bar": k // 4,
            "start_sec": grp[0]["sec"],
            "end_sec": round(min(duration, grp[-1]["sec"] + beat_sec), 3),
            "mean_db": round(float(np.mean([g["db"] for g in grp])), 2),
            "mean_sub": round(float(np.mean([g["sub"] for g in grp])), 4),
        })

    heaviest_4bar = None
    if len(bars) >= 4:
        best_i = max(range(len(bars) - 3), key=lambda i: sum(bars[i + j]["mean_db"] for j in range(4)))
        heaviest_4bar = {
            "start_bar": bars[best_i]["bar"],
            "start_sec": bars[best_i]["start_sec"],
            "end_sec": bars[best_i + 3]["end_sec"],
            "mean_db": round(float(np.mean([bars[best_i + j]["mean_db"] for j in range(4)])), 2),
        }

    bar_sec = beat_sec * 4.0
    sections, energy_curve = _segment_energy_sections(y, sr, duration, hits, mag, freqs, env_fps, bar_sec=bar_sec)
    heavy_hits = [h["sec"] for h in hits if h["level"] == "heavy"]

    return {
        "version": "4.0",
        "duration_s": round(duration, 3),
        "bpm": round(bpm, 2),
        "beat_sec": round(beat_sec, 4),
        "beat0_sec": round(best_offset, 3),
        "median_beat_db": round(med_db, 2),
        "drop_outs_sec": drop_outs,
        "heaviest_4bar": heaviest_4bar,
        "sections": sections,
        "heavy_hits_sec": heavy_hits,
        "hits": hits,
        "energy_curve": energy_curve,
        "bar_count": len(bars),
        "bars": bars,
        "beats": beats,
    }


def main():
    ap = argparse.ArgumentParser(description="CineFlow v4.0 BGM 节拍、瞬态重击点与多维频谱乐句分段分析")
    ap.add_argument("audio", help="输入音频/视频路径 (.mp3/.wav/.m4a/.mp4)")
    ap.add_argument("--out", default="music-grid.json", help="输出 JSON 路径")
    ap.add_argument("--js", default=None, help="可选：同时导出 window.CF_MUSIC JS 文件供 comp.html 直接读取")
    ap.add_argument("--start", type=float, default=0.0, help="从原音频第几秒开始截取分析")
    ap.add_argument("--dur", type=float, default=None, help="截取分析时长（秒）；省略则分析至结尾")
    args = ap.parse_args()

    y = decode_mono_wav(args.audio, sr=22050, start=args.start, dur=args.dur)
    grid = estimate_bpm_and_grid(y, 22050)
    grid["source"] = os.path.abspath(args.audio)
    grid["clip_start_sec"] = round(args.start, 3)

    out_dir = os.path.dirname(os.path.abspath(args.out))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(grid, f, ensure_ascii=False, indent=2)

    if args.js:
        js_dir = os.path.dirname(os.path.abspath(args.js))
        if js_dir:
            os.makedirs(js_dir, exist_ok=True)
        compact = {
            "duration_s": grid["duration_s"],
            "bpm": grid["bpm"],
            "beat_sec": grid["beat_sec"],
            "beat0_sec": grid["beat0_sec"],
            "sections": grid["sections"],
            "heavy_hits_sec": grid["heavy_hits_sec"],
            "drop_outs_sec": grid["drop_outs_sec"],
            "energy_curve": grid["energy_curve"],
        }
        with open(args.js, "w", encoding="utf-8") as f:
            f.write("window.CF_MUSIC = " + json.dumps(compact, ensure_ascii=False) + ";\n")

    print(f"\n=== CineFlow v4.0 音乐结构分析: {os.path.basename(args.audio)} ===")
    print(f"时长: {grid['duration_s']}s | 估算 BPM: {grid['bpm']} | 单拍: {grid['beat_sec']}s | 首拍偏移: {grid['beat0_sec']}s")
    print(f"瞬态重击点: 共 {len(grid['hits'])} 个（重击 heavy={len(grid['heavy_hits_sec'])} 个）")
    if grid["heavy_hits_sec"]:
        preview = ", ".join(f"{t:.2f}s" for t in grid["heavy_hits_sec"][:16])
        print(f"  主要重击时刻: {preview}{' ...' if len(grid['heavy_hits_sec']) > 16 else ''}")
    print(f"自然空拍/低谷 (Drop-outs): {grid['drop_outs_sec'] or '无明显静音谷'}")
    if grid["heaviest_4bar"]:
        h4 = grid["heaviest_4bar"]
        print(f"最强 4 小节高潮: {h4['start_sec']}s – {h4['end_sec']}s ({h4['mean_db']} dB)")
    print(f"\n自动切分音乐段落 ({len(grid['sections'])} 段):")
    for s in grid["sections"]:
        print(f"  S{s['index']:02d}  {s['start_sec']:6.2f}s – {s['end_sec']:6.2f}s ({s['dur_sec']:5.2f}s) | {s['role']:7s} | energy={s['energy']:.2f} | heavy={s['heavy_hits']:2d} | 建议节奏: {s['suggested_pace']}")
    print(f"\n已写入: {os.path.abspath(args.out)}")
    if args.js:
        print(f"已写入: {os.path.abspath(args.js)}")


if __name__ == "__main__":
    main()
