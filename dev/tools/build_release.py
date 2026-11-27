"""Assemble a relocatable macOS arm64 release candidate, without user/model data.
Run freeze_companion.py and build_rust_desktop.py first. This script never publishes.
"""

from pathlib import Path
import datetime
import hashlib
import importlib.metadata
import json
import plistlib
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
version = json.loads((ROOT / "desktop-ui/src-tauri/tauri.conf.json").read_text())[
    "version"
]
stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
folder = ROOT / "dist/releases" / (version + "-" + stamp)
contents = folder / "Mochi.app/Contents"
resources = contents / "Resources"
home = resources / "companion"
(contents / "MacOS").mkdir(parents=True)
home.mkdir(parents=True)
shutil.copy2(
    ROOT / "desktop-ui/src-tauri/target/release/mochi-desktop",
    contents / "MacOS/mochi-desktop",
)
shutil.copytree(
    ROOT / "dist/companion-build/mochi-companion", home / "runtime", symlinks=True
)
for name in ["avatar.toml", "avatar.lock.json"]:
    shutil.copy2(ROOT / name, home / name)
lock = json.loads((ROOT / "avatar.lock.json").read_text())
shutil.copytree(
    ROOT / lock["directory"],
    home / lock["directory"],
    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
)
(resources / "Licenses").mkdir()
for name in [
    "Mochi",
    "JaegerOS",
    "jaeger-agent",
    "JaegerKokoroTTS",
    "JaegerWhisperSTT",
]:
    source = ROOT.parent / name / "LICENSE"
    if source.is_file():
        shutil.copy2(source, resources / "Licenses" / f"{name}.txt")
packages = []
for d in importlib.metadata.distributions():
    packages.append(
        {
            "name": d.metadata.get("Name", ""),
            "version": d.version,
            "license": d.metadata.get("License-Expression")
            or d.metadata.get("License", "Unspecified"),
        }
    )
(resources / "build-environment.json").write_text(
    json.dumps(sorted(packages, key=lambda x: x["name"].lower()), indent=2) + "\n"
)
# Keep third-party notices alongside the candidate, without asserting that this
# build-environment inventory is a complete distribution compliance review.
for distribution in importlib.metadata.distributions():
    base = Path(distribution._path)
    for notice in base.rglob("*"):
        if notice.is_file() and (
            notice.name.upper().startswith(("LICENSE", "COPYING", "NOTICE"))
            or "licenses" in notice.parts
        ):
            dest = resources / "Licenses/python" / base.name / notice.relative_to(base)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(notice, dest)
metadata = json.loads(
    subprocess.check_output(
        [
            "cargo",
            "metadata",
            "--locked",
            "--format-version",
            "1",
            "--manifest-path",
            str(ROOT / "desktop-ui/src-tauri/Cargo.toml"),
        ],
        text=True,
    )
)
crates = []
for package in metadata["packages"]:
    crates.append(
        {
            "name": package["name"],
            "version": package["version"],
            "license": package.get("license"),
        }
    )
    directory = Path(package["manifest_path"]).parent
    for notice in directory.iterdir():
        if notice.is_file() and notice.name.upper().startswith(
            ("LICENSE", "COPYING", "NOTICE")
        ):
            dest = (
                resources
                / "Licenses/rust"
                / (package["name"] + "-" + package["version"])
                / notice.name
            )
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(notice, dest)
(resources / "rust-dependencies.json").write_text(json.dumps(crates, indent=2) + "\n")
provenance = []
for name in [
    "Mochi",
    "JaegerOS",
    "jaeger-agent",
    "JaegerKokoroTTS",
    "JaegerWhisperSTT",
]:
    repo = ROOT.parent / name

    def git(*args):
        return subprocess.check_output(
            ["git", "-C", str(repo), *args], text=True
        ).strip()

    provenance.append(
        {
            "repository": name,
            "head": git("rev-parse", "HEAD"),
            "dirty": bool(git("status", "--porcelain")),
        }
    )
(resources / "release.json").write_text(
    json.dumps(
        {
            "version": version,
            "target": "macOS arm64",
            "repositories": provenance,
            "models": "Not bundled; user-provisioned model caches required",
            "signed": False,
            "notarized": False,
        },
        indent=2,
    )
    + "\n"
)
(contents / "Info.plist").write_bytes(
    plistlib.dumps(
        {
            "CFBundleName": "Mochi",
            "CFBundleDisplayName": "Mochi",
            "CFBundleIdentifier": "org.jenkinsrobotics.mochi.rust",
            "CFBundleVersion": version.split("-")[0],
            "CFBundleShortVersionString": version.split("-")[0],
            "CFBundlePackageType": "APPL",
            "CFBundleExecutable": "mochi-desktop",
            "NSHighResolutionCapable": True,
            "NSMicrophoneUsageDescription": "Mochi listens when you explicitly enable its microphone.",
        }
    )
)
# Refuse links that would quietly retain build-machine dependencies.
for path in contents.rglob("*"):
    if path.is_symlink() and not path.resolve().is_relative_to(contents.resolve()):
        raise RuntimeError("External bundle symlink: " + str(path))
checksums = {}
for path in sorted(contents.rglob("*")):
    if path.is_file():
        digest = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
        checksums[str(path.relative_to(contents))] = digest.hexdigest()
(folder / "SHA256SUMS.json").write_text(json.dumps(checksums, indent=2) + "\n")
(folder / "README.txt").write_text(
    "Mochi "
    + version
    + " macOS arm64 development candidate.\nUnsigned/not notarized. Models are not bundled.\nDo not publish until the release gates in dev/docs/RELEASE_READINESS.md pass.\n"
)
print(folder)
