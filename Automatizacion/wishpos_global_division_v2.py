# -*- coding: utf-8 -*-
"""
Descarga el reporte Global Division (WishPos) del trimestre actual
con el usuario 1240377 y lo guarda en:
  C:/Users/ANALISTA_CC/OneDrive - CELULAR EXPRESS SA DE CV/REPORTE/WISH/QQQAAAA.xlsx
  ejemplo: 022026.xlsx  (Q2 del anno 2026)
"""
import asyncio
import importlib.util
import subprocess
import sys
import os
import traceback
from datetime import date, datetime
from pathlib import Path

# El lanzador captura stdout/stderr como UTF-8. En Windows, cuando este script
# se ejecuta sin una terminal UTF-8, Python puede elegir cp1252 y fallar al
# imprimir simbolos como la flecha usada en los mensajes de progreso.
os.environ["PYTHONIOENCODING"] = "utf-8"
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

# Detectar OneDrive dinámicamente
_UP = Path(os.environ.get("USERPROFILE") or os.path.expanduser("~"))
_ONEDRIVE = Path(
    os.environ.get("OneDriveCommercial")
    or os.environ.get("OneDrive")
    or str(_UP / "OneDrive - CELULAR EXPRESS SA DE CV")
)


def _resolver_base_reporte() -> Path:
    candidates = []
    for env_name in ("OneDriveCommercial", "OneDrive"):
        value = os.getenv(env_name)
        if value:
            candidates.append(Path(value))
    home = Path.home()
    candidates.extend([
        home / "OneDrive - CELULAR EXPRESS SA DE CV",
        home / "CELULAR EXPRESS SA DE CV",
        _UP / "OneDrive - CELULAR EXPRESS SA DE CV",
        _UP / "CELULAR EXPRESS SA DE CV",
    ])
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0] if candidates else home

# Configurar Playwright cuando se ejecuta como exe compilado
if getattr(sys, "frozen", False):
    _pw_dir = Path(sys.executable).parent / "ms-playwright"
    if _pw_dir.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(_pw_dir)

from playwright.async_api import async_playwright, TimeoutError as PWTimeout

BASE_REPORTE = _resolver_base_reporte()
ACTIVACIONES_XLSX = str(BASE_REPORTE / "REPORTE" / "DRIVE" / "ACTIVACIONES.XLSX")
MIGRACIONES_XLSX = str(BASE_REPORTE / "REPORTE" / "DRIVE" / "MIGRACIONES.xlsx")
MIGRACIONES_MES_XLSX = str(BASE_REPORTE / "REPORTE" / "DRIVE" / "MIGRACIONES DEL MES.xlsx")

SCRIPT_PROCESAR = BASE_REPORTE / "PYTHON" / "Querys" / "AlimentarDB" / "Limpieza" / "historicoFoliosVentasCC2 WISHPOS.py"
ERROR_LOG = BASE_REPORTE / "REPORTE" / "WISH" / "wishpos_ultimo_error.log"

# ── Configuración ─────────────────────────────────────────────────────────────
BASE_URL = "https://wishpos.celex.com"
PASSWORD = "1240377"
DOWNLOAD_DIR = BASE_REPORTE / "REPORTE" / "WISH" / "WISHPOS"


def guardar_error_log(label="WishPos"):
    try:
        ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(ERROR_LOG, "w", encoding="utf-8") as fh:
            fh.write(f"[{label}] Error capturado\n")
            traceback.print_exc(file=fh)
    except Exception:
        pass


def mostrar_error_detallado(detalle):
    """Muestra el traceback aunque WishPos se ejecute desde el lanzador gráfico."""
    try:
        import ctypes
        mensaje = (
            f"WishPos terminó con un error:\n\n{detalle}\n\n"
            f"El diagnóstico también se guardó en:\n{ERROR_LOG}"
        )
        ctypes.windll.user32.MessageBoxW(0, mensaje, "Error detallado de WishPos", 0x10)
    except Exception:
        pass

# ── Utilidades de trimestre ────────────────────────────────────────────────────
def trimestre_actual(hoy: date):
    """Devuelve (inicio, fin, nombre) del trimestre de 'hoy'."""
    q = (hoy.month - 1) // 3 + 1          # 1..4
    inicio_mes = (q - 1) * 3 + 1          # 1, 4, 7, 10
    # último día del trimestre
    ultimo_mes  = inicio_mes + 2
    ultimo_dia  = (date(hoy.year + (1 if ultimo_mes == 12 else 0),
                        (ultimo_mes % 12) + 1, 1) - __import__('datetime').timedelta(days=1)).day
    inicio = date(hoy.year, inicio_mes, 1)
    fin    = date(hoy.year, ultimo_mes, ultimo_dia)
    nombre = f"{q:02d}{hoy.year}"         # ej. "022026"
    return inicio, fin, nombre


