"""Macros: grabar y reproducir secuencias de ratón y teclado.

Una macro es una lista de eventos con su instante ("t", en segundos desde el inicio):
    {"t": 0.52, "type": "move",   "x": 100, "y": 200}
    {"t": 0.80, "type": "button", "x": 100, "y": 200, "button": "left", "pressed": true}
    {"t": 1.10, "type": "scroll", "x": 100, "y": 200, "dx": 0, "dy": -1}
    {"t": 1.50, "type": "key",    "key": "e", "pressed": true}
Se guardan como JSON en la carpeta macros/.
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from pynput import keyboard, mouse
from pynput.keyboard import Controller as KeyboardController
from pynput.mouse import Button, Controller as MouseController

from config import app_dir
from hotkeys import key_to_name, name_to_key
from timing import TimerResolution, wait_until

MACROS_DIR = app_dir() / "macros"
MOVE_INTERVAL = 0.01  # como mucho 100 movimientos de ratón por segundo: suficiente y ligero


@dataclass
class Macro:
    events: list[dict] = field(default_factory=list)
    duration: float = 0.0

    def to_dict(self) -> dict:
        return {"version": 1, "duration": round(self.duration, 4), "events": self.events}

    @classmethod
    def from_dict(cls, data: dict) -> "Macro":
        events = [e for e in data.get("events", []) if isinstance(e, dict) and "t" in e]
        last = max((float(e["t"]) for e in events), default=0.0)
        return cls(events, max(float(data.get("duration", 0.0)), last))


# ---------------------------------------------------------------- grabación

class Recorder:
    def __init__(self, ignore_keys: Callable[[], set[str]], record_moves: bool = True):
        """`ignore_keys` devuelve las teclas que no se graban (las teclas rápidas)."""
        self._ignore_keys = ignore_keys
        self.record_moves = record_moves
        self._events: list[dict] = []
        self._lock = threading.Lock()
        self._t0 = 0.0
        self._last_move = -1.0
        self._listeners: list = []

    @property
    def recording(self) -> bool:
        return bool(self._listeners)

    @property
    def event_count(self) -> int:
        return len(self._events)

    def start(self) -> None:
        if self.recording:
            return
        self._events = []
        self._t0 = time.perf_counter()
        self._last_move = -1.0
        self._listeners = [
            mouse.Listener(on_move=self._on_move, on_click=self._on_click,
                           on_scroll=self._on_scroll),
            keyboard.Listener(on_press=lambda k: self._on_key(k, True),
                              on_release=lambda k: self._on_key(k, False)),
        ]
        for listener in self._listeners:
            listener.start()

    def stop(self) -> Macro:
        for listener in self._listeners:
            listener.stop()
        self._listeners = []
        with self._lock:
            return Macro(list(self._events), time.perf_counter() - self._t0)

    def _add(self, **event) -> None:
        event["t"] = round(time.perf_counter() - self._t0, 4)
        with self._lock:
            self._events.append(event)

    def _on_move(self, x, y) -> None:
        if not self.record_moves:
            return
        now = time.perf_counter()
        if now - self._last_move >= MOVE_INTERVAL:
            self._last_move = now
            self._add(type="move", x=int(x), y=int(y))

    def _on_click(self, x, y, button, pressed) -> None:
        self._add(type="button", x=int(x), y=int(y), button=button.name, pressed=pressed)

    def _on_scroll(self, x, y, dx, dy) -> None:
        self._add(type="scroll", x=int(x), y=int(y), dx=int(dx), dy=int(dy))

    def _on_key(self, key, pressed: bool) -> None:
        name = key_to_name(key)
        if name and name not in self._ignore_keys():
            self._add(type="key", key=name, pressed=pressed)


# ------------------------------------------------------------- reproducción

class Player:
    def __init__(self, on_state: Callable[[bool], None] | None = None):
        self.on_state = on_state  # se llama desde el hilo del reproductor
        self.loop = 0             # vuelta actual (para mostrarla en la interfaz)
        self._mouse = MouseController()
        self._keyboard = KeyboardController()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def play(self, macro: Macro, repeat: int = 1, speed: float = 1.0) -> None:
        """repeat = 0 repite sin fin hasta que se llame a stop()."""
        if self.running or not macro.events:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, args=(macro, repeat, speed),
                                        name="macro-player", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def toggle(self, macro: Macro, repeat: int = 1, speed: float = 1.0) -> None:
        if self.running:
            self.stop()
        else:
            self.play(macro, repeat, speed)

    def shutdown(self) -> None:
        self.stop()
        if self._thread:
            self._thread.join(timeout=1)

    def _notify(self, running: bool) -> None:
        if self.on_state:
            try:
                self.on_state(running)
            except Exception:
                traceback.print_exc()

    def _run(self, macro: Macro, repeat: int, speed: float) -> None:
        held_buttons: set[str] = set()
        held_keys: set[str] = set()
        self._notify(True)
        try:
            with TimerResolution():
                self.loop = 0
                while repeat == 0 or self.loop < repeat:
                    self.loop += 1
                    start = time.perf_counter()
                    for event in macro.events:
                        if not wait_until(start + event["t"] / speed, self._stop):
                            return
                        self._do(event, held_buttons, held_keys)
                    if not wait_until(start + macro.duration / speed, self._stop):
                        return
        except Exception:
            traceback.print_exc()
        finally:
            # Nunca dejar nada pulsado si se para a mitad de la macro.
            for name in held_buttons:
                self._mouse.release(Button[name])
            for name in held_keys:
                self._keyboard.release(name_to_key(name))
            self._notify(False)

    def _do(self, event: dict, held_buttons: set[str], held_keys: set[str]) -> None:
        try:
            kind = event["type"]
            if kind in ("move", "button", "scroll"):
                self._mouse.position = (event["x"], event["y"])
            if kind == "button":
                name = event["button"]
                if event["pressed"]:
                    self._mouse.press(Button[name])
                    held_buttons.add(name)
                else:
                    self._mouse.release(Button[name])
                    held_buttons.discard(name)
            elif kind == "scroll":
                self._mouse.scroll(event["dx"], event["dy"])
            elif kind == "key":
                name = event["key"]
                if event["pressed"]:
                    self._keyboard.press(name_to_key(name))
                    held_keys.add(name)
                else:
                    self._keyboard.release(name_to_key(name))
                    held_keys.discard(name)
        except (KeyError, ValueError, TypeError):
            pass  # evento dañado en el JSON: se salta


# ---------------------------------------------------------------- archivos

def safe_name(name: str) -> str:
    """Nombre válido como archivo de Windows."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")[:80]


def list_macros(folder: Path = MACROS_DIR) -> list[str]:
    return sorted((p.stem for p in folder.glob("*.json")), key=str.lower)


def save_macro(name: str, macro: Macro, folder: Path = MACROS_DIR) -> str:
    name = safe_name(name)
    if not name:
        raise ValueError("Nombre de macro vacío")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(macro.to_dict()), encoding="utf-8")
    return name


def load_macro(name: str, folder: Path = MACROS_DIR) -> Macro | None:
    try:
        return Macro.from_dict(json.loads((folder / f"{safe_name(name)}.json")
                                          .read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        print(f"No se pudo cargar la macro «{name}»: {exc}", file=sys.stderr)
        return None


def delete_macro(name: str, folder: Path = MACROS_DIR) -> None:
    (folder / f"{safe_name(name)}.json").unlink(missing_ok=True)
