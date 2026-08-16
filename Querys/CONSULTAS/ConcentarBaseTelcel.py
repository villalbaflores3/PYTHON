import pandas as pd
import os
import glob
import re
from Funciones import *


def obtener_nombre_inteligente(nombre_completo):
    if pd.isna(nombre_completo):
        return ""

    texto = str(nombre_completo).upper().strip()

    # Quitar caracteres raros
    texto = re.sub(r'[^A-ZÃÃ‰ÃÃ“ÃšÃ‘\s]', '', texto)

    palabras = texto.split()

    if len(palabras) == 0:
        return ""

    # Palabras que NO son nombres
    stopwords = {
        "DE","LA","DEL","LOS","LAS","Y","MC","MAC",
        "VDA","VIUDA","SR","SRA","SRITA","LIC","ING",
        "DR","DRA","C","C.","SA","CV","S","RL"
    }

    # Nombres comunes compuestos que queremos respetar
    nombres_compuestos = {
        ("JOSE","LUIS"),
        ("JOSE","ANTONIO"),
        ("JUAN","CARLOS"),
        ("MARIA","JOSE"),
        ("MARIA","DEL"),
        ("MARIA","GUADALUPE"),
        ("LUIS","FERNANDO"),
        ("ANA","LAURA"),
        ("CARLOS","ALBERTO")
    }

    # Filtrar palabras Ãºtiles
    palabras_filtradas = [p for p in palabras if p not in stopwords]

    if len(palabras_filtradas) == 0:
        return ""

    # Detectar nombres compuestos
    if len(palabras_filtradas) >= 2:
        dupla = (palabras_filtradas[0], palabras_filtradas[1])
        if dupla in nombres_compuestos:
            return f"{dupla[0]} {dupla[1]}"

    # Evitar palabras raras (ej: EMPRESA, SERVICIOS)
    blacklist = {
        "EMPRESA","SERVICIOS","COMERCIAL","GRUPO",
        "CONSTRUCCIONES","MEXICO","TIENDA","VENTAS"
    }

    for palabra in palabras_filtradas:
        if palabra not in blacklist and len(palabra) > 2:
            return palabra

    return palabras_filtradas[0]


ruta = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\historicoLlamadas\entradas"
ruta_cc = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\CC MASIVO - CC MASIVO\Call Center CC2.xlsx"
ruta_genero = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\CATALOGOS\GENERO\GENERO.csv"
ruta_ventas = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\WISH\WISHPOS"
ruta_liverpool = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\WISH\LIVERPOOL"

df_genero = pd.read_csv(ruta_genero, encoding="latin1")
# Normalizar columnas
df_genero.columns = df_genero.columns.str.strip().str.lower()

archivos = glob.glob(ruta + "/*.csv")
lista_df = []



for archivo in archivos:
    
    try:
        df = pd.read_csv(archivo, encoding="utf-8-sig", low_memory=False)
        df.columns = df.columns.str.strip().str.lower()
        
        # Filtrar SegmentoEMPRESA = PERSONA
        if "segmentoempresa" in df.columns:
            df = df[df["segmentoempresa"] == "PERSONA"]
        else:
            continue


        # Columnas base
        columnas = [
            "telefono1","nombre_contacto","planactual","plazo",
            "fechaadendum","adendum","segmentoequipo","fechaalta",
            "segmentoperfil","segmentorenta","perfilventa","segmentocanal",
            "estado","municipio","segmentovence","fechaquincena","conteo"
        ]   



        # Agregar columna opcional
        if "fechacambioplan" in df.columns:
            columnas.append("fechacambioplan")

        # Filtrar columnas existentes
        columnas_existentes = [col for col in columnas if col in df.columns]

        df = df[columnas_existentes]

        lista_df.append(df)

    except Exception as e:
        print(f"Error en archivo {archivo}: {e}")

# Unir todos
df_total = pd.concat(lista_df, ignore_index=True)

# Convertir fecha
df_total["fechaquincena"] = pd.to_datetime(df_total["fechaquincena"], errors="coerce")

# Ordenar por fecha mÃ¡s reciente
df_total = df_total.sort_values(by="fechaquincena", ascending=False)

