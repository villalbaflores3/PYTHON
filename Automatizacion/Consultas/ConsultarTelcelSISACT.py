# -*- coding: utf-8 -*-
"""
Consulta "Oferta actual" y "Con equipo" en SISACT Transforma (Telcel) para
los numeros que ConsultarCompanias.py ya identifico como TELCEL (columna D
del Excel en RUTA_EXCEL == "TELCEL").

Login encadenado:
  1) Mi Telcel Distribuidores (usuario/contrasena/region).
  2) Menu "Activaciones" > "SISACT Transforma" (SSO, abre pestana nueva).
  3) Login dentro de esa pestana (segundo usuario, app SISACT).

Por cada numero, dentro del tramite "Cambio Oferta Con Equipo":
  1) Se busca el numero.
  2a) Si el cliente queda bloqueado (ej. "se requiere actualizar el RFC"),
      se guarda ese mensaje en la columna G; E y F quedan vacias.
  2b) Si se puede continuar, se abre el modal "Condiciones Actuales de la
      Linea" y de ahi la seccion "Informacion del contrato": se guardan
      "Oferta actual" (columna E) y "Con equipo" (columna F).
  3) Se cancela el tramite (icono de basura) SIN enviarlo, y se vuelve a
     entrar al menu para el siguiente numero.

IMPORTANTE: SISACT es un sistema transaccional real de Telcel. Este script
NUNCA debe completar/enviar un tramite -- solo navega hasta las pantallas
de lectura y cancela. No se llena CURP/RFC ni se avanza el wizard.

Ejecucion:
    python Automatizacion\\Consultas\\ConsultarTelcelSISACT.py
    python Automatizacion\\Consultas\\ConsultarTelcelSISACT.py --limit 5   (prueba con 5 numeros)
"""
import asyncio
import sys

import openpyxl
from playwright.async_api import async_playwright

from ConsultarCompanias import RUTA_EXCEL, limpiar_numero, obtener_limite

URL_LOGIN = "https://www.distribuidor.telcel.com:4475/Portal-Distribuidores/app/login"

USUARIO_PORTAL = "DR9CELEX129"
PASSWORD_PORTAL = "T3Co@2026$"
REGION_PORTAL = "9"

USUARIO_SISACT = "3D7L0VC8"
PASSWORD_SISACT = "Contact28$"

COL_NUMERO = 1      # A
COL_PROVEEDOR = 4   # D (ya llenada por ConsultarCompanias.py)
COL_OFERTA = 5      # E: "Oferta actual"
COL_EQUIPO = 6      # F: "Con equipo" (SI/NO)
COL_BLOQUEO = 7     # G: mensaje cuando el tramite queda bloqueado

GUARDAR_CADA = 5
HEADLESS = False
CONCURRENCIA = 1  # pestanas trabajando en paralelo, bajo la misma sesion SISACT


async def login_portal_distribuidores(page):
    """Inicia sesion en Mi Telcel Distribuidores."""
    await page.goto(URL_LOGIN, wait_until="networkidle", timeout=60000)
    await page.fill("#j_username", USUARIO_PORTAL)
    await page.fill("#pwd", PASSWORD_PORTAL)
    await page.select_option("#cmbRegiones", REGION_PORTAL)
    await page.click("#myBtn")
    await page.wait_for_load_state("networkidle", timeout=30000)


async def _js_click(locator):
    """Dispara el click via JS, sin pelear con animaciones de hover/transiciones CSS."""
    await locator.evaluate("el => el.click()")


async def abrir_sisact_transforma(context, page):
    """Expande 'Activaciones' y abre SISACT Transforma en una pestana nueva."""
    await _js_click(page.locator("text=Activaciones"))
    item = page.locator("text=SISACT Transforma")
    await item.wait_for(state="visible", timeout=15000)
    async with context.expect_page(timeout=15000) as popup_info:
        await _js_click(item)
    popup = await popup_info.value
    await popup.wait_for_load_state("networkidle", timeout=30000)
    return popup


async def login_sisact(popup):
    """Inicia sesion en la app SISACT (segundo login, dentro de la pestana nueva)."""
    await popup.fill("#username", USUARIO_SISACT)
    await popup.fill("#pass", PASSWORD_SISACT)
    await popup.click("#btnLogin")
    await popup.wait_for_load_state("networkidle", timeout=30000)


async def esperar_sin_overlay(sisact, timeout_ms=15000):
    """Espera a que el overlay de carga (statusDialog) desaparezca."""
    try:
        await sisact.locator("#statusDialog").wait_for(state="hidden", timeout=timeout_ms)
    except Exception:
        pass


