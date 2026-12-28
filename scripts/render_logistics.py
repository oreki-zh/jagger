"""Render the independent 物流研究 gallery, using the source already in site/."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

import cv2
import numpy as np
from PIL import Image

from logistics_styles import SOURCE, H, W, STILL, STYLES, frame_at
from core.gif_builder import GIFBuilder

OUT = SOURCE.parent
SECONDS, FPS, GIF_FPS = 4.5, 60, 50
VERSION = "routes-v2"
SERIES = [
    dict(id="light", number="VOL. 01", name="光影与字形", en="Light and type"),
    dict(id="journey", number="VOL. 02", name="运输与流转", en="In transit"),
]


def video(key, path):
    command = [
        "ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo",
        "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-an", "-c:v", "libx264", "-threads", "3", "-crf", "12",
        # Explicit conversion and metadata keep the deep blue consistent with
        # the PNG, rather than leaving the matrix up to resolution heuristics.
        "-vf", "scale=out_color_matrix=bt709,format=yuv420p",
        "-color_primaries", "bt709", "-colorspace", "bt709", "-color_trc", "iec61966-2-1",
        "-color_range", "tv", "-movflags", "+faststart", str(path),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
        for i in range(round(SECONDS*FPS)):
            proc.stdin.write(frame_at(key, i/FPS).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise subprocess.CalledProcessError(proc.returncode, command)


def gif(key, path):
    # Sample at 20 ms intervals, not by dropping frames from the MP4.
    builder = GIFBuilder(W, H, GIF_FPS)
    for i in range(round(SECONDS*GIF_FPS)):
        builder.add_frame(frame_at(key, i/GIF_FPS))
    # Keep a single palette throughout the loop. Include extra samples from
    # the band of lettering, so the blue gradient doesn't crowd out the gold.
    samples = np.vstack([builder.frames[i] for i in (0, 26, 43, 61, 75, 87, 104)] +
                        [builder.frames[i][64:125] for i in range(16, 100, 5)])
    palette = Image.fromarray(samples).quantize(256, method=Image.Quantize.MEDIANCUT)
    frames = [Image.fromarray(frame).quantize(palette=palette, dither=Image.Dither.NONE)
              for frame in builder.frames]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=1000//GIF_FPS,
                   loop=0, disposal=1, optimize=True)


def render(style):
    cv2.setNumThreads(1)
    key = style["id"]
    print(f"Rendering {key}", flush=True)
    video(key, OUT/f"{key}.mp4")
    gif(key, OUT/f"{key}.gif")
    poster = frame_at(key, round(style["posterTime"]*FPS)/FPS)
    Image.fromarray(poster).save(OUT/f"{key}-poster.png", optimize=True)
    print(f"Finished {key}", flush=True)


def package():
    digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    version = f"{digest[:12]}-{VERSION}"
    archive = OUT/"motion-collection.zip"
    Image.fromarray(STILL).save(OUT/"still.png", optimize=True)
    manifest = dict(original="logistics/original.png", still="logistics/still.png",
                    archive=f"logistics/{archive.name}", sha256=digest, renderVersion=VERSION,
                    assetVersion=version, archiveVersion=version, duration=SECONDS,
                    masterFps=FPS, gifFps=GIF_FPS, series=SERIES, styles=[])
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.write(OUT/"still.png", "logistics.png")
        for index, style in enumerate(STYLES):
            key = style["id"]
            sizes = {}
            for ext in ["mp4", "gif"]:
                path = OUT/f"{key}.{ext}"
                sizes[ext] = path.stat().st_size
                bundle.write(path, f"{style['number']}-{style['name']}.{ext}")
            manifest["styles"].append(dict(
                **style, series=SERIES[index//10]["id"], duration=SECONDS, fps=FPS, width=W, height=H,
                video=f"logistics/{key}.mp4", gif=f"logistics/{key}.gif",
                poster=f"logistics/{key}-poster.png", sizes=sizes))
    (OUT/"manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n")
    (OUT/"manifest.js").write_text("window.MOTION_COLLECTION = " +
                                   json.dumps(manifest, ensure_ascii=False) + ";\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=2, help="Parallel encoders")
    parser.add_argument("--contact", type=Path, help="Preview keyframes only, outside the site")
    args = parser.parse_args()
    if args.contact:
        args.contact.mkdir(parents=True, exist_ok=True)
        for style in STYLES:
            frames = [frame_at(style["id"], t) for t in (.38, .77, 1.16, 1.55, 2.20, 4.03)]
            sheet = np.vstack([np.hstack(frames[i:i+2]) for i in (0, 2, 4)])
            Image.fromarray(sheet).save(args.contact/f"{style['id']}.png")
        return
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(render, STYLES))
    package()


if __name__ == "__main__":
    main()
