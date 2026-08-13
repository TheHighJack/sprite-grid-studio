from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import AnalysisSettings, Margins


PROJECT_VERSION = 1


def settings_to_dict(settings: AnalysisSettings) -> dict[str, Any]:
    return {
        "alpha_threshold": settings.alpha_threshold,
        "background_tolerance": settings.background_tolerance,
        "padding": {
            "left": settings.padding.left,
            "top": settings.padding.top,
            "right": settings.padding.right,
            "bottom": settings.padding.bottom,
        },
        "group_common_size": settings.group_common_size,
        "anchor_mode": settings.anchor_mode,
        "force_square": settings.force_square,
        "frame_size_width": settings.frame_size_width,
        "frame_size_height": settings.frame_size_height,
        "frame_size_lock_ratio": settings.frame_size_lock_ratio,
        "frame_size_driver": settings.frame_size_driver,
        "frame_size_target": settings.frame_size_target,
    }


def settings_from_dict(value: dict[str, Any]) -> AnalysisSettings:
    padding = value.get("padding", {})
    return AnalysisSettings(
        alpha_threshold=int(value.get("alpha_threshold", 0)),
        background_tolerance=int(value.get("background_tolerance", 0)),
        padding=Margins(
            left=int(padding.get("left", 0)),
            top=int(padding.get("top", 0)),
            right=int(padding.get("right", 0)),
            bottom=int(padding.get("bottom", 0)),
        ),
        group_common_size=bool(value.get("group_common_size", True)),
        anchor_mode=str(value.get("anchor_mode", "feet")),
        force_square=bool(value.get("force_square", False)),
        frame_size_width=(
            int(value.get("frame_size_width", value.get("output_width")))
            if value.get("frame_size_width", value.get("output_width")) is not None
            else None
        ),
        frame_size_height=(
            int(value.get("frame_size_height", value.get("output_height")))
            if value.get("frame_size_height", value.get("output_height")) is not None
            else None
        ),
        frame_size_lock_ratio=bool(value.get("frame_size_lock_ratio", False)),
        frame_size_driver=str(value.get("frame_size_driver", "height")),
        frame_size_target=(
            int(value["frame_size_target"])
            if value.get("frame_size_target") is not None
            else None
        ),
    ).validated()


def save_project(
    path: str | Path,
    pairs: list[tuple[Path, Path]],
    settings: AnalysisSettings,
    *,
    fps: int = 8,
    animation_options: dict[str, dict[str, Any]] | None = None,
) -> Path:
    project_path = Path(path).expanduser().resolve()
    payload = {
        "version": PROJECT_VERSION,
        "animations": [
            {
                "image": str(image.resolve()),
                "json": str(json_path.resolve()),
                **(animation_options or {}).get(str(image.resolve()), {}),
            }
            for image, json_path in pairs
        ],
        "settings": settings_to_dict(settings),
        "preview_fps": int(fps),
    }
    project_path.parent.mkdir(parents=True, exist_ok=True)
    project_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return project_path


def load_project(
    path: str | Path,
) -> tuple[list[tuple[Path, Path]], AnalysisSettings, int, dict[str, dict[str, Any]]]:
    project_path = Path(path).expanduser().resolve()
    payload = json.loads(project_path.read_text(encoding="utf-8"))
    if int(payload.get("version", 0)) != PROJECT_VERSION:
        raise ValueError("Versione del progetto non supportata.")
    pairs = [
        (
            Path(item["image"]).expanduser().resolve(),
            Path(item["json"]).expanduser().resolve(),
        )
        for item in payload.get("animations", [])
    ]
    if not pairs:
        raise ValueError("Il progetto non contiene animazioni.")
    settings = settings_from_dict(payload.get("settings", {}))
    options = {
        str(Path(item["image"]).expanduser().resolve()): {
            key: value
            for key, value in item.items()
            if key not in {"image", "json"}
        }
        for item in payload.get("animations", [])
    }
    return pairs, settings, int(payload.get("preview_fps", 8)), options
