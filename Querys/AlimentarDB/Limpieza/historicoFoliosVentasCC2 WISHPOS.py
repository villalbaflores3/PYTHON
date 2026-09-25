import pandas as pd
import os
import glob
from decimal import Decimal
from Funciones import *


# -----------------------------
# RUTAS
# -----------------------------

ruta_vendedores = str(LOCAL_CELEX / "CC MASIVO - CC MASIVO" / "Call Center CC2.xlsx")
rutaSalida      = str(ONEDRIVE / "REPORTE")

ruta_data       = str(ONEDRIVE / "REPORTE" / "WISH" / "WISHPOS")
ruta_salida_ok  = str(ONEDRIVE / "REPORTE" / "Ventas_Con_Vendedor.xlsx")

ruta_salida_no  = str(ONEDRIVE / "REPORTE" / "Ventas_Sin_Vendedor.xlsx")




# -----------------------------
# COLUMNAS
# -----------------------------

columnas = [
"FolioWish","EstatusWish","DivisionWish","SucursalWish","Region",
"Fecha","Mes","Articulo","categoria","Marca","Modelo",
"Estatus Activacion","TipoActivacion","IMEI","ICCID","Nombre Vendedor",
"PlanDescr","NumeroCelular","Type","Nombre Cliente",
"Fecha Activacion","Fecha Corte Diario","Correo Electronico","CC Visita Asesor","CP Entrega"
]



# -----------------------------
# LEER TODOS LOS XLSX
# -----------------------------
archivos = glob.glob(os.path.join(ruta_data, "*.xlsx"))

lista_df = []

for archivo in archivos:
    # Leer ICCID crudo primero
    iccid_map = leer_iccid_como_texto(archivo)

    # Leer el resto con pandas (ICCID como str para evitar conversión)
    df = pd.read_excel(
        archivo,
        sheet_name="Lista",
        engine="openpyxl",
        dtype={"ICCID": str}
    )
    df.columns = df.columns.str.strip()

    # Asegurar que existan todas las columnas esperadas
    for col in columnas:
        if col not in df.columns:
            df[col] = ""

    df = df[columnas]

    # Reemplazar ICCID con los valores correctos leídos celda por celda
    df["ICCID"] = [iccid_map.get(i + 2, "") for i in range(len(df))]

    lista_df.append(df)

df_maestro = pd.concat(lista_df, ignore_index=True)

df_maestro["ICCID"] = df_maestro["ICCID"].apply(limpiar_iccid)


# -----------------------------
# TABLA VENDEDORES
# -----------------------------

df_vendedores = pd.read_excel(
    ruta_vendedores,
    sheet_name="EJECUTIVOS",
    engine="openpyxl"
)



df_vendedores = df_vendedores[["Area","Login","Nomina","WISH","UBICADO"]]


   
vendedores_Migracion = (
    df_vendedores[df_vendedores["UBICADO"].astype(str).str.upper().str.strip() == "TECO"]["WISH"]
    .dropna()
    .str.upper()
    .str.strip()
    .tolist()
)
 






# --------------
# CRUCE
# --------------



df_final = df_maestro.merge(
    df_vendedores,
    left_on="Nombre Vendedor",
    right_on="WISH",
    how="left"
)

df_final["ventaUbicacion"] = "directa"







df_finalCompartida = df_maestro.merge(
    df_vendedores,
    left_on="CC Visita Asesor",
    right_on="WISH",
    how="left"
)
df_finalCompartida["ventaUbicacion"] = "compartida"
df_finalCompartida.drop(columns=["Nombre Vendedor"], inplace=True)
df_finalCompartida["Nombre Vendedor"] = df_finalCompartida["CC Visita Asesor"]

df_finalCompartida = df_finalCompartida[
    df_finalCompartida["Nombre Vendedor"].fillna("").str.strip() != ""
]

df_finalCompartida.to_csv(str(ONEDRIVE / "REPORTE" / "VentasCompartidas.csv"), index=False, encoding="utf-8", quoting=1)

df_final = pd.concat([df_final, df_finalCompartida], ignore_index=True)

