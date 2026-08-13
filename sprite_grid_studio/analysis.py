from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from statistics import median
from typing import Any, Iterable

from PIL import Image

from .models import (
    AnalysisSettings,
    AnimationAnalysis,
    FrameAnalysis,
    GridSpec,
    LayoutResult,
    Margins,
    Rect,
)


def _ordered_frames(raw_frames: Any) -> list[tuple[str, dict[str, Any]]]:
    if isinstance(raw_frames, list):
        return [(str(index), value) for index, value in enumerate(raw_frames)]
    if not isinstance(raw_frames, dict):
        raise ValueError("Il JSON deve contenere 'frames' come oggetto o lista.")

    def sort_key(item: tuple[str, Any]) -> tuple[int, int | str]:
        key = item[0]
        try:
            return (0, int(key))
        except (TypeError, ValueError):
            return (1, key)

    return sorted(raw_frames.items(), key=sort_key)


def _most_common_positive(values: Iterable[int]) -> int | None:
    positive = [value for value in values if value > 0]
    if not positive:
        return None
    counts = Counter(positive)
    return min(
        (value for value, count in counts.items() if count == max(counts.values())),
        default=None,
    )


def infer_grid(
    image_size: tuple[int, int],
    ordered_frames: list[tuple[str, dict[str, Any]]],
    meta: dict[str, Any],
    override: GridSpec | None = None,
) -> GridSpec:
    """Infer the original coarse grid, even when JSON rectangles are trimmed."""

    if override is not None:
        return override.validated(image_size, len(ordered_frames))
    if not ordered_frames:
        raise ValueError("Il JSON non contiene frame.")

    frame_values = [value for _, value in ordered_frames]
    xs = [int(value.get("x", 0)) for value in frame_values]
    ys = [int(value.get("y", 0)) for value in frame_values]

    columns = len(frame_values)
    for index in range(1, len(frame_values)):
        if xs[index] <= xs[index - 1] or ys[index] > ys[index - 1]:
            columns = index
            break
    columns = max(1, columns)
    rows = max(1, math.ceil(len(frame_values) / columns))

    horizontal_deltas = [
        xs[index] - xs[index - 1]
        for index in range(1, min(columns, len(xs)))
    ]
    vertical_deltas = [
        ys[index] - ys[index - columns]
        for index in range(columns, len(ys))
        if index % columns == 0
    ]
    cell_width = _most_common_positive(horizontal_deltas)
    cell_height = _most_common_positive(vertical_deltas)

    meta_frame = meta.get("source_frame_size") or meta.get("frame_size") or {}
    meta_width = int(meta_frame.get("w", 0) or 0)
    meta_height = int(meta_frame.get("h", 0) or 0)
    image_width, image_height = image_size

    if cell_width is None:
        if columns and image_width % columns == 0:
            cell_width = image_width // columns
        elif meta_width > 0:
            cell_width = meta_width
    if cell_height is None:
        if rows and image_height % rows == 0:
            cell_height = image_height // rows
        elif meta_height > 0:
            cell_height = meta_height

    if not cell_width or not cell_height:
        raise ValueError("Impossibile dedurre la griglia; impostare righe e colonne manualmente.")

    grid = GridSpec(columns, rows, cell_width, cell_height)
    try:
        return grid.validated(image_size, len(frame_values))
    except ValueError:
        # A common case is a final partially-filled row. Prefer dimensions derived
        # from the actual image when they are exact.
        fallback_width = image_width // columns if image_width % columns == 0 else cell_width
        fallback_height = image_height // rows if image_height % rows == 0 else cell_height
        return GridSpec(columns, rows, fallback_width, fallback_height).validated(
            image_size, len(frame_values)
        )


def _opaque_background_mask(tile: Image.Image, tolerance: int) -> Image.Image:
    rgb = tile.convert("RGB")
    width, height = rgb.size
    corners = [
        rgb.getpixel((0, 0)),
        rgb.getpixel((max(0, width - 1), 0)),
        rgb.getpixel((0, max(0, height - 1))),
        rgb.getpixel((max(0, width - 1), max(0, height - 1))),
    ]
    background = Counter(corners).most_common(1)[0][0]
    mask = Image.new("L", rgb.size)
    pixels = []
    for red, green, blue in rgb.getdata():
        distance = max(
            abs(red - background[0]),
            abs(green - background[1]),
            abs(blue - background[2]),
        )
        pixels.append(255 if distance > tolerance else 0)
    mask.putdata(pixels)
    return mask


def content_mask(
    tile: Image.Image,
    settings: AnalysisSettings,
    *,
    source_has_transparency: bool | None = None,
) -> Image.Image:
    alpha = tile.getchannel("A")
    alpha_min, alpha_max = alpha.getextrema()
    if source_has_transparency is True or alpha_min < 255 or alpha_max < 255:
        threshold = settings.alpha_threshold
        return alpha.point(lambda value: 255 if value > threshold else 0)
    return _opaque_background_mask(tile, settings.background_tolerance)


