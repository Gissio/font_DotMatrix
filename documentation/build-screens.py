#!/usr/bin/env python3
# Screen images for DotMatrix: the fonts at work on a screen, where most code is
# read today. Their counterparts, the printouts of build-specimen.py, show the
# fonts on the paper of the printer.
#
#   DotMatrix-Code.png         an editor in DotMatrix Code, with its ligatures
#   DotMatrix-Ligatures.png    the ligatures of DotMatrix Code, off and on
#   DotMatrix-Legibility.png   the characters a programmer must tell apart
#   DotMatrix-Terminal.png     a terminal in DotMatrix Mono: box drawing,
#                              blocks, Braille and Powerline
#
# The glyphs are the real glyphs of the fonts: every glyph is a composite of one
# round element glyph, so the dots, with their jitter, are read from the fonts
# and drawn as round dots. The ligatures are shaped as the calt feature of
# DotMatrix Code shapes them, by the rules bdf2ufo builds the feature from
# (scripts/bdf2ufo/calt.py); small caps and the slashed zero by the smcp, c2sc
# and zero features of the fonts.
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
import re
import sys
import types
from pathlib import Path

from PIL import Image, ImageDraw

ROOT_PATH = Path(__file__).resolve().parent.parent
FONTS_PATH = ROOT_PATH / "fonts" / "ttf"
OUT_PATH = Path(__file__).resolve().parent
BDF2UFO_PATH = ROOT_PATH / "scripts" / "bdf2ufo"

SUPERSAMPLE = 3
FRAME = (1920, 1080)  # every image: 16:9, as the specimens
UNITS_PER_EM = 2048
LINE_TOP = 1836  # The line of the fonts: 12 rows of 204 units
LINE_BOTTOM = -612
LINE_HEIGHT = (LINE_TOP - LINE_BOTTOM) / UNITS_PER_EM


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


CaltRules = load_calt()


# =============================================================================
# The fonts
# =============================================================================


class Face:
    """A font: the dots and advances of its glyphs, and its features."""

    def __init__(self, path):
        if path.suffix == ".ttf":
            self._load_ttf(path)
        else:
            self._load_ufo(path)

        self.advance = self.advances[self.cmap[ord("0")]]
        characters = {name: chr(code) for code, name in self.cmap.items()}
        unencoded = [n for n in self.advances if n.endswith((".liga", ".seq", ".num"))]
        self.calt = CaltRules(unencoded, characters) if unencoded else None
        self._dots = {}

    def _load_ttf(self, path):
        from fontTools.ttLib import TTFont

        font = TTFont(path)
        glyf = font["glyf"]
        self.cmap = font.getBestCmap()
        self.advances = {name: font["hmtx"][name][0] for name in font.getGlyphOrder()}
        element = glyf["_"]
        self.radius = (element.xMax - element.xMin) / 2
        center = ((element.xMin + element.xMax) / 2, (element.yMin + element.yMax) / 2)
        self.components = {}
        for name in font.getGlyphOrder():
            glyph = glyf[name]
            if glyph.isComposite():
                self.components[name] = [(c.glyphName, c.x, c.y) for c in glyph.components]
        self.components["_"] = [(None,) + center]

        # The single substitutions of smcp, c2sc and zero
        self.single = {}
        gsub = font["GSUB"].table if "GSUB" in font else None
        for record in gsub.FeatureList.FeatureRecord if gsub else ():
            if record.FeatureTag in ("smcp", "c2sc", "zero"):
                mapping = self.single.setdefault(record.FeatureTag, {})
                for index in record.Feature.LookupListIndex:
                    lookup = gsub.LookupList.Lookup[index]
                    for subtable in lookup.SubTable:
                        if lookup.LookupType == 7:
                            subtable = subtable.ExtSubTable
                        mapping.update(getattr(subtable, "mapping", {}))

    def _load_ufo(self, path):
        import ufoLib2

        font = ufoLib2.Font.open(path)
        self.cmap = {}
        self.advances = {}
        self.components = {}
        for glyph in font:
            self.advances[glyph.name] = glyph.width
            for code in glyph.unicodes:
                self.cmap.setdefault(code, glyph.name)
            if glyph.components:
                self.components[glyph.name] = [
                    (c.baseGlyph, c.transformation[4], c.transformation[5]) for c in glyph.components
                ]
        bounds = font["_"].getBounds(font)
        self.radius = (bounds.xMax - bounds.xMin) / 2
        self.components["_"] = [(None, (bounds.xMin + bounds.xMax) / 2, (bounds.yMin + bounds.yMax) / 2)]

        # The single substitutions of smcp and c2sc, from the features of the
        # UFO; zero is added when the font is compiled
        self.single = {"zero": {"zero": "zero.zero"} if "zero.zero" in self.advances else {}}
        features = font.features.text or ""
        for tag in ("smcp", "c2sc"):
            block = re.search(rf"feature {tag} {{(.*?)}} {tag};", features, re.S)
            self.single[tag] = dict(re.findall(r"sub (\S+) by (\S+);", block.group(1))) if block else {}

    def dots(self, name):
        """The centers of the dots of a glyph, in font units."""
        if name not in self._dots:
            dots = []
            for base, x, y in self.components.get(name, ()):
                if base is None:
                    dots.append((x, y))
                else:
                    dots += [(x + dx, y + dy) for dx, dy in self.dots(base)]
            self._dots[name] = dots

        return self._dots[name]

    def shape(self, text, features=("calt",)):
        """The glyph names of a text, one for each character (None for a
        character the font lacks)."""
        if self.calt and "calt" in features:
            shaped = self.calt.shape(text)
        else:
            shaped = [None] * len(text)

        names = []
        for character, name in zip(text, shaped):
            if name is None:
                name = self.cmap.get(ord(character))
                for tag in ("c2sc", "smcp", "zero"):
                    if tag in features and name in self.single.get(tag, {}):
                        name = self.single[tag][name]
                        break
            names.append(name)

        return names

    def width(self, text, size):
        return len(text) * self.advance * size / UNITS_PER_EM


