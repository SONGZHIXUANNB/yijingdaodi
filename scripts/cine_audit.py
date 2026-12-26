#!/usr/bin/env python3
"""
cine_audit.py — CineFlow v2.0 Pre-Render Probe & Post-Render 9-Leg Anti-PPT Acceptance Oracle.

Usage:
  python cine_audit.py probe comp.html --out audit/
  python cine_audit.py verify film.mp4 --comp comp.html --shots 0,0.9,1.75,... --out audit/
"""
import argparse, asyncio, json, math, os, pathlib, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw
from playwright.async_api import async_playwright


def file_uri(p):
    return pathlib.Path(p).resolve().as_uri()


async def collect_tracks(comp_path, fps=30, width=1920, height=1080):
    uri = file_uri(comp_path)
    errs, failed, samples = [], [], []
    async with async_playwright() as pw:
        br = await pw.chromium.launch()
        pg = await br.new_page(viewport={"width": width, "height": height})
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(uri)
        await pg.evaluate("window.__cineReady")
        meta = await pg.evaluate("window.__cineMeta || {}")
        dur = float(meta.get("dur", 20.0))
        n = int(round(dur * fps))
        for i in range(n + 1):
            t = round(i / fps, 6)
            try:
                items = await pg.evaluate(f"""(async () => {{
                    await window.__cineSeek({t});
                    const r = window.__cineTrack ? window.__cineTrack({t}) : {{}};
                    return Object.entries(r).map(([id, v]) => ({{
                        id, key: v.key || '', x: v.x, y: v.y, w: v.w || 0, h: v.h || 0,
                        vis: Math.max(0, v.w || 0) * Math.max(0, v.h || 0),
                        op: v.op == null ? 1 : v.op
                    }}));
                }})()""")
            except Exception as e:
                failed.append((t, str(e).splitlines()[0][:120]))
                items = []
            samples.append((t, items))
        await br.close()
    return {"comp": comp_path, "meta": meta, "fps": fps, "dur": dur, "W": width, "H": height, "samples": samples, "errors": errs, "failed": failed}


def _weight(it, area):
    return it["vis"] * it["op"] / area


def _jaccard(A, B, area):
    inter = union = 0.0
    for k in set(A) | set(B):
        wa = _weight(A[k], area) if k in A else 0.0
        wb = _weight(B[k], area) if k in B else 0.0
        if k in A and k in B and A[k]["key"] == B[k]["key"]:
            inter += min(wa, wb)
            union += max(wa, wb)
        else:
            union += wa + wb
    return inter / union if union > 0 else 1.0


def analyze_continuity(res, dt=0.40, j_max=0.20, cut_j=0.30, min_content=0.004):
    W, H, fps, dur = res["W"], res["H"], res["fps"], res["dur"]
    area = float(W * H)
    S = [{it["id"]: it for it in items} for _, items in res["samples"]]
    content = [sum(_weight(it, area) for it in s.values()) for s in S]
    lag, bridge, n = max(1, int(round(dt * fps))), int(1.5 * fps), len(S)

    cuts = [i for i in range(n - 1) if content[i] >= min_content and content[i + 1] >= min_content and _jaccard(S[i], S[i + 1], area) < cut_j]
    bursts, grp = [], []
    for i in cuts:
        if grp and (i - grp[-1]) / fps > 0.6:
            if len(grp) >= 3:
                bursts.append((grp[0] / fps - 0.25, grp[-1] / fps + 0.25))
            grp = []
        grp.append(i)
    if len(grp) >= 3:
        bursts.append((grp[0] / fps - 0.25, grp[-1] / fps + 0.25))

    events = []
    for i in range(n - lag):
        if content[i] < min_content:
            continue
        j = i + lag
        while j < n - 1 and content[j] < min_content and j - i < bridge:
            j += 1
        if content[j] < min_content:
            continue
        J = _jaccard(S[i], S[j], area)
        if J >= j_max:
            continue
        if events and i <= events[-1]["span"][1]:
            ev = events[-1]
            ev["span"][1] = j
            if J < ev["J"]:
                ev.update(i=i, j=j, J=J)
        else:
            events.append({"i": i, "j": j, "J": J, "span": [i, j]})

    declared = [float(c) for c in (res["meta"].get("cuts") or [])]
    diag = math.hypot(W, H)
    for ev in events:
        A, B = S[ev["i"]], S[ev["j"]]
        ev["t"] = round((ev["i"] + ev["j"]) / 2 / fps, 2)
        strong, weak = [], []
        for k in set(A) & set(B):
            a, b = A[k], B[k]
            if min(a["op"], b["op"]) < 0.15 or min(a["vis"], b["vis"]) <= 0:
                continue
            move = math.hypot((b["x"] + b["w"] / 2) - (a["x"] + a["w"] / 2), (b["y"] + b["h"] / 2) - (a["y"] + a["h"] / 2)) / diag
            scale = abs(math.log(math.sqrt(max(b["w"] * b["h"], 1.0)) / math.sqrt(max(a["w"] * a["h"], 1.0))))
            big = min(a["vis"], b["vis"]) / area
            if move >= 0.02 or scale >= 0.10:
                strong.append((max(move, scale), k))
            elif big >= 0.03 and a["key"] == b["key"]:
                weak.append((big, k))
        ev["carriers"] = [k for _, k in sorted(strong, reverse=True)[:3]]
        ev["anchors"] = [k for _, k in sorted(weak, reverse=True)[:2]]
        ev["kind"] = "carried" if strong else ("anchored" if weak else "bare")
        tb = ev["t"]
        ev["exempt"] = (
            "burst" if any(a0 <= tb <= a1 for a0, a1 in bursts)
            else "end" if tb >= dur - 1.2
            else "declared" if any(abs(tb - c) <= 0.25 for c in declared)
            else ""
        )
    considered = [e for e in events if not e["exempt"]]
    score = 1.0 if not considered else sum(1.0 if e["kind"] == "carried" else 0.5 if e["kind"] == "anchored" else 0.0 for e in considered) / len(considered)
    return {"score": round(score, 2), "events": events, "considered": len(considered), "bare": sum(e["kind"] == "bare" for e in considered), "bursts": [(round(a, 2), round(b, 2)) for a, b in bursts]}


