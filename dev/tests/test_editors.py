"""The integrated editors preserve the Mochi 3.0 file contracts."""

from __future__ import annotations

import pathlib
import time
from types import SimpleNamespace

import yaml

from interfaces.bitmap_editor import pack_bitmap, unpack_bitmap
from interfaces.character_editor import character_asset_rows
from interfaces.mscript_editor import build_mscript, parse_mscript, parse_resources
from interfaces.modules import module_inventory
from interfaces.sprite_editor import build_sprite_script, parse_sprite_script
from modules import jaeger_animation as animation


ROOT = pathlib.Path(__file__).resolve().parents[2]


class _FakeSession:
    """The engine's two self-speech hooks, which nothing in Mochi called
    until the voice loop started answering itself."""

    def __init__(self) -> None:
        self.paused = False
        self.last_reply_text = ""
        self.followups = 0

    def set_paused(self, paused: bool) -> None:
        self.paused = bool(paused)

    def remember_reply(self, text: str) -> None:
        self.last_reply_text = text

    @property
    def adapter(self):
        return self

    def open_followup(self) -> None:
        self.followups += 1


class _FakeSupervisor:
    """The audio switches talk to the supervisor, not to a widget.

    Enough of ``jaeger_os.app.supervisor.Supervisor`` to prove that:
    starting really means starting a node, and the checkbox reads its
    state back rather than remembering the click.
    """

    def __init__(self, declared: tuple[str, ...] = ("audio_io", "vision")) -> None:
        self.running: set[str] = set()
        self.declared = declared
        self.session = _FakeSession()

    def ls(self) -> list[dict]:
        """What the manual node strip enumerates — the manifest's nodes
        and what the supervisor is doing with each."""
        return [{"id": node_id, "tier": "app", "backend": "inproc",
                 "state": "running" if node_id in self.running else "stopped",
                 "uptime_s": 1.0 if node_id in self.running else 0.0,
                 "restarts": 0}
                for node_id in self.declared]

    def node(self, node_id: str):
        """The live node object, as `Supervisor.node()` hands it over —
        `None` for anything not running, which is what the self-speech
        gate has to cope with every time the microphone is off."""
        return self if node_id in self.running else None

    def has(self, node_id: str) -> bool:
        return True

    def is_running(self, node_id: str) -> bool:
        return node_id in self.running

    def start(self, node_id: str) -> None:
        self.running.add(node_id)

    def stop(self, node_id: str) -> None:
        self.running.discard(node_id)


def test_mscript_sections_and_resources_round_trip():
    text = build_mscript(
        "SPRITE K[1] D[0.5] SRC[1,2,32,32]\nWAIT D[0.5]",
        [("K[1]", "characters/Patric/assets/patric_emotes.bmp")],
        header=["! preserved header"],
    )
    sections = parse_mscript(text)
    assert sections["_header"] == ["! preserved header", ""]
    assert parse_resources(sections["resources"]) == [
        ("K[1]", "characters/Patric/assets/patric_emotes.bmp")]
    assert sections["main"][0].startswith("SPRITE K[1]")


def test_sprite_timeline_round_trip():
    sprites = [[1, 2, 32, 32], [40, 2, 32, 32]]
    timeline = [
        {"cmd": "sprite", "index": 0},
        {"cmd": "delay", "duration": 0.25},
        {"cmd": "sprite", "index": 1},
    ]
    text = build_sprite_script("K[1]", "assets/sheet.png", sprites, timeline)
    resource_id, path, parsed_sprites, parsed_timeline = parse_sprite_script(text)
    assert resource_id == "K[1]"
    assert path == "assets/sheet.png"
    assert parsed_sprites == sprites
    assert parsed_timeline == timeline


def test_legacy_sprite_editor_scripts_point_to_existing_atlases():
    scripts = [
        ROOT / "assets/mscripts/demo_sprite.mscript",
        ROOT / "assets/mscripts/demo_sprite_ Patric Sprite.mscript",
    ]
    for script in scripts:
        _resource_id, image, sprites, timeline = parse_sprite_script(
            script.read_text(encoding="utf-8"))
        assert (ROOT / image).is_file(), script
        assert sprites and timeline


def test_every_character_state_maps_to_an_existing_render_asset():
    kinds = {}
    for name in animation.available():
        character = animation.load(name)
        rows = character_asset_rows(character)
        assert rows, name
        assert all(row["exists"] for row in rows), name
        kinds[name] = (character.kind, character.adapter)

    assert kinds["cat"] == ("sprite_sheet", "sprite")
    assert kinds["bitmap_man"] == ("clip_set", "bitmap")
    assert kinds["mochi"] == ("clip_set", "video")


def test_cat_exposes_generated_and_legacy_sprite_assets():
    path = ROOT / "characters/Cyber Cat/character.yaml"
    manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(manifest["assets"]) == {"generated", "legacy"}
    for asset in manifest["assets"].values():
        assert (path.parent / asset["file"]).is_file()
        assert (path.parent / asset["properties"]).is_file()


def test_cat_sprite_editor_previews_each_assets_declared_default(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from interfaces.sprite_editor import SpriteEditorTab

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    previews = []
    editor = SpriteEditorTab(
        None, (QtCore, QtGui, QtWidgets),
        on_preview=lambda path, src: previews.append((path.name, src)),
    )
    try:
        assert editor.load_character(animation.load("cat"))
        assert editor.character_asset_box.currentText() == "generated"
        assert editor.sprite_list.currentRow() == 17
        assert previews[-1] == ("cat.png", [1024, 128, 128, 128])

        editor.character_asset_box.setCurrentText("legacy")
        qt_app.processEvents()
        assert editor.sprite_list.currentRow() == 24
        assert previews[-1] == (
            "1B47E7EA-F50C-47B9-A58B-A426C4CEDEAB_1_105_c.jpeg",
            [29, 777, 86, 79],
        )
    finally:
        editor.close()


def test_every_character_owns_valid_motion_scripts():
    manifests = sorted((ROOT / "characters").glob("*/character.yaml"))
    assert manifests
    for manifest_path in manifests:
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        motion = manifest.get("motion_scripts")
        assert motion, manifest_path
        scripts_dir = manifest_path.parent / motion["root"]
        scripts = sorted(scripts_dir.glob("*.mscript"))
        assert scripts, manifest_path
        assert (manifest_path.parent / motion["default"]).is_file()
        for script in scripts:
            sections = parse_mscript(script.read_text(encoding="utf-8"))
            resources = parse_resources(sections.get("resources", []))
            # A script has a [Main] program, or [Track_*] channels, or
            # both. Track-only is a scene authored as a listing — see
            # core/scenes.compile_timeline.
            tracks = [k for k in sections if k.startswith("track_")]
            assert sections.get("main") or tracks, script
            assert resources, script
            for _resource_id, resource in resources:
                assert (ROOT / resource).is_file(), (script, resource)


def test_every_character_folder_is_a_complete_pack():
    folders = sorted(path for path in (ROOT / "characters").iterdir()
                     if path.is_dir())
    assert folders
    import yaml as _yaml
    checked = 0
    for folder in folders:
        sheet_path = folder / "character.yaml"
        if not sheet_path.is_file():
            # Not a pack yet. Discovery uses exactly this rule — a
            # folder with no sheet is skipped — so a half-made one is
            # allowed to sit there without failing the suite.
            continue
        checked += 1
        assert (folder / "mscripts").is_dir(), folder
        # A pack needs the art it DECLARES, not an assets folder. `Orbs`
        # is procedural — every dot is computed, so it ships one .py and
        # no artwork at all, and demanding an empty assets/ from it
        # would be the test describing a convention rather than a rule.
        sheet = _yaml.safe_load(sheet_path.read_text(encoding="utf-8")) or {}
        asset = str((sheet.get("render") or {}).get("asset") or "")
        assert asset, f"{folder}: render.asset is not declared"
        assert (folder / asset).is_file(), f"{folder}: missing {asset}"
        if sheet.get("kind") != "procedural":
            assert (folder / "assets").is_dir(), folder
    assert checked >= 18, f"only {checked} packs found"


def test_character_motion_playback_uses_the_project_as_asset_root():
    published = []

    class Bus:
        def publish(self, message):
            published.append(message)

    script = ROOT / "characters/Cyber Cat/mscripts/talking.mscript"
    animation.play_file(Bus(), script, loop=False)
    assert published[0].params["asset_root"] == str(ROOT)


def test_sprite_region_preview_publishes_the_selected_crop():
    published = []

    class Bus:
        def publish(self, message):
            published.append(message)

    image = ROOT / "characters/Cyber Cat/assets/cat.png"
    animation.play_sprite_region(Bus(), image, [1024, 128, 128, 128])
    assert published[0].adapter == "sprite"
    assert published[0].asset_path == str(image)
    assert published[0].params["src"] == (1024, 128, 128, 128)


def test_module_inventory_uses_the_concrete_imported_provider_name():
    node = SimpleNamespace(
        id="voice", slot="tts", factory="jaeger_kokoro_tts.node:make",
        package="jaeger-kokoro-tts", enabled=True,
    )
    candidate = SimpleNamespace(
        id="org.jenkinsrobotics.tts.kokoro", name="JaegerKokoroTTS",
        type="module", implementation="kokoro",
        module="kokoro_tts", slot="tts",
        factory="jaeger_kokoro_tts.node:make", version="2.0.0",
        source_dir=ROOT.parent / "JaegerKokoroTTS", kind="engine",
        consumes=[], produces=[], tools=[],
    )
    supervisor = SimpleNamespace(ls=lambda: [{"id": "voice", "state": "running"}])
    app = SimpleNamespace(
        spec=SimpleNamespace(nodes=[node]), supervisor=supervisor, root=ROOT)
    rows = module_inventory(app, {"tts": [candidate]})
    assert rows[0]["provider"] == "jaeger_kokoro_tts"
    assert rows[0]["id"] == "org.jenkinsrobotics.tts.kokoro"
    assert rows[0]["name"] == "JaegerKokoroTTS"
    assert rows[0]["implementation"] == "kokoro"
    assert rows[0]["selected"] is True
    assert rows[0]["state"] == "running"


def test_missing_module_inventory_still_shows_its_import_name():
    node = SimpleNamespace(
        id="voice", slot="tts", factory="",
        package="jaeger-kokoro-tts", enabled=True,
    )
    app = SimpleNamespace(
        spec=SimpleNamespace(nodes=[node]), supervisor=None, root=ROOT)
    rows = module_inventory(app, {"tts": []})
    assert rows[0]["provider"] == "jaeger_kokoro_tts"
    assert rows[0]["state"] == "missing"


def test_modules_tab_tick_leaves_an_unchanged_tree_alone(monkeypatch):
    """The 1 s refresh used to clear() the tree on every tick, dropping it
    to zero rows. Qt's accessibility bridge answers an empty model by
    asking for row 0 anyway, so the console filled with
    "Cell requested for row 0 is out of bounds" once a second, forever."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets

    from interfaces.modules import ModulesTab

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    node = SimpleNamespace(
        id="voice", slot="tts", factory="jaeger_kokoro_tts.node:make",
        package="jaeger-kokoro-tts", enabled=True,
    )
    candidate = SimpleNamespace(
        module="kokoro_tts", slot="tts",
        factory="jaeger_kokoro_tts.node:make", version="2.0.0",
        source_dir=ROOT.parent / "JaegerKokoroTTS", kind="engine",
        consumes=[], produces=[], tools=[],
    )
    state = {"value": "running"}
    supervisor = SimpleNamespace(ls=lambda: [{"id": "voice",
                                              "state": state["value"]}])
    app = SimpleNamespace(
        spec=SimpleNamespace(nodes=[node]), supervisor=supervisor, root=ROOT)

    tab = ModulesTab(app, (QtCore, QtGui, QtWidgets))
    tab._timer.stop()
    tab._discovered = {"tts": [candidate]}
    tab.refresh_runtime()
    assert tab.table.topLevelItemCount() == 1

    clears: list[int] = []
    tab.table.clear = lambda: clears.append(1)
    tab.refresh_runtime()
    tab.refresh_runtime()
    assert clears == [], "unchanged inventory still rebuilt the tree"

    # A node changing state is a real change and must still redraw.
    state["value"] = "stopped"
    tab.refresh_runtime()
    assert clears, "a real inventory change was not drawn"


def test_imported_module_integrations_use_provider_filenames():
    expected = {
        "jaeger_animation.py",
        "jaeger_kokoro_tts.py",
        "jaeger_whisper_stt.py",
    }
    assert expected <= {path.name for path in (ROOT / "modules").glob("*.py")}
    assert not {"animation.py", "tts.py", "stt.py"} & {
        path.name for path in (ROOT / "modules").glob("*.py")}


def test_all_legacy_procedural_scenes_render_a_frame():
    from jaeger_animation.adapters import MathAdapter

    scenes = sorted((ROOT / "assets/math").glob("*.py"))
    assert len(scenes) == 26
    for scene in scenes:
        adapter = MathAdapter()
        try:
            adapter.open(str(scene), width=64, height=48, params={})
            frame = adapter.next_frame(0.0)
            assert frame is not None, scene
            assert len(frame.data) == 64 * 48 * 4, scene
        finally:
            adapter.close()


def test_every_global_mscript_resource_uses_a_live_project_path():
    scripts = sorted((ROOT / "assets/mscripts").glob("*.mscript"))
    assert len(scripts) == 17
    for script in scripts:
        sections = parse_mscript(script.read_text(encoding="utf-8"))
        for _key, resource in parse_resources(sections.get("resources", [])):
            assert (ROOT / resource).is_file(), (script, resource)


def test_bitmap_editor_preserves_row_padding_and_msb_order():
    pixels = [
        [True, False, False, False, False, False, False, True, True],
        [False, True, False, True, False, True, False, True, False],
    ]
    packed = pack_bitmap(pixels)
    assert packed == {"width": 9, "height": 2,
                      "data": [0x81, 0x80, 0x55, 0x00]}
    width, height, decoded = unpack_bitmap(packed)
    assert (width, height, decoded) == (9, 2, pixels)


def test_character_framing_reaches_the_media_adapter():
    published = []

    class Bus:
        def publish(self, message):
            published.append(message)

    animation.play(Bus(), animation.load("mochi"), "scene_0", "primary")
    assert published[0].adapter == "video"
    assert published[0].params["fit"] == "contain"


def test_real_legacy_mscript_event_changes_the_keyed_scene():
    from jaeger_animation.adapters import MScriptAdapter

    adapter = MScriptAdapter()
    adapter.open(
        str(ROOT / "assets/mscripts/demo_math_eyes_sequence.mscript"),
        width=128, height=64, params={"asset_root": str(ROOT)})
    try:
        adapter.next_frame(0.0)
        scene = adapter._active._script
        assert scene.is_asleep is True
        # D[11] expires, then the explicit WAIT D[1] begins.
        adapter.next_frame(11.0)
        adapter.next_frame(12.0)
        assert adapter._active._script is scene
        assert scene.is_asleep is False
    finally:
        adapter.close()


def test_window_contains_migrated_editors_and_node_surfaces(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MOCHI_NO_CYCLE", "1")
    from PySide6 import QtWidgets
    from jaeger_os import InProcBus
    from interfaces.window import MochiWindow

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = SimpleNamespace(
        bus=InProcBus(),
        config={"player": {"character": "emotes", "scale": 1}},
        spec=SimpleNamespace(nodes=[]), supervisor=None, root=ROOT,
    )
    window = MochiWindow(app)
    try:
        tabs = [window.widget.tabText(i) for i in range(window.widget.count())]
        assert tabs == [
            "Face", "Cast", "Characters", "MScript Editor", "Assets", "Modules",
            "Runtime", "Show", "Scripts", "Stage", "Windows", "Chat", "Voice",
            "Hearing", "Vision",
        ]
        assert window.window_manager.popup.player.skins["tv1"].image.is_file()
        window.face.popup_btn.click()
        qt_app.processEvents()
        assert window.window_manager.popup.player.isVisible()
        window.window_manager.popup.player.hide()
        # The Chat tab follows the module, not a hardcoded state: usable
        # when a mind is installed, and explicit about it when not.
        from modules import jaeger_agent as mind
        assert window.chat.entry.isEnabled() is mind.available()
        assert window.chat.state.text().startswith("mind: ")
        # The hidden bitmap editor must still expose a valid table model to
        # macOS accessibility before a bitmap character is selected.
        assert window.character_editor.bitmap_editor.grid.rowCount() == 1
        assert window.character_editor.bitmap_editor.grid.columnCount() == 1
        window.character_editor.select_character("bitmap_man")
        qt_app.processEvents()
        assert window.face.character.name == "bitmap_man"
        assert window.mscript_editor.character.name == "bitmap_man"
        assert window.stage.character.name == "bitmap_man"
        assert (ROOT / "characters/bitmap man/mscripts") in \
            window.mscript_editor.current_path.parents
        assert window.character_editor.editor_stack.currentWidget() is \
            window.character_editor.bitmap_editor.widget
        assert window.character_editor.bitmap_editor.path.is_file()
        assert window.character_editor.bitmap_editor.grid.isEnabled()

        # Reproduce the reported failure: start on one pack, switch from the
        # main Face selector, then press Play in MScript Editor. The emitted
        # asset must belong to the NEW pack, never the startup/Orbs pack.
        played = []
        from jaeger_os import topics
        app.bus.subscribe(topics.ACT_DISPLAY_PLAY, played.append)
        window.face.pack_box.setCurrentText("eric")
        qt_app.processEvents()
        assert window.character_editor.character.name == "eric"
        assert window.mscript_editor.character.name == "eric"
        assert window.stage.character.name == "eric"
        window.mscript_editor.play_script()
        # Wait for the SCRIPT, not for any command. The bus delivers on
        # its own thread and the pack switch publishes a face first, so
        # "played is non-empty" was satisfied before play_script's
        # command had been delivered at all.
        deadline = time.time() + 2.0
        while not any(c.asset_path.endswith(".mscript") for c in played) \
                and time.time() < deadline:
            qt_app.processEvents()
            time.sleep(0.01)
        assert played
        # Find the SCRIPT command rather than assuming it is last. The
        # Face tab's expression cycler keeps publishing after a pack
        # switch, so `played[-1]` is whatever it did most recently —
        # which made this assertion a race the moment a pack grew more
        # expressions to cycle through.
        scripts = [c for c in played if c.asset_path.endswith(".mscript")]
        assert scripts, [c.asset_path for c in played]
        assert "characters/Eric/mscripts/" in scripts[-1].asset_path
        assert not any("Orbs" in c.asset_path for c in played)
    finally:
        window.close()
        app.bus.close()


def test_window_gallery_only_offers_archives_that_are_still_on_disk():
    """Deleting an archive generation must remove its rows, not break them.

    Every window it listed has a v5 tab, so the gallery is a reference, not
    a dependency: the assertion is that it never offers a launch button for
    a file that is gone.
    """
    from interfaces.legacy_windows import legacy_window_specs

    specs = legacy_window_specs(ROOT)
    assert all(spec.source.is_file() for spec in specs)
    # JaegerAI joined the gallery: a sibling product's UI, offered for
    # review beside what replaced it. Same rule — a row only exists if
    # the thing it launches is on disk.
    assert {spec.generation for spec in specs} <= {
        "Mochi 3.0", "Mochi v4", "JaegerAI"}


def test_every_archived_editor_has_a_live_replacement_tab(monkeypatch):
    """The 3.0 authoring tools survive their archive being deleted."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MOCHI_NO_CYCLE", "1")
    from PySide6 import QtWidgets
    from jaeger_os import InProcBus
    from interfaces.window import MochiWindow

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = SimpleNamespace(
        bus=InProcBus(),
        config={"player": {"character": "emotes", "scale": 1}},
        spec=SimpleNamespace(nodes=[]), supervisor=None, root=ROOT,
    )
    window = MochiWindow(app)
    try:
        editor = window.character_editor
        # A gif pack selects the asset map, and the sprite and bitmap editors
        # stay reachable anyway — 3.0 launched each as its own script.
        editor.select_character("mochi")
        qt_app.processEvents()
        assert editor.editor_stack.currentWidget() is editor.mapping_editor.widget
        for index, widget in enumerate((editor.sprite_editor.widget,
                                        editor.bitmap_editor.widget,
                                        editor.mapping_editor.widget)):
            editor.editor_box.setCurrentIndex(index)
            qt_app.processEvents()
            assert editor.editor_stack.currentWidget() is widget
            assert editor.pages.tabText(1) == editor.editor_box.itemText(index)
        assert callable(editor.bitmap_editor.open_bitmap)
    finally:
        window.close()
        app.bus.close()


def test_popup_player_restores_skin_and_settings_contract():
    from interfaces.popup_player import discover_skins, load_player_settings

    skins = discover_skins(ROOT)
    assert set(skins) >= {"tv1"}
    assert skins["tv1"].screen_bbox == (425, 289, 150, 150)
    settings = load_player_settings(ROOT)
    assert settings.skin == "tv1"
    assert settings.canvas == (512, 512)
    assert settings.topmost is True


# ── the mind: a chatbot, not an agent ────────────────────────────

def test_mind_topics_match_the_module():
    """The integration copies jaeger-agent's topic strings as literals so
    a surface can name them with the module absent. This is what stops
    that copy from drifting into a tab that subscribes to nothing."""
    from modules import jaeger_agent as mind

    mind.chat_only()
    from jaeger_agent.core import messages

    assert mind.CHAT_SAY == messages.CHAT_INPUT_TOPIC
    assert mind.CHAT_REPLY == messages.CHAT_REPLY_TOPIC
    assert mind.AGENT_STATE == messages.AGENT_STATE_TOPIC


def test_the_mind_is_asked_for_the_bare_loop():
    """~96 tool schemas are ~15,000 tokens against a 4096-token window.
    Mochi wants a character that answers, not one that runs code."""
    import os
    from modules import jaeger_agent as mind

    previous = os.environ.pop(mind.NO_TOOLS_ENV, None)
    try:
        mind.chat_only()
        assert os.environ[mind.NO_TOOLS_ENV] == "1"
    finally:
        if previous is None:
            os.environ[mind.NO_TOOLS_ENV] = "1"   # the suite runs tool-free
        else:
            os.environ[mind.NO_TOOLS_ENV] = previous


