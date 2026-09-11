import pandas as pd
import os
from pathlib import Path as _Path
_UP = _Path(os.environ.get("USERPROFILE", r"C:\Users\ANALISTA_CC"))
ONEDRIVE    = _Path(os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive") or
                    str(_UP / "OneDrive - CELULAR EXPRESS SA DE CV"))
LOCAL_CELEX = _UP / "CELULAR EXPRESS SA DE CV"


# ===============================
# RUTAS
# ===============================

ruta_base = str(LOCAL_CELEX / "HISTORICO - Documentos")

archivo_celex = ruta_base + r"\BASES ORIGINALES\CELEX_CAMBIO_EQUIPO_PLAN_202608031 1Q SEP.xlsx"
hoja_celex = "Sheet1"
archivo_catalogo = ruta_base + r"\CATALOGOS\CLASIFICACION DE TIPIFICACIONES.xlsx"
archivo_historico = ruta_base + r"\HISTORICO\base de datos\historicoLlamadas.csv"
   
archivo_activaciones = str(ONEDRIVE / "REPORTE" / "DRIVE" / "ACTIVACIONES.XLSX")
hoja_activaciones = "WISH"
archivo_listas_negras = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\CC2\listas negras.csv"


# ===============================
# 1️⃣ LEER CELEX COMPLETO
# ===============================
df_celex = pd.read_excel(
    archivo_celex,
    sheet_name=hoja_celex
)



col_telefono = df_celex.columns[1]  # Columna B
df_celex[col_telefono] = df_celex[col_telefono].astype(str).str.strip()

# ===============================
# 2️⃣ CATALOGO
# ===============================
df_cat = pd.read_excel(archivo_catalogo, usecols=[2, 3])
df_cat.columns = ["item", "puntaje"]
df_cat["item"] = df_cat["item"].astype(str).str.strip()



# ===============================
# 3️⃣ HISTORICO
# ===============================
df_hist = pd.read_csv(
    archivo_historico,
    usecols=[1, 14, 15, 38],  # B, O, P, AM
    low_memory=False
)

df_hist.columns = ["telefono", "motivo", "motivo1", "tipo"]

df_hist["telefono"] = df_hist["telefono"].astype(str).str.strip()
df_hist["motivo"] = df_hist["motivo"].astype(str).str.upper().str.strip()
df_hist["motivo1"] = df_hist["motivo1"].astype(str).str.upper().str.strip()
df_hist["tipo"] = df_hist["tipo"].astype(str).str.upper().str.strip()
df_hist["item"] = df_hist["motivo"] + df_hist["motivo1"]

# ===============================
# 4️⃣ ASIGNAR PUNTAJE
# ===============================
df_hist = df_hist.merge(df_cat, on="item", how="left")
df_hist["puntaje"] = df_hist["puntaje"].fillna(0)

# ===============================
# 5️⃣ MÉTRICAS POR TELÉFONO
# ===============================
df_puntos = df_hist.groupby("telefono", as_index=False)["puntaje"].sum()

df_contacto = (
    df_hist[df_hist["tipo"] == "CONTACTO"]
    .groupby("telefono")
    .size()
    .reset_index(name="CONTACTO")
)

df_no_contacto = (
    df_hist[df_hist["tipo"] == "NO CONTACTO"]
    .groupby("telefono")
    .size()
    .reset_index(name="NO_CONTACTO")
)

df_total = (
    df_hist.groupby("telefono")
    .size()
    .reset_index(name="TOTAL_LLAMADAS")
)

df_maquina = (
    df_hist[df_hist["motivo"] == "MAQUINA CONTESTADORA"]
    .groupby("telefono")
    .size()
    .reset_index(name="MAQUINA_CONTESTADORA")
)

df_fuera = (
    df_hist[df_hist["motivo"] == "LINEA FUERA DE SERVICIO"]
    .groupby("telefono")
    .size()
    .reset_index(name="LINEA_FUERA_SERVICIO")
)

df_no_contesta = (
    df_hist[df_hist["motivo"] == "NO CONTESTA"]
    .groupby("telefono")
    .size()
    .reset_index(name="NO_CONTESTA")
)



