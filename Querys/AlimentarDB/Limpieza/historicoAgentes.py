import pandas as pd
import glob
import os
from Funciones import *
from datetime import time



# Ruta del directorio donde están los archivos
ruta            = str(LOCAL_CELEX / "HISTORICO - Documentos" / "HISTORICO POR AGENTE")
rutaBaseSubir   = str(LOCAL_CELEX / "HISTORICO - Documentos" / "BASES PARA SUBIR")
rutaBases       = str(ONEDRIVE / "PYTHON" / "Querys")
rutaSalida      = str(ONEDRIVE / "historicoLlamadas") + "\\"
rutaEjecutivos  = str(LOCAL_CELEX / "CC MASIVO - CC MASIVO") + "\\"
rutaBaseOrigianl= str(LOCAL_CELEX / "HISTORICO - Documentos" / "HISTORICO POR AGENTE" / "base de datos") + "\\"




# Buscar todos los archivos .xlsx en esa ruta
archivos = glob.glob(os.path.join(ruta, "*.xlsx"))

ejecutivos = pd.read_excel(rutaEjecutivos + "Call Center CC2.xlsx", sheet_name= "EJECUTIVOS" )



# Lista para acumular DataFrames
lista_df = []

for archivo in archivos:
    nombre_archivo = os.path.splitext(os.path.basename(archivo))[0]

    try:
        # Leer la hoja "DatosOUT"
        df = pd.read_excel(archivo, sheet_name="DatosSKILL")
        # Agregar el DataFrame a la lista
        lista_df.append(df)
                    



    except Exception as e:
        print(f"Error al procesar {nombre_archivo}: {e}")



# Unir todos los DataFrames en uno solo
if lista_df:


    
    df_total = pd.concat(lista_df, ignore_index=True)    
      
    #FILTRO SOLO AGENTES ACTIVOS
    ejecutivos.rename(columns={"Login":"AGENTE"}, inplace=True)
    columnas_ejecutivos = ejecutivos[["AGENTE","Activo","Area"]]     
    df_total =  pd.merge(df_total ,columnas_ejecutivos , how="left", left_on="Login", right_on="AGENTE")
    df_total = df_total [  (df_total["Activo"] ==1) & (df_total["Area"] == "CC2")   ]

    df_total['HoraEntrada'] = df_total['HoraEntrada'].apply(formatear_tiempo)
    df_total['HoraSalida'] = df_total['HoraSalida'].apply(formatear_tiempo)
    df_total['Tiempo'] = df_total['Tiempo'].apply(formatear_tiempo)






    fechaMaximo = obtener_ultimafecha(columnaFecha="Fecha",
                                      host="72.29.120.6",
                                      database="dtcxcomm_CELEX",
                                      table="historicoagentes",
                                      user="dtcxcomm_felipe",
                                      password="ywjd.@jV8y}g")




    
    
    
    #AGREGAR DIFERENCIA  
    df_total['HoraEntrada'] = pd.to_datetime(df_total['HoraEntrada'], format='%H:%M:%S', errors='coerce').dt.time
    df_total['HoraSalida'] = pd.to_datetime(df_total['HoraSalida'], format='%H:%M:%S', errors='coerce').dt.time
    df_total['diferencia'] = df_total.apply(obtener_diferencia, axis=1)




    #PREPARACION , ELIMINCACION Y ORDENAMIENTO 
    columns= ["Activo","Clave","AGENTE","Tiempo"]
    df_total = df_total.drop(columns=columns)    





    #FILTRO  DE FECHAS  
    fecha_inicio = pd.to_datetime('2025-01-15')
    fecha_final = pd.to_datetime('2026-12-31')                
    df_total['fecha'] = pd.to_datetime(df_total['fecha'], dayfirst=True, errors='coerce')    
    f_filtrado = df_total[(df_total['fecha'] >= fecha_inicio) & (df_total['fecha'] <= fecha_final)]
    f_filtradoSQL = df_total[(df_total['fecha'] >= fechaMaximo) & (df_total['fecha'] <= fecha_final)]



    
    dfGrupo = (
        f_filtrado.groupby(['Login', 'DescripcionGrupo', 'fecha'], as_index=False)
        .agg({'diferencia': 'sum'})
    )


    
    
    
    
    print(fechaMaximo)    
    
    #CARGA DE EL DATA 
    f_filtradoSQL.to_csv(rutaSalida+"historicoAgentes.csv", index=False, encoding="utf-8")
    
    f_filtrado.to_csv(rutaBaseOrigianl+"historicoAgentes.csv", index=False, encoding="utf-8")
    
    dfGrupo.to_csv(rutaBaseOrigianl+"historico.csv", index=False, encoding="utf-8")
    

    
else:
    print("No se cargó ningún archivo válido.")

