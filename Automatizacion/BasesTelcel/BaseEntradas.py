import pandas as pd
import re
import os
import unicodedata
import tkinter as tk
from tkinter import filedialog
from datetime import datetime

# ─────────────────────────────────────────────────────────────────────────────
# Seleccionar Excel de entrada
# ─────────────────────────────────────────────────────────────────────────────
root = tk.Tk()
root.withdraw()

xlsx_path = filedialog.askopenfilename(
    title="Selecciona el archivo Excel (BASE XLSX)",
    filetypes=[("Excel files", "*.xlsx *.xls"), ("All files", "*.*")],
)
root.destroy()

if not xlsx_path:
    raise SystemExit("No se seleccionó archivo.")

# Nombre base: todo hasta el primer bloque de 8 dígitos (fecha YYYYMMDD)
raw_name = os.path.splitext(os.path.basename(xlsx_path))[0]
m = re.match(r'^(.*?\d{8})', raw_name)
nombre_archivo = m.group(1) if m else raw_name

# Prefijo del nombre (primer segmento antes del primer _), ej: CELEX, RENO
prefijo = raw_name.split("_")[0]

# ─────────────────────────────────────────────────────────────────────────────
# Leer Excel
# ─────────────────────────────────────────────────────────────────────────────
df = pd.read_excel(xlsx_path, sheet_name="Sheet1", dtype=str).fillna("")

# ─────────────────────────────────────────────────────────────────────────────
# Mapeo: columna XLSX → columna CSV  (en el orden final del CSV)
# ─────────────────────────────────────────────────────────────────────────────
COLUMNAS = [
    # (col_xlsx,               col_csv)
    ("nombre",                 "nombre_contacto"),
    ("linea",                  "telefono1"),
    ("cuenta",                 "cuenta"),
    ("clave_del_plan_actual",  "clave_del_plan_actual"),
    ("descripcion_plan",       "planActual"),
    ("marca_actual",           "marca"),
    ("modelo_actual",          "modelo"),
    ("lista",                  "tipolista"),
    ("plazo_actual",           "plazo"),
    ("fecha_fin_adendum",      "fechaAdendum"),
    ("meses_por_vencer_vencido", "MesesVencer"),
    ("plan_ideal",             "planIdeal"),
    ("adendum",                "adendum"),
    ("tipo_de_pago",           "SegmentoPERFIL"),
    ("costo_de_renta",         "SegmentoRENTA"),
    ("ultimo_tramite",         "SegmentoEQUIPO"),
    ("fecha_de_alta",          "fechaAlta"),
    ("PLANES",                 "PerfilVENTA"),
    (None,                     "DDBB"),           # vacío
    (None,                     "NombreArchivo"),  # nombre del archivo
    ("Estado",                 "Estado"),
    ("Municipio",              "Municipio"),
    ("fechaquincena",          "FechaQuincena"),
    ("SegmentoEMPRESA",        "SegmentoEMPRESA"),
    ("SegmentoCANAL",          "SegmentoCANAL"),
    ("SegmentoLISTA",          "SegmentoLISTA"),
    ("SegmentoVENCE",          "SegmentoVENCE"),
    ("plan_inmediato_superior","SegmentoPlanHomologado"),
    ("diasTermino",            "diasTermino"),
    ("modalidad",              "modalidad"),
    ("SegmentoRepetido",       "Conteo"),
    ("fecha_cambio_plan",      "FechaCambioPlan"),
    ("gb_incluidos",           "GbIncluidos"),
]

N = len(df)
out = {}

for col_xlsx, col_csv in COLUMNAS:
    if col_xlsx is None:
        if col_csv == "NombreArchivo":
            out[col_csv] = [nombre_archivo] * N
        elif col_csv == "DDBB":
            out[col_csv] = None  # se calcula después de leer fechaquincena
        else:
            out[col_csv] = [""] * N
    elif col_xlsx in df.columns:
        out[col_csv] = df[col_xlsx].tolist()
    else:
        print(f"Aviso: columna '{col_xlsx}' no encontrada en el Excel — se deja vacía.")
        out[col_csv] = [""] * N

resultado = pd.DataFrame(out)

# ─────────────────────────────────────────────────────────────────────────────
# Calcular DDBB = PREFIJO-YYMM-NQ  según fechaquincena
# ─────────────────────────────────────────────────────────────────────────────
def calcular_ddbb(fecha_str):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            f = datetime.strptime(str(fecha_str).strip(), fmt)
            yymm = f.strftime("%y%m")           # ej. 2606
            nq = "1Q" if f.day <= 15 else "2Q"
            return f"{prefijo}-{yymm}-{nq}"
        except ValueError:
            pass
    return ""

resultado["DDBB"] = resultado["FechaQuincena"].apply(calcular_ddbb)

resultado["MesesVencer"] = resultado["MesesVencer"].apply(
    lambda x: "" if str(x).strip().lower() == "(null)" else x
)

# ─────────────────────────────────────────────────────────────────────────────
# Convertir columnas de fecha a AAAA-MM-DD
# ─────────────────────────────────────────────────────────────────────────────
COLS_FECHA = ["fechaAdendum", "fechaAlta", "FechaQuincena", "FechaCambioPlan"]

def normalizar_fecha(s):
    if not str(s).strip():
        return ""
    for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S",
                "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",
                "%d/%m/%Y", "%Y-%m-%d", "%m/%d/%Y", "%d-%m-%Y",
                "%d/%m/%y", "%m/%d/%y", "%Y/%m/%d"):
        try:
            return datetime.strptime(str(s).strip(), fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return str(s).strip()

for col in COLS_FECHA:
    if col in resultado.columns:
        resultado[col] = resultado[col].apply(normalizar_fecha)

# ─────────────────────────────────────────────────────────────────────────────
# Exportar CSV a carpeta fija de entradas
# ─────────────────────────────────────────────────────────────────────────────
CARPETA_SALIDA = (
    r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV"
    r"\historicoLlamadas\entradas"
)
os.makedirs(CARPETA_SALIDA, exist_ok=True)
out_path = os.path.join(CARPETA_SALIDA, nombre_archivo + ".csv")

# Normalizar los textos antes de exportar.
# Ejemplos: "José Muñoz" -> "Jose Munoz", "Müller®" -> "Muller".
def limpiar_texto(valor):
    if not isinstance(valor, str):
        return valor

    texto_normalizado = unicodedata.normalize("NFKD", valor)
    return texto_normalizado.encode("ascii", "ignore").decode("ascii")


resultado = resultado.map(limpiar_texto)

# UTF-8 con BOM permite que Excel reconozca correctamente acentos y caracteres
# especiales. Se usa coma para mantener compatibilidad con ConcentrarEntradas.py.
resultado.to_csv(
    out_path,
    index=False,
    sep=",",
    encoding="utf-8-sig",
    lineterminator="\n",
)

print(f"CSV generado : {out_path}")
print(f"Filas        : {N}")
