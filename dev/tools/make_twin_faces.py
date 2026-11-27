"""Generate Eric and Deborahbot 5000's static screen artwork.

    ./venv/bin/python dev/tools/make_twin_faces.py

The twins in *The Mitchells vs. the Machines* normally have an almost
empty black face screen with one small status lamp in its upper-left
corner.  When they try to look human, a red, childlike marker drawing is
shown on the glass.  The drawing is intentionally fixed: it is a picture
they display, not a conventional animated robot face.

The source remains here as geometry so the two character packs can be
regenerated at any resolution without checking in an opaque art workflow.
"""

from __future__ import annotations

import pathlib

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

W, H = 768, 480
SCALE = 3
INK = (255, 20, 52)
LIGHTS = {
    "neutral": (255, 24, 46),
    "red": (255, 24, 46),
    "blue": (35, 132, 255),
    "green": (46, 242, 120),
}


def _screen() -> Image.Image:
    """Black display glass, just visible enough not to read as transparency."""
    image = Image.new("RGB", (W * SCALE, H * SCALE), (1, 3, 7))
    draw = ImageDraw.Draw(image)
    for y in range(H * SCALE):
        edge = abs(y / (H * SCALE - 1) - 0.5) * 2
        value = round(7 * (1 - edge) ** 2)
        draw.line((0, y, W * SCALE, y), fill=(1, 3 + value // 2, 7 + value))
    return image


def _lit(mask: Image.Image, colour: tuple[int, int, int], *, glow: int,
         core: float = 1.0) -> Image.Image:
    """Turn a monochrome drawing into emissive coloured light."""
    bloom = mask.filter(ImageFilter.GaussianBlur(glow * SCALE))
    wide = mask.filter(ImageFilter.GaussianBlur(glow * SCALE * 2.4))
    image = Image.new("RGB", mask.size)
    image.paste(tuple(round(c * 0.26) for c in colour), mask=wide.point(
        lambda value: round(value * 0.52)))
    image.paste(tuple(round(c * 0.64) for c in colour), mask=bloom.point(
        lambda value: round(value * 0.72)))
    image.paste(tuple(min(255, round(c * core)) for c in colour), mask=mask)
    return image


def _composite_light(screen: Image.Image, mask: Image.Image,
                     colour: tuple[int, int, int], *, glow: int,
                     core: float = 1.0) -> None:
    light = _lit(mask, colour, glow=glow, core=core)
    screen.paste(ImageChops.lighter(screen, light))


def _status(screen: Image.Image, colour: tuple[int, int, int]) -> None:
    """The single small lamp visible while the face display is blank."""
    mask = Image.new("L", screen.size)
    draw = ImageDraw.Draw(mask)
    cx, cy = 96 * SCALE, 76 * SCALE
    r = 9 * SCALE
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    _composite_light(screen, mask, colour, glow=10, core=1.25)


def _stroke(draw: ImageDraw.ImageDraw, points: list[tuple[int, int]],
            width: int = 7) -> None:
    draw.line([(x * SCALE, y * SCALE) for x, y in points], fill=255,
              width=width * SCALE, joint="curve")


def _eric(mask: Image.Image) -> None:
    """Eric's naive, sparse smile: uneven eyes, crooked nose, one big grin."""
    draw = ImageDraw.Draw(mask)
    _stroke(draw, [(222, 159), (214, 151), (204, 153), (199, 165),
                   (203, 178), (214, 182), (224, 175), (226, 164),
                   (222, 159)], 6)
    _stroke(draw, [(516, 155), (507, 149), (497, 153), (493, 165),
                   (498, 175), (509, 178), (518, 170), (516, 155)], 7)
    draw.ellipse((207 * SCALE, 160 * SCALE, 217 * SCALE, 170 * SCALE),
                 fill=255)
    draw.ellipse((501 * SCALE, 157 * SCALE, 512 * SCALE, 169 * SCALE),
                 fill=255)
    _stroke(draw, [(367, 169), (359, 201), (344, 221), (354, 236),
                   (376, 239), (388, 228)], 7)
    _stroke(draw, [(211, 286), (238, 311), (278, 332), (326, 343),
                   (374, 345), (425, 337), (470, 317), (509, 288)], 8)
    _stroke(draw, [(214, 286), (207, 278), (204, 290)], 5)
    _stroke(draw, [(510, 288), (516, 278), (519, 293)], 5)


def _deborah(mask: Image.Image) -> None:
    """Deborahbot's more elaborate doodle, including lashes and lips."""
    draw = ImageDraw.Draw(mask)

    # Left and right eye rings are deliberately mismatched and wobbly.
    _stroke(draw, [(184, 156), (199, 137), (225, 134), (245, 148),
                   (248, 170), (235, 188), (207, 191), (187, 177),
                   (184, 156)], 7)
    _stroke(draw, [(200, 159), (208, 149), (224, 149), (233, 159),
                   (230, 174), (216, 179), (202, 171), (200, 159)], 6)
    draw.ellipse((211 * SCALE, 156 * SCALE, 224 * SCALE, 171 * SCALE),
                 fill=255)
    _stroke(draw, [(481, 151), (496, 136), (520, 139), (538, 157),
                   (535, 177), (516, 190), (493, 185), (479, 169),
                   (481, 151)], 7)
    _stroke(draw, [(495, 158), (504, 149), (518, 151), (526, 162),
                   (521, 176), (507, 179), (497, 171), (495, 158)], 6)
    draw.ellipse((505 * SCALE, 156 * SCALE, 519 * SCALE, 171 * SCALE),
                 fill=255)

    for points in (
        [(187, 144), (171, 130)], [(201, 137), (193, 116)],
        [(219, 133), (219, 110)], [(237, 139), (247, 118)],
        [(484, 141), (471, 123)], [(500, 136), (495, 114)],
        [(519, 137), (525, 115)], [(535, 146), (549, 130)],
    ):
        _stroke(draw, points, 5)

    _stroke(draw, [(359, 165), (349, 189), (355, 205), (340, 224),
                   (347, 240), (373, 242), (391, 230), (383, 217)], 7)
    _stroke(draw, [(245, 286), (275, 270), (312, 277), (349, 269),
                   (387, 280), (424, 270), (470, 287), (445, 311),
                   (407, 335), (360, 342), (313, 333), (272, 314),
                   (245, 286)], 8)
    _stroke(draw, [(258, 288), (304, 297), (351, 290), (402, 299),
                   (455, 288)], 5)
    _stroke(draw, [(277, 314), (318, 308), (362, 317), (408, 309),
                   (444, 307)], 5)


def _face(style: str) -> Image.Image:
    screen = _screen()
    mask = Image.new("L", screen.size)
    (_eric if style == "eric" else _deborah)(mask)
    _composite_light(screen, mask, INK, glow=5, core=1.1)
    return screen


def _downsample(image: Image.Image) -> Image.Image:
    return image.resize((W, H), Image.Resampling.LANCZOS)


def _card(face: Image.Image) -> Image.Image:
    card = Image.new("RGB", (256, 256), (0, 1, 3))
    fitted = ImageOps.contain(face, (256, 256), Image.Resampling.LANCZOS)
    card.paste(fitted, ((256 - fitted.width) // 2, (256 - fitted.height) // 2))
    return card


def main() -> int:
    root = pathlib.Path(__file__).resolve().parents[2] / "characters"
    for folder, style in (("Eric", "eric"),
                          ("Deborahbot 5000", "deborah")):
        pack = root / folder
        out = pack / "assets" / "faces"
        out.mkdir(parents=True, exist_ok=True)

        for name, colour in LIGHTS.items():
            screen = _screen()
            _status(screen, colour)
            _downsample(screen).save(out / f"{name}.png", optimize=True)
        _downsample(_screen()).save(out / "off.png", optimize=True)

        face = _downsample(_face(style))
        face.save(out / "drawn.png", optimize=True)
        _card(face).save(pack / "card.png", optimize=True)
        print(f"  {folder:18} blank RGB lamps + drawn face -> "
              f"{out.relative_to(root.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
