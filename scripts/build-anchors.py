#!/usr/bin/env python3
# Builds the mark anchors of a DotMatrix base font by rule, from its .kbitx
# source, and writes them as YAML, in the pixels of the base font: x is the
# column of the 12-column cell (the marks are drawn one cell to the left, so
# their columns are negative), y the row above the baseline. Every anchor comes
# from here: scripts/build-dotmatrix-sources.py moves the columns to each dot
# layout and passes the anchors to bdf2ufo, which keeps custom anchors as they
# are.
#
# Marks: each mark is drawn where it sits on "o", one cell to the left. Its
# mark anchor ("_top", ...) is the base anchor of "o", one cell to the left; a
# mark at the center (the overlays, dagesh) has its anchor on its middle row
# (the lower one of two), an ogonek or a horn mark at the pixel that touches
# the letter. Marks above and below also get a base anchor of their own, so
# that a second mark stacks on them with one blank row in between.
#
# Letters (Latin, Greek, Cyrillic, the small caps) get, around their pixels:
#   top       centred, one blank row above them
#   bottom    centred, one blank row below them
#   topRight  on the right pixel, one blank row above them
#   center    centred, on the middle row above the baseline
#   ogonek    (Latin) one pixel left of the rightmost pixel of the lowest row,
#             or one pixel right of a stem alone on that row (a pixel that
#             goes on straight up)
#   horn      (Latin) one pixel right of the pixels, on the top row; one more
#             when the right stem reaches the top row
# Hebrew letters get the anchors of the Hebrew points: as on "o" (one blank
# row above the x-height, below the baseline, on the middle row), centred or
# aligned with the left (topLeft) or right (topRight) pixel. The dotted circle
# gets every anchor, and the spaces take its anchors.
#
# Then every character drawn as a base and a mark in its precomposed glyph
# (such as "ĵ", "ǖ", "≮") moves the base's anchor to where the mark is drawn:
# the first glyph with a mark on the axis of the letter (a circumflex, a dot
# below), else with an acute, else with another mark. The accented "i" and "j"
# are drawn on the dotless letters, and some letters with another mark than
# their decomposition (DRAWN_DECOMPOSITIONS). A letter with a horn (Ơ ơ Ư ư)
# takes the anchors of its base letter, as the horn sits out of the way of the
# other marks.
#
# The overrides file replaces any of these, per glyph and anchor.
#
# With --test, it also writes a text file that shows every anchor, to check
# them in a font viewer: every letter with one mark per anchor, every mark,
# and the strings Shaperglot checks (if shaperglot is installed).
#
# (C) 2026 Gissio
#
# License: MIT

import argparse
import os
import re

import yaml
from fontTools import agl
from fontTools import unicodedata as fonttools_unicodedata
from kbitfont import KbitFont

try:
    import unicodedata2 as unicodedata
except ImportError:
    import unicodedata

# The width of a character cell
CELL_WIDTH = 12

