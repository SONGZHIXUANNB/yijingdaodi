#!/usr/bin/env python3
"""
analyze_music_grid.py — 分析 BGM 曲目的 BPM、小节能量、空拍呼吸窗（Drop-outs）与高潮段落。
依赖：仅需 Python 标准库 + numpy + scipy + ffmpeg。

用法：
  python scripts/analyze_music_grid.py bgm.mp3 --out 01_plan/music-grid.json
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


def decode_mono_wav(audio_path: str, sr: int = 22050) -> np.ndarray:
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = os.path.join(tmp, "mono.wav")
        cmd = [
            "ffmpeg", "-v", "error", "-y", "-i", audio_path,
            "-vn", "-ac", "1", "-ar", str(sr), "-sample_fmt", "s16", wav_path,
        ]
        r = subprocess.run(cmd, capture_output=True)
        if r.returncode != 0 or not os.path.exists(wav_path):
            raise RuntimeError(f"ffmpeg 解码音频失败: {audio_path}")
        with wave.open(wav_path, "rb") as w:
            raw = w.readframes(w.getnframes())
        return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32767.0


def estimate_bpm_and_grid(y: np.ndarray, sr: int):
    duration = len(y) / float(sr)
    nperseg = 1024
    hop = 256
    freqs, times, Zxx = signal.stft(y, fs=sr, nperseg=nperseg, noverlap=nperseg - hop)
    mag = np.abs(Zxx)

    # Log-compressed spectral flux onset strength
    log_mag = np.log1p(10.0 * mag)
    flux = np.maximum(0.0, np.diff(log_mag, axis=1, prepend=log_mag[:, :1]))
    onset_env = np.mean(flux, axis=0)
    onset_env = onset_env - np.mean(onset_env)
    env_fps = sr / float(hop)

    # Autocorrelation within 75..170 BPM
    ac = signal.correlate(onset_env, onset_env, mode="full")[len(onset_env) - 1 :]
    min_lag = max(1, int(round(env_fps * 60.0 / 170.0)))
    max_lag = min(len(ac) - 1, int(round(env_fps * 60.0 / 75.0)))
    if max_lag <= min_lag:
        bpm = 120.0
    else:
        best_lag = min_lag + int(np.argmax(ac[min_lag : max_lag + 1]))
        bpm = 60.0 * env_fps / float(best_lag)

    beat_sec = 60.0 / bpm
    # Find phase offset beat0 maximizing onset alignment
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

    # Band energies per beat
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

    # Detect musical drop-outs (beats significantly quieter than median active level)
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

    # Aggregate 4-beat bars & find heaviest 4-bar section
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

    return {
        "duration_s": round(duration, 3),
        "bpm": round(bpm, 2),
        "beat_sec": round(beat_sec, 4),
        "beat0_sec": round(best_offset, 3),
        "median_beat_db": round(med_db, 2),
        "drop_outs_sec": drop_outs,
        "heaviest_4bar": heaviest_4bar,
        "bar_count": len(bars),
        "bars": bars,
        "beats": beats,
    }


def main():
    ap = argparse.ArgumentParser(description="分析 BGM 音乐网格、BPM 与自然空拍呼吸窗口")
    ap.add_argument("audio", help="输入音频/视频路径 (.mp3/.wav/.mp4)")
    ap.add_argument("--out", default="music-grid.json", help="输出 JSON 路径")
    args = ap.parse_args()

    y = decode_mono_wav(args.audio)
    grid = estimate_bpm_and_grid(y, 22050)
    grid["source"] = os.path.abspath(args.audio)

    out_dir = os.path.dirname(os.path.abspath(args.out))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(grid, f, ensure_ascii=False, indent=2)

    print(f"\n=== 音乐网格分析: {os.path.basename(args.audio)} ===")
    print(f"时长: {grid['duration_s']}s | 估算 BPM: {grid['bpm']} | 单拍: {grid['beat_sec']}s | 首拍偏移: {grid['beat0_sec']}s")
    print(f"小节数: {grid['bar_count']} | 中位能量: {grid['median_beat_db']} dB")
    print(f"自然空拍/呼吸窗 (Drop-outs): {grid['drop_outs_sec'] or '未检测到明显空拍（可在高潮前手动加 0.3s Gate 静音门控）'}")
    if grid["heaviest_4bar"]:
        h4 = grid["heaviest_4bar"]
        print(f"最强 4 小节高潮段: Bar {h4['start_bar']} ({h4['start_sec']}s – {h4['end_sec']}s, {h4['mean_db']} dB)")
    print(f"已写入: {os.path.abspath(args.out)}")


if __name__ == "__main__":
    main()
