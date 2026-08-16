# -*- coding: utf-8 -*-
"""
Consulta tipo de pago (prepago / pospago) en la pagina de factura de Telcel.

Lee numeros de la columna A del Excel en RUTA_EXCEL y navega a:
  https://www.telcel.com/personas/planes-de-renta/paga-telcel/paga-tu-factura

Flujo por numero:
  1. Llena "Numero Telcel" y "Confirmar el numero Telcel" con el mismo numero.
  2. Da clic en Continuar.
  3a. Si aparece "Verifica si eres Plan de Renta" -> prepago.
  3b. Si carga el iframe con "Total a pagar" -> pospago.

Columnas escritas en el mismo Excel:
  H (8)  -> "prepago" o "pospago"  (o "ERROR" si fallo)
  I (9)  -> Fecha de corte  (ej. "28/07/2026", solo si pospago)
  J (10) -> Monto a pagar   (ej. "704.83",     solo si pospago)

Ejecucion:
    python Automatizacion\\Consultas\\ConsultarTipoPago.py
    python Automatizacion\\Consultas\\ConsultarTipoPago.py --limit 5
"""
import asyncio
import os
import random
import re
import sys
from datetime import datetime as _dt

import openpyxl
from playwright.async_api import async_playwright

GRABACIONES_DIR = os.path.join(os.path.dirname(__file__), "grabaciones")

try:
    from playwright_stealth import stealth_async
    _STEALTH = True
except ImportError:
    _STEALTH = False

from ConsultarCompanias import (
    RUTA_EXCEL,
    limpiar_numero,
    obtener_limite,
    _resumir_error,
    imprimir_ip_publica,
)
from vpn_urbanvpn import CHROME_USER_DATA, buscar_perfil_y_extension, url_popup

USAR_VPN = False  # ponlo en True solo despues de completar rotar_vpn() con el selector real


def grabar_activo():
    return "--record" in sys.argv

URL_PAGO = "https://www.telcel.com/personas/planes-de-renta/paga-telcel/paga-tu-factura"

COL_NUMERO    = 1   # A  (entrada)
COL_PROVEEDOR = 4   # D  filtro: solo "TELCEL"
COL_TIPO      = 8   # H  "prepago" / "pospago"
COL_FECHA     = 9   # I  fecha de corte
COL_MONTO     = 10  # J  monto a pagar

GUARDAR_CADA = 10
HEADLESS     = False
CONCURRENCIA = 5   # pestanas en paralelo (subir cuando el sitio no detecte bot)


IFRAME_SEL = "iframe[class*='PackagesRoaming']"   # cubre iframePackagesRoaming e iFramePackagesRoaming


async def _llenar_formulario(iframe, page, numero):
    """Llena mdn + confirmMdn y da clic en Continuar dentro del iframe."""
    campo_mdn = iframe.locator("input[name='mdn']")
    await campo_mdn.wait_for(state="visible", timeout=20000)
    await campo_mdn.click()
    await page.wait_for_timeout(random.randint(200, 400))
    await campo_mdn.fill(numero)
    await campo_mdn.dispatch_event("input")
    await campo_mdn.dispatch_event("change")
    await page.wait_for_timeout(random.randint(400, 600))

    # Tab al campo de confirmacion
    await campo_mdn.press("Tab")
    await page.wait_for_timeout(random.randint(300, 500))

    campo_confirm = iframe.locator("input[name='confirmMdn']")
    await campo_confirm.wait_for(state="visible", timeout=10000)
    await campo_confirm.fill(numero)
    await campo_confirm.dispatch_event("input")
    await campo_confirm.dispatch_event("change")
    await page.wait_for_timeout(random.randint(500, 800))

    # Esperar que Continuar se habilite
    boton = iframe.locator("button[type='submit'].btn-primary")
    await boton.wait_for(state="visible", timeout=10000)
    for _ in range(25):
        disabled = await boton.get_attribute("disabled")
        if disabled is None:
            break
        await page.wait_for_timeout(300)

    await boton.click()


