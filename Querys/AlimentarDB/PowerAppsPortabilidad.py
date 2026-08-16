import os
import pandas as pd
import numpy as np
from openpyxl import load_workbook
from openpyxl.worksheet.table import Table, TableStyleInfo
from office365.sharepoint.client_context import ClientContext
from office365.runtime.auth.authentication_context import AuthenticationContext




list_name = "FoliosPortabilidad"
# --- Configura tu entorno ---
site_url = "https://celexmx.sharepoint.com/sites/CCMASIVO-MesaPB/"
username = "fvillalba@celex.com"
password = "35$.+%GvEh6n1" 
# Usa método seguro para almacenar credenciales




# Columnas que quieres conservar en el Lista
columnas_requeridas = [
    "Folio",
    "Fecha",
    "resultado",
    "Created"
]


# === Autenticación ===
ctx_auth = AuthenticationContext(site_url)
if ctx_auth.acquire_token_for_user(username, password):
    ctx = ClientContext(site_url, ctx_auth)
    sp_list = ctx.web.lists.get_by_title(list_name)

    # Descargar todos los registros
    items = []
    next_skiptoken = None

    while True:
        list_items = sp_list.items.top(2000)
        if next_skiptoken:
            list_items = list_items.skip_token(next_skiptoken)

        ctx.load(list_items)
        ctx.execute_query()

        for item in list_items:
            items.append(item.properties)

        if list_items.has_next:
            next_skiptoken = list_items.skip_token_value
        else:
            break

    # DataFrame con todos los registros
    dflistSeguimientoFolios = pd.DataFrame(items)
    #dflistSeguimientoFolios= dflistSeguimientoFolios[columnas_requeridas]
    #dflistSeguimientoFolios = dflistSeguimientoFolios.rename(columns={"FolioWish": "folioFiltrado"})
    #dflistSeguimientoFolios["folioFiltrado"] =dflistSeguimientoFolios["folioFiltrado"].astype(int)
        
    print(sp_list)
    print("Total de registros descargados:", len(dflistSeguimientoFolios))






# Archivo de entrada y salida
archivoPortabiliad = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\Portabilidad.csv"
rutaSalida = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\CC MASIVO-Mesa PB - Documentos\FOLIOS"


os.makedirs(rutaSalida, exist_ok=True)
archivo_salida = os.path.join(rutaSalida, "PowerAppsPortabilidad.xlsx")



# Leer CSV
df = pd.read_csv(archivoPortabiliad, encoding="utf-8")
df = df[df["EstatusWish"].str.contains("RECHAZADO", case=False, na=False)]

df["habilitado"] = 1

#df = pd.merge( df, dflistSeguimientoFolios ,  how="left", left_on="FolioWish", right_on="folioFiltrado")




def contar_dias_naturales(fecha_inicio, fecha_fin):
    if pd.isna(fecha_inicio) or pd.isna(fecha_fin):
        return np.nan
    return (fecha_fin - fecha_inicio).days + 1
hoy = pd.to_datetime('today').normalize()

# Si f es string, conviértelo dentro del lambda
df['dias_trascurrridos'] = df['Fecha'].apply(
    lambda f: contar_dias_naturales(pd.to_datetime(f), hoy) - 1 if pd.notna(f) else np.nan
)

#df= df[df["folioFiltrado"].isnull()]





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
tabla = Table(displayName="TablaPowerAppsPortabilidad", ref=table_range)
estilo = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True, showColumnStripes=False)
tabla.tableStyleInfo = estilo
ws.add_table(tabla)
# Guardar cambios
wb.save(archivo_salida)




