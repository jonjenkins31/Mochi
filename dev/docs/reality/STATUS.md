# Mochi status — December 10, 2026

**Release 5.2.0**, on `main` and tagged `v5.2.0`: Jaeger Agent 1.6.2 (in-app updates, menu bar status, app name, closable reminders). 5.1.0 brought the agent, its voice and hearing through Jaeger Agent's desktop app. 5.0 was the player. README and the project page (`docs/index.html`) describe this release.

`./run.sh` starts Jaeger Agent 1.7.0's desktop app on this project (`jaeger_agent.ui.desktop --project`; release `4eed3c2`, tag `v1.7.0`, which the sibling checkout this environment installs is at, and which `setup.sh` fetches when there is no sibling): port 8795, state in `.mochi/agent`, named Mochi. It is the same application as Jaeger Agent's own, so every page it has is here, and its robot pages show this project's 59 packs, assets, scenes and `avatar.toml` panel settings. A new `.mochi/agent` starts wearing the Jaeger head (`jaeger/mascot_2d`, `[config.player] avatar`), the default across our apps; after that the avatar is chosen in the app.

`./run.sh --body` is the earlier robot launcher (`jaeger_agent.body.launcher`), kept for a robot with no screen and for scripted runs. Its screen has the robot pages only. It reads `avatar.toml` every time, so it too now wears the Jaeger head; `--bundle` wears the older pinned bundle. The handoff in `../20261201_move_to_jaeger_agent.md` is implemented: core settings/editor code, the screen/routes/players, launcher helpers and React pages/tests are owned by Jaeger Agent.

Mochi retains `avatar.toml`, its state folder, the copied packs and their locks, assets/scenes, its animation binding (used by `--body` and the tests) and hardware choice.

Validation, December 2: the 14 robot tests pass. The desktop service was started on this project in a scratch state folder without loading a model: it reported the name Mochi, listed 57 packs and this project's assets, and drew the chat and Avatar library pages. `./run.sh` was then run for real: the window opened titled Mochi, the agent loaded wearing the `mochi` pack, and one typed line was answered ("Hello! My name is Mochi."). Not exercised on this project through the desktop app: voice, and the hardware panel page. No physical panel was driven; retired Qt timeline, graph, game and camera features remain unimplemented.

## December 10, 2026: Mochi set up as a robot

The agent's environment now comes from the sibling `jaeger-module-agent/.worktrees/dev` checkout. It is 1.7.0 with
the JaegerAI ports (tool-call repair, coding guards, plan mode) and the following additions:
- open-mic half-duplex voice by default;
- a gaze op on `/api/avatar/act`;
- robot connections: an MCP connection with preset `robot` gives each granted capability to the agent as its own
  tool.

`setup.sh` installs the `mcp` extra, and the environment uses mcp 1.30, as Agent pins (`mcp<2`).

`robot/` is new: capabilities, gate, virtual driver, capability server and operator commands. `./run.sh` starts the
server on 127.0.0.1:8797 beside the app and registers it with the agent the first time.

Verified on the running app:
- In chat, the agent called `mochi_look_at` and `mochi_show`, and the avatar and display followed.
- Under the emergency stop, `look_at` was refused, and the agent said why.
- `stop` and maintenance mode behaved as `ROBOT_INTEGRATION.md` describes.
- Calls take about 50 ms.
- The tests pass: 18, including `dev/tests/test_robot.py`.

Not yet verified:
- voice requests to the robot;
- a physical driver (JP01's);
- `--body` connecting the robot.
