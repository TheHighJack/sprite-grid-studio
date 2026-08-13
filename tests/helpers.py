from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw


def make_sheet(
    directory: Path,
    name: str,
    boxes: list[tuple[int, int, int, int]],
    *,
    columns: int = 2,
    cell_size: tuple[int, int] = (16, 16),
    trimmed_json: bool = False,
    opaque_background: bool = False,
) -> tuple[Path, Path]:
    rows = (len(boxes) + columns - 1) // columns
    mode = "RGBA"
    background = (22, 41, 63, 255) if opaque_background else (0, 0, 0, 0)
    image = Image.new(mode, (columns * cell_size[0], rows * cell_size[1]), background)
    draw = ImageDraw.Draw(image)
    frames = {}
    for index, box in enumerate(boxes):
        column, row = index % columns, index // columns
        absolute = (
            column * cell_size[0] + box[0],
            row * cell_size[1] + box[1],
            column * cell_size[0] + box[2] - 1,
            row * cell_size[1] + box[3] - 1,
        )
        draw.rectangle(absolute, fill=(226, 83, 61, 255))
        if trimmed_json:
            x = column * cell_size[0] + box[0]
            y = row * cell_size[1] + box[1]
            width = box[2] - box[0]
            height = box[3] - box[1]
        else:
            x = column * cell_size[0]
            y = row * cell_size[1]
            width, height = cell_size
        frames[str(index)] = {"x": x, "y": y, "w": width, "h": height, "duration": index + 1}
    image_path = directory / f"{name}.png"
    json_path = directory / f"{name}.json"
    image.save(image_path)
    json_path.write_text(
        json.dumps(
            {
                "frames": frames,
                "meta": {
                    "size": {"w": image.width, "h": image.height},
                    "frame_size": {"w": frames["0"]["w"], "h": frames["0"]["h"]},
                },
            }
        ),
        encoding="utf-8",
    )
    return image_path, json_path
