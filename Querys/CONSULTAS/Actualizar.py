import subprocess
import os
from pathlib import Path

ruta_base    = str(Path(__file__).parent)
rutaPowerApps = str(Path(__file__).parent.parent / "AlimentarDB")
powerApps    = str(Path(__file__).parent.parent / "AlimentarDB" / "PowerApps.py")

foliosCC2 = str(Path(__file__).parent / "historicoFoliosVentasCC2.py")
foliosCC1 = str(Path(__file__).parent / "historicoFoliosVentasCC1.py")
            

     
     
archivos = ['ConcentrarEntradas.py', 'CruzarVentasBase.py', 'ConcentrarTickets v2.py', 
            'historicoAgentesGrupo.py', 'historicoContactoVenta.py', 'ConcentarBaseTelcel.py']



 
# Ejecutar cada archivo
for archivo in archivos:
    ruta_completa = os.path.join(ruta_base, archivo)
    if os.path.exists(ruta_completa):   
        print(f"Ejecutando: {archivo}")
        subprocess.run(['python', ruta_completa], check=True)
    else:    
        print(f"❌ No se encontró el archivo: {ruta_completa}")

 


  
