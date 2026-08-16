import os
from openpyxl import Workbook

ruta_txt = r"C:\Users\FELIPE\Desktop\concetrad\TXT"

wb = Workbook()
ws = wb.active

estructuras = {}

for archivo in os.listdir(ruta_txt):

    if not archivo.lower().endswith(".txt"):
        continue

    ruta = os.path.join(ruta_txt, archivo)

    nombre = os.path.splitext(archivo)[0]
    identificador = nombre.split("_")[-1] if "_" in nombre else nombre

    # Si ya existe este identificador, lo omitimos
    if identificador in estructuras:
        continue

    with open(ruta, "r", encoding="utf-8", errors="ignore") as f:
        encabezados = f.readline().strip().split("|")

    estructuras[identificador] = encabezados

fila = 1

for identificador, encabezados in sorted(estructuras.items()):

    ws.cell(fila, 1, "Archivo")
    ws.cell(fila + 1, 1, "Núm.")
    ws.cell(fila + 2, 1, "Campos")

    for col, campo in enumerate(encabezados, start=2):
        ws.cell(fila, col, identificador)
        ws.cell(fila + 1, col, col - 1)
        ws.cell(fila + 2, col, campo)

    fila += 4

salida = r"C:\Users\FELIPE\Desktop\concetrad\Estructuras_Unificadas.xlsx"

wb.save(salida)
wb.close()

print("Generado:", salida)