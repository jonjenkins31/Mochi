# Renderer host and the universal stream (plan 2 of 4) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The engine plays every look of every pack (all 109, live rigs included) and puts out one video stream per channel in one format, with nothing in it that knows about a device.

**Architecture:** The renderers move from `JaegerAvatar/app/web/` into the engine unchanged. A new host page, made of small modules, loads any look, drives it from `avatar-control/v1` state, composites its canvases onto one output canvas at the stream's size and posts frames to the engine's stream store. A body opened from a pack serves that page; a hidden browser runs it when no window does. Clip-style looks keep playing through the Python adapters into the same stream store (the bridge), so a consumer cannot tell which drew a frame.

**Tech Stack:** Python 3.11 (stdlib `http.server`, `threading`), JavaScript ES modules with the existing import map (three.js, three-vrm), Playwright's Chromium for the hidden view and the tests (already in `Mochi/venv`), pytest.

**Spec:** `dev/docs/20261130_hardware_template_design.md` (sections "The dividing rule", "No god files", "1. Engine", "3. Outputs: one universal stream").

Plans: 1 packs in Mochi (done), **2 renderer host and stream** (this), 3 channels, audio stream, Outputs page and pop-out players, 4 Studio-style home and the remaining pages. The switch to WebGPU follows this plan as its own short plan, once the moved renderers are proven equal to the originals.

## Global Constraints

- All paths below are in the engine repo, `~/GITHUB/jaeger-module-animation/.worktrees/dev`, unless they start with `Mochi/` or `JaegerAvatar/`.
- No god files: one responsibility per file. No file created by this plan exceeds about 150 lines; if one wants to, it is two files.
- Moved files are copied byte for byte. A moved file gets no edits in the task that moves it; a needed change is a separate, named step.
- Nothing in `jaeger_animation/` names a device (`jp01`, `mochi`, `momo`) outside the moved `kin/` renderer files.
- Wire format of a video frame, unchanged from `JaegerAvatar/app/display_stream.py`: 8 bytes `<HHI` (width, height, frame number, little-endian), then width x height x 3 bytes RGB, rows from the top left.
- A stream is configured when opened: `width`, `height`, `fps`. A channel with no reader renders nothing.
- WebGL stays as it is in this plan.
- `JaegerAvatar` keeps working: its `app/web/` copies stay in place, and `scripts/check_engine_copy.py` fails when a copy differs from the engine's.
- Engine tests: `~/GITHUB/Mochi/venv/bin/python -m pytest -q` (one known failure, `test_a_broken_pack_raises_rather_than_vanishing`). Browser tests are marked `gpu` and skip, saying so, where Chromium cannot start.
- No commits unless Jonathan asks.

## Review Focus

1. A look whose model file fails to load in the page (a 404, a corrupt VRM): the stream reports the error as text on `/channel/<id>/status`, and the reader gets no frames, not black frames forever.
2. Two readers on one channel asking for different sizes: the second is refused with the channel's size in the message.
3. The hidden browser dies mid-stream: the body notices within 2 seconds, restarts it once, and reports it in status; it does not hang a reader.
4. State changing faster than frames (ten emotion changes inside one frame): the last one wins, none queue up.
5. A frame posted with the wrong byte count or to an unknown channel: 400, and the stream is unaffected.

---

### Task 1: The stream store

**Files:**
- Create: `jaeger_animation/avatar/stream.py`
- Test: `jaeger_animation/tests/test_stream.py`

**Interfaces:**
- Produces:
  - `class Channel(width: int, height: int, fps: int)` with `put(rgba: bytes) -> None` (raises `ValueError` unless `len == width*height*4`), `put_rgb(rgb: bytes) -> None`, `read(still: float = 1.0) -> Iterator[bytes]` yielding wire frames at most `fps` a second (newest wins; the last frame again after `still` seconds; a `0 x 0` frame while there is no picture), `readers: int`, `status: str` (`''` or an error text), `close()`.
  - `frame(width: int, height: int, number: int, rgb: bytes) -> bytes` and `parse(head: bytes) -> tuple[int, int, int]` for the 8-byte header.
- Moved from: the logic of `JaegerAvatar/app/display_stream.py`, made per-channel instead of module-global and without its 256 x 256 limit.

- [ ] **Step 1: Failing tests**: `test_a_reader_gets_the_newest_frame_in_wire_form` (put 2x2 RGBA red; first read is `<HHI 2,2,1>` + 12 bytes `ff0000` x4), `test_put_refuses_the_wrong_byte_count`, `test_no_picture_yet_is_an_empty_frame`, `test_ten_puts_before_a_read_yield_only_the_last`, `test_readers_counts_open_reads_and_drops_on_close`.
- [ ] **Step 2: Run**, expect ImportError. **Step 3: Implement.** **Step 4: Run**, expect pass.

