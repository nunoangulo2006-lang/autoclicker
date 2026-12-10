"""Interfaz gráfica con tkinter.

Regla de oro: tkinter solo se toca desde el hilo principal. Los hilos del clicker y del
teclado mandan mensajes a una cola, y el hilo principal la revisa cada 30 ms (_poll).
"""
from __future__ import annotations

import queue
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import config as cfgmod
import profiles
from clicker import Clicker
from config import Config
from hotkeys import HotkeyListener, display_name

BUTTON_LABELS = {"left": "Izquierdo", "right": "Derecho", "middle": "Central"}
LABEL_TO_BUTTON = {v: k for k, v in BUTTON_LABELS.items()}
COUNTDOWN = 3  # segundos para llevar el ratón al juego al pulsar "Iniciar"

COLORS = {"off": "#c0392b", "on": "#27ae60", "wait": "#d68910"}


def _num(text: str, default: float) -> float:
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return default


class App:
    def __init__(self, root: tk.Tk, config: Config):
        self.root = root
        self.config = config
        self.events: queue.Queue = queue.Queue()
        self.clicker = Clicker(config, on_state=lambda on: self.events.put(("state", on)))
        self.hotkeys = HotkeyListener(
            lambda: {self.config.hotkey: lambda: self.events.put(("toggle", None))})
        self._countdown_job: str | None = None
        self._fixed_pos = config.position

        root.title("Autoclicker")
        root.resizable(False, False)
        self._build()
        self._load_vars()
        self._set_status("off")

        self.hotkeys.start()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll()

    # ------------------------------------------------------------------ UI

    def _build(self) -> None:
        pad = {"padx": 8, "pady": 4}
        main = ttk.Frame(self.root, padding=10)
        main.grid(sticky="nsew")

        self.status = tk.Label(main, font=("Segoe UI", 14, "bold"), fg="white", pady=6)
        self.status.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))

        # Perfiles
        prof = ttk.Frame(main)
        prof.grid(row=1, column=0, columnspan=2, sticky="ew", **pad)
        ttk.Label(prof, text="Perfil:").grid(row=0, column=0, sticky="w")
        self.v_profile = tk.StringVar()
        self.profile_box = ttk.Combobox(prof, textvariable=self.v_profile, state="readonly",
                                        width=18)
        self.profile_box.grid(row=0, column=1, padx=6)
        self.profile_box.bind("<<ComboboxSelected>>", lambda e: self._load_profile())
        ttk.Button(prof, text="Guardar", width=8,
                   command=self._save_profile).grid(row=0, column=2)
        ttk.Button(prof, text="Borrar", width=7,
                   command=self._delete_profile).grid(row=0, column=3, padx=(4, 0))
        self._refresh_profiles()

        # Velocidad
        speed = ttk.LabelFrame(main, text="Velocidad", padding=6)
        speed.grid(row=2, column=0, columnspan=2, sticky="ew", **pad)
        self.v_cps = tk.StringVar()
        self.v_jitter = tk.StringVar()
        ttk.Label(speed, text="Clics por segundo:").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(speed, from_=0.1, to=1000, increment=1, width=8,
                    textvariable=self.v_cps).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Label(speed, text="Variación aleatoria (%):").grid(row=1, column=0, sticky="w")
        ttk.Spinbox(speed, from_=0, to=50, increment=5, width=8,
                    textvariable=self.v_jitter).grid(row=1, column=1, sticky="w", padx=6)

        # Acción: ratón o tecla
        click = ttk.LabelFrame(main, text="Acción", padding=6)
        click.grid(row=3, column=0, columnspan=2, sticky="ew", **pad)
        self.v_action = tk.StringVar()
        self.v_button = tk.StringVar()
        self.v_double = tk.BooleanVar()
        self.v_mode = tk.StringVar()
        ttk.Radiobutton(click, text="Ratón:", value="mouse",
                        variable=self.v_action).grid(row=0, column=0, sticky="w")
        ttk.Combobox(click, textvariable=self.v_button, state="readonly", width=10,
                     values=list(BUTTON_LABELS.values())).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Radiobutton(click, text="Tecla:", value="key",
                        variable=self.v_action).grid(row=1, column=0, sticky="w")
        self.key_label = ttk.Label(click, font=("Segoe UI", 10, "bold"), width=10)
        self.key_label.grid(row=1, column=1, sticky="w", padx=6)
        self.key_btn = ttk.Button(click, text="Elegir", command=self._capture_key)
        self.key_btn.grid(row=1, column=2, sticky="w", padx=6)
        ttk.Checkbutton(click, text="Doble pulsación", variable=self.v_double).grid(
            row=0, column=2, sticky="w", padx=6)
        ttk.Radiobutton(click, text="Pulsaciones repetidas", value="click",
                        variable=self.v_mode).grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(click, text="Mantener pulsado", value="hold",
                        variable=self.v_mode).grid(row=2, column=2, sticky="w", padx=6)

        # Posición
        posf = ttk.LabelFrame(main, text="Posición", padding=6)
        posf.grid(row=4, column=0, columnspan=2, sticky="ew", **pad)
        self.v_posmode = tk.StringVar()
        ttk.Radiobutton(posf, text="Donde esté el cursor", value="cursor",
                        variable=self.v_posmode).grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(posf, text="Posición fija:", value="fixed",
                        variable=self.v_posmode).grid(row=1, column=0, sticky="w")
        self.pos_label = ttk.Label(posf, width=12)
        self.pos_label.grid(row=1, column=1, sticky="w")
        self.pos_btn = ttk.Button(posf, text=f"Capturar ({COUNTDOWN} s)",
                                  command=self._capture_position)
        self.pos_btn.grid(row=1, column=2, padx=6)

        # Límites
        lim = ttk.LabelFrame(main, text="Parar automáticamente (0 = nunca)", padding=6)
        lim.grid(row=5, column=0, columnspan=2, sticky="ew", **pad)
        self.v_limit_clicks = tk.StringVar()
        self.v_limit_secs = tk.StringVar()
        ttk.Label(lim, text="Tras N clics:").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(lim, from_=0, to=10**9, increment=100, width=10,
                    textvariable=self.v_limit_clicks).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Label(lim, text="Tras N segundos:").grid(row=1, column=0, sticky="w")
        ttk.Spinbox(lim, from_=0, to=10**6, increment=10, width=10,
                    textvariable=self.v_limit_secs).grid(row=1, column=1, sticky="w", padx=6)

        # Tecla rápida
        hk = ttk.Frame(main)
        hk.grid(row=6, column=0, columnspan=2, sticky="ew", **pad)
        ttk.Label(hk, text="Tecla activar/desactivar:").grid(row=0, column=0, sticky="w")
        self.hotkey_label = ttk.Label(hk, font=("Segoe UI", 10, "bold"), width=12)
        self.hotkey_label.grid(row=0, column=1, sticky="w", padx=6)
        self.hotkey_btn = ttk.Button(hk, text="Cambiar", command=self._capture_hotkey)
        self.hotkey_btn.grid(row=0, column=2)

        # Inicio / contador
        self.start_btn = ttk.Button(main, command=self._on_start_button)
        self.start_btn.grid(row=7, column=0, sticky="ew", **pad)
        self.clicks_label = ttk.Label(main, text="Clics: 0")
        self.clicks_label.grid(row=7, column=1, sticky="e", **pad)
        self.v_topmost = tk.BooleanVar()
        ttk.Checkbutton(main, text="Ventana siempre visible", variable=self.v_topmost,
                        command=lambda: self.root.attributes("-topmost", self.v_topmost.get())
                        ).grid(row=8, column=0, columnspan=2, sticky="w", padx=8)

    def _load_vars(self) -> None:
        c = self.config
        self.v_cps.set(f"{c.cps:g}")
        self.v_jitter.set(f"{c.jitter * 100:g}")
        self.v_action.set(c.action)
        self.v_button.set(BUTTON_LABELS[c.button])
        self.v_double.set(c.double)
        self.v_mode.set(c.mode)
        self.v_posmode.set("fixed" if c.position else "cursor")
        self.v_limit_clicks.set(str(c.limit_clicks))
        self.v_limit_secs.set(f"{c.limit_seconds:g}")
        self._refresh_labels()

    def _refresh_labels(self) -> None:
        p = self._fixed_pos
        self.pos_label.config(text=f"({p[0]}, {p[1]})" if p else "(sin capturar)")
        self.hotkey_label.config(text=display_name(self.config.hotkey))
        self.key_label.config(text=display_name(self.config.key))

    def _sync(self) -> None:
        """Pasa lo escrito en la ventana a la configuración, la valida y la guarda."""
        c = self.config
        c.cps = _num(self.v_cps.get(), c.cps)
        c.jitter = _num(self.v_jitter.get(), c.jitter * 100) / 100
        c.action = self.v_action.get()
        c.button = LABEL_TO_BUTTON.get(self.v_button.get(), "left")
        c.double = self.v_double.get()
        c.mode = self.v_mode.get()
        c.position = self._fixed_pos if self.v_posmode.get() == "fixed" else None
        c.limit_clicks = int(_num(self.v_limit_clicks.get(), c.limit_clicks))
        c.limit_seconds = _num(self.v_limit_secs.get(), c.limit_seconds)
        c.validate()
        if self.v_posmode.get() == "fixed" and not self._fixed_pos:
            self.v_posmode.set("cursor")
        self._load_vars()  # muestra los valores corregidos (p. ej. CPS fuera de rango)
        cfgmod.save(c)

    def _set_status(self, state: str, text: str | None = None) -> None:
        default = {"off": "DETENIDO", "on": "ACTIVO", "wait": ""}[state]
        self.status.config(text=text or default, bg=COLORS[state])
        busy = state != "off"
        hint = display_name(self.config.hotkey)
        self.start_btn.config(text=f"Detener ({hint})" if busy else f"Iniciar ({hint})")

    # ------------------------------------------------------------ perfiles

    def _refresh_profiles(self) -> None:
        self.profile_box.config(values=sorted(profiles.load_all(), key=str.lower))

    def _load_profile(self) -> None:
        if profiles.apply_profile(self.v_profile.get(), self.config):
            self._fixed_pos = self.config.position
            self._load_vars()
            cfgmod.save(self.config)

    def _save_profile(self) -> None:
        name = simpledialog.askstring("Guardar perfil", "Nombre del perfil (p. ej. el juego):",
                                      initialvalue=self.v_profile.get(), parent=self.root)
        name = (name or "").strip()
        if not name:
            return
        if name in profiles.load_all() and name != self.v_profile.get() and not \
                messagebox.askyesno("Guardar perfil", f"«{name}» ya existe. ¿Sobrescribirlo?"):
            return
        self._sync()
        profiles.save_profile(name, self.config)
        self._refresh_profiles()
        self.v_profile.set(name)

    def _delete_profile(self) -> None:
        name = self.v_profile.get()
        if name and messagebox.askyesno("Borrar perfil", f"¿Borrar el perfil «{name}»?"):
            profiles.delete_profile(name)
            self.v_profile.set("")
            self._refresh_profiles()

    # ------------------------------------------------------------ acciones

    def _on_start_button(self) -> None:
        if self._countdown_job or self.clicker.running:
            self._stop()
        else:
            # Cuenta atrás: si empezara ya, haría clic sobre este mismo botón.
            self._sync()
            self._countdown(COUNTDOWN)

    def _countdown(self, n: int) -> None:
        if n == 0:
            self._countdown_job = None
            self.clicker.start()
            return
        self._set_status("wait", f"Empieza en {n}…  (lleva el ratón al juego)")
        self._countdown_job = self.root.after(1000, self._countdown, n - 1)

    def _stop(self) -> None:
        if self._countdown_job:
            self.root.after_cancel(self._countdown_job)
            self._countdown_job = None
            self._set_status("off")
        self.clicker.stop()

    def _toggle_from_hotkey(self) -> None:
        if self._countdown_job or self.clicker.running:
            self._stop()
        else:
            self._sync()
            self.clicker.start()  # con la tecla no hace falta cuenta atrás

    def _capture_position(self, n: int = COUNTDOWN) -> None:
        if n > 0:
            self.pos_btn.config(text=f"Mueve el ratón… {n}", state="disabled")
            self.root.after(1000, self._capture_position, n - 1)
            return
        self._fixed_pos = list(self.clicker.cursor_position())
        self.v_posmode.set("fixed")
        self.pos_btn.config(text=f"Capturar ({COUNTDOWN} s)", state="normal")
        self._sync()

    def _capture_hotkey(self) -> None:
        self.hotkey_btn.config(text="Pulsa una tecla… (Esc cancela)", state="disabled")
        self.hotkeys.capture_next(lambda name: self.events.put(("captured", ("hotkey", name))))

    def _capture_key(self) -> None:
        self.key_btn.config(text="Pulsa… (Esc)", state="disabled")
        self.hotkeys.capture_next(lambda name: self.events.put(("captured", ("key", name))))

    # ------------------------------------------------------- bucle de eventos

    def _poll(self) -> None:
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "state":
                    self._set_status("on" if value else "off")
                elif kind == "toggle":
                    self._toggle_from_hotkey()
                elif kind == "captured":
                    target, name = value
                    if name != "esc":
                        setattr(self.config, target, name)
                        if target == "key":
                            self.v_action.set("key")
                        self._sync()
                    self.hotkey_btn.config(text="Cambiar", state="normal")
                    self.key_btn.config(text="Elegir", state="normal")
                    self._refresh_labels()
                    if not self.clicker.running and not self._countdown_job:
                        self._set_status("off")
        except queue.Empty:
            pass
        self.clicks_label.config(text=f"Clics: {self.clicker.clicks}")
        self.root.after(30, self._poll)

    def _on_close(self) -> None:
        self._stop()
        self.hotkeys.stop()
        self.clicker.shutdown()
        self._sync()
        self.root.destroy()


def run(config: Config) -> None:
    root = tk.Tk()
    App(root, config)
    root.mainloop()
