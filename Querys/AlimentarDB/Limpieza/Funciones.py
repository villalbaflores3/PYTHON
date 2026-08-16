# mis_funciones.py
import pandas as pd
import numpy as np
from datetime import time
from datetime import datetime, timedelta
import pandas as pd
import glob
import os
import unicodedata
import mysql.connector
from datetime import datetime
from pathlib import Path as _Path
_UP = _Path(os.environ.get("USERPROFILE", r"C:\Users\ANALISTA_CC"))
ONEDRIVE    = _Path(os.environ.get("OneDriveCommercial") or os.environ.get("OneDrive") or
                    str(_UP / "OneDrive - CELULAR EXPRESS SA DE CV"))
LOCAL_CELEX = _UP / "CELULAR EXPRESS SA DE CV"

def obtener_quincena(fecha):
    if pd.isna(fecha):
        return None  # evita error si la fecha es NaT
    mes = fecha.month
    dia = fecha.day
    if dia <= 15:
        return mes * 2 - 1  # primera quincena
    else:
        return mes * 2      # segunda quincena


    
def obtener_LADA(telefono):
    telefono = str(telefono)
    lada =  telefono[:2]
    if lada=="55" or lada=="56":   
        
        return  lada
    else: 
            
        return telefono[:3]


def obtener_4_digitos(telefono):
    telefono = str(telefono)
    return  telefono[-4:]
    


def obtener_series(telefono):
    telefono = str(telefono)
    lada =  telefono[:2]
    if lada=="55" or lada=="56":   
        
        return telefono[2:6]
    else:
    
        return telefono[3:6]
    
    
     

def obtener_estatus_general(row):
    estatus = row.get("Estatus", "")
    motivo = row.get("motivo", "")
    estatus = estatus.strip().upper() if isinstance(estatus, str) else ""
    motivo = motivo.strip().upper() if isinstance(motivo, str) else ""

    if estatus == "VENTA":
        return "VENTA"
    elif motivo in ["CONTACTO", "CONTACTO EFECTIVO"]:
        return "CONTACTADO"
    elif motivo == "ABANDONO":
        return "ABANDONO"
    else:
        return "SIN CONTACTO"
    



import pandas as pd






def obtener_ClasificarContacto(row, debug=False):
    estatus = str(row.get("Estatus", "")).strip().upper()
    motivo = str(row.get("motivo", "")).strip().upper()
    motivo1 = str(row.get("motivo1", "")).strip().upper()
    duracion = str(row.get("Duracion", "")).strip()

    # --- Convertir duración a segundos ---
    def duracion_a_segundos(valor):
        try:
            parts = valor.split(":")
            parts = [int(p) for p in parts]

            if len(parts) == 3:      # H:M:S
                h, m, s = parts
            elif len(parts) == 2:    # M:S
                h = 0; m, s = parts
            elif len(parts) == 1:    # S
                h = 0; m = 0; s = parts[0]
            else:
                return 0

            return h * 3600 + m * 60 + s
        except:
            return 0

    total_segundos = duracion_a_segundos(duracion)

    if debug:
        print(f"DEBUG -> estatus:{estatus}, motivo:{motivo}, motivo1:{motivo1}, "
              f"duracion:{duracion}, segs:{total_segundos}")

    # 0) ⚠ Nueva regla: BUZON siempre es NO CONTACTO
    if motivo1 == "BUZON":
        return "NO CONTACTO"

    # 1) Si es venta, siempre es CONTACTO
    if estatus == "VENTA":
        return "CONTACTO"

    # 2) Reglas específicas según duración
    motivos_duracion = {
        "USUARIO PIDE VOLVER A MARCAR/REPROGRAMACION",
        "REPROGRAMACION AUTOMATICA/OTRO",
        "CORTA LLAMADA NO PERMITE DAR INFORMACION",
    }

    if motivo1 in motivos_duracion:
        return "CONTACTO" if total_segundos > 60 else "NO CONTACTO"

    # 3) Regla general por motivo
    causas_no_contacto = {
        "NO CONTESTA USUARIO",
        "CORTA LLAMADA NO PERMITE DAR INFORMACION",
        "NO ENLAZA LLAMADA",
    }

    if motivo in {"CONTACTO", "CONTACTO EFECTIVO"} and motivo1 not in causas_no_contacto:
        return "CONTACTO"

    # 4) Por defecto
    return "NO CONTACTO"







    
def convertir_a_hora(td):
    if pd.isnull(td):
        return None
    # Convertir string a timedelta primero
    td = pd.to_timedelta(td)
    return (datetime.min + td).time()


