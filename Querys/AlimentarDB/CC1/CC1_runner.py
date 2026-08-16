"""
CC1_runner.py  —  ejecuta los sub-scripts de CC1 sin necesitar Python instalado.
Compilado con PyInstaller como CC1.exe.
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

_CC1_DIR   = ONEDRIVE / "PYTHON" / "Querys" / "AlimentarDB" / "CC1"
_CONSULTAS = ONEDRIVE / "PYTHON" / "Querys" / "CONSULTAS"

for _p in [str(_CONSULTAS), str(_CC1_DIR)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Pre-cargar Funciones (CC1) para que los scripts lo encuentren en sys.modules
try:
    _fspec = importlib.util.spec_from_file_location("Funciones", str(_CC1_DIR / "Funciones.py"))
    _fmod  = importlib.util.module_from_spec(_fspec)
    sys.modules["Funciones"] = _fmod
    _fspec.loader.exec_module(_fmod)
    print(f"[INFO] Funciones OK - LOCAL_CELEX={getattr(_fmod,'LOCAL_CELEX','?')}", flush=True)
except Exception as _fe:
    print(f"[AVISO] Funciones no pudo cargarse: {_fe}", flush=True)
    import traceback; traceback.print_exc()


def run_script(path: Path):
    print(f"\n{'='*50}", flush=True)
    print(f"▶ {path.name}", flush=True)
    if not path.exists():
        print(f"  ❌ No encontrado: {path}", flush=True)
        return
    try:
        spec = importlib.util.spec_from_file_location(path.stem, str(path))
        mod  = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        print(f"  ✔ OK", flush=True)
    except SystemExit:
        pass
    except Exception as e:
        print(f"  ❌ Error: {e}", flush=True)
        import traceback; traceback.print_exc()


for _script in ["VentasCC1.py", "ConcentrarArchivosCC1.py", "CruzarHistoricos.py"]:
    run_script(_CC1_DIR / _script)

print("\n=== CC1 COMPLETADO ===", flush=True)
