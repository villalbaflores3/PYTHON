import subprocess
import os
import shutil
import sys
from pathlib import Path




def _detectar_python() -> str:
    """Encuentra un interprete Python que tenga pandas y pywin32 instalados.
    Necesario porque 'python' a secas (PATH del sistema) puede resolver a un
    Python distinto al de los venvs del proyecto, que no tiene esas librerias."""
    
    # Priorizar el venv de Querys (carpeta padre de este script)
    querys_root = Path(__file__).parent.parent.parent  # Querys/
    venv_python = querys_root / ".venv" / "Scripts" / "python.exe"
    
    candidatos = []
    
    # Primero intentar el venv local (más probable que tenga todo)
    if venv_python.exists():
        candidatos.append(venv_python)
    
    # Luego el Python actual del proceso
    candidatos.append(Path(sys.executable))
    
    # Luego otros venvs
    for venv in (
        querys_root.parent / ".venv" / "Scripts" / "python.exe",
    ):
        if venv.exists() and venv not in candidatos:
            candidatos.append(venv)
    
    # Finalmente, buscar en PATH
    encontrado = shutil.which("python") or shutil.which("python3")
    if encontrado:
        py_path = Path(encontrado)
        if py_path not in candidatos:
            candidatos.append(py_path)
    
    # Buscar en AppData como último recurso
    appdata = Path(os.environ.get("LOCALAPPDATA", ""))
    if appdata.exists():
        appdata_pythons = sorted((appdata / "Programs" / "Python").glob("Python*/python.exe"), reverse=True)
        for py in appdata_pythons:
            if py not in candidatos:
                candidatos.append(py)

    for p in candidatos:
        if not p.exists():
            continue
        try:
            r = subprocess.run(
                [str(p), "-c", "import pandas, win32com.client"],
                capture_output=True, timeout=15,
            )
            if r.returncode == 0:
                return str(p)
        except Exception:
            continue

    # Fallback final: si todo falla, retornar el venv si existe, sino "python"
    if venv_python.exists():
        return str(venv_python)
    return "python"






PYTHON = _detectar_python()

# Ruta donde están tus archivos.py
ruta_base    = str(Path(__file__).parent)
rutaPowerApps = str(Path(__file__).parent.parent)

listasNegras = str(Path(__file__).parent / "listasNegras.py")

foliosCC2 = str(Path(__file__).parent / "historicoFoliosVentasCC2 WISHPOS.py")
foliosCC1 = str(Path(__file__).parent / "historicoFoliosVentasCC1.py")

# Ruta donde están tus archivos .py m
ruta_baseSQL = str(Path(__file__).parent.parent)



# Lista de archivos en el orden que quieres ejecutar   
archivos = ['asistencia.py', 'historicoAgentes.py', 
            'historicoLlamadas.py',listasNegras,'limpiezaBase.py' ,foliosCC2,
            'consolidar.py','did_marcaciones.py','ActualizarArchivos.py']






# Ejecutar cada archivo  
for archivo in archivos:
    ruta_completa = os.path.join(ruta_base, archivo)
    if os.path.exists(ruta_completa):
        print(f"Ejecutando: {archivo}")
        subprocess.run([PYTHON, ruta_completa], check=True )
    else:
        print(f"❌ No se encontró el archivo: {ruta_completa}")





# Lista de archivos para subir a BASE DE DATOS
archivosSQL = ['asistenciasSQL.py', 'historicoAgentesSQL.py', 'historicoLlamadasSQL.py']


# Ejecutar cada archivo
for archivo in archivosSQL:
    ruta_completa = os.path.join(ruta_baseSQL, archivo)
    if os.path.exists(ruta_completa):
        print(f"Ejecutando: {archivo}")
        subprocess.run([PYTHON, ruta_completa], check=True)
    else:
        print(f"❌ No se encontró el archivo: {ruta_completa}")
  



  