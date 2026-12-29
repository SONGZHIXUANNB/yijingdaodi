#!/usr/bin/env python3
"""
footage_stitch.py — CineFlow v4.0 Live-Action Pseudo-One-Take Seamless Stitcher (Route C & D).

Stitches multiple real-world / live-action video clips into a single fluid continuous-take film
using commercial hidden-cut transitions, sliding-window streaming decode (low RAM, never OOMs on
long 1080p60 timelines), optional FFmpeg optical-flow slow-motion interpolation (`--optical-flow`),
and deterministic speed ramps — 100% original Python + NumPy + OpenCV/PIL + FFmpeg.

Supported seam transitions between clips:
  - whip_pan     : High-velocity directional whip pan (left/right/up/down) with 1D directional
                   motion blur scaled to pan speed & wrap-around tile continuity
  - zoom_dive    : Exponential optical zoom dive (in/out) with multi-step radial streak blur
  - luma_wipe    : Luminance-matte organic shadow/highlight sweep reveal
  - occlude_wipe : Foreground motion-blurred pillar / light-bar occlusion sweep

Supported per-clip speed ramps (`speed_ramp`):
  - "none"        : 1:1 linear playback
  - "whip_in_out" : Fast whip-in -> silky slow-mo hero center -> fast whip-out
  - "ramp_in"     : Fast entry easing into steady speed
  - "ramp_out"    : Steady speed accelerating out into the seam
  - [[u0,v0],...] : Custom monotonic cubic Hermite [norm_out_t, norm_src_t] keyframes

Usage:
  python footage_stitch.py plan.json --out stitched.mp4
  python footage_stitch.py --clips a.mp4 b.mp4 c.mp4 --transition whip_pan --bgm bgm.mp3 --out stitched.mp4
"""
import argparse
import gc
import json
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import time

import numpy as np

try:
    import cv2
    HAS_CV2 = True
except Exception:
    HAS_CV2 = False
from PIL import Image, ImageFilter


RAMP_PRESETS = {
    "none": [[0.0, 0.0], [1.0, 1.0]],
    "whip_in_out": [[0.0, 0.0], [0.20, 0.38], [0.80, 0.62], [1.0, 1.0]],
    "ramp_in": [[0.0, 0.0], [0.24, 0.46], [1.0, 1.0]],
    "ramp_out": [[0.0, 0.0], [0.76, 0.54], [1.0, 1.0]],
}


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


def smoothstep(a, b, x):
    u = clamp((x - a) / max(1e-6, b - a))
    return u * u * (3.0 - 2.0 * u)


def exp_in(u):
    u = clamp(u)
    return 0.0 if u <= 0 else (1.0 if u >= 1 else (2.0 ** (10.0 * u) - 1.0) / 1023.0)


def exp_out(u):
    u = clamp(u)
    return 0.0 if u <= 0 else (1.0 if u >= 1 else (1.0 - 2.0 ** (-10.0 * u)) / (1.0 - 2.0 ** -10.0))


def eval_hermite_ramp(u, keyframes):
    """Monotonic cubic Hermite ramp matching engine/cineflow.js CF.clipSpeedRamp."""
    if not keyframes or len(keyframes) < 2:
        return clamp(u)
    u = clamp(u)
    if u <= keyframes[0][0]:
        return clamp(keyframes[0][1])
    if u >= keyframes[-1][0]:
        return clamp(keyframes[-1][1])
    i = 0
    while keyframes[i + 1][0] < u:
        i += 1
    p0, p1 = keyframes[i], keyframes[i + 1]
    h = max(1e-5, p1[0] - p0[0])
    s = clamp((u - p0[0]) / h)

    def slope(idx):
        if idx == 0:
            return (keyframes[1][1] - keyframes[0][1]) / max(1e-5, keyframes[1][0] - keyframes[0][0])
        if idx == len(keyframes) - 1:
            return (keyframes[idx][1] - keyframes[idx - 1][1]) / max(1e-5, keyframes[idx][0] - keyframes[idx - 1][0])
        d0 = (keyframes[idx][1] - keyframes[idx - 1][1]) / max(1e-5, keyframes[idx][0] - keyframes[idx - 1][0])
        d1 = (keyframes[idx + 1][1] - keyframes[idx][1]) / max(1e-5, keyframes[idx + 1][0] - keyframes[idx][0])
        if d0 * d1 <= 0:
            return 0.0
        m = 0.5 * (d0 + d1)
        return math.copysign(min(abs(m), 2.5 * min(abs(d0), abs(d1))), m)

    m0 = slope(i) * h
    m1 = slope(i + 1) * h
    s2 = s * s
    s3 = s2 * s
    val = (2 * s3 - 3 * s2 + 1) * p0[1] + (s3 - 2 * s2 + s) * m0 + (-2 * s3 + 3 * s2) * p1[1] + (s3 - s2) * m1
    return clamp(val)


