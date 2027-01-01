"""Moves sound from the audio source to the keyboard, in its own thread."""

import logging
import threading
import time

import numpy as np

from . import protocol
from .analysis import BANDS_HZ, Analyzer
from .audio import AudioError, AudioInput
from .keyboard import Keyboard
from .settings import Settings, config_packet

log = logging.getLogger(__name__)

AUDIO_RETRY_SECONDS = 2.0
IDLE_SECONDS = 0.1


class Engine:
    def __init__(self, settings: Settings, audio_class=AudioInput, keyboard: Keyboard | None = None):
        self._settings = settings
        self._audio_class = audio_class
        self._keyboard = keyboard or Keyboard()
        self._audio = None
        self._analyzer: Analyzer | None = None
        self._source = ""
        self._next_open = 0.0
        self._beats = 0
        self._beat_strength = 0
        self._sources = []
        self._reopen = threading.Event()
        self._stop = threading.Event()
        self._status_lock = threading.Lock()
        self._status = {}
        self._publish([0] * len(BANDS_HZ), "")
        self._thread = threading.Thread(target=self._run, name="engine", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=3)

    def refresh_audio(self) -> None:
        """Opens the audio source again, which also finds newly connected devices."""
        self._reopen.set()

    def status(self) -> dict:
        """What the web page shows live."""
        with self._status_lock:
            return dict(self._status)

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                self._step()
        except Exception:
            log.exception("The engine stopped")
            self._publish([0] * len(BANDS_HZ), "Lazersync hit an error. Check the terminal and restart it.")
        finally:
            self._close_audio()
            self._keyboard.close()

    def _step(self) -> None:
        values = self._settings.values()
        levels, beat, error = [0] * len(BANDS_HZ), 0, ""
        try:
            samples = self._read_audio(values["source"])
            if samples is None:
                error = self._status["audio_error"]
                time.sleep(IDLE_SECONDS)
            else:
                result = self._analyzer.process(
                    samples, values["sensitivity"], values["smoothing"], values["beat_sensitivity"]
                )
                levels, beat = result.levels, result.beat
        except AudioError as problem:
            error = str(problem)
            log.warning(error)
            self._close_audio()
            self._next_open = time.monotonic() + AUDIO_RETRY_SECONDS

        self._keyboard.update(config_packet(values), protocol.frame(levels, beat))
        if beat:
            self._beats += 1
            self._beat_strength = beat
        self._publish(levels, error)

    def _read_audio(self, source: str) -> np.ndarray | None:
        """Opens the source first if needed. Returns None while waiting to try again."""
        if self._reopen.is_set() or source != self._source:
            self._reopen.clear()
            self._close_audio()
            self._next_open = 0.0
        if self._audio is None:
            if time.monotonic() < self._next_open:
                return None
            self._source = source
            self._audio = self._audio_class(source)
            self._sources = self._audio.sources
            self._analyzer = Analyzer(self._audio.sample_rate)
        return self._audio.read()

    def _close_audio(self) -> None:
        if self._audio is not None:
            self._audio.close()
        self._audio = None

    def _publish(self, levels: list[int], audio_error: str) -> None:
        status = {
            "keyboard": self._keyboard.state,
            "levels": levels,
            "beats": self._beats,
            "beat_strength": self._beat_strength,
            "listening_to": self._audio.name if self._audio else "",
            "audio_error": audio_error,
            "sources": [{"name": s.name, "label": s.label, "is_output": s.is_output} for s in self._sources],
        }
        with self._status_lock:
            self._status = status
