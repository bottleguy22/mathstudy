from __future__ import annotations

import base64
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from core.config import AppConfig, DEFAULT_MODEL
from core.lean_runner import contains_lean_sorry
from core.url_safety import UnsafeBaseUrl, validate_base_url

WEB_SERVICES: dict[str, dict[str, Any]] = {
    "gemini_web": {
        "name": "Gemini Web",
        "url": "https://gemini.google.com/app",
        "prefill_url": None,
        "hint": "Cole a imagem e o prompt na sua conta aberta do Gemini.",
    },
    "chatgpt_web": {
        "name": "ChatGPT Web",
        "url": "https://chatgpt.com/",
        "prefill_url": "https://chatgpt.com/?q={q}",
        "hint": "O prompt tenta ir pré-preenchido; cole a imagem do recorte com Ctrl+V.",
    },
    "claude_web": {
        "name": "Claude Web",
        "url": "https://claude.ai/new",
        "prefill_url": "https://claude.ai/new?q={q}",
        "hint": "O prompt tenta ir pré-preenchido; cole a imagem do recorte com Ctrl+V.",
    },
}

SYSTEM_PROMPT = (
    "Você é um tutor rigoroso e didático de Matemática Superior, Cálculo, Análise, "
    "Álgebra Linear, Física Teórica e Verificação Formal em Lean 4. "
    "Use Markdown limpo e LaTeX padrão ($...$ inline e $$...$$ em bloco) para todas as fórmulas. "
    "Seja claro, estruturado e fiel ao recorte fornecido; se algum símbolo estiver ilegível, "
    "declare explicitamente a dúvida em vez de inventar."
)


def normalize_language(language: str | None) -> str:
    value = str(language or "").strip().lower()
    return "pt-BR" if not value or value.startswith("pt") else "en"


def _language_instruction(language: str | None) -> str:
    return (
        "Responda em português do Brasil."
        if normalize_language(language) == "pt-BR"
        else "Respond in English."
    )


def _system_prompt(language: str | None) -> str:
    return f"{SYSTEM_PROMPT} {_language_instruction(language)}"


VISION_NAME_HINTS = (
    "vl",
    "vision",
    "llava",
    "gemma3",
    "gemma-3",
    "minicpm-v",
    "minicpm",
    "pixtral",
    "moondream",
    "bakllava",
    "granite3.2-vision",
    "mistral-small3.1",
)

VISION_FAMILY_HINTS = (
    "clip",
    "mllama",
    "vision",
    "gemma3",
    "qwen25vl",
    "qwen2vl",
    "qwen3vl",
    "llava",
    "pixtral",
    "minicpmv",
)


@dataclass
class LeanCheckResult:
    ok: bool
    status: str
    message: str
    stdout: str = ""
    stderr: str = ""
    used_local: bool = False
    workspace_dir: str = ""
    has_sorry: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "verified": self.ok and not self.has_sorry,
            "status": self.status,
            "message": self.message,
            "summary": self.message,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "output": (self.stdout + "\n" + self.stderr).strip(),
            "used_local": self.used_local,
            "local_available": self.status != "unavailable",
            "workspace_dir": self.workspace_dir,
            "has_sorry": self.has_sorry,
        }


def _detect_mime_type(image_bytes: bytes) -> str:
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(image_bytes) > 12 and image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


