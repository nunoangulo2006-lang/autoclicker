"""Autoclicker para videojuegos.

    python main.py          -> interfaz gráfica
    python main.py --cli    -> versión por consola
"""
from __future__ import annotations

import argparse
import ctypes
import sys

import config as cfgmod


def enable_dpi_awareness() -> None:
    """Sin esto, con el escalado de Windows (125 %, 150 %…) las posiciones del ratón no cuadran."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # por monitor
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Autoclicker para videojuegos")
    parser.add_argument("--cli", action="store_true", help="usar la versión por consola")
    parser.add_argument("--cps", type=float, help="clics por segundo (sobrescribe el guardado)")
    args = parser.parse_args()

    enable_dpi_awareness()
    config = cfgmod.load()
    if args.cps:
        config.cps = args.cps
        config.validate()

    if args.cli:
        import cli
        cli.run(config)
    else:
        import gui
        gui.run(config)


if __name__ == "__main__":
    main()
