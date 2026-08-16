import os
import cv2
import pandas as pd
import threading
from tkinter import Tk, Button, Label, filedialog, StringVar
from tkinter import ttk
import sys

# Variables globales
carpeta = ""
estado = None
progress = None

def seleccionar_carpeta():
    global carpeta
    carpeta = filedialog.askdirectory(title="Selecciona carpeta con QR")
    
    if carpeta:
        estado.set(f"Carpeta seleccionada:\n{carpeta}")

def procesar_qr():
    if not carpeta:
        estado.set("⚠️ Primero selecciona una carpeta")
        return
    
    hilo = threading.Thread(target=ejecutar_proceso)
    hilo.start()

def ejecutar_proceso():
    resultados = []
    detector = cv2.QRCodeDetector()
    
    archivos = [f for f in os.listdir(carpeta) if f.lower().endswith(('.png','.jpg','.jpeg','.bmp'))]
    total = len(archivos)
    
    if total == 0:
        estado.set("No hay imágenes en la carpeta")
        return

    progress["maximum"] = total
    progress["value"] = 0

    for i, archivo in enumerate(archivos):
        ruta = os.path.join(carpeta, archivo)
        imagen = cv2.imread(ruta)

        if imagen is None:
            resultados.append({"Archivo": archivo, "QR": "Error al leer"})
        else:
            data, bbox, _ = detector.detectAndDecode(imagen)

            if data:
                resultados.append({"Archivo": archivo, "QR": data})
            else:
                resultados.append({"Archivo": archivo, "QR": "No detectado"})

        progress["value"] = i + 1

    # Guardar Excel
    salida = os.path.join(carpeta, "resultado_qr.xlsx")
    df = pd.DataFrame(resultados)
    df.to_excel(salida, index=False)

    estado.set(f"✅ Proceso terminado\nArchivo:\n{salida}")

# Crear ventana
root = Tk()
root.title("Lector de QR masivo")
root.geometry("500x300")

estado = StringVar()
estado.set("Selecciona una carpeta para iniciar")

# Botones
btn_select = Button(root, text="Seleccionar carpeta", command=seleccionar_carpeta, width=25)
btn_select.pack(pady=10)

btn_procesar = Button(root, text="Procesar QR", command=procesar_qr, width=25)
btn_procesar.pack(pady=10)

# Barra de progreso
progress = ttk.Progressbar(root, orient="horizontal", length=300, mode="determinate")
progress.pack(pady=15)

# Label de estado
lbl_estado = Label(root, textvariable=estado, wraplength=400, justify="center")
lbl_estado.pack(pady=20)

# Ejecutar app
root.mainloop()