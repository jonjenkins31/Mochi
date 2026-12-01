"""A stream frame made ready for a real panel: the hardware's side of the universal stream.

    convert(rgb, (512, 512), Calibration(width=64, height=64, brightness=0.6, gamma=2.2, order="GRB"))  ->  64 x 64 x 3 bytes

The engine gives every reader the same picture. What a panel needs is the panel's business, and it lives here, in
the app that owns the hardware: its size and shape, how bright it may run, its gamma, and the order its LEDs take
their colours in. These are knobs, not constants: a real panel is never quite the one on paper.
"""
from dataclasses import dataclass

from PIL import Image

ORDERS = ("RGB", "GRB", "BGR", "RBG", "GBR", "BRG")


@dataclass(frozen=True)
class Calibration:
    width: int = 64
    height: int = 64
    fps: int = 30
    brightness: float = 1.0          # 0..1, applied after gamma: a panel at full white draws its full current
    gamma: float = 1.0               # above 1 darkens the mid-tones, as LEDs need (they are brighter than a screen at the same value)
    order: str = "RGB"               # the order the panel's driver wants the three colours in

    def __post_init__(self):
        if self.order not in ORDERS or not (0 < self.width <= 1024 and 0 < self.height <= 1024 and 0 <= self.brightness <= 1 and 0.5 <= self.gamma <= 4 and 0 < self.fps <= 60):
            raise ValueError(f"Not a panel calibration: {self}")


def curve(cal):
    """The 256 output levels for one colour: gamma, then brightness."""
    return bytes(round(255 * cal.brightness * (level / 255) ** cal.gamma) for level in range(256))


def convert(rgb, size, cal):
    """One frame (rgb bytes at size = (width, height)) as the panel's own bytes: letterboxed into its shape, averaged
    down (not point-sampled: a small panel shows every skipped pixel), levelled, and in its colour order."""
    image = Image.frombytes("RGB", size, rgb)
    scale = min(cal.width / size[0], cal.height / size[1])
    fitted = image.resize((max(1, round(size[0] * scale)), max(1, round(size[1] * scale))), Image.BOX)
    panel = Image.new("RGB", (cal.width, cal.height))
    panel.paste(fitted, ((cal.width - fitted.width) // 2, (cal.height - fitted.height) // 2))
    panel = panel.point(curve(cal) * 3)
    if cal.order != "RGB":
        bands = dict(zip("RGB", panel.split()))
        panel = Image.merge("RGB", [bands[c] for c in cal.order])
    return panel.tobytes()
