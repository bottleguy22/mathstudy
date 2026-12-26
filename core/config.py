from __future__ import annotations

import copy
import json
import os
import tempfile
from dataclasses import dataclass, field
from typing import Any

from core.paths import get_config_path

DEFAULT_MODEL = "gemini-2.5-flash"
DEFAULT_PROVIDER = "ollama"

VALID_PROVIDERS = (
    "ollama",
    "lmstudio",
    "local_openai",
    "gemini_api",
    "openai_api",
    "anthropic_api",
    "web_account",
    "ai_pool",
)

WEB_SERVICE_LABELS = {
    "gemini_web": "Gemini",
    "chatgpt_web": "ChatGPT",
    "claude_web": "Claude",
}

DEFAULT_PROVIDERS: dict[str, dict[str, Any]] = {
    "ollama": {
        "base_url": "http://127.0.0.1:11434",
        "model_name": "",
    },
    "lmstudio": {
        "base_url": "http://127.0.0.1:1234/v1",
        "model_name": "",
    },
    "local_openai": {
        "base_url": "http://127.0.0.1:8080/v1",
        "api_key": "",
        "model_name": "",
    },
    "gemini_api": {
        "api_key": "",
        "model_name": DEFAULT_MODEL,
    },
    "openai_api": {
        "api_key": "",
        "model_name": "gpt-4.1-mini",
        "base_url": "https://api.openai.com/v1",
    },
    "anthropic_api": {
        "api_key": "",
        "model_name": "claude-sonnet-4-5",
        "base_url": "https://api.anthropic.com",
    },
    "web_account": {
        "service": "gemini_web",
    },
}

PROVIDER_LABELS = {
    "ollama": "Ollama",
    "lmstudio": "LM Studio",
    "local_openai": "Local OpenAI",
    "gemini_api": "Gemini API",
    "openai_api": "OpenAI API",
    "anthropic_api": "Claude API",
    "web_account": "Conta Web",
    "ai_pool": "Rodízio Automático (8s)",
}

DEFAULT_AI_POOL: dict[str, Any] = {
    "enabled": True,
    "timeout_sec": 8,
    "strategy": "priority",
    "providers": [
        {
            "id": "gemini-lite",
            "label": "Gemini Lite (Grátis)",
            "kind": "gemini",
            "model": "gemini-2.5-flash-lite",
            "api_key": "",
            "enabled": True,
        },
        {
            "id": "groq-free",
            "label": "Groq Llama 3.3 (Grátis)",
            "kind": "groq",
            "model": "llama-3.3-70b-versatile",
            "api_key": "",
            "enabled": True,
        },
        {
            "id": "openrouter-free",
            "label": "OpenRouter Grátis",
            "kind": "openrouter",
            "model": "google/gemma-3-27b-it:free",
            "api_key": "",
            "enabled": True,
        },
        {
            "id": "openai-api",
            "label": "ChatGPT (OpenAI)",
            "kind": "openai",
            "model": "gpt-4o-mini",
            "api_key": "",
            "enabled": False,
        },
        {
            "id": "claude-api",
            "label": "Claude (Anthropic)",
            "kind": "anthropic",
            "model": "claude-3-5-haiku-latest",
            "api_key": "",
            "enabled": False,
        },
        {
            "id": "ollama-local",
            "label": "Ollama Local (Sem internet)",
            "kind": "ollama",
            "model": "qwen2.5:7b",
            "base_url": "http://127.0.0.1:11434",
            "enabled": True,
        },
        {
            "id": "web-free-chatgpt",
            "label": "ChatGPT / Gemini / Claude Web (Grátis)",
            "kind": "web_bridge",
            "target": "chatgpt",
            "enabled": True,
        },
    ],
}

_CONFIG_KEYS = {
    "provider",
    "api_key",
    "model_name",
    "providers",
    "lean_workspace",
    "auto_explain_on_select",
    "lean_max_retries",
    "ai_pool",
    "active_label",
}


