import os
import pandas as pd
import numpy as np
from openpyxl import load_workbook
from openpyxl.worksheet.table import Table, TableStyleInfo
from office365.sharepoint.client_context import ClientContext
from office365.runtime.auth.authentication_context import AuthenticationContext
from office365.sharepoint.listitems.collection import ListItemCollection
from urllib.parse import urlparse, parse_qs
import msal
from office365.sharepoint.client_context import ClientContext








# Autoridad y scopes
authority = f"https://login.microsoftonline.com/{tenant_id}"
scopes = [f"{site_url}/.defauldt"]

# === Autenticación delegada ===
app = msal.PublicClientApplication(client_id=client_id, authority=authority)

# Flujo interactivo: abre navegador para login
print("🔑 Abriendo navegador para login...")
result = app.acquire_token_interactive(scopes=scopes)

if "access_token" not in result:
    print("❌ Falló la autenticación")
    exit()

print("✅ Autenticación exitosa.")

# === Conectar a SharePoint con token ===
ctx = ClientContext(site_url).with_access_token(result["access_token"])
sp_list = ctx.web.lists.get_by_title(list_name)

# 📥 Descargar elementos (paginación incluida)
all_items = []
next_token = None
page = 1

while True:
    paged_items = sp_list.items.top(2000)
    if next_token:
        paged_items.skip_token(next_token)

    ctx.load(paged_items)
    ctx.execute_query()

    for item in paged_items:
        all_items.append(item.properties)

    print(f"✅ Página {page} - {len(paged_items)} registros")
    page += 1

    if hasattr(paged_items, 'paging_info') and paged_items.paging_info:
        next_token = paged_items.paging_info.get('NextSkipToken')
    else:
        break

# 🧾 Convertir a DataFrame
dflistSeguimientoFolios = pd.DataFrame(all_items)
print(f"\n✅ Total de registros descargados: {len(dflistSeguimientoFolios)}")




# Ruta del CSV histórico
csv_path = "C:\\Users\\ANALISTA_CC\\CELULAR EXPRESS SA DE CV\\HISTORICO - Documentos\\SHAREPOINT\\seguimientosFolios.csv"

   
    
    # Leer CSV histórico existente si hay
if os.path.exists(csv_path):
    df_csv = pd.read_csv(csv_path)
    ids_existentes = set(df_csv["ID"].astype(str))  # Ahora usamos ID
else:      
    df_csv = pd.DataFrame(columns=columnas_requeridas + ["ID"])  # Aseguramos que tenga la columna ID
    ids_existentes = set()




# Filtrar nuevos registros: que tengan ID no existente
dflist_filtrado = dflistSeguimientoFolios[~dflistSeguimientoFolios["ID"].astype(str).isin(ids_existentes)]



# Seleccionar solo columnas requeridas + ID
columnas_csv = columnas_requeridas + ["ID"]
df_nuevos = dflist_filtrado[columnas_csv].copy()


print("Nuevos registros a agregar al CSV:", len(df_nuevos))


# Agregar nuevos registros al CSV si hay
if not df_nuevos.empty:
    df_actualizado = pd.concat([df_csv, df_nuevos], ignore_index=True)
    df_actualizado.to_csv(csv_path, index=False)
    print("CSV histórico actualizado con nuevos registros.")
else:
    print("No hay registros nuevos para agregar al CSV.")










# Archivo de entrada y salida
archivo_excel = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\DRIVE\ACTIVACIONES.xlsx"
rutaSalida = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\CC MASIVO-Mesa PB - Documentos\FOLIOS"

os.makedirs(rutaSalida, exist_ok=True)
archivo_salida = os.path.join(rutaSalida, "PowerAppsInicio.xlsx")
archivo_salidaAsesores = os.path.join(rutaSalida, "Vendedores.xlsx")



# Leer Excel
df = pd.read_excel(archivo_excel, sheet_name="WISH")
dflistSeguimientoFolios.columns = dflistSeguimientoFolios.columns.str.strip()  # elimina espacios


dflistSeguimientoFolios.columns = dflistSeguimientoFolios.columns.str.strip()

print(dflistSeguimientoFolios.columns.tolist())
dflistSeguimientoFolios = dflistSeguimientoFolios[["Folio","Telefono","AreaDestino","habilitao","Id","FechaDestino"]]
dflistSeguimientoFolios.to_csv(rutaSalida+"seguimientosFolios.csv", index=False, encoding="utf-8")


dflistSeguimientoFolios = dflistSeguimientoFolios.rename(columns={"Folio": "folioFiltrado"})
dflistSeguimientoFolios["folioFiltrado"] =dflistSeguimientoFolios["folioFiltrado"].astype(int)
df = pd.merge( df, dflistSeguimientoFolios ,  how="left", left_on="FolioWish", right_on="folioFiltrado")



# Columnas requeridas
columnas_deseadas = [
    "FolioWish", "Fecha", "EstatusWish", "Estatus_Activacion", "Nombre_Cliente", "NumeroCelular", "Fecha_Activacion",'Nombre_Vendedor',
    "BASE.Nomina", "BASE.Fecha Recepcion", "BASE.PUNTO ENTREGA", "BASE.Observaciones","folioFiltrado"
]


df = df[columnas_deseadas]



# Renombrar columnas
df.rename(columns={
    "Estatus_Activacion": "EstatusActivacion",
    "BASE.Fecha Recepcion": "BASEFechaRecepcion",
    "BASE.PUNTO ENTREGA": "BASEPUNTOENTREGA",
    "BASE.Observaciones": "Observaciones",
    "BASE.Usuario": "Usuario"
}, inplace=True)


