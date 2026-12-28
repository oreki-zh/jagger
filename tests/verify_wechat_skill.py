"""Run the exact ZIP a friend receives, outside the repository and without FFmpeg."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT/"skills/wechat-header-gif.zip"


def invoke(*args, code=0):
    run = subprocess.run([sys.executable, str(script), *args], cwd=tmp, capture_output=True)
    assert run.returncode == code, (run.stdout, run.stderr)
    return run


with TemporaryDirectory() as directory:
    tmp = Path(directory)
    with ZipFile(BUNDLE) as package:
        assert len(package.namelist()) == 5
        for name in package.namelist():
            src = "PROMPT.txt" if name.endswith(".txt") else name
            assert package.read(name) == (ROOT/"skills"/src).read_bytes()
        package.extractall(tmp)
    script = tmp/"wechat-header-gif/scripts/render.py"
    # A transparent fixture with a saturated mark and a black baseline.
    alpha = np.zeros((54, 240, 4), dtype="uint8")
    alpha[8:40, 20:63] = [163, 0, 0, 255]
    alpha[10:33, 74:220] = [0, 0, 0, 255]
    Image.fromarray(alpha).save(tmp/"测试.png")
    invoke("测试.png", "--canvas", "300x90", "--background", "#ffffff",
           "--styles", "all", "--out", "out", "--zip")
    out = tmp/"out"
    meta = json.loads((out/"report.json").read_text(encoding="utf-8"))
    assert len(meta["styles"]) == 10
    assert meta["size"] == [300, 90]
    static = np.asarray(Image.open(out/"still.png"))
    with ZipFile(out/"delivery.zip") as archive:
        assert len(archive.namelist()) == 13 and archive.testzip() is None
        for entry in meta["styles"]:
            path = out/entry["gif"]["file"]
            assert path.read_bytes() == archive.read(path.name)
            with Image.open(path) as image:
                assert image.info["loop"] == 0
                first = np.asarray(image.convert("RGB"))
                for color in [[255, 255, 255], [163, 0, 0], [0, 0, 0]]:
                    mask = (static == color).all(axis=2)
                    assert mask.any() and (first[mask] == color).all()
                duration = 0
                for i in range(image.n_frames):
                    image.seek(i)
                    duration += image.info["duration"]
                assert duration == 4500 and image.n_frames > 8
                assert np.array_equal(first, np.asarray(image.convert("RGB")))
    invoke("测试.png", "--styles", "lanes", "--profile", "logo",
           "--seconds", "2", "--fps", "10", "--out", "slow")
    invoke("测试.png", "--max-mb", "0.001", "--zip", "--out", "tiny", code=2)
    assert (tmp/"tiny/sweep-over-budget.gif").is_file()
    assert not (tmp/"tiny/delivery.zip").exists()
    print("Verified portable ZIP, 10 animations, colors, timing, loop and budget handling.")
