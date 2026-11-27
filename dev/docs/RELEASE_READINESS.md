# Mochi 5.3.0-rc.1 — release qualification

The application release is 5.3.0-rc.1. The installed Mochi avatar pack remains
0.2.1; these are independent version numbers. This is a macOS Apple Silicon
candidate. Do not describe it as a public, notarized, multi-platform release.

## Improvements made during the release audit

### JaegerAgent (upstream owning repository)

- Health reporting no longer constructs an extra `default` agent session. Asking
  for status must not allocate an agent or restore history.
- The local llama.cpp tool-prose cache now keys on the actual schemas and
  descriptions. Replacing a tool's action enum while keeping its name no longer
  sends obsolete instructions to the model.
- 117 targeted adapter, runtime and verification-gate tests pass, including new
  regressions for both fixes. These fixes are local changes in `jaeger-agent`;
  the candidate must be built from this tested source until a release contains them.

### Mochi companion policy and lifecycle

- Atomic, private, fsynced state writes use unique temporary files and a lock.
- Workspace writes are atomic and limited by UTF-8 bytes, not character count.
- Shell output uses a bounded in-memory capture, with a 1 MB total output limit,
  20 KB returned text and a 30-second timeout. Stop kills the command group;
  background descendants cannot outlive the tool. Every invocation still needs
  explicit approval and runs with the user's privileges, not in a sandbox.
- An approval can be answered once; a repeated answer is rejected.
- Stop releases inactive sessions, and completed histories retain eight turns.
- Replies carry actual per-turn tool receipts. Failed/declined tools display as
  failures; ordinary model prose is not evidence that an action happened.
- The compact local model's prompt now requires fresh tool evidence for actions.
  Eight consecutive real-model tasks passed: time, file creation, memory write,
  expression, file read, memory recall, fresh time and another expression.
  This does not guarantee general-purpose agent reliability.
- Corrupt saved-state shapes are ignored rather than crashing the UI; restored
  messages are filtered. Transcript retention is bounded to 300 messages AND
  approximately 512 KB of encoded records, so long chats cannot overflow native IPC.
- Finishing an audio-start request after the window closes turns devices off.
  A missing agent reports an actionable error; Stop during model loading does not
  falsely advertise readiness.

## Build and preflight

Development prerequisites are Python 3.11, the installed Jaeger packages, Node/npm,
Rust/Cargo and Apple command-line tools. The frozen service build also requires
PyInstaller 6.x. Existing setup.sh remains a development bootstrap, not a pinned
release installer: it intentionally prefers sibling editable checkouts.

```sh
venv/bin/python -m core.doctor
venv/bin/python -m pytest dev/tests/test_companion_tools.py dev/tests/test_avatar_conversation.py dev/tests/test_desktop_commands.py dev/tests/test_avatar_runtime.py dev/tests/test_v5_composition.py -q
cargo test --locked --manifest-path desktop-ui/src-tauri/Cargo.toml
cargo clippy --locked --manifest-path desktop-ui/src-tauri/Cargo.toml -- -D warnings
venv/bin/python dev/tools/freeze_companion.py
venv/bin/python dev/tools/build_rust_desktop.py
venv/bin/python dev/tools/build_release.py
```

The assembler creates a new timestamped directory under `dist/releases`, never
replaces a previous candidate, and records hashes, package inventory, third-party
notices and source revisions with dirty-state flags. The candidate embeds the
Python executable, imported runtime libraries, UI and selected avatar. It does
not use a venv or mutable sibling repository at runtime.

Primary LLM/Kokoro/Whisper weights are not bundled; the linguistic resources
needed by Kokoro are included. Existing model caches on this Mac are used. A
model-provisioning flow for a first-time user remains a release gate, not an
implicit promise that the app works without downloads on an empty machine.

Packaged configuration and state belong under the platform application-data
location (`org.jenkinsrobotics.mochi.rust/companion` on this build). Configuration
is copied on first launch and preserved afterward. `MOCHI_CONFIG` and
`MOCHI_DATA_DIR` are operator overrides. Assets remain read-only in the bundle.
Development `.mochi/companion` state is not silently shipped or copied into a
release. Preserve/export it before any intentional migration.

## Evidence and remaining gates

Development-source checks: 65 focused Mochi tests; 117 JaegerAgent tests; Rust
validation tests; Clippy; TypeScript and production UI build. Real-model acceptance
uses a temporary workspace, not the user's notes. Packaging tests must use the
frozen executable, including actual audio, not merely successful import checks.

The first frozen audio test found missing language-tag/pronunciation resources.
Those are now explicit build inputs. After supplying them, the frozen service
passed expression/Stop/error/parent-exit checks and generated speech; one warm
sample measured 255 ms model response and 542 ms to speaker playback. These are
individual local measurements, not p95/p99 results.

The final recipe was rebuilt and assembled as
`dist/releases/5.3.0-rc.1-20261108-235650/Mochi.app`. All bundled file hashes in
`SHA256SUMS.json` were verified. A copy outside the checkout under `/tmp` passed
preflight and real speech acceptance with PATH restricted to `/usr/bin:/bin`.
The frozen process reported a first snapshot at 381 ms, response at 88 ms and
speech playback at 612 ms for one sample. It passed clip, Stop, invalid-command
and clean parent-pipe shutdown checks. Native LaunchServices launch displayed the
3D heart animation and completed current-time calls with tool receipts. Closing
the window left neither the native host nor companion process running.
This used existing model caches; it is not a clean-machine qualification.
The signing-identity check found zero valid identities on this machine.

