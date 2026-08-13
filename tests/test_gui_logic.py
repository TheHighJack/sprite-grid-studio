from __future__ import annotations

import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace

from sprite_grid_studio.gui import (
    discover_animation_pairs,
    export_initial_directory,
    proportional_partner,
    StudioApp,
)
from sprite_grid_studio.models import Rect


class GuiLogicTests(unittest.TestCase):
    def test_height_change_updates_width_with_original_ratio(self) -> None:
        ratio = 105 / 180
        self.assertEqual(proportional_partner(152, ratio, "height"), 89)

    def test_width_change_updates_height_with_original_ratio(self) -> None:
        ratio = 105 / 180
        self.assertEqual(proportional_partner(100, ratio, "width"), 171)

    def test_invalid_ratio_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            proportional_partner(152, 0, "height")

    def test_export_starts_in_selected_source_json_directory(self) -> None:
        paths = [Path("/sprites/idle/idle.json"), Path("/sprites/walk/walk.json")]
        self.assertEqual(export_initial_directory(paths, 1), Path("/sprites/walk"))

    def test_export_directory_falls_back_to_first_animation(self) -> None:
        paths = [Path("/sprites/idle/idle.json"), Path("/sprites/walk/walk.json")]
        self.assertEqual(export_initial_directory(paths, -1), Path("/sprites/idle"))

    def test_empty_session_has_no_preopened_directory(self) -> None:
        self.assertIsNone(export_initial_directory([], -1))

    def test_folder_discovery_loads_direct_png_json_pairs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "idle.png").write_bytes(b"png")
            (folder / "idle.json").write_text("{}", encoding="utf-8")
            (folder / "walk.PNG").write_bytes(b"png")
            (folder / "walk.JSON").write_text("{}", encoding="utf-8")
            (folder / "missing.png").write_bytes(b"png")
            (folder / "session.sgs.json").write_text("{}", encoding="utf-8")
            nested = folder / "nested"
            nested.mkdir()
            (nested / "attack.png").write_bytes(b"png")
            (nested / "attack.json").write_text("{}", encoding="utf-8")

            pairs, missing = discover_animation_pairs(folder)

            self.assertEqual([image.name for image, _json in pairs], ["idle.png", "walk.PNG"])
            self.assertEqual([json_path.name for _image, json_path in pairs], ["idle.json", "walk.JSON"])
            self.assertEqual([path.name for path in missing], ["missing.png"])

    def test_change_character_clears_previous_manual_frame_size_before_analysis(self) -> None:
        observed: list[tuple[int | None, int | None, float | None]] = []
        fake = SimpleNamespace(
            _choose_character_folder=lambda _title: Path("/sprites/new-character"),
            _pairs_from_folder=lambda _folder: ([(Path("new.png"), Path("new.json"))], []),
            grid_overrides={"old": object()},
            pivot_overrides={"old": (1, 2)},
            frame_size_width=89,
            frame_size_height=152,
            frame_size_target=152,
            _frame_size_ratio=105 / 180,
            _select_animation=lambda _index: None,
            status_var=SimpleNamespace(set=lambda _message: None),
        )

        def analyze_new_character(_pairs: object) -> bool:
            observed.append(
                (fake.frame_size_width, fake.frame_size_height, fake._frame_size_ratio)
            )
            return True

        fake._reanalyze_with_pairs = analyze_new_character
        StudioApp.change_character_dialog(fake)

        self.assertEqual(observed, [(None, None, None)])
        self.assertEqual((fake.frame_size_width, fake.frame_size_height), (None, None))

    def test_failed_character_change_restores_previous_frame_size(self) -> None:
        old_grid = {"old": object()}
        old_pivot = {"old": (1, 2)}
        fake = SimpleNamespace(
            _choose_character_folder=lambda _title: Path("/sprites/broken-character"),
            _pairs_from_folder=lambda _folder: ([(Path("bad.png"), Path("bad.json"))], []),
            grid_overrides=old_grid,
            pivot_overrides=old_pivot,
            frame_size_width=89,
            frame_size_height=152,
            frame_size_target=152,
            _frame_size_ratio=105 / 180,
            _reanalyze_with_pairs=lambda _pairs: False,
            _select_animation=lambda _index: None,
            status_var=SimpleNamespace(set=lambda _message: None),
        )

        StudioApp.change_character_dialog(fake)

        self.assertIs(fake.grid_overrides, old_grid)
        self.assertIs(fake.pivot_overrides, old_pivot)
        self.assertEqual((fake.frame_size_width, fake.frame_size_height), (89, 152))
        self.assertEqual(fake.frame_size_target, 152)
        self.assertAlmostEqual(fake._frame_size_ratio, 105 / 180)

    def test_locked_ratio_is_recaptured_from_new_character_automatic_crop(self) -> None:
        width_var = SimpleNamespace(value="89", get=lambda: width_var.value)
        height_var = SimpleNamespace(value="152", get=lambda: height_var.value)
        fake = SimpleNamespace(
            analyses=[object()],
            layout=SimpleNamespace(rect_for=lambda _analysis: Rect(0, 0, 100, 200)),
            frame_size_width=None,
            frame_size_height=None,
            frame_size_target=None,
            frame_size_driver="height",
            current_index=0,
            group_var=SimpleNamespace(get=lambda: True),
            frame_size_lock_var=SimpleNamespace(get=lambda: True),
            frame_size_width_var=width_var,
            frame_size_height_var=height_var,
            _frame_size_ratio=105 / 180,
            frame_size_mode_label=SimpleNamespace(configure=lambda **_kwargs: None),
        )

        def set_fields(width: int, height: int) -> None:
            width_var.value = str(width)
            height_var.value = str(height)

        def capture_ratio() -> bool:
            fake._frame_size_ratio = int(width_var.get()) / int(height_var.get())
            return True

        fake._set_frame_size_fields = set_fields
        fake._capture_frame_size_ratio = capture_ratio

        StudioApp._sync_frame_size_controls(fake)

        self.assertEqual((width_var.get(), height_var.get()), ("100", "200"))
        self.assertEqual(fake._frame_size_ratio, 0.5)

    def test_separate_mode_uses_selected_animation_ratio_with_shared_height_guide(self) -> None:
        analyses = [object(), object()]
        rects = {
            analyses[0]: Rect(0, 0, 71, 172),
            analyses[1]: Rect(0, 0, 103, 176),
        }
        displayed: list[tuple[int, int]] = []
        label: dict[str, object] = {}
        fake = SimpleNamespace(
            analyses=analyses,
            layout=SimpleNamespace(rect_for=lambda analysis: rects[analysis]),
            frame_size_width=None,
            frame_size_height=None,
            frame_size_target=152,
            frame_size_driver="height",
            current_index=1,
            group_var=SimpleNamespace(get=lambda: False),
            frame_size_lock_var=SimpleNamespace(get=lambda: True),
            _frame_size_ratio=None,
            _set_frame_size_fields=lambda width, height: displayed.append((width, height)),
            frame_size_mode_label=SimpleNamespace(configure=lambda **kwargs: label.update(kwargs)),
        )

        StudioApp._sync_frame_size_controls(fake)

        self.assertEqual(displayed, [(89, 152)])
        self.assertAlmostEqual(fake._frame_size_ratio, 103 / 176)
        self.assertIn("PER ANIMAZIONE", str(label["text"]))

    def test_switching_to_separate_mode_clears_old_character_scaler(self) -> None:
        lock = SimpleNamespace(value=False)
        lock.set = lambda value: setattr(lock, "value", value)
        fake = SimpleNamespace(
            group_var=SimpleNamespace(get=lambda: False),
            frame_size_lock_var=lock,
            frame_size_width=89,
            frame_size_height=152,
            frame_size_target=152,
            _frame_size_ratio=105 / 180,
            status_var=SimpleNamespace(set=lambda _message: None),
        )

        StudioApp._on_group_mode_changed(fake)

        self.assertIsNone(fake.frame_size_width)
        self.assertIsNone(fake.frame_size_height)
        self.assertIsNone(fake.frame_size_target)
        self.assertIsNone(fake._frame_size_ratio)
        self.assertTrue(lock.value)


if __name__ == "__main__":
    unittest.main()
