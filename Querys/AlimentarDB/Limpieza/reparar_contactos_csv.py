# -*- coding: utf-8 -*-
"""
Repara contactos.csv cuando quedaron filas fusionadas sin salto de linea
(patron: una escritura anterior se corto a la mitad y el inicio de la
siguiente fila quedo pegado a la fila truncada, en la misma linea).

Algoritmo (no inventa ni borra datos, solo reordena/rellena vacios):
  Para cada linea con mas de 12 campos:
    - Se van "pelando" los ultimos 12 campos como una fila completa,
      repitiendo mientras sobren mas de 12 campos.
    - Lo que sobra al final (menos de 12 campos) es el remanente truncado
      de la fila anterior; se completa con "" en las columnas faltantes.

Ejecucion:
    python reparar_contactos_csv.py
"""
import csv
import os
import shutil
from datetime import datetime

RUTA_CSV = os.path.join(os.environ.get("USERPROFILE", r"C:\Users\ANALISTA_CC"), "Desktop", "contactos.csv")
N_COLUMNAS = 12


def reparar_fila(fila, n_esperado=N_COLUMNAS):
    """Divide una fila fusionada en 1+ filas validas, sin perder ni inventar datos."""
    filas_reparadas = []
    resto = fila[:]
    while len(resto) > n_esperado:
        fila_completa = resto[-n_esperado:]
        filas_reparadas.insert(0, fila_completa)
        resto = resto[:-n_esperado]
    resto_completo = resto + [""] * (n_esperado - len(resto))
    filas_reparadas.insert(0, resto_completo)
    return filas_reparadas


def main():
    if not os.path.exists(RUTA_CSV):
        print(f"[ERROR] No existe: {RUTA_CSV}")
        return

    backup = RUTA_CSV + ".bak_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(RUTA_CSV, backup)
    print(f"[OK] Backup creado: {backup}")

    with open(RUTA_CSV, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        filas = list(reader)

    filas_reparadas = []
    total_malas = 0
    for fila in filas:
        if len(fila) != len(header):
            total_malas += 1
            filas_reparadas.extend(reparar_fila(fila, len(header)))
        else:
            filas_reparadas.append(fila)

    print(f"[INFO] Lineas fusionadas/incompletas encontradas y reparadas: {total_malas}")
    print(f"[INFO] Filas antes: {len(filas)}  ->  Filas despues: {len(filas_reparadas)}")

    with open(RUTA_CSV, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(filas_reparadas)

    print(f"[OK] Archivo reparado guardado: {RUTA_CSV}")

    # Verificacion: confirmar que pandas ya lo puede leer sin error
    import pandas as pd
    df = pd.read_csv(RUTA_CSV, encoding="utf-8-sig")
    print(f"[OK] Verificacion con pandas: {len(df)} filas leidas sin error.")


if __name__ == "__main__":
    main()
