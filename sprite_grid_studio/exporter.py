from __future__ import annotations

import copy
import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .models import AnimationAnalysis, LayoutResult, Rect


def build_output_json(
    analysis: AnimationAnalysis,
    rect: Rect,
    frame_size: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Create an engine-friendly JSON while preserving unknown source fields."""

    output = copy.deepcopy(analysis.raw_json)
    source_frames = output.get("frames")
    for frame in analysis.frames:
        updated = dict(frame.source_data)
        updated.update(
            {
                "x": frame.origin_x + rect.left,
                "y": frame.origin_y + rect.top,
                "w": rect.width,
                "h": rect.height,
            }
        )
        if isinstance(source_frames, list):
            source_frames[frame.index] = updated
        else:
            source_frames[frame.key] = updated

    meta = output.setdefault("meta", {})
    meta["image"] = analysis.image_path.name
    meta["size"] = {"w": analysis.image.width, "h": analysis.image.height}
    frame_width, frame_height = frame_size or (rect.width, rect.height)
    meta["frame_size"] = {"w": frame_width, "h": frame_height}
    return output


def _atomic_json_write(payload: dict[str, Any], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.stem}-",
        suffix=".tmp",
        dir=destination.parent,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, destination)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def default_output_path(analysis: AnimationAnalysis, output_dir: str | Path | None = None) -> Path:
    directory = Path(output_dir).expanduser() if output_dir else analysis.json_path.parent
    return directory / analysis.json_path.name


def export_animation(
    analysis: AnimationAnalysis,
    layout: LayoutResult,
    destination: str | Path | None = None,
    *,
    overwrite: bool = False,
    frame_size: tuple[int, int] | None = None,
) -> Path:
    destination_path = (
        Path(destination).expanduser().resolve()
        if destination is not None
        else default_output_path(analysis).resolve()
    )
    if destination_path.exists() and not overwrite:
        raise FileExistsError(f"File already exists: {destination_path}")
    payload = build_output_json(
        analysis,
        layout.rect_for(analysis),
        frame_size=frame_size,
    )
    _atomic_json_write(payload, destination_path)
    return destination_path


def export_all(
    analyses: list[AnimationAnalysis],
    layout: LayoutResult,
    output_dir: str | Path,
    *,
    overwrite: bool = False,
    frame_size: tuple[int, int] | None = None,
    frame_sizes: Mapping[str, tuple[int, int]] | None = None,
) -> list[Path]:
    directory = Path(output_dir).expanduser().resolve()
    destinations = [default_output_path(analysis, directory).resolve() for analysis in analyses]
    existing = [path for path in destinations if path.exists()]
    if existing and not overwrite:
        joined = "\n".join(str(path) for path in existing)
        raise FileExistsError(f"These files already exist:\n{joined}")
    return [
        export_animation(
            analysis,
            layout,
            destination,
            overwrite=overwrite,
            frame_size=(frame_sizes or {}).get(analysis.identity, frame_size),
        )
        for analysis, destination in zip(analyses, destinations, strict=True)
    ]