df_final.columns = df_final.columns.str.strip()
if "CP Entrega" not in df_final.columns:
    df_final["CP Entrega"] = ""


    #AGREGAR Equipo
df_final['Equipo'] = df_final['Marca'].apply(clasificar_equipo)


df_final["Prioridad"] = (
    df_final["EstatusWish"]
    .astype(str)
    .str.upper()
    .apply(
        lambda x: 1 if "CERRADO" in x
        else 2 if "ACTIVADO" in x
        else 4 if "CANCELADO" in x
        else 3
    )
)






# Convertir "Fecha Corte Diario" y sumar 1 día
df_final["Fecha Corte Diario"] = pd.to_datetime(
    df_final["Fecha Corte Diario"],
    dayfirst=True,      # día primero
    errors="coerce"     # convierte errores a NaT
) + pd.Timedelta(days=1)

# Convertir "Fecha"
df_final["Fecha"] = pd.to_datetime(
    df_final["Fecha"],
    dayfirst=True,
    errors="coerce"
)

# Convertir "Fecha Activacion"
df_final["Fecha Activacion"] = pd.to_datetime(
    df_final["Fecha Activacion"],
    dayfirst=True,
    errors="coerce"
)





dfPortabilidad = df_final.copy()





df_final["Nombre Vendedor"] = df_final["Nombre Vendedor"].astype(str).str.upper()

# Crear patrón para búsqueda
patron_vendedores = "|".join(vendedores_Migracion)

# Vendedores con fecha de corte distinta
vendedores_fecha_nueva = [
    "IVAN ORTEGA PEREZ",
    "FRANCIA DANIELA ORTIZ ZENON",
    "ESAU SANCHEZ HERNANDEZ",
    "EDGAR DE FLON FUENTES",
    "FRANCISCA GARCIA GARCIA"
]



# Vendedor con fecha de corte 11 de agosto
vendedor_11_agosto = [
    "EVELYN ALONDRA ROJAS FOURNIER",
    "IXVA YAEL SANCHEZ CRISTOBAL",
    "NAYELI GARCIA ZEPEDA"
]

vendedores_rango_11_27_agosto = [
    "EVELYN ALONDRA ROJAS FOURNIER",
    "IXVA YAEL SANCHEZ CRISTOBAL"
]

tipos_activacion_11_agosto = [
    "Portabilidad libre - Voz",
    "Nuevo libre - Voz",
    "Migración libre - Voz"
]

vendedor_ventas_externas_por_tipo = "FRANCISCO GALVAN REYES"

# Condición
condicion = (
    # TECO generales → desde 2025-12-05
    (
        df_final["Nombre Vendedor"].str.contains(patron_vendedores, regex=True)
        & ~df_final["Nombre Vendedor"].isin(vendedores_fecha_nueva)
        & ~df_final["Nombre Vendedor"].isin(vendedor_11_agosto)
        & (df_final["Fecha"] >= pd.Timestamp("2025-12-05"))
    )
    |
    # Vendedores especiales → desde 2026-07-08
    (
        df_final["Nombre Vendedor"].isin(vendedores_fecha_nueva)
        & (df_final["Fecha"] >= pd.Timestamp("2026-07-08"))
    )
    |
    # Evelyn e Ixva: solamente del 11 al 27 de agosto de 2026
    (
        df_final["Nombre Vendedor"].isin(vendedores_rango_11_27_agosto)
        & (df_final["Fecha"] >= pd.Timestamp("2026-08-11"))
        & (df_final["Fecha"] <= pd.Timestamp("2026-08-26"))
        & df_final["TipoActivacion"].isin(tipos_activacion_11_agosto)
    )
    |
    # Otros vendedores de la lista conservan la regla anterior
    (
        df_final["Nombre Vendedor"].isin(
            set(vendedor_11_agosto) - set(vendedores_rango_11_27_agosto)
        )
        & (df_final["Fecha"] >= pd.Timestamp("2026-08-11"))
        & df_final["TipoActivacion"].isin(tipos_activacion_11_agosto)
    )
    |
    # Francisco: estos tipos de activación siempre son ventas externas
    (
        (df_final["Nombre Vendedor"] == vendedor_ventas_externas_por_tipo)
        & df_final["TipoActivacion"].isin(tipos_activacion_11_agosto)
    )
)


