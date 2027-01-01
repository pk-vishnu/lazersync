"""Raw HID messages understood by the keyboard.

Keep this in step with audio/audio_protocol.h in the lazercore firmware.
"""

from dataclasses import dataclass

MAGIC = 0xA5
VERSION = 2

HELLO = 1
CONFIG = 2
FRAME = 3

PACKET_SIZE = 32
PARAM_COUNT = 8


@dataclass(frozen=True)
class Status:
    """The keyboard's answer to HELLO and CONFIG."""

    answers: int
    accepted: bool
    enabled: bool
    pattern_count: int


def _packet(message_type: int, payload: bytes = b"") -> bytes:
    return bytes([MAGIC, VERSION, message_type]) + payload.ljust(PACKET_SIZE - 3, b"\0")


def hello() -> bytes:
    return _packet(HELLO)


def config(pattern: int, brightness: int, colors: list[str], params: list[int]) -> bytes:
    """colors are the bass, mid and high colors as "#rrggbb"."""
    rgb = b"".join(bytes.fromhex(color.removeprefix("#")) for color in colors)
    return _packet(CONFIG, bytes([pattern, brightness]) + rgb + bytes(params).ljust(PARAM_COUNT, b"\0"))


def frame(levels: list[int], beat: int) -> bytes:
    return _packet(FRAME, bytes(levels) + bytes([beat]))


def parse_status(data: bytes) -> Status | None:
    """Returns None for messages that are not ours, such as replies to VIA."""
    if len(data) < 6 or data[0] != MAGIC or data[1] != VERSION:
        return None
    return Status(answers=data[2], accepted=bool(data[3]), enabled=bool(data[4]), pattern_count=data[5])
