"""Mochi ships every avatar pack, unedited, and offers its looks."""
import importlib.util
import pathlib

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("sync_avatars", ROOT / "dev/tools/sync_avatars.py")
sync_avatars = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync_avatars)


def tiny(root, name):
    folder = root / name
    (folder / "art").mkdir(parents=True)
    (folder / "art/face.txt").write_text(name)
    (folder / "avatar.yaml").write_text(yaml.safe_dump({
        "schema": "avatar/v1", "avatar": name, "name": name.title(), "version": "1.0.0",
        "default_profile": "main", "profiles": {"main": {"character": {"name": name.title()}}}}))
    return folder


@pytest.fixture
def synced(tmp_path):
    source, dest, lock = tmp_path / "source", tmp_path / "avatars", tmp_path / "avatars.lock.json"
    tiny(source, "alpha"), tiny(source, "beta")
    sync_avatars.sync(source, dest, lock)
    return source, dest, lock


def test_sync_then_check_is_clean(synced):
    _, dest, lock = synced
    assert sorted(p.name for p in dest.iterdir()) == ["alpha", "beta"]
    assert sync_avatars.check(dest, lock) == []


def test_check_names_an_edited_pack(synced):
    _, dest, lock = synced
    (dest / "beta/art/face.txt").write_text("edited by hand")
    assert sync_avatars.check(dest, lock) == ["beta"]


def test_check_names_a_missing_and_an_extra_pack(synced):
    _, dest, lock = synced
    (dest / "alpha/avatar.yaml").unlink()
    (dest / "alpha/art/face.txt").unlink()
    tiny(dest, "gamma")
    assert sync_avatars.check(dest, lock) == ["alpha", "gamma"]


def test_sync_refuses_a_broken_catalog_and_leaves_the_old_copy(synced):
    source, dest, lock = synced
    (source / "beta/avatar.yaml").write_text("schema: nope\n")
    with pytest.raises(ValueError):
        sync_avatars.sync(source, dest, lock)
    assert sync_avatars.check(dest, lock) == []


def test_shipped_avatars_match_the_lock():
    assert sync_avatars.check(ROOT / "avatars", ROOT / "avatars.lock.json") == []


def test_shipped_catalog_has_every_pack():
    from modules import jaeger_animation as face
    rows = face.pack_looks()
    assert len({r["pack"] for r in rows}) == 57
    assert len(rows) == 109
    assert sum(r["format"] == "character/v1" for r in rows) == 48
    assert all(r["playable"] for r in rows if r["format"] == "character/v1")


def test_available_adds_pack_looks_and_keeps_old_names():
    from modules import jaeger_animation as face
    names = face.available()
    assert "orbs/mochi" in names
    assert set(face.discover_characters(face.roots())) <= set(names)
    assert "vita/nori_demo" not in names   # a live look: listed by pack_looks, not offered to the clip players


def test_load_opens_a_pack_look():
    from modules import jaeger_animation as face
    assert face.load("orbs/mochi").adapter == "math"


def test_load_of_a_live_look_says_it_needs_the_renderer():
    from modules import jaeger_animation as face
    with pytest.raises(face.CharacterError, match="renderer"):
        face.load("vita/nori_demo")


def test_every_playable_pack_look_plays_through_mochis_own_dispatcher():
    """The path the player takes: load the look, publish its default expression, and the engine draws that command."""
    import numpy as np
    from jaeger_animation import play as engine
    from modules import jaeger_animation as face

    class Bus:
        def publish(self, message): self.sent = message

    failures = []
    for name in (n for n in face.available() if "/" in n):
        try:
            bus = Bus()
            face.play(bus, face.load(name), "")
            command = bus.sent
            assert pathlib.Path(command.asset_path).is_file(), f"no file {command.asset_path}"
            frames = engine.render(command.asset_path, adapter=command.adapter, width=64, height=64, max_frames=3,
                                   params=dict(command.params))
            assert any(np.frombuffer(bytes(f.data), dtype=np.uint8).any() for f in frames), "blank"
        except Exception as exc:  # noqa: BLE001  one run shows every broken look
            failures.append(f"{name}: {type(exc).__name__}: {exc}")
    assert not failures, "\n".join(failures)


def test_one_broken_pack_is_named_in_the_list_and_the_rest_still_show(tmp_path, monkeypatch):
    from modules import jaeger_animation as face
    tiny(tmp_path, "alpha")
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken/avatar.yaml").write_text("schema: [unclosed\n")
    monkeypatch.setattr(face, "AVATARS", tmp_path)
    rows = face.pack_looks()
    assert [(r["pack"], r["playable"]) for r in rows] == [("broken", False)]   # alpha has a profile and no looks
    assert rows[0]["reason"]
    assert all("/" not in n for n in face.available())


@pytest.mark.parametrize("name", ["../mochi", "/mochi", "ORBS/mochi", "orbs/../../x"])
def test_load_refuses_a_name_that_is_not_a_pack_and_a_look(name):
    from modules import jaeger_animation as face
    with pytest.raises(face.CharacterError):
        face.load(name)


def test_make_cards_never_writes_into_the_locked_packs():
    assert 'if "/" in identifier' in (ROOT / "dev/tools/make_cards.py").read_text()


def test_every_look_but_the_two_screen_looks_opens_as_a_body():
    from modules import jaeger_animation as face
    rows = face.pack_looks()
    assert sum(r["body"] for r in rows) == 107
    assert sorted(f"{r['pack']}/{r['key']}" for r in rows if not r["body"]) == ["bender/screen", "omni_core/omni_screen"]


def test_a_clip_look_opens_as_a_body_and_streams_at_the_asked_size():
    from modules import jaeger_animation as face
    body = face.open_pack_body("orbs", width=48, height=48)
    try:
        for w, h, _number, rgb in body.frames():
            if w and any(rgb):
                break
        assert (w, h) == (48, 48)
    finally:
        body.close()


def test_open_pack_body_refuses_a_name_that_is_not_a_pack():
    from modules import jaeger_animation as face
    for name in ("../mochi", "ORBS", ""):
        with pytest.raises(ValueError):
            face.open_pack_body(name)


def test_an_avatar_name_resolves_to_a_pack_look():
    from core import avatar_choice
    from modules import jaeger_animation as face
    assert avatar_choice.resolve("vita/nori_demo") == (face.AVATARS / "vita", "nori_demo")
    assert avatar_choice.resolve("mochi") == (face.AVATARS / "mochi", None)
    assert avatar_choice.body_request("vita/kin_demo", {"width": 512, "height": 512, "fps": 30, "other": 1}) == {
        "pack": face.AVATARS / "vita", "representation": "kin_demo", "width": 512, "height": 512, "fps": 30}
    for bad in ("", "../mochi", "nobody", "vita/nope", "VITA"):
        with pytest.raises(ValueError):
            avatar_choice.resolve(bad)


def test_who_the_agent_is_told_it_is_comes_from_the_pack():
    from core import avatar_choice
    words = avatar_choice.who("mochi")
    assert words.startswith("You are Mochi, an AI character.") and "companion robot" in words
