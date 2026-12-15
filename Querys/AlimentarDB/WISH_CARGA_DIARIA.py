# -*- coding: utf-8 -*-
"""
Ejecuta en orden las tres cargas diarias de WISH y guarda un log:

    1. WISH_ORIGINALES_SQL.py   -> wish.wish_original
    2. WISH_MIGRACIONES_SQL.py  -> wish.wish_migraciones
       (incluye data_wishpos_recuperacion.csv = recuperados)
    3. WISH_PORTABILIDAD_SQL.py -> wish.wish_portabilidad
    4. WISH_LEADS_GHL_SQL.py    -> wish.glh_leads (solo los dias que faltan)

Cada script corre en su propio proceso (uno no contamina al otro) y, si uno
falla, los demas siguen; al final se imprime y guarda el resumen.

Log: wish_carga_diaria.log (en la misma carpeta, se va acumulando).

Uso:
    python WISH_CARGA_DIARIA.py              # carga real de las 3
    python WISH_CARGA_DIARIA.py --dry-run    # solo valida, no escribe
    python WISH_CARGA_DIARIA.py --solo migraciones
    python WISH_CARGA_DIARIA.py --solo original portabilidad
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
LOG = BASE / "wish_carga_diaria.log"

SCRIPTS = [
    ("original", "Original (WISHPOS)", "WISH_ORIGINALES_SQL.py"),
    ("migraciones", "Migraciones", "WISH_MIGRACIONES_SQL.py"),
    ("portabilidad", "Portabilidad", "WISH_PORTABILIDAD_SQL.py"),
    ("leads", "Leads GHL", "WISH_LEADS_GHL_SQL.py"),
]


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    parser = argparse.ArgumentParser(
        description="Ejecuta las tres cargas diarias de WISH en orden."
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Pasa --dry-run a cada script (no escribe en la base).",
    )
    parser.add_argument(
        "--solo", nargs="+", metavar="NOMBRE",
        choices=[s[0] for s in SCRIPTS],
        help="Ejecuta solo los indicados: original, migraciones, portabilidad.",
    )
    parser.add_argument(
        "--detener", action="store_true",
        help="Detiene todo si un script falla (por defecto sigue con los demas).",
    )
    args = parser.parse_args(argv)

    log_file = open(LOG, "a", encoding="utf-8")

    def log(texto=""):
        print(texto, flush=True)
        log_file.write(texto + "\n")
        log_file.flush()

    seleccionados = [s for s in SCRIPTS if not args.solo or s[0] in args.solo]

    log("=" * 78)
    log(f"CARGA DIARIA WISH  {datetime.now():%Y-%m-%d %H:%M:%S}"
        + ("  [DRY-RUN]" if args.dry_run else ""))
    log("=" * 78)
    log("Scripts a ejecutar:")
    for clave, nombre, archivo in seleccionados:
        log(f"  - {nombre:<22} {archivo}")
    log()

    entorno = dict(os.environ)
    entorno["PYTHONIOENCODING"] = "utf-8"
    entorno["PYTHONUTF8"] = "1"

    resumen = []
    for clave, nombre, archivo in seleccionados:
        ruta = BASE / archivo
        if not ruta.exists():
            log(f"[{nombre}] ERROR: no existe {ruta}")
            resumen.append((nombre, "ERROR", 0.0, "archivo no encontrado"))
            if args.detener:
                break
            continue

        comando = [sys.executable, str(ruta)]
        if args.dry_run:
            comando.append("--dry-run")

        log("\n" + "=" * 78)
        log(f">>> {nombre}  ({archivo})")
        log("=" * 78)

        inicio = time.time()
        try:
            proceso = subprocess.Popen(
                comando,
                cwd=str(BASE),
                env=entorno,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            for linea in proceso.stdout:
                log(linea.rstrip("\n"))
            codigo = proceso.wait()
            duracion = time.time() - inicio
            estado = "OK" if codigo == 0 else "ERROR"
            detalle = "" if codigo == 0 else f"codigo {codigo}"
        except Exception as exc:
            duracion = time.time() - inicio
            estado, detalle = "ERROR", str(exc)

        resumen.append((nombre, estado, duracion, detalle))
        log(f"\n<<< {nombre}: {estado}  ({duracion:.1f} s)")

        if estado == "ERROR" and args.detener:
            log("  --detener: se corta la ejecucion.")
            break

    log("\n" + "=" * 78)
    log("RESUMEN")
    log("=" * 78)
    log(f"{'Carga':<24}{'Estado':<10}{'Tiempo':>10}  Detalle")
    for nombre, estado, duracion, detalle in resumen:
        log(f"{nombre:<24}{estado:<10}{duracion:>8.1f}s  {detalle}")
    log(f"\nFin: {datetime.now():%Y-%m-%d %H:%M:%S}\n")

    log_file.close()
    return 0 if all(r[1] == "OK" for r in resumen) else 1


if __name__ == "__main__":
    sys.exit(main())
