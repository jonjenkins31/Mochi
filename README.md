> **Mochi is the hardware-robot template (November 30, 2026).** It is the
> foundation for building a robot on the Jaeger stack and the place every
> avatar pack is tested on real hardware. The November 26 archive notice is
> withdrawn. Design: [dev/docs/20261130_hardware_template_design.md](dev/docs/20261130_hardware_template_design.md).
>
> **Works today:** Mochi ships all 57 avatar packs in `avatars/` (copied from
> [Jaeger Avatar](https://github.com/JenkinsRobotics/JaegerAvatar), where packs
> are made, by `dev/tools/sync_avatars.py`). The animation engine
> (`jaeger-module-animation`) reads a pack folder directly and draws any of its
> looks into one video stream, at the size and frame rate the reader asks for:
> the 48 clip-style looks (images, sprites, GIFs, video, bitmaps, math) with its
> clip players, and the 59 live looks (2D and 3D rigs) with its renderer page
> on this machine's GPU. `venv/bin/python dev/tools/show_look.py vita/nori_demo`
> shows one in a window (`--list` names all 107; `--size 64` for a small panel).
> The clip-style looks are also in the older Qt app's pickers as `<pack>/<look>`.
>
> **Any pack as Mochi's avatar:** `./run.sh --avatar vita/nori_demo` (or
> `[config.player] avatar` in `avatar.toml`) wears that look with the agent
> speaking through it: who she is and her voice come from her pack, and the
> stage reads the same stream a hardware display would (`[config.stream]`
> sets its size and rate). Checked November 30 with the real agent: Vita
> answered in character, her mouth moved and the agent set her feeling.
> Without `--avatar` Mochi still wears its pinned bundle, whose mouth has
> vowel shapes that a pack look does not get from the engine yet.
>
> **Virtual players:** the Outputs page opens up to four looks side by side,
> each on a body and stream of its own, with a button for every emotion,
> reaction and action the look offers, and Pop out for a window of its own.
> A player cannot change the avatar: a test holds that.
>
> **Home, library, settings and the hardware output:** under the stage are
> the avatar's state and a button for every emotion and action she offers.
> The Avatar library lists all 57 packs; a look can be played in a virtual
> player or chosen as the avatar for the next start. `GET /hardware/stream`
> is the avatar's stream converted for a real panel (`hardware/panel.py`:
> size, brightness, gamma, colour order), shown on the Outputs page and
> calibrated on the Settings page while the app runs. No physical panel has
> been driven from it yet.
>
> **The agent has every tool:** `./run.sh` starts Jaeger Agent with its full
> tool set (107 tools, November 30; `--tools short` for the 22-tool core
> list, which loads about 30 s sooner).
>
> **Planned, not built:** a driver that puts the hardware stream on a
> physical panel; the audio stream beside the video; changing the avatar
> while the app runs; the 2 screen looks; the older Qt tools (the editors,
> show and timeline, modules, voice, hearing, vision) in the new UI; the
> renderers on WebGPU (they draw with WebGL today); moving what every robot
> needs (this screen, its server, the players, the hardware conversion) out
> of Mochi into Jaeger Agent and a hardware module.

**Run Mochi:** `./run.sh` opens Mochi in its own window: the face on the stage, a chat beside it, and the agent with its voice and hearing. The first run sets up the venv. `./run.sh --help` lists the options (`--browser`, `--no-window`, `--mute`, `--no-mic`).

> **Audiovisual pack 0.3.0:** all ten Mochi performances now include sound, with
> independent effects mute/volume and speech ducking. See [performance audio](dev/docs/PERFORMANCE_AUDIO.md).

> **Release candidate 5.3.0-rc.4 (macOS Apple Silicon):** a relocatable app now
> bundles the Rust host, React UI, Mochi avatar 0.2.1 and Python companion runtime.
> It passed relocated launch, animation, agent-tool and Kokoro playback checks.
> Setup & diagnostics now supports selecting an existing local GGUF model.
> Model caches are still required; signing, clean-install onboarding and release
> qualification remain. See [release status and build instructions](dev/docs/RELEASE_READINESS.md)
> and the [final testing checklist](dev/docs/FINAL_TESTING.md).

> **Rust desktop host:** React + Tauri now runs the Mochi companion through private local process pipes. Build the local macOS app with `venv/bin/python dev/tools/build_rust_desktop.py`. See [architecture, verification and deployment limits](dev/docs/RUST_DESKTOP.md). The Qt launcher remains available.

> **Standalone companion:** Mochi now runs JaegerAgent with an in-process local
> model, Kokoro voice, Whisper hearing, persistent memory/workspace, tool approvals
> and Mochi avatar pack 0.2.1 with all ten expressive clips.
> See [companion launch, capabilities and verified limits](dev/docs/COMPANION.md).

> **Desktop UI update:** the default Mochi avatar window now uses React/TypeScript
> inside a native desktop window. Build with `cd desktop-ui && npm ci && npm run build`,
> then run `venv/bin/python main.py` from this repository. Python still owns the
> agent and audio services. Use `main.py avatar-qt` for the previous interface.
> See [integration and build details](dev/docs/AVATAR_INTEGRATION.md).

