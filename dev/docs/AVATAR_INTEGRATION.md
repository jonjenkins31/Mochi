> Current companion runtime and release: see [COMPANION.md](COMPANION.md).
> The notes below also preserve the first-integration verification history.

# Jaeger Avatar integration: Mochi first consumer

## Run on macOS

```sh
source venv/bin/activate
python main.py                 # standalone React desktop application
python main.py avatar-sim      # React face and controls; no agent or audio nodes
python main.py avatar-qt       # previous Qt interface (fallback)
python main.py jaeger          # previous media/editor application
python main.py sim             # previous media-only simulator
```

The new application installs only `vendor/avatar-mochi-0.1.0`, currently about
2.5 MB. It does not discover `characters/` or contact the Jaeger Avatar app.
The legacy character library is retained for the explicitly selected old
application; it is not part of the new renderer's bundle or selection UI.
PySide6 WebEngine embeds the same procedural shell/eye renderer as Jaeger Avatar.
No VRM asset or model weights are needed for this face. The shell is labeled Mochi.

`avatar.toml` is the full composition; audio and hearing remain off at startup.
Its mind adapter uses the installed JaegerAgent public API with the local LM
Studio model `google/gemma-4-e4b` at `http://127.0.0.1:1234/v1`. Configure these
values in `[config.mind]`. The old JaegerAgent module entry point and messages
module were absent in this checkout, so the new manifest explicitly names the
public factory `jaeger_agent:make_mind_node` and imports `ChatMessage` from the
package's public exports. No agent implementation or replacement mind loop is copied. Existing Kokoro, hearing and audio-switch adapters remain in use.

## Standard integration format

The producer contract is documented in JaegerAvatar at
`dev/docs/runtime/EMBEDDING.md`. Jaeger Avatar owns these versioned schemas:

- `avatar-runtime-bundle/v1`: one identity, one selected representation,
  renderer version, source provenance, capabilities and named actions.
- `avatar-control/v1`: bounded presentation command envelope. The receiver
  exposes read-only `avatar-state/v1` snapshots.

The consumer installs the bundle, verifies `SHA256SUMS.json`, starts a local
`Controller` and `RuntimeServer`, embeds the returned URL, and closes the host
and subscriptions on teardown. There are no writable HTTP endpoints. The host
binds an ephemeral **127.0.0.1** port; its state endpoint requires a per-session
token. JavaScript and Python runtime files come from Jaeger Avatar's reproducible
builder, not hand-maintained copies. The consumer supplies its own agent/audio.

```python
# Consumer public API: values and action names come from manifest.json.
session.expression('joy')
session.command('reaction', 'wink', ttl_ms=2500)
session.command('gaze', [-0.5, 0], ttl_ms=2000)
session.command('stop')
```

For an existing JaegerOS bus producer, use `topics.DisplayCommand` on the existing
`ACT_DISPLAY_PLAY` topic with `adapter='jaeger-avatar'` and
`params={'avatar_control': envelope}`. No new JaegerOS topic is declared:

```json
{
  "schema": "avatar-control/v1",
  "avatar": "mochi",
  "session": "the active Controller.session",
  "seq": 1,
  "issued_at_ms": 1794180000000,
  "ttl_ms": 2500,
  "op": "reaction",
  "value": "wink"
}
```

`issued_at_ms` is Unix time in milliseconds; `ttl_ms` is 1–30000 ms. The example
must be populated with the current time and session. Sequences must increase
within that controller session. Wrong avatar/session, unknown operations,
unknown fields, expired commands and non-finite/out-of-range numbers are rejected.
Gaze is normalized `[x,y]` in -1..1; jaw is 0..1; speaking is boolean. Expired
states return to rest. `stop` has a null value and clears expression, reaction,
gaze and speech. The next snapshot's `seq` confirms acceptance. Hosts should use
the `Session.command` API as the single sequence owner; an external bus producer
must coordinate its sequence with the active controller rather than independently
starting at 1. This is an app-level bridge, not a physical actuator protocol.

The browser polls the current snapshot every 50 ms while rendering independently.
It returns to rest after one second without a host update. Reaction sequence IDs
prevent a held snapshot from restarting a reaction. Short, superseded reactions
may be conflated; this first contract is for current presentation state, not a
lossless choreography timeline. Time-stamped multi-cue scheduling remains future work.

## Agent and audio mapping

