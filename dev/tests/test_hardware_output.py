"""The hardware's side of the stream: converting for a panel, the settings that calibrate it, and the avatar's routes."""
import json
import struct
import urllib.error
import urllib.request

import pytest
from PIL import Image

from core import settings
from hardware.panel import Calibration, convert, curve
from interfaces.screen.serve import Screen
from modules import jaeger_animation as face


def solid(size, colour):
    return Image.new("RGB", size, colour).tobytes()


def test_a_frame_is_averaged_down_to_the_panel():
    left_red_right_blue = Image.new("RGB", (8, 4), (255, 0, 0)); left_red_right_blue.paste((0, 0, 255), (4, 0, 8, 4))
    out = convert(left_red_right_blue.tobytes(), (8, 4), Calibration(width=2, height=1))
    assert out == bytes([255, 0, 0, 0, 0, 255])
    checker = Image.new("RGB", (2, 2), (0, 0, 0)); checker.putpixel((0, 0), (255, 255, 255)); checker.putpixel((1, 1), (255, 255, 255))
    assert convert(checker.tobytes(), (2, 2), Calibration(width=1, height=1)) in (bytes([127] * 3), bytes([128] * 3))   # averaged, not one pixel picked


def test_a_wide_frame_is_letterboxed_not_stretched():
    out = convert(solid((8, 4), (255, 255, 255)), (8, 4), Calibration(width=4, height=4))
    rows = [out[i * 12:(i + 1) * 12] for i in range(4)]
    assert rows[0] == bytes(12) and rows[3] == bytes(12) and rows[1] == rows[2] == bytes([255] * 12)


def test_brightness_gamma_and_colour_order():
    grey = solid((1, 1), (128, 128, 128))
    assert convert(grey, (1, 1), Calibration(width=1, height=1, brightness=0.5)) == bytes([64] * 3)
    assert convert(grey, (1, 1), Calibration(width=1, height=1, gamma=2.2))[0] == round(255 * (128 / 255) ** 2.2)
    assert convert(solid((1, 1), (10, 20, 30)), (1, 1), Calibration(width=1, height=1, order="GRB")) == bytes([20, 10, 30])
    assert curve(Calibration(brightness=0))[255] == 0 and curve(Calibration())[255] == 255


@pytest.mark.parametrize("bad", [dict(width=0), dict(brightness=1.5), dict(gamma=0), dict(order="XYZ"), dict(fps=0)])
def test_a_calibration_that_is_not_a_panel_is_refused(bad):
    with pytest.raises(ValueError):
        Calibration(**bad)


def test_settings_lay_over_the_manifest_and_refuse_what_they_do_not_know(tmp_path):
    file = tmp_path / "settings.json"
    assert settings.load(file=file)["panel"]["width"] == 64
    settings.save({"panel": {"width": 32, "order": "GRB"}}, file=file)
    settings.save({"stream": {"fps": 15}}, file=file)
    loaded = settings.load(file=file)
    assert (loaded["panel"]["width"], loaded["panel"]["order"], loaded["panel"]["height"], loaded["stream"]["fps"]) == (32, "GRB", 64, 15)
    for bad in ({"panel": {"width": 0}}, {"panel": {"colour": 1}}, {"mind": {"tools": True}}, {"panel": {"order": "XYZ"}}, {"stream": {"fps": True}}, []):
        with pytest.raises(ValueError):
            settings.save(bad, file=file)
    assert settings.load(file=file) == loaded
    file.write_text("not json")
    assert settings.load(file=file)["panel"]["width"] == 64


class Worker:
    ready, report, why = True, {}, ""
    def send(self, data): pass


def call(screen, path, body=None):
    request = urllib.request.Request(screen.url.rstrip("/") + path, data=None if body is None else json.dumps(body).encode(), method="GET" if body is None else "POST")
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings.save, "__defaults__", (tmp_path / "settings.json",))
    avatar = face.open_pack_body("orbs", width=32, height=32)
    screen = Screen(Worker(), {"name": "Orbs", "look": "orbs"}, avatar=avatar, settings=settings.load(file=tmp_path / "settings.json")).start()
    yield screen, avatar
    screen.stop(); avatar.close()


def test_the_avatar_route_says_who_is_on_stage_and_takes_commands(app):
    screen, avatar = app
    status, data = call(screen, "/avatar")
    assert status == 200 and (data["name"], data["look"], data["stream"]) == ("Orbs", "orbs", {"width": 32, "height": 32, "fps": 30})
    assert "working" in data["offers"]["emotions"] and data["state"]["emotion"] == "neutral"
    assert call(screen, "/avatar/control", {"op": "emotion", "value": "working"}) == (200, {"ok": True})
    assert call(screen, "/avatar")[1]["state"]["emotion"] == "working"
    assert call(screen, "/avatar/control", {"op": "emotion", "value": "nope"})[1]["ok"] is False


def test_the_hardware_stream_is_the_avatar_at_the_panels_size(app):
    screen, _avatar = app
    assert call(screen, "/settings", {"panel": {"width": 8, "height": 8, "order": "GRB"}})[0] == 200
    with urllib.request.urlopen(screen.url + "hardware/stream", timeout=10) as reader:
        for _ in range(60):
            w, h, _n = struct.unpack("<HHI", reader.read(8))
            pixels = reader.read(w * h * 3)
            if w and any(pixels):
                break
        else:
            pytest.fail("no picture on the hardware stream")
    assert (w, h, len(pixels)) == (8, 8, 192)


def test_settings_routes_refuse_what_they_do_not_know(app):
    screen, _ = app
    assert call(screen, "/settings")[1]["settings"]["panel"]["width"] == 64
    status, data = call(screen, "/settings", {"panel": {"brightness": 0.4}})
    assert status == 200 and data["settings"]["panel"]["brightness"] == 0.4 and "stream" in data["restart"]
    assert call(screen, "/settings", {"panel": {"brightness": 9}})[0] == 400
    assert call(screen, "/settings", {"mind": {"tools": True}})[0] == 400


def test_a_bundle_avatar_has_no_hardware_stream_and_says_why():
    screen = Screen(Worker(), {"name": "Mochi"}).start()
    try:
        status, data = call(screen, "/hardware/stream")
        assert status == 404 and "pack look" in data["error"]
        assert call(screen, "/avatar")[1]["stream"] is None
    finally:
        screen.stop()
