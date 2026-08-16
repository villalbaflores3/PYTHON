"""
Actualizar_runner.py  —  ejecuta los scripts de CONSULTAS sin necesitar Python.
Compilado con PyInstaller como Actualizar.exe.
"""
import sys, os, importlib.util, io
from pathlib import Path

try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
except Exception:
    pass

_UP      = Path(os.environ.get("USERPROFILE", r"C:\Users\ANALISTA_CC"))
ONEDRIVE = Path(os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive") or
               str(_UP / "OneDrive - CELULAR EXPRESS SA DE CV"))

_CONSULTAS = ONEDRIVE / "PYTHON" / "Querys" / "CONSULTAS"
_ALIM_DIR  = ONEDRIVE / "PYTHON" / "Querys" / "AlimentarDB"

for _p in [str(_CONSULTAS), str(_ALIM_DIR)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)


def run_script(path: Path):
    print(f"\n{'='*50}", flush=True)
    print(f"▶ {path.name}", flush=True)
    if not path.exists():
        print(f"  ❌ No encontrado: {path}", flush=True)
        return
    try:
        spec = importlib.util.spec_from_file_location(path.stem.replace(" ", "_"), str(path))
        mod  = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        print(f"  ✔ OK", flush=True)
    except SystemExit:
        pass
    except Exception as e:
        print(f"  ❌ Error: {e}", flush=True)
        import traceback; traceback.print_exc()


_archivos = [
    "ConcentrarEntradas.py", "CruzarVentasBase.py", "ConcentrarTickets v2.py",
    "historicoAgentesGrupo.py", "historicoAgrupar.py",
    "historicoContactoVenta.py", "ConcentarBaseTelcel.py",
]

for _script in _archivos:
    run_script(_CONSULTAS / _script)

print("\n=== ACTUALIZAR COMPLETADO ===", flush=True)