def formatear_tiempo(td):
    if pd.isnull(td):
        return None
    total_segundos = int(td.total_seconds())
    horas, resto = divmod(total_segundos, 3600)
    minutos, segundos = divmod(resto, 60)
    return f"{horas:02}:{minutos:02}:{segundos:02}"







def obtener_ultimafecha(columnaFecha, host, database, table, user, password):
    try:
        # Conexión a la base de datosdatos
        conn = mysql.connector.connect(
            host=host,
            user=user,
            password=password,
            database=database
        )
        cursor = conn.cursor()

        # Consulta SQL para obtener la fecha más reciente
        query = f"SELECT MAX({columnaFecha}) FROM {table};"
        cursor.execute(query)
        resultado = cursor.fetchone()

        # Verificar si hay un resultado válido
        if resultado and resultado[0]:
            ultima_fecha = resultado[0]
            # Sumar un día
            siguiente_fecha = ultima_fecha + timedelta(days=1)
            # Formatear como aaaa/mm/dd
            return siguiente_fecha.strftime('%Y/%m/%d')
        else:
            return None  # No hay fechas en esa columna

    except Exception as e:
        print("Error:", e)
        return None
    finally:
        if 'cursor' in locals():
            cursor.close()
        if 'conn' in locals():
            conn.close()



def extraer_y_contar_telefonos(ruta_archivos, hoja="DatosOUT"):
    # Buscar todos los archivos .xlsx en la ruta especificada
    archivos = glob.glob(os.path.join(ruta_archivos, "*.xlsx"))
    
    # Lista para acumular los DataFrames
    lista_df = []



    for archivo in archivos:
        try:
            # Leer la hoja especificada del archivo Excel
            df = pd.read_excel(archivo, sheet_name=hoja)

            # Verificar si la columna 'Telefono' existe en el DataFrame
            if 'telefono1' in df.columns:
                lista_df.append(df[['telefono1']])
            else:
                print(f"Advertencia: La columna 'Telefono' no se encontró en {archivo}.")
        except Exception as e:
            print(f"Error al procesar el archivo {archivo}: {e}")

    # Concatenar todos los DataFrames en uno solo
    if lista_df:
        df_concatenado = pd.concat(lista_df, ignore_index=True)


        # Contar las ocurrencias únicas en la columna 'Telefono'
        conteo = df_concatenado['telefono1'].value_counts().reset_index()
        conteo.columns = ['telefono1', 'conteo']


        return conteo
    else:
        print("No se encontraron archivos válidos o la columna 'Telefono' no está presente en los archivos.")
        return pd.DataFrame(columns=['telefono1', 'conteo'])
    
    
    
    

def contar_registros_y_actualizar_excel(ruta_carpeta, hoja="Agregar", archivo_excel="basesSubir.xlsx"):
  
    # Buscar todos los archivos .xlsx en la ruta especificada
    archivos = glob.glob(os.path.join(ruta_carpeta, "*.xlsx"))
    
    # Lista para almacenar los resultados
    resultados = []

    # Leer el archivo Excel existente si existe
    if os.path.exists(archivo_excel):
        df_existente = pd.read_excel(archivo_excel)
        archivos_existentes = df_existente['clave_bd'].tolist()
    else:
        df_existente = pd.DataFrame(columns=['clave_bd', 'registros'])
        archivos_existentes = []

    for archivo in archivos:
        # Obtener el nombre del archivo sin la ruta y sin la extensión
        nombre_archivo = os.path.splitext(os.path.basename(archivo))[0]

        # Omitir si el archivo ya está registrado
        if nombre_archivo in archivos_existentes:
            continue

        try:
            # Leer la hoja especificada del archivo Excel
            df = pd.read_excel(archivo, sheet_name=hoja)
            # Contar el número de registros (filas) en el DataFrame
            num_registros = len(df)
        except Exception as e:
            print(f"Error al procesar el archivo {archivo}: {e}")
            num_registros = None  # En caso de error, asignar None

        # Agregar el resultado a la lista
        resultados.append({'clave_bd': nombre_archivo, 'registros': num_registros})

    # Crear un DataFrame con los nuevos resultados
    df_nuevos = pd.DataFrame(resultados)

    # Concatenar con el DataFrame existente y eliminar posibles duplicados
    df_actualizado = pd.concat([df_existente, df_nuevos], ignore_index=True)
    df_actualizado.drop_duplicates(subset='clave_bd', keep='first', inplace=True)


    # Guardar el DataFrame actualizado en el archivo Excel
    df_actualizado.to_excel(archivo_excel, index=False)

    return 0