# Mochi

A virtual character you can run.

> **Jaeger ecosystem identity**
> ID: `org.jenkinsrobotics.app.mochi` · Type: **application** ·
> Role: virtual-character workspace and module host

The default application is now the single-avatar 3D Mochi integration described
[below](#single-avatar-integration-november-2026). The following media-player
architecture remains available with `python main.py jaeger`.

Mochi v5 is a **JaegerOS workspace**. It owns no engine code: the face
is rendered by whichever module fills the `animation` slot, and
`jaeger.toml` is the whole composition.

```
/act/display/play  ──▶  animation module  ──▶  /act/display/frame  ──▶  window
```

The window is a subscriber that happens to have pixels in it. It never
calls the engine and never imports it — which is why the same engine
drives an LED matrix and JP01's face without a second code path.

## Run

```bash
./setup.sh                                  # needs python3.11
source venv/bin/activate
python3 main.py                             # the player
python3 main.py sim                         # no audio hardware
python3 main.py --nodes                     # what runs, and from where
python3 main.py jaeger --asset ~/clip.gif          # play any file
python3 main.py jaeger --character my-pack         # a specific pack
```

## Bringup variants

`main.py` is the launcher; the manifest is the argument — the same
shape as `ros2 launch <pkg> <file>`.

```
jaeger.toml   the real thing: face, audio driver, voice, hearing
sim.toml      the face alone — no device is opened
```

A variant that changes a **setting** should be a flag. One that
changes **which nodes exist** should not: a flag would have to reach
inside the composition and disable something, where a manifest just
describes a different composition.

`sim` is what you develop against. Opening the microphone takes 3.6s
on macOS, needs a permission grant, and a process killed mid-stream
can wedge CoreAudio until it is restarted — none of which is
interesting while you are working on a character pack or a tab.

## Layout

Same shape as JP01-CC01 — two projects built alike is what makes it a
standard.

```
main.py             JaegerApp(PROJECT_ROOT).run()
jaeger.toml         composition + inline settings for each node
core/               this project's own library code
interfaces/         the GUI — player.py
nodes/              nodes this project owns (JP01 has motor, videorx…)
modules/            imported modules, named by their real providers
characters/         character packs — drop a folder in, it plays
archive/            mochi-3.0 and mochi-v4, kept, never imported
```

Mochi is a workspace, **not a library**. Nothing imports it; you run it
from this directory. That is why `core/` and `interfaces/` can have
generic names — they never enter anyone's site-packages.

## Nothing you work on is hidden

Installed modules are the default and stay out of sight. When you need
to change one, copy it into `modules/` and yours wins — ROS's workspace
overlay, where `~/ws/src` beats `/opt/ros`. Same rule for characters:
`characters/` beats a module's bundled demo.

Every override is logged. Delete the folder to go back.

See `modules/README.md` for when **not** to use it.

## Characters

A pack is a folder with a `character.yaml` declaring its own
vocabulary — its expressions, its mouth states, its atlas geometry. The
engine knows sprite cells and has never heard of "happy"; Mochi reads
the mapping from the pack.

That boundary is enforced by a test: no feeling may appear as a string
literal in this project's source. Hardcode the word list and you have
written one character into the app forever.

Exporting a pack from Anima Studio into `characters/` is the
whole install step.

## Mochi 3.0 compatibility

All 26 Mochi 3.0 procedural scenes now run through JaegerAnimation,
including the repaired bars, Spotify bitmap, and non-blocking Game of Life
scene. Legacy MScript keyed `EVENT[...]` commands are stateful again.

```bash
python3 main.py --asset assets/math/wave_scene.py
```

## v5.2

The Chat tab talks to a real model. JaegerAgent fills the `mind` slot, and the
whole integration is two messages — `/act/chat` out, `/sense/chat` back — so
no prompt is assembled anywhere in this app and no provider is named outside
`modules/jaeger_agent.py`.

It is deliberately a **chatbot, not an agent**. JaegerAgent ships ~96 tools
that read files and run code; Mochi asks for the bare loop instead
(`JAEGER_AGENT_NO_TOOLS`, set in `main()`), because a desk character wants
conversation and ~96 tool schemas are ~15,000 tokens against a 4096-token
window. Weights load in-process — no server, no account, no API key, nothing
leaving the machine — and `model_path` is left blank in the manifest because
the integration finds a `.gguf` in the usual places. Point it somewhere
specific with `$JAEGER_GGUF`, or swap to LM Studio or Ollama by editing
`[config.mind]` and nothing else.

**Mochi boots as a messaging LLM.** You type, it answers, and no audio device
is opened: `audio_io`, `tts` and `stt` are declared in `jaeger.toml` but not
started, so "off" costs no model load and no recording indicator.

**Power is not routing**, and each node is switchable on its own:

| Question | Where |
|---|---|
| is the STT running? | **Hearing** tab — `Ears` |
| is the TTS running? | **Voice** tab — `Voice` |
| is the camera running? | **Vision** tab — `Eyes` |
| should what it hears be answered by the mind? | **Chat** — `Listen` |
| should the answer be said out loud? | **Chat** — `Speak replies` |

Run the STT to watch transcripts with no voice, or the TTS to audition a
Kokoro voice with no microphone in the room — neither needs the mind. Ticking
a Chat box still starts the node it needs (one click for "I want to talk"),
but turning one off belongs to the tab that owns it. All three tabs read their
switch position back from the supervisor instead of remembering the click,
which is why the same switch appears in two places and they never disagree —
[`core/audio_switch.py`](core/audio_switch.py) is the only thing that moves
them, and it owns the one part that cannot be split: the shared `audio_io`
driver, which must run while either engine does and must capture only while
the ears do.

**The voice loop is a named pipeline, not a pile of knobs.** Testing these
against a real microphone in a real room is what Mochi is for, so Chat has a
pipeline picker, and each entry is a whole composition taken from the
reference scripts in the project root:

| Mode | Shape | Needs |
|---|---|---|
| `assistant` | half duplex — wake phrase (`hey mochi`), mic **paused** while the character talks, 10s follow-up window so a conversation doesn't need the phrase every sentence | nothing extra |
| `chat` | full duplex — no wake phrase, every phrase is a turn, talk over the reply | `pip install speexdsp` for echo cancellation |

Adding a third is a dict in [`core/voice_modes.py`](core/voice_modes.py); every
value in it is a real field of the engine modules' own config, so a mode
composes them rather than reimplementing them.

`assistant` is the default because it needs no echo canceller. `chat` says so
in the log when `speexdsp` is missing rather than quietly feeding the reply
back into the microphone.

**It used to answer itself.** The engine ships three defences against hearing
its own voice and Mochi was calling none of them: `require_wake_word` sat at
its dataclass default of `False`, `self_speech_filter` was on but inert
because nothing ever called `remember_reply()`, and `set_paused()` — the mic
pause the reference script relies on — was never called at all. With a live
mic, no echo canceller and no wake phrase, a reply was transcribed, answered,
and the answer transcribed, forever. All three are wired now: the mode
configures the first two, and [`interfaces/chat.py`](interfaces/chat.py)
drives the pause off `/act/speaker/state`, because it is the only thing that
knows both when the speaker is playing and when a transcript is about to
become a turn.

Which ENGINE runs is the other two tabs' job. **Hearing** lists every
segmentation pipeline the STT module ships — `vad_segment`, `two_pass`,
`continuous`, `phrase_word`, `window`, `local_agreement` — reading its
registry rather than a copied list, and swapping one rebuilds the node,
because the mode is read once when the engine is constructed. **Voice** lists
Kokoro's voices; that one rides each request, so it applies to the next thing
said with no restart, and Chat's spoken replies use the same choice.

The default is `vad_segment`, not the module's own `two_pass`: two_pass
publishes each utterance twice — the fast pass and the accurate re-decode,
both `is_final` — and a chatbot asked the same question twice answers it
twice. It is still in the picker, and worth switching to once the module emits
one final per phrase.

The **Windows** tab restores the standalone interfaces that existed across
Mochi 3.0 and v4. Current-bus versions of the popup player, media player,
virtual display, and performance monitor open in-process. The 19 original
standalone windows remain launchable as isolated visual references until the
later consolidation pass.

The popup player is skinnable again. Its persisted controls live in
`assets/player_settings.yaml`, while every folder under `assets/skins/` can
declare a bezel image and `screen_bbox` in `skin.yaml`. The included TV 1 skin
uses the original Mochi artwork. Open it from **Face → Pop-out player** or
**Windows → Popup player settings**.

The mouth-state axis is what makes it work: hold an expression,
alternate the row, and you have a talking face.

`./setup.sh` installs the framework plus the four current providers — face,
voice, ears, and mind. There is no opt-in flag: a character that shows a face,
speaks, listens, and answers is the current app. Kokoro does pull torch the
first time (~2 GB, a few minutes); after that it is cached and setup takes
seconds.

The `tts`, `stt` and `mind` nodes stay `optional = true` — that is about
RUNTIME, not install. A Pi with no speaker should still boot the face
instead of refusing to start. When a slot is empty, the startup report
and `--nodes` name the package that fills it:

```
  tts          tts         not installed          pip install jaeger-kokoro-tts
```

That package name is an install hint. Runtime module discovery still selects
the installed provider for the slot, while the Interface's Modules tab shows
the exact provider import that was selected.

## Single-avatar integration (November 2026)

`python main.py` now starts the live 3D Mochi surface from a self-contained
Jaeger Avatar bundle. It includes only Mochi, with expressions, eye reactions,
gaze and speech-envelope control; the existing agent and Kokoro remain separate.
`python main.py avatar-sim` exercises the face without an agent or audio devices.
Use `python main.py jaeger` for the previous multi-character editor/player.
The old `characters/` directory is preserved but is not loaded by the new surface.

The default native avatar uses JaegerAgent's public factory with local LM Studio.
See [integration and control contract](dev/docs/AVATAR_INTEGRATION.md) for setup,
versioned messages, bundle updates, tests and desktop-versus-hardware boundaries.
