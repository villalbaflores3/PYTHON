"""
CC2_runner.py  —  ejecuta los sub-scripts de CC2 sin necesitar Python instalado.
Compilado con PyInstaller como CC2.exe.
"""
import sys, os, importlib.util, io
from pathlib import Path

# Forzar UTF-8 en consola Windows (CP1252 no soporta caracteres especiales)
try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
except Exception:
    pass

_UP      = Path(os.environ.get("USERPROFILE", r"C:\Users\ANALISTA_CC"))
ONEDRIVE = Path(os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive") or
               str(_UP / "OneDrive - CELULAR EXPRESS SA DE CV"))

_LIM_DIR   = ONEDRIVE / "PYTHON" / "Querys" / "AlimentarDB" / "Limpieza"
_ALIM_DIR  = ONEDRIVE / "PYTHON" / "Querys" / "AlimentarDB"
_CONSULTAS = ONEDRIVE / "PYTHON" / "Querys" / "CONSULTAS"

for _p in [str(_CONSULTAS), str(_LIM_DIR), str(_ALIM_DIR)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Pre-cargar Funciones (Limpieza) para que los scripts lo encuentren en sys.modules
try:
    _fspec = importlib.util.spec_from_file_location("Funciones", str(_LIM_DIR / "Funciones.py"))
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
        spec = importlib.util.spec_from_file_location(path.stem.replace(" ", "_"), str(path))
        mod  = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        print(f"  ✔ OK", flush=True)
    except SystemExit:
        pass
    except Exception as e:
        print(f"  ❌ Error: {e}", flush=True)
        import traceback; traceback.print_exc()


_archivos_main = [
    "asistencia.py", "historicoAgentes.py",
    "historicoLlamadas.py", "listasNegras.py",
    "limpiezaBase.py", "historicoFoliosVentasCC2 WISHPOS.py",
    "consolidar.py", "did_marcaciones.py",
]

_archivos_sql = ["asistenciasSQL.py", "historicoAgentesSQL.py", "historicoLlamadasSQL.py"]

for _script in _archivos_main:
    run_script(_LIM_DIR / _script)

for _script in _archivos_sql:
    run_script(_ALIM_DIR / _script)

print("\n=== CC2 COMPLETADO ===", flush=True)
