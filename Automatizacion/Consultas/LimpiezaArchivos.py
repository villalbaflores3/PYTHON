"""Limpia caracteres mal codificados de un archivo CSV y lo guarda en UTF-8."""

from __future__ import annotations

import csv
import os
import re
import shutil
import tempfile
import tkinter as tk
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


# Caracteres que suelen aparecer cuando un texto UTF-8 se interpreta como
# Windows-1252/Latin-1 (por ejemplo: "HÃ‰CTOR" en vez de "HÉCTOR").
INDICIOS_MOJIBAKE = ("Ã", "Â", "â", "ð", "�", "", "")
SIMBOLOS_A_ELIMINAR = {"´", "`"}
PATRON_NOTACION_CIENTIFICA = re.compile(
    r"^[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)[eE][+-]?\d+$"
)


def esta_en_notacion_cientifica(texto: str) -> bool:
    """Detecta valores como 5.21553E+12, que pueden haber perdido dígitos."""
    return bool(PATRON_NOTACION_CIENTIFICA.fullmatch(texto.strip()))


def limpiar_telefono(texto: str) -> str:
    """Convierte un teléfono a sus 10 dígitos nacionales de la derecha."""
    valor = texto.strip()
    if not valor:
        return ""

    if esta_en_notacion_cientifica(valor):
        try:
            numero = Decimal(valor.replace(",", "."))
            if numero == numero.to_integral_value():
                valor = format(numero, "f").split(".", 1)[0]
        except InvalidOperation:
            pass

    digitos = "".join(
        caracter
        for caracter in valor
        if caracter.isascii() and caracter.isdigit()
    )
    return digitos[-10:]


def es_encabezado_telefono(texto: str) -> bool:
    """Reconoce nombres habituales para una columna de teléfono."""
    nombre = limpiar_campo(texto).casefold().replace(" ", "")
    return nombre in {
        "phone",
        "telefono",
        "telephone",
        "tel",
        "celular",
        "mobile",
        "phonenumber",
        "numerotelefonico",
    }


def puntuacion_mojibake(texto: str) -> int:
    """Calcula qué tan probable es que un texto esté mal decodificado."""
    return sum(texto.count(indicio) for indicio in INDICIOS_MOJIBAKE)


def reparar_texto(texto: str) -> str:
    """Repara mojibake UTF-8 sin modificar texto que ya está correcto."""
    resultado = texto

    # Se permiten dos pasadas para textos que fueron codificados mal más de una vez.
    for _ in range(2):
        puntuacion_actual = puntuacion_mojibake(resultado)
        if puntuacion_actual == 0:
            break

        candidatos: list[str] = []
        for codificacion in ("cp1252", "latin-1"):
            try:
                candidatos.append(resultado.encode(codificacion).decode("utf-8"))
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue

        if not candidatos:
            break

        mejor = min(candidatos, key=puntuacion_mojibake)
        if puntuacion_mojibake(mejor) >= puntuacion_actual:
            break
        resultado = mejor

    return resultado


def limpiar_campo(texto: str) -> str:
    """Deja únicamente letras latinas ASCII, números y espacios.

    Se procesa cada celda después de separar la fila, así que la cantidad y el
    orden de las columnas permanecen intactos. Se eliminan alfabetos no latinos,
    emojis, signos, caracteres de control y cualquier otro símbolo.
    """
    reparado = reparar_texto(texto)

    # NFD separa el acento de la letra sin convertir símbolos en texto.
    normalizado = unicodedata.normalize("NFD", reparado)
    caracteres_limpios = []
    for caracter in normalizado:
        if unicodedata.category(caracter).startswith("M"):
            continue  # Quita el acento separado sin insertar un espacio.
        if caracter.isascii() and (caracter.isalnum() or caracter.isspace()):
            caracteres_limpios.append(caracter)
        else:
            # Evita unir palabras que estaban separadas por texto o símbolos.
            caracteres_limpios.append(" ")

    return re.sub(r"\s+", " ", "".join(caracteres_limpios)).strip()


def detectar_codificacion(ruta: Path) -> str:
    """Elige una codificación de lectura sin reemplazar ni perder caracteres."""
    muestra = ruta.read_bytes()[:1_000_000]
    for codificacion in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            muestra.decode(codificacion)
            return codificacion
        except UnicodeDecodeError:
            pass
    return "latin-1"


def detectar_formato(muestra: str) -> csv.Dialect:
    """Detecta coma, punto y coma, tabulador o barra vertical."""
    try:
        return csv.Sniffer().sniff(muestra, delimiters=",;\t|")
    except csv.Error:
        return csv.excel


def leer_vista_previa(origen: Path) -> tuple[list[str], list[list[str]], str, csv.Dialect]:
    """Lee encabezados y los primeros cinco registros del CSV."""
    codificacion = detectar_codificacion(origen)
    with origen.open("r", encoding=codificacion, newline="") as archivo:
        muestra = archivo.read(64_000)
    dialecto = detectar_formato(muestra)

    with origen.open("r", encoding=codificacion, newline="") as archivo:
        lector = csv.reader(archivo, dialect=dialecto)
        encabezados = next(lector, [])
        registros = []
        for _ in range(5):
            fila = next(lector, None)
            if fila is None:
                break
            registros.append(fila)

    if not encabezados:
        raise csv.Error("El archivo CSV está vacío o no contiene encabezados.")
    return encabezados, registros, codificacion, dialecto