def resolve_ramp(spec):
    if spec is None:
        return RAMP_PRESETS["none"]
    if isinstance(spec, str):
        return RAMP_PRESETS.get(spec, RAMP_PRESETS["none"])
    if isinstance(spec, list) and len(spec) >= 2:
        return [[float(p[0]), float(p[1])] for p in spec]
    return RAMP_PRESETS["none"]


def load_clip_frames(
    src_path: str,
    start: float,
    src_dur: float,
    width: int,
    height: int,
    sample_fps: int,
    optical_flow: bool = False,
):
    """Decode scaled center-cropped RGB frames from src_path into an (N, H, W, 3) uint8 array."""
    scale_crop = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={width}:{height}"
    )
    if optical_flow:
        # Scale first so motion-compensated optical flow runs cleanly at target resolution
        vf = f"{scale_crop},minterpolate=fps={sample_fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
    else:
        vf = f"fps={sample_fps},{scale_crop}"
    cmd = [
        "ffmpeg", "-v", "error",
        "-ss", f"{max(0.0, start):.3f}",
        "-t", f"{max(0.1, src_dur):.3f}",
        "-i", str(src_path),
        "-an", "-vf", vf,
        "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0 or not proc.stdout:
        err = proc.stderr.decode("utf-8", errors="ignore")[:300]
        raise RuntimeError(f"ffmpeg decode failed for {src_path}: {err}")
    frame_bytes = width * height * 3
    n = len(proc.stdout) // frame_bytes
    if n < 1:
        raise RuntimeError(f"decoded 0 frames from {src_path}")
    arr = np.frombuffer(proc.stdout[: n * frame_bytes], dtype=np.uint8).reshape((n, height, width, 3))
    return arr.copy()


def directional_blur(img: np.ndarray, ksize: int, axis: str = "x") -> np.ndarray:
    k = int(round(ksize))
    if k < 3:
        return img
    if k % 2 == 0:
        k += 1
    k = min(k, 121)
    if HAS_CV2:
        kernel = np.zeros((k, 1) if axis == "y" else (1, k), dtype=np.float32)
        kernel[:] = 1.0 / k
        return cv2.filter2D(img, -1, kernel, borderType=cv2.BORDER_REPLICATE)
    # Pure NumPy box-blur fallback along axis
    f = img.astype(np.float32)
    pad = k // 2
    if axis == "x":
        padded = np.pad(f, ((0, 0), (pad, pad), (0, 0)), mode="edge")
        cs = np.cumsum(np.pad(padded, ((0, 0), (1, 0), (0, 0))), axis=1)
        out = (cs[:, k:, :] - cs[:, :-k, :]) / k
    else:
        padded = np.pad(f, ((pad, pad), (0, 0), (0, 0)), mode="edge")
        cs = np.cumsum(np.pad(padded, ((1, 0), (0, 0), (0, 0))), axis=0)
        out = (cs[k:, :, :] - cs[:-k, :, :]) / k
    return np.clip(out, 0, 255).astype(np.uint8)


def scale_center(img: np.ndarray, scale: float) -> np.ndarray:
    if abs(scale - 1.0) < 1e-3:
        return img
    h, w = img.shape[:2]
    if HAS_CV2:
        M = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), 0.0, float(scale))
        return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    nw = max(2, int(round(w * scale)))
    nh = max(2, int(round(h * scale)))
    im = Image.fromarray(img).resize((nw, nh), Image.Resampling.BILINEAR)
    canvas = Image.new("RGB", (w, h))
    ox = (w - nw) // 2
    oy = (h - nh) // 2
    if nw >= w and nh >= h:
        return np.asarray(im.crop((-ox, -oy, -ox + w, -oy + h)))
    canvas.paste(im, (ox, oy))
    return np.asarray(canvas)


