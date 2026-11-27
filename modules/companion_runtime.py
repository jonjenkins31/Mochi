"""Mochi policy/tools around the public JaegerAgent engine, never a second loop."""

import json, os, queue, signal, subprocess, threading, time, uuid, tempfile
from pathlib import Path
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field
from jaeger_agent import (
    JaegerAgent,
    ToolDef,
    AgentCallbacks,
    AgentActivity,
    AgentRequest,
    AgentState,
    ChatReply,
    ToolEvent,
    TurnResult,
    MindNode,
    LocalLlamaAdapter,
)
from jaeger_agent.core.runtime import DefaultAgentRuntime

from core.paths import DATA_ROOT

ROOT = DATA_ROOT


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Empty(Args):
    pass


class PathArgs(Args):
    path: str = Field(default=".", max_length=500)


class WriteArgs(Args):
    path: str = Field(max_length=500)
    text: str = Field(max_length=100000)


class RememberArgs(Args):
    key: str = Field(max_length=100)
    value: str = Field(max_length=2000)


class RecallArgs(Args):
    key: str = Field(default="", max_length=100)


class PerformArgs(Args):
    action: str = Field(max_length=80)


class CommandArgs(Args):
    command: str = Field(min_length=1, max_length=4000)


class BusSpeaker:
    """Where the agent's voice goes: the app's audio driver, over the bus.

    The agent opens no sound card. This is one of its `outputs`
    (`play`/`wait`/`stop`, see jaeger_agent.core.audio): each chunk is
    published on /act/speaker/pcm, where audio_io plays it and the
    avatar's mouth reads it.
    """

    def __init__(self, publish):
        self.publish = publish
        self.on = False  # Speech off: the agent still answers, in text only.
        self.idle = threading.Event()
        self.idle.set()
        self.queued_s = 0.0

    def play(self, chunk, rate):
        if not self.on:
            return
        from jaeger_os import topics

        # The voice hands over a float32 mono array; the bus carries bytes.
        self.idle.clear()
        self.queued_s += chunk.size / rate
        self.publish(
            topics.AudioOutFrame(
                samples=chunk.astype("<f4", copy=False).tobytes(),
                sample_rate=int(rate),
                correlation_id="mind",
            )
        )

    def wait(self):
        # The driver says when the last sample has played. The ceiling is so
        # a driver that is off cannot hold a turn open for ever.
        self.idle.wait(self.queued_s + 5)
        self.queued_s = 0.0

    def stop(self):
        from jaeger_os import topics

        self.publish(topics.SpeakerStop())
        self.queued_s = 0.0
        self.idle.set()

    def on_state(self, msg):
        if getattr(msg, "state", "") != "playing":
            self.idle.set()


