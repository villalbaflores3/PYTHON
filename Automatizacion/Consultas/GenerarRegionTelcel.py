# -*- coding: utf-8 -*-
"""
Asigna el estado a partir de los números de teléfono en la columna A
y escribe el resultado en las columnas E y F del mismo archivo Excel.
- Columna E: estado
- Columna F: región Telcel

Ejemplo de uso:
    python Automatizacion\Consultas\GenerarRegionTelcel.py
"""

import os
import re
import sys
import tkinter as tk
import unicodedata
from tkinter import filedialog

from openpyxl import load_workbook

# Mapa de LADA -> Estado
LADA_MAP = {
    "55": "Ciudad de México",
    "56": "Ciudad de México",
    "33": "Jalisco",
    "81": "Nuevo León",
    "449": "Aguascalientes",
    "495": "Aguascalientes",
    "664": "Baja California",
    "665": "Baja California",
    "686": "Baja California",
    "646": "Baja California",
    "661": "Baja California",
    "612": "Baja California Sur",
    "624": "Baja California Sur",
    "613": "Baja California Sur",
    "981": "Campeche",
    "982": "Campeche",
    "961": "Chiapas",
    "967": "Chiapas",
    "962": "Chiapas",
    "919": "Chiapas",
    "614": "Chihuahua",
    "656": "Chihuahua",
    "625": "Chihuahua",
    "627": "Chihuahua",
    "635": "Chihuahua",
    "649": "Chihuahua",
    "844": "Coahuila",
    "871": "Coahuila",
    "861": "Coahuila",
    "878": "Coahuila",
    "862": "Coahuila",
    "864": "Coahuila",
    "312": "Colima",
    "314": "Colima",
    "618": "Durango",
    "674": "Durango",
    "477": "Guanajuato",
    "462": "Guanajuato",
    "461": "Guanajuato",
    "473": "Guanajuato",
    "415": "Guanajuato",
    "418": "Guanajuato",
    "744": "Guerrero",
    "747": "Guerrero",
    "733": "Guerrero",
    "736": "Guerrero",
    "741": "Guerrero",
    "771": "Hidalgo",
    "775": "Hidalgo",
    "772": "Hidalgo",
    "378": "Jalisco",
    "392": "Jalisco",
    "341": "Jalisco",
    "387": "Jalisco",
    "321": "Jalisco",
    "317": "Jalisco",
    "393": "Jalisco",
    "722": "Estado de México",
    "726": "Estado de México",
    "728": "Estado de México",
    "721": "Estado de México",
    "588": "Estado de México",
    "591": "Estado de México",
    "443": "Michoacán",
    "452": "Michoacán",
    "434": "Michoacán",
    "353": "Michoacán",
    "351": "Michoacán",
    "777": "Morelos",
    "734": "Morelos",
    "751": "Morelos",
    "311": "Nayarit",
    "319": "Nayarit",
    "821": "Nuevo León",
    "826": "Nuevo León",
    "829": "Nuevo León",
    "951": "Oaxaca",
    "953": "Oaxaca",
    "971": "Oaxaca",
    "922": "Oaxaca",
    "773": "Oaxaca",
    "222": "Puebla",
    "221": "Puebla",
    "243": "Puebla",
    "244": "Puebla",
    "238": "Puebla",
    "232": "Puebla",
    "442": "Querétaro",
    "441": "Querétaro",
    "998": "Quintana Roo",
    "984": "Quintana Roo",
    "983": "Quintana Roo",
    "987": "Quintana Roo",
    "444": "San Luis Potosí",
    "482": "San Luis Potosí",
    "489": "San Luis Potosí",
    "437": "San Luis Potosí",
    "487": "San Luis Potosí",
    "488": "San Luis Potosí",
    "494": "San Luis Potosí",
    "496": "San Luis Potosí",
    "499": "San Luis Potosí",
    "667": "Sinaloa",
    "669": "Sinaloa",
    "668": "Sinaloa",
    "673": "Sinaloa",
    "696": "Sinaloa",
    "659": "Sinaloa",
    "663": "Sinaloa",
    "671": "Sinaloa",
    "672": "Sinaloa",
    "675": "Sinaloa",
    "676": "Sinaloa",
    "677": "Sinaloa",
    "662": "Sonora",
    "644": "Sonora",
    "631": "Sonora",
    "641": "Sonora",
    "653": "Sonora",
    "637": "Sonora",
    "687": "Baja California",
    "694": "Baja California",
    "695": "Baja California",
    "697": "Baja California",
    "698": "Baja California",
    "993": "Tabasco",
    "932": "Tabasco",
    "917": "Tabasco",
    "909": "Tabasco",
    "913": "Tabasco",
    "914": "Tabasco",
    "915": "Tabasco",
    "916": "Tabasco",
    "918": "Tabasco",
    "921": "Tabasco",
    "924": "Tabasco",
    "925": "Tabasco",
    "928": "Tabasco",
    "933": "Campeche",
    "934": "Campeche",
    "936": "Campeche",
    "937": "Campeche",
    "938": "Campeche",
    "949": "Campeche",
    "981": "Campeche",
    "982": "Campeche",
    "834": "Tamaulipas",
    "868": "Tamaulipas",
    "867": "Tamaulipas",
    "833": "Tamaulipas",
    "899": "Tamaulipas",
    "869": "Tamaulipas",
    "841": "Tamaulipas",
    "842": "Tamaulipas",
    "845": "Tamaulipas",
    "846": "Tamaulipas",
    "847": "Tamaulipas",
    "848": "Tamaulipas",
    "850": "Tamaulipas",
    "858": "Tamaulipas",
    "866": "Tamaulipas",
    "872": "Tamaulipas",
    "873": "Tamaulipas",
    "877": "Tamaulipas",
    "246": "Tlaxcala",
    "241": "Tlaxcala",
    "803": "Tlaxcala",
    "805": "Tlaxcala",
    "229": "Veracruz",
    "228": "Veracruz",
    "271": "Veracruz",
    "272": "Veracruz",
    "282": "Veracruz",
    "923": "Veracruz",
    "296": "Veracruz",
    "781": "Veracruz",
    "782": "Veracruz",
    "783": "Veracruz",
    "784": "Veracruz",
    "785": "Veracruz",
    "786": "Veracruz",
    "789": "Veracruz",
    "791": "Veracruz",
    "797": "Veracruz",
    "999": "Yucatán",
    "997": "Yucatán",
    "986": "Yucatán",
    "991": "Yucatán",
    "992": "Yucatán",
    "994": "Yucatán",
    "996": "Yucatán",
    "492": "Zacatecas",
    "498": "Zacatecas",
    "493": "Zacatecas",
    "503": "Jalisco",
    "512": "Jalisco",
    "522": "Jalisco",
    "523": "Jalisco",
    "524": "Jalisco",
    "525": "Jalisco",
    "526": "Jalisco",
    "527": "Jalisco",
    "528": "Jalisco",
    "530": "Jalisco",
    "543": "Jalisco",
    "575": "Durango",
    "576": "Durango",
    "580": "Durango",
    "584": "Durango",
    "586": "Durango",
    "593": "Zacatecas",
    "594": "Zacatecas",
    "595": "Zacatecas",
    "596": "Zacatecas",
    "597": "Zacatecas",
    "602": "Chihuahua",
    "615": "Chihuahua",
    "616": "Chihuahua",
    "617": "Chihuahua",
    "619": "Chihuahua",
    "622": "Chihuahua",
    "623": "Chihuahua",
    "626": "Chihuahua",
    "629": "Chihuahua",
    "630": "Chihuahua",
    "632": "Chihuahua",
    "633": "Chihuahua",
    "634": "Chihuahua",
    "636": "Chihuahua",
    "638": "Chihuahua",
    "639": "Chihuahua",
    "642": "Chihuahua",
    "645": "Coahuila",
    "647": "Coahuila",
    "648": "Coahuila",
    "650": "Coahuila",
    "651": "Coahuila",
    "652": "Coahuila",
    "702": "Hidalgo",
    "707": "Hidalgo",
    "711": "Hidalgo",
    "712": "Hidalgo",
    "713": "Hidalgo",
    "714": "Hidalgo",
    "715": "Hidalgo",
    "717": "Hidalgo",
    "718": "Hidalgo",
    "719": "Hidalgo",
    "720": "Hidalgo",
    "724": "Hidalgo",
    "727": "Hidalgo",
    "729": "Hidalgo",
    "732": "Jalisco",
    "735": "Jalisco",
    "738": "Jalisco",
    "739": "Jalisco",
    "742": "Jalisco",
    "745": "Nayarit",
    "746": "Nayarit",
    "748": "Nayarit",
    "749": "Colima",
    "753": "Guerrero",
    "754": "Guerrero",
    "755": "Guerrero",
    "756": "Guerrero",
    "757": "Guerrero",
    "758": "Guerrero",
    "759": "Guerrero",
    "760": "Oaxaca",
    "761": "Oaxaca",
    "762": "Oaxaca",
    "764": "Oaxaca",
    "765": "Oaxaca",
    "766": "Oaxaca",
    "767": "Oaxaca",
    "768": "Oaxaca",
    "776": "Oaxaca",
    "779": "Oaxaca",
    "823": "Nuevo León",
    "824": "Nuevo León",
    "825": "Nuevo León",
    "828": "Nuevo León",
    "831": "Nuevo León",
    "832": "Nuevo León",
    "835": "Nuevo León",
    "836": "Nuevo León",
    "891": "Guanajuato",
    "892": "Guanajuato",
    "894": "Guanajuato",
    "897": "Guanajuato",
    "954": "Quintana Roo",
    "956": "Quintana Roo",
    "958": "Quintana Roo",
    "963": "Quintana Roo",
    "964": "Quintana Roo",
    "965": "Quintana Roo",
    "966": "Quintana Roo",
    "968": "Quintana Roo",
    "969": "Quintana Roo",
    "972": "Chiapas",
    "985": "Chiapas",
    "988": "Chiapas",
}