def _rect_from_bbox(bbox: tuple[int, int, int, int] | None) -> Rect | None:
    return Rect(*bbox) if bbox is not None else None


def _median_int(values: list[float]) -> int:
    return int(round(float(median(values))))


def analyze_animation(
    image_path: str | Path,
    json_path: str | Path | None = None,
    settings: AnalysisSettings | None = None,
    grid_override: GridSpec | None = None,
) -> AnimationAnalysis:
    settings = (settings or AnalysisSettings()).validated()
    image_path = Path(image_path).expanduser().resolve()
    json_path = (
        Path(json_path).expanduser().resolve()
        if json_path is not None
        else image_path.with_suffix(".json")
    )
    if not image_path.is_file():
        raise FileNotFoundError(f"PNG non trovata: {image_path}")
    if not json_path.is_file():
        raise FileNotFoundError(f"JSON non trovato: {json_path}")

    with json_path.open("r", encoding="utf-8") as handle:
        raw_json = json.load(handle)
    image = Image.open(image_path).convert("RGBA")
    source_has_transparency = image.getchannel("A").getextrema()[0] < 255
    ordered = _ordered_frames(raw_json.get("frames"))
    grid = infer_grid(image.size, ordered, raw_json.get("meta", {}), grid_override)

    frames: list[FrameAnalysis] = []
    union: Rect | None = None
    warnings: list[str] = []
    centers: list[float] = []
    bottoms: list[float] = []

    for index, (key, source_data) in enumerate(ordered):
        origin_x, origin_y = grid.origin_for(index)
        tile = image.crop(
            (
                origin_x,
                origin_y,
                origin_x + grid.cell_width,
                origin_y + grid.cell_height,
            )
        )
        bbox = _rect_from_bbox(
            content_mask(
                tile,
                settings,
                source_has_transparency=source_has_transparency,
            ).getbbox()
        )
        frames.append(
            FrameAnalysis(
                key=key,
                index=index,
                origin_x=origin_x,
                origin_y=origin_y,
                source_data=dict(source_data),
                content_bbox=bbox,
            )
        )
        if bbox is None:
            warnings.append(f"Frame {key}: nessun pixel visibile.")
            continue
        union = bbox if union is None else union.union(bbox)
        centers.append((bbox.left + bbox.right) / 2)
        bottoms.append(float(bbox.bottom))
        if bbox.left == 0 or bbox.top == 0 or bbox.right == grid.cell_width or bbox.bottom == grid.cell_height:
            warnings.append(f"Frame {key}: il contenuto tocca il bordo della cella sorgente.")

    if union is None:
        raise ValueError("Nessun contenuto visibile trovato nei frame.")

    # The median content centre and ground line make a useful automatic foot pivot.
    pivot = (_median_int(centers), _median_int(bottoms))
    return AnimationAnalysis(
        name=image_path.stem,
        image_path=image_path,
        json_path=json_path,
        image=image,
        raw_json=raw_json,
        grid=grid,
        frames=frames,
        content_union=union,
        pivot=pivot,
        warnings=warnings,
    )


def _expand_to_size(
    rect: Rect,
    target_width: int,
    target_height: int,
    anchor_mode: str,
) -> Rect:
    if target_width < rect.width or target_height < rect.height:
        raise ValueError(
            f"Il frame_size richiesto {target_width}×{target_height} è troppo piccolo; "
            f"il minimo senza tagli è {rect.width}×{rect.height}."
        )
    extra_x = target_width - rect.width
    extra_y = target_height - rect.height
    left_extra = extra_x // 2
    right_extra = extra_x - left_extra
    if anchor_mode == "feet":
        # Keep the ground line fixed; any additional vertical space goes above.
        top_extra = extra_y
        bottom_extra = 0
    else:
        top_extra = extra_y // 2
        bottom_extra = extra_y - top_extra
    return Rect(
        rect.left - left_extra,
        rect.top - top_extra,
        rect.right + right_extra,
        rect.bottom + bottom_extra,
    )


def _apply_shape_constraints(rect: Rect, settings: AnalysisSettings) -> Rect:
    target_width, target_height = _target_shape_size(rect, settings)
    return _expand_to_size(
        rect,
        target_width,
        target_height,
        settings.anchor_mode,
    )


def _target_shape_size(rect: Rect, settings: AnalysisSettings) -> tuple[int, int]:
    target_width = rect.width
    target_height = rect.height
    if settings.force_square:
        target_width = target_height = max(target_width, target_height)
    return target_width, target_height


def _allocate_extra(extra: int, first_capacity: int, second_capacity: int, desired_first: int) -> tuple[int, int]:
    minimum_first = max(0, extra - second_capacity)
    maximum_first = min(extra, first_capacity)
    if minimum_first > maximum_first:
        raise ValueError(
            "Il frame_size scelto non entra nella griglia mantenendo uguale la posizione del pivot."
        )
    first = min(max(desired_first, minimum_first), maximum_first)
    return first, extra - first