class VoiceMind(MindNode):
    """The agent with sound in and sound out, on Mochi's bus.

        in   /sense/mic/pcm   the microphone, from audio_io
             /act/chat        typed text
        out  /act/speaker/pcm the voice, to audio_io
             /sense/chat      the reply as text
             /sense/stt/transcript  what it heard you say
             /sense/agent_state

    The app owns the microphone and the speaker (audio_io); the agent owns
    hearing, the model and the voice, and takes hearing and voice from
    whichever Jaeger modules fill the stt and tts slots. Every turn, typed
    or spoken, goes through the agent's one voice loop, so a spoken reply
    starts on its first finished sentence.

    Everything is loaded once at start (model, voice, hearing), so the
    first turn pays for none of it. If the voice loop cannot load, typed
    chat still works and `voice_error` says why.
    """

    voice_loop = True
    HEARING = "large-v3-turbo"

    def setup(self):
        from jaeger_os import topics
        from jaeger_agent.core.messages import CHAT_INPUT_TOPIC

        self.runtime = create_runtime(bus=self.bus, config=dict(self.config))
        self.engine = None
        self.voice_error = ""
        self.parts = {}
        self.latency = {}
        self.session = str(self.config.get("session_key", "default"))
        self.work = queue.Queue()
        self.busy = threading.Event()
        self.speaker = BusSpeaker(self.publish)
        self._typed = False
        self._turn = self.session
        self._shown = ""
        self.subscribe(CHAT_INPUT_TOPIC, self._on_chat)
        self.subscribe(topics.SENSE_MIC_PCM, self._on_mic)
        self.subscribe(topics.ACT_SPEAKER_STATE, self._on_speaker)
        self.worker = threading.Thread(target=self._run, daemon=True, name="mind")
        self.worker.start()

    # -- the app's side ----------------------------------------------------
    def prepare(self, session):
        """Warm the model for `session`. Returns when it can answer."""
        done = threading.Event()
        self.work.put(("warm", done, session))
        done.wait()

    def set_speech(self, on):
        self.speaker.on = bool(on)
        if self.engine is not None:
            self.engine.config = self.engine.config.model_copy(
                update={"output_mode": "speech" if on else "text"}
            )

    def interrupt(self):
        if self.engine is not None:
            self.engine.force_listen()
        else:
            self.runtime.interrupt(session_key=self._turn)

    # -- bus in ------------------------------------------------------------
    def _on_chat(self, msg):
        text = (getattr(msg, "text", "") or "").strip()
        if not text:
            return
        if self.engine is not None and self.engine.speaking.is_set():
            self.engine.force_listen()  # typed over a spoken reply: stop it, then answer
        self.work.put(("text", text, getattr(msg, "session", "") or self.session))

    def _on_speaker(self, msg):
        self.speaker.on_state(msg)

    def _on_mic(self, msg):
        # ponytail: assumes the driver captures at 16 kHz, which is what the
        # manifest sets. Resample here if a driver ever captures at another rate.
        if self.engine is not None:
            self.work.put(("audio", msg.samples, ""))

    def _drain(self):
        """Drop queued microphone sound; keep everything else in order."""
        keep = []
        while True:
            try:
                item = self.work.get_nowait()
            except queue.Empty:
                break
            if item is None or item[0] != "audio":
                keep.append(item)
        for item in keep:
            self.work.put(item)

    # -- the one worker ----------------------------------------------------
    def _run(self):
        started = time.monotonic()
        try:
            self.engine = self._build()
            self.engine.load()
            self.parts = {
                "voice": dict(self.engine.node_tts.info),
                "hearing": dict(self.engine.node_stt.info),
                "load_s": round(time.monotonic() - started, 1),
            }
            print(f"[mind] voice loop ready: {self.parts}", flush=True)
        except Exception as exc:
            self.engine = None
            self.voice_error = f"Voice and hearing are unavailable ({exc}); text chat still works."
            print(f"[mind] {self.voice_error}", flush=True)
        while (item := self.work.get()) is not None:
            kind, value, session = item
            self.busy.set()
            try:
                self._do(kind, value, session or self.session)
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                self._publish_state("error", error)
                self.publish(ChatReply(text=f"(turn failed: {error})", session=self._turn))
                self._publish_state("idle")
            finally:
                self.busy.clear()

    def _build(self):
        from jaeger_agent.core.config import MultimodalConfig
        from jaeger_agent.core.engine import GemmaMultimodal

        mode = "speech" if self.speaker.on else "text"
        config = {
            "audio_mode": "plain",
            "output_mode": mode,
            # ponytail: no wake phrase. The agent's wake names are its own
            # ("hey jaeger"), not Mochi's, so the Microphone switch is what
            # says who is being addressed. Wake phrases come back when the
            # agent takes them as a setting.
            "wake_required": False,
            "stt_model": str(self.config.get("hearing") or self.HEARING),
            "session_key": self.session,
        }
        if self.config.get("voice"):
            config["kokoro_voice"] = str(self.config["voice"])
        engine = GemmaMultimodal(
            on_event=self._event,
            play=False,
            audio_mode="plain",
            output_mode=mode,
            runtime=self.runtime,
            outputs=[self.speaker],
            config=MultimodalConfig(**config),
        )
        engine.drain_input = self._drain
        return engine

    def _do(self, kind, value, session):
        engine = self.engine
        if engine is not None and engine.node_llm.session_key != session:
            engine.node_llm.switch(session)
        self._turn = session
        if kind == "warm":
            try:
                self.runtime.prepare(session)
            finally:
                value.set()
        elif kind == "audio":
            self._typed = False
            engine.push_audio(memoryview(value).cast("f"))  # float32 samples
        elif engine is not None:
            self._typed = True
            engine.send_text(value)
        else:  # no voice loop: the plain text turn
            self._publish_state("thinking")
            result = self.runtime.run_turn(value, session_key=session)
            error = getattr(result, "error", "")
            self.publish(
                ChatReply(
                    text=f"(agent error: {error})" if error else result.text,
                    session=session,
                )
            )
            self._publish_state("idle")

    # -- the agent's events, onto the bus ----------------------------------
    def _event(self, e):
        if e.kind == "state":
            self._publish_state(
                {"thinking": "thinking", "speaking": "speaking",
                 "transcribing": "listening", "hearing you": "listening"}.get(e.text, "idle")
            )
        elif e.kind == "user" and not self._typed:
            from jaeger_os import topics

            self.publish(topics.Transcript(text=e.text, is_final=True))
        elif e.kind == "assistant":
            self.publish(ChatReply(text=e.text, session=self._turn))
        elif e.kind == "submitted":
            self.latency = {}  # a new turn: the last one's timings are over
        elif e.kind == "latency":
            self.latency[e.text] = round(float(e.data or 0))
            print(f"[mind] {e.text}: {self.latency[e.text]} ms", flush=True)
        elif e.kind == "status":
            print(f"[mind] {e.text}", flush=True)

    def _publish_state(self, state, detail=""):
        if state != self._shown or detail:
            self._shown = state
            self.publish(AgentState(state=state, detail=detail, session=self._turn))

    def teardown(self):
        # Order matters: stop the turn, let the worker finish, THEN release
        # the model. A model still loaded when the process exits makes
        # llama.cpp abort ("Python quit unexpectedly"), so a step that fails
        # must not skip the ones after it.
        engine = self.engine
        steps = [engine.force_listen] if engine is not None else []
        steps += [lambda: self.work.put(None), lambda: self.worker.join(timeout=10)]
        steps += [engine.close if engine is not None else self.runtime.close]
        for step in steps:
            try:
                step()
            except Exception as exc:  # noqa: BLE001
                print(f"[mind] while stopping: {type(exc).__name__}: {exc}", flush=True)

    def health(self):
        result = super().health()
        part = lambda p: " · ".join(
            str(p[k]) for k in ("model", "compute", "module", "version") if p.get(k)
        )
        result.update(
            # What the mind is made of, for its card in the dev view's map.
            inside={
                "hearing": part(self.parts.get("hearing", {})) or "not loaded",
                "model": str(self.config.get("model", "")),
                "voice": part(self.parts.get("voice", {})) or "not loaded",
            },
            voice_loop=self.engine is not None,
            voice_error=self.voice_error,
            speech=self.speaker.on,
            **self.parts,
            **{k.lower().replace(" ", "_") + "_ms": v for k, v in self.latency.items()},
        )
        return result