Still required before public release:

- Clean-machine install with no developer caches; first-run model provisioning.
- Developer ID signing/notarization and validation of macOS microphone permission
  behavior on a new installation. Ad-hoc local execution is not that qualification.
- Distribution-specific dependency/license review. Inventory/notices are evidence,
  not a substitute for confirming redistribution requirements.
- Longer voice/interrupt/idle soak and repeatable latency/frame-time measurements.
- Broader compact-model task evaluation; do not equate the eight passing examples
  with reliable unattended work.
- Windows/Linux/browser/robot targets have independent gates; they are not covered
  by a successful macOS ARM build.

No remote publication or active Aether installation changes are part of this work.

## 5.3.0-rc.2 hardening pass (2026-11-09)

- Added Setup & diagnostics inside the companion window, including settings/log
  locations and local model selection. Only `config.mind.model_path` is changed;
  existing settings are preserved and writes are atomic/private. Invalid or
  obviously incomplete GGUF files are rejected without modifying configuration.
  Restart loads the selected model; compatibility is not inferred from its header.
- Failed audio startup now disables the requested channel and reconciles the UI
  with the audio stack's actual state. Closing rejects new chat/audio work; late
  preparation cannot rewrite a closed conversation's state.
- Send is disabled on agent failure/disconnection; form submission observes the
  same busy/loading/error guard as the button.
- Native backend logs rotate on launch after 5 MB (one previous log retained).
  This bounds retention across launches, not the size of an uninterrupted session.
- 71 focused Python tests pass, including missing/corrupt model selection, audio
  failure rollback, closed-service rejection and late preparation regressions.
  Rust validation tests, Clippy with warnings denied, TypeScript and UI build pass.
- The eight-task real-model acceptance passes again. A missing-model service test
  shows a visible error while expressions, Stop and configuration validation stay
  usable, and exits cleanly.

The user-facing acceptance steps are in [FINAL_TESTING.md](FINAL_TESTING.md).
Automated packaged acceptance results are recorded below when the candidate is built.

### rc.2 packaged acceptance

Candidate: `dist/releases/5.3.0-rc.2-20261109-002234/Mochi.app`.
`acceptance.json` beside the app contains the repeatable qualification results.
The qualification tool verified every packaged file hash and copied the bundle
outside the checkout, then ran it with `/usr/bin:/bin` as PATH and no venv/Python
path environment. Three frozen-service cycles each exercised all ten clips,
Stop, Kokoro playback, voice-off, invalid-command rejection and clean exit. The
first cycle also started and stopped the physical microphone/Whisper stack.
The frozen missing-model recovery test passed as well.

First snapshots: 440, 471, 422 ms. Speech playback latency samples: 1066, 379,
422 ms; model reply samples: 155, 89, 132 ms. These are three local samples,
not an endurance test or percentile benchmark, and do not measure speech quality
or room recognition accuracy. The native candidate's Setup & diagnostics panel
was visually checked after launch; saved conversation restored and audio started off.

Ready for final user acceptance **on the configured Apple Silicon Mac**. Public
release, new-machine provisioning and other-platform qualification remain gated.


## 5.3.0-rc.3 — baseline review

The native bridge now suppresses unchanged snapshots using revision numbers,
reducing repeated conversation copies across IPC. Both initial/changed snapshots
and backend failures are covered by regression tests. Two Rust tests, Clippy
with warnings denied, TypeScript and the production UI build pass. The Python
runtime is unchanged from the 71-test rc.2 build.

Candidate: `dist/releases/5.3.0-rc.3-20261109-010639/Mochi.app`. All hashes were
verified, and three relocated frozen-runtime cycles passed all ten clip commands,
Kokoro speech, Stop, invalid-command rejection and clean exit. Physical microphone
start/stop and missing-model recovery passed. First-snapshot samples: 479, 552,
465 ms. Speech-playback samples: 793, 492, 604 ms. These are local samples, not
percentile guarantees or a speech-quality evaluation.

Native UI verification showed the Pong clip progressing from the resting face
to the Pong scene, and an agent-requested hearts_kiss completed with a successful
perform receipt (one native reply sample: 1.69 s). Audio remained off afterward.

See [JP01_BASELINE.md](JP01_BASELINE.md) for the inspected hardware boundaries,
64x64 display transport budget, process-lifetime difference and robot acceptance
gates. Mochi is the companion baseline; no physical JP01 actuation was performed.

An additional frozen-service acceptance check confirmed that speaker playback
drives a jaw value greater than zero and that speaking/jaw both return to rest.
See `mouth-sync-check.jsonl`. That sample measured 346 ms reply and 2630 ms to
playback while the native candidate was also open with another loaded backend;
this is not evidence of uniformly sub-second voice latency. Perceived alignment
and room audio still belong in final user testing.

The 30.69-second host/backend resource sample and its exclusions are recorded in
JP01_BASELINE.md and `idle-resources.json`. No physical robot was connected.


## 5.3.0-rc.4 — missing performance audio corrected

The prior candidate's expressions were visual-only. Pack 0.3.0 now includes
synchronized soundtracks, independent effects volume/mute, Stop cancellation
and speech ducking. See PERFORMANCE_AUDIO.md for ownership, tests and the
desktop Web Audio versus robot mixer boundary. Candidate directory:
`dist/releases/5.3.0-rc.4-20261109-090138`. Python runtime unchanged; updated assets
and frontend/Rust host rebuilt. Speech defaults remain separate from effects.
