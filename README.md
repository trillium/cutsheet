# cutsheet

Find out how a printer and cutter really treat your paper: where the cards land on the sheet, how far
the cut shifts and turns, whether the printer rescales, and how far the backs sit from the fronts.

`cutsheet` prints a sheet covered in small codes. Photograph the sheet, or the cards cut from it, and
it reads where each piece came from and writes a profile your layout program can use.

**Limits.** Tested on simulated photos only: no real print, cutter or camera has been used yet. It
needs about 220 pixels per inch of card, and a dark surface under the paper. Cut cards must be 2 in or
more each way: a smaller card may hold too few codes to be read, and may miss the sheet number.

| The sheet | A photo of cut cards | The reading |
| --- | --- | --- |
| ![A letter-size page covered edge to edge in small black square codes](docs/sheet.png) | ![Ten white code-covered cards lying at slight angles on a dark surface](docs/photo.jpg) | ![The same photo with each card outlined in green, its corners dotted red and its row and column labelled](docs/reading.jpg) |

The photo in the middle is simulated from the sheet, as all of the tests are.

## In a browser

**<https://trillium.github.io/cutsheet/>** reads your photos with nothing to install, on a phone or a computer.
Say what is in the photo, add the front and, if you like, the back, each from the camera or from your
photos, and press *Check print area*. The page runs this same package in your browser, so the photos stay
on your device. The first visit downloads about 20 MB.

It reads the built-in layouts and paper sizes. For [your own layout](#your-own-layout), or to make the
sheets, install the command.

## Install

```bash
pip install "git+https://github.com/trillium/cutsheet@v0.1.0"
```

Python 3.10 or later. It is not on PyPI.

## 1. Make the sheets

```bash
cutsheet sheets                                  # every built-in paper size
cutsheet sheets --paper 8.5x11 --sheet-number 2  # one paper, with a pale number
```

Each PDF has two pages, front and back. The page is covered in ArUco codes drawn as vector paths: the
`4x4_1000` family on the front and `5x5_1000` on the back, so a photo shows which side it is. Gray
labels mark each whole inch. Print it two-sided at 100 percent, and have it cut the way you plan to order.

## 2. Photograph

Lay the cut cards face up on a dark surface and photograph them from straight above. Then keep the
phone where it was, turn each card over **along its long side, where it lies**, and photograph again.
That is how the duplex flip is read. Square cards and square sheets have no long side, so their flip is
read from where they lie if that can tell; otherwise the reading says it assumed it, and you pass `--flip`. Leave at least 0.2 in between cards, and photograph one sheet's
cards at a time.

For a home printer with no cutter, photograph the whole uncut sheet the same way, one photo per side.

## 3. Read

```bash
cutsheet read --front front.jpg --back back.jpg --layout 8.5x11_5r2c
cutsheet read --uncut --paper 8.5x11 --front front.jpg --back back.jpg
```

This writes `report.json`, overlay pictures and `profile.json` into `cutsheet-read/` (change with
`--out` and `--profile`). The profile is written only when the read succeeded; otherwise the command
exits 1 and leaves an earlier profile alone. A photo it cannot use at all exits 2.

The simulated shop in the pictures cut at 0.771, 0.525 in, and laid its back art 0.012 in right, 0.008 in
down and turned 0.3 degrees. The reading gives the cut, and the correction that undoes the back:

```text
front: 10 cards, back: 10 cards
profile: {"margin_x": 0.7717, "margin_y": 0.5244, "col_gap": 0.0122, "row_gap": 0.0058, "flip": "top-bottom",
          "scale": 0.9999, "back_shift_x": -0.0121, "back_shift_y": -0.008, "back_turn_deg": -0.2987}
```

| Profile key | Meaning (inches, degrees) |
| --- | --- |
| `margin_x`, `margin_y` | where the first card's top-left corner was cut, in inches of the printed art |
| `col_gap`, `row_gap` | waste between cards |
| `flip` | `top-bottom` or `left-right` |
| `scale` | printer scaling of the art, 1.0 is exact |
| `back_shift_x`, `back_shift_y`, `back_turn_deg` | the correction for the back page |

The margin and gap keys are `null` for an uncut sheet, and the back keys are `null` without a back photo.

**Correcting the back.** Before printing, turn the back page's art by `back_turn_deg` about the centre
of the sheet (positive is clockwise as you look at the page), then move it `back_shift_x` right and
`back_shift_y` down.

`--slot-nudge` adds `nudge_front_x/y` and `nudge_back_x/y`, for a program that places cards at the
margins and counts back slots from the other side. The nudge holds the shift only, not the turn.

## Your own layout

Built in: `8.5x11_4r2c`, `8.5x11_5r2c`, `11x17_7r2c`, `11x17_4r4c`, `12x18_8r3c`, `12x18_7r3c` and
`13x19_5r5c`, all 3.5 x 2 in cards. Give `--layout` a JSON file for anything else; lengths are inches:

```json
{ "paper": [9, 12], "cols": 2, "rows": 2, "card": [2.5, 3.5], "gap": [0.4, 0.3] }
```

`margin` (`[x, y]` of the first card's corner) is optional; without it the grid is centred. A layout
needs at least two columns and two rows, and cards of 2 in or more each way.

## Development

```bash
git config core.hooksPath .githooks
make check
```

The page is `web/` plus the package, put together by `scripts/build_site.py`. To try it, and to run its
journey in the two browser engines phones use:

```bash
uv run python scripts/build_site.py && python3 -m http.server --directory _site
uv sync --group browser && uv run playwright install chromium webkit
uv run --group browser pytest tests/test_page_journey.py
```

A push to `main` publishes the page once that journey passes.

Rules and their enforcement are in [ENFORCEMENT.md](ENFORCEMENT.md). MIT licence.
