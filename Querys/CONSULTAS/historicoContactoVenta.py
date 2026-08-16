import pandas as pd
import re
from pathlib import Path

# ===============================
# RUTAS
# ===============================
carpeta_entradas  = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\historicoLlamadas\entradas"
archivo_ventas    = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\Ventas_Con_Vendedor.xlsx"
archivo_salida    = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\CC2\BasesOriginalContactacion.xlsx"

# ===============================
# SELECCIONAR ÚLTIMAS 4 QUINCENAS
# ===============================
def extraer_fecha(path):
    m = re.search(r'(\d{8})', path.stem)
    return m.group(1) if m else ""

csvs = [
    (extraer_fecha(f), f)
    for f in Path(carpeta_entradas).glob("CELEX_CAMBIO_EQUIPO_PLAN_*.csv")
    if extraer_fecha(f)
]
csvs.sort(key=lambda x: x[0])
ultimas_4 = csvs[-10:]

if not ultimas_4:
    print("⚠️  No se encontraron archivos CSV en la carpeta de entradas.")
    exit()

print(f"📋 Últimas 4 quincenas seleccionadas:")
for fecha, f in ultimas_4:
    print(f"   {f.name}  →  fecha {fecha}")

# ===============================
# NORMALIZACIÓN DE TELÉFONO
# ===============================
def normalizar_tel(valor):
    if pd.isna(valor):
        return ""
    # Elimina parte decimal si viene como float (ej: 5512345678.0)
    tel = re.sub(r'\.0*$', '', str(valor).strip())
    tel = re.sub(r'\D', '', tel)          # solo dígitos
    if len(tel) == 12 and tel.startswith("52"):
        tel = tel[2:]
    if len(tel) == 11 and tel.startswith("1"):
        tel = tel[1:]
    return tel

# ===============================
# CLASIFICACIÓN DE SegmentoVENCE
# ===============================
def clasificar_segmento(valor):
    if pd.isna(valor):
        return ""
    m = re.match(r'^(\d+)', str(valor).strip())
    if not m:
        return ""
    num = int(m.group(1))
    if num in (1, 2, 3):
        return "RECIENTE"
    elif 4 <= num <= 7:
        return "INTERMEDIO"
    elif 8 <= num <= 11:
        return "UN AÑO"
    else:  # >= 12
        return "MAS DE UN AÑO"

# ===============================
# LEER Y CONCENTRAR LOS 4 CSV
# ===============================
lista_dfs = []
for fecha, archivo in ultimas_4:
    print(f"\n[+] Leyendo {archivo.name}...")
    df = pd.read_csv(
        archivo,
        usecols=["telefono1", "DDBB", "FechaQuincena", "SegmentoVENCE"],
        encoding="latin1",
        low_memory=False
    )
    df["telefono1"] = df["telefono1"].astype(str).str.strip().apply(normalizar_tel)
    df["Clasificacion_Vence"] = df["SegmentoVENCE"].apply(clasificar_segmento)
    lista_dfs.append(df)
    print(f"   {len(df):,} registros")

df_base = pd.concat(lista_dfs, ignore_index=True)
print(f"\n📊 Total concentrado: {len(df_base):,} registros")

# ===============================
# CRUCE CON VENTAS_CON_VENDEDOR
# ===============================
print("\n🔀 Cruzando con Ventas_Con_Vendedor.xlsx...")
df_ventas = pd.read_excel(archivo_ventas)
print("\n📋 Columnas de Ventas_Con_Vendedor.xlsx:")
print(df_ventas.columns.tolist())

# Busca FolioWish ignorando mayúsculas/espacios y renombra a nombre estándar
col_folio = next(
    (c for c in df_ventas.columns if c.strip().lower() == "foliowish"),
    None
)
if col_folio and col_folio != "FolioWish":
    df_ventas = df_ventas.rename(columns={col_folio: "FolioWish"})

