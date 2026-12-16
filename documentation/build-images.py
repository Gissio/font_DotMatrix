#!/usr/bin/env python3
# The images of DotMatrix: the screens, the specimens and the photographs of the
# documentation.
#
# The screens show the fonts where most code is read today:
#
#   DotMatrix-Code.png           an editor in DotMatrix Code, with its ligatures
#   DotMatrix-Ligatures.png      the ligatures of DotMatrix Code, off and on
#   DotMatrix-Legibility.png     the characters a programmer must tell apart
#   DotMatrix-Terminal.png       a terminal in DotMatrix Mono: box drawing,
#                                blocks, Braille and Powerline
#
# The specimens are printouts on continuous form paper, as the Epson FX-80 would
# have printed them: greenbar paper with tractor holes, struck in the print mode
# the page is about:
#
#   DotMatrix-Sample1.jpg        DotMatrix Mono, in its six widths
#   DotMatrix-Sample2.jpg        DotMatrix Sans (the proportional mode)
#   DotMatrix-Sample3.jpg        the character set
#
# The photographs are macro photographs, at an angle: the paper or the screen is
# tilted and in perspective, the focus falls on the word DotMatrix, and the lines
# below it are out of focus:
#
#   DotMatrix-Printout.jpg       a printout on greenbar paper
#   DotMatrix-Presentation.jpg   a screen, with a few lines of Rust
#
# The glyphs are the real glyphs of the fonts: every glyph is a composite of one
# round element glyph, so the position of every dot (its jitter, and the second
# strike of the double-strike styles) is read from the fonts. The ligatures are
# shaped as the calt feature of DotMatrix Code shapes them, by the rules bdf2ufo
# builds the feature from (scripts/bdf2ufo/calt.py); small caps and the slashed
# zero by the smcp, c2sc and zero features of the fonts.
#
# The fonts must be built first: the static .ttf fonts (fonts/ttf), or the UFO
# masters of a build (FONT-STYLE/FONT.ufo in the folder given with --fonts).
#
# (C) 2024-2026 Gissio
#
# License: MIT

import argparse
import importlib.util
import math
import random
import re
import sys
import types
import unicodedata
from functools import cache, cached_property
from pathlib import Path
from typing import Callable, NamedTuple

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT_PATH = Path(__file__).resolve().parent.parent
FONTS_PATH = ROOT_PATH / "fonts" / "ttf"
OUT_PATH = Path(__file__).resolve().parent
BDF2UFO_PATH = ROOT_PATH / "scripts" / "bdf2ufo"

JPG_QUALITY = 95
FRAME = (1920, 1080)  # the screens and the specimens: 16:9, as the photographs


# =============================================================================
# The fonts
# =============================================================================

UNITS_PER_EM = 2048
ROW_UNITS = 204  # A print row, 1/72 inch at 10 pt
LINE_TOP = 1836  # The line of the fonts: 12 rows
LINE_BOTTOM = -612
LINE_HEIGHT = (LINE_TOP - LINE_BOTTOM) / UNITS_PER_EM


@cache
def load_calt():
    """The CaltRules class of bdf2ufo, without importing bdf2ufo, which needs
    the build packages: calt.py needs only data.py."""
    package = types.ModuleType("_bdf2ufo")
    package.__path__ = [str(BDF2UFO_PATH)]
    sys.modules["_bdf2ufo"] = package
    for module in ("data", "calt"):
        spec = importlib.util.spec_from_file_location(f"_bdf2ufo.{module}", BDF2UFO_PATH / f"{module}.py")
        loaded = importlib.util.module_from_spec(spec)
        sys.modules[f"_bdf2ufo.{module}"] = loaded
        spec.loader.exec_module(loaded)

    return sys.modules["_bdf2ufo.calt"].CaltRules


class Face:
    """A font: the dots and advances of its glyphs, and its features.

    The class of each kind of font file sets cmap, advances, and the radius and
    the center of the element glyph, and gives the components of a glyph and the
    single substitutions of the smcp, c2sc and zero features.
    """

    def __init__(self):
        self.advance = self.advances[self.cmap[ord("0")]]
        self._dots = {"_": [self.center]}

    @cached_property
    def calt(self):
        """The rules of the ligatures, None for a font without them."""
        unencoded = [n for n in self.advances if n.endswith((".liga", ".seq", ".num"))]
        if not unencoded:
            return None

        return load_calt()(unencoded, {name: chr(code) for code, name in self.cmap.items()})

    def dots(self, name):
        """The centers of the dots of a glyph, in font units."""
        if name not in self._dots:
            self._dots[name] = [
                (x + dx, y + dy) for base, x, y in self.components(name) for dx, dy in self.dots(base)
            ]

        return self._dots[name]

    def shape(self, text, features=()):
        """The glyph names of a text, one for each character (.notdef for a
        character the font lacks)."""
        if "calt" in features and self.calt:
            shaped = self.calt.shape(text)
        else:
            shaped = [None] * len(text)

        names = []
        for character, name in zip(text, shaped):
            if name is None:
                name = self.cmap.get(ord(character), ".notdef")
                for tag in ("c2sc", "smcp", "zero"):
                    if tag in features and name in self.single.get(tag, {}):
                        name = self.single[tag][name]
                        break
            names.append(name)

        return names

    def glyph_advance(self, name):
        return self.advances.get(name, self.advance)

    def width(self, text, size):
        """The width of a text, size being the size of the em."""
        return sum(self.glyph_advance(name) for name in self.shape(text)) * size / UNITS_PER_EM

    def text_dots(self, text, features=()):
        """The dots of a text, as (index of the character, x, y) in font units:
        x from the start of the text, y up from the baseline."""
        pen = 0
        for index, name in enumerate(self.shape(text, features)):
            for x, y in self.dots(name):
                yield index, pen + x, y
            pen += self.glyph_advance(name)


class TTFFace(Face):
    """A static .ttf font."""

    def __init__(self, path):
        from fontTools.ttLib import TTFont

        self.font = TTFont(path)
        self.glyf = self.font["glyf"]
        self.cmap = self.font.getBestCmap()
        self.advances = {name: advance for name, (advance, _) in self.font["hmtx"].metrics.items()}
        element = self.glyf["_"]
        self.radius = (element.xMax - element.xMin) / 2
        self.center = ((element.xMin + element.xMax) / 2, (element.yMin + element.yMax) / 2)
        super().__init__()

    def components(self, name):
        glyph = self.glyf[name]
        return [(c.glyphName, c.x, c.y) for c in glyph.components] if glyph.isComposite() else []

    @cached_property
    def single(self):
        single = {}
        gsub = self.font["GSUB"].table if "GSUB" in self.font else None
        for record in gsub.FeatureList.FeatureRecord if gsub else ():
            if record.FeatureTag in ("smcp", "c2sc", "zero"):
                mapping = single.setdefault(record.FeatureTag, {})
                for index in record.Feature.LookupListIndex:
                    lookup = gsub.LookupList.Lookup[index]
                    for subtable in lookup.SubTable:
                        if lookup.LookupType == 7:
                            subtable = subtable.ExtSubTable
                        mapping.update(getattr(subtable, "mapping", {}))

        return single


class UFOFace(Face):
    """A UFO master of a build."""

    def __init__(self, path):
        import ufoLib2

        self.font = ufoLib2.Font.open(path)
        self.cmap = {}
        self.advances = {}
        for glyph in self.font:
            self.advances[glyph.name] = glyph.width
            for code in glyph.unicodes:
                self.cmap.setdefault(code, glyph.name)
        bounds = self.font["_"].getBounds(self.font)
        self.radius = (bounds.xMax - bounds.xMin) / 2
        self.center = ((bounds.xMin + bounds.xMax) / 2, (bounds.yMin + bounds.yMax) / 2)
        super().__init__()

    def components(self, name):
        if name not in self.font:
            return []

        return [(c.baseGlyph, c.transformation[4], c.transformation[5]) for c in self.font[name].components]

    @cached_property
    def single(self):
        # smcp and c2sc from the features of the UFO; zero is added when the
        # font is compiled
        single = {"zero": {"zero": "zero.zero"} if "zero.zero" in self.advances else {}}
        features = self.font.features.text or ""
        for tag in ("smcp", "c2sc"):
            block = re.search(rf"feature {tag} {{(.*?)}} {tag};", features, re.S)
            single[tag] = dict(re.findall(r"sub (\S+) by (\S+);", block.group(1))) if block else {}

        return single


class Faces:
    """The fonts of a folder, by the names a font menu lists: static .ttf fonts
    or the UFO masters of a build."""

    def __init__(self, path):
        self.path = path
        self.faces = {}

    def __call__(self, family, style="Regular"):
        key = (family.replace(" ", ""), style.replace(" ", ""))
        if key not in self.faces:
            name = "-".join(key)
            ttf_path, ufo_path = self.path / f"{name}.ttf", self.path / name / f"{key[0]}.ufo"
            if ttf_path.exists():
                self.faces[key] = TTFFace(ttf_path)
            elif ufo_path.exists():
                self.faces[key] = UFOFace(ufo_path)
            else:
                raise FileNotFoundError(f"{family} {style}: not found in {self.path}")

        return self.faces[key]


# =============================================================================
# The screens: the canvas
# =============================================================================

SCREEN_SUPERSAMPLE = 3


def rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


class Canvas:
    """An image, drawn at SCREEN_SUPERSAMPLE times its size for round dots."""

    def __init__(self, size, background):
        self.size = tuple(round(v) for v in size)
        self.image = Image.new("RGB", tuple(v * SCREEN_SUPERSAMPLE for v in self.size), rgb(background))
        self.draw = ImageDraw.Draw(self.image)

    def rect(self, box, fill, radius=0):
        box = [round(v * SCREEN_SUPERSAMPLE) for v in box]
        if radius:
            self.draw.rounded_rectangle(box, radius * SCREEN_SUPERSAMPLE, fill=rgb(fill))
        else:
            self.draw.rectangle(box, fill=rgb(fill))

    def circle(self, center, radius, fill):
        x, y, r = (v * SCREEN_SUPERSAMPLE for v in (*center, radius))
        self.draw.ellipse((x - r, y - r, x + r, y + r), fill=rgb(fill))

    def glyph(self, face, name, x, baseline, size, color):
        """Strike a glyph: x is its origin, baseline its baseline, in pixels;
        size is the size of the em in pixels."""
        scale = size / UNITS_PER_EM * SCREEN_SUPERSAMPLE
        r = face.radius * scale
        fill = rgb(color)
        x0, y0 = x * SCREEN_SUPERSAMPLE, baseline * SCREEN_SUPERSAMPLE
        for dx, dy in face.dots(name):
            cx, cy = x0 + dx * scale, y0 - dy * scale
            self.draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill)

    def text(self, face, text, x, baseline, size, colors, features=("calt",)):
        """Strike a text, in one color or one color for each character.
        Returns the x of its end."""
        if isinstance(colors, str):
            colors = [colors] * len(text)
        for name, color in zip(face.shape(text, features), colors):
            self.glyph(face, name, x, baseline, size, color)
            x += face.glyph_advance(name) * size / UNITS_PER_EM

        return x

    def finish(self):
        """The image, reduced to its size."""
        return self.image.resize(self.size, Image.LANCZOS)


# =============================================================================
# The screens: the colors, a dark theme with the amber of a terminal of the 1980s
# =============================================================================

