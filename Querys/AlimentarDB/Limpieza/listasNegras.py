import pymysql
import pandas as pd
import os
from pathlib import Path as _Path
_UP = _Path(os.environ.get("USERPROFILE", r"C:\Users\ANALISTA_CC"))
ONEDRIVE = _Path(os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive") or
                 str(_UP / "OneDrive - CELULAR EXPRESS SA DE CV"))

# Diccionario de configuración
config = {
    'user': 'dtcxcomm_felipe',        # Tu usuario de MySQL
    'password': 'ywjd.@jV8y}g',       # Tu contraseña de MySQL
    'host': '72.29.120.6',            # Dirección del servidor MySQL
    'database': 'dtcxcomm_CELEX'      # Nombre de la base de datos
}






# --- 1. Conectar a MySQL ---
conexion = pymysql.connect(
    host=config['host'],
    user=config['user'],
    password=config['password'],
    database=config['database'],
    charset='utf8mb4'
)




# --- 2. Consulta SQL ---
query = """
SELECT DISTINCT telefono1
FROM historicollamadas
WHERE motivo1 LIKE '%negra%';
"""

# --- 3. Ejecutar y cargar resultado en DataFrame ---
df = pd.read_sql(query, conexion)

# --- 4. Guardar CSV ---
ruta_salida = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\CC2\listas negras.csv"

df.to_csv(ruta_salida, index=False, encoding="utf-8")

# --- 5. Cerrar conexión ---
conexion.close()

print("Archivo 'listas negras.csv' generado correctamente.")
