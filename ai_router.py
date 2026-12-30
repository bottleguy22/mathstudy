"""Automatic AI-provider failover for Vellum."""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from core.url_safety import UnsafeBaseUrl, validate_base_url

DEFAULT_FIRST_TOKEN_TIMEOUT = 8.0
COOLDOWN_BUSY_SEC = 60.0       # Erro 503, 529, rede ou demorou > 8s
COOLDOWN_QUOTA_SEC = 900.0     # Erro 429 (cota), 402 (sem crédito), 401/403 (chave)

OPENAI_COMPAT_ENDPOINTS = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "openai_api": "https://api.openai.com/v1/chat/completions",
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "cerebras": "https://api.cerebras.ai/v1/chat/completions",
    "github": "https://models.inference.ai.azure.com/chat/completions",
    "github_models": "https://models.inference.ai.azure.com/chat/completions",
    "mistral": "https://api.mistral.ai/v1/chat/completions",
    "lmstudio": "http://127.0.0.1:1234/v1/chat/completions",
    "local_openai": "http://127.0.0.1:8080/v1/chat/completions",
}

WEB_TARGETS = ("chatgpt", "gemini", "claude")
EventParser = Callable[[str], tuple[str, bool]]


class ProviderError(Exception):
    def __init__(self, message: str, reason: str = "busy"):
        super().__init__(message)
        self.reason = reason