def test_a_blank_model_path_is_resolved_before_boot():
    """The node reads its config once at setup, so an empty `model_path`
    in the manifest has exactly one chance to be filled in."""
    from modules import jaeger_agent as mind

    served = {"provider": "lmstudio", "model": "google/gemma-4-e4b"}
    assert mind.resolve_model(served) == "google/gemma-4-e4b"
    assert "model_path" not in served     # nothing to look for

    pinned = {"provider": "llama_cpp", "model_path": "/models/pinned.gguf"}
    assert mind.resolve_model(pinned) == "/models/pinned.gguf"

    blank = {"provider": "llama_cpp", "model_path": ""}
    assert mind.resolve_model(blank) == mind.find_model()
    assert "model_path" in blank          # always written back


def test_chat_tab_publishes_a_turn_and_renders_the_reply(monkeypatch):
    """The whole integration: publish ChatMessage, render ChatReply.

    Driven with the real module's messages on a real bus, so this fails
    if either topic or field name changes underneath the tab."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus
    from modules import jaeger_agent as mind

    mind.chat_only()
    from jaeger_agent import AgentState, ChatMessage, ChatReply
    from interfaces.chat import ChatTab

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    seen: list[ChatMessage] = []
    bus.subscribe(mind.CHAT_SAY, seen.append)
    tab = ChatTab(SimpleNamespace(bus=bus), (QtCore, QtGui, QtWidgets))
    try:
        tab.entry.setText("hello")
        tab.send()
        deadline = time.time() + 2.0
        while not seen and time.time() < deadline:
            qt_app.processEvents()
        assert [m.text for m in seen] == ["hello"]
        assert seen[0].session == tab.session

        bus.publish(AgentState(state="thinking", session=tab.session))
        bus.publish(ChatReply(text="hi there", session=tab.session))
        deadline = time.time() + 2.0
        while "hi there" not in tab.log.toPlainText() and time.time() < deadline:
            tab._drain()
            qt_app.processEvents()
        # The colon is gone: the speaker is a coloured run now, and
        # punctuation that repeats what the colour already says is
        # noise in a transcript meant to be skimmed.
        assert "you  hello" in tab.log.toPlainText()
        # The CHARACTER's name, not the app's — Mochi is the shell.
        assert "hi there" in tab.log.toPlainText()
        assert "mochi  hi there" not in tab.log.toPlainText()

        # A new conversation is a new session id, not a cleared widget —
        # otherwise the model still remembers what the log stopped showing.
        before = tab.session
        tab.new_conversation()
        assert tab.session != before
    finally:
        tab.close()
        bus.close()


def test_the_manifest_binds_the_mind_by_slot_and_never_by_name():
    """Swapping brains must stay an install, not an edit."""
    import tomllib

    manifest = tomllib.loads((ROOT / "jaeger.toml").read_text())
    mind_node = [n for n in manifest["node"] if n["id"] == "mind"][0]
    assert mind_node["slot"] == "mind"
    assert "factory" not in mind_node
    assert mind_node["optional"] is True   # no brain is still a character
    assert manifest["config"]["mind"]["provider"] == "llama_cpp"


# ── the node view is the same document ───────────────────────────

def test_every_script_survives_a_trip_through_the_nodes():
    """The node view is a RENDERING, not an importer. Open any script,
    look at it as nodes, save: byte for byte the same file. Anything
    less and switching views silently rewrites the author's work —
    comments, spacing, and commands this app has never heard of."""
    from interfaces.mscript_editor import build_steps, parse_mscript, parse_steps

    scripts = (sorted((ROOT / "assets/mscripts").glob("*.mscript"))
               + sorted((ROOT / "characters").rglob("*.mscript")))
    assert scripts, "no motion scripts to check"
    for path in scripts:
        sections = parse_mscript(path.read_text())
        # every section that holds steps, not just [Main] — a track is
        # steps too, and must survive the node view identically
        for name, body in sections.items():
            if name != "main" and not name.startswith("track_"):
                continue
            assert build_steps(parse_steps(body)) == "\n".join(body), \
                f"{path.name} [{name}] changed just by being looked at"


def test_a_comment_is_a_step_and_not_a_command():
    """Dropping notes and blank lines would be the easy way to build
    this, and it loses exactly what an operator wrote for themselves."""
    from interfaces.mscript_editor import build_steps, parse_steps

    steps = parse_steps(["! why this exists", "", "BITMAP K[1] D[1.0]"])
    assert [s.is_note for s in steps] == [True, True, False]
    assert steps[2].command == "BITMAP"
    assert steps[2].args == {"K": "1", "D": "1.0"}
    assert build_steps(steps) == "! why this exists\n\nBITMAP K[1] D[1.0]"


def test_a_jump_step_resolves_the_label_it_names():
    """`LBL[1:top]` and `JMP LBL[1]` are the same label — the name is a
    comment, and the engine strips it. If the graph did not, the wire
    between a loop's two ends would never be drawn."""
    from interfaces.mscript_editor import parse_steps

    top, jump, other = parse_steps(["LBL[1:top]", "JMP LBL[1]", "WAIT D[1.0]"])
    assert top.label() == jump.label() == 1
    assert other.label() is None


def test_a_step_rewritten_by_the_form_stays_playable():
    """Editing an argument regenerates the line, so the spelling it
    produces has to be the spelling the engine parses."""
    from interfaces.mscript_editor import Step, parse_steps, render_step

    assert render_step("BITMAP", {"K": "1", "D": "2.0"}) == "BITMAP K[1] D[2.0]"
    # LBL carries its id on the command token; JMP takes it as an argument.
    assert render_step("LBL", {"LBL": "1:top"}) == "LBL[1:top]"
    assert render_step("JMP", {"LBL": "1"}) == "JMP LBL[1]"
    step = Step(command="WAIT", args={"D": "1.0"}, raw="WAIT D[1.0]")
    step.retype("WAIT", {"D": "0.25"})
    assert parse_steps([step.raw])[0].args == {"D": "0.25"}


def test_the_nodes_and_the_text_are_one_document(monkeypatch):
    """Two views, one buffer. An edit made as nodes has to arrive in the
    text the Save button writes — otherwise the graph is a toy beside
    the real editor."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus
    from interfaces.mscript_editor import MscriptEditorTab

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    tab = MscriptEditorTab(SimpleNamespace(bus=InProcBus()),
                           (QtCore, QtGui, QtWidgets))
    tab.load_path(ROOT / "assets/mscripts/demo_wink.mscript")
    before = tab.editor.toPlainText()

    tab.show_view(1)
    assert len(tab.graph._items) == len(before.splitlines())
    assert not tab.editor.document().isModified(), \
        "merely opening the node view modified the document"

    tab.graph.palette_box.setCurrentText("JMP")
    tab.graph.add_step()
    assert tab.editor.document().isModified()
    assert tab.editor.toPlainText().splitlines()[-1] == "JMP LBL[1]"


# ── the voice loop must not answer itself ────────────────────────

def _voice_tab(monkeypatch, mode="assistant"):
    """A Chat tab with the ears and the voice both running."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus
    from modules import jaeger_agent as mind
    from interfaces.chat import ChatTab

    mind.chat_only()
    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    app = SimpleNamespace(
        bus=bus, supervisor=_FakeSupervisor(),
        config={"voice": {"mode": mode}, "stt": {}, "tts": {},
                "audio_io": {"capture": False}})
    tab = ChatTab(app, (QtCore, QtGui, QtWidgets))
    for box in (tab.mic, tab.speak):
        box.setChecked(True)
    deadline = time.time() + 3.0
    while not (tab._mic_on and tab._speak_replies) and time.time() < deadline:
        tab._drain(); qt_app.processEvents()
    return tab, app, bus, qt_app


def test_the_character_does_not_answer_its_own_voice(monkeypatch):
    """The bug this was written for: reply plays, the mic hears it, the
    STT transcribes it, the mind answers THAT, forever.

    The reply is spoken, the speaker reports playing, and a transcript
    of our own words arrives while it is. It must not become a turn."""
    from jaeger_os import topics
    from jaeger_agent import ChatReply
    from modules import jaeger_agent as mind

    tab, app, bus, qt_app = _voice_tab(monkeypatch)
    turns: list = []
    bus.subscribe(mind.CHAT_SAY, turns.append)
    try:
        bus.publish(ChatReply(text="I am Mochi.", session=tab.session))
        deadline = time.time() + 2.0
        while not app.supervisor.session.last_reply_text and time.time() < deadline:
            tab._drain(); qt_app.processEvents()

        # Both engine-side defences were handed what they needed.
        assert app.supervisor.session.last_reply_text == "I am Mochi.", \
            "the self-speech filter was never told what we said"
        assert app.supervisor.session.paused is True, \
            "the ears stayed open while the character was talking"

        bus.publish(topics.SpeakerState(state="playing"))
        bus.publish(topics.Transcript(text="I am Mochi.", is_final=True))
        deadline = time.time() + 1.0
        while time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        assert turns == [], f"the character answered itself: {turns}"
        assert "ignored while speaking" in tab.log.toPlainText()
    finally:
        tab.close(); bus.close()


def test_the_ears_reopen_once_the_reply_has_finished(monkeypatch):
    """Deaf forever is the other way to fail. The speaker going idle
    starts a short tail — the VAD's own hangover can still be holding
    our tail — and then real speech gets through again."""
    from jaeger_os import topics
    from jaeger_agent import ChatReply
    from modules import jaeger_agent as mind

    tab, app, bus, qt_app = _voice_tab(monkeypatch)
    turns: list = []
    bus.subscribe(mind.CHAT_SAY, turns.append)
    try:
        bus.publish(ChatReply(text="hello", session=tab.session))
        bus.publish(topics.SpeakerState(state="playing"))
        deadline = time.time() + 2.0
        while not app.supervisor.session.paused and time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        assert app.supervisor.session.paused is True

        # Wait out the real tail. Poking `_deaf_until` from here races
        # the bus thread, which sets it when it processes this message —
        # and losing that race is how the test lied about the code.
        bus.publish(topics.SpeakerState(state="idle"))
        deadline = time.time() + 5.0
        while app.supervisor.session.paused and time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        assert app.supervisor.session.paused is False, "the ears never reopened"
        # And a conversation does not need "hey mochi" in front of every
        # sentence — reopening the ears opens the follow-up window too.
        assert app.supervisor.session.followups == 1

        bus.publish(topics.Transcript(text="what time is it", is_final=True))
        deadline = time.time() + 2.0
        while not turns and time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        assert [m.text for m in turns] == ["what time is it"]
    finally:
        tab.close(); bus.close()


def test_each_pipeline_configures_the_engine_that_implements_it():
    """A mode is settings, not a second implementation — and the two
    settings that stop the loop must actually be in there. Both were
    available and neither was on, which is why it looped."""
    from core import voice_modes

    assert set(voice_modes.names()) == {"assistant", "chat"}

    config: dict = {}
    voice_modes.apply(config, "assistant")
    stt = config["stt"]
    assert stt["require_wake_word"] is True
    assert stt["self_speech_filter"] is True
    assert any("mochi" in phrase for phrase in stt["wake_phrases"])
    assert stt["followup_window_s"] == 10.0        # voice_assistant.py
    assert voice_modes.setting(config, "pause_mic_while_speaking") is True
    assert config["voice"]["mode"] == "assistant"

    voice_modes.apply(config, "chat")
    stt = config["stt"]
    assert stt["require_wake_word"] is False       # every phrase is a turn
    assert stt["barge_in"] is True                 # talk over the reply
    assert config["audio_io"]["aec"] is True       # ...which needs this
    # Switching back must not leave the previous mode's wake phrases
    # behind — a stale list is a wake word nobody thinks is enabled.
    voice_modes.apply(config, "assistant")
    assert config["stt"]["barge_in"] is False


def test_full_duplex_says_so_when_it_cannot_cancel_the_echo():
    """`chat` keeps a live mic beside a playing speaker. Without an echo
    canceller it does not degrade politely, it loops — so it has to say
    so rather than look like it is working."""
    from core import voice_modes
    from core.module_support import installed

    assert voice_modes.warning("assistant") == ""
    warning = voice_modes.warning("chat")
    if installed(voice_modes.AEC_PACKAGE):
        assert warning == ""
    else:
        assert voice_modes.AEC_PACKAGE in warning


def test_mochi_boots_as_a_messaging_llm():
    """Off means not started, not muted.

    The three audio nodes are DECLARED — the switches need a handle to
    start — and disabled, so a launch that only wants to type opens no
    device and loads no model. Deleting the `enabled` keys would make
    the Chat switches lie the moment the app boots with them already on.
    """
    import tomllib

    manifest = tomllib.loads((ROOT / "jaeger.toml").read_text())
    nodes = {n["id"]: n for n in manifest["node"]}
    for node_id in ("audio_io", "tts", "stt"):
        assert nodes[node_id]["enabled"] is False, (
            f"{node_id} starts at boot — a text conversation should not "
            f"cost a model load or a recording indicator")
    assert nodes["mind"].get("enabled", True) is True, \
        "the mind is what a messaging LLM IS — it starts"


def test_the_mic_switch_starts_the_ears_and_routes_what_they_hear(monkeypatch):
    """Both halves, because either one alone is a dead switch: the mic
    box starts the driver AND the engine, and heard speech becomes the
    same turn typing produces. Partials are not turns — the streaming
    pipelines publish them mid-sentence."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus, topics
    from modules import jaeger_agent as mind

    mind.chat_only()
    from interfaces.chat import ChatTab

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    turns: list = []
    bus.subscribe(mind.CHAT_SAY, turns.append)
    app = SimpleNamespace(bus=bus, supervisor=_FakeSupervisor(),
                          config={"stt": {}, "audio_io": {"capture": False}})
    tab = ChatTab(app, (QtCore, QtGui, QtWidgets))
    try:
        assert tab._mic_on is False, "the mic is on at boot"
        tab.mic.setChecked(True)
        deadline = time.time() + 2.0
        while not tab._mic_on and time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        assert tab._mic_on is True
        # The engine consumes /sense/mic/pcm; without the driver — and
        # without the driver CAPTURING — it starts cleanly and hears
        # nothing at all.
        assert app.supervisor.running == {"audio_io", "stt"}
        assert app.config["audio_io"]["capture"] is True

        bus.publish(topics.Transcript(text="still talk", is_final=False))
        bus.publish(topics.Transcript(text="hello there", is_final=True))
        deadline = time.time() + 2.0
        while not turns and time.time() < deadline:
            qt_app.processEvents()
        assert [m.text for m in turns] == ["hello there"]

        # Unticking stops the ROUTING and leaves the ears running: power
        # and routing are different questions, and someone may be
        # watching transcripts in the Hearing tab.
        turns.clear()
        tab.mic.setChecked(False)
        deadline = time.time() + 2.0
        while tab._mic_on and time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        assert app.supervisor.running == {"audio_io", "stt"}, \
            "unticking a routing box powered a node off"
        bus.publish(topics.Transcript(text="not for the mind", is_final=True))
        deadline = time.time() + 1.0
        while time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        assert turns == [], "routing was off and the mind was asked anyway"

        # Turning them OFF is the Hearing tab's switch, and nothing else
        # wants audio, so the device goes too — "off" that leaves an
        # input stream open is not off.
        from core import audio_switch

        assert audio_switch.switch(app, ears=False) == ""
        assert app.supervisor.running == set()
    finally:
        tab.close()
        bus.close()


# ── the eyes ─────────────────────────────────────────────────────

# ── a character is one folder, two halves ────────────────────────

def test_a_character_pack_carries_both_halves():
    """Looks-and-moves and speaks are one identity, so they are one
    file. The render half is JaegerAnimation's and it ignores the rest,
    which is what lets them share a character.yaml."""
    import yaml
    from core import persona

    sheet = yaml.safe_load(
        (ROOT / "characters/mochi/character.yaml").read_text(encoding="utf-8"))
    # the render half — still valid to the engine that owns it
    assert sheet["kind"] == "clip_set"
    assert sheet["render"]["adapter"] == "video"
    # the speaking half
    assert sheet["identity"]["voice_id"]
    assert sheet["prompt"]["custom_instructions"]
    assert persona.read(ROOT / "characters/mochi")["identity"]

    # and the engine still loads it, which is the whole point of merging
    # into one file rather than inventing a second one beside it
    assert animation.load("mochi").kind == "clip_set"


def test_the_sliders_were_not_imported():
    """HEXACO/SPECIAL/Expression/Domains are weights for a net that was
    trained on them, and inert as prompt text — ~1,800 characters a turn
    buying nothing. They stay in JaegerAI where they mean something."""
    import yaml

    sheet = yaml.safe_load(
        (ROOT / "characters/mochi/character.yaml").read_text(encoding="utf-8"))
    assert "traits" not in sheet
    composed = " ".join(
        (ROOT / "core/persona.py").read_text().split())
    for slider in ("hexaco", "special", "openness", "conscientiousness"):
        assert slider not in composed.lower() or "not imported" in composed.lower()


def test_the_persona_boundary_ships_with_the_voice():
    """Measured in JaegerAI: traits in the execution context drift tool
    arguments toward 'in character' instead of literal. Mochi has no
    tools switched on today, which is exactly why the rule has to be
    there before it does."""
    from core import persona

    composed = persona.compose(persona.read(ROOT / "characters/mochi"))
    assert persona.PERSONA_BOUNDARY in composed
    assert "tool argument" in composed
    # spoken, because the replies go through a synthesiser
    assert "no emoji" in composed


def test_a_pack_with_no_persona_keeps_the_manifest_prompt(tmp_path):
    """A face with no voice is a valid character. Adding one must be
    opt-in per pack, not a thing that blanks the manifest.

    Synthetic rather than a real pack on purpose: every pack in the
    repo has a voice now, so pointing at one would make this pass for
    the wrong reason the moment that stopped being true."""
    from core import persona

    voiceless = tmp_path / "voiceless"
    voiceless.mkdir()
    (voiceless / "character.yaml").write_text(
        "schema: character/v1\ncharacter: voiceless\nname: Voiceless\n")

    config = {"mind": {"system_prompt": "from the manifest"}}
    assert persona.resolve(config, voiceless) == "from the manifest"
    assert config["mind"]["system_prompt"] == "from the manifest"

    config = {"mind": {"system_prompt": "from the manifest"}}
    resolved = persona.resolve(config, ROOT / "characters/mochi")
    assert "childlike" in resolved
    assert config["mind"]["system_prompt"] == resolved


def test_a_half_written_character_costs_nothing():
    """An empty section must not become a header with nothing under it."""
    from core import persona

    bare = persona.compose({"id": "x", "name": "Rex",
                            "identity": {"role": "a test"}}, spoken=False)
    assert bare.startswith("You are Rex, a test.")
    assert "Speech habits" not in bare
    assert persona.PERSONA_BOUNDARY in bare
    # A sheet with nothing in it contributes nothing: what is left is
    # only the app's own guards, and no invented character.
    empty = persona.compose({}, spoken=False)
    assert empty == "\n\n".join(
        (persona.PLAIN_TEXT, persona.PERSONA_BOUNDARY, persona.NO_LIMIT))
    assert "You are" not in empty


def test_the_camera_is_a_factory_not_a_slot():
    """A slot exists so an ENGINE can be swapped. Opening a webcam is
    `cv2.VideoCapture(0)` and the framework ships the node, so a slot
    here would have exactly one possible occupant. Inference is the
    thing that will deserve one, and it arrives as a separate node on
    /sense/vision/analysis without touching this one."""
    import tomllib

    manifest = tomllib.loads((ROOT / "jaeger.toml").read_text())
    vision = {n["id"]: n for n in manifest["node"]}["vision"]
    assert "slot" not in vision, "vision has one implementation, not a choice"
    assert vision["factory"].startswith("jaeger_os.nodes.vision")
    assert vision["optional"] is True   # a Mochi with no camera still runs
    assert vision["enabled"] is False, \
        "the webcam opens when asked for, not because the app launched"


def test_the_vision_factory_builds_both_generic_sources():
    """The manifest can only name a `(bus, config)` callable, and the
    node takes a constructed adapter — this is the piece that was
    missing, so a typo in `source` has to fail loudly rather than
    quietly booting the wrong camera."""
    import pytest
    from jaeger_os import InProcBus
    from jaeger_os.nodes.vision import (
        TCPCameraAdapter, USBCameraAdapter, make_vision_node)

    bus = InProcBus()
    try:
        usb = make_vision_node(bus, {"source": "usb", "device_index": 2})
        assert isinstance(usb.adapter, USBCameraAdapter)
        tcp = make_vision_node(bus, {"source": "tcp", "port": 9002})
        assert isinstance(tcp.adapter, TCPCameraAdapter)
        assert isinstance(make_vision_node(bus, {}).adapter, USBCameraAdapter)
        with pytest.raises(ValueError) as exc:
            make_vision_node(bus, {"source": "webcam"})
        assert "usb, tcp" in str(exc.value)
    finally:
        bus.close()


def test_the_vision_tab_draws_what_the_camera_publishes(monkeypatch):
    """No OpenCV here and no decoding — the tab hands encoded bytes to
    Qt. If it ever grows a decoder it has become a second engine."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus, topics
    from interfaces.vision import VisionTab

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    # A real JPEG, made by Qt rather than shipped as a fixture.
    source = QtGui.QImage(64, 48, QtGui.QImage.Format_RGB32)
    source.fill(QtGui.QColor("#4a7ab0"))
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.WriteOnly)
    source.save(buffer, "JPG")
    jpeg = bytes(buffer.data())

    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=_FakeSupervisor(),
                          config={"vision": {"device_index": 0}})
    tab = VisionTab(app, (QtCore, QtGui, QtWidgets))
    try:
        app.supervisor.running.add("vision")
        bus.publish(topics.CameraFrame(
            image_w=64, image_h=48, encoding="jpeg", frame_bytes=jpeg))
        deadline = time.time() + 2.0
        while not tab._frames and time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        tab._drain()
        assert tab._frames == 1
        assert not tab.preview.pixmap().isNull(), "the frame was not drawn"
        assert "live" in tab.status.text()

        # A raw frame has no container for Qt to read. Saying so beats a
        # black rectangle that looks like a dead camera.
        bus.publish(topics.CameraFrame(
            image_w=64, image_h=48, encoding="raw_bgr8", frame_bytes=b"\x00" * 96))
        deadline = time.time() + 2.0
        while tab._frames < 2 and time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        tab._drain()
        assert "no preview" in tab.preview.text()
    finally:
        tab.close(); bus.close()


