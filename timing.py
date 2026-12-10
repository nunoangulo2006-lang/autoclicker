"""Utilidades de temporización precisa, compartidas por el clicker y el reproductor de macros."""
from __future__ import annotations

import ctypes
import sys
import threading
import time

# Los últimos milisegundos de cada espera se hacen "en activo" para clavar el momento.
_SPIN_MARGIN = 0.0015


class TimerResolution:
    """Sube la resolución del temporizador de Windows a 1 ms dentro del bloque `with`
    (por defecto es ~15,6 ms, lo que limitaría los CPS a unos 60)."""

    def __enter__(self):
        if sys.platform == "win32":
            ctypes.windll.winmm.timeBeginPeriod(1)
        return self

    def __exit__(self, *exc):
        if sys.platform == "win32":
            ctypes.windll.winmm.timeEndPeriod(1)


def wait_until(target: float, stop: threading.Event) -> bool:
    """Espera hasta el instante `target` de time.perf_counter().
    Devuelve False si `stop` se activa mientras tanto (respuesta inmediata)."""
    while True:
        remaining = target - time.perf_counter()
        if remaining <= 0:
            return not stop.is_set()
        if remaining > _SPIN_MARGIN:
            if stop.wait(remaining - _SPIN_MARGIN):
                return False
        elif stop.is_set():
            return False
        else:
            time.sleep(0)