### Task 2: The renderers move in

**Files:**
- Create: `jaeger_animation/avatar/web/` holding byte copies of, from `JaegerAvatar/app/web/`: `pack-library.js`, `render-vrm.js`, `render-3d.js`, `render-anime.js`, `render-led.js`, `render-studies.js`, `render-truth.js`, `rig.js`, `motion.js`, `eyes.js`, `anime-fx.js`, `model-map.js`, `humanoid.js`, `truth-pose.js`, `kin-character.js`, `voice.js`, `lip-sync.js`, `kin/`, `vendor/three/`, `vendor/three-vrm.module.min.js`, plus any module these import that the import check below names.
- Create: `jaeger_animation/avatar/web/MOVED.json` (`{relative path: sha256}` and the source commit)
- Create: `JaegerAvatar/scripts/check_engine_copy.py`
- Modify: `pyproject.toml` / `MANIFEST.in` so `avatar/web/**` ships with the package
- Test: `jaeger_animation/tests/test_web_moved.py`

**Interfaces:**
- Produces: `jaeger_animation.avatar.WEB: pathlib.Path` (the folder).

- [ ] **Step 1: Failing tests**: `test_every_moved_file_matches_its_recorded_hash`; `test_every_relative_import_resolves_inside_web` (regex over `import ... from './x.js'` and `'../x.js'` in every `.js` under `web/` outside `vendor/`; each target exists).
- [ ] **Step 2: Run**, expect fail. **Step 3:** copy, record hashes, add any file the import test names, write `check_engine_copy.py` (exit 1 listing files that differ). **Step 4: Run** both; run `python3 scripts/check_engine_copy.py` in JaegerAvatar, expect "all match".

### Task 3: The look, as data for the page

**Files:**
- Create: `jaeger_animation/avatar/look_data.py`
- Test: `jaeger_animation/tests/test_look_data.py`

**Interfaces:**
- Consumes: `packs.load_pack`, `packs.local_path`.
- Produces: `look_data(folder: Path, key: str, base: str = '/pack') -> dict` — one pack reduced to the JSON `pack-library.js:charactersFromPacks` reads, containing only that look: `{id, name, defaultRepresentation, profiles: [...], representations: [{id, format, adapter, preset, look, defaults, supported: True, asset?}]}`, with every asset path turned into a URL under `base`. The field names are those `JaegerAvatar/jaeger_avatar/catalog.py:catalog()` emits; the test below pins them against it.

- [ ] **Step 1: Failing tests**: `test_a_vrm_look_carries_its_model_url` (`look_data(CATALOG/'vita', 'nori_demo')['representations'][0]` has `adapter == 'nori-vrm'`, `preset == 'vita'`, `asset == '/pack/sources/nori_demo/model.vrm'`); `test_fields_match_jaeger_avatars_catalog_for_every_live_look` (skips without `~/GITHUB/JaegerAvatar`; imports its `catalog()` by path and compares `adapter`, `preset`, `look`, `defaults` for all 61 non-clip looks); `test_unknown_key_is_a_pack_error`.
- [ ] **Step 2-4** as above.

### Task 4: The host page

**Files (all new, under `jaeger_animation/avatar/web/host/`):**
- `index.html` — the import map (three, three/addons/, @pixiv/three-vrm), one hidden pane, `main.js`
- `main.js` — reads `?token=&w=&h=&fps=`, wires the modules below, reports a failure to `status`
- `load.js` — `loadLook(pane) -> character`: fetches `/look.json`, builds the character with `charactersFromPacks`, calls its `make(canvas, overlay)`, awaits `load` when the renderer has one
- `state.js` — `apply(rig, face, state, previous)`: `avatar-state/v1` onto the `Rig`. emotion → `rig.setEmotion`; reaction and act (on a new sequence number) → `rig.react` / `rig.move` / `rig.gesture` / `face.pose`, chosen as `JaegerAvatar/app/web/app.js:682 act()` chooses; gaze → `rig.look`; `speaking ? jaw : 0` → `rig.voice.open`; stop → neutral and `look(0, 0)`
- `composite.js` — `composite(pane, out)`: draws the pane's canvases, back to front in DOM order, onto the one output canvas at its size, as `app.js:1570 drawRecording` does
- `output.js` — `post(out, token)`: `getImageData`, `POST /frame?w=&h=` raw RGBA, one request in flight, skipped when the reply says nobody is reading
- `loop.js` — `run({rig, face, out, fps, tick})`: fixed-rate loop; each tick polls state, `apply`, `rig.tick(dt)`, `face.draw(rig, W, H, dt)`, `composite`, `post`
- Test: `jaeger_animation/tests/test_host_page.py` (marked `gpu`)

**Interfaces:**
- Consumes: Task 2's modules; routes of Task 5 (`/look.json`, `/state`, `/frame`, `/status`).
- Produces: a page at `/host/index.html` that needs only those four routes.

