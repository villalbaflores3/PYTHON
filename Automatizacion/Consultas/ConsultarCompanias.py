# -*- coding: utf-8 -*-
"""
Consulta de Proveedor (IFT - SNS) por numero telefonico.

Lee la columna A (numero nacional a 10 digitos) del Excel en RUTA_EXCEL,
consulta el Sistema de Numeracion Sindical (IFT):
    https://sns.ift.org.mx/sns-frontend/consulta-numeracion/numeracion-geografica.xhtml
y escribe "Proveedor que atiende el numero" en la columna D del mismo archivo.

Ejecucion:
    python Automatizacion\\Consultas\\ConsultarCompanias.py
    python Automatizacion\\Consultas\\ConsultarCompanias.py --limit 20   (prueba con solo 20 numeros)

Requiere: cerrar el archivo Excel antes de ejecutar (debe poder guardarse).
Reanudable: las filas que ya tienen valor en columna D se omiten.
"""
import argparse
import asyncio
import os
import re
import sys
import tkinter as tk
from tkinter import filedialog
from datetime import datetime as _dt
from pathlib import Path

import openpyxl

from playwright.async_api import TimeoutError as PlaywrightTimeoutError
from playwright.async_api import async_playwright

URL = "https://sns.ift.org.mx/sns-frontend/consulta-numeracion/numeracion-geografica.xhtml"

COL_NUMERO = 1   # A
COL_RESULT = 4   # D
GUARDAR_CADA = 50
HEADLESS = False
CONCURRENCIA = 12  # numeros consultados en paralelo (una pestana por cada uno)

BASE_DIR = Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else Path(__file__).resolve().parent
GRABACIONES_DIR = BASE_DIR / "grabaciones"


def configurar_entorno_playwright():
    """Apunta Playwright a una carpeta portable si existe junto al ejecutable."""
    browser_dir = BASE_DIR / "playwright-browsers"
    if browser_dir.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browser_dir)


def pedir_ruta_excel():
    """Abre un selector de archivo para que el usuario elija el Excel manualmente."""
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    ruta = filedialog.askopenfilename(
        title="Selecciona el archivo Excel con los números",
        filetypes=[("Archivos Excel", "*.xlsx *.xls"), ("Todos los archivos", "*.*")],
    )
    root.destroy()
    return ruta or ""


def obtener_ruta_excel(ruta=None):
    """Resuelve la ruta del Excel, soportando --excel, selección interactiva o un valor por defecto portable."""
    if ruta:
        return str(Path(ruta).expanduser())

    candidatos = [
        Path(r"C:\Users\ANALISTA_CC\OneDrive - CELULAR EXPRESS SA DE CV\Base_migraciones.xlsx"),
        Path.cwd() / "Base_migraciones.xlsx",
        BASE_DIR / "Base_migraciones.xlsx",
    ]
    for candidato in candidatos:
        if candidato.exists():
            return str(candidato)

    ruta_seleccionada = pedir_ruta_excel()
    if ruta_seleccionada:
        return ruta_seleccionada

    return str(Path.cwd() / "Base_migraciones.xlsx")


def parsear_args():
    parser = argparse.ArgumentParser(description="Consulta de proveedores IFT por números telefónicos")
    parser.add_argument("--excel", help="Ruta del archivo Excel a procesar")
    parser.add_argument("--limit", type=int, help="Procesa solo N números para probar")
    parser.add_argument("--record", action="store_true", help="Graba video y traza de Playwright")
    parser.add_argument("--headless", action="store_true", help="Ejecuta Chromium en modo headless")
    parser.add_argument("--concurrency", type=int, default=CONCURRENCIA, help="Número de páginas concurrentes")
    return parser.parse_args()


def limpiar_numero(v):
    """Deja solo digitos y toma los ultimos 10 (quita 52/044/045 si vienen incluidos)."""
    if v is None:
        return ""
    d = re.sub(r"\D", "", str(v))
    return d[-10:] if len(d) >= 10 else d


def obtener_limite(args):
    """Lee --limit N de la linea de comandos (util para probar antes de correr todo)."""
    return args.limit


def grabar_activo(args):
    """Devuelve True si se paso --record en la linea de comandos."""
    return bool(args.record)


def imprimir_ip_publica():
    """Muestra la IP publica actual (util para confirmar que la VPN esta activa)."""
    import urllib.request

    try:
        with urllib.request.urlopen("https://api.ipify.org", timeout=5) as resp:
            ip = resp.read().decode().strip()
        print(f"[INFO] IP publica actual: {ip}  (verifica que sea la de tu VPN, no la real)")
    except Exception as e:
        print(f"[WARN] No se pudo obtener la IP publica ({e}). Revisa tu conexion/VPN.")


def _resumir_error(e):
    """Tipo de excepcion + primera linea del mensaje (Playwright agrega 'logs' muy largos)."""
    primera_linea = str(e).strip().splitlines()[0] if str(e).strip() else ""
    return f"{type(e).__name__}: {primera_linea}" if primera_linea else type(e).__name__


