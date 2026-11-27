# Mochi Rust desktop host

For the frozen 5.3.0-rc.1 candidate, see [release qualification](RELEASE_READINESS.md).
The checkout-dependent build below remains the lightweight development path.

## Implemented boundary

React/TypeScript and the unchanged JaegerAvatar 0.2.1 pack run in Tauri's system
webview. Rust owns the native window, companion-process lifetime, input validation,
and a bounded command queue. Python continues to own JaegerAgent integration,
Kokoro, Whisper, approvals, memory and the typed JaegerOS bus. No engine was copied
or rewritten. The Qt host remains available for regression comparison; its updated bridge and clip playback were rechecked in the native window.

The Rust path serves embedded frontend assets through Tauri, not a loopback HTTP
server. Its companion uses inherited private stdin/stdout pipes. Native/Python
logs go to the companion data directory as `backend.log` through stderr; stdout contains newline-delimited JSON only. State records
identify `mochi-desktop/v1`; avatar release versions remain independent.

The UI can send only send, expression, speak, listen, approval, stop, new and ready.
Both hosts call `core/desktop_commands.py`. Rust validates before forwarding, caps
commands at 12 KB, buffers at most 32 pending commands, and keeps only the newest
snapshot. The UI polls that snapshot with at most one request outstanding. Its
animation render loop remains independent of the state-poll rate. The Python
consumer also bounds commands. No generic shell or filesystem Tauri plugin is
exposed; system commands still require the existing per-command approval.

Closing the window drops the parent command pipe. Python stops the conversation,
avatar and JaegerOS services. Rust waits up to eight seconds, then terminates and
reaps a stuck backend. A failed backend is shown in the interface. There is no
unattended restart that could repeat agent actions.

## Build and run on this Mac

```sh
venv/bin/python dev/tools/build_rust_desktop.py
```

Then open `dist/Mochi Rust.app`. The build needs the existing venv/model setup,
Node/npm, Rust/Cargo and Apple's command-line tools. Cargo.lock pins resolved
Rust dependencies. The native executable embeds the UI/avatar assets.

This is a **local development application**, not a signed portable installer:
the binary records this checkout's location and launches its venv. Python packages
and model weights are not inside the 10 MB host bundle. Rebuild after moving the
checkout. The ordinary `venv/bin/python main.py` and `dist/Mochi.app` remain the
Qt route; no default cutover or service installation was performed.

## Verification

- React TypeScript check and production build pass.
- 54 focused Python tests pass, including the shared command dispatcher.
- Rust command validation tests and Clippy with warnings denied pass.
- Real pipe acceptance boots local models, plays hearts, stops the clip, rejects
  an unknown command, and exits cleanly when the parent closes stdin.
- Native Tauri UI: 3D avatar renders, manual clips animate, persisted conversation
  loads, Kokoro voice enables and produces a reply, and a current_time call appears
  in actual tool activity. A printf command waited for Allow once and returned
  `MOCHI_RUST_TEST`. Closing the native window removed both host and backend.
- The final Rust build enabled the physical microphone, loaded both Whisper models
  once, reached Listening, and was switched off. Room recognition accuracy was not
  measured.

Reproduce pipe checks with `venv/bin/python dev/tools/verify_native_bridge.py`.
See `dev/evidence/avatar-integration/rust-desktop.png` for the running native UI.

Pipe-run first snapshots arrived at 0.501 and 1.707 seconds (model readiness is a separate
milestone). The native host bundle occupied approximately 10 MB. The installed
PySide6 directory occupies 1.1 GB, but this is **not** an apples-to-apples package
comparison: it includes unused Qt modules, and the Rust host still needs Python,
model weights and OS webview processes. Do not report the difference as measured
end-to-end memory savings.

Native speech samples varied (4.75 and 14.04 seconds while builds were active).
No controlled speech-latency or frame-rate improvement has been established.
The small existing language model also initially reused a stale time and claimed
an action without a tool call; an explicit fresh-tool request worked. Changing
the window host does not fix model reliability. Approval behavior is enforced in
code, independently of the model's prose. Longer soak, interruption, room microphone accuracy,
clean-machine installation and target-robot performance remain release gates.

## Aether alignment and deployment targets

Reviewed AetherStudio's `dev/docs/roadmap/Runtime_Language_Decision.md` and
`Aether_Rebuild_Framework.md`: both keep React/TypeScript, choose Tauri for desktop,
and separate product engines from presentation and transport. Its existing Rust
workspace owns server, protocol, storage and identity. Mochi follows that separation;
it does not alter Studio's active installation, accounts or app-release selection.
Aether's target of in-process native engines is a future integration option, not a
reason to discard Mochi's working Python AI packages in this first migration.

| Target | Intended adapter | Current qualification |
| --- | --- | --- |
| macOS desktop | Tauri + private local companion process | Development host exercised here |
| Windows/Linux desktop | Tauri platform webview + packaged local services | Not built/tested yet |
| Web | Same UI/avatar assets + authenticated service adapter | Transport not implemented; opening HTML alone is not a functioning companion |
| Embedded Linux robot | Local companion services + suitable display host | Hardware/GPU/audio/memory qualification needed |
| Microcontroller | Small firmware/control or animation evaluator | Does not run this React/Python/LLM application |

Keep the command contract and avatar packs versioned across adapters. For a future
browser adapter, add authentication, authorization, explicit microphone ownership,
and reconnect/operation identity handling; do not expose the desktop command pipe
as an unauthenticated HTTP API. Use Rust for further Jaeger hot paths only after
profiling identifies them. Audio buffering/envelope calculation and device protocol
parsing are candidates; model inference already calls native implementations.
