import os
import shutil
import subprocess
import tempfile
import urllib.parse
from dataclasses import dataclass, asdict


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


def check_lean_code(lean_code: str, workspace_dir: str = "", timeout_sec: int = 90) -> LeanCheckResult:
    lake_exe, lean_exe = find_lean_executables()
    has_sorry = "sorry" in lean_code

    if not lean_exe and not lake_exe:
        return LeanCheckResult(
            lean_installed=False,
            has_mathlib=False,
            success=False,
            has_sorry=has_sorry,
            stdout="",
            stderr="",
            message=(
                "Lean 4 local nao foi detectado neste Windows. "
                "Codigo gerado abaixo — clique em 'Abrir no Lean 4 Web' para verificar online com Mathlib."
            ),
        )

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    use_workspace = workspace_has_lakefile(workspace_dir) and bool(lake_exe)

    try:
        if use_workspace:
            scratch_path = os.path.join(workspace_dir, "ScratchStudy.lean")
            with open(scratch_path, "w", encoding="utf-8") as f:
                f.write(lean_code)
            cmd = [lake_exe, "env", "lean", scratch_path]
            proc = subprocess.run(
                cmd,
                cwd=workspace_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
                creationflags=creationflags,
            )
            has_mathlib = True
        else:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".lean", delete=False, encoding="utf-8"
            ) as tmp:
                tmp.write(lean_code)
                tmp_path = tmp.name
            try:
                cmd = [lean_exe or lake_exe, tmp_path]
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout_sec,
                    creationflags=creationflags,
                )
            finally:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            has_mathlib = False

        ok = proc.returncode == 0
        if ok and not has_sorry:
            msg = "Verificado pelo compilador Lean 4 sem erros e sem sorry!"
        elif ok and has_sorry:
            msg = "Compilado pelo Lean 4, mas ainda contem 'sorry' (demonstracao parcial)."
        else:
            msg = "O compilador Lean 4 retornou erros de verificacao."

        return LeanCheckResult(
            lean_installed=True,
            has_mathlib=has_mathlib,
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
