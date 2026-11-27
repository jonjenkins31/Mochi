"""Build a double-clickable launcher for this local Mochi checkout (not a portable installer)."""

from pathlib import Path
import json
import plistlib
import subprocess

ROOT = Path(__file__).resolve().parents[2]
app = ROOT / "dist/Mochi.app/Contents"
binary = app / "MacOS/Mochi"
binary.parent.mkdir(parents=True, exist_ok=True)
info = {
    "CFBundleName": "Mochi",
    "CFBundleDisplayName": "Mochi",
    "CFBundleIdentifier": "org.jenkinsrobotics.mochi",
    "CFBundleVersion": "0.2.1",
    "CFBundleShortVersionString": "0.2.1",
    "CFBundlePackageType": "APPL",
    "CFBundleExecutable": "Mochi",
    "NSHighResolutionCapable": True,
    "NSMicrophoneUsageDescription": "Mochi uses your microphone when you turn on listening.",
}
(app / "Info.plist").write_bytes(plistlib.dumps(info))
log = ROOT / ".mochi/desktop.log"
log.parent.mkdir(exist_ok=True)
# A native shim avoids the blank QtWebEngine window observed with a shell
# executable launched through macOS LaunchServices. No security flags change.
subprocess.run([
    "clang", "-Wall", "-Wextra", "-O2",
    "-DMOCHI_ROOT=" + json.dumps(str(ROOT)),
    "-DMOCHI_PYTHON=" + json.dumps(str(ROOT / "venv/bin/python")),
    str(ROOT / "dev/tools/macos_launcher.c"), "-o", str(binary),
], check=True)
print(app.parent)
