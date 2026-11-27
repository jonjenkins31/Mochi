import json, math, struct
from types import SimpleNamespace
from modules.jaeger_avatar import Session, SpeechEnvelope, verify_bundle
from modules import jaeger_animation
from jaeger_os import topics
import pytest


class Bus:
    def __init__(self):
        self.subs = {}

    def subscribe(self, t, f):
        self.subs.setdefault(t, []).append(f)

    def unsubscribe(self, t, f):
        self.subs[t].remove(f)

    def publish(self, m):
        for f in self.subs.get(m.topic, []):
            f(m)


@pytest.fixture
def session():
    s = Session(Bus())
    yield s
    s.close()


def test_bundle_contains_one_avatar():
    m = verify_bundle()
    assert m["avatar"] == "mochi"
    assert m["representation"] == "procedural_3d"
    assert "look_left" in m["actions"]


def test_chat_dispatch_uses_shared_controller(session):
    jaeger_animation.play(session.bus, session.character, "joy")
    assert session.controller.snapshot()["emotion"] == "joy"
    jaeger_animation.play(session.bus, session.character, "wink")
    assert session.controller.snapshot()["reaction"] == "wink"
    jaeger_animation.play(session.bus, session.character, "look_left")
    assert session.controller.snapshot()["gaze"] == [-1, 0]


def test_control_rejects_stale_wrong_avatar_and_nonfinite(session):
    c = session.controller
    now = [10000.0]
    c.clock = lambda: now[0]
    msg = {
        "schema": "avatar-control/v1",
        "avatar": "mochi",
        "session": c.session,
        "seq": 1,
        "issued_at_ms": now[0],
        "ttl_ms": 500,
        "op": "gaze",
        "value": [0.4, 0],
    }
    session.bus.publish(
        topics.DisplayCommand(adapter="jaeger-avatar", params={"avatar_control": msg})
    )
    assert c.snapshot()["gaze"] == [0.4, 0]
    for bad in [
        msg,
        {**msg, "seq": 2, "avatar": "other"},
        {**msg, "seq": 2, "value": [math.nan, 0]},
        {**msg, "seq": 2, "op": "run_code"},
    ]:
        with pytest.raises(ValueError):
            c.accept(bad)
    now[0] += 501
    assert c.snapshot()["gaze"] == [0, 0]


def test_stop_and_speech_expiry(session):
    c = session.controller
    now = [1000.0]
    c.clock = lambda: now[0]
    c.send("speaking", True, 500)
    c.send("jaw", 0.6, 100)
    assert c.snapshot()["jaw"] == 0.6
    now[0] += 101
    assert c.snapshot()["jaw"] == 0
    c.send("reaction", "heart")
    c.send("stop")
    s = c.snapshot()
    assert not s["speaking"] and s["reaction"] == "" and s["emotion"] == "neutral"


def test_audio_envelope_waits_for_speaker_and_clears():
    e = SpeechEnvelope()
    e.append(
        SimpleNamespace(
            samples=struct.pack("<480f", *([0.1] * 480)), sample_rate=24000, channels=1
        )
    )
    assert e.sample(10) == 0
    e.playing(10)
    assert e.sample(10) == pytest.approx(0.7)
    assert e.sample(10.03) == 0
    e.clear()
    assert e.sample(10) == 0


def test_no_commands_over_http(session):
    import urllib.request, urllib.error

    url = session.start()
    root = url.split("/index.html")[0]
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(root + "/state")
    assert err.value.code == 403
    token = url.split("token=")[1]
    state = json.load(urllib.request.urlopen(root + "/state?token=" + token))
    assert state["avatar"] == "mochi"
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(
            urllib.request.Request(root + "/state?token=" + token, data=b"{}")
        )


def test_installed_release_has_all_ten_procedural_clips():
    from modules.jaeger_avatar import verify_bundle, BUNDLE

    m = verify_bundle()
    assert m["version"] == "0.3.3" and m["pack_version"] == "0.3.3"
    assert len(m["capabilities"]["clips"]) == 10
    for name, clip in m["capabilities"]["clips"].items():
        assert (
            BUNDLE / "avatar_runtime/public/performances/mochi" / f"{clip['id']}.js"
        ).is_file()
        assert m["actions"][name]["operation"] == "clip"


def test_clip_playback_expiry_and_stop(session):
    c = session.controller
    now = [1000.0]
    c.clock = lambda: now[0]
    session.expression("hearts_kiss")
    first = c.snapshot()
    assert first["clip"] == "hearts_kiss" and first["clip_started_at_ms"] == 1000
    session.expression("hearts_kiss")
    assert c.snapshot()["clip_seq"] > first["clip_seq"]
    now[0] += 17001
    assert c.snapshot()["clip"] == ""
    session.expression("pong")
    session.command("stop")
    assert c.snapshot()["clip"] == ""
    with pytest.raises(ValueError):
        session.command("clip", "not-installed")


def test_native_session_has_no_http_listener():
    s = Session(Bus(), serve=False)
    try:
        assert s.server is None
        s.expression('hearts_kiss')
        assert s.controller.snapshot()['clip'] == 'hearts_kiss'
        with pytest.raises(RuntimeError, match='native IPC'):
            s.start()
    finally:
        s.close()
