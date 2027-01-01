import unittest
from unittest import mock

from lazersync import protocol
from lazersync.keyboard import HELLO_SECONDS, REPLY_TIMEOUT, RETRY_SECONDS, USAGE, USAGE_PAGE, Keyboard

CONFIG = protocol.config(0, 150, ["#010203", "#040506", "#070809"], [1, 2])
FRAME = protocol.frame([1, 2, 3, 4, 5, 6], 7)


class FakeDevice:
    def __init__(self):
        self.sent = []
        self.replies = []
        self.enabled = True
        self.answers = True
        self.broken = False

    def open_path(self, path): ...
    def set_nonblocking(self, value): ...
    def close(self): ...

    def write(self, data):
        if self.broken:
            raise OSError("unplugged")
        self.sent.append(data[1:])
        if self.answers and data[3] in (protocol.HELLO, protocol.CONFIG):
            self.replies.append([0x01] + [0] * 31)  # VIA's replies arrive here too
            self.replies.append([*data[1:4], 1, self.enabled, 2] + [0] * 26)
        return len(data)

    def read(self, size):
        return self.replies.pop(0) if self.replies else []

    def count(self, message_type):
        return sum(packet[2] == message_type for packet in self.sent)


class KeyboardTest(unittest.TestCase):
    def setUp(self):
        self.device = FakeDevice()
        self.now = 100.0
        self.interfaces = [{"usage_page": 1, "usage": 6, "path": b"keys"}]
        self.interfaces.append({"usage_page": USAGE_PAGE, "usage": USAGE, "path": b"raw"})
        for target, fake in (
            ("hid.enumerate", lambda *ids: self.interfaces),
            ("hid.device", lambda: self.device),
            ("time.monotonic", lambda: self.now),
        ):
            patch = mock.patch(f"lazersync.keyboard.{target}", fake)
            patch.start()
            self.addCleanup(patch.stop)
        self.keyboard = Keyboard()

    def run_frames(self, count, config=CONFIG):
        for _ in range(count):
            self.keyboard.update(config, FRAME)
            if self.keyboard._search:
                self.keyboard._search.join()
            self.now += 0.016

    def test_packets(self):
        self.assertEqual(CONFIG[:16], bytes([0xA5, 2, 2, 0, 150, 1, 2, 3, 4, 5, 6, 7, 8, 9, 1, 2]))
        self.assertEqual(FRAME[:10], bytes([0xA5, 2, 3, 1, 2, 3, 4, 5, 6, 7]))
        self.assertEqual({len(CONFIG), len(FRAME), len(protocol.hello())}, {32})

    def test_sends_config_once_then_frames(self):
        self.run_frames(10)
        self.assertEqual(self.keyboard.state, "on")
        self.assertEqual(self.device.count(protocol.CONFIG), 1)
        self.assertGreater(self.device.count(protocol.FRAME), 5)

        self.run_frames(3, protocol.config(1, 10, ["#000000"] * 3, []))
        self.assertEqual(self.device.count(protocol.CONFIG), 2)

    def test_sends_no_frames_while_off(self):
        self.device.enabled = False
        self.run_frames(10)
        self.assertEqual(self.keyboard.state, "off")
        self.assertEqual(self.device.count(protocol.FRAME), 0)

        self.device.enabled = True  # Switched on with the key
        self.now += HELLO_SECONDS
        self.run_frames(3)
        self.assertEqual(self.keyboard.state, "on")

    def test_old_firmware(self):
        self.device.answers = False
        self.run_frames(5)
        self.assertEqual(self.keyboard.state, "connecting")
        self.now += REPLY_TIMEOUT
        self.run_frames(1)
        self.assertEqual(self.keyboard.state, "old_firmware")

    def test_replug_sends_config_again(self):
        self.run_frames(5)
        self.device.broken = True
        self.interfaces, plugged_in = [], self.interfaces
        self.run_frames(5)
        self.assertEqual(self.keyboard.state, "disconnected")

        self.interfaces, self.device = plugged_in, FakeDevice()
        self.now += RETRY_SECONDS
        self.run_frames(5)
        self.assertEqual(self.keyboard.state, "on")
        self.assertEqual(self.device.count(protocol.CONFIG), 1)
