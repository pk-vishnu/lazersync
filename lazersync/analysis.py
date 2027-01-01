"""Turns sound into six band levels and beats."""

from collections import deque
from dataclasses import dataclass

import numpy as np

BANDS_HZ = ((20, 150), (150, 500), (500, 1000), (1000, 3000), (3000, 6000), (6000, 12000))

WINDOW_SECONDS = 0.043  # Long enough to tell bass notes apart, short enough to feel instant
PEAK_HALF_LIFE = 5.0  # Seconds for the auto gain to adapt to quieter music
SILENCE = 1e-5  # Anything quieter is treated as silence
QUIET_BAND = 0.1  # Stops the auto gain from blowing up a band that is barely there
BEAT_GAP = 0.18  # Shortest time between two beats, in seconds
BEAT_RISE_BLOCKS = 4  # A beat's rise is measured over this many blocks


@dataclass(frozen=True)
class Analysis:
    levels: list[int]  # 0-255 for each band
    beat: int  # 0-255, 0 if no beat started


class Analyzer:
    def __init__(self, sample_rate: int):
        size = 2 ** round(np.log2(sample_rate * WINDOW_SECONDS))
        frequencies = np.fft.rfftfreq(size, 1 / sample_rate)
        self._rate = sample_rate
        self._samples = np.zeros(size, np.float32)
        self._window = np.hanning(size)
        self._bands = [(frequencies >= low) & (frequencies < high) for low, high in BANDS_HZ]
        self._peaks = np.full(len(BANDS_HZ), SILENCE)
        self._levels = np.zeros(len(BANDS_HZ))
        self._bass_history = deque([0.0] * BEAT_RISE_BLOCKS, BEAT_RISE_BLOCKS)
        self._since_beat = BEAT_GAP

    def process(self, block: np.ndarray, sensitivity: int, smoothing: int, beat_sensitivity: int) -> Analysis:
        """block is new mono audio. The other values come from the settings."""
        seconds = len(block) / self._rate
        self._samples = np.concatenate([self._samples, block])[-len(self._samples) :]

        loudness = self._normalize(self._band_loudness(), seconds)
        beat = self._find_beat(loudness[0], seconds, beat_sensitivity)

        # Jump up at once, but fall slowly
        target = np.minimum(loudness * sensitivity / 100, 1)
        fall = (smoothing / 100) ** (seconds * 60)
        self._levels = np.maximum(target, self._levels * fall)
        return Analysis([int(level * 255) for level in self._levels], beat)

    def _band_loudness(self) -> np.ndarray:
        spectrum = np.abs(np.fft.rfft(self._samples * self._window)) / len(self._samples)
        return np.array([np.sqrt(np.sum(spectrum[band] ** 2)) for band in self._bands])

    def _normalize(self, loudness: np.ndarray, seconds: float) -> np.ndarray:
        """Auto gain: scales each band to its own recent peak."""
        self._peaks = np.maximum(loudness, self._peaks * 0.5 ** (seconds / PEAK_HALF_LIFE))
        reference = np.maximum(self._peaks, max(self._peaks.max() * QUIET_BAND, SILENCE))
        return np.where(loudness > SILENCE, loudness / reference, 0)

    def _find_beat(self, bass: float, seconds: float, beat_sensitivity: int) -> int:
        """A beat is a sudden rise in bass."""
        rise = bass - min(self._bass_history)
        self._bass_history.append(bass)
        self._since_beat += seconds
        if self._since_beat < BEAT_GAP or rise < 1 - beat_sensitivity / 101:
            return 0
        self._since_beat = 0.0
        return max(1, int(bass * 255))
