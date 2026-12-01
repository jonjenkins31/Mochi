# Packs in Mochi (plan 1 of 4) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The engine reads `avatar/v1` pack folders directly, Mochi ships all 57 packs, and every clip-style look (`character/v1`) plays in Mochi from the pack.

**Architecture:** The pack loader moves from Jaeger Avatar into `jaeger-module-animation` (`jaeger_animation/avatar/packs.py`) and gains two functions that turn a pack look into the engine's existing `Character`, built from the canonical `avatar.yaml`, not from a `sources/` snapshot. Mochi gets `avatars/` by a sync script with a checksum lock and adds those looks to what its animation module offers. Live rigs (59 looks) and screen looks (2) are listed but not played; they are plan 2.

**Tech Stack:** Python 3.11, PyYAML, pytest; `jaeger-module-animation` at `~/GITHUB/jaeger-module-animation/.worktrees/dev` (installed editable in `Mochi/venv`).

**Spec:** `dev/docs/20261130_hardware_template_design.md` (sections "The dividing rule", "1. Engine", "2. Packs in Mochi", "5. Un-archive").

The four plans, in order: **1 packs in Mochi** (this), 2 engine renderer host and the universal stream (rigs play), 3 channels, Outputs page and pop-out players, 4 Studio-style home and the remaining pages.

## Global Constraints

- Jaeger Avatar's `avatars/` is canonical. Nobody edits `Mochi/avatars/`; it changes only by the sync script.
- Root `avatar.yaml` is the truth for a look. `sources/` holds the asset files and provenance only.
- Universal logic lives in the engine. Mochi code may not parse `avatar.yaml` itself.
- `Mochi/characters/`, `vendor/avatar-mochi-*` and `avatar.lock.json` are not touched in this plan.
- `Mochi/assets/` is not touched.
- Engine tests: `cd ~/GITHUB/jaeger-module-animation/.worktrees/dev && ~/GITHUB/Mochi/venv/bin/python -m pytest -q`. One test fails before this plan and is not ours: `test_a_broken_pack_raises_rather_than_vanishing`.
- Mochi tests: `cd ~/GITHUB/Mochi && venv/bin/python -m pytest -q`.
- No commits unless Jonathan asks. Each task ends with its tests run instead.

## Review Focus

1. A look whose `avatar.yaml` names an asset file that is missing: opening it raises `PackError` naming the file; listing still returns the other looks.
2. A pack folder with a broken `avatar.yaml`: `looks()` for the catalog raises naming the folder, it does not silently drop the pack.
3. A rig or screen look passed to `open_look`: raises `PackError` saying it plays through the renderer, never a `KeyError`.
4. `Mochi/avatars/` edited by hand or half-synced: the lock check names every pack that differs.
5. A look name that collides with a folder in `characters/`: both stay reachable (`orbs` is the old folder, `orbs/mochi` the pack look).

---

### Task 1: Engine reads a pack and opens its clip-style looks

**Files:**
- Create: `jaeger_animation/avatar/packs.py` (engine repo) — moved from `JaegerAvatar/jaeger_avatar/packs.py`, unchanged, plus the two functions below
- Modify: `jaeger_animation/characters.py` — split `load_character` so the part after reading the file is callable with data
- Modify: `jaeger_animation/avatar/__init__.py` — export `looks`, `open_look`, `PackError`
- Test: `tests/test_avatar_packs.py`

**Interfaces:**
- Produces:
  - `characters.character_from_data(root: pathlib.Path, data: dict, source: str) -> Character` — what `load_character` did after parsing; `source` is the file named in errors. `load_character(root)` becomes a call to it.
  - `packs.looks(folder: Path) -> list[dict]` — one row per representation of one pack: `{'pack', 'key', 'name', 'format', 'adapter', 'playable': bool, 'reason': str}`. `playable` is true only for a `character/v1` look that `open_look` can open; `reason` is `''` then, otherwise why not.
  - `packs.open_look(folder: Path, key: str) -> Character` — builds the manifest from `avatar.yaml` (presentation without `defaults`, plus `schema: character/v1`, `character: <pack id>`, `name`, `version`; the same fields `JaegerAvatar/jaeger_avatar/deploy.py:legacy_manifest` produces) and returns `character_from_data(local_path(folder, rep['root']), manifest, '<folder>/avatar.yaml')`. Raises `PackError` for an unknown key, a non-`character/v1` format ("plays through the renderer host"), or a missing asset.

- [ ] **Step 1: Write the failing tests** in `tests/test_avatar_packs.py`:
  - `test_open_look_builds_a_character_from_avatar_yaml(tmp_path)`: write a pack `demo` with one 4x4 PNG and one `character/v1` look (`kind: clip_set`, `render: {adapter: image, asset: face.png}`, `expressions: {idle: {asset: face.png}}`, `default_expression: idle`) and no `character.yaml` anywhere; assert `open_look(folder, 'still').adapter == 'image'` and `play.render(str(c.asset_path), adapter='image', width=8, height=8, max_frames=1)` returns one frame with a non-zero pixel.
  - `test_looks_lists_every_representation_and_says_why_one_cannot_play(tmp_path)`: same pack plus a `avatar/rig-v1` look; assert two rows, `playable` True then False, and the rig's `reason` contains `renderer`.
  - `test_open_look_refuses_a_rig_with_a_pack_error`, `test_open_look_names_a_missing_asset` (delete the PNG; `PackError` message contains `face.png`), `test_open_look_unknown_key_is_a_pack_error`.
  - `test_every_clip_style_look_in_the_catalog_renders`: catalog root from `$JAEGER_AVATARS`, else `~/GITHUB/JaegerAvatar/avatars`; `pytest.skip` loudly if absent. For every pack and every row of `looks()` with `format == 'character/v1'`: it is `playable`, and rendering its default expression at 64 x 64 for up to 3 frames gives at least one frame that is not all zero. Collect failures and assert the list is empty so one run shows them all.
