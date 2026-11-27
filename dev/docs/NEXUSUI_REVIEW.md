# NexusUI reference review — 2026-11-09

Reviewed local `/Users/jonathanjenkins/GITHUB/VisualReactpy`, now branded NexusUI,
at commit `0c6c374874a06ad22537cd222618b8be9af6e17c` (clean checkout).
The directory retains its old name. Reviewed README, packaging, Python public
API and desktop host, React state/hooks/frame scheduler, and engine control logic.
This was a source review, not a rerun of NexusUI's performance benchmarks.

## Relationship to Mochi

Mochi does not import NexusUI. It uses its architecture as a reference: rendering
in React/TypeScript, backend work outside the UI, and a native desktop window.
NexusUI 0.2.0 is now an importable Python framework (`from nexusui import Engine`),
with channels, hardware widgets, layouts and station ownership. Its npm project
is private and does not expose an independently packaged React component library.
Importing the Python framework would introduce a second application engine and
hardware-control model alongside JaegerOS; it would not simply supply Mochi's chat
and avatar widgets like a general-purpose GUI toolkit.

Keep Mochi's React/TypeScript + Rust/Tauri + Jaeger services arrangement and its
existing home-page visual theme. No runtime dependency or UI rewrite is warranted
for the current final-testing candidate.

## Useful patterns checked

- NexusUI uses channel-specific `useSyncExternalStore` subscriptions. Mochi already
  keeps per-frame avatar state outside React and updates chat only when its state
  changes. If conversation updates become costly, split chat/activity/audio into
  independent subscriptions after profiling; do not import the station store.
- NexusUI shares one frame scheduler across many canvases. Mochi has one avatar
  canvas with its own scheduler and unmount cleanup, so a shared registry adds no
  immediate benefit.
- NexusUI has pending writes, command acknowledgements and disconnected-control
  gating. Mochi validates commands on both sides and displays actual tool receipts,
  but its Rust command response acknowledges queueing, not completion. Future
  robot commands need explicit operation IDs, completion/timeout states and no
  automatic replay; do not describe the existing pipe response as execution proof.
- NexusUI's ownership lease/watchdog is useful for future multi-controller robots.
  Mochi currently has one local companion window. A robot deployment needs its own
  hardware safe-state contract; the current desktop close/Stop behavior is not a
  replacement for one.
- NexusUI's documented benchmark suggests that webview/render frequency can cost
  more than the choice of backend language. Those results are for its bench panel,
  not Mochi. Retain Rust for host lifetime/IPC and Python for working AI services;
  further rewrites require Mochi-specific measurements.

## Decision

No changes to the 5.3.0-rc.2 app bundle from this review. Keep the verified candidate
stable for user acceptance. Follow up on selective subscriptions and command
completion semantics when measurements or robot integration justify them.
