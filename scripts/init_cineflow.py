#!/usr/bin/env python3
"""
init_cineflow.py — Scaffold a CineFlow v5.6 standalone HTML continuous-take project.
Defaults to Route A1/A2/A3 (Unified World Director Camera + 2.5D Pinhole Parallax + Interactive & Kinetic Text + Pure-Math 3D Primitives & 3D UI Stage, CPU-friendly & 3D-ready);
copies `cineflow.js` + `cineflow-director.js` + `cineflow-vectors.js` + `cineflow-layouts.js`, stubs `music_grid.js` / `user_assets.js` / `track_anchors.js`,
supports 16:9 / 9:16, live-action video inserts, and optional Blender 3D (`--with-3d`).

Usage:
  python init_cineflow.py <project_dir> --palette obsidian-optics --aspect 16:9
  python init_cineflow.py <project_dir> --palette aurora-launch --aspect 16:9
  python init_cineflow.py <project_dir> --palette studio-ceramic --aspect 9:16 --with-3d
"""
import argparse, json, pathlib, shutil

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent


def write_default_blender_plan(proj, palette, aspect):
    plan = {
        "palette": palette,
        "aspect": aspect,
        "notes": "Optional CineFlow v4.0 GPU 3D Bake Plan. Run --lookdev first, then --quality draft / studio.",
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
        "version": "5.6",
        "aspect": aspect,
        "width": w,
        "height": h,
        "palette": palette,
        "bgmMode": "pure",
        "mood": "none",
        "tempoScale": 1.0,
        "readHoldExtraSec": 0.0,
        "lines": [
            {"id": "hook", "title": "光穿过结构", "sub": "CONTINUOUS TAKE · CHAPTER 01"},
            {"id": "turn", "title": "所有复杂，归于秩序", "sub": "INFINITE EDITORIAL CANVAS"},
            {"id": "seal", "title": "一镜成形", "sub": "CINEFLOW v5.6"},
        ],
    }
    cfg_json = proj / "project_config.json"
    cfg_js = proj / "project_config.js"
    if not cfg_json.exists():
        cfg_json.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not cfg_js.exists():
        cfg_js.write_text("window.CF_CONFIG = " + json.dumps(cfg, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description="Scaffold CineFlow v5.6 project (Unified 3D-Ready Director + Vector Morph + 3D UI Launch Stage)")
    ap.add_argument("project_dir")
    ap.add_argument("--palette", default="obsidian-optics", help="Default palette")
    ap.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"], help="Canvas aspect ratio (16:9 or 9:16)")
    ap.add_argument("--concept", action="store_true", help="Backward-compatible flag for editorial concept project")
    ap.add_argument("--with-3d", action="store_true", help="Also generate optional blender/bake_plan.json for GPU 3D shots")
    args = ap.parse_args()

    proj = pathlib.Path(args.project_dir)
    (proj / "photos").mkdir(parents=True, exist_ok=True)
    (proj / "assets").mkdir(parents=True, exist_ok=True)
    (proj / "blender").mkdir(parents=True, exist_ok=True)
    (proj / "audit").mkdir(parents=True, exist_ok=True)
    shutil.copy2(SKILL_ROOT / "engine" / "cineflow.js", proj / "cineflow.js")
    director_src = SKILL_ROOT / "engine" / "cineflow-director.js"
    if director_src.exists():
        shutil.copy2(director_src, proj / "cineflow-director.js")
    vectors_src = SKILL_ROOT / "engine" / "cineflow-vectors.js"
    if vectors_src.exists():
        shutil.copy2(vectors_src, proj / "cineflow-vectors.js")
    layouts_src = SKILL_ROOT / "engine" / "cineflow-layouts.js"
    if layouts_src.exists():
        shutil.copy2(layouts_src, proj / "cineflow-layouts.js")

    for rel, content in [
        ("blender/blender_assets.js", "window.CF_BLENDER = {};\n"),
        ("assets/user_assets.js", "window.CF_ASSETS = {};\n"),
        ("assets/track_anchors.js", "window.CF_TRACKS = {};\n"),
        ("music_grid.js", "window.CF_MUSIC = null;\n"),
    ]:
        p = proj / rel
        if not p.exists():
            p.write_text(content, encoding="utf-8")

    write_default_project_config(proj, args.palette, args.aspect)
    if args.with_3d:
        write_default_blender_plan(proj, args.palette, args.aspect)

    studio_py = SKILL_ROOT / "scripts" / "cineflow_studio.py"
    bat = proj / "打开CineFlow工作台.bat"
    bat.write_text(f'@echo off\r\nchcp 65001 >nul\r\ncd /d "%~dp0"\r\npython "{studio_py}" "."\r\npause\r\n', encoding="utf-8")
    print(f"Scaffolded CineFlow v5.6 project at {proj} ({args.aspect}, palette={args.palette}, 3d={args.with_3d})")


if __name__ == "__main__":
    main()
