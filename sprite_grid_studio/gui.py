from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any

from PIL import Image, ImageDraw, ImageTk

from . import __version__
from .analysis import analyze_animation, compute_layout
from .exporter import export_all
from .frame_size import proportional_frame_size, resolve_frame_sizes
from .models import AnalysisSettings, AnimationAnalysis, GridSpec, Margins
from .project import load_project, save_project


COLORS = {
    "ink": "#0E1724",
    "panel": "#162336",
    "panel_alt": "#1C2C43",
    "line": "#31445E",
    "text": "#EAF3F6",
    "muted": "#91A7B8",
    "cyan": "#46D8E7",
    "amber": "#FFB44A",
    "danger": "#FF6E77",
    "white": "#FFFFFF",
}


def proportional_partner(value: int, ratio: float, changed_dimension: str) -> int:
    """Return the linked integer dimension for a width/height aspect ratio."""
    if value <= 0 or ratio <= 0:
        raise ValueError("Valore e proporzione devono essere maggiori di zero.")
    if changed_dimension == "width":
        return max(1, round(value / ratio))
    if changed_dimension == "height":
        return max(1, round(value * ratio))
    raise ValueError("La dimensione modificata deve essere 'width' oppure 'height'.")


def export_initial_directory(json_paths: list[Path], current_index: int) -> Path | None:
    """Return the source JSON directory to show first in the export dialog."""
    if not json_paths:
        return None
    selected_index = current_index if 0 <= current_index < len(json_paths) else 0
    return json_paths[selected_index].expanduser().resolve().parent


def discover_animation_pairs(directory: Path) -> tuple[list[tuple[Path, Path]], list[Path]]:
    """Find direct PNG/JSON sibling pairs in a character directory."""
    folder = directory.expanduser().resolve()
    if not folder.is_dir():
        raise ValueError(f"La cartella non esiste: {folder}")
    files = sorted(
        (path for path in folder.iterdir() if path.is_file()),
        key=lambda path: path.name.casefold(),
    )
    json_by_stem = {
        path.stem.casefold(): path
        for path in files
        if path.suffix.casefold() == ".json" and not path.name.casefold().endswith(".sgs.json")
    }
    pairs: list[tuple[Path, Path]] = []
    missing_json: list[Path] = []
    for image_path in files:
        if image_path.suffix.casefold() != ".png":
            continue
        json_path = json_by_stem.get(image_path.stem.casefold())
        if json_path is None:
            missing_json.append(image_path)
        else:
            pairs.append((image_path.resolve(), json_path.resolve()))
    return pairs, missing_json


