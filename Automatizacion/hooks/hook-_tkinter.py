"""Incluye manualmente los recursos Tcl/Tk de la instalacion de Python."""
import sys
from pathlib import Path

_tcl_root = Path(sys.base_prefix) / "tcl"

datas = [
    (str(_tcl_root / "tcl8.6"), "_tcl_data"),
    (str(_tcl_root / "tk8.6"), "_tk_data"),
]
