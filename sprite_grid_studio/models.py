from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image


@dataclass(frozen=True)
class Rect:
    """Integer rectangle using Pillow's exclusive right/bottom convention."""

    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def box(self) -> tuple[int, int, int, int]:
        return (self.left, self.top, self.right, self.bottom)

    def union(self, other: "Rect") -> "Rect":
        return Rect(
            min(self.left, other.left),
            min(self.top, other.top),
            max(self.right, other.right),
            max(self.bottom, other.bottom),
        )

    def translated(self, dx: int, dy: int) -> "Rect":
        return Rect(
            self.left + dx,
            self.top + dy,
            self.right + dx,
            self.bottom + dy,
        )

    def padded(self, margins: "Margins") -> "Rect":
        return Rect(
            self.left - margins.left,
            self.top - margins.top,
            self.right + margins.right,
            self.bottom + margins.bottom,
        )


@dataclass(frozen=True)
class Margins:
    left: int = 0
    top: int = 0
    right: int = 0
    bottom: int = 0

    def validated(self) -> "Margins":
        if min(self.left, self.top, self.right, self.bottom) < 0:
            raise ValueError("Il padding non può essere negativo.")
        return self


@dataclass(frozen=True)
class GridSpec:
    columns: int
    rows: int
    cell_width: int
    cell_height: int
    origin_x: int = 0
    origin_y: int = 0

    def validated(self, image_size: tuple[int, int], frame_count: int) -> "GridSpec":
        if min(self.columns, self.rows, self.cell_width, self.cell_height) <= 0:
            raise ValueError("La griglia deve avere valori maggiori di zero.")
        if self.columns * self.rows < frame_count:
            raise ValueError("La griglia non contiene tutti i frame del JSON.")
        width, height = image_size
        if self.origin_x + self.columns * self.cell_width > width:
            raise ValueError("La griglia supera la larghezza della PNG.")
        if self.origin_y + self.rows * self.cell_height > height:
            raise ValueError("La griglia supera l'altezza della PNG.")
        return self

    def origin_for(self, index: int) -> tuple[int, int]:
        column = index % self.columns
        row = index // self.columns
        return (
            self.origin_x + column * self.cell_width,
            self.origin_y + row * self.cell_height,
        )


@dataclass(frozen=True)
class AnalysisSettings:
    alpha_threshold: int = 0
    background_tolerance: int = 0
    padding: Margins = field(default_factory=Margins)
    group_common_size: bool = True
    anchor_mode: str = "feet"
    force_square: bool = False
    frame_size_width: int | None = None
    frame_size_height: int | None = None
    frame_size_lock_ratio: bool = False
    frame_size_driver: str = "height"
    frame_size_target: int | None = None

    def validated(self) -> "AnalysisSettings":
        if not 0 <= self.alpha_threshold <= 254:
            raise ValueError("La soglia alpha deve essere compresa tra 0 e 254.")
        if not 0 <= self.background_tolerance <= 255:
            raise ValueError("La tolleranza sfondo deve essere compresa tra 0 e 255.")
        if self.anchor_mode not in {"grid", "feet"}:
            raise ValueError("L'ancoraggio deve essere 'grid' oppure 'feet'.")
        if (self.frame_size_width is None) != (self.frame_size_height is None):
            raise ValueError("Specificare insieme larghezza e altezza del frame_size.")
        if self.frame_size_width is not None and self.frame_size_height is not None:
            if self.frame_size_width <= 0 or self.frame_size_height <= 0:
                raise ValueError("Il frame_size manuale deve essere maggiore di zero.")
        if self.frame_size_driver not in {"width", "height"}:
            raise ValueError("La dimensione guida deve essere 'width' oppure 'height'.")
        if self.frame_size_target is not None and self.frame_size_target <= 0:
            raise ValueError("La dimensione guida del frame_size deve essere maggiore di zero.")
        self.padding.validated()
        return self


@dataclass
class FrameAnalysis:
    key: str
    index: int
    origin_x: int
    origin_y: int
    source_data: dict[str, Any]
    content_bbox: Rect | None


@dataclass
class AnimationAnalysis:
    name: str
    image_path: Path
    json_path: Path
    image: Image.Image
    raw_json: dict[str, Any]
    grid: GridSpec
    frames: list[FrameAnalysis]
    content_union: Rect
    pivot: tuple[int, int]
    warnings: list[str] = field(default_factory=list)

    @property
    def identity(self) -> str:
        return str(self.image_path.resolve())


@dataclass
class LayoutResult:
    rects: dict[str, Rect]
    pivots: dict[str, tuple[int, int]]
    warnings: list[str] = field(default_factory=list)

    def rect_for(self, analysis: AnimationAnalysis) -> Rect:
        return self.rects[analysis.identity]

    def pivot_for(self, analysis: AnimationAnalysis) -> tuple[int, int]:
        return self.pivots[analysis.identity]