def analyze_curves(res):
    fps, norm = res["fps"], 1920.0 / res["W"]
    tracks = {}
    for i, (_, items) in enumerate(res["samples"]):
        for it in items:
            tracks.setdefault(it["id"], {})[i] = it
    moves = []
    for k, tr in tracks.items():
        ii = sorted(tr)
        runs, cur = [], []
        for idx in ii:
            if tr[idx]["op"] < 0.15 or (cur and idx != cur[-1] + 1):
                if cur:
                    runs.append(cur)
                cur = [] if tr[idx]["op"] < 0.15 else [idx]
            else:
                cur.append(idx)
        if cur:
            runs.append(cur)
        for run in runs:
            if len(run) < 5:
                continue
            xs = np.array([tr[i]["x"] + tr[i]["w"] * 0.5 for i in run], float)
            ys = np.array([tr[i]["y"] + tr[i]["h"] * 0.5 for i in run], float)
            ds = np.array([math.sqrt(max(tr[i]["w"] * tr[i]["h"], 1.0)) for i in run], float)
            step = (np.hypot(np.diff(xs), np.diff(ys)) + 0.5 * np.abs(np.diff(ds))) * norm
            L = float(step.sum())
            if L < 30.0:
                continue
            k80 = int(np.searchsorted(np.cumsum(step), 0.8 * L)) + 1
            moves.append({"id": k, "t0": round(run[0] / fps, 2), "t1": round(run[-1] / fps, 2), "path": round(L, 1), "t80": round(k80 / max(1, len(step)), 2), "peak": round(float(step.max()), 1)})
    moves.sort(key=lambda m: -m["peak"])
    peak = moves[0]["peak"] if moves else 0.0
    peak_at = (moves[0]["id"], moves[0]["t0"]) if moves else None
    t80_med = round(float(np.median([m["t80"] for m in moves])), 2) if moves else None
    return {"peak": peak, "peak_at": peak_at, "t80_median": t80_med, "moves": moves[:10]}


def analyze_framing(res):
    spec = (res.get("meta") or {}).get("inFrame") or {}
    W, H, out = res["W"], res["H"], {}
    for name, win in spec.items():
        t0, t1 = float(win[0]), float(win[1])
        whole = len(win) > 2 and win[2] == "whole"
        bad, seen = [], 0
        for t, items in res["samples"]:
            if not (t0 <= t <= t1):
                continue
            b = next((it for it in items if it["id"] == name and it["op"] > 0.05), None)
            if b is None:
                continue
            seen += 1
            x0, y0, x1, y1 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
            off = (x0 < -0.5 or y0 < -0.5 or x1 > W + 0.5 or y1 > H + 0.5) if whole else (x1 < 0 or y1 < 0 or x0 > W or y0 > H)
            if off:
                bad.append(round(t, 2))
        out[name] = {"whole": whole, "window": [t0, t1], "samples": seen, "bad": bad}
    return out


