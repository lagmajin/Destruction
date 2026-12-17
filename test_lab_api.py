import json
import sys
import threading
import unittest
from http.server import HTTPServer
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from lab import Handler


class QuietHandler(Handler):
    def log_message(self, *args):
        pass


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), QuietHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def test_invalid_parameters(self):
        for path in ("/api/brittle?loading=unknown", "/api/fatigue?cycles=0",
                     "/api/structure?mode=unknown", "/api/sphere3d?level=9",
                     "/api/vessel3d?speed=nan", "/api/vessel3d?material=unknown"):
            with self.subTest(path=path):
                with self.assertRaises(HTTPError) as error:
                    urlopen(self.base + path, timeout=5)
                self.assertEqual(error.exception.code, 400)

    def test_fatigue_response(self):
        with urlopen(self.base + "/api/fatigue?cycles=1&fatigue=1", timeout=5) as response:
            self.assertIn("application/json", response.headers["Content-Type"])
            data = json.load(response)
        self.assertEqual(data["params"]["cycles"], 1)
        self.assertEqual(len(data["contacts"]), 1)

    def test_optional_3d_dependency(self):
        with patch.dict(sys.modules, {"mujoco": None}):
            for path in ("/api/sphere3d", "/api/vessel3d", "/api/sphere3d.glb"):
                with self.subTest(path=path):
                    with self.assertRaises(HTTPError) as error:
                        urlopen(self.base + path, timeout=5)
                    self.assertEqual(error.exception.code, 503)
