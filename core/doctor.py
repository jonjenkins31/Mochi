"""Read-only release preflight. Never downloads models or opens audio devices."""

import importlib.metadata
import json
import platform
import sys
import tomllib
from pathlib import Path
from core.paths import APP_ROOT, CONFIG_PATH, DATA_ROOT


def report():
    checks = []

    def record(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})

    record(
        "platform",
        sys.platform == "darwin" and platform.machine() == "arm64",
        f"{sys.platform}/{platform.machine()} (qualified release target: macOS arm64)",
    )
    try:
        config = tomllib.loads(CONFIG_PATH.read_text())
        model = Path(config["config"]["mind"]["model_path"]).expanduser()
        record(
            "local_model",
            model.is_file(),
            model
            if model.is_file()
            else f"Model missing: {model}. Set model_path in {CONFIG_PATH}.",
        )
    except (OSError, ValueError, KeyError) as exc:
        record("configuration", False, exc)
    try:
        from modules.jaeger_avatar import verify_bundle

        manifest = verify_bundle()
        record("avatar_integrity", True, "Mochi " + manifest.get("version", ""))
    except Exception as exc:
        record("avatar_integrity", False, exc)
    for package in [
        "jaeger-os",
        "jaeger-agent",
        "jaeger-kokoro-tts",
        "jaeger-whisper-stt",
    ]:
        try:
            record(package, True, importlib.metadata.version(package))
        except importlib.metadata.PackageNotFoundError:
            record(package, False, "Missing runtime package")
    return {
        "ready": all(c["ok"] for c in checks),
        "checks": checks,
        "assets": str(APP_ROOT),
        "configuration": str(CONFIG_PATH),
        "data": str(DATA_ROOT),
        "note": "Model presence is not inference validation. Kokoro/Whisper model caches and physical audio require acceptance testing.",
    }


def main():
    result = report()
    print(json.dumps(result, indent=2))
    return 0 if result["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