# ── Helpers de Playwright ──────────────────────────────────────────────────────
async def poll(page, selector, timeout=15000, label=""):
    t = 0
    while t < timeout:
        n = await page.evaluate(f"() => document.querySelectorAll(`{selector}`).length")
        if n > 0:
            print(f"    [OK] {label or selector}")
            return True
        await page.wait_for_timeout(500)
        t += 500
    print(f"    [FAIL] {label or selector} no aparecio en {timeout}ms")
    return False


async def login(page, password):
    await page.goto(f"{BASE_URL}/CelexPos/Login",
                    wait_until="domcontentloaded", timeout=60000)
    await page.fill("#txtPass", password)
    await page.click("#Entrar")
    await page.wait_for_load_state("networkidle", timeout=30000)
    await page.wait_for_timeout(2000)
    print(f"    URL post-login: {page.url}")


async def cerrar_popup(page):
    try:
        await page.wait_for_selector("#btnCerraIMG", timeout=6000)
        await page.click("#btnCerraIMG")
        await page.wait_for_timeout(500)
        print("    Popup cerrado.")
    except PWTimeout:
        print("    Sin popup.")


# ── Descarga principal ─────────────────────────────────────────────────────────
async def crear_navegador(playwright, headless: bool):
    try:
        return await playwright.chromium.launch(headless=headless, args=["--window-size=1280,900"])
    except Exception as first_error:
        print(f"[!] Chromium falló al arrancar: {first_error}")
    for channel in ("chrome", "msedge"):
        try:
            return await playwright.chromium.launch(headless=headless, channel=channel, args=["--window-size=1280,900"])
        except Exception as exc:
            print(f"[!] No se pudo abrir {channel}: {exc}")
    raise RuntimeError("No se pudo abrir Chromium, Chrome ni Edge.")


