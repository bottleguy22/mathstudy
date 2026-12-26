from __future__ import annotations

import asyncio
import unittest

import httpx

from ai_router import AIRouter


class DelayedStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        await asyncio.sleep(0.2)
        yield b'data: {"choices":[{"delta":{"content":"late"}}]}\n\n'

    async def aclose(self) -> None:
        return None


class AIRouterTests(unittest.TestCase):
    def _openai_provider(self) -> dict[str, object]:
        return {
            "id": "test-openai",
            "kind": "openai",
            "model": "test-model",
            "api_key": "test-key",
            "enabled": True,
        }

    def test_streamed_response_returns_provider_and_text(self) -> None:
        stream = (
            b'data: {"choices":[{"delta":{"content":"A"}}]}\n\n'
            b'data: {"choices":[{"delta":{"content":" answer"}}]}\n\n'
            b"data: [DONE]\n\n"
        )
        transport = httpx.MockTransport(
            lambda request: httpx.Response(200, content=stream)
        )
        router = AIRouter(transport=transport)

        result = router.generate(
            [self._openai_provider()],
            prompt="Explain this",
            first_token_timeout=1,
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["text"], "A answer")
        self.assertEqual(result["used_provider"], "test-openai")
        self.assertNotIn("api_key", router.get_pool_status([self._openai_provider()])[0])

    def test_first_text_timeout_uses_web_fallback(self) -> None:
        transport = httpx.MockTransport(
            lambda request: httpx.Response(200, stream=DelayedStream())
        )
        router = AIRouter(transport=transport)
        providers = [
            self._openai_provider(),
            {"id": "web", "kind": "web_bridge", "target": "chatgpt", "enabled": True},
        ]

        result = router.generate(
            providers,
            prompt="Explain this",
            first_token_timeout=0.1,
        )

        self.assertTrue(result["fallback_web_bridge"])
        self.assertEqual(result["attempts"][0]["reason"], "timeout")
        self.assertIn("chatgpt", result["web_targets"])

    def test_failover_uses_next_provider_after_rate_limit(self) -> None:
        calls = 0
        answer = b'data: {"choices":[{"delta":{"content":"ready"}}]}\n\n'

        def rate_limit_then_answer(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(429, text="rate limit")
            return httpx.Response(200, content=answer)

        second_provider = {
            **self._openai_provider(),
            "id": "backup-openai",
        }
        router = AIRouter(transport=httpx.MockTransport(rate_limit_then_answer))

        result = router.generate(
            [self._openai_provider(), second_provider],
            prompt="Explain this",
            first_token_timeout=1,
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["text"], "ready")
        self.assertEqual(result["used_provider"], "backup-openai")
        self.assertEqual(len(result["attempts"]), 2)

    def test_failed_provider_cooldown_skips_the_next_request(self) -> None:
        calls = 0

        def rate_limited_response(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(429, text="rate limit")

        router = AIRouter(transport=httpx.MockTransport(rate_limited_response))
        providers = [
            self._openai_provider(),
            {"id": "web", "kind": "web_bridge", "target": "gemini", "enabled": True},
        ]

        first = router.generate(providers, prompt="First", first_token_timeout=1)
        second = router.generate(providers, prompt="Second", first_token_timeout=1)

        self.assertTrue(first["fallback_web_bridge"])
        self.assertTrue(second["fallback_web_bridge"])
        self.assertEqual(calls, 1)
        self.assertEqual(second["attempts"][0]["state"], "cooldown")


if __name__ == "__main__":
    unittest.main()
