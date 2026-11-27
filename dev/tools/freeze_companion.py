"""Freeze the headless Python service; does not include user state or model weights."""

import os
import importlib.util
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
env = {**os.environ, "JAEGER_AGENT_NO_TOOLS": "1", "JAEGER_AGENT_NO_SKILLS": "1"}
cmd = [
    sys.executable,
    "-m",
    "PyInstaller",
    "--noconfirm",
    "--onedir",
    "--name",
    "mochi-companion",
    "--distpath",
    str(ROOT / "dist/companion-build"),
    "--workpath",
    str(ROOT / "build/companion"),
    "--specpath",
    str(ROOT / "build"),
    "--paths",
    str(ROOT),
    "--additional-hooks-dir",
    str(ROOT / "dev/tools/freeze-hooks"),
]
# PyInstaller's static graph cannot follow PEP-660 editable import finders.
# Resolve installed package source roots explicitly at build time only.
for package in ["jaeger_os", "jaeger_agent", "jaeger_kokoro_tts", "jaeger_whisper_stt"]:
    spec = importlib.util.find_spec(package)
    if not spec or not spec.origin:
        raise RuntimeError("Missing build dependency: " + package)
    cmd += ["--paths", str(Path(spec.origin).resolve().parent.parent)]

for package in [
    "jaeger_os",
    "jaeger_agent",
    "jaeger_kokoro_tts",
    "jaeger_whisper_stt",
    "kokoro",
    "misaki",
    "espeakng_loader",
    "llama_cpp",
    "pywhispercpp",
    "language_tags",
    "en_core_web_sm",
]:
    cmd += ["--collect-data", package, "--collect-binaries", package]
for package in [
    "jaeger-os",
    "jaeger-agent",
    "jaeger-kokoro-tts",
    "jaeger-whisper-stt",
    "kokoro",
    "misaki",
    "transformers",
    "torch",
    "huggingface-hub",
    "tokenizers",
    "safetensors",
    "en-core-web-sm",
]:
    cmd += ["--copy-metadata", package]
for module in [
    "modules.companion_runtime",
    "en_core_web_sm",
    "jaeger_agent.core.module_roots",
    "jaeger_kokoro_tts.module_roots",
    "jaeger_whisper_stt.module_roots",
    "jaeger_os.nodes.audio_io",
    "jaeger_kokoro_tts.node",
    "jaeger_whisper_stt.node",
]:
    cmd += ["--hidden-import", module]
for module in [
    "PySide6",
    "PyQt6",
    "PyQt5",
    "tkinter",
    "matplotlib",
    "IPython",
    "pytest",
    "tensorboard",
    "tensorflow",
    "jax",
]:
    cmd += ["--exclude-module", module]
cmd += [str(ROOT / "dev/tools/companion_entry.py")]
subprocess.run(cmd, cwd=ROOT, env=env, check=True)
