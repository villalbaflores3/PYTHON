# -*- coding: utf-8 -*-
"""Lanza datavoice.py y wishpos_global_division_v2.py en paralelo."""
import subprocess
import sys
from pathlib import Path

PYTHON   = Path(sys.executable)
BASE_DIR = Path(__file__).parent

SCRIPTS = [
    BASE_DIR / "datavoice.py",
    BASE_DIR / "wishpos_global_division_v2.py",
]

procesos = []
for script in SCRIPTS:
    print(f"Iniciando: {script.name}")
    p = subprocess.Popen(
        [str(PYTHON), str(script)],
        creationflags=subprocess.CREATE_NEW_CONSOLE,
    )
    procesos.append((script.name, p))

print(f"\n{len(procesos)} scripts corriendo. Esperando a que terminen...\n")

for nombre, p in procesos:
    p.wait()
    estado = "OK" if p.returncode == 0 else f"ERROR (codigo {p.returncode})"
    print(f"  {nombre}: {estado}")

print("\nTodos terminaron.")
input("Presiona ENTER para cerrar...")