REGION_TELCEL_MAP = {
    "AGS": 6,
    "BC": 1,
    "BCS": 1,
    "CAMP": 8,
    "CDMX": 9,
    "CHIH": 3,
    "CHIS": 8,
    "COAH": 4,
    "COL": 5,
    "DGO": 3,
    "GRO": 7,
    "GTO": 6,
    "HGO": 9,
    "JAL": 5,
    "MEX": 9,
    "MICH": 5,
    "MOR": 9,
    "NAY": 5,
    "NL": 4,
    "OAX": 7,
    "PUE": 7,
    "QRO": 6,
    "QROO": 8,
    "SIN": 2,
    "SLP": 6,
    "SON": 2,
    "TAB": 8,
    "TAMPS": 4,
    "TLAX": 7,
    "VER": 7,
    "YUC": 8,
    "ZAC": 6,
}

ESTADO_A_CLAVE = {
    "AGUASCALIENTES": "AGS",
    "BAJA CALIFORNIA": "BC",
    "BAJA CALIFORNIA SUR": "BCS",
    "CAMPECHE": "CAMP",
    "CIUDAD DE MEXICO": "CDMX",
    "CHIHUAHUA": "CHIH",
    "CHIAPAS": "CHIS",
    "COAHUILA": "COAH",
    "COLIMA": "COL",
    "DURANGO": "DGO",
    "GUERRERO": "GRO",
    "GUANAJUATO": "GTO",
    "HIDALGO": "HGO",
    "JALISCO": "JAL",
    "ESTADO DE MEXICO": "MEX",
    "MICHOACAN": "MICH",
    "MORELOS": "MOR",
    "NAYARIT": "NAY",
    "NUEVO LEON": "NL",
    "OAXACA": "OAX",
    "PUEBLA": "PUE",
    "QUERETARO": "QRO",
    "QUINTANA ROO": "QROO",
    "SINALOA": "SIN",
    "SAN LUIS POTOSI": "SLP",
    "SONORA": "SON",
    "TABASCO": "TAB",
    "TAMAULIPAS": "TAMPS",
    "TLAXCALA": "TLAX",
    "VERACRUZ": "VER",
    "YUCATAN": "YUC",
    "ZACATECAS": "ZAC",
}


