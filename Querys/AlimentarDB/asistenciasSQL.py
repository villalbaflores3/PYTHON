import csv
import mysql.connector


# Configura los nombres de archivo
csv_file = 'C:/Users/ANALISTA_CC/OneDrive - CELULAR EXPRESS SA DE CV/historicoLlamadas/asistencia.csv'   # Nombre del archivo CSV
sql_file = 'INSERT.sql'  # Nombre del archivo de salida

# Configura el nombre de la tabla y las columnas
table_name = 'asistencia'  # Cambia por el nombre de tu tabla
columns = [
    'Dia', 'Agente', 'Nombre', 'PrimerApellido', 'segundoApellido', 'Entrada',
    'Salida', 'Retraso']



# Abre el archivo CSV y genera el archivo SQL
try:
    with open(csv_file, 'r', encoding='utf-8-sig', newline='') as csvfile, open(sql_file, 'w', encoding='utf-8') as sqlfile:
        reader = csv.DictReader(csvfile)

        if not reader.fieldnames:
            raise ValueError("El archivo CSV no contiene encabezados.")

        reader.fieldnames = [header.strip() for header in reader.fieldnames]
        csv_columns = {header.casefold(): header for header in reader.fieldnames}
        missing_columns = [
            column for column in columns if column.casefold() not in csv_columns
        ]
        if missing_columns:
            raise ValueError(
                "Faltan columnas requeridas en el CSV: "
                + ", ".join(missing_columns)
            )
        
        # Escribe el encabezado SQL
        sqlfile.write(f"USE dtcxcomm_CELEX;\n\n")  # Cambia por el nombre de tu base de datos
        sqlfile.write(f"USE dtcxcomm_CELEX;\n\n")  # Cambia por el nombre de tu base de datos
        sqlfile.write(f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES\n")
        
        
        
        
        # Genera los valores de cada fila
        rows = []
        for row in reader:
            # Escapa comillas simples en los valores y maneja valores vacíos como NULL
            selected_values = [
                row[csv_columns[column.casefold()]] or '' for column in columns
            ]
            escaped_row = [
                "'" + value.replace("'", "''") + "'" if value.strip() else 'NULL'
                for value in selected_values
            ]
            rows.append(f"({', '.join(escaped_row)})")
        
        
        # Escribe las filas en el archivo SQL
        sqlfile.write(",\n".join(rows) + ";\n")
        print(f"Archivo SQL generado correctamente: {sql_file}")




except Exception as e:
    print(f"Error: {e}")

# Configura la conexión a tu base de datos MySQL
config = {
    'user': 'dtcxcomm_felipe',        # Tu usuario de MySQL
    'password': 'ywjd.@jV8y}g', # Tu contraseña de MySQL
    'host': '72.29.120.6',         # Dirección del servidor MySQL
    'database': 'dtcxcomm_CELEX' # Nombre de la base de datos
}
# Archivo SQL a cargar
sql_file = 'INSERT.sql'





try:
    # Conexión a MySQL
    connection = mysql.connector.connect(**config)
    cursor = connection.cursor()

    # Leer el archivo SQL
    with open(sql_file, 'r', encoding='utf-8') as file:
        sql_script = file.read()



    # Dividir y ejecutar cada sentencia SQL
    for statement in sql_script.split(';'):
        statement = statement.strip()
        if statement:  # Ignorar líneas vacías
            cursor.execute(statement)
            connection.commit()
            
            
    print("Archivo SQL cargado correctamente en la base de datos.")

except mysql.connector.Error as err:
    print(f"Error: {err}")

finally:
    if cursor:
        cursor.close()
    if connection:
        connection.close()









