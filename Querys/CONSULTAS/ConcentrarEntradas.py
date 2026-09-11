import pandas as pd
import glob
import os
from Funciones import *





# Ruta de la carpeta con los CSV
carpeta = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\historicoLlamadas\entradas"


rutaSalida= r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\historicoLlamadas"






import pandas as pd
import glob
import os

# Ruta de la carpeta con los CSV
carpeta = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\historicoLlamadas\entradas"

# Columnas que deseas conservar
columnas_seleccionadas = [
    "telefono1",
    "SegmentoRENTA",
    "SegmentoEQUIPO",
    "FechaQuincena",
    "SegmentoVENCE",
    "DDBB",
    "Conteo"
]



# Buscar todos los CSV en la carpeta
archivos_csv = glob.glob(os.path.join(carpeta, "*.csv"))

# Consolidar todos los archivos CSV
df_lista = []
for archivo in archivos_csv:
    try:
        try:
            # Archivos nuevos generados en UTF-8 (incluido UTF-8 con BOM).
            df = pd.read_csv(archivo, encoding="utf-8-sig", low_memory=False)
            codificacion = "utf-8"
        except UnicodeDecodeError:
            # Compatibilidad con archivos históricos generados en Windows.
            df = pd.read_csv(archivo, encoding="cp1252", low_memory=False)
            codificacion = "Windows-1252"

        df_lista.append(df)
        print(f"Archivo leído ({codificacion}): {archivo}")
    except Exception as e:
        print(f"Error al leer {archivo}: {e}")

# Unir todos los DataFrames
df_consolidado = pd.concat(df_lista, ignore_index=True)

# Seleccionar solo las columnas deseadas (las que existan)
columnas_existentes = [c for c in columnas_seleccionadas if c in df_consolidado.columns]
df_consolidado = df_consolidado[columnas_existentes]

# Extraer los dos primeros caracteres de SegmentoVENCE y convertir a número
df_consolidado["num_segmento"] = pd.to_numeric(
    df_consolidado["SegmentoVENCE"].astype(str).str[:2], errors="coerce"
)



# Clasificar según los rangos
df_consolidado["Vencidos"] = pd.cut(
    df_consolidado["num_segmento"],
    bins=[-float("inf"), 7, 11, float("inf")],
    labels=["01-03 meses", "03-12 meses", "mas de 12 meses"]
)

# Eliminar columna temporal
df_consolidado.drop(columns="num_segmento", inplace=True)



df_consolidado = df_consolidado[ df_consolidado["FechaQuincena"] >= "2026-01-01"]

 
df_consolidado["FechaQuincena"] = pd.to_datetime(df_consolidado["FechaQuincena"], errors='coerce')
df_consolidado["Quincena"] = df_consolidado["FechaQuincena"].apply(obtener_quincena)

        
# Mostrar muestra del resultado
print(df_consolidado.head())




df_consolidado.to_csv(os.path.join(rutaSalida, "BasesEntradas.csv"), index=False, encoding="utf-8")