def seleccionar_archivo():
    """Abre un selector de archivo para elegir el Excel."""
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    ruta = filedialog.askopenfilename(
        title="Selecciona el archivo Excel",
        filetypes=[("Archivos Excel", "*.xlsx *.xls"), ("Todos los archivos", "*.*")],
    )
    root.destroy()
    return ruta


def limpiar_numero(valor):
    """Deja solo dígitos y toma los últimos 10."""
    if valor is None:
        return ""
    texto = str(valor).strip()
    if not texto:
        return ""
    digits = re.sub(r"\D", "", texto)
    if len(digits) >= 10:
        return digits[-10:]
    return digits


def obtener_estado_por_numero(numero):
    """Devuelve el estado según la LADA del número telefónico."""
    numero = limpiar_numero(numero)
    if not numero:
        return ""

    # Manejo de números con prefijo 52 (México) en casos como 521234567890
    if numero.startswith("52") and len(numero) > 10:
        numero = numero[2:]

    for length in (2, 3):
        lada = numero[:length]
        if lada in LADA_MAP:
            return LADA_MAP[lada]

    return "Desconocido"


def normalizar_texto(texto):
    """Normaliza texto para búsquedas y compara sin acentos."""
    if texto is None:
        return ""
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    return texto.upper().strip()