def evaluar_retraso(entrada):
    if pd.isnull(entrada):
        return None

    # Convertir timedelta a time (hora del día)
    hora_time = (datetime.min + entrada).time()

    hora = hora_time.hour
    minuto = hora_time.minute
    segundo = hora_time.second

    entrada_num = hora + (minuto / 60) + (segundo / 3600)
    diferencia = (hora - entrada_num) * 60

    if hora in [9, 14]:
        if diferencia < -1:
            return "RETRASO"
    return None


def evaluar_no_retardo(row):
    entrada = row['ENTRADA']
    salida  = row['SALIDA']

    if pd.isnull(entrada):
        return None

    hora_entrada = (datetime.min + entrada).time()

    # T1 (turno 9am-2pm): NO_RETARDO si sale más de 7 min después de 14:00
    if hora_entrada.hour < 12:
        if pd.isnull(salida):
            return 0
        hora_salida = (datetime.min + salida).time()
        return 1 if hora_salida > time(14, 7) else 0

    # T2 (turno 2pm-7pm): NO_RETARDO si llega más de 7 min antes de 14:00 (< 13:53)
    return 1 if hora_entrada < time(13, 53) else 0




def evaluar_llego_tarde(entrada):
    if pd.isnull(entrada):
        return 0

    hora_time = (datetime.min + entrada).time()
    min_entrada = hora_time.hour * 60 + hora_time.minute + hora_time.second / 60

    # T1 (turno 9am): llego tarde si retraso >= 11 min
    if hora_time.hour < 12:
        return 1 if (min_entrada - 9 * 60) >= 11 else 0

    # T2 (turno 14:00): llego tarde si retraso >= 11 min
    return 1 if (min_entrada - 14 * 60) >= 11 else 0


def calcular_tiempo_retraso(row):
    entrada = row['ENTRADA']
    if pd.isnull(entrada):
        return None

    h = (datetime.min + entrada).time()
    min_entrada = h.hour * 60 + h.minute + h.second / 60

    # T1: turno 9am → retraso desde 9:00
    if h.hour < 12:
        retraso = min_entrada - 9 * 60
    else:
        # T2: turno 14:00 → retraso desde 14:00
        retraso = min_entrada - 14 * 60

    return max(0, round(retraso)) if retraso > 1 else 0


def calcular_tiempo_pagado(row):
    entrada = row['ENTRADA']
    salida  = row['SALIDA']

    if pd.isnull(entrada):
        return None

    h_entrada = (datetime.min + entrada).time()

    # T1 (turno 9am-2pm): tiempo pagado = minutos después de 14:00 en SALIDA
    if h_entrada.hour < 12:
        if pd.isnull(salida):
            return 0
        h_salida = (datetime.min + salida).time()
        min_salida = h_salida.hour * 60 + h_salida.minute + h_salida.second / 60
        pagado = min_salida - 14 * 60
        return max(0, round(pagado))

    # T2 (turno 2pm-7pm): tiempo pagado = minutos antes de 14:00 en ENTRADA (mín 10 min)
    min_entrada = h_entrada.hour * 60 + h_entrada.minute + h_entrada.second / 60
    pagado = 14 * 60 - min_entrada
    return max(0, round(pagado)) if pagado >= 10 else 0


def obtener_diferencia(row):
    entrada = row['HoraEntrada']
    salida = row['HoraSalida']
    
    if pd.isnull(entrada) or pd.isnull(salida):
        return None  # Manejar valores nulos
    
    # Combinar con una fecha ficticia para crear objetos datetime
    fecha_ficticia = datetime(1900, 1, 1)
    dt_entrada = datetime.combine(fecha_ficticia, entrada)
    dt_salida = datetime.combine(fecha_ficticia, salida)
    
    # Calcular la diferencia
    delta = dt_salida - dt_entrada
    
    # Si la diferencia es negativa, asumir que la salida es al día siguiente
    if delta.total_seconds() < 0:
        dt_salida += timedelta(days=1)
        delta = dt_salida - dt_entrada
    
    # Calcular la duración en horas y redondear a un decimal
    duracion_horas = round(delta.total_seconds() / 3600, 1) *60
    return duracion_horas



def obtener_edad(curp):
    try:
        # Extraer la fecha de nacimiento del CURP (posiciones 5 a 10)
        fecha_str = curp[4:10]  # AAMMDD
        anio = int(fecha_str[:2])
        mes = int(fecha_str[2:4])
        dia = int(fecha_str[4:6])
        
        # Determinar el siglo (si es mayor al año actual, es 1900s; si no, 2000s)
        anio_actual = datetime.now().year % 100
        siglo = 1900 if anio > anio_actual else 2000
        anio += siglo
        
        fecha_nac = datetime(anio, mes, dia)
        hoy = datetime.today()
        
        edad = hoy.year - fecha_nac.year - ((hoy.month, hoy.day) < (fecha_nac.month, fecha_nac.day))
        return edad
    except:
        return None  # Si hay error, devolver None




