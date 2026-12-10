"""Escucha global del teclado: funciona aunque la ventana activa sea el juego."""
from __future__ import annotations

import threading
import traceback
from typing import Callable

from pynput import keyboard
from pynput.keyboard import Key, KeyCode


def key_to_name(key) -> str | None:
    """Convierte una tecla de pynput en un nombre estable: 'f6', 'x', 'scroll_lock', 'vk65'…"""
    if isinstance(key, Key):
        return key.name
    if isinstance(key, KeyCode):
        if key.char and key.char.isprintable():
            return key.char.lower()
        if key.vk is not None:
            return f"vk{key.vk}"
    return None


def name_to_key(name: str):
    """Inverso de key_to_name: de 'f6' / 'x' / 'vk65' a una tecla que pynput puede pulsar."""
    if name in Key.__members__:
        return Key[name]
    if name.startswith("vk") and name[2:].isdigit():
        return KeyCode.from_vk(int(name[2:]))
    return KeyCode.from_char(name)


def display_name(name: str) -> str:
    return name.replace("_", " ").upper()


def _key_id(key):
    """Identificador físico de la tecla (no cambia con Shift), para detectar la autorrepetición."""
    if isinstance(key, Key):
        return key.value.vk
    return getattr(key, "vk", None) or getattr(key, "char", None)


class HotkeyListener:
    def __init__(self, get_bindings: Callable[[], dict[str, Callable[[], None]]]):
        """`get_bindings` devuelve {nombre_tecla: acción}. Se consulta en cada pulsación,
        así que cambiar una tecla en los ajustes tiene efecto al momento."""
        self._get_bindings = get_bindings
        self._capture_cb: Callable[[str], None] | None = None
        self._down: set = set()
        self._lock = threading.Lock()
        self._listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)

    def start(self) -> None:
        self._listener.start()

    def stop(self) -> None:
        self._listener.stop()

    def capture_next(self, callback: Callable[[str], None]) -> None:
        """La siguiente tecla pulsada se entrega a `callback` en vez de procesarse."""
        with self._lock:
            self._capture_cb = callback

    def _on_press(self, key) -> None:
        try:
            kid = _key_id(key)
            if kid in self._down:  # autorrepetición al mantener la tecla: se ignora
                return
            self._down.add(kid)

            name = key_to_name(key)
            if name is None:
                return
            with self._lock:
                capture, self._capture_cb = self._capture_cb, None
            if capture:
                capture(name)
                return
            action = self._get_bindings().get(name)
            if action:
                action()
        except Exception:  # una excepción aquí mataría el listener
            traceback.print_exc()

    def _on_release(self, key) -> None:
        self._down.discard(_key_id(key))
