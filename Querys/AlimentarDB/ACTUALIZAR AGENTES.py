import csv
import mysql.connector
import pandas as pd
from openpyxl import load_workbook
import pandas as pd


# Configuración de la base de datos
DB_CONFIG = {
    "host": "72.29.120.6",           # Cambia por tu host
    "user": "dtcxcomm_felipe",       # Usuario de la base de datos
    "password": "ywjd.@jV8y}g",      # Contraseña
    "database": "dtcxcomm_CELEX"     # Nombre de la base de datos
}

# Nombre de la tabla donde se actualizarán/insertarán los datos
TABLE_NAME = "agentes"

EXCEL_FILE = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\CC MASIVO - CC MASIVO\Call Center CC2.xlsx"
HOJA = "EJECUTIVOS"
NOMBRE_TABLA = "Tabla1"




def leer_excel_tabla(excel_file, hoja, nombre_tabla, columnas_a_omitir=None):
    """
    Lee una tabla de Excel definida por nombre (por ejemplo 'Tabla1') sin usar pandas,
    y devuelve una lista de diccionarios. Permite omitir columnas.
    """
    wb = load_workbook(excel_file, data_only=True)
    ws = wb[hoja]

    if nombre_tabla not in ws.tables:
        raise ValueError(f"No se encontró la tabla '{nombre_tabla}' en la hoja '{hoja}'")

    # Obtener el rango de la tabla (por ejemplo 'A1:D50')
    rango = ws.tables[nombre_tabla].ref
    celdas = rango.split(":")
    min_col = ws[celdas[0]].column
    min_row = ws[celdas[0]].row
    max_col = ws[celdas[1]].column
    max_row = ws[celdas[1]].row



    # Leer encabezados
    encabezados = [ws.cell(row=min_row, column=col).value for col in range(min_col, max_col + 1)]

    # Si no se pasa lista de columnas, crear lista vacía
    columnas_a_omitir = columnas_a_omitir or []

    # Leer datos como lista de diccionarios
    datos = []
    for fila in range(min_row + 1, max_row + 1):
        fila_dict = {}
        for i, col in enumerate(range(min_col, max_col + 1)):
            clave = encabezados[i]
            if clave in columnas_a_omitir:  # 👈 Saltar columnas no deseadas
                continue
            valor = ws.cell(row=fila, column=col).value
            fila_dict[clave] = valor
        datos.append(fila_dict)

    return datos




def actualizar_base_datos(datos):
    """Actualiza o inserta datos en la base de datos."""
    try:
        conexion = mysql.connector.connect(**DB_CONFIG)
        cursor = conexion.cursor()

        for fila in datos:
            login = fila["Login"]  # Se asume que "login" es la columna clave
            columnas = list(fila.keys())  # Columnas del CSV
            valores = list(fila.values())  # Valores del CSV

            # Verificar si el usuario ya existe en la base de datos
            cursor.execute(f"SELECT COUNT(*) FROM {TABLE_NAME} WHERE login = %s", (login,))
            existe = cursor.fetchone()[0]

            if existe:
                # Si existe, actualizar los datos
                set_clause = ", ".join([f"{col} = %s" for col in columnas])
                query = f"UPDATE {TABLE_NAME} SET {set_clause} WHERE login = %s"
                cursor.execute(query, valores + [login])
                print(f"Usuario {login} actualizado.")
            else:
                # Si no existe, insertar como nuevo registro
                columnas_str = ", ".join(columnas)
                valores_placeholders = ", ".join(["%s"] * len(valores))
                query = f"INSERT INTO {TABLE_NAME} ({columnas_str}) VALUES ({valores_placeholders})"
                cursor.execute(query, valores)
                print(f"Usuario {login} insertado.")

        # Confirmar cambios
        conexion.commit()

    except mysql.connector.Error as e:
        print("Error en la base de datos:", e)

    finally:
        cursor.close()
        conexion.close()

def main():
    """Ejecuta la actualización de la base de datos con los datos del archivo Excel."""
    try:
        datos = leer_excel_tabla(EXCEL_FILE, HOJA, NOMBRE_TABLA, columnas_a_omitir=["Antiguedad","WISH","LIMPIEZA","ss","UBICADO"])  # Omite la columna "ID"
        if datos:
            actualizar_base_datos(datos)
        else:
            print("La tabla de Excel está vacía o no tiene datos válidos.")
    except Exception as e:
        print("Error al leer la tabla de Excel:", e)


if __name__ == "__main__":
    main()
