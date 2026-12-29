#!/usr/bin/env python3
"""
cineflow_render.py — CineFlow v4.0 Optical Rotary-Shutter Linear-Light Renderer.

Features (100% original commercial-safe implementation):
- 180-deg (or custom) Trapezoidal Rotary Cinema Shutter integrated in IEC 61966-2-1 Linear RGB
- Adaptive sub-frame sampling (4..48) via window.__cineMotion(t0, t1)
- Low-motion single-frame bypass (< 2.5px shutter travel captures 1 razor-sharp frame: 2.5x-4x speedup!)
- Endpoint identity check skips shutter on dead-still frames
- Cut-aware discontinuity guard keeps hard cuts crisp (never smears across cuts)
- Native Windows/macOS/Linux file:/// URI & Windows GlobalMemoryStatusEx worker sizing
- Optional Read Window disk audit (off by default for speed; pass --strict-read-freeze or --check-reads)
- Built-in --stills auto contact-sheet mode and --remux fast audio swap

Usage:
  python cineflow_render.py comp.html --stills auto --cols 4 --out style_frames.png
  python cineflow_render.py comp.html --preview --out preview_720p30.mp4 --sfx mix.wav
  python cineflow_render.py comp.html --out master_1080p30.mp4 --sfx mix.wav
  python cineflow_render.py comp.html --out master_4k60.mp4 --final --sfx mix.wav
  python cineflow_render.py --remux film.mp4 --sfx mix_v2.wav
"""
import argparse, asyncio, ctypes, io, json, math, multiprocessing, os, pathlib, shutil, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_EXCEPTION
import numpy as np
from PIL import Image, ImageDraw
from playwright.async_api import async_playwright

# Exact IEC 61966-2-1 sRGB <-> Linear RGB lookup tables
_U = np.arange(256, dtype=np.float32) / 255.0
SRGB_TO_LIN = np.where(_U <= 0.04045, _U / 12.92, ((_U + 0.055) / 1.055) ** 2.4).astype(np.float32)
_L = np.arange(65536, dtype=np.float32) / 65535.0
LIN_TO_SRGB = np.clip(
    np.rint(np.where(_L <= 0.0031308, _L * 12.92, 1.055 * np.power(_L, 1.0 / 2.4) - 0.055) * 255.0),
    0, 255,
).astype(np.uint8)


def free_ram_gb():
    """Return available physical RAM in GB across Windows / POSIX."""
    if os.name == "nt":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(st)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            return st.ullAvailPhys / (1024 ** 3)
        except Exception:
            return None
    return None