# Nueva columna
df_final["tipo"] = np.where(
    condicion,
    "Ventas_Externas",
    "Ventas_Internas"
)

df_final['Nombre Vendedor'] = df_final['Nombre Vendedor'].apply(quitar_acentos)
df_final['Nombre Cliente'] = df_final['Nombre Cliente'].apply(quitar_acentos)







    #FILTRO  PARA LOS DATOS PARA PORTABILIDAD

dfPortabilidad['TipoActivacion'] = dfPortabilidad['TipoActivacion'].str.strip()
dfPortabilidad['TipoActivacion'] = dfPortabilidad['TipoActivacion'].apply(quitar_acentos)
dfPortabilidad['Articulo'] = dfPortabilidad['Articulo'].apply(quitar_acentos)
dfPortabilidad  = dfPortabilidad[dfPortabilidad['TipoActivacion'].str.contains("Portabilidad", case=False, na=False)]
dfPortabilidad  = dfPortabilidad[~dfPortabilidad['TipoActivacion'].str.contains("Libre", case=False, na=False)]
dfPortabilidad  = dfPortabilidad[dfPortabilidad['categoria'].str.contains("Portabilidad|TARIFARIO", case=False, na=False)]  
dfPortabilidad  = dfPortabilidad[dfPortabilidad['SucursalWish'].str.contains("BLACKSPOT R9|CONTACT CENTER", case=False, na=False)]  
dfPortabilidad["clave"] = dfPortabilidad["NumeroCelular"].apply(lambda x: str(x)[:5] if pd.notna(x) else "")





# Convertir "Fecha"
dfPortabilidad["Fecha"] = pd.to_datetime(
    dfPortabilidad["Fecha"],
    dayfirst=True,
    errors="coerce"
)




# 1. Asegurar ICCID limpio (sin prefijo, sin comas, entero como string)
dfPortabilidad["ICCID"] = dfPortabilidad["ICCID"].apply(
    lambda x: str(int(float(str(x).replace(",", "").replace("'", "").strip())))
    if pd.notna(x) and str(x).replace(",", "").replace("'", "").strip() not in ("", "nan")
    else ""
)



 
# 2. Calcular RegionTelcel ANTES de agregar prefijo
#    ICCID de 19 digitos -> ultimos 8 digitos
dfPortabilidad["RegionTelcel"] = ""

mask = dfPortabilidad["ICCID"].str.len() >= 12
dfPortabilidad.loc[mask, "RegionTelcel"] = (
    dfPortabilidad.loc[mask, "ICCID"]
    .str.replace("'", "", regex=False)   # quitar prefijo
    .str[11]                              # posicion 12 (indice 11)
)

# Agregar prefijo despues
dfPortabilidad["ICCID"] = "'" + dfPortabilidad["ICCID"].str.replace("'", "", regex=False)



#columna CLASIFICAR COLUMNA EFECTIVOS
dfPortabilidad['clasificacion'] =  dfPortabilidad['EstatusWish'].apply(
lambda x: 1 if pd.notna(x) and ("ACTIVADO" in x.upper() or "CERRADO " in x.upper()) else 0)



#*******************************************
dfPortabilidad.to_csv(str(ONEDRIVE / "REPORTE" / "prueba.csv"), index=False, encoding="utf-8", quoting=1)



 


#---------------------------------------------------------------------------------final

# -----------------------------
# SEPARAR DATA
# -----------------------------



df_encontrados = df_final[df_final["Login"].notna()]
df_no_encontrados = df_final[df_final["Login"].isna()]




from decimal import Decimal

# DESPUÉS:
def limpiar_iccid(x):
    if pd.isna(x) or str(x).strip() == "":
        return ""
    try:
        # Convierte desde float evitando pérdida de precisión
        return str(int(float(str(x).replace(",", "").strip())))
    except:
        return str(x).strip()

df_encontrados["ICCID"] = df_encontrados["ICCID"].apply(limpiar_iccid)



















#----------------------------------------------------------------------------------------------------------

