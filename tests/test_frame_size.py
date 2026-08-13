from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from sprite_grid_studio.analysis import analyze_animation, compute_layout
from sprite_grid_studio.exporter import export_all
from sprite_grid_studio.frame_size import proportional_frame_size, resolve_frame_sizes
from sprite_grid_studio.models import AnalysisSettings, Rect

from tests.helpers import make_sheet


class PerAnimationFrameSizeTests(unittest.TestCase):
    def test_proportional_frame_size_supports_height_and_width_drivers(self) -> None:
        rect = Rect(0, 0, 105, 180)
        self.assertEqual(proportional_frame_size(rect, "height", 152), (89, 152))
        self.assertEqual(proportional_frame_size(rect, "width", 89), (89, 153))

    def test_separate_animations_receive_different_proportional_sizes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            idle = analyze_animation(
                *make_sheet(folder, "idle", [(5, 2, 11, 14)], columns=1)
            )
            walk = analyze_animation(
                *make_sheet(folder, "walk", [(2, 2, 14, 14)], columns=1)
            )
            analyses = [idle, walk]
            layout = compute_layout(
                analyses,
                AnalysisSettings(group_common_size=False),
            )

            sizes = resolve_frame_sizes(
                analyses,
                layout,
                group_common_size=False,
                lock_ratio=True,
                common_frame_size=None,
                per_animation_driver="height",
                per_animation_target=152,
            )

            self.assertEqual(sizes[idle.identity], (76, 152))
            self.assertEqual(sizes[walk.identity], (152, 152))

    def test_export_all_writes_each_animation_specific_frame_size(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            source = folder / "source"
            output = folder / "output"
            source.mkdir()
            idle = analyze_animation(
                *make_sheet(source, "idle", [(5, 2, 11, 14)], columns=1)
            )
            walk = analyze_animation(
                *make_sheet(source, "walk", [(2, 2, 14, 14)], columns=1)
            )
            analyses = [idle, walk]
            layout = compute_layout(
                analyses,
                AnalysisSettings(group_common_size=False),
            )
            sizes = resolve_frame_sizes(
                analyses,
                layout,
                group_common_size=False,
                lock_ratio=True,
                common_frame_size=None,
                per_animation_driver="height",
                per_animation_target=152,
            )

            export_all(analyses, layout, output, frame_sizes=sizes)

            idle_payload = json.loads((output / "idle.json").read_text(encoding="utf-8"))
            walk_payload = json.loads((output / "walk.json").read_text(encoding="utf-8"))
            self.assertEqual(idle_payload["meta"]["frame_size"], {"w": 76, "h": 152})
            self.assertEqual(walk_payload["meta"]["frame_size"], {"w": 152, "h": 152})


if __name__ == "__main__":
    unittest.main()