def excel_num_to_iso8601(x):
    try:
        if pd.isna(x):
            return None
        if isinstance(x, (pd.Timestamp, pd._libs.tslibs.timestamps.Timestamp)):
            return x.strftime('%Y-%m-%dT%H:%M:%S')
        if isinstance(x, (int, float)):
            dt = pd.to_datetime('1899-12-30') + pd.to_timedelta(x, unit='D')
            return dt.strftime('%Y-%m-%dT%H:%M:%S')
        else:
            dt = pd.to_datetime(x)
            return dt.strftime('%Y-%m-%dT%H:%M:%S')
    except Exception as e:
    
        return None




# Aplica esta función a tus columnas que vienen en formato numérico
df['Fecha_Activacion'] = df['Fecha_Activacion'].apply(excel_num_to_iso8601)
df['BASEFechaRecepcion'] = df['BASEFechaRecepcion'].apply(excel_num_to_iso8601)
df['Fecha'] = df['Fecha'].apply(excel_num_to_iso8601)








# Convertir columnas a datetime
#df["BASEFechaRecepcion"] = pd.to_datetime(df["BASEFechaRecepcion"], errors='coerce')
#df["Fecha"] = pd.to_datetime(df["Fecha"], errors='coerce')
#df["Fecha_Activacion"] = pd.to_datetime(df["Fecha_Activacion"], errors='coerce')
df["destino"] = 0
df["habilitado"] = 1






# Filtrar filas
df["Fecha"] = pd.to_datetime(df["Fecha"])

df
dfFoliosTotal=  df[df["Fecha"] >= "2025/06/01"]
dfFoliosTotal = dfFoliosTotal[~dfFoliosTotal["EstatusActivacion"].str.contains("ACTIVADO", case=False, na=False)]
dfFoliosTotal = dfFoliosTotal[~dfFoliosTotal["EstatusWish"].str.contains("CERRADO|CANCELADO|RECHAZADO|NC", case=False, na=False)]
dfFoliosTotal= dfFoliosTotal[dfFoliosTotal["folioFiltrado"].isnull()]




df = df[df["EstatusActivacion"].str.contains("ACTIVADO", case=False, na=False)]
df = df[~df["EstatusWish"].str.contains("CERRADO|CANCELADO|RECHAZADO|NC", case=False, na=False)]
df= df[df["folioFiltrado"].isnull()]


print(dfFoliosTotal.head(5))




# Función para contar días sin domingos
def contar_dias_sin_domingos(fecha_inicio, fecha_fin):
    if pd.isna(fecha_inicio):
        return np.nan
    return sum((fecha_inicio + pd.to_timedelta(i, unit='d')).weekday() != 6
               for i in range((fecha_fin - fecha_inicio).days + 1))


def contar_dias_naturales(fecha_inicio, fecha_fin):
    if pd.isna(fecha_inicio) or pd.isna(fecha_fin):
        return np.nan
    return (fecha_fin - fecha_inicio).days + 1




df["FechaFiltrado"] = pd.to_datetime(df["Fecha_Activacion"])
df=df[df["FechaFiltrado"] >="2025/01/01"]







asesores = df[["Nombre_Vendedor"]].drop_duplicates()
nuevo_registro = pd.DataFrame({"Nombre_Vendedor": ["TODOS"]})
asesores = pd.concat([nuevo_registro, asesores], ignore_index=True)

df = pd.concat([df, dfFoliosTotal], ignore_index=True)



hoy = pd.to_datetime('today').normalize()
# Si f es string, conviértelo dentro del lambda
df['Dias_sin_domingos'] = df['Fecha_Activacion'].apply(
    lambda f: contar_dias_naturales(pd.to_datetime(f), hoy) - 1 if pd.notna(f) else np.nan
)




# Categorías de dias 
df["EstadoEntrega"] = "REVISION" 
df["categoria"] = np.select(
    [df['Dias_sin_domingos'] <= 5, df['Dias_sin_domingos'] < 15],
    ['Reciente', 'Por Vencer'],
    default='Mayor a 15 dias'
)


print(str(df["Fecha"].max()) + " folios")
print(str(df["Fecha"].min()) + " folios")




# Guardar a Excel con formato PowerApps
with pd.ExcelWriter(archivo_salida, engine='xlsxwriter', datetime_format='yyyy-mm-dd hh:mm:ss') as writer:
    df.to_excel(writer, index=False, sheet_name='Datos')


# Abrir archivo con openpyxl para agregar tabla
wb = load_workbook(archivo_salida)
ws = wb.active

# Definir rango tabla
max_row = ws.max_row
max_col = ws.max_column
col_letter = ws.cell(row=1, column=max_col).column_letter
table_range = f"A1:{col_letter}{max_row}"



# Crear tabla con estilo
tabla = Table(displayName="TablaPowerApps", ref=table_range)
estilo = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True, showColumnStripes=False)
tabla.tableStyleInfo = estilo
ws.add_table(tabla)
# Guardar cambios
wb.save(archivo_salida)








# Guardar a Excel asesores
with pd.ExcelWriter(archivo_salidaAsesores, engine='xlsxwriter') as writer:
    asesores.to_excel(writer, index=False, sheet_name='Datos')

    
# Abrir archivo con openpyxl para agregar tabla
wb = load_workbook(archivo_salidaAsesores)
ws = wb.active

# Definir rango tabla
max_row = ws.max_row
max_col = ws.max_column
col_letter = ws.cell(row=1, column=max_col).column_letter
table_range = f"A1:{col_letter}{max_row}"



# Crear tabla con estilo
tabla = Table(displayName="TablaPowerApps", ref=table_range)
estilo = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True, showColumnStripes=False)
tabla.tableStyleInfo = estilo
ws.add_table(tabla)
# Guardar cambios
wb.save(archivo_salidaAsesores)