async def descargar_global_division(headless=True):
    hoy = date.today()
    inicio, fin, nombre = trimestre_actual(hoy)
    fecha_ini_str = inicio.strftime("%Y-%m-%d")
    fecha_fin_str = fin.strftime("%Y-%m-%d")

    print(f"\nTrimestre: {nombre}  ({fecha_ini_str} - {fecha_fin_str})")
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as p:
        browser = await crear_navegador(p, headless=headless)
        context = await browser.new_context(
            accept_downloads=True,
            viewport={"width": 1280, "height": 900}
        )
        page = await context.new_page()

        # ── Login ──────────────────────────────────────────────────
        # 
        # ────────────
        print("\n[1] Login...")
        await login(page, PASSWORD)
        await cerrar_popup(page)

        # ── Navegar a Herramientas/Comercial ───────────────────────────────────
        print("\n[2] Herramientas/Comercial...")
        await page.goto(f"{BASE_URL}/Herramientas/Menu?idPantalla=461",
                        wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(2000)
        if not await poll(page, "div.card-menu", 15000, "cards Herramientas"):
            raise Exception("Cards Herramientas no cargaron")

        print("[3] Administración Comercial...")
        await page.evaluate("() => { MuestraMenuFunciones('',462,'461') }")
        await poll(page, "#btnReporteCompras", 10000, "#btnReporteCompras")

        print("[4] Reportes WishPos...")
        await page.evaluate("() => { ReportesWishPos(10617) }")
        if not await poll(page, "#DDCatTipoRep", 15000, "#DDCatTipoRep"):
            raise Exception("Formulario de reportes no cargo")
        if not await poll(page, "#btnGeneraReporteCompras", 10000, "#btnGeneraReporteCompras"):
            raise Exception("Boton generar reporte no aparecio")

        # ── Seleccionar tipo 724 (Global División) y fechas ───────────────────
        print(f"[5] Configurando rango {fecha_ini_str} - {fecha_fin_str}...")
        await page.select_option("#DDCatTipoRep", value="724")
        await page.wait_for_timeout(400)
        await page.fill("#fechaInicialReporte", fecha_ini_str)
        await page.fill("#fechaFinalReporte",   fecha_fin_str)
        await page.wait_for_timeout(300)

        # ── Descargar (puede tardar varios minutos) ────────────────────────────
        print("[6] Generando y descargando (puede tomar varios minutos)...")
        async with page.expect_download(timeout=600000) as dl_info:
            await page.evaluate("() => { GeneraReporteWishPos() }")

        download = await dl_info.value
        ext  = Path(download.suggested_filename).suffix or ".xlsx"
        ruta = DOWNLOAD_DIR / f"{nombre}{ext}"
        await download.save_as(str(ruta))
        print(f"\n[OK] Guardado: {ruta}  ({ruta.stat().st_size:,} bytes)")

        await browser.close()

    return str(ruta)



def actualizar_tablas_dinamicas(ruta_excel, hoja="TABLASWISH"):
    import win32com.client
    ruta_abs = str(Path(ruta_excel).resolve())
    print(f"\n[TD] Abriendo {ruta_abs} ...")
    excel = win32com.client.DispatchEx("Excel.Application")
    excel.Visible = True
    excel.DisplayAlerts = False
    try:
        wb = excel.Workbooks.Open(ruta_abs, UpdateLinks=False)
        wb.Sheets(hoja).Activate()
        print(f"[TD] Hoja activa: {hoja}")
        wb.RefreshAll()
        excel.CalculateUntilAsyncQueriesDone()
        print("[TD] Refresh completado.")

        # Fecha/hora en DASHBOARD AH3 (rango fusionado AH3:AK4)
        ws_dash = wb.Sheets("DASHBOARD")
        ahora = datetime.now()
        ws_dash.Range("AH3").Value = ahora.strftime("%d/%m/%Y %H:%M")
        print(f"[TD] Fecha/hora en AH3:AK4 → {ahora.strftime('%d/%m/%Y %H:%M')}")

        wb.Save()
        print("[OK] Tablas dinamicas actualizadas y archivo guardado.")
    except Exception as e:
        print(f"[ERROR] {e}")
        raise
    finally:
        excel.Quit()


def actualizar_migraciones(ruta_excel, tabla_objetivo):
    import win32com.client
    ruta_abs = str(Path(ruta_excel).resolve())
    print(f"\n[MIG] Abriendo {ruta_abs} ...")
    excel = win32com.client.DispatchEx("Excel.Application")
    excel.Visible = True
    excel.DisplayAlerts = False
    try:
        wb = excel.Workbooks.Open(ruta_abs, UpdateLinks=False)

        # Lanzar todos los refresh en paralelo (igual que el boton Refresh All)
        wb.Sheets("Portabilidad").Activate()
        wb.RefreshAll()
        print("[MIG] Refresh All lanzado, esperando...")
        excel.CalculateUntilAsyncQueriesDone()
        print(f"[MIG] Consultas actualizadas; refrescando {tabla_objetivo}...")

        # RefreshAll puede intentar actualizar esta tabla antes de que Power
        # Query termine. Solo se repite la tabla afectada para evitar refrescar
        # nuevamente todas las tablas dinamicas del libro.
        tabla_encontrada = False
        objetivo_normalizado = str(tabla_objetivo).lower().replace("á", "a")
        for hoja_num in range(1, wb.Worksheets.Count + 1):
            hoja = wb.Worksheets.Item(hoja_num)
            for tabla_num in range(1, hoja.PivotTables().Count + 1):
                tabla = hoja.PivotTables().Item(tabla_num)
                nombre_normalizado = str(tabla.Name).lower().replace("á", "a")
                if nombre_normalizado == objetivo_normalizado:
                    tabla.RefreshTable()
                    tabla_encontrada = True
                    print(f"[MIG] Tabla dinamica actualizada: {hoja.Name} / {tabla.Name}")

        excel.CalculateFull()
        if not tabla_encontrada:
            print(f"[MIG][AVISO] No se encontro {tabla_objetivo} en el libro")
        print("[MIG] Refresh completado")

        # Hoja DASHBOARD → fecha y hora en AH5 (rango AH5:AK6)
        ws = wb.Sheets("DASHBOARD")
        ws.Activate()
        ahora = datetime.now()
        ws.Range("AH5").Value = ahora.strftime("%d/%m/%Y %H:%M")
        print(f"[MIG] Fecha/hora en AH5:AK6 → {ahora.strftime('%d/%m/%Y %H:%M')}")

        wb.Save()
        print("[OK] MIGRACIONES.xlsx guardado.")
    except Exception as e:
        print(f"[ERROR] {e}")
        raise
    finally:
        excel.Quit()


SCRIPT_CC2 = BASE_REPORTE / "PYTHON" / "Querys" / "AlimentarDB" / "Limpieza" / "CC2.py"

if __name__ == "__main__":
    try:
        ruta = asyncio.run(descargar_global_division(headless=False))
        print(f"\nListo: {ruta}")

        print("\n===== PROCESANDO DATOS =====")
        if SCRIPT_PROCESAR.exists():
            _consultas = SCRIPT_PROCESAR.parent.parent.parent / "CONSULTAS"
            if str(_consultas) not in sys.path:
                sys.path.insert(0, str(_consultas))
            _spec = importlib.util.spec_from_file_location("_procesar", str(SCRIPT_PROCESAR))
            _mod  = importlib.util.module_from_spec(_spec)
            try:
                _spec.loader.exec_module(_mod)
                print("[OK] Procesamiento completado.")
            except Exception as _e:
                print(f"[ERROR] El script de procesamiento fallo: {_e}")
                raise
        else:
            print(f"[AVISO] Script no encontrado: {SCRIPT_PROCESAR}")

        print("\n===== ACTUALIZANDO TABLAS DINAMICAS (ACTIVACIONES) =====")
        actualizar_tablas_dinamicas(ACTIVACIONES_XLSX)

        print("\n===== ACTUALIZANDO MIGRACIONES =====")
        actualizar_migraciones(MIGRACIONES_XLSX, "TablaDinámica4")

        print("\n===== ACTUALIZANDO MIGRACIONES DEL MES =====")
        actualizar_migraciones(MIGRACIONES_MES_XLSX, "PivotTable4")
    except Exception:
        detalle_error = traceback.format_exc()
        print(detalle_error, file=sys.stderr)
        guardar_error_log("WishPos")
        mostrar_error_detallado(detalle_error)
        raise
