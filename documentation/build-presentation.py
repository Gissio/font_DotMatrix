#!/usr/bin/env python3
# The presentation image of DotMatrix, DotMatrix-Presentation.jpg: a macro
# photograph of a screen. The word DotMatrix glows in amber on a dark editor,
# above a few lines of Rust in DotMatrix Code, with syntax colors and the
# ligatures for -> and =>. The screen is tilted and in perspective, the focus
# falls on the word, and the code below it is out of focus.
#
# The glyphs are the real glyphs of the fonts, read from the .ttf files and
# shaped with the ligatures of DotMatrix Code (as build-screens.py shapes
# them); the camera is the camera of the printout in build-specimen.py.
#
# It is rendered in HDR: the light the screen emits (an LCD, every pixel three
# stripes of red, green and blue in a black matrix), the perspective, the depth
# of field, the glare of the lens, the reflection of a window on the glass and
# the vignetting are all computed on scene-linear light, in floats, nothing
# clipped. The sensor integrates that light over its pixels, and only then is
# the picture tone mapped, with ACES, to display values. No step before the
# tone map clips or quantizes the light, so none can make bands, contour steps
# around the glow, or a line along the plane of focus.
#
# The fonts must be built (fonts/ttf) before the image is.
#
# (C) 2024-2026 Gissio
#
# License: MIT

import argparse
import importlib.util
import math
from pathlib import Path

import numpy as np
from PIL import Image

ROOT_PATH = Path(__file__).resolve().parent.parent
FONTS_PATH = ROOT_PATH / "fonts" / "ttf"
OUT_PATH = Path(__file__).resolve().parent

JPG_QUALITY = 95


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


specimen = load("specimen", OUT_PATH / "build-specimen.py")
screens = load("screens", OUT_PATH / "build-screens.py")


# =============================================================================
# The scene
# =============================================================================

WORD = "DotMatrix"
WORD_FONT = "DotMatrixMonoSemiExpanded-Regular.ttf"
CODE_FONT = "DotMatrixCodeCondensed-Regular.ttf"
CODE = [
    "fn pitch(mode: Mode) -> u8 {",
    "    match mode { Mode::Elite => 12, Mode::Pica => 10 }",
    "}",
]
CURRENT = 1                    # the line of the cursor, of CODE
SPAN = 0.58                    # the word spans this much of the width
PIXELS_PER_DOT = 2.6           # screen pixels across a dot of the code
CODE_SCALE = 0.62              # the code, against the size of the word

# The theme of build-screens.py, with a slightly darker editor
THEME = dict(screens.THEME, editor="#16191e", current="#1e2128")

# The camera: build-specimen.py's, closer and steeper than for the printout
specimen.MACRO_WORD = (0.42, 0.2365)        # where the word falls in the picture
specimen.MACRO_PITCH = 13
specimen.MACRO_YAW = 3
specimen.MACRO_RENDER = (5632, 4096)
specimen.MACRO_DISTANCE_MM = 110
specimen.MACRO_F_NUMBER = 8

# The light
EXPOSURE = 2.8                 # the scene-linear light, before the tone map
GLOW = 0.09                    # the glare of the lens, near
HALO = 0.04                    # and wide
REFLECTION = 0.012             # a window, reflected on the glass
VIGNETTE = 0.30
SEED = 2027


def rgb(value):
    return np.array(screens.rgb(value), np.float32) / 255


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


# =============================================================================
# The screen
# =============================================================================