def limpiar_csv(
    origen: Path,
    destino_temporal: Path,
    columna_obligatoria: int | None,
    columnas_eliminadas: set[int],
) -> tuple[int, int, int, str]:
    """Limpia el CSV, descarta filas vacías y elimina columnas seleccionadas."""
    encabezados, _, codificacion, dialecto = leer_vista_previa(origen)
    total_columnas = len(encabezados)
    columnas_telefono = {
        indice
        for indice, encabezado in enumerate(encabezados)
        if es_encabezado_telefono(encabezado)
    }

    filas = 0
    filas_eliminadas = 0
    campos_corregidos = 0
    with (
        origen.open("r", encoding=codificacion, newline="") as entrada,
        destino_temporal.open("w", encoding="utf-8-sig", newline="") as salida,
    ):
        lector = csv.reader(entrada, dialect=dialecto)

        # Algunos archivos sin comillas hacen que Sniffer detecte QUOTE_NONE
        # sin escapechar. Ese dialecto se puede leer, pero falla al escribir si
        # un campo contiene el delimitador. QUOTE_MINIMAL produce un CSV válido
        # y sólo agrega comillas cuando realmente hacen falta.
        escritor = csv.writer(
            salida,
            delimiter=dialecto.delimiter,
            quotechar=dialecto.quotechar or '"',
            quoting=csv.QUOTE_MINIMAL,
            doublequote=True,
            lineterminator=getattr(dialecto, "lineterminator", "\r\n"),
        )

        encabezado_original = next(lector, [])
        encabezado_salida = [
            limpiar_campo(nombre) or f"Columna {indice + 1}"
            for indice, nombre in enumerate(encabezado_original)
            if indice not in columnas_eliminadas
        ]
        escritor.writerow(encabezado_salida)

        for fila in lector:
            # Completa celdas faltantes para conservar la estructura del CSV.
            if len(fila) < total_columnas:
                fila.extend([""] * (total_columnas - len(fila)))

            fila_limpia_completa = []
            for indice, campo in enumerate(fila[:total_columnas]):
                if indice in columnas_telefono:
                    limpio = limpiar_telefono(campo)
                else:
                    limpio = limpiar_campo(campo)
                campos_corregidos += limpio != campo
                fila_limpia_completa.append(limpio)

            if (
                columna_obligatoria is not None
                and not fila_limpia_completa[columna_obligatoria].strip()
            ):
                filas_eliminadas += 1
                continue

            fila_salida = [
                campo
                for indice, campo in enumerate(fila_limpia_completa)
                if indice not in columnas_eliminadas
            ]
            escritor.writerow(fila_salida)
            filas += 1

    return filas, filas_eliminadas, campos_corregidos, codificacion


