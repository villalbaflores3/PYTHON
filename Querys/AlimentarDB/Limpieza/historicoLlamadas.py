import pandas as pd
import glob
import os
from Funciones import *
from datetime import datetime
from datetime import time


# Ruta del directorio donde están los archivos
ruta             = str(LOCAL_CELEX / "HISTORICO - Documentos" / "HISTORICO")
rutaBaseContactos= str(LOCAL_CELEX / "HISTORICO - Documentos" / "HISTORICO" / "base de datos")
rutaGenero       = str(LOCAL_CELEX / "HISTORICO - Documentos" / "CATALOGOS" / "GENEROS.csv")
rutaBaseSubir    = str(LOCAL_CELEX / "HISTORICO - Documentos" / "BASES PARA SUBIR")
rutaBases        = str(ONEDRIVE / "PYTHON" / "Querys")
rutaSalida       = str(ONEDRIVE / "historicoLlamadas") + "\\"
rutaBaseOrigianl = str(LOCAL_CELEX / "HISTORICO - Documentos" / "HISTORICO" / "base de datos") + "\\"
rutaSalidaLlamadas= r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\CC MASIVO - CC MASIVO\MARCACIONES\historicoLlamadas.csv"
rutaSalidaLlamadasCopia= r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\CC MASIVO - CC MASIVO\MARCACIONES\historicoLlamadas.csv"



# Buscar todos los archivos .xlsx en esa ruta
archivos = glob.glob(os.path.join(ruta, "*.xlsx"))


# Lista para acumular DataFrames
lista_df = []



for archivo in archivos:
    nombre_archivo = os.path.splitext(os.path.basename(archivo))[0]


    try:
        # Leer la hoja "DatosOUT"
        df = pd.read_excel(archivo, sheet_name="DatosOUT")


     # Asignar "PROGRESIVO" si "PRO" está en el nombre del archivo, de lo contrario "PREDECTIVO"
        df["tipoMarcacion"] = "PROGRESIVO" if "PRO" in nombre_archivo.upper() else "PREDECTIVO"

        # Agregar el DataFrame a la lista
        lista_df.append(df)


    except Exception as e:
        print(f"Error al procesar {nombre_archivo}: {e}")




# Unir todos los DataFrames en uno solo
if lista_df:
    df_total = pd.concat(lista_df, ignore_index=True)
    df_total["primer_nombre"] = df_total["nombre_contacto"].str.split().str[0]
    
      
    fechaMaximo = obtener_ultimafecha(columnaFecha="FechaLlamada",
                                      host="72.29.120.6",
                                      database="dtcxcomm_CELEX",
                                      table="historicollamadas",
                                      user="dtcxcomm_felipe",
                                      password="ywjd.@jV8y}g")
    
    
