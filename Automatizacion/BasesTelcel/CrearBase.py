import pandas as pd
import re
import os
import tkinter as tk
from tkinter import filedialog, simpledialog, messagebox
from datetime import datetime, date

# ─────────────────────────────────────────────────────────────────────────────
# GUI: pedir archivo y fecha de quincena
# ─────────────────────────────────────────────────────────────────────────────
root = tk.Tk()
root.withdraw()

csv_path = filedialog.askopenfilename(
    title="Selecciona el archivo CSV de entradas",
    filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
)
if not csv_path:
    raise SystemExit("No se seleccionó archivo.")

quincena_str = simpledialog.askstring(
    "Fecha de quincena",
    "Fecha de inicio de quincena (AAAA-MM-DD):",
    parent=root,
)
if not quincena_str:
    raise SystemExit("No se ingresó fecha de quincena.")

try:
    fecha_quincena = datetime.strptime(quincena_str.strip(), "%Y-%m-%d").date()
except ValueError:
    messagebox.showerror("Error", "Formato inválido. Usa AAAA-MM-DD.")
    raise SystemExit("Formato de fecha inválido.")

root.destroy()

# ─────────────────────────────────────────────────────────────────────────────
# Cargar CSV
# ─────────────────────────────────────────────────────────────────────────────
df = pd.read_csv(csv_path, sep=";", encoding="latin1", dtype=str).fillna("")

HOY = date.today()
N = len(df)

# ─────────────────────────────────────────────────────────────────────────────
# Funciones auxiliares
# ─────────────────────────────────────────────────────────────────────────────
def limpiar_nombre(s):
    s = re.sub(r'[",#$%&;*]', "", str(s))
    return s.replace("?", "N")


