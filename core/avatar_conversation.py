"""Headless Mochi conversation; no Qt, React, or window ownership."""

import threading, time, uuid, json
from collections import deque
from core import audio_switch, expressive, persona, voice_modes
from core.module_support import audio_driver
from core.paths import CONFIG_PATH, DATA_ROOT
from modules import (
    jaeger_agent as mind,
    jaeger_kokoro_tts as tts,
    jaeger_whisper_stt as stt,
)


class Conversation:
    def __init__(self, app, avatar):
        self.app = app
        self.bus = app.bus
        self.avatar = avatar
        self.lock = threading.RLock()
        self.session = "mochi-" + uuid.uuid4().hex
        self.messages = deque(maxlen=300)
        self.node = app.supervisor.node("mind")
        self.runtime = getattr(self.node, "runtime", None)
        # The mind takes microphone sound in and puts voice sound out itself
        # (modules.companion_runtime.VoiceMind). Then this class relays
        # nothing between hearing, mind and voice; it only powers the
        # microphone and speaker and keeps the transcript.
        self.voice = getattr(self.node, "voice_loop", None) is True
        self.companion = type(getattr(self.runtime, "ready", None)) is bool
        self.activity = deque(maxlen=40)
        self.turn_tools = []
        self.audio_worker = None
        self.approvals = {}
        self.partial = ""
        self.turn_started = 0.0
        self.latency = {}
        self.state = "idle"
        self.error = ""
        self.speak = False
        self.listen = False
        self.switching = False
        self.cancelled = False
        self.deaf_until = 0.0
        self.paused = False
        self.closed = False
        self.bindings = [
            (mind.CHAT_REPLY, self.reply),
            (mind.AGENT_STATE, self.agent_state),
            (tts.SPEAKER, self.speaker),
            (tts.SPOKEN, self.spoken),
            (stt.TRANSCRIPT, self.transcript),
            ("/sense/tool", self.tool_event),
            ("/sense/activity", self.agent_activity),
            ("/sense/request", self.request),
        ]
        for topic, fn in self.bindings:
            self.bus.subscribe(topic, fn)
        self.revoice()
        if self.runtime is None:
            self.state = "error"
            self.error = "The local agent did not start. Check the backend log and model configuration, then restart Mochi."
        if self.companion:
            self.runtime.avatar = self.avatar
            saved = self.runtime.load("transcript.json", [])
            if isinstance(saved, list):
                self.messages.extend(
                    {
                        "id": m["id"][:64],
                        "role": m["role"],
                        "text": m["text"][:50000],
                        **(
                            {
                                "tools": [
                                    {"name": t["name"][:80], "ok": t["ok"]}
                                    for t in m["tools"][:40]
                                    if isinstance(t, dict)
                                    and isinstance(t.get("name"), str)
                                    and type(t.get("ok")) is bool
                                ]
                            }
                            if isinstance(m.get("tools"), list)
                            else {}
                        ),
                    }
                    for m in saved[-300:]
                    if isinstance(m, dict)
                    and m.get("role") in ("you", "mochi")
                    and isinstance(m.get("id"), str)
                    and isinstance(m.get("text"), str)
                )
                self.trim_transcript()
            self.state = "loading"
            threading.Thread(target=self.prepare, daemon=True).start()

    def prepare(self):
        try:
            if self.voice:
                self.node.session = self.session
                self.node.prepare(self.session)
            else:
                self.runtime.prepare(self.session)
            error = self.runtime.load_error
        except Exception as exc:
            error = str(exc)
        with self.lock:
            if not self.closed:
                self.error = error
                self.state = "error" if error else "idle"

    def configure_model(self, value):
        if self.state in ("loading", "thinking") or self.switching:
            raise ValueError("Stop the active turn and wait for loading to finish first.")
        from core.model_setup import configure_model
        configure_model(value)
        self.error = "Model saved. Close and reopen Mochi to load it."


    def revoice(self):
        c = self.avatar.character
        # Keep presentation separate from tool routing on the compact local model.
        # Detailed performance vocabulary is available through the perform tool.
        mind.set_persona(
            self.app,
            "You are Mochi, a helpful companion. Use tools for current information and actions. Never claim an action unless its tool succeeded this turn. Be concise. /no_think",
        )

    def add(self, role, text, **extra):
        with self.lock:
            self.messages.append(
                {"id": uuid.uuid4().hex, "role": role, "text": text, **extra}
            )
            self.trim_transcript()

    def trim_transcript(self):
        # Bound encoded bytes, not just row count: otherwise a long conversation
        # can exceed the native bridge's record limit and disconnect the UI.
        sizes = [
            len(json.dumps(m, ensure_ascii=False).encode("utf-8"))
            for m in self.messages
        ]
        total = sum(sizes)
        while len(self.messages) > 1 and total > 512000:
            self.messages.popleft()
            total -= sizes.pop(0)

    def send(self, text):
        if not isinstance(text, str) or not text.strip() or len(text) > 8000:
            raise ValueError("Enter 1–8000 characters")
        with self.lock:
            if self.closed:
                raise ValueError("Mochi is closing")
            if self.runtime is None or (self.companion and self.runtime.load_error):
                raise ValueError(self.error or "Local model is unavailable")
            if self.state in ("thinking", "loading"):
                raise ValueError("Wait for the reply or press Stop")
            self.cancelled = False
            self.state = "thinking"
            self.error = ""
            self.partial = ""
            self.turn_started = time.monotonic()
            self.latency = {}
            self.turn_tools = []
        self.add("you", text.strip())
        if not mind.ask(self.bus, text, session=self.session):
            self.state = "idle"
            raise ValueError("Agent unavailable")

    def matches(self, msg):
        return getattr(msg, "session", self.session) == self.session

    def reply(self, msg):
        if self.closed or self.cancelled or not self.matches(msg):
            return
        expression, text = expressive.split(
            str(getattr(msg, "text", "")), self.avatar.character.expressions
        )
        if expression:
            self.avatar.expression(expression)
        self.partial = ""
        self.latency["reply_ms"] = round((time.monotonic() - self.turn_started) * 1000)
        self.add("mochi", text, tools=list(self.turn_tools))
        if self.companion:
            self.runtime.save(
                "transcript.json",
                list(self.messages),
            )
        if self.speak and not self.voice:
            if voice_modes.setting(self.app, "pause_mic_while_speaking"):
                self.deaf_until = float("inf")
                self.paused = stt.pause(self.app, True)
            stt.remember_reply(self.app, text)
            tts.say(self.bus, text, voice=tts.voice(self.app))

    def agent_state(self, msg):
        if not self.matches(msg) or self.cancelled:
            return
        self.state = str(getattr(msg, "state", "idle"))
        if self.state == "error":
            self.error = str(getattr(msg, "detail", "Agent failed"))
        if self.state == "idle":
            self.approvals.clear()
        action = self.avatar.manifest["activity"].get(self.state)
        if action:
            self.avatar.expression(action)
        elif self.state == "idle" and self.avatar.controller.snapshot()[
            "emotion"
        ] == self.avatar.manifest["activity"].get("thinking"):
            self.avatar.command("stop")

    def speaker(self, msg):
        if self.voice:  # the mind closes its own ears while it talks
            return
        if voice_modes.setting(self.app, "pause_mic_while_speaking"):
            if getattr(msg, "state", "") == "playing":
                if self.turn_started and "speech_ms" not in self.latency:
                    self.latency["speech_ms"] = round(
                        (time.monotonic() - self.turn_started) * 1000
                    )
                self.deaf_until = float("inf")
                self.paused = stt.pause(self.app, True)
            else:
                self.deaf_until = time.monotonic() + float(
                    voice_modes.setting(self.app, "reopen_after_s", 1)
                )

    def spoken(self, msg):
        if not getattr(msg, "ok", True):
            self.error = str(getattr(msg, "reason", "Speech failed"))
            self.deaf_until = time.monotonic() + 1

    def transcript(self, msg):
        if self.voice:
            # The mind heard this and is already answering it.
            text = str(getattr(msg, "text", "")).strip()
            if self.listen and text and getattr(msg, "is_final", True):
                with self.lock:
                    self.cancelled = False
                    self.state = "thinking"
                    self.error = ""
                    self.partial = ""
                    self.turn_started = time.monotonic()
                    self.latency = {}
                    self.turn_tools = []
                self.add("you", text)
            return
        if (
            self.listen
            and getattr(msg, "is_final", True)
            and time.monotonic() >= self.deaf_until
            and self.state not in ("thinking", "loading")
        ):
            try:
                self.send(getattr(msg, "text", ""))
            except ValueError as exc:
                self.error = str(exc)

    def tick(self):
        if self.paused and time.monotonic() >= self.deaf_until:
            self.paused = not stt.pause(self.app, False)
            stt.open_followup(self.app)

    def set_audio(self, kind, enabled):
        if type(enabled) is not bool:
            raise ValueError("Audio value must be boolean")
        if kind not in ("speak", "listen"):
            raise ValueError("Unknown audio control")
        with self.lock:
            if self.closed:
                raise ValueError("Mochi is closing")
            if self.switching:
                raise ValueError("Audio is still starting")
            self.error = ""
            self.switching = True

        def work():
            try:
                if self.closed:
                    return
                if self.voice:
                    listen = enabled if kind == "listen" else self.listen
                    error = audio_driver(self.app, capture=listen, wanted=True)
                    if error:
                        raise RuntimeError(error)
                    if kind == "speak":
                        self.node.set_speech(enabled)
                    if self.node.voice_error:
                        raise RuntimeError(self.node.voice_error)
                    setattr(self, kind, enabled)
                    return
                error = audio_switch.switch(
                    self.app,
                    **({"voice": enabled} if kind == "speak" else {"ears": enabled}),
                )
                if error:
                    raise RuntimeError(error)
                if self.closed:
                    audio_switch.switch(self.app, ears=False, voice=False)
                    return
                if kind == "speak" and enabled:
                    deadline = time.monotonic() + 90
                    node = self.app.supervisor.node("tts")
                    while not self.closed:
                        health = node.health()
                        warm = health.get("warm_status", "ready")
                        if warm in ("ready", "disabled"):
                            break
                        if warm == "failed":
                            raise RuntimeError(
                                "Voice warm-up failed: "
                                + str(health.get("last_error", "unknown"))
                            )
                        if time.monotonic() > deadline:
                            raise RuntimeError("Voice warm-up timed out")
                        time.sleep(0.1)
                    if self.closed:
                        return
                setattr(self, kind, enabled)
                self.revoice()
            except Exception as exc:
                # A partial startup may already have opened a device. Roll back
                # the requested channel and report actual hardware state.
                cleanup_error = ""
                try:
                    if self.voice:
                        setattr(self, kind, False)
                        if kind == "speak":
                            self.node.set_speech(False)
                        cleanup_error = audio_driver(
                            self.app, capture=self.listen, wanted=True
                        )
                    else:
                        cleanup_error = audio_switch.switch(
                            self.app, **({"voice": False} if kind == "speak" else {"ears": False})
                        )
                        self.listen, self.speak = audio_switch.state(self.app)
                except Exception as cleanup:
                    cleanup_error = str(cleanup)
                self.error = str(exc) + ("; audio cleanup: " + cleanup_error if cleanup_error else "")
            finally:
                self.switching = False

        self.audio_worker = threading.Thread(target=work, daemon=True)
        self.audio_worker.start()

    def stop(self):
        self.cancelled = True
        self.state = (
            "loading"
            if self.companion and not self.runtime.ready and not self.runtime.load_error
            else "idle"
        )
        self.approvals.clear()
        self.partial = ""
        tts.stop(self.bus)
        self.avatar.command("stop")
        self.deaf_until = time.monotonic() + 1
        runtime = self.runtime
        if self.voice:
            self.node.interrupt()
        elif runtime:
            runtime.interrupt(session_key=self.session)
        self.session = "mochi-" + uuid.uuid4().hex
        if self.voice:
            self.node.session = self.session

    def tool_event(self, msg):
        if self.matches(msg) and not self.cancelled:
            with self.lock:
                if getattr(msg, "phase", "") in ("done", "error"):
                    self.turn_tools.append(
                        {"name": msg.name, "ok": msg.phase == "done"}
                    )
                self.activity.append(
                    {
                        "name": getattr(msg, "name", "tool"),
                        "phase": getattr(msg, "phase", ""),
                        "elapsed": getattr(msg, "elapsed_s", 0),
                        "detail": getattr(msg, "detail", ""),
                    }
                )

    def agent_activity(self, msg):
        if (
            self.matches(msg)
            and not self.cancelled
            and getattr(msg, "kind", "") == "delta"
        ):
            self.partial = (self.partial + str(getattr(msg, "text", "")))[-12000:]

    def request(self, msg):
        if self.matches(msg) and not self.cancelled:
            with self.lock:
                self.approvals[msg.id] = {"id": msg.id, "prompt": msg.prompt}

    def approve(self, value):
        if (
            not isinstance(value, dict)
            or type(value.get("allow")) is not bool
            or value.get("id") not in self.approvals
        ):
            raise ValueError("Unknown approval")
        self.runtime.respond(value["id"], value["allow"])
        self.approvals.pop(value["id"], None)

    def new_conversation(self):
        old = self.session
        self.stop()
        if self.companion:
            self.runtime.forget_conversation(old)
        self.messages.clear()
        self.activity.clear()
        self.error = ""

    def snapshot(self):
        with self.lock:
            return {
                "messages": list(self.messages),
                "status": self.state,
                "error": self.error,
                "speak": self.speak,
                "listen": self.listen,
                "switching": self.switching,
                "audioAvailable": audio_switch.available(self.app),
                "activity": list(self.activity),
                "approvals": list(self.approvals.values()),
                "partial": self.partial,
                "latency": {
                    **self.latency,
                    # Time from the end of what was said (or typed) to the
                    # first sound of the reply, as the mind measured it.
                    **(
                        {"speech_ms": self.node.latency["First audio"]}
                        if self.voice and self.speak and "First audio" in self.node.latency
                        else {}
                    ),
                },
                "model": getattr(getattr(self.runtime, "config", None), "model", ""),
                "packVersion": self.avatar.manifest.get("version", ""),
                "workspace": str(getattr(self.runtime, "workspace", "")),
                "configuration": str(CONFIG_PATH),
                "dataDirectory": str(DATA_ROOT),
            }

    def close(self):
        self.closed = True
        self.stop()
        if self.audio_worker and self.audio_worker.is_alive():
            self.audio_worker.join(timeout=5)
        for topic, fn in self.bindings:
            self.bus.unsubscribe(topic, fn)
        if self.paused:
            stt.pause(self.app, False)
