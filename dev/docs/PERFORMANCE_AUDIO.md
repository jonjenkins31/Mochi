# Mochi audiovisual performances — pack 0.3.0 / app 5.3.0-rc.4

The earlier clips were visual-only. Speech playback tests did not cover the
missing performance effects. This release adds original procedural Foley/synth
tracks to all ten clips, plus selected reactions and moods (25 PCM WAV assets).
These are authored cartoon sounds, not sampled commercial reference audio or
human vocal recordings. Kokoro remains the separate spoken-response engine.

## Controls

Effects start enabled at 75%. Clicking an expression unlocks Web Audio where the
webview requires a user gesture. The performance status names the track playing.
Effects mute/volume are remembered locally; zero volume is preserved. Speech
has its own toggle, labelled Speech to distinguish it from effects. Microphone
permission/capture is independent and is never enabled by performance playback.

Clip soundtracks use the same `clip_started_at_ms` as the renderer. Delayed asset
loading starts at the current offset rather than replaying the opening late.
Replaying a clip gets a new sequence and replaces its old audio. Stop, mute,
replacement and disposal cancel playback; cancellation also invalidates pending
loads. Speech playback ducks effects to 25% of their selected gain. Automatic
idle blinks do not generate constant noise.

## Pack ownership and deployment

Canonical assets: `JaegerAvatar/avatar-packs/mochi/assets/performance-audio`.
The canonical Mochi manifest declares their paths. Reproducible sound authoring:
`JaegerAvatar/scripts/build_mochi_audio.py` (numpy, deterministic seed).
The portable `PerformanceAudio` player lives in JaegerAvatar and is exported with
the single-avatar bundle. Mochi imports that exported player; it does not keep a
second sound implementation. The verified 0.2.1 renderer was preserved using the
builder's visual-baseline option, avoiding unrelated work in the upstream renderer.
The consumer lock now pins runtime/pack 0.3.0 and checksums include the sound files.

Effects play through Web Audio; Kokoro speech uses JaegerOS audio output. Both
are mixed by the desktop audio system. Effects are not currently routed through
the JaegerOS PCM bus/AEC reference. JP01/headless consumers must mount a compatible
player or route the same tracks through their mixer, with the same timing and
cancellation semantics. Adding assets alone does not wire every older demo.

## Verification

- 25 PCM files: valid mono 24 kHz/16-bit audio, declared durations, non-silent data,
  bounded peaks. All ten clips have a track.
- Portable-player regressions: clock offset, repeated-state deduplication,
  Stop, mute/unmute, replay replacement and cancellation during pending decode.
- JaegerAvatar: 27 JS tests, 27 Python tests, 56-pack validation and site checks.
- Mochi: 71 focused Python tests, two Rust tests and production TypeScript/UI build.
- Native app: pack 0.3.0 loaded; Hearts and speedometer entered their audio-playing
  states, mute reported Muted, Stop returned to Ready, and effects stayed enabled.

Perceived loudness and whether the authored cartoon sounds match the desired
character are listening-review items. This does not claim human-quality sighs,
laughs or yawns. Avoid calling a character complete based only on visual tests.