THEME = {
    "window": "#0e1014",
    "chrome": "#15181d",
    "editor": "#1a1d23",
    "current": "#22262e",
    "gutter": "#4a5160",
    "gutter_current": "#a3abb9",
    "guide": "#2a2f38",
    "text": "#d8dbe1",
    "muted": "#7b8494",
    "faint": "#4a5160",
    "keyword": "#f5a742",
    "type": "#6fc3df",
    "function": "#e9d68c",
    "string": "#a3d16f",
    "number": "#f28c6c",
    "comment": "#717b8c",
    "macro": "#c9a0f2",
    "operator": "#7dd6ca",
    "red": "#f0717a",
    "green": "#a3d16f",
    "blue": "#6fc3df",
    "amber": "#f5a742",
    "violet": "#c9a0f2",
    "ink": "#101216",
}

TRAFFIC_LIGHTS = ("#ec6a5e", "#f4bf4f", "#61c554")

# The terminal: the theme of the other images, the editor's background and
# its syntax colors as the colors of the terminal
TERMINAL_THEME = {
    "window": THEME["editor"],
    "chrome": THEME["chrome"],
    "text": THEME["text"],
    "muted": THEME["muted"],
    "faint": THEME["faint"],
    "title": THEME["amber"],
    "peach": THEME["number"],
    "yellow": THEME["function"],
    "red": THEME["red"],
    "green": THEME["green"],
    "blue": THEME["blue"],
    "sea": THEME["operator"],
    "ink": THEME["ink"],
}


def window(canvas, width, title_height, chrome=THEME["chrome"]):
    canvas.rect((0, 0, width, title_height), chrome)
    for i, color in enumerate(TRAFFIC_LIGHTS):
        canvas.circle((26 + i * 22, title_height / 2), 6.5, color)


# =============================================================================
# DotMatrix-Code.png: an editor
# =============================================================================

EDITOR_CODE = r"""// A print queue for a 9-pin printer: one line at a time.
use std::collections::VecDeque;

enum Pitch { Pica = 10, Elite = 12, Condensed = 17 } // characters per inch
struct Printer { queue: VecDeque<String>, pitch: Pitch }

impl Printer {
    const LINES: usize = 66; // 11 inches at 6 lines per inch

    /// Prints the queue; fails on a line too wide for the paper.
    fn run(&mut self) -> Result<usize, String> {
        let columns = self.pitch as usize * 8; // 8 inches of paper
        let mut sent = 0;
        while let Some(line) = self.queue.pop_front() {
            match line.chars().count() {
                n if n <= columns => println!("{line}"),
                n => return Err(format!("{n} > {columns} columns")),
            }
            sent += 1;
            if sent % Self::LINES == 0 && !self.queue.is_empty() {
                print!("\x0c"); // form feed: the next page
            }
        }
        Ok(sent)
    }
}"""

KEYWORDS = {
    "use", "enum", "struct", "impl", "const", "fn", "let", "mut", "if", "else",
    "return", "while", "match", "as", "for", "in", "self", "Self", "pub",
}
TOKENS = re.compile(
    r"(?P<comment>//.*)"
    r"|(?P<string>\"(?:\\.|[^\"\\])*\")"
    r"|(?P<attribute>#\[[^\]]*\])"
    r"|(?P<number>\b\d+\b)"
    r"|(?P<macro>\b[a-z_]+!)"
    r"|(?P<word>\b[A-Za-z_][A-Za-z0-9_]*\b)"
    r"|(?P<operator>[-=<>!&|:+*/%.?]+)"
    r"|(?P<other>.)"
)


def highlight(line):
    """The runs of a line of Rust, as (text, color, italic)."""
    runs = []
    for match in TOKENS.finditer(line):
        kind, text = match.lastgroup, match.group()
        color = THEME.get(kind, THEME["text"])
        if kind == "attribute":
            color = THEME["muted"]
        elif kind == "word":
            if text in KEYWORDS:
                color = THEME["keyword"]
            elif text[0].isupper():
                color = THEME["type"]
            elif line[match.end() : match.end() + 1] == "(":
                color = THEME["function"]
            else:
                color = THEME["text"]
        runs.append((text, color, kind == "comment"))

    return runs


# The files of the project, in the sidebar: (depth, name, is a folder)
EXPLORER = [
    (0, "PRINTER", True),
    (1, "src", True),
    (2, "main.rs", False),
    (2, "pitch.rs", False),
    (2, "printer.rs", False),
    (1, "target", None),
    (1, "tests", None),
    (1, "Cargo.lock", False),
    (1, "Cargo.toml", False),
    (1, "README.md", False),
]


def code_image(faces):
    """An editor filling the frame: a sidebar with the files, the code in the
    size that fits the height of the frame."""
    regular = faces("DotMatrix Code", "Regular")
    italic = faces("DotMatrix Code", "Italic")

    width, height = FRAME
    lines = EDITOR_CODE.splitlines()
    title_height, status_height, pad = 56, 44, 22
    line_height = (height - title_height - status_height - 2 * pad) / len(lines)
    size = line_height / 1.28
    cell = regular.advance * size / UNITS_PER_EM
    canvas = Canvas(FRAME, THEME["editor"])
    small = 25
    small_cell = regular.advance * small / UNITS_PER_EM

    # The sidebar, the width of the frame the code leaves, at most a quarter
    code_width = (6 + max(len(line) for line in lines) + 3) * cell
    sidebar = min(width / 4, width - code_width)
    canvas.rect((0, title_height, sidebar, height - status_height), THEME["chrome"])
    canvas.rect((sidebar, title_height, sidebar + 1, height - status_height), THEME["guide"])
    row = small * 1.75
    y = title_height + pad
    canvas.text(regular, "EXPLORER", 1.5 * small_cell, y + small, small, THEME["muted"], ())
    y += row * 1.4
    for depth, name, folder in EXPLORER:
        x = (1.5 + 1.5 * depth) * small_cell
        if name == "printer.rs":
            canvas.rect((0, y, sidebar, y + row), THEME["current"])
            canvas.rect((0, y, 3, y + row), THEME["amber"])
        if folder is not False:
            canvas.text(regular, "\u25be" if folder else "\u25b8", x, y + (row + small * 0.95) / 2,
                        small, THEME["muted"], ())
        color = THEME["text"] if name == "printer.rs" else THEME["muted"] if folder is None else THEME["gutter_current"]
        canvas.text(regular, name, x + 2 * small_cell, y + (row + small * 0.95) / 2, small, color, ())
        y += row

    # The title bar, with the tab of the file
    window(canvas, width, title_height)
    tab = (sidebar, 10, sidebar + 15 * small_cell, title_height)
    canvas.rect(tab, THEME["editor"], radius=7)
    canvas.rect((tab[0], title_height - 10, tab[2], title_height), THEME["editor"])
    canvas.text(regular, "printer.rs", tab[0] + 2 * small_cell, title_height - 15, small, THEME["text"])
    canvas.text(regular, "×", tab[0] + 13 * small_cell, title_height - 15, small, THEME["muted"])
    left = sidebar

    # The code
    current = 16
    gutter_width = 6 * cell
    top = title_height + pad
    for number, line in enumerate(lines, start=1):
        line_top = top + (number - 1) * line_height
        baseline = line_top + (line_height + size * 0.95) / 2
        if number == current:
            canvas.rect((left, line_top, width, line_top + line_height), THEME["current"])
        canvas.text(
            regular, f"{number:>3}", left + cell, baseline, size,
            THEME["gutter_current"] if number == current else THEME["gutter"],
        )
        indent = len(line) - len(line.lstrip(" "))
        for level in range(0, indent, 4):
            x = left + gutter_width + (level + 0.5) * cell
            canvas.rect((x, line_top, x + 1, line_top + line_height), THEME["guide"])

        # The code shaped as one text, so that the ligatures form across the
        # tokens; then the comment, in italic
        runs = highlight(line)
        code = "".join(text for text, _, is_italic in runs if not is_italic)
        colors = [color for text, color, is_italic in runs if not is_italic for _ in text]
        x = canvas.text(regular, code, left + gutter_width, baseline, size, colors)
        for text, color, is_italic in runs:
            if is_italic:
                canvas.text(italic, text, x, baseline, size, color)

        # The cursor
        if number == current:
            x = left + gutter_width + line.index("println") * cell
            canvas.rect((x - 1, line_top + 6, x + 1.5, line_top + line_height - 6), THEME["amber"])

    # The status bar, as an editor of today has it: on the left the remote
    # indicator, the branch, the sync and the problems; on the right the
    # cursor, the indentation, the encoding, the line ends, the language and
    # its language server
    bar_top = height - status_height
    canvas.rect((0, bar_top, width, height), THEME["chrome"])
    canvas.rect((0, bar_top, width, bar_top + 1), THEME["guide"])
    status = 22
    status_cell = regular.advance * status / UNITS_PER_EM
    baseline = height - (status_height - status * 0.95) / 2
    gap = 2.2 * status_cell
    color = THEME["gutter_current"]

    remote = 3.4 * status_cell
    canvas.rect((0, bar_top, remote, height), THEME["amber"])
    canvas.text(regular, "\u21c4", (remote - status_cell) / 2, baseline, status, THEME["ink"], ())

    x = remote + status_cell
    for text in ("\ue0a0 main*", "\u21bb 0\u2193 1\u2191", "\u2297 0  \u26a0 1"):
        x = canvas.text(regular, text, x, baseline, status, color, ()) + gap

    column = lines[current - 1].index("println") + 1
    x = width - 1.5 * status_cell
    for text in reversed((f"Ln {current}, Col {column}", "Spaces: 4", "UTF-8", "LF", "{ } Rust",
                          "\u2713 rust-analyzer")):
        x -= regular.width(text, status)
        canvas.text(regular, text, x, baseline, status, color, ())
        x -= gap

    return canvas.finish()


# =============================================================================
# DotMatrix-Ligatures.png: the ligatures, off and on
# =============================================================================

LIGATURE_GROUPS = [
    ("Arrows", ["->", "=>", "<-", "<=>", "-->", "==>", "<--", "<->", "|>", "<|", "~>", "->>"]),
    ("Comparison", ["==", "!=", "===", "!==", "<=", ">=", "=/=", "<>"]),
    ("Logic and assignment", [":=", "&&", "||", "::", "++", "+=", "??", "..="]),
    ("Comments and markup", ["//", "///", "/*", "*/", "<!--", "</>", "/>", "#["]),
    ("Lines", ["------", "======", "<---->", "|====|", "######", "~~~~~~"]),
    ("Numbers", ["0xFF", "1920x1080", "12:30"]),
]


