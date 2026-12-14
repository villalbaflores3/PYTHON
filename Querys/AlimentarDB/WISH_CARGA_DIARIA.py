# -*- coding: utf-8 -*-
"""
Ejecuta en orden las tres cargas diarias de WISH:

    1. WISH_ORIGINALES_SQL.py   -> wish.wish_original
    2. WISH_MIGRACIONES_SQL.py  -> wish.wish_migraciones
    3. WISH_PORTABILIDAD_SQL.py -> wish.wish_portabilidad

Cada script corre en su propio proceso (uno no contamina al otro) y, si uno
falla, los demas siguen; al final se imprime el resumen.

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
from pathlib import Path

BASE = Path(__file__).resolve().parent

SCRIPTS = [
    ("original", "Original (WISHPOS)", "WISH_ORIGINALES_SQL.py"),
    ("migraciones", "Migraciones", "WISH_MIGRACIONES_SQL.py"),
    ("portabilidad", "Portabilidad", "WISH_PORTABILIDAD_SQL.py"),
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

    seleccionados = [
        s for s in SCRIPTS if not args.solo or s[0] in args.solo
    ]

    print("=" * 78)
    print("CARGA DIARIA WISH" + ("  [DRY-RUN]" if args.dry_run else ""))
    print("=" * 78)
    print("Scripts a ejecutar:")
    for clave, nombre, archivo in seleccionados:
        print(f"  - {nombre:<22} {archivo}")
    print()

    entorno = dict(os.environ)
    entorno["PYTHONIOENCODING"] = "utf-8"
    entorno["PYTHONUTF8"] = "1"

    resumen = []
    for clave, nombre, archivo in seleccionados:
        ruta = BASE / archivo
        if not ruta.exists():
            print(f"[{nombre}] ERROR: no existe {ruta}")
            resumen.append((nombre, "ERROR", 0.0, "archivo no encontrado"))
            if args.detener:
                break
            continue

        comando = [sys.executable, str(ruta)]
        if args.dry_run:
            comando.append("--dry-run")

        print("\n" + "=" * 78)
        print(f">>> {nombre}  ({archivo})")
        print("=" * 78, flush=True)

        inicio = time.time()
        try:
            resultado = subprocess.run(comando, cwd=str(BASE), env=entorno)
            duracion = time.time() - inicio
            estado = "OK" if resultado.returncode == 0 else "ERROR"
            detalle = "" if resultado.returncode == 0 else f"codigo {resultado.returncode}"
        except Exception as exc:
            duracion = time.time() - inicio
            estado, detalle = "ERROR", str(exc)

        resumen.append((nombre, estado, duracion, detalle))
        print(f"\n<<< {nombre}: {estado}  ({duracion:.1f} s)")

        if estado == "ERROR" and args.detener:
            print("  --detener: se corta la ejecucion.")
            break

    print("\n" + "=" * 78)
    print("RESUMEN")
    print("=" * 78)
    print(f"{'Carga':<24}{'Estado':<10}{'Tiempo':>10}  Detalle")
    for nombre, estado, duracion, detalle in resumen:
        print(f"{nombre:<24}{estado:<10}{duracion:>8.1f}s  {detalle}")

    return 0 if all(r[1] == "OK" for r in resumen) else 1


if __name__ == "__main__":
    sys.exit(main())