def test_capture_writes_the_bytes_the_camera_produced(monkeypatch, tmp_path):
    """A still is what everything downstream of a camera actually takes —
    a VLM wants a path, an analysis node wants one frame. Saved as the
    sensor encoded it, not re-encoded from the preview, or what gets
    looked at is whatever fitted in a label."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus, topics
    from interfaces.vision import VisionTab

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    source = QtGui.QImage(32, 24, QtGui.QImage.Format_RGB32)
    source.fill(QtGui.QColor("#c08a3e"))
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.WriteOnly)
    source.save(buffer, "JPG")
    jpeg = bytes(buffer.data())

    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=_FakeSupervisor(), config={"vision": {}})
    tab = VisionTab(app, (QtCore, QtGui, QtWidgets))
    tab.project_root = tmp_path          # don't litter the repo
    try:
        assert tab.capture() == "", "captured a frame that never arrived"

        app.supervisor.running.add("vision")
        bus.publish(topics.CameraFrame(
            image_w=32, image_h=24, encoding="jpeg", frame_bytes=jpeg))
        deadline = time.time() + 2.0
        while not tab._frames and time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        tab._drain()                     # the paint consumes _frame…

        saved = pathlib.Path(tab.capture())   # …and Capture still works
        assert saved.is_file() and saved.suffix == ".jpg"
        assert saved.read_bytes() == jpeg, "the still was re-encoded"
    finally:
        tab.close(); bus.close()


def test_choosing_a_camera_writes_what_the_node_is_built_from():
    """`device_index` is read when the node is BUILT, so the picker has
    to write the live config slice — the copy `settings()` hands out
    would be a camera choice that never reaches a camera."""
    from types import SimpleNamespace as NS
    from core.module_support import VISION_NODE, settings

    app = NS(config={"vision": {"device_index": 0}})
    (app.config or {}).setdefault(VISION_NODE, {})["device_index"] = 1
    assert settings(app, VISION_NODE)["device_index"] == 1


def test_nothing_a_listener_cannot_hear_reaches_the_synthesiser():
    """A model writes for a reader unless told otherwise, and Kokoro
    does not silently skip what it cannot say — it stumbles. "Hello! 😊"
    came out with a noise on the end, which is the bug this fixes."""
    from jaeger_os import InProcBus, topics
    from modules.jaeger_kokoro_tts import say, speakable

    assert speakable("Hello there! I'm Mochi 😊") == "Hello there! I'm Mochi"
    assert speakable("- **one**\n- two\n\nRun `ls` for that.") \
        == "one two Run ls for that."
    assert speakable("## Title\n1. first  🎉🚀") == "Title first"
    # Punctuation is prosody — stripping it makes one long word.
    assert speakable("Wait... really? Yes, 3.5 seconds!") \
        == "Wait... really? Yes, 3.5 seconds!"
    # An answer that was ONLY an emoji has nothing to say.
    assert speakable("👍") == ""

    # And it is cleaned at the choke point, not at each caller.
    bus = InProcBus()
    said: list = []
    bus.subscribe(topics.ACT_SPEECH_SAY, said.append)
    try:
        say(bus, "Sure! 🎉 Here you go.")
        deadline = time.time() + 2.0
        while not said and time.time() < deadline:
            time.sleep(0.01)
        assert [m.text for m in said] == ["Sure! Here you go."]
    finally:
        bus.close()


def test_the_model_is_told_not_to_write_for_a_reader():
    """Stripping emoji is a repair; asking for plain text means the
    repair has nothing to do. It applies whether or not a voice is
    running, because the transcript is plain text too.

    It is NOT in the manifest any more. Every word of a character
    belongs in that character's folder, so the manifest's prompt is the
    floor — empty, meaning the model behind the character arrives
    unfiltered.
    """
    import tomllib
    from core import persona

    for spoken in (True, False):
        composed = persona.compose({"name": "X"}, spoken=spoken).lower()
        assert "emoji" in composed and "markdown" in composed

    house = tomllib.loads((ROOT / "jaeger.toml").read_text())["config"][
        "mind"]["system_prompt"]
    assert house == "", "the manifest must not carry a character"


def test_a_persona_never_narrows_what_the_model_will_do():
    """The rule, in the prompt and in the shape of it.

    "Answer in one or two short sentences" was read as a capability, and
    `tell me a story` came back as `I cannot tell a story`. Brevity is
    now a pacing note that only exists while something is SPEAKING, and
    the last thing every prompt says is that character is never a limit.
    """
    from core import persona

    sheet = persona.read(ROOT / "characters/Orbs")
    typing = persona.compose(sheet, spoken=False)
    speaking = persona.compose(sheet, spoken=True)

    # Typed replies carry no brevity instruction at all.
    assert persona.SPOKEN_STYLE not in typing
    assert persona.SPOKEN_STYLE in speaking
    for text in (typing, speaking):
        # Last word, so it is the instruction weighed hardest.
        assert text.rstrip().endswith(persona.NO_LIMIT)
        assert "never decides what you are willing to do" in text
    # Even when brief, it says why — pacing, not permission.
    assert "not permission" in persona.SPOKEN_STYLE

    # And the pack itself must not read as a boundary.
    assert "not a limit on what you do" in sheet["prompt"][
        "custom_instructions"]


def test_the_ears_and_the_voice_switch_independently():
    """The whole point of the split: run the STT to watch transcripts
    with no voice, or the TTS to try a Kokoro voice with no microphone
    in the room. Neither needs the mind, and the shared driver has to
    follow whatever is left."""
    from core import audio_switch

    app = SimpleNamespace(supervisor=_FakeSupervisor(),
                          config={"stt": {}, "tts": {}, "audio_io": {}})

    assert audio_switch.switch(app, voice=True) == ""
    assert app.supervisor.running == {"audio_io", "tts"}
    assert audio_switch.state(app) == (False, True)
    # A voice with no ears must not open an input stream.
    assert app.config["audio_io"]["capture"] is False

    # Adding the ears reshapes the driver rather than fighting over it.
    assert audio_switch.switch(app, ears=True) == ""
    assert app.supervisor.running == {"audio_io", "stt", "tts"}
    assert app.config["audio_io"]["capture"] is True

    # `None` means "leave that one alone" — dropping the voice must not
    # take the ears with it, nor close a microphone still in use.
    assert audio_switch.switch(app, voice=False) == ""
    assert audio_switch.state(app) == (True, False)
    assert app.config["audio_io"]["capture"] is True
    assert "audio_io" in app.supervisor.running

    assert audio_switch.switch(app, ears=False) == ""
    assert app.supervisor.running == set(), "the device outlived both engines"


def test_speakers_alone_never_open_the_microphone(monkeypatch):
    """The two switches exist to be independent. A driver that captures
    because a REPLY needs playing is a recording indicator nobody asked
    for, and the surest way to make "mic off" untrue."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus
    from modules import jaeger_agent as mind

    mind.chat_only()
    from interfaces.chat import ChatTab

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=_FakeSupervisor(),
                          config={"tts": {}, "audio_io": {"capture": False}})
    tab = ChatTab(app, (QtCore, QtGui, QtWidgets))
    try:
        tab.speak.setChecked(True)
        deadline = time.time() + 2.0
        while not tab._speak_replies and time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        assert app.supervisor.running == {"audio_io", "tts"}
        assert app.config["audio_io"]["capture"] is False, \
            "turning the speakers on opened the microphone"
    finally:
        tab.close()
        bus.close()


def test_the_pipelines_offered_are_the_ones_the_module_has():
    """The Hearing tab lists the STT module's own registry rather than a
    copy, and swapping writes the key the node is REBUILT from — the
    mode is read once, at construction, so nothing else would take."""
    from modules import jaeger_whisper_stt as stt

    names = [name for name, _ in stt.modes()]
    if names:      # the module is optional; with it absent the tab greys out
        from jaeger_whisper_stt.engine.registry import METHODS
        assert names == list(METHODS)
        assert all(desc for _, desc in stt.modes()), \
            "a mode with no description is a picker entry nobody can choose"

    app = SimpleNamespace(config={"stt": {"stt_mode": "two_pass"}})
    assert stt.mode(app) == "two_pass"
    assert stt.set_mode(app, "local_agreement") == ""   # ears off: config only
    assert app.config["stt"]["stt_mode"] == "local_agreement"
    assert stt.mode(app) == "local_agreement"


def test_the_voice_rides_the_request_instead_of_a_restart():
    """Kokoro has one synthesis path and many voices, so choosing one
    must not reload 82M parameters. Both tabs read the same config key,
    which is why the Voice tab's picker changes what Chat says too."""
    from jaeger_os import InProcBus, topics
    from modules import jaeger_kokoro_tts as tts

    bus = InProcBus()
    said: list = []
    bus.subscribe(topics.ACT_SPEECH_SAY, said.append)
    app = SimpleNamespace(config={"tts": {}})
    try:
        assert tts.voice(app) == ""            # empty = the module's default
        tts.set_voice(app, "bm_george")
        tts.say(bus, "hello", voice=tts.voice(app))
        deadline = time.time() + 2.0
        while not said and time.time() < deadline:
            time.sleep(0.01)
        assert [(m.text, m.voice) for m in said] == [("hello", "bm_george")]
    finally:
        bus.close()


def test_a_reply_that_never_speaks_says_so(monkeypatch):
    """Kokoro can synthesise fine while nothing plays — no audio_io
    driver means /act/speaker/pcm is published to an empty room. That
    used to be pure silence, which reads as a broken checkbox."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus, topics
    from modules import jaeger_agent as mind
    from modules import jaeger_kokoro_tts as tts

    mind.chat_only()
    from jaeger_agent import ChatReply
    from interfaces.chat import ChatTab

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    asked: list = []
    bus.subscribe(topics.ACT_SPEECH_SAY, asked.append)
    app = SimpleNamespace(bus=bus, supervisor=_FakeSupervisor(), config={"tts": {}})
    tab = ChatTab(app, (QtCore, QtGui, QtWidgets))
    try:
        # The Speakers box is a real switch: it starts the tts node and
        # only then mirrors, so the bool follows the SUPERVISOR rather
        # than the click. Starting happens off the GUI thread.
        tab.speak.setChecked(True)
        deadline = time.time() + 2.0
        while not tab._speak_replies and time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        assert tab._speak_replies is True
        assert "tts" in app.supervisor.running

        bus.publish(ChatReply(text="hello", session=tab.session))
        deadline = time.time() + 2.0
        while not asked and time.time() < deadline:
            qt_app.processEvents()
        assert [m.text for m in asked] == ["hello"], "the reply was not spoken"

        # What the dead speaker path actually publishes.
        bus.publish(topics.SpokenAck(ok=False, duration_s=11.7,
                                     reason="drain timeout"))
        deadline = time.time() + 2.0
        while "not spoken" not in tab.log.toPlainText() and time.time() < deadline:
            tab._drain(); qt_app.processEvents()
        assert "not spoken — drain timeout" in tab.log.toPlainText()
        assert "audio_io" in tab.log.toPlainText()
    finally:
        tab.close()
        bus.close()


# ── the roster, as cards ─────────────────────────────────────────

def tmp_pack(*, clip: str) -> pathlib.Path:
    """A throwaway pack whose only art is something Qt cannot decode."""
    import tempfile
    root = pathlib.Path(tempfile.mkdtemp(prefix="pack-"))
    (root / clip).write_bytes(b"not really a video")
    (root / "character.yaml").write_text(
        f"name: unreadable\nrender:\n  asset: {clip}\n", encoding="utf-8")
    return root


def test_every_pack_gets_a_tile():
    """A roster where half the entries are blank rectangles is worse
    than no roster, and most packs will never have a card drawn for
    them — so the fallback reuses the art they already ship."""
    from interfaces.character_cards import card_for

    authored = card_for(ROOT / "characters/mochi")
    assert authored is not None and authored.name == "card.png"

    # Every installed pack resolves to real art now — packs whose faces
    # are engine-only data get a rendered card.png from make_cards.py.
    from interfaces.player import _roster
    for identifier, _label, root in _roster():
        if "/" in identifier:   # an avatar pack's look: its art is whatever the pack ships, and avatars/ is never written to
            continue
        found = card_for(root)
        assert found is not None and found.is_file(), f"{identifier} has no tile"

    # The last rung still has to hold: a pack whose art Qt cannot decode
    # is selectable by name rather than crashing or drawing nothing.
    unreadable = tmp_pack(clip="face.mp4")
    assert card_for(unreadable) is None
    assert card_for(ROOT / "characters/does-not-exist") is None


def test_the_cards_key_on_the_id_the_rest_of_the_app_uses():
    """The folder is a display convention — "Cyber Cat" is the pack
    `cat`. Keying cards on the folder name is exactly why the strip and
    the dropdown could not select each other's choices."""
    from interfaces.player import _roster

    ids = [identifier for identifier, _label, _folder in _roster()]
    assert ids == animation.available()
    assert "cat" in ids and "Cyber Cat" not in ids
    for identifier, label, folder in _roster():
        # A look of an avatar pack ("orbs/mochi") is described by the pack's avatar.yaml, not a character.yaml.
        assert "/" in identifier or (folder / "character.yaml").is_file(), identifier
        assert label, identifier


def test_a_card_and_the_dropdown_cannot_disagree(monkeypatch):
    """Two ways to choose a character, one truth. Whichever moves, the
    other follows — the same rule the audio switches follow."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MOCHI_NO_CYCLE", "1")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus
    from interfaces.player import FaceTab

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = SimpleNamespace(bus=InProcBus(), root=ROOT, config={})
    tab = FaceTab(app, (QtCore, QtGui, QtWidgets),
                  {"character": "mochi", "scale": 1})
    selected = lambda: [n for n, b in tab.cards._buttons.items() if b.isChecked()]
    try:
        assert selected() == ["mochi"]

        tab.cards._buttons["patric"].click()
        qt_app.processEvents()
        assert tab.pack_box.currentText() == "patric"
        assert tab.character.name == "patric"

        tab.pack_box.setCurrentText("cat")
        qt_app.processEvents()
        assert selected() == ["cat"]
    finally:
        tab.close()


def test_switching_character_re_voices_the_running_mind(monkeypatch):
    """A character is a face AND a voice. Switching one must switch
    both, and must not cost a model reload — the agent reads its system
    prompt per turn, so both halves are assignments.

    This also pins `self.app` on the Face tab: Qt swallows exceptions
    raised inside a slot, so a missing attribute here fails silently and
    the character changes its face while keeping the old voice.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MOCHI_NO_CYCLE", "1")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus
    from interfaces.player import FaceTab

    class _Agent:
        def __init__(self) -> None:
            self.system_prompt = "the old voice"

    class _RuntimeConfig:
        system_prompt = "the old voice"

    class _Runtime:
        def __init__(self) -> None:
            self.config = _RuntimeConfig()
            self._sessions = {"mochi-1": _Agent()}

    class _MindSupervisor(_FakeSupervisor):
        def __init__(self) -> None:
            super().__init__()
            self.runtime = _Runtime()

        def node(self, node_id: str):
            return self if node_id == "mind" else super().node(node_id)

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    supervisor = _MindSupervisor()
    app = SimpleNamespace(bus=InProcBus(), root=ROOT, config={},
                          supervisor=supervisor)
    tab = FaceTab(app, (QtCore, QtGui, QtWidgets),
                  {"character": "mochi", "scale": 1})
    try:
        tab.pack_box.setCurrentText("bitmap_man")
        qt_app.processEvents()
        runtime = supervisor.runtime
        # the conversation already open
        live = runtime._sessions["mochi-1"].system_prompt
        assert "Bitmap Man" in live or "monochrome" in live, live
        # and the seed for sessions built later — "New conversation"
        assert runtime.config.system_prompt == live
        # written back to config too, so a node rebuilt later agrees
        assert app.config["mind"]["system_prompt"] == live
    finally:
        tab.close()


# ── performances are mscripts, saved with the character ──────────

def test_a_performance_is_a_saved_mscript_not_code():
    """Scenes are DATA in the character's own mscripts/, so the MScript
    Editor opens them and the node graph draws them. A performance that
    only exists as Python is one an author cannot write."""
    from core import scenes

    character = animation.load("bitmap_man")
    found = {s.name: s for s in scenes.available(character)}
    assert {"idle", "knock knock", "looking around"} <= set(found)
    for scene in found.values():
        assert scene.path.suffix == ".mscript"
        assert scene.path.parent.name == "mscripts"
        assert scene.path.parent.parent == pathlib.Path(character.root)

    # and the SAME parser the editor uses reads them
    from interfaces.mscript_editor import parse_mscript, parse_steps

    text = found["knock knock"].path.read_text(encoding="utf-8")
    commands = [s.command for s in parse_steps(parse_mscript(text)["main"])
                if s.command]
    assert commands.count("SAY") == 3
    assert commands.count("LISTEN") == 2


def test_the_three_scenes_are_progressively_harder():
    """Each demo proves one more thing than the last."""
    from core import scenes

    by_name = {s.name: s for s in scenes.available(animation.load("bitmap_man"))}
    # a loop, expressed the way the engine expresses one
    assert by_name["idle"].loop and not by_name["idle"].interactive
    # face and voice on one clock, ending on its own
    assert not by_name["looking around"].loop
    assert any(s.kind == "say" for s in by_name["looking around"].steps)
    # and the one that stops for a person
    assert by_name["knock knock"].interactive


def test_an_animation_only_script_is_playable_now():
    """It used to be excluded — the conductor skipped asset commands, so
    offering blink.mscript was a button that did nothing visible.

    The conductor reads them now, in the format's OWN vocabulary: a face
    is a bitmap or a sprite or a procedural scene, so the command that
    plays one says which. That makes an animation-only script a
    perfectly good performance, and what disqualifies a file is having
    no steps at all.
    """
    from core import scenes

    character = animation.load("bitmap_man")
    blink = pathlib.Path(character.root) / "mscripts/blink.mscript"
    assert blink.is_file()
    scene = scenes.load(blink)
    assert scenes.performable(scene)
    assert "blink" in {s.name for s in scenes.available(character)}
    # Every clip resolved its K[n] to a real file on disk.
    clips = [step for step in scene.steps if step.kind == "clip"]
    assert clips, "blink.mscript is all asset commands"
    for step in clips:
        assert step.command, "the asset command was lost"
        assert pathlib.Path(step.value).name.endswith((".json", ".png", ".py",
                                                       ".webp", ".gif", ".mp4"))


def test_a_toolless_model_can_still_drive_the_face():
    """The whole no-tools claim: an LLM that can only return TEXT still
    performs, because a leading marker is applied by the app and
    stripped before synthesis. Only the character's OWN vocabulary is
    accepted — a model will invent faces a pack does not have."""
    from core import expressive

    faces = list(animation.load("bitmap_man").expressions)
    assert expressive.split("[happy] Ooh, hi!", faces) == ("happy", "Ooh, hi!")
    assert expressive.split("  [LOOK_UP] Up there!", faces) == (
        "look_up", "Up there!")
    # invented face: dropped, and never read aloud either
    assert expressive.split("[excited] hello", faces) == ("", "hello")
    assert expressive.split("no marker", faces) == ("", "no marker")

    # the entire cost of performing without tools
    block = expressive.perform_block(faces)
    assert all(face in block for face in faces)
    assert len(block) < 400, "this has to stay obviously cheaper than a schema"


def test_a_scene_can_do_two_things_at_once():
    """The reason a timeline exists beside a performance script: a
    program counter says one thing at a time, so "look around WHILE you
    talk" cannot be written in one. Here the eyes move during a line."""
    from core import staging

    timeline = staging.load(ROOT / "characters/bitmap man/scenes/secret.json")
    speech = next(t for t in timeline.tracks if t.kind == "speech")
    faces = next(t for t in timeline.tracks if t.kind == "animation")

    line = speech.clips[0].t_offset_ms
    next_line = speech.clips[1].t_offset_ms
    during = [c for c in faces.clips if line < c.t_offset_ms < next_line]
    assert len(during) >= 2, "no face change happens while a line is spoken"


def test_expressions_resolve_against_the_character_at_load():
    """An author writes `expression: look_up`, not a path three
    directories down. Resolving needs the pack, so Mochi does it and the
    scheduler still receives plain asset paths — and a typo fails when
    you OPEN the scene, not three seconds into a performance."""
    import pytest
    from core import staging
    from jaeger_os.timeline import Timeline, TimelineClip, TimelineTrack

    timeline = staging.load(ROOT / "characters/bitmap man/scenes/secret.json")
    glance = next(c for c in timeline.tracks[0].clips if c.label == "glance up")
    assert glance.payload["asset"].endswith("look_up.json")
    assert pathlib.Path(glance.payload["asset"]).is_file()

    broken = Timeline(name="x", tracks=[TimelineTrack(
        kind="animation", target="bitmap_man",
        clips=[TimelineClip(t_offset_ms=0, payload={"expression": "smoulder"})])])
    with pytest.raises(staging.StagingError) as exc:
        staging.resolve(broken, ROOT)
    assert "smoulder" in str(exc.value)


def test_a_track_says_who_as_well_as_what():
    """`kind` is what a clip means, `target` is who does it. One
    character never needs it; two do, and so does a body with three
    servos."""
    from core import staging

    timeline = staging.load(ROOT / "characters/bitmap man/scenes/secret.json")
    targets = {t.kind: t.target for t in timeline.tracks}
    assert targets["animation"] == "bitmap_man"
    assert targets["light"] == "desk"      # not the character — the room


