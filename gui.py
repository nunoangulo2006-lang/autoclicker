"""Interfaz gráfica con tkinter.

Regla de oro: tkinter solo se toca desde el hilo principal. Los hilos del clicker, del
reproductor de macros y del teclado mandan mensajes a una cola, y el hilo principal la
revisa cada 30 ms (_poll).
"""
from __future__ import annotations

import queue
import tkinter as tk
import traceback
from tkinter import messagebox, simpledialog, ttk

import config as cfgmod
import macro as macromod
import profiles
from clicker import Clicker
from config import Config
from hotkeys import HotkeyListener, display_name
from tray import TrayIcon, make_icon

BUTTON_LABELS = {"left": "Izquierdo", "right": "Derecho", "middle": "Central"}
LABEL_TO_BUTTON = {v: k for k, v in BUTTON_LABELS.items()}
COUNTDOWN = 3  # segundos para llevar el ratón al juego al usar los botones de la ventana

COLORS = {"off": "#c0392b", "on": "#27ae60", "wait": "#d68910",
          "rec": "#8e44ad", "play": "#2471a3"}

HOTKEY_LABELS = {"hotkey": "Autoclicker on/off:",
                 "record_hotkey": "Grabar macro:",
                 "play_hotkey": "Reproducir macro:"}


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
        self.player = macromod.Player(on_state=lambda on: self.events.put(("state", on)))
        self.recorder = macromod.Recorder(self._hotkey_names)
        self.hotkeys = HotkeyListener(lambda: {
            self.config.hotkey: lambda: self.events.put(("toggle", None)),
            self.config.record_hotkey: lambda: self.events.put(("record", None)),
            self.config.play_hotkey: lambda: self.events.put(("play", None)),
        })
        self._countdown_job: str | None = None
        self._countdown_text = ""
        self._fixed_pos = config.position

        self._tray_state: tuple[str, str] | None = None
        self.tray: TrayIcon | None = None
        try:
            self.tray = TrayIcon(on_show=lambda: self.events.put(("show", None)),
                                 on_toggle=lambda: self.events.put(("toggle", None)),
                                 on_quit=lambda: self.events.put(("quit", None)))
            self.tray.start()
        except Exception:  # sin bandeja el programa sigue funcionando igual
            traceback.print_exc()
            self.tray = None

        root.title("Autoclicker")
        root.resizable(False, False)
        self._set_window_icon()
        self._build()
        self._load_vars()
        root.bind("<Unmap>", self._on_unmap)

        self.hotkeys.start()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll()

    def _set_window_icon(self) -> None:
        try:
            from PIL import ImageTk
            self._window_icon = ImageTk.PhotoImage(make_icon("#27ae60"))  # guardar referencia
            self.root.iconphoto(True, self._window_icon)
        except Exception:
            pass

    def _on_unmap(self, event) -> None:
        """Al minimizar, esconder la ventana y dejar solo el icono de la bandeja."""
        if (event.widget is self.root and self.tray and self.v_to_tray.get()
                and self.root.state() == "iconic"):
            self.root.withdraw()

    def _show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _hotkey_names(self) -> set[str]:
        c = self.config
        return {c.hotkey, c.record_hotkey, c.play_hotkey}

    # ------------------------------------------------------------------ UI

    def _build(self) -> None:
        pad = {"padx": 8, "pady": 4}
        main = ttk.Frame(self.root, padding=10)
        main.grid(sticky="nsew")

        self.status = tk.Label(main, font=("Segoe UI", 14, "bold"), fg="white", pady=6)
        self.status.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        # Perfiles
        prof = ttk.Frame(main)
        prof.grid(row=1, column=0, sticky="ew", **pad)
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

        tabs = ttk.Notebook(main)
        tabs.grid(row=2, column=0, sticky="ew", **pad)
        clicker_tab = ttk.Frame(tabs, padding=4)
        macro_tab = ttk.Frame(tabs, padding=4)
        tabs.add(clicker_tab, text="Autoclicker")
        tabs.add(macro_tab, text="Macros")
        self._build_clicker_tab(clicker_tab, pad)
        self._build_macro_tab(macro_tab, pad)

        # Teclas rápidas (globales, valen para todos los perfiles)
        hk = ttk.LabelFrame(main, text="Teclas rápidas", padding=6)
        hk.grid(row=3, column=0, sticky="ew", **pad)
        self.hotkey_labels: dict[str, ttk.Label] = {}
        self.hotkey_btns: dict[str, ttk.Button] = {}
        for row, (target, text) in enumerate(HOTKEY_LABELS.items()):
            ttk.Label(hk, text=text).grid(row=row, column=0, sticky="w")
            label = ttk.Label(hk, font=("Segoe UI", 10, "bold"), width=12)
            label.grid(row=row, column=1, sticky="w", padx=6)
            btn = ttk.Button(hk, text="Cambiar",
                             command=lambda t=target: self._capture(t))
            btn.grid(row=row, column=2, pady=1)
            self.hotkey_labels[target] = label
            self.hotkey_btns[target] = btn

        opts = ttk.Frame(main)
        opts.grid(row=4, column=0, sticky="w", padx=8)
        self.v_topmost = tk.BooleanVar()
        ttk.Checkbutton(opts, text="Ventana siempre visible", variable=self.v_topmost,
                        command=lambda: self.root.attributes("-topmost", self.v_topmost.get())
                        ).grid(row=0, column=0, sticky="w")
        self.v_to_tray = tk.BooleanVar(value=self.tray is not None)
        ttk.Checkbutton(opts, text="Minimizar a la bandeja", variable=self.v_to_tray,
                        state="normal" if self.tray else "disabled"
                        ).grid(row=0, column=1, sticky="w", padx=(12, 0))

    def _build_clicker_tab(self, tab: ttk.Frame, pad: dict) -> None:
        # Velocidad
        speed = ttk.LabelFrame(tab, text="Velocidad", padding=6)
        speed.grid(row=0, column=0, columnspan=2, sticky="ew", **pad)
        self.v_cps = tk.StringVar()
        self.v_jitter = tk.StringVar()
        ttk.Label(speed, text="Clics por segundo:").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(speed, from_=0.1, to=1000, increment=1, width=8,
                    textvariable=self.v_cps).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Label(speed, text="Variación aleatoria (%):").grid(row=1, column=0, sticky="w")
        ttk.Spinbox(speed, from_=0, to=50, increment=5, width=8,
                    textvariable=self.v_jitter).grid(row=1, column=1, sticky="w", padx=6)

        # Acción: ratón o tecla
        click = ttk.LabelFrame(tab, text="Acción", padding=6)
        click.grid(row=1, column=0, columnspan=2, sticky="ew", **pad)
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
        self.key_btn = ttk.Button(click, text="Elegir", command=lambda: self._capture("key"))
        self.key_btn.grid(row=1, column=2, sticky="w", padx=6)
        ttk.Checkbutton(click, text="Doble pulsación", variable=self.v_double).grid(
            row=0, column=2, sticky="w", padx=6)
        ttk.Radiobutton(click, text="Pulsaciones repetidas", value="click",
                        variable=self.v_mode).grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Radiobutton(click, text="Mantener pulsado", value="hold",
                        variable=self.v_mode).grid(row=2, column=2, sticky="w", padx=6)

        # Posición
        posf = ttk.LabelFrame(tab, text="Posición", padding=6)
        posf.grid(row=2, column=0, columnspan=2, sticky="ew", **pad)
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
        lim = ttk.LabelFrame(tab, text="Parar automáticamente (0 = nunca)", padding=6)
        lim.grid(row=3, column=0, columnspan=2, sticky="ew", **pad)
        self.v_limit_clicks = tk.StringVar()
        self.v_limit_secs = tk.StringVar()
        ttk.Label(lim, text="Tras N clics:").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(lim, from_=0, to=10**9, increment=100, width=10,
                    textvariable=self.v_limit_clicks).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Label(lim, text="Tras N segundos:").grid(row=1, column=0, sticky="w")
        ttk.Spinbox(lim, from_=0, to=10**6, increment=10, width=10,
                    textvariable=self.v_limit_secs).grid(row=1, column=1, sticky="w", padx=6)

        # Inicio / contador
        self.start_btn = ttk.Button(tab, command=self._on_start_button)
        self.start_btn.grid(row=4, column=0, sticky="ew", **pad)
        self.clicks_label = ttk.Label(tab, text="Clics: 0")
        self.clicks_label.grid(row=4, column=1, sticky="e", **pad)

    def _build_macro_tab(self, tab: ttk.Frame, pad: dict) -> None:
        sel = ttk.Frame(tab)
        sel.grid(row=0, column=0, columnspan=2, sticky="ew", **pad)
        ttk.Label(sel, text="Macro:").grid(row=0, column=0, sticky="w")
        self.v_macro = tk.StringVar()
        self.macro_box = ttk.Combobox(sel, textvariable=self.v_macro, state="readonly", width=20)
        self.macro_box.grid(row=0, column=1, padx=6)
        self.macro_box.bind("<<ComboboxSelected>>", lambda e: self._refresh_macro_info())
        ttk.Button(sel, text="Borrar", width=7,
                   command=self._delete_macro).grid(row=0, column=2)
        self.macro_info = ttk.Label(tab, foreground="#555")
        self.macro_info.grid(row=1, column=0, columnspan=2, sticky="w", padx=8)

        rec = ttk.LabelFrame(tab, text="Grabar", padding=6)
        rec.grid(row=2, column=0, columnspan=2, sticky="ew", **pad)
        self.v_record_moves = tk.BooleanVar(value=True)
        ttk.Checkbutton(rec, text="Grabar también el movimiento del ratón",
                        variable=self.v_record_moves).grid(row=0, column=0, sticky="w")
        self.record_btn = ttk.Button(rec, command=self._on_record_button)
        self.record_btn.grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.record_hint = ttk.Label(rec, foreground="#555", wraplength=330, justify="left")
        self.record_hint.grid(row=2, column=0, sticky="w", pady=(4, 0))

        play = ttk.LabelFrame(tab, text="Reproducir", padding=6)
        play.grid(row=3, column=0, columnspan=2, sticky="ew", **pad)
        self.v_macro_repeat = tk.StringVar()
        self.v_macro_speed = tk.StringVar()
        ttk.Label(play, text="Repeticiones (0 = sin fin):").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(play, from_=0, to=10**6, increment=1, width=8,
                    textvariable=self.v_macro_repeat).grid(row=0, column=1, sticky="w", padx=6)
        ttk.Label(play, text="Velocidad (x):").grid(row=1, column=0, sticky="w")
        ttk.Spinbox(play, values=("0.25", "0.5", "1", "1.5", "2", "3", "5"), width=8,
                    textvariable=self.v_macro_speed).grid(row=1, column=1, sticky="w", padx=6)
        self.play_btn = ttk.Button(play, command=self._on_play_button)
        self.play_btn.grid(row=2, column=0, sticky="w", pady=(4, 0))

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
        self.v_macro_repeat.set(str(c.macro_repeat))
        self.v_macro_speed.set(f"{c.macro_speed:g}")
        self._refresh_macros(select=c.macro)
        self._refresh_labels()

    def _refresh_labels(self) -> None:
        c = self.config
        p = self._fixed_pos
        self.pos_label.config(text=f"({p[0]}, {p[1]})" if p else "(sin capturar)")
        self.key_label.config(text=display_name(c.key))
        for target, label in self.hotkey_labels.items():
            label.config(text=display_name(getattr(c, target)))
        rec = display_name(c.record_hotkey)
        self.record_hint.config(
            text=f"Consejo: ve al juego y pulsa {rec} para empezar y {rec} para terminar. "
                 "Así no se graba el paso por esta ventana.")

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
        c.macro = self.v_macro.get()
        c.macro_repeat = int(_num(self.v_macro_repeat.get(), c.macro_repeat))
        c.macro_speed = _num(self.v_macro_speed.get(), c.macro_speed)
        c.validate()
        if self.v_posmode.get() == "fixed" and not self._fixed_pos:
            self.v_posmode.set("cursor")
        self._load_vars()  # muestra los valores corregidos (p. ej. CPS fuera de rango)
        cfgmod.save(c)

    def _refresh_status(self) -> None:
        """Se llama en cada _poll: el estado sale de lo que está pasando ahora mismo."""
        c = self.config
        if self._countdown_job:
            state, text = "wait", self._countdown_text
        elif self.recorder.recording:
            state = "rec"
            text = f"GRABANDO ({self.recorder.event_count})  ·  {display_name(c.record_hotkey)} para terminar"
        elif self.player.running:
            total = "∞" if c.macro_repeat == 0 else c.macro_repeat
            state, text = "play", f"MACRO  ·  vuelta {self.player.loop}/{total}"
        elif self.clicker.running:
            state, text = "on", "ACTIVO"
        else:
            state, text = "off", "DETENIDO"
        if self.status.cget("text") != text:
            self.status.config(text=text, bg=COLORS[state])
        if self.tray and self._tray_state != (state, text):
            self._tray_state = (state, text)
            self.tray.set_state("off" if state == "wait" else state, text)

        busy = self._countdown_job is not None
        hk, rec, play = (display_name(c.hotkey), display_name(c.record_hotkey),
                         display_name(c.play_hotkey))
        self.start_btn.config(text=f"Detener ({hk})" if busy or self.clicker.running
                              else f"Iniciar ({hk})")
        self.record_btn.config(text=f"Terminar grabación ({rec})" if self.recorder.recording
                               else f"Grabar nueva ({rec})")
        self.play_btn.config(text=f"Detener ({play})" if busy or self.player.running
                             else f"Reproducir ({play})")
        self.clicks_label.config(text=f"Clics: {self.clicker.clicks}")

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

    # -------------------------------------------------------------- macros

    def _refresh_macros(self, select: str | None = None) -> None:
        names = macromod.list_macros()
        self.macro_box.config(values=names)
        if select is not None:
            self.v_macro.set(select if select in names else "")
        self._refresh_macro_info()

    def _refresh_macro_info(self) -> None:
        name = self.v_macro.get()
        m = macromod.load_macro(name) if name else None
        self.macro_info.config(
            text=f"{len(m.events)} eventos · {m.duration:.1f} s" if m else "Ninguna macro elegida")

    def _delete_macro(self) -> None:
        name = self.v_macro.get()
        if name and messagebox.askyesno("Borrar macro", f"¿Borrar la macro «{name}»?"):
            macromod.delete_macro(name)
            self._refresh_macros(select="")
            self._sync()

    def _start_recording(self) -> None:
        self._stop_all()
        self.recorder.record_moves = self.v_record_moves.get()
        self.recorder.start()

    def _finish_recording(self, from_button: bool = False) -> None:
        recorded = self.recorder.stop()
        if from_button:
            _trim_final_click(recorded)  # el clic en "Terminar grabación" no es parte de la macro
        if not recorded.events:
            messagebox.showinfo("Macro", "No se grabó nada.")
            return
        existing = set(macromod.list_macros())
        n = len(existing) + 1
        while f"Macro {n}" in existing:
            n += 1
        name = simpledialog.askstring("Guardar macro",
                                      f"{len(recorded.events)} eventos, {recorded.duration:.1f} s.\n"
                                      "Nombre de la macro:",
                                      initialvalue=f"Macro {n}", parent=self.root)
        if not (name or "").strip():
            return
        try:
            saved = macromod.save_macro(name, recorded)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Macro", f"No se pudo guardar: {exc}")
            return
        self._refresh_macros(select=saved)
        self._sync()

    def _on_record_button(self) -> None:
        if self.recorder.recording:
            self._finish_recording(from_button=True)
        else:
            self._start_recording()

    def _play_macro(self) -> None:
        self._sync()
        m = macromod.load_macro(self.config.macro) if self.config.macro else None
        if not m or not m.events:
            messagebox.showinfo("Macro", "Elige primero una macro (o graba una).")
            return
        self.clicker.stop()
        self.player.play(m, self.config.macro_repeat, self.config.macro_speed)

    def _on_play_button(self) -> None:
        if self._countdown_job or self.player.running:
            self._stop_all()
        elif self.v_macro.get():
            self._sync()
            self._countdown(COUNTDOWN, self._play_macro)
        else:
            messagebox.showinfo("Macro", "Elige primero una macro (o graba una).")

    # ------------------------------------------------------------ acciones

    def _on_start_button(self) -> None:
        if self._countdown_job or self.clicker.running:
            self._stop_all()
        else:
            # Cuenta atrás: si empezara ya, haría clic sobre este mismo botón.
            self._sync()
            self._countdown(COUNTDOWN, self._start_clicker)

    def _start_clicker(self) -> None:
        self.player.stop()
        self.clicker.start()

    def _countdown(self, n: int, action) -> None:
        if n == 0:
            self._countdown_job = None
            action()
            return
        self._countdown_text = f"Empieza en {n}…  (lleva el ratón al juego)"
        self._countdown_job = self.root.after(1000, self._countdown, n - 1, action)

    def _stop_all(self) -> None:
        if self._countdown_job:
            self.root.after_cancel(self._countdown_job)
            self._countdown_job = None
        self.clicker.stop()
        self.player.stop()

    def _on_hotkey(self, kind: str) -> None:
        if kind == "record":
            if self.recorder.recording:
                self._finish_recording()
            else:
                self._start_recording()
        elif self.recorder.recording:
            return  # mientras se graba, las otras teclas rápidas no hacen nada
        elif self._countdown_job or self.clicker.running or self.player.running:
            self._stop_all()
        elif kind == "toggle":
            self._sync()
            self._start_clicker()  # con la tecla no hace falta cuenta atrás
        elif kind == "play":
            self._play_macro()

    def _capture_position(self, n: int = COUNTDOWN) -> None:
        if n > 0:
            self.pos_btn.config(text=f"Mueve el ratón… {n}", state="disabled")
            self.root.after(1000, self._capture_position, n - 1)
            return
        self._fixed_pos = list(self.clicker.cursor_position())
        self.v_posmode.set("fixed")
        self.pos_btn.config(text=f"Capturar ({COUNTDOWN} s)", state="normal")
        self._sync()

    def _capture(self, target: str) -> None:
        """Espera la siguiente tecla para `target` (key, hotkey, record_hotkey, play_hotkey)."""
        btn = self.key_btn if target == "key" else self.hotkey_btns[target]
        btn.config(text="Pulsa… (Esc)", state="disabled")
        self.hotkeys.capture_next(lambda name: self.events.put(("captured", (target, name))))

    def _on_captured(self, target: str, name: str) -> None:
        if name != "esc":
            if target != "key":
                # Si la tecla ya la usaba otra función, se intercambian.
                for other in HOTKEY_LABELS:
                    if other != target and getattr(self.config, other) == name:
                        setattr(self.config, other, getattr(self.config, target))
            setattr(self.config, target, name)
            if target == "key":
                self.v_action.set("key")
            self._sync()
        self.key_btn.config(text="Elegir", state="normal")
        for btn in self.hotkey_btns.values():
            btn.config(text="Cambiar", state="normal")
        self._refresh_labels()

    # ------------------------------------------------------- bucle de eventos

    def _poll(self) -> None:
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind in ("toggle", "record", "play"):
                    self._on_hotkey(kind)
                elif kind == "captured":
                    self._on_captured(*value)
                elif kind == "show":
                    self._show_window()
                elif kind == "quit":
                    self._on_close()
                    return
                # "state": no hace falta nada, _refresh_status lo refleja abajo
        except queue.Empty:
            pass
        self._refresh_status()
        self.root.after(30, self._poll)

    def _on_close(self) -> None:
        self._stop_all()
        if self.recorder.recording:
            self.recorder.stop()
        self.hotkeys.stop()
        self.clicker.shutdown()
        self.player.shutdown()
        if self.tray:
            self.tray.stop()
        self._sync()
        self.root.destroy()


def _trim_final_click(m: macromod.Macro) -> None:
    """Quita el último clic izquierdo (y lo que venga detrás) si es lo último de la macro."""
    for i in range(len(m.events) - 1, -1, -1):
        e = m.events[i]
        if e.get("type") == "button" and e.get("button") == "left" and e.get("pressed"):
            rest = m.events[i + 1:]
            if all(x.get("type") == "move" or (x.get("type") == "button" and not x.get("pressed"))
                   for x in rest):
                del m.events[i:]
                m.duration = m.events[-1]["t"] if m.events else 0.0
            return
        if e.get("type") not in ("move", "button"):
            return


def run(config: Config) -> None:
    root = tk.Tk()
    App(root, config)
    root.mainloop()
