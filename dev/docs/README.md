# dev/docs/ — internal

Working notes for someone CHANGING Mochi. Reviews, plans, and the
record of why things are the way they are.

Matches the ecosystem: JaegerOS, Jaeger-Template and JaegerAnimation
all keep internal docs under `dev/docs/` and reserve root `docs/` for
the published site.

## Read this first (December 1, 2026)

Mochi is the hardware-robot template. Its current design and plans are the `20261130_*.md` files and
`20261201_move_to_jaeger_agent.md`. **Everything else here describes things that were removed on November 30 and
December 1, 2026**: the Qt app and the companion runtime (`COMPANION.md`, `AVATAR_INTEGRATION.md`,
`PERFORMANCE_AUDIO.md`, `JP01_BASELINE.md`, the 3.0 to 5.x reviews) and the Tauri desktop host, whose notes moved
with it to NexusUI (`packaging/tauri-host/docs/`). They are kept as history, not as instructions.

## What is here

- **`20260726_mochi_3.0_review.md`** — the review of the 3.0 player
  that v5 is descended from. Still the reference for what "3.0 parity"
  means.
- **`studio/`** — Mochi Studio and AI Studio notes (was `docs/dev/`,
  which nested a dev folder inside the public one).
- **`v4-era/`** — plans and reviews written for v4. Kept for their
  reasoning, **not accurate for v5**: v4 is archived under
  `archive/mochi-v4/` and v5 shares none of its code.

## The rule

Anything here describing behaviour that does not exist is labelled
`(planned)`. A doc describing a phantom feature costs someone a
debugging session before they find out it was fiction.