async def esperar_primefaces_listo(page, timeout=20000):
    """Espera a que terminen AJAX y overlays bloqueantes de PrimeFaces."""
    await page.wait_for_load_state("domcontentloaded")
    try:
        await page.wait_for_function(
            """() => {
                const ajaxListo =
                    !window.PrimeFaces ||
                    !PrimeFaces.ajax ||
                    !PrimeFaces.ajax.Queue ||
                    PrimeFaces.ajax.Queue.isEmpty();

                const overlayVisible = Array.from(document.querySelectorAll(
                    ".ui-widget-overlay, .ui-dialog-mask, .ui-blockui, .ui-blockui-document, [id$='_modal']"
                )).some(el => {
                    const style = window.getComputedStyle(el);
                    const rect = el.getBoundingClientRect();
                    return style.display !== "none"
                        && style.visibility !== "hidden"
                        && Number(style.opacity || "1") !== 0
                        && rect.width > 0
                        && rect.height > 0;
                });

                return ajaxListo && !overlayVisible;
            }""",
            timeout=timeout,
        )
    except PlaywrightTimeoutError:
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(700)


async def click_primefaces(page, selector, timeout=20000):
    """Click tolerante a overlays temporales del SNS/PrimeFaces."""
    await esperar_primefaces_listo(page, timeout=timeout)
    locator = page.locator(selector)
    await locator.wait_for(state="visible", timeout=timeout)
    await locator.scroll_into_view_if_needed(timeout=timeout)

    try:
        await locator.click(timeout=timeout)
    except PlaywrightTimeoutError:
        await esperar_primefaces_listo(page, timeout=7000)
        try:
            await locator.click(timeout=7000, force=True)
        except PlaywrightTimeoutError:
            await locator.evaluate("el => el.click()")


async def extraer_proveedor(page):
    """Busca el proveedor en las tablas/dialogos que actualiza el SNS."""
    etiquetas = (
        "proveedor",
        "proveedores",
        "concesionario",
        "concesionarios",
        "prestan el servicio",
        "prestan servicio",
    )
    candidatos = [
        "#FORM_myform\\:TBL_numberInfoTable",
        "#FORM_poblacionInfo\\:TBL_PoblacionInfoTable",
        "#FORM_poblacionInfo\\:TBL_AbnInfoTable",
        "#FORM_detalleproveedor\\:TBL_detalleProveedor",
        "#MDL_numeracionResults",
        "#ML_infopoblacion",
    ]

    for selector in candidatos:
        contenedor = page.locator(selector)
        if not await contenedor.count():
            continue
        filas = contenedor.locator(".ui-grid-row")
        for i in range(await filas.count()):
            celdas = filas.nth(i).locator(".ui-panelgrid-cell")
            if await celdas.count() >= 2:
                etiqueta = (await celdas.nth(0).inner_text()).strip()
                valor = (await celdas.nth(1).inner_text()).strip()
                etiqueta_l = etiqueta.lower()
                if valor and any(t in etiqueta_l for t in etiquetas):
                    return valor

    return ""


async def consultar_numero(page, numero, intentos=3):
    """Escribe el numero, presiona Buscar y devuelve el proveedor ('' si no hay dato,
    'ERROR: <tipo y motivo>' si fallaron todos los intentos)."""
    ultimo_error = None
    for intento in range(1, intentos + 1):
        try:
            await esperar_primefaces_listo(page)
            campo = page.locator("#FORM_myform\\:TXT_NationalNumber")
            await campo.click()

            # Seleccionar todo y reemplazar para no dejar residuo del numero anterior
            await campo.press("Control+a")
            await campo.press("Backspace")
            await campo.press_sequentially(numero, delay=60)

            # Forzar evento change/input para que el validador JSF habilite el boton
            await campo.dispatch_event("change")
            await campo.dispatch_event("input")
            await esperar_primefaces_listo(page)

            boton = page.locator("#FORM_myform\\:BTN_publicSearch")
            await boton.wait_for(state="visible", timeout=10000)

            # wait_for_function: el browser evalua en su propio loop hasta que se cumpla
            try:
                await page.wait_for_function(
                    """() => {
                        const btn = document.getElementById('FORM_myform:BTN_publicSearch');
                        return btn
                            && !btn.disabled
                            && btn.getAttribute('aria-disabled') !== 'true'
                            && !btn.classList.contains('ui-state-disabled');
                    }""",
                    timeout=12000,
                )
            except Exception:
                raise TimeoutError("el boton Buscar no se habilito")

            await click_primefaces(page, "#FORM_myform\\:BTN_publicSearch")

            # Esperar que el AJAX de resultados termine (tabla o mensaje de sin datos)
            try:
                await page.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            await esperar_primefaces_listo(page)

            proveedor = await extraer_proveedor(page)
            # si la tabla no aparecio el numero no tiene datos en el IFT → devuelve ""

            limpiar = page.locator("#FORM_myform\\:LINK_CLEAR")
            if await limpiar.count():
                # Esperar que el overlay modal de PrimeFaces desaparezca antes de hacer click
                try:
                    await page.wait_for_selector(
                        "#j_idt567_modal", state="hidden", timeout=5000
                    )
                except Exception:
                    pass
                await click_primefaces(page, "#FORM_myform\\:LINK_CLEAR", timeout=10000)
                await page.wait_for_timeout(400)
                await esperar_primefaces_listo(page, timeout=10000)

            return proveedor or "no encontrado"
        except Exception as e:
            ultimo_error = _resumir_error(e)
            print(f"    [WARN] intento {intento}/{intentos} para {numero}: {e}")
            try:
                await page.reload(wait_until="domcontentloaded", timeout=30000)
            except Exception:
                pass
            await page.wait_for_timeout(1000)
    return f"ERROR: {ultimo_error}"



