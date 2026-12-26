# -*- mode: python ; coding: utf-8 -*-
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
WEB_ROOT = os.path.join(ROOT, "web")

datas = []
for current_dir, subdirs, filenames in os.walk(WEB_ROOT):
    subdirs[:] = [name for name in subdirs if name.lower() not in {"cache", "__pycache__"}]
    relative_dir = os.path.relpath(current_dir, WEB_ROOT)
    destination = os.path.join("web", "" if relative_dir == "." else relative_dir)
    for filename in filenames:
        source = os.path.join(current_dir, filename)
        datas.append((source, destination))

assets_dir = os.path.join(ROOT, "assets")
if os.path.isdir(assets_dir):
    datas.append((assets_dir, "assets"))

icon_candidates = [
    os.path.join(ROOT, "assets", "vellum.ico"),
    os.path.join(WEB_ROOT, "icon.ico"),
]
icon_file = next((path for path in icon_candidates if os.path.isfile(path)), None)

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=[
        "google.genai",
        "google.genai.types",
        "markdown",
        "markdown.extensions.tables",
        "markdown.extensions.fenced_code",
        "markdown.extensions.nl2br",
        "markdown.extensions.sane_lists",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "scipy", "pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Vellum",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=icon_file,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Vellum",
)
