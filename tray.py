"""Icono en la bandeja del sistema (junto al reloj de Windows).

pystray corre en su propio hilo: sus acciones solo mandan mensajes, nunca tocan tkinter.
"""
from __future__ import annotations

from typing import Callable

import pystray
from PIL import Image, ImageDraw

COLORS = {"off": "#c0392b", "on": "#27ae60", "rec": "#8e44ad", "play": "#2471a3"}


def make_icon(color: str, size: int = 64) -> Image.Image:
    """Dibuja un puntero de ratón blanco sobre un círculo del color del estado."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((2, 2, size - 2, size - 2), fill=color)
    s = size / 64
    arrow = [(24, 14), (24, 48), (32, 40), (38, 52), (44, 49), (38, 37), (48, 37)]
    d.polygon([(x * s, y * s) for x, y in arrow], fill="white")
    return img


class TrayIcon:
    def __init__(self, on_show: Callable[[], None], on_toggle: Callable[[], None],
                 on_quit: Callable[[], None]):
        self._images = {state: make_icon(color) for state, color in COLORS.items()}
        self._state = "off"
        menu = pystray.Menu(
            pystray.MenuItem("Mostrar ventana", lambda: on_show(), default=True),
            pystray.MenuItem("Autoclicker on/off", lambda: on_toggle()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Salir", lambda: on_quit()),
        )
        self._icon = pystray.Icon("autoclicker", self._images["off"], "Autoclicker", menu)

    def start(self) -> None:
        self._icon.run_detached()

    def stop(self) -> None:
        self._icon.stop()

    def set_state(self, state: str, tooltip: str) -> None:
        if state in self._images and state != self._state:
            self._state = state
            self._icon.icon = self._images[state]
        self._icon.title = f"Autoclicker · {tooltip}"[:127]  # límite de Windows