def layout(fonts_path):
    """The dots, as (x, y, radius, color), in render pixels, the word centered
    as build-specimen.py centers it; the pixels per mm; the left of the word;
    the code lines, as (baseline, cell, text); the units per font unit of the
    code."""
    W, H = specimen.MACRO_RENDER
    word_face = screens.Face(fonts_path / WORD_FONT)
    code_face = screens.Face(fonts_path / CODE_FONT)
    word_units = sum(word_face.advances[word_face.cmap[ord(c)]] for c in WORD)
    unit = SPAN * specimen.MACRO_OUTPUT[0] / word_units
    radius = word_face.radius * unit
    pitch = specimen.MACRO_LINE_ROWS * 204 * unit

    dots, word_dots = [], []
    pen = 0
    for name in word_face.shape(WORD, ()):
        for dx, dy in word_face.dots(name):
            d = (pen + dx * unit, -dy * unit, radius, rgb(THEME["amber"]))
            dots.append(d)
            word_dots.append(d)
        pen += word_face.advances[name] * unit

    # The code, after an empty line, syntax colored and shaped with ligatures
    lines = []
    code_unit = unit * CODE_SCALE
    code_pitch = pitch * CODE_SCALE
    for index, line in enumerate(CODE):
        baseline = pitch + (index + 1.3) * code_pitch
        runs = screens.highlight(line)
        text = "".join(t for t, _, _ in runs)
        colors = [c for t, c, _ in runs for _ in t]
        pen = 0
        for name, color in zip(code_face.shape(text), colors):
            if name is None:
                name = ".notdef"
            for dx, dy in code_face.dots(name):
                dots.append((pen + dx * code_unit, baseline - dy * code_unit, radius * CODE_SCALE, rgb(color)))
            pen += code_face.advances.get(name, code_face.advance) * code_unit
        lines.append((baseline, code_face.advance * code_unit, line))

    left = min(x - r for x, _, r, _ in word_dots)
    right = max(x + r for x, _, r, _ in word_dots)
    top = min(y - r for _, y, r, _ in word_dots)
    bottom = max(y + r for _, y, r, _ in word_dots)
    sx = W / 2 - (left + right) / 2
    sy = H / 2 - (top + bottom) / 2
    dots = [(x + sx, y + sy, r, c) for x, y, r, c in dots]
    lines = [(b + sy, cell, text) for b, cell, text in lines]
    mm = 2 * radius / specimen.DOT_MM
    return dots, mm, sx, lines, code_unit


def framebuffer(dots, lines, sx, unit, pixel):
    """The screen at the resolution of its pixels: the editor background, the
    current line, the cursor, and the dots, antialiased as a renderer would.
    In sRGB values, as an application draws them."""
    W, H = specimen.MACRO_RENDER
    fw, fh = int(W / pixel) + 2, int(H / pixel) + 2
    fb = np.zeros((fh, fw, 3), np.float32) + rgb(THEME["editor"])

    # The current line, and the cursor at its end
    baseline, cell, text = lines[CURRENT]
    line_top = baseline - 1836 * unit
    line_bottom = baseline + 612 * unit
    fb[int(line_top / pixel) : int(line_bottom / pixel)] = rgb(THEME["current"])
    x = sx + len(text) * cell
    fb[int(line_top / pixel) + 1 : int(line_bottom / pixel) - 1, int(x / pixel) : int(x / pixel) + 2] = rgb(THEME["amber"])

    # The dots, at 4x4 samples per pixel for coverage
    samples = 4
    for x, y, r, color in dots:
        x0, x1 = int((x - r) / pixel) - 1, int((x + r) / pixel) + 2
        y0, y1 = int((y - r) / pixel) - 1, int((y + r) / pixel) + 2
        if x0 < 0 or y0 < 0 or x1 >= fw or y1 >= fh:
            continue
        ys, xs = np.mgrid[y0 * samples : y1 * samples, x0 * samples : x1 * samples].astype(np.float32)
        px = (xs + 0.5) / samples * pixel
        py = (ys + 0.5) / samples * pixel
        inside = ((px - x) ** 2 + (py - y) ** 2 <= r * r).astype(np.float32)
        cover = inside.reshape(y1 - y0, samples, x1 - x0, samples).mean(axis=(1, 3))[..., None]
        patch = fb[y0:y1, x0:x1]
        fb[y0:y1, x0:x1] = patch * (1 - cover) + color * cover

    return fb


