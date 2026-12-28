"""Validate the rendered banner assets and the exact contents of the download."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

import numpy as np
from PIL import Image, ImageChops

SITE = Path(__file__).resolve().parents[1] / "site"
FOLDER = SITE/"logistics"
metadata = json.loads((FOLDER/"manifest.json").read_text())
javascript = (FOLDER/"manifest.js").read_text().removeprefix("window.MOTION_COLLECTION = ")
assert json.loads(javascript.removesuffix(";\n")) == metadata
original = SITE/metadata["original"]
assert hashlib.sha256(original.read_bytes()).hexdigest() == metadata["sha256"]
source = Image.open(original).convert("RGB")
assert source.size == (938, 188)
assert not ImageChops.difference(source, Image.open(SITE/metadata["still"])).getbbox()
assert len({s["id"] for s in metadata["styles"]}) == len(metadata["styles"]) == 10


def check_gif(path):
    with Image.open(path) as anim:
        assert anim.size == source.size and anim.info["loop"] == 0
        first = anim.convert("RGB")
        assert 100 < anim.n_frames <= 225
        elapsed = 0
        for i in range(anim.n_frames):
            anim.seek(i)
            delay = anim.info["duration"]
            assert delay >= 20 and delay % 20 == 0, (path, delay)
            if elapsed <= 2200 < elapsed+delay:
                assert np.asarray(ImageChops.difference(anim.convert("RGB"), source)).mean() < 3
            elapsed += delay
        assert elapsed == 4500, (path, elapsed)
        assert not ImageChops.difference(first, anim.convert("RGB")).getbbox(), path
        assert ImageChops.difference(first, source).getbbox(), path


def check_video(path):
    stream = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", path,
    ]))["streams"]
    assert len(stream) == 1
    track = stream[0]
    assert (track["width"], track["height"]) == source.size
    assert (track["codec_name"], track["color_space"]) == ("h264", "bt709")
    assert (track["r_frame_rate"], track["nb_frames"], float(track["duration"])) == ("60/1", "270", 4.5)
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", path, "-vf", "select=eq(n\\,0)+eq(n\\,132)+eq(n\\,269)",
        "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-",
    ])
    first, hold, last = np.frombuffer(raw, dtype=np.uint8).reshape(3, 188, 938, 3).astype(float)
    assert np.abs(first-last).mean() < 2, path
    assert np.abs(hold-np.asarray(source)).mean() < 6, path
    assert np.abs(first-hold).mean() > 5, path


posters = set()
with zipfile.ZipFile(SITE/metadata["archive"]) as archive:
    assert len(archive.namelist()) == 21
    assert archive.read("original.png") == original.read_bytes()
    for index, style in enumerate(metadata["styles"], 1):
        assert style["number"] == f"{index:02d}"
        poster = SITE/style["poster"]
        assert Image.open(poster).size == source.size
        posters.add(hashlib.sha256(poster.read_bytes()).hexdigest())
        for kind, fmt in [("video", "mp4"), ("gif", "gif")]:
            path = SITE/style[kind]
            assert style["sizes"][fmt] == path.stat().st_size
            assert archive.read(f"{index:02d}-{style['name']}.{fmt}") == path.read_bytes()
        check_video(SITE/style["video"])
        check_gif(SITE/style["gif"])
        print(f"Verified {style['name']}", flush=True)
assert len(posters) == 10
print("Verified all ten loops, source, posters, durations and archive.")
