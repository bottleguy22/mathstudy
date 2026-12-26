"""
core/ai_cycle.py — Ciclo automático de IAs com failover de 8s (primeiro token)
e suporte a provedores Lite/Gratuitos sem alterar core/config.py ou core/llm_service.py.
"""

from __future__ import annotations

import base64
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from core.paths import get_config_path

DEFAULT_FIRST_TOKEN_TIMEOUT = 8.0
COOLDOWN_BUSY_SEC = 60.0       # Ocupado, erro temporário ou sem resposta em 8s
COOLDOWN_QUOTA_SEC = 900.0     # Cota/créditos esgotados (HTTP 429 / 402)
COOLDOWN_AUTH_SEC = 600.0      # Chave inválida ou sem permissão (HTTP 401 / 403)

EXTRA_CYCLE_PROVIDERS = {"gemini_lite", "groq_api", "openrouter_api"}

DEFAULT_CYCLE_ORDER = [
    "gemini_lite",
    "gemini_api",
    "groq_api",
    "openrouter_api",
    "openai_api",
    "anthropic_api",
    "ollama",
    "lmstudio",
    "local_openai",
]

DEFAULT_EXTRA_PROVIDERS = {
    "gemini_lite": {
        "api_key": "",
        "base_url": "",
        "model": "gemini-2.5-flash-lite",
    },
    "groq_api": {
        "api_key": "",
        "base_url": "https://api.groq.com/openai/v1",
        "model": "meta-llama/llama-4-scout-17b-16e-instruct",
    },
    "openrouter_api": {
        "api_key": "",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "google/gemma-3-27b-it:free",
    },
}

PROVIDER_LABELS = {
    "gemini_lite": "Gemini Lite",
    "gemini_api": "Gemini API",
    "groq_api": "Groq Grátis",
    "openrouter_api": "OpenRouter Grátis",
    "openai_api": "ChatGPT API",
    "anthropic_api": "Claude API",
    "ollama": "Ollama Local",
    "lmstudio": "LM Studio",
    "local_openai": "Servidor Local",
}


class CycleProviderError(Exception):
    def __init__(self, message: str, reason: str = "busy"):
        super().__init__(message)
        self.reason = reason  # "timeout" | "busy" | "quota" | "auth" | "skip"


def _cycle_config_path() -> Path:
    return get_config_path().parent / "ai_cycle.json"


def load_cycle_config() -> dict[str, Any]:
    path = _cycle_config_path()
    data: dict[str, Any] = {}
    if path.is_file():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data = raw
        except Exception:
            logging.warning("Falha ao ler ai_cycle.json; usando padrões.")

    extra = {}
    saved_extra = data.get("extra_providers") if isinstance(data.get("extra_providers"), dict) else {}
    for pid, defaults in DEFAULT_EXTRA_PROVIDERS.items():
        src = saved_extra.get(pid) if isinstance(saved_extra.get(pid), dict) else {}
        extra[pid] = {
            "api_key": str(src.get("api_key", defaults["api_key"]) or "").strip(),
            "base_url": str(src.get("base_url", defaults["base_url"]) or defaults["base_url"]).strip(),
            "model": str(src.get("model", defaults["model"]) or defaults["model"]).strip(),
        }

    raw_order = data.get("order") if isinstance(data.get("order"), list) else DEFAULT_CYCLE_ORDER
    order = [p for p in raw_order if p in PROVIDER_LABELS]
    for p in DEFAULT_CYCLE_ORDER:
        if p not in order:
            order.append(p)

    timeout_val = DEFAULT_FIRST_TOKEN_TIMEOUT
    try:
        timeout_val = max(3.0, min(30.0, float(data.get("timeout_sec", DEFAULT_FIRST_TOKEN_TIMEOUT))))
    except (TypeError, ValueError):
        timeout_val = DEFAULT_FIRST_TOKEN_TIMEOUT

    return {
        "enabled": bool(data.get("enabled", False)),
        "timeout_sec": timeout_val,
        "strategy": "round_robin" if data.get("strategy") == "round_robin" else "priority",
        "fallback_web_service": str(data.get("fallback_web_service") or "gemini_web"),
        "order": order,
        "disabled": [str(x) for x in (data.get("disabled") or []) if isinstance(x, str)],
        "extra_providers": extra,
    }


