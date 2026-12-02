# Mochi status — December 2, 2026

`./run.sh` starts Jaeger Agent 1.5.0's desktop app on this project (`jaeger_agent.ui.desktop --project`, Agent `dev` at `8f637cf`): port 8795, state in `.mochi/agent`, named Mochi. It is the same application as Jaeger Agent's own, so every page it has is here, and its robot pages show this project's 57 packs, assets, scenes and `avatar.toml` panel settings. A new `.mochi/agent` starts wearing the `mochi` pack (`[config.player] avatar`); after that the avatar is chosen in the app.

`./run.sh --body` is the earlier robot launcher (`jaeger_agent.body.launcher`), kept for a robot with no screen and for scripted runs. Its screen has the robot pages only. It reads `avatar.toml` every time, so it too now wears the `mochi` pack; `--bundle` wears the older pinned bundle. The handoff in `../20261201_move_to_jaeger_agent.md` is implemented: core settings/editor code, the screen/routes/players, launcher helpers and React pages/tests are owned by Jaeger Agent.

Mochi retains `avatar.toml`, its state folder, the copied packs and their locks, assets/scenes, its animation binding (used by `--body` and the tests) and hardware choice.

Validation, December 2: the 14 robot tests pass. The desktop service was started on this project in a scratch state folder without loading a model: it reported the name Mochi, listed 57 packs and this project's assets, and drew the chat and Avatar library pages. Not exercised on this project through the desktop app: a conversation with the model, voice, and the hardware panel page. No physical panel was driven; retired Qt timeline, graph, game and camera features remain unimplemented.
