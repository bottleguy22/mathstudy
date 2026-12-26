from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid

_PRINT_JOBS_LOCK = threading.Lock()
_PRINT_JOBS: dict[str, tuple[float, bytes]] = {}
_PDF_SEMAPHORE = threading.Semaphore(1)


def cleanup_expired_print_jobs(max_age_sec: float = 120.0) -> None:
    now = time.time()
    with _PRINT_JOBS_LOCK:
        expired = [k for k, (ts, _) in _PRINT_JOBS.items() if now - ts > max_age_sec]
        for k in expired:
            _PRINT_JOBS.pop(k, None)


def get_print_job(token: str) -> bytes | None:
    with _PRINT_JOBS_LOCK:
        item = _PRINT_JOBS.get(token)
        return item[1] if item else None


def find_chromium_executable() -> str | None:
    candidates = [
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome"),
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Google\Chrome\Application\chrome.exe"),
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ]
    for exe in candidates:
        if exe and os.path.isfile(exe):
            return exe
    return None


def sanitize_pdf_filename(raw_name: str) -> str:
    name = (raw_name or "").strip()
    if name.lower().endswith(".pdf"):
        name = name[:-4]
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._-")[:64]
    if not cleaned:
        return "caderno_estudo.pdf"
    if not cleaned.lower().startswith("caderno_"):
        cleaned = f"caderno_{cleaned}"
    return f"{cleaned}.pdf"


def render_html_to_pdf_bytes(html_str: str, server_port: int) -> bytes:
    exe = find_chromium_executable()
    if not exe:
        raise RuntimeError("Navegador Edge/Chrome nao encontrado para conversao direta em PDF.")

    cleanup_expired_print_jobs()
    token = uuid.uuid4().hex
    html_bytes = html_str.encode("utf-8")

    with _PDF_SEMAPHORE:
        with _PRINT_JOBS_LOCK:
            _PRINT_JOBS[token] = (time.time(), html_bytes)

        doc_url = f"http://127.0.0.1:{server_port}/api/print_doc/{token}"
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

        try:
            with tempfile.TemporaryDirectory(prefix="mathstudy_pdf_") as tmpdir:
                out_pdf = os.path.join(tmpdir, "caderno.pdf")
                profile_dir = os.path.join(tmpdir, "profile")
                os.makedirs(profile_dir, exist_ok=True)

                last_stderr = ""
                for headless_flag in ("--headless=new", "--headless"):
                    if os.path.exists(out_pdf):
                        try:
                            os.remove(out_pdf)
                        except OSError:
                            pass
                    cmd = [
                        exe,
                        headless_flag,
                        "--disable-gpu",
                        "--no-first-run",
                        "--no-default-browser-check",
                        "--disable-extensions",
                        "--run-all-compositor-stages-before-draw",
                        "--virtual-time-budget=8000",
                        "--no-pdf-header-footer",
                        "--print-to-pdf-no-header",
                        f"--user-data-dir={profile_dir}",
                        f"--print-to-pdf={out_pdf}",
                        doc_url,
                    ]
                    proc = subprocess.run(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        timeout=45,
                        creationflags=creationflags,
                    )
                    last_stderr = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
                    if os.path.isfile(out_pdf) and os.path.getsize(out_pdf) > 200:
                        with open(out_pdf, "rb") as f:
                            pdf_bytes = f.read()
                        if pdf_bytes.startswith(b"%PDF"):
                            return pdf_bytes

                raise RuntimeError(
                    f"Falha ao gerar PDF via navegador headless. Detalhes: {last_stderr[:300]}"
                )
        finally:
            with _PRINT_JOBS_LOCK:
                _PRINT_JOBS.pop(token, None)