async def ir_a_cambio_oferta(sisact):
    """Abre el menu 'Tramites de Linea' (icono de senal) y entra a 'Cambio Oferta Con Equipo'."""
    await _js_click(sisact.locator("#idMenuSenal"))
    item = sisact.locator("text=Cambio Oferta Con Equipo")
    await item.wait_for(state="visible", timeout=10000)
    await _js_click(item)
    await sisact.locator("#formIdent\\:folioid").wait_for(state="visible", timeout=15000)
    await esperar_sin_overlay(sisact)


async def cancelar_tramite(sisact):
    """Cancela el tramite en curso SIN enviarlo y regresa a la pantalla principal."""
    cancelar_ident = sisact.locator("#formIdent\\:btnCancelarSmart")
    try:
        if await cancelar_ident.count() and await cancelar_ident.first.is_visible():
            await _js_click(cancelar_ident.first)
            await sisact.wait_for_timeout(1500)
            return
    except Exception:
        pass
    try:
        await _js_click(sisact.locator("#idMenuTrash"))
    except Exception:
        pass
    await sisact.wait_for_timeout(2000)


async def esperar_resultado_busqueda(sisact, timeout_ms=20000):
    """Espera a que aparezca el resultado de Buscar (validado, bloqueado o error)."""
    pasos = max(1, timeout_ms // 300)
    for _ in range(pasos):
        for sel in (".msgValidado", ".msgNoValidado", ".ui-messages-error-summary"):
            loc = sisact.locator(sel)
            if await loc.count() and await loc.first.is_visible():
                return
        await sisact.wait_for_timeout(300)
    raise TimeoutError("no aparecio resultado de la busqueda")


async def dialogo_visible_actual(sisact):
    """Devuelve el titulo del dialogo ui-dialog visible (aria-hidden=false), o None."""
    try:
        info = await sisact.evaluate(
            """() => {
                const d = Array.from(document.querySelectorAll('.ui-dialog'))
                    .find(el => el.getAttribute('aria-hidden') === 'false');
                if (!d) return null;
                const t = d.querySelector('.ui-dialog-title');
                return {id: d.id, title: t ? t.innerText : null};
            }"""
        )
        return info
    except Exception:
        return None




async def consultar_numero_sisact(sisact, numero, intentos=2):
    """Devuelve dict {'oferta_actual', 'con_equipo', 'mensaje'} o None si fallo."""
    for intento in range(1, intentos + 1):
        try:
            await ir_a_cambio_oferta(sisact)
            await sisact.fill("#formIdent\\:folioid", numero)
            await _js_click(sisact.locator("#formIdent\\:sig"))

            await esperar_resultado_busqueda(sisact)

            disabled = await sisact.get_attribute("#formIdent\\:btnContinuar", "disabled")
            if disabled is not None:
                mensaje = None
                for sel in (".msgNoValidado", ".ui-messages-error-summary", ".msgValidado"):
                    loc = sisact.locator(sel)
                    if await loc.count():
                        texto = (await loc.first.inner_text()).strip()
                        if texto:
                            mensaje = texto
                            break
                resultado = {"oferta_actual": "", "con_equipo": "", "mensaje": mensaje or "Bloqueado (sin mensaje)"}
            else:
                dlgfinan_ok = False
                for _ in range(2):
                    await _js_click(sisact.locator("#formIdent\\:btnContinuar"))
                    try:
                        await sisact.locator("#dlgFinan").wait_for(state="visible", timeout=30000)
                        dlgfinan_ok = True
                        break
                    except Exception:
                        continue
                if not dlgfinan_ok:
                    otro = await dialogo_visible_actual(sisact)
                    raise TimeoutError(f"no aparecio #dlgFinan; dialogo visible en su lugar: {otro}")
                await _js_click(sisact.locator("#dlgFinan .footer button"))

                await sisact.locator("text=Oferta actual").wait_for(state="visible", timeout=20000)
                oferta_div = sisact.locator("div.ui-g-2", has_text="Oferta actual")
                oferta = (await oferta_div.locator("label.simpleLabelAzul").inner_text()).strip()
                if not oferta:
                    # El campo aparece vacio cuando el wizard exige completar antes
                    # CURP/RFC/datos personales del cliente -- nunca se debe llenar eso.
                    resultado = {
                        "oferta_actual": "",
                        "con_equipo": "",
                        "mensaje": "Requiere actualizar datos del cliente (CURP/RFC/datos personales) antes de continuar",
                    }
                else:
                    con_equipo = (
                        await sisact.locator("#formUsuario\\:plEquipo input:checked + span").inner_text()
                    ).strip()
                    resultado = {"oferta_actual": oferta, "con_equipo": con_equipo, "mensaje": ""}

            await cancelar_tramite(sisact)
            return resultado
        except Exception as e:
            print(f"    [WARN] intento {intento}/{intentos} para {numero}: {e}")
            await cancelar_tramite(sisact)
    return None


async def worker(nombre, cola, sisact, ws, contador, guardar):
    """Toma numeros de la cola compartida hasta vaciarla, usando su propia pestana."""
    total = contador["total"]
    while True:
        try:
            fila, numero = cola.get_nowait()
        except asyncio.QueueEmpty:
            return

        print(f"({nombre}) Fila {fila}: {numero}")
        resultado = await consultar_numero_sisact(sisact, numero)
        if resultado is None:
            ws.cell(row=fila, column=COL_BLOQUEO).value = "ERROR"
            print(f"    [ERROR] no se pudo consultar {numero}")
        elif resultado["mensaje"]:
            ws.cell(row=fila, column=COL_BLOQUEO).value = resultado["mensaje"]
            print(f"    [BLOQUEADO] {resultado['mensaje']}")
        else:
            ws.cell(row=fila, column=COL_OFERTA).value = resultado["oferta_actual"]
            ws.cell(row=fila, column=COL_EQUIPO).value = resultado["con_equipo"]
            print(f"    [OK] Oferta actual: {resultado['oferta_actual']} | Con equipo: {resultado['con_equipo']}")

        contador["hechos"] += 1
        i = contador["hechos"]
        if i % GUARDAR_CADA == 0 and guardar():
            print(f"    [OK] progreso guardado ({i}/{total})")


async def main():
    limite = obtener_limite()
    print(f"[INFO] Abriendo {RUTA_EXCEL}")
    try:
        wb = openpyxl.load_workbook(RUTA_EXCEL)
    except PermissionError:
        print("[ERROR] No se pudo abrir el archivo. Cierra Excel si lo tienes abierto e intenta de nuevo.")
        return
    ws = wb.active

    pendientes = []
    for r in range(1, ws.max_row + 1):
        proveedor = str(ws.cell(row=r, column=COL_PROVEEDOR).value or "").strip().upper()
        if proveedor != "TELCEL":
            continue
        numero = limpiar_numero(ws.cell(row=r, column=COL_NUMERO).value)
        if len(numero) != 10:
            continue
        if ws.cell(row=r, column=COL_OFERTA).value or ws.cell(row=r, column=COL_BLOQUEO).value:
            continue  # ya tiene resultado, permite reanudar
        pendientes.append((r, numero))
        if limite and len(pendientes) >= limite:
            break

    total = len(pendientes)
    print(f"[INFO] {total} numeros TELCEL pendientes de consultar")
    if total == 0:
        return

    def guardar():
        try:
            wb.save(RUTA_EXCEL)
            return True
        except PermissionError:
            print("[WARN] No se pudo guardar (archivo abierto en otro programa). Se reintentara mas adelante.")
            return False

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=HEADLESS)
        context = await browser.new_context(ignore_https_errors=True)
        page = await context.new_page()

        print("[1] Iniciando sesion en Portal Distribuidores...")
        await login_portal_distribuidores(page)

        print("[2] Abriendo SISACT Transforma...")
        sisact = await abrir_sisact_transforma(context, page)

        print("[3] Iniciando sesion en SISACT...")
        await login_sisact(sisact)
        print(f"[OK] Sesion lista en SISACT: {sisact.url}")

        paginas = [sisact]
        for _ in range(CONCURRENCIA - 1):
            extra = await context.new_page()
            await extra.goto(sisact.url, wait_until="networkidle", timeout=30000)
            paginas.append(extra)

        cola = asyncio.Queue()
        for item in pendientes:
            cola.put_nowait(item)
        contador = {"hechos": 0, "total": total}

        await asyncio.gather(*[
            worker(f"W{idx + 1}", cola, pg, ws, contador, guardar)
            for idx, pg in enumerate(paginas)
        ])

        await browser.close()

    if guardar():
        print(f"[OK] Completado. Archivo guardado: {RUTA_EXCEL}")
    else:
        print("[ERROR] Completado pero no se pudo guardar el archivo final. Cierra Excel y vuelve a correr el script (reanuda automaticamente).")


if __name__ == "__main__":
    asyncio.run(main())




