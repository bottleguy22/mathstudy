"""
core/ai_cycle.py — Motor de sincronização paralela, revezamento preventivo por cota,
dieta de tokens, cache local e failover de 8s (primeiro token) para o Vellum.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from typing import Any, Callable

import httpx

from core.paths import get_cache_dir, get_config_path

try:
    from PIL import Image
except Exception:
    Image = None  # Fallback transparente se Pillow não estiver instalado

DEFAULT_FIRST_TOKEN_TIMEOUT = 8.0
COOLDOWN_BUSY_SEC = 60.0       # Ocupado, erro de rede ou > 8s sem primeiro token
COOLDOWN_QUOTA_SEC = 900.0     # HTTP 429 / 402 (cota ou créditos esgotados)
COOLDOWN_AUTH_SEC = 600.0      # HTTP 401 / 403 (chave inválida)

BUDGET_GUARD_RATIO = 0.80      # Pula preventivamente ao atingir 80% da cota estimada
CACHE_TTL_SEC = 7 * 86400      # Cache local de respostas por 7 dias
CACHE_MAX_FILES = 250          # Limite de arquivos de cache em disco
MAX_IMAGE_SIDE = 1280          # Reduz recortes HiDPI sem perder legibilidade de fórmulas
IMAGE_JPEG_QUALITY = 82

EXTRA_CYCLE_PROVIDERS = {"gemini_lite", "groq_api", "openrouter_api"}

DEFAULT_CYCLE_ORDER = [
    "gemini_lite",
    "groq_api",
    "gemini_api",
    "openrouter_api",
    "ollama",
    "openai_api",
    "anthropic_api",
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

# Limites conservadores para contas gratuitas (usados na proteção preventiva)
DEFAULT_BUDGETS: dict[str, dict[str, int]] = {
    "gemini_lite":    {"rpm": 12,  "tpm": 200_000, "rpd": 900},
    "gemini_api":     {"rpm": 8,   "tpm": 180_000, "rpd": 200},
    "groq_api":       {"rpm": 18,  "tpm": 5_500,   "rpd": 900},
    "openrouter_api": {"rpm": 12,  "tpm": 60_000,  "rpd": 45},
    "openai_api":     {"rpm": 30,  "tpm": 150_000, "rpd": 500},
    "anthropic_api":  {"rpm": 20,  "tpm": 80_000,  "rpd": 500},
    "ollama":         {"rpm": 999, "tpm": 9_999_999, "rpd": 99_999},
    "lmstudio":       {"rpm": 999, "tpm": 9_999_999, "rpd": 99_999},
    "local_openai":   {"rpm": 999, "tpm": 9_999_999, "rpd": 99_999},
}

# Prioridade natural por tipo de tarefa
TASK_PROFILES: dict[str, list[str]] = {
    "followup": [
        "gemini_lite", "groq_api", "openrouter_api", "ollama",
        "gemini_api", "lmstudio", "local_openai", "openai_api", "anthropic_api",
    ],
    "explain": [
        "gemini_lite", "groq_api", "gemini_api", "openrouter_api",
        "ollama", "openai_api", "anthropic_api", "lmstudio", "local_openai",
    ],
    "formalize": [
        "gemini_api", "gemini_lite", "openrouter_api", "groq_api",
        "anthropic_api", "openai_api", "ollama", "lmstudio", "local_openai",
    ],
    "lean": [
        "gemini_api", "anthropic_api", "openai_api", "gemini_lite",
        "openrouter_api", "groq_api", "ollama", "lmstudio", "local_openai",
    ],
}


class CycleProviderError(Exception):
    def __init__(self, message: str, reason: str = "busy"):
        super().__init__(message)
        self.reason = reason  # "timeout" | "busy" | "quota" | "auth" | "skip"


def _cycle_config_path() -> Path:
    return get_config_path().parent / "ai_cycle.json"


def _usage_daily_path() -> Path:
    return get_config_path().parent / "ai_usage_daily.json"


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

    strategy = data.get("strategy")
    if strategy not in ("round_robin", "priority"):
        strategy = "round_robin"

    return {
        "enabled": bool(data.get("enabled", False)),
        "timeout_sec": timeout_val,
        "strategy": strategy,
        "cache_enabled": bool(data.get("cache_enabled", True)),
        "fallback_web_service": str(data.get("fallback_web_service") or "gemini_web"),
        "order": order,
        "disabled": [str(x) for x in (data.get("disabled") or []) if isinstance(x, str)],
        "extra_providers": extra,
    }


def save_cycle_config(updates: dict[str, Any]) -> dict[str, Any]:
    current = load_cycle_config()
    if "enabled" in updates:
        current["enabled"] = bool(updates["enabled"])
    if "cache_enabled" in updates:
        current["cache_enabled"] = bool(updates["cache_enabled"])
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


# =====================================================================
# DIETA DE TOKENS (histórico enxuto + otimização de imagem + estimativa)
# =====================================================================

def trim_history_text(history_text: str, max_chars: int = 3800) -> str:
    """Mantém o contexto inicial e as trocas mais recentes sem estourar tokens."""
    text = (history_text or "").strip()
    if len(text) <= max_chars:
        return text
    head_len = min(900, max_chars // 4)
    tail_len = max_chars - head_len - 45
    return f"{text[:head_len].rstrip()}\n\n[... trechos intermediários resumidos ...]\n\n{text[-tail_len:].lstrip()}"


def estimate_tokens(prompt: str, has_image: bool = False) -> int:
    text_tokens = max(1, len(prompt or "") // 4)
    return text_tokens + (600 if has_image else 0)


def _detect_image_mime(img_bytes: bytes) -> str:
    if img_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if img_bytes.startswith(b"RIFF") and img_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


def optimize_image_for_llm(img_bytes: bytes) -> tuple[bytes, str]:
    """Redimensiona recortes grandes para <= 1280px e comprime em JPEG quando reduz tamanho."""
    if not img_bytes:
        return b"", "image/png"
    orig_mime = _detect_image_mime(img_bytes)
    if Image is None:
        return img_bytes, orig_mime
    try:
        with Image.open(io.BytesIO(img_bytes)) as im:
            w, h = im.size
            needs_resize = max(w, h) > MAX_IMAGE_SIDE
            if not needs_resize and len(img_bytes) <= 180_000:
                return img_bytes, orig_mime
            if needs_resize:
                scale = MAX_IMAGE_SIDE / float(max(w, h))
                new_size = (max(1, int(w * scale)), max(1, int(h * scale)))
                im = im.resize(new_size, Image.Resampling.LANCZOS)
            if im.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", im.size, (255, 255, 255))
                if im.mode == "P":
                    im = im.convert("RGBA")
                bg.paste(im, mask=im.split()[-1] if im.mode in ("RGBA", "LA") else None)
                im = bg
            elif im.mode != "RGB":
                im = im.convert("RGB")
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=IMAGE_JPEG_QUALITY, optimize=True)
            compressed = buf.getvalue()
            if len(compressed) < len(img_bytes):
                return compressed, "image/jpeg"
    except Exception:
        pass
    return img_bytes, orig_mime


def _supports_vision(pid: str, model: str) -> bool:
    m = (model or "").lower()
    if pid in ("gemini_lite", "gemini_api", "openai_api", "anthropic_api"):
        return True
    if pid == "groq_api":
        return any(tag in m for tag in ("scout", "maverick", "vision", "llava"))
    if pid == "openrouter_api":
        return any(tag in m for tag in ("gemma-3", "gemini", "vision", "vl", "gpt-4", "claude", "pixtral", "llama-4"))
    if pid in ("ollama", "lmstudio", "local_openai"):
        return not m or any(tag in m for tag in ("vl", "vision", "gemma3", "llava", "minicpm", "pixtral", "qwen2.5vl"))
    return True


# =====================================================================
# CACHE LOCAL DE RESPOSTAS (0 ms e 0 tokens em repetições)
# =====================================================================

class _ResponseCache:
    def __init__(self):
        self._lock = threading.Lock()
        self._dir = get_cache_dir() / "ai_responses"

    def make_key(self, action: str, language: str, prompt: str, img_bytes: bytes) -> str:
        h = hashlib.sha256()
        h.update(action.encode("utf-8"))
        h.update(b"\x00")
        h.update(language.encode("utf-8"))
        h.update(b"\x00")
        h.update(prompt.strip().encode("utf-8"))
        if img_bytes:
            h.update(b"\x00")
            h.update(hashlib.sha256(img_bytes).digest())
        return h.hexdigest()

    def get(self, key: str) -> dict[str, Any] | None:
        path = self._dir / f"{key}.json"
        if not path.is_file():
            return None
        try:
            if (time.time() - path.stat().st_mtime) > CACHE_TTL_SEC:
                path.unlink(missing_ok=True)
                return None
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("text"):
                return data
        except Exception:
            pass
        return None

    def put(self, key: str, payload: dict[str, Any]) -> None:
        with self._lock:
            try:
                self._dir.mkdir(parents=True, exist_ok=True)
                path = self._dir / f"{key}.json"
                path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
                self._prune_locked()
            except Exception:
                pass

    def clear(self) -> int:
        removed = 0
        with self._lock:
            if self._dir.is_dir():
                for f in self._dir.glob("*.json"):
                    try:
                        f.unlink()
                        removed += 1
                    except Exception:
                        pass
        return removed

    def _prune_locked(self) -> None:
        try:
            files = sorted(self._dir.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in files[CACHE_MAX_FILES:]:
                old.unlink(missing_ok=True)
        except Exception:
            pass


# =====================================================================
# CONTROLE PREVENTIVO DE ORÇAMENTO (RPM / TPM / RPD)
# =====================================================================

class _BudgetTracker:
    def __init__(self):
        self._lock = threading.Lock()
        # pid -> deque[(monotonic_ts, tokens_est)]
        self._minute_window: dict[str, deque[tuple[float, int]]] = {}
        self._day_str = date.today().isoformat()
        # pid -> {"requests": int, "tokens": int}
        self._daily: dict[str, dict[str, int]] = {}
        self._load_daily()

    def _load_daily(self) -> None:
        path = _usage_daily_path()
        if not path.is_file():
            return
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and raw.get("date") == self._day_str:
                usage = raw.get("usage")
                if isinstance(usage, dict):
                    self._daily = {
                        k: {"requests": int(v.get("requests", 0)), "tokens": int(v.get("tokens", 0))}
                        for k, v in usage.items()
                        if isinstance(v, dict)
                    }
        except Exception:
            pass

    def _save_daily_locked(self) -> None:
        try:
            path = _usage_daily_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps({"date": self._day_str, "usage": self._daily}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _roll_day_locked(self) -> None:
        today = date.today().isoformat()
        if today != self._day_str:
            self._day_str = today
            self._daily.clear()

    def _prune_minute_locked(self, pid: str, now: float) -> deque[tuple[float, int]]:
        dq = self._minute_window.setdefault(pid, deque())
        cutoff = now - 60.0
        while dq and dq[0][0] < cutoff:
            dq.popleft()
        return dq

    def can_use(self, pid: str, est_tokens: int) -> tuple[bool, str]:
        limits = DEFAULT_BUDGETS.get(pid, {"rpm": 20, "tpm": 100_000, "rpd": 300})
        now = time.monotonic()
        with self._lock:
            self._roll_day_locked()
            dq = self._prune_minute_locked(pid, now)
            rpm_used = len(dq)
            tpm_used = sum(t for _, t in dq)
            rpd_used = self._daily.get(pid, {}).get("requests", 0)

            if rpm_used >= max(1, int(limits["rpm"] * BUDGET_GUARD_RATIO)):
                return False, f"proteção RPM ({rpm_used}/{limits['rpm']})"
            if (tpm_used + est_tokens) >= int(limits["tpm"] * BUDGET_GUARD_RATIO):
                return False, f"proteção TPM ({tpm_used}/{limits['tpm']})"
            if rpd_used >= max(1, int(limits["rpd"] * BUDGET_GUARD_RATIO)):
                return False, f"proteção diária ({rpd_used}/{limits['rpd']})"
            return True, ""

    def record(self, pid: str, est_tokens: int) -> None:
        now = time.monotonic()
        with self._lock:
            self._roll_day_locked()
            dq = self._prune_minute_locked(pid, now)
            dq.append((now, max(1, int(est_tokens))))
            entry = self._daily.setdefault(pid, {"requests": 0, "tokens": 0})
            entry["requests"] += 1
            entry["tokens"] += max(1, int(est_tokens))
            self._save_daily_locked()

    def snapshot(self, pid: str) -> dict[str, int]:
        limits = DEFAULT_BUDGETS.get(pid, {"rpm": 20, "tpm": 100_000, "rpd": 300})
        now = time.monotonic()
        with self._lock:
            self._roll_day_locked()
            dq = self._prune_minute_locked(pid, now)
            rpd_used = self._daily.get(pid, {}).get("requests", 0)
            tpd_used = self._daily.get(pid, {}).get("tokens", 0)
            return {
                "rpm_used": len(dq),
                "rpm_limit": limits["rpm"],
                "tpm_used": sum(t for _, t in dq),
                "tpm_limit": limits["tpm"],
                "rpd_used": rpd_used,
                "rpd_limit": limits["rpd"],
                "tpd_used": tpd_used,
            }


# =====================================================================
# NORMALIZAÇÃO DE PROVEDORES + DESCOBERTA LOCAL
# =====================================================================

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

    if not merged["gemini_lite"]["api_key"] and merged["gemini_api"]["api_key"]:
        merged["gemini_lite"]["api_key"] = merged["gemini_api"]["api_key"]

    return merged


def _discover_ollama_model(base_url: str) -> str:
    url = f"{base_url.rstrip('/')}/api/tags"
    try:
        with httpx.Client(timeout=httpx.Timeout(1.2)) as client:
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


# =====================================================================
# ROTEADOR PRINCIPAL (Sincronização Paralela + Revezamento + 8s TTFB)
# =====================================================================

class AICycleRouter:
    def __init__(self):
        self._lock = threading.Lock()
        self._cooldowns: dict[str, dict[str, Any]] = {}
        # pid -> {"online": bool, "latency_ms": int, "checked_at": float, "model": str, "note": str}
        self._health: dict[str, dict[str, Any]] = {}
        self._rr_cursor: dict[str, int] = {}
        self._bg_started = False
        self._budget = _BudgetTracker()
        self._cache = _ResponseCache()

    def reset_cooldowns(self) -> None:
        with self._lock:
            self._cooldowns.clear()

    def clear_cache(self) -> int:
        return self._cache.clear()

    def start_background_sync(
        self,
        cfg_loader: Callable[[], dict[str, Any]],
        interval_sec: int = 300,
    ) -> None:
        """Dispara sincronização paralela imediata ao iniciar e repete a cada 5 min."""
        with self._lock:
            if self._bg_started:
                return
            self._bg_started = True

        def _loop():
            while True:
                try:
                    self.sync_all_providers(cfg_loader())
                except Exception:
                    logging.debug("Erro na sincronização em segundo plano das IAs", exc_info=True)
                time.sleep(max(60, interval_sec))

        threading.Thread(target=_loop, name="vellum-ai-sync", daemon=True).start()

    def trigger_async_sync(self, app_cfg_dict: dict[str, Any]) -> None:
        threading.Thread(
            target=self.sync_all_providers,
            args=(app_cfg_dict,),
            name="vellum-ai-sync-once",
            daemon=True,
        ).start()

    def _probe_one(self, pid: str, pcfg: dict[str, str]) -> dict[str, Any]:
        t0 = time.monotonic()
        is_local = pid in ("ollama", "lmstudio", "local_openai")
        key = pcfg.get("api_key", "").strip()
        base = pcfg.get("base_url", "").strip().rstrip("/")
        model = pcfg.get("model", "").strip()

        if not is_local and not key:
            return {"online": False, "configured": False, "latency_ms": 0, "model": model, "note": "sem código"}
        if pid == "local_openai" and not model:
            return {"online": False, "configured": False, "latency_ms": 0, "model": "", "note": "sem modelo"}

        try:
            to = httpx.Timeout(1.2 if is_local else 2.8)
            with httpx.Client(timeout=to) as client:
                if pid == "ollama":
                    resp = client.get(f"{base or 'http://127.0.0.1:11434'}/api/tags")
                    if resp.status_code == 200:
                        models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
                        chosen = model or next((m for m in models if _supports_vision("ollama", m)), models[0] if models else "")
                        return {
                            "online": bool(chosen),
                            "configured": True,
                            "latency_ms": int((time.monotonic() - t0) * 1000),
                            "model": chosen,
                            "note": "pronto" if chosen else "sem modelo baixado",
                        }
                    return {"online": False, "configured": True, "latency_ms": 0, "model": model, "note": f"HTTP {resp.status_code}"}

                if pid in ("lmstudio", "local_openai"):
                    url = base if base.endswith("/models") else f"{base}/models"
                    headers = {"Authorization": f"Bearer {key}"} if key else {}
                    resp = client.get(url, headers=headers)
                    ok = resp.status_code == 200
                    return {
                        "online": ok,
                        "configured": True,
                        "latency_ms": int((time.monotonic() - t0) * 1000) if ok else 0,
                        "model": model,
                        "note": "pronto" if ok else "desligado",
                    }

                if pid in ("gemini_lite", "gemini_api"):
                    resp = client.get(f"https://generativelanguage.googleapis.com/v1beta/models?pageSize=1&key={key}")
                    ok = resp.status_code == 200
                    note = "pronto" if ok else ("código inválido" if resp.status_code in (400, 401, 403) else f"HTTP {resp.status_code}")
                    return {
                        "online": ok,
                        "configured": True,
                        "latency_ms": int((time.monotonic() - t0) * 1000) if ok else 0,
                        "model": model,
                        "note": note,
                    }

                if pid == "anthropic_api":
                    url = f"{base or 'https://api.anthropic.com'}/v1/models"
                    resp = client.get(url, headers={"x-api-key": key, "anthropic-version": "2023-06-01"})
                    ok = resp.status_code == 200
                    return {
                        "online": ok,
                        "configured": True,
                        "latency_ms": int((time.monotonic() - t0) * 1000) if ok else 0,
                        "model": model,
                        "note": "pronto" if ok else f"HTTP {resp.status_code}",
                    }

                # OpenAI, Groq, OpenRouter
                url = f"{base}/models"
                resp = client.get(url, headers={"Authorization": f"Bearer {key}"})
                ok = resp.status_code == 200
                return {
                    "online": ok,
                    "configured": True,
                    "latency_ms": int((time.monotonic() - t0) * 1000) if ok else 0,
                    "model": model,
                    "note": "pronto" if ok else f"HTTP {resp.status_code}",
                }
        except Exception:
            return {"online": False, "configured": True, "latency_ms": 0, "model": model, "note": "inacessível"}

    def sync_all_providers(self, app_cfg_dict: dict[str, Any]) -> dict[str, Any]:
        """Verifica todas as IAs em paralelo (leva ~1-2s no total)."""
        cycle_cfg = load_cycle_config()
        merged = _build_merged_providers(app_cfg_dict, cycle_cfg)
        now = time.time()
        results: dict[str, dict[str, Any]] = {}

        with ThreadPoolExecutor(max_workers=len(merged) or 1) as ex:
            futures = {ex.submit(self._probe_one, pid, pcfg): pid for pid, pcfg in merged.items()}
            for fut in as_completed(futures):
                pid = futures[fut]
                try:
                    info = fut.result()
                except Exception:
                    info = {"online": False, "configured": False, "latency_ms": 0, "model": "", "note": "erro"}
                info["checked_at"] = now
                results[pid] = info

        with self._lock:
            self._health.update(results)

        return self.get_pool_status(app_cfg_dict)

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

            with self._lock:
                health = dict(self._health.get(pid) or {})

            rem, reason = self._cooldown_remaining(pid)
            can_budget, budget_reason = self._budget.can_use(pid, 300)
            usage = self._budget.snapshot(pid)

            if pid in disabled_set:
                state = "disabled"
            elif not configured:
                state = "unconfigured"
            elif rem > 0:
                state = "cooldown"
            elif not can_budget:
                state = "budget_guard"
                reason = budget_reason
            elif health and not health.get("online", True):
                state = "offline"
                reason = health.get("note", "offline")
            else:
                state = "ready"

            items.append({
                "id": pid,
                "label": PROVIDER_LABELS.get(pid, pid),
                "model": health.get("model") or cfg.get("model", ""),
                "configured": configured,
                "online": health.get("online", None),
                "latency_ms": health.get("latency_ms", 0),
                "state": state,
                "cooldown_sec": rem,
                "reason": reason,
                "usage": usage,
            })

        return {
            "enabled": cycle_cfg["enabled"],
            "timeout_sec": cycle_cfg["timeout_sec"],
            "strategy": cycle_cfg["strategy"],
            "cache_enabled": cycle_cfg["cache_enabled"],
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
            raise CycleProviderError(f"Assistente '{provider_id}' não encontrado.", reason="auth")

        opt_img, opt_mime = optimize_image_for_llm(image_bytes)
        est_tok = estimate_tokens(prompt, bool(opt_img))
        t0 = time.monotonic()
        text = self._dispatch(provider_id, dict(pcfg), prompt, opt_img, opt_mime, timeout_sec)
        self._budget.record(provider_id, est_tok + estimate_tokens(text, False))
        return {
            "ok": True,
            "text": text,
            "used_provider": provider_id,
            "used_label": PROVIDER_LABELS.get(provider_id, provider_id),
            "used_model": pcfg.get("model", ""),
            "elapsed_sec": round(time.monotonic() - t0, 2),
            "from_cache": False,
            "attempts": [{"id": provider_id, "ok": True}],
        }

    def generate_cycle(
        self,
        app_cfg_dict: dict[str, Any],
        prompt: str,
        image_bytes: bytes = b"",
        action: str = "explain",
        language: str = "pt-BR",
    ) -> dict[str, Any]:
        cycle_cfg = load_cycle_config()
        opt_img, opt_mime = optimize_image_for_llm(image_bytes)

        # 1. Cache local (0 ms, 0 tokens)
        cache_key = self._cache.make_key(action, language, prompt, opt_img)
        if cycle_cfg["cache_enabled"]:
            cached = self._cache.get(cache_key)
            if cached:
                return {
                    "ok": True,
                    "text": cached["text"],
                    "used_provider": cached.get("used_provider", "cache"),
                    "used_label": cached.get("used_label", "Memória local"),
                    "used_model": cached.get("used_model", ""),
                    "elapsed_sec": 0.01,
                    "from_cache": True,
                    "attempts": [{"id": "cache", "label": "Cache local", "ok": True, "elapsed_sec": 0.01}],
                    "fallback_web_bridge": False,
                }

        merged = _build_merged_providers(app_cfg_dict, cycle_cfg)
        disabled_set = set(cycle_cfg["disabled"])
        timeout_sec = float(cycle_cfg["timeout_sec"])
        needs_vision = bool(opt_img)
        est_in_tokens = estimate_tokens(prompt, needs_vision)

        # 2. Monta fila ordenada conforme o perfil da tarefa
        base_profile = TASK_PROFILES.get(action, cycle_cfg["order"])
        ordered_ids = [p for p in base_profile if p in merged]
        for p in cycle_cfg["order"]:
            if p not in ordered_ids and p in merged:
                ordered_ids.append(p)

        # 3. Classifica em 3 camadas:
        #    tier_prime: online (ou não verificado) + fora de cooldown + dentro dos 80% de cota
        #    tier_guard: protegido por orçamento (80%) — usado só se ninguém do prime estiver livre
        #    tier_fallback: em cooldown ou offline no último probe — última tentativa antes da Ponte Web
        tier_prime: list[str] = []
        tier_guard: list[str] = []
        tier_fallback: list[str] = []

        for pid in ordered_ids:
            if pid in disabled_set:
                continue
            pcfg = merged[pid]
            if pid in ("ollama", "lmstudio"):
                pass
            elif pid == "local_openai":
                if not pcfg.get("model"):
                    continue
            elif not pcfg.get("api_key"):
                continue

            with self._lock:
                health = dict(self._health.get(pid) or {})

            effective_model = health.get("model") or pcfg.get("model", "")
            if needs_vision and not _supports_vision(pid, effective_model):
                continue

            rem, _ = self._cooldown_remaining(pid)
            if rem > 0:
                tier_fallback.append(pid)
                continue

            if health and health.get("online") is False:
                # Locais offline não valem esperar; nuvem que falhou no probe fica no fim
                if pid not in ("ollama", "lmstudio", "local_openai"):
                    tier_fallback.append(pid)
                continue

            can_budget, _ = self._budget.can_use(pid, est_in_tokens)
            if not can_budget:
                tier_guard.append(pid)
                continue

            tier_prime.append(pid)

        # 4. Revezamento Round-Robin entre os provedores saudáveis para distribuir tokens
        if cycle_cfg["strategy"] == "round_robin" and len(tier_prime) > 1:
            with self._lock:
                cursor = self._rr_cursor.get(action, 0) % len(tier_prime)
                self._rr_cursor[action] = cursor + 1
            tier_prime = tier_prime[cursor:] + tier_prime[:cursor]

        queue = tier_prime + tier_guard + (tier_fallback if not tier_prime and not tier_guard else [])
        attempts = []

        for pid in queue:
            pcfg = dict(merged[pid])
            label = PROVIDER_LABELS.get(pid, pid)
            t0 = time.monotonic()
            try:
                text = self._dispatch(pid, pcfg, prompt, opt_img, opt_mime, timeout_sec)
                elapsed = round(time.monotonic() - t0, 2)
                self._clear_cooldown(pid)
                self._budget.record(pid, est_in_tokens + estimate_tokens(text, False))
                with self._lock:
                    self._health[pid] = {
                        "online": True,
                        "configured": True,
                        "latency_ms": int(elapsed * 1000),
                        "model": pcfg.get("model", ""),
                        "note": "pronto",
                        "checked_at": time.time(),
                    }

                if cycle_cfg["cache_enabled"]:
                    self._cache.put(cache_key, {
                        "text": text,
                        "used_provider": pid,
                        "used_label": label,
                        "used_model": pcfg.get("model", ""),
                    })

                attempts.append({"id": pid, "label": label, "ok": True, "elapsed_sec": elapsed})
                return {
                    "ok": True,
                    "text": text,
                    "used_provider": pid,
                    "used_label": label,
                    "used_model": pcfg.get("model", ""),
                    "elapsed_sec": elapsed,
                    "from_cache": False,
                    "attempts": attempts,
                    "fallback_web_bridge": False,
                }
            except CycleProviderError as exc:
                elapsed = round(time.monotonic() - t0, 2)
                if exc.reason != "skip":
                    logging.warning("Motor IA [%s] trocando (%s em %.1fs): %s", label, exc.reason, elapsed, exc)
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
                logging.warning("Motor IA [%s] erro inesperado: %s", label, exc)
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
            "error": "Todos os assistentes automáticos estão ocupados ou descansando no momento.",
        }

    def _classify_status(self, code: int, body: str) -> CycleProviderError:
        low = body.lower()
        if code in (401, 403):
            return CycleProviderError(f"Código inválido ou sem permissão (HTTP {code})", reason="auth")
        if code in (402, 429) or "quota" in low or "credit" in low or "rate limit" in low or "resource_exhausted" in low:
            return CycleProviderError(f"Limite temporário atingido (HTTP {code})", reason="quota")
        if code == 400 and ("image" in low or "vision" in low or "multimodal" in low):
            return CycleProviderError("Modelo sem suporte a imagem; tentando próximo.", reason="skip")
        return CycleProviderError(f"Serviço ocupado (HTTP {code})", reason="busy")

    def _dispatch(
        self,
        pid: str,
        pcfg: dict[str, str],
        prompt: str,
        image_bytes: bytes,
        image_mime: str,
        first_token_timeout: float,
    ) -> str:
        image_b64 = base64.b64encode(image_bytes).decode("ascii") if image_bytes else ""
        if pid in ("gemini_lite", "gemini_api"):
            return self._stream_gemini(pcfg, prompt, image_b64, image_mime, first_token_timeout)
        if pid == "anthropic_api":
            return self._stream_anthropic(pcfg, prompt, image_b64, image_mime, first_token_timeout)
        if pid == "ollama":
            return self._stream_ollama(pcfg, prompt, image_b64, first_token_timeout)
        return self._stream_openai_compat(pid, pcfg, prompt, image_b64, image_mime, first_token_timeout)

    def _stream_gemini(self, pcfg, prompt, image_b64, image_mime, first_token_timeout) -> str:
        api_key = pcfg.get("api_key", "").strip()
        if not api_key:
            raise CycleProviderError("Código Gemini não configurado.", reason="auth")
        model = (pcfg.get("model") or "gemini-2.5-flash-lite").strip().removeprefix("models/")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse&key={api_key}"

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
            raise CycleProviderError(f"Passou de {first_token_timeout:.0f}s sem iniciar", reason="timeout") from exc
        except httpx.HTTPError as exc:
            raise CycleProviderError(f"Erro de conexão: {exc}", reason="busy") from exc

        result = "".join(chunks).strip()
        if not result:
            raise CycleProviderError("Resposta vazia do Gemini.", reason="busy")
        return result

    def _stream_openai_compat(self, pid, pcfg, prompt, image_b64, image_mime, first_token_timeout) -> str:
        is_local = pid in ("lmstudio", "local_openai")
        base = (pcfg.get("base_url") or "").strip().rstrip("/")
        if not base:
            raise CycleProviderError(f"URL ausente para {pid}", reason="auth")
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"

        api_key = pcfg.get("api_key", "").strip()
        if not is_local and not api_key:
            raise CycleProviderError(f"Código ausente para {pid}", reason="auth")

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

        payload = {"model": model, "messages": [{"role": "user", "content": content}], "stream": True}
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
            raise CycleProviderError(f"Passou de {first_token_timeout:.0f}s sem iniciar", reason="timeout") from exc
        except httpx.HTTPError as exc:
            raise CycleProviderError(f"Servidor indisponível: {exc}", reason="busy") from exc

        result = "".join(chunks).strip()
        if not result:
            raise CycleProviderError(f"Resposta vazia de {pid}", reason="busy")
        return result

    def _stream_anthropic(self, pcfg, prompt, image_b64, image_mime, first_token_timeout) -> str:
        api_key = pcfg.get("api_key", "").strip()
        if not api_key:
            raise CycleProviderError("Código Claude não configurado.", reason="auth")

        base = (pcfg.get("base_url") or "https://api.anthropic.com").strip().rstrip("/")
        url = base if base.endswith("/v1/messages") else f"{base}/v1/messages"
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}

        content: list[dict[str, Any]] = []
        if image_b64:
            content.append({"type": "image", "source": {"type": "base64", "media_type": image_mime, "data": image_b64}})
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
            raise CycleProviderError(f"Passou de {first_token_timeout:.0f}s sem iniciar", reason="timeout") from exc
        except httpx.HTTPError as exc:
            raise CycleProviderError(f"Erro de conexão Claude: {exc}", reason="busy") from exc

        result = "".join(chunks).strip()
        if not result:
            raise CycleProviderError("Resposta vazia do Claude.", reason="busy")
        return result

    def _stream_ollama(self, pcfg, prompt, image_b64, first_token_timeout) -> str:
        base = (pcfg.get("base_url") or "http://127.0.0.1:11434").strip().rstrip("/")
        model = (pcfg.get("model") or "").strip() or _discover_ollama_model(base)
        if not model:
            raise CycleProviderError("Ollama desligado ou sem modelo instalado.", reason="busy")
        pcfg["model"] = model

        user_msg: dict[str, Any] = {"role": "user", "content": prompt}
        if image_b64:
            user_msg["images"] = [image_b64]

        payload = {"model": model, "messages": [user_msg], "stream": True}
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
            raise CycleProviderError(f"Ollama passou de {first_token_timeout:.0f}s", reason="timeout") from exc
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
        return {"error": f"Cole seu código de acesso para {PROVIDER_LABELS.get(provider, provider)}."}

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
                names.sort(key=lambda n: (0 if "lite" in n.lower() else 1, n))
                return {"models": names}

            url_base = (base_url or defaults.get("base_url", "")).strip().rstrip("/")
            resp = client.get(f"{url_base}/models", headers={"Authorization": f"Bearer {key}"})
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
        "message": f"Conexão OK! {len(models)} modelos disponíveis em {PROVIDER_LABELS.get(provider, provider)}.",
        "models": models[:20],
    }


AI_CYCLE = AICycleRouter()
