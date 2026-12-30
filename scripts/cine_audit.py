#!/usr/bin/env python3
"""
cine_audit.py — CineFlow v5.6 Pre-Render Probe, Reference Video Analyzer & 7-Leg Acceptance Oracle.

Usage:
  python cine_audit.py probe comp.html
  python cine_audit.py verify master_1080p30.mp4 --comp comp.html --music-grid music-grid.json --out audit/
  python cine_audit.py ref reference.mp4 --out ref_analysis/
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
    with tempfile.TemporaryDirectory() as tmp:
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
    # v5.6 Golden Breathing Cadence Ratio (burst / glide / steady reading bands)
    steady_ratio = float((diffs < 1.2).mean()) if len(diffs) else 0.0
    glide_ratio = float(((diffs >= 1.2) & (diffs < 6.5)).mean()) if len(diffs) else 0.0
    burst_ratio = float((diffs >= 6.5).mean()) if len(diffs) else 0.0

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
    cuts = []
    min_gap = max(2, int(round(fps_sample * 0.25)))
    last_c = -min_gap
    for i, d in enumerate(diffs):
        if d > 18.0 and (i - last_c) >= min_gap:
            cuts.append(round(i / fps_sample, 2))
            last_c = i
    return {
        "dur": round(dur, 2), "still_ratio": round(still_ratio, 3),
        "steady_ratio": round(steady_ratio, 3), "glide_ratio": round(glide_ratio, 3), "burst_ratio": round(burst_ratio, 3),
        "longest_quiet": longest_quiet, "bursts": bursts,
        "variation": round(variation, 2), "detected_cuts": cuts,
    }


def analyze_audio(mp4_path):
    with tempfile.TemporaryDirectory() as tmp:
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
    with tempfile.TemporaryDirectory() as tmp:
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
    ap = argparse.ArgumentParser(description="CineFlow v5.6 Probe, Reference Analyzer & 7-Leg Hard-Safety Acceptance Oracle")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("probe")
    p.add_argument("comp")
    p.add_argument("--fps", type=int, default=30)

    r = sub.add_parser("ref", help="Quantitatively dissect a reference promo MP4 (rhythm, still ratio, cuts, audio)")
    r.add_argument("video")
    r.add_argument("--out", default=None, help="Optional directory to save ref_metrics.json & contact_sheet.png")

    v = sub.add_parser("verify")
    v.add_argument("video")
    v.add_argument("--comp", required=True)
    v.add_argument("--shots", default=None, help="Optional comma-separated shot timestamps (auto-read from __cineMeta.shots if omitted)")
    v.add_argument("--music-grid", default=None, help="Optional music-grid.json to evaluate BGM heavy-hit alignment")
    v.add_argument("--out", default=None)
    args = ap.parse_args()

    if args.cmd == "ref":
        ev = analyze_video_energy(args.video)
        au = analyze_audio(args.video)
        rep = {"video": os.path.abspath(args.video), "motion": ev, "audio": au}
        print(f"\n=== CineFlow v5.6 Reference Film Analysis: {os.path.basename(args.video)} ===")
        print(f"  dur={ev['dur']}s | still={ev['still_ratio']*100:.1f}% | longest_quiet={ev['longest_quiet']}s | variation={ev['variation']}")
        print(f"  cadence_bands: burst={ev['burst_ratio']*100:.1f}% / glide={ev['glide_ratio']*100:.1f}% / steady={ev['steady_ratio']*100:.1f}% (golden ref ~12/45/43)")
        print(f"  detected_cuts ({len(ev['detected_cuts'])}): {ev['detected_cuts'][:16]}")
        print(f"  bursts: {ev['bursts']}")
        if au:
            print(f"  audio: peak={au['peak_db']}dBFS | quiet={au['quiet_ratio']*100:.1f}% | clipped={au['clipped']}")
        if args.out:
            os.makedirs(args.out, exist_ok=True)
            pathlib.Path(os.path.join(args.out, "ref_metrics.json")).write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
            make_contact_sheet(args.video, ev["dur"], os.path.join(args.out, "ref_contact_sheet.png"), count=12)
            print(f"  wrote {os.path.join(args.out, 'ref_metrics.json')} + ref_contact_sheet.png")
        return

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

    # CineFlow v4.0 7-Leg Hard-Safety & Continuity Audit
    ev = analyze_video_energy(args.video)
    au = analyze_audio(args.video)
    res = asyncio.run(collect_tracks(args.comp, fps=30))
    ct = analyze_continuity(res)
    cv = analyze_curves(res)
    fr = analyze_framing(res)
    rjson_path = os.path.splitext(args.video)[0] + ".render.json"
    rinfo = json.loads(pathlib.Path(rjson_path).read_text(encoding="utf-8")) if os.path.exists(rjson_path) else None

    print(f"\n=== CineFlow v5.6 7-Leg Hard-Safety & Continuity Audit: {os.path.basename(args.video)} ===")
    oks = []
    # 1. Runtime integrity (0 JS errors, 0 failed seeks)
    err_cnt = len(res["errors"]) + len(res["failed"])
    oks.append(leg("runtime", "PASS" if err_cnt == 0 else "FAIL", "0 JS/seek errors" if err_cnt == 0 else f"errors={res['errors'][:2]} failed={len(res['failed'])}"))

    # 2. Framing (0 clipped targets)
    bad_fr = {k: v["bad"] for k, v in fr.items() if v["bad"]}
    oks.append(leg("framing", "FAIL" if bad_fr else "PASS", "all inFrame targets 0 off-samples" if not bad_fr else f"clipped: {bad_fr}"))

    # 3. Spatial continuity (detects bare PPT swaps when __cineTrack is declared)
    if ct["considered"] == 0:
        oks.append(leg("continuity", "PASS", "continuous world (0 hard-swap boundaries detected)"))
    else:
        c_state = "PASS" if (ct["score"] >= 0.70 and ct["bare"] == 0) else "WARN"
        oks.append(leg("continuity", c_state, f"score={ct['score']:.2f} ({ct['considered']} boundaries, bare={ct['bare']})"))

    # 4. Rhythm cadence & optional BGM hit sync
    raw_shots = args.shots
    if not raw_shots:
        meta_shots = (res.get("meta") or {}).get("shots") or (res.get("meta") or {}).get("beats")
        if isinstance(meta_shots, list) and len(meta_shots) >= 2:
            ts = sorted(float(x) for x in meta_shots)
        else:
            ts = None
    else:
        ts = sorted(float(x) for x in raw_shots.split(",") if x.strip())

    sync_note = ""
    if args.music_grid and ts and os.path.exists(args.music_grid):
        mg = json.loads(pathlib.Path(args.music_grid).read_text(encoding="utf-8-sig"))
        heavy = [float(x) for x in (mg.get("heavy_hits_sec") or [])]
        raw_hits = mg.get("hits") or []
        all_trans = [
            float(h if isinstance(h, (int, float)) else (h.get("sec", h.get("t", 0.0))))
            for h in raw_hits
        ] if raw_hits else heavy
        if heavy:
            aligned_heavy = sum(1 for st in ts if min(abs(st - h) for h in heavy) <= 0.18)
            # Perceptual visual-anticipation transient window: visual launch [-160ms .. +90ms] around audio transient
            aligned_trans = sum(
                1 for st in ts
                if any(-0.16 <= (st - h) <= 0.09 for h in all_trans)
            )
            sync_note = f" | heavy_sync={aligned_heavy}/{len(ts)} transient_anticipation={aligned_trans}/{len(ts)}"

    if ts and len(ts) >= 2:
        lens = np.diff([t for t in ts if t < ev["dur"]] + [ev["dur"]])
        shot_cv = float(lens.std() / (lens.mean() + 1e-9)) if len(lens) > 1 else 0.0
        oks.append(leg("cadence", "PASS" if shot_cv >= 0.18 else "WARN", f"CV={shot_cv:.2f} shots={np.round(lens, 2).tolist()}{sync_note}"))
    else:
        oks.append(leg("cadence", "WARN", "no --shots or __cineMeta.shots provided"))

    # 5. Motion health (anti-frozen-PPT >65%, anti-whiplash burst >38%, golden ~12/45/43 cadence)
    ppt_dead = ev["still_ratio"] > 0.65
    whiplash = ev["burst_ratio"] > 0.38
    m_state = "WARN" if (ppt_dead or whiplash) else "PASS"
    m_flag = " [PPT risk >65%]" if ppt_dead else (" [whiplash burst >38%]" if whiplash else "")
    oks.append(leg(
        "motion", m_state,
        f"still={ev['still_ratio']*100:.1f}% | bands(burst/glide/steady)={ev['burst_ratio']*100:.0f}/{ev['glide_ratio']*100:.0f}/{ev['steady_ratio']*100:.0f}% | var={ev['variation']:.2f} | quiet_max={ev['longest_quiet']}s{m_flag}",
    ))

    # 6. Audio safety (continuous BGM allowed; no forced silence-hole penalty)
    if au:
        oks.append(leg("audio", "PASS" if (au["peak_db"] <= -1.0 and au["clipped"] == 0) else "FAIL", f"peak={au['peak_db']}dBFS clipped={au['clipped']} (quiet={au['quiet_ratio']*100:.1f}%)"))
    else:
        oks.append(leg("audio", "FAIL", "no audio stream"))

    # 7. Rotary shutter smoothness on fast camera/typography motion
    shutter_ok = bool(rinfo and rinfo.get("shutter", 0) > 0)
    oks.append(leg("shutter_blur", "PASS" if (cv["peak"] <= 80 or shutter_ok) else "FAIL", f"peak={cv['peak']:.0f}px/f shutter={rinfo.get('shutter') if rinfo else 0}deg"))

    if args.out:
        os.makedirs(args.out, exist_ok=True)
        cs = os.path.join(args.out, "contact_sheet.png")
        make_contact_sheet(args.video, ev["dur"], cs, count=12)
        print(f"  wrote {cs}")

    verdict = "PASS" if all(oks) else "FAIL"
    print(f"\nVERDICT: {verdict}  (Reminder: visual aesthetics, layout variety & BGM sync MUST be verified by watching the rendered MP4 with audio!)")
    sys.exit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main()
