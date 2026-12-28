"""Build the friend-facing ZIP from an explicit, portable file list."""
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1] / "skills"
SKILL = "wechat-header-gif"
FILES = ("SKILL.md", "agents/openai.yaml", "scripts/render.py", "scripts/effects.py")


def package():
    target = ROOT / f"{SKILL}.zip"
    entries = {"使用说明与提示词.txt": ROOT / "PROMPT.txt"}
    entries.update({f"{SKILL}/{name}": ROOT / SKILL / name for name in FILES})
    payload = {name: path.read_bytes() for name, path in entries.items()}
    with zipfile.ZipFile(target, "w") as bundle:
        for name, data in payload.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(target) as bundle:
        assert bundle.testzip() is None
        assert {name: bundle.read(name) for name in bundle.namelist()} == payload
    print(f"{target} ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    package()
