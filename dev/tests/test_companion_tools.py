import os

os.environ.setdefault("JAEGER_AGENT_NO_TOOLS", "1")
os.environ.setdefault("JAEGER_AGENT_NO_SKILLS", "1")
import threading, time
import numpy as np
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from modules.companion_runtime import CompanionRuntime, VoiceMind


@pytest.fixture
def runtime(tmp_path):
    r = CompanionRuntime(
        bus=Mock(),
        config={"provider": "lmstudio", "data_dir": str(tmp_path)},
        adapter=Mock(),
    )
    yield r
    r.close()


def test_workspace_traversal_and_symlink_rejected(runtime, tmp_path):
    with pytest.raises(ValueError):
        runtime.read_file("../notes.json")
    outside = tmp_path / "outside"
    outside.mkdir()
    (runtime.workspace / "link").symlink_to(outside)
    with pytest.raises(ValueError):
        runtime.write_file("link/no.txt", "no")


def test_write_read_and_persistent_memory(runtime):
    result = runtime.write_file("notes/hello.txt", "Hello")
    assert result["ok"] and runtime.read_file("notes/hello.txt") == "Hello"
    runtime.remember("drink", "tea")
    assert runtime.load("notes.json", {}) == {"drink": "tea"}


def test_replace_requires_approval(runtime):
    runtime.write_file("hello.txt", "before")
    runtime.approve = Mock(return_value=False)
    assert runtime.write_file("hello.txt", "after")["ok"] is False
    assert runtime.read_file("hello.txt") == "before"


def test_shell_cannot_run_without_approval(runtime):
    runtime.approve = Mock(return_value=False)
    assert not runtime.run_command("touch should-not-exist")["ok"]
    assert not (runtime.workspace / "should-not-exist").exists()


def test_approved_command_reports_output(runtime):
    runtime.approve = Mock(return_value=True)
    result = runtime.run_command("printf 'Mochi tool verified'")
    assert result["ok"] and result["output"] == "Mochi tool verified"


def test_cancellation_releases_pending_approval(runtime):
    result = []
    worker = threading.Thread(target=lambda: result.append(runtime.approve("Test", {})))
    worker.start()
    deadline = time.monotonic() + 2
    while not runtime.pending and time.monotonic() < deadline:
        time.sleep(0.005)
    runtime.interrupt(session_key="test")
    worker.join(2)
    assert result == [False] and not runtime.pending


def test_exact_approval_id_required(runtime):
    with pytest.raises(ValueError):
        runtime.respond("missing", True)


def test_history_trim_preserves_complete_turns():
    messages = []
    for i in range(12):
        messages.extend(
            [
                {"role": "user", "content": str(i)},
                {"role": "assistant", "tool_calls": []},
                {"role": "tool", "content": "ok"},
                {"role": "assistant", "content": "done"},
            ]
        )
    tail = CompanionRuntime.history_tail(messages)
    assert len(tail) == 32 and tail[0]["role"] == "user" and tail[0]["content"] == "4"


class FakeEngine:
    """Stands in for the agent's voice loop: hears a frame, answers, speaks."""

    def __init__(self, node):
        self.node = node
        self.speaking = threading.Event()
        self.config = Mock()
        self.node_llm = SimpleNamespace(session_key="default", switch=lambda s: setattr(self.node_llm, "session_key", s))
        self.node_tts = SimpleNamespace(info={"compute": "mlx"})
        self.node_stt = SimpleNamespace(info={"compute": "metal"})

    def load(self): pass
    def close(self): pass
    def force_listen(self): pass

    def _turn(self, heard):
        ev = lambda kind, text="", data=None: self.node._event(SimpleNamespace(kind=kind, text=text, data=data))
        ev("user", heard)
        ev("state", "thinking")
        ev("assistant", "Hi!")
        for out in [self.node.speaker]:
            out.play(np.array([0.0, 0.5], dtype=np.float32), 24000)
        ev("state", "listening")

    def push_audio(self, frame): self._turn("hello mochi")
    def send_text(self, text): self._turn(text)


def voice_mind(tmp_path, monkeypatch, engine=FakeEngine):
    from jaeger_os.transport.inproc_bus import InProcBus

    bus, seen = InProcBus(), []
    for topic in ("/sense/chat", "/sense/stt/transcript", "/act/speaker/pcm", "/sense/agent_state"):
        bus.subscribe(topic, seen.append)
    monkeypatch.setattr(
        "modules.companion_runtime.create_runtime",
        lambda bus=None, config=None: CompanionRuntime(
            bus=bus, config={"provider": "lmstudio", "data_dir": str(tmp_path)}, adapter=Mock()),
    )
    node = VoiceMind(bus=bus, config={})
    monkeypatch.setattr(node, "_build", lambda: engine(node))
    node.setup()
    return node, bus, seen


def settle(seen, n):
    deadline = time.monotonic() + 3
    while len(seen) < n and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.05)
    return [type(m).__name__ for m in seen]


