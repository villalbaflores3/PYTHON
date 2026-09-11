# -*- coding: utf-8 -*-
"""
Lanzador grafico - Automatizacion CELEX
Ejecuta datavoice.py y wishpos_global_division_v2.py con controles de parametros,
programacion de hora de arranque e intervalo de repeticion.
"""
import sys
import os
import subprocess
import threading
from datetime import datetime, timedelta, date
from pathlib import Path

# En la distribucion PyInstaller, Tcl/Tk vive dentro de _internal. Definir
# estas rutas antes de importar tkinter evita que Tcl busque init.tcl junto
# al ejecutable o en instalaciones incompletas de Python.
if hasattr(sys, "_MEIPASS"):
    _bundle_dir = Path(sys._MEIPASS)
    _tcl_dir = _bundle_dir / "_tcl_data"
    _tk_dir = _bundle_dir / "_tk_data"
    if (_tcl_dir / "init.tcl").exists():
        os.environ["TCL_LIBRARY"] = str(_tcl_dir)
    if (_tk_dir / "tk.tcl").exists():
        os.environ["TK_LIBRARY"] = str(_tk_dir)

import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox

def _detectar_onedrive_python() -> Path:
    """Detecta la carpeta OneDrive\\PYTHON en la maquina actual."""
    import os, winreg
    for var in ("OneDriveCommercial", "OneDrive"):
        base = os.environ.get(var, "")
        if base:
            p = Path(base) / "PYTHON"
            if p.exists():
                return p
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"SOFTWARE\Microsoft\OneDrive\Accounts\Business1")
        folder, _ = winreg.QueryValueEx(key, "UserFolder")
        winreg.CloseKey(key)
        p = Path(folder) / "PYTHON"
        if p.exists():
            return p
    except Exception:
        pass
    up = Path(os.environ.get("USERPROFILE", ""))
    if up.exists():
        for d in sorted(up.iterdir()):
            if "onedrive" in d.name.lower() and d.is_dir():
                p = d / "PYTHON"
                if p.exists():
                    return p
    return Path(r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\PYTHON")


def _detectar_python() -> Path:
    """Encuentra un interprete Python instalado en la maquina actual que tenga Playwright."""
    import shutil, os, subprocess

    candidatos = []
    found = shutil.which("python") or shutil.which("python3")
    if found:
        candidatos.append(Path(found))
    appdata = Path(os.environ.get("LOCALAPPDATA", ""))
    candidatos += sorted((appdata / "Programs" / "Python").glob("Python*/python.exe"), reverse=True)

    for p in candidatos:
        if not p.exists():
            continue
        try:
            r = subprocess.run(
                [str(p), "-c", "import playwright, pandas, numpy, openpyxl, win32com.client, mysql.connector"],
                                capture_output=True, timeout=10)
            if r.returncode == 0:
                return p
        except Exception:
            continue

    return candidatos[0] if candidatos else Path(r"C:\Users\ANALISTA_CC\AppData\Local\Programs\Python\Python313\python.exe")


_ONEDRIVE = _detectar_onedrive_python()

if hasattr(sys, "_MEIPASS"):
    PYTHON    = _detectar_python()
    BASE_DIR  = _ONEDRIVE / "Automatizacion"
    # Los ejecutables auxiliares (CC2, Actualizar, etc.) se publican en
    # PYTHON\dist_exe, no junto al ejecutable de este lanzador.
    _DIST_EXE = _ONEDRIVE / "dist_exe"
else:
    PYTHON    = Path(sys.executable)
    BASE_DIR  = Path(__file__).parent
    _DIST_EXE = _ONEDRIVE / "dist_exe"

SCRIPT_DATAVOICE   = BASE_DIR / "datavoice.py"
SCRIPT_WISHPOS     = BASE_DIR / "wishpos_global_division_v2.py"
SCRIPT_CC1         = _ONEDRIVE / "Querys" / "AlimentarDB" / "CC1" / "CC1.py"
SCRIPT_CC2         = _ONEDRIVE / "Querys" / "AlimentarDB" / "Limpieza" / "CC2.py"
SCRIPT_SEGUIMIENTO = _ONEDRIVE / "Automatizacion" / "SeguimientoFolios.py"
SCRIPT_ACTUALIZAR  = _ONEDRIVE / "Querys" / "CONSULTAS" / "Actualizar.py"


def _cmd_script(script_py: Path, exe_name: str, extra_args: list = None,
                preferir_py: bool = False) -> list:
    """Crea el comando, permitiendo ejecutar el codigo .py directamente."""
    exe = _DIST_EXE / exe_name
    if preferir_py and script_py.exists():
        cmd = [str(PYTHON), str(script_py)]
    elif exe.exists():
        cmd = [str(exe)]
    elif script_py.exists():
        cmd = [str(PYTHON), str(script_py)]
    else:
        return []
    if extra_args:
        cmd.extend(extra_args)
    return cmd

COLOR_BG    = "#f0f2f5"
COLOR_PANEL = "#ffffff"
COLOR_AZUL  = "#0063B2"
COLOR_VERDE = "#107c10"
COLOR_ROJO  = "#d13438"






def _lunes_n(a, m, n):
    d = date(a, m, 1)
    return d + timedelta(days=(0 - d.weekday()) % 7) + timedelta(weeks=n - 1)

def _festivos(a):
    return {date(a,1,1), _lunes_n(a,2,1), _lunes_n(a,3,3),
            date(a,5,1), date(a,9,16), _lunes_n(a,11,3), date(a,12,25)}

def fecha_habil(n):
    hoy = date.today()
    fest = _festivos(hoy.year) | _festivos(hoy.year - 1)
    f, cnt = hoy, 0
    while cnt < n:
        f -= timedelta(days=1)
        if f.weekday() != 6 and f not in fest:
            cnt += 1
    return f


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Automatizacion CELEX")
        self.configure(bg=COLOR_BG)
        self.resizable(False, False)
        self._timer_hora      = None
        self._timer_intervalo = None
        self._hora_prog       = None
        self._next_interval   = None
        self._procesos        = []
        self._corriendo       = False
        self._prog_step       = 0
        self._prog_errors     = 0
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── UI ──────────────────────────────────────────────────────────────────
    def _build_ui(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("TLabel",       background=COLOR_PANEL, font=("Segoe UI", 10))
        s.configure("TCheckbutton", background=COLOR_PANEL, font=("Segoe UI", 10))
        s.configure("Run.TButton",  font=("Segoe UI", 10, "bold"),
                    foreground="white", background=COLOR_VERDE, padding=6)
        s.configure("Stop.TButton", font=("Segoe UI", 10),
                    foreground="white", background=COLOR_ROJO, padding=6)
        s.configure("H.TLabel",     background=COLOR_AZUL, foreground="white",
                    font=("Segoe UI", 13, "bold"), padding=(14, 8))

        ttk.Label(self, text="  Automatizacion CELEX", style="H.TLabel").pack(fill="x")

        ctn = tk.Frame(self, bg=COLOR_BG, padx=14, pady=10)
        ctn.pack(fill="both", expand=True)

        # ── Scripts a ejecutar ────────────────────────────────────────────
        fscr = ttk.LabelFrame(ctn, text="Scripts a ejecutar (en orden)", padding=10)
        fscr.grid(row=0, column=0, sticky="ew", pady=4)

        # 1. Datavoice
        frow_dv = tk.Frame(fscr, bg=COLOR_PANEL); frow_dv.pack(fill="x", pady=(0,2))
        self.var_dv = tk.BooleanVar(value=True)
        ttk.Checkbutton(frow_dv, text="1. Datavoice",
                        variable=self.var_dv,
                        command=self._toggle_dv).pack(side="left")
        ttk.Label(frow_dv, text="   dias habiles atras:").pack(side="left")
        self.spin_dias = ttk.Spinbox(frow_dv, from_=1, to=62, width=5,
                                     font=("Segoe UI", 11))
        self.spin_dias.set(1)
        self.spin_dias.pack(side="left", padx=4)
        self.lbl_prev = ttk.Label(frow_dv, text="", foreground="#666",
                                  font=("Segoe UI", 9, "italic"))
        self.lbl_prev.pack(side="left")
        for ev in ("<FocusOut>", "<ButtonRelease>", "<KeyRelease>"):
            self.spin_dias.bind(ev, lambda e: self._preview())
        self._preview()

        # Sub-opciones Datavoice (indentadas)
        self.var_dv_asistencia = tk.BooleanVar(value=True)
        self.var_dv_agentes    = tk.BooleanVar(value=True)
        self.var_dv_wa         = tk.BooleanVar(value=True)
        self.var_dv_rep        = tk.BooleanVar(value=True)
        self._frame_subdv  = tk.Frame(fscr, bg=COLOR_PANEL, padx=28)
        self._frame_subdv.pack(fill="x", pady=(0,4))
        self._sub_dv_cbs = []
        for var, txt in [
            (self.var_dv_asistencia, "Asistencia"),
            (self.var_dv_agentes,    "Skill Agentes"),
            (self.var_dv_wa,         "WhatsApp  (historico del mes)"),
            (self.var_dv_rep,        "Reporte  (OUT-RENO-PRED)"),
        ]:
            cb = ttk.Checkbutton(self._frame_subdv, text=txt, variable=var)
            cb.pack(anchor="w")
            self._sub_dv_cbs.append(cb)

        # 2. WishPos
        self.var_wp = tk.BooleanVar(value=True)
        ttk.Checkbutton(fscr, text="2. WishPos  (Global Division)",
                        variable=self.var_wp).pack(anchor="w", pady=(0,3))

        ttk.Separator(fscr, orient="horizontal").pack(fill="x", pady=(4,6))

        # 3. CC2
        self.var_cc2 = tk.BooleanVar(value=True)
        ttk.Checkbutton(fscr, text="3. CC2.py  (AlimentarDB / Limpieza)",
                        variable=self.var_cc2).pack(anchor="w", pady=(0,3))

        # 4. SeguimientoFolios
        self.var_sf = tk.BooleanVar(value=True)
        ttk.Checkbutton(fscr, text="4. SeguimientoFolios.py  (Actualizar hoja 2026)",
                        variable=self.var_sf).pack(anchor="w", pady=(0,3))

        # 5. Actualizar
        self.var_act = tk.BooleanVar(value=True)
        ttk.Checkbutton(fscr, text="5. Actualizar.py  (Consultas)",
                        variable=self.var_act).pack(anchor="w", pady=(0,3))

        # 6. CC1
        self.var_cc1 = tk.BooleanVar(value=True)
        ttk.Checkbutton(fscr, text="6. CC1.py  (AlimentarDB / CC1)  — siempre al ultimo",
                        variable=self.var_cc1).pack(anchor="w")

        # ── Hora fija ─────────────────────────────────────────────────────
        fsc = ttk.LabelFrame(ctn, text="Hora de arranque (una vez)", padding=10)
        fsc.grid(row=1, column=0, sticky="ew", pady=4)

        fh = tk.Frame(fsc, bg=COLOR_PANEL); fh.pack(anchor="w")
        self.var_prog = tk.BooleanVar(value=False)
        ttk.Checkbutton(fh, text="Arrancar a las",
                        variable=self.var_prog,
                        command=self._toggle_hora).pack(side="left")
        vcmd = (self.register(self._val_hora), "%P")
        self.ent_hora = ttk.Entry(fh, width=7, justify="center",
                                  font=("Consolas", 12), validate="key",
                                  validatecommand=vcmd)
        self.ent_hora.insert(0, "07:00")
        self.ent_hora.pack(side="left", padx=8)
        self.lbl_cd_h = ttk.Label(fsc, text="", foreground=COLOR_AZUL,
                                  font=("Consolas", 10))
        self.lbl_cd_h.pack(anchor="w", pady=(4,0))

        # ── Intervalo ─────────────────────────────────────────────────────
        fiv = ttk.LabelFrame(ctn, text="Repetir cada intervalo", padding=10)
        fiv.grid(row=2, column=0, sticky="ew", pady=4)

        fi2 = tk.Frame(fiv, bg=COLOR_PANEL); fi2.pack(anchor="w")
        self.var_iv = tk.BooleanVar(value=False)
        ttk.Checkbutton(fi2, text="Repetir cada",
                        variable=self.var_iv,
                        command=self._toggle_iv).pack(side="left")
        self.spin_ih = ttk.Spinbox(fi2, from_=0, to=23, width=4,
                                   font=("Segoe UI", 11))
        self.spin_ih.set(1)
        self.spin_ih.pack(side="left", padx=(8,2))
        ttk.Label(fi2, text="h").pack(side="left")
        self.spin_im = ttk.Spinbox(fi2, from_=0, to=59, width=4,
                                   font=("Segoe UI", 11))
        self.spin_im.set(0)
        self.spin_im.pack(side="left", padx=(8,2))
        ttk.Label(fi2, text="min").pack(side="left")
        self.lbl_cd_iv = ttk.Label(fiv, text="", foreground=COLOR_AZUL,
                                   font=("Consolas", 10))
        self.lbl_cd_iv.pack(anchor="w", pady=(4,0))

        # ── Botones ───────────────────────────────────────────────────────
        fb = tk.Frame(self, bg=COLOR_BG, padx=14, pady=6); fb.pack(fill="x")
        self.btn_run = ttk.Button(fb, text="▶  Ejecutar Ahora",
                                  style="Run.TButton",
                                  command=self._ejecutar, width=20)
        self.btn_run.pack(side="left", padx=(0,8))
        ttk.Button(fb, text="■  Detener Todo",
                   style="Stop.TButton",
                   command=self._detener, width=16).pack(side="left")

        # ── Progreso ──────────────────────────────────────────────────────
        fprog = tk.Frame(self, bg=COLOR_BG, padx=14, pady=2)
        fprog.pack(fill="x")
        self.lbl_estado = tk.Label(
            fprog, text="Listo", anchor="w",
            foreground="#888", background=COLOR_BG,
            font=("Segoe UI", 9))
        self.lbl_estado.pack(fill="x", pady=(0, 2))
        self.pb = ttk.Progressbar(fprog, orient="horizontal",
                                  mode="determinate", maximum=100)
        self.pb.pack(fill="x")

        # ── Log ───────────────────────────────────────────────────────────
        fl = ttk.LabelFrame(self, text="Actividad", padding=6)
        fl.pack(fill="both", expand=True, padx=14, pady=(0,12))
        self.log = scrolledtext.ScrolledText(
            fl, width=64, height=11, state="disabled",
            font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4",
            insertbackground="white", relief="flat")
        self.log.pack(fill="both", expand=True)

    # ── Helpers ─────────────────────────────────────────────────────────────
    def _log(self, msg):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log.configure(state="normal")
        self.log.insert("end", f"[{ts}] {msg}\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _log_detalle(self, titulo, contenido):
        """Muestra una salida multilínea completa y legible en el panel de actividad."""
        if not contenido or not contenido.strip():
            return
        self._log(f"--- {titulo} ---")
        for linea in contenido.rstrip().splitlines():
            self._log(f"  {linea}")
        self._log(f"--- FIN {titulo} ---")

    def _val_hora(self, v):
        if len(v) > 5: return False
        for i, c in enumerate(v):
            if i == 2:
                if c != ":": return False
            elif not c.isdigit(): return False
        return True

    def _preview(self):
        try:
            n = int(self.spin_dias.get())
        except ValueError:
            return
        f = fecha_habil(n)
        dias = ["lunes","martes","miercoles","jueves","viernes","sabado","domingo"]
        self.lbl_prev.config(text=f"-> {dias[f.weekday()]} {f.strftime('%d/%m/%Y')}")

    # ── Progreso ────────────────────────────────────────────────────────────
    def _prog_reset(self, total):
        self._prog_step   = 100.0 / total if total > 0 else 100
        self._prog_errors = 0
        self.pb["value"]  = 0
        self.lbl_estado.config(text="Iniciando...", foreground=COLOR_AZUL)

    def _prog_inicio(self, nombre):
        pct = int(self.pb["value"])
        self.lbl_estado.config(
            text=f"Ejecutando:  {nombre}  ({pct}%)",
            foreground=COLOR_AZUL)

    def _prog_avanzar(self, nombre, ok):
        self.pb["value"] = min(100, self.pb["value"] + self._prog_step)
        pct = int(self.pb["value"])
        if ok:
            self.lbl_estado.config(
                text=f"{nombre}: OK  ({pct}%)",
                foreground=COLOR_VERDE)
        else:
            self._prog_errors += 1
            self.lbl_estado.config(
                text=f"ERROR en {nombre}  ({pct}%)",
                foreground=COLOR_ROJO)

    def _prog_fin(self):
        self.pb["value"] = 100
        if self._prog_errors == 0:
            self.lbl_estado.config(
                text="Completado — sin errores",
                foreground=COLOR_VERDE)
        else:
            self.lbl_estado.config(
                text=f"Completado con {self._prog_errors} error(es)",
                foreground=COLOR_ROJO)

    def _toggle_dv(self):
        state = "normal" if self.var_dv.get() else "disabled"
        self.spin_dias.configure(state=state)
        for cb in self._sub_dv_cbs:
            cb.configure(state=state)

    # ── Hora fija ────────────────────────────────────────────────────────────
    def _toggle_hora(self):
        if self.var_prog.get(): self._iniciar_hora()
        else: self._cancelar_hora()

    def _iniciar_hora(self):
        self._cancelar_hora()
        try:
            hh, mm = map(int, self.ent_hora.get().split(":"))
            assert 0 <= hh <= 23 and 0 <= mm <= 59
        except Exception:
            messagebox.showerror("Hora invalida", "Usa formato HH:MM (ej. 07:30)")
            self.var_prog.set(False)
            return
        obj = datetime.now().replace(hour=hh, minute=mm, second=0, microsecond=0)
        if obj <= datetime.now(): obj += timedelta(days=1)
        self._hora_prog = obj
        self._log(f"Arranque programado: {obj.strftime('%d/%m/%Y %H:%M')}")
        self._tick_hora()

    def _cancelar_hora(self):
        if self._timer_hora: self.after_cancel(self._timer_hora)
        self._timer_hora = None; self._hora_prog = None
        self.lbl_cd_h.config(text="")

    def _tick_hora(self):
        if not self._hora_prog: return
        r = (self._hora_prog - datetime.now()).total_seconds()
        if r <= 0:
            self.lbl_cd_h.config(text="Ejecutando...")
            self._hora_prog = None; self.var_prog.set(False)
            self._log("Arranque por hora fija")
            self._ejecutar(); return
        h,rm = divmod(int(r),3600); m,s = divmod(rm,60)
        self.lbl_cd_h.config(text=f"Faltan  {h:02d}:{m:02d}:{s:02d}")
        self._timer_hora = self.after(1000, self._tick_hora)

    # ── Intervalo ────────────────────────────────────────────────────────────
    def _seg_iv(self):
        try: return int(self.spin_ih.get())*3600 + int(self.spin_im.get())*60
        except: return 0

    def _txt_iv(self):
        try:
            h = int(self.spin_ih.get()); m = int(self.spin_im.get())
        except: return "?"
        p = []
        if h: p.append(f"{h}h")
        if m: p.append(f"{m}min")
        return " ".join(p) or "0"



    def _toggle_iv(self):
        if self.var_iv.get():
            if self._seg_iv() < 60:
                messagebox.showwarning("Intervalo invalido", "Minimo 1 minuto.")
                self.var_iv.set(False); return
            self._log(f"Intervalo: ejecutar ahora y repetir cada {self._txt_iv()}")
            self._ejecutar_iv()
        else:
            self._cancelar_iv()

    def _ejecutar_iv(self):
        if not self.var_iv.get(): return
        self._ejecutar(callback=self._prog_sig)

    def _prog_sig(self):
        if not self.var_iv.get(): return
        seg = self._seg_iv()
        if seg < 60: self.var_iv.set(False); return
        self._next_interval = datetime.now() + timedelta(seconds=seg)
        self._log(f"Proximo ciclo: {self._next_interval.strftime('%H:%M:%S')}  (en {self._txt_iv()})")
        self._tick_iv()

    def _cancelar_iv(self):
        if self._timer_intervalo: self.after_cancel(self._timer_intervalo)
        self._timer_intervalo = None; self._next_interval = None
        self.lbl_cd_iv.config(text="")
        self._log("Intervalo cancelado.")

    def _tick_iv(self):
        if not self._next_interval or not self.var_iv.get(): return
        r = (self._next_interval - datetime.now()).total_seconds()
        if r <= 0:
            self.lbl_cd_iv.config(text="Ejecutando...")
            self._next_interval = None
            self._log(f"Ciclo por intervalo ({self._txt_iv()})")
            self._ejecutar_iv(); return
        h,rm = divmod(int(r),3600); m,s = divmod(rm,60)
        self.lbl_cd_iv.config(
            text=f"Proximo en  {h:02d}:{m:02d}:{s:02d}  ({self._next_interval.strftime('%H:%M:%S')})")
        self._timer_intervalo = self.after(1000, self._tick_iv)

    # ── Ejecucion ────────────────────────────────────────────────────────────
    def _ejecutar(self, callback=None):
        if self._corriendo:
            self._log("Ejecucion en curso, espera...")
            return
        if not any([self.var_dv.get(), self.var_wp.get(),
                    self.var_cc1.get(), self.var_cc2.get(), self.var_sf.get(), self.var_act.get()]):
            messagebox.showwarning("Sin seleccion", "Activa al menos un script.")
            return
        self._corriendo = True
        self.btn_run.configure(state="disabled")
        threading.Thread(target=self._run_thread, args=(callback,), daemon=True).start()

    def _run_thread(self, callback=None):
        total = sum([self.var_dv.get(), self.var_wp.get(),
                     self.var_cc1.get(), self.var_cc2.get(), self.var_sf.get(), self.var_act.get()])
        self.after(0, self._prog_reset, total)

        procs = []
        if self.var_dv.get():
            try: dias = max(1, int(self.spin_dias.get()))
            except: dias = 1
            extra_dv = ["--dias", str(dias)]
            if self.var_dv_asistencia.get(): extra_dv.append("--asistencia")
            if self.var_dv_agentes.get():    extra_dv.append("--agentes")
            if self.var_dv_wa.get():         extra_dv.append("--wa")
            if self.var_dv_rep.get():        extra_dv.append("--reporte")
            # Ejecutar siempre el codigo fuente actual de Datavoice.
            cmd_dv = _cmd_script(
                SCRIPT_DATAVOICE, "datavoice.exe", extra_dv,
                preferir_py=True,
            )
            sub = ", ".join(
                n for v, n in [
                    (self.var_dv_asistencia.get(), "Asistencia"),
                    (self.var_dv_agentes.get(),    "Agentes"),
                    (self.var_dv_wa.get(),         "WhatsApp"),
                    (self.var_dv_rep.get(),        "Reporte"),
                ] if v) or "ninguna"
            if cmd_dv:
                self.after(0, self._log, f"Iniciando Datavoice  ({dias} dias habiles) [{sub}]...")
                p = subprocess.Popen(
                    cmd_dv,
                    creationflags=subprocess.CREATE_NEW_CONSOLE,
                )
                procs.append(("Datavoice", p))
            else:
                self.after(0, self._log, "[AVISO] datavoice no encontrado")

        if self.var_wp.get():
            cmd_wp = _cmd_script(SCRIPT_WISHPOS, "wishpos_global_division_v2.exe")
            if cmd_wp:
                self.after(0, self._log, "Iniciando WishPos...")
                p = subprocess.Popen(
                    cmd_wp,
                    creationflags=subprocess.CREATE_NEW_CONSOLE,
                )
                procs.append(("WishPos", p))
            else:
                self.after(0, self._log, "[AVISO] wishpos_global_division_v2 no encontrado")

        if procs:
            nombres = " + ".join(n for n, _ in procs)
            self.after(0, self._prog_inicio, nombres)

        self._procesos = [p for _, p in procs]
        for nombre, p in procs:
            # La tarea tiene su propia consola. No redirigir stdout/stderr:
            # hacerlo deja esa ventana vacia y puede bloquear programas que
            # requieren mostrar informacion o pedir una entrada al usuario.
            p.wait()
            ok = p.returncode == 0

            if ok:
                msg = f"{nombre}: OK"
            else:
                msg = f"{nombre}: ERROR ({p.returncode})"
                if nombre == "WishPos":
                    log_path = _ONEDRIVE / "REPORTE" / "WISH" / "wishpos_ultimo_error.log"
                    if log_path.exists():
                        try:
                            detalle = log_path.read_text(encoding="utf-8", errors="replace").strip()
                            if detalle:
                                self.after(0, self._log_detalle, "DIAGNOSTICO WISHPOS", detalle)
                        except Exception as e:
                            self.after(0, self._log, f"No se pudo leer el diagnostico WishPos: {e}")

            self.after(0, self._log, msg)
            self.after(0, self._prog_avanzar, nombre, ok)

        # Post-proceso: CC2, SeguimientoFolios, Actualizar, CC1 — en orden, segun casillas
        post = []
        if self.var_cc2.get(): post.append(("CC2.py",               SCRIPT_CC2,         "CC2.exe"))
        if self.var_sf.get():  post.append(("SeguimientoFolios.py", SCRIPT_SEGUIMIENTO, "SeguimientoFolios.exe"))
        if self.var_act.get(): post.append(("Actualizar.py",        SCRIPT_ACTUALIZAR,  "Actualizar.exe"))
        if self.var_cc1.get(): post.append(("CC1.py",               SCRIPT_CC1,         "CC1.exe"))
        for nombre_pp, script_pp, exe_name in post:
            self.after(0, self._prog_inicio, nombre_pp)
            # CC2 y Actualizar cambian con frecuencia: ejecutar siempre su
            # codigo fuente actual, no los .exe antiguos de dist_exe.
            ejecutar_py = nombre_pp in ("CC2.py", "Actualizar.py")
            cmd_pp = _cmd_script(script_pp, exe_name, preferir_py=ejecutar_py)
            if cmd_pp:
                self.after(0, self._log, f"Iniciando {nombre_pp}...")
                cwd_pp = str(script_pp.parent if ejecutar_py else
                             (_DIST_EXE if (_DIST_EXE / exe_name).exists() else script_pp.parent))
                try:
                    p_pp = subprocess.Popen(
                        cmd_pp, cwd=cwd_pp,
                        creationflags=subprocess.CREATE_NEW_CONSOLE)
                    self._procesos.append(p_pp)
                    p_pp.wait()
                    ok_pp = p_pp.returncode == 0
                    
                    if ok_pp:
                        msg_pp = f"{nombre_pp}: OK"
                    else:
                        msg_pp = f"{nombre_pp}: ERROR ({p_pp.returncode})"
                    
                    self.after(0, self._log, msg_pp)
                    self.after(0, self._prog_avanzar, nombre_pp, ok_pp)
                except Exception as e:
                    self.after(0, self._log, f"{nombre_pp}: EXCEPCION - {str(e)}")
                    self.after(0, self._prog_avanzar, nombre_pp, False)
            else:
                self.after(0, self._log, f"[AVISO] {nombre_pp} no encontrado: {script_pp}")
                self.after(0, self._prog_avanzar, nombre_pp, False)

        self._corriendo = False
        self.after(0, lambda: self.btn_run.configure(state="normal"))
        self.after(0, self._prog_fin)
        self.after(0, self._log, "--- Ciclo completado ---")
        if callback:
            self.after(0, callback)

    # ── Detener ──────────────────────────────────────────────────────────────
    def _detener(self):
        self._cancelar_hora()
        self._cancelar_iv()
        self.var_prog.set(False)
        self.var_iv.set(False)
        for p in self._procesos:
            try: p.terminate()
            except: pass
        self._corriendo = False
        self.btn_run.configure(state="normal")
        self.pb["value"] = 0
        self.lbl_estado.config(text="Detenido", foreground=COLOR_ROJO)
        self._log("Todo detenido.")

    def _on_close(self):
        self._cancelar_hora()
        self._cancelar_iv()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
