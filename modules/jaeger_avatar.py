"""Mochi's adapter to the versioned, single-avatar Jaeger Avatar runtime."""

from pathlib import Path
from types import SimpleNamespace
import hashlib, json, sys, threading, time
from collections import deque
import struct, math
from jaeger_os import topics

from core.paths import APP_ROOT

ROOT = APP_ROOT
LOCK = json.loads((ROOT / "avatar.lock.json").read_text())
BUNDLE = ROOT / LOCK["directory"]


def verify_bundle(root=BUNDLE):
    root = Path(root).resolve()
    if (
        root == BUNDLE.resolve()
        and hashlib.sha256((root / "SHA256SUMS.json").read_bytes()).hexdigest()
        != LOCK["checksums_sha256"]
    ):
        raise ValueError("Avatar release does not match avatar.lock.json")
    for relative, expected in json.loads(
        (root / "SHA256SUMS.json").read_text()
    ).items():
        p = (root / relative).resolve()
        if (
            not p.is_relative_to(root)
            or not p.is_file()
            or hashlib.sha256(p.read_bytes()).hexdigest() != expected
        ):
            raise ValueError("Avatar bundle integrity failure: " + relative)
    manifest = json.loads((root / "avatar_runtime/manifest.json").read_text())
    if (
        manifest["schema"] != "avatar-runtime-bundle/v1"
        or manifest["avatar"] != "mochi"
    ):
        raise ValueError("This installation expects the Mochi bundle")
    return manifest


class SpeechEnvelope:
    """Amplitude queue started by actual speaker state, never by synthesis start."""

    def __init__(self):
        self.lock = threading.RLock()
        self.clear()

    def clear(self):
        with self.lock:
            self.queue = deque()
            self.offset = 0.0
            self.started = None

    def append(self, msg):
        rate = getattr(msg, "sample_rate", 0)
        channels = getattr(msg, "channels", 0)
        data = getattr(msg, "samples", b"")
        if (
            not isinstance(rate, int)
            or not 8000 <= rate <= 192000
            or channels not in (1, 2)
            or len(data) % 4
        ):
            return
        values = [v[0] for v in struct.iter_unpack("<f", data)]
        if not all(math.isfinite(v) for v in values):
            return
        step = max(1, int(rate * 0.02) * channels)
        with self.lock:
            for i in range(0, len(values), step):
                chunk = values[i : i + step]
                duration = len(chunk) / (rate * channels)
                rms = math.sqrt(sum(x * x for x in chunk) / max(1, len(chunk)))
                self.offset += duration
                self.queue.append((self.offset, min(1, rms * 7)))
                if len(self.queue) > 3000:
                    self.queue.popleft()

    def playing(self, now):
        with self.lock:
            if self.started is None:
                self.started = now

    def sample(self, now):
        with self.lock:
            if self.started is None:
                return 0
            age = now - self.started
            while self.queue and self.queue[0][0] < age:
                self.queue.popleft()
            return self.queue[0][1] if self.queue else 0


class Session:
    def __init__(self, bus, root=BUNDLE, *, serve=True):
        self.manifest = verify_bundle(root)
        sys.path.insert(0, str(Path(root)))
        from avatar_runtime import Controller, RuntimeServer

        self.controller = Controller(self.manifest)
        self.server = (
            RuntimeServer(Path(root) / "avatar_runtime/public", self.controller)
            if serve
            else None
        )
        self.bus = bus
        self.closed = False
        self.speech = SpeechEnvelope()
        self.speaking = False
        self.rejected = 0
        self.bindings = [
            (topics.ACT_DISPLAY_PLAY, self._display),
            (topics.ACT_SPEAKER_PCM, self.speech.append),
            (topics.ACT_SPEAKER_STATE, self._speaker),
            (topics.ACT_SPEAKER_STOP, self._stop),
        ]
        for topic, fn in self.bindings:
            bus.subscribe(topic, fn)
        expressions = self.manifest["actions"]
        self.character = SimpleNamespace(
            name=self.manifest["name"],
            root=Path(root) / "avatar_runtime",
            expressions=expressions,
            default_expression="neutral",
            default_mouth="",
            avatar_session=self,
            render={"scaling": "smooth"},
            adapter="jaeger-avatar",
            kind="rig",
        )

    def command(self, op, value=None, ttl_ms=5000):
        # The same validated runtime API is used by local UI and chat controls.
        state = self.controller.send(op, value, ttl_ms)
        return state

    def _display(self, msg):
        if getattr(msg, "adapter", "") != "jaeger-avatar":
            return
        try:
            self.controller.accept(msg.params["avatar_control"])
        except (ValueError, KeyError, TypeError):
            self.rejected += 1

    def expression(self, name):
        spec = self.character.expressions.get(name)
        if spec is None:
            raise ValueError("Unsupported avatar expression")
        return self.command(spec["operation"], spec["value"], spec.get("ttl_ms", 5000))

    def _speaker(self, msg):
        state = getattr(msg, "state", "")
        if state == "playing":
            self.speaking = True
            self.speech.playing(time.monotonic())
        elif state in ("idle", "stopped", "error"):
            self.speaking = False
            self.speech.clear()
            self.command("speaking", False)

    def _stop(self, msg=None):
        self.speaking = False
        self.speech.clear()
        self.command("stop")

    def tick(self):
        if self.closed:
            return
        if self.speaking:
            self.command("speaking", True, 500)
            self.command("jaw", self.speech.sample(time.monotonic()), 150)

    def start(self):
        if self.server is None:
            raise RuntimeError("This session uses native IPC, not an HTTP server")
        return self.server.start()

    def close(self):
        if self.closed:
            return
        self.closed = True
        for topic, fn in self.bindings:
            self.bus.unsubscribe(topic, fn)
        if self.server is not None:
            self.server.close()