- [ ] **Step 2: Run** `pytest tests/test_avatar_packs.py -q` — expect ImportError (`jaeger_animation.avatar.packs`).
- [ ] **Step 3: Implement.** Copy `packs.py` verbatim, add the header line the other moved files carry ("Moved from JaegerAvatar (jaeger_avatar/packs.py) on November 30, 2026; until that copy is removed, a fix there is made here too."), add `looks` and `open_look`, split `load_character`.
- [ ] **Step 4: Run** the engine suite. Expected: the new tests pass; nothing else changes (one known failure). If catalog looks fail the render test, fix the engine or the manifest building, not the test; a look that truly cannot play (no expressions declared) must come back `playable: False` with its reason, and the test then asserts on the reason instead.

### Task 2: Mochi ships the packs

**Files:**
- Create: `dev/tools/sync_avatars.py`, `avatars/` (57 packs), `avatars.lock.json`
- Test: `dev/tests/test_avatars.py`

**Interfaces:**
- Produces:
  - `sync_avatars.tree_hash(folder: Path) -> str` — sha256 over sorted relative paths and file bytes, skipping `__pycache__` and `.DS_Store`.
  - `sync_avatars.sync(source: Path, dest: Path, lock: Path) -> dict` — validates the source catalog with the engine's `validate_catalog`, replaces `dest` with a copy, writes `{'schema': 'avatars-lock/v1', 'source_commit': <git rev-parse HEAD of source's repo>, 'packs': {id: tree_hash}}`.
  - `sync_avatars.check(dest: Path, lock: Path) -> list[str]` — ids that are missing, extra or different; `[]` when clean.
  - CLI: `venv/bin/python dev/tools/sync_avatars.py [--source ~/GITHUB/JaegerAvatar/avatars] [--check]`; `--check` exits 1 and prints the ids when not clean.
- Consumes: `jaeger_animation.avatar.packs.validate_catalog`, `looks` (Task 1).

- [ ] **Step 1: Write the failing tests**: `test_sync_then_check_is_clean(tmp_path)` (two tiny packs), `test_check_names_an_edited_pack`, `test_check_names_a_missing_and_an_extra_pack`, `test_shipped_avatars_match_the_lock` (`check(ROOT/'avatars', ROOT/'avatars.lock.json') == []`), `test_shipped_catalog_has_every_pack` (57 packs, 109 looks, 48 of them `character/v1`).
- [ ] **Step 2: Run** `venv/bin/python -m pytest dev/tests/test_avatars.py -q` — expect failures.
- [ ] **Step 3: Implement** the script; run it to create `avatars/` and the lock.
- [ ] **Step 4: Run** the Mochi suite — expect all pass.

### Task 3: Mochi offers and plays the pack looks

**Files:**
- Modify: `modules/jaeger_animation.py` (`available`, `load`, a new `pack_looks`)
- Test: `dev/tests/test_avatars.py`

**Interfaces:**
- Consumes: `looks`, `open_look` (Task 1); `avatars/` (Task 2).
- Produces:
  - `modules.jaeger_animation.AVATARS = project_root() / 'avatars'`
  - `pack_looks() -> list[dict]` — `looks()` rows for every pack in `AVATARS`.
  - `available()` — the existing names, then `'<pack>/<key>'` for every playable pack look.
  - `load(name)` — a name containing `/` opens `open_look(AVATARS / pack, key)`; anything else behaves as before.

- [ ] **Step 1: Write the failing tests**: `test_available_adds_pack_looks_and_keeps_old_names` (`'orbs/mochi' in available()` and the old `characters/` names still present), `test_load_opens_a_pack_look` (`load('orbs/mochi').adapter == 'math'`), `test_load_of_a_rig_look_says_it_needs_the_renderer` (`load('vita/nori_demo')` raises with `renderer` in the message), `test_pack_looks_counts` (109 rows).
- [ ] **Step 2: Run** — expect failures.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the Mochi suite; then `venv/bin/python main.py jaeger --character orbs/mochi --no-cycle` for 5 seconds and confirm a face draws (the Qt player is the consumer until plan 4 replaces it).

### Task 4: Un-archive

**Files:**
- Modify: `README.md` (replace the ARCHIVED banner)

- [ ] **Step 1:** Replace the banner with Mochi's role: the hardware-robot template and the place avatar packs are tested on hardware. State what is true after this plan (ships all 57 packs; clip-style looks play from them) and what is planned (live rigs through the engine's renderer, the universal stream, virtual players, the rebuilt UI), linking the design doc.
- [ ] **Step 2: Run** `git diff --check`.