def make_node(bus, config):
    return VoiceMind(bus=bus, config=config)


def create_runtime(bus=None, config=None):
    return CompanionRuntime(bus=bus, config=config)


class CompanionRuntime(DefaultAgentRuntime):
    def __init__(self, *, bus=None, config=None, adapter=None):
        if adapter is None and (config or {}).get("provider") == "llama_cpp":
            cfg = config or {}
            adapter = LocalLlamaAdapter(
                model=cfg.get("model", "local"),
                model_path=cfg.get("model_path"),
                llama_kwargs={
                    "n_ctx": cfg.get("ctx", 8192),
                    "n_gpu_layers": cfg.get("gpu_layers", -1),
                },
                max_tokens=cfg.get("max_tokens", 512),
                temperature=cfg.get("temperature", 0.2),
                enable_thinking=False,
            )
        super().__init__(bus=bus, config=config, adapter=adapter)
        # The runtime is the mind node's own; the dev view files what it
        # publishes under that node, by this name.
        self.name = "mind"
        self.root = Path((config or {}).get("data_dir", ROOT)).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir(exist_ok=True)
        self.guard = threading.RLock()
        self.pending = {}
        self.process = None
        self.active_session = ""
        self.cancel = threading.Event()
        self.avatar = None
        self.metrics = {}
        self.ready = False
        self.load_error = ""
        self.notes = self.load("notes.json", {})
        self.running_session = ""

    def load(self, name, default):
        try:
            path = self.root / name
            if path.stat().st_size > 4_000_000:
                return default
            value = json.loads(path.read_text())
            return value if isinstance(value, type(default)) else default
        except (OSError, ValueError):
            return default

    def save(self, name, value):
        p = self.root / name
        with self.guard:
            fd, temporary = tempfile.mkstemp(prefix=p.name + ".", dir=self.root)
            tmp = Path(temporary)
            try:
                with os.fdopen(fd, "w") as output:
                    json.dump(value, output, ensure_ascii=False, indent=2)
                    output.flush()
                    os.fsync(output.fileno())
                tmp.replace(p)
            finally:
                tmp.unlink(missing_ok=True)

    def path(self, path):
        p = (self.workspace / path).resolve()
        if not p.is_relative_to(self.workspace):
            raise ValueError("Path must stay inside the Mochi workspace")
        return p

    def list_files(self, path="."):
        p = self.path(path)
        return [str(f.relative_to(self.workspace)) for f in sorted(p.iterdir())][:200]

    def read_file(self, path="."):
        p = self.path(path)
        if p.stat().st_size > 100000:
            raise ValueError("File exceeds 100 KB")
        return p.read_text()

    def write_file(self, path, text):
        if len(text.encode("utf-8")) > 100000:
            raise ValueError("File exceeds 100 KB")
        p = self.path(path)
        if p.exists() and not self.approve(
            "Replace file", {"path": str(p), "text": text}
        ):
            return {"ok": False, "error": "Replacement declined"}
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".mochi-write-", dir=p.parent)
        temporary = Path(name)
        try:
            with os.fdopen(fd, "w") as output:
                output.write(text)
                output.flush()
                os.fsync(output.fileno())
            temporary.replace(p)
        finally:
            temporary.unlink(missing_ok=True)
        return {"ok": True, "path": str(p), "bytes": p.stat().st_size}

    def remember(self, key, value):
        with self.guard:
            self.notes[key] = value
            self.save("notes.json", self.notes)
        return {"ok": True, "key": key}

    def recall(self, key=""):
        with self.guard:
            return (
                self.notes.get(key, "No saved memory for this key")
                if key
                else dict(self.notes)
            )

    def approve(self, title, detail):
        request_id = uuid.uuid4().hex
        event = threading.Event()
        entry = {"event": event, "allowed": False}
        with self.guard:
            self.pending[request_id] = entry
        self.bus.publish(
            AgentRequest(
                id=request_id,
                kind="approval",
                prompt=title + "\n" + json.dumps(detail, ensure_ascii=False),
                options=("Allow once", "Decline"),
                session=self.active_session,
            )
        )
        deadline = time.monotonic() + 120
        while not event.wait(0.1):
            if self.cancel.is_set() or time.monotonic() > deadline:
                break
        with self.guard:
            self.pending.pop(request_id, None)
        return entry["allowed"] and not self.cancel.is_set()

    def respond(self, request_id, allow):
        if type(allow) is not bool:
            raise ValueError("Approval must be boolean")
        with self.guard:
            entry = self.pending.get(request_id)
            if entry is None:
                raise ValueError("Approval expired")
            if entry["event"].is_set():
                raise ValueError("Approval already answered")
            entry["allowed"] = allow
            entry["event"].set()

    def run_command(self, command):
        if not self.approve(
            "Run system command",
            {
                "command": command,
                "cwd": str(self.workspace),
                "scope": "Runs with your user permissions; not a sandbox",
            },
        ):
            return {"ok": False, "error": "Command declined or cancelled"}
        process = subprocess.Popen(
            command,
            shell=True,
            cwd=self.workspace,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        self.process = process
        collected = bytearray()
        total = [0]
        excessive = threading.Event()

        def collect():
            while True:
                data = os.read(process.stdout.fileno(), 4096)
                if not data:
                    return
                total[0] += len(data)
                collected.extend(data[: max(0, 20000 - len(collected))])
                if total[0] > 1_000_000:
                    excessive.set()
                    return

        reader = threading.Thread(target=collect, daemon=True)
        reader.start()
        reason = ""
        try:
            deadline = time.monotonic() + 30
            while process.poll() is None:
                if self.cancel.wait(0.02):
                    reason = "Command cancelled"
                    break
                if excessive.is_set():
                    reason = "Command exceeded 1 MB output limit"
                    break
                if time.monotonic() > deadline:
                    reason = "Command timed out after 30 seconds"
                    break
        finally:
            # A tool command may not leave background descendants running.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            reader.join(timeout=2)
            process.stdout.close()
            self.process = None
        if excessive.is_set() and not reason:
            reason = "Command exceeded 1 MB output limit"
        return {
            "ok": process.returncode == 0 and not reason,
            "exit_code": process.returncode,
            "output": collected.decode(errors="replace"),
            "truncated": total[0] > len(collected),
            "error": reason,
        }

    def perform(self, action):
        if self.avatar is None:
            raise ValueError("Avatar not connected")
        self.avatar.expression(action)
        return {"ok": True, "action": action}

    def tools_for_companion(self):
        return [
            ToolDef(
                "perform",
                "Animate Mochi. Actions: squint_wink, pong, sleep_bubble, tongue, anger, speedometer, scare, tired, hearts_kiss, yawn, joy, wink, rest.",
                PerformArgs,
                self.perform,
                side_effect="write",
                check_fn=lambda: self.avatar is not None,
            ),
            ToolDef(
                "current_time",
                "Get the current local date and time.",
                Empty,
                lambda: datetime.now().astimezone().isoformat(),
                side_effect="read",
            ),
            ToolDef(
                "list_files",
                "List files in the Mochi workspace.",
                PathArgs,
                self.list_files,
                side_effect="read",
            ),
            ToolDef(
                "read_file",
                "Read a UTF-8 file from the Mochi workspace.",
                PathArgs,
                self.read_file,
                side_effect="read",
            ),
            ToolDef(
                "write_file",
                "Create a UTF-8 file in the Mochi workspace. Replacing a file asks the user.",
                WriteArgs,
                self.write_file,
                side_effect="write",
                interactive=True,
            ),
            ToolDef(
                "remember",
                "Save a fact or preference persistently when the user asks.",
                RememberArgs,
                self.remember,
                side_effect="write",
            ),
            ToolDef(
                "recall",
                "Retrieve saved facts. Empty key lists all memories.",
                RecallArgs,
                self.recall,
                side_effect="read",
            ),
            ToolDef(
                "run_command",
                "Execute a shell command after explicit approval. 30 second limit; cwd is the Mochi workspace. Use for computation and tasks beyond file tools.",
                CommandArgs,
                self.run_command,
                interactive=True,
                side_effect="external",
            ),
        ]

    def agent_for(self, session_key, *, system_prompt=""):
        if session_key not in self._sessions:
            callbacks = self._callbacks()
            # Emit completion only once the engine knows whether the tool
            # succeeded. A declined approval must never look like a success.
            callbacks.tool_progress = lambda name, phase, data: (
                self.bus.publish(
                    ToolEvent(name=name, phase="start", session=session_key)
                )
                if phase == "start"
                else None
            )
            callbacks.tool_done = lambda name, args, result, ok, error, elapsed: (
                self.bus.publish(
                    ToolEvent(
                        name=name,
                        phase="done" if ok else "error",
                        elapsed_s=elapsed,
                        session=session_key,
                        detail="" if ok else str(error or "Tool failed")[:500],
                    )
                )
            )
            callbacks.heartbeat = lambda elapsed: self.bus.publish(
                AgentActivity(
                    kind="waiting", text=str(round(elapsed, 1)), session=session_key
                )
            )
            agent = JaegerAgent(
                adapter=self.adapter,
                system_prompt=self.config.system_prompt or system_prompt,
                tools=self.tools_for_companion(),
                max_iterations=self.config.max_iterations,
                callbacks=callbacks,
            )
            saved = self.load("history.json", [])
            if isinstance(saved, list):
                agent.messages = self.history_tail(saved)
            self._sessions[session_key] = agent
        return self._sessions[session_key]

    @staticmethod
    def history_tail(messages):
        messages = [
            m
            for m in messages
            if isinstance(m, dict) and m.get("role") in ("user", "assistant", "tool")
        ]
        starts = [i for i, m in enumerate(messages) if m.get("role") == "user"]
        return messages[starts[-8] :] if len(starts) > 8 else messages

    def forget_conversation(self, session):
        self.clear_session(session)
        with self.guard:
            self.save("history.json", [])
            self.save("transcript.json", [])

    def run_turn(self, text, *, session_key="default", on_delta=None):
        """One turn. The reply streams to the chat (/sense/activity) and to
        `on_delta`, which is how the voice starts before the reply is done."""

        def stream(piece):
            self.bus.publish(
                AgentActivity(kind="delta", text=piece, session=session_key)
            )
            if on_delta is not None:
                on_delta(piece)

        self.active_session = session_key
        self.running_session = session_key
        self.cancel.clear()
        try:
            started = time.monotonic()
            result = super().run_turn(text, session_key=session_key, on_delta=stream)
            agent = self._sessions.get(session_key)
            self.metrics = {
                "turn_ms": round((time.monotonic() - started) * 1000),
                "model": self.config.model,
                "provider": self.config.provider,
                "tool_count": len(self.tools_for_companion()),
            }
            if agent and not self.cancel.is_set():
                with self.guard:
                    self.save("history.json", self.history_tail(agent.messages))
                # Cut the live history in blocks, not every turn: dropping the
                # oldest exchange moves everything after it, and the model then
                # re-reads the whole conversation before its first word (about
                # half a second here). 12 turns allowed, cut back to 8.
                if sum(m.get("role") == "user" for m in agent.messages) > 12:
                    agent.messages = self.history_tail(agent.messages)
            return result
        finally:
            self.running_session = ""
            if self.cancel.is_set():
                self.clear_session(session_key)

    def run_multimodal_turn(
        self, content, *, text, system_prompt="", session_key="default", on_delta=None
    ):
        # ponytail: the voice loop's turns are text turns here. Pass `content`
        # through when a camera image is ever attached to a turn.
        return self.run_turn(text, session_key=session_key, on_delta=on_delta)

    def steer(self, text):
        # New UI turns are queued by the public bridge, never injected into a cancelled turn.
        return False

    def interrupt(self, *, session_key):
        self.cancel.set()
        with self.guard:
            for entry in self.pending.values():
                entry["event"].set()
        super().interrupt(session_key=session_key)
        if session_key != self.running_session:
            self.clear_session(session_key)

    def prepare(self, session_key):
        try:
            self.load_error = ""
            self.warmup(session_key=session_key)
            self.read_ahead(session_key)
            self.ready = True
        except Exception as exc:
            self.load_error = str(exc)

    def read_ahead(self, session_key):
        """Have the model read the saved conversation now, not inside the
        first turn. `warmup` covers the system prompt and tools only."""
        agent = self._sessions.get(session_key)
        adapter = getattr(agent, "primary_adapter", None)
        if not agent or not agent.messages or not hasattr(adapter, "format_messages"):
            return
        try:
            adapter.call(
                adapter.format_messages(
                    [*agent.messages, {"role": "user", "content": "ready"}],
                    list(agent.tools),
                    agent.system_prompt,
                ),
                threading.Event(),
                stale_timeout=None,
                max_tokens=1,
                temperature=0.0,
            )
        except Exception as exc:  # noqa: BLE001 - a slower first turn, not a failure
            print(f"[mind] could not read the conversation ahead: {exc}", flush=True)

    def close(self):
        self.interrupt(session_key=self.active_session)
        super().close()
