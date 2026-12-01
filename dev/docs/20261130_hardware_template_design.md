# Design: Mochi as the hardware-robot template

November 30, 2026. Requested by Jonathan. Anything marked *(Claude's call)* was
not decided by Jonathan and can be overruled.

## Intent

Mochi comes back out of the archive. It is the template and foundation for how
a hardware robot is built on the Jaeger stack, and the place every avatar pack
is tested on real hardware.

Jonathan's words, which the rest follows from:

- An avatar pack is a standardized, self-contained asset pack, like a game
  asset. It houses everything a character needs: LED-matrix art, sprites, 2D
  rigs, 3D models. One pack offers several outputs of the same character.
- The same pack must be just as self-contained in every application. Jaeger
  Avatar is one standalone app that runs packs. Mochi is another. Neither
  needs the other running.
- AI avatars render and push frames out, as demoed in Jaeger Avatar.
- The backend that plays things belongs in the engine
  (`jaeger-module-animation`): math animations, LED matrices, and the rest.
- All of the old Mochi UI is rebuilt in the new UI. Pop-ups still open as
  pop-ups.
- Virtual players can demo avatars and UI while the real hardware node is
  unaffected and may be playing something else.
- The home page looks like Jaeger Avatar's, with comparable controls and
  settings.

## Where things stand today

- Mochi's README carries an "ARCHIVED, read-only history" banner (Nov 26).
- Mochi has three UIs: the older Qt app (`main.py`, about 15,000 lines under
  `interfaces/`: pop-out skinned player, virtual LED display, mscript, sprite,
  bitmap and character editors, show/timeline, cast, modules, voice, hearing,
  vision), the new-shell web app (`./run.sh` → `mochi_live.py`, React in
  `web/src`, one nav entry: Conversation), and a Tauri host (`desktop-ui/`).
- Mochi holds 19 characters in the old folder format (`characters/`), five
  pinned Mochi bundles (`vendor/avatar-mochi-*`, locked by `avatar.lock.json`;
  `modules/jaeger_avatar.py` refuses any avatar but `mochi`), and the non-pack
  engine assets in `assets/` (26 math animations, 71 GIFs, 18 mscripts, video,
  bitmaps, skins).
- Jaeger Avatar holds the 57 canonical `avatar/v1` packs in `avatars/` (120 MB,
  64 profiles, 109 representations). Counted from every `avatar.yaml` on
  Nov 30: **59 are `avatar/rig-v1`** live rigs drawn by JavaScript in
  `JaegerAvatar/app/web/` (adapters: nori-led 17, jaeger-study 16, nori-3d 11,
  kin-momo 8, nori-anime 4, nori-vrm 2, kin-vrm 1), **48 are `character/v1`**
  (image 34, math 5, sprite 3, video 3, GIF 2, bitmap 1), and **2 are
  `avatar/screen-look-v1`** (bender, omni_core; adapter `screen-face`).
- What is and is not separable in `JaegerAvatar/app/web/` today:
  - The renderer classes are: `pack-library.js`, `render-{vrm,3d,anime,led,
    studies,truth}.js`, `rig.js`, `motion.js`, `eyes.js`, `anime-fx.js`,
    `model-map.js`, `humanoid.js`, `truth-pose.js`, `kin-character.js`,
    `kin/*`, `vendor/three`, `vendor/three-vrm`, and the importmap in
    `index.html`. They touch no app DOM and draw at any size through
    `draw(rig, W, H, dt)`.
  - The driver is not. The frame loop, `Rig` driving, lip sync and the
    mapping from `avatar-control/v1` to the stage live inside `app.js`
    (1,761 lines). Only the kin rigs have a standalone host
    (`embedded/embedded.js`).
  - Device streams (`hardware.js`) exist only for the kin presets (jp01,
    mochi, momo) and send the robot's face-screen texture, not a whole
    rendered character. The other rigs have no stream path.
    `display_stream.LIMIT` caps a frame at 256 x 256.
  - The pack data the renderers read is assembled by `app/server.py` and
    `jaeger_avatar/catalog.py`.
- The engine (`jaeger-module-animation` 0.3.0, installed in `Mochi/venv` from
  its `.worktrees/dev`) has two halves. The older half: adapters for bitmap,
  GIF, image, math, mscript, sprite and video, and a bus node that publishes
  `/act/display/frame`. The newer half (`jaeger_animation/avatar/`, moved from
  Jaeger Avatar on Nov 22): `open_body(bundle)`, the face controller
  (`avatar-control/v1`), a face page for a browser, and panel frames through a
  Node program. It plays an exported bundle, not a pack folder.
- `jaeger-module-animation/dev/docs/20261122_avatar_engine_move.md` already
  plans step 4, "renderer and bundle builders move here; bundles become data
  only" (pack loader to `avatar/packs.py`, `app/web/kin/` and
  `app/web/embedded/` to `avatar/web/`). It is not started. This design
  carries that step out and widens it to every rig renderer.

