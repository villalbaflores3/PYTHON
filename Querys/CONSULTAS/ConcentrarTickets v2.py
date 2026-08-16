import pandas as pd
from pathlib import Path
import re

# ------------------ RUTAS ------------------
CARPETA_INGRESOS = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\INGRESOS TICKETS\INGRESOS"
ARCHIVO_ACTIVACIONES = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\DRIVE\ACTIVACIONES.xlsx"
SHEET_WISH = "WISH"
ARCHIVO_CC = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\CC MASIVO - CC MASIVO\Call Center CC2.xlsx"
SHEET_EXEC = "EJECUTIVOS"
SALIDA = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\CC2\historico_final_tickets.csv"
ruta =r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\historicoLlamadas"


# ------------------ FUNCIONES AUX ------------------
def find_phone_col(columns):
    """Devuelve el nombre real de la columna que contiene el teléfono (busca varias variantes)."""
    variants = [
        "numero", "número", "nÃºmero", "nãºmero", "nÃºmerom", "nÃºmero ", "numero_celular",
        "numerocelular", "numero celular", "numeroCelular", "número celular", "telefono", "teléfono", "tel"
    ]
    cols_lower = {c.strip().lower(): c for c in columns}
    for v in variants:
        if v.lower() in cols_lower:
            return cols_lower[v.lower()]
    # si no encuentra por variantes, intentar una búsqueda por substring
    for c in columns:
        if "num" in c.lower() or "tel" in c.lower():
            return c
    return None

def normalize_number_keep_last10(x):
    """Extrae solo dígitos y devuelve los últimos 10 si hay más, o todos si menor a 10."""
    if pd.isna(x):
        return ""
    s = re.sub(r"\D", "", str(x))
    if s == "":
        return ""
    return s[-10:] if len(s) >= 10 else s

# ------------------ 1) LEER TODOS LOS EXCEL EN LA CARPETA (hoja DatosTickets) ------------------
p = Path(CARPETA_INGRESOS)
files = sorted([f for f in p.glob("*.xls*") if not f.name.startswith("~$")])

if not files:
    raise SystemExit(f"[ERROR] No se encontraron archivos en {CARPETA_INGRESOS}")

df_list = []
for f in files:
    try:
        df_tmp = pd.read_excel(f, sheet_name="DatosTickets", dtype=str)
        df_tmp.columns = df_tmp.columns.str.strip()
        # detectar columna de teléfono (variante) en este archivo
        phone_col = find_phone_col(list(df_tmp.columns))
        if phone_col is None:
            print(f"[WARN] En {f.name} no se encontró columna de teléfono (buscando 'Número'/'Telefono'). Se saltará este archivo.")
            continue
        # renombrar temporalmente la columna detectada a 'NumeroOriginal' para mantenerla
        df_tmp = df_tmp.rename(columns={phone_col: "NumeroOriginal"})
        # asegurar UsuarioAsignado exista (si no, avisar pero seguir)
        if "UsuarioAsignado" not in df_tmp.columns:
            print(f"[WARN] En {f.name} no existe 'UsuarioAsignado'. Se agregará vacía.")
            df_tmp["UsuarioAsignado"] = pd.NA
        # generar columna normalizada para cruces
        df_tmp["NumeroCelular_norm"] = df_tmp["NumeroOriginal"].apply(normalize_number_keep_last10)
        df_tmp["archivo_origen"] = f.name
        df_list.append(df_tmp)
    except Exception as e:
        print(f"[WARN] Error leyendo {f.name}: {e}")

if not df_list:
    raise SystemExit("[ERROR] Ningún archivo válido con hoja 'DatosTickets' y columna teléfono encontrada.")

df_all = pd.concat(df_list, ignore_index=True)
# también generamos una columna 'UsuarioAsignado' limpia
df_all["UsuarioAsignado"] = df_all["UsuarioAsignado"].astype(str).str.strip().replace({"nan": ""})

# ------------------ 2) LEER ACTIVACIONES (WISH) y normalizar teléfono ------------------
df_wish = pd.read_excel(ARCHIVO_ACTIVACIONES, sheet_name=SHEET_WISH, dtype=str)
df_wish.columns = df_wish.columns.str.strip()

# localizar columna que contiene el número en ACTIVACIONES (si no se llama exactamente NumeroCelular)
phone_col_wish = find_phone_col(list(df_wish.columns))
if phone_col_wish is None:
    raise SystemExit(f"[ERROR] No se encontró columna de teléfono en {ARCHIVO_ACTIVACIONES} hoja {SHEET_WISH}")


# renombrar a NumeroOriginal si es distinto
if phone_col_wish != "NumeroOriginal":
    df_wish = df_wish.rename(columns={phone_col_wish: "NumeroOriginal"})

# asegurar columnas EstatusWish, Estatus_Activacion existan
for c in ["EstatusWish", "Estatus_Activacion"]:
    if c not in df_wish.columns:
        df_wish[c] = pd.NA

df_wish["NumeroCelular_norm"] = df_wish["NumeroOriginal"].apply(normalize_number_keep_last10)

# si hay duplicados: tomar primero no nulo por Estatus (regla simple)
def first_notna(series):
    s = series.dropna().astype(str)
    return s.iloc[0] if not s.empty else pd.NA

df_wish_dedup = (
    df_wish
    .groupby("NumeroCelular_norm", dropna=False, as_index=False)
    .agg({
        "EstatusWish": first_notna,
        "Estatus_Activacion": first_notna
    })
)