- [ ] **Step 1: Failing test** `test_state_maps_onto_the_rig`: Playwright loads a tiny test page that imports `state.js` and `rig.js`, applies `{emotion: 'joy', gaze: [0.5, -0.2], speaking: true, jaw: 0.7}` and asserts `rig.emotion === 'joy'`, the look target, and `rig.voice.open === 0.7`; then ten emotions in a row leave the last. `test_composite_stacks_canvases_in_order` (two 4x4 canvases, red under half-transparent blue; the output pixel is the blend).
- [ ] **Step 2-4** as above. (The whole page is exercised in Task 5, where its routes exist.)

### Task 5: A body opened from a pack

**Files:**
- Create: `jaeger_animation/avatar/host_server.py` — the loopback server for one live look: static `web/`, `/pack/<path>` from the pack folder (through `local_path`), `/look.json`, `/state?token=`, `POST /frame?token=&w=&h=` into the channel, `POST /status`, `GET /stream`
- Create: `jaeger_animation/avatar/view.py` — `class HiddenView(url)`: starts Playwright Chromium headless with GPU flags, `alive() -> bool`, `close()`; restarted once by its owner if it dies
- Create: `jaeger_animation/avatar/pack_body.py` — `class PackBody` (below)
- Modify: `jaeger_animation/avatar/body.py` — `open_body` gains `pack=`, `representation=`, `width=`, `height=`, `fps=` and returns a `PackBody` when `pack` is given; the bundle form is untouched
- Test: `jaeger_animation/tests/test_pack_body.py`

**Interfaces:**
- Consumes: `Channel` (Task 1), `look_data` (Task 3), the host page (Task 4), `looks`/`open_look` (plan 1), `Controller` (`control.py`), `play.resolve_adapter`.
- Produces:
  - `open_body(pack: Path, representation: str | None = None, *, width: int = 256, height: int = 256, fps: int = 30, speaker=None) -> PackBody`; `representation=None` takes the pack's default.
  - `PackBody.offers`, `.control(op, value, ttl_ms)`, `.character` as on `Body`; `.channel: Channel`; `.frames() -> Iterator[tuple[int, int, int, bytes]]` (width, height, number, rgb); `.serve() -> str` (the host page's address, for an app that shows it in its own window: then no hidden view is started); `.status -> str`; `.close()`.
  - A clip-style look is drawn by a thread that steps its adapter at `fps` and calls `channel.put_rgb`; a live look by the page. Either way rendering starts with the first reader and stops with the last.

- [ ] **Step 1: Failing tests**: `test_a_clip_look_streams_frames_at_the_asked_size` (`open_body(CATALOG/'orbs', width=64, height=64)`; first frame is 64 x 64 and not blank; no browser started); `test_nothing_renders_until_someone_reads`; `test_a_live_look_streams_frames` (`gpu`; `vita`, 128 x 128; a non-blank frame within 20 s); `test_a_control_reaches_the_page` (`gpu`; `control('emotion', 'joy', 5000)` then `/state` shows it and frames keep coming); `test_a_missing_model_is_reported_not_black` (`gpu`; a copied pack with the model deleted after validation: `status` names the file within 10 s); `test_a_wrong_sized_frame_is_refused`; `test_every_look_in_the_catalog_gives_a_picture` (`gpu`, slow; all 109 looks, each a non-blank 64 x 64 frame within 20 s; failures collected and listed together).
- [ ] **Step 2-4** as above. Step 4 also runs `test_every_look_in_the_catalog_gives_a_picture` once on this Mac and records the count in the plan's ledger.

### Task 6: Mochi plays any look

**Files:**
- Modify: `Mochi/modules/jaeger_animation.py` — `available()` lists every look whose body opens (all 109), `open_pack_body(name, **stream) -> PackBody`
- Create: `Mochi/dev/tools/show_look.py` — `venv/bin/python dev/tools/show_look.py vita/nori_demo --size 256` opens the look's stream in `JaegerAvatar/virtual-hardware/display.py`'s window form (a copy of that 1 file as `Mochi/dev/tools/stream_window.py`, pointed at `body.channel`), the runnable proof before the UI of plan 3 exists
- Test: `Mochi/dev/tests/test_avatars.py`

- [ ] **Step 1: Failing tests**: `test_a_live_look_opens_as_a_body` (`gpu`), `test_available_lists_all_109_looks`; update `test_load_of_a_live_look_says_it_needs_the_renderer` to its new truth (a live look has no `Character`; `load` says to use `open_pack_body`).
- [ ] **Step 2-4**, then run `show_look.py vita/nori_demo` and `show_look.py orbs/mochi` and look at both windows.
- [ ] **Step 5:** README and both status docs: live looks play; what remains planned.
