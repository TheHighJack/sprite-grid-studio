from __future__ import annotations

from .models import AnimationAnalysis, LayoutResult, Rect


def proportional_frame_size(rect: Rect, driver: str, target: int) -> tuple[int, int]:
    """Scale a crop proportionally using width or height as the fixed dimension."""
    if target <= 0:
        raise ValueError("La dimensione guida deve essere maggiore di zero.")
    if rect.width <= 0 or rect.height <= 0:
        raise ValueError("Il ritaglio deve avere dimensioni maggiori di zero.")
    if driver == "width":
        return target, max(1, round(target * rect.height / rect.width))
    if driver == "height":
        return max(1, round(target * rect.width / rect.height)), target
    raise ValueError("La dimensione guida deve essere 'width' oppure 'height'.")


def resolve_frame_sizes(
    analyses: list[AnimationAnalysis],
    layout: LayoutResult,
    *,
    group_common_size: bool,
    lock_ratio: bool,
    common_frame_size: tuple[int, int] | None,
    per_animation_driver: str,
    per_animation_target: int | None,
) -> dict[str, tuple[int, int]]:
    """Resolve explicit scaler metadata for every animation that needs it."""
    if not group_common_size and lock_ratio and per_animation_target is not None:
        return {
            analysis.identity: proportional_frame_size(
                layout.rect_for(analysis),
                per_animation_driver,
                per_animation_target,
            )
            for analysis in analyses
        }
    if common_frame_size is not None:
        return {analysis.identity: common_frame_size for analysis in analyses}
    return {}