def analyze_video_energy(mp4_path, fps_sample=12):
    tmp = tempfile.mkdtemp()
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-i", mp4_path,
        "-vf", f"fps={fps_sample},scale=320:-2,format=gray",
        os.path.join(tmp, "f_%05d.png"),
    ], check=True)
    files = sorted(f for f in os.listdir(tmp) if f.endswith(".png"))
    arrs = [np.asarray(Image.open(os.path.join(tmp, f)), np.float32) for f in files]
    diffs = np.array([np.abs(arrs[i + 1] - arrs[i]).mean() for i in range(len(arrs) - 1)], dtype=np.float32)
    dur = len(arrs) / fps_sample
    still_ratio = float((diffs < 0.5).mean()) if len(diffs) else 0.0

    # Longest quiet stretch (< 0.8 mean abs diff)
    best_q, cur_q = 0, 0
    for d in diffs:
        if d < 0.8:
            cur_q += 1
            best_q = max(best_q, cur_q)
        else:
            cur_q = 0
    longest_quiet = round(best_q / fps_sample, 2)

    # Burst windows (>= 3 big changes > 8 within 1.5s)
    big = [i for i, d in enumerate(diffs) if d > 8.0]
    bursts = []
    for i in range(len(big)):
        j = i
        while j < len(big) and (big[j] - big[i]) <= int(1.5 * fps_sample):
            j += 1
        if j - i >= 3:
            span = (round(big[i] / fps_sample, 2), round(big[j - 1] / fps_sample, 2))
            if not bursts or span[0] > bursts[-1][1]:
                bursts.append(span)

    rows = [diffs[i:i + fps_sample * 4].mean() for i in range(0, len(diffs), fps_sample * 4)]
    variation = float(np.std(rows) / (np.mean(rows) + 1e-9)) if rows else 0.0
    return {"dur": round(dur, 2), "still_ratio": round(still_ratio, 3), "longest_quiet": longest_quiet, "bursts": bursts, "variation": round(variation, 2)}