class AIRouter:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None):
        self._lock = threading.Lock()
        self._cooldowns: dict[str, dict[str, Any]] = {}
        self._round_robin_offset = 0
        self._transport = transport

    @staticmethod
    def _provider_id(provider: dict[str, Any]) -> str:
        kind = str(provider.get("kind") or "provider")
        model = str(provider.get("model") or "")
        return str(provider.get("id") or f"{kind}:{model}")

    @staticmethod
    def _provider_label(provider: dict[str, Any]) -> str:
        label = provider.get("label") or provider.get("model") or provider.get("kind") or "AI"
        return str(label).replace("\r", " ").replace("\n", " ")[:100]

    @staticmethod
    def _is_loopback_url(value: str) -> bool:
        try:
            host = (urlsplit(value).hostname or "").lower()
        except ValueError:
            return False
        return host in {"127.0.0.1", "localhost", "::1"}

    @classmethod
    def _needs_api_key(cls, provider: dict[str, Any]) -> bool:
        kind = str(provider.get("kind") or "").lower()
        if kind in {"ollama", "lmstudio", "local_openai", "web_bridge"}:
            return False
        if kind in {"openai_compat", "openai-compatible"}:
            endpoint = str(provider.get("base_url") or "")
            return not cls._is_loopback_url(endpoint)
        return kind != "web_bridge"

    @classmethod
    def _is_configured(cls, provider: dict[str, Any]) -> bool:
        kind = str(provider.get("kind") or "").lower()
        if kind == "web_bridge":
            return True
        if kind in {"ollama", "lmstudio", "local_openai"}:
            return True
        if kind in {"openai_compat", "openai-compatible"}:
            return bool(provider.get("base_url")) and (
                not cls._needs_api_key(provider) or bool(str(provider.get("api_key") or "").strip())
            )
        if not cls._needs_api_key(provider):
            return True
        return bool(str(provider.get("api_key") or "").strip())

    def get_pool_status(self, providers: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Return non-secret eligibility and cooldown information for the UI."""
        now = time.monotonic()
        result = []
        if not isinstance(providers, list):
            return result

        with self._lock:
            for provider in providers:
                if not isinstance(provider, dict):
                    continue
                provider_id = self._provider_id(provider)
                cooldown = self._cooldowns.get(provider_id)
                remaining = (
                    max(0, int(cooldown["until"] - now))
                    if cooldown and cooldown["until"] > now
                    else 0
                )
                enabled = bool(provider.get("enabled", True))
                if not enabled:
                    state = "disabled"
                elif str(provider.get("kind") or "").lower() == "web_bridge":
                    state = "web"
                elif remaining:
                    state = "cooldown"
                elif not self._is_configured(provider):
                    state = "needs_key"
                else:
                    state = "ready"
                result.append({
                    "id": provider_id,
                    "label": self._provider_label(provider),
                    "kind": str(provider.get("kind") or ""),
                    "model": str(provider.get("model") or ""),
                    "enabled": enabled,
                    "state": state,
                    "cooldown_sec": remaining,
                    "reason": cooldown["reason"] if remaining and cooldown else "",
                })
        return result

    def reset_cooldowns(self) -> None:
        with self._lock:
            self._cooldowns.clear()

    def _mark_cooldown(self, provider_id: str, reason: str, detail: str) -> None:
        duration = COOLDOWN_QUOTA_SEC if reason in ("quota", "auth") else COOLDOWN_BUSY_SEC
        with self._lock:
            self._cooldowns[provider_id] = {
                "until": time.monotonic() + duration,
                "reason": reason,
                "detail": detail[:180],
            }

    def _clear_cooldown(self, provider_id: str) -> None:
        with self._lock:
            self._cooldowns.pop(provider_id, None)

    def _is_in_cooldown(self, provider_id: str) -> tuple[bool, str, int]:
        now = time.monotonic()
        with self._lock:
            cooldown = self._cooldowns.get(provider_id)
            if cooldown and cooldown["until"] > now:
                return True, cooldown["reason"], max(1, int(cooldown["until"] - now))
            if cooldown:
                self._cooldowns.pop(provider_id, None)
        return False, "", 0

    def generate(
        self,
        providers: list[dict[str, Any]],
        prompt: str,
        system_prompt: str = "",
        image_b64: str | None = None,
        image_mime: str = "image/png",
        first_token_timeout: float = DEFAULT_FIRST_TOKEN_TIMEOUT,
        strategy: str = "priority",
    ) -> dict[str, Any]:
        """Try configured providers in order and return a web fallback if all fail."""
        pool = providers if isinstance(providers, list) else []
        active = [
            provider for provider in pool
            if isinstance(provider, dict)
            and bool(provider.get("enabled", True))
            and str(provider.get("kind") or "").lower() != "web_bridge"
        ]
        web_fallbacks = [
            provider for provider in pool
            if isinstance(provider, dict)
            and bool(provider.get("enabled", True))
            and str(provider.get("kind") or "").lower() == "web_bridge"
        ]

        if strategy == "round_robin" and active:
            with self._lock:
                start = self._round_robin_offset % len(active)
                self._round_robin_offset += 1
            active = active[start:] + active[:start]

        try:
            timeout = float(first_token_timeout)
        except (TypeError, ValueError):
            timeout = DEFAULT_FIRST_TOKEN_TIMEOUT
        timeout = max(0.1, min(timeout, 30.0))
        prompt = str(prompt or "")
        system_prompt = str(system_prompt or "")
        image_b64 = str(image_b64).strip() if image_b64 else None
        image_mime = str(image_mime or "image/png")

        attempts = []
        for provider in active:
            provider_id = self._provider_id(provider)
            label = self._provider_label(provider)
            in_cooldown, reason, remaining = self._is_in_cooldown(provider_id)
            if in_cooldown:
                attempts.append({
                    "id": provider_id,
                    "label": label,
                    "ok": False,
                    "reason": reason,
                    "state": "cooldown",
                    "cooldown_sec": remaining,
                    "error": f"Em espera por mais {remaining}s.",
                    "elapsed_sec": 0,
                })
                continue
            if not self._is_configured(provider):
                attempts.append({
                    "id": provider_id,
                    "label": label,
                    "ok": False,
                    "reason": "unconfigured",
                    "error": "Credencial ou URL não configurada.",
                    "elapsed_sec": 0,
                })
                continue

            started = time.monotonic()
            try:
                text = self._call_provider(
                    provider=provider,
                    prompt=prompt,
                    system_prompt=system_prompt,
                    image_b64=image_b64,
                    image_mime=image_mime,
                    first_token_timeout=timeout,
                )
                elapsed = round(time.monotonic() - started, 2)
                self._clear_cooldown(provider_id)
                attempts.append({
                    "id": provider_id,
                    "label": label,
                    "ok": True,
                    "elapsed_sec": elapsed,
                })
                return {
                    "ok": True,
                    "text": text,
                    "used_provider": provider_id,
                    "used_label": label,
                    "used_model": str(provider.get("model") or ""),
                    "elapsed_sec": elapsed,
                    "attempts": attempts,
                    "fallback_web_bridge": False,
                }
            except ProviderError as exc:
                elapsed = round(time.monotonic() - started, 2)
                logging.warning(
                    "AI failover [%s] (%s em %.1fs): %s",
                    label,
                    exc.reason,
                    elapsed,
                    exc,
                )
                self._mark_cooldown(provider_id, exc.reason, str(exc))
                attempts.append({
                    "id": provider_id,
                    "label": label,
                    "ok": False,
                    "reason": exc.reason,
                    "error": str(exc),
                    "elapsed_sec": elapsed,
                })
            except (httpx.HTTPError, ValueError, RuntimeError) as exc:
                elapsed = round(time.monotonic() - started, 2)
                logging.warning("AI failover inesperado [%s]: %s", label, exc)
                self._mark_cooldown(provider_id, "busy", str(exc))
                attempts.append({
                    "id": provider_id,
                    "label": label,
                    "ok": False,
                    "reason": "busy",
                    "error": "Resposta inválida ou falha temporária do provedor.",
                    "elapsed_sec": elapsed,
                })

        configured_targets = [
            str(provider.get("target") or "").lower()
            for provider in web_fallbacks
            if str(provider.get("target") or "").lower() in WEB_TARGETS
        ]
        web_targets = list(dict.fromkeys(configured_targets + list(WEB_TARGETS)))
        combined_prompt = f"{system_prompt}\n\n{prompt}".strip() if system_prompt else prompt
        return {
            "ok": False,
            "fallback_web_bridge": True,
            "web_targets": web_targets,
            "prompt": combined_prompt,
            "attempts": attempts,
            "error": "Nenhuma IA automática respondeu dentro do limite de tempo/cota.",
        }

    @staticmethod
    def _classify_http_status(code: int, body: str = "") -> ProviderError:
        body_lower = body.lower()
        if code in (401, 403):
            return ProviderError(f"Chave inválida ou sem permissão (HTTP {code})", reason="auth")
        if (
            code in (402, 429)
            or "quota" in body_lower
            or "credit" in body_lower
            or "rate limit" in body_lower
        ):
            return ProviderError(f"Cota/créditos esgotados ou limite atingido (HTTP {code})", reason="quota")
        if code == 529 or code >= 500:
            return ProviderError(f"Servidor ocupado (HTTP {code})", reason="busy")
        return ProviderError(f"Erro do provedor (HTTP {code})", reason="busy")

    @staticmethod
    def _openai_compat_url(provider: dict[str, Any], kind: str) -> str:
        configured_url = str(provider.get("base_url") or "").strip().rstrip("/")
        if not configured_url:
            return OPENAI_COMPAT_ENDPOINTS.get(kind, "")
        if configured_url.endswith("/chat/completions"):
            return configured_url
        if configured_url.endswith("/v1"):
            return f"{configured_url}/chat/completions"
        return f"{configured_url}/v1/chat/completions"

    @staticmethod
    def _openai_parser(line: str) -> tuple[str, bool]:
        if not line.startswith("data:"):
            return "", False
        raw = line[5:].strip()
        if not raw:
            return "", False
        if raw == "[DONE]":
            return "", True
        data = json.loads(raw)
        text_parts = []
        for choice in data.get("choices", []):
            content = (choice.get("delta") or {}).get("content")
            if isinstance(content, str):
                text_parts.append(content)
            elif isinstance(content, list):
                text_parts.extend(
                    str(item.get("text") or "")
                    for item in content
                    if isinstance(item, dict) and item.get("type") == "text"
                )
        return "".join(text_parts), False

    @staticmethod
    def _gemini_parser(line: str) -> tuple[str, bool]:
        if not line.startswith("data:"):
            return "", False
        raw = line[5:].strip()
        if not raw or raw == "[DONE]":
            return "", raw == "[DONE]"
        data = json.loads(raw)
        text_parts = []
        for candidate in data.get("candidates", []):
            content = candidate.get("content") or {}
            for part in content.get("parts", []):
                if isinstance(part, dict) and part.get("text"):
                    text_parts.append(str(part["text"]))
        return "".join(text_parts), False

    @staticmethod
    def _anthropic_parser(line: str) -> tuple[str, bool]:
        if not line.startswith("data:"):
            return "", False
        raw = line[5:].strip()
        if not raw:
            return "", False
        data = json.loads(raw)
        if data.get("type") == "error":
            error = data.get("error") or {}
            error_type = str(error.get("type") or "")
            reason = "quota" if "rate_limit" in error_type or "quota" in error_type else "busy"
            raise ProviderError("A API da Anthropic retornou um erro de streaming.", reason=reason)
        if data.get("type") == "message_stop":
            return "", True
        if data.get("type") != "content_block_delta":
            return "", False
        text = (data.get("delta") or {}).get("text")
        return (str(text) if text else ""), False

    @staticmethod
    def _ollama_parser(line: str) -> tuple[str, bool]:
        if not line.strip():
            return "", False
        data = json.loads(line)
        if data.get("error"):
            raise ProviderError("Ollama retornou um erro no streaming.", reason="busy")
        text = ((data.get("message") or {}).get("content") or "")
        return str(text), bool(data.get("done"))

    def _build_request(
        self,
        provider: dict[str, Any],
        prompt: str,
        system_prompt: str,
        image_b64: str | None,
        image_mime: str,
    ) -> tuple[str, dict[str, str], dict[str, Any], EventParser]:
        kind = str(provider.get("kind") or "").lower()
        model = str(provider.get("model") or "")

        if kind == "gemini":
            api_key = str(provider.get("api_key") or "").strip()
            if not api_key:
                raise ProviderError("Chave Gemini não configurada.", reason="auth")
            model_path = quote(model or "gemini-2.5-flash-lite", safe="-_.")
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model_path}:streamGenerateContent?alt=sse"
            )
            parts = []
            if image_b64:
                parts.append({"inlineData": {"mimeType": image_mime, "data": image_b64}})
            parts.append({"text": prompt})
            payload: dict[str, Any] = {"contents": [{"role": "user", "parts": parts}]}
            if system_prompt:
                payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
            return url, {"x-goog-api-key": api_key}, payload, self._gemini_parser

        if kind == "anthropic":
            api_key = str(provider.get("api_key") or "").strip()
            if not api_key:
                raise ProviderError("Chave Claude não configurada.", reason="auth")
            try:
                validate_base_url(str(provider.get("base_url") or "https://api.anthropic.com"), provider_kind=kind)
            except UnsafeBaseUrl as exc:
                raise ProviderError(str(exc), reason="busy") from exc
            base_url = str(provider.get("base_url") or "https://api.anthropic.com").rstrip("/")
            url = f"{base_url}/v1/messages" if not base_url.endswith("/v1") else f"{base_url}/messages"
            content = []
            if image_b64:
                content.append({
                    "type": "image",
                    "source": {"type": "base64", "media_type": image_mime, "data": image_b64},
                })
            content.append({"type": "text", "text": prompt})
            payload = {
                "model": model or "claude-3-5-haiku-latest",
                "max_tokens": 4096,
                "stream": True,
                "messages": [{"role": "user", "content": content}],
            }
            if system_prompt:
                payload["system"] = system_prompt
            headers = {
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
            return url, headers, payload, self._anthropic_parser

        if kind == "ollama":
            try:
                validate_base_url(str(provider.get("base_url") or "http://127.0.0.1:11434"), provider_kind=kind)
            except UnsafeBaseUrl as exc:
                raise ProviderError(str(exc), reason="busy") from exc
            base_url = str(provider.get("base_url") or "http://127.0.0.1:11434").rstrip("/")
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            user_message: dict[str, Any] = {"role": "user", "content": prompt}
            if image_b64:
                user_message["images"] = [image_b64]
            messages.append(user_message)
            payload = {
                "model": model or "qwen2.5:7b",
                "messages": messages,
                "stream": True,
            }
            return f"{base_url}/api/chat", {}, payload, self._ollama_parser

        api_key = str(provider.get("api_key") or "").strip()
        if self._needs_api_key(provider) and not api_key:
            raise ProviderError(f"Chave ausente para {kind or 'OpenAI-compatible'}.", reason="auth")
        configured_url = str(provider.get("base_url") or "").strip()
        if configured_url:
            try:
                validate_base_url(configured_url, provider_kind=kind)
            except UnsafeBaseUrl as exc:
                raise ProviderError(str(exc), reason="busy") from exc
        url = self._openai_compat_url(provider, kind)
        if not url:
            raise ProviderError(f"URL ausente para provedor {kind or 'OpenAI-compatible'}.", reason="auth")
        messages: list[dict[str, Any]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        if image_b64:
            user_content: Any = [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{image_mime};base64,{image_b64}"}},
            ]
        else:
            user_content = prompt
        messages.append({"role": "user", "content": user_content})
        payload = {"model": model, "messages": messages, "stream": True}
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        if kind == "openrouter":
            headers["HTTP-Referer"] = "https://github.com/bottleguy22/mathstudy"
            headers["X-Title"] = "Vellum"
        return url, headers, payload, self._openai_parser

    async def _post_stream(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        parser: EventParser,
        first_token_timeout: float,
        *,
        is_ollama: bool = False,
    ) -> str:
        chunks: list[str] = []
        deadline = time.monotonic() + first_token_timeout
        connect_timeout = 2.5 if is_ollama else 4.0
        timeout = httpx.Timeout(
            connect=connect_timeout,
            read=first_token_timeout,
            write=8.0,
            pool=connect_timeout,
        )
        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
                request = client.build_request("POST", url, headers=headers, json=payload)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise asyncio.TimeoutError
                response = await asyncio.wait_for(
                    client.send(request, stream=True),
                    timeout=remaining,
                )
                try:
                    if response.status_code >= 400:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise asyncio.TimeoutError
                        body = await asyncio.wait_for(response.aread(), timeout=remaining)
                        raise self._classify_http_status(response.status_code, body.decode("utf-8", "ignore"))

                    lines = response.aiter_lines()
                    while True:
                        try:
                            if chunks:
                                line = await lines.__anext__()
                            else:
                                remaining = deadline - time.monotonic()
                                if remaining <= 0:
                                    raise asyncio.TimeoutError
                                line = await asyncio.wait_for(lines.__anext__(), timeout=remaining)
                        except StopAsyncIteration:
                            break
                        text, done = parser(line)
                        if text and text.strip():
                            chunks.append(text)
                        if done:
                            break
                finally:
                    await response.aclose()
        except ProviderError:
            raise
        except (asyncio.TimeoutError, httpx.TimeoutException) as exc:
            reason = "timeout" if not chunks else "busy"
            raise ProviderError(
                f"Sem texto após {first_token_timeout:.1f}s."
                if reason == "timeout"
                else "A resposta do provedor foi interrompida.",
                reason=reason,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("Falha de rede ao acessar o provedor.", reason="busy") from exc
        except json.JSONDecodeError as exc:
            raise ProviderError("O provedor enviou uma resposta inválida.", reason="busy") from exc

        result = "".join(chunks).strip()
        if not result:
            raise ProviderError("O provedor retornou uma resposta vazia.", reason="busy")
        return result

    def _call_provider(
        self,
        provider: dict[str, Any],
        prompt: str,
        system_prompt: str,
        image_b64: str | None,
        image_mime: str,
        first_token_timeout: float,
    ) -> str:
        url, headers, payload, parser = self._build_request(
            provider,
            prompt,
            system_prompt,
            image_b64,
            image_mime,
        )
        is_ollama = str(provider.get("kind") or "").lower() == "ollama"
        return asyncio.run(
            self._post_stream(
                url,
                headers,
                payload,
                parser,
                first_token_timeout,
                is_ollama=is_ollama,
            )
        )


AI_ROUTER = AIRouter()