def test_a_timeline_runs_mscripts_concurrently():
    """The join: a track is the channel, a cue is that channel's
    program, and concurrency comes from having several tracks — not from
    making one sequencer multi-threaded.

    Two script tracks and a speech track share one t=0. The eyes cue
    loops the whole time the voice track is firing, which is the thing a
    single program counter cannot express.
    """
    from jaeger_os.timeline import TRACK_SCRIPT
    from core import staging

    timeline = staging.load(ROOT / "characters/bitmap man/scenes/two_cues.json")
    cues = [t for t in timeline.tracks if t.kind == TRACK_SCRIPT]
    assert len(cues) == 2, "the point is more than one cue at once"
    for track in cues:
        for clip in track.clips:
            script = ROOT / clip.payload["script"]
            assert script.is_file(), script
            # a cue is an mscript — the same files the editor opens
            assert script.suffix == ".mscript"

    # and the cue that runs alongside the voice is a LOOP, so it keeps
    # going for as long as the track needs it to
    from core import scenes

    wander = scenes.load(ROOT / "characters/bitmap man/mscripts/glance_about.mscript")
    assert wander.loop and not wander.interactive


# ── where the logic lives ────────────────────────────────────────

def test_the_rules_of_a_game_are_code():
    """Measured, not assumed: gemma-4-E4B plays 24/24 LEGAL moves and
    1/24 optimal, misses 3 of 5 forced blocks, and only ever chooses
    squares 1, 2 or 4. It is not reading the position — it has a
    positional prior. So rules and move choice are code, and the model
    does the talking, which is the part it is actually good at."""
    from nodes.tictactoe import game as ttt

    board = ttt.new_board()
    assert len(ttt.legal(board)) == 9

    # perfect play blocks a forced loss every time — this is the exact
    # case the model missed three times in five
    assert ttt.best_move("XX O     ", "O") == 2
    assert ttt.best_move("X   X    ", "O") == 8

    # and takes a win when it has one
    assert ttt.winner(ttt.place("XX       ", 2, "X")) == "X"
    assert ttt.over("XXXOO    ")
    assert ttt.threat("XX       ", "X") == "about to win"
    assert ttt.threat("OO       ", "X") == "about to lose"


def test_a_position_is_described_in_words_not_ascii_art():
    """A model reads tokens, not pictures. A pipes-and-dashes grid is
    a picture; naming the squares is what it can actually use — and the
    numbering is stated so a reply parses back."""
    from nodes.tictactoe import game as ttt

    described = ttt.describe(ttt.place(ttt.new_board(), 4, "X"))
    assert "centre (4) is X" in described
    assert "Free squares:" in described
    assert "|" not in described          # that is render(), for humans
    assert "|" in ttt.render(ttt.new_board())


def test_perfect_play_never_loses():
    """The property that makes it a worthy opponent, checked by playing
    it against every legal reply rather than trusting the algorithm."""
    from nodes.tictactoe import game as ttt

    def explore(board: str, turn: str) -> None:
        if ttt.over(board):
            assert ttt.winner(board) != "O", f"minimax lost: {board!r}"
            return
        if turn == "X":
            explore(ttt.place(board, ttt.best_move(board, "X"), "X"), "O")
            return
        for square in ttt.legal(board):
            explore(ttt.place(board, square, "O"), "X")

    explore(ttt.new_board(), "X")


def test_rules_over_a_policy_remove_losses_the_policy_makes():
    """The hybrid thesis, checked: a learned preference under hard
    constraints. The policy alone loses games; the same weights under
    two rules do not."""
    from nodes.tictactoe import (HybridPlayer, HeuristicPlayer, MinimaxPlayer,
                                 NeuralPlayer, RandomPlayer, duel)

    net = NeuralPlayer(hidden=32).train(positions=30_000)
    rivals = (RandomPlayer(seed=1), HeuristicPlayer(), MinimaxPlayer())
    lost = lambda p: sum(duel(p, r, games=30, seed=4)[r.name] for r in rivals)
    assert lost(HybridPlayer(policy=net, intent="win")) == 0


def test_known_rules_make_evolution_far_cheaper():
    """Measured: bare evolution reaches ~23% agreement and loses half
    its games; the SAME budget spent evolving inside the rules reaches
    ~52% and loses none. Encoding what is already known shrinks the
    space the search has to cover — you do not pay to rediscover the
    rules."""
    from nodes.tictactoe import HybridPlayer, RandomPlayer, duel, evolve

    bred = evolve(population=16, generations=25, games=8, seed=2,
                  with_rules=True)
    guarded = HybridPlayer(policy=bred, intent="win")
    assert duel(guarded, RandomPlayer(seed=1), games=30, seed=4)["random"] == 0


def test_a_character_chooses_how_hard_to_play():
    """Absolute knowledge of the rules, personality about how to use it.
    A softened move is CHOSEN by value, not randomised — a random bad
    move reads as a bug, the second-best reads as going easy on you."""
    from nodes.tictactoe import (HybridPlayer, NeuralPlayer, RandomPlayer,
                                 duel, game)

    net = NeuralPlayer(hidden=32).train(positions=30_000)
    kid = RandomPlayer(seed=3)
    hard = duel(HybridPlayer(policy=net, intent="win"), kid, games=40, seed=4)
    easy = duel(HybridPlayer(policy=net, intent="let"), kid, games=40, seed=4)
    assert hard["random"] == 0, "playing to win should not lose to random"
    assert easy["random"] > hard["random"], "conceding should let them win"

    # every move is still legal and understood — softening is not flailing
    board = game.new_board()
    player = HybridPlayer(policy=net, intent="let")
    assert player.move(board, "X") in game.legal(board)
    assert dict(game.rank(board, "X"))[player.move(board, "X")] is not None


def test_any_agent_can_play_a_game():
    """A Session is the surface a character plays through: it knows
    turns and outcomes and nothing about faces, buses or models. Give it
    a strategy and the turn-taking is identical whichever one it is."""
    from nodes.tictactoe import STRATEGIES, Session

    for name in ("random", "heuristic", "minimax", "hybrid"):
        session = Session(strategy=name, trained=2_000)
        while not session.over:
            assert session.agent_turn() is not None or session.over
            if session.over:
                break
            session.human_turn(session.legal()[0])
        assert session.result in ("agent", "human", "draw")
        assert session.situation() in ("you won", "you lost", "it is a draw")

    # an illegal move is refused, not silently corrected
    session = Session(strategy="minimax")
    session.agent_turn()
    taken = [i for i in range(9) if session.board[i] != " "][0]
    assert session.human_turn(taken) is None
    assert session.human_turn(99) is None


def test_a_move_carries_what_a_character_needs_to_react():
    """The state comes back as a WORD, not a score — a model asked to be
    dramatic about "-7" writes nonsense. And the face is derivable
    immediately, because a reaction that waits for inference is not a
    reaction."""
    from nodes.tictactoe import FACE_FOR, Session

    session = Session(strategy="minimax")
    move = session.agent_turn()
    assert move.state in FACE_FOR
    assert move.face == FACE_FOR[move.state]
    assert move.by == "minimax"
    assert move.board.count("X") == 1

    # the state is always from the AGENT's point of view, so a character
    # says the right thing about its opponent's move too
    session = Session(strategy="minimax")
    session.board = "OO       "
    assert session.human_turn(2) is not None
    assert session.situation() == "you lost"


def test_either_seat_takes_a_strategy_or_a_person():
    """The same object covers a character playing you and two
    strategies playing each other — so 'any agent can partake' means
    either side, not just one."""
    from nodes.tictactoe import Session

    versus = Session(strategy="minimax", opponent="heuristic", trained=2_000)
    assert versus.autonomous
    moves = versus.play_out()
    assert versus.over and versus.result in ("agent", "human", "draw")
    assert {m.by for m in moves} == {"minimax", "heuristic"}

    # a human seat refuses to be played out — silently skipping someone's
    # turn is a game they never got to play
    import pytest

    solo = Session(strategy="minimax")
    assert not solo.autonomous
    with pytest.raises(ValueError):
        solo.play_out()

    # step() is the one call both shapes use
    assert solo.step() is not None          # the agent moves
    assert solo.step() is None              # then it is your turn
    assert solo.human_turn(solo.legal()[0]) is not None

    # and a strategy's seat cannot be played by hand
    taken = Session(strategy="minimax", opponent="random", trained=2_000)
    taken.step()
    assert taken.human_turn(taken.legal()[0]) is None


def test_a_speech_track_gets_the_characters_own_voice():
    """A track's `target` is a CHARACTER id; a synthesiser wants a VOICE
    id, and only the pack knows which. Filling the voice with the target
    was a bug — it sent "jaeger" to a synthesiser expecting "bm_george"."""
    from core import staging

    timeline = staging.load(
        ROOT / "characters/Jaeger/scenes/hello_fellow_humans.json")
    speech = next(t for t in timeline.tracks if t.kind == "speech")
    assert speech.target == "jaeger"
    voices = {c.payload["voice"] for c in speech.clips}
    # the pack's own voice, plus the one the scene deliberately overrides
    assert "bm_george" in voices and "gm_fritz" in voices
    assert "jaeger" not in voices

    # a clip that names its own voice keeps it — that is a performance
    # decision, not a lookup
    slip = next(c for c in speech.clips if c.label == "the mask slips")
    assert slip.payload["voice"] == "gm_fritz"


def test_the_introduction_opens_on_the_line():
    """The scene is the demo; the line is the point of it."""
    from core import staging

    timeline = staging.load(
        ROOT / "characters/Jaeger/scenes/hello_fellow_humans.json")
    speech = next(t for t in timeline.tracks if t.kind == "speech")
    first = min(speech.clips, key=lambda c: c.t_offset_ms)
    assert first.payload["text"] == "Hello, fellow humans."
    # and the mood track flips cold exactly when the mask slips
    lights = next(t for t in timeline.tracks if t.kind == "light")
    slip = next(c for c in speech.clips if c.label == "the mask slips")
    assert any(c.t_offset_ms == slip.t_offset_ms for c in lights.clips)


def test_a_scene_lives_with_the_character_it_needs():
    """A timeline is not an asset — it references assets the way a score
    references instruments. And it names one character's expressions, so
    it will not play without that pack: it belongs in the pack, beside
    the mscripts it performs."""
    from core import staging

    for name, expected in (("bitmap_man", {"secret", "two cues"}),
                           ("jaeger", {"hello fellow humans"}),
                           ("mochi", {"greeting"})):
        character = animation.load(name)
        found = {label for label, _path in staging.available(character)}
        assert expected <= found, name
        for label, path in staging.available(character):
            assert path.parent.name == "scenes"
            if "(shared)" in label:
                # a two-hander belongs to neither character and lives at
                # the project root — offered to both, owned by neither
                assert path.parent.parent == ROOT
            else:
                assert path.parent.parent == pathlib.Path(character.root)

    # a pack with no scenes of its own still sees the shared ones
    solo = [label for label, _p in staging.available(animation.load("cat"))]
    assert all("(shared)" in label for label in solo)
    # and nothing is left in assets/
    assert not (ROOT / "assets/timelines").exists()


def test_every_scene_resolves_against_its_own_pack():
    """The test that catches a scene filed under the wrong character:
    every expression it names has to exist in the pack it sits in."""
    from core import staging

    for character_dir in sorted((ROOT / "characters").iterdir()):
        for scene in sorted((character_dir / "scenes").glob("*.json")):
            timeline = staging.load(scene)      # raises StagingError if not
            for track in timeline.tracks:
                for clip in track.clips:
                    asset = (clip.payload or {}).get("asset")
                    if asset:
                        assert pathlib.Path(asset).is_file(), (scene, asset)


def test_one_mscript_can_hold_both_shapes():
    """FANUC's split: the listing is the source, the compiled form is
    what runs. `[Main]` is the sequential program; `[Track_*]` sections
    are channels on a clock. They were never rigidly different — the
    section mechanism has accepted arbitrary names since Mochi 3.0 and
    was simply unused."""
    from core import scenes
    from interfaces.mscript_editor import parse_mscript

    path = ROOT / "characters/bitmap man/mscripts/secret.mscript"
    assert scenes.has_tracks(path)

    timeline = scenes.compile_timeline(path, target="bitmap_man")
    assert {t.kind for t in timeline.tracks} == {"animation", "speech", "light"}
    assert {t.name for t in timeline.tracks} == {"eyes", "voice", "light"}
    assert timeline.computed_duration_ms() == 8200

    # T[seconds] is absolute — a track says WHEN, not what-comes-next
    voice = next(t for t in timeline.tracks if t.kind == "speech")
    assert [c.t_offset_ms for c in voice.clips] == [600, 3000, 5400]

    # and the eyes move DURING a line, which is the whole point
    eyes = next(t for t in timeline.tracks if t.kind == "animation")
    during = [c for c in eyes.clips if 600 < c.t_offset_ms < 3000]
    assert len(during) >= 2

    # a plain performance has no tracks and belongs to the runner
    plain = ROOT / "characters/bitmap man/mscripts/knock_knock.mscript"
    assert not scenes.has_tracks(plain)
    assert scenes.compile_timeline(plain) is None

    # the section mechanism itself needed no change
    sections = parse_mscript(path.read_text(encoding="utf-8"))
    assert {"track_eyes", "track_voice", "track_light"} <= set(sections)


def test_a_compiled_scene_resolves_like_an_authored_one():
    """Whichever form it was written in, the pack fills in the same
    things — expressions become assets, the character's voice fills in."""
    from core import scenes, staging

    timeline = scenes.compile_timeline(
        ROOT / "characters/bitmap man/mscripts/secret.mscript",
        target="bitmap_man")
    staging.resolve(timeline, ROOT)
    eyes = next(t for t in timeline.tracks if t.kind == "animation")
    assert eyes.clips[1].payload["asset"].endswith("look_up.json")
    voice = next(t for t in timeline.tracks if t.kind == "speech")
    assert voice.clips[0].payload["voice"] == "gm_fritz"   # bitmap man's own


def test_a_show_file_runs_channels_and_a_program_at_once():
    """The animatronic shape. A figure moves, speaks and reacts on the
    same beat, so a show file is not a sequence OR a timeline — it is
    both, from one file, starting at the same t=0.

    A clock cannot wait for a person; a program counter cannot overlap.
    Neither alone is a show."""
    from core import scenes

    path = ROOT / "characters/bitmap man/mscripts/show.mscript"

    channels = scenes.compile_timeline(path, target="bitmap_man")
    assert {t.kind for t in channels.tracks} == {
        "animation", "speech", "light", "motion"}

    # motion has no node yet and still keeps time — authoring ahead of
    # the hardware is the normal case for an animatronic
    motion = next(t for t in channels.tracks if t.kind == "motion")
    assert [c.payload["joint"] for c in motion.clips][:2] == [
        "neck_pan", "neck_pan"]
    assert motion.clips[0].t_offset_ms == 1200

    # and the same file carries the part a clock cannot express
    program = scenes.load(path)
    assert program.interactive
    assert [s.kind for s in program.steps] == [
        "wait", "say", "listen", "face", "ask", "face"]


def test_an_unknown_channel_still_keeps_time():
    """A track kind with no consumer is scheduled and not dispatched, so
    a scene authored for hardware nobody has yet plays correctly on the
    channels that do exist."""
    from core import scenes

    timeline = scenes.compile_timeline(
        ROOT / "characters/bitmap man/mscripts/show.mscript",
        target="bitmap_man")
    assert timeline.computed_duration_ms() >= 6600


def test_the_section_vocabulary_is_declared_not_open():
    """MochiScript has had a fixed set of sections since v2.0 and that
    rigidity is deliberate. A permissive parser is not a feature: it
    diverged from the engine, so a file could look fine in the editor
    and lose whole blocks when played."""
    from interfaces.mscript_editor import (KNOWN_SECTIONS, parse_mscript,
                                           unknown_sections)
    import pytest

    assert KNOWN_SECTIONS == ("Header", "Resources", "Main", "Keyframes")

    valid = ("[Main start]\nWAIT D[1]\n[Main end]\n"
             "[Track_eyes start]\nFACE EXPR[a] T[0]\n[Track_eyes end]\n")
    assert {"main", "track_eyes"} <= set(parse_mscript(valid, strict=True))
    assert unknown_sections(valid) == []

    typo = "[Maim start]\nWAIT D[1]\n[Maim end]\n"
    with pytest.raises(ValueError):
        parse_mscript(typo, strict=True)
    # but the editor can still OPEN it, because refusing to display a
    # typo is how a typo becomes unrecoverable
    assert parse_mscript(typo) is not None
    assert unknown_sections(typo) == ["[Maim start]", "[Maim end]"]


def test_both_readers_agree_on_the_vocabulary():
    """The bug this closes: Mochi's editor accepted any section name
    while the engine accepted three, so a show file was valid here and
    lost every track there."""
    from jaeger_animation.procedural.mscript_engine import KNOWN_SECTIONS as ENGINE
    from interfaces.mscript_editor import KNOWN_SECTIONS as EDITOR

    assert set(EDITOR) == set(ENGINE)


def test_the_engine_accepts_a_show_file_without_losing_it(tmp_path):
    """A file with tracks has to be VALID to the engine even though the
    engine does not schedule them — otherwise the same document means
    two different things depending on who opened it."""
    from jaeger_animation.procedural.mscript_engine import MscriptScript

    show = tmp_path / "show.mscript"
    show.write_text(
        "[Main start]\nWAIT D[1.0]\n[Main end]\n"
        "[Track_voice start]\nSAY TXT['hi'] T[0.4]\n[Track_voice end]\n")
    script = MscriptScript(str(show))          # must not raise
    assert script._instructions                # [Main] survived

    broken = tmp_path / "broken.mscript"
    broken.write_text("[Mian start]\nWAIT D[1]\n[Mian end]\n")
    import pytest
    with pytest.raises(ValueError):
        MscriptScript(str(broken))


# ── two characters, one scene ────────────────────────────────────

def test_the_twins_are_a_matched_pair():
    """Eric and Deborahbot share a vocabulary so a two-hander can
    address either with the same commands, and differ in the only
    things a scene should have to care about: voice and manner."""
    import yaml

    eric, deb = animation.load("eric"), animation.load("deborahbot")
    assert list(eric.expressions) == list(deb.expressions)
    assert eric.kind == deb.kind == "clip_set"

    sheets = {name: yaml.safe_load(
        (pathlib.Path(animation.load(name).root) / "character.yaml")
        .read_text(encoding="utf-8"))
        for name in ("eric", "deborahbot")}
    voices = {s["identity"]["voice_id"] for s in sheets.values()}
    assert len(voices) == 2, "twins that sound the same are one character"
    for sheet in sheets.values():
        assert sheet["prompt"]["custom_instructions"]


def test_the_twins_have_blank_lamp_screens_and_fixed_drawn_faces():
    """The movie design is two modes, not a pair of animated eye icons:
    an almost-empty screen with a small RGB status lamp, and one static
    red doodle for each twin when they put on a face."""
    import numpy as np
    import yaml
    from PIL import Image

    drawings = {}
    for folder in ("Eric", "Deborahbot 5000"):
        root = ROOT / "characters" / folder
        sheet = yaml.safe_load(
            (root / "character.yaml").read_text(encoding="utf-8"))
        assert sheet["render"]["adapter"] == "image"
        assert sheet["default_expression"] == "neutral"
        assert sheet["expressions"]["happy"]["clips"] == \
            sheet["expressions"]["drawn"]["clips"]

        neutral = np.asarray(Image.open(
            root / sheet["expressions"]["neutral"]["clips"]).convert("RGB"))
        bright = neutral.max(axis=2) > 40
        ys, xs = np.where(bright)
        assert bright.mean() < 0.01, "the resting display should be mostly blank"
        assert xs.mean() < neutral.shape[1] * 0.25
        assert ys.mean() < neutral.shape[0] * 0.25

        for state, channel in (("red", 0), ("green", 1), ("blue", 2)):
            pixels = np.asarray(Image.open(
                root / sheet["expressions"][state]["clips"]
            ).convert("RGB"))
            lamp = pixels[40:115, 60:135]
            totals = lamp.reshape(-1, 3).sum(axis=0)
            assert int(totals.argmax()) == channel

        drawn = np.asarray(Image.open(
            root / sheet["expressions"]["drawn"]["clips"]).convert("RGB"))
        red_ink = (drawn[:, :, 0] > 90) & \
                  (drawn[:, :, 0] > drawn[:, :, 1] * 2)
        assert red_ink.mean() > 0.01
        drawings[folder] = red_ink

    assert not np.array_equal(drawings["Eric"], drawings["Deborahbot 5000"])


def test_a_track_name_carries_who_as_well_as_what():
    """`Track_<target>_<channel>`. Matching the whole suffix was the bug:
    `Track_eric_voice` fell through to animation, so a two-hander's
    dialogue was silently scheduled on the wrong channel."""
    from core import scenes

    assert scenes.track_parts("track_eric_voice") == ("eric", "speech", "eric_voice")
    assert scenes.track_parts("track_deborahbot_face") == (
        "deborahbot", "animation", "deborahbot_face")
    # a solo names no target — the app supplies one
    assert scenes.track_parts("track_voice") == ("", "speech", "voice")
    assert scenes.track_parts("track_light") == ("", "light", "light")


def test_a_two_hander_lives_at_the_project_root():
    """It belongs to NEITHER character, which is the whole reason a
    track carries a target."""
    from core import scenes, staging

    path = ROOT / "scenes/hello_fellow_humans.mscript"
    assert path.is_file()

    timeline = scenes.compile_timeline(path)
    staging.resolve(timeline, ROOT)
    by_target = {}
    for track in timeline.tracks:
        by_target.setdefault(track.target, set()).add(track.kind)
    assert by_target["eric"] == {"animation", "speech"}
    assert by_target["deborahbot"] == {"animation", "speech"}

    # each speaks in its OWN voice, resolved from its own pack
    voices = {t.target: t.clips[0].payload["voice"]
              for t in timeline.tracks if t.kind == "speech"}
    assert voices["eric"] != voices["deborahbot"]

    # and each shows its OWN faces
    faces = {t.target: t.clips[1].payload["asset"]
             for t in timeline.tracks if t.kind == "animation"}
    assert "Eric/" in faces["eric"]
    assert "Deborahbot 5000/" in faces["deborahbot"]
    for asset in faces.values():
        assert pathlib.Path(asset).is_file()

    # the shared directory is discoverable from any character
    labels = {name for name, _p in staging.available(animation.load("eric"))}
    assert any("shared" in label for label in labels)


