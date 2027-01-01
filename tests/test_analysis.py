import unittest

import numpy as np

from lazersync.analysis import Analyzer

RATE = 48000
BLOCK = RATE // 60


def tone(hz: float, seconds: float, volume: float = 0.1) -> np.ndarray:
    return (volume * np.sin(2 * np.pi * hz * np.arange(int(RATE * seconds)) / RATE)).astype(np.float32)


def analyze(samples: np.ndarray, smoothing: int = 0) -> list:
    analyzer = Analyzer(RATE)
    blocks = [samples[i : i + BLOCK] for i in range(0, len(samples), BLOCK)]
    return [analyzer.process(block, sensitivity=100, smoothing=smoothing, beat_sensitivity=60) for block in blocks]


class AnalyzerTest(unittest.TestCase):
    def test_each_band_hears_its_own_tone(self):
        for band, hz in enumerate((80, 300, 700, 2000, 4500, 9000)):
            levels = analyze(tone(hz, 0.5))[-1].levels
            self.assertGreater(levels[band], 240, hz)
            self.assertEqual(levels.index(max(levels)), band, hz)

    def test_silence_is_dark(self):
        for result in analyze(np.zeros(RATE, np.float32)):
            self.assertEqual(result.levels, [0] * 6)
            self.assertEqual(result.beat, 0)

    def test_quiet_music_is_as_bright_as_loud_music(self):
        self.assertGreater(analyze(tone(300, 0.5, volume=0.002))[-1].levels[1], 240)

    def test_smoothing_makes_levels_fall_slowly(self):
        sound = np.concatenate([tone(300, 0.5), np.zeros(RATE // 5, np.float32)])
        self.assertEqual(analyze(sound, smoothing=0)[-1].levels[1], 0)
        self.assertGreater(analyze(sound, smoothing=90)[-1].levels[1], 20)

    def test_one_beat_per_kick(self):
        kicks = 8
        kick = tone(60, 0.5, 0.5) * np.exp(-12 * np.arange(RATE // 2) / RATE).astype(np.float32)
        beats = [r.beat for r in analyze(np.tile(kick, kicks)) if r.beat]
        self.assertEqual(len(beats), kicks)

    def test_steady_bass_is_one_beat(self):
        self.assertEqual(sum(r.beat > 0 for r in analyze(tone(60, 3))), 1)

    def test_other_sample_rates(self):
        for rate in (44100, 88200, 192000):
            result = Analyzer(rate).process(np.zeros(rate // 60, np.float32), 100, 60, 60)
            self.assertEqual(result.levels, [0] * 6)
