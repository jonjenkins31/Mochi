"""Headless contract: conversation behavior does not depend on a Qt window."""

from types import SimpleNamespace
from unittest.mock import Mock, patch
import pytest
from core.avatar_conversation import Conversation


@pytest.fixture
def conversation():
    app = SimpleNamespace(bus=Mock(), supervisor=Mock())
    avatar = Mock()
    avatar.character.expressions = {"joy": {}, "wink": {}}
    avatar.manifest = {"activity": {"thinking": "thinking"}}
    with (
        patch.object(Conversation, "revoice"),
        patch("core.avatar_conversation.mind.ask", return_value=True),
    ):
        c = Conversation(app, avatar)
        yield c
        c.close()


def test_reply_drives_avatar_and_strips_marker(conversation):
    c = conversation
    c.send("Hello")
    c.reply(SimpleNamespace(session=c.session, text="[joy] Hi!"))
    c.avatar.expression.assert_called_once_with("joy")
    assert c.messages[-1]["text"] == "Hi!"


def test_other_session_is_ignored(conversation):
    c = conversation
    c.reply(SimpleNamespace(session="other", text="[joy] Hi!"))
    assert not c.messages
    c.avatar.expression.assert_not_called()


def test_stop_ignores_late_reply(conversation):
    c = conversation
    old = c.session
    c.stop()
    c.reply(SimpleNamespace(session=old, text="[joy] Late reply"))
    assert not c.messages
    c.avatar.command.assert_called_with("stop")


def test_unknown_marker_cannot_control_avatar(conversation):
    c = conversation
    c.reply(SimpleNamespace(session=c.session, text="[execute] Hello"))
    c.avatar.expression.assert_not_called()
    assert c.messages[-1]["text"] == "Hello"


def test_busy_and_oversized_input_rejected(conversation):
    c = conversation
    c.send("Hello")
    with pytest.raises(ValueError):
        c.send("Again")
    with pytest.raises(ValueError):
        c.send("x" * 8001)


def test_transcripts_dropped_while_speaking(conversation):
    c = conversation
    c.listen = True
    c.deaf_until = float("inf")
    c.transcript(SimpleNamespace(text="Echo", is_final=True))
    assert not c.messages


def test_reply_receipts_are_per_turn(conversation):
    c = conversation
    c.send("Do something")
    c.tool_event(
        SimpleNamespace(session=c.session, name="perform", phase="done", elapsed_s=0.1)
    )
    c.reply(SimpleNamespace(session=c.session, text="Done"))
    assert c.messages[-1]["tools"] == [{"name": "perform", "ok": True}]
    c.avatar.controller.snapshot.return_value = {"emotion": "neutral"}
    c.agent_state(SimpleNamespace(session=c.session, state="idle"))
    c.send("Hello")
    c.reply(SimpleNamespace(session=c.session, text="Hello"))
    assert c.messages[-1]["tools"] == []


def test_large_transcripts_stay_below_native_record_limit(conversation):
    import json

    c = conversation
    for _ in range(100):
        c.add("you", "\x01" * 8000)
    assert (
        len(json.dumps(list(c.messages), ensure_ascii=False).encode("utf-8")) < 520000
    )
    assert c.messages and len(c.messages) < 100


def test_audio_start_finishing_after_close_turns_devices_off(conversation):
    import threading, time
    from unittest.mock import patch

    c = conversation
    entered, release = threading.Event(), threading.Event()
    calls = []

    def switch(app, **kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            entered.set()
            release.wait(2)
        return ""

    with patch("core.avatar_conversation.audio_switch.switch", side_effect=switch):
        c.set_audio("listen", True)
        assert entered.wait(1)
        closer = threading.Thread(target=c.close)
        closer.start()
        deadline = time.monotonic() + 1
        while not c.closed and time.monotonic() < deadline:
            time.sleep(0.001)
        release.set()
        closer.join(2)
    assert not closer.is_alive() and c.listen is False
    assert calls[-1] == {"ears": False, "voice": False}


def test_failed_audio_start_rolls_back_and_reflects_actual_state(conversation):
    c = conversation
    with (
        patch('core.avatar_conversation.audio_switch.switch', side_effect=['Device unavailable', '']) as switch,
        patch('core.avatar_conversation.audio_switch.state', return_value=(False, False)),
    ):
        c.set_audio('listen', True)
        c.audio_worker.join(2)
        assert not c.switching and not c.listen
        assert 'Device unavailable' in c.error
        assert switch.call_args.kwargs == {'ears': False}


def test_closed_conversation_rejects_new_work(conversation):
    c = conversation
    c.close()
    with pytest.raises(ValueError, match='closing'):
        c.send('Hello')
    with pytest.raises(ValueError, match='closing'):
        c.set_audio('listen', True)


def test_prepare_failure_is_visible_and_late_completion_ignored(conversation):
    c = conversation
    c.runtime.prepare.side_effect = RuntimeError('Model load failed')
    c.prepare()
    assert c.state == 'error' and c.error == 'Model load failed'
    c.closed = True
    c.error = 'unchanged'
    c.prepare()
    assert c.error == 'unchanged'


def test_with_a_sound_in_sound_out_mind_nothing_is_relayed(conversation):
    """The mind hears and speaks for itself: what it heard is only shown,
    never sent again, and its reply is never handed to a second voice."""
    c = conversation
    c.voice = True
    c.listen = c.speak = True
    with (
        patch("core.avatar_conversation.mind.ask") as ask,
        patch("core.avatar_conversation.tts.say") as say,
    ):
        c.transcript(SimpleNamespace(text="hello mochi", is_final=True))
        assert c.messages[-1] == {**c.messages[-1], "role": "you", "text": "hello mochi"}
        assert c.state == "thinking"
        c.reply(SimpleNamespace(session=c.session, text="Hi!"))
        ask.assert_not_called()
        say.assert_not_called()
    assert [m["role"] for m in c.messages] == ["you", "mochi"]


def test_stop_reaches_the_mind_and_moves_it_to_the_new_session(conversation):
    c = conversation
    c.voice = True
    c.stop()
    c.node.interrupt.assert_called_once()
    assert c.node.session == c.session
