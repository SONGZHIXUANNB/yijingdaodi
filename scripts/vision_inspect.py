"""Reusable local image/video visual QA inspector using Google GenAI Interactions API.

Usage:
  python vision_inspect.py <image_or_video_path> [...] [--prompt "..."] [--model gemini-helium] [--max-dim 1600] [--video-frames 9]
"""
import argparse
import base64
import io
import math
import os
import subprocess
import sys
import tempfile
import urllib.request
from typing import List, Tuple

from PIL import Image, ImageDraw

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def resolve_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as reg_key:
                val, _ = winreg.QueryValueEx(reg_key, "GEMINI_API_KEY")
                if isinstance(val, str) and val.strip():
                    return val.strip()
        except OSError:
            pass
    raise RuntimeError("GEMINI_API_KEY not found in environment or Windows User registry.")


def ensure_proxy_env() -> None:
    proxies = urllib.request.getproxies()
    for scheme, env_upper, env_lower in (
        ("https", "HTTPS_PROXY", "https_proxy"),
        ("http", "HTTP_PROXY", "http_proxy"),
    ):
        if not os.environ.get(env_upper) and not os.environ.get(env_lower):
            proxy_url = proxies.get(scheme)
            if proxy_url:
                os.environ[env_upper] = proxy_url


def encode_pil_image(im: Image.Image, max_dim: int) -> Tuple[str, str]:
    im = im.convert("RGB")
    w, h = im.size
    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        im = im.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=88, optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii"), "image/jpeg"


def probe_video_duration(path: str) -> float:
    res = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            path,
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode == 0 and res.stdout.strip():
        try:
            return max(0.1, float(res.stdout.strip()))
        except ValueError:
            pass
    res2 = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            path,
        ],
        capture_output=True,
        text=True,
    )
    if res2.returncode == 0 and res2.stdout.strip():
        return max(0.1, float(res2.stdout.strip()))
    raise RuntimeError(f"Could not determine duration for video: {path}")


def extract_video_contact_sheet(path: str, num_frames: int, tile_w: int = 480) -> Image.Image:
    dur = probe_video_duration(path)
    num_frames = max(1, num_frames)
    cols = min(num_frames, 3 if num_frames <= 9 else 4)
    rows = math.ceil(num_frames / cols)
    tile_h = int(round(tile_w * 9 / 16))
    pad = 6
    canvas = Image.new("RGB", (cols * tile_w + (cols + 1) * pad, rows * tile_h + (rows + 1) * pad), (12, 14, 18))
    draw = ImageDraw.Draw(canvas)

    with tempfile.TemporaryDirectory() as tmp_dir:
        for i in range(num_frames):
            t = (i + 0.5) * dur / num_frames
            t = min(max(0.0, t), max(0.0, dur - 0.05))
            out_jpg = os.path.join(tmp_dir, f"f_{i:02d}.jpg")
            cmd = [
                "ffmpeg", "-y", "-loglevel", "error",
                "-ss", f"{t:.3f}", "-i", path,
                "-frames:v", "1",
                "-vf", f"scale={tile_w}:{tile_h}:force_original_aspect_ratio=decrease,pad={tile_w}:{tile_h}:(ow-iw)/2:(oh-ih)/2",
                out_jpg,
            ]
            subprocess.run(cmd, check=True)
            with Image.open(out_jpg) as frame_im:
                tile = frame_im.convert("RGB")
            r, c = divmod(i, cols)
            x = pad + c * (tile_w + pad)
            y = pad + r * (tile_h + pad)
            canvas.paste(tile, (x, y))
            draw.rectangle([x, y, x + 120, y + 20], fill=(0, 0, 0))
            draw.text((x + 6, y + 4), f"#{i+1} t={t:.2f}s", fill=(200, 240, 255))
    return canvas


def load_inputs(paths: List[str], max_dim: int, video_frames: int) -> List[Tuple[str, str]]:
    encoded: List[Tuple[str, str]] = []
    for p in paths:
        if not os.path.exists(p):
            raise FileNotFoundError(f"Input file not found: {p}")
        ext = os.path.splitext(p)[1].lower()
        if ext in VIDEO_EXTS:
            sheet = extract_video_contact_sheet(p, video_frames)
            encoded.append(encode_pil_image(sheet, max_dim))
        elif ext in IMAGE_EXTS:
            with open(p, "rb") as f:
                raw = f.read()
            with Image.open(io.BytesIO(raw)) as im:
                encoded.append(encode_pil_image(im, max_dim))
        else:
            raise ValueError(f"Unsupported file extension '{ext}' for: {p}")
    return encoded


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect local images or videos via Gemini Interactions API.")
    parser.add_argument("inputs", nargs="+", help="Local image path(s) or video path.")
    parser.add_argument(
        "--prompt",
        default="请用中文简要描述画面主体、构图与质感，并指出任何对位偏差、畸变、反字、模糊或明显瑕疵。",
        help="Inspection prompt.",
    )
    parser.add_argument(
        "--model",
        default="gemini-3.5-flash-lite",
        help="Gemini model name (default: gemini-3.5-flash-lite).",
    )
    parser.add_argument("--max-dim", type=int, default=1600, help="Max image dimension before JPEG encoding.")
    parser.add_argument("--video-frames", type=int, default=9, help="Frames to sample when given a video.")
    parser.add_argument("--store", action="store_true", help="Allow server-side interaction storage (default: False).")
    args = parser.parse_args()

    api_key = resolve_api_key()
    ensure_proxy_env()

    from google import genai

    encoded_images = load_inputs(args.inputs, args.max_dim, args.video_frames)
    client = genai.Client(api_key=api_key, http_options={"timeout": 30_000})

    contents = [{"type": "text", "text": args.prompt}]
    for b64_data, mime_type in encoded_images:
        contents.append({"type": "image", "data": b64_data, "mime_type": mime_type})

    fallback_chain = [args.model]
    for cand in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-helium"):
        if cand not in fallback_chain:
            fallback_chain.append(cand)

    last_err = None
    text = ""
    used_model = None
    for model_name in fallback_chain:
        try:
            interaction = client.interactions.create(
                model=model_name,
                input=contents,
                store=bool(args.store),
            )
            text = interaction.output_text or ""
            used_model = model_name
            break
        except Exception as exc:
            last_err = exc
            err_msg = str(exc)
            if "503" in err_msg or "service_unavailable" in err_msg.lower() or "429" in err_msg:
                print(f"[warn] {model_name} unavailable/rate-limited, trying fallback...", file=sys.stderr)
                continue
            raise

    if used_model is None:
        raise RuntimeError(f"All models failed. Last error: {last_err}")
    if not text.strip():
        print("(empty response)", file=sys.stderr)
        return 1
    if used_model != args.model:
        print(f"[info] used fallback model: {used_model}", file=sys.stderr)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