def quitar_acentos(texto):
    if isinstance(texto, str):
        return ''.join(
            c for c in unicodedata.normalize('NFKD', texto)
            if not unicodedata.combining(c)
        )
    return texto





def clasificar_equipo(marca):
    if marca == "TELCEL":
        return "SIN EQUIPO"
    else:
        return "EQUIPO"
def obtener_turno(row):
    """
    Convierte la columna 'fecha_ultima_llamada' a datetime y determina el turno:
        1 -> si la hora es antes o igual a las 14:00
        2 -> si la hora es después de las 14:00
    """

    fecha_raw = row.get("fechaUltimaLLamada")

    # Intentar convertir a datetime (segura)
    try:
        fecha = pd.to_datetime(fecha_raw, errors="coerce")
    except Exception:
        fecha = pd.NaT

    # Si la conversión falló, devolver None
    if pd.isna(fecha):
        return None

    # Obtener hora y minuto
    hora = fecha.hour
    minuto = fecha.minute

    # Clasificar turno
    if hora < 14 or (hora == 14 and minuto == 0):
        return 1
    else:
        return 2


def clasificar_prioridad(estatus):
    estatus = str(estatus).upper()

    if "CERRADO" in estatus:
        return 1
    elif "ACTIVADO" in estatus:
        return 2
    elif "CANCELADO" in estatus:
        return 4
    else:
        return 3




def contar_dias_naturales(fecha_inicio, fecha_fin):
    if pd.isna(fecha_inicio) or pd.isna(fecha_fin):
        return np.nan
    return (fecha_fin - fecha_inicio).days + 1

def convertir_iccid_texto(df, columna="ICCID"):
    
    df[columna] = (
        df[columna]
        .fillna("")
        .astype(str)
        .str.replace(r"\.0$", "", regex=True)
        .str.strip()
    )

    return df


def leer_iccid_como_texto(archivo):
    """Lee el ICCID directamente de openpyxl para evitar conversión a float."""
    from openpyxl import load_workbook
    wb = load_workbook(archivo, read_only=True, data_only=True)
    ws = wb["Lista"]
    
    headers = [cell.value for cell in next(ws.iter_rows(max_row=1))]
    iccid_idx = headers.index("ICCID") if "ICCID" in headers else None
    
    iccid_map = {}  # {fila: valor_texto}
    if iccid_idx is not None:
        for i, row in enumerate(ws.iter_rows(min_row=2, values_only=False), start=2):
            cell = row[iccid_idx]
            val = cell.value
            if val is None:
                iccid_map[i] = ""
            elif isinstance(val, float):
                # Número guardado como número en Excel → convertir con Decimal para no perder dígitos
                from decimal import Decimal
                iccid_map[i] = str(Decimal(repr(val)).quantize(Decimal("1")))
            else:
                iccid_map[i] = str(val).strip()
    wb.close()
    return iccid_map


def limpiar_iccid(x):
    if pd.isna(x) or str(x).strip() in ("", "nan"):
        return ""
    s = str(x).strip()
    # Detectar notación científica (e.g. '8.95e+18')
    if "e" in s.lower() or "E" in s:
        from decimal import Decimal, InvalidOperation
        try:
            return str(Decimal(s).quantize(Decimal("1")))
        except InvalidOperation:
            return s
    # Quitar decimales residuales como '8952020925331235166.0'
    if s.endswith(".0"):
        return s[:-2]
    return s





def guardar_excel_iccid_texto(df, ruta):
    """Guarda Excel forzando la columna ICCID como texto para no perder dígitos."""
    from openpyxl.cell.cell import TYPE_STRING
    writer = pd.ExcelWriter(ruta, engine="openpyxl")
    df.to_excel(writer, index=False, sheet_name="Sheet1")
    ws = writer.sheets["Sheet1"]
    
    if "ICCID" in df.columns:
        col_idx = df.columns.get_loc("ICCID") + 1  # 1-based para openpyxl
        for row_idx in range(2, len(df) + 2):      # fila 1 = encabezado
            cell = ws.cell(row=row_idx, column=col_idx)
            val = df.iloc[row_idx - 2]["ICCID"]
            cell.value = str(val) if val not in (None, "", "nan") else ""
            cell.data_type = TYPE_STRING
            cell.number_format = "@"               # formato Texto en Excel
    writer.close()


