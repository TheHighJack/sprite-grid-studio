from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from sprite_grid_studio.analysis import analyze_animation, compute_layout
from sprite_grid_studio.models import AnalysisSettings, Rect

from tests.helpers import make_sheet


class AnalysisTests(unittest.TestCase):
    def test_lossless_union_keeps_every_frame_inside(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            image, data = make_sheet(
                Path(temporary),
                "variable",
                [(4, 2, 8, 14), (3, 2, 10, 14), (4, 1, 9, 15), (5, 3, 8, 13)],
            )
            analysis = analyze_animation(image, data)
            self.assertEqual(analysis.grid.columns, 2)
            self.assertEqual(analysis.grid.rows, 2)
            self.assertEqual(analysis.grid.cell_width, 16)
            self.assertEqual(analysis.content_union, Rect(3, 1, 10, 15))
            layout = compute_layout([analysis])
            crop = layout.rect_for(analysis)
            for frame in analysis.frames:
                self.assertLessEqual(crop.left, frame.content_bbox.left)
                self.assertLessEqual(crop.top, frame.content_bbox.top)
                self.assertGreaterEqual(crop.right, frame.content_bbox.right)
                self.assertGreaterEqual(crop.bottom, frame.content_bbox.bottom)

    def test_grid_is_inferred_from_trimmed_json_stride(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            image, data = make_sheet(
                Path(temporary),
                "already-trimmed",
                [(4, 2, 8, 14), (4, 2, 8, 14), (4, 2, 8, 14), (4, 2, 8, 14)],
                trimmed_json=True,
            )
            analysis = analyze_animation(image, data)
            self.assertEqual(
                (analysis.grid.columns, analysis.grid.rows, analysis.grid.cell_width, analysis.grid.cell_height),
                (2, 2, 16, 16),
            )

    def test_opaque_background_uses_corner_color(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            image, data = make_sheet(
                Path(temporary),
                "opaque",
                [(4, 2, 8, 14)],
                columns=1,
                opaque_background=True,
            )
            analysis = analyze_animation(
                image,
                data,
                AnalysisSettings(background_tolerance=0),
            )
            self.assertEqual(analysis.content_union, Rect(4, 2, 8, 14))


if __name__ == "__main__":
    unittest.main()