def panel(fb, pixel):
    """The light the LCD emits, scene-linear, at render resolution: every
    pixel three vertical stripes, red, green and blue, in a black matrix."""
    W, H = specimen.MACRO_RENDER
    linear = srgb_to_linear(np.clip(fb, 0, 1)).astype(np.float32)
    ys = (np.arange(H) / pixel).astype(int)
    xs = (np.arange(W) / pixel).astype(int)
    image = linear[ys][:, xs]
    u = (np.arange(W) / pixel) % 1.0
    v = (np.arange(H) / pixel) % 1.0
    mask = np.zeros((W, 3), np.float32)
    for channel in range(3):
        d = np.abs(u - (channel + 0.5) / 3)
        mask[:, channel] = np.clip((0.15 - d) / 0.05 + 0.5, 0, 1)
    rows = np.clip((0.46 - np.abs(v - 0.5)) / 0.05 + 0.5, 0, 1)[:, None, None]
    return image * mask[None, :, :] * rows * 3.0


# =============================================================================
# The camera, on light
# =============================================================================

def box_blur(channel, radius, axis):
    """A box blur of a float channel along an axis, the edges extended; summed
    in float64, so that the dark values keep their precision."""
    if radius < 1:
        return channel
    length = channel.shape[axis]
    pad = [(0, 0)] * channel.ndim
    pad[axis] = (radius + 1, radius)
    total = np.cumsum(np.pad(channel, pad, mode="edge"), axis=axis, dtype=np.float64)
    ahead = np.take(total, np.arange(2 * radius + 1, 2 * radius + 1 + length), axis=axis)
    behind = np.take(total, np.arange(length), axis=axis)
    return ((ahead - behind) / (2 * radius + 1)).astype(np.float32)