## Goals

1. The engine plays any representation of any `avatar/v1` pack straight from
   the pack folder and produces frames. No export step, no other app.
2. Mochi ships all packs and can put any of them, in any representation that
   fits, on the real hardware output.
3. Any number of virtual players preview avatars and assets without changing
   what the hardware output shows.
4. Every tool in the Qt app exists in the new UI. Pop-outs are real windows.
5. Home matches Jaeger Avatar's Studio page in layout, controls and settings.
6. The non-pack assets (math, GIF, video, mscript, bitmap, skins) stay in
   Mochi and stay playable.

## Non-goals

- Authoring packs in Mochi. Jaeger Avatar stays the place packs are made;
  Mochi's character, sprite and bitmap editors edit Mochi's own assets and
  export, as they do today.
- A new agent or voice engine. The conversation engine is the JaegerAgent
  voice loop. Omni stays on hold.
- Changing the `avatar/v1` format. If the engine move finds the format short,
  that is raised with Jonathan, not patched locally.
- The Tauri host (`desktop-ui/`). Left as it is. *(Claude's call)*

## Anti-goals

- A preview that changes what the robot is showing.
- Mochi needing Jaeger Avatar installed or running to play a pack.
- A second, drifting copy of a pack or of the renderer that someone edits.
- Describing a page as working before it is exercised against the engine.

## Approaches considered

1. **Engine plays packs natively; Mochi is a body with a UI (chosen).** The
   rig renderers and the pack loader move into `jaeger-module-animation`.
   Every app gets the same playback by installing the module. Matches the
   Nov 9 one-engine design and the Nov 22 move plan.
2. **Mochi embeds Jaeger Avatar's app as its stage.** Fastest, but Mochi then
   depends on another application. Jonathan ruled this out.
3. **Play only what the Python adapters can; bake rigs to clips.** Keeps the
   engine untouched but loses live lip sync, emotions and reactions, which
   are the functions the hardware tests exist to check. Ruled out.

## Design

### The dividing rule

Jonathan: "the backend handling all the consistent universal logic would live
in the Jaeger module animation."

Anything every body needs lives in the engine: reading a pack, choosing and
playing a representation, the renderers, the face controller, lip sync,
channels and their frame output, the math, GIF, video, sprite, bitmap and
mscript players. An app holds only what is particular to that body: its
hardware drivers and calibration, its UI, its own assets, and which pack it
boots with. If a second app would have to copy a piece of Mochi's code to
play a pack, that piece is in the wrong repo.

By this rule the preview channels of section 3 are an engine feature
(`open_body` and the players give independent instances); Mochi's server only
decides how many there are and which one is the hardware's.

### No god files

Jonathan, Nov 30: no god files; every core function is its own cleanly
organized sub-file.

- One responsibility per file. The pack format is `avatar/packs.py`; opening
  looks is `avatar/looks.py`; the stream, the channels, the renderer host and
  the state-to-rig mapping each get their own file when they are written.
- Jaeger Avatar's 1,761-line `app.js` is the example of what not to carry
  over. Its driver comes out as several small modules (loading a look, the
  frame loop, lip drive, control mapping, compositing, frame output), not as
  one host file.
- The same holds for Mochi's UI: one file per page and per shared control,
  and for its server: routes grouped by what they serve, not one module.

### 1. Engine (`jaeger-module-animation`)

- `jaeger_animation/avatar/packs.py`: the pack loader and validator, moved
  from `JaegerAvatar/jaeger_avatar/packs.py`.
- `jaeger_animation/avatar/web/`: every rig renderer, moved from
  `JaegerAvatar/app/web/` (`kin/`, `embedded/`, and what the `nori-vrm`,
  `nori-3d`, anime, LED, studies and truth adapters need, with their vendored
  libraries).
- `open_body` accepts a pack folder plus a representation key, beside the
  existing bundle form:
  `open_body(pack=path, representation="kin_demo", ...)`. `body.offers`,
  `body.control`, `body.player`, `body.serve()` and `body.panel()` keep their
  meaning.
- **One renderer draws everything** (Jonathan, Nov 30: the avatars are
  GPU-rendered in the web layer, which is why the UI moved to the new
  standard; the type of asset should not matter). 3D models, 2D rigs,
  sprites, bitmaps, GIFs, video, math animations and real-time drawing all go
  through the same GPU web renderer and come out as frames. This is decision 1
  of the Nov 9 one-engine design.
  - **A host page is written, not moved.** The driver is taken out of
    Jaeger Avatar's `app.js` into the engine as one host page that loads any
    representation, drives it from `avatar-control/v1`, and moves the mouth.
    Jaeger Avatar's app then uses that same host, so there is one driver.
    This is the largest single piece of step 1.
  - The host draws to a canvas at the output's native size and hands each
    frame back to the engine in the existing wire format (an 8-byte `<HHI`
    header, then RGB; `app/display_stream.py`), the same for every look
    (section 3). The 256 x 256 cap is lifted. The engine needs a web view for this. An app with a window uses
    its own; with no window the engine opens a hidden one. *(Claude's call:
    which hidden web view is the builder's choice; no new heavyweight
    dependency if an installed one does it.)*
  - Fact, checked Nov 30: the renderers in `JaegerAvatar/app/web` use three.js
    on WebGL today. WebGPU code exists in the vendored three.js and in
    Aether-UI's animation mockup but the avatars do not run on it yet. **WebGPU is
    the target** (Jonathan, Nov 30: use the current standard so it does not
    have to change again). The renderers are moved into the engine unchanged
    first, so the move can be checked against the original, then switched to
    three.js's `WebGPURenderer`, which falls back to WebGL 2 by itself on a
    machine without WebGPU. Any hand-written GLSL shader is rewritten once in
    three's node/TSL form, which runs on both. New renderer work (the math
    animations, sprites, bitmaps) is written for WebGPU from the start.
  - The Python adapters (bitmap, GIF, image, math, mscript, sprite, video)
    are a **bridge**, not the destination. Each stays until the renderer
    draws that format and old and new have been compared side by side on the
    same machine; then it goes (step 5 of the Nov 22 move plan).
  - The 26 math animations are Python classes that draw with numpy
    (`assets/math/*.py`). A web renderer cannot run them, so each is rewritten
    for the renderer. Until one is, it plays through the bridge.
  - Faces written for an LED panel keep the existing no-browser path
    (`Panel`, the Node face program), which already runs the renderer's own
    arithmetic.
