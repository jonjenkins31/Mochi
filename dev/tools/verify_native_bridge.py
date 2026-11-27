"""Exercise the real headless service through the same pipes used by Rust."""

import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time
import tempfile

ROOT = Path(__file__).resolve().parents[2]
log = ROOT / ".mochi/native-acceptance.log"
log.parent.mkdir(exist_ok=True)
with (
    tempfile.TemporaryDirectory(prefix="mochi-bridge-test-") as data,
    log.open("w") as err,
):
    started = time.monotonic()
    child = subprocess.Popen(
        (
            [os.environ["MOCHI_TEST_EXECUTABLE"]]
            if os.environ.get("MOCHI_TEST_EXECUTABLE")
            else [str(ROOT / "venv/bin/python"), "-u", "-m", "interfaces.stdio_avatar"]
        ),
        env={
            **os.environ,
            "MOCHI_HOME": os.environ.get("MOCHI_HOME", str(ROOT)),
            "MOCHI_DATA_DIR": data,
        },
        cwd=ROOT,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=err,
        text=True,
    )
    snapshots = queue.Queue()

    def reader():
        for line in child.stdout:
            try:
                snapshots.put(json.loads(line))
            except ValueError:
                snapshots.put({"backend_error": "Non-JSON stdout"})

        snapshots.put({"backend_error": "Backend exited; inspect " + str(log)})

    threading.Thread(target=reader, daemon=True).start()

    def wait(predicate, timeout=90):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            state = snapshots.get(timeout=max(0.01, end - time.monotonic()))
            assert "backend_error" not in state, state
            if predicate(state):
                return state
        raise TimeoutError("No matching snapshot")

    def send(op, value=None):
        child.stdin.write(json.dumps({"op": op, "value": value}) + "\n")
        child.stdin.flush()

    try:
        first = wait(lambda s: True)
        assert first["protocol"] == "mochi-desktop/v1"
        first_ms = round((time.monotonic() - started) * 1000)
        ready = (
            wait(lambda s: s["conversation"]["status"] != "loading")
            if first["conversation"]["status"] == "loading"
            else first
        )
        assert not ready["conversation"]["error"], ready
        clips = ['squint_wink', 'pong', 'sleep_bubble', 'tongue', 'anger', 'speedometer', 'scare', 'tired', 'hearts_kiss', 'yawn']
        for clip in clips:
            send("expression", clip)
            wait(lambda s: s["avatar"]["clip"] == clip, 5)
        send("stop")
        wait(lambda s: not s["avatar"]["clip"], 5)
        if os.environ.get("MOCHI_TEST_AUDIO") == "1":
            send("speak", True)
            audio = wait(
                lambda s: (
                    not s["conversation"]["switching"]
                    and (s["conversation"]["speak"] or s["conversation"]["error"])
                )
            )
            assert not audio["conversation"]["error"], audio["conversation"]["error"]
            send("send", "Say hello in one short sentence.")
            audio = wait(lambda s: "speech_ms" in s["conversation"]["latency"])
            print(
                json.dumps({"audio_latency": audio["conversation"]["latency"]}),
                flush=True,
            )
            wait(lambda s: s["avatar"]["speaking"] and 0 < s["avatar"]["jaw"] <= 1)
            resting = wait(lambda s: not s["avatar"]["speaking"])
            assert resting["avatar"]["jaw"] == 0, resting["avatar"]
            print(json.dumps({"speech_drives_jaw_and_returns_to_rest": True}), flush=True)
            send("speak", False)
            wait(lambda s: not s["conversation"]["switching"] and not s["conversation"]["speak"])
        if os.environ.get("MOCHI_TEST_MIC") == "1":
            send("listen", True)
            microphone = wait(lambda s: not s["conversation"]["switching"] and (s["conversation"]["listen"] or s["conversation"]["error"]))
            assert not microphone["conversation"]["error"], microphone["conversation"]["error"]
            send("listen", False)
            wait(lambda s: not s["conversation"]["switching"] and not s["conversation"]["listen"])
            print(json.dumps({"microphone_start_stop": True}), flush=True)
        # UI-only commands must not bypass the approval/tool contract.
        send("not_a_command")
        wait(lambda s: "Unknown command" in s["conversation"]["error"], 5)
        child.stdin.close()
        child.wait(timeout=15)
        assert child.returncode == 0, child.returncode
        print(
            json.dumps(
                {
                    "first_snapshot_ms": first_ms,
                    "pack_version": ready["conversation"]["packVersion"],
                    "clips": len(clips),
                    "stop": True,
                    "invalid_command_rejected": True,
                    "parent_pipe_close_exit": child.returncode,
                }
            )
        )
    finally:
        if child.poll() is None:
            child.kill()
            child.wait()
