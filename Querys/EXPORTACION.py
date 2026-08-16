import pymysql
import csv

# Configuración de la conexión a la base de datos
db_config = {
    "host": "72.29.120.6",           # Cambia por tu host
    "user": "dtcxcomm_felipe",       # Usuario de la base de datos
    "password": "ywjd.@jV8y}g",      # Contraseña
    "database": "dtcxcomm_CELEX"     # Nombre de la base de datos
}




# Ruta del archivo CSV de salida
output_csv_path = "C:/Users/ANALISTA_CC/OneDrive - CELULAR EXPRESS SA DE CV/historicoLlamadas/ExportedDataC.csv"



# Consulta SQL para extraer los datos
query ="SELECT Telefono, COUNT( telefono)AS CONTADOR FROM entradasBD GROUP BY Telefono ORDER BY CONTADOR DESC;"





try:
    # Conectar a la base de datos
    connection = pymysql.connect(**db_config)
    with connection.cursor() as cursor:
        # Ejecutar la consulta
        cursor.execute(query)
        
        # Obtener los nombres de las columnas
        column_names = [desc[0] for desc in cursor.description]
        
        # Obtener todos los registros
        rows = cursor.fetchall()
        
        # Exportar los datos al archivo CSV
        with open(output_csv_path, mode='w', newline='', encoding='utf-8') as csv_file:
            writer = csv.writer(csv_file)
            
            # Escribir los encabezados en el archivo
            writer.writerow(column_names)
            
            # Escribir las filas de datos
            writer.writerows(rows)
        
        print(f"Datos exportados correctamente a {output_csv_path}")



except Exception as e:
    print(f"Error al exportar datos: {e}")

finally:
    if connection:
        connection.close()