def to_date_str(s):
    if not str(s).strip():
        return ""
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%m/%d/%Y", "%d-%m-%Y",
                "%d/%m/%y", "%m/%d/%y", "%Y/%m/%d"):
        try:
            return datetime.strptime(str(s).strip(), fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return str(s).strip()


def to_date(s):
    ds = to_date_str(s)
    if not ds:
        return None
    try:
        return datetime.strptime(ds, "%Y-%m-%d").date()
    except ValueError:
        return None


def tiempo_transcurrido(s):
    """Devuelve p.ej. '3.1anios', '9.2meses', '7sem' respecto a HOY."""
    f = to_date(s)
    if f is None:
        return ""
    days = (HOY - f).days
    if days < 0:
        return ""
    if days >= 365:
        return f"{days / 365.25:.1f}anios"
    if days >= 30:
        return f"{days / 30.44:.1f}meses"
    return f"{round(days / 7)}sem"


def build_modalidad(row):
    gb = str(row.get("gb_incluidos", "")).strip()
    elapsed = tiempo_transcurrido(row.get("fecha_cambio_plan", ""))
    return f"{gb}_UltimoCambio. {elapsed}"


def seg_lista(v):
    v = str(v).strip().upper()
    if v == "NEGRA":
        return "NEGRA"
    if v in ("BLANCA", "GRIS"):
        return "BLANCAGRIS"
    return "ERROR"


def seg_vence(v):
    if str(v).strip() == "":
        return ""
    try:
        n = int(float(v))
    except (ValueError, TypeError):
        return ""
    if   n < -105: return "08AN"
    elif n < -90:  return "07AN4"
    elif n < -60:  return "06AN3"
    elif n < -30:  return "05AN2"
    elif n < 0:    return "04AN1"
    elif n <= 30:  return "01VR1"
    elif n <= 60:  return "02VR2"
    elif n <= 90:  return "03VR3"
    elif n <= 120: return "08VE1"
    elif n <= 150: return "09VE2"
    elif n <= 180: return "10VE3"
    elif n <= 365: return "11VE4"
    elif n <= 3652: return "12VE5"
    elif n <= 3653: return "13VE6"
    elif n <= 3654: return "14VE7"
    elif n <= 3655: return "15VE8"
    else:           return "16VE9"


def seg_canal(v):
    try:
        n = float(str(v).replace(",", "").replace("$", ""))
    except (ValueError, TypeError):
        return "ERROR"
    if   n < 299:  return "1. TL 1"
    elif n < 369:  return "2. TL2"
    elif n < 549:  return "3. TL 3-4"
    elif n < 1099: return "4. TL 5-9"
    else:           return "5. TL 12-VIP"


EMPRESA_KEYWORDS = [
    " SA DE", "DE CV", " SC", "GRUPO", "FISCAL", "PERITO", "RADIOGRAFIA",
    "NOTISEG", "ARTE ", "R.L DE C.V", "TOPOGRA", "CARROC", "TECNOLOGIA",
    "DISTRIBUIDO", "CIENCE", "CREATIVI", "VIAJE", "PRODUCT", "SERVICI",
    "CONSORC", "SISTEMA", "TRANSPOR", "REGISTRO", "FARMACI", "PROMOCION",
    "ASISTENC", "METROP", "SECUNDA", "CONTENIDO", "LOGOS", "CREATIVA",
    "CONSSOFNH", "ESCUELA", "HUMAN", "GLOBAL", "JURIDIC", "IMPORTAD",
    "INSTITUTO", "SERVICE", "ASOCIADO", "ADMINISTRATIVO", "S. A",
    "S A DE", "INTERNET", "PAISAJE", "INMOBI", "COMERCIALIZADOR",
    "CONSTRU", "SYSTEM", "C.V.", "INDUSTRIA", "ASESOR", "NOTARIA",
    "INGENIE", "S.C", "CONSTRUCT", "MANAGEMENT", "TRENE", "S.A ",
    "S.A.", "CENTRO", "SOLUCION", "MEXIC", "CONSULT", "S DE RL",
]


def es_empresa(nombre):
    up = str(nombre).upper()
    for kw in EMPRESA_KEYWORDS:
        if kw.upper() in up:
            return "EMPRESA"
    return "PERSONA"


def planes(desc):
    d = str(desc).upper()
    if "LIBRE" in d or "ULTRA" in d:
        return "LIBRE"
    return "ANTERIOR"


def safe_round_div(numerador, denominador):
    try:
        return int(round(numerador / denominador))
    except (TypeError, ZeroDivisionError):
        return ""


# ─────────────────────────────────────────────────────────────────────────────
# LADA → Estado / Municipio
# ─────────────────────────────────────────────────────────────────────────────
LADA_MAP = {
    # 2 dígitos (grandes ciudades)
    "55": ("Ciudad de México",   "Ciudad de México"),
    "56": ("Estado de México",   "Naucalpan / Tlalnepantla"),
    "33": ("Jalisco",            "Guadalajara"),
    "81": ("Nuevo León",         "Monterrey"),
    # Aguascalientes
    "449": ("Aguascalientes",    "Aguascalientes"),
    "465": ("Aguascalientes",    "Rincón de Romos"),
    # Baja California
    "664": ("Baja California",   "Tijuana"),
    "686": ("Baja California",   "Mexicali"),
    "646": ("Baja California",   "Ensenada"),
    "665": ("Baja California",   "Tecate"),
    # Baja California Sur
    "612": ("Baja California Sur", "La Paz"),
    "624": ("Baja California Sur", "Los Cabos"),
    # Campeche
    "981": ("Campeche",          "Campeche"),
    "938": ("Campeche",          "Ciudad del Carmen"),
    # Chiapas
    "961": ("Chiapas",           "Tuxtla Gutiérrez"),
    "967": ("Chiapas",           "San Cristóbal de las Casas"),
    "962": ("Chiapas",           "Tapachula"),
    "916": ("Chiapas",           "Palenque"),
    # Chihuahua
    "614": ("Chihuahua",         "Chihuahua"),
    "656": ("Chihuahua",         "Ciudad Juárez"),
    "625": ("Chihuahua",         "Delicias"),
    "627": ("Chihuahua",         "Cuauhtémoc"),
    "649": ("Chihuahua",         "Hidalgo del Parral"),
    # Coahuila
    "844": ("Coahuila",          "Saltillo"),
    "871": ("Coahuila",          "Torreón"),
    "861": ("Coahuila",          "Monclova"),
    "878": ("Coahuila",          "Piedras Negras"),
    "862": ("Coahuila",          "Acuña"),
    # Colima
    "312": ("Colima",            "Colima"),
    "314": ("Colima",            "Manzanillo"),
    # Durango
    "618": ("Durango",           "Durango"),
    "674": ("Durango",           "Gómez Palacio"),
    # Estado de México
    "722": ("Estado de México",  "Toluca"),
    "728": ("Estado de México",  "Atlacomulco"),
    "591": ("Estado de México",  "Cuautitlán Izcalli"),
    "593": ("Estado de México",  "Ecatepec"),
    "595": ("Estado de México",  "Texcoco"),
    "596": ("Estado de México",  "Chalco"),
    "597": ("Estado de México",  "Amecameca"),
    "588": ("Estado de México",  "Tultitlán"),
    # Guanajuato
    "477": ("Guanajuato",        "León"),
    "462": ("Guanajuato",        "Irapuato"),
    "461": ("Guanajuato",        "Celaya"),
    "473": ("Guanajuato",        "Guanajuato"),
    "418": ("Guanajuato",        "San Miguel de Allende"),
    "417": ("Guanajuato",        "Salamanca"),
    "429": ("Guanajuato",        "Silao"),
    # Guerrero
    "744": ("Guerrero",          "Acapulco"),
    "747": ("Guerrero",          "Chilpancingo"),
    "732": ("Guerrero",          "Iguala"),
    "753": ("Guerrero",          "Zihuatanejo"),
    # Hidalgo
    "771": ("Hidalgo",           "Pachuca"),
    "772": ("Hidalgo",           "Tulancingo"),
    "773": ("Hidalgo",           "Tizayuca"),
    "775": ("Hidalgo",           "Tula"),
    "776": ("Hidalgo",           "Ixmiquilpan"),
    # Jalisco (adicionales)
    "322": ("Jalisco",           "Puerto Vallarta"),
    "341": ("Jalisco",           "Ocotlán"),
    "374": ("Jalisco",           "Tepatitlán"),
    "357": ("Jalisco",           "Autlán"),
    # Michoacán
    "443": ("Michoacán",         "Morelia"),
    "452": ("Michoacán",         "Uruapan"),
    "434": ("Michoacán",         "Zamora"),
    "354": ("Michoacán",         "La Piedad"),
    "455": ("Michoacán",         "Zitácuaro"),
    # Morelos
    "777": ("Morelos",           "Cuernavaca"),
    "734": ("Morelos",           "Cuautla"),
    # Nayarit
    "311": ("Nayarit",           "Tepic"),
    "323": ("Nayarit",           "Compostela"),
    # Nuevo León (adicionales)
    "826": ("Nuevo León",        "Linares"),
    "821": ("Nuevo León",        "Cadereyta"),
    # Oaxaca
    "951": ("Oaxaca",            "Oaxaca"),
    "971": ("Oaxaca",            "Tehuantepec"),
    "972": ("Oaxaca",            "Salina Cruz"),
    "953": ("Oaxaca",            "Huajuapan de León"),
    # Puebla
    "222": ("Puebla",            "Puebla"),
    "224": ("Puebla",            "Tehuacán"),
    "227": ("Puebla",            "San Martín Texmelucan"),
    "238": ("Puebla",            "Teziutlán"),
    "243": ("Puebla",            "Izúcar de Matamoros"),
    # Querétaro
    "442": ("Querétaro",         "Querétaro"),
    "441": ("Querétaro",         "San Juan del Río"),
    # Quintana Roo
    "998": ("Quintana Roo",      "Cancún"),
    "984": ("Quintana Roo",      "Playa del Carmen"),
    "983": ("Quintana Roo",      "Chetumal"),
    "987": ("Quintana Roo",      "Cozumel"),
    # San Luis Potosí
    "444": ("San Luis Potosí",   "San Luis Potosí"),
    "481": ("San Luis Potosí",   "Matehuala"),
    "483": ("San Luis Potosí",   "Ciudad Valles"),
    # Sinaloa
    "667": ("Sinaloa",           "Culiacán"),
    "668": ("Sinaloa",           "Los Mochis"),
    "669": ("Sinaloa",           "Mazatlán"),
    "673": ("Sinaloa",           "Guamúchil"),
    # Sonora
    "662": ("Sonora",            "Hermosillo"),
    "644": ("Sonora",            "Ciudad Obregón"),
    "631": ("Sonora",            "Nogales"),
    "641": ("Sonora",            "Guaymas"),
    "642": ("Sonora",            "Navojoa"),
    # Tabasco
    "993": ("Tabasco",           "Villahermosa"),
    "932": ("Tabasco",           "Cárdenas"),
    "917": ("Tabasco",           "Comalcalco"),
    # Tamaulipas
    "834": ("Tamaulipas",        "Ciudad Victoria"),
    "833": ("Tamaulipas",        "Tampico"),
    "867": ("Tamaulipas",        "Nuevo Laredo"),
    "868": ("Tamaulipas",        "Reynosa"),
    "899": ("Tamaulipas",        "Matamoros"),
    "869": ("Tamaulipas",        "Río Bravo"),
    # Tlaxcala
    "246": ("Tlaxcala",          "Tlaxcala"),
    "241": ("Tlaxcala",          "Apizaco"),
    # Veracruz
    "228": ("Veracruz",          "Xalapa"),
    "229": ("Veracruz",          "Veracruz"),
    "272": ("Veracruz",          "Córdoba"),
    "271": ("Veracruz",          "Orizaba"),
    "782": ("Veracruz",          "Poza Rica"),
    "783": ("Veracruz",          "Tuxpan"),
    "294": ("Veracruz",          "Coatzacoalcos"),
    "231": ("Veracruz",          "Martínez de la Torre"),
    # Yucatán
    "999": ("Yucatán",           "Mérida"),
    "988": ("Yucatán",           "Valladolid"),
    "997": ("Yucatán",           "Ticul"),
    # Zacatecas
    "492": ("Zacatecas",         "Zacatecas"),
    "493": ("Zacatecas",         "Fresnillo"),
}


def get_estado_municipio(linea):
    digits = re.sub(r"\D", "", str(linea))
    if digits.startswith("52") and len(digits) > 10:
        digits = digits[2:]
    if len(digits) >= 2 and digits[:2] in LADA_MAP:
        return LADA_MAP[digits[:2]]
    if len(digits) >= 3 and digits[:3] in LADA_MAP:
        return LADA_MAP[digits[:3]]
    return ("", "")


# ─────────────────────────────────────────────────────────────────────────────
# Cargar archivos auxiliares
# ─────────────────────────────────────────────────────────────────────────────
LISTAS_NEGRAS_PATH = (
    r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV"
    r"\historicoLlamadas\Escritorio\listas negras.csv"
)
CONTEO_PATH = (
    r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\conteo.csv"
)

listas_negras_set = set()
try:
    df_ln = pd.read_csv(LISTAS_NEGRAS_PATH, encoding="latin1", dtype=str, header=0)
    listas_negras_set = set(df_ln.iloc[:, 0].dropna().str.strip())
except Exception as e:
    print(f"Aviso: No se cargó listas negras.csv — {e}")

conteo_dict = {}
try:
    df_conteo = pd.read_csv(CONTEO_PATH, encoding="latin1", dtype=str, header=0)
    conteo_dict = dict(
        zip(df_conteo.iloc[:, 0].str.strip(), df_conteo.iloc[:, 1])
    )
except Exception as e:
    print(f"Aviso: No se cargó conteo.csv — {e}")

# ─────────────────────────────────────────────────────────────────────────────
# Pre-cómputos reutilizados
# ─────────────────────────────────────────────────────────────────────────────
fecha_cambio_plan_dates = df["fecha_cambio_plan"].apply(to_date)
fecha_fin_adendum_dates = df["fecha_fin_adendum"].apply(to_date)
fecha_de_alta_dates     = df["fecha_de_alta"].apply(to_date)


def edate(d, months):
    """Equivalente a EDATE de Excel: suma N meses a una fecha."""
    import calendar
    month = d.month - 1 + months
    year  = d.year + month // 12
    month = month % 12 + 1
    day   = min(d.day, calendar.monthrange(year, month)[1])
    return d.replace(year=year, month=month, day=day)


# diasTermino = fechaquincena − IF(adendum="L", EDATE(fecha_de_alta,6), fecha_fin_adendum)
dias_termino_vals = []
for i, adendum_val in enumerate(df["adendum"]):
    try:
        if str(adendum_val).strip().upper() == "L":
            alta = fecha_de_alta_dates.iloc[i]
            ref  = edate(alta, 6) if alta is not None else None
        else:
            ref = fecha_fin_adendum_dates.iloc[i]
        dias_termino_vals.append(
            (fecha_quincena - ref).days if ref is not None else ""
        )
    except Exception:
        dias_termino_vals.append("")

# Geo
geo = df["linea"].apply(get_estado_municipio)

# Mes Transcurrido: días desde fecha_cambio_plan hasta 2026-04-16, en meses (redondeado)
REF_MES = date(2026, 4, 16)
mes_transcurrido_vals = [
    safe_round_div((REF_MES - f).days, 30) if f is not None else ""
    for f in fecha_cambio_plan_dates
]

# Semana: días desde fecha_cambio_plan hasta HOY, en semanas (redondeado)
semana_vals = [
    safe_round_div((HOY - f).days, 7) if f is not None else ""
    for f in fecha_cambio_plan_dates
]

# ─────────────────────────────────────────────────────────────────────────────
# Ensamblar DataFrame de salida (42 columnas en orden)
# ─────────────────────────────────────────────────────────────────────────────
out = pd.DataFrame(
    {
        # 1
        "nombre":                   df["nombre"].apply(limpiar_nombre),
        # 2
        "linea":                    df["linea"],
        # 3
        "cuenta":                   df["cuenta"],
        # 4
        "descripcion_plan":         df["descripcion_plan"],
        # 5
        "fecha_fin_adendum":        df["fecha_fin_adendum"].apply(to_date_str),
        # 6
        "fecha_de_alta":            df["fecha_de_alta"].apply(to_date_str),
        # 7
        "plan_ideal":               df["plan_ideal"],
        # 8
        "marca_actual":             df["marca_actual"],
        # 9
        "modelo_actual":            df["modelo_actual"],
        # 10
        "adendum":                  df["adendum"],
        # 11  gb_incluidos_"UltimoCambio. "<tiempo transcurrido>
        "modalidad":                df.apply(build_modalidad, axis=1),
        # 12
        "lista":                    df["lista"],
        # 13
        "clave_bd":                 [""] * N,
        # 14
        "costo_de_renta":           df["costo_de_renta"],
        # 15
        "SegmentoLISTA":            df["lista"].apply(seg_lista),
        # 16  — depende de diasTermino (col 28 / AB en Excel)
        "SegmentoVENCE":            [seg_vence(v) for v in dias_termino_vals],
        # 17  — depende de costo_de_renta (col 14 / N en Excel)
        "SegmentoCANAL":            df["costo_de_renta"].apply(seg_canal),
        # 18
        "plan_inmediato_superior":  df["plan_inmediato_superior"],
        # 19
        "ultimo_tramite":           df["ultimo_tramite"],
        # 20
        "tipo_de_pago":             df["tipo_de_pago"].str.replace("?", "E", regex=False),
        # 21
        "fecha_cambio_plan":        df["fecha_cambio_plan"].apply(to_date_str),
        # 22
        "Estado":                   [g[0] for g in geo],
        # 23
        "Municipio":                [g[1] for g in geo],
        # 24
        "SegmentoEMPRESA":          df["nombre"].apply(es_empresa),
        # 25  busca linea en col A de listas negras.csv
        "listaNegra":               [
                                        1 if str(x).strip() in listas_negras_set else 0
                                        for x in df["linea"]
                                    ],
        # 26
        "clave_del_plan_actual":    df["clave_del_plan_actual"],
        # 27  cruza linea con Telefono de conteo.csv, trae col B
        "SegmentoRepetido":         [
                                        conteo_dict.get(str(x).strip(), "")
                                        for x in df["linea"]
                                    ],
        # 28  días entre fecha_fin_adendum y fecha_quincena
        "diasTermino":              dias_termino_vals,
        # 29-31
        "VENTA":                    [""] * N,
        "MES":                      [""] * N,
        "AÑO":                      [""] * N,
        # 32
        "meses_por_vencer_vencido": df["meses_por_vencer_vencido"],
        # 33
        "plazo_actual":             df["plazo_actual"],
        # 34
        "indicador_pospago":        df["indicador_pospago"],
        # 35  ROUND(((2026-04-16 − fecha_cambio_plan) / 30), 0)
        "Mes Transcurrido":         mes_transcurrido_vals,
        # 36  si descripcion_plan contiene LIBRE o ULTRA → LIBRE, si no ANTERIOR
        "PLANES":                   df["descripcion_plan"].apply(planes),
        # 37  ROUND(((HOY − fecha_cambio_plan) / 7), 0)
        "semana":                   semana_vals,
        # 38
        "Periodo":                  [""] * N,
        # 39
        "tipo_suscripcion":         df["tipo_suscripcion"],
        # 40
        "gb_incluidos":             df["gb_incluidos"],
        # 41
        "SEM":                      [""] * N,
        # 42  fecha de inicio de quincena capturada al inicio
        "fechaquincena":            [fecha_quincena.strftime("%Y-%m-%d")] * N,
    }
)

# ─────────────────────────────────────────────────────────────────────────────
# Exportar a Excel con el mismo nombre del CSV
# ─────────────────────────────────────────────────────────────────────────────
base_name = os.path.splitext(os.path.basename(csv_path))[0]
out_dir   = os.path.dirname(csv_path)
out_path  = os.path.join(out_dir, base_name + ".xlsx")

with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
    out.to_excel(writer, index=False, sheet_name="BASE")

print(f"\nArchivo exportado: {out_path}")
print(f"Filas procesadas : {N}")
print(f"Fecha quincena   : {fecha_quincena}")
