# Mochi

The hardware-robot template for the Jaeger stack: a robot's app, and the place every avatar pack is tested on
hardware. Mochi is thin on purpose. What every robot needs comes from modules; Mochi holds only what is its own.

> **Jaeger ecosystem identity**
> ID: `org.jenkinsrobotics.app.mochi` · Type: **application** · Role: hardware-robot template and avatar test bench

Status as of November 30, 2026. Everything under "Works" was run that day; "Not done" is not built.

## Run

```bash
./setup.sh                                  # python3.11; installs the sibling Jaeger modules
./run.sh                                    # Mochi in its own window, with the agent, its voice and hearing
./run.sh --avatar vita/nori_demo            # wear any look of any pack in avatars/
./run.sh --help                             # --tools full|short, --mute, --no-mic, --browser, --no-window, --duplex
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
| Mochi's own: its screen, settings, which avatar it wears, its assets | this repository |

The screen (`web/`, served by `interfaces/screen/`) and the launcher (`mochi_live.py`) are generic and are meant to
move into Jaeger Agent, so every robot gets them. That move is not done.

## Works

- **Every avatar pack.** All 57 packs are in `avatars/` (`dev/tools/sync_avatars.py` copies them from Jaeger Avatar;
  a test fails if the copy is edited). The engine draws all 109 looks: clip looks, 2D and 3D rigs, and the two
  screen looks worn by a screen body.
- **Any look as the avatar.** `--avatar PACK[/LOOK]`, or choose one in the Avatar library and press Start again on
  the System page. Who she is and her voice come from her pack. Without `--avatar` Mochi wears its pinned bundle
  (`avatar.lock.json`), whose mouth has vowel shapes a pack look does not get yet.
- **The full agent.** Jaeger Agent starts with every tool (107); `--tools short` gives its 22-tool core list.
- **One stream.** The stage, a virtual player and a hardware panel all read the same kind of stream. Its size and
  rate are settings (`[config.stream]` in `avatar.toml`). Her voice is a stream beside it.
- **Pages.** Home (stage, her state, a button for everything she offers, chat, the agent's activity), Outputs
  (up to four virtual players on bodies of their own, each able to pop out as a window, and the hardware panel),
  Perform (scenes), Avatar library, Assets (math animations, GIFs, pictures, motion scripts, bitmaps: any of them
  plays in a player), Editors (motion scripts, scenes, bitmaps, checked before they are saved), System, Settings.
- **Hardware output.** `GET /hardware/stream` is the avatar converted for the panel (size, brightness, gamma, colour
  order, mounting), calibrated on the Settings page while the app runs. To put it on a panel:
  `venv/bin/python -m jaeger_hardware.display.drive --url <the address the app prints> --port ... --baud ...`.

## Not done

- No physical panel has been driven. The serial driver speaks JP01's matrix frame command and was run only in dry mode.
- The avatar changes by starting the app again (System → Start again), not while it runs.
- A pack look's mouth opens with the voice but has no vowel shapes.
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
mochi_live.py        the launcher: the agent in a body, the screen, the players
avatar.toml          settings ([config.player], [config.stream], [config.players], [config.panel])
avatars/             every avatar pack, copied from Jaeger Avatar; never edited here
assets/ scenes/      Mochi's own files the engine plays
core/                settings, which avatar is worn, which files the editors may touch
modules/             the one binding to the animation engine
interfaces/screen/   the screen's server; routes/<subject>.py adds routes
web/                 the screen's source (React); src/pages/<id>/page.tsx adds a page
dev/docs/            the design and plans of November 30, 2026; older documents describe the removed app
```

Tests: `venv/bin/python -m pytest -q` and `cd web && npm test`.