def actualizar_hoja_datos_excel(df, ruta, hoja_datos="Sheet1"):
    """
    Actualiza solo `hoja_datos` de un libro Excel ya existente sin tocar las
    demas hojas (p. ej. tablas dinamicas armadas a mano en otra hoja como
    'ACTIVACIONES'), y refresca todas las tablas dinamicas del libro al terminar.

    Si el archivo no existe todavia, lo crea desde cero con guardar_excel_iccid_texto.
    Requiere Excel instalado (usa win32com); no sirve en un servidor sin Office.
    """
    if not os.path.exists(ruta):
        guardar_excel_iccid_texto(df, ruta)
        return

    import pythoncom
    import win32com.client

    ruta_abs = os.path.abspath(ruta)
    columnas = list(df.columns)
    col_iccid = columnas.index("ICCID") + 1 if "ICCID" in columnas else None  # 1-based

    def _valor_seguro_com(val):
        """Normaliza un valor a un tipo nativo que win32com pueda empacar en un VARIANT."""
        if val is None:
            return None
        if isinstance(val, (pd.Timestamp, np.datetime64)):
            ts = pd.Timestamp(val)
            return None if pd.isna(ts) else ts.to_pydatetime()
        if isinstance(val, pd.Timedelta):
            return val.to_pytimedelta()
        if isinstance(val, np.bool_):
            return bool(val)
        if isinstance(val, np.integer):
            return int(val)
        if isinstance(val, np.floating):
            f = float(val)
            return None if (f != f or f in (float("inf"), float("-inf"))) else f
        if isinstance(val, float) and (val != val or val in (float("inf"), float("-inf"))):
            return None
        if isinstance(val, str) and len(val) > 32000:
            return val[:32000]
        return val

    df_valores = df.astype(object).where(pd.notna(df), None)
    valores = df_valores.values.tolist()
    for fila in valores:
        for i, val in enumerate(fila):
            fila[i] = _valor_seguro_com(val)

    pythoncom.CoInitialize()
    excel = win32com.client.DispatchEx("Excel.Application")
    excel.Visible = False
    excel.DisplayAlerts = False
    try:
        wb = excel.Workbooks.Open(ruta_abs, UpdateLinks=False)
        try:
            try:
                ws = wb.Sheets(hoja_datos)
            except Exception:
                ws = wb.Sheets.Add()
                ws.Name = hoja_datos

            ws.Cells.Clear()
            ws.Range(ws.Cells(1, 1), ws.Cells(1, len(columnas))).Value = columnas

            if valores:
                n_filas, n_cols = len(valores), len(columnas)
                if col_iccid is not None:
                    # Forzar formato Texto ANTES de escribir para no perder el ICCID como numero
                    ws.Range(
                        ws.Cells(2, col_iccid), ws.Cells(1 + n_filas, col_iccid)
                    ).NumberFormat = "@"
                # Escribir en bloques: asignar un array 2D muy grande de una sola
                # vez al Range.Value puede exceder el limite de marshalling COM
                # de Excel (fuera de proceso) y lanzar OSError: [Errno 22]
                # Invalid argument.
                BLOQUE = 5000
                for inicio in range(0, n_filas, BLOQUE):
                    fin = min(inicio + BLOQUE, n_filas)
                    try:
                        ws.Range(
                            ws.Cells(2 + inicio, 1), ws.Cells(1 + fin, n_cols)
                        ).Value = valores[inicio:fin]
                    except OSError:
                        # No se pudo escribir el bloque completo: localizar la
                        # celda exacta que falla escribiendo fila por fila.
                        for offset, fila in enumerate(valores[inicio:fin]):
                            fila_excel = 2 + inicio + offset
                            try:
                                ws.Range(
                                    ws.Cells(fila_excel, 1), ws.Cells(fila_excel, n_cols)
                                ).Value = fila
                            except OSError as e:
                                detalle = ", ".join(
                                    f"col {j+1} ({columnas[j]!r})={val!r} [{type(val).__name__}]"
                                    for j, val in enumerate(fila)
                                )
                                raise OSError(
                                    f"No se pudo escribir la fila de datos {fila_excel} "
                                    f"(fila {inicio + offset} del DataFrame): {detalle}"
                                ) from e

            # Refrescar TODAS las tablas dinamicas del libro (p. ej. hoja ACTIVACIONES)
            wb.RefreshAll()
            excel.CalculateUntilAsyncQueriesDone()

            wb.Save()
        finally:
            wb.Close(False)
    finally:
        excel.Quit()