# The anchor of each mark
MARK_ANCHORS = {
    chr(code): anchor
    for first, last, anchor in (
        (0x0300, 0x0314, "top"),
        (0x0315, 0x0315, "topRight"),
        (0x0316, 0x0319, "bottom"),
        (0x031A, 0x031A, "top"),
        (0x031B, 0x031B, "horn"),
        (0x031C, 0x0327, "bottom"),
        (0x0328, 0x0328, "ogonek"),
        (0x0329, 0x0333, "bottom"),
        # The overlays: tildes, strokes and solidi through the letter
        (0x0334, 0x0338, "center"),
        (0x0339, 0x033C, "bottom"),
        (0x033D, 0x0344, "top"),
        (0x0345, 0x0345, "bottom"),
        (0x0346, 0x0346, "top"),
        (0x0347, 0x0349, "bottom"),
        (0x034A, 0x034C, "top"),
        (0x034D, 0x034E, "bottom"),
        (0x0350, 0x0352, "top"),
        (0x0353, 0x0356, "bottom"),
        (0x0357, 0x0357, "top"),
        (0x0358, 0x0358, "topRight"),
        (0x0359, 0x035A, "bottom"),
        (0x035B, 0x035B, "top"),
        (0x035C, 0x035C, "bottom"),
        (0x035D, 0x035E, "top"),
        (0x035F, 0x035F, "bottom"),
        (0x0360, 0x0361, "top"),
        (0x0362, 0x0362, "bottom"),
        (0x0363, 0x036F, "top"),
        (0x0483, 0x0487, "top"),
        (0x1DC0, 0x1DC1, "top"),
        (0x1DC3, 0x1DC9, "top"),
        (0x1DCA, 0x1DCA, "bottom"),
        (0x2DE0, 0x2DFF, "top"),
        (0xA66F, 0xA66F, "top"),
        (0xA674, 0xA67D, "top"),
        (0xA69E, 0xA69F, "top"),
        (0xFE20, 0xFE26, "top"),
        (0xFE27, 0xFE2D, "bottom"),
        (0xFE2E, 0xFE2F, "top"),
        # Hebrew
        (0x05B0, 0x05B8, "bottom"),
        (0x05B9, 0x05BA, "topLeft"),
        (0x05BB, 0x05BB, "bottom"),
        (0x05BC, 0x05BC, "center"),
        (0x05BD, 0x05BD, "bottom"),
        (0x05BF, 0x05BF, "top"),
        (0x05C1, 0x05C1, "topRight"),
        (0x05C2, 0x05C2, "topLeft"),
        (0x05C4, 0x05C4, "top"),
        (0x05C5, 0x05C5, "bottom"),
        (0x05C7, 0x05C7, "bottom"),
        (0xFB1E, 0xFB1E, "top"),
    )
    for code in range(first, last + 1)
}

# The marks drawn off the axis of the letter: the acutes lean right, the others
# sit to one side. A precomposed glyph with one of them sets the anchor of its
# base only if no glyph with a mark on the axis (such as a circumflex or a dot
# below) does, and with an acute before the others.
OFF_AXIS_MARKS = {
    chr(0x0301): 1,  # Acute
    chr(0x030B): 1,  # Double acute
    chr(0x0300): 2,  # Grave
    chr(0x0303): 2,  # Tilde
    chr(0x0309): 2,  # Hook above
    chr(0x030F): 2,  # Double grave
    chr(0x0313): 2,  # Comma above
    chr(0x0314): 2,  # Reversed comma above
    chr(0x0327): 2,  # Cedilla
    chr(0x0330): 2,  # Tilde below
    chr(0x0342): 2,  # Perispomeni
    chr(0x0343): 2,  # Koronis
    chr(0x035C): 2,  # Double breve below
    chr(0x035F): 2,  # Double macron below
    chr(0x0361): 2,  # Double inverted breve
}

# The anchors of the letters of each script
SCRIPT_ANCHORS = {
    "Latn": ("top", "bottom", "topRight", "center", "ogonek", "horn"),
    "Grek": ("top", "bottom", "topRight", "center"),
    "Cyrl": ("top", "bottom", "topRight", "center"),
    "Hebr": ("top", "bottom", "topLeft", "topRight", "center"),
}
# The dotted circle, which takes every anchor, and the spaces, which take its
# anchors: Unicode shows a mark on its own on them, as Shaperglot does with
# some Hebrew marks. The spaces are a full cell wide in every layout.
DOTTED_CIRCLE = chr(0x25CC)
SPACES = " " + chr(0x00A0)
# The letter the marks are drawn on
REFERENCE = "o"
# The soft-dotted letters and their dotless letters
SOFT_DOTTED = {"i": chr(0x0131), "j": chr(0x0237)}
# The letters drawn with another mark than their decomposition: the Latvian
# cedillas are commas (below, and turned above "g"), and the carons of the
# letters with an ascender are apostrophes
DRAWN_DECOMPOSITIONS = {
    chr(0x0122): "G" + chr(0x0326),
    chr(0x0123): "g" + chr(0x0312),
    chr(0x0136): "K" + chr(0x0326),
    chr(0x0137): "k" + chr(0x0326),
    chr(0x013B): "L" + chr(0x0326),
    chr(0x013C): "l" + chr(0x0326),
    chr(0x0145): "N" + chr(0x0326),
    chr(0x0146): "n" + chr(0x0326),
    chr(0x0156): "R" + chr(0x0326),
    chr(0x0157): "r" + chr(0x0326),
    chr(0x010F): "d" + chr(0x0313),
    chr(0x013D): "L" + chr(0x0313),
    chr(0x013E): "l" + chr(0x0313),
    chr(0x0165): "t" + chr(0x0313),
}
# The anchors after which a second mark stacks
STACKING_ANCHORS = ("top", "bottom", "topLeft", "topRight")

