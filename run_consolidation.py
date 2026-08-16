#!/usr/bin/env python
# -*- coding: utf-8 -*-
import subprocess
import sys
import os

# Cambiar al directorio del script
script_dir = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\PYTHON"
os.chdir(script_dir)

# Ejecutar el consolidador
result = subprocess.run(
    [sys.executable, "consolidar_historico_wa.py"],
    capture_output=False,
    text=True
)

sys.exit(result.returncode)
