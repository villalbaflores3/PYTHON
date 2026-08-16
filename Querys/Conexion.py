import pymysql
import pymysql.cursors
import csv
import pandas as pd





csv_file_path ="C:/Users/ANALISTA_CC/OneDrive - CELULAR EXPRESS SA DE CV/historicoLlamadas/pnn_Publico.csv"
cleaned_csv_path = "archivopnn_Publico.csv"


df = pd.read_csv(csv_file_path, encoding='ISO-8859-1')  # Cambia la codificación si es necesario
df.to_csv(cleaned_csv_path, index=False, encoding='utf-8')



table_name = 'historicollamadas'




try:

    # Establecer conexión
    connection = pymysql.connect(
        host="72.29.120.6",          # Ejemplo: "localhost" o una IP
        user="dtcxcomm_felipe",           # Usuario de la base de datos
        password="ywjd.@jV8y}g",    # Contraseña del usuario
        database="dtcxcomm_CELEX"  # Nombre de la base de datos
    )






    # Crear un cursor para realizar consultas
    with connection.cursor() as cursor:
        with open(cleaned_csv_path, newline='', encoding='utf-8') as csvfile:
            csv_reader = csv.reader(csvfile)
            headers = next(csv_reader)  # Leer encabezados del CSV
           
            placeholders = ', '.join(['%s'] * len(headers))
            sql = "delete from historicollamadas where telefono1 >0"



        # Insertar cada fila del CSV en la tabla
            for row in csv_reader:
                cursor.execute(sql, row)

        # Confirmar los cambios en la base de datos
        connection.commit()
        print("Datos importados con éxito.")

except pymysql.MySQLError as e:

    print("Error de importar", e)

finally:
    # Cerrar conexión
    if connection:
        connection.close()
        print("Conexión cerrada")
