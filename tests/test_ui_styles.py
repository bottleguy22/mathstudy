from __future__ import annotations

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


class UIStyleAndRepoTests(unittest.TestCase):
    def test_cfg_tabs_keep_rounded_corners(self) -> None:
        studio_css = (ROOT / "web" / "css" / "studio.css").read_text(encoding="utf-8")
        match = re.search(r"\.cfg-tab\s*\{([^}]*)\}", studio_css)
        self.assertIsNotNone(match, ".cfg-tab rule not found in studio.css")
        radius_match = re.search(r"border-radius\s*:\s*([^;]+);", match.group(1))
        self.assertIsNotNone(radius_match, ".cfg-tab must define border-radius")
        value = radius_match.group(1).strip()
        self.assertNotIn(value, {"0", "0px", "none"})

    def test_vellum_theme_does_not_square_cfg_tabs(self) -> None:
        theme_css = (ROOT / "web" / "css" / "vellum-theme.css").read_text(encoding="utf-8")
        for match in re.finditer(r"\.cfg-tab[^{]*\{([^}]*)\}", theme_css):
            radius_match = re.search(r"border-radius\s*:\s*([^;]+);", match.group(1))
            if radius_match:
                value = radius_match.group(1).strip().replace("!important", "").strip()
                self.assertNotIn(value, {"0", "0px", "none"})

    def test_config_json_is_gitignored(self) -> None:
        gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        cleaned = {line.strip() for line in gitignore}
        self.assertIn("config.json", cleaned)
        self.assertIn("/*.zip", cleaned)

    def test_config_example_is_valid_json(self) -> None:
        example_path = ROOT / "config.example.json"
        data = json.loads(example_path.read_text(encoding="utf-8"))
        self.assertIsInstance(data, dict)

    def test_core_web_assets_exist(self) -> None:
        required = [
            ROOT / "web" / "index.html",
            ROOT / "web" / "css" / "book.css",
            ROOT / "web" / "css" / "studio.css",
            ROOT / "web" / "css" / "vellum-theme.css",
            ROOT / "web" / "js" / "i18n.js",
            ROOT / "web" / "js" / "inkEngine.js",
            ROOT / "web" / "js" / "keyboardAndDoubts.js",
            ROOT / "web" / "js" / "providers.js",
            ROOT / "web" / "js" / "sessionStore.js",
            ROOT / "web" / "js" / "setupWizard.js",
            ROOT / "web" / "js" / "uiFeedback.js",
        ]
        for path in required:
            self.assertTrue(path.is_file(), f"Missing asset: {path}")


if __name__ == "__main__":
    unittest.main()