columnas_ventas = ["NumeroCelular", "EstatusWish", "Fecha", "FolioWish", "Mes", "Nombre_Vendedor"]
df_ventas = df_ventas[[c for c in columnas_ventas if c in df_ventas.columns]]
df_ventas["NumeroCelular"] = df_ventas["NumeroCelular"].astype(str).str.strip().apply(normalizar_tel)
# Quedarse con el registro más reciente por número en caso de duplicados
df_ventas = df_ventas.sort_values("Fecha", ascending=False).drop_duplicates(subset="NumeroCelular", keep="first")

# --- DIAGNÓSTICO: muestra 5 valores de cada lado para verificar formato ---
print("\n🔍 Muestra telefono1 (base):")
print(df_base["telefono1"].dropna().head())
print("\n🔍 Muestra NumeroCelular (ventas):")
print(df_ventas["NumeroCelular"].dropna().head())
coincidencias = df_base["telefono1"].isin(df_ventas["NumeroCelular"]).sum()
print(f"\n✅ Coincidencias encontradas antes del merge: {coincidencias:,}")
# -------------------------------------------------------------------------

df_final = df_base.merge(
    df_ventas,
    left_on="telefono1",
    right_on="NumeroCelular",
    how="left"
)
df_final = df_final.drop(columns=["NumeroCelular"], errors="ignore")

# ===============================
# COLUMNA Tipo_Ingreso
# Compara la quincena de FechaQuincena (base) con la quincena de Fecha (venta)
# ===============================
import calendar

def rango_quincena(fecha_q):
    """Devuelve (inicio, fin) del periodo de la quincena a partir de la fecha de la base."""
    if pd.isna(fecha_q):
        return None, None
    try:
        d = pd.Timestamp(fecha_q)
    except Exception:
        return None, None
    if d.day > 15:
        # Día > 15 → 1Q del mes siguiente (ej: 29-may → 1-15 jun)
        sig = d + pd.DateOffset(months=1)
        return pd.Timestamp(sig.year, sig.month, 1), pd.Timestamp(sig.year, sig.month, 15)
    else:
        # Día <= 15 → 2Q del mismo mes (ej: 15-jun → 16-30 jun)
        ultimo = calendar.monthrange(d.year, d.month)[1]
        return pd.Timestamp(d.year, d.month, 16), pd.Timestamp(d.year, d.month, ultimo)

_tolerancia = pd.Timedelta(days=5)

def tipo_ingreso(row):
    folio = row.get("FolioWish", None)
    if pd.isna(folio) or str(folio).strip() in ("", "nan"):
        return ""
    fecha_venta = pd.to_datetime(row.get("Fecha"), errors="coerce")
    if pd.isna(fecha_venta):
        return ""
    inicio, fin = rango_quincena(row.get("FechaQuincena"))
    if inicio is None:
        return ""
    if (inicio - _tolerancia) <= fecha_venta <= (fin + _tolerancia):
        return "MISMA QUINCENA"
    return "OTRA QUINCENA"

df_final["Tipo_Ingreso"] = df_final.apply(tipo_ingreso, axis=1)

# ===============================
# HOJA 2: HISTÓRICO DE LLAMADAS — ÚLTIMOS 2 MESES AGRUPADO POR DÍA
# ===============================
print("\n📞 Cargando histórico de llamadas...")
archivo_historico = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\HISTORICO\base de datos\historicoLlamadas.csv"

df_hist = pd.read_csv(
    archivo_historico,
    usecols=["telefono1", "FechaLlamada", "Duracion", "Contacto"],
    encoding="latin1",
    low_memory=False
)
df_hist["telefono1"]    = df_hist["telefono1"].apply(normalizar_tel)
df_hist["FechaLlamada"] = pd.to_datetime(df_hist["FechaLlamada"], errors="coerce")

fecha_corte = pd.Timestamp.today().normalize() - pd.DateOffset(months=2)
df_hist = df_hist[df_hist["FechaLlamada"] >= fecha_corte].copy()
print(f"   {len(df_hist):,} registros en los últimos 2 meses (desde {fecha_corte.date()})")

df_hist["Contacto"] = df_hist["Contacto"].astype(str).str.upper().str.strip()