def save_cycle_config(updates: dict[str, Any]) -> dict[str, Any]:
    current = load_cycle_config()
    if "enabled" in updates:
        current["enabled"] = bool(updates["enabled"])
    if "timeout_sec" in updates:
        try:
            current["timeout_sec"] = max(3.0, min(30.0, float(updates["timeout_sec"])))
        except (TypeError, ValueError):
            pass
    if updates.get("strategy") in ("priority", "round_robin"):
        current["strategy"] = updates["strategy"]
    if isinstance(updates.get("fallback_web_service"), str) and updates["fallback_web_service"]:
        current["fallback_web_service"] = updates["fallback_web_service"]
    if isinstance(updates.get("order"), list):
        valid = [p for p in updates["order"] if p in PROVIDER_LABELS]
        for p in DEFAULT_CYCLE_ORDER:
            if p not in valid:
                valid.append(p)
        current["order"] = valid
    if isinstance(updates.get("disabled"), list):
        current["disabled"] = [str(x) for x in updates["disabled"] if isinstance(x, str)]

    incoming_providers = updates.get("providers") or updates.get("extra_providers")
    if isinstance(incoming_providers, dict):
        for pid, defaults in DEFAULT_EXTRA_PROVIDERS.items():
            if pid in incoming_providers and isinstance(incoming_providers[pid], dict):
                src = incoming_providers[pid]
                current["extra_providers"][pid] = {
                    "api_key": str(src.get("api_key", current["extra_providers"][pid]["api_key"]) or "").strip(),
                    "base_url": str(src.get("base_url", current["extra_providers"][pid]["base_url"]) or defaults["base_url"]).strip(),
                    "model": str(src.get("model", current["extra_providers"][pid]["model"]) or defaults["model"]).strip(),
                }

    path = _cycle_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return current


def _detect_image_mime(img_bytes: bytes) -> str:
    if img_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if img_bytes.startswith(b"RIFF") and img_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


def _build_merged_providers(app_cfg_dict: dict[str, Any], cycle_cfg: dict[str, Any]) -> dict[str, dict[str, str]]:
    raw_providers = app_cfg_dict.get("providers") if isinstance(app_cfg_dict.get("providers"), dict) else {}
    merged: dict[str, dict[str, str]] = {}

    def _norm(pid: str, fallback_url: str = "", fallback_model: str = "") -> dict[str, str]:
        src = raw_providers.get(pid) if isinstance(raw_providers.get(pid), dict) else {}
        return {
            "api_key": str(src.get("api_key") or "").strip(),
            "base_url": str(src.get("base_url") or fallback_url).strip(),
            "model": str(src.get("model") or src.get("model_name") or fallback_model).strip(),
        }

    merged["gemini_api"] = _norm("gemini_api", "", "gemini-2.5-flash")
    if not merged["gemini_api"]["api_key"] and app_cfg_dict.get("api_key"):
        merged["gemini_api"]["api_key"] = str(app_cfg_dict.get("api_key") or "").strip()

    merged["openai_api"] = _norm("openai_api", "https://api.openai.com/v1", "gpt-4o-mini")
    merged["anthropic_api"] = _norm("anthropic_api", "https://api.anthropic.com", "claude-sonnet-4-20250514")
    merged["ollama"] = _norm("ollama", "http://127.0.0.1:11434", "")
    merged["lmstudio"] = _norm("lmstudio", "http://127.0.0.1:1234/v1", "")
    merged["local_openai"] = _norm("local_openai", "http://127.0.0.1:8080/v1", "")

    for pid, vals in cycle_cfg["extra_providers"].items():
        merged[pid] = dict(vals)

    # Gemini Lite herda automaticamente a chave do Gemini API se não houver uma própria
    if not merged["gemini_lite"]["api_key"] and merged["gemini_api"]["api_key"]:
        merged["gemini_lite"]["api_key"] = merged["gemini_api"]["api_key"]

    return merged


