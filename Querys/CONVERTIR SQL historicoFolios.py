import csv

# Configura los nombres de archivo
csv_file = 'C:/Users/ANALISTA_CC/OneDrive - CELULAR EXPRESS SA DE CV/historicoLlamadas/historicoFolios.csv'  # Nombre del archivo CSV
sql_file = 'INSERT.sql'  # Nombre del archivo de salida

# Configura el nombre de la tabla y las columnas
table_name = 'historicoFolios'  # Cambia por el nombre de tu tabla
columns = [
    'Trimestre', 'Folio', 'DivisionWish', 'SucursalWish', 'Region', 'Fecha',
   'Mes', 'Marca','Modelo' ,'categoria', 'Color', 'Cantidad', 'Precio', 'NumVendedor', 'Importe', 'FechaCorte', 'Tipo', 'RFC', 'NombreCliente',
   'Telefono', 'Genero','Curp',  'NombreVendedor', 'Plazo', 'Ticket', 'TipoVenta', 'Usuario', 'DescripcionPlan', 
   'PlanAnterior', 'SeccionEntrega', 'Equipo', 'FechaNacimiento', 'Edad','Etapa']





# Abre el archivo CSV y genera el archivo SQL
try:
    with open(csv_file, 'r', encoding='utf-8') as csvfile, open(sql_file, 'w', encoding='utf-8') as sqlfile:
        reader = csv.reader(csvfile)
        header = next(reader)  # Si tu CSV tiene encabezado, salta la primera fila
        
        # Escribe el encabezado SQL
        sqlfile.write(f"USE dtcxcomm_CELEX;\n\n")  # Cambia por el nombre de tu base de datos
        sqlfile.write(f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES\n")
        
        # Genera los valores de cada fila
        rows = []
        for row in reader:
            # Escapa comillas simples en los valores y maneja valores vacíos como NULL
            escaped_row = [f"'{value.replace("'", "''")}'" if value.strip() else 'NULL' for value in row]
            rows.append(f"({', '.join(escaped_row)})")
        
        
        # Escribe las filas en el archivo SQL
        sqlfile.write(",\n".join(rows) + ";\n")
        print(f"Archivo SQL generado correctamente: {sql_file}")

except Exception as e:
    print(f"Error: {e}")