def test_a_scene_loads_whichever_form_it_was_written_in():
    """`.mscript` is the authoring form and compiles; `.json` is the
    compiled form and loads. A caller picking from a list should not
    have to know which — handing an mscript to the JSON decoder is what
    produced `Expected 'object', got 'array'` the moment shared scenes
    started being offered."""
    from core import staging

    listing = staging.load(ROOT / "scenes/hello_fellow_humans.mscript")
    assert len(listing.tracks) == 5
    compiled = staging.load(ROOT / "characters/bitmap man/scenes/secret.json")
    assert compiled.tracks

    # every scene the Stage offers must actually open
    for name in ("bitmap_man", "jaeger", "mochi", "eric"):
        for label, path in staging.available(animation.load(name)):
            staging.load(path)          # raises if it cannot


def test_only_the_visible_tab_drives_the_display(monkeypatch):
    """The Face tab walks its character's expressions on a timer; the
    Stage drives a performance. Both publish to /act/display/play, so
    with both live the screen alternates between two characters'
    artwork. A background tab has no business driving the display."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from jaeger_os import InProcBus
    from interfaces.window import MochiWindow

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = SimpleNamespace(
        bus=InProcBus(), config={"player": {"character": "emotes", "scale": 1}},
        spec=SimpleNamespace(nodes=[]), supervisor=None, root=ROOT)
    window = MochiWindow(app)
    try:
        tabs = [window.widget.tabText(i) for i in range(window.widget.count())]
        window.widget.setCurrentIndex(0)
        window.face.cycle_btn.setChecked(True)
        assert window.face.cycle_btn.isChecked()

        window.widget.setCurrentIndex(tabs.index("Stage"))
        assert not window.face.cycle_btn.isChecked(), \
            "the Face tab kept driving the display from the background"

        window.widget.setCurrentIndex(0)
        assert window.face.cycle_btn.isChecked(), "cycling was not restored"
    finally:
        window.close()


def test_the_jaeger_ai_avatar_surfaces_are_offered_for_review():
    """Under review, not integrated. JaegerAI is a sibling product, not
    a Mochi module — the launcher puts its source on the path rather
    than installing it, so looking at a design costs nothing and commits
    to nothing."""
    from interfaces.legacy_windows import legacy_window_specs

    specs = {s.id: s for s in legacy_window_specs(ROOT)
             if s.generation == "JaegerAI"}
    assert {"jai-orb", "jai-player", "jai-avatar", "jai-chat"} <= set(specs)
    for spec in specs.values():
        assert spec.source.is_file()
        assert spec.source.name == "jaeger_ai_windows.py"
        assert "review" in spec.note

    # the launcher knows the same set, so a row cannot point at nothing
    from dev.tools.jaeger_ai_windows import WINDOWS

    assert {s.command[-1] for s in specs.values()} == set(WINDOWS)


def test_the_manual_node_strip_switches_a_node_and_reads_it_back(monkeypatch):
    """Mochi 3.0's panel had Turn On / Turn Off per node and v5 lost it.

    The point of the rebuild is that the button does not remember its own
    click: it starts a node through the supervisor and then reports what
    the supervisor says, so a node that fails to start reads "stopped".
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus
    from interfaces.runtime import RuntimeTab

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    supervisor = _FakeSupervisor(declared=("audio_io", "vision", "mind"))
    app = SimpleNamespace(bus=bus, supervisor=supervisor, config={})
    tab = RuntimeTab(app, (QtCore, QtGui, QtWidgets))
    try:
        # Every declared node gets a row, including ones no tab owns.
        assert set(tab._rows) == {"audio_io", "vision", "mind"}
        tab._refresh_nodes()
        assert tab._rows["mind"]["toggle"].text() == "Turn on"

        tab._toggle("mind")
        deadline = time.time() + 2.0
        while not tab._switches and time.time() < deadline:
            time.sleep(0.01)
        tab._refresh_nodes()
        assert "mind" in supervisor.running, "the button did not start the node"
        assert tab._rows["mind"]["state"].text() == "running"
        assert tab._rows["mind"]["toggle"].text() == "Turn off"

        # And back off, with the label following the supervisor again.
        tab._toggle("mind")
        deadline = time.time() + 2.0
        while not tab._switches and time.time() < deadline:
            time.sleep(0.01)
        tab._refresh_nodes()
        assert "mind" not in supervisor.running
        assert tab._rows["mind"]["toggle"].text() == "Turn on"
    finally:
        tab.close(); bus.close()


def test_the_avatar_window_is_a_character_with_a_panel_that_pulls_out(monkeypatch):
    """The agent's primary window: the character alone until you ask for
    more, then a panel of ways to interact with it.

    Panes are lazy on purpose — a chat nobody opened must not be
    subscribed to anything — so this checks the window starts with none
    built, and that both the chat and the game are real objects on the
    same bus once selected.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus, topics
    from interfaces.avatar_window import AvatarWindow
    from interfaces.character_view import CharacterView
    from interfaces.chat import ChatTab

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=_FakeSupervisor(), config={})
    view = CharacterView(app)
    window = AvatarWindow(app)
    try:
        view.show(); window.show()

        # Closed, and nothing built. The character is the whole window.
        assert not window.panel.isVisible()
        assert window._built == {}
        assert window.handle.text() == "\u203a"

        # One publish, two independent subscribers, no forwarding.
        bus.publish(topics.DisplayFrame(
            width=8, height=8, data=bytes([90, 160, 220, 255] * 64)))
        deadline = time.time() + 2.0
        while view._frame is None and time.time() < deadline:
            qt_app.processEvents(); time.sleep(0.01)
        view._repaint(); window.view._repaint()
        assert not view.screen.pixmap().isNull()
        assert not window.view.screen.pixmap().isNull()

        # Pulling the panel out builds the first pane and widens the
        # window rather than squeezing the character.
        narrow = window.width()
        window.toggle_panel()
        qt_app.processEvents()
        assert window.panel.isVisible()
        assert window.width() > narrow
        assert window.handle.text() == "\u2039"

        # The chat pane is the REAL tab, with the switches that move
        # nodes — not a re-drawn one that can only write settings.
        chat = window._built["chat"]
        assert isinstance(chat, ChatTab)
        assert chat.bus is bus
        assert hasattr(chat, "mic") and hasattr(chat, "speak")

        # A second pane, which is what makes the panel a panel. It is
        # built only when picked, and it plays a real game.
        assert "game" not in window._built
        game = window.show_pane("game")
        assert window.stack.currentWidget() is game.widget
        game.start()
        assert game.game is not None
        assert sum(c != " " for c in game.game.board) == 1, "it did not open"

        # And it folds back to just the character.
        window.toggle_panel()
        assert not window.panel.isVisible()
        assert window.width() == narrow
    finally:
        window.shutdown(); view.shutdown(); bus.close()


def test_picking_a_cast_card_switches_the_character_everywhere(monkeypatch):
    """The Cast tab is a VIEW of who the agent is, not a second owner.

    A card click routes through the Face tab's pack box — the one code
    path that loads a character — so the display, the persona and the
    voice move together, and the avatar window follows without the Cast
    tab knowing that window exists. That last part is the requirement,
    and it is what this checks.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from jaeger_os import JaegerApp
    from interfaces.window import MochiWindow

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = JaegerApp(ROOT / "sim.toml")
    app.boot()
    window = MochiWindow(app)
    try:
        window.start()
        manager = window.window_manager
        manager.show_avatar()

        def settle(seconds: float = 1.2) -> None:
            deadline = time.time() + seconds
            while time.time() < deadline:
                qt_app.processEvents(); time.sleep(0.02)

        settle()
        assert window.cast.cards, "no cards were built"
        # Exactly one card is marked, and it is the live character.
        marked = [n for n, c in window.cast.cards.items() if c._active]
        assert marked == [window.face.character.name]

        # Every card offers EDIT, and none of them do anything yet —
        # a button that lies is worse than one that says it is not ready.
        assert all(not c.edit.isEnabled() for c in window.cast.cards.values())

        other = next(n for n in window.cast.cards if n != marked[0])
        before = manager.avatar.view._frame
        before = before.copy() if before is not None else None

        window.cast.cards[other].select.click()
        settle(2.0)

        assert window.face.character.name == other, "the pack did not switch"
        assert [n for n, c in window.cast.cards.items() if c._active] == [other]
        # The avatar window is watching the same display topic, so it
        # moved too — and its scaling now asks the NEW pack.
        assert manager.avatar.view.character_of().name == other
        assert manager.avatar.view._frame is not None
        assert before is None or manager.avatar.view._frame != before
    finally:
        window.close(); app.shutdown()


def test_launching_mochi_opens_the_avatar_window_and_nothing_else(monkeypatch):
    """The avatar window is the app. The tabbed window is a tool it can
    open — reached from File, not the thing that greets you.

    Booting used to show the operator window and leave the agent's
    window buried behind a button on a tab full of archive launchers,
    which is how it came to be missing.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("MOCHI_OPERATOR", raising=False)
    from PySide6 import QtWidgets
    from jaeger_os import JaegerApp
    from interfaces.window import MochiWindow

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = JaegerApp(ROOT / "sim.toml")
    app.boot()
    window = MochiWindow(app)
    try:
        window.start()
        for _ in range(30):
            qt_app.processEvents(); time.sleep(0.01)

        avatar = window.window_manager.avatar
        assert avatar is not None and avatar.isVisible()
        assert avatar.parent() is None, "the front door must be its own window"
        assert not window.widget.isVisible(), "the operator window greeted us"

        # Every other window is reachable from File, including the one
        # that was hidden behind a tab.
        labels = [a.text() for a in avatar.file_menu.actions() if a.text()]
        assert "Operator window" in labels
        assert "Quit Mochi" in labels

        next(a for a in avatar.file_menu.actions()
             if a.text() == "Operator window").trigger()
        for _ in range(20):
            qt_app.processEvents(); time.sleep(0.01)
        assert window.widget.isVisible(), "File did not open the operator window"
    finally:
        window.close(); app.shutdown()


def test_the_stage_mic_and_speaker_are_a_remote_for_the_chat_switches(monkeypatch):
    """The reference design puts ears and voice under the character, and
    it is right — they are things the CHARACTER does, and they have to
    work with the panel shut.

    What they must NOT be is a second implementation. The chat tab knows
    that ticking Listen starts the ears if they are off, and that a
    reply spoken aloud has to deafen the mic so the character does not
    answer itself. These buttons drive that and then follow it.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from jaeger_os import InProcBus
    from interfaces.avatar_window import AvatarWindow

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=_FakeSupervisor(), config={})
    window = AvatarWindow(app)
    try:
        window.show()
        qt_app.processEvents()
        assert window.mic_btn.isEnabled() and window.speaker_btn.isEnabled()
        assert not window.speaker_btn.isChecked()

        # Pressing one builds the pane that OWNS it, then ticks its box.
        assert "chat" not in window._built
        window.speaker_btn.click()
        for _ in range(20):
            qt_app.processEvents(); time.sleep(0.01)
        chat = window._built["chat"]
        assert chat.speak.isChecked(), "the button did not reach the real switch"
        assert window.speaker_btn.isChecked()
        assert "on" in window.speaker_btn.toolTip()

        # And it FOLLOWS: the checkbox is the fact, the button is a view.
        chat.speak.setChecked(False)
        qt_app.processEvents()
        assert not window.speaker_btn.isChecked()
        assert "off" in window.speaker_btn.toolTip()
    finally:
        window.shutdown(); bus.close()


def test_audio_switches_grey_out_when_the_manifest_has_no_audio(monkeypatch):
    """sim.toml declares no audio node. A switch that cannot move should
    say so by being grey, not by being pressed and doing nothing."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from jaeger_os import JaegerApp
    from interfaces.avatar_window import AvatarWindow

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = JaegerApp(ROOT / "sim.toml")
    app.boot()
    window = AvatarWindow(app)
    try:
        assert not window.mic_btn.isEnabled()
        assert not window.speaker_btn.isEnabled()
        assert "not available" in window.mic_btn.toolTip()
    finally:
        window.shutdown(); app.shutdown()


def test_the_chat_transcript_colours_who_is_speaking(monkeypatch):
    """The TUI design's point is a transcript you can skim rather than
    read. That only works if the speaker is a colour, not a prefix — so
    this checks the runs really carry different foregrounds, which a
    plain-text assertion cannot see."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus
    from interfaces.chat import ACCENT, ChatTab, VOICE

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=_FakeSupervisor(), config={})
    tab = ChatTab(app, (QtCore, QtGui, QtWidgets))
    try:
        tab._append("you", "hello")
        tab._append(tab._speaker(), "hi")
        tab._append("!", "something broke")

        colours = set()
        cursor = QtGui.QTextCursor(tab.log.document())
        while not cursor.atEnd():
            cursor.movePosition(QtGui.QTextCursor.NextCharacter,
                                QtGui.QTextCursor.KeepAnchor)
            colours.add(cursor.charFormat().foreground().color().name())
            cursor.clearSelection()
        for expected in (VOICE["you"], VOICE["!"], ACCENT):
            assert expected.lower() in colours, f"{expected} never drawn"

        # A new conversation redraws the banner rather than leaving an
        # empty box that looks like a broken pane.
        tab.new_conversation()
        assert "MOCHI" not in tab.log.toPlainText()      # it is block art
        assert tab.session in tab.log.toPlainText()
        assert "hello" not in tab.log.toPlainText()
    finally:
        tab.close(); bus.close()


def test_one_reply_is_spoken_once_and_the_face_marker_never_is(monkeypatch):
    """Two views of one conversation must not both act on it.

    The operator window's Chat tab and the avatar window's chat pane are
    the same session, and both used to publish a SpeechCommand for every
    reply — two playbacks a few milliseconds apart, which is a comb
    filter, not a stutter. It sounded like the character was in a
    stairwell.

    The other half: a reply may OPEN WITH AN EXPRESSION, `[neutral] Test
    complete.`, because a tool-less model acts by naming a face. That
    marker is an instruction and was being read out loud.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus, topics
    from jaeger_agent import ChatReply
    from interfaces.chat import ChatTab

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=_FakeSupervisor(), config={})
    faces = SimpleNamespace(expressions=("neutral", "happy"), name="x")
    first = ChatTab(app, (QtCore, QtGui, QtWidgets), lambda: faces)
    second = ChatTab(app, (QtCore, QtGui, QtWidgets), lambda: faces)
    said: list[str] = []
    bus.subscribe(topics.ACT_SPEECH_SAY, lambda m: said.append(m.text))
    try:
        assert first._performs and not second._performs

        # Both want to speak; only one may.
        first._speak_replies = second._speak_replies = True
        bus.publish(ChatReply(text="[neutral] Test complete.",
                              session=first.session))
        deadline = time.time() + 2.0
        while not said and time.time() < deadline:
            qt_app.processEvents(); time.sleep(0.01)
        for _ in range(20):
            qt_app.processEvents(); time.sleep(0.01)

        assert len(said) == 1, f"spoken {len(said)} times, not once"
        assert said[0] == "Test complete.", "the face marker was read out"

        # And it is out of the transcript too, in BOTH views.
        first._drain(); second._drain()
        for tab in (first, second):
            assert "Test complete." in tab.log.toPlainText()
            assert "[neutral]" not in tab.log.toPlainText()

        # The display tab's switch still works — it sets the performer's,
        # so ticking the box on the pane that only DISPLAYS replies is
        # not a switch that quietly does nothing.
        first._speak_replies = second._speak_replies = False
        second.speak.setChecked(True)
        qt_app.processEvents()
        assert first._speak_replies, "the switch did not reach the performer"
        assert first.speak.isChecked(), "the performer's own box did not follow"
    finally:
        second.close(); first.close(); bus.close()


def test_the_orbs_pack_renders_all_nine_states_procedurally():
    """The first pack with no artwork in it at all — every dot is
    computed from the clock, so the check is that each named state
    actually draws something and that they are DIFFERENT.

    Nine expressions off one file is the whole point of `kind:
    procedural`: the state rides in `params`, not in a clip.
    """
    import importlib.util
    import numpy as np
    from modules import jaeger_animation as animation

    character = animation.load("orbs")
    assert character.kind == "procedural"
    assert character.adapter == "math"
    assert len(character.expressions) == 9

    spec = importlib.util.spec_from_file_location(
        "_orbs_under_test", ROOT / "characters/Orbs/orbs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert set(module.STATES) == set(character.expressions)

    seen = {}
    for state in module.STATES:
        orb = module.Orb(96, 96)
        orb.on_enter(state=state)
        frame = np.zeros((96, 96, 3), dtype=np.uint8)
        orb.render_into(2.4, frame)
        lit = int((frame.sum(axis=2) > 60).sum())
        assert lit > 40, f"{state} drew almost nothing ({lit} px)"
        seen[state] = frame.copy()

    # Nine states that render the same picture would be one state with
    # nine names.
    for state, frame in seen.items():
        others = [s for s in seen if s != state]
        assert any(not np.array_equal(frame, seen[o]) for o in others), state

    # An unknown state falls back rather than raising: a scene naming a
    # verb this pack does not have should not stop the display.
    orb = module.Orb(96, 96)
    orb.on_enter(state="brooding")
    assert orb.state == "working"

    # And it moves. A still orb is a broken orb.
    a = np.zeros((96, 96, 3), dtype=np.uint8)
    b = np.zeros((96, 96, 3), dtype=np.uint8)
    orb.render_into(0.5, a)
    orb.render_into(3.7, b)
    assert not np.array_equal(a, b), "the animation is frozen"


def test_the_face_follows_what_the_agent_is_doing(monkeypatch):
    """Shape is the verb, colour is the mood, and they move separately.

    A pack opts in by HAVING the words — nothing is imposed on a pack
    whose vocabulary is faces, which is every other pack in the tree.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from jaeger_os import InProcBus, topics
    from jaeger_agent import AgentState, ChatReply
    from core.agent_face import AgentFace, speaks_function
    from modules import jaeger_animation as animation

    orbs = animation.load("orbs")
    assert speaks_function(orbs), "orbs should follow function"
    assert not speaks_function(animation.load("bitmap_man")), \
        "a pack of faces must be left alone"

    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=_FakeSupervisor(), config={})
    played: list = []
    bus.subscribe(topics.ACT_DISPLAY_PLAY,
                  lambda m: played.append((m.params.get("state"),
                                           m.params.get("color"))))
    face = AgentFace(app, lambda: orbs)
    try:
        # Nothing happening is the pack's OWN idle, not an invented one.
        assert face.look(orbs)[0] == orbs.default_expression == "breathing"

        bus.publish(AgentState(state="thinking", session="s"))
        deadline = time.time() + 2.0
        while not played and time.time() < deadline:
            time.sleep(0.01)
        assert played[-1] == ("working", "#6C5CE7"), played

        # A mood marker recolours WITHOUT changing the shape — the whole
        # reason the two are separate.
        bus.publish(ChatReply(text="[trouble] I could not reach it.",
                              session="s"))
        deadline = time.time() + 2.0
        while played[-1][1] == "#6C5CE7" and time.time() < deadline:
            time.sleep(0.01)
        assert played[-1] == ("working", "#E06C75"), played
        before = len(played)

        # The same look twice must not replay: that restarts the clip's
        # clock and reads as a stutter.
        face.refresh()
        assert len(played) == before

        # Going idle keeps the mood the model named, and returns to rest.
        bus.publish(AgentState(state="idle", session="s"))
        deadline = time.time() + 2.0
        while len(played) == before and time.time() < deadline:
            time.sleep(0.01)
        assert played[-1] == ("breathing", "#E06C75"), played
    finally:
        face.close(); bus.close()


