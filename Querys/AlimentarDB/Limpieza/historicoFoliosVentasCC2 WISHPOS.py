import pandas as pd
import os
import re
import glob
import shutil
from decimal import Decimal
from pathlib import Path as _Path
from Funciones import *


# -----------------------------
# RUTAS
# -----------------------------

def _carpeta_cc_masivo() -> _Path:
    """Localiza la carpeta 'CC MASIVO' con el catalogo de ejecutivos.

    Segun el equipo y la sincronizacion de SharePoint, la carpeta puede estar
    en distintas rutas, por ejemplo:

      %USERPROFILE%\\CELULAR EXPRESS SA DE CV\\CC MASIVO - CC MASIVO
      %USERPROFILE%\\CELULAR EXPRESS SA DE CV\\CC MASIVO - Documentos\\CC MASIVO
      %USERPROFILE%\\CELULAR EXPRESS SA DE CV\\HISTORICO - Documentos\\...
      %OneDrive%\\CC MASIVO - CC MASIVO ...

    Se devuelve la carpeta que tenga el 'Call Center CC2.xlsx' mas reciente
    (asi se evitan copias viejas) y, si no hay archivo, la primera existente.
    """
    objetivo = "CC MASIVO - CC MASIVO"
    raices = [
        _Path(LOCAL_CELEX),
        _Path(LOCAL_CELEX) / "HISTORICO - Documentos",
        _Path(ONEDRIVE),
    ]
    candidatos = [
        _Path(LOCAL_CELEX) / "CC MASIVO - Documentos" / "CC MASIVO",
        _Path(LOCAL_CELEX) / objetivo,
        _Path(LOCAL_CELEX) / "HISTORICO - Documentos" / objetivo,
    ]
    patrones = (
        f"*/{objetivo}", f"*/*/{objetivo}", f"*/*/*/{objetivo}",
        f"*/{objetivo}*", f"*/*/{objetivo}*",
        "*/CC MASIVO", "*/*/CC MASIVO",
        "*/CC MASIVO - Documentos/*", "*/*/CC MASIVO - Documentos/*",
    )
    for raiz in raices:
        if not raiz.is_dir():
            continue
        for patron in patrones:
            try:
                for carpeta in raiz.glob(patron):
                    if carpeta.is_dir():
                        candidatos.append(carpeta)
            except OSError:
                continue

    vistos = set()
    con_archivo = []
    for carpeta in candidatos:
        clave = str(carpeta).lower()
        if clave in vistos:
            continue
        vistos.add(clave)
        archivo = carpeta / "Call Center CC2.xlsx"
        if archivo.is_file():
            con_archivo.append((archivo.stat().st_mtime, carpeta))
    if con_archivo:
        return max(con_archivo, key=lambda par: par[0])[1]

    for carpeta in candidatos:
        if carpeta.is_dir():
            return carpeta
    return _Path(LOCAL_CELEX) / objetivo


CARPETA_CC_MASIVO = _carpeta_cc_masivo()

# Permite indicar el archivo exacto desde el panel o la terminal.
_CC2_OVERRIDE = os.environ.get("GHL_CC2_FILE", "").strip()
ruta_vendedores = _CC2_OVERRIDE or str(CARPETA_CC_MASIVO / "Call Center CC2.xlsx")
rutaSalida      = str(ONEDRIVE / "REPORTE")

ruta_data       = str(ONEDRIVE / "REPORTE" / "WISH" / "WISHPOS")
ruta_salida_ok  = str(ONEDRIVE / "REPORTE" / "Ventas_Con_Vendedor.xlsx")
ruta_salida_csv = str(ONEDRIVE / "REPORTE" / "data_wishpos.csv")
ruta_salida_csv_recuperacion = str(ONEDRIVE / "REPORTE" / "data_wishpos_recuperacion.csv")
ruta_salida_cambiate = str(ONEDRIVE / "REPORTE" / "CAMBIATE_CELEX.csv")

DRIVE_FOLDER_ID = "1TGp86FdniKmcB4gVZsm7h9350O2k22h1"
DRIVE_CREDENTIALS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "credentials.json")

