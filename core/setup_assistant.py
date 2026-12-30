"""
core/setup_assistant.py — Assistente de configuração automática e zero-fricção do Vellum.
Detecta ambiente (RAM, Ollama, LM Studio, chaves de ambiente), instala Ollama no Windows
e aplica uma configuração padronizada já integrada ao Ciclo Automático (8s).
"""

from __future__ import annotations

import ctypes
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import uuid
from typing import Any

import httpx

from core.ai_cycle import (
    AI_CYCLE,
    DEFAULT_EXTRA_PROVIDERS,
    PROVIDER_LABELS,
    load_cycle_config,
    save_cycle_config,
    test_extra_provider_connection,
)
from core.config import AppConfig
from core.llm_service import test_provider_connection

OLLAMA_SETUP_URL = "https://ollama.com/download/OllamaSetup.exe"
OLLAMA_WELCOME_MODEL = "qwen2.5vl:7b"
_INSTALL_LOCK = threading.Lock()
_INSTALL_JOBS: dict[str, dict[str, Any]] = {}


def _get_system_ram_gb() -> float:
    try:
        if sys.platform == "win32":
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return round(stat.ullTotalPhys / (1024 ** 3), 1)
        elif hasattr(os, "sysconf"):
            pages = os.sysconf("SC_PHYS_PAGES")
            size = os.sysconf("SC_PAGE_SIZE")
            return round((pages * size) / (1024 ** 3), 1)
    except Exception:
        pass
    return 0.0