# Eliminar duplicados dejando el mÃ¡s reciente
df_total = df_total.drop_duplicates(subset="telefono1", keep="first")



# ---------------------------
# LIMPIEZA DE NOMBRE
# ---------------------------

if "nombre_contacto" not in df_total.columns:
    print("âš ï¸ No existe la columna nombre_contacto")
else:
    df_total["nombre"] = df_total["nombre_contacto"].apply(obtener_nombre_inteligente)
    
    
    
df_genero["nombre"] = df_genero["nombre"].str.strip().str.upper()
df_total["nombre"] = df_total["nombre"].str.strip().str.upper()   
    
df_total = df_total.merge(
    df_genero[["nombre", "genero"]],
    on="nombre",
    how="left"
)





rutas_ventas = [
    ruta_ventas,
    ruta_liverpool
]

lista_ventas = []

for ruta_actual in rutas_ventas:
    archivos_ventas = glob.glob(ruta_actual + "/*.xlsx")
    
    for archivo in archivos_ventas:
        try:
            df_v = pd.read_excel(archivo)

            # Normalizar columnas
            df_v.columns = df_v.columns.str.strip()

            # ðŸ” Renombrar columnas Liverpool â†’ formato estÃ¡ndar
            df_v = df_v.rename(columns={
                "Folio Wish": "FolioWish",
                "Estatus_Wish": "EstatusWish",
                "Numero Celular": "NumeroCelular",
                "Plan Descripcion": "PlanDescr",
                "RENTA MENSUAL": "RENTAMENSUAL"
            })

            # Columnas objetivo
            columnas = [
                "FolioWish","EstatusWish","Fecha","NumeroCelular",
                "Marca","PlanDescr","RENTAMENSUAL","Nombre Vendedor"
            ]

            # Filtrar columnas existentes
            columnas_existentes = [col for col in columnas if col in df_v.columns]
            df_v = df_v[columnas_existentes]

            lista_ventas.append(df_v)

        except Exception as e:
            print(f"Error en archivo ventas {archivo}: {e}")

# ðŸ”— Unir todo (WISHPOS + LIVERPOOL)
df_ventas = pd.concat(lista_ventas, ignore_index=True)

# Prioridad
df_ventas["Prioridad"] = df_ventas["EstatusWish"].apply(clasificar_prioridad)



# Ordenar y dejar mejor registro por nÃºmero
df_ventas = df_ventas.sort_values(by="Prioridad", ascending=True)
df_ventas = df_ventas.drop_duplicates(subset="NumeroCelular", keep="first")
    
    
    
    





df_total = df_total.merge(
    df_ventas,
    left_on="telefono1",
    right_on="NumeroCelular",
    how="left"
)

df_total.drop(columns=["telefono1"], inplace=True)



# ---------------------------
# CRUCE CALL CENTER
# ---------------------------



df_cc = pd.read_excel(ruta_cc, sheet_name="EJECUTIVOS")

# Normalizar columnas
df_cc.columns = df_cc.columns.str.strip().str.upper()
df_total.columns = df_total.columns.str.strip()

# Renombrar para facilitar cruce
df_cc = df_cc.rename(columns={
    "WISH": "Nombre Vendedor"
})

print(df_cc.columns.tolist())


# Seleccionar solo columnas necesarias
columnas_cc = ["Nombre Vendedor", "LOGIN", "AREA", "GENERO"]
columnas_existentes = [col for col in columnas_cc if col in df_cc.columns]
df_cc = df_cc[columnas_existentes]


# Normalizar texto para evitar errores de cruce
df_cc["Nombre Vendedor"] = df_cc["Nombre Vendedor"].astype(str).str.strip().str.upper()
df_total["Nombre Vendedor"] = df_total["Nombre Vendedor"].astype(str).str.strip().str.upper()


# Merge
df_total = df_total.merge(
    df_cc,
    on="Nombre Vendedor",
    how="left"
)





df_total.drop(columns=["Nombre Vendedor","LOGIN","AREA","GENERO"], inplace=True)

salida = os.path.join(ruta, "CONCENTRADO_FINAL.csv")



df_total.to_csv(salida, index=False, encoding="utf-8-sig")

