#!/usr/bin/env python3
"""
analyze_reference.py — 量化拆解参考视频的节奏、静止呼吸、爆发段、切点与声学指标。
依赖：仅需 Python 标准库 + numpy + scipy + opencv-python + Pillow + ffmpeg。

用法：
  python scripts/analyze_reference.py ref.mp4 --out 01_plan/ref_analysis/
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import wave

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy import signal


def read_video_energy(video_path: str, sample_width: int = 320):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"无法打开视频文件: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    diffs = []
    hist_diffs = []
    prev_gray = None
    prev_hist = None
    sample_thumbs = []
    thumb_interval = max(1, int(round(fps * 1.5)))
    idx = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]
        scale = sample_width / float(max(1, w))
        small = cv2.resize(frame, (sample_width, max(1, int(round(h * scale)))), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)

        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
        cv2.normalize(hist, hist)

        if prev_gray is not None:
            mad = float(np.mean(np.abs(gray - prev_gray)))
            diffs.append(mad)
            hd = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA))
            hist_diffs.append(hd)
        else:
            diffs.append(0.0)
            hist_diffs.append(0.0)

        if idx % thumb_interval == 0:
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            sample_thumbs.append((idx / fps, Image.fromarray(rgb)))

        prev_gray = gray
        prev_hist = hist
        idx += 1

    cap.release()
    duration = idx / fps if fps > 0 else 0.0
    return {
        "fps": float(fps),
        "width": width,
        "height": height,
        "frame_count": idx,
        "duration_s": round(duration, 3),
        "diffs": np.array(diffs, dtype=np.float32),
        "hist_diffs": np.array(hist_diffs, dtype=np.float32),
        "thumbs": sample_thumbs,
    }


def analyze_motion_stats(diffs: np.ndarray, hist_diffs: np.ndarray, fps: float):
    n = len(diffs)
    if n == 0:
        return {}

    still_thresh = 0.55
    still_mask = diffs < still_thresh
    still_ratio = float(np.mean(still_mask))

    # Longest quiet stretch
    longest_quiet = 0
    cur = 0
    for is_s in still_mask:
        if is_s:
            cur += 1
            if cur > longest_quiet:
                longest_quiet = cur
        else:
            cur = 0
    longest_quiet_s = round(longest_quiet / fps, 3)

    # Detect sharp visual transitions / hard cuts
    cuts = []
    min_gap = max(3, int(round(fps * 0.2)))
    last_cut = -min_gap
    for i in range(1, n):
        if (diffs[i] > 14.0 and hist_diffs[i] > 0.28) or diffs[i] > 28.0:
            if i - last_cut >= min_gap:
                cuts.append(round(i / fps, 3))
                last_cut = i

    # Detect burst windows (>= 3 strong spikes > 8.5 within 1.5s)
    spike_times = [i / fps for i in range(1, n) if diffs[i] > 8.5 and diffs[i] >= diffs[i - 1]]
    bursts = []
    i = 0
    while i < len(spike_times):
        j = i
        while j < len(spike_times) and spike_times[j] - spike_times[i] <= 1.5:
            j += 1
        if j - i >= 3:
            bursts.append([round(spike_times[i], 2), round(spike_times[j - 1], 2), j - i])
            i = j
        else:
            i += 1

    # Shot cadence CV from detected cuts
    shot_lengths = []
    cv_val = None
    if len(cuts) >= 2:
        pts = [0.0] + cuts + [n / fps]
        shot_lengths = [round(pts[k + 1] - pts[k], 3) for k in range(len(pts) - 1) if pts[k + 1] - pts[k] > 0.1]
        if len(shot_lengths) >= 2:
            arr = np.array(shot_lengths, dtype=np.float64)
            cv_val = round(float(np.std(arr) / (np.mean(arr) + 1e-9)), 3)

    # Energy variation across 2-second buckets
    bucket = max(1, int(round(fps * 2.0)))
    bucket_means = [float(np.mean(diffs[k : k + bucket])) for k in range(0, n, bucket)]
    energy_variation = round(float(np.std(bucket_means) / (np.mean(bucket_means) + 1e-9)), 3) if len(bucket_means) >= 2 else 0.0

    return {
        "still_ratio": round(still_ratio, 3),
        "longest_quiet_s": longest_quiet_s,
        "mean_energy": round(float(np.mean(diffs)), 3),
        "p95_energy": round(float(np.percentile(diffs, 95)), 3),
        "max_energy": round(float(np.max(diffs)), 3),
        "energy_variation": energy_variation,
        "detected_cuts_s": cuts,
        "shot_lengths_s": shot_lengths,
        "cadence_cv": cv_val,
        "burst_windows": bursts,
    }


def analyze_audio(video_path: str):
    with tempfile.TemporaryDirectory() as tmp:
        wav_path = os.path.join(tmp, "audio.wav")
        cmd = [
            "ffmpeg", "-v", "error", "-y", "-i", video_path,
            "-vn", "-ac", "2", "-ar", "48000", "-sample_fmt", "s16", wav_path,
        ]
        res = subprocess.run(cmd, capture_output=True)
        if res.returncode != 0 or not os.path.exists(wav_path):
            return None

        with wave.open(wav_path, "rb") as w:
            raw = w.readframes(w.getnframes())
            sr = w.getframerate()
            ch = w.getnchannels()

        if len(raw) == 0:
            return None
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32767.0
        if ch > 1:
            samples = samples.reshape(-1, ch)
            mono = np.mean(samples, axis=1)
        else:
            mono = samples

        peak = float(np.max(np.abs(samples)))
        peak_db = round(20.0 * math.log10(peak + 1e-9), 2)
        clipped = int(np.sum(np.abs(samples) >= 0.999))

        win = max(1, int(sr / 12))
        rms_blocks = np.array([
            math.sqrt(float(np.mean(mono[i : i + win] ** 2)) + 1e-12)
            for i in range(0, max(1, len(mono) - win), win)
        ])
        db_blocks = 20.0 * np.log10(rms_blocks + 1e-9)
        quiet_ratio = round(float(np.mean(db_blocks < -40.0)), 3)

        # Low-end (<300 Hz) energy ratio using Welch PSD
        freqs, psd = signal.welch(mono, fs=sr, nperseg=min(4096, len(mono)))
        total_pow = float(np.sum(psd) + 1e-12)
        low_pow = float(np.sum(psd[freqs <= 300.0]))
        low_band_share = round(low_pow / total_pow, 3)

        return {
            "sample_rate": sr,
            "peak_dbfs": peak_db,
            "clipped_samples": clipped,
            "quiet_ratio": quiet_ratio,
            "low_band_300hz_share": low_band_share,
        }


def ascii_energy_map(diffs: np.ndarray, fps: float, cols_per_sec: int = 4) -> str:
    chars = " .:-=+*#%@"
    step = max(1, int(round(fps / cols_per_sec)))
    vals = [float(np.mean(diffs[i : i + step])) for i in range(0, len(diffs), step)]
    vmax = max(12.0, float(np.percentile(vals, 98)) if vals else 12.0)
    lines = []
    per_row = cols_per_sec * 10  # 10 seconds per row
    for r in range(0, len(vals), per_row):
        seg = vals[r : r + per_row]
        t0 = r / cols_per_sec
        bar = "".join(chars[min(len(chars) - 1, int(round((v / vmax) * (len(chars) - 1))))] for v in seg)
        lines.append(f"  {t0:5.1f}s |{bar}|")
    return "\n".join(lines)


def save_energy_png(diffs: np.ndarray, fps: float, cuts: list, out_path: str):
    w, h = 1200, 320
    pad_l, pad_r, pad_t, pad_b = 54, 24, 30, 42
    img = Image.new("RGB", (w, h), (15, 18, 24))
    draw = ImageDraw.Draw(img)

    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    vmax = max(15.0, float(np.percentile(diffs, 99)) * 1.15) if len(diffs) else 15.0

    # Grid lines
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        y = int(pad_t + plot_h * (1.0 - frac))
        draw.line([(pad_l, y), (w - pad_r, y)], fill=(38, 44, 56), width=1)

    # Energy polygon
    n = len(diffs)
    if n > 1:
        pts = []
        for i in range(n):
            x = pad_l + (i / (n - 1)) * plot_w
            y = pad_t + plot_h * (1.0 - min(1.0, float(diffs[i]) / vmax))
            pts.append((x, y))
        draw.line(pts, fill=(255, 110, 48), width=2)

    # Mark cuts
    dur = n / max(1.0, fps)
    for c in cuts:
        cx = int(pad_l + (c / max(0.01, dur)) * plot_w)
        draw.line([(cx, pad_t), (cx, h - pad_b)], fill=(96, 180, 255), width=1)

    draw.text((pad_l, 8), f"Visual Motion Energy Timeline (duration={dur:.2f}s, cuts={len(cuts)})", fill=(230, 235, 245))
    img.save(out_path)


def save_contact_sheet(thumbs: list, out_path: str, cols: int = 4):
    if not thumbs:
        return
    tw, th = thumbs[0][1].size
    rows = math.ceil(len(thumbs) / cols)
    pad = 8
    label_h = 20
    canvas = Image.new("RGB", (cols * (tw + pad) + pad, rows * (th + label_h + pad) + pad), (18, 20, 26))
    draw = ImageDraw.Draw(canvas)
    for idx, (sec, im) in enumerate(thumbs):
        r, c = divmod(idx, cols)
        x = pad + c * (tw + pad)
        y = pad + r * (th + label_h + pad)
        canvas.paste(im, (x, y))
        draw.text((x + 4, y + th + 3), f"t = {sec:05.2f}s", fill=(215, 222, 235))
    canvas.save(out_path)


def main():
    ap = argparse.ArgumentParser(description="量化拆解参考视频（节奏、静止比、切点、爆发段、声学指标）")
    ap.add_argument("video", help="输入参考视频路径 (.mp4/.mov)")
    ap.add_argument("--out", default="ref_analysis", help="输出目录")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    v = read_video_energy(args.video)
    m = analyze_motion_stats(v["diffs"], v["hist_diffs"], v["fps"])
    au = analyze_audio(args.video)

    summary = {
        "source": os.path.abspath(args.video),
        "video": {
            "width": v["width"],
            "height": v["height"],
            "fps": round(v["fps"], 3),
            "duration_s": v["duration_s"],
            "frame_count": v["frame_count"],
        },
        "motion": m,
        "audio": au,
    }

    json_path = os.path.join(args.out, "analysis.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    save_energy_png(v["diffs"], v["fps"], m.get("detected_cuts_s", []), os.path.join(args.out, "energy_timeline.png"))
    save_contact_sheet(v["thumbs"], os.path.join(args.out, "contact_sheet.png"))

    print(f"\n=== 参考片拆解报告: {os.path.basename(args.video)} ===")
    print(f"规格: {v['width']}x{v['height']} @ {v['fps']:.2f}fps | 时长: {v['duration_s']}s")
    print(f"静止占比: {m['still_ratio'] * 100:.1f}% | 最长静止呼吸段: {m['longest_quiet_s']}s")
    print(f"能量起伏: variation={m['energy_variation']} | 检测切点: {len(m['detected_cuts_s'])} 处 | 节奏 CV: {m['cadence_cv']}")
    print(f"爆发窗口: {m['burst_windows'] or '无明显密集连击'}")
    if au:
        print(f"声学指标: peak={au['peak_dbfs']} dBFS | clipped={au['clipped_samples']} | 安静占比={au['quiet_ratio']*100:.1f}% | <=300Hz低频占比={au['low_band_300hz_share']*100:.1f}%")
    else:
        print("声学指标: 无音轨")
    print("\n能量地图 (每字符 = 0.25s):")
    print(ascii_energy_map(v["diffs"], v["fps"]))
    print(f"\n已导出至: {os.path.abspath(args.out)}")


if __name__ == "__main__":
    main()