The character's manifest declares the action vocabulary. Mochi includes a prompt
fragment listing it. A leading reply marker such as `[joy]` or `[wink]` is
validated against that vocabulary, applied through the existing animation dispatcher,
and stripped before display/speech. `look_left`, `look_right`, `look_center` and
`rest` are declared actions too. Unsupported names cannot execute code or select
another pack. Agent thinking/error state also drives pack-declared expressions.

Speaker PCM is converted into 20 ms amplitude envelopes. Motion begins from
`ACT_SPEAKER_STATE=playing`, rather than when synthesis begins. Stop/idle clears
the queue and jaw, and the renderer ignores jaw unless speaking is active.
The fixed-body character expresses speech through its eyes. This is amplitude
animation, **not phoneme alignment**, and driver buffering may introduce timing
error; hardware audio latency still needs measurement. No second speaker or
voice generator is added by the avatar runtime.

## Updating the bundle

From the JaegerAvatar repository, build to a fresh directory:

```sh
.venv/bin/python scripts/build_embedded_mochi.py --output /tmp/avatar-mochi-next
```

Review and verify the new bundle, install it under Mochi's `vendor/`, and update
`modules/jaeger_avatar.py:BUNDLE`. Do not copy the entire avatar library, caches,
agent workspace or TTS weights. `sources/` files are preserved in the authoring
repository; the bundle records the selected source hash and runtime licenses.

## Qualification and boundaries

Native macOS WebEngine rendered the fixed 3D body. The first real JaegerAgent
integration reply was `[joy] Hi hi! It's so nice to meet you!`; the controller
entered `joy`. Six automated consumer tests cover one-avatar installation,
existing chat dispatcher control, bad/stale commands, expiry/Stop, speech envelope
start/clear, and read-only token-protected hosting. The 23 existing composition
checks also passed with the new default launcher. The final public-factory
native UI test returned “Hi hi! I'm so happy to meet you!” and a second
reply after enabling Speak replies. Kokoro opened its bus output stream and
the playback node ran at 24 kHz. Audio quality and measured end-to-end latency
were not graded. The avatar persona/action vocabulary is applied at startup,
not only after toggling speech. Evidence: `dev/evidence/avatar-integration/native.png`.

The new WebGL surface does not publish pixel frames on `ACT_DISPLAY_FRAME`.
JP01/LED frame export, device installation, exact audio/video timing, a clean
machine installer and a public multi-consumer protocol release are not yet
qualified. Legacy media windows still use JaegerAnimation's frame bus when the
old manifest is selected. This integration is the first **desktop consumer**;
it does not silently claim the browser rig can already drive a robot display.

## React desktop presentation

The default surface is now `interfaces/react_avatar.py`, a native Qt window
containing the production React/TypeScript build. No browser tabs, address bar,
Vite server or separate browser is launched. Qt remains the desktop host.
The conversation service is `core/avatar_conversation.py`; it owns expression
parsing, speech dispatch, microphone gating, bounded history and session
cancellation without importing Qt. Only one conversation service performs replies.

Build once after changes:

```sh
cd desktop-ui
npm ci
npm run build
cd ..
venv/bin/python main.py
```

Node/npm is a build dependency, not a running app dependency. `setup.sh` builds
the UI when npm is available. This is a development desktop launch, not yet a
signed/notarized macOS application installer. The previous UI remains available
with `avatar-qt` / `avatar-qt-sim`; close one before launching the other.

A Qt WebChannel carries validated commands and changed state between the native
host and its own page. It replaces HTTP polling in this desktop UI. Avatar
updates stay in an imperative animation loop; React only re-renders when
conversation/control data changes. The shared renderer is copied from the
verified bundle at build time, not reimplemented. The local HTTP server serves
assets only and the pre-existing read-only state endpoint; commands are not
exposed over HTTP. Main-frame navigation is restricted to the local server.

This desktop bridge is not yet the remote-browser WebSocket adapter. The host
checks for changed state at 33 ms intervals and the backend envelope worker runs
at 20 ms; no end-to-end performance improvement is claimed without measurement.
The transcript is bounded at 300 entries. Stop interrupts synthesis, playback
and the agent, resets the face, and rotates the session to reject late replies.

Validation: TypeScript check + production build; 35 Python tests including six
headless conversation tests; native macOS launch and a visible joy expression
through the React Perform button. Full interactive chat/audio acceptance and
comparative frame/latency measurements are separate checks.
