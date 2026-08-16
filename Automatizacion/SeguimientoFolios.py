"""
SeguimientoFolios.py
--------------------
1. Abre Seguimiento de folios.xlsx y refresca las tablas Power Query:
     - pub?gid_2121056544_single_true_output_csv   (hoja logistica)
     - pub?gid_2121056544_single_true_output_csv4  (hoja drive (2))
     - WISH1                                        (hoja WISH)
2. Filtra la hoja WISH columna Fecha: hoy hacia atrás 10 días.
3. Ordena FolioWish ascendente.
4. Pega folios nuevos (no duplicados) en hoja 2026 columna C al final.
5. Extiende fórmulas B y D:R hasta la última fila pegada.
"""

import time
import pythoncom
import win32com.client
from datetime import datetime, timedelta, date
from pathlib import Path

def _detectar_onedrive_raiz() -> Path:
    """Detecta la carpeta raíz de OneDrive en la maquina actual."""
    import os, winreg
    for var in ("OneDriveCommercial", "OneDrive"):
        base = os.environ.get(var, "")
        if base and Path(base).exists():
            return Path(base)
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"SOFTWARE\Microsoft\OneDrive\Accounts\Business1")
        folder, _ = winreg.QueryValueEx(key, "UserFolder")
        winreg.CloseKey(key)
        if Path(folder).exists():
            return Path(folder)
    except Exception:
        pass
    up = Path(os.environ.get("USERPROFILE", ""))
    if up.exists():
        for d in sorted(up.iterdir()):
            if "onedrive" in d.name.lower() and d.is_dir():
                return d
    return Path(r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV")


EXCEL_FILE = _detectar_onedrive_raiz() / "Seguimiento de folios.xlsx"

# Columnas en hoja WISH (base 1)
WISH_COL_FOLIO = 1   # A: FolioWish
WISH_COL_FECHA = 5   # E: Fecha

# Columnas en hoja 2026 (base 1)
COL_ID    = 1   # A: id
COL_MES   = 2   # B: MES
COL_FOLIO = 3   # C: FOLIO
COL_D     = 4   # D (primer columna con fórmula lookup)
COL_R     = 18  # R (última columna a arrastrar)

XL_UP = -4162          # xlUp
XL_PASTE_FORMULAS = -4122


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def _obtener_excel_y_wb():
    """Reutiliza Excel si está abierto; si no, crea instancia nueva."""
    excel = None
    wb = None
    nueva_instancia = False

    try:
        excel = win32com.client.GetActiveObject("Excel.Application")
        log("Conectado a instancia de Excel existente.")
        for i in range(1, excel.Workbooks.Count + 1):
            w = excel.Workbooks.Item(i)
            if "Seguimiento de folios" in w.Name:
                wb = w
                log(f"Workbook ya abierto: {w.Name}")
                break
    except Exception:
        pass

    if excel is None:
        excel = win32com.client.Dispatch("Excel.Application")
        excel.Visible = False
        nueva_instancia = True
        log("Nueva instancia de Excel creada.")

    if wb is None:
        wb = excel.Workbooks.Open(EXCEL_FILE, UpdateLinks=False)
        log(f"Archivo abierto: {Path(EXCEL_FILE).name}")

    excel.DisplayAlerts = False
    return excel, wb, nueva_instancia


def _refrescar_tablas(excel, wb):
    """Refresca todas las conexiones Power Query y espera a que terminen."""
    log("Refrescando tablas Power Query...")
    wb.RefreshAll()
    # Espera a que terminen las consultas asíncronas (Power Query)
    try:
        excel.CalculateUntilAsyncQueriesDone()
    except Exception:
        pass
    time.sleep(5)  # margen adicional por si hay retardo de red
    log("Tablas actualizadas.")


def _leer_folios_wish(wb, cutoff: date, today: date) -> list[int]:
    """Lee hoja WISH y devuelve FolioWish de los últimos 10 días, ordenados ASC."""
    ws = wb.Worksheets("WISH")
    last_row = ws.Cells(ws.Rows.Count, WISH_COL_FOLIO).End(XL_UP).Row
    log(f"WISH: {last_row - 1} registros. Filtro Fecha [{cutoff} → {today}]")

    folios = []
    for r in range(2, last_row + 1):
        folio_val = ws.Cells(r, WISH_COL_FOLIO).Value
        fecha_val = ws.Cells(r, WISH_COL_FECHA).Value
        if not folio_val or not fecha_val:
            continue
        if isinstance(fecha_val, datetime):
            fecha_d = fecha_val.date()
        else:
            continue
        if cutoff <= fecha_d <= today:
            try:
                folios.append(int(folio_val))
            except (TypeError, ValueError):
                pass

    folios.sort()
    log(f"Folios en últimos 10 días: {len(folios)}")
    return folios


def _folios_existentes_en_2026(ws_2026, last_row: int) -> set[int]:
    existentes = set()
    for r in range(2, last_row + 1):
        val = ws_2026.Cells(r, COL_FOLIO).Value
        if val:
            try:
                existentes.add(int(val))
            except (TypeError, ValueError):
                pass
    return existentes


def main():
    pythoncom.CoInitialize()

    excel, wb, nueva_instancia = _obtener_excel_y_wb()

    try:
        _refrescar_tablas(excel, wb)

        today  = date.today()
        cutoff = today - timedelta(days=10)

        folios_wish = _leer_folios_wish(wb, cutoff, today)

        ws_2026 = wb.Worksheets("2026")
        last_row_2026 = ws_2026.Cells(ws_2026.Rows.Count, COL_FOLIO).End(XL_UP).Row
        log(f"Hoja 2026: último registro en fila {last_row_2026}")

        existentes = _folios_existentes_en_2026(ws_2026, last_row_2026)
        log(f"Folios existentes en 2026: {len(existentes)}")

        nuevos = [f for f in folios_wish if f not in existentes]
        log(f"Folios nuevos únicos a pegar: {len(nuevos)}")

        if not nuevos:
            log("Sin folios nuevos. Archivo sin cambios adicionales.")
            wb.Save()
            return

        paste_start   = last_row_2026 + 1
        last_new_row  = paste_start + len(nuevos) - 1

        # Continuar secuencia de id desde columna A
        last_id = ws_2026.Cells(last_row_2026, COL_ID).Value
        try:
            last_id = int(last_id)
        except (TypeError, ValueError):
            last_id = last_row_2026 - 1

        # Escribir columna A (id) y C (FOLIO) en filas nuevas
        for i, folio in enumerate(nuevos):
            row = paste_start + i
            ws_2026.Cells(row, COL_ID).Value    = last_id + i + 1
            ws_2026.Cells(row, COL_FOLIO).Value = folio

        # Arrastrar fórmula B (MES) desde última fila existente
        ws_2026.Range(
            ws_2026.Cells(last_row_2026, COL_MES),
            ws_2026.Cells(last_new_row,  COL_MES)
        ).FillDown()

        # Arrastrar fórmulas D:R desde última fila existente
        ws_2026.Range(
            ws_2026.Cells(last_row_2026, COL_D),
            ws_2026.Cells(last_new_row,  COL_R)
        ).FillDown()

        log(f"Fórmulas B y D:R extendidas hasta fila {last_new_row}")

        wb.Save()
        log(f"Guardado. Filas agregadas: {len(nuevos)} (filas {paste_start}-{last_new_row})")

    finally:
        if nueva_instancia:
            try:
                wb.Close(False)
                excel.Quit()
            except Exception:
                pass


if __name__ == "__main__":
    main()