# Primero, ordenar df_final por Prioridad (1=CERRADO, 2=ACTIVADO, etc.) y luego por Fecha si quieres
df_final_ordenado = df_final.sort_values(
    ["NumeroCelular", "Fecha Activacion"],
    ascending=[True, False]
)

ultimo_estatus = df_final_ordenado.drop_duplicates(
    subset="NumeroCelular",
    keep="first"
)[["NumeroCelular","EstatusWish"]]



# Tomar el último registro por NumeroCelular
ultimo_estatus = df_final_ordenado.groupby("NumeroCelular").last().reset_index()

# Nos quedamos solo con columnas necesarias
ultimo_estatus = ultimo_estatus[["NumeroCelular", "EstatusWish"]]

# Hacer merge por NumeroCelular
df_encontrados_actualizado = df_encontrados.merge(
    ultimo_estatus,
    on="NumeroCelular",
    how="left",
    suffixes=("", "_Ultimo")
)

# Reemplazar EstatusWish original por el último si existe
df_encontrados_actualizado["EstatusWish"] = df_encontrados_actualizado["EstatusWish_Ultimo"].combine_first(
    df_encontrados_actualizado["EstatusWish"]
)


# Eliminar columna auxiliar
df_encontrados_actualizado.drop(columns=["EstatusWish_Ultimo"], inplace=True)




#--------------------------------



# Primero, ordenar df_final por Prioridad (1=CERRADO, 2=ACTIVADO, etc.) y luego por Fecha si quieres
df_final_ordenado = df_final.sort_values(
    ["NumeroCelular", "Prioridad", "Fecha Activacion"],
    ascending=[True, True, True]
)

# Tomar el último registro por NumeroCelular
ultimo_estatus = df_final_ordenado.groupby("NumeroCelular").last().reset_index()

# Nos quedamos solo con columnas necesarias
ultimo_estatus = ultimo_estatus[["NumeroCelular", "EstatusWish"]]




# Hacer merge por NumeroCelular
df_encontrados_actualizado = df_encontrados.merge(
    ultimo_estatus,
    on="NumeroCelular",
    how="left",
    suffixes=("", "_Ultimo")
)

# Reemplazar EstatusWish original por el último si existe
df_encontrados_actualizado["EstatusWish"] = df_encontrados_actualizado["EstatusWish_Ultimo"].combine_first(
    df_encontrados_actualizado["EstatusWish"]
)

# Eliminar columna auxiliar
df_encontrados_actualizado.drop(columns=["EstatusWish_Ultimo"], inplace=True)



for frame in [df_encontrados, df_no_encontrados]:
    if "CP Entrega" not in frame.columns:
        frame["CP Entrega"] = ""

print("Columnas antes de renombrar:", df_encontrados.columns.tolist())
print("Número de columnas:", len(df_encontrados.columns))

# Renombramiento selectivo solo de columnas con espacios
mapeo_renombrados = {
    "Estatus Activacion": "Estatus_Activacion",
    "Nombre Vendedor": "Nombre_Vendedor",
    "Nombre Cliente": "Nombre_Cliente",
    "Fecha Activacion": "Fecha_Activacion",
    "Fecha Corte Diario": "Fecha_Corte_Diario",
    "CC Visita Asesor": "CC_Visita_Asesor",
    "Correo Electronico": "Correo_Electronico",
    "TipoActivacion": "TipoActivacion",
    "PlanDescr": "Plan"
}

df_encontrados = df_encontrados.rename(columns=mapeo_renombrados)
df_no_encontrados = df_no_encontrados.rename(columns=mapeo_renombrados)



columnas_requeridas_portabilidad = [
    "FolioWish",
    "EstatusWish",
    "DivisionWish",
    "SucursalWish",
    "Fecha",
    "Mes",
    "Articulo",
    "categoria",
    "Estatus Activacion",
    "TipoActivacion",
    "Nombre Vendedor",
    "ICCID",
    "NumeroCelular",
    "Nombre Cliente",
    "clasificacion",
    "Fecha Activacion",
    "RegionTelcel",
    "clave",
    "CP Entrega"
]

