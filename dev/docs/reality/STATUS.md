# Mochi status — December 1, 2026

The handoff in `../20261201_move_to_jaeger_agent.md` is implemented on the JaegerAgent and animation `dev` branches. `run.sh` invokes Agent's shared body launcher with this project's root and engine binding. Core settings/editor code, the screen/routes/players, launcher helpers and React pages/tests are removed from Mochi and owned by Jaeger Agent.

Mochi retains `avatar.toml`, `.mochi` instance settings, canonical copied packs and their locks, assets/scenes, its animation binding and hardware choice. Existing pinned-bundle selection is preserved; any pack can now be worn live, with persona/manner and generic speech shapes. Agent exposes the full registered tool set by default; `--tools short` remains available.

Validation: 14 remaining robot tests pass. The shared screen tests and UI tests run in Agent. Local Gemma, virtual output frames, settings, editor guards and body swaps were exercised using this checkout. No physical panel was driven; retired Qt timeline, graph, game and camera features remain unimplemented.