def ligatures_image(faces):
    """The table, in the size that fits the frame, centered in it."""
    mono = faces("DotMatrix Mono", "Regular")
    code = faces("DotMatrix Code", "Regular")

    columns = 4
    entry_cells = 9

    # Only the sequences that the font shapes, by its rules
    groups = []
    for title, items in LIGATURE_GROUPS:
        items = [item for item in items if any(n is not None for n in code.calt.shape(item))]
        if items:
            groups.append((title, items))
    rows = sum(1 + (len(items) + columns - 1) // columns for _, items in groups)

    # The table, in units of the size: its cells, its lines and its margin
    cell_em = code.advance / UNITS_PER_EM
    width_em = columns * (2 * entry_cells + 2) * cell_em + (columns - 1) * 2 * cell_em
    height_em = (1.6 + rows) * 1.55
    margin = 70
    size = min((FRAME[0] - 2 * margin) / width_em, (FRAME[1] - 2 * margin) / height_em)
    cell = cell_em * size
    line_height = size * 1.55
    entry_width = (2 * entry_cells + 2) * cell
    gap = 2 * cell
    small = size * 0.6
    left = (FRAME[0] - width_em * size) / 2
    right = FRAME[0] - left

    canvas = Canvas(FRAME, THEME["window"])
    y = (FRAME[1] - height_em * size) / 2
    x = canvas.text(code, "DotMatrix Code", left, y + size, size, THEME["amber"])
    canvas.text(mono, "   ligatures off", x, y + size, size, THEME["faint"], ())
    canvas.text(mono, "and on", x + 17 * cell, y + size, size, THEME["muted"], ())
    y += 1.6 * line_height

    for title, items in groups:
        canvas.text(mono, title, left, y + line_height * 0.6, small, THEME["muted"], ())
        canvas.rect((left, y + line_height * 0.8, right, y + line_height * 0.8 + 1), THEME["guide"])
        y += line_height
        for index, item in enumerate(items):
            column, row = index % columns, index // columns
            x = left + column * (entry_width + gap)
            baseline = y + row * line_height + size * 0.9
            canvas.text(mono, item, x, baseline, size, THEME["faint"], ())
            canvas.text(code, item, x + (entry_cells + 2) * cell, baseline, size, THEME["text"])
        y += (len(items) + columns - 1) // columns * line_height

    return canvas.finish()


# =============================================================================
# DotMatrix-Legibility.png: the characters a programmer must tell apart
# =============================================================================

CONFUSABLES = [
    ("0Oo", "zero, O"),
    ("1lI|i!", "one, ell, I, bar"),
    ("5S", "five, S"),
    ("2Z", "two, Z"),
    ("8B", "eight, B"),
    ("rnm", "rn, m"),
    ("6b9q", "six, nine"),
    (".,:;", "points"),
    ("'\"`", "quotes"),
    ("-_~", "dashes"),
    ("()[]{}", "brackets"),
]
CONFUSABLES_BREAK = 7  # the first row: the letters and the figures


def legibility_layout(mono, scale):
    """The rows of the confusables at a scale, and the height of the image."""
    size = 96 * scale
    cell = mono.advance * size / UNITS_PER_EM
    small = 26 * scale
    margin = 80
    width = FRAME[0]

    # Two rows: the letters and the figures, then the punctuation
    lines = []
    for row in (CONFUSABLES[:CONFUSABLES_BREAK], CONFUSABLES[CONFUSABLES_BREAK:]):
        line, x = [], 0
        for glyphs, caption in row:
            span = max(len(glyphs) * cell, mono.width(caption, small))
            line.append((glyphs, caption, x, span))
            x += span + 1.2 * cell
        lines.append(line)
    used = max(line[-1][2] + line[-1][3] for line in lines)

    block = size * 1.25 + small * 2.2
    feature_size = 56 * scale
    height = len(lines) * block + 3.4 * feature_size
    if used > width - 2 * margin:
        height = math.inf
    return lines, height


def legibility_image(faces):
    """The confusables, then the features, in the largest scale whose rows fit
    the frame, centered in it."""
    mono = faces("DotMatrix Mono", "Regular")
    italic = faces("DotMatrix Mono", "Italic")

    margin = 80
    width = FRAME[0]
    scale = next(
        scale / 20 for scale in range(32, 10, -1)
        if legibility_layout(mono, scale / 20)[1] <= FRAME[1] - 2 * margin
    )
    lines, height = legibility_layout(mono, scale)
    size = 96 * scale
    cell = mono.advance * size / UNITS_PER_EM
    small = 26 * scale
    block = size * 1.25 + small * 2.2
    feature_size = 56 * scale
    canvas = Canvas(FRAME, THEME["window"])

    # The height left over: most of it between the rows, the rest around them
    spare = FRAME[1] - height
    gap = spare * 0.6 / 3
    y = (spare - 3 * gap) / 2
    for line in lines:
        used = line[-1][2] + line[-1][3]
        offset = (width - 2 * margin - used) / 2
        for glyphs, caption, x, span in line:
            left = margin + offset + x
            baseline = y + size * 0.95
            canvas.text(mono, glyphs, left + (span - len(glyphs) * cell) / 2, baseline, size, THEME["text"], ())
            canvas.text(
                mono, caption, left + (span - mono.width(caption, small)) / 2,
                baseline + size * 0.3 + small, small, THEME["muted"], (),
            )
        y += block + gap

    # The features: the slashed zero, small caps, the italic
    size = feature_size
    y += size * 0.4
    left, right = margin + 60 * scale, width / 2 + 60 * scale
    x = canvas.text(mono, "0x80", left, y + size, size, THEME["text"], ())
    x = canvas.text(mono, " → ", x, y + size, size, THEME["muted"], ())
    x = canvas.text(mono, "0x80", x, y + size, size, THEME["amber"], ("zero",))
    canvas.text(mono, "zero", x + mono.width("  ", size), y + size, small, THEME["muted"], ())
    x = canvas.text(mono, "Epson FX-80", right, y + size, size, THEME["amber"], ("smcp", "c2sc"))
    canvas.text(mono, "small caps", x + mono.width("  ", size), y + size, small, THEME["muted"], ())
    y += size * 1.6 + gap
    canvas.text(italic, "// an italic of its own, for comments", left, y + size, size, THEME["comment"], ())

    return canvas.finish()


# =============================================================================
# DotMatrix-Terminal.png: a terminal
# =============================================================================


class Terminal:
    """A grid of cells, each with a character, a color and a background."""

    def __init__(self, columns, rows, theme):
        self.columns, self.rows, self.theme = columns, rows, theme
        self.cells = [[(" ", theme["text"], None) for _ in range(columns)] for _ in range(rows)]

    def put(self, row, column, text, color=None, background=None):
        color = color or self.theme["text"]
        for i, character in enumerate(text):
            if 0 <= column + i < self.columns:
                self.cells[row][column + i] = (character, color, background)

        return column + len(text)

    def box(self, row, column, rows, columns, title):
        color = self.theme["faint"]
        self.put(row, column, "╭" + "─" * (columns - 2) + "╮", color)
        for r in range(row + 1, row + rows - 1):
            self.put(r, column, "│", color)
            self.put(r, column + columns - 1, "│", color)
        self.put(row + rows - 1, column, "╰" + "─" * (columns - 2) + "╯", color)
        self.put(row, column + 2, f" {title} ", self.theme["title"])

    def bar(self, row, column, length, fraction, color):
        """A bar of eighth blocks, in a frame."""
        eighths = round(fraction * length * 8)
        text = "█" * (eighths // 8) + (" ▏▎▍▌▋▊▉"[eighths % 8] if eighths % 8 else "")
        self.put(row, column, "▕", self.theme["faint"])
        self.put(row, column + 1, text.ljust(length), color)
        self.put(row, column + 1 + length, "▏", self.theme["faint"])

    def prompt(self, row, segments):
        """A Powerline prompt: segments of (text, background)."""
        x = 0
        for i, (text, background) in enumerate(segments):
            x = self.put(row, x, f" {text} ", self.theme["ink"], background)
            following = segments[i + 1][1] if i + 1 < len(segments) else None
            x = self.put(row, x, "\ue0b0", background, following)

        return x + 1


def braille_graph(values, rows):
    """An area graph in Braille: two values to a character, four dots to a
    row. Returns the rows, from the top."""
    bits = ((0x40, 0x04, 0x02, 0x01), (0x80, 0x20, 0x10, 0x08))
    heights = [round(min(1, max(0, value)) * rows * 4) for value in values]
    lines = []
    for row in range(rows):
        bottom = (rows - 1 - row) * 4
        text = ""
        for i in range(0, len(heights) - 1, 2):
            code = 0x2800
            for side, height in enumerate(heights[i : i + 2]):
                for level in range(4):
                    if bottom + level < height:
                        code |= bits[side][level]
            text += chr(code)
        lines.append(text)

    return lines


def terminal_image(faces):
    mono = faces("DotMatrix Mono", "Regular")
    T = TERMINAL_THEME

    # The window fills the frame: the rows set the size, the size the columns
    rows = 24
    title_height, pad = 50, 24
    line = (FRAME[1] - title_height - 2 * pad) / rows
    size = line / LINE_HEIGHT
    cell = mono.advance * size / UNITS_PER_EM
    columns = int((FRAME[0] - 2 * pad) / cell)
    left = (FRAME[0] - columns * cell) / 2
    term = Terminal(columns, rows, T)

    # A test run
    x = term.prompt(0, [("~/printer", T["blue"]), ("\ue0a0 main ✓", T["green"])])
    term.put(0, x, "cargo test")
    term.put(1, 3, "Compiling", T["green"])
    term.put(1, 13, "printer v0.1.0 (~/printer)")
    term.put(2, 4, "Finished", T["green"])
    term.put(2, 13, "test [unoptimized + debuginfo] target(s) in 1.42s")
    tests = [
        ("pitch::pica_has_80_columns", True),
        ("pitch::elite_has_96_columns", True),
        ("queue::feeds_a_form_every_66_lines", True),
        ("queue::rejects_lines_too_wide", False),
    ]
    for i, (name, ok) in enumerate(tests):
        x = term.put(3 + i, 0, f"test {name} ... ", T["muted"])
        term.put(3 + i, x, "ok" if ok else "FAILED", T["green"] if ok else T["red"])
    x = term.put(7, 0, "test result: ")
    x = term.put(7, x, "FAILED", T["red"])
    term.put(7, x, ". 3 passed ✓ 1 failed ✗ finished in 0.02s")

    # A monitor: bars of eighth blocks, a table, Braille graphs
    # The two boxes side by side, the queue the width of its table
    queue_width = 42
    cpu_width = columns - queue_width - 1
    q = cpu_width + 1
    term.box(9, 0, 8, cpu_width, "CPU")
    for i, load in enumerate((0.62, 0.31, 0.87, 0.12, 0.45)):
        term.put(10 + i, 2, f"{i + 1}", T["muted"])
        load_color = T["green"] if load < 0.5 else T["yellow"] if load < 0.8 else T["red"]
        term.bar(10 + i, 4, cpu_width - 13, load, load_color)
        term.put(10 + i, cpu_width - 6, f"{round(load * 100):>3}%")
    term.put(15, 2, "load average 1.12 0.97 0.88", T["muted"])

    term.box(9, q, 8, queue_width, "Print queue")
    term.put(10, q + 2, "JOB  FILE          PAGES  STATUS", T["muted"])
    jobs = [
        ("12", "invoice.txt", "2", "printing", T["peach"]),
        ("13", "listing.bas", "14", "queued", T["text"]),
        ("14", "banner.prn", "1", "queued", T["text"]),
        ("15", "letter.doc", "3", "held", T["muted"]),
    ]
    for i, (job, name, pages, status, color) in enumerate(jobs):
        term.put(11 + i, q + 2, f"{job:<4} {name:<13} {pages:>5}  ")
        term.put(11 + i, q + 29, status, color)
    term.bar(15, q + 2, 24, 0.71, T["peach"])
    term.put(15, q + 29, "71% 2/3")

    term.box(17, 0, 6, columns, "Dots per second")
    values = [
        0.45 + 0.25 * math.sin(i / 9) + 0.15 * math.sin(i / 3.1) + 0.08 * math.sin(i * 1.7)
        for i in range(2 * (columns - 4))
    ]
    for i, text in enumerate(braille_graph(values, 3)):
        term.put(18 + i, 2, text, T["sea"])
    term.put(21, 2, "peak 2,160 dots/s ● 9 pins ● 240 characters/s in draft", T["muted"])

    x = term.prompt(23, [("~/printer", T["blue"]), ("✗ 1", T["red"])])
    term.put(23, x, "█", T["text"])

    # The window
    width = FRAME[0]
    canvas = Canvas(FRAME, T["window"])
    window(canvas, width, title_height, T["chrome"])
    title = "printer — DotMatrix Mono"
    title_size = size * 0.7
    canvas.text(mono, title, (width - mono.width(title, title_size)) / 2, title_height - 16, title_size, T["muted"], ())

    top = title_height + pad
    for r, cells in enumerate(term.cells):
        line_top = top + r * line
        baseline = line_top + LINE_TOP / UNITS_PER_EM * size
        for c, (character, color, background) in enumerate(cells):
            if background:
                x = left + c * cell
                canvas.rect((x, line_top, x + cell + 0.5, line_top + line), background)
        for c, (character, color, background) in enumerate(cells):
            if character != " ":
                canvas.text(mono, character, left + c * cell, baseline, size, color, ())

    return canvas.finish()


# =============================================================================
# The ink of a dot
# =============================================================================

# On paper every dot is struck on its own: under the microscope a dot is not a
# black disk. Its outline is ragged and a little oval, its rim holds more ink
# than its middle, the threads of the ribbon print into it, and the ink wicks out
# along the fibers of the paper.

# The width of a dot: 1.10 of a print row of 1/72 inch, 224 font units
# (ELEMENT_WEIGHT 440 of scripts/build-dotmatrix-sources.py). It is 0.39 mm: the
# pins of the FX-80 are 0.34 mm wide, and the ink of the ribbon spreads.
DOT_MM = 224 / ROW_UNITS * 25.4 / 72

# The thread pitch of the ribbon
WEAVE_MM = 0.085


def dot_ink(dx, dy, radius, rng, pitch, local=0.0):
    """The ink of one dot, on a grid of offsets from its center.

    Every dot is struck anew: a little oval and ragged, with its own pressure.
    The rim holds more ink than the middle (the pin pushes the ink out), and a
    hard strike leaves the middle lighter. The threads of the ribbon print into
    the dot, with gaps between them, and the ink wicks out along the fibers.

    Args:
        dx, dy: offsets from the center of the dot, in pixels.
        radius: the radius of the dot, in pixels.
        pitch: the thread pitch of the ribbon, in pixels.
        local: the fibers of the paper under the dot (0 to 1).

    Returns:
        The ink of the dot (0 to 1), the ink wicked out (0 to 1), the pressure
        of the strike, and the distance from the center, in radii.
    """
    theta = np.arctan2(dy, dx)

    # Oval: the pin and the ribbon do not meet squarely
    stretch = rng.normal(0, 0.04)
    phi = rng.uniform(0, math.pi)
    u = dx * math.cos(phi) + dy * math.sin(phi)
    v = -dx * math.sin(phi) + dy * math.cos(phi)
    rho = np.hypot(u * (1 + stretch), v * (1 - stretch))

    # The outline: out of round, and ragged
    outline = np.ones_like(rho)
    for harmonic in range(2, 6):
        outline += rng.normal(0, 0.03 / (harmonic - 1)) * np.cos(
            harmonic * theta + rng.uniform(0, math.tau)
        )
    for harmonic in range(6, 15):
        outline += rng.normal(0, 0.014) * np.cos(
            harmonic * theta + rng.uniform(0, math.tau)
        )
    rn = rho / (radius * rng.normal(1.0, 0.03) * outline)

    # The edge of the ink follows the fibers of the paper
    rn = rn + 0.16 * (local - 0.25) * (rn > 0.6)

    coverage = np.clip((1.05 - rn) / 0.13, 0, 1)
    coverage = coverage * coverage * (3 - 2 * coverage)

    # The weave of the ribbon, printed into the dot: the ribbon moves between
    # strikes, so every dot carries its own phase and angle
    angle = rng.normal(0, 0.05)
    a = dx * math.cos(angle) + dy * math.sin(angle) + rng.uniform(0, pitch)
    b = -dx * math.sin(angle) + dy * math.cos(angle) + rng.uniform(0, pitch)
    # The threads are not straight, nor evenly spaced
    a = a + 0.22 * pitch * np.sin(math.tau * b / (2.9 * pitch) + rng.uniform(0, math.tau))
    b = b + 0.22 * pitch * np.sin(math.tau * a / (3.3 * pitch) + rng.uniform(0, math.tau))
    warp = 0.5 + 0.5 * np.cos(math.tau * a / pitch)
    weft = 0.5 + 0.5 * np.cos(math.tau * b / pitch)
    weave = np.sqrt(np.clip(warp + weft - warp * weft, 0, 1))

    # The strike: the rim holds more ink, a hard strike empties the middle
    pressure = float(np.clip(rng.normal(0.95, 0.04), 0.78, 1.0))
    rim = rng.uniform(0.0, 0.5)
    hollow = rng.uniform(0.0, 0.30) if rng.random() < 0.35 else 0.0
    core = (
        pressure * (0.70 + 0.30 * weave)
        + 0.30 * rim * np.exp(-(((rn - 0.86) / 0.16) ** 2))
        - hollow * np.exp(-((rn / 0.5) ** 2))
    )
    density = coverage * (1 - (1 - np.clip(core, 0, 1)) ** 1.5)

    # Ink wicks out along the fibers, in tufts around the dot
    feather = np.zeros_like(rho)
    for harmonic in range(7, 20):
        feather += rng.normal(0, 0.9 / harmonic) * np.cos(
            harmonic * theta + rng.uniform(0, math.tau)
        )
    wick = (
        np.exp(-(((rn - 1.02 - 0.12 * feather) / 0.30) ** 2))
        * (rn > 0.9)
        * (0.10 + 0.55 * local)
    )

    return density, wick * pressure * 0.55, pressure, rn


# =============================================================================
# DotMatrix-Sample1.jpg to DotMatrix-Sample3.jpg: the specimens
# =============================================================================

# Every page has a title. On the page of a group, each width is a block of four
# lines, one per style, and the blocks are in pairs side by side, from the
# narrowest width to the widest. The paper and the ribbon are the only
# simulation.

# --- The page ----------------------------------------------------------------

# The text is drawn at this many times the size of the page and reduced, so the
# dots come out smooth
PAGE_SUPERSAMPLE = 2

# One font size for every font, as on the printer: the dots are the same size,
# and the pitch sets the width of the characters. A print row (1/72 inch) is
# 204 of the 2048 font units, and a font has 10 of them.
PAGE_FONT_SIZE = 50
PAGE_ROW = PAGE_FONT_SIZE * ROW_UNITS / UNITS_PER_EM
PAGE_LINE_HEIGHT = 60               # 6 lines per inch: 12 pt, at 10 pt = 50 pixels
PAGE_LINES = FRAME[1] // PAGE_LINE_HEIGHT  # the lines of a page
PAGE_BASELINE = round((PAGE_LINE_HEIGHT - 10 * PAGE_ROW) / 2 + 8 * PAGE_ROW)

BAR_LINES = 3                       # greenbar paper: bars of half an inch
TRACTOR_WIDTH = 135                 # the tractor strip, with the sprocket holes
TEXT_LEFT = TRACTOR_WIDTH + 30
TEXT_RIGHT = FRAME[0] - 15

# --- The paper and the ribbon ------------------------------------------------

PAPER_COLOR = (250, 249, 246)
PAPER_GRAIN = 9                     # depth of the paper grain, of 255
BAR_COLOR = (216, 236, 228)
PAGE_INK = (38, 35, 42)
INK_SPREAD = 0.5                    # ink soaking into the paper, in pixels
SKEW = 0.15                         # the paper feeds in slightly askew, in degrees
WEAVE_PITCH = 4.0                   # the thread pitch of the ribbon, in supersampled pixels
PASS_OFFSET = 1                     # the head lands off on every other line, in pixels
PATCH_SIZE = 24                     # the patches the ribbon inks unevenly, in pixels / 8
PATCH_LEVEL = 165                   # the ink level of the faintest patch, of 255
WEAK_PINS = 2                       # pins that strike faintly, the same on every line
PAGE_SEED = 5                       # every imperfection is reproducible

# --- The fonts ---------------------------------------------------------------

STYLES = ["Regular", "Bold", "Italic", "Bold Italic"]

# The widths of a page, in pairs of blocks side by side: Elite (the plain font)
# and Compressed, Pica and Expanded Compressed, Expanded Elite and Expanded Pica
PAGE_WIDTHS = [
    ["", "Condensed"],
    ["SemiExpanded", "Expanded"],
    ["ExtraExpanded", "UltraExpanded"],
]
COLUMN_GAP = 30


def family_name(group, width):
    return " ".join(filter(None, ["DotMatrix", group, width]))


def text_width(face, text):
    """The width of a text, in pixels of the page."""
    return face.width(text, PAGE_FONT_SIZE)


# --- The pages ---------------------------------------------------------------

# A page is a list of lines, one per print line: None for a blank line, or a
# list of cells, (text, font, x), x being the start of the text in pixels


def text_line(face, text):
    return [(text, face, TEXT_LEFT)]


# The title is in SemiExpanded (Pica) Bold, ruled off below
TITLE_WIDTH = "SemiExpanded"
RULE_CHARACTER = "═"


def title_lines(faces, text, group="Mono"):
    """A title: centered, in the title width of the group, in Bold, and a
    double rule across the page below it, in the plain width."""
    face = faces(family_name(group, TITLE_WIDTH), "Bold")
    title = [(text, face, (TEXT_LEFT + TEXT_RIGHT - text_width(face, text)) / 2)]

    rule_face = faces("DotMatrix Mono")
    count = int((TEXT_RIGHT - TEXT_LEFT) // text_width(rule_face, RULE_CHARACTER))
    rule = text_line(rule_face, RULE_CHARACTER * count)

    return [title, rule]


def centered(lines):
    """Center the lines of a page on the page."""
    if len(lines) > PAGE_LINES:
        raise ValueError("The lines do not fit one page")

    return [None] * ((PAGE_LINES - len(lines)) // 2) + lines


def style_initials(style):
    """The style abbreviated to its initials: Bold Italic is BI."""
    return "".join(word[0] for word in style.split())


# The groups, a page each
GROUPS = ["Mono", "Sans"]


def block_cells(faces, group, width, column_width):
    """The cells of the block of a width, a style each. A cell names its font:
    the width (none for the plain width) and the style. The width is written in
    full if all the styles fit with it, or with Expanded abbreviated (Exp). If a
    style still does not fit, all the styles of the block are abbreviated to
    their initials (R, B, I, BI). A width is named the same on the pages of
    all the groups: the names must fit in every group."""

    def labels(word, initials):
        return [f"{word} {style_initials(style) if initials else style}".strip()
                for style in STYLES]

    def fits(word, initials):
        return all(
            text_width(faces(family_name(g, width), style), text) <= column_width
            for g in GROUPS
            for style, text in zip(STYLES, labels(word, initials))
        )

    choices = [(word, initials)
               for initials in (False, True)
               for word in (width, width.replace("Expanded", "Exp"))]
    word, initials = next(
        (choice for choice in choices if fits(*choice)), (None, None)
    )
    if word is None:
        raise ValueError(f"The styles of {width or 'the plain width'} do not fit a column")

    return [(text, faces(family_name(group, width), style))
            for style, text in zip(STYLES, labels(word, initials))]


def group_page(faces, group):
    """The page of a group: its title, and the blocks of its widths in pairs,
    with a blank line between the pairs."""
    columns = len(PAGE_WIDTHS[0])
    column_width = (TEXT_RIGHT - TEXT_LEFT - (columns - 1) * COLUMN_GAP) / columns

    lines = title_lines(faces, f"DotMatrix {group}", group)
    for widths in PAGE_WIDTHS:
        # The rule sets the first pair off from the title
        if widths is not PAGE_WIDTHS[0]:
            lines.append(None)
        blocks = [block_cells(faces, group, width, column_width) for width in widths]
        for row in zip(*blocks):
            lines.append([
                (text, face, TEXT_LEFT + column * (column_width + COLUMN_GAP))
                for column, (text, face) in enumerate(row)
            ])

    return centered(lines)


# The character set page: the font holds far more characters than a page, so
# the page lists its scripts and blocks, a line each: the name, and the
# characters of the block in code point order, as many as the line holds. ASCII
# takes two lines. The page is in Condensed (17 characters per inch), the names
# in Bold.
CHARACTER_SET_WIDTH = "Condensed"
CHARACTER_SET_BLOCKS = [
    ("ASCII", [(0x21, 0x7E)]),
    ("", []),                                   # the rest of ASCII
    ("Latin", [(0xC0, 0x24F), (0x1E00, 0x1EFF)]),
    ("Greek", [(0x391, 0x3FF), (0x1F00, 0x1FFF)]),
    ("Cyrillic", [(0x410, 0x44F), (0x400, 0x40F), (0x450, 0x52F)]),
    ("Armenian", [(0x531, 0x556), (0x561, 0x587)]),
    ("Hebrew", [(0x5D0, 0x5F4)]),
    ("Arrows", [(0x2190, 0x21FF)]),
    ("Math", [(0x2200, 0x22FF)]),
    ("Box drawing", [(0x2500, 0x257F)]),
    ("Blocks", [(0x2580, 0x25FF)]),
    ("Braille", [(0x2800, 0x28FF)]),
]


def character_set_page(faces):
    """The character set: the count of the characters, and a line per script
    or block, without the combining marks (they have no cell of their own)."""
    family = family_name("Mono", CHARACTER_SET_WIDTH)
    font = faces(family)
    label_font = faces(family, "Bold")
    cmap = font.cmap

    def printable(ranges):
        return [
            chr(code)
            for first, last in ranges
            for code in range(first, last + 1)
            if code in cmap
            and unicodedata.category(chr(code)) not in ("Mn", "Me", "Cc", "Cf", "Zs")
        ]

    label_width = max(text_width(label_font, label + "  ")
                      for label, _ in CHARACTER_SET_BLOCKS)
    left = TEXT_LEFT + label_width
    width = TEXT_RIGHT - left

    # The title counts all the characters of the font, the marks included
    lines = title_lines(faces, f"{len(cmap)} characters")

    rest = []
    for label, ranges in CHARACTER_SET_BLOCKS:
        characters = printable(ranges) if ranges else rest
        line = ""
        for character in characters:
            if text_width(font, line + character) > width:
                break
            line += character
        rest = characters[len(line):]
        cells = [(line, font, left)]
        if label:
            cells.insert(0, (label, label_font, TEXT_LEFT))
        lines.append(cells)

    # The title and the characters are centered on the page
    return centered(lines)


# --- The printout ------------------------------------------------------------


def noise_image(size, rng):
    return Image.frombytes("L", size, rng.randbytes(size[0] * size[1]))


def grain_field(size, rng, depth):
    """A fine multiplicative grain field: the fibers of the paper."""
    return noise_image(size, rng).point(lambda v: 255 - depth + v * depth // 255)


def draw_paper(rng):
    """Draw greenbar paper: bars of three lines, the perforated tractor strip
    and its sprocket holes, and the grain of the paper."""
    img = Image.new("RGB", FRAME, PAPER_COLOR)
    draw = ImageDraw.Draw(img)

    bar = BAR_LINES * PAGE_LINE_HEIGHT
    for top in range(0, FRAME[1], 2 * bar):
        draw.rectangle(
            xy=[(TRACTOR_WIDTH, top), (FRAME[0], top + bar - 1)], fill=BAR_COLOR
        )

    # The perforation
    draw.rectangle(xy=[(TRACTOR_WIDTH - 2, 0), (TRACTOR_WIDTH + 1, FRAME[1])],
                   fill=(230, 230, 227))
    for y in range(0, FRAME[1], 24):
        draw.rectangle(xy=[(TRACTOR_WIDTH - 2, y), (TRACTOR_WIDTH + 1, y + 11)],
                       fill=(202, 202, 199))

    # The sprocket holes, punched through to the dark platen, one per bar
    for y in range(bar // 2, FRAME[1], bar):
        xy = (TRACTOR_WIDTH // 2, y)
        draw.circle(xy=xy, radius=24, fill=(208, 208, 205))
        draw.circle(xy=xy, radius=22, fill=(28, 26, 30))

    return ImageChops.multiply(img, grain_field(FRAME, rng, PAPER_GRAIN).convert("RGB"))


def ink_mask(lines, rng):
    """Strike the lines of a page: the ink laid on the paper, from 0 to 255.

    The imperfections: the ribbon inks in patches, worn pins strike faintly, the
    head lands slightly off on every other line, and the paper feeds in a little
    askew.
    """
    size = (FRAME[0] * PAGE_SUPERSAMPLE, FRAME[1] * PAGE_SUPERSAMPLE)
    ink = np.zeros((size[1], size[0]), np.float32)
    np_rng = np.random.default_rng(PAGE_SEED)

    unit = PAGE_FONT_SIZE * PAGE_SUPERSAMPLE / UNITS_PER_EM           # pixels per font unit

    for index, line in enumerate(lines):
        if line is None:
            continue

        y = index * PAGE_LINE_HEIGHT + PAGE_BASELINE
        for text, face, x in line:
            x += PASS_OFFSET * (index % 2)

            radius = face.radius * unit
            half = int(radius * 2.1)
            grid_y, grid_x = np.mgrid[-half : half + 1, -half : half + 1].astype(np.float32)

            for _, dot_x, dot_y in face.text_dots(text):
                cx = x * PAGE_SUPERSAMPLE + dot_x * unit
                cy = y * PAGE_SUPERSAMPLE - dot_y * unit
                x0, y0 = int(round(cx)) - half, int(round(cy)) - half
                if x0 < 0 or y0 < 0 or x0 + 2 * half + 1 > size[0] or y0 + 2 * half + 1 > size[1]:
                    continue

                density, wick, _, _ = dot_ink(
                    grid_x - (cx - round(cx)), grid_y - (cy - round(cy)),
                    radius, np_rng, WEAVE_PITCH,
                )
                patch = ink[y0 : y0 + 2 * half + 1, x0 : x0 + 2 * half + 1]
                patch[:] = 1 - (1 - patch) * (1 - np.maximum(density, wick))

    ink = Image.fromarray((ink * 255).clip(0, 255).astype(np.uint8))
    ink = ink.resize(FRAME, Image.LANCZOS)

    # The ribbon inks unevenly, in patches
    patches = (max(FRAME[0] // (PATCH_SIZE * 8), 1), max(FRAME[1] // (PATCH_SIZE * 8), 1))
    blotch = noise_image(patches, rng).resize(FRAME, Image.BICUBIC)
    blotch = blotch.point(lambda v: PATCH_LEVEL + v * (255 - PATCH_LEVEL) // 255)
    ink = ImageChops.multiply(ink, blotch)

    # Worn pins strike faintly, the same pin rows on every line
    pins = Image.new("L", FRAME, 255)
    pins_draw = ImageDraw.Draw(pins)
    top_row = (PAGE_LINE_HEIGHT - 10 * PAGE_ROW) / 2
    for pin in rng.sample(range(10), WEAK_PINS):
        level = rng.randrange(150, 230)
        for line in range(PAGE_LINES):
            y = line * PAGE_LINE_HEIGHT + top_row + pin * PAGE_ROW
            pins_draw.rectangle(xy=[(0, y), (FRAME[0], y + PAGE_ROW - 1)], fill=level)
    ink = ImageChops.multiply(ink, pins)

    # Ink soaks into the paper, and the paper feeds in slightly askew
    ink = ink.filter(ImageFilter.GaussianBlur(INK_SPREAD))

    return ink.rotate(SKEW, resample=Image.BILINEAR)


def print_page(lines):
    """Print the lines of a page on greenbar paper."""
    rng = random.Random(PAGE_SEED)

    img = draw_paper(rng)
    img.paste(Image.new("RGB", FRAME, PAGE_INK), (0, 0), ink_mask(lines, rng))

    return img


def mono_image(faces):
    return print_page(group_page(faces, "Mono"))


def sans_image(faces):
    return print_page(group_page(faces, "Sans"))


def character_set_image(faces):
    return print_page(character_set_page(faces))


# =============================================================================
# The photographs: the scene and the camera
# =============================================================================

# A photograph is rendered at this size, and reduced to the size asked for
PHOTO_OUTPUT = (3840, 2160)

# What is photographed is laid flat at this size, larger than the photograph so
# that its tilt never shows its edge
PHOTO_RENDER = (5632, 4096)

PHOTO_LINE_ROWS = 12                # print rows between baselines: 1/6 inch
PHOTO_MAX_BLUR = 22                 # in pixels


# --- The scene ---------------------------------------------------------------


class Line(NamedTuple):
    """A line of text of a scene."""

    text: str
    face: Face
    baseline: float = 0             # below the baseline of the word, in lines of the word
    scale: float = 1                # the size, against the size of the word
    features: tuple = ()


class Scene(NamedTuple):
    """The lines laid out, in pixels of the render."""

    dots: list                      # (x, y, radius, index of the line, index of the character)
    unit: float                     # pixels per font unit, of the word
    mm: float                       # pixels per millimeter
    pitch: float                    # pixels per line of the word
    x: float                        # where the lines start
    y: float                        # the baseline of the word


def lay_out(lines, span):
    """Lay out the lines of a scene. The first is the word: it spans this much
    of the width of the photograph, and its ink is centered on the render."""
    word = lines[0]
    unit = span * PHOTO_OUTPUT[0] / word.face.width(word.text, UNITS_PER_EM)
    radius = word.face.radius * unit
    pitch = PHOTO_LINE_ROWS * ROW_UNITS * unit

    # The lines start at the same x, and the baseline of the word is y = 0
    dots = []
    for number, line in enumerate(lines):
        line_unit = unit * line.scale
        for index, x, y in line.face.text_dots(line.text, line.features):
            dots.append((x * line_unit, line.baseline * pitch - y * line_unit, radius * line.scale, number, index))

    # Center the ink of the word, not its advances or its rows: the last
    # character has spacing after it, and the capitals do not fill the rows
    word_dots = [(x, y) for x, y, _, number, _ in dots if number == 0]
    left, right = min(x for x, _ in word_dots), max(x for x, _ in word_dots)
    top, bottom = min(y for _, y in word_dots), max(y for _, y in word_dots)
    origin_x = PHOTO_RENDER[0] / 2 - (left + right) / 2
    origin_y = PHOTO_RENDER[1] / 2 - (top + bottom) / 2
    dots = [(x + origin_x, y + origin_y, *rest) for x, y, *rest in dots]

    return Scene(dots, unit, 2 * radius / DOT_MM, pitch, origin_x, origin_y)


# --- The camera --------------------------------------------------------------


class Camera(NamedTuple):
    """A macro lens, and the tilt of what it photographs: the left side is
    nearer to the lens, and so is the bottom."""

    word: tuple                     # where the ink of the word is centered, of the size of the photograph
    yaw: float                      # in degrees, around the vertical axis
    pitch: float                    # in degrees, around the horizontal axis
    f_number: float                 # the aperture: the pupil is the focal length / this
    roll: float = -6                # in degrees, around the lens
    distance_mm: float = 110        # from the lens to the word
    focal_mm: float = 100


def projection(mm, camera):
    """The matrix that takes a point of the flat render to the photograph, the
    rotation of the render, and the distance to its center, in pixels."""
    yaw, pitch, roll = (math.radians(a) for a in (camera.yaw, camera.pitch, camera.roll))
    rotate_y = np.array([[math.cos(yaw), 0, math.sin(yaw)], [0, 1, 0],
                         [-math.sin(yaw), 0, math.cos(yaw)]])
    rotate_x = np.array([[1, 0, 0], [0, math.cos(pitch), -math.sin(pitch)],
                         [0, math.sin(pitch), math.cos(pitch)]])
    rotate_z = np.array([[math.cos(roll), -math.sin(roll), 0],
                         [math.sin(roll), math.cos(roll), 0], [0, 0, 1]])
    rotation = rotate_z @ rotate_x @ rotate_y

    distance = camera.distance_mm * mm
    focal = distance                    # the word is at scale 1
    cx, cy = PHOTO_OUTPUT[0] * camera.word[0], PHOTO_OUTPUT[1] * camera.word[1]
    r = rotation
    matrix = np.array([
        [focal * r[0, 0] - cx * r[2, 0], focal * r[0, 1] - cx * r[2, 1], cx * distance],
        [focal * r[1, 0] - cy * r[2, 0], focal * r[1, 1] - cy * r[2, 1], cy * distance],
        [-r[2, 0], -r[2, 1], distance],
    ])
    center = np.array([[1, 0, -PHOTO_RENDER[0] / 2], [0, 1, -PHOTO_RENDER[1] / 2], [0, 0, 1]])

    return matrix @ center, rotation, distance


def photograph(image, mm, camera):
    """Lay the flat render in front of the camera. Returns the photograph, and the
    blur of every pixel: how far what it shows is from the plane of focus."""
    matrix, rotation, distance = projection(mm, camera)
    inverse = np.linalg.inv(matrix)
    inverse /= inverse[2, 2]
    coefficients = (*inverse[0], *inverse[1], *inverse[2][:2])

    # The photograph, a channel at a time
    channels = []
    for channel in list(np.moveaxis(image, 2, 0)) + [np.ones(image.shape[:2], np.float32)]:
        warped = Image.fromarray(np.ascontiguousarray(channel, np.float32)).transform(
            PHOTO_OUTPUT, Image.PERSPECTIVE, coefficients, Image.BICUBIC
        )
        channels.append(np.asarray(warped, np.float32))
    covered = channels.pop()
    if covered.min() < 0.999:
        print("warning: the tilted render does not cover the photograph")
    photo = np.stack(channels, axis=2)

    # The depth of every pixel, from the plane of focus
    ys, xs = np.mgrid[0 : PHOTO_OUTPUT[1], 0 : PHOTO_OUTPUT[0]].astype(np.float32)
    w = inverse[2, 0] * xs + inverse[2, 1] * ys + inverse[2, 2]
    x = (inverse[0, 0] * xs + inverse[0, 1] * ys + inverse[0, 2]) / w - PHOTO_RENDER[0] / 2
    y = (inverse[1, 0] * xs + inverse[1, 1] * ys + inverse[1, 2]) / w - PHOTO_RENDER[1] / 2
    depth = rotation[2, 0] * x + rotation[2, 1] * y

    # The blur of a lens: the circle of confusion grows with the distance from
    # the plane of focus, and shrinks with the distance from the lens. In pixels,
    # the pupil of the lens is its focal length over its f-number.
    pupil = camera.focal_mm / camera.f_number * mm
    blur_radius = np.clip(
        0.5 * pupil * np.abs(depth) / (distance - depth), 0, PHOTO_MAX_BLUR
    )

    return photo, blur_radius


def depth_of_field(image, radius, blur):
    """Blur the image by the radius of every pixel: blend between a stack of
    blurs, made by blur(image, radius)."""
    levels = [0, 2.5, 5, 8.5, 12, 16, PHOTO_MAX_BLUR]
    stack = [blur(image, level) for level in levels]
    output = np.zeros_like(image)
    for low, high, a, b in zip(levels, levels[1:], stack, stack[1:]):
        weight = np.clip((radius - low) / (high - low), 0, 1)[..., None]
        inside = ((radius >= low) & (radius <= high))[..., None]
        output = np.where(inside, a * (1 - weight) + b * weight, output)

    return output


def magnify(channel, margin):
    """Enlarge a channel, a PIL image, by a margin of its size: the chromatic
    aberration of the lens."""
    width, height = channel.size
    box = (width * margin, height * margin, width * (1 - margin), height * (1 - margin))

    return channel.resize((width, height), Image.BICUBIC, box=box)


# =============================================================================
# DotMatrix-Printout.jpg: the photograph of a printout
# =============================================================================

# The word is struck dot by dot, on greenbar paper laid as in the specimens, and
# a raking light pools on it. The paper has fibers and the pins dimple it. The
# photograph has the scale of the dots: the paper fibers, the screen of the green
# bars and the threads of the ribbon are sized in millimeters.

PRINTOUT_SEED = 1983

# --- The shot ----------------------------------------------------------------

# The word, set in the font of the print mode, Pica Regular, spans PRINTOUT_SPAN
# of the width of the photograph. Under it, after an empty line, a program listing
# in Applesoft BASIC is set in small print, as the FX-80 prints a listing: in
# Compressed, in lines of a page, which run off the photograph. The lines start
# under the first letter of the word, as on a printout: one on the white lines,
# and three on the green.
PRINTOUT_WORD = ("DotMatrix", "DotMatrix Mono SemiExpanded")
PRINTOUT_BODY = (
    # Applesoft BASIC: the Apple II prints through the printer card in slot 1
    '10 REM Print the listing in Elite',
    '20 PRINT CHR$(4);"PR#1": REM the printer, in slot 1',
    '30 PRINT CHR$(27);"M": REM Elite, 12 characters per inch',
    '40 FOR I = 1 TO 66: PRINT L$(I): NEXT I: REM one page',
)
PRINTOUT_BODY_FONT = "DotMatrix Mono Condensed"
PRINTOUT_SPAN = 0.62
PRINTOUT_CAMERA = Camera(word=(0.42, 0.22), yaw=8, pitch=20, f_number=11)

# --- The paper ---------------------------------------------------------------

PRINTOUT_PAPER = (0.965, 0.953, 0.925)       # albedo of the paper
PRINTOUT_BAR = (0.82, 0.945, 0.905)          # the green of the bars, over the paper
PRINTOUT_BAR_LINES = 3                       # three lines of green, three of white, as in the specimens
PRINTOUT_BAR_GAP_ROWS = 9                    # a white band starts where the line of the word starts: its
                                             # baseline is 9 print rows below, as in the specimens
PRINTOUT_BAR_SCREEN_MM = 0.19                # the pitch of the screen the bars are printed in

# The fibers of the paper, from the pulp: length and width in mm, and how many
# lie in the frame (a sheet of 75 g/m2 shows a few hundred on its surface).
# Fibers lie along the machine direction of the paper, which feeds vertically.
PRINTOUT_FIBERS = [
    # (count, length, width): softwood, hardwood, and the fines between them
    (45, (1.6, 3.2), (0.026, 0.040)),
    (130, (0.55, 1.2), (0.016, 0.024)),
    (500, (0.08, 0.35), (0.004, 0.010)),
]
PRINTOUT_BURIED = 9.0                        # as many more lie beneath the surface, fainter
PRINTOUT_MACHINE_DIRECTION = math.pi / 2     # the angle of the machine direction
PRINTOUT_FIBER_SPREAD = 0.50                 # how far fibers stray from it, in radians
PRINTOUT_FIBER_HEIGHT = 0.9                  # the height of a fiber over the sheet, in pixels

# --- The fold ---------------------------------------------------------------

# Continuous paper is folded between pages: a ridge across the paper, between two
# of the lines (the line count is from the word)
PRINTOUT_FOLD_LINE = 2
PRINTOUT_FOLD_MM = 0.5                       # the width of the ridge
PRINTOUT_FOLD_HEIGHT = 5                     # its height, in pixels

# --- The ink -----------------------------------------------------------------

PRINTOUT_INK = (0.075, 0.058, 0.105)         # a nylon ribbon: black, a little violet
PRINTOUT_PIN_DIMPLE = 5.0                    # how deep a pin dents the paper
PRINTOUT_SHEEN = 0.08                        # the gloss of the ink under the light
PRINTOUT_BODY_INK = 0.97                     # the ink of the body, against the ink of the word

# --- The light ---------------------------------------------------------------

PRINTOUT_LIGHT = (-0.55, -0.62, 0.56)        # raking light, from the top left
PRINTOUT_RELIEF = 1.10                       # how much the surface relief shades
PRINTOUT_POOL = (0.38, 0.22)                 # the pool of light, of the size of the photograph
PRINTOUT_POOL_SIZE = (0.52, 0.50)
PRINTOUT_POOL_DARK = 0.55                    # the light far from the pool
PRINTOUT_VIGNETTE = 0.14

# --- The paper ---------------------------------------------------------------


def smooth_noise(size, scale, rng):
    """Noise at 1/scale of the size, smoothly scaled up: -1 to 1."""
    small = (
        rng.random((max(size[1] // scale, 2), max(size[0] // scale, 2)), np.float32)
        * 255
    ).astype(np.uint8)
    big = Image.fromarray(small).resize(size, Image.BICUBIC)

    return np.asarray(big, np.float32) / 127.5 - 1


def fibers(size, rng, count, length, width, value, direction=None):
    """Draw random curved fibers: cellulose in the paper, nylon from the
    ribbon. The lengths and the widths are in pixels. Returns the layer, from
    0 to 1: how thick a fiber is there."""
    layer = Image.new("L", size, 0)
    draw = ImageDraw.Draw(layer)
    step = 6

    for _ in range(count):
        x = rng.uniform(0, size[0])
        y = rng.uniform(0, size[1])
        if direction is not None and rng.random() < 0.75:
            angle = direction + rng.normal(0, PRINTOUT_FIBER_SPREAD)
        else:
            angle = rng.uniform(0, math.tau)
        bend = rng.normal(0, 0.012)
        fiber_length = rng.uniform(*length)
        points = [(x, y)]
        for _ in range(max(int(fiber_length / step), 2)):
            angle += bend + rng.normal(0, 0.035)
            x += step * math.cos(angle)
            y += step * math.sin(angle)
            points.append((x, y))

        draw.line(points, fill=int(rng.uniform(*value)),
                  width=max(int(round(rng.uniform(*width))), 1), joint="curve")

    return np.asarray(layer, np.float32) / 255


def paper_relief(size, rng, mm):
    """The paper surface: its fibers, its grain, its waviness. Returns the
    fibers (0 to 1, the ones on the surface), and the height of the surface in
    pixels."""
    surface = np.zeros((size[1], size[0]), np.float32)
    buried = np.zeros_like(surface)

    for count, length, width in PRINTOUT_FIBERS:
        scaled = ((length[0] * mm, length[1] * mm), (width[0] * mm, width[1] * mm))
        surface = np.maximum(surface, fibers(size, rng, count, *scaled, (150, 255),
                                             PRINTOUT_MACHINE_DIRECTION))
        buried = np.maximum(buried, fibers(size, rng, int(count * PRINTOUT_BURIED), *scaled,
                                           (30, 95), PRINTOUT_MACHINE_DIRECTION))

    def soften(array, radius):
        image = Image.fromarray((array * 255).clip(0, 255).astype(np.uint8))

        return np.asarray(image.filter(ImageFilter.GaussianBlur(radius)), np.float32) / 255

    # A fiber is a rounded ridge: softer than the line it was drawn with
    ridge = soften(surface, 1.6 * mm / 187)
    ridge_buried = soften(buried, 3.2 * mm / 187)

    height = (
        PRINTOUT_FIBER_HEIGHT * ridge
        + 1.6 * PRINTOUT_FIBER_HEIGHT * ridge_buried
        + 0.22 * smooth_noise(size, max(int(0.02 * mm), 2), rng)    # the filler of the sheet
        + 0.45 * smooth_noise(size, int(0.12 * mm), rng)
        + 1.30 * smooth_noise(size, int(1.2 * mm), rng)             # the formation of the sheet
        + 2.00 * smooth_noise(size, int(5.0 * mm), rng)
    )

    return np.clip(ridge * 1.2 + 0.5 * ridge_buried, 0, 1), height.astype(np.float32)


# --- The strike --------------------------------------------------------------


def strike(dots, fiber, rng, mm):
    """Strike the dots. Returns the ink laid on the paper (0 to 1), the
    dimples in the paper, and the ink that wicked into the fibers."""
    height, width = fiber.shape
    ink = np.zeros((height, width), np.float32)
    dimple = np.zeros((height, width), np.float32)

    for x, y, radius, *_ in dots:
        half = int(radius * 2.1)
        x0, y0 = int(round(x)) - half, int(round(y)) - half
        x1, y1 = x0 + 2 * half + 1, y0 + 2 * half + 1
        if x0 < 0 or y0 < 0 or x1 > width or y1 > height:
            continue

        ys, xs = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        dx, dy = xs - x, ys - y
        rho = np.hypot(dx, dy)

        density, wick, pressure, _ = dot_ink(
            dx, dy, radius, rng, max(WEAVE_MM * mm, 3.0), fiber[y0:y1, x0:x1]
        )

        patch = ink[y0:y1, x0:x1]
        ink[y0:y1, x0:x1] = 1 - (1 - patch) * (1 - np.maximum(density, wick))

        # The paper is dented under the pin, and raised in a ring around it
        dent = np.exp(-((rho / (0.70 * radius)) ** 2))
        ring = np.exp(-(((rho - 1.12 * radius) / (0.22 * radius)) ** 2))
        dimple[y0:y1, x0:x1] += pressure * (-PRINTOUT_PIN_DIMPLE * dent + 0.30 * PRINTOUT_PIN_DIMPLE * ring)

    # Ink spatter: the ribbon throws specks around the strikes
    speck_layer = Image.new("L", (width, height), 0)
    speck_draw = ImageDraw.Draw(speck_layer)
    for _ in range(700):
        x_dot, y_dot, *_ = dots[rng.integers(len(dots))]
        angle = rng.uniform(0, math.tau)
        distance = 0.9 * mm * math.sqrt(rng.random())
        x = x_dot + distance * math.cos(angle)
        y = y_dot + distance * math.sin(angle)
        r = rng.uniform(0.010, 0.034) * mm * rng.uniform(0.4, 1) ** 2
        speck_draw.ellipse(xy=[x - r, y - r, x + r, y + r], fill=int(rng.uniform(70, 230)))
    ink = np.maximum(ink, np.asarray(speck_layer, np.float32) / 255 * 0.8)

    return ink, dimple


# --- The lit surface ---------------------------------------------------------


def blur_relief(array, radius):
    """Gaussian blur of a float image."""
    scale = 255 / max(float(array.max() - array.min()), 1e-6)
    low = float(array.min())
    image = Image.fromarray(((array - low) * scale).clip(0, 255).astype(np.uint8))
    image = image.filter(ImageFilter.GaussianBlur(radius))

    return np.asarray(image, np.float32) / scale + low


def light_paper(relief, ink):
    """Light the surface: diffuse light from the side, shadow in the dimples,
    and the faint sheen of the ink. Returns the shade of the paper, the shade of
    the ink, and the sheen."""
    gradient_y, gradient_x = np.gradient(blur_relief(relief, 0.7))
    normal = np.stack([-PRINTOUT_RELIEF * gradient_x, -PRINTOUT_RELIEF * gradient_y, np.ones_like(relief)])
    normal /= np.linalg.norm(normal, axis=0)

    light_vector = np.array(PRINTOUT_LIGHT, np.float32)
    light_vector /= np.linalg.norm(light_vector)
    diffuse = np.clip(np.tensordot(light_vector, normal, axes=1), 0, None)
    diffuse /= light_vector[2]

    # Ambient light is occluded in the dimples
    occlusion = np.clip(blur_relief(relief, 12) - relief, 0, None)
    occlusion = 1 - np.clip(occlusion * 0.10, 0, 0.45)

    shade = (0.30 + 0.70 * diffuse) * occlusion

    # The ink is matte, with a little sheen where the ribbon pressed it smooth
    half = light_vector + np.array([0, 0, 1], np.float32)
    half /= np.linalg.norm(half)
    sheen = np.clip(np.tensordot(half, normal, axes=1), 0, None) ** 14

    return shade, 0.62 * shade, sheen


# --- The camera --------------------------------------------------------------


def blur_display(image, radius):
    """Gaussian blur of an image of display values, in 8 bits."""
    source = Image.fromarray((image * 255).clip(0, 255).astype(np.uint8))
    if radius:
        source = source.filter(ImageFilter.GaussianBlur(radius))

    return np.asarray(source, np.float32) / 255


def printout_lens(image, radius, rng):
    """The lens and the sensor: depth of field, a little chromatic aberration,
    the pool of light, vignetting, and the noise of the sensor."""
    height, width, _ = image.shape

    image = depth_of_field(image, radius, blur_display)

    # Chromatic aberration: the red image is a little larger than the blue one
    red = Image.fromarray((image[..., 0] * 255).clip(0, 255).astype(np.uint8))
    image[..., 0] = np.asarray(magnify(red, 0.0005), np.float32) / 255

    # The raking light pools on the word and falls off toward the far corner
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float32)
    r2 = ((xs / width - PRINTOUT_POOL[0]) / PRINTOUT_POOL_SIZE[0]) ** 2 + (
        (ys / height - PRINTOUT_POOL[1]) / PRINTOUT_POOL_SIZE[1]
    ) ** 2
    pool = PRINTOUT_POOL_DARK + (1 - PRINTOUT_POOL_DARK) * np.exp(-r2)
    image *= (pool ** (1 / 2.2))[..., None]

    # A cool tint in the shadows
    shadow = np.clip(1 - image.mean(axis=2, keepdims=True), 0, 1) ** 2
    image += shadow * np.array([-0.012, 0.0, 0.020], np.float32)

    # Vignetting
    r = np.hypot((xs / width - 0.5) * 2, (ys / height - 0.5) * 2) / math.sqrt(2)
    image *= (1 - PRINTOUT_VIGNETTE * r**2.2)[..., None]

    # Sensor noise: more in the shadows, and a little in color
    luma = image.mean(axis=2, keepdims=True)
    sigma = (0.004 + 0.010 * np.sqrt(np.clip(luma, 0, 1))) * 0.9
    image += rng.standard_normal(image.shape, np.float32) * sigma
    image += rng.standard_normal((height, width, 1), np.float32) * 0.003

    return image


# --- The picture -------------------------------------------------------------


def printout_image(faces, size):
    rng = np.random.default_rng(PRINTOUT_SEED)
    width, height = PHOTO_RENDER

    word, word_font = PRINTOUT_WORD
    lines = [Line(word, faces(word_font))]
    for index, text in enumerate(PRINTOUT_BODY):
        lines.append(Line(text, faces(PRINTOUT_BODY_FONT), index + 2))
    scene = lay_out(lines, PRINTOUT_SPAN)
    dots, mm, line = scene.dots, scene.mm, scene.pitch

    # The green bar ends at the top of the line of the word
    bar_end = scene.y - PRINTOUT_BAR_GAP_ROWS * ROW_UNITS * scene.unit

    # The paper
    fiber, relief = paper_relief(PHOTO_RENDER, rng, mm)

    # Dots and dimples
    ink, dimple = strike(dots, fiber, rng, mm)
    relief = relief + dimple

    # The lines are a line apart: the body is struck lighter than the word
    rows = np.arange(height, dtype=np.float32)[:, None]
    body = np.clip((rows - (bar_end + line)) / (0.4 * line), 0, 1)
    ink = ink * (1 - (1 - PRINTOUT_BODY_INK) * body)

    # The fold of the paper between two lines
    fold = bar_end + PRINTOUT_FOLD_LINE * line + 2 * smooth_noise((width, 8), 400, rng)[0, :][None, :]
    ridge = np.exp(-(((rows - fold) / (PRINTOUT_FOLD_MM * mm)) ** 2))
    relief = relief + PRINTOUT_FOLD_HEIGHT * ridge * (0.85 + 0.15 * smooth_noise((width, 8), 90, rng)[0, :][None, :])

    # Greenbar: bars of three lines (half an inch) alternate with three white
    # lines, as in the specimens. The word is on the first white line, under a
    # green bar. The bars are printed in a screen.
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float32)
    wobble = 5 * smooth_noise(PHOTO_RENDER, 120, rng)[0, :][None, :] + 2.2 * fiber
    band = PRINTOUT_BAR_LINES * line
    phase = (ys + wobble - bar_end) % (2 * band)
    bar = np.clip((phase - band) / 3.0, 0, 1) * np.clip((2 * band - phase) / 3.0, 0, 1)
    screen_pitch = PRINTOUT_BAR_SCREEN_MM * mm
    screen = 0.5 + 0.25 * (
        np.cos(math.tau * (xs + ys) / (screen_pitch * 1.414))
        + np.cos(math.tau * (xs - ys) / (screen_pitch * 1.414))
    )
    bar *= (0.78 + 0.22 * screen) * (0.92 + 0.10 * (fiber - 0.4))
    bar = np.clip(bar, 0, 1)[..., None]

    # The albedo, in linear light
    mottle = (
        1
        + 0.014 * smooth_noise(PHOTO_RENDER, 22, rng)
        + 0.020 * smooth_noise(PHOTO_RENDER, 340, rng)
        + 0.012 * (fiber - 0.4)
    )[..., None]
    paper = np.array(PRINTOUT_PAPER, np.float32) * mottle
    bar_color = np.array(PRINTOUT_BAR, np.float32)
    albedo = paper * (1 - bar + bar * bar_color)
    albedo = np.clip(albedo, 0, 1) ** 2.2

    # Light the paper and the ink
    shade, ink_shade, sheen = light_paper(relief, ink)
    paper_lit = albedo * shade[..., None]
    ink_color = np.array(PRINTOUT_INK, np.float32) ** 2.2 * ink_shade[..., None]
    image = paper_lit * (1 - ink[..., None]) + ink_color * ink[..., None]
    image += PRINTOUT_SHEEN * (sheen * ink)[..., None] * np.array([0.95, 0.97, 1.0], np.float32)

    # Lint from the ribbon: nylon fibers on the paper near the strikes
    lint = fibers(PHOTO_RENDER, rng, 16, (0.2 * mm, 0.9 * mm), (0.025 * mm, 0.040 * mm), (110, 200))
    near = np.zeros((height, width), np.float32)
    for x_dot, y_dot, *_ in dots[::6]:
        near[int(max(y_dot - 260, 0)) : int(y_dot + 260), int(max(x_dot - 260, 0)) : int(x_dot + 260)] = 1
    lint = lint * near * 0.75
    image = image * (1 - lint[..., None]) + (ink_color * 1.4 + 0.012) * lint[..., None]

    # To the display, then the camera
    image = np.clip(image, 0, 1) ** (1 / 2.2)
    image, radius = photograph(image, mm, PRINTOUT_CAMERA)
    image = printout_lens(image, radius, rng)

    # A gentle curve, and out
    image = np.clip(image, 0, 1)
    image = image * image * (3 - 2 * image) * 0.35 + image * 0.65
    picture = Image.fromarray((image * 255).astype(np.uint8))

    return picture if size == PHOTO_OUTPUT else picture.resize(size, Image.LANCZOS)


# =============================================================================
# DotMatrix-Presentation.jpg: the photograph of a screen
# =============================================================================

# The word glows in amber on a dark editor, above a few lines of Rust in
# DotMatrix Code, with syntax colors and the ligatures for -> and =>.
#
# It is rendered in HDR: the light the screen emits (an LCD, every pixel three
# stripes of red, green and blue in a black matrix), the perspective, the depth
# of field, the glare of the lens, the reflection of a window on the glass and
# the vignetting are all computed on scene-linear light, in floats, nothing
# clipped. The sensor integrates that light over its pixels, and only then is
# the picture tone mapped, with ACES, to display values. No step before the
# tone map clips or quantizes the light, so none can make bands, contour steps
# around the glow, or a line along the plane of focus.

PRESENTATION_WORD = ("DotMatrix", "DotMatrix Mono SemiExpanded")
PRESENTATION_CODE = [
    "fn pitch(mode: Mode) -> u8 {",
    "    match mode { Mode::Elite => 12, Mode::Pica => 10 }",
    "}",
]
PRESENTATION_CODE_FONT = "DotMatrix Code Condensed"
PRESENTATION_CODE_SCALE = 0.62      # the code, against the size of the word
PRESENTATION_CURRENT = 1            # the line of the cursor, of the code
PRESENTATION_SPAN = 0.58            # the word spans this much of the width
PRESENTATION_PIXELS_PER_DOT = 2.6   # screen pixels across a dot of the code

# The theme of the screens, with a slightly darker editor
PRESENTATION_THEME = dict(THEME, editor="#16191e", current="#1e2128")

# Less tilted than for the printout, at a wider aperture
PRESENTATION_CAMERA = Camera(word=(0.42, 0.2365), yaw=3, pitch=13, f_number=8)

# The light
PRESENTATION_EXPOSURE = 2.8         # the scene-linear light, before the tone map
PRESENTATION_GLOW = 0.09            # the glare of the lens, near
PRESENTATION_HALO = 0.04            # and wide
PRESENTATION_REFLECTION = 0.012     # a window, reflected on the glass
PRESENTATION_VIGNETTE = 0.30
PRESENTATION_SEED = 2027


def rgb_float(value):
    return np.array(rgb(value), np.float32) / 255


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


# --- The screen --------------------------------------------------------------


def presentation_scene(faces):
    """The word, and the code after an empty line, shaped with ligatures.
    Returns the lines, the scene, and the colors of the characters of every
    line."""
    word, word_font = PRESENTATION_WORD
    lines = [Line(word, faces(word_font))]
    colors = [[rgb_float(PRESENTATION_THEME["amber"])] * len(word)]
    scale = PRESENTATION_CODE_SCALE
    for index, text in enumerate(PRESENTATION_CODE):
        lines.append(Line(text, faces(PRESENTATION_CODE_FONT), 1 + (index + 1.3) * scale, scale, ("calt",)))
        colors.append([rgb_float(color) for run, color, _ in highlight(text) for _ in run])

    return lines, lay_out(lines, PRESENTATION_SPAN), colors


def framebuffer(lines, scene, colors, pixel):
    """The screen at the resolution of its pixels: the editor background, the
    current line, the cursor, and the dots, antialiased as a renderer would.
    In sRGB values, as an application draws them."""
    W, H = PHOTO_RENDER
    fw, fh = int(W / pixel) + 2, int(H / pixel) + 2
    fb = np.zeros((fh, fw, 3), np.float32) + rgb_float(PRESENTATION_THEME["editor"])

    # The current line, and the cursor at its end
    line = lines[1 + PRESENTATION_CURRENT]
    unit = scene.unit * line.scale
    baseline = scene.y + line.baseline * scene.pitch
    top = int((baseline - LINE_TOP * unit) / pixel)
    bottom = int((baseline - LINE_BOTTOM * unit) / pixel)
    fb[top:bottom] = rgb_float(PRESENTATION_THEME["current"])
    x = int((scene.x + line.face.width(line.text, UNITS_PER_EM) * unit) / pixel)
    fb[top + 1 : bottom - 1, x : x + 2] = rgb_float(PRESENTATION_THEME["amber"])

    # The dots, at 4x4 samples per pixel for coverage
    samples = 4
    for x, y, r, number, index in scene.dots:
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
        fb[y0:y1, x0:x1] = patch * (1 - cover) + colors[number][index] * cover

    return fb


def panel(fb, pixel):
    """The light the LCD emits, scene-linear, at render resolution: every
    pixel three vertical stripes, red, green and blue, in a black matrix."""
    W, H = PHOTO_RENDER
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


# --- The camera, on light ----------------------------------------------------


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


def blur_light(image, sigma):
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


def screen_lens(image, radius):
    """Depth of field, glare, chromatic aberration, a reflection on the glass
    and vignetting."""
    height, width, _ = image.shape
    image = depth_of_field(image, radius, blur_light)

    # Glare: a little of all the light spreads, near and wide
    image = (1 - PRESENTATION_GLOW - PRESENTATION_HALO) * image + PRESENTATION_GLOW * blur_light(image, 24) + PRESENTATION_HALO * blur_light(image, 100)

    # Chromatic aberration: the red image is a little larger
    red = Image.fromarray(np.ascontiguousarray(image[..., 0]))
    image[..., 0] = np.asarray(magnify(red, 0.0006), np.float32)
    image = np.clip(image, 0, None)

    # A soft reflection of a window on the glass, from the top right
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float32)
    window = np.exp(-(((xs / width - 0.85) / 0.35) ** 2 + ((ys / height - 0.05) / 0.30) ** 2))
    image += (PRESENTATION_REFLECTION * window)[..., None] * np.array([0.85, 0.92, 1.0], np.float32)

    # Vignetting
    r = np.hypot((xs / width - 0.5) * 2, (ys / height - 0.5) * 2) / math.sqrt(2)
    image *= (1 - PRESENTATION_VIGNETTE * r**2)[..., None]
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


# --- The picture -------------------------------------------------------------


def presentation_image(faces, size):
    rng = np.random.default_rng(PRESENTATION_SEED)
    lines, scene, colors = presentation_scene(faces)
    code_dot = 2 * lines[0].face.radius * scene.unit * PRESENTATION_CODE_SCALE
    pixel = code_dot / PRESENTATION_PIXELS_PER_DOT
    image = panel(framebuffer(lines, scene, colors, pixel), pixel)
    image, radius = photograph(image, scene.mm, PRESENTATION_CAMERA)
    image = screen_lens(np.clip(image, 0, None), radius)
    image = sensor(image, size, rng)
    display = linear_to_srgb(aces(image * PRESENTATION_EXPOSURE))

    # Dithered to 8 bits, so that not even the quantization makes bands
    display = display * 255 + rng.uniform(-0.5, 0.5, display.shape) + rng.uniform(-0.5, 0.5, display.shape)

    return Image.fromarray(np.clip(np.round(display), 0, 255).astype(np.uint8))


# =============================================================================
# Main
# =============================================================================


class Output(NamedTuple):
    """An image: its file, what builds it (from the fonts and, for a
    photograph, its size), and the options it is saved with."""

    file: str
    build: Callable
    photograph: bool = False
    options: dict = {}


IMAGES = {
    "code": Output("DotMatrix-Code.png", code_image),
    "ligatures": Output("DotMatrix-Ligatures.png", ligatures_image),
    "legibility": Output("DotMatrix-Legibility.png", legibility_image),
    "terminal": Output("DotMatrix-Terminal.png", terminal_image),
    "sample1": Output("DotMatrix-Sample1.jpg", mono_image),
    "sample2": Output("DotMatrix-Sample2.jpg", sans_image),
    "sample3": Output("DotMatrix-Sample3.jpg", character_set_image),
    "printout": Output("DotMatrix-Printout.jpg", printout_image, photograph=True),
    "presentation": Output("DotMatrix-Presentation.jpg", presentation_image, photograph=True,
                           options={"subsampling": 0}),
}


def main():
    parser = argparse.ArgumentParser(description="Builds the images of the DotMatrix documentation.")
    parser.add_argument("--fonts", type=Path, default=FONTS_PATH,
                        help="the folder of the static .ttf fonts, or of the UFO masters of a build")
    parser.add_argument("--output", type=Path, default=OUT_PATH, help="the folder of the images")
    parser.add_argument("--only", choices=IMAGES, nargs="+", help="build only these images")
    parser.add_argument("--width", type=int, default=1920,
                        help="the width of the photographs; they are rendered at 3840")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    faces = Faces(args.fonts)
    photo_size = (args.width, args.width * PHOTO_OUTPUT[1] // PHOTO_OUTPUT[0])
    for name in args.only or IMAGES:
        output = IMAGES[name]
        image = output.build(faces, photo_size) if output.photograph else output.build(faces)
        path = args.output / output.file
        options = dict(output.options, quality=JPG_QUALITY) if path.suffix == ".jpg" else output.options
        image.save(path, optimize=True, **options)
        print(f"{path.name}: {image.width}x{image.height}")


if __name__ == "__main__":
    main()