if "CP Entrega" not in dfPortabilidad.columns:
    dfPortabilidad["CP Entrega"] = ""

dfPortabilidad = dfPortabilidad[columnas_requeridas_portabilidad]
    

# -----------------------------
# RENOMBRAR COLUMNAS NUEVAS
# -----------------------------

dfPortabilidad = dfPortabilidad.rename(columns={
    "Estatus Activacion": "Estatus_Activacion",
    "Nombre Vendedor": "Nombre_Vendedor",
    "Nombre Cliente": "Nombre_Cliente",
    "Fecha Activacion": "Fecha_Activacion"
})

dfPortabilidad["Fecha"] = pd.to_datetime(dfPortabilidad["Fecha"], errors="coerce").dt.strftime("%Y-%m-%d")



ruta_portabilidad = str(ONEDRIVE / "REPORTE" / "Portabilidad.csv")

# -----------------------------
# LEER HISTORICO
# -----------------------------

if os.path.exists(ruta_portabilidad):

    df_historico = pd.read_csv(ruta_portabilidad)

    # convertir fecha
    df_historico["Fecha"] = pd.to_datetime(df_historico["Fecha"], errors="coerce")

    # conservar solo registros menores a 2026
    df_historico = df_historico[df_historico["Fecha"] < "2026-01-01"]

else:
    df_historico = pd.DataFrame()


# -----------------------------
# ASEGURAR MISMAS COLUMNAS
# -----------------------------



dfPortabilidad["Fecha"] = pd.to_datetime(dfPortabilidad["Fecha"], errors="coerce")
   
columnas_finales = [
"ID","FolioWish","EstatusWish","DivisionWish","SucursalWish","Fecha","Mes",
"Articulo","categoria","Estatus_Activacion","TipoActivacion","Nombre_Vendedor",
"ICCID","NumeroCelular","Nombre_Cliente","clasificacion","Fecha_Activacion",
"RegionTelcel","clave","CP Entrega"
]



# crear columna ID si no existe
if "ID" not in dfPortabilidad.columns:
    dfPortabilidad["ID"] = None

# ordenar columnas
dfPortabilidad = dfPortabilidad[columnas_finales]


# -----------------------------
# CONCATENAR HISTORICO + NUEVO
# -----------------------------

df_final_portabilidad = pd.concat(
    [df_historico, dfPortabilidad],
    ignore_index=True
)










# -----------------------------
# GUARDAR
# -----------------------------

df_final_portabilidad.to_csv(
    ruta_portabilidad,
    index=False,
    encoding="utf-8",
    quoting=1
)

print("Histórico actualizado correctamente")


    

#------------------- DIAS TRANSCURRIDOS DESDE ACTIVACION 


import numpy as np

hoy = pd.to_datetime('today').normalize()

def convertir_fecha_excel(f):
    if pd.isna(f):
        return pd.NaT
    
    # Si es número (fecha serial de Excel)
    if isinstance(f, (int, float)):
        if f <= 1:  # fechas tipo 00/01/1900
            return pd.NaT
        return pd.to_datetime("1899-12-30") + pd.to_timedelta(f, unit="D")
    
    return pd.to_datetime(f, errors="coerce")

# Convertir fechas
df_encontrados["Fecha_Activacion"] = df_encontrados["Fecha_Activacion"].apply(convertir_fecha_excel)

# Calcular días
df_encontrados["dias_transcurridos"] = np.where(
    df_encontrados["Fecha_Activacion"].notna(),
    (hoy - df_encontrados["Fecha_Activacion"]).dt.days,
    0
)

# Convertir fechas
df_no_encontrados["Fecha_Activacion"] = df_no_encontrados["Fecha_Activacion"].apply(convertir_fecha_excel)

# Calcular días
df_no_encontrados["dias_transcurridos"] = np.where(
    df_no_encontrados["Fecha_Activacion"].notna(),
    (hoy - df_no_encontrados["Fecha_Activacion"]).dt.days,
    0
)






# -----------------------------
# GUARDAR
# -----------------------------

guardar_excel_iccid_texto(df_encontrados, ruta_salida_ok)
guardar_excel_iccid_texto(df_no_encontrados, ruta_salida_no)