#       CARGA BASE ENTRADA
    dfEntrada = pd.read_csv(rutaSalida+"BasesEntradas.csv", encoding="utf-8")


    #CARGA DE EL DATA FRAME GENERO
    dfGeneros = pd.read_csv(rutaGenero, encoding="latin1")
    dfPreHistorio = pd.merge(dfGeneros, df_total, how="right", on="primer_nombre")
    dfPreHistorio= dfPreHistorio.drop(columns=["primer_nombre"])
    dfPreHistorio["Estatus"]= dfPreHistorio["Estatus"].str.replace("Â", "", regex=False).str.strip()
    dfPreHistorio["fecha_ultima_llamada"] = pd.to_datetime(dfPreHistorio["fecha_ultima_llamada"], errors='coerce')
    
    
    
    #CARGA DE EL DATA FRAME QUINCENA
    dfPreHistorio["Quincena"] =  dfPreHistorio["fecha_ultima_llamada"].apply(obtener_quincena)
    
    
    #CARGA DE EL DATA FRAME LADA
    dfPreHistorio["LADA"] =  dfPreHistorio["telefono1"].apply(obtener_LADA)

    #CARGA DE EL DATA FRAME 4 DIGITOS
    dfPreHistorio["ultimoDigito"] =  dfPreHistorio["telefono1"].apply(obtener_4_digitos)
    
    #CARGA DE EL DATA FRAME SERIE
    dfPreHistorio["SERIE"] =  dfPreHistorio["telefono1"].apply(obtener_series)

    #CARGA DE EL DATA FRAME SERIE
    dfPreHistorio["estatusFinal"] =  dfPreHistorio.apply(obtener_estatus_general, axis=1)

    #CARGA DE EL DATA FECHA LLAMADA
    dfPreHistorio["FechaLlamada"] =  dfPreHistorio["fecha_ultima_llamada"].dt.strftime('%Y-%m-%d')

    #CARGA DE EL DURACION
    dfPreHistorio['Duracion'] = dfPreHistorio['Duracion'].apply(convertir_a_hora)
    
    #CLASIFICAR CONTACTO
    dfPreHistorio["Contacto"] =  dfPreHistorio.apply(obtener_ClasificarContacto, axis=1)
    #CLASIFICAR CONTACTO
    dfPreHistorio["Turno"] =  dfPreHistorio.apply(obtener_turno, axis=1)
    
    #CARGA DE EL CONTEO
    dfConteo = extraer_y_contar_telefonos(ruta)
    dfPreHistorio = pd.merge(dfPreHistorio, dfConteo, how="right", on="telefono1")





    #CARGA DE EL REGISTROS DE BASE
    contar_registros_y_actualizar_excel(rutaBaseSubir) 
    dfRegistros = pd.read_excel(rutaBases+"\\basesSubir.xlsx")
    dfPreHistorio = pd.merge(dfPreHistorio, dfRegistros, how="left", on="clave_bd")

   
    #NUEVA COLUMNA MOTIVO_GENERAL
    dfPreHistorio['Motivo_general'] = dfPreHistorio.apply(lambda row: row['Estatus'] if pd.isnull(row['motivo']) else row['motivo'], axis=1)
    
    dfPreHistorio= dfPreHistorio.drop(columns="uniqueid")
      
        
    #ORDENAS
    orden_deseado = ['nombre_contacto', 'telefono1', 'cuenta','planActual',  
                     'fechaAdendum','fechaAlta','planIdeal','marca','modelo',
                     'adendum','modalidad','tipolista' ,'idcliente' ,'fecha_ultima_llamada',
                     'motivo','motivo1','motivo2','fecha_nextcall','intento','telefono_ultimo_contacto',
                     'clave_bd','Estatus','login','DiasRenovacion','NumEmpleado','comentario','Duracion',
                     'tipoMarcacion','conteo','estatusFinal','Motivo_general','SERIE','LADA','ultimoDigito','GENERO',
                     'Quincena','registros','FechaLlamada','Contacto','dv_dnid']
        
    dfPreHistorio = dfPreHistorio[orden_deseado]
    
      
    #RENOMBRAR
    dfPreHistorio.columns = ['NombreContacto', 'telefono1', 'cuenta', 'planActual', 
                             'fechaAdendum', 'fechaAlta',
    'planIdeal', 'marca', 'modelo', 'adendum', 'modalidad', 'tipolista', 'idcliente',
    'fechaUltimaLLamada', 'motivo', 'motivo1', 'motivo2', 'fechaNextCall', 'intento',
    'telefonoUltimoContacto', 'claveBD', 'Estatus', 'login', 'DiasRenovacion', 'NumEmpleado',
    'comentario', 'Duracion', 'tipoMaracion', 'Repetidos', 'estatusFinal', 'motivoGeneral',
    'SERIE', 'CLAVE', 'ultimoDigito', 'Genero', 'Quincena', 'RegistrosBD', 'FechaLlamada','Contacto','dv_dnid']

    

    
    

    # CONVERTIR FORMATOS
    dfPreHistorio['FechaLlamada'] = pd.to_datetime(dfPreHistorio['FechaLlamada'], errors='coerce')
    dfPreHistorio['motivo1'] = dfPreHistorio['motivo1'].apply(quitar_acentos)
    dfPreHistorio['NombreContacto'] = dfPreHistorio['NombreContacto'].apply(quitar_acentos)




    #FILTROS
    fecha_inicio = pd.to_datetime('2025-01-01') 
    fecha_fin = pd.to_datetime('2026-12-31') 
    fecha_inicioSQL = fechaMaximo    
    dfPreHistorioCSV = dfPreHistorio[(dfPreHistorio['FechaLlamada'] >= fecha_inicio) & (dfPreHistorio['FechaLlamada'] <= fecha_fin)]
    
    dfPreHistorio = dfPreHistorio.sort_values("fechaUltimaLLamada", ascending=False)
    dfHistoricoSQL = dfPreHistorio[(dfPreHistorio['FechaLlamada'] >= fecha_inicioSQL) & (dfPreHistorio['FechaLlamada'] <= fecha_fin)]
    dfHistoricoSQL.sort_values("fechaUltimaLLamada", ascending=False, inplace=True)
    dfPreHistorioCSV.sort_values("fechaUltimaLLamada", ascending=False, inplace=True)
    #RUTA PARA EXCEL
    dfPreHistorioCSV.to_csv(rutaBaseOrigianl+"historicoLlamadas.csv", index=False, encoding="utf-8")
    dfPreHistorioCSV.to_csv (rutaSalidaLlamadasCopia, index=False, encoding="utf-8-sig")      
    dfPreHistorioCSV.to_csv(rutaBaseOrigianl+"historicoLlamadas.csv", index=False, encoding="utf-8")
    
    
    #RUTA PARA MYSQL
    dfHistoricoSQL.to_csv(rutaSalida+"historicoLlamadas.csv", index=False, encoding="utf-8")
    
    
    
    
    



















# Ruta base donde se guardarán los CSV
rutaBaseContactos = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\HISTORICO\base de datos"

dfContacto = dfPreHistorio.copy()
 #Crear columnas auxiliares de año y mes
dfContacto["Año"] = dfContacto["FechaLlamada"].dt.year
dfContacto["Mes"] = dfContacto["FechaLlamada"].dt.month_name(locale='es_ES').str.lower()

