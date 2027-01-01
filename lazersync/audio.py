"""Captures what the PC is playing, or a microphone or line input."""

import logging
import queue
import sys
import time
from dataclasses import dataclass

import numpy as np

if sys.platform == "win32":
    import pyaudiowpatch as pyaudio  # PyAudio that can also record outputs
else:
    import pyaudio

log = logging.getLogger(__name__)

BLOCKS_PER_SECOND = 60
MAX_WAITING_BLOCKS = 30
LOOPBACK_SUFFIX = " [Loopback]"


class AudioError(Exception):
    """The audio source could not be opened, or went away."""


@dataclass(frozen=True)
class AudioSource:
    name: str
    label: str
    is_output: bool


class AudioInput:
    """An open audio source. Use it from one thread only.

    The system's device list is read when this is created, so open a new one to
    notice devices that were plugged in later.
    """

    def __init__(self, name: str = ""):
        """Opens the named source, or the system's default output if empty."""
        self._blocks: queue.Queue[np.ndarray] = queue.Queue(MAX_WAITING_BLOCKS)
        self._stream = None
        self._pyaudio = pyaudio.PyAudio()
        try:
            devices = self._find_devices()
            self.sources = [_describe(device) for device in devices]
            device = self._choose(devices, name)
            self.name = _describe(device).label
            self.sample_rate = int(device["defaultSampleRate"])
            self._channels = device["maxInputChannels"]
            self._stream = self._pyaudio.open(
                format=pyaudio.paFloat32,
                channels=self._channels,
                rate=self.sample_rate,
                input=True,
                input_device_index=device["index"],
                frames_per_buffer=self.sample_rate // BLOCKS_PER_SECOND,
                stream_callback=self._on_audio,
            )
        except (OSError, LookupError) as error:
            self.close()
            raise AudioError(f"Could not open the audio source: {error}") from error
        except AudioError:
            self.close()
            raise

    def _find_devices(self) -> list[dict]:
        api = pyaudio.paWASAPI if sys.platform == "win32" else None
        host = self._pyaudio.get_host_api_info_by_type(api) if api else self._pyaudio.get_default_host_api_info()
        devices = [self._pyaudio.get_device_info_by_index(i) for i in range(self._pyaudio.get_device_count())]
        return [d for d in devices if d["hostApi"] == host["index"] and d["maxInputChannels"] > 0]

    def _choose(self, devices: list[dict], name: str) -> dict:
        if not name:
            if sys.platform == "win32":
                return self._pyaudio.get_default_wasapi_loopback()
            return self._pyaudio.get_default_input_device_info()
        for device in devices:
            if device["name"] == name:
                return device
        raise AudioError(f"{name.removesuffix(LOOPBACK_SUFFIX)} is not connected")

    def _on_audio(self, data, frame_count, time_info, status):
        samples = np.frombuffer(data, np.float32).reshape(-1, self._channels).mean(axis=1)
        try:
            self._blocks.put_nowait(samples)
        except queue.Full:
            pass  # The reader is stuck, so old sound no longer matters
        return None, pyaudio.paContinue

    def read(self) -> np.ndarray:
        """Waits for new mono audio, and returns all of it. Returns silence if nothing arrives."""
        try:
            blocks = [self._blocks.get(timeout=0.1)]
        except queue.Empty:
            if not self._stream.is_active():
                raise AudioError("The audio source stopped") from None
            return np.zeros(self.sample_rate // 10, np.float32)
        while not self._blocks.empty():
            blocks.append(self._blocks.get_nowait())
        return np.concatenate(blocks)

    def close(self) -> None:
        if self._stream is not None:
            self._stream.close()
        self._pyaudio.terminate()


class FakeAudioInput:
    """A drum beat with a slow melody, for trying things out without sound."""

    sources: list[AudioSource] = []
    name = "Test sound"
    sample_rate = 48000

    def __init__(self, name: str = ""):
        self._position = 0

    def read(self) -> np.ndarray:
        size = self.sample_rate // BLOCKS_PER_SECOND
        time.sleep(1 / BLOCKS_PER_SECOND)
        t = (self._position + np.arange(size)) / self.sample_rate
        self._position += size
        kick = np.sin(2 * np.pi * 60 * t) * np.exp(-12 * (t % 0.5))
        melody = np.sin(2 * np.pi * 800 * t) * (1 + np.sin(t)) / 2
        hiss = np.sin(2 * np.pi * 7000 * t) * np.exp(-25 * (t % 0.25))
        return (0.5 * kick + 0.1 * melody + 0.05 * hiss).astype(np.float32)

    def close(self) -> None:
        pass


def _describe(device: dict) -> AudioSource:
    name = device["name"]
    return AudioSource(name, name.removesuffix(LOOPBACK_SUFFIX), bool(device.get("isLoopbackDevice")))
