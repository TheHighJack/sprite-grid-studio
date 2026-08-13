from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .analysis import analyze_animation, compute_layout
from .exporter import export_all
from .frame_size import resolve_frame_sizes
from .models import AnalysisSettings, Margins


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sprite-grid-studio",
        description="Generate pixel-perfect JSON data from grid-based spritesheets.",
    )
    parser.add_argument("images", nargs="+", type=Path, help="One or more PNG files for the same character")
    parser.add_argument("--json", type=Path, help="Explicit JSON file; valid with a single PNG only")
    parser.add_argument("-o", "--output-dir", type=Path, required=True, help="Export directory")
    parser.add_argument("--preset", choices=("lossless", "boss", "custom"), default="lossless")
    parser.add_argument("--threshold", type=int, default=None, help="Alpha threshold, 0–254")
    parser.add_argument("--background-tolerance", type=int, default=0)
    parser.add_argument(
        "--padding",
        nargs=4,
        type=int,
        metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"),
        default=None,
    )
    parser.add_argument("--anchor", choices=("grid", "feet"), default="feet")
    parser.add_argument("--separate", action="store_true", help="Keep animation crop sizes independent")
    parser.add_argument("--square", action="store_true", help="Force square cells")
    frame_size_group = parser.add_mutually_exclusive_group()
    frame_size_group.add_argument(
        "--frame-size",
        nargs=2,
        type=int,
        metavar=("WIDTH", "HEIGHT"),
        help="Set the final frame_size directly",
    )
    frame_size_group.add_argument(
        "--frame-size-by-height",
        type=int,
        metavar="HEIGHT",
        help="Separate cells: keep HEIGHT and calculate W for each animation",
    )
    frame_size_group.add_argument(
        "--frame-size-by-width",
        type=int,
        metavar="WIDTH",
        help="Separate cells: keep WIDTH and calculate H for each animation",
    )
    parser.add_argument("--overwrite", action="store_true")
    return parser


def _settings_from_args(args: argparse.Namespace) -> AnalysisSettings:
    threshold = 64 if args.preset == "boss" else 0
    padding = Margins(top=2, bottom=1) if args.preset == "boss" else Margins()
    if args.threshold is not None:
        threshold = args.threshold
    if args.padding is not None:
        padding = Margins(*args.padding)
    frame_size_driver = "height"
    frame_size_target = None
    if args.frame_size_by_height is not None:
        frame_size_target = args.frame_size_by_height
    elif args.frame_size_by_width is not None:
        frame_size_driver = "width"
        frame_size_target = args.frame_size_by_width
    return AnalysisSettings(
        alpha_threshold=threshold,
        background_tolerance=args.background_tolerance,
        padding=padding,
        group_common_size=not args.separate and frame_size_target is None,
        anchor_mode=args.anchor,
        force_square=args.square,
        frame_size_width=args.frame_size[0] if args.frame_size else None,
        frame_size_height=args.frame_size[1] if args.frame_size else None,
        frame_size_lock_ratio=frame_size_target is not None,
        frame_size_driver=frame_size_driver,
        frame_size_target=frame_size_target,
    ).validated()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.json and len(args.images) != 1:
        print("--json can only be used with a single PNG.", file=sys.stderr)
        return 2
    try:
        settings = _settings_from_args(args)
        analyses = [
            analyze_animation(image, args.json if args.json else None, settings)
            for image in args.images
        ]
        layout = compute_layout(analyses, settings)
        frame_sizes = resolve_frame_sizes(
            analyses,
            layout,
            group_common_size=settings.group_common_size,
            lock_ratio=settings.frame_size_lock_ratio,
            common_frame_size=(
                (settings.frame_size_width, settings.frame_size_height)
                if settings.frame_size_width is not None
                and settings.frame_size_height is not None
                else None
            ),
            per_animation_driver=settings.frame_size_driver,
            per_animation_target=settings.frame_size_target,
        )
        destinations = export_all(
            analyses,
            layout,
            args.output_dir,
            overwrite=args.overwrite,
            frame_sizes=frame_sizes,
        )
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    for analysis, destination in zip(analyses, destinations, strict=True):
        rect = layout.rect_for(analysis)
        pivot = layout.pivot_for(analysis)
        frame_size = frame_sizes.get(analysis.identity, (rect.width, rect.height))
        print(
            f"{analysis.name}: grid {analysis.grid.columns}×{analysis.grid.rows}, "
            f"cell {rect.width}×{rect.height} @ ({rect.left},{rect.top}), "
            f"frame_size {frame_size[0]}×{frame_size[1]}, pivot {pivot} -> {destination}"
        )
    for warning in [*layout.warnings, *(item for analysis in analyses for item in analysis.warnings)]:
        print(f"Warning: {warning}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