class FlatButton(tk.Label):
    """Palette-safe button: unlike native macOS Tk buttons, it keeps custom colors."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        text: str,
        command: Any,
        background: str,
        foreground: str,
        hover_background: str,
        hover_foreground: str,
        padx: int,
        pady: int,
    ) -> None:
        super().__init__(
            parent,
            text=text,
            bg=background,
            fg=foreground,
            padx=padx,
            pady=pady,
            font=("Avenir Next", 10, "bold"),
            cursor="hand2",
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=COLORS["line"],
            highlightcolor=COLORS["amber"],
            takefocus=True,
        )
        self._command = command
        self._normal = (background, foreground)
        self._hover = (hover_background, hover_foreground)
        self.bind("<Button-1>", self._invoke)
        self.bind("<Return>", self._invoke)
        self.bind("<space>", self._invoke)
        self.bind("<Enter>", lambda _event: self.configure(bg=self._hover[0], fg=self._hover[1]))
        self.bind("<Leave>", lambda _event: self.configure(bg=self._normal[0], fg=self._normal[1]))
        self.bind("<FocusIn>", lambda _event: self.configure(highlightbackground=COLORS["amber"]))
        self.bind("<FocusOut>", lambda _event: self.configure(highlightbackground=COLORS["line"]))

    def _invoke(self, _event: tk.Event[Any] | None = None) -> str:
        self.focus_set()
        self._command()
        return "break"


class StudioApp(tk.Tk):
    def __init__(self, initial_paths: list[str] | None = None) -> None:
        super().__init__()
        self.title(f"Sprite Grid Studio {__version__}")
        self.geometry("1460x900")
        self.minsize(1120, 700)
        self.configure(bg=COLORS["ink"])

        self.analyses: list[AnimationAnalysis] = []
        self.layout = None
        self.grid_overrides: dict[str, GridSpec] = {}
        self.pivot_overrides: dict[str, tuple[int, int]] = {}
        self.current_index = -1
        self.selected_frame = 0
        self.preview_animation_index = 0
        self.preview_frame_index = 0
        self.preview_running = False
        self._preview_job: str | None = None
        self._reanalyze_job: str | None = None
        self._resize_job: str | None = None
        self._sheet_photo: ImageTk.PhotoImage | None = None
        self._preview_photo: ImageTk.PhotoImage | None = None
        self.frame_size_width: int | None = None
        self.frame_size_height: int | None = None
        self.frame_size_driver = "height"
        self.frame_size_target: int | None = None
        self._frame_size_ratio: float | None = None
        self._updating_frame_size_fields = False
        self._last_browser_directory: Path | None = None

        self.alpha_var = tk.IntVar(value=0)
        self.bg_tolerance_var = tk.IntVar(value=0)
        self.pad_left_var = tk.IntVar(value=0)
        self.pad_top_var = tk.IntVar(value=0)
        self.pad_right_var = tk.IntVar(value=0)
        self.pad_bottom_var = tk.IntVar(value=0)
        self.group_var = tk.BooleanVar(value=True)
        self.anchor_var = tk.StringVar(value="feet")
        self.square_var = tk.BooleanVar(value=False)
        self.preview_all_var = tk.BooleanVar(value=True)
        self.fps_var = tk.IntVar(value=8)
        self.grid_columns_var = tk.IntVar(value=5)
        self.grid_rows_var = tk.IntVar(value=5)
        self.grid_width_var = tk.IntVar(value=256)
        self.grid_height_var = tk.IntVar(value=256)
        self.pivot_x_var = tk.IntVar(value=128)
        self.pivot_y_var = tk.IntVar(value=256)
        self.frame_size_width_var = tk.StringVar(value="1")
        self.frame_size_height_var = tk.StringVar(value="1")
        self.frame_size_lock_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="Aggiungi una o più animazioni dello stesso personaggio.")

        self._configure_styles()
        self._build_interface()
        self._bind_events()

        if initial_paths:
            self.after(120, lambda: self._load_initial(initial_paths))

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Horizontal.TScale",
            background=COLORS["panel"],
            troughcolor=COLORS["ink"],
        )
        style.configure(
            "Studio.TCheckbutton",
            background=COLORS["panel"],
            foreground=COLORS["text"],
            font=("Avenir Next", 11),
        )
        style.map(
            "Studio.TCheckbutton",
            background=[("active", COLORS["panel"])],
            foreground=[("disabled", COLORS["muted"])],
        )
        style.configure(
            "Studio.TRadiobutton",
            background=COLORS["panel"],
            foreground=COLORS["text"],
            font=("Avenir Next", 11),
        )
        style.map("Studio.TRadiobutton", background=[("active", COLORS["panel"])])
        style.configure(
            "Studio.TSpinbox",
            fieldbackground=COLORS["ink"],
            foreground=COLORS["text"],
            arrowcolor=COLORS["cyan"],
        )

    def _button(
        self,
        parent: tk.Misc,
        text: str,
        command: Any,
        *,
        accent: bool = False,
        warning: bool = False,
        compact: bool = False,
    ) -> FlatButton:
        if warning:
            background = COLORS["amber"]
            foreground = COLORS["ink"]
            hover_background = COLORS["danger"]
            hover_foreground = COLORS["ink"]
        elif accent:
            background = COLORS["cyan"]
            foreground = COLORS["ink"]
            hover_background = COLORS["amber"]
            hover_foreground = COLORS["ink"]
        else:
            background = COLORS["panel_alt"]
            foreground = COLORS["text"]
            hover_background = COLORS["line"]
            hover_foreground = COLORS["white"]
        return FlatButton(
            parent,
            text=text,
            command=command,
            background=background,
            foreground=foreground,
            hover_background=hover_background,
            hover_foreground=hover_foreground,
            padx=10 if compact else 16,
            pady=5 if compact else 8,
        )

    def _section(self, parent: tk.Misc, title: str, subtitle: str = "") -> tk.Frame:
        frame = tk.Frame(parent, bg=COLORS["panel"], padx=15, pady=12)
        tk.Label(
            frame,
            text=title.upper(),
            bg=COLORS["panel"],
            fg=COLORS["amber"],
            font=("Menlo", 9, "bold"),
        ).pack(anchor="w")
        if subtitle:
            tk.Label(
                frame,
                text=subtitle,
                bg=COLORS["panel"],
                fg=COLORS["muted"],
                font=("Avenir Next", 9),
                wraplength=225,
                justify="left",
            ).pack(anchor="w", pady=(3, 8))
        return frame

    def _build_interface(self) -> None:
        header = tk.Frame(self, bg=COLORS["ink"], padx=20, pady=14)
        header.pack(fill="x")
        mark = tk.Canvas(header, width=42, height=42, bg=COLORS["ink"], highlightthickness=0)
        mark.pack(side="left", padx=(0, 12))
        for row in range(3):
            for col in range(3):
                fill = COLORS["amber"] if (row, col) == (2, 1) else COLORS["cyan"]
                mark.create_rectangle(
                    3 + col * 13,
                    3 + row * 13,
                    13 + col * 13,
                    13 + row * 13,
                    fill=fill,
                    outline="",
                )
        title_box = tk.Frame(header, bg=COLORS["ink"])
        title_box.pack(side="left")
        tk.Label(
            title_box,
            text="SPRITE GRID STUDIO",
            bg=COLORS["ink"],
            fg=COLORS["text"],
            font=("Avenir Next Condensed", 20, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_box,
            text="Ritagli stabili. Pivot leggibili. Animazioni senza scatti.",
            bg=COLORS["ink"],
            fg=COLORS["muted"],
            font=("Avenir Next", 10),
        ).pack(anchor="w")

        actions = tk.Frame(header, bg=COLORS["ink"])
        actions.pack(side="right")
        self._button(actions, "Apri progetto", self.open_project, compact=True).pack(side="left", padx=4)
        self._button(actions, "Salva progetto", self.save_project_dialog, compact=True).pack(side="left", padx=4)
        self._button(actions, "Esporta JSON", self.export_dialog, accent=True).pack(side="left", padx=(8, 0))

        main = tk.PanedWindow(
            self,
            orient="horizontal",
            bg=COLORS["line"],
            sashwidth=2,
            bd=0,
            relief="flat",
        )
        main.pack(fill="both", expand=True, padx=18)

        left = tk.Frame(main, bg=COLORS["panel"], width=270)
        center = tk.Frame(main, bg=COLORS["ink"])
        right = tk.Frame(main, bg=COLORS["panel"], width=270)
        main.add(left, minsize=245, width=270)
        main.add(center, minsize=520, stretch="always")
        main.add(right, minsize=250, width=270)
        self._build_library(left)
        self._build_workspace(center)
        self._build_inspector(right)

        self._build_preview(self)
        status = tk.Label(
            self,
            textvariable=self.status_var,
            bg=COLORS["ink"],
            fg=COLORS["muted"],
            anchor="w",
            padx=20,
            pady=7,
            font=("Menlo", 9),
        )
        status.pack(fill="x")

    def _build_library(self, parent: tk.Frame) -> None:
        section = self._section(
            parent,
            "Animazioni",
            "Carica idle, walk, attack e le altre azioni dello stesso personaggio.",
        )
        section.pack(fill="x")
        controls = tk.Frame(section, bg=COLORS["panel"])
        controls.pack(fill="x")
        self._button(controls, "+ PNG", self.add_images_dialog, accent=True, compact=True).pack(
            side="left", fill="x", expand=True, padx=(0, 4)
        )
        self._button(controls, "Rimuovi", self.remove_selected, compact=True).pack(
            side="left", fill="x", expand=True, padx=(4, 0)
        )
        folder_controls = tk.Frame(section, bg=COLORS["panel"])
        folder_controls.pack(fill="x", pady=(8, 0))
        self._button(
            folder_controls,
            "Apri cartella…",
            self.add_folder_dialog,
            compact=True,
        ).pack(fill="x", pady=(0, 5))
        self._button(
            folder_controls,
            "Cambia personaggio…",
            self.change_character_dialog,
            warning=True,
            compact=True,
        ).pack(fill="x")
        self.animation_list = tk.Listbox(
            parent,
            bg=COLORS["panel"],
            fg=COLORS["text"],
            selectbackground=COLORS["cyan"],
            selectforeground=COLORS["ink"],
            activestyle="none",
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=("Avenir Next", 11),
            exportselection=False,
        )
        self.animation_list.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        self.animation_list.bind("<<ListboxSelect>>", self._on_animation_selected)

        legend = self._section(parent, "Segni sul foglio")
        legend.pack(fill="x", side="bottom")
        for color, text in [
            (COLORS["line"], "griglia sorgente"),
            (COLORS["cyan"], "pixel rilevati"),
            (COLORS["amber"], "cella esportata"),
        ]:
            row = tk.Frame(legend, bg=COLORS["panel"])
            row.pack(fill="x", pady=2)
            tk.Label(row, text="■", fg=color, bg=COLORS["panel"], font=("Menlo", 10)).pack(side="left")
            tk.Label(
                row,
                text=text,
                fg=COLORS["muted"],
                bg=COLORS["panel"],
                font=("Avenir Next", 10),
            ).pack(side="left", padx=7)

    def _build_workspace(self, parent: tk.Frame) -> None:
        bar = tk.Frame(parent, bg=COLORS["ink"], pady=8)
        bar.pack(fill="x")
        self.sheet_title = tk.Label(
            bar,
            text="NESSUN FOGLIO",
            bg=COLORS["ink"],
            fg=COLORS["text"],
            font=("Menlo", 10, "bold"),
        )
        self.sheet_title.pack(side="left", padx=12)
        self.sheet_metrics = tk.Label(
            bar,
            text="",
            bg=COLORS["ink"],
            fg=COLORS["muted"],
            font=("Menlo", 9),
        )
        self.sheet_metrics.pack(side="right", padx=12)
        self.sheet_canvas = tk.Canvas(
            parent,
            bg="#09111C",
            highlightthickness=1,
            highlightbackground=COLORS["line"],
            cursor="crosshair",
        )
        self.sheet_canvas.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.sheet_canvas.bind("<Button-1>", self._select_frame_from_canvas)
        self.sheet_canvas.bind("<Configure>", self._schedule_render)

    def _build_inspector(self, parent: tk.Frame) -> None:
        canvas = tk.Canvas(parent, bg=COLORS["panel"], highlightthickness=0, width=270)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        body = tk.Frame(canvas, bg=COLORS["panel"])
        body.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=body, anchor="nw", width=266)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        preset = self._section(body, "Preset")
        preset.pack(fill="x")
        row = tk.Frame(preset, bg=COLORS["panel"])
        row.pack(fill="x", pady=(5, 0))
        self._button(row, "Lossless", lambda: self.apply_preset("lossless"), compact=True).pack(
            side="left", fill="x", expand=True, padx=(0, 4)
        )
        self._button(row, "Come Boss", lambda: self.apply_preset("boss"), compact=True).pack(
            side="left", fill="x", expand=True, padx=(4, 0)
        )

        detect = self._section(body, "Rilevamento", "La soglia ignora soltanto i pixel più trasparenti.")
        detect.pack(fill="x")
        self._labeled_scale(detect, "Alpha", self.alpha_var, 0, 254)
        self._labeled_scale(detect, "Sfondo", self.bg_tolerance_var, 0, 128)

        padding = self._section(body, "Margine", "Pixel aggiunti alla cella comune finale.")
        padding.pack(fill="x")
        grid = tk.Frame(padding, bg=COLORS["panel"])
        grid.pack(fill="x")
        for column, (label, variable) in enumerate(
            [
                ("L", self.pad_left_var),
                ("T", self.pad_top_var),
                ("R", self.pad_right_var),
                ("B", self.pad_bottom_var),
            ]
        ):
            block = tk.Frame(grid, bg=COLORS["panel"])
            block.grid(row=0, column=column, padx=3, sticky="ew")
            grid.columnconfigure(column, weight=1)
            tk.Label(block, text=label, bg=COLORS["panel"], fg=COLORS["muted"], font=("Menlo", 8)).pack()
            ttk.Spinbox(
                block,
                from_=0,
                to=128,
                width=4,
                textvariable=variable,
                style="Studio.TSpinbox",
            ).pack(fill="x")

        output = self._section(
            body,
            "frame_size · scaler gioco",
            "Modifica meta.frame_size. Con celle separate, ogni animazione mantiene il proprio rapporto.",
        )
        output.pack(fill="x")
        self.frame_size_mode_label = tk.Label(
            output,
            text="AUTOMATICO",
            bg=COLORS["panel"],
            fg=COLORS["cyan"],
            font=("Menlo", 9, "bold"),
            anchor="w",
        )
        self.frame_size_mode_label.pack(fill="x", pady=(0, 5))
        ttk.Checkbutton(
            output,
            text="Mantieni proporzione W:H",
            variable=self.frame_size_lock_var,
            command=self._on_frame_size_ratio_toggle,
            style="Studio.TCheckbutton",
        ).pack(anchor="w", pady=(0, 6))
        self._two_column_spin(
            output,
            "W",
            self.frame_size_width_var,
            "H",
            self.frame_size_height_var,
            1,
            4096,
        )
        output_actions = tk.Frame(output, bg=COLORS["panel"])
        output_actions.pack(fill="x", pady=(8, 0))
        self._button(
            output_actions,
            "Applica W × H",
            self.apply_frame_size,
            accent=True,
            compact=True,
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        self._button(
            output_actions,
            "Automatico",
            self.use_automatic_frame_size,
            compact=True,
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        group = self._section(
            body,
            "Ritaglio e ingombro",
            "Scegli una cella unica oppure una cella stabile ma distinta per ogni animazione.",
        )
        group.pack(fill="x")
        ttk.Radiobutton(
            group,
            text="Cella comune al personaggio",
            variable=self.group_var,
            value=True,
            command=self._on_group_mode_changed,
            style="Studio.TRadiobutton",
        ).pack(anchor="w", pady=2)
        ttk.Radiobutton(
            group,
            text="Cella separata per animazione",
            variable=self.group_var,
            value=False,
            command=self._on_group_mode_changed,
            style="Studio.TRadiobutton",
        ).pack(anchor="w", pady=2)
        ttk.Radiobutton(
            group,
            text="Pivot dei piedi",
            variable=self.anchor_var,
            value="feet",
            style="Studio.TRadiobutton",
        ).pack(anchor="w", pady=2)
        ttk.Radiobutton(
            group,
            text="Coordinate della griglia",
            variable=self.anchor_var,
            value="grid",
            style="Studio.TRadiobutton",
        ).pack(anchor="w", pady=2)
        ttk.Checkbutton(
            group,
            text="Forza cella quadrata",
            variable=self.square_var,
            style="Studio.TCheckbutton",
        ).pack(anchor="w", pady=2)

        source = self._section(body, "Griglia sorgente", "Correggi i valori dedotti per il foglio selezionato.")
        source.pack(fill="x")
        self._two_column_spin(source, "Colonne", self.grid_columns_var, "Righe", self.grid_rows_var, 1, 999)
        self._two_column_spin(source, "Larghezza", self.grid_width_var, "Altezza", self.grid_height_var, 1, 4096)
        self._button(source, "Applica griglia", self.apply_grid_override, compact=True).pack(fill="x", pady=(8, 0))

        pivot = self._section(body, "Pivot selezionato", "Regola manualmente il punto di appoggio se i piedi non coincidono.")
        pivot.pack(fill="x")
        self._two_column_spin(pivot, "X", self.pivot_x_var, "Y", self.pivot_y_var, -4096, 4096)
        self._button(pivot, "Applica pivot", self.apply_pivot_override, compact=True).pack(fill="x", pady=(8, 0))

        warnings = self._section(body, "Controllo")
        warnings.pack(fill="x")
        self.warning_label = tk.Label(
            warnings,
            text="Nessun avviso.",
            bg=COLORS["panel"],
            fg=COLORS["muted"],
            justify="left",
            anchor="w",
            wraplength=225,
            font=("Avenir Next", 9),
        )
        self.warning_label.pack(fill="x")

    def _labeled_scale(self, parent: tk.Frame, label: str, variable: tk.IntVar, start: int, end: int) -> None:
        row = tk.Frame(parent, bg=COLORS["panel"])
        row.pack(fill="x", pady=3)
        tk.Label(row, text=label, bg=COLORS["panel"], fg=COLORS["text"], font=("Avenir Next", 10)).pack(side="left")
        tk.Label(row, textvariable=variable, bg=COLORS["panel"], fg=COLORS["cyan"], font=("Menlo", 9, "bold")).pack(side="right")
        ttk.Scale(
            parent,
            from_=start,
            to=end,
            variable=variable,
            orient="horizontal",
            style="Horizontal.TScale",
        ).pack(fill="x", pady=(0, 5))

    def _two_column_spin(
        self,
        parent: tk.Frame,
        left_label: str,
        left_var: tk.Variable,
        right_label: str,
        right_var: tk.Variable,
        minimum: int,
        maximum: int,
    ) -> None:
        row = tk.Frame(parent, bg=COLORS["panel"])
        row.pack(fill="x", pady=3)
        for column, (label, variable) in enumerate([(left_label, left_var), (right_label, right_var)]):
            block = tk.Frame(row, bg=COLORS["panel"])
            block.grid(row=0, column=column, padx=(0, 4) if column == 0 else (4, 0), sticky="ew")
            row.columnconfigure(column, weight=1)
            tk.Label(block, text=label, bg=COLORS["panel"], fg=COLORS["muted"], font=("Avenir Next", 9)).pack(anchor="w")
            ttk.Spinbox(
                block,
                from_=minimum,
                to=maximum,
                textvariable=variable,
                style="Studio.TSpinbox",
            ).pack(fill="x")

    def _build_preview(self, parent: tk.Misc) -> None:
        preview = tk.Frame(parent, bg=COLORS["panel_alt"], height=205)
        preview.pack(fill="x", padx=18, pady=(10, 0))
        preview.pack_propagate(False)
        controls = tk.Frame(preview, bg=COLORS["panel_alt"], width=245, padx=14, pady=12)
        controls.pack(side="left", fill="y")
        controls.pack_propagate(False)
        tk.Label(
            controls,
            text="PROVA MOVIMENTO",
            bg=COLORS["panel_alt"],
            fg=COLORS["amber"],
            font=("Menlo", 9, "bold"),
        ).pack(anchor="w")
        self.preview_name = tk.Label(
            controls,
            text="Nessuna animazione",
            bg=COLORS["panel_alt"],
            fg=COLORS["text"],
            font=("Avenir Next Condensed", 15, "bold"),
            wraplength=215,
            justify="left",
        )
        self.preview_name.pack(anchor="w", pady=(5, 8))
        row = tk.Frame(controls, bg=COLORS["panel_alt"])
        row.pack(fill="x")
        self.play_button = self._button(row, "▶ Riproduci", self.toggle_preview, accent=True, compact=True)
        self.play_button.pack(side="left")
        ttk.Checkbutton(
            row,
            text="Tutte",
            variable=self.preview_all_var,
            style="Studio.TCheckbutton",
        ).pack(side="left", padx=10)
        fps_row = tk.Frame(controls, bg=COLORS["panel_alt"])
        fps_row.pack(fill="x", pady=(10, 0))
        tk.Label(fps_row, text="FPS", bg=COLORS["panel_alt"], fg=COLORS["muted"], font=("Menlo", 9)).pack(side="left")
        ttk.Spinbox(
            fps_row,
            from_=1,
            to=60,
            width=5,
            textvariable=self.fps_var,
            style="Studio.TSpinbox",
        ).pack(side="left", padx=8)
        self.preview_counter = tk.Label(
            fps_row,
            text="—",
            bg=COLORS["panel_alt"],
            fg=COLORS["cyan"],
            font=("Menlo", 9),
        )
        self.preview_counter.pack(side="right")
        self.preview_canvas = tk.Canvas(
            preview,
            bg="#09111C",
            highlightthickness=0,
            height=205,
        )
        self.preview_canvas.pack(side="left", fill="both", expand=True)
        self.preview_canvas.bind("<Configure>", lambda _event: self.render_preview())

    def _bind_events(self) -> None:
        for variable in [
            self.alpha_var,
            self.bg_tolerance_var,
            self.pad_left_var,
            self.pad_top_var,
            self.pad_right_var,
            self.pad_bottom_var,
            self.group_var,
            self.anchor_var,
            self.square_var,
        ]:
            variable.trace_add("write", self._schedule_reanalysis)
        self.bind("<Command-o>", lambda _event: self.add_images_dialog())
        self.bind("<Control-o>", lambda _event: self.add_images_dialog())
        self.bind("<Command-s>", lambda _event: self.save_project_dialog())
        self.bind("<Control-s>", lambda _event: self.save_project_dialog())
        self.bind("<space>", lambda _event: self.toggle_preview())
        self.frame_size_width_var.trace_add(
            "write",
            lambda *_args: self._on_frame_size_field_changed("width"),
        )
        self.frame_size_height_var.trace_add(
            "write",
            lambda *_args: self._on_frame_size_field_changed("height"),
        )

    def settings(self) -> AnalysisSettings:
        return AnalysisSettings(
            alpha_threshold=int(self.alpha_var.get()),
            background_tolerance=int(self.bg_tolerance_var.get()),
            padding=Margins(
                left=int(self.pad_left_var.get()),
                top=int(self.pad_top_var.get()),
                right=int(self.pad_right_var.get()),
                bottom=int(self.pad_bottom_var.get()),
            ),
            group_common_size=bool(self.group_var.get()),
            anchor_mode=self.anchor_var.get(),
            force_square=bool(self.square_var.get()),
            frame_size_width=self.frame_size_width,
            frame_size_height=self.frame_size_height,
            frame_size_lock_ratio=bool(self.frame_size_lock_var.get()),
            frame_size_driver=self.frame_size_driver,
            frame_size_target=self.frame_size_target,
        ).validated()

    def _set_settings(self, settings: AnalysisSettings) -> None:
        self.alpha_var.set(settings.alpha_threshold)
        self.bg_tolerance_var.set(settings.background_tolerance)
        self.pad_left_var.set(settings.padding.left)
        self.pad_top_var.set(settings.padding.top)
        self.pad_right_var.set(settings.padding.right)
        self.pad_bottom_var.set(settings.padding.bottom)
        self.group_var.set(settings.group_common_size)
        self.anchor_var.set(settings.anchor_mode)
        self.square_var.set(settings.force_square)
        self.frame_size_width = settings.frame_size_width
        self.frame_size_height = settings.frame_size_height
        self.frame_size_driver = settings.frame_size_driver
        self.frame_size_target = settings.frame_size_target
        self._frame_size_ratio = None
        if settings.frame_size_width is not None and settings.frame_size_height is not None:
            self._set_frame_size_fields(
                settings.frame_size_width,
                settings.frame_size_height,
            )
        self.frame_size_lock_var.set(settings.frame_size_lock_ratio)
        if settings.frame_size_lock_ratio and settings.group_common_size:
            self._capture_frame_size_ratio()

    def apply_preset(self, name: str) -> None:
        if name == "boss":
            self.alpha_var.set(64)
            self.pad_left_var.set(0)
            self.pad_top_var.set(2)
            self.pad_right_var.set(0)
            self.pad_bottom_var.set(1)
            self.status_var.set("Preset Come Boss: alpha 64, margine superiore 2, inferiore 1.")
        else:
            self.alpha_var.set(0)
            self.pad_left_var.set(0)
            self.pad_top_var.set(0)
            self.pad_right_var.set(0)
            self.pad_bottom_var.set(0)
            self.status_var.set("Preset Lossless: conserva ogni pixel con alpha maggiore di zero.")

    def _load_initial(self, paths: list[str]) -> None:
        project_files = [path for path in paths if Path(path).suffix.lower() == ".json" and path.endswith(".sgs.json")]
        if project_files:
            self._open_project_path(Path(project_files[0]))
            return
        self.add_images([Path(path) for path in paths if Path(path).suffix.lower() == ".png"])

    def _browser_initial_directory(self) -> Path | None:
        source_directory = export_initial_directory(
            [analysis.json_path for analysis in self.analyses],
            self.current_index,
        )
        return source_directory or self._last_browser_directory

    def add_images_dialog(self) -> None:
        options: dict[str, Any] = {
            "title": "Aggiungi spritesheet da qualsiasi cartella",
            "filetypes": [("Spritesheet PNG", "*.png")],
        }
        initial_directory = self._browser_initial_directory()
        if initial_directory:
            options["initialdir"] = str(initial_directory)
        paths = filedialog.askopenfilenames(
            **options,
        )
        if paths:
            self._last_browser_directory = Path(paths[0]).expanduser().resolve().parent
            self.add_images([Path(path) for path in paths])

    def _choose_character_folder(self, title: str) -> Path | None:
        options: dict[str, Any] = {"title": title, "mustexist": True}
        initial_directory = self._browser_initial_directory()
        if initial_directory:
            options["initialdir"] = str(initial_directory)
        selected = filedialog.askdirectory(**options)
        if not selected:
            return None
        folder = Path(selected).expanduser().resolve()
        self._last_browser_directory = folder
        return folder

    def _pairs_from_folder(self, folder: Path) -> tuple[list[tuple[Path, Path]], list[Path]] | None:
        try:
            pairs, missing_json = discover_animation_pairs(folder)
        except (OSError, ValueError) as error:
            messagebox.showerror("Cartella non leggibile", str(error), parent=self)
            return None
        if not pairs:
            detail = ""
            if missing_json:
                detail = "\n\nPNG senza JSON corrispondente:\n" + "\n".join(
                    path.name for path in missing_json[:12]
                )
            messagebox.showwarning(
                "Nessuna animazione valida",
                "La cartella deve contenere almeno una coppia con lo stesso nome: file.png + file.json."
                + detail,
                parent=self,
            )
            return None
        return pairs, missing_json

    def add_folder_dialog(self) -> None:
        folder = self._choose_character_folder("Aggiungi tutte le animazioni della cartella")
        if folder is None:
            return
        discovered = self._pairs_from_folder(folder)
        if discovered is None:
            return
        pairs, missing_json = discovered
        added = self._add_pairs(pairs)
        skipped = f" · {len(missing_json)} PNG senza JSON saltate" if missing_json else ""
        if added:
            self.status_var.set(f"{added} animazioni aggiunte da {folder.name}{skipped}.")
        else:
            self.status_var.set(f"Nessuna nuova animazione in {folder.name}{skipped}.")

    def change_character_dialog(self) -> None:
        folder = self._choose_character_folder("Scegli la cartella del nuovo personaggio")
        if folder is None:
            return
        discovered = self._pairs_from_folder(folder)
        if discovered is None:
            return
        pairs, missing_json = discovered
        previous_grid_overrides = self.grid_overrides
        previous_pivot_overrides = self.pivot_overrides
        previous_frame_size = (self.frame_size_width, self.frame_size_height)
        previous_frame_size_target = self.frame_size_target
        previous_frame_size_ratio = self._frame_size_ratio
        self.grid_overrides = {}
        self.pivot_overrides = {}
        # A manual frame_size belongs to the current character. Start the new
        # one from its automatic crop; _sync_frame_size_controls will capture
        # its new ratio if the lock toggle is still enabled.
        self.frame_size_width = None
        self.frame_size_height = None
        self.frame_size_target = None
        self._frame_size_ratio = None
        if not self._reanalyze_with_pairs(pairs):
            self.grid_overrides = previous_grid_overrides
            self.pivot_overrides = previous_pivot_overrides
            self.frame_size_width, self.frame_size_height = previous_frame_size
            self.frame_size_target = previous_frame_size_target
            self._frame_size_ratio = previous_frame_size_ratio
            return
        self._select_animation(0)
        skipped = f" · {len(missing_json)} PNG senza JSON saltate" if missing_json else ""
        self.status_var.set(
            f"Personaggio cambiato: {len(pairs)} animazioni da {folder.name}{skipped} "
            "· frame_size automatico ricalcolato."
        )

    def add_images(self, paths: list[Path]) -> None:
        if paths:
            self._last_browser_directory = paths[0].expanduser().resolve().parent
        existing = {analysis.identity for analysis in self.analyses}
        new_pairs: list[tuple[Path, Path]] = []
        for image_path in paths:
            image_path = image_path.expanduser().resolve()
            if str(image_path) in existing:
                continue
            json_path = image_path.with_suffix(".json")
            if not json_path.is_file():
                chosen = filedialog.askopenfilename(
                    title=f"Scegli il JSON per {image_path.name}",
                    initialdir=image_path.parent,
                    filetypes=[("JSON", "*.json")],
                )
                if not chosen:
                    continue
                json_path = Path(chosen)
            new_pairs.append((image_path, json_path))
        self._add_pairs(new_pairs)

    def _add_pairs(self, pairs: list[tuple[Path, Path]]) -> int:
        existing = {analysis.identity for analysis in self.analyses}
        new_pairs = [
            (image_path.expanduser().resolve(), json_path.expanduser().resolve())
            for image_path, json_path in pairs
            if str(image_path.expanduser().resolve()) not in existing
        ]
        if not new_pairs:
            return 0
        previous_count = len(self.analyses)
        all_pairs = [(analysis.image_path, analysis.json_path) for analysis in self.analyses] + new_pairs
        if not self._reanalyze_with_pairs(all_pairs):
            return 0
        self._select_animation(previous_count)
        return len(new_pairs)

    def remove_selected(self) -> None:
        if self.current_index < 0 or not self.analyses:
            return
        removed = self.analyses.pop(self.current_index)
        self.grid_overrides.pop(removed.identity, None)
        self.pivot_overrides.pop(removed.identity, None)
        if self.analyses:
            self.layout = compute_layout(self.analyses, self.settings())
            self._select_animation(min(self.current_index, len(self.analyses) - 1))
        else:
            self.current_index = -1
            self.layout = None
            self._refresh_all()

    def _schedule_reanalysis(self, *_args: Any) -> None:
        if not self.analyses:
            return
        if self._reanalyze_job:
            self.after_cancel(self._reanalyze_job)
        self._reanalyze_job = self.after(180, self.reanalyze_all)

    def reanalyze_all(self) -> None:
        self._reanalyze_job = None
        pairs = [(analysis.image_path, analysis.json_path) for analysis in self.analyses]
        self._reanalyze_with_pairs(pairs, preserve_selection=True)

    def _reanalyze_with_pairs(
        self,
        pairs: list[tuple[Path, Path]],
        *,
        preserve_selection: bool = False,
    ) -> bool:
        old_index = self.current_index if preserve_selection else 0
        try:
            settings = self.settings()
            self.status_var.set(f"Analisi di {len(pairs)} animazioni…")
            self.update_idletasks()
            analyses = []
            for image_path, json_path in pairs:
                identity = str(image_path.expanduser().resolve())
                analysis = analyze_animation(
                    image_path,
                    json_path,
                    settings,
                    self.grid_overrides.get(identity),
                )
                if identity in self.pivot_overrides:
                    analysis.pivot = self.pivot_overrides[identity]
                analyses.append(analysis)
            new_layout = compute_layout(analyses, settings)
            self.analyses = analyses
            self.layout = new_layout
            self.current_index = min(max(0, old_index), len(analyses) - 1)
            self.preview_animation_index = self.current_index
            self.preview_frame_index = min(
                self.preview_frame_index,
                max(0, len(analyses[self.current_index].frames) - 1),
            )
            self._refresh_all()
            self.status_var.set(
                f"{len(analyses)} animazioni · {sum(len(item.frames) for item in analyses)} frame analizzati."
            )
            return True
        except (OSError, ValueError, tk.TclError) as error:
            messagebox.showerror("Analisi non riuscita", str(error), parent=self)
            self.status_var.set(f"Errore: {error}")
            return False

    def _refresh_all(self) -> None:
        self.animation_list.delete(0, "end")
        resolved_frame_sizes = self._resolved_frame_sizes()
        for analysis in self.analyses:
            suffix = ""
            if self.layout:
                rect = self.layout.rect_for(analysis)
                frame_size = resolved_frame_sizes.get(
                    analysis.identity,
                    (rect.width, rect.height),
                )
                if frame_size != (rect.width, rect.height):
                    suffix = (
                        f"  {rect.width}×{rect.height} → "
                        f"{frame_size[0]}×{frame_size[1]}"
                    )
                else:
                    suffix = f"  {rect.width}×{rect.height}"
            self.animation_list.insert("end", f"{analysis.name}{suffix}")
        if self.analyses and self.current_index >= 0:
            self.animation_list.selection_set(self.current_index)
            self.animation_list.activate(self.current_index)
            self._sync_selected_controls()
        else:
            self.sheet_title.configure(text="NESSUN FOGLIO")
            self.sheet_metrics.configure(text="")
        self.render_sheet()
        self.render_preview()
        self._sync_frame_size_controls()
        self._update_warnings()

    def _select_animation(self, index: int) -> None:
        if not self.analyses:
            return
        self.current_index = min(max(0, index), len(self.analyses) - 1)
        self.preview_animation_index = self.current_index
        self.preview_frame_index = 0
        self.selected_frame = 0
        self.animation_list.selection_clear(0, "end")
        self.animation_list.selection_set(self.current_index)
        self.animation_list.activate(self.current_index)
        self._sync_selected_controls()
        self._sync_frame_size_controls()
        self.render_sheet()
        self.render_preview()
        self._update_warnings()

    def _on_animation_selected(self, _event: tk.Event[Any]) -> None:
        selection = self.animation_list.curselection()
        if selection:
            self._select_animation(int(selection[0]))

    def _sync_selected_controls(self) -> None:
        if self.current_index < 0 or not self.analyses:
            return
        analysis = self.analyses[self.current_index]
        self.grid_columns_var.set(analysis.grid.columns)
        self.grid_rows_var.set(analysis.grid.rows)
        self.grid_width_var.set(analysis.grid.cell_width)
        self.grid_height_var.set(analysis.grid.cell_height)
        self.pivot_x_var.set(analysis.pivot[0])
        self.pivot_y_var.set(analysis.pivot[1])

    def apply_grid_override(self) -> None:
        if self.current_index < 0:
            return
        analysis = self.analyses[self.current_index]
        try:
            override = GridSpec(
                int(self.grid_columns_var.get()),
                int(self.grid_rows_var.get()),
                int(self.grid_width_var.get()),
                int(self.grid_height_var.get()),
            ).validated(analysis.image.size, len(analysis.frames))
        except (ValueError, tk.TclError) as error:
            messagebox.showerror("Griglia non valida", str(error), parent=self)
            return
        self.grid_overrides[analysis.identity] = override
        self.reanalyze_all()

    def apply_pivot_override(self) -> None:
        if self.current_index < 0:
            return
        analysis = self.analyses[self.current_index]
        try:
            pivot = (int(self.pivot_x_var.get()), int(self.pivot_y_var.get()))
        except tk.TclError as error:
            messagebox.showerror("Pivot non valido", str(error), parent=self)
            return
        self.pivot_overrides[analysis.identity] = pivot
        analysis.pivot = pivot
        self.layout = compute_layout(self.analyses, self.settings())
        self._refresh_all()
        self.status_var.set(f"Pivot di {analysis.name} impostato a {pivot}.")

    def _set_frame_size_fields(self, width: int, height: int) -> None:
        self._updating_frame_size_fields = True
        try:
            self.frame_size_width_var.set(str(width))
            self.frame_size_height_var.set(str(height))
        finally:
            self._updating_frame_size_fields = False

    def _capture_frame_size_ratio(self) -> bool:
        if (
            not self.group_var.get()
            and self.layout
            and self.analyses
            and self.current_index >= 0
        ):
            crop = self.layout.rect_for(self.analyses[self.current_index])
            if crop.width <= 0 or crop.height <= 0:
                return False
            self._frame_size_ratio = crop.width / crop.height
            return True
        try:
            width = int(self.frame_size_width_var.get())
            height = int(self.frame_size_height_var.get())
            if width <= 0 or height <= 0:
                return False
        except (ValueError, tk.TclError):
            return False
        self._frame_size_ratio = width / height
        return True

    def _on_frame_size_ratio_toggle(self) -> None:
        if not self.frame_size_lock_var.get():
            self._frame_size_ratio = None
            self.frame_size_target = None
            self._refresh_all()
            self.status_var.set("Proporzione frame_size libera.")
            return
        if not self.group_var.get():
            self.frame_size_width = None
            self.frame_size_height = None
            self.frame_size_target = None
        if not self._capture_frame_size_ratio():
            self.frame_size_lock_var.set(False)
            self.status_var.set("Inserire W e H validi prima di bloccare la proporzione.")
            return
        if self.group_var.get():
            self.status_var.set(
                f"Proporzione frame_size bloccata a "
                f"{self.frame_size_width_var.get()}:{self.frame_size_height_var.get()}."
            )
        else:
            self.status_var.set(
                "Proporzione per animazione attiva; modifica W oppure H come dimensione guida."
            )
        self._refresh_all()

    def _on_frame_size_field_changed(self, changed_dimension: str) -> None:
        if (
            self._updating_frame_size_fields
            or not self.frame_size_lock_var.get()
            or self._frame_size_ratio is None
        ):
            return
        self.frame_size_driver = changed_dimension
        variable = (
            self.frame_size_width_var
            if changed_dimension == "width"
            else self.frame_size_height_var
        )
        try:
            value = int(variable.get())
            partner = proportional_partner(
                value,
                self._frame_size_ratio,
                changed_dimension,
            )
        except (ValueError, tk.TclError):
            return
        self._updating_frame_size_fields = True
        try:
            if changed_dimension == "width":
                self.frame_size_height_var.set(str(partner))
            else:
                self.frame_size_width_var.set(str(partner))
        finally:
            self._updating_frame_size_fields = False

    def apply_frame_size(self) -> None:
        if not self.analyses:
            return
        try:
            width = int(self.frame_size_width_var.get())
            height = int(self.frame_size_height_var.get())
            if width <= 0 or height <= 0:
                raise ValueError("Il frame_size deve essere maggiore di zero.")
        except (ValueError, tk.TclError) as error:
            messagebox.showerror("frame_size non valido", str(error), parent=self)
            return
        self.frame_size_width = width
        self.frame_size_height = height
        self.frame_size_target = None
        if not self.group_var.get() and self.frame_size_lock_var.get():
            self.frame_size_width = None
            self.frame_size_height = None
            self.frame_size_target = width if self.frame_size_driver == "width" else height
            self._refresh_all()
            dimension_label = "W" if self.frame_size_driver == "width" else "H"
            self.status_var.set(
                f"Scaler per animazione: {dimension_label} guida "
                f"{self.frame_size_target}; rapporti ricalcolati su {len(self.analyses)} animazioni."
            )
            return
        if self.frame_size_lock_var.get() and self._frame_size_ratio is None:
            self._capture_frame_size_ratio()
        self._refresh_all()
        self.status_var.set(
            f"meta.frame_size impostato a {width}×{height}; ritagli e pivot invariati."
        )

    def use_automatic_frame_size(self) -> None:
        self.frame_size_width = None
        self.frame_size_height = None
        self.frame_size_target = None
        if not self.analyses:
            return
        self._refresh_all()
        self.status_var.set("meta.frame_size automatico ripristinato; usa la misura del ritaglio.")

    def _sync_frame_size_controls(self) -> None:
        if not self.analyses or not self.layout:
            self.frame_size_mode_label.configure(text="AUTOMATICO", fg=COLORS["cyan"])
            return
        selected_index = self.current_index if 0 <= self.current_index < len(self.analyses) else 0
        analysis = self.analyses[selected_index]
        crop = self.layout.rect_for(analysis)
        if not self.group_var.get() and self.frame_size_lock_var.get():
            self._frame_size_ratio = crop.width / crop.height
            if self.frame_size_target is None:
                frame_size = (crop.width, crop.height)
                label = f"AUTO PER ANIMAZIONE · {analysis.name} {crop.width}×{crop.height}"
                color = COLORS["cyan"]
            else:
                frame_size = proportional_frame_size(
                    crop,
                    self.frame_size_driver,
                    self.frame_size_target,
                )
                dimension_label = "W" if self.frame_size_driver == "width" else "H"
                label = (
                    f"PER ANIMAZIONE · {dimension_label} {self.frame_size_target} · "
                    f"corrente {frame_size[0]}×{frame_size[1]}"
                )
                color = COLORS["amber"]
            self._set_frame_size_fields(*frame_size)
            self.frame_size_mode_label.configure(text=label, fg=color)
            return
        if self.frame_size_width is None or self.frame_size_height is None:
            self._set_frame_size_fields(crop.width, crop.height)
            if self.frame_size_lock_var.get():
                self._capture_frame_size_ratio()
            self.frame_size_mode_label.configure(
                text=f"AUTO · segue ritaglio {crop.width}×{crop.height}",
                fg=COLORS["cyan"],
            )
        else:
            self.frame_size_mode_label.configure(
                text=(
                    f"SCALER {self.frame_size_width}×{self.frame_size_height} "
                    f"· ritaglio invariato {crop.width}×{crop.height}"
                ),
                fg=COLORS["amber"],
            )

    def _resolved_frame_sizes(self) -> dict[str, tuple[int, int]]:
        if not self.analyses or not self.layout:
            return {}
        common_frame_size = (
            (self.frame_size_width, self.frame_size_height)
            if self.frame_size_width is not None and self.frame_size_height is not None
            else None
        )
        return resolve_frame_sizes(
            self.analyses,
            self.layout,
            group_common_size=bool(self.group_var.get()),
            lock_ratio=bool(self.frame_size_lock_var.get()),
            common_frame_size=common_frame_size,
            per_animation_driver=self.frame_size_driver,
            per_animation_target=self.frame_size_target,
        )

    def _on_group_mode_changed(self) -> None:
        self.frame_size_width = None
        self.frame_size_height = None
        self.frame_size_target = None
        self._frame_size_ratio = None
        if not self.group_var.get():
            self.frame_size_lock_var.set(True)
            self.status_var.set(
                "Cella separata: ogni animazione avrà rapporto, scaler e ingombro propri."
            )
        else:
            self.status_var.set("Cella comune: tutte le animazioni useranno lo stesso ingombro.")

    def _schedule_render(self, _event: tk.Event[Any] | None = None) -> None:
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(80, self.render_sheet)

    @staticmethod
    def _checker(size: tuple[int, int], cell: int = 16) -> Image.Image:
        image = Image.new("RGBA", size, (20, 31, 46, 255))
        draw = ImageDraw.Draw(image)
        for y in range(0, size[1], cell):
            for x in range(0, size[0], cell):
                if (x // cell + y // cell) % 2:
                    draw.rectangle((x, y, x + cell - 1, y + cell - 1), fill=(31, 47, 68, 255))
        return image

    def render_sheet(self) -> None:
        self._resize_job = None
        canvas = self.sheet_canvas
        canvas.delete("all")
        if self.current_index < 0 or not self.analyses or not self.layout:
            canvas.create_text(
                max(1, canvas.winfo_width()) // 2,
                max(1, canvas.winfo_height()) // 2,
                text="Trascina qui il tuo primo foglio\no usa + PNG",
                fill=COLORS["muted"],
                font=("Avenir Next", 14),
                justify="center",
            )
            return
        analysis = self.analyses[self.current_index]
        rect = self.layout.rect_for(analysis)
        width = max(200, canvas.winfo_width())
        height = max(200, canvas.winfo_height())
        scale = min((width - 34) / analysis.image.width, (height - 34) / analysis.image.height)
        display_size = (
            max(1, round(analysis.image.width * scale)),
            max(1, round(analysis.image.height * scale)),
        )
        checker = self._checker(analysis.image.size, max(8, analysis.grid.cell_width // 16))
        checker.alpha_composite(analysis.image)
        displayed = checker.resize(display_size, Image.Resampling.NEAREST)
        self._sheet_photo = ImageTk.PhotoImage(displayed)
        offset_x = (width - display_size[0]) / 2
        offset_y = (height - display_size[1]) / 2
        canvas.create_image(offset_x, offset_y, image=self._sheet_photo, anchor="nw")
        self._sheet_geometry = (offset_x, offset_y, scale)

        for column in range(analysis.grid.columns + 1):
            x = offset_x + (analysis.grid.origin_x + column * analysis.grid.cell_width) * scale
            canvas.create_line(x, offset_y, x, offset_y + display_size[1], fill=COLORS["line"], width=1)
        for row in range(analysis.grid.rows + 1):
            y = offset_y + (analysis.grid.origin_y + row * analysis.grid.cell_height) * scale
            canvas.create_line(offset_x, y, offset_x + display_size[0], y, fill=COLORS["line"], width=1)

        for frame in analysis.frames:
            if frame.content_bbox:
                box = frame.content_bbox.translated(frame.origin_x, frame.origin_y)
                canvas.create_rectangle(
                    offset_x + box.left * scale,
                    offset_y + box.top * scale,
                    offset_x + box.right * scale,
                    offset_y + box.bottom * scale,
                    outline=COLORS["cyan"],
                    width=1,
                )
            crop = rect.translated(frame.origin_x, frame.origin_y)
            canvas.create_rectangle(
                offset_x + crop.left * scale,
                offset_y + crop.top * scale,
                offset_x + crop.right * scale,
                offset_y + crop.bottom * scale,
                outline=COLORS["amber"],
                width=2 if frame.index == self.selected_frame else 1,
            )
        selected = analysis.frames[min(self.selected_frame, len(analysis.frames) - 1)]
        cell_x = offset_x + selected.origin_x * scale
        cell_y = offset_y + selected.origin_y * scale
        canvas.create_rectangle(
            cell_x,
            cell_y,
            cell_x + analysis.grid.cell_width * scale,
            cell_y + analysis.grid.cell_height * scale,
            outline=COLORS["white"],
            width=2,
        )
        self.sheet_title.configure(text=analysis.name.upper())
        self.sheet_metrics.configure(
            text=f"{analysis.grid.columns}×{analysis.grid.rows}  ·  sorgente {analysis.grid.cell_width}×{analysis.grid.cell_height}  ·  ritaglio {rect.width}×{rect.height}"
        )

    def _select_frame_from_canvas(self, event: tk.Event[Any]) -> None:
        if self.current_index < 0 or not hasattr(self, "_sheet_geometry"):
            return
        analysis = self.analyses[self.current_index]
        offset_x, offset_y, scale = self._sheet_geometry
        source_x = (event.x - offset_x) / scale
        source_y = (event.y - offset_y) / scale
        column = int((source_x - analysis.grid.origin_x) // analysis.grid.cell_width)
        row = int((source_y - analysis.grid.origin_y) // analysis.grid.cell_height)
        index = row * analysis.grid.columns + column
        if 0 <= column < analysis.grid.columns and 0 <= index < len(analysis.frames):
            self.selected_frame = index
            self.preview_animation_index = self.current_index
            self.preview_frame_index = index
            self.render_sheet()
            self.render_preview()

    def render_preview(self) -> None:
        canvas = self.preview_canvas
        canvas.delete("all")
        if not self.analyses or not self.layout:
            canvas.create_text(
                max(1, canvas.winfo_width()) // 2,
                max(1, canvas.winfo_height()) // 2,
                text="L'anteprima unificata apparirà qui",
                fill=COLORS["muted"],
                font=("Avenir Next", 12),
            )
            return
        animation_index = min(self.preview_animation_index, len(self.analyses) - 1)
        analysis = self.analyses[animation_index]
        frame_index = self.preview_frame_index % len(analysis.frames)
        frame = analysis.frames[frame_index]
        rect = self.layout.rect_for(analysis)
        crop = analysis.image.crop(rect.translated(frame.origin_x, frame.origin_y).box)
        width = max(300, canvas.winfo_width())
        height = max(170, canvas.winfo_height())
        scale = max(1, min(4, int(min((width - 80) / rect.width, (height - 35) / rect.height))))
        sprite = crop.resize((rect.width * scale, rect.height * scale), Image.Resampling.NEAREST)
        background = self._checker((width, height), 14)
        x = (width - sprite.width) // 2
        y = (height - sprite.height) // 2
        background.alpha_composite(sprite, (x, y))
        self._preview_photo = ImageTk.PhotoImage(background)
        canvas.create_image(0, 0, image=self._preview_photo, anchor="nw")
        pivot_x, pivot_y = self.layout.pivot_for(analysis)
        screen_pivot_x = x + (pivot_x - rect.left) * scale
        screen_pivot_y = y + (pivot_y - rect.top) * scale
        canvas.create_line(0, screen_pivot_y, width, screen_pivot_y, fill=COLORS["amber"], dash=(4, 4))
        canvas.create_line(screen_pivot_x - 10, screen_pivot_y, screen_pivot_x + 10, screen_pivot_y, fill=COLORS["white"], width=2)
        canvas.create_line(screen_pivot_x, screen_pivot_y - 10, screen_pivot_x, screen_pivot_y + 10, fill=COLORS["white"], width=2)
        self.preview_name.configure(text=analysis.name)
        self.preview_counter.configure(text=f"{frame.key} / {len(analysis.frames) - 1}  ·  {rect.width}×{rect.height}")

    def toggle_preview(self) -> None:
        self.preview_running = not self.preview_running
        self.play_button.configure(text="■ Ferma" if self.preview_running else "▶ Riproduci")
        if self.preview_running:
            self._schedule_preview_tick()
        elif self._preview_job:
            self.after_cancel(self._preview_job)
            self._preview_job = None

    def _schedule_preview_tick(self) -> None:
        if not self.preview_running:
            return
        try:
            fps = max(1, min(60, int(self.fps_var.get())))
        except tk.TclError:
            fps = 8
        self._preview_job = self.after(max(16, round(1000 / fps)), self._preview_tick)

    def _preview_tick(self) -> None:
        self._preview_job = None
        if not self.preview_running or not self.analyses:
            return
        analysis = self.analyses[self.preview_animation_index]
        self.preview_frame_index += 1
        if self.preview_frame_index >= len(analysis.frames):
            self.preview_frame_index = 0
            if self.preview_all_var.get():
                self.preview_animation_index = (self.preview_animation_index + 1) % len(self.analyses)
        self.render_preview()
        self._schedule_preview_tick()

    def _update_warnings(self) -> None:
        if self.current_index < 0 or not self.analyses:
            self.warning_label.configure(text="Nessun avviso.", fg=COLORS["muted"])
            return
        analysis = self.analyses[self.current_index]
        warnings = list(analysis.warnings)
        if self.layout:
            warnings.extend(self.layout.warnings)
        if warnings:
            self.warning_label.configure(text="\n".join(f"• {item}" for item in warnings[:6]), fg=COLORS["danger"])
        else:
            self.warning_label.configure(text="Nessun taglio o frame vuoto rilevato.", fg=COLORS["cyan"])

    def export_dialog(self) -> None:
        if not self.analyses or not self.layout:
            messagebox.showinfo("Niente da esportare", "Aggiungere almeno un'animazione.", parent=self)
            return
        initial_directory = self._browser_initial_directory()
        directory = filedialog.askdirectory(
            title="Scegli la cartella per i JSON esportati",
            initialdir=str(initial_directory) if initial_directory else None,
            mustexist=False,
        )
        if not directory:
            return
        self._last_browser_directory = Path(directory).expanduser().resolve()
        frame_sizes = self._resolved_frame_sizes()
        try:
            paths = export_all(
                self.analyses,
                self.layout,
                directory,
                overwrite=False,
                frame_sizes=frame_sizes,
            )
        except FileExistsError as error:
            overwrite = messagebox.askyesno(
                "File già presenti",
                f"{error}\n\nSovrascrivere i JSON esportati?",
                parent=self,
            )
            if not overwrite:
                return
            paths = export_all(
                self.analyses,
                self.layout,
                directory,
                overwrite=True,
                frame_sizes=frame_sizes,
            )
        except OSError as error:
            messagebox.showerror("Esportazione non riuscita", str(error), parent=self)
            return
        self.status_var.set(f"Esportati {len(paths)} JSON in {directory}")
        messagebox.showinfo(
            "Esportazione completata",
            "Creati:\n" + "\n".join(path.name for path in paths),
            parent=self,
        )

    def _project_options(self) -> dict[str, dict[str, Any]]:
        options: dict[str, dict[str, Any]] = {}
        for analysis in self.analyses:
            item: dict[str, Any] = {"pivot": list(analysis.pivot)}
            if analysis.identity in self.grid_overrides:
                grid = self.grid_overrides[analysis.identity]
                item["grid"] = {
                    "columns": grid.columns,
                    "rows": grid.rows,
                    "cell_width": grid.cell_width,
                    "cell_height": grid.cell_height,
                }
            options[analysis.identity] = item
        return options

    def save_project_dialog(self) -> None:
        if not self.analyses:
            messagebox.showinfo("Niente da salvare", "Aggiungere almeno un'animazione.", parent=self)
            return
        options: dict[str, Any] = {
            "title": "Salva progetto",
            "initialfile": "progetto.sgs.json",
            "defaultextension": ".json",
            "filetypes": [("Progetto Sprite Grid Studio", "*.json")],
        }
        initial_directory = self._browser_initial_directory()
        if initial_directory:
            options["initialdir"] = str(initial_directory)
        path = filedialog.asksaveasfilename(
            # Tk 8.6 on macOS crashes inside setAllowedFileTypes when a pattern
            # contains two suffixes ("*.sgs.json"). Filter by the final suffix;
            # the suggested filename still keeps the full .sgs.json convention.
            **options,
        )
        if not path:
            return
        try:
            saved = save_project(
                path,
                [(analysis.image_path, analysis.json_path) for analysis in self.analyses],
                self.settings(),
                fps=int(self.fps_var.get()),
                animation_options=self._project_options(),
            )
        except (OSError, ValueError, tk.TclError) as error:
            messagebox.showerror("Salvataggio non riuscito", str(error), parent=self)
            return
        self._last_browser_directory = saved.parent
        self.status_var.set(f"Progetto salvato: {saved.name}")

    def open_project(self) -> None:
        options: dict[str, Any] = {
            "title": "Apri progetto da qualsiasi cartella",
            "filetypes": [("Progetto Sprite Grid Studio", "*.json")],
        }
        initial_directory = self._browser_initial_directory()
        if initial_directory:
            options["initialdir"] = str(initial_directory)
        path = filedialog.askopenfilename(**options)
        if path:
            self._last_browser_directory = Path(path).expanduser().resolve().parent
            self._open_project_path(Path(path))

    def _open_project_path(self, path: Path) -> None:
        try:
            self._last_browser_directory = path.expanduser().resolve().parent
            pairs, settings, fps, options = load_project(path)
            self.analyses = []
            self.grid_overrides.clear()
            self.pivot_overrides.clear()
            for identity, item in options.items():
                grid_value = item.get("grid")
                if grid_value:
                    self.grid_overrides[identity] = GridSpec(**grid_value)
                pivot_value = item.get("pivot")
                if pivot_value and len(pivot_value) == 2:
                    self.pivot_overrides[identity] = (int(pivot_value[0]), int(pivot_value[1]))
            self._set_settings(settings)
            self.fps_var.set(fps)
            self._reanalyze_with_pairs(pairs)
            self.status_var.set(f"Progetto aperto: {path.name}")
        except (OSError, ValueError, KeyError, TypeError) as error:
            messagebox.showerror("Apertura non riuscita", str(error), parent=self)


def main(argv: list[str] | None = None) -> int:
    paths = (argv if argv is not None else sys.argv[1:])
    app = StudioApp(list(paths))
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
