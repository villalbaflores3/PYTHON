import pandas as pd
import os
from pathlib import Path

# ===============================
# RUTAS
# ===============================
ruta_base = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos"

carpeta_bases     = os.path.join(ruta_base, r"BASES ORIGINALES\purga")
archivo_catalogo  = os.path.join(ruta_base, r"CATALOGOS\CLASIFICACION DE TIPIFICACIONES.xlsx")
archivo_historico = os.path.join(ruta_base, r"HISTORICO\base de datos\historicoLlamadas.csv")

archivo_activaciones = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\DRIVE\ACTIVACIONES.XLSX"
hoja_activaciones    = "WISH"

archivo_listas_negras = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\historicoLlamadas\Escritorio\listas negras.csv"



# ===============================
# CARGAR DATOS COMPARTIDOS (una sola vez)
# ===============================
print("📂 Cargando datos compartidos...")

df_cat = pd.read_excel(archivo_catalogo, usecols=[2, 3])
df_cat.columns = ["item", "puntaje"]
df_cat["item"] = df_cat["item"].astype(str).str.strip()

df_hist = pd.read_csv(
    archivo_historico,
    usecols=[1, 14, 15, 38],
    low_memory=False
)
df_hist.columns = ["telefono", "motivo", "motivo1", "tipo"]
df_hist["telefono"] = df_hist["telefono"].astype(str).str.strip()
df_hist["motivo"]   = df_hist["motivo"].astype(str).str.upper().str.strip()
df_hist["motivo1"]  = df_hist["motivo1"].astype(str).str.upper().str.strip()
df_hist["tipo"]     = df_hist["tipo"].astype(str).str.upper().str.strip()
df_hist["item"]     = df_hist["motivo"] + df_hist["motivo1"]
df_hist = df_hist.merge(df_cat, on="item", how="left")
df_hist["puntaje"] = df_hist["puntaje"].fillna(0)

df_puntos      = df_hist.groupby("telefono", as_index=False)["puntaje"].sum()
df_contacto    = df_hist[df_hist["tipo"] == "CONTACTO"].groupby("telefono").size().reset_index(name="CONTACTO")
df_no_contacto = df_hist[df_hist["tipo"] == "NO CONTACTO"].groupby("telefono").size().reset_index(name="NO_CONTACTO")
df_total       = df_hist.groupby("telefono").size().reset_index(name="TOTAL_LLAMADAS")
df_maquina     = df_hist[df_hist["motivo"] == "MAQUINA CONTESTADORA"].groupby("telefono").size().reset_index(name="MAQUINA_CONTESTADORA")
df_fuera       = df_hist[df_hist["motivo"] == "LINEA FUERA DE SERVICIO"].groupby("telefono").size().reset_index(name="LINEA_FUERA_SERVICIO")
df_no_contesta = df_hist[df_hist["motivo"] == "NO CONTESTA"].groupby("telefono").size().reset_index(name="NO_CONTESTA")

df_activaciones = pd.read_excel(archivo_activaciones, sheet_name=hoja_activaciones, usecols=["NumeroCelular", "Fecha"])
df_activaciones["NumeroCelular"] = df_activaciones["NumeroCelular"].astype(str).str.strip()
df_activaciones = df_activaciones.drop_duplicates(subset="NumeroCelular", keep="last")

df_listas_negras = pd.read_csv(archivo_listas_negras, usecols=[0])
df_listas_negras.columns = ["telefono"]
df_listas_negras["telefono"]    = df_listas_negras["telefono"].astype(str).str.strip()
df_listas_negras["Lista_Negra"] = 1

df_hist_fecha = pd.read_csv(
    archivo_historico,
    usecols=["telefono1", "FechaLlamada", "motivo1"],
    low_memory=False
)
df_hist_fecha["telefono1"]   = df_hist_fecha["telefono1"].astype(str).str.strip()
df_hist_fecha["FechaLlamada"] = pd.to_datetime(df_hist_fecha["FechaLlamada"], errors="coerce")
df_hist_fecha["motivo1"]     = df_hist_fecha["motivo1"].astype(str).str.strip()
df_ultima_llamada = (
    df_hist_fecha
    .sort_values("FechaLlamada", ascending=True, na_position="first")
    .drop_duplicates(subset="telefono1", keep="last")
    [["telefono1", "FechaLlamada", "motivo1"]]
)

print("✅ Datos compartidos cargados.\n")

# ===============================
# FUNCIÓN DE RANGO
# ===============================
def rango_contacto(puntaje):
    if puntaje <= 0:
        return 0
    elif 0 < puntaje < 5:
        return 1
    else:
        return 2

