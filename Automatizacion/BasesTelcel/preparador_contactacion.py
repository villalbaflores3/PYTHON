#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Preparador de Base de Contactacion - CELEX
Transforma CSV de Adendum (sep=;) a Excel con 42 columnas segmentadas.

Ejecucion: python preparador_contactacion.py
"""

import os
import re
import pandas as pd
from datetime import date, datetime
import tkinter as tk
from tkinter import filedialog, simpledialog, messagebox

# ─── Rutas externas ──────────────────────────────────────────────────────────
BASE = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV"
RUTA_LISTAS_NEGRAS = os.path.join(BASE, "historicoLlamadas", "Escritorio", "listas negras.csv")
RUTA_CONTEO        = os.path.join(BASE, "conteo.csv")

# ─── LADA → (Estado, Municipio) ──────────────────────────────────────────────
# 2 dígitos: CDMX(55,56), GDL(33), MTY(81). Resto 3 dígitos.
LADA_MAP = {
    "55": ("Ciudad de México",   "Ciudad de México"),
    "56": ("Ciudad de México",   "Ciudad de México"),
    "33": ("Jalisco",            "Guadalajara"),
    "81": ("Nuevo León",         "Monterrey"),
    # Aguascalientes
    "449": ("Aguascalientes",    "Aguascalientes"),
    "495": ("Aguascalientes",    "Calvillo"),
    # Baja California
    "664": ("Baja California",   "Tijuana"),
    "665": ("Baja California",   "Tecate"),
    "686": ("Baja California",   "Mexicali"),
    "646": ("Baja California",   "Ensenada"),
    "661": ("Baja California",   "Playas de Rosarito"),
    # Baja California Sur
    "612": ("Baja California Sur","La Paz"),
    "624": ("Baja California Sur","Los Cabos"),
    "613": ("Baja California Sur","Loreto"),
    # Campeche
    "981": ("Campeche",          "Campeche"),
    "982": ("Campeche",          "Ciudad del Carmen"),
    # Chiapas
    "961": ("Chiapas",           "Tuxtla Gutiérrez"),
    "967": ("Chiapas",           "San Cristóbal de las Casas"),
    "962": ("Chiapas",           "Tapachula"),
    "919": ("Chiapas",           "Palenque"),
    # Chihuahua
    "614": ("Chihuahua",         "Chihuahua"),
    "656": ("Chihuahua",         "Ciudad Juárez"),
    "625": ("Chihuahua",         "Delicias"),
    "627": ("Chihuahua",         "Cuauhtémoc"),
    "635": ("Chihuahua",         "Nuevo Casas Grandes"),
    "649": ("Chihuahua",         "Hidalgo del Parral"),
    # Coahuila
    "844": ("Coahuila",          "Saltillo"),
    "871": ("Coahuila",          "Torreón"),
    "861": ("Coahuila",          "Monclova"),
    "878": ("Coahuila",          "Piedras Negras"),
    "862": ("Coahuila",          "Nueva Rosita"),
    "864": ("Coahuila",          "Acuña"),
    # Colima
    "312": ("Colima",            "Colima"),
    "314": ("Colima",            "Manzanillo"),
    # Durango
    "618": ("Durango",           "Durango"),
    "674": ("Durango",           "Gómez Palacio"),
    # Guanajuato
    "477": ("Guanajuato",        "León"),
    "462": ("Guanajuato",        "Irapuato"),
    "461": ("Guanajuato",        "Celaya"),
    "473": ("Guanajuato",        "Guanajuato"),
    "415": ("Guanajuato",        "San Miguel de Allende"),
    "418": ("Guanajuato",        "Dolores Hidalgo"),
    # Guerrero
    "744": ("Guerrero",          "Acapulco"),
    "747": ("Guerrero",          "Iguala"),
    "733": ("Guerrero",          "Zihuatanejo"),
    "736": ("Guerrero",          "Chilpancingo"),
    "741": ("Guerrero",          "Chilapa de Álvarez"),
    # Hidalgo
    "771": ("Hidalgo",           "Pachuca"),
    "775": ("Hidalgo",           "Tulancingo"),
    "772": ("Hidalgo",           "Tula de Allende"),
    # Jalisco (otros)
    "378": ("Jalisco",           "Tepatitlán"),
    "392": ("Jalisco",           "Tequila"),
    "341": ("Jalisco",           "Arandas"),
    "387": ("Jalisco",           "Ameca"),
    "321": ("Jalisco",           "Puerto Vallarta"),
    "317": ("Jalisco",           "Autlán"),
    "393": ("Jalisco",           "Ocotlán"),
    # Estado de México
    "722": ("Estado de México",  "Toluca"),
    "726": ("Estado de México",  "Tejupilco"),
    "728": ("Estado de México",  "Ixtapan de la Sal"),
    "721": ("Estado de México",  "Texcoco"),
    "588": ("Estado de México",  "Chalco"),
    "591": ("Estado de México",  "Cuautitlán Izcalli"),
    # Michoacán
    "443": ("Michoacán",         "Morelia"),
    "452": ("Michoacán",         "Uruapan"),
    "434": ("Michoacán",         "Zamora"),
    "353": ("Michoacán",         "Sahuayo"),
    "351": ("Michoacán",         "Jiquilpan"),
    # Morelos
    "777": ("Morelos",           "Cuernavaca"),
    "734": ("Morelos",           "Cuautla"),
    "751": ("Morelos",           "Jojutla"),
    # Nayarit
    "311": ("Nayarit",           "Tepic"),
    "319": ("Nayarit",           "San Blas"),
    # Nuevo León (otros)
    "821": ("Nuevo León",        "Cadereyta Jiménez"),
    "826": ("Nuevo León",        "Linares"),
    "829": ("Nuevo León",        "Montemorelos"),
    # Oaxaca
    "951": ("Oaxaca",            "Oaxaca"),
    "953": ("Oaxaca",            "Huajuapan de León"),
    "971": ("Oaxaca",            "Juchitán de Zaragoza"),
    "922": ("Oaxaca",            "Salina Cruz"),
    # Puebla
    "222": ("Puebla",            "Puebla"),
    "243": ("Puebla",            "Atlixco"),
    "244": ("Puebla",            "Tehuacán"),
    "238": ("Puebla",            "Teziutlán"),
    "232": ("Puebla",            "Izúcar de Matamoros"),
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
    "482": ("San Luis Potosí",   "Matehuala"),
    "489": ("San Luis Potosí",   "Rioverde"),
    "437": ("San Luis Potosí",   "Ciudad Valles"),
    # Sinaloa
    "667": ("Sinaloa",           "Culiacán"),
    "669": ("Sinaloa",           "Mazatlán"),
    "668": ("Sinaloa",           "Los Mochis"),
    "673": ("Sinaloa",           "Guamúchil"),
    "696": ("Sinaloa",           "Escuinapa"),
    # Sonora
    "662": ("Sonora",            "Hermosillo"),
    "644": ("Sonora",            "Ciudad Obregón"),
    "631": ("Sonora",            "Nogales"),
    "641": ("Sonora",            "Guaymas"),
    "653": ("Sonora",            "San Luis Río Colorado"),
    "637": ("Sonora",            "Caborca"),
    # Tabasco
    "993": ("Tabasco",           "Villahermosa"),
    "932": ("Tabasco",           "Cárdenas"),
    "917": ("Tabasco",           "Comalcalco"),
    # Tamaulipas
    "834": ("Tamaulipas",        "Ciudad Victoria"),
    "868": ("Tamaulipas",        "Nuevo Laredo"),
    "867": ("Tamaulipas",        "Reynosa"),
    "833": ("Tamaulipas",        "Tampico"),
    "899": ("Tamaulipas",        "Matamoros"),
    "869": ("Tamaulipas",        "Río Bravo"),
    # Tlaxcala
    "246": ("Tlaxcala",          "Tlaxcala"),
    "241": ("Tlaxcala",          "Apizaco"),
    # Veracruz
    "229": ("Veracruz",          "Veracruz"),
    "228": ("Veracruz",          "Xalapa"),
    "271": ("Veracruz",          "Córdoba"),
    "272": ("Veracruz",          "Orizaba"),
    "282": ("Veracruz",          "Coatzacoalcos"),
    "923": ("Veracruz",          "Acayucan"),
    "296": ("Veracruz",          "Poza Rica"),
    # Yucatán
    "999": ("Yucatán",           "Mérida"),
    "997": ("Yucatán",           "Valladolid"),
    "986": ("Yucatán",           "Progreso"),
    # Zacatecas
    "492": ("Zacatecas",         "Zacatecas"),
    "498": ("Zacatecas",         "Fresnillo"),
    "493": ("Zacatecas",         "Guadalupe"),
}

# ─── Palabras clave para detectar empresa ────────────────────────────────────
KEYWORDS_EMPRESA = [
    "SA DE CV", "S.A. DE C.V", "S DE RL", "S.C.", "S.A.", "S. A.", "S.A ",
    "C.V.", " SC ", "GRUPO", "FISCAL", "PERITO", "RADIOGRAFIA", "NOTISEG",
    "TOPOGRA", "CARROC", "TECNOLOGIA", "DISTRIBUIDO", "CIENCE", "CREATIVI",
    "VIAJE", "PRODUCT", "SERVICI", "CONSORC", "SISTEMA", "TRANSPOR",
    "REGISTRO", "FARMACI", "PROMOCION", "ASISTENC", "METROP", "SECUNDA",
    "CONTENIDO", "LOGOS", "CONSSOFNH", "ESCUELA", "HUMAN", "GLOBAL",
    "JURIDIC", "IMPORTAD", "INSTITUTO", "SERVICE", "ASOCIADO",
    "ADMINISTRATIVO", "INTERNET", "PAISAJE", "INMOBI", "COMERCIALIZADOR",
    "CONSTRU", "SYSTEM", "INDUSTRIA", "ASESOR", "NOTARIA", "INGENIE",
    "CONSTRUCT", "MANAGEMENT", "SOLUCION", "MEXI", "CONSUL", "TRENE",
    "CENTRO", "CREATIVA", "ARTE ", "PAISAJE",
]

_RE_LIMPIAR = re.compile(r'[",#$%&;*]')


# ─── Funciones auxiliares ────────────────────────────────────────────────────

def get_estado_municipio(linea):
    """Extrae (Estado, Municipio) del número de 10 dígitos por LADA."""
    num = re.sub(r'\D', '', str(linea))
    if num.startswith("52") and len(num) > 10:
        num = num[2:]
    num = num[:10]
    for length in (2, 3):
        prefix = num[:length]
        if prefix in LADA_MAP:
            return LADA_MAP[prefix]
    return ("Desconocido", "Desconocido")


def limpiar_nombre(v):
    if pd.isna(v):
        return ""
    return _RE_LIMPIAR.sub('', str(v)).replace('?', 'N').strip()


def fmt_fecha(v):
    if pd.isna(v):
        return ""
    try:
        return pd.Timestamp(v).strftime("%Y-%m-%d")
    except Exception:
        return str(v)


def tiempo_transcurrido(v, hoy):
    """Devuelve string legible: '3.1anios', '9.2meses', '7sem'."""
    if pd.isna(v):
        return ""
    try:
        dias = (hoy - pd.Timestamp(v).date()).days
    except Exception:
        return ""
    if dias < 0:
        dias = 0
    if dias >= 365:
        return f"{round(dias/365, 1)}anios"
    if dias >= 30:
        return f"{round(dias/30, 1)}meses"
    return f"{int(round(dias/7))}sem"


def segmento_lista(v):
    u = str(v).strip().upper()
    if u == "NEGRA":
        return "NEGRA"
    if u in ("BLANCA", "GRIS"):
        return "BLANCAGRIS"
    return "ERROR"


def segmento_vence(v):
    try:
        v = float(v)
    except (ValueError, TypeError):
        return ""
    if   v < -105:  return "08AN"
    elif v < -90:   return "07AN4"
    elif v < -60:   return "06AN3"
    elif v < -30:   return "05AN2"
    elif v < 0:     return "04AN1"
    elif v <= 30:   return "01VR1"
    elif v <= 60:   return "02VR2"
    elif v <= 90:   return "03VR3"
    elif v <= 120:  return "08VE1"
    elif v <= 150:  return "09VE2"
    elif v <= 180:  return "10VE3"
    elif v <= 365:  return "11VE4"
    elif v <= 3652: return "12VE5"
    elif v <= 3653: return "13VE6"
    elif v <= 3654: return "14VE7"
    elif v <= 3655: return "15VE8"
    else:           return "16VE9"


def segmento_canal(v):
    try:
        c = float(v)
    except (ValueError, TypeError):
        return "ERROR"
    if c < 299:  return "1. TL 1"
    if c < 369:  return "2. TL2"
    if c < 549:  return "3. TL 3-4"
    if c < 1099: return "4. TL 5-9"
    return "5. TL 12-VIP"


def segmento_empresa(v):
    if pd.isna(v):
        return "PERSONA"
    upper = str(v).upper()
    return "EMPRESA" if any(kw in upper for kw in KEYWORDS_EMPRESA) else "PERSONA"


def planes(v):
    u = str(v).upper()
    return "LIBRE" if ("LIBRE" in u or "ULTRA" in u) else "ANTERIOR"


def dias_diff(ts, referencia):
    """Días entre timestamp y fecha referencia. None si nulo (para que Excel lo escriba como celda vacía)."""
    if pd.isna(ts):
        return None
    try:
        return int((referencia - pd.Timestamp(ts).date()).days)
    except Exception:
        return None


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    hoy = date.today()

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)

    # Selección de archivo
    ruta_csv = filedialog.askopenfilename(
        title="Selecciona el CSV de Adendum",
        filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
    )
    if not ruta_csv:
        messagebox.showwarning("Cancelado", "No se seleccionó archivo.")
        return

    # Fecha de quincena
    fecha_q_str = simpledialog.askstring(
        "Fecha de Quincena",
        "Fecha de inicio de quincena (aaaa-mm-dd):",
        initialvalue=hoy.strftime("%Y-%m-%d"),
        parent=root,
    )
    if not fecha_q_str:
        messagebox.showwarning("Cancelado", "No se ingresó fecha de quincena.")
        return
    try:
        fecha_quincena = datetime.strptime(fecha_q_str.strip(), "%Y-%m-%d").date()
    except ValueError:
        messagebox.showerror("Error", f"Formato de fecha inválido: {fecha_q_str}")
        return

    print(f"[INFO] Archivo: {ruta_csv}")
    print(f"[INFO] Quincena: {fecha_quincena}  |  Hoy: {hoy}")

    # ── Leer CSV ─────────────────────────────────────────────────────────────
    try:
        df = pd.read_csv(ruta_csv, sep=";", encoding="latin1", dtype=str, low_memory=False)
    except Exception as e:
        messagebox.showerror("Error al leer CSV", str(e))
        return
    df.columns = [c.strip() for c in df.columns]
    print(f"[INFO] {len(df):,} registros. Columnas: {list(df.columns)}")

    # Parsear columnas de fecha
    for fc in ("fecha_fin_adendum", "fecha_de_alta", "fecha_cambio_plan"):
        if fc in df.columns:
            df[fc] = pd.to_datetime(df[fc], errors="coerce", dayfirst=False)

    # ── Referencias externas ─────────────────────────────────────────────────
    set_negras = set()
    if os.path.exists(RUTA_LISTAS_NEGRAS):
        try:
            dn = pd.read_csv(RUTA_LISTAS_NEGRAS, dtype=str, low_memory=False)
            set_negras = set(dn.iloc[:, 0].astype(str).str.strip())
            print(f"[INFO] Listas negras: {len(set_negras):,} registros")
        except Exception as e:
            print(f"[WARN] Listas negras no cargada: {e}")
    else:
        print(f"[WARN] No encontrado: {RUTA_LISTAS_NEGRAS}")

    mapa_conteo = {}
    if os.path.exists(RUTA_CONTEO):
        try:
            dc = pd.read_csv(RUTA_CONTEO, dtype=str, low_memory=False)
            dc.columns = [c.strip() for c in dc.columns]
            tel_col = next(
                (c for c in dc.columns if re.search(r'telef|linea|telefono', c, re.I)),
                dc.columns[0],
            )
            val_col = dc.columns[1]
            mapa_conteo = dc.set_index(tel_col)[val_col].to_dict()
            print(f"[INFO] Conteo: {len(mapa_conteo):,} registros")
        except Exception as e:
            print(f"[WARN] Conteo no cargado: {e}")
    else:
        print(f"[WARN] No encontrado: {RUTA_CONTEO}")

    # ── Helper para acceder a columnas opcionales ────────────────────────────
    def col(name):
        return df[name].fillna("") if name in df.columns else pd.Series([""] * len(df), dtype=str)

    def col_ts(name):
        return df[name] if name in df.columns else pd.Series([pd.NaT] * len(df))

    # ── Series base ──────────────────────────────────────────────────────────
    linea          = col("linea")
    desc_plan      = col("descripcion_plan")
    lista          = col("lista")
    costo          = col("costo_de_renta")
    mvv            = col("meses_por_vencer_vencido")
    gb             = col("gb_incluidos")
    fecha_cambio   = col_ts("fecha_cambio_plan")
    fecha_alta_ts  = col_ts("fecha_de_alta")
    fecha_fin_ts   = col_ts("fecha_fin_adendum")

    # ── Columnas calculadas ──────────────────────────────────────────────────

    # 1: nombre limpio
    nombre_limpio = col("nombre").apply(limpiar_nombre)

    # 5, 6, 21: fechas como string
    fecha_fin_str    = fecha_fin_ts.apply(fmt_fecha)
    fecha_alta_str   = fecha_alta_ts.apply(fmt_fecha)
    fecha_cambio_str = fecha_cambio.apply(fmt_fecha)

    # 11: modalidad = gb_"_UltimoCambio. "tiempo_transcurrido(fecha_cambio)
    modalidad = (
        gb.str.strip() + "_UltimoCambio. " +
        fecha_cambio.apply(lambda v: tiempo_transcurrido(v, hoy))
    )

    # 15: SegmentoLISTA y 17: SegmentoCANAL (no dependen de diasTermino)
    seg_lista = lista.apply(segmento_lista)
    seg_canal = costo.apply(segmento_canal)

    # 20: tipo_de_pago
    tipo_pago = col("tipo_de_pago").apply(lambda v: str(v).replace("?", "E"))

    # 22-23: Estado / Municipio por LADA
    em_series  = linea.apply(get_estado_municipio)
    estado_col = em_series.apply(lambda x: x[0])
    mpio_col   = em_series.apply(lambda x: x[1])

    # 24: SegmentoEMPRESA
    seg_empresa = nombre_limpio.apply(segmento_empresa)

    # 25: listaNegra
    lista_negra = linea.apply(lambda l: 1 if str(l).strip() in set_negras else 0)

    # 27: SegmentoRepetido
    seg_repetido = linea.apply(lambda l: mapa_conteo.get(str(l).strip(), ""))

    # 28: diasTermino = fechaquincena - IF(adendum="L", EDATE(fecha_de_alta,6), fecha_fin_adendum)
    def _calc_dias_termino(row):
        if str(row["adendum_raw"]).strip().upper() == "L":
            ts = row["alta_ts"]
            if pd.isna(ts):
                return None
            try:
                base = pd.Timestamp(ts) + pd.DateOffset(months=6)
                return int((fecha_quincena - base.date()).days)
            except Exception:
                return None
        else:
            return dias_diff(row["fin_ts"], fecha_quincena)

    _tmp_dt = pd.DataFrame({
        "adendum_raw": col("adendum"),
        "alta_ts":     fecha_alta_ts,
        "fin_ts":      fecha_fin_ts,
    })
    dias_termino = _tmp_dt.apply(_calc_dias_termino, axis=1)

    # 16: SegmentoVENCE usa diasTermino (col AB en Excel)
    seg_vence = dias_termino.apply(segmento_vence)

    # Precalcular diferencias de fecha_cambio_plan para cols 35 y 37
    _dias_cambio_q = fecha_cambio.apply(lambda v: dias_diff(v, fecha_quincena))
    _dias_cambio_h = fecha_cambio.apply(lambda v: dias_diff(v, hoy))

    # 35: Mes Transcurrido = ROUND((quincena - fecha_cambio_plan) / 30, 0)
    #     Replica =ROUND((DATE(q)-U2)/30,0)  donde U=col21=fecha_cambio_plan
    mes_trans = _dias_cambio_q.apply(lambda d: round(d / 30, 0) if d is not None else None)

    # 36: PLANES
    planes_col = desc_plan.apply(planes)

    # 37: semana = ROUND((hoy - fecha_cambio_plan) / 7, 0)
    semana_col = _dias_cambio_h.apply(lambda d: round(d / 7, 0) if d is not None else None)

    empty = pd.Series([""] * len(df), dtype=str)

    # ── Ensamble de las 42 columnas ──────────────────────────────────────────
    output = pd.DataFrame({
        "nombre":                    nombre_limpio,                              # 1
        "linea":                     linea,                                      # 2
        "cuenta":                    col("cuenta"),                              # 3
        "descripcion_plan":          desc_plan,                                  # 4
        "fecha_fin_adendum":         fecha_fin_str,                              # 5
        "fecha_de_alta":             fecha_alta_str,                             # 6
        "plan_ideal":                col("plan_ideal"),                          # 7
        "marca_actual":              col("marca_actual"),                        # 8
        "modelo_actual":             col("modelo_actual"),                       # 9
        "adendum":                   col("adendum"),                             # 10
        "modalidad":                 modalidad,                                  # 11
        "lista":                     lista,                                      # 12
        "clave_bd":                  empty,                                      # 13
        "costo_de_renta":            costo,                                      # 14
        "SegmentoLISTA":             seg_lista,                                  # 15
        "SegmentoVENCE":             seg_vence,                                  # 16
        "SegmentoCANAL":             seg_canal,                                  # 17
        "plan_inmediato_superior":   col("plan_inmediato_superior"),             # 18
        "ultimo_tramite":            col("ultimo_tramite"),                      # 19
        "tipo_de_pago":              tipo_pago,                                  # 20
        "fecha_cambio_plan":         fecha_cambio_str,                           # 21
        "Estado":                    estado_col,                                 # 22
        "Municipio":                 mpio_col,                                   # 23
        "SegmentoEMPRESA":           seg_empresa,                                # 24
        "listaNegra":                lista_negra,                                # 25
        "clave_del_plan_actual":     col("clave_del_plan_actual"),               # 26
        "SegmentoRepetido":          seg_repetido,                               # 27
        "diasTermino":               dias_termino,                               # 28
        "VENTA":                     empty,                                      # 29
        "MES":                       empty,                                      # 30
        "AÑO":                       empty,                                      # 31
        "meses_por_vencer_vencido":  mvv,                                        # 32
        "plazo_actual":              col("plazo_actual"),                        # 33
        "indicador_pospago":         col("indicador_pospago"),                   # 34
        "Mes Transcurrido":          mes_trans,                                  # 35
        "PLANES":                    planes_col,                                 # 36
        "semana":                    semana_col,                                 # 37
        "Periodo":                   empty,                                      # 38
        "tipo_suscripcion":          col("tipo_suscripcion"),                    # 39
        "gb_incluidos":              gb,                                         # 40
        "SEM":                       empty,                                      # 41
        "fechaquincena":             pd.Series(                                  # 42
                                         [fecha_quincena.strftime("%Y-%m-%d")] * len(df)
                                     ),
    })

    # ── Exportar ─────────────────────────────────────────────────────────────
    nombre_base = os.path.splitext(os.path.basename(ruta_csv))[0]
    carpeta     = os.path.dirname(ruta_csv)
    ruta_excel  = os.path.join(carpeta, f"{nombre_base}.xlsx")

    print(f"[INFO] Exportando {len(output):,} registros → {ruta_excel}")
    output.to_excel(ruta_excel, index=False, engine="openpyxl")

    msg = f"Exportado exitosamente:\n{ruta_excel}\n\n{len(output):,} registros procesados."
    print(f"[OK] {msg}")
    messagebox.showinfo("Completado", msg)


if __name__ == "__main__":
    main()
