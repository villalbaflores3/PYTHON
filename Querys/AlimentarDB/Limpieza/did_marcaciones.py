import pandas as pd
import os
import sys
import time
import zipfile
from pathlib import Path
import pythoncom
import win32com.client

# Evita UnicodeEncodeError con los "✓" del log si la consola no usa UTF-8
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_UP = Path(os.environ.get("USERPROFILE", r"C:\Users\ANALISTA_CC"))
ONEDRIVE    = Path(os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive") or
                   str(_UP / "OneDrive - CELULAR EXPRESS SA DE CV"))
LOCAL_CELEX = _UP / "CELULAR EXPRESS SA DE CV"

RUTA_CSV    = LOCAL_CELEX / "HISTORICO - Documentos" / "HISTORICO" / "base de datos" / "historicoLlamadas.csv"
RUTA_SALIDA = ONEDRIVE / "did_marcaciones.xlsx"

df = pd.read_csv(RUTA_CSV, encoding="latin1", low_memory=False)

# Duracion en HH:MM:SS → segundos
df["_seg"] = pd.to_timedelta(df["Duracion"].astype(str), errors="coerce").dt.total_seconds().fillna(0)

# ── Hoja Clasificacion ────────────────────────────────────────────────────────
df["Contacto"]      = df["_seg"].apply(lambda x: "SI" if x > 0 else "NO")
df["Clasificacion"] = df["_seg"].apply(lambda x: "CONTACTO" if x > 0 else "NO CONTACTO")

m1 = df["motivo1"].astype(str).str.upper()
df["TipoMotivo"] = "OTRO"
df.loc[m1.str.contains("CORTA",     na=False), "TipoMotivo"] = "CORTA"
df.loc[m1.str.contains("NO ENLAZA", na=False), "TipoMotivo"] = "NO ENLAZA"

df["EtiquetaMotivo"] = ""
df.loc[m1.str.contains("CORTA",     na=False), "EtiquetaMotivo"] = "CORTA LLAMADA"
df.loc[m1.str.contains("NO ENLAZA", na=False), "EtiquetaMotivo"] = "NO ENLAZA LLAMADA"

df["Mes"] = pd.to_datetime(df["FechaLlamada"], errors="coerce").dt.to_period("M").astype(str)

cols_salida = ["dv_dnid", "FechaLlamada", "Mes", "telefono1",
               "Duracion", "Contacto", "Clasificacion", "TipoMotivo", "EtiquetaMotivo", "motivo1", "login", "Estatus"]
cols_salida = [c for c in cols_salida if c in df.columns]
clasificacion = df[cols_salida].copy()


def _valor_celda(v):
    if pd.isna(v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    return v


def actualizar_hoja_clasificacion(ruta_archivo, datos):
    """Actualiza SOLO la hoja 'Clasificacion' con los datos mas recientes, usando
    Excel real (COM) en vez de openpyxl. openpyxl reconstruye el zip completo al
    guardar y eso destruye tablas dinamicas reales ya existentes; abrir/guardar
    con Excel preserva todo lo que no se toca (p.ej. una tabla dinamica armada
    a mano en la hoja 'tablas').
    """
    ruta_archivo = Path(ruta_archivo)
    archivo_valido = False
    if ruta_archivo.exists():
        try:
            with zipfile.ZipFile(ruta_archivo) as z:
                archivo_valido = z.testzip() is None
        except zipfile.BadZipFile:
            archivo_valido = False
        if ruta_archivo.exists() and not archivo_valido:
            print(f"[AVISO] {ruta_archivo.name} esta corrupto; se regenera desde cero.")

    pythoncom.CoInitialize()
    excel = win32com.client.Dispatch("Excel.Application")
    excel.Visible = False
    excel.DisplayAlerts = False
    es_nuevo = not archivo_valido
    if archivo_valido:
        wb = excel.Workbooks.Open(str(ruta_archivo), UpdateLinks=False)
        time.sleep(15)  # archivo grande: dar margen a que Excel termine de cargarlo
    else:
        wb = excel.Workbooks.Add()

    try:
        nombres_hojas = [s.Name for s in wb.Worksheets]

        if "Clasificacion" in nombres_hojas:
            ws = wb.Worksheets("Clasificacion")
            ws.Cells.Clear()
        else:
            ws = wb.Worksheets.Add()
            ws.Name = "Clasificacion"

        if "tablas" not in nombres_hojas:
            wb.Worksheets.Add().Name = "tablas"

        # Quitar hojas default sobrantes (Hoja1/Sheet1) al crear el libro nuevo
        for s in list(wb.Worksheets):
            if s.Name not in ("Clasificacion", "tablas"):
                s.Delete()

        filas = [tuple(datos.columns)] + [
            tuple(_valor_celda(v) for v in fila)
            for fila in datos.itertuples(index=False, name=None)
        ]
        n_filas = len(filas)
        n_cols  = len(filas[0])
        destino = ws.Range(ws.Cells(1, 1), ws.Cells(n_filas, n_cols))
        destino.Value = filas

        if es_nuevo:
            wb.SaveAs(str(ruta_archivo))
        else:
            wb.Save()

        print(f"did_marcaciones.xlsx actualizado  ({len(datos):,} filas en 'Clasificacion')")
    finally:
        wb.Close(False)
        excel.Quit()


actualizar_hoja_clasificacion(RUTA_SALIDA, clasificacion)
