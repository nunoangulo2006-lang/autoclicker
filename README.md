# Autoclicker

Autoclicker para videojuegos en Windows, hecho en Python. Hace clics o pulsa teclas a la velocidad que elijas, graba y reproduce macros y se controla con teclas rápidas aunque estés dentro del juego.

<p align="center"><img src="docs/screenshot.png" alt="Ventana del autoclicker" width="380"></p>

## Funciones

- **Clics o teclas** a la velocidad exacta que pidas (de 0,1 a 1000 por segundo), con botón izquierdo, derecho o central, o con cualquier tecla.
- **Pulsaciones repetidas o mantener pulsado**, simples o dobles.
- **Posición fija** opcional: captura un punto de la pantalla y hace clic siempre ahí.
- **Variación aleatoria** del ritmo, para que los clics no sean perfectamente regulares.
- **Parada automática** tras N clics o N segundos.
- **Macros**: graba ratón y teclado con una tecla, y reprodúcelos las veces que quieras y a la velocidad que quieras.
- **Perfiles**: guarda los ajustes de cada juego con un nombre.
- **Icono en la bandeja del sistema**: cambia de color según el estado, y la ventana se puede esconder ahí.

## Teclas rápidas

Funcionan en todo Windows, aunque la ventana activa sea el juego. Se pueden cambiar desde la ventana.Tienes también opcion de cambiar las teclas asignadas para la aplicación.

| Tecla | Acción |
|---|---|
| `F6` | Activar / desactivar el autoclicker |
| `F9` | Empezar / terminar la grabación de una macro |
| `F10` | Reproducir / parar la macro seleccionada |

## Descarga

Descarga `Autoclicker.exe` desde [Releases](../../releases). No necesita instalar nada.

> **¿Windows bloquea el .exe?** Como no está firmado digitalmente, *Smart App Control* puede bloquearlo, y SmartScreen o el antivirus pueden avisar (es un falso positivo típico de los programas hechos con PyInstaller). En ese caso, ejecútalo desde el código fuente como se explica abajo.

## Ejecutar desde el código fuente

Requiere Python 3.10 o superior.

```powershell
git clone https://github.com/nunoangulo2006-lang/autoclicker.git
cd autoclicker
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

python main.py          # interfaz gráfica
python main.py --cli    # versión por consola (F6 on/off, Esc salir)
```

## Crear el .exe

```powershell
pip install -r requirements-dev.txt
python build.py
```

El ejecutable queda en `dist/Autoclicker.exe`.

## Problemas frecuentes

| Problema | Solución |
|---|---|
| Los clics no llegan al juego | El juego se ejecuta como administrador: ejecuta también el autoclicker como administrador. |
| No funciona en pantalla completa | Pon el juego en modo "ventana sin bordes". |
| La posición fija no cuadra | Vuelve a capturarla si has cambiado la resolución o el escalado de Windows. |

## Estructura

| Archivo | Qué hace |
|---|---|
| `main.py` | Punto de entrada (interfaz o consola) |
| `gui.py` | Interfaz gráfica (tkinter) |
| `clicker.py` | Motor de clics en su propio hilo |
| `macro.py` | Grabación y reproducción de macros |
| `hotkeys.py` | Teclas rápidas globales |
| `config.py` / `profiles.py` | Ajustes y perfiles (JSON) |
| `timing.py` | Temporización precisa |
| `tray.py` | Icono de la bandeja del sistema |
| `build.py` | Crea el .exe con PyInstaller |

Los ajustes se guardan en `config.json`, `profiles.json` y `macros/`, junto al programa.

## Uso responsable

Úsalo en juegos para un jugador, juegos *idle* o servidores donde esté permitido. En juegos online con anti-cheat, los clics automáticos pueden llevar a un baneo: revisa antes las normas del juego.

## Licencia

[MIT](LICENSE)
