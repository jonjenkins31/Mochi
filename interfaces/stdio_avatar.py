"""Headless companion service. Private parent pipes only; no network UI API."""

import json
import os
import queue
import signal
import sys
import tempfile
import threading
import time
from pathlib import Path

from core.paths import APP_ROOT, CONFIG_PATH

ROOT = APP_ROOT


def main():
    # Reserve the parent's output pipe before redirecting Python AND native logs.
    output = os.fdopen(os.dup(sys.stdout.fileno()), "w", buffering=1)
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    from jaeger_os.app import JaegerApp
    from modules.jaeger_avatar import Session
    from core.avatar_conversation import Conversation
    from core.desktop_commands import dispatch
    from core import voice_modes

    done = threading.Event()
    commands = queue.Queue(maxsize=64)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: done.set())

    def read():
        try:
            while not done.is_set():
                line = sys.stdin.buffer.readline(12002)
                if not line:
                    break
                if len(line) > 12001 or not line.endswith(b"\n"):
                    break
                if line == b'{"op":"shutdown"}\n':
                    break
                commands.put(line.decode("utf-8"), timeout=1)
        except (ValueError, UnicodeError, queue.Full):
            pass
        finally:
            done.set()

    threading.Thread(target=read, daemon=True).start()
    app = avatar = conversation = None
    try:
        with tempfile.TemporaryDirectory(prefix="mochi-native-") as temp:
            text = CONFIG_PATH.read_text()
            start = text.index("[[surface]]")
            end = text.index("[config.", start)
            text = (
                (text[:start] + text[end:])
                .replace('event_loop = "qt"', 'event_loop = "none"')
                .replace('ui = "pyside6"', 'ui = "none"')
            )
            path = Path(temp) / "avatar.toml"
            path.write_text(text)
            os.environ["JAEGER_AGENT_NO_TOOLS"] = "1"
            os.environ["JAEGER_AGENT_NO_SKILLS"] = "1"
            app = JaegerApp(path)
            voice_modes.apply(
                app.spec.inline_config, voice_modes.current(app.spec.inline_config)
            )
            app.boot()
            avatar = Session(app.bus, serve=False)
            conversation = Conversation(app, avatar)
            last = ""
            while not done.wait(0.02):
                for _ in range(8):
                    try:
                        raw = commands.get_nowait()
                    except queue.Empty:
                        break
                    try:
                        dispatch(raw, conversation, avatar)
                    except Exception as exc:
                        conversation.error = str(exc)
                avatar.tick()
                conversation.tick()
                state = avatar.controller.snapshot()
                state.pop("server_time_ms", None)
                payload = json.dumps(
                    {
                        "protocol": "mochi-desktop/v1",
                        "avatar": state,
                        "conversation": conversation.snapshot(),
                        "actions": list(avatar.character.expressions),
                    },
                    separators=(",", ":"),
                    ensure_ascii=False,
                )
                if payload != last:
                    output.write(payload + "\n")
                    last = payload
    except BrokenPipeError:
        pass
    except Exception as exc:
        try:
            output.write(json.dumps({"backend_error": str(exc)}) + "\n")
        except BrokenPipeError:
            pass
        raise
    finally:
        if conversation:
            conversation.close()
        if avatar:
            avatar.close()
        if app:
            app.shutdown()
        output.close()


if __name__ == "__main__":
    main()
