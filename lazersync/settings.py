"""Every setting, its limits, and where it is saved.

The web page builds its controls from this file. To add a pattern, add its
settings to PATTERNS in the same position as in the firmware's patterns.c.
"""

import json
import logging
import os
import re
import threading
from dataclasses import asdict, dataclass
from pathlib import Path

from . import protocol

log = logging.getLogger(__name__)

DEFAULT_PATH = Path.home() / ".lazersync.json"


@dataclass(frozen=True)
class Slider:
    key: str
    label: str
    default: int
    min: int = 0
    max: int = 255
    kind: str = "slider"

    def is_valid(self, value) -> bool:
        return type(value) is int and self.min <= value <= self.max


@dataclass(frozen=True)
class Choice:
    key: str
    label: str
    default: int
    options: tuple[tuple[int, str], ...]
    kind: str = "choice"

    def is_valid(self, value) -> bool:
        return type(value) is int and any(value == option for option, _ in self.options)


@dataclass(frozen=True)
class Color:
    key: str
    label: str
    default: str
    kind: str = "color"

    def is_valid(self, value) -> bool:
        return isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) is not None


@dataclass(frozen=True)
class Source:
    """An audio source name. Empty means the system's default output."""

    key: str
    label: str
    default: str = ""
    kind: str = "source"

    def is_valid(self, value) -> bool:
        return isinstance(value, str) and len(value) < 500


@dataclass(frozen=True)
class Pattern:
    """The settings are sent to the keyboard in this order, one byte each."""

    label: str
    settings: tuple[Slider | Choice, ...]


PATTERNS = (
    Pattern(
        "Ripple",
        (
            Slider("ripple.speed", "Speed", 100, min=10),
            Slider("ripple.lifetime", "Lifetime", 90, min=10),
            Slider("ripple.width", "Ring width", 18, min=5, max=100),
            Slider("ripple.mid_width", "Widen with mids", 60),
            Slider("ripple.sparkle", "Sparkle with highs", 120),
            Choice(
                "ripple.center",
                "Center key",
                55,
                ((55, "G"), (21, "Esc"), (8, "Home"), (79, "Space"), (62, "Enter"), (76, "Left Ctrl")),
            ),
        ),
    ),
    Pattern(
        "Spectrum bars",
        (
            Slider("spectrum.fall", "Fall speed", 60, min=5),
            Choice("spectrum.mirror", "Layout", 0, ((0, "Bass on the left"), (1, "Bass in the middle"))),
        ),
    ),
)

AUDIO = (
    Source("source", "Listen to"),
    Slider("sensitivity", "Sensitivity", 100, min=10, max=300),
    Slider("smoothing", "Smoothing", 60, max=95),
    Slider("beat_sensitivity", "Beat sensitivity", 60, min=1, max=100),
)

LOOK = (
    Choice("pattern", "Pattern", 0, tuple((i, pattern.label) for i, pattern in enumerate(PATTERNS))),
    Slider("brightness", "Brightness", 150, max=200),
    Color("color_bass", "Bass", "#ff003c"),
    Color("color_mid", "Mids", "#7800ff"),
    Color("color_high", "Highs", "#00c8ff"),
)

ALL = {s.key: s for s in (*AUDIO, *LOOK, *(s for pattern in PATTERNS for s in pattern.settings))}


def schema() -> dict:
    """Describes every setting to the web page."""
    return {
        "audio": [asdict(s) for s in AUDIO],
        "look": [asdict(s) for s in LOOK],
        "patterns": [asdict(pattern) for pattern in PATTERNS],
    }


class Settings:
    """Current values, shared between the web page and the engine."""

    def __init__(self, path: Path | None = DEFAULT_PATH):
        """Nothing is loaded or saved if path is None."""
        self._path = path
        self._lock = threading.Lock()
        self._values = {key: setting.default for key, setting in ALL.items()}
        self._values.update(self._load())

    def _load(self) -> dict:
        if self._path is None or not self._path.exists():
            return {}
        try:
            saved = json.loads(self._path.read_text("utf-8"))
            return {key: value for key, value in saved.items() if key in ALL and ALL[key].is_valid(value)}
        except (OSError, ValueError, AttributeError) as error:
            log.warning("Ignoring unreadable settings in %s: %s", self._path, error)
            return {}

    def _save(self) -> None:
        if self._path is None:
            return
        temporary = self._path.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps(self._values, indent=2), "utf-8")
            os.replace(temporary, self._path)
        except OSError as error:
            log.warning("Could not save settings: %s", error)

    def values(self) -> dict:
        with self._lock:
            return dict(self._values)

    def update(self, changes: dict) -> None:
        """Raises ValueError, and changes nothing, if any value is not allowed."""
        for key, value in changes.items():
            if key not in ALL or not ALL[key].is_valid(value):
                raise ValueError(f"Invalid value for {key}")
        with self._lock:
            self._values.update(changes)
            self._save()

    def reset_look(self) -> None:
        """Puts everything except the audio settings back to default."""
        audio_keys = {setting.key for setting in AUDIO}
        self.update({key: setting.default for key, setting in ALL.items() if key not in audio_keys})


def config_packet(values: dict) -> bytes:
    """The keyboard's CONFIG message for these values."""
    return protocol.config(
        pattern=values["pattern"],
        brightness=values["brightness"],
        colors=[values["color_bass"], values["color_mid"], values["color_high"]],
        params=[values[setting.key] for setting in PATTERNS[values["pattern"]].settings],
    )
