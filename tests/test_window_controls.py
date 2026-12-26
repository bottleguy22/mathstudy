from __future__ import annotations

import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

import main


class WindowControlEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = main.ThreadingHTTPServer(("127.0.0.1", 0), main.StudioHandler)
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self) -> None:
        self.server.shutdown()
        self.server_thread.join(timeout=2)
        self.server.server_close()

    def test_window_action_dispatches_local_json_request(self) -> None:
        url = f"http://127.0.0.1:{self.server.server_address[1]}/api/window/minimize"
        request = Request(
            url,
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with patch.object(main, "_handle_window_action", return_value=True) as handle_action:
            with urlopen(request) as response:
                result = json.loads(response.read().decode("utf-8"))

        self.assertEqual(result, {"ok": True})
        handle_action.assert_called_once_with("minimize", self.server)

    def test_window_action_rejects_non_json_request(self) -> None:
        url = f"http://127.0.0.1:{self.server.server_address[1]}/api/window/close"
        request = Request(
            url,
            data=b"{}",
            headers={"Content-Type": "text/plain"},
            method="POST",
        )

        with patch.object(main, "_handle_window_action") as handle_action:
            with self.assertRaises(HTTPError) as error:
                urlopen(request)

        self.assertEqual(error.exception.code, 403)
        error.exception.close()
        handle_action.assert_not_called()


if __name__ == "__main__":
    unittest.main()