# Copia adicional de df_encontrados para CC MASIVO
ruta_copia_ingresos = str(LOCAL_CELEX / "CC MASIVO - CC MASIVO" / "INGRESOS" / "INGRESOS_WISH.xlsx")
os.makedirs(os.path.dirname(ruta_copia_ingresos), exist_ok=True)
guardar_excel_iccid_texto(df_encontrados, ruta_copia_ingresos)

#dfPreHistorioSQL= dfPreHistorioSQL.drop(columns="TipoActivacion")
dfPortabilidad.to_csv(rutaSalida+"\PortabilidadWish.csv", index=False, encoding="utf-8",quoting=1)



df_final[df_final["Fecha"] >= "2026-03-11"][[
"Fecha","Nombre Vendedor","Login"
]].sort_values("Fecha")


# =====================================================
# CRUCE CON CONCENTRADO DE CRUCE VENTA TIENDA
# =====================================================

ruta_cruce_tienda = str(ONEDRIVE / "historicoLlamadas" / "entradas" / "CruceVentaTienda")

# Leer todos los archivos CSV de la carpeta
archivos_cruce = glob.glob(os.path.join(ruta_cruce_tienda, "*.csv"))

lista_df_cruce = []

for archivo_cruce in archivos_cruce:
    df_cruce_temp = pd.read_csv(archivo_cruce, encoding="utf-8")
    lista_df_cruce.append(df_cruce_temp)

# Concatenar todos los CSVs
if lista_df_cruce:
    df_cruce_consolidado = pd.concat(lista_df_cruce, ignore_index=True)
    
    # Extraer solo columnas necesarias: telefono1 y FechaQuincena
    df_cruce_consolidado = df_cruce_consolidado[["telefono1", "FechaQuincena"]].copy()
    
    # Cruzar df_no_encontrados con el consolidado usando NumeroCelular = telefono1
    df_ventas_tienda = df_no_encontrados.merge(
        df_cruce_consolidado,
        left_on="NumeroCelular",
        right_on="telefono1",
  
        how="inner"  # Solo mantener los que hacen match
    )
    
    
    

    
    
    # Eliminar columna duplicate (telefono1) si es necesario
    if "telefono1" in df_ventas_tienda.columns:
        df_ventas_tienda = df_ventas_tienda.drop(columns=["telefono1"])
    # Normalizar nombre de columna para evitar KeyError
    if "CC Visita Asesor" in df_ventas_tienda.columns and "CC_Visita_Asesor" not in df_ventas_tienda.columns:
        df_ventas_tienda = df_ventas_tienda.rename(columns={"CC Visita Asesor": "CC_Visita_Asesor"})
    if "CC_Visita_Asesor" not in df_ventas_tienda.columns:
        df_ventas_tienda["CC_Visita_Asesor"] = ""

    # Filtrar filas donde CC_Visita_Asesor está vacío y ordenar por FechaQuincena más reciente
    df_ventas_tienda["CC_Visita_Asesor"] = df_ventas_tienda["CC_Visita_Asesor"].fillna("")
    df_ventas_tienda = df_ventas_tienda[df_ventas_tienda["CC_Visita_Asesor"] == ""].copy()
    df_ventas_tienda["FechaQuincena"] = pd.to_datetime(df_ventas_tienda["FechaQuincena"], errors="coerce")
    df_ventas_tienda = df_ventas_tienda.sort_values("FechaQuincena", ascending=False)
    df_ventas_tienda = df_ventas_tienda.drop_duplicates(subset=["NumeroCelular"], keep="first")
    
    
    # Guardar resultado
    ruta_salida_ventas_tienda = os.path.join(
        os.path.dirname(ruta_salida_no),
        "ventasTienda.xlsx"
    )
    guardar_excel_iccid_texto(df_ventas_tienda, ruta_salida_ventas_tienda)
    
    print(f"Ventas Tienda guardadas en: {ruta_salida_ventas_tienda}")
    print(f"Total de registros encontrados: {len(df_ventas_tienda)}")
else:
    print("No se encontraron archivos CSV en la ruta de CruceVentaTienda")
