"""Crea dist/Autoclicker.exe con PyInstaller.

    pip install -r requirements-dev.txt
    python build.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tray import make_icon

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"

# pynput y pystray eligen su "backend" (Windows/Linux/Mac) al importarse, así que
# PyInstaller no los detecta solo: hay que decirle cuáles incluir.
HIDDEN_IMPORTS = [
    "pynput.keyboard._win32",
    "pynput.mouse._win32",
    "pystray._win32",
]


def main() -> None:
    BUILD.mkdir(exist_ok=True)
    icon = BUILD / "icon.ico"
    make_icon("#27ae60", 256).save(icon, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onefile",          # un único .exe
        "--noconsole",        # sin ventana negra de consola
        "--name", "Autoclicker",
        "--icon", str(icon),
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(BUILD),
        "--specpath", str(BUILD),
    ]
    for module in HIDDEN_IMPORTS:
        cmd += ["--hidden-import", module]
    cmd.append(str(ROOT / "main.py"))

    print(" ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)
    print(f"\nListo: {ROOT / 'dist' / 'Autoclicker.exe'}")


if __name__ == "__main__":
    main()