# ===============================
# 6️⃣ UNIR TODO AL CELEX COMPLETO
# ===============================
df_final = df_celex.merge(df_puntos, left_on=col_telefono, right_on="telefono", how="left")
df_final = df_final.merge(df_contacto, on="telefono", how="left")
df_final = df_final.merge(df_no_contacto, on="telefono", how="left")
df_final = df_final.merge(df_total, on="telefono", how="left")
df_final = df_final.merge(df_maquina, on="telefono", how="left")
df_final = df_final.merge(df_no_contesta, on="telefono", how="left")
df_final = df_final.merge(df_fuera, on="telefono", how="left")

# ===============================
# 7️⃣ CRUCE ACTIVACIONES -> columna Fecha (hoja WISH)
# ===============================
df_activaciones = pd.read_excel(
    archivo_activaciones,
    sheet_name=hoja_activaciones,
    usecols=["NumeroCelular", "Fecha"]
)
df_activaciones["NumeroCelular"] = df_activaciones["NumeroCelular"].astype(str).str.strip()
df_activaciones = df_activaciones.drop_duplicates(subset="NumeroCelular", keep="last")




# ===============================
# 8️⃣ CRUCE LISTAS NEGRAS -> solo columna A
# ===============================
df_listas_negras = pd.read_csv(archivo_listas_negras, usecols=[0])
df_listas_negras.columns = ["telefono"]
df_listas_negras["telefono"] = df_listas_negras["telefono"].astype(str).str.strip()
df_listas_negras["Lista_Negra"] = 1  # Marca que está en lista negra

df_final = df_final.merge(df_listas_negras, on="telefono", how="left")
df_final["Lista_Negra"] = df_final["Lista_Negra"].fillna(0)

# ===============================
# 9️⃣ CRUCE ACTIVACIONES -> Fecha de activación (hoja WISH)
# ===============================
df_final = df_final.merge(
    df_activaciones[["NumeroCelular", "Fecha"]],
    left_on="telefono",
    right_on="NumeroCelular",
    how="left"
)
df_final = df_final.drop(columns=["NumeroCelular"], errors="ignore")
df_final["Fecha"] = pd.to_datetime(df_final["Fecha"], errors="coerce").dt.strftime("%Y-%m-%d").fillna("")

# ===============================
# 🔟 CRUCE HISTORICO LLAMADAS -> última FechaLlamada y motivo1
# ===============================
df_hist_fecha = pd.read_csv(
    archivo_historico,
    usecols=["telefono1", "FechaLlamada", "motivo1"],
    low_memory=False
)
df_hist_fecha["telefono1"] = df_hist_fecha["telefono1"].astype(str).str.strip()
df_hist_fecha["FechaLlamada"] = pd.to_datetime(df_hist_fecha["FechaLlamada"], errors="coerce")
df_hist_fecha["motivo1"] = df_hist_fecha["motivo1"].astype(str).str.strip()

# Registro más reciente por teléfono (sort ascendente + keep="last")
df_ultima_llamada = (
    df_hist_fecha
    .sort_values("FechaLlamada", ascending=True, na_position="first")
    .drop_duplicates(subset="telefono1", keep="last")
    [["telefono1", "FechaLlamada", "motivo1"]]
)

df_final = df_final.merge(
    df_ultima_llamada,
    left_on="telefono",
    right_on="telefono1",
    how="left"
)
df_final = df_final.drop(columns=["telefono1"], errors="ignore")
df_final["FechaLlamada"] = pd.to_datetime(df_final["FechaLlamada"], errors="coerce").dt.strftime("%Y-%m-%d").fillna("")


# ===============================
# 1️⃣1️⃣ COLUMNA CALCULADA "RANGO_CONTACTO"
# ===============================
def rango_contacto(puntaje):
    if puntaje <= 0:
        return 0
    elif 0 < puntaje < 5:
        return 1
    else:  # puntaje >= 5
        return 2

df_final["RANGO_CONTACTO"] = df_final["puntaje"].apply(rango_contacto)

# ===============================
# 1️⃣2️⃣ LIMPIEZA FINAL
# ===============================
df_final = df_final.fillna(0)
D = df_final.drop(columns=["telefono"], errors="ignore")

# ===============================
# 1️⃣3️⃣ GUARDAR NUEVO ARCHIVO
# ===============================
ruta, nombre = os.path.split(archivo_celex)
nombre_base, ext = os.path.splitext(nombre)