# Convierte hh:mm:ss a segundos totales
df_hist["Duracion_seg"] = (
    pd.to_timedelta(df_hist["Duracion"].astype(str).str.strip(), errors="coerce")
    .dt.total_seconds()
    .fillna(0)
)

resumen_hist = (
    df_hist
    .groupby(df_hist["FechaLlamada"].dt.date)
    .agg(
        Total_Llamadas  = ("telefono1",    "count"),
        Con_Duracion    = ("Duracion_seg", lambda x: (x > 1).sum()),
        Contactos       = ("Contacto",     lambda x: (x == "CONTACTO").sum()),
    )
    .reset_index()
    .rename(columns={"FechaLlamada": "Dia"})
)

resumen_hist["Pct_Efectividad"] = (
    resumen_hist["Contactos"] / resumen_hist["Total_Llamadas"] * 100
).round(2)

resumen_hist = resumen_hist.sort_values("Dia", ascending=False)

# ===============================
# HOJA 3: MÉTRICAS POR Clasificacion_Vence
# Cruza df_hist con df_base para asignar Clasificacion_Vence a cada llamada
# y agrupa las métricas por esa clasificación.
# ===============================

# Mapa telefono1 → Clasificacion_Vence (registro más reciente por FechaQuincena)
mapa_vence = (
    df_base[["telefono1", "FechaQuincena", "Clasificacion_Vence"]]
    .copy()
    .assign(FechaQuincena=lambda d: pd.to_datetime(d["FechaQuincena"], errors="coerce"))
    .sort_values("FechaQuincena", ascending=False)
    .drop_duplicates(subset="telefono1", keep="first")
    [["telefono1", "Clasificacion_Vence"]]
)

df_hist_vence = df_hist.merge(mapa_vence, on="telefono1", how="left")
df_hist_vence["Clasificacion_Vence"] = df_hist_vence["Clasificacion_Vence"].fillna("SIN CLASIFICAR")

df_hist_vence["Dia"] = df_hist_vence["FechaLlamada"].dt.date

resumen_vence = (
    df_hist_vence
    .groupby(["Dia", "Clasificacion_Vence"])
    .agg(
        Total_Llamadas = ("telefono1",    "count"),
        Con_Duracion   = ("Duracion_seg", lambda x: (x > 1).sum()),
        Contactos      = ("Contacto",     lambda x: (x == "CONTACTO").sum()),
    )
    .reset_index()
)

resumen_vence["Pct_Efectividad"] = (
    resumen_vence["Contactos"] / resumen_vence["Total_Llamadas"] * 100
).round(2)

# Orden lógico de categorías dentro de cada día
orden = ["RECIENTE", "INTERMEDIO", "UN AÑO", "MAS DE UN AÑO", "SIN CLASIFICAR"]
resumen_vence["_orden"] = resumen_vence["Clasificacion_Vence"].map(
    {v: i for i, v in enumerate(orden)}
).fillna(99)
resumen_vence = resumen_vence.sort_values(["Dia", "_orden"], ascending=[False, True]).drop(columns="_orden")

# ===============================
# GUARDAR — respeta hojas manuales, solo reemplaza las 3 del script
# ===============================
import os
print(f"\n💾 Guardando {archivo_salida}...")

hojas = {"Base": df_final, "HistoricoLlamadas": resumen_hist, "Por_Clasificacion": resumen_vence}

if os.path.exists(archivo_salida):
    with pd.ExcelWriter(archivo_salida, engine="openpyxl", mode="a", if_sheet_exists="replace") as writer:
        for nombre, df in hojas.items():
            df.to_excel(writer, sheet_name=nombre, index=False)
else:
    with pd.ExcelWriter(archivo_salida, engine="openpyxl") as writer:
        for nombre, df in hojas.items():
            df.to_excel(writer, sheet_name=nombre, index=False)

print(f"✅ Archivo guardado.")
print(f"   Hoja 'Base':              {len(df_final):,} registros")
print(f"   Hoja 'HistoricoLlamadas': {len(resumen_hist):,} días")
print(f"   Hoja 'Por_Clasificacion': {len(resumen_vence):,} filas")
