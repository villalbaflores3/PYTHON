"""Limpia los nombres de la columna A de un archivo de Excel."""

from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path
from tkinter import Tk, filedialog, messagebox

try:
    from openpyxl import load_workbook
except ImportError:
    load_workbook = None


# Bloques Unicode usados por las escrituras árabe y relacionadas.
RANGOS_ARABES = (
    (0x0600, 0x06FF),
    (0x0750, 0x077F),
    (0x0870, 0x089F),
    (0x08A0, 0x08FF),
    (0xFB50, 0xFDFF),
    (0xFE70, 0xFEFF),
    (0x10E60, 0x10E7F),
    (0x1EE00, 0x1EEFF),
)


def contiene_arabe(valor: object) -> bool:
    """Indica si el valor contiene al menos un carácter de escritura árabe."""
    if valor is None:
        return False
    return any(
        inicio <= ord(caracter) <= fin
        for caracter in str(valor)
        for inicio, fin in RANGOS_ARABES
    )


def limpiar_nombre(valor: object) -> str:
    """Convierte un nombre a ASCII, sin acentos ni caracteres extraños."""
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(
        caracter
        for caracter in texto
        if not unicodedata.combining(caracter)
    )
    texto = texto.encode("ascii", errors="ignore").decode("ascii")
    # En nombres se conservan letras, números, espacios, guion y apóstrofo.
    texto = re.sub(r"[^A-Za-z0-9 '\-]", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


def procesar_excel(ruta_entrada: Path, ruta_salida: Path) -> tuple[int, int]:
    """Procesa todas las hojas y devuelve (celdas_limpiadas, filas_eliminadas)."""
    conservar_macros = ruta_entrada.suffix.lower() == ".xlsm"
    libro = load_workbook(ruta_entrada, keep_vba=conservar_macros)
    celdas_limpiadas = 0
    filas_eliminadas = 0

    for hoja in libro.worksheets:
        # Se recorre de abajo hacia arriba para eliminar filas sin alterar índices.
        for numero_fila in range(hoja.max_row, 0, -1):
            celda = hoja.cell(row=numero_fila, column=1)
            valor = celda.value

            if valor is None or isinstance(valor, str) and not valor.strip():
                continue

            if contiene_arabe(valor):
                hoja.delete_rows(numero_fila, 1)
                filas_eliminadas += 1
                continue

            # No se modifican fórmulas en la columna A.
            if celda.data_type == "f":
                continue

            limpio = limpiar_nombre(valor)
            if limpio != str(valor):
                celda.value = limpio
                celdas_limpiadas += 1

    libro.save(ruta_salida)
    return celdas_limpiadas, filas_eliminadas


def main() -> None:
    raiz = Tk()
    raiz.withdraw()
    raiz.update()

    if load_workbook is None:
        messagebox.showerror(
            "Dependencia faltante",
            "No se encontró openpyxl.\n\nInstálalo con:\npip install openpyxl",
            parent=raiz,
        )
        raiz.destroy()
        raise SystemExit(1)

    seleccion = filedialog.askopenfilename(
        title="Selecciona el Excel que deseas limpiar",
        filetypes=[
            ("Archivos de Excel", "*.xlsx *.xlsm"),
            ("Excel XLSX", "*.xlsx"),
            ("Excel con macros", "*.xlsm"),
        ],
        parent=raiz,
    )
    if not seleccion:
        raiz.destroy()
        return

    entrada = Path(seleccion)
    extension = ".xlsm" if entrada.suffix.lower() == ".xlsm" else ".xlsx"
    salida_sugerida = entrada.with_name(f"{entrada.stem}_limpio{extension}")
    destino = filedialog.asksaveasfilename(
        title="Guardar Excel limpio como",
        initialdir=str(entrada.parent),
        initialfile=salida_sugerida.name,
        defaultextension=extension,
        filetypes=[("Archivo de Excel", f"*{extension}")],
        parent=raiz,
    )
    if not destino:
        raiz.destroy()
        return

    try:
        limpiadas, eliminadas = procesar_excel(entrada, Path(destino))
    except PermissionError:
        messagebox.showerror(
            "No se pudo guardar",
            "Cierra el archivo en Excel y vuelve a intentarlo.",
            parent=raiz,
        )
        raiz.destroy()
        raise SystemExit(1)
    except Exception as error:
        messagebox.showerror(
            "Error al procesar",
            f"No se pudo procesar el archivo:\n\n{error}",
            parent=raiz,
        )
        raiz.destroy()
        raise SystemExit(1)

    messagebox.showinfo(
        "Proceso terminado",
        (
            f"Archivo guardado en:\n{destino}\n\n"
            f"Celdas limpiadas: {limpiadas}\n"
            f"Filas eliminadas por caracteres árabes: {eliminadas}"
        ),
        parent=raiz,
    )
    raiz.destroy()


if __name__ == "__main__":
    main()
