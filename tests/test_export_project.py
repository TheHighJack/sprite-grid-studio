from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from sprite_grid_studio.analysis import analyze_animation, compute_layout
from sprite_grid_studio.exporter import default_output_path, export_animation
from sprite_grid_studio.models import AnalysisSettings, GridSpec, Margins
from sprite_grid_studio.project import load_project, save_project

from tests.helpers import make_sheet


class ExportAndProjectTests(unittest.TestCase):
    def test_default_export_preserves_source_json_filename(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            image, data = make_sheet(folder, "hero-idle-v1", [(4, 2, 8, 14)], columns=1)
            analysis = analyze_animation(image, data)
            destination_folder = folder / "game-json"
            self.assertEqual(default_output_path(analysis), data.resolve())
            self.assertEqual(
                default_output_path(analysis, destination_folder),
                destination_folder / data.name,
            )

    def test_export_preserves_duration_and_uses_row_major_origins(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            image, data = make_sheet(
                folder,
                "hero",
                [(4, 2, 8, 14), (3, 2, 10, 14), (4, 1, 9, 15), (5, 3, 8, 13)],
            )
            analysis = analyze_animation(image, data)
            layout = compute_layout([analysis])
            destination = folder / "result.json"
            export_animation(analysis, layout, destination)
            payload = json.loads(destination.read_text(encoding="utf-8"))
            self.assertEqual(payload["frames"]["0"]["duration"], 1)
            self.assertEqual(payload["frames"]["3"]["duration"], 4)
            self.assertEqual(payload["frames"]["0"]["x"], 3)
            self.assertEqual(payload["frames"]["1"]["x"], 19)
            self.assertEqual(payload["frames"]["2"]["y"], 17)
            self.assertEqual(payload["meta"]["frame_size"], {"w": 7, "h": 14})
            with self.assertRaises(FileExistsError):
                export_animation(analysis, layout, destination)

            manual_layout = compute_layout(
                [analysis],
                AnalysisSettings(frame_size_width=12, frame_size_height=16),
            )
            self.assertEqual(manual_layout.rect_for(analysis), layout.rect_for(analysis))
            manual_destination = folder / "manual.json"
            export_animation(
                analysis,
                manual_layout,
                manual_destination,
                frame_size=(12, 16),
            )
            manual_payload = json.loads(manual_destination.read_text(encoding="utf-8"))
            self.assertEqual(manual_payload["meta"]["frame_size"], {"w": 12, "h": 16})
            for key in payload["frames"]:
                self.assertEqual(manual_payload["frames"][key], payload["frames"][key])

    def test_project_round_trip_includes_manual_grid_and_pivot(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            image, data = make_sheet(folder, "hero", [(4, 2, 8, 14)], columns=1)
            settings = AnalysisSettings(
                alpha_threshold=64,
                padding=Margins(1, 2, 3, 4),
                anchor_mode="feet",
                frame_size_width=14,
                frame_size_height=16,
                frame_size_lock_ratio=True,
                frame_size_driver="height",
                frame_size_target=152,
            )
            grid = GridSpec(1, 1, 16, 16)
            identity = str(image.resolve())
            project = save_project(
                folder / "hero.sgs.json",
                [(image, data)],
                settings,
                fps=12,
                animation_options={
                    identity: {
                        "pivot": [8, 14],
                        "grid": {
                            "columns": grid.columns,
                            "rows": grid.rows,
                            "cell_width": grid.cell_width,
                            "cell_height": grid.cell_height,
                        },
                    }
                },
            )
            pairs, restored, fps, options = load_project(project)
            self.assertEqual(pairs, [(image.resolve(), data.resolve())])
            self.assertEqual(restored, settings)
            self.assertEqual(fps, 12)
            self.assertEqual(options[identity]["pivot"], [8, 14])


if __name__ == "__main__":
    unittest.main()