def test_a_verb_pack_does_not_get_its_expressions_walked(monkeypatch):
    """The Face tab cycles a pack's vocabulary to show it off. For verbs
    that is a lie — it says the agent is working when it is not — and it
    fought agent_face for the display."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("MOCHI_NO_CYCLE", raising=False)
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus
    from interfaces.player import FaceTab

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=_FakeSupervisor(), config={},
                          root=ROOT)
    tab = FaceTab(app, (QtCore, QtGui, QtWidgets), {"character": "orbs"})
    try:
        assert not tab.cycle_btn.isChecked(), "orbs should hold still"
        assert not tab._cycle.isActive()
        # A pack of faces still gets its demo.
        tab.pack_box.setCurrentText("emotes")
        assert tab._may_cycle()
    finally:
        tab.close(); bus.close()


def test_the_mscript_doc_matches_the_vocabulary_that_runs():
    """A spec that drifts from the reader is worse than no spec.

    Every command the conductor dispatches has to appear in the doc, and
    every command the doc claims has to be one the conductor knows.
    """
    from core import scenes

    doc = (ROOT / "docs/learn/mscripts.md").read_text(encoding="utf-8")
    for command in sorted(scenes.CLIP_COMMANDS):
        assert f"`{command} K[n]`" in doc, f"{command} is undocumented"
    for command in ("FACE", "SAY", "LISTEN", "ASK", "JMP"):
        assert command in doc, f"{command} is undocumented"
    # The three modules a script can drive, named as such.
    for module in ("TTS", "STT", "LLM"):
        assert f"**{module}**" in doc, f"{module} is not named in the doc"
    # And the sections both readers accept, which are closed.
    from interfaces.mscript_editor import KNOWN_SECTIONS

    for section in KNOWN_SECTIONS:
        assert f"`{section}`" in doc, f"section {section} is undocumented"


def test_the_tour_demonstrates_every_orb_state_and_every_knob():
    """The walkthrough is the format's own documentation — if a
    parameter is not in it, nobody finds out it exists."""
    import importlib.util
    from core import scenes

    spec = importlib.util.spec_from_file_location(
        "_orbs_tour", ROOT / "characters/Orbs/orbs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    scene = scenes.load(ROOT / "characters/Orbs/mscripts/tour.mscript")
    clips = [step for step in scene.steps if step.kind == "clip"]
    assert clips and all(step.command == "MATH" for step in clips)

    # Every state it can be in gets shown and talked about.
    shown = {str(step.params.get("STATE", "")) for step in clips}
    assert set(module.STATES) <= shown, set(module.STATES) - shown
    assert len([s for s in scene.steps if s.kind == "say"]) >= len(module.STATES)

    # And the three knobs, each with more than one value so the
    # difference is actually visible.
    for token in ("COLOR", "SIZE", "SPD"):
        values = {step.params.get(token) for step in clips
                  if step.params.get(token)}
        assert len(values) > 1, f"{token} is never varied in the tour"

    # A clip line must never be partial: each opens a fresh clip, so a
    # line without STATE silently loses the shape.
    for step in clips:
        assert step.params.get("STATE"), (
            f"{step.params} has no STATE — it would reset the shape")


def _eyes_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_crazy_eyes", ROOT / "characters/crazy eyes/eyes.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _render(module, frame=(240, 160), t=1.3, **tokens):
    """`frame`, not `size` — SIZE is one of the rig's own tokens and a
    helper that shadows it cannot test it."""
    import numpy as np

    scene = module.Eyes(frame[0], frame[1])
    scene.on_enter(**tokens)
    buffer = np.zeros((frame[1], frame[0], 3), dtype=np.uint8)
    scene.render_into(t, buffer)
    return buffer


def test_the_eyes_rig_still_looks_like_the_artwork_it_replaced():
    """The original is authoritative: nested rings and a cross, not gears."""
    import numpy as np
    from PIL import Image

    module = _eyes_module()
    art = ROOT / "characters/crazy eyes/assets/crazy-eyes.webp"
    assert art.is_file(), "the reference must stay in the pack"
    reference = np.asarray(Image.open(art).convert("RGB")).astype(float)
    mine = _render(module, frame=(480, 268)).astype(float)
    assert np.abs(reference - mine).mean() < 2.0, (
        "the neutral face is no longer the source-faithful artwork")

    def profile(image, cx=169, cy=134):
        height, width, _ = image.shape
        out = []
        for radius in range(0, 44, 4):
            ring = [image[int(cy + radius * np.sin(a)),
                          int(cx + radius * np.cos(a))].mean()
                    for a in np.linspace(0, 6.28, 64)
                    if 0 <= int(cy + radius * np.sin(a)) < height
                    and 0 <= int(cx + radius * np.cos(a)) < width]
            out.append(np.mean(ring))
        return np.array(out)

    want, got = profile(reference), profile(mine)
    assert np.argmax(want) == np.argmax(got), (
        "the brightest ring moved — this no longer reads as the same eye")
    assert np.mean(np.abs(want - got)) < 30, "the eye drifted from the artwork"


def test_every_eye_rig_control_actually_moves_something():
    """The rig is the deliverable, so each control gets asserted on its
    OWN evidence rather than "the picture changed" — a token that only
    jiggles pixels is a token that does not work."""
    import numpy as np

    module = _eyes_module()
    idle = _render(module)

    def lit(frame):
        return int((frame.sum(axis=2) > 60).sum())

    def centre(frame):
        rows, cols = np.nonzero(frame.sum(axis=2) > 60)
        return (cols.mean(), rows.mean()) if len(cols) else (0.0, 0.0)

    base_x, base_y = centre(idle)

    # Head position moves the whole face; gaze does not.
    assert centre(_render(module, pan="0.3,0"))[0] - base_x > 20
    # Gaze aims INSIDE the socket — the lit area stays put.
    assert abs(centre(_render(module, look="left"))[0] - base_x) < 5

    # Parallax: the layers must not move together, or it is a sticker.
    follows = {name: module.LAYERS[i].get("follow", 0.0)
               for i, name in enumerate(l["name"] for l in module.LAYERS)}
    assert follows["pupil"] > follows["iris"] > follows["bezel"], follows

    # Size and layer selection change how much is drawn.
    assert lit(_render(module, size="0.6")) < lit(idle) * 0.6
    assert lit(_render(module, layers="pupil")) < lit(idle) * 0.1
    assert lit(_render(module, bloom="0.9")) > lit(idle)

    # One eye at a time — the reason an Eye is an object. Compare halves
    # because the source-faithful neutral and generated moving pose have
    # deliberately different photographic bloom.
    winked = _render(module, wink="left")
    assert lit(winked[:, :winked.shape[1] // 2]) == 0
    assert lit(winked[:, winked.shape[1] // 2:]) > 0
    assert abs(centre(winked)[0] - base_x) > 20, "both eyes shut"

    # Reaching a single ring, without a token per ring.
    tuned = module.Eyes(240, 160)
    tuned.on_enter(tune="iris.rate=0.9;track.width=0.09")
    assert tuned.left.layer({"name": "iris", "rate": 0.14})["rate"] == 0.9
    assert tuned.left.layer({"name": "track", "width": 0.04})["width"] == 0.09

    # Roll and tilt turn the cross/iris overlay.
    assert np.abs(_render(module, roll="7").astype(int)
                  - idle.astype(int)).mean() > 0.5
    assert np.abs(_render(module, tilt="25").astype(int)
                  - idle.astype(int)).mean() > 2

    # And it animates without anyone asking.
    assert not np.array_equal(_render(module, t=0.2), _render(module, t=3.9))


def test_the_eyes_pack_and_its_tour_agree_with_the_rig():
    """Same rule as the Orbs tour: a walkthrough that misses a control
    is how nobody finds out the control exists."""
    from core import scenes
    from modules import jaeger_animation as animation

    module = _eyes_module()
    character = animation.load("crazy_eyes")
    assert character.kind == "procedural" and character.adapter == "math"
    # Every named state is reachable as an expression.
    for state in module.STATES:
        assert state in character.expressions, state

    scene = scenes.load(ROOT / "characters/crazy eyes/mscripts/tour.mscript")
    clips = [step for step in scene.steps if step.kind == "clip"]
    assert clips

    # A plain clip line must be COMPLETE — each opens a new clip, so a
    # line without STATE silently loses the pose. A MOVE is the
    # exception and not a loophole: its state lives in the waypoints,
    # so every waypoint has to carry one instead.
    import json

    tokens = set()
    for step in clips:
        tokens |= set(step.params)
        if "waypoints" in step.params:
            stops = json.loads(step.params["waypoints"])
            assert stops, "a MOVE with no waypoints goes nowhere"
            for stop in stops:
                assert stop.get("STATE"), f"waypoint {stop} has no STATE"
            tokens |= {key for stop in stops for key in stop}
        else:
            assert step.params.get("STATE"), (
                f"{step.params} has no STATE — it would reset the rig")
    for control in ("LOOK", "GAZE", "TILT", "PAN", "SPACING", "SIZE",
                    "ROLL", "COLOR", "BLOOM", "LAYERS", "TUNE", "WINK",
                    "PATH"):
        assert control in tokens, f"the tour never demonstrates {control}"


def test_the_panel_can_run_scripts_beside_the_character(monkeypatch):
    """A script is something the character DOES with you, so it belongs
    in the interactive panel next to chat and the game — not only on a
    tab in the operator window, which is shut by default.

    The pane has to take the face while it performs, or the mind
    repaints over a line about what searching looks like.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from jaeger_os import JaegerApp
    from interfaces.avatar_window import AvatarWindow, NEEDS_FACE
    from interfaces.scripts import ScriptsTab
    from core.agent_face import AgentFace

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = JaegerApp(ROOT / "sim.toml")
    app.boot()
    from modules import jaeger_animation as animation
    character = animation.load("orbs")
    face = AgentFace(app, lambda: character)
    window = AvatarWindow(app, character_of=lambda: character, face=face)
    try:
        assert list(window._classes) == ["chat", "game", "scripts"]
        assert "scripts" in NEEDS_FACE

        pane = window.show_pane("scripts")
        assert isinstance(pane, ScriptsTab)
        assert pane.face is face, "the pane cannot hold a face it was not given"

        names = [pane.list.item(i).text() for i in range(pane.list.count())]
        assert "tour" in names, names

        pane.list.setCurrentRow(names.index("tour"))
        pane.run()
        assert face.held, "the script did not take the face"
        pane.stop()
        assert not face.held, "the script did not give the face back"
    finally:
        window.shutdown(); face.close(); app.shutdown()


def test_move_interpolates_between_waypoints():
    """`MOVE` is a motion statement: name the poses, and the path
    between them is filled in — which is the difference between a
    character that looks around and one that teleports its eyes."""
    import json
    from core import scenes, tween

    scene = scenes.load(ROOT / "characters/crazy eyes/mscripts/look_around.mscript")
    moves = [s for s in scene.steps if s.kind == "clip" and "waypoints" in (s.params or {})]
    assert moves, "the script has no MOVE"
    stops = json.loads(moves[0].params["waypoints"])
    assert len(stops) > 2, "a path of two is a fade, not a tour"

    path = tween.Path(stops, moves[0].params["ease"])
    seen = [path.at(i / 24)["GAZE"] for i in range(25)]
    # Consecutive samples must be CLOSE — that is the whole claim.
    def gap(a, b):
        ax, ay = (float(v) for v in a.split(","))
        bx, by = (float(v) for v in b.split(","))
        return ((ax - bx) ** 2 + (ay - by) ** 2) ** 0.5
    steps = [gap(a, b) for a, b in zip(seen, seen[1:])]
    assert max(steps) < 0.5, f"the gaze jumps: {max(steps):.2f}"
    assert len(set(seen)) > 15, "it barely moved"


def test_what_blends_and_what_snaps():
    """Half of a word is nothing. Numbers, colours and pairs are on a
    line between two values; `STATE[alert]` is not, so it changes at the
    midpoint rather than smearing."""
    from core import tween

    assert tween.blend("0", "10", 0.25) == 2.5
    assert tween.blend("#000000", "#FFFFFF", 0.5) == "#808080"
    assert tween.blend("0,0", "1,-1", 0.5) == "0.5000,-0.5000"
    assert tween.blend("idle", "alert", 0.49) == "idle"
    assert tween.blend("idle", "alert", 0.51) == "alert"

    # A token only one end mentions still survives the move.
    path = tween.Path([{"A": "0"}, {"A": "10", "B": "hello"}], "linear")
    assert path.at(0.5) == {"A": 5.0, "B": "hello"}

    # One waypoint is a constant, not a crash.
    assert tween.Path([{"A": "3"}]).at(0.9) == {"A": "3"}
    assert tween.Path([]).at(0.5) == {}

    # `fine` stops dead, `smooth` rounds — they must differ mid-segment.
    stops = [{"A": "0"}, {"A": "1"}]
    assert tween.Path(stops, "fine").at(0.25)["A"] != \
        tween.Path(stops, "smooth").at(0.25)["A"]


def test_a_math_scene_walks_its_own_path():
    """The scene tweens, not the conductor — nothing can update a
    running clip, so a conductor doing it would restart the clip on
    every frame and reset its clock."""
    import importlib.util
    import json
    import numpy as np
    from core import scenes

    module = _eyes_module()
    move = [s for s in scenes.load(
        ROOT / "characters/crazy eyes/mscripts/look_around.mscript").steps
        if s.kind == "clip"][0]

    scene = module.Eyes(200, 140)
    scene.on_enter(**{k.lower(): v for k, v in move.params.items()})
    assert scene._path is not None and len(scene._path) > 2

    aimed = []
    for i in range(9):
        buffer = np.zeros((140, 200, 3), dtype=np.uint8)
        scene.render_into(i * 9.0 / 8, buffer)
        aimed.append(scene.left.gaze)
    # It really swept: the gaze visited both sides and both ends.
    assert min(g[0] for g in aimed) < -0.4 and max(g[0] for g in aimed) > 0.4
    assert min(g[1] for g in aimed) < -0.4 and max(g[1] for g in aimed) > 0.4

    # And a clip with no path is untouched by any of this.
    plain = module.Eyes(200, 140)
    plain.on_enter(state="idle")
    assert plain._path is None


def test_the_script_list_is_this_characters_scripts():
    """Every pack was showing all seventeen engine demos, four of which
    play ANOTHER character's artwork — so Crazy Eyes offered to run
    Patric's sprite sheet. A list of things that have nothing to do with
    the character on screen is worse than a short list.

    They stay reachable behind a flag: they are the best examples of the
    asset commands that exist. They are just not this character's.
    """
    from interfaces.scripts import catalogue
    from modules import jaeger_animation as animation

    for name in ("crazy_eyes", "orbs", "bitmap_man"):
        character = animation.load(name)
        own = catalogue(character, ROOT)
        assert own, f"{name} has no scripts of its own"
        mscripts = pathlib.Path(character.root) / "mscripts"
        for scene, where in own:
            assert where == "character"
            # UNDER the tree, not directly in it — a pack with ten
            # shorts wants folders, and `shorts/` reads better than a
            # naming convention.
            assert mscripts in scene.path.parents, f"{scene.path} is not {name}'s"

        with_demos = catalogue(character, ROOT, demos=True)
        assert len(with_demos) > len(own), "the flag did nothing"
        # And the demos never displace the character's own, which stay
        # first because they are what someone came here for.
        assert [s.name for s, _ in with_demos[:len(own)]] == \
            [s.name for s, _ in own]


def test_the_shorts_are_short_and_the_bits_are_not_broken():
    """Fifteen seconds is a format constraint, not a preference: a
    short that runs 22 is a short nobody watches to the end.

    Estimated the way the conductor estimates — a SAY holds for its own
    word count — so the number here is the number the runner will use.
    """
    from core import scenes

    words_per_second, floor = 2.6, 0.8

    def seconds(scene):
        total = 0.0
        for step in scene.steps:
            if step.kind == "say":
                total += max(floor, len(step.value.split()) / words_per_second)
            else:
                total += step.seconds
        return total

    shorts = sorted((ROOT / "characters/crazy eyes/mscripts/shorts")
                    .glob("*.mscript"))
    assert len(shorts) == 10, "ten shorts"
    for path in shorts:
        scene = scenes.load(path)
        length = seconds(scene)
        assert 13 <= length <= 17, f"{path.name} runs {length:.1f}s"
        assert any(s.kind == "say" for s in scene.steps), f"{path.name} is mute"
        assert any(s.kind == "clip" for s in scene.steps), f"{path.name} is still"

    bits = sorted((ROOT / "characters/crazy eyes/mscripts/bits")
                  .glob("*.mscript"))
    assert len(bits) >= 5
    for path in bits:
        scene = scenes.load(path)
        assert scenes.performable(scene), path.name
        assert seconds(scene) > 15, f"{path.name} is a short, not a bit"

    # All of it is the character's own, and the list shows the folder.
    from interfaces.scripts import catalogue
    from modules import jaeger_animation as animation

    listed = catalogue(animation.load("crazy_eyes"), ROOT)
    names = {scene.path.parent.name for scene, _ in listed}
    assert {"shorts", "bits", "mscripts"} <= names, names


def test_a_move_can_run_under_the_speech_it_illustrates():
    """`D` is how long the MOVE takes; `HOLD` is how long the script
    waits for it. `HOLD[0.4]` starts a sixteen-second build and carries
    straight on talking over it — which is the difference between a pep
    talk and a slideshow."""
    from core import scenes

    scene = scenes.load(
        ROOT / "characters/crazy eyes/mscripts/bits/pep_talk.mscript")
    move = next(s for s in scene.steps
                if s.kind == "clip" and "waypoints" in (s.params or {}))
    assert float(move.params["duration"]) > 10, "the build is the whole bit"
    assert move.seconds < 1, "it must not block for the whole build"

    # And with no HOLD, a MOVE still waits for itself.
    plain = next(s for s in scenes.load(
        ROOT / "characters/crazy eyes/mscripts/look_around.mscript").steps
        if s.kind == "clip")
    assert plain.seconds == float(plain.params["duration"])


def _hal_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_hal_9000", ROOT / "characters/HAL 9000/hal.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_hal_is_realistic_glass_with_a_compact_hot_core():
    """The source is authoritative; rigging affects the internal red light."""
    import numpy as np

    module = _hal_module()
    scene = module.Hal(320, 420)
    scene.on_enter()
    frame = np.zeros((420, 320, 3), dtype=np.uint8)
    scene.render_into(0.0, frame)

    reference, _ = module._reference_material(320, 420)
    assert np.abs(frame.astype(int) - reference.astype(int)).mean() < 0.1

    grey = frame.mean(axis=2)
    cx = 160
    cy = (420 - 320) * 0.5 + 320 * module.REFERENCE_CENTER[1]

    def at(radius):
        ring = [grey[int(cy + radius * np.sin(a)),
                     int(cx + radius * np.cos(a))]
                for a in np.linspace(0, 6.28, 64)
                if 0 <= int(cy + radius * np.sin(a)) < 420
                and 0 <= int(cx + radius * np.cos(a)) < 320]
        return float(np.mean(ring))

    core, glass, bezel = at(4), at(70), at(125)
    assert core > 150, "the yellow-white core is not hot"
    assert glass < core / 5, "the glass is not dark — this is a red disc"
    assert bezel > glass * 2, "the blue-steel bezel never lights up"

    # The lens is large, but most of its area remains dark glass.
    assert (frame.sum(axis=2) > 150).mean() < 0.18


def test_hal_changes_intensity_not_shape():
    """His whole range is one lens at different brightness, rate and
    size — that is the character, so the test is that the states differ
    MEASURABLY while staying the same thing."""
    import numpy as np

    module = _hal_module()

    def render(amplitude=0.0, **tokens):
        scene = module.Hal(200, 200)
        scene.on_enter(**tokens)
        scene.amplitude_param = amplitude
        buffer = np.zeros((200, 200, 3), dtype=np.uint8)
        scene.render_into(1.0, buffer)
        return buffer

    lit = {name: int((render(state=name).sum(axis=2) > 90).sum())
           for name in module.STATES}
    assert lit["off"] == 0, "off must be off"
    assert lit["alarmed"] > lit["idle"] > lit["dying"] > 0, lit

    def red_pixels(frame):
        red = frame[:, :, 0].astype(int)
        other = np.maximum(frame[:, :, 1], frame[:, :, 2]).astype(int)
        return int(((red > other + 40) & (red > 50)).sum())

    # SIZE and GLOW spread only the red optics; the housing stays fixed.
    assert red_pixels(render(size="1.9")) > \
        red_pixels(render(size="0.45")) * 1.25
    assert red_pixels(render(glow="2.0")) > red_pixels(render()) * 1.15

    # LEVEL is a first-class control, and the live voice raises it too.
    assert red_pixels(render(level="1.8")) > red_pixels(render(level="0")) * 5
    assert red_pixels(render(amplitude=0.9)) > red_pixels(render()) * 1.08

    # Colour per layer: the core must be hotter than the field, or he
    # is a stop light. Sampled where each actually is.
    frame = render().astype(int)
    cy = int(200 * module.REFERENCE_CENTER[1])
    centre = frame[cy, 100]
    field = frame[cy, 120]
    assert centre[1] > field[1] + 150, (centre, field)
    assert field[0] > field[1] + 60, f"the field is not red: {field}"

    low, high = render(level="0"), render(level="1.8")
    blue_metal = (low[:, :, 2].astype(int) > low[:, :, 0].astype(int) + 10) \
        & (low.sum(axis=2) > 60)
    assert np.abs(low.astype(int) - high.astype(int))[blue_metal].mean() < 2.0

    # And the red optics breathe without being asked.
    assert not np.array_equal(_hal_at(module, 0.0), _hal_at(module, 0.5))


def _hal_at(module, t):
    import numpy as np

    scene = module.Hal(200, 200)
    scene.on_enter()
    buffer = np.zeros((200, 200, 3), dtype=np.uint8)
    scene.render_into(t, buffer)
    return buffer


def test_hal_off_is_quoted_because_yaml_reads_it_as_false():
    """`off:` unquoted is a YAML 1.1 BOOLEAN. It parsed to the key
    `False`, and the expression was unreachable by name — silently, and
    only at the point something tried to sort the keys."""
    from modules import jaeger_animation as animation

    character = animation.load("hal_9000")
    assert character.kind == "procedural" and character.adapter == "math"
    assert "off" in character.expressions
    assert False not in character.expressions
    module = _hal_module()
    for state in module.STATES:
        assert state in character.expressions, state


def test_every_theme_colour_pair_is_readable():
    """The readability bug was thirty greys picked by eye. Every pair
    is measured now, against WCAG AA — 4.5:1 for text you read, 3:1 for
    secondary and large.

    Includes text ON THE ACCENT, which is what a selected list row and
    a checked button are, and which failed at 3.3:1 before the dark
    accent took dark ink instead of white.
    """
    from interfaces.theme import PALETTES, contrast

    checks = (("ink", "canvas", 4.5), ("ink", "panel", 4.5),
              ("ink", "sunken", 4.5), ("dim", "canvas", 4.5),
              ("dim", "panel", 4.5), ("hint", "canvas", 3.0),
              ("hint", "panel", 3.0), ("accent_ink", "accent", 4.5),
              ("ok", "canvas", 3.0), ("warn", "canvas", 3.0),
              ("bad", "canvas", 3.0))
    for mode, colours in PALETTES.items():
        for ink, background, need in checks:
            ratio = contrast(colours[ink], colours[background])
            assert ratio >= need, (
                f"{mode} {ink} on {background} is {ratio:.2f}:1, needs {need}")

    # Both modes name the same roles, or a call site works in one only.
    assert set(PALETTES["dark"]) == set(PALETTES["light"])

    # The grey that started this: it was under AA on the old canvas.
    assert contrast("#777784", "#101014") < 4.5


