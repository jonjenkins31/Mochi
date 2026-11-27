# Mochi as the JP01 companion baseline

Review date: 2026-11-09. Candidate: 5.3.0-rc.3. Avatar pack: Mochi 0.2.1.

## Decision and scope

Use Mochi as the baseline for JP01's companion experience: one versioned avatar,
local conversation, Kokoro speech, Whisper input, persistent notes, explicit tool
approvals and audio-driven mouth motion. This is a working macOS companion
candidate. It is not a finished JP01 firmware/display/motion deployment.

Do not replace JP01's hardware supervisor with Mochi's desktop window lifecycle.
Mochi closes its backend when the window closes; JP01 CC01 explicitly keeps its
core alive when its console closes. The robot needs an independently supervised
companion service and a detachable operator UI, with separate hardware stop policy.

## Verified integration boundaries

| Component | Existing behavior | JP01 requirement |
|---|---|---|
| Avatar | Locked 0.2.1 bundle, ten procedural clips, validated actions, expiring controls | Choose a WebGL-capable screen or implement an LED output adapter |
| Speech/mouth | Envelope begins with speaker playback, clears on stop/error | Measure actual robot output-device delay; clock/render transport must preserve synchronization |
| Agent | JaegerAgent and eight explicit companion tools; actual tool receipts | Add typed robot capabilities through the hardware supervisor, never generic shell commands as a motor API |
| Hearing | Explicit microphone enable, wake phrase, half-duplex echo gating | Test robot microphones, motor/fan noise, speaker bleed and wake recognition |
| Native UI | React/Tauri and local private pipes; no network command listener | Separate local face display from remote operator control; authenticated control ownership if networked |
| Shutdown | Desktop closes its child; Stop cancels current work | Keep hardware limits/watchdogs/e-stop independent of UI and model |
| Packaging | macOS ARM64 runtime bundled; model caches separate | Build/test Linux ARM64 inference/audio dependencies and install/model paths on Jetson |

## What was inspected in JP01

`JP01_Firmware` is the active firmware/workspace reference, not the old
`Jaeger-JP01` README (which currently describes unrelated CNC material).

- Root `manifest.toml` identifies itself as a planned, not active, boot manifest.
- `controllers/JP01-CC01/jaeger.toml` is the current console composition.
- `controllers/JP01-AVC01/avc01_driver` defines the LED-matrix/NeoPixel protocol.
- `SAFETY_CHECKLIST.md` records actual hardware verification still required and a
  known absent MC01 L0 firmware watchdog. Reading it is not completing it.

The matrix path describes 64x64 RGB pixels encoded as 24,576 hex characters per
`FM[...]` frame. At 30 frames/s the payload alone is 737,280 bytes/s, before framing,
transport and parsing. That is a bandwidth budget, not a measured frame rate.
The driver's declared 115200 serial baud does not establish actual USB CDC
throughput; measure the real link and parser before choosing streaming settings.

A 3D WebGL avatar cannot run directly as firmware on the Teensy. Options are a
WebGL display driven by the application processor, or rendering/downsampling the
face on that processor and sending bounded frames through the existing AVC01
adapter. Preserve the same semantic expressions and pack identity either way.
No physical robot commands were issued during this review.

## Improvements from this pass

The native bridge now numbers incoming snapshots. A UI poll with the current
revision returns null instead of cloning and serializing the entire conversation
again. New states and backend failures still arrive; the first request always
gets a full snapshot. Tests cover these cases. This reduces unchanged native/UI
traffic; it does not claim a measured whole-app CPU/GPU improvement, and changed
speech/animation snapshots still include the conversation.

The Python backend and frozen runtime are unchanged from rc.2. The rc.3 host/UI
and configuration were rebuilt; the frozen runtime was reused deliberately.

## Acceptance before calling it a deployed JP01 baseline

1. Finish the desktop user checklist in FINAL_TESTING.md, including perceived
   expression quality, speech quality, Stop, persistence and a longer session.
2. Run the selected avatar output on the real JP01 display, measuring frame
   intervals, dropped frames, bandwidth and end-to-end audio/mouth alignment.
3. Build and qualify local inference and audio on the actual Jetson/Linux image;
   measure cold startup, warm response, sustained memory and thermal behavior.
4. Route robot actions through typed capabilities, acknowledgements, deadlines,
   hardware limits and operator ownership. Do not replay commands on reconnect.
5. Verify link-loss/UI-loss behavior and the existing hardware safety checklist
   at the robot. Desktop tests cannot prove those physical behaviors.
6. Complete first-machine model provisioning and deployment packaging. macOS
   Developer ID/notarization remains separate from Linux/robot deployment.

The immediate handoff is a companion-app baseline for final testing, with a clear
robot integration boundary—not a claim that no further improvements exist.

## Short desktop resource sample

With rc.3 open, model ready and audio off, a 30.69-second sample measured about
3.98% of one CPU core for the Rust host and 1.60% for the Python companion.
Host sampled resident memory peaked at 97.4 MB (decimal); backend at 2.291 GB,
ending slightly below its starting RSS. This short interval shows no obvious
RSS growth in those processes; it is not a leak/endurance proof. WebKit content,
GPU processes and compressed memory are excluded, and no before/after performance
claim is made. See `idle-resources.json` beside the candidate. The loaded AI stack
is substantial enough that Jetson capacity/thermal qualification is necessary.
