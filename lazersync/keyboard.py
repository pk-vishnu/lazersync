"""The connection to the keyboard."""

import logging
import sys
import threading
import time

from . import protocol

if sys.platform == "linux":
    import hidraw as hid  # The default there, libusb, does not report the usage page we search for
else:
    import hid

log = logging.getLogger(__name__)

# Royal Kludge R75
VENDOR_ID = 0x342D
PRODUCT_ID = 0xE484

# QMK's raw HID interface
USAGE_PAGE = 0xFF60
USAGE = 0x61

RETRY_SECONDS = 1.0
HELLO_SECONDS = 1.0
REPLY_TIMEOUT = 3.0


class Keyboard:
    """Connects by itself, and reconnects when the keyboard is plugged back in."""

    def __init__(self):
        self._device = None
        self._status: protocol.Status | None = None
        self._config = b""
        self._search: threading.Thread | None = None
        self._found_path: bytes | None = None
        self._next_search = 0.0
        self._next_hello = 0.0
        self._last_reply = 0.0

    @property
    def state(self) -> str:
        if self._device is None:
            return "disconnected"
        if self._status is None:
            waiting = time.monotonic() - self._last_reply < REPLY_TIMEOUT
            return "connecting" if waiting else "old_firmware"
        return "on" if self._status.enabled else "off"

    def update(self, config: bytes, frame: bytes) -> None:
        """Sends the frame, and the config if it changed. Call this for every frame."""
        now = time.monotonic()
        if self._device is None and not self._connect(now):
            return
        try:
            self._read_replies(now)
            if now >= self._next_hello:
                self._next_hello = now + HELLO_SECONDS
                self._send(protocol.hello())
            if self._status is None:
                return
            if config != self._config:
                self._send(config)
                self._config = config
            if self._status.enabled:
                self._send(frame)
        except (OSError, ValueError) as error:
            log.info("Keyboard disconnected: %s", error)
            self.close()

    def _connect(self, now: float) -> bool:
        path, self._found_path = self._found_path, None
        if path is None:
            self._start_search(now)
            return False
        device = hid.device()
        try:
            device.open_path(path)
            device.set_nonblocking(True)
        except OSError as error:
            log.warning("Could not open the keyboard: %s", error)
            return False
        self._device = device
        self._status = None
        self._config = b""
        self._next_hello = now
        self._last_reply = now
        return True

    def _start_search(self, now: float) -> None:
        """Searches in the background, because one slow USB device can hold it up for seconds."""
        if now < self._next_search or (self._search and self._search.is_alive()):
            return
        self._next_search = now + RETRY_SECONDS
        self._search = threading.Thread(target=self._find, name="keyboard search", daemon=True)
        self._search.start()

    def _find(self) -> None:
        for info in hid.enumerate(VENDOR_ID, PRODUCT_ID):
            if info["usage_page"] == USAGE_PAGE and info["usage"] == USAGE:
                self._found_path = info["path"]

    def _send(self, packet: bytes) -> None:
        # The first byte is the report ID, which QMK does not use
        if self._device.write(b"\0" + packet) < 0:
            raise OSError("write failed")

    def _read_replies(self, now: float) -> None:
        while data := self._device.read(protocol.PACKET_SIZE):
            status = protocol.parse_status(bytes(data))
            if status is None:
                continue
            self._status = status
            self._last_reply = now
            if not status.accepted:
                log.warning("The keyboard does not know this pattern. Update its firmware.")
        if now - self._last_reply > REPLY_TIMEOUT:
            self._status = None

    def close(self) -> None:
        if self._device is not None:
            self._device.close()
        self._device = None
        self._status = None