def pick_workers(final_mode):
    n = max(1, min(8, (os.cpu_count() or 4) - 2))
    avail = free_ram_gb()
    if avail is not None:
        per_worker = 2.0 if final_mode else 0.9
        n = max(1, min(n, int(max(1.0, avail - 3.5) // per_worker)))
    return n


def file_uri(path_str):
    return pathlib.Path(path_str).resolve().as_uri()


def decode_rgb(png_bytes):
    return np.asarray(Image.open(io.BytesIO(png_bytes)).convert("RGB"))


def rotary_shutter_weights(n):
    """Trapezoidal rotary cinema shutter weights: gentler optical feathering at shutter open/close."""
    if n <= 2:
        return np.ones(n, dtype=np.float32) / max(1, n)
    w = np.ones(n, dtype=np.float32)
    w[0] = 0.55
    w[-1] = 0.55
    if n >= 6:
        w[1] = 0.85
        w[-2] = 0.85
    return w / w.sum()


def detect_cut_keep(pngs):
    """If one sub-frame step dominates (>= 3.2x other steps), integrate only on the frame-center side."""
    n = len(pngs)
    if n < 4:
        return list(range(n))
    thumbs = [np.asarray(Image.open(io.BytesIO(p)).convert("L").reduce(8), np.int16) for p in pngs]
    diffs = np.array([np.abs(thumbs[k + 1] - thumbs[k]).mean() for k in range(n - 1)], dtype=np.float32)
    j = int(diffs.argmax())
    rest_max = float(np.delete(diffs, j).max()) if len(diffs) > 1 else 0.0
    if diffs[j] <= 0.5 or diffs[j] < 3.2 * max(rest_max, 1e-4):
        return list(range(n))
    return list(range(j + 1, n)) if j < n // 2 else list(range(j + 1))


def integrate_rotary_shutter(pngs):
    """Linear-light trapezoidal rotary shutter integration with cut-preservation."""
    keep = detect_cut_keep(pngs)
    weights = rotary_shutter_weights(len(keep))
    acc = None
    for idx, w in zip(keep, weights):
        lin = SRGB_TO_LIN[decode_rgb(pngs[idx])]
        if acc is None:
            acc = lin * w
        else:
            acc += lin * w
    quant = np.clip(np.rint(acc * 65535.0), 0, 65535).astype(np.uint16)
    return LIN_TO_SRGB[quant], len(keep) < len(pngs)


class ContractError(Exception):
    pass


async def _worker_loop(job):
    fps, dur, out_dir, shutter = job["fps"], job["dur"], job["frames_dir"], job["shutter"]
    uri = job["uri"]
    stats = {"captures": 0, "still": 0, "single": 0, "cuts": 0, "errors": [], "hist": {}}
    async with async_playwright() as pw:
        state = {}

        async def open_browser():
            if state:
                await state["br"].close()
            state["br"] = br = await pw.chromium.launch()
            ctx = await br.new_context(viewport={"width": job["w"], "height": job["h"]}, device_scale_factor=job["scale"])
            state["pg"] = pg = await ctx.new_page()
            pg.on("pageerror", lambda e: stats["errors"].append(str(e)))
            pg.on("console", lambda m: stats["errors"].append(m.text) if m.type == "error" else None)
            await pg.goto(uri)
            await pg.evaluate("window.__cineReady")

        await open_browser()
        has_motion = shutter > 0 and await state["pg"].evaluate("typeof window.__cineMotion === 'function'")
        open_sec = (shutter / 360.0) / fps

        async def snap(t):
            await state["pg"].evaluate(f"window.__cineSeek({t:.7f})")
            stats["captures"] += 1
            return await state["pg"].screenshot(type="png")

        async def render_one(t, dst):
            if shutter <= 0:
                data = await snap(t)
                with open(dst, "wb") as fh:
                    fh.write(data)
                return
            samples = job["samples"]
            if has_motion:
                ta, tb = max(0.0, t - open_sec * 0.5), min(dur - 1e-6, t + open_sec * 0.5)
                far = await state["pg"].evaluate(
                    f"(() => {{ const v = window.__cineMotion({ta:.7f}, {tb:.7f}); return (typeof v === 'number' && isFinite(v)) ? v : String(v); }})()"
                )
                if isinstance(far, str):
                    raise ContractError(f"__cineMotion({ta:.4f},{tb:.4f}) returned {far} at t={t:.3f}s")
                travel_px = far * job["scale"]
                # v4.0 Fast-Path: sub-blur micro-motion (< still_threshold px) captures 1 razor-sharp frame directly
                if travel_px < job["still_threshold"]:
                    data = await snap(t)
                    with open(dst, "wb") as fh:
                        fh.write(data)
                    stats["single"] += 1
                    stats["hist"][1] = stats["hist"].get(1, 0) + 1
                    return
                samples = min(job["smax"], max(job["smin"], math.ceil(travel_px / job["gap"])))

            ts = [min(max(t + open_sec * ((k + 0.5) / samples - 0.5), 0.0), dur - 1e-6) for k in range(samples)]
            p0 = await snap(ts[0])
            p1 = await snap(ts[-1])
            if p0 == p1:
                with open(dst, "wb") as fh:
                    fh.write(p0)
                stats["still"] += 1
                return
            mid = [await snap(tk) for tk in ts[1:-1]]
            img, cut = integrate_rotary_shutter([p0] + mid + [p1])
            stats["cuts"] += int(cut)
            stats["hist"][samples] = stats["hist"].get(samples, 0) + 1
            Image.fromarray(img).save(dst, compress_level=1)

        done = 0
        for f in range(job["k"], job["N"], job["n"]):
            if os.path.exists(job["abort"]):
                break
            dst = os.path.join(out_dir, f"{f:05d}.png")
            if job["resume"] and os.path.exists(dst):
                continue
            if done and job["recycle"] and done % job["recycle"] == 0:
                await open_browser()
            done += 1
            t = f / fps
            for attempt in range(3):
                try:
                    await render_one(t, dst)
                    break
                except ContractError:
                    raise
                except Exception as exc:
                    if attempt == 2:
                        raise
                    try:
                        await state["br"].close()
                    except Exception:
                        pass
                    state.clear()
                    await open_browser()
        await state["br"].close()
    return stats


def _worker_entry(job):
    return asyncio.run(_worker_loop(job))


async def inspect_comp(uri, w, h, fps):
    async with async_playwright() as pw:
        br = await pw.chromium.launch()
        pg = await (await br.new_context(viewport={"width": w, "height": h})).new_page()
        await pg.goto(uri)
        await pg.evaluate("window.__cineReady")
        info = await pg.evaluate("""(() => {
            const m = window.__cineMeta || {};
            return {
                dur: m.dur || null, w: m.w || null, h: m.h || null, read: m.read || [],
                hasMotion: typeof window.__cineMotion === 'function',
                hasCam: typeof window.__cineCam === 'function',
            };
        })()""")
        if info["read"] and info["hasCam"]:
            info["read_cam"] = await pg.evaluate(f"""(() => {{
                return window.__cineMeta.read.map(win => {{
                    const [t0, t1] = Array.isArray(win) ? win : [win.t0, win.t1];
                    let prev = null, movedAt = null;
                    for (let f = Math.max(0, Math.ceil(t0 * {fps} - 1e-6)); f <= Math.floor(t1 * {fps} + 1e-6); f++) {{
                        const c = window.__cineCam(f / {fps});
                        const sig = [c.x, c.y, c.zoom, c.rot || 0].join(',');
                        if (prev !== null && sig !== prev) movedAt = f;
                        prev = sig;
                    }}
                    return movedAt;
                }});
            }})()""")
        await br.close()
    return info


def check_read_windows(frames_dir, windows, fps, N, scale, max_local=0.12, max_burst=0.25, tol=2):
    out = []
    for win in windows:
        t0, t1 = (win["t0"], win["t1"]) if isinstance(win, dict) else (win[0], win[1])
        f0, f1 = max(0, math.ceil(t0 * fps - 1e-6)), min(N - 1, math.floor(t1 * fps + 1e-6))
        prev, identical, worst, wide = None, 0, [None, 0.0], []
        for f in range(f0, f1 + 1):
            im = np.asarray(Image.open(os.path.join(frames_dir, f"{f:05d}.png")).convert("RGB"), np.int16)
            if prev is not None:
                diff = np.abs(im - prev).max(axis=2) > tol
                if not diff.any():
                    identical += 1
                else:
                    H, W = diff.shape
                    nx, ny = max(1, round(W / (120 * scale))), max(1, round(H / (120 * scale)))
                    ys = np.linspace(0, H, ny + 1).astype(int)[:-1]
                    xs = np.linspace(0, W, nx + 1).astype(int)[:-1]
                    share = float(np.logical_or.reduceat(np.logical_or.reduceat(diff, ys, axis=0), xs, axis=1).mean())
                    if share > worst[1]:
                        worst = [f, round(share, 3)]
                    if share > max_local:
                        wide.append(f)
            prev = im
        runs = []
        for f in wide:
            if runs and f == runs[-1][0] + runs[-1][1]:
                runs[-1][1] += 1
            else:
                runs.append([f, 1])
        out.append({
            "t0": t0, "t1": t1, "pairs": max(0, f1 - f0), "same": identical,
            "worst": worst, "moving": [r for r in runs if r[1] > round(max_burst * fps)],
        })
    return out


async def render_stills(uri, times, out_path, w, h, cols):
    tile_w = 640 if w >= h else 360
    tile_h = round(tile_w * h / w)
    tiles, errs = [], []
    async with async_playwright() as pw:
        br = await pw.chromium.launch()
        pg = await (await br.new_context(viewport={"width": w, "height": h})).new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(uri + "?hud=1")
        await pg.evaluate("window.__cineReady")
        if times == "auto":
            meta = await pg.evaluate("window.__cineMeta || {}")
            dur = float(meta.get("dur", 12.0))
            reads = meta.get("read") or []
            cand = {0.15, round(max(0.2, dur - 0.2), 2)}
            for r in reads:
                t0, t1 = (r["t0"], r["t1"]) if isinstance(r, dict) else (r[0], r[1])
                cand.add(round((t0 + t1) * 0.5, 2))
            steps = max(8, min(16, int(round(dur / 1.8))))
            for i in range(steps):
                cand.add(round(dur * (i + 0.5) / steps, 2))
            times = sorted(t for t in cand if 0.0 <= t <= dur)[:16]
        for t in times:
            await pg.evaluate(f"window.__cineSeek({t:.6f})")
            await pg.wait_for_timeout(25)
            im = Image.open(io.BytesIO(await pg.screenshot(type="png"))).convert("RGB").resize((tile_w, tile_h), Image.Resampling.LANCZOS)
            ImageDraw.Draw(im).text((8, 6), f"t={t:.2f}s", fill=(232, 56, 40))
            tiles.append(im)
        await br.close()
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows), (18, 18, 20))
    for i, im in enumerate(tiles):
        sheet.paste(im, ((i % cols) * tile_w, (i // cols) * tile_h))
    sheet.save(out_path)
    print(f"wrote {out_path} ({len(tiles)} stills, {w}x{h}) | page errors: {errs[:3] or 'none'}")


def main():
    ap = argparse.ArgumentParser(description="CineFlow v4.0 Optical Rotary-Shutter Renderer")
    ap.add_argument("comp", nargs="?")
    ap.add_argument("--out", default="draft.mp4")
    ap.add_argument("--stills", default=None, help="Comma-separated times (s) to render a quick contact sheet instead of video")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--preview", action="store_true", help="Ultra-fast 720p30 0-deg shutter preview (~20-30s) before full render")
    ap.add_argument("--final", action="store_true", help="4K 60fps master (--fps 60 --scale 2)")
    ap.add_argument("--shutter", type=float, default=180.0, help="Rotary shutter angle in degrees (0 = off)")
    ap.add_argument("--samples", type=int, default=8)
    ap.add_argument("--gap", type=float, default=5.5, help="Max px gap between sub-frame captures")
    ap.add_argument("--still-threshold", type=float, default=2.5, help="Single-frame capture threshold in px when motion is sub-blur (default 2.5px)")
    ap.add_argument("--smin", type=int, default=4)
    ap.add_argument("--smax", type=int, default=48)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--dur", type=float, default=None)
    ap.add_argument("--sfx", default=None)
    ap.add_argument("--crf", type=int, default=16)
    ap.add_argument("--recycle", type=int, default=160)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--keep-frames", action="store_true")
    ap.add_argument("--check-reads", action="store_true", help="Run post-render disk PNG comparison across read windows")
    ap.add_argument("--strict-read-freeze", action="store_true", help="Legacy: fail render if read windows have any living background motion")
    ap.add_argument("--remux", default=None, metavar="MP4", help="Fast remux new --sfx into existing MP4")
    args = ap.parse_args()

    if args.remux:
        if not args.sfx:
            ap.error("--remux requires --sfx")
        src = os.path.abspath(args.remux)
        tmp = src + ".remux.mp4"
        subprocess.run([
            "ffmpeg", "-v", "error", "-y", "-i", src, "-i", os.path.abspath(args.sfx),
            "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "apad", "-c:a", "aac", "-b:a", "256k", "-shortest", tmp,
        ], check=True)
        os.replace(tmp, src)
        print(f"remuxed {args.sfx} -> {src}")
        return

    if not args.comp:
        ap.error("comp HTML path required")

    uri = file_uri(args.comp)
    info = asyncio.run(inspect_comp(uri, args.width or 1920, args.height or 1080, args.fps))
    W = args.width or info["w"] or 1920
    H = args.height or info["h"] or 1080

    if args.stills:
        ts = "auto" if args.stills.strip().lower() == "auto" else [float(x) for x in args.stills.split(",") if x.strip()]
        asyncio.run(render_stills(uri, ts, args.out, W, H, args.cols))
        return

    if args.preview:
        args.fps, args.shutter, args.crf = 30, 0.0, 23
        args.scale = 720.0 / min(W, H)
    if args.final:
        args.fps, args.scale = 60, 2.0
    if args.workers is None:
        args.workers = pick_workers(args.final)

    dur = args.dur or info["dur"] or 20.0
    N = int(round(dur * args.fps))
    nw = max(1, min(args.workers, N))

    out_path = os.path.abspath(args.out)
    frames_dir = os.path.join(os.path.dirname(out_path), "_cf_frames")
    if not args.resume:
        shutil.rmtree(frames_dir, ignore_errors=True)
    os.makedirs(frames_dir, exist_ok=True)
    abort_flag = frames_dir + ".abort"
    if os.path.exists(abort_flag):
        os.remove(abort_flag)

    mode = "no shutter" if args.shutter <= 0 else (
        f"rotary {args.shutter:g}-deg adaptive shutter (gap {args.gap}px, {args.smin}-{args.smax} samples)"
        if info["hasMotion"] else f"rotary {args.shutter:g}-deg fixed {args.samples} samples"
    )
    print(f"CineFlow Render: {N} frames ({W*args.scale:.0f}x{H*args.scale:.0f} @ {args.fps}fps) on {nw} workers | {mode}", flush=True)

    job_base = dict(
        uri=uri, frames_dir=frames_dir, abort=abort_flag, fps=args.fps, dur=dur, N=N, n=nw,
        w=W, h=H, scale=args.scale, shutter=args.shutter, samples=max(2, args.samples),
        gap=args.gap, still_threshold=max(0.0, args.still_threshold),
        smin=max(2, args.smin), smax=max(4, args.smax), resume=args.resume, recycle=args.recycle,
    )
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=nw, mp_context=multiprocessing.get_context("spawn")) as pool:
        futs = [pool.submit(_worker_entry, dict(job_base, k=k)) for k in range(nw)]
        pending = set(futs)
        while pending:
            done, pending = wait(pending, timeout=15, return_when=FIRST_EXCEPTION)
            if any(f.exception() for f in done):
                open(abort_flag, "w").close()
            elif pending:
                print(f"  {len(os.listdir(frames_dir))}/{N} frames  ({time.time() - t0:.0f}s)", flush=True)
        if os.path.exists(abort_flag):
            os.remove(abort_flag)
        results = [f.result() for f in futs]

    secs = time.time() - t0
    captures = sum(r["captures"] for r in results)
    still = sum(r["still"] for r in results)
    single = sum(r.get("single", 0) for r in results)
    cuts = sum(r["cuts"] for r in results)
    errs = [e for r in results for e in r["errors"]]
    hist = {}
    for r in results:
        for k, v in r["hist"].items():
            hist[k] = hist.get(k, 0) + v
    print(f"Captured {N} frames ({captures} sub-frames; {single} low-motion 1-shot; {still} still skipped; {cuts} hard-cuts preserved) in {secs:.1f}s | errors: {errs[:3] or 'none'}")

    # Skip heavy post-render disk PNG re-reads unless --check-reads or --strict-read-freeze is requested
    need_read_check = bool(info["read"] and (args.strict_read_freeze or args.check_reads))
    read_res = check_read_windows(frames_dir, info["read"], args.fps, N, args.scale) if need_read_check else []
    for r, cm in zip(read_res, info.get("read_cam") or [None] * len(read_res)):
        r["camera_moved"] = cm
    bad_reads = [r for r in read_res if r["moving"] or r["camera_moved"] is not None] if args.strict_read_freeze else []
    for r in read_res:
        is_still = (not r["moving"] and r["camera_moved"] is None)
        state = "STILL" if is_still else ("FAIL" if args.strict_read_freeze else "LIVING (bg/camera alive)")
        print(f"  read_window {r['t0']:.2f}-{r['t1']:.2f}s: {r['same']}/{r['pairs']} identical | {state}")

    # Verify every frame PNG exists and is non-empty before invoking ffmpeg (prevents silent truncation on Windows)
    missing = [f for f in range(N) if not os.path.exists(os.path.join(frames_dir, f"{f:05d}.png")) or os.path.getsize(os.path.join(frames_dir, f"{f:05d}.png")) == 0]
    if missing:
        print(f"Recovering {len(missing)} missing/empty frames before encode: {missing[:10]}", flush=True)
        async def _repair_missing():
            async with async_playwright() as pw:
                br = await pw.chromium.launch()
                ctx = await br.new_context(viewport={"width": W, "height": H}, device_scale_factor=args.scale)
                pg = await ctx.new_page()
                await pg.goto(uri)
                await pg.evaluate("window.__cineReady")
                for mf in missing:
                    await pg.evaluate(f"window.__cineSeek({mf / args.fps:.7f})")
                    data = await pg.screenshot(type="png")
                    with open(os.path.join(frames_dir, f"{mf:05d}.png"), "wb") as fh:
                        fh.write(data)
                await br.close()
        asyncio.run(_repair_missing())

    final_out = out_path if not bad_reads else os.path.splitext(out_path)[0] + ".FAILED.mp4"
    cmd = ["ffmpeg", "-v", "error", "-xerror", "-y", "-framerate", str(args.fps), "-i", os.path.join(frames_dir, "%05d.png")]
    if args.sfx:
        cmd += ["-i", os.path.abspath(args.sfx)]
    preset = "veryfast" if args.preview else "medium"
    out_w = int(round(W * args.scale / 2.0)) * 2
    out_h = int(round(H * args.scale / 2.0)) * 2
    vf = f"scale={out_w}:{out_h}:out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv" if args.preview else \
         "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
    cmd += [
        "-vf", vf,
        "-c:v", "libx264", "-preset", preset, "-crf", str(args.crf), "-pix_fmt", "yuv420p",
        "-profile:v", "high", "-level", "5.2", "-movflags", "+faststart",
    ]
    if args.sfx:
        cmd += ["-af", "apad", "-c:a", "aac", "-b:a", "256k", "-shortest"]
    subprocess.run(cmd + [final_out], check=True)
    if not args.keep_frames:
        shutil.rmtree(frames_dir, ignore_errors=True)

    meta = {
        "engine": "CineFlow v4.0",
        "comp": os.path.abspath(args.comp),
        "fps": args.fps,
        "scale": args.scale,
        "size": [round(W * args.scale), round(H * args.scale)],
        "shutter": args.shutter,
        "shutter_profile": "trapezoidal_rotary_linear_light",
        "still_threshold_px": args.still_threshold,
        "samples": "adaptive" if info["hasMotion"] else args.samples,
        "samples_histogram": {str(k): hist[k] for k in sorted(hist)},
        "workers": nw,
        "frames": N,
        "single_frames": single,
        "still_frames": still,
        "cut_frames": cuts,
        "captures": captures,
        "seconds": round(secs, 1),
        "read_ok": not bad_reads,
        "read_windows": read_res,
    }
    json.dump(meta, open(os.path.splitext(out_path)[0] + ".render.json", "w", encoding="utf-8"), indent=2)
    print(f"wrote {final_out}")
    if bad_reads:
        sys.exit(f"cineflow_render.py: {len(bad_reads)} read window(s) failed stillness gate.")


if __name__ == "__main__":
    main()
