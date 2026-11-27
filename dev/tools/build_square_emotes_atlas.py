#!/usr/bin/env python3
"""Build enlarged square Emotes snapshots and authored transition strips.

Each original 128x128 sprite is center-cropped to 88x88 first, enlarged back
to 128x128 with nearest-neighbour sampling, and only then has its edge-connected
gray backdrop filled yellow. This preserves every original expression pixel
while giving the useful face roughly 45% more effective display resolution.

The active snapshot remains a 9x2 sheet. Eight separate 6x1 transition strips
move from the same neutral/closed idle frame to each non-idle emotion using
discrete constructed keyframes rather than fades.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
ASSET_DIR = ROOT / "characters/Sprite Emotes/assets"
DEFAULT_SOURCE = ASSET_DIR / "emotes.png"
DEFAULT_OUTPUT = ASSET_DIR / "emotes-square-cropped.png"

COLS = 9
ROWS = 2
CELL = 128
CROP_INSET = 20
FACE_YELLOW = np.array((236, 233, 16, 255), dtype=np.uint8)
BORDER_COLOR = np.array((30, 27, 10, 255), dtype=np.uint8)
BORDER_WIDTH = 2
TRANSITION_EXPRESSIONS = (
    "love",
    "shocked",
    "angry",
    "nervous",
    "frustrated",
    "crying",
    "happy",
    "unamused",
)
TRANSITION_FRAMES = 6


def _edge_background_mask(pixels: np.ndarray) -> np.ndarray:
    """Find only mid-gray pixels connected to an edge of the cropped sprite."""

    rgb = pixels[..., :3].astype(np.int16)
    high = rgb.max(axis=2)
    low = rgb.min(axis=2)
    candidate = ((high - low) <= 32) & (high >= 50) & (high <= 248)
    background = np.zeros((CELL, CELL), dtype=bool)
    stack: list[tuple[int, int]] = []

    for x in range(CELL):
        for y in (0, CELL - 1):
            if candidate[y, x] and not background[y, x]:
                background[y, x] = True
                stack.append((y, x))
    for y in range(CELL):
        for x in (0, CELL - 1):
            if candidate[y, x] and not background[y, x]:
                background[y, x] = True
                stack.append((y, x))

    while stack:
        y, x = stack.pop()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            next_y, next_x = y + dy, x + dx
            if (
                0 <= next_y < CELL
                and 0 <= next_x < CELL
                and candidate[next_y, next_x]
                and not background[next_y, next_x]
            ):
                background[next_y, next_x] = True
                stack.append((next_y, next_x))
    return background


def _expand_cell(source: Image.Image) -> Image.Image:
    crop = source.convert("RGBA").crop(
        (CROP_INSET, CROP_INSET, CELL - CROP_INSET, CELL - CROP_INSET)
    )
    enlarged = crop.resize((CELL, CELL), Image.Resampling.NEAREST)
    pixels = np.asarray(enlarged, dtype=np.uint8).copy()
    pixels[_edge_background_mask(pixels)] = FACE_YELLOW

    pixels[:BORDER_WIDTH, :] = BORDER_COLOR
    pixels[-BORDER_WIDTH:, :] = BORDER_COLOR
    pixels[:, :BORDER_WIDTH] = BORDER_COLOR
    pixels[:, -BORDER_WIDTH:] = BORDER_COLOR
    return Image.fromarray(pixels)


def rebuild(source: Image.Image) -> Image.Image:
    expected = (COLS * CELL, ROWS * CELL)
    if source.size != expected:
        raise ValueError(f"Expected reference atlas {expected}, got {source.size}")

    source = source.convert("RGBA")
    output = Image.new("RGBA", expected)
    for row in range(ROWS):
        for col in range(COLS):
            bounds = (
                col * CELL,
                row * CELL,
                (col + 1) * CELL,
                (row + 1) * CELL,
            )
            output.paste(_expand_cell(source.crop(bounds)), bounds[:2])
    return output


def _feature_masks(image: Image.Image, emotion: str) -> tuple[np.ndarray, ...]:
    """Split exact source pixels into eyes, mouth, and staged effects."""

    pixels = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    rgb = pixels[..., :3].astype(np.int16)
    red, green, blue = (rgb[..., channel] for channel in range(3))
    high = rgb.max(axis=2)
    low = rgb.min(axis=2)
    saturation = high - low
    yy, xx = np.ogrid[:CELL, :CELL]

    yellow_family = (
        (red > 115)
        & (green > 85)
        & (blue < 105)
        & ((red - green) < 120)
    )
    vivid = (saturation > 42) & ~yellow_family
    white = low > 242
    dark = high < 120

    eye_zone = (yy >= 24) & (yy <= 74) & (xx >= 14) & (xx <= 114)
    mouth_zone = (yy >= 60) & (yy <= 116) & (xx >= 18) & (xx <= 110)
    detail = vivid | white | (dark & (eye_zone | mouth_zone))

    cool = (blue > 120) & (((blue - red) > 45) | ((green - red) > 45))
    purple = (red > 85) & (blue > 65) & (green < 90)
    outside_main_eyes = (xx < 18) | (xx > 110) | (yy < 24)

    if emotion in {"crying", "nervous", "unamused"}:
        effects = detail & cool
    elif emotion == "frustrated":
        effects = detail & purple
    elif emotion in {"happy", "shocked", "angry"}:
        effects = detail & white & outside_main_eyes
    else:
        effects = np.zeros((CELL, CELL), dtype=bool)

    primary = detail & ~effects
    eyes = primary & eye_zone
    mouth = primary & mouth_zone
    return detail, eyes, mouth, effects


def _paste_mask(base: Image.Image, source: Image.Image, mask: np.ndarray) -> None:
    base.paste(source, (0, 0), Image.fromarray((mask * 255).astype(np.uint8)))


def _scaled_feature(
    source: Image.Image, mask: np.ndarray, scale: float
) -> tuple[Image.Image, np.ndarray]:
    points = np.argwhere(mask)
    if not len(points):
        return source, mask
    y0, x0 = points.min(axis=0)
    y1, x1 = points.max(axis=0) + 1
    layer = source.crop((int(x0), int(y0), int(x1), int(y1)))
    layer_mask = Image.fromarray((mask[y0:y1, x0:x1] * 255).astype(np.uint8))
    width = max(1, round(layer.width * scale))
    height = max(1, round(layer.height * scale))
    layer = layer.resize((width, height), Image.Resampling.NEAREST)
    layer_mask = layer_mask.resize((width, height), Image.Resampling.NEAREST)

    canvas = Image.new("RGBA", (CELL, CELL))
    canvas_mask = Image.new("L", (CELL, CELL))
    left = int((x0 + x1 - width) // 2)
    top = int((y0 + y1 - height) // 2)
    canvas.paste(layer, (left, top), layer_mask)
    canvas_mask.paste(layer_mask, (left, top))
    return canvas, np.asarray(canvas_mask) > 0


def _effect_progress(mask: np.ndarray, progress: float) -> np.ndarray:
    points = np.argwhere(mask)
    if not len(points) or progress >= 1.0:
        return mask.copy()
    y0 = int(points[:, 0].min())
    y1 = int(points[:, 0].max())
    cutoff = y0 + round((y1 - y0 + 1) * progress)
    yy = np.arange(CELL)[:, None]
    return mask & (yy < cutoff)


def transition_strip(snapshot: Image.Image, emotion: str, column: int) -> Image.Image:
    """Construct six non-faded motion beats from idle into one emotion."""

    idle_bounds = ((COLS - 1) * CELL, CELL, COLS * CELL, ROWS * CELL)
    target_bounds = (column * CELL, CELL, (column + 1) * CELL, ROWS * CELL)
    idle = snapshot.crop(idle_bounds).convert("RGBA")
    target = snapshot.crop(target_bounds).convert("RGBA")

    idle_detail, _idle_eyes, idle_mouth, _idle_effects = _feature_masks(
        idle, "neutral"
    )
    _target_detail, target_eyes, target_mouth, target_effects = _feature_masks(
        target, emotion
    )

    base = idle.copy()
    base_pixels = np.asarray(base, dtype=np.uint8).copy()
    base_pixels[idle_detail] = FACE_YELLOW
    base = Image.fromarray(base_pixels)

    frames = [idle]

    anticipation = base.copy()
    small_eyes, small_eye_mask = _scaled_feature(target, target_eyes, 0.62)
    _paste_mask(anticipation, small_eyes, small_eye_mask)
    _paste_mask(anticipation, idle, idle_mouth)
    frames.append(anticipation)

    eyes_set = base.copy()
    _paste_mask(eyes_set, target, target_eyes)
    _paste_mask(eyes_set, idle, idle_mouth)
    frames.append(eyes_set)

    motion_begins = base.copy()
    _paste_mask(motion_begins, target, target_eyes)
    small_mouth, small_mouth_mask = _scaled_feature(target, target_mouth, 0.58)
    _paste_mask(motion_begins, small_mouth, small_mouth_mask)
    _paste_mask(
        motion_begins, target, _effect_progress(target_effects, 0.22)
    )
    frames.append(motion_begins)

    nearly_there = base.copy()
    _paste_mask(nearly_there, target, target_eyes)
    _paste_mask(nearly_there, target, target_mouth)
    _paste_mask(nearly_there, target, _effect_progress(target_effects, 0.58))
    frames.append(nearly_there)

    frames.append(target)

    output = Image.new("RGBA", (TRANSITION_FRAMES * CELL, CELL))
    for index, frame in enumerate(frames):
        output.paste(frame, (index * CELL, 0))
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--transition-dir",
        type=Path,
        default=ASSET_DIR,
        help="directory for the eight independent 6x1 transition strips",
    )
    args = parser.parse_args()

    snapshot = rebuild(Image.open(args.source))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    snapshot.save(args.output)
    print(f"wrote {args.output} ({snapshot.width}x{snapshot.height}, {snapshot.mode})")

    args.transition_dir.mkdir(parents=True, exist_ok=True)
    for column, emotion in enumerate(TRANSITION_EXPRESSIONS):
        output = args.transition_dir / f"emotes-transition-{emotion}.png"
        transition_strip(snapshot, emotion, column).save(output)
        print(f"wrote {output} (idle -> {emotion}, {TRANSITION_FRAMES} frames)")


if __name__ == "__main__":
    main()