def test_the_theme_dresses_the_application_not_one_widget(monkeypatch):
    """A dialog or a popup has no parent widget to inherit from, so a
    stylesheet on the tab widget left every other window on Qt's
    defaults — which is where dark-on-dark came from."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from jaeger_os import JaegerApp
    from interfaces import theme
    from interfaces.window import MochiWindow

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = JaegerApp(ROOT / "sim.toml")
    app.boot()
    window = MochiWindow(app)
    try:
        assert window.theme == "dark"
        assert len(qt_app.styleSheet()) > 500, "the app itself is undressed"
        assert theme.palette("dark")["canvas"] in qt_app.styleSheet()

        # Switching repaints everything, because everything inherits.
        assert window.set_theme("light") == "light"
        assert theme.palette("light")["canvas"] in qt_app.styleSheet()
        assert theme.palette("dark")["canvas"] not in qt_app.styleSheet()
        # And it is remembered.
        assert app.config["player"]["theme"] == "light"
        assert window.toggle_theme() == "dark"

        # Nonsense falls back rather than blanking the app.
        assert window.set_theme("chartreuse") == theme.DEFAULT
    finally:
        window.close(); app.shutdown()
        theme.apply(qt_app, theme.DEFAULT)


def test_secondary_text_is_a_role_not_a_hex():
    """`setStyleSheet("color:#777784")` cannot follow a theme — it is
    the same grey in light mode, where it is invisible. Secondary text
    is `setObjectName("Dim")` and styled once."""
    import re

    # The tabs that paint their own surface on purpose are exempt: the
    # avatar window, the character view, the cards and the TUI chat are
    # deliberate designs, not app chrome.
    painted = {"theme.py", "cast.py", "chat.py", "avatar_window.py",
               "character_view.py", "character_cards.py"}
    offenders = []
    for path in sorted((ROOT / "interfaces").glob("*.py")):
        if path.name in painted:
            continue
        for line, text in enumerate(path.read_text().splitlines(), 1):
            if re.search(r'setStyleSheet\(\s*"color:\s*#', text):
                offenders.append(f"{path.name}:{line}")
    assert not offenders, f"hardcoded text colours: {offenders}"


def _halo_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_halo", ROOT / "characters/Halo/halo.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_halo_is_a_core_and_a_ring_that_answers():
    """The hybrid: HAL's solid centre, Orbs' vocabulary of verbs, and a
    ring that follows a REAL voice.

    `amplitude_param` is what the animation node writes from
    /act/speech/chunk while the clip runs, so the test writes it too.
    """
    import numpy as np

    module = _halo_module()

    def run(levels, **tokens):
        scene = module.Halo(200, 200)
        scene.on_enter(**tokens)
        frame = np.zeros((200, 200, 3), dtype=np.uint8)
        seen = []
        for index, level in enumerate(levels):
            scene.amplitude_param = level
            scene.render_into(index * 0.06, frame)
            seen.append(int((frame.sum(axis=2) > 90).sum()))
        return seen

    quiet = run([0.0] * 12)
    loud = run([0.0] * 4 + [0.85] * 8)
    assert loud[-1] > quiet[-1] * 1.4, (
        f"the ring ignored the voice: {loud[-1]} vs {quiet[-1]}")

    # It DECAYS rather than snapping — speech arrives in chunks with
    # gaps, and a ring that follows them exactly stutters.
    tail = run([0.9] * 6 + [0.0] * 6)
    falling = tail[6:]
    assert falling == sorted(falling, reverse=True), falling
    assert falling[-1] > quiet[-1], "it fell straight through the floor"

    # Core and ring are separable, and only ONE of them answers: the
    # core is the part that says "on" and must not flinch at a noise,
    # or a loud room would look like a malfunction.
    core_quiet = run([0.0] * 8, layers="core")[-1]
    core_loud = run([0.0] * 4 + [0.9] * 4, layers="core")[-1]
    ring_quiet = run([0.0] * 8, layers="ring")[-1]
    ring_loud = run([0.0] * 4 + [0.9] * 4, layers="ring")[-1]
    assert core_quiet > 0 and ring_quiet > 0, "a layer drew nothing"
    assert abs(core_loud - core_quiet) <= max(2, core_quiet * 0.02), (
        f"the core reacted to the voice: {core_quiet} -> {core_loud}")
    assert ring_loud > ring_quiet * 2, (
        f"the ring did not: {ring_quiet} -> {ring_loud}")

    # LEVEL forces it, so a script can rehearse with no audio present.
    forced = run([0.0] * 10, state="speaking", level="0.9")
    assert forced[-1] > quiet[-1] * 1.4, "LEVEL did nothing"

    # Every state renders something different, and off is off.
    lit = {}
    for name in module.STATES:
        lit[name] = run([0.0] * 10, state=name)[-1]
    assert lit["off"] == 0
    assert lit["alarm"] > lit["idle"] > 0
    assert len(set(lit.values())) >= 5, lit


def test_halo_is_a_character_like_the_others():
    """New pack, same shape as every other: procedural, verbs the
    agent face can drive, moods for colour, and its own scripts."""
    from core import agent_face, scenes
    from modules import jaeger_animation as animation

    character = animation.load("halo")
    assert character.kind == "procedural" and character.adapter == "math"
    assert agent_face.speaks_function(character), "the ring should follow state"
    assert "off" in character.expressions and False not in character.expressions
    assert len(agent_face.moods(character.root)) >= 8

    module = _halo_module()
    for state in module.STATES:
        assert state in character.expressions, state

    scripts = scenes.available(character)
    assert {s.name for s in scripts} >= {"idle", "tour", "listen to me"}
    tour = next(s for s in scripts if s.name == "tour")
    tokens = set()
    for step in tour.steps:
        if step.kind == "clip":
            tokens |= set(step.params or {})
    for control in ("STATE", "LAYERS", "LEVEL", "PATH"):
        assert control in tokens, f"the tour never shows {control}"


def test_speech_amplitude_reaches_a_running_clip(monkeypatch):
    """The hook existed at one end only: every adapter has taken
    `set_runtime_param` since 0.5 and nothing ever called it, so a
    procedural face could not react to a voice.

    This is the wire, end to end — publish on the bus, and read what
    the scene was handed.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    import tempfile
    from jaeger_os import JaegerApp, topics
    from modules import jaeger_animation as animation

    folder = pathlib.Path(tempfile.mkdtemp(prefix="amp-"))
    log = folder / "seen.txt"
    log.write_text("")
    (folder / "probe.py").write_text(
        "import pathlib\n"
        "from plugin_core.mochi_animations import Animation\n"
        f"LOG = pathlib.Path({str(log)!r})\n"
        "class Probe(Animation):\n"
        "    amplitude_param = 0.0\n"
        "    def render_into(self, t, frame):\n"
        "        with LOG.open('a') as f:\n"
        "            f.write('%.2f\\n' % self.amplitude_param)\n"
        "        frame[:, :] = 20\n")

    app = JaegerApp(ROOT / "sim.toml")
    app.boot()
    try:
        animation.play_command(app.bus, adapter="math",
                               asset_path=str(folder / "probe.py"), params={})
        deadline = time.time() + 3.0
        while not log.read_text().strip() and time.time() < deadline:
            time.sleep(0.05)
        for level in (0.25, 0.9):
            app.bus.publish(topics.TtsChunk(amplitude=level, is_final=False))
            time.sleep(0.45)
        seen = {round(float(v), 2) for v in log.read_text().split()}
        assert 0.25 in seen and 0.9 in seen, seen
    finally:
        animation.stop(app.bus)
        app.shutdown()


def _eve_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "_eve_face", ROOT / "characters/eve/eve.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_eve_has_two_rigs_and_the_mouth_is_the_new_one():
    """The real CRT eyes remain the material; only speech lights the mouth."""
    import numpy as np

    module = _eve_module()
    W, H = 384, 240

    def run(levels, **tokens):
        scene = module.Eve(W, H)
        scene.on_enter(**tokens)
        buffer = np.zeros((H, W, 3), dtype=np.uint8)
        for index, level in enumerate(levels):
            scene.amplitude_param = level
            scene.render_into(index * 0.06, buffer)
        return scene, buffer

    band = int(H * module.MOUTH_Y)

    def mouth_px(buffer):
        mouth = buffer[max(0, band - 24):band + 24,
                       int(W * 0.32):int(W * 0.66)]
        return int((mouth.sum(axis=2) > 150).sum())

    # THE MOUTH READS THE VOICE, and decays instead of snapping.
    quiet = mouth_px(run([0.0] * 12)[1])
    loud = mouth_px(run([0.0] * 4 + [0.85] * 8)[1])
    assert quiet == 0, f"the resting mouth is visible: {quiet} lit pixels"
    assert loud > 20, f"the mouth ignored the voice: {quiet}->{loud}"
    scene, _ = run([0.9] * 6)
    falling = []
    frame = np.zeros((H, W, 3), dtype=np.uint8)
    for step in range(6):
        scene.amplitude_param = 0.0
        scene.render_into(1.0 + step * 0.06, frame)
        falling.append(float(scene.mouth.values.mean()))
    assert falling == sorted(falling, reverse=True), falling

    # A SHAPE describes the illuminated profile, not a resting mouth. A
    # smile that talks is still a smile, while a quiet smile remains black.
    quiet_smile, _ = run([0.0] * 10, mouth="smile", open="0.6")
    assert not quiet_smile.mouth.values.any()
    smile, _ = run([0.7] * 10, mouth="smile", open="0.6")
    profile = smile.mouth.values
    middle = len(profile) // 2
    assert profile[middle] > profile[0] * 1.5, f"smile is flat: {profile}"
    talking, _ = run([0.0] * 4 + [0.8] * 8, mouth="smile", open="0.6")
    live = talking.mouth.values
    assert live[middle] > live[0] * 1.5, "it stopped being a smile to speak"
    assert live.mean() > profile.mean(), "it did not open"
    # Every shape is distinct.
    seen = {name: tuple(round(float(v), 2) for v in
                        run([0.7] * 10, mouth=name, open="0.6")[0].mouth.values)
            for name in module.SHAPES}
    assert len(set(seen.values())) == len(module.SHAPES), seen

    # THE EYE RIG: tilt must mirror. The authentic eyes are broad enough
    # that silhouette centroids barely move, so measure the direction of
    # their phosphor lines instead: opposite cross-gradients mean opposite
    # rotations, while equal signs would be a whole-head tilt.
    def slants(tilt):
        _, buffer = run([0.0] * 4, tilt=tilt, layers="eyes,texture")
        gray = buffer.mean(axis=2).astype(float)
        found = []
        for x0, x1 in ((0, W // 2), (W // 2, W)):
            eye = gray[:, x0:x1]
            gx = (eye[:, 2:] - eye[:, :-2])[1:-1]
            gy = eye[2:, 1:-1] - eye[:-2, 1:-1]
            mask = eye[1:-1, 1:-1] > 40
            found.append(float((gx[mask] * gy[mask]).mean()))
        return found

    glare = slants("-26")
    worry = slants("16")
    level = slants("0")
    assert glare[0] < -40 < glare[1], glare
    assert worry[0] > 20 > worry[1], worry
    assert abs(level[0] - level[1]) < 5, level

    # The neutral pose is the original design, not a geometric
    # approximation. This is deliberately exact at its authored size.
    _, authored = run([0.0] * 4)
    from PIL import Image
    reference = np.asarray(Image.open(
        ROOT / "characters/eve/assets/eve.png").convert("RGB").resize((W, H)))
    assert np.abs(authored.astype(int) - reference.astype(int)).mean() < 4.0

    # Body and local bloom are separable. Texture changes the phosphor
    # material itself; it never lays global stripes across the black bridge.
    for layer in ("halo", "eyes", "mouth"):
        levels = [0.8] * 4 if layer == "mouth" else [0.0] * 4
        _, buffer = run(levels, layers=layer)
        assert buffer.sum() > 0, f"{layer} drew nothing"
    plain = run([0.0] * 4, texture="0")[1].astype(int)
    striped = run([0.0] * 4, texture="1")[1].astype(int)
    assert np.abs(plain - striped).mean() > 1.0, "the texture does nothing"
    bridge = striped[:, int(W * 0.43):int(W * 0.54)]
    assert bridge.max() < 12, "texture or bloom filled EVE's black bridge"
    lit = {name: int((run([0.0] * 8, state=name)[1].sum(axis=2) > 150).sum())
           for name in module.STATES}
    assert lit["sleeping"] < lit["idle"] / 3, lit
    assert len(set(lit.values())) >= 6, lit


def test_eve_is_a_pack_like_the_rest():
    from core import scenes
    from modules import jaeger_animation as animation

    character = animation.load("eve")
    assert character.kind == "procedural" and character.adapter == "math"
    module = _eve_module()
    for state in module.STATES:
        assert state in character.expressions, state
    # The art it was measured against stays in the pack.
    assert (pathlib.Path(character.root) / "assets/eve.png").is_file()

    names = {s.name for s in scenes.available(character)}
    assert {"idle", "tour", "say something"} <= names, names
    tour = next(s for s in scenes.available(character) if s.name == "tour")
    tokens = set()
    for step in tour.steps:
        if step.kind == "clip":
            tokens |= set(step.params or {})
    for control in ("TILT", "MOUTH", "OPEN", "LEVEL", "LAYERS", "PATH"):
        assert control in tokens, f"the tour never shows {control}"


def test_one_unreadable_pack_does_not_take_the_app_down(tmp_path):
    """Discovery scans a directory anyone can drop a folder into, and it
    runs at BOOT — so a half-written character.yaml was a crash before
    any window opened. Two persona-only packs imported from JaegerAI
    did exactly that.

    Skipped and REPORTED: a pack that silently fails to appear is the
    other bad outcome.
    """
    import warnings
    from jaeger_animation.characters import discover_characters

    good = tmp_path / "good"
    (good / "mscripts").mkdir(parents=True)
    (good / "art.png").write_bytes(b"")
    (good / "character.yaml").write_text(
        "schema: character/v1\ncharacter: good\nname: Good\n"
        "kind: clip_set\nrender: {adapter: image, asset: art.png}\n"
        "expressions: {idle: {clips: art.png}}\ndefault_expression: idle\n",
        encoding="utf-8")
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "character.yaml").write_text(
        "schema: character/v1\nname: Broken\n", encoding="utf-8")

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        found = discover_characters(tmp_path)
    assert "good" in found, "the good pack was lost with the bad one"
    assert any("broken" in str(w.message) for w in caught), (
        "a skipped pack must say so")


def test_every_installed_pack_actually_loads():
    """The regression itself: `available()` must not raise, and every
    pack it lists must load. Dropping a folder in is how characters
    arrive, so this is the check that folder is finished."""
    import warnings
    from modules import jaeger_animation as animation

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        names = animation.available()
    assert not caught, [str(w.message) for w in caught]
    assert len(names) >= 18, names
    for name in names:
        character = animation.load(name)
        assert character.default_expression in character.expressions, name
        # The folders in characters/ all carry scripts; an avatar pack's look ("orbs/mochi") need not.
        assert "/" in name or (pathlib.Path(character.root) / "mscripts").is_dir(), name


def test_saving_a_show_keeps_the_parts_the_editor_does_not_show(tmp_path,
                                                                monkeypatch):
    """The editor displays `[Main]` and nothing else, and used to write
    back only header, Main, Resources and footer.

    So opening a show with `[Keyframes]` or `[Track_*]` in it and
    pressing save silently deleted the timeline and the motion
    keyframes. A tool that loses the part of a file it does not display
    is worse than one that refuses to open it.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus
    from interfaces.mscript_editor import MscriptEditorTab, parse_mscript

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    show = tmp_path / "show.mscript"
    show.write_text(
        "[Header start]\n! a show with everything in it\n[Header end]\n\n"
        "[Resources start]\nK[1]: 'characters/Orbs/orbs.py'\n[Resources end]\n\n"
        "[Keyframes start]\nP[1]: STATE[idle] GAZE[0,0]\n"
        "P[2]: STATE[alert] GAZE[-0.8,0]\n[Keyframes end]\n\n"
        "[Track_Eric_Voice start]\nSAY TXT['a line on a track']\n"
        "[Track_Eric_Voice end]\n\n"
        "[Track_lights start]\nLIGHT HUE[200] D[2.0]\n[Track_lights end]\n\n"
        "[Main start]\nMATH K[1] STATE[idle] D[1.0]\n[Main end]\n",
        encoding="utf-8")

    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=None, config={}, root=ROOT)
    editor = MscriptEditorTab(app, (QtCore, QtGui, QtWidgets))
    try:
        before = parse_mscript(show.read_text(encoding="utf-8"))
        editor.load_path(show)
        assert editor.save_script()
        after = parse_mscript(show.read_text(encoding="utf-8"))

        for name in ("keyframes", "track_eric_voice", "track_lights"):
            assert name in after, f"{name} was deleted by a save"
            assert after[name] == before[name], f"{name} changed"

        text = show.read_text(encoding="utf-8")
        # The author's capitalisation survives — the parser lowercases
        # its keys so lookups are simple, and a save must not rewrite
        # somebody's file because of that.
        assert "[Track_Eric_Voice start]" in text
        assert "[Track_lights start]" in text

        # Editing Main still works, and still only touches Main.
        editor.editor.setPlainText("MATH K[1] STATE[alert] D[2.0]")
        assert editor.save_script()
        final = parse_mscript(show.read_text(encoding="utf-8"))
        assert final["main"] == ["MATH K[1] STATE[alert] D[2.0]"]
        assert final["keyframes"] == before["keyframes"]
        assert final["track_lights"] == before["track_lights"]

        # And it is still a document both readers accept.
        from core import scenes

        reloaded = scenes.load(show)
        assert reloaded.steps
    finally:
        editor.close(); bus.close()


def test_a_track_nothing_plays_is_reported_not_swallowed():
    """The schema accepts sound, motion, light and script; the
    scheduler dispatches animation and speech. That difference is a
    real gap and it was invisible — a lighting cue that controls
    nothing looked exactly like one that works, and the only way to
    find out was to watch the lamp.
    """
    import warnings
    from jaeger_os import InProcBus
    from jaeger_os.timeline import TimelineRunner
    from core import staging
    from modules import jaeger_animation as animation

    timeline = staging.load(ROOT / "scenes/hello_fellow_humans.mscript")
    kinds = {track.kind for track in timeline.tracks}
    assert "light" in kinds, "this scene is the example — it has a light track"

    bus = InProcBus()
    try:
        runner = TimelineRunner(bus, timeline)
        skipped = dict(runner.unsupported())
        assert "light" in skipped, skipped
        # And the ones that DO work are not reported as broken.
        assert not {n for n, k in runner.unsupported() if k in
                    ("animation", "speech")}

        # The operator hears about it from the Conductor, in the log
        # they are already reading.
        app = SimpleNamespace(bus=bus, supervisor=None, config={})
        conductor = staging.Conductor(app, animation.load("eric"))
        lines: list[str] = []
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            conductor.start(timeline, on_event=lines.append)
            time.sleep(0.3)
            conductor.stop()
        assert any("light" in line and "nothing plays it" in line
                   for line in lines), lines
    finally:
        bus.close()


def test_the_conductor_is_the_playback_path(monkeypatch):
    """Stage started a TimelineRunner and Scripts started a
    SceneRunner, so a show's two halves were never both started by
    either. The Conductor is the only thing that knows how to run
    channels and a program against one clock — so it is the only thing
    that starts either now.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    import inspect
    from PySide6 import QtWidgets
    from jaeger_os import JaegerApp
    from core import staging
    from interfaces import scripts as scripts_mod
    from interfaces import stage as stage_mod

    # Neither module reaches past the Conductor any more.
    for module in (scripts_mod, stage_mod):
        source = inspect.getsource(module)
        assert "TimelineRunner(" not in source, module.__name__
        assert "SceneRunner(" not in source, module.__name__

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = JaegerApp(ROOT / "sim.toml")
    app.boot()
    from interfaces.window import MochiWindow

    window = MochiWindow(app)
    try:
        window.start()
        pane = window.scripts
        assert pane.list.count()
        pane.list.setCurrentRow(0)
        pane.run()
        assert isinstance(pane.runner, staging.Conductor)
        pane.stop()

        window.stage.play_scene(ROOT / "scenes/hello_fellow_humans.mscript")
        assert isinstance(window.stage.timeline, staging.Conductor)
        window.stage.stop()
    finally:
        window.close(); app.shutdown()


def _trial_show():
    from core import staging

    return staging.load(ROOT / "scenes/hello_fellow_humans.mscript")


def test_the_director_is_a_transport_not_a_start_button():
    """A TimelineRunner starts, runs and stops — right for "play this
    cue", wrong for authoring, where the loop is: play a bit, stop,
    move the playhead back, watch it again.

    The trial show is scenes/hello_fellow_humans.mscript: 22 seconds,
    five tracks, 27 cues.
    """
    from types import SimpleNamespace
    from jaeger_os import InProcBus, topics
    from core import director

    show = _trial_show()
    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=None, config={})
    fired: list = []
    bus.subscribe(topics.ACT_DISPLAY_PLAY, fired.append)
    bus.subscribe(topics.ACT_SPEECH_SAY, fired.append)
    lines: list[str] = []
    stage = director.Director(app, show, on_event=lines.append)
    try:
        # It knows how long the show is even though the file never said
        # — an author writes cues, not a length, and a transport with no
        # end has no scrub bar.
        assert show.duration_ms == 0
        assert stage.duration_ms == 22000
        assert len(stage.cues) == 27
        assert [c.at_ms for c in stage.cues] == sorted(c.at_ms for c in stage.cues)
        # Nothing in this show is dead any more: light and sound both
        # dispatch without hardware. The reporting still has to work,
        # so it is checked against `motion`, which genuinely has no
        # consumer — there is no servo bus.
        assert not stage.unsupported(), stage.unsupported()
        from jaeger_os.timeline import (
            Timeline as _T, TimelineClip as _C, TimelineTrack as _K)

        lame = director.Director(app, _T(name="lame", tracks=[_K(
            kind="motion", name="arm",
            clips=[_C(t_offset_ms=0, duration_ms=100, payload={})])]),
            on_event=lines.append)
        assert dict(lame.unsupported()) == {"arm": "motion"}
        assert any("arm" in line and "nothing plays it" in line
                   for line in lines), lines
        lame.stop()

        # ── play, pause, resume ──
        stage.play()
        time.sleep(1.2)
        playing_at = stage.position_ms
        during = len(fired)
        assert stage.state == director.PLAYING
        assert playing_at > 800, playing_at
        stage.pause()
        assert stage.state == director.PAUSED
        time.sleep(0.5)
        assert abs(stage.position_ms - playing_at) < 80, "the playhead moved"
        assert len(fired) == during, "cues fired while paused"
        stage.resume()
        time.sleep(0.4)
        assert stage.position_ms > playing_at + 200

        # ── seek is exact, and re-fires what it moves back over ──
        stage.pause()
        fired.clear()
        stage.seek(0)
        assert stage.position_ms == 0
        stage.resume()
        time.sleep(2.5)
        stage.pause()
        assert len(fired) == during, (
            f"replaying the same window fired {len(fired)}, not {during}")

        # Seeking past the end clamps rather than running off.
        stage.seek(99_000)
        assert stage.position_ms == stage.duration_ms
        stage.stop()
    finally:
        stage.stop(); bus.close()