# ===============================
# FUNCIÓN TABLA DINÁMICA
# ===============================
def crear_tabla_dinamica(ruta_archivo):
    import win32com.client
    ruta_abs = str(Path(ruta_archivo).resolve())
    print(f"  [PT] Creando tabla dinámica en: {ruta_abs}")
    excel = win32com.client.DispatchEx("Excel.Application")
    excel.Visible = False
    excel.DisplayAlerts = False
    try:
        wb = excel.Workbooks.Open(ruta_abs)
        ws_data = wb.Sheets(1)
        last_row = ws_data.UsedRange.Rows.Count
        last_col = ws_data.UsedRange.Columns.Count
        src = ws_data.Range(ws_data.Cells(1, 1), ws_data.Cells(last_row, last_col))

        for i in range(1, wb.Sheets.Count + 1):
            if wb.Sheets(i).Name == "TablaDinamica":
                wb.Sheets(i).Delete()
                break

        ws_pt = wb.Sheets.Add(After=wb.Sheets(wb.Sheets.Count))
        ws_pt.Name = "TablaDinamica"

        cache = wb.PivotCaches().Create(SourceType=1, SourceData=src)
        pt = cache.CreatePivotTable(TableDestination=ws_pt.Range("A3"), TableName="ResumenCELEX")

        pf_row = pt.PivotFields("puntaje")
        pf_row.Orientation = 1
        pf_row.Position    = 1

        pf_col = pt.PivotFields("clave_bd")
        pf_col.Orientation = 2
        pf_col.Position    = 1

        pt.AddDataField(pt.PivotFields("linea"), "Cuenta de linea", -4112)

        filtros = ["SegmentoEMPRESA", "listaNegra", "Lista_Negra", "TOTAL_LLAMADAS", "MAQUINA_CONTESTADORA", "LINEA_FUERA_SERVICIO"]
        for pos, campo in enumerate(filtros, start=1):
            try:
                pf = pt.PivotFields(campo)
                pf.Orientation = 3
                pf.Position    = pos
            except Exception:
                print(f"  [AVISO] Filtro '{campo}' no encontrado, se omite.")

        wb.Save()
        print("  [PT] Tabla dinámica creada → hoja 'TablaDinamica'")
    except Exception as e:
        print(f"  [ERROR] Tabla dinámica: {e}")
        raise
    finally:
        excel.Quit()


# ===============================
# PROCESAR CADA ARCHIVO CELEX
# ===============================
archivos = [
    f for f in Path(carpeta_bases).glob("*.xlsx")
    if "_CLASIFICADO_FINAL" not in f.name and "CONSOLIDADO" not in f.name
]

if not archivos:
    print("⚠️  No se encontraron archivos .xlsx en BASES ORIGINALES (o todos ya están procesados).")
else:
    print(f"📋 {len(archivos)} archivo(s) a procesar:\n")
    lista_dfs = []

    for i, archivo_celex in enumerate(archivos, start=1):
        print(f"[{i}/{len(archivos)}] {archivo_celex.name}")
        try:
            df_celex = pd.read_excel(archivo_celex, sheet_name="Sheet1")
            col_telefono = df_celex.columns[1]
            df_celex[col_telefono] = df_celex[col_telefono].astype(str).str.strip()

            df_final = df_celex.merge(df_puntos,      left_on=col_telefono, right_on="telefono", how="left")
            df_final = df_final.merge(df_contacto,    on="telefono", how="left")
            df_final = df_final.merge(df_no_contacto, on="telefono", how="left")
            df_final = df_final.merge(df_total,       on="telefono", how="left")
            df_final = df_final.merge(df_maquina,     on="telefono", how="left")
            df_final = df_final.merge(df_no_contesta, on="telefono", how="left")
            df_final = df_final.merge(df_fuera,       on="telefono", how="left")
            df_final = df_final.merge(df_listas_negras, on="telefono", how="left")
            df_final["Lista_Negra"] = df_final["Lista_Negra"].fillna(0)

            df_final = df_final.merge(
                df_activaciones[["NumeroCelular", "Fecha"]],
                left_on="telefono", right_on="NumeroCelular", how="left"
            )
            df_final = df_final.drop(columns=["NumeroCelular"], errors="ignore")
            df_final["Fecha"] = pd.to_datetime(df_final["Fecha"], errors="coerce").dt.strftime("%Y-%m-%d").fillna("")

            df_final = df_final.merge(
                df_ultima_llamada,
                left_on="telefono", right_on="telefono1", how="left"
            )
            df_final = df_final.drop(columns=["telefono1"], errors="ignore")
            df_final["FechaLlamada"] = pd.to_datetime(df_final["FechaLlamada"], errors="coerce").dt.strftime("%Y-%m-%d").fillna("")

            df_final["RANGO_CONTACTO"] = df_final["puntaje"].apply(rango_contacto)

            lista_dfs.append(df_final)
            print(f"  ✅ Procesado: {len(df_final):,} registros")

        except Exception as e:
            print(f"  ❌ Error procesando {archivo_celex.name}: {e}")

    if not lista_dfs:
        print("\n⚠️  Ningún archivo pudo procesarse correctamente.")
    else:
        # ===============================
        # CONSOLIDAR Y ELIMINAR DUPLICADOS
        # ===============================
        print(f"\n🔀 Consolidando {len(lista_dfs)} archivo(s)...")
        df_consolidado = pd.concat(lista_dfs, ignore_index=True)
        print(f"   Total antes de dedup: {len(df_consolidado):,} registros")

        # Ordenar por fechaquincena desc para que keep='first' conserve el más reciente
        df_consolidado["_fq_sort"] = pd.to_datetime(df_consolidado["fechaquincena"], errors="coerce")
        df_consolidado = df_consolidado.sort_values("_fq_sort", ascending=False, na_position="last")
        df_consolidado = df_consolidado.drop_duplicates(subset="telefono", keep="first")
        df_consolidado = df_consolidado.drop(columns=["_fq_sort"], errors="ignore")
        print(f"   Total después de dedup: {len(df_consolidado):,} registros únicos")

        df_consolidado = df_consolidado.drop(columns=["telefono"], errors="ignore")
        df_consolidado = df_consolidado.fillna(0)

        # ===============================
        # GUARDAR ARCHIVO ÚNICO
        # ===============================
        archivo_salida = Path(carpeta_bases) / "CONSOLIDADO_CLASIFICADO_FINAL.xlsx"
        df_consolidado.to_excel(archivo_salida, index=False)
        print(f"\n💾 Archivo consolidado guardado: {archivo_salida.name}")

        crear_tabla_dinamica(str(archivo_salida))

        print("\n🏁 Proceso completado.")