def _discover_ollama_model(base_url: str) -> str:
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=httpx.Timeout(1.5)) as client:
            resp = client.get(url)
            if resp.status_code != 200:
                return ""
            models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
            if not models:
                return ""
            for m in models:
                if any(tag in m.lower() for tag in ("vl", "vision", "gemma3", "llava", "minicpm", "pixtral")):
                    return m
            return models[0]
    except Exception:
        return ""


class AICycleRouter:
    def __init__(self):
        self._lock = threading.Lock()
        self._cooldowns: dict[str, dict[str, Any]] = {}
        self._rr_index = 0

    def reset_cooldowns(self) -> None:
        with self._lock:
            self._cooldowns.clear()

    def _mark_cooldown(self, pid: str, reason: str, detail: str) -> None:
        if reason == "quota":
            dur = COOLDOWN_QUOTA_SEC
        elif reason == "auth":
            dur = COOLDOWN_AUTH_SEC
        else:
            dur = COOLDOWN_BUSY_SEC
        with self._lock:
            self._cooldowns[pid] = {
                "until": time.monotonic() + dur,
                "reason": reason,
                "detail": detail[:180],
            }

    def _clear_cooldown(self, pid: str) -> None:
        with self._lock:
            self._cooldowns.pop(pid, None)

    def _cooldown_remaining(self, pid: str) -> tuple[int, str]:
        now = time.monotonic()
        with self._lock:
            entry = self._cooldowns.get(pid)
            if entry and entry["until"] > now:
                return int(entry["until"] - now), str(entry.get("reason") or "busy")
            if entry:
                self._cooldowns.pop(pid, None)
        return 0, ""

    def get_pool_status(self, app_cfg_dict: dict[str, Any]) -> dict[str, Any]:
        cycle_cfg = load_cycle_config()
        merged = _build_merged_providers(app_cfg_dict, cycle_cfg)
        disabled_set = set(cycle_cfg["disabled"])
        items = []
        for pid in cycle_cfg["order"]:
            cfg = merged.get(pid, {})
            is_local = pid in ("ollama", "lmstudio", "local_openai")
            configured = True if is_local else bool(cfg.get("api_key"))
            if pid == "local_openai" and not cfg.get("model"):
                configured = False
            rem, reason = self._cooldown_remaining(pid)
            if pid in disabled_set:
                state = "disabled"
            elif not configured:
                state = "unconfigured"
            elif rem > 0:
                state = "cooldown"
            else:
                state = "ready"
            items.append({
                "id": pid,
                "label": PROVIDER_LABELS.get(pid, pid),
                "model": cfg.get("model", ""),
                "configured": configured,
                "state": state,
                "cooldown_sec": rem,
                "reason": reason,
            })
        return {
            "enabled": cycle_cfg["enabled"],
            "timeout_sec": cycle_cfg["timeout_sec"],
            "strategy": cycle_cfg["strategy"],
            "fallback_web_service": cycle_cfg["fallback_web_service"],
            "providers": items,
        }

    def call_single(
        self,
        provider_id: str,
        app_cfg_dict: dict[str, Any],
        prompt: str,
        image_bytes: bytes = b"",
        timeout_sec: float = 25.0,
    ) -> dict[str, Any]:
        cycle_cfg = load_cycle_config()
        merged = _build_merged_providers(app_cfg_dict, cycle_cfg)
        pcfg = merged.get(provider_id)
        if not pcfg:
            raise CycleProviderError(f"Provedor '{provider_id}' não encontrado.", reason="auth")
        t0 = time.monotonic()
        text = self._dispatch(provider_id, pcfg, prompt, image_bytes, timeout_sec)
        return {
            "ok": True,
            "text": text,
            "used_provider": provider_id,
            "used_label": PROVIDER_LABELS.get(provider_id, provider_id),
            "used_model": pcfg.get("model", ""),
            "elapsed_sec": round(time.monotonic() - t0, 2),
            "attempts": [{"id": provider_id, "ok": True}],
        }

    def generate_cycle(
        self,
        app_cfg_dict: dict[str, Any],
        prompt: str,
        image_bytes: bytes = b"",
    ) -> dict[str, Any]:
        cycle_cfg = load_cycle_config()
        merged = _build_merged_providers(app_cfg_dict, cycle_cfg)
        disabled_set = set(cycle_cfg["disabled"])
        timeout_sec = float(cycle_cfg["timeout_sec"])

        candidates: list[str] = []
        for pid in cycle_cfg["order"]:
            if pid in disabled_set:
                continue
            pcfg = merged.get(pid, {})
            if pid in ("ollama", "lmstudio"):
                candidates.append(pid)
            elif pid == "local_openai":
                if pcfg.get("model"):
                    candidates.append(pid)
            elif pcfg.get("api_key"):
                candidates.append(pid)

        if cycle_cfg["strategy"] == "round_robin" and candidates:
            with self._lock:
                offset = self._rr_index % len(candidates)
                self._rr_index += 1
            candidates = candidates[offset:] + candidates[:offset]

        ready = []
        in_cooldown = []
        for pid in candidates:
            rem, _ = self._cooldown_remaining(pid)
            if rem > 0:
                in_cooldown.append(pid)
            else:
                ready.append(pid)

        # Se todas estiverem em cooldown, tenta mesmo assim para não travar o usuário
        queue = ready if ready else in_cooldown
        attempts = []

        for pid in queue:
            pcfg = dict(merged[pid])
            label = PROVIDER_LABELS.get(pid, pid)
            t0 = time.monotonic()
            try:
                text = self._dispatch(pid, pcfg, prompt, image_bytes, timeout_sec)
                elapsed = round(time.monotonic() - t0, 2)
                self._clear_cooldown(pid)
                attempts.append({"id": pid, "label": label, "ok": True, "elapsed_sec": elapsed})
                return {
                    "ok": True,
                    "text": text,
                    "used_provider": pid,
                    "used_label": label,
                    "used_model": pcfg.get("model", ""),
                    "elapsed_sec": elapsed,
                    "attempts": attempts,
                    "fallback_web_bridge": False,
                }
            except CycleProviderError as exc:
                elapsed = round(time.monotonic() - t0, 2)
                if exc.reason != "skip":
                    logging.warning("Ciclo IA [%s] falhou (%s em %.1fs): %s", label, exc.reason, elapsed, exc)
                    self._mark_cooldown(pid, exc.reason, str(exc))
                attempts.append({
                    "id": pid,
                    "label": label,
                    "ok": False,
                    "reason": exc.reason,
                    "error": str(exc),
                    "elapsed_sec": elapsed,
                })
            except Exception as exc:
                elapsed = round(time.monotonic() - t0, 2)
                logging.warning("Ciclo IA [%s] erro inesperado: %s", label, exc)
                self._mark_cooldown(pid, "busy", str(exc))
                attempts.append({
                    "id": pid,
                    "label": label,
                    "ok": False,
                    "reason": "busy",
                    "error": str(exc),
                    "elapsed_sec": elapsed,
                })

        return {
            "ok": False,
            "fallback_web_bridge": True,
            "fallback_web_service": cycle_cfg["fallback_web_service"],
            "attempts": attempts,
            "error": "Nenhuma IA automática respondeu dentro de 8s ou todas estão sem cota.",
        }

    def _classify_status(self, code: int, body: str) -> CycleProviderError:
        low = body.lower()
        if code in (401, 403):
            return CycleProviderError(f"Chave inválida ou sem permissão (HTTP {code})", reason="auth")
        if code in (402, 429) or "quota" in low or "credit" in low or "rate limit" in low or "resource_exhausted" in low:
            return CycleProviderError(f"Cota ou créditos esgotados (HTTP {code})", reason="quota")
        if code == 400 and ("image" in low or "vision" in low or "multimodal" in low):
            return CycleProviderError("Modelo não aceita imagem; pulando para o próximo.", reason="skip")
        return CycleProviderError(f"IA ocupada ou indisponível (HTTP {code})", reason="busy")

    def _dispatch(
        self,
        pid: str,
        pcfg: dict[str, str],
        prompt: str,
        image_bytes: bytes,
        first_token_timeout: float,
    ) -> str:
        image_b64 = base64.b64encode(image_bytes).decode("ascii") if image_bytes else ""
        image_mime = _detect_image_mime(image_bytes) if image_bytes else "image/png"

        if pid in ("gemini_lite", "gemini_api"):
            return self._stream_gemini(pcfg, prompt, image_b64, image_mime, first_token_timeout)
        if pid == "anthropic_api":
            return self._stream_anthropic(pcfg, prompt, image_b64, image_mime, first_token_timeout)
        if pid == "ollama":
            return self._stream_ollama(pcfg, prompt, image_b64, first_token_timeout)
        return self._stream_openai_compat(pid, pcfg, prompt, image_b64, image_mime, first_token_timeout)

    def _stream_gemini(
        self,
        pcfg: dict[str, str],
        prompt: str,
        image_b64: str,
        image_mime: str,
        first_token_timeout: float,
    ) -> str:
        api_key = pcfg.get("api_key", "").strip()
        if not api_key:
            raise CycleProviderError("Chave Gemini não configurada.", reason="auth")
        model = (pcfg.get("model") or "gemini-2.5-flash-lite").strip().removeprefix("models/")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:streamGenerateContent?alt=sse&key={api_key}"
        )

        parts: list[dict[str, Any]] = []
        if image_b64:
            parts.append({"inlineData": {"mimeType": image_mime, "data": image_b64}})
        parts.append({"text": prompt})

        payload = {"contents": [{"role": "user", "parts": parts}]}
        timeout = httpx.Timeout(connect=4.0, read=first_token_timeout, write=8.0, pool=4.0)
        chunks: list[str] = []
        t0 = time.monotonic()

        try:
            with httpx.Client(timeout=timeout) as client:
                with client.stream("POST", url, json=payload) as resp:
                    if resp.status_code >= 400:
                        raise self._classify_status(resp.status_code, resp.read().decode("utf-8", "ignore"))
                    for line in resp.iter_lines():
                        if not chunks and (time.monotonic() - t0) > first_token_timeout:
                            raise CycleProviderError(f"Sem resposta em {first_token_timeout:.0f}s", reason="timeout")
                        if not line or not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if not data_str or data_str == "[DONE]":
                            continue
                        obj = json.loads(data_str)
                        for cand in obj.get("candidates", []):
                            for part in cand.get("content", {}).get("parts", []):
                                txt = part.get("text")
                                if txt:
                                    chunks.append(txt)
        except httpx.TimeoutException as exc:
            raise CycleProviderError(f"Tempo limite de {first_token_timeout:.0f}s excedido", reason="timeout") from exc
        except httpx.HTTPError as exc:
            raise CycleProviderError(f"Erro de conexão: {exc}", reason="busy") from exc

        result = "".join(chunks).strip()
        if not result:
            raise CycleProviderError("Resposta vazia do Gemini.", reason="busy")
        return result

    def _stream_openai_compat(
        self,
        pid: str,
        pcfg: dict[str, str],
        prompt: str,
        image_b64: str,
        image_mime: str,
        first_token_timeout: float,
    ) -> str:
        is_local = pid in ("lmstudio", "local_openai")
        base = (pcfg.get("base_url") or "").strip().rstrip("/")
        if not base:
            raise CycleProviderError(f"URL não configurada para {pid}", reason="auth")
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"

        api_key = pcfg.get("api_key", "").strip()
        if not is_local and not api_key:
            raise CycleProviderError(f"Chave ausente para {pid}", reason="auth")

        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        if pid == "openrouter_api":
            headers["HTTP-Referer"] = "http://localhost"
            headers["X-Title"] = "Vellum"

        if image_b64:
            content: Any = [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{image_mime};base64,{image_b64}"}},
            ]
        else:
            content = prompt

        model = (pcfg.get("model") or "").strip()
        if pid == "lmstudio" and not model:
            model = "local-model"

        payload = {
            "model": model,
            "messages": [{"role": "user", "content": content}],
            "stream": True,
        }

        connect_to = 1.5 if is_local else 4.0
        timeout = httpx.Timeout(connect=connect_to, read=first_token_timeout, write=8.0, pool=connect_to)
        chunks: list[str] = []
        t0 = time.monotonic()

        try:
            with httpx.Client(timeout=timeout) as client:
                with client.stream("POST", url, headers=headers, json=payload) as resp:
                    if resp.status_code >= 400:
                        raise self._classify_status(resp.status_code, resp.read().decode("utf-8", "ignore"))
                    for line in resp.iter_lines():
                        if not chunks and (time.monotonic() - t0) > first_token_timeout:
                            raise CycleProviderError(f"Sem resposta em {first_token_timeout:.0f}s", reason="timeout")
                        if not line or not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        obj = json.loads(data_str)
                        for choice in obj.get("choices", []):
                            delta = choice.get("delta", {}).get("content")
                            if delta:
                                chunks.append(delta)
        except httpx.TimeoutException as exc:
            raise CycleProviderError(f"Tempo limite de {first_token_timeout:.0f}s excedido", reason="timeout") from exc
        except httpx.HTTPError as exc:
            raise CycleProviderError(f"Servidor inacessível: {exc}", reason="busy") from exc

        result = "".join(chunks).strip()
        if not result:
            raise CycleProviderError(f"Resposta vazia de {pid}", reason="busy")
        return result

    def _stream_anthropic(
        self,
        pcfg: dict[str, str],
        prompt: str,
        image_b64: str,
        image_mime: str,
        first_token_timeout: float,
    ) -> str:
        api_key = pcfg.get("api_key", "").strip()
        if not api_key:
            raise CycleProviderError("Chave Claude não configurada.", reason="auth")

        base = (pcfg.get("base_url") or "https://api.anthropic.com").strip().rstrip("/")
        url = base if base.endswith("/v1/messages") else f"{base}/v1/messages"

        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        content: list[dict[str, Any]] = []
        if image_b64:
            content.append({
                "type": "image",
                "source": {"type": "base64", "media_type": image_mime, "data": image_b64},
            })
        content.append({"type": "text", "text": prompt})

        payload = {
            "model": pcfg.get("model") or "claude-sonnet-4-20250514",
            "max_tokens": 4096,
            "stream": True,
            "messages": [{"role": "user", "content": content}],
        }

        timeout = httpx.Timeout(connect=4.0, read=first_token_timeout, write=8.0, pool=4.0)
        chunks: list[str] = []
        t0 = time.monotonic()

        try:
            with httpx.Client(timeout=timeout) as client:
                with client.stream("POST", url, headers=headers, json=payload) as resp:
                    if resp.status_code >= 400:
                        raise self._classify_status(resp.status_code, resp.read().decode("utf-8", "ignore"))
                    for line in resp.iter_lines():
                        if not chunks and (time.monotonic() - t0) > first_token_timeout:
                            raise CycleProviderError(f"Sem resposta em {first_token_timeout:.0f}s", reason="timeout")
                        if not line or not line.startswith("data:"):
                            continue
                        obj = json.loads(line[5:].strip())
                        if obj.get("type") == "content_block_delta":
                            txt = obj.get("delta", {}).get("text")
                            if txt:
                                chunks.append(txt)
        except httpx.TimeoutException as exc:
            raise CycleProviderError(f"Tempo limite de {first_token_timeout:.0f}s excedido", reason="timeout") from exc
        except httpx.HTTPError as exc:
            raise CycleProviderError(f"Erro de rede Claude: {exc}", reason="busy") from exc

        result = "".join(chunks).strip()
        if not result:
            raise CycleProviderError("Resposta vazia do Claude.", reason="busy")
        return result

    def _stream_ollama(
        self,
        pcfg: dict[str, str],
        prompt: str,
        image_b64: str,
        first_token_timeout: float,
    ) -> str:
        base = (pcfg.get("base_url") or "http://127.0.0.1:11434").strip().rstrip("/")
        model = (pcfg.get("model") or "").strip() or _discover_ollama_model(base)
        if not model:
            raise CycleProviderError("Ollama sem modelos instalados ou desligado.", reason="busy")
        pcfg["model"] = model

        user_msg: dict[str, Any] = {"role": "user", "content": prompt}
        if image_b64:
            user_msg["images"] = [image_b64]

        payload = {
            "model": model,
            "messages": [user_msg],
            "stream": True,
        }

        timeout = httpx.Timeout(connect=1.5, read=first_token_timeout, write=8.0, pool=1.5)
        chunks: list[str] = []
        t0 = time.monotonic()

        try:
            with httpx.Client(timeout=timeout) as client:
                with client.stream("POST", f"{base}/api/chat", json=payload) as resp:
                    if resp.status_code >= 400:
                        raise self._classify_status(resp.status_code, resp.read().decode("utf-8", "ignore"))
                    for line in resp.iter_lines():
                        if not chunks and (time.monotonic() - t0) > first_token_timeout:
                            raise CycleProviderError(f"Ollama não iniciou em {first_token_timeout:.0f}s", reason="timeout")
                        if not line:
                            continue
                        obj = json.loads(line)
                        txt = obj.get("message", {}).get("content")
                        if txt:
                            chunks.append(txt)
                        if obj.get("done"):
                            break
        except httpx.TimeoutException as exc:
            raise CycleProviderError(f"Ollama demorou mais de {first_token_timeout:.0f}s", reason="timeout") from exc
        except httpx.HTTPError as exc:
            raise CycleProviderError(f"Ollama offline: {exc}", reason="busy") from exc

        result = "".join(chunks).strip()
        if not result:
            raise CycleProviderError("Resposta vazia do Ollama.", reason="busy")
        return result


