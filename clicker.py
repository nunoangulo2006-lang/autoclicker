"""Motor de clics: corre en su propio hilo para no bloquear la interfaz ni el teclado."""
from __future__ import annotations

import ctypes
import random
import sys
import threading
import time
import traceback
from dataclasses import replace
from typing import Callable

from pynput.keyboard import Controller as KeyboardController
from pynput.mouse import Button, Controller

from config import Config
from hotkeys import name_to_key

BUTTONS = {"left": Button.left, "right": Button.right, "middle": Button.middle}

# Los últimos milisegundos antes de cada clic se esperan "en activo" para clavar el intervalo.
_SPIN_MARGIN = 0.0015


class _TimerResolution:
    """Sube la resolución del temporizador de Windows a 1 ms mientras se hace clic
    (por defecto es ~15,6 ms, lo que limitaría los CPS a unos 60)."""

    def __enter__(self):
        if sys.platform == "win32":
            ctypes.windll.winmm.timeBeginPeriod(1)
        return self

    def __exit__(self, *exc):
        if sys.platform == "win32":
            ctypes.windll.winmm.timeEndPeriod(1)


class Clicker:
    def __init__(self, config: Config, on_state: Callable[[bool], None] | None = None):
        self.config = config
        self.on_state = on_state  # se llama (desde el hilo del clicker) al empezar/terminar
        self.clicks = 0
        self._mouse = Controller()
        self._keyboard = KeyboardController()
        self._start = threading.Event()  # pide empezar una sesión
        self._stop = threading.Event()   # pide terminar la sesión actual
        self._quit = threading.Event()
        self._active = False
        self._thread = threading.Thread(target=self._run, name="clicker", daemon=True)
        self._thread.start()

    # --- API pública (segura desde cualquier hilo) ---

    @property
    def running(self) -> bool:
        return self._active or self._start.is_set()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._start.set()

    def stop(self) -> None:
        self._stop.set()

    def toggle(self) -> None:
        if self.running:
            self.stop()
        else:
            self.start()

    def shutdown(self) -> None:
        self._quit.set()
        self._stop.set()
        self._start.set()
        self._thread.join(timeout=1)

    def cursor_position(self) -> tuple[int, int]:
        x, y = self._mouse.position
        return int(x), int(y)

    # --- Hilo del clicker ---

    def _run(self) -> None:
        while True:
            self._start.wait()
            if self._quit.is_set():
                return
            self._active = True
            self._start.clear()
            self._notify(True)
            try:
                # Copia de los ajustes: cambiarlos a mitad no afecta a la sesión en curso.
                self._session(replace(self.config))
            except Exception:
                traceback.print_exc()
            finally:
                self._active = False
                self._notify(False)

    def _notify(self, running: bool) -> None:
        if self.on_state:
            try:
                self.on_state(running)
            except Exception:
                traceback.print_exc()

    def _actions(self, cfg: Config):
        """Devuelve (pulsar, soltar) para un ratón o una tecla, según la configuración."""
        if cfg.action == "key":
            key = name_to_key(cfg.key)
            return (lambda: self._keyboard.press(key)), (lambda: self._keyboard.release(key))
        button = BUTTONS.get(cfg.button, Button.left)
        return (lambda: self._mouse.press(button)), (lambda: self._mouse.release(button))

    def _session(self, cfg: Config) -> None:
        press, release = self._actions(cfg)
        pos = tuple(cfg.position) if cfg.position and cfg.action == "mouse" else None
        self.clicks = 0
        t0 = time.perf_counter()
        deadline = t0 + cfg.limit_seconds if cfg.limit_seconds > 0 else None

        if pos:
            self._mouse.position = pos

        if cfg.mode == "hold":
            self._hold(press, release, deadline)
            return

        interval = 1.0 / cfg.cps
        count = 2 if cfg.double else 1
        next_t = t0
        with _TimerResolution():
            while not self._stop.is_set():
                if pos:
                    self._mouse.position = pos
                for _ in range(count):
                    press()
                    release()
                self.clicks += 1
                if cfg.limit_clicks and self.clicks >= cfg.limit_clicks:
                    break

                # Se programa el siguiente clic sobre el reloj, no "dormir X": así el error
                # no se acumula y los CPS reales coinciden con los configurados.
                next_t += interval * (1 + random.uniform(-cfg.jitter, cfg.jitter))
                now = time.perf_counter()
                if next_t < now - interval:
                    next_t = now  # muy retrasados (el PC se trabó): no recuperar a ráfagas
                if deadline and next_t >= deadline:
                    break
                if not self._sleep_until(next_t):
                    break

    def _hold(self, press, release, deadline: float | None) -> None:
        press()
        try:
            timeout = None if deadline is None else max(0.0, deadline - time.perf_counter())
            self._stop.wait(timeout)
        finally:
            release()

    def _sleep_until(self, target: float) -> bool:
        """Espera hasta `target`. Devuelve False si se pidió parar mientras tanto."""
        while True:
            remaining = target - time.perf_counter()
            if remaining <= 0:
                return not self._stop.is_set()
            if remaining > _SPIN_MARGIN:
                if self._stop.wait(remaining - _SPIN_MARGIN):
                    return False
            elif self._stop.is_set():
                return False
            else:
                time.sleep(0)
