import csv
import pymysql



  
# Configura los nombres de archivo
sql_file = 'INSERT.sql'  # Nombre del archivo de salida
csv_file = 'C:\\Users\\ANALISTA_CC\\OneDrive - CELULAR EXPRESS SA DE CV\\historicoLlamadas\\entradas\\CELEX_CAMBIO_EQUIPO_PLAN_20260901.csv'  # Nombre del archivo CSV




# Configura el nombre de la tabla y las columnas
table_name = 'entradasBD'  # Cambia por el nombre de tu tabla
columns = [
    'Nombre', 'Telefono', 'Cuenta', 'ClavePlanActual', 'DescripcionPlan', 'Marca',
    'Modelo', 'Tipolista', 'Plazo', 'FechaAdendum', 'MesesVencer', 'PlanIdeal', 'Adendum',
    'PlanSuperior', 'CostoRenta', 'UltimoTramite', 'FechaAlta', 'TipoPago', 'DDBB',
    'NombreArchivo', 'Estado', 'Municipio', 'FechaQuincena', 'SegmentoEmpresa', 'SegmentoRENTA',
    'SegmentoLISTA', 'SegmentoVENCE', 'SegmentoPlanHomologado', 'diasTermino', 'modalidad','Conteo','FechaCambioPlan','GbIncluidos'
]





# Leer CSV y generar SQL (solo para auditoría) + lista de filas para insertar
data_rows = []
try:
    with open(csv_file, 'r', encoding='latin1') as csvfile, open(sql_file, 'w', encoding='utf-8') as sqlfile:
        # Detectar separador automáticamente
        muestra = csvfile.read(4096)
        csvfile.seek(0)
        try:
            dialecto = csv.Sniffer().sniff(muestra, delimiters=',;\t|')
            delimitador = dialecto.delimiter
        except csv.Error:
            delimitador = ','
        print(f"Separador detectado: '{delimitador}'")

        reader = csv.reader(csvfile, delimiter=delimitador)

        # Saltar "sep=X" si está presente, luego el encabezado real
        primera = next(reader)
        if primera[0].strip().lower().startswith('sep='):
            next(reader)  # salta el encabezado real después de sep=X
        # si no había sep=X, primera ya era el encabezado → ya fue consumido

        sqlfile.write(f"USE dtcxcomm_CELEX;\n\n")
        sqlfile.write(f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES\n")

        sql_rows = []
        for row in reader:
            if len(row) != len(columns):
                print(f"  Fila ignorada (columnas: {len(row)}, esperadas: {len(columns)}): {row[:3]}...")
                continue
            values = [v if v.strip() else None for v in row]
            data_rows.append(tuple(values))
            escaped = [f"'{v.replace(chr(39), chr(39)*2)}'" if v.strip() else 'NULL' for v in row]
            sql_rows.append(f"({', '.join(escaped)})")

        sqlfile.write(",\n".join(sql_rows) + ";\n")
        print(f"Archivo SQL generado: {sql_file}  ({len(data_rows)} filas)")

except Exception as e:
    print(f"Error generando SQL: {e}")






# Configura la conexión a tu base de datos MySQL
config = {
    'user': 'dtcxcomm_felipe',        # Tu usuario de MySQL
    'password': 'ywjd.@jV8y}g',       # Tu contraseña de MySQL
    'host': '72.29.120.6',            # Dirección del servidor MySQL
    'database': 'dtcxcomm_CELEX'      # Nombre de la base de datos
}




connection = None
cursor = None
try:
    connection = pymysql.connect(
        host=config['host'],
        user=config['user'],
        password=config['password'],
        database=config['database'],
        charset='utf8mb4',
        autocommit=False
    )
    cursor = connection.cursor()

    placeholders = ', '.join(['%s'] * len(columns))
    sql_insert = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"

    cursor.executemany(sql_insert, data_rows)
    connection.commit()
    print(f"Insertadas correctamente: {len(data_rows)} filas.")

except pymysql.MySQLError as err:
    print(f"Error: {err}")
    if connection:
        connection.rollback()

finally:
    if cursor:
        cursor.close()
    if connection:
        connection.close()










    
