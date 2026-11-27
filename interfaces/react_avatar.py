"""Thin native window around the compiled React UI; no browser chrome."""

import json, threading, time
from pathlib import Path
from PySide6 import QtCore
from jaeger_os.app.ui import open_window
from modules.jaeger_avatar import Session
from core.avatar_conversation import Conversation


class Bridge(QtCore.QObject):
    changed = QtCore.Signal(str)

    @QtCore.Slot(str)
    def command(self, raw):
        try:
            from core.desktop_commands import dispatch

            dispatch(raw, self.owner.conversation, self.owner.avatar)
            if json.loads(raw)["op"] == "ready":
                self.owner.last = ""
                self.owner.push()
        except Exception as exc:
            self.owner.conversation.error = str(exc)


class Window:
    def __init__(self, app):
        dist = Path(__file__).resolve().parents[1] / "desktop-ui/dist"
        if not (dist / "index.html").exists():
            raise RuntimeError(
                "Build the desktop UI: cd desktop-ui && npm ci && npm run build"
            )
        self.avatar = Session(app.bus)
        self.conversation = Conversation(app, self.avatar)
        self.done = threading.Event()
        self.last = ""
        from avatar_runtime import RuntimeServer

        self.server = RuntimeServer(dist, self.avatar.controller)
        self.bridge = Bridge()
        self.bridge.owner = self
        # The window itself is JaegerOS's: every Jaeger app's web UI gets
        # the same origin lock and console forwarding from one place.
        self.web = self.widget = open_window(
            self.server.start(), "Mochi", size=(1160, 760),
            min_size=(760, 560), log_prefix="Mochi UI",
            channel={"mochi": self.bridge})
        self.web.loadFinished.connect(
            lambda ok: print(f"[Mochi UI] page loaded: {ok}", flush=True)
        )
        self.web.page().renderProcessTerminated.connect(
            lambda status, code: print(
                f"[Mochi UI] renderer exited: {status}, code={code}", flush=True
            )
        )
        self.timer = QtCore.QTimer(self.widget)
        self.timer.timeout.connect(self.push)
        self.timer.start(33)
        self.worker = threading.Thread(target=self.run, daemon=True)
        self.worker.start()

    def run(self):
        while not self.done.wait(0.02):
            self.avatar.tick()
            self.conversation.tick()

    def push(self):
        state = self.avatar.controller.snapshot()
        state.pop("server_time_ms", None)
        payload = json.dumps(
            {
                "avatar": state,
                "conversation": self.conversation.snapshot(),
                "actions": list(self.avatar.character.expressions),
            }
        )
        if payload != self.last:
            self.last = payload
            self.bridge.changed.emit(payload)

    def start(self):
        self.widget.show()

    def close(self):
        if self.done.is_set():
            return
        self.done.set()
        self.timer.stop()
        self.worker.join(timeout=1)
        self.conversation.close()
        self.web.setUrl(QtCore.QUrl("about:blank"))
        self.server.close()
        self.avatar.close()
        self.widget.close()


def make_player(app, spec):
    window = Window(app)
    window.start()
    return window
