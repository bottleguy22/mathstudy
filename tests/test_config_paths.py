from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import paths
from core.config import AppConfig


class ConfigPathTests(unittest.TestCase):
    def test_frozen_resource_root_uses_pyinstaller_bundle_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(paths.sys, "frozen", True, create=True),
                patch.object(paths.sys, "_MEIPASS", temp_dir, create=True),
            ):
                self.assertEqual(paths.get_resource_root(), Path(temp_dir))

    def test_legacy_config_is_migrated_once(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            resources = root / "resources"
            resources.mkdir()
            legacy_path = resources / "config.json"
            legacy_path.write_text('{"provider": "gemini_web"}', encoding="utf-8")
            local_app_data = root / "local"

            with (
                patch.dict(os.environ, {"LOCALAPPDATA": str(local_app_data)}),
                patch.object(paths, "is_frozen", return_value=False),
                patch.object(paths, "get_resource_root", return_value=resources),
            ):
                config_path = paths.get_config_path()
                self.assertEqual(json.loads(config_path.read_text(encoding="utf-8"))["provider"], "gemini_web")

                legacy_path.write_text('{"provider": "ollama"}', encoding="utf-8")
                self.assertEqual(paths.get_config_path(), config_path)
                self.assertEqual(json.loads(config_path.read_text(encoding="utf-8"))["provider"], "gemini_web")

    def test_config_save_replaces_file_atomically_and_loads_pathlike(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.json"
            config = AppConfig(provider="chatgpt_web")
            config.save(config_path)

            loaded = AppConfig.load(config_path)
            self.assertEqual(loaded.provider, "web_account")
            self.assertEqual(loaded.get_provider_config()["service"], "chatgpt_web")
            self.assertEqual(list(Path(temp_dir).glob(".config.json.*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
