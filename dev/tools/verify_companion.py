"""Real local-model acceptance, isolated from the user's saved conversations."""

import os, sys, time, json, tomllib, tempfile
from pathlib import Path

os.environ["JAEGER_AGENT_NO_TOOLS"] = "1"
os.environ["JAEGER_AGENT_NO_SKILLS"] = "1"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from jaeger_os.app import JaegerApp
from modules.jaeger_avatar import Session
from core.avatar_conversation import Conversation
from core import voice_modes


def wait_for(predicate, seconds=90):
    deadline = time.monotonic() + seconds
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError("Acceptance timed out")
        time.sleep(0.05)


with tempfile.TemporaryDirectory(prefix="mochi-acceptance-") as temp:
    text = (ROOT / "avatar.toml").read_text()
    start = text.index("[[surface]]")
    end = text.index("[config.", start)
    text = (
        (text[:start] + text[end:])
        .replace('event_loop = "qt"', 'event_loop = "none"')
        .replace('ui = "pyside6"', 'ui = "none"')
    )
    text = text.replace('name = "mochi-avatar"', 'name = "mochi-acceptance"').replace(
        "org.jenkinsrobotics.app.mochi.avatar",
        "org.jenkinsrobotics.app.mochi.acceptance",
    )
    text = text.replace(
        "[config.mind]", "[config.mind]\ndata_dir = " + json.dumps(temp + "/data")
    )
    manifest = Path(temp) / "acceptance.toml"
    manifest.write_text(text)
    app = JaegerApp(manifest)
    voice_modes.apply(
        app.spec.inline_config, voice_modes.current(app.spec.inline_config)
    )
    avatar = None
    c = None
    report = []
    try:
        app.boot()
        avatar = Session(app.bus)
        c = Conversation(app, avatar)
        wait_for(lambda: c.state != "loading")
        assert not c.error, c.error
        for query, tool in [
            ("Use current_time to tell me the current local time.", "current_time"),
            (
                "Create a file called hello.txt containing exactly the three words Hello from Mochi (no punctuation). Use write_file.",
                "write_file",
            ),
            ("Remember my favorite test color is teal. Use remember.", "remember"),
            ("Use perform to play hearts_kiss.", "perform"),
            ("Read hello.txt using read_file and tell me its contents.", "read_file"),
            ("Use recall to retrieve my favorite test color.", "recall"),
            ("Use current_time again to get a fresh time now.", "current_time"),
            ("Use perform to play yawn now.", "perform"),
        ]:
            c.activity.clear()
            start = time.monotonic()
            c.send(query)
            wait_for(lambda: c.state != "thinking")
            actual = [e["name"] for e in c.activity if e["phase"] == "done"]
            row = {
                "query": query,
                "seconds": round(time.monotonic() - start, 3),
                "tools": actual,
                "reply": c.messages[-1]["text"],
            }
            report.append(row)
            print(json.dumps(row), flush=True)
            assert tool in actual, f"Expected tool {tool}, got {actual}"
        assert c.runtime.read_file("hello.txt") == "Hello from Mochi"
        if "--audio" in sys.argv:
            c.set_audio("speak", True)
            wait_for(lambda: not c.switching)
            assert not c.error, c.error
            # The driver and Kokoro own playback. Capture state/PCM evidence without a second speaker.
            from jaeger_os import topics

            pcm = []
            speaker = []
            app.bus.subscribe(
                topics.ACT_SPEAKER_PCM, lambda msg: pcm.append(msg.samples)
            )
            app.bus.subscribe(
                topics.ACT_SPEAKER_STATE, lambda msg: speaker.append(msg.state)
            )
            c.send("Say hello in one short sentence.")
            wait_for(lambda: c.state != "thinking")
            wait_for(lambda: bool(pcm) and "playing" in speaker)
            wait_for(lambda: speaker[-1] == "idle")
            print(
                json.dumps(
                    {
                        "audio_pcm_bytes": sum(map(len, pcm)),
                        "speaker_states": speaker,
                        "latency": c.latency,
                    }
                ),
                flush=True,
            )
            if "--hearing" in sys.argv:
                from modules import jaeger_kokoro_tts as tts
                import wave, struct, audioop

                pcm.clear()
                speaker.clear()
                tts.say(
                    app.bus,
                    "Hello, I am Mochi. I can help you with your work today.",
                    voice="af_heart",
                )
                wait_for(lambda: bool(pcm) and "playing" in speaker)
                wait_for(lambda: speaker[-1] == "idle")
                wav = Path(temp) / "voice.wav"
                values = [
                    max(-32768, min(32767, int(x[0] * 32767)))
                    for x in struct.iter_unpack("<f", b"".join(pcm))
                ]
                with wave.open(str(wav), "wb") as f:
                    f.setnchannels(1)
                    f.setsampwidth(2)
                    f.setframerate(16000)
                    f.writeframes(
                        audioop.ratecv(
                            struct.pack("<" + "h" * len(values), *values),
                            2,
                            1,
                            24000,
                            16000,
                            None,
                        )[0]
                    )
                from jaeger_whisper_stt.offline import OfflineTranscriber

                result = OfflineTranscriber("base.en").transcribe(wav)
                print(
                    json.dumps(
                        {"whisper_text": result.text, "decode_s": result.decode_s}
                    ),
                    flush=True,
                )
                assert "help" in result.text.lower() and "work" in result.text.lower()
        print("PASS: on-device agent tasks, persistence and clip dispatch", flush=True)
    finally:
        if c:
            c.close()
        if avatar:
            avatar.close()
        app.shutdown()
