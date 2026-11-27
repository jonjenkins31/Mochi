"""Build the local macOS Rust host. AI weights and venv remain in this checkout."""

from pathlib import Path
import plistlib
import json
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
if sys.platform != "darwin":
    raise SystemExit(
        "This launcher builder currently targets macOS; Tauri source is separate."
    )
subprocess.run(
    ["npm", "--prefix", str(ROOT / "desktop-ui"), "run", "build"], check=True
)
subprocess.run(
    ["cargo", "build", "--release", "--locked", "--features", "custom-protocol"],
    cwd=ROOT / "desktop-ui/src-tauri",
    check=True,
)
version = json.loads((ROOT / "desktop-ui/src-tauri/tauri.conf.json").read_text())[
    "version"
].split("-")[0]
contents = ROOT / "dist/Mochi Rust.app/Contents"
(contents / "MacOS").mkdir(parents=True, exist_ok=True)
shutil.copy2(
    ROOT / "desktop-ui/src-tauri/target/release/mochi-desktop",
    contents / "MacOS/mochi-desktop",
)
(contents / "Info.plist").write_bytes(
    plistlib.dumps(
        {
            "CFBundleName": "Mochi Rust",
            "CFBundleDisplayName": "Mochi Rust",
            "CFBundleIdentifier": "org.jenkinsrobotics.mochi.rust",
            "CFBundleVersion": version,
            "CFBundleShortVersionString": version,
            "CFBundlePackageType": "APPL",
            "CFBundleExecutable": "mochi-desktop",
            "NSHighResolutionCapable": True,
            "NSMicrophoneUsageDescription": "Mochi listens only when you enable its microphone.",
        }
    )
)
print(contents.parent)
