"""Registra los cambios de archivos Python y los sube a GitHub."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent
WINDOWS_GIT = Path(r"C:\Program Files\Git\cmd\git.exe")


def find_git() -> str:
    git = shutil.which("git")
    if git:
        return git
    if WINDOWS_GIT.exists():
        return str(WINDOWS_GIT)
    raise FileNotFoundError("Git no esta instalado o no se encuentra en el PATH.")


def run_git(git: str, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [git, *args],
        cwd=PROJECT_DIR,
        text=True,
        check=check,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Crea un commit de los archivos .py y lo sube a GitHub."
    )
    parser.add_argument(
        "mensaje",
        nargs="*",
        help="Descripcion del cambio (opcional).",
    )
    parser.add_argument(
        "--probar",
        action="store_true",
        help="Muestra los cambios pendientes sin crear el commit ni subirlo.",
    )
    args = parser.parse_args()

    try:
        git = find_git()

        if args.probar:
            run_git(git, "status", "--short")
            print("Modo de prueba: no se creo ningun commit.")
            return 0

        # La configuracion de .gitignore limita el repositorio a codigo Python.
        run_git(git, "add", "--all")
        pending = subprocess.run(
            [git, "diff", "--cached", "--quiet"],
            cwd=PROJECT_DIR,
            check=False,
        )
        if pending.returncode == 0:
            print("No hay cambios de Python para registrar.")
            return 0
        if pending.returncode != 1:
            print("No se pudieron revisar los cambios preparados.", file=sys.stderr)
            return pending.returncode

        message = " ".join(args.mensaje).strip()
        if not message:
            message = f"Actualizacion {datetime.now():%Y-%m-%d %H:%M}"

        run_git(git, "commit", "-m", message)
        branch = subprocess.check_output(
            [git, "branch", "--show-current"],
            cwd=PROJECT_DIR,
            text=True,
        ).strip()
        run_git(git, "push", "--set-upstream", "origin", branch)
        print("Cambios registrados y subidos correctamente.")
        return 0
    except (FileNotFoundError, subprocess.CalledProcessError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