def _probe_ollama(base_url: str = "http://127.0.0.1:11434") -> dict[str, Any]:
    info = {
        "installed_cli": bool(shutil.which("ollama")),
        "running": False,
        "models": [],
        "recommended_model": "",
        "has_vision_model": False,
    }
    try:
        with httpx.Client(timeout=httpx.Timeout(1.2)) as client:
            resp = client.get(f"{base_url.rstrip('/')}/api/tags")
            if resp.status_code == 200:
                info["running"] = True
                models = [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
                info["models"] = models
                vision = [
                    m for m in models
                    if any(t in m.lower() for t in ("vl", "vision", "gemma3", "llava", "minicpm", "pixtral"))
                ]
                info["has_vision_model"] = bool(vision)
                if "qwen2.5vl:7b" in models:
                    info["recommended_model"] = "qwen2.5vl:7b"
                elif vision:
                    info["recommended_model"] = vision[0]
                elif models:
                    info["recommended_model"] = models[0]
    except Exception:
        pass
    return info


def _probe_lmstudio(base_url: str = "http://127.0.0.1:1234/v1") -> dict[str, Any]:
    info = {"running": False, "models": []}
    try:
        with httpx.Client(timeout=httpx.Timeout(1.0)) as client:
            resp = client.get(f"{base_url.rstrip('/')}/models")
            if resp.status_code == 200:
                info["running"] = True
                info["models"] = [m.get("id", "") for m in resp.json().get("data", []) if m.get("id")]
    except Exception:
        pass
    return info


def detect_key_provider(raw_key: str) -> dict[str, str] | None:
    """Identifica automaticamente qual serviço pertence à chave colada pelo usuário."""
    key = (raw_key or "").strip()
    if not key:
        return None
    if key.startswith("AIza"):
        return {
            "provider": "gemini_api",
            "label": "Google Gemini (Lite + Flash Grátis)",
            "model": "gemini-2.5-flash",
            "lite_model": "gemini-2.5-flash-lite",
        }
    if key.startswith("gsk_"):
        return {
            "provider": "groq_api",
            "label": "Groq (Grátis e Ultra-Rápido)",
            "model": DEFAULT_EXTRA_PROVIDERS["groq_api"]["model"],
        }
    if key.startswith("sk-or-"):
        return {
            "provider": "openrouter_api",
            "label": "OpenRouter (:free)",
            "model": DEFAULT_EXTRA_PROVIDERS["openrouter_api"]["model"],
        }
    if key.startswith("sk-ant-"):
        return {
            "provider": "anthropic_api",
            "label": "Anthropic Claude",
            "model": "claude-sonnet-4-20250514",
        }
    if key.startswith("sk-"):
        return {
            "provider": "openai_api",
            "label": "OpenAI ChatGPT",
            "model": "gpt-4o-mini",
        }
    return None


def _summarize_connected(cfg: AppConfig, ollama_info: dict[str, Any]) -> list[dict[str, Any]]:
    cfg_dict = cfg.to_dict()
    cycle_cfg = load_cycle_config()
    raw_p = cfg_dict.get("providers") or {}
    extra = cycle_cfg.get("extra_providers") or {}

    has_gemini = bool(
        (raw_p.get("gemini_api") or {}).get("api_key")
        or cfg_dict.get("api_key")
        or (extra.get("gemini_lite") or {}).get("api_key")
    )
    has_groq = bool((extra.get("groq_api") or {}).get("api_key"))
    has_openrouter = bool((extra.get("openrouter_api") or {}).get("api_key"))
    has_openai = bool((raw_p.get("openai_api") or {}).get("api_key"))
    has_claude = bool((raw_p.get("anthropic_api") or {}).get("api_key"))
    has_ollama = bool(ollama_info.get("running") and ollama_info.get("models"))

    return [
        {"id": "gemini_lite", "name": "Google Gemini (Grátis)", "connected": has_gemini, "kind": "free_cloud"},
        {"id": "groq_api", "name": "Groq Rápido (Grátis)", "connected": has_groq, "kind": "free_cloud"},
        {"id": "openrouter_api", "name": "OpenRouter (:free)", "connected": has_openrouter, "kind": "free_cloud"},
        {"id": "ollama", "name": "No meu computador (Offline)", "connected": has_ollama, "kind": "local"},
        {"id": "openai_api", "name": "ChatGPT (OpenAI)", "connected": has_openai, "kind": "paid_cloud"},
        {"id": "anthropic_api", "name": "Claude (Anthropic)", "connected": has_claude, "kind": "paid_cloud"},
    ]


def _has_any_cloud_key(cfg_dict: dict[str, Any], extra: dict[str, Any]) -> bool:
    raw_p = cfg_dict.get("providers") or {}
    return bool(
        cfg_dict.get("api_key")
        or any((raw_p.get(pid) or {}).get("api_key") for pid in ("gemini_api", "openai_api", "anthropic_api"))
        or any((extra.get(pid) or {}).get("api_key") for pid in ("gemini_lite", "groq_api", "openrouter_api"))
    )


def probe_environment(cfg: AppConfig) -> dict[str, Any]:
    ram_gb = _get_system_ram_gb()
    ollama = _probe_ollama()
    lmstudio = _probe_lmstudio()
    has_winget = sys.platform == "win32" and bool(shutil.which("winget"))

    env_keys = []
    for env_name, prov_id in (
        ("GEMINI_API_KEY", "gemini_api"),
        ("GOOGLE_API_KEY", "gemini_api"),
        ("GROQ_API_KEY", "groq_api"),
        ("OPENROUTER_API_KEY", "openrouter_api"),
        ("OPENAI_API_KEY", "openai_api"),
        ("ANTHROPIC_API_KEY", "anthropic_api"),
    ):
        val = (os.environ.get(env_name) or "").strip()
        if val:
            env_keys.append({"env": env_name, "provider": prov_id})

    cfg_dict = cfg.to_dict()
    cycle_cfg = load_cycle_config()
    has_saved_cloud = _has_any_cloud_key(cfg_dict, cycle_cfg.get("extra_providers") or {})

    if ollama["running"] and ollama["has_vision_model"]:
        recommended = "local_ready"
    elif has_saved_cloud or env_keys:
        recommended = "cloud_ready"
    elif ram_gb >= 12.0 or (ram_gb == 0.0 and ollama["installed_cli"]):
        recommended = "local_install"
    else:
        recommended = "cloud_free"

    return {
        "ram_gb": ram_gb,
        "local_supported": ram_gb == 0.0 or ram_gb >= 7.5,
        "has_winget": has_winget,
        "is_windows": sys.platform == "win32",
        "ollama": ollama,
        "ollama_welcome_model": OLLAMA_WELCOME_MODEL,
        "lmstudio": lmstudio,
        "env_keys_found": env_keys,
        "has_saved_cloud": has_saved_cloud,
        "cycle_enabled": bool(cycle_cfg.get("enabled")),
        "recommended_path": recommended,
        "connected_services": _summarize_connected(cfg, ollama),
        "pool_status": AI_CYCLE.get_pool_status(cfg_dict),
    }


def _update_install_job(job_id: str, **updates) -> None:
    with _INSTALL_LOCK:
        job = _INSTALL_JOBS.get(job_id)
        if job is not None:
            job.update(updates)
            job["updated_at"] = time.time()


def _wait_for_ollama_ready(timeout_sec: int = 35) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if _probe_ollama()["running"]:
            return True
        time.sleep(1.5)
    return False


def _run_ollama_auto_install(job_id: str) -> None:
    try:
        # 1. Se já está rodando, termina na hora
        if _probe_ollama()["running"]:
            _update_install_job(job_id, status="complete", progress=100, message="Motor local já está ativo e pronto.")
            return

        # 2. Se já está instalado no PC mas desligado, apenas inicia o serviço
        if shutil.which("ollama"):
            _update_install_job(job_id, status="installing", progress=45, message="Iniciando o motor local Ollama...")
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=creationflags)
            if _wait_for_ollama_ready(20):
                _update_install_job(job_id, status="complete", progress=100, message="Ollama iniciado com sucesso.")
                return

        if sys.platform != "win32":
            _update_install_job(
                job_id,
                status="error",
                message="Instalação automática suportada apenas no Windows. Baixe em ollama.com/download.",
            )
            return

        # 3. Tenta instalação silenciosa via winget (nativo no Windows 10/11)
        if shutil.which("winget"):
            _update_install_job(job_id, status="installing", progress=25, message="Instalando Ollama automaticamente via Windows (winget)...")
            proc = subprocess.run(
                [
                    "winget", "install", "-e", "--id", "Ollama.Ollama",
                    "--accept-source-agreements", "--accept-package-agreements", "--silent",
                ],
                capture_output=True,
                text=True,
                timeout=300,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if proc.returncode == 0 and _wait_for_ollama_ready(30):
                _update_install_job(job_id, status="complete", progress=100, message="Ollama instalado e pronto!")
                return

        # 4. Fallback: baixa OllamaSetup.exe oficial e executa em modo silencioso
        _update_install_job(job_id, status="downloading", progress=15, message="Baixando instalador oficial do Ollama...")
        tmp_exe = os.path.join(tempfile.gettempdir(), "Vellum_OllamaSetup.exe")
        req = urllib.request.Request(OLLAMA_SETUP_URL, headers={"User-Agent": "Vellum/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_exe, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if total > 0:
                    pct = 15 + int((downloaded / total) * 55)
                    _update_install_job(job_id, status="downloading", progress=min(70, pct), message=f"Baixando instalador oficial ({min(100, int(downloaded * 100 / total))}%)...")

        _update_install_job(job_id, status="installing", progress=78, message="Concluindo instalação do Ollama...")
        subprocess.run([tmp_exe, "/VERYSILENT", "/NORESTART"], timeout=240)

        if _wait_for_ollama_ready(35):
            _update_install_job(job_id, status="complete", progress=100, message="Ollama instalado e ativo!")
        else:
            _update_install_job(
                job_id,
                status="error",
                message="Instalação finalizada, mas o Ollama ainda está iniciando. Clique em 'Verificar novamente' em alguns segundos.",
            )
    except Exception as exc:
        logging.exception("Falha ao instalar Ollama automaticamente")
        _update_install_job(job_id, status="error", message=f"Não foi possível concluir a instalação automática: {exc}")


def start_ollama_auto_install() -> dict[str, Any]:
    now = time.time()
    with _INSTALL_LOCK:
        expired = [
            jid
            for jid, job in _INSTALL_JOBS.items()
            if job.get("status") in ("complete", "error") and now - job.get("updated_at", now) > 3600
        ]
        for jid in expired:
            _INSTALL_JOBS.pop(jid, None)

        for job_id, job in _INSTALL_JOBS.items():
            if job.get("status") in ("starting", "downloading", "installing"):
                return {"job_id": job_id, "status": job["status"]}

        job_id = uuid.uuid4().hex
        _INSTALL_JOBS[job_id] = {
            "job_id": job_id,
            "status": "starting",
            "progress": 5,
            "message": "Preparando instalação automática...",
            "updated_at": now,
        }
    threading.Thread(target=_run_ollama_auto_install, args=(job_id,), daemon=True).start()
    return {"job_id": job_id, "status": "starting"}


def get_ollama_install_status(job_id: str) -> dict[str, Any] | None:
    with _INSTALL_LOCK:
        job = _INSTALL_JOBS.get(job_id)
        return dict(job) if job else None


def apply_standard_setup(cfg: AppConfig, payload: dict[str, Any]) -> dict[str, Any]:
    mode = str(payload.get("mode") or "").strip()
    cfg_dict = cfg.to_dict()
    providers = dict(cfg_dict.get("providers") or {})
    cycle_cfg = load_cycle_config()
    extra = dict(cycle_cfg["extra_providers"])

    if mode == "smart_key":
        raw_key = str(payload.get("api_key") or "").strip()
        detected = detect_key_provider(raw_key)
        if not detected:
            return {
                "ok": False,
                "error": "Código não reconhecido. Copie a chave completa (ex: começa com AIza, gsk_, sk-or- ou sk-).",
            }

        pid = detected["provider"]
        if pid in ("groq_api", "openrouter_api"):
            test_res = test_extra_provider_connection(pid, api_key=raw_key, app_cfg_dict=cfg_dict)
        else:
            test_res = test_provider_connection(provider=pid, api_key=raw_key, model_name=detected["model"])

        if test_res.get("error") or test_res.get("ok") is False:
            return {
                "ok": False,
                "error": f"Chave recusada ({detected['label']}): {test_res.get('error') or test_res.get('message')}",
            }

        if pid == "gemini_api":
            providers["gemini_api"] = {**(providers.get("gemini_api") or {}), "api_key": raw_key, "model": detected["model"]}
            extra["gemini_lite"] = {**extra["gemini_lite"], "api_key": raw_key, "model": detected["lite_model"]}
        elif pid in ("groq_api", "openrouter_api"):
            extra[pid] = {**extra[pid], "api_key": raw_key, "model": detected["model"]}
        else:
            providers[pid] = {**(providers.get(pid) or {}), "api_key": raw_key, "model": detected["model"]}

        ollama = _probe_ollama()
        if ollama["running"] and ollama["recommended_model"]:
            providers["ollama"] = {**(providers.get("ollama") or {}), "model": ollama["recommended_model"]}

        new_cfg = AppConfig.from_dict(
            {
                **cfg_dict,
                "provider": "gemini_api" if pid == "gemini_api" else cfg.provider,
                "providers": providers,
                "api_key": raw_key if pid == "gemini_api" else cfg_dict.get("api_key", ""),
                "auto_explain_on_select": True,
            },
            base=cfg,
        )
        new_cfg.save()
        save_cycle_config({
            "enabled": True,
            "timeout_sec": 8,
            "fallback_web_service": str(payload.get("fallback_web_service") or "gemini_web"),
            "extra_providers": extra,
        })
        AI_CYCLE.reset_cooldowns()
        AI_CYCLE.trigger_async_sync(new_cfg.to_dict())
        return {
            "ok": True,
            "summary": f"{detected['label']} conectado! Ciclo Automático (8s) ativado.",
            "detected": detected,
            "active_provider": "auto_cycle",
            "connected_services": _summarize_connected(new_cfg, ollama),
        }

    if mode == "local_auto":
        ollama = _probe_ollama()
        model = str(payload.get("model") or ollama.get("recommended_model") or OLLAMA_WELCOME_MODEL).strip()
        providers["ollama"] = {
            **(providers.get("ollama") or {}),
            "base_url": "http://127.0.0.1:11434",
            "model": model,
        }
        new_cfg = AppConfig.from_dict(
            {
                **cfg_dict,
                "provider": "ollama",
                "providers": providers,
                "model_name": model,
                "auto_explain_on_select": True,
            },
            base=cfg,
        )
        new_cfg.save()
        has_cloud = _has_any_cloud_key(new_cfg.to_dict(), extra)
        use_cycle = bool(payload["enable_cycle"]) if "enable_cycle" in payload else has_cloud
        save_cycle_config({"enabled": use_cycle, "timeout_sec": 8})
        AI_CYCLE.reset_cooldowns()
        AI_CYCLE.trigger_async_sync(new_cfg.to_dict())
        return {
            "ok": True,
            "summary": (
                f"IA local ({model}) integrada ao Ciclo Automático (8s)!"
                if use_cycle
                else f"IA local configurada com {model}. Tudo pronto para estudar offline!"
            ),
            "active_provider": "auto_cycle" if use_cycle else "ollama",
            "connected_services": _summarize_connected(new_cfg, ollama),
        }

    if mode == "web_free":
        service = str(payload.get("web_service") or "gemini_web").strip()
        if service not in ("gemini_web", "chatgpt_web", "claude_web"):
            service = "gemini_web"
        providers["web_account"] = {**(providers.get("web_account") or {}), "service": service}
        new_cfg = AppConfig.from_dict(
            {
                **cfg_dict,
                "provider": "web_account",
                "providers": providers,
                "auto_explain_on_select": True,
            },
            base=cfg,
        )
        new_cfg.save()
        save_cycle_config({"enabled": False, "fallback_web_service": service})
        return {
            "ok": True,
            "summary": "Modo Conta do Navegador ativado — sem instalar nada e sem criar chaves.",
            "active_provider": service,
            "connected_services": _summarize_connected(new_cfg, _probe_ollama()),
        }

    if mode == "import_env":
        imported = []
        env_map = [
            ("GEMINI_API_KEY", "gemini_api"),
            ("GOOGLE_API_KEY", "gemini_api"),
            ("GROQ_API_KEY", "groq_api"),
            ("OPENROUTER_API_KEY", "openrouter_api"),
            ("OPENAI_API_KEY", "openai_api"),
            ("ANTHROPIC_API_KEY", "anthropic_api"),
        ]
        for env_name, pid in env_map:
            val = (os.environ.get(env_name) or "").strip()
            if not val:
                continue
            if pid == "gemini_api":
                providers["gemini_api"] = {**(providers.get("gemini_api") or {}), "api_key": val, "model": "gemini-2.5-flash"}
                extra["gemini_lite"] = {**extra["gemini_lite"], "api_key": val}
            elif pid in ("groq_api", "openrouter_api"):
                extra[pid] = {**extra[pid], "api_key": val}
            else:
                providers[pid] = {**(providers.get(pid) or {}), "api_key": val}
            imported.append(pid)

        if not imported:
            return {
                "ok": False,
                "error": "Nenhuma chave de API encontrada nas variáveis de ambiente do sistema.",
            }

        new_cfg = AppConfig.from_dict({**cfg_dict, "providers": providers, "auto_explain_on_select": True}, base=cfg)
        new_cfg.save()
        save_cycle_config({"enabled": True, "timeout_sec": 8, "extra_providers": extra})
        AI_CYCLE.reset_cooldowns()
        AI_CYCLE.trigger_async_sync(new_cfg.to_dict())
        return {
            "ok": True,
            "summary": f"{len(set(imported))} serviço(s) importado(s) automaticamente no Ciclo (8s).",
            "active_provider": "auto_cycle",
            "connected_services": _summarize_connected(new_cfg, _probe_ollama()),
        }

    return {"ok": False, "error": "Modo de configuração inválido."}