async def _esperar_resultado(iframe, page, timeout_ms=30000):
    """
    Espera prepago (error) o pospago (success-step) dentro del iframe.
    Devuelve dict {"tipo", "fecha", "monto"} o None si agota el tiempo.
    """
    pasos = max(1, timeout_ms // 400)
    for _ in range(pasos):
        # PREPAGO: error "Verifica si eres Plan de Renta"
        try:
            error_loc = iframe.locator("ul.form-field-errors")
            for i in range(await error_loc.count()):
                texto = (await error_loc.nth(i).inner_text()).strip()
                if "Plan de Renta" in texto or "Verifica si eres" in texto:
                    return {"tipo": "prepago", "fecha": "", "monto": ""}
        except Exception:
            pass

        # ALERTA: "El número ingresado no es Telcel" u otro mensaje de alerta roja
        try:
            alert_loc = iframe.locator("div[role='alert'] .alert_content p")
            if await alert_loc.count():
                mensaje = (await alert_loc.first.inner_text()).strip()
                if mensaje:
                    return {"tipo": "ALERTA", "fecha": "", "monto": mensaje}
        except Exception:
            pass

        # POSPAGO: success-step con fecha y monto
        try:
            if await iframe.locator("div.success-step").count():
                fecha = ""
                monto = ""
                fecha_el = iframe.locator("section.mb-2 span.tertiary-text")
                if await fecha_el.count():
                    fecha_raw = (await fecha_el.first.inner_text()).strip()
                    m = re.search(r"(\d{1,2}/\d{2}/\d{4})", fecha_raw)
                    if m:
                        fecha = m.group(1)
                # monto: dentro de section.mb-2 para no tomar el numero de telefono
                monto_el = iframe.locator("section.mb-2 p.fw-bold.text-blue-dark-secondary")
                if await monto_el.count():
                    monto_raw = (await monto_el.first.inner_text()).strip()
                    monto = re.sub(r"[^\d.]", "", monto_raw)
                if fecha or monto:
                    return {"tipo": "pospago", "fecha": fecha, "monto": monto}
        except Exception:
            pass

        await page.wait_for_timeout(400)
    return None


async def _volver_al_formulario(iframe, page):
    """Prepara el formulario para el siguiente numero:
    - Pospago: clica Modificar.
    - Alerta / campos con valor: limpia mdn y confirmMdn.
    """
    # Caso pospago: boton Modificar visible
    try:
        modificar = iframe.locator("button:has-text('Modificar')")
        if await modificar.count() and await modificar.first.is_visible():
            await modificar.first.click()
            await page.wait_for_timeout(1200)
            return
    except Exception:
        pass

    # Caso alerta o campos con valor anterior: limpiar los dos campos
    try:
        mdn = iframe.locator("input[name='mdn']")
        if await mdn.count():
            valor = await mdn.first.input_value()
            if valor:
                await mdn.first.fill("")
                await mdn.first.dispatch_event("input")
                await mdn.first.dispatch_event("change")
    except Exception:
        pass
    try:
        conf = iframe.locator("input[name='confirmMdn']")
        if await conf.count():
            await conf.first.fill("")
            await conf.first.dispatch_event("input")
            await conf.first.dispatch_event("change")
    except Exception:
        pass
    await page.wait_for_timeout(500)


async def consultar_tipo_pago(page, iframe, numero, intentos=2):
    """
    Llena el formulario dentro del iframe, obtiene el resultado y deja
    la pagina lista para el siguiente numero (sin recargar).
    Si fallan todos los intentos, devuelve tipo="ERROR: <tipo y motivo>".
    """
    ultimo_error = None
    for intento in range(1, intentos + 1):
        try:
            # Si hay resultado pospago previo, volver al formulario
            await _volver_al_formulario(iframe, page)

            await _llenar_formulario(iframe, page, numero)

            resultado = await _esperar_resultado(iframe, page)
            if resultado:
                return resultado

            raise TimeoutError("sin resultado tras esperar")

        except Exception as e:
            ultimo_error = _resumir_error(e)
            print(f"    [WARN] intento {intento}/{intentos} para {numero}: {e}")
            if intento < intentos:
                # Recarga solo si ambos intentos fallan
                await page.reload(wait_until="networkidle", timeout=60000)
                await page.wait_for_timeout(2000)

    return {"tipo": f"ERROR: {ultimo_error}", "fecha": "", "monto": ""}


async def _iniciar_pagina(page):
    """Carga la URL una sola vez y cierra el banner de cookies si aparece."""
    await page.goto(URL_PAGO, wait_until="networkidle", timeout=90000)
    await page.wait_for_timeout(random.randint(1500, 2000))
    for sel in [
        "button:has-text('Aceptar')", "button:has-text('Acepto')",
        "#onetrust-accept-btn-handler", "[id*='cookie'] button",
    ]:
        try:
            btn = page.locator(sel).first
            if await btn.is_visible():
                await btn.click()
                await page.wait_for_timeout(600)
                break
        except Exception:
            pass


async def worker(nombre, cola, page, ws, contador, guardar):
    total = contador["total"]

    # Cargar pagina una sola vez y reusar para todos los numeros
    await _iniciar_pagina(page)
    iframe = page.frame_locator(IFRAME_SEL)

    while True:
        try:
            fila, numero = cola.get_nowait()
        except asyncio.QueueEmpty:
            return

        print(f"({nombre}) Fila {fila}: {numero}")
        resultado = await consultar_tipo_pago(page, iframe, numero)

        if resultado["tipo"] == "ALERTA":
            ws.cell(row=fila, column=COL_TIPO).value = resultado["monto"]  # guarda el mensaje
            print(f"    [ALERTA] {resultado['monto']}")
        else:
            ws.cell(row=fila, column=COL_TIPO).value = resultado["tipo"]
            if resultado["tipo"] == "pospago":
                ws.cell(row=fila, column=COL_FECHA).value = resultado["fecha"]
                ws.cell(row=fila, column=COL_MONTO).value = resultado["monto"]
            print(f"    [{resultado['tipo'].upper()}]  fecha={resultado['fecha']}  monto={resultado['monto']}")

        contador["hechos"] += 1
        i = contador["hechos"]
        if i % GUARDAR_CADA == 0 and guardar():
            print(f"    [OK] progreso guardado ({i}/{total})")



async def main():
    imprimir_ip_publica()
    limite = obtener_limite()
    print(f"[INFO] Abriendo {RUTA_EXCEL}")
    try:
        wb = openpyxl.load_workbook(RUTA_EXCEL)
    except PermissionError:
        print("[ERROR] Cierra el archivo Excel antes de ejecutar.")
        return
    ws = wb.active

    # Detectar si la primera fila es encabezado
    primero = limpiar_numero(ws.cell(row=1, column=COL_NUMERO).value)
    fila_inicio = 1 if len(primero) == 10 else 2

    pendientes = []
    for r in range(fila_inicio, ws.max_row + 1):
        proveedor = str(ws.cell(row=r, column=COL_PROVEEDOR).value or "").strip().upper()
        if proveedor != "TELCEL":
            continue
        numero = limpiar_numero(ws.cell(row=r, column=COL_NUMERO).value)
        if len(numero) != 10:
            continue
        if ws.cell(row=r, column=COL_TIPO).value:
            continue  # ya procesado; permite reanudar
        pendientes.append((r, numero))
        if limite and len(pendientes) >= limite:
            break

    total = len(pendientes)
    print(f"[INFO] {total} numeros pendientes")
    if total == 0:
        return

    def guardar():
        try:
            wb.save(RUTA_EXCEL)
            return True
        except PermissionError:
            print("[WARN] No se pudo guardar (archivo abierto). Se reintentara despues.")
            return False

    async with async_playwright() as p:
        # channel="chrome" usa el Chrome instalado en lugar de Chromium empaquetado;
        # es mucho mas dificil de detectar como bot.
        try:
            browser = await p.chromium.launch(
                channel="chrome",
                headless=HEADLESS,
                slow_mo=40,
                args=["--disable-blink-features=AutomationControlled"],
            )
        except Exception:
            # Fallback a Chromium si Chrome no esta instalado
            browser = await p.chromium.launch(
                headless=HEADLESS,
                slow_mo=40,
                args=["--disable-blink-features=AutomationControlled"],
            )

        grabar = grabar_activo()
        sesion_dir = None
        if grabar:
            sesion_dir = os.path.join(GRABACIONES_DIR, _dt.now().strftime("%Y%m%d_%H%M%S"))
            os.makedirs(sesion_dir, exist_ok=True)
            print(f"[REC] Grabacion activada -> {sesion_dir}")

        ctx_opts = {
            "viewport": {"width": 1366, "height": 768},
            "user_agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            "locale": "es-MX",
            "timezone_id": "America/Mexico_City",
            "ignore_https_errors": True,
        }
        if grabar:
            ctx_opts["record_video_dir"] = sesion_dir
            ctx_opts["record_video_size"] = {"width": 1366, "height": 768}

        context = await browser.new_context(**ctx_opts)

        if grabar:
            await context.tracing.start(screenshots=True, snapshots=True, sources=True)

        # Ocultar navigator.webdriver en cada pagina nueva
        await context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )

        paginas = []
        for _ in range(CONCURRENCIA):
            pg = await context.new_page()
            if _STEALTH:
                await stealth_async(pg)
            paginas.append(pg)

        cola = asyncio.Queue()
        for item in pendientes:
            cola.put_nowait(item)
        contador = {"hechos": 0, "total": total}

        await asyncio.gather(*[
            worker(f"W{idx + 1}", cola, pg, ws, contador, guardar)
            for idx, pg in enumerate(paginas)
        ])

        if grabar:
            traza_path = os.path.join(sesion_dir, "trace.zip")
            await context.tracing.stop(path=traza_path)
            print(f"[REC] Traza guardada  -> {traza_path}")
            print(f"[REC] Para verla:  playwright show-trace \"{traza_path}\"")

        await context.close()
        await browser.close()

        if grabar:
            videos = [pg.video.path() for pg in paginas if pg.video]
            for v in videos:
                print(f"[REC] Video guardado  -> {v}")

    if guardar():
        print(f"[OK] Completado. Archivo guardado: {RUTA_EXCEL}")
    else:
        print("[ERROR] Completado pero no se pudo guardar. Cierra Excel e intenta de nuevo.")


if __name__ == "__main__":
    asyncio.run(main())
