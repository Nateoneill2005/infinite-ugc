"""Prompt templates for AI ad generation."""

from .styles import STYLE_TEMPLATES, AdStyle
from .hooks import HOOK_TEMPLATES, HookType
from .verticals import VERTICAL_TEMPLATES, Vertical
from .trending_effects import TRENDING_EFFECT_TEMPLATES, TrendingEffect
from .brand_history import (
    BRAND_PRESETS,
    MASCOT_DESCRIPTIONS,
    PERIOD_SETTINGS,
    SCENE_TEMPLATES,
    STANDARD_EPISODE_SEQUENCE,
    VOICEOVER_SCRIPTS,
    BrandMascotType,
    HistoricalPeriod,
)

__all__ = [
    "STYLE_TEMPLATES",
    "AdStyle",
    "HOOK_TEMPLATES",
    "HookType",
    "VERTICAL_TEMPLATES",
    "Vertical",
    "TRENDING_EFFECT_TEMPLATES",
    "TrendingEffect",
    "BRAND_PRESETS",
    "MASCOT_DESCRIPTIONS",
    "PERIOD_SETTINGS",
    "SCENE_TEMPLATES",
    "STANDARD_EPISODE_SEQUENCE",
    "VOICEOVER_SCRIPTS",
    "BrandMascotType",
    "HistoricalPeriod",
]
