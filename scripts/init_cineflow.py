#!/usr/bin/env python3
"""
init_cineflow.py — Scaffold a CineFlow v2.1 standalone HTML + Blender 3D continuous-take project.
Supports both 16:9 horizontal and 9:16 vertical aspect ratios, pure-text concept mode (zero photos),
optional user photos/videos, and live-editable `project_config.json` for CineFlow Studio.

Usage:
  python init_cineflow.py <project_dir> --palette obsidian-optics --aspect 16:9 --concept
  python init_cineflow.py <project_dir> --palette studio-ceramic --aspect 9:16 --concept
"""
import argparse, json, os, pathlib, shutil
import numpy as np
from PIL import Image

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent


def build_mosaic_assets(hero_img_path, out_dir):
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    hero = Image.open(hero_img_path).convert("RGB")
    hero.resize((96, 64), Image.Resampling.BOX).save(out_dir / "hero_96.png")
    blocks = {}
    for cols, rows in [(12, 8), (24, 16), (48, 32)]:
        small = hero.resize((cols, rows), Image.Resampling.BOX)
        arr = np.asarray(small, dtype=np.float32) / 255.0
        lum = 0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2]
        lo, hi = float(np.percentile(lum, 2.0)), float(np.percentile(lum, 99.2))
        lum_n = np.clip((lum - lo) / max(hi - lo, 1e-4), 0.0, 1.0)
        blocks[f"{cols}x{rows}"] = {"cols": cols, "rows": rows, "v": [int(round(v * 255)) for v in lum_n.flatten()]}
    (out_dir / "hero.blocks.js").write_text("window.CF_MOSAIC = " + json.dumps(blocks, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"wrote hero_96.png + hero.blocks.js into {out_dir}")


def write_default_blender_plan(proj, palette, aspect):
    plan = {
        "palette": palette,
        "aspect": aspect,
        "notes": "CineFlow v2.1 Blender 3D Optical Bake Plan. Run --lookdev first for Gate 2 sign-off, then --quality draft / studio.",
        "shots": [
            {"id": "hero_prism", "preset": "prism_refract", "frames": 60, "fps": 30, "transparent": True},
            {"id": "portal_dive", "preset": "portal_corridor", "frames": 60, "fps": 30, "transparent": True},
            {"id": "hero_seal", "preset": "kinetic_sculpture", "frames": 60, "fps": 30, "transparent": True},
        ],
    }
    plan_path = proj / "blender" / "bake_plan.json"
    if not plan_path.exists():
        plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_default_project_config(proj, palette, aspect):
    w, h = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    cfg = {
        "aspect": aspect,
        "width": w,
        "height": h,
        "palette": palette,
        "mood": "dark" if palette == "obsidian-optics" else "ceramic",
        "tempoScale": 1.0,
        "readHoldExtraSec": 0.0,
        "lines": [
            {"id": "hook", "title": "光穿过结构", "sub": "CONCEPT FILM · CHAPTER 01"},
            {"id": "turn", "title": "所有复杂，归于秩序", "sub": "CONTINUOUS OPTICAL TAKE"},
            {"id": "seal", "title": "一镜成形", "sub": "CINEFLOW v2.1"},
        ],
    }
    cfg_json = proj / "project_config.json"
    cfg_js = proj / "project_config.js"
    if not cfg_json.exists():
        cfg_json.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not cfg_js.exists():
        cfg_js.write_text("window.CF_CONFIG = " + json.dumps(cfg, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Scaffold CineFlow v2.1 project (16:9 / 9:16 + Blender 3D + Studio Config)")
    ap.add_argument("project_dir")
    ap.add_argument("--palette", default="obsidian-optics", help="Default palette")
    ap.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"], help="Canvas aspect ratio (16:9 or 9:16)")
    ap.add_argument("--concept", action="store_true", help="Create default blender/bake_plan.json for pure-text conceptual film")
    ap.add_argument("--mosaic", default=None, help="Optional hero image path to build mosaic assets")
    args = ap.parse_args()

    proj = pathlib.Path(args.project_dir)
    (proj / "photos").mkdir(parents=True, exist_ok=True)
    (proj / "assets").mkdir(parents=True, exist_ok=True)
    (proj / "blender").mkdir(parents=True, exist_ok=True)
    (proj / "audit").mkdir(parents=True, exist_ok=True)
    shutil.copy2(SKILL_ROOT / "engine" / "cineflow.js", proj / "cineflow.js")

    assets_js = proj / "blender" / "blender_assets.js"
    if not assets_js.exists():
        assets_js.write_text("window.CF_BLENDER = {};\n", encoding="utf-8")
    user_assets_js = proj / "assets" / "user_assets.js"
    if not user_assets_js.exists():
        user_assets_js.write_text("window.CF_ASSETS = {};\n", encoding="utf-8")

    write_default_project_config(proj, args.palette, args.aspect)
    if args.concept:
        write_default_blender_plan(proj, args.palette, args.aspect)

    studio_py = SKILL_ROOT / "scripts" / "cineflow_studio.py"
    bat = proj / "打开CineFlow工作台.bat"
    bat.write_text(f'@echo off\r\nchcp 65001 >nul\r\ncd /d "%~dp0"\r\npython "{studio_py}" "."\r\npause\r\n', encoding="utf-8")
    print(f"Scaffolded CineFlow v2.1 project at {proj} ({args.aspect}, palette={args.palette})")
    if args.mosaic:
        build_mosaic_assets(args.mosaic, proj / "photos")


if __name__ == "__main__":
    main()
