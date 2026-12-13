# Releases

## 2.000

* The fonts are in two groups: **DotMatrix Mono**, the monospace fonts, which were DotMatrix, and **DotMatrix Sans**, the proportional fonts, which were DotMatrix Var.
* Corrected the pitches to those of the Epson FX-80, and gave Pica the real 1.2:1 aspect of its dots. **DotMatrix Mono** is now Elite (12 cpi, 0.6 em wide at 10 pt, the cell of the common coding fonts), which was DotMatrix SemiCondensed. Pica (10 cpi) is now **DotMatrix Mono SemiExpanded**, which was DotMatrix Expanded. Compressed (17.16 cpi) is now **DotMatrix Mono Condensed**.
* The fonts are named by their width, not by the number of strikes. **Duo** is now Expanded, ExtraExpanded or UltraExpanded, with unchanged pitches and shapes.
* Dropped **Duo UltraCondensed** and **Quad**, the Emphasized modes, which strike every dot twice side by side: Bold makes the text heavier.
* The dots are 1.10 of a row, bigger than the pins of the printer, so that the ink of Regular and Bold matches the common coding fonts.
* Regular is weight 400 and Bold is weight 700.
* Combining marks have zero advance and attach to their base letters.
* The mark anchors are placed by rule from the `.kbitx` sources (`scripts/build-anchors.py`), so that the marks attach to every letter in the strings Shaperglot checks. `documentation/DotMatrix-anchor-test.txt` shows every anchor, to check them in a font viewer such as FontDrop!.
* New specimen and presentation images, built by `documentation/build-specimen.py` (`make images`).
* Updated bdf2ufo to 1.8.
* The build converts the `.kbitx` sources with `scripts/kbitx2bdf.py` and runs with `make build`. Added `build-wsl.sh`.
* Added a [glyph viewer](https://gissio.github.io/font_DotMatrix) of DotMatrix Mono Regular (`index.html`), updated by `scripts/update-index.py` on `make build`.
* The Google Fonts description is now the article `documentation/ARTICLE.en_us.html`, updated to this release, with the specimen images.

## 1.001

* Updated bdf2ufo to 1.1.

## 1.000

* Initial release.
