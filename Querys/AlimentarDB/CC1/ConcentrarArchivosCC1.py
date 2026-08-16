import pandas as pd
import os
from glob import glob
from pathlib import Path as _Path
_UP = _Path(os.environ.get("USERPROFILE", r"C:\Users\ANALISTA_CC"))
ONEDRIVE    = _Path(os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive") or
                    str(_UP / "OneDrive - CELULAR EXPRESS SA DE CV"))
LOCAL_CELEX = _UP / "CELULAR EXPRESS SA DE CV"

# ==========================================
# CARPETA DONDE ESTÁN LOS XLSX
# ==========================================
carpeta = str(ONEDRIVE / "CC1")

# ==========================================
# CARPETA DE SALIDA CSV
# ==========================================
salidaArchivo = str(LOCAL_CELEX / "HISTORICO - Documentos" / "CC1" / "Archivos")

# ==========================================
# ARCHIVO A IGNORAR
# ==========================================
archivo_ignorar = "Reporte Gral. Marcaciones Data 2026.xlsx"

# ==========================================
# LISTA DE MESES
# ==========================================
meses = [
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre"
]

# ==========================================
# CREAR CARPETA SI NO EXISTE
# ==========================================
os.makedirs(salidaArchivo, exist_ok=True)

# ==========================================
# BUSCAR XLSX
# ==========================================
archivos = glob(os.path.join(carpeta, "*.xlsx"))

for archivo in archivos:

    nombre_archivo = os.path.basename(archivo)

    # Ignorar archivo específico
    if nombre_archivo.lower() == archivo_ignorar.lower():
        print(f"Ignorando: {nombre_archivo}")
        continue

    print(f"\nProcesando: {nombre_archivo}")

    # Lista de dfs por archivo
    dfs_archivo = []

    try:

        xls = pd.ExcelFile(archivo)

        for hoja in xls.sheet_names:

            mes_encontrado = None

            # Buscar mes
            for mes in meses:

                if hoja.startswith(mes):
                    mes_encontrado = mes
                    break

            # Si encontró mes válido
            if mes_encontrado:

                print(f"   -> Hoja encontrada: {hoja}")

                try:

                    df = pd.read_excel(
                        archivo,
                        sheet_name=hoja
                    )

                    # Agregar columnas
                    df["MES"] = mes_encontrado
                    df["ARCHIVO"] = nombre_archivo

                    dfs_archivo.append(df)

                except Exception as e:
                    print(f"Error leyendo hoja {hoja}: {e}")

        # ==========================================
        # CONCATENAR Y EXPORTAR CSV
        # ==========================================
        if dfs_archivo:

            df_final = pd.concat(dfs_archivo, ignore_index=True)

            # Nombre CSV
            nombre_csv = os.path.splitext(nombre_archivo)[0] + ".csv"

            ruta_csv = os.path.join(salidaArchivo, nombre_csv)

            # Exportar CSV
            df_final.to_csv(
                ruta_csv,
                index=False,
                encoding="utf-8-sig"
            )

            print(f"CSV generado: {ruta_csv}")

        else:
            print("No se encontraron hojas de meses.")

    except Exception as e:
        print(f"Error procesando archivo {nombre_archivo}: {e}")

print("\n===================================")
print("PROCESO TERMINADO")
print("===================================")