# ------------------ 3) MERGE df_all con ACTIVACIONES por NumeroCelular_norm ------------------
df_merged = df_all.merge(
    df_wish_dedup[['NumeroCelular_norm', 'EstatusWish', 'Estatus_Activacion']],
    left_on='NumeroCelular_norm',
    right_on='NumeroCelular_norm',
    how='left'
)

# ------------------ 4) crear columna 'tipo' basada en Estatus_Activacion (case-insensitive) ------------------
df_merged["tipo"] = df_merged["Estatus_Activacion"].apply(
    lambda x: "Activado" if isinstance(x, str) and "activado" in x.lower() else "No activado"
)

# ------------------ 5) LEER EJECUTIVOS y traer Staff (merge por UsuarioAsignado -> Login) ------------------
df_exec = pd.read_excel(ARCHIVO_CC, sheet_name=SHEET_EXEC, dtype=str)
df_exec.columns = df_exec.columns.str.strip()

# localizar la columna Login (variantes)
login_col = None
for c in df_exec.columns:
    if c.strip().lower() == "login" or c.strip().lower() == "usuario":
        login_col = c
        break
if login_col is None:
    raise SystemExit(f"[ERROR] No se encontró la columna 'Login' en {ARCHIVO_CC} hoja {SHEET_EXEC}")

# renombrar a 'Login' si hace falta
if login_col != "Login":
    df_exec = df_exec.rename(columns={login_col: "Login"})

if "Staff" not in df_exec.columns:
    df_exec["Staff"] = pd.NA

df_exec["Login"] = df_exec["Login"].astype(str).str.strip()
df_exec_unique = df_exec.drop_duplicates(subset=["Login"], keep="first")[["Login", "Staff"]]

df_final = df_merged.merge(
    df_exec_unique,
    how="left",
    left_on="UsuarioAsignado",
    right_on="Login"
)

df_final.drop(columns=["Login"], inplace=True, errors="ignore")
df_final["Staff"] = df_final["Staff"].fillna("Sin staff")

# ------------------ 6) OPCIONES: elegir columnas y guardar ------------------
# Recomiendo conservar: idTicket (si existe), FechaAlta, UsuarioAsignado, NumeroOriginal, NumeroCelular_norm, Prioridad (si existe), EstatusWish, Estatus_Activacion, tipo, Staff, archivo_origen
cols_preferidas = []
for c in ["idTicket", "FechaAlta", "UsuarioAsignado", "NumeroOriginal", "NumeroCelular_norm", "Prioridad",
          "EstatusWish", "Estatus_Activacion", "tipo", "Staff", "archivo_origen"]:
    if c in df_final.columns:
        cols_preferidas.append(c)




COLUMNAS_FINALES = ["idTicket", "FechaAlta", "UsuarioAsignado", "NumeroCelular_norm","EstatusWish","Estatus_Activacion","tipo","Staff"]

# Filtrar únicamente las columnas existentes
cols_existentes = [c for c in COLUMNAS_FINALES if c in df_final.columns]

df_export = df_final[cols_existentes]






pronostico = df_export.copy()

# Mapeos seguros
meses = {
    1: "ene", 2: "feb", 3: "mar", 4: "abr",
    5: "may", 6: "jun", 7: "jul", 8: "ago",
    9: "sep", 10: "oct", 11: "nov", 12: "dic"
}

dias = {
    0: "lun",
    1: "mar",
    2: "mie",
    3: "jue",
    4: "vie",
    5: "sab",
    6: "dom"
}

# Limpieza y conversión
pronostico["FechaAlta"] = (
    pronostico["FechaAlta"]
    .astype(str)
    .str.strip()
    .replace({"": None, "NaT": None})
)

pronostico["FechaAlta"] = pd.to_datetime(
    pronostico["FechaAlta"],
    dayfirst=True,
    errors="coerce"
).dt.normalize()

# Día de la semana y mes
pronostico["dia_semana"] = pronostico["FechaAlta"].dt.weekday.map(dias)
pronostico["mes"] = pronostico["FechaAlta"].dt.month.map(meses)

# Para numerar por día de la semana dentro del mes (solo por fecha única)
pronostico = pronostico.sort_values("FechaAlta")
pronostico["num_dia_mes"] = (
    pronostico.drop_duplicates(subset=["FechaAlta"])
    .groupby([pronostico["FechaAlta"].dt.to_period("M"),
              pronostico["FechaAlta"].dt.weekday])
    .cumcount() + 1
)

# Rellenar el número para todos los registros del mismo día
pronostico["num_dia_mes"] = pronostico["num_dia_mes"].ffill()

# Crear columna final y FORZAR a texto
pronostico["dia_mes"] = (
    pronostico["dia_semana"] + "-" +
    pronostico["num_dia_mes"].astype(int).astype(str)
)

# ✅ Guardar como CSV (dia_mes será texto)
pronostico["dia_mes"] = pronostico["dia_mes"].astype(str)
pronostico.to_excel(
    ruta + "/pronosticos.xlsx",
    index=False,
    engine="openpyxl"
)



# Guardar CSV final
Path(Path(SALIDA).parent).mkdir(parents=True, exist_ok=True)
df_export.to_csv(SALIDA, index=False, encoding="utf-8-sig"
                 
                 
                             
                 )


print("[OK] Proceso completado.")
print(f"Archivo guardado en: {SALIDA}")
print("Columnas exportadas:", cols_existentes)
print(df_export.head(10).to_string(index=False))


