import pandas as pd
import os

# === CARGAR ARCHIVO ===
rutaOrigen = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\HISTORICO POR AGENTE\base de datos"
rutaSalida= r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\HISTORICO - Documentos\CC2"
archivo = os.path.join(rutaOrigen, "historicoAgentes.csv")
ruta_contactos = r"C:\Users\ANALISTA_CC\Desktop\contactos.csv"
ruta_salida = r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\historicoLlamadas\ResumenMotivos.csv"





df = pd.read_csv(archivo, encoding='latin-1')

# === ASEGURAR FORMATOS CORRECTOS ===
df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
df["HoraEntrada"] = pd.to_datetime(df["HoraEntrada"], errors="coerce")
df["HoraSalida"] = pd.to_datetime(df["HoraSalida"], errors="coerce")

# === CALCULAR HORAS REALES TRABAJADAS POR LOGIN ===
df["horasRealesDisponibles"] = (df["HoraSalida"] - df["HoraEntrada"]).dt.total_seconds() / 3600

# === AGRUPAR POR FECHA, GRUPO Y LOGIN ===
df_resumen = (
    df.groupby(["fecha", "DescripcionGrupo", "Login"])
    .agg(horas_reales_disponibles=("horasRealesDisponibles", "sum"))
    .reset_index()
)

# === CADA LOGIN TIENE 5 HORAS DISPONIBLES ===
df_resumen["horas_disponibles"] = 4.5

# === RESUMEN FINAL POR FECHA Y GRUPO ===
df_final = (
    df_resumen.groupby(["fecha", "DescripcionGrupo"])
    .agg(
        conteo_logins=("Login", "nunique"),
        horas_disponibles=("horas_disponibles", "sum"),
        horas_reales_disponibles=("horas_reales_disponibles", "sum")
    )
    .reset_index()
)

# === CALCULAR PORCENTAJE DE CUMPLIMIENTO ===
df_final["porcentaje_cumplimiento"] = (
    df_final["horas_reales_disponibles"] / df_final["horas_disponibles"] * 100
).round(2)

# === ORDENAR POR FECHA Y GRUPO ===
df_final = df_final.sort_values(["fecha", "DescripcionGrupo"])

print(df_final)




# === GUARDAR RESULTADOS A CSV SI ES NECESARIO ===
df_final.to_csv(rutaSalida +"/resumen_historico_agentes_grupo.csv")