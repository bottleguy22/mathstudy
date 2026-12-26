from __future__ import annotations

import unittest

from core.llm_service import build_web_prompt, normalize_language


class LanguagePromptTests(unittest.TestCase):
    def test_language_normalization_preserves_legacy_default(self) -> None:
        self.assertEqual(normalize_language(None), "pt-BR")
        self.assertEqual(normalize_language("pt-PT"), "pt-BR")
        self.assertEqual(normalize_language("en-US"), "en")
        self.assertEqual(normalize_language("fr"), "en")

    def test_every_study_prompt_uses_the_selected_response_language(self) -> None:
        for action in ("explain", "formalize", "lean", "followup"):
            with self.subTest(action=action):
                prompt = build_web_prompt(action, question="Why?", language="en")
                self.assertIn("Respond in English.", prompt)
                self.assertNotIn("Responda em português do Brasil.", prompt)

    def test_prompts_default_to_brazilian_portuguese(self) -> None:
        prompt = build_web_prompt("explain")
        self.assertIn("Responda em português do Brasil.", prompt)


if __name__ == "__main__":
    unittest.main()
