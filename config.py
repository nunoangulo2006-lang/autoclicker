"""Ajustes del autoclicker: se guardan en config.json junto al programa."""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

BUTTONS = ("left", "right", "middle")
MODES = ("click", "hold")
ACTIONS = ("mouse", "key")


def app_dir() -> Path:
    """Carpeta del programa (también cuando está empaquetado como .exe)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


CONFIG_PATH = app_dir() / "config.json"


@dataclass
class Config:
    cps: float = 10.0               # clics por segundo
    action: str = "mouse"           # mouse = hacer clic | key = pulsar una tecla
    key: str = "space"              # tecla a pulsar cuando action == "key"
    button: str = "left"            # left | right | middle
    double: bool = False            # doble clic en cada pulsación
    mode: str = "click"             # click = clics repetidos | hold = mantener pulsado
    position: list[int] | None = None  # None = donde esté el cursor; [x, y] = posición fija
    jitter: float = 0.0             # variación aleatoria del intervalo (0.0 - 0.5 = 0 % - 50 %)
    limit_clicks: int = 0           # 0 = sin límite
    limit_seconds: float = 0.0      # 0 = sin límite
    hotkey: str = "f6"              # tecla para activar/desactivar
    record_hotkey: str = "f9"       # empezar/parar la grabación de una macro
    play_hotkey: str = "f10"        # reproducir/parar la macro seleccionada
    macro: str = ""                 # macro seleccionada
    macro_repeat: int = 1           # veces que se repite (0 = sin fin)
    macro_speed: float = 1.0        # 2.0 = el doble de rápido

    def validate(self) -> "Config":
        self.cps = min(max(float(self.cps), 0.1), 1000.0)
        self.action = self.action if self.action in ACTIONS else "mouse"
        self.key = str(self.key or "space").lower()
        self.button = self.button if self.button in BUTTONS else "left"
        self.double = bool(self.double)
        self.mode = self.mode if self.mode in MODES else "click"
        try:
            x, y = (int(v) for v in self.position) if self.position else (None, None)
            self.position = [x, y] if x is not None else None
        except (TypeError, ValueError):
            self.position = None
        self.jitter = min(max(float(self.jitter), 0.0), 0.5)
        self.limit_clicks = max(int(self.limit_clicks), 0)
        self.limit_seconds = max(float(self.limit_seconds), 0.0)
        self.macro = str(self.macro or "")
        self.macro_repeat = max(int(self.macro_repeat), 0)
        self.macro_speed = min(max(float(self.macro_speed), 0.1), 10.0)

        # Teclas rápidas: Esc está reservado (cancelar/salir) y no pueden repetirse.
        defaults = {"hotkey": "f6", "record_hotkey": "f9", "play_hotkey": "f10"}
        used: set[str] = set()
        for name, default in defaults.items():
            value = str(getattr(self, name) or default).lower()
            if value == "esc" or value in used:
                spare = [default] + [f"f{n}" for n in range(1, 13)]
                value = next(k for k in spare if k not in used)
            setattr(self, name, value)
            used.add(value)
        if self.key == self.hotkey:  # si no, la tecla pulsada apagaría el propio clicker
            self.key = "space"
        return self


def load(path: Path = CONFIG_PATH) -> Config:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        known = {f.name for f in fields(Config)}
        return Config(**{k: v for k, v in data.items() if k in known}).validate()
    except (OSError, ValueError, TypeError):
        return Config()


def save(config: Config, path: Path = CONFIG_PATH) -> None:
    try:
        path.write_text(json.dumps(asdict(config), indent=2), encoding="utf-8")
    except OSError as exc:
        print(f"No se pudo guardar la configuración: {exc}", file=sys.stderr)
