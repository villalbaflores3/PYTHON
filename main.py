#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de ejecución del consolidador desde el directorio actual
"""
import os
import sys

# Cambiar al directorio donde está el script
script_location = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\PYTHON"
os.chdir(script_location)
sys.path.insert(0, script_location)

# Cargar y ejecutar el consolidador
print("Iniciando consolidador desde:", os.getcwd())
print()

try:
    with open("consolidar_historico_wa.py", "r", encoding="utf-8") as f:
        code = f.read()
    exec(code, {"__name__": "__main__"})
except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