- A robot whose only computer is a microcontroller cannot draw a 3D rig. It
  receives those pixels from the host. This is a property of 3D rendering,
  not of this design, and the UI says so where it applies.
- Jaeger Avatar keeps working. Its server runs on Python 3.13 without Jaeger
  packages, so it cannot import the module yet. Its `app/web/` renderer files
  become a copy made from the engine by a script, with a check that fails
  when the two differ. *(Claude's call)* Nobody edits the copy.
- **Frames reach the bus through the node.** The engine's node gains a pack
  source beside its path-based adapters: told to play a pack representation,
  it opens the body and publishes the body's frames on `/act/display/frame`
  like any other. `Body` itself stays free of the bus. *(Claude's call)*
- A preview is the same body or player with no bus. `play.py` already calls
  adapters without one; its `render` returns a whole list, so a streaming
  loop is added.
- Gate: for every pack and every one of the 109 representations, all three
  formats, the engine produces a non-blank frame, in one test that loops the
  catalog. Rig cases need a GPU and a web view; they are skipped, loudly,
  where there is none, and run on this Mac. *(Claude's call)* The engine's
  and Mochi's suites pass. This replaces the Nov 22 plan's step 4 gate ("a
  bundle built here is byte for byte the one built there"): bundles are no
  longer the unit, so the comparison is rendered frames, old host beside new.

### 2. Packs in Mochi

- `Mochi/avatars/` holds all packs, committed, so a clone is complete.
- `dev/tools/sync_avatars.py` copies `JaegerAvatar/avatars/` in and writes
  `avatars.lock.json` (source commit, one hash per pack). A test fails if the
  folder and the lock disagree. *(Claude's call)*
- `avatar.lock.json`, `vendor/avatar-mochi-*`, the mochi-only check in
  `modules/jaeger_avatar.py` and the old `characters/` folder go once the same
  characters play from `avatars/` and old and new have been compared on the
  same machine. Their content is already preserved file for file under each
  pack's `sources/mochi/`.
- `assets/` is untouched.

### 3. Outputs: one universal stream

Jonathan, Nov 30: streaming is one universal pipeline for any avatar. The
engine creates the animation and outputs a video stream and an audio stream.
It does not know or care whether the consumer is JP01, Mochi or anything
else. The hardware takes that stream and does whatever conversion its display
needs (LCD, LED matrix, rings).

- **The engine's side.** Every channel puts out the same thing for every
  kind of look: video frames and the audio that goes with them. There is no
  per-device code, preset or face in the engine. The per-robot stream code in
  Jaeger Avatar's `hardware.js` (jp01, mochi, momo) is not carried over; it
  is replaced by this one path.
- **The consumer's side.** A web UI view shows the stream. A virtual player
  shows the stream. A hardware node reads the stream and converts it:
  scaling, cropping to its shape, colour order, brightness, gamma, mapping to
  LEDs. All calibration is the hardware node's, in the app that owns the
  hardware, never the engine's.
- A stream is configured when it is opened: size, frame rate, and whether it
  carries audio. Jonathan, Nov 30: configure the stream so no unneeded data
  is generated or processed. A 64 x 64 panel asks for a small stream instead
  of receiving a large one and shrinking it; a channel nobody is reading
  renders nothing. These are numbers, not device knowledge.
- So any look can be sent to any output. A look drawn for a 64 x 64 panel is
  simply a look that reads well small.

Channels:

- The **hardware channel** is the engine node on the bus
  (`/act/display/play` in, `/act/display/frame` out). The real display node
  subscribes to it. Only an explicit "Send to hardware" action, the agent, or
  a show changes it.
- A **preview channel** is a separate engine instance owned by Mochi's server.
  It never publishes on the bus. Each virtual player owns one. *(Claude's
  call: previews stay off the bus so they cannot reach a hardware node by
  mistake.)*
- Each channel is readable as plain pixels over HTTP, in the shape Jaeger
  Avatar's `/hardware/stream/<key>` uses, so `JaegerAvatar/virtual-hardware/display.py`
  and a robot read either.
- A virtual player picks its own avatar, representation, asset, size and
  skin. It can also mirror the hardware channel, read-only.
- Mochi's hardware node keeps its conversion adjustable from the UI and
  config: panel size and shape, brightness, gamma, frame rate, colour order.
  Real panels differ from the model.

### 4. The UI

**Mochi's UI is NexusUI.** Jonathan, Nov 30: NexusUI and Aether UI follow an
identical framework; NexusUI is for Jaeger and engineering projects, Aether UI
is a separate department for software applications. Mochi is a Jaeger
project, so it is built on NexusUI (`~/GITHUB/VisualReactpy`,
`framework/nexusui`) and introduces no theme or component of its own.

- Built in `web/src` (React), served by Mochi's own server. Same tokens,
  typography and controls as Jaeger Avatar.
- Today Mochi holds a *copy* of the NexusUI app shell (`web/src/app-shell`)
  and of the tokens, because NexusUI's React side is not published as a
  package (`dev/docs/NEXUSUI_REVIEW.md`). Jonathan, Nov 30: use whichever is
  easier and already in use. So the copy stays, unedited, and is swapped for
  the installed package when NexusUI ships one.
- A control Mochi needs that NexusUI lacks (a GPU animation canvas, a pop-out
  player frame, a timeline) is added to NexusUI in the shape Aether UI
  already has it, then used here. It is not written inside Mochi.

Home, laid out like Jaeger Avatar's Studio page:

```
┌ nav ─────┬ stage ────────────────┬ chat ─────────────┬ telemetry ┐
│ Workspace│  the avatar, live     │ Talking with …    │ every     │
│ Library  │  view buttons         │                   │ agent     │
│          │                       │ suggestions       │ event     │
│ avatar + │ state · emotes · Rec  │ input · Mic       │           │
│ look pick│ Stop · Send to hw     │                   │           │
│ Settings │                       │                   │           │
└──────────┴───────────────────────┴───────────────────┴───────────┘
```

The emote and action buttons come from `body.offers`, so they are always what
the selected look can do. The avatar picker has a second control for the
representation (LED, 2D, 3D).

Pages, each replacing a Qt tool:

| Page | Replaces | 
| --- | --- |
| Home | avatar window, chat |
| Outputs | virtual LED display, pop-out skinned player, hardware status |
| Avatar library | cast, character cards, character view |
| Assets | asset browser: math, GIF, video, bitmap, mscript, play to any channel |
| MScript editor | mscript editor and graph |
| Sprite editor, Bitmap editor, Character editor | the same three |
| Show | show, stage, timeline, export to MP4 |
| Modules | nodes and modules, switches, bus traffic |
| Voice, Hearing, Vision | the same three tabs |
| Settings | agent, voice, hearing, engine, display and hardware calibration |

Pop-outs are real windows: a route such as `/player/<channel>` opened as its
own window by the app (and by `window.open` in a browser). Skins remain
ordinary assets (`assets/skins`, `docs/SKIN_CONVENTION.md`).

The Qt app is retired page by page: a Qt tool goes when its page has been
compared with it on the same machine. `main.py` then launches the new app.

### 5. Un-archive

Remove the README banner, state Mochi's role as the hardware template, and
update `STATUS`-level docs in both repos so implemented and planned stay
distinct.

## Order, each with its gate

1. **Engine plays packs.** Gate in section 1.
2. **Packs in Mochi, lock removed.** Gate: every pack selectable; Mochi's
   suite passes; old and new Mochi face compared.
3. **Channels.** Gate: a preview playing a different avatar leaves the
   hardware channel's frames unchanged, as a test.
4. **Home and Outputs pages, pop-outs.** Gate: exercised in the running app.
5. **Remaining pages**, one at a time, each retiring its Qt tool.
5b. **Formats move to the renderer**, one at a time (sprite, bitmap, GIF,
   video, mscript, then the math animations), each retiring its Python
   adapter after a side-by-side comparison. Then WebGPU.
6. **Un-archive** lands with step 2, since that is when the claim is true.

## Left to the builder

- The hidden web view for windowless rig rendering.
- How frames travel from the renderer page back to the engine (the existing
  device-stream code is the reference).
- File layout inside `web/src` and the server's routes.
- The order of pages inside step 5.

- How many rig previews run at once (each is a web view on the GPU).

## Open, for Jonathan


- Which real display is wired to Mochi first. Default *(Claude's call)*: the
  JP01 panel (64 x 64 face, 24-LED rings) through its existing frame format,
  with a simulated driver when it is not plugged in.