def radial_zoom_blur(img: np.ndarray, strength: float, steps: int = 7) -> np.ndarray:
    if strength <= 0.01:
        return img
    acc = np.zeros(img.shape, dtype=np.float32)
    w_sum = 0.0
    for i in range(steps):
        frac = i / max(1, steps - 1)
        s = 1.0 + strength * (frac - 0.35)
        wt = 1.0 - 0.55 * abs(frac - 0.35)
        acc += scale_center(img, max(0.25, s)).astype(np.float32) * wt
        w_sum += wt
    return np.clip(acc / max(1e-5, w_sum), 0, 255).astype(np.uint8)


def blend_whip_pan(a: np.ndarray, b: np.ndarray, u: float, direction: str = "left", max_blur: int = 75) -> np.ndarray:
    h, w = a.shape[:2]
    # Fast S-whip progress (explosive middle velocity at u=0.5)
    p = 0.5 * exp_in(2.0 * u) if u < 0.5 else 1.0 - 0.5 * exp_in(2.0 - 2.0 * u)
    vel = math.sin(clamp(u) * math.pi) ** 1.4
    blur_k = int(round(max_blur * vel))
    if direction in ("left", "right"):
        shift = int(round(p * w))
        if direction == "left":
            # A slides left out, B enters from right
            strip = np.concatenate([a, b], axis=1)
            frame = strip[:, shift : shift + w, :]
        else:
            strip = np.concatenate([b, a], axis=1)
            frame = strip[:, w - shift : 2 * w - shift, :]
        return directional_blur(frame, blur_k, axis="x")
    else:
        shift = int(round(p * h))
        if direction == "up":
            strip = np.concatenate([a, b], axis=0)
            frame = strip[shift : shift + h, :, :]
        else:
            strip = np.concatenate([b, a], axis=0)
            frame = strip[h - shift : 2 * h - shift, :, :]
        return directional_blur(frame, blur_k, axis="y")


def blend_zoom_dive(a: np.ndarray, b: np.ndarray, u: float, mode: str = "in", max_strength: float = 0.28) -> np.ndarray:
    vel = math.sin(clamp(u) * math.pi) ** 1.3
    if mode == "in":
        p = 0.5 * exp_in(2.0 * u) if u < 0.5 else 1.0 - 0.5 * exp_in(2.0 - 2.0 * u)
        if u < 0.5:
            sa = 1.0 + 2.2 * (p * 2.0)
            sb = 0.45 + 0.55 * (p * 2.0)
        else:
            sa = 3.2 + 0.8 * ((p - 0.5) * 2.0)
            sb = 0.62 + 0.38 * ((p - 0.5) * 2.0)
    else:
        p = 0.5 * exp_in(2.0 * u) if u < 0.5 else 1.0 - 0.5 * exp_in(2.0 - 2.0 * u)
        sa = max(0.35, 1.0 - 0.55 * p)
        sb = 2.6 - 1.6 * p

    fa = scale_center(a, sa).astype(np.float32)
    fb = scale_center(b, sb).astype(np.float32)
    mix = smoothstep(0.34, 0.66, u)
    blended = np.clip(fa * (1.0 - mix) + fb * mix, 0, 255).astype(np.uint8)
    return radial_zoom_blur(blended, max_strength * vel, steps=7)


