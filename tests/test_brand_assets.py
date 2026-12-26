from __future__ import annotations

import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from urllib.request import urlopen


class BrandAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data_dir = tempfile.TemporaryDirectory()
        cls.local_app_data_patch = patch.dict(os.environ, {"LOCALAPPDATA": cls.data_dir.name})
        cls.local_app_data_patch.start()
        import main

        cls.main = main

    @classmethod
    def tearDownClass(cls) -> None:
        cls.local_app_data_patch.stop()
        cls.data_dir.cleanup()

    def test_assets_route_serves_the_vector_emblem(self) -> None:
        icon_path = Path(self.main.ICON_SVG)
        expected = icon_path.read_bytes()
        root = ET.fromstring(expected)
        namespace = "{http://www.w3.org/2000/svg}"
        self.assertEqual(root.tag, f"{namespace}svg")
        self.assertFalse(any(element.tag == f"{namespace}image" for element in root.iter()))
        expected_ico = (icon_path.parent / "vellum.ico").read_bytes()

        server = ThreadingHTTPServer(("127.0.0.1", 0), self.main.StudioHandler)
        thread = Thread(target=server.serve_forever, daemon=True)
        try:
            thread.start()
            with urlopen(f"http://127.0.0.1:{server.server_port}/assets/vellum-icon.svg") as response:
                self.assertEqual(response.headers.get_content_type(), "image/svg+xml")
                self.assertEqual(response.read(), expected)
            with urlopen(f"http://127.0.0.1:{server.server_port}/assets/vellum.ico") as response:
                self.assertEqual(response.headers.get_content_type(), "image/x-icon")
                self.assertEqual(response.read(), expected_ico)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()