def _expand_group_relative(
    rect: Rect,
    target_width: int,
    target_height: int,
    analyses: list[AnimationAnalysis],
) -> Rect:
    left_capacity = min(analysis.pivot[0] + rect.left for analysis in analyses)
    right_capacity = min(
        analysis.grid.cell_width - analysis.pivot[0] - rect.right
        for analysis in analyses
    )
    top_capacity = min(analysis.pivot[1] + rect.top for analysis in analyses)
    bottom_capacity = min(
        analysis.grid.cell_height - analysis.pivot[1] - rect.bottom
        for analysis in analyses
    )
    if min(left_capacity, right_capacity, top_capacity, bottom_capacity) < 0:
        raise ValueError(
            "Non esiste un rettangolo comune che contenga tutti i frame mantenendo il pivot."
        )

    extra_x = target_width - rect.width
    extra_y = target_height - rect.height
    left_extra, right_extra = _allocate_extra(
        extra_x,
        left_capacity,
        right_capacity,
        extra_x // 2,
    )
    top_extra, bottom_extra = _allocate_extra(
        extra_y,
        top_capacity,
        bottom_capacity,
        extra_y,
    )
    return Rect(
        rect.left - left_extra,
        rect.top - top_extra,
        rect.right + right_extra,
        rect.bottom + bottom_extra,
    )


def _fit_inside(rect: Rect, grid: GridSpec) -> tuple[Rect, str | None]:
    if rect.width > grid.cell_width or rect.height > grid.cell_height:
        raise ValueError(
            f"Il rettangolo {rect.width}×{rect.height} supera la cella sorgente "
            f"{grid.cell_width}×{grid.cell_height}."
        )
    dx = 0
    dy = 0
    if rect.left < 0:
        dx = -rect.left
    elif rect.right > grid.cell_width:
        dx = grid.cell_width - rect.right
    if rect.top < 0:
        dy = -rect.top
    elif rect.bottom > grid.cell_height:
        dy = grid.cell_height - rect.bottom
    fitted = rect.translated(dx, dy)
    warning = None
    if dx or dy:
        warning = f"Rettangolo spostato di ({dx}, {dy}) per rientrare nella cella sorgente."
    return fitted, warning


def compute_layout(
    analyses: list[AnimationAnalysis],
    settings: AnalysisSettings | None = None,
) -> LayoutResult:
    settings = (settings or AnalysisSettings()).validated()
    if not analyses:
        raise ValueError("Aggiungere almeno un'animazione.")

    rects: dict[str, Rect] = {}
    pivots = {analysis.identity: analysis.pivot for analysis in analyses}
    warnings: list[str] = []

    if not settings.group_common_size or len(analyses) == 1:
        for analysis in analyses:
            rect = analysis.content_union.padded(settings.padding)
            rect = _apply_shape_constraints(rect, settings)
            rect, warning = _fit_inside(rect, analysis.grid)
            rects[analysis.identity] = rect
            if warning:
                warnings.append(f"{analysis.name}: {warning}")
        return LayoutResult(rects, pivots, warnings)

    if settings.anchor_mode == "grid":
        common = analyses[0].content_union
        for analysis in analyses[1:]:
            common = common.union(analysis.content_union)
        common = common.padded(settings.padding)
        common = _apply_shape_constraints(common, settings)
        for analysis in analyses:
            rect = common
            rect, warning = _fit_inside(rect, analysis.grid)
            rects[analysis.identity] = rect
            if warning:
                warnings.append(f"{analysis.name}: {warning}")
        return LayoutResult(rects, pivots, warnings)

    # Foot anchoring compares every animation in coordinates relative to its own
    # detected pivot, then applies a single shared footprint to all of them.
    relative: Rect | None = None
    for analysis in analyses:
        pivot_x, pivot_y = analysis.pivot
        current = Rect(
            analysis.content_union.left - pivot_x,
            analysis.content_union.top - pivot_y,
            analysis.content_union.right - pivot_x,
            analysis.content_union.bottom - pivot_y,
        )
        relative = current if relative is None else relative.union(current)
    assert relative is not None
    relative = relative.padded(settings.padding)
    target_width, target_height = _target_shape_size(relative, settings)
    relative = _expand_group_relative(
        relative,
        target_width,
        target_height,
        analyses,
    )

    for analysis in analyses:
        pivot_x, pivot_y = analysis.pivot
        rect = Rect(
            pivot_x + relative.left,
            pivot_y + relative.top,
            pivot_x + relative.right,
            pivot_y + relative.bottom,
        )
        rect, warning = _fit_inside(rect, analysis.grid)
        rects[analysis.identity] = rect
        if warning:
            warnings.append(f"{analysis.name}: {warning}")

    return LayoutResult(rects, pivots, warnings)


LOSSLESS_PRESET = AnalysisSettings(alpha_threshold=0)
BOSS_PRESET = AnalysisSettings(
    alpha_threshold=64,
    padding=Margins(top=2, bottom=1),
)
