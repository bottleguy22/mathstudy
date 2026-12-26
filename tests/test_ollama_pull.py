from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch


class OllamaPullTests(unittest.TestCase):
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

    def test_pull_tracks_stream_progress_and_fixed_model(self) -> None:
        main = self.main
        with main._OLLAMA_PULL_LOCK:
            main._OLLAMA_PULL_JOBS.clear()
        job, should_start = main._new_ollama_pull_job()
        self.assertTrue(should_start)
        updates = []
        update_job = main._update_ollama_pull_job

        def track_update(job_id: str, **values) -> None:
            updates.append(values.copy())
            update_job(job_id, **values)

        response = io.BytesIO(
            b'{"status":"downloading","completed":4,"total":8}\n'
            b'{"status":"success"}\n'
        )
        with (
            patch.object(main.urllib.request, "urlopen", return_value=response) as urlopen,
            patch.object(main, "_update_ollama_pull_job", side_effect=track_update),
        ):
            main._run_ollama_model_pull(job["job_id"])

        with main._OLLAMA_PULL_LOCK:
            result = dict(main._OLLAMA_PULL_JOBS[job["job_id"]])
            main._OLLAMA_PULL_JOBS.clear()
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["progress"], 100)
        self.assertTrue(any(update.get("progress") == 50 for update in updates))
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/pull")
        self.assertEqual(
            json.loads(request.data),
            {"name": "qwen2.5vl:7b", "stream": True},
        )


if __name__ == "__main__":
    unittest.main()