# The mark that shows each anchor of a letter in the test file: marks with no
# precomposed letters, so that every letter shows its own anchor
PROBE_MARKS = {
    "Latn": {
        "top": chr(0x030D),
        "bottom": chr(0x0329),
        "topRight": chr(0x0315),
        "center": chr(0x0335),
        "ogonek": chr(0x0328),
        "horn": chr(0x031B),
    },
    "Grek": {"top": chr(0x030D), "bottom": chr(0x0329)},
    "Cyrl": {"top": chr(0x030D), "bottom": chr(0x0329)},
    "Hebr": {
        "center": chr(0x05BC),
        "topLeft": chr(0x05B9),
        "topRight": chr(0x05C1),
        "top": chr(0x05C4),
        "bottom": chr(0x05B8),
    },
}
# The letters that show each mark in the test file (no precomposed forms)
TEST_BASES = {
    "Latn": chr(0x0254) + chr(0x0186) + DOTTED_CIRCLE,
    "Hebr": chr(0x05D1) + DOTTED_CIRCLE,
}
TEST_LINE_LENGTH = 32


def get_pixels(glyph):
    """Returns the set pixels of a glyph, as (x, y), y up from the baseline."""
    pixels = set()
    for row_index, row in enumerate(glyph.bitmap):
        y = glyph.y - 1 - row_index
        for column_index, color in enumerate(row):
            if color >= 0x80:
                pixels.add((glyph.x + column_index, y))
    return pixels