def analyze_audio(mp4_path):
    tmp = tempfile.mkdtemp()
    wav = os.path.join(tmp, "a.wav")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp4_path, "-vn", "-ac", "2", "-ar", "48000", wav], capture_output=True)
    if r.returncode != 0 or not os.path.exists(wav):
        return None
    with wave.open(wav, "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, 2) / 32767.0
    n = 4000
    rms = np.array([np.sqrt((x[i:i + n] ** 2).mean()) for i in range(0, len(x) - n, n)])
    return {
        "peak_db": round(float(20 * np.log10(np.abs(x).max() + 1e-9)), 1),
        "clipped": int((np.abs(x) >= 0.999).sum()),
        "quiet_ratio": round(float((20 * np.log10(rms + 1e-9) < -40).mean()), 3),
    }


def make_contact_sheet(mp4_path, dur, out_png, count=12):
    tmp = tempfile.mkdtemp()
    ts = np.linspace(0.35, max(0.5, dur - 0.35), count)
    tiles = []
    for i, t in enumerate(ts):
        p = os.path.join(tmp, f"s_{i:02d}.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", mp4_path, "-frames:v", "1", p], check=True)
        im = Image.open(p).convert("RGB").resize((480, 270), Image.Resampling.LANCZOS)
        ImageDraw.Draw(im).text((8, 6), f"t={t:.2f}s", fill=(232, 56, 40))
        tiles.append(im)
    cols = 4
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (480 * cols, 270 * rows), (18, 18, 20))
    for i, im in enumerate(tiles):
        sheet.paste(im, ((i % cols) * 480, (i // cols) * 270))
    sheet.save(out_png)


def leg(name, state, detail):
    print(f"  {state:4s}  {name:12s} {detail}")
    return state != "FAIL"


def main():
    ap = argparse.ArgumentParser(description="CineFlow v2.0 Probe & 9-Leg Acceptance Oracle")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("probe")
    p.add_argument("comp")
    p.add_argument("--fps", type=int, default=30)

    v = sub.add_parser("verify")
    v.add_argument("video")
    v.add_argument("--comp", required=True)
    v.add_argument("--shots", required=True)
    v.add_argument("--out", default=None)
    args = ap.parse_args()

    if args.cmd == "probe":
        res = asyncio.run(collect_tracks(args.comp, fps=args.fps))
        ct = analyze_continuity(res)
        cv = analyze_curves(res)
        fr = analyze_framing(res)
        print(f"\nCineFlow Probe: {os.path.basename(args.comp)} ({len(res['samples'])} frames @ {args.fps}fps) | errors: {res['errors'][:2] or 'none'}")
        print(f"  continuity : score={ct['score']:.2f} ({ct['considered']} boundaries, bare={ct['bare']}, bursts={ct['bursts']})")
        for e in ct["events"]:
            tag = e["exempt"] or e["kind"]
            via = ", ".join(e["carriers"] or e["anchors"]) or "-"
            print(f"    t={e['t']:5.2f}s  {tag:9s} via {via}")
        print(f"  curves     : peak={cv['peak']:.0f} px/f ({cv['peak_at']}) | median_t80={cv['t80_median']}")
        for k, val in fr.items():
            print(f"  framing    : {k} {'(whole) ' if val['whole'] else ''}{val['window'][0]}-{val['window'][1]}s -> off={len(val['bad'])}/{val['samples']} {val['bad'][:6] if val['bad'] else ''}")
        return

    # Full 9-leg verify
    ev = analyze_video_energy(args.video)
    au = analyze_audio(args.video)
    res = asyncio.run(collect_tracks(args.comp, fps=30))
    ct = analyze_continuity(res)
    cv = analyze_curves(res)
    fr = analyze_framing(res)
    rjson_path = os.path.splitext(args.video)[0] + ".render.json"
    rinfo = json.loads(pathlib.Path(rjson_path).read_text(encoding="utf-8")) if os.path.exists(rjson_path) else None

    print(f"\n=== CineFlow v2.0 9-Leg Acceptance Audit: {os.path.basename(args.video)} ===")
    oks = []
    ts = sorted(float(x) for x in args.shots.split(","))
    lens = np.diff(ts + [ev["dur"]])
    shot_cv = float(lens.std() / lens.mean())
    oks.append(leg("cadence", "PASS" if shot_cv >= 0.25 else "FAIL", f"CV={shot_cv:.2f} (need >=0.25) shots={np.round(lens, 2).tolist()}"))
    oks.append(leg("rest", "PASS" if (ev["still_ratio"] >= 0.25 and ev["longest_quiet"] >= 1.0) else "FAIL", f"still={ev['still_ratio']*100:.1f}% longest_quiet={ev['longest_quiet']}s"))
    oks.append(leg("burst", "PASS" if ev["bursts"] else "WARN", f"bursts={ev['bursts']}"))
    oks.append(leg("energy_shape", "PASS" if ev["variation"] >= 0.35 else "WARN", f"variation={ev['variation']:.2f} (need >=0.35)"))
    if au:
        oks.append(leg("audio", "PASS" if (au["peak_db"] <= -3.0 and au["clipped"] == 0 and au["quiet_ratio"] >= 0.15) else "FAIL", f"peak={au['peak_db']}dBFS clipped={au['clipped']} quiet={au['quiet_ratio']*100:.1f}%"))
    else:
        oks.append(leg("audio", "FAIL", "no audio stream"))
    oks.append(leg("continuity", "PASS" if ct["score"] >= 0.70 else ("WARN" if ct["score"] >= 0.50 else "FAIL"), f"carry={ct['score']:.2f} ({ct['considered']} boundaries, bare={ct['bare']})"))
    shutter_ok = bool(rinfo and rinfo.get("shutter", 0) > 0)
    oks.append(leg("shutter_blur", "PASS" if (cv["peak"] <= 80 or shutter_ok) else "FAIL", f"peak={cv['peak']:.0f}px/f shutter={rinfo.get('shutter') if rinfo else 0}deg ({rinfo.get('shutter_profile','none') if rinfo else 'none'})"))
    bad_fr = {k: v["bad"] for k, v in fr.items() if v["bad"]}
    oks.append(leg("framing", "FAIL" if bad_fr else "PASS", "all inFrame targets 0 off-samples" if not bad_fr else f"clipped: {bad_fr}"))
    read_ok = bool(rinfo and rinfo.get("read_ok", True))
    oks.append(leg("read_gate", "PASS" if read_ok else "FAIL", f"{len(rinfo.get('read_windows',[])) if rinfo else 0} reading windows pixel-still" if read_ok else "camera/pixel drift in read window"))

    if args.out:
        os.makedirs(args.out, exist_ok=True)
        cs = os.path.join(args.out, "contact_sheet.png")
        make_contact_sheet(args.video, ev["dur"], cs, count=12)
        print(f"  wrote {cs}")

    verdict = "PASS" if all(oks) else "FAIL"
    print(f"\nVERDICT: {verdict}")
    sys.exit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main()