def _merge_ai_pool(
    raw: dict[str, Any] | None,
    base: dict[str, Any] | None = None,
) -> dict[str, Any]:
    merged = copy.deepcopy(base if isinstance(base, dict) else DEFAULT_AI_POOL)
    if isinstance(raw, dict):
        merged.update(copy.deepcopy(raw))

    enabled = merged.get("enabled", True)
    merged["enabled"] = enabled if isinstance(enabled, bool) else bool(enabled)
    try:
        timeout_sec = float(merged.get("timeout_sec", 8))
    except (TypeError, ValueError):
        timeout_sec = 8.0
    merged["timeout_sec"] = max(0.1, min(timeout_sec, 30.0))
    if merged.get("strategy") not in ("priority", "round_robin"):
        merged["strategy"] = "priority"
    pool_providers = merged.get("providers")
    if not isinstance(pool_providers, list):
        pool_providers = copy.deepcopy(DEFAULT_AI_POOL["providers"])
    merged["providers"] = [copy.deepcopy(item) for item in pool_providers if isinstance(item, dict)]
    return merged


def _merge_extra_config(
    raw: dict[str, Any],
    base: dict[str, Any] | None = None,
) -> dict[str, Any]:
    merged = copy.deepcopy(base) if isinstance(base, dict) else {}
    for key, value in raw.items():
        if key not in _CONFIG_KEYS:
            merged[key] = copy.deepcopy(value)
    return merged


def _config_file() -> str:
    return str(get_config_path())


def _extract_provider_field(incoming: dict[str, Any], field_name: str) -> str | None:
    if field_name in incoming and incoming[field_name] is not None:
        return str(incoming[field_name]).strip()
    if field_name == "model_name" and "model" in incoming and incoming["model"] is not None:
        return str(incoming["model"]).strip()
    return None


