![A macro photograph of a screen: the word DotMatrix glowing in amber dots on a dark editor, above Rust code in DotMatrix Code with syntax colors and the -> and => ligatures](documentation/DotMatrix-Presentation.jpg)

# DotMatrix

**[Browse all glyphs →](https://gissio.github.io/font_DotMatrix)**

**DotMatrix** is a programming font struck dot by dot. It is drawn on the grid of the 9-pin print head of the Epson FX-80, and every dot keeps the wobble of a real printout, yet it is made for the screen: it has the 0.6 em cell of the common coding fonts, characters that are easy to tell apart, programming ligatures, an italic for comments, and the box drawing, blocks, Braille and Powerline symbols of terminal programs.

## Why DotMatrix for code

* **It fits your editor.** DotMatrix Mono is 0.6 em wide, the width of the common coding fonts, and its line height is 1.2 em, so it fits the column and line settings of editors and terminals.
* **Every character is distinct.** The zero is dotted, and a slashed zero is a feature away; one, ell, capital I and the bar all differ, and so do the quotes, the grave accent and the points.
* **Programming ligatures.** DotMatrix Code draws operators such as `->`, `=>`, `!=`, `===`, `<=`, `::` and `|>` as one sign, and joins arrows and lines of any length. Each glyph stays in its cells, so the columns line up.
* **An italic of its own**, drawn on the dot grid, so that comments stand apart from the code.
* **For terminals too.** Box drawing, block elements and eighth blocks, Braille patterns, Powerline symbols and the Symbols for Legacy Computing, for prompts, progress bars, graphs and text interfaces.
* **4,918 characters**, for code and text in Latin, Greek, Cyrillic, Armenian and Hebrew, with mathematical operators, arrows and technical symbols.
* **The ink of a coding font.** The dots are a little bigger than the pins of the printer, as the ink of the ribbon spreads, so the strokes are continuous and Regular and Bold have the weight of fonts such as JetBrains Mono, while the dotted look stays.

![A Rust program in an editor, set in DotMatrix Code: syntax colors, italic comments, and ligatures for ->, =>, <=, :: and ==](documentation/DotMatrix-Code.png)

![DotMatrix Code, with ligatures off and on: arrows, comparisons, logic, comments, lines and numbers](documentation/DotMatrix-Ligatures.png)

![The characters a programmer must tell apart, in DotMatrix Mono: 0Oo, 1lI|i!, 5S, 2Z, 8B, rn and m, 6b9q, points, quotes, dashes and brackets; the slashed zero, small caps, and the italic](documentation/DotMatrix-Legibility.png)

![A terminal in DotMatrix Mono: a Powerline prompt, a test run, CPU bars in eighth blocks, a print queue in a box, and a Braille graph](documentation/DotMatrix-Terminal.png)

## Setting up

The built fonts are in `fonts/`: `ttf` (TrueType outlines) and `otf` (CFF outlines) for desktop applications, and `webfonts` (`.woff2`) for the web. Install the families you want, then pick **DotMatrix Code** for ligatures, or **DotMatrix Mono** for none.

**VS Code** (`settings.json`). VS Code turns ligatures off unless you turn them on:

```json
{
  "editor.fontFamily": "'DotMatrix Code', monospace",
  "editor.fontLigatures": true,
  "terminal.integrated.fontFamily": "DotMatrix Mono"
}
```

For the slashed zero as well, list the features: `"editor.fontLigatures": "'calt', 'zero'"`.

**JetBrains IDEs**: Settings → Editor → Font: choose DotMatrix Code and check *Enable ligatures*.

**Terminals**:

| Terminal         | Setting                                                   |
| ---------------- | --------------------------------------------------------- |
| Windows Terminal | `"font": { "face": "DotMatrix Mono" }` in the profile     |
| Kitty            | `font_family DotMatrix Mono`                              |
| Alacritty        | `normal = { family = "DotMatrix Mono" }` under `[font]`   |
| WezTerm          | `config.font = wezterm.font("DotMatrix Code")`            |
| Ghostty          | `font-family = DotMatrix Code`                            |

**The web**: each style is a font of its own:

```css
@font-face {
  font-family: "DotMatrix Code";
  src: url("fonts/webfonts/DotMatrixCode-Regular.woff2") format("woff2");
}

code {
  font-family: "DotMatrix Code", monospace;
  line-height: normal;
}
```

The line height of the fonts is 12 rows, 1.2 em: the 6 lines per inch of the printer. Editors and browsers that use the line height of the font get it without any setting.

## The fonts

DotMatrix comes in three groups: **DotMatrix Mono**, the monospace fonts, **DotMatrix Code**, DotMatrix Mono with programming ligatures, and **DotMatrix Sans**, the same letters in the printer's proportional mode. Each has 6 families, one for each pitch of the printer, in 4 styles: 72 fonts in all. You pick the mode by picking the family.

| Epson FX-80 mode    | Pitch (cpi) | Family                                 | Use it for                         |
| ------------------- | ----------- | -------------------------------------- | ---------------------------------- |
| Elite               | 12          | **DotMatrix Mono**                     | Code editors and terminals         |
| Pica                | 10          | DotMatrix Mono SemiExpanded            | The default look of the printer    |
| Compressed          | 17.16       | DotMatrix Mono Condensed               | Dense listings                     |
| Expanded Compressed | 8.58        | DotMatrix Mono Expanded                | Headlines and banners              |
| Expanded Elite      | 6           | DotMatrix Mono ExtraExpanded           | Headlines and banners              |
| Expanded Pica       | 5           | DotMatrix Mono UltraExpanded           | Headlines and banners              |
| Ligatures           |             | **DotMatrix Code**, in the same widths | Programming, with ligatures        |
| Proportional        |             | **DotMatrix Sans**, in the same widths | Running text that reads as typeset |

The plain **DotMatrix Mono** is Elite: at 10 pt it is 0.6 em wide, the cell of the common coding fonts. The names use the width words of the OpenType width classes, as ranks rather than exact percentages.

The styles are Regular, Bold, Italic and Bold Italic. **Bold** is the printer's double strike: the second strike is half a row lower.

## Features

* **4,918 characters**:
  * **Text**: Latin, with the Google Fonts Latin sets (Kernel, Core, Plus, Vietnamese, African, PriAfrican and Beyond); Greek, monotonic and polytonic (Greek Core, Plus and Pro); Cyrillic (Cyrillic Core, Plus and Pro); Armenian; and Hebrew, with points.
  * **Computing**: the Epson FX-80 character set, DOS code pages 437 and 850, box drawing, block elements, Braille patterns, Powerline symbols, control pictures, OCR characters, and the Symbols for Legacy Computing with their Supplement.
  * **Symbols**: arrows, mathematical operators, technical symbols, number forms, enclosed letters and numbers, geometric shapes, dingbats and other symbols.

  As on the printer, the italic styles slant the text characters, while the graphic characters (box drawing, blocks, shapes, arrows, math symbols) and the Hebrew letters stay upright.
* **Programming ligatures** (DotMatrix Code): operators such as `->`, `=>`, `!=`, `===`, `<=`, `::`, `|>` and `<!--` are drawn as one sign, and arrows and lines of any length (`<---->`, `|====|`, `####`) join up, through the `calt` feature, as in Tiny5 Code. Each glyph stays in its cells, so the columns line up. Turn `calt` off in your editor to see the plain characters.
* **Slashed zero**: the zero is dotted; the `zero` feature slashes it.
* **Small caps**: the `smcp` and `c2sc` features turn Latin and Cyrillic letters into small capitals, five rows high.
* **Dot jitter**: subtle, controlled irregularities simulate the mechanical variance of the print head, reproducing the wobble of real dot matrix output.
* **The ink of a coding font**: the dots are 1.10 of a row, bigger than the pins of the printer, as the ink of the ribbon spreads, so that Regular and Bold have the ink of the common coding fonts, such as JetBrains Mono. Neighbouring dots overlap a little, so the strokes are continuous and the dotted look stays.

## The printer behind it

![A macro photograph of a printout on greenbar paper: the word DotMatrix, and an Applesoft BASIC listing in small print](documentation/DotMatrix-Printout.jpg)

DotMatrix began as a revival of 1980s dot matrix printing. Inspired by the Epson FX-80, it recreates the texture, rhythm and mechanical imperfections of inked pins striking paper, and it is just as much at home in retro interfaces, ASCII and ANSI art, and printouts on greenbar paper.

For the true scale of the printer, use the font at **10 pt**: a row of dots is then 1/72 inch, the spacing of the 9 pins of the print head.

![DotMatrix Mono, in its six widths, printed on greenbar paper](documentation/DotMatrix-Sample1.jpg)
![DotMatrix Sans, in its six widths, printed on greenbar paper](documentation/DotMatrix-Sample2.jpg)
![The character set, a line per script and block, printed on greenbar paper](documentation/DotMatrix-Sample3.jpg)

## Build

To build the fonts from source, you need Python 3.10+, `pip`, `virtualenv` and `make`. Then run:

```bash
make build
```

The fonts are placed in `fonts/`, and the glyph table of the glyph viewer (`index.html`) is updated from DotMatrix Mono Regular. Other targets:

* `make images`: builds the images in `documentation/`: the screens (`build-screens.py`), the printouts and the photograph of a printout (`build-specimen.py`), and the photograph of a screen (`build-presentation.py`).
* `make test`: tests the fonts with fontspector.
* `make clean`: removes the venv and the generated files.

On Windows, run `./build-wsl.sh` from WSL, with the make targets you want (`build` by default, for example `./build-wsl.sh images`): it runs make in a copy on the Linux filesystem, which is much faster than building under `/mnt`, and copies the fonts, `index.html` and the images back.

## Designer

**Stefan Schmidt** is an electrical engineer with graduate studies in signal processing, as well as a background in artistic practices and sociology. His work explores the intersection of perception, technology, and material systems—bridging the virtual and the physical through experimental design.

Learn more: [http://www.stefanschmidtart.com](http://www.stefanschmidtart.com)

## License

This project is licensed under the **SIL Open Font License, Version 1.1**.
Full text and FAQ: [https://scripts.sil.org/OFL](https://scripts.sil.org/OFL)
