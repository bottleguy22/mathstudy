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
    def test_legacy_app_data_is_copied_without_overwriting_vellum_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            local_app_data = Path(temp_dir) / "local"
            legacy_dir = local_app_data / "MathStudyStudio"
            legacy_profile_dir = local_app_data / "MathStudyStudio_AppProfile"
            vellum_dir = local_app_data / "Vellum"
            legacy_dir.mkdir(parents=True)
            legacy_profile_dir.mkdir()
            vellum_dir.mkdir(parents=True)
            (legacy_dir / "config.json").write_text('{"provider": "ollama"}', encoding="utf-8")
            (legacy_dir / "app.log").write_text("legacy", encoding="utf-8")
            (legacy_profile_dir / "Preferences").write_text("profile", encoding="utf-8")
            (vellum_dir / "config.json").write_text('{"provider": "gemini_web"}', encoding="utf-8")

            with patch.dict(os.environ, {"LOCALAPPDATA": str(local_app_data)}):
                data_dir = paths.get_user_data_dir()

            self.assertEqual(data_dir, vellum_dir)
            self.assertEqual(
                json.loads((vellum_dir / "config.json").read_text(encoding="utf-8"))["provider"],
                "gemini_web",
            )
            self.assertEqual((vellum_dir / "app.log").read_text(encoding="utf-8"), "legacy")
            self.assertEqual((vellum_dir / "AppProfile" / "Preferences").read_text(encoding="utf-8"), "profile")
            (legacy_dir / "app.log").write_text("changed later", encoding="utf-8")
            paths.get_user_data_dir()
            self.assertEqual((vellum_dir / "app.log").read_text(encoding="utf-8"), "legacy")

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

    def test_ai_pool_config_and_unknown_keys_survive_round_trip(self) -> None:
        config = AppConfig.from_dict({
            "provider": "ai_pool",
            "ai_pool": {
                "enabled": True,
                "timeout_sec": 8,
                "strategy": "round_robin",
                "providers": [{
                    "id": "custom-gemini",
                    "label": "Custom Gemini",
                    "kind": "gemini",
                    "model": "gemini-custom-model",
                    "api_key": "",
                    "enabled": True,
                }],
            },
            "future_option": {"preserved": True},
        })

        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.json"
            config.save(config_path)
            data = AppConfig.load(config_path).to_dict()

        self.assertEqual(data["provider"], "ai_pool")
        self.assertEqual(data["ai_pool"]["timeout_sec"], 8)
        self.assertEqual(data["ai_pool"]["strategy"], "round_robin")
        self.assertEqual(data["ai_pool"]["providers"][0]["model"], "gemini-custom-model")
        self.assertEqual(data["future_option"], {"preserved": True})


if __name__ == "__main__":
    unittest.main()