class Faces:
    """The fonts of a folder: static .ttf fonts or the UFO masters of a build."""

    def __init__(self, path):
        self.path = path
        self.faces = {}

    def __call__(self, family, style="Regular"):
        key = family.replace(" ", "")
        candidates = [self.path / f"{key}-{style}.ttf", self.path / f"{key}-{style}" / f"{key}.ufo"]
        for candidate in candidates:
            if candidate.exists():
                if candidate not in self.faces:
                    self.faces[candidate] = Face(candidate)
                return self.faces[candidate]

        raise FileNotFoundError(f"{family} {style}: not found in {self.path}")


# =============================================================================
# The canvas
# =============================================================================


def rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


class Canvas:
    """An image, drawn at SUPERSAMPLE times its size for round dots."""

    def __init__(self, size, background):
        self.size = tuple(round(v) for v in size)
        self.image = Image.new("RGB", tuple(v * SUPERSAMPLE for v in self.size), rgb(background))
        self.draw = ImageDraw.Draw(self.image)

    def rect(self, box, fill, radius=0):
        box = [round(v * SUPERSAMPLE) for v in box]
        if radius:
            self.draw.rounded_rectangle(box, radius * SUPERSAMPLE, fill=rgb(fill))
        else:
            self.draw.rectangle(box, fill=rgb(fill))

    def circle(self, center, radius, fill):
        x, y, r = (v * SUPERSAMPLE for v in (*center, radius))
        self.draw.ellipse((x - r, y - r, x + r, y + r), fill=rgb(fill))

    def glyph(self, face, name, x, baseline, size, color):
        """Strike a glyph: x is its origin, baseline its baseline, in pixels;
        size is the size of the em in pixels."""
        scale = size / UNITS_PER_EM * SUPERSAMPLE
        r = face.radius * scale
        fill = rgb(color)
        x0, y0 = x * SUPERSAMPLE, baseline * SUPERSAMPLE
        for dx, dy in face.dots(name):
            cx, cy = x0 + dx * scale, y0 - dy * scale
            self.draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill)

    def text(self, face, text, x, baseline, size, colors, features=("calt",)):
        """Strike a text, in one color or one color for each character.
        Returns the x of its end."""
        if isinstance(colors, str):
            colors = [colors] * len(text)
        for name, color in zip(face.shape(text, features), colors):
            if name is None:
                name = ".notdef"
            self.glyph(face, name, x, baseline, size, color)
            x += face.advances.get(name, face.advance) * size / UNITS_PER_EM

        return x

    def save(self, path):
        image = self.image.resize(self.size, Image.LANCZOS)
        image.save(path, optimize=True)
        print(f"{path.name}: {image.size[0]}x{image.size[1]}")


# =============================================================================
# The colors: a dark theme, with the amber of a terminal of the 1980s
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

CODE = r"""// A print queue for a 9-pin printer: one line at a time.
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


def code_image(faces, out_path):
    """An editor filling the frame: a sidebar with the files, the code in the
    size that fits the height of the frame."""
    regular = faces("DotMatrix Code", "Regular")
    italic = faces("DotMatrix Code", "Italic")

    width, height = FRAME
    lines = CODE.splitlines()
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

    canvas.save(out_path / "DotMatrix-Code.png")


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


def ligatures_image(faces, out_path):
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

    canvas.save(out_path / "DotMatrix-Ligatures.png")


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


def legibility_image(faces, out_path):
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

    canvas.save(out_path / "DotMatrix-Legibility.png")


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


def terminal_image(faces, out_path):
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

    canvas.save(out_path / "DotMatrix-Terminal.png")


# =============================================================================
# Main
# =============================================================================

IMAGES = {
    "code": code_image,
    "ligatures": ligatures_image,
    "legibility": legibility_image,
    "terminal": terminal_image,
}


def main():
    parser = argparse.ArgumentParser(description="Builds the DotMatrix screen images.")
    parser.add_argument(
        "--fonts", type=Path, default=FONTS_PATH,
        help="the folder of the .ttf fonts, or of the UFO masters of a build",
    )
    parser.add_argument("--output", type=Path, default=OUT_PATH, help="the folder of the images")
    parser.add_argument("--only", choices=IMAGES, nargs="*", help="build only these images")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    faces = Faces(args.fonts)
    for name, build in IMAGES.items():
        if not args.only or name in args.only:
            build(faces, args.output)


if __name__ == "__main__":
    main()
