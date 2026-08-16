import pandas as pd
import glob
import os
from Funciones import *
from datetime import time




# Ruta del directorio donde están los archivos
ruta            = str(LOCAL_CELEX / "HISTORICO - Documentos" / "ASISTENCIA") + "\\"
rutaGenero      = str(LOCAL_CELEX / "HISTORICO - Documentos" / "CATALOGOS" / "GENEROS.csv")
rutaBaseSubir   = str(LOCAL_CELEX / "HISTORICO - Documentos" / "BASES PARA SUBIR")
rutaBases       = str(ONEDRIVE / "PYTHON" / "Querys")
rutaSalida      = str(ONEDRIVE / "historicoLlamadas") + "\\"
rutaEjecutivos  = str(LOCAL_CELEX / "CC MASIVO - CC MASIVO") + "\\"
rutaBaseOrigianl= str(LOCAL_CELEX / "HISTORICO - Documentos" / "ASISTENCIA" / "base de datos") + "\\"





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

    fechaMaximo = obtener_ultimafecha(columnaFecha="Dia",
                                      host="72.29.120.6",
                                      database="dtcxcomm_CELEX",
                                      table="asistencia",
                                      user="dtcxcomm_felipe",
                                      password="ywjd.@jV8y}g")
   
    


    print(fechaMaximo)
    #COLUMNA RETRASO (umbral: 1 min después de hora de entrada)
    df_total["RETRASO"] = df_total["ENTRADA"].apply(evaluar_retraso)

    #COLUMNA LLEGO_TARDE: 1 si llegó 11 min o más tarde según su hora de turno
    _min_entrada = df_total["ENTRADA"].apply(lambda x: x.total_seconds() / 60 if pd.notnull(x) else None)
    _hora        = (_min_entrada // 60).fillna(-1).astype(int)
    _retraso     = _min_entrada.where(_hora >= 12, _min_entrada - 540)   # T1: desde 9:00 (540 min)
    _retraso     = _retraso.where(_hora < 12,  _min_entrada - 840)        # T2: desde 14:00 (840 min)
    df_total["LLEGO_TARDE"] = (_retraso.fillna(0) >= 12).astype(int)

    #COLUMNA NO_RETARDO - se calcula acumulado por agente más adelante (placeholder)
    df_total["NO_RETARDO"] = 0

    #COLUMNA TIEMPO_RETRASO (minutos de retraso respecto a hora de inicio de turno)
    df_total["TIEMPO_RETRASO"] = df_total.apply(calcular_tiempo_retraso, axis=1)

    #COLUMNA TIEMPO_PAGADO (minutos compensados: T1 extra tras 14:00 / T2 anticipación ≥10 min, tope 300 min)
    df_total["TIEMPO_PAGADO"] = df_total.apply(calcular_tiempo_pagado, axis=1).clip(upper=300)

    #COLUMNA TIPO_PAGO: clasifica si el tiempo pagado cubre una falta (>4h) o un retardo
    df_total["TIPO_PAGO"] = df_total["TIEMPO_PAGADO"].apply(
        lambda x: "POR FALTA" if pd.notnull(x) and x > 240
                  else ("POR RETARDO" if pd.notnull(x) and x > 0 else None)
    )

    df_total['ENTRADA'] = df_total['ENTRADA'].apply(lambda x: str(x).split()[-1] if pd.notnull(x) else None)
    df_total['SALIDA'] = df_total['SALIDA'].apply(lambda x: str(x).split()[-1] if pd.notnull(x) else None)



    #FILTRO SOLO AGENTES ACTIVOS
    ejecutivos.rename(columns={"Login":"AGENTE"}, inplace=True)
    columnas_ejecutivos = ejecutivos[["AGENTE","Activo"]]     
    df_total =  pd.merge(df_total ,columnas_ejecutivos , how="left", on="AGENTE")
    dfAsistencia = df_total [ df_total["Activo"] ==1]



    #FILTRO  DE FECHAS  
    fecha_inicio = pd.to_datetime('2025-05-01')
    fecha_final = pd.to_datetime('2026-12-31')                
    dfAsistencia = dfAsistencia.copy()
    dfAsistencia['DIA'] = pd.to_datetime(dfAsistencia['DIA'], dayfirst=True, errors='coerce')

    #NO_RETARDO: en el día de pago muestra cuántos retardos cubrió ese pago (reinicia cada mes)
    grupos_procesados = []
    for agente, grupo in dfAsistencia.groupby('AGENTE'):
        grupo = grupo.sort_values('DIA').copy()
        grupo['NO_RETARDO'] = 0
        pendientes = []   # minutos de retardo pendientes
        mes_actual = None
        for idx, fila in grupo.iterrows():
            mes = (fila['DIA'].year, fila['DIA'].month) if pd.notnull(fila['DIA']) else None
            if mes != mes_actual:
                mes_actual = mes
                pendientes = []
            # 1) Acumular el retardo de hoy primero
            if fila['LLEGO_TARDE'] == 1 and pd.notnull(fila['TIEMPO_RETRASO']) and fila['TIEMPO_RETRASO'] > 0:
                pendientes.append(float(fila['TIEMPO_RETRASO']))
            # 2) Aplicar el pago (puede cubrir retardos anteriores + el de hoy)
            pagado = float(fila['TIEMPO_PAGADO']) if pd.notnull(fila['TIEMPO_PAGADO']) else 0
            if pagado > 0:
                disponible = pagado
                sin_pagar = []
                nr = 0
                for r_min in pendientes:
                    if disponible + 10 >= r_min:   # ±10 min de tolerancia
                        disponible -= r_min
                        nr += 1
                    else:
                        sin_pagar.append(r_min)
                pendientes = sin_pagar
                grupo.at[idx, 'NO_RETARDO'] = nr
        grupos_procesados.append(grupo)
    dfAsistencia = pd.concat(grupos_procesados, ignore_index=True)

    #COLUMNA TIPO_PAGO: "FALTA" si pagó >4h y le faltó al menos un día en el mes, "RETARDO" en otro caso
    dfAsistencia['_mes_str'] = dfAsistencia['DIA'].dt.to_period('M').astype(str)
    # Días únicos trabajados por cualquier agente en ese mes (proxy de días laborables)
    dias_laborables = dfAsistencia.groupby('_mes_str')['DIA'].transform(lambda x: x.dt.date.nunique())
    # Días únicos que asistió este agente en ese mes
    dias_agente    = dfAsistencia.groupby(['AGENTE','_mes_str'])['DIA'].transform(lambda x: x.dt.date.nunique())
    tiene_falta    = dias_agente < dias_laborables

    dfAsistencia['TIPO_PAGO'] = None
    mask_pago    = dfAsistencia['TIEMPO_PAGADO'].fillna(0) > 0
    mask_falta   = mask_pago & tiene_falta & (dfAsistencia['TIEMPO_PAGADO'] > 240)
    mask_retardo = mask_pago & ~mask_falta
    dfAsistencia.loc[mask_falta,   'TIPO_PAGO'] = 'FALTA'
    dfAsistencia.loc[mask_retardo, 'TIPO_PAGO'] = 'RETARDO'
    dfAsistencia = dfAsistencia.drop(columns='_mes_str')

    f_filtrado = dfAsistencia[(dfAsistencia['DIA'] >= fecha_inicio) & (dfAsistencia['DIA'] <= fecha_final)]
    f_filtradoSQL = dfAsistencia[(dfAsistencia['DIA'] >= fechaMaximo) & (dfAsistencia['DIA'] <= fecha_final)]
    f_filtradoSQL = f_filtradoSQL.drop(columns="Activo")
    

     #PREPARACION , ELI"""  """MINCACION Y ORDENAMIENTO 
    f_filtrado= f_filtrado.drop(columns="Activo")    
    f_filtrado.columns = ['DIA', 'AGENTE', 'Nombre', 'PrimerApellido',
                             'SegundoApellido', 'ENTRADA', 'SALIDA', 'RETRASO', 'LLEGO_TARDE',
                             'NO_RETARDO', 'TIEMPO_RETRASO', 'TIEMPO_PAGADO', 'TIPO_PAGO']

    #CARGA SQL
    f_filtradoSQL.to_csv(rutaSalida+"asistencia.csv", index=False, encoding="utf-8")

    #CARGA CSV
    f_filtrado.to_csv(rutaBaseOrigianl+"asistencia.csv", index=False, encoding="utf-8")




else:
    print("No se cargó ningún archivo válido.")

    