def blend_luma_wipe(a: np.ndarray, b: np.ndarray, u: float, softness: float = 0.16, reverse: bool = False) -> np.ndarray:
    src = b if not reverse else a
    luma = (0.2126 * src[..., 0] + 0.7152 * src[..., 1] + 0.0722 * src[..., 2]) / 255.0
    if reverse:
        luma = 1.0 - luma
    thr = (1.0 + softness) * (1.0 - clamp(u)) - softness * 0.5
    mask = np.clip((luma - thr) / max(1e-3, softness), 0.0, 1.0)
    mask = mask * mask * (3.0 - 2.0 * mask)
    if HAS_CV2:
        mask = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 3.0)
    out = a.astype(np.float32) * (1.0 - mask[..., None]) + b.astype(np.float32) * mask[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def blend_occlude_wipe(
    a: np.ndarray, b: np.ndarray, u: float,
    direction: str = "left", band_ratio: float = 0.16, color=(10, 11, 14),
) -> np.ndarray:
    h, w = a.shape[:2]
    p = 0.5 * exp_in(2.0 * u) if u < 0.5 else 1.0 - 0.5 * exp_in(2.0 - 2.0 * u)
    vel = math.sin(clamp(u) * math.pi)
    if direction in ("left", "right"):
        xs = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
        edge = (1.0 - p) if direction == "left" else p
        mask = np.clip(((xs - edge) if direction == "left" else (edge - xs)) / 0.03 + 0.5, 0.0, 1.0)
        dist = np.abs(xs - edge)
    else:
        ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
        edge = (1.0 - p) if direction == "up" else p
        mask = np.clip(((ys - edge) if direction == "up" else (edge - ys)) / 0.03 + 0.5, 0.0, 1.0)
        dist = np.abs(ys - edge)

    out = a.astype(np.float32) * (1.0 - mask[..., None]) + b.astype(np.float32) * mask[..., None]
    half_b = max(0.02, band_ratio * 0.5)
    bar = np.clip(1.0 - dist / half_b, 0.0, 1.0)
    bar = (bar * bar * (3.0 - 2.0 * bar)) * (0.94 * vel)
    col = np.array(color, dtype=np.float32)[None, None, :]
    out = out * (1.0 - bar[..., None]) + col * bar[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def sample_clip_at(frames: np.ndarray, u_norm: float, ramp_kf, out_dur: float, speed_blur: bool = True) -> np.ndarray:
    n = len(frames)
    u_src = eval_hermite_ramp(u_norm, ramp_kf)
    idx = min(n - 1, max(0, int(round(u_src * (n - 1)))))
    frame = frames[idx]
    if speed_blur and len(ramp_kf) > 2:
        eps = 0.004
        rate = abs(eval_hermite_ramp(clamp(u_norm + eps), ramp_kf) - eval_hermite_ramp(clamp(u_norm - eps), ramp_kf)) / (2 * eps)
        if rate > 1.85:
            frame = radial_zoom_blur(frame, min(0.14, (rate - 1.6) * 0.045), steps=5)
    return frame


def render_stitched_video(plan: dict, out_path: pathlib.Path):
    t0 = time.time()
    width = int(plan.get("width", 1920))
    height = int(plan.get("height", 1080))
    fps = int(plan.get("fps", 30))
    clips = plan.get("clips") or []
    if not clips:
        raise SystemExit("ERROR: stitch plan has no clips")

    # Optional BGM heavy-hit seam snapping
    music_hits = []
    if plan.get("music_grid"):
        mg = json.loads(pathlib.Path(plan["music_grid"]).read_text(encoding="utf-8-sig"))
        music_hits = [float(x) for x in (mg.get("heavy_hits_sec") or [])]

    # Build full timeline first (zero video RAM used yet — sliding window decodes max 2 clips at once!)
    cursor_t = 0.0
    timeline = []
    global_of = bool(plan.get("optical_flow", False))
    for i, c in enumerate(clips):
        src = pathlib.Path(c["src"]).resolve()
        if not src.exists():
            raise SystemExit(f"ERROR: clip {i} not found: {src}")
        start = float(c.get("start", 0.0))
        out_dur = float(c.get("dur", 3.0))
        src_dur = float(c.get("src_dur", out_dur))
        ramp_kf = resolve_ramp(c.get("speed_ramp", "none"))
        trans = c.get("transition") or {}
        if isinstance(trans, str):
            trans = {"type": trans}
        t_dur = float(trans.get("dur", 0.36)) if i < len(clips) - 1 else 0.0
        t_dur = min(t_dur, out_dur * 0.45)

        # Snap seam timestamp onto nearest BGM hit within +/- 0.16s if music_grid provided
        if i < len(clips) - 1 and music_hits and c.get("snap_to_hit", True):
            raw_seam = cursor_t + out_dur - t_dur * 0.5
            nearest = min(music_hits, key=lambda h: abs(h - raw_seam))
            if abs(nearest - raw_seam) <= 0.16:
                delta = nearest - raw_seam
                if out_dur + delta >= max(0.6, t_dur * 2.2):
                    out_dur = round(out_dur + delta, 3)

        use_of = bool(c.get("optical_flow", global_of)) and len(ramp_kf) > 2
        sample_fps = int(c.get("sample_fps", min(60, fps * 2) if len(ramp_kf) > 2 else fps))
        seg_start = cursor_t
        seg_end = cursor_t + out_dur
        timeline.append({
            "index": i,
            "src": str(src),
            "src_start": start,
            "src_dur": src_dur,
            "sample_fps": sample_fps,
            "optical_flow": use_of,
            "start_t": round(seg_start, 3),
            "end_t": round(seg_end, 3),
            "dur": round(out_dur, 3),
            "ramp_kf": ramp_kf,
            "transition_out": {
                "type": trans.get("type", "whip_pan"),
                "dir": trans.get("dir", "left"),
                "mode": trans.get("mode", "in"),
                "dur": round(t_dur, 3),
                "softness": float(trans.get("softness", 0.16)),
                "band_ratio": float(trans.get("band_ratio", 0.16)),
            } if i < len(clips) - 1 else None,
        })
        cursor_t = seg_end - t_dur

    total_dur = timeline[-1]["end_t"]
    total_frames = max(1, int(round(total_dur * fps)))
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Sliding-window clip cache: holds AT MOST 2 decoded clips in RAM at any instant
    clip_cache: dict[int, np.ndarray] = {}

    def get_clip(seg_idx: int) -> np.ndarray:
        if seg_idx not in clip_cache:
            seg = timeline[seg_idx]
            of_tag = " +optical-flow" if seg["optical_flow"] else ""
            print(
                f"[footage_stitch] Streaming clip {seg_idx + 1}/{len(timeline)}: "
                f"{pathlib.Path(seg['src']).name} ({seg['src_start']:.2f}s+{seg['src_dur']:.2f}s "
                f"-> out {seg['dur']:.2f}s @ {seg['sample_fps']}fps{of_tag})"
            )
            clip_cache[seg_idx] = load_clip_frames(
                seg["src"], seg["src_start"], seg["src_dur"], width, height, seg["sample_fps"],
                optical_flow=seg["optical_flow"],
            )
        return clip_cache[seg_idx]

    def evict_before(min_active_idx: int):
        evicted = False
        for k in list(clip_cache.keys()):
            if k < min_active_idx:
                del clip_cache[k]
                evicted = True
        if evicted:
            gc.collect()

    # Stream raw RGB frames straight into FFmpeg H.264 encoder (low disk & RAM footprint!)
    bgm_path = plan.get("bgm")
    bgm_offset = float(plan.get("bgm_offset", 0.0))
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(fps),
        "-i", "pipe:0",
    ]
    if bgm_path and pathlib.Path(bgm_path).exists():
        fade_out_t = max(0.0, total_dur - 1.2)
        cmd += [
            "-ss", f"{bgm_offset:.3f}", "-t", f"{total_dur:.3f}", "-i", str(bgm_path),
            "-filter_complex", f"[1:a]afade=t=in:st=0:d=0.06,afade=t=out:st={fade_out_t:.3f}:d=1.2,alimiter=limit=0.84[aout]",
            "-map", "0:v:0", "-map", "[aout]",
            "-c:a", "aac", "-b:a", "192k",
        ]
    cmd += [
        "-c:v", "libx264", "-preset", "medium", "-crf", str(int(plan.get("crf", 17))),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_path),
    ]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for fidx in range(total_frames):
            t = fidx / fps
            active = [seg for seg in timeline if seg["start_t"] - 1e-6 <= t <= seg["end_t"] + 1e-6]
            if not active:
                seg = timeline[-1]
                evict_before(seg["index"])
                frame = get_clip(seg["index"])[-1]
            elif len(active) == 1:
                seg = active[0]
                evict_before(seg["index"])
                u = clamp((t - seg["start_t"]) / max(1e-4, seg["dur"]))
                frame = sample_clip_at(get_clip(seg["index"]), u, seg["ramp_kf"], seg["dur"])
            else:
                seg_a, seg_b = active[0], active[1]
                evict_before(seg_a["index"])
                ua = clamp((t - seg_a["start_t"]) / max(1e-4, seg_a["dur"]))
                ub = clamp((t - seg_b["start_t"]) / max(1e-4, seg_b["dur"]))
                fa = sample_clip_at(get_clip(seg_a["index"]), ua, seg_a["ramp_kf"], seg_a["dur"], speed_blur=False)
                fb = sample_clip_at(get_clip(seg_b["index"]), ub, seg_b["ramp_kf"], seg_b["dur"], speed_blur=False)
                tr = seg_a["transition_out"] or {"type": "whip_pan", "dir": "left", "dur": 0.36}
                t_start = seg_b["start_t"]
                t_dur = max(1e-4, seg_a["end_t"] - seg_b["start_t"])
                tu = clamp((t - t_start) / t_dur)
                ttype = tr["type"]
                if ttype == "zoom_dive":
                    frame = blend_zoom_dive(fa, fb, tu, mode=tr.get("mode", "in"))
                elif ttype == "luma_wipe":
                    frame = blend_luma_wipe(fa, fb, tu, softness=tr.get("softness", 0.16))
                elif ttype == "occlude_wipe":
                    frame = blend_occlude_wipe(fa, fb, tu, direction=tr.get("dir", "left"), band_ratio=tr.get("band_ratio", 0.16))
                else:
                    frame = blend_whip_pan(fa, fb, tu, direction=tr.get("dir", "left"))
            proc.stdin.write(frame.tobytes())
    finally:
        proc.stdin.close()
        clip_cache.clear()
        gc.collect()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg encode failed with exit code {rc}")

    report = {
        "out": str(out_path),
        "width": width,
        "height": height,
        "fps": fps,
        "duration_s": round(total_dur, 3),
        "frames": total_frames,
        "seams_sec": [round(seg["end_t"] - (seg["transition_out"]["dur"] * 0.5), 3) for seg in timeline[:-1]],
        "clips": [{k: v for k, v in seg.items() if k != "ramp_kf"} for seg in timeline],
        "render_seconds": round(time.time() - t0, 2),
    }
    rep_path = out_path.with_suffix(".stitch.json")
    rep_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[footage_stitch] Wrote {out_path} ({total_frames}f, {total_dur:.2f}s @ {width}x{height} {fps}fps) in {report['render_seconds']}s")
    print(f"[footage_stitch] Seams at: {report['seams_sec']} (report: {rep_path})")
    return report


