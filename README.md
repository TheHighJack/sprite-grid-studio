# Sprite Grid Studio

Sprite Grid Studio generates pixel-perfect JSON data from spritesheets whose source grid cells are larger than the character they contain. It analyzes every frame, detects the visible pixels, and creates a stable crop large enough to contain the entire animation without jitter.

The original PNG files are never modified. Exported JSON files keep the exact source filename, so existing game references continue to work.

## Features

- alpha-based detection, including indexed PNG files with palette transparency;
- opaque-background fallback with adjustable color tolerance;
- source-grid inference, including JSON files that already contain trimmed rectangles;
- one lossless crop shared by every frame in an animation;
- independent alpha threshold and padding on all four sides;
- editable `meta.frame_size` scaler that does not alter frame rectangles;
- optional W:H aspect-ratio lock;
- separate crop, scaler, and footprint for idle, walk, attack, or any other animation;
- `Lossless` and `Match Boss` presets;
- grid-based or feet-pivot alignment;
- optional shared cell across every animation for the same character;
- manual grid and pivot correction;
- continuous preview of one animation or every loaded animation;
- bulk loading of all matching `PNG + JSON` pairs in a character folder;
- atomic character switching: the current list is replaced only after the new folder passes validation;
- source-grid, detected-content, and exported-cell overlays;
- `.sgs.json` project files;
- atomic exports with overwrite protection;
- export dialogs that start in the selected source JSON folder;
- GUI and CLI powered by the same analysis engine.

## Quick start on macOS

Sprite Grid Studio requires Python 3.10 or later with Tkinter and Pillow.

If Pillow is already installed, double-click:

```text
launch.command
```

The normal launch starts with an empty session. No examples, projects, or source files are opened automatically.

On first launch, macOS may require right-clicking `launch.command` and selecting **Open**.

Alternatively, run it from Terminal:

```bash
cd /path/to/sprite-grid-studio
python3 -m pip install -r requirements.txt
python3 run.py
```

You can also open one or more animations immediately:

```bash
python3 run.py idle.png walk.png attack.png
```

Each JSON file should share its PNG filename. If it cannot be found automatically, the GUI asks you to select it.

## Recommended character workflow

1. Click **+ PNG** and select idle, walk, attack, and the other actions together.
2. Choose **Shared character cell** or **Separate cell per animation**.
3. Click **Play** with **All** enabled.
4. Confirm that the character remains aligned when the preview changes animation.
5. Adjust alpha, padding, grid, or pivot when necessary.
6. Under **frame_size · game scaler**, keep the automatic value or enter `W × H` and click **Apply W × H**.
7. Click **Export JSON**. The file browser starts in the selected animation's source JSON folder, while still allowing you to navigate to or create another folder.

**+ PNG**, **Open Project**, and **Save Project** also start from the current source folder. The initial folder only helps navigation; no file is preselected or opened without an explicit choice.

**Open Folder…** loads every direct `name.png + name.json` pair in the selected folder. **Change Character…** performs the same scan but replaces the current animation list. Canceling the dialog, selecting an empty folder, or encountering an analysis error leaves the currently loaded character unchanged.

After a successful character change, manual `frame_size` values from the previous character are cleared. If **Lock W:H aspect ratio** is enabled, the toggle remains active but the ratio is recaptured from each new animation's automatic crop.

## Shared and per-animation footprints

A shared character cell has the same width and height across every animation. This is useful when the game expects a fixed visual quad or hitbox.

A separate animation cell remains stable across every frame of that animation, but idle, walk, and attack may use different footprints. This allows a draggable or touch-controlled sprite to follow its effective visual bounds without changing size on every frame.

The unit of stability is always the animation, never the individual frame. Sprite Grid Studio calculates the union of all visible pixels in that animation before choosing its crop.

## Using `frame_size` as a scaler

The **frame_size · game scaler** section controls only `meta.frame_size`.

- enter the width in `W`;
- enter the height in `H`;
- enable **Lock W:H aspect ratio** to update the other dimension automatically;
- click **Apply W × H**;
- click **Automatic** to use the crop dimensions again.

Any positive integer pair is valid, even when it is smaller or larger than the crop. The selected value is written only to `meta.frame_size`. It does not change:

- `frames.*.x` or `frames.*.y`;
- `frames.*.w` or `frames.*.h`;
- the source grid, bounding boxes, padding, or pivot;
- the PNG file or animation preview.