def list_extra_provider_models(provider: str, api_key: str = "", base_url: str = "", app_cfg_dict: dict | None = None) -> dict[str, Any]:
    cycle_cfg = load_cycle_config()
    defaults = DEFAULT_EXTRA_PROVIDERS.get(provider, {})
    key = api_key.strip() or cycle_cfg["extra_providers"].get(provider, {}).get("api_key", "")
    if provider == "gemini_lite" and not key and app_cfg_dict:
        key = str((app_cfg_dict.get("providers") or {}).get("gemini_api", {}).get("api_key") or app_cfg_dict.get("api_key") or "").strip()

    if not key:
        return {"error": f"Cole sua chave de API para {PROVIDER_LABELS.get(provider, provider)}."}

    try:
        with httpx.Client(timeout=httpx.Timeout(10.0)) as client:
            if provider == "gemini_lite":
                resp = client.get(f"https://generativelanguage.googleapis.com/v1beta/models?key={key}")
                if resp.status_code >= 400:
                    return {"error": f"Erro HTTP {resp.status_code} ao consultar Gemini."}
                names = [
                    str(m.get("name", "")).removeprefix("models/")
                    for m in resp.json().get("models", [])
                    if "generateContent" in (m.get("supportedGenerationMethods") or [])
                ]
                # Prioriza modelos Lite no topo da lista
                names.sort(key=lambda n: (0 if "lite" in n.lower() else 1, n))
                return {"models": names}

            url_base = (base_url or defaults.get("base_url", "")).strip().rstrip("/")
            headers = {"Authorization": f"Bearer {key}"}
            resp = client.get(f"{url_base}/models", headers=headers)
            if resp.status_code >= 400:
                return {"error": f"Erro HTTP {resp.status_code} ao consultar {PROVIDER_LABELS.get(provider, provider)}."}
            raw_models = [str(m.get("id", "")) for m in resp.json().get("data", []) if m.get("id")]
            if provider == "openrouter_api":
                raw_models.sort(key=lambda n: (0 if n.endswith(":free") else 1, n))
            return {"models": raw_models}
    except Exception as exc:
        return {"error": f"Falha ao listar modelos: {exc}"}


def test_extra_provider_connection(provider: str, api_key: str = "", base_url: str = "", model_name: str = "", app_cfg_dict: dict | None = None) -> dict[str, Any]:
    res = list_extra_provider_models(provider, api_key=api_key, base_url=base_url, app_cfg_dict=app_cfg_dict)
    if res.get("error"):
        return {"ok": False, "error": res["error"]}
    models = res.get("models") or []
    return {
        "ok": True,
        "message": f"Conexão OK! {len(models)} modelos acessíveis em {PROVIDER_LABELS.get(provider, provider)}.",
        "models": models[:20],
    }


AI_CYCLE = AICycleRouter()