def seleccionar_y_limpiar() -> None:
    raiz = tk.Tk()
    raiz.title("Limpieza visual de archivos CSV")
    raiz.geometry("1100x700")
    raiz.minsize(800, 550)
    raiz.withdraw()

    origen_str = filedialog.askopenfilename(
        parent=raiz,
        title="Selecciona un archivo CSV para limpiar",
        filetypes=[("Archivos CSV", "*.csv")],
        defaultextension=".csv",
    )
    if not origen_str:
        raiz.destroy()
        return

    origen = Path(origen_str)
    if origen.suffix.lower() != ".csv":
        messagebox.showerror(
            "Archivo no válido",
            "Debes seleccionar un archivo con extensión .csv.",
            parent=raiz,
        )
        raiz.destroy()
        return

    try:
        encabezados, registros, _, _ = leer_vista_previa(origen)
    except (OSError, csv.Error, UnicodeError) as error:
        messagebox.showerror(
            "No se pudo abrir el archivo",
            f"Ocurrió el siguiente error:\n\n{error}",
            parent=raiz,
        )
        raiz.destroy()
        return

    raiz.deiconify()
    contenedor = ttk.Frame(raiz, padding=12)
    contenedor.pack(fill="both", expand=True)

    ttk.Label(
        contenedor,
        text=f"Archivo: {origen.name}",
        font=("Segoe UI", 11, "bold"),
    ).pack(anchor="w")
    ttk.Label(
        contenedor,
        text="Vista previa de los primeros 5 registros (antes de la limpieza)",
    ).pack(anchor="w", pady=(2, 8))

    marco_tabla = ttk.Frame(contenedor)
    marco_tabla.pack(fill="both", expand=True)
    tabla = ttk.Treeview(
        marco_tabla,
        columns=[str(i) for i in range(len(encabezados))],
        show="headings",
        height=7,
    )
    barra_x = ttk.Scrollbar(marco_tabla, orient="horizontal", command=tabla.xview)
    barra_y = ttk.Scrollbar(marco_tabla, orient="vertical", command=tabla.yview)
    tabla.configure(xscrollcommand=barra_x.set, yscrollcommand=barra_y.set)
    tabla.grid(row=0, column=0, sticky="nsew")
    barra_y.grid(row=0, column=1, sticky="ns")
    barra_x.grid(row=1, column=0, sticky="ew")
    marco_tabla.rowconfigure(0, weight=1)
    marco_tabla.columnconfigure(0, weight=1)

    for indice, nombre in enumerate(encabezados):
        etiqueta = nombre.strip() or f"Columna {indice + 1}"
        tabla.heading(str(indice), text=etiqueta)
        tabla.column(str(indice), width=max(120, min(250, len(etiqueta) * 9)))
    for fila in registros:
        valores = (fila + [""] * len(encabezados))[: len(encabezados)]
        tabla.insert("", "end", values=valores)

    opciones = ttk.LabelFrame(contenedor, text="Opciones de limpieza", padding=10)
    opciones.pack(fill="x", pady=(12, 0))
    opciones.columnconfigure(1, weight=1)
    opciones.columnconfigure(3, weight=1)

    etiquetas_columnas = [
        f"{indice + 1}. {nombre.strip() or 'Sin encabezado'}"
        for indice, nombre in enumerate(encabezados)
    ]
    ttk.Label(opciones, text="Columna obligatoria:").grid(row=0, column=0, sticky="w")
    selector_obligatoria = ttk.Combobox(
        opciones,
        state="readonly",
        values=["(Ninguna: conservar todas las filas)"] + etiquetas_columnas,
        width=45,
    )
    selector_obligatoria.current(0)
    selector_obligatoria.grid(row=0, column=1, sticky="ew", padx=(8, 20))
    ttk.Label(
        opciones,
        text="Las filas vacías en esta columna se borrarán.",
    ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(3, 0))

    ttk.Label(opciones, text="Columnas que deseas quitar:").grid(
        row=0, column=2, sticky="nw"
    )
    lista_eliminar = tk.Listbox(
        opciones,
        selectmode=tk.MULTIPLE,
        exportselection=False,
        height=min(7, max(3, len(encabezados))),
    )
    for etiqueta in etiquetas_columnas:
        lista_eliminar.insert(tk.END, etiqueta)
    lista_eliminar.grid(row=0, column=3, rowspan=2, sticky="ew", padx=(8, 0))

    estado = tk.StringVar(value="Selecciona las opciones y presiona Procesar y guardar.")
    ttk.Label(contenedor, textvariable=estado).pack(anchor="w", pady=(10, 4))

    def procesar() -> None:
        obligatoria = selector_obligatoria.current() - 1
        indice_obligatorio = None if obligatoria < 0 else obligatoria
        eliminadas = set(lista_eliminar.curselection())

        if len(eliminadas) == len(encabezados):
            messagebox.showwarning(
                "Selección no válida",
                "Debes conservar al menos una columna.",
                parent=raiz,
            )
            return

        fd, nombre_temporal = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        temporal = Path(nombre_temporal)
        try:
            raiz.config(cursor="watch")
            boton_procesar.config(state="disabled")
            estado.set("Procesando el archivo, espera un momento...")
            raiz.update_idletasks()
            filas, descartadas, corregidos, codificacion = limpiar_csv(
                origen, temporal, indice_obligatorio, eliminadas
            )

            destino_str = filedialog.asksaveasfilename(
                parent=raiz,
                title="Elige dónde guardar el CSV limpio",
                defaultextension=".csv",
                initialfile=f"{origen.stem}_limpio.csv",
                filetypes=[("Archivos CSV", "*.csv")],
            )
            if not destino_str:
                estado.set("Proceso terminado; guardado cancelado.")
                return

            destino = Path(destino_str)
            shutil.copyfile(temporal, destino)
            estado.set(f"Archivo guardado: {destino}")
            messagebox.showinfo(
                "Proceso terminado",
                f"Archivo guardado correctamente en:\n{destino}\n\n"
                f"Filas conservadas: {filas:,}\n"
                f"Filas eliminadas por dato obligatorio vacío: {descartadas:,}\n"
                f"Columnas eliminadas: {len(eliminadas):,}\n"
                f"Campos limpiados: {corregidos:,}\n"
                f"Codificación de origen: {codificacion}\n"
                "Salida: UTF-8 con BOM (compatible con Excel)",
                parent=raiz,
            )
        except (
            OSError,
            csv.Error,
            UnicodeError,
            IndexError,
        ) as error:
            estado.set("No se pudo completar el proceso.")
            messagebox.showerror("Error", str(error), parent=raiz)
        finally:
            raiz.config(cursor="")
            boton_procesar.config(state="normal")
            try:
                temporal.unlink(missing_ok=True)
            except OSError:
                pass

    marco_botones = ttk.Frame(contenedor)
    marco_botones.pack(fill="x", pady=(4, 0))
    ttk.Button(marco_botones, text="Cancelar", command=raiz.destroy).pack(side="right")
    boton_procesar = ttk.Button(
        marco_botones, text="Procesar y guardar", command=procesar
    )
    boton_procesar.pack(side="right", padx=(0, 8))

    raiz.mainloop()


if __name__ == "__main__":
    seleccionar_y_limpiar()
