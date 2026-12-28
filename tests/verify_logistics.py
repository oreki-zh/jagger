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
COUNT = 20
SPECK = np.s_[82:85, 153:156]
metadata = json.loads((FOLDER/"manifest.json").read_text())
javascript = (FOLDER/"manifest.js").read_text().removeprefix("window.MOTION_COLLECTION = ")
assert json.loads(javascript.removesuffix(";\n")) == metadata
original = SITE/metadata["original"]
assert hashlib.sha256(original.read_bytes()).hexdigest() == metadata["sha256"]
version = f"{metadata['sha256'][:12]}-{metadata['renderVersion']}"
assert metadata["assetVersion"] == metadata["archiveVersion"] == version
assert (metadata["duration"], metadata["masterFps"], metadata["gifFps"]) == (4.5, 60, 50)
assert len({s["id"] for s in metadata["styles"]}) == len(metadata["styles"]) == COUNT

# The only intentional difference from the upload is the 3 × 3 spot left of 研.
still = SITE/metadata["still"]
source = Image.open(still).convert("RGB")
assert source.size == (938, 188)
reference = np.asarray(source).astype(float)
uploaded = np.asarray(Image.open(original).convert("RGB"))
assert uploaded[83, 154, 0] == 65 and reference[SPECK][:, :, 0].max() <= 8
changed = np.any(reference != uploaded, axis=2)
changed[SPECK] = False
assert not changed.any(), "Pixels outside the speck changed"


def check_hold(frame, path, tolerance):
    # In this blue area, even a compressed copy of the speck has a red peak
    # above 50. Allow small GIF palette and H.264 chroma errors in clean frames.
    red = frame[SPECK][:, :, 0].max()
    assert red <= 20, (path, "speck left of 研", red)
    assert np.abs(frame-reference).mean() < tolerance, path


def check_gif(path):
    with Image.open(path) as anim:
        assert anim.size == source.size and anim.info["loop"] == 0
        first = anim.convert("RGB")
        assert 80 < anim.n_frames <= 225
        elapsed = 0
        for i in range(anim.n_frames):
            anim.seek(i)
            delay = anim.info["duration"]
            assert delay >= 20 and delay % 20 == 0, (path, delay)
            if elapsed < 3520 and elapsed+delay > 1900:
                check_hold(np.asarray(anim.convert("RGB")), path, 3)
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
    samples = (0, 115, 132, 180, 210, 269)
    select = "+".join(f"eq(n\\,{i})" for i in samples)
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", path, "-vf", f"select={select}",
        "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-",
    ])
    first, *holds, last = np.frombuffer(raw, dtype=np.uint8).reshape(len(samples), 188, 938, 3).astype(float)
    assert np.abs(first-last).mean() < 2, path
    for hold in holds:
        check_hold(hold, path, 6)
        assert np.abs(first-hold).mean() > 5, path


posters = set()
with zipfile.ZipFile(SITE/metadata["archive"]) as archive:
    assert len(set(archive.namelist())) == len(archive.namelist()) == COUNT*2+1
    assert archive.read("logistics.png") == still.read_bytes()
    for index, style in enumerate(metadata["styles"], 1):
        assert style["number"] == f"{index:02d}"
        assert (style["width"], style["height"]) == source.size
        assert (style["duration"], style["fps"]) == (4.5, 60)
        poster = SITE/style["poster"]
        assert Image.open(poster).size == source.size
        posters.add(hashlib.sha256(poster.read_bytes()).hexdigest())
        for kind, fmt in [("video", "mp4"), ("gif", "gif")]:
            path = SITE/style[kind]
            assert path == FOLDER/f"{style['id']}.{fmt}"
            assert style["sizes"][fmt] == path.stat().st_size
            assert archive.read(f"{index:02d}-{style['name']}.{fmt}") == path.read_bytes()
        check_video(SITE/style["video"])
        check_gif(SITE/style["gif"])
        print(f"Verified {style['name']}", flush=True)
assert len(posters) == COUNT
print(f"Verified {COUNT} loops, clean hold frames, source, posters, durations and archive.")
