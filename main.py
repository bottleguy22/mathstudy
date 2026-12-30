import base64
import json
import logging
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from urllib.parse import parse_qs, urlsplit

from ai_router import AI_ROUTER
from core.config import AppConfig
from core.latex_renderer import markdown_latex_to_html
from core.url_safety import UnsafeBaseUrl, validate_base_url
from core.lean_runner import build_lean_web_url, contains_lean_sorry, get_lean_status_summary
from core.paths import (
    get_cache_dir,
    get_config_path,
    get_log_path,
    get_profile_dir,
    get_resource_root,
    get_web_dir,
)
from core.pdf_exporter import (
    find_chromium_executable,
    get_print_job,
    render_html_to_pdf_bytes,
    sanitize_pdf_filename,
)
from core.llm_service import (
    LLMService,
    SYSTEM_PROMPT,
    WEB_SERVICES,
    build_web_bridge_html,
    build_web_prompt,
    extract_lean_code,
    get_web_service_url,
    list_models_for_provider,
    test_provider_connection,
    verify_lean_code,
    normalize_language,
)
from core.tex_exporter import export_session_to_tex
from core.ai_cycle import (
    AI_CYCLE,
    EXTRA_CYCLE_PROVIDERS,
    list_extra_provider_models,
    load_cycle_config,
    save_cycle_config,
    test_extra_provider_connection,
    trim_history_text,
)
from core.setup_assistant import (
    apply_standard_setup,
    get_ollama_install_status,
    probe_environment,
    start_ollama_auto_install,
)

WEB_DIR = str(get_web_dir())
STATIC_MIME_TYPES = {
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml; charset=utf-8",
    ".png": "image/png",
    ".ico": "image/x-icon",
}
WEB_INDEX = os.path.join(WEB_DIR, "index.html")
ICON_ICO = os.path.join(WEB_DIR, "icon.ico")
ICON_PNG = os.path.join(WEB_DIR, "icon-256.png")
ICON_SVG = os.path.join(get_resource_root(), "assets", "vellum-icon.svg")
CACHE_DIR = str(get_cache_dir())
VENDOR_CACHE_DIR = CACHE_DIR
OLLAMA_WELCOME_MODEL = "qwen2.5vl:7b"
_OLLAMA_PULL_LOCK = threading.Lock()
_OLLAMA_PULL_JOBS: dict[str, dict] = {}
PDF_WORKER_URLS = [
    "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js",
    "https://cdn.jsdelivr.net/npm/pdfjs-dist@3.11.174/build/pdf.worker.min.js",
]

APP_MANIFEST = json.dumps(
    {
        "name": "Vellum",
        "short_name": "Vellum",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#1B2B40",
        "theme_color": "#263B55",
        "icons": [
            {"src": "/assets/vellum-icon-256.png", "sizes": "256x256", "type": "image/png"},
            {"src": "/assets/vellum-icon.svg", "sizes": "any", "type": "image/svg+xml"},
        ],
    },
    ensure_ascii=False,
).encode("utf-8")


def _decode_data_url(data_url: str) -> bytes:
    if "," in data_url:
        _, b64 = data_url.split(",", 1)
    else:
        b64 = data_url
    return base64.b64decode(b64)


def _resolved_ai_pool_providers(cfg: AppConfig) -> list[dict]:
    legacy_provider_ids = {
        "gemini": "gemini_api",
        "openai": "openai_api",
        "anthropic": "anthropic_api",
        "ollama": "ollama",
        "lmstudio": "lmstudio",
        "local_openai": "local_openai",
    }
    resolved = []
    for item in cfg.ai_pool.get("providers", []):
        if not isinstance(item, dict):
            continue
        provider = dict(item)
        kind = str(provider.get("kind") or "").lower()
        legacy = cfg.providers.get(legacy_provider_ids.get(kind, ""), {})
        if not str(provider.get("api_key") or "").strip() and legacy.get("api_key"):
            provider["api_key"] = legacy["api_key"]
        if not str(provider.get("base_url") or "").strip() and legacy.get("base_url"):
            provider["base_url"] = legacy["base_url"]
        if not str(provider.get("model") or "").strip():
            provider["model"] = legacy.get("model_name") or legacy.get("model") or ""
        resolved.append(provider)
    return resolved


def _get_pdf_worker_bytes() -> bytes:
    os.makedirs(VENDOR_CACHE_DIR, exist_ok=True)
    cache_file = os.path.join(VENDOR_CACHE_DIR, "pdf.worker.min.js")
    if os.path.isfile(cache_file) and os.path.getsize(cache_file) > 10000:
        with open(cache_file, "rb") as f:
            return f.read()

    last_err = None
    for url in PDF_WORKER_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Vellum/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
            if len(data) > 10000:
                with open(cache_file, "wb") as f:
                    f.write(data)
                return data
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Nao foi possivel baixar pdf.worker.min.js: {last_err}")


def _update_ollama_pull_job(job_id: str, **updates) -> None:
    with _OLLAMA_PULL_LOCK:
        job = _OLLAMA_PULL_JOBS.get(job_id)
        if job is not None:
            job.update(updates)
            job["updated_at"] = time.time()