def _normalize_ollama_base(base_url: str) -> str:
    url = (base_url or "http://localhost:11434").strip().rstrip("/")
    for suffix in ("/api/chat", "/api/tags", "/api", "/v1"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
    return url or "http://localhost:11434"


def _normalize_openai_base(base_url: str, default_url: str) -> str:
    url = (base_url or default_url).strip().rstrip("/")
    if url.endswith("/chat/completions"):
        url = url[: -len("/chat/completions")].rstrip("/")
    if not url:
        return default_url.rstrip("/")
    parsed = urllib.parse.urlparse(url)
    path = (parsed.path or "").rstrip("/")
    if not path:
        url = url + "/v1"
    return url


def _normalize_anthropic_base(base_url: str) -> str:
    url = (base_url or "https://api.anthropic.com").strip().rstrip("/")
    for suffix in ("/v1/messages", "/v1"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
    return url or "https://api.anthropic.com"


def _http_json(
    url: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    req_headers = {"User-Agent": "Vellum/1.0"}
    if headers:
        req_headers.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            err_obj = json.loads(body)
            detail = (
                err_obj.get("error", {}).get("message")
                if isinstance(err_obj.get("error"), dict)
                else err_obj.get("error") or err_obj.get("message") or body
            )
        except Exception:
            detail = body[:500]
        raise RuntimeError(f"HTTP {exc.code} em {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Não foi possível conectar a {url}: {exc.reason}") from exc


def _is_ollama_vision_model(name: str, families: list[str] | None = None) -> bool:
    low = (name or "").lower()
    if any(hint in low for hint in VISION_NAME_HINTS):
        return True
    if families:
        fam_low = [str(f).lower() for f in families]
        if any(any(vh in fl for vh in VISION_FAMILY_HINTS) for fl in fam_low):
            return True
    return False


def _extract_openai_text(data: dict[str, Any]) -> str:
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("Resposta vazia retornada pela API compatível com OpenAI.")
    msg = choices[0].get("message") or {}
    content = msg.get("content", "")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts).strip()
    return str(content).strip()


def _is_reasoning_model(model_name: str) -> bool:
    low = (model_name or "").strip().lower()
    return low.startswith(("o1", "o3", "o4", "gpt-5"))


def extract_lean_code(markdown_text: str) -> str:
    if not markdown_text:
        return ""
    blocks = re.findall(
        r"```(?:lean4?|Lean4?)\s*\r?\n(.*?)```",
        markdown_text,
        flags=re.DOTALL,
    )
    cleaned = [b.strip() for b in blocks if b.strip()]
    return cleaned[-1] if cleaned else ""


def verify_lean_code(lean_code: str, workspace_dir: str = "", timeout: int = 90) -> LeanCheckResult:
    code = (lean_code or "").strip()
    if not code:
        return LeanCheckResult(
            ok=False,
            status="empty",
            message="Nenhum bloco de código Lean 4 foi encontrado na resposta.",
            used_local=False,
            workspace_dir=workspace_dir,
        )

    has_sorry = contains_lean_sorry(code)
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    ws = (workspace_dir or "").strip()
    has_lake_ws = (
        bool(ws)
        and os.path.isdir(ws)
        and (
            os.path.isfile(os.path.join(ws, "lakefile.lean"))
            or os.path.isfile(os.path.join(ws, "lakefile.toml"))
        )
    )

    if has_lake_ws and shutil.which("lake"):
        tmp_path = os.path.join(ws, "_vellum_verify_tmp.lean")
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(code + "\n")
            proc = subprocess.run(
                ["lake", "env", "lean", tmp_path],
                cwd=ws,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
                creationflags=creationflags,
            )
            out = (proc.stdout or b"").decode("utf-8", errors="replace").strip()
            err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            if proc.returncode == 0:
                if has_sorry:
                    return LeanCheckResult(
                        ok=False,
                        status="incomplete",
                        message="O código compila, mas contém `sorry` e não é uma prova completa.",
                        stdout=out,
                        stderr=err,
                        used_local=True,
                        workspace_dir=ws,
                        has_sorry=True,
                    )
                return LeanCheckResult(
                    ok=True,
                    status="verified",
                    message="Prova verificada localmente sem erros (Lake / Mathlib).",
                    stdout=out,
                    stderr=err,
                    used_local=True,
                    workspace_dir=ws,
                )
            return LeanCheckResult(
                ok=False,
                status="error",
                message="O Lean 4 local reportou erros na prova.",
                stdout=out,
                stderr=err,
                used_local=True,
                workspace_dir=ws,
                has_sorry=has_sorry,
            )
        except Exception as exc:
            return LeanCheckResult(
                ok=False,
                status="error",
                message=f"Falha ao executar lake env lean: {exc}",
                used_local=True,
                workspace_dir=ws,
                has_sorry=has_sorry,
            )
        finally:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass

    lean_bin = shutil.which("lean")
    if lean_bin:
        try:
            with tempfile.TemporaryDirectory(prefix="vellum_lean_") as tmpdir:
                tmp_file = os.path.join(tmpdir, "proof.lean")
                with open(tmp_file, "w", encoding="utf-8") as f:
                    f.write(code + "\n")
                proc = subprocess.run(
                    [lean_bin, tmp_file],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    timeout=timeout,
                    creationflags=creationflags,
                )
                out = (proc.stdout or b"").decode("utf-8", errors="replace").strip()
                err = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
                if proc.returncode == 0:
                    if has_sorry:
                        return LeanCheckResult(
                            ok=False,
                            status="incomplete",
                            message="O código compila, mas contém `sorry` e não é uma prova completa.",
                            stdout=out,
                            stderr=err,
                            used_local=True,
                            workspace_dir=ws,
                            has_sorry=True,
                        )
                    return LeanCheckResult(
                        ok=True,
                        status="verified",
                        message="Prova verificada localmente sem erros (Lean 4 CLI).",
                        stdout=out,
                        stderr=err,
                        used_local=True,
                        workspace_dir=ws,
                    )
                return LeanCheckResult(
                    ok=False,
                    status="error",
                    message="O compilador Lean 4 local reportou erros.",
                    stdout=out,
                    stderr=err,
                    used_local=True,
                    workspace_dir=ws,
                    has_sorry=has_sorry,
                )
        except Exception as exc:
            return LeanCheckResult(
                ok=False,
                status="error",
                message=f"Falha ao executar lean: {exc}",
                used_local=True,
                workspace_dir=ws,
                has_sorry=has_sorry,
            )

    return LeanCheckResult(
        ok=False,
        status="unavailable",
        message="Lean 4 local não detectado. Use 'Lean Web' para validar no navegador.",
        used_local=False,
        workspace_dir=ws,
        has_sorry=has_sorry,
    )


def list_available_models(api_key: str) -> list[str]:
    """Mantido para retrocompatibilidade com main.py legado (Gemini API)."""
    key = (api_key or "").strip()
    if not key:
        raise RuntimeError("Informe uma Gemini API Key para listar os modelos.")
    try:
        from google import genai
    except ImportError as exc:
        raise RuntimeError(
            "Biblioteca google-genai não instalada. Você pode usar Ollama/LM Studio/OpenAI/Claude normalmente."
        ) from exc

    client = genai.Client(api_key=key)
    names: list[str] = []
    for m in client.models.list():
        raw_name = getattr(m, "name", "") or ""
        short = raw_name.replace("models/", "").strip()
        if not short or "gemini" not in short.lower():
            continue
        actions = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None)
        if actions and not any("generateContent" in str(a) for a in actions):
            continue
        if short not in names:
            names.append(short)
    return sorted(names)


def list_models_for_provider(
    provider: str,
    api_key: str = "",
    base_url: str = "",
) -> dict[str, Any]:
    provider = (provider or "ollama").strip()

    if provider == "ollama":
        root = _normalize_ollama_base(base_url)
        data = _http_json(f"{root}/api/tags", timeout=12)
        details: list[dict[str, Any]] = []
        models: list[str] = []
        for item in data.get("models") or []:
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            fam = (item.get("details") or {}).get("families") or []
            vision = _is_ollama_vision_model(name, fam)
            size_gb = round((item.get("size") or 0) / (1024**3), 1)
            models.append(name)
            details.append({"id": name, "vision": vision, "size_gb": size_gb})
        # Prioriza modelos com visão no topo da lista
        details.sort(key=lambda d: (not d["vision"], d["id"].lower()))
        models = [d["id"] for d in details]
        return {"provider": provider, "models": models, "details": details, "source": f"{root}/api/tags"}

    if provider in ("lmstudio", "local_openai", "openai_api"):
        default_url = {
            "lmstudio": "http://localhost:1234/v1",
            "local_openai": "http://localhost:8080/v1",
            "openai_api": "https://api.openai.com/v1",
        }[provider]
        root = _normalize_openai_base(base_url, default_url)
        headers = {}
        if (api_key or "").strip():
            headers["Authorization"] = f"Bearer {api_key.strip()}"
        elif provider == "openai_api":
            raise RuntimeError("Informe sua OpenAI API Key para listar os modelos da conta.")
        data = _http_json(f"{root}/models", headers=headers, timeout=15)
        ids = sorted({str(m.get("id")).strip() for m in (data.get("data") or []) if m.get("id")})
        return {
            "provider": provider,
            "models": ids,
            "details": [{"id": i, "vision": None} for i in ids],
            "source": f"{root}/models",
        }

    if provider == "gemini_api":
        ids = list_available_models(api_key)
        return {
            "provider": provider,
            "models": ids,
            "details": [{"id": i, "vision": True} for i in ids],
            "source": "google-genai",
        }

    if provider == "anthropic_api":
        key = (api_key or "").strip()
        if not key:
            raise RuntimeError("Informe sua Anthropic API Key para listar os modelos Claude.")
        root = _normalize_anthropic_base(base_url)
        try:
            data = _http_json(
                f"{root}/v1/models",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                timeout=15,
            )
            ids = sorted({str(m.get("id")).strip() for m in (data.get("data") or []) if m.get("id")})
            return {
                "provider": provider,
                "models": ids,
                "details": [{"id": i, "vision": True} for i in ids],
                "source": f"{root}/v1/models",
            }
        except Exception as exc:
            fallback = ["claude-sonnet-4-5", "claude-opus-4", "claude-3-7-sonnet-latest"]
            return {
                "provider": provider,
                "models": fallback,
                "details": [{"id": i, "vision": True} for i in fallback],
                "source": f"fallback ({exc})",
            }

    if provider == "web_account":
        return {
            "provider": provider,
            "models": list(WEB_SERVICES.keys()),
            "details": [{"id": k, "name": v["name"], "vision": True} for k, v in WEB_SERVICES.items()],
            "source": "web_bridge",
        }

    raise RuntimeError(f"Provedor desconhecido: {provider}")


def test_provider_connection(
    provider: str,
    api_key: str = "",
    base_url: str = "",
    model_name: str = "",
) -> dict[str, Any]:
    t0 = time.time()
    provider = (provider or "ollama").strip()
    try:
        if provider == "web_account":
            svc_key = model_name if model_name in WEB_SERVICES else "gemini_web"
            svc = WEB_SERVICES[svc_key]
            return {
                "ok": True,
                "provider": provider,
                "latency_ms": int((time.time() - t0) * 1000),
                "message": f"Ponte pronta para {svc['name']} ({svc['url']}). Sem chave de API necessária.",
                "models": list(WEB_SERVICES.keys()),
                "selected_model": svc_key,
            }

        res = list_models_for_provider(provider, api_key=api_key, base_url=base_url)
        models = res.get("models") or []
        details = res.get("details") or []
        latency = int((time.time() - t0) * 1000)

        if provider == "ollama":
            vision_models = [d["id"] for d in details if d.get("vision")]
            if not models:
                return {
                    "ok": False,
                    "provider": provider,
                    "latency_ms": latency,
                    "message": (
                        "Ollama está online, mas nenhum modelo foi baixado ainda. "
                        "Rode no terminal: ollama pull qwen2.5vl:7b ou ollama pull gemma3:12b"
                    ),
                    "models": [],
                    "selected_model": "",
                }
            chosen = (model_name or "").strip()
            if chosen and chosen not in models:
                return {
                    "ok": False,
                    "provider": provider,
                    "latency_ms": latency,
                    "message": (
                        f"Ollama online ({len(models)} modelos), mas '{chosen}' não está instalado. "
                        f"Disponíveis: {', '.join(models[:5])}"
                    ),
                    "models": models,
                    "selected_model": vision_models[0] if vision_models else models[0],
                }
            selected = chosen or (vision_models[0] if vision_models else models[0])
            vis_note = (
                f"{len(vision_models)} com visão (ex: {vision_models[0]})."
                if vision_models
                else "Aviso: nenhum modelo de visão detectado; para ler recortes de PDF, baixe um VLM (ex: ollama pull gemma3:12b)."
            )
            return {
                "ok": True,
                "provider": provider,
                "latency_ms": latency,
                "message": f"Ollama conectado em {latency} ms! {len(models)} modelo(s) local(is). {vis_note}",
                "models": models,
                "selected_model": selected,
            }

        chosen = (model_name or "").strip() or (models[0] if models else "")
        return {
            "ok": True,
            "provider": provider,
            "latency_ms": latency,
            "message": f"Conexão OK em {latency} ms! {len(models)} modelo(s) disponível(is).",
            "models": models,
            "selected_model": chosen,
        }
    except Exception as exc:
        return {
            "ok": False,
            "provider": provider,
            "latency_ms": int((time.time() - t0) * 1000),
            "message": str(exc),
            "models": [],
            "selected_model": model_name or "",
        }


def build_web_prompt(
    action: str,
    question: str = "",
    history_text: str = "",
    previous_explanation: str = "",
    formalization_text: str = "",
    selected_text: str = "",
    language: str = "pt-BR",
) -> str:
    action = (action or "explain").strip().lower()
    selected_text = (selected_text or "").strip()
    language_instruction = _language_instruction(language)
    selected_text_context = (
        "\n\nTrecho selecionado do PDF:\n"
        "```text\n"
        f"{selected_text}\n"
        "```"
        if selected_text
        else ""
    )
    if action == "explain":
        return (
            (
                "Analise o trecho selecionado do livro matemático/físico e faça uma explicação clara e intuitiva:\n"
                if selected_text
                else "Analise a imagem do recorte do livro matemático/físico anexada e faça uma explicação clara e intuitiva:\n"
            )
            + "1. Transcreva fielmente a passagem/fórmula em LaTeX.\n"
            + "2. Explique o significado intuitivo e geométrico/físico de cada símbolo e termo.\n"
            + "3. Detalhe passo a passo as passagens algébricas implícitas.\n"
            + "4. Dê um exemplo simples ou caso particular para consolidar a intuição.\n"
            + "Use Markdown e LaTeX ($...$ e $$...$$).\n"
            + language_instruction
            + selected_text_context
        )
    if action == "formalize":
        ctx = f"\n\nContexto da explicação anterior:\n{previous_explanation.strip()[:3500]}" if previous_explanation.strip() else ""
        return (
            (
                "Com base no trecho selecionado do PDF, faça uma análise rigorosa:\n"
                if selected_text
                else "Com base na imagem do recorte anexada, faça uma análise rigorosa:\n"
            )
            + "1. Enuncie o resultado de forma matematicamente formal (hipóteses, quantificadores, domínios e tese).\n"
            + "2. Esboce ou complete a demonstração rigorosa, justificando cada passo.\n"
            + "3. Aponte os **limites do argumento**, hipóteses escondidas, casos de borda e contraexemplos se alguma hipótese cair.\n"
            + "Use Markdown e LaTeX ($...$ e $$...$$).\n"
            + language_instruction
            + ctx
            + selected_text_context
        )
    if action == "lean":
        ctx = f"\n\nFormalização anterior:\n{formalization_text.strip()[:3500]}" if formalization_text.strip() else ""
        return (
            (
                "Formalize e prove em **Lean 4** (preferencialmente compatível com Mathlib4) o enunciado do trecho selecionado.\n"
                if selected_text
                else "Formalize e prove em **Lean 4** (preferencialmente compatível com Mathlib4) o enunciado mostrado na imagem anexada.\n"
            )
            + "- Explique brevemente a estratégia de prova.\n"
            + "- Ao final, entregue o arquivo completo e compilável dentro de um único bloco ````lean ... ````.\n"
            + "- Evite `sorry`; se alguma etapa exigir hipótese extra ou lema auxiliar, explicite claramente.\n"
            + language_instruction
            + ctx
            + selected_text_context
        )
    # followup
    q = (question or "").strip() or "Explique este trecho em mais detalhes."
    hist = f"\n\nHistórico recente desta dúvida:\n{history_text.strip()[:3000]}" if history_text.strip() else ""
    return (
        f"Com base no material de estudo fornecido, responda à seguinte dúvida de estudo:\n\n"
        f"**Pergunta:** {q}\n\n"
        "Seja rigoroso, direto e didático. Use Markdown e LaTeX ($...$ e $$...$$).\n"
        + language_instruction
        + hist
        + selected_text_context
    )


def get_web_service_url(service_key: str, prompt: str = "") -> str:
    svc = WEB_SERVICES.get(service_key) or WEB_SERVICES["gemini_web"]
    prefill = svc.get("prefill_url")
    if prefill and prompt:
        encoded = urllib.parse.quote(prompt, safe="")
        if len(encoded) <= 3500:
            return prefill.format(q=encoded)
    return svc["url"]


def build_web_bridge_html(
    action: str,
    prompt: str,
    service_key: str = "gemini_web",
) -> str:
    svc_key = service_key if service_key in WEB_SERVICES else "gemini_web"
    svc = WEB_SERVICES[svc_key]
    open_url = get_web_service_url(svc_key, prompt)
    action_labels = {
        "explain": "1. Explicar",
        "formalize": "2. Formalizar & Limites",
        "lean": "3. Provar em Lean 4",
        "followup": "Dúvida específica",
    }
    label = html.escape(action_labels.get(action, action))
    svc_name = html.escape(svc["name"])
    hint = html.escape(svc["hint"])
    escaped_prompt = html.escape(prompt)
    escaped_url = html.escape(open_url, quote=True)
    escaped_action = html.escape(action, quote=True)
    escaped_svc = html.escape(svc_key, quote=True)

    return f"""
<div class="web-bridge-card" data-wb-action="{escaped_action}" data-wb-service="{escaped_svc}">
  <div class="wb-head">
    <span class="wb-badge">Conta Web · {svc_name}</span>
    <span class="wb-action-label">{label}</span>
  </div>
  <p class="wb-hint">{hint}</p>
  <div class="wb-actions">
    <button type="button" class="wb-btn wb-btn-copy-img">1. Copiar imagem (PNG)</button>
    <button type="button" class="wb-btn wb-btn-copy-prompt">2. Copiar prompt</button>
    <a class="wb-btn wb-btn-open" href="{escaped_url}" target="_blank" rel="noopener noreferrer">3. Abrir {svc_name} ↗</a>
  </div>
  <details class="wb-prompt-details">
    <summary>Ver prompt pronto</summary>
    <textarea class="wb-prompt-source" readonly>{escaped_prompt}</textarea>
  </details>
  <div class="wb-import-area">
    <label>Cole abaixo a resposta do {svc_name} (Markdown / LaTeX / Lean 4):</label>
    <textarea class="wb-paste-input" rows="5" placeholder="Dê Ctrl+V aqui e clique em Importar resposta (ou Ctrl+Enter)..."></textarea>
    <div class="wb-import-row">
      <span class="wb-feedback"></span>
      <button type="button" class="wb-btn wb-btn-import">Importar resposta</button>
    </div>
  </div>
</div>
""".strip()


class LLMService:
    def __init__(
        self,
        api_key: str = "",
        model_name: str = DEFAULT_MODEL,
        provider: str = "gemini_api",
        base_url: str = "",
        provider_config: dict[str, Any] | None = None,
    ) -> None:
        self.provider = (provider or "gemini_api").strip()
        cfg = dict(provider_config or {})
        self.api_key = (api_key or cfg.get("api_key") or "").strip()
        self.model_name = (model_name or cfg.get("model_name") or "").strip()
        self.base_url = (base_url or cfg.get("base_url") or "").strip()
        if self.base_url and self.provider != "gemini_api":
            try:
                validate_base_url(self.base_url, provider_kind=self.provider)
            except UnsafeBaseUrl as exc:
                raise ValueError(str(exc)) from exc
        self.service_key = (cfg.get("service") or "gemini_web").strip()

        if self.provider == "gemini_api" and not self.model_name:
            self.model_name = DEFAULT_MODEL
        elif self.provider == "openai_api" and not self.model_name:
            self.model_name = "gpt-4.1-mini"
        elif self.provider == "anthropic_api" and not self.model_name:
            self.model_name = "claude-sonnet-4-5"

    @classmethod
    def from_config(cls, cfg: AppConfig, override_provider: str | None = None) -> "LLMService":
        prov = (override_provider or cfg.provider or "ollama").strip()
        pcfg = cfg.get_provider_config(prov)
        return cls(
            api_key=pcfg.get("api_key", ""),
            model_name=pcfg.get("model_name", ""),
            provider=prov,
            base_url=pcfg.get("base_url", ""),
            provider_config=pcfg,
        )

    def _pick_ollama_model(self, root: str) -> str:
        res = list_models_for_provider("ollama", base_url=root)
        details = res.get("details") or []
        if not details:
            raise RuntimeError(
                "Ollama está rodando, mas nenhum modelo está instalado. "
                "Execute no terminal: ollama pull qwen2.5vl:7b ou ollama pull gemma3:12b"
            )
        vision = [d["id"] for d in details if d.get("vision")]
        return vision[0] if vision else details[0]["id"]

    def _pick_openai_compat_model(self, root: str, api_key: str) -> str:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        data = _http_json(f"{root}/models", headers=headers, timeout=15)
        ids = [str(m.get("id")).strip() for m in (data.get("data") or []) if m.get("id")]
        if not ids:
            raise RuntimeError(
                f"Nenhum modelo encontrado em {root}/models. Carregue um modelo no servidor local."
            )
        return ids[0]

    def _generate_ollama(self, prompt: str, image_bytes: bytes | None, system_prompt: str) -> str:
        root = _normalize_ollama_base(self.base_url)
        model = self.model_name or self._pick_ollama_model(root)
        user_msg: dict[str, Any] = {"role": "user", "content": prompt}
        if image_bytes:
            user_msg["images"] = [base64.b64encode(image_bytes).decode("ascii")]
        payload = {
            "model": model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                user_msg,
            ],
            "options": {"temperature": 0.2},
        }
        try:
            data = _http_json(f"{root}/api/chat", method="POST", payload=payload, timeout=240)
        except RuntimeError as exc:
            low = str(exc).lower()
            if image_bytes and any(k in low for k in ("image", "vision", "multimodal", "does not support")):
                raise RuntimeError(
                    f"O modelo Ollama '{model}' não suporta imagens (visão). "
                    "Baixe e selecione um modelo multimodal, por exemplo: "
                    "ollama pull qwen2.5vl:7b  ou  ollama pull gemma3:12b"
                ) from exc
            if "não foi possível conectar" in low or "connection refused" in low:
                raise RuntimeError(
                    f"Ollama não respondeu em {root}. Abra o app do Ollama ou execute 'ollama serve' no terminal."
                ) from exc
            raise
        content = ((data.get("message") or {}).get("content") or "").strip()
        if not content:
            raise RuntimeError(f"O modelo Ollama '{model}' retornou uma resposta vazia.")
        return content

    def _generate_openai_compat(self, prompt: str, image_bytes: bytes | None, system_prompt: str) -> str:
        default_url = {
            "lmstudio": "http://localhost:1234/v1",
            "local_openai": "http://localhost:8080/v1",
            "openai_api": "https://api.openai.com/v1",
        }.get(self.provider, "https://api.openai.com/v1")

        root = _normalize_openai_base(self.base_url, default_url)
        if self.provider == "openai_api" and not self.api_key:
            raise RuntimeError("Configure sua OpenAI API Key em Configurações → Conta via API.")

        model = self.model_name or self._pick_openai_compat_model(root, self.api_key)
        headers: dict[str, str] = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        if image_bytes:
            mime = _detect_mime_type(image_bytes)
            b64 = base64.b64encode(image_bytes).decode("ascii")
            user_content: Any = [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            ]
        else:
            user_content = prompt

        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
        }
        if not _is_reasoning_model(model):
            payload["temperature"] = 0.2

        timeout = 240 if self.provider in ("lmstudio", "local_openai") else 120
        try:
            data = _http_json(
                f"{root}/chat/completions",
                method="POST",
                payload=payload,
                headers=headers,
                timeout=timeout,
            )
        except RuntimeError as exc:
            if "temperature" in str(exc).lower() and "temperature" in payload:
                payload.pop("temperature", None)
                data = _http_json(
                    f"{root}/chat/completions",
                    method="POST",
                    payload=payload,
                    headers=headers,
                    timeout=timeout,
                )
            else:
                raise
        return _extract_openai_text(data)

    def _generate_anthropic(self, prompt: str, image_bytes: bytes | None, system_prompt: str) -> str:
        if not self.api_key:
            raise RuntimeError("Configure sua Anthropic API Key em Configurações → Conta via API.")
        root = _normalize_anthropic_base(self.base_url)
        model = self.model_name or "claude-sonnet-4-5"
        content_blocks: list[dict[str, Any]] = []
        if image_bytes:
            mime = _detect_mime_type(image_bytes)
            b64 = base64.b64encode(image_bytes).decode("ascii")
            content_blocks.append({
                "type": "image",
                "source": {"type": "base64", "media_type": mime, "data": b64},
            })
        content_blocks.append({"type": "text", "text": prompt})

        payload = {
            "model": model,
            "max_tokens": 4096,
            "system": system_prompt,
            "messages": [{"role": "user", "content": content_blocks}],
        }
        data = _http_json(
            f"{root}/v1/messages",
            method="POST",
            payload=payload,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            timeout=120,
        )
        texts = [
            str(b.get("text", ""))
            for b in (data.get("content") or [])
            if isinstance(b, dict) and b.get("type") == "text"
        ]
        result = "\n".join(texts).strip()
        if not result:
            raise RuntimeError("A API da Anthropic retornou uma resposta vazia.")
        return result

    def _generate_gemini(self, prompt: str, image_bytes: bytes | None, system_prompt: str) -> str:
        if not self.api_key:
            raise RuntimeError("Configure sua Gemini API Key em Configurações → Conta via API.")
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise RuntimeError(
                "Biblioteca google-genai não encontrada. Instale com 'pip install google-genai' "
                "ou use Ollama / OpenAI / Claude."
            ) from exc

        client = genai.Client(api_key=self.api_key)
        contents: list[Any] = []
        if image_bytes:
            mime = _detect_mime_type(image_bytes)
            contents.append(types.Part.from_bytes(data=image_bytes, mime_type=mime))
        contents.append(prompt)

        resp = client.models.generate_content(
            model=self.model_name or DEFAULT_MODEL,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.2,
            ),
        )
        text = (getattr(resp, "text", None) or "").strip()
        if not text:
            raise RuntimeError("A API do Gemini retornou uma resposta vazia.")
        return text

    def _generate(
        self,
        prompt: str,
        image_bytes: bytes | None = None,
        system_prompt: str | None = None,
    ) -> str:
        system_prompt = system_prompt or _system_prompt("pt-BR")
        if self.provider == "ollama":
            return self._generate_ollama(prompt, image_bytes, system_prompt)
        if self.provider in ("lmstudio", "local_openai", "openai_api"):
            return self._generate_openai_compat(prompt, image_bytes, system_prompt)
        if self.provider == "anthropic_api":
            return self._generate_anthropic(prompt, image_bytes, system_prompt)
        if self.provider == "gemini_api":
            return self._generate_gemini(prompt, image_bytes, system_prompt)
        if self.provider == "web_account":
            raise RuntimeError(
                "O modo Conta Web não envia chamadas diretas à API. Use os botões da ponte no caderno."
            )
        raise RuntimeError(f"Provedor não suportado: {self.provider}")

    def explain_crop(
        self,
        image_bytes: bytes,
        selected_text: str = "",
        language: str = "pt-BR",
    ) -> str:
        prompt = build_web_prompt("explain", selected_text=selected_text, language=language)
        return self._generate(
            prompt,
            image_bytes=image_bytes,
            system_prompt=_system_prompt(language),
        )

    def formalize_and_limits(
        self,
        image_bytes: bytes,
        previous_explanation: str = "",
        selected_text: str = "",
        language: str = "pt-BR",
    ) -> str:
        prompt = build_web_prompt(
            "formalize",
            previous_explanation=previous_explanation,
            selected_text=selected_text,
            language=language,
        )
        return self._generate(
            prompt,
            image_bytes=image_bytes,
            system_prompt=_system_prompt(language),
        )

    def prove_in_lean4(
        self,
        image_bytes: bytes | None,
        formalization_text: str = "",
        workspace_dir: str = "",
        max_retries: int = 4,
        selected_text: str = "",
        language: str = "pt-BR",
    ) -> tuple[str, str, LeanCheckResult]:
        attempts = max(1, min(8, int(max_retries or 1)))
        base_prompt = build_web_prompt(
            "lean",
            formalization_text=formalization_text,
            selected_text=selected_text,
            language=language,
        )

        last_md = ""
        last_code = ""
        last_check = LeanCheckResult(
            ok=False,
            status="unavailable",
            message="Verificação Lean 4 ainda não executada.",
            workspace_dir=workspace_dir,
        )

        prompt = base_prompt
        for attempt in range(1, attempts + 1):
            last_md = self._generate(
                prompt,
                image_bytes=image_bytes,
                system_prompt=_system_prompt(language),
            )
            last_code = extract_lean_code(last_md)
            last_check = verify_lean_code(last_code, workspace_dir=workspace_dir)

            if last_check.ok or last_check.status in ("unavailable", "empty"):
                break

            if attempt < attempts:
                err_excerpt = ((last_check.stdout + "\n" + last_check.stderr).strip())[:3000]
                prompt = (
                    f"{base_prompt}\n\n"
                    f"### Tentativa anterior ({attempt}/{attempts}) falhou no Lean 4 local\n"
                    f"Código anterior:\n```lean\n{last_code}\n```\n\n"
                    f"Erros reportados pelo compilador:\n```\n{err_excerpt}\n```\n\n"
                    "Corrija todos os erros mantendo o enunciado fiel ao recorte e devolva o código completo "
                    "em um único bloco ```lean ... ```."
                )

        if last_check.ok:
            badge = f"\n\n---\n**Status Lean 4 Local:** ✅ {last_check.message}"
        elif last_check.status == "unavailable":
            badge = f"\n\n---\n**Status Lean 4 Local:** ℹ️ {last_check.message}"
        else:
            err_tail = ((last_check.stdout + "\n" + last_check.stderr).strip())[:1500]
            badge = f"\n\n---\n**Status Lean 4 Local:** ⚠️ {last_check.message}"
            if err_tail:
                badge += f"\n\n```\n{err_tail}\n```"

        return last_md + badge, last_code, last_check

    def ask_followup(
        self,
        image_bytes: bytes | None,
        question: str,
        history_text: str = "",
        selected_text: str = "",
        language: str = "pt-BR",
    ) -> str:
        prompt = build_web_prompt(
            "followup",
            question=question,
            history_text=history_text,
            selected_text=selected_text,
            language=language,
        )
        return self._generate(
            prompt,
            image_bytes=image_bytes or None,
            system_prompt=_system_prompt(language),
        )