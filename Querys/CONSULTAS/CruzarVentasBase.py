import pandas as pd
import os

# Carpeta donde están los archivos CSV
carpeta = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\historicoLlamadas"


ArchivoWish = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\REPORTE\Ventas_Con_Vendedor.xlsx"
ArchivoWishExterno = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\historicoLlamadas\VentasLiverpool.csv"
historicoBases= r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\historicoLlamadas\BasesEntradas.csv"




# Cargar el archivo en un DataFrame
dfWish = pd.read_excel(ArchivoWish)
dfWishExterno = pd.read_csv(ArchivoWishExterno, encoding='utf-8')
historicoBases = pd.read_csv(historicoBases, encoding='utf-8')



columnas_seleccinadas_wish= [
    "NumeroCelular",
    "Marca",
    "Modelo",
    "Plan",
    "Nombre_Vendedor",
    "Fecha",
    "EstatusWish",
    "Mes"
]




#concentar ventas
dfWish=dfWish[columnas_seleccinadas_wish]
dfWishExterno=dfWishExterno[columnas_seleccinadas_wish]

dfTotal = pd.concat([dfWish, dfWishExterno], ignore_index=True)
print(dfTotal.head())





print(historicoBases)
#ordenar por fecha descendente
historicoBases.sort_values(by="FechaQuincena", ascending=False, inplace=True)
historicoBases=historicoBases.drop_duplicates(subset=["telefono1"], keep="first")
historicoBases= historicoBases.merge(dfTotal, how="left", left_on="telefono1", right_on="NumeroCelular")
historicoBases.to_csv(r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\CC2\recientes.csv", index=False, encoding='utf-8-sig')