# Obtener mes y año actual
hoy = datetime.today()
mes_actual = hoy.month
año_actual = hoy.year



# Filtrar solo registros del mes y año actual
dfContacto_mes_actual = dfContacto[
    (dfContacto["FechaLlamada"].dt.month == mes_actual) &
    (dfContacto["FechaLlamada"].dt.year == año_actual)
]



columnas_a_selecciona=[
        "NombreContacto",
        "telefono1",
        "fechaUltimaLLamada",
        "motivo",
        "motivo1",
        "motivo2",
        "claveBD",
        "login",
        "Duracion",
        "Contacto",
        "Año",
        "Mes"
    ]
    
    
    
    
dfContacto = dfContacto[columnas_a_selecciona]



dfContacto.sort_values("fechaUltimaLLamada", ascending=False, inplace=True)


dfContactados=dfContacto[["telefono1","Contacto","fechaUltimaLLamada"]]






















import os
import pandas as pd

# Ruta del archivo principal donde se concentran los contactos
ruta_csv_contactos = os.path.join(os.environ.get("USERPROFILE", r"C:\Users\ANALISTA_CC"), "Desktop", "contactos.csv")

# Iterar por año y mes
for (anio, mes), df_mes in dfContacto.groupby(["Año", "Mes"]):
    # Filtrar solo los que son CONTACTO
    df_mes = df_mes[df_mes["Contacto"].str.upper() == "CONTACTO"]

    # Saltar si no hay registros de contacto ese mes
    if df_mes.empty:
        print(f"⚠️ Sin registros de CONTACTO en {anio}-{mes}")
        continue

    # Convertir a datetime
    df_mes["fechaUltimaLLamada"] = pd.to_datetime(
        df_mes["fechaUltimaLLamada"], errors="coerce", dayfirst=True
    )

    # Si el archivo general existe, lo cargamos
    if os.path.exists(ruta_csv_contactos):
        

        df_contactos_existente = pd.read_csv(ruta_csv_contactos, encoding="utf-8-sig")

        # Asegurar conversión de fecha
        if "fechaUltimaLLamada" in df_contactos_existente.columns:
            df_contactos_existente["fechaUltimaLLamada"] = pd.to_datetime(
                df_contactos_existente["fechaUltimaLLamada"], errors="coerce", dayfirst=True
            )

        # Crear clave única (teléfono + fecha)
        df_contactos_existente["clave"] = (
            df_contactos_existente["telefono1"].astype(str)
            + "_"
            + df_contactos_existente["fechaUltimaLLamada"].astype(str)
        )
        df_mes["clave"] = (
            df_mes["telefono1"].astype(str) + "_" + df_mes["fechaUltimaLLamada"].astype(str)
        )

        # Filtrar solo nuevos registros
        df_nuevos = df_mes[~df_mes["clave"].isin(df_contactos_existente["clave"])]

        # Concatenar y guardar
        df_actualizado = pd.concat([df_contactos_existente, df_nuevos], ignore_index=True)
    else:
        # Si no existe, usamos df_mes directamente
        df_actualizado = df_mes.copy()
        df_nuevos = df_mes.copy()


    # Eliminar columna auxiliar
    df_actualizado.drop(columns=["clave"], inplace=True, errors="ignore")


    df_actualizado.sort_values("fechaUltimaLLamada", ascending=False, inplace=True)

    # Guardar CSV consolidado (escritura atomica: primero a un temporal y
    # luego se reemplaza, para no dejar el archivo a medias si el proceso
    # se interrumpe o OneDrive lo sincroniza a mitad del guardado)
    ruta_temporal = ruta_csv_contactos + ".tmp"
    df_actualizado.to_csv(ruta_temporal, index=False, encoding="utf-8-sig")
    

    os.replace(ruta_temporal, ruta_csv_contactos)

    print(f"✅ {len(df_mes)} CONTACTOS procesados | Nuevos agregados: {len(df_nuevos)}")




import os

# Asegurar columnas Año y Mes correctas
dfContacto["Año"] = dfContacto["Año"].astype('Int64')  # permite NA
dfContacto["Mes"] = dfContacto["Mes"].astype(str).str.strip()

# Crear carpeta si no existe
os.makedirs(rutaBaseContactos, exist_ok=True)

# Mostrar resumen antes de guardar (debug)
print("Grupos a guardar:")
print(dfContacto.groupby(["Año","Mes"]).size())

# Guardar cada grupo en su archivo
for (anio, mes), df_mes in dfContacto.groupby(["Año", "Mes"]):
    try:
        nombre_archivo = f"{int(anio)}{mes}.csv"     # ej. 2025marzo.csv
    except Exception:
        nombre_archivo = f"{anio}_{mes}.csv"
    ruta_guardado = os.path.join(rutaBaseContactos, nombre_archivo)




    # Guardar
    df_mes.to_csv(ruta_guardado, index=False, encoding='utf-8-sig')
    print(f"✅ Guardado: {ruta_guardado} ({len(df_mes)} registros)")









