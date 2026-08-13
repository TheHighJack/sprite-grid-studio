from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from sprite_grid_studio.analysis import analyze_animation, compute_layout
from sprite_grid_studio.models import AnalysisSettings, Rect

from tests.helpers import make_sheet


class GroupLayoutTests(unittest.TestCase):
    def test_feet_mode_produces_equal_cells_and_equal_pivot_position(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            first_paths = make_sheet(folder, "idle", [(4, 2, 10, 14)], columns=1)
            second_paths = make_sheet(folder, "attack", [(2, 4, 14, 15)], columns=1)
            analyses = [analyze_animation(*first_paths), analyze_animation(*second_paths)]
            layout = compute_layout(
                analyses,
                AnalysisSettings(group_common_size=True, anchor_mode="feet"),
            )
            first_rect = layout.rect_for(analyses[0])
            second_rect = layout.rect_for(analyses[1])
            self.assertEqual((first_rect.width, first_rect.height), (12, 12))
            self.assertEqual((second_rect.width, second_rect.height), (12, 12))
            first_pivot = layout.pivot_for(analyses[0])
            second_pivot = layout.pivot_for(analyses[1])
            self.assertEqual(
                (first_pivot[0] - first_rect.left, first_pivot[1] - first_rect.top),
                (second_pivot[0] - second_rect.left, second_pivot[1] - second_rect.top),
            )

    def test_grid_mode_uses_one_shared_local_rectangle(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            a = analyze_animation(*make_sheet(folder, "idle", [(4, 2, 10, 14)], columns=1))
            b = analyze_animation(*make_sheet(folder, "attack", [(2, 4, 14, 15)], columns=1))
            layout = compute_layout([a, b], AnalysisSettings(anchor_mode="grid"))
            self.assertEqual(layout.rect_for(a), Rect(2, 2, 14, 15))
            self.assertEqual(layout.rect_for(a), layout.rect_for(b))

    def test_square_mode_keeps_bottom_padding(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            analysis = analyze_animation(*make_sheet(folder, "idle", [(6, 2, 10, 14)], columns=1))
            layout = compute_layout(
                [analysis],
                AnalysisSettings(force_square=True, anchor_mode="feet"),
            )
            rect = layout.rect_for(analysis)
            self.assertEqual(rect.width, rect.height)
            self.assertEqual(rect.bottom, analysis.content_union.bottom)

    def test_frame_size_metadata_does_not_change_layout_or_pivot(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            first = analyze_animation(*make_sheet(folder, "idle", [(4, 2, 10, 14)], columns=1))
            second = analyze_animation(*make_sheet(folder, "attack", [(2, 4, 14, 15)], columns=1))
            automatic = compute_layout(
                [first, second],
                AnalysisSettings(group_common_size=True, anchor_mode="feet"),
            )
            settings = AnalysisSettings(
                group_common_size=True,
                anchor_mode="feet",
                frame_size_width=400,
                frame_size_height=120,
            )
            with_scaler = compute_layout([first, second], settings)
            for analysis in (first, second):
                self.assertEqual(
                    automatic.rect_for(analysis),
                    with_scaler.rect_for(analysis),
                )
                self.assertEqual(
                    automatic.pivot_for(analysis),
                    with_scaler.pivot_for(analysis),
                )

    def test_frame_size_can_be_smaller_than_crop_because_it_is_only_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            analysis = analyze_animation(*make_sheet(folder, "attack", [(2, 4, 14, 15)], columns=1))
            automatic = compute_layout([analysis])
            with_scaler = compute_layout(
                [analysis],
                AnalysisSettings(frame_size_width=1, frame_size_height=1),
            )
            self.assertEqual(automatic.rect_for(analysis), with_scaler.rect_for(analysis))


if __name__ == "__main__":
    unittest.main()