archivo_salida = os.path.join(
    ruta,
    f"{nombre_base}_CLASIFICADO_FINAL{ext}"
)

df_final.to_excel(archivo_salida, index=False)

print("✅ Archivo final generado con todos los cruces y columna RANGO_CONTACTO")
print(f"📄 Nuevo archivo: {archivo_salida}")

# ===============================
# 1️⃣4️⃣ TABLA DINÁMICA EN EXCEL
# ===============================
def crear_tabla_dinamica(ruta_archivo):
    import time
    import pythoncom
    import win32com.client
    from pathlib import Path as _Path

    ruta_abs = str(_Path(ruta_archivo).resolve())

    if not _Path(ruta_abs).is_file():
        raise FileNotFoundError(f"No existe el archivo: {ruta_abs}")

    print(f"\n[PT] Creando tabla dinámica en: {ruta_abs}")

    pythoncom.CoInitialize()
    excel = win32com.client.DispatchEx("Excel.Application")
    excel.Visible = False
    excel.DisplayAlerts = False
    wb = None

    try:
        ultimo_error = None
        for intento in range(1, 6):
            try:
                wb = excel.Workbooks.Open(
                    ruta_abs,
                    UpdateLinks=0,
                    ReadOnly=False,
                    IgnoreReadOnlyRecommended=True,
                )
                break
            except Exception as error:
                ultimo_error = error
                print(
                    f"[PT] Excel no pudo abrir el archivo "
                    f"(intento {intento}/5). Reintentando en 5 segundos..."
                )
                time.sleep(5)
        else:
            raise RuntimeError(
                "Excel no pudo abrir el archivo después de 5 intentos. "
                f"Puede estar abierto, bloqueado o sincronizándose: {ruta_abs}"
            ) from ultimo_error

        ws_data = wb.Sheets(1)

        last_row = ws_data.UsedRange.Rows.Count
        last_col = ws_data.UsedRange.Columns.Count
        src = ws_data.Range(
            ws_data.Cells(1, 1),
            ws_data.Cells(last_row, last_col)
        )

        # Eliminar hoja previa si existe
        for i in range(1, wb.Sheets.Count + 1):
            if wb.Sheets(i).Name == "TablaDinamica":
                wb.Sheets(i).Delete()
                break

        ws_pt = wb.Sheets.Add(After=wb.Sheets(wb.Sheets.Count))
        ws_pt.Name = "TablaDinamica"

        # Caché y tabla
        cache = wb.PivotCaches().Create(SourceType=1, SourceData=src)
        pt = cache.CreatePivotTable(
            TableDestination=ws_pt.Range("A3"),
            TableName="ResumenCELEX"
        )

        # Filas → puntaje
        pf_row = pt.PivotFields("puntaje")
        pf_row.Orientation = 1   # xlRowField
        pf_row.Position    = 1

        # Columnas → clave_bd
        pf_col = pt.PivotFields("clave_bd")
        pf_col.Orientation = 2   # xlColumnField
        pf_col.Position    = 1

        # Valores → Cuenta de linea
        pt.AddDataField(pt.PivotFields("linea"), "Cuenta de linea", -4112)  # xlCount

        # Filtros
        filtros = [
            "SegmentoEMPRESA",
            "listaNegra",
            "Lista_Negra",
            "TOTAL_LLAMADAS",
            "MAQUINA_CONTESTADORA",
            "LINEA_FUERA_SERVICIO",
        ]
        pos = 1
        for campo in filtros:
            try:
                pf = pt.PivotFields(campo)
                pf.Orientation = 3   # xlPageField
                pf.Position    = pos
                pos += 1
            except Exception:
                print(f"[AVISO] Filtro '{campo}' no encontrado en los datos, se omite.")

        wb.Save()
        print("[PT] Tabla dinámica creada correctamente → hoja 'TablaDinamica'")
    except Exception as e:
        print(f"[ERROR] Tabla dinámica: {e}")
        raise
    finally:
        if wb is not None:
            try:
                wb.Close(SaveChanges=False)
            except Exception:
                pass
        excel.Quit()
        pythoncom.CoUninitialize()

crear_tabla_dinamica(archivo_salida)
