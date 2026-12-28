#!/usr/bin/env python3
"""
init_cineflow.py — Scaffold a new CineFlow v2.0 standalone HTML continuous-take project
and optionally prepare 3:2 real photos + luminance mosaic block data (12x8 / 24x16 / 48x32 / 96x64).

Usage:
  python init_cineflow.py <project_dir> --palette studio-ceramic
  python init_cineflow.py <project_dir> --mosaic path/to/hero.jpg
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


def main():
    ap = argparse.ArgumentParser(description="Scaffold CineFlow v2.0 project")
    ap.add_argument("project_dir")
    ap.add_argument("--mosaic", default=None, help="Hero image path to build 12x8/24x16/48x32/96x64 mosaic assets")
    args = ap.parse_args()

    proj = pathlib.Path(args.project_dir)
    (proj / "photos").mkdir(parents=True, exist_ok=True)
    (proj / "audit").mkdir(parents=True, exist_ok=True)
    shutil.copy2(SKILL_ROOT / "engine" / "cineflow.js", proj / "cineflow.js")
    studio_py = SKILL_ROOT / "scripts" / "cineflow_studio.py"
    bat = proj / "打开CineFlow工作台.bat"
    bat.write_text(f'@echo off\r\nchcp 65001 >nul\r\ncd /d "%~dp0"\r\npython "{studio_py}" "."\r\npause\r\n', encoding="utf-8")
    print(f"Scaffolded CineFlow v2.0 project at {proj} (copied cineflow.js + 打开CineFlow工作台.bat)")
    if args.mosaic:
        build_mosaic_assets(args.mosaic, proj / "photos")


if __name__ == "__main__":
    main()