def main():
    ap = argparse.ArgumentParser(description="CineFlow v4.0 Live-Action Pseudo-One-Take Seamless Stitcher")
    ap.add_argument("plan", nargs="?", default=None, help="Path to stitch_plan.json")
    ap.add_argument("--clips", nargs="+", default=None, help="Quick CLI list of input video clips")
    ap.add_argument("--dur", type=float, default=3.0, help="Per-clip output duration for --clips mode (default 3.0s)")
    ap.add_argument("--transition", default="whip_pan", choices=["whip_pan", "zoom_dive", "luma_wipe", "occlude_wipe"])
    ap.add_argument("--dir", default="left", choices=["left", "right", "up", "down"])
    ap.add_argument("--trans-dur", type=float, default=0.36, help="Transition overlap duration in seconds")
    ap.add_argument("--speed-ramp", default="whip_in_out", choices=["none", "whip_in_out", "ramp_in", "ramp_out"])
    ap.add_argument("--optical-flow", action="store_true", help="Enable FFmpeg minterpolate optical-flow slow-mo for speed-ramped clips")
    ap.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"])
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--bgm", default=None, help="Optional BGM audio track")
    ap.add_argument("--bgm-offset", type=float, default=0.0)
    ap.add_argument("--music-grid", default=None, help="Optional music-grid.json to auto-snap seams to heavy hits")
    ap.add_argument("--out", required=True, help="Output MP4 path")
    args = ap.parse_args()

    if args.plan:
        plan_path = pathlib.Path(args.plan).resolve()
        plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        for c in plan.get("clips") or []:
            if not pathlib.Path(c["src"]).is_absolute():
                cand = (plan_path.parent / c["src"]).resolve()
                if cand.exists():
                    c["src"] = str(cand)
        if args.bgm:
            plan["bgm"] = args.bgm
        if args.music_grid:
            plan["music_grid"] = args.music_grid
        if args.optical_flow:
            plan["optical_flow"] = True
    elif args.clips:
        w, h = (1080, 1920) if args.aspect == "9:16" else (1920, 1080)
        plan = {
            "width": w,
            "height": h,
            "fps": args.fps,
            "optical_flow": args.optical_flow,
            "bgm": args.bgm,
            "bgm_offset": args.bgm_offset,
            "music_grid": args.music_grid,
            "clips": [
                {
                    "src": c,
                    "start": 0.0,
                    "dur": args.dur,
                    "speed_ramp": args.speed_ramp,
                    "transition": {"type": args.transition, "dir": args.dir, "dur": args.trans_dur},
                }
                for c in args.clips
            ],
        }
    else:
        raise SystemExit("ERROR: provide either <plan.json> or --clips <v1.mp4> <v2.mp4> ...")

    render_stitched_video(plan, pathlib.Path(args.out).resolve())


if __name__ == "__main__":
    main()
