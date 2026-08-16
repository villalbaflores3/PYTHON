import subprocess
import os
from pathlib import Path

# Ruta donde están tus archivos.py
ruta_base = str(Path(__file__).parent)

    
# Lista de archivos en el orden que quieres ejecutar   
archivos = ['VentasCC1.py', 'ConcentrarArchivosCC1.py', 'CruzarHistoricos.py']


# Ejecutar cada archivo  
for archivo in archivos:
    ruta_completa = os.path.join(ruta_base, archivo)
    if os.path.exists(ruta_completa):
        print(f"Ejecutando: {archivo}")
        subprocess.run(['python', ruta_completa], check=True )
    else:
        print(f"❌ No se encontró el archivo: {ruta_completa}")