def _merge_providers(raw: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    merged = copy.deepcopy(DEFAULT_PROVIDERS)
    if not isinstance(raw, dict):
        return merged
    for key, defaults in DEFAULT_PROVIDERS.items():
        incoming = raw.get(key)
        if isinstance(incoming, dict):
            for field_name in defaults:
                val = _extract_provider_field(incoming, field_name)
                if val is not None:
                    merged[key][field_name] = val
    return merged


@dataclass
class AppConfig:
    provider: str = DEFAULT_PROVIDER
    api_key: str = ""
    model_name: str = DEFAULT_MODEL
    providers: dict[str, dict[str, Any]] = field(
        default_factory=lambda: copy.deepcopy(DEFAULT_PROVIDERS)
    )
    lean_workspace: str = ""
    auto_explain_on_select: bool = True
    lean_max_retries: int = 4
    ai_pool: dict[str, Any] = field(default_factory=lambda: copy.deepcopy(DEFAULT_AI_POOL))
    extra_config: dict[str, Any] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        self.providers = _merge_providers(self.providers)
        self.ai_pool = _merge_ai_pool(self.ai_pool)

        if self.provider in WEB_SERVICE_LABELS:
            self.providers["web_account"]["service"] = self.provider
            self.provider = "web_account"
        elif self.provider not in VALID_PROVIDERS:
            self.provider = DEFAULT_PROVIDER

        gemini_cfg = self.providers["gemini_api"]
        if self.api_key and not gemini_cfg.get("api_key"):
            gemini_cfg["api_key"] = self.api_key.strip()
        if self.model_name and not gemini_cfg.get("model_name"):
            gemini_cfg["model_name"] = self.model_name.strip()

        self.api_key = gemini_cfg.get("api_key", "")
        self.model_name = gemini_cfg.get("model_name", DEFAULT_MODEL) or DEFAULT_MODEL
        gemini_cfg["model_name"] = self.model_name

        if self.providers["web_account"].get("service") not in WEB_SERVICE_LABELS:
            self.providers["web_account"]["service"] = "gemini_web"

        try:
            retries = int(self.lean_max_retries)
        except (TypeError, ValueError):
            retries = 4
        self.lean_max_retries = max(1, min(8, retries))
        self.lean_workspace = str(self.lean_workspace or "").strip()
        self.auto_explain_on_select = bool(self.auto_explain_on_select)

    def get_provider_config(self, provider_name: str | None = None) -> dict[str, Any]:
        target = provider_name or self.provider
        if target in WEB_SERVICE_LABELS:
            cfg = copy.deepcopy(self.providers["web_account"])
            cfg["service"] = target
            return cfg
        if target not in self.providers:
            target = DEFAULT_PROVIDER
        return copy.deepcopy(self.providers[target])

    def active_label(self) -> str:
        if self.provider == "ai_pool":
            return PROVIDER_LABELS["ai_pool"]
        base = PROVIDER_LABELS.get(self.provider, self.provider)
        pcfg = self.get_provider_config()
        if self.provider == "web_account":
            svc = WEB_SERVICE_LABELS.get(pcfg.get("service", "gemini_web"), "Gemini")
            return f"{base} · {svc}"
        model = (pcfg.get("model_name") or "").strip()
        if not model:
            return f"{base} · auto" if self.provider in ("ollama", "lmstudio", "local_openai") else base
        short = model if len(model) <= 26 else model[:24] + "…"
        return f"{base} · {short}"

    def to_dict(self) -> dict[str, Any]:
        gemini_cfg = self.providers.get("gemini_api", {})
        result = copy.deepcopy(self.extra_config)
        result.update({
            "provider": self.provider,
            "api_key": gemini_cfg.get("api_key", self.api_key),
            "model_name": gemini_cfg.get("model_name", self.model_name) or DEFAULT_MODEL,
            "providers": copy.deepcopy(self.providers),
            "lean_workspace": self.lean_workspace,
            "auto_explain_on_select": self.auto_explain_on_select,
            "lean_max_retries": self.lean_max_retries,
            "ai_pool": copy.deepcopy(self.ai_pool),
            "active_label": self.active_label(),
        })
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None, base: "AppConfig | None" = None) -> "AppConfig":
        data = data if isinstance(data, dict) else {}
        base_providers = (
            copy.deepcopy(base.providers)
            if base is not None
            else copy.deepcopy(DEFAULT_PROVIDERS)
        )

        incoming_providers = data.get("providers")
        has_providers_map = isinstance(incoming_providers, dict)
        if has_providers_map:
            for key in DEFAULT_PROVIDERS:
                incoming_item = incoming_providers.get(key)
                if isinstance(incoming_item, dict):
                    for f_name in DEFAULT_PROVIDERS[key]:
                        val = _extract_provider_field(incoming_item, f_name)
                        if val is not None:
                            base_providers[key][f_name] = val

        # Migração apenas para config.json legado (sem o mapa "providers")
        if not has_providers_map:
            if "api_key" in data:
                base_providers["gemini_api"]["api_key"] = str(data.get("api_key") or "").strip()
            if "model_name" in data:
                raw_model = str(data.get("model_name") or "").strip()
                if raw_model:
                    base_providers["gemini_api"]["model_name"] = raw_model

        raw_provider = str(
            data.get("provider")
            or data.get("active_provider")
            or (base.provider if base else DEFAULT_PROVIDER)
        ).strip()

        if raw_provider in WEB_SERVICE_LABELS:
            provider = "web_account"
            base_providers["web_account"]["service"] = raw_provider
        elif raw_provider in VALID_PROVIDERS:
            provider = raw_provider
        else:
            provider = DEFAULT_PROVIDER

        lean_ws = (
            data.get("lean_workspace")
            if "lean_workspace" in data
            else (base.lean_workspace if base else "")
        )
        auto_exp = (
            data.get("auto_explain_on_select")
            if "auto_explain_on_select" in data
            else (base.auto_explain_on_select if base else True)
        )
        retries = (
            data.get("lean_max_retries")
            if "lean_max_retries" in data
            else (base.lean_max_retries if base else 4)
        )

        return cls(
            provider=provider,
            api_key=base_providers["gemini_api"].get("api_key", ""),
            model_name=base_providers["gemini_api"].get("model_name", DEFAULT_MODEL),
            providers=base_providers,
            lean_workspace=str(lean_ws or "").strip(),
            auto_explain_on_select=bool(auto_exp),
            lean_max_retries=retries,
            ai_pool=_merge_ai_pool(
                data.get("ai_pool") if isinstance(data.get("ai_pool"), dict) else None,
                base.ai_pool if base else None,
            ),
            extra_config=_merge_extra_config(
                data,
                base.extra_config if base else None,
            ),
        )

    @classmethod
    def load(cls, path: str | os.PathLike[str] | None = None) -> "AppConfig":
        config_path = os.fspath(path) if path is not None else _config_file()
        if not os.path.isfile(config_path):
            return cls()
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return cls.from_dict(data)
        except (OSError, json.JSONDecodeError, ValueError):
            return cls()

    def save(self, path: str | os.PathLike[str] | None = None) -> None:
        config_path = os.path.abspath(os.fspath(path) if path is not None else _config_file())
        parent = os.path.dirname(config_path)
        os.makedirs(parent, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(
            prefix=f".{os.path.basename(config_path)}.",
            suffix=".tmp",
            dir=parent,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                payload = self.to_dict()
                payload.pop("active_label", None)
                json.dump(payload, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_path, config_path)
        except BaseException:
            try:
                os.unlink(temp_path)
            except FileNotFoundError:
                pass
            raise