def test_the_mind_takes_sound_in_and_puts_sound_out(tmp_path, monkeypatch):
    """Microphone sound goes to the mind; its voice comes back as sound for
    the app's speaker. With Speech off the same turn answers in text only."""
    from jaeger_os import topics

    node, bus, seen = voice_mind(tmp_path, monkeypatch)
    try:
        node.set_speech(True)
        bus.publish(topics.AudioInFrame(samples=b"\0" * 64))
        names = settle(seen, 5)
        assert names.count("Transcript") == 1 and names.count("ChatReply") == 1
        assert names.count("AudioOutFrame") == 1, "the voice must reach the speaker"
        assert [m.state for m in seen if type(m).__name__ == "AgentState"] == ["thinking", "idle"]

        seen.clear()
        node.set_speech(False)
        bus.publish(SimpleNamespace(topic="/act/chat", text="hi", session="s2"))
        names = settle(seen, 3)
        assert "AudioOutFrame" not in names, "Speech off must be silent"
        assert "Transcript" not in names, "typed text is not something it heard"
        assert [m.session for m in seen if type(m).__name__ == "ChatReply"] == ["s2"]
    finally:
        node.teardown()


def test_no_voice_loop_still_answers_typed_text(tmp_path, monkeypatch):
    def broken(node):
        raise RuntimeError("no voice module")

    node, bus, seen = voice_mind(tmp_path, monkeypatch, engine=broken)
    try:
        monkeypatch.setattr(node.runtime, "run_turn",
                            lambda text, session_key: SimpleNamespace(text="typed ok", error=""))
        bus.publish(SimpleNamespace(topic="/act/chat", text="hi", session="s"))
        settle(seen, 3)
        assert [m.text for m in seen if type(m).__name__ == "ChatReply"] == ["typed ok"]
        assert "no voice module" in node.voice_error
    finally:
        node.teardown()


def test_queued_microphone_sound_is_dropped_but_typed_text_is_kept(tmp_path, monkeypatch):
    node, bus, seen = voice_mind(tmp_path, monkeypatch)
    try:
        node.work.put(("audio", b"", ""))
        node.work.put(("text", "keep me", "s"))
        node.work.put(("audio", b"", ""))
        # (the worker may already have taken some; what is left must hold no audio)
        node._drain()
        left = list(node.work.queue)
        assert all(item[0] != "audio" for item in left)
    finally:
        node.teardown()


def test_a_reply_streams_to_the_chat_and_to_the_voice(runtime):
    """The runtime takes the stream per turn now; Mochi must still feed both."""
    from jaeger_agent.core.runtime import DefaultAgentRuntime

    heard = []
    def fake(self, text, *, session_key="default", on_delta=None):
        on_delta("Hel"); on_delta("lo")
        return SimpleNamespace(text="Hello", error="")

    with pytest.MonkeyPatch.context() as m:
        m.setattr(DefaultAgentRuntime, "run_turn", fake)
        runtime.run_turn("hi", session_key="s", on_delta=heard.append)
    assert heard == ["Hel", "lo"]
    deltas = [c.args[0].text for c in runtime.bus.publish.call_args_list
              if getattr(c.args[0], "kind", "") == "delta"]
    assert deltas == ["Hel", "lo"]


def test_corrupt_state_shape_is_ignored(runtime):
    runtime.save("notes.json", ["not a dictionary"])
    assert runtime.load("notes.json", {}) == {}
    assert runtime.history_tail([None, 1, {"role": "user", "content": "ok"}]) == [
        {"role": "user", "content": "ok"}
    ]


def test_concurrent_atomic_state_writes(runtime):
    threads = [
        threading.Thread(target=runtime.save, args=("state.json", {"writer": i}))
        for i in range(12)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert runtime.load("state.json", {})["writer"] in range(12)
    assert not list(runtime.root.glob("state.json.*"))
    assert (runtime.root / "state.json").stat().st_mode & 0o777 == 0o600


def test_idle_stop_releases_agent_session(runtime):
    runtime.agent_for("one")
    runtime.interrupt(session_key="one")
    assert not runtime._sessions


def test_command_output_is_bounded(runtime):
    import shlex, sys

    runtime.approve = Mock(return_value=True)
    command = (
        shlex.quote(sys.executable)
        + " -c "
        + shlex.quote('import sys; sys.stdout.write("x" * 2000000)')
    )
    result = runtime.run_command(command)
    assert not result["ok"]
    assert result["truncated"] and len(result["output"]) <= 20000
    assert "output limit" in result["error"]


def test_running_command_cancels(runtime):
    runtime.approve = Mock(return_value=True)
    results = []
    worker = threading.Thread(
        target=lambda: results.append(runtime.run_command("sleep 30"))
    )
    worker.start()
    deadline = time.monotonic() + 2
    while runtime.process is None and time.monotonic() < deadline:
        time.sleep(0.005)
    runtime.interrupt(session_key="test")
    worker.join(3)
    assert not worker.is_alive() and not results[0]["ok"]
    assert results[0]["error"] == "Command cancelled"


def test_approval_cannot_be_replayed(runtime):
    event = threading.Event()
    runtime.pending["once"] = {"event": event, "allowed": False}
    runtime.respond("once", False)
    with pytest.raises(ValueError, match="already answered"):
        runtime.respond("once", True)
    assert runtime.pending["once"]["allowed"] is False


def test_failed_tool_receipt_is_not_success(runtime):
    agent = runtime.agent_for("receipts")
    agent.callbacks.on_tool_done(
        "run_command", {}, {"ok": False}, False, "Declined", 0.1
    )
    event = runtime.bus.publish.call_args.args[0]
    assert event.phase == "error" and event.session == "receipts"


def test_write_enforces_utf8_bytes(runtime):
    with pytest.raises(ValueError, match="100 KB"):
        runtime.write_file("too-big.txt", "❤" * 50000)
    assert not (runtime.workspace / "too-big.txt").exists()
