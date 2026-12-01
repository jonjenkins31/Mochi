# What to move from Mochi into Jaeger Agent

**Implemented December 1, 2026 on dev.** This document is the original handoff; current ownership and verification are in `reality/STATUS.md` and Jaeger Agent’s `docs/mochi_import.md`.

December 1, 2026. For whoever updates `jaeger-module-agent` so that an agentic avatar is turnkey from Jaeger Agent
itself. Mochi commit `dev` at the time of writing; paths are in `~/GITHUB/Mochi` unless they name another repo.

## The aim

A robot app (Mochi, JP01) should be a settings file, its avatar packs and its hardware choice. Today Mochi also
carries the launcher, the screen and its server, which every robot needs and none should own. Those move to Jaeger
Agent. The engine (`jaeger-module-animation`) and the hardware module (`jaeger-module-hardware`) already hold their
parts and need nothing moved.

| Part | Is in | Should be in |
| --- | --- | --- |
| Packs, drawing every look, video and audio streams | `jaeger-module-animation` | stays |
| Panel conversion, panel drivers | `jaeger-module-hardware` | stays |
| Launcher: the agent in a body, with speaker, microphone, screen | Mochi `mochi_live.py`, `live/` | Jaeger Agent |
| Screen server and its routes | Mochi `interfaces/screen/` | Jaeger Agent (`jaeger_agent/ui/`) |
| Screen pages | Mochi `web/src/` | Jaeger Agent |
| Settings store, avatar choice, editable-file rules | Mochi `core/` | Jaeger Agent |
| Which packs, which panel, calibration values, own assets | Mochi | stays in the robot app |

## Move these, in this order

Each step leaves Mochi working: Mochi imports the moved code from Jaeger Agent and deletes its copy.

1. **The server.** `interfaces/screen/serve.py` (the server and how an answer is sent), `replies.py` (JSON, file,
   bytes, stream), `guard.py` (only the app's own page may call it), `routes/__init__.py` (a module in `routes/`
   adds routes; nothing else is edited). Jaeger Agent has its own `jaeger_agent/ui/serve.py`, 168 lines across
   that folder, which is an older copy of the same server: replace it, do not keep both.
2. **The routes.** `routes/agent.py` (config, health, events, typed words, interrupt), `avatar.py`, `settings.py`,
   `players.py`, `hardware.py`, `assets.py`, `texts.py`, `perform.py`, `system.py`. `hardware.py` and
   `interfaces/screen/hardware.py` import `jaeger_hardware`; keep that import optional so an agent with no
   hardware module still starts (the route then answers 404 with its sentence).
3. **Players.** `interfaces/screen/players.py`: virtual players on bodies of their own. It reaches the engine
   through `modules/jaeger_animation.py` (`open_pack_body`, `open_asset_body`, `asset_path`, `pack_looks`); that
   file is the robot app's binding (where its packs and assets are) and stays, passed in as the screen's `face`.
4. **Settings and choices.** `core/settings.py` (the app's `[config.*]` tables with the page's changes laid over
   them), `core/avatar_choice.py` (a name to a pack look, and the persona words from the pack's sheet),
   `core/texts.py` and `core/text_checks.py` (which files a person may edit, checked by their own readers).
   The manifest path and the project root are Mochi's today; make them arguments.
5. **The launcher.** `mochi_live.py` with `live/arguments.py` and `live/microphone.py`. Mochi's `main.py` and
   `run.sh` then call Jaeger Agent's.
6. **The pages.** `web/src/`: `main.tsx`, `api.ts`, `agent.ts`, `chat.ts`, `Chat.tsx`, `avatar.ts`, `players.ts`,
   `StreamView.tsx`, `pages/` (Home, Outputs, Perform, Avatar library, Assets, Editors, System, Settings;
   `pages/registry.ts`: a folder with `page.tsx` is a page). `app-shell/` and `aether-tokens.css` are copies of
   NexusUI and should come from NexusUI, not from Mochi. A robot app adds pages of its own by folder.

## Change these in Jaeger Agent while moving

1. **`Device` takes the body's options.** `jaeger_agent/body/device.py` passes only `bundle`, `checksum`,
   `speaker`, `delay_s` to the animation slot. Mochi works around it by handing a dict as the bundle
   (`{'pack', 'representation', 'width', 'height', 'fps', 'gpu'}`), which the engine accepts. Give `Device` real
   arguments for these and pass them through.
2. **The mouth has one number.** A pack look's mouth opens with loudness (`jaw`) and has no vowel shapes, so
   Mochi still defaults to its old pinned bundle. The agent's voice loop already has lip marks; the engine's
   state (`avatar-state/v1`) needs `wide`, `round`, `teeth` beside `jaw`, sent by the body's `Player`, and
   `web/host/state.js` (`mouth()`) then fills them. Until this is done a pack avatar is not the default.
3. **The avatar changes by restarting.** `POST /app/restart` re-executes the app. Changing avatar while the agent
   runs needs `Device` to swap its body and tell the agent its new persona and what the new body offers.
4. **Persona.** `core/avatar_choice.who()` calls `jaeger_agent.body.persona.who(sheet, name)` on the pack's own
   character sheet (`PackBody.sheet`). `manner` and `dynamics`, which bundles carried, are not built for a pack
   body yet: build them the same way.
5. **Full tools are a flag today.** Mochi sets `JAEGER_FULL_TOOLS=1` before starting the worker (107 tools against
   22). Make the full set the body loop's default for a robot, with the short list as the option. In Mochi's run
   on November 30 the agent answered a time question correctly and a multiplication wrongly, and the event log
   showed only avatar tool calls: confirm that non-avatar tools are really called from the body loop.
6. **Activity feelings.** `PackBody.activity` gives thinking, listening and confused only when the look offers
   those emotions. `Device` already uses `body.activity`; nothing to do unless a look names them differently.

## What stays in the robot app

- `avatar.toml`: `[config.player] avatar`, `[config.stream]` (size, rate, `gpu`), `[config.players]`,
  `[config.panel]` (size, brightness, gamma, colour order, mounting).
- `avatars/` and its lock (`dev/tools/sync_avatars.py`), `assets/`, `scenes/`.
- `modules/jaeger_animation.py`: where this robot's packs and assets are, and which folders code may be played from.
- Which panel driver it runs (`python -m jaeger_hardware.display.drive ...`).

## Known state of what is being moved

- Tests: Mochi 70 (`venv/bin/python -m pytest -q`), 15 in `web/` (`npm test`). They move with their code:
  `test_players.py`, `test_guard.py`, `test_texts.py`, `test_hardware_output.py`, `test_screen.py`.
- Reviewed once (November 30); the findings fixed are in Mochi commit `cbcb3bd`. Not fixed: the screen's stream
  view keeps reading while its tab is hidden; `File` replies are read whole into memory.
- The server refuses any request not from its own page (`guard.py`). Keep that when merging with
  `jaeger_agent/ui/serve.py`, which does not have it: the agent has tools, and without the check any web page
  open in a browser on the same machine can type to it.
- Not built anywhere: a physical panel has not been driven; the multi-track show timeline and MP4 export, the
  motion-script node graph, the sprite and character editors, the game pane and the camera preview were removed
  with Mochi's Qt app. Their source and static mockups are in `JaegerAvatar/dev/reference/mochi-qt/`.
