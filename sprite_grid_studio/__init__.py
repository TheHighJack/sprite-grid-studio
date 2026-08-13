"""Sprite Grid Studio: pixel-perfect spritesheet JSON tooling."""

from .analysis import analyze_animation, compute_layout
from .models import AnalysisSettings, AnimationAnalysis, GridSpec, Margins, Rect

__all__ = [
    "AnalysisSettings",
    "AnimationAnalysis",
    "GridSpec",
    "Margins",
    "Rect",
    "analyze_animation",
    "compute_layout",
]

__version__ = "1.5.0"
