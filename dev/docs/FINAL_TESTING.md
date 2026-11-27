# Mochi 5.3.0-rc.3 — final user acceptance

Target: macOS Apple Silicon. This is a local testing candidate, not a signed public
release. Avatar pack 0.2.1 includes all ten Mochi clips. Lyra is not in the audio
pipeline: speech is Kokoro af_heart, hearing is Whisper, and the agent is local
Qwen3 through JaegerAgent.

## Launch and setup

Open the newest `dist/releases/5.3.0-rc.3-*/Mochi.app`. Do not use an older app
with the same name. Keep the complete `.app` bundle together. No venv, terminal,
web server or browser is needed to run this candidate on the configured test Mac.

Wait for **Ready when you are**. Both microphone and voice start off. Expand
**Setup & diagnostics** to see the settings and log locations. If your local model
is missing, enter the full path to a complete Qwen3-compatible GGUF file, save it,
and close/reopen the app. Header validation is not model compatibility validation;
the next launch performs the actual load. Changing model architecture is not part
of this candidate's qualification.

Models are not bundled. The development Mac already has the LLM, Kokoro and Whisper
caches. A completely new Mac still needs model provisioning and download validation;
this candidate does not claim a polished automatic first-run downloader. Voice or
hearing may fetch missing model assets through their existing engines on first use.

## Please test these behaviors

1. **Face:** play Hearts, Wink, Pong and Yawn, then the remaining clips through
   the expression picker. Check timing, smoothness, return to rest and Stop.
2. **Chat and actions:** ask for the current time, ask Mochi to show hearts, save
   a short note, and ask it to recall the note. Confirm action replies have actual
   successful tool receipts. A spoken claim alone does not prove an action.
3. **Voice:** enable Voice, wait for startup, and send a short greeting. Check
   pronunciation, volume, stutters and mouth motion. Send a longer answer and
   press Stop during speech. No old speech should resume on the next turn.
4. **Hearing:** enable the microphone and say “Hey Mochi” followed by your request. Check recognition and response in
   your normal room. The assistant uses half-duplex gating; interrupt with Stop
   rather than assuming full-duplex barge-in is supported. Disable the microphone
   afterward and confirm the macOS recording indicator goes away.
5. **Approval:** ask it to run `printf MOCHI_TEST`. Decline once, then ask again
   and allow once. Declining must not run the command or show a successful receipt.
   Shell tools run with your user permissions after approval, not inside a sandbox.
6. **Persistence:** close/reopen. Confirm conversation and saved notes survive,
   while microphone and voice start off. Use New to clear the conversation and
   reopen again; saved notes should remain separate from the cleared conversation.
7. **Longer use:** spend 15–30 minutes mixing speech, expressions, Stop, New,
   and close/reopen. Watch for increasing delay, frozen controls, unexpected audio,
   or a lingering backend after closing the app.

For an issue, record the exact prompt/action, expected and actual behavior,
frequency, app version and whether voice/microphone were enabled. Logs may contain
private information; review them before sharing. Do not share your saved memories
or conversation files unless you intend to.

## Public-release gates after user acceptance

- New-machine model setup and first-download/retry testing.
- Developer ID signing/notarization and fresh-install microphone permissions.
- Distribution license review and pinned/reproducible build inputs.
- Longer endurance and repeatable latency/frame-time measurements.
- Broader agent reliability evaluation. Passing basic tools does not qualify
  unattended work. Other desktop/browser/robot targets require separate testing.