ruta_salida_no  = str(ONEDRIVE / "REPORTE" / "Ventas_Sin_Vendedor.xlsx")
ruta_copias_cc2 = str(
    LOCAL_CELEX / "HISTORICO - Documentos" / "CC2"
)


def copiar_salidas_a_historico_cc2(rutas_archivos):
    """Copia las salidas generadas a la carpeta historica de CC2."""
    os.makedirs(ruta_copias_cc2, exist_ok=True)

    for ruta_archivo in rutas_archivos:
        if not os.path.isfile(ruta_archivo):
            print(f"ADVERTENCIA: no se encontro el archivo para copiar: {ruta_archivo}")
            continue 

        ruta_destino = os.path.join(
            ruta_copias_cc2,
            os.path.basename(ruta_archivo),
        )
        shutil.copy2(ruta_archivo, ruta_destino)
        print(f"Copia historica actualizada: {ruta_destino}")


def subir_csv_drive_reemplazando(ruta_csv, folder_id):
    """Crea o actualiza por nombre un CSV en una carpeta de Google Drive."""
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        from googleapiclient.errors import HttpError
        from googleapiclient.http import MediaFileUpload
    except ImportError as exc:
        raise RuntimeError(
            "Faltan dependencias de Google Drive. Instala: "
            "pip install google-api-python-client google-auth"
        ) from exc

    if not os.path.exists(DRIVE_CREDENTIALS):
        raise FileNotFoundError(f"No se encontro credentials.json en: {DRIVE_CREDENTIALS}")

    credenciales = service_account.Credentials.from_service_account_file(
        DRIVE_CREDENTIALS,
        scopes=["https://www.googleapis.com/auth/drive"],
    )
    servicio = build("drive", "v3", credentials=credenciales, cache_discovery=False)

    try:
        servicio.files().get(
            fileId=folder_id,
            fields="id,mimeType",
            supportsAllDrives=True,
        ).execute()
    except HttpError as exc:
        if exc.resp.status == 404:
            raise PermissionError(
                "La carpeta de Google Drive no existe o no esta compartida con "
                "la cuenta de servicio de credentials.json."
            ) from exc
        raise

    nombre_archivo = os.path.basename(ruta_csv)
    nombre_consulta = nombre_archivo.replace("'", "\\'")
    consulta = (
        f"'{folder_id}' in parents and "
        f"name = '{nombre_consulta}' and trashed = false"
    )
    encontrados = servicio.files().list(
        q=consulta,
        spaces="drive",
        fields="files(id,name)",
        pageSize=10,
        supportsAllDrives=True,
        includeItemsFromAllDrives=True,
    ).execute().get("files", [])

    media = MediaFileUpload(ruta_csv, mimetype="text/csv", resumable=True)
    if encontrados:
        archivo = servicio.files().update(
            fileId=encontrados[0]["id"],
            media_body=media,
            fields="id,name,modifiedTime",
            supportsAllDrives=True,
        ).execute()
        accion = "actualizado"
    else:
        archivo = servicio.files().create(
            body={"name": nombre_archivo, "parents": [folder_id]},
            media_body=media,
            fields="id,name,modifiedTime",
            supportsAllDrives=True,
        ).execute()
        accion = "creado"

    print(f"CSV {accion} en Google Drive: {archivo['name']} (ID: {archivo['id']})")
    return archivo




# -----------------------------
# COLUMNAS
# -----------------------------

