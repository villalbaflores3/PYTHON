import pandas as pd
from office365.runtime.auth.authentication_context import AuthenticationContext
from office365.sharepoint.client_context import ClientContext
import os
import numpy as np
from openpyxl import load_workbook
from openpyxl.worksheet.table import Table, TableStyleInfo
from office365.runtime.client_request_exception import ClientRequestException


# === PARTE 1: Cargar CSV y obtener folios inactivos ===
ruta_salida = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\SHAREPOINT"
archivoHitorico = os.path.join(ruta_salida, "historicoCancelaciones.csv")
archivoFoliosEliminar = os.path.join(ruta_salida, "FoliosEliminar.csv")


# === PARTE 2: Conexión a SharePoint ===
site_url = "https://celexmx.sharepoint.com/sites/CCMASIVO-MesaPB"
username = "fvillalba@celex.com"
password = "35$.+%GvEh6n1" 
list_name = "SeguimientosFolios"



columnas_requeridas = ["Folio", "Fecha", "resultado", "Created"]



# === AUTENTICACIÓN Y LECTURA DE SHAREPOINT ===
ctx_auth = AuthenticationContext(site_url)
if not ctx_auth.acquire_token_for_user(username, password):
    raise Exception("Error de autenticación")

ctx = ClientContext(site_url, ctx_auth)
sp_list = ctx.web.lists.get_by_title(list_name)

batch_size = 2000
skip_token = None
items_totales = []

while True:
    list_items = sp_list.items.top(batch_size)
    if skip_token:
        list_items = list_items.skip_token(skip_token)

    ctx.load(list_items)
    ctx.execute_query()

    # Guardar batch actual en lista temporal
    items_lote = [item.properties for item in list_items]
    items_totales.extend(items_lote)

    # Obtener siguiente skip_token
    skip_token = getattr(list_items, 'skip_token_value', None)
    if not skip_token:
        break  # No hay más datos





# Convertir la lista completa en DataFrame
df_sharepoint = pd.DataFrame(items_totales)


# Selección de columnas requeridas
columnas_requeridas = ["Folio", "Fecha", "habilitao", "Created", "Id", "Telefono", "AreaDestino"]
df_sharepoint = df_sharepoint[columnas_requeridas]

print(df_sharepoint.head(5))

# Validación de columna 'Id'
if "Id" not in df_sharepoint.columns:
    raise ValueError("⚠️ La columna 'Id' no existe en df_sharepoint")

# Si ya existe el archivo, cargarlo para actualizar
if os.path.exists(archivoHitorico):
    df_historico = pd.read_csv(archivoHitorico, encoding="utf-8")

    # Convertir Id a string en ambos
    df_historico["Id"] = df_historico["Id"].astype(str)
    df_sharepoint["Id"] = df_sharepoint["Id"].astype(str)

    # Eliminar duplicados por Id en el histórico
    df_historico_actualizado = df_historico[~df_historico["Id"].isin(df_sharepoint["Id"])]

    # Unir con datos nuevos
    df_final = pd.concat([df_historico_actualizado, df_sharepoint], ignore_index=True)
else:
    df_final = df_sharepoint.copy()

# Guardar histórico actualizado
os.makedirs(ruta_salida, exist_ok=True)
df_final.to_csv(archivoHitorico, index=False, encoding="utf-8")

print(f"✅ Archivo actualizado con éxito en:\n{archivoHitorico}")
print(f"Total registros descargados: {len(df_sharepoint)}")


# Convertir habilitao a numérico (por si acaso viene como string)
df_final["habilitao"] = pd.to_numeric(df_final["habilitao"], errors="coerce").fillna(0).astype(int)





# --- Crear archivo FoliosEliminar.csv ---
# Agrupar por Folio para identificar los que *solo tienen habilitao = 0*
folios_solo_0 = df_final.groupby("Folio")["habilitao"].sum()
folios_solo_0 = folios_solo_0[folios_solo_0 == 0].index.tolist()



# Filtrar registros con esos folios
df_folios_eliminar = df_final[df_final["Folio"].isin(folios_solo_0)]




# Guardar como FoliosEliminar.csv
df_folios_eliminar.to_csv(archivoFoliosEliminar, index=False, encoding="utf-8")
print(f"🗑️ Archivo generado con folios a eliminar:\n{archivoFoliosEliminar}")
print(f"Total folios eliminables: {len(folios_solo_0)}")





folios_a_borrar = df_folios_eliminar["Folio"].unique()
print(f"🔍 Eliminando {len(folios_a_borrar)} folios de SharePoint...")

for folio in folios_a_borrar:
    try:
        # Filtra en SharePoint por Folio
        items = sp_list.items.filter(f"Folio eq '{folio}'").get().execute_query()

        for item in items:
            print(f"🗑️ Eliminando ID={item.properties['ID']} Folio={folio}")
            item.delete_object()
        ctx.execute_query()

    except ClientRequestException as e:
        print(f"❌ Error al eliminar folio {folio}: {e}")
    except Exception as ex:
        print(f"❌ Excepción en folio {folio}: {ex}")

