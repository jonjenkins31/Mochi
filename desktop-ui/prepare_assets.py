"""Copy the verified, selected avatar assets; never fork the renderer."""

from pathlib import Path
import shutil, hashlib, json

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "avatar.lock.json").read_text())
BUNDLE = ROOT / LOCK["directory"]
if (
    hashlib.sha256((BUNDLE / "SHA256SUMS.json").read_bytes()).hexdigest()
    != LOCK["checksums_sha256"]
):
    raise ValueError("Avatar release differs from lock file")
for relative, expected in json.loads((BUNDLE / "SHA256SUMS.json").read_text()).items():
    path = (BUNDLE / relative).resolve()
    if (
        not path.is_relative_to(BUNDLE.resolve())
        or hashlib.sha256(path.read_bytes()).hexdigest() != expected
    ):
        raise ValueError("Avatar integrity failure: " + relative)
shutil.copytree(
    BUNDLE / "avatar_runtime/public",
    ROOT / "desktop-ui/dist/avatar",
    dirs_exist_ok=True,
)
