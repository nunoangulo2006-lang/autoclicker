"""Versión por consola: útil para probar rápido sin interfaz."""
from __future__ import annotations

import threading

from clicker import Clicker
from config import Config
from hotkeys import HotkeyListener, display_name


def run(config: Config) -> None:
    clicker = Clicker(config, on_state=lambda on: print(
        "[ACTIVO]" if on else f"[DETENIDO] {clicker.clicks} clics", flush=True))
    done = threading.Event()
    hotkeys = HotkeyListener(lambda: config.hotkey, clicker.toggle, extra={"esc": done.set})
    hotkeys.start()

    print(f"Autoclicker: {config.cps:g} CPS, botón {config.button}, modo {config.mode}")
    print(f"{display_name(config.hotkey)} = activar/desactivar · ESC = salir")
    try:
        while not done.wait(0.2):  # espera corta para que Ctrl+C también funcione
            pass
    except KeyboardInterrupt:
        pass
    finally:
        hotkeys.stop()
        clicker.shutdown()
        print("Adiós.")
