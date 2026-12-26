from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import urllib.parse
from dataclasses import asdict, dataclass

_SORRY_RE = re.compile(r"(?<![A-Za-z0-9_'])sorry(?![A-Za-z0-9_'])")


@dataclass
class LeanCheckResult:
    lean_installed: bool
    has_mathlib: bool
    success: bool
    has_sorry: bool
    stdout: str
    stderr: str
    message: str

    def to_dict(self) -> dict:
        return asdict(self)


def _strip_lean_comments_and_strings(lean_code: str) -> str:
    """Remove comentários (-- e /- ... -/ aninhados) e literais de string em Lean 4."""
    out: list[str] = []
    i = 0
    n = len(lean_code)
    block_depth = 0
    in_line_comment = False
    in_string = False

    while i < n:
        ch = lean_code[i]
        nxt = lean_code[i + 1] if i + 1 < n else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
                out.append("\n")
            i += 1
            continue

        if in_string:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == '"':
                in_string = False
                out.append(" ")
            i += 1
            continue

        if block_depth > 0:
            if ch == "/" and nxt == "-":
                block_depth += 1
                i += 2
            elif ch == "-" and nxt == "/":
                block_depth -= 1
                out.append(" ")
                i += 2
            else:
                if ch == "\n":
                    out.append("\n")
                i += 1
            continue

        if ch == "-" and nxt == "-":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "-":
            block_depth = 1
            i += 2
            continue
        if ch == '"':
            in_string = True
            out.append(" ")
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def contains_lean_sorry(lean_code: str) -> bool:
    cleaned = _strip_lean_comments_and_strings(lean_code or "")
    return bool(_SORRY_RE.search(cleaned))


def find_lean_executables() -> tuple[str | None, str | None]:
    lake_exe = shutil.which("lake")
    lean_exe = shutil.which("lean")

    elan_bin = os.path.join(os.path.expanduser("~"), ".elan", "bin")
    if not lake_exe:
        cand = os.path.join(elan_bin, "lake.exe" if os.name == "nt" else "lake")
        if os.path.isfile(cand):
            lake_exe = cand
    if not lean_exe:
        cand = os.path.join(elan_bin, "lean.exe" if os.name == "nt" else "lean")
        if os.path.isfile(cand):
            lean_exe = cand

    return lake_exe, lean_exe


def workspace_has_lakefile(workspace_dir: str) -> bool:
    if not workspace_dir or not os.path.isdir(workspace_dir):
        return False
    return (
        os.path.isfile(os.path.join(workspace_dir, "lakefile.toml"))
        or os.path.isfile(os.path.join(workspace_dir, "lakefile.lean"))
    )


def build_lean_web_url(lean_code: str) -> str:
    encoded = urllib.parse.quote(lean_code.strip(), safe="")
    return f"https://live.lean-lang.org/#code={encoded}"


def get_lean_status_summary(workspace_dir: str = "") -> str:
    lake_exe, lean_exe = find_lean_executables()
    if lake_exe or lean_exe:
        status = f"Lean 4 detectado ({lean_exe or lake_exe})"
        if workspace_has_lakefile(workspace_dir):
            status += " + Workspace Mathlib ativo."
        return status
    return "Lean 4 local nao instalado (o app gera o codigo e abre no Lean 4 Web em 1 clique)."


def check_lean_code(
    lean_code: str,
    workspace_dir: str = "",
    timeout_sec: int = 90,
) -> LeanCheckResult:
    lake_exe, lean_exe = find_lean_executables()
    has_sorry = contains_lean_sorry(lean_code)

    if not lean_exe and not lake_exe:
        return LeanCheckResult(
            lean_installed=False,
            has_mathlib=False,
            success=False,
            has_sorry=has_sorry,
            stdout="",
            stderr="",
            message=(
                "Lean 4 local nao foi detectado neste computador. "
                "Codigo gerado abaixo — clique em 'Abrir no Lean 4 Web' para verificar online com Mathlib."
            ),
        )

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    use_workspace = workspace_has_lakefile(workspace_dir) and bool(lake_exe)
    tmp_path: str | None = None

    try:
        tmp_kwargs: dict = {
            "mode": "w",
            "prefix": "ScratchStudy_",
            "suffix": ".lean",
            "delete": False,
            "encoding": "utf-8",
        }
        if use_workspace:
            tmp_kwargs["dir"] = workspace_dir

        with tempfile.NamedTemporaryFile(**tmp_kwargs) as tmp:
            tmp.write(lean_code)
            tmp_path = tmp.name

        if use_workspace:
            cmd = [lake_exe, "env", "lean", tmp_path]
            cwd = workspace_dir
        elif lean_exe:
            cmd = [lean_exe, tmp_path]
            cwd = None
        else:
            cmd = [lake_exe, "env", "lean", tmp_path]
            cwd = None

        proc = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            creationflags=creationflags,
        )

        ok = proc.returncode == 0
        if ok and not has_sorry:
            msg = "Verificado pelo compilador Lean 4 sem erros e sem sorry!"
        elif ok and has_sorry:
            msg = "Compilado pelo Lean 4, mas ainda contem 'sorry' (demonstracao parcial)."
        else:
            msg = "O compilador Lean 4 retornou erros de verificacao."

        return LeanCheckResult(
            lean_installed=True,
            has_mathlib=use_workspace,
            success=ok,
            has_sorry=has_sorry,
            stdout=proc.stdout.strip(),
            stderr=proc.stderr.strip(),
            message=msg,
        )

    except subprocess.TimeoutExpired:
        return LeanCheckResult(
            lean_installed=True,
            has_mathlib=use_workspace,
            success=False,
            has_sorry=has_sorry,
            stdout="",
            stderr="Tempo limite excedido ao compilar no Lean 4.",
            message="Compilacao excedeu o tempo limite.",
        )
    except Exception as exc:
        return LeanCheckResult(
            lean_installed=True,
            has_mathlib=use_workspace,
            success=False,
            has_sorry=has_sorry,
            stdout="",
            stderr=str(exc),
            message=f"Erro ao executar Lean 4: {exc}",
        )
    finally:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except OSError:
                pass