def get_anchor(pixels, anchor, script, reference):
    """Returns the position of a letter's anchor by rule, or None.

    Args:
        pixels: The pixels of the letter.
        anchor: The anchor name.
        script: The script of the letter.
        reference: The anchors of the reference letter, for Hebrew.
    """
    if not pixels:
        return None

    xs = [x for x, _ in pixels]
    ys = [y for _, y in pixels]
    left, right, bottom, top = min(xs), max(xs), min(ys), max(ys)
    center = left + (right - left + 1) // 2

    # The Hebrew points sit as on the reference letter
    if script == "Hebr":
        if anchor == "topLeft":
            return [left, reference["top"][1]]
        if anchor == "topRight":
            return [right, reference["topRight"][1]]
        return [center, reference[anchor][1]]

    if anchor == "top":
        return [center, top + 2]
    if anchor == "bottom":
        return [center, bottom - 1]
    if anchor == "topLeft":
        return [left, top + 2]
    if anchor == "topRight":
        return [right, top + 2]
    if anchor == "center":
        return [center, (max(bottom, 0) + top) // 2]
    if anchor == "ogonek":
        # On a stem alone, the ogonek leaves it to the right (as on Į), never
        # under it, where it reads as the stem going on. A stem: the pixel goes
        # on straight up, alone in its row or for two rows (not a pointed
        # bottom, as of "v", or a mark below)
        lowest = [x for x, y in pixels if y == bottom]
        above = [x for x, y in pixels if y == bottom + 1]
        if len(lowest) == 1 and (
            above == lowest
            or all((lowest[0], bottom + dy) in pixels for dy in (1, 2))
        ):
            return [lowest[0] + 1, bottom]
        return [max(lowest) - 1, bottom]
    if anchor == "horn":
        right_stem_on_top = (right, top) in pixels
        return [right + 1 + right_stem_on_top, top]
    return None


def get_mark_anchor(pixels, anchor, reference):
    """Returns the position of a mark's anchor: where the reference letter
    has the anchor, one cell to the left. An overlay sits on its middle row,
    an ogonek attaches at its top left pixel (one row up, on the letter) and a
    horn at its left pixel."""
    x, y = reference[anchor]
    x -= CELL_WIDTH
    if pixels:
        xs = [px for px, _ in pixels]
        ys = [py for _, py in pixels]
        if anchor == "center":
            y = min(ys) + (max(ys) - min(ys)) // 2
        elif anchor == "ogonek":
            top = max(ys)
            x, y = min(px for px, py in pixels if py == top), top + 1
        elif anchor == "horn":
            left = min(xs)
            x, y = left, min(py for px, py in pixels if px == left)
    return [x, y]


def get_character(key):
    """Returns the character of a glyph key (a character or a glyph name)."""
    if len(key) == 1:
        return key
    character = agl.toUnicode(key.split(".")[0])
    return character if len(character) == 1 else None


def get_script(key):
    """Returns the script of a letter, if it is one that gets anchors."""
    character = get_character(key)
    if character is None or not unicodedata.category(character).startswith("L"):
        return None
    script = fonttools_unicodedata.script(character)
    return script if script in SCRIPT_ANCHORS else None


def get_decomposition(key):
    """Returns the base and the mark a character is made of, or None. The
    soft-dotted letters are their dotless letter and the dot above, and with a
    mark above, the dotless letter and the mark, as they are drawn."""
    if len(key) != 1:
        return None
    if key in SOFT_DOTTED:
        return [SOFT_DOTTED[key], chr(0x0307)]
    if key in DRAWN_DECOMPOSITIONS:
        return list(DRAWN_DECOMPOSITIONS[key])
    decomposition = unicodedata.decomposition(key)
    if decomposition.startswith("<compat> "):
        decomposition = decomposition[9:]
    if not decomposition or decomposition.startswith("<"):
        return None
    characters = [chr(int(code, 16)) for code in decomposition.split()]
    if len(characters) != 2:
        return None
    base, mark = characters
    if base in SOFT_DOTTED and MARK_ANCHORS.get(mark) == "top":
        base = SOFT_DOTTED[base]
    return [base, mark]


def get_horn_base(key, glyphs):
    """Returns the key of the base letter of a letter with a horn (Ơ ơ Ư ư),
    or None. A small cap takes the small cap of its base letter: "o.sc", or
    the Unicode small capital."""
    character = get_character(key)
    if character is None:
        return None
    decomposition = unicodedata.normalize("NFD", character)
    if decomposition[1:] != chr(0x031B):
        return None
    base = decomposition[0]
    if len(key) == 1:
        return base if base in glyphs else None

    base_name = agl.UV2AGL.get(ord(base), f"uni{ord(base):04X}")
    if base_name + ".sc" in glyphs:
        return base_name + ".sc"
    letter_name = unicodedata.name(base).rsplit(" ", 1)[-1]
    try:
        small_capital = unicodedata.lookup(f"LATIN LETTER SMALL CAPITAL {letter_name}")
    except KeyError:
        return None
    return small_capital if small_capital in glyphs else None


def shift_pixels(pixels, shift):
    return {(x + shift[0], y + shift[1]) for x, y in pixels}


def get_mark_shift(composed, base, mark):
    """Returns how far a precomposed glyph moves a mark from where the mark
    glyph draws it, relative to the base, or None if the precomposed glyph is
    not the base and the mark, each moved."""
    if not base or not mark:
        return None
    # The base may move, and the mark may cover pixels of the base, so try
    # every shift that puts the first pixel of each on a pixel of the
    # precomposed glyph
    base_first = min(base)
    mark_first = min(mark)
    for base_x, base_y in sorted(composed):
        base_shift = (base_x - base_first[0], base_y - base_first[1])
        moved_base = shift_pixels(base, base_shift)
        if not moved_base <= composed:
            continue
        for mark_x, mark_y in sorted(composed):
            mark_shift = (mark_x - mark_first[0], mark_y - mark_first[1])
            if moved_base | shift_pixels(mark, mark_shift) == composed:
                return (mark_shift[0] - base_shift[0], mark_shift[1] - base_shift[1])
    return None


def build_anchors(font, overrides):
    """Returns the anchors of the font, by glyph key and anchor name, and the
    glyphs, by glyph key."""
    glyphs = {chr(code): glyph for code, glyph in sorted(font.characters.items())}
    for name, glyph in font.named_glyphs.items():
        if name.endswith(".sc"):
            glyphs[name] = glyph
    pixels = {key: get_pixels(glyph) for key, glyph in glyphs.items()}

    reference = {
        anchor: get_anchor(pixels[REFERENCE], anchor, "Latn", None)
        for anchor in SCRIPT_ANCHORS["Latn"] + ("topLeft",)
    }
    # The anchors of the marks the font has
    font_anchors = {anchor for mark, anchor in MARK_ANCHORS.items() if mark in glyphs}
    anchors = {}

    # Marks
    for key, anchor in MARK_ANCHORS.items():
        if key not in glyphs:
            continue
        x, y = get_mark_anchor(pixels[key], anchor, reference)
        glyph_anchors = {f"_{anchor}": [x, y]}
        if anchor in STACKING_ANCHORS and pixels[key]:
            ys = [py for _, py in pixels[key]]
            glyph_anchors[anchor] = [x, max(ys) + 2 if anchor.startswith("top") else min(ys) - 1]
        anchors[key] = glyph_anchors

    # Letters and the dotted circle
    for key in glyphs:
        if key == DOTTED_CIRCLE:
            names = SCRIPT_ANCHORS["Latn"] + ("topLeft",)
            script = "Latn"
        else:
            script = get_script(key)
            if script is None:
                continue
            names = SCRIPT_ANCHORS[script]
        glyph_anchors = {}
        for name in names:
            if name not in font_anchors:
                continue
            position = get_anchor(pixels[key], name, script, reference)
            if position is not None:
                glyph_anchors[name] = position
        if glyph_anchors:
            anchors[key] = glyph_anchors

    # The bases of the precomposed glyphs: where the precomposed glyph draws
    # the mark. The first precomposed glyph sets the anchor, the marks on the
    # axis of the letter first.
    decompositions = [(key, get_decomposition(key)) for key in glyphs]
    decompositions = sorted(
        ((key, decomposition) for key, decomposition in decompositions if decomposition),
        key=lambda item: OFF_AXIS_MARKS.get(item[1][1], 0),
    )
    measured = set()
    for key, (base, mark) in decompositions:
        anchor = MARK_ANCHORS.get(mark)
        if anchor is None or base not in glyphs or mark not in glyphs or base in MARK_ANCHORS:
            continue
        if (base, anchor) in measured:
            continue
        shift = get_mark_shift(pixels[key], pixels[base], pixels[mark])
        if shift is None:
            continue
        x, y = anchors[mark][f"_{anchor}"]
        anchors.setdefault(base, {})[anchor] = [x + shift[0], y + shift[1]]
        measured.add((base, anchor))

    # The letters with a horn take the anchors of their base letter
    for key in glyphs:
        base = get_horn_base(key, glyphs)
        if base is None or key not in anchors:
            continue
        for name, position in anchors.get(base, {}).items():
            if name != "horn":
                anchors[key][name] = list(position)

    # The spaces take the anchors of the dotted circle
    if DOTTED_CIRCLE in anchors:
        for key in SPACES:
            if key in glyphs:
                anchors[key] = {name: list(position) for name, position in anchors[DOTTED_CIRCLE].items()}

    # Overrides
    for key, glyph_anchors in overrides.items():
        if key not in glyphs:
            raise ValueError(f"Overrides for missing glyph '{key}'")
        anchors.setdefault(key, {}).update({name: list(position) for name, position in glyph_anchors.items()})

    return anchors, glyphs


def is_hebrew(character):
    return 0x0590 <= ord(character) <= 0x05FF or 0xFB1D <= ord(character) <= 0xFB4F


def get_label(key):
    if len(key) != 1:
        return key
    if ord(key) <= 0xFFFF:
        return f"\\u{ord(key):04x}"
    return f"\\U{ord(key):08x}"


def write_anchors(path, anchors, overrides_path):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Generated by scripts/build-anchors.py from the .kbitx source and\n")
        f.write(f"# {os.path.basename(overrides_path)}. Do not edit: edit the overrides.\n")
        f.write("# Positions are in pixels of the base font, relative to the glyph's origin.\n")
        f.write("custom_anchors:\n")
        for key, glyph_anchors in anchors.items():
            character = get_character(key)
            name = unicodedata.name(character, "").lower() if character else ""
            f.write(f'  "{get_label(key)}":{" # " + name if name else ""}\n')
            for anchor, (x, y) in glyph_anchors.items():
                f.write(f'    "{anchor}": [{x}, {y}]\n')


def get_shaperglot_strings():
    """Returns the strings Shaperglot shapes to check that marks attach."""
    try:
        import shaperglot
    except ImportError:
        return None

    languages = shaperglot.Languages()
    pattern = re.compile(r"shaping the text '(.*?)'(?= and shaping|, no marks)")
    strings = set()
    for code in languages.keys():
        for check in languages[code].checks:
            for implementation in check.implementations:
                if "no marks are left unattached" in implementation:
                    strings.update(pattern.findall(implementation))
    return sorted(strings)


def write_lines(f, clusters):
    for index in range(0, len(clusters), TEST_LINE_LENGTH):
        f.write(" ".join(clusters[index : index + TEST_LINE_LENGTH]) + "\n")


def write_test(path, anchors, glyphs, family):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{family.upper()} ANCHOR TEST\n")
        f.write("Generated by scripts/build-anchors.py. A mark that sits off its\n")
        f.write("column, or that touches or overlaps its letter, shows a wrong anchor.\n\n")

        f.write("1. LETTERS: every letter with one mark per anchor\n\n")
        for script, probes in PROBE_MARKS.items():
            letters = [key for key in anchors if len(key) == 1 and get_script(key) == script]
            for anchor, mark in probes.items():
                clusters = [letter + mark for letter in letters if anchor in anchors[letter]]
                if mark in glyphs and clusters:
                    f.write(f"{script} {anchor} (U+{ord(mark):04X})\n")
                    write_lines(f, clusters)
                    f.write("\n")

        f.write("2. MARKS: every mark on a few letters, and stacked on itself\n\n")
        for anchor in dict.fromkeys(MARK_ANCHORS.values()):
            marks = [mark for mark, name in MARK_ANCHORS.items() if name == anchor and mark in glyphs]
            for script, letters in TEST_BASES.items():
                script_marks = [mark for mark in marks if is_hebrew(mark) == (script == "Hebr")]
                if not script_marks:
                    continue
                f.write(f"{script} {anchor}\n")
                for letter in letters:
                    write_lines(f, [letter + mark for mark in script_marks])
                if anchor in STACKING_ANCHORS:
                    write_lines(f, [letters[0] + mark + mark for mark in script_marks])
                f.write("\n")

        strings = get_shaperglot_strings()
        if strings:
            f.write("3. SHAPERGLOT: the strings Shaperglot checks that the font covers\n\n")
            write_lines(f, [s for s in strings if all(c in glyphs for c in s if c != chr(0x200F))])


def main():
    parser = argparse.ArgumentParser(description="Builds the mark anchors of a DotMatrix base font.")
    parser.add_argument("kbitx", help="the .kbitx source")
    parser.add_argument("overrides", help="the YAML file with the anchors that replace the rules")
    parser.add_argument("output", help="the YAML file to write")
    parser.add_argument("--test", help="the test text file to write")
    parser.add_argument("--family", default="DotMatrix", help="the family name, for the test file")
    args = parser.parse_args()

    with open(args.overrides, encoding="utf-8") as f:
        overrides = (yaml.safe_load(f) or {}).get("custom_anchors") or {}
    font = KbitFont.load_kbitx(args.kbitx)

    anchors, glyphs = build_anchors(font, overrides)
    write_anchors(args.output, anchors, args.overrides)
    if args.test:
        write_test(args.test, anchors, glyphs, args.family)


if __name__ == "__main__":
    main()
