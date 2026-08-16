# -*- coding: utf-8 -*-
"""
Actualiza varios reportes de Excel (tablas + tablas dinamicas) via Excel COM.

Archivos configurados:
  REPORTE INGRESOS 2026.xlsx
    - Hoja "asistencia": tabla "asistencia"
    - Hoja "ingresos"  : tabla "DataGrid_xlsx"
    - Hoja "TICKETS"   : todas sus tablas dinamicas

  CANCELADOS.xlsx (INGRESOS)
    - Hoja "CANCELADOS": tabla "CANCELADOS"
    - Hoja "Login"     : tabla "Login"
    - Hoja "TABLA"     : todas sus tablas dinamicas

  CANCELADOS.xlsx (ASESORES)
    - Hoja "CANCELADOS": tabla "CANCELADOS"
    - Hoja "Login"     : tabla "Login"
    - Hoja "TABLA"     : todas sus tablas dinamicas

Ejecucion:
    python ActualizarArchivos.py
"""
import sys
import time
import pythoncom
import pywintypes
import win32com.client

# Evita UnicodeEncodeError con los "✓" del log si la consola no usa UTF-8
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RUTA_BASE = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\CC MASIVO - CC MASIVO\INGRESOS"
RUTA_BASE_ASESORES = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\CC MASIVO - CC MASIVO\ASESORES"
RUTA_BASE_MARCACIONES = r"C:\Users\ANALISTA_CC\CELULAR EXPRESS SA DE CV\CC MASIVO - CC MASIVO\MARCACIONES"




ARCHIVOS = [
    {
        "ruta": RUTA_BASE_ASESORES + r"\REPORTE INGRESOS 2026.xlsx",
        "tablas": [("asistencia", "asistencia"), ("ingresos", "DataGrid_xlsx")],
        "hojas_pivotes": ["TICKETS"],
    },
    {
        "ruta": RUTA_BASE_ASESORES + r"\CANCELADOS.xlsx",
        "tablas": [("CANCELADOS", "CANCELADOS"), ("Login", "Login")],
        "hojas_pivotes": ["TABLA"],
    },
    {
        "ruta": RUTA_BASE_ASESORES + r"\TIEMPOS.xlsx",
        "tablas": [("historico", "historico")],
        "hojas_pivotes": ["TABLAS"],
    },
    
    {
        "ruta": RUTA_BASE + r"\REPORTE WISH.xlsx",
        "hojas_pivotes": ["Sheet1"],
    },
    {
        "ruta": RUTA_BASE_MARCACIONES + r"\REPORTE MARCACIONES.xlsx",
        "hojas_pivotes": ["TABLAS"],
    }

]




def log(msg):
    print(msg)


def _llamada_excel(descripcion, funcion, reintentos=12, espera_segundos=1):
    """Reintenta llamadas COM cuando Excel está ocupado temporalmente."""
    for intento in range(1, reintentos + 1):
        try:
            return funcion()
        except pywintypes.com_error as error:
            # RPC_E_CALL_REJECTED: Excel está calculando o actualizando datos.
            if error.hresult != -2147418111 or intento == reintentos:
                raise
            log(
                f"  [ESPERA] Excel está ocupado al {descripcion}. "
                f"Reintento {intento}/{reintentos - 1} en {espera_segundos}s..."
            )
            pythoncom.PumpWaitingMessages()
            time.sleep(espera_segundos)


def _obtener_excel_y_wb(ruta_archivo):
    """Abre el archivo en una instancia exclusiva de Excel para esta ejecución."""
    nombre_archivo = ruta_archivo.rsplit("\\", 1)[-1]

    # DispatchEx evita reutilizar el Excel que el usuario pueda tener abierto.
    excel = win32com.client.DispatchEx("Excel.Application")
    _llamada_excel("ocultar la instancia de Excel", lambda: setattr(excel, "Visible", False))
    log("  Nueva instancia de Excel creada.")

    wb = _llamada_excel(
        f"abrir el archivo '{nombre_archivo}'",
        lambda: excel.Workbooks.Open(ruta_archivo, UpdateLinks=False),
    )
    log(f"  Archivo abierto: {nombre_archivo}")
    # Archivo grande con muchas tablas/pivotes: dar margen antes de tocarlo.
    time.sleep(5)

    _llamada_excel("desactivar las alertas de Excel", lambda: setattr(excel, "DisplayAlerts", False))
    return excel, wb


def _refrescar_tabla(wb, nombre_hoja, nombre_tabla):
    ws = wb.Worksheets(nombre_hoja)
    lo = ws.ListObjects(nombre_tabla)
    try:
        lo.QueryTable.Refresh(BackgroundQuery=False)
    except Exception:
        lo.Refresh()
    log(f"  ✓ Tabla '{nombre_tabla}' (hoja '{nombre_hoja}') refrescada "
        f"({lo.Range.Rows.Count - 1} filas de datos)")


def _refrescar_pivotes(wb, nombre_hoja):
    ws = wb.Worksheets(nombre_hoja)
    total = _llamada_excel(
        f"obtener las tablas dinámicas de la hoja '{nombre_hoja}'",
        lambda: ws.PivotTables().Count,
    )
    log(f"  Refrescando {total} tabla(s) dinamica(s) en hoja '{nombre_hoja}'")
    fallidas = []
    for i in range(1, total + 1):
        pt = _llamada_excel(
            f"acceder a la tabla dinámica #{i} de la hoja '{nombre_hoja}'",
            lambda: ws.PivotTables(i),
        )
        nombre = _llamada_excel("obtener el nombre de la tabla dinámica", lambda: pt.Name)
        try:
            _llamada_excel(f"refrescar '{nombre}'", pt.RefreshTable)
            log(f"    ✓ {nombre} refrescada")
        except Exception as e:
            fallidas.append(nombre)
            log(f"    [ERROR] {nombre} no se pudo refrescar: {e}")
    if fallidas:
        log(f"  [AVISO] {len(fallidas)} tabla(s) dinamica(s) con error: {', '.join(fallidas)}")
        log("  [AVISO] Revisa manualmente su origen de datos (conexion eliminada u otro problema).")





def actualizar_archivo(config):
    ruta = config["ruta"]
    log(f"\n[INFO] Actualizando: {ruta}")
    pythoncom.CoInitialize()
    excel = None
    wb = None

    try:
        excel, wb = _obtener_excel_y_wb(ruta)
        # Un archivo puede tener únicamente tablas dinámicas y no incluir "tablas".
        for nombre_hoja, nombre_tabla in config.get("tablas", []):
            _refrescar_tabla(wb, nombre_hoja, nombre_tabla)
        for nombre_hoja in config.get("hojas_pivotes", []):
            _refrescar_pivotes(wb, nombre_hoja)

        _llamada_excel("guardar el archivo", wb.Save)
        log("[OK] Archivo actualizado y guardado.")
    finally:
        try:
            if wb is not None:
                _llamada_excel(f"cerrar el archivo '{wb.Name}'", lambda: wb.Close(False))
            if excel is not None:
                _llamada_excel("cerrar la instancia de Excel", excel.Quit)
            if wb is not None or excel is not None:
                log("[INFO] Archivo e instancia de Excel cerrados.")
        except Exception as error:
            log(f"[AVISO] No se pudo cerrar Excel correctamente: {error}")
        finally:
            pythoncom.CoUninitialize()




def main():
    for config in ARCHIVOS:
        actualizar_archivo(config)


if __name__ == "__main__":
    main()
