"""Perfiles: ajustes guardados con nombre (uno por juego, por ejemplo) en profiles.json."""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, fields
from pathlib import Path

from config import Config, app_dir

PROFILES_PATH = app_dir() / "profiles.json"

# Ajustes globales: no forman parte de un perfil, así cargar uno no te cambia las teclas.
GLOBAL_FIELDS = {"hotkey", "record_hotkey", "play_hotkey"}


def load_all(path: Path = PROFILES_PATH) -> dict[str, dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(k): v for k, v in data.items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}


def _write(profiles: dict[str, dict], path: Path) -> None:
    try:
        path.write_text(json.dumps(profiles, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        print(f"No se pudieron guardar los perfiles: {exc}", file=sys.stderr)


def save_profile(name: str, config: Config, path: Path = PROFILES_PATH) -> None:
    profiles = load_all(path)
    profiles[name] = {k: v for k, v in asdict(config).items() if k not in GLOBAL_FIELDS}
    _write(profiles, path)


def delete_profile(name: str, path: Path = PROFILES_PATH) -> None:
    profiles = load_all(path)
    if profiles.pop(name, None) is not None:
        _write(profiles, path)


def apply_profile(name: str, config: Config, path: Path = PROFILES_PATH) -> bool:
    """Copia los ajustes del perfil sobre `config` (sin tocar los globales)."""
    data = load_all(path).get(name)
    if data is None:
        return False
    known = {f.name for f in fields(Config)} - GLOBAL_FIELDS
    for key, value in data.items():
        if key in known:
            setattr(config, key, value)
    try:
        config.validate()
    except (TypeError, ValueError):
        return False
    return True
