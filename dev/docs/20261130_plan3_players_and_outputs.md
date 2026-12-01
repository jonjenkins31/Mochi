# Virtual players, Outputs page and any pack as Mochi's avatar (plan 3 of 4) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In Mochi's new-shell app, any look of any pack can be Mochi's avatar with the agent speaking through it, and any number of virtual players (in the page or popped out as windows) show other looks without touching the avatar the agent and the hardware use.

**Architecture:** One body is the app's avatar: the agent's `Device` opens it from a pack, and the home stage is a reader of its stream, as a hardware node is. A virtual player is a separate body with its own stream, opened and closed by Mochi's server on request; it shares nothing with the avatar's body. The Outputs page lists and drives the players through four routes.

**Tech Stack:** Python 3.11 (`http.server`), React 18 + TypeScript + Vite (`web/`), pywebview for native windows, the engine's `open_body(pack=...)`.

**Spec:** `dev/docs/20261130_hardware_template_design.md` (sections "3. Outputs: one universal stream", "4. The UI", "No god files").

Plans: 1 packs in Mochi (done), 2 renderer host and stream (done), **3 players and Outputs** (this), 4 Studio-style home, settings and the remaining Qt tools. Not in this plan: the audio stream, a real hardware display node, switching the agent's avatar while it runs.

## Global Constraints

- A virtual player never shares a body, a channel or a controller with the avatar. A test proves a player's commands leave the avatar's state unchanged.
- At most 4 players at once by default (`[config.players] most = 4` in `avatar.toml`); each live one is a hidden browser on the GPU.
- The avatar's stream size and rate come from `[config.stream]` (`width = 512`, `height = 512`, `fps = 30`), not from code.
- UI uses the NexusUI app shell copy and the Aether tokens already in `web/src`; no new theme, no new dependency.
- One file per page and per responsibility; `serve.py` gains no player logic of its own.
- The old bundle path (`avatar.lock.json`) keeps working with `--bundle`.
- No commits unless Jonathan asks.

## Review Focus

1. Opening a fifth player: refused with a sentence the page shows, the other four untouched.
2. A player whose look fails to load: its card shows the engine's status text; closing it frees the slot.
3. The app quits with players open: every hidden browser is closed.
4. A pop-out window closed by the user: the player stops being read and, with no other reader, stops rendering.
5. A look name from the page that is not a pack look (`../x`, empty): 400 with the reason.

---

### Task 1: The agent's body can be a pack (engine)

**Files:** Modify `jaeger_animation/avatar/body.py` (`open_body`), `jaeger_animation/avatar/pack_body.py` (`offers`). Test `jaeger_animation/tests/test_pack_body.py`.

**Interfaces — Produces:**
- `open_body(bundle)` where `bundle` is a pack folder (it holds `avatar.yaml`) or `(pack folder, look key)` opens a `PackBody`; `width`/`height`/`fps` apply. This is how `jaeger_agent.body.Device(host, bundle)` gets a pack without a change to the agent.
- `PackBody.offers` on a live look starts the look and waits up to 20 s for its page to say what it offers, once; a persona built from it names real emotions and actions.

- [ ] Tests: `test_a_pack_folder_given_as_the_bundle_opens_a_pack_body`, `test_a_pack_and_look_pair_opens_that_look`, `test_a_live_looks_offers_are_its_pages` (`gpu`; `maya` offers `joy` on first access).
- [ ] Implement; run the engine suite.

### Task 2: Players (Mochi server)

**Files:** Create `interfaces/screen/players.py`, `interfaces/screen/player_routes.py`. Modify `interfaces/screen/serve.py` (delegate `/looks` and `/players*` to `player_routes`). Test `dev/tests/test_players.py`.

**Interfaces — Produces:**
- `class Players(most: int = 4, popout: Callable[[str, str], None] | None = None)`: `open(look: str, size: int = 256, fps: int = 30) -> dict`, `list() -> list[dict]`, `control(id, op, value) -> dict`, `popout(id) -> bool` (True when the app opened a native window), `close(id)`, `close_all()`. A player row is `{id, look, size, fps, viewer, status, offers}`. Sizes allowed: 32 to 1024.
- Routes: `GET /looks` (the engine's rows), `GET /players`, `POST /players {look, size, fps}`, `POST /players/<id>/control {op, value}`, `POST /players/<id>/popout`, `POST /players/<id>/close`. Errors are `{error}` with 400 (bad request), 404 (no such player), 409 (the limit).

- [ ] Tests: open/list/close a clip look (`orbs`); the fifth is 409 and the first four still list; a bad look is 400; `control` on a player leaves a second body's `controller.snapshot()` unchanged; `close_all` leaves no player thread.
- [ ] Implement; run `dev/tests/test_players.py` and `dev/tests/test_screen.py`.

### Task 3: Outputs page (Mochi UI)

**Files:** Create `web/src/pages/Outputs.tsx`, `web/src/pages/outputs.css`, `web/src/players.ts` (the four calls), `web/src/pages/Home.tsx` (the current panes, moved out of `main.tsx` unchanged). Modify `web/src/main.tsx` (nav: Home, Outputs; renders the current page). Rebuild `interfaces/screen/screen/`.

- Outputs: a row to open a player (pack select, look select filtered to that pack, size select 64 / 128 / 256 / 512, Open), then one card per player: the viewer in an iframe, its look and size, its status text when not empty, a button per offered emotion, Pop out, Close.
- Pop out asks the app (`POST /players/<id>/popout`); when the app has no native windows it opens `window.open(viewer, id, 'popup,width=520,height=560')`.

- [ ] `web/src/players.test.ts`: the request bodies and error text of `players.ts` against a stub `fetch`.
- [ ] `npm run test && npm run build`; open the page in a headless browser against a running `Screen` with a stub worker, open `orbs` and `vita/nori_demo`, screenshot, and look.

### Task 4: Any pack as Mochi's avatar

**Files:** Create `core/avatar_choice.py` (name → pack folder, look, persona words). Modify `mochi_live.py` (`--avatar`, `--bundle`; stage = the body's viewer; players wired to native windows), `avatar.toml` (`[config.stream]`, `[config.players]`, `[config.player] avatar`).

**Interfaces — Produces:** `avatar_choice.resolve(name: str) -> tuple[Path, str | None]` and `avatar_choice.who(body) -> str` (the agent's `persona.who(sheet, name)` on the body's sheet).

- [ ] Tests: `resolve('vita/nori_demo')`, `resolve('mochi')`, a bad name raises; `who` for `mochi` starts "You are Mochi".
- [ ] Run `venv/bin/python mochi_live.py --avatar vita/nori_demo --mute --no-mic --no-window --script <a file saying one line>` and confirm from the events file that the agent answered and the face's `speaking` went true; then open the window and look.
- [ ] README and both status docs.