This lets a game interpret `meta.frame_size` as an independent display scaler.

With **Shared character cell**, the aspect-ratio lock stores one common ratio. Starting from `105×180`, entering `152` in `H` automatically sets `W` to `89`.

With **Separate cell per animation**, the last edited field becomes the driving dimension. Setting `H=152` gives every animation the same target height while calculating its width from that animation's stable crop:

```text
idle    70×180  →  59×152
walk   105×180  →  89×152
attack 114×180  →  96×152
```

The animation list displays `crop → frame_size` for each item. If the game uses the visual quad as its touch hitbox, the footprint follows the current animation. For accessibility and usability, consider enforcing a minimum touch-target size in the game.

## Presets

### Lossless

- alpha threshold: `0`;
- no padding;
- preserves every pixel with alpha greater than zero.

### Match Boss

- alpha threshold: `64`;
- top padding: `2`;
- bottom padding: `1`.

For the original `boss_L1_idle.png`, this preset reproduces:

```text
local x = 89
local y = 51
w = 82
h = 152
```

## Project-file privacy

`.sgs.json` project files can contain absolute paths to local sprite assets. Personal projects in the `examples` folder are therefore excluded from the repository through `.gitignore`. The application, tests, and documentation do not require those assets.

## Overlay colors

- blue: source grid;
- cyan: detected pixel bounds for each frame;
- amber: stable rectangle written to the JSON;
- white: selected source cell;
- amber line in the preview: pivot ground line;
- white cross: pivot used to compare animations.

## CLI

One animation:

```bash
python3 -m sprite_grid_studio.cli idle.png \
  --output-dir ./json-output
```

Several animations for one character:

```bash
python3 -m sprite_grid_studio.cli idle.png walk.png attack.png \
  --output-dir ./json-output \
  --anchor feet
```

Match Boss preset:

```bash
python3 -m sprite_grid_studio.cli boss_L1_idle.png \
  --json boss_L1_idle.json \
  --output-dir ./json-output \
  --preset boss \
  --anchor grid
```

Useful options:

```text
--preset lossless|boss|custom
--threshold 0..254
--padding LEFT TOP RIGHT BOTTOM
--anchor grid|feet
--separate
--square
--frame-size WIDTH HEIGHT
--frame-size-by-height HEIGHT
--frame-size-by-width WIDTH
--overwrite
```

`--frame-size-by-height` and `--frame-size-by-width` automatically enable separate cells and calculate a proportional `frame_size` for each animation.

## Export format

Sprite Grid Studio preserves `duration` and any unrecognized fields in every frame. It updates only the frame rectangle:

```json
{
  "x": 97,
  "y": 41,
  "w": 70,
  "h": 171
}
```

The manual `frame_size` setting does not modify that rectangle. It changes only:

```json
{
  "meta": {
    "image": "name.png",
    "size": { "w": 1280, "h": 1280 },
    "frame_size": { "w": 120, "h": 190 }
  }
}
```

## File safety

- PNG files are never rewritten;
- exported JSON files keep the source filename without added suffixes;
- exporting into a source folder requires confirmation before replacing existing JSON files;
- every JSON is written to a temporary file before an atomic replacement;
- the GUI warns before overwriting existing output;
- warnings identify empty frames or content that touches a source-cell edge.

When content touches an edge, the PNG may already be clipping pixels that cannot be recovered from JSON metadata.

## Tests

The test suite does not require pytest:

```bash
python3 -m unittest discover -v
```

The suite covers transparent and opaque detection, grid inference, multi-animation groups, pivots, square cells, shared and per-animation scaling, exports, project persistence, and character switching.

## Project structure

```text
sprite_grid_studio/
  analysis.py     pixel detection and crop layout
  cli.py          command-line interface
  exporter.py     JSON generation and atomic writes
  frame_size.py   shared and per-animation scaling
  gui.py          Tkinter interface and animation preview
  models.py       rectangles, grids, and settings
  project.py      multi-animation project files
tests/
```

## Source-grid correction

Automatic grid inference uses JSON coordinate strides first and exact PNG division as a fallback. This supports both untouched JSON data and files that already contain trimmed rectangles.

If the inferred grid does not match the source sheet, use **Columns**, **Rows**, **Width**, and **Height**, then click **Apply Grid**.
