"""Portable logo and WeChat article-header animation renderer (Python 3.10+)."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageOps

from effects import NAMES, render


def read_image(path):
    with Image.open(path) as im:
        if getattr(im, "is_animated", False):
            raise ValueError("Use a still source or explicitly choose a frame from the animation.")
        return ImageOps.exif_transpose(im).convert("RGBA")


def layout(args):
    src = read_image(args.input)
    if args.canvas:
        w, h = map(int, args.canvas.lower().split("x"))
    else:
        w = args.width or min(src.width, 1080)
        h = round(src.height * w / src.width)
    if min(w, h) < 16 or w*h > 2_500_000:
        raise ValueError("Choose a canvas of at least 16 px per side and up to 2.5 MP.")
    fit = ((w, h) if not args.canvas else
           (round(w*(1-args.padding/50)), round(h*(1-args.padding/50))))
    src = (ImageOps.contain(src, fit, Image.Resampling.LANCZOS) if args.canvas else
           src.resize(fit, Image.Resampling.LANCZOS))
    x, y = (w-src.width)//2, (h-src.height)//2

    if args.plate:
        plate = read_image(args.plate)
        if abs(plate.width*h - plate.height*w) > max(plate.width, plate.height):
            raise ValueError("The background plate must have the canvas aspect ratio.")
        if plate.getextrema()[3][0] < 255:
            raise ValueError("Use a fully opaque background plate.")
        base = plate.convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
    elif args.background:
        base = Image.new("RGB", (w, h), ImageColor.getrgb(args.background))
    elif src.getextrema()[3][0] < 255:
        rgba = np.asarray(src)
        solid = rgba[rgba[:, :, 3] >= 128, :3]
        if not len(solid):
            raise ValueError("No visible logo. Check the alpha channel.")
        shade = "#113051" if np.median(solid) > 199 else "white"
        base = Image.new("RGB", (w, h), shade)
    else:
        # Infer an empty background from the two outer bands, retaining a
        # horizontal gradient while excluding central lettering and shadows.
        rgb = np.asarray(src)[:, :, :3]
        band = max(1, src.height//10)
        edges = np.vstack((rgb[:band], rgb[-band:]))
        if args.canvas:
            base = Image.new("RGB", (w, h), tuple(map(int, np.median(edges, axis=(0, 1)))))
        else:
            stripe = np.median(edges, axis=0, keepdims=True).astype("uint8")
            strip = Image.fromarray(stripe).resize((max(1, w//12), 1), Image.Resampling.BOX)
            base = strip.resize((w, h), Image.Resampling.BILINEAR)
    art = base.copy()
    art.paste(src, (x, y), src.getchannel("A"))
    if art.tobytes() == base.tobytes():
        raise ValueError("Artwork matches the background. Try --background with a contrasting color.")
    return art, base


def openness(t, profile):
    # The header timeline starts and ends on the readable logo itself.
    if profile == "header":
        return min(1., max(0., (.24-t)/.17, (t-.26)/.37))
    return min(1., max(0., min((t-.02)/.40, (.98-t)/.20)))


def stamp(key, art, base, args, t):
    p = openness(t, args.profile)
    if p == 1:
        return art
    if p == 0:
        return base
    return render(key, art, base, p, args.accent)


def palette_for(key, art, base, args, count):
    # Stable shared colors across frames; deliberately weight the final logo.
    frames = [art, art, base] + [render(key, art, base, p, args.accent) for p in (.22, .5, .78)]
    sample = np.vstack([np.asarray(f) for f in frames])
    palette = Image.fromarray(sample).quantize(count, method=Image.Quantize.MEDIANCUT)
    # Pillow's palette lookup bins close RGB values together. Restore dominant
    # flat colors *after* lookup, so pure white stays seamless on white pages.
    colors = palette.getpalette()
    swatches = sorted(art.getcolors(65536) or [], reverse=True)[:16]
    locked = set()
    for area, rgb in swatches:
        if area < art.width*art.height*.01:
            break
        probe = Image.new("RGB", (1, 1), rgb)
        slot = probe.quantize(palette=palette, dither=Image.Dither.NONE).getpixel((0, 0))
        if slot not in locked:
            colors[slot*3:slot*3+3] = rgb
            locked.add(slot)
    return palette, colors


def inspect_gif(encoded, art, duration, profile):
    with Image.open(BytesIO(encoded)) as gif:
        if gif.size != art.size or gif.info.get("loop") != 0 or gif.n_frames < 2:
            raise ValueError("Invalid size, loop flag or still-only GIF.")
        elapsed = 0
        first = gif.convert("RGB")
        for i in range(gif.n_frames):
            gif.seek(i)
            delay = gif.info.get("duration", 0)
            if delay < 20:
                raise ValueError(f"Short GIF delay at frame {i}.")
            if elapsed <= duration*.70 < elapsed+delay:
                hold = gif.convert("RGB")
            elapsed += delay
        if elapsed != duration or gif.convert("RGB").tobytes() != first.tobytes():
            raise ValueError("GIF duration or loop seam differs from target.")
        if profile == "header" and first.tobytes() != hold.tobytes():
            raise ValueError("The first frame must show the complete header.")
        diff = np.abs(np.asarray(hold, dtype=float) - np.asarray(art))
        return {"frames": gif.n_frames, "duration_ms": elapsed, "hold_mae": round(float(diff.mean()), 2)}


def encode_gif(key, art, base, args, fps, colors):
    palette, corrected = palette_for(key, art, base, args, colors)
    def index(img):
        result = img.quantize(palette=palette, dither=Image.Dither.NONE)
        result.putpalette(corrected)
        return result

    full, blank = index(art), index(base)
    frames, delays = [], []
    step = 1000//fps
    for ms in range(0, args.duration, step):
        delay = min(step, args.duration-ms)
        if delay < 20:
            delays[-1] += delay
            break
        # At 10 fps the final sample of a short clip can precede the end
        # hold. Keep the actual final frame identical to the opening frame.
        last = ms+step+20 > args.duration
        img = stamp(key, art, base, args, 1.0 if last else ms/args.duration)
        frame = full if img is art else blank if img is base else index(img)
        if frames and frame is frames[-1]:
            delays[-1] += delay
        else:
            frames.append(frame)
            delays.append(delay)
    buf = BytesIO()
    frames[0].save(buf, "GIF", save_all=True, append_images=frames[1:], duration=delays,
                   loop=0, disposal=1, optimize=True)
    data = buf.getvalue()
    return data, inspect_gif(data, art, args.duration, args.profile)


def save_gif(folder, key, art, base, args):
    # Cap the number of attempts and never change the canvas or the duration.
    attempts = [(args.fps, 256), (args.fps, 128)]
    if not args.fixed_fps:
        attempts += [(fps, colors) for fps, colors in [(25, 128), (20, 128), (20, 96), (20, 64), (10, 96)]
                     if fps < args.fps]
    attempts.append((attempts[-1][0], 64))
    best = None
    for fps, colors in attempts:
        data, info = encode_gif(key, art, base, args, fps, colors)
        if best is None or len(data) < len(best[0]):
            best = data, dict(info, sample_fps=fps, palette_limit=colors)
        if not args.limit or len(data) <= args.limit:
            break
    data, info = best
    ok = not args.limit or len(data) <= args.limit
    filename = key + (".gif" if ok else "-over-budget.gif")
    (folder/filename).write_bytes(data)
    return dict(info, file=filename, bytes=len(data), within_budget=ok)


def find_encoder():
    path = shutil.which("ffmpeg")
    if path and subprocess.run([path, "-version"], capture_output=True).returncode == 0:
        return path
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        return None


def save_video(folder, key, art, base, args, encoder):
    w, h = art.size
    path = folder/f"{key}.mp4"
    cmd = [encoder, "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{w+w%2}x{h+h%2}", "-r", "60", "-i", "-", "-an", "-c:v", "libx264",
           "-crf", "14", "-vf", "scale=out_color_matrix=bt709,format=yuv420p",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1",
           "-movflags", "+faststart", str(path)]
    count = round(args.duration*60/1000)
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for i in range(count):
            frame = stamp(key, art, base, args, i/count)
            if w%2 or h%2:
                frame = np.pad(np.asarray(frame), ((0, h%2), (0, w%2), (0, 0)), mode="edge")
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("FFmpeg could not encode H.264.")
    return dict(file=path.name, bytes=path.stat().st_size, fps=60, frames=count,
                size=[w+w%2, h+h%2])


def preview(folder, keys, art, base, args):
    tw = min(375, art.width)
    th = max(1, round(tw*art.height/art.width))
    sheet = Image.new("RGB", (3*tw+32, (th+28)*len(keys)+8), "#edf1f6")
    pen = ImageDraw.Draw(sheet)
    for row, key in enumerate(keys):
        y = 8+(th+28)*row
        for col, p in enumerate((.34, .61, 1.)):
            x = 8+(tw+8)*col
            f = art if p == 1 else render(key, art, base, p, args.accent)
            sheet.paste(f.resize((tw, th), Image.Resampling.LANCZOS), (x, y+18))
            pen.text((x, y), f"{row+1:02} / {key} / {round(p*100)}%", fill="#20344d")
    sheet.save(folder/"preview.png")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", nargs="?", type=Path, help="Static PNG, JPG or WebP")
    cli.add_argument("--list", action="store_true", help="List the built-in presets")
    cli.add_argument("--out", type=Path, default=Path("motion-output"), help="Empty output directory")
    cli.add_argument("--styles", nargs="+", choices=[*NAMES, "all"], default=["sweep"])
    cli.add_argument("--profile", choices=["header", "logo"], default="header")
    size = cli.add_mutually_exclusive_group()
    size.add_argument("--width", type=int, help="Retain the aspect ratio")
    size.add_argument("--canvas", help="Fit inside WIDTHxHEIGHT, without cropping")
    cli.add_argument("--padding", type=float, default=8., help="Per-side padding %% for --canvas")
    backdrop = cli.add_mutually_exclusive_group()
    backdrop.add_argument("--background", help="Opaque color, e.g. #ffffff")
    backdrop.add_argument("--plate", type=Path, help="Clean background image matching the canvas")
    cli.add_argument("--accent", default="#38beed", type=ImageColor.getrgb)
    cli.add_argument("--seconds", type=float, default=4.5)
    cli.add_argument("--fps", type=int, choices=(10, 20, 25, 50))
    cli.add_argument("--fixed-fps", action="store_true", help="Do not lower the GIF sample rate")
    cli.add_argument("--max-mb", type=float, help="Per GIF, decimal MB. 0 disables the size target")
    cli.add_argument("--mp4", action="store_true", help="Also render 60 fps H.264 via FFmpeg")
    cli.add_argument("--zip", action="store_true", help="Write delivery.zip when every GIF meets the budget")
    cli.add_argument("--preview-only", action="store_true", help="Only write still.png and preview.png")
    args = cli.parse_args()
    if args.list:
        for key, name in NAMES.items():
            print(key, name)
        return 0
    if not args.input or not args.input.is_file():
        cli.error("Supply a local still image.")
    if args.width is not None and args.width <= 0:
        cli.error("--width must be positive.")
    if not 0 <= args.padding < 45 or not 2 <= args.seconds <= 12:
        cli.error("Use padding from 0 to below 45 percent, and a duration of 2–12 seconds.")
    if len(args.accent) != 3 or (args.background and len(ImageColor.getrgb(args.background)) != 3):
        cli.error("Supply opaque RGB colors.")
    if args.max_mb is None:
        args.max_mb = 2 if args.profile == "header" else 0
    if args.max_mb < 0:
        cli.error("--max-mb cannot be negative.")
    args.limit = round(args.max_mb*1_000_000)
    args.fps = args.fps or (25 if args.profile == "header" else 50)
    args.duration = round(args.seconds*100)*10
    if args.out.exists() and (not args.out.is_dir() or any(args.out.iterdir())):
        cli.error("Choose an empty or new --out folder to keep previous exports.")
    art, base = layout(args)
    keys = list(NAMES) if "all" in args.styles else list(dict.fromkeys(args.styles))
    args.out.mkdir(parents=True, exist_ok=True)
    art.save(args.out/"still.png")
    preview(args.out, keys, art, base, args)
    if args.preview_only:
        return 0
    report = dict(profile=args.profile, size=art.size, max_gif_bytes=args.limit, styles=[])
    for key in keys:
        gif = save_gif(args.out, key, art, base, args)
        report["styles"].append(dict(id=key, name=NAMES[key], gif=gif))
        print(f"{gif['file']}  {gif['bytes']/1e6:.3f} MB  {gif['sample_fps']} fps", flush=True)
    def write_report():
        (args.out/"report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    write_report()
    if args.mp4:
        encoder = find_encoder()
        if not encoder:
            cli.error("GIFs saved. Install FFmpeg with libx264 or pip install imageio-ffmpeg for MP4.")
        for entry in report["styles"]:
            entry["video"] = save_video(args.out, entry["id"], art, base, args, encoder)
            write_report()
    if any(not entry["gif"]["within_budget"] for entry in report["styles"]):
        print("Some GIFs exceed the requested budget. See report.json.", file=sys.stderr)
        return 2
    if args.zip:
        files = ["still.png", "preview.png", "report.json"]
        for entry in report["styles"]:
            files.extend(entry[k]["file"] for k in ("gif", "video") if k in entry)
        with zipfile.ZipFile(args.out/"delivery.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for name in files:
                archive.write(args.out/name, name)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, RuntimeError) as exc:
        sys.exit(str(exc))