def obtener_region_telcel(estado):
    """Devuelve la región Telcel a partir del estado ya detectado."""
    if estado is None:
        return ""

    texto = normalizar_texto(estado)
    if not texto:
        return ""

    if texto in REGION_TELCEL_MAP:
        return REGION_TELCEL_MAP[texto]

    clave = ESTADO_A_CLAVE.get(texto, "")
    if clave and clave in REGION_TELCEL_MAP:
        return REGION_TELCEL_MAP[clave]

    return ""


def procesar_excel(ruta_excel):
    """Lee el Excel, llena las columnas E y F y guarda el archivo."""
    if not os.path.exists(ruta_excel):
        raise FileNotFoundError(f"No se encontró el archivo: {ruta_excel}")

    wb = load_workbook(ruta_excel, data_only=False)
    ws = wb.active

    max_row = ws.max_row
    procesados = 0

    for row in range(1, max_row + 1):
        valor_a = ws.cell(row=row, column=1).value
        if valor_a is None or str(valor_a).strip() == "":
            continue

        if row == 1 and str(valor_a).strip().lower() in {"telefono", "teléfono", "numero", "número", "numero telefonico", "número telefónico", "tel", "celular"}:
            ws.cell(row=1, column=5, value="Estado")
            ws.cell(row=1, column=6, value="Region Telcel")
            continue

        estado = obtener_estado_por_numero(valor_a)
        region = obtener_region_telcel(estado)
        ws.cell(row=row, column=5, value=estado)
        ws.cell(row=row, column=6, value=region)
        procesados += 1

    wb.save(ruta_excel)
    print(f"Procesados: {procesados} registros")
    print(f"Guardado en: {ruta_excel}")


def main():
    print("Selecciona el archivo Excel...")
    ruta_excel = seleccionar_archivo()
    if not ruta_excel:
        print("No se seleccionó ningún archivo.")
        sys.exit(0)

    print(f"Archivo seleccionado: {ruta_excel}")
    procesar_excel(ruta_excel)


if __name__ == "__main__":
    main()
