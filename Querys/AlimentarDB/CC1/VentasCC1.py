import pandas as pd
from Funciones import quitar_acentos, ONEDRIVE, LOCAL_CELEX



# ==========================================
# RUTA BASE
# ==========================================
ruta_base = str(LOCAL_CELEX / "HISTORICO - Documentos" / "CC1" / "Archivos")

# ==========================================
# RECOVERY
# ==========================================
df_recovery = pd.read_csv(
    fr"{ruta_base}\Bases Gral. Liver. Recovery 2026.csv",
    encoding="utf-8",
    low_memory=False
)




df_recovery = df_recovery.rename(columns={
    "TELEFONO 2": "NÚMERO"
})

cols_recovery = ["NÚMERO", "MES", "Folio Cita"]
# Incluir cualquier columna cuyo encabezado contenga 'movimiento' (insensible a mayúsculas)
mov_cols = [c for c in df_recovery.columns if 'movimiento' in c.lower()]
cols_recovery = cols_recovery + mov_cols

df_recovery = df_recovery[
    [c for c in cols_recovery if c in df_recovery.columns]
]

# ==========================================
# RENO
# ==========================================
df_reno = pd.read_csv(
    fr"{ruta_base}\Bases Gral. Liver. Reno 2026.csv",
    encoding="utf-8",
    low_memory=False
)

cols_reno = ["NÚMERO", "Folio Cita", "MES"]
mov_cols = [c for c in df_reno.columns if 'movimiento' in c.lower()]
cols_reno = cols_reno + mov_cols

df_reno = df_reno[
    [c for c in cols_reno if c in df_reno.columns]
]

# ==========================================
# SMART PREPAGO
# ==========================================
df_smart = pd.read_csv(
    fr"{ruta_base}\Bases Gral. Liver. Smart Prepago 2026.csv",
    encoding="utf-8",
    low_memory=False
)

cols_smart = ["NÚMERO", "MES"]
mov_cols = [c for c in df_smart.columns if 'movimiento' in c.lower()]
cols_smart = cols_smart + mov_cols

df_smart = df_smart[
    [c for c in cols_smart if c in df_smart.columns]
]

# ==========================================
# TD PREPAGO
# ==========================================
df_td = pd.read_csv(
    fr"{ruta_base}\Bases Gral. Liver. TD prepago 2026.csv",
    encoding="utf-8",
    low_memory=False
)

cols_td = ["NÚMERO", "FOLIO WISH"]
mov_cols = [c for c in df_td.columns if 'movimiento' in c.lower()]
cols_td = cols_td + mov_cols

df_td = df_td[
    [c for c in cols_td if c in df_td.columns]
]

# ==========================================
# LIMPIAR NUMEROS
# ==========================================
for df in [df_recovery, df_reno, df_smart, df_td]:
    
    df["NÚMERO"] = (
        df["NÚMERO"]
        .astype(str)
        .str.replace(".0", "", regex=False)
        .str.strip()
    )

# ==========================================
# CARGAR VENTAS
# ==========================================
ruta_ventas_vendedor = str(ONEDRIVE / "REPORTE" / "Ventas_Con_Vendedor.xlsx")
ruta_ventas_sin      = str(ONEDRIVE / "REPORTE" / "Ventas_Sin_Vendedor.xlsx")

df_ventas_v = pd.read_excel(ruta_ventas_vendedor)
df_ventas_s = pd.read_excel(ruta_ventas_sin)

df_ventas = pd.concat([df_ventas_v, df_ventas_s], ignore_index=True)

df_ventas = df_ventas.rename(columns={
    "NumeroCelular": "NÚMERO"
})

df_ventas["NÚMERO"] = (
    df_ventas["NÚMERO"]
    .astype(str)
    .str.replace(".0", "", regex=False)
    .str.strip()
)

# ==========================================
# MERGES
# ==========================================
df_total = (
    df_ventas
    .merge(
        df_recovery,
        on="NÚMERO",
        how="left",
        suffixes=("", "_RECOVERY")
    )
    .merge(
        df_reno,
        on="NÚMERO",
        how="left",
        suffixes=("", "_RENO")
    )
    .merge(
        df_smart,
        on="NÚMERO",
        how="left",
        suffixes=("", "_SMART")
    )
    .merge(
        df_td,
        on="NÚMERO",
        how="left",
        suffixes=("", "_TD")
    )
)

# ==========================================
# FILTRAR MATCHES
# ==========================================
df_total_match = df_total[
    df_total["MES"].notna() |
    df_total["MES_RENO"].notna() |
    df_total["MES_SMART"].notna() |
    df_total["FOLIO WISH"].notna()
]



# ==========================================
# LIMPIAR TIPO ACTIVACION
# ==========================================
df_total_match["TipoActivacion"] = (
    df_total_match["TipoActivacion"]
    .astype(str)
    .apply(quitar_acentos)
)



# ==========================================
# CREAR INDICADOR DE MATCH
# ==========================================

df_total_match["TieneMatch"] = (
    df_total_match["MES"].notna() |
    df_total_match["MES_RENO"].notna() |
    df_total_match["MES_SMART"].notna() |
    df_total_match["FOLIO WISH"].notna()
)

# ==========================================
# ORDENAR
# Primero los que SI tienen match
# ==========================================

df_total_match = df_total_match.sort_values(
    by="TieneMatch",
    ascending=False
)

# ==========================================
# QUITAR DUPLICADOS POR FOLIO
# Conserva el primero (el que tiene match)
# ==========================================

df_total_match = df_total_match.drop_duplicates(
    subset=["FolioWish"],
    keep="first"
)



# ==========================================
# ELIMINAR COLUMNA AUXILIAR
# ==========================================

df_total_match = df_total_match.drop(columns=["TieneMatch"])

# ==========================================
# EXPORTAR
# ==========================================
df_total_match.to_csv(
    str(ONEDRIVE / "REPORTE" / "VentasCC1.csv"),
    index=False,
    encoding="utf-8",
    quoting=1
)

print("Archivo generado correctamente")