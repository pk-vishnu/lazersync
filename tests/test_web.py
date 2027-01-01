import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from lazersync import __version__, protocol
from lazersync.settings import ALL, PATTERNS, Settings, config_packet
from lazersync.web import WebServer


class FakeEngine:
    refreshed = False

    def status(self):
        return {"levels": [0] * 6}

    def refresh_audio(self):
        self.refreshed = True


class SettingsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "settings.json"

    def test_defaults_are_valid_and_fit_in_a_packet(self):
        for key, setting in ALL.items():
            self.assertTrue(setting.is_valid(setting.default), key)
        for number, pattern in enumerate(PATTERNS):
            self.assertLessEqual(len(pattern.settings), protocol.PARAM_COUNT)
            packet = config_packet({**Settings(None).values(), "pattern": number})
            self.assertEqual(len(packet), protocol.PACKET_SIZE)

    def test_saved_and_loaded(self):
        Settings(self.path).update({"ripple.speed": 42})
        self.assertEqual(Settings(self.path).values()["ripple.speed"], 42)

    def test_bad_files_are_ignored(self):
        for content in ("not json", "[]", '{"ripple.speed": 9999, "unknown": 1, "brightness": "x"}'):
            self.path.write_text(content)
            self.assertEqual(Settings(self.path).values(), Settings(None).values())

    def test_bad_update_changes_nothing(self):
        settings = Settings(None)
        for bad in ({"brightness": 10, "nope": 1}, {"brightness": True}, {"color_bass": "red"}, {"brightness": 201}):
            with self.assertRaises(ValueError):
                settings.update(bad)
        self.assertEqual(settings.values(), Settings(None).values())


class WebTest(unittest.TestCase):
    def setUp(self):
        self.engine = FakeEngine()
        self.server = WebServer(0, Settings(None), self.engine)
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(connection.close)
        headers = {name.replace("_", "-"): value for name, value in headers.items()}
        if body is not None:
            headers.setdefault("Content-Type", "application/json")
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        return response.status, response.read()

    def test_page_and_api(self):
        self.assertIn(b"<title>Lazersync", self.request("GET", "/")[1])
        self.assertEqual(json.loads(self.request("GET", "/api/settings")[1])["version"], __version__)
        self.assertIn(b"startPreview", self.request("GET", "/preview.js")[1])
        self.assertEqual(self.request("GET", "/api/status")[0], 200)
        self.assertEqual(self.request("GET", "/../settings.py")[0], 404)

        status, body = self.request("POST", "/api/settings", '{"brightness": 20}')
        self.assertEqual((status, json.loads(body)["brightness"]), (200, 20))
        self.request("POST", "/api/reset", "{}")
        self.assertEqual(self.server.settings.values()["brightness"], 150)
        self.request("POST", "/api/refresh-audio", "{}")
        self.assertTrue(self.engine.refreshed)

    def test_bad_requests(self):
        for body in ("[]", "{", '{"brightness": 999}'):
            self.assertEqual(self.request("POST", "/api/settings", body)[0], 400)

    def test_other_websites_are_refused(self):
        body = '{"brightness": 20}'
        self.assertEqual(self.request("POST", "/api/settings", body, Origin="http://evil.example")[0], 403)
        self.assertEqual(self.request("GET", "/api/status", Host="evil.example")[0], 403)
        self.assertEqual(self.request("POST", "/api/settings", body, Content_Type="text/plain")[0], 400)
        self.assertEqual(self.server.settings.values()["brightness"], 150)