def test_the_director_loops_a_range():
    """A work area, and the space bar. This is the difference between
    reviewing a show and watching one."""
    from types import SimpleNamespace
    from jaeger_os import InProcBus
    from core import director

    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=None, config={})
    stage = director.Director(app, _trial_show())
    try:
        assert (stage.start_ms, stage.end_ms) == (0, 22000)
        stage.set_region(4000, 7000)
        assert (stage.start_ms, stage.end_ms) == (4000, 7000)
        stage.loop = True
        stage.play()
        time.sleep(4.0)
        # Four seconds into a three-second region, still going round.
        assert stage.state == director.PLAYING
        assert stage.start_ms <= stage.position_ms <= stage.end_ms
        stage.stop()

        # Clearing the region is expressible, and different from a
        # region that happens to span the show.
        stage.set_region(None)
        assert stage.region is None
        assert (stage.start_ms, stage.end_ms) == (0, 22000)

        # The space bar: whatever it is doing, do the other thing.
        stage.toggle()
        assert stage.state in (director.PLAYING, director.PREROLL)
        stage.toggle()
        assert stage.state == director.PAUSED
        stage.toggle()
        assert stage.state == director.PLAYING
    finally:
        stage.stop(); bus.close()


def test_the_director_prerolls_before_it_plays():
    """A countdown is a STATE, not a negative position — an operator
    has to be able to see "about to start" as its own thing."""
    from types import SimpleNamespace
    from jaeger_os import InProcBus
    from core import director

    bus = InProcBus()
    app = SimpleNamespace(bus=bus, supervisor=None, config={})
    seen: list[str] = []
    stage = director.Director(app, _trial_show(),
                              on_tick=lambda s, _p, _d: seen.append(s))
    try:
        stage.preroll_ms = 700
        stage.play()
        time.sleep(0.3)
        assert stage.state == director.PREROLL, stage.state
        time.sleep(0.8)
        assert stage.state == director.PLAYING
        assert director.PREROLL in seen and director.PLAYING in seen
        # The show still starts at t=0, not at t=preroll.
        assert stage.position_ms < 900, stage.position_ms
    finally:
        stage.stop(); bus.close()


def test_the_node_view_knows_the_whole_language(monkeypatch):
    """The graph is the parallel editor for mscript, so it has to keep
    pace with mscript. It knew the engine's asset commands and none of
    the conductor's — SAY, LISTEN, ASK, FACE and MOVE all drew as
    "unknown" with no form to fill in, which is the node view quietly
    falling a year behind the text one.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from core import scenes
    from interfaces.mscript_editor import parse_mscript, parse_steps
    from interfaces.mscript_graph import COMMANDS, DEFAULTS, MscriptGraph

    # Every command either reader dispatches is offered by the graph.
    spoken = {"FACE", "SAY", "LISTEN", "ASK", "MOVE", "WAIT", "LBL", "JMP"}
    assert (scenes.CLIP_COMMANDS | spoken) <= set(COMMANDS), (
        (scenes.CLIP_COMMANDS | spoken) - set(COMMANDS))
    # And a new node arrives with arguments, or the engine skips it and
    # the editor looks broken.
    assert set(COMMANDS) <= set(DEFAULTS)
    for command, values in DEFAULTS.items():
        offered = COMMANDS[command][1]
        assert set(values) <= set(offered), (command, values, offered)

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    graph = MscriptGraph(lambda: None)

    # Real scripts, through the graph and back out unchanged.
    for name in ("characters/crazy eyes/mscripts/tour.mscript",
                 "characters/Halo/mscripts/bits/listen_to_me.mscript",
                 "characters/bitmap man/mscripts/knock_knock.mscript"):
        path = ROOT / name
        if not path.is_file():
            continue
        sections = parse_mscript(path.read_text(encoding="utf-8"))
        main = "\n".join(sections.get("main", []))
        graph.set_text(main)
        before = [(s.command, dict(s.args))
                  for s in parse_steps(main.splitlines())]
        after = [(s.command, dict(s.args))
                 for s in parse_steps(graph.text().splitlines())]
        assert before == after, f"{name} did not survive the graph"
        for command, _args in before:
            if command:
                assert command in COMMANDS, f"{name} uses unknown {command}"


def test_the_show_tab_is_an_operator_surface_for_one_short(monkeypatch):
    """Output frame, transport, timeline — the three panels, in the
    order the work happens. Driven entirely by the Director: nothing
    here fires except because the playhead reached it.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from jaeger_os import JaegerApp
    from core import director
    from interfaces.show import ASPECTS

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = JaegerApp(ROOT / "sim.toml")
    app.boot()
    from interfaces.window import MochiWindow

    window = MochiWindow(app)
    try:
        window.start()
        tabs = [window.widget.tabText(i)
                for i in range(window.widget.count())]
        assert "Show" in tabs
        panel = window.show_tab

        panel.open_show(ROOT / "scenes/hello_fellow_humans.mscript")
        assert panel.stage.duration_ms == 22000
        assert len(panel.stage.cues) == 27
        assert len(panel.timeline.tracks()) == 5
        # Light and sound dispatch without hardware now, so this show
        # has nothing dead in it — and the status line says so by NOT
        # carrying a warning.
        assert "play nowhere" not in panel.status.text(), panel.status.text()
        assert not panel.stage.unsupported(), panel.stage.unsupported()

        # Vertical by default: this is for Shorts, and an operator has
        # to compose against the frame they ship.
        assert panel.output.aspect == ASPECTS["9:16 vertical"]
        assert panel.aspect_box.currentText() == "9:16 vertical"

        panel.stage.play()
        deadline = time.time() + 2.0
        while panel.stage.position_ms < 500 and time.time() < deadline:
            qt_app.processEvents(); time.sleep(0.02)
        panel._drain()
        assert panel.stage.state == director.PLAYING
        assert "/" in panel.clock.text()
        panel.stage.stop()
    finally:
        window.close(); app.shutdown()


def test_the_timeline_draws_scrubs_and_marks_dead_tracks(monkeypatch):
    """A clip is a rectangle in a paint event, not a widget — a show
    has hundreds and the interesting operations are hit-testing and
    scrubbing. So those are what get asserted.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from types import SimpleNamespace as NS
    from PySide6 import QtCore, QtGui, QtWidgets
    from jaeger_os import InProcBus
    from core import director, staging
    from interfaces.timeline_panel import (
        HEADER_W, RULER_H, TRACK_H, TimelinePanel)

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    bus = InProcBus()
    app = NS(bus=bus, supervisor=None, config={})
    stage = director.Director(
        app, staging.load(ROOT / "scenes/hello_fellow_humans.mscript"))
    panel = TimelinePanel(stage)
    try:
        panel.resize(900, RULER_H + TRACK_H * 5)
        panel.fit(900)
        # Fit puts the whole show on screen, which is what a timeline
        # should open at.
        assert HEADER_W < panel.x_of(stage.duration_ms) <= 900

        # Every track's first clip is clickable where it is drawn.
        for index, track in enumerate(panel.tracks()):
            clip = track.clips[0]
            x = panel.x_of(clip.t_offset_ms + max(clip.duration_ms, 200) / 2)
            cue = panel.cue_at(x, RULER_H + index * TRACK_H + TRACK_H / 2)
            assert cue is not None, track.name
            assert cue.track == (track.name or track.kind)

        def press(ms, y, modifier=QtCore.Qt.NoModifier):
            panel.mousePressEvent(NS(
                position=lambda: QtCore.QPointF(panel.x_of(ms), y),
                modifiers=lambda: modifier))

        # Clicking the ruler seeks, exactly.
        press(9000, 8)
        panel.mouseReleaseEvent(None)
        assert abs(stage.position_ms - 9000) <= 2, stage.position_ms

        # Alt-drag marks the loop region.
        press(4000, 60, QtCore.Qt.AltModifier)
        panel.mouseMoveEvent(NS(
            position=lambda: QtCore.QPointF(panel.x_of(11000), 60)))
        panel.mouseReleaseEvent(None)
        assert stage.region is not None
        assert abs(stage.region[0] - 4000) <= 3
        assert abs(stage.region[1] - 11000) <= 3

        # And it actually paints something.
        image = QtGui.QImage(900, RULER_H + TRACK_H * 5,
                             QtGui.QImage.Format_RGB32)
        panel.render(image)
        import numpy as np

        pixels = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
            image.height(), image.width(), 4)
        assert int((pixels[:, :, :3].sum(axis=2) > 60).sum()) > 5000
    finally:
        stage.stop(); bus.close()


def test_rendering_dialogue_makes_the_timeline_tell_the_truth(tmp_path):
    """A SAY clip's length was a word-count guess — and on the trial
    show it was 0ms, meaning the timeline knew nothing at all about how
    long anyone speaks. Every cue placed after a line inherited that.

    Rendering turns a line into a FILE, and a file has a real length.
    """
    from core import dialogue, director, staging

    show = staging.load(ROOT / "scenes/hello_fellow_humans.mscript")
    written = dialogue.lines(show)
    assert len(written) >= 5, "the trial show has spoken lines"
    assert not dialogue.is_rendered(show)

    report = dialogue.render(show, root=ROOT)
    if report["rendered"] == 0 and report["cached"] == 0:
        import pytest

        pytest.skip("no speech module installed to render with")

    assert not report["failed"], report["failed"]
    assert dialogue.is_rendered(show)
    # The correction is not cosmetic: guesses were seconds out.
    assert report["moved_ms"] > 1000, report

    for clip, _text, _voice in dialogue.lines(show):
        payload = clip.payload or {}
        path = pathlib.Path(payload["audio"])
        assert path.is_file()
        assert clip.duration_ms == dialogue.duration_ms(path) > 0

    # Cached by CONTENT, so moving a line does not re-synthesise it.
    again = dialogue.render(show, root=ROOT)
    assert again["rendered"] == 0 and again["cached"] == len(written)
    first = written[0]
    assert dialogue.key_of(first[1], first[2]) == \
        dialogue.key_of(first[1], first[2])
    assert dialogue.key_of(first[1], first[2]) != \
        dialogue.key_of(first[1] + " more", first[2])

    # And the show is a different length now, because it is honest.
    assert director.duration_of(show) != 22000


def test_a_rendered_line_scrubs_like_any_other_media(tmp_path):
    """The whole point. Seeking into the middle of a sentence plays the
    audio FROM THERE — a byte offset — instead of re-synthesising it
    from the top, which is what made a backward seek talk over itself.
    """
    from types import SimpleNamespace as NS
    from jaeger_os import InProcBus, topics
    from core import dialogue, director, staging

    show = staging.load(ROOT / "scenes/hello_fellow_humans.mscript")
    report = dialogue.render(show, root=ROOT)
    if report["rendered"] == 0 and report["cached"] == 0:
        import pytest

        pytest.skip("no speech module installed to render with")

    bus = InProcBus()
    app = NS(bus=bus, supervisor=None, config={})
    frames: list = []
    live: list = []
    bus.subscribe(topics.ACT_SPEAKER_PCM, frames.append)
    bus.subscribe(topics.ACT_SPEECH_SAY, live.append)
    stage = director.Director(app, show)
    try:
        line = next(c for c in stage.cues if c.kind == "speech")
        full_ms = dialogue.duration_ms(pathlib.Path(line.clip.payload["audio"]))
        assert full_ms > 400, full_ms

        into = 800
        stage.seek(line.at_ms + into)
        stage.resume_under_playhead()
        deadline = time.time() + 2.0
        while not frames and time.time() < deadline:
            time.sleep(0.02)
        assert frames, "nothing played at the playhead"
        frame = frames[-1]
        played = len(frame.samples) / 2 / frame.sample_rate * 1000
        assert abs(played - (full_ms - into)) < 120, (played, full_ms, into)
        assert not live, "it re-synthesised instead of playing the file"

        # And while actually dragging, an UNRENDERED line stays quiet
        # rather than being spoken from the top.
        stage.scrubbing = True
        stage._speak(line, {"text": "not rendered"}, into_ms=0)
        assert not live, "live TTS fired mid-scrub"
    finally:
        stage.stop(); bus.close()


def test_a_show_exports_to_an_mp4_deterministically(tmp_path):
    """The last step: a show that plays becomes a file you can upload.

    DETERMINISTIC, not a screen recording — every frame is asked for by
    time, so a frame that took 300ms to compute still lands on its own
    slot. A capture of live playback drops frames exactly when the show
    gets busy, which is when it matters.
    """
    from core import dialogue, export, staging
    from jaeger_os.timeline import Timeline, TimelineClip, TimelineTrack

    if not export.available():
        import pytest

        pytest.skip("ffmpeg is not installed")

    # A bright, fully deterministic show: two math characters back to
    # back, so a blank export cannot pass by accident.
    orbs = str((ROOT / "characters/Orbs/orbs.py").resolve())
    halo = str((ROOT / "characters/Halo/halo.py").resolve())
    show = Timeline(name="probe", tracks=[TimelineTrack(
        kind="animation", name="face", clips=[
            TimelineClip(t_offset_ms=0, duration_ms=2000, payload={
                "adapter": "math", "asset": orbs,
                "params": {"state": "connecting"}}),
            TimelineClip(t_offset_ms=2000, duration_ms=2000, payload={
                "adapter": "math", "asset": halo,
                "params": {"state": "alarm"}})])])

    out = tmp_path / "probe.mp4"
    report = export.export(show, out, size=(180, 320), fps=10,
                           workdir=tmp_path / "work")
    assert not report["errors"], report["errors"]
    assert report["frames"] == 40, report["frames"]
    assert out.is_file() and out.stat().st_size > 5000

    # Every frame has picture, and the two clips look different — a
    # renderer that wrote the first frame and then blanks would pass a
    # size check and fail this.
    import numpy as np

    frames = export.Frames((180, 320))
    try:
        seen = []
        for at_ms in (200, 1500, 2500, 3800):
            clip = export.active_clip(show, "animation", at_ms)
            assert clip is not None, at_ms
            data = frames.at(clip, at_ms - clip.t_offset_ms)
            assert data is not None, at_ms
            pixels = np.frombuffer(data, dtype=np.uint8).reshape(320, 180, 4)
            lit = int((pixels[:, :, :3].sum(axis=2) > 90).sum())
            assert lit > 100, f"t={at_ms} drew almost nothing ({lit})"
            seen.append(lit)
        assert len(set(seen)) > 1, "every frame is identical"
    finally:
        frames.close()


def test_export_refuses_a_show_whose_dialogue_is_not_rendered(tmp_path):
    """A silent video that looks fine until upload is the worst
    outcome, so it is the one thing this refuses outright."""
    from core import export, staging

    show = staging.load(ROOT / "scenes/hello_fellow_humans.mscript")
    # Freshly loaded: written lines, no audio behind them.
    for clip, _t, _v in __import__(
            "core.dialogue", fromlist=["x"]).lines(show):
        clip.payload = {k: v for k, v in (clip.payload or {}).items()
                        if k != "audio"}

    report = export.export(show, tmp_path / "no.mp4",
                           size=(120, 214), fps=5,
                           workdir=tmp_path / "w")
    assert report["errors"], "it exported a silent show"
    assert "not rendered" in report["errors"][0]
    assert not (tmp_path / "no.mp4").exists()


def test_mixed_audio_lands_on_the_beat(tmp_path):
    """Dialogue is summed at its OFFSET, so the speech in the export is
    the speech that scrubs in the editor. A show cannot sound different
    on the day."""
    import array
    import wave
    from core import dialogue, export, staging

    show = staging.load(ROOT / "scenes/hello_fellow_humans.mscript")
    report = dialogue.render(show, root=ROOT)
    if report["rendered"] == 0 and report["cached"] == 0:
        import pytest

        pytest.skip("no speech module installed to render with")

    wav = tmp_path / "mix.wav"
    mixed = export.mix_audio(show, wav)
    assert mixed["mixed"] == len(dialogue.lines(show))
    assert not mixed["missing"]

    with wave.open(str(wav)) as handle:
        rate = handle.getframerate()
        samples = array.array("h")
        samples.frombytes(handle.readframes(handle.getnframes()))
    assert max(abs(v) for v in samples) > 1000, "the mix is silent"

    # Quiet before the first line, loud during it.
    first = min(c.t_offset_ms for t in show.tracks if t.kind == "speech"
                for c in t.clips)
    if first > 300:
        before = samples[:int((first - 200) * rate / 1000)]
        assert max(abs(v) for v in before) < 200, "sound before the first line"
    into = int((first + 400) * rate / 1000)
    window = samples[into:into + rate // 4]
    assert max(abs(v) for v in window) > 500, "the first line is missing"


def test_light_and_sound_need_no_hardware():
    """There is no lamp on this machine, so the light IS the wash over
    the picture — which is what a lighting cue was always for. And a
    sound is a file down the speaker path speech already uses.

    Both were hatched as "dispatched nowhere" purely because nothing
    had claimed them, not because they needed anything to exist.
    """
    from types import SimpleNamespace as NS
    from jaeger_os import InProcBus
    from core import director, staging

    show = staging.load(ROOT / "scenes/hello_fellow_humans.mscript")
    assert {"light", "sound"} <= director.DISPATCHED

    bus = InProcBus()
    app = NS(bus=bus, supervisor=None, config={})
    stage = director.Director(app, show)
    try:
        assert not stage.unsupported(), stage.unsupported()

        # The scored cues: amber, blue, amber, blue, amber.
        expected = [(0, "amber"), (7000, "blue"), (11000, "amber"),
                    (15000, "blue"), (20000, "amber")]
        for at_ms, tone in expected:
            found = stage.light_at(at_ms)
            assert found is not None, at_ms
            (red, _green, blue), level = found
            assert 0 < level <= 1
            assert (red > blue) == (tone == "amber"), (at_ms, found)

        # A seek moves the light with the playhead, or the wash lags.
        stage.seek(7500)
        assert stage.light is not None and stage.light[2] > stage.light[0]
        stage.seek(20500)
        assert stage.light[0] > stage.light[2]
    finally:
        stage.stop(); bus.close()


def test_the_stage_light_reaches_the_exported_picture(tmp_path):
    """A cue that changes nothing you can see is a cue that does not
    work. Screen, not multiply: a lamp ADDS light, and multiplying
    would leave a black display black — which is exactly what the
    characters in this show are.
    """
    from core import dialogue, export, staging

    if not export.available():
        import pytest

        pytest.skip("ffmpeg is not installed")

    show = staging.load(ROOT / "scenes/hello_fellow_humans.mscript")
    report = dialogue.render(show, root=ROOT)
    if report["rendered"] == 0 and report["cached"] == 0:
        import pytest

        pytest.skip("no speech module installed to render with")

    # The wash itself, on a known frame.
    black = bytes(4 * 100)
    amber = export.wash(black, (255, 180, 120), 0.5)
    assert amber[0] > amber[2] > 0, "amber did not land"
    blue = export.wash(black, (40, 90, 255), 0.5)
    assert blue[2] > blue[0], "blue did not land"
    assert export.wash(black, (255, 255, 255), 0.0) == black
    # It ADDS: a lit pixel gets brighter, never darker.
    grey = bytes([90, 90, 90, 255] * 100)
    assert export.wash(grey, (255, 180, 120), 0.4)[0] > 90

    out = tmp_path / "lit.mp4"
    result = export.export(show, out, size=(120, 214), fps=6,
                           workdir=tmp_path / "w")
    assert not result["errors"], result["errors"]
    assert out.is_file()

    # And it is in the file, cue by cue.
    import subprocess

    import numpy as np
    from PIL import Image

    for at_s, tone in ((2, "amber"), (7, "blue"), (15, "blue"), (20, "amber")):
        shot = tmp_path / f"f{at_s}.png"
        subprocess.run(["ffmpeg", "-v", "error", "-ss", str(at_s), "-i",
                        str(out), "-frames:v", "1", "-y", str(shot)],
                       check=True)
        pixels = np.asarray(Image.open(shot).convert("RGB")).astype(float)
        red, blue_mean = pixels[:, :, 0].mean(), pixels[:, :, 2].mean()
        assert (red > blue_mean) == (tone == "amber"), (at_s, red, blue_mean)


def test_the_surface_contract_is_not_shadowed_by_a_tab(monkeypatch):
    """`self.show = ShowTab(...)` killed the app at boot.

    The chassis does `if hasattr(main_obj, "show"): main_obj.show()`,
    so naming a tab after a verb the surface contract already uses
    turned a method call into calling a QWidget wrapper. It died AFTER
    the nodes came up, which is the worst place for it — the log said
    "boot complete" and then the app fell over.

    So: every name the chassis reaches for stays callable, and no tab
    may take one.
    """
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6 import QtWidgets
    from jaeger_os import JaegerApp

    qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app = JaegerApp(ROOT / "sim.toml")
    app.boot()
    from interfaces.window import MochiWindow

    window = MochiWindow(app)
    try:
        window.start()
        # The exact lines from jaeger_os/app/app.py::_run_qt.
        assert hasattr(window, "show")
        assert callable(window.show), "a tab is shadowing the surface contract"
        window.show()
        qt_app.processEvents()

        # Anything the chassis or Qt might call must survive a tab
        # being named after it.
        for name in ("show", "start", "close"):
            assert callable(getattr(window, name)), name
        # And the tab is still reachable, under a name that is not a verb.
        from interfaces.show import ShowTab

        assert isinstance(window.show_tab, ShowTab)
    finally:
        window.close(); app.shutdown()
