from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_NAME = "MathStudyStudio"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_resource_root() -> Path:
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_user_data_dir() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        data_dir = Path(base) / APP_NAME
    elif sys.platform == "darwin":
        data_dir = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        data_dir = Path(base) / APP_NAME

    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def get_config_path() -> Path:
    data_dir = get_user_data_dir()
    target = data_dir / "config.json"
    if target.exists():
        return target

    candidates = []
    if is_frozen():
        candidates.append(Path(sys.executable).resolve().parent / "config.json")
    candidates.append(get_resource_root() / "config.json")

    for legacy in candidates:
        if not legacy.is_file() or legacy.resolve() == target.resolve():
            continue
        shutil.copy2(legacy, target)
        break
    return target


def get_web_dir() -> Path:
    return get_resource_root() / "web"


def get_profile_dir() -> Path:
    profile = get_user_data_dir() / "AppProfile"
    profile.mkdir(parents=True, exist_ok=True)
    return profile


def get_cache_dir() -> Path:
    cache = get_user_data_dir() / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    return cache


def get_log_path() -> Path:
    return get_user_data_dir() / "app.log"
