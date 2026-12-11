# Mochi

The hardware-robot template for the Jaeger stack: a robot's app, and the place every avatar pack is tested on
hardware. Mochi is thin on purpose. What every robot needs comes from modules; Mochi holds only what is its own.

> **Jaeger ecosystem identity**
> ID: `org.jenkinsrobotics.app.mochi` · Type: **application** · Role: hardware-robot template and avatar test bench

**Release 5.2.0** (December 2, 2026). The release branch is `main`; ongoing work uses `dev`. `./run.sh` opens Jaeger Agent's full desktop app (1.7.0 with the JaegerAI ports, from the sibling checkout) on this project. Robot-specific assets and bindings stay here. See `dev/docs/reality/STATUS.md`; the project page is `docs/index.html`.

**Mochi is set up as a robot.** `robot/` is its capability layer:
- what it can do, in `capabilities.yaml`;
- the gate in front of every action: mode, then emergency stop, then limits;
- a virtual driver;
- a capability server that gives each granted capability to Jaeger Agent as a tool of its own.

**How a real robot integrates: [ROBOT_INTEGRATION.md](ROBOT_INTEGRATION.md).**

## Run

```bash
./setup.sh                                  # python3.11; installs the sibling Jaeger modules
./run.sh                                    # the desktop app as Mochi (ui/desktop on Jaeger Agent's runtime) and the robot's capability server
venv/bin/python -m robot status             # the robot: mode, emergency stop, capabilities (estop, release, mode, call)
./run.sh --body --avatar vita/nori_demo     # the agent in a body with no desktop: no screen, or a scripted run
./run.sh --body --help                      # --tools full|short, --mute, --no-mic, --browser, --no-window, --duplex
venv/bin/python dev/tools/show_look.py --list          # every look
venv/bin/python dev/tools/show_look.py jp01 --size 64  # one look's stream in a window
```

`python3 main.py` is `./run.sh`.

## What comes from where

| Part | Lives in |
| --- | --- |
| The agent, its tools, voice loop and hearing | `jaeger-module-agent` (Jaeger Agent) |
| Reading packs, drawing every look, the video and audio streams | `jaeger-module-animation` |
| Converting the stream for a real panel, panel drivers | `jaeger-module-hardware` |
| Avatar packs (authored in Jaeger Avatar, copied here unchanged) | `avatars/`, locked by `avatars.lock.json` |
| Launcher, Nexus pages, screen server, settings/editor code, players | `jaeger-module-agent` |
| Robot manifest, assets, scenes, calibration values and engine binding | this repository |
| The robot's capabilities, their gate, its driver and capability server | `robot/` (this repository) |

The moved screen and launcher copies have been removed. `run.sh` starts `jaeger_agent.ui.desktop --project` on this folder: the same app as Jaeger Agent's own, on port 8795 with its state in `.mochi/agent`, showing this project's packs, assets, scenes and panel settings. The first run takes the avatar from `avatar.toml`; after that it is chosen in the app. `./run.sh --body` is the older robot launcher (`jaeger_agent.body.launcher` with the `modules.jaeger_animation` binding): its screen has the robot pages only, with no saved chats, agent space or settings pages.

## Works

- **Every avatar pack.** All 59 packs are in `avatars/` (`dev/tools/sync_avatars.py` copies them from Jaeger Avatar;
  a test fails if the copy is edited). The engine draws all 109 looks: clip looks, 2D and 3D rigs, and the two
  screen looks worn by a screen body.
- **Any look as the avatar.** Activate a pack in the Avatar library while the agent keeps running; with `--body`, `--avatar PACK[/LOOK]`. Mochi starts in its own pack (`mochi`). `--body --bundle` wears the older pinned bundle
  (`avatar.lock.json`).
- **The full agent.** With `--body` Jaeger Agent starts with every tool (107) and `--tools short` gives its 22-tool core list; in the desktop app tools are switched in Customize.
- **The robot.** The agent sees seven tools from Mochi's capability server: `mochi_look_at`, `mochi_emote`,
  `mochi_gesture`, `mochi_show`, `mochi_clear_display`, `mochi_stop` and `mochi_status`.
  - Each call goes through the gate, and the black box (`.mochi/robot/log.jsonl`) records it.
  - The operator controls the mode and the emergency stop. The agent cannot.
  - Voice is open-mic half duplex with echo cancelling.
- **One stream.** The stage, a virtual player and a hardware panel all read the same kind of stream. Its size and
  rate are settings (`[config.stream]` in `avatar.toml`). Her voice is a stream beside it.
- **Pages.** Everything in Jaeger Agent 1.7.0: Chat (saved chats, tabs, the avatar beside the conversation),
  Agent space, Scheduled, Customize, Animatronics (scenes, sequences, bitmaps), Robot (Outputs: displays and
  sound in one table, display windows that can open at startup; the hardware panel; System), Avatar (library,
  Character, Pack demo, Assets: math animations, GIFs, pictures, motion scripts, bitmaps) and Settings.
- **Hardware output.** `GET /hardware/stream` is the avatar converted for the panel (size, brightness, gamma, colour
  order, mounting), calibrated on the Settings page while the app runs. To put it on a panel:
  `venv/bin/python -m jaeger_hardware.display.drive --url <the address the app prints> --port ... --baud ...`.

## Not done

- No physical panel has been driven. The serial driver speaks JP01's matrix frame command and was run only in dry mode.
- WebGPU draws the KIN looks only (JP01 and its face packs, Momo, Vita's KIN look, Mochi's 3D look, and the screen
  looks worn on them): 11 of the 61 live looks. The 33 LED and study looks are 2D drawings with no GPU renderer to
  change. The other 17 (Vita's main VRM look, the eleven `nori-3d` bodies, the four anime looks) are three
  hand-written WebGL shader pipelines, about 2,100 lines, and need rewriting for WebGPU; they draw with WebGL.
  Under WebGPU the robots' screen glow is paler than under WebGL (`[config.stream] gpu = "webgl"` gives the old colours).
- The old Qt app was removed on November 30, 2026, and some of what it did was not rebuilt: the multi-track show
  timeline and MP4 export, the node-graph view of motion scripts, the sprite and character editors (packs are made
  in Jaeger Avatar), the tic-tac-toe game pane, the camera preview, and picking the hearing and voice pipelines in
  the app.
- Mochi is run from its checkout. The Tauri host that once packaged it as a `.app` moved to NexusUI
  (`packaging/tauri-host/` in that repository) on December 1, 2026, as a reference for packaging any app.

## Layout

```
main.py / run.sh     start the desktop app on this project (--body: the robot launcher)
ui/desktop           Mochi's own screen: a copy of Jaeger Agent's frontend (jaeger-module-agent/ui at fdf3357, v1.6.2) to edit freely
avatar.toml          settings ([config.player], [config.stream], [config.players], [config.panel])
robot/               the robot: capabilities.yaml, the gate, its driver, the capability server (ROBOT_INTEGRATION.md)
avatars/             packs copied from Jaeger Avatar; never edited here
assets/ scenes/      this robot's files the engine plays
modules/             this robot's binding to the animation engine
dev/docs/            design, handoff and current integration status
```

Robot tests: `venv/bin/python -m pytest -q`. The screen/guard/player/editor tests moved with their code to Jaeger Agent (`tests/robot_screen` and `ui/src/robot`). Mochi's screen is `ui/desktop`: `./run.sh` builds and serves it (needs npm; without it the screen inside the installed Jaeger Agent is used), and `npm test` there runs its unit tests. The Python behind it is still Jaeger Agent's.