def gaussian(channel, sigma):
    """A gaussian blur of a float channel: three box blurs of the widths that
    match its variance."""
    n = 3
    ideal = math.sqrt(12 * sigma * sigma / n + 1)
    low = int(ideal) - (1 - int(ideal) % 2)
    high = low + 2
    m = round((12 * sigma * sigma - n * low * low - 4 * n * low - 3 * n) / (-4 * low - 4))
    for width in [low if i < m else high for i in range(n)]:
        for axis in (0, 1):
            channel = box_blur(channel, (width - 1) // 2, axis)
    return channel


def blur(image, sigma):
    """A gaussian blur of a float image, per channel; a wide one on a smaller
    copy (the light is smooth at that scale, so nothing is lost)."""
    if sigma <= 0:
        return image
    height, width, _ = image.shape
    factor = max(1, int(sigma // 6))
    out = []
    for c in range(3):
        channel = np.ascontiguousarray(image[..., c])
        if factor == 1:
            out.append(gaussian(channel, sigma))
            continue
        small = Image.fromarray(channel).resize((width // factor, height // factor), Image.BOX)
        small = gaussian(np.asarray(small, np.float32), sigma / factor)
        out.append(np.asarray(Image.fromarray(small).resize((width, height), Image.BICUBIC), np.float32))
    return np.clip(np.stack(out, axis=2), 0, None)


def depth_of_field(image, radius):
    """The depth of field of build-specimen.py, on light: blend between a
    stack of blurs by the blur radius of every pixel."""
    levels = [0, 2.5, 5, 8.5, 12, 16, specimen.MACRO_MAX_BLUR]
    stack = [blur(image, level) for level in levels]
    output = np.zeros_like(image)
    for low, high, a, b in zip(levels, levels[1:], stack, stack[1:]):
        weight = np.clip((radius - low) / (high - low), 0, 1)[..., None]
        inside = ((radius >= low) & (radius <= high))[..., None]
        output = np.where(inside, a * (1 - weight) + b * weight, output)
    return output


def lens(image, radius):
    """Depth of field, glare, chromatic aberration, a reflection on the glass
    and vignetting."""
    height, width, _ = image.shape
    image = depth_of_field(image, radius)

    # Glare: a little of all the light spreads, near and wide
    image = (1 - GLOW - HALO) * image + GLOW * blur(image, 24) + HALO * blur(image, 100)

    # Chromatic aberration: the red image is a little larger
    margin = 0.0006
    red = Image.fromarray(np.ascontiguousarray(image[..., 0])).resize(
        (width, height), Image.BICUBIC,
        box=(width * margin, height * margin, width * (1 - margin), height * (1 - margin)),
    )
    image[..., 0] = np.asarray(red, np.float32)
    image = np.clip(image, 0, None)

    # A soft reflection of a window on the glass, from the top right
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float32)
    window = np.exp(-(((xs / width - 0.85) / 0.35) ** 2 + ((ys / height - 0.05) / 0.30) ** 2))
    image += (REFLECTION * window)[..., None] * np.array([0.85, 0.92, 1.0], np.float32)

    # Vignetting
    r = np.hypot((xs / width - 0.5) * 2, (ys / height - 0.5) * 2) / math.sqrt(2)
    image *= (1 - VIGNETTE * r**2)[..., None]
    return image


def sensor(image, size, rng):
    """The sensor integrates the light over its pixels (an area average, on
    light), with shot noise."""
    out = np.stack([
        np.asarray(Image.fromarray(np.ascontiguousarray(image[..., c])).resize(size, Image.BOX), np.float32)
        for c in range(3)
    ], axis=2)
    noise = rng.standard_normal(out.shape).astype(np.float32)
    return np.clip(out + noise * np.sqrt(out * 0.00004 + 0.0000004), 0, None)


# ACES, the fit of Stephen Hill: sRGB primaries in and out, the RRT and the ODT
ACES_IN = np.array([[0.59719, 0.35458, 0.04823],
                    [0.07600, 0.90834, 0.01566],
                    [0.02840, 0.13383, 0.83777]], np.float32)
ACES_OUT = np.array([[1.60475, -0.53108, -0.07367],
                     [-0.10208, 1.10813, -0.00605],
                     [-0.00327, -0.07276, 1.07602]], np.float32)


def aces(image):
    v = image @ ACES_IN.T
    v = (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.4329510) + 0.238081)
    return np.clip(v @ ACES_OUT.T, 0, 1)


def build_presentation(fonts_path, size, out_path):
    rng = np.random.default_rng(SEED)
    dots, mm, sx, lines, unit = layout(fonts_path)
    pixel = 2 * dots[-1][2] / PIXELS_PER_DOT
    image = panel(framebuffer(dots, lines, sx, unit, pixel), pixel)
    image, radius = specimen.photograph(image, mm)
    image = lens(np.clip(image, 0, None), radius)
    image = sensor(image, size, rng)
    display = linear_to_srgb(aces(image * EXPOSURE))

    # Dithered to 8 bits, so that not even the quantization makes bands
    display = display * 255 + rng.uniform(-0.5, 0.5, display.shape) + rng.uniform(-0.5, 0.5, display.shape)
    picture = Image.fromarray(np.clip(np.round(display), 0, 255).astype(np.uint8))

    out_path.mkdir(parents=True, exist_ok=True)
    name = "DotMatrix-Presentation.jpg"
    picture.save(out_path / name, optimize=True, quality=JPG_QUALITY, subsampling=0)
    print(name)


def main():
    parser = argparse.ArgumentParser(
        description="Builds the presentation image of DotMatrix: a macro photograph of a screen."
    )
    parser.add_argument("--fonts", type=Path, default=FONTS_PATH,
                        help="the folder of the static .ttf fonts")
    parser.add_argument("--output", type=Path, default=OUT_PATH,
                        help="the folder of the image")
    parser.add_argument("--width", type=int, default=1920,
                        help="the width of the image; it is rendered at 3840")
    args = parser.parse_args()

    build_presentation(
        args.fonts,
        (args.width, args.width * specimen.MACRO_OUTPUT[1] // specimen.MACRO_OUTPUT[0]),
        args.output,
    )


if __name__ == "__main__":
    main()