columnas = [
"FolioWish","EstatusWish","DivisionWish","SucursalWish","Region",
"Fecha","Mes","Articulo","categoria","Marca","Modelo",
"Estatus Activacion","TipoActivacion","IMEI","ICCID","Nombre Vendedor",
"PlanDescr","NumeroCelular","Type","Nombre Cliente","RFC",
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

# Normalizar RFC (texto en mayusculas, sin espacios; vacio si no existe)
df_maestro["RFC"] = (
    df_maestro["RFC"]
    .fillna("")
    .astype(str)
    .str.upper()
    .str.strip()
    .replace({"NAN": "", "NONE": "", "<NA>": "", "NAT": ""})
)


# -----------------------------
# TABLA VENDEDORES
# -----------------------------

df_vendedores = pd.read_excel(
    ruta_vendedores,
    sheet_name="EJECUTIVOS",
    engine="openpyxl"
)
df_vendedores.columns = df_vendedores.columns.astype(str).str.strip()

_faltantes_cc2 = [c for c in ("Area", "Login", "Nomina", "WISH", "UBICADO")
                  if c not in df_vendedores.columns]
if _faltantes_cc2:
    raise SystemExit(
        "El catalogo 'Call Center CC2.xlsx' esta desactualizado en este equipo.\n"
        f"Archivo usado: {ruta_vendedores}\n"
        f"Faltan columnas en la hoja EJECUTIVOS: {', '.join(_faltantes_cc2)}\n"
        "Sincroniza la biblioteca 'CC MASIVO - CC MASIVO' desde SharePoint/OneDrive, "
        "o define la variable GHL_CC2_FILE con la ruta del archivo actualizado."
    )

df_vendedores = df_vendedores[["Area","Login","Nomina","WISH","UBICADO"]]


# -----------------------------
# VINCULACION BOT IA ALAN R9 -> VENDEDOR REAL
# -----------------------------
# El bot "IA ALAN R9" registra sus folios en el Google Sheet
# "INGRESOS WISH" (hoja "Hoja 1") junto con el No. empleado.
# Se cruza FolioWish (sin el prefijo OC) -> No. empleado -> Nomina de
# Call Center CC2 (hoja EJECUTIVOS) -> columna WISH (nombre del vendedor).
# Si el folio o el empleado no existen, la fila se deja tal cual con Alan.

SHEET_INGRESOS_WISH_ID = "1cl4kwDUpxCjLPuP_-e7nJbLR_3VnsP4OUJTvzvXFzw4"
HOJA_INGRESOS_WISH = "Hoja 1"
VENDEDOR_BOT_ALAN = "IA ALAN R9"


def _normalizar_folio(valor):
    if pd.isna(valor):
        return ""
    texto = str(valor).strip().replace("'", "")
    if not texto:
        return ""
    digitos = re.sub(r"\D", "", texto)
    return str(int(digitos)) if digitos else ""


def _normalizar_empleado(valor):
    if pd.isna(valor):
        return ""
    texto = str(valor).strip().replace("'", "")
    if texto.endswith(".0"):
        texto = texto[:-2]
    digitos = re.sub(r"\D", "", texto)
    return str(int(digitos)) if digitos else ""


def cargar_mapa_folio_empleado_ingresos_wish():
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError as exc:
        print(f"AVISO: no se pudo cargar la hoja INGRESOS WISH (dependencias): {exc}")
        return {}

    if not os.path.exists(DRIVE_CREDENTIALS):
        print(f"AVISO: no se encontro credentials.json para leer INGRESOS WISH: {DRIVE_CREDENTIALS}")
        return {}

    try:
        credenciales = service_account.Credentials.from_service_account_file(
            DRIVE_CREDENTIALS,
            scopes=[
                "https://www.googleapis.com/auth/spreadsheets.readonly",
                "https://www.googleapis.com/auth/drive.readonly",
            ],
        )
        servicio = build("sheets", "v4", credentials=credenciales, cache_discovery=False)
        respuesta = servicio.spreadsheets().values().get(
            spreadsheetId=SHEET_INGRESOS_WISH_ID,
            range=f"'{HOJA_INGRESOS_WISH}'!A2:D",
        ).execute()
    except Exception as exc:
        print(f"AVISO: no se pudo leer la hoja INGRESOS WISH: {exc}")
        return {}

    mapa = {}
    for fila in respuesta.get("values", []):
        if len(fila) < 4:
            continue
        folio = _normalizar_folio(fila[3])
        empleado = _normalizar_empleado(fila[2])
        if folio and empleado:
            mapa[folio] = empleado
    return mapa


mapa_folio_empleado_alan = cargar_mapa_folio_empleado_ingresos_wish()

mapa_nomina_wish = {}
for _, fila_vendedor in df_vendedores.iterrows():
    nomina = _normalizar_empleado(fila_vendedor["Nomina"])
    wish = str(fila_vendedor["WISH"]).strip() if pd.notna(fila_vendedor["WISH"]) else ""
    if nomina and wish:
        mapa_nomina_wish[nomina] = wish

mascara_bot_alan = (
    df_maestro["Nombre Vendedor"].astype(str).str.strip().str.upper() == VENDEDOR_BOT_ALAN
)
alan_folios_hoja = 0
alan_vinculados = 0
for idx in df_maestro.index[mascara_bot_alan]:
    folio_norm = _normalizar_folio(df_maestro.at[idx, "FolioWish"])
    empleado = mapa_folio_empleado_alan.get(folio_norm)
    vendedor_real = mapa_nomina_wish.get(empleado) if empleado else None
    if vendedor_real:
        df_maestro.at[idx, "Nombre Vendedor"] = vendedor_real
        df_maestro.at[idx, "CC Visita Asesor"] = VENDEDOR_BOT_ALAN
        alan_vinculados += 1
    if empleado:
        alan_folios_hoja += 1

print(
    f"Vinculacion IA ALAN R9: filas de Alan={int(mascara_bot_alan.sum()):,}, "
    f"con folio en INGRESOS WISH={alan_folios_hoja:,}, "
    f"vinculadas a vendedor real={alan_vinculados:,} "
    f"(las no encontradas se conservan como IA ALAN R9)"
)


   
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
# El bot IA ALAN R9 no es asesor real: evita duplicar como venta compartida
df_finalCompartida = df_finalCompartida[
    df_finalCompartida["CC Visita Asesor"].astype(str).str.strip().str.upper()
    != VENDEDOR_BOT_ALAN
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
dfCambiate = df_final.copy()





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

vendedores_recuperacion = [
    "ITZEL MONSERRAT JIMENEZ QUIROGA",
    "MARCO ANTONIO MURILLO GONZALEZ",
    "JOSE ALFREDO GARCIA VILLATORO",
    "JESSICA PAULINA HERNANDEZ ROSASLANDA",
    "GUADALUPE MAYLING PEREZ HERNANDEZ",
    "EMILIANO ACOSTA GARCIA",
]

vendedores_recuperacion_7_octubre = [
    "GUADALUPE ELIANETH FRANCO RESENDIZ",
    "TERESA GUADALUPE LOPEZ HERNANDEZ",
    "LUIS GABRIEL SUAREZ TENORIO",
]

vendedores_recuperacion_sin_restricciones = [
    "STARTUP EXPERIEN CECENTER",
    "IA ALAN R9"
]

tipos_activacion_recuperacion = [
    "Portabilidad libre - Voz",
    "Nuevo libre - Voz",
    "Migración libre - Voz",
]

nombre_vendedor_normalizado = (
    df_final["Nombre Vendedor"].str.replace(r"\s+", " ", regex=True).str.strip()
)
tipo_activacion_normalizado = df_final["TipoActivacion"].astype(str).str.strip()
asesor_visita_normalizado = (
    df_final["CC Visita Asesor"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip().str.upper()
)

condicion_recuperacion = ((
    (
        nombre_vendedor_normalizado.isin(vendedores_recuperacion)
        & (df_final["Fecha"] >= pd.Timestamp("2026-08-01"))
    )
    |
    (
        nombre_vendedor_normalizado.isin(vendedores_recuperacion_7_octubre)
        & (df_final["Fecha"] >= pd.Timestamp("2026-10-07"))
    )
) & (
    tipo_activacion_normalizado.isin(tipos_activacion_recuperacion)
)) | nombre_vendedor_normalizado.isin(vendedores_recuperacion_sin_restricciones) | (
    asesor_visita_normalizado == VENDEDOR_BOT_ALAN
)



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
    # Otros vendedores de la lista: del 11 de agosto al 31 de octubre de 2026
    (
        df_final["Nombre Vendedor"].isin(
            set(vendedor_11_agosto) - set(vendedores_rango_11_27_agosto)
        )
        & (df_final["Fecha"] >= pd.Timestamp("2026-08-11"))
        & (df_final["Fecha"] <= pd.Timestamp("2026-10-31"))
        & df_final["TipoActivacion"].isin(tipos_activacion_11_agosto)
    )
    |
    # Francisco: estos tipos de activación siempre son ventas externas
    (
        (df_final["Nombre Vendedor"] == vendedor_ventas_externas_por_tipo)
        & df_final["TipoActivacion"].isin(tipos_activacion_11_agosto)
    )
)


# Nueva columna. Recuperacion tiene prioridad sobre las demas clasificaciones.
df_final["tipo"] = np.select(
    [condicion_recuperacion, condicion],
    ["Recuperacion", "Ventas_Externas"],
    default="Ventas_Internas",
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
    "RFC",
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
   
# crear columna ID si no existe
if "ID" not in dfPortabilidad.columns:
    dfPortabilidad["ID"] = None

# Nueva columna Tipo Origen: INTERNO solo si el vendedor es exactamente
# "IA VALENTIN R9" (portabilidades), de lo contrario EXTERNO.
VENDEDOR_INTERNO = "IA VALENTIN R9"


def clasificar_tipo_origen(vendedor):
    return (
        "INTERNO"
        if str(vendedor).strip().upper() == VENDEDOR_INTERNO
        else "EXTERNO"
    )


dfPortabilidad["Tipo Origen"] = dfPortabilidad["Nombre_Vendedor"].apply(
    clasificar_tipo_origen
)

columnas_finales = [
"ID","FolioWish","EstatusWish","DivisionWish","SucursalWish","Fecha","Mes",
"Articulo","categoria","Estatus_Activacion","TipoActivacion","Nombre_Vendedor",
"ICCID","NumeroCelular","Nombre_Cliente","RFC","clasificacion","Fecha_Activacion",
"RegionTelcel","clave","CP Entrega","Tipo Origen"
]

if not df_historico.empty and "Tipo Origen" not in df_historico.columns:
    df_historico["Tipo Origen"] = df_historico["Nombre_Vendedor"].apply(
        clasificar_tipo_origen
    )

# ordenar columnas
dfPortabilidad = dfPortabilidad[columnas_finales]


# -----------------------------
# CONCATENAR HISTORICO + NUEVO
# -----------------------------

df_final_portabilidad = pd.concat(
    [df_historico, dfPortabilidad],
    ignore_index=True
)

# El historico previo no trae RFC: rellenar vacio y conservar el orden de columnas
if "RFC" not in df_final_portabilidad.columns:
    df_final_portabilidad["RFC"] = ""
df_final_portabilidad["RFC"] = (
    df_final_portabilidad["RFC"]
    .fillna("")
    .astype(str)
    .str.upper()
    .str.strip()
    .replace({"NAN": "", "NONE": "", "<NA>": ""})
)
df_final_portabilidad = df_final_portabilidad.reindex(
    columns=[c for c in columnas_finales if c in df_final_portabilidad.columns]
    + [c for c in df_final_portabilidad.columns if c not in columnas_finales]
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


# -----------------------------
# PROCESAMIENTO REPORTE CAMBIATE CELEX (IA ALAN R9)
# -----------------------------

# Filtrar filas de 'IA ALAN R9' (por Nombre Vendedor o por CC Visita Asesor)
VENDEDOR_CAMBIATE = "IA ALAN R9"
dfCambiate["Nombre Vendedor"] = dfCambiate["Nombre Vendedor"].astype(str).str.strip()
asesor_cambiate = (
    dfCambiate["CC Visita Asesor"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip().str.upper()
)
dfCambiate = dfCambiate[
    (dfCambiate["Nombre Vendedor"].str.upper() == VENDEDOR_CAMBIATE)
    | (asesor_cambiate == VENDEDOR_BOT_ALAN)
].copy()
dfCambiate["_Asesor_Bot_Alan"] = asesor_cambiate == VENDEDOR_BOT_ALAN

dfCambiate["clave"] = dfCambiate["NumeroCelular"].apply(
    lambda x: str(x)[:5] if pd.notna(x) else ""
)

# Convertir Fecha
dfCambiate["Fecha"] = pd.to_datetime(
    dfCambiate["Fecha"],
    dayfirst=True,
    errors="coerce"
)

# 1. Asegurar ICCID limpio
dfCambiate["ICCID"] = dfCambiate["ICCID"].apply(
    lambda x: str(int(float(str(x).replace(",", "").replace("'", "").strip())))
    if pd.notna(x) and str(x).replace(",", "").replace("'", "").strip() not in ("", "nan")
    else ""
)

# 2. Calcular RegionTelcel ANTES de agregar prefijo
dfCambiate["RegionTelcel"] = ""
mask_cambiate = dfCambiate["ICCID"].str.len() >= 12
dfCambiate.loc[mask_cambiate, "RegionTelcel"] = (
    dfCambiate.loc[mask_cambiate, "ICCID"]
    .str.replace("'", "", regex=False)
    .str[11]
)

# Agregar prefijo despues
dfCambiate["ICCID"] = "'" + dfCambiate["ICCID"].str.replace("'", "", regex=False)

# Columna de clasificacion de efectivos
dfCambiate["clasificacion"] = dfCambiate["EstatusWish"].apply(
    lambda x: 1 if pd.notna(x) and ("ACTIVADO" in str(x).upper() or "CERRADO " in str(x).upper()) else 0
)

if "CP Entrega" not in dfCambiate.columns:
    dfCambiate["CP Entrega"] = ""

dfCambiate = dfCambiate[columnas_requeridas_portabilidad]

dfCambiate = dfCambiate.rename(columns={
    "Estatus Activacion": "Estatus_Activacion",
    "Nombre Vendedor": "Nombre_Vendedor",
    "Nombre Cliente": "Nombre_Cliente",
    "Fecha Activacion": "Fecha_Activacion"
})

dfCambiate["Fecha"] = pd.to_datetime(dfCambiate["Fecha"], errors="coerce")

if "ID" not in dfCambiate.columns:
    dfCambiate["ID"] = None

# Nueva columna Tipo Origen: INTERNO si viene de 'IA ALAN R9' (en
# Nombre_Vendedor o en CC_Visita_Asesor)
def clasificar_tipo_origen_cambiate(vendedor, asesor):
    if (
        str(vendedor).strip().upper() == VENDEDOR_CAMBIATE
        or str(asesor).strip().upper() == VENDEDOR_BOT_ALAN
    ):
        return "INTERNO"
    return "EXTERNO"


if "Tipo Origen" not in dfCambiate.columns:
    dfCambiate["Tipo Origen"] = dfCambiate.apply(
        lambda fila: clasificar_tipo_origen_cambiate(
            fila["Nombre_Vendedor"],
            VENDEDOR_BOT_ALAN if fila.get("_Asesor_Bot_Alan") else "",
        ),
        axis=1,
    )

dfCambiate = dfCambiate[columnas_finales]

dfCambiate.to_csv(
    ruta_salida_cambiate,
    index=False,
    encoding="utf-8",
    quoting=1
)
print(f"CAMBIATE_CELEX.csv generado: {len(dfCambiate):,} filas")


    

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
if "tipo" not in df_encontrados.columns:
    raise KeyError("No se encontro la columna 'tipo' para generar data_wishpos.csv")

df_data_wishpos = df_encontrados[
    df_encontrados["tipo"].astype(str).str.strip().eq("Ventas_Externas")
].copy()
df_data_wishpos.to_csv(ruta_salida_csv, index=False, encoding="utf-8-sig")
print(f"data_wishpos.csv generado: {len(df_data_wishpos):,} filas de Ventas_Externas")

if "tipo" not in df_final.columns:
    raise KeyError("No se encontro la columna 'tipo' para generar data_wishpos_recuperacion.csv")

df_data_wishpos_recuperacion = df_final[
    df_final["tipo"].astype(str).str.strip().eq("Recuperacion")
].copy()

# Aplicar los mismos encabezados, transformaciones y orden de columnas que
# Ventas_Con_Vendedor.xlsx, aunque las filas provengan directamente de df_final.
if "CP Entrega" not in df_data_wishpos_recuperacion.columns:
    df_data_wishpos_recuperacion["CP Entrega"] = ""
if "ICCID" in df_data_wishpos_recuperacion.columns:
    df_data_wishpos_recuperacion["ICCID"] = (
        df_data_wishpos_recuperacion["ICCID"].apply(limpiar_iccid)
    )

df_data_wishpos_recuperacion = df_data_wishpos_recuperacion.rename(
    columns=mapeo_renombrados
)
if "Fecha_Activacion" in df_data_wishpos_recuperacion.columns:
    df_data_wishpos_recuperacion["Fecha_Activacion"] = (
        df_data_wishpos_recuperacion["Fecha_Activacion"].apply(convertir_fecha_excel)
    )
    df_data_wishpos_recuperacion["dias_transcurridos"] = np.where(
        df_data_wishpos_recuperacion["Fecha_Activacion"].notna(),
        (hoy - df_data_wishpos_recuperacion["Fecha_Activacion"]).dt.days,
        0,
    )



columnas_ventas_con_vendedor = list(df_encontrados.columns)
for columna in columnas_ventas_con_vendedor:
    if columna not in df_data_wishpos_recuperacion.columns:
        df_data_wishpos_recuperacion[columna] = pd.NA
df_data_wishpos_recuperacion = df_data_wishpos_recuperacion[
    columnas_ventas_con_vendedor
]

if list(df_data_wishpos_recuperacion.columns) != list(df_encontrados.columns):
    raise RuntimeError(
        "Las columnas de data_wishpos_recuperacion.csv no coinciden con "
        "Ventas_Con_Vendedor.xlsx"
    )

df_data_wishpos_recuperacion.to_csv(
    ruta_salida_csv_recuperacion,
    index=False,
    encoding="utf-8-sig",
)
print(
    "data_wishpos_recuperacion.csv generado: "
    f"{len(df_data_wishpos_recuperacion):,} filas de Recuperacion, "
    f"{len(df_data_wishpos_recuperacion.columns)} columnas"
)
guardar_excel_iccid_texto(df_no_encontrados, ruta_salida_no)

# Copia adicional de df_encontrados para CC MASIVO
ruta_copia_ingresos = str(CARPETA_CC_MASIVO / "INGRESOS" / "INGRESOS_WISH.xlsx")
os.makedirs(os.path.dirname(ruta_copia_ingresos), exist_ok=True)
guardar_excel_iccid_texto(df_encontrados, ruta_copia_ingresos)

#dfPreHistorioSQL= dfPreHistorioSQL.drop(columns="TipoActivacion")
dfPortabilidad.to_csv(rutaSalida+"\PortabilidadWish.csv", index=False, encoding="utf-8",quoting=1)

copiar_salidas_a_historico_cc2([
    ruta_salida_ok,
    ruta_salida_no,
    ruta_salida_csv,
    ruta_salida_csv_recuperacion,
    ruta_salida_cambiate,
    str(ONEDRIVE / "REPORTE" / "VentasCompartidas.csv"),
    str(ONEDRIVE / "REPORTE" / "Portabilidad.csv"),
    str(ONEDRIVE / "REPORTE" / "PortabilidadWish.csv"),
    str(ONEDRIVE / "REPORTE" / "prueba.csv"),
])

subir_csv_drive_reemplazando(ruta_salida_csv, DRIVE_FOLDER_ID)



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


# =====================================================
# SUBIDA A LA BASE DE DATOS (al terminar este script)
#   wish_original, wish_migraciones, wish_portabilidad
# =====================================================

def ejecutar_subida_wish():
    """Lanza WISH_CARGA_DIARIA.py (las 3 cargas) al terminar este script.

    Se puede saltar definiendo la variable de entorno WISH_SKIP_UPLOAD=1.
    """
    import subprocess
    import sys
    from pathlib import Path

    if os.environ.get("WISH_SKIP_UPLOAD") == "1":
        print("Subida a la base omitida (WISH_SKIP_UPLOAD=1).")
        return

    runner = Path(__file__).resolve().parent.parent / "WISH_CARGA_DIARIA.py"
    if not runner.exists():
        print(f"AVISO: no se encontro {runner}; no se ejecuta la subida.")
        return

    print("\n" + "=" * 70)
    print("SUBIDA A LA BASE DE DATOS -> wish_original / migraciones / portabilidad")
    print("=" * 70, flush=True)

    try:
        resultado = subprocess.run([sys.executable, str(runner)])
        if resultado.returncode == 0:
            print("\nSubida a la base de datos completada correctamente.")
        else:
            print(
                f"\nAVISO: la subida termino con codigo {resultado.returncode}. "
                "Revisa wish_carga_diaria.log"
            )
    except Exception as exc:
        print(f"\nAVISO: no se pudo ejecutar la subida: {exc}")


ejecutar_subida_wish()