async def worker(nombre, cola, page, ws, contador, guardar):
    """Toma numeros de la cola compartida hasta vaciarla, usando su propia pagina."""
    total = contador["total"]
    while True:
        try:
            fila, numero = cola.get_nowait()
        except asyncio.QueueEmpty:
            return

        proveedor = await consultar_numero(page, numero)
        ws.cell(row=fila, column=COL_RESULT).value = proveedor

        contador["hechos"] += 1
        i = contador["hechos"]
        print(f"[{i}/{total}] ({nombre}) Fila {fila}: {numero} -> {proveedor}")

        if i % GUARDAR_CADA == 0 and await guardar():
            print(f"    [OK] progreso guardado ({i}/{total})")


async def main(args):
    configurar_entorno_playwright()
    imprimir_ip_publica()
    limite = obtener_limite(args)
    ruta_excel = obtener_ruta_excel(args.excel)
    print(f"[INFO] Abriendo {ruta_excel}")
    try:
        wb = openpyxl.load_workbook(ruta_excel)
    except PermissionError:
        print("[ERROR] No se pudo abrir el archivo. Cierra Excel si lo tienes abierto e intenta de nuevo.")
        return
    ws = wb.active

    primero = limpiar_numero(ws.cell(row=1, column=COL_NUMERO).value)
    fila_inicio = 1 if len(primero) == 10 else 2  # fila 1 es encabezado si no trae un numero valido

    pendientes = []
    for r in range(fila_inicio, ws.max_row + 1):
        numero = limpiar_numero(ws.cell(row=r, column=COL_NUMERO).value)
        if len(numero) != 10:
            continue
        if ws.cell(row=r, column=COL_RESULT).value:
            continue  # ya tiene resultado, permite reanudar
        pendientes.append((r, numero))
        if limite and len(pendientes) >= limite:
            break

    total = len(pendientes)
    print(f"[INFO] {total} numeros pendientes de consultar")
    if total == 0:
        return

    async def guardar():
        try:
            wb.save(ruta_excel)
            return True
        except PermissionError:
            print("[WARN] No se pudo guardar (archivo abierto en otro programa). Se reintentara mas adelante.")
            return False

    cola = asyncio.Queue()
    for item in pendientes:
        cola.put_nowait(item)
    contador = {"hechos": 0, "total": total}

    grabar = grabar_activo(args)
    sesion_dir = None
    if grabar:
        sesion_dir = str(GRABACIONES_DIR / _dt.now().strftime("%Y%m%d_%H%M%S"))
        os.makedirs(sesion_dir, exist_ok=True)
        os.makedirs(sesion_dir, exist_ok=True)
        print(f"[REC] Grabacion activada → {sesion_dir}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=args.headless or HEADLESS)

        ctx_opts = {"viewport": {"width": 1280, "height": 720}}
        if grabar:
            ctx_opts["record_video_dir"] = sesion_dir
            ctx_opts["record_video_size"] = {"width": 1280, "height": 720}

        contexto = await browser.new_context(**ctx_opts)

        if grabar:
            await contexto.tracing.start(
                screenshots=True,
                snapshots=True,
                sources=True,
            )



        paginas = []
        for _ in range(args.concurrency):
            pg = await contexto.new_page()
            await pg.goto(URL, wait_until="domcontentloaded", timeout=60000)
            paginas.append(pg)

        await asyncio.gather(*[
            worker(f"W{idx + 1}", cola, pg, ws, contador, guardar)
            for idx, pg in enumerate(paginas)
        ])

        if grabar:
            traza_path = os.path.join(sesion_dir, "trace.zip")
            await contexto.tracing.stop(path=traza_path)
            print(f"[REC] Traza guardada  → {traza_path}")
            print(f"[REC] Para verla:  playwright show-trace \"{traza_path}\"")

        await contexto.close()   # cierra contexto para que los videos se finalicen
        await browser.close()

        if grabar:
            videos = [
                pg.video.path() for pg in paginas if pg.video
            ]
            for v in videos:
                print(f"[REC] Video guardado  → {v}")

    if await guardar():
        print(f"[OK] Completado. Archivo guardado: {ruta_excel}")
    else:
        print("[ERROR] Completado pero no se pudo guardar el archivo final. Cierra Excel y vuelve a correr el script (reanuda automaticamente).")


if __name__ == "__main__":
    args = parsear_args()
    asyncio.run(main(args))