def _run_ollama_model_pull(job_id: str) -> None:
    _update_ollama_pull_job(job_id, status="pulling", message="Conectando ao Ollama...")
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/pull",
        data=json.dumps({"name": OLLAMA_WELCOME_MODEL, "stream": True}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    progress = 0
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            for line in response:
                if not line.strip():
                    continue
                item = json.loads(line.decode("utf-8"))
                if item.get("error"):
                    raise RuntimeError(str(item["error"]))
                total = item.get("total")
                completed = item.get("completed")
                if isinstance(total, (int, float)) and total > 0 and isinstance(completed, (int, float)):
                    progress = max(progress, min(99, int(completed * 100 / total)))
                _update_ollama_pull_job(
                    job_id,
                    status="pulling",
                    progress=progress,
                    message=str(item.get("status") or "Baixando modelo..."),
                )
        _update_ollama_pull_job(
            job_id,
            status="complete",
            progress=100,
            message=f"{OLLAMA_WELCOME_MODEL} instalado e pronto para uso.",
        )
    except Exception as exc:
        logging.exception("Falha ao instalar o modelo Ollama recomendado")
        _update_ollama_pull_job(
            job_id,
            status="error",
            message=f"Não foi possível instalar o modelo: {exc}",
        )


def _new_ollama_pull_job() -> tuple[dict, bool]:
    now = time.time()
    with _OLLAMA_PULL_LOCK:
        expired = [
            job_id
            for job_id, job in _OLLAMA_PULL_JOBS.items()
            if job.get("status") in ("complete", "error") and now - job.get("updated_at", now) > 3600
        ]
        for job_id in expired:
            _OLLAMA_PULL_JOBS.pop(job_id, None)

        for job_id, job in _OLLAMA_PULL_JOBS.items():
            if job.get("status") in ("starting", "pulling"):
                return {"job_id": job_id, "model": OLLAMA_WELCOME_MODEL}, False

        job_id = uuid.uuid4().hex
        _OLLAMA_PULL_JOBS[job_id] = {
            "job_id": job_id,
            "model": OLLAMA_WELCOME_MODEL,
            "status": "starting",
            "progress": 0,
            "message": "Preparando a instalação...",
            "updated_at": now,
        }
        return {"job_id": job_id, "model": OLLAMA_WELCOME_MODEL}, True


def _web_bridge_response(
    cfg: AppConfig,
    action: str,
    service_override: str | None = None,
    language: str = "pt-BR",
    fallback_from_pool: bool = False,
    **prompt_kwargs,
) -> dict:
    configured_service = cfg.get_provider_config("web_account").get("service", "gemini_web")
    service_key = service_override or configured_service
    if service_key not in WEB_SERVICES:
        service_key = configured_service if configured_service in WEB_SERVICES else "gemini_web"
    prompt = build_web_prompt(action, language=language, **prompt_kwargs)
    html_card = build_web_bridge_html(action, prompt, service_key=service_key)
    svc = WEB_SERVICES.get(service_key) or WEB_SERVICES["gemini_web"]
    resp = {
        "ok": False if fallback_from_pool else True,
        "web_bridge": True,
        "fallback_web_bridge": bool(fallback_from_pool),
        "action": action,
        "service": service_key,
        "service_name": svc["name"],
        "service_url": get_web_service_url(service_key, prompt),
        "prompt": prompt,
        "markdown": prompt,
        "html": html_card,
    }
    if fallback_from_pool:
        resp["web_targets"] = [
            {"id": key, "name": item["name"], "url": get_web_service_url(key, prompt)}
            for key, item in WEB_SERVICES.items()
        ]
    if action == "lean":
        resp.update({
            "lean_code": "",
            "lean_web_url": "",
            "check": {
                "ok": False,
                "verified": False,
                "status": "pending_web",
                "message": "Aguardando resposta colada da sua conta Web.",
            },
        })
    return resp


def _merge_config_with_cycle(cfg: AppConfig) -> dict:
    cfg_dict = cfg.to_dict()
    cycle_cfg = load_cycle_config()
    providers = dict(cfg_dict.get("providers") or {})
    for pid, pdata in cycle_cfg["extra_providers"].items():
        providers[pid] = dict(pdata)
    cfg_dict["providers"] = providers
    cfg_dict["ai_cycle"] = cycle_cfg
    if cycle_cfg.get("enabled"):
        cfg_dict["provider"] = "auto_cycle"
    return cfg_dict


def _resolve_request_target(cfg: AppConfig, payload: dict) -> tuple[str, str | None, str | None]:
    """
    Resolve (active_provider, override_for_llm_service, web_service_override)
    sem desativar o auto_cycle quando o frontend apenas ecoa o provedor base.
    """
    explicit_ov = str(payload.get("override_provider") or "").strip()
    req_provider = str(payload.get("provider") or "").strip()
    cycle_enabled = bool(load_cycle_config().get("enabled"))

    if explicit_ov:
        if explicit_ov in WEB_SERVICES:
            return "web_account", "web_account", explicit_ov
        if explicit_ov in ({"auto_cycle", "ai_pool"} | EXTRA_CYCLE_PROVIDERS):
            target = "auto_cycle" if explicit_ov == "ai_pool" else explicit_ov
            return target, None, None
        return explicit_ov, explicit_ov, None

    if req_provider in ("auto_cycle", "ai_pool"):
        return "auto_cycle", None, None

    if cycle_enabled and (not req_provider or req_provider == cfg.provider):
        return "auto_cycle", None, None

    if req_provider in WEB_SERVICES:
        return "web_account", "web_account", req_provider
    if req_provider in EXTRA_CYCLE_PROVIDERS:
        return req_provider, None, None

    active = req_provider or cfg.provider
    return active, (active if req_provider else None), None


def _run_cycle_or_extra(
    cfg: AppConfig,
    active: str,
    action: str,
    language: str,
    img_bytes: bytes,
    **prompt_kwargs,
) -> dict:
    if prompt_kwargs.get("history_text"):
        prompt_kwargs["history_text"] = trim_history_text(str(prompt_kwargs["history_text"]))

    prompt = build_web_prompt(action, language=language, **prompt_kwargs)
    cfg_dict = cfg.to_dict()

    if active == "auto_cycle":
        res = AI_CYCLE.generate_cycle(
            cfg_dict,
            prompt=prompt,
            image_bytes=img_bytes,
            action=action,
            language=language,
        )
        if not res.get("ok"):
            return _web_bridge_response(
                cfg,
                action,
                service_override=res.get("fallback_web_service") or "gemini_web",
                language=language,
                fallback_from_pool=True,
                **prompt_kwargs,
            )
    else:
        res = AI_CYCLE.call_single(active, cfg_dict, prompt=prompt, image_bytes=img_bytes)

    raw_md = res["text"]
    if res.get("from_cache"):
        note = "\n\n---\n*Resposta instantânea (memória local · 0 tokens)*"
    else:
        note = f"\n\n---\n*Respondido por **{res['used_label']}** · {res['elapsed_sec']}s*"

    base_meta = {
        "ok": True,
        "action": action,
        "used_provider": res["used_provider"],
        "used_label": res["used_label"],
        "elapsed_sec": res.get("elapsed_sec", 0),
        "from_cache": bool(res.get("from_cache")),
        "attempts": res.get("attempts", []),
    }

    if action == "lean":
        lean_code = extract_lean_code(raw_md)
        check = verify_lean_code(lean_code, workspace_dir=cfg.lean_workspace)
        check_data = check.to_dict()
        check_data["has_sorry"] = contains_lean_sorry(lean_code)
        full_md = raw_md + note
        return {
            **base_meta,
            "markdown": full_md,
            "html": markdown_latex_to_html(full_md),
            "lean_code": lean_code,
            "lean_web_url": build_lean_web_url(lean_code) if lean_code.strip() else "",
            "check": check_data,
        }

    full_md = raw_md + note
    return {
        **base_meta,
        "markdown": full_md,
        "html": markdown_latex_to_html(full_md),
    }


class StudioHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        logging.debug("HTTP %s - " + format, self.address_string(), *args)

    def _is_local_request(self, require_json: bool = False) -> bool:
        port = self.server.server_address[1]
        allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in allowed_hosts:
            return False

        origin = (self.headers.get("Origin") or "").strip().lower()
        allowed_origins = {f"http://{allowed_host}" for allowed_host in allowed_hosts}
        if origin and origin not in allowed_origins:
            return False

        if require_json:
            content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                return False
        return True

    def _send_bytes(self, data: bytes, content_type: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, obj: dict, status: int = 200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(raw, "application/json; charset=utf-8", status=status)

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except (TypeError, ValueError) as exc:
            raise ValueError("Tamanho do payload invalido.") from exc
        if length < 0 or length > 50 * 1024 * 1024:
            raise ValueError("Payload invalido ou grande demais.")
        body = self.rfile.read(length) if length > 0 else b"{}"
        payload = json.loads(body.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("O payload deve ser um objeto JSON.")
        return payload

    def do_GET(self):
        try:
            if not self._is_local_request():
                self._send_json({"error": "Acesso local negado."}, status=403)
                return

            route = self.path.split("?", 1)[0]

            if route == "/":
                with open(WEB_INDEX, "rb") as f:
                    data = f.read()
                self._send_bytes(data, "text/html; charset=utf-8")
                return

            if route.startswith(("/js/", "/css/", "/assets/")):
                if route.startswith("/assets/"):
                    static_root = os.path.realpath(os.path.join(get_resource_root(), "assets"))
                    rel = route[len("/assets/"):].replace("/", os.sep)
                else:
                    static_root = os.path.realpath(WEB_DIR)
                    rel = route.lstrip("/").replace("/", os.sep)
                target = os.path.realpath(os.path.join(static_root, rel))
                ext = os.path.splitext(target)[1].lower()
                try:
                    is_within_static_root = os.path.commonpath([static_root, target]) == static_root
                except ValueError:
                    is_within_static_root = False
                if is_within_static_root and ext in STATIC_MIME_TYPES and os.path.isfile(target):
                    with open(target, "rb") as f:
                        self._send_bytes(f.read(), STATIC_MIME_TYPES[ext])
                    return
                self.send_response(404)
                self.end_headers()
                return

            if route == "/favicon.ico":
                if os.path.isfile(ICON_ICO):
                    with open(ICON_ICO, "rb") as f:
                        self._send_bytes(f.read(), "image/x-icon")
                    return
                self.send_response(404)
                self.end_headers()
                return

            if route == "/icon-256.png":
                if os.path.isfile(ICON_PNG):
                    with open(ICON_PNG, "rb") as f:
                        self._send_bytes(f.read(), "image/png")
                    return
                self.send_response(404)
                self.end_headers()
                return

            if route == "/icon.svg":
                if os.path.isfile(ICON_SVG):
                    with open(ICON_SVG, "rb") as f:
                        self._send_bytes(f.read(), "image/svg+xml; charset=utf-8")
                    return
                self.send_response(404)
                self.end_headers()
                return

            if route == "/manifest.json":
                self._send_bytes(APP_MANIFEST, "application/manifest+json; charset=utf-8")
                return

            if route == "/vendor/pdf.worker.min.js":
                data = _get_pdf_worker_bytes()
                self._send_bytes(data, "application/javascript; charset=utf-8")
                return

            if route.startswith("/api/print_doc/"):
                token = route.split("/api/print_doc/", 1)[1].strip()
                html_bytes = get_print_job(token)
                if html_bytes is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy", "script-src 'none'; object-src 'none';")
                self.end_headers()
                self.wfile.write(html_bytes)
                return

            if route == "/api/config":
                config_path = get_config_path()
                first_run = not config_path.is_file()
                cfg = AppConfig.load(config_path)
                self._send_json({
                    "config": _merge_config_with_cycle(cfg),
                    "lean_diag": get_lean_status_summary(cfg.lean_workspace),
                    "web_services": WEB_SERVICES,
                    "first_run": first_run,
                    "pool_status": AI_CYCLE.get_pool_status(cfg.to_dict()),
                })
                return

            if route in ("/api/ai/pool_status", "/api/ai/pool-status"):
                cfg = AppConfig.load()
                cfg_dict = cfg.to_dict()
                cycle_status = AI_CYCLE.get_pool_status(cfg_dict)
                if route == "/api/ai/pool_status":
                    self._send_json(cycle_status)
                    return

                cycle_cfg = load_cycle_config()
                pool = cfg.ai_pool
                if cycle_cfg.get("enabled") or not pool.get("enabled", False):
                    self._send_json({
                        "enabled": bool(cycle_cfg.get("enabled", False)),
                        "timeout_sec": cycle_cfg.get("timeout_sec", 8),
                        "strategy": "priority",
                        "source": "ai_cycle",
                        "providers": cycle_status.get("providers", []),
                        "cycle": cycle_status,
                    })
                    return

                self._send_json({
                    "enabled": True,
                    "timeout_sec": pool.get("timeout_sec", 8),
                    "strategy": pool.get("strategy", "priority"),
                    "source": "ai_router",
                    "providers": AI_ROUTER.get_pool_status(_resolved_ai_pool_providers(cfg)),
                    "cycle": cycle_status,
                })
                return

            if route == "/api/setup/probe":
                cfg = AppConfig.load()
                self._send_json(probe_environment(cfg))
                return

            if route == "/api/setup/install_ollama_status":
                job_id = parse_qs(urlsplit(self.path).query).get("job_id", [""])[0]
                job = get_ollama_install_status(job_id)
                if not job:
                    self._send_json({"error": "Instalação não encontrada."}, status=404)
                    return
                self._send_json(job)
                return

            if route == "/api/ollama/pull_status":
                job_id = parse_qs(urlsplit(self.path).query).get("job_id", [""])[0]
                with _OLLAMA_PULL_LOCK:
                    job = dict(_OLLAMA_PULL_JOBS.get(job_id, {}))
                if not job:
                    self._send_json({"error": "Tarefa de instalação não encontrada."}, status=404)
                    return
                self._send_json(job)
                return

            self.send_response(404)
            self.end_headers()
        except Exception as exc:
            logging.exception("Falha ao atender requisição GET %s", self.path)
            self._send_json({"error": str(exc)}, status=500)

    def do_POST(self):
        try:
            if not self._is_local_request(require_json=True):
                self._send_json({"error": "Origem ou Content-Type invalido."}, status=403)
                return
            route = self.path.split("?", 1)[0]
            try:
                payload = self._read_json()
            except (ValueError, UnicodeDecodeError) as exc:
                self._send_json({"error": str(exc)}, status=400)
                return

            if route in ("/api/ai/pool-reset", "/api/ai/pool_reset"):
                AI_ROUTER.reset_cooldowns()
                AI_CYCLE.reset_cooldowns()
                cfg = AppConfig.load()
                self._send_json({"ok": True, "pool_status": AI_CYCLE.get_pool_status(cfg.to_dict())})
                return

            if route == "/api/ai/sync":
                cfg = AppConfig.load()
                self._send_json({"ok": True, "pool_status": AI_CYCLE.sync_all_providers(cfg.to_dict())})
                return

            if route == "/api/ai/cache_clear":
                removed = AI_CYCLE.clear_cache()
                self._send_json({"ok": True, "removed": removed})
                return

            if route == "/api/setup/install_ollama":
                self._send_json(start_ollama_auto_install(), status=202)
                return

            if route == "/api/setup/apply":
                cfg = AppConfig.load()
                res = apply_standard_setup(cfg, payload)
                if not res.get("ok"):
                    self._send_json(res, status=400)
                    return
                reloaded = AppConfig.load()
                res["config"] = _merge_config_with_cycle(reloaded)
                res["pool_status"] = AI_CYCLE.get_pool_status(reloaded.to_dict())
                self._send_json(res)
                return

            if route == "/api/ai/failover":
                cfg = AppConfig.load()
                cycle_cfg = load_cycle_config()
                pool = cfg.ai_pool

                action = str(payload.get("action") or "explain").strip().lower()
                supported_actions = {"explain", "formalize", "lean", "followup"}
                language = normalize_language(payload.get("language"))
                if action not in supported_actions:
                    self._send_json({"error": "Ação de IA inválida."}, status=400)
                    return

                if cycle_cfg.get("enabled", False):
                    raw_b64 = payload.get("image_b64") or payload.get("image_data_url") or ""
                    img_bytes = _decode_data_url(raw_b64) if raw_b64 else b""
                    hist = str(payload.get("history_text") or "").strip()
                    selected_text = str(payload.get("selected_text") or "").strip()
                    if action == "followup" and selected_text:
                        hist = f"{hist}\n\nTrecho selecionado do PDF:\n{selected_text}".strip()
                    result = _run_cycle_or_extra(
                        cfg,
                        "auto_cycle",
                        action,
                        language,
                        img_bytes,
                        question=str(payload.get("question") or ""),
                        history_text=hist,
                        previous_explanation=str(payload.get("previous_explanation") or ""),
                        formalization_text=str(payload.get("formalization_text") or ""),
                        selected_text=selected_text,
                    )
                    self._send_json(result)
                    return

                if not pool.get("enabled", False):
                    self._send_json({"error": "O rodízio automático está desativado."}, status=409)
                    return

                prompt = str(payload.get("prompt") or "").strip()
                if not prompt:
                    prompt = build_web_prompt(
                        action,
                        question=str(payload.get("question") or ""),
                        history_text=str(payload.get("history_text") or ""),
                        previous_explanation=str(payload.get("previous_explanation") or ""),
                        formalization_text=str(payload.get("formalization_text") or ""),
                        selected_text=str(payload.get("selected_text") or ""),
                        language=language,
                    )
                language_prompt = (
                    "Responda em português do Brasil."
                    if language == "pt-BR"
                    else "Respond in English."
                )
                system_prompt = str(payload.get("system_prompt") or "").strip()
                if not system_prompt:
                    system_prompt = f"{SYSTEM_PROMPT} {language_prompt}"

                result = AI_ROUTER.generate(
                    providers=_resolved_ai_pool_providers(cfg),
                    prompt=prompt,
                    system_prompt=system_prompt,
                    image_b64=payload.get("image_b64"),
                    image_mime=str(payload.get("image_mime") or "image/png"),
                    first_token_timeout=float(pool.get("timeout_sec", 8)),
                    strategy=str(pool.get("strategy", "priority")),
                )
                result["action"] = action
                if result.get("ok"):
                    markdown = str(result.get("text") or "")
                    result["markdown"] = markdown
                    result["html"] = markdown_latex_to_html(markdown)
                    if action == "lean":
                        lean_code = extract_lean_code(markdown)
                        check = verify_lean_code(lean_code, workspace_dir=cfg.lean_workspace)
                        check_data = check.to_dict()
                        check_data["has_sorry"] = contains_lean_sorry(lean_code)
                        result["lean_code"] = lean_code
                        result["lean_web_url"] = build_lean_web_url(lean_code) if lean_code else ""
                        result["check"] = check_data
                self._send_json(result)
                return

            if route.startswith("/api/window/"):
                action = route.rsplit("/", 1)[-1]
                ok = _handle_window_action(action, self.server)
                self._send_json({"ok": ok})
                return

            if route == "/api/ollama/pull":
                job, should_start = _new_ollama_pull_job()
                if should_start:
                    threading.Thread(
                        target=_run_ollama_model_pull,
                        args=(job["job_id"],),
                        daemon=True,
                    ).start()
                self._send_json(job, status=202)
                return

            if route == "/api/config":
                current = AppConfig.load()
                requested_provider = str(payload.get("provider") or payload.get("active_provider") or "").strip()
                cycle_updates = dict(payload.get("ai_cycle") or {}) if isinstance(payload.get("ai_cycle"), dict) else {}
                if isinstance(payload.get("providers"), dict):
                    cycle_updates["providers"] = payload["providers"]
                if requested_provider:
                    cycle_updates["enabled"] = (requested_provider == "auto_cycle")
                save_cycle_config(cycle_updates)

                safe_payload = dict(payload)
                if requested_provider in ({"auto_cycle"} | EXTRA_CYCLE_PROVIDERS):
                    safe_payload["provider"] = current.provider
                    safe_payload["active_provider"] = current.provider
                if isinstance(safe_payload.get("providers"), dict):
                    safe_payload["providers"] = {
                        k: v for k, v in safe_payload["providers"].items()
                        if k not in ({"auto_cycle"} | EXTRA_CYCLE_PROVIDERS)
                    }

                cfg = AppConfig.from_dict(safe_payload, base=current)
                cfg.save()
                AI_CYCLE.reset_cooldowns()
                AI_CYCLE.trigger_async_sync(cfg.to_dict())
                self._send_json({
                    "config": _merge_config_with_cycle(cfg),
                    "lean_diag": get_lean_status_summary(cfg.lean_workspace),
                    "pool_status": AI_CYCLE.get_pool_status(cfg.to_dict()),
                })
                return

            if route == "/api/models":
                cfg = AppConfig.load()
                provider = (payload.get("provider") or cfg.provider).strip()
                if provider in EXTRA_CYCLE_PROVIDERS:
                    try:
                        validate_base_url(str(payload.get("base_url") or ""), provider_kind=provider)
                    except UnsafeBaseUrl as exc:
                        self._send_json({"error": str(exc)}, status=400)
                        return
                    res = list_extra_provider_models(
                        provider,
                        api_key=str(payload.get("api_key") or ""),
                        base_url=str(payload.get("base_url") or ""),
                        app_cfg_dict=cfg.to_dict(),
                    )
                    self._send_json(res)
                    return
                pcfg = cfg.get_provider_config(provider)
                key = (payload.get("api_key") if "api_key" in payload else pcfg.get("api_key", "")).strip()
                base_url = (payload.get("base_url") if "base_url" in payload else pcfg.get("base_url", "")).strip()
                try:
                    validate_base_url(base_url, provider_kind=provider)
                except UnsafeBaseUrl as exc:
                    self._send_json({"error": str(exc)}, status=400)
                    return
                res = list_models_for_provider(provider, api_key=key, base_url=base_url)
                self._send_json(res)
                return

            if route == "/api/test_provider":
                cfg = AppConfig.load()
                provider = (payload.get("provider") or cfg.provider).strip()
                if provider in EXTRA_CYCLE_PROVIDERS:
                    try:
                        validate_base_url(str(payload.get("base_url") or ""), provider_kind=provider)
                    except UnsafeBaseUrl as exc:
                        self._send_json({"error": str(exc)}, status=400)
                        return
                    res = test_extra_provider_connection(
                        provider,
                        api_key=str(payload.get("api_key") or ""),
                        base_url=str(payload.get("base_url") or ""),
                        model_name=str(payload.get("model_name") or payload.get("model") or ""),
                        app_cfg_dict=cfg.to_dict(),
                    )
                    self._send_json(res)
                    return
                pcfg = cfg.get_provider_config(provider)
                key = (payload.get("api_key") if "api_key" in payload else pcfg.get("api_key", "")).strip()
                base_url = (payload.get("base_url") if "base_url" in payload else pcfg.get("base_url", "")).strip()
                try:
                    validate_base_url(base_url, provider_kind=provider)
                except UnsafeBaseUrl as exc:
                    self._send_json({"error": str(exc)}, status=400)
                    return
                raw_model = payload.get("model_name") if "model_name" in payload else payload.get("model")
                model_value = (
                    raw_model
                    if raw_model is not None
                    else pcfg.get("model_name") or pcfg.get("service", "")
                )
                model_name = str(model_value or "").strip()
                res = test_provider_connection(
                    provider=provider,
                    api_key=key,
                    base_url=base_url,
                    model_name=model_name,
                )
                self._send_json(res)
                return

            if route == "/api/web_prompt":
                cfg = AppConfig.load()
                action = (payload.get("action") or "explain").strip()
                language = normalize_language(payload.get("language"))
                raw_img = payload.get("image_data_url") or ""
                selected_text = (payload.get("selected_text") or "").strip()
                question = payload.get("question", "")
                if not raw_img and not selected_text and not (action == "followup" and str(question).strip()):
                    self._send_json({"error": "Selecione um texto ou recorte uma imagem do PDF primeiro."}, status=400)
                    return
                req_provider = (payload.get("provider") or "").strip()
                configured_service = cfg.get_provider_config("web_account").get("service", "gemini_web")
                service_key = (
                    payload.get("service")
                    or (req_provider if req_provider in WEB_SERVICES else "")
                    or configured_service
                ).strip()
                if service_key not in WEB_SERVICES:
                    service_key = configured_service if configured_service in WEB_SERVICES else "gemini_web"
                prompt = build_web_prompt(
                    action,
                    question=payload.get("question", ""),
                    history_text=payload.get("history_text", ""),
                    previous_explanation=payload.get("previous_explanation", ""),
                    formalization_text=payload.get("formalization_text", ""),
                    selected_text=selected_text,
                    language=language,
                )
                svc = WEB_SERVICES.get(service_key) or WEB_SERVICES["gemini_web"]
                self._send_json({
                    "action": action,
                    "service": service_key,
                    "service_name": svc["name"],
                    "service_url": get_web_service_url(service_key, prompt),
                    "prompt": prompt,
                    "html": build_web_bridge_html(action, prompt, service_key=service_key),
                })
                return

            if route in ("/api/import_web_response", "/api/web_import"):
                cfg = AppConfig.load()
                action = (payload.get("action") or "explain").strip().lower()
                text = (payload.get("response_text") or payload.get("markdown") or "").strip()
                if not text:
                    self._send_json({"error": "Cole a resposta antes de importar."}, status=400)
                    return

                if action == "lean":
                    lean_code = extract_lean_code(text)
                    check = verify_lean_code(lean_code, workspace_dir=cfg.lean_workspace)
                    check_data = check.to_dict()
                    check_data["has_sorry"] = contains_lean_sorry(lean_code)
                    if check.ok and not check_data["has_sorry"]:
                        status_md = f"\n\n---\n**Status Lean 4 Local:** ✅ {check.message}"
                    elif check.status == "unavailable":
                        status_md = f"\n\n---\n**Status Lean 4 Local:** ℹ️ {check.message}"
                    else:
                        tail = ((check.stdout + "\n" + check.stderr).strip())[:1500]
                        status_md = f"\n\n---\n**Status Lean 4 Local:** ⚠️ {check.message}"
                        if tail:
                            status_md += f"\n\n```\n{tail}\n```"
                    full_md = text + status_md
                    self._send_json({
                        "markdown": full_md,
                        "html": markdown_latex_to_html(full_md),
                        "lean_code": lean_code,
                        "lean_web_url": build_lean_web_url(lean_code) if lean_code.strip() else "",
                        "check": check_data,
                    })
                    return

                self._send_json({
                    "markdown": text,
                    "html": markdown_latex_to_html(text),
                })
                return

            if route == "/api/explain":
                cfg = AppConfig.load()
                language = normalize_language(payload.get("language"))
                active, override, web_ov = _resolve_request_target(cfg, payload)
                raw_img = payload.get("image_data_url") or ""
                selected_text = (payload.get("selected_text") or "").strip()
                if not raw_img and not selected_text:
                    self._send_json({"error": "Selecione um texto ou recorte uma imagem do PDF primeiro."}, status=400)
                    return
                if active == "web_account":
                    self._send_json(_web_bridge_response(
                        cfg, "explain", service_override=web_ov, language=language, selected_text=selected_text
                    ))
                    return
                img_bytes = _decode_data_url(raw_img) if raw_img else b""
                if active in ({"auto_cycle"} | EXTRA_CYCLE_PROVIDERS):
                    self._send_json(_run_cycle_or_extra(cfg, active, "explain", language, img_bytes, selected_text=selected_text))
                    return
                svc = LLMService.from_config(cfg, override_provider=override)
                md = svc.explain_crop(img_bytes, selected_text=selected_text, language=language)
                self._send_json({"markdown": md, "html": markdown_latex_to_html(md)})
                return

            if route == "/api/formalize":
                cfg = AppConfig.load()
                language = normalize_language(payload.get("language"))
                active, override, web_ov = _resolve_request_target(cfg, payload)
                prev = payload.get("previous_explanation", "")
                raw_img = payload.get("image_data_url") or ""
                selected_text = (payload.get("selected_text") or "").strip()
                if not raw_img and not selected_text:
                    self._send_json({"error": "Selecione um texto ou recorte uma imagem do PDF primeiro."}, status=400)
                    return
                if active == "web_account":
                    self._send_json(_web_bridge_response(
                        cfg, "formalize", service_override=web_ov, language=language,
                        previous_explanation=prev, selected_text=selected_text,
                    ))
                    return
                img_bytes = _decode_data_url(raw_img) if raw_img else b""
                if active in ({"auto_cycle"} | EXTRA_CYCLE_PROVIDERS):
                    self._send_json(_run_cycle_or_extra(
                        cfg, active, "formalize", language, img_bytes,
                        previous_explanation=prev, selected_text=selected_text,
                    ))
                    return
                svc = LLMService.from_config(cfg, override_provider=override)
                md = svc.formalize_and_limits(
                    img_bytes, previous_explanation=prev, selected_text=selected_text, language=language
                )
                self._send_json({"markdown": md, "html": markdown_latex_to_html(md)})
                return

            if route == "/api/lean":
                cfg = AppConfig.load()
                language = normalize_language(payload.get("language"))
                active, override, web_ov = _resolve_request_target(cfg, payload)
                form_txt = payload.get("formalization_text", "")
                raw_img = payload.get("image_data_url") or ""
                selected_text = (payload.get("selected_text") or "").strip()
                if not raw_img and not selected_text:
                    self._send_json({"error": "Selecione um texto ou recorte uma imagem do PDF primeiro."}, status=400)
                    return
                if active == "web_account":
                    self._send_json(_web_bridge_response(
                        cfg, "lean", service_override=web_ov, language=language,
                        formalization_text=form_txt, selected_text=selected_text,
                    ))
                    return
                img_bytes = _decode_data_url(raw_img) if raw_img else b""
                if active in ({"auto_cycle"} | EXTRA_CYCLE_PROVIDERS):
                    self._send_json(_run_cycle_or_extra(
                        cfg, active, "lean", language, img_bytes,
                        formalization_text=form_txt, selected_text=selected_text,
                    ))
                    return
                svc = LLMService.from_config(cfg, override_provider=override)
                full_md, lean_code, check = svc.prove_in_lean4(
                    img_bytes, formalization_text=form_txt, workspace_dir=cfg.lean_workspace,
                    max_retries=cfg.lean_max_retries, selected_text=selected_text, language=language,
                )
                check_data = check.to_dict()
                check_data["has_sorry"] = contains_lean_sorry(lean_code)
                self._send_json({
                    "markdown": full_md,
                    "html": markdown_latex_to_html(full_md),
                    "lean_code": lean_code,
                    "lean_web_url": build_lean_web_url(lean_code) if lean_code.strip() else "",
                    "check": check_data,
                })
                return

            if route == "/api/followup":
                cfg = AppConfig.load()
                language = normalize_language(payload.get("language"))
                active, override, web_ov = _resolve_request_target(cfg, payload)
                q = payload.get("question", "")
                hist = (payload.get("history_text") or "").strip()
                raw_img = payload.get("image_data_url") or ""
                selected_text = (payload.get("selected_text") or "").strip()
                if selected_text:
                    hist = f"{hist}\n\nTrecho selecionado do PDF:\n{selected_text}".strip()
                if not raw_img and not selected_text and not str(q).strip():
                    self._send_json({"error": "Digite uma pergunta ou selecione um texto ou recorte uma imagem do PDF."}, status=400)
                    return
                if active == "web_account":
                    self._send_json(_web_bridge_response(
                        cfg, "followup", service_override=web_ov, language=language, question=q, history_text=hist
                    ))
                    return
                img_bytes = _decode_data_url(raw_img) if raw_img else b""
                if active in ({"auto_cycle"} | EXTRA_CYCLE_PROVIDERS):
                    self._send_json(_run_cycle_or_extra(cfg, active, "followup", language, img_bytes, question=q, history_text=hist))
                    return
                svc = LLMService.from_config(cfg, override_provider=override)
                md = svc.ask_followup(img_bytes, q, history_text=hist, language=language)
                self._send_json({"markdown": md, "html": markdown_latex_to_html(md)})
                return

            if route == "/api/export_tex":
                sections = payload.get("sections", [])
                pdf_name = payload.get("pdf_name", "Estudo")
                tex = export_session_to_tex(sections, pdf_name=pdf_name)
                self._send_json({"tex": tex})
                return

            if route == "/api/export_pdf":
                html_doc = payload.get("html", "")
                if not isinstance(html_doc, str) or not html_doc.strip():
                    self._send_json({"error": "Conteudo HTML vazio para exportacao em PDF."}, status=400)
                    return
                raw_name = payload.get("filename") or payload.get("pdf_name") or ""
                filename = sanitize_pdf_filename(raw_name)
                try:
                    server_port = int(self.server.server_address[1])
                    pdf_bytes = render_html_to_pdf_bytes(html_doc, server_port)
                except Exception as pdf_exc:
                    self._send_json(
                        {"error": str(pdf_exc), "fallback_print": True},
                        status=503,
                    )
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                self.send_header("Content-Length", str(len(pdf_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(pdf_bytes)
                return

            if route == "/api/shutdown":
                self._send_json({"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return

            self._send_json({"error": "Rota nao encontrada."}, status=404)
        except Exception as exc:
            logging.exception("Falha ao atender requisição POST %s", self.path)
            self._send_json({"error": str(exc)}, status=500)


def _find_free_port(preferred: int = 8765) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]


def _find_vellum_hwnd() -> int | None:
    if sys.platform != "win32":
        return None

    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    found = []
    wnd_enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.EnumWindows.argtypes = [wnd_enum_proc, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL

    @wnd_enum_proc
    def _enum_cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        class_name = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, class_name, len(class_name))
        if class_name.value != "Chrome_WidgetWin_1":
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        if "vellum" in title.value.lower():
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(_enum_cb, 0)
    return found[0] if found else None


def _handle_window_action(action: str, server: ThreadingHTTPServer) -> bool:
    if action not in {"close", "minimize", "maximize"} or sys.platform != "win32":
        return False

    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    hwnd = _find_vellum_hwnd()
    if not hwnd:
        return False
    apply_rounded_window_corners(hwnd)

    SW_MAXIMIZE = 3
    SW_MINIMIZE = 6
    SW_RESTORE = 9
    WM_CLOSE = 0x0010
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.IsZoomed.restype = wintypes.BOOL
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL

    if action == "minimize":
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        return True

    if action == "maximize":
        user32.ShowWindow(hwnd, SW_RESTORE if user32.IsZoomed(hwnd) else SW_MAXIMIZE)
        return True

    if not user32.PostMessageW(hwnd, WM_CLOSE, 0, 0):
        logging.error("Nao foi possivel enviar WM_CLOSE para a janela do Vellum.")
        return False
    shutdown_timer = threading.Timer(0.25, server.shutdown)
    shutdown_timer.daemon = True
    shutdown_timer.start()
    return True


def apply_rounded_window_corners(hwnd: int) -> None:
    """Força cantos arredondados nativos no Windows 11 (ignorado com segurança no Win10)."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        import ctypes
        from ctypes import wintypes
        DWMWA_WINDOW_CORNER_PREFERENCE = 33
        DWMWCP_ROUND = 2  # Use 3 para arredondamento menor (DWMWCP_ROUNDSMALL)
        pref = ctypes.c_int(DWMWCP_ROUND)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            ctypes.c_uint(DWMWA_WINDOW_CORNER_PREFERENCE),
            ctypes.byref(pref),
            ctypes.sizeof(pref),
        )
    except Exception:
        pass


def _apply_window_icon_windows(ico_path: str):
    """Aplica web/icon.ico diretamente na janela do app (barra de tarefas e Alt+Tab)."""
    if os.name != "nt" or not os.path.isfile(ico_path):
        return
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)

        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        WM_SETICON = 0x0080
        ICON_SMALL = 0
        ICON_BIG = 1
        SM_CXICON = 11
        SM_CYICON = 12
        SM_CXSMICON = 49
        SM_CYSMICON = 50

        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        user32.LoadImageW.argtypes = [
            wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
            ctypes.c_int, ctypes.c_int, wintypes.UINT,
        ]
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.GetSystemMetrics.argtypes = [ctypes.c_int]
        user32.GetSystemMetrics.restype = ctypes.c_int
        user32.SendMessageW.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
        ]
        user32.SendMessageW.restype = wintypes.LPARAM
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL

        cx_big = user32.GetSystemMetrics(SM_CXICON) or 32
        cy_big = user32.GetSystemMetrics(SM_CYICON) or 32
        cx_sm = user32.GetSystemMetrics(SM_CXSMICON) or 16
        cy_sm = user32.GetSystemMetrics(SM_CYSMICON) or 16

        h_big = user32.LoadImageW(None, ico_path, IMAGE_ICON, cx_big, cy_big, LR_LOADFROMFILE)
        h_sm = user32.LoadImageW(None, ico_path, IMAGE_ICON, cx_sm, cy_sm, LR_LOADFROMFILE)
        if not h_big and not h_sm:
            return

        def _find_and_set() -> bool:
            found = []

            def _cb(hwnd, _lparam):
                if not user32.IsWindowVisible(hwnd):
                    return True
                cls_buf = ctypes.create_unicode_buffer(128)
                user32.GetClassNameW(hwnd, cls_buf, 128)
                if cls_buf.value != "Chrome_WidgetWin_1":
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length <= 0:
                    return True
                title_buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, title_buf, length + 1)
                if "Vellum" in title_buf.value:
                    if h_big:
                        user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, int(h_big))
                    if h_sm:
                        user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, int(h_sm))
                    apply_rounded_window_corners(hwnd)
                    found.append(hwnd)
                return True

            user32.EnumWindows(WNDENUMPROC(_cb), 0)
            return len(found) > 0

        for _ in range(30):
            if _find_and_set():
                break
            time.sleep(0.5)

        for delay in (1.5, 3.0):
            time.sleep(delay)
            _find_and_set()
    except Exception:
        pass


def _open_desktop_window(url: str):
    profile_dir = str(get_profile_dir())
    exe = find_chromium_executable()
    if exe:
        try:
            subprocess.Popen([
                exe,
                f"--app={url}",
                "--start-fullscreen",
                f"--user-data-dir={profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
            ])
            threading.Thread(target=_apply_window_icon_windows, args=(ICON_ICO,), daemon=True).start()
            return
        except OSError:
            logging.exception("Não foi possível iniciar Edge/Chrome em modo aplicativo")

    fallback_url = f"{url}{'&' if '?' in url else '?'}browser_fallback=1"
    try:
        if webbrowser.open(fallback_url, new=2):
            return
        logging.error("O navegador padrão não conseguiu abrir %s", fallback_url)
    except Exception:
        logging.exception("Falha ao abrir o navegador padrão")

    if os.name == "nt":
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None,
            f"Não foi possível abrir o Vellum no navegador. Consulte o log em:\n{get_log_path()}",
            "Vellum",
            0x10,
        )


def _setup_runtime_logging() -> None:
    log_path = str(get_log_path())
    handler = RotatingFileHandler(
        log_path,
        maxBytes=2 * 1024 * 1024,
        backupCount=2,
        encoding="utf-8",
    )
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[handler],
        force=True,
    )
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def main():
    _setup_runtime_logging()
    try:
        port = _find_free_port(8765)
        url = f"http://127.0.0.1:{port}/"
        server = ThreadingHTTPServer(("127.0.0.1", port), StudioHandler)
        cfg = AppConfig.load()
        print(f"Vellum rodando em: {url}")
        print(f"Provedor de IA ativo: {cfg.active_label()}")
        print("Abrindo janela do aplicativo...")
        print("(Para encerrar o servidor, feche esta janela preta ou pressione Ctrl+C)")
        threading.Timer(0.6, _open_desktop_window, args=(url,)).start()
        AI_CYCLE.start_background_sync(lambda: AppConfig.load().to_dict(), interval_sec=300)
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nEncerrando Vellum...")
    except Exception as exc:
        logging.exception("Erro fatal ao iniciar o Vellum")
        if os.name == "nt":
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None,
                f"O Vellum não conseguiu iniciar.\n\n{exc}\n\nConsulte o log em:\n{get_log_path()}",
                "Erro ao iniciar Vellum",
                0x10,
            )
        sys.exit(1)


if __name__ == "__main__":
    main()