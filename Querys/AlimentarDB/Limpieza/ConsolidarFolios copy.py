import os
import pandas as pd

# Ruta donde están tus archivos CSV
ruta = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\files2"

# Columnas que quieres conservar
columnas_deseadas = [
    "Nombre",
    "Email",
    "REGION",
    "TAGS",
    "TYPE"
]




# Lista para almacenar los DataFrames
lista_df = []

# Recorrer todos los archivos en la carpeta
for archivo in os.listdir(ruta):
    if archivo.endswith(".csv"):
        ruta_archivo = os.path.join(ruta, archivo)
        
        try:
            df = pd.read_csv(ruta_archivo, encoding='utf-8', low_memory=False)
            
            # Filtrar columnas (solo las que existan en el archivo)
            columnas_existentes = [col for col in columnas_deseadas if col in df.columns]
            df = df[columnas_existentes]
            
            lista_df.append(df)
            print(f"✔ Archivo cargado: {archivo}")
        
        except Exception as e:
            print(f"❌ Error en {archivo}: {e}")

# Unir todos los DataFrames
if lista_df:
    df_final = pd.concat(lista_df, ignore_index=True)
    
    # Guardar archivo final
    salida = os.path.join(ruta, "consolidado.csv")
    df_final.to_csv(salida, index=False, encoding='utf-8-sig')
    
    print(f"\n✅ Archivo consolidado generado en:\n{salida}")
else:
    print("⚠ No se encontraron archivos válidos")
    
    
    