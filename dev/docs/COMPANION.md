# Mochi standalone companion

A frozen macOS ARM64 candidate now bundles the runtime independently of the venv.
See [5.3.0-rc.1 release status](RELEASE_READINESS.md). The commands below describe
the source-development and Qt fallback paths.

A Rust/Tauri host is now available alongside Qt: see [Rust desktop host](RUST_DESKTOP.md).

## Launch on macOS

From the Mochi repository:

```sh
./setup.sh
venv/bin/python main.py
```

The React UI is compiled locally by setup when npm is installed. Python hosts
one native Qt window; no browser, development server, JaegerAvatar server or
LM Studio process is required. Node/npm is only needed to build the UI. The
current development launch uses this repository's venv; it is not yet a signed,
portable macOS installer.

Default local weights: `~/.cache/jaeger/models/Qwen_Qwen3-1.7B-Q4_K_M.gguf`.
This file is already installed on the verified Mac. Set `[config.mind] model_path`
in avatar.toml for a different GGUF; weights are not committed or downloaded
silently. Model warm-up is visible before Send is enabled. A smaller model gives
fast responses but cannot be expected to match a large model's task reliability.

A local double-click launcher can be rebuilt with
`venv/bin/python dev/tools/build_macos_launcher.py`. It creates `dist/Mochi.app`
pointing to this checkout and venv, and logs to `.mochi/desktop.log`. It is not
portable to another computer or location without rebuilding.
The builder requires Apple's Command Line Tools (`clang`). Its small native
launcher starts the Python UI in a fresh process session; a shell-based `.app`
launcher produced a blank QtWebEngine page and is not used. The local launcher
was exercised through macOS LaunchServices, including interactive clip playback.

## Ownership

- JaegerAgent: existing public agent loop, local llama.cpp adapter and tool dispatch.
  `modules/companion_runtime.py` supplies app policy, explicit tools and persistence
  through the supported runtime factory. It does not copy the agent engine.
- JaegerAvatar: shared procedural 3D shell, live eyes and ten idealized Mochi clips.
- JaegerKokoroTTS: speech synthesis (`af_heart`), warmed in the background.
- JaegerWhisperSTT: local hearing. Assistant mode uses wake gating and pauses
  recognition during speech to avoid answering its own voice.
- JaegerOS: supervision, typed bus and the one microphone/speaker driver.
- Mochi: React/TypeScript UI, native window, conversation routing and approvals.

The microphone starts off. Turn on Microphone to listen; assistant mode expects
its configured wake phrase (see core/voice_modes.py). Voice starts off as a
routing choice even though Kokoro prewarms. Turning Voice on waits for model
readiness rather than presenting a ready button while the model is still loading.
Stop cancels the agent, pending approvals, synthesis, queued playback and acting.

## Agent work and memory

Eight explicit tools: current_time, list_files, read_file, write_file, remember,
recall, run_command and perform. Files live in `.mochi/companion/workspace`.
File tools reject parent traversal and symlink escapes. Creating a new workspace
file is direct; replacing one asks approval. Every shell command requires an
Allow once or Decline decision and shows its text and working directory.
Shell commands execute with the user's permissions, **not in a sandbox**. They
have a 30-second timeout and stop with the agent. No approval silently persists.

Notes, transcript and bounded complete conversation turns persist under
`.mochi/companion/` (gitignored). New starts a fresh conversation but preserves
saved notes and work files. The UI shows tool activity and measured reply/voice
latency. There is one STT-to-chat route: the app wraps the mind node bus so the
agent's generic transcript subscriber cannot bypass wake/echo gating or duplicate
an accepted utterance.

## Expressive avatar release

`avatar.lock.json` pins Mochi pack/runtime **0.2.1** and the SHA-256 of its checksum
manifest. Only this version is selected for the app/build; previous local bundles
can be retained under `.mochi/rollback` and are not shipped by the UI builder.

Included: squint_wink, pong, sleep_bubble, tongue, anger, speedometer, scare,
tired, hearts_kiss and yawn. These are the author's complete idealized vector
clips, not references to videos. Manual buttons, the selector and the agent's
perform tool use the same controller. Their original 24 fps timing is retained
inside the independent render loop. Expiry and Stop return to live eyes.

0.2.1 fixes canvas-state leakage when a clip ends and the live face resumes.
The producer owns the fix; consumer bundles are never patched in place. Pack
version, runtime version and control-schema version are separate concepts.
Compatible asset/control additions bump the minor release; renderer fixes bump
patch. A breaking control contract requires its own schema version change.

## Verification and limits

Run deterministic tests:

```sh
venv/bin/python -m pytest dev/tests/test_companion_tools.py dev/tests/test_avatar_conversation.py dev/tests/test_avatar_runtime.py dev/tests/test_v5_composition.py -q
npm --prefix desktop-ui run build
```

Real local-model acceptance (uses an isolated temporary workspace; audio options
play test speech through the physical speaker):

```sh
venv/bin/python dev/tools/verify_companion.py --audio --hearing
```

Evidence is in `dev/evidence/avatar-integration/companion-acceptance.json`.
Checks assert actual tool calls and output files, not merely plausible replies.
The hearing check transcribes resampled generated speech through Whisper base.en;
it does not measure room microphone recognition or wake-word accuracy. Native UI
acceptance also exercises actions, chat, audio routing and approval presentation.

Measurements are individual local samples, not percentile guarantees. Cold model
loading is separate from warm-turn latency. Full-duplex spoken interruption,
robot pixel output, broad unattended task reliability, long-session soak testing
and a clean-machine signed installer remain unqualified. The supported live
conversation mode is half-duplex with explicit Stop and wake-gated listening.

### Native acceptance findings

The native window completed a combined current_time + perform request and spoke
its result. A shell request showed the exact `printf MOCHI_APPROVAL_TEST` command,
waited for Allow once, then returned its actual output. Stop cancelled an earlier
pending approval. A completed clip returned to normally sized live eyes in 0.2.1.
The transcript survived restart. A native microphone startup exposed a slow-factory
race in JaegerOS ThreadHandle; its fix treats factory construction as alive and
serializes start/stop, with regression tests for duplicate startup and failure.
Use the updated sibling JaegerOS checkout until that change is released upstream.
After the fix, native microphone startup loaded each Whisper model once, reached
Listening, and was turned off again. This verifies lifecycle handling, not room
speech accuracy. All 46 targeted Mochi tests and 136 JaegerOS app tests passed.

Recorded local samples: tool tasks 0.49–0.65 seconds; one short warm spoken reply
started at 1.47 seconds including its 0.37-second model reply; another warm run
started at 0.68 seconds. A longer native two-tool spoken answer started at 3.46
seconds. A pending approval counts toward the displayed end-to-end reply time.
Whisper decoded the test speech in 0.70 seconds and heard “Mochi” as “Machi”.
These are measured examples, not an SLA or a claim of perfect recognition.
